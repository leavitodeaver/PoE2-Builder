"""MECH119: a side Storm Lance's lodged-spear bolts Shock the boss (conditions.lodged_zap_source / shock_others)."""
import pytest

from builder.search import conditions as c

THROWN = {"index": 6, "name": "Storm Lance", "speed": 2.68, "duration": 6.0, "HitChance": 100,
          "ShockChancePerHit": 23.0, "ShockDuration": 8, "ShockEffectMod": 1.5, "instanceLimit": 3}
LODGED = {"index": 6, "name": "Storm Lance", "speed": 2.68, "duration": 6.0, "HitChance": 100,
          "ShockChancePerHit": 22.0, "ShockDuration": 8, "ShockEffectMod": 1.5, "instanceLimit": 3}
GROUPS = [{"index": 6, "gems": [{"name": "Storm Lance"}]}, {"index": 8, "gems": [{"name": "Lightning Spear"}]}]


def test_bolts_from_one_spear_kept_up():
    name, bolts, chance, duration, mag, how = c.lodged_zap_source(THROWN, LODGED, 1.0, "stays", 1 / 6.0)
    assert name == "Storm Lance (lodged spear bolts)"
    assert bolts == pytest.approx(1.0 / 0.8)  # (one spear standing, a bolt every 0.8 s)
    assert chance == pytest.approx(0.22) and duration == 8 and mag == pytest.approx(30.0)
    assert "MECH119" in how


def test_spears_capped_at_the_limit_and_cut_by_the_stay_share():
    bolts = c.lodged_zap_source(THROWN, LODGED, 0.5, "half", 2.0)[1]  # (12 spears' worth thrown, 3 allowed)
    assert bolts == pytest.approx(3 / 0.8 * 0.5)


def test_no_bolts_without_uses_or_shock_chance():
    assert c.lodged_zap_source(THROWN, LODGED, 1.0, "", 0.0) is None
    assert c.lodged_zap_source(THROWN, {**LODGED, "ShockChancePerHit": 0}, 1.0, "", 0.2) is None
    assert c.lodged_zap_source(THROWN, LODGED, 0.0, "", 0.2) is None


def test_shock_others_adds_the_bolts_as_their_own_source():
    hitters = {"Storm Lance"}
    before, mags0, _ = c.shock_others({6: THROWN}, GROUPS, hitters, 8)
    after, mags, how = c.shock_others({6: THROWN}, GROUPS, hitters, 8,
                                      lodged={6: (LODGED, 1.0, "the boss stays")})
    assert [s[0] for s in before] == ["Storm Lance"]
    assert [s[0] for s in after] == ["Storm Lance", "Storm Lance (lodged spear bolts)"]
    assert mags["Storm Lance (lodged spear bolts)"] == pytest.approx(30.0)
    assert "lodged spear bolts" in how
    # the boss's Shocked share rises (ailment_uptime over the other groups' sources alone)
    stats = {"Speed": 0, "_ailment_others": {"Shock": before}}
    up0 = c.ailment_uptime(stats, "Shock")
    up1 = c.ailment_uptime({**stats, "_ailment_others": {"Shock": after}}, "Shock")
    assert up1 > up0 + 0.3


def test_main_storm_lance_left_to_its_own_model():
    rows = {6: THROWN}
    out, _, _ = c.shock_others(rows, GROUPS, {"Storm Lance"}, 6, lodged={})
    assert out == []
