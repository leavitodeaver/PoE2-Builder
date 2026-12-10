"""POBA2's fixes through a real engine (the audit of the gem stats PoB reads). Needs the game-data dump."""

from __future__ import annotations

import faulthandler

import pytest

from builder.search import models, pob_audit2


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_overabundance_is_no_cooldown_use_in_pob(engine):
    """PoB gives Frost Bomb (a 6 s cooldown, a Limit skill) a second stored use from Overabundance's "+1 to Limit";
    pob_audit2.limit_not_cooldown_uses takes it back off."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Frost Bomb", "level": 20}], main=True, fields=[])
    alone = engine.call("stats", fields=["StoredUses", "Cooldown"])
    engine.call("setGroup", index=1, gems=[{"name": "Frost Bomb", "level": 20}, {"name": "Overabundance I", "level": 1}],
                main=True, fields=[])
    raw = engine.call("stats", fields=["StoredUses", "Cooldown"])
    types = {"Spell", "Limit", "Cold", "Area"}
    mods, notes = pob_audit2.limit_not_cooldown_uses([("Frost Bomb", types, ["Overabundance I"])], [])
    engine.call("setAssumptions", mods=mods, fields=[])
    fixed = engine.call("stats", fields=["StoredUses", "Cooldown"])
    # (AUDIT68 A67-59) the Limit readers keep the +1 with the correction on: activeSkills' instanceLimit and gemCounts'
    # limitLines read bridge.limitAdds, which leaves the POBA2LimitNotUses mod out
    row = next(s for s in engine.call("activeSkills")["skills"] if s["name"] == "Frost Bomb")
    engine.call("setGemCount", group=1, gem=1, count=2, fields=[])  # (gemCounts lists gems counted above 1)
    counts = next(r for r in engine.call("gemCounts")["rows"] if r["name"] == "Frost Bomb")
    engine.call("setGemCount", group=1, gem=1, count=1, fields=[])
    engine.call("setAssumptions", mods=[], fields=[])
    row_raw = next(s for s in engine.call("activeSkills")["skills"] if s["name"] == "Frost Bomb")
    print("PROBE POBA2 Frost Bomb StoredUses: alone", alone, "| with Overabundance I (PoB)", raw, "| ours", fixed,
          "| instanceLimit ours / PoB", row.get("instanceLimit"), row_raw.get("instanceLimit"),
          "| gemCounts limitLines / own", counts.get("limitLines"), counts.get("own"))
    assert raw.get("StoredUses", 1) == alone.get("StoredUses", 1) + 1  # (PoB's reading: a cooldown use)
    assert fixed.get("StoredUses", 1) == alone.get("StoredUses", 1)
    assert counts["limitLines"] == 1  # (Overabundance I's +1 to Limit, whole)
    if row_raw.get("instanceLimit") is not None:  # (base_maximum_number_of_frost_bombs + 1)
        assert row.get("instanceLimit") == row_raw["instanceLimit"] and row_raw["instanceLimit"] >= 2


def test_momentum_on_a_stat_only_spell_counts(engine):
    """Thrashing Vines (a spell: no weapon needed) carries can_perform_skill_while_moving but no UsableWhileMoving type:
    Momentum's walk is now read (before: "can't be used while moving", x1)."""

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("setGroup", gems=[{"name": "Thrashing Vines", "level": 20}, {"name": "Momentum", "level": 1}],
                main=True, fields=[])
    skills = engine.call("activeSkills", levelStats=["Thrashing Vines"])["skills"]
    row = next(s for s in skills if s["name"] == "Thrashing Vines")
    level = row.get("levelStats") or {}
    print("PROBE POBA2 Thrashing Vines levelStats move stat", level.get(models.MOMENTUM_MOVE_STAT), row.get("types"))
    main = models.Skill.of(row)
    stats = engine.call("stats", fields=["Speed", "MovementSpeedMod"])
    mods, notes = models.momentum_model(main, {"Spell", "Damage", "Area"}, ["Momentum"], stats,
                                        models.number(level.get(models.MOMENTUM_MOVE_STAT)))
    print("PROBE POBA2 Momentum on Thrashing Vines", stats, mods, notes)
    assert stats.get("Speed", 0) > 0  # (PoB gives it uses)
    assert notes and "can't be used while moving" not in notes[0]["basis"] and "walking while using" in notes[0]["basis"]
