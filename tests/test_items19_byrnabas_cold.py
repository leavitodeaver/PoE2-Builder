"""ITEMS19 row 2: Byrnabas rolls ONE of two line sets (Lightning res + Cannot be Shocked, or Cold res + Cannot be
Chilled); the search offers the plain (Lightning) belt and a Cold copy, priced as the plain unique. Pure: no PoB."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder.search import unique_line_variants
from builder.search.unique_line_variants import line_variant_copies, swapped

NAME = "Byrnabas"
TABLES = Path(__file__).resolve().parent.parent / "data" / "game-27404403" / "tables"
RAW = ("Byrnabas\nWide Belt\nVariant: Pre 0.1.1\nVariant: Current\nImplicits: 2\nHas (1-2) Charm Slot\n"
       "(20-30)% increased Flask Charges gained\n+(40-60) to maximum Mana\n{variant:1}+(20-30)% to Lightning Resistance\n"
       "{variant:2}+(30-40)% to Lightning Resistance\n+1 to Limit of Storm Skills\n(7-12) Life Regeneration per second\n"
       "Cannot be Shocked\nGrants Skill: Level (1-20) Storm Caster\n")


@pytest.mark.skipif(not TABLES.exists(), reason="game tables 27404403 not extracted")
def test_the_game_has_the_two_sets_with_one_range():
    mods = json.loads((TABLES / "Mods.json").read_text(encoding="utf-8"))
    stats = json.loads((TABLES / "Stats.json").read_text(encoding="utf-8"))
    rows = {m["Id"]: m for m in mods if m["Id"].startswith("UniqueByrnabas")}
    assert set(rows) == {"UniqueByrnabasColdVariation1", "UniqueByrnabasLightningVariation1"}
    cold = rows["UniqueByrnabasColdVariation1"]
    assert [stats[cold["Stat1"]]["Id"], stats[cold["Stat2"]]["Id"]] == ["base_cold_damage_resistance_%",
                                                                         "base_cannot_be_chilled"]
    assert cold["Stat1Value"] == rows["UniqueByrnabasLightningVariation1"]["Stat1Value"] == [30, 40]


def test_the_cold_copy_swaps_both_lines_under_1_0_only(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    copies = line_variant_copies(NAME, RAW)
    assert len(copies) == 1 and copies[0]["version"].startswith("Cold variant")
    lines = copies[0]["raw"].splitlines()
    assert "{variant:2}+(30-40)% to Cold Resistance" in lines and "Cannot be Chilled" in lines
    assert not any("Lightning Resistance" in line or "Cannot be Shocked" in line for line in lines)
    # every other line as it was (the Storm limit line is the same on both)
    assert [l for l in lines if "Cold" not in l and "Chilled" not in l] == \
        [l for l in RAW.splitlines() if "Lightning Resistance" not in l and "Shocked" not in l and "Storm Caster" not in l]
    # (AUDIT98 A67-362; ITEMS20) PoB resolves the name "Storm Caster" to the Lightning tornado: the Cold copy's grant
    # names the Cold tornado by id through the bridge's LedgerSkill tag (installLedgerSkill)
    grant = [l for l in lines if "Storm Caster" in l]
    assert grant == ["{tags:LedgerSkill_ByrnabasTornadoColdPlayer}Grants Skill: Level (1-20) Storm Caster"]
    assert "NOT counted" not in copies[0]["version"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert line_variant_copies(NAME, RAW) == []


def test_a_swap_that_finds_no_line_gives_no_copy(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert swapped(RAW.replace("Cannot be Shocked\n", ""), unique_line_variants.LINE_SWAPS_10[NAME][0][1]) is None
    assert line_variant_copies(NAME, RAW.replace("Cannot be Shocked\n", "")) == []


def test_the_search_offers_the_plain_belt_and_the_cold_copy_at_its_price(monkeypatch):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(Context, "unique_price", lambda self, name: (5.0, "high"))  # (a pure run has no price feed)
    ctx = Context(make_payload(BuildRequest(level=95, class_name="Warrior", budget={"divines": 100000})))
    belts = [o for o in ctx.item_options.get("Belt", []) if o.name == NAME]
    plain = [o for o in belts if not o.version]
    cold = [o for o in belts if o.version.startswith("Cold variant")]
    assert plain and len(cold) == 1, [(o.version, o.price) for o in belts]
    assert cold[0].price == plain[0].price and cold[0].price_note == unique_line_variants.PRICE_NOTE
    assert "Cannot be Chilled" in cold[0].raw and "Cannot be Shocked" not in cold[0].raw
    assert "Cannot be Shocked" in plain[0].raw and "Cannot be Chilled" not in plain[0].raw


def test_pob_has_two_storm_casters_and_its_lookup_takes_the_lightning_one():
    """(AUDIT98 A67-362) why the Cold copy needs its grant by id: both 1.0 gems are named Storm Caster; PoB's name lookup is
    filled in sorted gem-id order, so ...Lightning (after ...Cold) wins."""
    gems = Path(__file__).resolve().parent.parent / "data" / "pob-data-1_0" / "game-27404403" / "Data" / "Gems.lua"
    if not gems.exists():
        pytest.skip("1.0 overlay not extracted")
    text = gems.read_text(encoding="utf-8")
    ids = ["Metadata/Items/Gems/SkillGemByrnabasTornadoCold", "Metadata/Items/Gems/SkillGemByrnabasTornadoLightning"]
    for gem_id in ids:
        at = text.index(f'["{gem_id}"]')
        assert 'name = "Storm Caster"' in text[at:at + 200]
    assert sorted(ids)[-1].endswith("Lightning")


def test_the_cold_tag_names_a_skill_the_overlay_has_and_the_bridge_reads():
    """(ITEMS20) the tag's id is the Cold gem's granted effect; the bridge's hook reads 'LedgerSkill_<word chars>'."""
    import re
    root = Path(__file__).resolve().parent.parent
    other = root / "data" / "pob-data-1_0" / "game-27404403" / "Data" / "Skills" / "other.lua"
    gems = root / "data" / "pob-data-1_0" / "game-27404403" / "Data" / "Gems.lua"
    if not other.exists() or not gems.exists():
        pytest.skip("1.0 overlay not extracted")
    sid = unique_line_variants.STORM_CASTER_COLD_ID
    assert f'skills["{sid}"]' in other.read_text(encoding="utf-8")
    text = gems.read_text(encoding="utf-8")
    at = text.index('["Metadata/Items/Gems/SkillGemByrnabasTornadoCold"]')
    assert f'grantedEffectId = "{sid}"' in text[at:at + 400]
    bridge = (root / "engine" / "bridge.lua").read_text(encoding="utf-8")
    assert 'tag:match("^LedgerSkill_(%w+)$")' in bridge and re.fullmatch(r"\w+", sid)


def test_the_real_price_feed_offers_both_belts(monkeypatch):
    """ITEMS27 (the manager 18 Dec 00:11): with the cached poe.ninja table (no faked price) the search's pool holds the
    plain belt and the Cold copy at one price (skipped with no cached table)."""
    from builder.data.prices import PriceFeed
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    monkeypatch.delenv("POE2_RULES", raising=False)
    request = BuildRequest(level=95, class_name="Warrior", budget={"divines": 50})
    try:
        table = PriceFeed().table(request.league, refresh=False)
    except Exception as exc:  # (no cached price files in this checkout)
        pytest.skip(f"no cached price table: {exc}")
    if table is None or table.unique(NAME) is None:
        pytest.skip("the cached table has no Byrnabas price")
    belts = [o for o in Context(make_payload(request, table)).item_options.get("Belt", []) if o.name == NAME]
    versions = sorted(o.version or "" for o in belts)
    assert versions[0] == "" and sum(v.startswith("Cold variant") for v in versions) == 1, versions
    assert len({o.price for o in belts}) == 1
