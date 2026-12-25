"""SEARCHB49 (AUDIT110 on POE2T37307: 67 of 285 required skills read 0 boss damage alone in a bare setup): a required skill that deals nothing fails with what
it needs; one whose text names nothing it lacks, or whose damage may stand under another name, is said as not known, never failed. Pure, no PoB."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import required_use as ru, trial_pick

GEMS = {
    "Tempest Bell": {"skillTypes": ["Attack", "Damage"], "description": "Build Combo by successfully Striking Enemies with other skills. After reaching maximum Combo, use this."},
    "Hammer of the Gods": {"skillTypes": ["Attack", "Damage", "CanGainGlory"], "description": "Build Glory by Heavy Stunning enemies. When you have maximum Glory you may"},
    "Starborn Onslaught": {"skillTypes": ["Attack", "Damage"], "description": "Build up Glory by Freezing or Chilling enemies. When"},
    "Wind Serpent's Fury": {"skillTypes": ["Attack", "Damage", "ConsumesCharges", "RequiresCharges", "SkillConsumesFrenzyChargesOnUse"], "description": "Consume all Frenzy Charges."},
    "Detonate Dead": {"skillTypes": ["Damage", "Spell", "TargetsDestructibleCorpses"], "description": "Cause a Corpse to violently explode."},
    "Bleeding Concoction": {"skillTypes": ["Attack", "Damage"], "description": "Consume charges from your Mana Flask to throw a flask that explodes."},
    "Grim Pillars": {"skillTypes": ["Damage", "Spell"], "description": "Spend Runic Ward to cause damaging Ice-Crystal spears to erupt."},
    "Hexblast": {"skillTypes": ["Damage", "Spell"], "description": "Detonate a Curse on every enemy in an area."},
    "Blade Vortex": {"skillTypes": ["Attack", "Damage"], "description": "Channel to periodically Extract Impales from targets in a large radius."},
    "Incinerate": {"skillTypes": ["Damage", "Spell"], "description": "Gain fuel by spending Mana on any Skill, then use it."},
    "Burning Effigy": {"skillTypes": ["SummonsTotem"], "description": "Raise a Totem that bombards Ignited enemies with Molten Effusion."},
    "Dark Effigy": {"skillTypes": ["SummonsTotem"], "description": "Raise a Totem that bombards enemies afflicted by Chaos damage over time Debuffs."},
    "Voltaic Barrier": {"skillTypes": ["Attack", "Damage"], "description": "Spend Runic Ward to raise a pair of pylons."},
    "Toxic Domain": {"skillTypes": ["Attack", "Damage"], "description": "While in the Bloom, your Projectile Attacks Trigger Toxic Pustule on Hit."},
    "Spell Totem": {"skillTypes": ["SummonsTotem", "Meta", "RequiresCharges", "SkillConsumesPowerChargesOnUse", "SkillConsumesEnduranceChargesOnUse"], "description": "Consume any combination."},
    "Elemental Storm": {"skillTypes": ["Damage", "Spell", "Triggered"], "description": "Create a stationary storm."},
    "Untether": {"skillTypes": ["Damage", "Spell"], "description": "Plant a seed of Abyssal Energy on the enemy's heart."},
    "Fireball": {"skillTypes": ["Damage", "Spell"], "description": "Launch a large ball of Fire."},
}


@pytest.mark.parametrize("skill, words", [
    ("Tempest Bell", "Combo (built by successfully Striking Enemies with other skills)"), ("Hammer of the Gods", "Glory (built by Heavy Stunning enemies)"),
    ("Starborn Onslaught", "Glory (built by Freezing or Chilling enemies)"), ("Wind Serpent's Fury", "Frenzy Charges to spend"), ("Detonate Dead", "a Corpse"),
    ("Bleeding Concoction", "charges on your Mana Flask"), ("Grim Pillars", "Runic Ward to spend"), ("Hexblast", "a Curse on the boss"), ("Blade Vortex", "Impales on the boss"),
    ("Incinerate", "fuel, from Mana your other skills spend"), ("Burning Effigy", "the boss Ignited"), ("Dark Effigy", "a Chaos damage over time Debuff on the boss"),
    ("Voltaic Barrier", "Runic Ward to spend"), ("Toxic Domain", "your Projectile Attacks to set it off"), ("Elemental Storm", "something to trigger it")])
def test_the_games_own_text_says_what_a_skill_needs(skill, words):
    assert ru.needs(GEMS[skill]) == [words]


def test_several_needs_and_none():
    assert ru.needs(GEMS["Spell Totem"]) == ["Power or Endurance Charges to spend", "a skill socketed in it that it can use"]
    assert ru.needs(GEMS["Fireball"]) == ru.needs(GEMS["Untether"]) == ru.needs(None) == []


def group(name, index=1, main=False):
    return {"index": index, "enabled": True, "fullDPS": True, "main": main, "gems": [{"name": name, "enabled": True}]}


def read(required, damage, unnamed=None):
    found = {"groups": [group(n, i, i == 1) for i, n in enumerate(["Fireball", *required], 1)], "damage": damage, "unnamed": unnamed or {}, "dots_judged": True}
    return trial_pick.reading(required, {"skeleton": {"main_skill": "Fireball"}}, GEMS, lambda g: True, [], found)


def test_a_skill_that_deals_nothing_fails_with_what_it_needs():
    got = read(["Detonate Dead"], {"Detonate Dead": 0.0, "Fireball": 500.0})
    assert "it needs a Corpse" in got["unused"]["Detonate Dead"] and "unread" not in got


def test_one_that_names_nothing_it_lacks_is_said_not_failed():
    got = read(["Untether"], {"Untether": 0.0, "Fireball": 500.0})
    assert got["unused"] == {} and "names nothing it lacks" in got["unread"]["Untether"]


def test_damage_under_a_name_no_skill_has_fails_nobody():
    """(PoB calls Skyfall's minion "Verisium Comet-Spawn"; a Poison Trap's cloud is a model's own row: 84 DPS, POE2T37307)"""
    got = read(["Detonate Dead"], {"Detonate Dead": 0.0, "Fireball": 500.0}, {"Verisium Comet-Spawn": 66.0})
    assert got["unused"] == {} and "Verisium Comet-Spawn" in got["unread"]["Detonate Dead"]


def build(rows):
    objective = SimpleNamespace(full=True, involvement={"main": "Skyfall", "per": {"Skyfall": {}}}, involved_rows=lambda stats: rows)
    return SimpleNamespace(objective=objective, stats={}, groups=lambda: [group("Skyfall"), group("Fireball", 2)])


@pytest.mark.parametrize("other, unnamed", [("Fiery Death", True), ("Fireball", False), ("fireball Gem", False)])
def test_the_sources_nobody_goes_by_the_name_of(monkeypatch, other, unnamed):
    from builder.search import involvement

    monkeypatch.setattr(involvement, "mains_of", lambda objective: ["Skyfall"])
    rows = [{"name": other, "skill": other, "dps": 60.0, "weights": {"Skyfall": 0.0}}]
    damage, loose = ru._sources(build(rows))
    assert damage == {"Skyfall": 0.0} and ru.by_source(build(rows)) == damage
    assert loose == ({other: 60.0} if unnamed else {})
    # under 2% of the damage it changes no verdict
    rows += [{"name": "Fireball", "skill": "Fireball", "dps": 60.0 * 60, "weights": {"Skyfall": 0.0}}]
    assert ru._sources(build(rows))[1] == {}


def test_damage_under_a_known_other_name_is_its_skills(monkeypatch):
    """(AUDIT110 A67-572) Skyfall's 66 DPS stands as Verisium Comet-Spawn: in the total, and Skyfall's, not nobody's."""
    from builder.search import involvement

    monkeypatch.setattr(involvement, "mains_of", lambda objective: ["Skyfall"])
    rows = [{"name": n, "skill": n, "dps": d, "weights": {"Skyfall": 0.0}} for n, d in (("Verisium Comet-Spawn", 66.0), ("Moonbeam", 40.0))]
    damage, loose = ru._sources(build(rows))
    assert damage == {"Skyfall": 66.0} and loose == {"Moonbeam": 40.0}, "no Moonbeams in this build to deal the other"


def test_only_a_skill_measured_at_nothing_is_said_not_failed():
    """Ice Shot alone reads damage, so its 0 is the build's own, whatever else deals some under a name no skill has."""
    gems = {**GEMS, "Ice Shot": {"skillTypes": ["Attack", "Damage", "Projectile"], "description": "Fire an icy arrow."}}
    for loose in ({}, {"Fiery Death": 300.0}):
        fails, unknown = ru.judge_none({"Ice Shot": "0", "Untether": "0"}, gems, {"unnamed": loose})
        assert fails == {"Ice Shot": "0"} and set(unknown) == {"Untether"}


def test_the_damage_over_time_is_split_before_the_sources_are_read(monkeypatch):
    from builder.search import dot_split

    order = []
    monkeypatch.setattr(dot_split, "read", lambda b: order.append("split"))
    monkeypatch.setattr(ru, "_sources", lambda b: order.append("sources") or ({}, {}))
    ru.evidence(SimpleNamespace(objective=SimpleNamespace(full=True), call=lambda *a: None, groups=lambda: []))
    assert order == ["split", "sources"]
