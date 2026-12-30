import os
import sys
import types
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# The helpers under test are pure; stub the Google SDK so the tests run
# without it installed.
if "google.genai" not in sys.modules:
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

from generators import gemini
from generators.gemini import _extract_image, _extract_retry_delay, parse_resolution


def _resp(candidates):
    return types.SimpleNamespace(candidates=candidates)


def _part(mime, data=b"x"):
    return types.SimpleNamespace(inline_data=types.SimpleNamespace(mime_type=mime, data=data))


class ExtractImageTest(unittest.TestCase):
    def test_returns_first_image_part(self):
        parts = [types.SimpleNamespace(inline_data=None), _part("image/png", b"img")]
        cand = types.SimpleNamespace(content=types.SimpleNamespace(parts=parts))
        self.assertEqual(_extract_image(_resp([cand])), b"img")

    def test_no_candidates_returns_none(self):
        self.assertIsNone(_extract_image(_resp([])))
        self.assertIsNone(_extract_image(_resp(None)))

    def test_blocked_candidate_without_content_returns_none(self):
        self.assertIsNone(_extract_image(_resp([types.SimpleNamespace(content=None)])))

    def test_content_without_parts_returns_none(self):
        cand = types.SimpleNamespace(content=types.SimpleNamespace(parts=None))
        self.assertIsNone(_extract_image(_resp([cand])))

    def test_non_image_part_is_ignored(self):
        cand = types.SimpleNamespace(content=types.SimpleNamespace(parts=[_part("text/plain")]))
        self.assertIsNone(_extract_image(_resp([cand])))


class ExtractRetryDelayTest(unittest.TestCase):
    def test_uses_server_delay_plus_buffer(self):
        self.assertEqual(_extract_retry_delay("Quota hit. Please retry in 12.5s."), 14.5)

    def test_integer_delay_and_case_insensitive(self):
        self.assertEqual(_extract_retry_delay("Retry In 30s"), 32.0)

    def test_defaults_to_45_seconds(self):
        self.assertEqual(_extract_retry_delay("429 RESOURCE_EXHAUSTED"), 45.0)


class ParseResolutionTest(unittest.TestCase):
    def test_parses_width_and_height(self):
        self.assertEqual(parse_resolution("1024x768"), (1024, 768))

    def test_uppercase_x(self):
        self.assertEqual(parse_resolution("512X512"), (512, 512))

    def test_invalid_raises(self):
        with self.assertRaises(ValueError):
            parse_resolution("big")

    def test_missing_height_raises_value_error(self):
        with self.assertRaises(ValueError):
            parse_resolution("1024")

    def test_extra_part_raises_value_error(self):
        with self.assertRaises(ValueError):
            parse_resolution("1024x768x2")

    def test_non_numeric_size_raises_value_error(self):
        with self.assertRaises(ValueError):
            parse_resolution("widextall")

    def test_zero_or_negative_size_raises_value_error(self):
        for bad in ("0x512", "512x0", "-5x10"):
            with self.subTest(bad=bad):
                with self.assertRaises(ValueError):
                    parse_resolution(bad)


class GenerateImageTest(unittest.TestCase):
    def run_generate(self, side_effect, max_retries=3):
        client = mock.Mock()
        client.models.generate_content.side_effect = side_effect
        with mock.patch.object(gemini, "get_client", return_value=client), \
                mock.patch.object(gemini, "types", mock.Mock()), \
                mock.patch.object(gemini.time, "sleep") as sleep:
            try:
                return gemini.generate_image("a door", max_retries=max_retries), client, sleep
            except Exception as e:
                return e, client, sleep

    def test_retries_after_rate_limit_then_returns_image(self):
        ok = _resp([types.SimpleNamespace(content=types.SimpleNamespace(parts=[_part("image/png", b"img")]))])
        result, client, sleep = self.run_generate([RuntimeError("429 RESOURCE_EXHAUSTED"), ok])
        self.assertEqual(result, b"img")
        self.assertEqual(client.models.generate_content.call_count, 2)
        sleep.assert_called_once_with(45.0)

    def test_other_errors_are_not_retried(self):
        result, client, sleep = self.run_generate([ValueError("bad request")])
        self.assertIsInstance(result, ValueError)
        self.assertEqual(client.models.generate_content.call_count, 1)
        sleep.assert_not_called()

    def test_rate_limit_after_last_attempt_is_raised(self):
        errors = [RuntimeError("429 RESOURCE_EXHAUSTED")] * 2
        result, client, sleep = self.run_generate(errors, max_retries=2)
        self.assertIsInstance(result, RuntimeError)
        self.assertEqual(client.models.generate_content.call_count, 2)
        sleep.assert_called_once_with(45.0)

    def test_response_without_image_raises(self):
        result, client, sleep = self.run_generate([_resp([])])
        self.assertIsInstance(result, RuntimeError)
        self.assertIn("no image", str(result))
        sleep.assert_not_called()

    def test_negative_prompt_is_added_to_request(self):
        ok = _resp([types.SimpleNamespace(content=types.SimpleNamespace(parts=[_part("image/png", b"img")]))])
        client = mock.Mock()
        client.models.generate_content.return_value = ok
        with mock.patch.object(gemini, "get_client", return_value=client), \
                mock.patch.object(gemini, "types", mock.Mock()):
            gemini.generate_image("a door", negative_prompt="people")
        sent = client.models.generate_content.call_args.kwargs["contents"]
        self.assertIn("a door", sent)
        self.assertIn("Do NOT include any of the following: people", sent)

    def test_no_negative_prompt_leaves_out_the_do_not_include_line(self):
        ok = _resp([types.SimpleNamespace(content=types.SimpleNamespace(parts=[_part("image/png", b"img")]))])
        client = mock.Mock()
        client.models.generate_content.return_value = ok
        with mock.patch.object(gemini, "get_client", return_value=client), \
                mock.patch.object(gemini, "types", mock.Mock()):
            gemini.generate_image("a door")
        sent = client.models.generate_content.call_args.kwargs["contents"]
        self.assertIn("a door", sent)
        self.assertNotIn("Do NOT include", sent)




class GetClientTest(unittest.TestCase):
    def test_placeholder_key_raises_helpful_error(self):
        with mock.patch.object(gemini, "_client", None), \
                mock.patch.object(gemini, "GEMINI_API_KEY", "YOUR_GEMINI_API_KEY_HERE"):
            with self.assertRaises(ValueError) as ctx:
                gemini.get_client()
        self.assertIn("GEMINI_API_KEY", str(ctx.exception))

    def test_client_is_created_once_and_reused(self):
        fake_genai = mock.Mock()
        with mock.patch.object(gemini, "_client", None), \
                mock.patch.object(gemini, "GEMINI_API_KEY", "real-key"), \
                mock.patch.object(gemini, "genai", fake_genai):
            first = gemini.get_client()
            second = gemini.get_client()
        self.assertIs(first, second)
        fake_genai.Client.assert_called_once_with(api_key="real-key")


if __name__ == "__main__":
    unittest.main()
