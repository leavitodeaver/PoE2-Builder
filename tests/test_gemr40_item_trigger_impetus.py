"""(GEMR40, A67-475; the manager 21 Dec ~01:25) An item trigger counts for a skill only when that skill's OWN hits /
crits set it off (THE USER's 9 Dec rule, memory named-main-involvement: "cast on dodge" isn't involvement). Earthbound's
Spark ('Trigger Spark Skill on killing a Shocked Enemy', event "kill") is rated from the build's kills of Shocked enemies,
so it is no skill's; Choir of the Storm's Lightning Bolt from the main's crits is the main's; a side (second required)
skill whose hits set it off raises ITS dict, not the first required skill's."""
from __future__ import annotations

from types import SimpleNamespace as S

from builder.search import models, r10_gemr1


def sk(name, group, sid=None, **kw):
    return S(name=name, group=group, skill_id=sid, attack=kw.get("attack", True), spell=False, melee=True,
             triggered=kw.get("triggered", False), item_triggered=kw.get("item_triggered", False), energy=None,
             summon=None, by_totem=False)


def note(name, value):
    return {"label": f"{name} triggered by your item, per second*", "value": value}


def test_the_kill_event_is_in_item_triggers_and_is_not_a_main_event():
    events = {name: event for _, name, event, _, _ in models.ITEM_TRIGGERS}
    assert events.get("Spark") == "kill"  # (roles-1 d68b0251d's entry, on main 4a31d3a18)
    assert "kill" not in r10_gemr1.ITEM_TRIGGER_MAIN_EVENTS
    assert set(r10_gemr1.ITEM_TRIGGER_MAIN_EVENTS) == {"crit", "weapon_hit"}


def test_a_kill_triggered_item_skill_is_not_credited():
    main = sk("Frost Bomb", 1)
    found = [main, sk("Spark", 3, "SparkPlayer", triggered=True, item_triggered=True)]
    assert r10_gemr1.trigger_owners(found, main, {}, [note("Spark", 0.8)]) == {}
    # nor when the main is itself a Spark gem: the kills are any skill's
    spark = sk("Spark", 1, "SparkPlayer")
    assert r10_gemr1.trigger_owners([spark] + found[1:], spark, {}, [note("Spark", 0.8)]) == {}


def test_a_crit_triggered_item_skill_from_the_mains_crits_is_credited_beside_a_kill_one():
    main = sk("Frost Bomb", 1)
    found = [main, sk("Lightning Bolt", 3, "UniqueBreachLightningBoltPlayer", triggered=True),
             sk("Spark", 4, "SparkPlayer", triggered=True, item_triggered=True)]
    got = r10_gemr1.trigger_owners(found, main, {}, [note("Lightning Bolt", 1.2), note("Spark", 0.8)])
    assert set(got) == {"Lightning Bolt"} and got["Lightning Bolt"][0] == 1.0 and "crits" in got["Lightning Bolt"][1]


def test_a_side_skills_hits_credit_the_side_skill_not_the_main():
    # two required skills; the internal main (whose hits the model reads) is the SECOND one
    first, second = {"Frost Bomb": (1.0, "own")}, {"Boneshatter": (1.0, "own")}
    inv = {"per": {"Frost Bomb": {"weights": first}, "Boneshatter": {"weights": second}}, "weights": first}
    side = sk("Boneshatter", 2)
    found = [sk("Frost Bomb", 1, attack=False), side, sk("Molten Shower", 5, "TriggeredMoltenShowerPlayer", triggered=True)]
    owners = r10_gemr1.trigger_owners(found, side, {}, [note("Molten Shower", 2.0)])
    assert owners["Molten Shower"][0] == 1.0 and "hits" in owners["Molten Shower"][1]
    r10_gemr1.credit_triggers(inv, owners, side.name)
    assert second["Molten Shower"][0] == 1.0
    assert "Molten Shower" not in first and "Molten Shower" not in inv["weights"]


def test_other_events_and_a_same_named_gem_leave_the_weight_alone(monkeypatch):
    main = sk("Frost Bomb", 1)
    rows = ((None, "Spark", "crit", 0.0, None), (None, "Ward Burst", "block", 0.0, None))
    monkeypatch.setattr(models, "ITEM_TRIGGERS", rows)
    monkeypatch.setattr(models, "ITEM_TRIGGER_IDS", {"Spark": "SparkPlayer", "Ward Burst": "WardBurstPlayer"})
    granted = sk("Spark", 3, "SparkPlayer", triggered=True, item_triggered=True)
    notes = [note("Spark", 1.0), note("Ward Burst", 1.0)]
    blocks = [main, granted, sk("Ward Burst", 6, "WardBurstPlayer", triggered=True)]
    assert set(r10_gemr1.trigger_owners(blocks, main, {}, notes)) == {"Spark"}  # (a "block" event: not the main's)
    # a Spark GEM in a side group shares the id SparkPlayer; the bridge's item flag tells them apart: name left alone
    assert r10_gemr1.trigger_owners([main, granted, sk("Spark", 4, "SparkPlayer")], main, {}, notes) == {}
