"""R10 MODEL16 (AUDIT83 A80-37): a Shockwave Totem / Dark Effigy main under totem_cut "both" pays its built-in skill's
1.0 cost a use ONCE cut (x0.3 of PoB's 0.5 placer cost: Shockwave Slam 30 of 103), as "count" does; before, the 1.0
placement cut was multiplied in too (x0.09). Ancestral Warrior Totem (no built-in skill; its attacks cost nothing)
keeps its x0 under "both". Pure."""
from __future__ import annotations

import types

import pytest

from builder.search import assumptions, models


def _spend(monkeypatch, name, cut):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(models, "POB_DATA_05", True)
    monkeypatch.setattr(assumptions.recovery_mod, "totem_own_cost",
                        lambda own, mods, n: {"Mana": (100.0, 0.0, 1.0), "Life": (0.0, 0.0, 1.0)})
    fake = types.SimpleNamespace(mods=[], totem_cut=cut, build=types.SimpleNamespace(
        groups=lambda: [{"index": 1, "gems": [{"name": name, "support": False}]}]))
    main = types.SimpleNamespace(name=name, group=1, cooldown=0, cooldown_recovery=1.0)
    spend, _, _ = assumptions.Assumptions.totem_use_spend(fake, main, {"Speed": 1.0}, 2.0, 100.0)
    return spend.get("Mana", 0.0)


@pytest.mark.parametrize("name", ["Shockwave Totem", "Dark Effigy"])
def test_a_built_in_placer_main_is_cut_once_under_both(monkeypatch, name):
    # 1 use a second a totem x 2 totems x (100 x 0.3) a use
    assert _spend(monkeypatch, name, "both") == pytest.approx(2 * 100.0 * 0.3)
    assert _spend(monkeypatch, name, "both") == pytest.approx(_spend(monkeypatch, name, "count"))


def test_ancestral_warrior_totem_keeps_no_per_use_cost_under_both(monkeypatch):
    assert _spend(monkeypatch, "Ancestral Warrior Totem", "both") == 0.0
