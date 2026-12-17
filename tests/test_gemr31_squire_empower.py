"""GEMR31 (RESEARCH125 B6(c), MEDIUM): a Summon Squire / Keeper of the Flame group's Warcry Empowers the companion's
own attacks, not the player's (as the Spirit Vessel's, R101-71), explicit now (not only through PoB's disabled copy)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions


class _Build:
    def __init__(self, companion, last=False):
        self.companion = companion
        self.last = last
        self.ctx = SimpleNamespace(gems={"Infernal Cry": {"skillTypes": ["Warcry"]}})

    def main_group(self):
        return {"index": 1}

    def groups(self):
        pair = [{"name": "Infernal Cry"}, {"name": self.companion}]
        return [{"index": 1, "enabled": True, "gems": [{"name": "Boneshatter"}]},
                {"index": 2, "enabled": True, "gems": pair if self.last else pair[::-1]}]

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": [{"name": "Boneshatter", "group": 1, "attack": True},
                               {"name": "Infernal Cry", "group": 2, "empowers": True}]}
        assert name == "useRates"
        return {"rates": [{"index": 2, "name": "Infernal Cry", "speed": 0.125, "castRate": 1.0}]}


@pytest.mark.parametrize("companion", ["Summon Squire", "Keeper of the Flame"])
@pytest.mark.parametrize("last", [False, True])
def test_companion_warcry_empowers_the_companion(monkeypatch, companion, last):
    monkeypatch.setattr(assumptions.rules10, "on", lambda: True)
    uses, how = assumptions.Assumptions(_Build(companion, last)).empowered_uses({"Speed": 1.0}, None)
    assert uses == 0.0 and f"Warcries are {companion}'s" in how


def test_a_player_group_still_counts(monkeypatch):
    monkeypatch.setattr(assumptions.rules10, "on", lambda: True)
    uses, how = assumptions.Assumptions(_Build("Boneshatter")).empowered_uses({"Speed": 1.0}, None)
    assert "Squire" not in how
