"""The two verification routes, run as shipped against a fake repository.

Without a CAPTCHA on the request endpoint, the rate limits are the only thing
standing between the button and our 300-a-day quota, so each layer gets its own
check. The per-code attempt limit matters just as much: six digits is a million
combinations, which is not many.
"""

import hashlib
import hmac
import os
import re
import secrets
import sys
import types
import unittest
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Aborted, load_functions  # noqa: E402

HELPERS = ["normalize_email", "generate_verification_code", "hash_verification_code",
           "as_utc", "verified_emails", "mark_email_verified"]
ROUTES = ["request_email_verification", "confirm_email_verification"]


class FakeSession(dict):
    """Flask's session is a dict that also carries .permanent."""
    permanent = False


class FakeRepo:
    def __init__(self):
        self.docs = []
        self.seq = 0

    def insert_verification(self, email, code_hash, expires_at, purge_at):
        self.seq += 1
        doc = {"_id": self.seq, "email": email, "code_hash": code_hash, "attempts": 0,
               "created_at": datetime.now(timezone.utc), "expires_at": expires_at,
               "purge_at": purge_at}
        self.docs.append(doc)
        return doc

    def get_latest_verification(self, email):
        found = [d for d in self.docs if d["email"] == email]
        return found[-1] if found else None

    def increment_verification_attempts(self, document_id):
        for d in self.docs:
            if d["_id"] == document_id:
                d["attempts"] += 1
                return d
        return None

    def mark_verification_used(self, document_id):
        for d in self.docs:
            if d["_id"] == document_id:
                d["used"] = True
                d["code_hash"] = ""

    def count_verifications_since(self, since, email=None):
        return len([d for d in self.docs
                    if d["created_at"] >= since and (email is None or d["email"] == email)])


class Flow(unittest.TestCase):
    def build(self, **overrides):
        cfg = types.SimpleNamespace(EMAIL_RESEND_COOLDOWN=0, EMAIL_PER_ADDRESS_DAILY=10,
                                    EMAIL_DAILY_CAP=250, EMAIL_CODE_TTL=600, EMAIL_MAX_ATTEMPTS=5)
        for key, value in overrides.items():
            setattr(cfg, key, value)

        self.repo = FakeRepo()
        self.session = FakeSession()
        self.sent = []
        self.send_result = True
        self.request = types.SimpleNamespace(get_json=lambda silent=False: {})

        def send(to, code, lang="en"):
            self.sent.append({"to": to, "code": code, "lang": lang})
            return self.send_result

        self.ns = load_functions(HELPERS + ROUTES, {
            "re": re, "secrets": secrets, "hmac": hmac, "hashlib": hashlib,
            "datetime": datetime, "timedelta": timedelta, "timezone": timezone,
            "app": types.SimpleNamespace(config={"SECRET_KEY": "test-secret"}),
            "Config": cfg, "db_repo": self.repo, "session": self.session,
            "request": self.request, "jsonify": lambda payload: payload,
            "send_verification_code": send,
            "logger": types.SimpleNamespace(info=lambda *a: None, warning=lambda *a: None,
                                            error=lambda *a: None),
        }, constants=["EMAIL_PATTERN", "SUPPORTED_EMAIL_LANGS"])
        return cfg

    def setUp(self):
        self.build()

    def call(self, name, payload):
        self.request.get_json = lambda silent=False: payload
        return self.ns[name]()

    def ask(self, email="a@b.ro", **extra):
        return self.call("request_email_verification", dict(email=email, **extra))

    def confirm(self, code, email="a@b.ro"):
        return self.call("confirm_email_verification", {"email": email, "code": code})

    def assertAborts(self, code, fn, *args, **kwargs):
        with self.assertRaises(Aborted) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.code, code)

    # ---------- cererea codului ----------

    def test_a_request_sends_one_code(self):
        body, status = self.ask()
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "sent")
        self.assertEqual(len(self.sent), 1)
        self.assertEqual(self.sent[0]["to"], "a@b.ro")

    def test_the_code_is_stored_only_as_a_hash(self):
        self.ask()
        record = self.repo.get_latest_verification("a@b.ro")
        self.assertNotEqual(record["code_hash"], self.sent[0]["code"])
        self.assertEqual(record["attempts"], 0)

    def test_the_row_outlives_the_code(self):
        # expiry ends the code; the row stays for the rate accounting
        self.ask()
        record = self.repo.get_latest_verification("a@b.ro")
        self.assertGreater(record["purge_at"], record["expires_at"])

    def test_an_invalid_address_is_rejected_before_anything_is_stored(self):
        self.assertAborts(400, self.ask, "nuestemail")
        self.assertEqual(self.repo.docs, [])
        self.assertEqual(self.sent, [])

    def test_the_interface_language_reaches_the_message(self):
        for lang in ("ron", "en", "rup"):
            self.build()
            self.ask(lang=lang)
            self.assertEqual(self.sent[0]["lang"], lang)

    def test_an_unknown_language_falls_back_to_english(self):
        self.ask(lang="de")
        self.assertEqual(self.sent[0]["lang"], "en")

    def test_a_missing_language_falls_back_to_english(self):
        self.ask()
        self.assertEqual(self.sent[0]["lang"], "en")

    # ---------- limitele ----------

    def test_the_cooldown_blocks_an_immediate_second_code(self):
        self.build(EMAIL_RESEND_COOLDOWN=60)
        self.ask()
        self.assertAborts(429, self.ask)
        self.assertEqual(len(self.sent), 1)

    def test_a_different_address_is_not_caught_by_the_cooldown(self):
        self.build(EMAIL_RESEND_COOLDOWN=60)
        self.ask("a@b.ro")
        self.ask("c@d.ro")
        self.assertEqual(len(self.sent), 2)

    def test_the_per_address_daily_cap_applies(self):
        self.build(EMAIL_PER_ADDRESS_DAILY=3)
        for _ in range(3):
            self.ask()
        self.assertAborts(429, self.ask)
        self.assertEqual(len(self.sent), 3)

    def test_the_per_address_cap_does_not_block_other_people(self):
        self.build(EMAIL_PER_ADDRESS_DAILY=2)
        self.ask("a@b.ro")
        self.ask("a@b.ro")
        self.assertAborts(429, self.ask, "a@b.ro")
        self.ask("c@d.ro")  # unaffected
        self.assertEqual(len(self.sent), 3)

    def test_the_global_cap_protects_the_quota(self):
        self.build(EMAIL_DAILY_CAP=2)
        self.ask("a@b.ro")
        self.ask("c@d.ro")
        self.assertAborts(503, self.ask, "e@f.ro")
        self.assertEqual(len(self.sent), 2)

    def test_successful_confirmations_still_count_towards_the_cap(self):
        # the row is retired, not deleted, or the cap would undercount real sends
        self.build(EMAIL_DAILY_CAP=2)
        self.ask("a@b.ro")
        self.confirm(self.sent[-1]["code"], "a@b.ro")
        self.ask("c@d.ro")
        self.assertAborts(503, self.ask, "e@f.ro")

    def test_a_send_failure_is_reported_as_unavailable(self):
        self.send_result = False
        self.assertAborts(503, self.ask)

    def test_a_failed_send_still_counts(self):
        # otherwise a broken backend is a free way to hammer the endpoint
        self.send_result = False
        self.assertAborts(503, self.ask)
        self.assertEqual(self.repo.count_verifications_since(datetime.now(timezone.utc) - timedelta(days=1)), 1)

    # ---------- confirmarea ----------

    def test_the_right_code_confirms_the_address(self):
        self.ask()
        body, status = self.confirm(self.sent[0]["code"])
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "verified")
        self.assertIn("a@b.ro", self.session["verified_emails"])

    def test_a_wrong_code_is_rejected(self):
        self.ask()
        wrong = "000000" if self.sent[0]["code"] != "000000" else "111111"
        self.assertAborts(400, self.confirm, wrong)
        self.assertNotIn("verified_emails", self.session)

    def test_confirming_without_a_code_having_been_sent_fails(self):
        self.assertAborts(400, self.confirm, "123456")

    def test_an_expired_code_is_rejected(self):
        self.ask()
        self.repo.docs[-1]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=1)
        self.assertAborts(400, self.confirm, self.sent[0]["code"])

    def test_a_code_works_only_once(self):
        self.ask()
        code = self.sent[0]["code"]
        self.confirm(code)
        self.assertAborts(400, self.confirm, code)

    def test_every_attempt_is_counted(self):
        self.ask()
        for expected in (1, 2, 3):
            self.assertAborts(400, self.confirm, "000000")
            self.assertEqual(self.repo.docs[-1]["attempts"], expected)

    def test_attempts_run_out(self):
        self.build(EMAIL_MAX_ATTEMPTS=3)
        self.ask()
        code = self.sent[0]["code"]
        for _ in range(3):
            self.assertAborts(400, self.confirm, "000000")
        self.assertAborts(429, self.confirm, code)  # even the right code is too late

    def test_a_burnt_code_cannot_be_revived(self):
        self.build(EMAIL_MAX_ATTEMPTS=2)
        self.ask()
        code = self.sent[0]["code"]
        for _ in range(2):
            self.assertAborts(400, self.confirm, "000000")
        self.assertAborts(429, self.confirm, code)
        self.assertAborts(400, self.confirm, code)

    def test_a_new_code_supersedes_the_old_one(self):
        self.ask()
        first = self.sent[0]["code"]
        self.ask()
        second = self.sent[1]["code"]
        if first != second:
            self.assertAborts(400, self.confirm, first)
        self.confirm(second)
        self.assertIn("a@b.ro", self.session["verified_emails"])

    def test_the_address_is_matched_regardless_of_case(self):
        self.ask("A@B.ro")
        body, status = self.confirm(self.sent[0]["code"], "a@b.RO")
        self.assertEqual(status, 200)
        self.assertEqual(self.session["verified_emails"], ["a@b.ro"])

    def test_confirming_one_address_does_not_confirm_another(self):
        self.ask("a@b.ro")
        self.confirm(self.sent[0]["code"], "a@b.ro")
        self.assertEqual(self.ns["verified_emails"](), ["a@b.ro"])
        self.assertNotIn("c@d.ro", self.ns["verified_emails"]())

    def test_several_addresses_can_be_confirmed(self):
        for address in ("a@b.ro", "c@d.ro"):
            self.ask(address)
            self.confirm(self.sent[-1]["code"], address)
        self.assertEqual(sorted(self.session["verified_emails"]), ["a@b.ro", "c@d.ro"])

    def test_the_session_list_does_not_grow_without_bound(self):
        # it travels in a cookie on every request
        for i in range(15):
            address = f"user{i}@b.ro"
            self.ask(address)
            self.confirm(self.sent[-1]["code"], address)
        self.assertLessEqual(len(self.session["verified_emails"]), 10)
        self.assertIn("user14@b.ro", self.session["verified_emails"])

    def test_the_confirmation_is_given_a_lifetime_of_our_own(self):
        # without this the cookie lasts as long as the browser feels like
        self.ask()
        self.confirm(self.sent[-1]["code"])
        self.assertTrue(self.session.permanent)

    def test_a_failed_confirmation_does_not_start_a_session(self):
        self.ask()
        with self.assertRaises(Aborted):
            self.confirm("000000")
        self.assertFalse(self.session.permanent)

    def test_reconfirming_does_not_duplicate_the_entry(self):
        self.ask()
        self.confirm(self.sent[-1]["code"])
        self.ask()
        self.confirm(self.sent[-1]["code"])
        self.assertEqual(self.session["verified_emails"].count("a@b.ro"), 1)


class SubmitGate(unittest.TestCase):
    """POST /annotations is where an unconfirmed address must be turned away."""

    def build(self):
        self.saved = []
        self.session = FakeSession()
        self.request = types.SimpleNamespace(get_json=lambda silent=False: {})

        repo = types.SimpleNamespace(
            insert_annotation=lambda **kw: (self.saved.append(kw),
                                            {"id": "1", "private_id": "p"})[1],
        )
        self.ns = load_functions(
            ["normalize_email", "verified_emails", "mark_email_verified",
             "normalize_stars", "create_annotation"],
            {
                "re": re,
                "app": types.SimpleNamespace(config={"SECRET_KEY": "test-secret"}),
                "db_repo": repo, "session": self.session, "request": self.request,
                "jsonify": lambda payload: payload,
                "verify_turnstile": lambda token: True,
                "validate_annotation_levels": lambda annotations: None,
                "Annotation": lambda start, end, level: types.SimpleNamespace(
                    start=start, end=end, level=level),
                "logger": types.SimpleNamespace(info=lambda *a: None, warning=lambda *a: None,
                                                error=lambda *a: None),
            },
            constants=["EMAIL_PATTERN"],
        )

    def setUp(self):
        self.build()

    def submit(self, **extra):
        payload = {"original_text": "buna", "translated_text": "hello",
                   "annotations": [], "stars": 4, "feedback": "ok",
                   "input_language": "Romanian", "output_language": "English"}
        payload.update(extra)
        self.request.get_json = lambda silent=False: payload
        return self.ns["create_annotation"]()

    def assertAborts(self, code, fn, *args, **kwargs):
        with self.assertRaises(Aborted) as ctx:
            fn(*args, **kwargs)
        self.assertEqual(ctx.exception.code, code)

    def test_a_review_without_an_address_is_refused(self):
        # no feedback at all without a confirmed address
        self.assertAborts(400, self.submit)
        self.assertEqual(self.saved, [])

    def test_a_blank_address_is_refused(self):
        for blank in ("", "   ", None):
            self.build()
            self.assertAborts(400, self.submit, email=blank)
            self.assertEqual(self.saved, [])

    def test_nothing_is_stored_without_an_address(self):
        self.assertAborts(400, self.submit, feedback="pierdut")
        self.assertEqual(self.saved, [])

    def test_an_unconfirmed_address_is_refused(self):
        self.assertAborts(403, self.submit, email="cineva@example.com")
        self.assertEqual(self.saved, [])

    def test_a_confirmed_address_is_accepted_and_stored(self):
        self.session["verified_emails"] = ["cineva@example.com"]
        body, status = self.submit(email="cineva@example.com")
        self.assertEqual(status, 201)
        self.assertEqual(self.saved[0]["email"], "cineva@example.com")

    def test_confirming_one_address_does_not_let_another_through(self):
        # otherwise anyone could attach a review to someone else's address
        self.session["verified_emails"] = ["al-meu@example.com"]
        self.assertAborts(403, self.submit, email="victima@example.com")
        self.assertEqual(self.saved, [])

    def test_capitalisation_does_not_defeat_the_gate(self):
        self.session["verified_emails"] = ["cineva@example.com"]
        body, status = self.submit(email="CineVa@Example.COM")
        self.assertEqual(status, 201)
        self.assertEqual(self.saved[0]["email"], "cineva@example.com")

    def test_a_malformed_address_is_rejected_outright(self):
        self.assertAborts(400, self.submit, email="nuestemail")

    def test_the_stored_address_is_the_normalised_one(self):
        self.session["verified_emails"] = ["cineva@example.com"]
        self.submit(email="  CINEVA@example.com  ")
        self.assertEqual(self.saved[0]["email"], "cineva@example.com")


if __name__ == "__main__":
    unittest.main(verbosity=2)
