"""COV84 (10 Dec 2026) through a real PoB engine: a spectre's use time in PoB is the table time anim_lengths.json records
(an attack: the monster's attackTime; a spell: its castTime), and models.spectre_animation_mods' Speed MORE on the
group's minion moves that spectre's rate to its animation's length. Boots one PoB engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

WOLF = "Metadata/Monsters/Wolves/Wolf1"  # (basic attack: table 2250 ms, rig 866 ms)
HORN = "Metadata/Monsters/KaruiWarriorHorn/KaruiWarriorHorn_"  # (basic attack: table 1500 ms, rig 3000 ms)
RAPTOR = "Metadata/Monsters/PrecursorRaptorDefender/RaptorDefender_"  # (spell: castTime 1000 ms, rig 2866 ms)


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


def _speed(build, index, mid):
    rate = build.call("monsterRates", index=index, ids=[mid], skills=True)["rates"][0]
    return float(rate["skills"][0]["Speed"]), float(rate["skills"][0].get("TotalDPS") or 0)


def test_a_spectres_rate_moves_from_pobs_table_time_to_its_animation(engine):
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    index = build.set_group(gems=[{"name": "Summon Spectre"}], fullDPS=True)["index"]
    base = list(search.assumptions.mods or [])
    build.call("setAssumptions", mods=base, fields=[])
    data = models.anim_lengths()["monsters"]
    table = {mid: data[mid][models.monster_skill_lists()[mid][0][0]]["table_ms"] for mid in (WOLF, HORN, RAPTOR)}
    before = {mid: _speed(build, index, mid) for mid in (WOLF, HORN, RAPTOR)}
    print("PROBE before", table, before, flush=True)
    # (PoB's rate is 1 / the table time on this bare skeleton: the Horn's 1.5 s exactly; the Wolf's 2.25 s with its own
    # MonsterAttackSpeedPenalties10, Speed MORE -10 in Spectres.lua, which scales its animation the same way)
    assert before[HORN][0] * table[HORN] / 1000 == pytest.approx(1.0, rel=0.01)
    assert before[WOLF][0] * table[WOLF] / 1000 == pytest.approx(0.9, rel=0.01)
    after = {}
    for mid in (WOLF, HORN, RAPTOR):
        build.call("setMonster", index=index, id=mid)
        mods, notes = models.spectre_animation_mods(build.groups())
        assert len(mods) == 1 and mods[0]["group"] == index, (mid, mods)
        build.call("setAssumptions", mods=base + mods, fields=[])
        after[mid] = _speed(build, index, mid)
        build.call("setAssumptions", mods=base, fields=[])
    print("PROBE after", after, flush=True)
    for mid in (WOLF, HORN):
        row = data[mid][models.monster_skill_lists()[mid][0][0]]
        assert after[mid][0] == pytest.approx(before[mid][0] * row["table_ms"] / row["ms"], rel=0.01), mid
        assert after[mid][1] == pytest.approx(before[mid][1] * row["table_ms"] / row["ms"], rel=0.02), mid
    # (the Raptor's Explosive Shot: its 8 s cooldown, longer than its 2.866 s animation, still sets PoB's rate)
    assert before[RAPTOR][0] == pytest.approx(1 / 8, rel=0.01) and after[RAPTOR][0] == pytest.approx(before[RAPTOR][0])
