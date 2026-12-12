"""(ADVICE1; THE USER's card, 12 Dec 2026 ~13:10, memory named-main-involvement) "keep the main skill above half the
damage, and provide some alternative advice when delivering the results if it finds a way to do significantly more damage
using a different setup".

The named-main rule (involvement.py, SEARCH71) stays the WHOLE rule for the delivered build: a candidate whose named main
is involved in half the boss DPS or less pays involvement.LABEL's request floor in Objective.score, so the search never
keeps it over a build that meets the rule. This module only WATCHES those candidates:

- Objective.score calls note() for every reading it scores while a main is named. A reading counts as a rule-breaker when
  its deficits (Objective.deficits, cached for that same stats dict) hold the involvement floor and no other game limit
  (hard) or request floor (False); soft floors (the default survive floor) don't disqualify it, as they don't make the
  delivered build infeasible either. The best one by boss DPS (Objective.dps) is kept on the objective (Recorder): its
  DPS, the named main's involved share, the damage by source (involvement.report of its rows).
- Build._committed calls on_commit(): when the reading it just scored is that new best, the build HOLDS that candidate,
  so its setup is read then (one groups() call: each group's skill and supports, and the equipped items by slot). A
  reading scored as a what-if (a batch of candidates the build doesn't hold) keeps its damage split but no setup.
- The press round (inner.Search press trials) discards a reading whose press rate runs past the fight (PRESS_FIT: the
  player can't make those presses, an OVERCOUNT): mark() / forget_since().
- Each task's result carries task_field(objective) ("alt_advice"); Run keeps the best over every task (better()), and
  Run.result adds advise(): when that best beats the DELIVERED boss DPS by MARGIN or more, the result gets
  "alternative_advice" (its DPS, the gain, which skills take over, which supports / items differ, and that it breaks the
  named-main rule) and one note. Never the delivered build: nothing here changes a score, a choice or a number.

MARGIN (LABELLED, the manager / THE USER may change it): 25%. Why: (1) two gates of the same build and seed read ~20% apart
on a loaded PC (LANE_RULES 'Gate noise': 118,027 vs 97,593), so a gap under ~20% can be the search's own spread, not a
better setup; (2) the alternative is a MID-SEARCH reading (its gear / tree weren't finished for it, and its state wasn't
settled to rest or re-scored), so it gets a margin over that noise. POE2_SEARCH_ALT_ADVICE_MARGIN overrides it;
POE2_SEARCH_ALT_ADVICE=0 switches the whole watch off (no note, no field).
"""

from __future__ import annotations

import os
import time
from typing import Any

from builder.search import involvement  # (no import back: involvement imports only os, re, typing)

ON = os.environ.get("POE2_SEARCH_ALT_ADVICE", "1") != "0"
MARGIN = float(os.environ.get("POE2_SEARCH_ALT_ADVICE_MARGIN", "0.25") or "0.25")
CONFIDENCE = "LOW"  # (a mid-search reading, not finished or re-scored: see the module note)
TOP_SOURCES = 5


class Recorder:
    """The best rule-breaking reading one search task saw (on Objective.alt_recorder)."""

    __slots__ = ("best", "best_main", "seq", "pending", "seen", "snapshots", "snapshot_seconds", "dropped")

    def __init__(self) -> None:
        # (AUDIT91 A67-244) one best per scoring mode: "best" from Full-DPS objectives (finalize, FULL_LAST / FOCUS_FULL
        # focus rounds: the same DPS the delivered build is read in), "best_main" from main-group objectives (full=False:
        # the PoB main group + the added sources, where the share weighs the main row whole), never compared together
        self.best: dict | None = None
        self.best_main: dict | None = None
        self.seq = 0  # bumped at each new best (mark / forget_since)
        self.pending: dict | None = None  # the stats dict of the last new best, until on_commit reads its setup
        self.seen = 0  # rule-breaking readings seen (any DPS)
        self.snapshots = 0  # setups read (one groups() call each)
        self.snapshot_seconds = 0.0
        self.dropped = 0  # readings forgotten (a press rate past the fight)


def recorder(objective: Any) -> Recorder:
    rec = getattr(objective, "alt_recorder", None)
    if rec is None:
        rec = Recorder()
        try:
            objective.alt_recorder = rec
        except AttributeError:  # (a stand-in objective without attributes: nothing kept)
            pass
    return rec


def breaks_only_named_main(found: list[tuple[str, float, Any]]) -> bool:
    """Whether deficits [(label, amount, hard)] hold the named-main floor and no other game limit or request floor."""
    hit = False
    for label, amount, hard in found:
        if label == involvement.LABEL:
            hit = hit or amount > 0
        elif hard is not None:  # (True: a game limit; False: a request floor. None, a soft floor: allowed)
            return False
    return hit


def note(objective: Any, stats: dict, value: float) -> None:
    """Objective.score's watch (see the module note). Never raises: a reading error only loses the advice."""
    try:
        cached = getattr(objective, "_found_for", None)
        if cached is None or cached[0] is not stats:
            return  # (a penalty that never read the deficits: nothing to tell from)
        if not breaks_only_named_main(cached[1]):
            return
        if number_of(getattr(objective, "points_slack", 0.0)) > 0:
            return  # (AUDIT91 A67-245: a screen lifted the points limit (jewels' unlock screen): over budget is no setup)
        rec = recorder(objective)
        rec.seen += 1
        from builder.request.schema import Objective as Goal

        goal = getattr(objective, "goal", Goal.BOSS)
        dps = float(value) if goal == Goal.BOSS else float(objective.dps(stats))  # (value IS boss DPS on that goal)
        full = bool(getattr(objective, "full", False))
        slot = "best" if full else "best_main"
        kept = getattr(rec, slot)
        if not dps > 0 or (kept is not None and dps <= kept["dps"]):
            return
        rows = objective.involved_rows(stats)
        rep = involvement.report(rows) if rows else {"share": None, "sources": []}
        setattr(rec, slot, {"dps": round(dps, 1), "value": round(float(value), 4), "share": rep.get("share"),
                            "sources": (rep.get("sources") or [])[:TOP_SOURCES], "setup": None,
                            "mode": "full" if full else "main"})
        rec.seq += 1
        rec.pending = stats
    except Exception:  # noqa: BLE001 (a watch, never a reason to lose a score)
        return


def on_commit(build: Any) -> None:
    """Build._committed's hook: the reading it just scored is the new best, so the build holds that candidate: read its
    setup (one groups() call). Never raises."""
    try:
        rec = getattr(build.objective, "alt_recorder", None)
        if rec is None or rec.pending is None or rec.pending is not build.stats:
            return
        best = rec.best if bool(getattr(build.objective, "full", False)) else rec.best_main
        rec.pending = None
        if best is None:
            return
        start = time.perf_counter()
        best["setup"] = setup_of(build.groups(), getattr(build, "equipped", None) or {})
        rec.snapshots += 1
        rec.snapshot_seconds += time.perf_counter() - start
    except Exception:  # noqa: BLE001
        return


def setup_of(groups: list[dict], equipped: dict) -> dict:
    """{"groups": [{"skill", "supports", "enabled"}], "gear": {slot: item name}} of a build (from bridge groups and
    Build.equipped's ItemOptions, or the result's described gear dicts)."""
    out = []
    for g in groups or []:
        gems = [x for x in g.get("gems") or [] if x.get("name")]
        actives = [x["name"] for x in gems if not x.get("support")]
        if not actives:
            continue
        out.append({"skill": actives[0], "also": actives[1:], "supports": [x["name"] for x in gems if x.get("support")],
                    "enabled": g.get("enabled", True) is not False})
    gear = {}
    for slot, item in (equipped or {}).items():
        name = item.get("name") if isinstance(item, dict) else getattr(item, "name", None)
        base = item.get("base") if isinstance(item, dict) else getattr(item, "base", None)
        if name or base:
            gear[slot] = name if not base or base == name or (name and base in name) else f"{name} ({base})"
    return {"groups": out, "gear": gear}


def number_of(x: Any) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def mark(objective: Any) -> tuple[int, dict | None, dict | None]:
    rec = recorder(objective)
    return rec.seq, rec.best, rec.best_main


def forget_since(objective: Any, marked: tuple[int, dict | None, dict | None]) -> None:
    """Undo the new bests since mark() (a press trial whose rate ran past the fight: not a setup the player can play)."""
    rec = getattr(objective, "alt_recorder", None)
    if rec is None or rec.seq == marked[0]:
        return
    rec.best, rec.best_main = marked[1], marked[2]
    rec.seq = marked[0]
    rec.pending = None
    rec.dropped += 1


def task_field(objective: Any) -> dict | None:
    """What a task's result carries ("alt_advice"): the best reading and the watch's cost; None with nothing seen."""
    rec = getattr(objective, "alt_recorder", None)
    if not ON or rec is None:
        return None
    return {"best": rec.best, "best_main": rec.best_main, "seen": rec.seen, "snapshots": rec.snapshots,
            "snapshot_seconds": round(rec.snapshot_seconds, 4), "dropped": rec.dropped}


def better(kept: dict | None, field: dict | None) -> dict | None:
    """The run's pool over tasks: the higher-DPS best of each mode, the watch's costs summed."""
    if not field:
        return kept
    if not kept:
        return {**field}

    def top(a: dict | None, b: dict | None) -> dict | None:
        return b if a is None or (b is not None and b["dps"] > a["dps"]) else a

    return {"best": top(kept.get("best"), field.get("best")),
            "best_main": top(kept.get("best_main"), field.get("best_main")), **{k: round((kept.get(k) or 0) + (field.get(k) or 0), 4)
                             for k in ("seen", "snapshots", "snapshot_seconds", "dropped")}}


WATCH_KEYS = ("seen", "snapshots", "snapshot_seconds", "dropped")


def watch(pooled: dict | None) -> dict | None:
    """The watch's cost over the run (readings seen, setups read and their seconds, readings dropped); None: no watch."""
    return {k: pooled.get(k) for k in WATCH_KEYS} if pooled else None


def _named_groups(setup: dict | None) -> dict[str, dict]:
    return {g["skill"]: g for g in (setup or {}).get("groups") or [] if g.get("enabled", True)}


def differences(alt_setup: dict | None, delivered: dict) -> dict:
    """What the alternative's setup changes against the delivered build's: skills added / gone, supports per skill,
    items per slot. Empty lists where the alternative's setup wasn't read."""
    if not alt_setup:
        return {"read": False, "skills_added": [], "skills_dropped": [], "supports": [], "gear": []}
    a, d = _named_groups(alt_setup), _named_groups(delivered)
    supports = []
    for skill in sorted(set(a) & set(d)):
        plus = [s for s in a[skill]["supports"] if s not in d[skill]["supports"]]
        minus = [s for s in d[skill]["supports"] if s not in a[skill]["supports"]]
        if plus or minus:
            supports.append({"skill": skill, "add": plus, "remove": minus})
    gear = [{"slot": slot, "alternative": alt_setup["gear"].get(slot), "delivered": delivered["gear"].get(slot)}
            for slot in sorted(set(alt_setup.get("gear") or {}) | set(delivered.get("gear") or {}))
            if (alt_setup.get("gear") or {}).get(slot) != (delivered.get("gear") or {}).get(slot)]
    return {"read": True, "skills_added": [{"skill": s, "supports": a[s]["supports"]} for s in sorted(set(a) - set(d))],
            "skills_dropped": sorted(set(d) - set(a)), "supports": supports, "gear": gear}


def advise(named: str | None, pooled: dict | None, final: dict) -> dict | None:
    """The result's "alternative_advice" (None when it doesn't fire): the best rule-breaking reading the run saw, when
    its boss DPS beats the delivered build's by MARGIN or more. (AUDIT91 A67-244) The Full-DPS reading (the delivered
    build's own measure) is used when the run made one; else the main-group reading, labelled (its DPS leaves out the
    build's other groups, so it errs low; its share is the main group's)."""
    if not ON or not named or not pooled:
        return None
    alt = pooled.get("best") or pooled.get("best_main")
    if not alt:
        return None
    delivered = float(final.get("dps") or 0.0)
    if delivered > 0 and alt["dps"] < delivered * (1.0 + MARGIN):
        return None
    if delivered <= 0 and not alt["dps"] > 0:
        return None
    diff = differences(alt.get("setup"), setup_of(final.get("groups") or [], final.get("gear") or {}))
    # (AUDIT91 nit) the sources that take over: those the named main is involved in under half (a partly involved row,
    # e.g. a trigger it mostly feeds, is still the main's, not a skill to name instead)
    takers = [s for s in alt.get("sources") or [] if (s.get("involved") or 0.0) < involvement.INVOLVED_SHARE]
    gain = alt["dps"] / delivered - 1.0 if delivered > 0 else None
    return {"dps": alt["dps"], "delivered_dps": round(delivered, 1), "gain": None if gain is None else round(gain, 4),
            "named_main": named, "named_share": alt.get("share"), "required_share": involvement.INVOLVED_SHARE,
            "sources": alt.get("sources") or [], "takes_over": [s["name"] for s in takers[:3]],
            "changes": diff, "margin": MARGIN, "confidence": CONFIDENCE,
            # (AUDIT91 A67-244) "full": read in Full DPS like the delivered build; "main": main-group DPS only
            "mode": alt.get("mode", "full"),
            # (AUDIT91 nit) whether the DELIVERED build meets the rule itself (None: not read)
            "delivered_meets_rule": delivered_meets_rule(final),
            "breaks": f"{named} is involved in {_pct(alt.get('share'))} of this setup's damage, under the "
                      f"> {involvement.INVOLVED_SHARE:.0%} your request asks for, so it is not the delivered build",
            "text": advice_text(named, alt, delivered, gain, takers, diff),
            "watch": watch(pooled)}


def delivered_meets_rule(final: dict) -> bool | None:
    share = (final.get("involvement") or {}).get("share")
    return None if share is None else float(share) > involvement.INVOLVED_SHARE


def _pct(share: Any) -> str:
    return "an unread share" if share is None else f"{float(share):.0%}"


def advice_text(named: str, alt: dict, delivered: float, gain: float | None, takers: list[dict], diff: dict) -> str:
    """The plain-English note (Run.result's notes)."""
    head = (f"Alternative advice: the search also saw a setup with {alt['dps']:,.0f} boss DPS"
            + (f", {gain:.0%} more than this build's {delivered:,.0f}" if gain is not None else "")
            + f", but {named} is involved in only {_pct(alt.get('share'))} of its damage, so it breaks your "
            f"named-main rule and wasn't delivered."
            + (" (Read as the main group's DPS only: the search's mid-run scoring, so it errs low.)"
               if alt.get("mode") == "main" else ""))
    parts = []
    if takers:
        outside = sum(float(t.get("share") or 0.0) for t in takers)
        parts.append(("Most of its damage comes from " if outside > 0.5 else "Its damage outside the main comes from ")
                     + ", ".join(
            f"{t['name']} ({float(t.get('share') or 0.0):.0%})" for t in takers[:3]))
    if diff.get("read"):
        for s in diff["skills_added"][:3]:
            parts.append(f"it adds {s['skill']}" + (f" with {', '.join(s['supports'])}" if s["supports"] else ""))
        if diff["skills_dropped"]:
            parts.append("it drops " + ", ".join(diff["skills_dropped"][:3]))
        for s in diff["supports"][:3]:
            bits = ([f"adds {', '.join(s['add'])}"] if s["add"] else []) + (
                [f"removes {', '.join(s['remove'])}"] if s["remove"] else [])
            parts.append(f"{s['skill']} " + " and ".join(bits))
        if diff["gear"]:
            parts.append("different items in " + ", ".join(g["slot"] for g in diff["gear"][:5])
                         + (f" and {len(diff['gear']) - 5} more slots" if len(diff["gear"]) > 5 else ""))
    else:
        parts.append("its exact gems and items weren't recorded (it was read as a what-if, not a held build)")
    tail = (f" It is a mid-search reading ({CONFIDENCE} confidence: its gear and tree weren't finished for it), shown "
            f"because it beats this build by at least {MARGIN:.0%}. To try it, drop the main-skill requirement or name "
            + (takers[0]["name"] if takers else "the skill that takes over") + " as the main skill.")
    return head + " " + "; ".join(p[0].upper() + p[1:] for p in parts[:1]) + (
        ("; " + "; ".join(parts[1:])) if len(parts) > 1 else "") + "." + tail


__all__ = ["ON", "MARGIN", "Recorder", "recorder", "note", "on_commit", "mark", "forget_since", "task_field", "better",
           "advise", "setup_of", "differences", "breaks_only_named_main"]
