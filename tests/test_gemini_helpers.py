import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# The helpers under test are pure; stub the Google SDK so the tests run
# without it installed.
if "google.genai" not in sys.modules:
    try:
        import google.genai  # noqa: F401
    except ImportError:
        google = types.ModuleType("google")
        genai = types.ModuleType("google.genai")
        genai.types = types.ModuleType("google.genai.types")
        genai.Client = object
        google.genai = genai
        sys.modules["google"] = google
        sys.modules["google.genai"] = genai
        sys.modules["google.genai.types"] = genai.types

from generators.gemini import _extract_retry_delay, parse_resolution


class ExtractRetryDelayTest(unittest.TestCase):
    def test_uses_server_delay_plus_buffer(self):
        self.assertEqual(_extract_retry_delay("Quota hit. Please retry in 12.5s."), 14.5)

    def test_integer_delay_and_case_insensitive(self):
        self.assertEqual(_extract_retry_delay("Retry In 30s"), 32.0)

    def test_defaults_to_45_seconds(self):
        self.assertEqual(_extract_retry_delay("429 RESOURCE_EXHAUSTED"), 45.0)


class ParseResolutionTest(unittest.TestCase):
    def test_parses_width_and_height(self):
        self.assertEqual(parse_resolution("1024x768"), (1024, 768))

    def test_uppercase_x(self):
        self.assertEqual(parse_resolution("512X512"), (512, 512))

    def test_invalid_raises(self):
        with self.assertRaises(ValueError):
            parse_resolution("big")


if __name__ == "__main__":
    unittest.main()
