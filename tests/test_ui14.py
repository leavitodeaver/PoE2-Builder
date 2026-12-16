"""UI14 (16 Dec 2026): the mechanics catalog's 1.0 terms, a stored catalog that follows catalog edits, and THE USER's
Mechanics page rendering the 1.0 catalog end to end (headless: nothing on screen)."""

import json
import shutil

import pytest

from builder.ledger import mechanics

# the entries UI14 added for the 1.0 overlay's terms (ledger/mechanics/catalog.yaml, "1.0 terms")
ENTRIES_10 = ("stealth-ambush", "buried-wind-blades", "ready-stance", "strike-boosts-10", "dash", "blocking-skills",
              "electrified-impales", "weapon-penetration-local", "main-hand-rules", "whispers-of-the-damned", "honour-valour",
              "cultural-standards", "ruzhan-fire-rune", "fangs-of-agnar", "hobble", "verisium-sentry", "holyflame-link",
              "broken-stance-magnitude", "fissure-branch", "trap-rearm", "bleed-refresh", "armour-to-allies",
              "presence-zero-chaos-res", "tamed-beast-mods", "umbral-souls", "rain-skills-10", "totem-limit-by-kind")


def test_the_1_0_entries_are_in_the_catalog():
    ids = {e["id"] for e in mechanics.catalog_entries()}
    assert not set(ENTRIES_10) - ids


def test_a_1_0_gap_names_its_lane():
    # the brief's rule: a term that moves damage and nobody models is a "FOR <lane>", never a silent plan
    for e in mechanics.catalog_entries():
        if e["id"] in ENTRIES_10 and "Not read" in e.get("handling", "") and "UNDERCOUNT" in e.get("handling", ""):
            assert "FOR " in e["plan"]["how"], e["id"]


def _copy_inputs(tmp_path, monkeypatch):
    for name in ("catalog.yaml", "families.yaml", "keywords_poe2db.json"):
        shutil.copy(mechanics.MECH_DIR / name, tmp_path / name)
    monkeypatch.setattr(mechanics, "MECH_DIR", tmp_path)


def test_the_inputs_stamp_follows_the_catalog_files(tmp_path, monkeypatch):
    _copy_inputs(tmp_path, monkeypatch)
    before = mechanics.inputs_stamp()
    assert mechanics.inputs_stamp() == before
    for name in ("catalog.yaml", "families.yaml", "keywords_poe2db.json"):
        path = tmp_path / name
        text = path.read_bytes()
        path.write_bytes(text + b"\n")
        assert mechanics.inputs_stamp() != before, name
        path.write_bytes(text)
    assert mechanics.inputs_stamp() == before


def test_the_inputs_stamp_ignores_line_ends(tmp_path, monkeypatch):
    # checkouts sharing one data folder hold the catalog with LF or CRLF (git's autocrlf): one stamp for both, so they
    # don't rebuild each other's stored copy
    _copy_inputs(tmp_path, monkeypatch)
    for name in ("catalog.yaml", "families.yaml", "keywords_poe2db.json"):
        path = tmp_path / name
        path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
    lf = mechanics.inputs_stamp()
    for name in ("catalog.yaml", "families.yaml", "keywords_poe2db.json"):
        path = tmp_path / name
        path.write_bytes(path.read_bytes().replace(b"\n", b"\r\n"))
    assert mechanics.inputs_stamp() == lf


def _web_with(tmp_path, monkeypatch, stored):
    from builder.web import app as web

    if stored is not None:
        (tmp_path / "mechanics.json").write_text(json.dumps(stored), encoding="utf-8")
    monkeypatch.setattr(web.data, "dir", tmp_path)
    built = []

    def build(folder):
        built.append(folder)
        return {"inputs": mechanics.inputs_stamp(), "summary": {"mechanics": 1}, "mechanics": []}

    monkeypatch.setattr(mechanics, "build", build)
    return web, built


def test_a_stored_catalog_from_other_inputs_is_rebuilt(tmp_path, monkeypatch):
    # before UI14 the first stored mechanics.json was served for good, so a catalog edit never reached the page
    web, built = _web_with(tmp_path, monkeypatch, {"summary": {"mechanics": 99}, "mechanics": []})  # no stamp: old
    served = web.mechanics_catalog()
    assert built == [tmp_path] and served["summary"]["mechanics"] == 1
    assert json.loads((tmp_path / "mechanics.json").read_text(encoding="utf-8"))["inputs"] == mechanics.inputs_stamp()
    assert web.mechanics_catalog()["summary"]["mechanics"] == 1 and built == [tmp_path]  # now current: not rebuilt


def test_a_current_stored_catalog_is_served_as_stored(tmp_path, monkeypatch):
    web, built = _web_with(tmp_path, monkeypatch, {"inputs": mechanics.inputs_stamp(), "summary": {"mechanics": 7},
                                                   "mechanics": []})
    assert web.mechanics_catalog()["summary"]["mechanics"] == 7 and built == []


def test_a_missing_stored_catalog_is_built(tmp_path, monkeypatch):
    web, built = _web_with(tmp_path, monkeypatch, None)
    assert web.mechanics_catalog()["summary"]["mechanics"] == 1 and built == [tmp_path]


def test_the_mechanics_page_renders_the_1_0_catalog(tmp_path):
    # (UI14 row 3, A67-312's follow-up) the page as THE USER opens it, with the data folder the app runs on (the 1.0
    # overlay's while it is active): a server in this process, headless Edge (no window, its own profile) reading the
    # DOM after mechanics.js ran. The catalog is built (and stored) first, as the endpoint would on a first load.
    import re
    import subprocess
    import threading
    import time

    import uvicorn

    from builder.web import app as web
    from test_ui8 import _edge
    from test_ui9 import _free_port

    edge = _edge()
    if edge is None:
        pytest.skip("no Edge to read the page with")
    if not (web.data.dir / "coverage-report.json").exists():
        pytest.skip("no coverage report in the data folder")
    catalog = web.mechanics_catalog()
    assert catalog["inputs"] == mechanics.inputs_stamp()
    by_id = {m["id"]: m for m in catalog["mechanics"]}
    assert not set(ENTRIES_10) - set(by_id)
    unplanned = [m["name"] for m in catalog["mechanics"] if (m["lines"]["linked"] or m["gem_count"]) and not m.get("plan")]
    assert not unplanned
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(web.app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(200):
            if server.started:
                break
            time.sleep(0.1)
        done = subprocess.run([str(edge), "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                               f"--user-data-dir={tmp_path / 'profile'}", "--virtual-time-budget=30000", "--dump-dom",
                               f"http://127.0.0.1:{port}/mechanics"],
                              capture_output=True, text=True, encoding="utf-8", timeout=240, stdin=subprocess.DEVNULL)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    dom = done.stdout
    assert "didn't load" not in dom
    summary = re.search(r'id="summary"[^>]*>([^<]*)<', dom)
    assert summary and summary.group(1).startswith(f"{catalog['summary']['mechanics']} mechanics ("), summary
    shown = re.search(r'id="shown"[^>]*>([^<]*)<', dom)
    assert shown and shown.group(1).startswith(f"{len(catalog['mechanics'])} shown"), shown
    cards = dom.count('class="mech"')
    assert cards == min(300, len(catalog["mechanics"]))
    # every drawn card with lines or gems carries a plan; "to plan" only on the ones with none (keywords no line uses)
    no_plan = [m for m in catalog["mechanics"][:300] if not m.get("plan")]
    assert dom.count("<b>Plan: </b>to plan") == len(no_plan)
    assert all(not (m["lines"]["linked"] or m["gem_count"]) for m in no_plan)
    first = catalog["mechanics"][0]["name"]
    assert first.replace("&", "&amp;").replace("'", "&#39;") in dom or first in dom
    drawn_10 = [i for i in ENTRIES_10 if by_id[i]["name"].replace("'", "&#39;") in dom or by_id[i]["name"] in dom]
    ranked_10 = [i for i in ENTRIES_10 if catalog["mechanics"].index(by_id[i]) < 300]
    assert set(ranked_10) <= set(drawn_10)
