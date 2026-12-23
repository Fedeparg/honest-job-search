"""What a model read in a posting, checked against the posting itself.

A model reads the posting and writes a reading: one entry per field, each with
the value and the words it was taken from.

  {"years_required": {"value": 3, "quote": "at least 3 years of experience"},
   "salary_max": {"value": 3500, "period": "month", "quote": "up to 3,500 EUR a month"}}

The model can misread a posting or make something up. `check_reading` keeps a
value only when its quote is literally in the posting and, for numbers,
languages, names and skills, when the quote contains the value. Anything else
becomes unknown, with the reason. A rule never sees an unsupported value.

The person's own yes/no questions are always in the reading, with null when the
posting does not answer: a question that is missing was never looked at.

Pay is compared per year. A month counts 12 times, or as many as the entry says
("payments": 14, which the quote must state); a day 220 times; an hour, 52 weeks
of the hours_per_week the posting states, or of 40. What the pay is per, and its
currency, are looked for next to the figure too.
"""

import re
import unicodedata

TEXT, NUMBER, LIST, BOOL, CHOICE = "text", "number", "list", "yes/no", "choice"

# field -> (kind, what it means, allowed values for a choice)
FIELDS = {
    "title": (TEXT, "job title as written", None),
    "company": (TEXT, "who posts the job", None),
    "city": (TEXT, "city of the office", None),
    "countries": (LIST, "countries where the person may work, in English; never the headquarters", None),
    "work_mode": (CHOICE, "where the work happens", ("remote", "hybrid", "on-site")),
    "contract": (CHOICE, "type of contract", ("permanent", "temporary", "contractor", "internship")),
    "years_required": (NUMBER, "years of experience required; a range counts by its lower end, "
                               "and the highest figure wins when several are asked", None),
    "salary_min": (NUMBER, "bottom of the stated pay", None),
    "salary_max": (NUMBER, "top of the stated pay", None),
    "hours_per_week": (NUMBER, "hours a week, when stated", None),
    "salary_currency": (TEXT, "currency code of the stated pay (EUR, USD...)", None),
    "languages_required": (LIST, "languages required, in English; not the ones that are only a plus", None),
    "skills_required": (LIST, "tools and skills required, as written", None),
    "visa_sponsorship": (BOOL, "the employer sponsors a visa", None),
    "people_management": (BOOL, "the job includes managing people", None),
    "staffing_agency": (BOOL, "posted by an agency or for an unnamed client", None),
    "closed": (BOOL, "the posting says it is closed or expired", None),
    "written_in": (TEXT, "language the posting is written in, in English; code works it out, leave it out of the reading", None),
}
PER_YEAR = {"year": 1, "month": 12, "day": 220, "hour": 52 * 40}
# The quote must contain the value for these; for the rest only the quote is checked.
VALUE_IN_QUOTE = {"title", "company", "city", "skills_required", "languages_required"}

# Names of each language; those in STEMS also match longer words ("Deutschkenntnisse", "Nederlandse").
LANGUAGES = {
    "english": ("english", "inglés", "englisch", "anglais", "inglês", "inglese", "engels", "engelsk", "angielski"),
    "spanish": ("spanish", "español", "castellano", "spanisch", "espagnol", "espanhol", "spagnolo", "spaans", "spansk"),
    "german": ("german", "alemán", "deutsch", "allemand", "alemão", "tedesco", "duits", "tysk"),
    "french": ("french", "francés", "französisch", "français", "francês", "francese", "frans", "fransk", "francophone"),
    "portuguese": ("portuguese", "portugués", "portugiesisch", "portugais", "português", "portoghese", "portugees"),
    "italian": ("italian", "italiano", "italienisch", "italien"),
    "dutch": ("dutch", "neerlandés", "holandés", "niederländisch", "néerlandais", "holandês", "olandese", "nederlands"),
    "danish": ("danish", "dansk", "danés", "dänisch", "danois"),
    "swedish": ("swedish", "svenska", "sueco", "schwedisch", "suédois"),
    "norwegian": ("norwegian", "norsk", "noruego", "norwegisch", "norvégien"),
    "polish": ("polish", "polski", "polskiego", "polaco", "polnisch", "polonais"),
    "catalan": ("catalan", "catalán", "català", "katalanisch"),
    "basque": ("basque", "euskera", "euskara", "vasco"),
    "galician": ("galician", "gallego", "galego"),
    "finnish": ("finnish", "suomi", "suomen kieli"),
    "czech": ("czech", "čeština", "česky", "checo"),
    "romanian": ("romanian", "română", "rumano"),
    "hungarian": ("hungarian", "magyar", "húngaro"),
    "greek": ("greek", "ελληνικά", "griego"),
    "turkish": ("turkish", "türkçe", "turco"),
    "russian": ("russian", "русский", "ruso", "russisch"),
    "ukrainian": ("ukrainian", "українська", "ucraniano"),
    "arabic": ("arabic", "العربية", "árabe", "arabisch"),
    "hebrew": ("hebrew", "עברית", "hebreo"),
    "chinese": ("chinese", "mandarin", "cantonese", "中文", "汉语", "普通话", "chino"),
    "japanese": ("japanese", "日本語", "japonés"),
    "korean": ("korean", "한국어", "coreano"),
    "hindi": ("hindi", "हिन्दी"),
}
LANGUAGES.update({x: (x,) for x in (
    "albanian armenian bengali bulgarian croatian estonian farsi georgian icelandic indonesian irish latvian lithuanian "
    "macedonian malay maltese persian serbian slovak slovenian swahili tagalog tamil thai urdu vietnamese welsh").split()})
STEMS = {
    "english": "ingl[eé]s|englisch|anglais|inglês|engels",
    "spanish": "español|espanol|spanisch|espagnol|spaans",
    "german": "alem[aá]n|deutsch(?!land)|allemand|duits(?!land)",
    "french": "franc[eé]s|französisch|français|frans",
    "portuguese": "portugu[eé]s|portugiesisch|portugais",
    "italian": "italian|italienisch",
    "dutch": "nederlands|niederländisch|néerlandais|holand[eé]s",
    "danish": "dansk|dänisch",
    "swedish": "svensk|schwedisch",
    "norwegian": "norsk|norwegisch",
    "polish": "polsk|polnisch",
    "catalan": "catal[aà]|katalanisch",
}
# Everyday words of each language, to tell which one a posting is written in.
EVERYDAY = {
    "English": "the and of to with you we our for your is are will be this",
    "Spanish": "el los las del y con para una por que en de nuestro se al es la",
    "Portuguese": "o os as das dos e com uma para que em de não você da do no na",
    "French": "le les des et avec pour une nous vous du est dans la de au sur en",
    "German": "der die das und mit für wir du ist eine den zu sie im von auf",
    "Italian": "il gli di e con per una che della nel sono la del dei un",
    "Dutch": "de het een en van met voor wij je is op ons bij aan of te",
    "Danish": "og er til med for vi du på af det en at den som efter mere",
    "Norwegian": "og er til med for vi du på av det en å den som etter mer",
    "Swedish": "och att är på för med vi du av ett en som det till",
    "Polish": "i w na z do się że jest oraz dla od nie o praca jako przez",
}
WORD_NUMBERS = {}
for _words in ("one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
               "seventeen eighteen nineteen twenty",
               "un dos tres cuatro cinco seis siete ocho nueve diez", "um dois três quatro cinco seis sete oito nove dez",
               "un deux trois quatre cinq six sept huit neuf dix",
               "ein zwei drei vier fünf sechs sieben acht neun zehn elf zwölf",
               "een twee drie vier vijf zes zeven acht negen tien", "uno due tre quattro cinque sei sette otto nove dieci"):
    WORD_NUMBERS.update({w: n for n, w in enumerate(_words.split(), 1)})
WORD_NUMBERS.update({"una": 1, "uma": 1, "eine": 1, "une": 1})

# How a pay figure says what it is per, and in what money.
_PER = r"(?:\b(?:per|a|an|each|every|al|por|pro|im|par|ao|all'|om|i|je)\s*|/\s*|l')"
PERIODS = {
    "year": _PER + r"(?:year|yr|annum|año|ano|anno|jahr|an|année|jaar|år)\b|\bp\.\s?a\.|\b(?:annual(?:ly)?|yearly|anual(?:es)?|"
                   r"jährlich|annuels?|annuo|annui|jahresgehalt|bruttojahresgehalt)\b",
    "month": _PER + r"(?:month|mes|monat|mois|mês|mese|maand|måned|månad)\b|"
                    r"\b(?:monthly(?! payment)|mensual(?:es)?|monatlich|mensuels?|mensal|mensais|mensili?|maandelijks)\b",
    "day": _PER + r"(?:day|día|dia|tag|jour|giorno|dag)\b|\b(?:daily|tagessatz|dagtarief)\b",
    "hour": _PER + r"(?:hour|hr|h|hora|stunde|std|heure|ora|uur)\b|\b(?:hourly|stundenlohn|uurtarief)\b",
}
CURRENCIES = {  # what a posting writes -> the codes it can mean; the first one when nothing says otherwise
    r"€|\beuros?\b|\beur\b": ("EUR",), r"£|\bgbp\b": ("GBP",), r"\bchf\b": ("CHF",), r"\bsek\b": ("SEK",),
    r"\bnok\b": ("NOK",), r"\bdkk\b": ("DKK",), r"\bpln\b|zł": ("PLN",), r"\bczk\b": ("CZK",), r"₹|\binr\b": ("INR",),
    r"\bjpy\b|円": ("JPY",), r"r\$|\bbrl\b": ("BRL",), r"\busd\b|us\$": ("USD",), r"\bcad\b": ("CAD",), r"\baud\b": ("AUD",),
    r"(?<![a-z])\$": ("USD", "CAD", "AUD", "NZD", "SGD", "HKD", "MXN"),
}
CURRENCIES.update({rf"\b{c}\b": (c.upper(),) for c in (
    "aed bgn cny hkd huf ils isk krw mxn nzd ron rub sar sgd thb try uah zar").split()})


class InputError(ValueError):
    pass


FRONT = re.compile(r"\A\ufeff?---\r?\n(.*?)\r?\n---\r?\n", re.S)


def front_matter(text):
    m = FRONT.match(text)
    out = {}
    for line in m.group(1).splitlines() if m else []:
        k, sep, v = line.partition(":")
        if sep:
            out[k.strip()] = v.strip().strip('"')
    return out


def posting_text(text):
    """What the employer wrote: the body, and the title, company and place of the header.

    The rest of the header is ours. `flags` may quote the hidden text the guard took out, and `source` holds
    the search words, so neither can back a value or waive a rule.
    """
    fm = front_matter(text)
    return "\n".join([*(fm[k] for k in ("title", "company", "location") if fm.get(k)), FRONT.sub("", text, count=1)])


def norm(s):
    """Lower case, single spaces, plain quotes and hyphens: what may differ between a page and a quote."""
    s = unicodedata.normalize("NFKC", str(s)).casefold()
    s = re.sub(r"[\u2018\u2019]", "'", s)
    s = re.sub(r"[\u201c\u201d]", '"', s)
    s = re.sub(r"[\u2010-\u2015]", "-", s)
    return re.sub(r"\s+", " ", s).strip()


def plain(s):
    """norm without accents, to compare what a person typed with what a posting says (Malaga, Málaga)."""
    return "".join(c for c in unicodedata.normalize("NFD", norm(s)) if not unicodedata.combining(c))


# A letter or digit, except in scripts that do not put spaces between words.
_W = r"[^\W\u3040-\u9fff\uac00-\ud7af]"


def word_in(phrase, text, how=norm):
    p = how(phrase)
    return bool(p) and re.search(rf"(?<!{_W}){re.escape(p)}(?!{_W})", how(text)) is not None


def find_quote(quote, body):
    """Where a quote is in the (normalised) posting. It may not start or end inside a word or a number:
    "30,000 EUR" is not a quote of "130,000 EUR"."""
    q = norm(quote)
    if not q:
        return None
    before = after = ""
    if re.match(_W, q):
        before = rf"(?<!{_W})"
    if q[0].isdigit():
        before += r"(?<!\d[.,'])" + (r"(?<!\d )" if re.match(r"\d{3}(?!\d)", q) else "")
    if re.match(_W, q[-1]):
        after = rf"(?!{_W})"
    if q[-1].isdigit():
        after += r"(?![.,']\d)(?! \d{3}(?!\d))"
    return re.search(before + re.escape(q) + after, body)


def language_key(name):
    """The English name of a language, whatever language it is named in; None when it is not known."""
    n = plain(name)
    return next((k for k, names in LANGUAGES.items() if n in map(plain, (k, *names))), None)


def names_language(language, text):
    """Does the text name this language, in any of the languages above?"""
    key = language_key(language)
    if any(word_in(n, text) for n in LANGUAGES.get(key, (language,))):
        return True
    return key in STEMS and re.search(rf"(?<!\w)(?:{STEMS[key]})", norm(text)) is not None


def written_in(text):
    """The language of a posting, or None when it is short, mixed or close to another one
    (Danish and Norwegian). Counts everyday words, nothing else."""
    words = re.findall(r"[^\W\d_]+", norm(FRONT.sub("", text, count=1)))
    count = sorted(((sum(w in ws for w in words), lang) for lang, ws in
                    ((k, set(v.split())) for k, v in EVERYDAY.items())), reverse=True)
    (first, lang), (second, _) = count[:2]
    return lang if first >= 12 and first >= 1.3 * second else None


def numbers_in(text):
    """Every number a text states: 60,000 / 60.000 / 60 000 / 60k / EUR60000 / 3.5 / three."""
    out = set()
    t = re.sub(r"\b(eur|usd|gbp|chf|sek|nok|dkk|pln|cad|aud)(?=\d)", r"\1 ", norm(text))
    for m in re.finditer(r"(?<![\w.,])(\d{1,3}(?:[.,' ]\d{3})+|\d+(?:[.,]\d+)?)\s*(k\b|mil\b)?", t):
        raw, k = m.group(1), m.group(2)
        if re.fullmatch(r"\d{1,3}(?:[.,' ]\d{3})+", raw):
            n = float(re.sub(r"\D", "", raw))
        else:
            n = float(raw.replace(",", "."))
        out.add(n * 1000 if k else n)
        if not k and n < 1000 and re.match(r"\s*(?:-|to|a)\s*\d+(?:[.,]\d+)?\s*(?:k|mil)\b", t[m.end():]):
            out.add(n * 1000)  # "50-60k"
    for w in re.findall(r"[^\W\d_]+", t):
        if w in WORD_NUMBERS:
            out.add(float(WORD_NUMBERS[w]))
    return out


def range_tops(text):
    """The upper ends of the ranges in a text ("3-5 years", "between 3 and 5"), unless stated on their own too."""
    t = norm(text)
    tops = [m.group(2) for m in re.finditer(r"(?<![\w.,])(\d{1,2})\s*(?:-|to|bis|a|à|and|y|e|et|und)\s*(\d{1,2})(?!\w)", t)]
    return {float(x) for x in tops if len(re.findall(rf"(?<![\w.,]){x}(?!\w)", t)) == tops.count(x)}


def currency(text):
    """The codes a text can mean by the money it names: () none, one, or several for "$"."""
    t = norm(text)
    found = [codes for rx, codes in CURRENCIES.items() if re.search(rx + r"|(?<![a-z])(?:" + codes[0].lower() + r")(?=\d)", t)]
    exact = [c for c in found if len(c) == 1]
    if len(found) > 1 and exact:  # "$60,000 CAD": the code says which dollar
        found = [c for c in found if not (len(c) > 1 and any(e[0] in c for e in exact))]
    return found[0] if len(found) == 1 else () if not found else tuple(sorted({c for f in found for c in f}))


def periods(text):
    t = norm(text)
    return [p for p, rx in PERIODS.items() if re.search(rx, t)]


def field_kind(name, questions):
    if name in FIELDS:
        return FIELDS[name][0]
    if name in questions:
        return BOOL
    raise InputError(f"unknown field {name!r}; known: {', '.join([*FIELDS, *questions])}")


def _typed(name, kind, v):
    if kind == NUMBER:
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            raise InputError(f"{name}: expected a number, got {v!r}")
    elif kind == BOOL:
        if not isinstance(v, bool):
            raise InputError(f"{name}: expected true or false, got {v!r}")
    elif kind == LIST:
        if not (isinstance(v, list) and v and all(isinstance(x, str) and x.strip() for x in v)):
            raise InputError(f"{name}: expected a list of strings, got {v!r}")
    elif not isinstance(v, str) or not v.strip():
        raise InputError(f"{name}: expected text, got {v!r}")
    if kind == CHOICE and v not in FIELDS[name][2]:
        raise InputError(f"{name}: {v!r} is not one of {', '.join(FIELDS[name][2])}")


def _unsupported(name, kind, value, quotes):
    """Why the quotes do not back the value, or None."""
    joined = " | ".join(quotes)
    if kind == NUMBER and float(value) not in numbers_in(joined):
        return f"the quote does not state {value:g}"
    if name == "years_required" and float(value) in range_tops(joined):
        return f"{value:g} is the top of a range, and its lower end counts"
    if name == "salary_currency" and not set(currency(value)) & set(currency(joined)):
        return f"the quote does not say {value}" if currency(value) else f"{value} is not a currency this knows"
    if name in VALUE_IN_QUOTE:
        for item in value if isinstance(value, list) else [value]:
            if not (names_language if name == "languages_required" else word_in)(item, joined):
                return f"the quote does not mention {item}"
    return None


def _pay_period(entry, name, value, around):
    """(period, payments, problem): what the figure is per, as declared and as the posting says it."""
    period, payments = entry.get("period"), entry.get("payments")
    if period is not None and (not isinstance(period, str) or period not in PER_YEAR):
        raise InputError(f"{name}: period must be one of {', '.join(PER_YEAR)}")
    said = periods(around)
    if payments is not None:
        _typed("payments", NUMBER, payments)
        if period != "month":
            raise InputError(f"{name}: payments goes with a monthly figure")
        if float(payments) not in numbers_in(around):
            return period, payments, f"the quote does not state {payments:g} payments"
        return period, payments, None
    if period is None:
        if len(said) > 1:
            return None, None, f"the posting speaks of pay per {' and per '.join(said)}: say which one"
        if not said and value < 10000:
            return None, None, "the posting does not say what the pay is per"
        return (said or ["year"])[0], None, None
    if said and period not in said:
        return period, None, f"the posting says per {said[0]}, not per {period}"
    if not said and period != "year":
        return period, None, f"the posting does not say it is per {period}"
    return period, None, None


def check_reading(reading, text, questions=None):
    """Return (values, problems): the fields the posting backs, and why the others were set aside.

    Salaries come out as a yearly figure. A malformed reading raises InputError.
    """
    questions = questions or {}
    if not isinstance(reading, dict):
        raise InputError("the reading must be a JSON object")
    body = norm(posting_text(text))
    values, problems, pay, money = {}, {}, {}, []
    for name, entry in reading.items():
        kind = field_kind(name, questions)
        if name == "written_in":
            continue
        if entry is None or (isinstance(entry, dict) and entry.get("value") is None):
            continue
        if not isinstance(entry, dict):
            raise InputError(f"{name}: expected {{\"value\": ..., \"quote\": ...}}, got {entry!r}")
        value, quotes = entry["value"], entry.get("quote")
        _typed(name, kind, value)
        quotes = [quotes] if isinstance(quotes, str) else [] if quotes is None else quotes
        if not isinstance(quotes, list) or not all(isinstance(q, str) for q in quotes):
            raise InputError(f"{name}: a quote must be text, or a list of texts")
        if not any(norm(q) for q in quotes):
            problems[name] = "no quote from the posting"
            continue
        found = [find_quote(q, body) for q in quotes]
        if None in found:
            problems[name] = f"the quote is not in the posting: {quotes[found.index(None)]!r}"
            continue
        why = _unsupported(name, kind, value, quotes)
        if why:
            problems[name] = why
            continue
        if name in ("salary_min", "salary_max"):
            # a quote cut short still has its "a month" or "GBP" right after it
            around = " | ".join(q if periods(q) and currency(q) else q + re.split(r"[.;](?:\s|$)", body[m.end():m.end() + 25])[0]
                                for q, m in zip(map(norm, quotes), found))
            period, payments, why = _pay_period(entry, name, value, around)
            if why:
                problems[name] = why
                continue
            pay[name] = (period, payments)
            money.append(currency(around))
        if name == "languages_required":
            value = list(dict.fromkeys((language_key(x) or x).title() for x in value))
        values[name] = value
    for name, (period, payments) in pay.items():
        values[name] *= payments or PER_YEAR[period]
        if period == "hour":
            values[name] *= values.get("hours_per_week", 40) / 40
    _settle_currency(values, problems, pay, money)
    for q in questions:
        if q not in reading:
            problems[q] = "the reading skips this question: read the posting again"
    return values, problems


def _settle_currency(values, problems, pay, money):
    """The currency next to the figure decides; the declared one only when the figure has none, or a bare "$"."""
    declared = currency(values.pop("salary_currency")) if "salary_currency" in values else ()
    if not pay:
        return
    said = next((m for m in money if m), ())
    if len({m for m in money if m}) > 1 or (len(said) > 1 and "USD" not in said):
        why = "the posting names more than one currency next to the pay"
    elif said and declared and not set(said) & set(declared):
        why = f"the posting pays in {said[0]}, and the reading says {declared[0]}"
    elif not said and "salary_currency" in problems:
        why = f"its currency is not clear: {problems['salary_currency']}"
    else:
        code = (declared if declared and len(declared) == 1 else said or declared)[:1]
        if code:
            values["salary_currency"] = code[0]
        return
    for name in pay:
        values.pop(name, None)
        problems[name] = why
