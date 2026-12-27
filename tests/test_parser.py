import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from parser import (
    extract_backtick_content,
    load_parsed_assets,
    parse_animation_blocks,
    parse_md_file,
    parse_vfx_blocks,
    save_parsed_assets,
)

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

    def test_next_line_double_quotes(self):
        lines = ["**PROMPT:**", '"quoted prompt"']
        self.assertEqual(extract_backtick_content(lines, 0), "quoted prompt")

    def test_next_line_unquoted_text(self):
        lines = ["**PROMPT:**", "plain prompt text"]
        self.assertEqual(extract_backtick_content(lines, 0), "plain prompt text")

    def test_stops_at_next_field(self):
        lines = ["**PROMPT:**", "", "**NEGATIVE:** `blurry`"]
        self.assertEqual(extract_backtick_content(lines, 0), "")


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

    def test_alternate_subject_labels_fill_subject(self):
        import tempfile

        labels = ["Card", "Cell Type", "Door Style", "Icon", "Expression"]
        body = "## Section 2: Board\n"
        for n, label in enumerate(labels, 1):
            body += f"**BRD-T{n}** | Gemini | 64x64 | PNG-32\n**{label}:** value {n}\n**PROMPT:** `p{n}`\n\n"
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "guide.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write(body)
            assets = parse_md_file(path)

        self.assertEqual([a["subject"] for a in assets], [f"value {n}" for n in range(1, 6)])


class ParseVfxBlocksTest(unittest.TestCase):
    def test_variants_get_suffixed_ids(self):
        content = "\n".join([
            "**VFX-01** | Gemini | PNG | PNG",
            "**Visual Description:** sparkle burst",
            "**REFERENCE IMAGE PROMPT (Scarer):** `purple sparks`",
            "**REFERENCE IMAGE PROMPT (Laugher):** `yellow sparks`",
            "**NEGATIVE:** `text`",
        ])
        assets = parse_vfx_blocks(content, "")
        self.assertEqual([a["id"] for a in assets], ["VFX-01-SCARER", "VFX-01-LAUGHER"])
        self.assertEqual(assets[1]["prompt"], "yellow sparks")
        self.assertEqual(assets[0]["negative"], "text")

    def test_single_prompt_keeps_plain_id(self):
        content = "**VFX-02** | Gemini | PNG | PNG\n**REFERENCE IMAGE PROMPT:** `smoke`"
        assets = parse_vfx_blocks(content, "")
        self.assertEqual([a["id"] for a in assets], ["VFX-02"])

    def test_block_stops_at_next_vfx_asset(self):
        content = "\n".join([
            "**VFX-04** | Gemini | PNG | PNG",
            "**REFERENCE IMAGE PROMPT:** `first`",
            "**VFX-05** | Gemini | PNG | PNG",
            "**Visual Description:** second effect",
            "**NEGATIVE:** `text`",
            "**REFERENCE IMAGE PROMPT:** `second`",
        ])
        assets = parse_vfx_blocks(content, "")
        self.assertEqual([x["id"] for x in assets], ["VFX-04", "VFX-05"])
        self.assertEqual(assets[0]["prompt"], "first")
        self.assertEqual(assets[0]["negative"], "")
        self.assertEqual(assets[0]["subject"], "")
        self.assertEqual(assets[1]["subject"], "second effect")
        self.assertEqual(assets[1]["negative"], "text")

    def test_description_and_fixed_metadata_are_filled_in(self):
        content = (
            "**VFX-03** | Gemini | PNG | PNG\n"
            "**Visual Description:** puff of smoke\n"
            "**REFERENCE IMAGE PROMPT:** `smoke`\n"
        )
        asset = parse_vfx_blocks(content, "")[0]
        self.assertEqual(asset["subject"], "puff of smoke")
        self.assertEqual(asset["resolution"], "512x512")
        self.assertEqual(asset["notes"], "VFX reference image")
        self.assertEqual(asset["type"], "static")


class ParseAnimationBlocksTest(unittest.TestCase):
    def test_requires_both_frames(self):
        header = "**CHR-A01** | Kling | 256x256 | GIF Animation"
        only_first = header + "\n**FIRST FRAME:** `start`"
        self.assertEqual(parse_animation_blocks(only_first), [])

        both = only_first + "\n**LAST FRAME:** `end`\n**Duration:** 2s"
        assets = parse_animation_blocks(both)
        self.assertEqual(len(assets), 1)
        self.assertEqual(assets[0]["type"], "animation")
        self.assertEqual(assets[0]["resolution"], "256x256")
        self.assertEqual(assets[0]["last_frame_prompt"], "end")
        self.assertEqual(assets[0]["duration"], "2s")

    def test_defaults_and_section_for_non_character_animation(self):
        content = "\n".join([
            "**FX-A01** | Kling | GIF",
            "**MOTION NOTES:** slow drift",
            "**FIRST FRAME:** `start`",
            "**LAST FRAME:** `end`",
        ])
        assets = parse_animation_blocks(content)
        self.assertEqual(len(assets), 1)
        self.assertEqual(assets[0]["resolution"], "512x512")
        self.assertEqual(assets[0]["section"], "Section 6: Animations")
        self.assertEqual(assets[0]["motion_notes"], "slow drift")

    def test_character_and_negative_are_read_and_block_stops_at_next_asset(self):
        content = "\n".join([
            "**CHR-A01** | Kling | 256x256 | GIF Animation",
            "**Character:** Scarer",
            "**FIRST FRAME:** `start`",
            "**LAST FRAME:** `end`",
            "**NEGATIVE:** `blurry`",
            "**CHR-A02** | Kling | 256x256 | GIF Animation",
            "**FIRST FRAME:** `other start`",
            "**LAST FRAME:** `other end`",
        ])
        assets = parse_animation_blocks(content)
        self.assertEqual([x["id"] for x in assets], ["CHR-A01", "CHR-A02"])
        self.assertEqual(assets[0]["character"], "Scarer")
        self.assertEqual(assets[0]["subject"], "Scarer")
        self.assertEqual(assets[0]["negative"], "blurry")
        self.assertEqual(assets[0]["section"], "Section 1: Character Art")
        self.assertEqual(assets[1]["first_frame_prompt"], "other start")
        self.assertEqual(assets[1]["negative"], "")


class ParseMdFileTests(unittest.TestCase):
    def _parse(self, text):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "guide.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write(text)
            return parse_md_file(path)

    def test_animation_block_is_merged_into_existing_asset(self):
        text = "\n".join([
            "## Section 1: Character Art",
            "**CHR-A01** | Kling | 256x256 | GIF Animation",
            "**FIRST FRAME:** `start`",
            "**LAST FRAME:** `end`",
        ])
        assets = self._parse(text)
        self.assertEqual(len(assets), 1)
        self.assertEqual(assets[0]["id"], "CHR-A01")
        self.assertEqual(assets[0]["type"], "animation")
        self.assertEqual(assets[0]["first_frame_prompt"], "start")
        self.assertEqual(assets[0]["last_frame_prompt"], "end")

    def test_duplicate_ids_are_kept_once(self):
        assets = self._parse(SAMPLE + "\n" + SAMPLE)
        ids = [a["id"] for a in assets]
        self.assertEqual(ids, ["CHR-P01", "CHR-P02"])

    def test_programmatic_asset_without_prompt_is_skipped(self):
        text = "## Section 2\n**BRD-T01** | Programmatic | 64x64 | PNG-32\n**NOTES:** drawn in code\n"
        self.assertEqual(self._parse(text), [])

    def test_section_and_subsection_are_recorded(self):
        assets = self._parse(SAMPLE)
        self.assertEqual(assets[0]["section"], "Section 1: Character Art")
        self.assertEqual(assets[0]["subsection"], "Portraits")

    def test_subject_labels_for_each_asset_kind(self):
        labels = ["Card", "Cell Type", "Door Style", "Icon", "Expression"]
        for label in labels:
            with self.subTest(label=label):
                text = (
                    "## Section 2\n"
                    "**BRD-T01** | Gemini | 64x64 | PNG-32\n"
                    f"**{label}:** the subject\n"
                    "**PROMPT:** `a prompt`\n"
                )
                self.assertEqual(self._parse(text)[0]["subject"], "the subject")

    def test_character_label_is_kept_apart_from_subject(self):
        text = (
            "## Section 1\n"
            "**CHR-E01** | Gemini | 64x64 | PNG-32\n"
            "**Character:** Scarer\n"
            "**Expression:** angry\n"
            "**PROMPT:** `an angry monster`\n"
        )
        asset = self._parse(text)[0]
        self.assertEqual(asset["character"], "Scarer")
        self.assertEqual(asset["subject"], "angry")

    def test_block_stops_at_next_asset(self):
        text = (
            "## Section 1\n"
            "**CHR-P01** | Gemini | 64x64 | PNG-32\n"
            "**PROMPT:** `first`\n"
            "\n"
            "**CHR-P02** | Gemini | 64x64 | PNG-32\n"
            "**PROMPT:** `second`\n"
            "**NEGATIVE:** `blurry`\n"
        )
        first, second = self._parse(text)
        self.assertEqual(first["prompt"], "first")
        self.assertEqual(first["negative"], "")
        self.assertEqual(second["prompt"], "second")
        self.assertEqual(second["negative"], "blurry")

    def test_frame_prompts_in_asset_block_make_it_an_animation(self):
        text = (
            "## Section 6\n"
            "**ANI-01** | Kling AI | 64x64 | GIF\n"
            "**FIRST FRAME:** `door closed`\n"
            "**LAST FRAME:** `door open`\n"
            "**MOTION NOTES:** swings wide\n"
            "**Duration:** 3s\n"
        )
        asset = self._parse(text)[0]
        self.assertEqual(asset["type"], "animation")
        self.assertEqual(asset["first_frame_prompt"], "door closed")
        self.assertEqual(asset["last_frame_prompt"], "door open")
        self.assertEqual(asset["motion_notes"], "swings wide")
        self.assertEqual(asset["duration"], "3s")

    def test_reference_image_prompt_fills_prompt(self):
        text = (
            "## Section 7\n"
            "**BRD-T05** | Gemini | 64x64 | PNG-32\n"
            "**REFERENCE IMAGE PROMPT:** `glowing tile`\n"
        )
        self.assertEqual(self._parse(text)[0]["prompt"], "glowing tile")

    def test_programmatic_asset_with_prompt_is_kept(self):
        text = (
            "## Section 2\n"
            "**BRD-T01** | Programmatic | 64x64 | PNG-32\n"
            "**PROMPT:** `reference tile`\n"
        )
        assets = self._parse(text)
        self.assertEqual([a["id"] for a in assets], ["BRD-T01"])
        self.assertEqual(assets[0]["prompt"], "reference tile")


class ParsedAssetsFileTests(unittest.TestCase):
    def test_guide_without_asset_blocks_gives_no_assets(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "guide.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("## Section 1: Notes\nJust prose, no assets here.\n")
            self.assertEqual(parse_md_file(path), [])

    def test_guide_with_windows_line_endings_parses_the_same(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "guide.md")
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(SAMPLE.replace("\n", "\r\n"))
            assets = parse_md_file(path)
        self.assertEqual([a["id"] for a in assets], ["CHR-P01", "CHR-P02"])
        self.assertEqual(assets[0]["prompt"], "a friendly monster portrait")
        self.assertEqual(assets[0]["notes"], "keep it simple")

    def test_save_overwrites_earlier_file(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "parsed.json")
            save_parsed_assets([{"id": "old"}], path)
            save_parsed_assets([{"id": "new"}], path)
            self.assertEqual(load_parsed_assets(path), [{"id": "new"}])

    def test_save_then_load_round_trips_non_ascii_text(self):
        import tempfile

        assets = [{"id": "c1", "type": "static", "prompt": "قطة \u2014 cat"}]
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "parsed.json")
            save_parsed_assets(assets, path)
            self.assertEqual(load_parsed_assets(path), assets)

    def test_load_missing_file_raises(self):
        import tempfile

        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(FileNotFoundError):
                load_parsed_assets(os.path.join(tmp, "missing.json"))


if __name__ == "__main__":
    unittest.main()
