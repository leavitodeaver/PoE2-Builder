"""(U362, 31 Dec 2026) Skills that only hurt a target that is nearly dead: an OVERCOUNT. Path of Building counts a hit at every use.

Four skills need a target under the Cull threshold, by their own text (game 27643583, ActiveSkills; poe2db's pages of the same
names, read 31 Dec 2026, say the same):
- Lightning Warp: "Target an enemy to either teleport inside the target's body if they are under the Cull threshold, causing it to
  violently explode, or to apply a Debuff to them, which will cause the same effect if that enemy falls under the Cull threshold
  during its duration. Can also be used on Ball Lightning Projectiles. On teleport, the target is destroyed". Patch notes: 0.4.0
  "If used on an enemy that is not under the Cull threshold, it will now apply a Debuff that will cause its normal warping
  behaviour automatically if the enemy falls under the Cull threshold while the Debuff is active"; 0.5.0 "Fixed a bug where Lightning
  Warp was prioritising selected targets instead of cullable enemies or Ball Lightning projectiles". The explosion is all its damage.
- His Vile Intrusion (a skill that items grant): the same text without the Ball Lightning.
- Power Siphon (wands grant it): "Can only target Enemies in Culling range."
- Detonate Living: "Hit against an enemy under the Culling Strike Threshold, making them violently explode".
(checked: every ActiveSkills description of 27643583 that speaks of culling or of a violent explosion. The others there hit a
healthy target too (Killing Palm, Crushing Fear, Cull the Weak, Guillotine, Rending Dash, the Mist Raven), or eat Corpses
(Detonate Dead, Combust, Devour: not looked at here).)

What counts now: the share of the target's Life that lies under the threshold, the same one that Lightning Warp's Shocked Ground
has had (conditions.SHOCKED_GROUND_GATED). It is an UPPER bound, as the first such hit ends the fight.
Lightning Warp beside Ball Lightning also explodes on your own balls, at any Life of the boss, at most once a ball (it destroys it):
- a Ball Lightning that you cast, or that something triggers, makes its casts a second x its Projectiles;
- as the main skill it may also be played as "one cast of Ball Lightning, then a Warp for each ball": that time and Mana are taken off.
LOW: each ball is taken to be within the explosion's 3 m of the boss. Not counted: the damage a destroyed ball no longer deals
(a small overcount), adds or Corpses beside the boss that explode (an undercount: no
data on where adds die, as for Crushing Fear's Shockwave; 0.5.0's "able to devour or explode some Corpses they shouldn't" says that
some Corpses may count, UNVERIFIED), and "increased Culling Strike Threshold" lines (an undercount of a few tenths of a percent)."""

from __future__ import annotations

from typing import Any, NamedTuple

from builder.search import models
from builder.search.models import number

WARP, BALLS = "Lightning Warp", models.BALL_LIGHTNING
SIPHON = "Power Siphon"
ONLY_NEARLY_DEAD = {WARP: "it explodes", "His Vile Intrusion": "it explodes", SIPHON: "it can target an enemy",
                    "Detonate Living": "it hits, and the target explodes"}


def threshold(build: Any) -> tuple[float, str]:
    """(the share of the target's Life under the Cull threshold, whose)"""
    from builder.search import bosses, packs

    if target := packs.cull_target(build):
        return min(1.0, number(target["threshold"])), "each map monster's"
    ctx = getattr(build, "ctx", None) or getattr(getattr(build, "objective", None), "ctx", None)
    boss = getattr(getattr(ctx, "request", None), "boss", None) or bosses.DEFAULT
    return min(1.0, bosses.cull_threshold(boss) / 100.0), "the boss's"


def with_balls(share: float, warps: float, made: float, in_turn: float = 0.0) -> tuple[float, bool]:
    """(the share of Lightning Warp's uses that explode, whether that is the way of play "cast balls, then warp to each"): `share` of
    the fight on the boss itself; before that `made` balls a second for `warps` uses a second, or what the two played `in_turn` give."""
    if warps <= 0:
        return share, False
    beside = min(1.0, made / warps)
    return share + (1.0 - share) * max(beside, in_turn), in_turn > beside


class Copies(NamedTuple):
    """What the build's copies of a skill do."""
    uses: float  # a second, all of them
    made: float  # their Projectiles a second
    pace: float  # its uses a second if you did nothing else, where you use it by hand (else 0)
    each: float  # the Projectiles of one use
    mana: float  # that one use costs
    how: str


def in_turn(warp: Copies, ball: Copies) -> float:
    """The Warps a second, as a share of `warp`'s, if you cast Ball Lightning and then a Warp for each of its balls: as many as the time
    for both leaves, and no more than its Mana pays for with a ball's share of a cast beside each Warp (what the build has left
    over isn't read: the lower reading)."""
    if min(warp.uses, warp.pace, ball.pace) <= 0:
        return 0.0
    time = 1.0 / (1.0 / warp.pace + 1.0 / (ball.pace * ball.each)) / warp.uses
    costs = warp.mana + ball.mana / ball.each
    return min(1.0, time, warp.mana / costs if costs > 0 else 1.0)


def copies(build: Any, rows: list[dict], name: str, main: str | None) -> Copies:
    """The copies of the skill in `rows` (activeSkills): the main skill at its own pace, a triggered one at the rate its model gives it
    (build.triggered_now), another one at the presses that the search chose for it (none chosen: 0)."""
    from builder.search.assumptions import main_use_cut

    fired, groups = getattr(build, "triggered_now", None) or {}, {g["index"]: g for g in build.groups()}
    uses = made = pace = mana = 0.0
    each, how = 1.0, []
    for group in dict.fromkeys(r.get("group") for r in rows if r["name"] == name):
        place = next((n for n, s in enumerate((groups.get(group) or {}).get("skills") or [], 1) if s["name"] == name), None)
        if place is None:
            continue
        row = next(iter(build.call("useRates", indices=[group], actives=[place])["rates"]), None) or {}
        shots = max(1.0, number(row.get("projectileCount")))
        if any(r.get("triggered") for r in rows if r["name"] == name and r.get("group") == group):
            rate, why = number(fired.get((name, group), fired.get((name, None)))), "triggered"
        elif main == name:
            rate, why, pace = number(row.get("speed")) * main_use_cut(build), "the main skill", number(row.get("speed"))
        else:
            rate, why, _ = models.granted_use_rate(row, models.press_choices(build))
            pace = max(pace, number(row.get("speed")))
        uses, made, each, mana = uses + rate, made + rate * shots, max(each, shots), max(mana, number(row.get("manaCost")))
        how.append(f"{rate:.2f}/s, {why}")
    return Copies(uses, made, pace, each, mana, "; ".join(how))


def adds_row(build: Any, skill: str, uses: float) -> str:
    """The reading in which every add that dies in the fight explodes beside the boss."""
    from builder.search import bosses

    kills = number(getattr(build, "boss_stats", {}).get("AddKillsPerSecond")) if skill != SIPHON else 0.0
    if kills <= 0 or uses <= 0:
        return ""
    return (f" Not counted: {kills:.3f} adds a second that you could use it on beside the boss (no data on where they stand): with all "
            f"of them there {min(1.0, kills / uses):.0%} of its uses more.")


def model(build: Any, skills: list[dict], main: str | None) -> tuple[list[dict], list[dict]]:
    """(mods, notes) the damage of the four skills at the share of their uses that finds what they need. `skills`: the bridge's
    activeSkills rows. A skill that isn't in the build has its line too: a trial that puts it in is judged by it at once."""
    rows = [s for s in skills if not s.get("disabled")]
    here = {s["name"] for s in rows}
    share, whose = threshold(build)
    less = -100.0 * (1.0 - share)
    mods: list[dict] = []
    notes: list[dict] = []
    for skill, what in ONLY_NEARLY_DEAD.items():
        balls = skill == WARP and BALLS in here
        if skill not in here:
            if not balls:  # (beside balls its share follows from how often each is used: known once it is in)
                mods.append(models.raw_mod("Damage", "MORE", less, skill))
            continue
        own = copies(build, rows, skill, main)
        counted, also, play = share, "", "use it when the target is nearly dead: that is all it does"
        if balls:
            ball = copies(build, rows, BALLS, main)
            counted, turns = with_balls(share, own.uses, ball.made, in_turn(own, ball) if main == WARP else 0.0)
            also = (f" Before that it explodes on your own Ball Lightnings, one Warp a ball: {ball.made:.2f} balls/s ({ball.how}) for "
                    f"{own.uses:.2f} Warps/s ({own.how})")
            also += (f"; played in turn: a cast of Ball Lightning ({ball.each:g} Projectile{'s' if ball.each > 1 else ''}), then a Warp for "
                     f"each, the casts' time and Mana taken off." if turns else ".")
            play = ("cast Ball Lightning at the boss, then Lightning Warp once for each ball" if turns or ball.made > 0 else
                    "cast Ball Lightning for it: without balls it explodes only on a target that is nearly dead")
            hits = models.raw_mod("DPS", "MORE", 100.0 * (counted - 1.0), skill)
            mods.append(models.with_hit_cut(hits, counted) if turns else models.with_per_use(hits, counted))
        else:  # (all of it in the fight's last part, so what its hits leave behind, a Shock or an Impale, is there as rarely)
            mods += [models.raw_mod("Damage", "MORE", less, skill), models.with_per_use(models.raw_mod("DPS", "MORE", 0.0, skill), share)]
        if skill == main or own.uses > 0:
            notes.append({
                "label": f"{skill}: only against a target that is nearly dead*", "value": f"{counted:.1%} of its damage",
                "basis": (f"its own text: {what} only under the Cull threshold, {whose} last {share:.1%} of Life (an upper bound: the "
                          f"first such hit ends the fight). Path of Building counts every use.{also}{adds_row(build, skill, own.uses)}"),
                "play": play, "confidence": "HIGH that it needs this" + ("; LOW for the balls being at the boss" if balls else "")})
    return mods, notes
