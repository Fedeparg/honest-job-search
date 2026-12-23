"""seen: which postings are new, and what is already open at a company.

Collectors ask here instead of loading the whole history into their context.

  <search results on stdin> | python3 -m jobsearch seen
      stdin is what a portal CLI prints ({"results": [...]}), a JSON list, or one URL per line
  python3 -m jobsearch seen --company "Acme" "Other Co"
  python3 -m jobsearch seen --stale 45     applications with no answer after N days
  python3 -m jobsearch seen --mark JSON    record screened postings, a file or the text itself:
      [{"url": "https://...", "status": "to_apply | skipped", "why": "max-years"}]
"""

import datetime
import json
import re

from . import home
from .posting import InputError
from .screen import url_key
from .tracker import Tracker, valid_date

CLOSED = ("rejected", "no_response", "skipped", "withdrawn")
FORGET_AFTER = 60
LEGAL = re.compile(r"\b(ab|ag|b\.?v|gmbh|group|grupo|inc|llc|ltd|oy|plc|s\.?a\.?u?|s\.?l\.?u?|sas|spa)\b\.?")


def seen_path():
    return home() / "seen.json"


def load_seen():
    p = seen_path()
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def tracker_rows():
    p = home() / "tracker.csv"
    return [r for _, r in Tracker(p).rows()] if p.exists() else []


def company_key(name):
    def words(s):
        return " ".join(re.sub(r"[^\w\s]", " ", s).split())
    return words(LEGAL.sub(" ", name.casefold())) or words(name.casefold())  # a company can be called SAS


def is_open(row, today):
    """Anything not closed; a to_apply row stops counting after two weeks."""
    s = row["status"]
    if s.startswith(CLOSED):
        return False
    if s == "to_apply":
        # an unreadable date counts as open: better a question than a second application
        return not valid_date(row["date"]) or (today - datetime.date.fromisoformat(row["date"])).days < 14
    return True


def company(names, today=None):
    today = today or datetime.date.today()
    out = {}
    for name in names:
        key = company_key(name)
        hits = [{k: r[k] for k in ("company", "role", "status", "date")} | {"open": is_open(r, today)}
                for r in tracker_rows()
                if key and (key == company_key(r["company"])
                            or company_key(r["company"]).startswith(key + " ")
                            or key.startswith((company_key(r["company"]) or "\0") + " "))]
        out[name] = {"open": any(h["open"] for h in hits), "rows": hits}
    return out


def stale(days, today=None):
    cut = ((today or datetime.date.today()) - datetime.timedelta(days=days)).isoformat()
    return [{k: r[k] for k in ("company", "role", "status", "date")} for r in tracker_rows()
            if r["status"].startswith("applied") and r["date"] <= cut]


def split(raw):
    raw = raw.strip()
    try:
        data = json.loads(raw)
        items = data.get("results", []) if isinstance(data, dict) else data
    except json.JSONDecodeError:
        items = [{"url": line.strip()} for line in raw.splitlines() if line.strip()]
    items = [{"url": x} if isinstance(x, str) else x for x in items]
    if not all(isinstance(x, dict) and isinstance(x.get("url") or "", str) for x in items):
        raise InputError("expected search results: a list of {\"url\": ...}, or one url per line")
    seen = load_seen()

    def same(a, b):
        return " ".join(a.split()).casefold(), " ".join(b.split()).casefold()

    tracked = {same(r["company"], r["role"]) for r in tracker_rows()}
    out = {"new": [], "seen": [], "in_tracker": []}
    for it in items:
        if it.get("url") and url_key(it["url"]) in seen:
            out["seen"].append(it)
        elif it.get("company") and it.get("title") and same(it["company"], it["title"]) in tracked:
            out["in_tracker"].append(it)
        else:
            out["new"].append(it)
    return out


def mark(items, today=None):
    """Record what was screened; entries older than 60 days are dropped."""
    items = [items] if isinstance(items, dict) else items
    if not isinstance(items, list) or not all(isinstance(x, dict) for x in items):
        raise InputError('expected [{"url": ..., "status": ..., "why": ...}]')
    today = today or datetime.date.today()
    cut = (today - datetime.timedelta(days=FORGET_AFTER)).isoformat()
    seen = {k: v for k, v in load_seen().items() if v["date"] >= cut}
    for it in items:
        if not it.get("url") or not it.get("status"):
            raise InputError(f"each item needs url and status: {it!r}")
        seen[url_key(it["url"])] = {"date": today.isoformat(), "status": it["status"], "why": it.get("why", "")}
    seen_path().parent.mkdir(parents=True, exist_ok=True)
    seen_path().write_text(json.dumps(seen, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    return len(items)
