"""screen: apply the rules and the user's decisions to one posting.

Same posting, same reading, same rules: same answer, with the rule that decided.

  verdict  reject       a rule that rejects was broken
           person_only  only fine if it came through a person
           ask          a rule marked unknown=ask has nothing to go on
           pass         nothing against it

A decision the user already took on this posting beats the rules, and the
result says so. The rules it overrode are still listed.
"""

import datetime
import json
import re

from . import home
from .posting import FIELDS, InputError, check_reading, front_matter, posting_text, word_in, written_in
from .rules import OPS, _limit, _show, load, met, say

# Parameters that say where a link was found, never which posting it is.
TRACKING = re.compile(r"(utm_\w+|trk\w*|trackingid|refid|gh_src|lipi|fbclid|gclid|mc_[ce]id|lang|locale)=", re.I)
MAYBE_TRACKING = re.compile(r"(ref|referrer|source|src)=\D*$", re.I)  # "ref=newsletter" is; "ref=4711" is the posting


def url_key(url):
    """The same posting, however it was linked. When in doubt two links are two postings."""
    url = url.strip()
    m = re.search(r"linkedin\.com/jobs/(?:view/(?:[^/?#]*-)?|[^#]*[?&]currentJobId=)(\d+)", url)
    if m:
        return f"linkedin:{m.group(1)}"
    rest, _, fragment = url.partition("#")
    base, _, query = rest.partition("?")
    host, slash, path = re.sub(r"^https?://(www\.)?", "", base, flags=re.I).partition("/")
    keep = sorted(p for p in query.split("&") if p and not TRACKING.match(p) and not MAYBE_TRACKING.match(p))
    return (host.casefold() + (slash + path).rstrip("/") + ("?" + "&".join(keep) if keep else "")
            + ("#" + fragment if fragment[:1] in ("/", "!") else ""))


# ---------- decisions ----------

def decisions_path():
    return home() / "decisions.jsonl"


def load_decisions():
    p = decisions_path()
    if not p.exists():
        return []
    rows = []
    for n, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row = json.loads(line)
            ok = all(isinstance(row[k], str) for k in ("date", "url", "decision", "rule", "because"))
        except (json.JSONDecodeError, KeyError, TypeError):
            ok = False
        if not ok:
            raise InputError(f"{p}, line {n}: not a decision written by `jobsearch decide`")
        rows.append(row)
    return rows


def decide(url, decision, because, rule="*", today=None):
    if decision not in ("allow", "skip"):
        raise InputError("a decision is allow or skip")
    if not because.strip():
        raise InputError("a decision needs the user's reason")
    if not re.match(r"https?://\S+$", url.strip()):
        raise InputError(f"a decision is about one posting: give its url, or its file, not {url!r}")
    if decision == "skip" and rule != "*":
        raise InputError("a skip is about the whole posting: leave --rule out")
    if rule != "*" and rule not in {r["id"] for r in load()["rules"]}:
        raise InputError(f"no rule {rule!r}")
    row = {"date": today or datetime.date.today().isoformat(), "url": url, "decision": decision,
           "rule": rule, "because": because}
    decisions_path().parent.mkdir(parents=True, exist_ok=True)
    with decisions_path().open("a", encoding="utf-8") as f:
        f.write(json.dumps(row, ensure_ascii=False) + "\n")
    return row


# ---------- screening ----------

def _money(values, cfg, problems):
    """Pay in the currency of the rules, or unknown."""
    if "salary_min" not in values and "salary_max" not in values:
        return values
    cur = str(values.get("salary_currency") or cfg["currency"]).upper()
    if cur == cfg["currency"].upper():
        return values
    rate = {k.upper(): v for k, v in cfg.get("rates", {}).items()}.get(cur)
    out = dict(values)
    for k in ("salary_min", "salary_max"):
        if k in out:
            if rate:
                out[k] = out[k] * rate
            else:
                del out[k]
                problems[k] = f"stated in {cur} and rules.json has no rate for it"
    return out


def screen(reading, text, cfg=None, decisions=(), url="", through_person=False):
    cfg = cfg or load()
    values, problems = check_reading(reading, text, cfg["questions"])
    values = _money(values, cfg, problems)
    language = written_in(text)
    if language:
        values["written_in"] = language
    broken = {"reject": [], "person_only": [], "flag": [], "ask": []}
    checks, said = [], posting_text(text)
    for r in cfg["rules"]:
        ok = met(r, values)
        waived = next((p for p in r.get("unless", []) if word_in(p, said)), None)
        row = {"rule": r["id"], "says": say(r, cfg["questions"].get(r["field"]))}
        if ok is None:
            row["result"] = "unknown"
            row["why"] = problems.get(r["field"], f"the posting does not state {r['field']}")
            if r["field"] in values:
                by = r["value"]["by"]
                row["why"] = f"{r['field']} = {_show(values[r['field']])}, and your limit depends on {by}: " + \
                    problems.get(by, "the posting does not state it")
            if r.get("unknown") == "ask":
                broken["ask"].append(r["id"])
        elif ok:
            got = _show(values[r["field"]]) if r["field"] in values else "not stated, and here anything is fine"
            row.update(result="ok", why=f"{r['field']} = {got}")
        else:
            words = "" if r["op"] == "is" else OPS[r["op"]][1].removeprefix("must be ") + " "
            row["why"] = f"{r['field']} = {_show(values[r['field']])}, your rule says {words}{_show(_limit(r, values))}"
            if waived:
                row.update(result="waived", why=row["why"] + f"; the posting says {waived!r}")
            else:
                row["result"] = r["otherwise"]
                broken[r["otherwise"]].append(r["id"])
        entry = reading.get(r["field"])
        if ok is not None and r["field"] in values and isinstance(entry, dict) and entry.get("quote"):
            row["quote"] = entry["quote"]
        checks.append(row)

    mine = [d for d in decisions if url and url_key(d["url"]) == url_key(url)]
    for d in mine:
        if d["decision"] != "allow":
            continue
        for row in checks:
            if d["rule"] in ("*", row["rule"]) and row["result"] in ("reject", "person_only", "unknown"):
                for ids in broken.values():
                    if row["rule"] in ids:
                        ids.remove(row["rule"])
                        row["result"] = "allowed by you"
                        row["why"] += f"; you allowed it on {d['date']}: {d['because']!r}"
    if broken["reject"]:
        verdict = "reject"
    elif broken["person_only"] and not through_person:
        verdict = "person_only"
    elif broken["ask"]:
        verdict = "ask"
    else:
        verdict = "pass"
    # an allow for one rule leaves an earlier skip standing
    last = next((d for d in reversed(mine) if d["decision"] == "skip" or d["rule"] == "*"), None)
    if last and last["decision"] == "skip":
        verdict = "reject"
    decided_by = {"reject": broken["reject"], "person_only": broken["person_only"], "ask": broken["ask"]}.get(verdict, [])
    return {
        "verdict": verdict,
        "decided_by": [f"your decision of {last['date']}: {last['because']}"]
        if last and last["decision"] == "skip" else decided_by,
        "checks": checks,
        "warnings": broken["flag"],
        "set_aside": problems,
        "for_you_to_judge": [j["text"] for j in cfg["judgment"]],
    }


def render(res, title=""):
    mark = {"ok": "ok     ", "reject": "OUT    ", "person_only": "PERSON ", "flag": "WARN   ", "unknown": "unknown",
            "waived": "waived ", "allowed by you": "allowed"}
    head = f"{res['verdict'].upper()}" + (f"  {title}" if title else "")
    out = [head + (f"  (decided by: {', '.join(res['decided_by'])})" if res["decided_by"] else "")]
    for c in res["checks"]:
        out.append(f"  {mark[c['result']]} {c['rule']}: {c['why']}")
        if c.get("quote") and c["result"] != "ok":
            q = c["quote"] if isinstance(c["quote"], str) else " / ".join(c["quote"])
            out.append(f"          the posting says: \"{q}\"")
    checked = {c["rule"]: c for c in res["checks"]}
    for f, why in res["set_aside"].items():
        if not any(why in c["why"] for c in checked.values()):
            out.append(f"  not used: {f}, {why}")
    for j in res["for_you_to_judge"]:
        out.append(f"  for you to judge: {j}")
    return "\n".join(out)


def read_pair(posting_path):
    """A posting file and the reading saved next to it (<name>.reading.json)."""
    text = posting_path.read_text(encoding="utf-8")
    rp = posting_path.with_suffix(".reading.json")
    if not rp.exists():
        raise InputError(f"no reading for {posting_path.name}: expected {rp.name} next to it")
    try:
        return text, json.loads(rp.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise InputError(f"{rp.name} is not valid JSON: {e}") from None


def preview(rule, folders, cfg):
    """What a rule would change on the postings already read, before it is saved.

    Returns (postings compared, changes, postings whose reading does not fit these rules).
    """
    after = dict(cfg, rules=[r for r in cfg["rules"] if r["id"] != rule["id"]] + [rule])
    changes, n, unusable = [], 0, 0
    known = {*FIELDS, *cfg["questions"]}
    for folder in folders:
        for p in sorted(folder.rglob("*.md")):
            if not p.with_suffix(".reading.json").exists():
                continue
            try:
                text, reading = read_pair(p)
                reading = {k: v for k, v in reading.items() if k in known}
                a, b = (screen(reading, text, c)["verdict"] for c in (cfg, after))
            except (InputError, AttributeError):
                unusable += 1
                continue
            n += 1
            if a != b:
                changes.append({"posting": front_matter(text).get("title", p.stem) + " at " +
                                front_matter(text).get("company", "?"), "before": a, "after": b})
    return n, changes, unusable
