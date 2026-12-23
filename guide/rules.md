# rules - change, test or explain a rule

If they did not say what they want, run `python3 -m jobsearch rules show` and ask.

- **Explain** ("why was this one dropped?"): run `python3 -m jobsearch screen <posting>` and answer with the rule, the quote from the
  posting and what they said when they made the rule.
- **Change or add:** step 4 of `guide onboard`, for that rule only. `rules try` first, always; then
  `rules add` with `--replace` for an existing id.
- **Remove:** show the rule and what it dropped lately, get a yes, `python3 -m jobsearch rules remove <id>`.
- **An exception, not a rule** ("this one is fine"): `python3 -m jobsearch decide allow <url> --because "<their words>"`, with
  `--rule <id>` when it lifts only one.

## What a rule looks like

```json
{"id": "max-years", "field": "years_required", "op": "at_most", "value": 4, "otherwise": "reject",
 "unless": ["or equivalent"], "because": "four is fine, five is a waste of time", "examples": {"passes": 4, "fails": 5}}
```

`python3 -m jobsearch fields` lists the fields and the `op` that goes with each.

| Key | What goes in it |
|---|---|
| `value` | a number for `at_most` and `at_least`; `true` or `false` for `is`; a list of texts for the rest |
| `otherwise` | `reject` (out), `person_only` (out unless somebody recommends them), `flag` (stays, with a warning) |
| `unknown` | when the posting does not say: `pass` (stays, the default) or `ask` |
| `because` | their words, as they said them |
| `examples` | one value that passes and one that fails, on each side of the line. They run every time |
| `unless` | optional: phrases that waive the rule when the posting has one |
| `exempt` | optional, for words in a text: phrases to ignore first, such as `mid-senior` when `senior` is out |

**A yes/no question of theirs**, once `rules question driving_licence "Does the job require a driving licence?"` has added it (a
question drops nothing until a rule uses it):

```json
{"id": "no-driving", "field": "driving_licence", "op": "is", "value": false, "otherwise": "reject",
 "because": "I do not drive", "examples": {"passes": false, "fails": true}}
```

**A value that depends on another field:** less money outside the capital, or a place that only matters when it is not remote
(`"any"` means no limit there):

```json
{"id": "pay", "field": "salary_max", "op": "at_least",
 "value": {"by": "city", "map": {"Lisbon": 38000}, "default": 34000}, "otherwise": "reject", "because": "...",
 "examples": {"passes": {"city": "Lisbon", "salary_max": 40000}, "fails": {"city": "Porto", "salary_max": 30000}}}
{"id": "where", "field": "city", "op": "one_of",
 "value": {"by": "work_mode", "map": {"remote": "any"}, "default": ["Porto"]}, "otherwise": "reject", "because": "...",
 "examples": {"passes": {"work_mode": "on-site", "city": "Porto"}, "fails": {"work_mode": "on-site", "city": "Lisbon"}}}
```

## If something changed outside

If a command says that something changed outside `jobsearch rules`, run `rules confirm`, read the person what it prints, and
only with their yes run `rules confirm --yes`.

Never edit `me/rules.json` by hand. After adding a question, have a `reader`
answer it in the readings you still have. Every change is logged in `me/rules_log.jsonl`.
