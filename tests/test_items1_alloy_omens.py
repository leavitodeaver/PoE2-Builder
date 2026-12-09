"""R10 ITEMS1: Crystallisation Omens work with Alloys (1.0.0 line 1412, "purely a descriptive change": both rules).
Pure: the engine's screen is stubbed; the trials the Alloy builds are read."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import clock
from builder.search import essences
from builder.search.gear import Gear
from builder.search.rares import Affix


class Pools:
    def affix(self, mod, group, kind, tier, tiers, odds):
        return Affix(mod["id"], group, kind, 1, (mod["1"],))


@pytest.mark.parametrize("rules", ["1.0", "0.5"])
def test_an_alloy_is_tried_with_each_omen_priced(monkeypatch, rules):
    monkeypatch.setenv("POE2_RULES", rules)
    gear = object.__new__(Gear)
    gear.lam = 0.0
    gear.ctx = SimpleNamespace(ssf=False, essence_prices={o: 0.5 for o in essences.OMENS.values()})
    gear.build = SimpleNamespace(objective=None)
    seen = []

    def deltas(slot, texts):
        seen.extend(texts)
        return [(-1e9, {}) for _ in texts]  # (everything below the plain rare: the screen stops after it)
    gear.deltas = deltas
    monkeypatch.setattr("builder.search.gear.rare_price", lambda slot, kept: 1.0)
    monkeypatch.setattr("builder.search.gear.rare_text", lambda slot, base, level, affixes: "|".join(
        a.id for a in affixes))
    pre = Affix("P1", "pg", "Prefix", 1, ("+10 to maximum Life",))
    suf = Affix("S1", "sg", "Suffix", 1, ("+10% to Fire Resistance",))
    row = {"id": "AlloyX", "group": "AlloyGroup", "type": "Prefix", "1": "alloy line"}
    gear.augment_trial("Ring 1", {"name": "R"}, None, 80, Pools(), {"Prefix": 3, "Suffix": 3}, [pre, suf], 0.0, 1e9,
                       clock.now() + 60, [("Some Alloy", row)], {"Some Alloy": 1.0}, "alloy")
    assert len(seen) == 3  # no Omen, Sinistral (a prefix to lose), Dextral (a suffix to lose)
