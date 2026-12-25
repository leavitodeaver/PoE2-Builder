"""(UI10, 22 Dec 2026; the manager 03:25: "'Optimize this part only' must change only that part ... it must NAME every change
outside the part on the page") A one-part run: its finish leaves the whole-build steps out on both sides, what the game's
rules or the request force elsewhere is named with its reason, and the result says once what was left out."""

import base64
import json
import zlib
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from builder.search import focus as focus_module
from builder.search import inner, outside_part
from builder.search import run as run_module
from test_ui10_page import drive  # noqa: F401  (the fixture)

GLOVES = {"kind": "slot", "slot": "Gloves"}
SPARK = {"kind": "group", "skill": "Spark", "group": 1}
TREE = {"kind": "tree"}


# The finish --------------------------------------------------------------------------------------------------------------

WHOLE_BUILD = ["quick_fill_round", "polish_finished", "finish_relevel", "light_supports", "charm_feed_step", "charm_advice_step"]
OF_THE_SEARCH = ["run", "spend_ascendancy", "feeder_round", "starved_finish", "parry_gear_finish", "waiting_support_finish",
                 "gear.fill_empty", "conditions.choose_quests"]


@pytest.mark.parametrize("focus", [None, GLOVES])
def test_a_one_part_runs_finish_leaves_the_whole_build_steps_out(monkeypatch, focus):
    class Reached(Exception):
        pass

    def rest(*a, **k):
        raise Reached()

    called = []
    search = MagicMock()
    search.build = MagicMock(score=1.0, evals=0, stop_at=None, stats={}, **{"snapshot.return_value": {"score": 1.0}})
    search.build.objective.deficits.return_value = []
    search.ctx.request.focus = focus and SimpleNamespace(model_dump=lambda mode: focus)
    search.set_rule_changes = []
    for name in ("step", "weapon_set_rules", "include_granted", "final_choices", "press_round"):
        getattr(search, name).return_value = False
    search.gems.refresh_infused.return_value = False
    search.tree.points_left.return_value = 0
    search.complement_finish_row = search.starved_row = None
    search.parry_gear_rows = search.waiting_rows = []
    for path in OF_THE_SEARCH:
        owner = search
        for part in path.split(".")[:-1]:
            owner = getattr(owner, part)
        getattr(owner, path.split(".")[-1]).side_effect = lambda *a, path=path, **k: called.append(path) and None
    monkeypatch.setattr(inner, "Search", lambda *a, **k: search)
    monkeypatch.setattr(inner, "use_cpu_clock", lambda *a: None)
    monkeypatch.setattr(inner, "tree_spend_first", lambda *a: False)
    monkeypatch.setattr(inner, "final_charges", lambda s: 0)
    monkeypatch.setattr(inner, "finish_to_rest", rest)
    monkeypatch.setattr(focus_module, "fingerprint", lambda s: {"items": {}, "groups": {}, "tree": frozenset()})
    for name in WHOLE_BUILD:
        monkeypatch.setattr(inner, name, lambda *a, name=name, **k: called.append(name))
    with pytest.raises(Reached):
        inner.finalize_task(None, None, {}, {}, {}, 0.0)
    if focus:
        assert called == []
        assert not [c for c in search.step.call_args_list if c.args[0] in ("open sockets", "late fill", "mana first")]
        assert search.press_round.called and search.weigh_uptimes.called, "what settles the number still runs"
    else:
        assert set(called) == {*WHOLE_BUILD, *OF_THE_SEARCH}, "the steps this test looks for do run in a whole build's finish"


def test_the_finish_says_which_step_changed_another_part(monkeypatch):
    now = {"items": {"Amulet": "A", "Gloves": "G"}, "groups": {1: ("Spark", True)}, "tree": frozenset({1})}
    monkeypatch.setattr(focus_module, "fingerprint", lambda s: json.loads(json.dumps({**now, "tree": sorted(now["tree"])})))
    granted = [{"fromItem": True, "slot": slot, "enabled": True, "gems": [{"name": name}]} for slot, name in
               (("Gloves", "Crackling Palm"), ("Weapon 1", "Power Siphon"))]
    held = focus_module.HeldParts(SimpleNamespace(build=SimpleNamespace(groups=lambda: granted)), GLOVES)
    now["items"]["Gloves"] = "G2"
    held.look("the part itself")
    now["items"]["Amulet"] = None
    held.look("over the budget")
    held.look("nothing since")
    granted[0]["enabled"] = False  # (the gloves' own)
    held.look("the part's own skill")
    granted[1]["enabled"] = False
    held.look("over your cap of 1 button")
    assert held.rows == [{"changed": ["item in Amulet"], "why": "over the budget"},
                         {"changed": ["skills other items grant"], "why": "over your cap of 1 button"}]


def test_the_skill_the_build_is_set_up_around_is_held(monkeypatch):
    # (real PoB, POE2T18968: a gloves-only run swapped the Thunderfist that granted the main skill for better resistances)
    monkeypatch.setattr(focus_module, "held_passive_ids", lambda build: [])
    palm = {"index": 2, "main": True, "fromItem": True, "slot": "Gloves", "enabled": True, "gems": [{"name": "Crackling Palm"}]}
    spark = {"index": 1, "main": False, "fromItem": False, "enabled": True, "gems": [{"name": "Spark", "level": 8, "quality": 0}]}
    seen = lambda *groups: focus_module.fingerprint(SimpleNamespace(build=SimpleNamespace(equipped={}, groups=lambda: groups)))
    before = seen(spark, palm)
    assert focus_module.held_changes(before, seen(spark, {**palm, "index": 3}), GLOVES) == []
    assert focus_module.held_changes(before, seen({**spark, "main": True}), GLOVES) == ["main skill (Crackling Palm)"]


# The part's own search ---------------------------------------------------------------------------------------------------

class Build:
    def __init__(self):
        self.score, self.stats, self.evals, self.stop_at, self.report = 1.0, {"short": []}, 0, None, None
        self.objective = SimpleNamespace(deficits=lambda stats: [(label, 1.0, True) for label in stats["short"]])

    def snapshot(self):
        return {"score": self.score, "stats": {"short": list(self.stats["short"])}}

    def restore(self, snap):
        self.score, self.stats = snap["score"], {"short": list(snap["stats"]["short"])}


@pytest.mark.parametrize("already", [False, True])
def test_a_pass_that_breaks_a_limit_of_the_game_is_undone(monkeypatch, already):
    # (nothing outside the part may have to change to repair it; a limit the build broke before the run is no reason)
    build, passes = Build(), []
    if already:
        build.stats["short"] = ["Dex requirement"]
    search = SimpleNamespace(build=build, boundary=None, weigh_uptimes=lambda: None, shortfall=lambda stats: 0.0,
                             step=lambda phase, fn: fn() or True)

    def gloves(deadline):
        passes.append(1)
        build.score += 1.0
        if len(passes) == 2:
            build.stats["short"] = ["Dex requirement"]
        if len(passes) == 3:
            search.step = lambda phase, fn: False

    monkeypatch.setattr(focus_module, "focus_steps", lambda *a: [("gear", gloves, (None,))])
    monkeypatch.setattr(focus_module, "fingerprint", lambda s: {})
    monkeypatch.setattr(focus_module, "held_changes", lambda *a: [])
    noted = []
    monkeypatch.setattr(focus_module.unfinished, "note", lambda *a: noted.append(a))
    report = focus_module.run_focus(search, GLOVES, inner.clock.now() + 1000.0)
    if already:
        assert "broke" not in report and build.score == 4.0 and report["converged"]
    else:
        assert report["broke"] == ["Dex requirement"] and build.score == 2.0 and build.stats["short"] == [] and not noted


def test_only_the_groups_own_gems_are_raised():
    raised = []
    gems = SimpleNamespace(relevel_added=lambda **k: raised.append(k), fill_granted_supports=None)
    search = SimpleNamespace(gems=gems, build=SimpleNamespace(main_group=lambda: {"index": 1}))
    steps = focus_module.focus_steps(search, {"kind": "group", "skill": "Frost Bomb"}, 2)
    assert [s[0] for s in steps] == ["supports", "gem levels"]
    steps[-1][1]()
    assert raised == [{"every": True, "only": 2}]


# What changed outside the part, from the two codes ------------------------------------------------------------------------

def code(items=None, groups="", nodes="1,2,3", override="", quest="", tail=""):
    items = items or {"Gloves": "Rarity: UNIQUE\nThunderfist\nUtility Wraps", "Amulet": "Rarity: RARE\nOptimizer Amulet\nJade Amulet\n+10 to Life\n+5 to Mana"}
    xml = ("<PathOfBuilding><Build/><Config activeConfigSet=\"1\"><ConfigSet id=\"1\">" + quest + "</ConfigSet></Config>"
           "<Tree activeSpec=\"1\"><Spec nodes=\"" + nodes + "\"><Sockets>" + tail + "</Sockets><Overrides>" + override + "</Overrides></Spec></Tree>"
           "<Skills activeSkillSet=\"1\"><SkillSet id=\"1\">" + groups + "</SkillSet></Skills><Items activeItemSet=\"1\">"
           + "".join(f'<Item id="{i}">\n{text}\n<ModRange id="1" range="0.5"/></Item>' for i, text in enumerate(items.values(), 1))
           + '<ItemSet id="1">' + "".join(f'<Slot name="{slot}" itemId="{i}"/>' for i, slot in enumerate(items, 1)) + "</ItemSet></Items></PathOfBuilding>")
    return base64.urlsafe_b64encode(zlib.compress(xml.encode())).decode()


def group(*gems, on="true", more="", level=10, count=1):
    return f'<Skill enabled="{on}" set1="true" set2="true" {more}>' + "".join(
        f'<Gem nameSpec="{g}" level="{level}" quality="0" count="{count}" enabled="true"/>' for g in gems) + "</Skill>"


def between(start, end, part=GLOVES, **names):
    return outside_part.changes(outside_part.read(start), outside_part.read(end), part, names.get("names"))


def test_nothing_outside_the_part_is_no_change():
    items = {"Gloves": "Rarity: UNIQUE\nThunderfist\nUtility Wraps", "Amulet": "Rarity: RARE\nOptimizer Amulet\nJade Amulet\n+5 to Mana\n+10 to Life"}
    new = {**items, "Gloves": "Rarity: RARE\nOptimizer Gloves\nStocky Mitts"}
    granted = group("Crackling Palm", more='slot="Gloves" source="Item:1:Thunderfist"')
    # the gloves, the skill they granted (PoB keeps its settings in the file), an item's lines in another order (PoB's), the
    # groups in another order
    memory = group(more='removed="true" removedSlot="Gloves" removedSource="Item:1:Thunderfist"')
    assert between(code(groups=granted + group("Spark", "Pierce") + group("Frost Bomb")),
                   code(items=new, groups=group("Frost Bomb") + group("Spark", "Pierce") + memory)) == []


def test_every_kind_of_change_is_named():
    start = code(groups=group("Spark", "Pierce", "Scattershot") + group("Raise Shield") + group("Frost Bomb"),
                 override='<AttributeOverride strNodes="1" dexNodes="" intNodes="2"/>',
                 quest='<Input name="questAct 2Valley of the TitansMedallion" string="+1 Charm Slot"/>')
    end = code(items={"Gloves": "Rarity: UNIQUE\nThunderfist\nUtility Wraps", "Amulet": "Rarity: RARE\nOptimizer Amulet\nJade Amulet\n+10 to Life\n{range:0.5}+50 to Mana",
                      "Ring 1": "Rarity: UNIQUE\nBlistering Bond\nRuby Ring"},
               groups=group("Spark", "Pierce", "Rip", on="false") + group("Frost Bomb", level=12, count=2) + group("Lightning Warp", "Rip"),
               nodes="1,2,4,5", override='<AttributeOverride strNodes="" dexNodes="1" intNodes="2"/>')
    assert between(start, end, names={3: "Ether", 4: "Storm", 5: "Calm"}) == [
        "Amulet: a rare Jade Amulet, its lines (without +5 to Mana; with +50 to Mana)",
        "Ring 1: empty -> Blistering Bond (Ruby Ring)",
        "Spark's skill group: switched off, Scattershot taken out, Rip added",
        "Raise Shield's skill group taken out (Raise Shield)",
        "Frost Bomb's skill group: Frost Bomb level 10 -> 12, Frost Bomb count 1 -> 2",
        "a new skill group: Lightning Warp + Rip",
        "1 passive removed: Ether", "2 passives added: Calm, Storm",
        "1 attribute passive switched from Strength to Dexterity",
        "quest reward, Act 2 Valley of the Titans Medallion: +1 Charm Slot -> None"]


def test_the_part_itself_is_no_change_outside_it():
    start, end = code(groups=group("Spark", "Pierce") + group("Frost Bomb")), code(groups=group("Spark", "Rip") + group("Frost Bomb", "Pierce"))
    assert between(start, end, SPARK) == ["Frost Bomb's skill group: Pierce added"]
    assert between(code(nodes="1,2"), code(nodes="1,9"), TREE) == []
    jewel = {"Gloves": "Rarity: UNIQUE\nThunderfist\nUtility Wraps", "x": "Rarity: RARE\nOptimizer Jewel\nRuby\n+1 to Life"}
    socketed = code(items=jewel, tail='<Socket nodeId="77" itemId="2"/>')
    plain = code(items=jewel)
    assert between(plain, socketed) == ["Jewel 77: empty -> a rare Ruby"] and between(plain, socketed, {"kind": "jewels"}) == []
    assert outside_part.read("no code") is None and outside_part.changes(None, outside_part.read(plain), GLOVES) == []


# The result --------------------------------------------------------------------------------------------------------------

def test_what_was_left_out_is_said_once():
    final = {"unfinished": [{"step": "passive tree", "part": "the main tree", "detail": "3 passive points unspent: finalize had no time"},
                            {"step": "jewels", "part": "empty jewel sockets", "detail": "1 allocated jewel socket empty: no time"},
                            {"step": "optimize one part", "part": "Gloves", "detail": "time ran out"}],
             "open_sockets": [{"skill": "Spark", "open": 2}, {"skill": "Frost Bomb", "open": 1}],
             "empty_slots": {"Ring 2": "not tried", "Gloves": "nothing raised the score"}}
    part = json.loads(json.dumps(final))
    assert run_module.whole_build_steps(GLOVES, part) == ["3 passive points unspent", "1 allocated jewel socket empty",
                                                          "3 support sockets open", "nothing in Ring 2"]
    assert [r["step"] for r in part["unfinished"]] == ["optimize one part"] and part["open_sockets"] == []
    assert part["empty_slots"] == {"Gloves": "nothing raised the score"}, "the part's own business stays a warning"
    group_run = json.loads(json.dumps(final))
    assert "1 support socket open" in run_module.whole_build_steps(SPARK, group_run) and group_run["open_sockets"] == [{"skill": "Spark", "open": 2}]
    tree_run = json.loads(json.dumps(final))
    assert "3 passive points unspent" not in run_module.whole_build_steps(TREE, tree_run)
    assert run_module.whole_build_steps(GLOVES, {}) == []


def told(start, end, held=(), **more):
    run = SimpleNamespace(payload={"request": {"seed_code": start}}, ctx=None, seed_final=None,
                          seed_start={"notes": ["started from the play this code was delivered with", "switched Spark off (button cap 1)"]}, **more)
    return run_module.Run.outside_the_part(run, {**GLOVES, "held_changed": ["skill groups", "item in Amulet"]},
                                           {"code": end, "held_log": list(held), "gem_levels": ["Spark at level 4, not 10: level 5 needs character level 14"]})


def test_the_result_names_the_changes_and_the_reasons_on_record():
    start, end = code(groups=group("Spark")), code(groups=group("Spark", on="false"))
    got = told(start, end, [{"changed": ["skill groups"], "why": "a gem the build can no longer use was taken out"}])
    assert got["also_changed"] == ["Spark's skill group: switched off"]
    assert got["also_why"] == ["switched Spark off (button cap 1)", "a gem the build can no longer use was taken out"]
    assert got["held_changed"] == ["item in Amulet"], "a change no step accounts for stays a warning"
    assert told(start, start)["also_changed"] == [] and told(start, start)["also_why"] == []
    assert told("unreadable", start)["also_changed"] is None
    lowered = told(start, code(groups=group("Spark", level=4)))
    assert lowered["also_changed"] == ["Spark's skill group: Spark level 10 -> 4"] and "Spark at level 4, not 10" in lowered["also_why"][1]
    # without a scored start, the part itself is shown as the code has it, never as an empty slot
    assert told(start, end)["before"] == {"name": "Thunderfist", "base": "Utility Wraps", "affixes": []}
    # an edited run began with the build from before the edit
    assert told(end, end, start_build={"request": {"seed_code": start}})["also_changed"] == ["Spark's skill group: switched off"]


SECTION = "document.querySelector('#result .result-section, .result-section') && [...document.querySelectorAll('.result-section')].map((e) => e.textContent).join(' | ')"


def test_the_page_names_them(drive):  # noqa: F811
    part = {"kind": "slot", "slot": "Gloves", "part": "Gloves", "passes": 1, "converged": True, "dps_before": 10.0, "dps_after": 12.0, "held_changed": []}
    shown = lambda name, **f: {"eval": f"'{name} ' + focusSection({{focus: {json.dumps({**part, **f})}}}).textContent"}
    out = drive([shown("forced", also_changed=["Spark's skill group: switched off"], also_why=["switched Spark off (button cap 1)"],
                       left_out=["2 support sockets open"]),
                 shown("clean", also_changed=[], also_why=[], left_out=[]),
                 shown("unread", also_changed=None, also_why=[], left_out=[]),
                 shown("old")])
    assert "Also changed, outside this part:Spark's skill group: switched offWhy: switched Spark off (button cap 1)." in out["forced"]
    assert "(left as they are: 2 support sockets open)" in out["forced"] and out["forced"].count("left out of this run") == 1
    assert "Keep working on this build" in out["clean"] and "Nothing else in the build changed." in out["clean"]
    assert "couldn't be compared" in out["unread"] and "left out" not in out["old"]


def test_a_one_part_run_keeps_the_quest_rewards_it_has():
    from builder.search.conditions import Conditions

    config = {"questA": "None", "questB": "+5 to Strength", "questC": "gone"}
    quests = [{"var": "questA", "options": ["x"], "current": "None", "label": "A"},
              {"var": "questB", "options": ["+5 to Strength", "y"], "current": "+5 to Strength", "label": "B"},
              {"var": "questC", "options": ["gone"], "current": "gone", "reached": False, "label": "C"}]
    build = SimpleNamespace(score=1.0, set_config=config.update, call=lambda name, **k: {"quests": quests} if name == "questOptions" else {"input": config})
    assert Conditions.choose_quests(SimpleNamespace(build=build), keep=True) is True
    assert config == {"questA": "None", "questB": "+5 to Strength", "questC": "None"}


def test_the_part_before_reads_like_the_part_after():
    """A result lists no lines for a unique and a rare's own lines without its implicits: the part read from the code does
    the same, or gloves the run kept look changed."""
    from builder import ROOT

    codes = ROOT / "tests" / "fixtures" / "codes"
    for name, item in (("one_part_thunderfist_main", ("Thunderfist", "Utility Wraps")), ("one_part_spark_wand", ("Candlemaker", "Runeforged Sombre Gloves"))):
        read = outside_part.read((codes / f"{name}.txt").read_text(encoding="utf-8").strip())
        assert outside_part.part_of(read, GLOVES) == {"name": item[0], "base": item[1], "affixes": []}
    rare = ("Rarity: RARE", "Rare Gloves", "Utility Wraps", "Implicits: 1", "{implicit}10% increased Attack Speed", "+44% to Fire Resistance")
    assert outside_part.part_of({"items": {"Gloves": rare}}, GLOVES)["affixes"] == ["+44% to Fire Resistance"]
