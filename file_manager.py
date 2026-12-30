"""
File manager — creates directory hierarchy and saves generated assets.
"""
import logging
import os
from config import get_output_folder, OUTPUT_DIR

log = logging.getLogger("asset_generator")


def ensure_directory(path: str):
    """Create directory and all parents if they don't exist."""
    os.makedirs(path, exist_ok=True)


def create_full_hierarchy():
    """Pre-create the entire output directory structure."""
    dirs = [
        "section1_characters/portraits",
        "section1_characters/tokens",
        "section1_characters/expressions",
        "section1_characters/stationed",
        "section1_characters/animations",
        "section1_characters/animations/frames",
        "section2_board/backgrounds",
        "section2_board/tiles",
        "section2_board/doors",
        "section2_board/grid",
        "section2_board/icons",
        "section2_board/labels",
        "section3_cards/backs",
        "section3_cards/templates",
        "section3_cards/illustrations",
        "section3_cards/icons",
        "section4_ui/canisters",
        "section4_ui/dice",
        "section4_ui/buttons",
        "section4_ui/panels",
        "section4_ui/status_effects",
        "section4_ui/powerups",
        "section4_ui/misc",
        "section5_backgrounds",
        "section6_animations",
        "section6_animations/frames",
        "section7_vfx",
        "section8_promotional",
        "section8_promotional/screenshots",
        "section8_promotional/social",
        "other",
    ]
    for d in dirs:
        ensure_directory(os.path.join(OUTPUT_DIR, d))
    log.info(f"Created directory hierarchy at {OUTPUT_DIR}")


def get_file_extension(asset: dict) -> str:
    """Determine file extension from asset format."""
    fmt = asset.get("format", "PNG-32").upper()
    if "JPG" in fmt or "JPEG" in fmt:
        return ".jpg"
    if "GIF" in fmt:
        return ".gif"
    if "SVG" in fmt:
        return ".svg"
    if "MP4" in fmt:
        return ".mp4"
    return ".png"


def get_save_path(asset: dict) -> str:
    """Get the full save path for an asset."""
    folder = get_output_folder(asset["id"])
    ext = get_file_extension(asset)
    filename = f"{asset['id']}{ext}"
    return os.path.join(folder, filename)


def get_frame_path(asset: dict, frame: str) -> str:
    """Get save path for an animation frame; frame names it, e.g. "frame1" or "frame2"."""
    folder = get_output_folder(asset["id"])
    frames_folder = os.path.join(folder, "frames")
    ensure_directory(frames_folder)
    return os.path.join(frames_folder, f"{asset['id']}_{frame}.png")


def save_image(image_bytes: bytes, path: str) -> str:
    """Save image bytes to disk. Returns the path."""
    ensure_directory(os.path.dirname(path))
    with open(path, "wb") as f:
        f.write(image_bytes)
    return path


def save_video(video_bytes: bytes, path: str) -> str:
    """Save video bytes to disk. Returns the path."""
    ensure_directory(os.path.dirname(path))
    with open(path, "wb") as f:
        f.write(video_bytes)
    return path
