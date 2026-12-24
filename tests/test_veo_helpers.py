import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# The helper under test is pure; stub the Google SDK so the tests run
# without it installed.
try:
    import google.genai  # noqa: F401
except ImportError:
    google = types.ModuleType("google")
    genai = types.ModuleType("google.genai")
    genai.types = types.ModuleType("google.genai.types")
    genai.Client = object
    google.genai = genai
    sys.modules["google"] = google
    sys.modules["google.genai"] = genai
    sys.modules["google.genai.types"] = genai.types

from unittest import mock

from generators import veo
from generators.veo import _parse_duration


class ParseDurationTest(unittest.TestCase):
    def test_plain_number(self):
        self.assertEqual(_parse_duration("6"), 6)

    def test_number_with_unit(self):
        self.assertEqual(_parse_duration("7 seconds"), 7)

    def test_decimal_is_truncated(self):
        self.assertEqual(_parse_duration("6.9"), 6)

    def test_clamped_to_supported_range(self):
        self.assertEqual(_parse_duration("2"), 5)
        self.assertEqual(_parse_duration("30"), 8)

    def test_unparseable_defaults_to_five(self):
        self.assertEqual(_parse_duration("long"), 5)
        self.assertEqual(_parse_duration(""), 5)

    def test_infinity_defaults_to_five(self):
        self.assertEqual(_parse_duration("inf"), 5)


def _operation(response, done=True):
    return types.SimpleNamespace(done=done, response=response, result=None, error=None)


class GenerateAnimationTest(unittest.TestCase):
    def _run(self, operation):
        client = mock.Mock()
        client.models.generate_videos.return_value = operation
        with mock.patch.object(veo, "get_client", return_value=client), \
                mock.patch.object(veo, "types", mock.MagicMock()), \
                mock.patch.object(veo.time, "sleep"):
            return veo.generate_animation(b"first", b"last", "pan left", "6")

    def test_filtered_response_raises_runtime_error(self):
        with self.assertRaises(RuntimeError) as ctx:
            self._run(_operation(None))
        self.assertIn("Veo 2 failed", str(ctx.exception))

    def test_response_without_videos_raises_runtime_error(self):
        resp = types.SimpleNamespace(generated_videos=[])
        with self.assertRaises(RuntimeError) as ctx:
            self._run(_operation(resp))
        self.assertIn("no videos", str(ctx.exception))

    def test_success_downloads_and_returns_video_bytes(self):
        video = mock.Mock()
        video.save.side_effect = lambda path: open(path, "wb").write(b"mp4data")
        resp = types.SimpleNamespace(generated_videos=[types.SimpleNamespace(video=video)])
        client = mock.Mock()
        client.models.generate_videos.return_value = _operation(resp)
        with mock.patch.object(veo, "get_client", return_value=client), \
                mock.patch.object(veo, "types", mock.MagicMock()):
            out = veo.generate_animation(b"first", b"last", "pan left", "6")
        self.assertEqual(out, b"mp4data")
        client.files.download.assert_called_once_with(file=video)

    def test_operation_error_is_included_in_failure_message(self):
        op = types.SimpleNamespace(done=True, response=None, result=None, error="content blocked")
        with self.assertRaises(RuntimeError) as ctx:
            self._run(op)
        self.assertIn("content blocked", str(ctx.exception))

    def test_long_prompt_is_cut_and_duration_is_clamped(self):
        video = mock.Mock()
        video.save.side_effect = lambda path: open(path, "wb").write(b"x")
        resp = types.SimpleNamespace(generated_videos=[types.SimpleNamespace(video=video)])
        client = mock.Mock()
        client.models.generate_videos.return_value = _operation(resp)
        fake_types = mock.MagicMock()
        with mock.patch.object(veo, "get_client", return_value=client), \
                mock.patch.object(veo, "types", fake_types):
            veo.generate_animation(b"first", b"last", "m" * 3000, "20")
        self.assertEqual(len(client.models.generate_videos.call_args.kwargs["prompt"]), 2500)
        self.assertEqual(fake_types.GenerateVideosConfig.call_args.kwargs["duration_seconds"], 8)

    def test_timeout_when_operation_never_finishes(self):
        client = mock.Mock()
        client.models.generate_videos.return_value = _operation(None, done=False)
        client.operations.get.return_value = _operation(None, done=False)
        with mock.patch.object(veo, "get_client", return_value=client), \
                mock.patch.object(veo, "types", mock.MagicMock()), \
                mock.patch.object(veo.time, "sleep"):
            with self.assertRaises(TimeoutError):
                veo.generate_animation(b"first", b"last", "pan left")


class GetClientTest(unittest.TestCase):
    def test_placeholder_key_raises_helpful_error(self):
        with mock.patch.object(veo, "_client", None), \
                mock.patch.object(veo, "GEMINI_API_KEY", "YOUR_GEMINI_API_KEY_HERE"):
            with self.assertRaises(ValueError) as ctx:
                veo.get_client()
        self.assertIn("GEMINI_API_KEY", str(ctx.exception))

    def test_client_is_created_once_and_reused(self):
        fake_genai = mock.Mock()
        with mock.patch.object(veo, "_client", None), \
                mock.patch.object(veo, "GEMINI_API_KEY", "real-key"), \
                mock.patch.object(veo, "genai", fake_genai):
            first = veo.get_client()
            second = veo.get_client()
        self.assertIs(first, second)
        fake_genai.Client.assert_called_once_with(api_key="real-key")


if __name__ == "__main__":
    unittest.main()
