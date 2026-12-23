"""python3 -m jobsearch <guide|sources|fields|rules|check|screen|decide|score|tier|salary|seen|track|guard> ..."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from . import ROOT, home
from . import guide as gu
from . import rules as ru
from . import screen as sc
from . import seen as se
from . import sources as so
from . import tracker as tr
from .posting import FIELDS, PER_YEAR, InputError, check_reading
from .salary import load_salary, salary_ask
from .score import DEFAULT as SCORE
from .score import score, tier


def emit(obj):
    print(json.dumps(obj, ensure_ascii=False, indent=2))


def read_json(arg):
    """A JSON argument: the text itself, a file (@ optional), or - for stdin."""
    if arg.lstrip()[:1] not in ("{", "[", "@", "-") and Path(arg).is_file():
        arg = "@" + arg
    raw = sys.stdin.read() if arg == "-" else Path(arg[1:]).read_text(encoding="utf-8") if arg.startswith("@") else arg
    return json.loads(raw)


# ---------- commands ----------

def cmd_fields(a):
    questions = ru.load()["questions"] if ru.path().exists() else {}
    for name, (kind, what, allowed) in FIELDS.items():
        print(f"{name:20s} {kind:9s} {what}" + (f" ({' | '.join(allowed)})" if allowed else ""))
    for name, q in questions.items():
        print(f"{name:20s} {'yes/no':9s} {q} (your question)")
    print(f"\nEach one as {{\"value\": ..., \"quote\": \"words copied from the posting\"}}; "
          f"salaries also take \"period\": {' | '.join(PER_YEAR)}.")
    print("Operations for a rule:")
    for op, (kinds, words) in ru.OPS.items():
        print(f"  {op:11s} {words} (on {', '.join(sorted(kinds))})")


def cmd_guide(a):
    if a.json:
        print(gu.as_json())
    elif a.topic:
        print(gu.topic(a.topic))
        if a.part:
            print(f"\n(The person asked for this part only: {' '.join(a.part)})")
    else:
        print(gu.index())
    return 0


def _source(a):
    """The source `sources add` describes, from its options."""
    def many(x):
        return [w.strip() for w in x.split(",") if w.strip()] if x else None
    ways = [k for k in ("address", "portal", "script", "by_hand") if getattr(a, k)]
    if len(ways) != 1:
        raise InputError("give one of: an address, --portal, --script or --by-hand (`python3 -m jobsearch guide sources`)")
    s = {"query": a.query, "location": a.location, "days": a.days, "words": many(a.words), "places": many(a.places), "limit": a.limit}
    if a.address:
        found = so.detect(a.address)
        if not found:
            raise InputError(f"nothing known behind {a.address}. Look at the page for a link to where its jobs are listed and add "
                             "that address, or see the other ways with `python3 -m jobsearch guide sources`")
        s = {**found, **({"url": a.address} if found["kind"] == "lever" and ".eu." in a.address else {}), **s}
        name = found.get("board") or found["url"].split("//")[-1].removeprefix("www.").split("/")[0]
    elif a.portal:
        s, name = {"kind": "portal", "portal": a.portal, **s}, f"{a.portal.removesuffix('-search')} {a.query or ''} {a.location or ''}"
    elif a.script:
        s, name = {"kind": "script", "file": a.script, **s}, a.script.removesuffix(".py")
    else:
        s, name = {"kind": "by-hand", "how": a.by_hand, **s}, " ".join(a.by_hand.split()[:4])
    return {"id": a.id or so.slug(name), **{k: v for k, v in s.items() if v is not None}}


def _report(results):
    for r in results:
        print(f"{r['source']}: {r['found']} there, {r['other_words_or_places']} with other words or places, "
              f"{r['seen']} already seen, {len(r['saved'])} saved"
              + (f", {r['left_for_next_time']} left for next time (--limit)" if r["left_for_next_time"] else ""))
        for k in ("saved", "warnings", "errors"):
            for x in r[k]:
                print(f"  {k.removesuffix('s') if k != 'saved' else 'saved'}: {x}")


def cmd_sources(a):
    if a.action is None:
        rows = so.load()
        print("\n".join("- " + so.say(s) for s in rows) if rows else "no sources yet")
        print("\nPortals to search: " + ", ".join(so.portals()))
        print("Companies: the address of their jobs page. How to add anything: `python3 -m jobsearch guide sources`")
        return 0
    if a.action == "remove":
        so.remove(a.id)
        print(f"removed {a.id}")
        return 0
    if a.action == "add":
        s = _source(a)
        found = so.add(s, a.replace)
        print(f"saved {so.say(s)}")
        if found is None:
            return 0
        mine = [j for j in found if so.wanted(s, j)]
        print(f"it has {len(found)} postings now, {len(mine)} of them with your words and places")
        if found and not mine:
            print("none today with those words and places. Some it has, to see whether the words are right:")
        elif not found:
            print("nothing today: open the address and check that it is the right one")
        for j in (mine or found)[:5]:
            print(f"  {j['title']} at {j.get('company') or '?'}, {j.get('location') or 'place not stated'}")
        return 0
    folder = Path(a.save).resolve()
    inside = [(home() / d).resolve() for d in ("inbox", "companies")]
    if not any(folder == d or d in folder.parents for d in inside):
        raise InputError(f"--save must be a folder inside {inside[0]} or {inside[1]}")
    if a.action == "import":
        raw = sys.stdin.read() if a.file == "-" else Path(a.file).read_text(encoding="utf-8")
        results = [so.collect({"id": a.source}, so.items(json.loads(raw)), folder, a.limit or 1000, a.again)]
        _report(results)
        return 1 if results[0]["errors"] else 0
    rows = so.load()
    unknown = set(a.ids) - {s["id"] for s in rows}
    if unknown or not rows:
        raise InputError(f"no source {', '.join(sorted(unknown)) or 'at all'}: `python3 -m jobsearch sources` lists them")
    results, failed, by_hand = [], [], []
    for s in rows:
        if a.ids and s["id"] not in a.ids:
            continue
        if s["kind"] == "by-hand":
            by_hand.append(s)
            continue
        try:
            results.append(so.collect(s, so.listing(s), folder, a.limit or s.get("limit", 25)))
        except InputError as e:
            failed.append(f"{s['id']}: {e}")
    _report(results)
    for x in failed:
        print(f"FAILED {x}")
    for s in by_hand:
        print(f"YOURS  {s['id']}: {s['how']} (then `sources import`)")
    return 1 if failed else 0


def pay_notes(cfg):
    """Where the pay rule and the figures to ask for do not agree."""
    out = []
    for r in cfg["rules"]:
        if r["field"] not in ("salary_min", "salary_max") or r["op"] != "at_least":
            continue
        v = r["value"]
        table = {"anywhere else": v["default"], **v["map"]} if isinstance(v, dict) else {"any city": v}
        figures = {k: n for k, n in table.items() if n != ru.ANY}
        out += [f"{r['id']}: {n:,g} is compared with the pay per YEAR; is it a monthly figure?"
                for n in figures.values() if n < 6000]
        if (home() / "salary.json").exists():
            s = load_salary()
            if min(figures.values()) != s["floor"]:
                out.append(f"{r['id']} drops jobs below {min(figures.values()):,g}, but salary.json has a floor of {s['floor']:,g}")
    return out


def cmd_rules(a):
    if a.action == "show":
        cfg = ru.load()
        for r in cfg["rules"]:
            print(f"- {r['id']}: {ru.say(r, cfg['questions'].get(r['field']))}\n    you said: {r['because']}")
        if cfg["questions"]:
            print("\nQuestions of yours that each posting is asked:")
            for q, text in cfg["questions"].items():
                print(f"- {q}: {text}")
        if cfg["judgment"]:
            print("\nNot checkable, so shown to you and never a filter:")
            for j in cfg["judgment"]:
                print(f"- {j.get('id', '-')}: {j['text']}")
        return 0
    if a.action == "check":
        cfg = ru.load()
        print(f"{len(cfg['rules'])} rules, {2 * len(cfg['rules'])} examples: all do what you agreed to")
        for note in pay_notes(cfg):
            print(f"note: {note}")
        return 0
    if a.action == "confirm":
        cfg = ru.load(unconfirmed_ok=True)
        changed = ru.unconfirmed(cfg)
        if not changed:
            print("nothing to confirm: the rules are as they were last agreed")
            return 0
        now = {f"rule {r['id']}": ru.say(r, cfg["questions"].get(r["field"])) for r in cfg["rules"]}
        now |= {f"question {q}": t for q, t in cfg["questions"].items()}
        now |= {f"judgment {j.get('id', '-')}": j["text"] for j in cfg["judgment"]}
        for k in changed:
            print(f"- {k}: {now.get(k, 'removed')}")
        if a.yes:
            ru.confirm()
            print("confirmed")
        else:
            print("show this to the user; with their yes, `rules confirm --yes`")
        return 0
    if a.action == "remove":
        gone = ru.remove(a.id)
        print(f"removed {a.id}: {gone.get('text') or ru.say(gone)}")
        return 0
    if a.action == "set" and a.value is None:
        cfg = ru.load_or_empty()
        now = {**SCORE, **(cfg.get("score") or {})} if a.name == "score" else cfg.get(a.name)
        print(f"{a.name} is now: {json.dumps(now)}")
        return 0
    if a.action == "set":
        ru.set_option(a.name, a.value if a.name == "currency" else read_json(a.value))
        print(f"{a.name}: {a.value}")
        return 0
    if a.action == "question":
        ru.add_question(a.name, a.text)
        print(f"each posting will be asked: {a.text}")
        return 0
    if a.action == "judgment":
        ru.add_judgment(a.id, a.text, a.because)
        print(f"kept for you to judge, never a filter: {a.text}")
        return 0
    rule = read_json(a.rule)
    cfg = ru.load_or_empty()
    errs = ru.rule_errors(rule, cfg["questions"])
    if errs:
        raise InputError("\n".join(errs))
    print(f"{rule['id']}: {ru.say(rule, cfg['questions'].get(rule['field']))}")
    ex = rule["examples"]
    print(f"  passes: {ru.show_example(ex['passes'])}    does not: {ru.show_example(ex['fails'])}")
    for note in pay_notes({"rules": [rule]}):
        print(f"  note: {note}")
    if a.action == "try":
        n, changes, unusable = sc.preview(rule, [home() / "companies", home() / "inbox"], cfg)
        what = "postings you have read"
        if not n:
            n, changes, _ = sc.preview(rule, [ROOT / "examples" / "postings"], cfg)
            what = "invented example postings (you have none of your own yet)"
        print(f"  on the {n} {what}, it changes {len(changes)}" + (":" if changes else ""))
        if unusable:
            print(f"  {unusable} more could not be compared: run `check` on them")
        for c in changes:
            print(f"    {c['posting']}: {c['before']} -> {c['after']}")
        print("  not saved: show this to the user, and use `rules add` once they agree")
        return 0
    ru.add(rule, a.replace)
    print("  saved")
    return 0


def cmd_check(a):
    p = Path(a.posting)
    text, reading = sc.read_pair(p)
    questions = ru.load()["questions"] if ru.path().exists() else {}
    values, problems = check_reading(reading, text, questions)
    emit({"backed_by_the_posting": values, "set_aside": problems})
    return 1 if problems else 0


def cmd_screen(a):
    cfg, decisions, out = ru.load(), sc.load_decisions(), []
    paths = []
    for x in a.postings:
        p = Path(x)
        paths += sorted(q for q in p.rglob("*.md") if q.with_suffix(".reading.json").exists()) if p.is_dir() else [p]
    if not paths:
        raise InputError("no posting with a reading next to it in there")
    for p in paths:
        text, reading = sc.read_pair(p)
        fm = sc.front_matter(text)
        res = sc.screen(reading, text, cfg, decisions, fm.get("url", ""), a.through_person)
        out.append({"posting": str(p), **res})
        if not a.json:
            print(sc.render(res, f"{fm.get('title', p.stem)} at {fm.get('company', '?')}") + "\n")
    if a.json:
        emit(out)
    return 0


def cmd_decide(a):
    p = Path(a.url)
    url = sc.front_matter(p.read_text(encoding="utf-8")).get("url", "") if p.is_file() else a.url
    d = sc.decide(url, a.decision, a.because, a.rule)
    print(f"recorded: {d['decision']} {d['url']} (rule {d['rule']}): {d['because']}")
    return 0


def cmd_score(a):
    cfg = ru.load_or_empty().get("score")
    emit(score({"skills": a.skills, "experience": a.experience,
                "ways_of_working": a.ways_of_working, "career": a.career}, cfg))
    return 0


def cmd_tier(a):
    t, why = tier(read_json(a.form))
    print(f"{t}: {why}")
    return 0


def cmd_salary(a):
    emit(salary_ask(load_salary(), a.city, a.band_min, a.band_max, a.currency, a.contractor))
    return 0


def cmd_seen(a):
    if a.company:
        emit(se.company(a.company))
    elif a.stale is not None:
        emit(se.stale(a.stale))
    elif a.mark:
        print(f"recorded {se.mark(read_json(a.mark))} postings")
    else:
        emit(se.split(sys.stdin.read()))
    return 0


def cmd_track(a):
    path = home() / "tracker.csv"
    tr.create(path)
    if a.action == "validate":
        errors, warnings = tr.validate(path)
        for n, msg in errors:
            print(f"line {n}: {msg}")
        print(f"errors={len(errors)} warnings={len(warnings)}")
        return 1 if errors else 0
    t = tr.Tracker(path)
    if getattr(a, "commit", None):
        tr.own_repo(path)  # before changing anything
    if a.action == "list":
        for n, r in t.rows():
            if not a.status or r["status"].startswith(a.status):
                print(f"{n:4d}  {r['date']}  {r['status']:28s} {r['company']} / {r['role']}")
        return 0
    if a.action == "show":
        n = t.select(a.line, a.company)
        emit({"line": n, **t.row(n)})
        return 0
    given = {c: getattr(a, c) for c in tr.COLUMNS if getattr(a, c, None) is not None}
    if a.action == "add":
        n = t.add(given, allow_duplicate=a.allow_duplicate)
        print(f"added line {n}")
    else:
        if a.line is None and not a.by_company:
            raise InputError("say which row: its line number, or --by-company")
        n = t.select(a.line, a.by_company)
        if a.append_notes:
            old = t.row(n)["notes"]
            given["notes"] = f"{old} | {a.append_notes}" if old else a.append_notes
        t.update(n, given)
        print(f"changed line {n}: {', '.join(given)}")
    if a.commit:
        tr.commit(path, a.commit, a.paths)
        print("committed")
    return 0


def build():
    ap = argparse.ArgumentParser(prog="python3 -m jobsearch")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("guide", help="START HERE: where the person is, what can be done and how")
    p.add_argument("topic", nargs="?")
    p.add_argument("part", nargs="*", help="a part of the topic, in words")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_guide)

    p = sub.add_parser("sources", help="where postings come from: list, add, remove, fetch, import", description=so.__doc__,
                       formatter_class=argparse.RawDescriptionHelpFormatter)
    p.set_defaults(fn=cmd_sources)
    s = p.add_subparsers(dest="action")
    q = s.add_parser("add", help="read a source once and, if it works, keep it")
    q.add_argument("address", nargs="?", help="a company's jobs page, or a feed")
    q.add_argument("--portal", help="one of: " + ", ".join(so.portals()))
    q.add_argument("--script", metavar="FILE.py", help="a script in <home>/sources/ that prints postings as JSON")
    q.add_argument("--by-hand", metavar="HOW", help="what you, the agent, have to do each time")
    q.add_argument("--query", help="words to search, on a portal")
    q.add_argument("--location", help="place to search, on a portal")
    q.add_argument("--days", type=int, help="posted in the last N days, on a portal")
    q.add_argument("--words", help="keep only titles with one of these, separated by commas")
    q.add_argument("--places", help="keep only these places, separated by commas; a posting with no place stays")
    q.add_argument("--limit", type=int, help="most postings to save each time (default 25)")
    q.add_argument("--id", help="a short name; made up from the rest when missing")
    q.add_argument("--replace", action="store_true")
    q = s.add_parser("remove")
    q.add_argument("id")
    q = s.add_parser("fetch", help="save the new postings of every source, or of some")
    q.add_argument("ids", nargs="*")
    q.add_argument("--save", required=True, metavar="FOLDER")
    q.add_argument("--limit", type=int)
    q = s.add_parser("import", help="save postings you already have, as JSON: title, company, location, url, text or html")
    q.add_argument("file", help="JSON file, or - for stdin")
    q.add_argument("--save", required=True, metavar="FOLDER")
    q.add_argument("--again", action="store_true", help="save them even if they were seen before")
    q.add_argument("--from", dest="source", default="import", metavar="WHERE", help="where they came from, in a word")
    q.add_argument("--limit", type=int)

    sub.add_parser("fields", help="what can be read in a posting and what a rule can use").set_defaults(fn=cmd_fields)

    p = sub.add_parser("rules", help="your rules: show, try, add, remove, check, confirm, question, judgment")
    p.set_defaults(fn=cmd_rules)
    s = p.add_subparsers(dest="action", required=True)
    s.add_parser("show", help="every rule in one sentence, with your words")
    s.add_parser("check", help="run every rule on its own examples")
    q = s.add_parser("confirm", help="show what was edited by hand; with --yes, accept it")
    q.add_argument("--yes", action="store_true", help="the user has seen it and agrees")
    for name, what in (("try", "say what a rule would do, without saving it"), ("add", "save a rule the user agreed to")):
        q = s.add_parser(name, help=what)
        q.add_argument("rule", help="the rule as JSON, @file or - for stdin")
        if name == "add":
            q.add_argument("--replace", action="store_true")
    q = s.add_parser("remove")
    q.add_argument("id")
    q = s.add_parser("set", help="currency, exchange rates, or the weights of the score")
    q.add_argument("name", choices=("currency", "rates", "score"))
    q.add_argument("value", nargs="?", help="EUR; '{\"USD\": 0.9}'; '{\"shortlist_at\": 50}'. Without it, show what there is and "
                                            "change nothing; '{}' goes back to the default")
    q = s.add_parser("question", help="add a yes/no question every posting is asked, so a rule can use it")
    q.add_argument("name")
    q.add_argument("text")
    q = s.add_parser("judgment", help="keep something that cannot be checked: shown, never a filter")
    q.add_argument("id")
    q.add_argument("text")
    q.add_argument("--because", default="")

    p = sub.add_parser("check", help="is a reading backed by its posting?")
    p.add_argument("posting", help="posting .md with its .reading.json next to it")
    p.set_defaults(fn=cmd_check)

    p = sub.add_parser("screen", help="apply your rules and decisions to postings already read")
    p.add_argument("postings", nargs="+", help="posting files or folders")
    p.add_argument("--through-person", action="store_true", help="the job reached the user through a person")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_screen)

    p = sub.add_parser("decide", help="record a decision the user took on one posting")
    p.add_argument("decision", choices=("allow", "skip"))
    p.add_argument("url", help="the posting's url, or its file")
    p.add_argument("--because", required=True, help="the user's own words")
    p.add_argument("--rule", default="*", help="allow only what this rule stopped (default: any)")
    p.set_defaults(fn=cmd_decide)

    p = sub.add_parser("score", help="total, label and shortlist from four marks")
    for k in ("skills", "experience", "ways-of-working", "career"):
        p.add_argument(f"--{k}", type=float, required=True)
    p.set_defaults(fn=cmd_score)

    p = sub.add_parser("tier", help="auto, review or yours, from the applier's report")
    p.add_argument("form", help="the report as JSON, @file or -")
    p.set_defaults(fn=cmd_tier)

    p = sub.add_parser("salary", help="the figure to write in a form")
    p.add_argument("--city")
    p.add_argument("--band-min", type=float)
    p.add_argument("--band-max", type=float)
    p.add_argument("--currency")
    p.add_argument("--contractor", action="store_true")
    p.set_defaults(fn=cmd_salary)

    p = sub.add_parser("seen", help="which postings are new; what is open at a company", description=se.__doc__,
                       formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--company", nargs="+")
    p.add_argument("--stale", type=int, metavar="DAYS")
    p.add_argument("--mark", metavar="JSON", help='[{"url": ..., "status": ..., "why": ...}], or a file with it')
    p.set_defaults(fn=cmd_seen)

    p = sub.add_parser("track", help="the application tracker")
    p.set_defaults(fn=cmd_track)
    s = p.add_subparsers(dest="action", required=True)
    s.add_parser("validate")
    q = s.add_parser("list")
    q.add_argument("--status")
    q = s.add_parser("show")
    q.add_argument("line", nargs="?", type=int)
    q.add_argument("--company")
    for name in ("add", "set"):
        q = s.add_parser(name)
        for c in tr.COLUMNS:
            q.add_argument(f"--{c.replace('_', '-')}", dest=c)
        q.add_argument("--commit", metavar="MESSAGE", help="commit in your own folder's git repo")
        q.add_argument("--paths", nargs="*", default=[], help="other files to commit with it")
        if name == "add":
            q.add_argument("--allow-duplicate", action="store_true")
        else:
            q.add_argument("line", nargs="?", type=int)
            q.add_argument("--by-company", help="pick the row by company instead of by line")
            q.add_argument("--append-notes")

    sub.add_parser("guard", help="look for text aimed at AI agents in a posting (tools/posting_guard.py)", add_help=False)
    return ap


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["guard"]:
        return subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "posting_guard.py"), *argv[1:]]).returncode
    a = build().parse_args(argv)
    try:
        return a.fn(a) or 0
    except (InputError, tr.TrackerError, json.JSONDecodeError, FileNotFoundError, subprocess.CalledProcessError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    except UnicodeDecodeError as e:
        print(f"error: a file is not saved as UTF-8 ({e})", file=sys.stderr)
        return 2
    except (KeyError, TypeError, AttributeError, ValueError) as e:
        print(f"error: some data does not have the expected shape ({type(e).__name__}: {e})", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
