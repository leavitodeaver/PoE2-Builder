"""FINALIZE11 (the manager 13 Dec 14:56 (2)): the reserve reads the ~90th percentile of a slow step's recent readings,
not the slowest; the finish pass's one-pass estimate its median (the confirm pass keeps the ~90th percentile); a run
whose finalize worker got under LOADED_SHARE of the processor records nothing."""
import inspect
import time

import pytest

from builder.search import inner, tail_costs


def _record(workers, rows):
    for row in rows:
        tail_costs.record(workers, row)


def test_one_slow_run_no_longer_sets_the_reserve(tmp_path, monkeypatch):
    # (FINALIZE10's costs_1w: four quiet finish passes and one loaded 315 s pass)
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    _record(1, [{"finish pass": v, "flask fill": f} for v, f in ((40.0, 50.0), (44.0, 52.0), (315.0, 208.0),
                                                                  (38.0, 55.0), (42.0, 60.0))])
    c = tail_costs.costs(1)
    assert c["finish pass"] == pytest.approx(42.0)  # (the median pass, not 315)
    # (the confirm pass: the ~90th percentile, linear: 44 + 0.6 x (315 - 44))
    assert c["confirm pass"] == pytest.approx(44.0 + 0.6 * (315.0 - 44.0))
    assert tail_costs._median({"flask fill": [50.0, 52.0, 208.0, 55.0, 60.0]}, "flask fill") == pytest.approx(
        60.0 + 0.6 * (208.0 - 60.0))  # (a WORST step: the ~90th percentile, not 208)
    monkeypatch.setattr(tail_costs, "P90", False)  # (POE2_SEARCH_RESERVE_P90=0: the slowest, as before)
    assert tail_costs.costs(1)["finish pass"] == 315.0


def test_a_loaded_runs_readings_are_not_recorded(tmp_path, monkeypatch):
    monkeypatch.setenv("POE2_FINALIZE_COSTS", str(tmp_path / "c.json"))
    tail_costs.record(1, {"finish pass": 40.0, "cpu share": 0.95})
    tail_costs.record(1, {"finish pass": 315.0, "cpu share": 0.31}, warm=9.0)  # (a loaded PC: nothing recorded)
    assert tail_costs._read()["1"] == {"finish pass": [40.0]}
    tail_costs.record(1, {"finish pass": 41.0})  # (no reading of the share: recorded, as before)
    assert tail_costs._read()["1"]["finish pass"] == [40.0, 41.0]
    monkeypatch.setattr(tail_costs, "P90", False)
    tail_costs.record(1, {"finish pass": 315.0, "cpu share": 0.31})
    assert tail_costs._read()["1"]["finish pass"] == [40.0, 41.0, 315.0]
    assert "cpu share" not in tail_costs._read()["1"]  # (the share is a test, not a step cost)


def test_finalize_reads_its_workers_processor_share():
    cpu, wall = time.process_time(), time.perf_counter()
    end = time.perf_counter() + 0.05
    while time.perf_counter() < end:  # (busy: near 1)
        pass
    assert inner.cpu_share(cpu, wall) > 0.5
    cpu, wall = time.process_time(), time.perf_counter()
    time.sleep(0.1)  # (idle, as a worker waiting for the processor: near 0)
    assert inner.cpu_share(cpu, wall) < tail_costs.LOADED_SHARE
    src = inspect.getsource(inner.finalize_task)
    assert '"cpu share": cpu_share(cpu_started, wall)' in src and "cpu_started = time.process_time()" in src


# --- (1) bt21 / bt16: the delivered reading and the fresh score read the finished build's flask charges -----------------

class _Gear:
    """A gear double: its report's uptimes / recoveries follow `sync_flasks` through `states`."""

    def __init__(self, states):
        self.states, self.at, self.syncs = list(states), 0, 0

    def flask_report(self):
        up, rec = self.states[min(self.at, len(self.states) - 1)]
        return [{"slot": "Flask 2", "uptime": up, "recovery": rec}]

    def sync_flasks(self):
        self.syncs += 1
        self.at += 1


class _Search:
    def __init__(self, gear):
        self.gear, self.settles = gear, 0

    def settle(self):
        self.settles += 1
        return False


def test_the_finished_builds_charges_are_read_again_until_they_rest(monkeypatch):
    # (bt21's fresh score: Melting Maelstrom 0.18 at load, 0.80, then 0.87 at rest; POE2T24184 moved twice)
    search = _Search(_Gear([(0.18, 6.8), (0.80, 30.0), (0.87, 32.7), (0.87, 32.7)]))
    assert inner.final_charges(search) == 2 and search.gear.syncs == 3 and search.settles == 2
    # (bt16: the uptime held, the Mana flask's recovery moved, 1.4 -> 20.7 a second: that counts as a move)
    search = _Search(_Gear([(0.167, 1.4), (0.167, 20.7), (0.167, 20.7)]))
    assert inner.final_charges(search) == 1
    # (bounded: FINAL_CHARGE_ROUNDS reads at most)
    search = _Search(_Gear([(i / 10, 0.0) for i in range(10)]))
    assert inner.final_charges(search) == inner.FINAL_CHARGE_ROUNDS
    monkeypatch.setattr(inner, "FINAL_CHARGES", False)  # (POE2_SEARCH_FINAL_CHARGES=0: as before)
    search = _Search(_Gear([(0.18, 6.8), (0.87, 32.7)]))
    assert inner.final_charges(search) == 0 and search.gear.syncs == 0
    assert inner.final_charges(type("NoGear", (), {"gear": None})()) == 0


def test_finalize_and_the_fresh_score_read_the_charges_before_their_last_weighing():
    for fn, call in ((inner.finalize_task, "final_charges(search)"), (inner.fresh_score, "final_charges(fresh)")):
        src = inspect.getsource(fn)
        at = src.find(call)
        assert at > 0, fn.__name__
        assert src.find("press_round(", 0) < at < src.find("weigh_life()", at) < src.find("weigh_uptimes()", at)


class _Objective:
    def __init__(self, scale, flask_part):
        self.scale, self.flask_uptime_factor = scale, flask_part

    def dps(self, stats):
        return stats["FullDPS"] * self.scale


class _Build:
    def __init__(self, scale, flask_part):
        self.objective = _Objective(scale, flask_part)
        self.stats = {"FullDPS": 1.0e6, "CombinedDPS": 1.0e6}
        self.equipped = {}

    def call(self, name, **_):
        assert name == "noFlaskDps"
        return {"FullDPS": 1.0e6, "CombinedDPS": 1.0e6}


def test_the_fight_takes_the_flasks_off_once(monkeypatch):
    from builder.search import flasks

    # (scored x0.44 of Full DPS, of which the flask slots' own x0.6: PoB's no-flask reading has them off already)
    once = flasks.fight_length(_Build(0.44, 0.6))
    twice = flasks.fight_length(_Build(0.44, 1.0))
    assert once[0] == pytest.approx(twice[0] * 0.6)
    assert "the flask and charm slots' own x0.600 taken out" in once[1]
    assert flasks.fight_length(_Build(0.9, 0.5))[0] == pytest.approx(twice[0] * 0.44)  # (capped at x1: never shorter)
    monkeypatch.setattr(flasks, "FIGHT_FLASK_ONCE", False)  # (POE2_SEARCH_FIGHT_FLASK_ONCE=0: as before)
    assert flasks.fight_length(_Build(0.44, 0.6))[0] == pytest.approx(twice[0])


# --- (3) BUILDTEST10's F31: the gear round's light form reaches every slot late_fill left -------------------------------

def test_the_light_gear_form_puts_a_rare_in_each_white_slot_late_fill_left(monkeypatch):
    from types import SimpleNamespace

    from builder.search import gear as gear_module, unfinished

    class Objective:
        def deficits(self, stats):
            return stats.get("deficits", [])

    class FakeBuild:
        def __init__(self):
            self.score, self.objective, self.stats = 10.0, Objective(), {}
            self.equipped = {"Ring 1": SimpleNamespace(name="Unset Ring"), "Ring 2": SimpleNamespace(name="Unset Ring"),
                             "Belt": SimpleNamespace(name="Utility Belt"), "Boots": None, "Flask 1": None}
            self.cost = 0.0

        def spent(self):
            return self.cost

    rares = {"Ring 1": ("Rare Ring", 10.5, 1.0), "Ring 2": ("Rare Ring", 9.0, 1.0),  # (Ring 2's scores lower: not put)
             "Belt": ("Rare Belt", 10.2, 50.0),  # (over the budget once put: taken off again)
             "Boots": ("Rare Boots", 10.3, 2.0)}

    class FakeGear(gear_module.Gear):
        def __init__(self):
            self.build, self.ctx, self.calls = FakeBuild(), SimpleNamespace(budget=20.0), []

        def late_slots(self, flasks=False):
            return ["Ring 1", "Ring 2", "Belt", "Boots", "Flask 1", "Amulet"]

        def build_rare(self, slot, deadline):
            assert deadline > 0
            if slot not in rares:
                return None
            name, _, price = rares[slot]
            return SimpleNamespace(name=name, raw=slot, price=price, affixes=("a", "b", "c"))

        def deltas(self, slot, raws):
            return [(rares[slot][1], {})]

        def adjusted(self, score, option):
            return score

        def put(self, slot, option):
            self.calls.append(("put", slot, getattr(option, "name", None)))
            self.build.equipped[slot] = option
            self.build.cost = sum(getattr(o, "price", 0.0) or 0.0 for o in self.build.equipped.values() if o is not None)

        def settle(self):
            return False

    weighs = []
    g = FakeGear()
    rows = g.light_gear(lambda: weighs.append(1), skip={"Amulet"})
    assert [(r["slot"], r["kept"]) for r in rows] == [("Ring 1", True), ("Ring 2", False), ("Belt", False),
                                                       ("Boots", True)]
    assert g.build.equipped["Ring 1"].name == "Rare Ring" and g.build.equipped["Ring 2"].name == "Unset Ring"
    assert g.build.equipped["Belt"].name == "Utility Belt"  # (put, over the budget, put back)
    assert weighs == [1]  # (one weigh after the last put)
    parts = {r["part"]: r["detail"] for r in unfinished.rows(g) if r["step"] == "gear"}
    assert set(parts) == {"Ring 1", "Boots"} and "a light rare instead (3 affixes)" in parts["Boots"]
    assert gear_module.LIGHT_GEAR  # (on by default; POE2_SEARCH_LIGHT_GEAR=0 skips it in fill_empty)
    src = inspect.getsource(gear_module.Gear.fill_empty)
    assert src.index("self.late_fill(") < src.index("self.light_gear(reweigh, skip=tried)") < src.index("bare_fill(")
