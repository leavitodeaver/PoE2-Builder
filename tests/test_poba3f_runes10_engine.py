"""POBA3F (1.0.0 lines 1399-1429): 1.0's augment text reaches PoB's own rune table (BRIDGE_R10.setRuneOverrides, from
items10.RUNE_TEXT_10 through PobEngine.sync_rules), so a socketed rune's parsed lines are 1.0's; 0.5 puts PoB's back."""


def _ask(engine, code):
    answer = engine.lua.run(code, "poba3f_runes")[0]
    return answer.decode() if isinstance(answer, bytes) else str(answer)


HOGHUNT = """
    local item = new("Item", "Rarity: Rare\nTest Maul\nFelled Greatclub\nSockets: S\nRune: Legacy of Hoghunt")
    local lines = { }
    for _, modLine in ipairs(item.runeModLines) do
        local crit = 0
        for _, mod in ipairs(modLine.modList or { }) do
            if mod.name == "CritChance" and mod.type == "BASE" then crit = crit + mod.value end
        end
        lines[#lines + 1] = modLine.line .. "=" .. crit
    end
    return data.itemMods.Runes["Legacy of Hoghunt"]["two hand mace"][1] .. "|" .. table.concat(lines, ";")"""


def test_hoghunt_reads_3_percent_in_pob_under_1_0(engine, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    engine.sync_rules()
    answer = _ask(engine, HOGHUNT)
    assert answer.startswith("+3% to Critical Hit Chance|"), answer
    assert "+3% to Critical Hit Chance=3" in answer, answer
    monkeypatch.setenv("POE2_RULES", "0.5")
    engine.sync_rules()
    try:
        assert _ask(engine, HOGHUNT).startswith("+5% to Critical Hit Chance|")
    finally:
        monkeypatch.delenv("POE2_RULES", raising=False)
        engine.sync_rules()
