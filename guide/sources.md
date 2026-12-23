# sources - where postings come from, and how to add any other place

`python3 -m jobsearch sources` lists what there is. Adding one never needs a change in this repo. Take the first way that fits:

| They have | Do |
|---|---|
| A company they like | `python3 -m jobsearch sources add <address of its jobs page>`. It recognises Greenhouse, Lever, Ashby, Recruitee, Personio and Teamtailor, also behind the company's own page |
| A site or newsletter with an RSS or Atom feed | `python3 -m jobsearch sources add <address of the feed>` |
| A search on LinkedIn (any country), Tecnoempleo (Spain, tech) or jobs.ch (Switzerland) | `python3 -m jobsearch sources add --portal linkedin-search --query "data analyst" --location "Porto, Portugal" --days 14` |
| An API, or a page that always has the same shape | a script, below |
| An MCP server, a browser, a site you have to look at | `python3 -m jobsearch sources add --by-hand "Call search_jobs of the acme MCP with 'data analyst'"`: `fetch` reminds you, and you hand over what you got with `import`. If you do not have that tool now, add it anyway and say it has to be connected in their agent |
| A newsletter by email | if you can read their mail, `--by-hand` too; if not, they paste it, and you `import` the postings in it. Many have a feed as well |
| A posting they paste, a message, a PDF | `import`, now, with nothing to save as a source |

A big company has hundreds of postings. `--words "data,analyst"` keeps the titles with one of those words, and
`--places "Porto,Remote"` those places. They save reading: use them for what
to collect from that place ("only the engineering ones"), and a rule for what the person wants everywhere. What is left out is
counted. `--limit` is the most to save from each source each time.

`add` reads the source once and saves it only if that works. If the page is not recognised, look in it for a link such as
"see all jobs" and try that address. If a site answers 401, 403 or 429, it does not want this: tell the person, and do not
look for a way around.

## Handing over postings you got yourself

```bash
python3 -m jobsearch sources import postings.json --from acme-mcp --save me/inbox/<date>
```

```json
[{"title": "Data Analyst", "company": "Acme", "location": "Porto", "url": "https://acme.example/jobs/1",
  "text": "the posting, complete, in its own words"}]
```

`title` and `company` are required, and `url` unless you bring the text. `--again` saves a posting that was already seen, for when
the person comes back to it. With `html` instead of `text`, hidden text is found and taken out. With neither, the
page is read from `url`. Never write a summary of yours in `text`: rules compare the employer's own words.
When the person has only a message from somebody, that message is the text: import it as it is, ask for the link, and say that
what it does not mention could not be checked.

## A script

Save it as `me/sources/<name>.py`: it prints that same JSON, with Python's standard library only. Then
`python3 -m jobsearch sources add --script <name>.py`.

```python
import json, urllib.request
jobs = json.load(urllib.request.urlopen("https://acme.example/api/jobs", timeout=30))
print(json.dumps([{"title": j["name"], "company": "Acme", "location": j["city"], "url": j["link"], "html": j["body"]}
                  for j in jobs]))
```

Show the person what the script reads before adding it. A script that changes later is not run until it is added again with
`--replace`.

## A whole new portal, to share

Only when it is worth contributing: `guide develop`.
