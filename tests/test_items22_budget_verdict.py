"""ITEMS22 (16 Dec 2026; AUDIT99 A67-379 + A67-360): the Budget check names every low-confidence label, and a build within
budget only on guessed prices (estimate (LOW), extrapolated, capped, unknown) is a warning, not a pass. Pure."""
from __future__ import annotations

from builder.report import budget_verdict as bv


def test_low_labels_are_read_in_every_wording():
    for label in ("low", "unknown", "estimate (LOW)", "low (this version's trade floor, RESEARCH52 23 Nov)",
                  "estimate (extrapolated: 5 tier-1 lines, the samples hold 4)", "capped at 500 divine: ...",
                  "price unknown"):
        assert bv.is_low(label), label
    for label in ("high", "calibrated 2026-12-15 (40 trade samples)", "estimate (HIGH)", "owned", None, ""):
        assert not bv.is_low(label), label
    assert not bv.is_guessed("low")  # (a thin-listing unique price: named, not a warning)
    assert bv.is_guessed("estimate (LOW)") and bv.is_guessed("estimate (extrapolated: x)")


def _result(conf: str, ok: bool, shopping_conf: str = "calibrated") -> dict:
    return {"gear": {"Weapon 1": {"name": "Morior Invictus", "confidence": conf},
                     "Ring 1": {"name": "Rare Ring", "confidence": "calibrated 2026-12-15 (40 trade samples)"},
                     "Helmet": {"name": "Mine", "confidence": "estimate (LOW)", "owned": True}},
            "shopping": {"items": [{"kind": "rare", "slot": "Ring 1", "name": "Rare Ring", "confidence": shopping_conf}]},
            "checks": [{"label": "Budget", "ok": ok, "delivered": "9.00 divine", "note": "poe.ninja prices"}]}


def test_within_budget_on_a_guess_is_a_warning():
    result = _result("estimate (LOW)", True)
    assert bv.low_names(result["gear"]) == ["Morior Invictus"]  # (A67-379; the owned item isn't counted)
    assert bv.settle(result) == ["Morior Invictus"]
    check = result["checks"][0]
    assert check["ok"] is None and check["warning"] is True and "Morior Invictus" in check["note"]
    once = dict(check)
    bv.settle(result)  # idempotent
    assert result["checks"][0] == once


def test_an_extrapolated_rare_in_the_shopping_list_warns_too():
    result = _result("high", True, "estimate (extrapolated: 5 tier-1 lines)")
    assert bv.settle(result) == ["Rare Ring"] and result["checks"][0]["ok"] is None


def test_over_budget_stays_a_fail_and_clean_results_pass():
    over = _result("estimate (LOW)", False)
    bv.settle(over)
    assert over["checks"][0]["ok"] is False and "within budget only" not in over["checks"][0]["note"]
    clean = _result("high", True)
    assert bv.settle(clean) == [] and clean["checks"][0] == {"label": "Budget", "ok": True, "delivered": "9.00 divine",
                                                             "note": "poe.ninja prices"}


def test_run_and_the_web_reload_settle_the_verdict():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    run = (root / "builder" / "search" / "run.py").read_text(encoding="utf-8")
    app = (root / "builder" / "web" / "app.py").read_text(encoding="utf-8")
    assert "low_names(final[\"gear\"])" in run and run.count("budget_verdict.settle(result)") == 1
    assert app.count("budget_verdict.settle(result)") == 1
