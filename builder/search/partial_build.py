"""(SEARCHB46 row 1; THE USER's rule: a partial build beats an empty one, always) What a run delivers when a step it needs
fails: the best build it had found, labelled with what didn't finish.

Before, a finish that failed twice (its engine out of memory, or silent) ended the run as "infeasible" with no code,
although the searches held a build (TRAIN189A: POE2T36638 / 36639 on main and the train; earlier POE2T16279, POE2T20682).
So did an error anywhere else in the run (UI10's handover: "a crash of a first, unedited search still ends with only the
error"). Now, in order:
1. the finish's second try gets a fresh engine, the idle engines' memory freed (`fresh_engine`);
2. if that fails too, the found build is scored as it stands and exported by `partial_task`, on one fresh engine: none
   of the finish's searches, so its number is real and its requirements are checked;
3. if no engine can do even that, the build's PoB code is written from the search's own copy, with the DPS read while
   searching (`bare_result`: status "unfinished", its requirements not judged).
The build: the best the searches found, else the best the skill screen set up (`note_screened`)."""
from __future__ import annotations

import functools
import sys
import traceback
from collections.abc import Callable
from typing import Any

from builder.pob import codes
from builder.pob.pool import WorkerError, out_of_memory
from builder.search import play_state, quest_choices, squire_gear, unfinished

SETTLE_SECONDS = 60.0  # `partial_task` settles the build to rest for at most this long (a time budget, LOW)
SEARCH, SCREEN = "search", "screen"


def found_build(run: Any) -> tuple[dict, str] | None:
    """The build to deliver, as the task that made it returned it (its "state" with the PoB XML), and the stage it is from."""
    best = getattr(run, "best", None)
    if best and (best.get("state") or {}).get("xml"):
        return best, SEARCH
    screened = getattr(run, "screened_build", None)
    # (an edit restarts the search: a setup from the screen is no build to hold the next one to. runs.EDIT, UI10)
    if screened and run.should_cancel() != "edit":
        return screened, SCREEN
    return None


def keep_best(search: Any, results: list[dict]) -> None:
    """In the screen's worker: the setup just screened (the last of `results`) carries its build ("build") if it deals
    damage and scores best of the task's. Read without the pool's report: after a stop that raises on every call."""
    entry, kept = results[-1], next((r for r in results[:-1] if r.get("build")), None)
    if entry.get("dps", 0.0) <= 0 or (kept is not None and entry["score"] <= kept["score"]):
        return
    report, search.build.report = getattr(search.build, "report", None), None
    try:
        entry["build"] = {**search.summary(), "state": search.state()}
    except Exception:  # noqa: BLE001  (its reading still ranks the skill; only the build to fall back on is missing)
        return
    finally:
        search.build.report = report
    if kept is not None:
        kept.pop("build")


def note_screened(run: Any, chunk: Any) -> None:
    """In the run: keep the best damaging setup the skill screen has built so far (`keep_best`), by the search's score."""
    for entry in chunk if isinstance(chunk, list) else []:
        made = entry.pop("build", None)
        if made and (made.get("state") or {}).get("xml") and made["dps"] > 0:
            kept = getattr(run, "screened_build", None)
            if kept is None or made["score"] > kept["score"]:
                run.screened_build = made


def fresh_engine(pool: Any) -> bool:
    """A failed finish's second try runs on one engine booted for it. False: none starts (then the try is left out)."""
    renew = getattr(pool, "renew", None)  # (a stand-in pool in a test has none)
    return True if renew is None else renew(1) > 0


def partial_task(engine: Any, report: Any, payload: dict, skeleton: dict, state: dict) -> dict:
    """The found build scored on PoB's Full DPS as it stands, exported and reloaded: finalize_task's readings with none of
    its searches (no polish, fills, presses or play choices). What run.Run.result reads. A reading beside the build's
    code, stats and items that fails is left out and named."""
    from builder.search import inner, usable_gems
    from builder.search import gems as gems_module

    inner.use_cpu_clock(payload, engine)
    search = inner.Search(engine, report, payload, skeleton, 1, full=True)
    search.load(state)
    build, objective = search.build, search.build.objective
    build.phase = "finalize"
    search.include_in_full_dps()
    usable_gems.fit(search)  # (row 6: a skill the build can't use never counts)
    search.weigh_uptimes()
    rest = inner.deliver_at_rest(search, inner.FinalizeClock(SETTLE_SECONDS))  # (the lowest reading if it never rests)
    left_out: list[str] = []

    def reading(name: str, take: Callable[[], Any], otherwise: Any = None) -> Any:
        try:
            return take()
        except Exception as error:  # noqa: BLE001  (named in the result; the build itself is what counts)
            left_out.append(f"{name} ({type(error).__name__}: {str(error)[:80]})")
            return otherwise

    facts = build.call("facts", fields=inner.RESULT_FIELDS)
    facts = inner.replaced_cost_warnings(facts, getattr(build, "cost_pools_replaced", None))
    play = play_state.read(search)
    xml = play_state.write(build.call("exportXml")["xml"], play)
    code = codes.encode(xml)
    groups, equipped, spent = build.groups(), dict(build.equipped), build.spent()
    summary, conditions, quests = search.summary(), search.conditions.describe(), search.conditions.quests()
    quest_notes = reading("the campaign rewards' notes", lambda: quest_choices.notes(build), [])
    flasks = reading("flasks", search.gear.flask_report, [])
    assumptions = list(search.assumptions.active)
    config = dict(build.call("getConfig")["input"])
    from builder import ledger

    from builder.pob import quest_rewards

    # (MECHR62, AUDIT108 A67-538: with the quest rewards as nodes, as finalize_task makes the user's code)
    rewarded = reading("the quest rewards in the code", lambda: quest_rewards.for_user(build, xml), xml)
    pob_code, removed = reading("the code's tool-only lines", lambda: codes.user_code(
        rewarded, ledger.replaced_line, ledger.added_beside), (code, []))
    clear = reading("clear estimate", lambda: objective.clear(build.stats))
    excluded, excluded_names = reading("on-death effects", lambda: objective.excluded(build.stats), (0.0, []))
    added = reading("damage outside PoB", objective.added_report, {})
    sources = reading("DPS by source", lambda: inner.dps_sources(objective, build.stats, added, objective.dps(build.stats)), [])
    involvement = reading("each skill's share", lambda: inner.involvement_report(objective, build.stats, objective.dps(build.stats)))
    cost_cut = reading("the main skill's cost", lambda: inner.main_cost_cut(search, facts.get("mainSkill")))
    deltas = [dict(d) for d in objective.floor_deltas]
    press = inner.press_choices(build)
    virtual = inner._virtual_state(build)
    # what the button cap and the requirement rows read (as finalize_task)
    facts["pressedSkills"] = sorted(gems_module.pressed_item_skills(build))
    facts = inner.with_req_override_facts(facts, build)
    facts["pressedCommands"] = gems_module.pressed_commands(build)
    from builder.preview.master_at_arms import granted_buttons

    facts["grantedButtons"] = granted_buttons(build)
    facts["damageFlasks"] = gems_module.damage_flask_names(search.gems, search.assumptions)
    compared = {**facts, "stats": dict(facts["stats"])}  # (PoB's own stats, as the reload check compares them)
    facts["stats"].update(build.added_stats())
    inner.with_life_es(inner.with_boss_recovery(facts["stats"]))
    objective.prepare(facts["stats"])
    from builder.search.ascendancy_nodes import names as ascendancy_names

    nodes = reading("ascendancy passives", lambda: ascendancy_names(build, facts), [])
    levels = reading("gem levels", search.gems.level_rows, [])
    empty = reading("empty slots", lambda: inner.empty_slot_reasons(search.gear), {})
    # last: it loads the exported code in this engine
    checked = reading("reload check", lambda: inner.reload_code(search, code, compared, config))
    if checked is not None:
        facts["warnings"] = checked[0]["warnings"]
    return {**summary, "facts": facts, "code": code, "pob_code": pob_code,
            "pob_code_removed": [f"{where}: {line} ({what})" for where, line, what in removed],
            "groups": groups, "conditions": conditions, "quests": quests, "quest_notes": quest_notes, "spent": spent,
            "gear": {slot: option.describe() for slot, option in equipped.items()},
            "squire_gear": squire_gear.describe(build, getattr(search.ctx, "data", None)),
            "squire": squire_gear.panel(build, getattr(search.ctx, "request", None)),  # (SQUIRE2)
            "ascendancy_nodes": nodes, "flasks": flasks, "assumptions": assumptions, "empty_slots": empty,
            "gem_levels": levels,
            "floor_deltas": deltas, "clear_estimate": clear, "excluded_dps": excluded, "excluded_from": excluded_names,
            "added_dps": added, "dps_sources": sources, "involvement": involvement, "main_cost_cut": cost_cut,
            "pob_full_dps": facts["stats"].get("FullDPS"), "press_choices": dict(press), "virtual": virtual,
            "made_with": inner.made_with(), "unfinished": unfinished.rows(build), "delivered_rest": rest,
            "tree_check": checked[1]["treeCheck"] if checked else None,
            "radius_jewels": checked[1]["radiusJewels"] if checked else [],
            "verified": bool(checked) and not checked[2],
            "verify_mismatch": checked[2] if checked else ["the check itself failed"],
            "verify_values": inner.reload_values(compared, checked[1]) if checked else {},
            "partial_left_out": left_out}


def finish(run: Any, error: Any) -> Any:
    """The found build as `partial_task` delivers it, or `error` (a WorkerError) when there is none or no engine can. Both
    tries of the finish failed (or the run did): the run's engines are ended first, so theirs is the memory it gets."""
    from builder.search import run as run_module

    found = found_build(run)
    if found is None or getattr(run, "partial_tried", False):
        return error
    build, stage = found
    run.partial_tried = True
    why = run_module.error_text(error, 200)
    run.partial_why = why
    run.emit("status", message=f"Delivering {build['label']} as the {stage} left it")
    pool, run.pool = getattr(run, "pool", None), None
    try:
        if callable(getattr(pool, "close", None)):
            pool.close()
        with run_module.EnginePool(1) as fresh:
            final = fresh.run_tasks([("builder.search.partial_build:partial_task", {
                "payload": run.payload, "skeleton": build["skeleton"], "state": build["state"]})],
                on_progress=run._progress())[0]
    except Exception as problem:  # noqa: BLE001  (no engine starts: `bare_result` needs none)
        final = WorkerError(f"{type(problem).__name__}: {problem}")
    if not isinstance(final, dict):
        run.partial_why += f"; scoring it as it stands failed too: {run_module.error_text(final, 200)}"
        return error
    final["partial"] = {"stage": stage, "why": why, "searched_dps": build["dps"]}
    return final


def explain(partial: dict) -> str:
    """The label's text: what didn't finish, and what that leaves out of the build."""
    if partial["stage"] == SCREEN:
        what = ("This is the best setup of the skill screen, the search's first step: its weapon, main skill and supports, "
                "and little else (no passive tree, most slots empty)")
    else:
        what = ("This is the best build the search had found, as it left it, without the finishing steps (the last fills "
                "and polish, the press rates and the play choices)")
    return f"Not finished: {partial['why'].rstrip('.')}. {what}. A new search may find more."


def label(run: Any, final: dict) -> None:
    """The delivered partial build's row in "Not finished" (Run.result, before it makes its rows)."""
    if partial := final.get("partial"):
        unfinished.note(run, "finish", "the whole build", detail=explain(partial).split(": ", 1)[1])
        if left := final.get("partial_left_out"):
            run.notes.append(f"Readings left out of this unfinished build: {'; '.join(left)}.")


def head(result: dict, final: dict) -> dict:
    """The delivered partial build's first note, and `partial` for the page."""
    if partial := final.get("partial"):
        text = explain(partial)
        result["partial"] = {**partial, "verdict": text}
        result["notes"].insert(0, text)
    return result


def bare_result(run: Any, build: dict, stage: str, problems: list[str]) -> dict:
    """The found build with no engine left to read it: the PoB code from the search's own copy of it, its items, and the DPS
    and the missed requirements as the search last read them. Whether the request is met isn't judged."""
    state = build["state"]
    why = getattr(run, "partial_why", None) or "; ".join(str(p) for p in problems) or "no reason given"
    partial = {"stage": stage, "why": why, "searched_dps": build["dps"]}
    text = explain(partial)
    unfinished.note(run, "finish", "the whole build", detail=text.split(": ", 1)[1])
    result = run._base("unfinished")
    short = [d["label"] for d in build.get("deficits") or []]
    result.update(
        feasible=None, label=build["label"], skeleton=build["skeleton"], code=play_state.code_of_state(state),
        dps={"full": build["dps"], "main": build.get("main_dps")}, partial={**partial, "verdict": text},
        reasons=[f"{text} It read {build['dps']:,.0f} DPS while searching; no engine could score it again, so its "
                 "requirements weren't checked. Its PoB code is below.",
                 *([f"Short of these while searching: {', '.join(short)}"] if short else [])],
        gear={slot: option.describe() for slot, option in (state.get("equipped") or {}).items() if option is not None},
        # (what play_state.code_of puts into the code)
        press_choices=dict(state.get("press_choices") or {}),
        conditions=[{"var": var, **info} for var, info in sorted((state.get("active") or {}).items())],
        virtual=state.get("virtual") or {}, stop_context=list(problems or []), floor=getattr(run, "floor_check", None),
        unfinished=[{**row, "text": unfinished.describe(row)}
                    for row in unfinished.merge(run.unfinished, state.get("unfinished"))])
    return result


def uncompared(run: Any) -> None:
    """(MECHR62, AUDIT108 A67-537) A run that ends here has not been held against the build it started from (Run.at_least_seed
    is the finish's step): said, where nothing said it yet. Before, such a result read as compared."""
    started = getattr(run, "from_seed", False) or getattr(run, "start_build", None) is not None
    if started and getattr(run, "floor_check", None) is None:
        run.floor_check = run.not_compared(run.floor_name, "the run ended before it compared the two")


def deliver(run: Any, problems: list[str], error: Any = None) -> dict | None:
    """The run's result when it ends without a finished build: the one it had found, or None when there is none."""
    found = found_build(run)
    if found is None:
        return None
    uncompared(run)
    final = finish(run, error if error is not None else WorkerError("; ".join(str(p) for p in problems)))
    if isinstance(final, dict):
        return run.result(final, [])
    return bare_result(run, *found, problems)


def never_empty(execute: Callable) -> Callable:
    """(Run.execute) An error that ends the run gives the build it had found, the error in its label and its traceback in
    the log; with no build yet it is raised, as before."""
    @functools.wraps(execute)
    def run_it(self: Any) -> dict:
        try:
            return execute(self)
        except Exception as error:
            if found_build(self) is None:
                if out_of_memory(f"{type(error).__name__}: {error}"):  # (SEARCHB47 row 2: no engine starts, or this process)
                    return self.result_no_memory([str(error).strip()[-300:]])
                raise
            text = traceback.format_exc()
            print("the run failed:", text, sep="\n", file=sys.stderr, flush=True)
            self.emit("task_failed", traceback=text)
            problem = f"the run failed ({type(error).__name__}: {str(error).strip()[:200]})"
            try:
                return deliver(self, [problem], WorkerError(problem))
            except Exception:  # noqa: BLE001  (the report itself is what fails: the code still goes out)
                traceback.print_exc()
                return bare_result(self, *found_build(self), [problem])
    return run_it
