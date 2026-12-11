"""GAP2: tools/readiness10_code.py finds the code's 0.5 names, ids and ledger wordings a new data side lacks (pure)."""
import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import readiness10_code as r  # noqa: E402


def _game(folder: Path, gems: list[tuple[str, str]], nodes: list[tuple[str, str]], mods: list[str], stats: list[str]):
    t = folder / "tables"
    t.mkdir(parents=True)
    bases = [{"Id": i, "Name": n} for i, n in gems] + [{"Id": "Metadata/Items/Ring", "Name": "Iron Ring"}]
    (t / "BaseItemTypes.json").write_text(json.dumps(bases), encoding="utf-8")
    (t / "SkillGems.json").write_text(json.dumps([{"BaseItemType": k} for k in range(len(gems))]), encoding="utf-8")
    (t / "PassiveSkills.json").write_text(json.dumps([{"Id": i, "Name": n} for i, n in nodes]), encoding="utf-8")
    (t / "Mods.json").write_text(json.dumps([{"Id": m} for m in mods]), encoding="utf-8")
    (t / "Stats.json").write_text(json.dumps([{"Id": s} for s in stats]), encoding="utf-8")


def _tree(path: Path, nodes: dict):
    path.write_text(json.dumps({"nodes": {k: {"skill": int(k), "name": n, "stats": s} for k, (n, s) in nodes.items()}}),
                    encoding="utf-8")


def _setup(tmp_path: Path):
    _game(tmp_path / "old", [("Gems/A", "Mirage Archer"), ("Gems/B", "Arc"), ("Gems/C", "Old Gem Support")],
          [("n1", "Inner Turmoil"), ("n2", "Heavy Hitter")], ["ModKept", "ModGoneX"], ["stat_kept", "stat_gone_x"])
    _game(tmp_path / "new", [("Gems/A", "Projected Mirage"), ("Gems/B", "Arc")],
          [("n2", "Heavy Hitter")], ["ModKept"], ["stat_kept"])
    code = tmp_path / "code"
    (code / "builder").mkdir(parents=True)
    (code / "builder" / "m.py").write_text(
        '"""Docstring naming Arc and Inner Turmoil is not code."""\n'
        'TABLE = {"Mirage Archer": 1, "Arc": 2}\n'
        'NODES = ("Inner Turmoil", "Heavy Hitter")\n'
        'IDS = ["ModGoneX", "ModKept", "stat_gone_x"]\n'
        'GEM = "Old Gem"\n', encoding="utf-8")
    (code / "builder" / "both.py").write_text('X = {"Mirage Archer", "Projected Mirage"}\n', encoding="utf-8")
    return code


def test_names_vanished_and_renamed_by_id(tmp_path):
    code = _setup(tmp_path)
    s = r.run(tmp_path / "out", old_game=tmp_path / "old", new_game=tmp_path / "new", root=code, ledger_entries=[])
    rows = [line.split("\t") for line in (tmp_path / "out" / "names.tsv").read_text(encoding="utf-8").splitlines()]
    head, body = rows[0], rows[1:]
    got = {(b[head.index("file")], b[head.index("name")]): b for b in body}
    # the renamed gem: found in m.py without the new name, handled in both.py
    m = got[("builder/m.py", "Mirage Archer")]
    assert m[head.index("renamed_to")] == "Projected Mirage" and m[head.index("file_names_new")] == "no"
    assert got[("builder/both.py", "Mirage Archer")][head.index("file_names_new")] == "yes"
    # a removed node, a removed mod id and stat id, a removed support named without " Support"
    for name in ("Inner Turmoil", "ModGoneX", "stat_gone_x", "Old Gem"):
        assert ("builder/m.py", name) in got, name
    # kept names are never listed; the docstring is not code
    assert not any(n in ("Arc", "Heavy Hitter", "ModKept") for _, n in got)
    assert sum(1 for f, n in got if n == "Inner Turmoil") == 1
    assert s["kinds_compared"] == ["gem", "node", "base", "mod", "stat"]
    assert "unique" in s["kinds_not_compared"]


def test_no_new_game_compares_only_what_the_new_side_gives(tmp_path):
    code = _setup(tmp_path)
    _tree(tmp_path / "t05.json", {"1": ("Inner Turmoil", ["Maximum Volatility is 30"]),
                                  "2": ("Heavy Hitter", ["10% increased Armour if you've consumed an Endurance Charge Recently"])})
    _tree(tmp_path / "t10.json", {"2": ("Heavy Hitter", ["10% increased Armour if you've consumed an [EnduranceCharge|Endurance Charge] in the past 8 seconds"])})
    entries = [SimpleNamespace(id="e-recently", kind="pob_gap",
                               pattern=re.compile(r"^(\d+)% increased Armour if you've consumed an Endurance Charge Recently$", re.I)),
               SimpleNamespace(id="e-kept", kind="pob_gap", pattern=re.compile(r"increased Armour", re.I))]
    s = r.run(tmp_path / "out", old_game=tmp_path / "old", new_tree=tmp_path / "t10.json", old_tree=tmp_path / "t05.json",
              root=code, ledger_entries=entries)
    assert s["kinds_compared"] == ["node"]          # gems / mods are NOT compared: the tree file doesn't give them
    names = (tmp_path / "out" / "names.tsv").read_text(encoding="utf-8")
    assert "Inner Turmoil" in names and "ModGoneX" not in names
    ledger = (tmp_path / "out" / "ledger.tsv").read_text(encoding="utf-8")
    assert "e-recently" in ledger and "e-kept" not in ledger
    assert "in the past 8 seconds" in ledger        # the closest new line, markup dropped
    assert "[" not in ledger.split("\n")[1].split("\t")[5]


def test_markup_and_literals(tmp_path):
    assert r.plain("[Hit|Hits] against you deal [Fire] Damage") == "Hits against you deal Fire Damage"
    assert r.plain("Grants Skill: <underline>{Pyromantic Pact}") == "Grants Skill: Pyromantic Pact"
    f = tmp_path / "x.yaml"
    f.write_text("# Arc in a comment\n- skill: Arc\n  match: '^Arc$'\n", encoding="utf-8")
    texts = [t for _, t in r.literals(f)]
    assert "Arc" in texts and "^Arc$" in texts and not any("comment" in t for t in texts)


def test_renames_table_rows_are_read():
    rows = r.renames()
    olds = {row["old"] for row in rows}
    assert {"Mirage Archer", "Armour Break I", "Catharsis"} <= olds
