"""COV84 (10 Dec 2026) through a real PoB engine: models.spectre_animation_mods' Speed MORE on a spectre group's minion
moves the chosen skill from PoB's table time (an attack: the monster's attackTime; a spell: its castTime) to its
animation's length, a BASIC attack included (RESEARCH105 R105-14; the manager's 18:04 reversal of A67-112): the Hungry
Wolf's bite x2.60. Boots one PoB engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

WOLF = "Metadata/Monsters/Wolves/Wolf1"  # (basic attack: table 2250 ms, rig 866 ms: x2.60)
STATUE = "Metadata/Monsters/Wretches/StatueWretch"  # (BurdenedWretchSlam, an attack: table 2865 ms, rig 4800 ms)
KULEMAK = "Metadata/Monsters/LeagueAbyss/Fodder/PaleWalker2/KulemaksGraspSpectre"  # (a spell: castTime 1000, rig 2433)
COFFIN = "Metadata/Monsters/Wretches/CoffinWretch1"  # (a spell: castTime 2300 ms, rig 1500 ms: faster)
OWN = (WOLF, STATUE, KULEMAK, COFFIN)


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


def test_a_spectres_animation_moves_its_rate_basic_attacks_included(engine):
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    index = build.set_group(gems=[{"name": "Summon Spectre"}], fullDPS=True)["index"]
    base = list(search.assumptions.mods or [])
    build.call("setAssumptions", mods=base, fields=[])
    data = models.anim_lengths()["monsters"]
    rows = {mid: data[mid][models.monster_skill_order(mid)[0]] for mid in OWN}
    before = {mid: _speed(build, index, mid) for mid in OWN}
    print("PROBE before", {m: (r["table_ms"], r["ms"]) for m, r in rows.items()}, before, flush=True)
    after = {}
    for mid in OWN:
        build.call("setMonster", index=index, id=mid)
        mods, notes = models.spectre_animation_mods(build.groups())
        assert len(mods) == 1 and mods[0]["group"] == index, (mid, mods)
        build.call("setAssumptions", mods=base + mods, fields=[])
        after[mid] = _speed(build, index, mid)
        build.call("setAssumptions", mods=base, fields=[])
    print("PROBE after", after, flush=True)
    assert after[WOLF][0] / before[WOLF][0] == pytest.approx(2.598, rel=0.01)  # (the Hungry Wolf's bite x2.60)
    for mid in OWN:
        ratio = rows[mid]["table_ms"] / rows[mid]["ms"]
        assert before[mid][0] > 0 and after[mid][0] == pytest.approx(before[mid][0] * ratio, rel=0.01), mid
        if before[mid][1] > 0:
            assert after[mid][1] == pytest.approx(before[mid][1] * ratio, rel=0.02), mid


def test_a_monster_without_an_attack_time_attacks_as_fast_as_its_animation_lasts(engine):
    """(U308, 30 Dec 2026) Five Spectres have attackTime 0 in the game's table: PoB gave them 30.3 attacks a second. Beside the
    Hungry Wolf (table 2250 ms, and 10% less Attack Speed of its own), which has the build's same speed bonuses."""
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    index = build.set_group(gems=[{"name": "Summon Spectre"}], fullDPS=True)["index"]
    held = models.monster_catalog()  # (MON1: the table also names those of 1.0's monsters, which older data lacks)
    times = {mid: row for mid, row in models.anim_lengths()["attack_times"].items() if mid in held}
    assert len(times) >= 5
    wolf = _speed(build, index, WOLF)[0] * 2.250 / 0.9
    got = {mid: _speed(build, index, mid)[0] for mid in times}
    print("PROBE U308", wolf, {mid.split("/")[-1]: (row["ms"], got[mid]) for mid, row in times.items()}, flush=True)
    for mid, row in times.items():
        if "Spearfisher" in mid:  # (PoB's data has none of its attacks, only its Spear Throw, a skill with a 6 s cooldown)
            assert 0 < got[mid] < 1
        else:
            assert got[mid] == pytest.approx(wolf / (row["ms"] / 1000), rel=0.01), mid
