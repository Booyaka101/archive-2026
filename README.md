# Booyaka101 2026 Archive

A single-file, zero-CDN interactive archive of my 2026 shipping year across GitHub and DEV.

Built for the [DEV New Year Challenge: Build Your 2026 Archive](https://dev.to/challenges/new-year-2026-12-30).

## What it captures

- **GitHub activity (`Booyaka101`):** 3,910 contributions across 211 active days, a 128-day streak (July 16 to November 20), and the peak day on December 22 (172 contributions).
- **Repository ledger:** 81 original public repositories active in 2026 (76 created in 2026) kept separate from 32 upstream forks so fork noise never inflates shipping counts.
- **Language mix:** Python (27), JavaScript (18), TypeScript (12), Rust (10), Lua (7), HTML (3), Go (2), C# (1), Java (1).
- **Writing ledger:** All 33 published DEV posts (`@booyaka101`), filterable across challenge entries, data audits, and deep dives.
- **Monthly chapters & breakout arc:** From zero contributions in January to the four-month quiet stretch on `hass-breakage-radar` and the December jump past 50 stars (79 as of December 31).

## Rebuild from live data

Requires Python 3.10+ and an authenticated `gh` CLI (plus outbound HTTPS to `dev.to/api/articles`).

```bash
python build.py
```

To rebuild from cached JSON files in `data/raw/` without making network calls:

```bash
python build.py --offline
```

Output:
- `data/archive-2026.json`: normalized dataset (contributions, monthly rollups, repos, posts, milestones).
- `index.html`: standalone static site with all CSS, JS, SVG charts, and JSON data inlined. Zero external fonts, scripts, or runtime API calls.

## Google Gemma 4 enrichment (local, Hong Kong friendly)

The consumer Gemini API (`ai.google.dev`) is region-restricted in Hong Kong, so this archive runs Google's open-weight **Gemma 4 (`gemma4:26b`)** locally via Ollama at build time instead of calling a cloud API at runtime.

```bash
python enrich_gemma.py --model gemma4:26b
python build.py --offline
```

`enrich_gemma.py` uses structured JSON schema output (`format`) to classify all 81 original public repos into 6 engineering themes, synthesize grounded patterns and blind spots, and annotate each month. Output is stored in `data/gemma4-insights.json` along with model digest, Ollama version, token counts, elapsed time, and validation telemetry (`droppedUnknownNames`, `stillMissing`).

## Keyboard shortcuts

- `1` to `5`: switch views (`Overview`, `Timeline`, `Repositories`, `Writing`, `Gemma 4`)
- `/`: focus the search filter in `Repositories` or `Writing`
- `t`: toggle Light / Dark theme
- `?`: open shortcuts dialog
- `Esc`: close an open dialog

## License

MIT. Copyright (c) 2026 Christo Bosch (`Booyaka101`, `cbosch101@gmail.com`).
