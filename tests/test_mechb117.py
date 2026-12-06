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
    assert build.asked and notes and 0 < build.objective.entry_scales["Tornado"] < 1


def test_a_main_thunderstorm_is_still_cut_here():
    factor, notes = models.placed_skill_model("Thunderstorm", 0.5, 12.0, 2.3, {"_boss": None}, "PoB's Speed", main=True)
    assert 0 < factor < 1 and "the main skill" in notes[0]["label"]
