"""COV77 (real PoB): Shockchain Arrow's Rod stats reach Assumptions.rod_bursts through the bridge, and a Lightning Arrow
build with a Shockchain Arrow group gets the lodged-Rod bursts. Needs the game-data dump."""
from __future__ import annotations

import faulthandler

import pytest


@pytest.fixture(scope="module")
def engine():
    from builder.data import GameData

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def test_shockchain_arrow_gives_its_rod_chain_cap_and_row(engine):
    from builder.search import models

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Lightning Arrow 20/0 1", main=True)
    engine.call("addSkillGroup", text="Shockchain Arrow 20/0 1")
    raw = engine.call("activeSkills", levelStats=[models.SHOCKCHAIN_ROD])["skills"]
    level = next(s.get("levelStats") or {} for s in raw if s["name"] == models.SHOCKCHAIN_ROD and s.get("levelStats"))
    assert level["lightning_rod_number_of_chains_allowed"] == 8, level
    side = next(g for g in engine.call("groups")["groups"] if any(n.get("name") == models.SHOCKCHAIN_ROD
                                                                    for n in g.get("gems") or []))
    rate = engine.call("useRates", indices=[side["index"]], actives=[1])["rates"][0]
    print("Shockchain Arrow rate:", rate)
    # (no bow in a new build: PoB's hit is 0 here, so only the row's shape is pinned; RAMP14's own pin fails the same)
    assert rate.get("name") == models.SHOCKCHAIN_ROD and rate.get("instanceLimit") == 10, rate


def test_assumptions_count_shockchain_rods_on_a_lightning_arrow_build(engine):
    from builder.request.schema import BuildRequest
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Shockchain Arrow 20/0 1")
    group = next(g for g in build.groups() if g["main"])
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    main = next(s for s in found if s.name == "Lightning Arrow")
    stats = build.call("stats", fields=models.MODEL_FIELDS)
    mods, notes = search.assumptions.rod_bursts(group, main, stats)
    print(notes)
    # (R101-74: a Shockchain rod has no damage of its own, so with no Lightning Rod group Lightning Arrow's chains to
    # Shockchain's rods give no headline burst: no model)
    assert (mods, notes) == ([], [])


def test_a_shockchain_arrow_main_scores_its_own_rods_from_its_shocked_share(engine):
    from builder.request.schema import BuildRequest
    from builder.search import models
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    payload = make_payload(BuildRequest(main_skill="Shockchain Arrow", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Shockchain Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = next(g for g in build.groups() if g["main"])
    main = next(models.Skill.of(s) for s in build.call("activeSkills")["skills"]
                if not s["disabled"] and s["name"] == models.SHOCKCHAIN_ROD)
    sets = build.call("setRates", index=group["index"], active=group.get("mainActiveSkill") or 1,
                      without=models.clean_rows(models.SHOCK_SETS[main.name][3]))["sets"]
    print(sets)
    assert {"Projectile", "Shockwave"} <= {x.get("label") for x in sets}
    mods, notes = search.assumptions.shockchain_rods(main, sets, 0.5, "t")
    print(notes)
    assert mods and models.added_total(mods) > 0 and "Shockwave" in notes[0]["basis"]
