# letters - cover letters

Write one when the form requires it, or when the job is worth it and the form has a field. An email application is a letter
too: the text goes in the body.

1. **Greeting** in the posting's register, with the reader's name when it is known.
2. **First two sentences:** what they are, the role, and one real fact that bears on the job. No name, no belief about
   themselves, no praise.
3. **One story,** the closest to what this team has to solve. A second one only if it answers another need of the job.
4. **Every paragraph is about this job.** Where the link is not obvious, say it in one clause.
5. **A gap** only when it is a hard requirement they clearly lack: one plain sentence, no apology.
6. **The company:** only a reason that is really theirs, checked on a page you opened.
7. **Close:** when they can start, where they would live if it matters, and an ordinary next step.

Between 150 and 300 words, one page.

**Check before showing it**
- Put a competitor's name in it. Whatever still works needs something only this job has.
- After two sentences a stranger knows who writes and for which job.
- Compare it with the last two letters. If the skeleton is the same, start again from this team's need.
- `python3 -m factbase verify` passes, and the company and the role are right everywhere.
- `me/voice.md`: nothing they have rejected before.

When the person rejects a sentence, write it down in `me/voice.md` with their words. That file is worth more than this one.

**PDF:** copy `templates/letter.tex` to `me/companies/<company>/`, compile with pdflatex, look at the page, delete the `.aux`,
`.log` and `.out` files. Escape `&`, `%`, `$`, `#` and `_`. The file name carries the person's name, not the company's.
