"""MECHB98 (MECH-B; MECHC89's find, the manager 3 Dec 16:30): a skill whose weapon only weapon set 2 holds is used from
the weapon swap (the game swaps to a skill's set on use: patch notes 0.4.0b, 0.5.5), not unusable. The bridge's
activeSkills wrongWeapon read the main set's hands alone; it now reads both sets (and the skill's own actor), and
swapSet says a skill is used from the other set."""

from __future__ import annotations

import faulthandler

import pytest

from builder.search import models
from builder.search.models import Skill

SPEAR = "\n".join(["Rarity: Rare", "Probe Spear", "Hunting Spear"])
TALISMAN = "\n".join(["Rarity: Rare", "Probe Talisman", "Changeling Talisman"])


def test_the_skill_record_reads_the_swap_flag():
    raw = {"name": models.FEROCIOUS_ROAR, "group": 2, "swapSet": True}
    skill = Skill.of(raw)
    assert skill.swap_set and not skill.wrong_weapon
    assert models.roar([skill])[0] is skill  # (a swap-set roar is the build's roar, not dropped)
    assert models.roar([Skill.of({**raw, "swapSet": None, "wrongWeapon": True})])[0] is None


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _flags(engine) -> dict[str, tuple]:
    return {s["name"]: (bool(s.get("wrongWeapon")), bool(s.get("swapSet")))
            for s in engine.call("activeSkills")["skills"]}


def test_a_talisman_skill_on_the_swap_set_is_used_from_it(engine):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Spear Stab 20/0 1", main=True)
    engine.call("addSkillGroup", text="Ferocious Roar 20/0 1")
    engine.call("addSkillGroup", text="Pounce 20/0 1")
    engine.call("equip", slot="Weapon 1", fields=[], raw=SPEAR)
    flags = _flags(engine)
    assert flags[models.FEROCIOUS_ROAR] == (True, False)  # (no Talisman in either set: unusable)
    assert flags["Spear Stab"] == (False, False)
    engine.call("equip", slot="Weapon 1 Swap", fields=[], raw=TALISMAN)
    flags = _flags(engine)
    assert flags[models.FEROCIOUS_ROAR] == (False, True)  # (before MECHB98: wrongWeapon, the roar dropped)
    assert flags["Pounce"] == (False, True)  # (an Attack PoB moves to set 2 itself: still from the swap)
    assert flags["Spear Stab"] == (False, False)


def test_snap_is_pressed_only_as_often_as_it_finds_an_ailment(monkeypatch):
    from types import SimpleNamespace

    from builder.search import assumptions

    calls = {"skills": [{"name": "Snap", "group": 3}]}
    build = SimpleNamespace(objective=None, call=lambda what, **kw: (
        {"skills": calls["skills"]} if what == "activeSkills" else
        {"rates": [{"name": "Snap", "speed": 2.0, "cooldown": 4.0, "repeats": 1}]}))
    monkeypatch.setattr(assumptions, "snap_stats", lambda b: {})
    monkeypatch.setattr(assumptions, "snap_found", lambda stats: (0.4, "Ignited 40%"))
    me = SimpleNamespace(build=build)
    cap = assumptions.Assumptions.consume_cap(me, 3, "Snap")
    assert cap.uses == pytest.approx(0.25 * 0.4) and "40%" in cap.how  # (its cooldown's 0.25/s x the 40% found)
    calls["skills"].append({"name": models.FROSTBOLT, "group": 4})
    cap = assumptions.Assumptions.consume_cap(me, 3, "Snap")
    assert cap.uses == pytest.approx(0.25) and "Frostbolt" in cap.how  # (cast on the Frostbolt: no cap)
