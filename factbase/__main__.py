"""python3 -m factbase <init|propose|review|accept|reject|validate|lint|query|verify|derive|sync>"""

import argparse
import json
import sys

from . import store

ERROR_KINDS = ("schema", "contradiction", "never-say", "derive-mismatch", "derive-error")


def cmd_init(args):
    for p in store.init():
        print(f"created {p}")
    return 0


def cmd_validate(args):
    errs = store.validate(store.load_facts(), store.load_stories())
    store.load_core()  # raises, naming the section, when its shape is wrong
    for e in errs:
        print("ERROR", e)
    print(f"errors={len(errs)}")
    return 1 if errs else 0


def cmd_lint(args):
    from .lint import lint
    findings = lint(store.load_facts(), store.load_stories(), with_acknowledged=args.all)
    for f in findings:
        print(f"{f['kind']:14s} {' '.join(f['ids'])}: {f['msg']}")
    print(f"findings={sum(1 for f in findings if not f['kind'].startswith('ack:'))}")
    return 1 if any(f["kind"] in ERROR_KINDS for f in findings) else 0


def cmd_query(args):
    from .retrieval import Retriever, render
    text = sys.stdin.read() if args.text == "-" else args.text
    if args.file:
        text = open(args.text, encoding="utf-8").read()
    res = Retriever.from_files().query(text, k=args.k)
    print(json.dumps(res, ensure_ascii=False, indent=1) if args.json else render(res, with_core=not args.no_core))
    return 0


def cmd_propose(args):
    from . import sync
    raw = sys.stdin.read() if args.file == "-" else open(args.file, encoding="utf-8").read()
    path, summary = sync.propose(json.loads(raw))
    print(f"{summary}\nin {path}")
    return 0


def cmd_sync(args):
    from . import sync
    path, summary = sync.sync_github(since=args.since)
    print(f"{summary}\ncandidates written to {path}")
    return 0


def cmd_review(args):
    from . import sync
    print(sync.review())
    return 0


def cmd_reject(args):
    from . import sync
    print(f"out of the inbox: {' '.join(sync.reject(args.ids))}")
    return 0


def _number(v):
    for kind in (int, float):
        try:
            return kind(v)
        except ValueError:
            pass
    return v


def cmd_accept(args):
    from . import sync
    structured = None
    if args.subject or args.attribute or args.value is not None:
        if not (args.subject and args.attribute and args.value is not None):
            raise SystemExit("--subject, --attribute and --value go together")
        structured = {"subject": args.subject, "attribute": args.attribute, "value": _number(args.value),
                      "unit": args.unit}
    res = sync.accept(args.ids, supersedes=args.supersedes, context=args.context,
                      allow_near=args.allow_near, structured=structured)
    for cid, (action, fid, findings) in res.items():
        print(f"{cid}: {action}" + (f" -> {fid}" if fid else ""))
        for f in findings:
            if f["kind"] != "nearest":
                print(f"    {f['kind']:14s} {f['msg']}")
    return 0 if all(a in ("added", "merged", "added-context") for a, _, _ in res.values()) else 1


def cmd_derive(args):
    from .derive import render, run
    facts = store.load_facts()
    rows = run(facts, write=args.write)
    print(render(rows))
    if args.write and any(r["status"] == "written" for r in rows):
        errs = store.validate(facts, store.load_stories())
        if errs:
            raise SystemExit("not written, schema errors: " + "; ".join(errs))
        store.save_facts(facts)
    return 1 if any(r["status"] in ("mismatch", "error") for r in rows) else 0


def cmd_verify(args):
    from .verify import render, strip, verify
    text = sys.stdin.read() if args.draft == "-" else open(args.draft, encoding="utf-8").read()
    rows = verify(text)
    ok = all(r["ok"] for r in rows)
    if args.strip:
        if not ok:
            print("not stripped: some sentences fail; run verify without --strip", file=sys.stderr)
            return 1
        print(strip(text))
        return 0
    print(render(rows))
    return 0 if ok else 1


def main(argv=None):
    p = argparse.ArgumentParser(prog="python3 -m factbase")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("init", help="create the empty files of a new profile")
    s = sub.add_parser("propose", help='put {"contexts": [...], "facts": [...]} in the inbox')
    s.add_argument("file", help="JSON file, or - for stdin")
    sub.add_parser("review", help="the candidates waiting for your yes")
    s = sub.add_parser("accept", help="move candidates you agreed to into facts.jsonl")
    s.add_argument("ids", nargs="+", help="candidate ids, or the single word all")
    s.add_argument("--supersedes", metavar="FACT_ID", help="the accepted fact replaces this one")
    s.add_argument("--context", help="context id for a candidate that has none")
    s.add_argument("--allow-near", action="store_true", help="the user looked at the near-duplicates: add anyway")
    for k in ("subject", "attribute", "value", "unit"):
        s.add_argument(f"--{k}")
    s = sub.add_parser("reject", help="take candidates you do not want out of the inbox")
    s.add_argument("ids", nargs="+")
    sub.add_parser("validate", help="schema check of the fact files")
    s = sub.add_parser("lint", help="contradictions, banned phrases, missing sources")
    s.add_argument("--all", action="store_true", help="also show acknowledged findings (facts/lint_allow.json)")
    s = sub.add_parser("query", help="best facts and stories for a posting or a question")
    s.add_argument("text", help="the text, a path with --file, or - for stdin")
    s.add_argument("-k", type=int, default=12)
    s.add_argument("--file", action="store_true")
    s.add_argument("--json", action="store_true")
    s.add_argument("--no-core", action="store_true")
    s = sub.add_parser("verify", help="check a draft whose sentences cite [fact-id]s")
    s.add_argument("draft", help="draft file, or - for stdin")
    s.add_argument("--strip", action="store_true", help="print the draft without citations, only if every sentence passes")
    s = sub.add_parser("derive", help="recompute the facts whose number comes from a local repo")
    s.add_argument("--write", action="store_true", help="update the value where the claim states the old one once")
    s = sub.add_parser("sync", help="candidate facts from your public GitHub (read-only)")
    s.add_argument("source", choices=["github"])
    s.add_argument("--since", help="YYYY-MM-DD; default: the last sync")
    args = p.parse_args(argv)
    try:
        return globals()[f"cmd_{args.cmd}"](args)
    except (FileNotFoundError, json.JSONDecodeError, ValueError) as e:
        print(f"error: {e}" + ("\nrun `python3 -m factbase init` first" if isinstance(e, FileNotFoundError) else ""),
              file=sys.stderr)
        return 2
    except (KeyError, TypeError, AttributeError) as e:
        print(f"error: some data does not have the expected shape ({type(e).__name__}: {e}); try `python3 -m factbase validate`",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
