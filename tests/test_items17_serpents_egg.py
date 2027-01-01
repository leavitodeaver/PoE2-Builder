"""ITEMS17 row 4 (ITEMS16's design, the manager's OK): Serpent's Egg rolls ONE of five optional spell-level lines; the
search offers one copy per line (plus the plain Egg), each priced as the plain unique. Pure: no PoB."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder.search import unique_line_variants
from builder.search.unique_line_variants import LINE_VARIANTS_10, line_variant_copies

EGG = "Serpent's Egg"
TABLES = Path(__file__).resolve().parent.parent / "data" / "game-27404403" / "tables"
LEVEL = "to Level of all"


@pytest.mark.skipif(not TABLES.exists(), reason="game tables 27404403 not extracted")
def test_the_five_hatched_lines_are_one_game_family():
    """At most one per Egg: the five mods share a family (the game's one-per-family rule)."""
    mods = json.loads((TABLES / "Mods.json").read_text(encoding="utf-8"))
    families = json.loads((TABLES / "ModFamily.json").read_text(encoding="utf-8"))
    hatched = [m for m in mods if m["Id"].startswith("UniqueHatchedSerpentsEgg")]
    assert len(hatched) == 5
    assert {families[f]["Id"] for m in hatched for f in m["Families"]} == {"IncreaseSocketedGemLevel"}
    assert all(m["Stat1Value"] == [1, 2] for m in hatched)  # (the game's range; the copies use the live rolls)
    kinds = {m["Id"].removeprefix("UniqueHatchedSerpentsEggGlobal").removesuffix("GemLevel1") for m in hatched}
    offered = {line.split()[-3] for _, line in LINE_VARIANTS_10[EGG]}
    assert kinds == offered  # (U710: the Fire one is listed since 31 Dec)


def test_the_fire_egg_is_offered_at_its_listed_level():
    assert ("Hatched: Fire Spell levels", "+1 to Level of all Fire Spell Skills") in LINE_VARIANTS_10[EGG]


def test_one_copy_per_line_under_1_0_only(monkeypatch):
    raw = "Serpent's Egg\nGold Amulet\nImplicits: 1\n(12-20)% increased Rarity of Items found\n+(10-20) to all Attributes\n"
    monkeypatch.delenv("POE2_RULES", raising=False)
    copies = line_variant_copies(EGG, raw)
    assert len(copies) == 5 and len({c["version"] for c in copies}) == 5
    for copy in copies:
        assert copy["raw"].startswith(raw) and copy["raw"].endswith("\n")
        assert sum(LEVEL in line for line in copy["raw"].splitlines()) == 1
    assert line_variant_copies("Headhunter", raw) == []
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert line_variant_copies(EGG, raw) == []


def test_the_search_offers_the_plain_egg_and_each_hatched_copy_at_its_price(monkeypatch):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    monkeypatch.delenv("POE2_RULES", raising=False)
    # (a pure run has no price feed: every unique a stand-in 5 divines, so the plain Egg is offered)
    monkeypatch.setattr(Context, "unique_price", lambda self, name: (5.0, "high"))
    ctx = Context(make_payload(BuildRequest(level=95, class_name="Witch", budget={"divines": 100000})))
    eggs = [o for o in ctx.item_options.get("Amulet", []) if o.name == EGG]
    plain = [o for o in eggs if not o.version]
    hatched = [o for o in eggs if o.version.startswith("Hatched")]
    assert plain and len(hatched) == 5, [(o.version, o.price) for o in eggs]
    assert {o.price for o in hatched} == {plain[0].price}
    assert all(o.price_note == unique_line_variants.PRICE_NOTE for o in hatched)
    assert all(sum(LEVEL in line for line in o.raw.splitlines()) == 1 for o in hatched)
    assert not any(LEVEL in line for line in plain[0].raw.splitlines())
