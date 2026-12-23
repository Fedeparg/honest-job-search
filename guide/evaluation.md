# evaluation - four marks for a posting that passed the rules

The rules already said that the posting may be applied to. The marks order the list. Four of them, 0 to 100, each with one
line of reason that names something in the posting and something in the facts.

| Mark | Compare | 80 or more | 60-79 | 40-59 | under 40 |
|---|---|---|---|---|---|
| skills | what is required with `skills` and `honest_gaps` in `core.json` | has built with the core of it | one or two gaps that can be learned | a lot to learn | another profession |
| experience | what is asked with the jobs in `contexts.json`, as a stranger would count the years | meets it | a small stretch | a clear stretch | far away |
| ways_of_working | how the team works with `wants` in `core.json` | matches | mixed | friction | what they want to leave |
| career | what the job leads to with `wants` in `core.json` | exactly that | useful step | sideways | backwards |

- With `wants` empty, ask them before marking the last two.
- Something not in the facts does not count as a match, however likely it seems.
- `skills` and `experience` are the odds of being called. `ways_of_working` and `career` are preferences. Only the odds decide
  the shortlist, so that liking a job does not hide that it is out of reach.
- `python3 -m jobsearch score` does the arithmetic. `python3 -m jobsearch rules set score`
  shows the weights, the marks that count as odds, and the cut. To change them, tell the person the new numbers, and after
  their yes give only what changes; `weights` always with its four marks:
  `rules set score '{"weights": {"skills": 20, "experience": 20, "ways_of_working": 30, "career": 30}, "shortlist_at": 45}'`.
  Higher weights for the last two move a job up the list; for them to decide the shortlist too, add them to `odds`.
- Under the marks, answer each item of `for_you_to_judge` with what the posting shows, or "it does not say".

Marks are a guess until employers answer. Every thirty applications or so, compare them with the tracker, by role and by
channel, and tell the person what you see.
