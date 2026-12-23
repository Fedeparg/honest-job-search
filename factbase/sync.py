"""sync, review, accept: candidate facts from your public GitHub.

Nothing here writes to facts.jsonl except `accept`, and only for the ids you
name. `sync` writes candidates to facts/inbox/<date>.jsonl, each with its
source and a diff against the existing facts:
  new          no existing fact says anything close
  changed      an existing fact on the same entity is close but not the same
  contradicts  an existing fact on the same entity gives a different number
               for the same unit (the lint quantity check)
Candidates that an existing fact already states are counted and dropped.

GitHub access is read-only: every call is `gh api -X GET` on public data
(your public repos, their READMEs, search with is:public). Nothing
posts, comments or writes to GitHub.
"""

import base64
import datetime as dt
import json
import os
import re
import subprocess
from pathlib import Path

from . import FACTS, INBOX, STORIES, store
from .lint import quantities
from .retrieval import tokenize

STATE = INBOX / ".sync_state.json"


# ---------------------------------------------------------------- helpers
def gh_get(path, params=None, runner=subprocess.run):
    """GET from the GitHub API through gh. Always -X GET: gh switches to POST
    as soon as a field is passed, and this tool never writes."""
    cmd = ["gh", "api", "-X", "GET", path]
    for k, v in (params or {}).items():
        cmd += ["-f", f"{k}={v}"]
    out = runner(cmd, capture_output=True, text=True, check=True)
    return json.loads(out.stdout)


def today():
    return dt.date.today().isoformat()


def load_state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save_state(state):
    INBOX.mkdir(parents=True, exist_ok=True)
    STATE.write_text(json.dumps(state, indent=1))


def github_user():
    """The GitHub login in core.json, checked because it goes into API paths."""
    user = store.load_core().get("github_user") or ""
    if not re.fullmatch(r"[A-Za-z0-9-]{1,39}", user):
        raise SystemExit("set github_user in facts/core.json first")
    return user


def slug(s, n=40):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")[:n].strip("-")


def infer_context(entities):
    """The one context the entities name, or None (you name it at accept)."""
    ctxs = set()
    for c in store.load_contexts():
        if {c["id"], *map(slug, c.get("repos", []))} & set(entities):
            ctxs.add(c["id"])
    return ctxs.pop() if len(ctxs) == 1 else None


def candidate(id, claim, source, entities, tags, detail=None, context=None):
    d = {"id": "cand-" + id, "context": context or infer_context(entities), "claim": claim,
         "source": source, "date": today(),
         "verified": False, "tags": tags, "entities": entities, "do_not_say": []}
    if detail:
        d["detail"] = detail
    return d


# ---------------------------------------------------------------- diff
def _sim(a, b):
    ta, tb = set(tokenize(a)), set(tokenize(b))
    return len(ta & tb) / len(ta | tb) if ta and tb else 0.0


def classify(cand, facts):
    """Return (kind, [matching fact ids]) or ('known', ids) to drop."""
    same = [d for d in facts if set(d["entities"]) & set(cand["entities"])] or facts
    cq = quantities(cand["claim"] + " " + cand.get("detail", ""))
    known = {}  # unit -> {value: [fact ids]} over the facts on the same entities
    for d in same:
        for unit, val, _ in quantities(d["claim"] + " " + d.get("detail", "")):
            known.setdefault(unit, {}).setdefault(val, []).append(d["id"])
    contra = []
    for unit, val, raw in cq:
        if raw.lower().startswith("one ") or 1900 <= val <= 2100:
            continue  # "one driver" is rarely a count; years are dates, not quantities
        # a contradiction: the unit is known, and this value is not one of its values
        if unit in known and val not in known[unit]:
            contra += [i for ids in known[unit].values() for i in ids]
    if contra:
        return "contradicts", sorted(set(contra))
    scored = sorted(((_sim(cand["claim"], d["claim"]), d["id"]) for d in same), reverse=True)
    if scored and scored[0][0] >= 0.6:
        return "known", [scored[0][1]]
    if scored and scored[0][0] >= 0.25:
        return "changed", [i for s, i in scored[:2] if s >= 0.25]
    return "new", []


def write_inbox(cands, origin, drop_similar=True):
    """Put candidates in today's inbox. What a sync finds again is dropped; what a person says is only
    dropped when the same sentence is already a fact."""
    facts = store.active(store.load_facts())
    kept, dropped = [], 0
    for c in cands:
        if "new-context" in c["tags"]:
            kind, ids = "new-context", []
        elif "new-repo" in c["tags"] or (c.get("context") and not any(d["context"] == c["context"] for d in facts)):
            kind, ids = "new", []  # nothing to compare with: other contexts' numbers are not contradictions
        else:
            kind, ids = classify(c, facts)
        if kind == "known" and not drop_similar and \
                not any(d["claim"].split() == c["claim"].split() for d in facts):
            kind = "changed"
        if kind == "known":
            dropped += 1
            continue
        c["candidate"] = {"origin": origin, "kind": kind, "matches": ids}
        kept.append(c)
    INBOX.mkdir(parents=True, exist_ok=True)
    path = INBOX / f"{today()}.jsonl"
    forget({c["id"] for c in kept})  # a corrected candidate replaces the one that was waiting
    existing = [d for p, d in load_inbox() if p == path]
    by_id = {d["id"]: d for d in existing}
    for c in kept:
        by_id[c["id"]] = c
    with open(path, "w", encoding="utf-8") as f:
        for d in by_id.values():
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    counts = {k: sum(1 for c in kept if c["candidate"]["kind"] == k)
              for k in ("new-context", "new", "changed", "contradicts")}
    return path, kept, dropped, counts


# ---------------------------------------------------------------- github

def readme_summary(md):
    """First prose paragraph and the lines with numbers, without markup."""
    text = re.sub(r"<br\s*/?>|</?(p|div|h\d|li|ul|ol|table|tr|td)\b[^>]*>", " ", md, flags=re.I)
    text = re.sub(r"<[^>]+>", "", text)  # inline tags (<b>, <code>) join their text
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    paras = [p.strip() for p in re.split(r"\n\s*\n", text) if p.strip()]
    prose = [p for p in paras if not p.startswith(("#", "|", ">", "```", "[!")) and len(p.split()) > 6]
    first = re.sub(r"\s+", " ", prose[0]).replace("**", "") if prose else ""
    numbered = []
    for ln in text.splitlines():
        ln = re.sub(r"[*`|]", " ", ln).strip()
        if quantities(ln) and len(ln.split()) > 3:
            numbered.append(re.sub(r"\s+", " ", ln))
    return first, numbered[:12]


# ---------------------------------------------------------------- new repos
REPOS_DIR = Path(os.environ.get("FACTBASE_REPOS_DIR", "~/code")).expanduser()
CLAUDE_TRAILER = re.compile(r"^co-authored-by:.*\bclaude\b", re.I | re.M)
MANIFESTS = {"Cargo.toml": "Rust", "package.json": "JavaScript/TypeScript", "pyproject.toml": "Python",
             "go.mod": "Go", "requirements.txt": "Python"}


def _git(args, cwd):
    out = subprocess.run(["git"] + args, cwd=cwd, capture_output=True, text=True, timeout=30)
    if out.returncode != 0:
        raise subprocess.CalledProcessError(out.returncode, args, out.stdout, out.stderr)
    return out.stdout


def local_clone(name, root=None):
    """A local clone of your repo under root (FACTBASE_REPOS_DIR, default ~/code), or None."""
    path, user = Path(root or REPOS_DIR) / name, github_user()
    if not (path / ".git").exists():
        return None
    try:
        url = _git(["remote", "get-url", "origin"], path).strip()
    except (subprocess.CalledProcessError, OSError):
        return None
    return path if re.search(rf"[:/]{re.escape(user)}/{re.escape(name)}(\.git)?$", url, re.I) else None


class RepoReader:
    """Read one repo's default branch: from a local clone when there is one
    (its origin/<branch> ref, so a checked-out feature branch does not
    count), else through the read-only API."""

    def __init__(self, name, branch, get, clone=None):
        self.name, self.branch, self.get, self.clone = name, branch, get, clone
        self.user = github_user()
        self.ref = None
        if clone:
            for ref in (f"origin/{branch}", branch, "HEAD"):
                try:
                    _git(["rev-parse", "--verify", "-q", ref], clone)
                    self.ref = ref
                    break
                except subprocess.CalledProcessError:
                    continue
        self.where = f"local clone {clone} at {self.ref}" if self.ref else "GitHub API"

    def file(self, path):
        if self.ref:
            try:
                return _git(["show", f"{self.ref}:{path}"], self.clone)
            except subprocess.CalledProcessError:
                return None
        try:
            d = self.get(f"repos/{self.user}/{self.name}/contents/{path}", {"ref": self.branch})
            return base64.b64decode(d.get("content", "")).decode("utf-8", "ignore")
        except Exception:
            return None

    def tree(self):
        if self.ref:
            return _git(["ls-tree", "-r", "--name-only", self.ref], self.clone).splitlines()
        d = self.get(f"repos/{self.user}/{self.name}/git/trees/{self.branch}", {"recursive": "1"})
        return [t["path"] for t in d.get("tree", [])]

    def commits(self):
        """[(date YYYY-MM-DD, is_merge, message, author)] on the default branch."""
        if self.ref:
            raw = _git(["log", self.ref, "--date=short", "--format=%ad%x00%P%x00%an%x00%B%x1e"], self.clone)
            out = []
            for rec in raw.split("\x1e"):
                rec = rec.strip("\n")
                if not rec:
                    continue
                date, parents, author, msg = rec.split("\x00", 3)
                out.append((date, len(parents.split()) > 1, msg, author))
            return out
        out, page = [], 1
        while True:
            items = self.get(f"repos/{self.user}/{self.name}/commits",
                             {"sha": self.branch, "per_page": "100", "page": str(page)})
            out += [(c["commit"]["author"]["date"][:10], len(c.get("parents", [])) > 1,
                     c["commit"]["message"], c["commit"]["author"]["name"]) for c in items]
            if len(items) < 100:
                return out
            page += 1

    def merged_prs(self):
        n, page = 0, 1
        while True:
            items = self.get(f"repos/{self.user}/{self.name}/pulls",
                             {"state": "closed", "per_page": "100", "page": str(page)})
            n += sum(1 for p in items if p.get("merged_at"))
            if len(items) < 100:
                return n
            page += 1


def _deps(manifest, text):
    """Runtime dependency names from a manifest (dev dependencies left out)."""
    if manifest == "Cargo.toml":
        m = re.search(r"^\[dependencies\]\s*$(.*?)(?=^\[|\Z)", text, re.M | re.S)
        return re.findall(r"^([A-Za-z0-9_-]+)\s*=", m.group(1), re.M) if m else []
    if manifest == "package.json":
        try:
            return sorted(json.loads(text).get("dependencies", {}))
        except ValueError:
            return []
    if manifest == "pyproject.toml":
        m = re.search(r"^dependencies\s*=\s*\[(.*?)\]", text, re.M | re.S)
        return [re.split(r"[<>=!~\[; ]", x)[0] for x in re.findall(r"[\"']([^\"']+)[\"']", m.group(1))] if m else []
    if manifest == "go.mod":
        return [l.split()[0].rsplit("/", 1)[-1] for l in re.findall(r"^\s+(\S+ v\S+)", text, re.M)]
    if manifest == "requirements.txt":
        return [re.split(r"[<>=!~\[; ]", l.strip())[0] for l in text.splitlines() if l.strip() and not l.startswith("#")]
    return []


def _period(first, last):
    f, l = dt.date.fromisoformat(first), dt.date.fromisoformat(last)
    fmt = lambda d: f"{d.day} {d:%b %Y}"
    return fmt(f) if f == l else f"{fmt(f)} - {fmt(l)}"


def new_repo_candidates(r, get, root=None):
    """For a public repo no context covers: a new-context candidate plus fact
    candidates read from the repo. Each part that cannot be read is skipped
    and named in the context candidate's detail."""
    name = r["name"]
    ctx = slug(name)
    url = r["html_url"]
    reader = RepoReader(name, r.get("default_branch") or "main", get, local_clone(name, root))
    src = f"{url} ({reader.where}, {today()})"
    cands, missed = [], []

    def add(key, claim, tags, detail=None, **structured):
        c = candidate(f"gh-new-{ctx}-{key}", claim, src, [ctx], ["github", "new-repo"] + tags,
                      detail=detail, context=ctx)
        c.update(structured)
        cands.append(c)

    try:
        commits = reader.commits()
    except Exception as e:
        commits, _ = [], missed.append(f"commits ({type(e).__name__})")
    if commits:
        dates = sorted(d for d, _, _, _ in commits)
        first, last = dates[0], dates[-1]
        own = [c for c in commits if not c[1]]
        claude = sum(1 for c in own if CLAUDE_TRAILER.search(c[2]))
        authors = sorted({c[3] for c in commits})
        add("dates", f"`{name}`'s first commit is from {first} and its last from {last} "
                     f"({len(commits)} commits on {reader.branch}).", ["dates"],
            subject=ctx, attribute="first commit", value=first, unit="date")
        add("claude-share", f"{claude} of the {len(own)} non-merge commits on `{name}`'s {reader.branch} carry "
                            f"a Claude co-author trailer.", ["claude-code", "authorship"],
            detail=f"Commit authors: {', '.join(authors)}.",
            subject=ctx, attribute="commits with a Claude co-author trailer", value=claude, unit="commits")
    else:
        first = last = None
        authors, own, claude = [], [], 0
        if not missed:
            missed.append("commits (none)")
    try:
        prs = reader.merged_prs()
        add("merged-prs", f"{prs} pull requests have been merged in `{name}` (as of {today()}).",
            ["pull-requests"], subject=ctx, attribute="merged pull requests", value=prs, unit="pull requests")
    except Exception as e:
        missed.append(f"merged pull requests ({type(e).__name__})")
    try:
        tree = reader.tree()
    except Exception as e:
        tree, _ = [], missed.append(f"file tree ({type(e).__name__})")
    stack = []
    for manifest, lang in MANIFESTS.items():
        if manifest in tree or (not tree and reader.file(manifest) is not None):
            text = reader.file(manifest) or ""
            deps = _deps(manifest, text)
            stack.append(f"{lang} ({manifest}" + (f": {', '.join(deps)}" if deps else "") + ")")
    extras = [label for label, hit in (
        ("a Dockerfile", any(p == "Dockerfile" or p.endswith("/Dockerfile") for p in tree)),
        ("GitHub Actions workflows", any(p.startswith(".github/workflows/") for p in tree)),
        ("tests", any(re.search(r"(^|/)(tests?|__tests__)/|_test\.|\.test\.|test_", p) for p in tree)))
        if hit]
    if stack:
        add("stack", f"`{name}` is built with {'; '.join(stack)}" +
            (f", with {', '.join(extras)}" if extras else "") + ".", ["stack"])
    else:
        missed.append("stack (no Cargo.toml, package.json, pyproject.toml, go.mod or requirements.txt)")
    role = "sole committer" if len(authors) == 1 else (f"{len(authors)} committers" if authors else "?")
    if claude:  # never hide how much Claude wrote
        role += f"; Claude is co-author of {claude} of {len(own)} non-merge commits"
    entry = {"id": ctx, "name": name + (f" ({r['description']})" if r.get("description") else ""),
             "kind": "project", "period": _period(first, last) if first else "?", "role": role,
             "source": src}
    c = candidate(f"ctx-{ctx}", f"New context `{ctx}` for the public repo `{name}`: kind {entry['kind']} (a guess: "
                  f"not a fork), period {entry['period']}, role {role}.", src, [ctx],
                  ["github", "new-context"], context=ctx,
                  detail="Accept this first; the repo's other candidates need the context. "
                         "Name and kind are guesses, check them." +
                         (f" Not read: {'; '.join(missed)}." if missed else ""))
    c["context_entry"] = entry
    return [c] + cands


def _has_context(name, entity):
    return name == github_user() or infer_context([entity]) is not None


def github_candidates(since, get=gh_get, repos_root=None):
    cands, user = [], github_user()
    repos = get(f"users/{user}/repos", {"type": "owner", "per_page": "100"})
    public = [r for r in repos if not r.get("private")]
    names = sorted(r["name"] for r in public)
    cands.append(candidate(f"gh-public-repos-{today()}",
                           f"Public GitHub repos (checked {today()}) are " + ", ".join(f"`{n}`" for n in names) + ".",
                           f"gh api users/{user}/repos, {today()}", ["github"], ["github", "links"]))
    new_ctx = {}
    for r in public:
        name = r["name"]
        ent = slug(name)
        if not r.get("fork") and not _has_context(name, ent):
            cands += new_repo_candidates(r, get, repos_root)
            new_ctx[name] = slug(name)
        desc = r.get("description") or ""
        lic = (r.get("license") or {}).get("spdx_id") or "no licence file"
        cands.append(candidate(f"gh-repo-{slug(name)}",
                               f"`{name}` is a public GitHub repo ({r.get('language') or 'no main language'}, {lic}): {desc}".rstrip(": "),
                               r["html_url"], [ent], ["github", "project"],
                               detail=f"Last push {r.get('pushed_at', '')[:10]}.", context=new_ctx.get(name)))
        try:
            rd = get(f"repos/{user}/{name}/readme")
            md = base64.b64decode(rd.get("content", "")).decode("utf-8", "ignore")
        except subprocess.CalledProcessError:
            continue
        first, numbered = readme_summary(md)
        if first:
            cands.append(candidate(f"gh-readme-{slug(name)}", f"The `{name}` README says: {first}",
                                   f"{r['html_url']}#readme ({today()})", [ent], ["github", "readme"],
                                   context=new_ctx.get(name)))
        for i, ln in enumerate(numbered):
            cands.append(candidate(f"gh-readme-{slug(name)}-n{i + 1}", f"The `{name}` README says: {ln}",
                                   f"{r['html_url']}#readme ({today()})", [ent], ["github", "readme", "numbers"],
                                   context=new_ctx.get(name)))
    public_urls = {r["url"] for r in public}
    prs = get("search/issues", {"q": f"author:{user} is:pr is:merged is:public merged:>={since}", "per_page": "100"})
    by_repo = {}
    for it in prs.get("items", []):
        if it["repository_url"] in public_urls:
            by_repo.setdefault(it["repository_url"].rsplit("/", 1)[1], []).append(it)
    for name, items in sorted(by_repo.items()):
        items.sort(key=lambda x: x["number"])
        ent = slug(name)
        cands.append(candidate(f"gh-prs-{slug(name)}-{today()}",
                               f"Merged {len(items)} pull requests in `{name}` since {since}.",
                               f"https://github.com/{user}/{name}/pulls?q=is:merged ({today()})", [ent], ["github", "pull-requests"],
                               detail="; ".join(f"#{i['number']} {i['title']}" for i in items),
                               context=new_ctx.get(name)))
    issues = get("search/issues", {"q": f"author:{user} is:issue is:public created:>={since}", "per_page": "100"})
    for it in issues.get("items", []):
        # is:public in the query keeps private repos out; issues opened in other
        # people's public repos (bug reports upstream) are kept on purpose
        name = it["repository_url"].split("/repos/", 1)[1]
        ent = slug(name.split("/")[1])
        cands.append(candidate(f"gh-issue-{slug(name)}-{it['number']}",
                               f"Opened issue {name}#{it['number']} ({it['state']}): {it['title']}",
                               it["html_url"], [ent], ["github", "issue"]))
    return cands


def sync_github(since=None, get=gh_get, repos_root=None):
    state = load_state()
    since = since or state.get("github") or (dt.date.today() - dt.timedelta(days=365)).isoformat()
    cands = github_candidates(since, get, repos_root)
    path, kept, dropped, counts = write_inbox(cands, "github")
    state["github"] = today()
    save_state(state)
    return path, (f"github since {since}: {len(cands)} candidates, {dropped} already known and dropped; "
                  f"kept {len(kept)} (new contexts {counts['new-context']}, new {counts['new']}, "
                  f"changed {counts['changed']}, contradicts {counts['contradicts']})")


# ---------------------------------------------------------------- propose
def propose(data):
    """Candidates from a conversation or a document: {"contexts": [...], "facts": [...]}.

    They wait in the inbox like any other; only `accept` moves them.
    """
    if not isinstance(data, dict) or not all(isinstance(data.get(k, []), list) and all(isinstance(x, dict) for x in data.get(k, []))
                                             for k in ("contexts", "facts")):
        raise SystemExit('not proposed: expected {"contexts": [{...}], "facts": [{...}]}')
    cands = []
    for c in data.get("contexts", []):
        errs = store.context_errors(c)
        if errs:
            raise SystemExit("not proposed: " + "; ".join(errs))
        d = candidate(f"ctx-{c['id']}", f"New context `{c['id']}`: {c['name']}, {c['period']}, {c['role']}.",
                      c["source"], [c["id"]], ["new-context"], context=c["id"])
        d["context_entry"] = c
        cands.append(d)
    known = {c["id"] for c in store.load_contexts()} | {c["id"] for c in data.get("contexts", [])}
    for f in data.get("facts", []):
        missing = [k for k in ("id", "context", "claim", "source") if not f.get(k)]
        if missing:
            raise SystemExit(f"not proposed: {f.get('id', '?')}: missing {', '.join(missing)}")
        extra = set(f) - (store.FACT_FIELDS - {"verified", "derive", "supersedes"})
        if extra:
            raise SystemExit(f"not proposed: {f['id']}: unknown fields {sorted(extra)}")
        errs = [e for e in store.validate([{**f, "verified": True, "date": today(), "tags": f.get("tags", []),
                                            "entities": f.get("entities", []), "do_not_say": f.get("do_not_say", [])}],
                                          [], [{"id": f["context"]}])]
        if errs:
            raise SystemExit("not proposed: " + "; ".join(errs))
        if f["context"] not in known:
            raise SystemExit(f"not proposed: {f['id']}: unknown context {f['context']!r}")
        d = candidate(f["id"], f["claim"], f["source"], f.get("entities") or [f["context"]], f.get("tags", []),
                      f.get("detail"), f["context"])
        d.update({k: f[k] for k in ("do_not_say", "subject", "attribute", "value", "unit") if k in f})
        cands.append(d)
    path, kept, dropped, counts = write_inbox(cands, "conversation", drop_similar=False)
    return path, (f"{len(kept)} candidates waiting for your yes, {dropped} already known; "
                  f"contradictions: {counts['contradicts']}"
                  + "".join(f"\n  {d['id']}: {d['claim']}" + (
                      f"\n      close to: {', '.join(d['candidate']['matches'])}" if d["candidate"]["matches"] else "") for d in kept))


# ---------------------------------------------------------------- review / accept
def load_inbox():
    out = []
    for p in sorted(INBOX.glob("*.jsonl")):
        for x in p.read_text(encoding="utf-8").splitlines():
            if x.strip():
                out.append((p, json.loads(x)))
    return out


def forget(ids):
    """Take candidates out of every inbox file."""
    items = load_inbox()
    for p in {p for p, d in items if d["id"] in ids}:
        p.write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for q, d in items if q == p and d["id"] not in ids),
                     encoding="utf-8")


def in_inbox(ids):
    """The candidates' full ids: `cand-<id>`, or the id they were proposed with."""
    waiting = {d["id"] for _, d in load_inbox()}
    ids = [i if i in waiting or f"cand-{i}" not in waiting else f"cand-{i}" for i in ids]
    missing = set(ids) - waiting - {"all"}
    if missing:
        raise SystemExit(f"not in the inbox: {' '.join(sorted(missing))}; waiting: {' '.join(sorted(waiting)) or 'nothing'}")
    return sorted(waiting) if ids == ["all"] else list(dict.fromkeys(ids))


def reject(ids):
    """The user does not want these as facts: they leave the inbox."""
    ids = in_inbox(ids)
    forget(set(ids))
    return ids


def review():
    items = load_inbox()
    if not items:
        return "Inbox empty."
    facts = {d["id"]: d for d in store.load_facts()}
    out = [f"{len(items)} candidates waiting. Accept with: python3 -m factbase accept <id> [<id>...] "
           f"(--supersedes <fact-id> to replace one fact, its never-say lines carry over; "
           f"--context <id> for items marked 'context: ?'). Accept runs the insert checks: exact duplicates "
           f"merge their source, contradictions and never-say phrases block, near-duplicates wait for "
           f"--allow-near. Nothing enters facts.jsonl otherwise. Labels here are lexical: a 'new' item may "
           f"restate an existing fact.", ""]
    for kind in ("new-context", "contradicts", "changed", "new"):
        group = [d for _, d in items if d["candidate"]["kind"] == kind]
        if not group:
            continue
        out.append(f"## {kind} ({len(group)})")
        for d in group:
            out.append(f"- {d['id']} [context: {d.get('context') or '?'}]: {d['claim']}")
            if d["candidate"].get("note"):
                out.append(f"    note: {d['candidate']['note']}")
            if d.get("context_entry"):
                out.append(f"    contexts.json entry: {json.dumps(d['context_entry'], ensure_ascii=False)}")
            if d.get("detail"):
                out.append(f"    detail: {d['detail'][:300]}")
            out.append(f"    source: {d['source']}")
            for m in d["candidate"]["matches"]:
                if m in facts:
                    out.append(f"    vs {m}: {facts[m]['claim']}")
        out.append("")
    return "\n".join(out)


def accept(ids, supersedes=None, facts_path=FACTS, context=None, allow_near=False,
           core=None, structured=None, stories_path=None, contexts_path=None):
    """Move the named candidates into facts.jsonl, through the insert checks.

    Per candidate the result is one of:
      added      new verified fact
      merged     exact duplicate (same subject/attribute/value): its source is
                 appended to the existing fact, no new fact
      blocked    contradiction or a do_not_say phrase in the claim
      needs-you near-duplicate in the same context (rerun with allow_near)
      no-context sync could not place it; pass context=
      added-context  a new-context candidate: its entry goes to contexts.json
    Nothing is overwritten. supersedes (one candidate at a time) names the
    fact it replaces; that fact stays in the file, never retrieved, its
    do_not_say lines carry over to the new fact, and stories that cited it
    cite the new fact. structured = {subject, attribute, value[, unit]} for
    one candidate: then the duplicate and contradiction checks run on it, and
    sync's lexical 'contradicts' mark no longer blocks on its own.
    Returns {candidate id: (result, fact id or None, findings)}.
    """
    from .checks import check_one
    core = store.load_core() if core is None else core
    items = load_inbox()
    want = in_inbox(ids)
    found = {d["id"]: (p, d) for p, d in items if d["id"] in want}
    if (supersedes or structured) and len(want) != 1:
        raise SystemExit("--supersedes and --subject/--attribute/--value take one candidate at a time")
    facts = store.load_facts(facts_path)
    by_id = {d["id"]: d for d in facts}
    if supersedes and supersedes not in by_id:
        raise SystemExit(f"--supersedes: no fact {supersedes}")
    ctx_ids = {c["id"] for c in store.load_contexts()}
    result, done = {}, set()
    contexts = None
    # new contexts first: the repo's other candidates in the same call need them
    for cid in sorted(want, key=lambda c: "context_entry" not in found[c][1]):
        p, d = found[cid]
        if "context_entry" not in d:
            continue
        entry = dict(d["context_entry"], source=d["context_entry"]["source"] + f"; accepted by you, {today()}")
        contexts = contexts if contexts is not None else store.load_contexts()
        errs = store.context_errors(entry)
        if any(c["id"] == entry["id"] for c in contexts):
            result[cid] = ("merged", entry["id"], [{"kind": "context", "msg": "context already exists"}])
        elif errs:
            result[cid] = ("blocked", None, [{"kind": "context", "msg": e} for e in errs])
            continue
        else:
            contexts.append(entry)
            ctx_ids.add(entry["id"])
            result[cid] = ("added-context", entry["id"], [])
        done.add(cid)
    for cid in want:
        if cid in result:
            continue
        p, d = found[cid]
        # derive specs run commands: they are written by hand, never taken from a candidate
        new = {k: v for k, v in d.items() if k not in ("candidate", "derive")}
        new["context"] = context or d.get("context")
        if not new["context"] or new["context"] not in ctx_ids:
            result[cid] = ("no-context", None, [{"kind": "context", "msg":
                           f"context {new['context']!r} unknown: pass --context, or add it to facts/contexts.json"}])
            continue
        new["id"] = cid[len("cand-"):] if cid.startswith("cand-") else cid
        if new["id"] in by_id:
            new["id"] += "-" + today().replace("-", "")
        new["verified"] = True
        new["source"] = f"{d['source']}; accepted by you, {today()}"
        if structured:
            new.update({k: v for k, v in structured.items() if v is not None})
        if supersedes:
            new["supersedes"] = supersedes
            old = by_id[supersedes]
            new["do_not_say"] = list(dict.fromkeys(new.get("do_not_say", []) + old["do_not_say"]))
            new["entities"] = list(dict.fromkeys(new["entities"] + old["entities"]))
        findings = check_one(new, facts, core)
        if d.get("candidate", {}).get("kind") == "contradicts" and not supersedes \
                and not structured and not any(f["kind"] == "contradiction" for f in findings):
            # sync saw a number the matched facts do not hold; without
            # structured fields that is the only contradiction signal
            findings.append({"kind": "contradiction", "ids": [new["id"]] + d["candidate"]["matches"],
                             "block": True, "msg": "sync marked this as contradicting "
                             f"{', '.join(d['candidate']['matches'])}: pass --supersedes <fact-id>, "
                             "or give its --subject/--attribute/--value so the real check decides"})
        dup = next((f for f in findings if f["kind"] == "duplicate"), None)
        if any(f["block"] for f in findings):
            result[cid] = ("blocked", None, [f for f in findings if f["block"]])
        elif dup:
            target = by_id[dup["ids"][1]]
            target["source"] += f"; also {d['source']} (merged {today()})"
            for k in ("do_not_say", "entities", "tags"):
                target[k] = list(dict.fromkeys(target.get(k, []) + new.get(k, [])))
            extra = [x for x in (new["claim"] if new["claim"] != target["claim"] else "", new.get("detail", ""))
                     if x and x not in target.get("detail", "")]
            if extra:
                target["detail"] = " ".join(filter(None, [target.get("detail", ""), *extra]))
            result[cid] = ("merged", target["id"], findings)
            done.add(cid)
        elif any(f["kind"] == "near-duplicate" for f in findings) and not allow_near:
            result[cid] = ("needs-you", None, findings)
        else:
            facts.append(new)
            by_id[new["id"]] = new
            result[cid] = ("added", new["id"], findings)
            done.add(cid)
    stories = store.load_stories(stories_path) if stories_path else store.load_stories()
    stories_changed = False
    if done and supersedes:
        new_id = next((r[1] for r in result.values() if r[0] == "added"), None)
        for st in stories:
            if new_id and supersedes in st["fact_ids"]:
                st["fact_ids"] = [new_id if f == supersedes else f for f in st["fact_ids"]]
                stories_changed = True
    if done:
        errs = store.validate(facts, stories, contexts)
        if errs:
            raise SystemExit("not accepted, schema errors: " + "; ".join(errs))
        if contexts is not None:
            store.save_contexts(contexts, contexts_path)
        store.save_facts(facts, facts_path)
        if stories_changed:
            store.save_stories(stories, stories_path or STORIES)
        forget(done)
    return result
