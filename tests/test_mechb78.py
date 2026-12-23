"""MECHB78 (the manager 29 Nov 13:20, MECH120's crash): the ceil(x - 1e-9) counts read 0 when x <= 1e-9 (a collapsed Speed
in a 'without' state) and models.cooldown_trigger_rate divided by 0 at a 100% chance; floored at 1, the formulas' own
limits."""
import pytest

from builder.search import models
from builder.search.models import Skill


def test_cooldown_trigger_rate_with_a_collapsed_use_rate():
    u = 4e-31  # (MECH120's Speed after a Glory press cap collapsed it)
    assert models.cooldown_trigger_rate(u, 1.0, 0.25) == pytest.approx(u)  # (was ZeroDivisionError)
    assert models.cooldown_trigger_rate(u, 0.5, 0.25) == pytest.approx(u * 0.5)
    assert models.cooldown_trigger_rate(1e-10, 1.0, 0.25) == pytest.approx(1e-10)
    # (unchanged where the old count was >= 1)
    assert models.cooldown_trigger_rate(4.0, 0.25, 0.5) == pytest.approx(0.8)
    assert models.cooldown_trigger_rate(2.0, 1.0, 0.25) == pytest.approx(2.0)
    assert models.cooldown_trigger_rate(8.0, 1.0, 0.25) == pytest.approx(4.0)


def test_energy_lost_and_pact_kills_floor_at_one():
    assert models.energy_lost(1.0, 1e-31) == pytest.approx(1e-31)  # (was ZeroDivisionError; one round a hit at most)
    assert models.energy_lost(1.0, 3.5) == pytest.approx(3.5 / 4)  # (unchanged)
    per_kill, _ = models.pact_uses_per_kill([Skill(name="Skeletal Warrior")], 10.0,
                                            {"Life": 1000.0, "_minion_lives": {"Skeletal Warrior": 1e-9}})
    assert per_kill == 1.0  # (was 0: no Kills counted)


def test_a_net_loss_is_spent_not_dropped():
    """(MECHC74 via the manager 29 Nov 07:40) the cost cap's income keeps its sign, as objective.sustain does."""
    assert models.cost_pace(-50.0, 500.0) == 0.0  # (a loss and a cost: never finished; was 0 too, via income 0)
    assert models.cost_pace(-50.0, 500.0, 600.0, 1.0) == 1.0  # (the starting pool pays spend + loss: 550 <= 600)
    assert models.cost_pace(-50.0, 500.0, 520.0, 1.0) == 0.0  # (was 1.0: the loss was dropped, 500 <= 520)
    assert models.cost_pace(250.0, 500.0, 300.0, 1.0) == 1.0
    assert models.cost_pace(250.0, 500.0, 200.0, 1.0) == pytest.approx(250.0 / 300.0)  # (unchanged for income >= 0)
    # (a loss netted inside the pool's income lowers the pace through the sum the cap passes)
    lost, _ = models.mana_cap_row({"Life": (300.0 - 100.0, "regen 300, drain -100", 500.0)}, "Spark", [], True)
    kept, _ = models.mana_cap_row({"Life": (300.0, "regen 300", 500.0)}, "Spark", [], True)
    assert lost == pytest.approx(0.4) and kept == pytest.approx(0.6)
    # (per phase: the pool left after a phase spends the loss too)
    phases = [(0.5, 0.0), (0.5, None)]
    neg, _ = models.phase_pace(-50.0, 500.0, 2000.0, 0.5, phases, 0.0)
    zero, _ = models.phase_pace(0.0, 500.0, 2000.0, 0.5, phases, 0.0)
    assert neg <= zero


def test_mana_cap_sums_signed_fields():
    import inspect
    from builder.search import assumptions
    src = inspect.getsource(assumptions.Assumptions.mana_cap)
    assert "number(stats.get(f)) > 0}" not in src and src.count("number(stats.get(f)) != 0}") == 2


def test_event_recovery_the_main_makes_joins_the_hit_part():
    """(the manager 29 Nov 18:30, on MECHC74's build.recovery_main_hits) event recovery the capped main's own hits make
    falls with its pace, as Leech does."""
    got = {"LifeRegenRecovery": 100.0, "LifeOnEventRecovery": 200.0, "LifeLeechRate": 50.0}
    made = {"LifeOnEventRecovery": 150.0, "LifeLeechRate": 50.0, "ManaOnEventRecovery": 10.0}
    assert models.main_hit_income(got, made) == pytest.approx(150.0)  # (Leech is COST_HIT_FIELDS': not twice)
    assert models.main_hit_income(got, {"LifeOnEventRecovery": 900.0}) == pytest.approx(200.0)  # (at most the income)
    assert models.main_hit_income(got, {}) == 0.0
    assert models.main_hit_income({"LifeOnEventRecovery": -5.0}, {"LifeOnEventRecovery": 5.0}) == 0.0
    # (income 350 = regen 100 + events 200 + Leech 50, spend 500: the hit part 200 -> 100 / 300)
    fixed, _ = models.mana_cap_row({"Life": (350.0, "", 500.0)}, "Spark", [], True, hits={"Life": 50.0})
    both, row = models.mana_cap_row({"Life": (350.0, "", 500.0)}, "Spark", [], True, hits={"Life": 200.0})
    assert fixed == pytest.approx(300.0 / 450.0) and both == pytest.approx(150.0 / 300.0)
    assert "the events its hits make" in row["basis"]


def test_a_degeneration_drains_the_pool_while_the_boss_is_away():
    """(MECHB78's open item) a net degeneration no longer refills 0 in the boss's transitions: it drains."""
    phases = [(0.5, 10.0), (0.5, None)]
    zero, _ = models.phase_pace(300.0, 500.0, 8000.0, 0.02, phases, 0.0)
    drained, _ = models.phase_pace(300.0, 500.0, 8000.0, 0.02, phases, -100.0)
    filled, _ = models.phase_pace(300.0, 500.0, 8000.0, 0.02, phases, 100.0)
    assert drained < zero < filled
    # (breaks, no phases: the pool spread over the fight loses the degeneration over each break)
    pools = {"Life": (300.0, "", 500.0)}
    still, _ = models.mana_cap_row(pools, "Spark", [], True, {"Life": 1000.0}, (0.2, "fight"), (5.0,), None,
                                   {"Life": 0.0})
    lost, row = models.mana_cap_row(pools, "Spark", [], True, {"Life": 1000.0}, (0.2, "fight"), (5.0,), None,
                                    {"Life": -100.0})
    assert lost < still and "lost to a net degeneration" in row["basis"]


def test_thorns_reads_groups_saved_without_a_label():
    """(MECHB78) bridge describeGroup omits `label` for a group saved without one; NINJA1's 438a23fe01 crashed in
    assumptions.thorns / runic_tempering with KeyError 'label'."""
    from builder.search import assumptions

    class Stub:
        def groups(self):
            return [{"index": 1, "fromItem": True, "enabled": True, "gems": [{"name": "X"}], "skills": []}]

    assert assumptions.thorns(Stub(), None, {}, []) == (0.0, [])
    assert assumptions.runic_tempering(Stub(), None, {}, []) == (0.0, [], [])
def test_hollow_resonance_rings_at_the_main_skills_crit_rate():
    """(MECHB78) Martial Artist's Hollow Resonance: "Critical Hits with other Skills will cause the bell to ring out",
    at most one ring per its Cooldown; PoB never triggers it."""
    texts = ["Grants Skill: Hollow Resonance"]
    main, bell = Skill(name="Rend", group=1, attack=True), Skill(name="Hollow Resonance", group=4, attack=True)
    stats = {"Speed": 4.0, "HitChance": 100.0, "CritChance": 25.0}
    mods, notes, groups = models.hollow_resonance_model(texts, stats, [main, bell], main, 0.5)
    assert groups == {4}
    rate = next(m["value"] for m in mods if m["key"] == "triggerRate")
    assert rate == pytest.approx(models.cooldown_trigger_rate(4.0, 0.25, 0.5, 3), abs=1e-4)
    assert 0.95 < rate < 1.0  # (MECHR67 D74: 3 stored uses, HollowResonancePlayer; 0.8 with one, 1.0 with no limit)
    faster, _, _ = models.hollow_resonance_model(texts, stats, [main, bell], main, 0.25)  # (Cooldown Recovery)
    assert next(m["value"] for m in faster if m["key"] == "triggerRate") > rate
    base, _, _ = models.hollow_resonance_model(texts, stats, [main, bell], main, None)  # (no PoB Cooldown: 0.5 s)
    assert next(m["value"] for m in base if m["key"] == "triggerRate") == pytest.approx(rate)
    none, notes, groups = models.hollow_resonance_model(texts, {**stats, "CritChance": 0.0}, [main, bell], main, 0.5)
    assert groups == set() and next(m["value"] for m in none if m["key"] == "triggerRate") == 0.0
    assert models.hollow_resonance_model([], stats, [main, bell], main, 0.5) == ([], [], set())  # (no node)
    assert models.hollow_resonance_model(texts, stats, [bell], bell, 0.5)[2] == set()  # (the bell is the main)


def test_a_main_bell_rings_on_the_other_skills_crits():
    """(MECHB78, the manager 29 Nov 20:35) with Hollow Resonance as the main skill, its rings come from the other
    pressed skills' crits, capped by its Cooldown; nothing else pressed (or no crits): 0, not PoB's Cooldown cap."""
    rate, note = models.hollow_main_rate([], 0.47)
    assert rate == 0.0 and "nothing else is pressed" in note["basis"]
    rate, note = models.hollow_main_rate([("Whirling Assault", 2.0, 0.0)], 0.47)
    assert rate == 0.0 and "no other pressed skill crits" in note["basis"]
    rate, _ = models.hollow_main_rate([("A", 2.0, 50.0), ("B", 2.0, 0.0)], 0.5)  # (4 uses at a mean 25%)
    assert rate == pytest.approx(models.cooldown_trigger_rate(4.0, 0.25, 0.5, 3))  # (3 stored uses: MECHR67 D74)
    fast, _ = models.hollow_main_rate([("A", 10.0, 100.0)], 0.5)
    assert fast == pytest.approx(2.0)  # (the Cooldown caps it: 1 / 0.5 s)
    assert models.hollow_main_rate([("A", 2.0, 50.0)], None)[0] == pytest.approx(
        models.cooldown_trigger_rate(2.0, 0.5, models.HOLLOW_COOLDOWN, 3))  # (3 stored uses: MECHR67 D74)


def test_press_model_charges_a_main_bell_no_time():
    rates = [{"index": 1, "name": "Hollow Resonance", "speed": 2.13},
             {"index": 2, "name": "Whirling Assault", "speed": 1.5, "castRate": 1.5, "time": 0.667, "cooldown": 2.0}]
    scales, notes = models.press_model(rates, 1, {2})
    assert "Hollow Resonance" not in scales and not any("time left beside" in n["label"] for n in notes)
    rates[0]["name"] = "Rend"
    scales, notes = models.press_model(rates, 1, {2})
    assert any("time left beside" in n["label"] for n in notes)  # (a pressed main still is)
