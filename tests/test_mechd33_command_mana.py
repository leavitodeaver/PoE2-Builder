"""(MECHD33; AUDIT73 A67-95) Every Command's Mana is charged once: the minions' and Kelari's Malediction's from
item_presses' "Command: ..." keys, the djinns' from djinn_commands_model's presses (their names), and PoB's own Command
rows in the side groups left out only where item_presses charges that same Command (by skill id)."""
import re
from pathlib import Path

import pytest

from builder.search import models
from builder.search.assumptions import Assumptions, side_mana_spend

SKILLS = Path(__file__).resolve().parents[1] / "vendor/PathOfBuilding-PoE2/src/Data/Skills"


def _press_mana(item, found=()):
    class _Build:
        item_presses = item

    a = Assumptions.__new__(Assumptions)
    a.build = _Build()
    return a.press_mana(models.Skill("Spark", group=1), list(found))


def _side(rows):
    class _Build:
        def main_group(self):
            return {"index": 1}

        def groups(self):
            return [{"index": 1, "gems": [{"name": "Spark"}]}, {"index": 4, "gems": [{"name": "Other"}]}]

        def call(self, what, **kw):
            return {"rates": rows}

    granted = {models.press_uses_key(4, r["name"]): 1.0 for r in rows}
    return side_mana_spend(_Build(), {}, granted=granted, skip_ids=models.ITEM_CHARGED_COMMAND_IDS)[0]


def test_the_tables_match_pobs_own_command_costs():
    """Every Command PoB holds (its "Command: {0}" skills) that we charge: our level 1-40 costs are PoB's."""
    if not SKILLS.exists():
        pytest.skip("needs the pinned PoB checkout")
    text = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in SKILLS.glob("*.lua"))
    checked = 0
    for kind, skill_id in models.COMMAND_SKILL_IDS.items():
        m = re.search(r'skills\["%s"\] = \{(.*?)\n\}' % re.escape(skill_id), text, re.S)
        if not m:
            continue  # (not in PoB: the game-data table alone, DJINN_COMMAND_MANA's note)
        costs = [int(c) for c in re.findall(r"cost = \{ Mana = (\d+), \}", m.group(1))]
        ours = models.COMMAND_MANA.get(kind) or models.DJINN_COMMAND_MANA[kind]
        assert tuple(costs[:40]) == tuple(ours[:len(costs[:40])]), kind
        checked += 1
    assert checked == 6  # (Packleader, Corpse Beetle, Mist Raven, Mad Flight, Knife Throw, Living Bomb)


def test_minion_commands_are_charged_from_their_presses():
    spend, how = _press_mana({"Command: Skeletal Brute": (0.25, "x")})
    assert spend == pytest.approx(83 * 0.25) and "Skeletal Brute" in how
    spend, _ = _press_mana({"Command: Azmerian Wolf": (0.5, "x")})  # (the Packleader's Command, 85 at level 20)
    assert spend == pytest.approx(85 * 0.5)


def test_djinn_commands_are_charged_at_the_djinn_models_presses():
    spend, how = _press_mana({"Kelari's Brutality": (0.5, "x"), "Ruzhan's Brand": (0.2, "x"),
                              "Navira's Fracturing": (0.1, "x")})
    assert spend == pytest.approx(37 * 0.5 + 29 * 0.2 + 35 * 0.1)
    assert "Kelari's Brutality" in how
    # (MECHD34) Kelari's Judgment: Mana per minute while channelled (CostTypes 9 = PoB's ManaPerMinute), its 2 s channel
    spend, how = _press_mana({"Kelari's Judgment": (0.5, "x")})
    assert spend == pytest.approx(2371 / 60 * 2.0 * 0.5) and "Kelari's Judgment" in how
    # the djinns' level: the tree-granted skill's (taken as 20 without one)
    low, _ = _press_mana({"Kelari's Brutality": (1.0, "x")}, [models.Skill("Kelari's Brutality", group=3, level=1)])
    assert low == pytest.approx(3.0)


def test_pobs_command_rows_are_left_out_only_where_item_presses_charges_them():
    # the Commands item_presses charges: their PoB rows aren't charged again (Mist Raven's old double charge gone)
    for skill_id in ("CommandSandDjinnKnifeThrowPlayer", "CommandFireDjinnLivingBombPlayer", "CommandMistRavenPlayer",
                     "CommandPackleaderPlayer", "CommandCorpseBeetleExplodePlayer"):
        assert _side([{"index": 4, "name": "Command: X", "manaCost": 10.0, "skillId": skill_id}]) == 0.0
    # every other Command row is charged from PoB's own cost: the Water Djinn's Bubble (7 at level 1 in PoB)
    assert _side([{"index": 4, "name": "Command: Bubble", "manaCost": 7.0,
                   "skillId": "CommandWaterDjinnBubblePlayer"}]) == pytest.approx(7.0)
    # a row the bridge gave no id: charged (never left uncharged on a guess)
    assert _side([{"index": 4, "name": "Command", "manaCost": 5.0}]) == pytest.approx(5.0)


def test_kelaris_judgment_is_charged_by_the_minute_it_is_channelled():
    """(MECHD34; the manager 10 Dec 13:35 (6)) CostTypes [9] is PoB's ManaPerMinute (Flameblast's too): a press costs the
    per-minute amount / 60 x its JUDGMENT_STAGES x JUDGMENT_STAGE_SECONDS channel, by gem level."""
    per = models.DJINN_CHANNEL_MANA_PER_MINUTE["Kelari's Judgment"]
    assert len(per) == 40 and per[0] == 232 and per[19] == 2371
    seconds = models.JUDGMENT_STAGES * models.JUDGMENT_STAGE_SECONDS
    assert models.command_mana("Kelari's Judgment", 1) == pytest.approx(232 / 60 * seconds)
    assert models.command_mana("Kelari's Judgment", None) == pytest.approx(2371 / 60 * seconds)
    assert "CommandSandDjinnHandSlamPlayer" in models.ITEM_CHARGED_COMMAND_IDS  # (one charge if PoB lists it)
    flame = (Path(__file__).resolve().parents[1] / "vendor/PathOfBuilding-PoE2/src/Data/Costs.lua")
    if flame.exists():  # (PoB's row 10, 1-based: the game's 0-based 9)
        text = flame.read_text(encoding="utf-8")
        assert re.search(r"\[10\] = \{\s*Resource = \"ManaPerMinute\"", text)
