"""GEMR27 row 1: Siege of Sands / Siege of Time (1.0): a Sand Mirage's Sand Dash a Stage reached (PoB scores one dash a
use), the use time against the cooldown, PoB's own Sand Dash entry out of Full DPS, and Siege of Time's 100% more only
with the build's Time-Infused Sand line AND its own Wind Blade activations (r10_gemr1.siege_for). Pure."""
from types import SimpleNamespace

import pytest

from builder import rules10
from builder.search import r10_gemr1 as g

H9 = sum(1 / k for k in range(1, 10))


def test_use_time_and_plan():
    assert g.siege_use_time(0, 1.0, 0.81, 1.61) == pytest.approx(2.42)
    assert g.siege_use_time(9, 0.5, 0.81, 1.61) == pytest.approx(H9 + 1.21)
    # (a channel well under the 5 s cooldown: every Stage, a use each cooldown)
    n, hits, cycle = g.siege_plan(9, 0.55, 5.0, 0.5, 0.81, 1.61)
    assert (n, cycle) == (9, 5.0) and hits == pytest.approx(1 + 9 * 0.55)
    # (the row: the cooldown after the release)
    n, hits, cycle = g.siege_plan(9, 0.55, 5.0, 0.5, 0.81, 1.61, from_start=False)
    assert n == 9 and cycle == pytest.approx(5 + H9 + 1.21)
    # (no mirage worth anything: no Stage held; a held count is honoured)
    assert g.siege_plan(9, 0.0, 0.1, 0.5, 0.81, 1.61)[0] == 0
    assert g.siege_plan(9, 0.55, 5.0, 0.5, 0.81, 1.61, held=3)[:2] == (3, pytest.approx(1 + 3 * 0.55))


def test_sand_share():
    assert g.siege_sand_share(0, 5.0, 10.0) == 0.0  # (no Sand line: the only source)
    assert g.siege_sand_share(1, 0.0, 10.0) == 0.0  # (no Wind Blade activated: none = 0, never a flat rate)
    assert g.siege_sand_share(1, 1.5, 10.0) == pytest.approx(0.5)
    assert g.siege_sand_share(1, 5.0, 10.0) == 1.0


class _Build:
    def __init__(self, name, lines=(), acts=None, dash_entry=60.0):
        self.name, self.lines, self.dash_entry = name, list(lines), dash_entry
        if acts is not None:
            self.wind_blades_activated = acts

    def groups(self):
        return [{"index": 1, "skills": [{"id": "SiegeOfSandsPlayer", "name": self.name},
                                        {"id": "CloneSiegeOfSandsDashPlayer", "name": "Sand Dash"}]}]

    def call(self, what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": self.name, "group": 1, "computedCooldown": 5.0 if "Sands" in self.name else 10.0,
                                "levelStats": {g.SIEGE_STAGES_STAT: 9, g.SIEGE_START_STAT: 81, g.SIEGE_END_STAT: 161}},
                               {"name": "Sand Dash", "group": 1}]}
        if what == "stats":
            rate = 0.2 if "Sands" in self.name else 0.1
            return {"AverageDamage": 150.0, "Speed": rate,
                    "SkillDPS": [{"name": self.name, "dps": 150 * rate}, {"name": "Sand Dash", "dps": self.dash_entry}]}
        if what == "useRates":
            assert kw["actives"] == [2]
            return {"rates": [{"speed": 2.0, "totalDPS": 2.0 * 82.0}]}  # (82 a Sand Dash hit: r = 82 / 150)
        if what == "sourceLines":
            return {"lines": [{"text": t} for t in self.lines]}
        raise AssertionError(what)


def _run(monkeypatch, build, forbidden=frozenset()):
    monkeypatch.setattr(rules10, "on", lambda: True)
    return g.siege_for(SimpleNamespace(build=build), SimpleNamespace(name=build.name, group=1), forbidden)


def test_siege_of_sands_mirages(monkeypatch):
    monkeypatch.setattr(g, "SIEGE_COOLDOWN_FROM_START", True)  # (GEMR27's reading, now the row)
    mods, notes = _run(monkeypatch, _Build("Siege of Sands"))
    r = 82 / 150
    assert len(mods) == 1 and mods[0]["name"] == "DPS" and mods[0]["skill"] == "Siege of Sands"
    assert mods[0]["value"] == pytest.approx(100 * 9 * r)
    assert notes[0]["entry_cut"] == {"Sand Dash": 60.0}  # (PoB's entry, as if you used it)
    assert notes[0]["entry"] == g.SIEGE_ENTRY


def test_siege_of_time_sand_needs_line_and_activations(monkeypatch):
    monkeypatch.setattr(g, "SIEGE_COOLDOWN_FROM_START", True)  # (GEMR27's reading, now the row)
    r = 82 / 150
    line = "Gain 1 Time-Infused Sand per Wind Blade you cause to activate, up to a maximum of 30"
    # (no line: x1 on the Sand; no activations: x1)
    for b in (_Build("Siege of Time", acts=5.0), _Build("Siege of Time", lines=[line]),
              _Build("Siege of Time", lines=[line], acts=0.0)):
        mods, _ = _run(monkeypatch, b)
        assert mods[0]["value"] == pytest.approx(100 * 9 * r)
    # (1.5 activated a second over a 10 s cycle: 15 of 30 Sand, half the uses at 100% more)
    mods, notes = _run(monkeypatch, _Build("Siege of Time", lines=[line], acts=1.5))
    assert mods[0]["value"] == pytest.approx(100 * ((1 + 9 * r) * 1.5 - 1))
    assert "50%" in notes[0]["basis"]


def test_gates(monkeypatch):
    assert _run(monkeypatch, _Build("Siege of Sands"), {g.SIEGE_ENTRY}) == ([], [])
    b = _Build("Siege of Sands")
    monkeypatch.setattr(rules10, "on", lambda: True)
    assert g.siege_for(SimpleNamespace(build=b), SimpleNamespace(name="Worldcutter", group=1)) == ([], [])
    assert g.siege_for(SimpleNamespace(build=b), SimpleNamespace(name="Siege of Sands", group=1, triggered=True)) == ([], [])
    monkeypatch.setattr(rules10, "on", lambda: False)
    assert g.siege_for(SimpleNamespace(build=b), SimpleNamespace(name="Siege of Sands", group=1)) == ([], [])


def test_the_headline_cooldown_runs_after_the_release(monkeypatch):
    """GEMR28 row 3 (RESEARCH125 A5; 1.0.0 line 858: the cooldown starts when the effect begins, the dash at the
    release): a use every cooldown + its time, so PoB's 0.2 uses a second fall to 1 / (5 + H9 + 1.21)."""
    assert g.SIEGE_COOLDOWN_FROM_START is False
    mods, notes = _run(monkeypatch, _Build("Siege of Sands"))
    r = 82 / 150
    assert mods[0]["value"] == pytest.approx(100 * 9 * r)
    assert mods[1]["value"] == pytest.approx(100 * (1 / ((5 + H9 + 1.21) * 0.2) - 1), abs=1e-3)
    assert "after the release" in notes[0]["basis"]
