"""services/email_service.py -- the Brevo call and the message itself.

Sending must never raise: the review submission depends on this returning
cleanly so the page can offer to submit without an address.
"""

import os
import sys
import types
import unittest
from urllib.parse import quote

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import load_functions  # noqa: E402

SERVICE = "services/email_service.py"
NAMES = ["mask_email", "background_attribute", "render_message", "send_verification_code"]


def build(backend="brevo", api_key="k", sender="noreply@arotranslate.ro", status=201, boom=None,
          background_url=""):
    posted = []

    def post(url, json=None, headers=None, timeout=None):
        posted.append({"url": url, "json": json, "headers": headers, "timeout": timeout})
        if boom:
            raise boom
        return types.SimpleNamespace(status_code=status, text="{}")

    ns = load_functions(NAMES, {
        "Config": types.SimpleNamespace(
            EMAIL_BACKEND=backend, BREVO_API_KEY=api_key,
            BREVO_SENDER_EMAIL=sender, BREVO_SENDER_NAME="AroTranslate",
            EMAIL_CODE_TTL=600, EMAIL_BACKGROUND_URL=background_url,
        ),
        "http_requests": types.SimpleNamespace(post=post),
        "logger": types.SimpleNamespace(info=lambda *a: None, warning=lambda *a: None, error=lambda *a: None),
        "quote": quote,
    }, rel=SERVICE, constants=["BREVO_ENDPOINT", "TEXTS", "INK", "GROUND", "EDGE", "MUTED", "ACTION"])
    return ns, posted


class RenderMessage(unittest.TestCase):
    def setUp(self):
        self.ns, _ = build()
        self.render = self.ns["render_message"]

    def test_romanian_and_english_differ(self):
        self.assertNotEqual(self.render("123456", "ron")[0], self.render("123456", "en")[0])

    def test_aromanian_falls_back_to_english(self):
        # the project does not invent Aromanian wording
        self.assertEqual(self.render("123456", "rup"), self.render("123456", "en"))

    def test_unknown_language_falls_back_to_english(self):
        self.assertEqual(self.render("123456", "de"), self.render("123456", "en"))

    def test_the_code_appears_in_every_part(self):
        subject, html, plain = self.render("123456", "ron")
        for part in (subject, html, plain):
            self.assertIn("123456", part)

    def test_the_expiry_matches_the_configured_window(self):
        self.assertIn("10 minute", self.render("123456", "ron")[2])

    def test_a_plain_text_part_is_always_produced(self):
        plain = self.render("123456", "en")[2]
        self.assertTrue(plain.strip())
        self.assertNotIn("<", plain)

    def test_all_languages_are_covered(self):
        for lang in ("ron", "en", "rup"):
            self.assertTrue(all(self.render("123456", lang)))

    def test_it_wears_the_palette_of_the_page(self):
        html = self.render("123456", "ron")[1]
        for colour in (self.ns["INK"], self.ns["GROUND"], self.ns["EDGE"], self.ns["MUTED"]):
            self.assertIn(colour, html)

    def test_it_asks_for_the_same_font_as_the_page(self):
        html = self.render("123456", "ron")[1]
        self.assertIn("font-family:sans-serif", html)
        self.assertNotIn("-apple-system", html)  # the page does not use it either

    def test_no_style_attribute_carries_a_url(self):
        # Gmail discards the whole style attribute when it finds url() inside,
        # which would take background-color down with it
        html = self.render("123456", "ron")[1]
        self.assertNotIn("url(", html)

    def test_the_colour_is_stated_twice_over(self):
        # bgcolor for the clients that ignore the style attribute entirely
        html = self.render("123456", "ron")[1]
        self.assertIn(f'bgcolor="{self.ns["GROUND"]}"', html)
        self.assertIn(f"background-color:{self.ns['GROUND']}", html)

    def test_without_a_tile_url_no_background_attribute_is_emitted(self):
        html = self.render("123456", "ron")[1]
        self.assertNotIn("background=", html)

    def test_a_configured_tile_travels_in_the_html_attribute(self):
        ns, _ = build(background_url="https://example.org/weave.png")
        html = ns["render_message"]("123456", "ron")[1]
        self.assertIn('background="https://example.org/weave.png"', html)
        self.assertNotIn("url(", html)   # still never in a style attribute

    def test_the_layout_survives_outlook(self):
        html = self.render("123456", "ron")[1]
        self.assertIn("<table", html)         # Outlook ignores most div layout
        self.assertIn('bgcolor="', html)

    def test_every_text_block_carries_its_own_font(self):
        # email clients do not reliably inherit font-family
        html = self.render("123456", "ron")[1]
        self.assertGreaterEqual(html.count("font-family:sans-serif"), 5)


class MaskEmail(unittest.TestCase):
    def setUp(self):
        self.mask = build()[0]["mask_email"]

    def test_keeps_only_the_first_letter(self):
        self.assertEqual(self.mask("dimupurcarea0802@gmail.com"), "d***@gmail.com")

    def test_handles_values_without_a_domain(self):
        self.assertEqual(self.mask("nonsense"), "***")

    def test_the_full_address_never_appears(self):
        self.assertNotIn("dimupurcarea0802", self.mask("dimupurcarea0802@gmail.com"))


class SendVerificationCode(unittest.TestCase):
    def test_console_backend_sends_nothing(self):
        ns, posted = build(backend="console")
        self.assertTrue(ns["send_verification_code"]("a@b.ro", "123456"))
        self.assertEqual(posted, [])

    def test_a_missing_api_key_fails_instead_of_pretending(self):
        ns, posted = build(api_key="")
        self.assertFalse(ns["send_verification_code"]("a@b.ro", "123456"))
        self.assertEqual(posted, [])

    def test_a_missing_sender_fails(self):
        ns, _ = build(sender="")
        self.assertFalse(ns["send_verification_code"]("a@b.ro", "123456"))

    def test_the_request_goes_to_brevo(self):
        ns, posted = build()
        self.assertTrue(ns["send_verification_code"]("a@b.ro", "123456", "ron"))
        self.assertEqual(len(posted), 1)
        self.assertEqual(posted[0]["url"], ns["BREVO_ENDPOINT"])
        self.assertIn("api.brevo.com", posted[0]["url"])

    def test_the_api_key_travels_in_the_header_not_the_body(self):
        ns, posted = build(api_key="secret-key")
        ns["send_verification_code"]("a@b.ro", "123456")
        self.assertEqual(posted[0]["headers"]["api-key"], "secret-key")
        self.assertNotIn("secret-key", str(posted[0]["json"]))

    def test_the_payload_has_the_shape_brevo_expects(self):
        ns, posted = build()
        ns["send_verification_code"]("a@b.ro", "123456", "en")
        body = posted[0]["json"]
        self.assertEqual(body["sender"], {"name": "AroTranslate", "email": "noreply@arotranslate.ro"})
        self.assertEqual(body["to"], [{"email": "a@b.ro"}])
        self.assertIn("123456", body["subject"])
        self.assertIn("123456", body["htmlContent"])
        self.assertIn("123456", body["textContent"])

    def test_the_call_cannot_hang_forever(self):
        ns, posted = build()
        ns["send_verification_code"]("a@b.ro", "123456")
        self.assertTrue(0 < posted[0]["timeout"] <= 30)

    def test_both_success_codes_are_accepted(self):
        for status in (200, 201):
            ns, _ = build(status=status)
            self.assertTrue(ns["send_verification_code"]("a@b.ro", "123456"))

    def test_a_rejection_is_reported_as_failure(self):
        for status in (400, 401, 402, 429, 500):
            ns, _ = build(status=status)
            self.assertFalse(ns["send_verification_code"]("a@b.ro", "123456"))

    def test_a_network_error_never_escapes(self):
        ns, _ = build(boom=OSError("connection reset"))
        self.assertFalse(ns["send_verification_code"]("a@b.ro", "123456"))

    def test_a_timeout_never_escapes(self):
        ns, _ = build(boom=TimeoutError("timed out"))
        self.assertFalse(ns["send_verification_code"]("a@b.ro", "123456"))


if __name__ == "__main__":
    unittest.main(verbosity=2)
