"""POBA3F (1.0.0 lines 1399-1429): 1.0's augment text reaches PoB's own rune table (BRIDGE_R10.setRuneOverrides, from
items10.RUNE_TEXT_10 through PobEngine.sync_rules), so a socketed rune's parsed lines are 1.0's; 0.5 puts PoB's back."""
import re

from tests.test_covp1_engine import engine  # noqa: F401 (the module fixture)

# (E0: the live 1.0.1 data has the renamed rune alone; 1.0.0 line 1411)
RENAMED = {"Rune of Acrobatics": "Rune of Liberation"}


def _sync(engine):
    """PobEngine.sync_rules on the real PoB (the module fixture is a ReplayEngine; these tests run under POE2_REAL_POB=1)."""
    (engine._real() if hasattr(engine, "_real") else engine).sync_rules()


def _ask(engine, code):
    answer = engine.lua.run(code, "poba3f_runes")[0]
    return answer.decode() if isinstance(answer, bytes) else str(answer)


HOGHUNT = """
    local item = new("Item"):Item("Rarity: Rare\\nTest Maul\\nFelled Greatclub\\nSockets: S\\nRune: Legacy of Hoghunt")
    local lines = { }
    for _, modLine in ipairs(item.runeModLines) do
        local crit = 0
        for _, mod in ipairs(modLine.modList or { }) do
            if mod.name == "CritChance" and mod.type == "BASE" then crit = crit + mod.value end
        end
        lines[#lines + 1] = modLine.line .. "=" .. crit
    end
    return data.itemMods.Runes["Legacy of Hoghunt"]["two hand mace"][1] .. "|" .. table.concat(lines, ";")"""


def test_hoghunt_reads_3_percent_in_pob_under_1_0(engine, monkeypatch):  # noqa: F811
    monkeypatch.delenv("POE2_RULES", raising=False)
    _sync(engine)
    answer = _ask(engine, HOGHUNT)
    assert answer.startswith("+3% to Critical Hit Chance|"), answer
    assert "+3% to Critical Hit Chance=3" in answer, answer
    monkeypatch.setenv("POE2_RULES", "0.5")
    _sync(engine)
    try:
        assert _ask(engine, HOGHUNT).startswith("+3% to Critical Hit Chance|")  # (E0: the live data's own text; no 0.5 left)
    finally:
        monkeypatch.delenv("POE2_RULES", raising=False)
        _sync(engine)


def _lines(lines) -> list[str]:
    """Rune lines as a sorted, lower-case list, the two-threshold line split into its two."""
    out = []
    for line in lines:
        both = re.fullmatch(r"(\+\d+) to Stun and Ailment Threshold", line)
        out += [f"{both[1]} to stun threshold", f"{both[1]} to ailment threshold"] if both else [line.lower()]
    return sorted(out)


def test_every_rune_text_10_entry_is_in_pobs_table(engine, monkeypatch):  # noqa: F811
    """(E0: sameness is by line, not by order or case, and "+N to Stun Threshold" + "+N to Ailment Threshold" is the live
    data's one line "+N to Stun and Ailment Threshold": the live 1.0.1 table, which our texts no longer replace.)
    Every RUNE_TEXT_10 slot's 1.0 lines (and Bonded lines) are what PoB's data.itemMods.Runes holds under 1.0; the
    print lists which of them PoB's parser reads (a line it can't read is the tool's models' to read, or a labelled gap)."""
    from builder.search import items10

    monkeypatch.delenv("POE2_RULES", raising=False)
    _sync(engine)
    for name, slots in items10.RUNE_TEXT_10.items():
        for slot, over in slots.items():
            for field in ("lines", "bonded"):
                if field not in over:
                    continue
                code = f"""
                    local entry = data.itemMods.Runes[{RENAMED.get(name, name)!r}][{slot!r}]
                    local list = {'entry.bonded' if field == 'bonded' else 'entry'}
                    local out = {{ }}
                    for _, line in ipairs(list) do
                        local mods, extra = modLib.parseMod(line)
                        out[#out + 1] = line .. "=" .. ((mods and not extra) and "parsed" or "unparsed")
                    end
                    return table.concat(out, "|")"""
                answer = _ask(engine, code)
                print("PROBE rune", name, slot, field, answer)
                assert _lines(part.rsplit("=", 1)[0] for part in answer.split("|")) == _lines(over[field]), (name, slot, answer)
