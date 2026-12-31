"""MON1 (U325) through a real PoB engine: a monster's skills are numbered as models.monster_skill_order says, the monsters
1.0 added are rated, and a build that holds one is saved and loaded with it. Needs no game-data dump; boots one engine."""
from __future__ import annotations

import csv
import faulthandler
import math
import re

import pytest

from builder.pob import data10
from builder.search import models

GEM = {"spectreList": "Summon Spectre", "beastList": "Tamed Companion"}


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def lua_lines(engine, code: str) -> list[str]:
    return [line for line in engine.lua.run(code, "mon1_test")[0].decode("utf-8").split("\n") if line]


def group(engine, kind: str = "spectreList") -> int:
    engine.call("newBuild")
    return engine.call("setGroup", gems=[{"name": GEM[kind], "level": 20}], fullDPS=True, main=True)["group"]["index"]


def skill_names() -> dict[str, str]:
    text = "\n".join(data10.pob_data_file(f"Skills/{n}.lua").read_text(encoding="utf-8") for n in models.POB_SKILL_FILES)
    return dict(re.findall(r'^skills\["([^"]+)"\] = \{\n\tname = "([^"]*)"', text, re.M))


def added() -> list[str]:
    """The ids the program added (monsters.tsv), or [] over data made before it."""
    folder = data10.overlay_dir() if data10.active() else None
    path = folder / data10.MONSTERS_FILE if folder is not None else None
    if path is None or not path.is_file():
        return []
    with path.open(encoding="utf-8", newline="") as f:
        rows = [r["raised as"] or r["id"] for r in csv.DictReader(f, delimiter="\t") if r["verdict"] == "added"]
    return list(dict.fromkeys(rows))


def test_path_of_building_holds_the_skills_the_numbering_counts(engine):
    """pob_skill_ids reads PoB's files; these are the blocks and the monsters' lists PoB itself holds after loading them."""
    held = set(lua_lines(engine, 'local k = {} for id in pairs(data.skills) do k[#k + 1] = id end return table.concat(k, "\\n")'))
    mine = models.pob_skill_ids()
    lists = models.monster_skill_lists()
    listed = {s for skills, _ in lists.values() for s in skills} | {"MeleeAtAnimationSpeed"}
    assert listed & held == listed & mine and len(listed & held) > 200
    rows = lua_lines(engine, 'local k = {} for id in pairs(data.spectres) do k[#k + 1] = id .. "\\t" .. '
                             'table.concat(data.minions[id].skillList, "\\t") end return table.concat(k, "\\n")')
    pob = {r.split("\t")[0]: [s for s in r.split("\t")[1:] if s] for r in rows}
    assert pob == {mid: list(skills) for mid, (skills, _) in lists.items() if mid in pob} and len(pob) >= 600


def test_a_monsters_skills_have_path_of_buildings_numbers(engine):
    """Every monster whose unknown skills stand before a known one (they were misnumbered before MON1)."""
    lists, known, names = models.monster_skill_lists(), models.pob_skill_ids(), skill_names()
    moved = [mid for mid, (skills, _) in lists.items() if [s for s in skills if s in known]
             and any(a != b for a, b in zip([s for s in skills if s in known], skills))]
    assert len(moved) >= 100
    index = group(engine)
    rates = engine.call("monsterRates", index=index, ids=moved, skills=True)["rates"]
    wrong = {}
    for r in rates:
        got = [s.get("name") for s in r.get("skills") or []]
        want = [names[s] for s in models.monster_skill_order(r["id"])]
        if got != want:
            wrong[r["id"]] = (got, want)
    assert len(rates) == len(moved) and not wrong, list(wrong.items())[:5]


def test_every_monster_1_0_added_is_rated(engine):
    ids = added()
    if not ids:
        pytest.skip("the game data in force was made before the program (no monsters.tsv)")
    index = group(engine)
    rates = engine.call("monsterRates", index=index, ids=ids, skills=True)["rates"]
    assert [r["id"] for r in rates] == ids and len(ids) >= 200
    bad = [r for r in rates if r.get("reason") or not r.get("skills")
           or any(not math.isfinite(float(s.get("TotalDPS") or 0)) for s in r["skills"])]
    assert not bad, bad[:5]
    hitting = [r for r in rates if any(float(s.get("TotalDPS") or 0) > 0 for s in r["skills"])]
    assert len(hitting) >= 0.9 * len(ids), [r["name"] for r in rates if r not in hitting][:20]


@pytest.mark.parametrize("kind", sorted(GEM))
def test_a_build_with_an_added_monster_is_saved_and_loaded(engine, kind):
    ids = [m for m in models.monster_candidates(kind) if m in set(added())]
    if not ids:
        pytest.skip("the game data in force was made before the program (no monsters.tsv)")
    index = group(engine, kind)
    rates = engine.call("monsterRates", index=index, ids=ids, skills=True)["rates"]
    best = max(rates, key=lambda r: max(float(s.get("TotalDPS") or 0) for s in r["skills"]))
    skill = max(best["skills"], key=lambda s: float(s.get("TotalDPS") or 0))["index"]
    assert engine.call("setMonster", index=index, id=best["id"], skill=skill)["ok"] is True
    before = engine.call("stats", fields=["FullDPS"])["FullDPS"]
    xml = engine.call("exportXml")["xml"]
    assert before > 0 and f'id="{best["id"]}"' in xml
    engine.call("newBuild")
    engine.call("loadXml", xml=xml)
    held = next(s for g in engine.call("groups")["groups"] for s in g["skills"] if s.get("minion"))
    assert (held["minion"], held["minionSkill"]) == (best["id"], skill)
    assert engine.call("stats", fields=["FullDPS"])["FullDPS"] == pytest.approx(before, rel=1e-6)


def test_a_path_of_building_that_doesnt_know_the_monster_opens_the_build_without_it(engine):
    """What a player's own PoB does with a monster its list lacks (Build.lua 1150 / 1154 skip the id): the build opens, and the
    gem has no minion, so its DPS is missing there."""
    index = group(engine)
    known = models.monster_candidates("spectreList")[0]
    assert engine.call("setMonster", index=index, id=known)["ok"] is True
    xml = engine.call("exportXml")["xml"].replace(known, "Metadata/Monsters/Nowhere/Nobody")
    engine.call("newBuild")
    engine.call("loadXml", xml=xml)
    skill = next(s for g in engine.call("groups")["groups"] for s in g["skills"] if s["id"] == "SummonSpectrePlayer")
    assert not skill.get("minion")
    assert not engine.call("stats", fields=["FullDPS"]).get("FullDPS")


def test_the_engine_says_whether_the_chosen_skill_is_melee(engine):
    """(U327) Rage I to III give Rage on MELEE Hit: Assumptions.minion_rage_supports asks this of the monster's counted skill."""
    text = "\n".join(data10.pob_data_file(f"Skills/{n}.lua").read_text(encoding="utf-8") for n in models.POB_SKILL_FILES)
    types = {sid: set(re.findall(r"SkillType\.(\w+)", line)) for sid, line in
             re.findall(r'^skills\["([^"]+)"\] = \{\n.*?^\tskillTypes = \{(.*?)\}', text, re.M | re.S)}
    order = {m: models.monster_skill_order(m) for m in models.monster_candidates("spectreList")}
    melee = next(m for m, o in order.items() if "Melee" in types[o[0]])
    ranged = next(m for m, o in order.items() if "Attack" in types[o[0]] and "Melee" not in types[o[0]])
    engine.call("newBuild")
    index = engine.call("setGroup", gems=[{"name": GEM["spectreList"], "level": 20}, {"name": "Rage III"}], fullDPS=True,
                        main=True)["group"]["index"]
    for mid, want in ((melee, True), (ranged, False)):
        assert engine.call("setMonster", index=index, id=mid)["ok"] is True
        row = next(s for s in engine.call("activeSkills", supportStats=[models.RAGE_SUPPORT_STAT])["skills"] if s.get("summon"))
        assert row["supportStats"][models.RAGE_SUPPORT_STAT] == 5 and row["summon"]["spellTypes"]["melee"] is want, mid


def test_the_searchs_trial_of_a_rage_support_counts_the_spectres_rage(engine, monkeypatch):
    """(U327) A what-if reads Rage III on a Spectre as its Attack Speed alone; the real trial counts the Rage too."""
    from builder.data import GameData
    from builder.request.schema import BuildRequest
    from builder.search import state
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump for the data in force")
    monkeypatch.setattr(state, "GEM_RESCORE_SHARE", 1e9)  # (no share of a task's time holds a test's trials back)
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0, full=True)  # (Full DPS: a side group's damage counts)
    search.setup(quests=False)
    build = search.build
    index = build.set_group(gems=[{"name": "Summon Spectre"}], fullDPS=True)["index"]
    build.call("setMonster", index=index, id="Metadata/Monsters/Wolves/Wolf1")  # (its bite: a Melee attack)
    search.settle()
    build.refresh()
    assert build.objective.dps(build.stats) > 0, (build.score, build.stats.get("FullDPS"))
    rows = len(build.gem_rescore_log)
    cases = [{"group": index, "slot": 2, "gem": name} for name in ("Rage II", "Rage III")]
    real = [score for score, _ in build.gem_deltas(cases)]
    settle, build.gem_settle = build.gem_settle, None  # (the what-ifs alone)
    plain = [score for score, _ in build.gem_deltas(cases)]
    build.gem_settle = settle
    print("PROBE rage", build.score, plain, real, build.gem_rescore_log[rows:], flush=True)
    assert [r["gem"] for r in build.gem_rescore_log[rows:]] == ["Rage III"]
    assert real[0] == pytest.approx(plain[0], abs=1e-6)  # (one trial a group: the better tier's)
    assert real[1] > plain[1] + 1e-4 and real[1] > build.score
