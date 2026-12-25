"""FIXUP8 (MECHR18's find via the manager 17 Dec 05:51, an UNDERCOUNT): the 1.0 keystone Arcane Archery ("You can equip a
Wand while wielding a Bow" / "50% less bonuses gained from Equipped Wand") had no setup: game_rules.yaml's off-hand rows
held only Focus / Sceptre / Giant's Blood pairs, so no search could hold a Wand beside a Bow. Now a 1.0 rules row offers it
to every Bow skill (the keystone required), and the bridge lets PoB hold the Wand there and reads its mods at x0.5
(bridge.installArcaneArchery / arcaneArcheryWand; their proof is the real-PoB probe in the FIXUP8 report)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from builder.data.prices import PriceFeed
from builder.data.rules import rules
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.skeletons import enumerate_skeletons

ROOT = Path(__file__).resolve().parents[1]
PAIR = {"main_hand": "Bow", "off_hand": "Wand", "passive": "Arcane Archery"}


def has_pair(found) -> bool:
    return any(all(r.get(k) == v for k, v in PAIR.items()) for r in found.passive_exceptions)


def test_the_1_0_rules_hold_the_bow_and_wand_pair(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    found = rules()
    assert has_pair(found)
    row = next(r for r in found.passive_exceptions if r.get("passive") == "Arcane Archery")
    assert not row.get("named_only")  # (open, as Instruments of Power's row: the search's score chooses)
    assert row.get("lazy")  # (FIXUP9: built after the first probe round unless the request names it)


def test_0_5_rules_have_no_such_pair(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    from builder.data import rules as rules_mod
    monkeypatch.setattr(rules_mod, "_preview", False, raising=False)
    assert not has_pair(rules())


def context(**request) -> Context:
    return Context(make_payload(BuildRequest(name="t", level=90, **request), PriceFeed().table(None, refresh=False)))


def bow_pairs(ctx: Context, skill: str) -> set[tuple[str, str, str | None]]:
    # (FIXUP9: the lazy row opened, as lazy_twins opens it, so the request's choice and bans are what these tests judge)
    return {(s.weapon, s.offhand, s.requires_passive) for s in enumerate_skeletons(ctx, [skill], lazy=True)[0]
            if s.weapon == "Bow"}


@pytest.fixture
def rules_1_0(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)


@pytest.fixture
def tree_1_0(rules_1_0, monkeypatch):
    """The live tool's tree (PoE2 Builder.bat: POE2_TREE=1.0) holds the keystone; the search's name set stands in for it."""
    from builder.search import skeletons

    real = skeletons.passive_names
    monkeypatch.setattr(skeletons, "passive_names", lambda ctx: real(ctx) | {"Arcane Archery"})


def test_a_bow_skill_gets_a_wand_setup_with_the_keystone(tree_1_0):
    # (FIXUP9: the row is lazy: the open search builds it through lazy_twins, enumerate_skeletons(lazy=True))
    ctx = context(main_skill="Lightning Arrow")
    pairs = {(s.weapon, s.offhand, s.requires_passive) for s in enumerate_skeletons(ctx, ["Lightning Arrow"], lazy=True)[0]
             if s.weapon == "Bow"}
    assert ("Bow", "Wand", "Arcane Archery") in pairs
    assert ("Bow", "Quiver", None) in pairs  # (the Quiver setup stays)


def test_a_spell_gets_the_pair_when_the_request_requires_the_keystone(tree_1_0, monkeypatch):
    """(MISSING10 U119) A Spell needs no weapon: the open search looks at caster weapons, and with Arcane Archery required it
    holds a Bow and a Wand too (before: the keystone taken, nothing to use it with)."""
    pair = ("Bow", "Wand", "Arcane Archery")
    ctx = context(main_skill="Spark")
    assert pair not in bow_pairs(ctx, "Spark")
    monkeypatch.setattr(ctx.compiled.request.require, "passives", ["Arcane Archery"])
    assert pair in bow_pairs(ctx, "Spark")
    monkeypatch.setattr(ctx.request, "weapon_type", "Staff")  # (a request that names its weapon keeps it)
    assert pair not in bow_pairs(ctx, "Spark")


def test_no_wand_setup_on_a_tree_without_the_keystone(rules_1_0):
    from builder.search import skeletons

    ctx = context(main_skill="Lightning Arrow")
    if "Arcane Archery" in skeletons.passive_names(ctx):
        pytest.skip("this process plans on the 1.0 tree")
    assert ("Bow", "Wand", "Arcane Archery") not in bow_pairs(ctx, "Lightning Arrow")
    assert ("Bow", "Quiver", None) in bow_pairs(ctx, "Lightning Arrow")


@pytest.mark.skipif(not (ROOT.parent.parent.parent / "data" / "pob-tree-1_0" / "tree.json").is_file()
                    and not (ROOT / "data" / "pob-tree-1_0" / "tree.json").is_file(), reason="no PoB 1_0 tree dump")
def test_the_1_0_tree_holds_the_keystone_with_both_lines():
    import json

    path = next(p for p in (ROOT / "data" / "pob-tree-1_0" / "tree.json",
                            ROOT.parent.parent.parent / "data" / "pob-tree-1_0" / "tree.json") if p.is_file())
    node = json.loads(path.read_text(encoding="utf-8"))["nodes"]["55208"]
    assert node["name"] == "Arcane Archery" and node.get("isKeystone")
    text = " ".join(node["stats"])
    assert "You can equip a Wand while wielding a Bow" in text and "50% less bonuses gained from Equipped Wand" in text


def test_the_requests_off_hand_choice_and_bans_hold(tree_1_0):
    assert ("Bow", "Wand", "Arcane Archery") not in bow_pairs(
        context(main_skill="Lightning Arrow", offhand="quiver"), "Lightning Arrow")
    assert ("Bow", "Wand", "Arcane Archery") not in bow_pairs(
        context(main_skill="Lightning Arrow", forbid={"item_classes": ["Wand"]}), "Lightning Arrow")


def test_a_banned_keystone_gives_no_wand_setup(rules_1_0):
    """On the real 1.0 tree only (POE2_TREE=1.0): a request's ban names a passive its tree knows (on PoB's 0_5 tree the
    name is unknown, and the pair isn't offered there at all)."""
    from builder.search import skeletons

    ctx = context(main_skill="Lightning Arrow", forbid={"passives": ["Arcane Archery"]})
    if "Arcane Archery" not in skeletons.passive_names(ctx):
        pytest.skip("this process plans on PoB's 0_5 tree (run with POE2_TREE=1.0)")
    assert ("Bow", "Wand", "Arcane Archery") not in bow_pairs(ctx, "Lightning Arrow")


def test_the_bridge_wires_the_slot_rule_and_the_half_bonuses():
    lua = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert "bridge.installArcaneArchery()" in lua
    assert re.search(r"local wandUndo = .*bridge\.arcaneArcheryWand\(override\)", lua)
    assert "scaled:ScaleAddMod(mod, 0.5)" in lua
    # no new top-level local (the 200-local limit): the helpers are bridge.* fields
    assert not re.search(r"^local\s+(function\s+)?\w*[Aa]rcane", lua, re.M)
