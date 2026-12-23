#!/usr/bin/env python3
"""
Generate GitHub Profile README & Vector Card Assets
from profile.yaml (or profile.json).

Usage:
    python3 generate.py
"""

import os
import sys
import json
import html
import re
import base64
import argparse
import urllib.request
import textwrap
import xml.etree.ElementTree as ET

# Try loading YAML; fallback to JSON if PyYAML isn't available
try:
    import yaml
    HAS_YAML = True
except ImportError:
    HAS_YAML = False

WORKSPACE_DIR = os.path.dirname(os.path.abspath(__file__))
CONFIG_YAML = os.path.join(WORKSPACE_DIR, "profile.yaml")
CONFIG_JSON = os.path.join(WORKSPACE_DIR, "profile.json")
CARDS_DIR = os.path.join(WORKSPACE_DIR, "assets", "cards")
FONTS_DIR = os.path.join(WORKSPACE_DIR, "assets", "fonts")
PORTRAIT_TEMPLATE = os.path.join(WORKSPACE_DIR, "assets", "portrait-template.svg")
README_PATH = os.path.join(WORKSPACE_DIR, "README.md")

os.makedirs(CARDS_DIR, exist_ok=True)

THEMES = {
    "dark": {
        "card_bg": "#142c28",
        "card_bg_end": "#16322d",
        "sky": "#193631",
        "s1": "#17352f",
        "s2": "#1c4038",
        "s3": "#224b42",
        "s4": "#28564c",
        "fold": "#264740",
        "border": "#2b4a42",
        "border_soft": "#223d36",
        "text_primary": "#e2ebe0",
        "text_secondary": "#c0ccc0",
        "text_muted": "#8ea196",
        "accent": "#d7b780",
        "accent_soft": "rgba(215, 183, 128, 0.12)",
        "accent_border": "rgba(215, 183, 128, 0.34)",
        "tag_bg": "rgba(182, 170, 135, 0.10)",
        "tag_border": "rgba(215, 183, 128, 0.24)",
        "tag_text": "#d7b780",
        "glow": "#d7b780",
        "glow_opacity": "0.10",
        "badge_bg": "#0f221f",
        "badge_border": "#2b4a42",
        "dot_off": "#3d5549",
        "btn_cta_bg": "#d7b780",
        "btn_cta_text": "#102522",
        # Portrait tokens (Patina Dark)
        "p_accent": "#d7b780",
        "p_clothShade": "#4e6a60",
        "p_fabric": "#789083",
        "p_hair": "#375149",
        "p_hairLight": "#62776a",
        "p_net": "#b6aa87",
        "p_paperInk": "#e7d7b8",
        "p_sclera": "#efe5d0",
        "p_skin": "#d9c59e",
        "p_stroke": "#0b201d",
        "p_tone": "#ae966f",
    },
    "light": {
        "card_bg": "#f4f7f1",
        "card_bg_end": "#dce5dc",
        "sky": "#e6ede5",
        "s1": "#e5ede4",
        "s2": "#d8e4d8",
        "s3": "#cad9cb",
        "s4": "#bdd0bf",
        "fold": "#dce5dc",
        "border": "#c3d1c4",
        "border_soft": "#d7e1d7",
        "text_primary": "#183833",
        "text_secondary": "#35534d",
        "text_muted": "#5d776e",
        "accent": "#6e4e29",
        "accent_soft": "rgba(110, 78, 41, 0.09)",
        "accent_border": "rgba(110, 78, 41, 0.28)",
        "tag_bg": "rgba(75, 105, 93, 0.08)",
        "tag_border": "rgba(75, 105, 93, 0.24)",
        "tag_text": "#2c4c42",
        "glow": "#6e4e29",
        "glow_opacity": "0.06",
        "badge_bg": "#e9efe7",
        "badge_border": "#c3d1c4",
        "dot_off": "#c3d4c7",
        "btn_cta_bg": "#183833",
        "btn_cta_text": "#fafaf4",
        # Portrait tokens (Patina Light)
        "p_accent": "#6e4e29",
        "p_clothShade": "#a9beb0",
        "p_fabric": "#cedcd0",
        "p_hair": "#8fa599",
        "p_hairLight": "#b7c7b8",
        "p_net": "#4b695d",
        "p_paperInk": "#fffaf0",
        "p_sclera": "#faf4e6",
        "p_skin": "#f2ebda",
        "p_stroke": "#213b35",
        "p_tone": "#dccbad",
    }
}

def _font_face_css(family, filename):
    path = os.path.join(FONTS_DIR, filename)
    if not os.path.exists(path):
        return ""
    with open(path, "rb") as f:
        b64 = base64.b64encode(f.read()).decode("ascii")
    return f'@font-face {{ font-family: "{family}"; font-weight: 100 1000; src: url("data:font/woff2;base64,{b64}") format("woff2"); }}'

FONTS_CSS = (
    _font_face_css("dm", "dm.woff2") + "\n" +
    _font_face_css("space", "space.woff2") + "\n" +
    _font_face_css("hand", "hand.woff2") + """
  .sans { font-family: "dm", Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif; }
  .space { font-family: "space", "dm", Inter, -apple-system, sans-serif; }
  .hand { font-family: "hand", Georgia, cursive, serif; }
  .serif { font-family: Georgia, "Times New Roman", serif; }
  .mono { font-family: "JetBrains Mono", ui-monospace, SFMono-Regular, Menlo, Monaco, Consolas, monospace; }
"""
)

def esc(text):
    if text is None:
        return ""
    return html.escape(str(text), quote=True)

def load_config():
    if os.path.exists(CONFIG_YAML) and HAS_YAML:
        with open(CONFIG_YAML, "r", encoding="utf-8") as f:
            return yaml.safe_load(f)
    elif os.path.exists(CONFIG_JSON):
        with open(CONFIG_JSON, "r", encoding="utf-8") as f:
            return json.load(f)
    else:
        print(f"Error: Config file not found at {CONFIG_YAML} or {CONFIG_JSON}")
        sys.exit(1)

# ------------------------------------------------------------------------------
# GITHUB API LIVE SYNC
# ------------------------------------------------------------------------------

def fetch_github_repos(username="ccd97"):
    """Fetch public repositories from GitHub API with optional token authentication."""
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    headers = {
        "User-Agent": "GitHub-Profile-Card-Generator",
        "Accept": "application/vnd.github.v3+json"
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    url = f"https://api.github.com/users/{username}/repos?per_page=100"
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        print(f"[WARN] Unable to fetch repos from GitHub API ({e}). Falling back to local data.")
        return None

def get_existing_stats(proj_id):
    """Extracts existing (stars, forks) from the currently generated dark SVG card on disk."""
    svg_file = os.path.join(CARDS_DIR, f"card-{proj_id}-dark.svg")
    if not os.path.exists(svg_file):
        return 0, 0
    try:
        with open(svg_file, "r", encoding="utf-8") as f:
            content = f.read()
        nums = re.findall(r'class="mono">(\d+)</text>', content)
        if len(nums) >= 2:
            return int(nums[-2]), int(nums[-1])
    except Exception:
        pass
    return 0, 0

def sync_stats(config, only_if_increased=False):
    """
    Fetches live stats from GitHub API and populates stars/forks directly into config in-memory.
    Compares with existing SVG numbers on disk.
    If only_if_increased=True and no star/fork count has increased, returns (False, config).
    """
    repos_data = fetch_github_repos("ccd97")
    repo_map = {r["name"].lower(): r for r in repos_data} if repos_data else {}
    total_stars = sum(r.get("stargazers_count", 0) for r in repos_data) if repos_data else 0
    total_forks = sum(r.get("forks_count", 0) for r in repos_data) if repos_data else 0
    total_repos = len(repos_data) if repos_data else 0

    proj_items = config.get("projects", {}).get("items", [])
    
    increased_items = []
    changed_items = []

    for proj in proj_items:
        p_id = proj.get("id")
        old_stars, old_forks = get_existing_stats(p_id)
        repo_ref = proj.get("repo", "")

        if repo_ref == "_all":
            new_stars = total_stars if repos_data else old_stars
            new_forks = total_forks if repos_data else old_forks
            if total_repos:
                tags = proj.get("tags", [])
                proj["tags"] = [t for t in tags if not t.endswith("Repos")] + [f"{total_repos} Repos"]
        else:
            repo_name = repo_ref.split("/")[-1].lower() if repo_ref else proj.get("title", "").lower()
            repo_info = repo_map.get(repo_name)
            if repo_info:
                new_stars = int(repo_info.get("stargazers_count", 0))
                new_forks = int(repo_info.get("forks_count", 0))
            else:
                new_stars = old_stars
                new_forks = old_forks

        proj["stars"] = new_stars
        proj["forks"] = new_forks

        if (new_stars > old_stars) or (new_forks > old_forks):
            increased_items.append((proj.get('title'), f"stars: {old_stars}->{new_stars}", f"forks: {old_forks}->{new_forks}"))
        if (new_stars != old_stars) or (new_forks != old_forks):
            changed_items.append((proj.get('title'), f"stars: {old_stars}->{new_stars}", f"forks: {old_forks}->{new_forks}"))

    if only_if_increased and not increased_items:
        print("[SYNC] No star or fork count increase detected across any project. Skipping regeneration and commit.")
        return False, config

    if increased_items:
        print(f"[SYNC] Detected count increase in {len(increased_items)} project(s):")
        for title, s_diff, f_diff in increased_items:
            print(f"  • {title}: {s_diff}, {f_diff}")
    elif changed_items:
        print(f"[SYNC] Detected count changes in {len(changed_items)} project(s).")
    else:
        print("[SYNC] All stats are up to date.")

    return True, config


def save_svg(filename, content):
    content = content.strip() + "\n"
    try:
        ET.fromstring(content)
    except Exception as e:
        print(f"ERROR: XML validation failed for {filename}: {e}")
        raise e

    target_path = os.path.join(CARDS_DIR, filename)
    with open(target_path, "w", encoding="utf-8") as f:
        f.write(content)

# ------------------------------------------------------------------------------
# SVG BUILDERS
# ------------------------------------------------------------------------------

def load_portrait_svg(theme):
    """Loads the clean HeroPortrait SVG template and resolves theme tokens."""
    if not os.path.exists(PORTRAIT_TEMPLATE):
        return ""
    c = THEMES[theme]
    with open(PORTRAIT_TEMPLATE, "r", encoding="utf-8") as f:
        svg = f.read()
    svg = svg.replace("{{id_prefix}}", f"p_{theme}")
    for key in [
        "p_accent", "p_clothShade", "p_fabric", "p_hair", "p_hairLight",
        "p_net", "p_paperInk", "p_sclera", "p_skin", "p_stroke", "p_tone"
    ]:
        svg = svg.replace("{{" + key + "}}", c[key])
    return svg

def build_hero(hero_data, theme):
    c = THEMES[theme]
    w, h = 850, 186
    name = esc(hero_data.get("name", "Cyprien Dcunha"))
    website_text = esc(hero_data.get("website_text", "cyprien.in ↗"))
    headline_raw = str(hero_data.get("headline", "")).strip()
    status_badge = esc(hero_data.get("status", {}).get("badge", "CURRENTLY"))
    status_text = esc(hero_data.get("status", {}).get("text", ""))

    # Put role/experience and specialization on separate lines when separated by '｜'
    if " ｜ " in headline_raw:
        role_part, spec_part = headline_raw.rsplit(" ｜ ", 1)
        role_part = role_part.strip()
        spec_part = spec_part.replace(" ｜ ", " · ").strip()
    else:
        role_part = headline_raw
        spec_part = ""

    # Match portfolio.css .hero h1 (italic first name + regular last name) & .jobline/.subline (space)
    name_parts = hero_data.get("name", "Cyprien Dcunha").split(" ", 1)
    first_name = esc(name_parts[0])
    last_name = esc(name_parts[1]) if len(name_parts) > 1 else ""

    if " ｜ " in role_part:
        cur_role, past_role = [esc(p.strip()) for p in role_part.split(" ｜ ", 1)]
        jobline_svg = (
            f'  <text x="28" y="102" fill="{c["text_primary"]}" font-size="13.5" font-weight="600" class="space">'
            f'{cur_role}<tspan fill="{c["accent"]}" font-weight="400">  |  </tspan>'
            f'<tspan fill="{c["text_secondary"]}" font-weight="450">{past_role}</tspan></text>'
        )
    else:
        jobline_svg = f'  <text x="28" y="102" fill="{c["text_primary"]}" font-size="13.5" font-weight="600" class="space">{esc(role_part)}</text>'

    subline_svg = (
        f'  <text x="28" y="122" fill="{c["text_muted"]}" font-size="12.5" class="space">{esc(spec_part)}</text>'
        if spec_part else ""
    )

    status_label = "Currently" if status_badge.upper() == "CURRENTLY" else status_badge
    status_y = 154
    portrait_inner = load_portrait_svg(theme)

    # Even fainter, non-distracting blueprint grid + faceted crystal terrain
    grid_lines = []
    for gx in range(0, w, 38):
        grid_lines.append(f'    <line x1="{gx}" y1="0" x2="{gx}" y2="{h}" stroke="{c["border"]}" stroke-opacity="0.09" stroke-width="0.7"/>')
    for gy in range(0, h, 38):
        grid_lines.append(f'    <line x1="0" y1="{gy}" x2="{w}" y2="{gy}" stroke="{c["border"]}" stroke-opacity="0.09" stroke-width="0.7"/>')
    grid_svg = "\n".join(grid_lines)

    polys = [
        ("410,186 495,122 550,186", c["s1"], "0.20"),
        ("495,122 585,92 550,186", c["s2"], "0.22"),
        ("585,92 655,142 550,186", c["s3"], "0.20"),
        ("585,92 695,66 655,142", c["s4"], "0.16"),
        ("655,142 740,112 695,66", c["s2"], "0.18"),
        ("655,142 750,186 550,186", c["s1"], "0.21"),
        ("740,112 850,78 850,186", c["s3"], "0.20"),
        ("695,66 850,78 740,112", c["s4"], "0.15"),
        ("325,186 410,186 385,152", c["s1"], "0.15"),
        ("385,152 495,122 410,186", c["s2"], "0.17"),
    ]
    polys_svg = "\n".join(
        f'    <polygon points="{pts}" fill="{col}" opacity="{op}" stroke="{c["accent"]}" stroke-opacity="0.05" stroke-width="0.75"/>'
        for pts, col, op in polys
    )

    svg = f"""<svg width="100%" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg">
<defs>
  <clipPath id="clip-hero-{theme}">
    <rect width="{w}" height="{h}" rx="10"/>
  </clipPath>
  <linearGradient id="bg-hero-{theme}" x1="0" y1="0" x2="{w}" y2="{h}" gradientUnits="userSpaceOnUse">
    <stop offset="0%" stop-color="{c['card_bg']}"/>
    <stop offset="100%" stop-color="{c['card_bg_end']}"/>
  </linearGradient>
  <linearGradient id="gfade-hero-{theme}" x1="260" y1="0" x2="{w}" y2="0" gradientUnits="userSpaceOnUse">
    <stop offset="0%" stop-color="#000" stop-opacity="0.10"/>
    <stop offset="100%" stop-color="#fff" stop-opacity="1"/>
  </linearGradient>
  <mask id="gmask-hero-{theme}">
    <rect width="{w}" height="{h}" fill="url(#gfade-hero-{theme})"/>
  </mask>
  <radialGradient id="glow-hero-{theme}" cx="610" cy="110" r="260" gradientUnits="userSpaceOnUse">
    <stop offset="0%" stop-color="{c['accent']}" stop-opacity="0.08"/>
    <stop offset="100%" stop-color="{c['accent']}" stop-opacity="0"/>
  </radialGradient>
</defs>
<style>{FONTS_CSS}</style>
  <rect width="{w}" height="{h}" rx="10" fill="url(#bg-hero-{theme})" stroke="{c['border']}" stroke-width="1.2"/>
  <g clip-path="url(#clip-hero-{theme})">
    <g mask="url(#gmask-hero-{theme})">
{grid_svg}
    </g>
{polys_svg}
    <rect width="{w}" height="{h}" fill="url(#glow-hero-{theme})"/>
    <g transform="translate(628, 6) scale(0.41)">
      {portrait_inner}
    </g>
  </g>
  <text x="28" y="34" fill="{c['accent']}" font-size="12" font-weight="600" class="mono" letter-spacing="0.6">cyprien.in</text>
  <line x1="28" y1="39" x2="104" y2="39" stroke="{c['accent_border']}" stroke-width="1"/>
  <g transform="translate(110, 20.5) scale(0.78)">
    <path d="M5 19L19 5M9 5h10v10" stroke="{c['accent']}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
  </g>
  <text x="28" y="76" class="serif"><tspan fill="{c['text_primary']}" font-size="35" font-style="italic" font-weight="400">{first_name}</tspan><tspan fill="{c['text_secondary']}" font-size="31" font-weight="400" dx="10">{last_name}</tspan></text>
{jobline_svg}
{subline_svg}
  <text x="28" y="{status_y}" transform="rotate(-3 28 {status_y})" fill="{c['accent']}" font-size="18.5" class="hand">{status_label}</text>
  <text x="96" y="{status_y - 1.5}" fill="{c['text_secondary']}" font-size="12" class="sans">{status_text}</text>
</svg>"""
    save_svg(f"card-hero-{theme}.svg", svg)

def build_experience(exp_data, theme):
    c = THEMES[theme]
    # Native 850-wide banner: at README 100% width it renders ~1:1, so fonts
    # read at their designed size (the old 415-wide card rendered 2x here).
    w, h = 850, 216
    items = exp_data.get("items", [])

    y_step = 48
    start_y = 32
    line_end_y = start_y + (len(items) - 1) * y_step if items else start_y

    rows_svg = []
    for i, item in enumerate(items):
        cy = start_y + i * y_step
        dot_color = c["accent"] if item.get("active") else c["dot_off"]
        dot_r = 4.0 if item.get("active") else 3.5
        company_color = c["accent"] if item.get("active") else c["text_primary"]
        
        company = esc(item.get("company", ""))
        team = esc(item.get("team", ""))
        period = esc(item.get("period", ""))
        role = esc(item.get("role", ""))
        location = esc(item.get("location", ""))
        muted_color = c["text_muted"]
        team_tspan = f'<tspan fill="{muted_color}" font-size="11" font-weight="400" class="sans"> · {team}</tspan>' if team else ""

        rows_svg.append(f"""  <circle cx="53" cy="{cy}" r="{dot_r}" fill="{dot_color}"/>
  <text x="82" y="{cy + 1}"><tspan fill="{company_color}" font-size="14" font-weight="600" class="sans">{company}</tspan>{team_tspan}</text>
  <text x="809" y="{cy + 1}" text-anchor="end" fill="{c['text_muted']}" font-size="10" class="mono">{period}</text>
  <text x="82" y="{cy + 18}" fill="{c['text_secondary']}" font-size="12" class="sans">{role}</text>
  <text x="809" y="{cy + 18}" text-anchor="end" fill="{c['text_muted']}" font-size="9" class="mono">{location}</text>""")

    content = "\n".join(rows_svg)

    svg = f"""<svg width="100%" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg">
<defs>
  <radialGradient id="glow-exp-{theme}" cx="800" cy="0" r="280" gradientUnits="userSpaceOnUse">
    <stop offset="0%" stop-color="{c['glow']}" stop-opacity="{c['glow_opacity']}"/>
    <stop offset="100%" stop-color="{c['glow']}" stop-opacity="0"/>
  </radialGradient>
</defs>
<style>{FONTS_CSS}</style>
  <rect width="{w}" height="{h}" rx="8" fill="{c['card_bg']}" stroke="{c['border']}" stroke-width="1"/>
  <rect width="{w}" height="{h}" rx="8" fill="url(#glow-exp-{theme})"/>
  <line x1="53" y1="{start_y}" x2="53" y2="{line_end_y}" stroke="{c['border']}" stroke-width="1.5"/>
{content}
</svg>"""
    save_svg(f"card-experience-{theme}.svg", svg)

def build_contact_card(item, theme):
    c = THEMES[theme]
    w, card_h, canvas_h = 415, 90, 90
    item_id = item.get("id", "contact")
    label = esc(item.get("label", ""))
    val = esc(item.get("value", ""))
    icon_type = item.get("icon", "email")

    if icon_type == "email":
        icon_svg = f"""  <g transform="translate(29, 34) scale(1.4)">
    <rect width="20" height="15" rx="3" fill="none" stroke="{c['accent']}" stroke-width="1.35"/>
    <path d="M2 3l8 5 8-5" stroke="{c['accent']}" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"/>
  </g>"""
    elif icon_type == "linkedin":
        icon_svg = f"""  <g transform="translate(29, 32) scale(1.4)">
    <rect width="20" height="18" rx="3.5" fill="none" stroke="{c['accent']}" stroke-width="1.35"/>
    <path d="M5 8v6M5 5v.01M10 14v-4a2 2 0 0 1 4 0v4M10 10v4" stroke="{c['accent']}" stroke-width="1.35" stroke-linecap="round"/>
  </g>"""
    elif icon_type == "resume":
        icon_svg = f"""  <g transform="translate(31, 32) scale(1.4)">
    <path d="M2 1h9l4 4v10a2 2 0 0 1-2 2H2a2 2 0 0 1-2-2V3a2 2 0 0 1 2-2z" fill="none" stroke="{c['accent']}" stroke-width="1.35"/>
    <path d="M11 1v4h4M5 9h6M5 13h7" stroke="{c['accent']}" stroke-width="1.35" stroke-linecap="round"/>
  </g>"""
    else:
        icon_svg = f"""  <g transform="translate(29, 32) scale(1.4)">
    <circle cx="10" cy="10" r="8" fill="none" stroke="{c['accent']}" stroke-width="1.35"/>
    <path d="M10 6v8M6 10h8" stroke="{c['accent']}" stroke-width="1.35" stroke-linecap="round"/>
  </g>"""

    svg = f"""<svg width="100%" height="{canvas_h}" viewBox="0 0 {w} {canvas_h}" fill="none" xmlns="http://www.w3.org/2000/svg">
<style>{FONTS_CSS}</style>
  <rect width="{w}" height="{card_h}" rx="8" fill="{c['card_bg']}" stroke="{c['border']}" stroke-width="1"/>
  <rect x="16" y="18" width="54" height="54" rx="8" fill="{c['sky']}" stroke="{c['border_soft']}" stroke-width="1"/>
{icon_svg}
  <text x="84" y="36" fill="{c['accent']}" font-size="11" font-weight="600" class="mono" letter-spacing="1.2">{label}</text>
  <text x="84" y="61" fill="{c['text_primary']}" font-size="16" font-weight="500" class="sans">{val}</text>
  <g transform="translate(375, 35) scale(0.85)">
    <path d="M5 19L19 5M9 5h10v10" stroke="{c['accent']}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
  </g>
</svg>"""
    save_svg(f"card-{item_id}-{theme}.svg", svg)

def build_section_header(filename, title, subtitle, theme):
    c = THEMES[theme]
    w, h = 850, 32
    title_escaped = esc(title)
    sub_escaped = esc(subtitle).strip() if subtitle else ""
    title_width_approx = len(title) * 11 + 14

    sub_svg = f'<text x="{title_width_approx}" y="22" fill="{c["text_muted"]}" font-size="12.5" class="sans">· {sub_escaped}</text>' if sub_escaped else ''
    line_x = title_width_approx + (len(sub_escaped) * 7 + 16 if sub_escaped else 0)

    svg = f"""<svg width="100%" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg">
<style>{FONTS_CSS}</style>
  <text x="2" y="22" fill="{c['text_primary']}" font-size="20" font-weight="600" class="serif">{title_escaped}</text>
  {sub_svg}
  <line x1="{line_x}" y1="17" x2="{w}" y2="17" stroke="{c['border_soft']}" stroke-width="1"/>
</svg>"""
    save_svg(f"{filename}-{theme}.svg", svg)

def project_icon_svg(proj_id, color, accent):
    icons = {
        "proj-lld": f'<g fill="none"><rect x="2" y="2.5" width="14" height="13" rx="2" stroke="{color}" stroke-width="1.35"/><path d="M7.2 6C6.2 6 6 6.6 6 7.3v1c0 .5-.4.7-.8.7.4 0 .8.2.8.7v1c0 .7.2 1.3 1.2 1.3M10.8 6c1 0 1.2.6 1.2 1.3v1c0 .5.4.7.8.7-.4 0-.8.2-.8.7v1c0 .7-.2 1.3-1.2 1.3" stroke="{accent}" stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"/></g>',
        "proj-sd": f'<g fill="none"><rect x="2" y="2" width="5" height="5" rx="1" stroke="{color}" stroke-width="1.3"/><rect x="11" y="11" width="5" height="5" rx="1" stroke="{accent}" stroke-width="1.3"/><rect x="11" y="2" width="5" height="5" rx="1" stroke="{color}" stroke-width="1.3"/><path d="M7 4.5h4M13.5 7v4M7 5.5L11 12.5" stroke="{color}" stroke-width="1.2" stroke-linecap="round"/></g>',
        "proj-hellonn": f'<g fill="none"><circle cx="3.5" cy="5" r="1.8" fill="{accent}"/><circle cx="3.5" cy="13" r="1.8" fill="{accent}"/><circle cx="9" cy="9" r="2" stroke="{color}" stroke-width="1.4"/><circle cx="14.5" cy="5" r="1.8" fill="{color}"/><circle cx="14.5" cy="13" r="1.8" fill="{color}"/><path d="M5 5.8L7.3 7.8M5 12.2L7.3 10.2M10.7 7.8L13 5.8M10.7 10.2L13 12.2" stroke="{color}" stroke-width="1.1"/></g>',
        "proj-voicetune": f'<g fill="none"><path d="M2 9v0M5 6v6M8 3v12M11 5v8M14 7v4M17 9v0" stroke="{accent}" stroke-width="1.6" stroke-linecap="round"/></g>',
        "proj-cpsolutions": f'<g fill="none"><path d="M6 5L2.5 9 6 13M12 5l3.5 4L12 13M10 3.5l-2 11" stroke="{color}" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></g>',
        "proj-cptest": f'<g fill="none"><path d="M3 4h12M3 9h7M3 14h5" stroke="{color}" stroke-width="1.4" stroke-linecap="round"/><path d="M11 12l2 2 3.5-4" stroke="{accent}" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></g>',
        "proj-imgclassify": f'<g fill="none"><path d="M2.5 6V4a1.5 1.5 0 011.5-1.5h2M12 2.5h2A1.5 1.5 0 0115.5 4v2M15.5 12v2a1.5 1.5 0 01-1.5 1.5h-2M6 15.5H4A1.5 1.5 0 012.5 14v-2" stroke="{color}" stroke-width="1.4" stroke-linecap="round"/><rect x="5.5" y="5.5" width="7" height="7" rx="1.2" stroke="{accent}" stroke-width="1.3"/><circle cx="9" cy="9" r="1.4" fill="{accent}"/></g>',
        "proj-allrepos": f'<g fill="none"><path d="M3 4.5A1.5 1.5 0 014.5 3h3.2l1.3 1.5h4.5A1.5 1.5 0 0115 6v7.5a1.5 1.5 0 01-1.5 1.5h-9A1.5 1.5 0 013 13.5v-9z" stroke="{color}" stroke-width="1.4"/><path d="M7 9.5h4M9 7.5v4" stroke="{accent}" stroke-width="1.4" stroke-linecap="round"/></g>',
    }
    return icons.get(proj_id, icons["proj-allrepos"])

def build_project_card(proj, theme):
    c = THEMES[theme]
    w, h = 415, 124
    card_id = proj.get("id", "proj")
    filename = f"card-{card_id}-{theme}.svg"
    title = esc(proj.get("title", ""))
    raw_badge = proj.get("badge", "")
    b_clean = str(raw_badge).replace("↗", "").strip()
    badge_text = esc(f"{b_clean} ↗") if b_clean else ""
    tags = proj.get("tags", [])

    # Destination hint so the user knows where clicking goes
    url = str(proj.get("url", ""))
    if "cyprien.in/" in url:
        dest_hint = url.split("https://")[-1].rstrip("/")
    elif "github.com/ccd97" in url:
        dest_hint = "github.com/ccd97" if "_all" in str(proj.get("repo")) else f"github.com/ccd97/{proj.get('repo', '')}"
    else:
        dest_hint = esc(proj.get("repo", ""))
    dest_hint = esc(dest_hint)

    desc_raw = proj.get("desc", [])
    if isinstance(desc_raw, str):
        desc_lines = textwrap.wrap(desc_raw, width=66)[:2]
    else:
        desc_lines = desc_raw[:2]

    desc_svg_elements = []
    y_start = 65
    for i, line in enumerate(desc_lines[:2]):
        desc_svg_elements.append(f'<text x="16" y="{y_start + i * 15}" fill="{c["text_secondary"]}" font-size="11" class="sans">{esc(line)}</text>')
    desc_svg = "\n  ".join(desc_svg_elements)

    # Clean dot-separated monospace tags (no pill boxes)
    tags_line = esc("  ·  ".join(tags))
    footer_y = 104
    tags_svg = f'  <text x="16" y="{footer_y}" fill="{c["accent"]}" font-size="9.2" font-weight="500" class="mono">{tags_line}</text>'

    # Clean link label & bold vector arrow (no pill, no fold)
    card_shape = f'  <rect width="{w}" height="{h}" rx="8" fill="{c["card_bg"]}" stroke="{c["border"]}" stroke-width="1"/>'

    badge_svg = ""
    if b_clean:
        arrow_x = w - 33
        label_x = arrow_x - 3
        badge_svg = f"""  <text x="{label_x}" y="28" text-anchor="end" fill="{c['accent']}" font-size="9.5" font-weight="600" class="mono">{esc(b_clean)}</text>
  <g transform="translate({arrow_x}, 15.5) scale(0.72)">
    <path d="M5 19L19 5M9 5h10v10" stroke="{c['accent']}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
  </g>"""

    # Plain stats (stars & forks, no pill box) - keep last two class="mono">(\d+)</text> intact for get_existing_stats
    stats_svg = ""
    if proj.get("stars") is not None and proj.get("forks") is not None:
        s_str = str(proj.get("stars"))
        f_str = str(proj.get("forks"))
        fork_txt_x = w - 16 - len(f_str) * 6.5
        fork_x = fork_txt_x - 14
        star_txt_x = fork_x - 10 - len(s_str) * 6.5
        star_x = star_txt_x - 15

        star_path = "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.75.75 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z"
        fork_path = "M5 5.372v.878c0 .414.336.75.75.75h4.5a.75.75 0 0 0 .75-.75v-.878a2.25 2.25 0 1 1 1.5 0v.878a2.25 2.25 0 0 1-2.25 2.25h-1.5v2.128a2.251 2.251 0 1 1-1.5 0V8.5h-1.5A2.25 2.25 0 0 1 3 6.25v-.878a2.25 2.25 0 1 1 2 0ZM3.25 3.5a.75.75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0Zm8 0a.75.75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0ZM7.25 13a.75.75 0 1 0 1.5 0 .75.75 0 0 0-1.5 0Z"

        stats_svg = f"""  <g transform="translate({star_x}, {footer_y - 9.5}) scale(0.74)">
    <path d="{star_path}" fill="{c['text_muted']}"/>
  </g>
  <text x="{star_txt_x}" y="{footer_y}" fill="{c['text_muted']}" font-size="10.5" font-weight="500" class="mono">{s_str}</text>
  <g transform="translate({fork_x}, {footer_y - 9.5}) scale(0.74)">
    <path d="{fork_path}" fill="{c['text_muted']}"/>
  </g>
  <text x="{fork_txt_x}" y="{footer_y}" fill="{c['text_muted']}" font-size="10.5" font-weight="500" class="mono">{f_str}</text>"""

    icon_inner = project_icon_svg(card_id, c["text_primary"], c["accent"])

    svg = f"""<svg width="100%" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg">
<style>{FONTS_CSS}</style>
{card_shape}
  <rect x="16" y="14" width="34" height="34" rx="7" fill="{c['sky']}" stroke="{c['border_soft']}" stroke-width="1"/>
  <g transform="translate(24, 22)">
    {icon_inner}
  </g>
  <text x="60" y="28" fill="{c['text_primary']}" font-size="14.5" font-weight="600" class="space">{title}</text>
  <text x="60" y="43" fill="{c['text_muted']}" font-size="8.8" class="mono">{dest_hint}</text>
{badge_svg}
  {desc_svg}
{tags_svg}
{stats_svg}
</svg>"""
    save_svg(filename, svg)

def build_skills(skills_data, theme):
    c = THEMES[theme]
    w = 850
    categories = skills_data.get("categories", [])

    row_step = 30
    start_y = 26
    cur_y = start_y
    svg_rows = []

    for i, cat in enumerate(categories):
        name = esc(cat.get("name", ""))
        lines = cat.get("lines", [])

        svg_rows.append(f"""  <circle cx="24" cy="{cur_y - 3.5}" r="3" fill="{c['accent']}"/>
  <text x="36" y="{cur_y}" fill="{c['accent']}" font-size="9.5" font-weight="600" class="mono" letter-spacing="1.2">{name}</text>""")

        for j, line in enumerate(lines):
            ly = cur_y + j * 18
            line_spaced = esc(line).replace(" · ", "  ·  ")
            svg_rows.append(f"""  <text x="176" y="{ly}" fill="{c['text_primary']}" font-size="10.5" class="mono" xml:space="preserve">{line_spaced}</text>""")

        block_end_y = cur_y + (len(lines) - 1) * 18
        if i < len(categories) - 1:
            div_y = block_end_y + 11.5
            svg_rows.append(f"""  <line x1="20" y1="{div_y}" x2="830" y2="{div_y}" stroke="{c['border_soft']}" stroke-width="0.9" stroke-dasharray="3 3"/>""")
        cur_y = block_end_y + row_step

    h = cur_y - row_step + 18
    content = "\n".join(svg_rows)

    svg = f"""<svg width="100%" height="{h}" viewBox="0 0 {w} {h}" fill="none" xmlns="http://www.w3.org/2000/svg">
<style>{FONTS_CSS}</style>
  <rect width="{w}" height="{h}" rx="8" fill="{c['card_bg']}" stroke="{c['border']}" stroke-width="1"/>
{content}
</svg>"""
    save_svg(f"card-skills-{theme}.svg", svg)

# ------------------------------------------------------------------------------
# README.md BUILDER
# ------------------------------------------------------------------------------

def build_readme(config):
    hero = config.get("hero", {})
    projects = config.get("projects", {})
    contact = config.get("contact", {})

    lines = []
    
    # Hero (use animated .gif if present, else .svg)
    lines.append('<!-- HERO -->')
    hero_url = esc(hero.get("website_url", "https://cyprien.in/"))
    hero_name = esc(hero.get("name", "Cyprien Dcunha"))
    hero_ext = "gif" if os.path.exists(os.path.join(CARDS_DIR, "card-hero-dark.gif")) else "svg"
    lines.append(f'<p><a href="{hero_url}" target="_blank"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/cards/card-hero-dark.{hero_ext}"><source media="(prefers-color-scheme: light)" srcset="assets/cards/card-hero-light.{hero_ext}"><img src="assets/cards/card-hero-dark.{hero_ext}" width="100%" alt="{hero_name}" /></picture></a></p>\n')
    # No <br/> here: the paragraph margin alone (16px) sets the rhythm,
    # matching every other section transition on the page.

    # Contact (3-up row under the hero) + Experience (full width below).
    # All tiles are plain centered inline flow: no floats, no align
    # attributes, so no GitHub align padding and no mobile failure modes.
    # 3-up row totals 31.5+2+31.5+2+31.5 = 98.5% with zero whitespace
    # (font-independent); experience spans 100% like hero/skills headers.
    v = "?v=2"

    def tile_pic(card_id, alt, width):
        return (f'<picture><source media="(prefers-color-scheme: dark)" srcset="assets/cards/card-{card_id}-dark.svg{v}">'
                f'<source media="(prefers-color-scheme: light)" srcset="assets/cards/card-{card_id}-light.svg{v}">'
                f'<img src="assets/cards/card-{card_id}-dark.svg{v}" width="{width}" alt="{alt}" /></picture>')

    contact_by_id = {item.get("id"): item for item in contact.get("items", [])}

    def contact_cell(c_id, width="32.4%"):
        item = contact_by_id.get(c_id, {})
        url = esc(item.get("url", "#"))
        label = esc(item.get("label", ""))
        target = ' target="_blank"' if not url.startswith("mailto:") else ''
        return f'<a href="{url}"{target}>{tile_pic(c_id, label, width)}</a>'

    lines.append('<!-- GET IN TOUCH -->')
    c_gap = '<img src="assets/cards/spacer.svg" width="1.2%" alt="" />'
    lines.append(f'<p align="center">{contact_cell("contact-email")}{c_gap}{contact_cell("contact-linkedin")}{c_gap}{contact_cell("contact-resume")}</p>\n')
    # (Experience section removed.)
    # (Experience header removed.)

    # Projects
    lines.append('<!-- PROJECTS -->')
    lines.append(f'<p><picture><source media="(prefers-color-scheme: dark)" srcset="assets/cards/card-projects-intro-dark.svg{v}"><source media="(prefers-color-scheme: light)" srcset="assets/cards/card-projects-intro-light.svg{v}"><img src="assets/cards/card-projects-intro-dark.svg{v}" width="100%" alt="Projects" /></picture></p>\n')

    # Pair up project items 2 per row inside one <p> with <br/> for tighter vertical rhythm
    proj_items = projects.get("items", [])
    proj_rows = []
    p_gap = '<img src="assets/cards/spacer.svg" width="1.5%" alt="" />'
    for i in range(0, len(proj_items), 2):
        row = proj_items[i:i+2]
        card1 = row[0]
        c1_id = card1.get("id")
        c1_url = esc(card1.get("url", "#"))
        c1_title = esc(card1.get("title", ""))
        p1 = f'<a href="{c1_url}" target="_blank"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/cards/card-{c1_id}-dark.svg{v}"><source media="(prefers-color-scheme: light)" srcset="assets/cards/card-{c1_id}-light.svg{v}"><img src="assets/cards/card-{c1_id}-dark.svg{v}" width="49%" alt="{c1_title}" /></picture></a>'

        if len(row) > 1:
            card2 = row[1]
            c2_id = card2.get("id")
            c2_url = esc(card2.get("url", "#"))
            c2_title = esc(card2.get("title", ""))
            p2 = f'<a href="{c2_url}" target="_blank"><picture><source media="(prefers-color-scheme: dark)" srcset="assets/cards/card-{c2_id}-dark.svg{v}"><source media="(prefers-color-scheme: light)" srcset="assets/cards/card-{c2_id}-light.svg{v}"><img src="assets/cards/card-{c2_id}-dark.svg{v}" width="49%" alt="{c2_title}" /></picture></a>'
            proj_rows.append(f'{p1}{p_gap}{p2}')
        else:
            proj_rows.append(p1)

    lines.append('<p align="center">' + '<br/>'.join(proj_rows) + '</p>\n')

    skills = config.get("skills", {})
    skills_header = esc(skills.get("header", "Tech Stack"))
    lines.append(f'<!-- {skills_header.upper()} -->')
    lines.append(f'<p><picture><source media="(prefers-color-scheme: dark)" srcset="assets/cards/card-skills-intro-dark.svg{v}"><source media="(prefers-color-scheme: light)" srcset="assets/cards/card-skills-intro-light.svg{v}"><img src="assets/cards/card-skills-intro-dark.svg{v}" width="100%" alt="{skills_header}" /></picture></p>\n')
    lines.append(f'<p><picture><source media="(prefers-color-scheme: dark)" srcset="assets/cards/card-skills-dark.svg{v}"><source media="(prefers-color-scheme: light)" srcset="assets/cards/card-skills-light.svg{v}"><img src="assets/cards/card-skills-dark.svg{v}" width="100%" alt="{skills_header}" /></picture></p>\n')

    readme_content = "\n".join(lines).strip() + "\n"
    with open(README_PATH, "w", encoding="utf-8") as f:
        f.write(readme_content)
    print("README.md updated successfully!")

# ------------------------------------------------------------------------------
# MAIN PIPELINE
# ------------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Generate GitHub Profile README & Vector Cards")
    parser.add_argument("--sync-stats", action="store_true", help="Fetch live stars and forks from GitHub API")
    parser.add_argument("--only-if-increased", action="store_true", help="Only generate cards if star/fork count has increased")
    parser.add_argument("--no-sync", action="store_true", help="Skip fetching live stats and use local profile.yaml only")
    args = parser.parse_args()

    print("Loading profile configuration...")
    config = load_config()

    if not args.no_sync:
        should_proceed, config = sync_stats(config, only_if_increased=args.only_if_increased)
        if not should_proceed:
            print("[INFO] Exiting cleanly without modifying files.")
            return
    else:
        # Offline mode: populate stats from existing SVG cards on disk
        for proj in config.get("projects", {}).get("items", []):
            proj["stars"], proj["forks"] = get_existing_stats(proj.get("id"))

    print("Building vector cards...")
    for theme in ["dark", "light"]:
        # Hero
        build_hero(config.get("hero", {}), theme)
        
        # (Experience rendering removed; data stays in profile.yaml for easy restore.)

        # Contact (3 separate cards with individual links)
        contact_sec = config.get("contact", {})
        for c_item in contact_sec.get("items", []):
            build_contact_card(c_item, theme)
        
        # Projects Section
        proj_sec = config.get("projects", {})
        build_section_header("card-projects-intro", proj_sec.get("header", "Projects"), proj_sec.get("subtitle", ""), theme)
        for proj in proj_sec.get("items", []):
            build_project_card(proj, theme)

        # Skills Section
        skills_sec = config.get("skills", {})
        build_section_header("card-skills-intro", skills_sec.get("header", "Skills"), "", theme)
        build_skills(skills_sec, theme)

    print("Building README.md...")
    build_readme(config)

    print("\nAll cards and documentation generated successfully!")
    print("To add or update cards, just edit 'profile.yaml' and rerun: python3 generate.py")

if __name__ == "__main__":
    main()
