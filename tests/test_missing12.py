"""MISSING12: the last short round of the missing list before the new engine (U195, then the Squire's rows)."""
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import assumptions, conditions, live_stats, models

BITE = "Freezes targets with Opening Blows"


@pytest.fixture(autouse=True)
def rules_1_0(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda value=None: True)


# --- U195 (A67-637): Frostfire takes the whole Freeze, so the next hit ends it ------------------------------------------
def test_an_opening_freeze_ends_on_the_next_hit_with_frostfire(monkeypatch):
    monkeypatch.setattr(live_stats, "since_1_0_1", lambda: True)
    stats = {"_main_types": {"Attack"}, "_enemy_full_life": (0.10, "x"), "_daze_fight_seconds": 40.0, "Speed": 2.0,
             "HitChance": 100, "_consumes": {"Freeze": "a support of it"}}
    three = conditions.opening_blow_frozen([BITE], stats)[0]
    one = conditions.opening_blow_frozen([BITE], {**stats, "_consumes_whole": {"Freeze"}})[0]
    assert three == pytest.approx(1.5 / 40) and one == pytest.approx(0.5 / 40)  # (3 hits at 2 a second; the next one)


class _SnapBeside:
    """A Fireball main group and what snap_stats asks of a build."""
    ctx = SimpleNamespace()

    def __init__(self, *supports):
        self.group = {"mainActiveSkill": 1, "skills": [{"name": "Fireball"}],
                      "gems": [{"name": n} for n in ("Fireball", *supports)]}

    def main_group(self):
        return self.group

    def call(self, name, **kw):
        return {"Speed": 2.0, "HitChance": 100.0, "FreezeBuildupAvg": 30.0}


def test_snap_reads_the_boss_frozen_for_one_hit_beside_a_frostfire_main_skill(monkeypatch):
    monkeypatch.setattr(assumptions, "with_main_share", lambda build, stats, main: stats)
    monkeypatch.setattr(conditions, "main_consumes", lambda build, name, gems: {"Freeze": "a support of it"})
    monkeypatch.setattr(conditions, "side_consumes", lambda build, name, caps=None: {})
    fire, other = assumptions.snap_stats(_SnapBeside("Frostfire")), assumptions.snap_stats(_SnapBeside("Fan the Flames"))
    assert fire["_consumes_whole"] == {"Freeze"} and "_consumes_whole" not in other
    whole, three = (models.immobilised_share(s, "Freeze")[0] for s in (fire, other))
    assert 0 < whole < three  # (AUDIT112's figures at these hits: 3.1% against 9.3%)
    assert whole == pytest.approx(0.031, abs=0.002) and three == pytest.approx(0.093, abs=0.004)


# --- U121: Glacial Bolt's crystals explode 50% wider when a Freeze consumer shatters them --------------------------------
@pytest.mark.parametrize("extra, wide", [(["Gelid Palm"], True), ([], False), (["Gelid Palm", "Vruun's Aftermath"], False)])
def test_glacial_bolts_shattered_crystals_reach_further(monkeypatch, extra, wide):
    from builder.search import bosses

    asked = []
    monkeypatch.setattr(bosses, "stay_share", lambda stats, radius, seconds, *a, **k: (asked.append(radius), (0.5, "half"))[1])
    answers = {"activeSkills": {"skills": [{"name": "Glacial Bolt", "group": 2, "levelStats": {
                   "wall_maximum_length": 63, models.CRYSTAL_SHATTER_AREA_STAT: 50}}]},
               "setRates": {"sets": [{"label": "Wall", "AreaOfEffectRadius": 18, "Duration": 8}]}}
    build = SimpleNamespace(call=lambda name, **k: answers[name], groups=lambda: [
        {"index": 2, "gems": [{"name": "Glacial Bolt"}]}, {"index": 3, "gems": [{"name": n} for n in extra]}])
    count, how = assumptions.crystal_explosion_count(build, "Glacial Bolt", 2, 1)
    assert count > 0 and asked[0] == pytest.approx(1.8 * (1.5 ** 0.5 if wide else 1.0)) and ("50% more area" in how) == wide
