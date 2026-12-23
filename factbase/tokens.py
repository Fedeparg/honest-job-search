"""Pull the checkable tokens out of a text (numbers, dates, links, names) and look for them in another."""

import re
import unicodedata

MONTHS = ("January|February|March|April|May|June|July|August|September|October|"
          "November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec")

URL_RE = re.compile(r"https?://[^\s)>\]`*\"]+")
EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
DOI_RE = re.compile(r"\b10\.\d{4,9}/[^\s)]+")
ISO_RE = re.compile(r"\b\d{4}-\d{2}-\d{2}\b")
MONTH_DATE_RE = re.compile(rf"\b(?:\d{{1,2}} )?(?:{MONTHS}) \d{{4}}\b")
NUM_RE = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?(?:k|M|B|%)?(?![\w])")
TICK_RE = re.compile(r"`([^`]+)`")
REF_RE = re.compile(r"(?:#|§)\d+|\b[A-Za-z][\w.-]*/[\w.-]+#\d+")
# Proper names: a capitalised or mixed-case word that is not the first word
# of a sentence, or any word mixing letters and digits (3D, Route66).
WORD_RE = re.compile(r"[A-Za-zÀ-ÿ][\w.+'’-]*[\wÀ-ÿ+]|[A-Za-z]")


def _norm(s):
    s = unicodedata.normalize("NFC", s)
    s = s.replace("’", "'").replace("“", '"').replace("”", '"')
    return s.lower()


def _strip_md(text):
    return text.replace("**", "").replace("*", "")


def extract(text):
    """Return {kind: set(tokens)} from markdown text."""
    out = {k: set() for k in ("url", "email", "doi", "date", "number", "identifier", "name")}
    t = _strip_md(text)
    for m in URL_RE.findall(t):
        out["url"].add(m.rstrip(".,;:"))
    t_nourl = URL_RE.sub(" ", t)
    out["email"].update(e.rstrip(".") for e in EMAIL_RE.findall(t_nourl))
    out["doi"].update(d.rstrip(".,;") for d in DOI_RE.findall(t))
    out["date"].update(ISO_RE.findall(t_nourl))
    out["date"].update(MONTH_DATE_RE.findall(t_nourl))
    out["identifier"].update(m.strip() for m in TICK_RE.findall(t_nourl))
    out["identifier"].update(REF_RE.findall(t_nourl))
    no_dates = ISO_RE.sub(" ", t_nourl)
    for n in NUM_RE.findall(no_dates):
        n = n.rstrip(",")
        if n:
            out["number"].add(n)
    # names
    for line in t_nourl.splitlines():
        line = TICK_RE.sub(" ", line)
        line = re.sub(r"^\s*(#+|-|\d+\.|\|)\s*", "", line)
        sentence_start = True
        for m in re.finditer(r"\S+", line):
            raw = m.group(0)
            w = raw.strip("()[]{}\"'“”,;:!?|*")
            ends = raw.rstrip("\"')]”*").endswith((".", ":", "?", "!", "|")) or raw in ("-", "|")
            core = w.rstrip(".").strip("()[]\"'“”,;:")
            if core and (any(c.isdigit() for c in core) and any(c.isalpha() for c in core)):
                out["name"].add(core)
            elif core and not sentence_start and core[:1].isupper():
                out["name"].add(core)
            elif core and sum(c.isupper() for c in core) >= 2 and core.isalpha():
                out["name"].add(core)
            sentence_start = ends or raw.endswith(("(",)) or raw.startswith("(") and raw[1:2].isupper()
    return out


def _variants(kind, tok):
    v = {tok}
    if kind == "number":
        bare = tok.replace(",", "")
        v.add(bare)
        m = re.fullmatch(r"(-?\d+(?:\.\d+)?)k", tok)
        if m:
            n = int(float(m.group(1)) * 1000)
            v.update({str(n), f"{n:,}"})
        if re.fullmatch(r"\d{4,}", bare):
            v.add(f"{int(bare):,}")
    if kind == "date":
        short = {"January": "Jan", "February": "Feb", "March": "Mar", "April": "Apr",
                 "June": "Jun", "July": "Jul", "August": "Aug", "September": "Sep",
                 "October": "Oct", "November": "Nov", "December": "Dec"}
        for a, b in short.items():
            if a in tok:
                v.add(tok.replace(a, b))
            if re.search(rf"\b{b}\b", tok):
                v.add(re.sub(rf"\b{b}\b", a, tok))
    return v


def _present(kind, tok, hay):
    for v in _variants(kind, tok):
        nv = _norm(v)
        if kind in ("number",):
            if re.search(rf"(?<![\d.]){re.escape(nv)}(?![\d%])(?!(?:k|m|b)\b)(?![.,]\d)", hay):
                return True
        elif kind == "name":
            if "/" in v and "://" not in v and "#" not in v:
                if all(_present("name", part, hay) for part in v.split("/") if part):
                    return True
            if re.fullmatch(r"\d+(?:\.\d+)?k", v) and _present("number", v, hay):
                return True
            if re.search(rf"(?<![\w]){re.escape(nv)}(?![\w])", hay):
                return True
        elif nv in hay:
            return True
    return False
