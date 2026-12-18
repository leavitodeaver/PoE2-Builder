"""GEMR22 (GEMR21's open check; THE USER's complements rule, memory skill-synergy-complements): a main that waits for a
Detonator (Calculated Traps, Planned Fuse, Stormblast Bolts' explosion) reads the complement table's "Detonation" state,
every Detonator-typed gem builds it, and a starved named main searches for one (inner.STARVED_STATES). Pure: the game
tables and PoB's gems.json, no PoB engine."""
from __future__ import annotations

import pytest

from builder.search import complements, inner


@pytest.fixture(scope="module")
def gems() -> dict[str, dict]:
    from builder.data import GameData
    if complements._tables() is None:
        pytest.skip("no extracted game tables in this checkout (data/)")
    try:
        found = GameData().gems
    except (FileNotFoundError, OSError):
        pytest.skip("no PoB export in this checkout (data/)")
    return {g["name"]: g for g in found if not g.get("legacy")}


def test_detonation_is_a_state_and_the_sum_states_stay_last():
    assert "Detonation" in complements.STATE_NAMES
    assert complements.STATE_NAMES[-2:] == ("Immobilised", "Elemental Ailments")


def test_waiting_supports_read_detonation(gems):
    for name in ("Calculated Traps", "Planned Fuse"):
        if name not in gems:
            pytest.skip(f"{name} not in this checkout's gems")
        assert "Detonation" in complements.main_reads([gems[name]]), name


def test_a_plain_trap_or_grenade_does_not(gems):
    for name in ("Fire Trap", "Explosive Grenade"):
        if name in gems:
            assert "Detonation" not in complements.main_reads([gems[name]]), name


def test_detonators_build_it_explicitly(gems):
    found = [n for n in ("Detonate", "Detonating Arrow", "Explosive Grenade", "Flame Breath") if n in gems]
    if not found:
        pytest.skip("no Detonator gem in this checkout")
    for name in found:
        assert complements.builds(gems[name], {"Detonation"}).get("Detonation", (0,))[0] == complements.EXPLICIT, name
    if "Fireball" in gems:
        assert "Detonation" not in complements.builds(gems["Fireball"], {"Detonation"})


def test_a_starved_named_main_searches_a_detonator():
    assert "Detonation" in inner.STARVED_STATES


def _pool(monkeypatch, on: bool) -> set[str]:
    from types import SimpleNamespace
    monkeypatch.setattr(inner, "gem_group_limit", lambda build: 9)
    monkeypatch.setattr(inner, "COMPLEMENTS", on)
    monkeypatch.setattr(inner, "SETUP_PAYOFF", False)
    known = {"Detonate": {"support": False, "skillTypes": ["Detonator"]},
             "Fireball": {"support": False, "skillTypes": ["Spell", "Fire"]},
             "Skeletal Arsonist": {"support": False, "skillTypes": ["Detonator", "Persistent", "Minion"]},
             "Calculated Traps": {"support": True, "skillTypes": []}}
    gems = SimpleNamespace(buttons=lambda: [], budget_left=lambda: 1.0, usage_stats=lambda: {},
                           _offered=lambda n, left, usage: True)
    build = SimpleNamespace(groups=lambda: [{"fromItem": False, "gems": [{"name": "Fire Trap"}]}])
    fake = SimpleNamespace(build=build, gems=gems,
                           ctx=SimpleNamespace(request=SimpleNamespace(max_buttons=None), gems=known))
    return set(inner.Search._side_pool(fake)[0])


def test_the_side_pool_offers_detonate_with_the_complement_rankings_on(monkeypatch):
    """Detonate is typed Detonator alone; the complement rankings' pool takes that kind (inner._side_pool). A Persistent
    Detonator stays out (SIDE_PRESS_SKIP: the starved step's persistent makers try it), and the own-damage pool is as
    before."""
    assert _pool(monkeypatch, True) == {"Detonate", "Fireball"}
    assert _pool(monkeypatch, False) == {"Fireball"}
