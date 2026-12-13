"""GEM66: stat sets the game marks base_is_projectile get PoB's projectile flag (engine/bridge.lua installAreaDamageFlag).

PoB gives a set ModFlag.Projectile only from its baseFlags.projectile (CalcActiveSkill 170-179); Acidic Concoction's
Acidic Burst, Coursing Current, Mirror of Refraction and Runeforged Blades carry base_is_projectile without it, so
"increased Projectile Damage" missed them (an undercount)."""

from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest

PROJ = "100% increased Projectile Damage"
# (TESTFIX1) The Acidic Burst set has NO hit of its own: its weapon damage is 0 at every level (PoB Data/Skills/other.lua
# AcidicConcoctionPlayer set 2, levels { 0, 0 }; the game's burst is life loss from the Consumed Poison, BEAST10's
# models.acidic_burst_model), and GEM30's installConcoctionsNotUnarmed (4032716ff, before this test) cancels the unarmed
# base damage PoB gave it. So the set read 0 off and on and this test failed from its first run (POE2T12304, TRAIN170's
# 15673, every train since: "assert 0 > 0"). A flat added Attack line gives the set a hit to measure in both states, as a
# yardstick only (whether added damage reaches the real burst is not what this tests): the projectile flag is what moves.
FLAT = "Adds 100 to 100 Physical Damage to Attacks"


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_projectile_damage_reaches_the_sets_the_game_marks_projectile(engine):
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Acidic Concoction", level=90, budget={"gear_tier": "endgame"},
                                        objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Acidic Concoction"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    build = search.build
    # (TRAIN176E) since GGG2's 13e377a68 (A67-134) the ascendancy round allocates Pathfinder's node that GRANTS Acidic
    # Concoction, so setup already gives the build its group (source "Tree:<node>"); a second, hand-made group of the
    # same passive-granted skill is dropped by PoB on recalculation ("no socket group 2", POE2T19143). Use the tree's
    # group when there is one, else make it as before.
    granted = next((g for g in build.call("groups")["groups"]
                    if any(s.get("name") == "Acidic Concoction" for s in g.get("skills") or [])), None)
    if granted is not None:
        group = build.call("setGroup", index=granted["index"], main=True, fullDPS=True,
                           fields=["AverageDamage"])["group"]
    else:
        group = build.call("setGroup", gems=[{"name": "Acidic Concoction"}], main=True, fullDPS=True,
                           fields=["AverageDamage"])["group"]
    skill = next(i for i, s in enumerate(group["skills"], 1) if s["name"] == "Acidic Concoction")
    sets = group["skills"][skill - 1].get("statSets") or []

    def hit(label: str) -> float:
        index = sets.index(label) + 1
        return build.call("setGroup", index=group["index"], mainActiveSkill=skill, statSet=index,
                          fields=["AverageDamage"])["stats"]["AverageDamage"]

    assert "Acidic Burst" in sets and "Flask" in sets, sets
    build.call("setConfig", vars={"customMods": FLAT})
    off = {s: hit(s) for s in ("Acidic Burst", "Flask")}
    build.call("setConfig", vars={"customMods": FLAT + chr(10) + PROJ})
    try:
        on = {s: hit(s) for s in ("Acidic Burst", "Flask")}
    finally:
        build.call("setConfig", vars={"customMods": "nil"})
    print("Acidic Concoction AverageDamage off / on:", off, on)
    assert off["Acidic Burst"] > 0
    # before the flag x1.0; with it, Projectile Damage counts on the Acidic Burst set (about x2 from 100% increased)
    assert on["Acidic Burst"] / off["Acidic Burst"] > 1.5
    if off["Flask"] > 0:  # (PoB's own projectile set, unchanged: the control)
        assert on["Flask"] / off["Flask"] > 1.5
