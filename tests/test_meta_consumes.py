"""A skill that a trigger gem casts ends the ailment it Consumes (conditions.side_consumes, META_CONSUMES)."""
import pytest

from builder.search import conditions


class Build:
    """Spark beside Cast on Critical with Snap: the bridge rates the group by its trigger gem, which hits nothing."""
    ctx = None

    def __init__(self, fired: dict | None, row: str = "Cast on Critical", speed: float = 0.0):
        self.triggered_now, self.row = fired, {"index": 2, "name": row, "speed": speed}

    def call(self, what: str, **_):
        gems = [{"name": "Cast on Critical", "support": False}, {"name": "Snap", "support": False}]
        return {"groups": {"mainSocketGroup": 1, "groups": [{"index": 1, "gems": [{"name": "Spark"}]}, {"index": 2, "gems": gems}]},
                "activeSkills": {"skills": [{"name": "Snap", "group": 2, "triggered": True, "consumes": {"Shock": True}}]},
                "useRates": {"rates": [self.row]}}[what]


@pytest.fixture(autouse=True)
def texts(monkeypatch):
    monkeypatch.setattr(conditions, "gem_of", lambda ctx, name, *_: {"description": "Consume the elemental energy from a Frozen, Shocked or Ignited enemy"}
                        if name == "Snap" else {})


def test_a_snap_that_a_trigger_gem_casts_ends_the_shock_at_its_trigger_rate(monkeypatch):
    got = conditions.side_consumes(Build({("Snap", 2): 0.25}), "Spark", caps={})["Shock"]
    assert got[0] == pytest.approx(0.25) and "trigger gem's rate" in got[1]
    assert conditions.side_consumes(Build({("Snap", None): 0.3}), "Spark", caps={})["Shock"][0] == pytest.approx(0.3)
    stats = {"_side_consumes": {"Shock": got}}  # (Shocked again 0.33 times a second)
    assert conditions.side_consumed(0.95, stats, "Shock", 3.34, 0.0988) == pytest.approx(0.95 / (1 + 0.95 * 0.25 * (1 + 1 / 0.33)), rel=0.01)
    monkeypatch.setattr(conditions, "META_CONSUMES", False)
    assert conditions.side_consumes(Build({("Snap", 2): 0.25}), "Spark", caps={}) == {}, "as before"


def test_a_trigger_that_no_model_rates_ends_nothing_and_a_row_of_its_own_counts_as_before():
    assert conditions.side_consumes(Build({}), "Spark", caps={}) == conditions.side_consumes(Build(None), "Spark", caps={}) == {}
    assert conditions.side_consumes(Build({("Snap", 2): 9.0}, "Snap", 0.5), "Spark", caps={})["Shock"][:2] == (0.5, "Snap (0.50 uses/s, PoB's trigger rate)")
