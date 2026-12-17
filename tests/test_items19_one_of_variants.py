"""ITEMS19 (the manager 07:03 pool sweep): uniques rolling ONE of a few variants (Cursecarver's curse, Rite of Passage's
Spirit, The Vertex, Darkness Enthroned's slot) are offered once per variant, not only at PoB's default. Pure: no PoB."""
from __future__ import annotations

import pytest

from builder.search import pool_uniques
from builder.search.pool_uniques import ONE_OF_10, one_of_copies
from builder.search.radius import compact, variants_of


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.delenv("POE2_POOL_UNIQUES", raising=False)


def raw_of(name: str) -> str:
    from builder.data import GameData

    return next(u["raw"] for u in GameData().uniques if u["name"] == name)


@pytest.mark.parametrize("name", sorted(ONE_OF_10))
def test_each_other_variant_is_one_copy_with_its_own_line(rules10, name):
    raw = raw_of(name)
    variants = variants_of(raw)
    copies = one_of_copies(name, raw)
    assert len(copies) == len(ONE_OF_10[name]) - 1  # (PoB's own choice is the plain offer)
    default = variants.names[variants.selected[0] - 1]
    assert default in ONE_OF_10[name] and not any(c["version"].endswith(": " + default) for c in copies)
    texts = set()
    for copy in copies:
        chosen = variants_of(copy["raw"]).selected
        assert len(chosen) == 1 and variants.names[chosen[0] - 1] == copy["version"].split(": ", 1)[1]
        texts.add(compact(copy["raw"], chosen))
    assert len(texts) == len(copies)  # every copy reads differently


def test_cursecarver_copies_raise_one_curse_each(rules10):
    raw = raw_of("Cursecarver")
    for copy in one_of_copies("Cursecarver", raw):
        curse = copy["version"].split(": ", 1)[1]
        lines = compact(copy["raw"], variants_of(copy["raw"]).selected).splitlines()
        assert [l for l in lines if "+4 to Level of" in l] == [f"+4 to Level of {curse} Skills"]


def test_none_under_0_5_or_switched_off(rules10, monkeypatch):
    raw = raw_of("Cursecarver")
    monkeypatch.setenv("POE2_POOL_UNIQUES", "0")
    assert one_of_copies("Cursecarver", raw) == []
    monkeypatch.setenv("POE2_RULES", "0.5")
    monkeypatch.delenv("POE2_POOL_UNIQUES")
    assert one_of_copies("Cursecarver", raw) == [] and one_of_copies("Headhunter", raw) == []


def test_the_search_offers_every_cursecarver(rules10, monkeypatch):
    from functools import cached_property

    from builder import preview
    from builder.data import GameData
    from builder.data.rules import set_preview
    from builder.pob import data10
    from builder.request.schema import BuildRequest
    from builder.search import context
    from builder.search.context import Context, make_payload
    from builder.search.items10 import base_10

    class OneWand(GameData):
        """(ITEMS23; TRAIN185A: the whole Context took 10+ min under load) the game data with Cursecarver and its base
        only: preview_data's ledger pass over every base and unique was the cost; item_options' path is the same."""

        @cached_property
        def uniques(self) -> list[dict]:
            return [u for u in GameData.uniques.func(self) if u["name"] == "Cursecarver"]

        @cached_property
        def bases(self) -> list[dict]:
            wand = {u["base"] for u in self.uniques}
            return [base_10(b, data10.active()) for b in self._part("bases")["bases"] if b["name"] in wand]

    def one_wand(request):
        set_preview(preview.on(request))  # (as preview_data does; its add_* hooks add no Cursecarver)
        return OneWand()

    monkeypatch.setattr(context, "preview_data", one_wand)
    monkeypatch.setattr(Context, "unique_price", lambda self, name: (5.0, "high"))  # (a pure run has no price feed)
    ctx = Context(make_payload(BuildRequest(level=95, class_name="Witch", budget={"divines": 100000})))
    wands = [o for o in ctx.item_options.get("Wand", []) if o.name == "Cursecarver"]
    assert len(wands) == 5 and len({o.raw for o in wands}) == 5 and {o.price for o in wands} == {5.0}
    assert sum(1 for o in wands if o.version.startswith(pool_uniques.ONE_OF_LABEL)) == 4
    copies = [o for o in wands if o.version.startswith(pool_uniques.ONE_OF_LABEL)]  # (AUDIT99 A67-375)
    assert all(o.confidence == "estimate (LOW)" and "UNKNOWN" in o.price_note and len(o.variants) == 1 for o in copies)


def test_one_of_price_uses_a_recorded_price_and_holds_back_an_unseen_variant():
    """(AUDIT99 A67-375) a copy's own trade price when recorded; else the feed's price labelled LOW / UNKNOWN; an unseen
    variant (Darkness Enthroned's Helmet) only with a listing; SSF as it is."""
    import time
    from types import SimpleNamespace

    from builder.data import unique_versions
    from builder.search.context import ItemOption

    held = ItemOption("Darkness Enthroned", "Fine Belt", "Belt", None, "Darkness Enthroned\nFine Belt", True, 2.0,
                      "high", 65, version="Variant: Helmet", variants=("Helmet",))
    empty = SimpleNamespace(ssf=False, unique_versions={})
    assert pool_uniques.one_of_price(empty, held, unseen=True) is None
    unknown = pool_uniques.one_of_price(empty, held)
    assert unknown.price == 2.0 and unknown.confidence == "estimate (LOW)" and "Helmet" in unknown.price_note
    listed = SimpleNamespace(ssf=False, unique_versions={unique_versions.key("Darkness Enthroned", ("Helmet",)): {
        "name": "Darkness Enthroned", "variants": ["Helmet"], "priced_at": time.time(), "listed": 2, "price": 9.0}})
    priced = pool_uniques.one_of_price(listed, held, unseen=True)
    assert priced.price == 9.0 and priced.confidence.startswith("trade, this version (2 listed")
    assert pool_uniques.one_of_price(SimpleNamespace(ssf=True), held, unseen=True) is held
