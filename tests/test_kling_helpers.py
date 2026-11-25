import base64
import os
import sys
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# The helpers under test don't need a real HTTP client; stub requests so the
# tests run without it installed.
try:
    import requests  # noqa: F401
except ImportError:
    sys.modules["requests"] = types.ModuleType("requests")

from generators import kling


class FakeResponse:
    def __init__(self, payload):
        self._payload = payload

    def raise_for_status(self):
        pass

    def json(self):
        return self._payload


def poll_with(*payloads):
    """Run _poll_task against the given task responses, without waiting."""
    responses = [FakeResponse(p) for p in payloads]
    with mock.patch.object(kling.requests, "get", side_effect=responses, create=True), \
            mock.patch.object(kling, "_headers", return_value={}), \
            mock.patch.object(kling.time, "sleep"):
        return kling._poll_task("task-1")


class ImageToBase64Test(unittest.TestCase):
    def test_returns_raw_base64_without_data_uri_prefix(self):
        encoded = kling._image_to_base64(b"\x89PNG\r\n")
        self.assertFalse(encoded.startswith("data:"))
        self.assertEqual(base64.b64decode(encoded), b"\x89PNG\r\n")


class CheckKeysTest(unittest.TestCase):
    def test_placeholder_key_is_rejected(self):
        with mock.patch.object(kling, "KLING_ACCESS_KEY", "YOUR_KLING_ACCESS_KEY_HERE"):
            with self.assertRaises(ValueError):
                kling._check_keys()

    def test_real_key_is_accepted(self):
        with mock.patch.object(kling, "KLING_ACCESS_KEY", "abc123"):
            kling._check_keys()


class PollTaskTest(unittest.TestCase):
    def test_returns_url_once_task_succeeds(self):
        url = poll_with(
            {"code": 0, "data": {"task_status": "processing"}},
            {"code": 0, "data": {
                "task_status": "succeed",
                "task_result": {"videos": [{"url": "https://example.com/v.mp4"}]},
            }},
        )
        self.assertEqual(url, "https://example.com/v.mp4")

    def test_failed_task_raises_with_reason(self):
        with self.assertRaisesRegex(RuntimeError, "bad prompt"):
            poll_with({"code": 0, "data": {
                "task_status": "failed", "task_status_msg": "bad prompt"}})

    def test_success_without_video_raises(self):
        with self.assertRaisesRegex(RuntimeError, "no video URL"):
            poll_with({"code": 0, "data": {
                "task_status": "succeed", "task_result": {"videos": []}}})

    def test_api_error_code_raises(self):
        with self.assertRaisesRegex(RuntimeError, "quota"):
            poll_with({"code": 1001, "message": "quota"})

    def test_times_out_when_task_never_finishes(self):
        with mock.patch.object(kling, "KLING_MAX_WAIT", 2), \
                mock.patch.object(kling, "KLING_POLL_INTERVAL", 1):
            with self.assertRaises(TimeoutError):
                poll_with(*[{"code": 0, "data": {"task_status": "processing"}}] * 2)


if __name__ == "__main__":
    unittest.main()
