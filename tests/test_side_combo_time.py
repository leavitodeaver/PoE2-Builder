"""(TRAIN195, AUDIT112's A67-667, an OVERCOUNT) The Strikes that build a SIDE Combo skill's Combo take the player's time. Once
a two-handed weapon's own attack was back (U231), a side Tempest Bell's 4 Strikes a use came from it for free: 76% of the
fight charged to nobody (real PoB, POE2T37536). Now the main skill builds it when it Strikes; else usage.combo_seconds goes
into the press's PressCap.moving. Pure: stand-ins, no PoB."""
from __future__ import annotations

import pytest

from builder.search import models, usage as usage_mod
from builder.search.usage import Usage

BELL, OWN, WIND, FIST = "Tempest Bell", "Quarterstaff Strike", "Wind Blast", "Glacial Cascade"
RULES = {BELL: {"usageCondition": True, "stats": {"active_skill_required_number_of_combo_stacks": 4}}}
TYPES = {BELL: ["Attack", "Melee", "Slam"], OWN: ["Attack", "Melee"], WIND: ["Attack", "Melee"], FIST: ["Attack", "Slam", "Melee"]}


class Build:
    """Groups with PoB skill types, useRates speeds and the search's press choices."""

    def __init__(self, main: str, speeds: dict[str, float], choices: dict[str, float] | None = None, **row) -> None:
        self.ctx = type("Ctx", (), {"gems": {n: {"skillTypes": t, "support": False} for n, t in TYPES.items()}})()
        self.objective = type("Objective", (), {models.PRESS_CHOICES: dict(choices or {})})()
        self.speeds, self.row = speeds, row
        self.list = [{"index": i, "enabled": True, "main": n == main, "fullDPS": n in (main, BELL), "set1": True, "set2": True,
                      "source": "Default Attack" if n == OWN else None, "fromItem": n == OWN,
                      "gems": [{"name": n, "support": False, "enabled": True}]} for i, n in enumerate(speeds, 1)]

    def groups(self):
        return self.list

    def main_group(self):
        return next(g for g in self.list if g["main"])

    def call(self, name, **kwargs):
        if name == "useRates":
            return {"rates": [{"index": g["index"], "name": g["gems"][0]["name"], "speed": self.speeds[g["gems"][0]["name"]],
                               **(self.row if g["gems"][0]["name"] == OWN else {})}
                              for g in self.list if g["index"] in kwargs["indices"]]}
        return {"gems": RULES} if name == "usageRules" else {}


@pytest.fixture(autouse=True)
def fresh_rules(monkeypatch):
    monkeypatch.setattr(usage_mod, "_RULES", None)


def test_a_main_skill_that_strikes_builds_the_side_skills_combo_for_nothing():
    got = Usage(Build(WIND, {WIND: 0.6, BELL: 1.0, OWN: 0.83}), None)
    uses, _, builder = got.combo_rate(BELL, 4)
    assert builder == WIND and uses == pytest.approx(1 / (4 / 0.6 + 1))  # (the slower Strike, but it happens anyway)
    assert got.combo_seconds(BELL, 4) == 0.0


def _busy(build, share, bell, paid=1.0):
    """The last round's shares on a stand-in build: the main skill's, the Bell's presses' (with their Strikes) and what its Mana pays."""
    build.objective.press_scales, build.objective.busy = {WIND: share}, lambda: 0.0
    build.player_time_shares = {"presses": {f"{BELL} (group 2)": bell}, "uses": {}}
    build.main_cost_cut, build.main_cost_cut_charged = paid, paid
    return build


def test_the_main_skill_builds_only_with_the_strikes_it_has_time_and_mana_for():
    """(MISSING13, U245; A67-674: 0.15 Strikes a second were read as 0.49)"""
    speeds = {WIND: 0.6, BELL: 1.0}
    whole = Usage(Build(WIND, speeds), None).combo_rate(BELL, 4)[0]
    held = Usage(_busy(Build(WIND, speeds), 0.5, 0.1), None)
    uses = held.combo_rate(BELL, 4)[0]
    assert uses == pytest.approx(0.6 * whole) and held.combo_seconds(BELL, 4) == 0.0  # (60% of the fight is theirs)
    poor = Usage(_busy(Build(WIND, speeds), 0.9, 0.1, 0.5), None).combo_rate(BELL, 4)[0]
    assert poor == pytest.approx(1 / (4 / 0.3 + 1))  # (half its uses paid: half the Strikes)
    # its Strikes too far apart: the weapon's own attack builds it, or nothing does
    assert Usage(_busy(Build(WIND, speeds), 0.2, 0.0), None).combo_rate(BELL, 4) is None
    assert Usage(_busy(Build(WIND, {**speeds, OWN: 0.8}), 0.2, 0.0), None).combo_rate(BELL, 4)[2] == OWN


@pytest.mark.parametrize("chosen", [0.08, 0.11, 0.14, 0.5])
def test_a_bell_pressed_more_often_pays_the_missing_strikes(chosen):
    """The Strikes add up to 4 a Bell and the seconds to the room they share, whatever the search asks."""
    got = Usage(_busy(Build(WIND, {WIND: 0.6, BELL: 1.0, OWN: 1.2}, {BELL: chosen}), 0.7, 0.2), None)
    uses, _, builder = got.combo_rate(BELL, 4)
    paid = got.combo_seconds(BELL, 4) * uses  # (seconds a second of the weapon's own attack)
    alone, most = 0.9 / (4 / 0.6 + 1), 0.9 / (4 / 1.2 + 1)
    assert builder == WIND and uses == pytest.approx(min(max(chosen, alone), most))
    assert 0.6 * (0.9 - uses - paid) + 1.2 * paid == pytest.approx(4 * uses) and paid >= 0.0
    assert (paid > 0) == (chosen > alone)


def test_a_main_slam_leaves_the_strikes_to_the_weapon_and_they_take_time(monkeypatch):
    got = Usage(Build(FIST, {FIST: 1.0, BELL: 1.0, OWN: 0.8}), None)
    uses, _, builder = got.combo_rate(BELL, 4)
    assert builder == OWN and uses == pytest.approx(1 / (4 / 0.8 + 1))
    assert got.combo_seconds(BELL, 4) == pytest.approx(4 / 0.8)
    assert Usage(got.build, None).combo_seconds(BELL, 4) == pytest.approx(5.0)  # (asked on its own too)
    monkeypatch.setattr(usage_mod, "SIDE_COMBO_TIME", False)
    assert Usage(got.build, None).combo_seconds(BELL, 4) == 0.0


def test_a_main_skill_too_slow_to_keep_the_combo_leaves_it_to_a_faster_strike():
    got = Usage(Build(WIND, {WIND: 0.05, BELL: 1.0, OWN: 0.8}), None)
    assert got.combo_rate(BELL, 4)[2] == OWN and got.combo_seconds(BELL, 4) == pytest.approx(5.0)


def test_a_builder_pressed_for_itself_pays_its_own_strikes():
    """0.4 presses a second the search chose: over a Bell's 6 s they make 2.4 of its 4 Strikes; 1.6 are left to pay."""
    got = Usage(Build(FIST, {FIST: 1.0, BELL: 1.0, OWN: 0.8}, {OWN: 0.4}), None)
    assert got.combo_seconds(BELL, 4) == pytest.approx((4 - 0.4 * 6) / 0.8)


def test_a_builder_that_uses_itself_takes_no_time_and_the_main_skill_pays_its_own_way():
    assert Usage(Build(FIST, {FIST: 1.0, BELL: 1.0, OWN: 0.8}, triggered=True), None).combo_seconds(BELL, 4) == 0.0
    main = Usage(Build(BELL, {BELL: 1.0, OWN: 0.8}), None)
    assert main.combo_rate(BELL, 4)[2] == OWN and main.combo_seconds(BELL, 4) == 0.0


def test_the_press_model_takes_those_seconds_from_the_main_skill_and_says_so():
    rates = [{"index": 1, "name": FIST, "speed": 1.0, "totalDPS": 100.0},
             {"index": 2, "name": BELL, "speed": 1.0, "totalDPS": 100.0, "baseTime": 1.0}]
    free, paid = models.PressCap(0.1, "Combo: 4 x Strikes a use", 0.0, "MEDIUM"), models.PressCap(0.1, "Combo: 4 x Strikes a use", 5.0, "MEDIUM")
    model = lambda cap: models.press_model(rates, 1, {2}, None, {2: cap}, {BELL: 0.1})
    (before, _), (after, notes) = model(free), model(paid)
    assert before[FIST] - after[FIST] == pytest.approx(0.5)  # (0.1 uses a second x 5 s)
    assert any("after 5.00 s of the Strikes that build its Combo" in n["basis"] for n in notes)
