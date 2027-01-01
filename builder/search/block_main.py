"""(U419; AUD1, 31 Dec 2026: an OVERCOUNT of about x8 on a recorded build) A blow that only a Block releases, as the main skill.

The game (ActiveSkills, 27643583): Raise Shield "Raise your Shield to Block all incoming Blockable hits. Release immediately after
Blocking when an enemy is close to perform a Shield Bash" (raise_shield_base_retaliation_duration_ms 1000: open for 1 s after a
Block); Parry (Buckler, Sword, Dagger), Redirection "Ready your ... to parry the next Hit you would take, Blocking the Hit and
retaliating with a quick sweep"; Kinetic Overload "Releasing shortly after you Block a Hit creates a kinetic blast" (the skills are
usage.BLOCK_RELEASED, found there by scanning every Attack that names a Block or Parry). Path of Building uses them at will,
1.7 bashes a second against a boss that hits you every second or two. Beside another main skill they were held already
(Assumptions.bash_cap: one a telegraphed boss hit); as the main skill they were not.

So as the main skill each blow waits for a hit. You do nothing else, so every hit counts that can be Blocked, not the telegraphed
ones alone: one a damaging use of the boss (bosses.benefit_skill_time, the build's own boss or the map packs' pace), less the share
that can't be Blocked or Parried (boss_hits.shares: red flash). None is Evaded: "You cannot Evade while your Shield is raised", "You
cannot Evade a Hit you could parry". A use takes the wait for the next such hit (they come at no fixed beat, so the whole gap on
average: MEDIUM-LOW) + the blow's own time, PoB's. It goes on as Total Attack Time, so PoB's rate, costs and Ailments follow it.
None where the boss stands past the bash's reach (Raise Shield; Kinetic Overload's cone of 3 m: U601) or under "Cannot Block".

Rows: one a telegraphed hit (models.PARRY_EVERY, the cadence of a player who attacks between the hits). Not counted: the Heavy Stun
that Blocking builds up on you; that your shield is up between the bashes, for lines that ask it (an UNDERCOUNT).
POE2_BLOCK_MAIN=0: at will, as before."""
from __future__ import annotations

import os
from typing import Any

from builder.search import models
from builder.search.models import number

BLOCK_MAIN = os.environ.get("POE2_BLOCK_MAIN", "1") != "0"
ENTRY = "model-old1-block-main"
BASHES = frozenset({"Raise Shield", "Kinetic Bash", "Kinetic Overload"})  # ("when an enemy is close": the bash's reach)


def wait(stats: dict) -> tuple[float, str]:
    """(Seconds between two of the boss's hits you can Block, how), 0 where none can be. `stats`: PoB's, with the boss's name or
    the packs' pace in them (packs.when_hit_view)."""
    from builder.search import boss_hits, bosses

    every = bosses.benefit_skill_time(stats, stand=False)  # (a Blocked hit costs you no Life: the boss's own pace)
    can = max(0.0, 1.0 - sum(boss_hits.shares(stats)))
    if every <= 0 or can <= 0:
        return 0.0, "no hit of the boss can be Blocked"
    return every / can, f"one damaging hit every {every:.2f} s, {can:.0%} of them Blockable"


def model(name: str, use: float, gap: float, how: str, far: float, reach: float, cannot: bool,
          action: float = 1.0) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the main skill `name`: `use` seconds a blow (PoB's, without this rule's own line), `gap` seconds between two
    hits it can answer (0: none; `how` says why), `far` the boss's distance and `reach` the bash's, in units, `cannot`: "Cannot
    Block". `action`: the build's Action Speed, which PoB divides an added attack time by."""
    if use <= 0:
        return [], []
    none = ("your gear says you Cannot Block" if cannot else how if gap <= 0 else
            f"the boss stands {far / 10:g} m away, past its bash's {reach / 10:g} m" if name in BASHES and far > reach else "")
    row = {"label": f"{name}: each blow waits for a hit you Block*", "confidence": "MEDIUM-LOW (the boss's pace; when a hit comes)",
           "entry": ENTRY}
    if none:
        return [models.raw_mod("DPS", "MORE", -100.0, name, tag=ENTRY)], [{
            **row, "value": "0 of PoB's DPS", "basis": f"it strikes only after a Block or Parry, and {none}: none"}]
    cycle, slow = gap + use, max(models.PARRY_EVERY, use)
    return [models.raw_mod("TotalAttackTime", "BASE", gap * (action if action > 0 else 1.0), name, tag=ENTRY)], [{
        **row, "value": f"{1 / cycle:.2f} a second, not {1 / use:.2f}",
        "basis": (f"it strikes only after a Block or Parry (the skill's own words); the boss lands {how}, so {gap:.2f} s of waiting on "
                  f"average + {use:.2f} s for the blow: x{use / cycle:.3f} of PoB's rate at will. Rows: one a telegraphed hit, every "
                  f"{models.PARRY_EVERY:g} s, x{use / slow:.3f}; at will x1. Not counted: Heavy Stun building up on you; lines that "
                  "ask for a raised shield between the bashes (an undercount)"),
        "play": (f"Keep your guard up in front of the boss and release right after each Blocked hit: about one blow every {cycle:.1f} s. "
                 "Without a hit to Block there is no blow")}]


def lines(owner: Any, main: Any, group: dict, forbidden: set[str]) -> tuple[list[dict], list[dict]]:
    """model for the build's main skill (Assumptions `owner`); nothing for another skill, a banned entry or the switch off."""
    from builder.search import missing7, packs, usage

    name = getattr(main, "name", None)
    if not BLOCK_MAIN or name not in usage.BLOCK_RELEASED or ENTRY in forbidden or not group:
        return [], []
    build = owner.build
    sets = build.call("setRates", index=group["index"], active=group.get("mainActiveSkill") or 1, without=[ENTRY])["sets"]
    row = next((s for s in sets if s.get("label") == main.stat_set), sets[0] if sets else {})
    speed = number(row.get("Speed"))
    seen = dict(build.call("stats", fields=["enemySkillTime", "ActionSpeedMod"]))
    request = getattr(getattr(build, "ctx", None), "request", None)
    if getattr(request, "boss", None):
        seen["_boss"] = request.boss
    gap, how = wait(packs.when_hit_view(build, seen))
    texts = [e["text"] for e in build.call("sourceLines")["lines"]]
    far = number(build.call("getConfig")["input"].get("enemyDistance")) or models.POWER_FALLBACK_DISTANCE
    return model(name, 1.0 / speed if speed > 0 else 0.0, gap, how, far,
                 models.guard_reach(name, texts, number(row.get("AreaOfEffectRadiusSecondary"))),
                 missing7.cannot_block(texts), number(seen.get("ActionSpeedMod")) or 1.0)
