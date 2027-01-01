"""(FIX5, U501) Acute Affliction's 50 % goes to effects that have a duration of one second or less, not to those that state none.
The bridge's own function on Path of Building's row, in a bare LuaJIT state: no engine."""
import types

import pytest

from builder import rules10
from builder.search import conditions, r10_gemr1

ROW = """
local block, mended = ...
bridge = { }
assert(loadstring(block, "=acute"))()
local stat = "support_swift_affliction_non_ailment_damage_over_time_+%_final_if_duration_below_1_second"
local mod = { name = "Damage", type = "MORE", { type = "StatThreshold", stat = "Duration", threshold = 1, upper = true } }
local skills = { SupportSwiftAfflictionPlayerThree = { statSets = { { statMap = { [stat] = { mod } } } } } }
if mended == "yes" then bridge.acuteAfflictionRow(skills); bridge.acuteAfflictionRow(skills) end
local function counts(duration)  -- (ModStore's own rule for a StatThreshold)
    for _, tag in ipairs(mod) do
        if (tag.upper and duration > tag.threshold) or (not tag.upper and duration < tag.threshold) then return 0 end
    end
    return 1
end
return table.concat({ counts(0), counts(0.56), counts(1), counts(3.2), #mod }, " ")
"""


@pytest.fixture(scope="module")
def counted():
    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building here")
    bridge = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    start = bridge.index("function bridge.acuteAfflictionRow(skills)")
    block = bridge[start:bridge.index("\nend\n", start) + 5]
    assert 'os.getenv("POE2_ACUTE_NO_DURATION") ~= "0"' in bridge[start:start + 1500]
    lua = LuaState(POB_DIR / "runtime")
    yield lambda mended: lua.run(ROW, "acute", block, "yes" if mended else "no")[0].decode()
    lua.close()


def test_an_effect_without_a_duration_gets_nothing(counted):
    assert counted(True) == "0 1 1 0 2"  # (none, 0.56 s, 1 s, 3.2 s; asked twice, mended once)
    assert counted(False) == "1 1 1 0 1"  # (as before: "none" passed as 0 s)


def test_the_other_reading_is_a_row(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    row = {"supportStats": {r10_gemr1.ACUTE_STAT: 50}}
    monkeypatch.setattr(conditions, "main_entry", lambda build, name, rows: rows[0])
    asked = types.SimpleNamespace(build=types.SimpleNamespace(call=lambda *a, **k: {"skills": [row]}))
    main = types.SimpleNamespace(name="Blood Field")
    (note,) = r10_gemr1.acute_affliction_for(asked, main, {"TotalDot": 2894.76})
    assert "x1.50" in note["basis"] and "4,342 instead of 2,895" in note["basis"] and "UNVERIFIED" in note["basis"]
    assert r10_gemr1.acute_affliction_for(asked, main, {"TotalDot": 2894.76, "Duration": 0.56}) == []
    assert r10_gemr1.acute_affliction_for(asked, main, {"TotalDPS": 100.0}) == []
    row["supportStats"] = {}
    assert r10_gemr1.acute_affliction_for(asked, main, {"TotalDot": 2894.76}) == []
