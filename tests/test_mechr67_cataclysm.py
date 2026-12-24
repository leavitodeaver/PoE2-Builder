"""MECHR67: Cataclysm ("Your Molten Fissures Aftershock every 4 seconds"), models.CATACLYSM's note. Engine-free."""
import pytest

from builder.search import models

LINE = "Your Molten Fissures Aftershock every 4 seconds"
VOLCANIC = ("Volcanic Fissure", 0.5, 1.0, 12.0, 8.0, 1000.0, 1.0)  # 0.5 uses/s, 12 s, Limit 8, a hit of 1,000: 6 lying


@pytest.fixture(autouse=True)
def rules05(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (whole hits: 1.0's x0.3 / x0.6 is its own test below)


def total(makers, slams=(), **kw):
    mods, notes = models.molten_aftershock_model(list(makers), list(slams), **kw)
    return models.added_total(mods) if mods else 0.0, notes[0]


def test_the_line_is_read_from_the_builds_own_texts():
    assert models.cataclysm_every(["+10 to Strength", f" {LINE} "]) == 4.0
    assert models.cataclysm_every(["Your Warcries cause your Molten Fissures to Aftershock"]) == 0.0
    assert models.cataclysm_every(None) == 0.0


def test_a_fissure_aftershocks_at_4_and_8_seconds_of_its_12():
    assert models.cataclysm_ages(4, 12) == [4, 8] and models.cataclysm_ages(4, 12, at_end=True) == [4, 8, 12]
    assert models.cataclysm_ages(4, 8) == [4] and models.cataclysm_ages(4, 4) == [] and models.cataclysm_ages(4, 9) == [4, 8]
    assert models.cataclysm_ages(0, 12) == [] and models.cataclysm_ages(4, 0) == []


def test_cataclysm_needs_no_slam():
    got, note = total([VOLCANIC], every=4.0)
    assert got == pytest.approx(0.5 * 2 * 1000)  # (0.5 Fissures a second, two Aftershocks each)
    assert "Cataclysm" in note["play"] and "with one more as it expires +1,500" in note["basis"]
    assert "without Cataclysm +0" in note["basis"]
    assert total([VOLCANIC])[0] == 0


def test_a_fissure_replaced_before_4_seconds_makes_none():
    got, note = total([("Volcanic Fissure", 4.0, 1.0, 12.0, 8.0, 1000.0, 1.0)], every=4.0)  # (Limit 8 at 4 a second: 2 s)
    assert got == 0 and note["value"] == "0" and "gone before the first" in note["basis"]


def test_the_boss_must_still_stand_on_it():
    got, note = total([VOLCANIC], every=4.0, there=lambda age: {4.0: 0.8, 8.0: 0.5}.get(age, 0.0))
    assert got == pytest.approx(0.5 * 1.3 * 1000) and "standing still +1,000" in note["basis"]


def test_beside_slams_only_what_their_gap_leaves():
    with_slams, note = total([VOLCANIC], [("Earthquake", 2.0)], every=4.0)
    assert with_slams == pytest.approx(2.0 * 6 * 1000 + 1000 * (1 - 2.0 * 0.2))
    assert "without Cataclysm +12,000" in note["basis"]
    full, _ = total([VOLCANIC], [("Earthquake", 9.0)], every=4.0)  # (Aftershocks at the game's fastest already: no more)
    assert full == pytest.approx(5.0 * 6 * 1000)


def test_under_1_0_it_takes_the_makers_less_aftershock_damage(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    got, _ = total([VOLCANIC], every=4.0)
    assert got == pytest.approx(1000 * models.molten_aftershock_1_0("Volcanic Fissure")[1])
