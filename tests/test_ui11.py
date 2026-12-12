"""(UI11) The Build page's inventory screen. THE USER, 11 Dec 2026: "Ideally, the build page would use a version of the
game's inventory screen, so you could just click on a slot, add whatever piece of gear you want in that slot, and then
the optimizer builds around those choices as well", and "that needs to account for the alterations to that screen as
well, like ritualist having 3 ring slots and master at arms having 3 weapon swaps".

The server side (/api/slots/layout, /api/slots/options, /api/slots/card over SLOTS1's builder/request/slot_picks.py) is
checked directly; the page (builder/web/static/inventory.js) in headless Edge (no window) driven with real mouse and
keyboard input over the DevTools protocol (tests/edge_drive.mjs), against a server in this process."""

import json
import pathlib
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _web():
    from builder.web import app as web

    return web


def test_layout_follows_the_request():
    from builder.request import slot_picks

    web = _web()
    every = web.slots_layout({})
    slots = {s["slot"]: s for s in every["slots"]}
    assert set(slot_picks.pick_slots()) == set(slots), "the screen shows every slot a pick may name"
    assert slots["Helmet"]["state"] == "yes" and slots["Helmet"]["holds"] == ["Helmet"]
    assert "Ring" in slots["Ring 3"]["holds"] and slots["Ring 3"]["state"] in ("if", "no")
    assert every["notes"], "the notes on screen changes that move items within slots"
    never = {s["slot"]: s for s in web.slots_layout({"weapon_swap": "never"})["slots"]}
    assert never["Weapon 1 Swap"]["state"] == "no" and "never" in never["Weapon 1 Swap"]["why"]
    # the third ring: an "if" slot naming what gives it while a giver's ascendancy is possible, "no" once it is banned
    givers = slot_picks._givers(web.data, slot_picks.EXTRA_RING_LINE)
    with_ascendancy = [h for _, h in givers if h]
    if not with_ascendancy:
        pytest.skip("no ascendancy gives '+1 Ring Slot' in this data")
    ritual = with_ascendancy[0]
    ring3 = {s["slot"]: s for s in web.slots_layout({"ascendancies": [ritual]})["slots"]}["Ring 3"]
    assert ring3["state"] == "if" and ritual in ring3["why"], ring3
    others = [a for a in web.data.ascendancies if a not in with_ascendancy][:1]
    ring3 = {s["slot"]: s for s in web.slots_layout({"ascendancies": others})["slots"]}["Ring 3"]
    assert ring3["state"] == "no", ring3


def test_a_slot_offers_only_what_fits_it():
    web = _web()
    rings = web.slots_options("Ring 1")
    assert rings["classes"] == ["Ring"] and rings["uniques"] and rings["bases"] and rings["mods"]
    ring_uniques = {u["name"] for u in web.data.uniques if u.get("type") == "Ring"}
    assert set(rings["uniques"]) <= ring_uniques
    assert not set(rings["uniques"]) & {u["name"] for u in web.data.uniques if u.get("type") == "Amulet"}
    with pytest.raises(Exception):
        web.slots_options("Ring 9")


def test_each_kind_of_pick_has_its_card():
    web = _web()
    ring = web.slots_options("Ring 1")
    unique = web.slots_card(web.SlotCardBody(slot="Ring 1", unique=ring["uniques"][0]))
    assert unique["error"] is None and unique["card"]["rarity"] in ("UNIQUE", "RELIC") and unique["card"]["name"] == ring["uniques"][0]
    base = web.slots_card(web.SlotCardBody(slot="Ring 1", base=ring["bases"][0]["name"]))
    assert base["card"]["rarity"] == "NORMAL" and base["card"]["base"] == ring["bases"][0]["name"]
    mod = ring["mods"][0]
    rare = web.slots_card(web.SlotCardBody(slot="Ring 1", base=ring["bases"][0]["name"], mods=[mod]))
    assert rare["card"]["rarity"] == "RARE" and any(m["text"] == mod["line"] for m in rare["card"]["mods"])
    anybase = web.slots_card(web.SlotCardBody(slot="Ring 1", mods=[mod]))
    assert anybase["card"]["rarity"] == "RARE" and "any Ring 1 base" in anybase["card"]["base"]
    helmet = web.slots_options("Helmet")["bases"][0]["name"]
    pasted = web.slots_card(web.SlotCardBody(slot="Helmet", text=f"Item Class: Helmets\nRarity: Rare\nGale Crown\n{helmet}\n"
                                                                    "--------\nItem Level: 70\n--------\n+62 to maximum Life"))
    assert pasted["error"] is None and pasted["card"]["name"] == "Gale Crown" and "Helmet" in pasted["slots"]
    made_up = web.slots_card(web.SlotCardBody(slot="Helmet", text="Rarity: Rare\nGale Crown\nNo Such Base\n+62 to maximum Life"))
    assert made_up["error"], "a paste whose base PoB doesn't know is refused, with the reason"
    assert web.slots_card(web.SlotCardBody(slot="Helmet"))["error"]


def _node():
    found = sorted((ROOT / "tools" / "node").glob("node-*/node.exe"))
    return found[-1] if found else None


def test_the_inventory_screen_with_real_input(tmp_path):
    # a ring slot's unique picker lists rings; the pick shows in the slot, joins the Requirements list and the
    # request's slot_picks; removing it from the Requirements list clears the slot; a rare with a must-have mod on the
    # boots; a required unique no slot holds shows dimmed in its slot and one click pins it there; Weapon swap 'never'
    # turns weapon set 2's tab off
    import threading
    import time

    import uvicorn

    from test_ui8 import _edge

    if _edge() is None or _node() is None:
        pytest.skip("no Edge or Node.js to drive the page with")
    from builder.web.app import app

    from test_ui9 import _free_port

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    slot = "#inventory [data-slot='{}']"
    row = ".picker-panel .picker-row"
    picks = "JSON.stringify(readForm().slot_picks.map(p => [p.slot, p.unique || p.base || (p.text ? 'paste' : ''), (p.mods || []).length]))"
    plan = {"url": f"http://127.0.0.1:{port}/#/build", "width": 1400, "height": 1100, "settle": 15000, "steps": [
        {"eval": "'SLOTS ' + document.querySelectorAll('#inventory .inv-slot').length"},
        {"eval": "'NULLTEXT ' + document.getElementById('inventory').innerText.split(/\\s+/).includes('null')"},
        {"click": slot.format("Ring 1")}, {"wait": 1200},
        {"click": "#inventory .inv-unique"}, {"wait": 1200},
        {"eval": "'RINGLIST ' + JSON.stringify([...[...document.querySelectorAll('.picker-panel')].find(p => p.getClientRects().length).querySelectorAll('.picker-row')].map(r => r.dataset.name || r.textContent).slice(0, 200))"},
        {"click": row}, {"wait": 2000},
        {"eval": f"'AFTERPICK ' + {picks} + ' | ' + JSON.stringify(readForm().require.uniques)"},
        {"click": "#inventory .inv-close"}, {"wait": 500},
        {"click": "#chips-require-uniques .chip-x"}, {"wait": 1500},
        {"eval": f"'AFTERREMOVE ' + {picks}"},
        {"click": slot.format("Boots")}, {"wait": 1000},
        {"click": "#inventory .inv-kinds button", "text": "Rare with mods"}, {"wait": 2500},
        {"click": "#inventory .inv-mod"}, {"type": "movement speed"}, {"wait": 1200},
        {"click": row}, {"wait": 1000},
        {"click": "#inventory .inv-use"}, {"wait": 1500},
        {"eval": f"'AFTERRARE ' + {picks}"},
        {"click": "#inventory .inv-close"}, {"wait": 500},
        {"click": "input[placeholder^='Add a unique']"}, {"type": "Ingenuity"}, {"wait": 1200},
        {"click": row}, {"wait": 2000},
        {"eval": "'GHOST ' + JSON.stringify([...document.querySelectorAll('#inventory .inv-ghost')].map(b => [b.dataset.slot, b.querySelector('.inv-name').textContent]))"},
        {"click": "#inventory .inv-ghost"}, {"wait": 2000},
        {"eval": f"'PINNED ' + {picks}"},
        {"eval": "(() => { const s = document.getElementById('weapon_swap'); s.value = 'never'; s.dispatchEvent(new Event('change', {bubbles: true})); return 'never'; })()"},
        {"wait": 2000},
        {"eval": "'TABS ' + JSON.stringify([...document.querySelectorAll('#inventory .inv-set')].map(t => [t.textContent, t.disabled]))"},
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
    assert int(said["SLOTS"]) >= 15, said
    assert said["NULLTEXT"] == "false", "the panel showed the text 'null' (replaceChildren / append of a null)"
    from builder.web import app as web

    rings = set(web.slots_options("Ring 1")["uniques"])
    listed = json.loads(said["RINGLIST"])
    # (a row reads its art, or a lettered placeholder where the user has no art for it, then the name and its line)
    strays = [name for name in listed if not any(r in name for r in rings)]
    assert listed and not strays, strays
    picked, required = said["AFTERPICK"].split(" | ")
    picked = json.loads(picked)
    assert len(picked) == 1 and picked[0][0] == "Ring 1" and picked[0][1] in rings
    assert json.loads(required) == [picked[0][1]], "a picked unique is a required unique"
    assert json.loads(said["AFTERREMOVE"]) == [], "removing it from Requirements clears its slot"
    assert json.loads(said["AFTERRARE"]) == [["Boots", "", 1]]
    ghost = json.loads(said["GHOST"])
    assert ghost == [["Belt", "Ingenuity"]], ghost
    assert ["Belt", "Ingenuity", 0] in json.loads(said["PINNED"])
    tabs = json.loads(said["TABS"])
    assert tabs[0] == ["Weapon set 1", False] and tabs[1][1] is True, tabs
