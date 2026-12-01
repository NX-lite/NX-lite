#!/usr/bin/env python3
"""Generate tokyonight-themed GitHub stats, top languages, and activity SVGs."""

from __future__ import annotations

import datetime
import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from xml.sax.saxutils import escape

USERNAME = os.environ.get("GITHUB_USERNAME", "NX-lite")
REPO_ROOT = Path(__file__).resolve().parent.parent
ASSETS_DIR = REPO_ROOT / "assets"

GRAPHQL_URL = "https://api.github.com/graphql"

# Tokyonight palette
BG = "#1a1b27"
BORDER = "#292e42"
TITLE_COLOR = "#70a5fd"
ICON_COLOR = "#38bdae"
TEXT_COLOR = "#a9b1d6"
MUTED_COLOR = "#565f89"
ACCENT_PURPLE = "#bf91f3"
GRID_COLOR = "#292e42"

QUERY = """
query($login: String!, $cursor: String) {
  user(login: $login) {
    name
    login
    contributionsCollection {
      totalCommitContributions
      restrictedContributionsCount
      contributionCalendar {
        totalContributions
        weeks {
          contributionDays {
            date
            contributionCount
          }
        }
      }
    }
    pullRequests(first: 1) {
      totalCount
    }
    issues(first: 1) {
      totalCount
    }
    repositoriesContributedTo(
      first: 1
      contributionTypes: [COMMIT, ISSUE, PULL_REQUEST, REPOSITORY]
    ) {
      totalCount
    }
    repositories(
      first: 100
      after: $cursor
      ownerAffiliations: OWNER
      isFork: false
    ) {
      pageInfo {
        hasNextPage
        endCursor
      }
      nodes {
        name
        stargazerCount
        languages(first: 10, orderBy: {field: SIZE, direction: DESC}) {
          edges {
            size
            node {
              name
              color
            }
          }
        }
      }
    }
  }
}
"""


def get_token() -> str:
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        return token
    try:
        out = subprocess.check_output(["gh", "auth", "token"], text=True).strip()
        if out:
            return out
    except (subprocess.SubprocessError, FileNotFoundError):
        pass
    raise RuntimeError("GITHUB_TOKEN is not set and `gh auth token` failed.")


def graphql_request(token: str, variables: dict) -> dict:
    payload = json.dumps({"query": QUERY, "variables": variables}).encode("utf-8")
    req = urllib.request.Request(
        GRAPHQL_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "User-Agent": "nx-lite-stats-generator",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"GitHub GraphQL HTTP {exc.code}: {body}") from exc

    if "errors" in data:
        raise RuntimeError(f"GitHub GraphQL errors: {data['errors']}")
    return data["data"]["user"]


def fetch_user_data(token: str, login: str) -> dict:
    cursor = None
    user_data = None
    all_repos = []

    while True:
        user = graphql_request(token, {"login": login, "cursor": cursor})
        if user_data is None:
            user_data = user
        repos = user["repositories"]
        all_repos.extend(repos["nodes"])
        if repos["pageInfo"]["hasNextPage"]:
            cursor = repos["pageInfo"]["endCursor"]
        else:
            break

    user_data["repositories"]["nodes"] = all_repos
    return user_data


def format_number(n: int) -> str:
    if n >= 1000:
        return f"{n / 1000:.1f}k" if n < 10000 else f"{n // 1000}k"
    return str(n)


def render_stats_svg(user: dict) -> str:
    repos = user["repositories"]["nodes"]
    total_stars = sum(r.get("stargazerCount", 0) for r in repos)
    contrib = user["contributionsCollection"]
    total_commits = contrib.get("totalCommitContributions", 0) + contrib.get(
        "restrictedContributionsCount", 0
    )
    total_prs = user["pullRequests"]["totalCount"]
    total_issues = user["issues"]["totalCount"]
    contributed_to = user["repositoriesContributedTo"]["totalCount"]

    # Simple 16x16 SVG icon paths (viewBox 0 0 16 16)
    rows = [
        (
            "Total Stars Earned:",
            format_number(total_stars),
            "M8 .25a.75.75 0 0 1 .673.418l1.882 3.815 4.21.612a.75.75 0 0 1 .416 1.279l-3.046 2.97.719 4.192a.751.751 0 0 1-1.088.791L8 12.347l-3.766 1.98a.75.75 0 0 1-1.088-.79l.72-4.194L.818 6.374a.75.75 0 0 1 .416-1.28l4.21-.611L7.327.668A.75.75 0 0 1 8 .25Z",
        ),
        (
            "Total Commits (1Y):",
            format_number(total_commits),
            "M11.93 8.5a4.002 4.002 0 0 1-7.86 0H.75a.75.75 0 0 1 0-1.5h3.32a4.002 4.002 0 0 1 7.86 0h3.32a.75.75 0 0 1 0 1.5Zm-1.43-.75a2.5 2.5 0 1 0-5 0 2.5 2.5 0 0 0 5 0Z",
        ),
        (
            "Total PRs:",
            format_number(total_prs),
            "M1.5 3.25a2.25 2.25 0 1 1 3 2.122v5.256a2.251 2.251 0 1 1-1.5 0V5.372A2.25 2.25 0 0 1 1.5 3.25Zm5.677-.177L9.573.677A.25.25 0 0 1 10 .854V2.5h1A2.5 2.5 0 0 1 13.5 5v5.628a2.251 2.251 0 1 1-1.5 0V5a1 1 0 0 0-1-1h-1v1.646a.25.25 0 0 1-.427.177L7.177 3.427a.25.25 0 0 1 0-.354Z",
        ),
        (
            "Total Issues:",
            format_number(total_issues),
            "M8 9.5a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3ZM8 0a8 8 0 1 1 0 16A8 8 0 0 1 8 0ZM1.5 8a6.5 6.5 0 1 0 13 0 6.5 6.5 0 0 0-13 0Z",
        ),
        (
            "Contributed to:",
            format_number(contributed_to),
            "M2 2.5A2.5 2.5 0 0 1 4.5 0h8.75a.75.75 0 0 1 .75.75v12.5a.75.75 0 0 1-.75.75h-2.5a.75.75 0 0 1 0-1.5h1.75v-2h-8a1 1 0 0 0-.714 1.7.75.75 0 1 1-1.072 1.05A2.495 2.495 0 0 1 2 11.5Zm10.5-1h-8a1 1 0 0 0-1 1v6.708A2.486 2.486 0 0 1 4.5 9h8Z",
        ),
    ]

    width, height = 450, 195
    title = escape(f"{user['login']}'s GitHub Stats")

    # Ring / grade indicator on the right
    ring_cx, ring_cy, ring_r = 375, 108, 40
    circumference = 2 * 3.14159265 * ring_r
    # Visual score based on activity (capped cleanly)
    score = min(100, max(25, 35 + total_commits // 15 + total_stars * 2 + total_prs * 3))
    dash_offset = circumference * (1 - score / 100.0)
    grade = "A+" if score >= 85 else "A" if score >= 70 else "B+" if score >= 50 else "B"

    row_svg = []
    for idx, (label, val, icon_path) in enumerate(rows):
        y = 62 + idx * 25
        row_svg.append(
            f'''  <g transform="translate(25, {y})">
    <svg x="0" y="-12" width="16" height="16" viewBox="0 0 16 16" fill="{ICON_COLOR}">
      <path d="{icon_path}"/>
    </svg>
    <text x="25" y="0" class="stat-label">{escape(label)}</text>
    <text x="215" y="0" class="stat-value" text-anchor="end">{escape(val)}</text>
  </g>'''
        )

    return f'''<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{title}">
  <style>
    .header {{ font: 600 18px 'Segoe UI', Ubuntu, Sans-Serif; fill: {TITLE_COLOR}; }}
    .stat-label {{ font: 600 14px 'Segoe UI', Ubuntu, Sans-Serif; fill: {TEXT_COLOR}; }}
    .stat-value {{ font: 700 14px 'Segoe UI', Ubuntu, Sans-Serif; fill: {TEXT_COLOR}; }}
    .grade-text {{ font: 800 24px 'Segoe UI', Ubuntu, Sans-Serif; fill: {TITLE_COLOR}; }}
    .ring-bg {{ stroke: {BORDER}; stroke-width: 6; fill: none; }}
    .ring-fg {{ stroke: {TITLE_COLOR}; stroke-width: 6; stroke-linecap: round; fill: none; transform: rotate(-90deg); transform-origin: {ring_cx}px {ring_cy}px; }}
  </style>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="6" fill="{BG}" stroke="{BORDER}"/>
  <text x="25" y="34" class="header">{title}</text>
{chr(10).join(row_svg)}
  <circle cx="{ring_cx}" cy="{ring_cy}" r="{ring_r}" class="ring-bg"/>
  <circle cx="{ring_cx}" cy="{ring_cy}" r="{ring_r}" class="ring-fg" stroke-dasharray="{circumference:.2f}" stroke-dashoffset="{dash_offset:.2f}"/>
  <text x="{ring_cx}" y="{ring_cy + 8}" text-anchor="middle" class="grade-text">{grade}</text>
</svg>
'''


def render_top_langs_svg(user: dict) -> str:
    lang_sizes: dict[str, int] = {}
    lang_colors: dict[str, str] = {}

    for repo in user["repositories"]["nodes"]:
        for edge in repo.get("languages", {}).get("edges", []):
            name = edge["node"]["name"]
            size = edge["size"]
            color = edge["node"].get("color") or TITLE_COLOR
            lang_sizes[name] = lang_sizes.get(name, 0) + size
            lang_colors.setdefault(name, color)

    total_bytes = sum(lang_sizes.values())
    sorted_langs = sorted(lang_sizes.items(), key=lambda x: x[1], reverse=True)

    # Keep top 6 languages for clean 2-column compact layout
    top_langs = sorted_langs[:6]
    top_total = sum(sz for _, sz in top_langs) or 1

    width, height = 350, 195
    bar_x, bar_y, bar_w, bar_h = 25, 52, 300, 10

    bar_segments = []
    cur_x = float(bar_x)
    for idx, (name, sz) in enumerate(top_langs):
        seg_w = (sz / top_total) * bar_w
        if idx == len(top_langs) - 1:
            seg_w = (bar_x + bar_w) - cur_x
        color = lang_colors.get(name, TITLE_COLOR)
        bar_segments.append(
            f'    <rect x="{cur_x:.2f}" y="{bar_y}" width="{max(seg_w, 1.0):.2f}" height="{bar_h}" fill="{color}"/>'
        )
        cur_x += seg_w

    legend_items = []
    for idx, (name, sz) in enumerate(top_langs):
        col = idx % 2
        row = idx // 2
        lx = 25 + col * 155
        ly = 88 + row * 32
        pct = (sz / (total_bytes or 1)) * 100
        color = lang_colors.get(name, TITLE_COLOR)
        display_name = name if len(name) <= 13 else name[:12] + "…"
        legend_items.append(
            f'''  <g transform="translate({lx}, {ly})">
    <circle cx="5" cy="-4" r="5" fill="{color}"/>
    <text x="16" y="0" class="lang-name">{escape(display_name)} <tspan class="lang-pct">{pct:.1f}%</tspan></text>
  </g>'''
        )

    if not top_langs:
        legend_items.append(
            f'  <text x="25" y="95" class="lang-name">No language data available</text>'
        )

    return f'''<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Most Used Languages">
  <style>
    .header {{ font: 600 18px 'Segoe UI', Ubuntu, Sans-Serif; fill: {TITLE_COLOR}; }}
    .lang-name {{ font: 500 13px 'Segoe UI', Ubuntu, Sans-Serif; fill: {TEXT_COLOR}; }}
    .lang-pct {{ font: 400 12px 'Segoe UI', Ubuntu, Sans-Serif; fill: {MUTED_COLOR}; }}
  </style>
  <defs>
    <clipPath id="bar-clip">
      <rect x="{bar_x}" y="{bar_y}" width="{bar_w}" height="{bar_h}" rx="5"/>
    </clipPath>
  </defs>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="6" fill="{BG}" stroke="{BORDER}"/>
  <text x="25" y="34" class="header">Most Used Languages</text>
  <g clip-path="url(#bar-clip)">
{chr(10).join(bar_segments)}
  </g>
{chr(10).join(legend_items)}
</svg>
'''


def catmull_rom_spline(points: list[tuple[float, float]], tension: float = 0.25) -> str:
    """Build a smooth SVG cubic bezier path through all points, clamped to baseline."""
    if not points:
        return ""
    if len(points) == 1:
        return f"M {points[0][0]:.2f} {points[0][1]:.2f}"

    d = [f"M {points[0][0]:.2f} {points[0][1]:.2f}"]
    n = len(points)
    max_y = max(y for _, y in points)
    min_y = min(y for _, y in points)

    for i in range(n - 1):
        p0 = points[i - 1] if i > 0 else points[i]
        p1 = points[i]
        p2 = points[i + 1]
        p3 = points[i + 2] if i + 2 < n else points[i + 1]

        cp1x = p1[0] + (p2[0] - p0[0]) * tension
        cp1y = p1[1] + (p2[1] - p0[1]) * tension
        cp2x = p2[0] - (p3[0] - p1[0]) * tension
        cp2y = p2[1] - (p3[1] - p1[1]) * tension

        # Prevent spline overshoot below the zero baseline or above chart top
        cp1y = max(min_y - 4, min(max_y, cp1y))
        cp2y = max(min_y - 4, min(max_y, cp2y))

        d.append(
            f"C {cp1x:.2f} {cp1y:.2f}, {cp2x:.2f} {cp2y:.2f}, {p2[0]:.2f} {p2[1]:.2f}"
        )
    return " ".join(d)


def render_activity_graph_svg(user: dict) -> str:
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    all_days = [day for w in weeks for day in w["contributionDays"]]
    days = all_days[-30:] if len(all_days) >= 30 else all_days

    width, height = 860, 290
    pad_left, pad_right = 56, 30
    pad_top, pad_bottom = 62, 48
    plot_w = width - pad_left - pad_right
    plot_h = height - pad_top - pad_bottom

    counts = [d["contributionCount"] for d in days]
    max_count = max(counts) if counts else 0
    # Round y_max up to a clean multiple of 4
    y_max = max(4, ((max_count + 3) // 4) * 4)

    n = len(days)
    points: list[tuple[float, float]] = []
    for i, day in enumerate(days):
        x = pad_left + (i / max(1, n - 1)) * plot_w
        y = pad_top + plot_h - (day["contributionCount"] / y_max) * plot_h
        points.append((x, y))

    line_path = catmull_rom_spline(points)
    base_y = pad_top + plot_h
    area_path = (
        f"{line_path} L {points[-1][0]:.2f} {base_y:.2f} L {points[0][0]:.2f} {base_y:.2f} Z"
        if points
        else ""
    )

    # Horizontal grid lines & Y-axis labels (5 ticks: 0..y_max)
    grid_svg = []
    for step in range(5):
        val = int(round((y_max / 4) * step))
        gy = pad_top + plot_h - (step / 4) * plot_h
        grid_svg.append(
            f'  <line x1="{pad_left}" y1="{gy:.1f}" x2="{width - pad_right}" y2="{gy:.1f}" stroke="{GRID_COLOR}" stroke-width="1" stroke-dasharray="3 3"/>'
        )
        grid_svg.append(
            f'  <text x="{pad_left - 10}" y="{gy + 4:.1f}" text-anchor="end" class="axis-label">{val}</text>'
        )

    # X-axis date labels (6 evenly spaced ticks)
    x_labels = []
    if n > 0:
        tick_indices = sorted({0, n // 5, (2 * n) // 5, (3 * n) // 5, (4 * n) // 5, n - 1})
        for idx in tick_indices:
            dt = datetime.date.fromisoformat(days[idx]["date"])
            label = dt.strftime("%b %d")
            lx = points[idx][0]
            x_labels.append(
                f'  <text x="{lx:.1f}" y="{base_y + 22}" text-anchor="middle" class="axis-label">{label}</text>'
            )

    # Dots on data points
    dots_svg = []
    for i, (px, py) in enumerate(points):
        cnt = counts[i]
        r = "3.5" if cnt > 0 else "2"
        fill = ACCENT_PURPLE if cnt > 0 else MUTED_COLOR
        dots_svg.append(
            f'  <circle cx="{px:.2f}" cy="{py:.2f}" r="{r}" fill="{fill}" stroke="{BG}" stroke-width="1.2"/>'
        )

    total_30d = sum(counts)
    title = escape(f"{user['login']}'s Contribution Graph (Last 30 Days)")
    subtitle = escape(f"{total_30d} contributions")

    return f'''<svg width="{width}" height="{height}" viewBox="0 0 {width} {height}" fill="none" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="{title}">
  <style>
    .header {{ font: 600 17px 'Segoe UI', Ubuntu, Sans-Serif; fill: {TITLE_COLOR}; }}
    .subtitle {{ font: 500 13px 'Segoe UI', Ubuntu, Sans-Serif; fill: {ICON_COLOR}; }}
    .axis-label {{ font: 400 11px 'Segoe UI', Ubuntu, Sans-Serif; fill: {MUTED_COLOR}; }}
  </style>
  <defs>
    <linearGradient id="line-grad" x1="0%" y1="0%" x2="100%" y2="0%">
      <stop offset="0%" stop-color="{TITLE_COLOR}"/>
      <stop offset="100%" stop-color="{ACCENT_PURPLE}"/>
    </linearGradient>
    <linearGradient id="area-grad" x1="0%" y1="0%" x2="0%" y2="100%">
      <stop offset="0%" stop-color="{TITLE_COLOR}" stop-opacity="0.35"/>
      <stop offset="100%" stop-color="{BG}" stop-opacity="0.0"/>
    </linearGradient>
  </defs>
  <rect x="0.5" y="0.5" width="{width - 1}" height="{height - 1}" rx="6" fill="{BG}" stroke="{BORDER}"/>
  <text x="25" y="34" class="header">{title}</text>
  <text x="{width - 25}" y="34" text-anchor="end" class="subtitle">{subtitle}</text>
{chr(10).join(grid_svg)}
{chr(10).join(x_labels)}
  <path d="{area_path}" fill="url(#area-grad)"/>
  <path d="{line_path}" stroke="url(#line-grad)" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round" fill="none"/>
{chr(10).join(dots_svg)}
</svg>
'''


def main() -> None:
    token = get_token()
    user = fetch_user_data(token, USERNAME)

    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    (ASSETS_DIR / "stats.svg").write_text(render_stats_svg(user), encoding="utf-8")
    (ASSETS_DIR / "top-langs.svg").write_text(render_top_langs_svg(user), encoding="utf-8")
    (ASSETS_DIR / "activity-graph.svg").write_text(
        render_activity_graph_svg(user), encoding="utf-8"
    )
    print(f"Generated SVGs in {ASSETS_DIR}")


if __name__ == "__main__":
    main()
