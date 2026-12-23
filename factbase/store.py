"""Load and save the fact base, and validate its schema."""

import json
import re
from pathlib import Path

from . import FACTS, STORIES, CORE, CONTEXTS

FACT_FIELDS = {"id", "context", "claim", "detail", "source", "date", "verified", "tags",
               "entities", "do_not_say", "supersedes", "subject", "attribute", "value", "unit", "derive"}
REQUIRED = ("id", "context", "claim", "source", "date", "verified", "tags", "entities", "do_not_say")
STRUCTURED = ("subject", "attribute", "value")
CONTEXT_KINDS = {"job", "education", "research", "project", "self-study", "volunteering"}
ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def load_facts(path=FACTS):
    facts = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                facts.append(json.loads(line))
            except json.JSONDecodeError as e:
                raise ValueError(f"{path}:{n}: {e}") from e
    return facts


def save_facts(facts, path=FACTS):
    with open(path, "w", encoding="utf-8") as f:
        for d in facts:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")


def load_stories(path=STORIES):
    with open(path, encoding="utf-8") as f:
        stories = json.load(f)
    errs = story_errors(stories)
    if errs:
        raise ValueError(f"{path}:\n  " + "\n  ".join(errs))
    return stories


def story_errors(stories):
    if not isinstance(stories, list):
        return ["must be a list of stories"]
    errs = []
    for s in stories:
        if not isinstance(s, dict):
            errs.append(f"not a story: {s!r}")
            continue
        errs += [f"{s.get('id', '?')}: {k} must be text" for k in ("id", "context", "title", "thread")
                 if not isinstance(s.get(k), str)]
        if not isinstance(s.get("use_for", ""), str):
            errs.append(f"{s.get('id', '?')}: use_for must be text, one sentence")
        if not (isinstance(s.get("fact_ids"), list) and all(isinstance(i, str) for i in s["fact_ids"])):
            errs.append(f"{s.get('id', '?')}: fact_ids must be a list of fact ids")
    return errs


def save_stories(stories, path=STORIES):
    Path(path).write_text(json.dumps(stories, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def load_contexts(path=CONTEXTS):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_contexts(contexts, path=None):
    Path(path or CONTEXTS).write_text(json.dumps(contexts, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


CONTEXT_FIELDS = ("id", "name", "kind", "period", "role", "source")  # optional: aliases, repos


def context_errors(c):
    errs = [f"context {c.get('id')}: missing {k}" for k in CONTEXT_FIELDS if not c.get(k) or c.get(k) == "?"]
    if c.get("id") and not ID_RE.match(c["id"]):
        errs.append(f"context {c['id']}: id is not kebab-case")
    if c.get("kind") not in CONTEXT_KINDS:
        errs.append(f"context {c.get('id')}: kind {c.get('kind')!r} not in {sorted(CONTEXT_KINDS)}")
    return errs


def load_core(path=CORE):
    with open(path, encoding="utf-8") as f:
        core = json.load(f)
    errs = core_errors(core)
    if errs:
        raise ValueError(f"{path}:\n  " + "\n  ".join(errs))
    return core


def core_errors(core):
    """Sections are lists of {id, rule, source}, or {"rule": ..., "items": [...]}."""
    if not isinstance(core, dict):
        return ["must be a JSON object"]
    errs = []
    for sec, val in core.items():
        if sec in ("about", "github_user"):
            ok, want = isinstance(val, str), "text"
        elif sec == "translations":
            ok, want = isinstance(val, dict) and all(isinstance(v, str) for v in val.values()), "words and their English"
        elif sec in ("honest_gaps", "global_do_not_say"):
            ok = isinstance(val, dict) and isinstance(val.get("rule"), str) and isinstance(val.get("items"), list) \
                and all(isinstance(i, str) for i in val["items"])
            want = '{"rule": "...", "items": ["...", ...]}'
        else:
            ok = isinstance(val, list) and all(isinstance(r, dict) and isinstance(r.get("id"), str)
                                               and isinstance(r.get("rule"), str) for r in val)
            want = 'a list of {"id": "...", "rule": "one sentence", "source": "..."}'
        if not ok:
            errs.append(f"{sec} must be {want}")
    return errs


def core_rules(core):
    """Flatten core.json into (section, id, text) triples."""
    out = []
    for sec, val in core.items():
        if sec in ("about", "github_user", "translations"):
            continue
        if isinstance(val, list):
            for r in val:
                out.append((sec, r["id"], r["rule"]))
        elif isinstance(val, dict) and "items" in val:
            out.append((sec, sec.replace("_", "-"), val["rule"] + " " + "; ".join(val["items"])))
    return out


def core_do_not_say(core):
    """Phrases banned everywhere: honest gaps and the global list."""
    out = []
    for sec in ("honest_gaps", "global_do_not_say"):
        if sec in core:
            out += core[sec]["items"]
    return out


def validate(facts, stories, contexts=None):
    """Schema errors as a list of strings."""
    errs = []
    ids = set()
    for d in facts:
        fid = d.get("id", "?")
        for k in REQUIRED:
            if k not in d:
                errs.append(f"{fid}: missing field {k}")
        extra = set(d) - FACT_FIELDS
        if extra:
            errs.append(f"{fid}: unknown fields {sorted(extra)}")
        if not ID_RE.match(fid):
            errs.append(f"{fid}: id is not kebab-case")
        if fid in ids:
            errs.append(f"{fid}: duplicate id")
        ids.add(fid)
        if "date" in d and not DATE_RE.match(str(d["date"])):
            errs.append(f"{fid}: date is not YYYY-MM-DD")
        for k in ("tags", "entities", "do_not_say"):
            if k in d and not isinstance(d[k], list):
                errs.append(f"{fid}: {k} must be a list")
        if not isinstance(d.get("verified"), bool):
            errs.append(f"{fid}: verified must be a bool")
    try:
        contexts = load_contexts() if contexts is None else contexts
    except FileNotFoundError:
        contexts = None
    ctx_ids = {c["id"] for c in contexts} if contexts is not None else None
    for c in contexts or []:
        if len(c) > 1:  # test fixtures pass bare {"id": ...}
            errs += context_errors(c)
    for d in facts:
        if ctx_ids is not None and d.get("context") not in ctx_ids:
            errs.append(f"{d.get('id')}: unknown context {d.get('context')!r}")
        present = [k for k in STRUCTURED if k in d]
        if present and len(present) != len(STRUCTURED):
            errs.append(f"{d['id']}: subject, attribute and value go together (has {present})")
        if "unit" in d and "value" not in d:
            errs.append(f"{d['id']}: unit without value")
        if "derive" in d:
            from .derive import spec_errors
            if "value" not in d:
                errs.append(f"{d['id']}: derive without a structured value")
            errs += [f"{d['id']}: {e}" for e in spec_errors(d["derive"])]
    for d in facts:
        if d.get("supersedes") and d["supersedes"] not in ids:
            errs.append(f"{d['id']}: supersedes unknown id {d['supersedes']}")
    sids = set()
    ctx_of = {d["id"]: d.get("context") for d in facts}
    retired = {d["supersedes"] for d in facts if d.get("supersedes")}
    for s in stories:
        if "context" not in s:
            errs.append(f"{s['id']}: story has no context")
        for fid in s["fact_ids"]:
            if fid in retired:
                errs.append(f"{s['id']}: cites superseded fact {fid}")
            if fid in ctx_of and ctx_of[fid] != s.get("context"):
                errs.append(f"{s['id']}: fact {fid} is in context {ctx_of[fid]}, the story in {s.get('context')}")
        if s["id"] in sids or s["id"] in ids:
            errs.append(f"{s['id']}: duplicate story id")
        sids.add(s["id"])
        for fid in s["fact_ids"]:
            if fid not in ids:
                errs.append(f"{s['id']}: unknown fact id {fid}")
    return errs


def active(facts):
    """Facts not superseded by another fact."""
    gone = {d["supersedes"] for d in facts if d.get("supersedes")}
    return [d for d in facts if d["id"] not in gone]


def init():
    """Create the empty files a new profile needs; existing ones are left alone."""
    created = []
    for path, content in ((FACTS, ""), (STORIES, "[]\n"), (CONTEXTS, "[]\n"),
                          (CORE, json.dumps(EMPTY_CORE, ensure_ascii=False, indent=2) + "\n")):
        if not path.exists():
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            created.append(path)
    return created


EMPTY_CORE = {
    "about": "Always loaded, never retrieved. Each rule is {id, rule, source}.",
    "github_user": "",
    "identity": [],
    "form_defaults": [],
    "skills": [],
    "never_inflate": [],
    "honest_gaps": {"rule": "Never claim any of these.", "items": []},
    "wants": [],
    "writing": [],
    "global_do_not_say": {"rule": "Never in any text, whatever the facts cited.", "items": [
        "expert", "extensive experience", "deep knowledge", "strong background", "proven track record",
        "passionate", "your mission", "hit the ground running"]},
}
