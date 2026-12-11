"""COV84 (10 Dec 2026) through a real PoB engine: models.spectre_animation_mods' Speed MORE on a spectre group's minion
moves a skill with its OWN animation from PoB's table time to the animation's length (an attack: the monster's
attackTime; a spell: its castTime), and a BASIC attack keeps PoB's table time (the manager's A67-112 ruling, 10 Dec
17:55). Boots one PoB engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

WOLF = "Metadata/Monsters/Wolves/Wolf1"  # (basic attack: table 2250 ms, rig 866 ms: kept at x1)
STATUE = "Metadata/Monsters/Wretches/StatueWretch"  # (BurdenedWretchSlam, an attack: table 2865 ms, rig 4800 ms)
KULEMAK = "Metadata/Monsters/LeagueAbyss/Fodder/PaleWalker2/KulemaksGraspSpectre"  # (a spell: castTime 1000, rig 2433)
COFFIN = "Metadata/Monsters/Wretches/CoffinWretch1"  # (a spell: castTime 2300 ms, rig 1500 ms: faster)
OWN = (STATUE, KULEMAK, COFFIN)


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


def test_a_spectres_own_animation_moves_its_rate_and_a_basic_attack_keeps_pobs(engine):
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    index = build.set_group(gems=[{"name": "Summon Spectre"}], fullDPS=True)["index"]
    base = list(search.assumptions.mods or [])
    build.call("setAssumptions", mods=base, fields=[])
    data = models.anim_lengths()["monsters"]
    rows = {mid: data[mid][models.monster_skill_lists()[mid][0][0]] for mid in (WOLF, *OWN)}
    before = {mid: _speed(build, index, mid) for mid in (WOLF, *OWN)}
    print("PROBE before", {m: (r["table_ms"], r["ms"]) for m, r in rows.items()}, before, flush=True)
    after = {}
    for mid in (WOLF, *OWN):
        build.call("setMonster", index=index, id=mid)
        mods, notes = models.spectre_animation_mods(build.groups())
        if mid == WOLF:
            assert mods == [] and notes[0]["value"] == "x1 (PoB's table time kept)", notes
        else:
            assert len(mods) == 1 and mods[0]["group"] == index, (mid, mods)
        build.call("setAssumptions", mods=base + mods, fields=[])
        after[mid] = _speed(build, index, mid)
        build.call("setAssumptions", mods=base, fields=[])
    print("PROBE after", after, flush=True)
    assert after[WOLF] == pytest.approx(before[WOLF])
    for mid in OWN:
        ratio = rows[mid]["table_ms"] / rows[mid]["ms"]
        assert before[mid][0] > 0 and after[mid][0] == pytest.approx(before[mid][0] * ratio, rel=0.01), mid
        if before[mid][1] > 0:
            assert after[mid][1] == pytest.approx(before[mid][1] * ratio, rel=0.02), mid
