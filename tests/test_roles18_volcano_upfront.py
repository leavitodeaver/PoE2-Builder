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
    assert models.volcano_upfront(main("Oil Barrage"), {**ROW, "name": "Oil Barrage"}) == {}  # (its own: below)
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


# --- Oil Barrage (models.OIL_UPFRONT): 41 Mana a plain use beside 40.5 a second at level 20 -----------------------------
OIL = {"name": "Oil Barrage", "manaCost": 41, "lifeCost": 0, "manaPerSecond": 40.5, "channelCost": True, "speed": 3.6}


def test_a_plain_oil_barrage_pays_its_upfront_mana_once_a_use():
    # a use is the 350% wind-up and one group: 4.5 attack times
    assert models.oil_upfront(main("Oil Barrage"), OIL, 0.0) == {"Mana": pytest.approx(41 * 3.6 / 4.5)}
    assert models.oil_upfront(main("Oil Barrage"), OIL, 0.75) == {"Mana": pytest.approx(41 * 3.6 / 4.5 / 4)}
    assert models.oil_upfront(main("Oil Barrage"), OIL, 1.0) == {}  # (all Empowered: a held channel)
    assert models.oil_upfront(main(), OIL, 0.0) == {} == models.oil_upfront(main("Oil Barrage", triggered=True), OIL, 0.0)


@pytest.mark.parametrize("projectiles, share", [(3, 0.0), (5, 0.0), (5, 0.4)])
def test_its_uses_are_the_same_with_the_volley_line_in_pob(projectiles, share):
    """oil_barrage_volley_model's line turns PoB's Speed into hits a second: the uses read through it are the same."""
    skill = models.Skill("Oil Barrage", group=1, attack=True)
    sets = [{"label": "Base", "TotalDPS": 100.0}, {"label": "Empowered", "TotalDPS": 140.0}]
    mods, _ = models.oil_barrage_volley_model(skill, {"ProjectileCount": projectiles}, sets, share)
    line = next(m for m in mods if m["name"] == "SkillAttackTime")
    held = {**OIL, "speed": 3.6 / (1 + line["value"] / 100)}
    assert held["speed"] != pytest.approx(3.6)
    assert models.oil_plain_uses(held, share, mods) == pytest.approx(3.6 * (1 - share) / 4.5)


def test_the_cap_reads_the_empowered_share_the_models_published():
    me = SimpleNamespace(build=SimpleNamespace(call=lambda method, **args: {"rates": [OIL]}, oil_empowered_share=0.5), mods=[])
    assert Assumptions.main_upfront(me, main("Oil Barrage")) == {"Mana": pytest.approx(16.4)}
