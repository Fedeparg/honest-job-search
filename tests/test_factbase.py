import json
import unittest

from factbase.verify import strip, verify
from tests.base import ROOT, Home

DEMO = ROOT / "examples" / "demo" / "facts"
FACTS = [json.loads(x) for x in (DEMO / "facts.jsonl").read_text().splitlines()]
CORE = json.loads((DEMO / "core.json").read_text())
CONTEXTS = json.loads((DEMO / "contexts.json").read_text())


class Verify(unittest.TestCase):
    def check(self, text):
        return verify(text, FACTS, CORE, CONTEXTS)

    def why(self, text):
        return " ".join(self.check(text)[0]["reasons"])

    def test_supported(self):
        for s in ("The forecast covered fourteen depots [harbourline-depots].",
                  "At Harbourline Logistics the error went from 21% to 12% [harbourline-error].",
                  "I live in Lisbon [core:location].", "Happy to talk whenever suits you [cta]."):
            self.assertEqual(self.why(s), "", s)

    def test_not_supported(self):
        for s, reason in (("I enjoy hard problems.", "(a)"),
                          ("The forecast covered 15 depots [harbourline-depots].", "15"),
                          ("I built it with Spark [harbourline-stack].", "Spark"),
                          ("Harbourline's planners used tram-times [harbourline-forecast][tram-times-what].", "(b)"),
                          ("I led the team [harbourline-team].", "(d)"),
                          ("I am an expert in Python [harbourline-stack].", "(d)"),
                          ("I built this [no-such-fact].", "unknown")):
            self.assertIn(reason, self.why(s), s)

    def test_wrong_figure_quoted_in_a_detail_does_not_count(self):
        self.assertIn("40", self.why("It ran in 40 places [harbourline-depots]."))

    def test_superseded_fact_cannot_be_cited(self):
        facts = FACTS + [dict(FACTS[1], id="depots-new", claim="The forecast covered 16 depots.", value=16,
                              supersedes="harbourline-depots")]
        rows = verify("It covered 14 depots [harbourline-depots].", facts, CORE, CONTEXTS)
        self.assertFalse(rows[0]["ok"])

    def test_numbers_in_words(self):
        self.assertIn("forty", self.why("It ran in forty depots [harbourline-depots]."))
        self.assertIn("25", self.why("It ran in twenty-five depots [harbourline-depots]."))

    def test_strip(self):
        self.assertEqual(strip("One [a]. Two [b, c]."), "One. Two.")


class Flow(Home):
    def test_wrong_shape_names_the_file_and_the_section(self):
        for name, data, part in (("core.json", {**CORE, "identity": {"name": "Robin"}}, "identity must be a list"),
                                 ("stories.json", [{"id": "s", "context": "c", "title": "t", "thread": "x", "fact_ids": [],
                                                    "use_for": ["a"]}], "use_for must be text")):
            p = self.home / "facts" / name
            good = p.read_text()
            p.write_text(json.dumps(data))
            for cmd in (("validate",), ("query", "x")):
                out = self.run_cli("factbase", *cmd, code=2)
                self.assertIn(part, out)
                self.assertIn(name, out)
            p.write_text(good)

    def test_accept_takes_the_id_it_was_proposed_with(self):
        fact = {"id": "harbourline-manual", "context": "harbourline", "claim": "Wrote the manual the night shift used.",
                "source": "you, 2026-01-01"}
        self.assertIn("cand-harbourline-manual", self.propose(fact))
        self.assertIn("added -> harbourline-manual", self.run_cli("factbase", "accept", "harbourline-manual"))

    def propose(self, *facts, contexts=(), code=0):
        return self.run_cli("factbase", "propose", "-", code=code,
                            stdin=json.dumps({"contexts": list(contexts), "facts": list(facts)}))

    def test_new_profile(self):
        import shutil
        shutil.rmtree(self.home / "facts")
        self.assertIn("init", self.run_cli("factbase", "validate", code=2))
        self.run_cli("factbase", "init")
        ctx = {"id": "acme", "name": "Acme", "kind": "job", "period": "2024", "role": "Analyst", "source": "cv.pdf"}
        fact = {"id": "acme-report", "context": "acme", "claim": "Built a weekly report.", "source": "you, 2026-01-01"}
        self.propose(fact, contexts=[ctx])
        self.assertEqual((self.home / "facts/facts.jsonl").read_text(), "")
        self.assertIn("Built a weekly report", self.run_cli("factbase", "review"))
        self.run_cli("factbase", "accept", "all")
        self.assertIn("errors=0", self.run_cli("factbase", "validate"))
        self.assertIn("findings=0", self.run_cli("factbase", "lint"))
        self.run_cli("factbase", "verify", "-", stdin="I built a weekly report [acme-report].")

    def test_contradiction_is_blocked_until_superseded(self):
        f = {"id": "depots-now", "context": "harbourline", "claim": "The forecast covered 16 depots.", "source": "cv.pdf",
             "subject": "harbourline-forecast", "attribute": "depots", "value": 16}
        self.propose(f)
        self.assertIn("blocked", self.run_cli("factbase", "accept", "cand-depots-now", code=1))
        self.run_cli("factbase", "accept", "cand-depots-now", "--supersedes", "harbourline-depots")
        out = self.run_cli("factbase", "query", "forecast", "--no-core")
        self.assertIn("16 depots", out)
        self.assertNotIn("14 depots", out)
        self.assertIn("40 depots", out)  # its banned phrase is inherited

    def test_banned_claim_is_blocked(self):
        self.propose({"id": "lead", "context": "harbourline", "claim": "She led the team of planners.", "source": "cv.pdf"})
        self.assertIn("never-say", self.run_cli("factbase", "accept", "cand-lead", code=1))

    def test_bad_proposals(self):
        self.propose({"id": "x", "context": "nowhere", "claim": "c", "source": "s"}, code=1)
        self.propose({"id": "x", "context": "harbourline", "claim": "c"}, code=1)
        self.propose({"id": "x", "context": "harbourline", "claim": "c", "source": "s", "derive": {}}, code=1)

    def test_strip_refuses_a_failing_draft(self):
        out = self.run_cli("factbase", "verify", "--strip", self.home / "letter_draft.txt", code=1)
        self.assertNotIn("Dear", out)
        self.assertIn("Dear", self.run_cli("factbase", "verify", "--strip", self.home / "letter_fixed.txt"))

    def test_query_finds_the_story(self):
        out = self.json_cli("factbase", "query", "our planners do not trust the forecast on holidays", "--json")
        self.assertEqual(out["stories"][0]["id"], "story-holidays")

    def test_derive(self):
        repo = self.home / "repo"
        repo.mkdir()
        (repo / "a.txt").write_text("item\nitem\nitem\n")
        p = self.home / "facts/facts.jsonl"
        fact = {"id": "items", "context": "tram-times", "claim": "It has 2 items.", "source": "repo", "date": "2026-01-01",
                "verified": True, "tags": [], "entities": ["tram-times"], "do_not_say": [], "subject": "app",
                "attribute": "items", "value": 2,
                "derive": {"repo": str(repo), "kind": "count_regex", "file": "a.txt", "pattern": "^item"}}
        with p.open("a") as f:
            f.write(json.dumps(fact) + "\n")
        self.assertIn("mismatch", self.run_cli("factbase", "derive", code=1))
        self.run_cli("factbase", "derive", "--write")
        self.assertIn("It has 3 items.", p.read_text())


class GitHubSync(Home):
    def test_candidates_from_a_public_repo(self):
        import base64
        from unittest import mock
        from factbase import store, sync
        core = dict(CORE, github_user="robin-example")

        def get(path, params=None):
            if path.endswith("/repos"):
                return [{"name": "paper-boats", "private": False, "fork": False, "default_branch": "main", "url": "u",
                         "html_url": "https://github.com/robin-example/paper-boats", "description": "Folds boats"}]
            if path.endswith("/readme"):
                return {"content": base64.b64encode(b"A tool that folds paper boats from any page.").decode()}
            if path.endswith("/commits"):
                return [{"commit": {"author": {"date": "2025-05-01T00:00:00Z", "name": "Robin"},
                                    "message": "x\n\nCo-Authored-By: Claude <c@example.com>"}, "parents": []}]
            if path.endswith("/pulls"):
                return []
            if "/git/trees/" in path:
                return {"tree": [{"path": "go.mod"}]}
            if "/contents/" in path:
                return {"content": ""}
            return {"items": []}

        with mock.patch.object(store, "load_core", lambda *a: core), \
                mock.patch.object(store, "load_contexts", lambda *a: CONTEXTS):
            cands = sync.github_candidates("2025-01-01", get, self.home)
        claims = " ".join(c["claim"] for c in cands)
        self.assertIn("New context `paper-boats`", claims)
        self.assertIn("1 of the 1 non-merge commits", claims)
        self.assertTrue(all(not c["verified"] for c in cands))


if __name__ == "__main__":
    unittest.main()
