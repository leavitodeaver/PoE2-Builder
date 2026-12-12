"""R10 MODEL16 (AUDIT82 A67-165): a Ballista Bolt main is never charged its placer's Mana a bolt: Ballista Bolt and
Artillery cost nothing in either version (TOTEM_USE_COST_1_0 x0). The fallback only runs on PoB's 0.5 data under 1.0,
for a built-in skill with a 1.0 cost (AUDIT82's repro scratch/audit82/m15/ballista_check.py). Pure."""
from __future__ import annotations

import types

import pytest

from builder.search import assumptions, models


@pytest.mark.parametrize("data05", [True, False])
def test_a_ballista_bolt_main_pays_no_placer_cost_a_bolt(monkeypatch, data05):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(models, "POB_DATA_05", data05)
    monkeypatch.setattr(assumptions.recovery_mod, "totem_own_cost",
                        lambda own, mods, name: {"Mana": (0.0, 0.0, 1.0), "Life": (0.0, 0.0, 1.0)})
    fake = types.SimpleNamespace(mods=[], totem_cut="count", build=types.SimpleNamespace(
        groups=lambda: [{"index": 1, "gems": [{"name": "Artillery Ballista", "support": False}]}]))
    main = types.SimpleNamespace(name="Ballista Bolt", group=1, cooldown=0, cooldown_recovery=1.0)
    spend, _, _ = assumptions.Assumptions.totem_use_spend(fake, main, {"Speed": 2.0}, 3.0, 95.0)
    assert spend.get("Mana", 0.0) == 0.0, spend
