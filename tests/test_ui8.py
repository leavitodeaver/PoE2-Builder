"""UI8: UIBREAK1's findings on the request page (scratch/manager/workers/UI8.report.md)."""

from __future__ import annotations

from builder.request.schema import BuildRequest
from builder.web.store import RequestStore


def test_requests_db_env_override(tmp_path, monkeypatch):
    # (the manager 10 Dec) a test server keeps its own file: THE USER's data/requests.sqlite is never opened
    own = tmp_path / "sub" / "mine.sqlite"
    monkeypatch.setenv("POE2_REQUESTS_DB", str(own))
    store = RequestStore()
    assert store.path == own and own.exists()
    store.save(BuildRequest(name="test"))
    assert [r["name"] for r in RequestStore().list()] == ["test"]
    # an explicit path still wins over the variable
    other = tmp_path / "other.sqlite"
    assert RequestStore(other).path == other


def test_save_into_a_deleted_request_saves_a_new_entry(tmp_path):
    # (UIBREAK1 F13) tab A has request 1 open; tab B deletes it; A's Save used to say 'Saved.' and write nothing
    store = RequestStore(tmp_path / "r.sqlite")
    first = store.save(BuildRequest(name="a"))
    assert store.save(BuildRequest(name="a2"), first) == first  # a normal update keeps the id
    store.delete(first)
    again = store.save(BuildRequest(name="a3"), first)
    assert again != first
    assert [r["name"] for r in store.list()] == ["a3"]
    assert store.get(again).name == "a3"
    # a deleted id is never handed out again (SQLite alone would reuse the highest one): a tab still holding it
    # can't overwrite somebody's new request
    store.delete(again)
    fresh, recreated = store.save_reporting(BuildRequest(name="b"))
    assert fresh > again and not recreated
    assert store.save_reporting(BuildRequest(name="a4"), again) == (fresh + 1, True)
    assert store.get(fresh).name == "b"


def test_save_endpoint_says_when_it_saved_a_new_entry(tmp_path, monkeypatch):
    from builder.web import app as web

    monkeypatch.setattr(web, "store", RequestStore(tmp_path / "r.sqlite"))
    body = BuildRequest(name="x").model_dump()
    made = web.save_request(web.SaveBody(request=body))
    assert "note" not in made
    same = web.save_request(web.SaveBody(id=made["id"], request=body))
    assert same["id"] == made["id"] and "note" not in same
    web.delete_request(made["id"])
    lost = web.save_request(web.SaveBody(id=made["id"], request=body))
    assert lost["id"] != made["id"] and "deleted" in lost["note"]
    assert [r["id"] for r in web.list_requests()] == [lost["id"]]


def test_impossible_floors_are_named_before_the_run():
    # (UIBREAK1 F9) a resistance floor over PoB's cap and a negative max-hit floor: warnings (not blocks: the cap's
    # override has no 1.0 check yet), named by type; the default 75s and a floor of exactly 90 say nothing
    from builder.data import GameData
    from builder.request.constraints import compile_request

    data = GameData()
    rules = lambda request: [(i.field, i.level, i.message) for i in compile_request(request, data).issues
                             if i.field in ("rules.resist_cap", "rules.max_hit_negative")]
    assert rules(BuildRequest()) == []
    edge = BuildRequest.model_validate({"floors": {"resists": {"fire": 90, "cold": 75, "lightning": 75, "chaos": 75}}})
    assert rules(edge) == []
    high = BuildRequest.model_validate({"floors": {"resists": {"fire": 1000, "cold": 75, "lightning": 75, "chaos": 91},
                                                   "max_hit": {"physical": -5}}})
    found = rules(high)
    assert [(f, lvl) for f, lvl, _ in found] == [("rules.resist_cap", "warning")] * 2 + [("rules.max_hit_negative", "warning")]
    assert "Fire resistance floor 1000%" in found[0][2] and "Chaos resistance floor 91%" in found[1][2]
    assert "Physical max-hit floor -5" in found[2][2] and "Did you mean 5?" in found[2][2]


def test_preview_box_only_on_a_0_5_server(monkeypatch):
    # (UIBREAK1 F19) under the 1.0 rules (the default) the 1.0 content is always in (preview.on), so the page hides the
    # 'Include 1.0 preview content' box; a server on the 0.5 rules still shows it (preview_1_0 still turns it on there)
    import pathlib

    from builder import preview
    from builder.web import app as web

    monkeypatch.setenv("POE2_RULES", "1.0")
    assert web.options()["rules_1_0"] is True and preview.on(BuildRequest())
    # (the 0.5 rules in a process of their own: what the form's data keeps from them would stay for the tests after this one,
    # and a required unique then had no price; a server has one set of rules for its whole life)
    import os
    import subprocess
    import sys

    said = subprocess.run([sys.executable, "-X", "utf8", "-c", "from builder import preview; from builder.request.schema import "
                           "BuildRequest; from builder.web import app as web; print(web.options()['rules_1_0'], "
                           "preview.on(BuildRequest()), preview.on(BuildRequest(preview_1_0=True)))"], capture_output=True, text=True,
                          cwd=pathlib.Path(web.__file__).parents[2], env={**os.environ, "POE2_RULES": "0.5"}, timeout=120,
                          stdin=subprocess.DEVNULL, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    assert said.stdout.split()[-3:] == ["False", "False", "True"], said.stderr[-800:]
    page = (pathlib.Path(web.__file__).parent / "static" / "app.js").read_text(encoding="utf-8")
    assert '$("preview_1_0").closest("label").hidden = options.rules_1_0 !== false;' in page


def test_two_tabs_saving_one_request(tmp_path, monkeypatch):
    # (the manager's ruling 10 Dec) tab A and tab B open request 1; B saves; A's Save is stale: 409, then A chooses
    import sqlite3

    import pytest
    from fastapi import HTTPException

    from builder.web import app as web

    monkeypatch.setattr(web, "store", RequestStore(tmp_path / "r.sqlite"))
    made = web.save_request(web.SaveBody(request=BuildRequest(name="one").model_dump()))
    assert made["version"] == 1
    a = web.get_request(made["id"])
    b = web.get_request(made["id"])
    assert a["saved_version"] == b["saved_version"] == 1
    saved_b = web.save_request(web.SaveBody(id=made["id"], version=1, request=BuildRequest(name="B's").model_dump()))
    assert saved_b["version"] == 2
    with pytest.raises(HTTPException) as stale:
        web.save_request(web.SaveBody(id=made["id"], version=1, request=BuildRequest(name="A's").model_dump()))
    assert stale.value.status_code == 409 and stale.value.detail["stale"] and "another tab" in stale.value.detail["message"]
    assert web.store.get(made["id"]).name == "B's"  # nothing overwritten
    # Overwrite: A's copy wins; Save as new: a second entry, B's kept
    over = web.save_request(web.SaveBody(id=made["id"], version=1, overwrite=True, request=BuildRequest(name="A's").model_dump()))
    assert over["id"] == made["id"] and over["version"] == 3 and web.store.get(made["id"]).name == "A's"
    new = web.save_request(web.SaveBody(id=None, version=1, request=BuildRequest(name="A's copy").model_dump()))
    assert new["id"] != made["id"] and new["version"] == 1
    # a page that sends no version (older page) overwrites as before; the GET body loads back as a request
    assert web.save_request(web.SaveBody(id=made["id"], request=BuildRequest(name="old page").model_dump()))["version"] == 4
    body = web.get_request(made["id"])
    body.pop("saved_version")
    assert BuildRequest.model_validate(body).name == "old page"
    # a file from before versions gains the column, every row at version 1
    old = tmp_path / "old.sqlite"
    with sqlite3.connect(old) as db:
        db.execute("CREATE TABLE requests (id INTEGER PRIMARY KEY, name TEXT NOT NULL, body TEXT NOT NULL, updated_at REAL NOT NULL)")
        db.execute("INSERT INTO requests VALUES (7, 'x', ?, 0)", (BuildRequest(name="x").model_dump_json(),))
    assert RequestStore(old).version(7) == 1


def test_request_errors_read_without_pydantics_prefix():
    # (UIBREAK1 F6) "Value error, Arc is both required and forbidden (skills)" -> the sentence alone
    import pytest
    from fastapi import HTTPException

    from builder.web import app as web

    with pytest.raises(HTTPException) as refused:
        web.parse_request({"require": {"skills": ["Arc"]}, "forbid": {"skills": ["Arc"]}})
    messages = [d["message"] for d in refused.value.detail]
    assert messages and not any(m.startswith(("Value error", "Assertion failed")) for m in messages), messages
    assert any("Arc" in m for m in messages), messages
    assert web.plain_message("Value error, x") == "x" and web.plain_message("Field required") == "Field required"


def test_the_hands_message_matches_its_count():
    # (UIBREAK1 F24) three two-handers (sword, axe, mace) with swap 'never': blocked either way, and the words agree
    # with the number: 3 hands under Giant's Blood (one each), 6 without it (both hands each)
    from builder.data import GameData
    from builder.request.constraints import compile_request

    data = GameData()

    def hands(**extra):
        request = BuildRequest(weapon_swap="never", require={"item_classes": ["Two Hand Sword", "Two Hand Axe", "Two Hand Mace"]}, **extra)
        return [i.message for i in compile_request(request, data).issues if i.field == "rules.hands" and i.level == "error"]

    with_giants = hands()
    assert len(with_giants) == 1 and "need 3 hands" in with_giants[0], with_giants
    assert "even with Giant's Blood" in with_giants[0] and "takes both hands" not in with_giants[0], with_giants
    banned = hands(forbid={"passives": ["Giant's Blood"], "uniques": ["Treefingers", "Flesh Crucible", "The Bringer of Rain"]})
    assert len(banned) == 1 and "need 6 hands" in banned[0] and "each two-hander takes both hands" in banned[0], banned
    assert "Giant's Blood isn't possible: banned" in banned[0], banned


def test_a_repeated_first_line_is_named_once():
    # (UIBREAK1 F21) a no-Rarity paste whose first two lines are the same: "'+10 to Strength'" once, not "... or ..."
    from builder.request.itemtext import Catalogue, infer_rarity
    from builder.data import GameData

    rarity, why = infer_rarity("+10 to Strength", "+10 to Strength", Catalogue(GameData()))
    assert rarity is None and "'+10 to Strength' names no unique" in why and " or '" not in why, why


def test_every_named_mechanic_has_a_description():
    # (UIBREAK1 F23) the 16 entries the game doesn't define get one line of the tool's wording (marked as such) and
    # examples from the data; an entry the game defines keeps the game's words
    from builder.data import GameData
    from builder.request import mechanics_catalog as mc

    data = GameData()
    cat = mc.catalog(data, mc.game_dir(data))
    named = [e for e in cat["entries"] if not e["id"].startswith("raw:")]
    if mc.game_dir(data) is None:
        import pytest

        pytest.skip("no exported game files (KeywordPopups) beside the PoB data")
    assert named and all(e["tooltip"] for e in named), [e["name"] for e in named if not e["tooltip"]]
    walls = next(e for e in named if e["id"] == "wall")
    assert walls["tooltip"].startswith("Skills that raise a wall. For example ") and "Flame Wall" in walls["tooltip"]
    assert walls["note"] == "this tool's wording: the game has no definition for it"
    assert not any(e.get("note", "").startswith("this tool") for e in named if e["id"] == "fire")


def test_resist_cap_evidence_names_loreweave():
    # (AUDIT74 A67-114) the override line exists (Loreweave, 50-82%), every value below 90: the evidence says so
    from builder.request import legal

    rule = legal.RULES["resist_cap"]
    assert "Loreweave" in rule.exceptions and "50-82%" in rule.exceptions and "75-80%" in rule.exceptions
    assert "no unique" not in rule.exceptions and rule.level == legal.WARNING


def test_hidden_always_hides():
    # (UIBREAK1 F19 re-test) label.check's display:flex beat the hidden attribute (the preview box stayed on screen):
    # one global [hidden] rule with !important, and no other !important display rule that could beat it
    import pathlib
    import re

    static = pathlib.Path(__file__).resolve().parents[1] / "builder" / "web" / "static"
    css = {p.name: p.read_text(encoding="utf-8") for p in static.glob("*.css")}
    assert "[hidden] { display: none !important; }" in css["style.css"]
    others = [(name, m) for name, text in css.items() for m in re.findall(r"display:\s*[a-z-]+\s*!important", text)
              if m != "display: none !important"]
    assert others == [], others
    page = (static / "index.html").read_text(encoding="utf-8")
    assert re.search(r'<link[^>]+href="/?(static/)?style\.css', page)  # (the page loads the file holding it)


def test_a_stopping_run_says_so_in_its_view():
    # (UIBREAK1 F25) Stop sets record.cancel; every tab reads the run's view, so the view carries it
    from builder.web.runs import RunRecord

    record = RunRecord(id=1, request=BuildRequest(), request_id=None)
    assert record.view()["stopping"] is False
    record.cancel = True
    assert record.view()["stopping"] is True
    record.status = "cancelled"
    assert record.view()["stopping"] is False  # (ended: nothing is stopping any more)


def _edge():
    import pathlib

    for root in (r"C:/Program Files (x86)/Microsoft/Edge/Application", r"C:/Program Files/Microsoft/Edge/Application"):
        exe = pathlib.Path(root) / "msedge.exe"
        if exe.exists():
            return exe
    return None


def test_a_hidden_label_is_not_shown(tmp_path):
    # (UIBREAK1 F19 re-test; the manager 21:36: test what's SHOWN) a headless browser computes the display of a hidden
    # 'check' label (the preview box's kind) and a shown one, with the page's real style.css; nothing opens on screen
    import pathlib
    import subprocess

    import pytest

    edge = _edge()
    if edge is None:
        pytest.skip("no Edge to compute styles with")
    css = (pathlib.Path(__file__).resolve().parents[1] / "builder" / "web" / "static" / "style.css").as_uri()
    page = tmp_path / "hidden.html"
    page.write_text(f"""<!doctype html><html><head><link rel="stylesheet" href="{css}"></head><body>
<form><label class="check" id="gone" hidden><input type="checkbox"> Include 1.0 preview content</label>
<label class="check" id="kept"><input type="checkbox"> Hardcore</label></form>
<pre id="out"></pre>
<script>window.addEventListener("load", () => {{ document.getElementById("out").textContent =
  "GONE=" + getComputedStyle(document.getElementById("gone")).display + ";KEPT=" + getComputedStyle(document.getElementById("kept")).display + ";"; }});</script>
</body></html>""", encoding="utf-8")
    done = subprocess.run([str(edge), "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                           f"--user-data-dir={tmp_path / 'profile'}", "--allow-file-access-from-files",
                           "--virtual-time-budget=3000", "--dump-dom", page.as_uri()],
                          capture_output=True, text=True, encoding="utf-8", timeout=90, stdin=subprocess.DEVNULL)
    out = done.stdout
    assert "GONE=" in out, (done.returncode, out[-500:], done.stderr[-500:])
    assert "GONE=none;" in out and "KEPT=flex;" in out, out[out.index("GONE="):][:60]
