"""MON1 (U325): the monsters 1.0 added are found in the game's own tables by a program, offered as Spectres and beasts to tame,
and a monster's skills are numbered as Path of Building numbers them."""

import re
from pathlib import Path

import pytest

from builder import rules10
from builder.pob import data10
from builder.search import models

TOOLS = Path(__file__).resolve().parents[1] / "tools" / "pbexport"
SPECTRE, BEAST = "SummonSpectrePlayer", "SummonBeastPlayer"
SIRO = "Metadata/Monsters/GemlingPetMiniboss/GemlingBossMinion2"
VERMIN_LORD = "Metadata/Monsters/RatKing/RatKingMinion"
CHIMERA = "Metadata/Monsters/Conquerors/Vampire/ChimeraEliteConquerorsWILDWOOD"
ULVANG = "Metadata/Monsters/Werewolves/Conquerors/WerewolfProwlerLANDMARK"


@pytest.fixture(autouse=True)
def live_rules(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert rules10.on()


def lua(mid: str, name: str, category: str, places: str = "", skills: str = '"MeleeAtAnimationSpeed"') -> str:
    return (f'minions["{mid}"] = {{\n\tname = "{name}",\n\tmonsterCategory = "{category}",\n\tattackRange = 11,\n'
            f'\tspawnLocation = {{\n{places}\t}},\n\tskillList = {{ {skills} }},\n}}\n')


SAMPLE = (lua(SIRO, "Siro, the Tortured Beast", "Beast") + lua(VERMIN_LORD, "The Rabid King", "Beast")
          + lua(CHIMERA, "Sanguar Chimera", "Beast") + lua(ULVANG, "Ulvang, the Frost Claw", "Beast")
          + lua("Metadata/Monsters/SoulSiphon/Soot", "Soot Weaver", "Humanoid", '\t\t"The Undercroft (Act 4)",\n')
          + lua("Metadata/Monsters/Nowhere/Nobody", "Nobody", "Beast"))


def evidence() -> list[list[str]]:
    lines = (TOOLS / "monster_places.txt").read_text(encoding="utf-8").splitlines()
    return [line.split("\t") for line in lines if line and not line.startswith("#")]


def test_the_two_unique_beasts_of_1_0_need_the_natural_order():
    """1.0.0: "Added two new Unique Tamed Beast companions that can be Tamed after allocating The Natural Order"."""
    cat = models.monster_catalog(SAMPLE)
    for mid in (SIRO, VERMIN_LORD):
        assert mid not in models.monster_candidates("beastList", catalog=cat)
        assert mid not in models.monster_candidates("spectreList", catalog=cat)
        assert mid in models.monster_candidates("beastList", True, cat)
        assert "The Natural Order" in models.monster_source_label(mid, cat)[0]


def test_monsters_without_a_pack_are_offered_on_the_patch_notes_word_and_no_others():
    cat = models.monster_catalog(SAMPLE)
    for kind in ("beastList", "spectreList"):
        got = models.monster_candidates(kind, catalog=cat)
        assert CHIMERA in got and ULVANG in got and "Metadata/Monsters/Nowhere/Nobody" not in got
    assert "Metadata/Monsters/SoulSiphon/Soot" in models.monster_candidates("spectreList", catalog=cat)
    assert "Crimson Wildwood" in models.monster_source_label(CHIMERA, cat)[0]
    assert "patch notes" in models.monster_source_label(ULVANG, cat)[0]


def test_a_monster_the_game_bans_is_not_offered_though_path_of_building_lists_it():
    """0.2.0: "Monsters spawned from Strongboxes can no longer be Spectred"; PoB's list still names one of them."""
    cat = models.monster_catalog()
    assert models.MONSTER_BANNED <= set(cat)
    for mid in models.MONSTER_BANNED:
        assert all(mid not in models.monster_candidates(kind, True) for kind in ("beastList", "spectreList", "undead"))
        assert "no longer lets a player" in models.monster_source_label(mid)[0]
    assert "Metadata/Monsters/LeagueAbyss/Fodder/PaleWalker3/KulemaksClutchSpectre" in models.monster_candidates("spectreList")


def test_the_exports_evidence_file_and_the_searchs_lists_name_the_same_monsters():
    rows = evidence()
    assert len(rows) >= 5 and all(len(r) == 4 and r[2] in ("HIGH", "MEDIUM", "LOW") and len(r[3]) > 40 for r in rows)
    for pattern, place, _, _ in rows:
        path = pattern.replace("%a+", "Chimera").replace("^", "").replace("$", "")  # (one id the pattern matches)
        path = path.replace("_*", "").replace("%d?", "2").replace("[a-z]", "n")
        if place == "The Natural Order":
            assert path in models.UNIQUE_BEASTS, path
        else:
            assert any(re.search(p, path) for _, p, _ in models.MONSTER_NOTED), path
    assert len(models.MONSTER_NOTED) == len({place for _, place, _, _ in rows if place != "The Natural Order"})


def test_a_monsters_skills_are_numbered_without_those_path_of_building_doesnt_know():
    lists = {"m": (["Unknown1", "Slam", "Unknown2", "Bite"], 1.0), "none": (["Unknown1"], 1.0)}
    known = frozenset({"Slam", "Bite", "MeleeAtAnimationSpeed"})
    assert models.monster_skill_order("m", lists, known) == ["Slam", "Bite"]
    assert models.monster_skill_order("none", lists, known) == ["MeleeAtAnimationSpeed"]  # (createMinionSkills' stand-in)
    assert models.monster_skill_order("no such monster", lists, known) == []
    assert models.pob_skill_ids('skills["A"] = {\n\tskills["no"] = 1\n}\nskills["B"] = {\n') == {"A", "B"}


def test_the_chosen_skill_of_a_group_is_path_of_buildings():
    """Every monster of the list in force whose unknown skills stand before a known one: skill 1 is the first KNOWN one."""
    lists, known = models.monster_skill_lists(), models.pob_skill_ids()
    moved = [mid for mid, (skills, _) in lists.items() if [s for s in skills if s in known]
             and any(a != b for a, b in zip([s for s in skills if s in known], skills))]
    assert len(moved) >= 100  # (104 of game-27643583's 611)
    for mid in moved:
        own = [s for s in lists[mid][0] if s in known]
        groups = [{"index": n, "enabled": True, "skills": [{"id": SPECTRE, "name": "Spectre", "minion": mid, "minionSkill": n}]}
                  for n in range(1, len(own) + 2)]
        assert [(g[0], g[3]) for g in models.spectre_groups(groups)] == list(enumerate(own, 1)), mid


def test_the_regeneration_runs_the_program_after_the_new_skills_and_from_pobs_own_lists():
    text = (TOOLS / "regen_pob_data.py").read_text(encoding="utf-8")
    pre = re.search(r"pre = \[\] if a\.no_stubs else \[(.*)\]", text).group(1)
    assert pre.index("stub_new_skills.lua") < pre.index("stub_new_monsters.lua")
    assert 'MON1_LEAGUE_PLACES=str(TOOLS / "monster_places.txt")' in text
    assert '"src/Export/Skills", "src/Export/Minions"]' in text


def test_the_list_of_reasons_goes_out_with_the_data(tmp_path, monkeypatch):
    monkeypatch.setattr(data10, "OUT_DIR", tmp_path / "out")
    src, pob = tmp_path / "work" / "src", tmp_path / "pob"
    (src / "Data").mkdir(parents=True)
    (pob / "src" / "Data").mkdir(parents=True)
    (src / "Data" / "Spectres.lua").write_text("new", encoding="utf-8")
    (src.parent / data10.MONSTERS_FILE).write_text("id\tname\n", encoding="utf-8")
    out = data10.publish(src, "game-1", {}, pob, make_current=False)
    assert (out / data10.MONSTERS_FILE).read_text(encoding="utf-8") == "id\tname\n"


def in_force() -> list[list[str]]:
    folder = data10.overlay_dir()
    path = folder / data10.MONSTERS_FILE if folder is not None else None
    if path is None or not path.is_file():
        pytest.skip("the game data in force was made before the program (no monsters.tsv)")
    return [line.split("\t") for line in path.read_text(encoding="utf-8").splitlines()[1:]]


def test_every_monster_the_program_added_is_in_the_list_and_offered():
    rows = in_force()
    monsters = [r for r in rows if r[2] != "skill"]
    added = {r[5] or r[0] for r in monsters if r[3] == "added"}
    cat = models.monster_catalog()
    assert len(added) >= 200 and added <= set(cat)  # (248 on game 27643583)
    offered = set(models.monster_candidates("spectreList")) | set(models.monster_candidates("beastList", True))
    assert added <= offered, sorted(added - offered)[:5]
    assert {SIRO, VERMIN_LORD, CHIMERA, ULVANG} <= added
    for r in monsters:  # (what can't be had has its reason, and what stays out for its place says so)
        assert r[3] in ("in PoB's list", "added") or r[4], r
    assert {r[3] for r in monsters} == {"in PoB's list", "added", "alike", "no known place", "no"}


def test_a_monsters_own_ban_decides_before_the_form_it_is_raised_as():
    """0.4.0: "The Frozen Mandibles monster can once again no longer be bound"; SpectreOverrides still has its row."""
    rows = {r[0]: r for r in in_force() if r[2] != "skill"}
    assert rows["Metadata/Monsters/NettleAnt/NettleAntInterlude"][3] == "no"
    boxes = [r for i, r in rows.items() if "Strongbox" in i and i not in models.MONSTER_BANNED]
    assert len(boxes) >= 150 and {r[3] for r in boxes} == {"no"}  # (196 on game 27643583)
    flagged = {i for i, r in rows.items() if r[3] == "in PoB's list" and "NotSpectre" in r[4]}
    assert flagged == models.MONSTER_BANNED


def test_the_campaigns_one_time_rares_are_offered_but_not_their_minions_or_allies():
    """0.3.0b: "One-time Rare Monsters found in the Campaign ... when used as tamed beasts, or spectres"; 1.0.0c places The
    Carnivorous Queen in Infested Barrens. The id marks them; Ulvang's wolves and the Maraketh ally carry the mark inside theirs."""
    rows = {r[0]: r for r in in_force() if r[2] != "skill"}
    queen = "Metadata/Monsters/AntCarrierMonster/AntCarrierLANDMARK__"
    assert queen in models.monster_candidates("beastList") and models.monster_source_label(queen)[1] == "HIGH"
    assert "Infested Barrens" in models.monster_source_label(queen)[0]
    rares = {i for i, r in rows.items() if r[3] == "added" and r[4].startswith("a one-time Rare")}
    assert len(rares) >= 15 and rares <= set(models.monster_candidates("spectreList"))
    assert all("patch notes" in models.monster_source_label(i)[0] for i in rares)
    for mid in ("Metadata/Monsters/Werewolves/Conquerors/WerewolfProwlerLANDMARKMinion",
                "Metadata/Monsters/MarakethWarriors/MarakethWarriorSquare_LandmarkAlly"):
        assert rows[mid][3] == "no known place", rows[mid]


def test_no_skill_was_added_that_an_older_monster_has():
    """A block for a skill an older monster holds would move that monster's skill numbers, and so what a saved build chose."""
    rows = in_force()
    new = {r[0] for r in rows if r[3] == "skill added"}
    added = {r[5] or r[0] for r in rows if r[3] == "added"}
    assert len(new) >= 300 and new <= models.pob_skill_ids()
    for mid, (skills, _) in models.monster_skill_lists().items():
        assert mid in added or not new & set(skills), mid


def test_every_skill_added_has_a_name_the_guide_can_print():
    """(358 of them have none in the game: the guide would name the monster's attack with nothing)"""
    names = models.spectre_skill_names()
    new = {r[0] for r in in_force() if r[3] == "skill added"}
    assert not [sid for sid in new if re.fullmatch(r"\w+", sid) and "_" not in sid and not names[sid].strip()]
    assert names["GSTwilightOverseerHolyFireRain"] == "Twilight Overseer Holy Fire Rain"
    assert names["MonsterSplitArrow"] == "Split Arrow"  # (the game's own name stays)


def test_a_monster_that_shoots_or_casts_gains_no_rage_on_melee_hit():
    """(U327, an overcount) Rage I to III fit a Spectre's or a tamed beast's gem whatever its monster does; the Rage comes on
    MELEE Hit (gain_x_rage_on_melee_hit)."""
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions

    def row(name, group, types, **more):
        return {"name": name, "group": group, "summon": {"limit": 1, **({"spellTypes": types} if types else {})},
                "supportStats": {models.RAGE_SUPPORT_STAT: 5, models.RAGE_SUPPORT_SPEED: 10}, **more}

    rows = [row("Spectre: Wolf", 1, {"spell": False, "melee": True}), row("Spectre: Archer", 2, {"spell": False, "melee": False}),
            row("Spectre: Seer", 3, {"spell": True, "melee": False}), row("Spectre: Old", 4, None),
            row("Summon Squire", 5, {"spell": True, "melee": False}, copySupportStats={models.RAGE_SUPPORT_STAT: 5})]
    answers = {"activeSkills": {"skills": rows}, "stats": {"Minion.Speed": 2.0, "Minion.HitChance": 50.0},
               "useRates": {"rates": [{"index": n, "minionSpeed": 1.5} for n in range(2, 6)]}}
    build = SimpleNamespace(call=lambda method, **args: answers[method], main_group=lambda: {"index": 1})
    got = Assumptions.minion_rage_supports(SimpleNamespace(build=build), None)
    assert got == {("Spectre: Wolf", 1): (5.0, 1.0, 10.0), ("Spectre: Old", 4): (5.0, 1.5, 10.0),  # (an answer without types: as before)
                   ("Summon Squire", 5): (5.0, 1.5, 10.0)}  # (his socketed skill's own supports: judged by its own types)


def chosen(mid: str, sid: str, gem: str = "SummonSpectrePlayer") -> list[dict]:
    return [{"index": 3, "skills": [{"id": gem, "name": "Spectre: X", "minion": mid,
                                     "minionSkill": models.monster_skill_order(mid).index(sid) + 1}]}]


SHRIEKER, CRAWLER = "Metadata/Monsters/CaveDweller/CaveDweller", "Metadata/Monsters/VaalConstructs/Skitterbot/VaalConstructSkitterbot"
BLOATER, PALE = "Metadata/Monsters/Cenobite/CenobiteBloater/CenobiteBloater", "Metadata/Monsters/LeagueHellscape/PaleFaction/HellscapePaleElite1_"
PRIEST = "Metadata/Monsters/VaalMonsters/Living/BloodPriests/VaalBloodPriestMale"


def test_a_skill_that_another_sets_off_goes_as_often_as_that_one():
    """(an overcount) Path of Building gives an Impact, an explosion, a death blast one use a second, and they topped the ranking."""
    for mid, sid, every, sure in ((SHRIEKER, "GSCaveDwellerSuperProjectile", 8.0, "MEDIUM-LOW"),
                                  (CRAWLER, "GSVaalConstructSkitterbotGrenadeExplode", 4.0, "LOW")):
        mods, notes = models.spectre_animation_mods(chosen(mid, sid))
        assert [(m["name"], m["type"], m["group"]) for m in mods] == [("Speed", "MORE", 3)], mid
        assert mods[0]["value"] == pytest.approx((1.0 / every - 1) * 100) and notes[0]["confidence"] == sure
    mods, notes = models.spectre_animation_mods(chosen(BLOATER, "GSCenobiteBloaterOnDeath"))
    assert [(m["name"], m["type"], m["value"]) for m in mods] == [("Damage", "MORE", -100.0)] and "dies" in notes[0]["value"]
    assert models.spectre_animation_mods(chosen(BLOATER, "GSCenobiteBloaterOnDeath"), {models.ANIM_ENTRY}) == ([], [])


def test_a_pair_the_trigger_model_times_is_not_timed_twice():
    sid = "GSHellscapePaleEliteBoltImpact"
    assert models.spectre_trigger_pair(PALE, sid) and sid in models.anim_lengths()["triggered"][PALE]
    assert not models.spectre_trigger_pair(SHRIEKER, "GSCaveDwellerSuperProjectile")
    assert not [m for m in models.spectre_animation_mods(chosen(PALE, sid))[0] if m["name"] == "Speed"]
    assert [m for m in models.spectre_trigger_mods(chosen(PALE, sid))[0] if m["name"] == "Speed"]


def test_a_monsters_detonate_dead_goes_by_the_builds_corpses():
    groups = chosen(PRIEST, "VaalBloodPriestDetonateDead")
    seconds = models.anim_lengths()["monsters"][PRIEST]["VaalBloodPriestDetonateDead"]["ms"] / 1000
    for corpses, more in ((0.0, -100.0), (0.1, -100.0 * (1 - 0.1 * seconds)), (50.0, None)):
        mods, notes = models.spectre_corpse_mods(groups, corpses=corpses)
        assert [m["value"] for m in mods] == ([pytest.approx(more)] if more is not None else []) and len(notes) == 1
    assert models.spectre_corpse_mods(groups, {models.SPECTRE_ENTRY}) == ([], [])
    assert models.spectre_corpse_mods(chosen(SHRIEKER, "GSCaveDwellerSuperProjectile")) == ([], [])
    bare = [{"id": PRIEST, "skills": [{"index": groups[0]["skills"][0]["minionSkill"], "TotalDPS": 100.0, "Speed": 0.8}]}]
    rated = lambda n: models.monster_rates_in_game(bare, "SummonSpectrePlayer", corpses=n)[0]["skills"][0]["TotalDPS"]  # noqa: E731
    assert rated(0.0) == 0.0 < rated(0.1) < rated(50.0)


def priestess() -> str:
    return next(m for m in models.monster_catalog() if m.endswith("/VaalBloodPriestFemale"))


def test_a_monsters_damage_over_time_counts_while_it_is_up():
    """(an overcount) Path of Building counts a Soulrend that lasts half a second, used every 3.5 s, as never stopping."""
    mid, sid, info = priestess(), "VaalBloodPriestSoulrend", models.spectre_dot_info()
    assert info[sid] == {"seconds": 0.5, "cooldown": 0.0, "cast": 3.7}
    share = 0.5 / (models.anim_lengths()["monsters"][mid][sid]["ms"] / 1000)
    mods, notes = models.spectre_stat_mods(chosen(mid, sid))
    line = [m for m in mods if m.get("modFlags") == ["Dot"]]
    assert [(m["name"], m["type"], m["group"], m["minion"], m["tag"]) for m in line] == [
        ("Damage", "MORE", 3, True, models.ANIM_ENTRY)]
    assert line[0]["value"] == pytest.approx(-100 * (1 - share), abs=0.01) and any("uptime" in n["label"] for n in notes)
    assert models.monster_multipliers(mods)[3]["Dot"] == pytest.approx(share, abs=1e-4)
    # the ranking: that share of its own damage over time, all of the rest (an ailment)
    at = models.monster_skill_order(mid).index(sid) + 1
    row = {"index": at, "TotalDPS": 10.0, "CombinedDPS": 115.0, "OwnDot": 100.0, "Speed": 1 / 3.7}
    got = models.monster_rates_in_game([{"id": mid, "skills": [row]}], "SummonSpectrePlayer")[0]["skills"][0]
    assert got["CombinedDPS"] == pytest.approx(got["TotalDPS"] + 100 * share + 5.0, rel=1e-3) and got["pobCombined"] == 115.0
    # one that is used again before it ends, one that isn't, one its cooldown holds, one that goes off on death, one without a duration
    data = {"monsters": {mid: {sid: {"ms": 400, "table_ms": 1000}}}}
    rule = lambda d, i, **kw: [m["value"] for m in models.spectre_dot_mods(chosen(mid, sid), data=d, info=i, **kw)[0]]  # noqa: E731
    assert rule(data, info, pace={3: 2.5}) == [] and rule(data, info) == [-50.0]
    assert rule({}, {sid: {"seconds": 2.0, "cooldown": 8.0, "cast": None}}) == [-75.0]
    assert rule({"triggered": {mid: {sid: {"how": "death", "table_ms": 1000}}}}, info) == [] and rule(data, {}) == []
    assert models.spectre_dot_mods(chosen(mid, sid), {models.ANIM_ENTRY}) == ([], [])


def chooser(monkeypatch, pool: dict[str, list[dict]], mods: list[dict] = ()):
    """An Assumptions over a one-group build whose engine rates `pool` ({monster: its skills' rows})."""
    from builder.search.assumptions import Assumptions

    calls = []

    class B:
        ctx = objective = None

        def groups(self):
            return [{"index": 1, "enabled": True, "gems": [], "skills": [{"id": "SummonSpectrePlayer", "name": "Summon Spectre"}]}]

        def call(self, method, **kw):
            calls.append((method, kw))
            if method == "monsterRates":
                return {"rates": [{"id": i, "name": i, "spiritFlat": 10.0, "skill": 1, **pool[i][0],
                                   "skills": [{"index": k + 1, "name": f"skill {k + 1}", **row} for k, row in enumerate(pool[i])]}
                                  for i in kw["ids"]]}
            return {"Spirit": 100.0, "SpiritUnreserved": 50.0} if method == "stats" else {}

    monkeypatch.setattr(models, "monster_candidates", lambda kind, natural=False, catalog=None: list(pool))
    monkeypatch.setattr(models, "monster_source_label", lambda mid, catalog=None: ("placed", "HIGH"))
    a = Assumptions.__new__(Assumptions)
    a.build, a.mods, a.monster_choices, a.monster_picked, a.monster_short, a.monster_rated = B(), list(mods), {}, set(), {}, {}
    a.monster_notes, a.monster_seen = [], False
    monkeypatch.setattr(a, "choose_beast_mods", lambda beasts, notes=None: False, raising=False)
    monkeypatch.setattr(a, "spread_boss_radius", lambda: 1.0, raising=False)
    return a, calls


def test_the_shortlist_goes_by_each_monsters_best_skill(monkeypatch):
    """(an undercount) By the first skill alone, a monster whose strong skill stands second never reached the shortlist."""
    dealt = lambda n, over_time=0.0: {"TotalDPS": n, "CombinedDPS": n + over_time, "Speed": 1.0}  # noqa: E731
    pool = {f"plain{k}": [dealt(100.0 + k)] for k in range(20)}
    pool["late"] = [dealt(0.0), dealt(50.0), dealt(300.0)]  # (its first skill deals nothing)
    a, calls = chooser(monkeypatch, pool)
    assert a.choose_monsters() is True
    assert [kw for m, kw in calls if m == "setMonster"] == [{"index": 1, "active": 1, "id": "late", "skill": 3}]
    assert len([1 for m, _ in calls if m == "monsterRates"]) == 2 and a.monster_notes[0]["value"] == "300.0 DPS"
    pool["burner"] = [dealt(10.0), dealt(0.0, 400.0)]  # (its second skill is all damage over time: the build counts that too)
    a, calls = chooser(monkeypatch, pool)
    assert a.choose_monsters() is True
    assert [(kw["id"], kw["skill"]) for m, kw in calls if m == "setMonster"] == [("burner", 2)]
    pool["burner"][1]["HeldDPS"] = 350.0  # (the main skill burns harder: Full DPS keeps the strongest Ignite alone)
    a, calls = chooser(monkeypatch, pool)
    assert a.choose_monsters() is True
    assert [(kw["id"], kw["skill"]) for m, kw in calls if m == "setMonster"] == [("late", 3)]


def test_the_last_choice_goes_by_what_path_of_building_makes_of_the_lines(monkeypatch):
    """The estimate picks the shortlist; then each skill is rated with the lines its choice would put on the group."""
    mid = priestess()
    skills = [{"TotalDPS": 40.0, "CombinedDPS": 40.0, "Speed": 1.0} for _ in models.monster_skill_order(mid)]
    a, calls = chooser(monkeypatch, {mid: skills, "x": [{"TotalDPS": 30.0, "CombinedDPS": 30.0, "Speed": 1.0}]})
    real = a.build.call

    def call(method, **kw):
        answer = real(method, **kw)
        if kw.get("lines"):
            answer["lined"] = True
            for r in answer["rates"]:
                for s in r["skills"]:
                    s.update({"TotalDPS": 7.0, "CombinedDPS": 9.0, "HeldDPS": 1.0} if r["id"] == mid else {})
        return answer

    monkeypatch.setattr(a.build, "call", call, raising=False)
    rates = {r["id"]: r for r in a.rate_monsters(1, 1, "SummonSpectrePlayer", [mid, "x"], exact=True)}
    asked = [kw for m, kw in calls if m == "monsterRates"]
    assert len(asked) == 2 and "lines" not in asked[0] and set(asked[1]["tags"]) == models.MONSTER_MODEL_TAGS
    lines = asked[1]["lines"]
    assert lines.pop("x") == {"1": []} and set(lines) == {mid} and any(lines[mid].values())
    assert all(m["group"] == 1 and m["tag"] in models.MONSTER_MODEL_TAGS for rows in lines[mid].values() for m in rows)
    assert {models.monster_skill_dps(s) for s in rates[mid]["skills"]} == {8.0} and models.monster_top(rates["x"]) == 30.0
    assert a.choose_monsters() is True and [kw["id"] for m, kw in calls if m == "setMonster"] == ["x"]
    assert len([1 for m, kw in calls if m == "monsterRates" and kw.get("lines")]) == 2  # (not in the rating of them all)
    # a skill whose estimate is under half of the best isn't asked again; a pool without a line of ours isn't at all
    guess = [{"id": mid, "skills": [{"index": 1, "TotalDPS": 100.0}, {"index": 2, "TotalDPS": 49.0}]}, {"id": "x", "skills": [
        {"index": 1, "TotalDPS": 51.0}]}, {"id": "y", "skills": [{"index": 1, "TotalDPS": 10.0}]}]
    assert {i: list(by) for i, by in models.monster_lines(guess, "SummonSpectrePlayer", 1).items()} == {mid: ["1"], "x": ["1"]}
    # the beasts next in line for their modifiers: by the same number, damage over time in it
    row = lambda i, hits, over: {"id": i, "spiritFlat": 1.0, "skills": [{"index": 1, "TotalDPS": hits, "CombinedDPS": hits + over}]}  # noqa: E731
    catalog = {i: {"name": i, "category": "Beast", "source": "placed", "confidence": "HIGH", "unique": False} for i in "abc"}
    second = models.monster_runners_up([row("a", 90.0, 0.0), row("b", 20.0, 0.0), row("c", 0.0, 30.0)], 100, 100, "beastList", "a", 1, catalog)
    assert [x[0] for x in second] == ["c"]
    exact = [{"id": mid, "skills": [{"index": 1, "TotalDPS": 60.0, "CombinedDPS": 70.0}, {"index": 2}]}]
    assert [s["TotalDPS"] for s in models.monster_rates_exact(guess, exact)[0]["skills"]] == [60.0, 49.0]  # (an estimate stays)
    b, calls = chooser(monkeypatch, {"x": [{"TotalDPS": 30.0, "Speed": 1.0}]})
    b.rate_monsters(1, 1, "SummonSpectrePlayer", ["x"], exact=True)
    assert [m for m, _ in calls] == ["monsterRates"]


def test_a_present_monster_that_deals_nothing_doesnt_blank_the_others_ratings(monkeypatch):
    """Its Damage line of -100 % sits on the group while the others are rated: x0 can't be divided out again."""
    dead, _ = models.spectre_animation_mods([{**chosen(BLOATER, "GSCenobiteBloaterOnDeath")[0], "index": 1}])
    assert dead[0]["value"] == -100.0 and dead[0]["group"] == 1
    a, calls = chooser(monkeypatch, {"x": [{"TotalDPS": 5.0, "Speed": 1.0}]}, [*dead, {"line": "kept"}])
    assert a.rate_monsters(1, 1, "SummonSpectrePlayer", ["x"])[0]["skills"][0]["TotalDPS"] == 5.0
    assert [(m, kw.get("mods")) for m, kw in calls] == [
        ("setAssumptions", [{"line": "kept"}]), ("monsterRates", None), ("setAssumptions", [*dead, {"line": "kept"}])]
