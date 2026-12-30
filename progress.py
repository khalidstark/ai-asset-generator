"""
Progress tracker — saves state to JSON so generation can resume after interruption.
"""
import json
import logging
import os
from datetime import datetime

log = logging.getLogger("asset_generator")


class ProgressTracker:
    def __init__(self, progress_file: str):
        self.progress_file = progress_file
        self.data = self._load()

    def _load(self) -> dict:
        if os.path.exists(self.progress_file):
            try:
                with open(self.progress_file, "r") as f:
                    data = json.load(f)
                # A valid JSON file may still lack a section (e.g. "{}").
                if isinstance(data, dict):
                    data.setdefault("completed", {})
                    data.setdefault("failed", {})
                    return data
            except json.JSONDecodeError:
                pass
            # Valid JSON of the wrong shape (e.g. a list) is as unusable as
            # broken JSON. Keep the file for inspection and start fresh
            # instead of crashing every run or silently overwriting it.
            backup = self.progress_file + ".corrupt"
            os.replace(self.progress_file, backup)
            log.warning(f"Progress file was unreadable; moved to {backup}")
        return {
            "completed": {},
            "failed": {},
            "started_at": datetime.now().isoformat(),
            "last_updated": datetime.now().isoformat(),
        }

    def _save(self):
        self.data["last_updated"] = datetime.now().isoformat()
        # Write to a temp file first so an interruption can't leave a
        # half-written progress file behind.
        tmp_file = self.progress_file + ".tmp"
        with open(tmp_file, "w") as f:
            json.dump(self.data, f, indent=2)
        os.replace(tmp_file, self.progress_file)

    def is_completed(self, asset_id: str) -> bool:
        return asset_id in self.data["completed"]

    def is_failed(self, asset_id: str) -> bool:
        return asset_id in self.data["failed"]

    def mark_completed(self, asset_id: str, output_path: str):
        self.data["completed"][asset_id] = {
            "path": output_path,
            "completed_at": datetime.now().isoformat(),
        }
        # Remove from failed if it was there
        self.data["failed"].pop(asset_id, None)
        self._save()

    def mark_failed(self, asset_id: str, error: str, attempt: int):
        self.data["failed"][asset_id] = {
            "error": str(error)[:500],
            "attempt": attempt,
            "failed_at": datetime.now().isoformat(),
        }
        self._save()

    def get_fail_count(self, asset_id: str) -> int:
        if asset_id in self.data["failed"]:
            return self.data["failed"][asset_id].get("attempt", 0)
        return 0

    def summary(self) -> dict:
        return {
            "completed": len(self.data["completed"]),
            "failed": len(self.data["failed"]),
            "started_at": self.data.get("started_at", "unknown"),
            "last_updated": self.data.get("last_updated", "unknown"),
        }

    def reset_failed(self):
        """Clear all failed entries so they can be retried."""
        self.data["failed"] = {}
        self._save()
