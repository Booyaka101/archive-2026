#!/usr/bin/env python3
"""Enrich data/archive-2026.json using Google Gemma 4 locally via Ollama.

Designed for environments where the consumer Gemini API (ai.google.dev) is
region-restricted (such as Hong Kong). Uses Ollama's structured JSON schema
output with Gemma 4 (default: gemma4:26b) to:
  1. Classify every original public 2026 repository into one of 6 fixed
     engineering themes with a grounded audience tag and one-line note.
  2. Synthesize grounded retrospective patterns, pivots, and blind spots
     strictly from the verified GitHub and DEV archive dataset.

Writes data/gemma4-insights.json and records exact model digest, runtime,
token counts, and deterministic validation results (missing/extra repo names).
"""

from __future__ import annotations

import argparse
import collections
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data" / "archive-2026.json"
OUT_PATH = ROOT / "data" / "gemma4-insights.json"

OLLAMA_URL = "http://127.0.0.1:11434"

THEMES = [
    "Security & Supply Chain",
    "AI & Agent Tooling",
    "Home & Self-Hosted Infra",
    "Media, Audio & 3D Tools",
    "Game Mods & Addons",
    "Dev Tooling & Apps",
]

THEME_DESCS = {
    "Security & Supply Chain": "Package auditing, provenance, secret linting, CI/GitHub Actions guards, dependency risk gates.",
    "AI & Agent Tooling": "LLM loops, MCP tooling, ComfyUI/VLM quality gates, agent conformance, research daemons.",
    "Home & Self-Hosted Infra": "Home Assistant, Frigate NVR, Immich, self-hosted operational apps and storage utilities.",
    "Media, Audio & 3D Tools": "Audio restoration, ebook/audiobook alignment, G-code/3D printing, image/video/vector processing.",
    "Game Mods & Addons": "WoW Ascension Lua addons, RimWorld tools, Palworld schemas, Football Manager modding.",
    "Dev Tooling & Apps": "Editor plugins, cache managers, standalone CLIs, static sites, migrations, and general software.",
}


def ollama_get(path: str) -> dict:
    with urllib.request.urlopen(f"{OLLAMA_URL}{path}", timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def ollama_chat(model: str, system: str, prompt: str, schema: dict, num_predict: int = 4096) -> tuple[dict, dict]:
    payload = {
        "model": model,
        "stream": False,
        "think": False,
        "messages": [
            {"role": "system", "content": system},
            {"role": "user", "content": prompt},
        ],
        "format": schema,
        "options": {
            "temperature": 0.15,
            "num_predict": num_predict,
        },
    }
    req = urllib.request.Request(
        f"{OLLAMA_URL}/api/chat",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    t0 = time.monotonic()
    with urllib.request.urlopen(req, timeout=300) as resp:
        res = json.loads(resp.read().decode("utf-8"))
    elapsed = time.monotonic() - t0
    content = res["message"]["content"]
    parsed = json.loads(content)
    stats = {
        "elapsedSeconds": round(elapsed, 2),
        "promptTokens": res.get("prompt_eval_count", 0),
        "evalTokens": res.get("eval_count", 0),
    }
    return parsed, stats


def classify_batch(model: str, batch: list[dict]) -> tuple[list[dict], dict]:
    repo_lines = []
    for r in batch:
        desc = (r.get("description") or "No description").replace("\n", " ")[:220]
        topics = ", ".join(r.get("topics") or [])[:120]
        repo_lines.append(
            f"- {r['name']} | lang={r['language']} | stars={r['stars']} | created={r['created']}"
            + (f" | topics=[{topics}]" if topics else "")
            + f" | desc={desc}"
        )

    schema = {
        "type": "object",
        "properties": {
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "name": {"type": "string"},
                        "theme": {"type": "string", "enum": THEMES},
                        "summary": {"type": "string"},
                    },
                    "required": ["name", "theme", "summary"],
                },
            }
        },
        "required": ["items"],
    }

    theme_guide = "\n".join(f"- {k}: {v}" for k, v in THEME_DESCS.items())
    system = (
        "You classify software repositories strictly using the provided metadata. "
        "Do not invent facts or repo names. Never use em dashes. Use plain, concise, factual wording. "
        "Return every input repository exactly once with its exact original name."
    )
    prompt = (
        f"Classify each of these {len(batch)} repositories into exactly ONE theme from:\n"
        f"{theme_guide}\n\n"
        "For `summary`, write one crisp factual clause (max 14 words) explaining what the repo actually does, "
        "grounded only in its name, language, topics, and description. If description is empty, say what can be inferred safely from its name/language only.\n\n"
        "Repositories:\n" + "\n".join(repo_lines)
    )
    parsed, stats = ollama_chat(model, system, prompt, schema, num_predict=4096)
    return parsed["items"], stats


def synthesize_insights(model: str, dataset: dict, theme_counts: list[dict], classified: dict[str, dict]) -> tuple[dict, dict]:
    s = dataset["summary"]
    top_repos = [
        f"{r['name']} ({r['stars']}*, {r['language']}, {classified.get(r['name'], {}).get('theme', 'Other')}): {(r['description'] or '')[:120]}"
        for r in [x for x in dataset["repos"] if not x["isFork"]][:18]
    ]
    monthly = [
        f"{ch['month']}: {ch['contributions']} contribs, {ch['newOriginalRepos']} new orig repos, {ch['posts']} DEV posts ({ch['title']})"
        for ch in dataset["chapters"]
    ]
    posts = [
        f"{a['published']} [{a['reactions']}r/{a['comments']}c"
        + (f", {a['challenge']}" if a["challenge"] else "")
        + f"]: {a['title']}"
        for a in dataset["articles"]
    ]

    schema = {
        "type": "object",
        "properties": {
            "headline": {"type": "string"},
            "patterns": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "title": {"type": "string"},
                        "observation": {"type": "string"},
                        "evidence": {"type": "string"},
                    },
                    "required": ["title", "observation", "evidence"],
                },
            },
            "blindSpots": {
                "type": "array",
                "items": {"type": "string"},
            },
            "monthNotes": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "month": {"type": "string"},
                        "note": {"type": "string"},
                    },
                    "required": ["month", "note"],
                },
            },
        },
        "required": ["headline", "patterns", "blindSpots", "monthNotes"],
    }

    system = (
        "You are a blunt senior software engineer summarizing a developer's 2026 archive strictly from verified data. "
        "No hype, no AI clichés, no em dashes. Every observation must cite real repo names, dates, or counts from the input. "
        "Never invent facts or personal life details."
    )
    peak_month = max(dataset["chapters"], key=lambda ch: ch["contributions"])
    q1_contribs = sum(ch["contributions"] for ch in dataset["chapters"][:3])
    br_share = round((dataset["breakageRadarStars"][-1]["total"] / max(s["totalStars"], 1)) * 100, 1)

    prompt = (
        f"Summarize Booyaka101's 2026 shipping archive.\n\n"
        f"Summary counts: {s['totalContributions']} contributions ({s['commits']} commits, {s['pullRequests']} PRs, "
        f"{s['issues']} issues, {s['reviews']} PR reviews), {s['activeDays']}/{s['totalDays']} active days, "
        f"Q1 (Jan-Mar) total: {q1_contribs} contributions, "
        f"peak month: {peak_month['month']} ({peak_month['contributions']} contribs), "
        f"longest streak {s['longestStreak']} days ({s['streakStart']} to {s['streakEnd']}), "
        f"peak day {s['peakDate']} ({s['peakCount']} contribs), "
        f"{s['originalReposActive']} original public repos active ({s['originalReposCreated']} created in 2026), "
        f"{s['forksActive']} upstream forks separate, {s['totalStars']} stars total "
        f"(hass-breakage-radar holds {br_share}% of all stars), "
        f"{s['devPosts']} DEV posts ({s['devReactions']} reactions, {s['devComments']} comments).\n\n"
        f"Languages (original repos): {json.dumps(dataset['languages'])}\n"
        f"Theme counts from classification pass: {json.dumps(theme_counts)}\n"
        f"hass-breakage-radar monthly star totals: {json.dumps(dataset['breakageRadarStars'])}\n\n"
        "Monthly rollup:\n" + "\n".join(monthly) + "\n\n"
        "Top original repos:\n" + "\n".join(top_repos) + "\n\n"
        "All 33 DEV posts:\n" + "\n".join(posts) + "\n\n"
        "Rules: Respect the exact peak month and Q1 total above. Do not claim 0 where count is 1 or 2. "
        "Only cite hass-breakage-radar star totals for hass-breakage-radar (not all repos).\n"
        "Produce:\n"
        "- `headline`: one crisp sentence (max 16 words) capturing the real shape of 2026.\n"
        "- `patterns`: exactly 4 concrete engineering patterns visible in the data (each with short `title`, 1-2 sentence `observation`, and specific `evidence` naming accurately matching repos/counts).\n"
        "- `blindSpots`: exactly 3 honest weaknesses or trade-offs visible in the data.\n"
        "- `monthNotes`: 12 entries (2026-01 through 2026-12), each a sharp 1-sentence grounded annotation (max 18 words)."
    )
    return ollama_chat(model, system, prompt, schema, num_predict=3072)


def main() -> None:
    parser = argparse.ArgumentParser(description="Enrich archive-2026.json with local Google Gemma 4.")
    parser.add_argument("--model", default="gemma4:26b", help="Ollama Gemma 4 model tag.")
    parser.add_argument("--batch-size", type=int, default=27, help="Repos per classification request.")
    args = parser.parse_args()

    dataset = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    orig_repos = [r for r in dataset["repos"] if not r["isFork"]]
    expected_names = {r["name"] for r in orig_repos}

    ver = ollama_get("/api/version").get("version", "unknown")
    tags = ollama_get("/api/tags").get("models", [])
    model_info = next((m for m in tags if m["name"] == args.model), None)
    if not model_info:
        raise SystemExit(f"Model {args.model!r} not found in Ollama.")

    total_elapsed = 0.0
    total_prompt_tok = 0
    total_eval_tok = 0
    classified: dict[str, dict] = {}
    hallucinated_names: list[str] = []
    batches_run = 0

    for i in range(0, len(orig_repos), args.batch_size):
        batch = orig_repos[i : i + args.batch_size]
        batches_run += 1
        print(f"Classifying batch {batches_run} ({len(batch)} repos) with {args.model}...")
        items, stats = classify_batch(args.model, batch)
        total_elapsed += stats["elapsedSeconds"]
        total_prompt_tok += stats["promptTokens"]
        total_eval_tok += stats["evalTokens"]
        print(f"  done in {stats['elapsedSeconds']}s ({stats['promptTokens']} in / {stats['evalTokens']} out tokens)")
        batch_names = {r["name"] for r in batch}
        for item in items:
            nm = item["name"].strip()
            if nm not in expected_names:
                hallucinated_names.append(nm)
                continue
            if nm in batch_names and nm not in classified:
                classified[nm] = {
                    "theme": item["theme"],
                    "summary": item["summary"].replace("\u2014", ", ").strip(),
                }

    # Retry any missed repos once so coverage is deterministically 100%.
    missing = [r for r in orig_repos if r["name"] not in classified]
    retried_count = len(missing)
    if missing:
        print(f"Retrying {len(missing)} missed repos: {[r['name'] for r in missing]}")
        items, stats = classify_batch(args.model, missing)
        batches_run += 1
        total_elapsed += stats["elapsedSeconds"]
        total_prompt_tok += stats["promptTokens"]
        total_eval_tok += stats["evalTokens"]
        for item in items:
            nm = item["name"].strip()
            if nm in expected_names and nm not in classified:
                classified[nm] = {
                    "theme": item["theme"],
                    "summary": item["summary"].replace("\u2014", ", ").strip(),
                }

    still_missing = sorted(expected_names - set(classified.keys()))

    counts = collections.Counter(v["theme"] for v in classified.values())
    theme_summary = [
        {"name": t, "count": counts.get(t, 0), "description": THEME_DESCS[t]}
        for t in sorted(THEMES, key=lambda t: (-counts.get(t, 0), t))
    ]

    print(f"Synthesizing 2026 retrospective insights with {args.model}...")
    insights, ins_stats = synthesize_insights(args.model, dataset, theme_summary, classified)
    total_elapsed += ins_stats["elapsedSeconds"]
    total_prompt_tok += ins_stats["promptTokens"]
    total_eval_tok += ins_stats["evalTokens"]
    print(f"  done in {ins_stats['elapsedSeconds']}s ({ins_stats['promptTokens']} in / {ins_stats['evalTokens']} out tokens)")

    # Strip any accidental em dashes inside generated prose fields.
    def strip_em(s: str) -> str:
        return s.replace("\u2014", ", ").replace(" ,", ",").strip()

    out = {
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%d"),
        "provider": "Google Gemma 4 (local via Ollama)",
        "model": args.model,
        "modelDigest": model_info["digest"][:16],
        "parameterSize": model_info.get("details", {}).get("parameter_size", ""),
        "quantization": model_info.get("details", {}).get("quantization_level", ""),
        "ollamaVersion": ver,
        "reasonLocal": "Consumer Gemini API (ai.google.dev) is region-restricted in Hong Kong, so inference ran locally on RTX 4090.",
        "telemetry": {
            "requests": batches_run + 1,
            "elapsedSeconds": round(total_elapsed, 2),
            "promptTokens": total_prompt_tok,
            "evalTokens": total_eval_tok,
            "reposExpected": len(expected_names),
            "reposClassified": len(classified),
            "retriedCount": retried_count,
            "droppedUnknownNames": hallucinated_names,
            "stillMissing": still_missing,
        },
        "themes": theme_summary,
        "repoClassifications": dict(sorted(classified.items())),
        "headline": strip_em(insights["headline"]),
        "patterns": [
            {
                "title": strip_em(p["title"]),
                "observation": strip_em(p["observation"]),
                "evidence": strip_em(p["evidence"]),
            }
            for p in insights["patterns"]
        ],
        "blindSpots": [strip_em(b) for b in insights["blindSpots"]],
        "monthNotes": {
            m["month"]: strip_em(m["note"])
            for m in insights["monthNotes"]
            if m.get("month", "").startswith("2026-")
        },
    }

    OUT_PATH.write_text(json.dumps(out, indent=2, ensure_ascii=False), encoding="utf-8")
    print(
        f"Wrote {OUT_PATH.name}: {len(classified)}/{len(expected_names)} repos classified, "
        f"{len(hallucinated_names)} unknown dropped, {round(total_elapsed, 1)}s total, "
        f"{total_prompt_tok} prompt + {total_eval_tok} eval tokens."
    )


if __name__ == "__main__":
    main()
