"""PARSE7: the 1.0 item lines lane (AUDIT98's A67-355 / A67-357 / A67-363 on parse-3, then the triggered-skill lines)."""
from __future__ import annotations

import inspect
import math
import pathlib

import pytest

from builder.search import assumptions, boss_hits, parse5_lines

SEEN = {"enemySkillTime": 0.9, "EvadeChance": 20, "EffectiveBlockChance": 10, "EffectiveProjectileBlockChance": 10,
        "_boss": None}


def test_cost_hits_is_the_defence_cadence_not_the_benefit_pace():
    rate, how = parse5_lines.cost_hits(SEEN)
    assert rate == pytest.approx(boss_hits.landing_hits(SEEN))
    assert "defence cadence" in how
    # the benefit pace counts fewer hits (LOW, "Not for defences"): a loss or cost read at it is too rare
    assert boss_hits.gain_hits(SEEN)[0] < rate


def test_daresso_losses_at_the_cost_cadence():
    """A67-355 (AUDIT98 404v): Daresso's Dance is lost per damaging hit, a cost: read at cost_hits, not gain_hits."""
    src = inspect.getsource(assumptions.Assumptions.models)
    call = src[src.index("p5_dance.daresso_model("):]
    call = call[:call.index("hand_mods, hand_notes")]
    assert "p5_dance.cost_hits(dance_seen)" in call and "gain_hits" not in call
    gain = "Gain 1 Daresso's Dance whenever you Consume a Frenzy Charge"
    lose = "Lose 1 Daresso's Dance when you take damage from a Hit"
    cost = parse5_lines.cost_hits(SEEN)
    benefit = boss_hits.gain_hits(SEEN)
    at_cost = parse5_lines.daresso_model([gain, lose], 0.5, "f", *cost)[0][0]["scale"]
    at_benefit = parse5_lines.daresso_model([gain, lose], 0.5, "f", *benefit)[0][0]["scale"]
    assert at_cost < at_benefit  # more losses, fewer stacks: the old pace overcounted


def test_self_armour_cut_reads_its_own_cost_share():
    """A67-357 (AUDIT98 404v): own_break's taken-Break share for the Armour cut (a cost) is read at the cost cadence;
    Divine Strikes (a gain) keeps the benefit pace."""
    src = inspect.getsource(assumptions.Assumptions.models)
    assert "parse5_lines.self_armour_model(texts, p5_cost, p5_cost_how)" in src
    assert "parse5_lines.cost_hits(p5_seen)[0] * p5_kind_share" in src
    taken = ["Hits against you Break Armour equal to 50% of Physical Damage"]
    lo = parse5_lines.own_break(taken, 2000, 0, boss_hits.gain_hits(SEEN)[0], 400)[0]
    hi = parse5_lines.own_break(taken, 2000, 0, parse5_lines.cost_hits(SEEN)[0], 400)[0]
    assert hi > lo


def test_parse6_crit_blend_drops_only_the_crit_overrides():
    """A67-363 (AUDIT98 404x): PARSE6's crit blend replaces Nebuloch's / the Shrines' CritChance overrides only; The
    Hammer of Faith's Skill Speed INC mods (SHRINE_TAG) stay."""
    src = inspect.getsource(assumptions.Assumptions.models)
    assert 'm.get("tag") in (NEBULOCH_TAG, SHRINE_TAG)\n' in src
    assert 'and m.get("name") == "CritChance")]' in src
    assert 'hand_mods = [m for m in hand_mods if m.get("tag") not in (NEBULOCH_TAG, SHRINE_TAG)]' not in src


# --- item-granted triggers (parse7_lines) ------------------------------------------------------------------------------
from builder.search import models, parse7_lines  # noqa: E402

SCREAM = "Trigger Eternal Screams when you Pin a target"
KAOM = ["Gain 1 Crushing Pressure every 0.25 seconds while stationary, up to a maximum of 15",
        "Consume 1 Crushing Pressure to Trigger Mountain's Wake every 0.2 seconds while moving"]


def _skills():
    return [models.Skill("Bone Cage", group=1, spell=True),
            models.Skill("Eternal Screams", group=3, spell=True, skill_id="EternalScreamsPlayer"),
            models.Skill("Mountain's Wake", group=4, attack=True, skill_id="TriggeredMountainsWakePlayer")]


def test_eternal_screams_at_the_boss_pinned_share():
    assert parse7_lines.screams_rate(0.5)[0] == pytest.approx(1.0)
    assert parse7_lines.screams_rate(0.0)[0] == 0.0
    skills = _skills()
    mods, notes, groups = parse7_lines.item_trigger_lines([SCREAM], skills, skills[0], 0.25, False, 0.0)
    assert groups == {3}
    rate = next(m for m in mods if m["key"] == "triggerRate")
    assert rate["value"] == pytest.approx(0.5) and rate["group"] == 3 and rate["skill"] == "Eternal Screams"
    # no Pin: rate 0, no group counted
    mods, notes, groups = parse7_lines.item_trigger_lines([SCREAM], skills, skills[0], 0.0, False, 0.0)
    assert groups == set() and "doesn't Pin" in notes[0]["basis"]


def test_mountains_wake_from_standing_and_moving_time():
    rate, how, row = parse7_lines.mountain_rate(KAOM, False, 0.2)
    assert rate == pytest.approx(min(4 * 0.8, 5 * 0.2))
    assert row == pytest.approx(20 / 9)
    assert parse7_lines.mountain_rate(KAOM, False, 0.0)[0] == 0.0  # never moves: the bank is never spent
    assert parse7_lines.mountain_rate(KAOM, True, 0.2)[0] == 0.0  # walks all fight: never banks
    assert parse7_lines.mountain_rate(KAOM, False, 0.9)[0] == pytest.approx(4 * 0.1)  # bank-limited
    assert parse7_lines.mountain_rate(KAOM[1:], False, 0.2) == (0.0, "", 0.0)  # both lines needed
    skills = _skills()
    mods, notes, groups = parse7_lines.item_trigger_lines(KAOM, skills, skills[0], 0.0, False, 0.2)
    assert groups == {4} and any("row" in n["label"] for n in notes)


def test_item_triggers_skip_a_granted_main_and_a_missing_group():
    skills = _skills()
    assert parse7_lines.item_trigger_lines([SCREAM], skills, skills[1], 0.5, False, 0.0) == ([], [], set())
    mods, notes, groups = parse7_lines.item_trigger_lines([SCREAM], skills[:1], skills[0], 0.5, False, 0.0)
    assert mods == [] and groups == set() and "no Eternal Screams group" in notes[0]["basis"]


def test_item_triggers_wired_and_ledger_entries():
    from builder import ledger

    src = inspect.getsource(assumptions.Assumptions.models)
    assert "parse7_lines.item_trigger_lines(" in src and "doom_groups | p7_groups" in src
    assert ledger.model_entry(SCREAM).id == "parse7-model-eternal-screams"
    for line in KAOM:
        assert ledger.model_entry(line).id == "parse7-model-mountains-wake"


# --- Deflect lines (parse7_lines) --------------------------------------------------------------------------------------
PER_DEFLECT = "+5% of Armour also applies to Elemental Damage per 5% Chance to Deflect that Hit"
LUCKY = "Chance to Deflect Hits is Lucky if Stealth has broken Recently"


def test_armour_per_deflect_whole_steps():
    mods, notes = parse7_lines.armour_per_deflect([PER_DEFLECT], 11.0)
    assert mods[0]["line"] == "+1% of Armour also applies to Elemental Damage" and mods[0]["scale"] == pytest.approx(10)
    assert parse7_lines.armour_per_deflect([PER_DEFLECT], 4.9)[0] == []
    assert parse7_lines.armour_per_deflect(["+5% of Armour also applies to Elemental Damage"], 50) == ([], [])


def test_rating_for_inverts_pobs_deflect_formula():
    def chance(r, a=1000.0):  # PoB's CalcDefence deflectChance, unrounded and uncapped
        return 150 - 150 * a / (a + 0.12 * r)
    r = 1346.8
    target = chance(r) + 6.0
    assert chance(parse7_lines.rating_for(r, chance(r), target)) == pytest.approx(target)


def test_lucky_deflect_at_the_stealth_broken_recently_share():
    mods, notes = parse7_lines.lucky_deflect_stealth([LUCKY], 11.0, 1346.8, 0.25, "x")
    share = 1 - math.exp(-1.0)
    assert f"{100 * (0.11 + share * 0.11 * 0.89):.1f}%" in notes[0]["value"]
    assert mods[0]["name"] == "DeflectionRating" and mods[0]["value"] > 0
    assert parse7_lines.lucky_deflect_stealth([LUCKY], 11.0, 1346.8, 0.0, "none")[0] == []  # no Stealth: 0
    assert parse7_lines.lucky_deflect_stealth(["x"], 11.0, 1346.8, 1.0, "") == ([], [])
    # (AUDIT99 A67-377) Glancing Blows / Lucky on Low Life: PoB's DeflectIsLucky already on, Lucky doesn't stack: 0
    mods, notes = parse7_lines.lucky_deflect_stealth([LUCKY], 20.8, 1346.8, 0.25, "x", lucky_already=True)
    assert mods == [] and notes[0]["value"] == 0 and "doesn't stack" in notes[0]["basis"]


def test_lucky_deflect_asks_pob_whether_deflect_is_lucky_already():
    src = (pathlib.Path(__file__).resolve().parents[1] / "builder/search/assumptions.py").read_text(encoding="utf-8")
    at = src.index("p7_lucky.lucky_deflect_stealth(")
    assert 'raw_mod("DeflectIsLucky", "FLAG", 1' in src[at - 2000:at] and "lucky_already=" in src[at:at + 400]


def test_deflect_hooks_and_ledger():
    from builder import ledger

    src = inspect.getsource(assumptions.Assumptions.models)
    assert "p7_deflect.armour_per_deflect(" in src and "p7_lucky.lucky_deflect_stealth(" in src
    assert "models.mark_activations(m, found, mark_stats" in src  # (Curtain Call's Stealth: the build's own Marks)
    assert ledger.model_entry(PER_DEFLECT).id == "parse7-model-armour-per-deflect"
    assert ledger.model_entry(LUCKY).id == "parse7-model-lucky-deflect-stealth"


def test_spinehail_bow_uses_at_the_main_share_before_the_death_readers():
    """A67-368 (AUDIT98 404z): Spinehail's Bow uses read at the main skill's share of the fight, set before Unearth's /
    Cast on Minion Death's minion-death reads."""
    src = inspect.getsource(assumptions.Assumptions.models)
    at = src.index("models.BOW_SACRIFICE_STAT: (bow_uses, bow_how)")
    assert at < src.index("models.REVIVING_DEATHS_STAT: models.minion_deaths(found, main, stats)")
    assert at < src.index('if any(s.name == "Cast on Minion Death" for s in found)')
    assert "models.own_uses(main, stats)}" not in src
    shared = {"Speed": 2.0, "_main_share": 0.5, models.MAIN_PAID_KEY: None}
    assert models.own_uses(None, models.at_main_share(shared, per_use=False))[0] == pytest.approx(1.0)


def test_leviathan_jumps_and_loss_cadence():
    """A67-356 (AUDIT98 404v): the Endurance line's 3 Scales come at once; losses at the defence cadence."""
    # all single steps: the same as mean_stacks
    assert parse5_lines.mean_stacks_jumps([(0.5, 1)], 0.5, 10) == pytest.approx(parse5_lines.mean_stacks(0.5, 0.5, 10))
    assert parse5_lines.mean_stacks_jumps([(0.7, 1)], 0.3, 10) == pytest.approx(parse5_lines.mean_stacks(0.7, 0.3, 10))
    assert parse5_lines.mean_stacks_jumps([], 1.0, 10) == 0.0
    assert parse5_lines.mean_stacks_jumps([(0.1, 3)], 0.0, 10) == 10.0
    # +3 at 0.1/s against 0.3 losses/s: the same mean gain as +1 at 0.3/s, but a higher mean (jumps overshoot)
    jump = parse5_lines.mean_stacks_jumps([(0.1, 3)], 0.3, 10)
    assert 0 < jump and jump != pytest.approx(parse5_lines.mean_stacks(0.3, 0.3, 10))
    endurance = "Gain 3 Leviathan Scales for each Endurance Charge you consume"
    mods, notes = parse5_lines.leviathan_model([endurance], 0.1, "e", 0.3, "s")
    assert mods[0]["scale"] == pytest.approx(4 * jump, abs=1e-3)
    assert '_light_stuns_raised(lv_read, "defence")' in inspect.getsource(assumptions.Assumptions.models)


# --- Shattered Moon (parse7_lines.blood_moon_model) --------------------------------------------------------------------
MOON = "Trigger Blood Moon Crystals on Hitting a Bleeding and Frozen target"


def test_blood_moon_reach_one_of_four_fragments():
    assert parse7_lines.blood_moon_reach(1.5) == pytest.approx(1.0)  # 2.5 m covers the whole ring
    one = (1.0 ** 2 - 0.4 ** 2) / (2.5 ** 2 - 0.4 ** 2)
    assert parse7_lines.blood_moon_reach(0.0) == pytest.approx(1 - (1 - one) ** 4)


def test_blood_moon_model_rate_damage_and_zero_cases():
    dps, notes = parse7_lines.blood_moon_model(1.0, 1.0, 0.5, 100.0, 8.0, 1.5)
    uses = models.cooldown_trigger_rate(1.0, 0.5, 0.33, 3)  # (3 stored uses: MECHR67 D74)
    assert dps == pytest.approx(uses * 1.0 * 0.09 * 100 * 7.0)  # remaining 8 - 1/1 s
    assert "Row" in notes[0]["basis"]
    armoured = parse7_lines.blood_moon_model(1.0, 1.0, 0.5, 100.0, 8.0, 1.5, armour=1e9)[0]
    assert armoured == pytest.approx(dps * 0.25)  # the 75% cap
    for args in ((0.0, 1, 1, 100, 8, 1), (1, 0.0, 1, 100, 8, 1), (1, 1, 0.0, 100, 8, 1), (1, 1, 1, 0.0, 8, 1)):
        assert parse7_lines.blood_moon_model(*args)[0] == 0.0


def test_blood_moon_hook_and_ledger():
    from builder import ledger

    assert "p7_moon.blood_moon_crystals(build, stats, main)" in inspect.getsource(assumptions.Assumptions.models)
    assert ledger.model_entry(MOON).id == "parse7-model-blood-moon-crystals"
    assert parse7_lines.BLOOD_MOON.match("Trigger Bloodmoon Crystals on Hitting a Bleeding and Frozen enemy")


def test_keelhaul_geyser_per_flask_use():
    # (PARSE10) Keelhaul's Geyser: geysers up = min(15, Flask uses a second x 6 s), x the boss's stay share, on PoB's
    # one-geyser Full DPS entry; no group or no use: 0, said
    line = ["Trigger Geyser Skill when you use a Flask"]
    skills = [models.Skill("Bone Cage", group=1, spell=True),
              models.Skill("Geyser", group=5, spell=True, skill_id="GeyserPlayer")]
    assert parse7_lines.geyser_up(0.25) == pytest.approx(1.5) and parse7_lines.geyser_up(10.0) == 15.0
    notes, groups = parse7_lines.geyser_model(line, skills, skills[0], 0.25, "Life 0.250/s", (0.8, 0.5, "80% inside"))
    assert groups == {5} and notes[0]["full_dps"] == {"Geyser": pytest.approx(1.5 * 0.8)}
    # (AUDIT100 406f) overlapping geysers all hitting: labelled, with the one-at-a-time row (x min(1, up) x stay)
    # (PARSE16: RESEARCH120 B16 overlapping geysers each hit, MEDIUM; RESEARCH122 W5 where they land, labelled)
    assert "RESEARCH120 B16" in notes[0]["basis"] and "RESEARCH122 W5" in notes[0]["basis"]
    assert "one at a time) x0.80" in notes[0]["basis"]
    notes, groups = parse7_lines.geyser_model(line, skills, skills[0], 0.0, "no Flask equipped", (0.0, 0.0, ""))
    assert groups == set() and notes[0]["value"] == 0 and "full_dps" not in notes[0]
    notes, groups = parse7_lines.geyser_model(line, skills[:1], skills[0], 0.25, "", (1.0, 1.0, ""))
    assert groups == set() and "Level (1-20) Geyser" in notes[0]["basis"]  # (ROLLCHECK1: a rolled level)
    assert parse7_lines.geyser_model(["+10 to Strength"], skills, skills[0], 1.0, "", (1.0, 1.0, "")) == ([], set())
    # (the 1.0.0 patch notes' wording too)
    assert parse7_lines.GEYSER_LINE.match("Trigger Geyser Skill on nearby enemy when using a Flask")


def test_lucky_deflect_reads_every_published_stealth_source():
    """(PARSE20, PARSE13 / PARSE14's Fidelio row) preview/stealth's build.stealth_entries (Shroud, Duplicity, the
    Assassin's, Curtain Call at its cooldown) replaces the Mark-Activation reading when published (it holds Curtain Call:
    never both); without it, Curtain Call's reading stands and the note names the other sources as unread."""
    published = {"rate": 0.4, "how": "Shroud (pressed 0.300/s) and Curtain Call (0.100/s)",
                 "parts": {"Shroud": 0.3, "Duplicity": 0.0, "Assassin": 0.0, "Curtain Call": 0.1}}
    rate, how, every = parse7_lines.stealth_entries_read(published, 0.25, "marks")
    assert (rate, every) == (0.4, True) and "Shroud" in how
    assert parse7_lines.stealth_entries_read(None, 0.25, "marks") == (0.25, "marks", False)
    assert parse7_lines.stealth_entries_read({"rate": 0.0, "how": ""}, 0.25, "marks")[0] == 0.0  # read: none used
    mods, notes = parse7_lines.lucky_deflect_stealth([LUCKY], 11.0, 1346.8, rate, how, all_sources=True)
    share = 1 - math.exp(-4 * 0.4)
    assert f"{100 * (0.11 + share * 0.11 * 0.89):.1f}%" in notes[0]["value"]
    assert "Eclipse counts for none" in notes[0]["basis"] and "entering Stealth" in notes[0]["play"]
    _, plain = parse7_lines.lucky_deflect_stealth([LUCKY], 11.0, 1346.8, 0.25, "marks")
    assert "no Shroud / Duplicity / Assassin Stealth published" in plain[0]["basis"]
    src = inspect.getsource(assumptions.Assumptions.models)
    assert 'p7_lucky.stealth_entries_read(\n                getattr(build, "stealth_entries", None)' in src
    assert "all_sources=lucky_all" in src
