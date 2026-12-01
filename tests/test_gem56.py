"""GEM56: the GEM readers of the boss walking away (Moonbeam's beam, Accelerated Growth's explosion, a gas cloud,
Firestorm's storm) pass the build's hold of the boss (bosses.HELD_INPUT, MECHD10's Build.boss_held), so a boss the
build Freezes / Electrocutes / Stuns / Pins walks out less (MECHD10's routed items)."""
import inspect
from types import SimpleNamespace

import pytest

from builder.search import assumptions, bosses, models


def test_a_held_boss_stays_in_each_readers_area():
    for radius, seconds in ((models.MOONBEAM_RADIUS, models.MOONBEAM_DELAY), (models.AG_BLAST_RADIUS, models.AG_DELAY),
                            (models.CLOUD_STAY_RADIUS, 6.0)):
        bare = {"_boss": bosses.DEFAULT}
        held = {**bare, bosses.HELD_INPUT: (0.5, "Frozen half the fight")}
        assert bosses.still_there(held, radius, seconds)[0] > bosses.still_there(bare, radius, seconds)[0]
        assert bosses.stay_share(held, radius, seconds)[0] > bosses.stay_share(bare, radius, seconds)[0]
        whole = {**bare, bosses.HELD_INPUT: (1.0, "never moves")}
        assert bosses.still_there(whole, radius, seconds)[0] == pytest.approx(1.0)
        none = {**bare, bosses.HELD_INPUT: None}  # (no resolver pass yet: the bare boss, as before)
        assert bosses.still_there(none, radius, seconds)[0] == bosses.still_there(bare, radius, seconds)[0]


def test_each_reader_hands_in_the_builds_hold():
    for fn in (assumptions.moonbeam, assumptions.accelerated_growth, assumptions.Assumptions.cloud_stay):
        src = inspect.getsource(fn)
        assert 'bosses.HELD_INPUT: getattr(build, "boss_held", None)' in src, fn.__name__
    src = inspect.getsource(assumptions.Assumptions.models)
    assert 'models.firestorm_infusion_model(' in src
    call = src.split('models.firestorm_infusion_model(', 1)[1].split('storm_notes = storm_notes', 1)[0]
    assert 'bosses.HELD_INPUT: getattr(build, "boss_held", None)' in call


def _cloud_self(held):
    calls = []

    def call(name, **kw):
        calls.append(name)
        return {"sets": [{"label": "Poison Cloud", "AreaOfEffectRadius": 15}]}
    build = SimpleNamespace(ctx=SimpleNamespace(request=SimpleNamespace(boss=None)), call=call)
    if held is not None:
        build.boss_held = held
    return SimpleNamespace(build=build, skill_spot=lambda index, name: (1, 1))


def test_cloud_stay_reads_the_hold():
    bare = assumptions.Assumptions.cloud_stay(_cloud_self(None), 1, models.GAS_ARROW, 6.0, 3.0, 0.0)
    half = assumptions.Assumptions.cloud_stay(_cloud_self((0.5, "Frozen half the fight")), 1, models.GAS_ARROW, 6.0,
                                              3.0, 0.0)
    assert bare is not None and half is not None
    assert half[0] > bare[0] and half[1] > bare[1]
    assert half[4] == pytest.approx(bare[4] * 0.5, rel=1e-6)  # (the moves out a second, x (1 - held))
    held = assumptions.Assumptions.cloud_stay(_cloud_self((1.0, "never moves")), 1, models.GAS_ARROW, 6.0, 3.0, 0.0)
    assert held is None  # (a boss that never moves: the cloud's whole life, as cloud_stay's None says)

