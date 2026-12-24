"""MECHR61 row 1: Pounce's wolves count at how many are alive, not at their limit all fight (models.WOLF_FIELD's note)."""
import math
import random

import pytest

from builder.search import models
from builder.search.models import Skill, wolves_alive

STATS = {"Speed": 1.0, "HitChance": 100}
MAIN = Skill("Ice Nova", group=1, spell=True, cast_time=0.8)
POUNCE = Skill("Pounce", group=2, attack=True, cast_time=1.0, cooldown=5.0)
PREDATOR = Skill("Predator's Mark", group=2, triggered=True)
WOLF = Skill("Summon Wolf", group=2, triggered=True, minion={"limit": 0}, level_stats={"number_of_wolves_allowed": 6})
SLASH = Skill("Cross Slash", group=3, attack=True, melee=True, cooldown=2.0)


def field(**kw):
    return {models.WOLF_FIELD: {"start": 1.0, "deaths": 0.2, "deaths_how": "the boss's hits", "seconds": 40.0, "slashes": 0.0,
                                "slashes_how": "no Cross Slash beside the main skill", **kw}}


def taken(mods):
    return sum(m["scale"] for m in mods if m["line"] == "Enemies you Mark take 1% increased Damage")


def played(limit, start, deaths, every, seconds, runs=4000):
    """The mean wolves alive in a fight played out death by death."""
    rng, total = random.Random(5), 0.0
    for _ in range(runs):
        ends = [rng.expovariate(deaths) for _ in range(start)]
        total += sum(min(e, seconds) for e in ends)
        now = every
        while now < seconds:
            ends = [e for e in ends if e > now]
            for _ in range(min(2, limit - len(ends))):
                ends.append(now + rng.expovariate(deaths))
                total += min(ends[-1], seconds) - now
            now += every
    return total / runs / seconds


def test_carried_in_wolves_die_one_by_one():
    assert wolves_alive(6, 6, 0.2, 0.0, 40.0) == pytest.approx(6 * (1 - math.exp(-8)) / 8)
    assert wolves_alive(6, 6, 0.0, 0.0, 40.0) == 6 and wolves_alive(6, 0, 0.2, 0.0, 40.0) == 0


@pytest.mark.parametrize("limit, start, deaths, every, seconds", [(6, 6, 0.2, 8.0, 40.0), (6, 0, 0.05, 8.0, 60.0), (4, 4, 1.0, 5.0, 30.0)])
def test_the_mean_matches_a_fight_played_out(limit, start, deaths, every, seconds):
    assert wolves_alive(limit, start, deaths, every, seconds) == pytest.approx(played(limit, start, deaths, every, seconds), rel=0.03)


def test_a_long_fight_settles():
    whole = wolves_alive(6, 6, 0.2, 8.0, 100_000.0)
    assert whole == pytest.approx(wolves_alive(6, 0, 0.2, 8.0, 100_000.0), rel=1e-3)


def test_wolves_nobody_brings_back_fade():
    mods, notes = models.mark_model([MAIN, POUNCE, PREDATOR, WOLF], {**STATS, **field()}, MAIN, [], 2.0)
    alive = wolves_alive(6, 6, 0.2, 0.0, 40.0)
    assert notes[0]["full_dps"]["Summon Wolf"] == pytest.approx(alive) and alive < 1
    assert taken(mods) == pytest.approx(3 * (alive + 1), abs=1e-3)  # (you and the wolves alive)
    assert "none back" in notes[0]["basis"] and "the old reading: 6" in notes[0]["basis"]


def test_a_cross_slash_not_pressed_summons_none():
    skills = [MAIN, POUNCE, PREDATOR, WOLF, SLASH]
    idle = models.mark_model(skills, {**STATS, **field(slashes_how="Cross Slash is in the build but not pressed")}, MAIN, [], 2.0)[1][0]
    assert idle["full_dps"]["Summon Wolf"] == pytest.approx(wolves_alive(6, 6, 0.2, 0.0, 40.0))


def test_a_pressed_cross_slash_summons_two_a_pounce_and_eats_the_mark():
    skills = [MAIN, POUNCE, PREDATOR, WOLF, SLASH]
    mods, notes = models.mark_model(skills, {**STATS, **field(slashes=0.25, slashes_how="pressed")}, MAIN, [], 2.0)
    alive = wolves_alive(6, 6, 0.2, 8.0, 40.0)  # (one Activation a Pounce, every 8 s, not one a Cross Slash)
    assert notes[0]["full_dps"]["Summon Wolf"] == pytest.approx(alive)
    assert taken(mods) == pytest.approx(3 * (alive + 1) * 4 / 8, abs=1e-3)  # (consumed 4 s after each Pounce)
    slow = models.mark_model(skills, {**STATS, **field(slashes=0.05, slashes_how="pressed")}, MAIN, [], 2.0)[1][0]
    assert slow["full_dps"]["Summon Wolf"] == pytest.approx(wolves_alive(6, 6, 0.2, 20.0, 40.0))


def test_beside_another_mark_and_with_a_mark_in_pounce():
    sniper = Skill("Sniper's Mark", group=4, cast_time=0.5)
    note = models.mark_model([MAIN, sniper, POUNCE, PREDATOR, WOLF], {**STATS, "CritChance": 20, **field()}, MAIN, [], 2.0)[1][0]
    assert note["label"].startswith("Sniper's Mark") and note["full_dps"]["Summon Wolf"] == pytest.approx(wolves_alive(6, 6, 0.2, 0.0, 40.0))
    socketed = Skill("Sniper's Mark", group=2, cast_time=0.5, triggered=True)
    note = models.mark_model([MAIN, POUNCE, socketed, PREDATOR, WOLF], {**STATS, "CritChance": 20, **field()}, MAIN, [], 2.0)[1][0]
    assert note["full_dps"]["Summon Wolf"] == 0


def test_no_pounce_no_wolves_and_none_carried_in():
    note = models.mark_model([MAIN, PREDATOR, WOLF], {**STATS, **field()}, MAIN, [], 2.0)[1][0]
    assert note["full_dps"] == {"Summon Wolf": 0}
    note = models.mark_model([MAIN, POUNCE, PREDATOR, WOLF], {**STATS, **field(start=0.0)}, MAIN, [], 2.0)[1][0]
    assert note["full_dps"]["Summon Wolf"] == 0


def main_pounce(share, monkeypatch=None, **kw):
    """Pounce as the main skill, used `share` of its once per 5 s, with a side Cross Slash pressed 0.5 times a second."""
    stats = {"Speed": 0.2, "HitChance": 100, "_main_share": share, **field(**{"slashes": 0.5, "slashes_how": "pressed", **kw})}
    return models.mark_model([POUNCE, PREDATOR, WOLF, SLASH], stats, POUNCE, [], 2.0)


def test_a_main_pounce_brings_wolves_back_at_the_uses_its_mana_pays():
    """MECHR67 (ROLES18, POE2T37500: an OVERCOUNT): Pounce the main skill marks the boss once a paid use, not once per 8 s."""
    full, poor = main_pounce(1.0)[1][0], main_pounce(0.037)[1][0]
    assert full["full_dps"]["Summon Wolf"] == pytest.approx(wolves_alive(6, 6, 0.2, 5.0, 40.0))  # (each use marks it)
    assert poor["full_dps"]["Summon Wolf"] == pytest.approx(wolves_alive(6, 6, 0.2, 5.0 / 0.037, 40.0))
    assert poor["full_dps"]["Summon Wolf"] < full["full_dps"]["Summon Wolf"] / 2
    assert "Pounce" not in full["full_dps"] and "your main skill" in poor["basis"]
    assert taken(main_pounce(0.037)[0]) < taken(main_pounce(1.0)[0]) / 5  # (consumed 2 s after each of the fewer uses)


def test_a_main_pounce_nothing_pays_for_never_marks_the_boss():
    mods, notes = main_pounce(0.0, start=0.0)
    assert notes[0]["full_dps"]["Summon Wolf"] == 0 and taken(mods) == 0 and notes[0]["value"] == 0


def test_a_main_pounce_applies_the_mark_socketed_in_it_at_its_paid_uses():
    freezing = Skill("Freezing Mark", group=2, cast_time=0.5, cooldown=0.5, triggered=True)

    def buff(share):
        stats = {"Speed": 0.2, "HitChance": 100, "FreezeBuildupAvg": 50, "_main_share": share}
        return models.mark_model([POUNCE, freezing], stats, POUNCE, [], 2.0)[1][0]["basis"]
    assert "one a use" not in buff(1.0) and "marked 100% of the time" in buff(1.0)  # (8 s, applied every 5 s)
    assert "marked 16% of the time" in buff(0.1)  # (8 s of every 50)
    paid = [models.mark_activations(freezing, [POUNCE, freezing], {"Speed": 0.2, "HitChance": 100, "FreezeBuildupAvg": 400,
                                                                   "_main_share": share}, main=POUNCE)[0] for share in (1.0, 0.1)]
    assert 0 < paid[1] < paid[0]


def test_a_side_pounce_held_by_its_costs_marks_and_summons_less_but_still_asks_the_same():
    skills = [MAIN, POUNCE, PREDATOR, WOLF, SLASH]
    pressed = {"slashes": 0.25, "slashes_how": "pressed"}
    whole = models.mark_model(skills, {**STATS, **field(**pressed)}, MAIN, [], 2.0)
    held = models.mark_model(skills, {**STATS, **field(**pressed, pounce_fit=0.1)}, MAIN, [], 2.0)
    assert held[1][0]["full_dps"]["Summon Wolf"] == pytest.approx(wolves_alive(6, 6, 0.2, 80.0, 40.0))
    assert taken(held[0]) < taken(whole[0]) / 5 and "10.0% of those uses" in held[1][0]["basis"]
    # what it asks for doesn't move with what it gets, so the next pass finds the same share
    assert held[1][0][models.MARK_PRESSES_KEY] == whole[1][0][models.MARK_PRESSES_KEY] == {"Pounce": pytest.approx(1 / 8)}
    lines = [{"text": "Enemies you Mark take 10% increased Damage"}]
    note = models.mark_model(skills, {**STATS, **field(pounce_fit=0.1)}, MAIN, lines, 2.0)[1][1]
    assert note["value"] == pytest.approx(0.1)  # (8 s of every 80)


def test_the_marks_old_pace_stays_behind_its_switch(monkeypatch):
    monkeypatch.setattr(models, "MAIN_MARK_PACE", False)
    assert main_pounce(0.037)[1][0]["full_dps"]["Summon Wolf"] == pytest.approx(wolves_alive(6, 6, 0.2, 8.0, 40.0))


def test_the_old_reading_stays_behind_its_switch(monkeypatch):
    monkeypatch.setattr(models, "WOLVES_ALIVE", False)
    note = models.mark_model([MAIN, POUNCE, PREDATOR, WOLF], {**STATS, **field()}, MAIN, [], 2.0)[1][0]
    assert note["full_dps"]["Summon Wolf"] == 6
