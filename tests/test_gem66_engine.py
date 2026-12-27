"""GEM66: stat sets the game marks base_is_projectile get PoB's projectile flag (engine/bridge.lua installAreaDamageFlag).

PoB gives a set ModFlag.Projectile only from its baseFlags.projectile (CalcActiveSkill 170-179); some sets carry
base_is_projectile without it, so "increased Projectile Damage" missed them (an undercount). On the live 1.0.1 data
(E0's read of every player set of Data/Skills on game-27643583): Whirlwind Lance's Whirlwind, Blazing Vortex's Impact and
Tornado, Mirror of Refraction, Rain of Steel, Runeforged Blades and Coursing Current. 0.5's was Acidic Concoction's
Acidic Burst, which 1.0 took out (its sets now: Flask, Gas Cloud, Explosion). Whirlwind Lance's gains nothing by the flag:
PoB's own data calls that set melee, and PoB reads a set as melee OR projectile (CalcActiveSkill 595-598; MISSING_LIST
U242), so Blazing Vortex shows the rule."""

from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest

PROJ, AREA = "100% increased Projectile Damage", "100% increased Area Damage"
MAIN, MARKED = "Blazing Vortex", ("Impact", "Tornado")  # (both are area damage by PoB's own flag: AREA is the control)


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

    payload = make_payload(BuildRequest(main_skill=MAIN, level=90, budget={"gear_tier": "endgame"}, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), [MAIN])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 1)
    search.setup()
    build = search.build
    main = build.main_group()
    group = build.call("setGroup", index=main["index"], main=True, fullDPS=True, fields=["AverageDamage"])["group"]
    skill = next(i for i, s in enumerate(group["skills"], 1) if s["name"] == MAIN)
    sets = group["skills"][skill - 1].get("statSets") or []

    def hit(label: str) -> float:
        index = sets.index(label) + 1
        return build.call("setGroup", index=group["index"], mainActiveSkill=skill, statSet=index,
                          fields=["AverageDamage"])["stats"]["AverageDamage"]

    assert set(MARKED) <= set(sets), sets
    off, on, area = {s: hit(s) for s in MARKED}, {}, {}
    try:
        for line, into in ((PROJ, on), (AREA, area)):
            build.call("setConfig", vars={"customMods": line})
            into.update({s: hit(s) for s in MARKED})
    finally:
        build.call("setConfig", vars={"customMods": "nil"})
    print(MAIN, "AverageDamage off / Projectile / Area:", off, on, area)
    for s in MARKED:
        # before the flag x1.0; with it, Projectile Damage counts on the marked set as Area Damage does
        assert off[s] > 0 and on[s] / off[s] > 1.1
        assert on[s] == pytest.approx(area[s], rel=1e-3)
