"""The in-game item card (UI4; THE USER, 10 Dec: "it should add it in a nicely formatted box to look like it does in game,
displaying all the stats with the proper art"): builder/web/static/itemcard.js draws the card parts itemtext.py reads,
checked in a fake DOM (tests/itemcard_render_check.mjs), with the art index and without it (the public download)."""
from __future__ import annotations

import json
import pathlib
import subprocess

import pytest

from builder.data import GameData
from builder.request.itemtext import parse
from tests.test_itemtext import AEGIS_CROWN_POB, ANVIL_POB_UNIQUE_LIST, BROOD_EDGE_GAME, DARKNESS_ENTHRONED_ADVANCED

ROOT = pathlib.Path(__file__).resolve().parents[1]
STATIC = ROOT / "builder" / "web" / "static"
MAGIC_NO_RARITY = "Glowing Sapphire Ring of the Lynx\nItem Level: 52\n+12% to Cold Resistance\n+38 to maximum Mana"


@pytest.fixture(scope="module")
def drawn(tmp_path_factory):
    # the checkout's portable Node.js, else one in a folder above (a worktree under scratch/ shares the main checkout's)
    found = next((hit for folder in (ROOT, *ROOT.parents)
                  if (hit := sorted((folder / "tools" / "node").glob("node-*/node.exe")))), [])
    if not found:
        pytest.skip("no portable Node.js under tools/node (see builder/data/gamefiles.py)")
    data = GameData()
    cases = [("anvil", True, ANVIL_POB_UNIQUE_LIST), ("anvil-no-art", False, ANVIL_POB_UNIQUE_LIST),
             ("brood", True, BROOD_EDGE_GAME), ("darkness", True, DARKNESS_ENTHRONED_ADVANCED),
             ("aegis compact", True, AEGIS_CROWN_POB), ("magic", False, MAGIC_NO_RARITY)]
    fixture = tmp_path_factory.mktemp("itemcard") / "cards.json"
    fixture.write_text(json.dumps([[label, art, parse(text, data).card()] for label, art, text in cases]), encoding="utf-8")
    done = subprocess.run([str(found[-1]), str(ROOT / "tests" / "itemcard_render_check.mjs"), str(STATIC), str(fixture)],
                          capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return {row["label"]: row for row in map(json.loads, done.stdout.strip().splitlines())}


def test_a_unique_from_pobs_list_draws_its_frame_names_and_sections(drawn):
    card = drawn["anvil"]
    assert "ic-unique" in card["className"] and card["names"] == ["The Anvil", "Bloodstone Amulet"]
    assert "ic-double" in card["head"]
    assert card["props"] == ["Requires: Level 18"]
    implicit = [m for m in card["mods"] if "ic-implicit" in m[0]]
    assert implicit == [["ic-mod ic-implicit", "+(30-40) to maximum Life"]]
    # requirements, implicit, explicit: three sections, two separators between them
    assert card["seps"] == len(card["blocks"]) - 1 == 2
    assert card["icon"] == ["unique", "The Anvil"]  # the unique's own art


def test_without_the_art_the_same_card_draws_plainly(drawn):
    plain, framed = drawn["anvil-no-art"], drawn["anvil"]
    assert (plain["names"], plain["props"], plain["mods"], plain["seps"]) == (framed["names"], framed["props"], framed["mods"],
                                                                              framed["seps"])
    assert "ic-framed" not in plain["head"]
    assert plain["icon"] == ["base", "Bloodstone Amulet"]  # (no unique art: the base's placeholder)


def test_a_rare_weapon_shows_properties_requirements_and_its_granted_skill(drawn):
    card = drawn["brood"]
    assert "ic-rare" in card["className"] and card["names"] == ["Brood Edge", "Jagged Spear"]
    assert card["props"][:2] == ["Physical Damage: 33-61", "Elemental Damage: 39-62, 9-14"]
    assert "Requires: Level 59, 33 Str, 81 Dex" in card["props"] and "Item Level: 76" in card["props"]
    kinds = [m[0].split()[1] for m in card["mods"]]
    assert kinds == ["ic-implicit", "ic-granted"] + ["ic-explicit"] * 5
    assert card["icon"] == ["base", "Jagged Spear"]


def test_an_advanced_copy_unique_shows_runes_ranges_flavour_corrupted_and_its_note(drawn):
    card = drawn["darkness"]
    order = [b.split()[1] for b in card["blocks"] if "ic-section-" in b]
    assert order == ["ic-section-enchant", "ic-section-implicit", "ic-section-explicit", "ic-section-flavour"]
    assert ["ic-mod ic-implicit", "Has 1 Charm Slot (1-3)"] in card["mods"]
    assert card["flags"] == ["Corrupted"] and card["note"] == ["Note: ~b/o 40 exalted"]


def test_a_pob_export_rare_and_a_magic_item_without_a_rarity_line(drawn):
    aegis = drawn["aegis compact"]
    assert "ic-compact" in aegis["className"] and aegis["flags"] == ["Corrupted"]
    assert aegis["props"][:3] == ["Quality: +30%", "Armour: 875", "Energy Shield: 244"]
    assert sum("ic-rune" in m[0] for m in aegis["mods"]) == 3
    magic = drawn["magic"]
    assert "ic-magic" in magic["className"] and magic["names"] == ["Glowing Sapphire Ring of the Lynx"]
    assert "ic-single" in magic["head"]
