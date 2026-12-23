import {
  searchUrl,
  htmlFetch,
  parseJobCards,
  parseTotal,
  normalize,
  writeError,
  type JobCard,
} from "../helpers.js"

export interface SearchOpts {
  query?: string
  location?: string
  jobage: number
  page: number
  limit?: number
  format: "json" | "table" | "plain"
}

/** Age in days from a DD/MM/YYYY date string. */
function ageInDays(date: string | null): number | null {
  if (!date) return null
  const m = date.match(/^(\d{2})\/(\d{2})\/(\d{4})$/)
  if (!m) return null
  const t = Date.parse(`${m[3]}-${m[2]}-${m[1]}T00:00:00`)
  if (Number.isNaN(t)) return null
  return Math.floor((Date.now() - t) / 86_400_000)
}

function renderTable(cards: JobCard[]): string {
  if (cards.length === 0) return "No results."
  const rows = cards.map((c) => {
    const title = (c.title || "").slice(0, 40).padEnd(40)
    const company = (c.company || "—").slice(0, 24).padEnd(24)
    const loc = (c.location || "—").slice(0, 18).padEnd(18)
    const date = (c.date || "—").padEnd(10)
    return `${c.id.padEnd(23)} ${title} ${company} ${loc} ${date}`
  })
  const header =
    "ID".padEnd(23) + " " + "TITLE".padEnd(40) + " " + "COMPANY".padEnd(24) + " " + "LOCATION".padEnd(18) + " DATE"
  return [header, "-".repeat(header.length), ...rows].join("\n")
}

export async function runSearch(opts: SearchOpts): Promise<number> {
  try {
    const html = await htmlFetch(searchUrl(opts.query, opts.page))
    let cards = parseJobCards(html)
    const total = parseTotal(html)

    if (opts.location) {
      const needle = normalize(opts.location)
      cards = cards.filter((c) => c.location && normalize(c.location).includes(needle))
    }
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
          .map((c) => {
            const meta = [c.company || "—", c.location || "—", c.workMode, c.date, c.salary]
              .filter(Boolean)
              .join(" · ")
            const skills = c.skills.length ? `\n  skills: ${c.skills.join(", ")}` : ""
            return `${c.title}\n  ${meta}${skills}\n  ${c.url}`
          })
          .join("\n\n") + "\n",
      )
    } else {
      process.stdout.write(
        JSON.stringify(
          { meta: { count: cards.length, total, page: opts.page }, results: cards },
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
