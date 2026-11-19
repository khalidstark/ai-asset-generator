import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
from file_manager import get_file_extension, get_save_path, save_image


class OutputFolderTest(unittest.TestCase):
    def test_longest_prefix_wins(self):
        # "CHR-MC" must not fall into the shorter "CHR-" style prefixes.
        folder = config.get_output_folder("CHR-MC01")
        self.assertTrue(folder.endswith(os.path.join("section1_characters", "stationed")))

    def test_unknown_prefix_goes_to_other(self):
        folder = config.get_output_folder("ZZZ-01")
        self.assertEqual(folder, os.path.join(config.OUTPUT_DIR, "other"))

    def test_screenshot_prefix_is_nested_under_promotional(self):
        folder = config.get_output_folder("SS-01")
        self.assertTrue(folder.endswith(os.path.join("section8_promotional", "screenshots")))


class FileExtensionTest(unittest.TestCase):
    def test_known_formats(self):
        self.assertEqual(get_file_extension({"format": "JPEG"}), ".jpg")
        self.assertEqual(get_file_extension({"format": "gif"}), ".gif")
        self.assertEqual(get_file_extension({"format": "SVG"}), ".svg")
        self.assertEqual(get_file_extension({"format": "MP4"}), ".mp4")

    def test_default_is_png(self):
        self.assertEqual(get_file_extension({}), ".png")
        self.assertEqual(get_file_extension({"format": "PNG-32"}), ".png")

    def test_save_path_uses_id_and_extension(self):
        path = get_save_path({"id": "UI-BTN01", "format": "PNG-32"})
        self.assertEqual(os.path.basename(path), "UI-BTN01.png")
        self.assertIn("section4_ui", path)


class SaveImageTest(unittest.TestCase):
    def test_creates_missing_parent_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "a", "b", "img.png")
            result = save_image(b"\x89PNG", target)
            self.assertEqual(result, target)
            with open(target, "rb") as f:
                self.assertEqual(f.read(), b"\x89PNG")


if __name__ == "__main__":
    unittest.main()
