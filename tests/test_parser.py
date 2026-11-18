import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from parser import extract_backtick_content, parse_md_file

SAMPLE = """## Section 1: Character Art
### Portraits
**CHR-P01** | Gemini | 512x512 | PNG-32
**Subject:** A scarer
**PROMPT:** `a friendly monster portrait`
**NEGATIVE:** `blurry`
**NOTES:** keep it simple

**CHR-P02** | Gemini | 512x512 | PNG-32
**PROMPT:** `second portrait`
"""


class ExtractBacktickTest(unittest.TestCase):
    def test_inline(self):
        self.assertEqual(extract_backtick_content(["**PROMPT:** `hello`"], 0), "hello")

    def test_next_line(self):
        lines = ["**PROMPT:**", "`multi line prompt`"]
        self.assertEqual(extract_backtick_content(lines, 0), "multi line prompt")

    def test_missing_returns_empty(self):
        self.assertEqual(extract_backtick_content(["**PROMPT:**"], 0), "")


class ParseMdFileTest(unittest.TestCase):
    def test_parses_blocks(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "guide.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write(SAMPLE)
            assets = parse_md_file(path)

        self.assertEqual([a["id"] for a in assets], ["CHR-P01", "CHR-P02"])
        first = assets[0]
        self.assertEqual(first["prompt"], "a friendly monster portrait")
        self.assertEqual(first["negative"], "blurry")
        self.assertEqual(first["subject"], "A scarer")
        self.assertEqual(first["resolution"], "512x512")
        self.assertEqual(first["type"], "static")
        self.assertEqual(first["subsection"], "Portraits")
        self.assertNotIn("_end_line", first)


if __name__ == "__main__":
    unittest.main()
