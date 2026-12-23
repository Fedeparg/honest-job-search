"""guide: what this can do and how, for the agent that is helping somebody.

`python3 -m jobsearch guide` prints where the person is and what can be done, with the command for each thing.
`python3 -m jobsearch guide <topic>` prints one topic, a file of guide/.

CAN is checked by the tests: every command in it exists.
"""

import json

from . import ROOT, home
from . import rules as ru
from . import sources as so
from .posting import InputError

J, F = "python3 -m jobsearch", "python3 -m factbase"

# (what the person may ask, how it is done)
CAN = [
    ("Get started, or change what they told you about themselves", ["guide onboard"]),
    ("Look for jobs now", ["guide scrape"]),
    ("Apply to one, or to the ones on the list", ["guide apply"]),
    ("\"Is this job for me?\", with a link or a pasted text", ["guide apply"]),
    ("See their rules, or why a posting was dropped", [f"{J} rules show", f"{J} screen <posting>"]),
    ("Add, change or remove a filter", ["guide rules"]),
    ("Filter on something that is not on the list of fields", [f"{J} fields", f"{J} rules question <name> \"<yes/no question>\""]),
    ("Keep an eye on something no code can check (\"a nice team\")", [f"{J} rules judgment <id> \"<question>\" --because \"<their words>\""]),
    ("\"This one is fine\" or \"not this one\", against the rules", [f"{J} decide allow <url> --because \"<their words>\"",
                                                                 f"{J} decide skip <url> --because \"<their words>\""]),
    ("Follow a company", [f"{J} sources add <address of its jobs page>"]),
    ("Search a job portal, or add a search", [f"{J} sources add --portal <portal> --query \"<title>\" --location \"<place>\""]),
    ("Add any other site, feed, newsletter or tool (an MCP server, an API) with jobs", ["guide sources"]),
    ("See or stop the places it looks in", [f"{J} sources", f"{J} sources remove <id>"]),
    ("Pay in another currency, or a different weight for each mark", [f"{J} rules set rates '{{\"USD\": 0.9}}'",
                                                                      "guide evaluation"]),
    ("What to ask for in a form", [f"{J} salary --city <city>"]),
    ("Write or review a letter, a form answer or a message", ["guide letters", "guide writing"]),
    ("A CV", ["guide cv"]),
    ("Prepare an interview", ["guide interview"]),
    ("What they applied to, and who has not answered", [f"{J} track list", f"{J} seen --stale 45"]),
    ("What you know about them, or the facts closest to a job", [f"{F} query \"<text>\"", f"{F} review"]),
    ("Something none of this does", ["guide develop"]),
]


def topics():
    out = {}
    for p in sorted((ROOT / "guide").rglob("*.md")):
        first = p.read_text(encoding="utf-8").splitlines()[0]
        out[p.stem] = (p, first.lstrip("# ").split(" - ", 1)[-1])
    return out


def topic(name):
    found = topics()
    if name not in found:
        raise InputError(f"no topic {name!r}; there are: {', '.join(found)}")
    return found[name][0].read_text(encoding="utf-8").rstrip()


def state():
    """Where the person is, one line each, and the next step."""
    me = home()
    facts = me / "facts" / "facts.jsonl"
    n_facts = len(facts.read_text(encoding="utf-8").splitlines()) if facts.exists() else 0
    out, nxt = [f"facts about them: {n_facts}"], None
    try:
        cfg = ru.load() if ru.path().exists() else None
        out.append(f"rules: {len(cfg['rules'])}" if cfg else "rules: none yet")
    except InputError as e:
        cfg, nxt = None, "the rules need attention before anything is screened (`rules check`)"
        out.append(f"rules: {str(e).splitlines()[0]}")
    try:
        found = so.load()
        out.append(f"places it looks in: {len(found)}")
    except InputError as e:
        found, nxt = [], "sources.json needs fixing"
        out.append(str(e).splitlines()[0])
    out.append(f"figures to ask for: {'yes' if (me / 'salary.json').exists() else 'not yet'}")
    read = [p for p in (me / "inbox").rglob("*.md") if p.with_suffix(".reading.json").exists()]
    unread = [p for p in (me / "inbox").rglob("*.md") if not p.with_suffix(".reading.json").exists() and p.name != "answers.md"]
    if read or unread:
        out.append(f"inbox: {len(unread)} postings to read, {len(read)} read")
    rows = _statuses(me)
    if rows:
        out.append("applications: " + ", ".join(f"{n} {k}" for k, n in rows.items()))
    nxt = nxt or ("`guide onboard`: there is no profile yet" if not (n_facts and cfg) else
                  "`guide onboard search`: there is nowhere to look yet" if not found else
                  "`guide scrape` from step 2: there are postings waiting" if read or unread else
                  "`guide apply`: some are chosen and not sent" if rows.get("to_apply") or rows.get("to_review") else
                  "`guide scrape`: look for new postings")
    return out, nxt


def _statuses(me):
    from .tracker import Tracker, TrackerError
    p, count = me / "tracker.csv", {}
    if p.exists():
        try:
            for _, r in Tracker(p).rows():
                k = r["status"].split(" ")[0]
                count[k] = count.get(k, 0) + 1
        except TrackerError as e:
            return {f"(tracker.csv: {e})": 0}
    return count


def index():
    lines, nxt = state()
    out = ["WHERE THEY ARE", *("  " + x for x in lines), f"  next: {nxt}", "",
           "WHAT CAN BE DONE (`guide x` is short for `python3 -m jobsearch guide x`)"]
    for ask, how in CAN:
        out += [f"- {ask}", *("    " + h for h in how)]
    out += ["", "TOPICS", *(f"  {name:12s} {what}" for name, (_, what) in topics().items()), "",
            "Every command explains itself with --help. Tell the person what fits what they said, in their words; "
            "do not read them this list."]
    return "\n".join(out)


def as_json():
    lines, nxt = state()
    return json.dumps({"state": lines, "next": nxt, "can": [{"ask": a, "how": h} for a, h in CAN],
                       "topics": {k: v[1] for k, v in topics().items()}}, ensure_ascii=False, indent=2)
