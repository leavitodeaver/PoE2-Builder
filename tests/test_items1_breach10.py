"""R10 ITEMS1: Essence of the Breach's +20% Maximum Quality line is Fractured in 1.0 (1.0.0 line 1395). Pure: the
engine's scores are stubbed (higher quality scores higher), so only the route's rules and price are read."""
from __future__ import annotations

import re

import pytest

from builder import clock
from builder.search.context import ItemOption, normal_item
from builder.search.gear import Gear
from builder.search.rares import Affix, rare_price


@pytest.fixture(scope="module")
def ctx():
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    try:
        return Context(make_payload(BuildRequest(main_skill="Spark")))
    except FileNotFoundError:
        pytest.skip("no game-data dump")


def stub_gear(ctx):
    gear = object.__new__(Gear)
    gear.ctx, gear.lam = ctx, 0.0
    ctx.payload["catalyst_prices"] = {"Esh's Catalyst": 0.03}
    ctx.payload["breach_quality_prices"] = {"Essence of the Breach": 0.9941}
    ctx.influence_prices = {"Orb of Annulment": 0.2913}
    gear._catalyst_tags = {"LightningDamage1": ("elemental", "lightning", "damage")}
    gear.deltas = lambda slot, texts: [(float(re.search(r"CatalystQuality: (\d+)", t).group(1)), None) for t in texts]
    return gear


LIGHT = Affix("LightningDamage1", "LightningDamagePercentage", "Prefix", 1, ("30% increased Lightning Damage",))
PREFIXES = [LIGHT] + [Affix(f"P{k}", f"pg{k}", "Prefix", 1, (f"+{k} to maximum Life",)) for k in (1, 2)]


def trial(ctx, chosen):
    gear = stub_gear(ctx)
    base = ctx.bases_by_name["Breach Ring"]
    option = ItemOption(base["name"], base["name"], "Ring", None, normal_item(base), False, 0.0, "found", 1)
    return gear.catalyst_trial("Ring 1", base, option, 1, chosen, 0.0, 1e6, clock.now() + 300)


def test_10_the_essence_line_stays_fractured_no_annulment_bought(ctx, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    out = trial(ctx, [LIGHT])
    # (Breach Ring 40 + the Essence's 20 = 60, held at 1.0's 50% quality cap: 1.0.0 line 1556)
    assert out is not None and "CatalystQuality: 50" in out.raw
    assert out.price == pytest.approx(rare_price("Ring 1", [LIGHT]) + 50 * 0.03 + 0.9941)
    assert "Fractured prefix" in out.craft_route[0] and "Annulment" not in " ".join(out.craft_route)


def test_10_a_full_prefix_side_leaves_no_room_for_it(ctx, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    out = trial(ctx, PREFIXES)
    assert out is not None and "CatalystQuality: 40" in out.raw


def test_05_annuls_the_line_away(ctx, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    out = trial(ctx, PREFIXES)
    assert out is not None and "CatalystQuality: 60" in out.raw
    assert out.price == pytest.approx(rare_price("Ring 1", PREFIXES) + 60 * 0.03 + 0.9941 + 3 * 0.2913)


def test_10_purity_trials_are_off_their_free_supports_fixed(monkeypatch):
    """1.0.0 line 1752: supports' extra Spirit counts in a Purity skill; the Shrine Sceptre trial is off in 1.0."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    gear = object.__new__(Gear)
    gear.build, gear.slots = None, {"Weapon 2": None}
    assert gear.purity_trials(clock.now() + 60) is False and gear.purity_rows == []
