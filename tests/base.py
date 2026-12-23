import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTINGS = ROOT / "examples" / "postings"


class Home(unittest.TestCase):
    """Each test gets its own copy of the demo profile and runs the real command line."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "home"
        shutil.copytree(ROOT / "examples" / "demo", self.home)
        self.addCleanup(self.tmp.cleanup)

    def run_cli(self, *args, stdin="", code=0):
        r = subprocess.run([sys.executable, "-m", *map(str, args)], cwd=ROOT, input=stdin, text=True,
                           capture_output=True, env={**os.environ, "JOBSEARCH_HOME": str(self.home)})
        self.assertEqual(r.returncode, code, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def json_cli(self, *args, **kw):
        return json.loads(self.run_cli(*args, **kw))
