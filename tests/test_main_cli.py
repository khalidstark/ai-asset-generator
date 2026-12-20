import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import main


class MainCliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patcher = mock.patch.object(
            main.config, "PROGRESS_FILE", os.path.join(self.tmp.name, "progress.json")
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.tmp.cleanup)

    def _run(self, argv, assets=None):
        assets = assets if assets is not None else [{"id": "A1", "type": "static"}]
        with mock.patch.object(sys, "argv", ["main.py"] + argv), \
                mock.patch.object(main, "run_parse", return_value=assets), \
                mock.patch.object(main, "create_full_hierarchy") as hierarchy, \
                mock.patch.object(main, "run_generation") as run_gen, \
                mock.patch.object(main, "show_status") as status:
            main.main()
        return hierarchy, run_gen, status

    def test_parse_only_does_not_generate(self):
        hierarchy, run_gen, status = self._run(["--parse-only"])
        run_gen.assert_not_called()
        hierarchy.assert_not_called()
        status.assert_not_called()

    def test_status_shows_progress_without_generating(self):
        hierarchy, run_gen, status = self._run(["--status"])
        status.assert_called_once()
        run_gen.assert_not_called()
        hierarchy.assert_not_called()

    def test_flags_are_passed_to_run_generation(self):
        _, run_gen, _ = self._run(["--animations-only", "--asset", "ANM-1"])
        kwargs = run_gen.call_args.kwargs
        self.assertTrue(kwargs["animations_only"])
        self.assertFalse(kwargs["static_only"])
        self.assertEqual(kwargs["single_asset"], "ANM-1")

    def test_retry_failed_clears_failed_entries(self):
        tracker = main.ProgressTracker(main.config.PROGRESS_FILE)
        tracker.mark_failed("A1", "boom", 1)
        self._run(["--retry-failed"])
        reloaded = main.ProgressTracker(main.config.PROGRESS_FILE)
        self.assertEqual(reloaded.data["failed"], {})

    def test_reparse_forces_a_fresh_parse(self):
        with mock.patch.object(sys, "argv", ["main.py", "--parse-only", "--reparse"]), \
                mock.patch.object(main, "run_parse", return_value=[]) as parse:
            main.main()
        parse.assert_called_once_with(force=True)

    def test_parse_is_not_forced_by_default(self):
        with mock.patch.object(sys, "argv", ["main.py", "--parse-only"]), \
                mock.patch.object(main, "run_parse", return_value=[]) as parse:
            main.main()
        parse.assert_called_once_with(force=False)


class LoadGeneratorsTest(unittest.TestCase):
    def test_generate_image_forwards_to_loaded_module(self):
        fake = mock.Mock()
        fake.generate_image.return_value = b"img"
        with mock.patch.object(main, "_gemini", fake):
            result = main.generate_image("prompt", size=(1, 2))
        self.assertEqual(result, b"img")
        fake.generate_image.assert_called_once_with("prompt", size=(1, 2))

    def test_parse_resolution_forwards_to_loaded_module(self):
        fake = mock.Mock()
        fake.parse_resolution.return_value = (800, 600)
        with mock.patch.object(main, "_gemini", fake):
            self.assertEqual(main.parse_resolution("800x600"), (800, 600))


if __name__ == "__main__":
    unittest.main()
