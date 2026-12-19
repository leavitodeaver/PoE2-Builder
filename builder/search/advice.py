"""(ADVICE1; THE USER's card, 12 Dec 2026 ~13:10, memory named-main-involvement) "keep the main skill above half the
damage, and provide some alternative advice when delivering the results if it finds a way to do significantly more damage
using a different setup".

The named-main rule (involvement.py, SEARCH71) stays the WHOLE rule for the delivered build: a candidate whose named main
is involved in half the boss DPS or less pays involvement.LABEL's request floor in Objective.score, so the search never
keeps it over a build that meets the rule. This module only WATCHES those candidates:

- Objective.score calls note() for every reading it scores while a main is named. A reading is a rule-breaker when its
  deficits (Objective.deficits, cached for that same stats dict) hold the involvement floor. Its OTHER misses (game
  limits and request floors; soft floors such as the default survive floor don't count, as they never make a build
  infeasible) are kept with it as {label: amount}.
- THE SAME REQUIREMENT BASIS AS THE DELIVERED BUILD (the manager 13 Dec 14:57, after POE2T24600: bt8's delivered build
  missed 10 requirements, so a 'misses nothing else' test let no candidate through): a rule-breaker QUALIFIES when it
  misses no requirement the delivered build meets, and each one it misses it misses by no more than the delivered build
  does. The delivered build is known only at the end, so the watch keeps, for each pattern of other misses (the set of
  labels), the readings no other reading beats on DPS and on every miss at once (a small Pareto front: FRONT_PER_KEY a
  pattern, MAX_KEYS patterns, the lowest-DPS pattern dropped first), and advise() picks the highest-DPS qualifying one.
- Build._committed calls on_commit(): when the reading it just scored was kept, the build HOLDS that candidate, so its
  setup is read then (one groups() call: each group's skill and supports, and the equipped items by slot). A reading
  scored as a what-if (a batch of candidates the build doesn't hold) keeps its damage split but no setup.
- The press round (inner.Search press trials) discards readings whose press rate runs past the fight (PRESS_FIT: the
  player can't make those presses, an OVERCOUNT): mark() / forget_since().
- No reading is kept while objective.points_slack > 0 (AUDIT91 A67-245: jewels' unlock screen lifts the points limit).
- One set of fronts per scoring mode (AUDIT91 A67-244): "full" from Full-DPS objectives (the delivered build's measure),
  "main" from main-group objectives (full=False); never compared together; advise() uses "full" when any qualifies.
- Each task's result carries task_field(objective) ("alt_advice"); Run pools them (better()), and Run.result adds
  advise(): when the best qualifying reading beats the DELIVERED boss DPS by MARGIN or more, the result gets
  "alternative_advice" (its DPS, the gain, which skills take over, which supports / items differ, the requirements it
  also misses, and that it breaks the named-main rule) and one note. Never the delivered build: nothing here changes a
  score, a choice or a number.

MARGIN (LABELLED; THE USER confirmed 25%, AUDIT91 401b): 25%. Why: (1) two gates of the same build and seed read ~20%
apart on a loaded PC (LANE_RULES 'Gate noise': 118,027 vs 97,593), so a gap under ~20% can be the search's own spread;
(2) the alternative is a MID-SEARCH reading (its gear / tree weren't finished for it, its state not settled to rest or
re-scored). POE2_SEARCH_ALT_ADVICE_MARGIN overrides it; POE2_SEARCH_ALT_ADVICE=0 switches the whole watch off.
"""

from __future__ import annotations

import os
import time
from typing import Any

from builder.request.schema import Objective as Goal  # (objective.py imports it too: no cycle)
from builder.search import involvement  # (no import back: involvement imports only os, re, typing)

ON = os.environ.get("POE2_SEARCH_ALT_ADVICE", "1") != "0"
MARGIN = float(os.environ.get("POE2_SEARCH_ALT_ADVICE_MARGIN", "0.25") or "0.25")
CONFIDENCE = "LOW"  # (a mid-search reading, not finished or re-scored: see the module note)
TOP_SOURCES = 5
FRONT_PER_KEY = 4  # (readings kept for one pattern of other misses: a search bound, not a game number)
MAX_KEYS = 24  # (patterns kept per mode: a search bound)
NO_WORSE = 1e-6  # (a miss "no worse" than the delivered build's: within float noise)
MODES = ("full", "main")
# (GEMR35; the MANAGER DECISION 19 Dec 08:47, option (a), logged in OPEN_QUESTIONS; THE USER may overrule) A request
# floor's miss may be WORSE than the delivered build's by up to TOLERANCE (5 points of the requirement: amounts are the
# share of the requirement short, 0.418 = 41.8% short), said in the advice's text; a game limit stays strict (no worse
# at all). Why: POE2T34620, bt8: a 4,332.7 DPS rule-breaker against the delivered 124.9 was withheld only because its
# Life miss was 41.8% against 40.7% (a mid-search reading's gear isn't finished, so its misses run a little worse almost
# always). LABELLED: 5 points is the manager's choice, not game data. POE2_SEARCH_ALT_ADVICE_TOLERANCE overrides it.
TOLERANCE = float(os.environ.get("POE2_SEARCH_ALT_ADVICE_TOLERANCE", "0.05") or "0.05")
WATCH_KEYS = ("seen", "kept", "snapshots", "snapshot_seconds", "dropped", "batch_skipped", "batch_trials",
              "batch_trial_seconds", "batch_untried", "batch_under_margin", "batch_no_time", "batch_rescored",
              "batch_picked")
BATCH_FLAG = "alt_batch"  # (GEMR35: Build._deltas sets it on the objective while it scores a batch of what-ifs)
# (GEMR36; the MANAGER DECISION 19 Dec, logged in OPEN_QUESTIONS; THE USER may overrule: "the best batch rule-breaker per
# group gets one model-rerun trial before it can be advised, so real stronger setups still surface") A batch what-if
# isn't watched (GEMR35: it carries the build's current model output, not the case's), but the best rule-breaking batch
# case of each pattern of other misses is remembered (note(): one per (mode, pattern) a batch, the one with the highest
# batch DPS no kept reading beats), and Build._alt_trials gives it ONE real trial: the case made on the build (a gem
# group set / a new group added / an item equipped), the conditions and models settled as the build was settled
# (gem_settle), scored (so note() watches the settled reading like any held build), and the build put back (settled
# again, its snapshot restored if the score moved), as SEARCHB5's gem re-score trials do. Bounds (search-effort
# settings, LABELLED, not game numbers): a case is tried only when its batch DPS beats the current build's by MARGIN
# (the advice can't fire under it: the delivered build is the search's best, and a batch reading over-reads rather
# than under-reads) and beats every batch DPS already tried for that pattern; at most TRIAL_SECONDS of trials a call
# and TRIAL_SHARE of the task's time so far; none in the last TRIAL_SECONDS before the hard stop. Tree / rune / squire
# cases and an item case with an Alloy factor or a flask switch aren't tried (counted as batch_untried, an UNDER of
# the advice's recall, named in the watch). POE2_SEARCH_ALT_TRIALS=0: off (GEMR35's skip alone).
TRIALS = os.environ.get("POE2_SEARCH_ALT_TRIALS", "1") != "0"
TRIAL_SECONDS = 15.0  # (LABELLED: as state.GEM_RESCORE_SECONDS; a trial took 0.9-3.9 s, POE2T6304)
TRIAL_SHARE = 0.05  # (LABELLED: the trials' share of a task's time so far)
TRIAL_METHODS = frozenset({"gemDeltas", "itemDeltas"})
CASE_FIELD = "alt_case"  # (GEMR36: Build._scored's index of the batch case being scored; None outside a batch)


class Recorder:
    """The rule-breaking readings one search task kept (on Objective.alt_recorder)."""

    __slots__ = ("fronts", "seq", "pending", "seen", "kept", "snapshots", "snapshot_seconds", "dropped", "batch_skipped",
                 "batch_cands", "batch_tried", "batch_trials", "batch_trial_seconds", "batch_untried",
                 "batch_under_margin", "batch_no_time", "batch_best_dps", "batch_rescored", "batch_picked")

    def __init__(self) -> None:
        self.fronts: dict[str, dict[str, list[dict]]] = {m: {} for m in MODES}  # mode -> pattern key -> readings
        self.seq = 0  # bumped at each kept reading (mark / forget_since)
        self.pending: tuple[dict, dict] | None = None  # (stats, reading) last kept, until on_commit reads its setup
        self.seen = 0  # rule-breaking readings seen (any DPS)
        self.kept = 0  # readings kept on a front
        self.snapshots = 0  # setups read (one groups() call each)
        self.snapshot_seconds = 0.0
        self.dropped = 0  # readings forgotten (a press rate past the fight)
        self.batch_skipped = 0  # (GEMR35) rule-breaking batch what-ifs not watched (BATCH_FLAG)
        # (GEMR36, TRIALS) this batch's best rule-breaking case per (mode, pattern): {(mode, key): (case index, dps)}
        # (the index Build._scored sets on the objective as CASE_FIELD before it scores each case)
        self.batch_cands: dict[tuple[str, str], tuple[int, float]] = {}
        self.batch_tried: dict[tuple[str, str], float] = {}  # the highest batch DPS given a trial per (mode, pattern)
        self.batch_trials = 0  # real trials run for batch cases
        self.batch_trial_seconds = 0.0
        self.batch_untried = 0  # batch cases a trial would have been for, of a kind that isn't tried (TRIAL_METHODS)
        self.batch_under_margin = 0  # candidates under MARGIN over the build's DPS (no trial: the advice can't fire)
        self.batch_no_time = 0  # candidates left untried by the time bounds
        self.batch_best_dps = 0.0  # the highest batch DPS of a rule-breaking case (a batch over-read: diagnostic only)
        self.batch_rescored = 0  # candidates the build's own gem / item trials already settled (watched there)
        self.batch_picked = 0  # candidates past the margin, handed on for a trial


def recorder(objective: Any) -> Recorder:
    rec = getattr(objective, "alt_recorder", None)
    if rec is None:
        rec = Recorder()
        try:
            objective.alt_recorder = rec
        except AttributeError:  # (a stand-in objective without attributes: nothing kept)
            pass
    return rec


def number_of(x: Any) -> float:
    try:
        return float(x)
    except (TypeError, ValueError):
        return 0.0


def other_misses(found: list[tuple[str, float, Any]]) -> dict[str, float] | None:
    """{label: amount} of a rule-breaker's other misses (game limits and request floors; soft floors not counted), or
    None when the deficits don't hold the named-main floor (not a rule-breaker)."""
    hit, misses = False, {}
    for label, amount, hard in found:
        if label == involvement.LABEL:
            hit = hit or amount > 0
        elif hard is not None and amount > 0:  # (True: a game limit; False: a request floor. None, a soft floor)
            misses[label] = max(misses.get(label, 0.0), round(float(amount), 6))
    return misses if hit else None


def game_limits(found: list[tuple[str, float, Any]]) -> list[str]:
    """(GEMR35) The labels among a reading's misses that are game limits (hard True): no TOLERANCE for them."""
    return sorted({label for label, amount, hard in found if hard is True and amount > 0 and label != involvement.LABEL})


def breaks_only_named_main(found: list[tuple[str, float, Any]]) -> bool:
    """Whether deficits hold the named-main floor and no other game limit or request floor."""
    misses = other_misses(found)
    return misses is not None and not misses


def _key(misses: dict[str, float]) -> str:
    return "|".join(sorted(misses))


def _beats(a: dict, b: dict) -> bool:
    """Whether reading a is at least as good as b on DPS and on every miss (same pattern)."""
    return a["dps"] >= b["dps"] and all(a["misses"].get(k, 0.0) <= v + NO_WORSE for k, v in b["misses"].items())


def insert(fronts: dict[str, list[dict]], entry: dict) -> bool:
    """Put a reading on its pattern's front unless one there beats it; drop what it beats. False when not kept."""
    key = _key(entry["misses"])
    front = fronts.get(key, [])
    if any(_beats(e, entry) for e in front):
        return False
    front = [e for e in front if not _beats(entry, e)] + [entry]
    front.sort(key=lambda e: -e["dps"])
    fronts[key] = front[:FRONT_PER_KEY]
    if len(fronts) > MAX_KEYS:
        low = min(fronts, key=lambda k: fronts[k][0]["dps"])
        del fronts[low]
        if low == key:
            return False
    return entry in fronts.get(key, [])


def note(objective: Any, stats: dict, value: float) -> None:
    """Objective.score's watch (see the module note). Never raises: a reading error only loses the advice."""
    try:
        cached = getattr(objective, "_found_for", None)
        if cached is None or cached[0] is not stats:
            return  # (a penalty that never read the deficits: nothing to tell from)
        misses = other_misses(cached[1])
        if misses is None:
            return
        batch = bool(getattr(objective, BATCH_FLAG, False))
        if batch:
            # (GEMR35, POE2T34624: bt8's 3,412.9 DPS "alternative" was a gemDeltas batch case putting Concussive Runes in
            # Toxic Growth's group: PoB's nonstop shockwave, which MECHB79's Heavy Stun model cuts toward 0 on the boss,
            # never ran for it) a batch what-if is scored with the build's current model output, not the case's
            # (SEARCHB5: "one the models cut reads too high"), so it isn't watched; a held build and the settled trials
            # (the gem / item re-score trials, models run) are
            rec = recorder(objective)
            rec.batch_skipped += 1
            if TRIALS and not number_of(getattr(objective, "points_slack", 0.0)) > 0:
                _batch_candidate(objective, rec, stats, value, misses)  # (GEMR36: one real trial, TRIALS' note)
            return
        if number_of(getattr(objective, "points_slack", 0.0)) > 0:
            return  # (AUDIT91 A67-245: a screen lifted the points limit (jewels' unlock screen): over budget is no setup)
        rec = recorder(objective)
        rec.seen += 1
        dps = reading_dps(objective, stats, value)
        if not dps > 0:
            return
        mode = "full" if bool(getattr(objective, "full", False)) else "main"
        fronts = rec.fronts[mode]
        probe = {"dps": round(dps, 1), "misses": misses}
        if any(_beats(e, probe) for e in fronts.get(_key(misses), [])):
            return  # (cheap: no involvement read for a reading already beaten)
        rows = objective.involved_rows(stats)
        rep = involvement.report(rows) if rows else {"share": None, "sources": []}
        entry = {**probe, "value": round(float(value), 4), "share": rep.get("share"),
                 "sources": (rep.get("sources") or [])[:TOP_SOURCES], "setup": None, "mode": mode,
                 "limits": game_limits(cached[1])}  # (GEMR35: no TOLERANCE on these)
        if insert(fronts, entry):
            rec.kept += 1
            rec.seq += 1
            rec.pending = (stats, entry)
    except Exception:  # noqa: BLE001 (a watch, never a reason to lose a score)
        return


def reading_dps(objective: Any, stats: dict, value: float) -> float:
    """The boss DPS the watch reads for a reading (value IS boss DPS on the boss goal)."""
    goal = getattr(objective, "goal", Goal.BOSS)
    return float(value) if goal == Goal.BOSS else float(objective.dps(stats))


def _batch_candidate(objective: Any, rec: Recorder, stats: dict, value: float, misses: dict[str, float]) -> None:
    """(GEMR36, TRIALS) Remember a rule-breaking batch case as its (mode, pattern)'s candidate for a real trial when no
    kept reading beats it and it reads higher than this batch's candidate so far."""
    dps = reading_dps(objective, stats, value)
    if not dps > 0:
        return
    rec.batch_best_dps = max(rec.batch_best_dps, dps)
    mode = "full" if bool(getattr(objective, "full", False)) else "main"
    key = _key(misses)
    if any(_beats(e, {"dps": round(dps, 1), "misses": misses}) for e in rec.fronts[mode].get(key, [])):
        return
    slot = (mode, key)
    case = getattr(objective, CASE_FIELD, None)
    if case is None or dps <= rec.batch_tried.get(slot, 0.0) or dps <= rec.batch_cands.get(slot, (None, 0.0))[1]:
        return
    rec.batch_cands[slot] = (int(case), dps)


def batch_begin(objective: Any) -> None:
    """(GEMR36) Build._deltas, before a batch: this batch's candidates start empty."""
    rec = getattr(objective, "alt_recorder", None)
    if rec is not None:
        rec.batch_cands = {}


def batch_picks(objective: Any, current_dps: float) -> list[tuple[int, float, tuple[str, str]]]:
    """(GEMR36, TRIALS) This batch's candidates worth a real trial, highest batch DPS first: [(case index, dps, (mode, key))]
    for each whose batch DPS beats `current_dps` (the build's) by MARGIN. Clears the batch's candidates."""
    rec = getattr(objective, "alt_recorder", None)
    if rec is None or not TRIALS or not ON:
        return []
    cands, rec.batch_cands = rec.batch_cands, {}
    need = max(float(current_dps), 0.0) * (1.0 + MARGIN)
    picks = [(i, dps, slot) for slot, (i, dps) in cands.items() if dps >= need and dps > 0]
    rec.batch_under_margin += len(cands) - len(picks)
    rec.batch_picked += len(picks)
    return sorted(picks, key=lambda x: -x[1])


def batch_tried(objective: Any, slot: tuple[str, str], dps: float, seconds: float) -> None:
    """(GEMR36) A batch case's real trial ran: no other case of its pattern reading no higher gets one."""
    rec = getattr(objective, "alt_recorder", None)
    if rec is None:
        return
    rec.batch_tried[slot] = max(rec.batch_tried.get(slot, 0.0), float(dps))
    rec.batch_trials += 1
    rec.batch_trial_seconds += float(seconds)


def batch_untried(objective: Any, n: int = 1, why: str = "kind") -> None:
    """(GEMR36) `n` candidates left untried here: of a kind that isn't tried ("kind"), by the time bounds ("time"), or
    already settled by the build's own gem / item re-score trials ("rescored": SEARCHB6's hooked supports, the model-read
    items), whose settled reading the watch read there."""
    rec = getattr(objective, "alt_recorder", None)
    if rec is not None and n > 0:
        if why == "rescored":
            rec.batch_rescored += n
        elif why == "time":
            rec.batch_no_time += n
        else:
            rec.batch_untried += n


def on_commit(build: Any) -> None:
    """Build._committed's hook: the reading it just scored was kept, so the build holds that candidate: read its setup
    (one groups() call). Never raises."""
    try:
        rec = getattr(build.objective, "alt_recorder", None)
        if rec is None or rec.pending is None or rec.pending[0] is not build.stats:
            return
        entry = rec.pending[1]
        rec.pending = None
        start = time.perf_counter()
        from builder.search import models

        scales = getattr(build.objective, "press_scales", None) or {}
        entry["setup"] = setup_of(build.groups(), getattr(build, "equipped", None) or {}, models.press_choices(build),
                                  scales.get(models.MAIN_TIME))
        rec.snapshots += 1
        rec.snapshot_seconds += time.perf_counter() - start
    except Exception:  # noqa: BLE001
        return


# (GEMR35; the manager 19 Dec 08:59: "an alternative that says 'a 23x stronger setup exists' but can't say WHAT it is
# isn't usable") Most rule-breaking readings are WHAT-IFS: a batch case (Build._deltas: gemDeltas / itemDeltas /
# nodeDeltas / characterRuneDeltas / squireGearDeltas) or a trial the build makes and undoes (an item equipped, a gem
# group set, then put back), scored on top of the build without the build holding it, so on_commit never read their
# setup (POE2T34622: 3,412.9 DPS, "its exact gems and items weren't recorded"). on_whatif: when such a reading has just
# been kept as the TOP of its pattern's front (bounded: FRONT_PER_KEY x MAX_KEYS x 2 modes at most, one groups() call
# each), it reads the build's setup at that moment (the base the case was tried on) and the case's change in plain
# words (describe_case); the advice shows both. A PoB code isn't made for it: the build doesn't hold the case (an
# export would be the base's, not the setup's) and an exportXml per new best is not cheap.
def item_label(raw: str | None) -> str:
    """An item's name (and base, when it differs) from its raw text; "" unread."""
    lines = [x.strip() for x in (raw or "").splitlines() if x.strip()]
    for i, line in enumerate(lines):
        if line.lower().startswith("rarity:"):
            name = lines[i + 1] if i + 1 < len(lines) else ""
            base = lines[i + 2] if i + 2 < len(lines) and line.split(":", 1)[1].strip().upper() in ("RARE", "UNIQUE")                 and not lines[i + 2].startswith("-") and ":" not in lines[i + 2] else ""
            return f"{name} ({base})" if base and base != name else name
    return lines[0] if lines and ":" not in lines[0] else ""


def _group_skill(group: dict) -> str:
    return next((x["name"] for x in group.get("gems") or [] if x.get("name") and not x.get("support")), "")


def describe_case(method: str, case: dict | None, groups: list[dict] | None = None,
                  nodes: dict | None = None) -> list[str]:
    """The change a what-if case makes, in plain words ([] for none / an unknown kind)."""
    if not case:
        return []
    by_index = {g.get("index"): g for g in groups or []}
    if method == "gemDeltas":
        if case.get("newGroup"):
            return ["adds the skill group " + " + ".join(case["newGroup"])]
        group = by_index.get(case.get("group")) or {}
        gems = [x for x in group.get("gems") or []]
        slot = int(case.get("slot") or 0)
        old = gems[slot - 1]["name"] if 0 < slot <= len(gems) else None
        where = _group_skill(group) or f"group {case.get('group')}"
        if case.get("remove"):
            return [f"removes {old or 'a gem'} from {where}'s group"]
        return [f"puts {case.get('gem')} into {where}'s group" + (f" in place of {old}" if old and old != case.get("gem")
                                                                    else "")]
    if method in ("itemDeltas", "squireGearDeltas"):
        return [f"wears {item_label(case.get('raw')) or 'nothing'} in {case.get('slot')}"]
    if method == "characterRuneDeltas":
        return [f"socket {case.get('rune') or 'no rune'} in {case.get('slot')}"]
    if method == "nodeDeltas":
        name = lambda n: ((nodes or {}).get(n) or {}).get("name") or f"node {n}"  # noqa: E731
        out = []
        if case.get("add"):
            out.append("allocates " + ", ".join(name(n) for n in list(case["add"])[:6])
                       + (f" and {len(case['add']) - 6} more" if len(case["add"]) > 6 else ""))
        if case.get("remove"):
            out.append("refunds " + ", ".join(name(n) for n in list(case["remove"])[:6])
                       + (f" and {len(case['remove']) - 6} more" if len(case["remove"]) > 6 else ""))
        if case.get("switch"):
            out.append(f"switches {name(case['switch'][0])}")
        return out
    return []


def apply_case(setup: dict, method: str, case: dict | None, groups: list[dict] | None = None,
               is_support=lambda name: False) -> dict:
    """(GEMR35) `setup` (setup_of the build the case was tried on) with the case's gem / item change made, so the
    advice shows the setup as it was scored (POE2T34623: Concussive Runes, put into Toxic Growth's group, did 86% of the
    damage but wasn't in the build's groups). Tree and rune cases change no group or item: as it was."""
    if not case:
        return setup
    out = {**setup, "groups": [dict(g, supports=list(g["supports"]), also=list(g["also"]))
                               for g in setup.get("groups") or []], "gear": dict(setup.get("gear") or {})}
    if method == "gemDeltas":
        if case.get("newGroup"):
            names = list(case["newGroup"])
            actives = [n for n in names if not is_support(n)]
            supports = sorted(n for n in names if is_support(n))
            if any(g["skill"] == (actives or [None])[0] and sorted(g["supports"]) == supports for g in out["groups"]):
                return out  # (GEMR36: a real trial added the group to the build before the setup was read)
            if actives:
                out["groups"].append({"skill": actives[0], "also": actives[1:], "enabled": True,
                                      "supports": [n for n in names if is_support(n)]})
            return out
        group = next((g for g in groups or [] if g.get("index") == case.get("group")), None)
        skill = _group_skill(group or {})
        target = next((g for g in out["groups"] if g["skill"] == skill), None)
        if target is None:
            return out
        gems = [x for x in (group or {}).get("gems") or [] if x.get("name")]
        slot = int(case.get("slot") or 0)
        old = gems[slot - 1]["name"] if 0 < slot <= len(gems) else None
        for bucket in ("supports", "also"):
            if old in target[bucket] and old != case.get("gem"):
                target[bucket].remove(old)
        name = case.get("gem")
        if name and not case.get("remove") and name != skill and name not in target["supports"] + target["also"]:
            target["supports" if is_support(name) else "also"].append(name)
        return out
    if method in ("itemDeltas", "squireGearDeltas") and case.get("slot"):
        label = item_label(case.get("raw"))
        if label:
            out["gear"][case["slot"]] = label
        else:
            out["gear"].pop(case["slot"], None)
    return out


def on_whatif(build: Any, method: str, case: dict | None, stats: dict) -> None:
    """(GEMR35, the note above) A what-if just scored (`stats`, its `case` by `method`): if the watch kept it as the top
    of its pattern's front, read the build's setup now and the case's change. Never raises."""
    try:
        rec = getattr(build.objective, "alt_recorder", None)
        if rec is None or rec.pending is None or rec.pending[0] is not stats:
            return
        entry = rec.pending[1]
        rec.pending = None
        front = rec.fronts.get(entry.get("mode", "full"), {}).get(_key(entry["misses"])) or []
        if not front or front[0] is not entry:
            return  # (bounded: only a pattern's top reading gets a snapshot)
        start = time.perf_counter()
        from builder.search import models

        groups = build.groups()
        scales = getattr(build.objective, "press_scales", None) or {}
        ctx = getattr(build, "ctx", None)
        known = getattr(ctx, "all_gems", None) or getattr(ctx, "gems", None) or {}
        entry["setup"] = apply_case(setup_of(groups, getattr(build, "equipped", None) or {}, models.press_choices(build),
                                             scales.get(models.MAIN_TIME)), method, case, groups,
                                    lambda n: bool((known.get(n) or {}).get("support")))
        entry["whatif"] = describe_case(method, case, groups, getattr(getattr(build, "ctx", None), "nodes", None))
        rec.snapshots += 1
        rec.snapshot_seconds += time.perf_counter() - start
    except Exception:  # noqa: BLE001
        return


def setup_of(groups: list[dict], equipped: dict, press: dict | None = None, main_time: Any = None) -> dict:
    """{"groups": [{"skill", "also", "supports", "enabled"}], "gear": {slot: item name}, "press": {skill: uses a
    second}, "main_time": the main skill's share of your time} of a build (bridge groups and Build.equipped's
    ItemOptions, or the result's described gear dicts; press = models.press_choices, main_time = press_scales'
    MAIN_TIME, None unread). (POE2T24601, bt8: the alternative had the delivered build's gems and items; only its play
    differed, which the diff didn't show.)"""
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
    return {"groups": out, "gear": gear, "press": {k: round(number_of(v), 3) for k, v in (press or {}).items()},
            "main_time": None if main_time is None else round(number_of(main_time), 4)}


def _copy_fronts(fronts: dict[str, dict[str, list[dict]]]) -> dict[str, dict[str, list[dict]]]:
    return {m: {k: list(v) for k, v in f.items()} for m, f in fronts.items()}


def mark(objective: Any) -> tuple[int, dict]:
    rec = recorder(objective)
    return rec.seq, _copy_fronts(rec.fronts)


def forget_since(objective: Any, marked: tuple[int, dict]) -> None:
    """Undo the readings kept since mark() (a press trial whose rate ran past the fight: not a setup to play)."""
    rec = getattr(objective, "alt_recorder", None)
    if rec is None or rec.seq == marked[0]:
        return
    rec.fronts = _copy_fronts(marked[1])
    rec.seq = marked[0]
    rec.pending = None
    rec.dropped += 1


def task_field(objective: Any) -> dict | None:
    """What a task's result carries ("alt_advice"): the kept readings and the watch's cost; None with nothing seen."""
    rec = getattr(objective, "alt_recorder", None)
    if not ON or rec is None:
        return None
    return {"fronts": _copy_fronts(rec.fronts), "seen": rec.seen, "kept": rec.kept, "snapshots": rec.snapshots,
            "snapshot_seconds": round(rec.snapshot_seconds, 4), "dropped": rec.dropped,
            "batch_skipped": rec.batch_skipped, "batch_trials": rec.batch_trials,
            "batch_trial_seconds": round(rec.batch_trial_seconds, 4), "batch_untried": rec.batch_untried,
            "batch_under_margin": rec.batch_under_margin, "batch_no_time": rec.batch_no_time,
            "batch_best_dps": round(rec.batch_best_dps, 1), "batch_rescored": rec.batch_rescored,
            "batch_picked": rec.batch_picked}


def better(kept: dict | None, field: dict | None) -> dict | None:
    """The run's pool over tasks: every task's fronts merged (insert), the watch's costs summed."""
    if not field:
        return kept
    if not kept:
        return {**field, "fronts": _copy_fronts(field.get("fronts") or {m: {} for m in MODES})}
    fronts = _copy_fronts(kept.get("fronts") or {m: {} for m in MODES})
    for mode, by_key in (field.get("fronts") or {}).items():
        target = fronts.setdefault(mode, {})
        for entries in by_key.values():
            for entry in entries:
                insert(target, entry)
    return {"fronts": fronts, **{k: round((kept.get(k) or 0) + (field.get(k) or 0), 4) for k in WATCH_KEYS},
            "batch_best_dps": max(number_of(kept.get("batch_best_dps")), number_of(field.get("batch_best_dps")))}


def watch(pooled: dict | None, final: dict | None = None) -> dict | None:
    """The watch's cost over the run (readings seen / kept, setups read and their seconds, readings dropped). With the
    delivered build (GEMR35: POE2T34618, bt8 saw 93 rule-breakers, kept 15, and no advice, and the result couldn't say
    why): why it did or didn't fire: the best kept reading's DPS (any mode), the best QUALIFYING one's (qualifies(), the
    delivered build's requirement basis) and the DPS it needed (the delivered DPS x (1 + MARGIN)). Read-only."""
    if not pooled:
        return None
    out = {k: pooled.get(k) for k in WATCH_KEYS}
    out["batch_best_dps"] = pooled.get("batch_best_dps")
    if final is not None:
        kept = [e for m in MODES for entries in ((pooled.get("fronts") or {}).get(m) or {}).values() for e in entries]
        best = best_qualifying(pooled, final)
        top = max(kept, key=lambda e: number_of(e.get("dps")), default=None)
        basis = delivered_misses(final)
        # (the requirements that keep the best kept reading out: each it misses that the delivered build meets, or
        # misses by more: {label: [its miss, the delivered build's]})
        out["best_kept_blocked_by"] = {k: [round(number_of(v), 4), round(basis.get(k, 0.0), 4)]
                                       for k, v in sorted((top or {}).get("misses", {}).items())
                                       if not qualifies({"misses": {k: v}, "limits": top.get("limits") or ()}, basis)
                                       } if top else {}
        out["best_kept_mode"] = top.get("mode", "full") if top else None
        out["best_kept_share"] = top.get("share") if top else None
        out.update({"best_kept_dps": round(max((number_of(e.get("dps")) for e in kept), default=0.0), 1),
                    "best_qualifying_dps": round(number_of(best["dps"]), 1) if best else None,
                    "best_qualifying_mode": best.get("mode", "full") if best else None,
                    "needed_dps": round(number_of(final.get("dps")) * (1.0 + MARGIN), 1)})
    return out


def delivered_misses(final: dict) -> dict[str, float]:
    """{label: amount} of the delivered build's misses on the same basis (game limits and request floors, the named-main
    floor itself not counted)."""
    out = {}
    for d in final.get("deficits") or []:
        if d.get("hard") is not None and d.get("label") != involvement.LABEL and number_of(d.get("amount")) > 0:
            out[d["label"]] = max(out.get(d["label"], 0.0), number_of(d["amount"]))
    return out


def qualifies(entry: dict, delivered: dict[str, float]) -> bool:
    """The manager's basis (13 Dec 14:57): it misses no requirement the delivered build meets, each no worse."""
    limits = set(entry.get("limits") or ())  # (GEMR35: game limits strict; a request floor within TOLERANCE)
    return all(v <= delivered.get(k, 0.0) + (NO_WORSE if k in limits else TOLERANCE + NO_WORSE)
               and (k in delivered or k not in limits) for k, v in entry["misses"].items())


def worse_misses(entry: dict, delivered: dict[str, float]) -> list[tuple[str, float, float]]:
    """(GEMR35) [(label, its miss, the delivered build's)] for each request floor this reading misses by more than the
    delivered build (within TOLERANCE, or it wouldn't qualify)."""
    return [(k, v, delivered.get(k, 0.0)) for k, v in sorted(entry["misses"].items())
            if v > delivered.get(k, 0.0) + NO_WORSE]


def best_qualifying(pooled: dict, final: dict) -> dict | None:
    """The highest-DPS qualifying reading, Full DPS first (A67-244), else the main-group one."""
    basis = delivered_misses(final)
    for mode in MODES:
        found = [e for entries in ((pooled.get("fronts") or {}).get(mode) or {}).values() for e in entries
                 if qualifies(e, basis)]
        if found:
            return max(found, key=lambda e: e["dps"])
    return None


def _named_groups(setup: dict | None) -> dict[str, dict]:
    return {g["skill"]: g for g in (setup or {}).get("groups") or [] if g.get("enabled", True)}


def differences(alt_setup: dict | None, delivered: dict) -> dict:
    """What the alternative's setup changes against the delivered build's: skills added / gone, supports per skill,
    items per slot. Empty lists where the alternative's setup wasn't read."""
    if not alt_setup:
        return {"read": False, "skills_added": [], "skills_dropped": [], "supports": [], "gear": [], "press": [],
                "main_time": None}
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
    pa, pd = alt_setup.get("press") or {}, delivered.get("press") or {}
    press = [{"skill": k, "alternative": pa.get(k, 0.0), "delivered": pd.get(k, 0.0)} for k in sorted(set(pa) | set(pd))
             if abs(number_of(pa.get(k, 0.0)) - number_of(pd.get(k, 0.0))) > 1e-3]
    return {"read": True, "skills_added": [{"skill": s, "supports": a[s]["supports"]} for s in sorted(set(a) - set(d))],
            "skills_dropped": sorted(set(d) - set(a)), "supports": supports, "gear": gear, "press": press,
            "main_time": alt_setup.get("main_time")}


def advise(named: str | None, pooled: dict | None, final: dict) -> dict | None:
    """The result's "alternative_advice" (None when it doesn't fire): the best qualifying rule-breaking reading the run
    saw (best_qualifying), when its boss DPS beats the delivered build's by MARGIN or more."""
    if not ON or not named or not pooled:
        return None
    alt = best_qualifying(pooled, final)
    if not alt:
        return None
    delivered = float(final.get("dps") or 0.0)
    if delivered > 0 and alt["dps"] < delivered * (1.0 + MARGIN):
        return None
    if delivered <= 0 and not alt["dps"] > 0:
        return None
    diff = differences(alt.get("setup"), setup_of(final.get("groups") or [], final.get("gear") or {},
                                                  final.get("press_choices") or {}))
    # (AUDIT91 nit) the sources that take over: those the named main is involved in under half (a partly involved row,
    # e.g. a trigger it mostly feeds, is still the main's, not a skill to name instead)
    takers = [s for s in alt.get("sources") or [] if (s.get("involved") or 0.0) < involvement.INVOLVED_SHARE
              and number_of(s.get("share")) >= 0.01]  # (a source under 1% doesn't take anything over)
    gain = alt["dps"] / delivered - 1.0 if delivered > 0 else None
    also = sorted(alt.get("misses") or {})
    return {"dps": alt["dps"], "delivered_dps": round(delivered, 1), "gain": None if gain is None else round(gain, 4),
            "named_main": named, "named_share": alt.get("share"), "required_share": involvement.INVOLVED_SHARE,
            "sources": alt.get("sources") or [], "takes_over": [s["name"] for s in takers[:3]],
            "changes": diff, "margin": MARGIN, "confidence": CONFIDENCE,
            "mode": alt.get("mode", "full"),  # (A67-244: "full" like the delivered build; "main": main-group DPS only)
            "delivered_meets_rule": delivered_meets_rule(final),  # (None: not read)
            # (the manager 13 Dec 14:57) the requirements it also misses, each no worse than this build misses it, but
            # (GEMR35, the manager 19 Dec 08:47) a request floor may be worse by up to TOLERANCE: those listed here
            "also_misses": also,
            "worse_misses": [{"requirement": k, "short": round(v, 4), "delivered_short": round(d, 4)}
                             for k, v, d in worse_misses(alt, delivered_misses(final))],
            "tolerance": TOLERANCE,
            # (GEMR35, the manager 08:59) WHAT the setup is: its skill groups and items (the build's at the moment it
            # was read) and, for a what-if, the change tried on top (None / []: not recorded)
            "setup": alt.get("setup"), "whatif": alt.get("whatif") or [],
            "breaks": f"{named} is involved in {_pct(alt.get('share'))} of this setup's damage, under the "
                      f"> {involvement.INVOLVED_SHARE:.0%} your request asks for, so it is not the delivered build",
            "text": advice_text(named, alt, delivered, gain, takers, diff, delivered_meets_rule(final),
                                worse_misses(alt, delivered_misses(final))),
            "watch": watch(pooled)}


def delivered_meets_rule(final: dict) -> bool | None:
    share = (final.get("involvement") or {}).get("share")
    return None if share is None else float(share) > involvement.INVOLVED_SHARE


def _pct(share: Any) -> str:
    return "an unread share" if share is None else f"{float(share):.0%}"


def advice_text(named: str, alt: dict, delivered: float, gain: float | None, takers: list[dict], diff: dict,
                meets: bool | None = None, worse: list[tuple[str, float, float]] = ()) -> str:
    """The plain-English note (Run.result's notes)."""
    head = (f"Alternative advice: the search also saw a setup with {alt['dps']:,.0f} boss DPS"
            + (f", {gain:.0%} more than this build's {delivered:,.0f}" if gain is not None else "")
            + f", but {named} is involved in only {_pct(alt.get('share'))} of its damage, so it breaks your "
            "named-main rule"
            + (" (this build doesn't meet that rule either: see the WARNING above)" if meets is False else "")
            + " and wasn't delivered."
            + (" (Read as the main group's DPS only: the search's mid-run scoring, so it errs low.)"
               if alt.get("mode") == "main" else ""))
    parts = []
    if takers:
        outside = sum(float(t.get("share") or 0.0) for t in takers)
        parts.append(("Most of its damage comes from " if outside > 0.5 else "Its damage outside the main comes from ")
                     + ", ".join(f"{t['name']} ({float(t.get('share') or 0.0):.0%})" for t in takers[:3]))
    if diff.get("read"):
        for s in diff["skills_added"][:3]:
            parts.append(f"it adds {s['skill']}" + (f" with {', '.join(s['supports'])}" if s["supports"] else ""))
        if diff["skills_dropped"]:
            parts.append("it drops " + ", ".join(diff["skills_dropped"][:3]))
        for s in diff["supports"][:3]:
            bits = ([f"adds {', '.join(s['add'])}"] if s["add"] else []) + (
                [f"removes {', '.join(s['remove'])}"] if s["remove"] else [])
            parts.append(f"{s['skill']} " + " and ".join(bits))
        worn = [g for g in diff["gear"] if g["alternative"]]  # (GEMR35: the items by name, not only their slots)
        empty = len(diff["gear"]) - len(worn)
        if worn:
            parts.append("different items: " + ", ".join(f"{g['slot']} {g['alternative']}" for g in worn[:5])
                         + (f" and {len(worn) - 5} more" if len(worn) > 5 else ""))
        if empty:
            parts.append(f"{empty} slot{'s' if empty > 1 else ''} still empty when it was read")
        for row in diff.get("press") or []:
            parts.append(f"it uses {row['skill']} {number_of(row['alternative']):.2g} times a second (this build: "
                         f"{number_of(row['delivered']):.2g})")
        if not any(diff.get(k) for k in ("skills_added", "skills_dropped", "supports", "gear", "press")):
            parts.append("it has this build's gems and items: the difference is in how it's played")
        if diff.get("main_time") is not None:
            parts.append(f"{named} gets {number_of(diff['main_time']):.0%} of your time in it")
        if alt.get("whatif"):  # (GEMR35: a what-if: the change tried on the build of that moment)
            parts.append("on that build the search tried: " + "; ".join(alt["whatif"][:3]))
        groups = [g for g in ((alt.get("setup") or {}).get("groups") or []) if g.get("enabled", True)]
        lead = sorted(groups, key=lambda g: g["skill"] not in {t["name"] for t in takers})[:3]
        if lead:  # (GEMR35: its skills with their supports, the ones that take over first)
            parts.append("its skills: " + "; ".join(g["skill"] + (f" with {', '.join(g['supports'])}" if g["supports"]
                                                                  else "") for g in lead))
    else:
        parts.append("its exact gems and items weren't recorded (it was read as a what-if, not a held build)")
    worse_of = {k: (v, d) for k, v, d in worse}
    also = [k for k in sorted(alt.get("misses") or {}) if k not in worse_of]
    if also:
        parts.append("like this build it also misses " + ", ".join(also[:4])
                     + (f" and {len(also) - 4} more" if len(also) > 4 else "") + " (each by no more than this build)")
    for k, (v, d) in sorted(worse_of.items()):  # (GEMR35: a request floor within TOLERANCE, said plainly)
        parts.append(f"this setup needs about {v - d:.0%} more of your {k} requirement to match this build "
                     f"({v:.0%} short of it, this build {d:.0%} short)" if d > 0 else
                     f"this setup falls {v:.0%} short of your {k} requirement, which this build meets")
    tail = (f" It is a mid-search reading ({CONFIDENCE} confidence: its gear and tree weren't finished for it), shown "
            f"because it beats this build by at least {MARGIN:.0%}. To try it, drop the main-skill requirement or name "
            + (takers[0]["name"] if takers else "the skill that takes over") + " as the main skill.")
    return head + " " + "; ".join(p[0].upper() + p[1:] for p in parts[:1]) + (
        ("; " + "; ".join(parts[1:])) if len(parts) > 1 else "") + "." + tail


__all__ = ["ON", "MARGIN", "TOLERANCE", "TRIALS", "batch_begin", "batch_picks", "batch_tried", "batch_untried",
           "reading_dps", "game_limits", "worse_misses", "Recorder", "recorder", "note", "on_commit", "mark", "forget_since", "task_field", "better",
           "advise", "setup_of", "differences", "breaks_only_named_main", "other_misses", "qualifies", "best_qualifying",
           "delivered_misses", "insert", "watch"]
