#!/usr/bin/env python3
"""Build the standalone Booyaka101 2026 Archive static site.

Fetches GitHub (via `gh`) and DEV public article data, normalizes 2026 metrics
with original repos separated from upstream forks, writes data/archive-2026.json,
and injects the dataset into template.html to produce a zero-CDN index.html.
"""

from __future__ import annotations

import argparse
import collections
import json
import subprocess
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
RAW_DIR = ROOT / "data" / "raw"
DATA_OUT = ROOT / "data" / "archive-2026.json"
GEMMA_PATH = ROOT / "data" / "gemma4-insights.json"
TEMPLATE = ROOT / "template.html"
HTML_OUT = ROOT / "index.html"

GH_USER = "Booyaka101"
DEV_USER = "booyaka101"
YEAR = "2026"

CHALLENGE_TAGS = {
    "bugsmash": "Summer Bug Smash",
    "sanitychallenge": "Sanity Challenge",
    "hf26challenge": "Hacktoberfest 2026",
    "sentrychallenge": "Sentry Agent Tracing",
}

CHAPTERS = [
    {
        "month": "2026-01",
        "title": "Quiet start",
        "kind": "quiet",
        "note": "Zero GitHub contributions recorded. The calm before the rest of the year ramped up.",
    },
    {
        "month": "2026-02",
        "title": "One push to an old repo",
        "kind": "quiet",
        "note": "A single contribution, pushing to FirstLogin (created back in September 2011).",
    },
    {
        "month": "2026-03",
        "title": "Still quiet",
        "kind": "quiet",
        "note": "One contribution in March. Almost the entire shipping curve was still ahead.",
    },
    {
        "month": "2026-04",
        "title": "WoW addons break the seal",
        "kind": "repo",
        "note": "Started shipping public repos again with Lua addons for WoW Ascension (CCTracker and Scrap).",
    },
    {
        "month": "2026-05",
        "title": "ComfyUI and VLM tooling",
        "kind": "repo",
        "note": "Kicked off comfyui-vlm-gates and the Booyaka101 profile repo, plus a wave of upstream forks and PRs across ComfyUI and Neovim.",
    },
    {
        "month": "2026-06",
        "title": "Upstream contributions and plumbing",
        "kind": "repo",
        "note": "Steady upstream work across Python, Rust, and Neovim forks before the July sprint began.",
    },
    {
        "month": "2026-07",
        "title": "The streak starts and DEV opens up",
        "kind": "challenge",
        "note": "128-day contribution streak began on July 16. Published the first DEV post on July 19, shipped 18 original repos, and won DEV's Summer Bug Smash with two entries (Typst 334x speedup and a 0-byte Qt save bug).",
    },
    {
        "month": "2026-08",
        "title": "Shipping Breakage Radar on a Saturday",
        "kind": "milestone",
        "note": "763 contributions and 11 DEV posts. Shipped hass-breakage-radar on August 8 to track Home Assistant deprecations across HACS, hitting 16 stars in its first month.",
    },
    {
        "month": "2026-09",
        "title": "Peak repo creation: Rust, Go, and audio",
        "kind": "challenge",
        "note": "19 new original repos in one month, including vaseweld, uv-cache-warden, frigate-tier, readalign, grooveclean, and agent-plugins-conformance-kit. Entered the Sanity Challenge twice.",
    },
    {
        "month": "2026-10",
        "title": "Hacktoberfest and zero new stars",
        "kind": "quiet",
        "note": "Entered Hacktoberfest Open-Source AI with Doze. Meanwhile hass-breakage-radar earned zero stars all month while the daily upstream crawler kept running.",
    },
    {
        "month": "2026-11",
        "title": "End of the 128-day streak",
        "kind": "quiet",
        "note": "Streak ran through November 20 (128 consecutive days). Quietest stretch since June: 1 new repo and 2 stars on hass-breakage-radar.",
    },
    {
        "month": "2026-12",
        "title": "1,268 contributions and the Breakout week",
        "kind": "milestone",
        "note": "32% of the year landed in December, peaking at 172 contributions on December 22. Byte of Geek covered hass-breakage-radar, pushing it from 23 to 79 stars. Shipped focuspull and cutloom, and submitted to the Sentry Agent Tracing Challenge on December 26.",
    },
]

# Monthly star progression for hass-breakage-radar documented in the Dec 26 DEV post,
# updated to the Dec 31 live GitHub star count (79).
BREAKAGE_RADAR_STARS = [
    {"month": "2026-08", "added": 16, "total": 16},
    {"month": "2026-09", "added": 5, "total": 21},
    {"month": "2026-10", "added": 0, "total": 21},
    {"month": "2026-11", "added": 2, "total": 23},
    {"month": "2026-12", "added": 56, "total": 79},
]


def fetch_live() -> tuple[list[dict], dict, list[dict]]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)

    repos_raw = subprocess.check_output(
        [
            "gh", "repo", "list", GH_USER, "--limit", "250",
            "--json",
            "name,createdAt,pushedAt,stargazerCount,forkCount,primaryLanguage,"
            "description,isPrivate,isArchived,isFork,url,homepageUrl,repositoryTopics,licenseInfo",
        ],
        text=True,
        encoding="utf-8",
    )
    repos = json.loads(repos_raw)

    gql = f'''
    {{
      user(login: "{GH_USER}") {{
        contributionsCollection(from: "{YEAR}-01-01T00:00:00Z", to: "{YEAR}-12-31T23:59:59Z") {{
          totalCommitContributions
          totalIssueContributions
          totalPullRequestContributions
          totalPullRequestReviewContributions
          totalRepositoryContributions
          restrictedContributionsCount
          contributionCalendar {{
            totalContributions
            weeks {{
              contributionDays {{
                date
                contributionCount
              }}
            }}
          }}
        }}
      }}
    }}
    '''
    cal_raw = subprocess.check_output(
        ["gh", "api", "graphql", "-f", f"query={gql}"],
        text=True,
        encoding="utf-8",
    )
    contrib = json.loads(cal_raw)

    req = urllib.request.Request(
        f"https://dev.to/api/articles?username={DEV_USER}&per_page=100",
        headers={"User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        articles = json.loads(resp.read().decode("utf-8"))

    (RAW_DIR / "gh_repos.json").write_text(json.dumps(repos, indent=2), encoding="utf-8")
    (RAW_DIR / "gh_contrib_2026.json").write_text(json.dumps(contrib, indent=2), encoding="utf-8")
    (RAW_DIR / "dev_articles_2026.json").write_text(json.dumps(articles, indent=2), encoding="utf-8")
    return repos, contrib, articles


def load_offline() -> tuple[list[dict], dict, list[dict]]:
    repos = json.loads((RAW_DIR / "gh_repos.json").read_text(encoding="utf-8"))
    contrib = json.loads((RAW_DIR / "gh_contrib_2026.json").read_text(encoding="utf-8"))
    articles = json.loads((RAW_DIR / "dev_articles_2026.json").read_text(encoding="utf-8"))
    return repos, contrib, articles


def classify_article(tags: list[str], title: str) -> str:
    tset = {t.lower() for t in tags}
    if tset & set(CHALLENGE_TAGS.keys()):
        return "challenge"
    tl = title.lower()
    if any(k in tl for k in ["scanned", "crawled", "scored", "stars", "3,839", "7,526", "40 images", "fables"]):
        return "audit"
    return "deep-dive"


def compute_streaks(days: list[dict]) -> tuple[int, str, str, int]:
    longest = cur = 0
    best_start = best_end = cur_start = ""
    active_days = 0
    for d in days:
        if d["count"] > 0:
            active_days += 1
            if cur == 0:
                cur_start = d["date"]
            cur += 1
            if cur > longest:
                longest = cur
                best_start, best_end = cur_start, d["date"]
        else:
            cur = 0
    return longest, best_start, best_end, active_days


def build_dataset(repos_raw: list[dict], contrib_raw: dict, articles_raw: list[dict]) -> dict:
    cc = contrib_raw["data"]["user"]["contributionsCollection"]
    weeks_out = []
    flat_days = []
    monthly_contribs: collections.Counter[str] = collections.Counter()

    for w in cc["contributionCalendar"]["weeks"]:
        w_days = []
        for d in w["contributionDays"]:
            entry = {"date": d["date"], "count": d["contributionCount"]}
            w_days.append(entry)
            flat_days.append(entry)
            monthly_contribs[d["date"][:7]] += d["contributionCount"]
        weeks_out.append(w_days)

    longest_streak, streak_start, streak_end, active_days = compute_streaks(flat_days)
    peak_day = max(flat_days, key=lambda d: d["count"])

    repos_out = []
    for r in repos_raw:
        if r.get("isPrivate"):
            continue
        created = (r.get("createdAt") or "")[:10]
        pushed = (r.get("pushedAt") or "")[:10]
        if created < f"{YEAR}-01-01" and pushed < f"{YEAR}-01-01":
            continue
        lang = (r.get("primaryLanguage") or {}).get("name") or "Other"
        topics = [
            t["name"]
            for t in (r.get("repositoryTopics") or [])
            if isinstance(t, dict) and t.get("name")
        ]
        lic = (r.get("licenseInfo") or {}).get("spdxId") or (r.get("licenseInfo") or {}).get("name") or ""
        repos_out.append(
            {
                "name": r["name"],
                "description": (r.get("description") or "").strip(),
                "url": r["url"],
                "homepage": (r.get("homepageUrl") or "").strip(),
                "created": created,
                "pushed": pushed,
                "createdIn2026": created >= f"{YEAR}-01-01",
                "stars": r.get("stargazerCount", 0),
                "forks": r.get("forkCount", 0),
                "language": lang,
                "isFork": bool(r.get("isFork")),
                "isArchived": bool(r.get("isArchived")),
                "topics": topics,
                "license": lic,
            }
        )

    repos_out.sort(key=lambda r: (-r["stars"], r["created"], r["name"].lower()))
    orig_repos = [r for r in repos_out if not r["isFork"]]
    fork_repos = [r for r in repos_out if r["isFork"]]

    lang_counts = collections.Counter(r["language"] for r in orig_repos)
    languages = [
        {"name": name, "count": count}
        for name, count in lang_counts.most_common()
    ]

    orig_created_by_month = collections.Counter(
        r["created"][:7] for r in orig_repos if r["createdIn2026"]
    )
    fork_created_by_month = collections.Counter(
        r["created"][:7] for r in fork_repos if r["createdIn2026"]
    )

    articles_out = []
    posts_by_month: collections.Counter[str] = collections.Counter()
    for a in articles_raw:
        pub = (a.get("published_at") or "")[:10]
        if not pub.startswith(YEAR):
            continue
        tags = list(a.get("tag_list") or [])
        challenge_name = ""
        for t in tags:
            if t.lower() in CHALLENGE_TAGS:
                challenge_name = CHALLENGE_TAGS[t.lower()]
                break
        posts_by_month[pub[:7]] += 1
        articles_out.append(
            {
                "id": a["id"],
                "title": a["title"],
                "url": a["url"],
                "published": pub,
                "readingMinutes": a.get("reading_time_minutes", 0),
                "reactions": a.get("positive_reactions_count", 0),
                "comments": a.get("comments_count", 0),
                "tags": tags,
                "category": classify_article(tags, a["title"]),
                "challenge": challenge_name,
                "description": (a.get("description") or "").strip(),
            }
        )
    articles_out.sort(key=lambda a: (a["published"], a["id"]), reverse=True)

    # Index daily events for heatmap hover readout
    events_by_day: dict[str, dict] = {}
    for r in orig_repos:
        if r["createdIn2026"]:
            bucket = events_by_day.setdefault(r["created"], {"repos": [], "posts": []})
            bucket["repos"].append(r["name"])
    for a in articles_out:
        bucket = events_by_day.setdefault(a["published"], {"repos": [], "posts": []})
        bucket["posts"].append(a["title"])

    chapters_out = []
    for ch in CHAPTERS:
        m = ch["month"]
        m_repos = [
            {"name": r["name"], "stars": r["stars"], "language": r["language"], "url": r["url"]}
            for r in orig_repos
            if r["createdIn2026"] and r["created"].startswith(m)
        ]
        m_repos.sort(key=lambda r: (-r["stars"], r["name"].lower()))
        m_posts = [
            {"title": a["title"], "url": a["url"], "challenge": a["challenge"], "reactions": a["reactions"]}
            for a in articles_out
            if a["published"].startswith(m)
        ]
        chapters_out.append(
            {
                **ch,
                "contributions": monthly_contribs.get(m, 0),
                "newOriginalRepos": orig_created_by_month.get(m, 0),
                "newForks": fork_created_by_month.get(m, 0),
                "posts": posts_by_month.get(m, 0),
                "featuredRepos": m_repos[:6],
                "featuredPosts": m_posts,
            }
        )

    # Sync Dec star total with live GitHub snapshot when present
    br_stars = [dict(row) for row in BREAKAGE_RADAR_STARS]
    br_repo = next((r for r in orig_repos if r["name"] == "hass-breakage-radar"), None)
    if br_repo:
        prev_total = br_stars[-2]["total"]
        br_stars[-1]["total"] = br_repo["stars"]
        br_stars[-1]["added"] = max(0, br_repo["stars"] - prev_total)

    # Optionally attach Google Gemma 4 local analysis when present.
    gemma_data = None
    if GEMMA_PATH.exists():
        gemma_data = json.loads(GEMMA_PATH.read_text(encoding="utf-8"))
        rc = gemma_data.get("repoClassifications", {})
        for r in repos_out:
            if not r["isFork"] and r["name"] in rc:
                r["theme"] = rc[r["name"]]["theme"]
                r["gemmaSummary"] = rc[r["name"]]["summary"]
        mn = gemma_data.get("monthNotes", {})
        for ch in chapters_out:
            if ch["month"] in mn:
                ch["gemmaNote"] = mn[ch["month"]]

    return {
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "author": {
            "name": "Christo Bosch",
            "handle": "Booyaka101",
            "githubUrl": f"https://github.com/{GH_USER}",
            "devUrl": f"https://dev.to/{DEV_USER}",
        },
        "summary": {
            "totalContributions": cc["contributionCalendar"]["totalContributions"],
            "commits": cc["totalCommitContributions"],
            "pullRequests": cc["totalPullRequestContributions"],
            "issues": cc["totalIssueContributions"],
            "reviews": cc["totalPullRequestReviewContributions"],
            "activeDays": active_days,
            "totalDays": len(flat_days),
            "longestStreak": longest_streak,
            "streakStart": streak_start,
            "streakEnd": streak_end,
            "peakDate": peak_day["date"],
            "peakCount": peak_day["count"],
            "publicReposActive": len(repos_out),
            "originalReposActive": len(orig_repos),
            "originalReposCreated": sum(1 for r in orig_repos if r["createdIn2026"]),
            "forksActive": len(fork_repos),
            "totalStars": sum(r["stars"] for r in orig_repos),
            "devPosts": len(articles_out),
            "devReactions": sum(a["reactions"] for a in articles_out),
            "devComments": sum(a["comments"] for a in articles_out),
            "challengeEntries": sum(1 for a in articles_out if a["challenge"]),
        },
        "calendarWeeks": weeks_out,
        "dailyEvents": events_by_day,
        "languages": languages,
        "chapters": chapters_out,
        "breakageRadarStars": br_stars,
        "gemma": gemma_data,
        "repos": repos_out,
        "articles": articles_out,
    }


def render_html(dataset: dict) -> str:
    template = TEMPLATE.read_text(encoding="utf-8")
    # Escape closing script tags safely for inline JSON embedding.
    payload = json.dumps(dataset, separators=(",", ":"), ensure_ascii=False).replace("</", "<\\/")
    if "__ARCHIVE_DATA__" not in template:
        raise ValueError("template.html missing __ARCHIVE_DATA__ placeholder")
    return template.replace("__ARCHIVE_DATA__", payload, 1)


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Booyaka101 2026 Archive static site.")
    parser.add_argument("--offline", action="store_true", help="Read cached JSON from data/raw/.")
    args = parser.parse_args()

    repos, contrib, articles = load_offline() if args.offline else fetch_live()
    dataset = build_dataset(repos, contrib, articles)

    DATA_OUT.parent.mkdir(parents=True, exist_ok=True)
    DATA_OUT.write_text(json.dumps(dataset, indent=2, ensure_ascii=False), encoding="utf-8")

    html = render_html(dataset)
    HTML_OUT.write_text(html, encoding="utf-8")

    s = dataset["summary"]
    print(
        f"Built {HTML_OUT.name} ({len(html):,} bytes): "
        f"{s['totalContributions']:,} contribs, {s['originalReposActive']} orig repos "
        f"({s['forksActive']} forks), {s['totalStars']} stars, {s['devPosts']} DEV posts."
    )


if __name__ == "__main__":
    main()
