"""GAP2: tools/readiness10_numbers.py re-reads the game numbers our code copies from the game tables (pure)."""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import readiness10_numbers as n  # noqa: E402


def test_every_registered_constant_is_read_from_the_code():
    """A constant that moved or was renamed shows as CODE NOT READ: none today (the registry is current)."""
    missing = []
    for file, const, path, lookup, *_ in n.spec.ROWS:
        try:
            n.code_value(file, const, path)
        except Exception as e:  # noqa: BLE001
            missing.append(f"{file} {const} {path}: {e}")
    assert not missing, missing[:5]
    assert len(n.spec.ROWS) >= 400


def test_same_changed_and_gone(tmp_path, monkeypatch):
    game = tmp_path / "game-1"
    (game / "tables").mkdir(parents=True)
    (game / "tables" / "KeywordPopups.json").write_text(json.dumps([
        {"Id": "Recently", "Definition": "Recently refers to the past 8 seconds."},
        {"Id": "LowLife", "Definition": "You are on Low Life while at 35% of your maximum Life or below."},
    ]), encoding="utf-8")
    rows = [  # RECENTLY_S-like rows against the real code: models.py etc. are not read, a stand-in file is
        ("tools/readiness10_numbers_spec.py", "ms", (), ("KW", "Recently", r"past (\d+) seconds"), "x/1000", "dps", ""),
        ("tools/readiness10_numbers_spec.py", "pc", (), ("KW", "LowLife", r"at (\d+)%"), "x", "dps", ""),
        ("tools/readiness10_numbers_spec.py", "dm", (), ("KW", "Gone", r"(\d+)"), "x", "dps", ""),
    ]
    monkeypatch.setattr(n.spec, "ROWS", rows)
    monkeypatch.setattr(n, "code_value", lambda file, const, path: ({"ms": 0.004, "pc": 35, "dm": 1}[const], 1))
    counts = n.run(game, tmp_path / "out")
    assert counts == {"DIFFERS": 1, "yes": 1, "no": 1}
    md = (tmp_path / "out" / "numbers.md").read_text(encoding="utf-8")
    assert "DIFFERS" in md and "LOOKUP FAILED" in md
    n.use(n.DATA / "game-26650308")


def test_a_table_the_export_lacks_comes_from_the_extra_folder(tmp_path):
    game, extra = tmp_path / "game-1", tmp_path / "snap"
    (game / "tables").mkdir(parents=True)
    (extra / "tables").mkdir(parents=True)
    (extra / "tables" / "DefaultMonsterStats.json").write_text(json.dumps([{"DisplayLevel": "82", "Armour": 7}]),
                                                               encoding="utf-8")
    n.use(game, extra)
    try:
        assert n.resolve(("SNAPROW", "snapshot-x", "DefaultMonsterStats", "DisplayLevel", "82", "Armour"))[0] == 7
    finally:
        n.use(n.DATA / "game-26650308")
