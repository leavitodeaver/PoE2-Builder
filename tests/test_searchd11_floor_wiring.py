"""SEARCHD11 (the manager 5 Dec 20:22, approving SEARCH64's finding: test_searchd1_engine's whole-run tests grew to
75-105 minutes each on a loaded PC): the never-worse floor's WIRING, pure. Run.at_least_seed's own rule is
test_searchd1.test_the_seed_is_the_floor; these check that a whole run hands it the right two builds: a Continue run
(Run.execute) finalizes the seed beside its best and delivers the better-ranked one, and an optimize-one-part run
(Run.execute_focus) does the same with the part's search. A stand-in pool answers every task; the result's packing
(Run.result, focus_report) is stubbed, so what is under test is which build reaches it. One whole-run smoke on real PoB
stays, as its own piece: test_searchd1_wholerun.py."""

from __future__ import annotations

import pytest

from builder.request.schema import BuildRequest

CODE = "eNoL"  # (a seed code is only carried here: the stand-in pool's seed_task answers for it)


def final(dps: float, label: str, deficits: list | None = None) -> dict:
    return {"label": label, "skeleton": SEEDED[0], "dps": dps, "value": dps, "score": dps, "clear": 0.0,
            "deficits": deficits or [], "evals": 1, "state": {"xml": "<x/>"}, "seed_state": {"xml": "<x/>"},
            "focus": {}, "unfinished": []}


SEEDED: list = []  # (the seed's skeleton dict, made once Context is built: see seeded_skeleton)


class FloorPool:
    """Every search task returns a fixed line result; finalize_task the searched build at SEARCHED dps and
    seed_finalize_task the seed at SEED dps. Records every task's name."""

    SEARCHED, SEED, SEARCHED_DEFICITS = 100.0, 50.0, []

    def __init__(self, workers: int) -> None:
        self.size, self.startup_seconds, self.replaced = workers, 0.0, 0
        self.names: list[str] = []

    def __enter__(self):
        FloorPool.last = self
        return self

    def __exit__(self, *exc) -> bool:
        return False

    def run_tasks(self, tasks, on_progress=None, should_cancel=None, **_):
        out = []
        for name, args in tasks:
            self.names.append(name)
            if name.endswith(":seed_task"):
                out.append({"skeleton": SEEDED[0], "notes": [], "others": []})
            elif name.endswith(":seed_finalize_task"):
                out.append(final(FloorPool.SEED, "seed"))
            elif name.endswith(":finalize_task"):
                out.append(final(FloorPool.SEARCHED, "searched", FloorPool.SEARCHED_DEFICITS))
            else:
                out.append(final(10.0, "line"))
        return out


@pytest.fixture
def stubbed(monkeypatch):
    from builder.search import coarse
    from builder.search import run as run_module
    from builder.search.skeletons import enumerate_skeletons

    monkeypatch.setattr(run_module, "EnginePool", FloorPool)
    monkeypatch.setattr(coarse, "on", lambda: False)
    monkeypatch.setattr(run_module.Run, "skeletons", lambda self, pool: ([], []))
    monkeypatch.setattr(run_module.Run, "resolve_seed", lambda self: None)  # (the code is carried, never decoded)
    monkeypatch.setattr(run_module.Run, "result", lambda self, chosen, problems: {"delivered": chosen,
                                                                                 "notes": self.notes})
    monkeypatch.setattr(run_module, "focus_report", lambda *a: {"held_changed": []})
    FloorPool.SEARCHED, FloorPool.SEED, FloorPool.SEARCHED_DEFICITS = 100.0, 50.0, []

    def make(request: BuildRequest):
        run = run_module.Run(request, workers=2, seconds=60, cpu_clock=True)
        if not SEEDED:
            SEEDED.append({**enumerate_skeletons(run.ctx, ["Spark"])[0][0].as_dict(), "seeded": True})
        return run

    return make


def continued() -> BuildRequest:
    return BuildRequest(class_name="Sorceress", main_skill="Spark", objective="boss", seed_code=CODE,
                        origin={"kind": "continue"})


def one_part() -> BuildRequest:
    return BuildRequest(class_name="Sorceress", main_skill="Spark", objective="boss", seed_code=CODE,
                        focus={"kind": "slot", "slot": "Gloves"}, origin={"kind": "focus"})


@pytest.mark.parametrize("searched, seed, kept", [(100.0, 50.0, False), (50.0, 100.0, True)])
def test_a_continued_run_finalizes_the_seed_beside_its_best_and_delivers_the_better(stubbed, searched, seed, kept):
    FloorPool.SEARCHED, FloorPool.SEED = searched, seed
    run = stubbed(continued())
    result = run.execute()
    names = FloorPool.last.names
    assert any(n.endswith(":seed_finalize_task") for n in names), names  # (the floor's finalize ran)
    assert result["delivered"]["dps"] == max(searched, seed)
    assert run.floor_check["kept_seed"] is kept
    assert run.floor_check["delivered_key"] <= run.floor_check["seed_key"]


def test_a_continued_run_keeps_the_seed_when_the_search_misses_a_floor_it_met(stubbed):
    FloorPool.SEARCHED, FloorPool.SEED = 1000.0, 50.0
    FloorPool.SEARCHED_DEFICITS = [{"label": "Fire resistance", "amount": 10.0, "hard": False}]
    run = stubbed(continued())
    result = run.execute()
    assert result["delivered"]["label"] == "seed" and run.floor_check["kept_seed"]


@pytest.mark.parametrize("searched, seed, kept", [(100.0, 50.0, False), (50.0, 100.0, True)])
def test_a_one_part_run_finalizes_the_seed_beside_the_part_and_delivers_the_better(stubbed, searched, seed, kept):
    FloorPool.SEARCHED, FloorPool.SEED = searched, seed
    run = stubbed(one_part())
    result = run.execute()
    names = FloorPool.last.names
    assert any(n.endswith("focus:focus_task") for n in names), names  # (the part's own search, not the lines)
    assert any(n.endswith(":seed_finalize_task") for n in names), names
    assert result["delivered"]["dps"] == max(searched, seed)
    assert run.floor_check["kept_seed"] is kept
    assert "focus" in result
