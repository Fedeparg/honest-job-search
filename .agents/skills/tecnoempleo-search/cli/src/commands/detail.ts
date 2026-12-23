import { BASE_URL, htmlFetch, parseJobDetailHtml, parseJobPostingLdJson, writeError } from "../helpers.js"
import type { JobDetail } from "../helpers.js"

export interface DetailOpts {
  id: string
  format: "json" | "plain"
}

/**
 * A Tecnoempleo detail page lives at a full slug URL ending in `rf-<hash>`
 * (e.g. https://www.tecnoempleo.com/<company>/<tech>/rf-<hash>). The bare ref
 * cannot be resolved to that slug, so `detail` needs the full URL from a search
 * result's `url` field.
 */
function resolve(input: string): { id: string; url: string } | null {
  const ref = input.match(/rf-[0-9a-f]{8,}/i)
  if (!ref) return null
  if (/^https?:\/\/[^/]*tecnoempleo\.com\//i.test(input)) {
    return { id: ref[0], url: input.split(/[?#]/)[0] }
  }
  return null
}

/**
 * Combine the JSON-LD and HTML parses. The HTML description keeps the punctuation and
 * line breaks the JSON-LD copy loses, and the HTML location says "100% En remoto" where
 * the JSON-LD only gives the company's city, so those two come from HTML; the rest prefers
 * JSON-LD (normalised salary, validThrough) and falls back to HTML.
 */
function merge(ld: JobDetail | null, page: JobDetail | null): JobDetail | null {
  if (!ld || !page) return ld ?? page
  const out = { ...page }
  for (const key of Object.keys(ld) as (keyof JobDetail)[]) {
    if (key === "description" || key === "location") continue
    if (ld[key] !== null) (out as Record<string, unknown>)[key] = ld[key]
  }
  out.description = page.description ?? ld.description
  out.location = page.location ?? ld.location
  return out
}

export async function runDetail(opts: DetailOpts): Promise<number> {
  const resolved = resolve(opts.id)
  if (!resolved) {
    writeError(
      `detail needs a full Tecnoempleo offer URL (from a search result's "url"), e.g. ` +
        `"${BASE_URL}/<company>/<tech>/rf-<hash>". Got: "${opts.id}"`,
      "BAD_URL",
    )
    return 1
  }
  try {
    const html = await htmlFetch(resolved.url)
    if (!html) {
      writeError("Job not found", "NOT_FOUND")
      return 1
    }
    const job = merge(
      parseJobPostingLdJson(html, resolved.id, resolved.url),
      parseJobDetailHtml(html, resolved.id, resolved.url),
    )
    if (!job) {
      writeError("Could not parse job detail (no JobPosting data or description on page)", "PARSE_FAILED")
      return 1
    }

    if (opts.format === "plain") {
      const lines = [
        job.title,
        `${job.company || "—"} · ${job.location || "—"}`,
        "",
        job.date ? `Posted: ${job.date}` : "",
        job.validThrough ? `Apply by: ${job.validThrough}` : "",
        job.employmentType ? `Employment: ${job.employmentType}` : "",
        job.salary ? `Salary: ${job.salary}` : "",
        job.experience ? `Experience: ${job.experience}` : "",
        job.skills ? `Skills: ${job.skills}` : "",
        "",
        job.description || "(no description)",
        "",
        `URL: ${job.url}`,
      ].filter((l) => l !== "")
      process.stdout.write(lines.join("\n") + "\n")
    } else {
      process.stdout.write(JSON.stringify(job, null, 2) + "\n")
    }
    return 0
  } catch (e) {
    writeError(e instanceof Error ? e.message : String(e), "DETAIL_FAILED")
    return 1
  }
}
