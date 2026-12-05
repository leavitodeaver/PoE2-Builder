"""MECHC92 (RESEARCH90 R90-2; models.RAGE_FRACTION's note): Rage's lines read at the fight's AVERAGE Rage, not PoB's
floor. Linear lines (the inherent 1% more per Rage, "Every Rage also grants ...") get the fraction back; step lines
("Every N Rage", "at least N Rage") read the Rage path's share; the sawtooth reports its time at each whole Rage."""
import math

import pytest

from builder.search import conditions, models


def _read(rage, *, mult=1.0, lines=(), override=False):
    return {"found": True, "rage": rage, "mult": mult, "effect": math.floor(rage * mult + 0.0001),
            "override": override, "spell": False, "lines": list(lines)}


def test_the_inherent_bonus_goes_in_at_the_average():
    mods, notes = models.rage_fraction(_read(39.97), None)
    assert mods == [models.raw_mod("RageEffect", "OVERRIDE", 39.97, tag=models.RAGE_FRACTION_TAG)]
    assert "39.97% more Attack damage" in notes[0]["value"]
    assert "lower state" in notes[0]["basis"]  # (the row: PoB's floor)


def test_rage_effect_scales_the_inherent_bonus_and_a_build_override_is_kept():
    mods, _ = models.rage_fraction(_read(20.25, mult=1.5), None)  # (Berserk's increased Rage effect: 30.375%)
    assert mods[0]["value"] == pytest.approx(30.375, abs=1e-3)
    mods, notes = models.rage_fraction(_read(20.25, override=True), None)  # ("No Rage effect")
    assert not any(m.get("name") == "RageEffect" for m in mods)
    assert "overrides" in notes[0]["basis"]


def test_whole_rage_adds_nothing():
    assert models.rage_fraction(_read(30.0), None) == ([], [])
    assert models.rage_fraction({"found": False}, None) == ([], [])
    assert models.rage_fraction(_read(0.0), None) == ([], [])


def test_a_linear_every_rage_line_gets_its_fraction_as_a_twin():
    armour = {"name": "Armour", "type": "INC", "value": 1, "flags": 0, "keywordFlags": 0, "kind": "Multiplier",
              "var": "RageEffect", "tags": [{"type": "Condition", "var": "Combat"}]}
    spell_more = {"name": "Damage", "type": "MORE", "value": 2, "flags": 2, "keywordFlags": 0, "kind": "Multiplier",
                  "var": "Rage", "tags": []}
    mods, _ = models.rage_fraction(_read(25.5, lines=[armour, spell_more]), None)
    twins = [m for m in mods if m["kind"] == "Twin"]
    assert twins[0] == {"kind": "Twin", "name": "Armour", "type": "INC", "value": 0.5, "flags": 0, "keywordFlags": 0,
                        "tags": [{"type": "Condition", "var": "Combat"}], "tag": models.RAGE_FRACTION_TAG}
    # a MORE twin is the ratio: (1 + 2 x 25.5 / 100) / (1 + 2 x 25 / 100) - 1
    assert twins[1]["value"] == pytest.approx(100 * (1.51 / 1.50 - 1), abs=1e-3)
    assert twins[1]["flags"] == 2


def test_step_lines_read_the_path_share_and_keep_pobs_step_without_a_path():
    phys = {"name": "PhysicalDamage", "type": "INC", "value": 12, "flags": 0, "keywordFlags": 0, "kind": "Multiplier",
            "var": "RageEffect", "div": 10, "tags": []}
    # half the time at 15 Rage, half at 25: E[floor(R / 10)] = 1.5; PoB's step at the average 20 = 2
    path = ({15: 0.5, 25: 0.5}, "sawtooth")
    mods, _ = models.rage_fraction(_read(20.0, lines=[phys]), path)
    assert mods == [models.twin_mod(phys, 12 * (1.5 - 2), models.RAGE_FRACTION_TAG)]
    mods, notes = models.rage_fraction(_read(20.0, lines=[phys]), None)
    assert mods == [] and "no path" in notes[0]["basis"]
    at_least = {"name": "Speed", "type": "INC", "value": 10, "flags": 1, "keywordFlags": 0,
                "kind": "MultiplierThreshold", "var": "Rage", "threshold": 20, "tags": []}
    mods, _ = models.rage_fraction(_read(20.0, lines=[at_least]), path)
    assert mods == [models.twin_mod(at_least, 10 * (0.5 - 1.0), models.RAGE_FRACTION_TAG)]


def test_the_sawtooth_reports_its_time_at_each_whole_rage():
    out: dict = {}
    mean, _ = conditions.rage_sawtooth(4.0, {"Furious Slam": 2.0}, 30.0, out=out)
    hist = out["hist"]
    assert sum(hist.values()) == pytest.approx(1.0, abs=1e-9)
    assert sum(j * s for j, s in hist.items()) == pytest.approx(mean, abs=1.0)  # (whole Rage: within a Rage)
    assert max(hist) <= 30


def test_the_switch_modes():
    assert conditions.RAGE_EDGE_MODE in ("1", "average", "avg", "on", "", "hold", "0")
    if conditions.RAGE_EDGE_MODE in ("1", "average", "avg", "on", ""):
        assert conditions.RAGE_AVERAGE and conditions.RAGE_EDGE


FIRE = {"name": "PhysicalDamageGainAsFire", "type": "BASE", "value": 1, "flags": 0, "keywordFlags": 0,
        "kind": "Multiplier", "var": "Rage", "tags": [], "source": "Item:11:Hateforge, Moulded Mitts"}


def test_physical_as_extra_fire_per_rage_is_a_linear_line_pob_parses():
    """R90-6's line: PoB parses it (PhysicalDamageGainAsFire BASE 1, Multiplier:Rage; POE2T11673's read): PoB counts its
    whole Rage, the twin adds only the fraction (no reader of its own: it would double count)."""
    mods, _ = models.rage_fraction(_read(15.5, lines=[FIRE]), None)
    fire = [m for m in mods if m["name"] == "PhysicalDamageGainAsFire"]
    assert fire == [models.twin_mod(FIRE, 0.5, models.RAGE_FRACTION_TAG)]
    assert not hasattr(models, "FIRE_PER_RAGE")


def test_regeneration_fed_rage_reads_half_a_rage_lower():
    """R90-7: Rage climbing / falling on regeneration: whole-Rage effects lag ~0.5 (the plain average a row)."""
    mods, notes = models.rage_fraction(_read(20.6, lines=[FIRE]), None, regen=1.0)
    assert models.raw_mod("RageEffect", "OVERRIDE", 20.1, tag=models.RAGE_FRACTION_TAG) in mods
    assert models.twin_mod(FIRE, 0.1, models.RAGE_FRACTION_TAG) in mods  # (20.1 against PoB's whole 20)
    assert "R90-7" in notes[0]["value"] and "20.60" in notes[0]["value"]
    # half the Rage from regeneration: a quarter-Rage lag
    mods, _ = models.rage_fraction(_read(20.6), None, regen=0.5)
    assert models.raw_mod("RageEffect", "OVERRIDE", 20.35, tag=models.RAGE_FRACTION_TAG) in mods
    # a lag that takes the reading under PoB's whole Rage: the override and twin go below PoB's floor
    mods, _ = models.rage_fraction(_read(20.2, lines=[FIRE]), None, regen=1.0)
    assert models.raw_mod("RageEffect", "OVERRIDE", 19.7, tag=models.RAGE_FRACTION_TAG) in mods
    assert models.twin_mod(FIRE, -0.3, models.RAGE_FRACTION_TAG) in mods


def test_conditions_say_regenerations_share_of_the_rage_gained():
    stats = {"Speed": 2.0, "HitChance": 100, "CritChance": 0, "MaximumRage": 30, "enemySkillTime": 0.7,
             "EvadeChance": 100, "_main_types": {"Attack", "Projectile"}, "RageRegenRecovery": 5.0,
             "_rage_spend": {"Rageforged II": 12.2}}
    conditions.rage_held([], stats)
    assert stats[conditions.RAGE_REGEN_SHARE_KEY] == pytest.approx(1.0)
    plain = {**stats, "RageRegenRecovery": 0.0}
    conditions.rage_held(["Gain 1 Rage on Melee Hit"], plain)
    assert plain[conditions.RAGE_REGEN_SHARE_KEY] == 0.0
