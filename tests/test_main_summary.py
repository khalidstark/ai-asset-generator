import logging
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main
from progress import ProgressTracker


class RunGenerationCountsTest(unittest.TestCase):
    def test_static_only_ignores_completed_animations(self):
        assets = [
            {"id": "A1", "type": "static"},
            {"id": "A2", "type": "static"},
            {"id": "N1", "type": "animation"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            tracker.mark_completed("A1", "a1.png")
            tracker.mark_completed("A2", "a2.png")
            tracker.mark_completed("N1", "n1.png")
            with self.assertLogs("asset_generator", level=logging.INFO) as logs:
                main.run_generation(assets, tracker, static_only=True)
        text = "\n".join(logs.output)
        self.assertIn("Already completed: 2", text)
        self.assertIn("Remaining: 0", text)

    def test_final_summary_counts_only_assets_in_this_run(self):
        assets = [
            {"id": "A1", "type": "static"},
            {"id": "A2", "type": "static"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            tracker.mark_completed("A1", "a1.png")
            tracker.mark_completed("A2", "a2.png")
            with self.assertLogs("asset_generator", level=logging.INFO) as logs:
                main.run_generation(assets, tracker, single_asset="A2")
        self.assertIn("Completed: 1/1", "\n".join(logs.output))

    def test_final_summary_counts_only_failures_in_this_run(self):
        assets = [
            {"id": "A1", "type": "static"},
            {"id": "A2", "type": "static"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            tracker.mark_failed("A1", "boom", 3)
            tracker.mark_completed("A2", "a2.png")
            with self.assertLogs("asset_generator", level=logging.INFO) as logs:
                main.run_generation(assets, tracker, single_asset="A2")
        text = "\n".join(logs.output)
        self.assertIn("Failed:    0", text)
        self.assertNotIn("--retry-failed", text)

    def test_unknown_single_asset_logs_error_and_generates_nothing(self):
        assets = [{"id": "A1", "type": "static"}]
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            with mock.patch.object(main, "generate_static_asset") as gen:
                with self.assertLogs("asset_generator", level=logging.ERROR) as logs:
                    main.run_generation(assets, tracker, single_asset="MISSING")
        gen.assert_not_called()
        self.assertIn("MISSING not found", "\n".join(logs.output))

    def test_single_asset_only_generates_that_asset(self):
        assets = [
            {"id": "A1", "type": "static"},
            {"id": "A2", "type": "static"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            with mock.patch.object(main, "generate_static_asset", return_value=True) as gen, \
                    mock.patch.object(main.time, "sleep"):
                main.run_generation(assets, tracker, single_asset="A2")
        self.assertEqual([c.args[0]["id"] for c in gen.call_args_list], ["A2"])

    def test_animations_only_skips_static_assets(self):
        assets = [
            {"id": "A1", "type": "static"},
            {"id": "N1", "type": "animation"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            with mock.patch.object(main, "generate_static_asset") as static, \
                    mock.patch.object(main, "generate_animation_asset", return_value=True) as anim, \
                    mock.patch.object(main.time, "sleep"):
                main.run_generation(assets, tracker, animations_only=True)
        static.assert_not_called()
        self.assertEqual([c.args[0]["id"] for c in anim.call_args_list], ["N1"])

    def test_without_filters_static_images_run_before_animations(self):
        assets = [
            {"id": "N1", "type": "animation"},
            {"id": "A1", "type": "static"},
        ]
        order = []
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            with mock.patch.object(
                    main, "generate_static_asset",
                    side_effect=lambda a, t: order.append(a["id"]) or True), \
                    mock.patch.object(
                        main, "generate_animation_asset",
                        side_effect=lambda a, t: order.append(a["id"]) or True), \
                    mock.patch.object(main.time, "sleep"):
                main.run_generation(assets, tracker)
        self.assertEqual(order, ["A1", "N1"])

    def test_failed_asset_waits_retry_delay_instead_of_normal_delay(self):
        assets = [{"id": "A1", "type": "static"}]
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            with mock.patch.object(main, "generate_static_asset", return_value=False), \
                    mock.patch.object(main.time, "sleep") as sleep:
                main.run_generation(assets, tracker)
        sleep.assert_called_once_with(main.config.RETRY_DELAY_SECONDS)


    def test_summary_suggests_retry_only_when_something_failed(self):
        assets = [{"id": "A1", "type": "static"}]
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            tracker.mark_failed("A1", "boom", 1)
            with mock.patch.object(main, "generate_static_asset", return_value=False), \
                    mock.patch.object(main.time, "sleep"), \
                    self.assertLogs("asset_generator", level=logging.INFO) as logs:
                main.run_generation(assets, tracker)
            self.assertIn("python main.py --retry-failed", "\n".join(logs.output))

        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            tracker.mark_completed("A1", "a1.png")
            with self.assertLogs("asset_generator", level=logging.INFO) as logs:
                main.run_generation(assets, tracker)
            self.assertNotIn("--retry-failed", "\n".join(logs.output))

    def test_successful_static_asset_waits_gemini_delay(self):
        assets = [{"id": "A1", "type": "static"}]
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            with mock.patch.object(main, "generate_static_asset", return_value=True), \
                    mock.patch.object(main.time, "sleep") as sleep:
                main.run_generation(assets, tracker)
        sleep.assert_called_once_with(main.config.GEMINI_DELAY_SECONDS)

    def test_completed_assets_are_skipped_without_waiting(self):
        assets = [
            {"id": "A1", "type": "static"},
            {"id": "N1", "type": "animation"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            tracker.mark_completed("A1", "a1.png")
            tracker.mark_completed("N1", "n1.png")
            with mock.patch.object(main, "generate_static_asset") as static, \
                    mock.patch.object(main, "generate_animation_asset") as anim, \
                    mock.patch.object(main.time, "sleep") as sleep:
                main.run_generation(assets, tracker)
        static.assert_not_called()
        anim.assert_not_called()
        sleep.assert_not_called()

    def test_successful_animation_waits_kling_delay(self):
        assets = [{"id": "N1", "type": "animation"}]
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            with mock.patch.object(main, "generate_animation_asset", return_value=True), \
                    mock.patch.object(main.time, "sleep") as sleep:
                main.run_generation(assets, tracker)
        sleep.assert_called_once_with(main.config.KLING_DELAY_SECONDS)


class ShowStatusTest(unittest.TestCase):
    def _status_output(self, assets, tracker):
        import io
        from contextlib import redirect_stdout
        buf = io.StringIO()
        with redirect_stdout(buf):
            main.show_status(assets, tracker)
        return buf.getvalue()

    def test_counts_completed_static_and_animation_separately(self):
        assets = [
            {"id": "A1", "type": "static"},
            {"id": "A2", "type": "static"},
            {"id": "N1", "type": "animation"},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            tracker.mark_completed("A1", "a1.png")
            out = self._status_output(assets, tracker)
        self.assertIn("Total assets:     3", out)
        self.assertIn("Static images:  1/2", out)
        self.assertIn("Animations:     0/1", out)
        self.assertNotIn("Failed assets:", out)

    def test_lists_failed_assets_with_truncated_error(self):
        assets = [{"id": "A1", "type": "static"}]
        with tempfile.TemporaryDirectory() as tmp:
            tracker = ProgressTracker(os.path.join(tmp, "progress.json"))
            tracker.mark_failed("A1", "x" * 200, attempt=2)
            out = self._status_output(assets, tracker)
        self.assertIn("Failed:         1", out)
        self.assertIn("Failed assets:", out)
        self.assertIn("  A1: " + "x" * 80, out)
        self.assertNotIn("x" * 81, out)


if __name__ == "__main__":
    unittest.main()
