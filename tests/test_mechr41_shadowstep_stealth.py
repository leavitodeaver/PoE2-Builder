"""MECHR41 (PARSE20's FOR mech-r1, an UNDERCOUNT): Shadowstep (Nightwalker's granted Spell, GrantsStealth in the 1.0
overlay) is one of stealth.ambush_model's Stealth sources, at its PoB use rate, published under build.stealth_entries
["parts"]["Shadowstep"] (parse-3's Fidelio reader skips it then); with no source the model publishes 'read, none'
({"rate": 0, ...}), not None. Stand-in build (no PoB); real PoB: POE2T33314."""
from types import SimpleNamespace

import pytest

from builder.preview import stealth


class Build:
    objective = None

    def __init__(self, groups, rows):
        self.ctx = SimpleNamespace(gems={"Spark": {"skillTypes": ["Spell"]}}, request=None)
        self._groups, self._rows = groups, rows

    def call(self, what, **kw):
        if what == "groups":
            return {"groups": self._groups}
        if what == "useRates":
            return {"rates": [r for r in self._rows if r.get("group") in kw.get("indices", [])]}
        if what == "facts":
            return {"passives": []}
        return {}


STEP = {"index": 2, "enabled": True, "gems": [{"name": "Shadowstep", "enabled": True}],
        "skills": [{"name": "Shadowstep"}]}
ROW = {"group": 2, "name": "Shadowstep", "speed": 0.198, "cooldown": 5.05, "castRate": 2.0, "storedUses": 1}


def test_shadowstep_entries_published_under_their_key():
    build = Build([STEP], [ROW])
    stealth.ambush_model(build, SimpleNamespace(name="Spark", group=1), {"Speed": 1.0})
    got = build.stealth_entries
    assert got["parts"]["Shadowstep"] == pytest.approx(got["rate"]) and got["rate"] > 0
    assert "Shadowstep" in got["how"]


def test_no_source_publishes_read_none():
    build = Build([], [])
    stealth.ambush_model(build, SimpleNamespace(name="Spark", group=1), {"Speed": 1.0})
    assert build.stealth_entries == {"rate": 0.0, "how": "", "parts": {}}
