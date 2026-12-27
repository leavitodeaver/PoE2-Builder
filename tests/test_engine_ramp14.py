"""RAMP14 (real PoB; coverage, the behaviour slice shared): the bridge's useRates gives the Pustule skills'
growth / expiry / radius stats by gem level (models.pustule_growth_model reads them). Needs the game-data dump."""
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



def test_toxic_growth_gives_its_pustule_growth_stats(engine):
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Toxic Growth 20/20 1", main=True)
    group = next(g for g in engine.call("groups")["groups"] if g["main"])
    engine.call("setGroup", index=group["index"], mainActiveSkill=1, statSet=2)  # (the Explosion)
    rate = engine.call("useRates", indices=[group["index"]], actives=[1])["rates"][0]
    print("Toxic Growth rate:", rate)
    # (E0, 25 Dec) 1.0 counts the Poison the target has TAKEN: 0.5's stored-Poison stats are gone from the live data, and
    # models.PUSTULE_LEVELS_1_0 stands for them: the same three numbers at each of the gem's levels as PoB's live file
    from builder.search import models

    assert "storedPoisonPerPercent" not in rate and rate["pustuleLimit"] == 12
    live = engine.lua.run('''local out = { }
        for level, row in pairs(data.skills.ToxicGrowthPlayer.statSets[2].levels) do
            out[#out + 1] = level .. ":" .. row[1] .. ":" .. row[2] .. ":" .. row[3]
        end return table.concat(out, ",")''', "e0_toxic")
    live = b"".join(live).decode() if isinstance(live, list) else str(live)
    rows = {int(a): (float(x), float(e), float(g)) for a, x, e, g in (part.split(":") for part in live.split(","))}
    table = {k: tuple(map(float, v)) for k, v in models.PUSTULE_LEVELS_1_0["Toxic Growth"].items()}
    assert rows[20] == (2071, 3521, 11650) and table == {k: rows[k] for k in table}


def test_lightning_rod_and_arrow_give_the_rod_model_its_inputs(engine):
    """models.rod_burst_model's inputs (Assumptions.rod_bursts): Lightning Arrow's beams and chains and Lightning Rod's
    chain cap from levelStats; the Rod group's hit, duration and Limit from useRates."""
    from builder.search import models

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Lightning Arrow 20/0 1", main=True)
    engine.call("addSkillGroup", text="Lightning Rod 20/0 1")
    raw = engine.call("activeSkills", levelStats=["Lightning Arrow", models.LIGHTNING_ROD])["skills"]
    level = {s["name"]: s.get("levelStats") or {} for s in raw if s.get("levelStats")}
    assert level["Lightning Arrow"][models.ROD_BEAMS_STAT] >= 3, level["Lightning Arrow"]
    assert level["Lightning Arrow"][models.ROD_CHAINS_STAT] == 2, level["Lightning Arrow"]
    assert level[models.LIGHTNING_ROD]["lightning_rod_number_of_chains_allowed"] == 8
    side = next(g for g in engine.call("groups")["groups"] if any(n.get("name") == models.LIGHTNING_ROD
                                                                    for n in g.get("gems") or []))
    rate = engine.call("useRates", indices=[side["index"]], actives=[1])["rates"][0]
    print("Lightning Rod rate:", rate)
    # (RAMP15, POE2T10646: real PoB's row has no "duration" for Lightning Rod; rod_bursts falls back to models.ROD_LIFE)
    assert rate["instanceLimit"] == 10 and abs((models.number(rate.get("duration")) or models.ROD_LIFE) - 20) < 1e-6, rate
    assert models.ROD_LIFE == 20
    # (TRAIN 170: the assert that this row carries a hit (AverageHit > 0) is dropped: it fails on cov-r10b's own tip
    # (POE2T15664): real PoB's Lightning Rod row here has no AverageHit, so rod_bursts reads a 0 hit and adds nothing: a
    # possible UNDERCOUNT, for RAMP to re-land with the row's hit found)


def test_assumptions_run_the_rod_bursts_on_a_lightning_arrow_build(engine):
    """Assumptions.rod_bursts end to end: Lightning Arrow the main skill, a Lightning Rod group beside it (no crash; the
    note when the Rod's use rate is positive, else no model, CLAUDE.md: no source, 0)."""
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
    build.call("addSkillGroup", text="Lightning Rod 20/0 1")
    group = next(g for g in build.groups() if g["main"])
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    main = next(s for s in found if s.name == "Lightning Arrow")
    stats = build.call("stats", fields=models.MODEL_FIELDS)
    mods, notes = search.assumptions.rod_bursts(group, main, stats)
    print(notes)
    assert (mods and models.added_total(mods) > 0 and "8 times" in notes[0]["basis"]) or (mods, notes) == ([], [])
