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
    group = build.call("setGroup", gems=[{"name": "Acidic Concoction"}], main=True, fullDPS=True,
                       fields=["AverageDamage"])["group"]
    skill = next(i for i, s in enumerate(group["skills"], 1) if s["name"] == "Acidic Concoction")
    sets = group["skills"][skill - 1].get("statSets") or []

    def hit(label: str) -> float:
        index = sets.index(label) + 1
        return build.call("setGroup", index=group["index"], mainActiveSkill=skill, statSet=index,
                          fields=["AverageDamage"])["stats"]["AverageDamage"]

    assert "Acidic Burst" in sets and "Flask" in sets, sets
    off = {s: hit(s) for s in ("Acidic Burst", "Flask")}
    build.call("setConfig", vars={"customMods": PROJ})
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
