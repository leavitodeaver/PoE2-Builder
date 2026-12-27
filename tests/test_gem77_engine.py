"""GEM77 (R10): 1.0's wider support types, set in the bridge (engine/bridge.lua GEM77_WIDER_SUPPORTS_10, wrapping PoB's
calcLib.canGrantedEffectSupportActiveSkill, the one check behind both the search's offers and PoB's calc): Derange can
support Channelled skills (1.0.0 line 1228), Ice Bite I / II skills you Trigger yourself (lines 1268, 1269). Real PoB,
under the 1.0 rules (the engine reads POE2_RULES from its own process environment: skipped when it says 0.5)."""

from __future__ import annotations

import faulthandler
import os

import pytest

pytestmark = pytest.mark.skipif((os.environ.get("POE2_RULES") or "1.0").strip() == "0.5",
                                reason="the bridge's 1.0 support types are off under POE2_RULES=0.5")


@pytest.fixture(scope="module")
def engine():
    from builder import ROOT
    from builder.pob import codes
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    pob = PobEngine()
    code = (ROOT / "benchmarks" / "reference" / "2b75c.txt").read_text(encoding="utf-8").strip()
    pob.call("loadXml", xml=codes.decode(code))
    yield pob
    if enabled:
        faulthandler.enable()


def _candidates(engine, text: str, name: str) -> set[str]:
    engine.call("addSkillGroup", text=text)
    group = next(g for g in reversed(engine.call("groups")["groups"]) if any(x["name"] == name for x in g["gems"]))
    return set(engine.call("supportCandidates", group=group["index"])["names"])


def test_derange_supports_a_channelled_skill_in_1_0(engine):
    # (PoB 0.5's SupportDerangePlayer excludes SkillType.Channel: Incinerate, a Channelled Fire DoT spell, got none)
    assert "Derange" in _candidates(engine, "Incinerate 20/0 1", "Incinerate")


def test_ice_bite_supports_a_triggered_spell_in_1_0(engine):
    # (Cast on Critical adds SkillType.Triggered to Comet; PoB 0.5's Ice Bite I / II exclude it)
    names = _candidates(engine, "Cast on Critical 20/0 1\nComet 20/0 1", "Comet")
    assert {"Ice Bite I", "Ice Bite II"} <= names


def _support_stats(engine, text: str, name: str, stats: list[str]) -> dict:
    engine.call("addSkillGroup", text=text)
    group = next(g for g in reversed(engine.call("groups")["groups"]) if any(x["name"] == name for x in g["gems"]))
    rows = engine.call("activeSkills", supportStats=stats)["skills"]
    return next(r for r in rows if r.get("group") == group["index"] and r.get("name") == name).get("supportStats") or {}


def test_derange_has_its_1_0_numbers(engine):
    """1.0.0 line 1228: 30% more non-Ailment DoT (no per-100-Intelligence scaling) and an Energy Shield cost of 100% of
    the Mana cost (PoB's ManaCostAsEnergyShieldCost), in place of an ES cost equal to Intelligence."""
    # (E0: the live 1.0.1 data's own two stats, sup_int.lua; the bridge's 0.5 stand-ins aren't added over them)
    old = ["support_shield_sacrifice_damage_over_time_+%_final_per_100_intelligence",
           "gem77_derange_mana_cost_as_energy_shield_cost_%_r10"]
    dot, es = "support_derange_damage_over_time_+%_final", "base_skill_gain_es_cost_%_of_mana_cost"
    got = _support_stats(engine, "Essence Drain 20/0 1\nDerange 20/0 1", "Essence Drain", [dot, es, *old])
    assert got.get(dot) == 30 and got.get(es) == 100
    assert not any(got.get(s) for s in old), got


def test_ice_bite_i_buff_lasts_6_seconds(engine):
    got = _support_stats(engine, "Ice Shot 20/0 1\nIce Bite I 20/0 1", "Ice Shot", ["support_ice_bite_base_buff_duration"])
    assert got.get("support_ice_bite_base_buff_duration") == 6000  # (1.0.0 line 1268; 0.5: 5000)


def test_inferno_sits_beside_eternal_flame_in_1_0(engine):
    """1.0.0 line 1243: Inferno (Eternal Flame III) no longer shares Eternal Flame's category, so PoB applies both on one
    skill (0.5: one Eternal Flame a skill, the other superseded)."""
    # (E0: the live data names the gem Inferno and gives it a family of its own)
    got = _support_stats(engine, "Fireball 20/0 1\nEternal Flame I 20/0 1\nInferno 20/0 1", "Fireball",
                         ["ignite_duration_+%", "refresh_ignite_duration_on_critical_strike_chance_%"])
    assert got.get("ignite_duration_+%") == 75 and got.get("refresh_ignite_duration_on_critical_strike_chance_%") == 20


def test_eternal_flame_i_has_its_1_0_numbers(engine):
    """1.0.0 line 1242: 75% increased Ignite duration (was 100%), no 25% less Flammability Magnitude."""
    got = _support_stats(engine, "Fireball 20/0 1\nEternal Flame I 20/0 1", "Fireball",
                         ["ignite_duration_+%", "support_eternal_flame_chance_to_ignite_+%_final"])
    assert got.get("ignite_duration_+%") == 75 and "support_eternal_flame_chance_to_ignite_+%_final" not in got
