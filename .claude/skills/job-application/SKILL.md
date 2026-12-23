---
name: job-application
description: >
  Helps with one step of a job application outside the full commands: judging a posting, writing or reviewing a cover letter
  or a form answer, a message to a recruiter, a CV, or interview preparation. Triggers on: job posting, cover letter, CV,
  resume, application, recruiter message, interview, job fit.
---

# Job application

The full flows are commands: `/onboard`, `/scrape`, `/apply`, `/rules`. For one step on its own:

| Asked for | Do |
|---|---|
| "Is this posting for me?" | save the text, run a `posting-reader`, `python3 -m jobsearch screen`, then the marks of [evaluation.md](evaluation.md) |
| A cover letter | [letters.md](letters.md) and [writing.md](writing.md); step 3 of `/apply` |
| A form answer or a message | [writing.md](writing.md); every sentence passes `python3 -m factbase verify` |
| A CV | [cv.md](cv.md) |
| Interview preparation | [interview.md](interview.md) |

Facts come from `me/facts/` and nowhere else. No profile yet: offer `/onboard`.
