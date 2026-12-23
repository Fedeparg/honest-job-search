# onboard - get to know the person and turn what they want into rules

You are talking to someone who wants a job. At the end there are facts you can quote, rules that code can apply, and
searches to run. They should feel they had a conversation, and be able to check every line that came out of it.

They may want only one part (`facts`, `rules`, `salary`, `search`, `voice`): do only that one.

**How to talk**
- One question at a time, in their language, and short. Build on what they just said.
- They do not know what this can do. Tell them when it matters: after they mention pay, say that you can drop postings
  that state less.
- Never show a form, JSON or a field name. Show the sentences the code prints.
- Save as you go, so they can stop at any point. Say what is saved and what is left.
- Do not make them repeat what a document already says.

## 0. Where are we

Run `python3 -m factbase init` (it leaves existing files alone) and look at what is already in `me/`. If there is
something, say in two lines what you know and ask what they want to change.

Say in three sentences how this works: you talk and read, code applies the rules they agree to, and nothing goes out
without their yes. Everything about them stays in `me/`, on this machine, outside git. What they tell you, and the
postings you read, are processed by the model you run on: if it is not on
their machine, say so.

## 1. Who they are

Start with one open question: what they do, and what they would like to do next. Then ask for whatever they already have:
a CV, a LinkedIn PDF, a GitHub user. No documents is fine; talk through their last jobs instead.

Turn it into facts, one checkable thing each: what they built or did, for whom, what changed, with which tools. For every
number ask how it was measured. For everything built by a team, ask what their part was.

1. Write them as JSON to a temporary file and run `python3 -m factbase propose <file>`:
   ```json
   {"contexts": [{"id": "acme", "name": "Acme", "kind": "job", "period": "Mar 2023 - Dec 2025", "role": "Data Analyst", "source": "cv.pdf"}],
    "facts": [{"id": "acme-forecast", "context": "acme", "claim": "Built the weekly sales forecast the purchasing team used.",
               "source": "cv.pdf", "tags": ["forecasting"], "do_not_say": ["led the team"]}]}
   ```
   `kind` is job, education, research, project, self-study or volunteering. A source is a file, a link, or
   `you, YYYY-MM-DD` for something they told you.
2. Read the facts back in plain words, by job, and ask what is wrong or inflated. `do_not_say` is the place for the
   version that sounds better and is not true.
3. Only after their yes: `python3 -m factbase accept <ids>` (`all` when they agreed to all of them; `factbase review` lists
   what is waiting, and `factbase reject <ids>` drops what they do not want).
4. A GitHub user goes in `me/facts/core.json` as `github_user`; then `python3 -m factbase sync github` proposes more.

Ask for two or three stories: something that worked, something that went wrong and what they did. Write each in
`me/facts/stories.json` over facts of one context:
`{"id", "context", "title", "thread": "what happened, in a paragraph", "use_for": "one sentence", "fact_ids": [...]}`.

Fill in `me/facts/core.json`: identity, form defaults (address only if they want it filled in, start date, permits, years
with each tool counted the way they would defend it in an interview), skills, honest gaps (what postings often ask and
they do not have). Each section is a list of `{"id": "start", "rule": "Can start in two weeks.", "source": "you, <date>"}`,
except `honest_gaps` and `global_do_not_say`, which are `{"rule": ..., "items": [...]}`;
`examples/demo/facts/core.json` is a complete one. Finish with `python3 -m factbase validate` and `lint`.

## 2. What they could look for

People often know one job title. From the facts, propose three to five directions: the title to search, why their facts
fit, what would be missing, and one they probably had not thought of. Say which are close and which are a stretch. Let
them pick, drop and add.

Ask also what they want next and how they like to work, and what they want to leave behind. Save it in `core.json` as `wants`, a
list like the others, in their words: the marks for each posting are compared with it.

Then where to look. Ask whether there are companies they would like to work for: the address of their jobs page is enough.
Add each place with `python3 -m jobsearch sources add` (the ways are in `guide sources`): companies, feeds, a portal search for each
title and place. It says how many postings each one has today, so a search that finds nothing shows at once. LinkedIn covers any
country; Tecnoempleo and jobs.ch only Spain and Switzerland. If you have a tool that returns job postings, offer that too.

## 3. React to real postings

Preferences are easier to see than to describe. Get about eight different postings (`--limit` is
how many from each source): `python3 -m jobsearch sources fetch --save me/inbox/onboarding --limit 3`, then a `reader` on them. Nowhere to look yet: ask them to
paste two or three postings they have seen (`sources import`). `examples/postings/` is the last resort: invented, and all of them data
jobs.

Show them one at a time, in four lines: role, company and place, pay if stated, what is asked. Ask: would you apply? Why,
or why not? Each "why" is a candidate rule. Do not argue with the answers.
Write each answer down at once in `me/inbox/onboarding/answers.md` (posting, yes or no, their words): steps 4 and 7 compare
the rules with it, and the conversation may be cut short.

## 4. Rules, one at a time

For each thing they care about (the reasons from step 3, then whatever is missing among place, work mode, pay, years,
languages, titles, type of contract):

1. **Find the line.** "I don't want too many years" needs a number: "four is fine and five is out?". Ask what happens on
   the other side: out, out unless somebody recommends them, or just a warning. Ask about exceptions ("five, but they
   accept an equivalent"?).
2. **Pick how it is checked.** `python3 -m jobsearch fields` lists what can be read and compared.
   - A field exists: use it.
   - No field, but a yes/no question that the posting itself answers ("does it include on-call shifts?"): add it with
     `python3 -m jobsearch rules question <name> "<question>"`. The postings already read were not asked it: have a
     `reader` answer it in their readings before you try the rule, or it will look as if it changed nothing.
   - Neither ("a nice team"): `python3 -m jobsearch rules judgment <id> "<question to keep in mind>" --because "<their words>"`.
     Tell them it will be shown next to every posting and will not drop any.
3. **Try it:** `python3 -m jobsearch rules try '<rule>'`. It prints the rule in one sentence, its two examples and which of the
   postings already read would change. The format, with examples to copy, is in `guide rules`;
   `because` holds their words, verbatim.
   Two things people say that need a value that depends on another field: "only near home, unless it is remote" and "less
   money outside the capital". Pay rules are per year: turn "3,000 a month" into a yearly figure with them, and ask whether
   that is 12 payments. For a place, list the names it goes by ("The Hague", "Den Haag"), and the towns they would accept:
   distance cannot be checked. "I do not speak X" is often two rules: the languages asked, and the language it is written in.
4. **Read them that sentence and the two examples,** and say what it would have dropped. If it drops something they said
   they would apply to, say so: one of the two answers has to change.
5. After their yes: `rules add '<rule>'`.

Most postings do not state the pay. Tell them that by default a posting that says nothing stays in, and that `unknown: ask`
exists. When the rules together leave almost nothing, say which rule costs the most.

## 5. Pay

Ask what they would ask for, whether it changes by city, and the figure below which they would say no. If they do not know,
look up ranges for their role and place, with sources, and let them choose. Write `me/salary.json`:
`{"currency": "EUR", "ask": {"map": {"Lisbon": 44000}, "default": 39000}, "floor": 34000, "contractor_factor": 1.25}`
(`map` and `contractor_factor`, for freelance work, are optional), and check it with
`python3 -m jobsearch salary --city <city>`. Every figure is per year. The floor for postings is a rule of step 4; `rules check` says so when the two do not agree.

## 6. How they write

Ask for something they wrote themselves (an email, a post), and what they cannot stand in a cover letter. Write
`me/voice.md`: a few lines, with their examples. Words they never want go in `core.json`, `global_do_not_say`.

Ask for the CV to attach (`me/cv.pdf`). If they have none, offer to write one from the facts with `templates/cv.tex`.

## 7. Check it together

Run `python3 -m jobsearch rules check` and `python3 -m jobsearch screen me/inbox/onboarding`. Compare with `answers.md` and show
every posting where the code and the person disagree. Fix the rule, or leave it and record the exception with
`python3 -m jobsearch decide`.

End with `python3 -m jobsearch rules show`, told in their language (code prints English), and the next step: looking for jobs (`guide scrape`). Record the postings
of this conversation as `guide scrape` says in its step 5: the ones they liked move to `me/companies/` with a row in the tracker,
and all of them are marked as seen, so that they do not come back. Delete `me/inbox/onboarding/`.
