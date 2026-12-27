"""
Configuration for DooR DasH Asset Generator.
API keys are read from environment variables (see below).
"""
import os

# ─── API Keys ───────────────────────────────────────────────
# Set these via environment variables (recommended) or a local .env file.
# Never commit real keys to version control.
#   GEMINI_API_KEY    -> https://aistudio.google.com  (free tier available)
#   KLING_ACCESS_KEY  -> https://klingai.com
#   KLING_SECRET_KEY  -> https://klingai.com
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY", "YOUR_GEMINI_API_KEY_HERE")
KLING_ACCESS_KEY = os.environ.get("KLING_ACCESS_KEY", "YOUR_KLING_ACCESS_KEY_HERE")
KLING_SECRET_KEY = os.environ.get("KLING_SECRET_KEY", "YOUR_KLING_SECRET_KEY_HERE")

# ─── Paths ──────────────────────────────────────────────────
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(BASE_DIR)
MD_FILE = os.path.join(PROJECT_DIR, "DooR_DasH_Visual_Asset_Guide.md")
OUTPUT_DIR = os.path.join(PROJECT_DIR, "assets")
PROGRESS_FILE = os.path.join(BASE_DIR, "progress.json")
PARSED_ASSETS_FILE = os.path.join(BASE_DIR, "parsed_assets.json")

# ─── Rate Limiting ──────────────────────────────────────────
GEMINI_DELAY_SECONDS = 5       # Delay between Gemini API calls (free tier: ~15/min)
KLING_DELAY_SECONDS = 10       # Pause main.py takes after each finished animation asset
KLING_POLL_INTERVAL = 5        # Seconds between polling for Kling task completion
KLING_MAX_WAIT = 300           # Max seconds to wait for a Kling video task

# ─── Retry Settings ─────────────────────────────────────────
MAX_RETRIES = 3
RETRY_DELAY_SECONDS = 10

# ─── Output Folder Hierarchy ────────────────────────────────
# Maps asset ID prefixes to output subdirectories
FOLDER_MAP = {
    # Section 1: Characters
    "CHR-P":   "section1_characters/portraits",
    "CHR-S":   "section1_characters/tokens",
    "CHR-E":   "section1_characters/expressions",
    "CHR-MC":  "section1_characters/stationed",
    "CHR-A":   "section1_characters/animations",
    # Section 2: Board & Cells
    "BRD-BG":  "section2_board/backgrounds",
    "BRD-T":   "section2_board/tiles",
    "BRD-D":   "section2_board/doors",
    "BRD-BOO": "section2_board/doors",
    "BRD-GRID":"section2_board/grid",
    "BRD-I":   "section2_board/icons",
    "BRD-LBL": "section2_board/labels",
    # Section 3: Cards
    "CRD-BACK":"section3_cards/backs",
    "CRD-TMPL":"section3_cards/templates",
    "CRD-ART": "section3_cards/illustrations",
    "CRD-ICO": "section3_cards/icons",
    # Section 4: UI
    "UI-CAN":  "section4_ui/canisters",
    "UI-DICE": "section4_ui/dice",
    "UI-BTN":  "section4_ui/buttons",
    "UI-HUD":  "section4_ui/panels",
    "UI-FX":   "section4_ui/status_effects",
    "UI-PWR":  "section4_ui/powerups",
    "UI-MISC": "section4_ui/misc",
    # Section 5: Backgrounds
    "BG-":     "section5_backgrounds",
    "ENV-":    "section5_backgrounds",
    # Section 6: Animations
    "ANI-":    "section6_animations",
    # Section 7: VFX
    "VFX-":    "section7_vfx",
    # Section 8: Promotional
    "PROMO-":  "section8_promotional",
    "APP-":    "section8_promotional",
    "SS-":     "section8_promotional/screenshots",
    "SOC-":    "section8_promotional/social",
}

def get_output_folder(asset_id: str) -> str:
    """Determine output folder for an asset based on its ID prefix."""
    # Try longest prefix match first
    sorted_prefixes = sorted(FOLDER_MAP.keys(), key=len, reverse=True)
    for prefix in sorted_prefixes:
        if asset_id.startswith(prefix):
            return os.path.join(OUTPUT_DIR, FOLDER_MAP[prefix])
    # Fallback
    return os.path.join(OUTPUT_DIR, "other")
