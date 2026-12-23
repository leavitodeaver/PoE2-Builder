"""SEARCHB48 row 1 (AUDIT109 A67-558, A67-559): a required damage skill nothing uses fails the result, whatever type its damage is;
one that something else uses (a trigger, a totem, its own model, a kept-up round) counts as used. Pure: no PoB."""
from __future__ import annotations

import pytest

from builder.request.constraints import presses
from builder.search import required_use, trial_pick
from builder.search.trial_pick import TIME_LEDGER_LABEL

T = {  # (the 1.0 gem table's own types, game 27491293, the ones the rule reads)
    "Ice Shot": "Attack Damage Projectile", "Siege Ballista": "Limit SummonsTotem TotemsAreBallistae",
    "Contagion": "Chaos DamageOverTime Spell Triggerable", "Tornado": "DamageOverTime Spell Storm", "Raise Zombie": "CreatesMinion Minion",
    "Mortar Cannon": "Cooldown Grenade Meta SummonsTotem", "Explosive Grenade": "Attack Damage Grenade", "Pain Offering": "Buff CreatesMinion Minion Offering",
    "Tame Beast": "Companion Minion", "Despair": "AppliesCurse Spell Triggerable", "Essence Drain": "Chaos Damage Spell Triggerable",
    "Cast on Charm Use": "Buff GeneratesEnergy Meta Persistent Triggers", "Hollow Form": "Attack Channel Melee Meta", "Ice Strike": "Attack Damage Melee",
    "Parry": "ActiveBlock Attack Damage Melee", "Skeletal Sniper": "CreatesMinion Minion Persistent",
    "Stampede": "Attack CreatesGroundEffect Damage Jumping Melee Slam Travel", "Gathering Storm": "Attack Channel CreatesGroundEffect Damage PerfectTiming Travel",
    "Rampage": "Attack Channel ConsumesRage CreatesGroundEffect Damage Slam Travel", "Skewer": "Attack Damage Melee MeleeSingleTarget Travel",
    "Perfect Draw": "Attack Channel Cooldown Damage PerfectTiming Travel", "Leap Slam": "Attack ConsumesFullyBrokenArmour Damage Jumping Melee Slam Travel",
    "Shield Charge": "ActiveBlock Attack Channel Damage NonWeaponAttack Travel", "Disengage": "Attack Damage Jumping MeleeSingleTarget Travel"}
GEMS = {name: {"name": name, "support": False, "skillTypes": types.split()} for name, types in T.items()}


def group(index, *names, full=True, item=False, main=False, **more):
    return {"index": index, "enabled": True, "fullDPS": full, "fromItem": item, "main": main,
            "gems": [{"name": n, "enabled": True, "support": False, **more} for n in names]}


def read(required, *groups, triggers=None, own=None, kept=None, presses_=None, uses=None, central="Ice Shot"):
    final = {"skeleton": {"main_skill": central}, "press_choices": {}, "assumptions": [{"label": TIME_LEDGER_LABEL, "shares": {
        "main": 0.5, "free": False, "presses": presses_ or {}, "uses": uses or {}, "deducted": {}, "charged": {}}}]}
    found = {"groups": [group(1, "Ice Shot", main=True), *groups], "triggers": triggers or {}, "own": own or {}, "kept": kept or {}}
    return trial_pick.reading([required], final, GEMS, presses, set(), found)


def test_which_required_skills_must_be_used():
    must = required_use.must(GEMS, GEMS, presses)
    assert must == {"Ice Shot", "Siege Ballista", "Contagion", "Tornado", "Raise Zombie", "Mortar Cannon", "Explosive Grenade", "Essence Drain",
                    "Hollow Form", "Ice Strike", "Stampede", "Gathering Storm", "Rampage", "Skewer", "Perfect Draw"}
    assert required_use.must(["No such skill"], GEMS, presses) == set()


@pytest.mark.parametrize("skill", ["Contagion", "Tornado", "Raise Zombie", "Stampede", "Gathering Storm", "Rampage", "Skewer"])
def test_a_required_damage_skill_nothing_uses_fails(skill):
    assert "isn't part of the boss rotation" in read(skill, group(2, skill))["unused"][skill]
    assert read(skill, group(2, skill), presses_={f"{skill} (group 2)": 0.2}) == {"unused": {}, "idle": {}}


def test_a_triggered_skill_is_used_when_its_trigger_fires():
    """(THE USER's belt: Cast on Charm Use triggers Essence Drain 0.029 times a second.)"""
    belt = group(6, "Cast on Charm Use", "Despair", "Essence Drain", item=True)
    for skill in ("Essence Drain", "Despair"):
        assert read(skill, belt, triggers={skill: 0.029}) == {"unused": {}, "idle": {}}
    assert read("Essence Drain", belt, triggers={"Essence Drain": 0.0})["unused"] == {
        "Essence Drain": "Cast on Charm Use never triggers it in this fight"}
    # no rate read: never called unused
    assert read("Essence Drain", belt) == {"unused": {}, "idle": {}}
    # triggered 0 times in one place, pressed in another: used
    assert read("Essence Drain", belt, group(7, "Essence Drain"), triggers={"Essence Drain": 0.0}, uses={"7|Essence Drain": 0.3})["unused"] == {}


def test_a_totem_and_what_it_uses():
    """(assumptions.pressed_group leaves totems out of the ledger: they act on their own.)"""
    assert read("Siege Ballista", group(2, "Siege Ballista"))["unused"] == {}
    assert "Siege Ballista" in read("Siege Ballista", group(2, "Siege Ballista", full=False))["unused"]
    assert read("Siege Ballista", group(2, "Siege Ballista", full=False), kept={"Siege Ballista": 0.08})["unused"] == {}
    for skill in ("Mortar Cannon", "Explosive Grenade"):
        assert read(skill, group(2, "Mortar Cannon", "Explosive Grenade"))["unused"] == {}


def test_a_pressed_meta_uses_what_it_holds():
    pair = group(3, "Hollow Form", "Ice Strike")
    assert read("Ice Strike", pair, uses={"3|Hollow Form": 0.4})["unused"] == {}
    assert "Hollow Form" in read("Hollow Form", pair)["unused"]
    around = {**pair, "main": True}
    assert read("Ice Strike", around, central="Hollow Form")["unused"] == {}


def test_other_records_of_a_use():
    assert read("Tornado", group(2, "Tornado"), own={"Tornado": 0.2})["unused"] == {}
    assert read("Tornado", group(2, "Tornado"), kept={"Tornado": 0.1})["unused"] == {}
    # the ledger's row may carry another name than the gem's
    assert read("Tornado", group(2, "Tornado"), presses_={"Whirling Wind (group 2)": 0.1})["unused"] == {}
    assert read("Skeletal Sniper", group(2, "Skeletal Sniper")) == {"unused": {}, "idle": {}}


def test_what_is_only_flagged():
    for skill in ("Leap Slam", "Shield Charge", "Disengage", "Despair", "Pain Offering", "Parry"):
        got = read(skill, group(2, skill))
        assert got["unused"] == {} and skill in got["idle"]
