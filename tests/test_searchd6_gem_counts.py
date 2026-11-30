"""SEARCHD6 (the manager 30 Nov ~05:25, MECHB80's 43e23bcc35): a pasted gem count is held to what the skill can keep
alive. PoB multiplies a skill's Full DPS row (and a MultipleReservation skill's reservation) by its gem's count; NINJA1's
43e23bcc35 saved Fragments of the Past at count 10, so its volcano and its Ice Fragments scored ten times.

The cap (inner.gem_count_cap, from bridge.gemCounts' row): a minion skill's minion limit, a totem's totem limit (both as
PoB reads them from the build); a skill with the game's Limit type and its own "..._allowed" stat: that stat + its
supports' base_limit_+ (Overabundance I / II) + the build's "to Limit" lines (PoB's AdditionalCooldownUses), doubled by
skill_has_double_limit (Overabundance III); any other skill: 1.
"""
from __future__ import annotations

import faulthandler
from pathlib import Path

import pytest

from builder.data import GameData
from builder.pob import codes
from builder.search.inner import gem_count_cap

CODES = Path(__file__).parent / "fixtures" / "codes"
VOLCANO = {"id": "base_number_of_ice_volcanos_allowed", "value": 1}


def row(**kw):
    return {"name": "X", "count": 10, "own": [], "supports": [], "limitLines": 0, "cooldown": None, "totemLimit": 0,
            "minionLimitLines": 0, "minion": False, **kw}


def test_a_limited_skill_is_held_to_its_limit_as_its_supports_and_lines_raise_it():
    assert gem_count_cap(row(own=[VOLCANO]))[0] == 1
    cap, why = gem_count_cap(row(own=[VOLCANO], limitLines=1))  # (Overabundance II's base_limit_+: PoB's AdditionalCooldownUses)
    assert cap == 2 and "base_number_of_ice_volcanos_allowed 1" in why and "+1 from its supports" in why
    assert "UNVERIFIED" in gem_count_cap(row(own=[VOLCANO], limitLines=1, cooldown=5))[1]
    assert gem_count_cap(row(own=[VOLCANO], supports=["SupportIncreaseLimitPlayerThree"]))[0] == 2
    # a temporary minion skill: its own limit + "Temporary Minion Skills have +N to Limit"
    spirits = {"id": "base_number_of_raging_spirits_allowed", "value": 10}
    assert gem_count_cap(row(count=24, own=[spirits], minion=True, minionLimitLines=2))[0] == 12


def test_a_totem_is_held_to_pobs_totem_limit():
    totems = {"id": "base_number_of_totems_allowed", "value": 3}
    cap, why = gem_count_cap(row(count=6, own=[totems], totemLimit=4))
    assert cap == 4 and "totem limit" in why
    assert gem_count_cap(row(count=6, own=[totems], totemLimit=4, limitLines=1))[0] == 5  # (Overabundance on a totem)


def test_a_skill_without_a_limit_keeps_one_instance_and_a_minion_without_one_keeps_its_count():
    cap, why = gem_count_cap(row(name="Spark"))
    assert cap == 1 and "one instance" in why
    cap, why = gem_count_cap(row(name="Skeletal Warrior", count=7, minion=True))
    assert cap == 7 and "UNVERIFIED" in why


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    pob = PobEngine()
    yield pob
    pob.close()
    if enabled:
        faulthandler.enable()


def test_43e23bcc35s_fragments_of_the_past_is_held_to_its_two_volcanoes(engine):
    """Its group holds Overabundance II (base_limit_+ 1): the game allows 2 volcanoes, not the saved 10."""
    engine.call("loadXml", xml=codes.decode((CODES / "ninja_43e23bcc35_fragments_count10.txt").read_text().strip()))
    rows = {r["name"]: r for r in engine.call("gemCounts")["rows"]}
    fragments = rows["Fragments of the Past"]
    assert fragments["count"] == 10 and "SupportIncreaseLimitPlayerTwo" in fragments["supports"]
    assert [o["id"] for o in fragments["own"]] == ["base_number_of_ice_volcanos_allowed"]
    cap, why = gem_count_cap(fragments)
    print(cap, why, fragments)
    assert cap == 1 + int(fragments["limitLines"]) and fragments["limitLines"] >= 1  # (Overabundance II at least)
    before = engine.call("stats", fields=["FullDPS"])["FullDPS"]
    after = engine.call("setGemCount", group=fragments["group"], gem=fragments["gem"], count=cap,
                        fields=["FullDPS"])["stats"]["FullDPS"]
    print(before, after)
    assert after < before
    now = {r["name"]: r for r in engine.call("gemCounts")["rows"]}.get("Fragments of the Past")
    assert (now["count"] if now else 1) == cap
