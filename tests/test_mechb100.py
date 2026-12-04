"""MECHB100: a triggered Remnant source costs no press; a meta-triggered main's feeders lose the player's other presses' time (models.FEED_OTHER_BUSY)."""
from types import SimpleNamespace

from builder.search.assumptions import Assumptions


def test_a_triggered_remnant_source_costs_no_press():
    """(MECHB100, on loan) 37c4038d1c's Living Bomb, triggered by Cast on Elemental Ailment, was charged as 74-85% of
    the player's time in re-plants (POE2T11441 / 11443): a triggered source costs the player no press."""
    class Build:
        ctx = SimpleNamespace(gems={})

        def __init__(self, stats):
            self.stats = stats

        def call(self, method, **kw):
            return self.stats

        def main_group(self):
            return {"index": 1}

        def groups(self):
            return []

    skills = [{"name": "Frost Bomb", "disabled": False, "group": 3, "castTime": 1.0, "cooldownRecovery": 1.0,
               "triggered": True}]
    a = Assumptions(Build({"Speed": 2.0, "HitChance": 100}))
    assert a.remnant_presses(skills, "Transmutation Explosion") == ([], [])
    skills[0]["triggered"] = False
    assert a.remnant_presses(skills, "Transmutation Explosion")[0]
