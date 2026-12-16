"""(ITEMS19, the manager 16 Dec 07:22) Redblade Banner's and Death's Harp's 1.0 lines are in the 1.0 item text, in the
wording PARSE6's models (ee34fc04d) read; 0.5 text is unchanged."""
import re

import pytest

from builder import rules10
from builder.search import items10

FEROCITY = re.compile(r"^Gain Redblade Ferocity for (\d+(?:\.\d+)?) seconds when your Warcry counts at least (\d+) Power$")
CHORDS = re.compile(r"^Projectile Attacks with this weapon advance Death's Chords$")


def _lines(raw):
    return [re.sub(r"^(\{[^}]*\})+", "", line) for line in raw.split("\n")]


@pytest.mark.parametrize("name,base,pattern", [
    ("Redblade Banner", "Painted Tower Shield", FEROCITY), ("Death's Harp", "Death Bow", CHORDS)])
def test_line_added_under_10(monkeypatch, name, base, pattern):
    raw = f"{name}\n{base}\nImplicits: 0\n+10 to Strength"
    unique = {"name": name, "base": base, "type": "", "raw": raw}
    monkeypatch.setattr(rules10, "on", lambda: True)
    hits = [m for m in map(pattern.match, _lines(items10.unique_10(unique)["raw"])) if m]
    assert len(hits) == 1
    if pattern is FEROCITY:
        assert hits[0].groups() == ("8", "20")
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert items10.unique_10(unique)["raw"] == raw
