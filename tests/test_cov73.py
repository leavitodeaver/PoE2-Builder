"""COV73: coverage audit fixes (engine-free; no PoB boot)."""
import json

from builder.ledger import coverage


def _tables(tmp_path, words):
    (tmp_path / "Words.json").write_text(json.dumps(words), encoding="utf-8")
    (tmp_path / "UniqueStashLayout.json").write_text(json.dumps([{"WordsKey": i} for i in range(len(words))]),
                                                     encoding="utf-8")
    return tmp_path


def test_a_renamed_unique_is_known_by_its_shown_name(tmp_path):
    """(RESEARCH94 R93-12, HIGH) Words.Text is internal, Text2 is the shown name PoB uses: The Immortan = The Road
    Warrior. A unique is missing only when neither name is PoB's, and is reported under its shown name."""
    tables = _tables(tmp_path, [{"Text": "The Immortan", "Text2": "The Road Warrior"},
                                {"Text": "Husk of Dreams", "Text2": "Reverie"},
                                {"Text": "Plain", "Text2": ""},
                                {"Text": "Internal Only", "Text2": "Shown Only"}])
    known = frozenset({"The Road Warrior", "Reverie", "Plain"})
    assert coverage.missing_uniques(tables, known) == ["Shown Only"]


def test_the_real_tables_hold_no_seven_renames_as_missing():
    tables = coverage.game_tables_dir()
    assert tables is not None
    missing = set(coverage.missing_uniques(tables, coverage.pob_unique_names()))
    assert not missing & {"The Immortan", "Husk of Dreams", "Brynabas", "Sekhema's Resolve Fire", "Sekhema's Resolve Cold",
                          "Sekhema's Resolve Lightning", "Splinter of Loratta", "The Road Warrior", "Reverie", "Byrnabas"}
