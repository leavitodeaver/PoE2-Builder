"""MECHD9: the boss presets' relocations (Ice Shards' armed bonus, Bone Cage's touch), where adds die (Herald of
Plague's spread), mid-fight flask refills (Napuatzi, R63-5) and the boss level field."""
import pytest

from builder.search import bosses


def test_relocation_ceiling_counts_each_own_move_off_cooldown():
    # Olroth: three dashes, 12 s each, separate timers: 15 a minute; reach up to (23 + 40) / 10 m
    rate, metres, how = bosses.relocations({"_boss": "Olroth, Origin of the Fall"}, "skills")
    assert abs(rate - 15.0 / 60) < 1e-9 and abs(metres - 6.3) < 1e-9
    assert "UPPER BOUND" in how
    # the King's dashes and teleports are its first form's only (43% of the fight)
    rate, _, _ = bosses.relocations({"_boss": "The King in the Mists"}, "skills")
    assert abs(rate - 0.43 * 37.5 / 60) < 1e-3


def test_relocation_headline_is_the_video_tally_or_zero_never_the_ceiling():
    for name in bosses.REAL:
        rate, metres, how = bosses.relocations({"_boss": name})
        video = bosses.RELOCATE_VIDEO.get(name)
        if video:
            assert abs(rate - video[0] / 60) < 1e-9 and metres == video[1]
        else:  # (MECHD11, A41-10: an untallied boss's labelled fallback, at most its own moves off cooldown on a gain)
            assert 0 < rate and "no video tally" in how and "labelled fallback" in how
        assert rate <= bosses.relocations({"_boss": name}, "skills")[0] + 1e-9 or video


def test_worst_case_relocations_read_the_fewest_for_a_gain_and_the_most_for_a_harm():
    worst = {"_boss": bosses.WORST}
    rates = [bosses.relocations({"_boss": n}, "skills")[0] for n in bosses.REAL]
    assert bosses.relocations(worst, "skills", gain=True)[0] == min(rates)
    assert bosses.relocations(worst, "skills", gain=False)[0] == max(rates)


def test_adds_near_reads_zero_without_placement_data_and_the_lower_point_with_it(monkeypatch):
    rate, share, how = bosses.adds_near("Arbiter of Ash")
    assert (rate, share) == (0.0, 0.0) and "no killable adds" in how
    king = bosses.PRESETS["The King in the Mists"]
    if not king.kills[0].near:
        rate, share, how = bosses.adds_near("The King in the Mists")
        assert rate == 0.0 and "not counted" in how
    placed = king._replace(kills=(king.kills[0]._replace(near=((1.0, 0.2), (3.0, 0.5)), near_how="test"),))
    monkeypatch.setitem(bosses.PRESETS, "The King in the Mists", placed)
    rate, share, _ = bosses.adds_near("The King in the Mists", 1.8)
    assert share == 0.2  # the 1.0 m point: no interpolation upward
    assert abs(rate - 0.2 * placed.kills[0].wave * placed.kills[0].share / placed.kills[0].every) < 1e-12


def test_no_preset_refills_flasks_mid_fight():
    for name in (*bosses.REAL, bosses.WORST):
        count, share, how = bosses.flask_refills({"_boss": name})
        assert (count, share) == (0, 0.0) and "Napuatzi" in how


def test_every_preset_is_at_level_82():
    assert all(bosses.PRESETS[n].level == 82 for n in (*bosses.REAL, bosses.WORST))


def test_video_tallies_feed_the_headline_and_the_still_share():
    rate, metres, how = bosses.relocations({"_boss": "Arbiter of Ash"})
    assert abs(rate - 8.0 / 60) < 1e-9 and metres == 4.0 and "fight videos" in how
    assert bosses.still_share({"_boss": "Arbiter of Ash"})[0] == 0.55
    assert bosses.still_share({"_boss": "The Bodach"})[0] is None
    assert bosses.relocations({"_boss": "The Bodach"}, "video")[0] == 0.0  # not tallied (MECHD11: the headline falls back)
    # the worst case reads the fewest TALLIED preset for a gain (AUDIT40 A40-44: an untallied 0 isn't counted)
    assert bosses.relocations({"_boss": bosses.WORST})[0] > 0.0


def test_stay_share_follows_the_relocations_and_the_area_size():
    import math
    ash = {"_boss": "Arbiter of Ash"}
    rate, metres, _ = bosses.relocations(ash, gain=False)
    r = bosses.hit_radius(ash)[0]
    k = rate * math.exp(-(2.0 + r) / metres)
    share, how = bosses.stay_share(ash, 2.0, 8.0)
    assert abs(share - (1 - math.exp(-8 * k)) / (8 * k)) < 1e-12 and "LOW" in how
    assert bosses.stay_share(ash, 3.0, 8.0)[0] > share > bosses.stay_share(ash, 2.0, 16.0)[0]  # bigger keeps, longer loses
    assert abs(bosses.still_there(ash, 2.0, 3.0)[0] - math.exp(-3 * k)) < 1e-12
    # (MECHD11, A41-10) an untallied preset reads its labelled fallback (it moves); the worst case the most-moving preset
    assert bosses.stay_share({"_boss": "The Bodach"}, 2.0, 8.0)[0] < 1.0
    assert bosses.stay_share({"_boss": bosses.WORST}, 2.0, 8.0)[0] < share
    # the "fixed" row: every move the mean length, out only when longer than the reach
    assert bosses.stay_share(ash, 5.0, 8.0, moves="fixed")[0] == 1.0


def test_worst_case_harm_reads_only_tallies_counted_enough_and_keeps_the_rest_as_a_row():
    # the manager 26 Nov 06:32: the highest high end among tallies from two fights of 45 s+ or MEDIUM+; Zarokh's a row
    worst = {"_boss": bosses.WORST}
    eligible = [n for n in bosses.REAL if bosses._counted_enough(n)]
    assert "Zarokh, the Temporal" not in eligible and eligible
    high = max(bosses.RELOCATE_VIDEO_HIGH[n] for n in eligible)
    rate, _, how = bosses.relocations(worst, gain=False)
    assert abs(rate - high / 60) < 1e-9 and "two fights" in how
    row, _, row_how = bosses.relocations(worst, "any", gain=False)
    assert abs(row - max(bosses.RELOCATE_VIDEO_HIGH.values()) / 60) < 1e-9 and "Zarokh" in row_how
    assert bosses.stay_share(worst, 3.1, 7.4)[0] > bosses.stay_share(worst, 3.1, 7.4, "any")[0]
    # a gain reads the fewest among the tallied presets (never an untallied 0: AUDIT40 A40-44)
    assert bosses.relocations(worst)[0] > 0.0


def test_worst_case_gain_leaves_untallied_presets_out_of_its_minimum():
    # AUDIT40 A40-44: the Bodach's untallied 0 must not make every gain reader on the default boss read 0
    worst = {"_boss": bosses.WORST}
    tallied = [n for n in bosses.REAL if n in bosses.RELOCATE_VIDEO]
    rate, _, how = bosses.relocations(worst)
    assert rate > 0 and abs(rate - min(bosses.RELOCATE_VIDEO[n][0] for n in tallied) / 60) < 1e-9
    assert "untallied ones left out" in how
    # (MECHD11, AUDIT41 A41-10, the manager 26 Nov 18:44) a request that names an untallied boss reads a labelled
    # fallback: on a gain the fewest tallied low end, at most its own moves off cooldown; on a harm at least both
    bodach = {"_boss": "The Bodach"}
    ceiling = bosses.relocations(bodach, "skills")[0]
    rate, metres, how = bosses.relocations(bodach)
    assert rate == pytest.approx(min(min(bosses.RELOCATE_VIDEO[n][0] for n in tallied) / 60, ceiling))
    assert metres == bosses.RELOCATE_SKILLS["The Bodach"][1] and "A41-10" in how and "none 0" in how
    high = bosses.relocations(bodach, gain=False)[0]
    assert high >= ceiling and high >= min(bosses.RELOCATE_VIDEO_HIGH[n] for n in tallied) / 60 - 1e-12


def test_absent_is_data_with_no_guessed_zero():
    seconds, share, how = bosses.absent({"_boss": "Zarokh, the Temporal"})
    assert seconds == 14.5 and share is None and "Trial of Time" in how and "length unknown" in how  # bubbles uncounted
    seconds, share, how = bosses.absent({"_boss": "The King in the Mists"})
    assert seconds == 38.0 and "maze" in how
    seconds, share, how = bosses.absent({"_boss": "Vessel of Kulemak"})
    assert seconds == 0.0 and share == 0.45
    seconds, share, how = bosses.absent({"_boss": "Arbiter of Ash"})
    assert (seconds, share) == (0.0, None) and "no data" in how
