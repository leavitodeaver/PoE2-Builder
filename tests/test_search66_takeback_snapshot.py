"""SEARCH66: steps that keep only gains ended gate tasks NEGATIVE where a losing commit was taken back by hand after a
settle ran in between (scratch/SEARCH66/negscan.py over 109 gates: jewels 15 tasks -40.2 ln, persistent 26 tasks -7.4 ln).
POE2_SEARCH_SNAPSHOT_TAKEBACK (ON by default) makes those take-backs restore a snapshot (state.takeback_snapshot)."""
from types import SimpleNamespace

from builder.search import state
from builder.search.jewels import Jewels


class _DriftBuild:
    """Each settle after the first reads `drift` lower; snapshot / restore are exact."""

    def __init__(self, with_state: bool = True) -> None:
        self.equipped = {"Ring 1": "old"}
        self.offset = 0.0
        self.value = {"old": 5.0, "new": 4.0}
        self.score = 5.0
        self.snapshot_state = (lambda: None, lambda s: None) if with_state else None
        self.restored = 0

    def settle(self) -> None:
        self.offset += 1.0
        self.score = self.value[self.equipped["Ring 1"]] - self.offset

    def equip(self, slot, item) -> None:
        self.equipped[slot] = item

    def item_deltas(self, cases):
        return [(9.0, {}) for _ in cases]  # (the what-if overcounts the new jewel)

    def worse(self, before):
        return self.score < before - 1e-9

    def snapshot(self):
        return (dict(self.equipped), self.offset, self.score)

    def restore(self, snap):
        self.restored += 1
        self.equipped, self.offset, self.score = dict(snap[0]), snap[1], snap[2]


def _jewels(build):
    jewels = Jewels.__new__(Jewels)
    jewels.build = build
    jewels.gear = SimpleNamespace(left_for=lambda slot: 1e9, adjusted=lambda score, option: score, settle=build.settle)
    return jewels


class _Rare(str):
    price = 0.0
    raw = "new"


def _rare():
    return _Rare("new")


def test_a_losing_item_socket_jewel_gives_the_build_back_exactly(monkeypatch):
    monkeypatch.delenv(state.TAKEBACK_SWITCH, raising=False)
    build = _DriftBuild()
    build.value["new"] = 4.0
    rare = _rare()
    build.value[rare] = 4.0
    assert not _jewels(build).put_item_jewel("Ring 1", rare)
    assert build.equipped["Ring 1"] == "old" and build.score == 5.0 and build.restored == 1


def test_the_switch_off_keeps_the_old_take_back(monkeypatch):
    monkeypatch.setenv(state.TAKEBACK_SWITCH, "0")
    build = _DriftBuild()
    rare = _rare()
    build.value[rare] = 4.0
    assert not _jewels(build).put_item_jewel("Ring 1", rare)
    assert build.equipped["Ring 1"] == "old" and build.restored == 0
    assert build.score == 3.0  # (two settles: the trial's and the take-back's, each 1 lower)


def test_a_build_without_the_search_state_keeps_the_old_take_back(monkeypatch):
    monkeypatch.delenv(state.TAKEBACK_SWITCH, raising=False)
    build = _DriftBuild(with_state=False)
    assert state.takeback_snapshot(build) is None
    assert state.takeback_snapshot(SimpleNamespace()) is None


def test_the_switch_is_on_by_default(monkeypatch):
    monkeypatch.delenv(state.TAKEBACK_SWITCH, raising=False)
    assert state.snapshot_takebacks()
    assert state.takeback_snapshot(_DriftBuild()) is not None
    monkeypatch.setenv(state.TAKEBACK_SWITCH, "0")
    assert not state.snapshot_takebacks()
    assert state.takeback_snapshot(_DriftBuild()) is None


class _GroupBuild:
    """Groups by label; each resolve after the first reads 1 lower (a settle that keeps moving)."""

    def __init__(self) -> None:
        self.groups_ = {}
        self.offset = 0.0
        self.score = 5.0
        self.snapshot_state = (lambda: None, lambda s: None)
        self.restored = 0

    def resolve(self) -> None:
        self.offset += 1.0
        self.score = 5.0 + 2.0 * len(self.groups_) - self.offset

    def set_group(self, gems, label=None, **kw):
        index = len(self.groups_) + 10
        self.groups_[index] = gems
        return {"index": index}

    def remove_group(self, index):
        self.groups_.pop(index)

    def snapshot(self):
        return (dict(self.groups_), self.offset, self.score)

    def restore(self, snap):
        self.restored += 1
        self.groups_, self.offset, self.score = dict(snap[0]), snap[1], snap[2]


def _gems(build):
    from builder.search.gems import Gems

    gems = Gems.__new__(Gems)
    gems.build, gems.resolve = build, build.resolve
    gems.persistent_gem = lambda name: [{"name": name}]
    return gems


def test_a_group_trial_ends_where_the_build_was(monkeypatch):
    monkeypatch.delenv(state.TAKEBACK_SWITCH, raising=False)
    build = _GroupBuild()
    score = _gems(build).trial_new_group("Herald of Ice")
    assert score == 6.0  # (5 + 2 for the group - 1 for the trial's settle)
    assert build.groups_ == {} and build.score == 5.0 and build.restored == 1


def test_a_group_trial_with_the_switch_off_drifts_as_before(monkeypatch):
    monkeypatch.setenv(state.TAKEBACK_SWITCH, "0")
    build = _GroupBuild()
    _gems(build).trial_new_group("Herald of Ice")
    assert build.groups_ == {} and build.score == 3.0 and build.restored == 0
