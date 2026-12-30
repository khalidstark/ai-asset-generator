#!/usr/bin/env python3
"""
DooR DasH Asset Generator — Main Entry Point

Automates generation of ~200+ visual assets from the Visual Asset Guide.
- Static images → Gemini 2.5 Flash Image
- Animations → first and last frames via Gemini (video stitching with
  Kling AI or Veo 2 lives in generators/ and is not run by this script)

Usage:
    python main.py                    # Run full pipeline
    python main.py --parse-only       # Only parse MD, don't generate
    python main.py --static-only      # Only generate static images
    python main.py --animations-only  # Only generate animations
    python main.py --retry-failed     # Retry previously failed assets
    python main.py --status           # Show progress summary
    python main.py --asset CHR-P01    # Generate a single specific asset
"""
import sys
import os
import time
import argparse
import logging

# Add parent dir to path for imports
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import config
from parser import parse_md_file, save_parsed_assets, load_parsed_assets
from progress import ProgressTracker
from file_manager import (
    create_full_hierarchy,
    get_save_path,
    get_frame_path,
    save_image,
)
# Lazy imports — these need pip packages, so defer until actually generating
_gemini = None

def _load_generators():
    global _gemini
    if _gemini is None:
        from generators import gemini as _gem
        _gemini = _gem

def generate_image(*args, **kwargs):
    _load_generators()
    return _gemini.generate_image(*args, **kwargs)

def parse_resolution(s):
    _load_generators()
    return _gemini.parse_resolution(s)

# ─── Logging Setup ──────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(
            os.path.join(config.BASE_DIR, "generator.log"),
            encoding="utf-8",
        ),
    ],
)
log = logging.getLogger("asset_generator")


def run_parse(force: bool = False) -> list[dict]:
    """Parse the MD file and return asset list."""
    if os.path.exists(config.PARSED_ASSETS_FILE) and not force:
        log.info("Loading previously parsed assets...")
        assets = load_parsed_assets(config.PARSED_ASSETS_FILE)
        log.info(f"Loaded {len(assets)} assets from cache")
        return assets

    log.info(f"Parsing {config.MD_FILE}...")
    assets = parse_md_file(config.MD_FILE)
    save_parsed_assets(assets, config.PARSED_ASSETS_FILE)
    log.info(f"Parsed {len(assets)} assets")
    return assets


def generate_static_asset(asset: dict, tracker: ProgressTracker) -> bool:
    """Generate a single static image asset. Returns True on success."""
    asset_id = asset["id"]

    if tracker.is_completed(asset_id):
        return True

    if tracker.get_fail_count(asset_id) >= config.MAX_RETRIES:
        log.warning(f"  Skipping {asset_id} — exceeded max retries")
        return False

    attempt = tracker.get_fail_count(asset_id) + 1

    try:
        # Inside the try so a malformed resolution fails this asset only.
        width, height = parse_resolution(asset["resolution"])
        save_path = get_save_path(asset)
        log.info(f"  Generating {asset_id} ({asset['resolution']})...")
        image_bytes = generate_image(
            prompt=asset["prompt"],
            negative_prompt=asset.get("negative", ""),
            width=width,
            height=height,
        )
        save_image(image_bytes, save_path)
        tracker.mark_completed(asset_id, save_path)
        log.info(f"  Saved {asset_id} -> {save_path}")
        return True

    except Exception as e:
        tracker.mark_failed(asset_id, str(e), attempt)
        log.error(f"  FAILED {asset_id} (attempt {attempt}): {e}")
        return False


def generate_animation_asset(asset: dict, tracker: ProgressTracker) -> bool:
    """Generate animation frames only (frame 1 + frame 2 via Gemini, no video)."""
    asset_id = asset["id"]

    if tracker.is_completed(asset_id):
        return True

    if tracker.get_fail_count(asset_id) >= config.MAX_RETRIES:
        log.warning(f"  Skipping {asset_id} — exceeded max retries")
        return False

    attempt = tracker.get_fail_count(asset_id) + 1

    try:
        # Inside the try so a malformed resolution fails this asset only.
        width, height = parse_resolution(asset["resolution"])

        # Step 1: Generate first frame
        frame1_path = get_frame_path(asset, "frame1")
        log.info(f"  Generating {asset_id} frame 1...")

        frame1_bytes = generate_image(
            prompt=asset["first_frame_prompt"],
            negative_prompt=asset.get("negative", ""),
            width=width,
            height=height,
        )
        save_image(frame1_bytes, frame1_path)
        log.info(f"  Saved frame 1 -> {frame1_path}")

        time.sleep(config.GEMINI_DELAY_SECONDS)

        # Step 2: Generate last frame
        frame2_path = get_frame_path(asset, "frame2")
        log.info(f"  Generating {asset_id} frame 2...")

        frame2_bytes = generate_image(
            prompt=asset["last_frame_prompt"],
            negative_prompt=asset.get("negative", ""),
            width=width,
            height=height,
        )
        save_image(frame2_bytes, frame2_path)
        log.info(f"  Saved frame 2 -> {frame2_path}")

        tracker.mark_completed(asset_id, frame2_path)
        log.info(f"  Completed {asset_id} (frames only)")
        return True

    except Exception as e:
        tracker.mark_failed(asset_id, str(e), attempt)
        log.error(f"  FAILED {asset_id} (attempt {attempt}): {e}")
        return False


def run_generation(
    assets: list[dict],
    tracker: ProgressTracker,
    static_only: bool = False,
    animations_only: bool = False,
    single_asset: str = None,
):
    """Main generation loop."""
    # Filter assets
    if single_asset:
        assets = [a for a in assets if a["id"] == single_asset]
        if not assets:
            log.error(f"Asset {single_asset} not found!")
            return

    static_assets = [a for a in assets if a["type"] == "static"]
    anim_assets = [a for a in assets if a["type"] == "animation"]

    if animations_only:
        static_assets = []
    if static_only:
        anim_assets = []

    total = len(static_assets) + len(anim_assets)
    # Only count assets this run will actually cover, so --static-only or
    # --animations-only don't report the other kind as already done.
    completed_before = sum(
        1 for a in static_assets + anim_assets if tracker.is_completed(a["id"])
    )

    log.info("=" * 60)
    log.info("DooR DasH Asset Generator")
    log.info("=" * 60)
    log.info(f"Total assets: {total} ({len(static_assets)} static, {len(anim_assets)} animations)")
    log.info(f"Already completed: {completed_before}")
    log.info(f"Remaining: {total - completed_before}")
    log.info(f"Output: {config.OUTPUT_DIR}")
    log.info("=" * 60)

    # Generate static images
    if static_assets:
        log.info(f"\n--- Static Images ({len(static_assets)}) ---\n")
        for idx, asset in enumerate(static_assets, 1):
            if tracker.is_completed(asset["id"]):
                continue

            progress = f"[{idx}/{len(static_assets)}]"
            log.info(f"{progress} {asset['id']} — {asset.get('subject', '')[:50]}")

            success = generate_static_asset(asset, tracker)

            if success:
                time.sleep(config.GEMINI_DELAY_SECONDS)
            else:
                time.sleep(config.RETRY_DELAY_SECONDS)

    # Generate animations
    if anim_assets:
        log.info(f"\n--- Animations ({len(anim_assets)}) ---\n")
        for idx, asset in enumerate(anim_assets, 1):
            if tracker.is_completed(asset["id"]):
                continue

            progress = f"[{idx}/{len(anim_assets)}]"
            log.info(f"{progress} {asset['id']} — {asset.get('character', '')[:50]}")

            success = generate_animation_asset(asset, tracker)

            if success:
                time.sleep(config.KLING_DELAY_SECONDS)
            else:
                time.sleep(config.RETRY_DELAY_SECONDS)

    # Final summary
    log.info("\n" + "=" * 60)
    log.info("GENERATION COMPLETE")
    log.info("=" * 60)
    # Count only this run's assets, so the figure can't exceed the total.
    completed_now = sum(
        1 for a in static_assets + anim_assets if tracker.is_completed(a["id"])
    )
    log.info(f"Completed: {completed_now}/{total}")
    failed_now = sum(
        1 for a in static_assets + anim_assets if tracker.is_failed(a["id"])
    )
    log.info(f"Failed:    {failed_now}")
    log.info(f"Output:    {config.OUTPUT_DIR}")

    if failed_now > 0:
        log.info("\nTo retry failed assets: python main.py --retry-failed")


def show_status(assets: list[dict], tracker: ProgressTracker):
    """Show current progress."""
    summary = tracker.summary()
    total = len(assets)
    static = sum(1 for a in assets if a["type"] == "static")
    anims = sum(1 for a in assets if a["type"] == "animation")

    completed_static = sum(
        1 for a in assets
        if a["type"] == "static" and tracker.is_completed(a["id"])
    )
    completed_anims = sum(
        1 for a in assets
        if a["type"] == "animation" and tracker.is_completed(a["id"])
    )

    print("\n" + "=" * 50)
    print("DooR DasH Asset Generator — Status")
    print("=" * 50)
    print(f"Total assets:     {total}")
    print(f"  Static images:  {completed_static}/{static}")
    print(f"  Animations:     {completed_anims}/{anims}")
    print(f"  Failed:         {summary['failed']}")
    print(f"Started:          {summary['started_at']}")
    print(f"Last updated:     {summary['last_updated']}")
    print(f"Output dir:       {config.OUTPUT_DIR}")

    if summary["failed"] > 0:
        print("\nFailed assets:")
        for aid, info in tracker.data.get("failed", {}).items():
            print(f"  {aid}: {info['error'][:80]}")

    print()


def main():
    parser = argparse.ArgumentParser(description="DooR DasH Asset Generator")
    parser.add_argument("--parse-only", action="store_true", help="Only parse MD file")
    parser.add_argument("--static-only", action="store_true", help="Only static images")
    parser.add_argument("--animations-only", action="store_true", help="Only animations")
    parser.add_argument("--retry-failed", action="store_true", help="Retry failed assets")
    parser.add_argument("--status", action="store_true", help="Show progress")
    parser.add_argument("--asset", type=str, help="Generate a single asset by ID")
    parser.add_argument("--reparse", action="store_true", help="Force re-parse the MD file")
    args = parser.parse_args()

    # Initialize
    tracker = ProgressTracker(config.PROGRESS_FILE)

    # Parse
    assets = run_parse(force=args.reparse)

    if args.parse_only:
        print(f"Parsed {len(assets)} assets. Saved to {config.PARSED_ASSETS_FILE}")
        return

    if args.status:
        show_status(assets, tracker)
        return

    if args.retry_failed:
        log.info("Resetting failed assets for retry...")
        tracker.reset_failed()

    # Create output directories
    create_full_hierarchy()

    # Run generation
    run_generation(
        assets=assets,
        tracker=tracker,
        static_only=args.static_only,
        animations_only=args.animations_only,
        single_asset=args.asset,
    )


if __name__ == "__main__":
    main()
