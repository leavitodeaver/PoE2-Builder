"""MECHR64 for TRAIN191 (AUDIT108 A67-544, an OVERCOUNT): a Null Trap outside Full DPS Engulfed the boss for Shadow Extraction free of time and
Mana. Pure: a stand-in build."""
from types import SimpleNamespace

import pytest

from builder.preview import duplicity as dup
from builder.preview import skills as ps
from builder.search import assumptions, conditions, models, press_charge

MAIN = SimpleNamespace(name="Shadow Extraction")
TRAP = {"index": 2, "enabled": True, "fullDPS": False, "fromItem": False, "mainActiveSkill": 1,
        "gems": [{"name": "Null Trap", "enabled": True, "support": False}],
        "skills": [{"name": "Null Trap", "id": "NullTrapPlayer"}, {"name": "Grasp of Darkness", "id": "EngulfedInDarknessPlayer"},
                   {"name": "Null Trap", "id": "NullTrapThrowPlayer"}]}
ROWS = [{"index": 2, "name": "Null Trap", "skillId": "NullTrapPlayer", "speed": 0.2, "cooldown": 5, "castRate": 1.295, "manaCost": 0},
        {"index": 2, "name": "Grasp of Darkness", "skillId": "EngulfedInDarknessPlayer", "speed": 0},
        {"index": 2, "name": "Null Trap", "skillId": "NullTrapThrowPlayer", "speed": 0.2, "cooldown": 5, "castRate": 1.174, "manaCost": 53}]


class _Build:
    def __init__(self, trap=None, types=("Attack", "Trapped", "Cooldown")):
        self.trap = {**TRAP, **(trap or {})}
        self.ctx = SimpleNamespace(gems={"Null Trap": {"skillTypes": list(types), "support": False}}, all_gems={})
        self.objective = SimpleNamespace(full=True, press_scales={}, upkeep_rates={})
        self.stats, self.press_actives = {}, {}

    def groups(self):
        return [{"index": 1, "enabled": True, "fullDPS": True, "gems": [{"name": "Shadow Extraction", "enabled": True}],
                 "skills": [{"name": "Shadow Extraction", "id": "ShadowExtractionPlayer"}]}, self.trap]

    def main_group(self):
        return self.groups()[0]

    def call(self, what, **kw):
        if what == "groups":
            return {"groups": self.groups(), "mainSocketGroup": 1}
        if what == "useRates":
            return {"rates": [dict(ROWS[(kw.get("actives") or [1] * 9)[kw["indices"].index(2)] - 1])]} if 2 in kw["indices"] else {"rates": []}
        if what == "activeSkills":
            return {"skills": [{"group": 2, "name": "Null Trap", "skillId": "NullTrapPlayer", "triggered": True},
                               {"group": 2, "name": "Grasp of Darkness", "skillId": "EngulfedInDarknessPlayer", "triggered": True, "disabled": True},
                               {"group": 2, "name": "Null Trap", "skillId": "NullTrapThrowPlayer"}]}
        return {}


@pytest.fixture(autouse=True)
def _alone(monkeypatch):
    monkeypatch.setattr(models, "immobilise_rate", lambda stats, events: (0.0, "none"))
    monkeypatch.setattr(ps, "extraction_ratios", lambda build: (1.5, 0.545, "stub levels"))


def _model(build, speed=0.67, more=None):
    press_charge.reset(build)
    mods, notes, added = ps.skill_model(build, MAIN, {"Speed": speed, "AverageHit": 35.0, **(more or {})})
    time = sum(m["value"] for m in mods if m.get(models.PLAYER_TIME_KEY) == "Null Trap's throws")
    return time, press_charge.own(build, "Null Trap"), added, {n["label"].split("*")[0]: n for n in notes}


def test_an_unticked_trap_is_paid_for_in_time_and_in_mana():
    build = _Build()
    time, own, added, notes = _model(build)
    busy = 0.2 / 1.174
    assert time == pytest.approx(-100 * busy, abs=0.001) and own.uses == pytest.approx(0.2)
    spend, how = assumptions.side_mana_spend(build, {})
    assert spend == pytest.approx(53 * 0.2) and "its own model" in how  # (its throw's Mana, not its trap's 0)
    # the explosions count at the uses the throws leave: 0.2 Engulfs x 3 Consumes cover all 0.556 uses a second
    assert added == pytest.approx(0.67 * (1 - busy) * 35.0 * 0.545)
    assert "Null Trap thrown for Shadow Extraction's Engulfs" in notes


def test_the_trap_is_not_thrown_where_its_time_costs_more_than_it_gives():
    build = _Build()
    time, own, added, notes = _model(build, speed=8.0)  # (7.5% of 8 uses a second find an Engulf, for 17% of the fight)
    assert time == 0 and own is None and added == 0 and dup.null_trap_rate(build, build.trap)[0] == 0
    # (said to nobody: the search's own trial of ticking the group still reads the trap's damage for its time)
    assert notes["Null Trap thrown for Shadow Extraction's Engulfs"]["value"] == "not thrown"
    assert "0% of uses" in notes["Shadow Extraction's second hit and Backstab"]["basis"]
    assert assumptions.side_mana_spend(build, {})[0] == 0
    assert ps.null_trap_worth(0.2, 0.2, 0.85, 0.67, 1.5, 0.545)[0] and not ps.null_trap_worth(0.2, 0.2, 0.85, 8.0, 1.5, 0.545)[0]
    assert not ps.null_trap_worth(1.2, 0.2, 0.85, 0.67, 1.5, 0.545)[0]  # (another maker already Engulfs for every use)


@pytest.mark.parametrize("income, thrown", [(1000.0, True), (30.0, True), (12.0, False), (4.0, False), (0.0, False)])
def test_the_throws_mana_is_weighed_from_the_same_state(income, thrown):
    """A67-551 (an UNDERCOUNT, and never at rest at 90% less Mana Regeneration): with 53 Mana a throw and 20 a use, the trap
    is thrown where the uses its Mana takes are worth less than its Backstabs and explosions, whatever the last pass did."""
    seen = set()
    for before in (0.0, 0.2):
        build = _Build()
        dup.set_throws(build, before)
        setattr(build, dup.MANA_PAY, (income, 20.0))
        time, own, added, notes = _model(build)
        assert (own is not None) is thrown and (time < 0) is thrown
        seen.add((round(time, 6), round(added, 6)))
        setattr(build, dup.MANA_PAY, (income, 20.0))
        again = _model(build)
        assert (round(again[0], 6), round(again[2], 6)) in seen
    assert len(seen) == 1


def test_the_mana_is_weighed_on_the_uses_there_is_time_for():
    """Real PoB (POE2T37261; 60% less Mana Regeneration): 0.673 uses a second at 82 Mana, 18.27 Mana a second, 53 a throw. The
    model's uses held the last pass's Mana cut (a third of them), so both choices read as paid in full and the trap was
    thrown for 11.2 DPS where not throwing it gives 15.9."""
    for cut in (0.33, 0.17, 1.0):
        build = _Build()
        setattr(build, dup.MANA_PAY, (18.27, 82.0))
        time, own, _added, notes = _model(build, speed=0.673, more={"_main_share": cut, dup.TIME_SHARE: 1.0})
        assert (time, own) == (0, None) and notes["Null Trap thrown for Shadow Extraction's Engulfs"]["value"] == "not thrown"
        setattr(build, dup.MANA_PAY, (45.8, 82.0))  # (no less Regeneration: thrown, 51.3 DPS against 39.8)
        assert _model(build, speed=0.673, more={"_main_share": cut, dup.TIME_SHARE: 1.0})[1] is not None
    build = _Build()
    assert dup.extraction_asked(build, {"Speed": 2.0, dup.TIME_SHARE: 0.5}, 0.3) == 0.3  # (no Mana read: as before)
    setattr(build, dup.MANA_PAY, (18.27, 82.0))
    assert dup.extraction_asked(build, {"Speed": 2.0, dup.TIME_SHARE: 0.5}, 0.3) == 1.0
    assert dup.extraction_asked(build, {"Speed": 2.0}, 0.3) == 0.3


def test_the_paid_share_is_the_income_over_the_uses_cost():
    build = _Build()
    assert dup.extraction_paid(build, 0.67) == 1.0  # (nothing read: as before)
    setattr(build, dup.MANA_PAY, (10.0, 20.0))
    assert dup.extraction_paid(build, 1.0) == pytest.approx(0.5) and dup.extraction_paid(build, 1.0, 4.0) == pytest.approx(0.3)
    assert dup.extraction_paid(build, 1.0, 50.0) == 0.0 and dup.extraction_paid(build, 0.25) == 1.0
    dup.set_throws(build, 0.2)
    assert dup.throw_mana(build, build.trap) == pytest.approx(53 * 0.2) and dup.throw_mana(build, None) == 0.0


@pytest.mark.parametrize("trap, types, why", [
    ({"fullDPS": True}, ("Attack",), "in Full DPS: the press model charges it"),
    ({"enabled": False}, ("Attack",), "switched off"),
    ({}, ("Attack", assumptions.PRESSED_TOTEM), "a totem throws it")])
def test_nobody_else_is_charged_twice(trap, types, why):
    build = _Build(trap, types)
    time, own, _added, _notes = _model(build)
    assert time == 0 and own is None, why


def test_another_mains_trap_stays_the_kept_up_rounds(monkeypatch):
    monkeypatch.setattr(ps, "SHADOW_EXTRACTION", "somebody else")
    build = _Build()
    assert _model(build)[:2] == (0, None) and assumptions.side_mana_spend(build, {})[0] == 0  # (nobody throws it: no Mana)
    build.objective.upkeep_rates = {"Null Trap": 0.2}  # (Search.upkeep_round charges its time: its Mana comes with it)
    assert assumptions.side_mana_spend(build, {})[0] == pytest.approx(53 * 0.2)


def test_the_darkness_counts_the_same_uses(monkeypatch):
    build = _Build()
    _model(build)
    booms, _how = ps.main_extraction_booms(build, MAIN, {"Speed": 0.67})
    assert booms == pytest.approx(0.67 * (1 - 0.2 / 1.174))  # (every use left finds an Engulf: 0.6 Consumes a second)


def test_the_kept_up_row_is_the_throws():
    build = _Build()
    assert assumptions.press_places(build, build.groups()) == {2: 3}
    assert assumptions.press_places(build, build.groups(), {"Cluster Trap"}) == {}
    build.trap = {**TRAP, "mainActiveSkill": 3}
    assert assumptions.press_places(build, build.groups()) == {}  # (already on the skill you press)


def test_the_rate_every_reader_gets_is_the_one_paid(monkeypatch):
    build = _Build()
    monkeypatch.setattr(conditions, "skill_use_rate", lambda row, choices=None: (0.2, "stub", False))
    dup.set_throws(build, 0.0)
    assert dup.null_trap_rate(build, build.trap)[0] == 0 and dup.null_trap_rate(build, build.trap, asked=True)[0] == 0.2
