"""MECHB117: one place per skill (AUDIT64 A64-12 / A64-14): a SIDE Thunderstorm / Solar Orb keeps master's stay cut
(MECH143's linger_stay), so placed_skills cuts only their MAIN; Tornado / Thrashing Vines stay cut on a side group. Pure."""
from types import SimpleNamespace

from builder.search import assumptions, models


class _Build:
    """A stub: one side group in Full DPS holding `name`; records which groups placed_skills asks PoB about."""

    def __init__(self, name):
        self.asked = []
        self.objective = SimpleNamespace(full=True, entry_scales={})
        self.boss_held = None
        self.ctx = None
        self._groups = [{"index": 1, "enabled": True, "fullDPS": True, "skills": [{"name": name}]}]

    def main_group(self):
        return {"index": 9}

    def groups(self):
        return self._groups

    def call(self, what, **kw):
        self.asked.append(what)
        if what == "useRates":
            return {"rates": [{"duration": 8.0, "useRate": 0.125}]}
        if what == "activeSkills":  # (gem-10 GEMR3 growing_storm_stats asks it; TRAIN185: no Growing Storm here)
            return {"skills": []}
        return {"sets": [{"AreaOfEffectRadius": 25}]}


def test_a_side_thunderstorm_or_solar_orb_is_left_to_masters_cut(monkeypatch):
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    assert models.PLACED_MAIN_ONLY == {"Thunderstorm", "Solar Orb"}
    for name in ("Thunderstorm", "Solar Orb"):
        build = _Build(name)
        mods, notes = assumptions.placed_skills(build, None, {})
        assert (mods, notes, build.asked, build.objective.entry_scales) == ([], [], [], {})


def test_a_side_tornado_is_still_cut_here(monkeypatch):
    monkeypatch.setattr(models, "press_choices", lambda build: {})
    monkeypatch.setattr(assumptions.conditions_mod, "skill_use_rate", lambda row, choices: (0.125, "its press", None))
    build = _Build("Tornado")
    mods, notes = assumptions.placed_skills(build, None, {})
    # (MISSING6: its damage is all over time, which sits in Full DPS' pooled entry: its own group's line, no entry scale)
    (cut,) = mods
    assert build.asked and notes and -100 < cut["scale"] < 0 and cut["line"] == "1% more Damage over Time"
    assert (cut["skill"], cut["group"], build.objective.entry_scales) == ("Tornado", 1, {})


def test_a_main_thunderstorm_is_still_cut_here():
    factor, notes = models.placed_skill_model("Thunderstorm", 0.5, 12.0, 2.3, {"_boss": None}, "PoB's Speed", main=True)
    assert 0 < factor < 1 and "the main skill" in notes[0]["label"]


def test_echoing_cry_shows_a_row_for_a_warcry_centred_on_you_at_the_fight_distance():
    import math

    import pytest

    from builder.search import bosses
    from builder.search.models import Skill
    boss = {"_boss": bosses.DEFAULT}
    cry = Skill("Seismic Cry", group=2)
    args = ([cry], {2: ["Echoing Cry"]}, {"Seismic Cry"}, None, boss, {"Seismic Cry": 3.0})
    base_mods, base_notes = models.warcry_echo_model(*args)
    mods, notes = models.warcry_echo_model(*args, (6.0, "a test distance"))
    assert mods[0]["scale"] == pytest.approx(base_mods[0]["scale"])  # (a row: the headline unchanged)
    want = sum(bosses.still_there(boss, max(3.0 * math.sqrt(1 + k) - 6.0, 0.0), 1.3 * k)[0]
               if 3.0 * math.sqrt(1 + k) - 6.0 + bosses.hit_radius(boss)[0] > 0 else 0.0 for k in (1, 2))
    assert f"{want:.2f} land" in notes[0]["basis"] and "centred on YOU at the build's 6 m" in notes[0]["basis"]
    # at 6 m the first Echo (3 m x sqrt 2 = 4.24 m) falls short of a boss whose edge is closer than 1.76 m: fewer land
    assert want < sum(bosses.still_there(boss, 3.0 * math.sqrt(1 + k), 1.3 * k)[0] for k in (1, 2))
