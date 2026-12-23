# cv - the CV

**One CV for every application,** by default. A CV rewritten for each posting multiplies the chances of a wrong claim, and
tends to read like the posting. The letter is where the job shows. A person who wants two versions (two professions, say)
can have them; both come from the same facts.

- Every line rests on a fact in `me/facts/`. Changing the CV because a fact changed is fine; stretching a fact to fit a CV
  is not.
- Each bullet: what the thing is, who used it, what changed, with the tools inside the sentence.
- Search words go inside the sentences that describe the work.
- Dates the way forms want them: `Mar 2023 - Dec 2025`, with a plain hyphen.
- No skill bars and no levels.

`templates/cv.tex` compiles with pdflatex to a plain page. Afterwards `pdftotext me/cv.pdf -` should show the name, the dates and
the sections in order: that is what an applicant tracking system reads.
