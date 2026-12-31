"""(U330, part E) A setup that isn't ready when half of its probe is over gives its place away (POE2_SEARCH_PROBE_DROP=1, OFF).

In a counted 10-minute search (POE2T39842) three probes of one skill spent 37 to 42 s each on being set up and never came
to a trial; the setups that could have won waited for them. Here:

- A probe whose setup took more than HALF of its time ends there (late): its engine goes on with the next setup.
- Such a setup is out of the choice when others were ready (ready_first), but for the best one of a skill that the request
  names when none of that skill's was ready: a named skill never loses its last setup. The only setup of a named skill in a
  round isn't cut short at all (may_drop).
- Where not every setup can have a probe, the skills whose setup took that long in the skill screen come last (slow_last),
  the named ones not among them.

LOW, a search-effort setting: HALF.
"""

from __future__ import annotations

import os
from typing import Any

from builder import clock

SWITCH = "POE2_SEARCH_PROBE_DROP"
HALF = 0.5


def on() -> bool:
    return os.environ.get(SWITCH, "0") == "1"


def _skill(setup: Any) -> str:
    """A setup's main skill (a Skeleton, or a result's own row of one), in lower case."""
    name = setup.get("main_skill") if isinstance(setup, dict) else getattr(setup, "main_skill", None)
    return str(name or "").lower()


def late(began: float, seconds: float) -> bool:
    """In the worker, once the setup stands: whether it took more than half of the probe."""
    return clock.now() - began > HALF * seconds


def may_drop(setup: Any, setups: list, named: set[str]) -> bool:
    """Whether this setup's probe may end early: not the only one of a skill that the request names."""
    skill = _skill(setup)
    return on() and not (skill in named and sum(1 for s in setups if _skill(s) == skill) < 2)


def ready_first(ranked: list[dict], named: set[str]) -> list[dict]:
    """The probes' results (best first) without the setups that weren't ready. All of them when none was."""
    if not on() or not any(not r.get("not_ready") for r in ranked):
        return ranked
    there = {_skill(r.get("skeleton") or {}) for r in ranked if not r.get("not_ready")}
    kept = []
    for r in ranked:
        skill = _skill(r.get("skeleton") or {})
        if r.get("not_ready"):
            if skill not in named or skill in there:
                continue
            there.add(skill)
        kept.append(r)
    return kept


def slow_last(setups: list, setup_seconds: dict[str, float], probe: float, named: set[str]) -> list:
    """The setups in their order, those of a skill whose setup took more than half a probe in the screen at the end."""
    if not on():
        return setups
    return sorted(setups, key=lambda s: _skill(s) not in named and setup_seconds.get(_skill(s), 0.0) > HALF * probe)


def screened(chunks: list) -> dict[str, float]:
    """{skill: the shortest setup it had in the screen} from the screen's entries ("setup": seconds)."""
    out: dict[str, float] = {}
    for entry in (e for chunk in chunks if isinstance(chunk, list) for e in chunk if e.get("setup") is not None):
        skill = _skill(entry["skeleton"])
        out[skill] = min(out.get(skill, float("inf")), float(entry["setup"]))
    return out
