"""GEM68 (5 Dec 2026): coverage slice (gem-stat behaviour) models, engine-free."""
import pytest

from builder.search import models


def test_molten_live_holds_duration_or_limit():
    # 0.5 uses/s x 1 Fissure, 12 s each, Limit 8: 6 lying, 12 s each (the Limit doesn't bind)
    assert models.molten_live(0.5, 1.0, 12.0, 8.0) == pytest.approx((6.0, 12.0))
    # 2 uses/s: 24 would lie, the Limit holds 8, each lying 4 s
    assert models.molten_live(2.0, 1.0, 12.0, 8.0) == pytest.approx((8.0, 4.0))
    assert models.molten_live(0.0, 1.0, 12.0, 8.0) == (0.0, 0.0)


def test_molten_fissures_a_use_reads_base_supports_and_chance():
    assert models.molten_fissures_a_use("Volcanic Fissure", {}, {}, [], 0.5) == pytest.approx(1.0)
    got = models.molten_fissures_a_use(
        "Volcanic Fissure", {models.FISSURE_BASE_STAT: 1}, {models.FISSURE_EXTRA_STAT: 2},
        ["Skills which create Fissures have a 20% chance to create an additional Fissure"], 0.5)
    assert got == pytest.approx(3.2)
    # Fury of the Mountain's random arc: only its share passes through the boss
    arc = models.molten_fissures_a_use("Fury of the Mountain", {}, {}, [], 0.3)
    assert arc == pytest.approx(models.fissure_arc_share(0.3, models.FISSURE_MELEE_METRES))


def test_molten_aftershocks_add_the_fissure_hit_per_slam_per_lying_fissure(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (MECHBB5: 0.5 pinned; 1.0 lines 871 / 872 in test_r10_mechbb5)
    # Volcanic Fissure pressed 0.5/s (6 lying), boss on all of them, Earthquake slams 2/s, Fissure hit 1,000
    mods, notes = models.molten_aftershock_model(
        [("Volcanic Fissure", 0.5, 1.0, 12.0, 8.0, 1000.0, 1.0)], [("Earthquake", 2.0)])
    assert models.added_total(mods) == pytest.approx(2.0 * 6.0 * 1000.0)
    assert notes[0]["entry"] == models.MOLTEN_ENTRY and notes[0]["value"] == "+12,000 DPS"
    # each Fissure Aftershocks at most once every 0.2 s: 8 slams/s count as 5
    mods, _ = models.molten_aftershock_model(
        [("Volcanic Fissure", 0.5, 1.0, 12.0, 8.0, 1000.0, 1.0)], [("Earthquake", 6.0), ("Leap Slam", 2.0)])
    assert models.added_total(mods) == pytest.approx(5.0 * 6.0 * 1000.0)
    # the boss stands on half the lying ones
    mods, notes = models.molten_aftershock_model(
        [("Volcanic Fissure", 0.5, 1.0, 12.0, 8.0, 1000.0, 0.5)], [("Earthquake", 2.0)])
    assert models.added_total(mods) == pytest.approx(6000.0)
    assert "standing still +12,000" in notes[0]["basis"]


def test_molten_aftershocks_need_another_slam_and_a_maker():
    mods, notes = models.molten_aftershock_model([("Volcanic Fissure", 1.0, 1.0, 12.0, 8.0, 1000.0, 1.0)], [])
    assert mods == [] and notes[0]["value"] == "0" and "no other Slam" in notes[0]["basis"]
    mods, notes = models.molten_aftershock_model([("Volcanic Fissure", 0.0, 1.0, 12.0, 8.0, 1000.0, 1.0)],
                                                 [("Earthquake", 2.0)])
    assert mods == [] and "no Molten Fissure lies" in notes[0]["basis"]
    assert models.molten_aftershock_model([], [("Earthquake", 2.0)]) == ([], [])
    assert models.molten_aftershock_model([("Volcanic Fissure", 1.0, 1.0, 12.0, 8.0, 1000.0, 1.0)],
                                          [("Earthquake", 2.0)], {models.MOLTEN_ENTRY}) == ([], [])


def test_molten_makers_are_the_five_molten_fissure_skills():
    # (MECHBB5, R101-85: Forge Hammer's shattered hammer and Starborn Onslaught's impact make them too)
    assert set(models.MOLTEN_MAKERS) == {"Volcanic Fissure", "Molten Crash", "Fury of the Mountain", "Forge Hammer",
                                         "Starborn Onslaught"}
    assert all(name in models.FISSURE_SETS for name in models.MOLTEN_MAKERS)
