"""1.0's "Enemy" -> "Target" wording (R10 REL1; 1.0.0 line 587: "Most uses of the word Enemy in Skill, Support gem and
stat descriptions have been replaced with Target ... Effects that genuinely only work on enemies have not been changed").

Game text the tool matches must take BOTH wordings (R10_COMMON rule 5). Regexes in builder/ were swept to
"(?:enemies|targets)" style alternations in place (REL1's one sweep commit); this module covers the plain-text checks a
regex can't: a substring test (`contains`) and a dict keyed by exact text (`with_target_keys`).
The 1.0 wording of a 0.5 text: "an Enemy" -> "a Target", "Enemies" -> "Targets", "Enemy" -> "Target" (case kept).
"""
from __future__ import annotations

import re

_WORD = re.compile(r"\b(?:(an )(enemy)|(enemies)|(enemy))\b", re.I)


def _cased(model: str, word: str) -> str:
    return word.capitalize() if model[:1].isupper() else word


def target_wording(text: str) -> str:
    """The 1.0 ("Target") wording of a 0.5 ("Enemy") text."""
    def swap(m: re.Match) -> str:
        if m.group(1):
            return _cased(m.group(1), "a ") + _cased(m.group(2), "target")
        if m.group(3):
            return _cased(m.group(3), "targets")
        return _cased(m.group(4), "target")
    return _WORD.sub(swap, text)


def wordings(text: str) -> tuple[str, ...]:
    """The text in its 0.5 wording and, when different, its 1.0 wording."""
    other = target_wording(text)
    return (text,) if other == text else (text, other)


def contains(haystack: str, needle: str) -> bool:
    """`needle in haystack` for either wording of needle (needle written in 0.5's "enemy" words)."""
    return any(n in haystack for n in wordings(needle))


def with_target_keys(table: dict) -> dict:
    """The dict plus a 1.0-worded twin of every text key that holds 'enemy' (same value; 0.5 keys first)."""
    out = dict(table)
    for key, value in table.items():
        if isinstance(key, str):
            out.setdefault(target_wording(key), value)
    return out
