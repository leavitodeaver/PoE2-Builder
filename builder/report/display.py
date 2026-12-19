"""(ROLES11; the manager's DECISION 19 Dec 10:03, logged in OPEN_QUESTIONS, THE USER may overrule) ONE display filter for
everything THE USER reads: the team's tags leave the text at RENDER time (the results page, the result cards, the live
run view), never the stored result. Stored notes, assumption 'basis' fields, checklist 'why' and traces keep their
evidence tags for the auditors (the repo CLAUDE.md's "(checked: ...)" rule), so no lane's stored text or test changes.

What goes (TAG):
- a lane / job name with its number: "ROLES8", "RESEARCH129", "MECHR42", "TRAIN187A", "R10", "MODEL25", "COV74";
- an audit finding id "A67-441" and a probe / queue id "POE2T34245";
- "THE USER" reads "you" ("THE USER's" -> "your").
A tag alone in brackets goes with its brackets ("(ROLES8)", "(MECHD1, COV74)"); one among other words goes with its
separator ("..., RESEARCH129; ..." -> "...; ..."). Only strings holding a space (prose) are touched: one-word strings
are names and ids the page keys on (a slot, a skill id, a saved file name), and SKIP_KEYS hold machine text (the PoB
code, the request as the user wrote it, version stamps)."""

from __future__ import annotations

import re

TAG = r"(?:[A-Z][A-Z0-9]*[A-Z]\d+[A-Za-z]?(?:-\d+)?|A\d+-\d+|POE2T\d+)"
_ALONE = re.compile(r"\s*\((?:" + TAG + r"(?:\s*[,/;]\s*|\s+))*" + TAG + r"\)")
_LEAD = re.compile(r"(?<=\()" + TAG + r"\s*[,;:]\s*")
_TRAIL = re.compile(r"\s*[,;]\s*" + TAG + r"(?=[),;])")
_POSS = re.compile(r"\b" + TAG + r"'s\s+")
_BARE = re.compile(r"\b" + TAG + r"\b")
_USERS = re.compile(r"\bTHE USER's\b")
_USER = re.compile(r"\bTHE USER\b")

# machine text: the PoB codes, the request as THE USER wrote it (sent back on Continue), version stamps, raw item text
SKIP_KEYS = frozenset({"code", "pob_code", "request", "made_with", "made_now", "saved_as", "raw", "xml", "seed"})


def plain(text: str) -> str:
    """One string as THE USER reads it: the team's tags out (the module note), "THE USER" as "you"."""
    text = _ALONE.sub("", str(text))
    text = _LEAD.sub("", text)
    text = _TRAIL.sub("", text)
    # any tag left among the words ("MECH138's animus_splinters_model", "the RESEARCH9 rows"): the tag alone goes, and
    # the spaces and brackets it leaves are tidied
    text = _POSS.sub("", text)
    if _BARE.search(text):
        text = _BARE.sub("", text)
        text = re.sub(r"\(\s*[,;:/]?\s*\)", "", text)
        text = re.sub(r"\(\s*[,;:/]\s*", "(", text)
        text = re.sub(r"\s*[,;:/]\s*\)", ")", text)
        text = re.sub(r"\(\s+", "(", text)
        text = re.sub(r"\s+\)", ")", text)
        text = re.sub(r"\s+([,;:.])", r"\1", text)
        text = re.sub(r" {2,}", " ", text)
    text = _USERS.sub("your", text)
    return _USER.sub("you", text).strip()


def for_display(value, key: str | None = None):
    """A copy of `value` (a result, a run view, a card) with every prose string through plain(); SKIP_KEYS' values and
    one-word strings as they are. The stored value is never changed."""
    if key in SKIP_KEYS:
        return value
    if isinstance(value, str):
        return plain(value) if (" " in value and (re.search(TAG, value) or "THE USER" in value)) else value
    if isinstance(value, dict):
        return {k: for_display(v, k) for k, v in value.items()}
    if isinstance(value, list):
        return [for_display(v, key) for v in value]
    if isinstance(value, tuple):
        return tuple(for_display(v, key) for v in value)
    return value
