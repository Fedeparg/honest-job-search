#!/usr/bin/env bun
// Self-contained CLI for searching jobs on jobs.ch / jobup.ch (Switzerland) via their
// public search API. No CLI framework and zero runtime dependencies, so it runs anywhere
// `bun` is available with no install beyond the repo clone.
//
// Personal use only. This reads the sites' public endpoints; keep volume low and do not
// use it for bulk data collection. Run it on your own responsibility.

import { runSearch, type SearchOpts } from "./commands/search.js"
import { runDetail, type DetailOpts } from "./commands/detail.js"
import type { Site } from "./helpers.js"

interface Flags {
  _: string[]
  [k: string]: string | boolean | string[]
}

function parseFlags(argv: string[]): Flags {
  const flags: Flags = { _: [] }
  const alias: Record<string, string> = { q: "query", l: "location", n: "limit" }
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i]
    if (a.startsWith("-")) {
      const key = alias[a.replace(/^-+/, "")] ?? a.replace(/^-+/, "")
      const next = argv[i + 1]
      if (next === undefined || next.startsWith("-")) {
        flags[key] = true
      } else {
        flags[key] = next
        i++
      }
    } else {
      ;(flags._ as string[]).push(a)
    }
  }
  return flags
}

function toSite(v: unknown): Site {
  return v === "jobup" ? "jobup" : "jobs"
}

const HELP = `jobsch-cli — search jobs on jobs.ch / jobup.ch (Switzerland)

USAGE
  bun run src/cli.ts search [flags]
  bun run src/cli.ts detail <id|url> [--site jobs|jobup] [--format json|plain]

SEARCH FLAGS
  --query, -q <text>      Keywords (job title, skill, or role). Recommended.
  --location, -l <text>   Filter by place, e.g. "Zurich", "Genève", "Basel", "Lausanne".
  --site <name>           jobs (jobs.ch, national/DE — default) | jobup (jobup.ch, Romandie/FR).
  --jobage <days>         Keep only postings from the last N days (client-side). Default: all.
  --page <n>              1-indexed page. Default 1.
  --rows <n>              Page size (results per page). Default 20.
  --limit, -n <n>         Cap results emitted (client-side).
  --format <fmt>          json (default) | table | plain.

EXAMPLES
  bun run src/cli.ts search -q "data engineer" -l "Zurich" --jobage 14 --format table
  bun run src/cli.ts search -q "développeur" -l "Genève" --site jobup --format table
  bun run src/cli.ts detail 00000000-0000-4000-8000-000000000000 --format plain

Personal use only — public endpoints; keep volume low.
`

async function main(): Promise<number> {
  const argv = process.argv.slice(2)
  const flags = parseFlags(argv)
  const cmd = (flags._ as string[])[0]

  if (!cmd || flags.help || flags.h) {
    process.stdout.write(HELP)
    return cmd ? 0 : 1
  }

  if (cmd === "search") {
    const fmt = (flags.format as string) || "json"
    const opts: SearchOpts = {
      query: typeof flags.query === "string" ? flags.query : undefined,
      location: typeof flags.location === "string" ? flags.location : undefined,
      site: toSite(flags.site),
      jobage: flags.jobage ? parseInt(flags.jobage as string, 10) : 9999,
      page: flags.page ? Math.max(1, parseInt(flags.page as string, 10)) : 1,
      rows: flags.rows ? Math.max(1, parseInt(flags.rows as string, 10)) : 20,
      limit: flags.limit ? parseInt(flags.limit as string, 10) : undefined,
      format: (["json", "table", "plain"].includes(fmt) ? fmt : "json") as SearchOpts["format"],
    }
    return runSearch(opts)
  }

  if (cmd === "detail") {
    const id = (flags._ as string[])[1]
    if (!id) {
      process.stderr.write(JSON.stringify({ error: "detail requires an <id|url>", code: "NO_ID" }) + "\n")
      return 1
    }
    const fmt = (flags.format as string) || "json"
    const opts: DetailOpts = {
      id,
      site: toSite(flags.site),
      format: (fmt === "plain" ? "plain" : "json") as DetailOpts["format"],
    }
    return runDetail(opts)
  }

  process.stderr.write(JSON.stringify({ error: `Unknown command "${cmd}"`, code: "BAD_CMD" }) + "\n")
  return 1
}

main().then((code) => process.exit(code))
