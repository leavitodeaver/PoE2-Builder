"""(MISSING11) Rows of scratch/manager/MISSING_LIST.md that had no reader. Each section is headed with its row.

Every section says what it reads and what it leaves out. Rates come from the build; no source gives 0 with a note.
"""

from __future__ import annotations

import math
from typing import Any

from builder.search import live_stats

# --- U139: Soul Collector's Killstreak on a map (the Assassin; an UNDERCOUNT) ---------------------------------------------------
# "Gain 1 Killstreak per Power of slain enemies" (PassiveSkills AscendancyShadow1Notable2, stat gain_X_killstreak_per_monster_
# power_on_kill 1). KeywordPopups Killstreak (27643583): "Killstreak causes you to become stronger the more monsters you kill within
# an area, unlocking bonuses at the milestones below. Milestone rewards are permanent within each area. If you go 8 seconds without
# killing an enemy, your Killstreak resets to the highest milestone you've achieved." Its milestones are in milestones() below; 60
# (Reaper's Touch) is missing8's. Only Reaper's Touch was counted, on maps, and 0 of the rest.
# READING: a milestone at M counts for the part of the area you kill after it: 1 - M / the area's Power. How many monsters an area
# holds is in no data (missing8's search): AREA_POWER, 1,000, the last milestone's own number (LOW, one number for both readers).
# With more than 8 s between two kills the streak falls back, so only what one pack gives past the last milestone counts: worked
# out from the build's own clear (reached).
# - 25: 15% more Evasion and Energy Shield. - 100: 5 Life an Opening Blow: a map monster's first Hit is one (it is on full Life), so
#   5 a kill (later Hits above its 65% aren't counted, an UNDERCOUNT). - 150: 30% increased Damage. - 250: 8% increased Skill Speed.
# - 200: enemies in your Presence are Haunted (10% more damage over time from Damaging Ailments), and 350: a kill Intimidates the
#   enemies in your Presence (Conditions, beside the build's other Intimidates; the pack members that live on beside the slain, as
#   missing4.beside_share): both only for a build that fights inside its Presence.
# - 450: 10% increased Movement Speed. - 600: 5% increased Critical Hit chance a second up to 40%, lost on a crit: with your crits
#   random in time at c a second, on average 5% x (e^-c + ... + e^-8c), as missing7's Forced Outcome coin.
# - 800: 50% increased Opening Blow Threshold: given to the Opening Blow reading (Conditions._enemy_full_life) for what uses it.
# - 1000: Culling Strike against Uniques: at the area's end by this reading, so 0 here; the map boss after a full clear has it all.
# Off a map nothing changes: a boss arena entered fresh holds no kills.
# SOURCES (checked: Mods, PassiveSkills and every stat set of 27643583 holding gain_X_killstreak_per_monster_power_on_kill: that
# notable alone; evasion_rating_and_energy_shield_+%_final_from_killstreak sits on no row there, and killstreak_inevitable_criticals_*
# on the coin "of Forced Outcome" alone, which needs no kill: missing7). "Haunted for 4 seconds" is read as held while they are in your
# Presence ("Milestone rewards are permanent within each area"), MEDIUM. Second source: poe2db's Killstreak page (read 25 Dec): the same
# 11 milestones word for word, and one reference, Soul Collector.
KILLSTREAK_ENTRY = "model-missing11-killstreak"
STREAK_SECONDS = 8.0
OPENING_LIFE, STREAK_DEFENCE, STREAK_DAMAGE, STREAK_SPEED, STREAK_MOVE = 5.0, 15.0, 30.0, 8.0, 10.0
STREAK_CRIT, STREAK_CRIT_STEPS, STREAK_OPENING = 5.0, 8, 50.0
HAUNTED_SHADES = "haunted_shades"  # build attribute: the share the Shades' own Haunted counts (Whispers from the Dark; one Haunted)


def milestones() -> dict[str, float]:
    """{what: the Killstreak it comes at}, patch 1.0.1's (it moved Haunted and Intimidate and added 150 and 450) or 1.0.0's."""
    first = {"defence": 25.0, "touch": 60.0, "life": 100.0}
    last = {"speed": 250.0, "crit": 600.0, "opening": 800.0, "cull": 1000.0}
    if live_stats.since_1_0_1():
        return {**first, "damage": 150.0, "haunted": 200.0, "intimidate": 350.0, "move": 450.0, **last}
    return {**first, "haunted": 150.0, "intimidate": 400.0, **last}


def reached(marks: list[float], pack: float, gap: float) -> dict[float, float]:
    """{milestone: the area's Power killed when it comes}: the milestone itself while no two kills are more than STREAK_SECONDS apart
    (`gap`: the longest wait, s); else each pack (`pack` Power) starts again from the last milestone, and one out of its reach never
    comes."""
    if gap <= STREAK_SECONDS:
        return {m: m for m in marks}
    out, last, used = {}, 0.0, 0.0
    while got := [m for m in marks if last < m <= last + pack]:
        out.update({m: used + m - last for m in got})
        last, used = max(got), used + pack
    return out


def streak_shares(build: Any) -> tuple[dict[str, float], str, dict] | None:
    """({what: the share of an area it holds for}, how, the clear's numbers) for a mapping build with Soul Collector; None else."""
    from builder.preview import assassin
    from builder.search import missing7, missing8, packs

    if not packs.is_mapping_build(build) or assassin.SOUL_COLLECTOR not in assassin.allocated(build):
        return None
    if KILLSTREAK_ENTRY in missing7.request_bans(build):
        return None
    seen = packs.kill_stats(build)
    size, targets = missing8.number(seen.get("_map_size")), missing8.number(seen.get("_map_targets"))
    if size <= 0 or missing8.number(seen.get(_kills())) <= 0:
        return {}, "the build's clear couldn't be read (no damage yet)", seen
    shares = packs.mix({**(getattr(build, "stats", None) or {}), **(getattr(build, "boss_stats", None) or {})})[0]
    pack = size * sum(share * missing8.MONSTER_POWER[r] for r, share in shares.items())
    fight = missing8.number(seen.get("_map_fight"))
    gap = missing8.number(seen.get("_map_travel")) + fight / max(size / targets if targets > 0 else size, 1.0)
    at = milestones()
    when = reached(sorted(at.values()), pack, gap)
    how = (f"an area's {missing8.AREA_POWER:,.0f} Power of monsters (LOW: no data says how many it holds), packs of {pack:.0f} Power, "
           + (f"at most {gap:.1f} s between kills" if gap <= STREAK_SECONDS else
              f"{gap:.1f} s between kills: past 8 s the streak falls back to its last milestone, so {len(when)} of {len(at)} come"))
    return {what: max(0.0, 1.0 - when.get(m, math.inf) / missing8.AREA_POWER) for what, m in at.items()}, how, seen


def _kills() -> str:
    from builder.search import bosses

    return bosses.KILLS_STAT


def in_presence(build: Any) -> tuple[bool, str]:
    """(whether you fight inside your own Presence, how)."""
    from builder.search import assumptions, conditions, r10_models10

    reach, _ = r10_models10.presence_reach(build, {})
    metres = assumptions.fissure_distance(build) or conditions.MELEE_DISTANCE
    return metres <= reach, f"you fight {metres:g} m away, your Presence reaches {reach:g} m"


def streak_intimidate(build: Any) -> tuple[float, str] | None:
    """(share of your damage on Intimidated monsters, how) from the 350 milestone; None without it."""
    from builder.search import missing4

    got = streak_shares(build)
    if not got or got[0].get("intimidate", 0.0) <= 0:
        return None
    beside = missing4.beside_share(got[2])
    near, how = in_presence(build)
    if beside is None or beside[0] <= 0 or not near:
        return None
    return got[0]["intimidate"] * beside[0], (f"Soul Collector's Killstreak: a kill Intimidates those in your Presence, "
                                              f"{got[0]['intimidate']:.0%} of the area ({how}; {beside[1]})")


def streak_threshold(build: Any) -> list[str]:
    """The 800 milestone as an Opening Blow Threshold line at its share of the area ([] without it)."""
    got = streak_shares(build)
    share = got[0].get("opening", 0.0) if got else 0.0
    return [f"{STREAK_OPENING * share:.4g}% increased Opening Blow Threshold"] if share > 0 else []


def killstreak_on_maps(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]] | None:
    """(mods, notes) of Soul Collector's milestones for a mapping build (the note above); None for any other."""
    from builder.search import mechr1, missing8, models

    got = streak_shares(build)
    if got is None:
        return None
    share, how, seen = got
    note = {"label": "Soul Collector's Killstreak on a map (Assassin)*", "entry": KILLSTREAK_ENTRY, "confidence": "LOW",
            "play": "Keep killing: 8 s without a kill sets the Killstreak back to its last milestone. A new area starts again from 0, and "
                    "a map boss after a full clear meets every milestone"}
    if not share:
        return [], [{**note, "value": 0, "basis": how}]
    raw = lambda name, kind, value, **more: models.raw_mod(name, kind, value, tag=KILLSTREAK_ENTRY, **more)
    mods, said = [], []

    def add(what: str, text: str, *made: dict) -> None:
        if share.get(what, 0.0) > 0:
            mods.extend(made)
            said.append(f"{text} ({share[what]:.0%} of the area)")

    defence = STREAK_DEFENCE * share["defence"]
    add("defence", f"{STREAK_DEFENCE:g}% more Evasion and Energy Shield", raw("Evasion", "MORE", defence),
        raw("EnergyShield", "MORE", defence))
    life = OPENING_LIFE * missing8.number(seen.get(_kills())) * share["life"]
    add("life", f"{OPENING_LIFE:g} Life an Opening Blow, one a kill: {life:.0f} Life/s", raw("LifeRecovery", "BASE", life))
    if "damage" in share:
        add("damage", f"{STREAK_DAMAGE:g}% increased Damage", raw("Damage", "INC", STREAK_DAMAGE * share["damage"]))
    near, near_how = in_presence(build)
    shades = min(max(missing8.number(getattr(build, HAUNTED_SHADES, 0.0)), 0.0), 1.0)
    if near:
        add("haunted", "monsters in your Presence Haunted, 10% more damage over time from your Damaging Ailments",
            *(raw("AilmentMagnitude", "MORE", mechr1.HAUNTED_MORE * share["haunted"] * (1 - shades), keywords=[k])
              for k in mechr1.DAMAGING_AILMENT_KEYWORDS))
    add("speed", f"{STREAK_SPEED:g}% increased Skill Speed",
        models.line("1% increased Skill Speed", STREAK_SPEED * share["speed"], tag=KILLSTREAK_ENTRY))
    if "move" in share:
        add("move", f"{STREAK_MOVE:g}% increased Movement Speed", raw("MovementSpeed", "INC", STREAK_MOVE * share["move"]))
    crits = max(models.crits_per_second(models.at_main_share(stats)), 0.0)
    crit = STREAK_CRIT * sum(math.exp(-crits * k) for k in range(1, STREAK_CRIT_STEPS + 1))
    add("crit", f"{crit:.1f}% increased Critical Hit chance on average (+{STREAK_CRIT:g}% a second, lost at each of your {crits:.2f} "
                "crits a second)", raw("CritChance", "INC", crit * share["crit"]))
    held = streak_intimidate(build)
    more = [f"Intimidate on kill for {held[0]:.0%} of your damage, in the Intimidated row"] if held else []
    if share.get("opening", 0.0) > 0:
        more.append("50% increased Opening Blow Threshold, for what uses Opening Blows")
    return mods, [{**note, "value": f"{sum(x > 0 for x in share.values())} of {len(share)} milestones", "basis": (
        f"{how}. Each milestone counts for what you kill after it: {'; '.join([*said, *more])}. {near_how}"
        + ("" if near else ": no Haunted and no Intimidate from it")
        + ". Culling Strike against Uniques (1,000) comes at the area's end: 0. Without it: 0 of all this")}]
