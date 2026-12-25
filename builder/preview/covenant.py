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

(AUDIT77 A67-131, the manager 11 Dec 00:30: an OVERCOUNT) The buff holds only while you stand within the Covenant's
4 m, so it counts at the share of the fight the player stands in a circle of that radius: the Orb of Storms model's
standing-in-a-circle share (models.orb_stand_share, MECHB44) with the Covenant's radius: the build's own dodge roll
(models.dodge_roll: a roll longer than the 8 m circle takes you out for the roll and the way back) and the chosen boss's
moving ceiling (bosses.moving_ceiling: you follow it out while it moves). The bolt-reach test of the Orb doesn't apply
(the Covenant is cast where you stand; K'Tash's minions keep their own boss-distance test, above).

(MISSING6, 24 Dec, TRAIN193A's I) On a map the packs come to you, so K'Tash's minions fight within the Covenant whatever distance is set
for the boss (an UNDERCOUNT: "not pressed" from the default 5 m); and all three stay where they were cast ("Forms a Covenant ... while
within the Covenant", ActiveSkills), so a cast serves the pack it was made for and not the next ones: map_share. Two errors pulled
against each other before: 10 s of every 15 counted whatever the walking, times the share a BOSS's own moves leave you standing still.
"""

from __future__ import annotations

import math
import re
from typing import Any, NamedTuple

from builder.preview import ASTERISK

LABEL = "1.0 PREVIEW (GGG 73854d1)"
CAST = 0.60  # (each card: Cast Time 0.60 s)
DURATION = 10.0  # ("Covenant duration is 10 seconds")
RADIUS = 4.0  # ("Covenant radius is 4 metres")
# ("Covenant Buff grants 10% more ..." is the level-1 card's: missing4.covenant_more reads it at the granted level, to 15%)


class Covenant(NamedTuple):
    name: str
    cooldown: float
    line: str  # the buff as a PoB line, magnitude 1, scaled by missing4.covenant_more x uptime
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


def map_share(fight: float, travel: float, interval: float) -> tuple[float, float]:
    """(the share of your fighting time on a map spent within a Covenant, casts a second): each cast is made where you meet a pack (`fight` s
    of fighting it, `travel` s to the next) as soon as `interval` s have passed since the last, and stays with that pack."""
    if fight >= interval:  # (a pack you fight for longer than that: recast in it, as on a boss)
        return DURATION / interval, fight / (fight + travel) / interval
    each = max(interval, fight + travel)
    return min(DURATION, fight) / fight * (fight + travel) / each, 1.0 / each


def circle_share(roll: dict, moving: tuple[float, str]) -> tuple[float, str]:
    """(share of the fight the player stands within the Covenant's 4 m, how): models.orb_stand_share's circle share
    with the Covenant's radius (no bolt reach: the boss distance is passed as 0)."""
    from builder.search import models

    share, _ = models.orb_stand_share(roll, 0.0, moving, stand=RADIUS)
    metres = models.number(roll.get("metres"))
    seconds = models.number(roll.get("seconds")) or models.DODGE_ROLL_SECONDS
    rolled = (f"its {metres:.2f} m dodge roll stays inside the {2 * RADIUS:g} m circle" if metres <= 2 * RADIUS else
              f"its {metres:.2f} m dodge roll leaves the {2 * RADIUS:g} m circle: out {2 * seconds:g} s of every "
              f"{models.DODGE_EVERY:g} s (the roll and the way back, MEDIUM-LOW)")
    return share, (f"within the Covenant's {RADIUS:g} m {share:.0%} of the fight (the Orb of Storms circle share, "
                   f"models.orb_stand_share: {rolled}; out while the boss moves: {moving[1]})")


def reaches(covenant: Covenant, main: Any, stats: dict, distance: float | None, mapping: bool = False) -> tuple[bool, str]:
    """Whether the buff reaches the main skill's damage, and why. `mapping`: on a map, whose packs come to you."""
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
    if mapping:
        return True, f"the packs come to you, so your minions fight them within the Covenant's {RADIUS:g} m*"
    if distance is not None and distance > RADIUS:
        return False, (f"the boss stands {distance:g} m away: the minions fighting it are outside the Covenant's "
                       f"{RADIUS:g} m")
    return True, ("the minions fight the boss within the Covenant's 4 m" + (f" (the boss at {distance:g} m)"
                                                                            if distance is not None else ""))


# (MECHR30, the manager's row from MECHR29's Pin finding) Covenant of Beidat's sacrifice, from the 1.0 data:
# - CovenantOfBeidatPlayer (data/pob-data-1_0/game-27464856 Skills/other.lua 24488): "sacrificing all your Undead Minions
#   on Cast to grant you Tribute of Beidat"; base_secondary_skill_effect_duration 20200 ms at level 1, +200 a level
#   (24.0 s at 20); skill_buff_grants_non_skill_base_all_damage_%_to_gain_as_physical_against_pinned_enemies_per_undead_
#   minion_sacrificed 2. PoB maps that stat nowhere (checked: the overlay's and vendor's SkillStatMap; builder / engine and
#   the open lane tips: no other reader of Tribute of Beidat or the stat).
# - The buff (snapshot-27464856 KeywordPopups BeidatBuff): "Tribute of Beidat is a stacking Buff that grants: All Spell
#   Damage can Pin; Spells remove a stack when Cast to Gain 2% of Damage as Extra Physical Damage against Pinned Enemies
#   per stack" (BuffDefinitions covenant_of_beidat_sacrifice_buff, "Tribute to Beidat"). So the stacks are the Undead
#   minions sacrificed, and the main Spell's casts spend them one a cast, each cast gaining 2% per stack it finds. Best
#   judgment (RE-CHECK at 1.0, scratch/manager/r10/recheck/MECHR30.md): the stack a cast removes counts in its own gain
#   (n, n-1, ..., 1); the lower reading (n-1, ..., 0) is the row. Against Pinned only: at the boss's Pinned share
#   (build.enemy_shares["Pinned"], models.immobilised_share's, as r10_models10.impale_pinned_mods reads it).
# - The minions die on each cast (an OVERCOUNT before: their damage kept counting): a Reviving one is back after its
#   revive (models.revive_seconds); if that is longer than the recast, it misses casts (sacrificed every k-th one).
#   Its damage is lost while dead, its share of PoB's Full DPS (the Pact model's convention, pact_press_model).
# Not read (named): "All Spell Damage can Pin" while stacks last (an UNDERCOUNT of the Pinned share); temporary Undead
# minions (Raging Spirits, Unearth's) sacrificed too (an UNDERCOUNT of the stacks, an OVERCOUNT of their damage while
# they are re-summoned); a non-Spell main pressing Beidat for the Tribute alone (not pressed: as before).
TRIBUTE_PER_STACK = 2.0
TRIBUTE_SECONDS_L1, TRIBUTE_SECONDS_PER_LEVEL = 20.0, 0.2  # (20.2 s at level 1 ... 24.0 s at 20)


def tribute_seconds(level: int) -> float:
    return TRIBUTE_SECONDS_L1 + TRIBUTE_SECONDS_PER_LEVEL * max(1, int(level or 1))


def temporary_sacrifice(interval: float, temporary: list[tuple]) -> tuple[list[tuple[int, float]], float]:
    """(MECHR30 turn 2, the manager's item 3) For temporary Undead minions [(name, count alive, rebuild s, their Full
    DPS)]: ([(1, stacks they give each cast)], damage lost a second). A sacrificed temporary minion isn't revived: new
    summons rebuild the count over `rebuild` s (its duration where the count is below its limit, made x duration;
    where the limit binds it rebuilds sooner, so the duration is the longer reading: LOW-MEDIUM). Stacks a cast: the
    count, or what rebuilt within the recast; lost: the ramp's missing share of the cycle."""
    interval = max(float(interval), 1e-9)
    ks, lost = [], 0.0
    for _name, count, ramp, dps in temporary:
        count, ramp = max(float(count), 0.0), max(float(ramp), 0.0)
        if count <= 0:
            continue
        ks.append((1, count * min(1.0, interval / ramp) if ramp > 0 else count))
        share = 0.0 if ramp <= 0 else (ramp / (2 * interval) if ramp <= interval else 1 - interval / (2 * ramp))
        lost += max(float(dps), 0.0) * share
    return ks, lost


def beidat_sacrifice(interval: float, minions: list[tuple], tribute: float, spell_rate: float,
                     consumed_counts: bool = True, temporary: list[tuple] = ()) -> tuple[float, float, float]:
    """(gain %: the Tribute's mean Damage gained as extra Physical a main cast against Pinned, minions' damage lost a
    second, stacks a Beidat cast on average) for Beidat recast every `interval` s; `minions` [(name, count, revive s,
    their Full DPS)] of the build's Reviving Undead minions; `tribute` its seconds; `spell_rate` the main Spell's casts a
    second. `consumed_counts`: the stack a cast removes counts in its gain (the headline)."""
    interval = max(float(interval), 1e-9)
    ks, lost = [], 0.0
    for _name, count, revive, dps in minions:
        if count <= 0:
            continue
        k = max(1, math.ceil(max(float(revive), 0.0) / interval - 1e-9))
        ks.append((k, float(count)))
        lost += max(float(dps), 0.0) * min(1.0, max(float(revive), 0.0) / (k * interval))
    temp_ks, temp_lost = temporary_sacrifice(interval, list(temporary))
    ks, lost = ks + temp_ks, lost + temp_lost
    if not ks:
        return 0.0, 0.0, 0.0
    period = 1
    for k, _ in ks:
        period = period * k // math.gcd(period, k)
    period = min(period, 60)
    window = min(float(tribute), interval)
    casts = max(float(spell_rate), 0.0) * window
    total, stacks = 0.0, 0.0
    for t in range(period):
        n = sum(c for k, c in ks if t % k == 0)
        stacks += n
        m = min(n, casts)
        whole = math.floor(m)
        # casts j = 0 .. m-1 find n - j stacks (the removed one counted) or n - j - 1
        top = n if consumed_counts else n - 1
        found = whole * top - whole * (whole - 1) / 2 + (m - whole) * max(top - whole, 0.0)
        total += TRIBUTE_PER_STACK * max(found, 0.0)
    main_casts = max(float(spell_rate), 0.0) * interval * period
    return (total / main_casts if main_casts > 0 else 0.0), lost, stacks / period


def tribute_cast_share(interval: float, minions: list[tuple], tribute: float, spell_rate: float,
                       temporary: list[tuple] = ()) -> float:
    """(MECHR30 turn 2) The share of the main Spell's casts that find a Tribute stack (so "All Spell Damage can Pin"
    holds for them): min(stacks, casts in the Tribute's window) of the casts of each recast, as beidat_sacrifice."""
    interval = max(float(interval), 1e-9)
    ks = [(max(1, math.ceil(max(float(r), 0.0) / interval - 1e-9)), float(c)) for _n, c, r, _d in minions if c > 0]
    ks += temporary_sacrifice(interval, list(temporary))[0]
    rate = max(float(spell_rate), 0.0)
    if not ks or rate <= 0:
        return 0.0
    period = 1
    for k, _ in ks:
        period = period * k // math.gcd(period, k)
    period = min(period, 60)
    casts = rate * min(float(tribute), interval)
    found = sum(min(sum(c for k, c in ks if t % k == 0), casts) for t in range(period))
    return min(1.0, found / (rate * interval * period))


# (MECHR30 turn 2, the manager 13:58 item 2; an UNDERCOUNT of the Pinned share) "All Spell Damage can Pin" while stacks
# last: PoB's own form is CanPin on Spell (its SkillStatMap base_all_damage_can_pin -> flag CanPin; ModParser "projectile
# damage builds pin" -> CanPin on Projectile; CalcOffence canDoAilment then lets every damage type build Pin), scaled to
# the share of the main Spell's casts that find a stack (tribute_cast_share) by a MORE on its EnemyPinBuildup. Where the
# main already builds Pin of its own (Bone Cage's base_all_damage_can_pin, the Pin supports' support_pin_physical_damage_
# can_pin, "X Damage is Pinning" / "builds Pin" lines: checked, the 1.0 overlay's Skills/*.lua and ModParser), that MORE
# would cut its own Pin, so the Tribute's Pin is left out there (an UNDERCOUNT, named).
NATIVE_PIN_SKILLS = ("Bone Cage",)
NATIVE_PIN_LINE = re.compile(r"damage is pinning|builds? pin|can pin|contributes? to pin", re.I)


def native_pin(main: Any, texts: list[str], supports: list[str]) -> str:
    """Why the main skill already builds Pin of its own, or "" (see above)."""
    if getattr(main, "name", "") in NATIVE_PIN_SKILLS:
        return f"{main.name} Pins of its own"
    if any("Pin" in str(name).split() for name in supports or ()):
        return "a Pin support"
    line = next((t for t in texts or () if NATIVE_PIN_LINE.search(str(t))), None)
    return f"the line '{line}'" if line else ""


def side_spell_casts(build: Any, main: Any) -> tuple[float, str]:
    """(MECHR64) (Spells a second you cast beside the main skill, how): each other enabled group's Spell at its press rate
    (models.press_use_rate with the search's press choices). Left out: Beidat itself, Persistent Spells (switched on once),
    what a totem or mine uses for you, and Triggered ones ("Triggering a Skill does not count as using it",
    KeywordPopups 196; that a Triggered Spell isn't "Cast" either is best judgment, RE-CHECK at 1.0)."""
    from builder.search import conditions, models

    try:
        known = conditions.all_gems(build.ctx)
        spells = {}
        for group in build.groups():
            if group.get("enabled") is False or group.get("index") == getattr(main, "group", None):
                continue
            for gem in group.get("gems") or ():
                types = set((known.get(gem.get("name")) or {}).get("skillTypes") or ())
                if (gem.get("enabled", True) and not gem.get("support") and "Spell" in types
                        and gem["name"] not in (getattr(main, "name", None), "Covenant of Beidat")
                        and not types & {"Persistent", "Meta", "UsedByProxy", "RemoteMined", "SummonsTotem"}):
                    spells.setdefault(group["index"], gem["name"])
        rows = build.call("useRates", indices=sorted(spells))["rates"] if spells else []
        choices = models.press_choices(build)
        found = [(spells.get(r.get("index")) or r.get("name"), models.granted_use_rate(r, choices)[0])
                 for r in rows if not r.get("triggered")]
    except Exception:  # noqa: BLE001 (a stand-in build: the main skill's casts alone)
        return 0.0, ""
    return sum(u for _n, u in found), ", ".join(f"{n} {u:.2f}" for n, u in found if u > 0)


def beidat_rows(build: Any, main: Any, stats: dict, recasts: float) -> tuple[list[dict], str]:
    """(mods, how) for Beidat's sacrifice (above) in a build whose main Spell presses it `recasts` times a second."""
    from builder.search import models

    try:
        skills = build.call("activeSkills")["skills"]
        groups = build.groups() if callable(getattr(build, "groups", None)) else build.call("groups")["groups"]
        entries = build.call("stats", fields=["SkillDPS"]).get("SkillDPS") or []
    except Exception as error:
        return [], f"the sacrifice not read ({type(error).__name__}): 0"
    reviving = [models.Skill.of(x) for x in skills if (x.get("summon") or {}).get("persistent")
                and not models.number((x.get("summon") or {}).get("duration")) and not x.get("disabled")]
    undead = [r for r in reviving if models.undead_minion(r)]
    from builder.search.assumptions import copy_full_dps

    full = {g["index"] for g in groups if g.get("enabled") and g.get("fullDPS")}
    copy_dps = copy_full_dps(entries, undead, (getattr(build, "minion_cache", None) or (None, {}))[1], full)
    minions = [(r.name, models.number(r.summon.get("limit")), models.revive_seconds([r])[0],
                copy_dps.get((r.name, r.group), 0.0)) for r in undead]
    # (MECHR30 turn 2 item 3) the temporary Undead minions (Raging Spirits, Raise Zombie, Unearth's, Raise Husk, Dead
    # Ringer: models.undead_minion), their counts the build's own (build.minion_counts_read: Assumptions.minion_counts'
    # raging_spirits_alive / zombie_alive_count; PoB's one where unread), rebuilt over their duration (temporary_sacrifice)
    temps = [models.Skill.of(x) for x in skills if x.get("summon") and not x.get("disabled")
             and ((models.number((x.get("summon") or {}).get("duration")) > 0)
                  or not (x.get("summon") or {}).get("persistent"))]
    temps = [t for t in temps if models.undead_minion(t)]
    alive = getattr(build, "minion_counts_read", None) or {}
    temp_dps = copy_full_dps(entries, temps, (getattr(build, "minion_cache", None) or (None, {}))[1], full)
    temporary = [(t.name, models.number(alive.get((t.name, t.group), alive.get(t.name, 1.0))) or 1.0,
                  models.number(t.summon.get("duration")), temp_dps.get((t.name, t.group), 0.0)) for t in temps]
    level = next((int(models.number(g2.get("level"))) for g in groups for g2 in g.get("gems") or []
                  if g2.get("name") == "Covenant of Beidat" and models.number(g2.get("level")) > 0), 0)
    if not level:
        char = models.number(getattr(getattr(build, "ctx", None), "level", 0))
        level = models.granted_level_10(char)
    tribute = tribute_seconds(level)
    rate = models.number((stats or {}).get("Speed"))
    # (MECHR64, an OVERCOUNT for a build that casts other Spells) "Spells remove a stack when Cast": every Spell of yours
    # spends them, so an average cast's gain is worked out over all of them; the main skill's casts get that average
    side, side_how = side_spell_casts(build, main)
    own, rate = rate, rate + side
    gain, lost, stacks = beidat_sacrifice(1 / recasts, minions, tribute, rate, temporary=temporary)
    lower, _, _ = beidat_sacrifice(1 / recasts, minions, tribute, rate, consumed_counts=False, temporary=temporary)
    pinned = min(max(models.number((getattr(build, "enemy_shares", None) or {}).get("Pinned")), 0.0), 1.0)
    mods = []
    if gain * pinned > 0:
        mods.append(models.raw_mod("DamageGainAsPhysical", "BASE", gain * pinned, main.name))
    if lost > 0:
        mods.append(models.added_input("BeidatSacrifice", -lost))
    pin_share = tribute_cast_share(1 / recasts, minions, tribute, rate, temporary)
    try:
        texts = [str(e.get("text")) for e in build.call("sourceLines")["lines"]]
    except Exception:
        texts = []
    main_group = next((g for g in groups if g.get("main")), {}) or {}
    own_pin = native_pin(main, texts, [x.get("name") for x in main_group.get("gems") or [] if x.get("support")])
    if pin_share > 0 and not own_pin:
        mods += [models.raw_mod("CanPin", "FLAG", 1, main.name, mod_flags=["Spell"]),
                 models.raw_mod("EnemyPinBuildup", "MORE", 100 * (pin_share - 1), main.name)]
    pin_how = (f"'All Spell Damage can Pin' on the {pin_share:.0%} of your {main.name}'s casts that find a stack "
               "(PoB's CanPin, its Pin buildup x that share; it feeds the Pinned share above, a round behind)"
               if pin_share > 0 and not own_pin else
               f"'All Spell Damage can Pin' not added: {own_pin} already builds Pin (scaling it would cut that: an "
               "UNDERCOUNT, named)" if own_pin and pin_share > 0 else "'All Spell Damage can Pin': no stacks, 0")
    if not minions and not temporary:
        return mods, "Tribute of Beidat: no Undead minion to sacrifice: 0 stacks"
    who = ", ".join([f"{n} x{c:g} (revive {r:.3g} s, {d:,.0f} DPS)" for n, c, r, d in minions]
                    + [f"{n} x{c:.3g} alive (temporary: rebuilt over its {r:g} s, {d:,.0f} DPS)"
                       for n, c, r, d in temporary])
    return mods, (f"Tribute of Beidat (KeywordPopups BeidatBuff): each cast sacrifices your Undead minions ({who}): "
                  f"{stacks:.3g} stacks a cast on average, lasting {tribute:.1f} s (level {level}); your {main.name}'s "
                  f"{own:.2f} casts a second" + (f" and your other Spells' {side:.2f} ({side_how})" if side > 0 else "")
                  + f" spend one a cast for {TRIBUTE_PER_STACK:g}% per stack: {gain:.2f}% of "
                  f"Damage gained as extra Physical a cast on average (row, the removed stack not counted: "
                  f"{lower:.2f}%; RE-CHECK at 1.0), against Pinned only: the boss Pinned {pinned:.0%} of the fight "
                  f"(models.immobilised_share) = {gain * pinned:.2f}%; their damage lost while dead: -{lost:,.1f} DPS; "
                  f"{pin_how}")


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
    build.ghorr_withered, by_cooldown = None, recasts  # (MISSING8: set below when Covenant of Ghorr is pressed)
    from builder.search import bosses

    try:
        moved = build.call("stats", fields=["MovementSpeedMod"])
    except Exception:
        moved = {}
    request = getattr(getattr(build, "ctx", None), "request", None)
    circle_stats = {**(stats or {}), **(moved or {}), "_boss": getattr(request, "boss", None)}
    from builder.search import packs

    mapping, active, seconds, on_map = packs.is_mapping_build(build), min(1.0, DURATION * recasts), DURATION, ""
    if mapping:  # (MISSING6: a cast stays with the pack it was made for)
        pack = packs.kill_stats(build)
        fight, travel = models.number(pack.get("_map_fight")), models.number(pack.get("_map_travel"))
        if fight > 0:
            up, recasts = map_share(fight, travel, 1 / recasts)
            active, seconds = min(1.0, DURATION * recasts), min(DURATION, fight)
            on_map = (f" On a map it stays with the pack it was cast for ({fight:.1f} s of fighting, {travel:.1f} s to the next): one "
                      f"cast each {1 / recasts:.1f} s covers {up:.0%} of your fighting.")
    stand, stand_how = circle_share(models.dodge_roll([t for t in texts if t], circle_stats),
                                    (0.0, "not at all on a map") if mapping else bosses.moving_ceiling(circle_stats))
    ok, why = reaches(covenant, main, stats, given or None, mapping)
    label = f"Infernal Covenant: {covenant.name}{ASTERISK}"
    if not ok:
        return [], [{"label": label, "value": 0, "confidence": "MEDIUM",
                     "basis": f"not pressed: {why} ({LABEL}){ASTERISK}"}]
    from builder.search import missing4

    level = models.granted_level_10(models.number(getattr(getattr(build, "ctx", None), "level", 0)))
    buff = missing4.covenant_more(covenant.name, level)
    swarm_how = ""
    if covenant.name == "Covenant of Ghorr":
        from builder.search import missing8  # (MISSING8 section 3: Ghorr's swarms)

        pack = packs.kill_stats(build) if mapping else {}  # (A67-608: on a map, the pack's fight only)
        fight = models.number(pack.get("_map_fight"))
        withered, swarm_how = missing8.swarm_withered(
            by_cooldown, recovery, given, 0.0 if fight > 0 else bosses.hit_radius(circle_stats)[0],
            fight=fight, travel=models.number(pack.get("_map_travel")), monsters=models.number(pack.get("_map_size")) or 1.0)
        build.ghorr_withered = (withered, swarm_how)
        swarm_how = (f" Bloatfly Swarms: {withered:.2g} Withered on {'an average monster' if fight > 0 else 'the boss'} on average "
                     f"({swarm_how}), capped with your other sources.")
    more = buff * up * stand
    drain = covenant.drain_per_second * active + covenant.drain_on_cast * recasts
    mods = [models.line(covenant.line, more),
            {**models.raw_mod("DPS", "MORE", -100 * recasts * CAST, main.name),
             models.PLAYER_TIME_KEY: f"{covenant.name} presses"},
            models.raw_mod(f"{covenant.drain}DegenPercent", "BASE", drain)]
    kills = models.number((getattr(build, "kills", None) or (0.0,))[0])
    if covenant.name == "Covenant of K'Tash":  # (MISSING6, U94: Energy Shield, and Souls for your minions)
        from builder.search import missing6

        try:
            shield = models.number(build.call("stats", fields=["EnergyShield"]).get("EnergyShield"))
        except Exception:  # noqa: BLE001 (a stand-in build: the Souls alone)
            shield = 0.0
        kill_mods, kill_how = missing6.ktash_on_kill(level, up, stand, 1 / recasts, seconds, kills, shield)
    else:
        kill_mods, kill_how = missing4.covenant_kill(covenant.name, level, up * stand, kills)
    mods += kill_mods
    tribute_how = ""
    if covenant.name == "Covenant of Beidat":  # (MECHR30: the sacrifice and its Tribute, beidat_rows)
        tribute_mods, tribute_how = beidat_rows(build, main, stats, recasts)
        mods += tribute_mods
        tribute_how = f" {tribute_how}."
    extra = {"Covenant of Beidat": "the deaths it causes to on-minion-death lines",
             "Covenant of Ghorr": "the Bloatfly Swarms' own small hit (an UNDERCOUNT)",
             "Covenant of K'Tash": "Energy Shield Recharge is interrupted while it is active (not taken: an OVERCOUNT "
                                   "of recovery for a recharge build)"}[covenant.name]
    notes = [{"label": label, "value": f"x{1 + more / 100:.3f}", "confidence": "MEDIUM-LOW",
              "basis": (f"{buff:g}% more at level {level} while within the Covenant ({why}), up {up:.0%} of the fight: "
                        f"{DURATION:g} s of every {1 / recasts:.1f} s (cooldown {covenant.cooldown:g} s, {recovery_how}; "
                        f"Skill Effect Duration not read: an UNDERCOUNT).{on_map} You stand {stand_how} (AUDIT77 A67-131); a press costs its {CAST:g} s cast "
                        f"({100 * recasts * CAST:.1f}% of the main skill's time); drains {drain:.2f}% of maximum "
                        f"{covenant.drain} a second on average ({covenant.drain_per_second:g}% a second while active"
                        + (f", {covenant.drain_on_cast:g}% on cast" if covenant.drain_on_cast else "")
                        + f").{tribute_how}{swarm_how} {kill_how}. Not counted: {extra}. "
                          f"{LABEL}, the level-1 card{ASTERISK}"),
              "play": (f"Cast {covenant.name} where you stand to fight the boss and stay inside its 4 m; recast it "
                       f"as soon as it's ready{ASTERISK}")}]
    return mods, notes
