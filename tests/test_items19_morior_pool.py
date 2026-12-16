"""ITEMS19 (the manager 07:03, other pool uniques): Morior Invictus carries THREE of ten per-socket lines (live trade:
10 of 10 fetched; Spirit is one of the pool, 1,581 of 2,403 listings lack it). PoB fixed Spirit + Life + Mana; the
search now offers it with none and pool_uniques.trial chooses three for the build. Pure: no PoB (a fake gear)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import pool_uniques
from builder.search.context import ItemOption
from builder.search.pool_uniques import MORIOR, POOLS_10, plain_raw, pool, trial

PER_SOCKET = "per Socket filled"


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.delenv("POE2_POOL_UNIQUES", raising=False)


def morior_raw() -> str:
    from builder.data import GameData

    return next(u["raw"] for u in GameData().uniques if u["name"] == MORIOR)


def test_the_plain_offer_keeps_the_current_defences_line_and_no_per_socket_line(rules10, monkeypatch):
    raw = morior_raw()
    lines = plain_raw(MORIOR, raw).splitlines()
    assert not any(PER_SOCKET in line for line in lines)
    assert any("(300-400)% increased Armour, Evasion and Energy Shield" in line for line in lines)
    assert not any("(200-300)%" in line for line in lines)  # (the Pre 0.4.0 defences line)
    assert any(line.startswith("Base Variant:") for line in lines)  # (its Runemastered copy still found)
    monkeypatch.setenv("POE2_POOL_UNIQUES", "0")
    assert plain_raw(MORIOR, raw) == raw
    monkeypatch.setenv("POE2_RULES", "0.5")
    monkeypatch.delenv("POE2_POOL_UNIQUES")
    assert plain_raw(MORIOR, raw) == raw


def test_the_pool_is_the_ten_current_lines_one_each(rules10):
    mods = pool(MORIOR, morior_raw())
    assert [name for name, _ in mods] == list(POOLS_10[MORIOR].only) and POOLS_10[MORIOR].count == 3
    assert all(len(lines) == 1 and PER_SOCKET in lines[0] for _, lines in mods)
    spirit = dict(mods)["Spirit"][0]
    assert "+(10-14) to Spirit per Socket filled" in spirit  # (the current range; Pre 0.2.0's +10 / (6-10) left out)


class FakeGear:
    """Scores the body armour by its per-socket lines: Life 3, Spirit 2, Mana 1, others 0."""

    def __init__(self, options):
        self.ctx = SimpleNamespace(data=SimpleNamespace(uniques=[{"name": MORIOR, "raw": morior_raw()}]))
        self.build = SimpleNamespace(score=50.0)
        self._options, self.lam = options, 0.0

    def options(self, slot):
        return self._options

    def left_for(self, slot):
        return 1000.0

    def adjusted(self, score, option):
        return score

    def deltas(self, slot, raws):
        worth = {"maximum Life per": 3.0, "Spirit per": 2.0, "maximum Mana per": 1.0}
        return [(50.0 + sum(v for line in r.splitlines() for k, v in worth.items() if k in line), {}) for r in raws]


def test_the_trial_picks_the_three_lines_the_build_wants(rules10):
    plain = ItemOption(MORIOR, "Grand Regalia", "Body Armour", None, plain_raw(MORIOR, morior_raw()), True, 7.0,
                       "high", 65)
    held = ItemOption("Some Coat", "Grand Regalia", "Body Armour", None, "Some Coat\nGrand Regalia", True, 1.0, "high", 65)
    out = trial(FakeGear([held, plain]), "Body Armour", held, deadline=float("inf"))
    assert out.name == MORIOR and out.variants == ("Life", "Spirit", "Mana") and out.price == 7.0
    assert out.confidence == "estimate (LOW)" and "UNKNOWN" in out.price_note  # (AUDIT99 A67-374: no "high")
    assert sum(PER_SOCKET in line for line in out.raw.splitlines()) == 3
    assert out.version.startswith(pool_uniques.LABEL)


def test_the_search_offers_morior_without_per_socket_lines(rules10, monkeypatch):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    monkeypatch.setattr(Context, "unique_price", lambda self, name: (5.0, "high"))  # (a pure run has no price feed)
    ctx = Context(make_payload(BuildRequest(level=95, class_name="Warrior", budget={"divines": 100000})))
    moriors = [o for o in ctx.item_options.get("Body Armour", []) if o.name == MORIOR]
    assert moriors and not any(PER_SOCKET in l for o in moriors for l in o.raw.splitlines()), \
        [(o.version, o.base) for o in moriors]


class SocketingGear(FakeGear):
    """Per-socket lines count only on a socketed item (PoB's RunesSocketedIn<slot>); socketed() adds a rune."""

    def socketed(self, slot, option, deadline):
        import dataclasses

        return dataclasses.replace(option, raw=option.raw + "\nRune: Iron Rune", runes=("Iron Rune",),
                                   price=option.price + 1.0)

    def deltas(self, slot, raws):
        scored = FakeGear.deltas(self, slot, raws)
        return [(s if "Rune: Iron Rune" in r else 50.0, x) for (s, x), r in zip(scored, raws)]


def test_the_trial_scores_the_lines_on_the_socketed_item_and_keeps_its_runes(rules10):
    plain = ItemOption(MORIOR, "Grand Regalia", "Body Armour", None, plain_raw(MORIOR, morior_raw()), True, 7.0,
                       "high", 65)
    held = ItemOption("Some Coat", "Grand Regalia", "Body Armour", None, "Some Coat\nGrand Regalia", True, 1.0, "high", 65)
    out = trial(SocketingGear([held, plain]), "Body Armour", held, deadline=float("inf"))
    assert out.variants == ("Life", "Spirit", "Mana") and out.runes == ("Iron Rune",) and out.price == 8.0
