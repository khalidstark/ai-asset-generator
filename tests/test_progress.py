import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from progress import ProgressTracker


class ProgressTrackerTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.tmp.name, "progress.json")

    def tearDown(self):
        self.tmp.cleanup()

    def test_new_tracker_is_empty(self):
        tracker = ProgressTracker(self.path)
        summary = tracker.summary()
        self.assertEqual(summary["completed"], 0)
        self.assertEqual(summary["failed"], 0)

    def test_mark_completed_persists_and_resumes(self):
        tracker = ProgressTracker(self.path)
        tracker.mark_completed("CHR-P01", "out/CHR-P01.png")
        self.assertTrue(tracker.is_completed("CHR-P01"))

        resumed = ProgressTracker(self.path)
        self.assertTrue(resumed.is_completed("CHR-P01"))
        self.assertFalse(resumed.is_completed("CHR-P02"))

    def test_progress_file_missing_sections_still_works(self):
        with open(self.path, "w") as f:
            json.dump({}, f)
        tracker = ProgressTracker(self.path)
        self.assertFalse(tracker.is_completed("A1"))
        self.assertEqual(tracker.get_fail_count("A1"), 0)
        tracker.mark_failed("A1", "boom", 1)
        tracker.mark_completed("A1", "out/A1.png")
        self.assertEqual(tracker.summary()["completed"], 1)
        self.assertEqual(tracker.summary()["failed"], 0)

    def test_corrupt_progress_file_is_set_aside(self):
        with open(self.path, "w") as f:
            f.write("{not json")
        tracker = ProgressTracker(self.path)
        self.assertEqual(tracker.summary()["completed"], 0)
        self.assertTrue(os.path.exists(self.path + ".corrupt"))

    def test_corrupt_progress_file_is_reported_in_the_log(self):
        with open(self.path, "w") as f:
            f.write("{not json")
        with self.assertLogs("asset_generator", level="WARNING") as logs:
            ProgressTracker(self.path)
        self.assertIn(self.path + ".corrupt", logs.output[0])

    def test_non_object_progress_file_is_set_aside(self):
        with open(self.path, "w") as f:
            json.dump([1, 2], f)
        tracker = ProgressTracker(self.path)
        self.assertEqual(tracker.summary()["completed"], 0)
        with open(self.path + ".corrupt") as f:
            self.assertEqual(json.load(f), [1, 2])

    def test_completing_clears_earlier_failure(self):
        tracker = ProgressTracker(self.path)
        tracker.mark_failed("CHR-P01", "429", attempt=1)
        self.assertTrue(tracker.is_failed("CHR-P01"))
        tracker.mark_completed("CHR-P01", "out/CHR-P01.png")
        self.assertFalse(tracker.is_failed("CHR-P01"))

    def test_fail_count_and_long_error_truncated(self):
        tracker = ProgressTracker(self.path)
        self.assertEqual(tracker.get_fail_count("X"), 0)
        tracker.mark_failed("X", "e" * 1000, attempt=2)
        self.assertEqual(tracker.get_fail_count("X"), 2)
        with open(self.path) as f:
            saved = json.load(f)
        self.assertEqual(len(saved["failed"]["X"]["error"]), 500)

    def test_reset_failed_keeps_completed(self):
        tracker = ProgressTracker(self.path)
        tracker.mark_completed("A", "a.png")
        tracker.mark_failed("B", "boom", attempt=3)
        tracker.reset_failed()
        self.assertFalse(tracker.is_failed("B"))
        self.assertTrue(tracker.is_completed("A"))

    def test_reset_failed_is_saved_to_disk(self):
        tracker = ProgressTracker(self.path)
        tracker.mark_failed("B", "boom", attempt=3)
        tracker.reset_failed()
        resumed = ProgressTracker(self.path)
        self.assertFalse(resumed.is_failed("B"))
        self.assertEqual(resumed.get_fail_count("B"), 0)

    def test_failing_again_replaces_earlier_attempt_count(self):
        tracker = ProgressTracker(self.path)
        tracker.mark_failed("B", "first", attempt=1)
        tracker.mark_failed("B", "second", attempt=2)
        self.assertEqual(tracker.get_fail_count("B"), 2)
        self.assertEqual(tracker.summary()["failed"], 1)

    def test_summary_counts_completed_and_failed(self):
        tracker = ProgressTracker(self.path)
        tracker.mark_completed("A", "a.png")
        tracker.mark_completed("B", "b.png")
        tracker.mark_failed("C", "boom", attempt=1)
        summary = tracker.summary()
        self.assertEqual(summary["completed"], 2)
        self.assertEqual(summary["failed"], 1)

    def test_save_leaves_no_temp_file_behind(self):
        tracker = ProgressTracker(self.path)
        tracker.mark_completed("A", "a.png")
        self.assertTrue(os.path.exists(self.path))
        self.assertFalse(os.path.exists(self.path + ".tmp"))

    def test_resumed_tracker_keeps_original_start_time(self):
        first = ProgressTracker(self.path)
        first.mark_completed("A", "a.png")
        started = first.summary()["started_at"]
        resumed = ProgressTracker(self.path)
        self.assertEqual(resumed.summary()["started_at"], started)

    def test_unknown_asset_has_no_status_and_zero_fail_count(self):
        tracker = ProgressTracker(self.path)
        self.assertFalse(tracker.is_completed("NOPE"))
        self.assertFalse(tracker.is_failed("NOPE"))
        self.assertEqual(tracker.get_fail_count("NOPE"), 0)


if __name__ == "__main__":
    unittest.main()
