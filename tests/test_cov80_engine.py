"""COV80 on real PoB: a Tamed Companion that is Chetza gives the bridge's minionSkillHit a hit and a speed for its
counted skill, and the bridge's groups name its monster. (E0, 25 Dec) 1.0.0 lines 733-737 took the beasts' innate
Corrupted Blood and Impale away, and the live 1.0.1 data holds neither on any monster (checked: Spectres.lua and
Minions.lua of the live overlay, "corrupted_blood_on_hit" / "impale_on_hit": 0 rows; the patch notes), so both models
give nothing here."""
from __future__ import annotations

import pytest

from tests.test_mechb49_engine import engine  # noqa: F401 (the module fixture)

from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

CHETZA = "Metadata/Monsters/Bird2/MutantBird2Minion1"


def test_a_chetza_companion_hits_and_has_no_corrupted_blood_of_its_own(engine):  # noqa: F811
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    beast = build.set_group(gems=[{"name": "Tamed Companion"}], fullDPS=True)["index"]
    build.call("setMonster", index=beast, id=CHETZA)
    group = next(g for g in build.groups() if g["index"] == beast)
    n, skill = next((n, s) for n, s in enumerate(group["skills"], 1) if s.get("minion") == CHETZA)
    innate = models.monster_innate_stats()
    assert not any(stat in row for row in innate.values() for stat in (*models.MONSTER_CB_STATS, models.MINION_IMPALE_CHANCE))
    counted, _ = models.counted_minion_skill(skill.get("id"), CHETZA)
    hit = build.call("minionSkillHit", index=beast, active=n, skill=counted)
    print("CHETZA", counted, hit)
    assert hit["AverageHit"] > 0 and hit["Speed"] > 0
    dps, mods, _ = models.minion_corrupted_blood_model(skill["name"], innate.get(CHETZA) or {}, hit, None, True, key=beast)
    assert dps == 0.0 and not mods


ASHAR = "Metadata/Monsters/MarakethSanctumTrial/Boss/Shakari/ShakariMinion1_"


def test_a_shakari_companion_has_no_impale_of_its_own(engine, monkeypatch):  # noqa: F811
    """1.0.0 line 733: the tamed Ashar deals added Chaos instead of Impaling: no impale_others row, under either rules
    (E0: the live data's Ashar has no Impale chance for the 0.5 reading to find)."""
    from builder.search import assumptions

    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    beast = build.set_group(gems=[{"name": "Tamed Companion"}], fullDPS=True)["index"]
    build.call("setMonster", index=beast, id=ASHAR)
    for rules in ("1.0", "0.5"):
        monkeypatch.setenv("POE2_RULES", rules)
        assert assumptions.minion_impale_sources(build) == []


def test_navira_models_lines_parse_in_pob(engine):  # noqa: F811
    """(COV80) Every line models.navira_model writes is one PoB parses (scaled from a magnitude of 1)."""
    mods, _, _ = models.navira_model(["Grants Skill: Navira's Well", "Grants Skill: Navira's Oasis"], 90.0,
                                     (0.5, "test"), main="Spark", es=100.0)
    lines = sorted({m["line"] for m in mods})
    assert len(lines) == 6
    for r in engine.call("parseLines", lines=lines)["results"]:
        assert r["supported"] and r["parsed"], r
