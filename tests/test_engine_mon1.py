"""MON1 (U325) through a real PoB engine: a monster's skills are numbered as models.monster_skill_order says, the monsters
1.0 added are rated, and a build that holds one is saved and loaded with it. Needs no game-data dump; boots one engine."""
from __future__ import annotations

import csv
import faulthandler
import math
import re
import time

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


def test_the_ranking_is_what_the_builds_full_dps_makes_of_each_monster(engine):
    """(MON1) The chooser ranks by CombinedDPS, a skill's damage over time in it. The build's own Full DPS says who is right:
    over monsters whose skill's two numbers differ, Full DPS goes with CombinedDPS, not with the hits alone."""
    ids = models.monster_candidates("spectreList")
    index = group(engine)
    t0 = time.perf_counter()
    first = engine.call("monsterRates", index=index, ids=ids)["rates"]
    t1 = time.perf_counter()
    rates = engine.call("monsterRates", index=index, ids=ids, skills=True)["rates"]
    print(f"PROBE MON1 {len(ids)} monsters by their first skill {t1 - t0:.1f} s, by every skill {time.perf_counter() - t1:.1f} s")
    for a, b in zip(first, rates):  # (the first skill's row is the monster's own numbers, not scored again)
        row = next(s for s in b["skills"] if s["index"] == b["skill"])
        assert row.get("CombinedDPS") == a.get("CombinedDPS") and row.get("TotalDPS") == a.get("TotalDPS"), b["name"]
    num = lambda s, k: float(s.get(k) or 0)  # noqa: E731
    burning = sorted(((r, s) for r in rates for s in r["skills"] if num(s, "CombinedDPS") > num(s, "TotalDPS") * 1.2 + 0.1),
                     key=lambda x: -num(x[1], "CombinedDPS"))[:12]
    plain = sorted(((r, s) for r in rates for s in r["skills"] if 0 < num(s, "CombinedDPS") <= num(s, "TotalDPS") * 1.0001),
                   key=lambda x: -num(x[1], "CombinedDPS"))[:6]
    assert burning and plain
    off = []
    for r, s in burning + plain:
        assert engine.call("setMonster", index=index, id=r["id"], skill=s["index"])["ok"] is True
        full = float(engine.call("stats", fields=["FullDPS"]).get("FullDPS") or 0)
        print(f"PROBE MON1 {r['name']}, {s.get('name')}: hits {num(s, 'TotalDPS'):.1f}, with damage over time "
              f"{num(s, 'CombinedDPS'):.1f}, the build's Full DPS {full:.1f}", flush=True)
        if abs(full - num(s, "CombinedDPS")) > abs(full - num(s, "TotalDPS")) + 1e-6:
            off.append((r["name"], s.get("name"), s.get("TotalDPS"), s.get("CombinedDPS"), full))
    assert not off, off


def test_an_ailment_the_build_has_stronger_already_adds_nothing(engine):
    """(MON1) Full DPS keeps the strongest Bleed, Ignite and Poison alone: a second Spectre's equal one is HeldDPS."""
    num = lambda s, k: float(s.get(k) or 0)  # noqa: E731
    index = group(engine)
    rates = engine.call("monsterRates", index=index, ids=models.monster_candidates("spectreList"), skills=True)["rates"]
    assert not [r["name"] for r in rates for s in r["skills"] if num(s, "HeldDPS") > num(s, "CombinedDPS") * 1.001]
    tried = held = 0
    for r, s in sorted(((r, s) for r in rates for s in r["skills"] if num(s, "CombinedDPS") > num(s, "TotalDPS") * 1.2 + 0.1),
                       key=lambda x: -num(x[1], "CombinedDPS"))[:8]:
        index = group(engine)
        assert engine.call("setMonster", index=index, id=r["id"], skill=s["index"])["ok"] is True
        second = engine.call("setGroup", gems=[{"name": GEM["spectreList"], "level": 20}], fullDPS=True)["group"]["index"]
        one = float(engine.call("stats", fields=["FullDPS"])["FullDPS"])
        row = engine.call("monsterRates", index=second, ids=[r["id"]], skills=True)["rates"][0]["skills"][s["index"] - 1]
        bare = float(engine.call("stats", fields=["FullDPS"])["FullDPS"])
        assert bare == pytest.approx(one)  # (rating leaves the build as it was)
        assert engine.call("setMonster", index=second, id=r["id"], skill=s["index"])["ok"] is True
        two = float(engine.call("stats", fields=["FullDPS"])["FullDPS"])
        print(f"PROBE MON1 a second {r['name']}: {s.get('name')} alone {num(s, 'CombinedDPS'):.1f} (hits {num(s, 'TotalDPS'):.1f}), "
              f"held {num(row, 'HeldDPS'):.1f}; Full DPS {one:.1f} -> {two:.1f}", flush=True)
        tried += 1
        held += num(row, "HeldDPS") > 0
    assert tried and held


def test_the_set_off_the_dying_and_the_corpse_skill_in_the_build(engine):
    """(MON1) Path of Building, with the tool's lines in: the set-off skill at its setter's time, the others at nothing."""
    data = models.anim_lengths()
    offered = models.monster_candidates("spectreList")
    known = lambda mid, sid: mid in offered and sid in models.monster_skill_order(mid)  # noqa: E731
    index = group(engine)
    bare_of = {r["id"]: r["skills"] for r in engine.call("monsterRates", index=index, ids=offered, skills=True)["rates"]}
    deals = lambda m, s: float(bare_of[m][models.monster_skill_order(m).index(s)].get("CombinedDPS") or 0) > 0  # noqa: E731
    pick = lambda how: next((m, s) for m, v in data["triggered"].items() for s, t in v.items()  # noqa: E731
                            if t["how"] == how and known(m, s) and not models.spectre_trigger_pair(m, s) and deals(m, s))
    corpse = next((m, s) for m in offered for s in models.monster_skill_order(m) if s in data["corpse_skills"])
    for mid, sid in (pick("by"), pick("at_most"), pick("death"), corpse):
        at = models.monster_skill_order(mid).index(sid) + 1
        assert engine.call("setMonster", index=index, id=mid, skill=at)["ok"] is True
        engine.call("setAssumptions", mods=[], fields=[])
        bare = engine.call("monsterRates", index=index, ids=[mid], skills=True)["rates"][0]["skills"][at - 1]
        mods, _ = models.spectre_stat_mods(engine.call("groups")["groups"])
        engine.call("setAssumptions", mods=mods, fields=[])
        got = engine.call("monsterRates", index=index, ids=[mid], skills=True)["rates"][0]["skills"][at - 1]
        want = models.monster_multipliers(mods)[index]
        print("PROBE MON1", mid.split("/")[-1], sid, bare, got, want, flush=True)
        assert float(bare["CombinedDPS"]) > 0  # (The Carnivorous Queen's pounce is damage over time alone)
        if want["Damage"] == 0:
            assert float(got.get("CombinedDPS") or 0) == 0
        elif want["Damage"] == 1 and not bare.get("Cooldown"):
            # (PoB rounds the speed's multiplier to 0.01, CalcOffence.lua: 0.13 for one use in 8 s; 4% at most on these skills)
            assert abs(float(got["Speed"]) / float(bare["Speed"]) - want["Speed"]) <= 0.005001 and want["Speed"] < 1
    engine.call("setAssumptions", mods=[], fields=[])


def test_the_exact_rating_is_the_number_the_build_gets(engine):
    """(MON1) monsterRates with `lines`: each skill with its own monster models' lines on the group is what Full DPS says once
    that monster is chosen and its lines are in. And the rating leaves the build, its lines too, as it was."""
    gem, full = "SummonSpectrePlayer", lambda: float(engine.call("stats", fields=["FullDPS"]).get("FullDPS") or 0)
    index = group(engine)
    bare = engine.call("monsterRates", index=index, ids=models.monster_candidates("spectreList"), skills=True)["rates"]
    guess = {r["id"]: r for r in models.monster_rates_in_game(bare, gem)}
    top = sorted(guess.values(), key=models.monster_top, reverse=True)
    cut = [r for r in top if any(m.get("modFlags") for by in models.monster_lines([r], gem, index, share=0).values()
                                 for rows in by.values() for m in rows)]
    ids = list(dict.fromkeys(r["id"] for r in [*top[:12], *cut[:6]]))
    lines = models.monster_lines([guess[i] for i in ids], gem, index, share=0)
    engine.call("setAssumptions", mods=next(rows for by in lines.values() for rows in by.values() if rows), fields=[])  # (a present
    # monster's lines on the group: taken out while the others are rated)
    before, t0 = full(), time.perf_counter()
    answer = engine.call("monsterRates", index=index, ids=ids, skills=True, lines=lines, tags=sorted(models.MONSTER_MODEL_TAGS))
    print(f"PROBE MON1 exact: {len(ids)} monsters, {sum(len(r['skills']) for r in answer['rates'])} skills in "
          f"{time.perf_counter() - t0:.2f} s")
    assert answer["lined"] is True and full() == pytest.approx(before)
    few = models.monster_lines([guess[i] for i in ids], gem, index)  # (the search's own question: the contenders alone)
    t0 = time.perf_counter()
    short = engine.call("monsterRates", index=index, ids=list(few), skills=True, lines=few, tags=sorted(models.MONSTER_MODEL_TAGS))
    print(f"PROBE MON1 exact, contenders: {len(few)} monsters, {sum(map(len, few.values()))} skills in {time.perf_counter() - t0:.2f} s")
    everyone = {(r["id"], s["index"]): s for r in answer["rates"] for s in r["skills"]}
    for r in short["rates"]:
        assert {str(s["index"]) for s in r["skills"]} == set(few[r["id"]])
        for s in r["skills"]:
            assert s == everyone[r["id"], s["index"]]
    tried = far = 0
    for r in answer["rates"]:
        for s in r["skills"]:
            engine.call("setMonster", index=index, id=r["id"], skill=s["index"])
            engine.call("setAssumptions", mods=lines.get(r["id"], {}).get(str(s["index"]), []), fields=[])
            got, said = full(), models.monster_skill_dps(s)
            about = models.monster_skill_dps(next(x for x in guess[r["id"]]["skills"] if x["index"] == s["index"]))
            if abs(about - got) > 0.05 * max(got, 0.1):
                far += 1
                print(f"PROBE MON1 {r['name']}, {s.get('name')}: estimate {about:.2f}, exact {said:.2f}, the build gets {got:.2f}",
                      flush=True)
            tried += 1
            assert said == pytest.approx(got, rel=1e-3, abs=0.02), (r["name"], s.get("name"))
    print(f"PROBE MON1 exact: {tried} skills agree with the build; the estimate is more than 5% off on {far}")
    engine.call("setAssumptions", mods=[], fields=[])
    assert tried > 12
