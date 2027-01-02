"""
Kling AI generator — generates animations from first/last frame images.

Uses Kling AI's API for image-to-video generation.
API docs: https://docs.qingque.cn/d/home/eZQB2yS1ROmGrCEu9413Y5k0g
"""
import time
import base64
import logging
import requests
from config import (
    KLING_ACCESS_KEY,
    KLING_SECRET_KEY,
    KLING_POLL_INTERVAL,
    KLING_MAX_WAIT,
)

log = logging.getLogger("asset_generator")

# Kling AI API base URL
KLING_API_BASE = "https://api.klingai.com"


def _check_keys():
    if (
        KLING_ACCESS_KEY == "YOUR_KLING_ACCESS_KEY_HERE"
        or KLING_SECRET_KEY == "YOUR_KLING_SECRET_KEY_HERE"
    ):
        raise ValueError(
            "Kling AI API keys not set! Edit config.py or set env vars.\n"
            "Get your keys at: https://klingai.com"
        )


def _get_auth_token() -> str:
    """Generate JWT auth token for Kling API using access key + secret key."""
    import jwt

    now = int(time.time())
    payload = {
        "iss": KLING_ACCESS_KEY,
        "exp": now + 1800,  # 30 min expiry
        "nbf": now - 5,
    }
    token = jwt.encode(payload, KLING_SECRET_KEY, algorithm="HS256",
                       headers={"typ": "JWT", "alg": "HS256"})
    return token


def _headers() -> dict:
    return {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {_get_auth_token()}",
    }


def _image_to_base64(image_bytes: bytes) -> str:
    """Convert image bytes to raw base64 string (no data URI prefix)."""
    return base64.b64encode(image_bytes).decode("utf-8")


def generate_animation(
    first_frame_bytes: bytes,
    last_frame_bytes: bytes,
    motion_description: str,
    duration: str = "5",
) -> bytes:
    """
    Generate an animation video from first and last frame images.
    Returns video bytes (MP4).

    last_frame_bytes and duration are accepted so Kling and Veo share one call
    signature, but are not used: kling-v2-master has no tail-image support and
    the request always asks for a 5 second video.

    Steps:
    1. Submit image-to-video task with the first frame and the motion prompt
    2. Poll for completion
    3. Download the result video
    """
    _check_keys()

    api_duration = "5"  # Kling supports 5 or 10 second videos; always use 5

    # Create the task — use v2-master + pro for best quality
    # Note: v2-master does NOT support image_tail, so we only use the first frame
    # and rely on the prompt to describe the motion
    payload = {
        "model_name": "kling-v2-master",
        "mode": "pro",
        "duration": api_duration,
        "image": _image_to_base64(first_frame_bytes),
        "prompt": motion_description[:2500],
    }

    response = requests.post(
        f"{KLING_API_BASE}/v1/videos/image2video",
        headers=_headers(),
        json=payload,
        timeout=30,
    )
    if response.status_code != 200:
        log.error(f"    Kling API HTTP {response.status_code}: {response.text}")
        response.raise_for_status()
    result = response.json()

    if result.get("code") != 0:
        raise RuntimeError(f"Kling API error: {result.get('message', 'Unknown error')}")

    task_id = (result.get("data") or {}).get("task_id")
    if not task_id:
        raise RuntimeError("Kling API response did not include a task id")
    log.info(f"    Kling task created: {task_id}")

    # Poll for completion
    video_url = _poll_task(task_id)

    # Download the video
    video_response = requests.get(video_url, timeout=120)
    video_response.raise_for_status()
    return video_response.content


def _poll_task(task_id: str) -> str:
    """Poll Kling API until video is ready. Returns the video download URL."""
    elapsed = 0
    while elapsed < KLING_MAX_WAIT:
        time.sleep(KLING_POLL_INTERVAL)
        elapsed += KLING_POLL_INTERVAL

        response = requests.get(
            f"{KLING_API_BASE}/v1/videos/image2video/{task_id}",
            headers=_headers(),
            timeout=30,
        )
        response.raise_for_status()
        result = response.json()

        if result.get("code") != 0:
            raise RuntimeError(f"Kling poll error: {result.get('message')}")

        task_data = result.get("data")
        if not isinstance(task_data, dict):
            raise RuntimeError(f"Kling poll response for task {task_id} had no data")
        status = task_data.get("task_status", "")

        if status == "succeed":
            videos = (task_data.get("task_result") or {}).get("videos") or []
            if videos and videos[0].get("url"):
                return videos[0]["url"]
            raise RuntimeError("Task succeeded but no video URL in response")

        if status == "failed":
            reason = task_data.get("task_status_msg", "Unknown")
            raise RuntimeError(f"Kling task failed: {reason}")

        log.info(f"    Kling task {task_id}: {status} ({elapsed}s elapsed)")

    raise TimeoutError(f"Kling task {task_id} timed out after {KLING_MAX_WAIT}s")
