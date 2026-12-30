import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import file_manager
from file_manager import create_full_hierarchy, ensure_directory, get_file_extension, get_frame_path, get_save_path, save_image, save_video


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


class FileExtensionCaseTest(unittest.TestCase):
    def test_format_with_extra_text_still_matches(self):
        self.assertEqual(get_file_extension({"format": "jpg (compressed)"}), ".jpg")
        self.assertEqual(get_file_extension({"format": "Animated GIF"}), ".gif")


class FileExtensionUnknownFormatTest(unittest.TestCase):
    def test_unrecognised_format_falls_back_to_png(self):
        self.assertEqual(get_file_extension({"format": "WEBP"}), ".png")


class SaveImageTest(unittest.TestCase):
    def test_creates_missing_parent_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "a", "b", "img.png")
            result = save_image(b"\x89PNG", target)
            self.assertEqual(result, target)
            with open(target, "rb") as f:
                self.assertEqual(f.read(), b"\x89PNG")


    def test_overwrites_an_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "img.png")
            save_image(b"old-and-longer", target)
            save_image(b"new", target)
            with open(target, "rb") as f:
                self.assertEqual(f.read(), b"new")


class SaveVideoTest(unittest.TestCase):
    def test_creates_missing_parent_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "v", "clip.mp4")
            self.assertEqual(save_video(b"mp4data", target), target)
            with open(target, "rb") as f:
                self.assertEqual(f.read(), b"mp4data")

    def test_overwrites_an_existing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "clip.mp4")
            save_video(b"old-and-longer", target)
            save_video(b"new", target)
            with open(target, "rb") as f:
                self.assertEqual(f.read(), b"new")


class FramePathTest(unittest.TestCase):
    def test_frame_path_is_inside_frames_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = config.OUTPUT_DIR
            try:
                config.OUTPUT_DIR = tmp
                path = get_frame_path({"id": "CHR-A01"}, "first")
            finally:
                config.OUTPUT_DIR = original
            self.assertEqual(os.path.basename(path), "CHR-A01_first.png")
            self.assertEqual(os.path.basename(os.path.dirname(path)), "frames")
            self.assertTrue(os.path.isdir(os.path.dirname(path)))

    def test_frame_path_for_section_animation_uses_its_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = config.OUTPUT_DIR
            try:
                config.OUTPUT_DIR = tmp
                path = get_frame_path({"id": "ANI-03"}, "last")
            finally:
                config.OUTPUT_DIR = original
            self.assertEqual(
                os.path.relpath(path, tmp),
                os.path.join("section6_animations", "frames", "ANI-03_last.png"),
            )


class CreateFullHierarchyTest(unittest.TestCase):
    def test_creates_every_section_folder_and_is_repeatable(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = file_manager.OUTPUT_DIR
            try:
                file_manager.OUTPUT_DIR = tmp
                create_full_hierarchy()
                create_full_hierarchy()  # second run must not fail
            finally:
                file_manager.OUTPUT_DIR = original
            for sub in ("section1_characters/portraits", "section4_ui/buttons", "other"):
                self.assertTrue(os.path.isdir(os.path.join(tmp, sub)), sub)

    def test_logs_where_the_hierarchy_was_created(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = file_manager.OUTPUT_DIR
            try:
                file_manager.OUTPUT_DIR = tmp
                with self.assertLogs("asset_generator", level="INFO") as logs:
                    create_full_hierarchy()
            finally:
                file_manager.OUTPUT_DIR = original
        self.assertIn(f"Created directory hierarchy at {tmp}", logs.output[0])

    def test_every_folder_map_target_is_precreated(self):
        with tempfile.TemporaryDirectory() as tmp:
            original = file_manager.OUTPUT_DIR
            try:
                file_manager.OUTPUT_DIR = tmp
                create_full_hierarchy()
            finally:
                file_manager.OUTPUT_DIR = original
            for sub in config.FOLDER_MAP.values():
                self.assertTrue(os.path.isdir(os.path.join(tmp, sub)), sub)


class EnsureDirectoryTest(unittest.TestCase):
    def test_creates_nested_directories(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "a", "b", "c")
            ensure_directory(target)
            self.assertTrue(os.path.isdir(target))

    def test_existing_directory_is_not_an_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            ensure_directory(tmp)
            self.assertTrue(os.path.isdir(tmp))


if __name__ == "__main__":
    unittest.main()
