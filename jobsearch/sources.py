"""sources: where postings come from, as data in <home>/sources.json.

  python3 -m jobsearch sources                                what is there, and what can be added
  python3 -m jobsearch sources add https://jobs.lever.co/acme --words "data,analyst"
  python3 -m jobsearch sources add --portal linkedin-search --query "data analyst" --location "Porto, Portugal" --days 14
  python3 -m jobsearch sources add --script my_site.py        a script of your own in <home>/sources/
  python3 -m jobsearch sources add --by-hand "<what to do>"   a page or a tool that you, the agent, have to use
  python3 -m jobsearch sources fetch [<id> ...] --save <home>/inbox/<date>
  python3 -m jobsearch sources import <file|-> --save <folder>    postings you got any other way

Give `add` the address of a company's jobs page and it finds out what is behind it. It reads the source once before
saving it, so one that does not work is not kept.

Every way in ends in the same door: postings already seen are left out, hidden text is removed and reported
(tools/posting_guard.py), and what is left is saved in one format for the rules to screen.
"""

import datetime
import hashlib
import html
import json
import re
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

from . import ROOT, home
from .posting import InputError, front_matter, plain, word_in
from .screen import url_key
from .seen import split

AGENT = "honest-job-search (personal job search)"
MAX_BYTES = 20_000_000
PAUSE = 1.0  # seconds between two requests to the same site
PAGES = 5  # most pages read of one portal search, and most results wanted from it
RESULTS = 50

# What an address looks like when a company uses one of these systems. All of them publish their jobs openly.
BOARDS = {
    "greenhouse": r"(?:boards|job-boards)(?:\.eu)?\.greenhouse\.io/(?:embed/job_board(?:/js)?\?for=)?([\w-]+)",
    "lever": r"jobs\.(?:eu\.)?lever\.co/([\w.-]+)",
    "ashby": r"jobs\.ashbyhq\.com/([\w.%-]+)",
    "recruitee": r"([\w-]+)\.recruitee\.com",
    "personio": r"([\w-]+\.jobs\.personio\.(?:de|com))",
    "teamtailor": r"([\w-]+(?:\.[a-z]{2})?\.teamtailor\.com)",
}
NOT_A_BOARD = {"embed", "www", "api", "assets", "static", "careers-analytics", "app", "js"}
KINDS = {**{k: "a company's jobs page" for k in BOARDS},
         "feed": "an RSS or Atom feed of jobs", "portal": "a search on a job portal",
         "script": "a script of your own", "by-hand": "something the agent does"}
KEYS = {"id", "kind", "board", "url", "portal", "query", "location", "days", "file", "how", "words", "places", "limit", "sha256"}
NEEDS = {**{k: "board" for k in BOARDS}, "feed": "url", "portal": "portal", "script": "file", "by-hand": "how"}


# ---------- the file ----------

def path():
    return home() / "sources.json"


def load():
    if not path().exists():
        return []
    try:
        rows = json.loads(path().read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise InputError(f"{path()} is not valid JSON: {e}") from None
    if not isinstance(rows, list):
        raise InputError(f"{path()} must hold a list of sources")
    errs = [e for r in rows for e in errors(r)]
    if errs:
        raise InputError(f"{path()}:\n  " + "\n  ".join(errs))
    return rows


def errors(s):
    if not isinstance(s, dict) or not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", str(s.get("id", ""))):
        return [f"a source needs an id like acme-jobs: {s!r}"]
    out = [f"unknown key {k!r}" for k in sorted(set(s) - KEYS)]
    if s.get("kind") not in KINDS:
        out.append(f"kind must be one of {', '.join(KINDS)}")
    else:
        need = NEEDS[s["kind"]]
        if not isinstance(s.get(need), str) or not s[need].strip():
            out.append(f"{s['kind']} needs {need}")
    for k in ("words", "places"):
        if k in s and not (isinstance(s[k], list) and s[k] and all(isinstance(x, str) and x.strip() for x in s[k])):
            out.append(f"{k} must be a list of texts")
    for k in ("days", "limit"):
        if k in s and (isinstance(s[k], bool) or not isinstance(s[k], int) or s[k] < 1):
            out.append(f"{k} must be a whole number above zero")
    return [f"{s['id']}: {e}" for e in out]


def _save(rows):
    path().parent.mkdir(parents=True, exist_ok=True)
    path().write_text(json.dumps(rows, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def add(source, replace=False):
    """Read the source once; keep it only when that works. Returns what it found."""
    errs = errors(source)
    if errs:
        raise InputError("\n".join(errs))
    if source["kind"] == "script":
        source = {**source, "sha256": hashlib.sha256(_script_path(source).read_bytes()).hexdigest()}
    rows = load()
    old = next((r for r in rows if r["id"] == source["id"]), None)
    if old and not replace:
        raise InputError(f"{source['id']} is already there; use another --id, or --replace")
    found = None if source["kind"] == "by-hand" else listing(source)
    _save([source if r is old else r for r in rows] if old else [*rows, source])
    return found


def remove(source_id):
    rows = load()
    if source_id not in {r["id"] for r in rows}:
        raise InputError(f"no source {source_id!r}; there are: {', '.join(r['id'] for r in rows) or 'none'}")
    _save([r for r in rows if r["id"] != source_id])


# ---------- reading the web ----------

def get(url):
    if not re.match(r"https?://", url):
        raise InputError(f"not a web address: {url!r}")
    req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "*/*"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            raw = r.read(MAX_BYTES + 1)
    except urllib.error.HTTPError as e:
        raise InputError(f"{url} answered {e.code}" + (" (it does not allow this; do not try to get around it)"
                                                      if e.code in (401, 403, 429) else "")) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise InputError(f"{url} could not be read: {getattr(e, 'reason', e)}") from None
    if len(raw) > MAX_BYTES:
        raise InputError(f"{url} is too large")
    return raw


def _json(url):
    try:
        return json.loads(get(url))
    except json.JSONDecodeError:
        raise InputError(f"{url} did not answer with JSON") from None


def _xml(raw, where):
    if re.search(rb"<!(DOCTYPE|ENTITY)", raw[:5000], re.I):
        raise InputError(f"{where}: XML with its own entities is not read")
    try:
        return ET.fromstring(raw)
    except ET.ParseError as e:
        raise InputError(f"{where} is not a feed: {e}") from None


def detect(url):
    """What is behind an address: {"kind", "board" | "url"}, or None."""
    def board(text):
        for kind, rx in BOARDS.items():
            for m in re.finditer(rx, text, re.I):
                if m[1].lower().split(".")[0] not in NOT_A_BOARD:
                    return {"kind": kind, "board": urllib.parse.unquote(m[1])}
        return None
    if not re.match(r"https?://", url):
        url = "https://" + url
    known = board(url)
    if known:
        return known
    raw = get(url)
    head = raw[:2000].lstrip().lower()
    if head.startswith(b"<?xml") or b"<rss" in head or b"<feed" in head:
        return {"kind": "feed", "url": url}
    page = html.unescape(raw.decode("utf-8", "replace")).replace("\\/", "/")
    known = board(page)
    if known:
        return known
    for tag in re.findall(r"<link\b[^>]*>", page, re.I):
        href = re.search(r"href=[\"']([^\"']+)", tag)
        if href and re.search(r"application/(rss|atom)\+xml", tag) and re.search(r"job|career|empleo|vacan|stelle|emploi", tag, re.I):
            return {"kind": "feed", "url": urllib.parse.urljoin(url, href[1])}
    return None


# ---------- one list of postings from each kind ----------
# Each returns [{"title", "company", "location", "url", "posted", "html" | "text", "facts"}]; `facts` are things the
# employer states in a field of its own (workplace, pay), and go at the top of the text so that they can be quoted.

def _name(board):
    return re.sub(r"[-_.]+", " ", board).strip().title()


def _greenhouse(s):
    data = _json(f"https://boards-api.greenhouse.io/v1/boards/{urllib.parse.quote(s['board'])}/jobs?content=true")
    return [{"title": j["title"], "company": j.get("company_name") or _name(s["board"]),
             "location": (j.get("location") or {}).get("name"), "url": j["absolute_url"],
             "posted": j.get("first_published") or j.get("updated_at"), "html": html.unescape(j.get("content") or "")}
            for j in data["jobs"]]


def _lever(s):
    host = "api.eu.lever.co" if ".eu." in s.get("url", "") else "api.lever.co"
    data = _json(f"https://{host}/v0/postings/{urllib.parse.quote(s['board'])}?mode=json")
    out = []
    for j in data:
        cat, pay = j.get("categories") or {}, j.get("salaryRange") or {}
        parts = [j.get("description") or "", *(f"<h3>{x.get('text', '')}</h3><ul>{x.get('content', '')}</ul>"
                                               for x in j.get("lists") or []), j.get("additional") or ""]
        out.append({"title": j["text"], "company": _name(s["board"]), "location": cat.get("location"), "url": j["hostedUrl"],
                    "posted": datetime.date.fromtimestamp(j["createdAt"] / 1000).isoformat() if j.get("createdAt") else None,
                    "html": "\n".join(parts), "facts": {
                        "Workplace": j.get("workplaceType"), "Commitment": cat.get("commitment"),
                        "Pay": f"{pay['min']:,} - {pay['max']:,} {pay.get('currency', '')} {pay.get('interval', '')}"
                        if pay.get("min") and pay.get("max") else None}})
    return out


def _ashby(s):
    data = _json(f"https://api.ashbyhq.com/posting-api/job-board/{urllib.parse.quote(s['board'])}?includeCompensation=true")
    return [{"title": j["title"], "company": _name(s["board"]), "url": j["jobUrl"], "posted": j.get("publishedAt"),
             "location": "; ".join(filter(None, [j.get("location"), *(x.get("location") for x in j.get("secondaryLocations") or [])])),
             "html": j.get("descriptionHtml") or "", "facts": {
                 "Workplace": j.get("workplaceType"), "Employment type": j.get("employmentType"),
                 "Pay": (j.get("compensation") or {}).get("compensationTierSummary")}}
            for j in data["jobs"] if j.get("isListed", True)]


def _recruitee(s):
    data = _json(f"https://{s['board']}.recruitee.com/api/offers/")
    return [{"title": j["title"], "company": j.get("company_name") or _name(s["board"]), "url": j["careers_url"],
             "location": j.get("location") or j.get("city"), "posted": j.get("published_at"),
             "html": f"{j.get('description') or ''}\n{j.get('requirements') or ''}",
             "facts": {"Workplace": "remote" if j.get("remote") else None}} for j in data["offers"]]


def _personio(s):
    def text(node, tag):
        return (node.findtext(tag) or "").strip()
    root = _xml(get(f"https://{s['board']}/xml"), s["board"])
    out = []
    for j in root.iter("position"):
        body = "\n".join(f"<h3>{html.escape(text(d, 'name'))}</h3>{text(d, 'value')}" for d in j.iter("jobDescription"))
        out.append({"title": text(j, "name"), "company": text(j, "subcompany") or _name(s["board"].split(".")[0]),
                    "location": text(j, "office"), "url": f"https://{s['board']}/job/{text(j, 'id')}", "posted": text(j, "createdAt"),
                    "html": body, "facts": {"Employment type": text(j, "employmentType"), "Schedule": text(j, "schedule")}})
    return out


def _feed(s, url=None):
    url = url or s["url"]
    root = _xml(get(url), url)
    out, channel = [], ""
    for node in root.iter():
        node.tag = re.sub(r"\{.*?\}", "", node.tag) if isinstance(node.tag, str) else ""
    channel = (root.findtext("channel/title") or root.findtext("title") or "").strip()
    for j in [*root.iter("item"), *root.iter("entry")]:
        link = (j.findtext("link") or "").strip() or next((x.get("href") for x in j.iter("link") if x.get("href")), "")
        places = [" ".join(filter(None, (x.findtext("city"), x.findtext("country")))) or (x.text or "").strip()
                  for x in j.iter() if x.tag in ("location", "region")]
        out.append({"title": (j.findtext("title") or "").strip(), "url": link, "location": "; ".join(filter(None, places)),
                    "company": (j.findtext("creator") or j.findtext("company") or channel).strip(),
                    "posted": j.findtext("pubDate") or j.findtext("published") or j.findtext("updated"),
                    "html": j.findtext("encoded") or j.findtext("content") or j.findtext("description") or j.findtext("summary") or "",
                    "facts": {"Workplace": j.findtext("remoteStatus")}, "named": bool(j.findtext("creator") or j.findtext("company"))})
    if len(out) > 1 and all(": " in j["title"] and not j["named"] for j in out):  # a site with many companies: "Acme: Data Analyst"
        for j in out:
            j["company"], j["title"] = (x.strip() for x in j["title"].split(": ", 1))
    return out


def portals():
    """Portal searches in this repo: every <name>/cli/src/cli.ts next to the ones that come with it."""
    return sorted(p.parents[2].name for p in (ROOT / ".agents" / "skills").glob("*/cli/src/cli.ts"))


def _run(argv, what):
    try:
        r = subprocess.run(argv, cwd=ROOT, capture_output=True, text=True, encoding="utf-8", timeout=180)
    except FileNotFoundError:
        raise InputError(f"{what} needs `{argv[0]}`, which is not installed (bun: https://bun.sh)") from None
    except subprocess.TimeoutExpired:
        raise InputError(f"{what} took more than three minutes") from None
    if r.returncode:
        raise InputError(f"{what} failed: {(r.stderr or r.stdout).strip()[:300]}")
    try:
        return json.loads(r.stdout)
    except json.JSONDecodeError:
        raise InputError(f"{what} did not print JSON: {r.stdout.strip()[:200]!r}") from None


def _cli(portal, *args):
    if portal not in portals():
        raise InputError(f"no portal {portal!r}; there are: {', '.join(portals())}")
    return _run(["bun", "run", f".agents/skills/{portal}/cli/src/cli.ts", *args], portal)


def _portal(s):
    args = ["search"]
    for flag, k in (("-q", "query"), ("-l", "location"), ("--jobage", "days")):
        if s.get(k):
            args += [flag, str(s[k])]
    found, want = {}, max(RESULTS, s.get("limit", 0))
    for page in range(1, PAGES + 1):
        data = _cli(s["portal"], *args, "--page", str(page))
        before = len(found)
        for j in data["results"]:
            found.setdefault(url_key(j["url"]), {
                **{k: j.get(k) for k in ("title", "company", "location", "url")}, "posted": j.get("date"),
                "facts": {"Pay": j.get("salary"), "Workplace": j.get("workMode")}})
        # A portal that filters by place after reading the page can give an empty page with more behind it.
        more = (data.get("meta") or {}).get("total") if not data["results"] else len(found) > before
        if len(found) >= want or not more:
            break
        time.sleep(PAUSE)
    return list(found.values())


def _script_path(s):
    folder = (home() / "sources").resolve()
    p = (folder / s["file"]).resolve()
    if p.parent != folder or p.suffix != ".py" or not p.is_file():
        raise InputError(f"{s['id']}: expected a .py file in {folder}, not {s['file']!r}")
    return p


def _script(s):
    p = _script_path(s)
    if s.get("sha256") and hashlib.sha256(p.read_bytes()).hexdigest() != s["sha256"]:
        raise InputError(f"{s['file']} changed since it was added: show the person the change, then add it again with --replace")
    return items(_run([sys.executable, "-I", str(p)], s["file"]))


def listing(s):
    """What a source has now, before leaving out anything."""
    kind = s["kind"]
    reader = {"greenhouse": _greenhouse, "lever": _lever, "ashby": _ashby, "recruitee": _recruitee, "personio": _personio,
              "teamtailor": lambda s: _feed(s, f"https://{s['board']}/jobs.rss"), "feed": _feed, "portal": _portal,
              "script": _script}.get(kind)
    if not reader:
        raise InputError(f"{s['id']} is done by hand: {s['how']}")
    try:
        found = reader(s)
    except (KeyError, TypeError, AttributeError) as e:
        raise InputError(f"{s['id']}: the {kind} answer is not what it used to be ({type(e).__name__}: {e})") from None
    return [j for j in found if j.get("title") and j.get("url")]


def items(data):
    """Postings handed over as JSON: a list, or {"results": [...]}."""
    rows = data.get("results") if isinstance(data, dict) else data
    if not isinstance(rows, list) or not all(isinstance(x, dict) for x in rows):
        raise InputError('expected [{"title": ..., "company": ..., "location": ..., "url": ..., "text": ...}]')
    for x in rows:
        if not x.get("url") and (x.get("text") or x.get("html")):  # pasted: a name of its own, so that decisions can point to it
            x["url"] = f"https://pasted.invalid/{slug(str(x.get('company')))}/{slug(str(x.get('title')))}"
        missing = [k for k in ("title", "company", "url") if not isinstance(x.get(k), str) or not x[k].strip()]
        if missing:
            raise InputError(f"a posting without {', '.join(missing)}: {str(x)[:150]}")
        if not re.match(r"https?://", x["url"]):
            raise InputError(f"not a web address: {x['url']!r}")
    return rows


# ---------- the one door ----------

def wanted(s, j):
    """The words and places of the source: a cheap cut on what is collected, before anything is read."""
    where = j.get("location") or ""
    return (not s.get("words") or any(word_in(w, j["title"], plain) for w in s["words"])) and \
        (not s.get("places") or not where or any(plain(p) in plain(where) for p in s["places"]))


def full_text(s, j):
    """(raw text, is it HTML) of one posting, asking the site when the list did not bring it."""
    if (j.get("text") or "").strip():
        return j["text"], False
    if (j.get("html") or "").strip():
        return j["html"], True
    time.sleep(PAUSE)
    if s.get("kind") == "portal":
        d = _cli(s["portal"], "detail", j["url"], "--format", "json")
        if d.get("isActive") is False:
            raise InputError("it is closed")
        return d.get("description") or "", False
    return get(j["url"]).decode("utf-8", "replace"), True


def guard(raw, is_html):
    """(clean text, warning or None) through tools/posting_guard.py."""
    r = subprocess.run([sys.executable, "-I", str(ROOT / "tools" / "posting_guard.py"), "--html" if is_html else "--text"],
                       input=raw.encode("utf-8", "replace"), capture_output=True)
    out = r.stdout.decode("utf-8", "replace")
    head, sep, text = out.partition("--- text ---\n")
    if r.returncode or not sep or not text.strip():
        raise InputError("there is no text in it")
    verdict = out.splitlines()[0]
    return text.strip(), verdict.removeprefix("posting_guard: ") if "\u26a0" in verdict else None


def slug(s):
    return re.sub(r"[^a-z0-9]+", "-", plain(s)).strip("-")[:50].strip("-") or "x"


def write(j, raw, is_html, source, folder):
    text, warning = guard(raw, is_html)
    facts = [f"{k}: {v}" for k, v in (("Location", j.get("location")), *(j.get("facts") or {}).items()) if v]
    one_line = {k: " ".join(str(j.get(k) or "unknown").split()).replace('"', "'") for k in ("title", "company", "location", "url", "posted")}
    head = [f'{k}: "{v}"' for k, v in one_line.items()] + [f'source: "{source}"', f"flags: {json.dumps([warning] if warning else [])}"]
    folder.mkdir(parents=True, exist_ok=True)
    base = f"{slug(j['company'])}--{slug(j['title'])}"
    p, n = folder / f"{base}.md", 2
    while p.exists():
        p, n = folder / f"{base}-{n}.md", n + 1
    p.write_text("---\n" + "\n".join(head) + "\n---\n\n" + "\n".join(facts) + ("\n\n" if facts else "") + text + "\n", encoding="utf-8")
    return p, warning


def waiting():
    """Postings already saved in the inbox or in a company's folder, by link."""
    return {url_key(front_matter(p.read_text(encoding="utf-8", errors="replace")).get("url", ""))
            for d in ("inbox", "companies") for p in (home() / d).rglob("*.md")} - {""}


def collect(s, found, folder, limit=25, again=False):
    """Save the postings of one source that are new, or all of them with `again`. Nothing is left out without being counted."""
    res = {"source": s["id"], "found": len(found), "other_words_or_places": 0, "seen": 0, "saved": [], "left_for_next_time": 0,
           "warnings": [], "errors": []}
    mine = [j for j in found if wanted(s, j)]
    res["other_words_or_places"] = len(found) - len(mine)
    here, new = set() if again else waiting(), []
    for j in mine if again else split(json.dumps(mine))["new"]:
        key = url_key(j["url"])
        if key not in here:
            here.add(key)
            new.append(j)
    res["seen"] = len(mine) - len(new)
    res["left_for_next_time"] = max(0, len(new) - limit)
    for j in new[:limit]:
        try:
            p, warning = write(j, *full_text(s, j), s["id"], folder)
        except InputError as e:
            res["errors"].append(f"{j['title']} ({j['url']}): {e}")
            continue
        res["saved"].append(str(p))
        if warning:
            res["warnings"].append(f"{p.name}: {warning}")
    return res


def say(s):
    what = {"portal": lambda: f"{s['portal']}: {s.get('query', 'everything')}" + (f" in {s['location']}" if s.get("location") else "")
            + (f", last {s['days']} days" if s.get("days") else ""),
            "feed": lambda: s["url"], "script": lambda: f"sources/{s['file']}", "by-hand": lambda: f"you do this: {s['how']}",
            }.get(s["kind"], lambda: s["board"])()
    only = [f"titles with {' or '.join(s['words'])}"] if s.get("words") else []
    only += [f"in {' or '.join(s['places'])}"] if s.get("places") else []
    return f"{s['id']} ({s['kind']}): {what}" + (f"; only {' and '.join(only)}" if only else "")
