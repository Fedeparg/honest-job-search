# tecnoempleo-cli

CLI for searching tech/IT jobs on **tecnoempleo.com** (Spain), the main Spanish job board for
software, data, DevOps, cloud and QA roles.

**Data source**: the site's server-rendered listing pages for search, plus schema.org
`JobPosting` JSON-LD on the offer pages for full postings.
**Authentication**: None required.
**Dependencies**: None (plain `bun` + `fetch`). `bun install` is optional and only pulls dev type defs.

> **Personal use only.** This reads public pages; keep volume low, don't use it for bulk data
> collection, and run it on your own responsibility.

## Installation

```bash
cd .agents/skills/tecnoempleo-search/cli
bun install   # optional — only installs TypeScript dev types
```

The CLI runs without any install because it has zero runtime dependencies.

## Commands

| Command | Description |
|---------|-------------|
| `search` | Search for job listings |
| `detail` | Fetch full detail for a single offer (by its full URL) |

`search` accepts `--format json|table|plain` (default `json`); `detail` accepts `--format json|plain`.
All errors are written to **stderr** as `{ "error": "...", "code": "..." }` with exit code `1`.

## Quick examples

```bash
# Python roles in Madrid, last 14 days
bun run src/cli.ts search -q "python" -l "Madrid" --jobage 14 --format table

# Data engineering roles anywhere in Spain
bun run src/cli.ts search -q "data engineer" --format json

# Full detail for one offer (pass the full URL from a search result)
bun run src/cli.ts detail "https://www.tecnoempleo.com/<company>/<tech>/rf-<hash>" --format plain
```

See `../SKILL.md` for the full flag reference and the personal-use note.

## Search flags

| Flag | Alias | Description |
|------|-------|-------------|
| `--query` | `-q` | Keywords (title / skill / technology). Recommended. |
| `--location` | `-l` | Filter by place (client-side, accent-insensitive), e.g. `"Madrid"`, `"Barcelona"`, `"Remoto"`. |
| `--jobage` | | Keep only postings from the last N days (client-side). |
| `--page` | | 1-indexed page. Default `1`. |
| `--limit` | `-n` | Cap results emitted. |
| `--format` | | `json` \| `table` \| `plain`. |
