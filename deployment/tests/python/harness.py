"""Run the shipped server functions without importing the whole application.

app.py pulls in Flask, CTranslate2 and the model, so importing it for a unit
test is not practical. Instead the functions under test are lifted out of the
real source by AST and executed against stubs. The source text is the shipped
one; only the surrounding world is fake.

Decorators are stripped -- they need a live Flask app -- so decorator presence
is asserted separately, by reading the source. Type annotations are stripped
too: Python 3.11 evaluates them when the function is defined, which would drag
in the very imports this harness exists to avoid.
"""

import ast
import io
import os

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REPO_ROOT = os.path.dirname(ROOT)  # the app lives in deployment/, git metadata a level above


def source(rel="app.py"):
    with io.open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def repo_source(rel):
    with io.open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as fh:
        return fh.read()


def tree(rel="app.py"):
    return ast.parse(source(rel), filename=rel)


class Aborted(Exception):
    """Stands in for werkzeug's abort()."""

    def __init__(self, code, description=None):
        super().__init__(f"{code}: {description}")
        self.code = code
        self.description = description


def abort(code, description=None):
    raise Aborted(code, description)


def _strip_annotations(node):
    """Drop type annotations, which 3.11 evaluates at definition time."""
    for sub in ast.walk(node):
        if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
            sub.returns = None
        elif isinstance(sub, ast.arg):
            sub.annotation = None
        elif isinstance(sub, ast.AnnAssign):
            sub.annotation = ast.Constant(value=None)
    return node


def _module_constants(parsed, wanted):
    """Module-level assignments to the requested names, in source order."""
    out = []
    for node in parsed.body:
        if not isinstance(node, (ast.Assign, ast.AnnAssign)):
            continue
        targets = node.targets if isinstance(node, ast.Assign) else [node.target]
        flat = []
        for target in targets:
            flat.extend(target.elts if isinstance(target, (ast.Tuple, ast.List)) else [target])
        for target in flat:
            base = target
            while isinstance(base, (ast.Subscript, ast.Attribute)):
                base = base.value
            if isinstance(base, ast.Name) and base.id in wanted:
                out.append(node)
                break
    return out


def load_functions(names, namespace=None, rel="app.py", constants=None):
    """Exec the named functions, as written, into a namespace."""
    parsed = tree(rel)
    found = {}
    for node in ast.walk(parsed):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name in names:
            found.setdefault(node.name, node)

    missing = [n for n in names if n not in found]
    if missing:
        raise AssertionError(f"lipsesc din {rel}: {', '.join(missing)}")

    body = [_strip_annotations(n) for n in _module_constants(parsed, set(constants or []))]
    for name in names:
        node = found[name]
        copy = type(node)(**{f: getattr(node, f) for f in node._fields})
        copy.decorator_list = []
        ast.copy_location(copy, node)
        body.append(_strip_annotations(copy))

    module = ast.Module(body=body, type_ignores=[])
    ast.fix_missing_locations(module)
    ns = namespace if namespace is not None else {}
    ns.setdefault("abort", abort)
    exec(compile(module, rel, "exec"), ns)  # noqa: S102 - the point is to run the shipped source
    return ns


def decorators_of(func_name, rel="app.py"):
    """Every decorator on a function, as source text, in order."""
    out = []
    for node in ast.walk(tree(rel)):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == func_name:
            out = [ast.unparse(d) for d in node.decorator_list]
            break
    return out


def routes(rel="app.py"):
    """Map every @app.route handler to its decorators and declared methods."""
    out = {}
    for node in ast.walk(tree(rel)):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        decs = [ast.unparse(d) for d in node.decorator_list]
        paths = []
        methods = set()
        for dec in node.decorator_list:
            if not (isinstance(dec, ast.Call) and ast.unparse(dec.func) == "app.route"):
                continue
            if dec.args:
                paths.append(ast.literal_eval(dec.args[0]))
            declared = [k for k in dec.keywords if k.arg == "methods"]
            methods.update(ast.literal_eval(declared[0].value) if declared else ["GET"])
        if paths:
            out[node.name] = {"paths": paths, "methods": methods, "decorators": decs}
    return out
