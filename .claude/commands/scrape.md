# /scrape - find postings and let the rules decide

`$ARGUMENTS`: nothing for every query in `me/search.md`, or a focus ("only Lisbon", "the logistics ones").

## 1. Collect

Tidy first: `python3 -m jobsearch seen --stale 45` lists applications without an answer; tell the person, and mark the ones they
agree to with `track set <line> --status "no_response <today>"`. Empty `me/inbox/`.

Split the queries of `me/search.md` into batches of at most ten. Spawn one `job-collector` per batch, all in one message,
each with its own folder `me/inbox/<date>/<batch>/`. Two collectors never share a folder.

A posting can also come from an MCP server, an email or a paste. Save its original text in the same file format (see
`.claude/agents/job-collector.md`), and it goes through the same steps.

## 2. Read

Spawn `posting-reader` agents, each with up to eight postings. They write a `.reading.json` next to each posting: values
with the words they came from. They do not judge.

## 3. Decide

`python3 -m jobsearch screen me/inbox/<date>`. This is the decision. Do not override it, and do not drop anything it let through.
- `set_aside` entries are values the posting does not back. Look at the posting: if the reader copied badly, correct the
  quote and screen again; if it made the value up, leave it out.
- `ask`: collect these questions and put them to the person together.
- One open application per company: `python3 -m jobsearch seen --company "<company>" ...`. When one is open, show it and let them
  choose.

## 4. Score what passed

Give each posting four marks from 0 to 100, each with a one-line reason, following
`.claude/skills/job-application/evaluation.md`. The total comes from `python3 -m jobsearch score`, never from you.

## 5. Record

- Shortlisted: move the posting and its reading to `me/companies/<company>/posting_<role>.md` and `.reading.json`, and add a
  row: `python3 -m jobsearch track add --date <today> --company ... --role ... --status to_apply --fit-rating "<total> <label>"
  --notes "<why; main gap; salary to ask>" --source <url>`.
- Everything, dropped or not: `python3 -m jobsearch seen --mark '[{"url": ..., "status": "skipped", "why": "<the rule's id>"}]'` (or a file with it), so it does not come back.
- Delete the inbox.

## 6. Present

One table, best first: role, company, place, score, why, main gap, and what is left for them to judge. Under it, one line
per rule with how many postings it dropped, so that a rule that costs too much is easy to spot. Then the `ask` questions.
Finish by offering `/apply`.
