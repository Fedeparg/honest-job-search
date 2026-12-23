# Where this comes from

honest-job-search is derived from **[ai-job-search](https://github.com/ai-job-search-dev/ai-job-search)** by
**Mads Lorentzen** and contributors, MIT licence. It started as a copy of that project in 2026 and was largely
rewritten. It is an independent project: the original authors did not
review it and do not endorse it.

What comes from ai-job-search, and what changed:

| Here | Origin |
|---|---|
| The idea: a Claude Code workspace with a profile, a scraper, an evaluation, and a drafter and a reviewer for the letters | ai-job-search |
| `.agents/skills/linkedin-search/` | ai-job-search, almost as is |
| `tools/posting_guard.py`, `tools/page_decode.py` | ai-job-search; one more instruction pattern, other folders |
| `.agents/skills/tecnoempleo-search/`, `.agents/skills/jobsch-search/` | written for this fork, on the structure of the portal skills in ai-job-search, which credits [Mikkel Krogholm's skills](https://github.com/mikkelkrogsholm/skills) (MIT) |
| `guide/onboard.md` | new, taking the original `/setup` as its starting point |
| `guide/scrape.md`, `guide/apply.md`, the other texts of `guide/` | rewritten |
| `AGENTS.md`, `jobsearch/` (guide, sources, rules, screening, decisions, score, salary, tracker), `factbase/`, `demo.py`, `tools/html_to_text.py`, the examples, the templates | new |

The MIT licence of the original, with its copyright line, is in [LICENSE](LICENSE) and covers this project too.

Much of the code and text here was written with Claude Code.
