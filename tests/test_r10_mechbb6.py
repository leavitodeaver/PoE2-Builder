"""MECHBB6 (R10 MECH-B2): AUDIT66 A66-99. PoB rounds a skill's cost AFTER the 1.0 totem cost MORE (CalcOffence
2321-2330), so the readers take PoB's own cost back out of the UNROUNDED ManaCostRaw (recovery.totem_own_cost), not
the rounded ManaCost over the factor."""
from __future__ import annotations

import math
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models, recovery
from builder.search.models import Skill


@pytest.fixture(autouse=True)
def _pob_data_05(monkeypatch):
    """(MAINFIX1, AUDIT96 403p) This file pins its 1.0 corrections over PoB's 0.5 numbers: models.pob_data_05() and
    data10.active() say which PoB data is in force, and the corrections step aside over PoB's approved 1.0 data overlay
    (on by default since 14 Dec), whose numbers are 1.0's already. So every test here sets the 0.5 data; a test that
    sets models.POB_DATA_05 itself still wins. (checked for Earthshatter: the overlay's act_str.lua spike_slam_max_spikes
    by level, 5 / 6 / 7 / ... / 9 at 20, equals models.EARTHSHATTER_SPIKES_1_0; AUDIT96 checked the cast times. The
    overlay side of the other corrections here is pinned by no test: UNVERIFIED per model.)"""
    from builder.pob import data10

    monkeypatch.setattr(models, "POB_DATA_05", True)
    monkeypatch.setattr(data10, "active", lambda *a, **k: False)


def _more(factor, skill="Shockwave Totem", pool="Mana"):
    return models.raw_mod(f"{pool}Cost", "MORE", 100 * (factor - 1), skill, tag=recovery.TOTEM_COST_TAG)


def _pob(cost, factor, rate, flat=0.0):
    """PoB's fields for a cost `cost` a use (`flat` of it a BASE total cost, added after the MORE), at `rate` uses a
    second, under a TotemCost10 MORE `factor` (< 1: ceil, CalcOffence 2327-2328), which PoB rounds to 2 decimals
    (ModList.lua 187)."""
    factor = recovery.pob_round(factor)
    variable = cost - flat
    shown = math.ceil(variable * factor) + flat
    return {"ManaCost": shown, "ManaCostRaw": variable * factor + flat, "ManaPerSecondCost": shown * rate}


@pytest.mark.parametrize("cost", [91.0, 50.0])
def test_pobs_own_cost_comes_back_from_the_floor(cost):
    floor = recovery.TOTEM_COST_FLOOR
    own = _pob(cost, floor, 1.5)
    assert own["ManaCost"] == 1  # (PoB's ceil: the rounded field says 1 a use)
    got = recovery.totem_own_cost(own, [_more(floor)], "Shockwave Totem")
    each, per_second, factor = got["Mana"]
    assert factor == pytest.approx(floor)
    assert each == pytest.approx(cost) and per_second == pytest.approx(cost * 1.5)
    # (the old reading, the rounded cost over the factor: 1 / 0.01 = 100 a use)
    assert own["ManaCost"] / factor == pytest.approx(100.0)
    # (the old 1e-4 floor was a factor of 0.00 inside PoB: the cost erased, real PoB POE2T14431)
    assert recovery.pob_round(1e-4) == 0.0


def test_the_factor_is_the_one_pob_applies_rounded_to_two_decimals():
    # (real PoB POE2T14430: a 104-Mana Fireball in a Spell Totem at x0.16683: ManaCost 18, ManaCostRaw 17.68 = 104 x 0.17)
    own = {"ManaCost": 18.0, "ManaCostRaw": 17.68, "ManaPerSecondCost": 26.91}
    each, per_second, factor = recovery.totem_own_cost(own, [_more(0.16683, "Fireball")], "Fireball")["Mana"]
    assert factor == pytest.approx(0.17) and each == pytest.approx(104.0) and per_second == pytest.approx(104 * 1.495)
    # (and totem_cost_10 installs the factor already rounded, so PoB applies what the readers divide out)
    stats = {"TotemPlacementSpeed": 1.5, "Speed": 1.0, "ManaCost": 104.0, "ManaPerSecondCost": 155.48}
    import os
    os.environ["POE2_RULES"], old = "1.0", os.environ.get("POE2_RULES")
    try:
        mods, _ = recovery.totem_cost_10(stats, "Fireball", {"Mana": 0.16683})
    finally:
        if old is None:
            os.environ.pop("POE2_RULES")
        else:
            os.environ["POE2_RULES"] = old
    assert mods[0]["value"] == pytest.approx(-83.0)


def test_no_more_installed_reads_pobs_figures_as_they_are():
    own = {"ManaCost": 91.0, "ManaCostRaw": 90.6, "ManaPerSecondCost": 137.5, "LifeCost": 0.0}
    assert recovery.totem_own_cost(own, [], "Shockwave Totem")["Mana"] == (91.0, 137.5, 1.0)
    # (another skill's MORE isn't this main's)
    assert recovery.totem_own_cost(own, [_more(0.01, "Fireball")], "Shockwave Totem")["Mana"] == (91.0, 137.5, 1.0)


def test_a_flat_total_cost_isnt_scaled_by_the_more():
    # (pact10's PACT_TAG BASE ManaCost line: PoB adds it after the MORE, CalcOffence 2338)
    pact = models.raw_mod("ManaCost", "BASE", 20.0, "Shockwave Totem", tag="Pact")
    own = _pob(111.0, 0.01, 2.0, flat=20.0)
    each, per_second, _ = recovery.totem_own_cost(own, [_more(0.01), pact], "Shockwave Totem")["Mana"]
    assert each == pytest.approx(111.0) and per_second == pytest.approx(222.0)


def test_life_has_no_raw_field_and_is_held_to_the_floors_bound():
    own = {"LifeCost": 1.0, "LifePerSecondCost": 2.0}
    each, per_second, factor = recovery.totem_own_cost(own, [_more(0.01, pool="Life")], "Shockwave Totem")["Life"]
    assert each == pytest.approx(100.0) and per_second == pytest.approx(200.0)  # (<= 1 / TOTEM_COST_FLOOR a use)


def test_a_larger_factor_reads_back_exactly_too():
    own = _pob(91.0, 0.3, 1.0)  # (ceil(27.3) = 28 shown)
    assert own["ManaCost"] == 28
    assert recovery.totem_own_cost(own, [_more(0.3)], "Shockwave Totem")["Mana"][0] == pytest.approx(91.0)


@pytest.mark.parametrize("cost", [91.0, 50.0])
def test_no_placement_made_then_uses_spend_pobs_cost_not_ten_thousand(monkeypatch, cost):
    # (the last pass's ratio was 0, its MORE at the floor; this pass a count main's totems are up and use the skill:
    # each use costs PoB's own cost, not the rounded 1 over the factor)
    monkeypatch.setenv("POE2_RULES", "1.0")
    floor = recovery.TOTEM_COST_FLOOR
    fake = SimpleNamespace(mods=[_more(floor)], totem_cut="count")
    main = Skill("Shockwave Totem", 1, attack=True)
    own = {**_pob(cost, floor, 1.0), "Speed": 2.0}
    spend, held, _ = assumptions.Assumptions.totem_use_spend(fake, main, own, 3.0)
    assert held["Mana"] == pytest.approx(floor)
    # (MODEL15: under 1.0 a Shockwave Totem main's uses are its Shockwave Slam's, x0.3 of the 0.5 cost PoB reads)
    k = models.totem_use_cost_1_0(models.TOTEM_BUILT_IN["Shockwave Totem"])[0]
    assert k == pytest.approx(0.3) and spend["Mana"] == pytest.approx(cost * 2.0 * 3.0 * k)


# --- Verglas reads Midnight Zenith's crystals with the boss walking out (MECHBB5's 3cbac5bbd rule; an OVERCOUNT) ---

def test_midnight_breaks_standing_boss_unchanged():
    level = {}
    old = models.midnight_breaks(2.0, 4.0, 3000.0, 0.2, level, 10.0, 4768.0)
    assert models.midnight_breaks(2.0, 4.0, 3000.0, 0.2, level, 10.0, 4768.0, 0.0) == old
    assert "walks out" not in old[2]


def test_midnight_breaks_walk_out_cuts_the_crystals_verglas_reads():
    level = {}
    still, life, _ = models.midnight_breaks(2.0, 4.0, 3000.0, 0.2, level, 10.0, 4768.0)
    walked, life2, how = models.midnight_breaks(2.0, 4.0, 3000.0, 0.2, level, 10.0, 4768.0, 0.5, "test moves")
    assert life2 == life and 0 < walked < still
    # (the same count Midnight Zenith's own model scores as explosions on the boss)
    made = 2.0 * models.MIDNIGHT_DEFAULTS[models.MIDNIGHT_PETALS_STAT] / models.MIDNIGHT_DEFAULTS[models.MIDNIGHT_NEED_STAT] \
        * models.MIDNIGHT_DEFAULTS[models.MIDNIGHT_PER_STAT]
    hit_time = math.ceil(4768.0 / 3000.0) / 4.0
    assert walked == pytest.approx(models.midnight_explosions(made, hit_time, 0.2, 10.0, 10.0, 0.5))
    assert "walks out" in how and "test moves" in how and f"{still:.3f}" in how


def test_verglas_gain_falls_with_the_walk_out():
    main = Skill("Ice Strike", 1, attack=True, melee=True)
    still = models.midnight_breaks(2.0, 4.0, 3000.0, 0.2, {}, 10.0, 4768.0)
    walked = models.midnight_breaks(2.0, 4.0, 3000.0, 0.2, {}, 10.0, 4768.0, 0.5)
    gain = lambda got: models.verglas_model(main, [models.VERGLAS], 0.0, 0.0, "", "", 0.0, 0.0, "",
                                            others=(("Midnight Zenith", got[0], got[1], got[2]),))[0][0]["value"]
    assert gain(walked) < gain(still)


# --- Forge Hammer: a lodged hammer's Fissures wait a fixed time for their cry (MECHBB5's leftover (4); a small UNDER) ---

def test_forge_lodged_wait_is_the_cry_period_less_the_cycle_at_least_the_cast():
    # (a cry every 10 s, a 1 s throw + 8 s cooldown: lands 9 s after the last shatter, waits 1 s)
    assert models.forge_lodged_wait(1.0, 8.0, 0.1, 0.5) == pytest.approx(1.0)
    # (cries come oftener than throws: cried as soon as it lands, the cry's own cast)
    assert models.forge_lodged_wait(1.0, 8.0, 0.5, 0.88) == pytest.approx(0.88)
    assert models.forge_lodged_wait(1.0, 8.0, 0.0, 0.88) == 0.0


def test_forge_stay_beats_the_uniform_window_for_a_moving_boss():
    from builder.search import bosses
    boss = next(({"_boss": n} for n in getattr(bosses, "PRESETS", []) if bosses.relocations({"_boss": n}, gain=False)[0] > 0),
                None)
    if boss is None:
        pytest.skip("no moving preset")
    there, fixed, how = assumptions.forge_stay(boss, 1.5, 1.0, 8.0, 0.5, 0.88, 12.0)
    old = bosses.stay_share(boss, 1.5, models.detonated_wait(0.5, 12.0))[0]
    assert there == pytest.approx(bosses.still_there(boss, 1.5, 0.88)[0])
    assert there >= old and f"x{old:.2f}" in how and "0.88 s" in how


# --- Minion Pact's cut on its own group's copy only (MECH149's item; PoB tags by skill name) ---

def test_minion_pact_cut_reaches_only_the_main_groups_copy():
    zombies = Skill("Raise Zombie", summon={"limit": 6, "duration": 0, "persistent": True, "undead": True})
    main = Skill("Spark", group=3, spell=True,
                 support_stats={models.MINION_PACT_STAT: 100, "support_minion_pact_damage_+%_final": 30})
    other = Skill("Spark", group=4, spell=True)  # (a second Spark group without Minion Pact)
    stats = {"Speed": 2.0, "Life": 2000, "_minion_lives": {"Raise Zombie": 1500}}
    mods, _ = models.minion_pact_model([zombies, main, other], main, stats)
    assert len(mods) == 1 and mods[0]["skill"] == "Spark" and mods[0]["group"] == 3


def test_minion_pact_no_minion_cut_reaches_only_the_main_groups_copy():
    """(TRAIN173, AUDIT66 A66-103) MECH149's 891a7f18a 'no minion to drain' return is main-group-only too."""
    main = Skill("Spark", group=3, spell=True,
                 support_stats={models.MINION_PACT_STAT: 100, "support_minion_pact_damage_+%_final": 30})
    other = Skill("Spark", group=4, spell=True)
    mods, notes = models.minion_pact_model([main, other], main, {"Speed": 2.0, "Life": 2000}, temporary=0.0)
    assert "no minion to drain" in notes[0]["label"]
    assert len(mods) == 1 and mods[0]["group"] == 3


class _ShatterBuild:
    """A fake build that stops Assumptions.models right after its per-pass resets (main_group raises)."""
    stats = {}

    def main_group(self):
        raise RuntimeError("stop after the resets")


def test_forge_shatters_is_reset_for_each_candidate():
    build = _ShatterBuild()
    a = assumptions.Assumptions.__new__(assumptions.Assumptions)
    a.build = build
    # candidate 1: a main Forge Hammer in group 1 shattered 0.111 times a second
    build.forge_shatters = {1: (0.111, "its hammers shattered by your Warcries")}
    with pytest.raises(RuntimeError):
        a.models([])
    assert build.forge_shatters == {}  # (candidate 2, no Forge Hammer block writing: no rate left from candidate 1)
    # a block that writes this pass merges into the fresh dict as before
    build.forge_shatters = {**(build.forge_shatters or {}), 2: (0.05, "x")}
    assert build.forge_shatters == {2: (0.05, "x")}


# --- AUDIT65 A65-206(a) / A65-228: a request that bans the lodged cycle's entry gets PoB's rate back ---

def test_banning_the_lodged_entry_keeps_pobs_rate_with_the_lodged_cycle_as_a_row():
    hammer = Skill("Forge Hammer", 1, attack=True, melee=True)
    lodged, _ = models.forge_hammer_loop_model(hammer, 0.125, 1.0, 8.0, 0.05, set())
    assert lodged and lodged[0]["value"] < 0  # (cries every 20 s: one throw a cry, below PoB's 1 / 8 s)
    mods, notes = models.forge_hammer_loop_model(hammer, 0.125, 1.0, 8.0, 0.05, {models.FORGE_LODGED_ENTRY})
    assert mods == [] and notes[0]["value"] == "x1" and notes[0]["entry"] == models.FORGE_LODGED_ENTRY
    assert "banned" in notes[0]["label"] and "x0.400" in notes[0]["basis"]
    # (no Warcry: the ban changes nothing, the loop stays the headline)
    assert (models.forge_hammer_loop_model(hammer, 0.125, 1.0, 8.0, 0.0, {models.FORGE_LODGED_ENTRY})
            == models.forge_hammer_loop_model(hammer, 0.125, 1.0, 8.0, 0.0, set()))


# --- RESEARCH102 R102-50 (VOL-1): a side Volcano's random sprays over the boss's path ---

VOLCANO_SETS = [{"label": "Projectiles", "ProjectileCount": 5, "AreaOfEffectRadius": 6, "Duration": 8}]


def test_volcano_spray_spreads():
    # the boss on the Volcano: an even-in-distance spread puts (rho + r) / reach of the landings on it, an even disc
    # ((rho + r) / reach)^2; far away, none
    assert models.volcano_spray_share(0.0, 3.0, 1.1) == pytest.approx(1.1 / 3, rel=1e-3)
    assert models.volcano_side_hits(5, 3.0, 1.1, 8.0, 0.0, 0.0) == pytest.approx(5 * (1.1 / 3) ** 2)
    assert models.volcano_spray_share(5.0, 3.0, 1.1) == 0.0
    # off-centre, the even-in-distance share falls (more near the middle)
    assert models.volcano_spray_share(2.0, 3.0, 1.1) < models.volcano_spray_share(0.0, 3.0, 1.1)


def test_side_volcano_scale_falls_as_the_boss_walks_off():
    still, how, rows = models.volcano_side_model("Volcano", VOLCANO_SETS, 0.5, 1.0, 0.5, 1.0, (0.0, 0.0, "standing"))
    assert still == pytest.approx(5 * (1.1 / 3) ** 2) and "R102-50" in how and "even in distance" in rows
    moving, _, _ = models.volcano_side_model("Volcano", VOLCANO_SETS, 0.5, 1.0, 0.5, 1.0, (12 / 60, 4.0, "moves"))
    long_life, _, _ = models.volcano_side_model("Volcano", VOLCANO_SETS, 0.5, 1.0, 0.125, 1.0, (12 / 60, 4.0, "moves"))
    assert long_life < moving < still  # (a Volcano left 8 s loses more of the boss than one recast every 2 s)
    # a faster projectile stretches the reach: fewer of a spray on a boss standing on it
    assert models.volcano_side_model("Volcano", VOLCANO_SETS, 0.5, 1.5, 0.5, 1.0, (0.0, 0.0, ""))[0] < still
    # nothing to read: no Projectiles set, or not pressed
    assert models.volcano_side_model("Volcano", [{"label": "Eruption"}], 0.5, 1.0, 0.5, 1.0, (0.2, 4.0, ""))[0] == 1.0
    assert models.volcano_side_model("Volcano", VOLCANO_SETS, 0.5, 1.0, 0.0, 1.0, (0.2, 4.0, ""))[0] == 1.0


def test_side_volcano_scored_at_its_eruption_adds_its_sprays():
    # (POE2T14443: PoB scores a side Volcano's Eruption by its casts and no spray) each press adds its Volcano's sprays
    sets = [{"label": "Eruption", "AverageDamage": 96.0}, {**VOLCANO_SETS[0], "AverageDamage": 72.0}]
    moves = (12 / 60, 4.0, "moves")
    timed, _, _ = models.volcano_side_model("Volcano", sets, 0.5, 1.0, 0.125, 1.0, moves)
    added, how, rows = models.volcano_side_model("Volcano", sets, 0.5, 1.0, 0.125, 1.0, moves, timer=False)
    assert added == pytest.approx(1 + 16 * timed * 72 / 96)  # (8 s a Volcano: 16 sprays, each `timed` hits)
    assert "no spray" in rows and "PoB scores its Eruption" in how
    # pressed every 2 s (Limit 1): 4 sprays a Volcano
    four, _, _ = models.volcano_side_model("Volcano", sets, 0.5, 1.0, 0.5, 1.0, moves, timer=False)
    assert four == pytest.approx(1 + 4 * models.volcano_side_model("Volcano", sets, 0.5, 1.0, 0.5, 1.0, moves)[0] * 0.75)


def test_press_model_reports_a_side_volcano_s_presses_at_either_set():
    main = {"index": 1, "name": "Spark", "speed": 2.0}
    volcano = {"index": 2, "name": "Volcano", "speed": 0.84, "castTime": 1.0, "duration": 8.0, "repeats": 1}
    _, notes = models.press_model([dict(main), volcano], 1, {2})
    note = next(n for n in notes if n["label"].startswith("Volcano"))
    assert note["presses"] > 0 and note["timer"] is False


# --- Stampede's hits a use for the hit readers (the manager 10 Dec 00:56, after A65-212) ---

STAMPEDE_SETS = [{"label": "Slam", "AreaOfEffectRadius": 32, "Speed": 1.0},
                 {"label": "Footsteps", "AreaOfEffectRadius": 12, "Speed": 1.0},
                 {"label": "Explosion", "AreaOfEffectRadius": 12, "AreaOfEffectRadiusSecondary": 32, "Speed": 1.0}]
STAMPEDE_DPS = {"Slam": 1000.0, "Footsteps": 300.0, "Explosion": 100.0}


def test_stampede_tags_its_hits_a_use():
    counts, _ = models.stampede_counts(STAMPEDE_SETS)
    mods, _ = models.stampede_model("Slam", STAMPEDE_SETS, STAMPEDE_DPS)
    assert mods[0][models.HIT_CUT_PER_USE] == pytest.approx(sum(counts.values()))
    assert sum(counts.values()) == pytest.approx(1 + 2 * 1.2 / models.STAMPEDE_STEP)
    # a tagged mod is hits a use, not a time cut; it reaches build.main_hits_per_use
    assert models.hit_cut_of(mods, None, "Stampede") is None
    assert models.hits_per_use_of(mods, None, "Stampede") == pytest.approx(sum(counts.values()))


def test_stampede_run_up_play_tags_the_play_it_chooses():
    mods, _ = models.stampede_model("Slam", STAMPEDE_SETS, STAMPEDE_DPS, 1.0, free_runup=False)
    more = next((m for m in mods if m["name"] == "DPS"), None)
    counts, _ = models.stampede_counts(STAMPEDE_SETS)
    if more is not None:  # (the run-up taken: its hits; the Slam alone: PoB's one, no DPS mod or tagged 1)
        assert more[models.HIT_CUT_PER_USE] in (pytest.approx(sum(counts.values())), 1.0)


# --- the manager 10 Dec 02:05 (1): a side Volcano's Slam sprays and its sprays' Ignite ---

def test_side_volcano_slam_sprays_add_at_most_ten_a_volcano():
    sets = [{"label": "Eruption", "AverageDamage": 96.0}, {**VOLCANO_SETS[0], "AverageDamage": 72.0}]
    moves = (12 / 60, 4.0, "moves")
    hits = models.volcano_side_model("Volcano", sets, 0.5, 1.0, 0.125, 1.0, moves)[0]
    plain = models.volcano_side_model("Volcano", sets, 0.5, 1.0, 0.125, 1.0, moves, timer=False)[0]
    slam, how, rows = models.volcano_side_model("Volcano", sets, 0.5, 1.0, 0.125, 1.0, moves, timer=False,
                                                slams=(0.5, "Boneshatter"))
    assert slam == pytest.approx(plain + 4 * hits * 0.75)  # (0.5 Slams/s over its 8 s: 4 more sprays)
    assert "Boneshatter" in how and "no Slam sprays" in rows
    capped = models.volcano_side_model("Volcano", sets, 0.5, 1.0, 0.125, 1.0, moves, timer=False, slams=(5.0, "x"))[0]
    assert capped == pytest.approx(plain + 10 * hits * 0.75)  # (volcano_slam_unscalable_limit 10)
    timed = models.volcano_side_model("Volcano", sets, 0.5, 1.0, 0.125, 1.0, moves, slams=(0.5, "x"))[0]
    assert timed == pytest.approx(hits * 20 / 16)  # (on the hit timer: PoB's 16 timed sprays, the game's 20)


def test_side_volcano_ignite_from_its_sprays():
    new, flat, old = models.volcano_side_ignite(0.2, 0.15, 3.0, 2.25)
    assert old == pytest.approx(0.15) and new == pytest.approx(0.15 * 3.25) and flat == pytest.approx(0.15 * 4)
    assert models.volcano_side_ignite(2.0, 0.6, 3.0, 2.25)[0] == pytest.approx(1.0)  # (capped at the most that count)
    assert models.volcano_side_ignite(0.0, 0.6, 3.0, 2.25) == (1.0, 1.0, 1.0)


# --- the manager 10 Dec 02:05 (2): Bonestorm's spikes a release for the hit readers ---

def test_bonestorm_spikes_a_release():
    main = Skill("Bonestorm", 1, spell=True)
    main.level_stats = {"base_number_of_allowed_bone_storm_projectiles": 20}
    mods, notes = models.bonestorm_model(main)
    assert models.bonestorm_spikes(mods) == 20 and "hit readers count the 20 spikes" in notes[0]["basis"]
    # under a Spells-in-a-circle line: one spike a release, no tag
    circle, _ = models.bonestorm_circle(["Spells fire Projectiles in a circle"], mods, notes)
    assert models.bonestorm_spikes(circle) == 1.0
    # the tag is hits a use, not a time cut, and multiplies with multi_set_model's spike + explosion
    tag = [models.with_per_use(models.raw_mod("DPS", "MORE", 0.0, "Bonestorm"), 20)]
    assert models.hit_cut_of(tag, None, "Bonestorm") is None
    assert models.hits_per_use_of(tag, 2.0, "Bonestorm") == 40


# --- POBA2B rank 569: Corpsewade's Decompose explosion at its own 0% base crit ---

def test_corpsewade_decompose_explosion_has_no_base_crit():
    groups = [{"index": 3, "source": "Item:12:Corpsewade, Iron Greaves", "skills": [{"name": "Decompose"}]},
              {"index": 4, "source": "Item:13:Cursecarver, Acrid Wand", "skills": [{"name": "Decompose"}]},
              {"index": 5, "source": None, "skills": [{"name": "Decompose"}]}]
    mods, notes = models.corpsewade_crit(groups)
    assert mods == [{**models.raw_mod("CritChanceBase", "OVERRIDE", 0, "Decompose"), "group": 3}]
    assert "0%" in notes[0]["label"]
    assert models.corpsewade_crit(groups[1:]) == ([], [])


# --- POBA2B rank 584: Supporting Fire's Command: Death From Above ---

def test_death_from_above_presses_are_all_charged_and_counted():
    squad = models.Skill("Supporting Fire", group=3, summon={"limit": 1, "persistent": True})
    main = models.Skill("Lightning Arrow", group=1)
    mods, notes, presses = models.command_press_time([squad, main], main, general=False)
    assert presses["Command: Supporting Fire"][0] == pytest.approx(1 / 10)  # (one minion, its 10 s cooldown)
    # every press's 0.7 s cast charged, not only the extra presses: 0.07 of the player's time
    assert len(mods) == 1 and mods[0][models.PLAYER_TIME_KEY]
    assert mods[0]["value"] == pytest.approx(-100 * 0.07, abs=1e-3)
    assert "rank 584" in notes[0]["basis"]
    # a Command-use reader counts it (command_uses: COMMANDS' rows)
    assert models.command_uses([squad])[0] == pytest.approx(1 / 10)


def test_the_totem_cost_scales_a_pacts_flat_cost_too(monkeypatch):
    """The manager 10 Dec 02:05 (4): the MORE scales PoB's base cost only; the pact's flat BASE line, added after it, now
    gets flat x (factor - 1) beside it, so PoB charges factor x the whole cost, and the readers still read it back."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    pact = models.raw_mod("ManaCost", "BASE", 20.0, "Shockwave Totem", tag="PyromanticPact10")
    stats = {"TotemPlacementSpeed": 1.5, "Speed": 1.0, "ManaCost": 111.0, "ManaPerSecondCost": 166.5}
    mods, _ = recovery.totem_cost_10(stats, "Shockwave Totem", {"Mana": 2.5}, [pact])
    more = [m for m in mods if m["type"] == "MORE"]
    base = [m for m in mods if m["type"] == "BASE"]
    assert more[0]["value"] == pytest.approx(150.0)
    assert base[0]["value"] == pytest.approx(30.0) and base[0]["tag"] == recovery.TOTEM_COST_TAG
    # (PoB: 91 x 2.5 + 20 + 30 = 277.5 = 2.5 x 111, the whole cost scaled)
    raw = 91.0 * 2.5 + 20.0 + 30.0
    assert raw == pytest.approx(2.5 * 111.0)
    own = {"ManaCost": raw, "ManaCostRaw": raw, "ManaPerSecondCost": raw * 1.5}
    each, per_second, factor = recovery.totem_own_cost(own, [*mods, pact], "Shockwave Totem")["Mana"]
    assert factor == pytest.approx(2.5) and each == pytest.approx(111.0) and per_second == pytest.approx(166.5)
    # (no flat line: the MORE alone, as before; the ratio-None formula scales the flat too)
    assert [m["type"] for m in recovery.totem_cost_10(stats, "Shockwave Totem", {"Mana": 2.5})[0]] == ["MORE"]
    assert [m["type"] for m in recovery.totem_cost_10(stats, "Shockwave Totem", None, [pact])[0]] == ["MORE", "BASE"]
    # (another skill's pact isn't this main's)
    other = models.raw_mod("ManaCost", "BASE", 20.0, "Fireball", tag="PyromanticPact10")
    assert [m["type"] for m in recovery.totem_cost_10(stats, "Shockwave Totem", {"Mana": 2.5}, [other])[0]] == ["MORE"]
