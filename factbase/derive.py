"""`factbase derive [--write]`: facts whose value is checked in code.

A fact with a structured `value` may carry a `derive` spec that computes the
value from a local repo:

  {"repo": "~/code/my-app", "kind": "count_regex",
   "files": ["tests/*.py"], "pattern": "^\\s+def test_"}
      number of matches of `pattern` (re.MULTILINE) summed over the files;
      `files` are paths or glob patterns relative to the repo ("file" for one)

  {"repo": "~/code/my-app", "kind": "command", "argv": ["git", "rev-list", "--count", "HEAD"]}
      stdout of the command, stripped; no shell, cwd=repo, 30 s timeout;
      argv[0] must be one of COMMANDS

Both take an optional "ref" (e.g. "origin/main"): files are then read from
that git ref instead of the working tree, so a checked-out feature branch
does not change the answer.

Result per fact:
  match        derived value equals `value`
  mismatch     it does not (lint reports it as an error)
  unavailable  the repo is not on this machine (CI): not an error
  error        the repo is there but the spec fails (file gone, bad ref, exit code)

--write updates `value`, replaces the old value in the claim (only where the
claim states it exactly once, as a standalone number or string) and sets
`date` to today. A mismatch whose claim does not state the old value exactly
once is left untouched and reported.
"""

import datetime as dt
import fnmatch
import glob
import os
import re
import subprocess
from pathlib import Path

KINDS = {"count_regex", "command"}
COMMANDS = {"git", "grep", "wc", "jq", "cat", "ls"}  # no interpreters, nothing with -exec
TIMEOUT = 30


class DeriveError(Exception):
    pass


def spec_errors(spec):
    """Schema problems of one derive spec, as strings."""
    if not isinstance(spec, dict):
        return ["derive must be an object"]
    errs = []
    if spec.get("kind") not in KINDS:
        errs.append(f"derive kind must be one of {sorted(KINDS)}")
    if not isinstance(spec.get("repo"), str) or not spec.get("repo"):
        errs.append("derive needs repo (a path)")
    if "ref" in spec and not (isinstance(spec["ref"], str) and re.fullmatch(r"[\w./-]+", spec["ref"])
                              and not spec["ref"].startswith("-")):
        errs.append("derive ref must be a plain git ref")
    if spec.get("kind") == "count_regex":
        files = spec.get("files", [spec["file"]] if "file" in spec else None)
        if not files or not all(isinstance(f, str) and f and not os.path.isabs(f) and ".." not in f
                                for f in files):
            errs.append("count_regex needs file or files, relative to the repo")
        try:
            re.compile(spec.get("pattern", ""), re.MULTILINE)
            if not spec.get("pattern"):
                errs.append("count_regex needs pattern")
        except re.error as e:
            errs.append(f"count_regex pattern does not compile: {e}")
    if spec.get("kind") == "command":
        argv = spec.get("argv")
        if not (isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv)):
            errs.append("command needs argv, a list of strings")
        elif argv[0] not in COMMANDS:
            errs.append(f"command argv[0] must be one of {sorted(COMMANDS)}")
    extra = set(spec) - {"repo", "kind", "file", "files", "pattern", "argv", "ref"}
    if extra:
        errs.append(f"derive has unknown keys {sorted(extra)}")
    return errs


def _run(argv, cwd):
    try:
        out = subprocess.run(argv, cwd=cwd, capture_output=True, text=True, timeout=TIMEOUT, shell=False)
    except subprocess.TimeoutExpired:
        raise DeriveError(f"{argv[0]} timed out after {TIMEOUT}s") from None
    except OSError as e:
        raise DeriveError(str(e)) from e
    if out.returncode != 0:
        raise DeriveError(f"{' '.join(argv)} exited {out.returncode}: {out.stderr.strip()[:200]}")
    return out.stdout


def _files(repo, spec):
    """(path, text) for every file the spec names."""
    pats = spec.get("files") or [spec["file"]]
    ref = spec.get("ref")
    out = []
    if ref:
        listed = _run(["git", "ls-tree", "-r", "--name-only", ref], repo).splitlines()
        for p in pats:
            hits = sorted(f for f in listed if fnmatch.fnmatchcase(f, p))
            if not hits:
                raise DeriveError(f"no file matches {p} at {ref}")
            out += [(f, _run(["git", "show", f"{ref}:{f}"], repo)) for f in hits]
    else:
        for p in pats:
            hits = sorted(glob.glob(str(repo / p), recursive=True))
            if not hits:
                raise DeriveError(f"no file matches {p}")
            out += [(h, Path(h).read_text(encoding="utf-8", errors="replace")) for h in hits]
    return out


def compute(spec):
    """The derived value, or None if the repo is not on this machine."""
    repo = Path(os.path.expanduser(spec["repo"]))
    if not repo.is_dir():
        return None
    if spec["kind"] == "count_regex":
        rx = re.compile(spec["pattern"], re.MULTILINE)
        return sum(len(rx.findall(text)) for _, text in _files(repo, spec))
    if spec["kind"] == "command":
        if spec["argv"][0] not in COMMANDS:
            raise DeriveError(f"command {spec['argv'][0]!r} not allowed")
        return _run(spec["argv"], repo).strip()
    raise DeriveError(f"unknown kind {spec['kind']!r}")


def _coerce(derived, like):
    if isinstance(like, bool):
        return derived
    if isinstance(like, int):
        return int(str(derived).strip())
    if isinstance(like, float):
        return float(str(derived).strip())
    return str(derived)


def check(fact):
    """{"id", "status", "value", "derived", "msg"} for one fact with derive."""
    row = {"id": fact["id"], "value": fact.get("value"), "derived": None, "msg": ""}
    errs = spec_errors(fact["derive"])
    if errs:
        return dict(row, status="error", msg="; ".join(errs))
    try:
        got = compute(fact["derive"])
    except (DeriveError, OSError, UnicodeDecodeError) as e:
        return dict(row, status="error", msg=str(e))
    if got is None:
        return dict(row, status="unavailable", msg=f"repo {fact['derive']['repo']} not found")
    try:
        got = _coerce(got, fact.get("value"))
    except ValueError:
        return dict(row, status="error", derived=got, msg=f"output {got!r} is not a number")
    row["derived"] = got
    return dict(row, status="match" if got == fact.get("value") else "mismatch")


def _value_re(v):
    s = re.escape(str(v))
    return re.compile(rf"(?<![\w.,]){s}(?![\w]|[.,]\d)")


def run(facts, write=False, today=None):
    """Check every fact with a derive spec (superseded facts are skipped).
    With write, update mismatching facts in place (the list is mutated)."""
    from .store import active
    today = today or dt.date.today().isoformat()
    live = {d["id"] for d in active(facts)}
    rows = []
    for d in facts:
        if "derive" not in d or d["id"] not in live:
            continue
        row = check(d)
        if write and row["status"] == "mismatch":
            hits = _value_re(d["value"]).findall(d["claim"])
            if len(hits) == 1:
                d["claim"] = _value_re(d["value"]).sub(str(row["derived"]), d["claim"])
                row["msg"] = f"written: {d['value']!r} -> {row['derived']!r}"
                d["value"] = row["derived"]
                d["date"] = today
                row["status"] = "written"
            else:
                row["msg"] = (f"not written: the claim states {d['value']!r} {len(hits)} times, "
                              "not exactly once; fix it by hand")
        rows.append(row)
    return rows


def render(rows):
    out = [f"{'status':12s} {'fact':28s} {'value':>8s} {'derived':>8s}  note"]
    for r in rows:
        out.append(f"{r['status']:12s} {r['id']:28s} {str(r['value']):>8s} "
                   f"{str(r['derived']) if r['derived'] is not None else '-':>8s}  {r['msg']}")
    n = {s: sum(1 for r in rows if r["status"] == s) for s in ("match", "mismatch", "written", "unavailable", "error")}
    out.append("\n" + " ".join(f"{k}={v}" for k, v in n.items()))
    return "\n".join(out)
