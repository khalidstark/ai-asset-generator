import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# The helper under test is pure; stub the Google SDK so the tests run
# without it installed.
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

from generators.veo import _parse_duration


class ParseDurationTest(unittest.TestCase):
    def test_plain_number(self):
        self.assertEqual(_parse_duration("6"), 6)

    def test_number_with_unit(self):
        self.assertEqual(_parse_duration("7 seconds"), 7)

    def test_decimal_is_truncated(self):
        self.assertEqual(_parse_duration("6.9"), 6)

    def test_clamped_to_supported_range(self):
        self.assertEqual(_parse_duration("2"), 5)
        self.assertEqual(_parse_duration("30"), 8)

    def test_unparseable_defaults_to_five(self):
        self.assertEqual(_parse_duration("long"), 5)
        self.assertEqual(_parse_duration(""), 5)

    def test_infinity_defaults_to_five(self):
        self.assertEqual(_parse_duration("inf"), 5)


if __name__ == "__main__":
    unittest.main()
