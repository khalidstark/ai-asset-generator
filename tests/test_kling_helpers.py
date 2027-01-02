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

    def test_placeholder_secret_key_is_rejected(self):
        with mock.patch.object(kling, "KLING_ACCESS_KEY", "abc123"), \
                mock.patch.object(kling, "KLING_SECRET_KEY", "YOUR_KLING_SECRET_KEY_HERE"):
            with self.assertRaises(ValueError):
                kling._check_keys()

    def test_real_keys_are_accepted(self):
        with mock.patch.object(kling, "KLING_ACCESS_KEY", "abc123"), \
                mock.patch.object(kling, "KLING_SECRET_KEY", "secret456"):
            kling._check_keys()


class AuthTokenTest(unittest.TestCase):
    def setUp(self):
        try:
            import jwt  # noqa: F401
        except ImportError:
            self.skipTest("PyJWT not installed")
        self.jwt = jwt

    def test_token_is_signed_with_keys_and_expires_in_30_minutes(self):
        with mock.patch.object(kling, "KLING_ACCESS_KEY", "access"), \
                mock.patch.object(kling, "KLING_SECRET_KEY", "secret-key-of-32-bytes-for-hs256!"), \
                mock.patch.object(kling.time, "time", return_value=1000):
            token = kling._get_auth_token()
        claims = self.jwt.decode(
            token, "secret-key-of-32-bytes-for-hs256!", algorithms=["HS256"],
            options={"verify_exp": False, "verify_nbf": False},
        )
        self.assertEqual(claims["iss"], "access")
        self.assertEqual(claims["exp"], 1000 + 1800)
        self.assertEqual(claims["nbf"], 1000 - 5)

    def test_headers_carry_bearer_token(self):
        with mock.patch.object(kling, "_get_auth_token", return_value="tok"):
            headers = kling._headers()
        self.assertEqual(headers["Authorization"], "Bearer tok")
        self.assertEqual(headers["Content-Type"], "application/json")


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

    def test_poll_response_without_data_raises(self):
        with self.assertRaisesRegex(RuntimeError, "no data"):
            poll_with({"code": 0})

    def test_failed_task_raises_with_reason(self):
        with self.assertRaisesRegex(RuntimeError, "bad prompt"):
            poll_with({"code": 0, "data": {
                "task_status": "failed", "task_status_msg": "bad prompt"}})

    def test_success_without_video_raises(self):
        with self.assertRaisesRegex(RuntimeError, "no video URL"):
            poll_with({"code": 0, "data": {
                "task_status": "succeed", "task_result": {"videos": []}}})

    def test_success_with_video_missing_url_raises_clear_error(self):
        with self.assertRaisesRegex(RuntimeError, "no video URL"):
            poll_with({"code": 0, "data": {
                "task_status": "succeed", "task_result": {"videos": [{}]}}})

    def test_success_with_null_task_result_raises_clear_error(self):
        with self.assertRaisesRegex(RuntimeError, "no video URL"):
            poll_with({"code": 0, "data": {
                "task_status": "succeed", "task_result": None}})

    def test_api_error_code_raises(self):
        with self.assertRaisesRegex(RuntimeError, "quota"):
            poll_with({"code": 1001, "message": "quota"})

    def test_times_out_when_task_never_finishes(self):
        with mock.patch.object(kling, "KLING_MAX_WAIT", 2), \
                mock.patch.object(kling, "KLING_POLL_INTERVAL", 1):
            with self.assertRaises(TimeoutError):
                poll_with(*[{"code": 0, "data": {"task_status": "processing"}}] * 2)

    def test_http_error_while_polling_is_raised(self):
        bad = mock.Mock()
        bad.raise_for_status.side_effect = RuntimeError("HTTP 502")
        with mock.patch.object(kling.requests, "get", return_value=bad, create=True), \
                mock.patch.object(kling, "_headers", return_value={}), \
                mock.patch.object(kling.time, "sleep"):
            with self.assertRaisesRegex(RuntimeError, "HTTP 502"):
                kling._poll_task("task-1")


class GenerateAnimationTest(unittest.TestCase):
    def run_generate(self, post_payload, **kwargs):
        post = mock.Mock(return_value=mock.Mock(
            status_code=200, json=mock.Mock(return_value=post_payload)))
        video = mock.Mock(content=b"mp4-bytes")
        with mock.patch.object(kling, "_check_keys"), \
                mock.patch.object(kling, "_headers", return_value={}), \
                mock.patch.object(kling, "_poll_task", return_value="https://x/v.mp4") as poll, \
                mock.patch.object(kling.requests, "post", post, create=True), \
                mock.patch.object(kling.requests, "get", return_value=video, create=True):
            result = kling.generate_animation(b"first", b"last", "spin", **kwargs)
        return result, post, poll

    def test_submits_first_frame_and_returns_downloaded_video(self):
        result, post, poll = self.run_generate({"code": 0, "data": {"task_id": "t1"}})
        self.assertEqual(result, b"mp4-bytes")
        sent = post.call_args.kwargs["json"]
        self.assertEqual(base64.b64decode(sent["image"]), b"first")
        self.assertEqual(sent["prompt"], "spin")
        poll.assert_called_once_with("t1")

    def test_api_error_code_raises(self):
        with self.assertRaisesRegex(RuntimeError, "no credit"):
            self.run_generate({"code": 1102, "message": "no credit"})

    def test_response_without_task_id_raises_clear_error(self):
        with self.assertRaisesRegex(RuntimeError, "task id"):
            self.run_generate({"code": 0, "data": {}})

    def test_duration_argument_is_ignored_and_five_seconds_requested(self):
        _, post, _ = self.run_generate(
            {"code": 0, "data": {"task_id": "t1"}}, duration="10")
        self.assertEqual(post.call_args.kwargs["json"]["duration"], "5")

    def test_motion_prompt_is_cut_to_2500_characters(self):
        post = mock.Mock(return_value=mock.Mock(
            status_code=200,
            json=mock.Mock(return_value={"code": 0, "data": {"task_id": "t1"}})))
        with mock.patch.object(kling, "_check_keys"), \
                mock.patch.object(kling, "_headers", return_value={}), \
                mock.patch.object(kling, "_poll_task", return_value="https://x/v.mp4"), \
                mock.patch.object(kling.requests, "post", post, create=True), \
                mock.patch.object(kling.requests, "get",
                                  return_value=mock.Mock(content=b""), create=True):
            kling.generate_animation(b"f", b"l", "x" * 3000)
        self.assertEqual(len(post.call_args.kwargs["json"]["prompt"]), 2500)

    def test_http_error_status_is_raised_and_no_poll_happens(self):
        bad = mock.Mock(status_code=500, text="boom")
        bad.raise_for_status.side_effect = RuntimeError("HTTP 500")
        with mock.patch.object(kling, "_check_keys"), \
                mock.patch.object(kling, "_headers", return_value={}), \
                mock.patch.object(kling, "_poll_task") as poll, \
                mock.patch.object(kling.requests, "post", return_value=bad, create=True):
            with self.assertRaisesRegex(RuntimeError, "HTTP 500"):
                kling.generate_animation(b"f", b"l", "spin")
        poll.assert_not_called()

    def test_http_error_body_is_logged_before_raising(self):
        bad = mock.Mock(status_code=429, text="slow down")
        bad.raise_for_status.side_effect = RuntimeError("HTTP 429")
        with mock.patch.object(kling, "_check_keys"), \
                mock.patch.object(kling, "_headers", return_value={}), \
                mock.patch.object(kling.requests, "post", return_value=bad, create=True):
            with self.assertLogs("asset_generator", level="ERROR") as logs:
                with self.assertRaises(RuntimeError):
                    kling.generate_animation(b"f", b"l", "spin")
        self.assertIn("429", logs.output[0])
        self.assertIn("slow down", logs.output[0])

    def test_video_download_error_is_raised(self):
        post = mock.Mock(return_value=mock.Mock(
            status_code=200,
            json=mock.Mock(return_value={"code": 0, "data": {"task_id": "t1"}})))
        bad = mock.Mock()
        bad.raise_for_status.side_effect = RuntimeError("HTTP 404")
        with mock.patch.object(kling, "_check_keys"), \
                mock.patch.object(kling, "_headers", return_value={}), \
                mock.patch.object(kling, "_poll_task", return_value="https://x/v.mp4"), \
                mock.patch.object(kling.requests, "post", post, create=True), \
                mock.patch.object(kling.requests, "get", return_value=bad, create=True):
            with self.assertRaisesRegex(RuntimeError, "HTTP 404"):
                kling.generate_animation(b"f", b"l", "spin")


if __name__ == "__main__":
    unittest.main()
