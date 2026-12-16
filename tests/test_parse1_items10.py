"""PARSE1 (12 Dec 2026): 1.0 item lines PoB's parser can't read, translated by ledger/entries/parse1-items10.yaml to
lines PoB parses for the same game stat. Pure: the translations. The real-PoB proof of each (the raw line counts
nothing, the stand-in moves the numbers) is in the entries' notes (POE2T24300 / 24302, scratch/parse1/pprobe.py)."""

from __future__ import annotations

import pytest

from builder import ledger

CASES = [
    ("Gain (15-25)% of Damage as Extra Cold Damage against Frozen targets", "parse1-extra-cold-vs-frozen-targets",
     ["Gain (15-25)% of Damage as Extra Cold Damage against Frozen Enemies"]),
    ("Gain 100% of Damage as Extra Lightning Damage against Frozen targets", "parse1-extra-lightning-vs-frozen-targets",
     ["Gain 100% of Damage as Extra Lightning Damage against Frozen Enemies"]),
    ("Hits with this Weapon Penetrate 50% Cold Resistance against Frozen Enemies", "parse1-local-cold-pen-vs-frozen",
     ["Attacks with this Weapon Penetrate 50% Cold Resistance against Frozen Enemies"]),
    ("Hits with this weapon Penetrate infinite Cold Resistance of Chilled monsters",
     "parse1-local-infinite-pen-cold-chilled",
     ["Attacks with this Weapon Penetrate 1000% Cold Resistance against Chilled Enemies"]),
    ("Hits with this weapon Penetrate infinite Lightning Resistance of Shocked monsters",
     "parse1-local-infinite-pen-lightning-shocked",
     ["Attacks with this Weapon Penetrate 1000% Lightning Resistance against Shocked Enemies"]),
    ("Inflicts Bleeding on Hit", "parse1-local-bleed-on-hit", ["Causes Bleeding on Hit"]),
    ("Every Rage also grants 1 to 3 Added Physical Damage to Melee Attacks", "parse1-melee-added-phys-per-rage",
     ["Every Rage also grants 1 to 3 Added Physical Damage with Melee Attacks"]),
    ("Gains 1 to 2 Added Chaos damage per Rage", "parse1-local-chaos-per-rage",
     ["Attacks with this Weapon have Adds 1 to 2 Chaos Damage per Rage"]),
    ("Culling Strike against Unique Enemies", "parse1-local-cull-vs-unique", ["Melee Weapon Attacks have Culling Strike"]),
    ("10% increased effects of Rage", "parse1-rage-effect-increased", ["10% increased Rage Effect"]),
    ("15% of Non-Fire Damage is taken as Fire Damage", "parse1-non-fire-taken-as-fire",
     ["15% of Physical Damage taken as Fire Damage", "15% of Cold Damage taken as Fire Damage",
      "15% of Lightning Damage taken as Fire Damage", "15% of Chaos Damage taken as Fire Damage"]),
    # (PARSE2, A67-284: the tool's own 1.0 template reads it with no "is", and as a range)
    ("(10-20)% of Non-Fire Damage taken as Fire Damage", "parse1-non-fire-taken-as-fire",
     ["(10-20)% of Physical Damage taken as Fire Damage", "(10-20)% of Cold Damage taken as Fire Damage",
      "(10-20)% of Lightning Damage taken as Fire Damage", "(10-20)% of Chaos Damage taken as Fire Damage"]),
    ("Bow Attacks have +(25-50)% Surpassing chance to fire an additional Projectile",
     "parse1-bow-surpassing-additional-projectile", ["+(25-50)% Surpassing chance to fire an additional Arrow"]),
    ("Bow Attacks have +125% Surpassing chance to fire an additional Projectile",
     "parse1-bow-surpassing-additional-projectile", ["+125% Surpassing chance to fire an additional Arrow"]),
    ("Enemies in your Presence Gain 10% of their Physical Damage as Extra Fire Damage",
     "parse1-molten-tenet-enemy-extra-fire", ["Enemies in your Presence Gain 10% of Physical Damage as Extra Fire Damage"]),
    # 1.0's "Target" wording (1.0.0 line 587; R10 rule 5: Enemy|Target) meets the same entries (PARSE3)
    ("Hits with this Weapon Penetrate 50% Cold Resistance against Frozen Targets", "parse1-local-cold-pen-vs-frozen",
     ["Attacks with this Weapon Penetrate 50% Cold Resistance against Frozen Enemies"]),
    ("Targets in your Presence Gain 10% of their Physical Damage as Extra Fire Damage",
     "parse1-molten-tenet-enemy-extra-fire", ["Enemies in your Presence Gain 10% of Physical Damage as Extra Fire Damage"]),
]


@pytest.mark.parametrize("line, entry, lines", CASES)
def test_the_1_0_line_translates_to_pobs_own_wording(line, entry, lines):
    found = ledger.translate(line)
    assert found is not None, line
    assert found[0].id == entry
    assert found[1] == lines
    assert found[0].on_items


@pytest.mark.parametrize("line", [
    "Gain 20% of Damage as Extra Cold Damage against Chilled targets",  # not the Frozen stat
    "Hits with this weapon Penetrate infinite Fire Resistance of Ignited monsters",  # no such entry
    "Inflicts Bleeding on Hit with Spells",
    "Culling Strike against Rare Enemies",
])
def test_near_misses_are_not_taken_by_these_entries(line):
    found = ledger.translate(line)
    assert found is None or not found[0].id.startswith("parse1-")


def test_ambush_side_stats_count_at_the_ambush_share():
    from builder.preview import stealth

    shares = stealth.stealth_side_shares(0.1, 2.0, 1.5)  # an Ambush every 10 s, 2 uses/s (as test_tread_c)
    texts = ["40% increased Critical Hit chance with Ambushing Skills",
             "35% increased Immobilisation Buildup with Ambushing Skills",
             "Ambushing Hits with this weapon inflict Bleeding", "Ambushing Hits with this weapon inflict Bleeding"]
    mods, notes = stealth.stealth_side_lines(texts, shares, "Shadow Assault")
    by = {(m["line"], m.get("skill")): m["scale"] for m in mods}
    share = 0.1 / 1.5
    assert by[("1% increased Critical Hit Chance", "Shadow Assault")] == pytest.approx(40 * share, abs=1e-3)
    assert by[("1% increased Immobilisation Buildup", "Shadow Assault")] == pytest.approx(35 * share, abs=1e-3)
    # (a line without a number: its fixed 100%, once however many items say it)
    assert by[("1% chance to inflict Bleeding with Melee Weapons", "Shadow Assault")] == pytest.approx(100 * share, abs=1e-3)
    assert stealth.stealth_side_lines(texts, stealth.stealth_side_shares(0.0, 2.0, 1.5), "x")[0] == []
    assert all(ledger.translate(t)[0].id == "parse1-ambush-side-stats" for t in texts)


def test_flat_armour_break_lines_feed_the_armour_broken_model():
    from builder.search import conditions

    line = "Breaks 150 Armour on Hit"
    assert conditions.ARMOUR_BREAK_LINE.search(line) and not conditions.ARMOUR_BREAK_NOT_SOURCE.search(line)
    assert ledger.translate(line)[0].id == "parse1-model-flat-armour-break-on-hit"
    assert ledger.translate("Breaks (100-150) Armour on Hit")[0].id == "parse1-model-flat-armour-break-on-hit"


def test_projectile_speed_to_damage_is_pobs_bow_flag():
    found = ledger.translate("Increases and reductions to Projectile speed also apply to Projectile Damage")
    assert found[0].id == "parse1-projectile-speed-to-damage-bows"
    assert found[1] == ["Increases and reductions to Projectile Speed also apply to Damage with Bows"]


def test_armour_and_block_per_undead_minion_count_the_undead_alive():
    """PARSE1 (real PoB: POE2T24321): "+50 to Armour / +1% Chance to Block per Undead Minion"
    at the build's Persistent undead minions alive (models.undead_alive); temporary ones not counted, said; none: 0."""
    from builder.search import models
    from builder.search.models import Skill

    lines = ["+50 to Armour per Undead Minion", "+1% Chance to Block per Undead Minion"]
    warriors = Skill("Skeletal Warrior Minion", group=2, summon={"persistent": True, "undead": True, "limit": 4})
    wolf = Skill("Summon Wolf", group=3, summon={"persistent": True, "undead": False, "limit": 2})
    constructs = Skill("Unearth", group=4, summon={"persistent": False, "undead": True, "limit": 3, "duration": 8})
    spark = Skill("Spark", group=1, spell=True)
    mods, notes = models.undead_per_minion_model(lines, [spark, warriors, wolf, constructs], spark, {})
    assert mods == [models.line("+1 to Armour", 200.0), models.line("+1% to Block chance", 4.0)]
    assert [n["value"] for n in notes] == ["+200.0", "+4.0%"] and "Unearth" in notes[0]["basis"]
    mods, notes = models.undead_per_minion_model(lines, [spark, wolf], spark, {})
    assert mods == [] and [n["value"] for n in notes] == ["+0.0", "+0.0%"]
    assert models.undead_per_minion_model(["+50 to Armour"], [spark, warriors], spark, {}) == ([], [])
    entry = next(e for e in ledger.entries() if e.id == "parse1-model-armour-block-per-undead-minion")
    assert all(entry.matches(t) for t in lines) and not entry.matches("+50 to Armour")


def test_fire_damage_prevented_recoups_as_life_at_the_fire_prevented():
    """PARSE1 (real PoB: POE2T24314): a 1.0 unique's "10% of Fire Damage prevented Recouped as
    Life": N% x the Fire the build prevents a second (hit_rates' fire_prevented) x the Life Recovery rate; none: 0, said."""
    from builder.search import recovery
    from builder.search.recovery import Income

    line = "10% of Fire Damage prevented Recouped as Life"
    assert recovery.FIRE_PREVENTED_LIFE in recovery.HIT_LINES and recovery.FIRE_PREVENTED_LIFE.match(line)
    income = Income()
    recovery.hit_income(income, {"Life": 2000}, [line], fire_prevented=400.0, fire_how="test")
    assert income.rates["LifePreventedRecoup"] == pytest.approx(0.1 * 400)
    none = Income()
    recovery.hit_income(none, {"Life": 2000}, [line], fire_prevented=0.0, fire_how="")
    assert none.pool("Life") == 0 and "no Fire damage prevented" in " ".join(none.parts)
    entry = next(e for e in ledger.entries() if e.id == "parse1-model-fire-prevented-recoup")
    assert entry.matches(line) and not entry.matches("10% of Physical Damage prevented Recouped as Life")
