"""U512 (AUD1, an OVERCOUNT): an Icestorm or Firestorm pressed beside another main skill hit the boss with every bolt, while the bolts fall
over the whole storm and the same storm as the main skill counts the ones that land. Pure: a stand-in build."""
from __future__ import annotations

from types import MethodType, SimpleNamespace

import pytest

from builder.search import assumptions, bosses, conditions, models

BOSS = {"_boss": bosses.DEFAULT}
WIDE = bosses.hit_radius(BOSS)[0]
ICE = {"label": "Storm", "AreaOfEffectRadius": 9, "AreaOfEffectRadiusSecondary": 26, "Duration": 5.0, "HitSpeed": 1 / 0.15}
FIRE = {"label": "Firestorm", "AreaOfEffectRadius": 10, "AreaOfEffectRadiusSecondary": 30, "Duration": 6.0, "HitSpeed": 5.0}


def test_few_bolts_reach_a_boss_of_ordinary_size():
    share, how = models.side_storm_lands("Icestorm", [ICE], 0.1, 0.3)
    assert share == pytest.approx(((0.9 + 0.3) / 2.6) ** 2) and "21% of them hit" in how
    # a bolt each 0.2 s, one hit per 0.15 s: after a hit no later bolt is lost to the limit's wait but the one inside it
    share, how = models.side_storm_lands("Firestorm", [FIRE], 0.1, 0.3)
    p = ((1.0 + 0.3) / 3.0) ** 2
    assert share == pytest.approx(models.limited_landings(5.0, p, 0.15) / 5.0) and 0.15 < share < 0.2
    assert models.side_storm_lands("Icestorm", [ICE], 0.1, 3.0) == (1.0, "")  # (a boss as wide as the storm)
    assert models.side_storm_lands("Solar Orb", [ICE], 0.1, 0.3) == (1.0, "") == models.side_storm_lands("Icestorm", [], 0.1, 0.3)


def test_the_same_share_as_the_main_skills():
    main = models.Skill(name="Icestorm")
    mods, _ = models.icestorm_reach_model(main, "Storm", [ICE], 0.1, 0.3, None)
    stay = bosses.stay_share(None, 2.6, 5.0)[0]  # (the main's line holds the boss's walks too; the side's stand in linger_stay's)
    assert 1 + mods[0]["value"] / 100 == pytest.approx(stay * models.side_storm_lands("Icestorm", [ICE], 0.1, 0.3)[0], abs=1e-3)


def test_storms_up_at_once_share_one_limit():
    # pressed every 2 s for 5 s each: 2.5 storms; at most 3
    one = models.side_storm_lands("Icestorm", [ICE], 0.1, 0.3)[0]
    more, how = models.side_storm_lands("Icestorm", [ICE], 0.5, 0.3)
    assert one < more < 2.5 * one and "2.50 storms up at once" in how
    assert models.side_storm_lands("Icestorm", [ICE], 5.0, 0.3)[0] == models.side_storm_lands("Icestorm", [ICE], 0.6, 0.3)[0]
    assert models.side_storm_lands("Firestorm", [FIRE], 5.0, 0.3)[0] == models.side_storm_lands("Firestorm", [FIRE], 0.1, 0.3)[0]


def _linger(monkeypatch, name, row, presses=0.15):
    group = {"index": 2, "enabled": True, "fullDPS": True, "skills": [{"name": name}]}
    build = SimpleNamespace(objective=SimpleNamespace(full=True, entry_scales={}, press_scales={}), linger_presses={name: presses},
                            groups=lambda: [group], call=lambda what, **_: {"sets": [row]} if what == "setRates" else {})
    monkeypatch.setattr(assumptions, "pob_disabled", lambda b: set())
    me = SimpleNamespace(build=build)
    me.side_linger_stay = MethodType(assumptions.Assumptions.side_linger_stay, me)
    return me.side_linger_stay(SimpleNamespace(name="Spark"), dict(BOSS)), build.objective.entry_scales


@pytest.mark.parametrize("name, row", [("Icestorm", ICE), ("Firestorm", FIRE)])
def test_its_full_dps_entry_takes_the_share_beside_the_bosss_walks(monkeypatch, name, row):
    notes, scales = _linger(monkeypatch, name, row)
    share = models.side_storm_lands(name, [row], 0.15, WIDE)[0]
    stay = models.linger_stay(BOSS, row["AreaOfEffectRadiusSecondary"] / 10, row["Duration"], 0.15, conditions.LINGERING_HITS[name][5])[0]
    assert scales[name] == pytest.approx(share * stay) and scales[name] < 0.3
    assert any("the bolts that land on the boss" in n["label"] and n["value"] == f"x{share:.3f}" for n in notes)
    monkeypatch.setattr(models, "SIDE_STORM_BOLTS", {})
    notes, scales = _linger(monkeypatch, name, row)
    assert scales.get(name, 1.0) == pytest.approx(stay) and not any("land on" in n["label"] for n in notes)


def test_it_reads_the_times_that_its_ailments_read():
    for name, (every, lock, most) in models.SIDE_STORM_BOLTS.items():
        kind, delay, limit, impact, radius, storms = conditions.LINGERING_HITS[name]
        assert (kind, delay, limit, storms) == ("rain", every, lock, most)
        assert (impact, radius) == ("AreaOfEffectRadius", "AreaOfEffectRadiusSecondary")
