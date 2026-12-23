import json
import unittest

from jobsearch.posting import InputError, check_reading, numbers_in, written_in
from jobsearch.rules import EMPTY, met, rule_errors, say, validate
from jobsearch.screen import screen, url_key
from tests.base import POSTINGS, ROOT, Home


def rule(**k):
    r = {"id": "max-years", "field": "years_required", "op": "at_most", "value": 4, "otherwise": "reject",
         "because": "five is too many", "examples": {"passes": 4, "fails": 5}}
    return {**r, **k}


def config(*rules, **k):
    return {**EMPTY, "rules": list(rules), **k}


class Reading(unittest.TestCase):
    TEXT = "We ask for three years of experience. Pay: 45.000 - 52k EUR.\nDeutsch C1 \u201cfließend\u201d."

    def read(self, **k):
        return check_reading(k, self.TEXT)

    def test_backed(self):
        values, problems = self.read(years_required={"value": 3, "quote": "three years of  experience"},
                                     salary_min={"value": 45000, "quote": "Pay: 45.000 - 52k EUR"},
                                     salary_max={"value": 52000, "quote": "Pay: 45.000 - 52k EUR"},
                                     languages_required={"value": ["German"], "quote": 'Deutsch C1 "fließend"'})
        self.assertEqual(problems, {})
        self.assertEqual(values["salary_max"], 52000)

    def test_invented_quote(self):
        values, problems = self.read(years_required={"value": 5, "quote": "five years of experience"})
        self.assertEqual(values, {})
        self.assertIn("not in the posting", problems["years_required"])

    def test_real_quote_wrong_value(self):
        for name, value, quote in (("years_required", 5, "three years of experience"),
                                   ("languages_required", ["German", "French"], "Deutsch C1")):
            values, problems = self.read(**{name: {"value": value, "quote": quote}})
            self.assertEqual(values, {}, name)
            self.assertIn(name, problems)

    def test_no_quote(self):
        for q in (None, "", [], "  "):
            _, problems = self.read(years_required={"value": 3, "quote": q})
            self.assertIn("years_required", problems, q)

    def test_periods(self):
        v, _ = check_reading({"salary_max": {"value": 4000, "period": "month", "quote": "4,000 a month"}}, "4,000 a month")
        self.assertEqual(v["salary_max"], 48000)

    def test_bad_types_are_errors(self):
        for name, value in (("years_required", "3"), ("closed", "yes"), ("work_mode", "office"), ("countries", "Spain"),
                            ("shoe_size", 42)):
            with self.assertRaises(InputError, msg=name):
                self.read(**{name: {"value": value, "quote": "three years"}})

    def test_numbers(self):
        for text, want in (("50-60k", {50000, 60000}), ("60 000", {60000}), ("1.200,50", None), ("2.5 years", {2.5}),
                           ("C1", set()), ("doce", set()), ("siete años", {7})):
            if want is not None:
                self.assertTrue(want <= numbers_in(text), text)
        self.assertNotIn(1.0, numbers_in("C1"))
        self.assertNotIn(5.0, numbers_in("2.5 years"))


    def test_language_in_its_own_words(self):
        for lang, quote, ok in (("Dutch", "Goede beheersing van de Nederlandse taal is vereist", True),
                                ("Dutch", "Nederlandstalig", True), ("German", "sehr gute Deutschkenntnisse", True),
                                ("German", "Standort: Deutschland", False), ("Spanish", "lengua española", True),
                                ("Portuguese", "Fluent English", False), ("Finnish", "Finnish at C1", True)):
            _, problems = check_reading({"languages_required": {"value": [lang], "quote": quote}}, quote)
            self.assertEqual(not problems, ok, quote)

    def test_a_question_that_was_not_read_is_not_an_answer(self):
        q = {"nights": "Are there night shifts?"}
        self.assertIn("read the posting again", check_reading({}, "x", q)[1]["nights"])
        self.assertEqual(check_reading({"nights": None}, "x", q), ({}, {}))

    def test_hours_and_payments(self):
        text = "32 hours a week, 24 EUR per hour. 2.500 EUR x 14 pagas"
        hour = {"value": 24, "period": "hour", "quote": "24 EUR per hour"}
        self.assertEqual(check_reading({"salary_max": hour}, text)[0]["salary_max"], 24 * 40 * 52)
        v, _ = check_reading({"salary_max": hour, "hours_per_week": {"value": 32, "quote": "32 hours a week"}}, text)
        self.assertEqual(v["salary_max"], 24 * 32 * 52)
        month = {"value": 2500, "period": "month", "payments": 14, "quote": "2.500 EUR x 14 pagas"}
        self.assertEqual(check_reading({"salary_max": month}, text)[0]["salary_max"], 35000)
        self.assertIn("payments", check_reading({"salary_max": {**month, "payments": 15}}, text)[1]["salary_max"])

    def test_written_in(self):
        nl = "Wij zoeken een collega voor het team in Utrecht. Je werkt met de data van ons ziekenhuis en je helpt bij het maken van rapporten."
        en = "We are looking for a colleague to join the team. You will work with the data of our hospital and help us with reports."
        self.assertEqual((written_in(nl), written_in(en), written_in("Data Scientist")), ("Dutch", "English", None))
        r = rule(id="readable", field="written_in", op="one_of", value=["English"], examples={"passes": "English", "fails": "Dutch"})
        self.assertEqual([screen({}, x, config(r))["verdict"] for x in (nl, en)], ["reject", "pass"])


class Rules(unittest.TestCase):
    def test_example_must_agree(self):
        self.assertEqual(rule_errors(rule()), [])
        self.assertTrue(rule_errors(rule(examples={"passes": 5, "fails": 6})))
        self.assertTrue(rule_errors(rule(examples={"passes": 3, "fails": 4})))

    def test_wrong_op_for_field(self):
        self.assertIn("does not work on", rule_errors(rule(op="has_word", value=["x"]))[0])

    def test_vague_rules_are_refused(self):
        self.assertTrue(rule_errors(rule(field="nice_team", op="is", value=True)))
        self.assertTrue(rule_errors(rule(because="")))
        self.assertTrue(rule_errors(rule(value="a few")))
        self.assertTrue(rule_errors({"id": "x"}))

    def test_question_becomes_a_field(self):
        r = rule(id="on-call", field="on_call", op="is", value=False, examples={"passes": False, "fails": True})
        self.assertTrue(rule_errors(r))
        self.assertEqual(rule_errors(r, {"on_call": "Is there on-call?"}), [])

    def test_words(self):
        r = {"field": "title", "op": "lacks_word", "value": ["lead", "senior"], "exempt": ["mid-senior"]}
        for title, ok in (("Leading AI Engineer", True), ("Tech Lead", False), ("Mid-Senior Analyst", True),
                          ("SENIOR analyst", False)):
            self.assertIs(met(r, {"title": title}), ok, title)

    def test_by_city(self):
        r = {"field": "salary_max", "op": "at_least", "value": {"by": "city", "map": {"Lisbon": 38000}, "default": 34000}}
        self.assertFalse(met(r, {"salary_max": 35000, "city": "lisbon"}))
        self.assertTrue(met(r, {"salary_max": 35000, "city": "Porto"}))
        self.assertIsNone(met(r, {"salary_max": 35000}))  # it depends on the city, and the posting does not say
        self.assertFalse(met(r, {"salary_max": 30000}))
        self.assertTrue(met(r, {"salary_max": 39000}))

    def test_city_only_matters_when_not_remote(self):
        r = rule(id="place", field="city", op="one_of", value={"by": "work_mode", "map": {"remote": "any"}, "default": ["Porto"]},
                 examples={"passes": {"work_mode": "remote", "city": "Faro"}, "fails": {"work_mode": "hybrid", "city": "Faro"}})
        self.assertEqual(rule_errors(r), [])
        self.assertTrue(met(r, {"work_mode": "remote"}))
        self.assertIsNone(met(r, {"work_mode": "hybrid"}))
        self.assertIn("when the work mode is remote, it can be anything", say(r))
        self.assertTrue(rule_errors({**r, "examples": {"passes": "Porto", "fails": {"city": "Faro"}}}))

    def test_duplicate_ids(self):
        self.assertTrue(validate(config(rule(), rule())))

    def test_sentence_states_the_rule(self):
        s = say(rule(unless=["or equivalent"], unknown="ask"))
        for part in ("at most 4", "out", "or equivalent", "I ask you"):
            self.assertIn(part, s)


class Screening(unittest.TestCase):
    TEXT = "Data Scientist. 5 years of experience, or equivalent. 3,000 USD a month."
    READ = {"years_required": {"value": 5, "quote": "5 years of experience"}}

    def verdict(self, *rules, reading=None, **k):
        return screen(reading or self.READ, self.TEXT, config(*rules, **k.pop("cfg", {})), **k)["verdict"]

    def test_each_outcome(self):
        self.assertEqual(self.verdict(rule()), "reject")
        self.assertEqual(self.verdict(rule(otherwise="person_only")), "person_only")
        self.assertEqual(self.verdict(rule(otherwise="person_only"), through_person=True), "pass")
        self.assertEqual(self.verdict(rule(), through_person=True), "reject")
        self.assertEqual(self.verdict(rule(otherwise="flag")), "pass")
        self.assertEqual(self.verdict(rule(unless=["or equivalent"])), "pass")

    def test_waiver_matches_whole_words(self):
        r = rule(unless=["Kade"])
        for text, want in (("5 years of experience at Kade", "pass"), ("5 years of experience, Kadeplein 1", "reject")):
            self.assertEqual(screen(self.READ, text, config(r))["verdict"], want)

    def test_unknown_never_rejects(self):
        self.assertEqual(screen({}, self.TEXT, config(rule()))["verdict"], "pass")
        self.assertEqual(screen({}, self.TEXT, config(rule(unknown="ask")))["verdict"], "ask")

    def test_unsupported_value_never_rejects(self):
        r = screen({"years_required": {"value": 9, "quote": "9 years"}}, self.TEXT, config(rule()))
        self.assertEqual(r["verdict"], "pass")
        self.assertIn("years_required", r["set_aside"])

    def test_decisions_win_and_are_shown(self):
        d = {"date": "2026-01-01", "url": "https://x.example/1", "rule": "*", "because": "I know the team"}
        url = "https://www.x.example/1?utm_source=mail"
        r = screen(self.READ, self.TEXT, config(rule()), [{**d, "decision": "allow"}], url)
        self.assertEqual(r["verdict"], "pass")
        self.assertIn("I know the team", r["checks"][0]["why"])
        r = screen({}, self.TEXT, config(rule()), [{**d, "decision": "skip"}], url)
        self.assertEqual(r["verdict"], "reject")
        r = screen(self.READ, self.TEXT, config(rule()), [{**d, "decision": "allow", "rule": "other"}], url)
        self.assertEqual(r["verdict"], "reject")

    def test_foreign_currency_needs_a_rate(self):
        floor = rule(id="floor", field="salary_max", op="at_least", value=38000, examples={"passes": 38000, "fails": 37000})
        reading = {"salary_max": {"value": 3000, "period": "month", "quote": "3,000 USD a month"},
                   "salary_currency": {"value": "USD", "quote": "3,000 USD a month"}}
        self.assertEqual(self.verdict(floor, reading=reading), "pass")
        self.assertEqual(self.verdict(floor, reading=reading, cfg={"rates": {"USD": 1.0}}), "reject")
        self.assertEqual(self.verdict(floor, reading=reading, cfg={"rates": {"USD": 1.1}}), "pass")

    def test_same_input_same_answer(self):
        a = [screen(self.READ, self.TEXT, config(rule())) for _ in range(3)]
        self.assertTrue(a[0] == a[1] == a[2])

    def test_url_key(self):
        self.assertEqual(url_key("https://pt.linkedin.com/jobs/view/data-scientist-at-x-123?trk=a"),
                         url_key("https://www.linkedin.com/jobs/view/123/"))
        self.assertNotEqual(url_key("https://x.example/job?id=1"), url_key("https://x.example/job?id=2"))


class CommandLine(Home):
    def test_demo_verdicts(self):
        out = {r["posting"].split("/")[-1].split("--")[0]: r for r in
               self.json_cli("jobsearch", "screen", "--json", POSTINGS)}
        self.assertEqual({k: v["verdict"] for k, v in out.items()},
                         {"tidewater-analytics": "pass", "vexthrum-consulting": "reject", "nimbus-harbor": "reject",
                          "quincefield-machines": "pass", "quillfeather-labs": "pass"})
        self.assertEqual(out["nimbus-harbor"]["decided_by"], ["my-languages"])
        self.assertIn("salary_max", out["quillfeather-labs"]["set_aside"])
        self.assertEqual(out["quincefield-machines"]["warnings"], ["on-call"])

    def test_try_does_not_save_and_add_does(self):
        before = (self.home / "rules.json").read_text()
        r = json.dumps(rule(id="fewer-years", value=1, examples={"passes": 1, "fails": 2}))
        out = self.run_cli("jobsearch", "rules", "try", r)
        self.assertIn("Tidewater Analytics: pass -> reject", out)
        self.assertEqual((self.home / "rules.json").read_text(), before)
        self.run_cli("jobsearch", "rules", "add", r)
        self.run_cli("jobsearch", "rules", "add", r, code=2)
        self.assertIn("fewer-years", self.run_cli("jobsearch", "rules", "show"))
        self.assertEqual(len((self.home / "rules_log.jsonl").read_text().splitlines()), 1)

    def test_try_on_your_own_postings_only(self):
        r = json.dumps(rule(id="fewer-years", value=1, examples={"passes": 1, "fails": 2}))
        inbox = self.home / "inbox"
        inbox.mkdir()
        (inbox / "a.md").write_text("---\ntitle: A\ncompany: B\n---\n2 years of experience")
        (inbox / "a.reading.json").write_text('{"years_required": {"value": 2, "quote": "2 years"}, "old_question": null}')
        (inbox / "b.md").write_text("x")
        (inbox / "b.reading.json").write_text("{broken")
        out = self.run_cli("jobsearch", "rules", "try", r)
        self.assertIn("on the 1 postings you have read, it changes 1", out)
        self.assertIn("1 more could not be compared", out)

    def test_broken_rules_file_stops_everything(self):
        p = self.home / "rules.json"
        cfg = json.loads(p.read_text())
        cfg["rules"][0]["value"] = 9
        p.write_text(json.dumps(cfg))
        self.assertIn("opposite", self.run_cli("jobsearch", "screen", POSTINGS, code=2))

    def test_new_profile(self):
        (self.home / "rules.json").unlink()
        self.assertIn("guide onboard", self.run_cli("jobsearch", "screen", POSTINGS, code=2))
        self.run_cli("jobsearch", "rules", "question", "on_call", "Is there on-call?")
        self.run_cli("jobsearch", "rules", "judgment", "nice", "Are they nice?")
        self.assertIn("invented example", self.run_cli("jobsearch", "rules", "try", json.dumps(rule())))
        self.run_cli("jobsearch", "rules", "add", json.dumps(rule()))
        self.run_cli("jobsearch", "rules", "check")

    def test_pay_rule_and_salary_file_are_compared(self):
        self.assertNotIn("note", self.run_cli("jobsearch", "rules", "check"))
        floor = rule(id="pay-floor", field="salary_max", op="at_least", value=3500, examples={"passes": 3500, "fails": 3400})
        self.run_cli("jobsearch", "rules", "add", "--replace", json.dumps(floor))
        out = self.run_cli("jobsearch", "rules", "check")
        self.assertIn("monthly figure", out)
        self.assertIn("floor of 34,000", out)

    def test_decide(self):
        url = "https://jobs.example.com/nimbus/data-scientist"
        self.run_cli("jobsearch", "decide", "allow", url, "--because", "I am learning German", "--rule", "my-languages")
        out = self.json_cli("jobsearch", "screen", "--json", POSTINGS / "nimbus-harbor--data-scientist.md")
        self.assertEqual(out[0]["verdict"], "pass")
        self.run_cli("jobsearch", "decide", "allow", url, "--because", "x", "--rule", "nope", code=2)
        self.run_cli("jobsearch", "decide", "allow", "Nimbus Harbor", "--because", "x", code=2)
        self.assertIn(url, self.run_cli("jobsearch", "decide", "skip", POSTINGS / "nimbus-harbor--data-scientist.md", "--because", "x"))

    def test_demo_script_runs(self):
        import subprocess
        import sys
        r = subprocess.run([sys.executable, "demo.py"], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("NOT", r.stdout.upper())


if __name__ == "__main__":
    unittest.main()
