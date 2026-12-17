"""Authorisation on the annotation read routes.

Before the fix, GET /annotations returned every stored review -- including the
private_id that grants edit rights, and the reviewer's email address -- to
anyone who asked. Adding @login_required then created a second problem: the
dashboard's fetch() calls would have received the login page with status 200
instead of an error, so unauthorized() has to answer JSON callers properly.
"""

import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import decorators_of, load_functions, routes, source  # noqa: E402

READ_ROUTES = {"/annotations", "/annotations/<annotation_id>"}


def build(headers):
    state = {"flashed": [], "redirected": []}
    ns = {
        "request": types.SimpleNamespace(headers=headers, url="http://host/annotations"),
        "jsonify": lambda payload: ("json", payload),
        "flash": lambda msg, cat=None: state["flashed"].append((msg, cat)),
        "redirect": lambda target: ("redirect", target),
        "url_for": lambda endpoint, **kw: f"/{endpoint}?next={kw.get('next', '')}",
        "login_manager": types.SimpleNamespace(login_message="Please log in to access this page."),
    }
    return load_functions(["unauthorized"], ns)["unauthorized"], state


class UnauthorizedHandler(unittest.TestCase):
    def test_json_caller_gets_401(self):
        handler, _ = build({"Accept": "application/json"})
        body, status = handler()
        self.assertEqual(status, 401)
        self.assertEqual(body[0], "json")
        self.assertIn("error", body[1])

    def test_xhr_caller_gets_401(self):
        handler, _ = build({"X-Requested-With": "XMLHttpRequest"})
        self.assertEqual(handler()[1], 401)

    def test_json_among_several_accepted_types(self):
        handler, _ = build({"Accept": "text/plain, application/json;q=0.9"})
        self.assertEqual(handler()[1], 401)

    def test_json_caller_is_not_flashed_a_message(self):
        handler, state = build({"Accept": "application/json"})
        handler()
        self.assertEqual(state["flashed"], [])

    def test_browser_is_redirected_to_login(self):
        handler, _ = build({"Accept": "text/html,application/xhtml+xml"})
        kind, target = handler()
        self.assertEqual(kind, "redirect")
        self.assertIn("login", target)

    def test_browser_keeps_the_destination(self):
        handler, _ = build({"Accept": "text/html"})
        self.assertIn("http://host/annotations", handler()[1])

    def test_wildcard_accept_is_treated_as_a_browser(self):
        # what a plain address-bar request sends
        handler, _ = build({"Accept": "*/*"})
        self.assertEqual(handler()[0], "redirect")

    def test_missing_accept_header_is_treated_as_a_browser(self):
        handler, _ = build({})
        self.assertEqual(handler()[0], "redirect")

    def test_browser_is_told_why(self):
        handler, state = build({"Accept": "text/html"})
        handler()
        self.assertEqual(len(state["flashed"]), 1)
        self.assertIn("log in", state["flashed"][0][0])


class ReadRoutesRequireLogin(unittest.TestCase):
    def setUp(self):
        self.routes = routes()

    def handlers_for(self, path, method):
        return [name for name, info in self.routes.items()
                if path in info["paths"] and method in info["methods"]]

    def test_both_read_routes_exist(self):
        for path in READ_ROUTES:
            self.assertTrue(self.handlers_for(path, "GET"), f"ruta GET {path} lipseste")

    def test_read_routes_require_login(self):
        for path in READ_ROUTES:
            for name in self.handlers_for(path, "GET"):
                self.assertIn("login_required", self.routes[name]["decorators"],
                              f"{name} ({path}) nu cere autentificare")

    def test_login_required_sits_under_the_route(self):
        # Flask only sees the decorator if it wraps the view before routing
        for path in READ_ROUTES:
            for name in self.handlers_for(path, "GET"):
                decs = self.routes[name]["decorators"]
                self.assertLess(next(i for i, d in enumerate(decs) if d.startswith("app.route")),
                                decs.index("login_required"), f"ordinea decoratorilor la {name}")

    def test_the_admin_pages_still_require_login(self):
        for name in ("admin_dashboard", "admin_error_levels"):
            self.assertIn("login_required", decorators_of(name), f"{name} nu cere autentificare")

    def test_error_level_writes_still_require_login(self):
        for name, info in self.routes.items():
            if "/error-levels" in " ".join(info["paths"]) and info["methods"] & {"POST", "PUT", "DELETE"}:
                self.assertIn("login_required", info["decorators"], f"{name} scrie fara autentificare")

    def test_the_public_pages_stay_public(self):
        for name in ("index", "health", "about"):
            self.assertNotIn("login_required", decorators_of(name), f"{name} nu trebuie sa ceara login")

    def test_rate_limits_survived_the_change(self):
        for path in READ_ROUTES:
            for name in self.handlers_for(path, "GET"):
                self.assertTrue(any("limiter.limit" in d for d in self.routes[name]["decorators"]),
                                f"{name} a ramas fara limita de rata")

    def test_the_set_of_open_routes_is_the_intended_one(self):
        """Anything new that lands here is a decision, not an accident."""
        expected = {
            "index", "health", "about", "login",   # pagini publice
            "translate", "diacritics",             # serviciul propriu-zis
            "get_error_levels",                    # citit de interfata publica
            "create_annotation",                   # trimiterea unei recenzii
            "update_annotation",                   # editarea, pazita de private_id
            "view_annotation",                     # link-ul de tip capability
            "request_email_verification",          # cere codul de confirmare
            "confirm_email_verification",          # confirma codul
        }
        open_routes = {name for name, info in self.routes.items()
                       if "login_required" not in info["decorators"]}
        self.assertEqual(open_routes, expected)

    def test_the_handler_is_registered_with_flask_login(self):
        self.assertIn("@login_manager.unauthorized_handler", source())


class SessionCookie(unittest.TestCase):
    """The session now carries the confirmed-address list, so it needs hardening."""

    def setUp(self):
        self.src = source()

    def test_script_cannot_read_the_cookie(self):
        self.assertIn("SESSION_COOKIE_HTTPONLY=True", self.src)

    def test_the_cookie_does_not_travel_cross_site(self):
        self.assertIn('SESSION_COOKIE_SAMESITE="Lax"', self.src)

    def test_production_sends_it_only_over_https(self):
        # TALISMAN is the flag the app already uses to mean "in production"
        self.assertIn("SESSION_COOKIE_SECURE=Config.TALISMAN", self.src)

    def test_the_confirmation_has_a_lifetime_we_control(self):
        # no Expires on the cookie means the browser decides, and they disagree
        self.assertIn("PERMANENT_SESSION_LIFETIME=timedelta(days=Config.VERIFICATION_SESSION_DAYS)", self.src)
        self.assertIn("session.permanent = True", self.src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
