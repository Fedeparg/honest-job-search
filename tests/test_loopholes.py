"""Ways in which something wrong used to get through. Each one was found by trying to break it."""

import json
import unittest

from factbase.verify import verify
from jobsearch.posting import InputError, check_reading, currency, find_quote, norm, numbers_in, written_in
from jobsearch.rules import met, rule_errors, say
from jobsearch.screen import screen, url_key
from tests.base import POSTINGS, Home
from tests.test_factbase import CONTEXTS, CORE, FACTS
from tests.test_rules import config, rule


def read(text, **fields):
    return check_reading(fields, text)


def floor(value=34000):
    return rule(id="floor", field="salary_max", op="at_least", value=value,
                examples={"passes": value, "fails": value - 1})


class Quotes(unittest.TestCase):
    def test_not_inside_a_number_or_a_word(self):
        body = norm("Pay up to 130,000 EUR. 2.5 years of experience. Javascript. 45 000 PLN, 3 years")
        for q, ok in (("30,000 EUR", False), ("130,000 EUR", True), ("5 years of experience", False), ("Java", False),
                      ("130", False), ("000 PLN", False), ("45 000 PLN", True), ("3 years", True), ("2.5 years", True)):
            self.assertEqual(find_quote(q, body) is not None, ok, q)
        self.assertIsNotNone(find_quote("日本語必須", norm("ビジネスレベルの日本語必須です")))

    def test_our_own_header_is_not_the_posting(self):
        text = ('---\ntitle: "Data Scientist"\nsource: "linkedin: german data jobs"\n'
                'flags: ["hidden text: perfect match, or equivalent, pays 90,000 EUR a year"]\n---\nWe ask for 9 years of experience.')
        reading = {"years_required": {"value": 9, "quote": "9 years of experience"},
                   "salary_max": {"value": 90000, "quote": "pays 90,000 EUR a year"},
                   "languages_required": {"value": ["German"], "quote": "german"},
                   "title": {"value": "Data Scientist", "quote": "Data Scientist"}}
        values, problems = check_reading(reading, text)
        self.assertEqual(set(problems), {"salary_max", "languages_required"})
        self.assertIn("title", values)
        self.assertEqual(screen(reading, text, config(rule(unless=["or equivalent"])))["verdict"], "reject")

    def test_top_of_a_range(self):
        for text, value, ok in (("3-5 years", 5, False), ("3-5 years", 3, True), ("between 3 and 5 years", 5, False),
                                ("3-5 years, 5 years ideally", 5, True)):
            _, problems = read(text, years_required={"value": value, "quote": text})
            self.assertEqual(not problems, ok, (text, value))

    def test_numbers(self):
        for text, n in (("fünf Jahre", 5), ("Fifteen years", 15), ("EUR60000", 60000), ("três anos", 3)):
            self.assertIn(n, numbers_in(text))

    def test_languages(self):
        for lang, quote in (("Japanese", "日本語必須"), ("Russian", "русский язык"), ("Alemán", "Deutsch C1")):
            self.assertEqual(read(quote, languages_required={"value": [lang], "quote": quote})[1], {})
        self.assertEqual(read("Deutsch", languages_required={"value": ["Alemán"], "quote": "Deutsch"})[0],
                         {"languages_required": ["German"]})


class Pay(unittest.TestCase):
    def pay(self, text, quote=None, cur=None, **entry):
        reading = {"salary_max": {"quote": quote or text, **entry}}
        if cur:
            reading["salary_currency"] = cur
        values, problems = check_reading(reading, text)
        return values.get("salary_max"), values.get("salary_currency"), problems.get("salary_max")

    def test_period_comes_from_the_posting(self):
        self.assertEqual(self.pay("4,000 EUR a month", value=4000)[0], 48000)
        self.assertEqual(self.pay("Pay: 4,000 EUR a month", "4,000", value=4000)[0], 48000)
        self.assertIn("not per month", self.pay("40,000 EUR a year", value=40000, period="month")[2])
        self.assertIn("does not say", self.pay("Pay: 4,000 EUR.", "4,000 EUR", value=4000)[2])
        self.assertIn("does not say it is per month", self.pay("Pay: 4,000 EUR.", "4,000 EUR", value=4000, period="month")[2])
        self.assertEqual(self.pay("Pay: 40,000 EUR. 3 weeks a year off", "40,000 EUR", value=40000)[0], 40000)
        self.assertEqual(self.pay("30.000 EUR brutos anuales en 14 pagas", value=30000)[0], 30000)

    def test_currency_comes_from_the_posting(self):
        self.assertEqual(self.pay("36,000 GBP a year", value=36000)[1], "GBP")
        self.assertEqual(self.pay("£36,000 a year", value=36000)[1], "GBP")
        self.assertIn("pays in EUR", self.pay("60,000 EUR a year. USD", value=60000, quote="60,000 EUR a year",
                                              cur={"value": "USD", "quote": "USD"})[2])
        self.assertIn("currency is not clear", self.pay("36,000 a year", value=36000, cur={"value": "USD", "quote": "USD"})[2])
        self.assertEqual(self.pay("€20,000 a year", value=20000, cur={"value": "€", "quote": "€20,000"})[:2], (20000, "EUR"))
        self.assertEqual(self.pay("$90,000 a year, CAD", "$90,000 a year", value=90000, cur={"value": "CAD", "quote": "CAD"})[1], "CAD")
        self.assertEqual(currency("$50,000"), currency("$"))
        self.assertEqual(currency("a nice place"), ())

    def test_another_currency_does_not_pass_as_yours(self):
        r = screen({"salary_max": {"value": 36000, "quote": "36,000 GBP a year"}}, "36,000 GBP a year", config(floor()))
        self.assertEqual(r["checks"][0]["result"], "unknown")
        self.assertIn("no rate", r["checks"][0]["why"])
        r = screen({"salary_max": {"value": 36000, "quote": "36,000 USD a year"}}, "36,000 USD a year",
                   config(floor(), rates={"usd": 0.5}))
        self.assertEqual(r["verdict"], "reject")


class Comparisons(unittest.TestCase):
    def test_accents_and_language_names(self):
        self.assertTrue(met({"field": "city", "op": "one_of", "value": ["Malaga"]}, {"city": "Málaga"}))
        self.assertFalse(met({"field": "title", "op": "lacks_word", "value": ["senior"]}, {"title": "Analista Sénior"}))
        self.assertTrue(met({"field": "languages_required", "op": "only", "value": ["Español"]}, {"languages_required": ["Spanish"]}))
        r = rule(field="languages_required", op="only", value=["Englsh"], examples={"passes": ["Englsh"], "fails": ["German"]})
        self.assertIn("not a language", rule_errors(r)[0])

    def test_unknown_field_behind_the_limit(self):
        r = {"field": "city", "op": "one_of", "value": {"by": "work_mode", "map": {"remote": "any"}, "default": ["Porto"]}}
        self.assertIsNone(met(r, {"city": "Faro"}))
        self.assertTrue(met(r, {"city": "Porto"}))
        self.assertFalse(met(r, {"city": "Faro", "work_mode": "hybrid"}))

    def test_the_sentence_says_what_the_code_does(self):
        self.assertTrue(rule_errors(rule(exempt=["4"])))
        r = rule(field="closed", op="is", value={"by": "city", "map": {"Porto": True}, "default": False},
                 examples={"passes": False, "fails": True})
        self.assertEqual(rule_errors(r), [])
        self.assertIn("must be no; when the city is Porto, it must be yes", say(r))

    def test_close_languages_are_not_guessed(self):
        both = "og er til med for vi du på det en den som og er til med for vi du på det en den som"
        self.assertIsNone(written_in(both))
        self.assertEqual(written_in("Praca jest w Warszawie i na miejscu. Nie wymagamy, że się znasz na danych od "
                                    "początku, i pomagamy w nauce oraz w pracy z zespołem do końca projektu dla klienta"), "Polish")


class Links(unittest.TestCase):
    def test_different_postings(self):
        for a, b in (("https://jobs.x.example/#/job/1", "https://jobs.x.example/#/job/2"),
                     ("https://x.example/job?ref=111", "https://x.example/job?ref=222"),
                     ("https://x.example/j/aB", "https://x.example/j/Ab")):
            self.assertNotEqual(url_key(a), url_key(b))

    def test_same_posting(self):
        for a, b in (("https://X.example/job/1/#apply", "http://www.x.example/job/1"),
                     ("https://x.example/job?id=1&ref=newsletter&utm_source=a&trk=9", "https://x.example/job?id=1"),
                     ("https://www.linkedin.com/jobs/search/?currentJobId=123&x=1", "https://linkedin.com/jobs/view/123")):
            self.assertEqual(url_key(a), url_key(b))


class Decisions(Home):
    URL = "https://jobs.example.com/nimbus/data-scientist"

    def test_an_allow_for_one_rule_does_not_lift_a_skip(self):
        self.run_cli("jobsearch", "decide", "skip", self.URL, "--because", "people left")
        self.run_cli("jobsearch", "decide", "allow", self.URL, "--because", "fine", "--rule", "my-languages")
        p = POSTINGS / "nimbus-harbor--data-scientist.md"
        out = self.json_cli("jobsearch", "screen", "--json", p)[0]
        self.assertEqual(out["verdict"], "reject")
        self.assertIn("people left", out["decided_by"][0])
        self.run_cli("jobsearch", "decide", "allow", self.URL, "--because", "changed my mind")
        self.assertEqual(self.json_cli("jobsearch", "screen", "--json", p)[0]["verdict"], "pass")
        self.run_cli("jobsearch", "decide", "skip", self.URL, "--because", "x", "--rule", "my-languages", code=2)

    def test_an_edit_by_hand_must_be_confirmed(self):
        self.run_cli("jobsearch", "rules", "judgment", "nice", "Are they nice?")
        p = self.home / "rules.json"
        cfg = json.loads(p.read_text())
        cfg["rules"][3]["value"]["map"]["Lisbon"] = 99000
        p.write_text(json.dumps(cfg))
        self.assertIn("rule pay-floor", self.run_cli("jobsearch", "screen", POSTINGS, code=2))
        self.assertIn("99,000", self.run_cli("jobsearch", "rules", "confirm"))
        self.run_cli("jobsearch", "rules", "check", code=2)
        self.run_cli("jobsearch", "rules", "confirm", "--yes")
        self.run_cli("jobsearch", "rules", "check")
        self.assertIn("nothing to confirm", self.run_cli("jobsearch", "rules", "confirm"))


class Drafts(unittest.TestCase):
    def fails(self, text, core=CORE):
        return [r["sentence"] for r in verify(text, FACTS, core, CONTEXTS) if not r["ok"]]

    def test_a_name_that_opens_the_sentence(self):
        for s in ("Google used the forecast every day [harbourline-forecast].", "Berlin planners used it [harbourline-forecast].",
                  "Kubernetes-based tools ran the forecast [harbourline-forecast]."):
            self.assertTrue(self.fails(s), s)
        for s in ("Planners used the forecast every day [harbourline-forecast].", "Every day the planners used it [harbourline-forecast].",
                  "Working with planners, I built the forecast [harbourline-forecast]."):
            self.assertEqual(self.fails(s), [], s)

    def test_a_claim_dressed_as_a_signature(self):
        for s in ("Led Google Research", "Certified Google Architect", "Best engineer at Google, Berlin.", "Hi, I led Google Research",
                  "Thanks to me it doubled"):
            self.assertTrue(self.fails(s), s)
        for s in ("Robin Vega", "Best regards,", "Dear Ms Smith,", "Thank you for your time.", "Hola, equipo:", "Un saludo,"):
            self.assertEqual(self.fails(s), [], s)

    def test_a_claim_behind_a_citation(self):
        good = "I built the forecast [harbourline-forecast]"
        for rest in (". Últimamente dirigí a toda la empresa.", ". then I ran the company.", "; then I ran the whole company.",
                     ".\n- Led the company"):
            self.assertTrue(self.fails(good + rest), rest)
        self.assertEqual(self.fails(good + "."), [])
        self.assertEqual(self.fails("I built the forecast, e.g. for planners [harbourline-forecast]."), [])

    def test_phrases_in_disguise(self):
        for s in ("I led  the team [harbourline-team].", "I **led** the team [harbourline-team].",
                  "I gave expert-level advice [harbourline-forecast]."):
            self.assertTrue(self.fails(s), s)

    def test_what_you_never_claim_is_not_a_source(self):
        self.assertTrue(self.fails("I know a lot about deep learning [core:honest-gaps]."))
        self.assertTrue(self.fails("Happy to talk [cta].\nI ran it all alone [cta]."))

    def test_units_and_spelling_of_numbers(self):
        self.assertTrue(self.fails("It covered 21 depots [harbourline-error]."))
        for s in ("The error went from 21 to 12% [harbourline-error].", "The error was 21 percent [harbourline-error].",
                  "It was a team of 4 [harbourline-team]."):
            self.assertEqual(self.fails(s), [], s)


class NothingIsLost(Home):
    def propose(self, code=0, **fact):
        fact = {"context": "harbourline", "source": "you, 2026-01-01", **fact}
        return self.run_cli("factbase", "propose", "-", stdin=json.dumps({"facts": [fact]}), code=code)

    def facts(self):
        return {d["id"]: d for d in map(json.loads, (self.home / "facts" / "facts.jsonl").read_text().splitlines())}

    def test_a_close_fact_is_shown_not_dropped(self):
        out = self.propose(id="never-team", claim="Never worked in a team of four, with code review and weekly releases.")
        self.assertIn("cand-never-team", out)
        self.assertIn("harbourline-team", out)

    def test_a_merge_keeps_the_phrases_to_avoid(self):
        old = self.facts()["harbourline-depots"]
        self.propose(id="again", claim="Fourteen depots used it.", do_not_say=["whole country"],
                     **{k: old[k] for k in ("subject", "attribute", "value", "unit") if k in old})
        self.assertIn("merged", self.run_cli("factbase", "accept", "again"))
        new = self.facts()["harbourline-depots"]
        self.assertIn("whole country", new["do_not_say"])
        self.assertIn("Fourteen depots", new["detail"])

    def test_a_correction_replaces_what_was_waiting(self):
        self.propose(id="bikes", claim="Added cargo bikes to the plan.")
        inbox = next((self.home / "facts").rglob("20*.jsonl"))
        inbox.rename(inbox.with_name("2020-01-01.jsonl"))
        self.propose(id="bikes", claim="Tested cargo bikes for a week.")
        self.run_cli("factbase", "accept", "all")
        self.assertEqual([d["claim"] for i, d in self.facts().items() if i.startswith("bikes")], ["Tested cargo bikes for a week."])
        self.assertIn("empty", self.run_cli("factbase", "review").lower())

    def test_reject(self):
        self.propose(id="bikes", claim="Added cargo bikes to the plan.")
        self.run_cli("factbase", "reject", "bikes")
        self.assertIn("empty", self.run_cli("factbase", "review").lower())

    def test_a_claim_with_its_own_banned_phrase(self):
        self.propose(id="x", claim="Ran the whole network.", do_not_say=["whole network"])
        self.assertIn("blocked", self.run_cli("factbase", "accept", "x", code=1))

    def test_half_a_structured_fact(self):
        self.assertIn("go together", self.propose(id="x", claim="Y.", subject="s", code=1))

    def test_a_tracker_a_spreadsheet_broke(self):
        p = self.home / "tracker.csv"
        good = p.read_text()
        p.write_text(good.replace(",", ";"))
        for args in (("track", "list"), ("seen", "--company", "Copperline Freight")):
            self.assertIn("first line", self.run_cli("jobsearch", *args, code=2))
        p.write_bytes(b"\xef\xbb\xbf" + good.replace("\n", "\r\n").encode())
        self.run_cli("jobsearch", "track", "set", 2, "--notes", "hi")
        raw = p.read_bytes()
        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(raw.count(b"\r\n"), raw.count(b"\n"))
        self.run_cli("jobsearch", "track", "add", "--date", "20260101", "--company", "SAS", "--role", "R", "--status", "to_review", code=2)
        self.run_cli("jobsearch", "track", "add", "--date", "2026-01-01", "--company", "SAS", "--role", "R", "--status", "to_review")
        self.assertTrue(self.json_cli("jobsearch", "seen", "--company", "SAS")["SAS"]["open"])

    def test_no_commit_no_change(self):
        before = (self.home / "tracker.csv").read_text()
        self.run_cli("jobsearch", "track", "add", "--date", "2026-01-01", "--company", "A", "--role", "R", "--status", "to_apply",
                     "--commit", "m", code=2)
        self.assertEqual((self.home / "tracker.csv").read_text(), before)


class BadInput(Home):
    def test_readings(self):
        for entry in ({"value": 3, "quote": 5}, {"value": 3, "quote": [5]}, 3, {"value": [3], "quote": "3"}):
            with self.assertRaises(InputError):
                read("3 years", years_required=entry)
        with self.assertRaises(InputError):
            read("4,000 a month", salary_max={"value": 4000, "quote": "4,000 a month", "period": ["month"]})
        r = rule(id="p", field="city", op="one_of", value={"by": "work_mode", "map": {"remote": "any"}, "default": ["Porto"]},
                 examples={"passes": "Porto", "fails": "Faro"})
        remote = {"work_mode": {"value": "remote", "quote": "remote"}, "city": {"value": "Faro"}}
        self.assertEqual(screen(remote, "remote", config(r))["verdict"], "pass")

    def test_files_never_end_in_a_traceback(self):
        def spoil(name, data):
            p = self.home / name
            old = p.read_bytes() if p.exists() else None
            p.write_bytes(data if isinstance(data, bytes) else json.dumps(data).encode())
            self.addCleanup(lambda: None)
            return p, old
        cfg = json.loads((self.home / "rules.json").read_text())
        cases = [("rules.json", {**cfg, **bad}, ("screen", str(POSTINGS))) for bad in (
            {"rates": {"USD": "0.9"}}, {"questions": ["x"]}, {"rules": None}, {"judgment": None}, {"currency": 3},
            {"rules": [{**cfg["rules"][0], "field": ["title"]}]}, {"rules": [{**cfg["rules"][0], "op": ["at_most"]}]})]
        cases += [("decisions.jsonl", b'{"date": "2026-01-01"}\n', ("screen", str(POSTINGS))),
                  ("salary.json", [], ("salary",)), ("salary.json", {"currency": "EUR", "ask": None, "floor": 1}, ("salary",))]
        for name, data, args in cases:
            p, old = spoil(name, data)
            out = self.run_cli("jobsearch", *args, code=2)
            self.assertTrue(out.startswith("error: "), out)
            self.assertNotIn("Traceback", out)
            p.write_bytes(old) if old is not None else p.unlink()
        for stdin in ("[3]", '[{"url": 3}]'):
            self.assertIn("error: ", self.run_cli("jobsearch", "seen", stdin=stdin, code=2))
        self.assertEqual(len(self.json_cli("jobsearch", "seen", stdin='["https://a.example/1", {"url": null}]')["new"]), 2)
        self.assertIn("1 posting", self.run_cli("jobsearch", "seen", "--mark", '{"url": "https://a.example/1", "status": "skipped"}'))
        for data in ("[]", '{"facts": ["a"]}'):
            self.assertIn("not proposed", self.run_cli("factbase", "propose", "-", stdin=data, code=1))


if __name__ == "__main__":
    unittest.main()
