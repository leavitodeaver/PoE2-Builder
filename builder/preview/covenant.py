"""The Infernalist's Infernal Covenant (TREAD1; 1.0 PREVIEW, GGG 73854d1): the multiple-choice notable 18158 whose three
options (Surrender to Beidat 60556 / Ghorr 14424 / K'Tash 10155) each grant a Covenant skill. The cards come from GGG's
1.0.0 preview export (scratch/ggg1/asc/Witch1.cards.txt, level 1, read 10 Dec 2026). Every number "1.0 PREVIEW":
RE-CHECK at the 11 Dec game data (scratch/manager/r10/recheck/TREAD1.md).

The cards (all three: Spell, AoE, Duration; cast 0.60 s; "Covenant radius is 4 metres", "Covenant duration is 10
seconds", "Limit 1 Covenant"; "You and Allies ... while within the Covenant"):
- Covenant of Beidat: cost 25% Mana + 5% Mana per second; cooldown 30 s; "Covenant Buff grants 10% more Spell Damage";
  "Recover 1% of maximum Mana on Kill"; sacrifices your Undead Minions on cast for Tribute of Beidat (20.2 s; its effect
  isn't on the card: a GAP).
- Covenant of Ghorr: cost 5% Life per second; cooldown 15 s; "10% more Damage over Time"; "Recover 1% of maximum Life on
  Kill"; a Swarm of Withering Bloatflies every 2 s (6 s each; Cooldown Recovery speeds the spawns): their damage and
  Wither aren't on the card (a GAP).
- Covenant of K'Tash: cost 5% Energy Shield per second, and Energy Shield Recharge is interrupted while it's active;
  cooldown 15 s; "10% more Minion Damage"; "Recover 1% of maximum Energy Shield on Kill"; Souls to minions on Kill.

Read from the build (no flat rates): which Covenant it holds ("Grants Skill: Covenant of X" among its lines); the
cooldown sped by the build's own Cooldown Recovery (infiltrator.recovery_ratio, PoB's least global recovery on the
build's cooldown skills); uptime = duration / the recast interval, at most 1. The buff counts at that uptime as a
"more" line scaled by it (the average of x1.10 on and x1 off). Pressed only when its buff reaches the main skill (a
Spell for Beidat; damage over time for Ghorr; a minion skill for K'Tash, whose minions must stand within the Covenant's
4 m: the boss's distance, as conditions.boss_in_presence reads it). A press takes the cast time of the player's time;
the drains count as degeneration at the uptime (Life / Mana / Energy Shield DegenPercent, PoB's own degen). Kills: a
lone boss gives none (no kill source in the fight: 0, said). Skill Effect Duration modifiers aren't read (an
UNDERCOUNT of the uptime where the cooldown is longer than the duration).
"""

from __future__ import annotations

import re
from typing import Any, NamedTuple

from builder.preview import ASTERISK

LABEL = "1.0 PREVIEW (GGG 73854d1)"
CAST = 0.60  # (each card: Cast Time 0.60 s)
DURATION = 10.0  # ("Covenant duration is 10 seconds")
RADIUS = 4.0  # ("Covenant radius is 4 metres")
BUFF_MORE = 10.0  # ("Covenant Buff grants 10% more ...")


class Covenant(NamedTuple):
    name: str
    cooldown: float
    line: str  # the buff as a PoB line, magnitude 1, scaled by BUFF_MORE x uptime
    drain: str  # the pool the Covenant drains while active: Life / Mana / EnergyShield
    drain_per_second: float  # % of that pool a second while active
    drain_on_cast: float  # % of that pool on cast


COVENANTS = {
    "Covenant of Beidat": Covenant("Covenant of Beidat", 30.0, "1% more Spell Damage", "Mana", 5.0, 25.0),
    "Covenant of Ghorr": Covenant("Covenant of Ghorr", 15.0, "1% more Damage over Time", "Life", 5.0, 0.0),
    "Covenant of K'Tash": Covenant("Covenant of K'Tash", 15.0, "Minions deal 1% more Damage", "EnergyShield", 5.0, 0.0),
}
GRANT = re.compile(r"^Grants Skill:(?: Level \d+)? (Covenant of (?:Beidat|Ghorr|K'Tash))$", re.I)
DOT_FIELDS = ("TotalDot", "BleedDPS", "IgniteDPS", "PoisonDPS")


def held(texts: list[str]) -> Covenant | None:
    """The Covenant the build's lines grant (one: the node is a single choice), or None."""
    for text in texts or ():
        if m := GRANT.match(str(text).strip()):
            name = next(n for n in COVENANTS if n.lower() == m.group(1).lower())
            return COVENANTS[name]
    return None


def uptime(cooldown: float, recovery: float = 1.0, duration: float = DURATION) -> tuple[float, float]:
    """(uptime, recasts a second): recast as soon as it's off cooldown (cooldown / recovery), or when it ends if that is
    later (Limit 1 Covenant: an earlier recast only replaces it)."""
    interval = max(duration, cooldown / max(recovery, 1e-9))
    return min(1.0, duration / interval), 1.0 / interval


def reaches(covenant: Covenant, main: Any, stats: dict, distance: float | None) -> tuple[bool, str]:
    """Whether the buff reaches the main skill's damage, and why."""
    from builder.search import models

    if covenant.name == "Covenant of Beidat":
        return bool(getattr(main, "spell", False)), "the main skill is a Spell" if getattr(main, "spell", False) else \
            "the main skill isn't a Spell: its 10% more Spell Damage reaches nothing"
    if covenant.name == "Covenant of Ghorr":
        dot = sum(max(models.number(stats.get(f)), 0.0) for f in DOT_FIELDS)
        return dot > 0, (f"the main skill deals {dot:,.0f} damage over time a second" if dot > 0 else
                         "the main skill deals no damage over time: its 10% more reaches nothing")
    if getattr(main, "summon", None) is None:
        return False, "the main skill isn't a minion skill: its 10% more Minion Damage reaches nothing"
    if distance is not None and distance > RADIUS:
        return False, (f"the boss stands {distance:g} m away: the minions fighting it are outside the Covenant's "
                       f"{RADIUS:g} m")
    return True, ("the minions fight the boss within the Covenant's 4 m" + (f" (the boss at {distance:g} m)"
                                                                            if distance is not None else ""))


def covenant_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the Covenant the build's Infernalist holds (none under the 0.5 rules)."""
    from builder import rules10
    from builder.search import models

    if main is None or not rules10.on():
        return [], []
    try:
        texts = [e.get("text") for e in build.call("sourceLines")["lines"]]
    except Exception:
        return [], []
    covenant = held(texts)
    if covenant is None:
        return [], []
    from builder.preview.infiltrator import recovery_ratio

    try:
        recovery, recovery_how = recovery_ratio(build, build.call("groups")["groups"])
    except Exception as error:
        recovery, recovery_how = 1.0, f"Cooldown Recovery not read ({type(error).__name__}): x1"
    try:
        given = models.number(build.call("getConfig")["input"].get("enemyDistance")) / 10
    except Exception:
        given = 0.0
    up, recasts = uptime(covenant.cooldown, recovery)
    ok, why = reaches(covenant, main, stats, given or None)
    label = f"Infernal Covenant: {covenant.name}{ASTERISK}"
    if not ok:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": f"not pressed: {why} ({LABEL}){ASTERISK}"}]
    more = BUFF_MORE * up
    drain = covenant.drain_per_second * up + covenant.drain_on_cast * recasts
    mods = [models.line(covenant.line, more),
            {**models.raw_mod("DPS", "MORE", -100 * recasts * CAST, main.name),
             models.PLAYER_TIME_KEY: f"{covenant.name} presses"},
            models.raw_mod(f"{covenant.drain}DegenPercent", "BASE", drain)]
    extra = {"Covenant of Beidat": "Tribute of Beidat from sacrificed Undead Minions (effect not on the card: a GAP; a "
                                   "build keeping Undead Minions loses them on each cast: not taken, an OVERCOUNT there)",
             "Covenant of Ghorr": "the Withering Bloatfly Swarms (every 2 s; damage and Wither not on the card: a GAP, "
                                  "an UNDERCOUNT)",
             "Covenant of K'Tash": "Energy Shield Recharge is interrupted while it is active (not taken: an OVERCOUNT "
                                   "of recovery for a recharge build); the minions' Souls on kill"}[covenant.name]
    notes = [{"label": label, "value": f"x{1 + more / 100:.3f}", "confidence": "MEDIUM-LOW",
              "basis": (f"{BUFF_MORE:g}% more while within the Covenant ({why}), up {up:.0%} of the fight: "
                        f"{DURATION:g} s of every {1 / recasts:.1f} s (cooldown {covenant.cooldown:g} s, {recovery_how}; "
                        f"Skill Effect Duration not read: an UNDERCOUNT); a press costs its {CAST:g} s cast "
                        f"({100 * recasts * CAST:.1f}% of the main skill's time); drains {drain:.2f}% of maximum "
                        f"{covenant.drain} a second on average ({covenant.drain_per_second:g}% a second while active"
                        + (f", {covenant.drain_on_cast:g}% on cast" if covenant.drain_on_cast else "")
                        + f"). Recovery on Kill: 0 against a lone boss (no kill source). Not counted: {extra}. "
                          f"{LABEL}, the level-1 card{ASTERISK}"),
              "play": (f"Cast {covenant.name} where you stand to fight the boss and stay inside its 4 m; recast it "
                       f"as soon as it's ready{ASTERISK}")}]
    return mods, notes
