"""(FIX5) Three small overcounts: Dismember's chunks (U607), Silks of Veneration's base (U704), Lunar Blessing's howl (U709)."""
from __future__ import annotations

import pytest

from builder import ENGINE_DIR, POB_DIR
from builder.pob.lua import LuaState
from builder.search import items10, models, r10_gemr1


def test_one_chunk_of_a_throw_hits_the_boss(monkeypatch):
    assert r10_gemr1.dismember_throw(0.64) == pytest.approx(0.983, abs=1e-3)
    assert r10_gemr1.dismember_throw(1.0) == 1.0 and r10_gemr1.dismember_throw(0.0) == 0.0
    assert r10_gemr1.dismember_model(5.0, 10.0, 100.0, 1.0) == pytest.approx((50.0, 2.0))
    monkeypatch.setattr(r10_gemr1, "DISMEMBER_ONE_HIT", False)
    assert r10_gemr1.dismember_model(5.0, 10.0, 100.0, 1.0) == pytest.approx((200.0, 2.0))


def test_silks_of_veneration_is_an_arcane_raiment(monkeypatch):
    from builder.data import GameData

    monkeypatch.setenv("POE2_RULES", "1.0")
    raw = {u["name"]: u for u in GameData().uniques}["Silks of Veneration"]
    assert raw["base"] == "Arcane Raiment"
    assert "+1 to maximum number of Elemental Infusions" in raw["raw"] and "Arcane Surge" not in raw["raw"]
    assert "Silks of Veneration" in items10.BASE_MOVES_10


def blessing(cast: float = 1.0, recovery: float = 1.0) -> models.Skill:
    return models.Skill("Lunar Blessing", cast_time=cast, cooldown=22.0, cooldown_recovery=recovery, level_stats={
        "base_skill_effect_duration": 5000, "skill_lunar_blessing_extend_buff_by_X_ms_per_rage": 200})


def test_lunar_blessings_cooldown_starts_after_its_howl(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    up, why, _ = models.lunar_blessing_uptime(blessing(), {"MaximumRage": 30})
    assert up == pytest.approx(11 / 23) and "howl of 1 s" in why
    assert models.lunar_blessing_uptime(blessing(recovery=1.4), {"MaximumRage": 30})[0] == pytest.approx(11 / (22 / 1.4 + 1))
    assert models.lunar_blessing_uptime(blessing(), {"MaximumRage": 100})[0] == 1.0  # 25 s outlast the 23
    monkeypatch.setattr(models, "LUNAR_HOWL", False)
    assert models.lunar_blessing_uptime(blessing(), {"MaximumRage": 30})[0] == pytest.approx(11 / 22)
    monkeypatch.setattr(models, "LUNAR_HOWL", True)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.lunar_blessing_uptime(blessing(), {"MaximumRage": 30})[0] == pytest.approx(11 / 22)


def test_the_bridge_works_out_the_same_uptime(monkeypatch):
    if not (POB_DIR / "runtime").exists():
        pytest.skip("no Path of Building here")
    monkeypatch.setenv("POE2_RULES", "1.0")
    bridge = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    start = bridge.index("function DERIVED.lunarBlessing(out, a)")
    block = bridge[start:bridge.index("\nend", start) + 4]
    fn, args = models.UPTIME_INPUTS["lunar_blessing"](blessing(), {})
    assert fn == "lunarBlessing" and args["howl"] == 1.0
    code = """local block, duration, rage, cooldown, howl = ...
DERIVED, DERIVED_UNIT = { }, 1000000
function num(v) return tonumber(v) or 0 end
assert(loadstring(block))()
return tostring(DERIVED.lunarBlessing({ MaximumRage = 30 }, { duration = tonumber(duration), perRage = tonumber(rage),
    cooldown = tonumber(cooldown), howl = tonumber(howl) }))"""
    got = LuaState(POB_DIR / "runtime").run(code, "=lunar", block, *(str(args[k]) for k in ("duration", "perRage", "cooldown", "howl")))
    assert int(got[0]) == round(models.lunar_blessing_uptime(blessing(), {"MaximumRage": 30})[0] * models.UNIT)
