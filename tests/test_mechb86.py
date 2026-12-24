"""MECHB86: triggered granted skills as the MAIN skill (models.granted_main_model) and their side models told apart by
skill id (item_trigger_model, tempest_caller_model). Pure."""
import pytest

from builder.search import models
from builder.search.models import Skill

CHOIR = "Trigger Lightning Bolt Skill on Critical Hit"
BRUTUS = "Hits with this Weapon have 5% chance to Trigger Molten Shower per 25 Strength"
TEMPEST = "Trigger Elemental Storm on Critical Hit with Spells"


def bolt(group=11):
    return Skill("Lightning Bolt", group, spell=True, triggered=True, skill_id="UniqueBreachLightningBoltPlayer")


def test_a_choir_main_is_fed_by_the_other_skills_crits_pressed_triggered_and_free():
    feeders = [
        {"name": "Spark", "uses": 2.0, "crit": 25.0, "how": "pressed", "types": {"Spell"}},
        {"name": "Comet", "uses": 0.2, "crit": 50.0, "how": "triggered", "types": {"Spell"}},  # (R78-2: counts)
        {"name": "Lightning Bolt", "uses": 3.0, "crit": 40.0, "how": "free", "types": {"Spell"}},
        {"name": "Power Siphon", "uses": 2.5, "crit": 10.0, "how": "free", "types": {"Attack"}},
    ]
    mods, notes = models.granted_main_model(bolt(), [CHOIR], feeders, 0.6, 0.5)
    uses = 2.0 + 0.2 + 3.0 * 0.6
    events = 2.0 * 0.25 + 0.2 * 0.5 + 3.0 * 0.4 * 0.6
    want = models.cooldown_trigger_rate(uses, events / uses, 0.5, 5)  # (5 stored uses: MECHR67 D74)
    rate = next(m["value"] for m in mods if m.get("key") == "triggerRate")
    assert rate == pytest.approx(want, abs=1e-3) and all(m.get("group") == 11 for m in mods)
    assert "Press Lightning Bolt" in notes[0]["play"] and "Without it" in notes[0]["play"]


def test_nothing_to_feed_it_is_zero_not_the_cooldown_rate():
    mods, notes = models.granted_main_model(bolt(), [CHOIR], [], 1.0, 0.5)
    assert next(m["value"] for m in mods if m.get("key") == "triggerRate") == 0
    assert "not the Cooldown-cap rate" in notes[0]["basis"]
    # no trigger line, or not a known granted skill: the fallback stays
    assert models.granted_main_model(bolt(), [], [], 1.0, 0.5) is None
    assert models.granted_main_model(Skill("Lightning Bolt", 2, spell=True, skill_id="LightningBoltPlayer"),
                                     [CHOIR], [], 1.0, 0.5) is None


def test_a_brutus_shower_is_fed_by_its_own_weapon_s_hits():
    shower = Skill("Molten Shower", 1, triggered=True, skill_id="TriggeredMoltenShowerPlayer")
    feeders = [{"name": "Armour Breaker", "uses": 3.0, "how": "pressed", "types": {"Attack"}, "weapons": "alternate"},
               {"name": "Arc", "uses": 2.0, "how": "pressed", "types": {"Spell"}, "crit": 50.0}]
    fed = models.granted_main_feed("TriggeredMoltenShowerPlayer", feeders, 200.0, "main", [BRUTUS])
    assert fed[0]["events"] == pytest.approx(3.0 * 0.40 * 0.5) and fed[1]["events"] == 0  # (8 x 5% at 200 Str)
    both = models.granted_main_feed("TriggeredMoltenShowerPlayer", [{**feeders[0], "weapons": "both"}], 200.0, "off",
                                    [BRUTUS])
    assert both[0]["events"] == pytest.approx(3.0 * 0.40)
    other = models.granted_main_feed("TriggeredMoltenShowerPlayer", [{**feeders[0], "weapons": "main"}], 200.0, "off",
                                     [BRUTUS])
    assert other[0]["events"] == 0
    mods, _ = models.granted_main_model(shower, [BRUTUS], feeders, 1.0, 0.25, strength=200.0, hand="main")
    assert next(m["value"] for m in mods if m.get("key") == "triggerRate") > 0


def test_a_storm_main_counts_spell_crits_only_and_scales_by_storms_up():
    storm = Skill("Elemental Storm", 1, triggered=True, skill_id="ElementalStormPlayer")
    feeders = [{"name": "Frost Bomb", "uses": 1.0, "crit": 30.0, "how": "free", "types": {"Spell"}},
               {"name": "Armour Breaker", "uses": 3.0, "crit": 50.0, "how": "pressed", "types": {"Attack"}}]
    mods, notes = models.granted_main_model(storm, [TEMPEST], feeders, 1.0, 3.0, duration=5.0)
    rate = next(m["value"] for m in mods if m.get("key") == "triggerRate")
    more = next(m for m in mods if m.get("kind") == "Raw")
    assert rate == pytest.approx(models.cooldown_trigger_rate(1.0, 0.3, 3.0), abs=1e-3)
    assert more["value"] == pytest.approx(100 * (rate * 5.0 - 1), abs=0.1) and more["group"] == 1
    # nothing that crits with Spells: 0 storms, none up
    mods, _ = models.granted_main_model(storm, [TEMPEST], feeders[1:], 1.0, 3.0, duration=5.0)
    assert next(m for m in mods if m.get("kind") == "Raw")["value"] == pytest.approx(-100)


def test_the_side_item_model_tells_choir_s_bolt_from_the_gem_by_id():
    gem = Skill("Lightning Bolt", 2, spell=True, skill_id="LightningBoltPlayer")
    stats = {"Speed": 2.0, "HitChance": 100.0, "CritChance": 50.0}
    # the gem is the main: Choir's copy (group 11) gets the rate, on its group only
    mods, notes, groups = models.item_trigger_model([CHOIR], stats, [gem, bolt()], gem)
    assert groups == {11} and mods and all(m.get("group") == 11 for m in mods)
    # Choir's bolt is the main: granted_main_model's, the side model leaves it (and the gem) alone
    assert models.item_trigger_model([CHOIR], stats, [gem, bolt()], bolt()) == ([], [], set())


def test_two_brutus_copies_share_an_alternating_attack_s_hits():
    attack = Skill("Armour Breaker", 4, attack=True, skill_id="ArmourBreakerPlayer")
    copies = [Skill("Molten Shower", g, triggered=True, skill_id="TriggeredMoltenShowerPlayer") for g in (8, 9)]
    stats = {"Speed": 3.0, "HitChance": 100.0, "Str": 200.0, "_weapons": "alternate"}
    mods, notes, groups = models.item_trigger_model([BRUTUS, BRUTUS], stats, [attack, *copies], attack)
    assert groups == {8, 9} and "x 0.50 with this weapon" in notes[0]["basis"]
    rate = next(m["value"] for m in mods if m.get("key") == "triggerRate")
    assert rate == pytest.approx(models.cooldown_trigger_rate(3.0, 0.40 * 0.5, 0.25, 3), abs=1e-3)  # (3 stored)


def test_the_side_storm_model_leaves_a_storm_main_alone():
    main = Skill("Elemental Storm", 1, triggered=True, skill_id="ElementalStormPlayer")
    tree = Skill("Elemental Storm", 10, triggered=True, skill_id="ElementalStormPlayer")
    assert models.tempest_caller_model([TEMPEST], {"Speed": 1.0}, [main, tree], main, {}) == ([], [], set())
