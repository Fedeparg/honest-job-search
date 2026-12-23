"""score and tier: the arithmetic and the sorting, so the model does neither.

The model gives four marks from 0 to 100, with its reasons. The weights, the
total and the cut are here. Two of the four say how likely you are to get the
job, and only those decide the shortlist. The other two say how much you would
like it, and only order the list.
"""

from .posting import InputError

DEFAULT = {"weights": {"skills": 30, "experience": 25, "ways_of_working": 15, "career": 30},
           "odds": ["skills", "experience"], "shortlist_at": 45}
LABELS = ((75, "strong"), (60, "good"), (45, "moderate"), (0, "low"))


def score(marks, cfg=None):
    cfg = {**DEFAULT, **(cfg or {})}
    w = cfg["weights"]
    if set(marks) != set(w):
        raise InputError(f"marks needed: {', '.join(w)}")
    for k, v in marks.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 100:
            raise InputError(f"{k}: a mark goes from 0 to 100, got {v!r}")
    total = sum(w[k] * marks[k] for k in w) / sum(w.values())
    odds = sum(w[k] * marks[k] for k in cfg["odds"]) / sum(w[k] for k in cfg["odds"])
    return {"overall": round(total), "label": next(name for at, name in LABELS if total >= at),
            "odds": round(odds), "shortlist": odds >= cfg["shortlist_at"], "shortlist_at": cfg["shortlist_at"]}


def tier(form):
    """How much of your time a filled form needs, from the applier's report.

    yours   something only you can do: an account, a CAPTCHA, a code
    review  it holds text written for you, or a question your facts do not answer
    auto    only facts of yours, nothing written
    """
    if not isinstance(form, dict) or form.get("status") not in ("ready", "blocked", "mismatch"):
        raise InputError("the applier's report needs its status: ready, blocked or mismatch")
    if form.get("status") == "blocked" or form.get("captcha"):
        return "yours", form.get("blocker") or "captcha"
    letter = (form.get("cover_letter_field") or {}).get("presence", "none")
    if letter not in ("none", "optional", "required"):
        raise InputError(f"cover_letter_field.presence: {letter!r}")
    if form.get("open_questions"):
        return "review", f"{len(form['open_questions'])} open question(s)"
    if form["status"] == "mismatch":
        return "review", "the form is not what was prepared"
    loose = [x.get("label", "?") for x in form.get("fields", []) if not x.get("source")]
    if loose:
        return "review", f"no fact behind: {', '.join(loose)}"
    if letter == "required" or form.get("letter_written"):
        return "review", "a letter"
    return "auto", "every field comes from your facts"
