"""(SEARCHB47 row 1; FRESH_AUDIT D59, an Ice Shot request) Which UNFINISHED build a run goes on with, which
ones it finishes, and whether a required damage skill is used at all.

What went wrong, read from that run's log (600 s, 3 engines): after one 60 s probe each, the Ice Shot setup read 14 times
the DPS of a Plague Bearer setup, with a total gap of 12.10 to the requirements against 11.98, both short of the same 12. The
trials were ranked as finished builds are (objective.rank_key: the smaller total gap first, damage only on a tie), so a 1%
smaller gap beat 14 times the damage; the finish then ran on that one setup, Ice Shot was pressed 0 times, and the result
said every requirement was met.

- `trial_key`: how trials rank. A trial within FAR of its requirements ranks as a finished build does. One further off
  has gear, tree and supports still to come, which close most of the gap whichever setup it is, so its gap is weighed
  against its damage (GAP a unit) instead of ranking before it. Finished builds keep rank_key (Run.floor_key).
- `reading`: the required damage skills nothing uses (required_use), or that none of the boss damage comes from by its
  sources. Such a build ranks behind every one that uses them, and its result fails a check (`check_row`) in place of a
  green line. (SEARCHB48; POE2T37277) So does one the skill it is set up around isn't in (`main_deficit`), and one that
  deals no damage at all ranks behind every one that does.
- `finalists`: the builds to finish side by side, one per setup first."""
from __future__ import annotations

import math
import os
from typing import Any

from builder.search import required_use
from builder.search.objective import graded, number, rank_key, shortfall, soft_cost

# POE2_SEARCH_TRIAL_RANK=0: trials rank as finished builds do (before SEARCHB47)
TRIAL_RANK = os.environ.get("POE2_SEARCH_TRIAL_RANK", "1") != "0"
# POE2_SEARCH_REQUIRED_USED=0: a required damage skill pressed 0 times is only flagged (before SEARCHB47)
REQUIRED_USED = os.environ.get("POE2_SEARCH_REQUIRED_USED", "1") != "0"
FAR = 1.0  # a total gap of one whole requirement (LOW: a build with its gear on is short by a few hundredths to tenths)
GAP = math.log(2.0)  # a unit of total gap weighs as much as half the damage (LOW: see the report's trial table)
USED_LABEL = "Required skill used"
MAIN_LABEL = "Main skill in the build"
NO_DAMAGE = "none of the boss damage comes from it"
NOTHING = 100  # (a build that deals no damage counts as this many unused skills: behind every one that deals some)


def is_unused_row(deficit: dict) -> bool:
    """A row for a required damage skill nothing uses, or for a setup's own skill that isn't there."""
    return str(deficit.get("label") or "").startswith((USED_LABEL, MAIN_LABEL))


def idle_count(result: dict) -> int:
    """How many skills a build should use and doesn't; NOTHING more when it deals no damage."""
    dead = number(result.get("dps")) <= 0 and number(result.get("value", result.get("dps"))) <= 0
    return sum(1 for d in result.get("deficits") or [] if is_unused_row(d)) + (NOTHING if dead else 0)


def trial_key(result: dict) -> tuple:
    """A trial's rank, lowest first: required damage skills unused, then near its requirements (as rank_key) before far
    from them (damage weighed against the gap). With the graded floors on, rank_key already prices floors."""
    if not TRIAL_RANK or graded():
        return rank_key(result)
    idle = idle_count(result)
    rest = [d for d in result.get("deficits") or [] if not is_unused_row(d)]
    gap = shortfall(rest)
    if gap < FAR:
        return (idle, 0, *rank_key({**result, "deficits": rest}))
    value = max(number(result.get("value", result.get("dps"))), 0.0)
    return idle, 1, GAP * gap + soft_cost(rest) - math.log1p(value), round(gap, 6)


def floor_order(result: dict) -> tuple:
    """(SEARCHB48; AUDIT109's A67-561) A finished build beside the one its run started from: required damage skills nothing
    uses first, as trials and finished lines rank, then rank_key. By rank_key alone a starting build that never uses the
    required skill (1.0 short) was kept over a new one that uses it and is 1.2 short."""
    return idle_count(result), *rank_key(result)


NO_TIME_MIN = 1e-6  # (a share of the fight, "none" within float noise: run.required_time_flags' note, MAINRULE5)
TIME_LEDGER_LABEL = "The player's time, shared out*"  # (models.player_time_ledger's note)
CAST_CUT = 0.01  # (run.CAST_CUT, LOW: one use in a hundred)


def ledger_shares(final: dict) -> dict | None:
    """The player-time ledger's shares of the fight, from the build's notes; None with no ledger read."""
    return next((n["shares"] for n in final.get("assumptions") or [] if isinstance(n, dict)
                 and n.get("label") == TIME_LEDGER_LABEL and isinstance(n.get("shares"), dict)), None)


def no_time(required: list[str], final: dict, buttons: Any = None) -> dict[str, str]:
    """(MAINRULE5's reading, moved here from run.required_time_flags) {required skill: why} for each that gets no time in
    the boss fight, from the build's time ledger (final["assumptions"]) and press choices (final["press_choices"]).
    `buttons`: the required skills the player presses; one the ledger doesn't name at all and that isn't the central skill
    gets no time either."""
    if not required:
        return {}
    note = ledger_shares(final)
    shares = note or {}
    choices = final.get("press_choices") or {}
    central = (final.get("skeleton") or {}).get("main_skill") if isinstance(final.get("skeleton"), dict) else None
    found = {}
    for skill in required:
        if skill == central:
            if note is not None and "main" in shares and not shares.get("free") and number(shares["main"]) <= NO_TIME_MIN:
                found[skill] = "it is the skill the build is set up around, but the other presses take all of the fight's time"
            continue
        pressed = {k: number(v) for k, v in (shares.get("presses") or {}).items()
                   if str(k) == skill or str(k).startswith(f"{skill} (group ")}
        uses = {k: number(v) for k, v in (shares.get("uses") or {}).items() if str(k).split("|", 1)[-1] == skill}
        if skill in choices and number(choices[skill]) <= NO_TIME_MIN:
            found[skill] = "the search chose to press it 0 times (more boss DPS without it)"
        elif pressed and all(t <= NO_TIME_MIN for t in pressed.values()) and all(u <= NO_TIME_MIN for u in uses.values()):
            found[skill] = "its presses were granted none of the fight's time (the other skills take it all)"
        elif (note is not None and skill in (buttons or ()) and not pressed and not uses and skill not in choices
              and not any(skill in str(k) for part in ("deducted", "charged") for k in (shares.get(part) or {}))):
            found[skill] = "it isn't part of the boss rotation the search plays (no presses of it are counted)"
    return found


def reading(required: list[str], final: dict, gems: dict[str, dict], pressed: Any, socketed: Any, found: dict) -> dict:
    """(SEARCHB48; required_use) How the build uses its required skills, from its models' records (`found`,
    required_use.evidence) and its time ledger (`no_time`): {"unused": {damage skill that must be used: why nothing uses
    it}, "idle": {any other required skill nothing uses: why}}. `pressed`: skeletons.is_button; `socketed`: the spells a
    required meta skill triggers (constraints.meta_socketed)."""
    must = required_use.must(required, gems, pressed)
    buttons = {n for n in required if n in gems and pressed(gems[n]) and n not in socketed}
    central = (final.get("skeleton") or {}).get("main_skill") if isinstance(final.get("skeleton"), dict) else None
    why = required_use.unused(required, gems, found, no_time(required, final, buttons), ledger_shares(final), central)
    none, unknown = required_use.judge_none(required_use.no_damage(must, found), gems, found)  # (SEARCHB49, AUDIT110)
    why = {**{s: f"{NO_DAMAGE} ({how})" for s, how in none.items()}, **why}
    unread = {**required_use.unread(must - set(why), gems, found, ledger_shares(final), central),
              **{s: how for s, how in unknown.items() if s not in why}}
    return {"unused": {s: w for s, w in why.items() if s in must}, "idle": {s: w for s, w in why.items() if s not in must},
            **({"unread": unread} if unread else {})}


def unpaid(required: list[str], final: dict, gems: dict[str, dict], pressed: Any) -> dict[str, str]:
    """{the central skill: why} when it is a required damage skill the FINISHED build can't pay for: its own costs hold it
    at or below CAST_CUT of its pace (final["main_cost_cut"]). A trial isn't held to it: its gear is still to come."""
    central = (final.get("skeleton") or {}).get("main_skill") if isinstance(final.get("skeleton"), dict) else None
    cut = final.get("main_cost_cut")
    if cut is None or number(cut) > CAST_CUT or central not in required_use.must(required, gems, pressed):
        return {}
    return {central: f"the build can't pay its costs: it is used at x{number(cut):.3f} of its pace"}


def known_gems(ctx: Any) -> dict[str, dict]:
    """Every skill's data, the ones only an item or a passive grants too (Context.gems leaves those out)."""
    return {**(getattr(ctx, "all_gems", None) or {}), **(getattr(ctx, "gems", None) or {})}


def check_row(skill: str, why: str) -> dict:
    return {"label": f"{USED_LABEL}: {skill}", "requested": "used in the boss fight",
            "delivered": "0 damage" if why.startswith(NO_DAMAGE) else "used 0 times", "ok": False, "note": why}


def main_deficit(skill: str, why: str | None) -> list[dict]:
    """The deficit row of a setup its own main skill isn't in (Search.main_missing), a game limit: no such build exists."""
    return [{"label": f"{MAIN_LABEL}: {skill}", "amount": 1.0, "hard": True}] if why else []


def main_row(skill: str, why: str) -> dict:
    return {"label": f"{MAIN_LABEL}: {skill}", "requested": "in the build", "delivered": "missing", "ok": False, "note": why}


def reason(check: dict) -> str | None:
    """(The manager, 22 Dec 17:17: "the reason in one plain sentence") What the result says of an unused skill; None for
    any other check."""
    if not is_unused_row(check):
        return None
    skill = str(check["label"]).split(": ", 1)[-1]
    if str(check["label"]).startswith(MAIN_LABEL):
        return f"The build is set up around {skill}, which isn't in it: {check.get('note')}."
    if check.get("delivered") == "0 damage":
        return f"{skill} is in the build as you asked, but {check.get('note')}."
    return f"{skill} is in the build as you asked, but never used in the boss fight: {check.get('note')}."


def deficits(unused: dict[str, str]) -> list[dict]:
    """The unused skills as a result's deficit rows, one whole request floor each (hard False)."""
    return [{"label": f"{USED_LABEL}: {skill}", "amount": 1.0, "hard": False} for skill in unused]


NEAR = 0.5  # (LOW) of the best build's damage: another setup's build below that isn't finished in place of the best one's next. A
# finish moved the damage by -29% and -14% in the first two searches read (POE2T39960, 39961); what it finished beside
# them stood at 11% to 19%, and the winning setup's own second build, at 80% and 83%, wasn't finished


def behind(result: dict, best: dict) -> bool:
    """A build no closer to its requirements than the best one, with less than NEAR of its damage."""
    gap, least = (shortfall(r.get("deficits") or []) for r in (result, best))
    value, most = (number(r.get("value", r.get("dps"))) for r in (result, best))
    return gap >= least - 1e-6 and value < NEAR * most


def finalists(seen: list[dict], best: dict, count: int, same: Any, key: Any = trial_key, near: bool = False) -> list[dict]:
    """Up to `count` builds to finish side by side: the run's best, then the best of each OTHER setup by `key` (a second
    state of one setup mostly finishes alike, another setup needn't), then further states of setups already taken.
    `same`: a state's text, so no state is finished twice. (U330 A) `near`: a setup far `behind` comes after them all."""
    def text(result: dict) -> Any:
        return same((result.get("state") or {}).get("xml"))

    ranked = sorted((r for r in seen if r.get("state") is not None), key=key)
    taken, texts, setups = [best], {text(best)}, {best.get("label")}
    for other_setups, far in ((True, False), (False, False), (False, True)):
        for result in ranked:
            if len(taken) >= count:
                return taken
            mark = text(result)
            if mark is None or mark in texts or (other_setups and result.get("label") in setups):
                continue
            if near and not far and result.get("label") not in setups and behind(result, best):
                continue
            taken.append(result)
            texts.add(mark)
            setups.add(result.get("label"))
    return taken
