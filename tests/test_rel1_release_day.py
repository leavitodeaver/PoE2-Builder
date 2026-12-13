"""R10 REL1, 11 Dec readiness: the export scripts take the game / PoB build folders as parameters, the poe2db re-fetch
parses both pages as COV33 / COV34 did, and the 1.0 price league is found by poe.ninja id only once it is listed."""
from __future__ import annotations

import importlib.util
from pathlib import Path

from builder.data import prices

ROOT = Path(__file__).resolve().parents[1]


def _tool(name: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / "tools" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_release_league_is_found_only_once_listed_and_softcore_trade():
    assert prices.DEFAULT_LEAGUE == prices.RELEASE_LEAGUE  # (R10 REL4, 13 Dec: switched once poe.ninja listed it)
    before = [{"id": "Forbidden Rites", "name": "Forbidden Rites"}, {"id": "Standard", "name": "Standard"}]
    assert prices.release_league_id(before) is None
    after = before + [{"id": "HC Conquerors of Wraeclast", "name": "HC Conquerors of Wraeclast"},
                      {"id": "Hardcore Conquerors of Wraeclast", "name": "Hardcore Conquerors of Wraeclast"},
                      {"id": "SSF Conquerors of Wraeclast", "name": "SSF Conquerors of Wraeclast"},
                      {"id": "Conquerors of Wraeclast", "name": "Conquerors of Wraeclast"}]
    assert prices.release_league_id(after) == "Conquerors of Wraeclast"
    assert prices.release_league_id([{"id": "conquerorsofwraeclast", "name": "Conquerors of Wraeclast"}]) == \
        "conquerorsofwraeclast"  # (poe.ninja's id may differ from the name: the id is what is returned)


def test_export_scripts_take_the_game_folder_as_a_parameter(tmp_path):
    for name in ("build_cultivated", "build_beast_mods"):
        tool = _tool(name)
        source = (ROOT / "tools" / f"{name}.py").read_text(encoding="utf-8")
        assert "game-26476662" not in source.split('"""', 2)[2].replace("the first build used 26476662", "")
        game = tmp_path / "game-12345678" / "tables"
        game.mkdir(parents=True, exist_ok=True)
        assert tool.game_tables(str(game.parent)) == game and tool.game_tables(str(game)) == game
        newest = tool.game_tables()
        assert newest.name == "tables" and (newest / "Mods.json").exists() and newest.parent.name.startswith("game-")
        args = ["a", "--game", "X", "b"]
        assert tool.take_flag(args, "--game") == "X" and args == ["a", "b"]


PAGE = """<h5>Runeforging /2</h5><h5>Unique Runeforging /1</h5>
<h5>Unique Runeforging /1</h5><div class="col"><div><a class="x" href="Runeforged_Slim_Mace">Runeforged Slim Mace</a></div><div>Cost: <a class="UniqueItems UniqueItem" href="Frostbreath">Frostbreath</a> <a class="whiteitem" href="Slim_Mace">Slim Mace</a>,
<span><a class="item_currency StackableCurrency" href="Verisium">Verisium</a> x205</span></div></div></h5>
<h5>Runeforging /2</h5><div class="col"><div><a class="w" href="Runeforged_Fur_Plate">Runeforged Fur Plate</a></div><div>Cost: <a class="whiteitem" href="Fur_Plate">Fur Plate</a>, <span><a class="item_currency StackableCurrency" href="Verisium">Verisium</a> x25</span></div></div></h5>"""


def test_refetch_parses_both_runeforging_sections():
    tool = _tool("refetch_poe2db_tables")
    uniques, bases = tool.parse_runeforging(PAGE)
    assert [(u["unique"], u["from_base"], u["result"], u["materials"]) for u in uniques] == [
        ("Frostbreath", "Slim Mace", "Runeforged Slim Mace", [["Verisium", 205]])]
    assert [(b["from"], b["result"], b["materials"]) for b in bases] == [("Fur Plate", "Runeforged Fur Plate", [["Verisium", 25]])]
    doc = tool.runeforging_doc(uniques, bases, "2026-12-11")
    assert doc["unique_recipes"] == [{"unique": "Frostbreath", "from": "Slim Mace", "to": "Runeforged Slim Mace",
                                      "materials": {"Verisium": 205}}]
    assert "fetched 2026-12-11" in doc["source"]
