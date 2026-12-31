"""(U362) Skills that only hurt a target that is nearly dead count for that part of the fight, not at every use."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import bosses, models, near_death, packs


class Build:
    """Groups of one skill each: {name: (casts a second, Projectiles, triggered at this rate or None, its Mana)}."""

    def __init__(self, main, chosen=None, kills=0.0, **skills):
        self.sets = {name.replace("_", " "): row for name, row in skills.items()}
        self.objective = SimpleNamespace(ctx=None, **{models.PRESS_CHOICES: dict(chosen or {})})
        self.triggered_now = {(name, i): row[2] for i, (name, row) in enumerate(self.sets.items(), 1) if row[2] is not None}
        self.main, self.boss_stats = main, {"AddKillsPerSecond": kills}

    def groups(self):
        return [{"index": i, "skills": [{"name": name}]} for i, name in enumerate(self.sets, 1)]

    def call(self, what, indices, actives):
        assert what == "useRates" and actives == [1]
        name = list(self.sets)[indices[0] - 1]
        speed, shots, _, *cost = self.sets[name]
        return {"rates": [{"name": name, "speed": speed, "projectileCount": shots, "manaCost": cost[0] if cost else 0}]}

    def skills(self):
        return [{"name": n, "group": i, "triggered": self.sets[n][2] is not None} for i, n in enumerate(self.sets, 1)]

    def model(self):
        return near_death.model(self, self.skills(), self.main)


@pytest.fixture(autouse=True)
def boss(monkeypatch):
    monkeypatch.setattr(packs, "cull_target", lambda build: None)
    monkeypatch.setattr(bosses, "cull_threshold", lambda name: 5.0)


def of(mods, skill):
    return [m for m in mods if m["skill"] == skill]


def factor(mods, skill):
    out = 1.0
    for m in of(mods, skill):
        assert m["type"] == "MORE" and m["name"] in ("Damage", "DPS")
        out *= 1 + m["value"] / 100
    return out


@pytest.mark.parametrize("skill", ["Lightning Warp", "His Vile Intrusion", "Power Siphon", "Detonate Living"])
def test_without_what_it_needs_it_counts_for_the_last_twentieth(skill):
    mods, notes = Build(skill, **{skill.replace(" ", "_"): (2.0, 0, None)}).model()
    assert factor(mods, skill) == pytest.approx(0.05)
    assert models.hits_per_use_of(mods, None, skill) == pytest.approx(0.05)  # (the readers of its hits: Energy, charges, Shock)
    assert models.hit_cut_of([m for m in mods if "hit_cut" in m], None, skill) is None  # (it is used as often)
    assert [n["value"] for n in notes] == ["5.0% of its damage"] and "Path of Building counts every use" in notes[0]["basis"]


def test_a_skill_that_isnt_in_the_build_is_judged_the_same_when_a_trial_puts_it_in():
    mods, notes = Build("Spark", Spark=(3.0, 5, None)).model()
    assert {m["skill"] for m in mods} == set(near_death.ONLY_NEARLY_DEAD) and not notes
    assert all(factor(mods, s) == pytest.approx(0.05) for s in near_death.ONLY_NEARLY_DEAD)
    assert not of(mods, "Spark")
    assert not of(Build("Ball Lightning", Ball_Lightning=(1.5, 1, None)).model()[0], "Lightning Warp")  # (known once it is in)


def test_each_map_monster_has_its_own_window(monkeypatch):
    monkeypatch.setattr(packs, "cull_target", lambda build: {"threshold": 0.24})
    mods, notes = Build("His Vile Intrusion", His_Vile_Intrusion=(2.0, 0, None)).model()
    assert factor(mods, "His Vile Intrusion") == pytest.approx(0.24) and "each map monster's last 24.0%" in notes[0]["basis"]


def test_a_warp_needs_a_ball_for_every_explosion():
    """Ball Lightning is the main skill with 1.5 casts of 2 balls; Cast on Critical sets off 0.5 Warps a second, or 6."""
    few = Build("Ball Lightning", Ball_Lightning=(1.5, 2, None), Lightning_Warp=(0.0, 0, 0.5))
    assert factor(few.model()[0], "Lightning Warp") == pytest.approx(1.0)
    many = Build("Ball Lightning", Ball_Lightning=(1.5, 2, None), Lightning_Warp=(0.0, 0, 6.0))
    mods, notes = many.model()
    assert factor(mods, "Lightning Warp") == pytest.approx(0.05 + 0.95 * 0.5)
    assert models.hits_per_use_of(mods, None, "Lightning Warp") == pytest.approx(0.525)
    assert "3.00 balls/s" in notes[0]["basis"] and "6.00 Warps/s" in notes[0]["basis"]


def test_as_the_main_skill_it_is_played_in_turn_with_the_balls():
    """2 Warps a second and one Ball Lightning cast in half a second: half of the time is the Warp's; three balls a cast: three quarters."""
    one = Build("Lightning Warp", Lightning_Warp=(2.0, 0, None), Ball_Lightning=(2.0, 1, None)).model()
    assert factor(one[0], "Lightning Warp") == pytest.approx(0.05 + 0.95 * 0.5)
    assert models.hit_cut_of(one[0], None, "Lightning Warp") == pytest.approx(0.525)  # (the balls' casts are time off its own)
    three = Build("Lightning Warp", Lightning_Warp=(2.0, 0, None), Ball_Lightning=(2.0, 3, None)).model()
    assert factor(three[0], "Lightning Warp") == pytest.approx(0.05 + 0.95 * 0.75)
    assert "in turn" in three[1][0]["basis"] and "once for each ball" in three[1][0]["play"]


def test_the_balls_cost_mana_too():
    """Two Warps a second at 30 Mana; a ball in a tenth of a second would leave nearly all of them, its 90 Mana leaves a quarter."""
    mods, _ = Build("Lightning Warp", Lightning_Warp=(2.0, 0, None, 30), Ball_Lightning=(10.0, 1, None, 90)).model()
    assert factor(mods, "Lightning Warp") == pytest.approx(0.05 + 0.95 * 0.25)


def test_warps_that_the_mana_holds_back_leave_time_for_the_balls(monkeypatch):
    """The Mana pays for half a Warp a second of the two that fit: the balls' casts find room beside them."""
    from builder.search import assumptions

    monkeypatch.setattr(assumptions, "main_use_cut", lambda build: 0.25)
    mods, _ = Build("Lightning Warp", Lightning_Warp=(2.0, 0, None, 30), Ball_Lightning=(1.0, 1, None, 10)).model()
    assert factor(mods, "Lightning Warp") == pytest.approx(0.05 + 0.95 * 0.75)


def test_balls_that_the_search_presses_anyway_are_not_paid_for_twice():
    build = Build("Lightning Warp", chosen={"Ball Lightning": 1.5}, Lightning_Warp=(2.0, 0, None), Ball_Lightning=(2.0, 1, None))
    mods, notes = build.model()
    assert factor(mods, "Lightning Warp") == pytest.approx(0.05 + 0.95 * 0.75)
    assert models.hits_per_use_of(mods, None, "Lightning Warp") == pytest.approx(0.7625) and "in turn" not in notes[0]["basis"]


def test_a_side_warp_beside_balls_that_nobody_casts():
    mods, _ = Build("Spark", chosen={"Lightning Warp": 0.5}, Spark=(3.0, 5, None), Lightning_Warp=(2.0, 0, None),
                    Ball_Lightning=(2.0, 1, None)).model()
    assert factor(mods, "Lightning Warp") == pytest.approx(0.05)


def test_the_adds_are_a_row_and_not_counted():
    mods, notes = Build("His Vile Intrusion", kills=0.2, His_Vile_Intrusion=(2.0, 0, None)).model()
    assert factor(mods, "His Vile Intrusion") == pytest.approx(0.05) and "10% of its uses more" in notes[0]["basis"]
    assert "adds" not in Build("Power Siphon", kills=0.2, Power_Siphon=(2.0, 0, None)).model()[1][0]["basis"]  # (no explosion)


def test_a_skill_nobody_uses_has_no_row():
    """A Siphoning Wand grants Power Siphon to every build that holds it."""
    mods, notes = Build("Spark", Spark=(3.0, 5, None), Power_Siphon=(1.4, 0, None)).model()
    assert factor(mods, "Power Siphon") == pytest.approx(0.05) and not notes
