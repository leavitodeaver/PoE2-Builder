"""(SEARCHB46 row 4; MECHR61's find, an UNDERCOUNT) Spare Spirit summons more of a persistent minion the build already has.

A persistent summon has no Limit: the player sets how many ("Set Minion Count: Allocate your spirit reserves to summon
minions at will", KeywordPopups; RESEARCH77 R76-8), and each reserves the gem's Spirit again (PoB: CalcDefence, the
reservation x the gem's count, the first 2 Skeletal Warriors free). The search only ever trimmed a pasted count, so a build
it made kept 2 Skeletal Warriors, or 1 of any other, per gem, however much Spirit lay unused.

`offer` / `take`: one more minion against the best other persistent skill, by score a point of Spirit (Gems.persistent_round). `fill`:
once no other persistent skill raises the score, the count that scores best of one more and as many as the spare Spirit holds, kept
only on a real gain. `refit`: the persistent step starts again
with one of each, so a better buff can still take the Spirit more minions hold; the state stays if nothing better comes. Left out: a skill the game fixes at one number (summon.fixed: skill_desired_amount_override, 11 skills), a
Temporary minion (it has a Limit), a Companion (its own limit: Gems.companion_room), and one whose Spirit PoB doesn't
charge per minion (it would read as free). Needs MECHR61's bridge fields (summon.gemCount): without them nothing is raised."""
from __future__ import annotations

import os
from typing import Any

SWITCH = "POE2_SEARCH_MINION_COUNTS"  # (ON; "0" = before)
EPSILON = 1e-9


def on() -> bool:
    return os.environ.get(SWITCH, "1") != "0"


def number(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


def raisable(gems: Any) -> list[dict]:
    """The persistent minion gems whose number the player sets: [{"group", "gem" (its place in the group, from 1), "name",
    "count": the gem's own count, "standing": how many it summons now, "fresh": how many at a count of 1}]. (POE2T36887:
    bridge.gemCounts lists only gems already above 1, so the gem's place is read from the group itself. POE2T36888: the
    gem Skeletal Arsonist's skill is named "Skeletal Arsonist Minion", so the two are matched by the granted effect's id.)"""
    build = gems.build
    places = {}  # {(group, granted effect): (its place in the group, the gem's name)}
    for g in build.groups():
        for place, gem in enumerate(g["gems"], start=1):
            types = () if gem.get("support") or not gem.get("enabled", True) else gems.ctx.skill_types(gem["name"]) or ()
            if g.get("enabled", True) and "CreatesMinion" in types and "Persistent" in types:
                places.setdefault((g["index"], gem.get("skillId")), (place, gem["name"]))
    if not places:
        return []  # (no such gem: no PoB call)
    out = {}
    for skill in build.call("activeSkills")["skills"]:
        summon, key = skill.get("summon") or {}, (skill.get("group"), skill.get("skillId"))
        if (key not in places or summon.get("gemCount") is None or summon.get("fixed")
                or not summon.get("limitFrom")  # (a Limit of its own: the bridge names where any other count came from)
                or not summon.get("persistent") or number(summon.get("duration")) > 0
                or gems.creates_companion(places[key][1])):
            continue
        out[key] = {
            "group": key[0], "gem": places[key][0], "name": places[key][1], "count": int(number(summon["gemCount"])) or 1,
            "standing": max(int(number(summon.get("limit"))), 1), "fresh": max(int(number(summon.get("desired"))), 1)}
    return list(out.values())


def _spirit(build: Any) -> float:
    return number(build.call("stats", fields=["SpiritUnreserved"]).get("SpiritUnreserved"))


def _set(gems: Any, row: dict, count: int) -> float:
    """The gem at `count` minions: the Spirit left, read before our models."""
    left = gems.build.call("setGemCount", group=row["group"], gem=row["gem"], count=count, fields=["SpiritUnreserved"])
    return number(left["stats"].get("SpiritUnreserved"))


def _resolve(gems: Any) -> float:
    if gems.resolve is not None:
        gems.resolve()
    else:
        gems.build.refresh()
    return gems.build.score


def fill(gems: Any, floor: float, snapshot: Any) -> bool:
    """One raise: every raisable gem tried at one more minion and at the most its Spirit holds; the best-scoring one kept
    if the full rescore is higher. `snapshot(build)`: the exact take-back (gems.takeback_snapshot)."""
    if not on():
        return False
    build = gems.build
    spare = number(build.stats.get("SpiritUnreserved")) - floor
    if spare <= 0 or not (rows := raisable(gems)):
        return False
    before, snap = build.score, snapshot(build) or build.snapshot()
    best: tuple[float, dict, int] | None = None
    for row in rows:
        now = _spirit(build)
        one = row["standing"] + 1
        each = now - _set(gems, row, one)
        build.restore(snap)
        if each <= 0 or each > spare:  # (PoB charges nothing for it, or it doesn't fit)
            continue
        for count in sorted({one, row["standing"] + int(spare // each)}):
            if _set(gems, row, count) >= floor and (score := _resolve(gems)) > before + EPSILON and (
                    best is None or score > best[0] + EPSILON):
                best = (score, row, count)
            build.restore(snap)
    if best is None:
        return False
    _set(gems, best[1], best[2])
    if _resolve(gems) <= before + EPSILON or _spirit(build) < floor:
        build.restore(snap)
        return False
    return True


# (SEARCHB50, FRESH1's D88; POE2T36890) `fill` came last: any other persistent skill that raised the score at all went in first. On a
# bare Skeletal Arsonist build a Tamed Companion (+0.23 score) took 48 of 71 Spirit, and the second Arsonist (39 Spirit, about +100% of
# the build's damage) no longer fitted; the same with a Sniper. So one more minion now stands against the best other skill, by what
# each point of Spirit brings. POE2_SEARCH_MINIONS_FIRST=0: last, as before
FIRST = os.environ.get("POE2_SEARCH_MINIONS_FIRST", "1") != "0"


def offer(gems: Any, floor: float, snapshot: Any) -> dict | None:
    """One more of each raisable minion, tried for real and taken back: the one that brings most for its Spirit, as {"row", "each" (the
    Spirit of one), "worth" (score a point of Spirit), "most" (the count its Spirit would hold)}; None: none that helps."""
    if not (on() and FIRST):
        return None
    build = gems.build
    spare = number(build.stats.get("SpiritUnreserved")) - floor
    if spare <= 0 or not (rows := raisable(gems)):
        return None
    before, snap, found = build.score, snapshot(build) or build.snapshot(), None
    for row in rows:
        each = _spirit(build) - _set(gems, row, row["standing"] + 1)
        if 0 < each <= spare and (gain := _resolve(gems) - before) > EPSILON and (found is None or gain / each > found["worth"]):
            found = {"row": row, "each": each, "worth": gain / each, "most": row["standing"] + int(spare // each)}
        build.restore(snap)
    return found


def take(gems: Any, offered: dict, rival: float, floor: float, snapshot: Any) -> bool:
    """The offer put in: as many as the Spirit holds where each point of it still brings more than `rival` (the best other skill's
    score a point of Spirit) does, else one more. True if it stayed."""
    build, row = gems.build, offered["row"]
    before, snap = build.score, snapshot(build) or build.snapshot()
    one = row["standing"] + 1
    for count in dict.fromkeys((offered["most"], one)):
        gain = _resolve(gems) - before if _set(gems, row, count) >= floor else 0.0
        if gain > EPSILON and (count == one or gain / ((count - row["standing"]) * offered["each"]) >= rival):
            return True
        build.restore(snap)
    return False


def screened(search: Any, main: str) -> bool:
    """The skill screen's reading of a persistent minion: as many as the bare build's Spirit holds (it ranked one Arsonist, a third of
    what the player gets, against every other skill at its full use)."""
    types = search.ctx.skill_types(main) or ()
    if not (on() and FIRST and "CreatesMinion" in types and "Persistent" in types):
        return False
    from builder.search.gems import takeback_snapshot

    return fill(search.gems, 0.0, takeback_snapshot)


def guide_rows(search: Any, headline: float, trials: bool = True) -> list[dict]:
    """(MECHR62, AUDIT108 A67-540) The player's step for every persistent minion gem the build summons more of than a fresh
    gem does: in game the number is set by hand, so 13 Skeletal Snipers are 1 until the player sets 13. With `trials`,
    the DPS with that gem left as a fresh one summons (settled, then the build put back)."""
    build, rows = search.build, []
    for row in raisable(search.gems):
        if row["standing"] <= row["fresh"]:
            continue
        without = headline
        if trials:
            snap = build.snapshot()
            try:
                _set(search.gems, row, 1)
                search.settle()
                without = build.objective.dps(build.stats)
            finally:
                build.restore(snap)
        rows.append({
            "var": f"minions:{row['group']}:{row['name']}", "label": f"{row['name']}: set to {row['standing']} minions*",
            "kind": "player", "counted": True,
            "play": (f'set {row["name"]} to {row["standing"]} minions ("Set Minion Count" on the skill): a gem you put in '
                     f"summons {row['fresh']}, and each one more reserves its Spirit again"
                     + (f". {headline:,.0f} DPS with {row['standing']}, {without:,.0f} with {row['fresh']}" if trials else "")),
            "dps_with": headline, "dps_without": without,
            "change": (headline - without) / without if without > 0 else 0.0, "confidence": "modelled"})
    return rows


def refit(gems: Any, again: Any, snapshot: Any) -> bool:
    """`again()` (the persistent rounds, which end in `fill`) with every raised count back at one first; the state as it was
    unless that scores higher. True if it did. With no raised count: just `again()`."""
    build = gems.build
    rows = [r for r in raisable(gems) if r["count"] > 1] if on() else []
    if not rows:
        return again()
    before, snap = build.score, snapshot(build) or build.snapshot()
    for row in rows:
        _set(gems, row, 1)
    _resolve(gems)
    again()
    if build.score > before + EPSILON:
        return True
    build.restore(snap)
    return False
