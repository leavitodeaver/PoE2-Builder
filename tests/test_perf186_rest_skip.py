"""(PERF186 row 2) builder/search/rest_skip.py: the rest loop skips only an apply proven to repeat a quiet one. Pure."""

import importlib
import types

import pytest

from builder.search import inner, rest_skip


class FakeEngine:
    def __init__(self) -> None:
        self.epoch = 0

    def write_epoch(self):
        return self.epoch


class FakeBuild:
    def __init__(self) -> None:
        self.engine = FakeEngine()
        self.stats = {"FullDPS": 100.0}
        self._model_texts = (1, ["a line"])
        self.commits = 1
        self.objective = types.SimpleNamespace(dps=lambda stats: stats["FullDPS"])


_BOOK: dict = {}  # id(fake) -> [runs, script]: the fake's own bookkeeping, kept off the object the fingerprint reads


class FakeAssumptions:
    """apply() runs `script`'s next step (a function of self), returns its result; counts the runs."""

    def __init__(self, script) -> None:
        self.build = FakeBuild()
        self.mods = [{"name": "X", "value": 1}]
        self.minion_cache = (("key", 1), {})
        _BOOK[id(self)] = [0, list(script)]

    @property
    def runs(self) -> int:
        return _BOOK[id(self)][0]

    @property
    def script(self):
        return _BOOK[id(self)][1]

    @script.setter
    def script(self, value) -> None:
        _BOOK[id(self)][1] = list(value)

    def apply(self) -> bool:
        book = _BOOK[id(self)]
        book[0] += 1
        step = book[1].pop(0) if book[1] else (lambda a: False)
        return bool(step(self))


def quiet(a):
    return False


def test_a_quiet_apply_certifies_the_next_as_a_repeat():
    a = FakeAssumptions([quiet])
    assert rest_skip.apply(a) is False
    assert rest_skip.repeat_is_noop(a) and rest_skip.repeat_is_noop(a)  # (still true with nothing between)


def test_an_apply_that_returned_true_certifies_nothing():
    a = FakeAssumptions([lambda a: True])
    assert rest_skip.apply(a) is True
    assert not rest_skip.repeat_is_noop(a)


def test_a_changed_model_value_certifies_nothing():
    def moves(a):
        a.mods[0]["value"] = 2  # (in place: the fingerprint reads values, not identities)
        return False
    a = FakeAssumptions([moves])
    rest_skip.apply(a)
    assert not rest_skip.repeat_is_noop(a)


def test_a_new_attribute_certifies_nothing():
    def adds(a):
        a.build.side_rows = []
        return False
    a = FakeAssumptions([adds])
    rest_skip.apply(a)
    assert not rest_skip.repeat_is_noop(a)


def test_a_dict_reordered_certifies_nothing():
    a = FakeAssumptions([])
    a.build.rates = {"x": 1, "y": 2}

    def reorders(a):
        a.build.rates = {"y": 2, "x": 1}
        return False
    a.script = [reorders]
    rest_skip.apply(a)
    assert not rest_skip.repeat_is_noop(a)


def test_a_keyed_cache_may_change_its_key_but_not_its_value():
    def rekeys(a):
        a.build._model_texts = (2, ["a line"])
        a.minion_cache = (("key", 2), {})
        return False
    a = FakeAssumptions([rekeys])
    rest_skip.apply(a)
    assert rest_skip.repeat_is_noop(a)

    def revalues(a):
        a.build._model_texts = (3, ["another line"])
        return False
    b = FakeAssumptions([revalues])
    rest_skip.apply(b)
    assert not rest_skip.repeat_is_noop(b)


def test_a_pob_write_during_or_after_the_apply_voids_it():
    def writes(a):
        a.build.engine.epoch += 1
        return False
    a = FakeAssumptions([writes])
    rest_skip.apply(a)
    assert not rest_skip.repeat_is_noop(a)
    b = FakeAssumptions([quiet])
    rest_skip.apply(b)
    b.build.engine.epoch += 1  # (a write after it: PoB may answer otherwise)
    assert not rest_skip.repeat_is_noop(b)


def test_a_state_change_after_the_apply_voids_it():
    a = FakeAssumptions([quiet])
    rest_skip.apply(a)
    a.build.stats = {"FullDPS": 101.0}
    assert not rest_skip.repeat_is_noop(a)


def test_a_value_the_fingerprint_cant_read_certifies_nothing():
    a = FakeAssumptions([quiet])
    a.build.thing = bytearray(b"mutable, and nothing the fingerprint walks")
    rest_skip.apply(a)
    assert not rest_skip.repeat_is_noop(a)


def test_an_engine_without_the_epoch_certifies_nothing():
    a = FakeAssumptions([quiet])
    a.build.engine = object()  # (the replay stand-in of the tests, POE2_READ_CACHE=0: no write_epoch)
    rest_skip.apply(a)
    assert not rest_skip.repeat_is_noop(a)


def test_the_switch_turns_it_off(monkeypatch):
    monkeypatch.setattr(rest_skip, "ENABLED", False)
    a = FakeAssumptions([quiet])
    rest_skip.apply(a)
    assert not rest_skip.repeat_is_noop(a) and a.runs == 1


def _search(script):
    a = FakeAssumptions(script)
    return types.SimpleNamespace(assumptions=a, build=a.build)


@pytest.mark.parametrize("enabled", [False, True])
def test_the_rest_loop_ends_in_the_same_state_with_one_apply_less(monkeypatch, enabled):
    """A quiet state: _apply_to_rest's apply then _rest_passes' first apply (returns False: the loop stops). With the
    skip on, that second apply is not run; the state is the same either way."""
    monkeypatch.setattr(rest_skip, "ENABLED", enabled)
    monkeypatch.setattr(inner, "WITHOUT_REST", True)
    search = _search([quiet, quiet, quiet])
    inner._apply_to_rest(search)
    assert search.assumptions.runs == (1 if enabled else 2)
    assert search.build.stats == {"FullDPS": 100.0}


def test_the_rest_loop_runs_every_apply_that_moves(monkeypatch):
    monkeypatch.setattr(rest_skip, "ENABLED", True)
    monkeypatch.setattr(inner, "WITHOUT_REST", True)

    def moves(a):
        a.build.stats = {"FullDPS": a.build.stats["FullDPS"] * 2}
        return True
    search = _search([moves, moves, quiet, quiet])
    inner._apply_to_rest(search)
    # moves, moves (DPS still moving), quiet (returns False: stop). The quiet one ends the loop by itself.
    assert search.assumptions.runs == 3 and search.build.stats == {"FullDPS": 400.0}


def test_the_switch_is_read_from_the_environment(monkeypatch):
    monkeypatch.setenv("POE2_SEARCH_REST_SKIP", "0")
    try:
        assert importlib.reload(rest_skip).ENABLED is False
    finally:
        monkeypatch.delenv("POE2_SEARCH_REST_SKIP")
        importlib.reload(rest_skip)
    assert rest_skip.ENABLED is True


def test_a_mappingproxy_is_read_as_its_dict():
    import types as _types

    from builder.search import rest_skip

    a = rest_skip._digest(_types.MappingProxyType({"a": 1}))
    assert a == rest_skip._digest(_types.MappingProxyType({"a": 1}))
    assert a != rest_skip._digest(_types.MappingProxyType({"a": 2}))


def test_a_stand_in_assumptions_with_no_build_applies_plainly():
    """(PERF187, A67-456) test_play_guide's / test_press_round's stand-in assumptions carry no `build`: a plain apply, no
    certificate, no crash."""
    from types import SimpleNamespace

    from builder.search import rest_skip

    calls = []
    stand_in = SimpleNamespace(apply=lambda: calls.append(1) or False)
    assert rest_skip.apply(stand_in) is False and calls == [1]
    assert rest_skip.repeat_is_noop(stand_in) is False


@pytest.mark.parametrize("name", ["box_shares", "box_stats"])
def test_a_changed_box_share_is_no_repeat(name):
    """(MECHR66; TRAIN191A's find) build.box_shares / box_stats are functions: what they answer counts, not their name."""
    told = {"conditionCritRecently": 0.4}

    def moves(a):
        told["conditionCritRecently"] = 0.6
        return False
    a = FakeAssumptions([quiet, moves, quiet])
    setattr(a.build, name, lambda: types.MappingProxyType(told))
    rest_skip.apply(a)
    assert rest_skip.repeat_is_noop(a)  # (the same shares: still a repeat, so the skip keeps its speed)
    told["conditionCritRecently"] = 0.5  # (moved between two passes)
    assert not rest_skip.repeat_is_noop(a)
    rest_skip.apply(a)  # (moved during the pass)
    assert not rest_skip.repeat_is_noop(a)
    rest_skip.apply(a)
    assert rest_skip.repeat_is_noop(a)
