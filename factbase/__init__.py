"""factbase: verified, atomic, sourced facts about you, and the check that every sentence rests on one.

Data lives in <home>/facts/ (home is me/, or JOBSEARCH_HOME):
  facts.jsonl    one fact per line
  contexts.json  one entry per job, degree or project; every fact and story belongs to exactly one
  stories.json   stories, each a thread over facts of one context
  core.json      identity, form defaults, honesty rules, banned phrases: always loaded
  inbox/         candidate facts waiting for your yes (never merged on their own)
"""

from jobsearch import home

FACTS_DIR = home() / "facts"
FACTS = FACTS_DIR / "facts.jsonl"
STORIES = FACTS_DIR / "stories.json"
CORE = FACTS_DIR / "core.json"
CONTEXTS = FACTS_DIR / "contexts.json"
INBOX = FACTS_DIR / "inbox"
