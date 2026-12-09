"""MECH140: base_lightning_damage_to_deal_per_minute mapped to SkillData LightningDot (bridge.installLightningDotPerMinute):
The Ravenous Fang's Sulphur Gas (spectre.lua CGEArenaBeastBossSulpurGas: equal lightning and physical per-minute
stats) now deals its lightning half, which PoB scored 0. Real PoB (boots an engine)."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

FANG = "Metadata/Monsters/Goblins/Beast/ArenaBeastBossMinion1_"  # (PoB Data/Spectres.lua, recommendedBeast)


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_sulphur_gas_deals_its_lightning_half(engine):
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    beast = build.set_group(gems=[{"name": "Tamed Companion"}], fullDPS=True, main=True)["index"]
    # (MECH148's fix: the skill index is PoB's own minion skill list's, not Spectres.lua's skillList order: PoB drops the
    # skills it has no data for and adds others, so that list's index 20 picked the Fang's Leap Slam kick, a hit with no
    # DoT, and the control line read 0 (POE2T15647 / POE2T14143). The search reads monsterRates' rows the same way)
    rows = build.call("monsterRates", index=beast, ids=[FANG], skills=True)["rates"][0]["skills"]
    gas = next(r["index"] for r in rows if r.get("name") == "Sulphur Gas")
    assert build.call("setMonster", index=beast, id=FANG, skill=gas)["ok"]
    got = build.call("stats", fields=["Minion.LightningDot", "Minion.PhysicalDot", "Minion.TotalDot"])
    assert got.get("Minion.PhysicalDot", 0) > 0  # (PoB's own mapping: the control)
    assert got.get("Minion.LightningDot", 0) > 0  # (the new one)
    assert got.get("Minion.TotalDot", 0) > 0
