"""The building blocks of the email verification code.

Six digits is only a million combinations, so everything around the code has to
carry its weight: the generator must be unpredictable, the stored form must not
be the code itself, and the comparison must not leak timing.
"""

import hashlib
import hmac
import os
import re
import secrets
import sys
import types
import unittest
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import Aborted, load_functions  # noqa: E402

NS = load_functions(
    ["normalize_email", "generate_verification_code", "hash_verification_code", "as_utc"],
    {
        "re": re, "secrets": secrets, "hmac": hmac, "hashlib": hashlib, "timezone": timezone,
        "app": types.SimpleNamespace(config={"SECRET_KEY": "test-secret"}),
    },
    constants=["EMAIL_PATTERN"],
)
normalize_email = NS["normalize_email"]
generate_verification_code = NS["generate_verification_code"]
hash_verification_code = NS["hash_verification_code"]
as_utc = NS["as_utc"]


class GenerateCode(unittest.TestCase):
    def test_always_six_digits(self):
        for _ in range(500):
            code = generate_verification_code()
            self.assertEqual(len(code), 6)
            self.assertTrue(code.isdigit())

    def test_covers_the_whole_range(self):
        for _ in range(200):
            self.assertTrue(0 <= int(generate_verification_code()) <= 999999)

    def test_small_numbers_keep_their_leading_zeros(self):
        # "42" would be a five-digit tell that the code is small
        self.assertTrue(all(len(generate_verification_code()) == 6 for _ in range(1000)))

    def test_codes_are_not_repeated_in_bulk(self):
        codes = {generate_verification_code() for _ in range(500)}
        self.assertGreater(len(codes), 450, "generatorul se repeta prea des")

    def test_uses_the_cryptographic_source(self):
        # a predictable generator would make every other defence pointless
        import ast
        from harness import tree
        src = next(ast.unparse(n) for n in ast.walk(tree())
                   if isinstance(n, ast.FunctionDef) and n.name == "generate_verification_code")
        self.assertIn("secrets.randbelow", src)
        self.assertNotIn("random.", src)


class HashCode(unittest.TestCase):
    def test_is_a_sha256_digest(self):
        digest = hash_verification_code("123456")
        self.assertEqual(len(digest), 64)
        int(digest, 16)

    def test_is_stable(self):
        self.assertEqual(hash_verification_code("123456"), hash_verification_code("123456"))

    def test_differs_per_code(self):
        self.assertNotEqual(hash_verification_code("123456"), hash_verification_code("123457"))

    def test_never_stores_the_code_itself(self):
        self.assertNotIn("123456", hash_verification_code("123456"))

    def test_is_keyed_by_the_application_secret(self):
        # without the key, a million digests could be precomputed offline
        other = load_functions(
            ["hash_verification_code"],
            {"hmac": hmac, "hashlib": hashlib,
             "app": types.SimpleNamespace(config={"SECRET_KEY": "another-secret"})},
        )["hash_verification_code"]
        self.assertNotEqual(hash_verification_code("123456"), other("123456"))

    def test_accepts_non_strings(self):
        self.assertEqual(hash_verification_code(123456), hash_verification_code("123456"))

    def test_comparison_is_constant_time(self):
        import ast
        from harness import tree
        src = next(ast.unparse(n) for n in ast.walk(tree())
                   if isinstance(n, ast.FunctionDef) and n.name == "confirm_email_verification")
        self.assertIn("hmac.compare_digest", src)


class NormalizeEmail(unittest.TestCase):
    def assertRejected(self, value):
        with self.assertRaises(Aborted) as ctx:
            normalize_email(value)
        self.assertEqual(ctx.exception.code, 400)

    def test_accepts_ordinary_addresses(self):
        for value in ("a@b.ro", "prenume.nume@example.com", "x+tag@sub.example.co.uk"):
            self.assertEqual(normalize_email(value), value.lower())

    def test_trims_and_lowercases(self):
        self.assertEqual(normalize_email("  Dimu@Gmail.COM  "), "dimu@gmail.com")

    def test_rejects_empty_values(self):
        for value in ("", "   ", None):
            self.assertRejected(value)

    def test_rejects_malformed_addresses(self):
        for value in ("nuestemail", "a@b", "@b.ro", "a@", "a b@c.ro", "a@b c.ro", "a@@b.ro"):
            self.assertRejected(value)

    def test_rejects_absurdly_long_addresses(self):
        self.assertRejected("x" * 250 + "@b.ro")

    def test_rejects_newlines(self):
        # a header-injection shape, even though the API sends JSON
        self.assertRejected("a@b.ro\nBcc: victim@c.ro")


class AsUtc(unittest.TestCase):
    def test_naive_values_are_read_as_utc(self):
        # pymongo hands back naive datetimes unless the client is tz-aware
        value = as_utc(datetime(2026, 1, 1, 12, 0, 0))
        self.assertEqual(value.tzinfo, timezone.utc)

    def test_aware_values_are_left_alone(self):
        original = datetime(2026, 1, 1, 12, 0, 0, tzinfo=timezone.utc)
        self.assertIs(as_utc(original), original)

    def test_the_result_can_be_compared_with_now(self):
        self.assertLess(as_utc(datetime(2020, 1, 1)), datetime.now(timezone.utc))


if __name__ == "__main__":
    unittest.main(verbosity=2)
