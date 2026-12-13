"""(META2, the manager 13 Dec 17:47) engine/bridge.lua's main chunk is near LuaJIT's 200-local limit (LUAI_MAXVARS):
a lane adding one more top-level `local` makes the whole bridge fail to load ("main function has more than 200 local
variables"), every real-PoB test errors at setup, and it is found only on the queue or in a train. It has bitten MAP2,
TRAIN180A and META2 (POE2T24442).

This pure test measures the PEAK number of locals the main chunk holds at once, exactly as LuaJIT counts them:
top-level locals plus those open inside a top-level block (`do`, `if`, `for` at the chunk's level) at the busiest
point, which no line count sees (META2's line count said 193 where LuaJIT hit 201). It compiles the bridge (loadstring
only: nothing runs, no PoB loads) with N spare `local`s put in front, and finds the largest N that still compiles: the
headroom. Peak = 200 - headroom. It fails above 195 (headroom under 5), naming the peak, so a lane sees it before a
train. Fix: turn a new top-level `local function f` into `function bridge.f` (or a field of an existing table), or
move locals inside the function that uses them.

Train builders: re-run this after each merge (two lanes can each stay under the limit and still go over it merged)."""
from __future__ import annotations

import pytest

LIMIT = 200  # LuaJIT's LUAI_MAXVARS
MAX_PEAK = 195  # (the manager's bar: a margin of 5 for the next lanes)

_PROBE = """
local src = ...
local function compiles(n)
    local pad = { }
    for i = 1, n do
        pad[i] = "local __locals_pad_" .. i .. "\\n"
    end
    local f = loadstring(table.concat(pad) .. src, "=bridge.lua")
    return f ~= nil
end
if not compiles(0) then
    local _, err = loadstring(src, "=bridge.lua")
    return "error", tostring(err)
end
local lo, hi = 0, 201
while lo < hi do  -- the largest n that compiles
    local mid = math.floor((lo + hi + 1) / 2)
    if compiles(mid) then lo = mid else hi = mid - 1 end
end
return "headroom", tostring(lo)
"""


def _headroom() -> tuple[str, str]:
    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    runtime = POB_DIR / "runtime"
    if not runtime.exists():
        pytest.skip("no PoB runtime (LuaJIT) here")
    source = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    lua = LuaState(runtime)
    try:
        kind, value = (b.decode("utf-8") for b in lua.run(_PROBE, "bridge_locals_probe", source))
    finally:
        lua.close()
    return kind, value


def test_bridge_main_chunk_keeps_a_margin_under_luajit_s_200_local_limit():
    kind, value = _headroom()
    assert kind == "headroom", f"engine/bridge.lua doesn't compile: {value}"
    peak = LIMIT - int(value)
    assert peak <= MAX_PEAK, (
        f"engine/bridge.lua's main chunk holds {peak} locals at its peak (LuaJIT's limit is {LIMIT}; this test's bar "
        f"{MAX_PEAK}). Make a new top-level `local function f` a `function bridge.f`, or move locals into the function "
        "that uses them")
