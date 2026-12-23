---
name: tecnoempleo-search
version: 1.0.0
description: >
  Use this skill whenever the user wants to search for tech/IT jobs in Spain, find Spanish
  IT job listings, look up a specific Spanish job posting, or asks about the Spanish tech job
  market — even if they don't mention tecnoempleo.com explicitly. Invoke for open positions,
  vacancies, and hiring in Spain for software, data, DevOps, cloud, QA, and other IT roles,
  or in a specific Spanish city or region. Also trigger for phrases like "find me a developer
  job in Madrid", "are there any data jobs in Barcelona", or "trabajo de programador en
  España". Trigger phrases include: tecnoempleo, empleo IT España, trabajo informática España,
  ofertas de trabajo España, buscar trabajo España, jobs in spain, tech jobs spain, IT jobs
  spain, developer jobs madrid, data jobs barcelona, programador, desarrollador, ingeniero de
  software, DevOps, teletrabajo, trabajo remoto España, empleo tecnológico, jobs valencia,
  jobs sevilla, jobs bilbao, jobs málaga, python jobs spain, java developer españa.
context: fork
allowed-tools: Bash(bun run .agents/skills/tecnoempleo-search/cli/src/cli.ts *)
---

# Tecnoempleo Search Skill

Search live Spanish tech/IT job listings from **tecnoempleo.com**, the main Spanish job board
for software, data, DevOps, cloud, QA and related IT roles. No authentication needed.

> This is a national-portal worked example of the repo's job-portal-skill pattern: a
> server-rendered listing parsed into cards for search, plus the detail page's HTML microdata
> merged with its schema.org `JobPosting` JSON-LD for the full detail. It is self-contained (plain `bun`, **zero runtime dependencies**).

## ⚠️ Personal use only

This reads the site's public pages. **Keep volume low and don't use it for bulk data
collection.** Run it on your own responsibility.

## When to use this skill

- Search for tech/IT job openings anywhere in Spain by keyword, job title, or technology
- Narrow by Spanish city/region with `--location` (e.g. `"Madrid"`, `"Barcelona"`, `"Remoto"`)
- Filter by recency with `--jobage`
- Get the full description of a specific job listing (salary and skills included when published)

> **Scope note**: Tecnoempleo is tech/IT-focused. For non-tech Spanish roles, or for the
> general Spanish market, use `linkedin-search` with `-l "Madrid, Spain"` (or the relevant city).

## Commands

### Search job listings

```bash
bun run .agents/skills/tecnoempleo-search/cli/src/cli.ts search [flags]
```

Key flags:
- `--query <text>` / `-q <text>` — keyword search (job title, skill, technology). Recommended.
- `--location <text>` / `-l <text>` — filter by place, applied client-side and accent-insensitively (e.g. `"Madrid"`, `"Barcelona"`, `"Valencia"`, `"Remoto"`).
- `--jobage <days>` — keep only postings from the last N days (client-side, on the posting date). Omit for all.
- `--page <n>` — 1-indexed page. Default `1`.
- `--limit <n>` / `-n <n>` — cap total results emitted (client-side).
- `--format json|table|plain` — default `json`.

### Fetch full job detail

```bash
bun run .agents/skills/tecnoempleo-search/cli/src/cli.ts detail <offer-url> [--format json|plain]
```

Pass the **full offer URL** from a search result's `url` field
(e.g. `https://www.tecnoempleo.com/<company>/<tech>/rf-<hash>`). A bare `rf-<hash>` cannot be
resolved to the detail page, so the CLI asks for the full URL. Returns the full description,
employment type, salary (when published), experience, posting date, and required skills. The
description and location come from the page's HTML (the JSON-LD copy loses punctuation, and some
offers, often big companies that redirect to their own site, have no JSON-LD at all); the other
fields prefer the schema.org `JobPosting` JSON-LD when present.

## Usage examples

```bash
# Python roles in Madrid, last 14 days
bun run .agents/skills/tecnoempleo-search/cli/src/cli.ts search -q "python" -l "Madrid" --jobage 14 --format table

# Data engineering roles anywhere in Spain
bun run .agents/skills/tecnoempleo-search/cli/src/cli.ts search -q "data engineer" --format json

# Full details for a specific offer
bun run .agents/skills/tecnoempleo-search/cli/src/cli.ts detail "https://www.tecnoempleo.com/<company>/<tech>/rf-<hash>" --format plain
```

## Output formats

| Format | Best for |
|--------|----------|
| `json` | Default — programmatic use, passing the `url` to `detail` |
| `table` | Quick human-readable scanning |
| `plain` | Reading a single job's full detail (`detail` command) |

All errors are written to **stderr** as `{ "error": "...", "code": "..." }` and the process exits with code `1`.

## Notes

- Data is from the public `tecnoempleo.com` listing and offer pages — no credentials required.
- Listings are server-rendered; ~30 cards per page. Use `--page` to paginate.
- `--location` and `--jobage` are applied client-side on the fetched page (no reliable server
  params), so combine with `--page` for wider coverage.
- Job ids are `rf-<hash>` refs; the full offer `url` (not the bare ref) is what `detail` needs.
- The site may rate-limit; the CLI retries 429/5xx with exponential backoff. Keep volume low.
