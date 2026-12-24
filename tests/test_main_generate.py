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

    def test_passes_prompt_negative_prompt_and_size_to_generator(self):
        generate = mock.Mock(return_value=b"png-bytes")
        p1, p2, p3 = self._patches(generate)
        with p1, p2, p3:
            main.generate_static_asset(ASSET, self.tracker)
        generate.assert_called_once_with(
            prompt="a hero", negative_prompt="blur", width=512, height=512
        )

    def test_missing_negative_prompt_defaults_to_empty(self):
        generate = mock.Mock(return_value=b"png-bytes")
        asset = {k: v for k, v in ASSET.items() if k != "negative"}
        p1, p2, p3 = self._patches(generate)
        with p1, p2, p3:
            main.generate_static_asset(asset, self.tracker)
        self.assertEqual(generate.call_args.kwargs["negative_prompt"], "")

    def test_failure_records_attempt_number(self):
        p1, p2, p3 = self._patches(mock.Mock(side_effect=RuntimeError("boom")))
        with p1, p2, p3:
            self.assertFalse(main.generate_static_asset(ASSET, self.tracker))
            self.assertFalse(main.generate_static_asset(ASSET, self.tracker))
        self.assertTrue(self.tracker.is_failed("CHR-P01"))
        self.assertEqual(self.tracker.get_fail_count("CHR-P01"), 2)

    def test_bad_resolution_fails_the_asset_without_raising(self):
        generate = mock.Mock(return_value=b"x")
        p1, p2, p3 = self._patches(generate)
        with p1, p2, p3, mock.patch.object(
            main, "parse_resolution", side_effect=ValueError("bad resolution")
        ):
            self.assertFalse(main.generate_static_asset(ASSET, self.tracker))
        generate.assert_not_called()
        self.assertTrue(self.tracker.is_failed("CHR-P01"))

    def test_skips_asset_that_exceeded_max_retries(self):
        self.tracker.mark_failed("CHR-P01", "boom", config.MAX_RETRIES)
        generate = mock.Mock(return_value=b"x")
        p1, p2, p3 = self._patches(generate)
        with p1, p2, p3:
            self.assertFalse(main.generate_static_asset(ASSET, self.tracker))
        generate.assert_not_called()

    def test_asset_one_failure_short_of_the_limit_is_still_attempted(self):
        self.tracker.mark_failed("CHR-P01", "boom", config.MAX_RETRIES - 1)
        p1, p2, p3 = self._patches(mock.Mock(return_value=b"x"))
        with p1, p2, p3:
            self.assertTrue(main.generate_static_asset(ASSET, self.tracker))
        self.assertTrue(self.tracker.is_completed("CHR-P01"))
        self.assertFalse(self.tracker.is_failed("CHR-P01"))

    def test_completed_asset_is_not_regenerated(self):
        self.tracker.mark_completed("CHR-P01", "done.png")
        generate = mock.Mock()
        p1, p2, p3 = self._patches(generate)
        with p1, p2, p3:
            self.assertTrue(main.generate_static_asset(ASSET, self.tracker))
        generate.assert_not_called()


ANIM = {
    "id": "CHR-A01",
    "resolution": "512x512",
    "first_frame_prompt": "start pose",
    "last_frame_prompt": "end pose",
    "negative": "blur",
}


class GenerateAnimationAssetTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.tracker = ProgressTracker(os.path.join(self.tmp.name, "progress.json"))

    def _frame_path(self, asset, frame):
        return os.path.join(self.tmp.name, f"{asset['id']}_{frame}.png")

    def _run(self, generate):
        with mock.patch.object(main, "parse_resolution", return_value=(512, 512)), \
             mock.patch.object(main, "generate_image", generate), \
             mock.patch.object(main, "get_frame_path", self._frame_path), \
             mock.patch.object(main.time, "sleep"):
            return main.generate_animation_asset(ANIM, self.tracker)

    def test_saves_both_frames_and_marks_completed_with_last_frame(self):
        generate = mock.Mock(side_effect=[b"first", b"last"])
        self.assertTrue(self._run(generate))
        with open(self._frame_path(ANIM, "frame1"), "rb") as f:
            self.assertEqual(f.read(), b"first")
        with open(self._frame_path(ANIM, "frame2"), "rb") as f:
            self.assertEqual(f.read(), b"last")
        self.assertEqual(
            self.tracker.data["completed"]["CHR-A01"]["path"],
            self._frame_path(ANIM, "frame2"),
        )
        prompts = [c.kwargs["prompt"] for c in generate.call_args_list]
        self.assertEqual(prompts, ["start pose", "end pose"])

    def test_both_frames_use_negative_prompt_size_and_a_pause_between(self):
        generate = mock.Mock(side_effect=[b"first", b"last"])
        with mock.patch.object(main, "parse_resolution", return_value=(512, 256)), \
             mock.patch.object(main, "generate_image", generate), \
             mock.patch.object(main, "get_frame_path", self._frame_path), \
             mock.patch.object(main.time, "sleep") as sleep:
            self.assertTrue(main.generate_animation_asset(ANIM, self.tracker))
        for call in generate.call_args_list:
            self.assertEqual(call.kwargs["negative_prompt"], "blur")
            self.assertEqual((call.kwargs["width"], call.kwargs["height"]), (512, 256))
        sleep.assert_called_once_with(config.GEMINI_DELAY_SECONDS)

    def test_second_frame_failure_marks_asset_failed(self):
        generate = mock.Mock(side_effect=[b"first", RuntimeError("quota")])
        self.assertFalse(self._run(generate))
        self.assertFalse(self.tracker.is_completed("CHR-A01"))
        self.assertEqual(self.tracker.get_fail_count("CHR-A01"), 1)

    def test_bad_resolution_fails_the_animation_without_raising(self):
        generate = mock.Mock(return_value=b"x")
        with mock.patch.object(
            main, "parse_resolution", side_effect=ValueError("bad resolution")
        ), mock.patch.object(main, "generate_image", generate):
            self.assertFalse(main.generate_animation_asset(ANIM, self.tracker))
        generate.assert_not_called()
        self.assertTrue(self.tracker.is_failed("CHR-A01"))

    def test_first_frame_failure_stops_before_second_frame(self):
        generate = mock.Mock(side_effect=RuntimeError("quota"))
        self.assertFalse(self._run(generate))
        self.assertEqual(generate.call_count, 1)
        self.assertFalse(os.path.exists(self._frame_path(ANIM, "frame2")))
        self.assertEqual(self.tracker.get_fail_count("CHR-A01"), 1)

    def test_skips_animation_that_exceeded_max_retries(self):
        self.tracker.mark_failed("CHR-A01", "quota", config.MAX_RETRIES)
        generate = mock.Mock()
        self.assertFalse(self._run(generate))
        generate.assert_not_called()

    def test_completed_animation_is_not_regenerated(self):
        self.tracker.mark_completed("CHR-A01", "done.png")
        generate = mock.Mock()
        self.assertTrue(self._run(generate))
        generate.assert_not_called()


if __name__ == "__main__":
    unittest.main()
