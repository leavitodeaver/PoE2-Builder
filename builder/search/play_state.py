"""(SEARCHB44) How a delivered build is PLAYED, carried in its PoB code.

The finish chooses play as well as a build: how often each side skill is pressed, how far from the boss it stands, whether
it walks, lets a curse lapse, rolls on purpose and so on. PoB's XML holds none of it (enemyDistance at PoB's own default
is exported as a Placeholder, which loads as unset), so the code of a delivered build, loaded again, was another play of
the same gear: SEARCHB42's three run1fixed builds, at rest in memory 0.5% above what they were delivered at,
settled to x0.82 of it from their codes (Archon of Chayula's press rate and the 2 m stance
lost: scratch/searchb44/out/d35581.json, f6_*.json; POE2T36730-36734). A Continue run, a pasted tool code and any
re-score started from that lower reading.

So the code's Notes tab (PoB calculates nothing from it) carries one line: the play in words, then the same as JSON. It is
read back by setup_seed (a seeded search's start; its own rounds choose again from there), fresh_score (the reload check
and the saved result's "today" reading) and gate4.fair_reference. A code without the line loads as before. A choice the
loaded build can't take (its skill gone, or a press row only a later round makes) is dropped and named, never forced.
POE2_SEARCH_CODE_PLAY=0: neither written nor read.

Not a play choice, and not here: the 1.0 virtual ascendancy (result["virtual"]), the Squire's items and Prospero's Coins."""
from __future__ import annotations

import json
import os
import re
from typing import Any
from xml.sax.saxutils import escape, unescape

from builder.search import models

CODE_PLAY = os.environ.get("POE2_SEARCH_CODE_PLAY", "1") != "0"
HEAD = "PoE2 Builder, how this build is played: "
MARK = "[play data for the builder, leave as it is] "
_LINE = re.compile(r"^[^\n]*" + re.escape(MARK) + r"(\{[^\n]*\})[ \t]*$", re.M)
_NOTES = re.compile(r"<Notes>(.*?)</Notes>", re.S)


def _rates(value: Any) -> dict[str, float]:
    return {str(k): float(v) for k, v in (value or {}).items()}


# (MECHR62, AUDIT108 A67-535 / 539) THE ONE LIST of the player's choices kept on the objective: {attribute: (its default, how
# it is written as JSON, how it is read back)}. Whatever keeps or moves a build reads it here: a snapshot and its restore
# (inner.Search.PLAY_FIELDS), a line's state on its way to another engine (Search.state / load), the code (read / put, so
# a Continue, the reload check and a re-score), the code of a build handed on or left unfinished (Search.state's "play").
# Before, each of those had a list of its own by hand, and a new choice was missing from some: the Remnant press rates
# (606,644 DPS read back at 418,078), Raise Shield's taps, parrying for Magic Barriers.
# A NEW CHOICE GOES IN HERE. tests/test_mechr62_state_lists.py fails while an attribute written on the objective is neither
# here nor in NOT_PLAY.
FIELDS: dict[str, tuple[Any, Any, Any]] = {
    "moving_scales": ({}, lambda v: [[k[0], k[1], float(x)] for k, x in v.items()],
                      lambda v: {(k[0], k[1]): float(k[2]) for k in v}),  # (choose_moving; with conditions.moving)
    "moving_main": (1.0, float, float),
    "curse_lapse": (frozenset(), sorted, set),  # (choose_curse_lapse)
    "roll_pace": (None, lambda v: v, lambda v: v),  # (choose_roll_pace)
    "remnant_skip": (False, bool, bool),  # (choose_remnant_walk)
    "communion_feed": (False, bool, bool),  # (choose_communion_feed)
    "pool_keep": (False, bool, bool),  # (choose_pool_keep)
    "free_drink": (False, bool, bool),  # (choose_free_drink)
    "remnant_press": ({}, _rates, _rates),  # (choose_remnant_press)
    "raised_taps": (True, bool, bool),  # (fit_buttons: Raise Shield tapped for its raised-shield lines)
    "barrier_parry": (False, bool, bool),  # (barrier_round: parrying for Magic Barriers)
}
WALKING = ("moving_scales", "moving_main")  # (choose_moving's readings: they mean something only while walking)
# Written on the objective and not a choice to carry in the code, each with why
NOT_PLAY = {
    "press_choices": "the chosen press rates: \"press\" in the code, held to the skills the loaded build has",
    **dict.fromkeys(("extra", "added_dps", "added_parts", "added_named", "added_owners", "clear_added", "entry_scales",
                     "press_scales", "whole_scales", "cull_scale", "press_busy", "glory_busy", "upkeep_busy", "upkeep_rates",
                     "life_factor", "uptime_factor", "flask_uptime_factor", "floor_deltas", "involvement", "main_entry",
                     "main_dot_reach", "main_gem_count"), "a reading: every settle or weighing works it out again"),
    "press_no_speed": "press_sync's note on a choice it dropped",
    "barrier_trials": "barrier_round's rows for the play guide",
    "last_stand_flaskless_reading": "the play guide's row",
    **dict.fromkeys(("ctx", "base_full", "goal", "style", "penalties", "_fields", "on_death", "groups_enforced",
                     "slots_hard"), "the request's, the same for every build scored under it"),
    "multipliers": "the requirement weights a line has raised (Search.state carries them; a restore must not undo them)",
    "half": "both_halves.py's reading of the build's other side: every reading works it out again, Build.snapshot keeps it",
    "points_slack": "set and put back inside Jewels.unlock_round",
    "penalty": "set and taken off inside Tree.offence_only",
    "dot_split": "a reading: dot_split.read works it out again whenever the required uses are judged",
    "assumed": "the Search's own Assumptions, put on once for djinn_main's reading of its notes",
    **dict.fromkeys(("_found_for", "alt_batch", "alt_case", "alt_recorder"), "advice.py's watch on the last score"),
}


def _held(build: Any) -> set[str] | None:
    """The names of the build's enabled gems, or None where they can't be read (a stand-in build)."""
    groups = getattr(build, "groups", None)
    if not callable(groups):
        return None
    return {x["name"] for g in groups() if g.get("enabled") is not False for x in g.get("gems") or []
            if x.get("enabled", True)}


def put_fields(objective: Any, play: dict, skip: Any = ()) -> None:
    """Each of FIELDS on `objective` as `play` has it, its default where `play` has none; `skip`: left as they are."""
    for name, (default, _, back) in FIELDS.items():
        if name not in skip:
            setattr(objective, name, back(play[name]) if name in play else back(default) if default is not None else None)


def read(search: Any) -> dict:
    """The play choices `search` holds now, JSON-safe: only what differs from a fresh Search's defaults, except
    "distance" (metres, None = the skill's natural range), always there."""
    build, conditions = search.build, search.conditions
    objective = build.objective
    from builder.search.conditions import sprint_stance

    # (A67-663: a build that sprints for damage stands in its enemies: its code says so, or the first settle of the loaded code reads 5 m)
    distance = sprint_stance(build, getattr(conditions, "main_skill", "")) or getattr(conditions, "distance", None)
    out: dict = {"distance": float(distance[0]) if distance else None}
    press = {k: float(v) for k, v in models.press_choices(build, raw=True).items()}
    if press:
        out["press"] = press
    if getattr(conditions, "stationary_off", None):
        out["stationary_off"] = str(conditions.stationary_off)
    moving = bool(getattr(conditions, "moving", False))
    if moving:
        out["moving"] = True
    for name, (default, there, _) in FIELDS.items():
        value = getattr(objective, name, None)
        if value is not None and value != default and (moving or name not in WALKING):
            out[name] = there(value)
    if getattr(build, "ledger_pin", None):
        out["ledger_pin"] = build.ledger_pin
    if getattr(build, "ledger_first", None):  # (SEARCHB48: inner.REQUIRED_PRESS)
        out["ledger_first"] = list(build.ledger_first)
    return out


def put_stance(search: Any, play: dict) -> None:
    """The choices kept beside the objective: where the player stands, standing still, walking, the time ledger's order."""
    conditions, metres = search.conditions, play.get("distance")
    conditions.distance = (float(metres), "as the build was delivered") if metres else None
    conditions.stationary_off = play.get("stationary_off") or None
    conditions.moving = bool(play.get("moving"))
    search.build.ledger_pin = play.get("ledger_pin")
    search.build.ledger_first = play.get("ledger_first") or None


def put(search: Any, play: dict | None) -> list[str]:
    """Put `play` (read's dict) on `search`, whose build is loaded; nothing is settled here (the caller's next settle reads
    it). The press choices this build has no press row for are left out and returned."""
    if not play:
        return []
    build = search.build
    objective = build.objective
    put_stance(search, play)
    put_fields(objective, play)
    have = _held(build) if objective.remnant_press else None
    gone = sorted(n for n in objective.remnant_press if have is not None and n not in have)
    for name in gone:
        del objective.remnant_press[name]
    press = {str(k): float(v) for k, v in (play.get("press") or {}).items()}
    if press:
        found = search.press_candidates()
        search.press_rows = {**search.press_rows, **{n: {**search.press_rows.get(n, {}), "row": r} for n, r in found.items()}}
    setattr(objective, models.PRESS_CHOICES, press)
    search.press_sync()  # (keeps the choices with a row here)
    kept = models.press_choices(build, raw=True)
    return sorted({*(name for name in (play.get("press") or {}) if name not in kept), *gone})


def words(play: dict) -> str:
    """The play in plain English, for the player reading PoB's Notes tab."""
    parts = []
    metres = play.get("distance")
    parts.append(f"stand {metres:g} m from the boss" if metres else "stand at the main skill's own range")
    for name, rate in sorted((play.get("press") or {}).items()):
        if rate > 0 and name[:1].isalpha():
            parts.append(f"press {name.split('@')[0]} when it is ready, up to {rate:.3g} times a second")
    for name, part in sorted((play.get("remnant_press") or {}).items()):
        parts.append(f"press {name} for its Infusions at {part:.0%} of the most you can" if part > 0 else
                     f"don't press {name} for its Infusions")
    if play.get("raised_taps") is False:
        parts.append("don't tap Raise Shield")
    if play.get("barrier_parry"):
        parts.append("parry the boss's telegraphed hits for Magic Barriers")
    if play.get("pool_keep"):
        parts.append("cast only as fast as the Mana or Life it costs comes back, so that a full pool takes the hits")
    if play.get("moving"):
        parts.append("walk while using skills")
    if play.get("curse_lapse"):
        parts.append(f"let {', '.join(play['curse_lapse'])} run out before each recast")
    if isinstance(play.get("roll_pace"), (int, float)) and play["roll_pace"] > 0:
        parts.append(f"dodge roll about every {play['roll_pace']:g} s")
    return "; ".join(parts) + "."


def line(play: dict) -> str:
    return HEAD + words(play) + " " + MARK + json.dumps(play, sort_keys=True, separators=(",", ":"))


def without(xml: str) -> str:
    """`xml` with any play line taken out of its Notes (every other note kept as it is)."""
    found = _NOTES.search(xml)
    if not found or MARK not in unescape(found.group(1)):
        return xml
    text = _LINE.sub("", unescape(found.group(1)))
    return xml[:found.start()] + f"<Notes>{escape(re.sub(r'^\n+', '', text))}</Notes>" + xml[found.end():]


def write(xml: str, play: dict) -> str:
    """`xml` with `play`'s line on top of its Notes, an older play line (a continued build's) replaced."""
    from builder.pob import codes

    return codes.with_note(without(xml), line(play)) if CODE_PLAY else xml


def of_xml(xml: str | None) -> dict | None:
    """The play a build XML carries, or None (no line, an unreadable one, or switched off)."""
    found = _NOTES.search(xml or "") if CODE_PLAY else None
    match = _LINE.search(unescape(found.group(1))) if found else None
    if match is None:
        return None
    try:
        play = json.loads(match.group(1))
    except ValueError:
        return None
    return play if isinstance(play, dict) else None


def code_of_state(state: dict) -> str:
    """(MECHR62) The code of a build no engine reads again (handed to the next search, or left unfinished), from the search's
    own state (Search.state): its XML with its whole play. Before, only the press rates and the distance went with it."""
    from builder.pob import codes

    return codes.encode(write(state["xml"], state["play"]) if state.get("play") else state["xml"])


def code_of(result: dict) -> str:
    """A saved result's build code with its play. One saved before SEARCHB44 has no line in its code, but the result kept
    two of the choices: the press rates (press_choices, since FINALIZE5) and the boss distance (the enemyDistance condition,
    ten to the metre). Those are written in; the others it held are not known and load as before."""
    from builder.pob import codes

    code = result["code"]
    if not CODE_PLAY or "press_choices" not in result:
        return code
    try:
        xml = codes.decode(code)
    except Exception:  # (an unreadable code: its loader says so)
        return code
    if of_xml(xml) is not None:
        return code
    apart = next((c.get("value") for c in result.get("conditions") or [] if c.get("var") == "enemyDistance"), None)
    play: dict = {"distance": models.number(apart) / 10 if models.number(apart) > 0 else None}
    if result["press_choices"]:
        play["press"] = {k: float(v) for k, v in result["press_choices"].items()}
    return codes.encode(write(xml, play))
