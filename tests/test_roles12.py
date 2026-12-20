"""ROLES12: Earthbound's "Trigger Spark Skill on killing a Shocked Enemy". The game's skill is trigger-only
(UniqueEarthboundTriggeredSparkPlayer: Triggered, InbuiltTrigger); PoB grants the castable SparkPlayer, so the bridge
marks that grant triggered (itemTriggerGrants) and item_trigger_model rates it at the build's kills of Shocked enemies
(an UNDERCOUNT before: never rated). Pure: no PoB."""
import pytest

from pathlib import Path

from builder.search import conditions, models

BRIDGE_LUA = Path(__file__).resolve().parent.parent / "engine" / "bridge.lua"  # (TRAIN187 fix: not cwd-relative; PobEngine / replay chdir into PoB src)
from builder.search.models import Skill

EARTHBOUND = "Trigger Spark Skill on killing a Shocked Enemy"


def spark(group, flagged, main=False):
    return Skill("Spark", group, spell=True, skill_id="SparkPlayer", item_triggered=flagged)


def rate_of(mods, group):
    return next(m["value"] for m in mods if m.get("key") == "triggerRate" and m.get("group") == group)


def test_earthbound_s_spark_is_rated_at_the_kills_of_shocked_enemies():
    gem, item = spark(2, False), spark(7, True)
    stats = {"Speed": 2.0, models.SHOCKED_KILLS_KEY: (0.25, "0.500 kills/s x 50% Shocked")}
    mods, notes, groups = models.item_trigger_model([EARTHBOUND], stats, [gem, item], gem)
    # the Spark GEM is the main: the item's flagged copy (group 7) takes the rate; the gem keeps its own
    assert groups == {7} and all(m.get("group") == 7 for m in mods)
    assert rate_of(mods, 7) == pytest.approx(0.25)  # no Cooldown: every kill of a Shocked enemy
    assert "Shocked" in notes[0]["basis"] and notes[0]["value"] == pytest.approx(0.25)


def test_no_kills_means_no_sparks_and_no_flat_rate():
    item = spark(7, True)
    mods, notes, groups = models.item_trigger_model([EARTHBOUND], {"Speed": 2.0}, [item], None)
    assert not groups and notes[0]["value"] == 0
    stats = {models.SHOCKED_KILLS_KEY: (0.0, "a lone boss: no kills")}
    assert not models.item_trigger_model([EARTHBOUND], stats, [item], None)[2]


def test_an_unflagged_spark_gem_never_takes_earthbound_s_rate():
    gem = spark(2, False)
    stats = {models.SHOCKED_KILLS_KEY: (0.4, "x")}
    mods, _notes, groups = models.item_trigger_model([EARTHBOUND], stats, [gem], None)
    assert mods == [] and groups == set()


def test_earthbound_s_own_spark_as_the_main_skill_gets_its_trigger_rate():
    item = spark(7, True)
    mods, _notes, groups = models.item_trigger_model([EARTHBOUND], {models.SHOCKED_KILLS_KEY: (0.3, "x")}, [item], item)
    assert groups == {7} and rate_of(mods, 7) == pytest.approx(0.3)


def test_the_kill_rate_is_gated_by_shock_on_the_boss():
    base = {"Speed": 2.0, "HitChance": 100.0, "ShockDuration": 4.0, "_kills": (0.5, 0.5, "the adds")}
    none, _ = conditions.kill_events("on killing a shocked enemy", {**base, "ShockChancePerHit": 0.0})
    some, how = conditions.kill_events("on killing a shocked enemy", {**base, "ShockChancePerHit": 30.0})
    assert none == 0.0 and 0 < some <= 0.5 and "Shock" in how


def test_bridge_marks_earthbound_s_spark_grant_triggered():
    text = open(BRIDGE_LUA, encoding="utf-8").read()
    assert '{ line = "^trigger spark skill on killing a shocked", skillId = "SparkPlayer" }' in text
    at = text.index("for _, rule in ipairs(bridge.itemTriggerGrants) do")
    assert "granted.triggered = true" in text[at:at + 900]


def test_bridge_marks_dusk_vigil_s_ember_grant_triggered():
    text = open(BRIDGE_LUA, encoding="utf-8").read()
    assert '{ line = "^trigger ember fusillade skill on casting a spell", skillId = "EmberFusilladePlayer" }' in text


def test_dusk_vigil_reads_the_staff_s_copy_before_a_side_ember_gem():
    main = Skill("Spark", group=1, spell=True)
    stats_ = {models.EMBER_CAP_STAT: 6, models.EMBER_MORE_STAT: 5}
    gem = Skill("Ember Fusillade", group=2, spell=True, level_stats=dict(stats_))
    staff = Skill("Ember Fusillade", group=3, spell=True, level_stats=dict(stats_), item_triggered=True)
    line = "Trigger Ember Fusillade Skill on casting a Spell"
    _mods, _notes, groups, _keep = models.dusk_vigil_model([line], {"Speed": 1.4286}, [main, gem, staff], main,
                                                           100.0, 200.0, 1.32)
    assert groups == {3}  # (a strong Ember: the pause pays; the staff's group, not the gem's 2)


def test_bridge_marks_every_item_decompose_grant_triggered():
    # Corpsewade and the Bloodforged boots prefix both grant CorpsewadeCorpseCloudPlayer (Triggered, InbuiltTrigger);
    # PoB grants the castable CorpseCloudPlayer for "Grants Skill: [Level N] Decompose"
    text = open(BRIDGE_LUA, encoding="utf-8").read()
    assert '{ line = "^grants skill: .*decompose$", skillId = "CorpseCloudPlayer" }' in text
    import re
    pattern = re.compile(r"^grants skill: .*decompose$")  # (the Lua pattern reads the same here)
    assert pattern.match("grants skill: decompose") and pattern.match("grants skill: level 20 decompose")
    assert not pattern.match("trigger decompose every 1.2 metres travelled")


def test_an_item_triggered_skill_is_not_a_button():
    from builder.request import constraints
    spark = {"name": "Spark", "support": False, "skillTypes": ["Spell", "Projectile", "Lightning"]}
    assert constraints.presses(spark)
    assert not constraints.presses({**spark, "itemTriggered": True})
    facts = {"skillGroups": [{"enabled": True, "fromItem": True, "fullDPS": True, "main": False,
                              "gems": [{**spark, "enabled": True, "itemTriggered": True}]}]}
    assert "Spark" not in constraints.player_buttons(facts, set())


def test_bridge_facts_carry_the_item_trigger_flag():
    text = open(BRIDGE_LUA, encoding="utf-8").read()
    at = text.index("function bridge.facts(args)")
    assert "itemTriggered = gem.triggered and true or nil" in text[at:at + 1500]


def test_an_item_triggered_remnant_source_costs_no_press():
    from types import SimpleNamespace
    from builder.search.assumptions import Assumptions

    class Build:
        ctx = SimpleNamespace(gems={})

        def call(self, method, **kw):
            return {"Speed": 2.0, "HitChance": 100}

        def main_group(self):
            return {"index": 1}

        def groups(self):
            return []

    skills = [{"name": "Frost Bomb", "disabled": False, "group": 3, "castTime": 1.0, "cooldownRecovery": 1.0,
               "itemTriggered": True}]
    a = Assumptions(Build())
    assert a.remnant_presses(skills, "Transmutation Explosion") == ([], [])
    skills[0]["itemTriggered"] = False
    assert a.remnant_presses(skills, "Transmutation Explosion")[0]
