# jobsch-cli

CLI for searching jobs on **jobs.ch** (national, German-first) and **jobup.ch** (Romandie,
French-first) in Switzerland.

**Data source**: the sites' public search API (`/api/v1/public/search`) for listings, plus
schema.org `JobPosting` JSON-LD on the detail pages for full postings.
**Authentication**: None required.
**Dependencies**: None (plain `bun` + `fetch`). `bun install` is optional and only pulls dev type defs.

> **Personal use only.** This uses public endpoints; keep volume low, don't use it for bulk
> data collection, and run it on your own responsibility.

## Installation

```bash
cd .agents/skills/jobsch-search/cli
bun install   # optional — only installs TypeScript dev types
```

The CLI runs without any install because it has zero runtime dependencies.

## Commands

| Command | Description |
|---------|-------------|
| `search` | Search for job listings |
| `detail` | Fetch full detail for a single job listing (by UUID or URL) |

`search` accepts `--format json|table|plain` (default `json`); `detail` accepts `--format json|plain`.
All errors are written to **stderr** as `{ "error": "...", "code": "..." }` with exit code `1`.

## Quick examples

```bash
# Data engineer roles in Zurich, last 14 days
bun run src/cli.ts search -q "data engineer" -l "Zurich" --jobage 14 --format table

# Developer roles in Geneva on the French-speaking board
bun run src/cli.ts search -q "développeur" -l "Genève" --site jobup --format table

# Full detail for one job
bun run src/cli.ts detail 00000000-0000-4000-8000-000000000000 --format plain
```

See `../SKILL.md` for the full flag reference and the personal-use note.

## Search flags

| Flag | Alias | Description |
|------|-------|-------------|
| `--query` | `-q` | Keywords (title / skill / role). Recommended. |
| `--location` | `-l` | Filter by place, e.g. `"Zurich"`, `"Genève"`, `"Basel"`. |
| `--site` | | `jobs` (jobs.ch, default) \| `jobup` (jobup.ch, Romandie). |
| `--jobage` | | Keep only postings from the last N days (client-side). |
| `--page` | | 1-indexed page. Default `1`. |
| `--rows` | | Page size. Default `20`. |
| `--limit` | `-n` | Cap results emitted. |
| `--format` | | `json` \| `table` \| `plain`. |
