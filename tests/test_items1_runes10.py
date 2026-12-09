"""R10 ITEMS1: augments in 1.0 (1.0.0 lines 1396, 1398, 1404, 1424)."""
from __future__ import annotations

import pytest

from builder.search import rares


def test_unobtainable_and_legacy(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert rares.unobtainable_10("Legacy of Kingsguard") and rares.unobtainable_10("Greater Vision Rune")
    assert not rares.unobtainable_10("Legacy of Hoghunt") and not rares.unobtainable_10("Greater Desert Rune")
    assert rares.legacy_rune_10("Legacy of Hoghunt") and not rares.legacy_rune_10("Aldur's Legacy")
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not rares.unobtainable_10("Greater Vision Rune") and not rares.legacy_rune_10("Legacy of Hoghunt")


@pytest.fixture(scope="module")
def ctx():
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    try:
        return Context(make_payload(BuildRequest(main_skill="Spark")))
    except FileNotFoundError:
        pytest.skip("no game-data dump")


def test_the_catalog_offers_neither_and_binds_legacy_runes(ctx, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    catalog = rares.RuneCatalog(ctx, {})
    body = next(b for b in ctx.data.bases if b.get("type") == "Body Armour")
    names = catalog.candidates(body, False, priced=False)
    assert "Legacy of Kingsguard" not in names and not any("Vision Rune" in n for n in names)
    assert any(n.startswith("Legacy of ") for n in names)
    assert any(n.startswith("Legacy of ") for n in catalog.socket_bound)
    monkeypatch.setenv("POE2_RULES", "0.5")
    old = rares.RuneCatalog(ctx, {}).candidates(body, False, priced=False)
    assert "Legacy of Kingsguard" in old


def test_a_legacy_rune_never_goes_back_into_its_unique(ctx, monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    catalog = rares.RuneCatalog(ctx, {})
    body = next(b for b in ctx.data.bases if b.get("type") == "Body Armour")
    raw = f"Rarity: Unique\nBristleboar\n{body['name']}\nImplicits: 0"
    names = catalog.candidates(body, True, raw, priced=False)
    other = catalog.candidates(body, True, f"Rarity: Unique\nSomething Else\n{body['name']}\nImplicits: 0", priced=False)
    if "Legacy of Bristleboar" not in other:
        pytest.skip("Legacy of Bristleboar doesn't go into unique body armour here")
    assert "Legacy of Bristleboar" not in names
