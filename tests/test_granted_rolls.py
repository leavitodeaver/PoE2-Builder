"""A unique's granted-skill level, priced per level from trade listings (builder/search/granted_rolls.py; the user, 8 Nov
2026: "Needed roll, trade-priced")."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.data import GameData, unique_versions
from builder.report.shopping import granted_filters, granted_roll_note, stat_index, unique_ladder
from builder.report.version_prices import VersionPricing, granted_entries
from builder.search import granted_rolls, models
from builder.search.context import ItemOption, Context

STATS = {"skill.cast_lightning_spell_on_hit": {"text": "Grants Skill: Level # Thundergod's Wrath", "type": "skill"},
         "skill.spirit_vessel_companion": {"text": "Grants Skill: Level # Spirit Vessel", "type": "skill"}}


@pytest.fixture(scope="module")
def data() -> GameData:
    return GameData()


def raw_of(data: GameData, name: str) -> str:
    return next(u["raw"] for u in data.uniques if u["name"] == name)


def test_every_unique_granting_a_rolled_level_is_found(data) -> None:
    rolled = {u["name"] for u in data.uniques if granted_rolls.rolled(u["raw"])}
    # PoB's export, build bb52d6b368: 62 uniques, every one (1-20); the game files hold no level for them
    assert {"Mjolner", "Forgotten Warden", "Svalinn", "Dusk Vigil", "The Unborn Lich"} <= rolled
    assert len(rolled) >= 60
    assert granted_rolls.rolled(raw_of(data, "Dusk Vigil")) == [("Firebolt", 1, 20), ("Ember Fusillade", 1, 20)]


def test_a_level_is_set_on_every_rolled_line(data) -> None:
    for name, level in (("Mjolner", 19), ("Dusk Vigil", 18), ("Forgotten Warden", 1), ("Svalinn", 20)):
        raw = granted_rolls.with_level(raw_of(data, name), level)
        levels = [models.granted_level(m)[0] for m in models.GRANTED_RANGE.finditer(raw)]
        assert levels and set(levels) == {level}, name
    # The export's own {range:} on the line is replaced, and setting it twice keeps one tag
    once = granted_rolls.with_level(raw_of(data, "Mjolner"), 12)
    twice = granted_rolls.with_level(once, 18)
    assert twice.count("{range:") == once.count("{range:") <= raw_of(data, "Mjolner").count("{range:") + 1
    assert models.granted_level_notes([("Mjolner", twice)])[0]["value"] == 18


def test_labels_and_listing_levels() -> None:
    label = granted_rolls.label(19, "Thundergod's Wrath")
    assert granted_rolls.parse_label([label]) == (19, "Thundergod's Wrath")
    assert granted_rolls.parse_label(["Medium Ring"]) is None and granted_rolls.parse_label([]) is None
    item = {"grantedSkills": [{"name": "Grants Skill", "values": [["Level 18 Thundergod's Wrath", 25]]}]}
    assert granted_rolls.listed_level(item, "Thundergod's Wrath") == 18
    assert granted_rolls.listed_level(item, "Spirit Vessel") is None


def test_the_job_finds_each_unique_and_its_stat(data) -> None:
    entries, unsearchable = granted_entries(data, STATS)
    assert {e["name"] for e in entries} == {"Mjolner", "Forgotten Warden"}
    mjolner = next(e for e in entries if e["name"] == "Mjolner")
    assert (mjolner["stat"], mjolner["low"], mjolner["high"]) == ("skill.cast_lightning_spell_on_hit", 1, 20)
    assert "Svalinn (Cast on Block)" in unsearchable  # no stat given here: named, not guessed


def test_the_job_prices_a_ladder_of_levels(data, tmp_path, monkeypatch) -> None:
    """Mjolner on the trade site, 10 Nov 2026: level 18 at 1 chaos, 19 at 1 chaos, 20 only corrupted at 40+ div."""
    monkeypatch.setattr(unique_versions, "DATA_ROOT", tmp_path)
    market = {1: [(18, 0.01)] * 4 + [(19, 0.02)] * 6, 19: [(19, 0.01)] * 10, 20: [(20, 40), (20, 55), (20, 80)]}

    class Site:
        def __init__(self) -> None:
            self.queries = []

        def stats(self, offline=False):
            return STATS

        def site_unique_name(self, name, offline=False):
            return name

        def search(self, league, query, max_age=None, **wait):
            assert "name" not in query["query"] and query["query"]["type"] == "Torment Club"
            minimum = query["query"]["stats"][0]["filters"][0]["value"]["min"]
            self.queries.append(minimum)
            found = market.get(minimum, [])
            return {"id": str(minimum), "total": len(found), "result": [f"{minimum}.{n}" for n in range(len(found))],
                    "url": f"url{minimum}", "fetched_at": 5000.0}

        def fetch(self, ids, query_id, max_age=None, **wait):
            return [{"listing": {"price": {"amount": price, "currency": "divine"}},
                     "item": {"grantedSkills": [{"values": [[f"Level {level} Thundergod's Wrath", 25]]}]}}
                    for level, price in market[int(query_id)]]

    site = Site()
    feed = SimpleNamespace(table=lambda league, refresh=False: SimpleNamespace(currency={"divine": 1.0}))
    job = VersionPricing(site, feed, data)
    mjolner = next(e for e in granted_entries(data, STATS)[0] if e["name"] == "Mjolner")
    kept = job.price_granted("Test", mjolner, {"divine": 1.0})
    assert site.queries == [1, 19, 20]
    assert [(e["variants"], e["price"]) for e in kept] == [
        (["Grants Skill: Level 18+ Thundergod's Wrath"], 0.01), (["Grants Skill: Level 19+ Thundergod's Wrath"], 0.01),
        (["Grants Skill: Level 20+ Thundergod's Wrath"], 55)]
    assert len(unique_versions.load("Test")) == 3


def test_the_search_buys_each_priced_level(data) -> None:
    raw = raw_of(data, "Mjolner")
    option = ItemOption("Mjolner", "Torment Club", "One Hand Mace", None, raw, True, 0.02, "high", 65)
    priced = {f"k{level}": {"name": "Mjolner", "variants": [granted_rolls.label(level, "Thundergod's Wrath")],
                            "listed": listed, "price": price, "priced_at": 5000.0}
              for level, listed, price in ((18, 2000, 0.01), (19, 400, 0.02), (20, 21, 55.0), (17, 0, None))}
    ctx = SimpleNamespace(ssf=False, unique_versions=priced, price_cap=50.0)
    versions = Context.granted_versions(ctx, option)
    # Level 20 costs more than the cap; nobody lists 17
    assert [(o.price, o.variants) for o in versions] == [
        (0.01, ("Grants Skill: Level 18+ Thundergod's Wrath",)), (0.02, ("Grants Skill: Level 19+ Thundergod's Wrath",))]
    assert [models.granted_level_notes([("Mjolner", o.raw)])[0]["value"] for o in versions] == [18, 19]
    assert versions[0].confidence.startswith("trade, Thundergod's Wrath level 18+")
    assert len(Context.granted_versions(ctx, option, capped=False)) == 3
    # Unpriced: the level-20 roll (THE USER's fact, 8 Dec 2026; the manager 09 Dec 00:16, COV75; was the 11 Nov endgame
    # 18), at the feed's price, MEDIUM, with an asterisk in the shopping list
    unpriced = Context.granted_versions(SimpleNamespace(ssf=False, unique_versions={}, price_cap=50.0), option)
    assert len(unpriced) == 1 and unpriced[0].price == option.price and not unpriced[0].variants
    assert unpriced[0].describe()["granted_level"] == granted_rolls.TOP_LEVEL == 20
    note = models.granted_level_notes([("Mjolner", unpriced[0].raw, unpriced[0].granted_basis)])[0]
    assert note["value"] == 20 and note["confidence"] == "medium" and "roll up to level 20" in note["basis"]
    assert "poe.ninja's for the cheapest copy of any level" in note["basis"]
    assert models.granted_level_notes([("Mjolner", versions[0].raw, versions[0].granted_basis)])[0]["confidence"] == "trade"
    shop = granted_roll_note(raw, None, unpriced[0].describe()["granted_level"])
    assert shop.startswith("* The build assumes Thundergod's Wrath at level 20 of 1-20: the level-20 roll")
    assert "MEDIUM confidence" in shop and "poe.ninja's for the cheapest copy of any level" in shop
    # SSF: the level-20 roll too (COV75, 09 Dec: not PoB's middle one), nothing priced
    ssf = Context.granted_versions(SimpleNamespace(ssf=True, unique_versions=priced, price_cap=50.0), option)
    assert len(ssf) == 1 and ssf[0].describe()["granted_level"] == 20 and not ssf[0].variants
    assert "granted_level" not in option.describe()  # (the plain text, as PoB loads it: the middle roll)
    assert models.granted_level_notes([("Mjolner", option.raw)])[0]["confidence"] == "theory"


def test_the_shopping_list_searches_and_names_the_level(data) -> None:
    lines = granted_filters(19, "Thundergod's Wrath", stat_index(STATS))
    assert lines == [{"text": "Grants Skill: Level 19+ Thundergod's Wrath", "value": {"min": 19},
                      "id": "skill.cast_lightning_spell_on_hit"}]
    label, query = unique_ladder({"name": "Mjolner", "base": "Torment Club", "version_lines": lines})[0]
    assert label == "this version"
    assert query["query"]["stats"][0]["filters"] == [{"id": "skill.cast_lightning_spell_on_hit", "value": {"min": 19}}]
    note = granted_roll_note(raw_of(data, "Mjolner"), [granted_rolls.label(19, "Thundergod's Wrath")])
    assert "Thundergod's Wrath at level 19 or higher" in note and "trade site's listings" in note
    assert "middle roll" in granted_roll_note(raw_of(data, "Mjolner"))


def test_a_level_whose_text_two_stats_share_is_searched_by_either(data) -> None:
    """Earthbound and Choir of the Storm both grant Lightning Bolt, under two trade stats of one text;
    searched by the first alone, Choir's 2,627 listings came back as 0 (trade, 11 Nov 2026)."""
    stats = {"skill.lightning_bolt": {"text": "Grants Skill: Level # Lightning Bolt", "type": "skill"},
             "skill.unique_breach_lightning_bolt": {"text": "Grants Skill: Level # Lightning Bolt", "type": "skill"}}
    both = list(stats)
    choir = next(e for e in granted_entries(data, stats)[0] if e["name"] == "Choir of the Storm")
    assert choir["stats"] == both
    lines = granted_filters(18, "Lightning Bolt", stat_index(stats))
    assert lines[0]["any_of"] == both
    label, query = unique_ladder({"name": "Choir of the Storm", "base": "Jade Amulet", "version_lines": lines})[0]
    assert label == "this version"
    assert query["query"]["stats"] == [{"type": "count", "value": {"min": 1}, "filters": [
        {"id": stat_id, "value": {"min": 18}} for stat_id in both]}]


def test_the_auspex_unpriced_assumes_the_level_20_roll():
    """COV75 (the manager 09 Dec 00:16): THE USER's confirmed fact, "all items can roll up to level 20", outranks
    RESEARCH35 R35-7's 15 (poe2db, Fextralife). The Auspex's unpriced copy assumes 20 like every other; the sources' 15
    is named in the guide's note as a re-check. A priced listing still wins (test_the_search_buys_each_priced_level)."""
    assert granted_rolls.assumed_level("The Auspex") == granted_rolls.assumed_level("Mjolner") == granted_rolls.TOP_LEVEL == 20
    assert granted_rolls.KNOWN_LEVELS["The Auspex"] == 15  # (a record only)
    raw = "The Auspex\nExquisite Vest\nImplicits: 0\nGrants Skill: Level (1-20) Mist Raven"
    option = ItemOption("The Auspex", "Exquisite Vest", "Body Armour", None, raw, True, 5.0, "high", 65)
    unpriced = Context.granted_versions(SimpleNamespace(ssf=False, unique_versions={}, price_cap=50.0), option)
    assert len(unpriced) == 1 and unpriced[0].describe()["granted_level"] == 20
    note = models.granted_level_notes([("The Auspex", unpriced[0].raw, unpriced[0].granted_basis)])[0]
    assert note["value"] == 20 and note["confidence"] == "medium"
    assert "roll up to level 20" in note["basis"] and "one copy of The Auspex at Level 15" in note["basis"] and "RE-CHECK" in note["basis"]
    shop = granted_roll_note(raw, None, unpriced[0].describe()["granted_level"])
    assert shop.startswith("* The build assumes Mist Raven at level 20 of 1-20: the level-20 roll")


def test_a_range_after_other_tags_is_the_one_pob_keeps(data) -> None:
    """BUILDTEST1 (bt01, 9 Dec): a base-variant copy's text (PoB's export) carries `{variant:2}{range:0.5}Grants Skill`.
    with_level used to put its {range:} in front and leave the 0.5, which PoB (the LAST {range:} wins, Item.lua 982-997)
    loaded: Runeforged The Covenant's Life Remnants at 11, while the note read the front tag and said 18."""
    from builder.search import base_variants
    line = "{variant:2}{range:0.5}Grants Skill: Level (1-20) Life Remnants"
    assert models.granted_level(next(models.GRANTED_RANGE.finditer(line)))[0] == 11  # PoB's reading of it
    set_18 = granted_rolls.with_level(line, 18)
    assert set_18.count("{range:") == 1 and "{variant:2}" in set_18
    assert models.granted_level(next(models.GRANTED_RANGE.finditer(set_18)))[0] == 18
    covenant = next(u for u in data.uniques if u["name"] == "The Covenant")
    copies = base_variants.offered_copies(covenant, {b["name"] for b in data.bases})
    assert copies, "The Covenant's Runeforged / Runemastered copies"
    for copy in copies:
        raw = granted_rolls.with_level(copy["raw"], 18)
        line = next(x for x in raw.splitlines() if "Life Remnants" in x)
        assert line.count("{range:") == 1, line
        assert [n["value"] for n in models.granted_level_notes([("The Covenant", raw, "endgame")])] == [18]
