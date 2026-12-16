"""ITEMS19 row 3: Grip of Kulemak is offered bare (implicit + its two live downsides) and pool_uniques.trial gives it the
four pool lines the build wants (live rings carry four of the 92 PassageUnique mods). Pure: no PoB (a fake gear)."""
from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.search import pool_uniques
from builder.search.context import ItemOption
from builder.search.pool_uniques import GRIP, pick, plain_raw, pool, trial

TABLES = Path(__file__).resolve().parent.parent / "data" / "game-27404403" / "tables"
DOWNSIDES = ("(20-30)% reduced Presence Area of Effect", "(20-30)% reduced Light Radius")


@pytest.fixture
def rules10(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.delenv("POE2_POOL_UNIQUES", raising=False)


def grip_raw() -> str:
    from builder.data import GameData

    return next(u["raw"] for u in GameData().uniques if u["name"] == GRIP)


def test_the_1_0_text_carries_the_downsides_and_the_whole_pool(rules10):
    raw = grip_raw()
    assert all(line in raw.splitlines() for line in DOWNSIDES)
    mods = pool(GRIP, raw)
    names = {name for name, _ in mods}
    assert "Amanamu Abyssal Wasting Infinite Duration" in names  # (1,795 live Grips carry it)
    assert "Amanamu Reduced Movement Penalty" not in names  # (0.4.0 line 619; 0 live)
    assert len(mods) == 91


@pytest.mark.skipif(not TABLES.exists(), reason="game tables 27404403 not extracted")
def test_the_pool_is_the_games_passage_mods(rules10):
    mods = json.loads((TABLES / "Mods.json").read_text(encoding="utf-8"))
    passage = [m["Id"] for m in mods if m["Id"].startswith("PassageUnique")]
    assert len(passage) == 92 == len(pool(GRIP, grip_raw())) + len(pool_uniques.POOLS_10[GRIP].excluded)


def test_the_plain_offer_is_bare_under_1_0_only(rules10, monkeypatch):
    raw = grip_raw()
    bare = plain_raw(GRIP, raw)
    lines = bare.splitlines()
    assert "Inflict Abyssal Wasting on Hit" in lines and all(line in lines for line in DOWNSIDES)
    assert not any(line.startswith(("Variant:", "Selected", "{variant:")) for line in lines)
    assert not any("double Power" in line or "Infinite Duration" in line for line in lines)
    assert plain_raw("Byrnabas", raw) == raw
    monkeypatch.setenv("POE2_POOL_UNIQUES", "0")
    assert plain_raw(GRIP, raw) == raw
    monkeypatch.setenv("POE2_RULES", "0.5")
    monkeypatch.delenv("POE2_POOL_UNIQUES")
    assert plain_raw(GRIP, raw) == raw


def test_pick_takes_the_best_four_that_gain_and_never_one_wording_twice():
    gains = [(5.0, "A", ("Gain Arcane Surge when a Minion Dies",)),
             (6.0, "Hybrid", ("Gain Arcane Surge when a Minion Dies", "You and Allies in your Presence have (11-16)% increased Cast Speed")),
             (4.0, "B", ("(30-40)% increased Evasion Rating",)), (3.0, "C", ("+1 to Maximum Frenzy Charges",)),
             (2.0, "D", ("(5-10)% increased maximum Life",)), (1.0, "E", ("(4-6)% increased Dexterity",)),
             (0.0, "F", ("(10-14)% increased Skill Effect Duration",))]
    assert [n for n, _ in pick(gains, 4)] == ["Hybrid", "B", "C", "D"]
    assert [n for n, _ in pick([g for g in gains if g[0] <= 1.0], 4)] == ["E"]  # (no gain, no line)


class FakeGear:
    """Scores a ring by the pool lines it holds: +3 per "Critical" line, +1 per "Evasion" line."""

    def __init__(self, options, score=100.0, lam=0.0):
        self.ctx = SimpleNamespace(data=SimpleNamespace(uniques=[{"name": GRIP, "raw": grip_raw()}]))
        self.build = SimpleNamespace(score=score)
        self._options, self.lam, self.calls = options, lam, []

    def options(self, slot):
        return self._options

    def left_for(self, slot):
        return 1000.0

    def adjusted(self, score, option):
        return score - self.lam * ((option.price or 0.0) if option else 0.0)

    def deltas(self, slot, raws):
        self.calls.append(len(raws))
        return [(100.0 + sum(3.0 * ("Critical" in l) + 1.0 * ("Evasion" in l) for l in r.splitlines()), {}) for r in raws]


def option(name, raw, price=1.0):
    return ItemOption(name, "Abyssal Signet", "Ring", None, raw, True, price, "high", 0)


def test_the_trial_gives_the_ring_the_lines_the_build_wants(rules10):
    plain = option(GRIP, plain_raw(GRIP, grip_raw()))
    held = option("Some Ring", "Some Ring\nRuby Ring\n+10% to Fire Resistance")
    gear = FakeGear([held, plain])
    out = trial(gear, "Ring 1", held, deadline=float("inf"))
    assert out is not held and out.name == GRIP and out.version.startswith(pool_uniques.LABEL)
    assert len(out.variants) == 4 and out.price == plain.price and out.confidence == "estimate (LOW)"
    assert "UNKNOWN for this roll" in out.price_note
    assert sum("Critical" in line for line in out.raw.splitlines()) >= 3  # the crit lines first
    assert gear.calls == [2 + 91, 1]  # one batch for the pool, one for the copy
    # not repeated until the score moves
    assert trial(gear, "Ring 1", held, deadline=float("inf")) is held and gear.calls == [93, 1]


def test_the_trial_keeps_the_slots_item_when_it_is_better_or_nothing_gains(rules10, monkeypatch):
    plain = option(GRIP, plain_raw(GRIP, grip_raw()))
    strong = option("Strong Ring", "Strong Ring\nRuby Ring\n" + "\n".join(["Critical"] * 20))
    assert trial(FakeGear([strong, plain]), "Ring 1", strong, deadline=float("inf")) is strong
    monkeypatch.setattr(FakeGear, "deltas", lambda self, slot, raws: [(100.0, {}) for _ in raws])
    held = option("Some Ring", "Some Ring\nRuby Ring")
    assert trial(FakeGear([held, plain]), "Ring 1", held, deadline=float("inf")) is held
    monkeypatch.setenv("POE2_POOL_UNIQUES", "0")
    assert trial(FakeGear([held, plain]), "Ring 1", held, deadline=float("inf")) is held


def test_the_search_offers_the_bare_grip(rules10, monkeypatch):
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    monkeypatch.setattr(Context, "unique_price", lambda self, name: (5.0, "high"))  # (a pure run has no price feed)
    ctx = Context(make_payload(BuildRequest(level=95, class_name="Witch", budget={"divines": 100000})))
    grips = [o for o in ctx.item_options.get("Ring", []) if o.name == GRIP]
    assert len(grips) == 1
    lines = grips[0].raw.splitlines()
    assert all(line in lines for line in DOWNSIDES) and not any(l.startswith("{variant:") for l in lines)


def test_a_recorded_trade_price_for_the_roll_is_used_else_it_is_marked_unknown(rules10):
    """(AUDIT98 A67-364) the chosen roll is priced on its own recorded trade price, else labelled estimate (LOW)."""
    import time

    from builder.data import unique_versions
    from builder.search.pool_uniques import rolled_price

    import dataclasses

    held = dataclasses.replace(option(GRIP, "Grip of Kulemak\nAbyssal Signet", price=3.0),  # (1.0 of it: socketed runes)
                               variants=("A", "B", "C", "D"))
    ctx = SimpleNamespace(ssf=False, unique_versions={unique_versions.key(GRIP, ("D", "C", "B", "A")): {
        "name": GRIP, "variants": ["A", "B", "C", "D"], "priced_at": time.time(), "listed": 3, "price": 40.0}})
    priced = rolled_price(ctx, held, 2.0)
    assert priced.price == 41.0 and priced.confidence.startswith("trade, this version (3 listed")
    unknown = rolled_price(SimpleNamespace(ssf=False, unique_versions={}), held, 2.0)
    assert unknown.price == 3.0 and unknown.confidence == "estimate (LOW)" and "A, B, C, D" in unknown.price_note
    assert rolled_price(SimpleNamespace(ssf=True), held, 2.0) is held
