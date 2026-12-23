"""`factbase verify <draft>`: check a draft whose sentences cite facts.

A draft cites the facts behind each sentence as [fact-id] (several as
[a][b] or [a, b]); a core.json rule is cited as [core:<rule-id>]. For each sentence:
  (a) it cites at least one fact, and nothing is claimed after the last
      citation (greetings, closings and your signature, alone on their line,
      are exempt);
  (b) all facts it cites share one context;
  (c) every number, date, URL and proper noun in it appears in its cited
      facts, their context's entry in contexts.json, or core.json identity;
  (d) no do_not_say phrase of any fact, nor of core.json's global and
      honest-gap lists, appears (curly apostrophes count as straight ones).
What it cannot see is meaning: a true fact told with more than it says ("redesigned
the whole process") passes when it adds no number, name or banned phrase.
The reviewer (guide/helpers/reviewer.md) and the user read for that.
There is no exemption for sentences about the company: "your team is
building X" cites nothing and fails (a), and core.json bans the usual
phrasings outright. Rules in core.json's writing section say how to write,
not what is true: citing one does not satisfy (a),
and neither does citing the lists of what you never claim.
A fact's `detail` counts for (c), except for tokens that occur in some
never-say phrase: details quote wrong figures to warn
against them, so those must be in a claim. One sentence per draft may be
marked [cta], the ask of a message: exempt from (a), while (c) and (d) apply.
The word that opens a sentence is checked as a name unless it is an ordinary
opener (OPENERS): "Google used it" fails when the fact does not say Google.
"""

import re

from . import store
from .lint import _contains, _phrase
from .tokens import _norm, _present, extract

_ID = r"(?:core:)?[a-z0-9][a-z0-9-]*"
CITE_RE = re.compile(rf"\s*\[({_ID}(?:\s*,\s*{_ID})*)\]")
CTA = "cta"  # [cta]: the ask of a message ("happy to talk"), exempt from (a) only
PRONOUNS = {"I", "I'm", "I've", "I'd", "I'll", "My", "Me", "Yo", "Mi"}
# Capitalised words a letter in another language says and an English fact says in
# English; core.json's "translations" adds yours ({"Universidad": "university"}).
TRANSLATIONS = {"universidad": "university", "universität": "university", "université": "university"}
UNCITABLE_SECTIONS = {"wants", "writing", "honest_gaps", "global_do_not_say"}  # wishes, how to write, what not to say


def _apos(s):
    return s.replace("\u2019", "'").replace("\u2018", "'")


# A greeting or a closing is a whole line of its own, with nothing else in it.
GREETING_RE = re.compile(
    r"^(dear|hi|hello|hey|hola|good (?:morning|afternoon)|to whom|estimad[oa]s?|querid[oa]s?|buen[oa]s (?:días|tardes)|"
    r"sehr geehrte\w*|liebe[rs]?|guten tag|hallo|bonjour|madame|monsieur|caro|cara|prezad[oa]s?|gentile|beste|geachte)\b"
    r"[^.;:!?]*[,.:!]?$", re.I)
CLOSING_RE = re.compile(
    r"^(?:(?:(?:best|kind|warm|warmest|kindest|with best|with kind)\s+)?(?:regards|wishes)|best|sincerely|"
    r"yours(?: sincerely| faithfully| truly)?|cheers|(?:many )?thanks(?: again| in advance)?|"
    r"thank you(?: very much| again| in advance| for (?:reading|your time(?: and consideration)?))?|"
    r"(?:un |cordiales )?saludos?(?: cordial(?:es)?)?|atentamente|cordialmente|(?:muchas )?gracias(?: por su tiempo)?|"
    r"mit freundlichen grüßen|viele grüße|vielen dank|cordialement|bien à vous|merci|atenciosamente|obrigad[oa]|"
    r"cordiali saluti|grazie|met vriendelijke groet(?:en)?)[,.!]?$", re.I)
NUMBER_WORDS = {"two": "2", "three": "3", "four": "4", "five": "5", "six": "6", "seven": "7",
                "eight": "8", "nine": "9", "ten": "10", "eleven": "11", "twelve": "12",
                "dos": "2", "tres": "3", "cuatro": "4", "cinco": "5", "seis": "6", "siete": "7",
                "ocho": "8", "nueve": "9", "diez": "10"}
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90}
NUMBER_WORDS.update({w: str(n) for w, n in TENS.items()})
NUMBER_WORDS.update({w: str(n) for n, w in enumerate(
    "thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split(), 13)})
NUMBER_WORDS.update({"hundred": "100", "hundreds": "100", "thousand": "1000", "thousands": "1000", "million": "1000000",
                     "once": "11", "doce": "12", "quince": "15", "veinte": "20", "treinta": "30", "cuarenta": "40",
                     "cincuenta": "50", "sesenta": "60", "setenta": "70", "ochenta": "80", "noventa": "90",
                     "cien": "100", "cientos": "100", "mil": "1000", "miles": "1000"})
# "one"/"uno" left out: "one of", "one day" read as words far more than counts
AMBIGUOUS = {"once", "miles", "mil"}  # Spanish numbers that are English words


def _digits(text):
    """One spelling for each figure: twenty-five -> 25, 21 percent -> 21%, from 21 to 12% -> from 21% to 12%."""
    unit = {w: int(n) for w, n in NUMBER_WORDS.items() if len(n) == 1 and w.isascii()}
    text = re.sub(rf"\b({'|'.join(TENS)})-({'|'.join(unit)})\b",
                  lambda m: str(TENS[m[1].lower()] + unit[m[2].lower()]), text, flags=re.I)
    text = re.sub(r"(\d)\s*(?:%|per ?cent\b|por ciento\b)", r"\1%", text, flags=re.I)
    return re.sub(r"(\d)(\s*(?:-|to|and|a|y)\s*\d[\d.,]*%)", r"\1%\2", text)


ABBREVIATION = re.compile(r"(?:\b(?:e\.g|i\.e|etc|mr|mrs|ms|dr|prof|sr|sra|st|vs|approx|no|inc|ltd|co|corp|p\.ej|aprox|z\.b|ca)"
                          r"|(?<![\w.])[A-Za-z]|\b[A-Z]\.[A-Z]|^\W*\d+)\.$", re.I)


def sentences(text):
    """Split into (line_no, sentence) keeping citations attached to the
    sentence they follow: "... drivers [a]. Next" -> ["... drivers [a].", "Next"].
    Whatever comes after a full stop is a new sentence, capital letter or not."""
    out = []
    for ln, line in enumerate(text.splitlines(), 1):
        line = re.sub(r"^\s*(?:[-*•]\s+)?", "", line).rstrip()
        start = 0
        for m in re.finditer(r"[.!?]+[\"”’')*_]*(?:\s*\[[^\]]+\])*\s+", line):
            if ABBREVIATION.search(line[start:m.start() + 1]):
                continue
            out.append((ln, line[start:m.end()].strip()))
            start = m.end()
        out.append((ln, line[start:].strip()))
    return [(ln, s) for ln, s in out if s]


def cited(sentence):
    ids = []
    for m in CITE_RE.finditer(sentence):
        ids += [x.strip() for x in m.group(1).split(",")]
    return ids


def strip(text):
    return "\n".join(re.sub(r"\s+([.,;:!?])", r"\1", CITE_RE.sub("", l)) for l in text.splitlines())


def _exempt(s, identity):
    """"greeting", "closing" or "signature" when the line is only that, else None: these need no citation."""
    bare = CITE_RE.sub("", s).strip()
    words = bare.rstrip(",.!").split()
    if not words:
        return None
    if len(words) <= 7 and GREETING_RE.match(bare) and not re.search(r"\b(I|I'm|I've|my|yo|he|mi)\b", _apos(bare)):
        return "greeting"
    if CLOSING_RE.match(bare):
        return "closing"
    # a signature is your own name, as core.json has it
    if len(words) <= 5 and all(w[:1].isupper() for w in words) and _present("name", " ".join(words), _norm(identity)):
        return "signature"
    return None


# Words that open a sentence with a capital and are not names. Together with -ing, -ed and -ly, and whatever the cited
# facts say, they cover ordinary prose; anything else at the start of a sentence is taken for a name.
OPENERS = set("""
a an the this that these those there here it its he she they we you your our their his her who what which when where why how
if then so but and or nor yet for from with without within at in on by to of as into onto over under about above after
again against all almost already also although always among another any anyone anything around because been before behind
being below best better between beyond both by can could did do does during each either enough even ever every everyone
everything few first last next finally however i just later less like many may maybe me mine more most much must my near
never no nobody none not nothing now often once one only other others out outside own perhaps rather same second since
some someone something sometimes soon still such than thanks third though through thus till today together tomorrow too
toward two under unlike until up upon us very was were while will would yes yesterday
built led ran wrote made kept took gave got went came saw found left held taught spent brought set put cut met won sold
grew drew spoke chose began knew thought work works people part parts most users clients customers teams data results
half whole time years year months month weeks week days day problems projects project tests code
el la los las un una unos unas esto esta este ese esa eso estos estas aquí allí y o pero si sin con de del desde en entre
hasta para por porque como cuando donde aunque además también tampoco así ahora antes después luego entonces hoy ayer
mi mis tu su sus nuestro nuestra yo me te se nos lo le les al cada todo toda todos todas algo alguien nada nadie ningún
no sí ya muy más menos mucho poco otro otra mismo durante mientras sobre tras según hice he hemos había fue era son
trabajé escribí construí llevé dirigí aprendí programé diseñé analicé
""".split())


def _opener(sentence, vocab, hay):
    """The first word when it may be a name that the cited facts do not have, else None."""
    m = re.match(r"[^\w]*([^\W\d_][\w'’-]*)", CITE_RE.sub("", sentence))
    if not m or not m[1][0].isupper() or _apos(m[1]) in PRONOUNS:
        return None
    word = re.sub(r"'(s|m|ve|d|ll|re)$", "", _apos(m[1]))
    for part in word.split("-"):
        low = part.lower()
        if not part or low in OPENERS or low in NUMBER_WORDS or _present("name", part, hay):
            continue
        if part not in vocab and (re.search(r"(ing|ed|ly|mente|ando|iendo)$", low) or not part[0].isupper()):
            continue
        return part
    return None


def _tokens(sentence):
    """Checkable tokens: numbers, dates, URLs, emails, proper nouns."""
    bare = _digits(CITE_RE.sub("", sentence))
    ex = extract(bare)

    def skip(t):
        return t in PRONOUNS or t.lower() in NUMBER_WORDS
    toks = []
    for kind in ("url", "email", "doi", "date", "number", "identifier", "name"):
        toks += [(kind, t) for t in sorted(ex[kind]) if not (kind == "name" and skip(t))]
    for w in re.findall(r"[^\W\d_]+", bare):
        if w.lower() in NUMBER_WORDS and w.lower() not in AMBIGUOUS:
            toks.append(("number-word", w))
    return toks


def verify(text, facts=None, core=None, contexts=None):
    facts = store.active(store.load_facts() if facts is None else facts)
    core = store.load_core() if core is None else core
    contexts = store.load_contexts() if contexts is None else contexts
    by_id = {d["id"]: d for d in facts}
    ctx_by = {c["id"]: c for c in contexts}
    identity = " ".join(r["rule"] for r in core.get("identity", []))
    core_by = {rid: text for _, rid, text in store.core_rules(core)}
    uncitable = {rid for sec, rid, _ in store.core_rules(core) if sec in UNCITABLE_SECTIONS}
    vocab = set()
    for d in facts:
        vocab |= extract(d["claim"])["name"]
    all_bans = list(dict.fromkeys(store.core_do_not_say(core) + [p for d in facts for p in d["do_not_say"]]))
    # tokens that occur in a never-say phrase are wrong figures
    # some details quote; for them only claims, values and contexts count
    poisoned = set()
    for p in all_bans:
        ex = extract(_phrase(p))
        poisoned |= {_norm(t) for k in ("number", "date", "name") for t in ex[k]}
    translations = {**TRANSLATIONS, **{k.lower(): v.lower() for k, v in core.get("translations", {}).items()}}
    rows, asks = [], 0
    for ln, s in sentences(text):
        row = {"line": ln, "sentence": s, "cites": cited(s), "reasons": []}
        cta = CTA in row["cites"]
        row["cites"] = [i for i in row["cites"] if i != CTA]
        asks += cta
        exempt = None if row["cites"] else _exempt(s, identity)
        if cta and asks > 1:
            row["reasons"].append("(a) only one sentence per draft can be the [cta]")
        after = re.split(r"\[[^\]]*\]", s)[-1] if CITE_RE.search(s) else ""
        if re.search(r"\w", after):
            row["reasons"].append(f"(a) nothing is cited for {after.strip(' .,;')!r}: a citation goes at the end")
        core_ids = [i for i in row["cites"] if i.startswith("core:")]
        ids = [i for i in row["cites"] if not i.startswith("core:")]
        bad = [i for i in ids if i not in by_id] + [i for i in core_ids if i[5:] not in core_by]
        rule_only = [i for i in core_ids if i[5:] in uncitable]
        if rule_only:
            row["reasons"].append(f"(a) {', '.join(rule_only)} is not something you did: cite a fact")
        core_ids = [i for i in core_ids if i[5:] not in uncitable]
        if not ids and not core_ids and not exempt and not rule_only and not cta:
            row["reasons"].append("(a) cites no fact")
        if bad:
            row["reasons"].append(f"unknown or superseded fact id: {', '.join(bad)}")
        good = [by_id[i] for i in ids if i in by_id]
        ctxs = sorted({d["context"] for d in good})
        if len(ctxs) > 1:
            row["reasons"].append(f"(b) cites facts from {len(ctxs)} contexts: " +
                                  "; ".join(f"{c} ({', '.join(d['id'] for d in good if d['context'] == c)})"
                                            for c in ctxs))
        strict_parts = [identity] + [core_by.get(i[5:], "") for i in core_ids]
        for d in good:
            strict_parts += [d["claim"], f"{d.get('value', '')} {d.get('unit', '')}"]
        for c in ctxs:
            cx = ctx_by.get(c, {})
            strict_parts += [cx.get("name", ""), cx.get("period", ""), cx.get("role", "")]
        strict = _norm(_digits(" ".join(strict_parts)))
        loose = _norm(_digits(" ".join([strict] + [d.get("detail", "") for d in good])))
        missing = []
        for kind, tok in _tokens(s):
            if exempt == "greeting" and kind in ("name", "identifier"):
                continue  # "Dear Acme team," names the reader, not a claim
            figure = NUMBER_WORDS[tok.lower()] if kind == "number-word" else _norm(tok)
            hay = strict if figure in poisoned else loose
            if kind == "name" and tok.lower() in translations:
                ok = _present("name", tok, hay) or translations[tok.lower()] in hay.lower()
            elif kind == "number-word":
                digit = NUMBER_WORDS[tok.lower()]  # "nueve" passes on "nine" or "9"
                ok = _present("number", digit, hay) or any(
                    _present("name", w, hay) for w, d in NUMBER_WORDS.items() if d == digit)
            else:
                ok = _present(kind, tok, hay) or kind == "number" and any(
                    _present("name", w, hay) for w, d in NUMBER_WORDS.items() if d == tok)
            if not ok:
                missing.append(tok)
        opener = None if exempt or cta and not good else _opener(s, vocab, loose)
        if opener and opener not in missing and opener.lower() not in translations:
            missing.append(f"{opener} (if it is not a name, do not open the sentence with it)")
        if missing:
            row["reasons"].append(f"(c) not in the cited facts: {', '.join(dict.fromkeys(missing))}")
        bare = _apos(CITE_RE.sub("", s))
        hits = [p for p in all_bans if _contains(bare, _apos(_phrase(p)))]
        if hits:
            row["reasons"].append(f"(d) never-say phrase: {'; '.join(hits)}")
        row["ok"] = not row["reasons"]
        if exempt and row["ok"]:
            row["exempt"] = True
        rows.append(row)
    return rows


def render(rows):
    out = []
    for r in rows:
        tag = "EXEMPT" if r.get("exempt") else ("PASS" if r["ok"] else "FAIL")
        out.append(f"{tag:6s} L{r['line']}: {r['sentence']}")
        for why in r["reasons"]:
            out.append(f"         - {why}")
    n_fail = sum(1 for r in rows if not r["ok"])
    out.append(f"\nsentences={len(rows)} failed={n_fail}")
    return "\n".join(out)
