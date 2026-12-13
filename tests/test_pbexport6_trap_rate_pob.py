"""PBEXPORT6 on real PoB (the manager 12 Dec 06:40, from RECHECK2B): over PoB's 1.0 data (the overlay) a trap's DAMAGE
skill (<X>TrapPlayer, triggered by the trap) runs at its THROW's rate (<X>TrapThrowPlayer's cooldown and stored uses),
not at its own attack rate: Fire Trap L13 read 1.75 a second where its 6 s cooldown allows 1 / 6 (an OVERCOUNT x10 on
every 1.0 trap main). The bridge gives each ThrowsTrap gem's triggered effects the throw's cooldown at load
(engine/bridge.lua, PBEXPORT6). Skipped without the 1.0 overlay folder. PoB's 0.5 data has no trap gem (checked: no
skill there carries Trapped / ThrowsTrap but in exclude lists), and the patch runs only over the overlay."""
from __future__ import annotations

import faulthandler
import os
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0"
# (the newest regenerated overlay first: 27353744 / 816839df, then 27335028 / 0d0dc27a)
OVERLAY = next((_ROOT / n for n in ("game-27353744", "game-27335028") if (_ROOT / n / "manifest.json").is_file()),
               _ROOT / "game-27353744")

# (gem text, damage skill name, the throw's cooldown s at the gem's level: the overlay's Data/Skills levels)
TRAPS = [("Fire Trap 13/0 1", "Fire Trap", 6.0), ("Poison Trap 13/0 1", "Poison Trap", 3.0),
         ("Cluster Trap 13/0 1", "Cluster Trap", 8.0)]


@pytest.fixture(scope="module")
def engine10():
    if not (OVERLAY / "Data" / "Skills" / "act_dex.lua").exists():
        pytest.skip("no 1.0 PoB data overlay")
    keep = {k: os.environ.get(k) for k in ("POE2_RULES", "POE2_POB_DATA", "POE2_POB_DATA_DIR")}
    os.environ.pop("POE2_RULES", None)
    os.environ["POE2_POB_DATA"] = "1.0"
    os.environ["POE2_POB_DATA_DIR"] = str(OVERLAY)
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    try:
        engine = PobEngine()
        from builder.preview import traps

        traps.install(engine)  # (PoB's trap weapon type and bases, as the search installs them under the 1.0 rules)
        try:
            yield engine
        finally:
            engine.close()
    finally:
        if enabled:
            faulthandler.enable()
        for k, v in keep.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _trap(engine, text):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw="Rarity: Normal\nSpike Trap\n")
    engine.call("addSkillGroup", text=text, main=True)
    group = next(g for g in engine.call("groups")["groups"] if g.get("main"))
    skills = group.get("skills") or []
    throw = next(k for k, s in enumerate(skills, 1) if "TrapThrow" in (s.get("id") or ""))
    damage = next(k for k, s in enumerate(skills, 1) if "TrapThrow" not in (s.get("id") or "")
                  and "Trap" in (s.get("id") or ""))
    rates = engine.call("useRates", indices=[group["index"], group["index"]], actives=[throw, damage])["rates"]
    return group, skills, rates


@pytest.mark.parametrize("text, name, cooldown", TRAPS)
def test_a_1_0_trap_s_damage_runs_at_its_throw_s_rate(engine10, text, name, cooldown):
    group, skills, rates = _trap(engine10, text)
    stats = engine10.call("stats", fields=["Speed", "TotalDPS", "Cooldown"])
    print("TRAP", name, [s.get("id") for s in skills], rates, stats)
    throw, damage = (float(r.get("speed") or 0) for r in rates)
    assert throw == pytest.approx(1 / cooldown, rel=0.02)
    assert damage == pytest.approx(throw, rel=1e-6)  # (each trap goes off once a throw)
    assert float(stats["Speed"]) == pytest.approx(1 / cooldown, rel=0.02)  # (the main: the damage skill)
    assert float(stats.get("TotalDPS") or 0) > 0  # (still scored)


def test_cooldown_recovery_speeds_the_trap_s_damage_too(engine10):
    # the damage skill's cap is a cooldown of its own (PoB's CooldownRecovery), so recovery moves it with the throw
    _, _, base = _trap(engine10, "Fire Trap 13/0 1")
    engine10.call("addItem", raw="Rarity: Rare\nTest Ring\nSapphire Ring\n--------\n50% increased Cooldown Recovery Rate")
    group = next(g for g in engine10.call("groups")["groups"] if g.get("main"))
    stats = engine10.call("stats", fields=["Speed"])
    print("RECOVERY", base, stats)
    assert float(stats["Speed"]) == pytest.approx(float(base[1]["speed"]) * 1.5, rel=0.03)
    assert group


def _ring(engine, line):
    engine.call("addItem", raw=f"Rarity: Rare\nTest Ring\nSapphire Ring\n--------\n{line}")
    return engine.call("stats", fields=["Speed", "TotalDPS"])


def test_trap_damage_and_trap_cooldown_recovery_reach_a_1_0_trap(engine10):
    # PoB's Trap keyword (KeywordFlag.Trap) comes only from skillFlags.trap, which no 1.0 trap skill sets: the bridge
    # gives both halves the keyword over the overlay, so the two 1.0 trap lines count
    _trap(engine10, "Fire Trap 13/0 1")
    base = engine10.call("stats", fields=["Speed", "TotalDPS"])
    hit = _ring(engine10, "40% increased Trap Damage")
    print("TRAP DAMAGE", base, hit)
    assert float(hit["TotalDPS"]) == pytest.approx(float(base["TotalDPS"]) * 1.4, rel=0.03)  # (40% increased, nothing else)
    _trap(engine10, "Fire Trap 13/0 1")
    cdr = _ring(engine10, "50% increased Cooldown Recovery Rate for throwing Traps")
    print("TRAP RECOVERY", base, cdr)
    assert float(cdr["Speed"]) == pytest.approx(float(base["Speed"]) * 1.5, rel=0.03)


@pytest.mark.parametrize("support, chance", [("Rearm I", 25), ("Rearm II", 35)])
def test_rearm_reaches_a_1_0_trap_s_damage_half(engine10, support, chance):
    # (AUDIT88 A80-47) over the 1.0 data Rearm I / II linked only to the throw (Hazard), so a trap main lost its re-arm:
    # a re-armed trap goes off again, PoB's "Chance To Rearm" DPS more by the chance
    _trap(engine10, "Fire Trap 13/0 1")
    base = engine10.call("stats", fields=["TotalDPS", "HazardRearmChance", "Speed"])
    _trap(engine10, "Fire Trap 13/0 1\n" + f"{support} 1/0 1")
    rearm = engine10.call("stats", fields=["TotalDPS", "HazardRearmChance", "Speed"])
    print("REARM", support, base, rearm)
    assert not base.get("HazardRearmChance") and float(rearm["HazardRearmChance"]) == pytest.approx(chance)
    assert float(rearm["TotalDPS"]) == pytest.approx(float(base["TotalDPS"]) * (1 + chance / 100), rel=0.01)
    assert float(rearm["Speed"]) == pytest.approx(float(base["Speed"]))  # (the throw rate is unchanged)


def test_a_1_0_trap_needs_a_trap_weapon(engine10):
    # (PBEXPORT6) the game's WeaponRequirements 61 ('Trap', item class TrapTool) on both halves, lost by PoB's exporter
    # (no TrapTool in weaponClassMap): with a dagger PoB scored Fire Trap 5.79 DPS, an OVERCOUNT
    _trap(engine10, "Fire Trap 13/0 1")
    trap = engine10.call("stats", fields=["TotalDPS"])
    engine10.call("newBuild")
    engine10.call("setLevel", level=90)
    engine10.call("addItem", raw="Rarity: Normal\nCinquedea\n")
    engine10.call("addSkillGroup", text="Fire Trap 13/0 1", main=True)
    dagger = engine10.call("stats", fields=["TotalDPS"])
    print("TRAP WEAPON", trap, dagger)
    assert float(trap["TotalDPS"]) > 0 and not float(dagger.get("TotalDPS") or 0)
    marked = engine10.lua.run('local n, t = 0, BRIDGE_DATA10 and BRIDGE_DATA10.trapWeapon or { } '
                              'for e in pairs(t) do n = n + 1 end return n', "pbexport6_trapweapon")
    assert int(marked[0]) >= 9  # (9 ThrowsTrap gems, each throw at least; their damage halves too)
