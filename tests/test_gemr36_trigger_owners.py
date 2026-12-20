"""(GEMR36; the manager's row 19 Dec, THE USER's 9 Dec rule "it's fine if the main skill actually triggers other skills to
go off", memory named-main-involvement) The named main's share of skills triggered by ITS events outside its group:
an item trigger rated from the main's crits / hits only, and a skill triggered when you Heavy Stun (the main's share of
the boss's Heavy Stuns). Concussive Runes' shockwave IN the main's group was already the main's (classify's group rule)."""
from __future__ import annotations

from types import SimpleNamespace as S

from builder.search import involvement, models, r10_gemr1


def sk(name, group, sid=None, **kw):
    return S(name=name, group=group, skill_id=sid, attack=kw.get("attack", True), spell=False, melee=True,
             triggered=kw.get("triggered", False), energy=None, summon=None, by_totem=False)


def test_the_shockwave_in_the_mains_group_was_already_the_mains():
    found = [sk("Boneshatter", 1), sk("Concussive Runes", 1, "SupportConcussiveRunesShockwavePlayer", triggered=True)]
    w = involvement.classify("Boneshatter", found, {1: ["Boneshatter", "Concussive Runes"]})
    assert w["Concussive Runes"][0] == 1.0
    # its PoB entry ("Concussive Runes") or an added source by the support's name: the main's
    assert involvement.weight_of("Boneshatter", w, "Concussive Runes")[0] == 1.0
    assert involvement.weight_of("Boneshatter", {}, "Concussive Runes (computed outside PoB)", None,
                                 ["Boneshatter", "Concussive Runes"])[0] == 1.0
    # in another skill's group, set off by THAT Attack's Heavy Stuns: not the main's
    other = [sk("Boneshatter", 1), sk("Sunder", 2), sk("Concussive Runes", 2, triggered=True)]
    assert involvement.classify("Boneshatter", other, {1: ["Boneshatter"], 2: ["Sunder", "Concussive Runes"]})[
        "Concussive Runes"][0] == 0.0


def test_an_item_trigger_rated_from_the_mains_crits_is_the_mains():
    main = sk("Spark", 1)
    found = [main, sk("Lightning Bolt", 3, "UniqueBreachLightningBoltPlayer", triggered=True)]
    notes = [{"label": "Lightning Bolt triggered by your item, per second*", "value": 1.2}]
    inv = {"weights": involvement.classify("Spark", found, {1: ["Spark"], 3: ["Lightning Bolt"]})}
    assert inv["weights"]["Lightning Bolt"][0] == 0.0  # (before: "deals its damage on its own")
    r10_gemr1.credit_triggers(inv, r10_gemr1.trigger_owners(found, main, {}, notes))
    assert inv["weights"]["Lightning Bolt"][0] == 1.0 and "crits" in inv["weights"]["Lightning Bolt"][1]
    # no rate from the model: unchanged; a gem Lightning Bolt beside it: the name left as it is (the lower reading)
    assert r10_gemr1.trigger_owners(found, main, {}, [{**notes[0], "value": 0}]) == {}
    gem = found + [sk("Lightning Bolt", 4, "LightningBoltPlayer")]
    assert r10_gemr1.trigger_owners(gem, main, {}, notes) == {}


def test_a_skill_triggered_on_heavy_stun_takes_the_mains_share_of_the_stuns(monkeypatch):
    main = sk("Boneshatter", 1)
    found = [main, sk("Anchor Drop", 5, "AnchorDropPlayer", triggered=True)]
    monkeypatch.setattr(models, "at_main_share", lambda st: st)
    monkeypatch.setattr(models, "stun_landed_by_others", lambda st: 0.25)
    got = r10_gemr1.trigger_owners(found, main, {}, [])
    assert got["Anchor Drop"][0] == 0.75 and "Heavy Stun" in got["Anchor Drop"][1]
    # the main can't stun: none of it
    assert r10_gemr1.trigger_owners(found, main, {"Flag:CannotStun": True}, [])["Anchor Drop"][0] == 0.0
    # in the main's own group: classify's group rule already gives 1, nothing here
    assert r10_gemr1.trigger_owners([main, sk("Anchor Drop", 1, "AnchorDropPlayer")], main, {}, []) == {}
    assert r10_gemr1.trigger_owners(found, None, {}, []) == {}


def test_the_other_heavy_stun_carriers_and_not_the_impaling_blade_supports(monkeypatch):
    # (GEMR39, RESEARCH130 Q6) the "of Blood" suffix's Impaling Blade and Facebreaker's Smash to Smithereens fire on your
    # Heavy Stuns; the Impaling Blade I-III supports' swords fire on attack HITS (their own model) and never take this
    main = sk("Boneshatter", 1)
    monkeypatch.setattr(models, "at_main_share", lambda st: st)
    monkeypatch.setattr(models, "stun_landed_by_others", lambda st: 0.4)
    found = [main, sk("Impaling Blade", 6, "TriggeredImpalingBladeOnStunPlayer", triggered=True),
             sk("Smash to Smithereens", 7, "SmashToSmithereensPlayer", triggered=True)]
    got = r10_gemr1.trigger_owners(found, main, {}, [])
    assert got["Impaling Blade"][0] == 0.6 and got["Smash to Smithereens"][0] == 0.6
    support = [main, sk("Impaling Blade", 2, "TriggeredImpalingBladePlayerTwo", triggered=True)]
    assert r10_gemr1.trigger_owners(support, main, {}, []) == {}
    assert not {"TriggeredImpalingBladePlayer", "TriggeredImpalingBladePlayerTwo",
                "TriggeredImpalingBladePlayerThree"} & set(r10_gemr1.HEAVY_STUN_TRIGGERED)


def test_credit_never_lowers_a_weight():
    inv = {"weights": {"Anchor Drop": (1.0, "x")}}
    r10_gemr1.credit_triggers(inv, {"Anchor Drop": (0.5, "y"), "New": (0.3, "z")})
    assert inv["weights"] == {"Anchor Drop": (1.0, "x"), "New": (0.3, "z")}
    r10_gemr1.credit_triggers(None, {"A": (1.0, "")})  # (no named main: nothing)


def test_credit_goes_to_the_required_skills_own_dict():
    # (GEMR39, MAINRULE2's answer 19 Dec ~21:00) mainrule-1: involvement["per"][<required skill>]["weights"]
    first, second = {"Boneshatter": (1.0, "own")}, {"Spark": (1.0, "own")}
    inv = {"per": {"Boneshatter": {"weights": first}, "Spark": {"weights": second}}, "weights": first}
    owners = {"Anchor Drop": (0.75, "Heavy Stun")}
    r10_gemr1.credit_triggers(inv, owners, "Spark")
    assert second["Anchor Drop"] == (0.75, "Heavy Stun") and "Anchor Drop" not in first
    r10_gemr1.credit_triggers(inv, {"Lightning Bolt": (1.0, "crits")}, "Frost Bomb")  # (not required: nothing)
    assert "Lightning Bolt" not in first and "Lightning Bolt" not in second
    r10_gemr1.credit_triggers(inv, {"Lightning Bolt": (1.0, "crits")}, None)
    assert "Lightning Bolt" not in first and "Lightning Bolt" not in second
    old = {"weights": {}}  # (no "per": gem-10's single dict, as before)
    r10_gemr1.credit_triggers(old, owners, "Boneshatter")
    assert old["weights"]["Anchor Drop"][0] == 0.75
