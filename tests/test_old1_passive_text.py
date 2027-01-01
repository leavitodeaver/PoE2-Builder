"""(OLD1, U301; AUDIT114's A67-690) A Time-Lost jewel's "increased Effect of Notable Passive Skills in Radius" (and the Titan's
Hulking Form) scales the number that is the stat's own value, not the first one of the text. Runs the bridge's own functions
and Path of Building's own table in plain Lua, without Path of Building."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

_RUN = """
local source, folder, asked = ...
bridge = { }
round = function(value, places)
    if places then return math.floor(value * 10 ^ places + 0.5) / 10 ^ places end
    return math.floor(value + 0.5)
end
data = { modScalability = assert(loadfile(folder .. "/Data/ModScalability.lua"))() }
assert(loadstring(source, "=passiveText"))()
local function node(inc)
    return { type = "Notable", finalModList = { { name = "JewelNotablePassiveSkillEffect", value = inc } } }
end
local scaled, out = bridge.passiveText({ allocNodes = { } }), { }
for line in asked:gmatch("[^\\n]+") do
    out[#out + 1] = scaled(node(50), line)
end
if asked:find("^count") then
    out = { }
    for line in asked:gmatch("[^\\n]+") do
        out[#out + 1] = data.modScalability and bridge.scalablePlaces(line) and "known" or "unknown"
    end
end
return table.concat(out, "\\n")
"""


def live_table() -> Path | None:
    """The folder whose Data/ModScalability.lua is the live game's (data/pob-data-1_0, the folder current.txt names)."""
    from builder.data import DATA_ROOT

    folders = [f for f in (DATA_ROOT / "pob-data-1_0").glob("game-*") if (f / "Data" / "ModScalability.lua").exists()]
    return max(folders, key=lambda f: int(f.name.split("-")[1])) if folders else None


def ask(lines):
    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building runtime")
    text = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    source = text[text.index("function bridge.scalablePlaces("):text.index("-- Text of everything the build draws modifiers from")]
    lua = LuaState(POB_DIR / "runtime")
    try:
        folder = live_table() or pytest.skip("no 1.0 data on this PC")
        return lua.run(_RUN, "=test", source, folder.as_posix(), "\n".join(lines))[0].decode("utf-8").split("\n")
    finally:
        lua.close()


# (the game's stat of each, PassiveSkills 27643583: physical_damage_+%_per_10_rage = 12; gain_%_of_total_life_recovery_as_guard_for_
# 4_seconds_on_life_flask_use = 8; molten_fissures_aftershock_every_4_seconds = 1; enemies_in_2m_of_your_shades_are_haunted = 1;
# remove_x_curses_after_channelling_for_2_seconds = 1; skill_consume_bones_buff_to_gain_critical_strike_chance_+% = 30)
@pytest.mark.parametrize("line, half_more", [
    ("Every 10 Rage also grants 12% increased Physical Damage", "Every 10 Rage also grants 18% increased Physical Damage"),
    ("Life Flasks applied to you grant Guard for 4 seconds equal to 8% of the Life Recovery they apply",
     "Life Flasks applied to you grant Guard for 4 seconds equal to 12% of the Life Recovery they apply"),
    ("Your Molten Fissures Aftershock every 4 seconds", "Your Molten Fissures Aftershock every 4 seconds"),
    ("Enemies within 2 metres of your Shades are Haunted", "Enemies within 2 metres of your Shades are Haunted"),
    # the time or the distance IS the stat's value here (enemies_are_maimed_for_x_seconds_after_becoming_unpinned = 4)
    ("Enemies are Maimed for 4 seconds after becoming Unpinned", "Enemies are Maimed for 6 seconds after becoming Unpinned"),
    ("•Slams have 25% chance to cause an additional Aftershock", "•Slams have 25% chance to cause an additional Aftershock"),
    ("+1 to Maximum Energy Shield per 12 Item Evasion on Equipped Body Armour",
     "+1 to Maximum Energy Shield per 12 Item Evasion on Equipped Body Armour"),
    ("20% increased Impale Magnitude per Necrotic Poison on target, up to a maximum of 40%",
     "30% increased Impale Magnitude per Necrotic Poison on target, up to a maximum of 60%"),
    ("2% increased Attack Speed per 20 Dexterity, up to a maximum of 12%",
     "3% increased Attack Speed per 20 Dexterity, up to a maximum of 12%"),
    ("Gain 5 Rage when Hit by an Enemy", "Gain 7 Rage when Hit by an Enemy"),
    ("10% increased Damage", "15% increased Damage"),
    ("+10 to Strength", "+15 to Strength"),
    ("Adds 2 to 8 Lightning damage to Attacks", "Adds 3 to 12 Lightning damage to Attacks"),
    ("20% increased words that no table holds for 4 seconds", "30% increased words that no table holds for 4 seconds"),
    ("used a Mana Flask in the past 8 seconds", "used a Mana Flask in the past 8 seconds"),
])
def test_the_stats_own_value_grows(line, half_more):
    assert ask([line]) == [half_more]


def test_nearly_every_line_of_the_live_trees_passives_is_in_the_table():
    """So the old reading (the first number) is left to a handful, and none of those starts with a fixed number."""
    folder = os.environ.get("POE2_TREE10_DIR") or ""
    tree = Path(folder) / "tree.json"
    if not folder or not tree.exists():
        pytest.skip("no live tree on this PC")
    nodes = json.loads(tree.read_text(encoding="utf-8"))["nodes"]
    lines = sorted({row for node in (nodes.values() if isinstance(nodes, dict) else nodes)
                    if not (node.get("ascendancyName") or node.get("isKeystone") or node.get("isJewelSocket"))
                    for stat in node.get("stats") or [] for row in stat.split("\n") if any(c.isdigit() for c in row)})
    answers = ask(["count", *lines])[1:]
    unknown = [line for line, answer in zip(lines, answers) if answer == "unknown"]
    print(len(lines), "lines,", len(unknown), "not in the table:", unknown)
    assert len(lines) > 1500 and len(unknown) < len(lines) / 10
