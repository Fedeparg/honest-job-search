# jobs.ch / jobup.ch URL Reference

Public, unauthenticated endpoints used by this skill. jobs.ch and jobup.ch share the same
API and payload shape; only the host differs (`www.jobs.ch` vs `www.jobup.ch`).

> Personal use only — keep volume low, no bulk collection.

## Search

```
GET https://www.jobs.ch/api/v1/public/search
GET https://www.jobup.ch/api/v1/public/search
```

Query params:

| Param | Meaning | Example |
|-------|---------|---------|
| `query` | Free-text keywords | `data engineer` |
| `location` | Place filter (city/canton). Filters server-side. | `Zurich` · `Genève` · `Basel` |
| `page` | 1-indexed page number | `1`, `2`, … |
| `rows` | Page size (results per page) | `20` |

Returns JSON:

```jsonc
{
  "total_hits": 767,
  "num_pages": 256,
  "current_page": 1,
  "documents": [
    {
      "job_id": "00000000-0000-4000-8000-000000000000",   // UUID
      "title": "Data Engineer",
      "company_name": "Example AG",
      "place": "Bern",
      "publication_date": "2026-01-15T09:00:00+02:00",
      "preview": "Data Engineer …",                         // short snippet only
      "_links": { "detail_en": { "href": "https://www.jobs.ch/en/vacancies/detail/<uuid>/" } }
    }
  ]
}
```

**Recency**: there is no reliable date/sort query parameter (passing `sort`/`publication-date`
did not filter), so the CLI filters by `publication_date` client-side via `--jobage`.

## Detail

The search response carries only a short `preview`. For the full posting, fetch the public
detail page and read its schema.org `JobPosting` JSON-LD block:

```
GET https://www.jobs.ch/en/vacancies/detail/<uuid>/
GET https://www.jobup.ch/en/jobs/detail/<uuid>/     (note the different path on jobup)
```

The page embeds `<script type="application/ld+json">` with a `JobPosting` object providing
`title`, `datePosted`, `validThrough`, `employmentType`, `hiringOrganization.name`,
`jobLocation.address` (locality / region / country), `baseSalary` (currency + min/max), and
the full `description` (HTML, which the CLI flattens to text).

## Notes

- No authentication required.
- Respect rate limits — the CLI backs off on 429/5xx.
- jobs.ch is German-first (national coverage); jobup.ch is French-first (Romandie).
