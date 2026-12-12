"""(UI12; AUDIT82 A67-169) The 'may go in weapon swap' tick. SLOTS1 (befaa556a, 1bb74e936; THE USER 11 Dec: a required
Benevolence went to weapon swap "instead of the primary") puts a required weapon / off-hand in WEAPON SET 1 unless the
user ticks it (request.weapon_swap_items), and Check request BLOCKS (rule hands_set1) when the unticked ones can't fit
set 1. The tick sits on each required weapon / off-hand's Requirements entry and in a row on the inventory screen (the
same tick); it is saved with the request and comes back on reload; Weapon swap 'never' turns it off."""

import json
import pathlib
import subprocess

import pytest

from test_ui11 import _node

ROOT = pathlib.Path(__file__).resolve().parents[1]
THREE = ["Liminal Coil", "Cursecarver", "Rathpith Globe"]  # (two Wands and a Focus: 3 hands; test_slots1_set_one)


def test_options_name_the_hand_classes():
    from builder.data.rules import OFF_HAND_ITEMS
    from builder.web import app as web

    got = web.options()
    hands = set(got["hand_classes"])
    assert set(OFF_HAND_ITEMS) <= hands and set(web.data.weapon_types) <= hands
    assert "Ring" not in hands and "Body Armour" not in hands
    assert all(got["unique_types"][name] in hands for name in THREE)


def test_the_tick_with_real_input(tmp_path):
    # three required hand items (3 hands) block Check request (hands_set1); ticking Rathpith Globe in the inventory
    # screen's row sends weapon_swap_items and clears it, ticks its Requirements entry too; the tick survives a
    # save-and-load round trip (writeForm(readForm())); Weapon swap 'never' disables it and sends none
    import threading
    import time

    import uvicorn

    from test_ui8 import _edge
    from test_ui9 import _free_port

    if _edge() is None or _node() is None:
        pytest.skip("no Edge or Node.js to drive the page with")
    from builder.web.app import app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    row = ".picker-panel .picker-row"
    rules = ("fetch('/api/validate', {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(readForm())})"
             ".then(r => r.json()).then(j => 'TAG ' + JSON.stringify(j.issues.filter(i => /weapon set 1/.test(i.message)).map(i => i.level)))")
    state = ("'TAG ' + JSON.stringify({items: readForm().weapon_swap_items, "
             "inv: [...document.querySelectorAll('#inventory .inv-swap-ticks input')].map(b => [b.getAttribute('aria-label'), b.checked, b.disabled]), "
             "chips: [...document.querySelectorAll('#chips-require-uniques .swap-ok input')].map(b => [b.getAttribute('aria-label'), b.checked])})")
    steps = [{"eval": "'READY ' + !!document.getElementById('inventory')"}]
    for name in THREE:
        steps += [{"click": "input[placeholder^='Add a unique']"}, {"type": name}, {"wait": 1200}, {"click": row}, {"wait": 1500}]
    steps += [
        {"eval": rules.replace("TAG", "BLOCKED")},
        {"eval": state.replace("TAG", "BEFORE")},
        {"click": "#inventory .inv-swap-ticks input[aria-label='Rathpith Globe may go in weapon swap']"}, {"wait": 2000},
        {"eval": state.replace("TAG", "TICKED")},
        {"eval": rules.replace("TAG", "CLEARED")},
        {"eval": "(() => { writeForm(JSON.parse(JSON.stringify(readForm()))); return 'RELOADED'; })()"}, {"wait": 2500},
        {"eval": state.replace("TAG", "AFTERLOAD")},
        {"eval": "(() => { const s = document.getElementById('weapon_swap'); s.value = 'never'; s.dispatchEvent(new Event('change', {bubbles: true})); return 'never'; })()"},
        {"wait": 2000},
        {"eval": state.replace("TAG", "NEVER")},
    ]
    plan = {"url": f"http://127.0.0.1:{port}/#/build", "width": 1400, "height": 1100, "settle": 15000, "steps": steps}
    try:
        for _ in range(300):
            if server.started:
                break
            time.sleep(0.1)
        plan_file = tmp_path / "plan.json"
        plan_file.write_text(json.dumps(plan), encoding="utf-8")
        done = subprocess.run([str(_node()), str(ROOT / "tests" / "edge_drive.mjs"), str(plan_file)], capture_output=True,
                              text=True, encoding="utf-8", timeout=300, stdin=subprocess.DEVNULL)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    out = json.loads(done.stdout[done.stdout.index("["):])
    said = {line.split(" ", 1)[0]: line.split(" ", 1)[1] for line in out if isinstance(line, str) and " " in line}
    assert not [line for line in out if isinstance(line, str) and line.startswith("no ")], out
    assert json.loads(said["BLOCKED"]) == ["error"], said
    label = "Rathpith Globe may go in weapon swap"
    before = json.loads(said["BEFORE"])
    assert before["items"] == [] and sorted(b[0] for b in before["inv"]) == sorted(f"{n} may go in weapon swap" for n in THREE)
    assert not any(b[1] for b in before["inv"] + before["chips"])
    ticked = json.loads(said["TICKED"])
    assert ticked["items"] == ["Rathpith Globe"], ticked
    assert [label, True] in ticked["chips"], "the Requirements entry shows the same tick"
    assert json.loads(said["CLEARED"]) == [], said
    after = json.loads(said["AFTERLOAD"])
    assert after["items"] == ["Rathpith Globe"] and [label, True, False] in after["inv"], after
    never = json.loads(said["NEVER"])
    assert never["items"] == [] and all(b[2] for b in never["inv"]), never


def test_a_must_have_mods_minimum_with_real_input(tmp_path):
    # (the manager 11 Dec 22:14, item 2) Boots, 'Rare with mods', movement speed, 'at least' 20 typed in its box, Use:
    # slot_picks carries min 20; a save-and-load round trip keeps it; the editor reopened shows it in the box
    import threading
    import time

    import uvicorn

    from test_ui8 import _edge
    from test_ui9 import _free_port

    if _edge() is None or _node() is None:
        pytest.skip("no Edge or Node.js to drive the page with")
    from builder.web.app import app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    row = ".picker-panel .picker-row"
    picks = "JSON.stringify(readForm().slot_picks.map(p => [p.slot, (p.mods || []).map(m => m.min ?? null)]))"
    plan = {"url": f"http://127.0.0.1:{port}/#/build", "width": 1400, "height": 1100, "settle": 15000, "steps": [
        {"click": "#inventory [data-slot='Boots']"}, {"wait": 1000},
        {"click": "#inventory .inv-kinds button", "text": "Rare with mods"}, {"wait": 2500},
        {"click": "#inventory .inv-mod"}, {"type": "movement speed"}, {"wait": 1200},
        {"click": row}, {"wait": 1000},
        {"click": "#inventory .inv-min"}, {"type": "20"}, {"wait": 300},
        {"click": "#inventory .inv-use"}, {"wait": 1500},
        {"eval": f"'PICKED ' + {picks}"},
        {"eval": "(() => { writeForm(JSON.parse(JSON.stringify(readForm()))); return 'RELOADED'; })()"}, {"wait": 2500},
        {"eval": f"'AFTERLOAD ' + {picks}"},
        {"click": "#inventory [data-slot='Boots']"}, {"wait": 1500},
        {"eval": "'BOX ' + JSON.stringify([...document.querySelectorAll('#inventory .inv-min')].map(b => b.value))"},
        {"eval": "'TOP ' + JSON.stringify([...document.querySelectorAll('#inventory .inv-min')].map(b => [b.max, b.placeholder]))"},
        {"eval": "'HINT ' + JSON.stringify(document.querySelector('#inventory .inv-editor, #inventory').innerText.includes(\"doesn't hold\"))"},
    ]}
    try:
        for _ in range(300):
            if server.started:
                break
            time.sleep(0.1)
        plan_file = tmp_path / "plan.json"
        plan_file.write_text(json.dumps(plan), encoding="utf-8")
        done = subprocess.run([str(_node()), str(ROOT / "tests" / "edge_drive.mjs"), str(plan_file)], capture_output=True,
                              text=True, encoding="utf-8", timeout=300, stdin=subprocess.DEVNULL)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    out = json.loads(done.stdout[done.stdout.index("["):])
    said = {line.split(" ", 1)[0]: line.split(" ", 1)[1] for line in out if isinstance(line, str) and " " in line}
    assert not [line for line in out if isinstance(line, str) and line.startswith("no ")], out
    assert json.loads(said["PICKED"]) == [["Boots", [20]]], said
    assert json.loads(said["AFTERLOAD"]) == [["Boots", [20]]], said
    assert json.loads(said["BOX"]) == ["20"], said
    # (A67-177: SLOTS2 enforces the minimum) the box shows the best tier's top roll; no 'not held to it' text is left
    from builder.web import app as web

    top = next(m["top"] for m in web.slots_options("Boots")["mods"] if m["group"] == "MovementVelocity")
    assert json.loads(said["TOP"]) == [[f"{top:g}", f"≤ {top:g}"]], said
    assert json.loads(said["HINT"]) is False, said


def test_the_request_takes_a_mods_minimum():
    from builder.request.schema import BuildRequest

    got = BuildRequest(slot_picks=[{"slot": "Boots", "mods": [{"group": "MovementVelocity", "line": "#% increased Movement Speed", "min": 20}]}])
    assert got.slot_picks[0].mods[0].min == 20


def _plain_without_preview_uniques(monkeypatch, web):
    """The plain data as on t178b (ITEMS4 dropped its copy of the 1.0 tool uniques, Benevolence among them): none of the preview uniques, so the
    page offers them only if it reads the form's data (form_data), as the request check does."""
    from builder import preview

    names = set(preview.unique_names()) | {"Benevolence"}  # (on ui-inv Benevolence is a plain-data copy: ITEMS2)
    plain = [u for u in web.data.uniques if u["name"] not in names]
    monkeypatch.setitem(web.data.__dict__, "uniques", plain)
    monkeypatch.setitem(web.data.__dict__, "unique_names", sorted({u["name"] for u in plain}))
    return names


def test_the_page_offers_the_1_0_preview_uniques(monkeypatch):
    # (AUDIT84 A67-176, THE USER's Benevolence) the Requirements list, each unique's class (the swap tick), the slot
    # pickers and the item card read the form's data; under 0.5 nothing changes (form_data is the plain data)
    from builder import rules10
    from builder.web import app as web

    if not rules10.on():
        pytest.skip("the 1.0 rules are off (POE2_RULES=0.5): form_data is the plain data")
    names = _plain_without_preview_uniques(monkeypatch, web)
    shown = web.form_data()
    assert "Benevolence" in shown.unique_names and "Benevolence" not in web.data.unique_names
    got = web.options()
    assert set(shown.unique_names) <= set(got["lists"]["uniques"])
    assert names & set(shown.unique_names) <= set(got["unique_types"])
    assert got["unique_types"]["Benevolence"] in got["hand_classes"]
    weapon = web.slots_options("Weapon 1")
    assert "Benevolence" in weapon["uniques"]
    from builder.request import slot_picks

    fitting = {u["name"] for u in shown.uniques if u["name"] in names
               and slot_picks.fits(shown, "Weapon 1", u.get("type") or "", u.get("subType"))}
    assert fitting <= set(weapon["uniques"]), fitting - set(weapon["uniques"])
    hidden = {b["name"] for b in shown.bases if b.get("hidden")}
    assert not hidden & {b["name"] for b in weapon["bases"]}, "a preview base is never offered as a rare"
    card = web.slots_card(web.SlotCardBody(slot="Weapon 1", unique="Benevolence"))
    assert card["error"] is None and card["card"]["name"] == "Benevolence", card
    assert web.lore_entry("unique", "Benevolence")["name"] == "Benevolence"
    assert "Benevolence" in web.search_text()["uniques"]


def test_benevolence_picked_on_the_page_with_real_input(tmp_path, monkeypatch):
    # (A67-176) with the plain data lacking every preview unique: Benevolence typed in Requirements is offered and
    # picked, gets its 'may go in weapon swap' tick, and the Weapon 1 slot's unique picker lists it
    import threading
    import time

    import uvicorn

    from builder import rules10
    from builder.web import app as web
    from test_ui8 import _edge
    from test_ui9 import _free_port

    if not rules10.on():
        pytest.skip("the 1.0 rules are off")
    if _edge() is None or _node() is None:
        pytest.skip("no Edge or Node.js to drive the page with")
    _plain_without_preview_uniques(monkeypatch, web)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(web.app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    row = ".picker-panel .picker-row"
    visible = "[...[...document.querySelectorAll('.picker-panel')].find(p => p.getClientRects().length)?.querySelectorAll('.picker-row') || []].map(r => r.dataset.name || r.textContent)"
    plan = {"url": f"http://127.0.0.1:{port}/#/build", "width": 1400, "height": 1100, "settle": 15000, "steps": [
        {"click": "input[placeholder^='Add a unique']"}, {"type": "Benevolence"}, {"wait": 1200},
        {"eval": f"'OFFERED ' + JSON.stringify({visible})"},
        {"click": row}, {"wait": 2000},
        {"eval": "'REQUIRED ' + JSON.stringify(readForm().require.uniques)"},
        {"eval": "'TICK ' + JSON.stringify([...document.querySelectorAll('#inventory .inv-swap-ticks input')].map(b => b.getAttribute('aria-label')))"},
        {"click": "#inventory [data-slot='Weapon 2']"},
        # (the slot's list loads from the server: on a busy PC a fixed wait was too short; wait for it, up to 20 s)
        {"eval": "new Promise((done) => { const t0 = Date.now(); const look = () => document.querySelector('#inventory .inv-unique') "
                 "|| Date.now() - t0 > 20000 ? done('LOADED') : setTimeout(look, 200); look(); })"},
        {"click": "#inventory .inv-unique"}, {"type": "Benevolence"}, {"wait": 2500},
        {"eval": f"'SLOTLIST ' + JSON.stringify({visible})"},
    ]}
    try:
        for _ in range(300):
            if server.started:
                break
            time.sleep(0.1)
        plan_file = tmp_path / "plan.json"
        plan_file.write_text(json.dumps(plan), encoding="utf-8")
        done = subprocess.run([str(_node()), str(ROOT / "tests" / "edge_drive.mjs"), str(plan_file)], capture_output=True,
                              text=True, encoding="utf-8", timeout=300, stdin=subprocess.DEVNULL)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    out = json.loads(done.stdout[done.stdout.index("["):])
    said = {line.split(" ", 1)[0]: line.split(" ", 1)[1] for line in out if isinstance(line, str) and " " in line}
    assert not [line for line in out if isinstance(line, str) and line.startswith("no ")], out
    assert any("Benevolence" in r for r in json.loads(said["OFFERED"])), said
    assert json.loads(said["REQUIRED"]) == ["Benevolence"], said
    assert json.loads(said["TICK"]) == ["Benevolence may go in weapon swap"], said
    assert any("Benevolence" in r for r in json.loads(said["SLOTLIST"])), said


def test_pasted_flasks_and_charms_read_into_their_slots():
    # (SLOTS2 e5bbc7ab2, the manager 12 Dec 06:09) a Life flask reads into Flask 1 (Flask 2 refuses it, naming where it
    # goes), a charm into any charm slot, each card with its properties; a weapon pasted in a swap slot reads as its
    # set 1 twin (A67-156)
    import sys

    sys.path.insert(0, str(ROOT / "tests"))
    from test_slots1_slot_picks import CHARM_PASTE, FLASK_PASTE
    from builder.web import app as web

    flask = FLASK_PASTE.replace("{line}", "")
    got = web.slots_card(web.SlotCardBody(slot="Flask 1", text=flask))
    assert got["error"] is None and got["slots"] == ["Flask 1"], got
    assert {"Recovers Life", "Consumes", "Currently has"} <= {p["name"] for p in got["card"]["properties"]}
    assert "Flask 1" in web.slots_card(web.SlotCardBody(slot="Flask 2", text=flask))["error"]
    got = web.slots_card(web.SlotCardBody(slot="Charm 3", text=CHARM_PASTE))
    assert got["error"] is None and "Charm 3" in got["slots"], got
    assert {"Lasts", "Effect"} <= {p["name"] for p in got["card"]["properties"]}
    sword = web.slots_options("Weapon 1")["bases"][0]["name"]
    got = web.slots_card(web.SlotCardBody(slot="Weapon 1 Swap", text="\n".join(["Item Class: X", "Rarity: Normal", sword])))
    assert got["error"] is None and "Weapon 1" in got["slots"], got


def test_a_pasted_charm_with_real_input(tmp_path):
    # the Charm 1 editor says what a charm paste reads; a pasted charm is read ('Read: ...' names its effect) and put in
    # the slot as an owned paste
    import sys
    import threading
    import time

    import uvicorn

    from test_ui8 import _edge
    from test_ui9 import _free_port

    sys.path.insert(0, str(ROOT / "tests"))
    from test_slots1_slot_picks import CHARM_PASTE

    if _edge() is None or _node() is None:
        pytest.skip("no Edge or Node.js to drive the page with")
    from builder.web.app import app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    plan = {"url": f"http://127.0.0.1:{port}/#/build", "width": 1400, "height": 1100, "settle": 15000, "steps": [
        {"click": "#inventory [data-slot='Charm 1']"}, {"wait": 1000},
        {"click": "#inventory .inv-kinds button", "text": "Paste from the game"}, {"wait": 800},
        {"eval": "'WHAT ' + JSON.stringify(document.querySelector('#inventory .inv-paste-what')?.textContent)"},
        {"eval": "(() => { const a = document.querySelector('#inventory .inv-paste'); a.value = " + json.dumps(CHARM_PASTE)
                 + "; a.dispatchEvent(new Event('input', {bubbles: true})); return 'PASTED'; })()"},
        {"click": "#inventory .inv-read"}, {"wait": 2000},
        {"eval": "'READ ' + JSON.stringify(document.querySelector('#inventory .inv-paste-readline')?.textContent || document.querySelector('#inventory .inv-paste-read')?.textContent)"},
        {"click": "#inventory .inv-use"}, {"wait": 1500},
        {"eval": "'PICKS ' + JSON.stringify(readForm().slot_picks.map(p => [p.slot, !!p.text, p.owned]))"},
    ]}
    try:
        for _ in range(300):
            if server.started:
                break
            time.sleep(0.1)
        plan_file = tmp_path / "plan.json"
        plan_file.write_text(json.dumps(plan), encoding="utf-8")
        done = subprocess.run([str(_node()), str(ROOT / "tests" / "edge_drive.mjs"), str(plan_file)], capture_output=True,
                              text=True, encoding="utf-8", timeout=300, stdin=subprocess.DEVNULL)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    out = json.loads(done.stdout[done.stdout.index("["):])
    said = {line.split(" ", 1)[0]: line.split(" ", 1)[1] for line in out if isinstance(line, str) and " " in line}
    assert not [line for line in out if isinstance(line, str) and line.startswith("no ")], out
    assert "A charm. Read:" in json.loads(said["WHAT"]), said
    read = json.loads(said["READ"])
    assert read.startswith("Read: ") and "Effect +18% to Chaos Resistance" in read, said
    assert json.loads(said["PICKS"]) == [["Charm 1", True, True]], said


def test_a_failed_run_says_why_on_the_run_page(tmp_path):
    # (UI12; the live check 12 Dec: a default search failed in its first second; the Run page showed every step ticked
    # and 'The run failed.' with no reason, the reason only on the Result page) the steps it got through are ticked, the
    # one it ended in is crossed, the rest untouched; the phase line names the error's last line
    import threading
    import time

    import uvicorn

    from test_ui8 import _edge
    from test_ui9 import _free_port

    if _edge() is None or _node() is None:
        pytest.skip("no Edge or Node.js to drive the page with")
    from builder.web.app import app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    run = {"id": 991, "status": "error", "error": "Traceback (most recent call last):\n  File x\nValueError: no main skill fits", "started": 0,
           "seconds": 120, "next": 2}
    events = [{"kind": "status", "message": "Starting 2 PoB workers"}, {"kind": "status", "message": "screening 40 skills"}]
    shown = ("'STEPS ' + JSON.stringify([...document.querySelectorAll('#run-steps li')].map(l => [l.className.replace('step step-', ''), "
             "l.querySelector('.step-dot').textContent])) + ' | PHASE ' + document.getElementById('run-phase').textContent")
    plan = {"url": f"http://127.0.0.1:{port}/#/run", "width": 1200, "height": 900, "settle": 12000, "steps": [
        {"eval": f"(() => {{ const run = {json.dumps(run)}; run.started = Date.now() / 1000 - 1; showSteps(run, {json.dumps(events)}); return 'ok'; }})()"},
        {"eval": shown},
        {"eval": f"(() => {{ const run = {json.dumps({**run, 'id': 992, 'status': 'done', 'error': None})}; run.started = Date.now() / 1000 - 1; showSteps(run, []); return 'ok'; }})()"},
        {"eval": shown.replace("'STEPS ", "'DONE ").replace("' | PHASE ", "' | DPHASE ")},
    ]}
    try:
        for _ in range(300):
            if server.started:
                break
            time.sleep(0.1)
        plan_file = tmp_path / "plan.json"
        plan_file.write_text(json.dumps(plan), encoding="utf-8")
        done = subprocess.run([str(_node()), str(ROOT / "tests" / "edge_drive.mjs"), str(plan_file)], capture_output=True,
                              text=True, encoding="utf-8", timeout=300, stdin=subprocess.DEVNULL)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    out = json.loads(done.stdout[done.stdout.index("["):])
    said = {}
    for line in out:
        if isinstance(line, str) and line.startswith(("STEPS ", "DONE ")):
            head, phase = line.split(" | ", 1)
            said[head.split(" ", 1)[0]] = (json.loads(head.split(" ", 1)[1]), phase.split(" ", 1)[1])
    steps, phase = said["STEPS"]
    assert steps == [["done", "✓"], ["failed", "✗"], ["todo", "3"], ["todo", "4"], ["todo", "5"]], steps
    assert phase == "The run failed: ValueError: no main skill fits", phase
    steps, phase = said["DONE"]
    assert all(s == ["done", "✓"] for s in steps) and phase == "Finished.", said


def test_olroth_follows_the_level_and_saved_results_say_what_made_them(tmp_path):
    # (UI12; GGG6 via the manager 12 Dec 07:53) a request with no Olroth value: the box is ticked from the endgame level
    # under 1.0, unticked below, and follows the level until the user clicks it; a saved request's own value stays.
    # (SEARCHB30 via the manager 12 Dec 12:02) a reloaded result says the DPS is the saved one, and that it was made by an
    # older version when it has no stamp or its stamp differs from the server's (naming what differs)
    import threading
    import time

    import uvicorn

    from builder import rules10
    from test_ui8 import _edge
    from test_ui9 import _free_port

    if _edge() is None or _node() is None:
        pytest.skip("no Edge or Node.js to drive the page with")
    from builder.web.app import app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    box = "document.getElementById('olroth_boon').checked"
    level = ("(() => { const l = document.getElementById('level'); l.value = '{v}'; l.dispatchEvent(new Event('input', {bubbles: true})); "
             "return 'L' + l.value + ' ' + " + box + "; })()")
    stamp = {"commit": "aaaa111111", "rules": "1.0", "tree": "1_0", "game_data": "game-27312575", "pob_data": None}
    now = {**stamp, "commit": "bbbb222222", "game_data": "game-27339224"}
    line = ("(() => { const r = (extra) => { const n = madeWithLine({saved_as: 'x.json', dps: {full: 4285}, ...extra}); "
            "return n ? n.className + ' :: ' + n.textContent : null; }; return 'MADE ' + JSON.stringify(["
            "r({}), r({made_with: " + json.dumps(stamp) + ", made_now: " + json.dumps(now) + "}), "
            "r({made_with: " + json.dumps(stamp) + ", made_now: " + json.dumps(stamp) + "}), "
            "madeWithLine({dps: {full: 1}})]); })()")
    plan = {"url": f"http://127.0.0.1:{port}/#/build", "width": 1400, "height": 1100, "settle": 15000, "steps": [
        {"eval": "(() => { writeForm({...structuredClone(options.defaults), level: 40, extra_weapon_set_points: null}); return 'A ' + " + box + "; })()"},
        {"eval": level.replace("{v}", "80")},
        {"eval": level.replace("{v}", "50")},
        {"eval": level.replace("{v}", "70")},
        {"click": "#olroth_boon"},
        {"eval": level.replace("{v}", "90")},
        {"eval": "'SENT ' + readForm().extra_weapon_set_points"},
        {"eval": "(() => { writeForm({...structuredClone(options.defaults), level: 30, extra_weapon_set_points: 1}); return 'SAVED ' + " + box + "; })()"},
        {"eval": line},
    ]}
    try:
        for _ in range(300):
            if server.started:
                break
            time.sleep(0.1)
        plan_file = tmp_path / "plan.json"
        plan_file.write_text(json.dumps(plan), encoding="utf-8")
        done = subprocess.run([str(_node()), str(ROOT / "tests" / "edge_drive.mjs"), str(plan_file)], capture_output=True,
                              text=True, encoding="utf-8", timeout=300, stdin=subprocess.DEVNULL)
    finally:
        server.should_exit = True
        thread.join(timeout=10)
    out = json.loads(done.stdout[done.stdout.index("["):])
    assert not [x for x in out if isinstance(x, str) and x.startswith("no ")], out
    on = rules10.on()
    assert "A false" in out, out
    assert f"L80 {str(on).lower()}" in out and "L50 false" in out and f"L70 {str(on).lower()}" in out, out
    assert f"L90 {str(not on).lower()}" in out, "a click is the user's choice: the level no longer moves it"
    assert f"SENT {0 if on else 1}" in out, out
    assert "SAVED true" in out, "a saved request's own value stays"
    made = json.loads(next(x for x in out if isinstance(x, str) and x.startswith("MADE "))[5:])
    assert "older" in made[0] and "before results recorded" in made[0], made
    assert "older" in made[1] and "code version aaaa111111 → bbbb222222" in made[1] and "game data game-27312575 → game-27339224" in made[1], made
    assert "older" not in made[2].split(" :: ")[0] and "the version the tool runs now" in made[2], made
    assert made[3] is None, "a fresh result says nothing"


def test_a_reloaded_result_carries_the_servers_stamp():
    from builder.web import app as web

    names = sorted(p.name for p in web.RESULTS_DIR.glob("*.json")) if web.RESULTS_DIR.exists() else []
    if not names:
        pytest.skip("no saved result to reload")
    got = web.get_result(names[-1])
    assert "made_now" in got  # (None until SEARCHB30's inner.made_with rides; then its dict)
    assert got["made_now"] is None or {"commit", "rules", "tree", "game_data"} <= set(got["made_now"])
