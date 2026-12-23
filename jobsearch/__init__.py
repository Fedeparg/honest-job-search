"""The checkable parts of a job search: rules, screening, decisions, score, salary, tracker."""

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def home():
    """The folder with everything personal. Git ignores the default, me/."""
    return Path(os.environ.get("JOBSEARCH_HOME") or ROOT / "me").expanduser()
