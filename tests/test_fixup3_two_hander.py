"""(FIXUP3; ITEMS20's find, an OVERCOUNT in delivered builds) a two-hander's off hand: the bridge sets aside an off hand
PoB's own slot rule refuses (real PoB POE2T30327 before: Oak Greathammer + Braced Tower Shield kept Armour 550 / Block 50;
POE2T30328 after: 0 / 0, the shield restored with the one-hander), and state.Build keeps its list in step. Pure: no PoB."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from builder.search.state import OFFHAND_SLOTS, Build

BRIDGE = Path(__file__).resolve().parents[1] / "engine" / "bridge.lua"


def test_the_bridge_applies_pobs_slot_rule_on_every_equip():
    text = BRIDGE.read_text(encoding="utf-8")
    rule = text[text.index("function bridge.offhandRule(args)"):]
    rule = rule[:rule.index("\nend")]
    assert "IsItemValidForSlot(item, name, tab.activeItemSet)" in rule
    assert '["Weapon 1"] = "Weapon 2", ["Weapon 1 Swap"] = "Weapon 2 Swap"' in rule
    equip = text[text.index("function bridge.equip(args)"):]
    equip = equip[:equip.index("\nend")]
    assert "local paired = bridge.offhandRule(args)" in equip
    assert equip.count("return pairedReply(") == 2  # (the recalc=false return and the normal one)
    assert "paired.undo[i]()" in equip  # (a failed recalculation puts the off hand back too)


def _build():
    b = Build.__new__(Build)
    b.equipped = {"Weapon 1": "one-hander", "Weapon 2": "shield"}
    return b


def test_a_cleared_off_hand_leaves_the_list_and_comes_back():
    b = _build()
    b.equipped["Weapon 1"] = "two-hander"
    b.offhand_follow("Weapon 1", {"cleared": {"Weapon 2": "raw"}})
    assert b.equipped == {"Weapon 1": "two-hander"} and b.offhand_set_aside == {"Weapon 2": "shield"}
    b.equipped["Weapon 1"] = "one-hander"
    b.offhand_follow("Weapon 1", {"restored": {"Weapon 2": "raw"}})
    assert b.equipped == {"Weapon 1": "one-hander", "Weapon 2": "shield"} and b.offhand_set_aside == {}


def test_an_off_hand_refused_under_a_two_hander_is_not_held():
    b = _build()
    b.equipped = {"Weapon 1": "two-hander", "Weapon 2": "new shield"}  # (Build.equip set it before the reply)
    b.offhand_follow("Weapon 2", {"cleared": {"Weapon 2": "raw"}})
    assert "Weapon 2" not in b.equipped and b.offhand_set_aside == {"Weapon 2": "new shield"}


def test_an_explicit_off_hand_equip_replaces_what_was_set_aside():
    b = _build()
    b.offhand_set_aside = {"Weapon 2": "old shield"}
    b.offhand_follow("Weapon 2", {})
    assert b.offhand_set_aside == {} and set(OFFHAND_SLOTS) == {"Weapon 2", "Weapon 2 Swap"}


def test_equip_follows_the_reply(monkeypatch):
    b = _build()
    b.objective = SimpleNamespace(fields=[])
    monkeypatch.setattr(b, "call", lambda method, **kw: {"stats": {}, "cleared": {"Weapon 2": "raw"}}, raising=False)
    monkeypatch.setattr(b, "_committed", lambda result: 1.0, raising=False)
    b.equip("Weapon 1", SimpleNamespace(raw="two-hander raw"))
    assert "Weapon 2" not in b.equipped and b.offhand_set_aside["Weapon 2"] == "shield"
