"""The campaign's and the Expedition's permanent rewards in the code the user copies into their own Path of Building
(MECHR60, FRESH_AUDIT B7).

PoB v0.27.0 (20 Dec 2026) took the quest rewards out of its Configuration tab: "Quest nodes can now be found on the tree
instead of the Config tab" (its CHANGELOG, #2970). Its 1.0 tree has 19 of them, each free to allocate and linked to
nothing: the 9 fixed campaign rewards, the 7 choices, and the three endgame Boons the builder counts and the pinned PoB
has nowhere (engine/bridge.lua BRIDGE_R10.ENDGAME_BOONS). A code with the old Configuration boxes alone shows none of
them there. So the user's code names the build's rewards as nodes too:

- PoB v0.27.0 and later: read from the nodes; the old boxes are gone, so nothing counts twice (checked: v0.27.0's
  ConfigOptions.lua, ConfigTab.lua and PassiveSpec.lua: ImportFromNodeList allocates the ids a code lists, and
  BuildAllDependsAndPaths keeps a node that is free to allocate).
- PoB before it: the boxes, as before. Its 1.0 tree has no such node and it puts an id it doesn't know aside, so nothing
  is counted twice there either, and the three Boons stay missing, as before (checked: v0.25.0's and v0.26.0's
  TreeData/1_0/tree.lua hold no quest-reward node and no Boon, their ConfigOptions.lua makes the boxes; v0.24.0 has no
  1.0 tree; the pinned PoB's PassiveSpec.lua ImportFromNodeList).

The tool's own code (result["code"]) is not changed.
"""
from __future__ import annotations

import re
from typing import Any

# Node ids and effect ids: the 1.0 game's quest-reward passives (PassiveSkills QuestFlagRewardPassive*), as v0.27.0's
# TreeData/1_0/tree.json has them. Keyed by PoB 0.5's name for the reward (Data/QuestRewards.lua Info); matched by their
# stats, the same in both (tests/test_mechr60_quest_rewards.py checks every one against the pinned PoB's own list).
FIXED = {
    "Beira": 34570,  # Head of the Winter Wolf
    "King In The Mists": 46213,  # Gembloom Skull
    "Candlemass": 17386,  # Candlemass' Essence
    "Sisters of Garukhan Shrine": 49308,
    "Ignagduk": 14354,  # Gemrot Skull
    "Blackjaw": 49123,  # The Flame Core
    "Silent Hall": 9654,  # Eye of Hinekora
    "Molten Shrine": 48343,  # Mysterious Vial
    "Lythara": 55625,  # Gemcrust Skull
}
BOONS = {"Vorana's Boon": 44745, "Uhtred's Boon": 7753, "Medved's Boon": 57906}
CHOICES = {  # name: (node, ((a phrase of the option's text, its effect id), ...))
    "Medallion": (22820, (("Charm Charges", 59392), ("Charm Effect Duration", 53229))),
    "Venom Draught": (52660, (("Stun Threshold", 51539), ("Ailment Threshold", 1322), ("Mana Regeneration", 23584))),
    "Tribal Medicine": (61963, (("Deflection Rating", 28333), ("Armour, Evasion and Energy Shield", 53541))),
    "Tawhoa's Test": (30762, (("Dexterity", 27836), ("Lightning Resistance", 24890))),
    "Tasalio's Test": (61559, (("Intelligence", 29191), ("Cold Resistance", 37405))),
    "Ngamahu's Test": (7855, (("Strength", 28411), ("Fire Resistance", 47471))),
    "Goddess of Justice": (64768, (("Life Recovery", 37114), ("Mana Recovery", 57480))),
}
NODES = frozenset({*FIXED.values(), *BOONS.values(), *(node for node, _ in CHOICES.values())})
TREE = "1_0"  # the tree version that has these nodes
_SPEC = re.compile(r"(<Spec\s[^>]*>)(.*?)(</Spec>)", re.S)
_NODES = re.compile(r'(\snodes=")([^"]*)(")')


def picks(options: dict, config: dict) -> tuple[list[int], dict[int, int]]:
    """(the reward nodes the build has, {choice node: the effect taken}) from bridge.questOptions' answer and the
    Configuration tab's inputs. A reward its character's level hasn't reached, a box left unticked, a choice left at
    None and a reward with no node (the Seven Pillars, gone in 1.0) give nothing."""
    nodes: list[int] = []
    taken: dict[int, int] = {}
    for reward in options.get("fixed") or []:
        name = re.search(r"\(([^()]*)\)\s*$", reward.get("label") or "")
        node = FIXED.get(name.group(1)) if name else None
        if node and reward.get("ticked") and reward.get("reached", True):
            nodes.append(node)
    for quest in options.get("quests") or []:
        node, effects = CHOICES.get(quest.get("info") or "", (None, ()))
        text = config.get(quest.get("var")) or "None"
        effect = next((e for phrase, e in effects if phrase in str(text)), None)
        if node and effect and quest.get("reached", True):
            nodes.append(node)
            taken[node] = effect
    nodes += [BOONS[b["name"]] for b in options.get("boons") or [] if b.get("name") in BOONS]
    return nodes, taken


def for_user(build: Any, xml: str) -> str:
    """The build XML with the rewards the build has now as nodes too (with_rewards): what the user's code is made from."""
    if f'treeVersion="{TREE}"' not in xml:
        return xml
    return with_rewards(xml, *picks(build.call("questOptions"), build.call("getConfig")["input"]))


def with_rewards(xml: str, nodes: list[int], taken: dict[int, int]) -> str:
    """The build XML with the rewards in every 1.0 Spec: `nodes` in its node list and each choice as current PoB saves
    one, <Overrides><VariantOverride effectId nodeId/>. A Spec on another tree, and a node or choice already there, are
    left as they are."""
    def one(match: re.Match) -> str:
        head, body, tail = match.groups()
        listed = _NODES.search(head)
        if f'treeVersion="{TREE}"' not in head or not listed:
            return match.group(0)
        have = re.findall(r"\d+", listed.group(2))
        added = [str(n) for n in nodes if str(n) not in have]
        joined = ",".join([listed.group(2)] * bool(listed.group(2)) + added)
        head = head[:listed.start(2)] + joined + head[listed.end(2):]
        lines = [f'<VariantOverride effectId="{effect}" nodeId="{node}"/>' for node, effect in taken.items()
                 if not re.search(rf'<VariantOverride\b[^>]*\bnodeId="{node}"', body)]
        if lines:
            text = "\n".join(lines)
            if "<Overrides>" in body:
                body = body.replace("<Overrides>", "<Overrides>\n" + text, 1)
            elif re.search(r"<Overrides\s*/>", body):
                body = re.sub(r"<Overrides\s*/>", lambda _: f"<Overrides>\n{text}\n</Overrides>", body, count=1)
            else:
                body += f"<Overrides>\n{text}\n</Overrides>\n"
        return head + body + tail

    return _SPEC.sub(one, xml) if nodes or taken else xml
