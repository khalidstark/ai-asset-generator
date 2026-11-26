import logging
import os
import sys
import tempfile
import unittest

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


if __name__ == "__main__":
    unittest.main()
