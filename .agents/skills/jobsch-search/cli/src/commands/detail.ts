import {
  detailUrl,
  htmlFetch,
  parseJobPostingLdJson,
  writeError,
  type Site,
} from "../helpers.js"

export interface DetailOpts {
  id: string
  site: Site
  format: "json" | "plain"
}

/** A jobs.ch/jobup.ch job id is a UUID. Accept a bare UUID or a full detail URL. */
function parse(input: string, defaultSite: Site): { id: string; url: string } | null {
  const uuid = input.match(/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i)
  if (!uuid) return null
  const id = uuid[0]
  // A full detail URL already encodes the host (jobs.ch vs jobup.ch); use it directly.
  if (/^https?:\/\//i.test(input)) return { id, url: input.split("?")[0] }
  return { id, url: detailUrl(defaultSite, id) }
}

export async function runDetail(opts: DetailOpts): Promise<number> {
  const parsed = parse(opts.id, opts.site)
  if (!parsed) {
    writeError(`Could not parse a job id (UUID) from "${opts.id}"`, "BAD_ID")
    return 1
  }
  try {
    const html = await htmlFetch(parsed.url)
    if (!html) {
      writeError("Job not found", "NOT_FOUND")
      return 1
    }
    const job = parseJobPostingLdJson(html, parsed.id, parsed.url)
    if (!job) {
      writeError("Could not parse job detail (no JobPosting data on page)", "PARSE_FAILED")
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
