"""SEARCH64 (SEARCHB21's find via the manager 5 Dec 17:35: finished builds end below the run's own earlier best): with
POE2_SEARCH_FINAL_LINES=N the N best distinct states the run held are finalized side by side and the delivered build is
the best of them FINISHED (requirements short first, then the goal). Pure: no PoB."""
import inspect
from types import SimpleNamespace

from builder.pob.pool import WorkerError
from builder.search import run as run_module
from builder.search.objective import rank_key


def result(dps, xml, short=(), score=None):
    return {"dps": dps, "value": dps, "score": score if score is not None else dps / 1000.0, "label": "sk",
            "skeleton": {"label": "sk"}, "state": {"xml": xml},
            "deficits": [{"label": s, "amount": 0.05, "hard": False} for s in short]}


def stub_run():
    run = run_module.Run.__new__(run_module.Run)
    run.request = SimpleNamespace(objective="boss")
    run.notes = []
    run.final_lines = None
    return run


def test_candidates_are_the_best_then_the_next_distinct_states_by_rank():
    best = result(132_378, "A")
    seen = [result(50_000, "C"), best, result(131_000, "A"), result(120_000, "B"), result(90_000, "D", short=["Life"])]
    taken = run_module.final_candidates(seen, best, 3)
    assert [t["state"]["xml"] for t in taken] == ["A", "B", "C"]  # (the second "A" is the same state: skipped)
    assert run_module.final_candidates(seen, best, 1) == [best]


def test_the_delivered_build_never_ranks_below_the_best_finished_one_it_held():
    run = stub_run()
    # the run's #1 finishes short on Movement speed (POE2T10165's shape); #2 finishes with every requirement met
    finals = [result(76_645, "A", short=["Movement speed (% increased)"]), result(118_000, "B"), result(99_000, "C")]
    chosen = run_module.pick_final(finals, run.floor_key)
    assert chosen == 1
    for other in finals:
        assert run.floor_key(finals[chosen]) <= run.floor_key(other)
    # every requirement met everywhere: the goal decides
    finals = [result(100_000, "A"), result(140_000, "B")]
    assert run_module.pick_final(finals, run.floor_key) == 1


def test_ties_keep_the_runs_own_ranking_and_failed_finalists_are_skipped():
    run = stub_run()
    finals = [result(100_000, "A"), result(100_000, "B")]
    assert run_module.pick_final(finals, run.floor_key) == 0
    finals = [WorkerError("boom"), result(90_000, "B")]
    assert run_module.pick_final(finals, run.floor_key) == 1
    assert run_module.pick_final([WorkerError("boom"), None], run.floor_key) == -1


def test_the_result_says_which_finalist_was_delivered_and_why():
    run = stub_run()
    finalists = [result(132_378, "A"), result(120_000, "B")]
    finals = [result(76_645, "A", short=["Movement speed (% increased)"]), result(118_000, "B")]
    delivered = run.note_final_lines(finalists, finals, 1)
    assert delivered is finalists[1]
    assert [r["delivered"] for r in run.final_lines] == [False, True]
    assert run.final_lines[0]["short"] == ["Movement speed (% increased)"]
    assert "ranked #2 while searching" in run.notes[-1] and "short on Movement speed" in run.notes[-1]
    run = stub_run()
    run.note_final_lines(finalists, [result(130_000, "A"), result(118_000, "B")], 0)
    assert run.notes == []  # (the #1 delivered: nothing to say)


def test_a_finished_build_with_far_more_damage_is_named_beside_the_one_delivered():
    """(SEARCHB49; POE2T37298: 173 DPS two requirements short delivered, 2,282 DPS eight short only in the record)"""
    run = stub_run()
    finals = [result(173, "A", short=["Life", "Chaos resistance"]), result(2_282, "B", short=["Life", "Fire resistance", "Cold resistance"])]
    run.note_final_lines(finals, finals, 0)
    assert len(run.notes) == 1 and "2,282 DPS against this one's 173" in run.notes[0] and "short on Life, Fire resistance" in run.notes[0]


def test_off_by_default_on_the_gates_clock_and_wired_into_the_finalize():
    assert run_module.FINAL_LINES == 1 or __import__("os").environ.get("POE2_SEARCH_FINAL_LINES")
    source = inspect.getsource(run_module.Run.execute)
    assert "self.finalists(best, min(final_lines(self.cpu_clock)" in source and "pick_final(finals, self.finished_key)" in source
    # the floor (a seed's finalize) keeps its own slot and is read apart from the finalists
    # (UI10: Run.finish hands back the finalists' finals alone and keeps each floor's by name)
    assert 'seed_final = self.floor_finals.get("seed")' in source
    assert "return found[:len(tasks)]" in inspect.getsource(run_module.Run.finish)


def test_rank_key_is_what_ranks_the_pool():
    a, b = result(100_000, "A", short=["Life"]), result(10_000, "B")
    assert rank_key(b) < rank_key(a)  # (requirements first: the same order pick_final's floor_key gives)
