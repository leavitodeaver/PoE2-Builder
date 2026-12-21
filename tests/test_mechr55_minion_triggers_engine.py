"""MECHR55 row 1 (an UNDERCOUNT): PoB's calcs.triggers on a minion looked up a PoE1 trigger config by the minion
skill's own name ("shockwave", "snipe"), whose handler read actor.mainSkill.skillFlags (nil in current PoB): The Ravenous
Fang's Shockwave failed PoB's whole calculation, so monsterRates gave it an empty row (real PoB POE2T36150) and the search
could never choose it. bridge.installMinionTriggerNames hides the name match for minions. Real PoB (boots an engine)."""
from __future__ import annotations

import faulthandler
from pathlib import Path

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

FANG = "Metadata/Monsters/Goblins/Beast/ArenaBeastBossMinion1_"
ARBALEST = "Metadata/Monsters/RisenArbalest__"
BRIDGE = Path(__file__).resolve().parents[1] / "engine" / "bridge.lua"


def test_the_wrapper_is_installed_and_switchable():
    text = BRIDGE.read_text(encoding="utf-8")
    assert "bridge.installMinionTriggerNames = function()" in text
    assert "\tbridge.installMinionTriggerNames()" in text
    assert 'os.getenv("POE2_MINION_TRIGGER_NAMES") == "0"' in text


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


def _monster_group(engine, gem: str):
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    return build, build.set_group(gems=[{"name": gem}], fullDPS=True, main=False)["index"]


def test_the_fangs_shockwave_is_rated(engine):
    build, index = _monster_group(engine, "Tamed Companion")
    rows = build.call("monsterRates", index=index, ids=[FANG], skills=True)["rates"][0]["skills"]
    assert all(r.get("name") for r in rows), [r for r in rows if not r.get("name")]  # (before: {"index": 8})
    shock = next(r for r in rows if r["name"] == "Shockwave")
    assert float(shock.get("Speed") or 0) > 0
    assert float(shock.get("TotalDPS") or 0) > 0
    assert build.call("setMonster", index=index, id=FANG, skill=shock["index"])["ok"]
    got = build.call("stats", fields=["FullDPS"])
    assert float(got.get("FullDPS") or 0) > 0


def test_an_arbalests_snipe_reads_as_before(engine):
    # (POE2T36150, before the fix: Snipe 8.019 s cooldown, 0.1247 uses/s; its handler failed nothing, so no change)
    build, index = _monster_group(engine, "Summon Spectre")
    rows = build.call("monsterRates", index=index, ids=[ARBALEST], skills=True)["rates"][0]["skills"]
    snipe = next(r for r in rows if r.get("name") == "Snipe")
    assert float(snipe["Cooldown"]) == pytest.approx(8.019, abs=0.01)
    assert float(snipe["Speed"]) == pytest.approx(0.1247, abs=0.001)
    assert float(snipe["TotalDPS"]) == pytest.approx(19.284, rel=1e-3)
