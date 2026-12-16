"""(FIXUP4; AUDIT99 HOLD A67-384 and A67-385 on FIXUP3's 1d1dfa204) the set-aside off hand.

A67-384 (an OVERCOUNT): bridge.offhandStash outlived newBuild / loadXml, and PoB's item ids restart on a load, so the
restore's SetSelItemId(back.id) could equip ANOTHER item of the loaded build into Weapon 2 (counted twice). Now the stash
starts empty on both, a restore needs the very item still in this build's list, and state.Build forgets its own list.
A67-385 (an UNDERCOUNT edge): the slot rule reads the last calculation's flags, so an equip that brings Giant's Blood (a
unique glove, a node) couldn't restore; the bridge looks again after the recalculation (bridge.offhandRestore).
Pure: the bridge's source, and state.Build with a stand-in engine."""

from __future__ import annotations

from pathlib import Path

from builder.search.state import Build

BRIDGE = Path(__file__).resolve().parents[1] / "engine" / "bridge.lua"


def _body(text: str, head: str) -> str:
    body = text[text.index(head):]
    return body[:body.index("\nend")]


def test_the_stash_starts_empty_on_every_new_or_loaded_build():
    text = BRIDGE.read_text(encoding="utf-8")
    for head in ("function bridge.newBuild()", "function bridge.loadXml(args)"):
        assert "bridge.offhandStash = { }" in _body(text, head)


def test_a_restore_needs_the_very_item_in_this_builds_list():
    text = BRIDGE.read_text(encoding="utf-8")
    assert "tab.items[stash[name].id] == stash[name]" in _body(text, "function bridge.offhandRule(args)")
    assert "tab.items[back.id] == back" in _body(text, "function bridge.offhandRestore()")


def test_the_equip_looks_again_after_the_recalculation():
    text = BRIDGE.read_text(encoding="utf-8")
    equip = text[text.index("function bridge.equip(args)"):]
    equip = equip[:equip.index("\nfunction ")]
    first = equip.index("local ok, err = pcall(recalc)")
    again = equip.index("local again = bridge.offhandRestore()")
    assert first < again < equip.index("paired.undo[i]()")
    assert equip.count("ok, err = pcall(recalc)") == 2


class _Engine:
    def call(self, method, **kwargs):
        return {"ok": method}


def test_build_forgets_its_set_aside_list_on_a_load():
    for method in ("newBuild", "loadXml"):
        b = Build.__new__(Build)
        b.engine = _Engine()
        b._stonefist = None
        b.virtual_ascendancy = None
        b.offhand_set_aside = {"Weapon 2": "old shield"}
        b._dispatch = lambda m, kw: {"ok": m}
        b._has_stonefist = lambda: False
        b.call(method, xml="<x/>") if method == "loadXml" else b.call(method)
        assert b.offhand_set_aside == {}
