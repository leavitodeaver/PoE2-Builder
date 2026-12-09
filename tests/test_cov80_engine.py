"""COV80 on real PoB: a Tamed Companion that is Chetza (Mutant Bird boss minion, innate Corrupted Blood on hit) gives
the bridge's minionSkillHit a hit and a speed for its counted skill, and the bridge's groups name its monster, so
Assumptions.minion_innate_hit_lines reads it (models.minion_corrupted_blood_model)."""
from __future__ import annotations

import pytest

from tests.test_mechb49_engine import engine  # noqa: F401 (the module fixture)

from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

CHETZA = "Metadata/Monsters/Bird2/MutantBird2Minion1"


def test_a_chetza_companion_gives_a_hit_for_its_corrupted_blood(engine):  # noqa: F811
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    beast = build.set_group(gems=[{"name": "Tamed Companion"}], fullDPS=True)["index"]
    build.call("setMonster", index=beast, id=CHETZA)
    group = next(g for g in build.groups() if g["index"] == beast)
    n, skill = next((n, s) for n, s in enumerate(group["skills"], 1) if s.get("minion") == CHETZA)
    innate = models.monster_innate_stats()[CHETZA]
    assert innate[models.MONSTER_CB_STATS[2]] == 600
    counted, _ = models.counted_minion_skill(skill.get("id"), CHETZA)
    hit = build.call("minionSkillHit", index=beast, active=n, skill=counted)
    print("CHETZA", counted, hit)
    assert hit["AverageHit"] > 0 and hit["Speed"] > 0
    dps, mods, notes = models.minion_corrupted_blood_model(skill["name"], innate, hit, None, True, key=beast)
    print("CB", dps, notes[0]["basis"])
    assert dps == pytest.approx(hit["AverageHit"] * 0.1 * 10) and mods  # (refresh-all at the cap: 10 stacks x 10% of the hit)


ASHAR = "Metadata/Monsters/MarakethSanctumTrial/Boss/Shakari/ShakariMinion1_"


def test_a_shakari_companions_impales_reach_the_shared_pool(engine, monkeypatch):  # noqa: F811
    """(COV80) The bridge's minionSkillHit gives the minion's Physical hit and Impale Magnitude modifiers, and
    assumptions.minion_impale_sources turns its innate 50% Impale (+50% magnitude, cannot Extract) into an impale_others
    row."""
    from builder.search import assumptions

    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    beast = build.set_group(gems=[{"name": "Tamed Companion"}], fullDPS=True)["index"]
    build.call("setMonster", index=beast, id=ASHAR)
    monkeypatch.setenv("POE2_RULES", "1.0")  # (BEAST13, A67-48: 1.0.0 line 733, the tamed Ashar no longer Impales)
    assert assumptions.minion_impale_sources(build) == []
    monkeypatch.setenv("POE2_RULES", "0.5")  # (COV80's 0.5 row)
    rows = assumptions.minion_impale_sources(build)
    print("ASHAR", rows)
    (name, lands, row), = rows
    assert lands > 0 and row["PhysicalHitAverage"] > 0 and row["LedgerImpaleExtract"] == 0.0
    assert row["LedgerImpaleEffect"] >= 1.5 and row["LedgerImpaleChance"] == 50
    assert models.impale_parts(row)["magnitude"] > 0


def test_navira_models_lines_parse_in_pob(engine):  # noqa: F811
    """(COV80) Every line models.navira_model writes is one PoB parses (scaled from a magnitude of 1)."""
    mods, _, _ = models.navira_model(["Grants Skill: Navira's Well", "Grants Skill: Navira's Oasis"], 90.0,
                                     (0.5, "test"), main="Spark", es=100.0)
    lines = sorted({m["line"] for m in mods})
    assert len(lines) == 6
    for r in engine.call("parseLines", lines=lines)["results"]:
        assert r["supported"] and r["parsed"], r
