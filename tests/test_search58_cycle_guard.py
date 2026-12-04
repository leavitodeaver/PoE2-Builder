"""SEARCH58 (the manager's ruling 3 Dec ~08:40; 68b6d904a1's two-state cycle, POE2T10289): the rest loops keep the LOWER of
two alternating model states and say so in a play note. Pure: a stand-in whose every apply flips the build."""
from types import SimpleNamespace

from builder.search import inner


def flipping(start_high: bool):
    states = [{"D": 100.0, "SkillDPS": [{"name": "Meteors", "dps": 7.7}]},
              {"D": 25_000.0, "SkillDPS": [{"name": "Meteors", "dps": 10_000.0}]}]
    at = {"i": 1 if start_high else 0}
    build = SimpleNamespace(stats=dict(states[at["i"]]), objective=SimpleNamespace(dps=lambda stats: stats["D"]))

    def apply():
        at["i"] = 1 - at["i"]
        build.stats = dict(states[at["i"]])
        return True
    return SimpleNamespace(build=build, assumptions=SimpleNamespace(apply=apply), play_notes={})


def test_a_two_state_cycle_rests_on_the_lower_state(monkeypatch):
    monkeypatch.setattr(inner, "CYCLE_GUARD", True)
    for start_high in (True, False):
        search = flipping(start_high)
        assert inner._models_at_rest(search) == 100.0
        note = search.play_notes["settle_cycle"]
        assert "100 DPS kept" in note["value"] and "Meteors" in note["basis"] and search.settle_cycles == 1


def test_apply_to_rest_too_and_the_switch_off_keeps_the_old_loop(monkeypatch):
    monkeypatch.setattr(inner, "CYCLE_GUARD", True)
    monkeypatch.setattr(inner, "WITHOUT_REST", True)
    search = flipping(False)
    inner._apply_to_rest(search)
    assert search.build.stats["D"] == 100.0 and "settle_cycle" in search.play_notes
    monkeypatch.setattr(inner, "CYCLE_GUARD", False)
    search = flipping(False)
    inner._models_at_rest(search)  # (4 passes from the low state: ends on it, unflagged, as before)
    assert search.play_notes == {}


def test_a_settling_build_is_not_a_cycle():
    assert not inner.alternating([100.0, 90.0, 89.99])  # (converging, not coming back)
    assert inner.alternating([100.0, 25_000.0, 100.05])
    assert not inner.alternating([100.0, 100.05, 100.0])  # (inside the rest line: at rest)
