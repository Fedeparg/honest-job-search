# honest-job-search

A job search assistant that you can check. It runs inside the coding agent you already use: Claude Code, Codex, Gemini CLI,
Cursor, or any other that can read files and run commands.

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

Open your agent in this folder and say:

```
Help me look for a job.
```

It reads [AGENTS.md](AGENTS.md), asks the code where you are and what can be done, and starts the first conversation. You need
Python and an agent that runs commands on your computer; a chat page in a browser cannot. [Bun](https://bun.sh) runs the portal
searches, a browser tool in your agent fills in the forms, and LaTeX (`pdflatex`) makes the PDFs. Those three are optional.

The first conversation asks what you do and what you would like to do, reads your CV if you have one, suggests job
titles you may not have thought of, and shows you a handful of real postings: would you apply, and why not? Your answers
become the rules.

```
you     I don't want places that ask for loads of experience.
agent   Where is the line? Would you apply to one that asks for four years? And five?
you     Four, maybe. Five is a waste of time. Well, unless they accept something equivalent.
agent   "The years of experience asked must be at most 4. If not, it is out. Waived when the posting says 'or equivalent'.
         If the posting does not say, it stays in."
         With that, 2 of the 8 postings you just saw would go. Is that right?
```

Then ask for what you need, in your words:

| You say | What happens |
|---|---|
| "Look for new jobs" | it reads every place you follow, applies your rules, and shows a shortlist and how many postings each rule dropped |
| "Apply to the first three" | it fills in the forms, writes the letters that are needed, shows you everything in one message, and sends what you approve |
| "Four years is fine now" | it changes the rule, after showing what it would do to past postings |
| "Why did you drop this one?" | the rule, the words in the posting, and what you said when you made it |
| "Follow this company" | it adds its jobs page to the places it looks in |

"Prepare me for the interview on Thursday" and "is this posting for me?" work too. In Claude Code there are also the shortcuts
`/onboard`, `/scrape`, `/apply` and `/rules`.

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
- **Your yes is recorded by the model.** It is told to add a rule only after you agree, and every change stays in the log with your
  words, but code cannot know who typed them. `rules show` prints what is in force; look at it from time to time.
- **The model matters.** The checks are the same with any of them, but a weak one reads postings worse, and what it misses is
  not checked. It has been run with Claude Code; other agents get the same instructions through `AGENTS.md`, and reports of how
  they do are welcome.
- **It will not get you a job on its own,** and no result here is a claim that it does.

## Your data

Everything about you is in `me/`, which git ignores, so a fork or a push does not include it. For a private history, run
`git init` inside `me/`. The postings and your facts are processed by the model your agent uses, and an application
goes to the employer you approved.

It never creates accounts, types passwords, solves CAPTCHAs or writes to people for you. The portal searches read public
pages at low volume and are meant for personal use; automated access may be against a site's terms, which is for you to check.

## Where it looks, and how to add more

You do not need to configure anything: tell the agent "follow this company", with a link, or "look on this site too".

| Place | How |
|---|---|
| A company that uses Greenhouse, Lever, Ashby, Recruitee, Personio or Teamtailor | the address of its jobs page; the system behind it is recognised |
| Any site with an RSS or Atom feed | the address of the feed |
| LinkedIn (any country), Tecnoempleo (Spain, tech), jobs.ch and jobup.ch (Switzerland) | a search: words, place, days |
| Another site or an API | the agent writes a small script in `me/sources/` |
| An MCP server, an email, a posting you paste | the agent hands over the text |

```bash
python3 -m jobsearch sources add https://jobs.ashbyhq.com/acme --words "data,analyst"
python3 -m jobsearch sources fetch --save me/inbox/today
```

A source is read once before it is saved, so one that does not work is not kept. All of them go through the same check for hidden
text and the same rules.

## For the agent

An agent should not have to read the code to know what it can offer you. One command tells it:

```bash
python3 -m jobsearch guide           # where you are, what can be done, and the command for each thing
python3 -m jobsearch guide sources   # one topic, step by step
```

The tests check that every command in that answer exists. The topics are plain text in [guide/](guide/), and you can change
them. When nothing there does what you ask, `guide develop` says which file to change.

## What is inside

```
AGENTS.md             the instructions any agent reads first
guide/                how to do each thing, step by step
.agents/skills/       the three portal searches
jobsearch/            guide, sources, rules, screening, decisions, score, salary, tracker
factbase/             facts, retrieval and the check of every sentence
tools/                hidden-instruction guard, HTML to text
examples/             the invented profile and postings of the demo
me/                   yours; created in the first conversation, ignored by git
.claude/, GEMINI.md   shortcuts for those two agents; they only point to the guide
```

Python uses only the standard library. Tests: `python3 -m unittest discover -s tests -t .`

## Licence and credits

MIT, like the original. Thanks to **Mads Lorentzen** and the contributors of
[ai-job-search](https://github.com/ai-job-search-dev/ai-job-search), where this started, and to
[Mikkel Krogholm](https://github.com/mikkelkrogsholm/skills), whose skills inspired its portal searches. Details in
[NOTICE.md](NOTICE.md). Not affiliated with Anthropic or with any job portal.
