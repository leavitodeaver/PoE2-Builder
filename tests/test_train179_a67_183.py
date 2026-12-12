"""TRAIN179 (AUDIT86 A67-183, at the merge of finalize-1 onto model10): FINALIZE7's 'Named main skill can be used'
check (inner.main_cost_cut) reads model10's shared Assumptions.held_cost_cut, so a totem main held at 0 totems up
fails it as a cap held at x0 does, and a main-name mismatch is said loudly instead of passing silently. Pure."""
from types import SimpleNamespace

import pytest

from builder.search import inner, models
from builder.search import run as run_module
from builder.search.assumptions import MANA_CAP_TAG, Assumptions


def _search(mods, of=(None, None), held=None):
    return SimpleNamespace(assumptions=SimpleNamespace(mods=mods),
                           build=SimpleNamespace(main_cost_cut_of=of, main_cost_cut=held))


def test_a_totem_main_at_zero_totems_reads_zero_and_fails_the_check(monkeypatch):
    monkeypatch.setattr(run_module, "MAIN_UNPAID", True)
    mods = [models.line("1% more Damage", -100.0, skill="Shockwave Totem", tag=models.TOTEM_COUNT_TAG)]
    search = _search(mods, ("Shockwave Totem", 1), 0.0)
    cut = inner.main_cost_cut(search, "Shockwave Totem")
    assert cut == 0.0 == Assumptions.held_cost_cut(mods, "Shockwave Totem")
    row, note = run_module.named_main_unpaid("Shockwave Totem", {"dps": 100.0, "main_cost_cut": cut})
    assert row is not None and row["ok"] is False and note.startswith("WARNING")


def test_the_cap_line_reads_as_the_shared_reading():
    mods = [{"kind": "Raw", "name": "DPS", "type": "MORE", "value": -40.0, "skill": "Spark", "tag": MANA_CAP_TAG}]
    search = _search(mods, ("Spark", 1), 0.6)
    assert inner.main_cost_cut(search, "Spark") == pytest.approx(Assumptions.held_cost_cut(mods, "Spark")) \
        == pytest.approx(0.6)
    assert inner.main_cost_cut(_search([]), "Comet") is None  # (no cap and no totem line: not capped)
    assert not hasattr(search, "main_cost_cut_mismatch")


def test_a_main_name_mismatch_is_said_and_reads_the_builds_cut(capsys):
    search = _search([], ("Arc", 1), 0.0)  # (the cut published for Arc; the named main reads another name)
    assert inner.main_cost_cut(search, "Arc of Lightning") == 0.0
    assert "Arc" in search.main_cost_cut_mismatch and "Arc of Lightning" in search.main_cost_cut_mismatch
    assert "WARNING main_cost_cut" in capsys.readouterr().out
