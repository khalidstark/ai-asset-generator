"""
Parses DooR_DasH_Visual_Asset_Guide.md and extracts all asset definitions
into structured JSON for the generator pipeline.
"""
import re
import json
from typing import Optional


def parse_md_file(md_path: str) -> list[dict]:
    """Parse the visual asset guide and return a list of asset definitions."""
    with open(md_path, "r", encoding="utf-8") as f:
        content = f.read()

    assets = []

    # Track current section for context
    current_section = ""
    current_subsection = ""

    lines = content.split("\n")
    i = 0
    while i < len(lines):
        line = lines[i]

        # Track sections
        if line.startswith("## Section"):
            current_section = line.strip("# ").strip()
        elif line.startswith("### "):
            current_subsection = line.strip("# ").strip()

        # Detect asset block start: **ASSET-ID** | Tool | Resolution | Format
        # Pattern: **XXX-YYYY** | Some Tool | 1234x5678 | FORMAT
        asset_match = re.match(
            r'\*\*([A-Z]{2,5}-[A-Z0-9]+-?[A-Z0-9]*(?:-[A-Z])?)\*\*\s*\|\s*(.+?)\s*\|\s*(\d+x\d+)\s*\|\s*(.+)',
            line
        )

        if asset_match:
            asset = parse_asset_block(lines, i, asset_match, current_section, current_subsection)
            if asset:
                assets.append(asset)
                # Skip past this block
                i = asset.pop("_end_line", i + 1)
                continue

        i += 1

    # Also parse VFX reference images (different format)
    vfx_assets = parse_vfx_blocks(content, current_section)
    assets.extend(vfx_assets)

    # Also parse animation blocks (FIRST FRAME / LAST FRAME pattern)
    anim_assets = parse_animation_blocks(content)
    # Merge animation data into existing assets or add new ones
    for anim in anim_assets:
        existing = next((a for a in assets if a["id"] == anim["id"]), None)
        if existing:
            existing.update(anim)
        else:
            assets.append(anim)

    # Deduplicate by ID
    seen = set()
    unique = []
    for a in assets:
        if a["id"] not in seen:
            seen.add(a["id"])
            unique.append(a)

    return unique


def parse_asset_block(lines: list[str], start: int, match: re.Match,
                      section: str, subsection: str) -> Optional[dict]:
    """Parse a single asset definition block starting at the given line."""
    asset_id = match.group(1)
    tool = match.group(2).strip()
    resolution = match.group(3).strip()
    fmt = match.group(4).strip()

    asset = {
        "id": asset_id,
        "tool": tool,
        "resolution": resolution,
        "format": fmt,
        "section": section,
        "subsection": subsection,
        "prompt": "",
        "negative": "",
        "notes": "",
        "subject": "",
        "character": "",
        "type": "static",  # default, changed to "animation" if frames detected
        "first_frame_prompt": "",
        "last_frame_prompt": "",
        "motion_notes": "",
        "duration": "",
    }

    # Scan subsequent lines for metadata
    i = start + 1
    end = min(start + 80, len(lines))  # Don't scan too far

    while i < end:
        line = lines[i]

        # Stop at next asset block or section
        if re.match(r'\*\*[A-Z]{2,5}-[A-Z0-9]', line) and i > start + 1:
            break
        if line.startswith("## ") and i > start + 2:
            break

        # Subject
        if line.startswith("**Subject:**"):
            asset["subject"] = line.replace("**Subject:**", "").strip()
        elif line.startswith("**Character:**"):
            asset["character"] = line.replace("**Character:**", "").strip()
        elif line.startswith("**Card:**"):
            asset["subject"] = line.replace("**Card:**", "").strip()
        elif line.startswith("**Cell Type:**"):
            asset["subject"] = line.replace("**Cell Type:**", "").strip()
        elif line.startswith("**Door Style:**"):
            asset["subject"] = line.replace("**Door Style:**", "").strip()
        elif line.startswith("**Icon:**"):
            asset["subject"] = line.replace("**Icon:**", "").strip()
        elif line.startswith("**Expression:**"):
            asset["subject"] = line.replace("**Expression:**", "").strip()

        # Main prompt
        if line.startswith("**PROMPT:**"):
            asset["prompt"] = extract_backtick_content(lines, i)

        # Negative prompt
        if line.startswith("**NEGATIVE:**"):
            asset["negative"] = extract_backtick_content(lines, i)

        # Notes
        if line.startswith("**NOTES:**"):
            asset["notes"] = line.replace("**NOTES:**", "").strip()

        # Animation: first frame
        if line.startswith("**FIRST FRAME:**"):
            asset["type"] = "animation"
            asset["first_frame_prompt"] = extract_backtick_content(lines, i)

        # Animation: last frame
        if line.startswith("**LAST FRAME:**"):
            asset["type"] = "animation"
            asset["last_frame_prompt"] = extract_backtick_content(lines, i)

        # Motion notes
        if line.startswith("**MOTION NOTES:**"):
            asset["motion_notes"] = line.replace("**MOTION NOTES:**", "").strip()

        # Duration
        if line.startswith("**Duration:**"):
            asset["duration"] = line.replace("**Duration:**", "").strip()

        # Reference image prompt (VFX)
        if line.startswith("**REFERENCE IMAGE PROMPT:**"):
            asset["prompt"] = extract_backtick_content(lines, i)

        i += 1

    asset["_end_line"] = i

    # Skip programmatic/non-generatable assets
    if "Programmatic" in tool or "programmatic" in asset.get("notes", ""):
        if not asset["prompt"]:  # Only skip if no reference prompt either
            return None

    return asset


def extract_backtick_content(lines: list[str], start_line: int) -> str:
    """Extract content between backticks on the same or subsequent lines."""
    line = lines[start_line]

    # Check for inline backtick content: **PROMPT:** `content here`
    inline_match = re.search(r'`(.+?)`', line)
    if inline_match:
        return inline_match.group(1)

    # Multi-line: look for backtick on next line
    for j in range(start_line + 1, min(start_line + 5, len(lines))):
        next_line = lines[j].strip()
        if next_line.startswith('`') or next_line.startswith('"'):
            match = re.search(r'`(.+?)`', next_line)
            if match:
                return match.group(1)
            match = re.search(r'"(.+?)"', next_line)
            if match:
                return match.group(1)
        if next_line and not next_line.startswith("**"):
            return next_line.strip('`"')

    return ""


def parse_vfx_blocks(content: str, section: str) -> list[dict]:
    """Parse VFX blocks which have a different format (VFX-XX with reference prompts)."""
    assets = []
    lines = content.split("\n")

    i = 0
    while i < len(lines):
        line = lines[i]

        # Match VFX asset lines: **VFX-01** | tool | type | type
        vfx_match = re.match(r'\*\*(VFX-\d+)\*\*\s*\|', line)
        if vfx_match:
            asset_id = vfx_match.group(1)
            prompts = []  # Can have multiple variants (SCARER/LAUGHER)
            negative = ""
            subject = ""

            # Scan forward for reference prompt(s) and description
            for j in range(i + 1, min(i + 60, len(lines))):
                if lines[j].startswith("**Visual Description:**"):
                    subject = lines[j].replace("**Visual Description:**", "").strip()
                # Match any REFERENCE IMAGE PROMPT line (with optional variant label)
                ref_match = re.match(r'\*\*REFERENCE IMAGE PROMPT(.*?):\*\*', lines[j])
                if ref_match:
                    variant_label = ref_match.group(1).strip(" ()")
                    p = extract_backtick_content(lines, j)
                    if p:
                        prompts.append((variant_label, p))
                if lines[j].startswith("**NEGATIVE:**"):
                    negative = extract_backtick_content(lines, j)
                # Stop at next VFX block or section
                if re.match(r'\*\*VFX-\d+\*\*', lines[j]) and j > i + 1:
                    break
                if lines[j].startswith("## ") and j > i + 2:
                    break

            for idx, (variant, prompt) in enumerate(prompts):
                suffix = f"-{variant.upper().replace(' ', '_')}" if variant and len(prompts) > 1 else ""
                vid = f"{asset_id}{suffix}"
                assets.append({
                    "id": vid,
                    "tool": "Gemini Imagen 3",
                    "resolution": "512x512",
                    "format": "PNG-32",
                    "section": "Section 7: VFX & Particle Effects",
                    "subsection": "",
                    "prompt": prompt,
                    "negative": negative,
                    "notes": f"VFX reference image{(' - ' + variant) if variant else ''}",
                    "subject": subject,
                    "character": "",
                    "type": "static",
                    "first_frame_prompt": "",
                    "last_frame_prompt": "",
                    "motion_notes": "",
                    "duration": "",
                })

        i += 1

    return assets


def parse_animation_blocks(content: str) -> list[dict]:
    """Find animation assets that have FIRST FRAME / LAST FRAME patterns."""
    assets = []
    lines = content.split("\n")

    i = 0
    while i < len(lines):
        line = lines[i]

        # Match animation asset headers with GIF or Animation mention
        anim_match = re.match(
            r'\*\*([A-Z]{2,5}-[A-Z]\d+)\*\*\s*\|.*(?:Animation|GIF)',
            line
        )
        if anim_match:
            asset_id = anim_match.group(1)
            first_prompt = ""
            last_prompt = ""
            motion = ""
            duration = ""
            character = ""
            negative = ""

            for j in range(i + 1, min(i + 40, len(lines))):
                if lines[j].startswith("**Character:**"):
                    character = lines[j].replace("**Character:**", "").strip()
                if lines[j].startswith("**Duration:**"):
                    duration = lines[j].replace("**Duration:**", "").strip()
                if lines[j].startswith("**FIRST FRAME:**"):
                    first_prompt = extract_backtick_content(lines, j)
                if lines[j].startswith("**LAST FRAME:**"):
                    last_prompt = extract_backtick_content(lines, j)
                if lines[j].startswith("**MOTION NOTES:**"):
                    motion = lines[j].replace("**MOTION NOTES:**", "").strip()
                if lines[j].startswith("**NEGATIVE:**"):
                    negative = extract_backtick_content(lines, j)
                if re.match(r'\*\*[A-Z]{2,5}-[A-Z]\d+\*\*', lines[j]) and j > i + 1:
                    break

            if first_prompt and last_prompt:
                # Extract resolution from original line
                res_match = re.search(r'(\d+x\d+)', line)
                resolution = res_match.group(1) if res_match else "512x512"

                assets.append({
                    "id": asset_id,
                    "tool": "Kling AI",
                    "resolution": resolution,
                    "format": "GIF",
                    "section": "Section 1: Character Art" if "CHR" in asset_id else "Section 6: Animations",
                    "subsection": "Animations",
                    "prompt": "",
                    "negative": negative,
                    "notes": "",
                    "subject": character,
                    "character": character,
                    "type": "animation",
                    "first_frame_prompt": first_prompt,
                    "last_frame_prompt": last_prompt,
                    "motion_notes": motion,
                    "duration": duration,
                })

        i += 1

    return assets


def save_parsed_assets(assets: list[dict], output_path: str):
    """Save parsed assets to JSON file."""
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(assets, f, indent=2, ensure_ascii=False)
    print(f"Saved {len(assets)} parsed assets to {output_path}")


def load_parsed_assets(path: str) -> list[dict]:
    """Load previously parsed assets from JSON."""
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


if __name__ == "__main__":
    import config
    assets = parse_md_file(config.MD_FILE)
    save_parsed_assets(assets, config.PARSED_ASSETS_FILE)

    # Print summary
    static_count = sum(1 for a in assets if a["type"] == "static")
    anim_count = sum(1 for a in assets if a["type"] == "animation")
    print(f"\nTotal: {len(assets)} assets ({static_count} static, {anim_count} animations)")

    # Print by section
    sections = {}
    for a in assets:
        sec = a["section"] or "Unknown"
        sections[sec] = sections.get(sec, 0) + 1
    print("\nBy section:")
    for sec, count in sorted(sections.items()):
        print(f"  {sec}: {count}")

    # Print first few for verification
    print("\nFirst 5 assets:")
    for a in assets[:5]:
        print(f"  {a['id']} | {a['type']} | {a['resolution']} | prompt length: {len(a['prompt'])}")
