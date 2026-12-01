"""MECHB83: Freezing Salvo pressed beside the main skill, and its extra Repeat per Ice Fragment (pure; no PoB)."""
import pytest

from builder.search import models


def test_fragment_fuse_reads_short_and_long_fuse():
    assert models.fragment_fuse({}) == pytest.approx(2.5)
    assert models.fragment_fuse({models.FRAGMENT_FUSE_FINAL: -40}) == pytest.approx(1.5)  # Short Fuse I
    assert models.fragment_fuse({models.FRAGMENT_FUSE_INC: 50}) == pytest.approx(3.75)  # Long Fuse I


def test_fragment_area_share_over_the_distance_and_the_area():
    assert models.fragment_area_share(0.05) == 0.0
    assert models.fragment_area_share(1.2) == pytest.approx(1.1 / 3.4)
    assert models.fragment_area_share(3.0) == pytest.approx(2.9 / 3.4)
    assert models.fragment_area_share(9.0) == pytest.approx(1.0)
    assert models.fragment_area_share(1.2, by_area=True) == pytest.approx((1.44 - 0.01) / (12.25 - 0.01))
    assert models.fragment_area_share(1.2, by_area=True) < models.fragment_area_share(1.2)


SALVO = {"gain": 1 / 0.75, "most": 10.0, "per_seal": 1.0, "extra": 0.0, "t0": 1 / 1.5, "radius": 1.2, "radius2": 3.0}


def test_at_will_without_makers_is_freezing_salvo_models_number():
    got = models.salvo_repeats(SALVO, None)
    denominator = 1 - 0.05 * SALVO["gain"] * SALVO["t0"]
    seals = SALVO["gain"] * SALVO["t0"] / denominator
    assert got["seals"] == pytest.approx(seals)
    assert got["repeats"] == pytest.approx(seals) and got["extra"] == 0.0
    assert got["hits"] == pytest.approx(1 + seals)


def test_a_slower_press_breaks_the_seals_gained_since_the_last_use_up_to_the_most():
    quarter = models.salvo_repeats(SALVO, 0.25)
    assert quarter["seals"] == pytest.approx(4 / 0.75)  # 4 s between uses, a Seal every 0.75 s
    assert models.salvo_repeats(SALVO, 0.05)["seals"] == pytest.approx(10.0)  # capped at the most
    fast = models.salvo_repeats(SALVO, 1.5)  # never fewer than at will
    assert fast["seals"] == pytest.approx(models.salvo_repeats(SALVO, None)["seals"])


def test_escape_shot_fragments_add_one_repeat_each_up_to_the_normal_repeats_never_twice():
    maker = {"name": "Escape Shot", "index": 2, "uses": None, "each": 7.0, "fuse": 1.5}
    salvo = {**SALVO, "makers": [maker]}
    got = models.salvo_repeats(salvo, 0.25, {2: 0.2})
    # 0.2 uses/s x 7 x (1.1 / 3.4) inside 1.2 m, each living 1.5 s (Short Fuse I) < the 4 s between Salvo uses
    there = 0.2 * 7 * (1.1 / 3.4) * 1.5
    assert got["fragments"] == pytest.approx(there)
    assert got["extra"] == pytest.approx(there)
    assert got["hits"] == pytest.approx(1 + 4 / 0.75 + there)
    # (R75-5) the wider search area finds more fragments, but only those within the primary area put an arrow on the boss
    assert got["rows"]["secondary"] == pytest.approx(got["hits"])
    assert got["hits"] > got["rows"]["primary, landing by area"]
    assert got["rows"]["no Ice Fragments"] == pytest.approx(1 + 4 / 0.75)
    # many fragments: capped at one extra Repeat per normal Repeat
    flood = models.salvo_repeats(salvo, 0.25, {2: 50.0})
    assert flood["extra"] == pytest.approx(flood["normal"])
    # no maker pressed: 0
    assert models.salvo_repeats(salvo, 0.25, {})["extra"] == 0.0


def test_salvo_seal_inputs_read_the_level_and_the_seal_lines():
    level = {models.SEAL_INTERVAL_STAT: 750, models.SEAL_MAX_STAT: 10, models.SEAL_REPEATS_STAT: 1}
    gain, most, per = models.salvo_seal_inputs(level, ["Sealed Skills have 50% increased Seal gain frequency",
                                                       "Sealed Skills have +2 to maximum Seals"])
    assert gain == pytest.approx(1.5 / 0.75) and most == 12 and per == 1
    assert models.salvo_seal_inputs({}, []) == (0.0, 0.0, 0.0)


def test_press_model_counts_a_side_salvos_arrows_a_use_and_its_longer_use():
    salvo = {**SALVO, "makers": []}
    rates = [{"index": 1, "name": "Ice Shot", "speed": 2.0},
             {"index": 5, "name": "Freezing Salvo", "speed": 1.5, "salvo": salvo}]
    plain = [dict(r) for r in rates]
    plain[1].pop("salvo")
    choices = {"Freezing Salvo": 0.25}
    scales, notes = models.press_model(rates, 1, {5}, choices=choices)
    base, _ = models.press_model(plain, 1, {5}, choices=choices)
    hits = 1 + 4 / 0.75
    assert scales["Freezing Salvo"] == pytest.approx(base["Freezing Salvo"] * hits)
    note = next(n for n in notes if n.get("entry") == models.SALVO_FRAGMENT_ENTRY)
    assert note["side_hits"] == pytest.approx(hits)
    # the main skill keeps less of the fight: each use 5% longer per Repeat
    assert scales.get("Ice Shot", 1.0) < base.get("Ice Shot", 1.0)


def test_freezing_salvo_model_unchanged_without_makers_and_more_with_them():
    main = models.Skill("Freezing Salvo", 1)
    level = {models.SEAL_INTERVAL_STAT: 750, models.SEAL_MAX_STAT: 10, models.SEAL_REPEATS_STAT: 1}
    stats = {"Speed": 1.5, "ProjectileCount": 1}
    plain, _ = models.freezing_salvo_model(main, stats, [], level)
    same, _ = models.freezing_salvo_model(main, stats, [], level, [], (1.2, 3.0))
    assert plain[0]["value"] == pytest.approx(same[0]["value"])
    maker = {"name": "Escape Shot", "index": 2, "uses": 0.5, "each": 11.0, "fuse": 2.5}
    more, notes = models.freezing_salvo_model(main, stats, [], level, [maker], (1.2, 3.0))
    assert more[0]["value"] > plain[0]["value"]
    assert "Ice Fragments" in notes[0]["basis"]


def test_fragments_made_away_from_the_boss_reach_its_area_less():
    at = models.fragment_area_share(1.2)
    assert models.fragment_area_share(1.2, offset=1e-9) == pytest.approx(at, abs=0.03)  # the grid ~ the closed form
    far = models.fragment_area_share(1.2, offset=4.0)  # leapt from 4 m out: only the far end of the throw reaches
    assert 0.0 < far < at
    assert models.fragment_area_share(1.2, offset=6.0) == 0.0  # beyond 3.5 + 1.2 m: none
    assert models.fragment_area_share(3.0, offset=4.0) > far


def test_raven_mean_climbs_from_the_start_to_the_cap_over_the_fight():
    assert models.raven_mean(0.0, 1.0, 30.0, 20.0) == pytest.approx(10.0)  # still climbing: the mean of 0 and 20
    # reaches 30 at 30 s, then holds: (15 x 30 + 30 x 30) / 60
    assert models.raven_mean(0.0, 1.0, 30.0, 60.0) == pytest.approx((15 * 30 + 30 * 30) / 60)
    assert models.raven_mean(30.0, 1.0, 30.0, 10.0) == pytest.approx(30.0)  # carried in full
    assert models.raven_mean(30.0, -1.0, 30.0, 60.0) == pytest.approx((15 * 30) / 60)  # Commands drain it to 0


def test_the_flock_counts_ravens_only_with_the_boss_in_presence_and_starts_from_bank1s_rule():
    mods, notes = models.raven_flock_model(1050, True, "inside", 20.0, "20 s")
    assert mods[0]["name"] == "Multiplier:MistRavenCount"
    assert mods[0]["value"] == pytest.approx(models.raven_mean(0, 1000 / 1050, 30, 20.0), abs=1e-3)
    carried, _ = models.raven_flock_model(1050, True, "inside", 20.0, "20 s", carry_in=True)
    assert carried[0]["value"] == pytest.approx(30.0)
    outside, notes = models.raven_flock_model(1050, False, "outside", 20.0, "20 s")
    assert outside == [] and "0" in notes[0]["value"]
    drained, _ = models.raven_flock_model(1050, True, "inside", 60.0, "60 s", commands=0.05)
    assert drained[0]["value"] < models.raven_mean(0, 1000 / 1050, 30, 60.0)
