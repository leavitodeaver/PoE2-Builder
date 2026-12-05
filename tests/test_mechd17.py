"""MECHD17: coverage templates of MECH-D's slices (pure: no PoB engine)."""
import pytest

from builder.ledger import coverage
from builder.search import bosses, models


def test_skyfall_lands_after_its_fall_on_the_boss_still_there():
    """comet_fall_time_ms (SkyfallPlayer 470): x still_there(its radius, 0.47 s), as Comet's 0.55 s."""
    boss = {"_boss": bosses.WORST}
    sky = models.Skill("Skyfall", 1, spell=True)
    mods, notes = models.delayed_landing_model(sky, boss, 3.0)
    still = bosses.still_there(boss, 3.0, 0.47)[0]
    assert 0.9 < still < 1 and mods[0]["value"] == pytest.approx(100 * (still - 1), abs=1e-3)
    assert "Skyfall lands 0.47 s" in notes[0]["basis"]
    comet = models.delayed_landing_model(models.Skill("Comet", 1, spell=True), boss, 3.0)[0][0]["value"]
    assert comet < mods[0]["value"] < 0  # a shorter fall loses less


def test_mechd17_ledger_marks_its_stats():
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "comet_fall_time_ms", "Skyfall") == (
        "model", "model-mechd17-skyfall-delayed-landing")


def test_mana_drain_leeches_its_amount_over_its_stretched_leech_one_at_a_time():
    entry, how = models.mana_drain_income(408, -70, 0.2, "0.2 presses", 0.5)
    duration = 1 / 0.3
    assert entry["pool"] == "Mana" and entry["kind"] == "leech"
    assert entry["uptime"] == pytest.approx(0.2 * duration)
    assert entry["per_second"] * entry["uptime"] == pytest.approx(408 * 0.5 * 0.2)  # the resisted amount a use
    assert "UNVERIFIED" in how and "row unresisted" in how
    fast = models.mana_drain_income(408, -70, 2.0, "2 presses", 0.0)[0]
    assert fast["uptime"] == 1.0 and fast["per_second"] == pytest.approx(408 * 0.3)  # one Leech at a time: capped


def test_mana_drain_adds_only_over_the_leech_your_hits_already_run_and_nothing_unpressed():
    alone = models.mana_drain_income(408, -70, 0.3, "x", 0.0)[0]["per_second"]
    entry, _ = models.mana_drain_income(408, -70, 0.3, "x", 0.0, other_leech=50.0)
    assert entry["per_second"] == pytest.approx(alone - 50.0)
    assert models.mana_drain_income(408, -70, 0.3, "x", 0.0, other_leech=1e6)[0] is None
    assert models.mana_drain_income(408, -70, 0.0, "0 presses", 0.0)[0] is None
    assert models.mana_drain_income(0, -70, 1.0, "x", 0.0) == (None, "")


class _DrainBuild:
    def __init__(self, skills, rates, choices=None, extra=None):
        self._skills, self._rates = skills, rates
        self.objective = type("O", (), {models.PRESS_CHOICES: choices or {}})()
        if extra is not None:
            self.extra_income = extra

    def call(self, what, **kw):
        if what == "activeSkills":
            return {"skills": self._skills}
        if what == "useRates":
            return {"rates": self._rates}
        if what == "stats":
            return {"Speed": 1.0, "ManaLeechRate": 0.0, "LedgerEnemyLevel": 82}
        raise KeyError(what)


def test_assumptions_puts_mana_drain_into_extra_income_and_keeps_other_lanes_entries():
    from builder.search import recovery
    from builder.search.assumptions import Assumptions

    skill = {"name": models.MANA_DRAIN, "group": 3,
             "levelStats": {models.MANA_DRAIN_AMOUNT_STAT: 408, models.MANA_DRAIN_RATE_STAT: -70}}
    other = {"pool": "Life", "per_second": 5.0, "owner": "someone"}
    build = _DrainBuild([skill], [{"name": models.MANA_DRAIN}], {models.MANA_DRAIN: 0.25}, [other])
    me = type("A", (), {"build": build})()
    got = Assumptions.mana_drain_income(me, "Fireball")
    assert got[0] is other and len(got) == 2
    resist = recovery.leech_resistance(82)
    assert got[1]["per_second"] * got[1]["uptime"] == pytest.approx(408 * (1 - resist) * 0.25)
    Assumptions.mana_drain_income(me, "Fireball")  # a second settle replaces its own entry
    assert len(build.extra_income) == 2
    unpressed = _DrainBuild([skill], [{"name": models.MANA_DRAIN}], {})
    assert Assumptions.mana_drain_income(type("A", (), {"build": unpressed})(), "Fireball") == []


@pytest.mark.parametrize("stat", ["mana_drain_base_mana_leech_amount", "base_mana_leech_rate_+%"])
def test_mana_drain_stats_are_marked(stat):
    assert coverage.stat_covered(coverage.stat_entries(), stat, "Mana Drain") == ("model", "model-mechd17-mana-drain-leech")
