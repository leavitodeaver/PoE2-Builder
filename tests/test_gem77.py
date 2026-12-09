"""GEM77 (R10, the 1.0 switch): the gems PoE2 1.0 stops giving (context.GONE_GEMS_10, the 1.0.0 notes' "Can no longer be
obtained" lines) are never offered under the 1.0 rules; under POE2_RULES=0.5 the 0.5 list stands; an imported copy is
still read (any_gems)."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from builder.request.schema import BuildRequest
from builder.search.context import (DELETED_GEMS_10, GONE_GEMS, GONE_GEMS_10, LEAGUE_GEMS, Context, gone_gems,
                                    make_payload)

ROOT = Path(__file__).resolve().parents[1]


def _ctx() -> Context:
    return Context(make_payload(BuildRequest(main_skill="Ice Shot")))


def test_every_1_0_gone_name_is_a_gem_pob_carries_and_a_game_base_item():
    """Each GONE_GEMS_10 name is spelled as PoB's gem list and the game's BaseItemTypes spell it (a misspelt name would
    silently keep the gem offered): the notes' 'Fire Penetration' is 'Fire Penetration I', 'Lighting' is 'Lightning'."""
    pob = {g["name"] for g in json.loads((ROOT / "data/pob-bb52d6b368/gems.json").read_text(encoding="utf-8"))["gems"]}
    rows = json.loads((ROOT / "data/game-26650308/tables/BaseItemTypes.json").read_text(encoding="utf-8"))
    rows = rows if isinstance(rows, list) else rows.get("rows", rows)
    game = {r.get("Name") for r in rows}
    assert len(GONE_GEMS_10) == 49
    assert not set(GONE_GEMS_10) - pob and not set(GONE_GEMS_10) - game
    assert DELETED_GEMS_10 == {"Catharsis", "Volatility"}
    # kept offered on purpose: no line names them gone (Branching Fissures II), the two lines disagree (Rapid Attacks III)
    assert not {"Branching Fissures II", "Rapid Attacks III", "Bounty I", "Pin I", "Rapid Attacks II"} & set(GONE_GEMS_10)


def test_1_0_rules_keep_the_gone_gems_out_of_the_offers(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert set(gone_gems()) == set(GONE_GEMS) | set(GONE_GEMS_10)
    ctx = _ctx()
    for name in ("Volatility", "Catharsis", "Bleed IV", "Fire Penetration I", "Refutation", "Bounty II", "Syzygy"):
        assert name not in ctx.gems and not ctx.allowed_gem(name)
        assert name in ctx.any_gems  # an imported copy is still read
    assert ctx.gem_price("Brutus' Brain") is None  # a lineage support 1.0 stops giving is never bought either
    assert {"Bounty I", "Pin I", "Branching Fissures II", "Rapid Attacks III", "Leylines"} <= set(ctx.gems)


def test_0_5_rules_keep_0_5s_offers(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert gone_gems() is GONE_GEMS
    ctx = _ctx()
    assert {"Volatility", "Bleed IV", "Bounty II", "Refutation"} <= set(ctx.gems)
    assert set(LEAGUE_GEMS) <= set(ctx.gems)
