"""(SEARCHB46 row 1; THE USER's rule: a partial build beats an empty one, always) A run whose finish fails, or that fails
itself, delivers the best build it had found, labelled with what didn't finish (pure: the pool is a stand-in)."""
from __future__ import annotations

import pytest

from builder.pob import codes, pool as pool_module
from builder.pob.pool import EnginePool, WorkerError
from builder.search import partial_build
from builder.search import run as run_module

XML = "<PathOfBuilding2><Notes></Notes></PathOfBuilding2>"
MEMORY = "Traceback (most recent call last)\nLuaError: not enough memory"


def finished(skeleton: dict, dps: float, **more) -> dict:
    """What finalize_task / partial_task return, as Run.result reads it."""
    return {"label": run_module.Skeleton(**skeleton).label, "skeleton": skeleton, "dps": dps, "main_dps": dps, "clear": 1.0,
            "score": 1.0, "deficits": [], "code": codes.encode(XML), "verified": True, "verify_mismatch": [], "spent": 0.0,
            "gear": {}, "groups": [], "conditions": [], "quests": {},
            "facts": {"stats": {}, "className": "Huntress", "ascendClassName": "Ritualist", "level": 90, "mainSkill": "Arc",
                      "allocated": 1, "ascendancyAllocated": 0, "warnings": [], "skillGroups": [], "items": [], "passives": []},
            **more}


class Pool:
    """A stand-in for EnginePool: `answers` maps a task's function name to what it gives (a value, or an exception to raise)."""
    answers: dict = {}
    made: list = []

    def __init__(self, workers=None, **_):
        self.size, self.replaced, self.startup_seconds = workers or 1, 0, 0.1
        self.renewed, self.closed, self.ran = 0, False, []
        Pool.made.append(self)

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.closed = True

    def renew(self, size=1):
        self.renewed += 1
        return size

    def run_tasks(self, tasks, **_):
        out = []
        for name, args in tasks:
            kind = name.split(":")[1]
            self.ran.append(kind)
            answer = self.answers.get(kind)
            if isinstance(answer, Exception) and not isinstance(answer, WorkerError):
                raise answer
            if kind == "warm_task":
                answer = 1.0
            elif kind == "screen_task" and answer is None:
                answer = [{"skeleton": s, "dps": 100.0, "value": 100.0} for s in args["skeletons"]]
            elif kind == "optimize_task" and answer is None:
                answer = {**finished(args["skeleton"], 1234.0), "value": 1234.0, "goal": args["goal"], "evals": 1,
                          "state": {"xml": XML, "equipped": {}, "active": {"enemyDistance": {"value": 20}},
                                    "press_choices": {"Arc": 1.0}, "virtual": {}}}
            elif callable(answer):
                answer = answer(args)
            out.append(answer)
        return out


@pytest.fixture
def run(monkeypatch):
    from builder.request.schema import BuildRequest

    monkeypatch.setattr(run_module, "EnginePool", Pool)
    monkeypatch.setattr(run_module, "shopping_list", lambda *a, **k: [])
    monkeypatch.setattr(Pool, "answers", {})
    monkeypatch.setattr(Pool, "made", [])
    request = BuildRequest(class_name="Huntress", ascendancies=["Ritualist"], level=90, main_skill="Explosive Spear",
                           budget={"gear_tier": "endgame"}, objective="boss")
    made = run_module.Run(request, workers=2, seconds=60)
    monkeypatch.setattr(made.ctx.compiled, "checks", [])  # (the requirement rows read real facts: other tests')
    return made


def texts(result: dict) -> list[str]:
    return [row["text"] for row in result["unfinished"]]


def test_a_finish_that_fails_twice_delivers_the_searched_build_scored_as_it_stands(run):
    """TRAIN189A's repro: both tries out of memory. Before: status infeasible, no code."""
    Pool.answers = {"finalize_task": WorkerError(MEMORY), "partial_task": lambda a: finished(a["skeleton"], 1200.0)}
    result = run.execute()
    first, last = Pool.made
    assert first.ran.count("finalize_task") == 2 and first.renewed == 1 and last.ran == ["partial_task"]
    assert first.closed  # (its engines' memory is free before the last try)
    assert result["code"] and result["dps"]["full"] == 1200.0
    assert result["partial"]["stage"] == "search" and "not enough memory" in result["partial"]["why"]
    assert result["notes"][0].startswith("Not finished: ") and "not enough memory" in result["notes"][0]
    assert any(t.startswith("Finish, the whole build") for t in texts(result))


def test_with_no_engine_left_the_code_still_goes_out(run):
    Pool.answers = {"finalize_task": WorkerError(MEMORY), "partial_task": WorkerError(MEMORY)}
    result = run.execute()
    assert codes.decode(result["code"]) == XML and result["dps"]["full"] == 1234.0
    assert result["status"] == "unfinished" and result["feasible"] is None  # (whether the request is met isn't judged)
    assert "requirements weren't checked" in result["reasons"][0]
    from builder.search import play_state

    assert play_state.of_xml(codes.decode(play_state.code_of(result)))["press"] == {"Arc": 1.0}  # (Continue keeps the play)


def test_an_error_that_ends_the_run_delivers_the_searched_build(run, capsys):
    """An error in the finish's own dispatch, not a worker's: before, the run ended with the error alone."""
    Pool.answers = {"finalize_task": RuntimeError("the pool broke"), "partial_task": lambda a: finished(a["skeleton"], 1200.0)}
    result = run.execute()
    assert result["code"] and "the pool broke" in result["partial"]["why"]
    assert "the pool broke" in capsys.readouterr().err


def test_an_error_before_any_build_is_still_raised(run):
    Pool.answers = {"optimize_task": RuntimeError("the pool broke")}
    with pytest.raises(RuntimeError, match="the pool broke"):
        run.execute()


def test_a_report_that_fails_still_gives_the_code(run, monkeypatch):
    Pool.answers = {"finalize_task": lambda a: finished(a["skeleton"], 1300.0), "partial_task": lambda a: finished(a["skeleton"], 1200.0)}
    monkeypatch.setattr(run_module, "checklist", lambda result: 1 / 0)
    result = run.execute()
    assert codes.decode(result["code"]) == XML and "ZeroDivisionError" in result["partial"]["why"]


def test_a_second_try_that_works_is_the_result(run):
    tries = []
    Pool.answers = {"finalize_task": lambda a: tries.append(1) or (WorkerError(MEMORY) if len(tries) == 1
                                                                  else finished(a["skeleton"], 1300.0))}
    result = run.execute()
    assert len(Pool.made) == 1 and Pool.made[0].renewed == 1
    assert result["dps"]["full"] == 1300.0 and "partial" not in result


def test_the_searched_build_is_what_the_starting_build_is_held_against(run):
    """A seeded run whose finish fails: before, the start came back as "the search found nothing better"."""
    run.best = {**finished({"class_name": "Huntress", "ascendancy": "Ritualist", "main_skill": "Arc", "weapon": "Wand",
                          "weapon_sub": None, "offhand": None}, 900.0),
                "state": {"xml": XML}}
    Pool.answers = {"partial_task": lambda a: finished(a["skeleton"], 950.0)}
    start = finished(run.best["skeleton"], 500.0)
    chosen = run.at_least_seed(WorkerError(MEMORY), start)
    assert chosen["dps"] == 950.0 and chosen["partial"]["stage"] == "search"
    assert not any("found nothing better" in n for n in run.notes)


def test_a_gate_reads_an_unfinished_build_as_void():
    assert "not enough memory" in run_module.short_pool({"partial": {"why": "not enough memory"}, "workers": 3, "workers_asked": 3})


def test_the_page_says_the_build_isnt_finished():
    from pathlib import Path

    js = (Path(run_module.__file__).resolve().parents[1] / "web" / "static" / "app.js").read_text(encoding="utf-8")
    assert 'result.partial ? "This build isn\'t finished."' in js


# The engines (builder/pob/pool.py) --------------------------------------------------------------------------------


class Conn:
    """One end of a stand-in worker's pipe: each message sent is answered by `answer`."""

    def __init__(self, answer):
        self.answer, self.waiting, self.closed = answer, [], False

    def send(self, message):
        if message not in (None, pool_module.CANCEL):
            self.waiting.append(self.answer(message))

    def recv(self):
        return self.waiting.pop(0)

    def close(self):
        self.closed = True


class Proc:
    pid = 0

    def kill(self):
        pass

    def join(self, timeout=None):
        pass

    def is_alive(self):
        return False


def stand_in(monkeypatch, starts: list):
    """An EnginePool whose workers are `starts` in turn: a function answering a task, or an error to fail its start with."""
    kinds = iter(starts)
    monkeypatch.setattr(pool_module.slots, "refuse_outside_queue", lambda: None)
    monkeypatch.setattr(pool_module.slots, "free", lambda: None)
    monkeypatch.setattr(pool_module, "wait", lambda conns, timeout=None: [c for c in conns if c.waiting])
    monkeypatch.setattr(pool_module, "process_memory", lambda pid: 0)

    def spawn(self):
        kind = next(kinds)
        if isinstance(kind, OSError):
            raise kind
        conn = Conn(kind if callable(kind) else None)
        conn.boot = kind
        return conn, Proc()

    def receive(conn, proc=None):
        if isinstance(conn.boot, WorkerError):
            raise conn.boot
        return 0.1

    monkeypatch.setattr(EnginePool, "_spawn", spawn)
    monkeypatch.setattr(EnginePool, "_receive", staticmethod(receive))


def fine(message):
    return "ok", f"did {message[1]['n']}"


def full(message):
    return "error", MEMORY


def test_an_engine_out_of_memory_is_replaced_before_its_next_task(monkeypatch):
    """0xe24c4a04 on the second try (TRAIN189A): the engine was still full."""
    stand_in(monkeypatch, [full, fine])
    pool = EnginePool(1)
    first, second = pool.run_tasks([("m:f", {"n": 1}), ("m:f", {"n": 2})])
    assert isinstance(first, WorkerError) and second == "did 2" and pool.replaced == 1


@pytest.mark.parametrize("text", ["LuaError: not enough memory", "MemoryError", "OSError: [WinError -481588220] Windows Error 0xe24c4a04",
                                  "OSError: [WinError 1455] The paging file is too small"])
def test_what_reads_as_out_of_memory(text):
    assert pool_module.out_of_memory(WorkerError(text)) and not pool_module.out_of_memory(WorkerError("KeyError: 'dps'"))


def test_an_engine_that_cant_be_replaced_leaves_its_work_to_the_others(monkeypatch):
    """Before, the replacement's failed start ended the whole run (POE2T36639: 2,300 MB held)."""
    stand_in(monkeypatch, [full, fine, WorkerError("MemoryError"), OSError("[WinError 1455] paging file")])
    pool = EnginePool(2)
    out = pool.run_tasks([("m:f", {"n": n}) for n in range(4)])
    assert isinstance(out[0], WorkerError) and out[1:] == ["did 1", "did 2", "did 3"]


def test_with_every_engine_gone_the_tasks_say_so(monkeypatch):
    stand_in(monkeypatch, [full] + [WorkerError("MemoryError")] * 2)
    pool = EnginePool(1)
    out = pool.run_tasks([("m:f", {"n": 1}), ("m:f", {"n": 2})])
    assert "no PoB engine could be started" in str(out[1])
    assert "no PoB engine could be started" in str(pool.run_tasks([("m:f", {"n": 3})])[0])


def test_a_pool_starts_with_the_engines_that_can(monkeypatch):
    stand_in(monkeypatch, [fine, WorkerError("MemoryError"), fine, WorkerError("MemoryError")])
    pool = EnginePool(3)
    assert pool.size == 2 and "MemoryError" in pool.start_error
    assert pool.run_tasks([("m:f", {"n": 1})]) == ["did 1"]
    stand_in(monkeypatch, [WorkerError("ImportError: no PoB")] * 2)
    with pytest.raises(WorkerError, match="no PoB"):
        EnginePool(2)


def test_renew_ends_every_engine_and_boots_one(monkeypatch):
    stand_in(monkeypatch, [full, fine, fine])
    pool = EnginePool(2)
    old = list(pool._conns)
    assert pool.renew(1) == 1 == pool.size and all(c.closed for c in old)
    assert pool.run_tasks([("m:f", {"n": 7})]) == ["did 7"] and pool.replaced == 0


@pytest.mark.parametrize("started, engine_left", [("from_seed", True), ("from_seed", False), ("start_build", True), (None, True)])
def test_a_crashed_continue_says_it_was_not_compared(run, capsys, started, engine_left):
    """(MECHR62, AUDIT108 A67-537) Before: `floor` None, which the page reads as compared with the build it started from."""
    if started:
        setattr(run, started, True if started == "from_seed" else {"request": {}})
    Pool.answers = {"finalize_task": RuntimeError("the pool broke"),
                    "partial_task": (lambda a: finished(a["skeleton"], 1200.0)) if engine_left else WorkerError(MEMORY)}
    result = run.execute()
    assert result["code"] and result["partial"]
    if started:
        assert result["floor"]["compared"] is False and "ended before" in result["floor"]["why"]
        assert sum(n.startswith("NOT COMPARED with your starting build") for n in result["notes"]) == 1
    else:
        assert result["floor"] is None and not any("NOT COMPARED" in n for n in result["notes"])


def test_an_unscored_builds_code_keeps_its_whole_play(run):
    """(MECHR62) The search's state goes out as it was played, not only its press rates."""
    from builder.search import play_state

    play = {"distance": 2.0, "remnant_press": {"Snap": 0.5}, "press": {"Arc": 1.0}, "raised_taps": False}
    state = {"xml": XML, "equipped": {}, "active": {}, "press_choices": {"Arc": 1.0}, "virtual": {}, "play": play}
    Pool.answers = {"finalize_task": WorkerError(MEMORY), "partial_task": WorkerError(MEMORY),
                    "optimize_task": lambda a: {**finished(a["skeleton"], 1234.0), "value": 1234.0, "goal": a["goal"],
                                                "evals": 1, "state": state}}
    result = run.execute()
    assert play_state.of_xml(codes.decode(play_state.code_of(result))) == play


def test_an_unfinished_builds_code_holds_the_quest_rewards():
    """(MECHR62, AUDIT108 A67-538) As finalize_task's: quest_rewards.for_user before codes.user_code."""
    import inspect

    from builder.search import inner

    for task in (partial_build.partial_task, inner.finalize_task):
        source = inspect.getsource(task)
        assert "quest_rewards.for_user(build, xml)" in source
        assert source.index("play_state.write(") < source.index("quest_rewards.for_user(build, xml)")
