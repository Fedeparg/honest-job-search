#!/usr/bin/env bun
// Self-contained CLI for searching jobs on tecnoempleo.com (Spain, tech/IT job board).
// No CLI framework and zero runtime dependencies, so it runs anywhere `bun` is available
// with no install beyond the repo clone.
//
// Personal use only. This reads the site's public pages; keep volume low and do not use it
// for bulk data collection. Run it on your own responsibility.

import { runSearch, type SearchOpts } from "./commands/search.js"
import { runDetail, type DetailOpts } from "./commands/detail.js"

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

const HELP = `tecnoempleo-cli — search tech/IT jobs on tecnoempleo.com (Spain)

USAGE
  bun run src/cli.ts search [flags]
  bun run src/cli.ts detail <offer-url> [--format json|plain]

SEARCH FLAGS
  --query, -q <text>      Keywords (job title, skill, technology). Recommended.
  --location, -l <text>   Filter by place (client-side), e.g. "Madrid", "Barcelona", "Remoto".
  --jobage <days>         Keep only postings from the last N days (client-side). Default: all.
  --page <n>              1-indexed page. Default 1.
  --limit, -n <n>         Cap results emitted (client-side).
  --format <fmt>          json (default) | table | plain.

DETAIL
  Pass the full offer URL from a search result's "url" field, e.g.
  bun run src/cli.ts detail "https://www.tecnoempleo.com/<company>/<tech>/rf-<hash>" --format plain

EXAMPLES
  bun run src/cli.ts search -q "python" -l "Madrid" --jobage 14 --format table
  bun run src/cli.ts search -q "data engineer" --format json

Personal use only — public pages; keep volume low.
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
      jobage: flags.jobage ? parseInt(flags.jobage as string, 10) : 9999,
      page: flags.page ? Math.max(1, parseInt(flags.page as string, 10)) : 1,
      limit: flags.limit ? parseInt(flags.limit as string, 10) : undefined,
      format: (["json", "table", "plain"].includes(fmt) ? fmt : "json") as SearchOpts["format"],
    }
    return runSearch(opts)
  }

  if (cmd === "detail") {
    const id = (flags._ as string[])[1]
    if (!id) {
      process.stderr.write(JSON.stringify({ error: "detail requires an <offer-url>", code: "NO_URL" }) + "\n")
      return 1
    }
    const fmt = (flags.format as string) || "json"
    const opts: DetailOpts = {
      id,
      format: (fmt === "plain" ? "plain" : "json") as DetailOpts["format"],
    }
    return runDetail(opts)
  }

  process.stderr.write(JSON.stringify({ error: `Unknown command "${cmd}"`, code: "BAD_CMD" }) + "\n")
  return 1
}

main().then((code) => process.exit(code))
