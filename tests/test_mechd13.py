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


# Poise decay (MECHD13; R88-10 item 3; bosses.poise_decay): 5% of the bar a second after 8 s without new buildup.
def test_decay_needs_a_gap_past_8_s_not_a_slow_fill():
    assert bosses.poise_decay(2.0) == (0.0, "")
    assert bosses.poise_decay(1 / 8) == (0.0, "")
    loss, how = bosses.poise_decay(0.1)  # a hit every 10 s: 2 s of decay a gap, 10% of the bar in 10 s
    assert loss == pytest.approx(0.01) and "10% of the bar a gap" in how
    assert bosses.poise_decay(0.1, fed=True)[0] == 0.0  # (another source fills it: taken as fed, labelled)
    assert bosses.poise_decay(0.1, fill=0.1)[0] == 0.0  # (one hit fills the whole bar)


def test_repeat_decayed_is_repeat_every_without_loss_and_never_fills_past_it():
    assert models.repeat_decayed(0.5, 0.0, 6, 10) == pytest.approx(models.repeat_every(2, 6, 10))
    assert models.repeat_decayed(0.5, 0.01, 6, 10) > models.repeat_every(2, 6, 10)
    assert models.repeat_decayed(0.01, 0.02, 6, 10) == float("inf")


def test_a_slow_hitting_main_freezes_and_stuns_less_and_a_fast_one_not_at_all(monkeypatch):
    monkeypatch.delenv(bosses.POISE_X6_ENV, raising=False)
    fast = {"Speed": 2, "HitChance": 100, "FreezeBuildupAvg": 30, "HeavyStunBuildupAvg": 30, "_boss": "Arbiter of Ash"}
    assert "decays" not in models.immobilised_share(fast, "Freeze")[1]
    slow = {**fast, "Speed": 0.1}  # one hit every 10 s, 22.8% of the bar a hit: 2.28% a second, less 1% decay
    share, how = models.immobilised_share(slow, "Freeze")
    d, fill, loss = 4.0, 0.1 * 0.30 * 938 / 1235, 0.01
    assert share == pytest.approx(d / (d + models.repeat_decayed(fill, loss, 6, 14 - d)))
    assert "the bar decays 5% a second" in how
    assert models.heavy_stunned_share(slow)[0] < models.heavy_stunned_share(
        {**slow, "_buildup_others": {"HeavyStun": 1e-9}, "_thorns_fill": {"HeavyStun": 1e-9}})[0] + 1e-6
    never = {**fast, "Speed": 0.05}  # a hit every 20 s, 22.8% a hit, 60% decay a gap: never fills
    assert models.immobilised_share(never, "Freeze")[0] == 0.0 and models.buildup_rate(never, "Freeze") == 0.0
    assert models.heavy_stun_rate(never)[0] == 0.0


# The boss's own ground under you (MECHD13; MECH130 / RESEARCH86's held notes; boss_hits.ground_on_you).
from builder.search import boss_hits  # noqa: E402

YOU = {"Life": 5000, "AilmentThreshold": 2500, "EvadeChance": 0, "EffectiveBlockChance": 0}
STORM = ["Gain 15% of Damage as Extra Lightning Damage while on Shocked Ground"]
FROST = ["Gain 15% of Damage as Extra Cold Damage while on Chilled Ground"]


def test_the_arbiters_arena_wide_chilled_ground_chills_every_build_at_the_walker_lines_share():
    from builder.search import conditions
    s = {**YOU, "_boss": "Arbiter of Ash"}
    share = conditions.boss_ground_share("Chilled", s)[0]
    got = boss_hits.ailments_on_you(s, [], "lowest", ("Chill",))["Chill"]
    assert got["ground_share"] == pytest.approx(share) and share > 0
    assert got["uptime"] >= share and ("you step out of the ground (the old reading)",) == got["rows"][-1][:1]
    assert not any("white-orb" in label for label, _ in got["rows"])  # (the orb play is the line's, not everyone's)
    frost = boss_hits.ailments_on_you(s, FROST, "lowest", ("Chill",))["Chill"]
    assert any("white-orb" in label for label, _ in frost["rows"])


def test_a_local_ground_counts_only_for_a_build_with_its_line_and_avoidance_applies():
    s = {**YOU, "_boss": "Atziri, the Red Queen"}
    plain = boss_hits.ailments_on_you(s, [], "lowest", ("Shock",))["Shock"]
    storm = boss_hits.ailments_on_you(s, STORM, "lowest", ("Shock",))["Shock"]
    assert "ground_share" not in plain
    g = storm["ground_share"]
    assert storm["uptime"] == pytest.approx(1 - (1 - plain["uptime"]) * (1 - g))
    half = boss_hits.ground_on_you({**s, "ShockAvoidChance": 50}, "Shock", STORM)[0]
    assert half == pytest.approx(g / 2)
    assert boss_hits.ground_on_you({**s, "ShockAvoidChance": 100}, "Shock", STORM)[0] == 0.0


def test_the_worst_case_takes_the_grounds_into_its_lowest_and_highest_picks():
    s = {**YOU, "_boss": bosses.WORST}
    assert boss_hits.ailments_on_you(s, [], "lowest", ("Chill",))["Chill"]["uptime"] <= \
        boss_hits.ailments_on_you(s, [], "highest", ("Chill",))["Chill"]["uptime"]
    assert boss_hits.ailments_on_you(s, [], "highest", ("Chill",))["Chill"].get("ground_share", 0) > 0
