"""Build and deployment wiring.

Two gaps lived here. The pull request had removed the model download from the
Dockerfile, so `make build` produced an image that crash-looped. And the
production compose file never passed the Turnstile keys, so verify_turnstile
fell through its "not configured" branch and accepted every submission.
"""

import os
import re
import subprocess
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from harness import REPO_ROOT, load_functions, repo_source, source  # noqa: E402

COMPOSE_FILES = ["docker-compose.yml", "docker-compose_build.yml"]
MODEL = "NLLB-rup-ron-eng-ct2-v2"


def build_verify(secret):
    posted = []

    def post(url, data=None, timeout=None):
        posted.append({"url": url, "data": data, "timeout": timeout})
        return types.SimpleNamespace(json=lambda: {"success": data.get("response") == "good"})

    ns = load_functions(["verify_turnstile"], {
        "app": types.SimpleNamespace(config={"TURNSTILE_SECRET_KEY": secret}),
        "http_requests": types.SimpleNamespace(post=post),
    })
    return ns["verify_turnstile"], posted


class Dockerfile(unittest.TestCase):
    def setUp(self):
        self.src = source("docker/Dockerfile")

    def test_the_model_is_downloaded(self):
        self.assertIn(f"wget https://github.com/senisioi/AroTranslate/releases/download/test0/{MODEL}.tar.gz", self.src)

    def test_the_archive_is_unpacked_and_removed(self):
        self.assertIn(f"tar -xvf {MODEL}.tar.gz", self.src)
        self.assertIn(f"rm {MODEL}.tar.gz", self.src)

    def test_the_download_happens_before_the_sources_are_copied(self):
        # otherwise every code change re-downloads 600 MB
        self.assertLess(self.src.index("wget https://github.com"), self.src.index("COPY . ."))

    def test_the_downloaded_name_matches_what_the_app_loads(self):
        for name in COMPOSE_FILES:
            self.assertIn(f"MODEL_LOAD_NAME={MODEL}", source(name), f"{name} incarca alt model")


class TurnstileWiring(unittest.TestCase):
    def test_both_compose_files_pass_the_keys(self):
        for name in COMPOSE_FILES:
            text = source(name)
            for key in ("TURNSTILE_SITE_KEY", "TURNSTILE_SECRET_KEY"):
                self.assertRegex(text, rf"{key}=\$\{{{key}\}}", f"{name} nu transmite {key}")

    def test_the_config_reads_both_keys(self):
        text = source("config.py")
        self.assertIn('TURNSTILE_SITE_KEY = os.getenv("TURNSTILE_SITE_KEY"', text)
        self.assertIn('TURNSTILE_SECRET_KEY = os.getenv("TURNSTILE_SECRET_KEY"', text)

    def test_a_missing_secret_is_logged_loudly(self):
        text = source()
        self.assertIn("if not Config.TURNSTILE_SECRET_KEY:", text)
        warning = re.search(r"logger\.warning\(\"SECURITY: TURNSTILE_SECRET_KEY[^\"]*\"\)", text)
        self.assertIsNotNone(warning, "lipseste avertismentul la pornire")

    def test_an_unconfigured_secret_accepts_everything(self):
        # the fail-open the warning above exists to announce
        verify, posted = build_verify("")
        self.assertTrue(verify("orice"))
        self.assertEqual(posted, [])

    def test_a_configured_secret_is_checked_against_cloudflare(self):
        verify, posted = build_verify("s3cret")
        self.assertTrue(verify("good"))
        self.assertEqual(len(posted), 1)
        self.assertIn("challenges.cloudflare.com", posted[0]["url"])
        self.assertEqual(posted[0]["data"]["secret"], "s3cret")
        self.assertEqual(posted[0]["timeout"], 5)

    def test_a_rejected_token_fails(self):
        verify, _ = build_verify("s3cret")
        self.assertFalse(verify("bad"))

    def test_the_site_key_reaches_both_templates(self):
        self.assertIn("turnstile_site_key=app.config[\"TURNSTILE_SITE_KEY\"]", source())
        self.assertIn("{{ turnstile_site_key }}", source("templates/index.html"))


class RepositoryHygiene(unittest.TestCase):
    def tracked(self):
        # from the repo root, so the whole tree is listed, not just deployment/
        out = subprocess.run(["git", "ls-files"], cwd=REPO_ROOT, capture_output=True, text=True)
        if out.returncode != 0:
            # inside the container the worktree's .git points outside it
            self.skipTest("git nu e utilizabil aici")
        return out.stdout.splitlines()

    def test_secrets_and_the_model_are_not_committed(self):
        files = self.tracked()
        self.assertFalse([f for f in files if os.path.basename(f) == ".env"], ".env a ajuns in git")
        self.assertFalse([f for f in files if MODEL + "/" in f], "modelul a ajuns in git")

    def test_both_are_ignored(self):
        ignored = repo_source(".gitignore")
        self.assertIn(".env", ignored)
        self.assertIn(MODEL, ignored)


if __name__ == "__main__":
    unittest.main(verbosity=2)
