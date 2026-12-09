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
    # (MECHD25) the whole amount a use: Mana Drain deals no damage, so no Hit's Leech resistance; resisted the row
    assert entry["per_second"] * entry["uptime"] == pytest.approx(408 * 0.2)
    assert "deals no damage" in how and "50% resisted" in how
    monkey = pytest.MonkeyPatch()
    monkey.setattr(models, "MANA_DRAIN_RESISTED", True)
    try:
        old = models.mana_drain_income(408, -70, 0.2, "0.2 presses", 0.5)[0]
        assert old["per_second"] * old["uptime"] == pytest.approx(408 * 0.5 * 0.2)  # the old resisted headline
    finally:
        monkey.undo()
    fast = models.mana_drain_income(408, -70, 2.0, "2 presses", 0.0)[0]
    assert fast["uptime"] == 1.0 and fast["per_second"] == pytest.approx(408 * 0.3)  # one Leech at a time: capped


def test_mana_drain_adds_only_over_the_leech_your_hits_already_run_and_nothing_unpressed():
    alone = models.mana_drain_income(408, -70, 0.3, "x", 0.0)[0]["per_second"]
    entry, _ = models.mana_drain_income(408, -70, 0.3, "x", 0.0, other_leech=50.0)
    assert entry["per_second"] == pytest.approx(alone - 50.0)
    assert models.mana_drain_income(408, -70, 0.3, "x", 0.0, other_leech=1e6)[0] is None
    assert models.mana_drain_income(408, -70, 0.0, "0 presses", 0.0)[0] is None
    assert models.mana_drain_income(0, -70, 1.0, "x", 0.0) == (None, "")


def _me(build):
    from builder.search.assumptions import Assumptions

    return type("A", (), {"build": build, "side_uses": Assumptions.side_uses})()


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
            return {"Speed": 1.0, "ManaLeechRate": 0.0, "LedgerEnemyLevel": 82, "Life": 3000.0, "Mana": 1000.0}
        if what == "sourceLines":
            return {"lines": [{"text": t} for t in getattr(self, "lines", ())]}
        raise KeyError(what)


def _feast_build(boss, choices):
    from builder.search import bosses

    feast = {"name": models.FEAST_OF_FLESH, "group": 2, "levelStats": {
        models.FEAST_LIFE_STAT: 211, models.FEAST_MANA_STAT: 211, models.FEAST_CORPSES_STAT: 5,
        models.FEAST_DURATION_STAT: 3000}}
    build = _DrainBuild([feast], [{"name": models.FEAST_OF_FLESH}], choices)
    build.ctx = type("X", (), {"request": type("R", (), {"boss": boss})(), "gems": {
        models.FEAST_OF_FLESH: {"skillTypes": ["Spell", "TargetsDestructibleCorpses"]}}})()
    return build


def test_assumptions_puts_mana_drain_into_extra_income_and_keeps_other_lanes_entries():
    from builder.search import recovery
    from builder.search.assumptions import Assumptions

    skill = {"name": models.MANA_DRAIN, "group": 3,
             "levelStats": {models.MANA_DRAIN_AMOUNT_STAT: 408, models.MANA_DRAIN_RATE_STAT: -70}}
    other = {"pool": "Life", "per_second": 5.0, "owner": "someone"}
    build = _DrainBuild([skill], [{"name": models.MANA_DRAIN}], {models.MANA_DRAIN: 0.25}, [other])
    me = _me(build)
    got = Assumptions.mechd_extra_income(me, "Fireball")
    assert got[0] is other and len(got) == 2
    assert recovery.leech_resistance(82) > 0  # (MECHD25: not applied to Mana Drain, which deals no Hit)
    assert got[1]["per_second"] * got[1]["uptime"] == pytest.approx(408 * 0.25)
    Assumptions.mechd_extra_income(me, "Fireball")  # a second settle replaces its own entry
    assert len(build.extra_income) == 2
    unpressed = _DrainBuild([skill], [{"name": models.MANA_DRAIN}], {})
    assert Assumptions.mechd_extra_income(_me(unpressed), "Fireball") == []


@pytest.mark.parametrize("stat", ["mana_drain_base_mana_leech_amount", "base_mana_leech_rate_+%"])
def test_mana_drain_stats_are_marked(stat):
    assert coverage.stat_covered(coverage.stat_entries(), stat, "Mana Drain") == ("model", "model-mechd17-mana-drain-leech")


def test_feast_of_flesh_eats_its_share_of_the_corpses_and_recovers_per_corpse():
    entries, how = models.feast_of_flesh_income(211, 211, 5, 3.0, 0.5, "x", 0.4, 2, "adds")
    assert [e["pool"] for e in entries] == ["Life", "Mana"]
    assert entries[0]["per_second"] == pytest.approx(0.2 * 211)  # its half of 0.4 corpses/s
    few = models.feast_of_flesh_income(211, 105, 5, 3.0, 0.02, "x", 5.0, 1, "adds")[0]
    assert few[0]["per_second"] == pytest.approx(0.1 * 211) and few[1]["per_second"] == pytest.approx(0.1 * 105)
    assert models.feast_of_flesh_income(211, 211, 5, 3.0, 0.5, "x", 0.0, 1, "nothing dies")[0] == []


def test_assumptions_feast_of_flesh_reads_the_preset_adds_and_gives_nothing_on_a_lone_boss():
    from builder.search import bosses
    from builder.search.assumptions import Assumptions

    with_adds = next(n for n in bosses.REAL if models.number(bosses.kill_stats(n).get(models.ADD_KILLS_STAT)) > 0)
    lone = next(n for n in bosses.REAL if models.number(bosses.kill_stats(n).get(models.ADD_KILLS_STAT)) <= 0)
    got = Assumptions.mechd_extra_income(_me(_feast_build(with_adds, {models.FEAST_OF_FLESH: 1.0})),
                                        "Fireball")
    supply = models.corpse_supply({models.FEAST_OF_FLESH}, bosses.kill_stats(with_adds))
    assert [e["pool"] for e in got] == ["Life", "Mana"]
    assert got[0]["per_second"] == pytest.approx(min(5.0, supply) * 211)
    assert Assumptions.mechd_extra_income(_me(_feast_build(lone, {models.FEAST_OF_FLESH: 1.0})),
                                         "Fireball") == []


@pytest.mark.parametrize("stat", [models.FEAST_LIFE_STAT, models.FEAST_MANA_STAT, models.FEAST_CORPSES_STAT,
                                  models.FEAST_DURATION_STAT])
def test_feast_of_flesh_stats_are_marked(stat):
    assert coverage.stat_covered(coverage.stat_entries(), stat, "Feast of Flesh") == (
        "model", "model-mechd17-feast-of-flesh")


def test_descent_fragments_recover_ten_percent_each_at_the_fragment_rate():
    pct, maxima = {"Life": 10.0, "Mana": 10.0}, {"Life": 3000.0, "Mana": 1000.0}
    entries, how = models.descent_fragment_income(pct, maxima, 0.25, "every 4 s", None, "")
    assert [e["per_second"] for e in entries] == pytest.approx([0.25 * 300, 0.25 * 100]) and "LOW" in how
    side = models.descent_fragment_income(pct, maxima, 0.25, "every 4 s", 0.1, "its cooldown")[0]
    assert side[0]["per_second"] == pytest.approx(0.1 * 300)  # a side skill: at most its own uses
    assert models.descent_fragment_income(pct, maxima, 0.0, "no line", None, "")[0] == []


def test_assumptions_descent_reads_the_builds_fragment_line():
    from builder.search.assumptions import Assumptions

    skill = {"name": models.DESCENT, "group": 1, "levelStats": {}}
    build = _DrainBuild([skill], [], {})
    build.lines = ["Create a Fragment of Divinity in your Presence every 4 seconds"]
    got = Assumptions.mechd_extra_income(_me(build), models.DESCENT)
    assert [e["pool"] for e in got] == ["Life", "Mana"]
    assert got[0]["per_second"] == pytest.approx(0.25 * 0.1 * 3000)
    build.lines = []
    assert Assumptions.mechd_extra_income(_me(build), models.DESCENT) == []


@pytest.mark.parametrize("stat", list(models.DESCENT_RECOVER_STATS.values()))
def test_descent_recover_stats_are_marked(stat):
    assert coverage.stat_covered(coverage.stat_entries(), stat, "Righteous Descent") == (
        "model", "model-mechd17-descent-fragment-recovery")


def test_navira_calming_raises_mana_regeneration_at_its_commands_uptime():
    mods, notes = models.navira_calming_mods(67, {"Navira's Fracturing": (0.1, "its cooldown")})
    assert mods[0]["name"] == "ManaRegen" and mods[0]["type"] == "INC"
    assert mods[0]["value"] == pytest.approx(67 * 0.4)
    full = models.navira_calming_mods(67, {"Navira's Fracturing": (0.5, "x")})[0]
    assert full[0]["value"] == pytest.approx(67)  # held up all fight
    none_mods, none_notes = models.navira_calming_mods(67, {"Kelari's Brutality": (0.2, "x")})
    assert none_mods == [] and "0" in none_notes[0]["value"]
    assert models.navira_calming_mods(0, {}) == ([], [])


def test_navira_calming_stat_is_marked():
    assert coverage.stat_covered(coverage.stat_entries(), models.NAVIRA_CALMING_STAT, "Navira, the Last Mirage") == (
        "model", models.NAVIRA_CALMING_ENTRY)


def test_essence_harvest_recoups_mana_on_its_share_of_the_deaths():
    entry, how = models.essence_harvest_income(8, 1000, 0.5, "x", 0.5, "half the minions")
    assert entry["pool"] == "Mana" and entry["per_second"] == pytest.approx(0.25 * 80)
    assert models.essence_harvest_income(8, 1000, 0.0, "nothing kills them", 1.0, "all")[0] is None


def test_assumptions_essence_harvest_reads_the_deaths_the_models_pass_left():
    from builder.search.assumptions import Assumptions

    zombies = models.Skill("Raise Zombie", 2, summon={"persistent": True, "duration": 0, "limit": 6})
    skel = models.Skill("Skeletal Warrior", 3, summon={"persistent": True, "duration": 0, "limit": 2})
    build = _DrainBuild([{"name": "Raise Zombie", "group": 2,
                          "supportStats": {models.ESSENCE_HARVEST_STAT: 8}}], [], {})
    me = _me(build)
    me.harvest_deaths = ([zombies, skel], (0.4, "Dark Pact"), {2: [models.ESSENCE_HARVEST], 3: []})
    got = Assumptions.mechd_extra_income(me, "Raise Zombie")
    assert got[0]["per_second"] == pytest.approx(0.4 * 6 / 8 * 0.08 * 1000)
    assert me.harvest_deaths is None and Assumptions.mechd_extra_income(me, "Raise Zombie") == []  # read once


def test_essence_harvest_stat_is_marked():
    assert coverage.stat_covered(coverage.stat_entries(), models.ESSENCE_HARVEST_STAT, models.ESSENCE_HARVEST) == (
        "model", "model-mechd17-essence-harvest")
