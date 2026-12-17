"""PARSE13: 1.0 item lines PoB 1.0 can't read (the parse lane, after PARSE12), pure parts.

Siegebreaker (Ornate Belt, 1.0; "Grants Skill: Level (1-20) Bunkerbuster" and "-1.5 seconds to Minion Revival timer when
you cast Bunkerbuster", mod UniqueMinionResummonTimeBunkerbuster1, stat minion_resummon_time_ms_removed_on_bunkerbuster_use
(game 27434897 Stats; PoB overlay ModItemExclusive 6361: one carrier there; poe2db not checked, UNVERIFIED second source).
PoB 1.0 has no reader for the stat and nothing of ours read it (checked: git grep of the open tips for "Bunkerbuster",
"Siegebreaker", "Revival timer" over builder / engine, 17 Dec).

Bunkerbuster (PoB overlay Skills/other.lua BunkerbusterPlayer; the game's text there): "Target a location to send the
closest reviving Minion moving towards it ... then consume that minion to create a powerful explosion". Cooldown 4 s, 3
stored uses, 0.5 s cast; the gem is Tier 0, so not a drop (checked: Gems.lua; the one granting mod found is
UniqueGrantsSkillBunkerbuster1, Mods.json ids holding "Bunker"; poe2db not checked, UNVERIFIED). So each cast consumes one of your Reviving minions: a minion
death that models.minion_deaths didn't count (an OVERCOUNT of the minions' uptime for a build that casts it), now one
of its sources at the build's own Bunkerbuster casts a second (the player-time ledger's presses x its useRates speed, as
the side Minion Pacts are read; the main skill's own Speed when it is the main skill; 0 when not cast).
The line: each cast takes 1.5 s off the revival timer. Read as every minion then waiting to revive (the stat's id says
"minion resummon time removed on use", no single target named: MEDIUM-LOW, UNVERIFIED; the row: only the minion it
consumes, whose own timer starts after the cast, so the cut would reach it only from later casts). With c casts a second
and a cut of k s a cast, a waiting minion's timer runs down at 1 + k c seconds a second, so its wait R becomes
R / (1 + k c) (casts taken as spread evenly over the wait; never below 0).
"""
from __future__ import annotations

import re

BUNKERBUSTER = "Bunkerbuster"
SIEGEBREAKER_CUT = re.compile(r"^-(\d+(?:\.\d+)?) seconds? to Minion Revival timer when you cast Bunkerbuster$", re.I)
BUNKER_STAT = "_bunker_casts"  # stats key: (casts a second, seconds cut a cast, how) (Assumptions.bunker_casts)


def revival_cut(texts: list[str]) -> float:
    """Seconds taken off the Minion Revival timer per Bunkerbuster cast, summed over the build's lines (0 without)."""
    return sum(float(m.group(1)) for t in texts if (m := SIEGEBREAKER_CUT.match(str(t).strip())))


def cut_revive(revive: float, casts: float, cut: float) -> tuple[float, str]:
    """(a waiting minion's revival time with the cut, how): revive / (1 + cut x casts); unchanged without casts or cut."""
    if revive <= 0 or casts <= 0 or cut <= 0:
        return revive, ""
    seconds = revive / (1 + cut * casts)
    return seconds, (f"; Siegebreaker's -{cut:g} s to the Minion Revival timer a Bunkerbuster cast ({casts:.2f} casts/s): "
                     f"{revive:.3g} s -> {seconds:.3g} s (every waiting minion's timer read as cut: MEDIUM-LOW; the row, "
                     f"only the consumed one: {revive:.3g} s)")


# Solerai's "Targets Blinded by you cannot inflict Damaging Ailments" (boss_hits.BLIND_KEPT's note)
SOLERAI_BLIND = re.compile(r"^Targets Blinded by you cannot inflict Damaging Ailments$", re.I)
