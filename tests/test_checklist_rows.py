"""The report's checklist takes a row that only says what an item gives (Pale Sovereign's Demand, Wildwood Empowerment): it carries no
basis and no confidence, and a KeyError there cost the whole result (found by SQUIRE2 on real run POE2T38419, 25 Dec 2026)."""

from __future__ import annotations

from types import SimpleNamespace

from builder.report.checklist import checklist
from builder.search import affinity, wildwood10


def test_a_row_without_basis_or_confidence_keeps_the_result(monkeypatch):
    bonus = {"text": "+10 to Strength", "on": True, "how": "pob"}
    build = SimpleNamespace(call=lambda method, **_k: {
        "active": True, "worn": [{"slot": "Helmet", "tags": ["life"]}],
        "affinities": [{"name": "Lesser Vitae", "tag": "life", "lines": [bonus]}]})
    rows = affinity.notes(build, ["Grants Lesser Vitae Affinity"])
    monkeypatch.setattr(wildwood10, "state", lambda _b: {"active": True, "slots": 1, "bonuses": [
        {"slot": 1, "key": "Ruby", "lines": ["+5% to Fire Resistance"], "applied": [True]}]})
    rows += wildwood10.notes(None)
    assert len(rows) >= 4 and all("basis" not in r and "confidence" not in r for r in rows)
    full = {"label": "A model", "value": 0.5, "basis": "its source", "confidence": "LOW"}
    items = checklist({"assumptions": [*rows, full]})
    whys = {i["title"]: i["why"] for i in items if i["kind"] == "assumption"}
    assert len(whys) == len(rows) + 1
    assert whys["A model *"] == "Assumed 0.5 (its source); PoB doesn't model it. Confidence: LOW."
    assert not any("None" in w or "()" in w or "Confidence" in w for t, w in whys.items() if t != "A model *")
