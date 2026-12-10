"""UI7 (the manager, 10 Dec 15:08, LAUNCH-CRITICAL): the 1.0 classes in the request form. /api/options lists the classes
as the search has them (builder/preview add_class: the Duelist with Master at Arms and the Knight, the Shadow with the
Assassin and the Infiltrator, whatever the preview modules add), marks the added ones (preview_classes) for the 1.0
asterisk, and the form's check (issues_of: the same preview data) accepts them. Pure: the real data, no PoB."""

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
