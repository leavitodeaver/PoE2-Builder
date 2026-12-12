"""(SEARCHB29, inner.TREE_PASS_GUARD's note; POE2T21029 delivered 0 DPS) finalize's tree pass puts the build back when its
weighed score ends below where it started. Pure."""
from types import SimpleNamespace

from builder.search import inner


class B:
    def __init__(self):
        self.score, self.points = -68.57, 114

    def snapshot(self):
        return (self.score, self.points)

    def restore(self, snap):
        self.score, self.points = snap


def _search(after_grow, after_weigh):
    build = B()
    tree = SimpleNamespace(reclaim_rows=[], points_left=lambda: build.points)

    def grow(deadline):  # (a gain on its own reading the first time, nothing left after)
        gained = build.points > 0
        build.points, build.score = 0, (after_grow if gained else build.score)
        return gained

    tree.grow = grow
    weighs = []

    def weigh():
        weighs.append(build.score)
        if build.points == 0:
            build.score = after_weigh

    s = SimpleNamespace(build=build, tree=tree, weigh_uptimes=weigh, step=lambda phase, fn, *a: bool(fn(*a)))
    return s, weighs


def test_a_pass_that_ends_lower_is_undone(monkeypatch):
    monkeypatch.setattr(inner, "TREE_PASS_GUARD", True)
    s, _ = _search(-60.0, -1000066.0)  # (grow's own reading rose; the weigh after it read no damage)
    trace = []
    assert inner.tree_pass_round(s, 60.0, trace, label="unspent points") is False
    assert s.build.score == -68.57 and s.build.points == 114 and s.points_stop == "no gain"
    assert "UNDONE" in trace[0][0] and trace[0][1] == -68.57


def test_a_gaining_pass_is_kept_and_the_switch_off_keeps_the_loss(monkeypatch):
    monkeypatch.setattr(inner, "TREE_PASS_GUARD", True)
    s, _ = _search(-60.0, -50.0)
    assert inner.tree_pass_round(s, 60.0, []) is True and s.build.points == 0
    monkeypatch.setattr(inner, "TREE_PASS_GUARD", False)
    s, _ = _search(-60.0, -1000066.0)
    inner.tree_pass_round(s, 60.0, [])
    assert s.build.score == -1000066.0
