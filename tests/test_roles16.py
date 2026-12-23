"""ROLES16 (THE USER 19 Dec, on SEARCHB37's "every legal support lowers the score: each adds Mana cost"): the role
ranking is a pure read. Its what-if batch's real trials end on a different settle route (Search.settle) from the
commit's resolve a pick is read with; left in place, the sweep compared every settled pick against that other reading
(POE2T34859: a no-change commit read -0.5499, the figure every side pick was refused at)."""
from types import SimpleNamespace

from builder.search import gems as gems_mod, roles
from tests.test_roles1 import StandIn, group


class Settling(StandIn):
    """A StandIn whose what-if batch moves the build's score and its assumptions, as Build.gem_deltas' closing settle
    does, with a snapshot / restore and the conditions / assumptions put_incumbent puts back."""

    def __init__(self, deltas=None):
        super().__init__(deltas=deltas)
        self.conditions = SimpleNamespace(box=1.0)
        self.assumptions = SimpleNamespace(floors=0.80)
        build = self.build
        build.snapshot = lambda: {"score": build.score}
        build.restore = lambda snap: setattr(build, "score", snap["score"])
        plain = build.gem_deltas

        def moving(cases):
            out = plain(cases)
            build.score += 0.55  # (the batch's closing settle: the floors read 0.55 better)
            self.assumptions.floors = 0.79
            self.conditions.box = 0.5
            return out

        build.gem_deltas = moving


def test_the_ranking_leaves_the_build_as_it_found_it():
    g = Settling(deltas={"Brutality": 2.0, "Shield Wall": 0.5})
    order = g.role_ranked(group(1, "Sandblast", full=True), roles.DAMAGE, 2, ["Heightened Curse", "Shield Wall",
                                                                               "Brutality"])
    assert order[:2] == ["Brutality", "Shield Wall"]  # (the ranking itself unchanged)
    assert g.build.score == 10.0
    assert g.assumptions.floors == 0.80 and g.conditions.box == 1.0


def test_the_switch_off_keeps_the_old_behaviour(monkeypatch):
    monkeypatch.setattr(gems_mod, "ROLE_RANK_RESTORE", False)
    g = Settling(deltas={"Brutality": 2.0})
    g.role_ranked(group(1, "Sandblast", full=True), roles.DAMAGE, 2, ["Brutality"])
    assert abs(g.build.score - 10.55) < 1e-9


def test_a_stand_in_with_no_snapshot_ranks_as_before():
    g = StandIn(deltas={"Brutality": 2.0})
    assert g.role_ranked(group(1, "Sandblast", full=True), roles.DAMAGE, 2, ["Shield Wall", "Brutality"])[0] == "Brutality"
