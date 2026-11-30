"""MECHB79: Concussive Runes' Runic Shockwave (models.concussive_runes_model, stun_fill_share; Assumptions.ward_paid's
group-scoped trigger rates)."""
import pytest

from builder.search import models


def _rates(mods):
    return {(m["skill"], m.get("group")): m["value"] for m in mods
            if m.get("kind") == "SkillData" and m.get("key") == "triggerRate"}


def test_a_shockwave_a_heavy_stun_its_group_lands():
    mods, notes = models.concussive_runes_model(0.5, "the boss's bar", [
        (3, "Heavy Swing", 0.8, "the main skill's own share"),
        (5, "Herald of Ice", 0.0, "no Attack in its group to support"),
    ])
    rates = _rates(mods)
    assert rates[(models.RUNIC_SHOCKWAVE, 3)] == pytest.approx(0.4)
    assert rates[(models.RUNIC_SHOCKWAVE, 5)] == 0  # (a rate on every group: PoB's own cast-time rate never counts)
    # every rate is group-scoped and marked triggered
    assert all(m.get("group") in (3, 5) and m["skill"] == models.RUNIC_SHOCKWAVE for m in mods)
    assert sum(1 for m in mods if m.get("key") == "triggered") == 2
    assert notes[0]["value"] == pytest.approx(0.4) and "Heavy Swing" in notes[0]["label"]
    assert notes[1]["value"] == 0 and "no Attack" in notes[1]["basis"]
    # no Heavy Stuns at all: 0 everywhere, said
    mods, notes = models.concussive_runes_model(0.0, "no buildup", [(3, "Heavy Swing", 1.0, "main")])
    assert _rates(mods)[(models.RUNIC_SHOCKWAVE, 3)] == 0 and "never Heavy Stunned" in notes[0]["basis"]


def test_a_side_groups_share_of_the_stun_fill():
    stats = {"Speed": 2.0, "HitChance": 100.0, "HeavyStunBuildupAvg": 30.0, "PhysicalHitAverage": 100.0,
             "_buildup_others": {"HeavyStun": 0.4}, "_thorns_fill": {"HeavyStun": 0.0}}
    # main own fill 2 x 0.30 = 0.6 bars/s; the other groups 0.4 (the side group's 0.2 inside it); total 1.0
    assert models.stun_fill_share(stats, 0.2) == pytest.approx(0.2)
    assert models.stun_fill_share(stats, 0.0) == 0.0
    assert models.stun_fill_share({}, 0.3) == pytest.approx(1.0)  # (nothing else fills: capped at all of it)
    # Cold hits build no Heavy Stun: the main skill's own fill drops out
    cold = {**stats, "PhysicalHitAverage": 0.0, "ColdHitAverage": 100.0}
    assert models.stun_fill_share(cold, 0.2) == pytest.approx(0.5)


def test_the_main_groups_shockwave_goes_in_as_an_added_source():
    mods, notes = models.concussive_runes_model(0.5, "bar", [(1, "Heavy Swing", 1.0, "main", 2000.0),
                                                             (4, "Herald of Ice", 0.5, "side")])
    added = [m for m in mods if models.is_wave_added(m)]
    assert len(added) == 1 and added[0]["name"] == f"Added{models.WAVE_ADDED}1"
    assert models.added_total(mods) == pytest.approx(0.5 * 2000.0)  # (rate x hit; the side group's is PoB's Full DPS)
    assert "added beside the main skill" in notes[0]["basis"]
    half = models.scaled_added(added[0], 0.5)  # (ward_paid: the Runic Ward share)
    assert models.added_total([half]) == pytest.approx(500.0) and half["args"]["fixed"] == pytest.approx(500.0)
    # no rate, no added source
    assert not [m for m in models.concussive_runes_model(0.0, "", [(1, "X", 1.0, "main", 2000.0)])[0]
                if models.is_wave_added(m)]
