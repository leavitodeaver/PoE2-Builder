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


def test_the_request_takes_a_mods_minimum():
    from builder.request.schema import BuildRequest

    got = BuildRequest(slot_picks=[{"slot": "Boots", "mods": [{"group": "MovementVelocity", "line": "#% increased Movement Speed", "min": 20}]}])
    assert got.slot_picks[0].mods[0].min == 20
