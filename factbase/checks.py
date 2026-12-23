"""Checks shared by `lint` (whole base) and `accept` (one fact at insert time).

- duplicate:       same subject + attribute + value as another fact. On insert
                   the sources are merged into the existing fact; no new fact.
- near-duplicate:  same context and very similar words (Jaccard at or above
                   NEAR). Reported; you decide.
- contradiction:   same subject + attribute, different value. Blocks.
- never-say:       the claim contains another fact's do_not_say (same context)
                   or a phrase banned in core.json. Blocks.

Nothing is overwritten: an update is a new fact with `supersedes`, and the
superseded fact stays in facts.jsonl but is never retrieved.
"""

import re

from . import store
from .lint import _contains, _phrase
from .retrieval import tokenize
from .tokens import _norm, _present

NEAR = 0.6


def _key(d):
    return (d["subject"], d["attribute"]) if "subject" in d else None


def _val(v):
    return str(v).strip().lower() if not isinstance(v, (int, float)) else float(v)


def jaccard(a, b):
    ta, tb = set(tokenize(a, glossary=False)), set(tokenize(b, glossary=False))
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def check_one(new, facts, core=None):
    """Findings for one new fact against the active facts (excluding itself
    and the fact it supersedes)."""
    core = core if core is not None else {}
    others = [d for d in store.active(facts)
              if d["id"] != new["id"] and d["id"] != new.get("supersedes")]
    out = []
    k = _key(new)
    if k:
        for d in others:
            if _key(d) == k:
                if _val(d["value"]) == _val(new["value"]):
                    out.append({"kind": "duplicate", "ids": [new["id"], d["id"]], "block": False,
                                "msg": f"same {k[0]} / {k[1]} = {new['value']!r} as {d['id']}"})
                else:
                    out.append({"kind": "contradiction", "ids": [new["id"], d["id"]], "block": True,
                                "msg": f"{k[0]} / {k[1]}: {new['value']!r} here, {d['value']!r} in {d['id']}"})
    text = new["claim"]
    for d in others:
        if d.get("context") != new.get("context"):
            continue
        for p in d["do_not_say"]:
            if _contains(text, _phrase(p)):
                out.append({"kind": "never-say", "ids": [new["id"], d["id"]], "block": True,
                            "msg": f"claim contains {p!r}, banned by {d['id']}"})
    if "honesty" not in new.get("tags", []):
        for p in new.get("do_not_say", []):
            if _contains(text, _phrase(p)):
                out.append({"kind": "never-say", "ids": [new["id"]], "block": True,
                            "msg": f"the claim contains its own never-say phrase {p!r}: change one of the two"})
    for p in store.core_do_not_say(core):
        if _contains(text, _phrase(p)) and "honesty" not in new.get("tags", []):
            out.append({"kind": "never-say", "ids": [new["id"], "core"], "block": True,
                        "msg": f"claim contains {p!r}, banned in core.json"})
    same_ctx = [d for d in others if d.get("context") == new.get("context")]
    if same_ctx:
        sims = [(jaccard(new["claim"], d["claim"]), d) for d in same_ctx]
        thr, how = NEAR, "word overlap"
        dup_ids = {i for f in out if f["kind"] == "duplicate" for i in f["ids"]}
        top_s, top_d = max(sims, key=lambda x: x[0])
        if top_s < thr:
            out.append({"kind": "nearest", "ids": [new["id"], top_d["id"]], "block": False,
                        "msg": f"closest in {new['context']}: {how} {top_s:.2f} with {top_d['id']}: "
                               f"{top_d['claim'][:90]}"})
        for s, d in sorted(sims, key=lambda x: -x[0]):
            if s >= thr and d["id"] not in dup_ids:
                out.append({"kind": "near-duplicate", "ids": [new["id"], d["id"]], "block": False,
                            "msg": f"{how} {s:.2f} with {d['id']}: {d['claim'][:90]}"})
    return out


def check_base(facts, core=None):
    """Structured contradictions, exact duplicates and near-duplicates over the
    whole base, each pair reported once."""
    act = store.active(facts)
    out, seen = [], set()
    groups = {}
    for d in act:
        if _key(d):
            groups.setdefault(_key(d), []).append(d)
    for k, ds in groups.items():
        for i in range(len(ds)):
            for j in range(i + 1, len(ds)):
                a, b = ds[i], ds[j]
                same = _val(a["value"]) == _val(b["value"])
                out.append({"kind": "duplicate" if same else "contradiction",
                            "ids": sorted([a["id"], b["id"]]), "key": f"{k[0]}:{k[1]}",
                            "msg": f"{k[0]} / {k[1]}: {a['id']}={a['value']!r}, {b['id']}={b['value']!r}"})
    for d in act:
        if "value" in d and not value_in_claim(d):
            out.append({"kind": "value-not-in-claim", "ids": [d["id"]],
                        "msg": f"value {d['value']!r} is not stated in the claim"})
    by_ctx = {}
    for d in act:
        by_ctx.setdefault(d["context"], []).append(d)
    for ctx, ds in by_ctx.items():
        for i in range(len(ds)):
            for j in range(i + 1, len(ds)):
                a, b = ds[i], ds[j]
                s = jaccard(a["claim"], b["claim"])
                pair = tuple(sorted([a["id"], b["id"]]))
                if s >= NEAR and pair not in seen:
                    seen.add(pair)
                    out.append({"kind": "near-duplicate", "ids": list(pair), "key": ctx,
                                "msg": f"[{ctx}] word overlap {s:.2f}"})
    return out


_WORDS = {1: "one", 2: "two", 3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight",
          9: "nine", 10: "ten", 11: "eleven", 12: "twelve", 13: "thirteen", 14: "fourteen",
          15: "fifteen", 16: "sixteen", 17: "seventeen", 18: "eighteen", 19: "nineteen", 20: "twenty"}


def _num_forms(x):
    x = float(x)
    forms = {f"{x:g}", f"{x:.2f}", f"{x:.3f}"}
    if x == int(x):
        n = int(x)
        forms |= {str(n), f"{n:,}"}
        if n in _WORDS:
            forms.add(_WORDS[n])
        if n >= 1000 and n % 1000 == 0:
            forms.add(f"{n // 1000}k")
        if n >= 1000 and n % 100 == 0:
            forms.add(f"{n / 1000:g}k")
    return forms


def value_in_claim(d):
    """Is the structured value stated in the claim (any usual spelling)?"""
    hay = _norm(d["claim"])
    v = d["value"]
    if isinstance(v, (int, float)):
        return any(re.search(rf"(?<![\w.]){re.escape(f.lower())}(?![\w])", hay) for f in _num_forms(v))
    s = str(v)
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    if m:
        months = ["January", "February", "March", "April", "May", "June", "July", "August",
                  "September", "October", "November", "December"]
        y, mo, da = int(m.group(1)), int(m.group(2)), int(m.group(3))
        return any(_present("date", t, hay) for t in (s, f"{da} {months[mo - 1]} {y}"))
    if _norm(s) in hay:
        return True
    # composite strings: every number in it must be there, as digits or words
    nums = re.findall(r"\d+(?:\.\d+)?", s)
    if nums:
        return all(any(re.search(rf"(?<![\w.]){re.escape(f.lower())}(?![\w])", hay)
                       for f in _num_forms(n)) for n in nums)
    return False
