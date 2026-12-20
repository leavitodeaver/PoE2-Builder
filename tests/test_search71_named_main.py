"""(SEARCH71) THE USER's named-main rule (9 Dec 2026): a NAMED main must be involved in the majority of the damage. Pure
tests of involvement.classify per trigger kind, the share, the floor and the result's check row."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import complements, involvement


def sk(name, group, **kw):
    return {"name": name, "group": group, "spell": kw.get("spell", False), "attack": kw.get("attack", False),
            "melee": kw.get("melee", False), "triggered": kw.get("triggered", False), "energy": kw.get("energy", False),
            "summon": kw.get("summon"), "by_totem": kw.get("by_totem", False)}


def test_own_damage_and_a_side_skill():
    w = involvement.classify("Spark", [sk("Spark", 1, spell=True), sk("Frost Bomb", 2, spell=True)])
    assert w["Spark"][0] == 1.0
    assert w["Frost Bomb"][0] == 0.0 and "on its own" in w["Frost Bomb"][1]


def test_cast_on_dodge_is_not_the_main_bt03():
    """BUILDTEST1's bt03: Skeletal Warrior named, Cast on Dodge's Tornado deals the rest: the dodge is the impetus."""
    skills = [sk("Skeletal Warrior", 1, summon={"limit": 3}), sk("Cast on Dodge", 2, energy=True),
              sk("Tornado", 2, spell=True, triggered=True), sk("Wardbound Minions", 3, summon={"limit": 1})]
    w = involvement.classify("Skeletal Warrior", skills)
    assert w["Tornado"][0] == 0.0 and "dodge" in w["Tornado"][1]
    assert w["Skeletal Warrior"][0] == 1.0 and w["Wardbound Minions"][0] == 0.0
    rows = [{"name": "Skeletal Warrior", "dps": 12.8, "weight": 1.0, "why": ""},
            {"name": "Tornado", "dps": 9000.0, "weight": 0.0, "why": ""},
            {"name": "Wardbound Minions", "dps": 2622.2, "weight": 0.0, "why": ""}]
    s = involvement.share(rows)
    assert s == pytest.approx(12.8 / 11635, rel=1e-6)
    assert involvement.deficit(s) > 0.99  # (the 9 Dec half rule's floor, kept for POE2_SEARCH_MAIN_RULE=half)
    # (MAINRULE1, THE USER 19 Dec: rewritten from the 9 Dec "0.1% under half" row) the warrior's 12.8 is under the bar,
    # Tornado's 9,000 (a skill not named, the dodge its impetus): FAIL, the row naming both
    row = involvement.check_row("Skeletal Warrior", involvement.report(rows, ["Skeletal Warrior"]))
    assert row["ok"] is False and row["rule"]["bar_skill"] == "Tornado" and row["rule"]["bar"] == 9000.0
    assert row["delivered"] == "Skeletal Warrior 13 (0%); the biggest skill not named: Tornado 9,000"
    assert "at or under the bar: Skeletal Warrior" in row["note"]
    assert involvement.floor_short(rows, ["Skeletal Warrior"]) == pytest.approx((9000 - 12.8) / 9000 + 1e-3)


def test_cast_on_critical_from_the_mains_crits():
    skills = [sk("Spark", 1, spell=True), sk("Cast on Critical", 2, energy=True),
              sk("Comet", 2, spell=True, triggered=True)]
    w = involvement.classify("Spark", skills, own_dps={"Spark": 100.0, "Comet": 900.0})
    assert w["Comet"][0] == 1.0  # (Spark is the only skill that can crit to fill it)
    # a second hitter you use shares the Energy by its own DPS
    skills.append(sk("Frost Bomb", 3, spell=True))
    w = involvement.classify("Spark", skills, own_dps={"Spark": 300.0, "Frost Bomb": 100.0, "Comet": 900.0})
    assert w["Comet"][0] == pytest.approx(0.75)
    assert w["Frost Bomb"][0] == 0.0


def test_the_users_spark_example_fails():
    """'I just don't want to pick spark as the main skill, and the optimizer chooses frost bomb and comet ... ignoring
    spark entirely': Comet in a Cast on Critical fed by Frost Bomb alone (Spark not used) involves no Spark."""
    skills = [sk("Frost Bomb", 3, spell=True), sk("Cast on Critical", 2, energy=True),
              sk("Comet", 2, spell=True, triggered=True)]
    w = involvement.classify("Spark", skills, own_dps={"Frost Bomb": 100.0, "Comet": 900.0})
    assert w["Comet"][0] == 0.0 and w["Frost Bomb"][0] == 0.0


def test_melee_hit_meta_needs_a_melee_main():
    skills = [sk("Spark", 1, spell=True), sk("Thundergod's Wrath", 2, energy=True),
              sk("Lightning Bolt", 2, spell=True, triggered=True)]
    assert involvement.classify("Spark", skills)["Lightning Bolt"][0] == 0.0
    skills[0] = sk("Rolling Slam", 1, attack=True, melee=True)
    assert involvement.classify("Rolling Slam", skills)["Lightning Bolt"][0] == 1.0


def test_cast_on_minion_death_from_the_named_minion():
    skills = [sk("Skeletal Warrior", 1, summon={"limit": 3}), sk("Cast on Minion Death", 2, energy=True),
              sk("Bone Blast", 2, spell=True, triggered=True)]
    assert involvement.classify("Skeletal Warrior", skills)["Bone Blast"][0] == 1.0
    skills.append(sk("Skeletal Sniper", 3, summon={"limit": 1}))
    w = involvement.classify("Skeletal Warrior", skills)
    assert w["Bone Blast"][0] == pytest.approx(0.75) and "LOW" in w["Bone Blast"][1]
    # temporary minions expire, they aren't Killed: they take no part
    skills.append(sk("Raging Spirits", 4, summon={"limit": 10, "duration": 8}))
    assert involvement.classify("Skeletal Warrior", skills)["Bone Blast"][0] == pytest.approx(0.75)
    # a main that makes no minions: none of it
    assert involvement.classify("Spark", skills + [sk("Spark", 4, spell=True)])["Bone Blast"][0] == 0.0


def test_a_support_trigger_in_the_mains_group():
    """Doedre's Undoing / Living Lightning / Elemental Discharge: a skill the main's own group triggers is the main's."""
    skills = [sk("Fireball", 1, spell=True), sk("Living Lightning", 1, triggered=True, summon={"limit": 10})]
    assert involvement.classify("Fireball", skills)["Living Lightning"][0] == 1.0
    # and an added source named after a support of the main's group
    w, why = involvement.weight_of("Fireball", {}, "Living Lightning", None, ["Fireball", "Living Lightning II"])
    assert w == 1.0 and "Living Lightning II" in why


def test_a_meta_group_the_main_sits_in_is_not_its_impetus():
    """The main Tornado in a Cast on Dodge group: its own damage counts; another spell the dodge triggers doesn't."""
    skills = [sk("Cast on Dodge", 1, energy=True), sk("Tornado", 1, spell=True, triggered=True),
              sk("Frost Bomb", 1, spell=True, triggered=True)]
    w = involvement.classify("Tornado", skills)
    assert w["Tornado"][0] == 1.0 and w["Frost Bomb"][0] == 0.0
    # the main IS the meta gem: its group's skills are the main's
    assert involvement.classify("Cast on Dodge", skills)["Frost Bomb"][0] == 1.0


def test_a_payoff_the_main_primes(monkeypatch):
    """Leap Slam's hits build Heavy Stun; Boneshatter's Crushing Blow reads it: a primed payoff counts."""
    ids = {"LeapSlam": frozenset({"active_skill_hit_damage_stun_multiplier_+%_final"}), "Boneshatter": frozenset({"crushing_blow_vs_primed"}), "Spark": frozenset()}
    monkeypatch.setattr(complements, "effect_stat_ids", lambda eid: ids.get(eid, frozenset()))
    gems = {"Leap Slam": {"name": "Leap Slam", "grantedEffectId": "LeapSlam", "skillTypes": ["Attack", "Melee", "Slam"]},
            "Boneshatter": {"name": "Boneshatter", "grantedEffectId": "Boneshatter", "skillTypes": ["Attack", "Melee"]},
            "Spark": {"name": "Spark", "grantedEffectId": "Spark", "skillTypes": ["Spell", "Lightning", "Damage"]}}
    skills = [sk("Leap Slam", 1, attack=True, melee=True), sk("Boneshatter", 2, attack=True, melee=True)]
    w = involvement.classify("Leap Slam", skills, {1: ["Leap Slam"], 2: ["Boneshatter"]}, gems)
    assert w["Boneshatter"][0] == 1.0 and "Heavy Stun" in w["Boneshatter"][1]
    # Spark's hits build the Heavy Stun bar GENERICALLY (any damaging hit); the synergy table counts a Crushing Blow
    # skill as a reader that never builds it (complements' not_stats), so Spark primes it too
    w = involvement.classify("Spark", [sk("Spark", 1, spell=True), sk("Boneshatter", 2, attack=True, melee=True)],
                             {1: ["Spark"], 2: ["Boneshatter"]}, gems)
    assert w["Boneshatter"][0] == 1.0
    # a payoff that reads Heavy Stun AND builds it with its own hits primes itself: a generic builder main isn't its
    # impetus (an explicit one, Leap Slam, still is)
    ids["Hammer"] = frozenset({"damage_+%_against_heavy_stunned_enemies"})
    gems["Hammer"] = {"name": "Hammer", "grantedEffectId": "Hammer", "skillTypes": ["Attack", "Melee"]}
    side = [sk("Hammer", 2, attack=True, melee=True)]
    w = involvement.classify("Spark", [sk("Spark", 1, spell=True)] + side, {1: ["Spark"], 2: ["Hammer"]}, gems)
    assert w["Hammer"][0] == 0.0
    w = involvement.classify("Leap Slam", [sk("Leap Slam", 1, attack=True, melee=True)] + side,
                             {1: ["Leap Slam"], 2: ["Hammer"]}, gems)
    assert w["Hammer"][0] == 1.0
    gems["Boneshatter"]["grantedEffectId"] = "Spark"  # (a payoff that reads nothing)
    w = involvement.classify("Spark", [sk("Spark", 1, spell=True), sk("Boneshatter", 2, attack=True, melee=True)],
                             {1: ["Spark"], 2: ["Boneshatter"]}, gems)
    assert w["Boneshatter"][0] == 0.0


def test_entry_rows_and_the_floor():
    obj = SimpleNamespace(full=True, entry_scales={"Tornado": 0.5}, press_scales={}, on_death=set())
    stats = {"FullDPS": 1000.0, "SkillDPS": [
        {"name": "Skeletal Warrior", "dps": 100.0, "count": 3},
        {"name": "Tornado", "dps": 1400.0},
        {"name": "Best Bleed DPS", "dps": 50.0, "source": "Skeletal Warrior"}]}
    weights = {"Skeletal Warrior": (1.0, "own"), "Tornado": (0.0, "dodge")}
    rows = involvement.entry_rows(obj, stats, {"Living Lightning": 50.0}, "Skeletal Warrior", weights,
                                  ["Skeletal Warrior"])
    by = {r["name"]: r for r in rows}
    assert by["Skeletal Warrior"]["dps"] == 300.0 and by["Tornado"]["dps"] == 700.0
    assert by["Best Bleed DPS (Skeletal Warrior)"]["weight"] == 1.0
    assert by["Living Lightning (computed outside PoB)"]["weight"] == 0.0
    s = involvement.share(rows)
    assert s == pytest.approx(350 / 1100)
    assert involvement.deficit(s) > 0
    assert involvement.deficit(0.6) == 0.0 and involvement.deficit(None) == 0.0
    assert involvement.deficit(0.5) > 0  # (exactly half isn't the majority)
    rep = involvement.report(rows, "Skeletal Warrior")
    assert rep["sources"][0]["name"] == "Tornado" and rep["sources"][0]["involved"] == 0.0
    # (MAINRULE1: rewritten from "a share of 0.62 passes") the warrior's 350 (its 300 + its Bleed 50) is under Tornado's
    # 700: FAIL whatever share is written; with Tornado at 0.4 of its 1,400 (280) the warrior out-damages it: PASS
    assert involvement.check_row("Skeletal Warrior", {**rep, "share": 0.62})["ok"] is False
    obj.entry_scales = {"Tornado": 0.2}
    rows = involvement.entry_rows(obj, stats, {"Living Lightning": 50.0}, "Skeletal Warrior", weights,
                                  ["Skeletal Warrior"])
    assert involvement.check_row("Skeletal Warrior", involvement.report(rows, "Skeletal Warrior"))["ok"] is True


def test_objective_floor_and_switch(monkeypatch):
    from builder.search.objective import Objective

    obj = Objective.__new__(Objective)
    obj.base_full, obj.extra = True, False
    obj.entry_scales, obj.press_scales, obj.on_death = {}, {}, set()
    obj.added_parts, obj.added_dps = {}, 0.0
    obj.involvement = {"main": "Spark", "weights": {"Spark": (1.0, ""), "Comet": (0.0, "")}, "main_gems": ["Spark"]}
    stats = {"FullDPS": 1000.0, "SkillDPS": [{"name": "Spark", "dps": 200.0}, {"name": "Comet", "dps": 800.0}]}
    # (MAINRULE2: no floor by default, THE USER 19 Dec; the A/B switch restores MAINRULE1's)
    monkeypatch.delenv(involvement.MAIN_RULE_SWITCH, raising=False)
    assert obj.involved_short(stats) == 0.0
    monkeypatch.setenv(involvement.MAIN_RULE_SWITCH, "outdamage")
    # (MAINRULE1: rewritten from the 9 Dec (0.5 - 0.2) / 0.5) Spark's 200 under Comet's 800: (800 - 200) / 800
    assert obj.involved_short(stats) == pytest.approx(0.75 + 1e-3)
    obj.involvement = None
    assert obj.involved_short(stats) == 0.0
    obj.involvement = {"main": "Spark", "weights": {}, "main_gems": []}
    monkeypatch.setattr(involvement, "NAMED_MAIN_SHARE", False)
    assert obj.involved_short(stats) == 0.0


def test_pobs_combined_dot_entry_is_split_as_the_named_ones():
    """bt03's rerun: 'Full DoT DPS' 409 beside the main's 465: PoB names no skill there."""
    obj = SimpleNamespace(full=True, entry_scales={}, press_scales={}, on_death=set())
    stats = {"FullDPS": 1.0, "SkillDPS": [{"name": "Skeletal Warrior Minion", "dps": 300.0},
                                          {"name": "Tornado", "dps": 100.0}, {"name": "Full DoT DPS", "dps": 400.0}]}
    rows = involvement.entry_rows(obj, stats, {}, "Skeletal Warrior", {"Tornado": (0.0, "dodge")})
    dot = next(r for r in rows if r["name"] == "Full DoT DPS")
    assert dot["weight"] == pytest.approx(0.75) and "LOW" in dot["why"]
    assert involvement.share(rows) == pytest.approx(0.75)


def test_an_added_input_counts_by_its_source_bt8():
    """bt8 (POE2T16957): Living Lightning's added DPS (a support in Spark's own group, its minions made by Spark's
    Lightning hits) read as "computed outside PoB", not Spark's: 68.8% where it is 100%. The share now names it by its
    source (Assumptions.apply sets Objective.added_named from the mods), as the result's added split does."""
    from builder.search.objective import Objective

    obj = Objective.__new__(Objective)
    obj.base_full, obj.extra = True, False
    obj.entry_scales, obj.press_scales, obj.on_death = {}, {}, set()
    obj.added_parts, obj.added_dps = {}, 997.0
    obj.added_named = involvement.added_named([{"kind": "Derived", "fn": next(iter(__import__(
        "builder.search.models", fromlist=["ADDED_FNS"]).ADDED_FNS)), "name": "AddedLivingLightning", "value": 99700.0}])
    assert obj.added_named == [("Living Lightning", 997.0)]
    obj.involvement = {"main": "Spark", "weights": {"Spark": (1.0, "")},
                       "main_gems": ["Spark", "Lightning Penetration", "Living Lightning", "Unleash"]}
    stats = {"FullDPS": 2197.0, "SkillDPS": [{"name": "Spark", "dps": 2197.0}]}
    rows = obj.involved_rows(stats)
    assert [r["name"] for r in rows] == ["Spark", "Living Lightning" + involvement.ADDED_SUFFIX]
    assert involvement.share(rows) == pytest.approx(1.0)
    # an unnamed sum (no matching input) still reads as before: not the main's
    obj.added_named = []
    assert involvement.share(obj.involved_rows(stats)) == pytest.approx(2197.0 / 3194.0)


def test_the_results_added_split_and_the_share_agree():
    from builder.search.inner import added_parts_complete
    from builder.search.models import ADDED_FNS

    fn = next(iter(ADDED_FNS))
    mods = [{"kind": "Derived", "fn": fn, "name": "AddedLivingLightning", "value": 99700.0}]
    assert added_parts_complete({}, mods, 997.0) == {"Living Lightning": 997.0}
    assert added_parts_complete({"Animus Splinters": 997.0}, mods, 997.0) == {"Animus Splinters": 997.0}
