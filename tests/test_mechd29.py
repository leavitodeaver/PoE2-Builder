"""MECHD29 (9 Dec): RESEARCH102's answers R102-18..23 applied."""
import pytest

from builder.search import models
from builder.search.models import Skill


def test_electrocuting_arrows_rod_adds_its_1_0_default_extra_lightning_for_the_time_it_is_attached(monkeypatch):
    """R102-18 (MEDIUM): a Rod attaches to an Electrocuted boss and stays to its next Electrocution (the model's reading,
    now tagged); 1.0.0 line 888: hits on a Rod target gain 20% of Damage as extra Lightning by default, counted for the
    Rod's share of the fight under the 1.0 rules, absent under 0.5's."""
    ea = Skill("Electrocuting Arrow", attack=True, cast_time=0.8)
    other = Skill("Lightning Arrow", attack=True)
    stats = {"Speed": 2.0, "HitChance": 100, "ElectrocuteBuildupAvg": 50}
    share, _ = models.rod_share(ea, stats, other)
    assert 0 < share < 1
    monkeypatch.setenv("POE2_RULES", "1.0")
    mods, notes = models.rod_model([ea, other], stats, other)
    gain = [m for m in mods if m["name"] == "DamageGainAsLightning"]
    assert len(gain) == 1 and gain[0]["type"] == "BASE" and gain[0]["value"] == pytest.approx(20 * share, abs=1e-3)
    assert "R102-18" in notes[0]["basis"] and "line 888" in notes[0]["basis"]
    none = {"Speed": 2.0, "HitChance": 100, "ElectrocuteBuildupAvg": 0}  # never Electrocuted: the Rod stays, all 20%
    mods, _ = models.rod_model([ea], none, ea)
    assert [(m["name"], m["value"]) for m in mods] == [("DamageGainAsLightning", 20)]
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert not [m for m in models.rod_model([ea, other], stats, other)[0] if m["name"] == "DamageGainAsLightning"]


def test_charged_marks_ground_lasts_its_6_s_times_the_groups_skill_effect_duration():
    """R102-19 (MEDIUM-HIGH): Charged Mark's 6 s is base_skill_effect_duration, so the Mark group's DurationMod lengthens
    it (Conditions.charged_mark's 4th value; shocked_ground reads it, with the flat 6 s as a row); a 3-value entry keeps 6 s."""
    from types import SimpleNamespace
    from builder.search.conditions import Conditions, shocked_ground

    def call(what, **_):
        if what == "useRates":
            return {"rates": [{"durationMod": 1.5}]}
        return {"skills": [{"name": "Voltaic Mark", "group": 2, "castTime": 0.5, "cooldown": 1.0}]}
    c = Conditions.__new__(Conditions)
    c.build = SimpleNamespace(groups=lambda: [{"index": 2, "gems": [{"name": "Voltaic Mark", "level": 20},
                                                                    {"name": "Charged Mark", "level": 1}]}], call=call)
    rate, how, radius, seconds = c.charged_mark({"Speed": 1.0, "HitChance": 100, "ElectrocuteBuildupAvg": 50})
    assert seconds == pytest.approx(9.0) and rate > 0
    up, how = shocked_ground({"Speed": 1, "_sg_charged_mark": (0.05, "one per 20 s", 1.4, 9.0)}, [])
    flat, _ = shocked_ground({"Speed": 1, "_sg_charged_mark": (0.05, "one per 20 s", 1.4)}, [])
    assert up > flat > 0  # (both after the boss walks out of it: the standing-still rows are 45% / 30%)
    assert "standing still in it 45%" in how and "R102-19" in how and "flat 6 s: 30%" in how
    assert "R102-19" not in shocked_ground({"Speed": 1, "_sg_charged_mark": (0.05, "x", 1.4)}, [])[1]


def test_cadence_on_a_channelled_skill_keeps_0_with_r102_20s_three_low_rows():
    """R102-20 (LOW): a Sustained skill gains Cadence stacks over time, at a period no data gives (asked of THE USER):
    the headline stays 0, the rows 4 stacks (32%), 5 (40%) and 0 are written."""
    name = next(n for n, t in models._skill_types().items() if "Sustained" in t)
    share, why, _ = models.cadence_share(Skill(name, attack=True), {"Speed": 2.0})
    assert share == 0.0 and "R102-20" in why
    assert "32% more" in why and "40% more" in why and "0% more" in why and "THE USER" in why
