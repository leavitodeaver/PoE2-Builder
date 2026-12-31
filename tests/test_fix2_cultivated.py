"""FIX2, U347: the current game's list of what the Vaal Cultivation Orb can do, and the program that makes it. No PoB."""
import importlib.util
import json

import pytest

from builder import ROOT
from builder.search import cultivated


@pytest.fixture(autouse=True)
def rules_1_0(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")


@pytest.fixture(scope="module")
def maker():
    spec = importlib.util.spec_from_file_location("build_cultivated", ROOT / "tools" / "build_cultivated.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def raws():
    from builder.data import GameData

    try:
        return {u["name"]: u["raw"] for u in GameData().uniques}
    except FileNotFoundError:
        pytest.skip("no data dump")


def test_the_uniques_that_came_with_1_0_are_in_it(raws):
    new = {"Viper's Pledge", "Zalatl's Ire", "Collapsing Horizon", "Spiteful Floret"}
    assert new <= set(cultivated.uniques()) and len(cultivated.uniques()) == 52
    assert set(cultivated.uniques()) <= set(raws)
    assert len(cultivated.outcomes("Viper's Pledge")) == 9 and len(cultivated.outcomes("Zalatl's Ire")) == 5
    assert cultivated.explicit_lines("Collapsing Horizon", raws["Collapsing Horizon"])[0][1] == "+(3-6)% to Critical Hit Chance"


def test_the_lines_the_orb_may_take_are_the_current_games(raws):
    def lines(name):
        return [t for _, t in cultivated.explicit_lines(name, raws[name])]
    assert "You count as on Low Life" in lines("Coward's Legacy")  # (1.0's line: 0.5's list didn't know it)
    assert "Lose all Power Charges on reaching maximum Power Charges" not in lines("Redflare Conduit")  # ("can no longer remove")
    assert "Shocks you when you reach maximum Power Charges" in lines("Redflare Conduit")
    three = [t for t in lines("Rathpith Globe") if "Non-Channelling" in t]
    assert len(three) == 1 and three[0].count("Non-Channelling") == 3  # (they go together)
    gone = cultivated.explicit_lines("Rathpith Globe", raws["Rathpith Globe"], ignored={
        "Non-Channelling Spells cost an additional 6% of your maximum Life"})
    assert not any("Non-Channelling" in t for _, t in gone)


def test_the_words_of_1_0_reach_the_models():
    """"Remove Bleeding on you when ...": the model read it, the list of what is read held 0.5's words only."""
    assert any("Remove Bleeding" in " ".join(o["lines"]) for o in cultivated.outcomes("Zerphi's Genesis"))


def test_every_number_is_the_games():
    about = cultivated.load_10()["_about"]
    tables = ROOT / "data" / about["game"] / "tables"
    if not (tables / "Mods.json").is_file():
        pytest.skip(f"no tables of {about['game']} here")
    mods, stats = (json.loads((tables / f"{n}.json").read_text(encoding="utf-8")) for n in ("Mods", "Stats"))
    rows = {r["Id"]: r for r in mods}
    for name, unique in cultivated.load_10()["uniques"].items():
        for o in unique["outcomes"]:
            row = rows[o["mod"]]
            game = [[stats[row[f"Stat{i}"]]["Id"], *row[f"Stat{i}Value"]] for i in range(1, 9)
                    if row.get(f"Stat{i}") is not None and row.get(f"Stat{i}Value")]
            assert o["stats"] == game, (name, o)


def _made(maker, page, **notes):
    stats = {"MutatedA": [["life", 5, 10]], "MutatedB": [["life", 5, 10]], "MutatedC": [["speed", -40, 40]], "MutatedD": [["x", 1, 1]]}
    lines = {"MutatedA": ["(5-10)% increased Life"], "MutatedB": ["(5-10)% increased Life"], "MutatedD": ["First", "Second"],
             "MutatedC": ["(-40-40)% reduced Speed"], "Own": ["+(1-9) to Mana"]}
    raws = {"A Unique": "Rarity: UNIQUE\nA Unique\nA Base\nImplicits: 0\n{range:0.5}+(1-9) to Mana\nIts own words"}
    maker.NOTES_SAY = {"gone": {}, "new": {}, "kept": {}, "together": {}, **notes}
    return maker.made_10(page, stats, {"Own"}, lines, {"MutatedA": [("(5-10)% increased Life", True)]}, raws)


def test_the_maker_matches_the_pages_words_to_the_games_mods(maker, monkeypatch):
    monkeypatch.setattr(maker, "NOTES_SAY", maker.NOTES_SAY)  # (_made sets its own: put back after)
    page = {"A Unique": {"lines": [], "outcomes": ["(5—10)% increased Life", "(40--40)% reduced Speed", "FirstSecond"]}}
    made, problems = _made(maker, page)
    assert not problems and [o["mod"] for o in made["A Unique"]["outcomes"]] == ["MutatedA", "MutatedC", "MutatedD"]
    assert [(r["text"], r["replaceable"]) for r in made["A Unique"]["lines"]] == [("+(1-9) to Mana", True), ("Its own words", False)]
    assert [o["pob_reads"] for o in made["A Unique"]["outcomes"]] == [True, False, False]


def test_the_maker_stops_where_something_no_longer_fits(maker, monkeypatch):
    monkeypatch.setattr(maker, "NOTES_SAY", maker.NOTES_SAY)
    page = {"A Unique": {"lines": [], "outcomes": ["(5—10)% increased Life"]}}
    assert _made(maker, {"A Unique": {"lines": [], "outcomes": ["(6—10)% increased Life"]}})[1]  # (other numbers than the game's)
    assert _made(maker, {"Another": {"lines": [], "outcomes": []}})[1]  # (a unique the tool doesn't have)
    assert _made(maker, page, gone={"A Unique": ["MutatedC"]})[1]  # (a note with nothing left to take away)
    assert _made(maker, page, new={"A Unique": ["MutatedA"]})[1]  # (one that the page shows by now)
    assert _made(maker, page, kept={"A Unique": ["Words it no longer has"]})[1]
    assert _made(maker, page, gone={"Another": ["MutatedA"]})[1]
    made, problems = _made(maker, page, gone={"A Unique": ["MutatedA"]}, new={"A Unique": ["MutatedC"]}, kept={"A Unique": ["+(1-9) to Mana"]})
    assert not problems and [o["mod"] for o in made["A Unique"]["outcomes"]] == ["MutatedC"]
    assert not any(r["replaceable"] for r in made["A Unique"]["lines"]) and made["A Unique"]["kept"] == ["+(1-9) to Mana"]
