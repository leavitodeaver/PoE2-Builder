"""(ROLES18 for TRAIN191, an OVERCOUNT) A main Volcano's upfront Mana, which PoB's Mana a second leaves out beside its channel
(models.VOLCANO_UPFRONT's note). No PoB."""
from types import SimpleNamespace

import pytest

from builder.search import models
from builder.search.assumptions import Assumptions

ROW = {"name": "Volcano", "manaCost": 73, "lifeCost": 0, "manaPerSecond": 45, "channelCost": True, "speed": 0.8386, "castRate": 0.8386}


def main(name="Volcano", triggered=False, group=1):
    return SimpleNamespace(name=name, triggered=triggered, group=group)


def test_each_eruption_pays_its_upfront_mana_once():
    # channelled to 3 more stages: one eruption per 5 cast times (real PoB's row at level 20, POE2T37111)
    assert models.volcano_best() == 3
    assert models.volcano_upfront(main(), ROW) == {"Mana": pytest.approx(73 * 0.8386 / 5)}
    assert models.volcano_upfront(main(), {**ROW, "manaCost": 0, "lifeCost": 50}) == {"Life": pytest.approx(50 * 0.8386 / 5)}


def test_other_skills_triggered_ones_and_the_switch_add_nothing(monkeypatch):
    assert models.volcano_upfront(main("Oil Barrage"), {**ROW, "name": "Oil Barrage"}) == {}
    assert models.volcano_upfront(main(triggered=True), ROW) == {}
    assert models.volcano_upfront(main(), {**ROW, "channelCost": None}) == {}
    monkeypatch.setattr(models, "VOLCANO_UPFRONT", False)
    assert models.volcano_upfront(main(), ROW) == {}


def test_the_cap_reads_the_main_skills_own_row():
    asked = []

    def call(method, **args):
        asked.append((method, args))
        return {"rates": [{**ROW, "name": "Molten Projectiles", "manaCost": 500}, ROW]}
    me = SimpleNamespace(build=SimpleNamespace(call=call))
    assert Assumptions.main_upfront(me, main()) == {"Mana": pytest.approx(12.24, abs=0.01)}
    assert asked == [("useRates", {"indices": [1]})]
    assert Assumptions.main_upfront(me, main("Fireball")) == {} and len(asked) == 1  # (no read for other skills)
