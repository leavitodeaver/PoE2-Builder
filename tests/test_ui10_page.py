"""(UI10, 21 Dec 2026) FRESH_AUDIT's findings on the page itself (A1-A4, A9), in headless Edge (no window) against a server in
this process. No PoB: the searches are stand-ins (test_ui10.Script) and the requests go to a scratch store."""

import json
import pathlib
import subprocess
import threading
import time

import pytest

from builder.request import schema
from builder.request.schema import BuildRequest
from builder.web import runs as runs_module
from builder.web.store import RequestStore
from test_ui10 import Script
from test_ui11 import _node

ROOT = pathlib.Path(__file__).resolve().parents[1]
READY = {"eval": "new Promise((done) => { const t = setInterval(() => { if (typeof options !== 'undefined' && options && "
                 "document.querySelectorAll('#ascendancies input').length) { clearInterval(t); done('READY'); } }, 200); })"}
RING = "Item Class: Rings\nRarity: Rare\nDoom Loop\nSapphire Ring\n--------\nItem Level: 80\n--------\n+30 to maximum Life"
# Fields the form reads under another name (an old main skill, an old weapon box): test_an_old_request_folds
FOLDED = {"schema_version", "main_skill", "main_skills", "weapon_type", "weapon_unique", "offhand"}


@pytest.fixture
def drive(monkeypatch, tmp_path):
    """drive(steps, script=None) -> what the steps printed, {first word: the rest}; the page is loaded and ready first."""
    import uvicorn

    from builder.web import app as web
    from test_ui8 import _edge
    from test_ui9 import _free_port

    if _edge() is None or _node() is None:
        pytest.skip("no Edge or Node.js to drive the page with")
    monkeypatch.setattr(web, "store", RequestStore(tmp_path / "requests.sqlite"))
    monkeypatch.setattr(web, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(runs_module, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(web, "refuse_on_preview_tree", lambda: None)
    monkeypatch.setattr(web, "search_tree_refusal", lambda: None)
    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(web.app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    def go(steps, manager=None):
        if manager is not None:
            monkeypatch.setattr(web, "runs", manager)
        for _ in range(300):
            if server.started:
                break
            time.sleep(0.1)
        plan = tmp_path / "plan.json"
        plan.write_text(json.dumps({"url": f"http://127.0.0.1:{port}/#/build", "width": 1400, "height": 1100, "settle": 500,
                                    "steps": [READY, *steps]}), encoding="utf-8")
        done = subprocess.run([str(_node()), str(ROOT / "tests" / "edge_drive.mjs"), str(plan)], capture_output=True, text=True,
                              encoding="utf-8", timeout=240, stdin=subprocess.DEVNULL)
        out = json.loads(done.stdout[done.stdout.index("["):])
        assert "READY" in out, out
        assert not [x for x in out if isinstance(x, str) and x.startswith("no ")], out
        return {x.split(" ", 1)[0]: x.split(" ", 1)[1] for x in out if isinstance(x, str) and " " in x}

    go.store = web.store
    go.data = web.data
    yield go
    server.should_exit = True
    thread.join(timeout=10)


def every_field(data) -> dict:
    """A request with every field away from its default (the test below fails until a new field is added here)."""
    from builder.request import mechanics_catalog
    from builder.search import bosses

    names = [e[1] for e in mechanics_catalog.ENTRIES]
    league = next(i["id"] for i in json.loads((ROOT / "data" / "prices" / "leagues.json").read_text(encoding="utf-8"))["payload"])
    boss = next(n for n in bosses.PRESETS if n != bosses.DEFAULT)
    base = next(b["name"] for b in data.bases if b["type"] == "Boots" and not b.get("hidden"))
    return {
        "name": "Every field", "notes": "a note", "league": league, "hardcore": True, "level": 88, "extra_passive_points": 0,
        "extra_weapon_set_points": 1, "class_name": "Sorceress", "ascendancies": ["Stormweaver"],
        "banned_ascendancies": ["Chronomancer"], "max_buttons": 4,
        "require": {"skills": ["Spark", "Arc"], "supports": ["Rakiata's Flow"], "passives": ["Eldritch Battery"],
                    "uniques": ["Cursecarver", "Undying Hate"], "item_classes": ["Focus"], "augments": ["Iron Rune"], "mechanics": [names[0]]},
        "forbid": {"skills": ["Fireball"], "supports": ["Chain I"], "passives": ["Blood Magic"], "uniques": ["Blackheart"],
                   "item_classes": ["Bow"], "augments": ["Body Rune"], "mechanics": [names[1]]},
        "skill_supports": [{"skill": "Spark", "supports": ["Controlled Destruction"]}],
        "skill_banned_supports": [{"skill": "Arc", "supports": ["Controlled Destruction"]}],
        "owned_uniques": ["Cursecarver"], "owned_gems": ["Rakiata's Flow"], "owned_augments": ["Iron Rune"],
        "owned_items": [{"text": RING, "slot": "Ring 1"}, {"text": RING, "slot": "Gloves", "wearer": "squire"}], "slot_picks": [{"slot": "Boots", "base": base, "owned": True}],
        "timeless_seeds": [{"name": "Undying Hate", "seed": 12321, "conqueror": "Kurgal"}],
        "weapon_swap_items": ["Cursecarver"], "weapon_swap": "must", "defence": "energy_shield",
        "floors": {"life": 1000, "energy_shield": 2000, "life_es": 3500, "mana": 300, "ward": 100, "max_hit": {"fire": 4000},
                   "resists": {"fire": 60}, "block": 20, "evade": 10, "spare_spirit": 5, "recovery": 30, "movement_speed": 20,
                   "item_rarity": 40, "survive_boss_hits": False},
        "budget": {"divines": 12.5, "gear_tier": "mid", "ssf": True}, "objective": "boss", "boss": boss, "dps_gate": 5000,
        "map_juice": "plain", "preview_1_0": True, "allow_exploits": False, "forbid_ledger_entries": ["some-entry"],
        "seed_code": "eNo", "effort_minutes": 33, "focus": {"kind": "slot", "slot": "Helmet"},
        "origin": {"kind": "focus", "result": "old.json", "dps": 1234.0, "label": "old", "central_skill": "Spark",
                   "items": {"Helmet": {"name": "Old", "price": 3.0}}},
    }


def changed_everywhere(full: dict) -> None:
    dump, usual = BuildRequest(**full).model_dump(mode="json"), BuildRequest().model_dump(mode="json")
    same = [k for k in dump if k not in FOLDED and dump[k] == usual[k]]
    same += [f"floors.{k}" for k in dump["floors"] if dump["floors"][k] == usual["floors"][k]]
    same += [f"budget.{k}" for k in dump["budget"] if dump["budget"][k] == usual["budget"][k]]
    same += [f"{part}.{k}" for part in ("require", "forbid") for k in dump[part] if not dump[part][k]]
    assert not same, f"give every_field() a value for {same}, so the page is tested with it"


def test_every_request_field_survives_open_and_save(drive):
    # (A3) opened and saved again, a request lost its boss, map density, switched-off corrections, its one part, the build it
    # goes on from and two floors, with no word. Any field, a new one too, must come back
    full = every_field(drive.data)
    changed_everywhere(full)
    drop = "#kept-note button[data-kept='boss']"
    note = "document.getElementById('kept-note').textContent"
    said = drive([
        {"eval": f"(() => {{ writeForm({json.dumps(BuildRequest(**full).model_dump(mode='json'))}); return 'WROTE it'; }})()"},
        {"wait": 1500},
        {"eval": "save().then(() => 'SAVED ' + document.getElementById('issues').textContent)"},
        {"eval": f"'NOTE ' + {note}"},
        {"eval": "'UNKNOWN ' + (() => { const r = {...structuredClone(options.defaults), some_new_field: [1, 2]}; writeForm(r); "
                 "return JSON.stringify([readForm().some_new_field, " + note + "]); })()"},
        {"eval": f"(() => {{ writeForm({json.dumps(BuildRequest(**full).model_dump(mode='json'))}); return 'AGAIN it'; }})()"},
        {"click": drop}, {"wait": 300},
        {"eval": f"'DROPPED ' + JSON.stringify([readForm().boss, {note}, formTouched])"},
        {"eval": "(() => { const s = document.getElementById('seed_code'); s.value = 'other'; s.dispatchEvent(new Event('input', "
                 "{bubbles: true})); return 'ORIGIN ' + JSON.stringify([readForm().origin, readForm().seed_code]); })()"},
        {"eval": "(() => { writeForm(structuredClone(options.defaults)); return 'PLAIN ' + document.getElementById('kept-note').hidden; })()"},
        {"eval": "'EXPLOITS ' + !!document.getElementById('allow_exploits')"},  # (A4: a box that did nothing)
        {"eval": "'OFF ' + JSON.stringify([document.getElementById('search-off').hidden, document.getElementById('search-off').textContent, "
                 "options.search_off.length])"},
    ])
    rows = drive.store.list()
    assert len(rows) == 1, (rows, said)
    saved = drive.store.get(rows[0]["id"]).model_dump(mode="json")
    want = BuildRequest(**full).model_dump(mode="json")
    lost = {k: (want[k], saved[k]) for k in want if saved[k] != want[k]}
    assert not lost, lost
    for words in (f"the boss {full['boss']}", "plain maps", "some-entry", "one part only: Helmet", "old.json", "3,500",
                  "needn't survive", "exploits aren't built"):
        assert words in said["NOTE"], (words, said["NOTE"])
    unknown = json.loads(said["UNKNOWN"])
    assert unknown[0] == [1, 2] and "Some new field" in unknown[1], unknown
    dropped = json.loads(said["DROPPED"])
    assert dropped[0] is None and full["boss"] not in dropped[1] and "plain maps" in dropped[1] and dropped[2] is True, dropped
    assert json.loads(said["ORIGIN"]) == [None, "other"], "another PoB code: no longer that result's build"
    assert said["PLAIN"] == "true", "a new request keeps nothing hidden"
    assert said["EXPLOITS"] == "false"
    hidden, text, count = json.loads(said["OFF"])
    assert not hidden and count >= 10 and f"{count} things" in text and "Perfect Essences" in text and "Timeless" in text


def test_an_old_request_folds(drive):
    # an older request's main skill, weapon type and off hand have no box: they show in the lists that took their place
    old = BuildRequest(require={"skills": ["Arc"]}, weapon_type="Wand", offhand="none", main_skill="Spark").model_dump(mode="json")
    said = drive([{"eval": f"(() => {{ writeForm({json.dumps({**old, 'main_skill': 'Spark', 'weapon_unique': 'Cursecarver'})}); "
                           "const r = readForm(); return 'FORM ' + JSON.stringify([r.require.skills, r.require.item_classes, "
                           "r.require.uniques, r.offhand]); })()"}])
    skills, classes, uniques, offhand = json.loads(said["FORM"])
    assert skills[0] == "Spark" and "Arc" in skills and classes == ["Wand"] and uniques == ["Cursecarver"] and offhand == "none"


def test_only_a_form_showing_the_runs_request_is_linked_to_it(drive, monkeypatch, tmp_path):
    # (A1) a Continue run started while the form showed something else took the form's first edit as its whole request
    script = Script(monkeypatch, tmp_path, {}, {}, {}, {"code": "AFTER"})
    running = BuildRequest(name="mine (continued)", require={"skills": ["Spark"]}, seed_code="START", effort_minutes=5,
                           origin={"kind": "continue", "result": "r.json", "central_skill": "Spark"})
    record = script.manager.start(running, source=BuildRequest(name="mine", require={"skills": ["Spark"]}))
    edit = ("(() => { const b = document.getElementById('max_buttons'); b.value = 'N'; b.dispatchEvent(new Event('input', {bubbles: true})); "
            "b.dispatchEvent(new Event('change', {bubbles: true})); return 'EDITN done'; })()")
    show = lambda request: f"(() => {{ endLive(); writeForm({json.dumps(request.model_dump(mode='json'))}); return 'SHOWN it'; }})()"
    notice = "[...document.querySelectorAll('.notice, [role=status]')].map((n) => n.textContent).join(' | ')"
    said = drive([
        # (a page opened during a run first fills its form from the run and links it: wait for that)
        {"eval": "new Promise((done) => { const t = setInterval(() => { if (liveRun) { clearInterval(t); done('ADOPTED ' + "
                 "JSON.stringify([liveRun.linked, readForm().seed_code])); } }, 100); })"},
        {"eval": show(BuildRequest(name="something else", require={"skills": ["Arc"]}))},
        {"eval": f"Promise.resolve(startLive({record.id})).then(() => 'OTHER ' + JSON.stringify([liveRun.linked, {notice}]))"},
        {"eval": edit.replace("N", "2")}, {"wait": 3000},
        {"eval": "fetch('/api/runs/current').then((r) => r.json()).then((r) => 'AFTEROTHER ' + JSON.stringify([r.request.max_buttons, r.request.require.skills]))"},
        {"eval": show(BuildRequest(name="mine", require={"skills": ["Spark"]}))},
        {"eval": f"Promise.resolve(startLive({record.id})).then(() => 'SAME ' + liveRun.linked + {notice})"},
        {"eval": edit.replace("N", "3")}, {"wait": 3000},
        {"eval": "fetch('/api/runs/current').then((r) => r.json()).then((r) => 'AFTERSAME ' + JSON.stringify([r.request.max_buttons, "
                 "r.request.seed_code, r.request.origin && r.request.origin.result, r.request.effort_minutes]))"},
    ], script.manager)
    record.cancel = True
    assert json.loads(said["ADOPTED"]) == [True, "START"], said
    linked, text = json.loads(said["OTHER"])
    assert linked is False and "different request than this run" in text, said
    assert json.loads(said["AFTEROTHER"]) == [None, ["Spark"]], "an edit of another request reached the run"
    assert said["SAME"].startswith("true"), said
    assert json.loads(said["AFTERSAME"]) == [3, "START", "r.json", 5], "the edit must reach it, and keep the build it goes on from"


def test_a_rescued_build_says_what_happened(drive):
    # (A2) the box above a build from before an edit whose search failed
    result = {"feasible": True, "status": "stopped", "label": "a build", "code": "eNo", "verified": True, "groups": [], "dps": {"full": 100, "main": 90},
              "summary": {"className": "Sorceress", "ascendClassName": "Stormweaver", "level": 90, "allocated": 100, "ascendancyAllocated": 8},
              "rescued": {"why": "the search after your edit failed (boom)", "changed": ["max_buttons"], "crashed": True}}
    said = drive([{"eval": f"(() => {{ const box = document.createElement('div'); box.append(...resultHeader({json.dumps(result)})"
                           ".flat().filter(Boolean)); const r = box.querySelector('.verdict.rescued'); "
                           "return 'BOX ' + (r ? r.getAttribute('role') + ' ' + r.textContent : 'none'); })()"}])
    assert said["BOX"].startswith("alert The search after your edit failed (boom)."), said
    assert "best build found before that edit" in said["BOX"] and "not applied: " in said["BOX"]


def test_a_late_finish_is_said_under_the_headline(drive):
    # (SEARCHB51, A67-588) one plain sentence, and no word of it where the run ended in time
    result = {"feasible": True, "label": "a build", "code": "eNo", "verified": True, "groups": [], "dps": {"full": 100, "main": 90},
              "summary": {"className": "Sorceress", "ascendClassName": "Stormweaver", "level": 90, "allocated": 100, "ascendancyAllocated": 8}}
    show = lambda note: (f"(() => {{ const box = document.createElement('div'); box.append(...resultHeader({json.dumps({**result, 'late_finish': note})})"
                         ".flat().filter(Boolean)); const r = box.querySelector('.late-finish'); return (r ? r.textContent : 'none') + (box.textContent.includes('null') ? ' NULL' : ''); })()")
    text = "Finishing took 41 s longer than you asked, to fill empty slots, supports and passives."
    said = drive([{"eval": f"'LATE ' + {show(text)}"}, {"eval": f"'INTIME ' + {show(None)}"}])
    assert said["LATE"] == text and said["INTIME"] == "none", said


def test_a_result_not_held_against_the_start_says_so_at_the_headline(drive):
    # (AUDIT107's A67-532) the page promised "never worse" while the NOT COMPARED note sat in the Labels tab
    result = {"feasible": True, "label": "a build", "code": "eNo", "verified": True, "groups": [], "dps": {"full": 100, "main": 90},
              "summary": {"className": "Sorceress", "ascendClassName": "Stormweaver", "level": 90, "allocated": 100, "ascendancyAllocated": 8}}
    late, held = {"compared": False, "why": "it still wasn't scored 30 s after"}, {"seed_dps": 5.0}
    show = lambda floor, **more: (f"(() => {{ const box = document.createElement('div'); box.append(...resultHeader({json.dumps({**result, 'floor': floor, **more})})"
                                  ".flat().filter(Boolean)); const r = box.querySelector('.not-compared'); return (r ? r.getAttribute('role') + ' ' + r.textContent : 'none') "
                                  "+ ' | ' + [...box.querySelectorAll('textarea')].map((t) => t.value).join() + ' | ' + (box.querySelector('.verdict:not(.not-compared)')?.textContent || ''); })()")
    origin = {"origin": {"kind": "continue", "dps": 138909.4}}
    said = drive([{"eval": f"'SEED ' + {show(late)}"}, {"eval": f"'START ' + {show({**held, 'start': late})}"},
                  # (the best build so far was not compared, the one the run started from was: the promise holds)
                  {"eval": f"'KEPT ' + {show({**late, 'kept': True, 'why': 'its score was cut short'}, request=origin)}"},
                  {"eval": f"'WAS ' + {show(late, request=origin)}"},
                  {"eval": f"'HELD ' + {show({**late, 'start': {'compared': True}})}"}, {"eval": f"'NONE ' + {show(None)}"},
                  {"eval": f"'LEFT ' + {show(late, summary=None, status='handed over', feasible=None, reasons=['It could not be finished (boom).'])}"}])
    for key in ("SEED", "START"):
        assert said[key].startswith("alert NOT COMPARED with the build you started from: it still wasn't scored 30 s after."), said
        assert "may be worse" in said[key]
    assert "Its own saved result showed 138,909 DPS." in said["WAS"], said["WAS"]
    assert said["KEPT"].startswith("alert NOT COMPARED") and "may be worse" not in said["KEPT"] and "138" not in said["KEPT"], said["KEPT"]
    assert said["HELD"].startswith("none") and said["NONE"].startswith("none"), said
    assert said["LEFT"].startswith("alert NOT COMPARED"), said
    assert "| eNo |" in said["LEFT"] and "couldn't be finished" in said["LEFT"] and "boom" in said["LEFT"], "a build's code is never kept back"


def test_every_never_worse_promise_names_its_exception():
    page = (ROOT / "builder" / "web" / "static" / "app.js").read_text(encoding="utf-8")
    for promise in ("never returns less than", "never returns anything worse", "never worse than it"):
        for at in [i for i in range(len(page)) if page.startswith(promise, i)]:
            assert "NOT COMPARED" in page[at:at + 200], page[at:at + 200]


def test_map_juice_words_cover_every_choice():
    page = (ROOT / "builder" / "web" / "static" / "app.js").read_text(encoding="utf-8")
    line = next(x for x in page.splitlines() if x.strip().startswith("map_juice:"))
    assert all(f"{v.value}:" in line for v in schema.MapJuice), "a map density the note would show by its raw name"
