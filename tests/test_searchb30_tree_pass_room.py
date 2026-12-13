"""SEARCHB30 (AUDIT89 A67-192 / A67-194): an undone finalize tree pass spends its points in parts only inside finalize's
room, and the closer quick fill after an undo is weighed and put back when it lowers the weighed score. Pure."""
from types import SimpleNamespace

from builder.search import inner


class B:
    def __init__(self, score=-68.57, points=114):
        self.score, self.points = score, points

    def snapshot(self):
        return (self.score, self.points)

    def restore(self, snap):
        self.score, self.points = snap


def test_the_halves_stop_at_the_rooms_end(monkeypatch):
    monkeypatch.setattr(inner, "TREE_PASS_GUARD", True)
    seen = []
    monkeypatch.setattr(inner, "tree_pass_halves", lambda search, deadline: seen.append(deadline) or "")
    monkeypatch.setattr(inner.clock, "now", lambda: 100.0)
    build = B()
    tree = SimpleNamespace(reclaim_rows=[], points_left=lambda: build.points)

    def grow(deadline):
        build.points, build.score = 0, -60.0
        return True

    def weigh():
        if build.points == 0:
            build.score = -1000066.0

    tree.grow = grow
    s = SimpleNamespace(build=build, tree=tree, weigh_uptimes=weigh, step=lambda phase, fn, *a: bool(fn(*a)))
    inner.tree_pass_round(s, 5.0, [], label="unspent points", room_end=104.0)
    assert seen == [104.0] and s.tree_pass_undone  # (was max(deadline, now + 20 s) = 120)
    seen.clear()
    s.build = build = B()
    inner.tree_pass_round(s, 5.0, [], label="unspent points")
    assert seen == [100.0 + inner.TREE_PASS_HALF_SECONDS]  # (no room given: as before)


def _quick(after_weigh, spent=10):
    build = B(score=-50.0, points=20)

    def fill(end, rank):
        build.points -= spent
        build.score = -40.0  # (its own, unweighed reading rose)
        return spent

    tree = SimpleNamespace(points_left=lambda: build.points, quick_fill=fill, quick_cut=False)
    s = SimpleNamespace(build=build, tree=tree, step=lambda phase, fn, *a: fn(*a),
                        weigh_uptimes=lambda: setattr(build, "score", after_weigh if build.points < 20 else -50.0))
    return s


def test_the_closer_quick_fill_after_an_undo_is_put_back_when_it_weighs_lower(monkeypatch):
    monkeypatch.setattr(inner, "TREE_PASS_GUARD", True)
    s, trace = _quick(-1000066.0), []
    assert inner.guarded_quick_fill(s, 1e9, trace) is None
    assert s.build.points == 20 and s.build.score == -50.0 and s.points_stop == "no gain"
    assert "UNDONE" in trace[-1][0]
    s, trace = _quick(-45.0), []
    assert inner.guarded_quick_fill(s, 1e9, trace) == 10 and s.build.points == 10 and s.build.score == -45.0
