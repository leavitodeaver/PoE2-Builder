"""MECHR61 row 5 (THE USER, 14 Dec: "every granted skill must be choosable"): a skill a passive or an item grants can be
required, by the gem list's name or by the name the item prints."""
import json
import re

import pytest

from builder.data import DATA_ROOT, ROOT, GameData
from builder.request.constraints import _Names, compile_request, fold_skill_parts
from builder.request.schema import BuildRequest, Choices
from builder.search import context
from builder.search.skeletons import enumerate_skeletons
from builder.search.tree import Tree

GRANT = re.compile(r"Grants Skill: (?:Level \S+ )?(.+?)\s*$")


def asked(skill):
    got = compile_request(BuildRequest(main_skill="Spark", require=Choices(skills=[skill])), GameData())
    return got.request.require.skills, [i.message for i in got.issues if i.level == "error"], [i.message for i in got.issues
                                                                                        if i.field == "require.skills"]


@pytest.mark.parametrize("printed, gem", [("Compose Requiem", "Requiem"), ("Load Graven Stakes", "Graven Stakes"),
                                          ("skeletal warrior minion", "Skeletal Warrior")])
def test_the_name_an_item_prints_is_the_gem(printed, gem):
    required, errors, said = asked(printed)
    assert gem in required and not errors and any("the name items use for " + gem in s for s in said)


def test_an_unknown_name_is_still_refused():
    assert asked("Load Graven Steaks")[1]


def tree10():
    path = DATA_ROOT / "pob-tree-1_0" / "tree.json"
    if not path.exists():
        pytest.skip("no 1.0 tree here")
    nodes = json.loads(path.read_text(encoding="utf-8"))["nodes"]
    return [n for n in (nodes.values() if isinstance(nodes, dict) else nodes) if isinstance(n, dict)]


def test_every_skill_a_1_0_passive_grants_can_be_required(monkeypatch):
    """The 1.0 tree's own lines (Blood Reservoir, the Standards, Assassin's Mark, ...): the request takes each name and the
    search finds the passive that grants it."""
    nodes = tree10()
    granted = {m.group(1) for n in nodes for line in n.get("stats") or [] if (m := GRANT.search(line))}
    assert len(granted) > 60 and {"Blood Reservoir", "Assassin's Mark", "Karui Standard"} <= granted
    ctx = context.Context(context.make_payload(BuildRequest(main_skill="Spark")))
    folded, _ = fold_skill_parts(BuildRequest(main_skill="Spark", require=Choices(skills=sorted(granted))), ctx.data)
    known = _Names(ctx.data.active_skills)
    assert not [s for s in folded.require.skills if known.resolve(s) is None]
    named = [{**n, "id": n["skill"], "ascendancy": n.get("ascendancyName"), "type": "Notable"} for n in nodes]
    monkeypatch.setitem(ctx.data.__dict__, "tree", {**ctx.data.tree, "nodes": named})
    assert not {s for s in granted if ctx.skill_source(s) is None and s not in ctx.gems}


SANGUINE = {"id": -1, "name": "Test Tides", "type": "Notable", "linked": [], "ascendancy": "Blood Mage",
            "stats": ["Grants Skill: Test Reservoir"]}
KNIGHT = {"id": -2, "name": "Test Lord", "type": "Notable", "linked": [], "ascendancy": "Titan",
          "stats": ["Grants Skill: Test Standard"]}
HOST = {"id": -3, "name": "Test Price", "type": "Notable", "linked": [], "ascendancy": "Lich",
        "stats": ["Grants Skill: Test Debt"],
        "variants": {"Abyssal Lich": {"name": "Test Steward", "stats": ["Grants Skill: Test Apparition"]}}}
SHARED = {"id": -4, "name": "Test Twin", "type": "Notable", "linked": [], "ascendancy": "Titan",
          "stats": ["Grants Skill: Test Mark"]}
MAIN = {"id": -5, "name": "Test Twin", "type": "Notable", "linked": [], "ascendancy": None, "stats": ["10% increased Damage"]}


def asks(monkeypatch, skills, **request):
    """A request that requires these stand-in granted skills, on the real tree plus the nodes above."""
    ctx = context.Context(context.make_payload(BuildRequest(main_skill="Spark", **request)))
    nodes = [*ctx.data.tree["nodes"], SANGUINE, KNIGHT, HOST, SHARED, MAIN]
    monkeypatch.setitem(ctx.data.__dict__, "tree", {**ctx.data.tree, "nodes": nodes})
    ctx.compiled.request.require.skills.extend(skills)
    return ctx


def test_a_required_granted_skill_narrows_the_ascendancies_to_those_that_can_have_it(monkeypatch):
    """POE2T36852: accepted, then set up on ascendancies that can never hold it (10 of 10 missing)."""
    ctx = asks(monkeypatch, ["Test Reservoir"])
    assert ctx.ascendancies == ["Blood Mage"] and ctx.ascendancy_conflict is None
    found, problems = enumerate_skeletons(ctx, ["Spark"])
    assert {s.ascendancy for s in found} == {"Blood Mage"} and not problems


def test_nothing_narrows_without_one(monkeypatch):
    ctx = asks(monkeypatch, [])
    assert ctx.needs_ascendancy == {} and ctx.ascendancies == ctx.compiled.filters.ascendancies


def test_two_ascendancies_skills_are_refused_in_plain_words(monkeypatch):
    ctx = asks(monkeypatch, ["Test Reservoir", "Test Standard"])
    found, problems = enumerate_skeletons(ctx, ["Spark"])
    assert not found and len(problems) == 1
    assert "Test Reservoir needs Blood Mage (the passive Test Tides)" in problems[0] and "Test Standard needs Titan" in problems[0]


def test_an_ascendancy_the_request_rules_out_says_which_is_needed(monkeypatch):
    ctx = asks(monkeypatch, ["Test Reservoir"], ascendancies=["Lich"])
    assert ctx.ascendancies == [] and "Test Reservoir needs Blood Mage" in ctx.ascendancy_conflict


def test_an_alternate_ascendancy_has_its_own_passives(monkeypatch):
    """Abyssal Lich gets Steward of Kulemak (Abyssal Apparition) in the place of the Lich's Price of Power."""
    assert asks(monkeypatch, ["Test Apparition"]).ascendancies == ["Abyssal Lich"]
    assert asks(monkeypatch, ["Test Debt"]).ascendancies == ["Lich"]


def test_a_skill_another_source_gives_narrows_nothing_and_comes_from_the_one_this_ascendancy_has(monkeypatch):
    ctx = asks(monkeypatch, ["Test Reservoir"])
    ctx.granted_by["Test Reservoir"].append(("unique", "Atziri's Disdain", None))
    assert ctx.needs_ascendancy == {}
    assert ctx.skill_source("Test Reservoir", "Blood Mage")[1] == "Test Tides"
    assert ctx.skill_source("Test Reservoir", "Titan")[0] == "unique"


def test_a_required_ascendancy_passive_narrows_too(monkeypatch):
    name, home = next((n["name"], n["ascendancy"]) for n in GameData().tree["nodes"]
                      if n.get("ascendancy") == "Blood Mage" and n["type"] == "Notable")
    ctx = context.Context(context.make_payload(BuildRequest(main_skill="Spark", require=Choices(passives=[name]))))
    assert ctx.ascendancies == [home]


def test_a_granting_passive_that_shares_a_main_tree_name_is_only_the_ascendancys(monkeypatch):
    """The Assassin's Marked for Death grants Assassin's Mark; the main tree's Marked for Death doesn't, and was taken."""
    tree = Tree.__new__(Tree)
    tree.ctx, tree.required_names, tree.required_ascendancy = asks(monkeypatch, ["Test Mark"]), set(), set()
    tree.ctx.__dict__["nodes"] = {n["id"]: n for n in (SHARED, MAIN, SANGUINE)}
    tree.require_source("Test Twin", "Titan")
    tree.require_source("Test Tides", "Blood Mage")
    assert tree.required_names == {"Test Tides"} and tree.required_ascendancy == {"Test Twin"}


def test_the_fallen_formation_is_back():
    raw = next(u["raw"] for u in GameData().uniques if u["name"] == "The Fallen Formation")
    assert "Enduring Legacy" in raw and not context.gone_unique("The Fallen Formation", raw)
    assert context.gone_unique("The Fallen Formation", "The Fallen Formation\nBanners always have maximum Valour")


def test_the_linux_launcher_starts_on_the_1_0_tree_as_the_windows_one():
    assert 'POE2_TREE="${POE2_TREE:-1.0}"' in (ROOT / "start.sh").read_text(encoding="utf-8")
    assert "set POE2_TREE=1.0" in (ROOT / "PoE2 Builder.bat").read_text(encoding="utf-8")
