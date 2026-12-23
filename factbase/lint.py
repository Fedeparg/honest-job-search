"""lint: contradictions between facts, do_not_say leaks, missing sources.

Checks
  source       a fact with no source, or a source that names no file, URL,
               commit or "you, YYYY-MM-DD"
  unverified   a fact with verified=false (it should not be in facts.jsonl)
  never-say     a claim or story thread containing a do_not_say phrase of a
               fact that shares an entity with it, or of the same fact
               unless that fact is tagged "honesty" (it states its own limit;
               text in parentheses at the end of a phrase is a scope note)
  quantity     two texts about the same entity giving different numbers for
               the same unit ("12 routes" / "20 routes")
  date-range   two texts giving different date ranges for the same employer
               or degree
  derive-mismatch  a fact's `derive` spec computes a value other than its
               `value` (derive-error: the repo is there but the spec fails);
               facts whose repo is not on this machine are skipped silently
Core rules (facts/core.json) take part in quantity and date-range checks with
the entities their text names.

Known, legitimate findings are acknowledged in facts/lint_allow.json, each
with a reason; they are reported apart and do not count as findings.
"""

import json
import re

from . import FACTS_DIR
from .store import active, core_rules, load_core

ALLOW = FACTS_DIR / "lint_allow.json"

NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
                "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "thirteen": 13,
                "fourteen": 14, "fifteen": 15, "twenty": 20}
STOP_UNITS = {"of", "to", "and", "or", "in", "on", "the", "a", "an", "from", "with", "at",
              "for", "by", "is", "are", "was", "were", "as", "than", "percentage", "points",
              "times", "per", "s", "k", "m", "x", "-", "after", "before", "out", "against",
              "when", "lines", "years", "year", "months", "weeks", "days", "hours"}
MONTHS = {"jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6, "jul": 7, "aug": 8,
          "sep": 9, "oct": 10, "nov": 11, "dec": 12}
MON = r"(Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|June?|July?|Aug(?:ust)?|Sep(?:t(?:ember)?)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)"
RANGE_RE = re.compile(rf"(?:{MON} )?(\d{{4}}) ?(?:-|to) ?(?:{MON} )?(\d{{4}})")
QTY_RE = re.compile(r"(?<![\w.,-])(\d[\d,]*(?:\.\d+)?|" + "|".join(NUMBER_WORDS) + r")\s+([a-zA-Z][a-zA-Z-]+)")
SOURCE_OK = re.compile(r"(\.md|\.tex|\.py|\.jsonl|https?://|`[0-9a-f]{7,}`|\b[0-9a-f]{7}\b|you, \d{4}-\d{2}-\d{2}|\.pdf|\.docx?|repo|README|PR #)")


def aliases(contexts):
    """Names by which a text refers to a context: its aliases, or its name."""
    return {c["id"]: c.get("aliases") or [c["name"]] for c in contexts or [] if c.get("name")}


def _phrase(p):
    """The matchable part of a do_not_say entry: parentheses hold scope notes."""
    return re.sub(r"\s*\([^)]*\)\s*$", "", p).strip()


def _contains(text, phrase):
    if not phrase:
        return False

    def flat(s):  # markdown, double spaces and hyphens do not hide a phrase
        return " ".join(re.sub(r"[*_`~-]", lambda m: " " if m[0] == "-" else "", s.lower()).split())
    return re.search(rf"(?<!\w){re.escape(flat(phrase))}(?!\w)", flat(text)) is not None


def _num(s):
    s = s.lower()
    if s in NUMBER_WORDS:
        return float(NUMBER_WORDS[s])
    return float(s.replace(",", ""))


def _unit(w):
    w = w.lower()
    if w.endswith("ies"):
        w = w[:-3] + "y"
    elif w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    return w


_STOP_SINGULAR = {_unit(w) for w in STOP_UNITS}


def quantities(text):
    out = []
    for m in QTY_RE.finditer(text):
        u = _unit(m.group(2))
        if u in STOP_UNITS or u in _STOP_SINGULAR or len(u) < 3:
            continue
        out.append((u, _num(m.group(1)), m.group(0)))
    return out


def ranges(text, entity, names):
    """Date ranges in text that follow one of the entity's aliases closely."""
    out = []
    for alias in names.get(entity, []):
        for am in re.finditer(re.escape(alias), text):
            window = text[am.end(): am.end() + 70]
            m = RANGE_RE.search(window)
            if not m:
                continue
            # stop if another alias of a different entity sits in between
            between = window[: m.start()]
            if any(a in between for e, al in names.items() if e != entity for a in al):
                continue
            m1 = MONTHS.get((m.group(1) or "")[:3].lower(), 0)
            m2 = MONTHS.get((m.group(3) or "")[:3].lower(), 0)
            out.append(((int(m.group(2)), m1), (int(m.group(4)), m2), m.group(0)))
    return out


def _same_range(a, b):
    (y1, m1), (y2, m2) = a[0], a[1]
    (z1, n1), (z2, n2) = b[0], b[1]
    if (y1, y2) != (z1, z2):
        return False
    # a missing month ("2019 - 2021") is compatible with any
    return (not m1 or not n1 or m1 == n1) and (not m2 or not n2 or m2 == n2)


def load_allow():
    if ALLOW.exists():
        return json.loads(ALLOW.read_text(encoding="utf-8"))
    return []


def _allowed(finding, allow):
    for a in allow:
        if a["kind"] == finding["kind"] and set(a["ids"]) == set(finding["ids"]) \
                and a.get("key", finding.get("key")) == finding.get("key"):
            return a["reason"]
    return None


def lint(facts, stories, core=None, allow=None, with_acknowledged=False, contexts=None, derive=True):
    """derive: run the derive specs whose repo is on this machine."""
    from .checks import check_base
    from .store import load_contexts, validate
    if contexts is None:
        contexts = load_contexts()
    names = aliases(contexts)
    raw_facts = facts
    if core is None:
        core = load_core()
    if allow is None:
        allow = load_allow()
    facts = active(facts)
    findings = [{"kind": "schema", "ids": [e.split(":")[0]], "msg": e}
                for e in validate(raw_facts, stories, contexts)]
    findings += check_base(raw_facts, core)

    for d in facts:
        if not d.get("source") or not SOURCE_OK.search(d["source"]):
            findings.append({"kind": "source", "ids": [d["id"]], "msg": f"no usable source: {d.get('source')!r}"})
        if d.get("verified") is not True:
            findings.append({"kind": "unverified", "ids": [d["id"]], "msg": "verified is not true"})

    if derive:
        from .derive import run as run_derive
        for r in run_derive(raw_facts):
            if r["status"] in ("mismatch", "error"):
                findings.append({"kind": "derive-" + r["status"], "ids": [r["id"]],
                                 "msg": f"value {r['value']!r}, code says {r['derived']!r} {r['msg']}".rstrip()})

    # do_not_say leaks
    by_entity = {}
    for d in facts:
        for e in d["entities"]:
            by_entity.setdefault(e, []).append(d)
    for d in facts:
        peers = {p["id"]: p for e in d["entities"] for p in by_entity[e]}
        peers[d["id"]] = d
        for p in peers.values():
            if p is d and "honesty" in d["tags"]:
                continue  # a fact tagged honesty states its own limit
            for phrase in p["do_not_say"]:
                if _contains(d["claim"], _phrase(phrase)):
                    findings.append({"kind": "never-say", "ids": sorted({d["id"], p["id"]}), "key": phrase,
                                     "msg": f"claim of {d['id']} contains do_not_say {phrase!r} of {p['id']}"})
    from .store import core_do_not_say
    for d in facts:
        if "honesty" in d["tags"]:
            continue
        for phrase in core_do_not_say(core):
            if _contains(d["claim"], _phrase(phrase)):
                findings.append({"kind": "never-say", "ids": [d["id"], "core"], "key": phrase,
                                 "msg": f"claim of {d['id']} contains {phrase!r}, banned in core.json"})
    fmap = {d["id"]: d for d in facts}
    for s in stories:
        for fid in s["fact_ids"]:
            for phrase in fmap.get(fid, {}).get("do_not_say", []):
                if _contains(s["thread"], _phrase(phrase)):
                    findings.append({"kind": "never-say", "ids": [s["id"], fid], "key": phrase,
                                     "msg": f"story thread contains do_not_say {phrase!r} of {fid}"})

    # texts per entity: facts' claims plus core rules that name the entity
    texts = [(d["id"], d["claim"], set(d["entities"])) for d in facts]
    for _, rid, text in core_rules(core):
        ents = {e for e, al in names.items() if any(a in text for a in al)}
        if ents:
            texts.append((f"core:{rid}", text, ents))

    seen = set()
    ents_all = sorted({e for _, _, es in texts for e in es})
    for e in ents_all:
        group = [(i, t) for i, t, es in texts if e in es]
        # quantities
        q = {}
        for i, t in group:
            for unit, val, raw in quantities(t):
                q.setdefault(unit, []).append((i, val, raw))
        for unit, vals in q.items():
            distinct = {v for _, v, _ in vals}
            if len(distinct) > 1:
                ids = sorted({i for i, _, _ in vals})
                if len(ids) < 2:
                    continue
                key = (e, unit, tuple(ids))
                if key in seen:
                    continue
                seen.add(key)
                findings.append({"kind": "quantity", "ids": ids, "key": f"{e}:{unit}",
                                 "msg": f"[{e}] different numbers for '{unit}': " +
                                        "; ".join(f"{i}: {raw}" for i, _, raw in vals)})
        # date ranges
        if e in names:
            rs = [(i, r) for i, t in group for r in ranges(t, e, names)]
            for a in range(len(rs)):
                for b in range(a + 1, len(rs)):
                    (ia, ra), (ib, rb) = rs[a], rs[b]
                    if ia != ib and not _same_range(ra, rb):
                        findings.append({"kind": "date-range", "ids": sorted([ia, ib]), "key": e,
                                         "msg": f"[{e}] {ia}: {ra[2]!r} vs {ib}: {rb[2]!r}"})

    out = []
    for f in findings:
        reason = _allowed(f, allow)
        if reason:
            if with_acknowledged:
                f = dict(f, kind="ack:" + f["kind"], msg=f["msg"] + f"  [acknowledged: {reason}]")
                out.append(f)
        else:
            out.append(f)
    return out
