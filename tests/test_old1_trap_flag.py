"""(OLD1, U278 (4); E3's finding 4) A trap weapon's mark goes through Path of Building's own flag arithmetic whole: a trap is a
Two Handed Ranged weapon and matches no line "with One Handed Weapons" or "with Melee Weapons"."""
from __future__ import annotations

import pytest

from builder import POB_DIR
from builder.preview.traps import TRAP_FLAG_BIT

_RUN = """
local source, trap = ...
HIGH_MASK_53 = 0x1FFFFF
assert(loadstring(source, "=Global"))()
trap = tonumber(trap)
local out = { }
for name, flag in pairs(ModFlag) do
    if flag == trap or (name ~= "WeaponMask" and name ~= "SourceMask" and AND64(flag, trap) ~= 0) then out[#out + 1] = "taken by " .. name end
end
local weapon = OR64(trap, ModFlag.WeaponRanged, ModFlag.Weapon2H)          -- as CalcActiveSkill joins a weapon's flags
local cfg = OR64(ModFlag.Attack, ModFlag.Hit, ModFlag.Projectile, weapon)
for _, name in ipairs({ "Attack", "Hit", "Projectile", "WeaponRanged", "Weapon2H", "Weapon1H", "WeaponMelee", "Bow", "Talisman" }) do
    if AND64(cfg, ModFlag[name]) == ModFlag[name] then out[#out + 1] = name end
end
if AND64(cfg, trap) == trap then out[#out + 1] = "Trap" end
return table.concat(out, " ")
"""


def marks(bit: int) -> str:
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building runtime")
    source = (POB_DIR / "src" / "Data" / "Global.lua").read_text(encoding="utf-8")
    source = source[source.index("local bit_band, bit_bor"):source.index("KeywordFlag = { }")]
    lua = LuaState(POB_DIR / "runtime")
    try:
        return lua.run(_RUN, "=test", source, str(bit))[0].decode()
    finally:
        lua.close()


def test_a_trap_is_a_two_handed_ranged_weapon():
    assert marks(TRAP_FLAG_BIT) == "Attack Hit Projectile WeaponRanged Weapon2H Trap"


def test_the_old_bit_broke_the_upper_half():
    got = marks(0x80000000).split()
    assert "Weapon1H" in got or "WeaponMelee" in got or "WeaponRanged" not in got
    print(got)
