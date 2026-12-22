"""(SEARCHB46 row 2; THE USER's rule: a partial build beats an empty one, always) When the skill screen may stop.

Before, the screen stopped at its share of the run's time (run.SCREEN_SHARE) whatever it held. On a slow or busy PC one
setup takes longer than a short run's whole share, so the run ended with "0 of 756 skill setups screened" and no build,
even when the request named its skill (TRAIN189A: POE2T36623 / 36624 / 36632, 45-60 s on a clock slowed 2x-6x). Now:
- the named skills' setups are tasks of their own at the head of the screen, and every worker's first task is one setup,
  so the first readings come back as soon as one setup is done;
- past its share the screen goes on until one setup deals damage, or until every worker has finished one setup;
- a request that names its skill: once its setups are screened and one deals damage, the screen stops where its share has
  no room for another setup;
- the extension (nothing screened dealt damage) goes on past the time the run can spare until the first damaging setup,
  for at most FIRST_SECONDS more and never past the asked time, but every worker finishes one setup.
Each setup's build is kept as it comes (partial_build.note_screened), so a run stopped here still has one to deliver."""
from __future__ import annotations

from typing import Any

FIRST_SECONDS = 120.0  # (s, LOW: a time budget) the longest the screen goes on past its time for a first damaging setup


def chunks(setups: list, named: int, workers: int, size: int) -> list[list]:
    """The screen's tasks: the first `named` setups, and at least one per worker, each on its own; the rest by `size`."""
    single = min(len(setups), max(named, workers))
    return [[s] for s in setups[:single]] + [setups[i:i + size] for i in range(single, len(setups), size)]


class Cut:
    """One screen call's stop: `heard` is run_tasks' on_result, `due` its should_cancel (beside the user's own stop).
    Run seconds: `share` is the planned stop; with no damage by then it goes on to `wait` (the share itself, or later),
    and past that only until every worker has finished one setup, FIRST_SECONDS at most."""

    def __init__(self, run: Any, tasks: int, share: float, wait: float | None = None, named: int = 0) -> None:
        self.run, self.named = run, named  # (the first `named` tasks are the request's own skills)
        self.first = min(tasks, run.workers)
        self.share, self.wait = share, share if wait is None else max(share, wait)
        self.returned, self.damage = 0, False
        self.named_back, self.named_damage = 0, False
        self.setup_seconds: list[float] = []

    def heard(self, index: int, result: Any) -> None:
        entries = result if isinstance(result, list) else []
        damaging = any(e.get("rank", e.get("value", e.get("dps", 0.0))) > 0 for e in entries)
        self.returned += 1
        self.damage = self.damage or damaging
        self.setup_seconds += [e["work"] for e in entries if e.get("work")]
        if index < self.named:
            self.named_back += 1
            self.named_damage = self.named_damage or damaging

    def due(self) -> bool:
        now = self.run.elapsed()
        if now <= self.share:  # (a named skill's setups are in: stop where no other setup fits any more)
            return bool(self.named_damage and self.named_back >= self.named and self.setup_seconds
                        and self.share - now < sum(self.setup_seconds) / len(self.setup_seconds))
        return (self.damage or (now > self.wait and self.returned >= self.first)
                or now > self.wait + FIRST_SECONDS)


def likely_first(ctx: Any, setups: list, named: set[str]) -> tuple[list, int]:
    """The setups in the order the extension screens them, and how many are the request's own: the named skills' first,
    then each other skill's first setup by the damage the game's tables give it (screen_prior), then the rest."""
    from builder.search import screen_prior

    ranks = screen_prior.ranks(ctx, setups, lambda s: s.main_skill, lambda s: s.weapon)
    turn: dict[str, int] = {}
    keyed = []
    for i, s in enumerate(setups):
        turn[s.main_skill] = turn.get(s.main_skill, 0) + 1
        own = s.main_skill.lower() in named
        keyed.append(((not own, 0 if own else turn[s.main_skill], 0.0 if own else -ranks[i], i), s))
    keyed.sort(key=lambda k: k[0])
    return [s for _, s in keyed], sum(1 for k, _ in keyed if not k[0])
