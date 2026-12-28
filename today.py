#!/usr/bin/env python3
"""Generate dark/light Neofetch portrait cards and 52-week contribution heatmaps
for https://github.com/HARDIK-31 using only the Python standard library.

Reads portrait pixels from assets/portrait_grid.json (generated from the user's
real GitHub avatar) and fetches live stats via GitHub GraphQL API when a token
is provided, falling back cleanly to cache/stats.json.
"""
from __future__ import annotations

import datetime
import html
import json
import os
import urllib.request
from collections import defaultdict
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ASSETS_DIR = BASE_DIR / "assets"
CACHE_DIR = BASE_DIR / "cache"
PORTRAIT_PATH = ASSETS_DIR / "portrait_grid.json"
STATS_CACHE_PATH = CACHE_DIR / "stats.json"

USER_NAME = os.environ.get("USER_NAME", "HARDIK-31")
TOKEN = os.environ.get("ACCESS_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
GRAPHQL_URL = "https://api.github.com/graphql"
ACCOUNT_START = datetime.date(2020, 6, 18)

THEMES = {
    "dark": {
        "bg": "#0d1117",
        "header_bg": "#161b22",
        "border": "#30363d",
        "divider": "#21262d",
        "panel_bg": "#05070b",
        "panel_border": "#21262d",
        "text": "#e6edf3",
        "muted": "#8b949e",
        "subtle": "#6e7681",
        "key": "#ffa657",
        "value": "#a5d6ff",
        "accent": "#58a6ff",
        "green": "#3fb950",
        "prompt": "#7ee787",
        "track": "#21262d",
        "heat": {
            "NONE": "#161b22",
            "FIRST_QUARTILE": "#0e4429",
            "SECOND_QUARTILE": "#006d32",
            "THIRD_QUARTILE": "#26a641",
            "FOURTH_QUARTILE": "#39d353",
        },
        "swatches": ["#484f58", "#f85149", "#3fb950", "#d29922", "#58a6ff", "#bc8cff", "#39c5cf", "#e6edf3"],
        "pixel_boost": 1.15,
    },
    "light": {
        "bg": "#ffffff",
        "header_bg": "#f6f8fa",
        "border": "#d0d7de",
        "divider": "#e1e4e8",
        "panel_bg": "#090c12",
        "panel_border": "#d0d7de",
        "text": "#1f2328",
        "muted": "#57606a",
        "subtle": "#6e7781",
        "key": "#953800",
        "value": "#0a3069",
        "accent": "#0969da",
        "green": "#1a7f37",
        "prompt": "#116329",
        "track": "#eaeef2",
        "heat": {
            "NONE": "#ebedf0",
            "FIRST_QUARTILE": "#9be9a8",
            "SECOND_QUARTILE": "#40c463",
            "THIRD_QUARTILE": "#30a14e",
            "FOURTH_QUARTILE": "#216e39",
        },
        "swatches": ["#24292f", "#cf222e", "#1a7f37", "#9a6700", "#0969da", "#8250df", "#1b7c83", "#d0d7de"],
        "pixel_boost": 1.15,
    },
}

GRAPHQL_QUERY = """
query($login: String!) {
  user(login: $login) {
    createdAt
    followers { totalCount }
    following { totalCount }
    publicRepos: repositories(privacy: PUBLIC, ownerAffiliations: [OWNER]) { totalCount }
    ownedRepos: repositories(first: 100, ownerAffiliations: [OWNER]) {
      totalCount
      nodes {
        isPrivate
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges { size node { name color } }
        }
      }
    }
    allRepos: repositories(ownerAffiliations: [OWNER, COLLABORATOR, ORGANIZATION_MEMBER]) { totalCount }
    contributionsCollection {
      totalCommitContributions
      totalPullRequestContributions
      totalIssueContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          firstDay
          contributionDays {
            date
            contributionCount
            contributionLevel
          }
        }
      }
    }
  }
}
"""

FONT_STACK = "ui-monospace, SFMono-Regular, 'SF Mono', Menlo, Consolas, 'Liberation Mono', monospace"


def esc(text: str) -> str:
    return html.escape(str(text), quote=True)


def calculate_uptime(start: datetime.date, today: datetime.date | None = None) -> str:
    today = today or datetime.date.today()
    years = today.year - start.year
    months = today.month - start.month
    days = today.day - start.day
    if days < 0:
        months -= 1
    if months < 0:
        years -= 1
        months += 12
    y_lbl = "yr" if years == 1 else "yrs"
    m_lbl = "mo" if months == 1 else "mos"
    return f"{years} {y_lbl}, {months} {m_lbl} (since Jun 2020)"


def query_graphql(login: str) -> dict:
    payload = json.dumps({"query": GRAPHQL_QUERY, "variables": {"login": login}}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"bearer {TOKEN}",
            "Content-Type": "application/json",
            "User-Agent": "hardik-31-profile-builder",
        },
    )
    with urllib.request.urlopen(req, timeout=25) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    if "errors" in data:
        raise RuntimeError(f"GraphQL errors: {data['errors']}")
    return data["data"]["user"]


def normalize_stats(user: dict) -> dict:
    owned_nodes = user["ownedRepos"]["nodes"]
    repos_owned = user["ownedRepos"]["totalCount"]
    repos_public = user["publicRepos"]["totalCount"]
    repos_private = max(0, repos_owned - repos_public)
    repos_all = max(user["allRepos"]["totalCount"], repos_owned)
    stars = sum(n["stargazerCount"] for n in owned_nodes)

    lang_bytes: dict[str, int] = defaultdict(int)
    lang_colors: dict[str, str] = {}
    for repo in owned_nodes:
        for edge in (repo.get("languages") or {}).get("edges", []):
            name = edge["node"]["name"]
            lang_bytes[name] += edge["size"]
            if edge["node"].get("color"):
                lang_colors[name] = edge["node"]["color"]

    total_bytes = sum(lang_bytes.values()) or 1
    top_langs = [
        {
            "name": name,
            "pct": round(size / total_bytes * 100, 1),
            "color": lang_colors.get(name, "#8b949e"),
        }
        for name, size in sorted(lang_bytes.items(), key=lambda kv: -kv[1])[:5]
    ]

    cal = user["contributionsCollection"]["contributionCalendar"]
    return {
        "updated_at": datetime.date.today().isoformat(),
        "followers": user["followers"]["totalCount"],
        "following": user["following"]["totalCount"],
        "repos_owned": repos_owned,
        "repos_public": repos_public,
        "repos_private": repos_private,
        "repos_all": repos_all,
        "stars": stars,
        "contributions_1y": cal["totalContributions"],
        "top_langs": top_langs,
        "weeks": cal["weeks"],
    }


def load_stats() -> dict:
    if TOKEN:
        try:
            user = query_graphql(USER_NAME)
            stats = normalize_stats(user)
            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            STATS_CACHE_PATH.write_text(json.dumps(stats, indent=2), encoding="utf-8")
            print(
                f"Fetched live stats: {stats['repos_owned']} owned "
                f"({stats['repos_public']} public), {stats['stars']} stars, "
                f"{stats['contributions_1y']:,} contributions (1y)."
            )
            return stats
        except Exception as exc:
            print(f"Live GraphQL fetch failed ({exc}); falling back to cache.")
    if STATS_CACHE_PATH.exists():
        return json.loads(STATS_CACHE_PATH.read_text(encoding="utf-8"))
    raise RuntimeError("No GitHub token and no cache/stats.json available.")


def compute_streaks(weeks: list[dict]) -> tuple[int, int, int, str]:
    days = []
    for week in weeks:
        for d in week.get("contributionDays", []):
            days.append((d["date"], int(d["contributionCount"])))
    days.sort(key=lambda x: x[0])

    longest = 0
    run = 0
    best_count = 0
    best_date = ""
    for dt_str, cnt in days:
        if cnt > best_count:
            best_count = cnt
            best_date = dt_str
        if cnt > 0:
            run += 1
            if run > longest:
                longest = run
        else:
            run = 0

    current = 0
    for idx in range(len(days) - 1, -1, -1):
        _, cnt = days[idx]
        if cnt > 0:
            current += 1
        elif idx == len(days) - 1:
            # Allow today to still have 0 commits without breaking yesterday's streak
            continue
        else:
            break

    if best_date:
        dt = datetime.date.fromisoformat(best_date)
        best_label = dt.strftime("%b %d, %Y")
    else:
        best_label = "—"
    return current, longest, best_count, best_label


def render_portrait_group(portrait: dict, panel_x: int, panel_y: int, panel_w: int, panel_h: int, theme: dict) -> str:
    cols = portrait["cols"]
    rows = portrait["rows"]
    pixels = portrait["pixels"]
    cell = 5.9
    gap = 0.65
    art_w = cols * cell
    art_h = rows * cell
    ox = panel_x + (panel_w - art_w) / 2
    oy = panel_y + (panel_h - art_h) / 2 - 10
    boost = theme["pixel_boost"]
    rects = []
    for y, row in enumerate(pixels):
        for x, (r, g, b) in enumerate(row):
            # Preserve clean black void around Hardik's avatar silhouette
            if r < 6 and g < 6 and b < 6:
                continue
            sr = min(255, int(r * boost))
            sg = min(255, int(g * boost))
            sb = min(255, int(b * boost + (4 if b > r else 0)))
            px = ox + x * cell
            py = oy + y * cell
            rects.append(
                f'<rect x="{px:.1f}" y="{py:.1f}" width="{cell - gap:.2f}" '
                f'height="{cell - gap:.2f}" rx="1.15" fill="#{sr:02x}{sg:02x}{sb:02x}"/>'
            )
    caption_y = panel_y + panel_h - 14
    caption_x = panel_x + panel_w / 2
    return (
        f'<rect x="{panel_x}" y="{panel_y}" width="{panel_w}" height="{panel_h}" rx="10" '
        f'fill="{theme["panel_bg"]}" stroke="{theme["panel_border"]}" stroke-width="1"/>'
        + "".join(rects)
        + f'<text x="{caption_x:.1f}" y="{caption_y}" text-anchor="middle" '
        f'font-size="10.5" fill="#6e7681" font-family="{FONT_STACK}">@{esc(USER_NAME)} · github avatar</text>'
    )


def render_profile_svg(stats: dict, portrait: dict, mode: str) -> str:
    t = THEMES[mode]
    W, H = 960, 468
    uptime = calculate_uptime(ACCOUNT_START)

    panel_x, panel_y, panel_w, panel_h = 24, 58, 356, 386
    rx = 408  # Right panel left edge
    rw = W - rx - 28  # 524px usable width
    kx = rx
    cx = rx + 118
    vx = rx + 134

    info_rows = [
        ("Role", "Full-Stack Engineer & Architect"),
        ("Uptime", uptime),
        ("Location", "Ahmedabad, Gujarat, India"),
        ("Languages", "TypeScript · JavaScript · Python · SQL"),
        ("Backend", "NestJS · Node.js · Prisma · Redis"),
        ("Frontend", "Next.js · React · Redux · Tailwind CSS"),
        ("Focus", "Multi-Tenant SaaS · MCP · Turborepo"),
    ]
    stat_rows = [
        ("Repositories", f"{stats['repos_owned']} owned ({stats['repos_public']} public · {stats['repos_private']} private)"),
        ("Contributions", f"{stats['contributions_1y']:,} (last 12 months)"),
        ("Community", f"{stats['stars']} stars · {stats['followers']} followers · {stats['following']} following"),
        ("Accessible", f"{stats['repos_all']} total repositories"),
    ]

    bar_y = 390
    parts = [
        f'<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        f'<defs>',
        f'  <clipPath id="cardClip"><rect width="{W}" height="{H}" rx="14"/></clipPath>',
        f'  <clipPath id="langBarClip"><rect x="{rx}" y="{bar_y}" width="{rw}" height="10" rx="5"/></clipPath>',
        f'</defs>',
        f'<g clip-path="url(#cardClip)">',
        f'  <rect width="{W}" height="{H}" fill="{t["bg"]}"/>',
        f'  <rect width="{W}" height="38" fill="{t["header_bg"]}"/>',
        f'  <line x1="0" y1="38" x2="{W}" y2="38" stroke="{t["border"]}" stroke-width="1"/>',
        f'  <circle cx="22" cy="19" r="5.5" fill="#ff5f56"/>',
        f'  <circle cx="40" cy="19" r="5.5" fill="#ffbd2e"/>',
        f'  <circle cx="58" cy="19" r="5.5" fill="#27c93f"/>',
        f'  <text x="{W/2:.0f}" y="23" text-anchor="middle" font-family="{FONT_STACK}" font-size="12" fill="{t["muted"]}">hardik@arenarack — fastfetch</text>',
        render_portrait_group(portrait, panel_x, panel_y, panel_w, panel_h, t),
        f'  <g font-family="{FONT_STACK}">',
        f'    <text x="{rx}" y="76" font-size="16" font-weight="700" fill="{t["prompt"]}">hardik<tspan fill="{t["muted"]}">@</tspan><tspan fill="{t["accent"]}">github</tspan></text>',
        f'    <text x="{rx + rw}" y="76" text-anchor="end" font-size="11.5" fill="{t["subtle"]}">updated {esc(stats["updated_at"])}</text>',
        f'    <line x1="{rx}" y1="86" x2="{rx + rw}" y2="86" stroke="{t["divider"]}" stroke-width="1.2"/>',
    ]

    y = 109
    for label, val in info_rows:
        parts.append(f'    <text x="{kx}" y="{y}" font-size="12.5" font-weight="600" fill="{t["key"]}">{esc(label)}</text>')
        parts.append(f'    <text x="{cx}" y="{y}" font-size="12.5" fill="{t["subtle"]}">:</text>')
        parts.append(f'    <text x="{vx}" y="{y}" font-size="12.5" fill="{t["text"]}">{esc(val)}</text>')
        y += 22

    # Telemetry section divider
    y += 4
    parts.append(f'    <text x="{rx}" y="{y}" font-size="12" font-weight="700" fill="{t["accent"]}">GitHub Telemetry</text>')
    parts.append(f'    <line x1="{rx + 128}" y1="{y - 4}" x2="{rx + rw}" y2="{y - 4}" stroke="{t["divider"]}" stroke-width="1.2"/>')
    y += 22

    for label, val in stat_rows:
        val_color = t["green"] if label == "Contributions" else t["value"]
        parts.append(f'    <text x="{kx}" y="{y}" font-size="12.5" font-weight="600" fill="{t["key"]}">{esc(label)}</text>')
        parts.append(f'    <text x="{cx}" y="{y}" font-size="12.5" fill="{t["subtle"]}">:</text>')
        parts.append(f'    <text x="{vx}" y="{y}" font-size="12.5" font-weight="500" fill="{val_color}">{esc(val)}</text>')
        y += 21

    # Top Languages stacked bar (real byte percentages from GraphQL)
    langs = stats.get("top_langs", [])
    parts.append(f'    <text x="{rx}" y="{bar_y - 10}" font-size="11.5" font-weight="600" fill="{t["muted"]}">Top Languages (by code bytes across owned repos)</text>')
    parts.append(f'    <rect x="{rx}" y="{bar_y}" width="{rw}" height="10" rx="5" fill="{t["track"]}"/>')
    parts.append(f'    <g clip-path="url(#langBarClip)">')
    bx = float(rx)
    total_pct = sum(l["pct"] for l in langs) or 1.0
    for i, lang in enumerate(langs):
        seg_w = (lang["pct"] / total_pct) * rw
        if i == len(langs) - 1:
            seg_w = (rx + rw) - bx
        parts.append(f'      <rect x="{bx:.2f}" y="{bar_y}" width="{max(0, seg_w):.2f}" height="10" fill="{esc(lang["color"])}"/>')
        bx += seg_w
    parts.append(f'    </g>')

    # Legend items cleanly spaced
    lx = rx
    for lang in langs[:4]:
        parts.append(f'    <circle cx="{lx + 4}" cy="{bar_y + 22}" r="4" fill="{esc(lang["color"])}"/>')
        lbl = f'{lang["name"]} {lang["pct"]:.1f}%'
        parts.append(f'    <text x="{lx + 13}" y="{bar_y + 26}" font-size="11" fill="{t["muted"]}">{esc(lbl)}</text>')
        lx += max(96, int(len(lbl) * 6.9) + 26)

    # Classic neofetch 8-color swatch bar
    sw_x = rx
    for c in t["swatches"]:
        parts.append(f'    <rect x="{sw_x}" y="{bar_y + 42}" width="26" height="10" rx="2.5" fill="{c}"/>')
        sw_x += 30
    parts.append(f'    <text x="{rx + rw}" y="{bar_y + 51}" text-anchor="end" font-size="10.5" fill="{t["subtle"]}">github.com/{esc(USER_NAME)}</text>')

    parts.append(f'  </g>')
    parts.append(f'</g>')
    parts.append(f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="14" fill="none" stroke="{t["border"]}" stroke-width="1"/>')
    parts.append(f'</svg>')
    return "\n".join(parts)


def render_activity_svg(stats: dict, mode: str) -> str:
    t = THEMES[mode]
    weeks = stats.get("weeks", [])
    current_streak, longest_streak, best_count, best_label = compute_streaks(weeks)

    W, H = 960, 224
    cell = 13.0
    gap = 3.4
    step = cell + gap  # 16.4
    grid_w = len(weeks) * step - gap
    gx0 = (W - grid_w) / 2
    gy0 = 72.0

    parts = [
        f'<?xml version="1.0" encoding="UTF-8"?>',
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}">',
        f'<defs><clipPath id="actClip"><rect width="{W}" height="{H}" rx="14"/></clipPath></defs>',
        f'<g clip-path="url(#actClip)">',
        f'  <rect width="{W}" height="{H}" fill="{t["bg"]}"/>',
        f'  <rect width="{W}" height="38" fill="{t["header_bg"]}"/>',
        f'  <line x1="0" y1="38" x2="{W}" y2="38" stroke="{t["border"]}" stroke-width="1"/>',
        f'  <text x="24" y="24" font-family="{FONT_STACK}" font-size="12.5" font-weight="700" fill="{t["text"]}">Contribution Activity · Last 12 Months</text>',
        f'  <text x="{W - 24}" y="24" text-anchor="end" font-family="{FONT_STACK}" font-size="12" font-weight="600" fill="{t["green"]}">{stats["contributions_1y"]:,} contributions</text>',
        f'  <g font-family="{FONT_STACK}">',
    ]

    # Month labels aligned above first week entering each month
    last_month = None
    last_label_x = -999.0
    for wi, week in enumerate(weeks):
        first_day = week.get("firstDay", "")
        if not first_day:
            continue
        dt = datetime.date.fromisoformat(first_day)
        m_key = (dt.year, dt.month)
        wx = gx0 + wi * step
        if m_key != last_month and wx - last_label_x >= 38:
            parts.append(f'    <text x="{wx:.1f}" y="62" font-size="10.5" fill="{t["muted"]}">{dt.strftime("%b")}</text>')
            last_label_x = wx
            last_month = m_key

    # Heatmap cells
    for wi, week in enumerate(weeks):
        wx = gx0 + wi * step
        for day in week.get("contributionDays", []):
            dt = datetime.date.fromisoformat(day["date"])
            # Sunday = 0 .. Saturday = 6 (GitHub convention)
            row_idx = (dt.weekday() + 1) % 7
            wy = gy0 + row_idx * step
            lvl = day.get("contributionLevel", "NONE")
            fill = t["heat"].get(lvl, t["heat"]["NONE"])
            cnt = day.get("contributionCount", 0)
            parts.append(
                f'    <rect x="{wx:.1f}" y="{wy:.1f}" width="{cell:.1f}" height="{cell:.1f}" rx="2.6" fill="{fill}">'
                f'<title>{cnt} contribution{"s" if cnt != 1 else ""} on {day["date"]}</title></rect>'
            )

    # Bottom summary metrics
    by = 204
    parts.append(
        f'    <text x="{gx0:.1f}" y="{by}" font-size="11.5" fill="{t["muted"]}">'
        f'Current streak: <tspan font-weight="700" fill="{t["text"]}">{current_streak}d</tspan>'
        f'   ·   Longest streak: <tspan font-weight="700" fill="{t["text"]}">{longest_streak}d</tspan>'
        f'   ·   Best day: <tspan font-weight="700" fill="{t["green"]}">{best_count} ({esc(best_label)})</tspan>'
        f'</text>'
    )

    # Less -> More legend
    leg_levels = ["NONE", "FIRST_QUARTILE", "SECOND_QUARTILE", "THIRD_QUARTILE", "FOURTH_QUARTILE"]
    lx = gx0 + grid_w - (len(leg_levels) * 14 + 34)
    parts.append(f'    <text x="{lx - 6:.1f}" y="{by}" text-anchor="end" font-size="10.5" fill="{t["muted"]}">Less</text>')
    for lvl in leg_levels:
        parts.append(f'    <rect x="{lx:.1f}" y="{by - 10}" width="11" height="11" rx="2" fill="{t["heat"][lvl]}"/>')
        lx += 14
    parts.append(f'    <text x="{lx + 2:.1f}" y="{by}" font-size="10.5" fill="{t["muted"]}">More</text>')

    parts.append(f'  </g>')
    parts.append(f'</g>')
    parts.append(f'<rect x="0.5" y="0.5" width="{W - 1}" height="{H - 1}" rx="14" fill="none" stroke="{t["border"]}" stroke-width="1"/>')
    parts.append(f'</svg>')
    return "\n".join(parts)


def main() -> None:
    stats = load_stats()
    portrait = json.loads(PORTRAIT_PATH.read_text(encoding="utf-8"))

    for mode, fname in [("dark", "dark_mode.svg"), ("light", "light_mode.svg")]:
        svg = render_profile_svg(stats, portrait, mode)
        (BASE_DIR / fname).write_text(svg, encoding="utf-8")
        print(f"Wrote {fname} ({len(svg):,} bytes)")

    for mode, fname in [("dark", "activity_dark.svg"), ("light", "activity_light.svg")]:
        svg = render_activity_svg(stats, mode)
        (BASE_DIR / fname).write_text(svg, encoding="utf-8")
        print(f"Wrote {fname} ({len(svg):,} bytes)")


if __name__ == "__main__":
    main()
