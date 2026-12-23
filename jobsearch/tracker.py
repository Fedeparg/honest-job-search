"""tracker.csv: add a row, change one row in place, show, validate.

One physical line per application. A change rewrites only the fields it names
on that line, so every other byte of the file stays as it was and a diff shows
exactly what happened.
"""

import csv
import datetime
import io
import re
import subprocess
from pathlib import Path

COLUMNS = ["date", "company", "sector", "role", "role_type", "channel", "status",
           "contact_person", "fit_rating", "notes", "cv_file", "cover_letter_file", "source"]
HEADER = ",".join(COLUMNS)

DATE = r"\d{4}-\d{2}-\d{2}"
STATUS_RE = re.compile(
    rf"^(to_apply|to_review|offer|(applied|rejected|no_response) {DATE}"
    rf"|withdrawn {DATE}|(blocked|skipped|interview) \(.+\))$")


class TrackerError(Exception):
    pass


# ---------- one line <-> fields ----------

def split_raw(line):
    """Split one CSV line into its raw field texts (quotes kept), the way csv reads it."""
    fields, i, n = [], 0, len(line)
    while True:
        if i < n and line[i] == '"':
            j = i + 1
            while True:
                k = line.find('"', j)
                if k == -1:
                    raise TrackerError("unterminated quoted field")
                if k + 1 < n and line[k + 1] == '"':
                    j = k + 2
                    continue
                break
            end = line.find(",", k + 1)
        else:
            end = line.find(",", i)
        if end == -1:
            fields.append(line[i:])
            return fields
        fields.append(line[i:end])
        i = end + 1


def parse_line(line):
    return next(csv.reader([line]))


def encode_field(value):
    if "\n" in value or "\r" in value:
        raise TrackerError("a value may not contain a line break")
    if value == "":
        return ""
    buf = io.StringIO()
    csv.writer(buf, lineterminator="").writerow([value])
    return buf.getvalue()


def encode_row(values):
    return ",".join(encode_field(v) for v in values)


# ---------- file ----------

class Tracker:
    def __init__(self, path):
        self.path = Path(path)
        data = self.path.read_bytes().decode("utf-8")
        self.bom, data = data[:data.startswith("\ufeff")], data.removeprefix("\ufeff")
        self.eol = "\r\n" if "\r\n" in data else "\n"  # a spreadsheet may have saved it: keep its line ends
        data = data.replace("\r\n", "\n")
        if not data.endswith("\n"):
            data += "\n"  # tolerated on read; kept on write
        self.lines = data[:-1].split("\n")  # physical lines, without "\n"
        if self.lines[0] != HEADER:
            raise TrackerError(f"{self.path}: its first line is not the expected columns, so no row can be trusted. "
                               f"A spreadsheet may have saved it with other separators. Expected: {HEADER}")

    def rows(self):
        """(line number, dict) for every data row; line 1 is the header."""
        for n, line in enumerate(self.lines[1:], start=2):
            vals = parse_line(line)
            if len(vals) == len(COLUMNS):
                yield n, dict(zip(COLUMNS, vals))

    def row(self, lineno):
        if not 2 <= lineno <= len(self.lines):
            raise TrackerError(f"no data row on line {lineno}")
        vals = parse_line(self.lines[lineno - 1])
        if len(vals) != len(COLUMNS):
            raise TrackerError(f"line {lineno} has {len(vals)} fields, not {len(COLUMNS)}")
        return dict(zip(COLUMNS, vals))

    def select(self, line=None, company=None, role=None):
        if line is not None:
            self.row(line)
            return line
        if not company:
            raise TrackerError("select a row by line number or --company [--role]")
        key = lambda s: " ".join(s.split()).casefold()
        hits = [n for n, r in self.rows()
                if key(r["company"]) == key(company) and (role is None or key(r["role"]) == key(role))]
        if not hits:
            raise TrackerError(f"no row for company={company!r} role={role!r}")
        if len(hits) > 1:
            raise TrackerError(f"{len(hits)} rows match, on lines {hits}; give the line number")
        return hits[0]

    def _write(self):
        self.path.write_bytes((self.bom + self.eol.join(self.lines) + self.eol).encode("utf-8"))

    def update(self, lineno, changes):
        """Change the given fields of one row; every other byte of the file is kept."""
        unknown = set(changes) - set(COLUMNS)
        if unknown:
            raise TrackerError(f"unknown columns: {sorted(unknown)}")
        if any(not isinstance(v, str) for v in changes.values()):
            raise TrackerError("values must be strings")
        changes = dict(changes)
        applied = re.match(rf"applied ({DATE})$", changes.get("status", ""))
        if applied and "date" not in changes:
            changes["date"] = applied.group(1)  # date becomes the application date on submit
        line = self.lines[lineno - 1]
        raw = split_raw(line)
        parsed = parse_line(line)
        if len(raw) != len(COLUMNS) or [parse_line(f)[0] if f else "" for f in raw] != parsed:
            raise TrackerError(f"line {lineno} cannot be split safely; edit it by hand")
        row = dict(zip(COLUMNS, parsed))
        row.update(changes)
        check_new_row(row)
        for i, col in enumerate(COLUMNS):
            if col in changes and changes[col] != parsed[i]:
                raw[i] = encode_field(changes[col])
        self.lines[lineno - 1] = ",".join(raw)
        self._write()
        return row

    def add(self, row, allow_duplicate=False):
        unknown = set(row) - set(COLUMNS)
        if unknown:
            raise TrackerError(f"unknown columns: {sorted(unknown)}")
        bad = {k: v for k, v in row.items() if v is not None and not isinstance(v, str)}
        if bad:
            raise TrackerError(f"values must be strings: {bad}")
        row = {c: row.get(c) or "" for c in COLUMNS}
        check_new_row(row)
        for n, r in self.rows():
            same = (r["company"].casefold(), r["role"].casefold()) == (row["company"].casefold(), row["role"].casefold())
            if same and not allow_duplicate:
                raise TrackerError(f"line {n} already has {row['company']} / {row['role']}; "
                                   "pass --allow-duplicate to add another")
        self.lines.append(encode_row([row[c] for c in COLUMNS]))
        self._write()
        return len(self.lines)


# ---------- checks ----------

def valid_date(s):
    if not re.fullmatch(DATE, s):
        return False
    try:
        datetime.date.fromisoformat(s)
        return True
    except ValueError:
        return False


def status_ok(status):
    if not STATUS_RE.match(status):
        return False
    m = re.search(DATE, status)
    return m is None or valid_date(m.group(0))


def check_new_row(row):
    """What every row must satisfy."""
    for col in ("date", "company", "role", "status"):
        if not row[col].strip():
            raise TrackerError(f"{col} is empty")
    if not valid_date(row["date"]):
        raise TrackerError(f"date {row['date']!r} is not YYYY-MM-DD")
    if not status_ok(row["status"]):
        raise TrackerError(f"status {row['status']!r} is not in the vocabulary "
                           "(to_apply, to_review, applied DATE, blocked (reason), skipped (reason), "
                           "rejected DATE, no_response DATE, interview (stage), offer, withdrawn DATE)")
    for v in row.values():
        if "\n" in v or "\r" in v:
            raise TrackerError("a value may not contain a line break")


def validate(path):
    """Return (errors, warnings), each a list of (line, message)."""
    errors, warnings = [], []
    t = Tracker(path)
    for n, line in enumerate(t.lines[1:], start=2):
        if line == "":
            errors.append((n, "empty line"))
            continue
        try:
            vals = parse_line(line)
            if len(vals) != len(COLUMNS):
                raise TrackerError(f"{len(vals)} fields, not {len(COLUMNS)} (or a row spans lines)")
            check_new_row(dict(zip(COLUMNS, vals)))
        except (csv.Error, TrackerError) as e:
            errors.append((n, str(e)))
            continue
        if encode_row(vals) != line:
            warnings.append((n, "unusual quoting (a change on this line keeps untouched fields as they are)"))
    return errors, warnings


def own_repo(path):
    repo = Path(path).resolve().parent
    if not (repo / ".git").exists():
        raise TrackerError(f"{repo} is not a git repo of its own; run `git init` there to keep a private history")
    return repo


def commit(path, message, extra=()):
    """Commit the tracker and the extra paths, only when your folder is its own git repo.

    Without its own repo the folder is ignored by git on purpose, and nothing is committed.
    """
    path = Path(path).resolve()
    repo = own_repo(path)
    paths = [str(path)] + [str(Path(p).resolve()) for p in extra]
    subprocess.run(["git", "-C", str(repo), "add", "--", *paths], check=True)
    subprocess.run(["git", "-C", str(repo), "commit", "-q", "-m", message, "--", *paths], check=True)


def create(path):
    path = Path(path)
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(HEADER + "\n", encoding="utf-8")
