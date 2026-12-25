"""MISSING6 (U158 and the finds beside it; UNDERCOUNTS): your own melee skills that Hit several times in one use. Whirling
Assault lands 8, Rapid Assault five Normal Strikes and its Final Strike, Bloodied Blade two Strikes (three with two swords),
Charged Slash's Readied Spin three (five). Path of Building scores one. Pure: stand-ins; real Path of Building waits for the
manager's word."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import conditions, mechr1, models, strikes
from builder.search.models import Skill

RAPID_SETS = [{"label": "Normal Strikes", "TotalDPS": 78.0, "Speed": 0.6}, {"label": "Final Strike", "TotalDPS": 312.0, "Speed": 0.6},
              {"label": "Explosion", "TotalDPS": 546.0, "Speed": 0.6}]


def _dps(mods, names=("DPS", "Damage")):
    out = 1.0
    for m in mods:
        if m.get("name") in names and m.get("type") == "MORE" and not m.get("keywordFlags"):
            out *= 1 + m["value"] / 100
    return out


def _data(mods):
    return {m["key"]: m["value"] for m in mods if m.get("kind") == "SkillData"}


def test_whirling_assault_lands_eight_hits():
    sets = [{"label": "Whirling Assault", "TotalDPS": 1000.0, "Speed": 0.5}]
    mods, notes = strikes.lines("Whirling Assault", "Whirling Assault", sets)
    assert _dps(mods) == pytest.approx(8.0)
    data = _data(mods)
    assert data[models.SPREAD_KEY] == 8.0 and data[models.SPREAD_LIFE_KEY] == pytest.approx(0.61 / 0.5)
    assert "x4.5" in notes[0]["basis"] and notes[0]["confidence"] == "MEDIUM"  # (the one-sided reading is a row)
    # (its uses a second stay PoB's: no time cut, no more uses, and no "together" Hits a use)
    assert models.hit_cut_of(mods, None, "Whirling Assault") in (None, 1.0)
    assert models.hits_per_use_of(mods, None, "Whirling Assault") is None


def test_its_hits_reach_the_on_hit_readers():
    stats = {"Speed": 0.5, "HitChance": 100, "CritChance": 50, models.SPREAD_HITS: 8.0, models.SPREAD_LIFE: 1.22}
    assert models.hits_per_second(stats) == pytest.approx(4.0)
    assert models.crits_per_second(stats) == pytest.approx(2.0)
    # (what a Hit leaves for 4 s is always up: the next spin comes before it ends)
    assert models.spread_window(stats, 4.0) == 1.0


def test_switched_off_and_forbidden(monkeypatch):
    sets = [{"label": "Whirling Assault", "TotalDPS": 1000.0, "Speed": 0.5}]
    assert strikes.lines("Whirling Assault", "Whirling Assault", sets, forbidden={strikes.ENTRY}) == ([], [])
    assert strikes.lines("Shred", "Fast Strikes", sets) == ([], [])
    monkeypatch.setenv(strikes.SWITCH, "0")
    assert strikes.lines("Whirling Assault", "Whirling Assault", sets) == ([], [])
    assert strikes.count("Bloodied Blade", "Strikes") == 1.0


@pytest.mark.parametrize("scored", ["Normal Strikes", "Final Strike", "Explosion"])
def test_rapid_assault_scores_all_six_stabs(scored):
    # five Normal Strikes and the Final Strike: 5 x 78 + 312 = 702, whichever set the search has picked
    main = Skill("Rapid Assault", 1, attack=True, melee=True, stat_set=scored)
    own = next(s["TotalDPS"] for s in RAPID_SETS if s["label"] == scored)
    mods, notes = models.detonated_set_model(main, scored, RAPID_SETS, 0.6, 0.0, "no Detonator")
    steer = models.FIRESTORM_BOLTS_MARGIN if scored == "Explosion" else 1.0
    assert own * _dps(mods) == pytest.approx(702.0 * steer, rel=1e-3)
    assert "5 x Normal Strikes + Final Strike" in notes[0]["basis"]
    assert notes[0]["set_shares"]["Normal Strikes"] == 5.0 and notes[0]["set_shares"]["Final Strike"] == 1.0


def test_an_unfed_explosion_set_keeps_one_stab_a_hit():
    # (scored on the Explosion with no Detonator the Hit itself is one Final Strike's, so its Bleeding is too)
    main = Skill("Rapid Assault", 1, attack=True, melee=True, stat_set="Explosion")
    mods, notes = models.detonated_set_model(main, "Explosion", RAPID_SETS, 0.6, 0.0, "no Detonator")
    assert _dps(mods, ("Damage",)) == pytest.approx(312.0 / 546.0 * models.FIRESTORM_BOLTS_MARGIN, rel=1e-4)
    assert _dps(mods, ("DPS",)) == pytest.approx(702.0 / 312.0, rel=1e-4)
    assert notes[0]["strikes"] == pytest.approx(2.25)


def test_a_detonated_spearhead_comes_on_top():
    main = Skill("Rapid Assault", 1, attack=True, melee=True, stat_set="Final Strike")
    mods, _ = models.detonated_set_model(main, "Final Strike", RAPID_SETS, 0.6, 9.0, "a Detonator")
    assert 312.0 * _dps(mods) == pytest.approx(702.0 + 546.0, rel=1e-3)


def test_its_hits_are_counted_at_the_scored_size():
    # 702 of damage in Hits of 312: 2.25, never the six at the Final Strike's size; scored on a Normal Strike, at most the six
    assert _data(strikes.spread("Rapid Assault", 2.25, 0.6))[models.SPREAD_KEY] == 2.25
    assert _data(strikes.spread("Rapid Assault", 9.0, 0.6))[models.SPREAD_KEY] == 6.0
    assert strikes.spread("Rapid Assault", 0.0, 0.6) == []


def _bloodied(share, scored="Strikes", hits=2.0):
    sets = [{"label": "Strikes", "TotalDPS": 100.0, "Speed": 1.0}, {"label": "Explosion", "TotalDPS": 300.0, "Speed": 1.0}]
    main = Skill("Bloodied Blade", 1, attack=True, melee=True, stat_set=scored)
    return models.shock_set_model(main, scored, sets, share, "how", hits=hits)


def test_bloodied_blade_strikes_twice_and_explodes_once():
    mods, notes = _bloodied(0.25)
    assert 100.0 * _dps(mods) == pytest.approx(2 * 100.0 + 0.25 * 300.0)
    assert "2 x Strikes 200" in notes[0]["basis"] and notes[0]["set_shares"] == {"Strikes": 2.0, "Explosion": 0.25}
    assert 300.0 * _dps(_bloodied(0.25, "Explosion")[0]) == pytest.approx(275.0, rel=1e-3)
    assert 100.0 * _dps(_bloodied(0.25, hits=1.0)[0]) == pytest.approx(175.0)  # (as before)


def test_two_weapons():
    assert strikes.parts("Bloodied Blade", True) == {"Strikes": 3.0} and strikes.parts("Bloodied Blade") == {"Strikes": 2.0}
    assert strikes.count("Charged Slash", "Readied Spin", True) == 2.5  # (five Hits, PoB's pair of both hands is one)
    assert strikes.count("Charged Slash", "Base", True) == 1.0
    assert strikes.is_dual({"weapons": "alternate"}) and strikes.is_dual({"weapons": "both"})
    assert not strikes.is_dual({"weapons": "main"}) and not strikes.is_dual(None)


@pytest.mark.parametrize("dual,times", [(False, 3.0), (True, 2.5)])
def test_a_readied_charged_slash_spins_three_times(dual, times):
    sets = [{"label": "Base", "TotalDPS": 100.0, "Speed": 1.0}, {"label": "Readied Spin", "TotalDPS": 80.0, "Speed": 1.0},
            {"label": "Projectiles", "TotalDPS": 60.0, "Speed": 1.0}]
    mods, notes = mechr1.stance_variant_model("Charged Slash", "Base", sets, {"plain": 0.5, "ready": 0.5}, dual=dual)
    assert 100.0 * _dps(mods) == pytest.approx(0.5 * 100.0 + 0.5 * (times * 80.0 + 60.0))
    assert f"{times:g} x Readied Spin" in notes[0]["basis"]


class _Build(SimpleNamespace):
    def groups(self):
        return self.listed

    def main_group(self):
        return self.listed[0]

    def call(self, method, **kw):
        if method == "useRates":
            return {"rates": [{"weapons": self.weapons}]}
        assert method == "setRates" and kw["without"] == [strikes.ENTRY]
        name = next(g for g in self.listed if g["index"] == kw["index"])["skills"][kw["active"] - 1]["name"]
        if name == "Rapid Assault":
            return {"chosen": "Normal Strikes", "sets": RAPID_SETS}
        return {"chosen": "Strikes", "sets": [{"label": "Strikes", "TotalDPS": 100.0, "Speed": 1.0}]}


def _side(names, weapons="main", main="Shred", full=True):
    listed = [{"index": 1, "enabled": True, "skills": [{"name": main}]}] + [
        {"index": n, "enabled": True, "fullDPS": full, "skills": [{"name": name}]} for n, name in enumerate(names, 2)]
    build = _Build(listed=listed, weapons=weapons)
    return build, strikes.side(SimpleNamespace(build=build), SimpleNamespace(name=main))


def test_a_side_skill_takes_every_hit_once_a_name():
    build, (mods, notes) = _side(["Rapid Assault", "Bloodied Blade", "Bloodied Blade", "Shred"], "alternate")
    by = {m["skill"]: 1 + m["value"] / 100 for m in mods}
    assert by == {"Rapid Assault": pytest.approx(9.0), "Bloodied Blade": pytest.approx(3.0)} and len(mods) == 2 == len(notes)
    # their Hits for the readers of side Hits: six stabs, and both copies of the other
    assert build.side_strikes[2][0] == 6.0 and build.side_strikes[3][0] == build.side_strikes[4][0] == pytest.approx(3.0)
    assert strikes.side_hits(build, 2, "Rapid Assault")[0] == 6.0 and strikes.side_hits(build, 2, "Shred") == (1.0, "")
    # the main skill's own name: its lines carry the tag already
    assert _side(["Bloodied Blade"], main="Bloodied Blade")[1] == ([], [])
    assert _side(["Bloodied Blade"], full=False)[1][1] == []  # (outside Full DPS: no row)


def test_a_side_explosion_isnt_doubled_with_the_strikes():
    # (its Hit is read as DPS over Speed, which carries this line)
    mods = strikes.lines("Bloodied Blade", "Strikes", [{"label": "Strikes", "TotalDPS": 100.0, "Speed": 1.0}], main=False)[0]
    assert strikes.held(mods, "Bloodied Blade") == pytest.approx(2.0) and strikes.held(mods, "Shred") == 1.0
    assert strikes.held(None, "Bloodied Blade") == 1.0


def test_the_rows_of_a_side_skill_hold_its_hits():
    assert conditions.strikes is strikes
    row = {"name": "Bloodied Blade", "speed": 1.0, "HitChance": 100}
    who = SimpleNamespace(build=SimpleNamespace(ctx=None, side_strikes={2: (2.0, "2 Hits a use of Bloodied Blade")},
                                                objective=SimpleNamespace(press_scales={})))
    groups = [{"index": 2, "enabled": True, "gems": [{"name": "Bloodied Blade"}]}]
    conditions.Conditions._side_hits_a_use(who, {2: row}, groups, {"Bloodied Blade"}, [], {}, 1)
    assert row["hitsPerUse"] == 2.0 and "Bloodied Blade" in row["hitsPerUseHow"]


def _series_sets(name):
    rows = {"Haemorrhage": [("Normal Strikes", 100.0, 1.0), ("Final Strike", 75.0, 0.75), ("Explosion", 20.0, 1.0)],
            "Perforate": [("Strikes", 100.0, 1.0), ("Hidden", 250.0, 2.5), ("Hidden", 85.0, 0.85), ("Drill", 40.0, 1.0)]}[name]
    return [{"index": n, "label": label, "TotalDPS": dps, "Speed": speed, "BleedDPS": 30.0 if label == "Drill" else 0.0}
            for n, (label, dps, speed) in enumerate(rows, 1)]


def test_perforates_series_of_three():
    # each step Hits for 100: over 1 + 0.4 + 1 / 0.85 s, the Final Strike with 40 of the drill on top
    average, final = strikes.series("Perforate", _series_sets("Perforate"))
    whole = 1 + 0.4 + 1 / 0.85
    assert average[0] == pytest.approx(340 / 3) and average[2] == pytest.approx(whole / 3)
    assert average[1] / average[2] == pytest.approx(30.0)  # (the drill's Bleeding is still on when the next one comes)
    assert final == (pytest.approx(140.0), pytest.approx(30 / 0.85), pytest.approx(1 / 0.85))
    # two swords: the first stab with one of them, PoB's every use is the pair
    assert strikes.series("Perforate", _series_sets("Perforate"), True)[0][0] == pytest.approx(290 / 3)
    slow = [{**s, "Speed": s["Speed"] / 5, "TotalDPS": s["TotalDPS"] / 5} for s in _series_sets("Perforate")]
    average, _ = strikes.series("Perforate", slow)
    assert average[1] / average[2] == pytest.approx(30.0 * 5 / (5 * whole))  # (a series slower than the 5 s it lasts)
    assert strikes.series("Shred", []) is None and strikes.series("Perforate", []) is None


@pytest.mark.parametrize("dual,want", [(False, 300 / (2 + 1 / 0.75)), (True, 250 / (2 + 1 / 0.75))])
def test_haemorrhages_plain_uses_are_the_series(dual, want):
    mods, notes = mechr1.stance_variant_model("Haemorrhage", "Normal Strikes", _series_sets("Haemorrhage"), {"plain": 1.0}, dual=dual)
    assert 100.0 * _dps(mods, ("DPS",)) == pytest.approx(want, rel=1e-3)
    assert "three-use series" in notes[0]["basis"]


def test_a_readied_perforate_is_its_final_strike_and_the_drill():
    mods, notes = mechr1.stance_variant_model("Perforate", "Drill", _series_sets("Perforate"), {"ready": 1.0})
    assert 40.0 * _dps(mods, ("DPS",)) == pytest.approx(140 * 0.85, rel=1e-3) and "ONE of the drill" in notes[0]["basis"]


def test_shadow_assault_hits_five_times_a_series_with_two_daggers():
    sets = [{"label": "Strikes", "TotalDPS": 90.0, "Speed": 1.5}, {"label": "Hidden", "TotalDPS": 90.0, "Speed": 1.5}]
    assert strikes.lines("Shadow Assault", "Strikes", sets) == ([], [])  # (one dagger: as PoB)
    mods, notes = strikes.lines("Shadow Assault", "Strikes", sets, True)
    assert _dps(mods) == pytest.approx(5 / 3, abs=1e-4) and _data(mods)[models.SPREAD_KEY] == pytest.approx(5 / 3, abs=1e-3)


def test_shadow_extraction_with_two_daggers():
    from builder.preview import skills

    assert skills.extraction_more(0.0, 1.5) == 2.0 and skills.extraction_more(0.5, 1.5) == pytest.approx(2.75)
    assert skills.extraction_more(0.0, 1.5, True) == 3.0
    assert skills.extraction_more(0.5, 1.5, True) == pytest.approx(3 + 0.5 * 1.5 * 1.3)
