"""MECHD13: the 'Poise x6 only' row (RESEARCH88 R88-10; bosses.POISE_X6_ONLY's note) beside every Freeze / Electrocute /
Pin / Heavy Stun uptime; the headline stays the boss variety's own PoiseThreshold column x the Unique x6."""
import pytest

from builder.search import bosses, models

BASE = {"Speed": 2, "HitChance": 100, "FreezeBuildupAvg": 5, "ElectrocuteBuildupAvg": 5, "PinBuildupAvg": 5,
        "HeavyStunBuildupAvg": 5}


def test_the_headline_keeps_the_boss_column_and_the_row_reads_it_as_100(monkeypatch):
    monkeypatch.delenv(bosses.POISE_X6_ENV, raising=False)
    arbiter = {**BASE, "_boss": "Arbiter of Ash"}
    assert bosses.threshold_scale(arbiter) == pytest.approx(938 / 1235)  # (unchanged: MECHD1, RESEARCH18 #91)
    assert bosses.threshold_scale({**arbiter, bosses.POISE_X6_ONLY: True}) == pytest.approx(9.38)
    worst = {**BASE, "_boss": bosses.WORST}
    assert bosses.threshold_scale(worst) == pytest.approx(938 / 2275)  # (the Bodach's column, the highest)


@pytest.mark.parametrize("ailment", ["Freeze", "Electrocute", "Pin"])
def test_each_immobilisation_carries_the_row_with_its_own_share(monkeypatch, ailment):
    monkeypatch.delenv(bosses.POISE_X6_ENV, raising=False)
    s = {**BASE, "_boss": "Arbiter of Ash"}
    share, how = models.immobilised_share(s, ailment)
    alt, _ = models.immobilised_share({**s, bosses.POISE_X6_ONLY: True}, ailment)
    assert alt > share > 0
    assert "row 'Poise x6 only'" in how and how.endswith(f"{alt:.0%}") and "x12.35" in how
    # the row's own calculation carries no second row
    assert "row 'Poise x6 only'" not in models.immobilised_share({**s, bosses.POISE_X6_ONLY: True}, ailment)[1]


def test_heavy_stun_shares_carry_the_row(monkeypatch):
    monkeypatch.delenv(bosses.POISE_X6_ENV, raising=False)
    s = {**BASE, "_boss": "Arbiter of Ash"}
    for fn in (models.heavy_stunned_share, models.stunned_or_primed_share):
        share, how = fn(s)
        alt = fn({**s, bosses.POISE_X6_ONLY: True})[0]
        assert alt > share > 0 and how.endswith(f"{alt:.0%}")


def test_zarokh_stays_unfrozen_under_both_readings_and_no_build_no_row(monkeypatch):
    monkeypatch.delenv(bosses.POISE_X6_ENV, raising=False)
    z = {**BASE, "_boss": "Zarokh, the Temporal"}
    for a in ("Freeze", "Electrocute"):  # (AUDIT9 A9-7: its MonsterCannotBeFrozenElectrocuted; R88-10 item 3)
        assert models.immobilised_share(z, a) == (0.0, "")
        assert models.immobilised_share({**z, bosses.POISE_X6_ONLY: True}, a)[0] == 0.0
    assert models.immobilised_share({"_boss": "Arbiter of Ash"}, "Freeze") == (0.0, "")


def test_the_probe_switch_makes_the_row_the_headline(monkeypatch):
    s = {**BASE, "_boss": "Arbiter of Ash"}
    alt = models.immobilised_share({**s, bosses.POISE_X6_ONLY: True}, "Freeze")[0]
    monkeypatch.setenv(bosses.POISE_X6_ENV, "1")
    share, how = models.immobilised_share(s, "Freeze")
    assert share == pytest.approx(alt) and "a probe arm" in how
