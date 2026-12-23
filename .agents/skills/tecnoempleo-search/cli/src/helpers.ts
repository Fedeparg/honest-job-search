// Data source: tecnoempleo.com (Spain), a server-rendered tech/IT job board. No auth needed.
//   Search:  GET https://www.tecnoempleo.com/ofertas-trabajo/?te=<query>&pagina=<n>
//            -> an HTML list of job cards (parsed with regex; the markup is shallow and stable).
//   Detail:  the individual offer page carries the posting as HTML microdata (h1 itemprop="title",
//            div itemprop="description", a label/value sidebar), and most pages also embed a
//            schema.org `JobPosting` JSON-LD block. Some pages (often big companies whose offers
//            redirect to their own site) have no JSON-LD at all, so `detail` parses both and
//            merges them: the JSON-LD description has its punctuation stripped ("6-8 años"
//            becomes "68 años"), so the HTML description and location win when present.
// Location is not a reliable query param, so it is applied client-side against the parsed
// card location.

export const BASE_URL = "https://www.tecnoempleo.com"

export function searchUrl(query: string | undefined, page: number): string {
  const params = new URLSearchParams()
  if (query) params.set("te", query)
  if (page > 1) params.set("pagina", String(page))
  const qs = params.toString()
  return `${BASE_URL}/ofertas-trabajo/${qs ? `?${qs}` : ""}`
}

export function writeError(error: string, code: string): void {
  process.stderr.write(JSON.stringify({ error, code }) + "\n")
}

const UA =
  "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 " +
  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

/** Fetch HTML with exponential backoff on 429/5xx. Returns "" on a 404. */
export async function htmlFetch(url: string): Promise<string> {
  const maxRetries = 6
  let delay = 500
  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    const response = await fetch(url, {
      headers: {
        "User-Agent": UA,
        Accept: "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "es,en;q=0.9",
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
    if (response.status === 404) return ""
    if (!response.ok) {
      throw new Error(`Request failed: ${response.status} ${response.statusText}`)
    }
    return response.text()
  }
  throw new Error("Request failed after max retries")
}

export interface JobCard {
  id: string
  title: string
  company: string | null
  location: string | null
  workMode: string | null
  date: string | null
  salary: string | null
  skills: string[]
  url: string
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
  experience: string | null
  description: string | null
  url: string
}

function decodeHtmlEntities(text: string): string {
  return text
    .replace(/&amp;/g, "&")
    .replace(/&lt;/g, "<")
    .replace(/&gt;/g, ">")
    .replace(/&quot;/g, '"')
    .replace(/&#0*39;/g, "'")
    .replace(/&apos;/g, "'")
    .replace(/&euro;/g, "€")
    .replace(/&ntilde;/g, "ñ")
    .replace(/&x([0-9a-fA-F]+);/g, (_, h) => String.fromCharCode(parseInt(h, 16)))
    .replace(/&#x([0-9a-fA-F]+);/g, (_, h) => String.fromCharCode(parseInt(h, 16)))
    .replace(/&#(\d+);/g, (_, code) => String.fromCharCode(parseInt(code, 10)))
    .replace(/&nbsp;/g, " ")
}

function stripTags(html: string): string {
  return html.replace(/<[^>]+>/g, " ").replace(/\s+/g, " ").trim()
}

function clean(html: string): string {
  return decodeHtmlEntities(stripTags(html))
}

/** Flatten an HTML description into text, keeping block breaks as newlines. */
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

/** Remove diacritics + lowercase, for accent-insensitive location matching. */
export function normalize(s: string): string {
  return s
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .trim()
}

/**
 * Parse job cards from a Tecnoempleo listing page. Each posting is anchored by
 * `<a name="rf-<hash>" id="rf-<hash>">`; we split on that and parse each chunk.
 */
export function parseJobCards(html: string): JobCard[] {
  const results: JobCard[] = []
  const chunks = html.split(/<a\s+name="rf-/i).slice(1)

  for (const chunk of chunks) {
    const idMatch = chunk.match(/^([0-9a-f]+)"/i)
    if (!idMatch) continue
    const id = `rf-${idMatch[1]}`

    // Title anchor carries both the offer URL (href) and a clean title (title attr).
    const titleAnchor = chunk.match(/<a\b([^>]*\btext-cyan-700\b[^>]*)>([\s\S]*?)<\/a>/i)
    if (!titleAnchor) continue
    const attrs = titleAnchor[1]
    const href = attrs.match(/href="([^"]+)"/i)?.[1]
    const url = href ? decodeHtmlEntities(href) : `${BASE_URL}/oferta/${id}`
    const titleAttr = attrs.match(/title="([^"]*)"/i)?.[1]
    const title = decodeHtmlEntities(titleAttr || "") || clean(titleAnchor[2]) || "(sin título)"

    // Company: the muted link after the title, else the logo alt text.
    let company: string | null = null
    const companyLink = chunk.match(/<a\b[^>]*\blink-muted\b[^>]*>([\s\S]*?)<\/a>/i)
    if (companyLink) company = clean(companyLink[1]) || null
    if (!company) {
      const alt = chunk.match(/alt="Logo\s+([^"]+)"/i)
      if (alt) company = decodeHtmlEntities(alt[1]).trim() || null
    }

    // Location / work mode / date / salary live in the compact mobile span.
    let location: string | null = null
    let workMode: string | null = null
    let date: string | null = null
    let salary: string | null = null
    const metaSpan =
      chunk.match(/<span[^>]*\bd-block d-lg-none[^>]*>([\s\S]*?)<\/span>/i) ||
      chunk.match(/<div[^>]*\btext-right hidden-md-down[^>]*>([\s\S]*?)<\/div>/i)
    if (metaSpan) {
      const meta = metaSpan[1]
      const loc = meta.match(/<b>([\s\S]*?)<\/b>/i)
      if (loc) location = clean(loc[1]) || null
      const mode = meta.match(/<\/b>\s*\(([^)]+)\)/i)
      if (mode) workMode = decodeHtmlEntities(mode[1]).trim() || null
      const dt = meta.match(/(\d{2}\/\d{2}\/\d{4})/)
      if (dt) date = dt[1]
      // Salary sits after the first <br> (e.g. "36.000€ - 45.000€ b/a").
      const parts = meta.split(/<br\s*\/?>/i)
      if (parts.length > 1) {
        const sal = clean(parts[1])
        if (sal && /\d/.test(sal)) salary = sal
      }
    }

    // Skill badges.
    const skills: string[] = []
    const badgeRe = /<span[^>]*\bbadge\b[^>]*>([\s\S]*?)<\/span>/gi
    let bm: RegExpExecArray | null
    while ((bm = badgeRe.exec(chunk)) !== null) {
      const s = clean(bm[1])
      if (s && !skills.includes(s)) skills.push(s)
    }

    results.push({ id, title, company, location, workMode, date, salary, skills, url })
  }

  return results
}

/** Total offer count, read from the listing page's <title> (e.g. "426 Ofertas ..."). */
export function parseTotal(html: string): number {
  const m = html.match(/<title>\s*([\d.]+)\s+Ofertas/i)
  if (!m) return 0
  return parseInt(m[1].replace(/\./g, ""), 10) || 0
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
  return [range, currency, unit ? `/ ${unit.toLowerCase()}` : ""].filter(Boolean).join(" ").trim()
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

/** Parse a schema.org JobPosting JSON-LD block from an offer detail page. */
export function parseJobPostingLdJson(html: string, id: string, fallbackUrl: string): JobDetail | null {
  const posting = jsonLdBlocks(html).map(findJobPosting).find(Boolean)
  if (!posting) return null
  const rawDesc = str(posting["description"])
  return {
    id,
    title: str(posting["title"]) ?? "(sin título)",
    company: orgName(posting["hiringOrganization"]),
    location: formatLocation(posting["jobLocation"]),
    date: str(posting["datePosted"]),
    validThrough: str(posting["validThrough"]),
    employmentType: skillsText(posting["employmentType"]),
    salary: formatSalary(posting["baseSalary"]),
    skills: skillsText(posting["skills"]),
    experience: null,
    description: rawDesc ? htmlToText(rawDesc) : null,
    url: str(posting["url"]) ?? fallbackUrl,
  }
}

// ---- HTML microdata parsing (detail pages) ----------------------------------

/**
 * Return the inner HTML of the <div> whose opening tag starts at `start`, counting
 * nested <div>s so a description that contains its own divs is not cut short.
 */
function innerDiv(html: string, start: number): string | null {
  const openEnd = html.indexOf(">", start)
  if (openEnd < 0) return null
  const tagRe = /<\/?div\b[^>]*>/gi
  tagRe.lastIndex = openEnd + 1
  let depth = 1
  let m: RegExpExecArray | null
  while ((m = tagRe.exec(html)) !== null) {
    depth += m[0][1] === "/" ? -1 : 1
    if (depth === 0) return html.slice(openEnd + 1, m.index)
  }
  return null
}

/** "31/01/2026" -> "2026-01-31", to match the JSON-LD `datePosted` format. */
function isoDate(ddmmyyyy: string): string {
  const [d, m, y] = ddmmyyyy.split("/")
  return `${y}-${m}-${d}`
}

/** Label -> value pairs from the detail sidebar (Ubicación, Jornada, Experiencia, Salario...). */
function sidebarFields(html: string): Map<string, string> {
  const fields = new Map<string, string>()
  const ul = html.match(/<ul class="list-unstyled mb-0 fs--15">([\s\S]*?)<\/ul>/i)
  if (!ul) return fields
  for (const li of ul[1].split(/<li\b/i).slice(1)) {
    const label = li.match(/<span class="d-inline-block px-2">([\s\S]*?)<\/span>/i)
    const value = li.match(/<span class="float-end">([\s\S]*?)<\/span>\s*<div/i)
    if (label && value) fields.set(clean(label[1]), clean(value[1]))
  }
  return fields
}

/** Parse an offer detail page from its HTML microdata and sidebar. */
export function parseJobDetailHtml(html: string, id: string, url: string): JobDetail | null {
  const descStart = html.search(/<div[^>]*\bitemprop="description"/i)
  let description: string | null = null
  if (descStart >= 0) {
    const block = innerDiv(html, descStart)
    // The text sits in an inner div after the "Descripción de la oferta de empleo" heading.
    const bodyStart = block ? block.search(/<div\b/i) : -1
    const body = block && bodyStart >= 0 ? innerDiv(block, bodyStart) : null
    description = body ? htmlToText(body) || null : null
  }
  const titleMatch = html.match(/<h1[^>]*\bitemprop="title"[^>]*>([\s\S]*?)<\/h1>/i)
  if (!titleMatch && !description) return null

  // Company: the linked name under the h1 when the company has a profile (the breadcrumb
  // above also uses itemprop="name"), else the twitter card data.
  const afterTitle = titleMatch ? html.slice((titleMatch.index ?? 0) + titleMatch[0].length) : ""
  const company =
    clean(afterTitle.match(/^[\s\S]{0,1500}?<span itemprop="name">([\s\S]*?)<\/span>/i)?.[1] ?? "") ||
    decodeHtmlEntities(html.match(/<meta name="twitter:data1" content="([^"]*)"/i)?.[1] ?? "").trim() ||
    null

  const date = html.match(/<span class="badge bg-primary-soft[^"]*">\s*(\d{2}\/\d{2}\/\d{4})/i)?.[1]
  const fields = sidebarFields(html)

  // Skills: the tech buttons and plain tags next to the code icon under "Otros detalles"
  // (the sidebar repeats them, but cut to the first four).
  const skills: string[] = []
  const codeIcon = html.search(/<i class="fi fi-code">/i)
  const skillsStart = codeIcon >= 0 ? html.slice(codeIcon).search(/<div class="pl--12 pr--12">/i) : -1
  const skillsBlock = skillsStart >= 0 ? innerDiv(html, codeIcon + skillsStart) : null
  if (skillsBlock) {
    const re = /<(?:button|span)[^>]*\b(?:btn-soft|bg-primary-soft)\b[^>]*>([\s\S]*?)<\/(?:button|span)>/gi
    let m: RegExpExecArray | null
    while ((m = re.exec(skillsBlock)) !== null) {
      const s = clean(m[1])
      if (s && !skills.includes(s)) skills.push(s)
    }
  }

  return {
    id,
    title: titleMatch ? clean(titleMatch[1]) : "(sin título)",
    company,
    location: fields.get("Ubicación") ?? null,
    date: date ? isoDate(date) : null,
    validThrough: null,
    employmentType: [fields.get("Jornada"), fields.get("Tipo contrato")].filter(Boolean).join(", ") || null,
    salary: fields.get("Salario") ?? null,
    skills: skills.length ? skills.join(", ") : null,
    experience: fields.get("Experiencia") ?? null,
    description,
    url,
  }
}
