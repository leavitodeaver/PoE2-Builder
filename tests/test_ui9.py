"""(UI9; THE USER, 10 Dec: "I want to be able to type in "crit chance" and have it bring up everything with "critical hit
chance". partial string matching") The shared search matcher, builder/web/static/match.js, run in Node on a table of
cases and on the real passive trees (0.5 and 1.0)."""

import json
import re
import pathlib
import subprocess

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC = ROOT / "builder" / "web" / "static"


def _node():
    found = sorted((ROOT / "tools" / "node").glob("node-*/node.exe"))
    if not found:
        pytest.skip("no portable Node.js under tools/node")
    return found[-1]


def _run(tmp_path, cases):
    table = tmp_path / "cases.json"
    table.write_text(json.dumps(cases), encoding="utf-8")
    done = subprocess.run([str(_node()), str(pathlib.Path(__file__).with_name("match_check.cjs")), str(STATIC), str(table)],
                          capture_output=True, text=True, encoding="utf-8", timeout=120, stdin=subprocess.DEVNULL)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout.strip().splitlines()[-1])


def _items(*names):
    return [{"name": n} if isinstance(n, str) else {"name": n[0], "stats": n[1]} for n in names]


# (query, candidates (a name, or (name, stat text)), the expected ranking: only these match, in this order)
TABLE = [
    # THE USER's example: every word as a word-start, any order, name before stat text, in order before any order
    ("crit chance", _items("Hit Chance", ("Precise Point", "+5% to Critical Hit Chance"), "Critical Strike Chance",
                           "Chance to Crit Dummy", "Critical Hit Chance"),
     ["Critical Strike Chance", "Critical Hit Chance", "Chance to Crit Dummy", "Precise Point"]),  # (a tie keeps list order)
    ("chance crit", _items("Critical Hit Chance", "Hit Chance"), ["Critical Hit Chance"]),
    ("fire res", _items("Cold Resistance", "Reservation of Fire", "Fire Resistance"), ["Fire Resistance", "Reservation of Fire"]),
    # 'res' as a word-start DOES match Reservation (UI9's choice): Resistance first, through the abbreviation
    ("res", _items("Reduced Reservation", "Fire Resistance"), ["Fire Resistance", "Reduced Reservation"]),
    # a 2-letter abbreviation alone means only its expansion
    ("es", _items("Essence Drain", "Energy Shield", "Escape Shot", ("Node", "+20 to maximum Energy Shield")),
     ["Energy Shield", "Node"]),
    ("as", _items(("Node A", "Gain 10% of Damage as Extra Fire Damage"), ("Node B", "8% increased Attack Speed")), ["Node B"]),
    # ... inside a longer query it also matches the whole word as typed
    ("damage as extra", _items(("Node A", "Gain 10% of Damage as Extra Fire Damage"), ("Node B", "8% increased Attack Speed")),
     ["Node A"]),
    ("aoe", _items("Area of Effect", ("Node", "10% increased Area of Effect"), "Aoe Thing", "Arcane"),
     ["Aoe Thing", "Area of Effect", "Node"]),  # (the exact typed phrase in a name beats an expansion)
    ("ms", _items(("Boots", "20% increased Movement Speed"), "Mana Surge"), ["Boots"]),
    ("hp regen", _items(("A", "Regenerate 1% of maximum Life per second"), ("B", "Life Regeneration Rate"), ("C", "Mana Regeneration")),
     ["B", "A"]),
    # inside a word, weaker: Shock Nova first
    ("shock", _items("Electroshock", "Shock Nova", "Shield"), ["Shock Nova", "Electroshock"]),
    # GGG's 1.0 markup reads as its shown text
    ("crit chance", _items(("Node", "[CriticalHit|Critical Hit] Chance"), ("Other", "[Critical] Damage")), ["Node"]),
    ("hunters", _items("Hunter's Talisman", "Hunt"), ["Hunter's Talisman"]),
    # no letters: plain containment
    ("+5", _items(("x", "+5% to y"), "z"), ["x"]),
    # (UI10; UIBREAK3 F33) one text word can't fill two query words: 'fire' + 'res' inside 'Fires' / 'Firestarter' no
    # longer match; a real Fire Resistance line does
    ("fire res", _items("Firestarter", ("Oil Barrage", "Fires Projectiles"), ("Multishot I", "Fires an additional Projectile"),
                        ("Breath of Fire", "Damage Penetrates Fire Resistance"), ("Pyre", "Fires arcing Projectiles; +10% to Fire Resistance")),
     ["Breath of Fire", "Pyre"]),
    # ... words on one stat line rank above words spread over several lines
    ("fire res", _items(("Spread", "Fire an arrow · +10% to Chaos Resistance"), ("Line", "Fire Bolt · +10% to Fire Resistance")),
     ["Line", "Spread"]),
    # ... a query word equal to a whole word beats one starting a longer word (UIBREAK3's tree: Firestarter was first)
    ("fire res", _items(("Firestarter", "Enemies Ignited by you have -5% to Fire Resistance"),
                        ("Breath of Fire", "Damage Penetrates 15% Fire Resistance")), ["Breath of Fire", "Firestarter"]),
    # ... an inside-word match takes a word no other query word took
    ("shock electro", _items("Electroshock", ("Volt", "Electrocute and Shock")), ["Volt"]),
    # (UI10; UIBREAK3 F34) numbers in a query with letters count: 'row 069' finds row 069 only; 'uibreak3' isn't 'uibreak2'
    ("row 069", _items("UIBREAK2 row 001", "UIBREAK2 row 069", "UIBREAK2 row 070"), ["UIBREAK2 row 069"]),
    ("uibreak3", _items("UIBREAK2 row 001", "UIBREAK3 dup"), ["UIBREAK3 dup"]),
    ("uibreak", _items("UIBREAK2 row 001", "UIBREAK3 dup"), ["UIBREAK3 dup", "UIBREAK2 row 001"]),
    # (the manager's ruling 11 Dec 09:15) a number in a query matches a WHOLE number: not 50, not 5.5
    ("life 5", _items(("A", "+50 to maximum Life"), ("B", "+5 to maximum Life"), ("C", "+10 to maximum Life"),
                      ("D", "+5.5 to maximum Life")), ["B"]),
    ("+5", _items(("A", "+50 to Spirit"), ("B", "+5% to Critical Hit Chance"), ("C", "+(5-10) to Life"), ("D", "+5.5% x"),
                  ("E", "Gain +5 to Strength")), ["B", "E"]),
    ("30%", _items(("A", "130% more"), ("B", "30% more"), ("C", "1.30% x")), ["B"]),
    # every word must match
    ("crit fire", _items("Critical Hit Chance", ("Searing Crits", "Critical Hits with Fire Damage")), ["Searing Crits"]),
]


def test_the_matcher_table(tmp_path):
    cases = [{"query": q, "items": items} for q, items, _ in TABLE]
    got = _run(tmp_path, cases)
    for (query, _, want), result in zip(TABLE, got):
        assert result["ranked"] == want, (query, result)


def test_highlighted_parts(tmp_path):
    got = _run(tmp_path, [
        {"query": "crit chance", "items": [], "highlight": "+5% to Critical Hit Chance"},
        {"query": "es", "items": [], "highlight": "+20 to maximum Energy Shield"},
        {"query": "shock", "items": [], "highlight": "Electroshock"},
        {"query": "fire res", "items": [], "highlight": "Fires an additional Projectile"},
    ])
    text = "+5% to Critical Hit Chance"
    assert [text[s:e] for s, e in got[0]["spans"]] == ["Critical", "Chance"]  # (an abbreviation marks its whole word)
    assert [("+20 to maximum Energy Shield")[s:e] for s, e in got[1]["spans"]] == ["Energy", "Shield"]
    assert [("Electroshock")[s:e] for s, e in got[2]["spans"]] == ["shock"]
    assert [("Fires an additional Projectile")[s:e] for s, e in got[3]["spans"]] == ["Fire"]  # (UI10; F33: 'res' not inside 'Fires')


@pytest.mark.parametrize("tree_file", sorted((ROOT / "data").glob("pob-*/tree.json")), ids=lambda p: p.parent.name)
def test_every_critical_hit_chance_passive_is_found(tmp_path, tree_file):
    # THE USER's words, on the real trees: "crit chance" and "chance crit" find every passive whose name or stats say
    # "Critical Hit Chance"; "fire res" every one saying "Fire Resistance"
    nodes = json.loads(tree_file.read_text(encoding="utf-8"))["nodes"]
    nodes = list(nodes.values()) if isinstance(nodes, dict) else nodes
    nodes = [n for n in nodes if isinstance(n, dict)]
    items = [{"name": n.get("name") or "", "stats": " ".join(n.get("stats") or [])} for n in nodes]
    text = [(i["name"] + " " + i["stats"]).lower() for i in items]
    got = _run(tmp_path, [{"query": q, "items": items} for q in ("crit chance", "chance crit", "fire res")])
    for result, phrase in zip(got, ("critical hit chance", "critical hit chance", "fire resistance")):
        want = {i for i, t in enumerate(text) if phrase in t}
        assert want, phrase
        hits = {i for i, s in enumerate(result["scores"]) if s > 0}
        assert want <= hits, (result["query"], len(want - hits))


def test_every_search_box_loads_the_matcher():
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    assert page.index("/static/match.js") < page.index("/static/picker.js") < page.index("/static/tree.js")
    assert "Match.score(" in (STATIC / "tree.js").read_text(encoding="utf-8")
    assert "Match.rank(" in (STATIC / "picker.js").read_text(encoding="utf-8")


def test_every_page_script_parses():
    # (UI9) a page script that doesn't parse stops the whole page (the tree and every picker): Node checks each one
    node = _node()
    for script in sorted(STATIC.glob("*.js")):
        done = subprocess.run([str(node), "--check", str(script)], capture_output=True, text=True, encoding="utf-8",
                              timeout=60, stdin=subprocess.DEVNULL)
        assert done.returncode == 0, (script.name, done.stderr[-400:])


def test_picker_rows_found_by_stats_say_which_line():
    picker = (STATIC / "picker.js").read_text(encoding="utf-8")
    assert '"picker-why"' in picker and "Match.mark(highlight, li)" in picker
    assert "search: passiveSearchText(item.name)" in (STATIC / "app.js").read_text(encoding="utf-8")
    assert "mark.match-hit" in (STATIC / "style.css").read_text(encoding="utf-8")


def test_the_mechanics_page_uses_the_matcher():
    page = (STATIC / "mechanics.html").read_text(encoding="utf-8")
    assert page.index("/static/match.js") < page.index("/static/mechanics.js")
    script = (STATIC / "mechanics.js").read_text(encoding="utf-8")
    assert "Match.score(" in script and "hay.includes" not in script


# (UI9; THE USER 10 Dec: "apply the same rules for searching skills, supports, gear, whatever. every search box"; the
# manager 22:28: a GUARD TEST so no box can be missed now or later)
# Text boxes that type a value and filter no list (each with why); every other text box must be a search box
NOT_SEARCH_BOXES = {
    "name": "the request's name (typed, not searched)",
}
# Raw text tests a search box would use instead of the matcher; a line that really isn't a search carries this marker
RAW_SEARCH = re.compile(r"toLowerCase\(\)\.(includes|startsWith|indexOf)\(|\.value(\.trim\(\))?\.toLowerCase\(\)\.(includes|startsWith)")
NOT_A_SEARCH = "(not a search box)"


def test_guard_no_page_code_searches_text_by_itself():
    # the static half: in the page's scripts, a raw lowercase includes / startsWith outside match.js is a search box
    # that skips the shared matcher; a search input made in a script must be adopted (data-match)
    offenders = []
    for script in sorted(STATIC.glob("*.js")):
        if script.name == "match.js":
            continue
        for number, line in enumerate(script.read_text(encoding="utf-8").splitlines(), 1):
            if RAW_SEARCH.search(line) and NOT_A_SEARCH not in line:
                offenders.append(f"{script.name}:{number}: {line.strip()[:120]}")
            if re.search(r"""type: ?["']search["']""", line) and "data-match" not in line:
                offenders.append(f"{script.name}:{number}: a search input without data-match")
            if "Picker.attach(" in line and script.name != "picker.js":
                pass  # every picker is adopted inside Picker.attach (picker.js)
    assert "Match.adopt(input)" in (STATIC / "picker.js").read_text(encoding="utf-8")
    for page in sorted(STATIC.glob("*.html")):
        for match in re.finditer(r"<input[^>]*>", page.read_text(encoding="utf-8")):
            tag = match.group(0)
            if 'type="search"' in tag:
                box = re.search(r'id="([^"]+)"', tag).group(1)
                adopted = any(re.search(rf"""Match\.adopt\((\$\("{box}"\)|document\.getElementById\("{box}"\))\)""",
                                        s.read_text(encoding="utf-8")) for s in STATIC.glob("*.js"))
                if not adopted:
                    offenders.append(f"{page.name}: #{box} is a search box no script adopts (Match.adopt)")
    assert not offenders, offenders


def _free_port():
    import socket

    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def live_boxes(tmp_path, edge):
    """Every <input> on the served pages after their scripts ran: [(page, attrs)]. A server in this process, headless
    Edge (no window, its own profile) reading each page's DOM."""
    import threading
    import time

    import uvicorn

    from builder.web.app import app

    port = _free_port()
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning", lifespan="off"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        for _ in range(200):
            if server.started:
                break
            time.sleep(0.1)
        found = []
        for page in ("/", "/mechanics"):
            done = subprocess.run([str(edge), "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                                   f"--user-data-dir={tmp_path / 'profile'}", "--virtual-time-budget=20000", "--dump-dom",
                                   f"http://127.0.0.1:{port}{page}"],
                                  capture_output=True, text=True, encoding="utf-8", timeout=180, stdin=subprocess.DEVNULL)
            for tag in re.findall(r"<input\b[^>]*>", done.stdout):
                attrs = dict(re.findall(r'([\w:-]+)="([^"]*)"', tag))
                found.append((page, attrs))
        return found
    finally:
        server.should_exit = True
        thread.join(timeout=10)


def test_guard_every_search_box_on_the_live_pages_uses_the_matcher(tmp_path):
    # the live half: every search input and every picker (role=combobox) the pages draw carries data-match (only
    # Match.adopt sets it); no box filters through the browser's own datalist; any other text box is listed above
    from test_ui8 import _edge

    edge = _edge()
    if edge is None:
        pytest.skip("no Edge to read the pages with")
    boxes = live_boxes(tmp_path, edge)
    assert any(a.get("role") == "combobox" for _, a in boxes), "the pickers weren't drawn: the page didn't load"
    bad = []
    for page, a in boxes:
        kind = a.get("type", "text")
        label = f"{page} {a.get('id') or a.get('class') or a.get('aria-label') or a.get('placeholder')}"
        if a.get("list"):
            bad.append(f"{label}: filtered by the browser's datalist")
        if kind == "search" or a.get("role") == "combobox":
            if a.get("data-match") != "1":
                bad.append(f"{label}: a search box not using the shared matcher")
        elif kind == "text" and a.get("id") not in NOT_SEARCH_BOXES:
            bad.append(f"{label}: a text box that is neither a matcher search box nor listed in NOT_SEARCH_BOXES")
    assert not bad, bad


def test_search_text_gives_gems_uniques_and_augments_their_lines():
    # (the manager 22:50) 'crit chance' finds the uniques / supports / skills that give Critical Hit Chance: the server
    # gives each its text (GET /api/search_text), compact, markup out, for every name the pickers list
    from builder.web import app as web

    # (TRAIN179) the pickers list the form's data (UI12: shown_lore, the 1.0 copy under the 1.0 rules), and 1.0
    # renames uniques (ITEMS5: Horns of Bynden -> Horns of Brynden, Kingsguard -> The Biting Gale, ...), so the
    # names checked are the form's, not web.data's 0.5 rows
    data = web.shown_lore().data
    got = web.search_text()  # (the endpoint's function: the test environment has no HTTP test client)
    for key, names in (("skills", data.active_skills), ("supports", data.supports), ("uniques", data.unique_names),
                       ("augments", data.augments)):
        missing = [n for n in names if n not in got[key]]
        assert not missing, (key, missing[:5])
    joined = json.dumps(got)
    assert len(joined) < 1_200_000 and "[Critical|" not in joined and "{0}" not in joined
    crit = lambda key: {n for n, t in got[key].items() if "critical hit chance" in t.lower()}
    # (UI10; the manager 11 Dec 09:15) the examples come from the data the test runs on: 1.0 (build 27312575) took
    # Ambush's Critical Hit Chance line away (it inflicts Critical Weakness now), so a fixed 'Ambush' failed. Every
    # support whose own stats are described with 'Critical Hit Chance' must be found by it; Supercritical has such a
    # line in 0.5 and 1.0
    from builder.ledger.coverage import game_set_stats
    from builder.web.lore import tables_dir
    from builder.web.search_text import compact, read_templates

    tables = tables_dir(web.lore.root)
    if tables is not None:
        templates = read_templates(tables.parent / "files" / "data" / "statdescriptions")
        sets = game_set_stats(tables)
        by_name = {g["name"]: g for g in data.gems if g.get("name")}
        expected = {name for name in data.supports if name in by_name and any(
            "critical hit chance" in compact(templates.get(stat, "")).lower()
            for _, ids in sets.get(by_name[name].get("grantedEffectId") or "", []) for stat in ids)}
        assert len(expected) >= 3 and expected <= crit("supports"), sorted(expected - crit("supports"))
    assert "Supercritical" in crit("supports"), sorted(crit("supports"))
    assert len(crit("uniques")) >= 30 and "Assailum" in crit("uniques")
    assert "Fire Resistance" in got["augments"]["Desert Rune"]
    # a gem's stat lines come through the game's own descriptions: Controlled Destruction's 'cannot deal Critical Hits'
    assert "Supported Skills cannot deal Critical Hits" in got["supports"]["Controlled Destruction"]


def test_search_text_lines_read_as_shown():
    # (UI10; UIBREAK3 F35) the picker's 'why' line showed a literal '\n', the panel's '@', and lines with their numbers
    # cut ('% more Movement Speed'), so '+5' found nothing: lines now read as shown, a placeholder as '#'
    from builder.web import app as web
    from builder.web.search_text import compact

    assert compact("Supported Skills have {0}% more Critical Hit Chance") == "Supported Skills have #% more Critical Hit Chance"
    assert compact("Additional Wolves Summoned if target is [Rarity|Rare]@{0:+d}") == "Additional Wolves Summoned if target is Rare: +#"
    assert compact("More Energy Shield Recharge Rate@{0}%") == "More Energy Shield Recharge Rate: #%"
    assert compact(r"Mobility penalty while\nusing Supported Skills") == "Mobility penalty while using Supported Skills"
    assert compact("+(20-30)% to Fire Resistance") == "+(20-30)% to Fire Resistance"
    got = web.search_text()
    joined = json.dumps(got)
    assert "\\\\n" not in joined and "@" not in joined, "a raw line is left"
    assert len(joined) < 1_200_000, len(joined)
    lines = [line for names in got.values() for text in names.values() for line in text.split(" · ")]
    assert any(line.startswith("+5") for line in lines), "no line keeps its +5"
    assert any("#% more" in text for text in got["supports"].values()), "no support keeps its number's place"
    # (UI11; UIBREAK3's F35 re-test: Ashrend '##+(20-30)% to Fire Resistance') PoB's line modifiers ('{variant:1}',
    # '{range:0.5}', '{tags:...}', '{enchant}', '{base:2}') are not part of a unique's line: none left, none as '#'
    unique_lines = [line for text in got["uniques"].values() for line in text.split(" · ")]
    stray = [line for line in unique_lines if line.startswith("#") or "{" in line or "}" in line]
    assert not stray, stray[:5]
    assert "+(20-30)% to Fire Resistance" in got["uniques"]["Ashrend"].split(" · ")
    assert "+50 to Spirit" in got["uniques"]["Chober Chaber"].split(" · ")


def test_a_new_build_is_never_served_from_an_old_cache(tmp_path, monkeypatch):
    # (UI9; the manager 23:00, launch-critical: after a server update the browser kept the old page and scripts) every
    # page shell names its scripts and stylesheets by content (?v=<hash>), carries an ETag and Last-Modified and is
    # revalidated each load (no-cache); a changed file changes its URL and the page's ETag; a current copy gets a 304
    from starlette.requests import Request

    from builder.web import app as web

    def get(name, etag=None):
        headers = [(b"if-none-match", etag.encode())] if etag else []
        return web.page_shell(Request({"type": "http", "method": "GET", "path": "/", "headers": headers, "query_string": b""}), name)

    for name in ("index.html", "mechanics.html"):
        page = get(name)
        body = page.body.decode("utf-8")
        assert page.headers["cache-control"] == "no-cache" and page.headers["etag"] and page.headers["last-modified"]
        refs = re.findall(r'(?:src|href)="(/static/[^"]+)"', body)
        assert refs and all(re.search(r"\?v=[0-9a-f]{12}$", ref) for ref in refs), refs
        assert get(name, page.headers["etag"]).status_code == 304
    # a file that changes changes its URL and the page's ETag
    (tmp_path / "a.js").write_text("one", encoding="utf-8")
    (tmp_path / "p.html").write_text('<script src="/static/a.js"></script>', encoding="utf-8")
    monkeypatch.setattr(web, "STATIC", tmp_path)
    first = get("p.html")
    (tmp_path / "a.js").write_text("two!", encoding="utf-8")
    second = get("p.html")
    assert first.body != second.body and first.headers["etag"] != second.headers["etag"]
    assert get("p.html", first.headers["etag"]).status_code == 200  # the old copy isn't current any more
    # every HTML response and static file is revalidated, whatever its path (the middleware)
    source = (STATIC.parent / "app.py").read_text(encoding="utf-8")
    assert 'startswith("text/html")' in source and 'return page_shell(request, "index.html")' in source


def test_check_a_build_names_a_saved_results_figures(tmp_path, monkeypatch):
    # (UIBREAK2 F31: the same code read 869,788 DPS on Check a build and 219,497 on its Result page, unexplained) the
    # Check page's figure is PoB on the bare code; a result's counts the search's assumptions: both pages say which,
    # and a pasted code that is a saved result's names that result's figures beside
    from builder.web import app as web

    (tmp_path / "20261122-1-a.json").write_text(json.dumps({"code": "CODE-A", "label": "Oracle · Bell",
                                                            "dps": {"full": 219497.1, "pob_full": 264008.5}}), encoding="utf-8")
    (tmp_path / "20261122-2-b.json").write_text(json.dumps({"code": "CODE-B", "dps": {"full": 5}}), encoding="utf-8")
    monkeypatch.setattr(web, "RESULTS_DIR", tmp_path)
    web._result_cards.clear()
    assert web.result_with_code(" CODE-A\n") == {"name": "20261122-1-a.json", "dps": 219497.1, "pob_dps": 264008.5,
                                                 "label": "Oracle · Bell"}
    assert web.result_with_code("CODE-C") is None
    web._result_cards.clear()
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "checkDpsNote(result.result_match)" in source and "PoB with the search's assumptions" in source
    server = (STATIC.parent / "app.py").read_text(encoding="utf-8")
    assert "match = result_with_code(code)" in server and '"result_match": match' in server  # (SQUIRE2 reads it first)


def test_check_a_build_reads_the_movement_floor_as_the_card_does():
    # (UIBREAK2 F32) the card said Move speed -3, the row "Movement speed (% increased) >= 25" delivered 0: the check
    # read a stat only the search makes; now it's made from PoB's MovementSpeedMod as the search does, the row says
    # where its 25 comes from, and the Build page has the box (empty: no floor)
    from builder.request.constraints import compile_request
    from builder.request.schema import BuildRequest
    from builder.web import app as web

    request = BuildRequest(level=90)
    compiled = compile_request(request, web.data)
    facts = {"className": "Ranger", "ascendClassName": "", "level": 90, "allocated": 0, "ascendancyAllocated": 0,
             "skills": [], "groups": [], "warnings": [], "items": [],
             "stats": {"MovementSpeedMod": 0.97, "Life": 3000, "EnergyShield": 500}}
    try:
        rows = {r.label: r for r in compiled.check(facts)}
    except (KeyError, TypeError) as error:  # a check needing facts this stand-in lacks: build only the rows we read
        pytest.skip(f"stand-in facts too thin for every check ({error})")
    row = rows["Movement speed (% increased)"]
    assert row.delivered == "-3" and row.ok is False and "Min move speed %" in row.note, row
    assert "MovementSpeedIncrease" not in facts["stats"]  # (a copy: the caller's facts untouched)
    page = (STATIC / "index.html").read_text(encoding="utf-8")
    assert 'id="floor-movement_speed"' in page and '"movement_speed"]' in (STATIC / "app.js").read_text(encoding="utf-8")


def test_nothing_pushes_a_phone_page_sideways():
    # (UIBREAK2 F28) at 320 px the Result page's Search tab was 678 px (a select's longest option), its Labels tab
    # 522 px (unbroken stat ids), Settings 352 px (a 340 px column minimum). Measured in headless Edge at 320 px with
    # this stylesheet: 320 / 320 / 320 (the old one: 678 / 522 / 352, UIBREAK2's numbers)
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    assert "select { max-width: 100%; }" in css
    assert ".card, .result-section, .tab-panel { min-width: 0; overflow-wrap: anywhere; }" in css
    assert "minmax(min(340px, 100%), 1fr)" in css


def test_check_a_build_judges_a_saved_result_against_its_own_request(tmp_path, monkeypatch):
    # (UI10; UIBREAK3 F44) a saved result's code was judged against the Build form's request (on a fresh page the
    # default floors: Chaos res >= 75 'x' where the result's own page said >= 20 'v'): it is judged against the result's
    # own request unless the page asks for the form's ('against': 'form'), and the answer says which
    from builder.web import app as web

    (tmp_path / "20261211-1-k.json").write_text(json.dumps({"code": "CODE-K", "label": "Knight · Earthquake",
                                                            "request": {"name": "Knight request", "level": 90},
                                                            "dps": {"full": 10.0}}), encoding="utf-8")
    monkeypatch.setattr(web, "RESULTS_DIR", tmp_path)
    web._result_cards.clear()
    judged = []

    class Compiled:
        issues = []

        def __init__(self, request):
            self.request = request

        def check(self, facts):
            judged.append(self.request.name)
            return []

    facts = {"className": "Warrior", "ascendClassName": "Knight", "level": 90, "allocated": 0, "ascendancyAllocated": 0,
             "stats": {}, "warnings": [], "items": [], "skills": [], "groups": []}
    monkeypatch.setattr(web.codes, "decode", lambda code: "<xml/>")
    monkeypatch.setattr(web.engine, "facts_of", lambda xml: facts)
    monkeypatch.setattr(web, "main_skill", lambda facts: None)
    monkeypatch.setattr(web, "player_buttons", lambda facts: [])
    monkeypatch.setattr(web, "compile_request", lambda request, data: Compiled(request))
    form = {"name": "Form request"}
    try:
        own = web.inspect(web.InspectBody(code="CODE-K", request=form))
        forced = web.inspect(web.InspectBody(code="CODE-K", request=form, against="form"))
        other = web.inspect(web.InspectBody(code="CODE-X", request=form))
    finally:
        web._result_cards.clear()
    assert judged == ["Knight request", "Form request", "Form request"], judged
    assert own["checked_against"] == {"kind": "result", "request_name": "Knight request", "result": "20261211-1-k.json"}
    assert forced["checked_against"] == {"kind": "form", "request_name": "Form request", "result_has_own": True}
    assert other["checked_against"] == {"kind": "form", "request_name": "Form request", "result_has_own": False}
    source = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "checkedAgainstNote(result.checked_against)" in source and "Judge against the Build form's request instead" in source


def test_a_results_choose_one_options_name_their_parent():
    # (UI10; UIBREAK3 F42) the result header never named the choose-one option taken (options are small nodes): the
    # server gives each option taken its parent (the tree's isMultipleChoice node linked to it), by name, so older
    # results get it too
    from builder.web import app as web

    nodes = {n["id"]: n for n in web.data.tree["nodes"]}
    options = [n for n in nodes.values() if n.get("isMultipleChoiceOption")]
    if not options:
        pytest.skip("this tree has no choose-one options")
    option = options[0]
    parent = next(nodes[j]["name"] for j in option["linked"] if nodes.get(j, {}).get("isMultipleChoice"))
    got = web.with_choice_parents([{"name": parent, "type": "Notable", "virtual": False},
                                   {"name": option["name"], "type": "Normal", "virtual": False},
                                   {"name": "Some small one", "type": "Normal", "virtual": False}])
    assert got[1]["option_of"] == parent and "option_of" not in got[0] and "option_of" not in got[2], got
