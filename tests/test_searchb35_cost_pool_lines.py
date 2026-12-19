"""SEARCHB35 row 3: the cost-pool lines the take-time judge (Tree.mana_before_life) missed are judged resolved, and the
keystones among them are re-tried by the "mana first" re-judge. Lines from the 1.0 tree (tree-1_0-73854d1). Pure."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import tree as tree_mod
from builder.search.tree import cost_cap_line

ALWAYS = ["Mana Costs are Doubled",  # Eldritch Battery 57513
          "Skill Mana Costs Converted to Life Costs", "You have no Mana",  # Blood Magic 51749
          "18% of Skill Mana Costs Converted to Life Costs",  # Price of Freedom 9908
          "25% of Spell Mana Cost Converted to Life Cost",  # Blood Transfusion 48524
          "50% of Skill Mana costs Converted to Life Costs if you've used a Life Flask in the past 8 seconds",
          "Skills gain a Base Life Cost equal to Base Mana Cost",  # Sanguimancy 8415
          "Gain 100% of Mana Cost as Extra Life Cost"]  # The Covenant (an item line)
LIFE_PAYER = ["Cannot Recover Life other than from Leech",  # Vaal Pact 33369
              "50% less Life Recovery from Flasks"]  # Eternal Youth 33404
NEVER = ["Enemies in your Presence have 75% reduced Life Regeneration rate",  # Heartstopping Presence
         "Targets Cursed by you have 100% reduced Life Regeneration Rate",  # Whispers of the Flesh
         "Enemies your Undead Minions Critically Hit have 75% reduced Life Regeneration Rate for 4 seconds",
         "20% increased Lightning Damage", "Energy Shield does not Recharge"]


def test_the_lines_the_judge_missed():
    for line in ALWAYS:
        assert cost_cap_line(line, binding=False, life_cost=False), line
    for line in LIFE_PAYER:
        assert cost_cap_line(line, False, True) and not cost_cap_line(line, False, False), line
    for line in NEVER:
        assert not cost_cap_line(line, False, True), line


def test_the_older_rules_hold():
    assert cost_cap_line("All Damage is taken from Mana before Life", False, False)
    assert cost_cap_line("50% less Mana Recovery Rate", False, False)
    assert not cost_cap_line("20% increased Mana Regeneration Rate", False, False)
    assert cost_cap_line("20% increased Mana Regeneration Rate", True, False)


def test_the_switch(monkeypatch):
    monkeypatch.setattr(tree_mod, "COST_POOL_JUDGED", False)
    assert not cost_cap_line("Mana Costs are Doubled", False, False)  # (MANA_WORSE alone: not "increased")
    assert not cost_cap_line("You have no Mana", False, False)
    assert not cost_cap_line("Cannot Recover Life other than from Leech", False, True)


LINES = {51749: ["You have no Mana", "Skill Mana Costs Converted to Life Costs"],
         57513: ["Convert 100% of maximum Energy Shield to maximum Mana", "Mana Costs are Doubled"],
         33369: ["50% more amount of Life Leeched", "Cannot Recover Life other than from Leech"],
         45918: ["All Damage is taken from Mana before Life", "50% less Mana Recovery Rate"],
         43324: ["8% of Skill Mana Costs Converted to Life Costs"],
         9: ["20% increased Lightning Damage"]}
TYPES = {51749: "Keystone", 57513: "Keystone", 33369: "Keystone", 45918: "Keystone", 43324: "Normal", 9: "Notable"}


def _tree(life_cost):
    return SimpleNamespace(ctx=SimpleNamespace(nodes={i: {"stats": v} for i, v in LINES.items()}),
                           conquered_lines=lambda: {},
                           build=SimpleNamespace(cost_cap_paid=1.0, stats={"LifePerSecondCost": life_cost}))


def test_take_time_judge_reads_them():
    assert tree_mod.Tree.mana_before_life(_tree(0.0), list(LINES)) == {51749, 57513, 45918, 43324}
    assert tree_mod.Tree.mana_before_life(_tree(12.0), list(LINES)) == {51749, 57513, 33369, 45918, 43324}


def test_the_rejudge_retries_the_keystones_only():
    assert tree_mod.Tree.mana_first_nodes(_tree(0.0), list(LINES), TYPES) == {51749, 57513, 45918}
    assert tree_mod.Tree.mana_first_nodes(_tree(12.0), list(LINES), TYPES) == {51749, 57513, 33369, 45918}
    assert tree_mod.Tree.mana_first_nodes(_tree(12.0), list(LINES)) == {45918}  # (no types: Mind over Matter lines)


# (item 2a) Energy Shield cuts while Mind over Matter is held; (item 2b) the non-keystone drawbacks
ES_LINES = ["Energy Shield does not Recharge",  # Zealot's Oath 52, Scarred Faith 49547
            "You cannot Recover Energy Shield from Regeneration",  # Scarred Faith
            "Life Recharges instead of Energy Shield",  # Eternal Youth 33404
            "10% reduced Energy Shield Recharge Rate",  # Convalescence 36623
            "20% reduced maximum Energy Shield",  # Core of the Guardian 6133
            "25% reduced Armour, Evasion and Energy Shield"]  # Cooked 56776
ES_NOT = ["Enemies you Curse cannot Recharge Energy Shield",  # Fated End
          "20% faster start of Energy Shield Recharge when not on Full Life",
          "-1 second to base Energy Shield Recharge delay",
          "Sacrificing Energy Shield does not interrupt Recharge",
          "30% increased maximum Energy Shield"]


def test_energy_shield_cuts_only_while_mind_over_matter_is_held():
    for line in ES_LINES:
        assert cost_cap_line(line, False, False, mom_held=True), line
        assert not cost_cap_line(line, False, False, mom_held=False), line
    for line in ES_NOT:
        assert not cost_cap_line(line, False, True, mom_held=True), line


ES_TREE = {52: ["Excess Life Recovery from Regeneration is applied to Energy Shield", "Energy Shield does not Recharge"],
           6133: ["20% reduced maximum Energy Shield"], 9: ["20% increased Lightning Damage"],
           43324: ["8% of Skill Mana Costs Converted to Life Costs"]}
ES_TYPES = {52: "Keystone", 6133: "Notable", 9: "Notable", 43324: "Normal"}


def _es_tree(mom):
    return SimpleNamespace(ctx=SimpleNamespace(nodes={i: {"stats": v} for i, v in ES_TREE.items()}),
                           conquered_lines=lambda: {},
                           build=SimpleNamespace(cost_cap_paid=1.0, stats={"sharedMindOverMatter": mom}))


def test_the_judge_and_the_rejudge_read_mind_over_matter_from_the_stats():
    assert tree_mod.Tree.mana_before_life(_es_tree(100), list(ES_TREE)) == {52, 6133, 43324}
    assert tree_mod.Tree.mana_before_life(_es_tree(0), list(ES_TREE)) == {43324}
    assert tree_mod.Tree.mana_first_nodes(_es_tree(100), list(ES_TREE), ES_TYPES) == {52}
    assert tree_mod.Tree.mana_first_nodes(_es_tree(100), list(ES_TREE), ES_TYPES, minor=True) == {6133, 43324}
    assert tree_mod.Tree.mana_first_nodes(_es_tree(0), list(ES_TREE), ES_TYPES, minor=True) == {43324}
    assert tree_mod.Tree.mana_first_nodes(_tree(12.0), list(LINES), TYPES, minor=True) == {43324}


def test_coins_use_the_one_rule():
    """(item 3) coins.moves_cost_cap calls tree.cost_cap_line (before: a copy of the old rule)."""
    from builder.search import coins

    plain = SimpleNamespace(cost_cap_paid=1.0, stats={})
    assert coins.moves_cost_cap("30% of Damage is taken from Mana before Life", plain)
    assert coins.moves_cost_cap("Mana Costs are Doubled", plain)
    assert coins.moves_cost_cap("10% of Skill Mana Costs Converted to Life Costs", plain)
    assert not coins.moves_cost_cap("20% increased Mana Regeneration Rate", plain)
    assert coins.moves_cost_cap("20% increased Mana Regeneration Rate", SimpleNamespace(cost_cap_paid=0.5, stats={}))
    assert not coins.moves_cost_cap("Energy Shield does not Recharge", plain)
    assert coins.moves_cost_cap("Energy Shield does not Recharge",
                                SimpleNamespace(cost_cap_paid=1.0, stats={"sharedMindOverMatter": 100}))
    assert coins.moves_cost_cap("Cannot Recover Life other than from Leech",
                                SimpleNamespace(cost_cap_paid=1.0, stats={"LifePerSecondCost": 5.0}))
    assert not coins.moves_cost_cap("20% increased Lightning Damage", None)
