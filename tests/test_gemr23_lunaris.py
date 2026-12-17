"""GEMR23: Blessing of Lunaris (r10_gemr1.lunaris_for). PoB counts neither its Spell Damage gained as Cold nor its
Moonbeams. The Buff used off cooldown (10 s of every 20 s), the gain on Spells x that uptime; a beam per Cold Spell Hit, at
most one each 2.5 s, while the Buff lasts. Pure: stand-ins, no PoB engine."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import assumptions as amod
from builder.search import bosses
from builder.search import r10_gemr1 as g

INFO = {"name": "Blessing of Lunaris", "cooldown": 20, "cooldownRecovery": 1.0,
        "levelStats": {"blessing_of_lunaris_spell_damage_%_to_gain_as_cold_damage": 53,
                       "base_skill_effect_duration": 10000}}


def test_the_uptime_and_the_beam_rate():
    assert g.lunaris_uptime(10, 20) == pytest.approx(0.5)
    assert g.lunaris_uptime(25, 20) == 1.0 and g.lunaris_uptime(0, 20) == 0.0
    assert g.lunaris_beams(0.4, 2.0, 0.5) == pytest.approx(0.2)  # (the cooldown caps it)
    assert g.lunaris_beams(0.4, 0.1, 0.5, 0.8) == pytest.approx(0.04)  # (few hits: one beam each)


def _run(monkeypatch, *, types=("Spell", "Cold", "Projectile"), skills=({"name": "Moonbeam", "id": g.LUNARIS_BEAM_ID},),
         gem="Blessing of Lunaris", full=False, beam_set=None):
    monkeypatch.setattr(g.rules10, "on", lambda: True)
    monkeypatch.setattr(amod, "skill_types_of", lambda ctx, name: list(types))
    monkeypatch.setattr(amod, "main_time_share", lambda build, main: 1.0)
    monkeypatch.setattr(amod, "_child_left", lambda build, group: 1.0)
    monkeypatch.setattr(bosses, "still_there", lambda boss, radius, delay, moves=None: (1.0, "standing"))
    group = {"index": 3, "enabled": True, "fullDPS": full, "gems": [{"name": gem}], "skills": [{"name": gem}, *skills]}

    def call(what, **kw):
        return {"activeSkills": {"skills": [INFO]},
                "setRates": {"sets": [beam_set or {"TotalDPS": 400.0 * 0.4, "Speed": 0.4, "AreaOfEffectRadius": 24}]},
                "useRates": {"rates": [{"TotalDPS": 160.0}]},
                "stats": {"Speed": 2.0, "HitChance": 100}}[what]

    build = SimpleNamespace(groups=lambda: [group], call=call, ctx=None, boss_held=None)
    main = SimpleNamespace(name="Frostbolt")
    return g.lunaris_for(SimpleNamespace(build=build), main, {})


def test_a_cold_spell_main_gets_the_gain_and_the_beams(monkeypatch):
    mods, notes = _run(monkeypatch)
    gain = next(m for m in mods if m.get("name") == "DamageGainAsCold")
    assert gain["type"] == "BASE" and gain["value"] == pytest.approx(26.5)
    beams = next(m for m in mods if m is not gain)
    assert beams["kind"] != "Raw" or beams.get("name") != "DamageGainAsCold"
    # 0.4 beams a second (the 2.5 s cooldown) x 0.5 uptime x 400 a beam
    assert notes[-1]["value"] == "80.0 DPS" and not notes[-1]["entry_cut"]


def test_pobs_own_entry_for_the_beam_is_cut(monkeypatch):
    notes = _run(monkeypatch, full=True)[1]
    assert notes[-1]["entry_cut"] == {"Moonbeam": 160.0}


def test_a_main_that_is_not_a_cold_spell_calls_no_beams(monkeypatch):
    mods, notes = _run(monkeypatch, types=("Spell", "Fire"))
    assert [m["name"] for m in mods] == ["DamageGainAsCold"] and notes[-1]["value"] == "0 DPS"


def test_lunar_blessings_moonbeam_is_not_read_here(monkeypatch):
    mods, notes = _run(monkeypatch, skills=({"name": "Moonbeam", "id": "WolfLunarBlessingBeamAttackPlayer"},))
    assert [m["name"] for m in mods] == ["DamageGainAsCold"] and len(notes) == 1


def test_nothing_without_the_gem(monkeypatch):
    assert _run(monkeypatch, gem="Frost Bomb") == ([], [])


def test_a_beam_pob_gives_no_rate_takes_its_hit_and_its_own_cooldown(monkeypatch):
    # (POE2T31357: PoB's Speed 0 for the triggered beam) 1 / 2.5 s x 0.5 uptime x 400 a hit
    notes = _run(monkeypatch, beam_set={"TotalDPS": 0.0, "Speed": 0.0, "AverageHit": 400.0})[1]
    assert notes[-1]["value"] == "80.0 DPS"


@pytest.mark.parametrize("row, up", [({"name": "Blessing of Lunaris", "duration": 15.0}, 0.75),
                                     ({"name": "Blessing of Lunaris", "durationMod": 1.2}, 0.6),
                                     ({"name": "Blessing of Lunaris"}, 0.5)])
def test_the_builds_skill_effect_duration_lengthens_the_buff(row, up):
    """(GEMR24 row 4) PoB's own Duration for the skill (the base with the build's modifiers), else base x DurationMod."""
    group = {"index": 3, "skills": [{"name": "Blessing of Lunaris"}, {"name": "Moonbeam"}]}
    build = SimpleNamespace(call=lambda what, **kw: {"rates": [row]})
    duration, how = g.lunaris_duration(build, group, 10.0)
    assert g.lunaris_uptime(duration, 20.0) == pytest.approx(up)
