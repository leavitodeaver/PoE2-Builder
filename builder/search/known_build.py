"""(UI10, 21 Dec 2026) The build a run must not fall below: how long its score is waited for, and when a score the tool
already has is used in place of a new one.

A run that goes on from a build promises never to return a worse one, so that build is finished too, beside the search's own
(focus.seed_finalize_task). That costs as much as finishing the result: 286 s on 10 engines for THE USER's Monk (its saved
result, 20261214-150351-run3), many times that on one. Nothing bounded it, and an edited run did it for up to three builds:
the probe POE2T18949 was still at it after 112 minutes, with its own result long found.

The rules (the manager, 21 Dec 23:09):
- the finished result is never held back for that score: past WAIT it is delivered, labelled as not compared. So the score
  is begun when the search is, on an engine of its own (web/start_check.py; 22 Dec: beside the finish, WAIT ran out);
- a score the time limit cut into is no comparison: THE USER's build reads about half until its last press round (AUDIT107's
  POE2T32161). Should it rank above the result all the same, the starting build is delivered, as not compared (`cut_short`);
- a score the tool already has is used when neither the build nor what the score is made of has changed. An edit to what is
  ASKED of a build (JUDGED: floors, bans, budget, ...) changes no number of a finished one, so its saved facts are judged
  against the new requirements here, with no engine. Any field not listed is taken to change the score.
"""

from __future__ import annotations

import copy
from dataclasses import dataclass
from typing import Any

from builder.search.objective import penalty_deficits, worst_deficits

# Seconds the finished result waits for the starting build's score. As finalize's own grace (run.FINALIZE_GRACE_*: a tenth of
# the time asked, 30 s at least), and two minutes at most. Time budgets (LOW), not game numbers.
WAIT_SHARE, WAIT_MIN, WAIT_MAX = 0.10, 30.0, 120.0

# Fields that say nothing about a finished build: which build, which part, how long, what it is called
NEUTRAL = {"name", "notes", "effort_minutes", "focus", "origin", "seed_code"}
# Fields that only say what is asked of it. Each has a requirement row that reads the build's facts (constraints.
# compile_request's checks; the budget: `broken`), or is a floor (penalty_deficits) or the goal (Run.goal_of)
JUDGED = {"floors", "objective", "dps_gate", "budget", "require", "forbid", "skill_supports", "skill_banned_supports",
          "class_name", "ascendancies", "banned_ascendancies", "max_buttons", "weapon_type", "weapon_unique", "offhand",
          "weapon_swap"}


def wait_seconds(run_seconds: float) -> float:
    return min(WAIT_MAX, max(WAIT_MIN, WAIT_SHARE * max(0.0, run_seconds)))


@dataclass
class Known:
    """A build finished by a run of this server, under `request` (`compiled`: its requirements, `budget`: its divines), as
    finalize_task gave it."""
    request: Any
    compiled: Any
    budget: float
    final: dict


def same_score(was: Any, now: Any) -> bool:
    """Whether a finished build's numbers under `was` are its numbers under `now`."""
    before, after = was.model_dump(mode="json"), now.model_dump(mode="json")
    changed = {key for key in after if before.get(key) != after[key]} - NEUTRAL
    if changed - JUDGED:
        return False
    if now.focus is not None and was.focus is None:
        return False  # (a one-part run finishes with no time limit, empty support sockets filled and all: beside a score
        # without that, everything the finish did would read as a held part changed: run.focus_report)
    if "objective" in changed and "mapping" in (before["objective"], after["objective"]):
        return False  # (that goal fights packs of monsters, not the boss)
    if before["require"]["skills"] != after["require"]["skills"]:
        return False  # (a required skill is used in the fight, and its presses take the other skills' time)
    # (the gear tier and self-found decide what items cost and which exist, not only how much may be spent)
    return {**before["budget"], "divines": None} == {**after["budget"], "divines": None}


def judged(known: Known | None, run: Any) -> dict | None:
    """The known build as the run's request judges it: a copy of its final with the shortfalls that request sees; None when
    its numbers would differ (`same_score`) or its facts lack a floor's stat, so it has to be scored again."""
    if known is None or not same_score(known.request, run.request):
        return None
    final = copy.deepcopy(known.final)
    stats, deltas = final["facts"]["stats"], final.get("floor_deltas") or []
    old = [*known.compiled.penalties, *known.compiled.soft_penalties]
    new = [*run.ctx.compiled.penalties, *run.ctx.compiled.soft_penalties]
    if any(p.stat not in stats for p in new):
        return None
    labels = {label for p in old for label in (p.label, f"Maximum {p.label}")}
    short = worst_deficits(lambda s: penalty_deficits(new, s), stats, deltas)
    final["deficits"] = [d for d in final["deficits"] if d["label"] not in labels] + [
        {"label": label, "amount": amount, "hard": hard} for label, amount, hard in short]
    final["evals"] = 0  # (counted by the run that made it)
    final.pop("floor_kept", None)
    return final


def usable(known: Known | None, run: Any) -> dict | None:
    """`judged`, or None too when the run's request newly rules out something the build has (a ban, a smaller budget): the
    engine loads such a build without that. What it missed under its own request as well (a game limit) is no change."""
    found = judged(known, run)
    if found is None:
        return None
    before = broken(known.final, known.compiled, known.budget)
    return found if broken(found, run.ctx.compiled, run.ctx.budget).items() <= before.items() else None


def cut_short(final: dict, kept: bool = False) -> str:
    """Why a score the time limit cut into is no comparison (AUDIT107's A67-531). `kept`: it ranked above the result even
    so, or the run finished no other build: it is what the run delivers."""
    return ("the time ran out while that build was being scored (" + ", ".join(final["score_cut"]) + " cut short), so its "
            f"{final['dps']:,.0f} DPS here may be too low" + (
                ". This run finished nothing that ranks above even that, so that build is delivered as it was" if kept
                else " to compare"))


def span(seconds: float) -> str:
    return f"{seconds / 60:.0f} min" if seconds >= 90 else f"{seconds:.0f} s"


def broken(final: dict, compiled: Any, budget: float) -> dict[str, str]:
    """The requirements of a request that this build doesn't meet and its shortfalls don't hold (a banned item, a missing
    skill, the budget): {label: "requested ..., has ..."}. The floors are ranked by how far short they are."""
    floors = {p.label for p in [*compiled.penalties, *compiled.soft_penalties]}
    found = {c.label: f"requested {c.requested}, it has {c.delivered}" for c in compiled.check(final["facts"])
             if c.ok is False and c.label not in floors}
    spent = final.get("spent")
    if spent is not None and spent > budget + 1e-9:
        found["Budget"] = f"requested ≤ {budget:g} divine, it costs {spent:.2f}"
    return found
