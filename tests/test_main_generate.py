import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import config
import main
from progress import ProgressTracker

ASSET = {"id": "CHR-P01", "resolution": "512x512", "prompt": "a hero", "negative": "blur"}


class GenerateStaticAssetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tracker = ProgressTracker(os.path.join(self.tmp.name, "progress.json"))
        self.save_path = os.path.join(self.tmp.name, "out", "CHR-P01.png")

    def _patches(self, generate):
        return (
            mock.patch.object(main, "parse_resolution", return_value=(512, 512)),
            mock.patch.object(main, "generate_image", generate),
            mock.patch.object(main, "get_save_path", return_value=self.save_path),
        )

    def test_success_saves_file_and_marks_completed(self):
        p1, p2, p3 = self._patches(mock.Mock(return_value=b"png-bytes"))
        with p1, p2, p3:
            self.assertTrue(main.generate_static_asset(ASSET, self.tracker))
        with open(self.save_path, "rb") as f:
            self.assertEqual(f.read(), b"png-bytes")
        self.assertTrue(self.tracker.is_completed("CHR-P01"))

    def test_failure_records_attempt_number(self):
        p1, p2, p3 = self._patches(mock.Mock(side_effect=RuntimeError("boom")))
        with p1, p2, p3:
            self.assertFalse(main.generate_static_asset(ASSET, self.tracker))
            self.assertFalse(main.generate_static_asset(ASSET, self.tracker))
        self.assertTrue(self.tracker.is_failed("CHR-P01"))
        self.assertEqual(self.tracker.get_fail_count("CHR-P01"), 2)

    def test_skips_asset_that_exceeded_max_retries(self):
        self.tracker.mark_failed("CHR-P01", "boom", config.MAX_RETRIES)
        generate = mock.Mock(return_value=b"x")
        p1, p2, p3 = self._patches(generate)
        with p1, p2, p3:
            self.assertFalse(main.generate_static_asset(ASSET, self.tracker))
        generate.assert_not_called()

    def test_completed_asset_is_not_regenerated(self):
        self.tracker.mark_completed("CHR-P01", "done.png")
        generate = mock.Mock()
        p1, p2, p3 = self._patches(generate)
        with p1, p2, p3:
            self.assertTrue(main.generate_static_asset(ASSET, self.tracker))
        generate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
