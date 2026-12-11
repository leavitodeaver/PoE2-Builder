"""(UI9; THE USER, 10 Dec: "I want to be able to type in "crit chance" and have it bring up everything with "critical hit
chance". partial string matching") The shared search matcher, builder/web/static/match.js, run in Node on a table of
cases and on the real passive trees (0.5 and 1.0)."""

import json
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
    ])
    text = "+5% to Critical Hit Chance"
    assert [text[s:e] for s, e in got[0]["spans"]] == ["Critical", "Chance"]  # (an abbreviation marks its whole word)
    assert [("+20 to maximum Energy Shield")[s:e] for s, e in got[1]["spans"]] == ["Energy", "Shield"]
    assert [("Electroshock")[s:e] for s, e in got[2]["spans"]] == ["shock"]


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
