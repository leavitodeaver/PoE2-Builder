"""(SEARCHB44) How a delivered build is PLAYED, carried in its PoB code.

The finish chooses play as well as a build: how often each side skill is pressed, how far from the boss it stands, whether
it walks, lets a curse lapse, rolls on purpose and so on. PoB's XML holds none of it (enemyDistance at PoB's own default
is exported as a Placeholder, which loads as unset), so the code of a delivered build, loaded again, was another play of
the same gear: SEARCHB42's three run1fixed builds, delivered at 93,988 / 93,916 / 93,390 and at rest in memory at 94,439 /
94,398 / 93,842, settled to 77,626 / 78,402 / 76,833 from their codes (Archon of Chayula's press rate and the 2 m stance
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
# the objective's play flags, as Search.state carries them (choose_remnant_walk, choose_communion_feed)
FLAGS = ("remnant_skip", "communion_feed")


def read(search: Any) -> dict:
    """The play choices `search` holds now, JSON-safe: only what differs from a fresh Search's defaults, except
    "distance" (metres, None = the skill's natural range), always there."""
    build, conditions = search.build, search.conditions
    objective = build.objective
    distance = getattr(conditions, "distance", None)
    out: dict = {"distance": float(distance[0]) if distance else None}
    press = {k: float(v) for k, v in models.press_choices(build, raw=True).items()}
    if press:
        out["press"] = press
    if getattr(conditions, "stationary_off", None):
        out["stationary_off"] = str(conditions.stationary_off)
    if getattr(conditions, "moving", False):
        out["moving"] = True
        out["moving_scales"] = [[k[0], k[1], float(v)] for k, v in
                                (getattr(objective, "moving_scales", None) or {}).items()]
        out["moving_main"] = float(getattr(objective, "moving_main", 1.0))
    if getattr(objective, "curse_lapse", None):
        out["curse_lapse"] = sorted(objective.curse_lapse)
    if getattr(objective, "roll_pace", None) is not None:
        out["roll_pace"] = objective.roll_pace
    out.update({flag: True for flag in FLAGS if getattr(objective, flag, False)})
    if getattr(build, "ledger_pin", None):
        out["ledger_pin"] = build.ledger_pin
    return out


def put(search: Any, play: dict | None) -> list[str]:
    """Put `play` (read's dict) on `search`, whose build is loaded; nothing is settled here (the caller's next settle reads
    it). The press choices this build has no press row for are left out and returned."""
    if not play:
        return []
    build, conditions = search.build, search.conditions
    objective = build.objective
    metres = play.get("distance")
    conditions.distance = (float(metres), "as the build was delivered") if metres else None
    conditions.stationary_off = play.get("stationary_off") or None
    conditions.moving = bool(play.get("moving"))
    objective.moving_scales = {(k[0], k[1]): float(k[2]) for k in play.get("moving_scales") or []}
    objective.moving_main = float(play.get("moving_main", 1.0))
    objective.curse_lapse = set(play.get("curse_lapse") or ())
    objective.roll_pace = play.get("roll_pace")
    for flag in FLAGS:
        setattr(objective, flag, bool(play.get(flag)))
    build.ledger_pin = play.get("ledger_pin")
    press = {str(k): float(v) for k, v in (play.get("press") or {}).items()}
    if press:
        found = search.press_candidates()
        search.press_rows = {**search.press_rows, **{n: {**search.press_rows.get(n, {}), "row": r} for n, r in found.items()}}
    setattr(objective, models.PRESS_CHOICES, press)
    search.press_sync()  # (keeps the choices with a row here)
    kept = models.press_choices(build, raw=True)
    return sorted(name for name in (play.get("press") or {}) if name not in kept)


def words(play: dict) -> str:
    """The play in plain English, for the player reading PoB's Notes tab."""
    parts = []
    metres = play.get("distance")
    parts.append(f"stand {metres:g} m from the boss" if metres else "stand at the main skill's own range")
    for name, rate in sorted((play.get("press") or {}).items()):
        if rate > 0 and name[:1].isalpha():
            parts.append(f"press {name.split('@')[0]} when it is ready, up to {rate:.3g} times a second")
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
