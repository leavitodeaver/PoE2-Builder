"""(R10 ITEMS5, the manager 12 Dec 05:41) The 20 live 1.0 gear uniques the tool lacked (workers/ITEMS4.missing20.txt),
staged from their live trade listings or 1.0 cards (CONFIRMED lines only), and the 1.0 names of PoB's renamed uniques:
Pledge of Absolution / The Biting Gale take the place of Aerisvane's Wings / Kingsguard, Horns of Bynden and The Dancing
Mirage carry their 1.0 names, Mjolner needs none (prices fold accents). Pure."""
from __future__ import annotations

import os
import re

import pytest

from builder.data import GameData, new_1_0_uniques, tool_uniques

TOOL_NEW = {  # name -> (base, one line of its text)
    "Aegis Aurora": ("Deified Crest Shield", "Recover Energy Shield equal to 2% of Armour over 4 seconds when you Block"),
    "Bonemeld": ("Gold Amulet", "+50 to Armour per Undead Minion"),
    "Death's Hand": ("Clasped Sceptre", "All Damage dealt by Minions Contributes to Freeze Buildup"),
    "Dreadroar": ("Bloodstone Amulet", "Lose all Rage when you use a Warcry to empower 1 additional Attack per 15 Rage Lost"),
    "Duskblight": ("Bold Sabatons", "(40-50)% of Evasion Rating also grants Chaos Damage reduction"),
    "Fellflight": ("Stellar Amulet", "Adds 1 to (17-21) Lightning damage to Attacks"),
    "Nighthowl": ("Lunar Amulet", "Hits that Freeze targets always inflict Bleeding"),
    "Pledge of Absolution": ("Burnished Gauntlets", "You have Divine Strikes while your Armour is Fully Broken"),
    "Screamcatcher": ("Roaring Staff", "(83-97)% more Spell Damage"),
    "Shattered Moon": ("Frigid Wand", "(51-63)% more Spell Cold Damage"),
    "Solerai's Radiance": ("Plate Belt", "Ignites you inflict on Blinded targets deal Damage (80-100)% faster"),
    "Sorrowshroud": ("Ascetic Garb", "Shade duration is infinite"),
    "Spinehail": ("Penetrating Quiver", "Bow Attacks Sacrifice a random Reviving Minion to fire (2-3) additional Arrows"),
    "The Biting Gale": ("Full Plate", "Deflect all Hits you take while you have Endurance Charges"),
    "The Flame of Hope": ("Tribal Bow", "Ignites inflicted with this Weapon Spread to other Enemies that stay within 2 "
                                        "metres for 0.5 seconds"),
    "The Hallowed Monarch": ("Lavish Crown", "On Killing a Rare monster, a random Linked Minion gains its Modifiers for 60 "
                                             "seconds"),
    "The Honoured Dead": ("Closed Helm", "Targets you Fully Armour Break count as on Full Life"),
    "The Thaumic Draw": ("Volant Quiver", "Benefits granted by Mana Tempest also apply to Attacks"),
    "Vile Communion": ("Lapis Amulet", "That Spell deals 2% more Chaos Damage over Time per Flask Charge removed this way"),
}


def _with_rules(rules: str, fn):
    before = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = rules
    try:
        return fn()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    finally:
        if before is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = before


def _uniques(rules: str) -> dict[str, dict]:
    return _with_rules(rules, lambda: {u["name"]: u for u in GameData().uniques})


@pytest.fixture(scope="module")
def ten():
    return _uniques("1.0")


@pytest.fixture(scope="module")
def five():
    return _uniques("0.5")


def _lines(row: dict) -> list[str]:
    return [re.sub(r"\{[^}]*\}", "", line).strip() for line in row["raw"].splitlines()]


def _implicits(row: dict) -> list[str]:
    lines = _lines(row)
    k = next(i for i, line in enumerate(lines) if line.startswith("Implicits:"))
    return lines[k + 1:k + 1 + int(lines[k].split(":")[1])]


def test_the_19_are_in_the_1_0_pool_only_on_their_bases(ten, five):
    new = new_1_0_uniques()
    for name, (base, line) in TOOL_NEW.items():
        assert name in ten and name not in five and name in new, name  # (unpriced: no divine cap or SSF, as the previews)
        assert ten[name]["base"] == base and line in _lines(ten[name]), name
    bases = _with_rules("1.0", lambda: {b["name"]: b["type"] for b in GameData().bases})
    for name, (base, _) in TOOL_NEW.items():
        assert bases.get(base) == ten[name]["type"], (name, base)


def test_granted_levels_keep_the_users_roll_rule(ten):
    for name in TOOL_NEW:
        for line in _lines(ten[name]):
            if line.startswith("Grants Skill:") and line != "Grants Skill: Raise Shield":  # (the shield's own skill)
                assert line.startswith("Grants Skill: Level (1-20) "), (name, line)


def test_per_unique_care(ten):
    # Death's Hand: the card's three Heart of Ice lines are one skill (the base's), written once
    assert [t for t in _lines(ten["Death's Hand"]) if "Heart of Ice" in t] == ["Grants Skill: Level (1-20) Heart of Ice"]
    # Dreadroar: the base's +(30-40) Life implicit and an EXPLICIT +(60-80) (the listings' explicit domain)
    assert _implicits(ten["Dreadroar"]) == ["+(30-40) to maximum Life"]
    assert "+(60-80) to maximum Life" in _lines(ten["Dreadroar"])
    # Solerai's Radiance: the listing's Charm Slot implicit, (1-2) as the 1.0 belts
    assert _implicits(ten["Solerai's Radiance"]) == ["+(140-180) to Armour", "Has (1-2) Charm Slot"]
    # Shattered Moon: the listings grant only its two skills (no Frigid Wand implicit)
    assert _implicits(ten["Shattered Moon"]) == []
    # (ITEMS14, A67-287: PoB's wording of the 1.0 Pierce line follows it, ledger items14-surpassing-pierce)
    assert _implicits(ten["Spinehail"]) == ["+100% Surpassing chance to Pierce a target", "100% chance to Pierce an Enemy"]
    assert _implicits(ten["The Flame of Hope"]) == ["Targets can be affected by +1 of your Poisons at the same time"]


def test_every_entry_names_its_source():
    rows = {r["name"]: r for r in tool_uniques()}
    for name in TOOL_NEW:
        src = " ".join(rows[name]["sources"])
        assert "live trade listings" in src or "1.0 card (poe2db" in src, name


def test_the_reworked_renames_replace_pobs_0_5_rows(ten, five):
    from builder import renames10

    for old, new in (("Aerisvane's Wings", "Pledge of Absolution"), ("Kingsguard", "The Biting Gale")):
        assert renames10.new_name(old) == new
        assert old not in ten and new in ten
        assert old in five and new not in five
    for row in tool_uniques():
        if row.get("replaces_1_0"):
            assert renames10.new_name(row["replaces_1_0"]) == row["name"], row["name"]


def test_the_biting_gales_lines_have_their_readers(ten):
    from builder.search import conditions, recovery

    lines = _lines(ten["The Biting Gale"])
    assert any(conditions.BITING_GALE_LOSE.match(t) for t in lines)
    assert any(recovery.BITING_GALE_DEFLECT.match(t) for t in lines)


def test_the_name_only_renames(ten, five):
    # (the rename table's rows for these two, the game's spellings, are GAP3's 06837eda0, which TRAIN179 brings: its
    # own tests pin them; this branch alone still has the notes' "Vow of Noama" and no Horns row)
    from builder.search.items10 import UNIQUE_NAMES_10

    assert UNIQUE_NAMES_10 == {"Horns of Bynden": "Horns of Brynden", "The Dancing Mirage": "Vow of Naoma"}
    for old, new in UNIQUE_NAMES_10.items():
        assert new in ten and old not in ten and old in five and new not in five
        assert ten[new]["key"].startswith(new + ", ") and new in _lines(ten[new]) and old not in _lines(ten[new])


def test_mjolner_needs_no_rename():
    from builder.data import liveness
    from builder.search.base_variants import ascii_name

    assert liveness.plain("Mjölner") == "Mjolner" == ascii_name("Mjölner")


def test_renamed_uniques_keep_their_runeforging_recipe():
    from builder.search.base_variants import recipes

    by_unique, _ = recipes()
    for old, new in (("Horns of Bynden", "Horns of Brynden"), ("The Dancing Mirage", "Vow of Naoma")):
        olds = {to for (u, to) in by_unique if u == old}
        assert olds and olds == {to for (u, to) in by_unique if u == new}, old


def test_the_celestial_brace_on_its_1_0_base():
    from builder import preview

    row = {r["name"]: r for r in preview.unique_rows()}["The Celestial Brace"]
    assert row["base"] == "Destroyer Mitts" and "Your Armour cannot be Broken" in _lines(row)
    data = _with_rules("1.0", lambda: preview.add_bases(GameData()))
    base = {b["name"]: b for b in data.bases}["Destroyer Mitts"]
    # (FIXUP9: STALE: PoB's 1.0 overlay, now the default, holds Destroyer Mitts itself (game-27464856
    # Data/Bases/gloves.lua 76-84: Armour 153, level 61, str 76), so preview.add_bases skips its row and the base is
    # PoB's own, not hidden; over 0.5 data the preview row adds it hidden)
    from builder.pob import data10
    assert base["armour"]["Armour"] == 153 and base["req"] == {"level": 61, "str": 76}
    assert base.get("hidden") or (data10.active() and not base.get("preview"))


def test_the_unread_lines_are_gap_rows():
    from builder.ledger.coverage import preview_unique_gaps, tool_unique_gaps

    gaps = tool_unique_gaps()
    assert "Gain Fortified when you Block a Hit while your Shield is Raised" in preview_unique_gaps()["The Celestial Brace"]
    # (probe POE2T15229) PoB reads these, so they are no longer gap rows (coverage.PROBED_PARSES) ...
    assert "(83-97)% more Spell Damage" not in gaps["Screamcatcher"]
    assert "(51-63)% more Spell Cold Damage" not in gaps["Shattered Moon"]
    assert "Grants Skill: Level (1-20) Maul" not in gaps["Dreadroar"]
    assert "Melee Skills have (25-75)% reduced Detonation Time" not in gaps["Caged Mammoth"]
    # ... and this stays: PoB has no "slower" revive form (the ledger's ranged stand-in applies it: ITEMS6)
    assert "Grants Skill: Level (1-20) Unleash" not in gaps["Screamcatcher"]  # (ITEMS6: the ledger re-maps it)
    assert "Minions Revive (30-50)% slower" in gaps["Bonemeld"]
    assert "Grants Skill: Level (1-20) Blazing Vortex" in gaps["The Flame of Hope"]  # (no 0.5 gem: 1.0 overlay)


def test_the_more_spell_lines_are_left_to_pobs_own_parser():
    # (ITEMS5, the manager 06:05) Screamcatcher's "(83-97)% more Spell Damage" and Shattered Moon's "(51-63)% more Spell
    # Cold Damage" get NO reader of ours: PoB's ModParser reads the "N% more" form with the "spell" damage flag (its own
    # parses below; RECHECK1's 1.0 "N% more Spell Damage" weapon prefixes rely on the same parse, RECHECK6), so a second
    # reader would count them twice. They were coverage gap rows only because 0.5's ModCache never held that exact template
    # (PROVEN since: probe POE2T15229 parses "90% more Spell Damage" as Damage MORE 90 flags=2 and "57% more Spell
    # Cold Damage" as ColdDamage MORE 57 flags=2; coverage.PROBED_PARSES). The ledger adds no
    # stand-in for them (none here: a gap row moves no number). These pins break if PoB's parse of the pieces changes.
    from builder.ledger import translate
    from builder.ledger.coverage import POB_SRC

    cache = (POB_SRC / "Data" / "ModCache.lua").read_text(encoding="utf-8")
    assert ('c["3% more Spell Damage per Power Charge"]={{[1]={[1]={type="Multiplier",var="PowerCharge"},flags=2,'
            'keywordFlags=0,name="Damage",type="MORE",value=3}},nil}') in cache
    assert 'c["130% increased Spell Physical Damage"]={{[1]={flags=2,keywordFlags=0,name="PhysicalDamage",type="INC",value=130}},nil}' in cache
    parser = (POB_SRC / "Modules" / "ModParser.lua").read_text(encoding="utf-8")
    assert '["^(%d+)%% more"] = "MORE",' in parser and '["spell"] = { flags = ModFlag.Spell },' in parser
    assert translate("90% more Spell Damage") is None and translate("57% more Spell Cold Damage") is None


def test_the_probed_parses_cite_pobs_own_reading():
    from builder.ledger.coverage import PROBED_PARSES

    assert PROBED_PARSES["#% more Spell Damage"] == "Damage MORE"
    assert PROBED_PARSES["#% more Spell Cold Damage"] == "ColdDamage MORE"
    assert PROBED_PARSES["Grants Skill: Level # Unleash"].startswith("ExtraSkill LIST (re-mapped")  # (ITEMS6)
