import {
  apiBase,
  jsonFetch,
  parseSearchDocuments,
  totalHits,
  ageInDays,
  writeError,
  type JobCard,
  type Site,
} from "../helpers.js"

export interface SearchOpts {
  query?: string
  location?: string
  site: Site
  jobage: number
  page: number
  rows: number
  limit?: number
  format: "json" | "table" | "plain"
}

function buildUrl(opts: SearchOpts): string {
  const params = new URLSearchParams()
  if (opts.query) params.set("query", opts.query)
  if (opts.location) params.set("location", opts.location)
  params.set("rows", String(opts.rows))
  params.set("page", String(opts.page))
  return `${apiBase(opts.site)}?${params.toString()}`
}

function renderTable(cards: JobCard[]): string {
  if (cards.length === 0) return "No results."
  const rows = cards.map((c) => {
    const title = (c.title || "").slice(0, 40).padEnd(40)
    const company = (c.company || "—").slice(0, 26).padEnd(26)
    const loc = (c.location || "—").slice(0, 20).padEnd(20)
    const date = (c.date || "—").slice(0, 10)
    return `${c.id.slice(0, 36).padEnd(36)} ${title} ${company} ${loc} ${date}`
  })
  const header =
    "ID".padEnd(36) + " " + "TITLE".padEnd(40) + " " + "COMPANY".padEnd(26) + " " + "LOCATION".padEnd(20) + " DATE"
  return [header, "-".repeat(header.length), ...rows].join("\n")
}

export async function runSearch(opts: SearchOpts): Promise<number> {
  try {
    const json = await jsonFetch<Parameters<typeof parseSearchDocuments>[0]>(buildUrl(opts))
    let cards = parseSearchDocuments(json, opts.site)

    // The API has no reliable recency param, so filter by publication date client-side.
    if (opts.jobage > 0 && opts.jobage < 9999) {
      cards = cards.filter((c) => {
        const age = ageInDays(c.date)
        return age === null || age <= opts.jobage
      })
    }
    if (opts.limit && opts.limit > 0) cards = cards.slice(0, opts.limit)

    if (opts.format === "table") {
      process.stdout.write(renderTable(cards) + "\n")
    } else if (opts.format === "plain") {
      process.stdout.write(
        cards
          .map(
            (c) =>
              `${c.title}\n  ${c.company || "—"} · ${c.location || "—"} · ${c.date || "—"}\n  id: ${c.id}\n  ${c.url}` +
              (c.preview ? `\n  ${c.preview.slice(0, 200)}` : ""),
          )
          .join("\n\n") + "\n",
      )
    } else {
      process.stdout.write(
        JSON.stringify(
          {
            meta: {
              site: opts.site,
              count: cards.length,
              total_hits: totalHits(json),
              page: opts.page,
            },
            results: cards,
          },
          null,
          2,
        ) + "\n",
      )
    }
    return 0
  } catch (e) {
    writeError(e instanceof Error ? e.message : String(e), "SEARCH_FAILED")
    return 1
  }
}
