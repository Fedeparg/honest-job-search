import datetime
import unittest

from jobsearch.posting import InputError
from jobsearch.salary import salary_ask
from jobsearch.score import score, tier
from tests.base import POSTINGS, Home

CFG = {"currency": "EUR", "ask": {"map": {"Lisbon": 44000}, "default": 39000}, "floor": 34000, "contractor_factor": 1.5}


class Salary(unittest.TestCase):
    def ask(self, *a, **k):
        return salary_ask(CFG, *a, **k)["ask"]

    def test_figures(self):
        self.assertEqual(self.ask("lisbon"), 44000)
        self.assertEqual(self.ask("Porto"), 39000)
        self.assertEqual(self.ask(band_min=36000, band_max=41000), 39000)
        self.assertEqual(self.ask(band_min=40000, band_max=50000), 45000)
        self.assertEqual(self.ask(band_max=36000), 36000)
        self.assertIsNone(self.ask(band_max=30000))
        self.assertIsNone(self.ask(currency="USD"))
        self.assertEqual(self.ask(contractor=True), 58500)
        self.assertRaises(InputError, self.ask, band_min=30000)


class Score(unittest.TestCase):
    def test_preferences_never_decide_the_shortlist(self):
        r = score({"skills": 20, "experience": 30, "ways_of_working": 100, "career": 100})
        self.assertFalse(r["shortlist"])
        r = score({"skills": 80, "experience": 60, "ways_of_working": 0, "career": 0})
        self.assertTrue(r["shortlist"])
        self.assertRaises(InputError, score, {"skills": 101, "experience": 1, "ways_of_working": 1, "career": 1})

    def test_tier(self):
        self.assertEqual(tier({"status": "ready"})[0], "auto")
        self.assertEqual(tier({"status": "ready", "cover_letter_field": {"presence": "required"}})[0], "review")
        self.assertEqual(tier({"status": "ready", "open_questions": [{"label": "Why us?"}]})[0], "review")
        self.assertEqual(tier({"status": "blocked", "blocker": "account"}), ("yours", "account"))
        self.assertEqual(tier({"status": "mismatch"})[0], "review")
        self.assertEqual(tier({"status": "ready", "fields": [{"label": "Notice period", "source": ""}]})[0], "review")
        self.assertRaises(InputError, tier, {})
        self.assertEqual(tier({"status": "ready", "captcha": True, "open_questions": [1]})[0], "yours")


class Tracker(Home):
    def test_change_touches_one_line(self):
        p = self.home / "tracker.csv"
        with p.open("a") as f:
            f.write('2026-01-10,"Odd, Inc",,Analyst,,,to_apply,,,"quoted ""note""",,,\n')
        before = p.read_text().splitlines()
        self.run_cli("jobsearch", "track", "set", 2, "--status", "rejected 2026-01-20")
        after = p.read_text().splitlines()
        self.assertEqual(before[2], after[2])
        self.assertIn("rejected 2026-01-20", after[1])
        self.run_cli("jobsearch", "track", "set", "--by-company", "Odd, Inc", "--append-notes", "called")
        self.assertIn('called', p.read_text())
        self.run_cli("jobsearch", "track", "validate")

    def test_refuses(self):
        self.run_cli("jobsearch", "track", "set", 2, "--status", "maybe", code=2)
        self.run_cli("jobsearch", "track", "add", "--date", "2026-01-01", "--company", "Copperline Freight",
                     "--role", "Data Scientist", "--status", "to_apply", code=2)
        self.assertIn("git init", self.run_cli("jobsearch", "track", "set", 2, "--notes", "x", "--commit", "m", code=2))

    def test_creates_the_file(self):
        (self.home / "tracker.csv").unlink()
        self.run_cli("jobsearch", "track", "add", "--date", "2026-01-01", "--company", "A", "--role", "B",
                     "--status", "to_apply")
        self.assertIn("A / B", self.run_cli("jobsearch", "track", "list"))


class Seen(Home):
    def test_flow(self):
        hits = '{"results": [{"url": "https://x.example/1?utm_source=a", "title": "T", "company": "C"},' \
               '{"url": "https://x.example/2", "title": "data scientist", "company": "Copperline  Freight"}]}'
        out = self.json_cli("jobsearch", "seen", stdin=hits)
        self.assertEqual([len(out[k]) for k in ("new", "seen", "in_tracker")], [1, 0, 1])
        self.run_cli("jobsearch", "seen", "--mark", '[{"url": "https://x.example/1", "status": "reject", "why": "max-years"}]')
        out = self.json_cli("jobsearch", "seen", stdin="https://x.example/1\nhttps://x.example/3\n")
        self.assertEqual([len(out["new"]), len(out["seen"])], [1, 1])

    def test_company(self):
        out = self.json_cli("jobsearch", "seen", "--company", "Copperline Freight S.L.", "Copper")
        self.assertTrue(out["Copperline Freight S.L."]["open"])
        self.assertFalse(out["Copper"]["open"])

    def test_stale(self):
        from jobsearch import seen
        self.addCleanup(setattr, seen, "home", seen.home)
        seen.home = lambda: self.home
        self.assertEqual(seen.stale(45, datetime.date(2026, 2, 1)), [])
        self.assertEqual(len(seen.stale(45, datetime.date(2026, 3, 1))), 1)


class Guard(Home):
    def test_hidden_instructions(self):
        html = (POSTINGS / "quillfeather-labs--data-scientist.html").read_text()
        out = self.run_cli("jobsearch", "guard", "--html", stdin=html)
        self.assertIn("1 instruction-like line", out.splitlines()[0])
        self.assertNotIn("90,000", out.split("--- text ---")[1])

    def test_ordinary_posting_is_clean(self):
        for text in ("We need someone who does not ignore the details.", "AI Engineer. Python, 2 years."):
            self.run_cli("jobsearch", "guard", "--text", stdin=text)
        self.assertIn("clean", self.run_cli("jobsearch", "guard", "--text", stdin="AI Engineer. Python, 2 years."))
        self.run_cli("jobsearch", "guard", "--text", stdin="", code=1)


if __name__ == "__main__":
    unittest.main()
