"""TIME9 (AUDIT63 A63-18): a SIDE Elemental Sundering / Snipe gets the ailment gate the main one gets
(models.SIDE_AILMENT_SETS, Assumptions.side_ailment_sets), so the time ledger no longer pays it as if every use explodes."""
import pytest

from builder.search import assumptions as assumptions_mod
from builder.search import models


SETS = [{"label": "Pulse", "TotalDPS": 0.0}, {"label": "Cold", "TotalDPS": 150_000.0},
        {"label": "Fire", "TotalDPS": 120_000.0}, {"label": "Lightning", "TotalDPS": 100_000.0}]


class FakeBuild:
    def __init__(self, groups, uptimes, sets=SETS):
        self._groups, self.ailment_uptimes, self._sets, self.asked = groups, uptimes, sets, []

    def groups(self):
        return self._groups

    def call(self, what, **args):
        assert what == "setRates"
        self.asked.append(args)
        return {"sets": [{**x, "without": list(args.get("without") or [])} for x in self._sets]}


def side_group(index=5, name="Elemental Sundering", full=True, enabled=True, main=False):
    return {"index": index, "main": main, "enabled": enabled, "fullDPS": full, "mainActiveSkill": 1,
            "skills": [{"name": name}]}


def assumptions(build):
    a = object.__new__(assumptions_mod.Assumptions)
    a.build, a.mods = build, []
    return a


def found(*pairs):
    return [models.Skill(name=n, group=g, stat_set="Cold" if n == "Elemental Sundering" else "Icy Blast")
            for n, g in pairs]


def factor(mods):
    (mod,) = [m for m in mods if m.get("name") == "DPS" and m.get("type") == "MORE"]
    return 1 + mod["value"] / 100


def test_side_sundering_with_no_ailment_on_the_boss_deals_next_to_nothing():
    build = FakeBuild([side_group(3, "Glacial Lance", main=True), side_group()],
                      {"Frozen": 0.0, "Ignited": 0.0, "Shocked": 0.0})
    mods, notes = assumptions(build).side_ailment_sets(found(("Glacial Lance", 3), ("Elemental Sundering", 5)),
                                                       found(("Glacial Lance", 3))[0], set())
    assert factor(mods) == pytest.approx(models.AILMENT_FLOOR)
    assert all(m.get("skill") == "Elemental Sundering" for m in mods)
    assert "pressed beside the main skill" in notes[0]["label"]
    assert build.asked[0]["index"] == 5 and build.asked[0]["without"]  # (its rows read without its own line: GEM61)


def test_side_sundering_scales_with_the_boss_ailment_uptimes():
    build = FakeBuild([side_group()], {"Frozen": 0.5, "Ignited": 0.2, "Shocked": 0.0})
    mods, _ = assumptions(build).side_ailment_sets(found(("Elemental Sundering", 5)), None, set())
    assert factor(mods) == pytest.approx((150_000 * 0.5 + 120_000 * 0.2) / 150_000)


def test_left_alone_off_full_dps_disabled_or_the_main_or_switched_off(monkeypatch):
    up = {"Frozen": 0.0}
    for group in (side_group(full=False), side_group(enabled=False)):
        assert assumptions(FakeBuild([group], up)).side_ailment_sets(found(("Elemental Sundering", 5)), None,
                                                                    set()) == ([], [])
    # the main's own name: the main's block gates it (one mod a skill name)
    main = found(("Elemental Sundering", 2))[0]
    assert assumptions(FakeBuild([side_group()], up)).side_ailment_sets(found(("Elemental Sundering", 5)), main,
                                                                        set()) == ([], [])
    monkeypatch.setattr(models, "SIDE_AILMENT_SETS", False)
    assert assumptions(FakeBuild([side_group()], up)).side_ailment_sets(found(("Elemental Sundering", 5)), None,
                                                                        set()) == ([], [])


def test_two_side_groups_of_one_name_get_one_mod():
    build = FakeBuild([side_group(5), side_group(6)], {"Frozen": 0.5})
    mods, _ = assumptions(build).side_ailment_sets(found(("Elemental Sundering", 5), ("Elemental Sundering", 6)),
                                                   None, set())
    assert len(mods) == 1 and len(build.asked) == 1


def test_the_ledger_pays_the_gated_side_press_less_than_the_main():
    """A63-18's shape: the presses asked 191.7% of the fight. Its pay is its row's Full DPS (the gate's mod is in its
    useRates row now); at 1% of PoB's set it pays less than the main, which keeps the fight."""
    main = {"index": 3, "name": "Glacial Lance", "totalDPS": 220_000.0, "combinedDPS": 220_000.0}
    side = {"index": 5, "name": "Elemental Sundering", "totalDPS": 1_529.0, "combinedDPS": 1_529.0}
    twister = {"index": 4, "name": "Twister", "totalDPS": 30_870.0, "combinedDPS": 30_870.0}
    spent = [{"rate": side, "ratio": 1.0, "time": 1.0, "weight": 1_529.0, "full": 1_529.0},
             {"rate": twister, "ratio": 0.917, "time": 0.917, "weight": 30_870.0, "full": 30_870.0}]
    asks = models.TimeAsks(cuts=[], objective=0.0, free="")
    scales, _ = models.player_time_ledger([main, twister, side], main, spent, {}, [], asks)
    assert scales[models.MAIN_SHARE] == pytest.approx(1.0)
    assert scales["Elemental Sundering"] == pytest.approx(0.0) and scales["Twister"] == pytest.approx(0.0)


def test_the_ungated_pay_still_wins_the_fight_as_before():
    """The same ledger at PoB's ungated Sundering (A63-18's 152,921 a second) against a main that pays 0 (the probe's
    'Glacial Lance 0'): the press takes it all. The ledger's rule is unchanged; only its inputs are."""
    main = {"index": 3, "name": "Glacial Lance", "totalDPS": 0.0, "combinedDPS": 0.0}
    side = {"index": 5, "name": "Elemental Sundering", "totalDPS": 152_921.0, "combinedDPS": 152_921.0}
    spent = [{"rate": side, "ratio": 1.0, "time": 1.0, "weight": 152_921.0, "full": 152_921.0}]
    asks = models.TimeAsks(cuts=[], objective=0.0, free="")
    scales, _ = models.player_time_ledger([main, side], main, spent, {}, [], asks)
    assert scales[models.MAIN_SHARE] == pytest.approx(0.0) and scales["Elemental Sundering"] == pytest.approx(1.0)
