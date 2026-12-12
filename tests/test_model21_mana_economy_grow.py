"""R10 MODEL21 (AUDIT89 A67-187): grow judges resolved not only the "taken from Mana before Life" passives (BLOCK178)
but every passive that moves the Mana economy the cost cap reads: a worse one always, a better one while the cap binds
(build.cost_cap_paid under 1). Pure."""
from __future__ import annotations

from types import SimpleNamespace

from builder.search import tree as tree_mod


LINES = {1: ["10% of Damage is taken from Mana before Life"],
         2: ["20% increased Mana Regeneration Rate"],
         3: ["10% increased Mana Cost of Skills"],
         4: ["30% less Mana Recovery Rate"],
         5: ["+20 to maximum Mana"],
         6: ["-15 to maximum Mana"],
         7: ["Skills Cost 8% less Mana"],
         8: ["20% increased Fire Damage"],
         9: ["4% of Damage Leeched as Mana"],
         10: ["15% increased Mana Cost [Efficiency]"],
         11: ["10% reduced Mana Cost Efficiency of Skills"]}


def _tree(paid):
    return SimpleNamespace(ctx=SimpleNamespace(nodes={i: {"stats": v} for i, v in LINES.items()}),
                           conquered_lines=lambda: {}, build=SimpleNamespace(cost_cap_paid=paid))


def test_worse_lines_always_better_ones_only_while_the_cap_binds():
    ids = list(LINES)
    assert tree_mod.Tree.mana_before_life(_tree(1.0), ids) == {1, 3, 4, 6, 11}
    assert tree_mod.Tree.mana_before_life(_tree(0.6), ids) == {1, 2, 3, 4, 5, 6, 7, 9, 10, 11}
    assert tree_mod.Tree.mana_before_life(_tree(None), ids) == {1, 3, 4, 6, 11}


def test_the_switch_turns_it_off(monkeypatch):
    monkeypatch.setattr(tree_mod, "MANA_ECONOMY_JUDGED", False)
    assert tree_mod.Tree.mana_before_life(_tree(0.6), list(LINES)) == {1}


def test_a_cap_of_exactly_zero_binds():
    """(R10 MODEL22, AUDIT90 A67-213) a main held at x0 (cost_cap_paid 0.0) read as not binding ('0.0 or 1.0')."""
    assert tree_mod.Tree.mana_before_life(_tree(0.0), list(LINES)) == {1, 2, 3, 4, 5, 6, 7, 9, 10, 11}


def test_cost_lines_that_name_no_mana_are_judged_too():
    """(R10 MODEL22, AUDIT90 A67-214) the 1.0 tree's cost lines without the word Mana."""
    lines = {21: ["12% increased Cost [Efficiency] of [Attack|Attacks]"],
             22: ["8% increased Life Cost of Skills"],
             23: ["[Storm|Storm] and [Plant|Plant] [Spell|Spells]:\n• deal 20% more damage\n• cost 10% less"],
             24: ["Skills have +2 to [Rage] cost"],
             25: ["10% increased [Reservation] [Efficiency] of [Herald] Skills"],
             26: ["15% increased [Spell] Damage with [Spell|Spells] that cost Life"]}

    def tree(paid):
        return SimpleNamespace(ctx=SimpleNamespace(nodes={i: {"stats": v} for i, v in lines.items()}),
                               conquered_lines=lambda: {}, build=SimpleNamespace(cost_cap_paid=paid))

    assert tree_mod.Tree.mana_before_life(tree(1.0), list(lines)) == {22}  # (worse: always; 23's "cost 10% less" is a cut)
    assert tree_mod.Tree.mana_before_life(tree(0.5), list(lines)) == {21, 22, 23}
