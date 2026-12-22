"""Optimizer runs for the web page: one at a time, in a background thread, with an event log the
page polls and a result saved under data/results/.

A run can take edits to its request while it is going (`RunManager.update`): the search in progress
is stopped with its best build kept, and a new search with the edited request starts from that
build's PoB code for the time that is left. The page sees one run throughout, with one event log
and one saved result, which reflects the latest request.

(UI10, FRESH_AUDIT A1 / A2, 21 Dec) A "Continue" or "Optimize this part only" run keeps what makes it one through every
edit: its part, the build it started from and the never-worse floor (`edited`, `at_least_start`). And a search that
crashes, or ends without a build, after an edit never costs the build found before it (`_rescued`).

(UI10, the manager 21 Dec 23:09) A build finished once in this server isn't finished again to be compared: its score is kept
(known_build.Known) and judged against the edited request, unless the edit changes what the score is made of. Where the
engine must score it, the finished result waits for that a bounded time only (Run.finish) and says so.
"""

from __future__ import annotations

import copy
import json
import threading
import time
import traceback
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from builder import settings
from builder.data import DATA_ROOT
from builder.request.schema import BuildRequest, Origin, origin_items, weapon_set_points

RESULTS_DIR = DATA_ROOT / "results"
# A search needs a little time to probe and finalize: an edit near the end of a run still gets this
MIN_CONTINUE_SECONDS = 45.0
# Fields that change nothing about the search
INERT_FIELDS = {"name", "notes"}
CARRIED = "the best build carried over from before the edit"
SCORES = "_scores"  # web_run's result: {"seed" / "start" / "best": known_build.Known}, taken out by the RunManager
KEPT_SCORES = 4  # results whose score a RunManager keeps in memory (a whole finished build each)
BEFORE_EDIT = "(this run, before your edit)"  # (gear.seed_item_label: "kept from your earlier result (this run, ...)")


def changed_fields(old: BuildRequest, new: BuildRequest) -> list[str]:
    """The request's fields an edit changed, apart from the name and notes."""
    before, after = old.model_dump(mode="json"), new.model_dump(mode="json")
    return [key for key in after if key not in INERT_FIELDS and before.get(key) != after[key]]


def is_held(request: BuildRequest) -> bool:
    """A run made from a build ("Continue the whole build", "Optimize this part only"): its request names what it came from."""
    return request.focus is not None or request.origin is not None


class EditRefused(ValueError):
    """An edit this run can't take; the message says why, in the page's words."""


def edited(current: BuildRequest, form: BuildRequest, was: BuildRequest | None = None) -> BuildRequest:
    """(UI10, A1) The run's request with an edit of the form applied. `form`: the whole form now; `was`: the form as the
    run last had it. With `was`, only the fields that differ between the two are taken, so what the form shows
    differently from the run (a Continue run's own minutes, its name, its starting build) is no edit. Without it (an
    older page, a direct caller) the form is the request, as before.

    A Continue / one-part run keeps its focus, origin and starting build (seed_code): the form doesn't send them, and
    taking that for "none" restarted the run as a whole-build search and threw the build away. Asking for others is
    refused, never half done."""
    if was is None:
        merged = form.model_dump(mode="json")
        asked = {key for key in ("focus", "origin", "seed_code") if merged[key] is not None
                 and merged[key] != current.model_dump(mode="json")[key]}
    else:
        before, after, merged = was.model_dump(mode="json"), form.model_dump(mode="json"), current.model_dump(mode="json")
        changed = [key for key in after if before.get(key) != after[key]]
        merged.update({key: after[key] for key in changed})
        asked = set(changed) & {"focus", "origin", "seed_code"}
    if is_held(current):
        if "seed_code" in asked:
            raise EditRefused("this run improves the build it started from, so it can't switch to another PoB code. Stop it "
                              "(it keeps its best build), then press Optimize")
        if "focus" in asked:
            raise EditRefused("this run was started to optimize one part, or the whole build, and that can't change while "
                              "it goes. Stop it (it keeps its best build), then start the other one")
        own = current.model_dump(mode="json")
        merged.update({key: own[key] for key in ("focus", "origin", "seed_code")})
    return BuildRequest.model_validate(merged)


_web_run_class = None


def web_run(request: BuildRequest, **kwargs):
    """builder.search.run.optimize, with each new best build's PoB file reported in a `best_build`
    event, for the page's live summary. (A subclass, so the optimizer itself stays untouched.)"""
    global _web_run_class
    if _web_run_class is None:
        from builder.search.known_build import Known, broken, judged
        from builder.search.run import Run

        class WebRun(Run):
            # (UI10, A1) `web_run`'s `start`: the build a Continue / one-part run began with, before an edit; and its
            # `known`: the score of the build this search starts from (its seed code), if this server has one
            start_build: dict | None = None
            seed_known = None
            seed_judged = start_judged = None  # those two scores as this request judges them (known_build.judged)

            def floor_task(self):
                task = super().floor_task()
                if task is not None:
                    found = judged(self.seed_known, self)
                    # (one that breaks the edited request, a banned item in it, is loaded without that by the engine)
                    self.seed_judged = found if found is not None and not broken(found, self) else None
                return None if self.seed_judged is not None else task

            def more_floors(self):
                if self.start_build is None:
                    return {}
                self.start_judged = judged(self.start_build.get("known"), self)
                if self.start_judged is not None or self.should_cancel():  # (ended already: nobody waits for it)
                    return {}
                payload = {**self.payload, "request": {**self.payload["request"], **self.start_build["request"]}}
                return {"start": ("builder.search.focus:code_finalize_task", {"payload": payload})}

            def at_least_seed(self, final, seed_final):
                """(UI10, A1) After an edit the search's own floor is the best build so far, which was judged under the
                settings before the edit. The page promises a Continue / one-part run never returns less than the build
                it STARTED from: that one is a floor too, as the edited request scores it (`at_least_start`)."""
                reused = seed_final is None and self.seed_judged is not None
                if reused:
                    seed_final = self.seed_judged
                chosen = super().at_least_seed(final, seed_final)
                if reused:
                    self.floor_check["reused"] = True
                start = None
                if self.start_build is not None:
                    start = self.start_judged or getattr(self, "floor_finals", {}).get("start")
                    chosen = at_least_start(self, chosen, start)
                # (copies: Run.result writes its labels into the delivered one)
                self.scores = {name: Known(self.request, self.ctx.compiled, copy.deepcopy(build)) for name, build in
                               (("seed", seed_final), ("start", start), ("best", chosen))
                               if isinstance(build, dict) and "facts" in build}
                return chosen

            def _record(self, results):
                before = self.best
                good = super()._record(results)
                best = self.best
                state = (best or {}).get("state") or {}
                if best is not before and state.get("xml"):
                    self.emit("best_build", skeleton=best["label"], dps=best["dps"], clear=best.get("clear"),
                              value=best.get("value"), deficits=[d["label"] for d in best["deficits"]], xml=state["xml"])
                return good

        _web_run_class = WebRun
    start, known = kwargs.pop("start", None), kwargs.pop("known", None)
    run = _web_run_class(request, **kwargs)
    run.start_build = start  # (UI10, A1) {"request": {seed_code, origin}, "known": Known | None}, or None
    run.seed_known = known
    result = run.execute()
    if getattr(run, "scores", None):
        result[SCORES] = run.scores  # (the RunManager takes it out again: it is no part of the result)
    return result


def at_least_start(run, chosen, start):
    """(UI10, A1; WebRun.at_least_seed) `chosen` (what the search would deliver), or `start`, the build the run started
    from as the edited request scores it, when that one ranks higher (fewer requirements short, then the goal). One that
    the edited request rules out, or that has no score (yet), leaves `chosen`, and a note says so."""
    from builder.pob.pool import GaveUp, WorkerError
    from builder.search.known_build import broken

    def says(**told) -> None:
        run.floor_check = {**(getattr(run, "floor_check", None) or {}), "start": told}

    def unfit(why: str) -> None:
        says(compared=False, why=why)
        run.notes.append(f"The build you started from couldn't be compared under your edited request ({why}); it is still in "
                         "its saved result.")

    failed = isinstance(chosen, WorkerError)
    if start is None or isinstance(start, GaveUp):
        says(**run.not_compared("the build you started from (it is still in its saved result)"))
        return chosen
    if isinstance(start, WorkerError):
        unfit("it failed to load or to finish")
        return chosen
    if start.get("ruled_out") is not None:
        unfit("; ".join(start["ruled_out"]) or "it doesn't fit")
        return chosen
    breaks = broken(start, run)
    if not failed:  # (what the delivered build breaks too rules neither out)
        breaks = {label: why for label, why in breaks.items() if label not in broken(chosen, run)}
        if breaks:
            unfit("it doesn't meet it: " + "; ".join(f"{label}: {why}" for label, why in breaks.items()))
            return chosen
    kept = failed or run.floor_key(start) < run.floor_key(chosen)
    says(compared=True, reused=run.start_judged is start, kept=kept, dps=start["dps"], key=list(run.floor_key(start)),
         searched_dps=None if failed else chosen["dps"], searched_key=None if failed else list(run.floor_key(chosen)))
    if not kept:
        return chosen
    run.notes.insert(0, f"Under your edited request nothing beat the build you started from ({start['dps']:,.0f} DPS under "
                        "it), so that build is delivered as it was." + (
                            " It doesn't meet the edited request either: " + "; ".join(
                                f"{label}: {why}" for label, why in breaks.items()) + "." if breaks else ""))
    start["floor_kept"] = True
    return start


def start_compared(result: dict) -> bool:
    """Whether a search's result was held against the build its run started from (Run's `floor`; at_least_start's)."""
    floor = result.get("floor") or {}
    return (floor.get("start") or floor).get("compared", True)


@dataclass
class Leg:
    """One search of a run, ended by an edit: the request it was for, its result, and whether it began from a carried build."""
    request: BuildRequest
    result: dict
    carrying: bool = False
    known: Any = None  # (known_build.Known) the score of the build it delivered, for the search that goes on from it


@dataclass
class RunRecord:
    id: int
    request: BuildRequest  # the latest request, edits included
    request_id: int | None
    status: str = "running"  # running / done / cancelled / error
    events: list[dict] = field(default_factory=list)
    result: dict | None = None
    error: str | None = None
    cancel: bool = False
    started: float = field(default_factory=time.time)
    total_seconds: float = 0.0  # the search time, counted from `started`
    segment_end: float = 0.0  # when the search in progress ends, counted from `started`
    extended: bool = False  # the search time was raised: continue when the search in progress ends
    pending: BuildRequest | None = None  # an edit waiting for the search in progress to stop
    closing: bool = False  # the last search is over: edits can no longer be applied
    restarts: int = 0
    # (UI10, A1) a Continue / one-part run: the request the build came from, as the form shows it (matches_form)
    source: BuildRequest | None = None
    known_start: Any = None  # (known_build.Known) the score of the build it began with, once this server has one
    synopsis: dict | None = None  # the best build so far, summarized for the page
    synopsis_job: dict | None = None
    synopsis_thread: threading.Thread | None = None

    def view(self, since: int = 0) -> dict:
        return {
            "id": self.id, "status": self.status, "request_id": self.request_id, "name": self.request.name,
            "started": self.started, "seconds": self.total_seconds, "events": self.events[since:],
            "next": len(self.events), "result": self.result if self.status != "running" else None, "error": self.error,
            "request": self.request.model_dump(mode="json"), "restarts": self.restarts, "synopsis": self.synopsis,
            # (UI8; UIBREAK1 F25, additive) Stop was pressed (in any tab): every view says it's stopping
            "stopping": self.status == "running" and self.cancel,
        }


class RunManager:
    def __init__(self, prices, summarize: Callable[[str], dict] | None = None) -> None:
        """`summarize` turns a build's PoB XML into the facts the live summary shows."""
        self.prices = prices
        self.summarize = summarize
        self.runs: dict[int, RunRecord] = {}
        # (UI10) the scores of the last results saved here, by file name: a Continue from one is held against it at once
        self.finished: dict[str, Any] = {}
        self.lock = threading.Lock()
        self.next_id = 1

    def current(self) -> RunRecord | None:
        return self.runs.get(self.next_id - 1)

    def start(self, request: BuildRequest, request_id: int | None = None, seconds: float | None = None,
              source: BuildRequest | None = None) -> RunRecord:
        with self.lock:
            running = self.current()
            if running and running.status == "running":
                raise RuntimeError("a run is already in progress")
            record = RunRecord(self.next_id, request, request_id, source=source)
            record.total_seconds = seconds if seconds is not None else request.effort_minutes * 60.0
            if source is not None and request.origin is not None:  # (app.continue_run: the build is that result's own)
                record.known_start = self.finished.get(request.origin.result)
            self.runs[record.id] = record
            self.next_id += 1
        threading.Thread(target=self._execute, args=(record,), daemon=True).start()
        return record

    # Edits while running ------------------------------------------------------------------------

    def form_differs(self, run_id: int, form: BuildRequest) -> list[str]:
        """(UI10, A1) The fields in which the form shows another request than the run's: [] means its edits may reach the
        run (live.js). What a Continue / one-part run brings itself is no difference: its part and origin, its search
        time, and its starting build where the form shows none, that build, or the code the build's own request had."""
        record = self.runs.get(run_id)
        if record is None:
            raise KeyError(run_id)
        differs = changed_fields(record.request, form)
        if weapon_set_points(record.request) == weapon_set_points(form):  # (None: the rules decide; the form's box says which)
            differs = [key for key in differs if key != "extra_weapon_set_points"]
        if not is_held(record.request):
            return differs
        own = {None, record.request.seed_code, record.source.seed_code if record.source else None}
        fine = {"origin", "effort_minutes"}
        if form.seed_code in own:
            fine.add("seed_code")
        if form.focus is None:
            fine.add("focus")
        return [key for key in differs if key not in fine]

    def update(self, run_id: int, request: BuildRequest, was: BuildRequest | None = None) -> dict:
        """Apply an edited request to a run in progress: {"restarting": bool, "changed": [fields]}.
        The search in progress stops (keeping its best build) and the next one picks the edit up. `was`: `edited`."""
        with self.lock:
            record = self.runs.get(run_id)
            if record is None:
                raise KeyError(run_id)
            if record.status != "running" or record.closing or record.cancel:
                raise RuntimeError("that run has finished or is stopping, so it can't take changes")
            request = edited(record.request, request, was)
            changed = changed_fields(record.request, request)
            record.request = request  # the result reflects the latest request, name and notes included
            if not changed:
                return {"restarting": False, "changed": []}
            if "effort_minutes" in changed:
                record.total_seconds = request.effort_minutes * 60.0
            if changed == ["effort_minutes"] and record.total_seconds >= record.segment_end:
                # More time and nothing else: no need to stop anything; the search continues when this one ends
                record.extended = record.total_seconds - record.segment_end >= MIN_CONTINUE_SECONDS
                return {"restarting": False, "changed": changed, "extended": record.extended}
            record.pending = request
            self._note(record, "status", "Request changed: stopping the search step in progress, "
                                         "keeping its best build, to continue with the new settings")
            return {"restarting": True, "changed": changed}

    @staticmethod
    def _note(record: RunRecord, kind: str, message: str, **extra) -> None:
        record.events.append({"kind": kind, "t": round(time.time() - record.started, 2), "message": message, **extra})

    def _emit(self, record: RunRecord, offset: float, carrying: bool = False) -> Callable[[dict], None]:
        """The event sink of one search: its times count from the start of the whole run."""
        def emit(event: dict) -> None:
            event = {**event, "t": round(event["t"] + offset, 2)}
            if carrying:  # the optimizer calls a seed "your PoB code"; here it is the build carried over
                for key in ("message", "skeleton"):
                    if isinstance(event.get(key), str):
                        event[key] = event[key].replace("your PoB code", "the carried-over build")
                if "labels" in event:
                    event["labels"] = [label.replace("your PoB code", "the carried-over build") for label in event["labels"]]
            if event["kind"] == "best_build":
                self._summarize_later(record, event)  # carries a whole PoB file, so it stays out of the log
            else:
                record.events.append(event)
        return emit

    # The live summary of the best build so far ----------------------------------------------------

    def _summarize_later(self, record: RunRecord, event: dict) -> None:
        record.synopsis_job = event
        if record.synopsis_thread is None or not record.synopsis_thread.is_alive():
            record.synopsis_thread = threading.Thread(target=self._summarize_loop, args=(record,), daemon=True)
            record.synopsis_thread.start()

    def _summarize_loop(self, record: RunRecord) -> None:
        while (event := record.synopsis_job) is not None:
            record.synopsis_job = None
            summary = {key: event[key] for key in ("skeleton", "dps", "clear", "value", "deficits", "t")}
            try:
                if self.summarize is not None:
                    summary.update(self.summarize(event["xml"]))
            except Exception as error:  # the DPS line still shows without PoB's numbers
                summary["error"] = f"{type(error).__name__}: {str(error)[:200]}"
            record.synopsis = summary  # replaced whole, so the page never sees half of one build and half of another

    # The run ------------------------------------------------------------------------------------

    def _execute(self, record: RunRecord) -> None:
        try:
            self._search(record)
        except Exception:
            record.error = traceback.format_exc()
            record.status = "error"

    def _search(self, record: RunRecord) -> None:
        ran = record.request  # the request the search in progress was started for
        request = ran  # ... and what it runs: that, or with the build carried over as its seed code
        first = ran  # (UI10, A1) the request the run began with: a Continue / one-part run's starting build
        carrying = False
        crash: BaseException | None = None
        stopped: list[Leg] = []  # the searches an edit ended early
        known = record.known_start  # the score of the build the search in progress starts from
        while True:
            try:
                prices = self.prices.table(request.league, refresh=False)
            except Exception as error:
                prices = None
                self._note(record, "status", f"No price data ({error}); uniques can't be priced")
            offset = time.time() - record.started
            seconds = record.total_seconds - offset
            if stopped:
                seconds = max(seconds, MIN_CONTINUE_SECONDS)
                record.total_seconds = max(record.total_seconds, offset + seconds)
            record.segment_end = offset + seconds
            floors: dict = {"known": known} if known is not None else {}
            if carrying and is_held(first) and (changed_fields(first, ran) not in ([], ["effort_minutes"])
                                                or not all(start_compared(leg.result) for leg in stopped)):
                # (UI10, A1) the edit can change how builds rank, so the starting build is judged under it too; so it is
                # when a search ended before it was held against it
                own = first.model_dump(mode="json")
                floors["start"] = {"request": {"seed_code": own["seed_code"], "origin": own["origin"]},
                                   "known": record.known_start}
            try:
                # Read the worker setting per search, so a change on the page applies to the next one
                result = web_run(request, prices=prices, workers=settings.workers(), seconds=seconds,
                                 on_event=self._emit(record, offset, carrying),
                                 should_cancel=lambda: record.cancel or record.pending is not None, **floors)
            except Exception as error:
                if not any(leg.result.get("code") for leg in stopped):
                    raise
                crash, result = error, {}  # (UI10, A2) the build found before the edit is delivered, below
                record.error = traceback.format_exc()
            scores = result.pop(SCORES, None) or {}
            began = scores.get("start") or (scores.get("seed") if request.seed_code == first.seed_code else None)
            record.known_start = began or record.known_start
            with self.lock:
                remaining = record.total_seconds - (time.time() - record.started)
                follow = None if record.cancel else record.pending
                if follow is not None and remaining < MIN_CONTINUE_SECONDS and changed_fields(ran, follow) == ["effort_minutes"]:
                    follow = None  # the search time was cut and nothing else changed: this search's result is the answer
                elif (follow is None and record.extended and not record.cancel and crash is None
                      and remaining >= MIN_CONTINUE_SECONDS):
                    follow = record.request  # the search time was raised: carry on for the time added
                record.pending, record.extended = None, False
                record.closing = follow is None
            if follow is None:
                break
            if crash is not None:  # (another edit was waiting: the run goes on with it, from the best build so far)
                self._note(record, "status", f"The search failed ({type(crash).__name__}: {str(crash).strip()[:200]}); going "
                                             "on with your next edit")
                crash = record.error = None
            stopped.append(Leg(ran, result, carrying, scores.get("best")))
            record.restarts += 1
            changed = changed_fields(ran, follow)
            # (UI10, A1 / A2) the best build so far: this search's, or an earlier one's when this one was stopped before
            # it had any (two edits in a row)
            best = next((leg for leg in reversed(stopped) if leg.result.get("code")), None)
            code = best.result["code"] if best else None
            # A PoB code the user changed in the form wins over the build the search had found
            carrying = bool(code) and "seed_code" not in changed
            request = self._carry(follow, best.result) if carrying else follow
            known = best.known if carrying else record.known_start if follow.seed_code == first.seed_code else None
            ran = follow
            self._note(record, "restart", (
                "Request changed: the search continued from its best build so far with the new settings"
                if carrying else "Request changed: the search restarted " + (
                    "from the build it started with, " if is_held(follow) else "") + "with the new settings"
                + (" (it had no build to carry over yet)" if not code else "")), changed=changed)
        evaluations = sum(r.get("evaluations", 0) for r in [*(leg.result for leg in stopped), result])
        kept = next((leg for leg in reversed(stopped) if leg.result.get("code")), None)
        if kept is not None and not result.get("code"):
            result, carrying = self._rescued(record, ran, result, kept, crash), kept.carrying
        else:
            result["request"] = record.request.model_dump(mode="json")
        if stopped:
            self._merge(record, result, evaluations, len(stopped), carrying)
        record.result = result
        self._save(record)
        if (score := kept.known if result.get("rescued") else scores.get("best")) is not None:
            self.finished[result["saved_as"]] = score
            for old in list(self.finished)[:-KEPT_SCORES]:
                del self.finished[old]
        record.status = "error" if crash is not None else "cancelled" if record.cancel else "done"

    @staticmethod
    def _carry(follow: BuildRequest, best: dict) -> BuildRequest:
        """The edited request with the best build so far as its seed. (UI10, A1) A Continue / one-part run's origin names
        that build's central skill and items, as a new Continue from it would (app.continued_request): with the first
        build's central skill the search refused a carried build whose central skill had changed ("your PoB code has no
        ... to keep as the main skill"), and the floor went with it.

        (UI10, 21 Dec) An ordinary run gets an origin for the restarted search too, naming the items alone (no central
        skill: the search chooses as before). Without it gear.seed_item_label read every rare the search itself had bought
        as the user's own, at price 0, so after any edit the budget no longer counted them."""
        update: dict = {"seed_code": best["code"]}
        if follow.origin is not None:
            central = (best.get("skeleton") or {}).get("main_skill")
            update["origin"] = follow.origin.model_copy(update={
                "central_skill": central or follow.origin.central_skill,
                "items": origin_items(best) or follow.origin.items})
        else:
            update["origin"] = Origin(kind="continue", result=BEFORE_EDIT, items=origin_items(best))
        return follow.model_copy(update=update)

    def _rescued(self, record: RunRecord, ran: BuildRequest, ended: dict, kept: Leg, crash: BaseException | None) -> dict:
        """(UI10, A2; THE USER's rule: partial beats empty) The last search of an edited run gave no build (it crashed,
        was stopped too early, or found none under the new settings): the best build found before the edit is the
        result. It says so first, keeps the request it was searched with (its requirement rows are that request's) and
        names what the edit changed; `rescued` carries the same for the page."""
        changed = changed_fields(kept.request, ran)
        if crash is not None:
            why = f"the search failed after your edit ({type(crash).__name__}: {str(crash).strip()[:300] or 'no message'})"
        elif record.cancel or ended.get("status") == "stopped":
            why = "the search was stopped before it had a build under your edited settings"
        else:
            reasons = "; ".join(str(r) for r in ended.get("reasons") or []) or "no reason given"
            why = f"the search found no build under your edited settings ({reasons})"
        note = (f"WARNING: {why}. This is the best build found before that edit, searched with the settings from before it"
                + (f" (not applied: {', '.join(changed)})" if changed else "") + ".")
        result = dict(kept.result)
        request = kept.request.model_copy(update={"name": record.request.name, "notes": record.request.notes})
        result.update(request=request.model_dump(mode="json"), notes=[note, *(kept.result.get("notes") or [])],
                      rescued={"why": why, "changed": changed, "crashed": crash is not None,
                               "status": ended.get("status"), "reasons": ended.get("reasons") or []})
        self._note(record, "status", f"{why[0].upper()}{why[1:]}: the best build found before that edit is delivered")
        return result

    @staticmethod
    def _merge(record: RunRecord, result: dict, evaluations: int, count: int, carrying: bool) -> None:
        """One result for a run `count` edits split into several searches: totals over all of them, and the notes about a
        seed describing the carried-over build instead of a PoB code the user gave."""
        elapsed = time.time() - record.started
        result.update(evaluations=evaluations, seconds=round(elapsed, 1),
                      evals_per_second=round(evaluations / elapsed) if elapsed > 0 else 0)
        notes = result.setdefault("notes", [])
        if carrying:
            def relabel(text: str) -> str:
                return (text.replace("Your PoB code", CARRIED.capitalize()).replace("your PoB code", CARRIED)
                        .replace("your starting build", CARRIED))

            notes[:] = [relabel(n) for n in notes]
            if isinstance(result.get("label"), str):
                result["label"] = relabel(result["label"])
            for probe in result.get("probes") or []:
                probe["skeleton"] = relabel(probe["skeleton"])
        if result.get("rescued"):  # (UI10, A2: its first note says which settings the build was searched with)
            return
        notes.append(f"The request was edited {count} time{'s' if count != 1 else ''} while the search ran. Each time, the "
                     "search stopped, kept its best build and continued from it with the new settings, so the evaluations "
                     "and seconds above add up all the searches, and the skeleton table covers the last one.")

    def _save(self, record: RunRecord) -> None:
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        path = RESULTS_DIR / f"{stamp}-run{record.id}.json"
        path.write_text(json.dumps(record.result, indent=1, default=str), encoding="utf-8")
        record.result["saved_as"] = path.name
