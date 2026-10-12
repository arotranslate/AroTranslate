# Tests

```
./tests/run_all.sh
```

No dependencies beyond `python3` and `node` — no pytest, no npm, nothing to
install. Runs in about a second.

To run one suite:

```
python3 -m unittest discover -s tests/python -t tests/python -p test_stars.py
node tests/js/test_index_handlers.js
```

The Python suites also run inside the web container, which `docker-compose_build.yml`
bind-mounts the working tree into:

```
docker exec <web-container> bash -lc 'cd /app && python3 -m unittest discover -s tests/python -t tests/python'
```

One check skips there, because the worktree's `.git` lives outside the
container. The JavaScript suites need Node, which the image does not carry, so
they run on the host. Both Python 3.11 (the container) and 3.14 (a current
host) are covered.

## What they run

The suites exercise the shipped code rather than a copy of its logic.

- **Python.** `app.py` imports Flask, CTranslate2 and the model, so importing it
  for a unit test is impractical. `harness.py` lifts the functions under test
  out of the real source with `ast` and executes them against stubs. The source
  text is the shipped one; only the surrounding world is fake. Decorators are
  stripped — they need a live Flask app — and their presence is asserted
  separately by reading the source. Type annotations are stripped too, because
  3.11 evaluates them at definition time and would pull in the very imports the
  harness avoids.
- **JavaScript.** `annotations.js` and the inline scripts of the templates run
  in a Node `vm` context against `dom.js`, a DOM shim built by parsing the real
  template. The shim reproduces the one browser behaviour the escaping depends
  on: text written through `textContent` comes back from `innerHTML` with `&`,
  `<` and `>` escaped and nothing else.

The shim is a tree of elements and attributes, nothing more. No layout, no CSS
cascade, no event bubbling — it cannot say anything about how the page looks or
about touch interaction. Those still need a browser.

## Layout

| Suite | Covers |
|---|---|
| `python/test_stars.py` | `normalize_stars`: ratings arriving as text, as `[]`, as booleans, out of range |
| `python/test_levels.py` | `validate_annotation_levels`: unknown and hostile level names rejected server-side |
| `python/test_auth.py` | `@login_required` on the annotation reads, and `unauthorized()` answering JSON callers 401 instead of the login page |
| `python/test_patch_preserves.py` | editing a review leaves untouched fields alone |
| `python/test_infra.py` | model download in the Dockerfile, Turnstile keys in both compose files, `.env` and the model kept out of git |
| `js/test_annotations_render.js` | escaping, and the class/selector agreement the highlight colours depend on |
| `js/test_index_handlers.js` | swap, review reset, duplicate submissions, rating sent as a number |
| `js/test_index_i18n.js` | every id `setLang` writes to exists, and all three dictionaries agree |
| `js/test_admin_dashboard.js` | the dashboard's own copy of the escaping helpers, and its 401 handling |

## Two things worth knowing

**`setLang` has no null guard.** It walks arrays of ids and writes into whatever
`getElementById` returns. One id without an element and it throws part-way
through, leaving the entire page in the previous language — a small edit to the
markup can silently disable translation everywhere. `test_index_i18n.js` checks
every id, and ends with a positive control that deletes one to prove the check
would actually fire.

**Highlight colours depend on two sources agreeing.** The CSS rule is generated
from `error_levels.name` and the element class from `annotation.level`. Both go
through `levelSlug`; if they ever stop matching, highlights lose their colour
with nothing in the console. Several checks exist only to pin that down.

## Adding to them

Assert behaviour, not source text, wherever the behaviour can be reached — a
few checks here read the source only because the alternative needs a running
Flask app. And before trusting a new check, break the thing it guards and
confirm it fails. Every check here was verified that way: 21 deliberate
regressions reintroduced one at a time, 21 caught.
