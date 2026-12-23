# Tecnoempleo URL Reference

Public, unauthenticated pages used by this skill (tecnoempleo.com, Spain).

> Personal use only — keep volume low, no bulk collection.

## Search

```
GET https://www.tecnoempleo.com/ofertas-trabajo/?te=<query>&pagina=<n>
```

Query params:

| Param | Meaning | Example |
|-------|---------|---------|
| `te` | Free-text keywords (title / skill / technology) | `python`, `data engineer` |
| `pagina` | 1-indexed page number | `1`, `2`, … |

Returns a server-rendered HTML listing (~30 cards). Each posting is anchored by
`<a name="rf-<hash>" id="rf-<hash>">`; the CLI splits on that and extracts, per card:

- **id / url**: the `rf-<hash>` ref and the full offer URL (from the title anchor `href`)
- **title**: the title anchor's `title` attribute
- **company**: the muted company link text (fallback: the logo `alt="Logo <Company>"`)
- **location / work mode / date / salary**: the compact `d-block d-lg-none` span
  (`<b>Location</b> (Mode) - DD/MM/YYYY<br>Salary`)
- **skills**: the `<span class="badge …">` tags

**Location & recency**: there are no reliable server params for these, so the CLI filters
`--location` (accent-insensitive substring on the card location) and `--jobage` (on the
`DD/MM/YYYY` posting date) client-side over the fetched page.

## Detail

The detail page lives at the full slug URL ending in `rf-<hash>`:

```
GET https://www.tecnoempleo.com/<company-slug>/<tech-slug>/rf-<hash>
```

Pass the full `url` from a search result (the bare `rf-<hash>` does not resolve). The page
embeds `<script type="application/ld+json">` with a `JobPosting` object providing `title`,
`datePosted`, `validThrough`, `employmentType`, `hiringOrganization.name`,
`jobLocation.address` (locality / region / country), `baseSalary` (currency + min/max), and
the full `description` (HTML, which the CLI flattens to text).

## Notes

- No authentication required.
- Respect rate limits — the CLI backs off on 429/5xx.
- Tecnoempleo is tech/IT-focused; for the general Spanish market use `linkedin-search`.
