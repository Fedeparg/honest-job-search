"""query: the facts and stories that best match a posting or a question.

BM25 (Okapi, k1=1.5, b=0.75) over one document per fact (claim, detail,
tags, entities, do_not_say) and one per story (title, thread, use_for and its
facts' claims). Query terms are weighted down when most job postings contain
them, and the fact score is mixed with the best matching story and a
curation prior (see Retriever).

Every result carries the do_not_say lines of every entity it touches, and
core.json is always returned whole: the honesty rules travel with the facts.
"""

import math
import re
import unicodedata
from collections import Counter

from . import store

STOP = set("""
a an and are as at be been but by can could did do does for from had has have he her his
i if in into is it its me my no not of on or our she so than that the their them then there
these they this those to too us was we were what when where which who whom why will with would
you your yours about after again all also am any because before being below between both
during each few further here how just more most other out over own same should some such
through under until up very while within without per via etc e.g eg ie
we're you'll you're it's role team work working job candidate company years year experience
de la el en y a los las del que con para por un una se su al es lo como o más mas sus le ya
nuestro nuestra nuestros tu tus te nos os ser estar será este esta estos estas
""".split())

# Posting words in other languages mapped to the English terms facts are usually
# written in. A small general list: add the words of your own trade here.
GLOSSARY = {
    "datos": "data", "análisis": "analysis", "modelo": "model", "modelos": "models", "informes": "reports",
    "ingeniero": "engineer", "ingeniería": "engineering", "desarrollo": "development", "desarrollador": "developer",
    "pruebas": "tests", "producción": "production", "seguridad": "security", "nube": "cloud",
    "ventas": "sales", "clientes": "customers", "proveedores": "suppliers", "presupuesto": "budget",
    "contabilidad": "accounting", "logística": "logistics", "previsión": "forecast", "almacén": "warehouse",
    "diseño": "design", "equipo": "team", "usuarios": "users", "formación": "training", "pacientes": "patients",
    "dados": "data", "análise": "analysis", "vendas": "sales", "desenvolvimento": "development",
    "daten": "data", "entwicklung": "development", "vertrieb": "sales", "kunden": "customers", "lernen": "learning",
    "données": "data", "développement": "development", "ventes": "sales", "clientèle": "customers",
}


def _fold(s):
    return unicodedata.normalize("NFC", s.lower())


def _stem(t):
    for suf in ("ings", "ing", "ies", "ed", "es", "s"):
        if len(t) > len(suf) + 3 and t.endswith(suf):
            if suf == "ies":
                return t[:-3] + "y"
            return t[: -len(suf)]
    return t


TOKEN_RE = re.compile(r"[a-z0-9áéíóúñüäöß+#]+(?:[.-][a-z0-9áéíóúñü]+)*")


def tokenize(text, glossary=True):
    out = []
    for raw in TOKEN_RE.findall(_fold(text)):
        parts = [raw] + (raw.replace(".", "-").split("-") if "-" in raw or "." in raw else [])
        for t in parts:
            if not t or t in STOP or (len(t) < 2 and t not in ("c",)):
                continue
            if glossary and t in GLOSSARY:
                for g in GLOSSARY[t].split():
                    out.append(_stem(g))
                continue
            out.append(_stem(t))
    return out


class BM25:
    def __init__(self, docs, k1=1.5, b=0.75):
        self.k1, self.b = k1, b
        self.tfs = [Counter(d) for d in docs]
        self.lens = [len(d) for d in docs]
        self.avg = sum(self.lens) / max(1, len(docs))
        df = Counter(t for tf in self.tfs for t in tf)
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def scores(self, query_tokens, weights=None):
        q = set(query_tokens)
        out = []
        for tf, ln in zip(self.tfs, self.lens):
            s = 0.0
            norm = self.k1 * (1 - self.b + self.b * ln / self.avg)
            for t in q:
                f = tf.get(t)
                if f:
                    w = 1.0 if weights is None else weights.get(t, 1.0)
                    s += w * self.idf[t] * f * (self.k1 + 1) / (f + norm)
            out.append(s)
        return out


def fact_doc(d):
    ents = " ".join(e.replace("-", " ") for e in d["entities"])
    return " ".join([d["claim"], d.get("detail", ""), " ".join(d["tags"]), ents,
                     " ".join(d["do_not_say"])])


def story_doc(s, facts_by_id=None):
    claims = " ".join(facts_by_id[f]["claim"] for f in s["fact_ids"] if f in facts_by_id) if facts_by_id else ""
    return " ".join([s["title"], s["thread"], s.get("use_for", ""), claims])


FRONT_MATTER = re.compile(r"\A---\n.*?\n---\s*", re.S)


def posting_weights(root=None):
    """Weight in [0, 1] per term: low for words found in most job postings
    (remote, team, location, apply...), so posting boilerplate cannot pick a
    fact. Computed from the postings you have kept."""
    from jobsearch import home
    paths = list((root or home()).glob("companies/*/posting_*.md"))
    if not paths:
        return {}
    df = Counter()
    for p in paths:
        df.update(set(tokenize(FRONT_MATTER.sub("", p.read_text(encoding="utf-8", errors="ignore")))))
    n = len(paths)
    return {t: max(0.0, math.log((n + 1) / (c + 0.5)) / math.log(n + 1)) for t, c in df.items()}


# Score of a fact = BM25/max + STORY_W * (best matching story holding the fact)/max
#                 + PRIOR_W * (number of stories the fact belongs to)/max.
# The prior is your own curation in stories.json: the facts your stories lean
# on rank high even when the posting shares no word with them.
STORY_W = 0.5
PRIOR_W = 1.0


class Retriever:
    def __init__(self, facts, stories, core, weights=None, contexts=None):
        self.facts = store.active(facts)
        self.stories = stories
        self.core = core
        self.contexts = {c["id"]: c for c in (contexts or [])}
        self.ids = [d["id"] for d in self.facts]
        by_id = {d["id"]: d for d in self.facts}
        self.fact_bm25 = BM25([tokenize(fact_doc(d)) for d in self.facts])
        self.story_bm25 = BM25([tokenize(story_doc(s, by_id)) for s in self.stories])
        self.weights = posting_weights() if weights is None else weights
        cnt = Counter(f for s in self.stories for f in s["fact_ids"])
        top = max(cnt.values()) if cnt else 1
        self.prior = [cnt.get(i, 0) / top for i in self.ids]

    @classmethod
    def from_files(cls, **kw):
        return cls(store.load_facts(), store.load_stories(), store.load_core(),
                   contexts=store.load_contexts(), **kw)

    def _q(self, text):
        return tokenize(FRONT_MATTER.sub("", text))

    def rank_stories(self, text):
        sc = self.story_bm25.scores(self._q(text), self.weights)
        return sorted(range(len(sc)), key=lambda i: -sc[i]), sc

    def rank_facts(self, text):
        bm = self.fact_bm25.scores(self._q(text), self.weights)
        _, ss = self.rank_stories(text)
        mx, smx = (max(bm, default=0) or 1.0), (max(ss, default=0) or 1.0)
        best = {}
        for si, s in enumerate(self.stories):
            for f in s["fact_ids"]:
                best[f] = max(best.get(f, 0.0), ss[si] / smx)
        sc = [bm[i] / mx + STORY_W * best.get(fid, 0.0) + PRIOR_W * self.prior[i]
              for i, fid in enumerate(self.ids)]
        return sorted(range(len(sc)), key=lambda i: -sc[i]), sc

    def query(self, text, k=12, n_stories=3):
        """Top-k facts, grouped by context (contexts in order of their best fact),
        the top stories, core, and the do_not_say of every context returned."""
        order, sc = self.rank_facts(text)
        sorder, ssc = self.rank_stories(text)
        groups = {}
        for rank, i in enumerate(order[:k]):
            d = self.facts[i]
            groups.setdefault(d["context"], []).append(dict(d, rank=rank + 1))
        ctx_out = []
        for cid, fs in groups.items():
            c = self.contexts.get(cid, {"id": cid})
            ctx_out.append(dict(c, facts=fs))
        stories = [dict(self.stories[i], score=round(ssc[i], 3)) for i in sorder[:n_stories] if ssc[i] > 0]
        guard = {}
        for d in self.facts:
            if d["context"] in groups:
                for p in d["do_not_say"]:
                    guard.setdefault(p, d["id"])
        for p in store.core_do_not_say(self.core):
            guard.setdefault(p, "core")
        return {"core": self.core, "stories": stories, "contexts": ctx_out,
                "do_not_say": [{"phrase": p, "from": fid} for p, fid in guard.items()]}


def render(res, with_core=True):
    out = []
    if with_core:
        out.append("# CORE (always applies)")
        for sec, rid, text in store.core_rules(res["core"]):
            out.append(f"- [core:{rid}] {text}")
        out.append("")
    out.append("# STORIES (each stays inside its context)")
    for s in res["stories"]:
        out.append(f"- {s['id']} [{s['context']}]: {s['title']}. {s['thread']}  facts: {', '.join(s['fact_ids'])}")
    out.append("")
    out.append("# FACTS BY CONTEXT (cite as [fact-id]; one sentence, one context)")
    for c in res["contexts"]:
        head = c.get("name", c["id"])
        meta = ", ".join(x for x in (c.get("period"), c.get("role")) if x)
        out.append(f"## {c['id']}: {head}" + (f" ({meta})" if meta else ""))
        for d in c["facts"]:
            line = f"- [{d['id']}] {d['claim']}"
            if d.get("detail"):
                line += f"  (detail: {d['detail']})"
            line += f"  (source: {d['source']})"
            out.append(line)
        out.append("")
    out.append("# NEVER SAY")
    for g in res["do_not_say"]:
        out.append(f"- {g['phrase']}  ({g['from']})")
    return "\n".join(out)
