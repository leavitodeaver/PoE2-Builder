"""MECHR39 (an OVERCOUNT, ROLES6 POE2T32901): PoB's own 1.0 "Living Bolt" entries leave Full DPS wherever our Living
Lightning model read the group, also when it scores 0 (a trigger that never fires); per group, never Brinerot's."""
import pytest

from builder.search import assumptions, models
from tests.test_pbexport7_discharge_overlay import EntryBuild, _g


@pytest.fixture
def overlay(monkeypatch):
    monkeypatch.setattr(models, "POB_DATA_05", False)


def _build():
    groups = [_g(1, ("Lightning Warp", "Living Lightning", "Living Bolt", "Living Bolt")), _g(2, ("Living Bolt",))]
    entries = [{"name": "Living Bolt", "dps": 0.503, "count": 1}, {"name": "Living Bolt", "dps": 0.047, "count": 1},
               {"name": "Living Bolt", "dps": 400.0, "count": 1}]
    return EntryBuild(groups, {(1, 3): 0.503, (1, 4): 0.047, (2, 1): 400.0}, entries)


def test_zero_scoring_model_still_cuts_its_groups_bolts(overlay):
    note = {"label": "Living Lightning (1.0)", "value": "0.0 DPS", "full_dps": {models.LIVING_LIGHTNING: 0.0}}
    cut = assumptions.living_bolt_cuts(_build(), [note])
    assert cut == {"Living Bolt": pytest.approx(0.55)}  # (group 1's two bolts; Brinerot's group 2 kept)


def test_no_model_no_cut(overlay):
    assert assumptions.living_bolt_cuts(_build(), []) == {}


def test_resolve_no_longer_gates_the_cut_on_a_positive_score():
    import inspect
    src = inspect.getsource(assumptions)
    assert "if lightning > 0:  # (PBEXPORT7" not in src
    assert "self.cut_entries(living_bolt_cuts(build, lightning_notes))" in src
