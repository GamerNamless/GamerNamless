#!/usr/bin/env python3
"""Generate dynamic SVG profile cards and update README.md from GitHub API."""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT_DIR = Path(__file__).resolve().parent.parent
ASSETS_DIR = ROOT_DIR / "assets"
README_PATH = ROOT_DIR / "README.md"

USERNAME = os.environ.get("GITHUB_ACTOR") or "GamerNamless"
MSK_TZ = timezone(timedelta(hours=3))

REPO_DISPLAY_DESC = {
    "TrayMinimizer": "Кнопка «Свернуть в трей» в заголовке любых окон Windows 10/11",
    "ansi-studio": "Кроссплатформенный HiDPI-редактор 24-bit TrueColor графики для консоли",
    "TTL-custom": "Утилита для мгновенной смены TTL в Windows без перезагрузки системы",
    "Minecraft-Picture-Generator": "Нарезка картинок на 8×8 фрагменты скинов Minecraft для больших картин",
    "StreamHub": "Автономная панель донатов и OBS-оверлей на Electron в реальном времени",
}

DARK_LANG_OVERRIDES = {
    "PowerShell": "#5391FE",
}

LANG_COLORS_FALLBACK = {
    "Python": "#3572A5",
    "JavaScript": "#f1e05a",
    "TypeScript": "#3178c6",
    "HTML": "#e34c26",
    "CSS": "#563d7c",
    "Shell": "#89e051",
    "PowerShell": "#5391FE",
    "Batchfile": "#C1F12E",
}

TECH_BADGE_MAP: dict[str, tuple[str, str, str, str]] = {
    "Python": ("Python", "3776AB", "python", "white"),
    "JavaScript": ("JavaScript", "F7DF1E", "javascript", "111111"),
    "TypeScript": ("TypeScript", "3178C6", "typescript", "white"),
    "HTML": ("HTML5", "E34F26", "html5", "white"),
    "CSS": ("CSS3", "1572B6", "css3", "white"),
    "Shell": ("Bash", "4EAA25", "gnubash", "white"),
    "PowerShell": ("PowerShell", "5391FE", "powershell", "white"),
    "Batchfile": ("Windows%20CMD", "4D4D4D", "windows-terminal", "white"),
    "C++": ("C%2B%2B", "00599C", "cplusplus", "white"),
    "C#": ("C%23", "239120", "csharp", "white"),
    "Go": ("Go", "00ADD8", "go", "white"),
    "Rust": ("Rust", "000000", "rust", "white"),
    "PySide6": ("PySide6%20Qt6", "41CD52", "qt", "white"),
    "Electron": ("Electron", "47848F", "electron", "white"),
    "Node.js": ("Node.js", "339933", "nodedotjs", "white"),
    "Docker": ("Docker", "2496ED", "docker", "white"),
    "Linux": ("Linux", "FCC624", "linux", "111111"),
    "Git": ("Git", "F05032", "git", "white"),
}

MONTH_NAMES_RU = [
    "", "Янв", "Фев", "Мар", "Апр", "Май", "Июн",
    "Июл", "Авг", "Сен", "Окт", "Ноя", "Дек",
]

THEME_CSS = """
    :root {
      --card-bg: #0d1117;
      --tile-bg: #111927;
      --pill-bg: #131c2e;
      --track-bg: #131c2e;
      --border: #243045;
      --border-soft: #26354d;
      --divider: #1e293b;
      --grid-line: #1e293b;
      --text-hi: #f8fafc;
      --text-mid: #cbd5e1;
      --text-muted: #94a3b8;
      --text-dim: #64748b;
      --hm-empty: #161b22;
      --hm-empty-stroke: #21262d;
      --accent-blue: #38bdf8;
    }
    @media (prefers-color-scheme: light) {
      :root {
        --card-bg: #ffffff;
        --tile-bg: #f6f8fa;
        --pill-bg: #f1f5f9;
        --track-bg: #e2e8f0;
        --border: #d0d7de;
        --border-soft: #d8dee4;
        --divider: #e2e8f0;
        --grid-line: #e2e8f0;
        --text-hi: #0f172a;
        --text-mid: #334155;
        --text-muted: #475569;
        --text-dim: #64748b;
        --hm-empty: #ebedf0;
        --hm-empty-stroke: #d0d7de;
        --accent-blue: #0284c7;
      }
    }
"""


def get_token() -> str | None:
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        return tok.strip()
    gh_bin = shutil.which("gh") or (
        r"C:\Program Files\GitHub CLI\gh.exe"
        if Path(r"C:\Program Files\GitHub CLI\gh.exe").exists()
        else None
    )
    if gh_bin:
        try:
            res = subprocess.run(
                [gh_bin, "auth", "token"],
                capture_output=True,
                text=True,
                timeout=8,
            )
            if res.returncode == 0 and res.stdout.strip():
                return res.stdout.strip()
        except Exception:
            pass
    return None


def http_json(url: str, *, token: str | None = None, payload: dict[str, Any] | None = None) -> Any:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": f"{USERNAME}-profile-updater",
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_profile_data(login: str, token: str | None) -> dict[str, Any]:
    if token:
        query = """
        query($login: String!) {
          user(login: $login) {
            login
            name
            bio
            createdAt
            followers { totalCount }
            following { totalCount }
            repositories(
              first: 50,
              ownerAffiliations: OWNER,
              isFork: false,
              privacy: PUBLIC,
              orderBy: {field: PUSHED_AT, direction: DESC}
            ) {
              totalCount
              nodes {
                name
                description
                url
                stargazerCount
                forkCount
                updatedAt
                pushedAt
                primaryLanguage { name color }
                languages(first: 8, orderBy: {field: SIZE, direction: DESC}) {
                  edges {
                    size
                    node { name color }
                  }
                }
                reqTxt: object(expression: "HEAD:requirements.txt") {
                  ... on Blob { text }
                }
                pkgJson: object(expression: "HEAD:package.json") {
                  ... on Blob { text }
                }
                pyproject: object(expression: "HEAD:pyproject.toml") {
                  ... on Blob { text }
                }
              }
            }
            contributionsCollection {
              totalCommitContributions
              totalPullRequestContributions
              totalIssueContributions
              restrictedContributionsCount
              contributionCalendar {
                totalContributions
                weeks {
                  contributionDays {
                    contributionCount
                    date
                    weekday
                  }
                }
              }
            }
          }
        }
        """
        gql = http_json(
            "https://api.github.com/graphql",
            token=token,
            payload={"query": query, "variables": {"login": login}},
        )
        if "errors" in gql:
            raise RuntimeError(f"GraphQL errors: {gql['errors']}")
        user = gql["data"]["user"]
    else:
        u = http_json(f"https://api.github.com/users/{login}")
        repos = http_json(f"https://api.github.com/users/{login}/repos?per_page=50&sort=pushed")
        user = {
            "login": u["login"],
            "name": u.get("name"),
            "bio": u.get("bio"),
            "createdAt": u.get("created_at"),
            "followers": {"totalCount": u.get("followers", 0)},
            "following": {"totalCount": u.get("following", 0)},
            "repositories": {
                "totalCount": u.get("public_repos", len(repos)),
                "nodes": [
                    {
                        "name": r["name"],
                        "description": r.get("description") or "",
                        "url": r["html_url"],
                        "stargazerCount": r.get("stargazers_count", 0),
                        "forkCount": r.get("forks_count", 0),
                        "updatedAt": r.get("updated_at"),
                        "pushedAt": r.get("pushed_at"),
                        "primaryLanguage": (
                            {
                                "name": r["language"],
                                "color": LANG_COLORS_FALLBACK.get(r["language"], "#38bdf8"),
                            }
                            if r.get("language")
                            else None
                        ),
                        "languages": {"edges": []},
                    }
                    for r in repos
                    if not r.get("fork")
                ],
            },
            "contributionsCollection": {
                "totalCommitContributions": 0,
                "totalPullRequestContributions": 0,
                "totalIssueContributions": 0,
                "restrictedContributionsCount": 0,
                "contributionCalendar": {"totalContributions": 0, "weeks": []},
            },
        }

    try:
        events = http_json(f"https://api.github.com/users/{login}/events/public?per_page=15", token=token)
    except Exception:
        events = []

    return {"user": user, "events": events}


def compute_streaks(weeks: list[dict[str, Any]]) -> tuple[int, int, int]:
    days: list[tuple[str, int]] = []
    for w in weeks:
        for d in w.get("contributionDays", []):
            days.append((d["date"], int(d["contributionCount"])))
    days.sort(key=lambda x: x[0])

    active_days = sum(1 for _, c in days if c > 0)
    longest = 0
    cur = 0
    for _, cnt in days:
        if cnt > 0:
            cur += 1
            if cur > longest:
                longest = cur
        else:
            cur = 0

    current_streak = 0
    if days:
        idx = len(days) - 1
        if days[idx][1] == 0 and idx > 0:
            idx -= 1
        while idx >= 0 and days[idx][1] > 0:
            current_streak += 1
            idx -= 1

    return current_streak, longest, active_days


def aggregate_languages(repos: list[dict[str, Any]]) -> list[tuple[str, str, float]]:
    """Aggregate language bytes across public repos, folding tiny (<1%) languages into Other."""
    totals: dict[str, int] = {}
    colors: dict[str, str] = {}
    for r in repos:
        if r["name"].lower() == USERNAME.lower():
            continue
        edges = r.get("languages", {}).get("edges", [])
        if edges:
            for e in edges:
                name = e["node"]["name"]
                col = DARK_LANG_OVERRIDES.get(name) or e["node"].get("color") or LANG_COLORS_FALLBACK.get(name, "#38bdf8")
                totals[name] = totals.get(name, 0) + int(e["size"])
                colors[name] = col
        elif r.get("primaryLanguage"):
            name = r["primaryLanguage"]["name"]
            col = DARK_LANG_OVERRIDES.get(name) or r["primaryLanguage"].get("color") or LANG_COLORS_FALLBACK.get(name, "#38bdf8")
            totals[name] = totals.get(name, 0) + 1000
            colors[name] = col

    grand = sum(totals.values()) or 1
    ranked = sorted(totals.items(), key=lambda kv: kv[1], reverse=True)

    major: list[tuple[str, str, float]] = []
    other_bytes = 0
    for name, sz in ranked:
        pct = (sz / grand) * 100.0
        if pct >= 1.0 and len(major) < 5:
            major.append((name, colors[name], pct))
        else:
            other_bytes += sz

    if other_bytes > 0:
        major.append(("Other", "#64748b", (other_bytes / grand) * 100.0))
    return major


def detect_recent_technologies(repos: list[dict[str, Any]]) -> list[str]:
    found: list[str] = []

    def add(tech: str) -> None:
        if tech in TECH_BADGE_MAP and tech not in found:
            found.append(tech)

    recent_repos = [r for r in repos if r["name"].lower() != USERNAME.lower()][:5]
    for r in recent_repos:
        for e in r.get("languages", {}).get("edges", []):
            add(e["node"]["name"])
        if r.get("primaryLanguage"):
            add(r["primaryLanguage"]["name"])

        dep_blob = "\n".join([
            (r.get("reqTxt") or {}).get("text", ""),
            (r.get("pkgJson") or {}).get("text", ""),
            (r.get("pyproject") or {}).get("text", ""),
        ]).lower()
        if "pyside6" in dep_blob or "pyqt" in dep_blob:
            add("PySide6")
        if "electron" in dep_blob:
            add("Electron")
        if "docker" in dep_blob:
            add("Docker")

    add("Linux")
    add("Git")
    return found[:10]


def esc(text: str) -> str:
    return html.escape(text, quote=True)


def truncate(text: str, max_len: int) -> str:
    text = " ".join((text or "").split())
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip() + "…"


def wrap_two_lines(text: str, line_len: int = 44) -> tuple[str, str]:
    words = " ".join((text or "").split()).split(" ")
    if not words or words == [""]:
        return ("Публичный проект на GitHub", "")
    line1: list[str] = []
    line2: list[str] = []
    cur = 0
    in_second = False
    for w in words:
        if not in_second:
            need = len(w) + (1 if line1 else 0)
            if cur + need <= line_len or not line1:
                line1.append(w)
                cur += need
            else:
                in_second = True
                line2.append(w)
        else:
            line2.append(w)
    l1 = " ".join(line1)
    l2 = truncate(" ".join(line2), line_len) if line2 else ""
    return l1, l2


def format_date_short(iso_str: str | None) -> str:
    if not iso_str:
        return "—"
    try:
        dt = datetime.fromisoformat(iso_str.replace("Z", "+00:00")).astimezone(MSK_TZ)
        return dt.strftime("%d.%m.%Y")
    except Exception:
        return iso_str[:10]


def resolve_repo_desc(repo: dict[str, Any]) -> str:
    name = repo["name"]
    if name in REPO_DISPLAY_DESC:
        return REPO_DISPLAY_DESC[name]
    raw = (repo.get("description") or "").strip()
    if raw.startswith("RU: "):
        raw = raw[4:].split("EN:")[0].strip()
    return raw or "Публичный проект на GitHub"


def build_hero_svg(stats: dict[str, Any], now_msk: datetime) -> str:
    updated_lbl = now_msk.strftime("%d.%m.%Y %H:%M MSK")
    top_lang = esc(stats["top_lang"])
    top_pct = f"{stats['top_lang_pct']:.1f}%"
    repos_cnt = stats["public_repos"]
    contribs = stats["total_contributions"]

    return f"""<svg width="880" height="214" viewBox="0 0 880 214" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
{THEME_CSS}
    @keyframes shimmer {{
      0%, 100% {{ opacity: 0.82; }}
      50% {{ opacity: 1; }}
    }}
    @keyframes pulseDot {{
      0%, 100% {{ opacity: 1; transform: scale(1); }}
      50% {{ opacity: 0.35; transform: scale(0.85); }}
    }}
    .h-title {{ opacity: 1; }}
    .h-sub {{ opacity: 1; }}
    .h-cmd {{ opacity: 1; }}
    .h-pills {{ opacity: 1; }}
    .h-bar {{ animation: shimmer 3.6s ease-in-out infinite; }}
    .h-dot {{ transform-origin: 684px 30px; animation: pulseDot 2.2s ease-in-out infinite; }}
  </style>
  <defs>
    <clipPath id="heroClip">
      <rect x="1" y="1" width="878" height="212" rx="16"/>
    </clipPath>
    <linearGradient id="accentLine" x1="0" y1="0" x2="880" y2="0" gradientUnits="userSpaceOnUse">
      <stop offset="0%" stop-color="#22c55e"/>
      <stop offset="50%" stop-color="#0ea5e9"/>
      <stop offset="100%" stop-color="#6366f1"/>
    </linearGradient>
    <pattern id="grid" width="28" height="28" patternUnits="userSpaceOnUse">
      <path d="M 28 0 L 0 0 0 28" fill="none" stroke="var(--grid-line)" stroke-width="0.7" opacity="0.5"/>
    </pattern>
  </defs>

  <rect x="1" y="1" width="878" height="212" rx="16" fill="var(--card-bg)" stroke="var(--border)" stroke-width="1.5"/>
  <g clip-path="url(#heroClip)">
    <rect x="2" y="2" width="876" height="210" fill="url(#grid)"/>
    <rect class="h-bar" x="1" y="1" width="878" height="4" fill="url(#accentLine)"/>
  </g>

  <circle cx="760" cy="80" r="110" fill="#0ea5e9" opacity="0.06"/>
  <circle cx="140" cy="70" r="95" fill="#22c55e" opacity="0.05"/>

  <circle cx="34" cy="30" r="5" fill="#ef4444"/>
  <circle cx="52" cy="30" r="5" fill="#f59e0b"/>
  <circle cx="70" cy="30" r="5" fill="#22c55e"/>
  <text x="88" y="34" fill="var(--text-dim)" font-family="'Cascadia Mono','Consolas','DejaVu Sans Mono',monospace" font-size="12">~/github/{esc(USERNAME)} — bash</text>

  <rect x="668" y="18" width="180" height="24" rx="12" fill="var(--tile-bg)" stroke="var(--border-soft)"/>
  <circle class="h-dot" cx="684" cy="30" r="4" fill="#22c55e"/>
  <text x="696" y="34" fill="var(--text-muted)" font-family="'Cascadia Mono','Consolas',monospace" font-size="11">AUTO-SYNC · ACTIVE</text>

  <text class="h-title" x="34" y="88" fill="var(--text-hi)" font-family="'Segoe UI','Ubuntu','DejaVu Sans',sans-serif" font-size="40" font-weight="800" letter-spacing="0.4">{esc(USERNAME)}</text>
  <text class="h-sub" x="36" y="116" fill="var(--text-mid)" font-family="'Segoe UI','Ubuntu','DejaVu Sans',sans-serif" font-size="15" font-weight="500">Linux · Open Source · Pet-Projects · Automation</text>
  <text class="h-cmd" x="36" y="140" fill="var(--text-dim)" font-family="'Cascadia Mono','Consolas','DejaVu Sans Mono',monospace" font-size="12.5">$ echo "making useful things for fun and sharing them openly"</text>

  <g class="h-pills" font-family="'Cascadia Mono','Consolas',monospace" font-size="11.5">
    <rect x="34" y="162" width="144" height="30" rx="8" fill="var(--pill-bg)" stroke="var(--border-soft)"/>
    <text x="48" y="181" fill="var(--text-muted)">REPOS:</text>
    <text x="102" y="181" fill="var(--accent-blue)" font-weight="700">{repos_cnt}</text>

    <rect x="190" y="162" width="182" height="30" rx="8" fill="var(--pill-bg)" stroke="var(--border-soft)"/>
    <text x="204" y="181" fill="var(--text-muted)">CONTRIBS:</text>
    <text x="280" y="181" fill="#16a34a" font-weight="700">{contribs}</text>

    <rect x="384" y="162" width="238" height="30" rx="8" fill="var(--pill-bg)" stroke="var(--border-soft)"/>
    <text x="398" y="181" fill="var(--text-muted)">TOP:</text>
    <text x="436" y="181" fill="#d97706" font-weight="700">{top_lang} ({top_pct})</text>

    <rect x="634" y="162" width="214" height="30" rx="8" fill="var(--pill-bg)" stroke="var(--border-soft)"/>
    <text x="648" y="181" fill="var(--text-dim)" font-size="11">UPD: {esc(updated_lbl)}</text>
  </g>
</svg>
"""


def build_stats_svg(stats: dict[str, Any], langs: list[tuple[str, str, float]]) -> str:
    metrics = [
        ("ВСЕГО ВКЛАДОВ", str(stats["total_contributions"]), "var(--accent-blue)"),
        ("КОММИТЫ (ГОД)", str(stats["commits"]), "#16a34a"),
        ("ТЕКУЩИЙ СТРИК", f"{stats['current_streak']} дн.", "#d97706"),
        ("РЕКОРД СТРИКА", f"{stats['longest_streak']} дн.", "#9333ea"),
        ("РЕПОЗИТОРИИ", str(stats["public_repos"]), "#2563eb"),
        ("АКТИВНЫХ ДНЕЙ", str(stats["active_days"]), "#22c55e"),
    ]
    tiles_svg = []
    for idx, (label, val, col) in enumerate(metrics):
        col_i = idx % 3
        row_i = idx // 3
        tx = 28 + col_i * 138
        ty = 56 + row_i * 64
        delay = 0.05 * idx
        tiles_svg.append(
            f'  <g class="s-tile" style="animation-delay:{delay:.2f}s">\n'
            f'    <rect x="{tx}" y="{ty}" width="128" height="54" rx="8" fill="var(--tile-bg)" stroke="var(--border-soft)"/>\n'
            f'    <text x="{tx + 12}" y="{ty + 20}" fill="var(--text-dim)" font-family="\'Cascadia Mono\',monospace" font-size="9.5" font-weight="700">{esc(label)}</text>\n'
            f'    <text x="{tx + 12}" y="{ty + 43}" fill="{col}" font-family="\'Segoe UI\',\'DejaVu Sans\',sans-serif" font-size="18" font-weight="800">{esc(val)}</text>\n'
            f'  </g>'
        )

    bar_x = 472
    bar_w = 378
    cur_x = float(bar_x)
    lang_segs = []
    lang_rows = []
    for i, (lname, lcol, pct) in enumerate(langs):
        seg_w = max(4.0, (pct / 100.0) * bar_w)
        if i == len(langs) - 1:
            seg_w = max(0.0, (bar_x + bar_w) - cur_x)
        lang_segs.append(
            f'  <rect x="{cur_x:.1f}" y="60" width="{seg_w:.1f}" height="12" fill="{lcol}"/>'
        )
        cur_x += seg_w

        ry = 100 + i * 24
        fill_w = max(6, round((pct / 100.0) * 185))
        ldelay = 0.07 * i
        lang_rows.append(
            f'  <circle cx="480" cy="{ry - 4}" r="5" fill="{lcol}"/>\n'
            f'  <text x="495" y="{ry}" fill="var(--text-mid)" font-family="\'Segoe UI\',\'DejaVu Sans\',sans-serif" font-size="12.5" font-weight="600">{esc(lname)}</text>\n'
            f'  <rect x="602" y="{ry - 9}" width="185" height="8" rx="4" fill="var(--track-bg)"/>\n'
            f'  <rect class="l-bar" style="animation-delay:{ldelay:.2f}s" x="602" y="{ry - 9}" width="{fill_w}" height="8" rx="4" fill="{lcol}"/>\n'
            f'  <text x="848" y="{ry}" text-anchor="end" fill="var(--text-muted)" font-family="\'Cascadia Mono\',monospace" font-size="11.5">{pct:.1f}%</text>'
        )

    return f"""<svg width="880" height="208" viewBox="0 0 880 208" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
{THEME_CSS}
    @keyframes softBreathe {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.82; }}
    }}
    @keyframes barShimmer {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.78; }}
    }}
    .s-tile {{ animation: softBreathe 4.5s ease-in-out infinite; }}
    .l-bar {{ animation: barShimmer 3.8s ease-in-out infinite; }}
    .l-stack {{ animation: barShimmer 4.2s ease-in-out infinite; }}
  </style>
  <defs>
    <clipPath id="langBarClip">
      <rect x="472" y="60" width="378" height="12" rx="6"/>
    </clipPath>
  </defs>

  <rect x="1" y="1" width="878" height="206" rx="14" fill="var(--card-bg)" stroke="var(--border)" stroke-width="1.4"/>
  <line x1="448" y1="20" x2="448" y2="188" stroke="var(--divider)" stroke-width="1.2"/>

  <text x="28" y="36" fill="var(--text-hi)" font-family="'Segoe UI','DejaVu Sans',sans-serif" font-size="15" font-weight="700">Статистика GitHub</text>
  <text x="424" y="36" text-anchor="end" fill="var(--text-dim)" font-family="'Cascadia Mono',monospace" font-size="11">LIVE GRAPHQL</text>

{chr(10).join(tiles_svg)}

  <text x="472" y="36" fill="var(--text-hi)" font-family="'Segoe UI','DejaVu Sans',sans-serif" font-size="15" font-weight="700">Языки программирования</text>
  <text x="848" y="36" text-anchor="end" fill="var(--text-dim)" font-family="'Cascadia Mono',monospace" font-size="11">PUBLIC REPOS</text>

  <rect x="472" y="60" width="378" height="12" rx="6" fill="var(--track-bg)"/>
  <g class="l-stack" clip-path="url(#langBarClip)">
{chr(10).join(lang_segs)}
  </g>

{chr(10).join(lang_rows)}
</svg>
"""


def build_heatmap_svg(weeks: list[dict[str, Any]], total_contribs: int, active_days: int) -> str:
    weeks_52 = weeks[-52:] if weeks else []
    flat_counts = [
        int(d["contributionCount"])
        for w in weeks_52
        for d in w.get("contributionDays", [])
    ]
    max_c = max(flat_counts) if flat_counts else 0

    def cell_color(cnt: int) -> str | None:
        if cnt <= 0:
            return None
        if max_c <= 3:
            return ["#0e4429", "#26a641", "#39d353"][min(cnt, 3) - 1]
        ratio = cnt / max_c
        if ratio <= 0.25:
            return "#0e4429"
        if ratio <= 0.50:
            return "#006d32"
        if ratio <= 0.75:
            return "#26a641"
        return "#39d353"

    start_x = 56
    start_y = 66
    step = 15
    sq = 12

    cells_svg: list[str] = []
    month_labels_svg: list[str] = []
    last_month = -1

    for wi, w in enumerate(weeks_52):
        days = w.get("contributionDays", [])
        if days:
            first_date = days[0]["date"]
            try:
                m = int(first_date[5:7])
                if m != last_month and wi < len(weeks_52) - 1:
                    last_month = m
                    mx = start_x + wi * step
                    month_labels_svg.append(
                        f'  <text x="{mx}" y="55" fill="var(--text-dim)" font-family="\'Cascadia Mono\',monospace" font-size="10.5">{MONTH_NAMES_RU[m]}</text>'
                    )
            except Exception:
                pass

        for d in days:
            wd = int(d.get("weekday", 0))
            cnt = int(d["contributionCount"])
            x = start_x + wi * step
            y = start_y + wd * step
            col = cell_color(cnt)
            if col is not None:
                pdelay = (wi % 7) * 0.32 + wd * 0.14
                cells_svg.append(
                    f'  <rect class="hm-active" style="animation-delay:{pdelay:.2f}s" x="{x}" y="{y}" width="{sq}" height="{sq}" rx="2.5" fill="{col}" stroke="{col}" stroke-width="0.6">'
                    f'<title>{esc(d["date"])}: {cnt} вклад(ов)</title></rect>'
                )
            else:
                cells_svg.append(
                    f'  <rect x="{x}" y="{y}" width="{sq}" height="{sq}" rx="2.5" fill="var(--hm-empty)" stroke="var(--hm-empty-stroke)" stroke-width="0.6"/>'
                )

    day_labels_svg = "\n".join(
        f'  <text x="26" y="{start_y + wd * step + 10}" fill="var(--text-dim)" font-family="\'Cascadia Mono\',monospace" font-size="10.5">{lbl}</text>'
        for wd, lbl in ((1, "Пн"), (3, "Ср"), (5, "Пт"))
    )

    legend_items = [
        ("var(--hm-empty)", "var(--hm-empty-stroke)"),
        ("#0e4429", "#0e4429"),
        ("#006d32", "#006d32"),
        ("#26a641", "#26a641"),
        ("#39d353", "#39d353"),
    ]
    legend_svg = "\n".join(
        f'  <rect x="{726 + i * 16}" y="182" width="12" height="12" rx="2.5" fill="{f}" stroke="{s}" stroke-width="0.6"/>'
        for i, (f, s) in enumerate(legend_items)
    )

    return f"""<svg width="880" height="208" viewBox="0 0 880 208" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
{THEME_CSS}
    @keyframes hmGlow {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.65; }}
    }}
    .hm-grid {{ opacity: 1; }}
    .hm-active {{ animation: hmGlow 3.2s ease-in-out infinite; }}
  </style>
  <rect x="1" y="1" width="878" height="206" rx="14" fill="var(--card-bg)" stroke="var(--border)" stroke-width="1.4"/>

  <text x="26" y="34" fill="var(--text-hi)" font-family="'Segoe UI','DejaVu Sans',sans-serif" font-size="15" font-weight="700">Календарь активности</text>
  <text x="852" y="34" text-anchor="end" fill="#16a34a" font-family="'Cascadia Mono',monospace" font-size="11.5" font-weight="700">{total_contribs} вкладов · {active_days} активных дн. за год</text>

{chr(10).join(month_labels_svg)}
{day_labels_svg}
  <g class="hm-grid">
{chr(10).join(cells_svg)}
  </g>

  <text x="26" y="192" fill="var(--text-dim)" font-family="'Cascadia Mono',monospace" font-size="10.5">Ежедневная активность по вкладам за последние 52 недели</text>
  <text x="718" y="192" text-anchor="end" fill="var(--text-dim)" font-family="'Cascadia Mono',monospace" font-size="10.5">Меньше</text>
{legend_svg}
  <text x="852" y="192" text-anchor="end" fill="var(--text-dim)" font-family="'Cascadia Mono',monospace" font-size="10.5">Больше</text>
</svg>
"""


def build_project_card_svg(repo: dict[str, Any], index: int) -> str:
    name = repo["name"]
    desc = resolve_repo_desc(repo)
    line1, line2 = wrap_two_lines(desc, line_len=44)
    lang_obj = repo.get("primaryLanguage") or {}
    lname = lang_obj.get("name") or "Code"
    lcol = DARK_LANG_OVERRIDES.get(lname) or lang_obj.get("color") or LANG_COLORS_FALLBACK.get(lname, "#38bdf8")
    stars = repo.get("stargazerCount", 0)
    forks = repo.get("forkCount", 0)
    pushed = format_date_short(repo.get("pushedAt") or repo.get("updatedAt"))
    delay = 0.08 * index

    return f"""<svg width="430" height="114" viewBox="0 0 430 114" fill="none" xmlns="http://www.w3.org/2000/svg">
  <style>
{THEME_CSS}
    @keyframes accentGlow {{
      0%, 100% {{ opacity: 0.95; }}
      50% {{ opacity: 0.65; }}
    }}
    @keyframes dotPulse {{
      0%, 100% {{ opacity: 1; }}
      50% {{ opacity: 0.5; }}
    }}
    .p-wrap {{ opacity: 1; }}
    .p-top {{ animation: accentGlow 3.6s ease-in-out {delay:.2f}s infinite; }}
    .p-dot {{ animation: dotPulse 3s ease-in-out {delay:.2f}s infinite; }}
  </style>
  <defs>
    <clipPath id="cardClip">
      <rect x="1" y="1" width="428" height="112" rx="12"/>
    </clipPath>
  </defs>
  <g class="p-wrap">
    <rect x="1" y="1" width="428" height="112" rx="12" fill="var(--card-bg)" stroke="var(--border)" stroke-width="1.4"/>
    <g clip-path="url(#cardClip)">
      <rect class="p-top" x="1" y="1" width="428" height="3.5" fill="{lcol}"/>
    </g>

    <text x="18" y="30" fill="var(--accent-blue)" font-family="'Segoe UI','DejaVu Sans',sans-serif" font-size="15.5" font-weight="700">{esc(name)}</text>
    <text x="412" y="29" text-anchor="end" fill="var(--text-dim)" font-family="'Cascadia Mono',monospace" font-size="10.5">upd {esc(pushed)}</text>

    <text x="18" y="53" fill="var(--text-muted)" font-family="'Segoe UI','DejaVu Sans',sans-serif" font-size="12.5">{esc(line1)}</text>
    <text x="18" y="70" fill="var(--text-muted)" font-family="'Segoe UI','DejaVu Sans',sans-serif" font-size="12.5">{esc(line2)}</text>

    <circle class="p-dot" cx="23" cy="94" r="4.5" fill="{lcol}"/>
    <text x="34" y="98" fill="var(--text-mid)" font-family="'Cascadia Mono',monospace" font-size="11.5">{esc(lname)}</text>
    <text x="412" y="98" text-anchor="end" fill="var(--text-muted)" font-family="'Cascadia Mono',monospace" font-size="11.5">★ {stars}   ⑂ {forks}</text>
  </g>
</svg>
"""


def write_hashed_svg(prefix: str, content: str, keep_files: set[str]) -> str:
    """Write SVG with a short content hash in its filename so GitHub Camo CDN never serves stale cached SVGs."""
    digest = hashlib.sha1(content.encode("utf-8")).hexdigest()[:8]
    filename = f"{prefix}_{digest}.svg"
    target = ASSETS_DIR / filename
    if not target.exists():
        target.write_text(content, encoding="utf-8", newline="\n")
    keep_files.add(filename)
    return filename


def build_projects_grid_markdown(repos: list[dict[str, Any]], keep_files: set[str]) -> str:
    featured = [r for r in repos if r["name"].lower() != USERNAME.lower()][:4]
    cells: list[str] = []
    for idx, r in enumerate(featured):
        safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", r["name"]).strip("_") or f"p{idx}"
        svg_name = write_hashed_svg(f"proj_{safe_name}", build_project_card_svg(r, idx), keep_files)
        cells.append(
            f'<a href="{r["url"]}"><img src="assets/{svg_name}" alt="{esc(r["name"])}" width="49%" /></a>'
        )
    row1 = " ".join(cells[:2])
    row2 = " ".join(cells[2:4])
    lines = ['<div align="center">', "", row1]
    if row2:
        lines.extend(["", row2])
    lines.extend(["", "</div>"])
    return "\n".join(lines)


def build_tech_markdown(techs: list[str]) -> str:
    badges: list[str] = []
    for t in techs:
        label, color, logo, logo_col = TECH_BADGE_MAP[t]
        badges.append(
            f"![{t}](https://img.shields.io/badge/{label}-{color}?style=for-the-badge&logo={logo}&logoColor={logo_col})"
        )
    return '<div align="center">\n\n' + "\n".join(badges) + "\n\n</div>"


def build_daily_views_markdown(now_msk: datetime) -> str:
    day_key = now_msk.strftime("%Y-%m-%d")
    return (
        f'<img src="https://komarev.com/ghpvc/?username={USERNAME}-{day_key}&color=0ea5e9'
        f'&style=for-the-badge&label=PROFILE+VIEWS+(24H)" alt="Profile Views 24h" />\n'
        f'<a href="https://github.com/{USERNAME}?tab=repositories">'
        f'<img src="https://img.shields.io/badge/GitHub-{USERNAME}-181717?style=for-the-badge&logo=github" alt="GitHub" /></a>'
    )


def build_footer_stats_markdown(stats: dict[str, Any], created_at: str | None, now_msk: datetime) -> str:
    since_year = (created_at or "2026")[:4]
    days_on_gh = 0
    if created_at:
        try:
            dt = datetime.fromisoformat(created_at.replace("Z", "+00:00"))
            days_on_gh = max(1, (now_msk - dt.astimezone(MSK_TZ)).days)
        except Exception:
            days_on_gh = 0
    badges = [
        f'<img src="https://komarev.com/ghpvc/?username={USERNAME}&color=22c55e&style=for-the-badge&label=TOTAL+VIEWS" alt="Total Profile Views" />',
        f'<img src="https://img.shields.io/github/followers/{USERNAME}?label=FOLLOWERS&style=for-the-badge&color=0ea5e9" alt="Followers" />',
        f'<img src="https://img.shields.io/github/stars/{USERNAME}?affiliations=OWNER&label=STARS&style=for-the-badge&color=f59e0b" alt="Total Stars" />',
        f'<img src="https://img.shields.io/badge/PUBLIC%20REPOS-{stats["public_repos"]}-6366f1?style=for-the-badge" alt="Public Repos" />',
        f'<img src="https://img.shields.io/badge/ACTIVE%20DAYS-{stats["active_days"]}-10b981?style=for-the-badge" alt="Active Days" />',
        f'<img src="https://img.shields.io/badge/ON%20GITHUB-{days_on_gh}%20DAYS%20(since%20{since_year})-334155?style=for-the-badge" alt="On GitHub" />',
    ]
    return '<div align="center">\n\n' + "\n".join(badges) + "\n\n</div>"


def build_activity_markdown(events: list[dict[str, Any]], repos: list[dict[str, Any]], now_msk: datetime) -> str:
    rows: list[str] = []
    for ev in events:
        etype = ev.get("type", "")
        repo_name = ev.get("repo", {}).get("name", "")
        short_repo = repo_name.split("/", 1)[-1]
        when = format_date_short(ev.get("created_at"))
        payload = ev.get("payload", {})
        if etype == "PushEvent":
            commits = payload.get("commits") or []
            msg = truncate(commits[-1]["message"].splitlines()[0], 62) if commits else "Обновление кода"
            rows.append(f"| `{when}` | Push в **[{short_repo}](https://github.com/{repo_name})** | {esc(msg)} |")
        elif etype == "CreateEvent":
            ref_type = payload.get("ref_type", "repository")
            rows.append(f"| `{when}` | Создан `{ref_type}` **[{short_repo}](https://github.com/{repo_name})** | Инициализация / новая ветка |")
        elif etype == "ReleaseEvent":
            tag = payload.get("release", {}).get("tag_name", "")
            rows.append(f"| `{when}` | Релиз **[{short_repo}](https://github.com/{repo_name})** | `{tag}` |")
        if len(rows) >= 5:
            break

    if not rows:
        for r in [x for x in repos if x["name"].lower() != USERNAME.lower()][:4]:
            when = format_date_short(r.get("pushedAt") or r.get("updatedAt"))
            rows.append(f"| `{when}` | **[{r['name']}]({r['url']})** | {truncate(resolve_repo_desc(r), 60)} |")

    table = "\n".join([
        "| Дата (MSK) | Событие | Детали |",
        "|---|---|---|",
        *rows,
    ])
    ts = now_msk.strftime("%d.%m.%Y %H:%M MSK")
    return f"{table}\n\n<sub>Последнее автообновление данных: **{ts}** (GitHub Actions)</sub>"


def replace_block(text: str, tag: str, content: str) -> str:
    pattern = re.compile(
        rf"(<!-- {tag}:START -->)(.*?)(<!-- {tag}:END -->)",
        re.DOTALL,
    )
    if pattern.search(text):
        return pattern.sub(f"\\1\n{content}\n\\3", text)
    return text


def main() -> None:
    token = get_token()
    data = fetch_profile_data(USERNAME, token)
    user = data["user"]
    events = data["events"]
    repos = user["repositories"]["nodes"]
    cc = user["contributionsCollection"]
    cal = cc["contributionCalendar"]
    weeks = cal.get("weeks", [])

    cur_streak, longest_streak, active_days = compute_streaks(weeks)
    langs = aggregate_languages(repos)
    top_lang = langs[0][0] if langs else "Python"
    top_lang_pct = langs[0][2] if langs else 100.0
    recent_techs = detect_recent_technologies(repos)

    total_stars = sum(int(r.get("stargazerCount", 0)) for r in repos)
    stats = {
        "public_repos": user["repositories"]["totalCount"],
        "total_contributions": cal.get("totalContributions", 0),
        "commits": cc.get("totalCommitContributions", 0),
        "current_streak": cur_streak,
        "longest_streak": longest_streak,
        "active_days": active_days,
        "stars": total_stars,
        "top_lang": top_lang,
        "top_lang_pct": top_lang_pct,
    }

    now_msk = datetime.now(MSK_TZ)
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    keep_files: set[str] = set()

    hero_file = write_hashed_svg("hero", build_hero_svg(stats, now_msk), keep_files)
    stats_file = write_hashed_svg("stats", build_stats_svg(stats, langs), keep_files)
    heatmap_file = write_hashed_svg(
        "heatmap",
        build_heatmap_svg(weeks, stats["total_contributions"], active_days),
        keep_files,
    )
    projects_md = build_projects_grid_markdown(repos, keep_files)

    # Remove stale SVG files from previous runs so assets/ stays clean.
    for old_svg in ASSETS_DIR.glob("*.svg"):
        if old_svg.name not in keep_files:
            old_svg.unlink()

    if README_PATH.exists():
        readme = README_PATH.read_text(encoding="utf-8")
        readme = replace_block(readme, "AUTO_HERO", f'<img src="assets/{hero_file}" alt="{esc(USERNAME)} Hero Banner" width="100%" />')
        readme = replace_block(readme, "AUTO_VIEWS_DAILY", build_daily_views_markdown(now_msk))
        readme = replace_block(readme, "AUTO_TECH", build_tech_markdown(recent_techs))
        readme = replace_block(
            readme,
            "AUTO_STATS",
            '<div align="center">\n\n'
            f'<img src="assets/{stats_file}" alt="GitHub Live Stats" width="100%" />\n\n'
            '<br /><br />\n\n'
            f'<img src="assets/{heatmap_file}" alt="Contribution Activity Calendar" width="100%" />\n\n'
            '</div>',
        )
        readme = replace_block(readme, "AUTO_PROJECTS", projects_md)
        readme = replace_block(readme, "AUTO_ACTIVITY", build_activity_markdown(events, repos, now_msk))
        readme = replace_block(readme, "AUTO_FOOTER_STATS", build_footer_stats_markdown(stats, user.get("createdAt"), now_msk))
        README_PATH.write_text(readme, encoding="utf-8", newline="\n")

    print(
        f"Profile assets updated: repos={stats['public_repos']}, "
        f"contribs={stats['total_contributions']}, langs={[l[0] for l in langs]}"
    )


if __name__ == "__main__":
    main()
