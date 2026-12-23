"""python3 -m jobsearch <fields|rules|check|screen|decide|score|tier|salary|seen|track|guard> ..."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from . import ROOT, home
from . import rules as ru
from . import screen as sc
from . import seen as se
from . import tracker as tr
from .posting import FIELDS, PER_YEAR, InputError, check_reading
from .salary import load_salary, salary_ask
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
