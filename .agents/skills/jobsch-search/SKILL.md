---
name: jobsch-search
version: 1.0.0
description: >
  Use this skill whenever the user wants to search for jobs in Switzerland, find Swiss
  job listings, look up a specific Swiss job posting, or asks anything about the Swiss job
  market — even if they don't mention jobs.ch or jobup.ch explicitly. Invoke for open
  positions, vacancies, and hiring across any sector or role in Switzerland (software, data,
  engineering, finance, design, marketing, operations, etc.) or in a specific Swiss city or
  canton. Also trigger for phrases like "find me a job in Zurich", "are there any developer
  jobs in Geneva", or "what jobs are available in Basel". Trigger phrases include: jobs.ch,
  jobup.ch, jobs in switzerland, swiss jobs, job search switzerland, work in switzerland,
  stellenangebote, offene stellen, arbeit schweiz, offres d'emploi suisse, emploi suisse,
  travail en suisse, jobs zurich, jobs geneva, jobs basel, jobs bern, jobs lausanne, jobs
  zug, IT jobs switzerland, data jobs switzerland, developer jobs zurich, engineer jobs
  switzerland, jobs romandie, Stelle finden, Job in der Schweiz.
context: fork
allowed-tools: Bash(bun run .agents/skills/jobsch-search/cli/src/cli.ts *)
---

# jobs.ch / jobup.ch Search Skill

Search live Swiss job listings from **jobs.ch** (national, German-first) and **jobup.ch**
(Romandie, French-first) via their public search API. No authentication needed. The two
sites are run by the same operator and share the exact same API and payload shape, so a
single `--site jobs|jobup` flag switches between them.

> This is a national-portal worked example of the repo's job-portal-skill pattern: a
> structured public JSON API for search, plus schema.org `JobPosting` JSON-LD parsing for
> the full detail. It is self-contained (plain `bun`, **zero runtime dependencies**).

## ⚠️ Personal use only

This uses the sites' public endpoints. **Keep volume low and don't use it for bulk data
collection.** Run it on your own responsibility.

## When to use this skill

- Search for job openings anywhere in Switzerland by keyword, job title, or technology
- Narrow by Swiss city/canton with `--location` (e.g. `"Zurich"`, `"Genève"`, `"Basel"`)
- Choose the German-first national board (`--site jobs`) or the French-speaking Romandie
  board (`--site jobup`)
- Filter by recency with `--jobage`
- Get the full description of a specific job listing

## Commands

### Search job listings

```bash
bun run .agents/skills/jobsch-search/cli/src/cli.ts search [flags]
```

Key flags:
- `--query <text>` / `-q <text>` — keyword search (job title, skill, role). Recommended.
- `--location <text>` / `-l <text>` — filter by place, e.g. `"Zurich"`, `"Genève"`, `"Basel"`, `"Lausanne"`. Verified to filter server-side.
- `--site <name>` — `jobs` (jobs.ch, national/DE — **default**) or `jobup` (jobup.ch, Romandie/FR).
- `--jobage <days>` — keep only postings from the last N days (applied client-side on the publication date). Omit for all.
- `--page <n>` — 1-indexed page. Default `1`.
- `--rows <n>` — page size (results per page). Default `20`.
- `--limit <n>` / `-n <n>` — cap total results emitted (client-side).
- `--format json|table|plain` — default `json`.

### Fetch full job detail

```bash
bun run .agents/skills/jobsch-search/cli/src/cli.ts detail <id|url> [--site jobs|jobup] [--format json|plain]
```

`id` is the job id (a UUID) from `search` results (e.g. `00000000-0000-4000-8000-000000000000`).
You may also pass the full detail URL from a search result (the URL already encodes whether it
is jobs.ch or jobup.ch). Returns the full description, employment type, salary (when published),
posting date, and apply URL — parsed from the page's schema.org `JobPosting` JSON-LD.

## Usage examples

```bash
# Data engineer roles in Zurich, last 14 days
bun run .agents/skills/jobsch-search/cli/src/cli.ts search -q "data engineer" -l "Zurich" --jobage 14 --format table

# Developer roles in Geneva on the French-speaking board
bun run .agents/skills/jobsch-search/cli/src/cli.ts search -q "développeur" -l "Genève" --site jobup --format table

# Full details for a specific job
bun run .agents/skills/jobsch-search/cli/src/cli.ts detail 00000000-0000-4000-8000-000000000000 --format plain

# Detail by full URL (site inferred from the host)
bun run .agents/skills/jobsch-search/cli/src/cli.ts detail "https://www.jobup.ch/en/jobs/detail/<uuid>/" --format json
```

## Output formats

| Format | Best for |
|--------|----------|
| `json` | Default — programmatic use, passing ids to `detail` |
| `table` | Quick human-readable scanning |
| `plain` | Reading a single job's full detail (`detail` command) |

All errors are written to **stderr** as `{ "error": "...", "code": "..." }` and the process exits with code `1`.

## Notes

- Data is from the public `jobs.ch` / `jobup.ch` search API — no credentials required.
- `--jobage` is applied client-side (the API has no reliable recency parameter); it filters
  the fetched page, so combine with `--rows`/`--page` for wider coverage.
- The search API returns only a short `preview`; use `detail` for the full posting text.
- Job ids are UUIDs (e.g. `00000000-0000-4000-8000-000000000000`) — pass them as-is to `detail`.
- The API may rate-limit; the CLI retries 429/5xx with exponential backoff. Keep volume low.
