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


def test_after_an_undone_pass_the_points_are_spent_in_parts_that_weigh_no_worse(monkeypatch):
    """A fake where spending past 40 of the 114 points zeroes the weighed build: the whole pass is undone, then half
    (57) fails, a quarter of what's left (28) is kept, and so on within the tries."""
    monkeypatch.setattr(inner, "TREE_PASS_GUARD", True)
    build = B()
    tree = SimpleNamespace(reclaim_rows=[])
    tree.points_left = lambda: build.points

    def grow(deadline):
        left = tree.points_left()  # (reads the reserve the halves set)
        if left <= 0:
            return False
        build.points -= left
        build.score += 0.1 * left
        return True

    tree.grow = grow

    def weigh():
        if 114 - build.points > 40:
            build.score = -1000066.0

    s = SimpleNamespace(build=build, tree=tree, weigh_uptimes=weigh, step=lambda phase, fn, *a: bool(fn(*a)))
    trace = []
    inner.tree_pass_round(s, 60.0, trace, label="unspent points")
    spent = 114 - build.points
    assert 0 < spent <= 40 and build.score > -68.57 and "spent in parts" in trace[0][0]
    assert tree.points_left() == build.points  # (the reserve gone again)


def test_halves_cut_by_time_say_time(monkeypatch):
    """SEARCHB30 (AUDIT89 A67-193): an undone pass whose halves end for time, points still left, says "time"."""
    monkeypatch.setattr(inner, "TREE_PASS_GUARD", True)
    monkeypatch.setattr(inner, "tree_pass_halves", lambda search, deadline: "")
    now = iter([0.0, 0.0, 0.0, 0.0, 0.0] + [10_000.0] * 50)
    monkeypatch.setattr(inner.clock, "now", lambda: next(now))
    s, _ = _search(-60.0, -1000066.0)
    inner.tree_pass_round(s, 60.0, [], label="unspent points")
    assert s.build.points == 114 and s.points_stop == "time"
