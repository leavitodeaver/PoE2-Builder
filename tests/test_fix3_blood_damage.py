"""FIX3, U505: Corrupted Blood doubles the Life the boss really loses (KeywordPopups CorruptedBlood), so it adds at most as much
again as the build's real damage: not Path of Building's raw Full DPS, which still holds what our rules cut. Pure: no PoB."""
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import bosses, mechr1, missing1, models
from builder.search import conditions as conditions_mod
from builder.search.objective import Objective


@pytest.fixture(autouse=True)
def _boss(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(conditions_mod, "boss_pool", lambda name, reading=None: 1e7)
    monkeypatch.setattr(bosses, "life_share_of_pool", lambda name=None: 1.0)
    monkeypatch.setattr(models, "BLOOD_REAL_DAMAGE", True)


def _objective(**kw):
    o = Objective.__new__(Objective)
    vars(o).update({"base_full": True, "extra": False, "added_dps": 0.0, "added_parts": {}, "entry_scales": {}, "press_scales": {},
                    "moving_scales": {}, "whole_scales": {}, "cull_scale": 1.0, "main_entry": "Spark", "on_death": set(),
                    "press_busy": 0.0, "glory_busy": 0.0, "upkeep_busy": 0.0, "life_factor": 1.0, "uptime_factor": 1.0, **kw})
    return o


STATS = {"FullDPS": 1000.0, "TotalDPS": 600.0, "CombinedDPS": 700.0, "SkillDPS": [
    {"name": "Spark", "dps": 600.0, "count": 1}, {"name": "Best Ignite DPS", "dps": 100.0, "source": "Spark"},
    {"name": "Ice Fragments", "dps": 200.0, "count": 1}, {"name": "Full DoT DPS", "dps": 100.0}], "LedgerAddedDPS": 0.0}


def test_the_boss_loses_what_the_score_counts():
    o = _objective(entry_scales={"Ice Fragments": 0.0}, press_scales={"Spark": 0.5, "Best Ignite DPS from Spark": 0.5})
    stats = {**STATS, "LedgerAddedDPS": 250.0}
    loss = o.boss_loss(stats, beside=200.0)
    assert loss["all"] == pytest.approx(300 + 50 + 100 + 50)  # (Spark, its Ignite, the damage over time, 50 really added)
    assert loss["all"] + 200 == pytest.approx(o.dps(stats))
    assert loss["hits"] == pytest.approx(300) and loss["main"] == 0.5  # (neither ailments nor damage over time are hits)
    assert loss["scales"]["Ice Fragments", None] == 0.0


def test_time_given_back_by_the_ledger_is_taken_off_again():
    o = _objective(press_scales={"Spark": 1.2, "Best Ignite DPS from Spark": 1.2}, press_busy=0.4)
    loss = o.boss_loss(STATS)
    assert loss["main"] == pytest.approx(0.8) and loss["hits"] == pytest.approx(480 + 200)
    assert loss["all"] == pytest.approx(o.dps(STATS))


def test_what_corrupted_blood_added_is_no_damage_to_double():
    o = _objective(entry_scales={"Spark": 0.0, "Best Ignite DPS": 0.0, "Ice Fragments": 0.0, "Full DoT DPS": 0.0})
    stats = {**STATS, "LedgerAddedDPS": 443.0}
    mods = [models.added_input("BloodSacrifice", 400.0), models.added_input("CorruptedBlood", 43.0)]
    loss = models.blood_loss(o, stats, mods)
    assert loss["all"] == pytest.approx(0.0, abs=1e-6)
    stats[models.BLOOD_LOSS] = loss
    assert models.blood_damage(stats) == pytest.approx(0.0, abs=1e-6)
    assert models.corrupted_blood_extra(5000.0, models.blood_damage(stats), 1e7, 0.0)[0] == pytest.approx(0.0, abs=1e-6)


def test_the_parry_never_counts_itself():
    mods = [models.added_input("BloodbarrierParry", 80.0)]
    loss = models.blood_loss(_objective(), {**STATS, "LedgerAddedDPS": 80.0}, mods)
    assert loss["parry"] == pytest.approx(80.0) and loss["all"] - loss["parry"] == pytest.approx(1000.0)


def _sacrifice(stats):
    level = {missing1.SACRAMENT_BLOOD: 20.0, missing1.SACRAMENT_LIFE: 25.0, "base_skill_effect_duration": 10000}
    return missing1.blood_sacrifice_model(level, {"Life": 6000.0, **stats}, 0.0, 1.0, 0.0, True, "")


def _loss(**kw):
    return {models.BLOOD_LOSS: {"all": 0.0, "hits": 0.0, "scales": {}, "main": 0.0, "parry": 0.0, **kw}}


def test_blood_sacrifice_adds_at_most_the_real_damage():
    raw = _sacrifice(STATS)[1][0]["value"]
    assert raw > 500 and 0 < _sacrifice({**STATS, **_loss(all=10.0, hits=5.0)})[1][0]["value"] <= 10.0
    mods, notes, rate, spent = _sacrifice({**STATS, **_loss()})
    assert mods == [] and notes[0]["value"] == 0 and rate == spent == 0.0


def test_blood_sacrifice_grows_where_the_damage_is_added_beside_pob():
    assert _sacrifice({**STATS, **_loss(all=3000.0, hits=700.0)})[1][0]["value"] > _sacrifice(STATS)[1][0]["value"]


def test_hits_under_blood_fever_are_the_real_ones():
    stats = {**STATS, **_loss(all=500.0, hits=300.0, scales={("Ice Strike", None): 0.25}, main=0.5)}
    assert mechr1.hit_dps(stats)[0] == pytest.approx(300.0)
    assert mechr1.hit_dps(STATS)[0] == pytest.approx(1000.0 * 600 / 700)  # (without it, as before)
    skills = [{"name": "Spark", "group": 1, "supportStats": {mechr1.CB_NO_CONSUME_STAT: 1}},
              {"name": "Ice Strike", "group": 2, "supportStats": {mechr1.CB_NO_CONSUME_STAT: 1}}]
    got = mechr1.cb_blocked_hits(skills, "Spark", 1, 600.0, [{"name": "Ice Strike", "dps": 80.0}], stats)
    assert got == [("Spark (main)", 300.0), ("Ice Strike", 20.0)]


def test_hits_that_inflict_it_are_counted_as_the_score_counts_them():
    stats = {**STATS, "SkillDPS": [*STATS["SkillDPS"], {"name": "Exsanguinate", "dps": 100.0, "count": 2}],
             **_loss(all=500.0, hits=350.0, scales={("Exsanguinate", None): 0.5}, main=0.5)}
    mods, notes = missing1.hit_corrupted_blood([("side", 100.0, 1.0, "Exsanguinate")], "Spark", True, stats, 0.9, (0.0, ""))
    assert notes[0]["cb_inflict"] == pytest.approx(100.0) and notes[0]["cb_hit_dps"] == pytest.approx(50.0)
    # (100 of its own hits' damage at half its raw 200; at most the 50 of hits beside the main's 300)
    assert mods[0]["value"] / 100 == pytest.approx(models.corrupted_blood_extra(100.0, 450.0, 1e7, 0.0)[0])


def test_the_switch_and_a_stand_in_leave_full_dps(monkeypatch):
    assert models.blood_loss(SimpleNamespace(press_scales={}), STATS, []) is None
    assert models.blood_damage(STATS) == 1000.0 and models.blood_damage(STATS, hits=True) is None
    monkeypatch.setattr(models, "BLOOD_REAL_DAMAGE", False)
    assert models.blood_loss(_objective(), STATS, []) is None


def test_a_what_if_still_moves_with_full_dps():
    from builder.search import traced

    full = traced.output({"FullDPS": 1000.0})["FullDPS"]
    got = models.blood_damage({**STATS, "FullDPS": full, **_loss(all=400.0, hits=100.0)})
    assert got == pytest.approx(400.0) and traced.sources(got) == traced.sources(full)
