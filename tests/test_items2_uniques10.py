"""ITEMS2 (the manager 10 Dec 22:02): the 1.0 uniques pre-staged from RESEARCH106 (1.0 PREVIEW: subject to change)
reach the search under the 1.0 rules only, in the wording the models that read them expect; new ones are priced as the
preview's new uniques (unpriced: offered only with no divine cap, or in SSF); their 1.0-only lines PoB ignores are
listed (coverage.tool_unique_gaps)."""
import os
from types import SimpleNamespace

import pytest

from builder.data import GameData, new_1_0_uniques, tool_uniques

CHANGED = {"The Pandemonius", "Blood Price", "Xoph's Blood", "Icefang Orbit", "Umbilicus Immortalis",
           "The Everlasting Gaze", "Stone of Lazhwar", "Keelhaul", "Coward's Legacy", "The Taming", "Igniferis",
           "Alpha's Howl"}
NEW_TOOL = {"Fidelio", "Nightwalker", "Ako's Answer"}  # (ITEMS4, TRAIN178 merge: Benevolence is UNIQ10's builder/preview/uniques.json entry on this base, one entry per unique (the manager 18:31); ITEMS2's identical tool_uniques copy was dropped, and UNIQ10's ledger entry uniq10-chaos-incarnate models Chaos Incarnate)
NEW_PREVIEW = {"Belmund's Bane": "Winged Dagger", "Hiltless": "Arced Blade", "The Watcher in the Dark": "Rotwood Oar"}


def _uniques(rules: str) -> dict[str, str]:
    before = os.environ.get("POE2_RULES")
    os.environ["POE2_RULES"] = rules
    try:
        data = GameData()
        return {u["name"]: u for u in data.uniques}
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    finally:
        if before is None:
            os.environ.pop("POE2_RULES", None)
        else:
            os.environ["POE2_RULES"] = before


@pytest.fixture(scope="module")
def ten():
    return _uniques("1.0")


@pytest.fixture(scope="module")
def five():
    return _uniques("0.5")


def _lines(unique: dict) -> list[str]:
    import re

    return [re.sub(r"\{[^}]*\}", "", line).strip() for line in unique["raw"].splitlines()]


def test_every_entry_is_labelled_a_preview():
    rows = {r["name"]: r for r in tool_uniques()}
    for name in CHANGED:
        assert any("1.0 PREVIEW" in s for s in rows[name]["sources_1_0"]), name
    for name in NEW_TOOL:
        assert rows[name]["only_1_0"] and any("1.0 PREVIEW" in s for s in rows[name]["sources"]), name


def test_new_ones_only_under_1_0(ten, five):
    for name in NEW_TOOL:
        assert name in ten and name not in five, name


def test_the_texts_models_read(ten, five):
    from builder.search import conditions, lowlife, models, r10_mechb3

    pan = _lines(ten["The Pandemonius"])
    assert any(conditions.FROZEN_INVERT.match(t) for t in pan)
    # (ITEMS14, 13 Dec: the LIVE item has no Penetration, RESEARCH112's 33 trade listings; ITEMS3's poe2db card lagged)
    assert "Damage Penetrates 75% Cold Resistance" not in pan
    assert "Damage Penetrates 75% Cold Resistance" in _lines(five["The Pandemonius"])  # (0.5 unchanged)
    import re

    top = [re.sub(r"\((\d+)-(\d+)\)", lambda m: m.group(2), t) for t in _lines(ten["Blood Price"])]  # (top roll)
    assert r10_mechb3.life_cost_percent(top) == pytest.approx(20)  # (ITEMS3: the 1.0 card's (15-20)%; the notes' 25-33)
    assert any(lowlife.COUNT_LOW_LIFE.match(t) for t in _lines(ten["Coward's Legacy"]))
    assert any(models.UNDEAD_UNKILLABLE.search(t) for t in _lines(ten["Umbilicus Immortalis"]))
    taming = " ".join(_lines(ten["The Taming"]))
    rolled = re.sub(r"\((\d+)-(\d+)\)", r"\2", taming)
    assert {m.group(2) for m in conditions.WIND_GROUND_CHANCE.finditer(rolled)} == {"Ignited", "Shocked", "Chilled"}
    assert "+60 to Spirit" in _lines(ten["Alpha's Howl"]) and "+100 to Spirit" in _lines(five["Alpha's Howl"])
    assert "(25-35)% increased Magnitude of Poison you inflict" in _lines(ten["Icefang Orbit"])


def test_umbilicus_moves_to_rawhide_belt(ten, five):
    assert ten["Umbilicus Immortalis"]["base"] == "Rawhide Belt"
    umb = _lines(ten["Umbilicus Immortalis"])  # (Rawhide Belt's implicit, then 1.0's belt implicit numbers)
    assert any(t.endswith("increased Life Recovery from Flasks") for t in umb)
    assert not any(t.endswith("increased Mana Recovery from Flasks") for t in umb)
    assert five["Umbilicus Immortalis"]["base"] == "Linen Belt"


def test_preview_new_uniques_and_bases():
    from builder import preview

    rows = {r["name"]: r for r in preview.unique_rows()}
    bases = {b["name"] for b in preview.base_rows()}
    for name, base in NEW_PREVIEW.items():
        assert rows[name]["base"] == base and base in bases, name
    data = preview.add_uniques(GameData())
    names = {u["name"] for u in data.uniques}
    assert set(NEW_PREVIEW) <= names
    there = {b["name"]: b for b in data.bases}
    assert there["Winged Dagger"]["weapon"]["PhysicalMin"] == 23 and there["Winged Dagger"]["hidden"]


def test_one_point_zero_only_lines_pob_ignores_are_listed():
    from builder.ledger.coverage import tool_unique_gaps

    gaps = tool_unique_gaps()
    assert "Hits treat Frozen Enemy Monster Elemental Resistance values as inverted" in gaps["The Pandemonius"]  # (ITEMS3)
    assert "Benevolence" not in gaps  # (ITEMS4, TRAIN178 merge: Benevolence is UNIQ10's builder/preview/uniques.json entry on this base, one entry per unique (the manager 18:31); ITEMS2's identical tool_uniques copy was dropped, and UNIQ10's ledger entry uniq10-chaos-incarnate models Chaos Incarnate)
    # (COV75's 1.0 texts too: Blackflame's 1.0 line now gets its ledger stand-in under 1.0)
    # (ITEMS4, TRAIN178 merge: RECHECK1's 3273723fe gave Blackflame the 1.0 Mods wording "increases Fire Hit Damage Taken")
    assert any(line.startswith("Withered you inflict also increases Fire Hit") for line in gaps["Blackflame"])


@pytest.mark.parametrize("budget, ssf, offered", [(None, False, True), (5.0, False, False), (5.0, True, True)])
def test_a_new_tool_unique_is_priced_as_the_previews(budget, ssf, offered):
    from builder.search.context import Context

    assert "Fidelio" in new_1_0_uniques() and "Elysium" in new_1_0_uniques()  # (was Benevolence: (ITEMS4, TRAIN178 merge: Benevolence is UNIQ10's builder/preview/uniques.json entry on this base, one entry per unique (the manager 18:31); ITEMS2's identical tool_uniques copy was dropped, and UNIQ10's ledger entry uniq10-chaos-incarnate models Chaos Incarnate))
    request = SimpleNamespace(budget=SimpleNamespace(divines=budget, ssf=ssf), preview_1_0=True)
    ctx = SimpleNamespace(ssf=False, unique_prices={}, request=request, price_cap=budget or 1e9)
    ctx.market_price = lambda name: Context.market_price(ctx, name)  # (ITEMS30: unique_price reads it, within the budget)
    got = Context.unique_price(ctx, "Fidelio")
    assert (got is not None) is offered
    if got is not None:
        assert got[0] is None  # (unpriced: never free)
