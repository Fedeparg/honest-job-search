// Data source: the jobs.ch / jobup.ch public search API. No authentication required.
//   GET https://www.jobs.ch/api/v1/public/search  ->  structured JSON with a
//   `documents` array (one per posting) and `total_hits` / `num_pages` metadata.
// jobs.ch (national, German-first) and jobup.ch (Romandie, French-first) are run by
// the same operator and share this exact API and payload shape; only the host and the
// detail-page URL scheme differ, so a single `--site jobs|jobup` flag covers both.
//
// The search API does not return a full description — only a short `preview`. For the
// full posting we fetch the public detail page and parse its schema.org `JobPosting`
// JSON-LD block (stable, structured markup), shared with the `detail` command.

export type Site = "jobs" | "jobup"

export const HOSTS: Record<Site, string> = {
  jobs: "https://www.jobs.ch",
  jobup: "https://www.jobup.ch",
}

/** Public search endpoint for the given site. */
export function apiBase(site: Site): string {
  return `${HOSTS[site]}/api/v1/public/search`
}

/** Build the English detail-page URL for a job id (UUID). Schemes differ per site. */
export function detailUrl(site: Site, id: string): string {
  return site === "jobup"
    ? `${HOSTS.jobup}/en/jobs/detail/${id}/`
    : `${HOSTS.jobs}/en/vacancies/detail/${id}/`
}

export function writeError(error: string, code: string): void {
  process.stderr.write(JSON.stringify({ error, code }) + "\n")
}

const UA =
  "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 " +
  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

/** Fetch with exponential backoff on 429/5xx. Returns the raw Response. */
async function fetchWithBackoff(url: string, accept: string): Promise<Response> {
  const maxRetries = 6
  let delay = 500
  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    const response = await fetch(url, {
      headers: {
        "User-Agent": UA,
        Accept: accept,
        "Accept-Language": "en,de;q=0.9,fr;q=0.8",
      },
      redirect: "follow",
    })
    if (response.status === 429 || response.status >= 500) {
      if (attempt === maxRetries) {
        throw new Error(`Request failed: ${response.status} ${response.statusText}`)
      }
      const jitter = Math.floor(Math.random() * 500)
      await new Promise((r) => setTimeout(r, delay + jitter))
      delay = Math.min(delay * 2, 8000)
      continue
    }
    return response
  }
  throw new Error("Request failed after max retries")
}

export async function jsonFetch<T>(url: string): Promise<T> {
  const response = await fetchWithBackoff(url, "application/json")
  if (!response.ok) {
    throw new Error(`API request failed: ${response.status} ${response.statusText}`)
  }
  return response.json() as Promise<T>
}

/** Fetch HTML. Returns "" on a 404 so callers can treat "not found" cleanly. */
export async function htmlFetch(url: string): Promise<string> {
  const response = await fetchWithBackoff(
    url,
    "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
  )
  if (response.status === 404) return ""
  if (!response.ok) {
    throw new Error(`Request failed: ${response.status} ${response.statusText}`)
  }
  return response.text()
}

export interface JobCard {
  id: string
  title: string
  company: string | null
  location: string | null
  date: string | null
  url: string
  preview: string | null
}

export interface JobDetail {
  id: string
  title: string
  company: string | null
  location: string | null
  date: string | null
  validThrough: string | null
  employmentType: string | null
  salary: string | null
  skills: string | null
  description: string | null
  url: string
  applyUrl: string | null
}

function decodeHtmlEntities(text: string): string {
  return text
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#0*39;/g, "'")
    .replace(/&apos;/g, "'")
    .replace(/&#x([0-9a-fA-F]+);/g, (_, h) => String.fromCharCode(parseInt(h, 16)))
    .replace(/&#(\d+);/g, (_, code) => String.fromCharCode(parseInt(code, 10)))
    .replace(/&nbsp;/g, " ")
}

/** Strip HTML tags, keeping block-level breaks as newlines. */
function htmlToText(html: string): string {
  const withBreaks = html
    .replace(/<\s*br\s*\/?>/gi, "\n")
    .replace(/<\/(p|li|ul|ol|div|h\d|tr)>/gi, "\n")
  return decodeHtmlEntities(withBreaks.replace(/<[^>]+>/g, " "))
    .replace(/[ \t]+/g, " ")
    .replace(/ *\n */g, "\n")
    .replace(/\n{3,}/g, "\n\n")
    .trim()
}

interface SearchResponse {
  total_hits?: number
  num_pages?: number
  current_page?: number
  documents?: SearchDoc[]
}

interface SearchDoc {
  job_id?: string
  title?: string
  company_name?: string | null
  place?: string | null
  publication_date?: string | null
  preview?: string | null
  _links?: Record<string, { href?: string }>
}

/** Map the raw API response into our JobCard shape. */
export function parseSearchDocuments(json: SearchResponse, site: Site): JobCard[] {
  const docs = json.documents ?? []
  return docs
    .filter((d): d is SearchDoc & { job_id: string } => Boolean(d.job_id))
    .map((d) => {
      const link =
        d._links?.detail_en?.href ??
        d._links?.detail_de?.href ??
        d._links?.detail_fr?.href ??
        detailUrl(site, d.job_id)
      const preview = d.preview ? d.preview.replace(/\s+/g, " ").trim() : null
      return {
        id: d.job_id,
        title: (d.title ?? "").trim() || "(untitled)",
        company: d.company_name?.trim() || null,
        location: d.place?.trim() || null,
        date: d.publication_date ?? null,
        url: link,
        preview: preview || null,
      }
    })
}

export function totalHits(json: SearchResponse): number {
  return typeof json.total_hits === "number" ? json.total_hits : 0
}

/** Number of days between an ISO date and now (floored). */
export function ageInDays(iso: string | null): number | null {
  if (!iso) return null
  const t = Date.parse(iso)
  if (Number.isNaN(t)) return null
  return Math.floor((Date.now() - t) / 86_400_000)
}

// ---- schema.org JobPosting JSON-LD parsing (detail pages) --------------------

function jsonLdBlocks(html: string): unknown[] {
  const blocks: unknown[] = []
  const re = /<script[^>]*type="application\/ld\+json"[^>]*>([\s\S]*?)<\/script>/gi
  let m: RegExpExecArray | null
  while ((m = re.exec(html)) !== null) {
    try {
      blocks.push(JSON.parse(m[1].trim()))
    } catch {
      // ignore malformed blocks
    }
  }
  return blocks
}

function findJobPosting(node: unknown): Record<string, unknown> | null {
  if (Array.isArray(node)) {
    for (const item of node) {
      const found = findJobPosting(item)
      if (found) return found
    }
    return null
  }
  if (node && typeof node === "object") {
    const obj = node as Record<string, unknown>
    const t = obj["@type"]
    if (t === "JobPosting" || (Array.isArray(t) && t.includes("JobPosting"))) return obj
    if (Array.isArray(obj["@graph"])) return findJobPosting(obj["@graph"])
  }
  return null
}

function str(v: unknown): string | null {
  return typeof v === "string" && v.trim() ? v.trim() : null
}

function formatSalary(base: unknown): string | null {
  if (!base || typeof base !== "object") return null
  const b = base as Record<string, unknown>
  const currency = str(b["currency"]) ?? ""
  const value = b["value"]
  if (!value || typeof value !== "object") return null
  const v = value as Record<string, unknown>
  const min = v["minValue"]
  const max = v["maxValue"]
  const single = v["value"]
  const unit = str(v["unitText"])
  const nums = [min, max, single].filter((n) => typeof n === "number") as number[]
  if (nums.length === 0) return null
  const range =
    typeof min === "number" && typeof max === "number" && min !== max
      ? `${min}–${max}`
      : String(nums[0])
  return [currency, range, unit ? `/ ${unit.toLowerCase()}` : ""].filter(Boolean).join(" ").trim()
}

function formatLocation(loc: unknown): string | null {
  const one = (l: Record<string, unknown>): string | null => {
    const addr = l["address"]
    if (!addr || typeof addr !== "object") return null
    const a = addr as Record<string, unknown>
    const parts = [str(a["addressLocality"]), str(a["addressRegion"]), str(a["addressCountry"])]
    const seen = new Set<string>()
    const uniq = parts.filter((p): p is string => Boolean(p) && !seen.has(p!) && seen.add(p!) !== undefined)
    return uniq.length ? uniq.join(", ") : null
  }
  if (Array.isArray(loc)) {
    const all = loc.map((l) => (l && typeof l === "object" ? one(l as Record<string, unknown>) : null)).filter(Boolean)
    return all.length ? [...new Set(all)].join(" · ") : null
  }
  if (loc && typeof loc === "object") return one(loc as Record<string, unknown>)
  return null
}

function orgName(org: unknown): string | null {
  if (Array.isArray(org)) org = org[0]
  if (org && typeof org === "object") return str((org as Record<string, unknown>)["name"])
  return null
}

function skillsText(v: unknown): string | null {
  if (Array.isArray(v)) return v.map((x) => str(x)).filter(Boolean).join(", ") || null
  return str(v)
}

/** Parse a schema.org JobPosting JSON-LD block from a detail page. */
export function parseJobPostingLdJson(
  html: string,
  id: string,
  fallbackUrl: string,
): JobDetail | null {
  const posting = jsonLdBlocks(html).map(findJobPosting).find(Boolean)
  if (!posting) return null
  const rawDesc = str(posting["description"])
  return {
    id,
    title: str(posting["title"]) ?? "(untitled)",
    company: orgName(posting["hiringOrganization"]),
    location: formatLocation(posting["jobLocation"]),
    date: str(posting["datePosted"]),
    validThrough: str(posting["validThrough"]),
    employmentType: skillsText(posting["employmentType"]),
    salary: formatSalary(posting["baseSalary"]),
    skills: skillsText(posting["skills"]),
    description: rawDesc ? htmlToText(rawDesc) : null,
    url: str(posting["url"]) ?? fallbackUrl,
    applyUrl: str(posting["url"]) ?? fallbackUrl,
  }
}
