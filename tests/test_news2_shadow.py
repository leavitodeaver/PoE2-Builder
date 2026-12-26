"""NEWS2 (R10; AUDIT69 A67-62 / A67-64): the Shadow's Assassin and Infiltrator as virtual ascendancies the tool
allocates on 1.0 requests (builder/preview/shadow.py, on NEWD's wrapper through master_at_arms.VIRTUAL_CLASSES). A Shadow
is a Monk in PoB (the same start, 1.0.0 line 832)."""

from __future__ import annotations

import faulthandler
from types import SimpleNamespace

import pytest

from builder.data import GameData
from builder.preview import master_at_arms as maa
from builder.preview import shadow
from builder.request.schema import BuildRequest

pytestmark = pytest.mark.usefixtures("old_tree_file")  # (the Shadow's classes as previews: the old tree alone has them so)


def test_the_shadow_joins_the_classes_on_the_monks_start():
    data = maa.add_class(GameData())
    assert data.classes["Shadow"] == ["Assassin", "Infiltrator"]
    assert data.classes["Duelist"] == ["Master at Arms", "Knight"]  # (NEWD's class unchanged beside it)
    start = {c["name"]: c["startNode"] for c in data.tree["classes"]}
    assert start["Shadow"] == start["Monk"]
    assert maa.add_class(data).classes["Shadow"] == ["Assassin", "Infiltrator"]  # (once)
    assert "Shadow" not in GameData().classes


def test_a_shadow_goes_to_pob_as_a_monk_and_reads_back_as_its_ascendancy():
    build = SimpleNamespace()
    sent = maa.before_call(build, "setClass", {"className": "Shadow", "ascendancy": "Infiltrator"})
    assert sent == {"className": "Monk", "ascendancy": None} and shadow.is_shadow(build)
    assert not maa.is_master(build)
    facts = maa.after_call(build, "facts", {"className": "Monk", "ascendClassName": "None", "level": 90})
    assert facts["className"] == "Shadow" and facts["ascendClassName"] == "Infiltrator"
    assert facts["ascendancyAllocated"] == 8
    assert maa.after_call(build, "sourceLines", {"lines": []}) == {"lines": []}  # (no lines: the module note)
    from builder.preview import assassin, infiltrator

    assert infiltrator.allocated(build) >= {"Expert Planning", "The Lord's Labyrinth", "Maligaro's Perfection"}
    assert assassin.allocated(build) == frozenset()  # (an Infiltrator holds no Assassin node)
    maa.before_call(build, "setClass", {"className": "Duelist"})
    assert not shadow.is_shadow(build) and maa.is_master(build)  # (NEWD's own path still)
    maa.before_call(build, "setClass", {"className": "Warrior"})
    assert not shadow.is_shadow(build) and maa.after_call(build, "facts", {"className": "Warrior"})["className"] == "Warrior"


def test_every_choice_is_legal_within_the_eight_points():
    for asc in shadow.ASCENDANCIES:
        alloc = shadow.default_allocation(asc)
        assert shadow.legal(asc, alloc) and shadow.points(asc, alloc) == 8
        for option in shadow.options(asc, alloc):
            assert shadow.legal(asc, option) and shadow.points(asc, option) <= 8
    a = shadow.ASSASSIN
    assert not shadow.legal(a, {"nodes": ["Veil of Night", "Elusive Shade"]})  # (one choice node)
    assert not shadow.legal(a, {"nodes": ["Soul Collector"]})  # (needs Reaper's Touch)
    assert shadow.legal(a, {"nodes": ["Elusive Shade", "Dark Fortune"]})  # (Dark Fortune from the choice node)
    i = shadow.INFILTRATOR
    assert not shadow.legal(i, {"nodes": ["The Grand Heist"]}) and not shadow.legal(i, {"nodes": ["Perfect Crime"]})
    assert shadow.legal(i, {"nodes": ["Stolen Sight", "Perfect Crime"]})
    heists = {o.get("heist") for o in shadow.options(i, shadow.default_allocation(i))}
    assert set(shadow.HEIST_OPTIONS) <= heists


def test_node_granted_pressed_skills_are_buttons():
    from builder.request.constraints import player_buttons

    build = SimpleNamespace()
    maa.before_call(build, "setClass", {"className": "Shadow", "ascendancy": "Assassin"})
    assert shadow.granted_buttons(build) == []  # (the default: no pressed node)
    build.shadow_alloc["Assassin"] = {"nodes": ["First Blood", "Dark Fortune", "Marked for Death"]}
    assert shadow.granted_buttons(build) == ["Bloodstalker", "Assassin's Mark"]
    build.virtual_ascendancy = "Infiltrator"
    build.shadow_alloc["Infiltrator"] = {"nodes": ["Maligaro's Workshop", "The Grand Heist"], "heist": "Izaro's Prototype"}
    assert shadow.granted_buttons(build) == ["Izaro's Prototype"]
    # (A67-71) on the ONE node-granted list every consumer reads (NEWD2's master_at_arms.granted_buttons)
    assert shadow.granted_buttons in maa.BUTTON_PROVIDERS and "Izaro's Prototype" in maa.granted_buttons(build)
    facts = {"skillGroups": [], "grantedButtons": ["Izaro's Prototype"]}
    assert player_buttons(facts) == ["Izaro's Prototype"]
    # used from the node: Izaro's Prototype counts with no PoB group (A67-62)
    from builder.preview import infiltrator

    build.call = lambda name, **_: {"groups": []} if name == "groups" else {"rates": []}
    use = infiltrator.izaro_use(build)
    assert use is not None and use[0] == pytest.approx(1 / 10) and "LOW" in use[2]


def test_the_parsed_lines_go_as_assumption_lines():
    replies = {"getConfig": {"input": {"conditionEnemyBlinded": True}},
               "groups": {"groups": [{"index": 1, "gems": [{"name": "Fire Trap"}, {"name": "Flame Wall"}]}]},
               "useRates": {"rates": [{"name": "Fire Trap", "cooldown": 6.0, "castTime": 0.8},
                                      {"name": "Flame Wall", "cooldown": 4.0, "castTime": 0.0}]}}
    build = SimpleNamespace(call=lambda name, **_: replies.get(name, {}), ctx=SimpleNamespace(gems={}))
    maa.before_call(build, "setClass", {"className": "Shadow", "ascendancy": "Infiltrator"})
    build.shadow_alloc["Infiltrator"] = {"nodes": ["Expert Planning", "Stolen Sight", "Perfect Crime"]}
    mods, notes = shadow.shadow_model(build, SimpleNamespace(name="Test Strike"), {})
    lines = {m.get("line") for m in mods}
    # (AUDIT69 A67-73) "+1 Cooldown Use" only on the Non-Instant cooldown skill, never globally
    uses = [m for m in mods if m.get("line") == "+1 Cooldown Use"]
    assert [m.get("skill") for m in uses] == ["Fire Trap"]
    # (NEWD4) the small nodes on the routes (GGG's tree export 73854d1): Expert Planning's Cooldown Recovery, Stolen
    # Sight's Blind Effect sent; Perfect Crime's Shade Life not parsed by PoB (infiltrator.SHADE_LIFE_SMALL reads it)
    assert {"30% increased Cooldown Recovery Rate", "+1 Cooldown Use", "8% increased Cooldown Recovery Rate",
            "15% increased Blind Effect",
            "Enemies Blinded by you have 30% reduced Critical Hit Chance", "20% more Accuracy Rating",
            "20% more Evasion Rating"} <= lines
    assert "15% increased Light Radius" not in lines  # (the fan wiki's Dissimulation: not in the export)
    assert "Shades have 20% increased maximum Life (read by the tool's Ambush / Stealth model)" in notes[0]["basis"]  # (MECHR35: was "not scored", stale)
    assert "30% increased Critical Hit Chance against Blinded Enemies" not in lines  # (the fan wiki's, not GGG's)
    assert notes[0]["label"].startswith("Infiltrator") and any(n["label"].startswith("Stolen Sight") for n in notes)


@pytest.fixture(scope="module")
def engine():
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


def test_the_shadow_is_offered_under_the_1_0_rules(monkeypatch):
    from builder.search.context import Context, make_payload
    from builder.search.skeletons import usable_ascendancies

    monkeypatch.delenv("POE2_RULES", raising=False)
    ctx = Context(make_payload(BuildRequest(main_skill="Boneshatter", class_name="Shadow")))
    assert ctx.class_of["Assassin"] == "Shadow" and usable_ascendancies(ctx) == ["Assassin", "Infiltrator"]


def test_an_assassin_search_scores_its_nodes_on_real_pob(engine, monkeypatch):
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.delenv("POE2_RULES", raising=False)
    ctx = Context(make_payload(BuildRequest(main_skill="Boneshatter", class_name="Shadow")))
    skeleton = next(s for row in enumerate_skeletons(ctx, ["Boneshatter"]) for s in row
                    if getattr(s, "ascendancy", None) == "Assassin")
    search = Search(engine, None, make_payload(ctx.request), skeleton.as_dict(), 0)
    search.setup(quests=False)
    facts = search.build.call("facts", fields=[])
    assert facts["className"] == "Shadow" and facts["ascendClassName"] == "Assassin"
    assert engine.call("facts", fields=[])["className"] == "Monk"  # (PoB's own)
    search.build.shadow_alloc["Assassin"] = {"nodes": ["Lethal Venom", "Prospero's Blade"]}
    search.resolve()
    bare = search.build.call("stats", fields=["TotalDPS"])["TotalDPS"]
    search.build.shadow_alloc["Assassin"] = {"nodes": ["Reaper's Touch", "Prospero's Blade"]}  # (15% more vs Unique)
    search.resolve()
    assert search.build.call("stats", fields=["TotalDPS"])["TotalDPS"] > bare
    assert any(n.get("label", "").startswith("Assassin") for n in search.assumptions.active)
    # Marked for Death: its button counted (A67-62)
    search.build.shadow_alloc["Assassin"] = {"nodes": ["Marked for Death", "Reaper's Touch"]}
    assert "Assassin's Mark" in search.gems.buttons()
    search.tree.ascendancy_round()  # (the choice round: every option scored, the best kept, within 8 points)
    alloc = search.build.shadow_alloc["Assassin"]
    assert shadow.legal("Assassin", alloc) and search.build.shadow_chosen_for
