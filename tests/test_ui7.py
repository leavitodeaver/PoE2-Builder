"""UI7 (the manager, 10 Dec 15:08, LAUNCH-CRITICAL): the 1.0 classes in the request form. /api/options lists the classes
as the search has them (the live tree's own; on PoB 0.5's, builder/preview add_class: the Duelist with Master at Arms and the
Knight, the Shadow with the Assassin and the Infiltrator, whatever the preview modules add), marks the added ones
(preview_classes) for the 1.0 asterisk, and the form's check (issues_of: the same preview data) accepts them. Pure: the real data, no PoB."""

from __future__ import annotations

from builder import preview
from builder.request.schema import BuildRequest


def _errors(**fields):
    from builder.web import app as web

    return [i for i in web.issues_of(BuildRequest(**fields)) if i["level"] == "error"]


def test_options_list_the_1_0_classes_marked():
    from builder.web import app as web

    if not preview.on(BuildRequest()):  # (0.5 rules: POE2_RULES=0.5; the form shows PoB's classes only)
        return
    opts = web.options()
    assert {"Master at Arms", "Knight"} <= set(opts["classes"]["Duelist"])
    assert {"Assassin", "Infiltrator"} <= set(opts["classes"]["Shadow"])
    marked = opts["preview_classes"]
    if web.data.tree.get("treeVersion") == "1_0":  # (the live tree holds both classes itself: nothing added, no asterisk)
        assert marked == {}
    else:
        assert set(marked["Duelist"]) == set(opts["classes"]["Duelist"]) and set(marked["Shadow"]) == set(opts["classes"]["Shadow"])
    assert "Mercenary" not in marked and "Monk" not in marked  # (the hosts stay PoB's own)
    # generic: every class the preview data has is offered, and every 'preview' entry of it is marked
    shown = web.form_data()
    assert set(opts["classes"]) == {c["name"] for c in shown.tree["classes"]}
    assert set(marked) == {c["name"] for c in shown.tree["classes"] if c.get("preview") or any(a.get("preview") for a in c["ascendancies"])}


def test_the_form_check_accepts_the_1_0_classes():
    if not preview.on(BuildRequest()):
        return
    for class_name, ascendancy in (("Duelist", "Master at Arms"), ("Duelist", "Knight"), ("Shadow", "Infiltrator"),
                                   ("Shadow", "Assassin")):
        assert _errors(class_name=class_name, ascendancies=[ascendancy]) == [], (class_name, ascendancy)
        assert _errors(class_name=class_name) == []
        assert _errors(ascendancies=[ascendancy]) == []
    # a 1.0 ascendancy under another class is still refused
    assert any(e["field"] == "ascendancies" for e in _errors(class_name="Duelist", ascendancies=["Infiltrator"]))


def test_the_rule_table_knows_master_at_arms_third_set():
    """Five one-handed weapons need a third set: a warning for Duelist / Master at Arms (Manifold Master), an error for
    Duelist / Knight (two sets)."""
    from builder.web import app as web

    if not preview.on(BuildRequest()):
        return
    data = web.form_data()
    swords = sorted({u["name"] for u in data.uniques if u.get("type") == "One Hand Mace"})
    five = [swords[i % len(swords)] for i in range(5)]

    def hands(**fields):
        return {(i["field"], i["level"]) for i in web.issues_of(BuildRequest(require={"uniques": five}, level=100, **fields))
                if i["field"] == "rules.hands"}

    assert hands(class_name="Duelist", ascendancies=["Master at Arms"]) == {("rules.hands", "warning")}
    assert hands(class_name="Duelist", ascendancies=["Knight"]) == {("rules.hands", "error")}


def test_the_page_marks_the_1_0_classes():
    from pathlib import Path

    js = (Path(__file__).resolve().parents[1] / "builder" / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert "options.preview_classes" in js and "isPreviewClass(value)" in js and "isPreviewAscendancy(ascendancy)" in (Path(__file__).resolve().parents[1] / "builder" / "web" / "static" / "live.js").read_text(encoding="utf-8")


# (UI7; THE USER, 10 Dec: "giant's blood ... absolutely allows two-handed maces/axes/swords in one hand") -------------

def _hands_rules(**fields):
    from tests.test_ui5 import _rules

    return {f for f in _rules(weapon_swap="never", level=100, **fields)[0] if f[0] in ("hands", "two_handed")}


def _first(data, kind):
    return next(u["name"] for u in data.uniques if u.get("type") == kind)


ALL_GIANTS_SOURCES = {"passives": ["Giant's Blood"], "uniques": ["Treefingers", "Flesh Crucible", "The Bringer of Rain"]}


def test_a_shield_beside_a_two_handed_mace_fits_under_giants_blood():
    from builder.request import legal
    from tests.test_ui5 import _rules

    data = _rules()[1]
    mace, shield = _first(data, "Two Hand Mace"), _first(data, "Shield")
    assert _hands_rules(require={"uniques": [mace, shield]}) == {("two_handed", "warning")}
    # the warning names what it needs
    from builder.request.constraints import compile_request
    from builder.request.schema import BuildRequest

    issues = compile_request(BuildRequest(require={"uniques": [mace, shield]}, weapon_swap="never", level=100), data).issues
    assert any("Giant's Blood" in i.message for i in issues if i.field == "rules.two_handed")
    # the rule's evidence no longer says no Shield can sit beside a two-hander
    assert "nor a Shield beside any two-hander" not in legal.RULES["hands"].exceptions
    assert "Shield, Focus, Sceptre or another weapon can sit beside it" in legal.RULES["hands"].exceptions


def test_a_shield_beside_a_two_handed_mace_is_blocked_with_every_source_banned():
    from tests.test_ui5 import _rules

    data = _rules()[1]
    mace, shield = _first(data, "Two Hand Mace"), _first(data, "Shield")
    assert ("hands", "error") in _hands_rules(require={"uniques": [mace, shield]}, forbid=ALL_GIANTS_SOURCES)


def test_a_shield_beside_a_staff_is_blocked():
    from tests.test_ui5 import _rules

    data = _rules()[1]
    assert ("hands", "error") in _hands_rules(require={"uniques": [_first(data, "Staff"), _first(data, "Shield")]})


# (UI7; AUDIT74 A67-102) the level rule: a warning under the 1.0 rules while the levels were 0.5's (U706: they are the live cards')

def test_the_level_rule_blocks_with_the_live_levels_and_warned_without(monkeypatch):
    from builder.data import unique_levels
    from tests.test_ui5 import _rules

    def level_findings():
        return {f for f in _rules(require={"uniques": ["Rathpith Globe"]}, level=70)[0] if f[0] == "unique_level"}

    monkeypatch.setenv("POE2_RULES", "1.0")
    assert level_findings() == {("unique_level", "error")}
    monkeypatch.setattr(unique_levels, "ON", False)
    assert level_findings() == {("unique_level", "warning")}
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert level_findings() == {("unique_level", "error")}


# (UI7; BUILDTEST4) the ascendancy passives a build took, for the result view -----------------------------------------

def test_the_result_lists_the_ascendancy_nodes_taken():
    from types import SimpleNamespace

    from builder.preview import knight, master_at_arms, shadow
    from builder.search.ascendancy_nodes import names

    facts = {"passives": [{"name": "Oracle", "type": "AscendClassStart", "ascendancy": "Oracle"},
                          {"name": "Visions of Paradise", "type": "Notable", "ascendancy": "Oracle"},
                          {"name": "Oracle", "type": "Normal", "ascendancy": "Oracle"},
                          {"name": "Heart of the Warrior", "type": "Notable", "ascendancy": None}]}
    assert names(SimpleNamespace(), facts) == [{"name": "Visions of Paradise", "type": "Notable", "virtual": False},
                                               {"name": "Oracle", "type": "Normal", "virtual": False}]
    # the 1.0 virtual ones from each module's own allocation (facts never list them)
    maa = names(SimpleNamespace(virtual_ascendancy=master_at_arms.ASCENDANCY), {"passives": []})
    assert "Manifold Master" in {n["name"] for n in maa} and all(n["virtual"] for n in maa)
    kn = names(SimpleNamespace(virtual_ascendancy=knight.ASCENDANCY), {"passives": []})
    assert [n["name"] for n in kn] == list(dict.fromkeys(n for n, _t, _p in knight.lines_of(knight.default_allocation())))
    for asc in shadow.ASCENDANCIES:
        build = SimpleNamespace(virtual_ascendancy=asc)
        got = {n["name"] for n in names(build, {"passives": []})}
        assert got and got == set(shadow.nodes_of(build, asc))


def test_solo_self_found_sits_beside_hardcore_and_the_gear_tier_stays():
    """(UI7; THE USER 10 Dec) only the 'Solo self-found' box moves, into Character right after Hardcore; the 'Gear tier,
    solo self-found only' select stays in Budget & goal."""
    import re
    from pathlib import Path

    html = (Path(__file__).resolve().parents[1] / "builder" / "web" / "static" / "index.html").read_text(encoding="utf-8")
    sections = dict(re.findall(r'<section id="(sec-[a-z]+)">(.*?)</section>', html, re.S))
    character, budget = sections["sec-character"], sections["sec-budget"]
    assert 'id="ssf"' in character and 'id="ssf"' not in budget and html.count('id="ssf"') == 1
    assert character.index('id="ssf"') > character.index('id="hardcore"')
    between = character[character.index('id="hardcore"'):character.index('id="ssf"')]
    assert between.count("id=") == 1  # nothing else between the two boxes (only the Hardcore box's own id)
    assert 'id="gear_tier"' in budget and 'id="gear_tier"' not in character
