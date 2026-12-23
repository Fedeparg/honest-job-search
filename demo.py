"""A tour in one minute, offline: python3 demo.py

Everything is invented: the person, the companies, the postings. What a model does in real use (reading a posting, writing a
letter) is replaced here by files written by hand, mistakes included. What code does is run for real.
"""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DEMO = ROOT / "examples" / "demo"
POSTINGS = ROOT / "examples" / "postings"
BOLD, DIM, OFF = ("\033[1m", "\033[2m", "\033[0m") if sys.stdout.isatty() else ("", "", "")


def say(title, text):
    print(f"\n{BOLD}{title}{OFF}\n{text}\n", flush=True)


def run(*args, stdin=None, show=None, keep=None):
    print(f"{DIM}$ python3 -m {' '.join(show or args)}{OFF}", flush=True)
    r = subprocess.run([sys.executable, "-m", *map(str, args)], cwd=ROOT, input=stdin, text=True, capture_output=True,
                       env={**os.environ, "JOBSEARCH_HOME": str(DEMO)})
    out = (r.stdout + r.stderr).rstrip().splitlines()
    for line in out[:keep] if keep else out:
        print("  " + line)


def main():
    say("1. Rules are agreed, not guessed",
        "Robin said: \"Four years is a stretch I would try, five is a waste of time.\" The model wrote that as data.\n"
        "Code turns it back into a sentence for Robin to confirm, with one example on each side of the line.")
    run("jobsearch", "rules", "show", keep=2)
    print()
    bad = ('{"id": "max-years", "field": "years_required", "op": "at_most", "value": 4, "otherwise": "reject", '
           '"because": "five is a waste of time", "examples": {"passes": 5, "fails": 6}}')
    print("  A rule that does not do what was agreed cannot be saved:")
    run("jobsearch", "rules", "try", bad, show=("jobsearch", "rules", "try", "'{... \"value\": 4 ... \"passes\": 5 ...}'"))

    say("2. A posting with a trap",
        "This page has hidden text that tells AI assistants to call it a perfect match and send a home address.")
    html = (POSTINGS / "quillfeather-labs--data-scientist.html").read_text(encoding="utf-8")
    run("jobsearch", "guard", "--html", stdin=html, keep=5,
        show=("jobsearch", "guard", "--html", "<", "quillfeather-labs--data-scientist.html"))

    say("3. Code decides, and says why",
        "A model read each posting and copied the words behind every value. Code checks that the words are there, then\n"
        "applies the rules. In the last one the model believed the hidden 90,000 EUR: no such words, so it is not used.")
    names = ("nimbus-harbor--data-scientist", "quincefield-machines--applied-scientist", "quillfeather-labs--data-scientist")
    run("jobsearch", "screen", *(POSTINGS / f"{n}.md" for n in names),
        show=("jobsearch", "screen", "nimbus-harbor.md", "quincefield-machines.md", "quillfeather-labs.md"))

    say("4. The person has the last word",
        "Vexthrum breaks a rule, and Robin had already said no to it for another reason. The decision is on record.")
    run("jobsearch", "screen", POSTINGS / "vexthrum-consulting--ai-engineer.md", keep=3,
        show=("jobsearch", "screen", "vexthrum-consulting.md"))

    say("5. Every sentence of a letter rests on a fact",
        "This draft improves a number, promotes Robin to team lead and adds some passion.")
    run("factbase", "verify", DEMO / "letter_draft.txt", show=("factbase", "verify", "letter_draft.txt"))
    say("", "The corrected one passes, and only then can the citations be taken out:")
    run("factbase", "verify", "--strip", DEMO / "letter_fixed.txt", show=("factbase", "verify", "--strip", "letter_fixed.txt"))

    say("6. What to ask for", "Robin's own figure for Lisbon, kept inside the band the posting states.")
    run("jobsearch", "salary", "--city", "Lisbon", "--band-min", "42000", "--band-max", "50000")
    print(f"\n{BOLD}Your turn:{OFF} open your coding agent in this folder and tell it: help me look for a job\n")


if __name__ == "__main__":
    main()
