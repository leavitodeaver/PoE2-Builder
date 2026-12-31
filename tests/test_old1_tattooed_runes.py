"""(OLD1, U278 (12)) A Rune tattooed on a Martial Artist's body (Runic Meridians) is read as one in an item's socket: the ledger's
lines for it, whole lines alone. test_old1_engine.py asks the real Path of Building."""
from __future__ import annotations

import pytest

from builder import ENGINE_DIR, POB_DIR, rules10
from builder.ledger.items import tattoo_corrections

_RUN = r"""
local source, switch = ...
bridge = { }
bridge_env = function(name) return name == "POE2_TATTOO_LINES" and switch or nil end
copyTable = function(t) local c = { } for k, v in pairs(t) do c[k] = type(v) == "table" and copyTable(v) or v end return c end
local readable = { ["+80 to Stun and Ailment Threshold"] = { "StunThreshold", "AilmentThreshold" }, ["Joined per Rune"] = { "Random" },
    ["Half a line"] = { "Half", extra = " more" }, ["25% more of it"] = { "Shared" } }
modLib = {
    parseMod = function(line)
        local names, list = readable[line], { }
        for i, name in ipairs(names or { }) do list[i] = { name = name, value = 25 } end
        return names and list, names and names.extra
    end,
    setSource = function(mod, from) mod.source = from return mod end,
}
assert(loadstring(source, "=tattoo"))()
local none = { name = "None", lines = { "None" }, mods = { } }
local shared = { name = "Stone Rune", lines = { "+80 to Stun and Ailment Threshold", "Bonded: Half a line" }, mods = { "old" } }
local list = { none, shared, { name = "Emergent Possibility", lines = { "First per", "Rune" }, mods = { } },
    { name = "Other", lines = { "Half a line" }, mods = { "old" } }, { name = "Courage", lines = { "while low" }, mods = { "old" } } }
build = { itemsTab = { runeSlots = { ["Gloves Rune #1"] = { list = list }, ["Boots Rune #1"] = { list = { none, shared } } } } }
local read = bridge.tattooRunes({ { line = "First per", lines = { "Joined per Rune" } }, { line = "Rune", lines = { } },
    { line = "while low", lines = { "LedgerShare:RunicWardLow 25% more of it" } } })
local again = bridge.tattooRunes({ })
local out = { read .. " " .. again }
for _, rune in ipairs(list) do
    local names = { }
    for _, mod in ipairs(rune.mods) do
        names[#names + 1] = type(mod) == "string" and mod or (mod.name .. "=" .. mod.value .. "@" .. mod.source .. (mod[1] and mod[1].var or ""))
    end
    out[#out + 1] = rune.name .. ": " .. table.concat(names, " + ") .. "|" .. table.concat(rune.ledgerShares or { }, ",")
end
return table.concat(out, "\n")
"""


def runes(switch: str) -> list[str]:
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building runtime")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")

    def part(start: str, end: str) -> str:
        return text[text.index(start):text.index(end, text.index(start))]

    source = part("local function ledgerShareMods(", "\n-- (OLD1, U277") + "\n" + part("function bridge.tattooRunes(", "\n-- A granted skill")
    lua = LuaState(POB_DIR / "runtime")
    try:
        return lua.run(_RUN, "=test", source, switch)[0].decode().split("\n")
    finally:
        lua.close()


def test_a_tattooed_rune_has_the_modifiers_of_a_socketed_one():
    assert runes("1") == ["4 0", "None: |",
                          "Stone Rune: StunThreshold=25@Rune:Stone Rune + AilmentThreshold=25@Rune:Stone Rune|",
                          "Emergent Possibility: Random=25@Rune:Emergent Possibility|",
                          "Other: |",  # (a line that is read in part counts nothing, as on an item)
                          "Courage: Shared=0.25@Rune:CourageLedgerShareRunicWardLow|RunicWardLow"]


def test_the_switch():
    assert runes("0")[0] == "0 0" and runes("0")[2] == "Stone Rune: old|"


def test_the_ledgers_lines_for_tattooed_runes():
    if not rules10.on():
        pytest.skip("the live game's runes")
    found = {c["line"]: c["lines"] for c in tattoo_corrections()}
    if not found:
        pytest.skip("no data dump here")
    assert found["Minions take 10% of Physical Damage as Lightning Damage"] == [
        "Minions have 10% of Physical Damage taken as Lightning Damage"]
    joined = "Gain 1% of Damage as Extra Damage of a random Element per"
    assert found[joined] == [joined + " Rune Socketed in Equipped Items"] and found["Rune Socketed in Equipped Items"] == []
    assert not any("this Weapon" in line for line in found)  # (a weapon takes no tattoo)


def test_our_models_read_a_tattooed_runes_lines():
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    lines = text[text.index("function bridge.sourceLines("):]
    lines = lines[:lines.index("\nend\n")]
    assert 'add("tattoo:" .. slotName, line)' in lines and '"SocketRunesOnCharacter"' in lines
