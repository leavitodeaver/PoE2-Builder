"""(MAINRULE2; THE USER, 19 Dec 2026 LATER, card "One list, flag + variant (Recommended)"; memory named-main-involvement's
last section) The VARIANT watch: for each REQUIRED skill, the best build the search saw in which that skill CARRIES the
damage (out-damages every skill the search added: involvement.verdict's per-skill "carries"). The result offers it for a
required skill that ended up FLAGGED (a skill the search added out-damages it in the delivered build): its DPS and what
changes (skills, supports, items, presses). Nothing here changes a score, a choice or a number.

It REPLACES ADVICE1's alternative advice (THE USER's card, 12 Dec: a setup 25%+ stronger that broke the named-main rule):
that existed because the named-main floor could force a weaker build. With no floor (THE USER 19 Dec: one list of
required skills, the search maximizes total boss DPS), the delivered build IS the best found, so the useful advice runs
the other way: what the build looks like when a required skill the search side-lined carries it.

How it watches (the machinery ADVICE1 built, its trigger changed):
- Objective.score calls note() for every reading it scores while the request has required skills (objective.involvement
  set: Assumptions.involvement_weights, the required skills as the mains). A reading is kept for skill S when S carries
  in it. Its misses (game limits and request floors; soft floors such as the default survive floor don't count, as they
  never make a build infeasible) are kept with it as {label: amount}.
- THE SAME REQUIREMENT BASIS AS THE DELIVERED BUILD (the manager 13 Dec 14:57, after POE2T24600): a reading QUALIFIES
  when it misses no requirement the delivered build meets, and each one it misses it misses by no more than the delivered
  build does. The delivered build is known only at the end, so the watch keeps, PER REQUIRED SKILL and per pattern of
  misses (the set of labels), the readings no other reading beats on DPS and on every miss at once (a small Pareto front:
  FRONT_PER_KEY a pattern, MAX_KEYS patterns a skill, the lowest-DPS pattern dropped first), and variants() picks the
  highest-DPS qualifying one.
- Build._committed calls on_commit(): when the reading it just scored was kept, the build HOLDS that candidate, so its
  setup is read then (one groups() call). A reading scored as a what-if keeps its damage split but no setup.
- The press round discards readings whose press rate runs past the fight (PRESS_FIT, an OVERCOUNT): mark() /
  forget_since().
- No reading is kept while objective.points_slack > 0 (AUDIT91 A67-245: jewels' unlock screen lifts the points limit).
- One set of fronts per scoring mode (AUDIT91 A67-244): "full" (Full-DPS objectives, the delivered build's measure) and
  "main" (main-group objectives); never compared together; variants() uses "full" when any qualifies.
- Each task's result carries task_field(objective) ("alt_advice"); Run pools them (better()), and Run.result adds
  variants() for the flagged required skills.

Where the variants come from: every search task's readings (the skeletons the screen passed on, each with its own central
skill, and every candidate inside each search). The screen's own one-shot readings (no tree, starting gear) are not
pooled: a required skill whose central-skill setups the screen didn't pass on gets "none found" with that said.

CONFIDENCE LOW: a variant is a MID-SEARCH reading (its gear / tree weren't finished for it, its state not settled to rest
or re-scored). POE2_SEARCH_ALT_ADVICE=0 switches the whole watch off.
"""

from __future__ import annotations

import os
import time
from typing import Any

from builder.request.schema import Objective as Goal  # (objective.py imports it too: no cycle)
from builder.search import involvement  # (no import back: involvement imports only os, re, typing)

ON = os.environ.get("POE2_SEARCH_ALT_ADVICE", "1") != "0"
CONFIDENCE = "LOW"  # (a mid-search reading, not finished or re-scored: see the module note)
TOP_SOURCES = 5
FRONT_PER_KEY = 4  # (readings kept for one pattern of misses: a search bound, not a game number)
MAX_KEYS = 8  # (patterns kept per required skill and mode: a search bound)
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
# settings, LABELLED, not game numbers): a case is tried only when its batch DPS beats every batch DPS already tried
# for that pattern (TRAIN188 merge with mainrule-1: GEMR36 also required it to beat the build's DPS by the advice MARGIN
# of 25%; MAINRULE2 retired that margin with THE USER's one required-skills list (19 Dec): a variant is offered for
# any flagged skill and may sit UNDER the build's DPS, so a margin over the build would never try those; no margin
# now, the time bounds below cap the cost; batch_under_margin stays in the watch, always 0); at most TRIAL_SECONDS of trials a call
# and TRIAL_SHARE of the task's time so far; none in the last TRIAL_SECONDS before the hard stop. Tree / rune / squire
# cases and an item case with an Alloy factor or a flask switch aren't tried (counted as batch_untried, an UNDER of
# the advice's recall, named in the watch). POE2_SEARCH_ALT_TRIALS=0: off (GEMR35's skip alone).
TRIALS = os.environ.get("POE2_SEARCH_ALT_TRIALS", "1") != "0"
TRIAL_SECONDS = 15.0  # (LABELLED: as state.GEM_RESCORE_SECONDS; a trial took 0.9-3.9 s, POE2T6304)
TRIAL_SHARE = 0.05  # (LABELLED: the trials' share of a task's time so far)
TRIAL_METHODS = frozenset({"gemDeltas", "itemDeltas"})
CASE_FIELD = "alt_case"  # (GEMR36: Build._scored's index of the batch case being scored; None outside a batch)


class Recorder:
    """The carrying readings one search task kept (on Objective.alt_recorder)."""

    __slots__ = ("fronts", "seq", "pending", "seen", "kept", "snapshots", "snapshot_seconds", "dropped", "batch_skipped",
                 "batch_cands", "batch_tried", "batch_trials", "batch_trial_seconds", "batch_untried",
                 "batch_under_margin", "batch_no_time", "batch_best_dps", "batch_rescored", "batch_picked")

    def __init__(self) -> None:
        # mode -> required skill -> pattern key -> readings
        self.fronts: dict[str, dict[str, dict[str, list[dict]]]] = {m: {} for m in MODES}
        self.seq = 0  # bumped at each kept reading (mark / forget_since)
        self.pending: tuple[dict, dict] | None = None  # (stats, reading) last kept, until on_commit reads its setup
        self.seen = 0  # readings looked at (any DPS)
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
        self.batch_under_margin = 0  # (always 0 since MAINRULE2 retired the margin: TRIALS' note; kept for the watch)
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


def other_misses(found: list[tuple[str, float, Any]]) -> dict[str, float]:
    """{label: amount} of a reading's misses (game limits and request floors; soft floors and the A/B share floor,
    involvement.LABEL, not counted)."""
    misses = {}
    for label, amount, hard in found:
        if label != involvement.LABEL and hard is not None and amount > 0:  # (True: a game limit; False: a request floor)
            misses[label] = max(misses.get(label, 0.0), round(float(amount), 6))
    return misses


def game_limits(found: list[tuple[str, float, Any]]) -> list[str]:
    """(GEMR35) The labels among a reading's misses that are game limits (hard True): no TOLERANCE for them."""
    return sorted({label for label, amount, hard in found if hard is True and amount > 0 and label != involvement.LABEL})


def _key(misses: dict[str, float]) -> str:
    return "|".join(sorted(misses))


def _beats(a: dict, b: dict) -> bool:
    """Whether reading a is at least as good as b on DPS and on every miss (same pattern)."""
    return a["dps"] >= b["dps"] and all(a["misses"].get(k, 0.0) <= v + NO_WORSE for k, v in b["misses"].items())


def insert(fronts: dict[str, list[dict]], entry: dict) -> bool:
    """Put a reading on its pattern's front (one required skill's) unless one there beats it; drop what it beats. False
    when not kept."""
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
    """Objective.score's watch (see the module note). Never raises: a reading error only loses a variant."""
    try:
        cached = getattr(objective, "_found_for", None)
        if cached is None or cached[0] is not stats:
            return  # (a penalty that never read the deficits: nothing to tell from)
        required = involvement.mains_of(objective)
        if not required:
            return
        misses = other_misses(cached[1])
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
        by_skill = rec.fronts[mode]
        probe = {"dps": round(dps, 1), "misses": misses}
        key = _key(misses)
        if all(any(_beats(e, probe) for e in (by_skill.get(m) or {}).get(key, [])) for m in required):
            return  # (cheap: no involvement read for a reading every required skill's front already beats)
        rows = objective.involved_rows(stats)
        rule = involvement.verdict(rows, required) if rows else None
        carriers = [m["name"] for m in (rule or {}).get("mains") or [] if m.get("carries")]
        if not carriers:
            return
        rep = involvement.report(rows)
        entry = {**probe, "value": round(float(value), 4), "rule": {k: v for k, v in rule.items() if k != "others"},
                 "carries": carriers, "sources": (rep.get("sources") or [])[:TOP_SOURCES], "setup": None, "mode": mode,
                 "limits": game_limits(cached[1])}  # (GEMR35: no TOLERANCE on these)
        kept = False
        for m in carriers:
            kept = insert(by_skill.setdefault(m, {}), entry) or kept
        if kept:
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
    probe = {"dps": round(dps, 1), "misses": misses}
    required = involvement.mains_of(objective) or []
    by_skill = rec.fronts[mode]
    if required and all(any(_beats(e, probe) for e in (by_skill.get(m) or {}).get(key, [])) for m in required):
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
    for each (TRAIN188 merge: no margin over `current_dps`, the build's, since MAINRULE2's one list; TRIALS' note).
    Clears the batch's candidates."""
    rec = getattr(objective, "alt_recorder", None)
    if rec is None or not TRIALS or not ON:
        return []
    cands, rec.batch_cands = rec.batch_cands, {}
    picks = [(i, dps, slot) for slot, (i, dps) in cands.items() if dps > 0]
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
        by_skill = rec.fronts.get(entry.get("mode", "full"), {})
        key = _key(entry["misses"])
        if not any(((by_skill.get(m) or {}).get(key) or [None])[0] is entry for m in entry.get("carries") or []):
            return  # (bounded: only a pattern's top reading, on a skill it carries, gets a snapshot)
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
    second}, "main_time": the central skill's share of your time} of a build (bridge groups and Build.equipped's
    ItemOptions, or the result's described gear dicts; press = models.press_choices, main_time = press_scales'
    MAIN_TIME, None unread). (POE2T24601, bt8: a setup with the delivered build's gems and items differed only in its
    play, which the diff didn't show.)"""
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


def _copy_fronts(fronts: dict) -> dict:
    return {m: {s: {k: list(v) for k, v in by_key.items()} for s, by_key in (f or {}).items()}
            for m, f in (fronts or {}).items()}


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
    """The run's pool over tasks: every task's fronts merged (insert, per required skill), the watch's costs summed."""
    if not field:
        return kept
    if not kept:
        return {**field, "fronts": _copy_fronts(field.get("fronts") or {m: {} for m in MODES})}
    fronts = _copy_fronts(kept.get("fronts") or {m: {} for m in MODES})
    for mode, by_skill in (field.get("fronts") or {}).items():
        target = fronts.setdefault(mode, {})
        for skill, by_key in (by_skill or {}).items():
            into = target.setdefault(skill, {})
            for entries in by_key.values():
                for entry in entries:
                    insert(into, entry)
    return {"fronts": fronts, **{k: round((kept.get(k) or 0) + (field.get(k) or 0), 4) for k in WATCH_KEYS},
            "batch_best_dps": max(number_of(kept.get("batch_best_dps")), number_of(field.get("batch_best_dps")))}


def watch(pooled: dict | None, final: dict | None = None) -> dict | None:
    """The watch's cost over the run (readings seen / kept, setups read and their seconds, readings dropped, batch
    what-ifs skipped). With the delivered build (GEMR35: POE2T34618, the result couldn't say why no advice fired; on the
    one-list design, MAINRULE2: why a variant did or didn't show), per required skill the watch kept readings for
    ("skills"): the best kept reading's DPS where that skill carries (any mode) and its share, the best QUALIFYING one's
    (best_carrying, on the delivered build's requirement basis) and the requirements that keep the best kept one out
    ({label: [its miss, the delivered build's]}). Read-only."""
    if not pooled:
        return None
    out = {k: pooled.get(k) for k in WATCH_KEYS}
    out["batch_best_dps"] = pooled.get("batch_best_dps")
    if final is not None:
        fronts = pooled.get("fronts") or {}
        basis = delivered_misses(final)
        per = {}
        for skill in sorted({sk for m in MODES for sk in (fronts.get(m) or {})}):
            kept = [e for m in MODES for entries in ((fronts.get(m) or {}).get(skill) or {}).values() for e in entries]
            top = max(kept, key=lambda e: number_of(e.get("dps")), default=None)
            best = best_carrying(pooled, final, skill)
            mine = next((x for x in ((top or {}).get("rule") or {}).get("mains") or [] if x.get("name") == skill), {})
            per[skill] = {
                "best_kept_dps": round(number_of(top["dps"]), 1) if top else 0.0,
                "best_kept_mode": top.get("mode", "full") if top else None,
                "best_kept_share": mine.get("share"),
                "best_kept_blocked_by": {k: [round(number_of(v), 4), round(basis.get(k, 0.0), 4)]
                                         for k, v in sorted((top or {}).get("misses", {}).items())
                                         if not qualifies({"misses": {k: v}, "limits": top.get("limits") or ()}, basis)
                                         } if top else {},
                "best_qualifying_dps": round(number_of(best["dps"]), 1) if best else None,
                "best_qualifying_mode": best.get("mode", "full") if best else None}
        out["skills"] = per
    return out


def delivered_misses(final: dict) -> dict[str, float]:
    """{label: amount} of the delivered build's misses on the same basis (game limits and request floors, the A/B share
    floor not counted)."""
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


def best_carrying(pooled: dict, final: dict, skill: str) -> dict | None:
    """The highest-DPS qualifying reading in which `skill` carries, Full DPS first (A67-244), else the main-group one."""
    basis = delivered_misses(final)
    for mode in MODES:
        by_key = (((pooled or {}).get("fronts") or {}).get(mode) or {}).get(skill) or {}
        found = [e for entries in by_key.values() for e in entries if qualifies(e, basis)]
        if found:
            return max(found, key=lambda e: e["dps"])
    return None


def _named_groups(setup: dict | None) -> dict[str, dict]:
    return {g["skill"]: g for g in (setup or {}).get("groups") or [] if g.get("enabled", True)}


def differences(alt_setup: dict | None, delivered: dict) -> dict:
    """What the variant's setup changes against the delivered build's: skills added / gone, supports per skill, items per
    slot, presses. Empty lists where the variant's setup wasn't read."""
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


def change_parts(diff: dict) -> list[str]:
    """The plain-English parts of differences()."""
    parts = []
    if not diff.get("read"):
        return ["its exact gems and items weren't recorded (it was read as a what-if, not a held build)"]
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
    return parts


def variant(skill: str, pooled: dict | None, final: dict) -> dict:
    """The result's variant for one flagged required skill: the best qualifying reading where it carries the damage, its
    DPS, the delivered DPS, the change, that skill's damage and the biggest skill the search added in it, and what
    changes; {"skill", "found": False, "text"} when the search saw none."""
    alt = best_carrying(pooled or {}, final, skill) if ON else None
    delivered = float(final.get("dps") or 0.0)
    if not alt:
        return {"skill": skill, "found": False,
                "text": (f"No variant: the search saw no build where {skill} out-damages every skill it added (the "
                         "skill screen tried it as the central skill, but no setup built on it was searched further, or "
                         "none of them reached that).")}
    diff = differences(alt.get("setup"), setup_of(final.get("groups") or [], final.get("gear") or {},
                                                  final.get("press_choices") or {}))
    rule = alt.get("rule") or {}
    mine = next((m for m in rule.get("mains") or [] if m.get("name") == skill), {})
    change = alt["dps"] / delivered - 1.0 if delivered > 0 else None
    out = {"skill": skill, "found": True, "dps": alt["dps"], "delivered_dps": round(delivered, 1),
           "change": None if change is None else round(change, 4),
           "involved": mine.get("involved"), "share": mine.get("share"),
           "bar_skill": rule.get("bar_skill"), "bar": rule.get("bar"),
           "sources": alt.get("sources") or [], "changes": diff, "confidence": CONFIDENCE,
           "mode": alt.get("mode", "full"), "also_misses": sorted(alt.get("misses") or {}),
           # (GEMR35, the manager 19 Dec 08:47) a request floor it misses worse than this build, within TOLERANCE
           "worse_misses": [{"requirement": k, "short": round(v, 4), "delivered_short": round(d, 4)}
                            for k, v, d in worse_misses(alt, delivered_misses(final))],
           "tolerance": TOLERANCE,
           # (GEMR35, the manager 08:59) WHAT the setup is: its skill groups and items (the build's at the moment it was
           # read) and, for a what-if, the change tried on top (None / []: not recorded)
           "setup": alt.get("setup"), "whatif": alt.get("whatif") or []}
    out["text"] = variant_text(out)
    return out


def variant_text(v: dict) -> str:
    """The plain-English line for a found variant."""
    skill, dps, delivered, change = v["skill"], number_of(v["dps"]), number_of(v["delivered_dps"]), v.get("change")
    head = (f"Variant where {skill} carries the damage: {dps:,.0f} boss DPS"
            + (f" ({abs(change):.0%} {'less' if change < 0 else 'more'} than this build's {delivered:,.0f})"
               if change is not None else "")
            + f", {skill} {number_of(v.get('involved')):,.0f}"
            + (f" ({number_of(v.get('share')):.0%})" if v.get("share") is not None else "")
            + (f" against {v['bar_skill']} {number_of(v.get('bar')):,.0f}, the biggest skill the search added"
               if v.get("bar_skill") else ", with no skill the search added dealing damage")
            + "."
            + (" (Read as the central skill's group DPS only: the search's mid-run scoring, so it errs low.)"
               if v.get("mode") == "main" else ""))
    parts = change_parts(v.get("changes") or {})
    if v.get("also_misses"):
        also = v["also_misses"]
        parts.append("like this build it also misses " + ", ".join(also[:4])
                     + (f" and {len(also) - 4} more" if len(also) > 4 else "") + " (each by no more than this build)")
    if v.get("whatif"):  # (GEMR35: a what-if: the change tried on the build of that moment)
        parts.append("on that build the search tried: " + "; ".join(v["whatif"][:3]))
    for w in v.get("worse_misses") or []:  # (GEMR35: a request floor within TOLERANCE, said plainly)
        k, sh, d = w["requirement"], number_of(w["short"]), number_of(w["delivered_short"])
        parts.append(f"it needs about {sh - d:.0%} more of your {k} requirement to match this build ({sh:.0%} short of "
                     f"it, this build {d:.0%} short)" if d > 0 else
                     f"it falls {sh:.0%} short of your {k} requirement, which this build meets")
    body = " What changes: " + "; ".join(parts) + "." if parts else ""
    return (head + body + f" It is a mid-search reading ({CONFIDENCE} confidence: its gear and tree weren't finished "
            "for it).")


def variants(flagged: list[str], pooled: dict | None, final: dict) -> dict[str, dict]:
    """{skill: variant(skill)} for every flagged required skill."""
    return {s: variant(s, pooled, final) for s in flagged or []}


__all__ = ["ON", "TOLERANCE", "TRIALS", "batch_begin", "batch_picks", "batch_tried", "batch_untried", "reading_dps",
           "game_limits", "worse_misses", "describe_case", "apply_case", "on_whatif", "item_label",
           "Recorder", "recorder", "note", "on_commit", "mark", "forget_since", "task_field", "better",
           "variant", "variants", "setup_of", "differences", "other_misses", "qualifies", "best_carrying",
           "delivered_misses", "insert", "watch", "change_parts", "variant_text"]
