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


def test_a_makers_fragment_child_is_held_to_its_real_uses_one_hit_a_group():
    # Escape Shot pressed 0.25 a second, one group a use, all reaching: 0.25 hits a second against PoB's 1.2
    keep, hits = models.fragment_child_keep(0.25, 1.0, 1.0, 1.2)
    assert hits == pytest.approx(0.25) and keep == pytest.approx(0.25 / 1.2)
    # a volcano every 8 s, 17 groups, against PoB's 1.2: more than PoB's rate, kept at PoB's (named, not added)
    keep, hits = models.fragment_child_keep(1 / 8, 17.0, 1.0, 1.2)
    assert keep == 1.0 and hits == pytest.approx(17 / 8)
    assert models.fragment_child_keep(0.0, 1.0, 1.0, 1.2)[0] == 0.0


def test_fragment_reach_needs_one_fragment_of_the_group_near_the_boss():
    assert models.fragment_reach(8, 3.5, 0.0) == pytest.approx(1.0)
    near = models.fragment_reach(8, 3.5, 5.0)
    assert 0.9 < near <= 1.0  # thrown on toward the boss from 5 m: almost surely one lands near
    assert models.fragment_reach(8, 1.0, 9.0) == 0.0
    assert models.fragment_reach(1, 3.5, 5.0) < near


def test_danse_macabre_reads_the_builds_spike_duration():
    sk = models.Skill("Skeletal Warrior", 2, summon={"persistent": True, "limit": 4})
    bone = models.Skill("Bone Offering", 3)
    supports = {3: [models.DANSE_MACABRE]}
    base, _ = models.danse_macabre_model([sk, bone], supports)
    halved, _ = models.danse_macabre_model([sk, bone], supports, {"Bone Offering": 4.0})
    value = lambda mods: mods[0]["value"] if mods else 0.0  # (a "less" MORE: more negative is less up)
    assert value(halved) <= value(base)


def test_energy_feed_reads_a_weapon_attacks_crits_from_its_hands():
    row = {"HitChance": 100, "CritChance": 50, "MainHand.ColdHitAverage": 1000.0, "MainHand.ColdCritAverage": 3000.0}
    feeders = [{"name": "Ice Strike", "uses": 1.0, "speed": 1.0, "why": "", "row": row, "final": 0}]
    gain, crits, _ = models.energy_feed("crit", feeders, {"EnemyAilmentThreshold": 1000.0})
    assert crits == pytest.approx(0.5) and gain > 0  # its hands' crit average reaches the threshold: Energy


def test_the_play_row_reads_escape_shot_used_beside_the_boss():
    maker = {"name": "Escape Shot", "index": 2, "uses": None, "each": 8.0, "fuse": 1.5, "offset": 5.0}
    salvo = {**SALVO, "radius": 0.8, "radius2": 2.1, "makers": [maker]}
    got = models.salvo_repeats(salvo, 0.5, {2: 0.25})
    assert got["extra"] == 0.0  # from 5 m nothing lands within 0.8 m of the boss
    assert got["rows"]["made at the boss"] > got["hits"]
    _, _, note = models.salvo_side_use(0.5, salvo, {2: 0.25})
    assert "beside the boss" in note["play"]


def test_volcano_reach_is_worked_out_from_the_geometry_r76_4():
    # R76-4's table: R 2.3 m, 2 fragments a trigger: 0.88 even over the distance, 0.68 over the area; 4 (eruption) 0.98 / 0.90
    assert models.fragment_reach(2, 2.3, 0.0) == pytest.approx(0.875, abs=0.01)
    assert models.fragment_reach(2, 2.3, 0.0, by_area=True) == pytest.approx(0.68, abs=0.01)
    assert models.fragment_reach(4, 2.3, 0.0) == pytest.approx(0.985, abs=0.01)
    one = models.volcano_reach(2, 16, 2.3)
    assert models.fragment_reach(2, 2.3, 0.0) < one < models.fragment_reach(4, 2.3, 0.0)
    assert models.volcano_reach(2, 16, 2.3, by_area=True) < one
    assert models.volcano_reach(2, 16, 4.0) == pytest.approx(1.0)


def test_escape_shots_arrow_lands_where_you_leapt_from_r76_4():
    assert models.escape_arrow_hits(2.0, 2.4, 0.9)
    assert not models.escape_arrow_hits(5.0, 2.4, 0.9)
    # its fragments from 5 m: few reach the boss; from beside it, all
    far = models.fragment_reach(8, 2.0 + 0.9 + models.FRAGMENT_AUTO_AIM, 5.0)
    assert far < models.fragment_reach(8, 2.0 + 0.9 + models.FRAGMENT_AUTO_AIM, 0.0) == pytest.approx(1.0)
    assert models.fragment_reach(8, 2.0 + 0.9 + models.FRAGMENT_AUTO_AIM_ROW, 5.0) > far


def test_on_death_rows_say_zero_on_a_lone_boss_and_name_the_adds_undercount():
    assert models.on_death_rows({"Blood Boil"}, set(), {}) == []  # its text not read as on-death: no row
    lone = models.on_death_rows({"Blood Boil"}, {"Blood Boil"}, {})
    assert len(lone) == 1 and lone[0]["value"] == "0 on a lone boss" and "UNDERCOUNT" not in lone[0]["basis"]
    adds = models.on_death_rows({"Blood Boil", "Feeding Frenzy II"}, {"Blood Boil", "Feeding Frenzy II"},
                                {"AddKillsPerSecond": 0.5})
    # (R76-10: Feeding Frenzy II has no death burst: no row for it, even if a description matched)
    assert len(adds) == 1 and "UNDERCOUNT" in adds[0]["basis"] and adds[0]["label"].startswith("Blood Boil")


def test_lifelong_friend_speeds_companion_revival_only_when_all_minions_are_companions():
    wolf = models.Skill(name="Summon Wolf", group=1, summon={"limit": 1, "reviveSpeed": 1.0, "persistent": True})
    line = ["Minions Revive 35% faster if all your Minions are Companions"]
    raw = [{"name": "Summon Wolf", "minions": True, "companion": True, "disabled": False}]
    out, notes = models.lifelong_friend([wolf], line, raw)
    assert out[0].summon["reviveSpeed"] == pytest.approx(1.35) and notes[0]["value"] == "+35% revival speed"
    raw2 = raw + [{"name": "Raise Zombie", "minions": True, "disabled": False}]
    out2, notes2 = models.lifelong_friend([wolf], line, raw2)
    assert out2[0].summon["reviveSpeed"] == 1.0 and notes2[0]["value"] == "off"
    assert models.lifelong_friend([wolf], [], raw) == ([wolf], [])


def test_full_mana_energy_counts_the_other_skills_mana_spend_too():
    # (MECHB84; GEM56, an OVERCOUNT) the main 5 of 20 regenerated: 75% on full Mana; + 5 a second from side skills: 50%
    texts = ["Meta Skills gain 25% increased Energy while on Full Mana"]
    stats = {"ManaPerSecondCost": 5.0, "ManaRegenRecovery": 20.0}
    assert models.full_mana_energy(texts, stats)[0] == pytest.approx(18.75)
    value, notes = models.full_mana_energy(texts, stats, 5.0, "Frost Wall 10 Mana x 0.5/s")
    assert value == pytest.approx(12.5) and "Frost Wall" in notes[0]["basis"]
    assert models.full_mana_energy(texts, stats, 30.0)[0] == 0.0
