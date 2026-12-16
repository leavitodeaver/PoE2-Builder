"""MAINFIX1 (AUDIT96 A67-312): the Mechanics page with the PoB 1.0 data overlay on. The overlay's dump folder
(builder.data.data_dir() with builder.pob.data10 active) is made without a coverage-report.json, so /api/mechanics raised
FileNotFoundError and the page drew nothing. The catalog now audits the folder it reads and stores the report there."""

import json
import shutil

from builder.ledger import mechanics


def _fake_audit(calls):
    def audit(data_dir=None, league=None):
        calls.append(data_dir)
        return {"records": [], "summary": {}, "made_for": str(data_dir), "tags": {"a"}}
    return audit


def test_a_folder_without_a_report_gets_its_own_audit_stored(tmp_path, monkeypatch):
    from builder.ledger import coverage

    calls = []
    monkeypatch.setattr(coverage, "audit", _fake_audit(calls))
    report = mechanics.stored_report(tmp_path)
    assert calls == [tmp_path]  # the folder's OWN audit, not another folder's report
    assert report["made_for"] == str(tmp_path) and report["tags"] == ["a"]
    assert json.loads((tmp_path / "coverage-report.json").read_text(encoding="utf-8")) == report
    assert mechanics.stored_report(tmp_path) == report and calls == [tmp_path]  # stored: audited once


def test_the_catalog_builds_from_a_folder_without_a_report(tmp_path, monkeypatch):
    # the overlay's case: coverage.json / gems.json present, coverage-report.json absent (data/pob-<commit>-d10-<stamp>/)
    from builder.data import data_dir
    from builder.ledger import coverage

    for name in ("coverage.json", "gems.json"):
        shutil.copy(data_dir() / name, tmp_path / name)
    calls = []
    monkeypatch.setattr(coverage, "audit", _fake_audit(calls))
    cat = mechanics.build(tmp_path)
    assert calls == [tmp_path] and cat["summary"]["mechanics"] > 25


def test_the_mechanics_page_adopts_its_search_box_before_the_catalog_arrives():
    # a slow first catalog (the audit) or a failed one leaves a working search box and says why on the page
    from builder.web.app import STATIC

    script = (STATIC / "mechanics.js").read_text(encoding="utf-8")
    load = script[script.index("async function load()"):]
    assert script.count('Match.adopt(document.getElementById("q"))') == 1
    assert load.index("Match.adopt(") < load.index('fetch("/api/mechanics")')
    assert "response.ok" in load
