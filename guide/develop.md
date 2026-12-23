# develop - when nothing here does what they ask

Try first what needs no code: a question of their own (`rules question`), a judgment, a source (`guide sources`), the weights
(`rules set score`), or a text in `guide/`, `me/voice.md` or `templates/`, which are plain files.

You may change the code. Tell the person what you are going to change, and that an update of this repo may collide with it.

| To change | File |
|---|---|
| What can be read in a posting, and how a quote is checked | `jobsearch/posting.py`: `FIELDS`, `check_reading`. A new field needs an entry in `FIELDS`; if its value must be in the quote, also in `VALUE_IN_QUOTE` |
| What a rule can compare | `jobsearch/rules.py`: `OPS` (the words of the sentence), `met` (the comparison) |
| How results are decided and shown | `jobsearch/screen.py` |
| A company system that `sources add` recognises | `jobsearch/sources.py`: a pattern in `BOARDS`, a function that returns its postings, and its name in `listing` |
| A new portal search | `.agents/skills/<name>/cli/src/cli.ts`. It is found by itself if `search -q -l --jobage -n` prints `{"results": [{"title", "company", "location", "url", "date"}]}` and `detail <url> --format json` prints `{"description"}` |
| The score and the tiers | `jobsearch/score.py` |
| What is checked in a letter | `factbase/verify.py` |
| What `guide` says can be done | `CAN` in `jobsearch/guide.py`; a new topic is a new file in `guide/` |

To add one site for one person, `guide sources` is enough.

Every change comes with a test that fails without it: `python3 -m unittest discover -s tests -t .`. Python 3.10 or later,
standard library only; the portal searches are TypeScript, run with Bun, with no packages. Nothing from `me/` goes in a commit, an issue or a test; use `examples/`.

Two things stay as they are, because the rest rests on them: code decides whether a posting passes, never you; and nothing
is sent without the person's yes.
