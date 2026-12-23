# /rules - change, test or explain a rule

`$ARGUMENTS` says what the person wants, in their words. With nothing, run `python3 -m jobsearch rules show` and ask.

- **Explain** ("why was this one dropped?"): run `python3 -m jobsearch screen <posting>` and answer with the rule, the quote from the
  posting and what they said when they made the rule.
- **Change or add:** step 4 of `.claude/commands/onboard.md`, for that rule only. `rules try` first, always; then
  `rules add` with `--replace` for an existing id.
- **Remove:** show the rule and what it dropped lately, get a yes, `python3 -m jobsearch rules remove <id>`.
- **An exception, not a rule** ("this one is fine"): `python3 -m jobsearch decide allow <url> --because "<their words>"`, with
  `--rule <id>` when it lifts only one.

If a command says that something changed outside `jobsearch rules`, run `rules confirm`, read the person what it prints, and
only with their yes run `rules confirm --yes`.

Never edit `me/rules.json` by hand. After adding a question, have a `posting-reader`
answer it in the readings you still have. Every change is logged in `me/rules_log.jsonl`.
