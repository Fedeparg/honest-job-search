# apply - fill in, write, show, send

For one posting (a link, a pasted text) or, when they name none, for every `to_apply` row of the tracker.

## 1. A posting that did not come from `scrape`

Save it with `sources import --again` (`guide sources`) in `me/inbox/<date>`, have a `reader` read it, and run
`python3 -m jobsearch screen` (`--through-person` when somebody brought it to them). Show the result and your four marks. If a rule drops it, say which one and ask whether to record an exception.
Go on only with their yes.

## 2. Fill in the forms

Needs a tool that controls a browser (`guide applier`). Without one, prepare the letter and the answers, and the person fills in
the form.

One `applier` per posting, up to five at once, with `APPLY_URL`, `COMPANY`, `ROLE`, `SLUG`, `CV_PDF`
(`me/cv.pdf`), `SALARY_ASK` (from `python3 -m jobsearch salary`, with the posted band when there is one) and `SOURCE`. Each fills in
the factual fields, uploads the CV, stops before the last button and reports.

`python3 -m jobsearch tier` turns each report into `auto`, `review` or `yours`.

A required question about something they do not have, whose true answer is No, usually means an automatic rejection. Show
it in the digest and let them decide. Never change the answer.

## 3. Write what is missing

Only for forms with a letter field that is required, or worth filling in, and for open questions. Read
`guide writing`, `guide letters` and `me/voice.md`.

1. `python3 -m factbase query "<what this team has to solve>"` gives the facts and stories closest to the job.
2. Write the draft with the fact behind each sentence: `I built the forecast the planners used [acme-forecast].`
3. `python3 -m factbase verify <draft>`: every sentence has to pass. A claim without a fact is cut, or becomes a question to
   the person.
4. Give a `reviewer` the posting and the draft. Apply what helps, and verify again.
5. `verify` checks numbers, names, sources and banned phrases. It does not check meaning. Read each sentence next to its
   fact once and ask whether the person could defend it in an interview.
6. `python3 -m factbase verify <draft> --strip` prints the text to use. For a PDF, `templates/letter.tex` with pdflatex: one page.
7. A claim about the company comes from a page you opened yourself.

## 4. The digest: the one stop

Save everything in `me/companies/<company>/application_<role>.md`, set the rows to `to_review`, and show one message:
- a table with every application: company, role, score, tier, salary asked, and what is left for them;
- the full text of every letter and open answer;
- the questions only they can answer;
- "Send all, or which ones?"

Then end the turn. Nothing goes out before their answer. What they rewrite goes in as they wrote it. What you rewrite, they
read again.

## 5. Send

For each approved one: put the texts in through its applier, read the whole page once against the digest, tick only the
consents the form needs, and click the final button. A CAPTCHA, a code or a denied click is theirs: leave the tab open and
say what is left. If the page does not match the digest, stop and show the difference.

A yes from an earlier session or an earlier batch does not count.

## 6. Record

`python3 -m jobsearch track set <line> --status "applied <today>" --channel ... --cv-file ... --cover-letter-file ...`. Add
`--commit "Log <company>"` when `me/` is its own git repo.

If the posting names a person, offer a short message to them (`guide writing`). The person sends it.
