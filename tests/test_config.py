import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config


class GetOutputFolderTest(unittest.TestCase):
    def folder(self, asset_id):
        return os.path.relpath(config.get_output_folder(asset_id), config.OUTPUT_DIR)

    def test_known_prefix(self):
        self.assertEqual(self.folder("CHR-P01"), os.path.join("section1_characters", "portraits"))

    def test_longest_prefix_wins(self):
        self.assertEqual(self.folder("BRD-BOO1"), os.path.join("section2_board", "doors"))
        self.assertEqual(self.folder("SS-01"), os.path.join("section8_promotional", "screenshots"))

    def test_unknown_prefix_falls_back_to_other(self):
        self.assertEqual(self.folder("ZZZ-99"), "other")

    def test_every_prefix_resolves_to_its_own_folder(self):
        # No prefix may be shadowed by a longer one that also matches it.
        for prefix, target in config.FOLDER_MAP.items():
            with self.subTest(prefix=prefix):
                self.assertEqual(self.folder(prefix + "01"), os.path.normpath(target))


if __name__ == "__main__":
    unittest.main()
