"""Your rules: what a posting must satisfy, as data that code can apply.

Rules live in <home>/rules.json. The onboarding conversation writes them, one
at a time, only after you confirm. Each rule says what it requires, what
happens when a posting does not meet it, your own words, and one example on
each side of the line:

  {"id": "max-years", "field": "years_required", "op": "at_most", "value": 4,
   "otherwise": "reject", "because": "I have three years, five is a waste of time",
   "examples": {"passes": 4, "fails": 5}, "confirmed": "2026-01-15"}

The examples are run every time the rules are loaded, so a rule that does not
do what you agreed to cannot be used. rules_log.jsonl keeps every change with a
fingerprint of the rules: an edit made by hand stops everything until you have
seen it and confirmed it (`rules confirm`).

otherwise   reject       out
            person_only  out, unless the job reached you through a person
            flag         stays in, with a warning
unknown     what to do when the posting does not say: "pass" (default) or "ask"
unless      phrases that waive the rule when the posting contains one ("or equivalent")
exempt      phrases removed from a text field before looking for words ("mid-senior")
value       may depend on another field: {"by": "city", "map": {"Lisbon": 38000}, "default": 34000}
            "any" as one of the values means no limit there: a city that only matters when the job is not remote is
            {"by": "work_mode", "map": {"remote": "any"}, "default": ["Porto"]}
            Its examples can state both fields: {"work_mode": "on-site", "city": "Porto"}

What cannot be checked this way ("no bureaucracy") goes under "judgment". It is
shown next to every result and never decides one.
"""

import datetime
import hashlib
import json
import re

from . import home
from .posting import BOOL, CHOICE, EVERYDAY, FIELDS, LIST, NUMBER, TEXT, InputError, field_kind, language_key, plain, word_in

OPS = {
    "at_most": ({NUMBER}, "must be at most"),
    "at_least": ({NUMBER}, "must be at least"),
    "one_of": ({TEXT, CHOICE}, "must be one of:"),
    "none_of": ({TEXT, CHOICE}, "must not be any of:"),
    "has_word": ({TEXT}, "must contain one of the words:"),
    "lacks_word": ({TEXT}, "must not contain any of the words:"),
    "only": ({LIST}, "may only include:"),
    "any_of": ({LIST}, "must include one of:"),
    "excludes": ({LIST}, "must not include any of:"),
    "is": ({BOOL}, "must be yes or no, written true or false"),
}
ANY = "any"
OTHERWISE = ("reject", "person_only", "flag")
KEYS = {"id", "field", "op", "value", "otherwise", "because", "examples", "confirmed", "unknown", "unless", "exempt"}
EMPTY = {"currency": "EUR", "questions": {}, "rules": [], "judgment": []}


def path():
    return home() / "rules.json"


def log_path():
    return home() / "rules_log.jsonl"


# ---------- applying one rule ----------

def _limit(rule, values):
    """The rule's value for this posting, resolving {"by", "map", "default"}."""
    v = rule["value"]
    if isinstance(v, dict):
        key = values.get(v["by"])
        table = {plain(k): x for k, x in v["map"].items()}
        return table.get(plain(key), v["default"]) if key is not None else v["default"]
    return v


def _same(field):
    """How two values of a field are compared: without accents or case, and languages by any of their names."""
    return (lambda x: language_key(x) or plain(x)) if field == "languages_required" else plain


def met(rule, values, limit=None):
    """Does the posting meet the rule? True, False, or None when it does not say.

    When the limit depends on a field the posting does not state, the answer only counts if every limit gives it.
    """
    v = rule["value"]
    if limit is None and isinstance(v, dict) and values.get(v["by"]) is None:
        answers = {met(rule, values, x) for x in (*v["map"].values(), v["default"])}
        return answers.pop() if len(answers) == 1 else None
    want = _limit(rule, values) if limit is None else limit
    if want == ANY:
        return True
    got = values.get(rule["field"])
    if got is None:
        return None
    op, same = rule["op"], _same(rule["field"])
    if op == "at_most":
        return got <= want
    if op == "at_least":
        return got >= want
    if op == "is":
        return got is want
    if op == "one_of":
        return same(got) in {same(x) for x in want}
    if op == "none_of":
        return same(got) not in {same(x) for x in want}
    if op in ("has_word", "lacks_word"):
        text = plain(got)
        for p in sorted(rule.get("exempt", []), key=len, reverse=True):
            text = re.sub(rf"(?<!\w){re.escape(plain(p))}(?!\w)", " ", text)
        hit = any(word_in(w, text, plain) for w in want)
        return hit if op == "has_word" else not hit
    items, wanted = {same(x) for x in got}, {same(x) for x in want}
    if op == "only":
        return items <= wanted
    if op == "any_of":
        return bool(items & wanted)
    return not items & wanted  # excludes


# ---------- checking a rule ----------

def _value_errors(rule, kind):
    op, errs = rule["op"], []

    def one(v):
        if op in ("at_most", "at_least"):
            return isinstance(v, (int, float)) and not isinstance(v, bool)
        if op == "is":
            return isinstance(v, bool)
        return isinstance(v, list) and bool(v) and all(isinstance(x, str) and x.strip() for x in v)

    v = rule["value"]
    if isinstance(v, dict):
        if set(v) != {"by", "map", "default"} or not isinstance(v.get("map"), dict) or not v["map"]:
            return ['a value that depends on a field is {"by": field, "map": {...}, "default": ...}']
        if not isinstance(v["by"], str) or FIELDS.get(v["by"], ("",))[0] not in (TEXT, CHOICE):
            errs.append(f"value depends on {v['by']!r}, which is not a text or choice field")
        parts = [p for p in (*v["map"].values(), v["default"]) if p != ANY]
        if not parts:
            errs.append("the rule allows anything")
    else:
        parts = [v]
    if not all(one(p) for p in parts):
        need = {"at_most": "a number", "at_least": "a number", "is": "true or false"}.get(op, 'a list, like ["a", "b"]')
        errs.append(f"value {v!r} does not fit {op!r}, which takes {need}")
    elif kind == CHOICE:
        bad = [x for p in parts for x in p if x not in FIELDS[rule["field"]][2]]
        if bad:
            errs.append(f"{', '.join(bad)}: not among {', '.join(FIELDS[rule['field']][2])}")
    elif rule["field"] == "languages_required":
        errs += [f"{x!r} is not a language this knows; write its English name" for p in parts for x in p if not language_key(x)]
    elif rule["field"] == "written_in":
        errs += [f"{x!r} cannot be recognised; it can be {', '.join(EVERYDAY)}" for p in parts for x in p
                 if x not in EVERYDAY]
    return errs


def rule_errors(rule, questions=None):
    """Everything wrong with one rule, as strings; empty when it can be trusted."""
    if not isinstance(rule, dict):
        return ["a rule must be a JSON object"]
    rid = rule.get("id", "?")
    missing = [k for k in ("id", "field", "op", "value", "otherwise", "because", "examples") if k not in rule]
    if missing:
        return [f"{rid}: missing {', '.join(missing)}"]
    if not all(isinstance(rule[k], str) for k in ("id", "field", "op", "otherwise", "because")):
        return [f"{rid}: id, field, op, otherwise and because are text"]
    errs = [f"unknown key {k!r}" for k in sorted(set(rule) - KEYS)]
    if "exempt" in rule and rule["op"] not in ("has_word", "lacks_word"):
        errs.append("exempt only works with has_word and lacks_word")
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", str(rid)):
        errs.append("the id must look like this: max-years")
    if rule["otherwise"] not in OTHERWISE:
        errs.append(f"otherwise must be one of {', '.join(OTHERWISE)}")
    if rule.get("unknown", "pass") not in ("pass", "ask"):
        errs.append("unknown must be pass or ask")
    if not str(rule["because"]).strip():
        errs.append("because is empty: it holds the user's own words")
    for k in ("unless", "exempt"):
        if k in rule and not (isinstance(rule[k], list) and all(isinstance(x, str) and x.strip() for x in rule[k])):
            errs.append(f"{k} must be a list of phrases")
    try:
        kind = field_kind(rule["field"], questions or {})
    except InputError as e:
        return [f"{rid}: {x}" for x in [*errs, str(e)]]
    if rule["op"] not in OPS:
        errs.append(f"unknown op {rule['op']!r}; known: {', '.join(OPS)}")
    elif kind not in OPS[rule["op"]][0]:
        ok = [o for o, (kinds, _) in OPS.items() if kind in kinds]
        errs.append(f"{rule['op']} does not work on {rule['field']} ({kind}); use {', '.join(ok)}")
    else:
        errs += _value_errors(rule, kind)
    if not errs:
        errs += _example_errors(rule, questions)
    return [f"{rid}: {e}" for e in errs]


def _example_errors(rule, questions):
    from .posting import _typed
    ex = rule["examples"]
    if not isinstance(ex, dict) or set(ex) != {"passes", "fails"}:
        return ["examples needs one value that passes and one that fails"]
    errs = []
    by = rule["value"]["by"] if isinstance(rule["value"], dict) else None
    for name, expected in (("passes", True), ("fails", False)):
        both = by and isinstance(ex[name], dict)
        given = ex[name] if both else {rule["field"]: ex[name]}
        if both and set(given) != {by, rule["field"]}:
            errs.append(f"example {name}: needs {by} and {rule['field']}")
            continue
        try:
            for f, v in given.items():
                _typed(f, field_kind(f, questions or {}), v)
        except InputError as e:
            errs.append(f"example {name}: {e}")
            continue
        if met(rule, given, None if both or by is None else rule["value"]["default"]) is not expected:
            errs.append(f"example {name}={ex[name]!r} does the opposite of what was agreed")
    return errs


# ---------- the file ----------

def validate(cfg):
    errs = []
    if not isinstance(cfg, dict):
        return ["rules.json must hold a JSON object"]
    errs += [f"unknown section {k!r}" for k in sorted(set(cfg) - {*EMPTY, "rates", "score"})]
    for k, kind in (("currency", str), ("questions", dict), ("rules", list), ("judgment", list), ("rates", dict), ("score", dict)):
        if k in cfg and not isinstance(cfg[k], kind):
            errs.append(f"{k} must be {'text' if kind is str else 'a list' if kind is list else 'an object'}")
    if errs:
        return errs
    errs += [f"rates: {k} needs a number above zero, got {v!r}" for k, v in cfg.get("rates", {}).items()
             if isinstance(v, bool) or not isinstance(v, (int, float)) or v <= 0]
    questions = cfg.get("questions", {})
    for q, text in questions.items():
        if q in FIELDS:
            errs.append(f"question {q!r} has the name of a built-in field")
        if not re.fullmatch(r"[a-z][a-z0-9_]*", q) or not str(text).strip().endswith("?"):
            errs.append(f"question {q!r}: give it a snake_case name and a yes/no question ending in '?'")
    seen = set()
    for r in cfg.get("rules", []):
        errs += rule_errors(r, questions)
        rid = str(r.get("id")) if isinstance(r, dict) else None
        if rid in seen:
            errs.append(f"{rid}: two rules with this id")
        seen.add(rid)
    for j in cfg.get("judgment", []):
        if not (isinstance(j, dict) and str(j.get("text", "")).strip()):
            errs.append("a judgment item needs its text")
    return errs


def load(unconfirmed_ok=False):
    p = path()
    if not p.exists():
        raise InputError(f"no rules yet at {p}: start with `python3 -m jobsearch guide onboard`")
    try:
        cfg = {**EMPTY, **json.loads(p.read_text(encoding="utf-8"))}
    except json.JSONDecodeError as e:
        raise InputError(f"{p} is not valid JSON: {e}") from None
    errs = validate(cfg)
    if errs:
        raise InputError("the rules cannot be used until this is fixed:\n  " + "\n  ".join(errs))
    changed = [] if unconfirmed_ok else unconfirmed(cfg)
    if changed:
        raise InputError(f"changed outside `jobsearch rules`, and not confirmed: {', '.join(changed)}. "
                         "`python3 -m jobsearch rules confirm` shows what they say now")
    return cfg


def _state(cfg):
    """A fingerprint of each rule, question and judgment, to notice a change nobody confirmed."""
    def mark(x):
        return hashlib.sha256(json.dumps(x, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]
    return {**{f"rule {r['id']}": mark(r) for r in cfg["rules"]},
            **{f"question {q}": mark(t) for q, t in cfg["questions"].items()},
            **{f"judgment {j.get('id', '-')}": mark(j) for j in cfg["judgment"]}}


def unconfirmed(cfg):
    """What differs from the last change recorded in rules_log.jsonl."""
    lines = log_path().read_text(encoding="utf-8").splitlines() if log_path().exists() else []
    last = next((json.loads(x).get("state") for x in reversed(lines) if x.strip()), None)
    if last is None:
        return []
    now = _state(cfg)
    return sorted(k for k in {*last, *now} if last.get(k) != now.get(k))


def confirm():
    cfg = load(unconfirmed_ok=True)
    save(cfg, "confirm", unconfirmed(cfg))


def load_or_empty():
    return load() if path().exists() else json.loads(json.dumps(EMPTY))


def save(cfg, action, item):
    errs = validate(cfg)
    if errs:
        raise InputError("not saved:\n  " + "\n  ".join(errs))
    path().parent.mkdir(parents=True, exist_ok=True)
    path().write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    with log_path().open("a", encoding="utf-8") as f:
        f.write(json.dumps({"date": datetime.date.today().isoformat(), "action": action, "item": item, "state": _state(cfg)},
                           ensure_ascii=False) + "\n")


def add(rule, replace=False):
    cfg = load_or_empty()
    rule = dict(rule)
    rule.setdefault("confirmed", datetime.date.today().isoformat())
    errs = rule_errors(rule, cfg["questions"])
    if errs:
        raise InputError("\n".join(errs))
    old = next((r for r in cfg["rules"] if r["id"] == rule["id"]), None)
    if old and not replace:
        raise InputError(f"{rule['id']}: already there ({say(old, cfg['questions'].get(old['field']))}); "
                         "pass --replace to change it")
    cfg["rules"] = [rule if r is old else r for r in cfg["rules"]] if old else [*cfg["rules"], rule]
    save(cfg, "replace" if old else "add", rule)
    return rule


def remove(rule_id):
    cfg = load()
    gone = [r for r in cfg["rules"] if r["id"] == rule_id] or \
           [j for j in cfg["judgment"] if j.get("id") == rule_id]
    if not gone:
        raise InputError(f"no rule {rule_id!r}")
    cfg["rules"] = [r for r in cfg["rules"] if r not in gone]
    cfg["judgment"] = [j for j in cfg["judgment"] if j not in gone]
    save(cfg, "remove", gone[0])
    return gone[0]


def set_option(name, value):
    """currency, rates or score: how things are counted, not what is filtered."""
    if name not in ("currency", "rates", "score"):
        raise InputError("only currency, rates and score are set; for a filter use `rules add`")
    cfg = load_or_empty()
    if value in ({}, ""):  # back to how it comes
        cfg.pop(name, None)
        return save(cfg, "set", {name: None})
    if name == "score":
        from .score import DEFAULT, score
        if not isinstance(value, dict) or set(value) - set(DEFAULT):
            raise InputError(f"score takes {', '.join(DEFAULT)}, like {json.dumps(DEFAULT)}")
        merged = {**DEFAULT, **value}
        if set(merged["weights"]) != set(DEFAULT["weights"]) or not set(merged["odds"]) <= set(merged["weights"]):
            raise InputError(f"the marks are {', '.join(DEFAULT['weights'])}")
        score(dict.fromkeys(DEFAULT["weights"], 50), merged)
    cfg[name] = value
    save(cfg, "set", {name: value})


def add_question(name, text):
    cfg = load_or_empty()
    cfg["questions"] = {**cfg["questions"], name: text}
    save(cfg, "question", {name: text})


def add_judgment(item_id, text, because=""):
    cfg = load_or_empty()
    item = {"id": item_id, "text": text, "because": because}
    cfg["judgment"] = [j for j in cfg["judgment"] if j.get("id") != item_id] + [item]
    save(cfg, "judgment", item)


# ---------- in words ----------

def _show(v):
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (int, float)):
        return f"{v:,g}" if v < 1e6 else f"{v:,.0f}"
    return ", ".join(v) if isinstance(v, list) else str(v)


def show_example(v):
    return ", ".join(f"{k.replace('_', ' ')} {_show(x)}" for k, x in v.items()) if isinstance(v, dict) else _show(v)


def label(field):
    return {"salary_min": "the bottom of the pay (per year)", "salary_max": "the top of the pay (per year)",
            "years_required": "the years of experience asked", "languages_required": "the languages asked",
            "skills_required": "the skills asked", "countries": "the countries you can work from",
            "hours_per_week": "the hours a week", "written_in": "the language the posting is written in"
            }.get(field, "the " + field.replace("_", " "))


def say(rule, question=None):
    """The rule in one sentence, written by code from the data: this is what the user confirms."""
    then = {"reject": "If not, it is out.",
            "person_only": "If not, it is out unless it came through a person.",
            "flag": "If not, it stays in with a warning."}[rule["otherwise"]]
    what = f"the answer to \"{question}\"" if question else label(rule["field"])
    words = "must be" if rule["op"] == "is" else OPS[rule["op"]][1]
    if isinstance(rule["value"], dict):
        v = rule["value"]
        cases = [(f"when {label(v['by'])} is {k}", x) for k, x in v["map"].items()]
        base = "can be anything" if v["default"] == ANY else f"{words} {_show(v['default'])}"
        s = f"{what} {base}" + "".join(
            f"; {when}, " + ("it can be anything" if x == ANY else f"it {words} {_show(x)}") for when, x in cases) + "."
    else:
        s = f"{what} {words} {_show(rule['value'])}."
    s = f"{s[0].upper()}{s[1:]} {then}"
    if rule.get("unless"):
        s += f" Waived when the posting says {' or '.join(repr(x) for x in rule['unless'])}."
    if rule.get("exempt"):
        s += f" {', '.join(repr(x) for x in rule['exempt'])} is fine."
    return s + (" If the posting does not say, I ask you." if rule.get("unknown") == "ask"
                else " If the posting does not say, it stays in.")
