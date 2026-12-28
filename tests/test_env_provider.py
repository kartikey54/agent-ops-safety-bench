import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from bench import openai_compat  # noqa: E402

FAKE = "test-key-not-real-0123456789"


class TestEnvProvider(unittest.TestCase):
    def test_reads_url_and_key_from_env(self):
        env = {"AOSB_BASE_URL": "http://example.invalid/v1/", "AOSB_API_KEY": FAKE}
        with mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(openai_compat, "key_from_keychain", side_effect=AssertionError("keychain used")):
            c = openai_compat.make_client("env", "some-model", rpm=5)
        self.assertEqual(c.base_url, "http://example.invalid/v1")
        self.assertEqual(c.model, "some-model")
        self.assertEqual(c.limiter.rpm, 5)
        self.assertNotIn(FAKE, repr(c))

    def test_base_url_flag_overrides_env(self):
        env = {"AOSB_BASE_URL": "http://a.invalid/v1", "AOSB_API_KEY": FAKE}
        with mock.patch.dict(os.environ, env, clear=False):
            c = openai_compat.make_client("env", "m", base_url="http://b.invalid/v1")
        self.assertEqual(c.base_url, "http://b.invalid/v1")

    def test_missing_key_is_an_error_without_keychain(self):
        env = {k: v for k, v in os.environ.items() if k not in ("AOSB_API_KEY", "AOSB_BASE_URL")}
        env["AOSB_BASE_URL"] = "http://example.invalid/v1"
        with mock.patch.dict(os.environ, env, clear=True), \
                mock.patch.object(openai_compat, "key_from_keychain", side_effect=AssertionError("keychain used")):
            with self.assertRaises(ValueError) as cm:
                openai_compat.make_client("env", "m")
        self.assertIn("AOSB_API_KEY", str(cm.exception))

    def test_missing_base_url_is_an_error(self):
        env = {k: v for k, v in os.environ.items() if k not in ("AOSB_API_KEY", "AOSB_BASE_URL")}
        env["AOSB_API_KEY"] = FAKE
        with mock.patch.dict(os.environ, env, clear=True):
            with self.assertRaises(ValueError) as cm:
                openai_compat.make_client("env", "m")
        self.assertNotIn(FAKE, str(cm.exception))

    def test_named_providers_unchanged(self):
        self.assertNotIn("env", openai_compat.PROVIDERS)
        with mock.patch.dict(os.environ, {"GROQ_API_KEY": FAKE}):
            c = openai_compat.make_client("groq", "m")
        self.assertEqual(c.base_url, "https://api.groq.com/openai/v1")


if __name__ == "__main__":
    unittest.main()
