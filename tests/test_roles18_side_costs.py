"""(ROLES18 for TRAIN191, OVERCOUNTS) Two costs a side skill never paid: its Mana by the minute while channelled, and its Energy
Shield (assumptions.SIDE_POOL_COSTS' note). No PoB."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models, objective, press_charge
from builder.search.assumptions import side_mana_spend
from tests.test_model25_cap_children import _Build

GROUPS = [{"index": 1, "enabled": True, "gems": [{"name": "Spark"}], "skills": [{"name": "Spark"}]},
          {"index": 2, "enabled": True, "gems": [{"name": "Side"}], "skills": [{"name": "Side"}]}]
KEY = models.press_uses_key(2, "Side")


def spend(row, field="manaCost", uses=0.5):
    build = _Build({}, GROUPS, {(2, 1): {"index": 2, "name": "Side", **row}})
    return side_mana_spend(build, {}, granted={KEY: uses}, owned={}, field=field)


def test_a_side_channel_pays_its_cost_by_the_minute():
    # 49.3 Mana a second channelled, 0.8 s a press, half a press a second (before: 0, PoB's ManaCost being empty)
    row = {"manaCost": 0.0, "manaPerSecond": 49.3, "speed": 1.25, "channelCost": True}
    total, how = spend(row)
    assert total == pytest.approx(49.3 * 0.8 * 0.5) and "49.3 Mana a second channelled, 0.80 s a press" in how
    # used nonstop it is PoB's own rate
    assert spend(row, uses=1.25)[0] == pytest.approx(49.3)
    # an upfront part comes on top, once a press (Volcano)
    assert spend({**row, "manaCost": 73.0})[0] == pytest.approx((73.0 + 49.3 * 0.8) * 0.5)
    # and in Life where a line makes it cost Life
    assert spend({**row, "lifePerSecond": 20.0}, field="lifeCost")[0] == pytest.approx(20.0 * 0.8 * 0.5)


def test_a_channel_on_a_cooldown_pays_for_the_time_it_channels():
    # PoB's Speed is once a 10 s cooldown; a press takes 1 / castRate = 0.5 s of it
    row = {"manaCost": 0.0, "manaPerSecond": 60.0, "speed": 0.1, "cooldown": 10.0, "castRate": 2.0, "channelCost": True}
    assert spend(row, uses=0.1)[0] == pytest.approx(60.0 * 0.5 * 0.1)


def test_other_rows_and_the_switch_read_as_before(monkeypatch):
    plain = {"manaCost": 5.0, "manaPerSecond": 15.0, "speed": 3.0}
    assert spend(plain)[0] == pytest.approx(2.5)  # (an ordinary skill: its per-second field is its cost x its speed)
    row = {"manaCost": 0.0, "manaPerSecond": 49.3, "speed": 1.25, "channelCost": True}
    assert spend({**row, "itemTriggered": True})[0] == 0.0  # (an item line's trigger channels nothing)
    monkeypatch.setattr(assumptions, "SIDE_POOL_COSTS", False)
    assert spend(row)[0] == 0.0


def test_energy_shield_is_read_as_life_is():
    total, how = spend({"manaCost": 5.0, "esPerSecond": 30.0, "speed": 3.0}, field="esCost")
    assert total == pytest.approx(10.0 * 0.5) and "10.0 Energy Shield x 0.5/s" in how


def cap(monkeypatch, es, uses=0.05, stats=None, on=True):
    """mana_cap with one side skill of `es` Energy Shield a use: (the notes, the build)."""
    monkeypatch.setattr(press_charge, "PAY_ORDER", True)
    monkeypatch.setattr(assumptions, "SIDE_POOL_COSTS", on)
    monkeypatch.setattr(assumptions, "named_mains", lambda request: [])
    monkeypatch.setattr(assumptions.Assumptions, "press_mana", lambda self, main, found=None, skip=None: (0.0, ""))

    def press_es(self, skip_groups=None, rows=None, uses=None, infos=None):
        if es <= 0:
            return 0.0, ""
        rows.append(("Blessing of Lunaris", es * EACH[0]))
        uses.append(EACH[0])
        infos.append({"index": 2, "name": "Blessing of Lunaris"})
        return es * EACH[0], "Blessing of Lunaris"

    EACH = [uses]
    monkeypatch.setattr(assumptions.Assumptions, "press_es", press_es)
    build = SimpleNamespace(stats={"ManaPerSecondCost": 1.0, "ManaRegenRecovery": 19.4, "CombinedDPS": 100.0, **(stats or {})},
                            call=lambda m, **kw: {"lines": []}, player_time_shares={},
                            objective=SimpleNamespace(press_scales={}, busy=lambda: 0.0), ctx=SimpleNamespace(gems={}, request=None))
    _mods, notes = assumptions.Assumptions.mana_cap(SimpleNamespace(build=build, mods=[]), models.Skill("Spark", group=1), {})
    return notes, build


def test_an_energy_shield_cost_is_held_to_its_income(monkeypatch):
    # 263 a use, once every 20 s: 13.15 a second against 5 of regeneration and no Recharge
    notes, build = cap(monkeypatch, 263.0, stats={"EnergyShieldRegenRecovery": 5.0})
    assert build.press_mana_held == {"Blessing of Lunaris": pytest.approx(5.0 / 13.15)}
    assert any("Energy Shield costs held" in n["label"] for n in notes)
    # enough of it, no such cost, and the switch off: nothing held
    for es, stats, on in ((263.0, {"EnergyShieldRegenRecovery": 20.0}, True), (0.0, {}, True), (263.0, {}, False)):
        notes, build = cap(monkeypatch, es, stats=stats, on=on)
        assert not getattr(build, "press_mana_held", None) and not notes


def test_the_recharge_between_uses_pays_too(monkeypatch):
    # no hits on you: with a 2 s delay and a use every 20 s (taken as random) it runs e^(-0.1) of the fight
    monkeypatch.setattr(objective, "boss_taken", lambda stats, every=None: ({t: 0.0 for t in objective.RECOVERY_DAMAGE_TYPES}, 0.0, 1.0))
    seen = {"EnergyShieldRecharge": 100.0, "EnergyShieldRechargeDelay": 2.0}
    assert objective.es_recharge(seen, 0.0)[1] == pytest.approx(1.0)
    assert objective.es_recharge(seen, 0.0, 0.05)[1] == pytest.approx(2.718281828 ** -0.1)
    notes, build = cap(monkeypatch, 263.0, stats=seen)
    assert not build.press_mana_held and not notes


def test_the_hold_goes_when_the_cost_goes(monkeypatch):
    _notes, build = cap(monkeypatch, 263.0, stats={"EnergyShieldRegenRecovery": 5.0})
    monkeypatch.setattr(assumptions.Assumptions, "press_es", lambda self, *a, **k: (0.0, ""))
    assumptions.Assumptions.mana_cap(SimpleNamespace(build=build, mods=[]), models.Skill("Spark", group=1), {})
    assert not build.press_mana_held
