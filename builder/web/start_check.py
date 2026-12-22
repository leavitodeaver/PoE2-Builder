"""(UI10; the manager 22 Dec 02:14 (1)) The build a run starts from, scored EARLY: on one PoB engine of its own, from the
moment the search begins.

A Continue or one-part run promises never to return less than the build it started from, so that build is finished too
(focus.code_finalize_task). On THE USER's Monk that takes longer than the search's own finish, so beside the finish it was
never ready in the 30 s the result waits for it (POE2T18954: "NOT COMPARED"). Here it has the whole search and the finish to
get done, with no time limit of its own, so its score is never cut short; the wait after the result stays as the last resort
(Run.finish). Its engine is one of those the user asked for, and joins the search when the score is done (EnginePool.adopt).

It belongs to the run, not to one of its searches: an edit to what is ASKED of a build changes no score
(known_build.JUDGED), so the score goes on through it. Any other edit starts it again under the new request. With one engine
there is none to spare: the build is scored after the result, inside the wait, as before."""

from __future__ import annotations

import threading
import traceback
from typing import Any

from builder import clock
from builder.search.known_build import Known, same_score

TASK = "builder.search.focus:code_finalize_task"
WAITING, RUNNING, DONE, FAILED = "waiting", "running", "done", "failed"


class Check:
    """One build being scored, for the request of the search that asked (`run`)."""

    def __init__(self, run: Any, payload: dict) -> None:
        self.payload: dict | None = payload
        self.code = payload["request"]["seed_code"]
        self.request, self.compiled, self.budget = run.request, run.ctx.compiled, run.ctx.budget
        # (what the build does as it is; a one-part run's start is finished just as its result is: run.focus_report)
        self.score_only = run.request.focus is None
        self.state, self.dropped = WAITING, False
        self.final: Any = None  # finalize_task's result, {"ruled_out": why}, or a WorkerError
        self.seconds: float | None = None
        self.begun: float | None = None

    @property
    def running_for(self) -> float:
        """Seconds since its scoring began (0: not yet)."""
        return 0.0 if self.begun is None else clock.now() - self.begun

    @property
    def over(self) -> bool:
        return self.state in (DONE, FAILED)

    def fits(self, code: str | None, request: Any) -> bool:
        """Whether this is the score of that build's code under that request."""
        return not self.dropped and code == self.code and same_score(self.request, request)

    @property
    def known(self) -> Known | None:
        if self.state == DONE and "facts" in self.final:
            return Known(self.request, self.compiled, self.budget, self.final)
        return None


class StartCheck:
    """The engine beside a run's search, and what it scored."""

    def __init__(self) -> None:
        self.lock = threading.RLock()
        self.checks: list[Check] = []
        self.pool: Any = None  # (its one engine, once booted; the thread's while that runs)
        self.thread: threading.Thread | None = None
        self.closed = False

    def find(self, code: str | None, request: Any) -> Check | None:
        with self.lock:
            return next((c for c in reversed(self.checks) if c.fits(code, request)), None)

    def want(self, run: Any, payload: dict) -> Check:
        """The score of the payload's build under the run's request: one already made or under way, else begun now. Any
        other still under way is dropped: no search asks for it any more."""
        with self.lock:
            check = self.find(payload["request"]["seed_code"], run.request)
            self.drop(but=check)
            if check is None:
                check = Check(run, payload)
                self.checks.append(check)
                if self.thread is None:
                    self.thread = threading.Thread(target=self._work, daemon=True)
                    self.thread.start()
            return check

    def drop(self, but: Check | None = None) -> None:
        with self.lock:
            for check in self.checks:
                check.dropped = check.dropped or (check is not but and not check.over)

    @property
    def has_engine(self) -> bool:
        """Whether one of the user's engines is here, not with the search."""
        return self.thread is not None or (self.pool is not None and bool(self.pool._conns))

    def news(self) -> str:
        """What became of the last score, for the run's log."""
        with self.lock:
            check = self.checks[-1] if self.checks else None
        if check is not None and check.known is not None:
            return f"Your starting build is scored: {check.final['dps']:,.0f} DPS, in {check.seconds:.0f} s"
        return "Your starting build couldn't be scored early"

    def release(self) -> Any:
        """The engine (its pool), once nothing here needs it; None before, and when it is gone already."""
        with self.lock:
            if self.thread is not None:
                return None
            pool, self.pool = self.pool, None
            return pool

    def close(self) -> None:
        """The run is over: whatever still runs here is ended."""
        with self.lock:
            self.closed = True
            thread = self.thread
        if thread is not None:
            thread.join(timeout=20)
        if (pool := self.release()) is not None:
            pool.close()

    def _next(self) -> Check | None:
        with self.lock:
            check = None if self.closed else next((c for c in self.checks if c.state == WAITING and not c.dropped), None)
            if check is None:
                self.thread = None  # (under the lock: `want` starts another, `release` may take the engine)
            else:
                check.state = RUNNING
            return check

    def _work(self) -> None:
        from builder.pob import pool as pools

        while (check := self._next()) is not None:
            check.begun = started = clock.now()
            try:
                if self.pool is None:
                    self.pool = pools.EnginePool(1)
                # (a spare task: dropped, its engine is ended at once, wherever the score is)
                found, = self.pool.run_tasks([(TASK, {"payload": check.payload, "score_only": check.score_only})], spare=[0],
                                             give_up=lambda waited, results: check.dropped or self.closed)
            except Exception:  # (no engine to be had: the finish scores the build itself)
                found = pools.WorkerError(traceback.format_exc())
            with self.lock:
                check.final, check.seconds, check.payload = found, round(clock.now() - started, 1), None
                check.state = DONE if isinstance(found, dict) else FAILED
