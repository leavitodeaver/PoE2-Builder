"""MECHC83 (SEARCHD7's two OVERCOUNTS): Walking Calamity's meteors at an uptime of 0 score 0 (not PoB's always-on); a
Glory main skill at 0 uses scores 0 (PoB's ailment residue of a never-used skill cut). Pure."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models
from builder.search.models import Skill

SETS = [{"label": "Small Meteor", "TotalDPS": 125.0, "AverageDamage": 100.0},
        {"label": "Large Meteor", "TotalDPS": 375.0, "AverageDamage": 300.0}]


def test_walking_calamity_never_up_drops_its_meteors():
    meteors = Skill("Meteors", 1, attack=True, triggered=True, stat_set="Large Meteor")
    mods, notes = models.meteor_rate_model(meteors, SETS, 0.0, "0.000 uses a second x its 10 s; no Rage at maximum")
    assert mods[0]["name"] == "DPS" and mods[0]["value"] == -100 and mods[0]["hit_cut"] == 0
    assert "never up" in notes[0]["label"] and "models.glory_start" in notes[0]["basis"]
    # unknown uptime (None: not a Glory buff) keeps PoB's always-on; a positive one scales
    assert models.meteor_rate_model(meteors, SETS, None)[0][0]["value"] > -100
    assert models.meteor_rate_model(meteors, SETS, 0.2, "x")[0][0]["value"] > -100


def test_glory_main_at_zero_uses_scores_zero():
    stub = SimpleNamespace(glory_rate=lambda skills, main, as_main=False: (0.0, "no Glory source"))
    mods, note = assumptions.Assumptions.glory_main(stub, [], "Hammer of the Gods")
    more = [m for m in mods if m.get("name") == "DPS"]
    assert more and more[0]["value"] == -100 and note["value"] == 0 and "0 uses" in note["basis"]
    stub = SimpleNamespace(glory_rate=lambda skills, main, as_main=False: (0.4, "some"))
    mods, note = assumptions.Assumptions.glory_main(stub, [], "Hammer of the Gods")
    assert not [m for m in mods if m.get("name") == "DPS"] and note["value"] == pytest.approx(0.4)
