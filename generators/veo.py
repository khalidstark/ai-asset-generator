"""
Google Veo 2 video generator — generates animations from first frame image + prompt.

Uses the same google-genai SDK and API key as the Gemini image generator.
An alternative to generators/kling.py with the same call signature;
main.py does not run either of them.
"""
import os
import time
import tempfile
import logging
from google import genai
from google.genai import types
from config import GEMINI_API_KEY

log = logging.getLogger("asset_generator")

_client = None

POLL_INTERVAL = 15       # seconds between polling
MAX_WAIT = 600           # max seconds to wait (video gen can take a few min)


def get_client() -> genai.Client:
    """Lazy-init the Gemini client (Veo uses the same API key)."""
    global _client
    if _client is None:
        if GEMINI_API_KEY == "YOUR_GEMINI_API_KEY_HERE":
            raise ValueError(
                "Gemini API key not set! Edit config.py or set GEMINI_API_KEY env var.\n"
                "Get your free key at: https://aistudio.google.com"
            )
        _client = genai.Client(api_key=GEMINI_API_KEY)
    return _client


def _parse_duration(duration: str) -> int:
    """Parse a duration string like "6" or "6 seconds" into seconds, clamped to Veo 2's 5-8s range."""
    try:
        dur = int(float(duration.split()[0]))
    except (ValueError, IndexError, OverflowError):
        dur = 5
    return max(5, min(8, dur))


def generate_animation(
    first_frame_bytes: bytes,
    last_frame_bytes: bytes,
    motion_description: str,
    duration: str = "5",
) -> bytes:
    """
    Generate a video from a first-frame image + motion prompt using Veo 2.
    Returns video bytes (MP4).

    last_frame_bytes is accepted so Veo and Kling share one call signature,
    but Veo 2 only takes a first frame, so it is not used.
    """
    client = get_client()

    dur = _parse_duration(duration)

    # Build the reference image from raw bytes
    image = types.Image(image_bytes=first_frame_bytes, mime_type="image/png")

    log.info(f"    Submitting to Veo 2 (duration={dur}s)...")

    operation = client.models.generate_videos(
        model="veo-2.0-generate-001",
        prompt=motion_description[:2500],
        image=image,
        config=types.GenerateVideosConfig(
            aspect_ratio="16:9",
            number_of_videos=1,
            duration_seconds=dur,
            person_generation="allow_adult",
        ),
    )

    # Poll until done
    elapsed = 0
    while not operation.done:
        time.sleep(POLL_INTERVAL)
        elapsed += POLL_INTERVAL
        if elapsed > MAX_WAIT:
            raise TimeoutError(f"Veo 2 task timed out after {MAX_WAIT}s")
        operation = client.operations.get(operation)
        log.info(f"    Veo 2: polling ({elapsed}s elapsed)")

    # Debug: log what we got back
    log.debug(f"    Veo 2: operation done. response={operation.response}, result={operation.result}")

    # Check for errors — response can be None if content was filtered
    resp = operation.response or operation.result
    if resp is None:
        # Try to get error info
        error_msg = getattr(operation, 'error', None) or "Unknown error — response is None (possibly content filtered)"
        raise RuntimeError(f"Veo 2 failed: {error_msg}")

    generated_videos = getattr(resp, 'generated_videos', None)
    if not generated_videos:
        raise RuntimeError(f"Veo 2 returned no videos. Response: {resp}")

    generated_video = generated_videos[0]
    client.files.download(file=generated_video.video)

    # Save to temp and read back as bytes
    # A private temp dir avoids clashing with other runs and is always cleaned up,
    # even if saving or reading fails.
    with tempfile.TemporaryDirectory() as tmp_dir:
        tmp_path = os.path.join(tmp_dir, "veo_temp.mp4")
        generated_video.video.save(tmp_path)
        with open(tmp_path, "rb") as f:
            video_bytes = f.read()

    log.info(f"    Veo 2: complete ({elapsed}s total, {len(video_bytes)} bytes)")
    return video_bytes
