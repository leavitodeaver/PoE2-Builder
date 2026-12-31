"""U348 (Greentusk drops in 1.0 and was offered already; what was missing is every upgraded version PoB's texts don't hold): 1.0's Verisium
Anvil recipes, the copies they make, their bases, rows and own lines, their prices. The part on the real PoB: test_fix2_upgrades_pob."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

import pytest

from builder import preview, renames10
from builder.data import GameData, data_dir
from builder.data.prices import Price, PriceTable
from builder.search import base_variants, context

ROOT = Path(__file__).resolve().parents[1]
TABLES = ROOT / "data" / "game-27643583" / "tables"
SWORD = "Greentusk\nSanctuary Sword\nLevelReq: 10\nImplicits: 1\nParried lasts for an additional +(1-2) seconds\nAdds (8-12) to (14-20) Physical Damage"


@pytest.fixture(scope="module")
def data():
    if not (data_dir() / "uniques.json").exists() or not renames10.base_names_10():
        pytest.skip("no 1.0 PoB data dump")
    return preview.add_uniques(GameData(data_dir()))


@pytest.fixture(scope="module")
def offered(data):
    names = {b["name"] for b in data.bases}
    return {base_variants.ascii_name(u["name"]): base_variants.offered_copies(u, names) for u in data.uniques}


@pytest.fixture
def ten(monkeypatch):
    monkeypatch.setattr(renames10, "base_names_10", lambda: True)


def block(raw: str) -> list[str]:
    lines = raw.split("\n")
    at = next(i for i, l in enumerate(lines) if l.startswith("Implicits:"))
    return [base_variants.TAGGED.match(l).group(2) for l in lines[at + 1:at + 1 + int(lines[at].split(":")[1])]]


def test_every_recipe_has_its_copy(offered):
    doc = json.loads(base_variants.RUNEFORGING_10.read_text(encoding="utf-8"))
    missing = [(r["unique"], r["to"]) for r in doc["unique_recipes"] if r["to"] not in {c["base"] for c in offered.get(r["unique"], [])}]
    assert missing == [("Heretic's Veil", "Runemastered Twilight Tiara")]  # (in no list of the tool's, and nobody lists one: UNVERIFIED)
    assert len(doc["unique_recipes"]) > 300 and all(r["materials"] for r in doc["unique_recipes"] + doc["base_recipes"])


def test_the_versions_of_patch_1_0_1_and_the_second_steps(offered):
    for name in ("Redbeak", "Bluetongue", "Greentusk", "Edge of Confluence", "Winter's Bite", "Seske's Spoon", "Viper's Pledge",
                 "Ancestral Arbalest"):
        assert [c["version"] for c in offered[name]] == ["Runeforged"], name
    for name in ("Brynhand's Mark", "Hoghunt", "Hrimnor's Hymn", "Brain Rattler", "Tyranny's Grip", "Rampart Raptor", "Double Vision",
                 "Spiteful Floret", "Hysseg's Claw", "The Sentry", "Pillar of the Caged God"):
        assert [c["version"] for c in offered[name]] == ["Runeforged", "Runemastered"], name


def test_a_base_two_uniques_share_goes_by_the_uniques_own_row(offered):
    def weapon(name):
        (copy,) = offered[name]
        assert "row" not in copy
        return dict(l.removeprefix("LedgerWeaponBase:").split(" ") for l in copy["raw"].split("\n") if l.startswith("LedgerWeaponBase:"))

    assert (weapon("Redbeak")["PhysicalMin"], weapon("Redbeak")["PhysicalMax"], weapon("Redbeak")["CritChanceBase"]) == ("74", "110", "5")
    assert (weapon("Hiltless")["PhysicalMax"], weapon("Hiltless")["CritChanceBase"]) == ("86", "5")
    assert weapon("Bluetongue") == {} == weapon("Edge of Confluence")  # (the rows PoB keeps)
    boar = next(c for c in offered["Bristleboar"] if c["version"] == "Runemastered")["raw"]
    assert "LedgerMod:Evasion BASE 82" in boar and "LedgerMod:Ward BASE 100" in boar
    hand = next(c for c in offered["Hand of Wisdom and Action"] if c["version"] == "Runemastered")["raw"]
    assert all(l in hand for l in ("LedgerMod:Evasion BASE 32", "LedgerMod:EnergyShield BASE 10", "LedgerMod:Ward BASE -31"))
    assert all("LedgerMod" not in c["raw"] for n in ("The Wanderer", "Dreamer's Benediction") for c in offered[n])


def test_an_upgrade_keeps_the_old_bases_line_beside_its_own(offered):
    held = {n: block(offered[n][-1]["raw"]) for n in ("Hyrri's Ire", "The Blood Thorn", "Matsya", "Nightwalker", "Viper's Pledge", "Greentusk")}
    assert held["Hyrri's Ire"] == ["(30-40)% increased Elemental Ailment Threshold", "You are Immune to Bleeding"]
    assert held["The Blood Thorn"] == ["50% increased Magnitude of Bleeding you inflict"]
    assert held["Matsya"] == ["Freeze you inflict can be Consumed +1 times before being removed"]
    assert held["Nightwalker"][0] == "5% increased Movement Speed" and held["Greentusk"] == ["Parried lasts for an additional +(1-2) seconds"]
    assert sum("Corrupted Blood" in l for l in held["Viper's Pledge"]) == 1  # (PoB's base breaks the line in two)
    for name, words in {"Tangletongue": "Final Strikes can be performed twice", "Brutus' Lead Sprinkler": "chance to Sunder",
                        "Cloak of Defiance": "Offering Skills have"}.items():
        (line,) = [l for l in offered[name][-1]["raw"].split("\n") if words in l]
        assert "{base:1,2}" in line, line


def test_no_line_is_counted_twice(offered):
    for name, copies in offered.items():
        for c in copies:
            lines = c["raw"].split("\n")
            at, count = base_variants._implicit_block(lines)
            mine = [base_variants._shape(l) for l in lines[at + 1:at + 1 + count]
                    if (base_variants._base_tag(l) or [str(c["index"])]).count(str(c["index"])) and "{variant" not in l]
            assert max(Counter(mine).values(), default=1) == 1, (name, c["base"], mine)


def test_under_the_0_5_rules_nothing_changes(monkeypatch):
    monkeypatch.setattr(renames10, "base_names_10", lambda: False)
    monkeypatch.setenv("POE2_RULES", "0.5")
    bases = {"Sanctuary Sword", "Runeforged Sanctuary Sword"}
    assert base_variants.offered_copies({"name": "Greentusk", "base": "Sanctuary Sword", "raw": SWORD}, bases) == []
    assert ("Greentusk", "Runeforged Sanctuary Sword") not in base_variants.recipes()[0]


def test_the_copy_is_priced_by_its_recipe_or_its_own_listing(ten):
    listed = lambda base, divine, n: Price("Greentusk", divine, n, "UniqueWeapons", base, None, False)
    mats = {"Verisium": 0.0001, "Uhtred's Crest of the Chalice": 0.04}
    table = PriceTable("test", {n: Price(n, v, None, "Verisium") for n, v in mats.items()}, {"Greentusk": [listed("Sanctuary Sword", 0.01, 900)]}, 0.0)
    made = base_variants.copy_price(table, "Greentusk", "Runeforged Sanctuary Sword")
    assert made["divine"] == pytest.approx(0.01 + 1720 * 0.0001 + 0.04) and "its own anvil recipe" in made["how"]
    table.uniques["Greentusk"].append(listed("Runeforged Sanctuary Sword", 0.15, 276))
    assert base_variants.copy_price(table, "Greentusk", "Runeforged Sanctuary Sword")["divine"] == 0.15


def test_the_uniques_that_pob_lacks_get_their_copies_prices(data):
    """context.copy_prices read PoB's uniques alone, so Greentusk's, Shiversting's and Edge of Confluence's copies were never offered."""
    found = {n: [Price(n, 0.2, 50, "UniqueWeapons", base, None, False)] for n, base in {
        "Greentusk": "Runeforged Sanctuary Sword", "Shiversting": "Runeforged Bastard Sword", "Edge of Confluence": "Runeforged Arced Blade"}.items()}
    prices = context.copy_prices(PriceTable("test", {}, found, 0.0))
    assert {n: prices[context.copy_key(n, p[0].base)][0] for n, p in found.items()} == dict.fromkeys(found, 0.2)


def test_the_new_bases_have_the_games_numbers():
    if not (TABLES / "WeaponTypes.json").exists():
        pytest.skip("no game tables 27643583")
    read = lambda name: json.loads((TABLES / f"{name}.json").read_text(encoding="utf-8"))
    ids = {r["Name"]: i for i, r in enumerate(read("BaseItemTypes"))}
    weapons, armours = ({r["BaseItemType"]: r for r in read(n)} for n in ("WeaponTypes", "ArmourTypes"))
    rows = [r for r in preview.base_rows() if r["name"].startswith("Rune")]
    assert len(rows) == 8
    for r in rows:
        if r.get("armour"):
            a = armours[ids[r["name"]]]
            assert [r["armour"][k] for k in ("Armour", "Evasion", "Ward")] == [a["Armour"], a["Evasion"], a["Ward"]]
            continue
        w, mine = weapons[ids[r["name"]]], r["weapon"]
        assert sum(v for k, v in mine.items() if k.endswith("Min")) == w["DamageMin"] and sum(v for k, v in mine.items() if k.endswith("Max")) == w["DamageMax"]
        assert mine["CritChanceBase"] * 100 == w["CritChance"] and mine["AttackRateBase"] == pytest.approx(1000 / w["Speed"], abs=0.006)
        assert mine["Range"] == w["RangeMax"]


def test_the_anvils_versions_are_the_pages(offered):
    """ANVIL_VERSIONS: each unique's count is that of the copies offered on that base, where the search tells them apart."""
    for (name, base), n in base_variants.ANVIL_VERSIONS.items():
        assert {c.get("versions") for c in offered[base_variants.ascii_name(name)] if c["base"] == base and c["anvil"]} == {n}, name
