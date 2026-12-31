"""FIX2, U326 on the real Path of Building: the DPS a monster is ranked by is the DPS the build then gets from it (to within
what the boss's armour makes of a line that changes its damage a hit)."""
from __future__ import annotations

import faulthandler
import time

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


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


@pytest.fixture(scope="module")
def search(engine):
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    got = Search(engine, None, payload, skeleton.as_dict(), 0)
    got.setup(quests=False)
    return got


@pytest.mark.parametrize("gem, gem_id, kind", [("Summon Spectre", "SummonSpectrePlayer", "spectreList"),
                                               ("Tamed Companion", "SummonBeastPlayer", "beastList")])
def test_a_monster_is_ranked_by_what_the_build_gets(search, gem, gem_id, kind):
    build, assume = search.build, search.assumptions
    index = build.set_group(gems=[{"name": gem}], fullDPS=True)["index"]
    base = [m for m in assume.mods or [] if m.get("tag") not in models.MONSTER_MODEL_TAGS]
    build.call("setAssumptions", mods=base, fields=[])
    try:
        check_ranking(build, assume, index, gem_id, kind, base)
    finally:  # (the next test asks what the search chooses: no group of this one may hold the Spirit)
        build.call("setAssumptions", mods=base, fields=[])
        build.remove_group(index)
        build.call("syncMonsters")


def check_ranking(build, assume, index, gem_id, kind, base):
    ids = models.monster_candidates(kind)
    t0 = time.perf_counter()
    bare = build.call("monsterRates", index=index, ids=ids)["rates"]
    t1 = time.perf_counter()
    every = build.call("monsterRates", index=index, ids=ids, skills=True)["rates"]
    t2 = time.perf_counter()
    args = (gem_id, *assume.monster_model_args())
    game, game_every = (models.monster_rates_in_game(x, *args) for x in (bare, every))
    t3 = time.perf_counter()
    order = lambda rows: [r["id"] for r in sorted(rows, key=lambda r: -float(r.get("CombinedDPS") or 0))]  # noqa: E731
    best = {r["id"]: max((float(s.get("TotalDPS") or 0) for s in r.get("skills") or []), default=0.0) for r in game_every}
    by_best = sorted(best, key=lambda m: -best[m])
    name = {r["id"]: r["name"] for r in every}
    print(f"PROBE U326 {kind}: {len(ids)} rated in {t1 - t0:.1f} s, with every skill {t2 - t1:.1f} s, models {t3 - t2:.2f} s")
    print("PROBE U326 the first 12 by PoB's numbers:", [name[m] for m in order(bare)[:12]])
    print("PROBE U326 the first 12 in the game     :", [name[m] for m in order(game)[:12]])
    print("PROBE U326 the first 12 by their best   :", [(name[m], round(best[m], 1)) for m in by_best[:12]], flush=True)
    # the first five of each list, every skill: rated against what the build then gets
    pairs = 0
    for mid in dict.fromkeys(order(bare)[:5] + order(game)[:5] + by_best[:5]):
        row = next(r for r in game_every if r["id"] == mid)
        for s in row["skills"]:
            if not s.get("TotalDPS"):
                continue
            build.call("setMonster", index=index, id=mid, skill=s["index"])
            mods = [m for m in models.spectre_stat_mods(build.groups(), assume.monster_model_args()[0], None,
                                                        *assume.monster_model_args()[1:])[0]
                    if m.get("type") == "MORE" and m.get("group") == index]
            build.call("setAssumptions", mods=base + mods, fields=[])
            got = build.call("monsterRates", index=index, ids=[mid], skills=True)["rates"][0]
            now = float(got["skills"][s["index"] - 1]["TotalDPS"])
            # (a Damage line x: a bigger physical hit loses less to armour, so the build gets x to x^2, the ranking says x)
            x = models.monster_multipliers(mods).get(index, {}).get("Damage", 1.0)
            low, high = sorted((1.0, x))
            assert low * 0.99 <= now / s["TotalDPS"] <= high * 1.01, (name[mid], x, now, s)
            if x != 1.0:
                print(f"PROBE U326 {name[mid]}, {s.get('name')}: Damage x{x:.3f}, ranked {s['TotalDPS']:.1f}, the build gets {now:.1f}")
            assert got["skill"] == s["index"]
            # (rated again with its lines installed: taken out once, so the same)
            again = models.monster_rates_in_game([got], *args, installed=models.monster_multipliers(mods).get(index))[0]
            assert again["skills"][s["index"] - 1]["TotalDPS"] == pytest.approx(now, rel=0.01), (name[mid], s)
            pairs += 1
        build.call("setAssumptions", mods=base, fields=[])
    assert pairs >= 5


def test_the_search_still_chooses_and_says_how(search):
    build, assume = search.build, search.assumptions
    index = build.set_group(gems=[{"name": "Tamed Companion"}], fullDPS=True)["index"]
    assert assume.choose_monsters() is True
    skill = next(s for g in build.groups() if g["index"] == index for s in g["skills"] if s.get("id") == "SummonBeastPlayer")
    assert skill["minion"] and assume.monster_notes[0]["entry"] == models.MONSTER_ENTRY
    print("PROBE U326 chosen:", assume.monster_notes[0]["label"], assume.monster_notes[0]["value"], flush=True)
    assert "beast_lines" not in assume.__dict__
    assert assume.choose_monsters() is False
    build.remove_group(index)
