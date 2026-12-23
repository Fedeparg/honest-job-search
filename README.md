# honest-job-search

A job search assistant for [Claude Code](https://claude.com/claude-code) that you can check.

You tell it what you want in a conversation. It turns that into rules you confirm one by one. From then on **a language
model reads and writes, and code decides**: whether a posting passes your filters, which rule stopped it, and whether every
sentence of your cover letter rests on something you really did.

![Code applying the rules to three postings, each result with its reason](docs/demo.svg)

> Derived from [ai-job-search](https://github.com/ai-job-search-dev/ai-job-search) by Mads Lorentzen (MIT). That is the
> original, much more widely used and actively maintained. [What comes from it and what is new](NOTICE.md).

## Try it without setting anything up

```bash
git clone https://github.com/Fedeparg/honest-job-search && cd honest-job-search
python3 demo.py
```

One minute, offline, Python 3.10 or later and nothing to install. The person, the companies and the postings are invented.

## Why

Ask a model "does this job fit me?" twice and you can get two answers. Ask why it dropped a posting and it will give you a
reason, whether or not that was the reason. And when it writes in your name, it tends to improve you.

So each decision goes to whoever can answer for it:

| | Who | How you check it |
|---|---|---|
| What you want | you, in a conversation | each rule is read back to you as a sentence written by code, with an example that passes and one that does not |
| What a posting says | a model | every value comes with the words it was copied from; code looks for them in the posting, along with what the pay is per and its currency, and what is not there is not used |
| Whether it passes | code | same posting, same reading, same rules: same answer, with the rule and the quote |
| Exceptions | you | recorded with the date and your reason, and shown next to the rule they override |
| "No bureaucracy", "a nice team" | you | cannot be checked, so it is shown next to each posting and never filters |
| How good a fit it is | a model gives four marks, code does the sum | the marks come with reasons, and only order the list or set the shortlist cut |
| What a letter claims | a model writes, code verifies | every sentence cites a fact (all but the greeting, the close and one request); a number or a name that is not in that fact fails |
| Sending | you | nothing goes out before you read it and say yes |

## Start

You need Claude Code. [Bun](https://bun.sh) runs the job portal searches, the
[Claude in Chrome](https://claude.com/chrome) extension fills in forms, and LaTeX (`pdflatex`) makes the PDFs. The last three
are optional.

```bash
claude
```

```
/onboard
```

`/onboard` is a conversation. It asks what you do and what you would like to do, reads your CV if you have one, suggests job
titles you may not have thought of, and shows you a handful of real postings: would you apply, and why not? Your answers
become the rules.

```
you     I don't want places that ask for loads of experience.
claude  Where is the line? Would you apply to one that asks for four years? And five?
you     Four, maybe. Five is a waste of time. Well, unless they accept something equivalent.
claude  "The years of experience asked must be at most 4. If not, it is out. Waived when the posting says 'or equivalent'.
         If the posting does not say, it stays in."
         With that, 2 of the 8 postings you just saw would go. Is that right?
```

Then:

| Command | What it does |
|---|---|
| `/scrape` | searches the portals, reads each new posting, applies your rules, shows a shortlist and how many each rule dropped |
| `/apply` | fills in the forms, writes the letters that are needed, shows you everything in one message, sends what you approve |
| `/rules` | changes a rule, tries it on past postings, or explains why something was dropped |

You can also ask for one thing: "prepare me for the interview on Thursday", "is this posting for me?".

## A rule

```json
{
  "id": "max-years",
  "field": "years_required", "op": "at_most", "value": 4,
  "otherwise": "reject",
  "unless": ["or equivalent"],
  "because": "Five is a waste of time. Well, unless they accept something equivalent.",
  "examples": {"passes": 4, "fails": 5}
}
```

The two examples run every time the rules are loaded, and every change goes into a log with a fingerprint of the rules. If the
file is edited by hand, by you or by a model, nothing is screened until you have seen the new sentence and confirmed it
(`rules confirm`).

`otherwise` can be `reject`, `person_only` (out unless somebody recommends you) or `flag` (stays, with a warning). A posting
that says nothing about the subject stays in, unless you prefer to be asked. If a rule needs something that is not on the
list of fields, add your own yes/no question ("does it include on-call shifts?") and it becomes one. A limit can depend on another field: a
lower floor outside the capital, or a city that only matters when the job is not remote.

```bash
python3 -m jobsearch fields                  # what can be read and compared
python3 -m jobsearch rules show              # your rules, in sentences
python3 -m jobsearch rules try '<rule>'      # what it would change, without saving it
python3 -m jobsearch screen <posting|folder>
python3 -m jobsearch decide allow <url> --because "I know the team"
```

## Facts

Your history is kept as small facts, each with a source: `Built the forecast the planners used` (cv.pdf). A fact can carry
the version that sounds better and is not true, so that it never gets written: `do_not_say: ["led the team"]`.

A draft cites the fact behind each sentence, and `python3 -m factbase verify` fails the ones with no fact, with a number or a
name that is not in it, with two jobs mixed into one claim, or with a phrase you banned.

## What it does not guarantee

- **The model can misread.** Code checks that the quoted words exist and that they contain the number, the language, the
  skill or the name. It cannot tell that "3 years" was about the age of the company, or that a requirement was left out. A
  yes/no answer is only as good as the reading. Each result shows its quote for that reason.
- **Some wishes are cruder as rules.** Distance is a list of towns, "years" does not say years of what, and pay is what the
  posting states times the months or hours, without bonuses. Anything finer is for you to judge.
- **`verify` does not understand sentences.** It catches a wrong figure, not a true fact told with too much enthusiasm. A
  second agent reads for that, and then you do.
- **`posting_guard` finds the known ways** of hiding instructions in a page. Treat it as one layer.
- **It will not get you a job on its own,** and no result here is a claim that it does.

## Your data

Everything about you is in `me/`, which git ignores, so a fork or a push does not include it. For a private history, run
`git init` inside `me/`. The postings and your facts are processed by the model you use Claude Code with, and an application
goes to the employer you approved.

It never creates accounts, types passwords, solves CAPTCHAs or writes to people for you. The portal searches read public
pages at low volume and are meant for personal use; automated access may be against a site's terms, which is for you to check.

## Job portals

| Search | Market |
|---|---|
| `linkedin-search` | any country, public listings |
| `tecnoempleo-search` | Spain, tech |
| `jobsch-search` | Switzerland (jobs.ch, jobup.ch) |

For another one, copy the structure of any of them, or save a posting in the format of
[`job-collector.md`](.claude/agents/job-collector.md). Whatever brings the text (a feed, an email, an MCP server with a job
search tool) the rest works the same.

## What is inside

```
.claude/commands/     /onboard, /scrape, /apply, /rules
.claude/agents/       collector, reader, applier, letter reviewer
.claude/skills/       how to judge, write and prepare interviews
.agents/skills/       the three portal searches
jobsearch/            rules, screening, decisions, score, salary, tracker
factbase/             facts, retrieval and the check of every sentence
tools/                hidden-instruction guard, HTML to text
examples/             the invented profile and postings of the demo
me/                   yours; created by /onboard, ignored by git
```

Python uses only the standard library. Tests: `python3 -m unittest discover -s tests -t .`

## Licence and credits

MIT, like the original. Thanks to **Mads Lorentzen** and the contributors of
[ai-job-search](https://github.com/ai-job-search-dev/ai-job-search), where this started, and to
[Mikkel Krogholm](https://github.com/mikkelkrogsholm/skills), whose skills inspired its portal searches. Details in
[NOTICE.md](NOTICE.md). Not affiliated with Anthropic or with any job portal.
