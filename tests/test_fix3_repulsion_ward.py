"""U432: each explosion of Repulsion costs Runic Ward in 1.0 (1.0.0 line 1050), under an Aura too; it's paid from what the build's
other Ward-cost skills leave. Pure."""
import types

import pytest

from builder import rules10
from builder.search import assumptions, conditions, models


@pytest.fixture(autouse=True)
def rules_10(monkeypatch):
    monkeypatch.setattr(rules10, "on", lambda: True)
    monkeypatch.setattr(models, "REPULSION_WARD", True)


SUSTAIN = {"WardRecoveryPerSecond": 20.0, "_share": 1.0, "Skyfall": (0.1, 0.1, 50.0)}


def test_repulsion_has_the_ward_that_the_others_leave():
    left, how = models.repulsion_ward(SUSTAIN, 4.0)
    assert left == pytest.approx(15.0) and "5.0 for Skyfall" in how
    # its own use of the last round isn't another skill's
    assert models.repulsion_ward({**SUSTAIN, models.REPULSION_WAVE: (0.3, 0.3, 47.0)}, 4.0)[0] == pytest.approx(15.0)
    # no round has run yet: PoB's regeneration
    assert models.repulsion_ward(None, 4.0) == (4.0, "PoB's regeneration")
    assert models.repulsion_ward({"WardRecoveryPerSecond": 3.0, "Skyfall": (1.0, 0.06, 50.0)}, 4.0)[0] == 0.0


class Stand:
    """A build with Repulsion in group 2: `stats` PoB's, the rows its curse (32 a cast) and its wave (15 an explosion)."""

    def __init__(self, blast=15.0, sustain=None, **stats):
        self.ctx = types.SimpleNamespace(request=None)
        self.blast, self.stats = blast, {"WardRegenRecovery": 4.7, "CombinedDPS": 100.0, "Speed": 2.0, "HitChance": 100, **stats}
        self.ward_sustain = sustain

    def groups(self):
        return [{"index": 2, "enabled": True, "gems": [], "skills": [{"name": models.REPULSION}, {"name": models.REPULSION_WAVE}]}]

    def main_group(self):
        return {"index": 1, "mainActiveSkill": 1, "skills": [{"name": "Spark"}]}

    def call(self, command, **params):
        if command == "stats":
            return {k: v for k, v in self.stats.items() if k in params["fields"]}
        if command == "useRates":
            wave = {"index": 2, "active": 2, "AverageHit": 100.0, "HitChance": 100, "speed": 0}
            if self.blast:
                wave["wardCost"] = self.blast
            return {"rates": [wave, {"index": 2, "active": 1, "wardCost": 32.0}]}
        return {"skills": [], "rates": [], "lines": []}


def run(build, by_hand=True, share=0.9):
    use = models.CurseUse(models.REPULSION, share, "cast by hand" if by_hand else "an Aura", by_hand=by_hand, duration=9.0, delay=1.5)
    main = models.Skill("Spark", 1)
    skill = models.Skill(models.REPULSION, 2)
    return assumptions.repulsion_wave(build, main, [main, skill], [use], dict(build.stats))


def test_a_wave_costs_its_cast_and_its_explosion():
    build = Stand()
    dps, _, notes = run(build)
    assert dps == pytest.approx(100.0 * 4.7 / 47.0) and "32 the cast and 15 the explosion" in notes[0]["basis"]
    assert build.repulsion_paid == pytest.approx(0.1) and build.repulsion_spend == pytest.approx((0.1, 47.0))
    # the last round's income over every source, less Skyfall's 5 a second
    build = Stand(sustain=SUSTAIN)
    assert run(build)[0] == pytest.approx(100.0 * 15.0 / 47.0)


def test_under_an_aura_the_explosion_alone_is_paid(monkeypatch):
    monkeypatch.setattr(conditions, "repulsion_minion_hits", lambda build, stats: (0.0, ""))
    build = Stand()
    dps, _, notes = run(build, by_hand=False)
    assert dps == pytest.approx(100.0 * 4.7 / 15.0) and "no cast to pay, 15 the explosion" in notes[0]["basis"]


def test_the_waves_blind_and_buildup_come_no_faster(monkeypatch):
    monkeypatch.setattr(conditions, "repulsion_minion_hits", lambda build, stats: (0.0, ""))
    use = models.CurseUse(models.REPULSION, 0.5, "x")
    build = Stand()
    assert conditions.repulsion_waves(build, dict(build.stats), use)[0] == pytest.approx(1.0)  # (no round yet)
    build.repulsion_paid = 0.1
    waves, how = conditions.repulsion_waves(build, dict(build.stats), use)
    assert waves == pytest.approx(0.1) and "Runic Ward pays for" in how


@pytest.mark.parametrize("off", ["switch", "0.5 rules", "no cost in the data"])
def test_without_it_only_the_cast_is_charged(monkeypatch, off):
    if off == "switch":
        monkeypatch.setattr(models, "REPULSION_WARD", False)
    elif off == "0.5 rules":
        monkeypatch.setattr(rules10, "on", lambda: False)
    build = Stand(blast=0.0 if off == "no cost in the data" else 15.0, sustain=SUSTAIN)
    dps, _, notes = run(build)
    assert dps == pytest.approx(100.0 * 4.7 / 32.0) and "over 32 a cast" in notes[0]["basis"]
    assert build.repulsion_paid is None and build.repulsion_spend is None
