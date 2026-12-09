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


TURMOIL = ["Gain 1 Volatility on inflicting an Elemental Ailment", "Take no Damage from Volatility"]
FOUR = {"Speed": 4.0, "HitChance": 100.0, "IgniteChancePerHit": 100.0, "Life": 3000}


def test_1_0_rules_remove_the_volatility_buff_with_a_labelled_row(monkeypatch):
    """1.0.0 line 555: "The Volatility buff is no longer obtainable. All sources of it have been removed": an imported
    build still carrying Inner Turmoil, a Volatility-on-Crit / on-Kill line or the support gets a labelled +0 row (no
    Volatile Power, no explosion), never a silent drop; a build with no source gets nothing."""
    from builder.search import models

    monkeypatch.delenv("POE2_RULES", raising=False)
    mods, notes = models.volatility_model(TURMOIL + ["Gain 1% of Damage as Extra Chaos Damage"], FOUR)
    assert mods == [] and len(notes) == 1 and notes[0]["value"] == "+0"
    assert "removed in 1.0" in notes[0]["label"] and "Inner Turmoil" not in notes[0]["basis"]
    assert "Gain 1 Volatility on inflicting an Elemental Ailment" in notes[0]["basis"]
    mods, notes = models.volatility_model([], FOUR, support_crit=100.0)
    assert mods == [] and "the Volatility support" in notes[0]["basis"]
    mods, notes = models.volatility_model(["40% chance to gain Volatility on Kill"], FOUR, kills=(1.0, 1.0, "test"))
    assert mods == [] and notes[0]["value"] == "+0"
    assert models.volatility_model(["Gain 1% of Damage as Extra Chaos Damage"], FOUR) == ([], [])


def test_0_5_rules_keep_the_volatility_cycle(monkeypatch):
    from builder.search import models

    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.volatility_gone_10(TURMOIL) is None
    mods, notes = models.volatility_model(TURMOIL + ["Gain 1% of Damage as Extra Chaos Damage"], FOUR)
    assert notes and all("removed in 1.0" not in n["label"] for n in notes)


def test_1_0_combo_falloff_is_6_seconds_for_every_combo_skill(monkeypatch):
    """1.0.0 line 572: "Combo falloff now always occurs after 6 seconds, rather than being set individually by Skill and
    Support gems": Tempest Bell / Mantra drop from 8 s (an OVERCOUNT before), Combo Finisher rises from 4 s, and a Combo
    skill 0.5 knew no delay for gets the check too; "lose Combo N% slower" still lengthens it (UNVERIFIED, kept)."""
    from builder.search import models
    from builder.search.usage import combo_base_delay, combo_decayed, combo_delay

    monkeypatch.delenv("POE2_RULES", raising=False)
    assert models.COMBO_FALLOFF_10 == 6.0
    for name in ("Tempest Bell", "Mantra of Destruction", "Combo Finisher I", "Combo Finisher II", "Some Other Skill"):
        assert combo_base_delay(name) == 6.0 and combo_delay(name) == 6.0
    assert combo_delay("Tempest Bell", 20) == 7.5
    # a Strike every 7 s: kept Tempest Bell's Combo under 0.5 (8 s), loses it under 1.0
    assert combo_decayed("Tempest Bell", 4, 1 / 7) and not combo_decayed("Tempest Bell", 4, 1 / 5.5)
    # a Strike every 5 s: lost Combo Finisher's under 0.5 (4 s), keeps it under 1.0
    assert not combo_decayed("Combo Finisher II", 5, 0.2)
    assert combo_decayed("Some Other Skill", 4, 0.1)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert combo_base_delay("Tempest Bell") == 8.0 and combo_base_delay("Some Other Skill") is None
    assert not combo_decayed("Tempest Bell", 4, 1 / 7) and combo_decayed("Combo Finisher II", 5, 0.2)
