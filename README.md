# AI Asset Generator

A batch image and animation generator that turns a structured Markdown asset specification into hundreds of finished art files. It was built to produce the full visual asset library (~200+ items) for a tabletop-style game called *DooR DasH*, but the pipeline is generic enough to drive any project whose asset list can be described in a Markdown brief.

It uses:
- **Google Gemini 2.5 Flash Image** (Imagen-class) for static images and animation frames
- **Kling AI** for stitching frames into short videos (optional; `generators/kling.py`, not run by `main.py`)
- **Google Veo 2** as an alternative video backend (optional; `generators/veo.py`, not run by `main.py`)

## What it does

1. **Parses** a long-form Markdown asset guide and extracts every asset definition (ID, resolution, prompt, negative prompt, animation frames, motion notes, etc.) into structured JSON.
2. **Generates** each asset by calling the right model with the right prompt and resolution.
3. **Saves** the output into a clean, section-based folder hierarchy automatically derived from each asset's ID prefix.
4. **Tracks progress** in `progress.json` so a run can be stopped and resumed at any time without re-spending API credits on assets you already finished.
5. **Retries failures** with backoff, respects Gemini rate limits (free tier ~15 req/min), and lets you re-run only the failed items.

## Why it exists

Generating 200+ consistent assets by hand — typing prompts, downloading files, renaming them, organizing folders, re-running the ones that 429'd — is a multi-day grind. This script reduces that to one command and a wait. The Markdown brief becomes the single source of truth for the asset library, so anyone can tweak a prompt and re-render just that one asset.

## Project structure

```
asset_generator/
├── main.py              # Entry point and CLI
├── config.py            # API keys, paths, rate-limit settings, folder map
├── parser.py            # Markdown → structured JSON asset definitions
├── progress.py          # Resumable progress tracker (progress.json)
├── file_manager.py      # Output folder hierarchy + file writing
├── generators/
│   ├── gemini.py        # Image generation (Gemini 2.5 Flash Image)
│   ├── kling.py         # Image-to-video (Kling AI)
│   └── veo.py           # Image-to-video (Google Veo 2, alt to Kling)
├── tests/               # Unit tests (python -m pytest)
├── parsed_assets.json   # Cached parse result (written by main.py)
├── .env.example         # Template for API key environment variables
├── requirements.txt
└── README.md
```

## Setup

### 1. Clone and install

```bash
git clone https://github.com/khalidstark/ai-asset-generator.git
cd ai-asset-generator
pip install -r requirements.txt
```

Python 3.10+ is recommended (the code uses `list[dict]` style type hints).

### 2. Get API keys

| Service | Used for | Where to get it |
| --- | --- | --- |
| Google AI Studio (Gemini) | Static images, animation frames | https://aistudio.google.com — free tier works |
| Kling AI *(optional)* | Frame → video stitching | https://klingai.com |
| Google Veo 2 *(optional)* | Frame → video, alternative to Kling | Uses the same Gemini key |

If you only need static images, the Kling keys can be left blank. Veo 2 needs no extra key.

### 3. Set your keys

Either export them as environment variables (recommended):

```bash
export GEMINI_API_KEY="your_real_key"
export KLING_ACCESS_KEY="your_real_key"
export KLING_SECRET_KEY="your_real_key"
```

…or copy `.env.example` to `.env` and load it into your environment before running (e.g. `set -a; source .env; set +a`, since the file has plain `KEY=value` lines without `export`; the scripts do not read `.env` themselves). `config.py` reads from environment variables first and falls back to safe placeholders, so you never need to paste a real key into source.

### 4. Provide an asset guide

By default `config.py` looks for `DooR_DasH_Visual_Asset_Guide.md` in the parent directory. Change `MD_FILE` and `OUTPUT_DIR` in `config.py` to point at your own brief and desired output folder.

## Asset guide format

Each asset is a block in Markdown that looks like this:

```markdown
**CHR-P01** | Gemini Imagen 3 | 1024x1024 | PNG-32
**Character:** Protagonist hero, front portrait
**PROMPT:** `A friendly cartoon hero with a mischievous grin, ...`
**NEGATIVE:** `blurry, low quality, watermark, text`
**NOTES:** Used on the title screen
```

Animations follow the same shape but include `**FIRST FRAME:**`, `**LAST FRAME:**`, `**MOTION NOTES:**`, and `**Duration:**` fields. The parser also understands `VFX-XX` reference-image blocks. See `parser.py` for the full grammar.

The asset ID prefix (e.g. `CHR-P`, `BRD-T`, `UI-BTN`) decides which subfolder the file lands in — the mapping lives in `FOLDER_MAP` inside `config.py` and is easy to extend.

## Usage

```bash
# Full run — parse the brief and generate everything that isn't done yet
python main.py

# Just parse the brief and write parsed_assets.json (no API calls)
python main.py --parse-only

# Only static images
python main.py --static-only

# Only animations
python main.py --animations-only

# Retry assets that previously failed
python main.py --retry-failed

# Show a progress summary
python main.py --status

# Render a single asset by ID
python main.py --asset CHR-P01

# Force re-parsing of the Markdown file (otherwise it caches to parsed_assets.json)
python main.py --reparse
```

Runs are **resumable** — if the process is killed mid-batch, `progress.json` remembers which assets are done and the next invocation picks up exactly where it left off.

## Tests

```bash
python -m pytest
```

The tests cover the parser, folder mapping, file saving, progress tracking, the `main.py` CLI and generation loop, and the generator helpers; none of them call a real API.

## Output

Assets are written into the `OUTPUT_DIR` configured in `config.py`, organized into section folders based on the asset ID prefix:

```
assets/
├── section1_characters/
│   ├── portraits/        # CHR-P*
│   ├── tokens/           # CHR-S*
│   ├── expressions/      # CHR-E*
│   ├── stationed/        # CHR-MC*
│   └── animations/       # CHR-A*  (+ frames/ subfolder)
├── section2_board/
├── section3_cards/
├── section4_ui/
├── section5_backgrounds/
├── section6_animations/
├── section7_vfx/
└── section8_promotional/
```

## Rate limiting

The Gemini free tier is roughly 15 requests per minute. `config.py` sets a 5-second delay between calls by default, which keeps a single run comfortably under that ceiling. On a 429 the script reads the `retry in Ns` hint from the error, waits, and retries up to 5 times automatically.

## Tuning

Almost everything you'll typically want to change lives in `config.py`:

- `MAX_RETRIES` — how many times to retry a failed asset (default 3)
- `GEMINI_DELAY_SECONDS` — pause between image calls (default 5)
- `KLING_DELAY_SECONDS` — pause between animation assets in `main.py`; `KLING_POLL_INTERVAL`, `KLING_MAX_WAIT` — video generation timing in `generators/kling.py`
- `POLL_INTERVAL`, `MAX_WAIT` in `generators/veo.py` — Veo 2 polling timing (15 s and 600 s by default); these are not in `config.py`
- `OUTPUT_DIR` — where finished assets are written
- `MD_FILE` — path to your asset brief
- `FOLDER_MAP` — asset-ID-prefix → output-subfolder mapping

## Notes on costs

- **Gemini 2.5 Flash Image** has a free tier that's enough for a few hundred images per day, but check the latest quotas before committing to a large run.
- **Kling AI** and **Veo 2** are paid per video, but `main.py` only generates the first and last frames of each animation (Gemini); the video step happens only if you call `generators/kling.py` or `generators/veo.py` yourself. Use `--static-only` while you're iterating on prompts and only kick off animation runs once the frames look right.

## License

Released for personal use and learning. Bring your own API keys; you are responsible for staying within the terms of service of each provider you call.
