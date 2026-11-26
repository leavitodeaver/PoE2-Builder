"""(SEARCHC7; the manager, 26 Nov 03:50) The gated crafting routes that won their gates are ON by default; "0" turns one
off, and the routes that didn't win stay OFF until set to "1"."""
from __future__ import annotations

import pytest

from builder.search import gear


@pytest.mark.parametrize("switch, enabled", [("POE2_SEARCH_CATALYST", gear.catalyst_enabled),
                                             ("POE2_SEARCH_EXTRA_SOCKETS", gear.extra_sockets_enabled)])
def test_a_gated_winner_is_on_by_default_and_zero_turns_it_off(monkeypatch, switch, enabled):
    monkeypatch.delenv(switch, raising=False)
    assert enabled()
    monkeypatch.setenv(switch, "0")
    assert not enabled()


@pytest.mark.parametrize("switch, enabled", [("POE2_SEARCH_ALDUR", gear.aldur_enabled), ("POE2_SEARCH_SERLE", gear.serle_enabled),
                                             ("POE2_SEARCH_FLUX", gear.flux_enabled),
                                             ("POE2_SEARCH_AUGMENT_EFFECT", gear.augment_effect_enabled),
                                             ("POE2_SEARCH_PERFECT_FLUX", gear.perfect_flux_enabled),
                                             ("POE2_SEARCH_ASTRID", gear.astrid_enabled)])
def test_the_routes_that_did_not_win_stay_off(monkeypatch, switch, enabled):
    monkeypatch.delenv(switch, raising=False)
    assert not enabled()
