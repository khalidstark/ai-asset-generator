"""
Gemini image generator — generates images via Google AI Studio API.

Uses Gemini 2.5 Flash Image model (free tier with rate limits).
Automatically handles 429 rate limit errors with retry + backoff.
"""
import re
import time
import logging
from google import genai
from google.genai import types
from config import GEMINI_API_KEY

log = logging.getLogger("asset_generator")
_client = None


def get_client() -> genai.Client:
    """Lazy-init the Gemini client."""
    global _client
    if _client is None:
        if GEMINI_API_KEY == "YOUR_GEMINI_API_KEY_HERE":
            raise ValueError(
                "Gemini API key not set! Edit config.py or set GEMINI_API_KEY env var.\n"
                "Get your free key at: https://aistudio.google.com"
            )
        _client = genai.Client(api_key=GEMINI_API_KEY)
    return _client


def generate_image(
    prompt: str,
    negative_prompt: str = "",
    width: int = 1024,
    height: int = 1024,
    max_retries: int = 5,
) -> bytes:
    """
    Generate an image using Gemini 2.5 Flash Image.
    Handles rate limiting with automatic retry.
    Returns raw image bytes (PNG).

    width and height are accepted so callers can pass an asset's resolution,
    but they are not sent to the model: the API returns its own default size.
    """
    client = get_client()

    full_prompt = (
        f"Generate an image based on the following description. "
        f"Output ONLY the image, no text.\n\n{prompt}"
    )
    if negative_prompt:
        full_prompt += f"\n\nIMPORTANT - Do NOT include any of the following: {negative_prompt}"

    for attempt in range(1, max_retries + 1):
        try:
            response = client.models.generate_content(
                model="gemini-2.5-flash-image",
                contents=full_prompt,
                config=types.GenerateContentConfig(
                    response_modalities=["IMAGE", "TEXT"],
                    temperature=1.0,
                ),
            )

            image = _extract_image(response)
            if image is not None:
                return image

            raise RuntimeError("Gemini returned no image in response.")

        except Exception as e:
            error_str = str(e)

            # Handle rate limiting (429) — extract wait time and retry
            if "429" in error_str or "RESOURCE_EXHAUSTED" in error_str:
                wait = _extract_retry_delay(error_str)
                if attempt < max_retries:
                    log.warning(f"    Rate limited. Waiting {wait}s before retry {attempt}/{max_retries}...")
                    time.sleep(wait)
                    continue

            # Non-retryable error or max retries exceeded
            raise

    raise RuntimeError(f"Failed after {max_retries} attempts")


def _extract_image(response) -> bytes | None:
    """Return the first image bytes in a response, or None.

    A blocked or empty response can have no candidates, no content or no parts.
    """
    for candidate in response.candidates or []:
        content = getattr(candidate, "content", None)
        for part in (getattr(content, "parts", None) or []):
            inline = getattr(part, "inline_data", None)
            if inline and inline.mime_type and inline.mime_type.startswith("image/"):
                return inline.data
        break
    return None


def _extract_retry_delay(error_msg: str) -> float:
    """Extract retry delay from rate limit error message, default 45s."""
    match = re.search(r'retry in (\d+\.?\d*)s', error_msg, re.IGNORECASE)
    if match:
        return float(match.group(1)) + 2  # Add 2s buffer
    return 45.0


def parse_resolution(resolution_str: str) -> tuple[int, int]:
    """Parse '1024x1024' into (width, height)."""
    parts = resolution_str.lower().split("x")
    if len(parts) != 2:
        raise ValueError(f"Invalid resolution {resolution_str!r}, expected 'WIDTHxHEIGHT'")
    width, height = int(parts[0]), int(parts[1])
    if width <= 0 or height <= 0:
        raise ValueError(f"Invalid resolution {resolution_str!r}, width and height must be positive")
    return width, height
