"""(MISSING13) Rows of scratch/manager/MISSING_LIST.md that had no reader. Each section is headed with its row.

Every section says what it reads and what it leaves out. Rates come from the build; no source gives 0 with a note.
"""

from __future__ import annotations

import math
import re

# --- U219: Bait and Switch, the certain Deflect after a rest (an UNDERCOUNT of defences) ---------------------------------------------
# "Deflect Hits you take if you haven't Deflected Recently" (1.0.1's words, live tree node 25284, a small passive; 1.0.0's "Deflect the
# next Hit you take if you haven't Deflected Recently"; stat always_deflect_if_you_havent_been_hit_recently). Recently is the past 4
# seconds (KeywordPopups Recently). So of the boss's hits that land, those that come 4 s or more after your last Deflected one are
# Deflected for certain, the rest at your own chance p. Hits taken as random at the build's own landed rate L (boss_hits.landing_hits,
# MEDIUM): the time from one Deflected hit to the next is (1 - a) / (L p) + a / L with a = e^(-4 L p) (4 + 1 / L where p is 0), and
# 1 / (that x L) of the hits are Deflected. Given to PoB as the Deflection Rating its own formula turns into that chance
# (parse7_lines.rating_for; BASE rating is added unscaled, CalcDefence 1565). PoB's largest hit survived reads Deflection only at 100%
# (CalcDefence 2652), so that number stays, as it should: the biggest hit may be the one that isn't Deflected.
RESTED_DEFLECT = re.compile(r"^Deflect (?:Hits|the next Hit) you take if you haven't Deflected Recently$", re.I)
# The same passive's "Deflecting grants a Frenzy Charge if you haven't Deflected Recently" counted 0 (conditions' charge reader knew
# no such event): the Deflects that follow 4 s without one are a of all of them, so a / (the time above) a second.
RESTED_DEFLECT_TAG = "RestedDeflect"
RESTED_DEFLECT_KEY = "_m13_rested_deflect"  # (own Deflect chance %, the boss's hits that land a second)
RESTED_FRENZY = re.compile(r"^Deflecting grants a Frenzy Charge if you haven't Deflected Recently$", re.I)
RECENTLY = 4.0


def rested_deflect_chance(chance: float, landed: float) -> float:
    """The share (%) of the landed hits that are Deflected, with `chance` % of your own and `landed` hits a second."""
    p, hits = min(max(chance, 0.0), 100.0) / 100, max(landed, 0.0)
    if hits <= 0:
        return 100.0 * p
    if p * hits * RECENTLY < 1e-9:
        return 100.0 / (1 + RECENTLY * hits)
    a = math.exp(-RECENTLY * hits * p)
    return 100.0 / ((1 - a) / p + a)


def rested_frenzy(stats: dict) -> tuple[float, str]:
    """(Frenzy Charges a second from the first Deflect after 4 s without one, how)."""
    chance, hits = stats.get(RESTED_DEFLECT_KEY) or (0.0, 0.0)
    if hits <= 0:
        return 0.0, "no boss hit that lands was read: 0"
    rested = math.exp(-RECENTLY * hits * min(max(chance, 0.0), 100.0) / 100)
    rate = rested * hits * rested_deflect_chance(chance, hits) / 100
    return rate, (f"{rate:.3f} Deflects a second come 4 s or more after the last one ({hits:.2f} of the boss's hits land a "
                  f"second, {chance:.0f}% Deflected on your own; the rested one is certain)")


def rested_deflect(texts: list[str], chance: float, rating: float, landed: float,
                   ref: tuple[float, float] | None = None) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the note above: `chance` / `rating` PoB's DeflectChance (%) / DeflectionRating without this, `ref` a (chance,
    rating) pair of PoB's at a probe rating, for a build with no Deflection of its own."""
    from builder.search.models import raw_mod
    from builder.search.parse7_lines import rating_for

    if not any(RESTED_DEFLECT.match(t.strip()) for t in texts):
        return [], []
    target = rested_deflect_chance(chance, landed)
    at_chance, at_rating = (chance, rating) if chance > 0 and rating > 0 else ref or (0.0, 0.0)
    added = rating_for(at_rating, at_chance, target) - rating if at_chance > 0 and target > chance else 0.0
    note = {"label": "Bait and Switch: a certain Deflect after 4 s without one*", "confidence": "MEDIUM",
            "value": f"Deflect {chance:.0f}% -> {target:.0f}% of the hits that land" if added > 0 else "adds nothing here",
            "basis": f"{landed:.2f} of the boss's hits land a second (random): a hit 4 s or more after your last Deflected one is "
                     f"Deflected for certain, the others at your {chance:.0f}%; given as +{max(added, 0.0):,.0f} Deflection Rating"}
    return ([raw_mod("DeflectionRating", "BASE", added, tag=RESTED_DEFLECT_TAG)] if added > 0 else []), [note]


# --- U217: Ramako's Solstice, Onslaught from a Totem that has stood 4 s (an UNDERCOUNT) -----------------------------------------------
# "Your Totems grant Onslaught to allies in their Presence if they have been Summoned for 4 seconds" (live tree node 62609, stat
# totems_grant_onslaught_to_allies_in_presence_after_X_ms; no reader and no PoB mod). KeywordPopups: Totems are "allied constructs", an
# ally is "any other entity that fights alongside you" and a Presence is 4 metres by default, so you are your Totem's ally and gain it
# while within 4 m of it (MEDIUM: from the game's words; not seen in game).
# - A Totem's share of its life past the first 4 s: lives of its whole duration D: 1 - 4 / D; ended early by the boss at random (the
#   death model's lives, mean L): the integral of e^(-k t) from 4 s to D, over L; re-placed at the search's own rate: 1 - 4 / L.
# - Several Totems up: any one of them older than 4 s is enough, their ages taken as independent (placed in turn they'd do better).
# - Where: a Totem whose skill is Melee stands at the boss, any other beside you (TOTEM_NEAR_YOU's note in models.py). So from further
#   than 4 m a Melee Totem gives you nothing.
# - Not counted, said in the note: your Minions' own Onslaught beside the Totem (an UNDERCOUNT), and what lingers as you step out.
TOTEM_ONSLAUGHT = re.compile(r"^Your Totems grant Onslaught to allies in their Presence if they have been Summoned for "
                             r"(\d+(?:\.\d+)?) seconds?$", re.I)
TOTEM_ONSLAUGHT_KEY = "_m13_totem_onslaught"
PRESENCE_METRES = 4.0  # (KeywordPopups Presence)


def older_share(wait: float, life: float, duration: float, periodic: bool = False) -> float:
    """The share of a Totem's time it is older than `wait` s, for lives of mean `life` s that end at `duration` or before."""
    if life <= 0:
        return 0.0
    if periodic or duration <= 0 or life >= duration * (1 - 1e-6):
        return max(0.0, 1 - wait / life)
    if duration <= wait:
        return 0.0
    lo, hi = 1e-9, 1e4  # ((1 - e^(-kD)) / k falls as k grows)
    for _ in range(100):
        k = math.sqrt(lo * hi)
        lo, hi = (k, hi) if (1 - math.exp(-k * duration)) / k > life else (lo, k)
    return max(0.0, min(1.0, (math.exp(-k * wait) - math.exp(-k * duration)) / k / life))


def totem_onslaught(wait: float, totems: list[dict], metres: float) -> tuple[float, str]:
    """(share of the fight you have a Totem's Onslaught, how). `totems`: {"name", "up" (how many, 0 to its limit), "life", "duration",
    "melee", "periodic"} each; `metres`: how far from the boss you stand."""
    none, parts = 1.0, []
    for t in totems:
        if t["melee"] and metres > PRESENCE_METRES:
            parts.append(f"{t['name']} stands at the boss, {metres:.1f} m from you: past its {PRESENCE_METRES:g} m Presence, 0")
            continue
        old, up = older_share(wait, t["life"], t["duration"], t.get("periodic", False)), max(t["up"], 0.0)
        none *= (1 - old) ** up if up >= 1 else 1 - old * up
        parts.append(f"{t['name']}: {up:.2f} up, one living {t['life']:.1f} s, {old:.0%} of it past the first {wait:g} s")
    return 1 - none, "; ".join(parts) or "no Totem in the build: 0"


def totem_onslaught_for(build, texts, found, main, deaths_of, metres_of) -> tuple[float, str] | None:
    """totem_onslaught of the build, None without the line. `deaths_of(out)` fills assumptions.totem_deaths' readings, `metres_of()`
    gives how far from the boss you stand."""
    from builder.search import missing7, models

    wait = min((float(m.group(1)) for t in texts if (m := TOTEM_ONSLAUGHT.match(str(t).strip()))), default=None)
    if wait is None:
        return None
    out: dict = {}
    deaths_of(out)
    choices, totems = models.press_choices(build), []
    for name, row in (out.get("rows") or {}).items():
        groups = {s.group for s in found if s.name == name and s.totem_limit > 0}
        life = models.number((out.get("lives") or {}).get(name))
        each = {name: models.number((out.get("each") or {}).get(name))}
        if main is not None and main.group in groups:
            up = each[name] * life  # (the main skill's Totems are kept up: totem_deaths)
        else:
            up = missing7.side_totems({name: row}, each, out.get("away"), 1, choices)[0]
        chosen = models.press_choice(row, choices)  # (totem_deaths: at the search's own rate the lives are all alike)
        chosen = min(chosen, models.number(row.get("speed")) or chosen) if chosen is not None else None
        totems.append({"name": name, "up": up, "life": life, "duration": models.number(row.get("totemDuration")),
                       "periodic": chosen is not None and abs(each[name] - chosen) < 1e-9,
                       "melee": any(s.melee and s.by_totem and s.group in groups for s in found)})
    return totem_onslaught(wait, totems, metres_of())


# --- U225: Tawhoa's Overgrowth, the Slams of an Overgrown Totem (an UNDERCOUNT for a Melee Totem main) --------------------------------
# "Your Melee Totems can be Overgrown. Skills used by Overgrown Totems have: Fissures Branch an additional time / Strikes deal Splash
# Damage / Slams have 25% chance to cause an additional Aftershock" (live tree node 23557; stats melee_totems_can_be_overgrown,
# is_overgrown_melee_totem). mechr1.outside_overgrown keeps those lines off YOUR skills, and no reader gave them to the Totems.
# - What Overgrows a Totem that can be: what Overgrows the Plants standing there: Thunderstorm ("Plants in the area become Overgrown"),
#   cast at the boss, where a Melee Totem stands; Spring Forest's Flask uses, within your Presence. READING, LOW-MEDIUM: a Totem that
#   "can be Overgrown" takes both as a Plant does (KeywordPopups Plant names Plants alone; not seen in game). "Plants have a N% chance
#   to immediately Overgrow" is left out: a Totem isn't made as a Plant (an UNDERCOUNT if it rolls too: UNVERIFIED).
# - It stays Overgrown until it ends (as missing8's Spring Forest): so its share is the part of its life after the first storm or drink.
# - Counted: the Aftershock chance, on a main skill that is a Melee Totem's Slam, through models.aftershock_model's own sum. Named, not
#   counted: a Fissure's extra Branch, a Strike's Splash (nothing on a lone boss), and a Totem beside the main skill.
# - (found with it, an OVERCOUNT) The Shockwave Totem's own Slam is no gem, so its types read as none and aftershock_model left it
#   alone: the ledger's "Slam Skills have N% more DPS" for "Slam Skills you use YOURSELF" lines stayed on the Totem's Slam. Its types
#   are the game's (ActiveSkills totem_shockwave_quake, 27643583), and a skill a Totem uses isn't used by yourself.
TOTEM_OWN_SLAMS = {"Shockwave Slam": ("Area", "Attack", "Hit", "Melee", "Nova", "Slam", "UsedByTotem")}
TOTEM_OVERGROWN_SLAM = re.compile(r"Slams have (\d+(?:\.\d+)?)% chance to cause an additional Aftershock$", re.I)


def after_first(rate: float, lasts: float, life: float) -> float:
    """The share of a life of `life` s after the first of the events that come `rate` a second and each last `lasts` s."""
    if rate <= 0 or life <= 0:
        return 0.0
    gap = 1 / rate - lasts  # (the time between two in which a new Totem waits, uniform in it)
    if gap <= 0:
        return 1.0
    after = life * life / (2 * gap) if life <= gap else life - gap / 2
    return 1 - gap * rate * (1 - after / life)


def overgrown_totem(build, texts, found, main, types, deaths_of) -> tuple[float, str]:
    """(the Aftershock chance in % the main skill's Overgrown Totems add, how), (0.0, "") without the notable or a Melee Totem main."""
    from builder.search import missing8, models, passive_models

    number, texts = models.number, [str(t).strip() for t in texts or ()]
    chance = sum(float(m.group(1)) for t in texts if (m := TOTEM_OVERGROWN_SLAM.search(t)))
    if (chance <= 0 or main is None or not {"Slam", "Melee"} <= set(types)
            or not (main.by_totem or main.totem_limit > 0 or models.cast_by_totem(found, main))):
        return 0.0, ""
    out: dict = {}
    deaths_of(out)
    owner = next((s.name for s in found if s.totem_limit > 0 and s.group == main.group), "")
    life = number((out.get("lives") or {}).get(owner))
    none, parts = 1.0, []
    storms = sorted({s.group for s in found if s.name in models.OVERGROW_SKILLS and s.group is not None})
    press, upkeep = (getattr(build.objective, k, None) or {} for k in ("press_scales", "upkeep_rates"))
    for row in build.call("useRates", indices=storms)["rates"] if storms else []:  # (the rate as models.overgrown_parts reads it)
        asked, kept = press.get(row["name"]), upkeep.get(row["name"])
        rate = number(kept) if asked is None and kept is not None else number(row.get("speed")) * (1.0 if asked is None else number(asked))
        share = after_first(max(rate, 0.0), max(number(row.get("duration")), 0.0), life)
        none *= 1 - share
        parts.append(f"{row['name']} {rate:.3g} a second, {number(row.get('duration')):.1f} s each: {share:.0%}")
    if any(missing8.SPRING_FOREST.match(t) for t in texts):
        metres = number(build.call("getConfig")["input"].get("enemyDistance")) / 10
        near = metres <= number(build.call("stats", fields=["PresenceRadius"]).get("PresenceRadius")) / 10
        uses = sum(max(number(u), 0.0) for u, _ in passive_models.flask_uses(build).values()) if near else 0.0
        share = after_first(uses, 0.0, life)
        none *= 1 - share
        parts.append(f"{uses:.3f} Flask uses a second (Spring Forest): {share:.0%}" if near else
                     "Spring Forest: the Totems at the boss stand outside your Presence")
    return chance * (1 - none), (f"Tawhoa's Overgrowth: {owner}, one living {life:.1f} s, Overgrown {1 - none:.0%} of it ("
                                 + ("; ".join(parts) or "nothing in the build Overgrows it: a Thunderstorm or Spring Forest would")
                                 + "), LOW-MEDIUM")


# --- U235: Bastion of Light, the skill Obern's Bastion grants (an UNDERCOUNT of defences, and a small OVERCOUNT) ----------------------
# "While stationary a Bastion of Light starts to charge. When fully charged, Consecrated Ground is placed at your feet and grants the
# Bastion of Light Buff which provides Life Regeneration, Movement Speed, Elemental Ailment Immunity and Light Stun Immunity"
# (ActiveSkills, 27643583; poe2db "From: Obern's Bastion"). Its set: 5000 permyriad of charge a second (so 2 s), 2 m, 8 s.
# PoB counts the Buff's Life Regeneration all fight, its Movement Speed only while a Banner is planted (another skill's condition in the
# data it reads), and nothing of the ground or the two immunities.
# - How long you stand: the fight's own moves (assumptions.fight_moves, m a second, each with its roll), taken as random. READING,
#   MEDIUM-LOW: a move starts the 2 s again (the charge kept through a move would do better), and while you stand it is laid again
#   and again. So a stand of 2 s or more refreshes the Buff until 8 s after you leave it; bastion_shares gives both shares exactly.
# - The Buff: Life Regeneration and Movement Speed at its share; no Light Stun in it (recovery's Refutation window); Elemental
#   Ailments avoided at its share (PoB's AvoidElementalAilments: an average).
# - The ground: you are in it from the 2 s until you move (it stays behind). Joins Assumptions.consecrated_ground.
BASTION = "Bastion of Light"
BASTION_ENTRY = "model-missing13-bastion-of-light"
BASTION_REGEN_STAT, BASTION_SPEED_STAT = "base_skill_buff_life_regeneration_rate_per_minute_to_apply", "base_skill_buff_movement_speed_+%_to_apply"
BASTION_CHARGE_STAT, BASTION_SECONDS_STAT = "base_bastion_of_light_buildup_permyriad_per_second", "base_skill_effect_duration"


def bastion_shares(moves: float, roll: float, charge: float = 2.0, lasts: float = 8.0, step: float = 0.05) -> tuple[float, float]:
    """(share of the fight the Buff is up, share you stand in its ground) at `moves` random moves a second of `roll` s each."""
    if moves <= 0:
        return 1.0, 1.0
    roll, stay = max(roll, 0.0), math.exp(-moves * charge)  # (a stand's chance to last `charge` s)
    if stay < 1e-9:
        return 0.0, 0.0
    # the wait from leaving a charged stand to the next charge: a roll and `charge` s, and before them each stand cut short
    short = 1 / moves - charge * stay / (1 - stay)  # (the mean stand that is cut short)
    wait = roll + charge + (1 - stay) / stay * (roll + short)
    # left[i]: the chance that no charge came within i steps of leaving; past the first roll + charge it is a sum over the first stand
    count, first = int(round(lasts / step)), roll + charge
    left: list[float] = []
    stands = [(j * step + step / 2, math.exp(-moves * j * step) - math.exp(-moves * (j + 1) * step)) for j in range(int(round(charge / step)))]
    for i in range(count + 1):
        at = i * step
        left.append(1.0 if at < first else min(1.0, sum(
            w * (left[int((at - roll - y) / step)] if at - roll - y > 0 else 1.0) for y, w in stands)))
    covered = step * (sum(left) - (left[0] + left[-1]) / 2)
    cycle = 1 / moves + wait
    return 1 - max(wait - covered, 0.0) / cycle, 1 / moves / cycle


def bastion(build, moves_of) -> dict | None:
    """{"up", "ground", "how", "mods", "note"} of the build's Bastion of Light, None without it. `moves_of()`: fight_moves' reading."""
    from builder.search import models

    number = models.number
    row = next((r for r in build.call("activeSkills", levelStats=[BASTION])["skills"]
                if r.get("name") == BASTION and not r.get("disabled")), None)
    if row is None:
        return None
    stats = row.get("levelStats") or {}
    moves, roll, _, how = moves_of()
    charge = 10000 / (number(stats.get(BASTION_CHARGE_STAT)) or 5000.0)
    lasts = (number(stats.get(BASTION_SECONDS_STAT)) or 8000.0) / 1000
    up, ground = bastion_shares(moves, number(roll.get("seconds")), charge, lasts)
    regen, speed = number(stats.get(BASTION_REGEN_STAT)) / 60, number(stats.get(BASTION_SPEED_STAT))
    planted = bool(build.call("getConfig")["input"].get("conditionBannerPlanted"))  # (PoB's condition on the Movement Speed)
    mods = [models.raw_mod("LifeRegen", "BASE", -regen * (1 - up), tag=BASTION_ENTRY)] if regen > 0 and up < 1 else []
    if speed > 0 and up - planted:
        mods.append(models.raw_mod("MovementSpeed", "INC", speed * (up - planted), tag=BASTION_ENTRY))
    mods.append(models.raw_mod("AvoidElementalAilments", "BASE", 100.0 * up, tag=BASTION_ENTRY))
    return {"up": up, "ground": ground, "mods": mods, "how": how, "note": {
        "label": "Bastion of Light: its Buff, from standing still*", "value": f"up {up:.0%} of the fight", "confidence": "MEDIUM-LOW",
        "entry": BASTION_ENTRY,
        "basis": (f"{charge:g} s of standing still lays its Consecrated Ground and its Buff for {lasts:g} s; {how}: you stand in the "
                  f"ground {ground:.0%} of the fight. The Buff's {regen:.1f} Life a second and {speed:g}% Movement Speed at that "
                  "share, no Light Stun and no Elemental Ailment on you in it"),
        "play": f"Stand still for {charge:g} s whenever the fight lets you: Bastion of Light then guards you for {lasts:g} s"}}


# --- U238: Bloodbarrier's second line (an UNDERCOUNT for a build that Parries with it) ------------------------------------------------
# "Deal Physical damage equal to 5% of target's Corrupted Blood when inflicting Parried" (1.0.0 line 217, new items only; stat
# on_parry_hit_target_for_%_corrupted_blood_as_phys_damage, Mods UniqueParryDealsPercentOfCorruptedBloodDamage1, 5 in 27643583).
# - The Corrupted Blood standing on the boss: models.corrupted_blood_held, from every source of the build (the shield's own on Block among
#   them), averaged over the fight. No Corrupted Blood: 0. This damage shortens the fight too, so the pool is read at the build's damage
#   with it (own_share, the one place where both agree): a weak build would else count it against a fight of hours.
# - The rate: the build's own successful Parries (the parry plan's, as "when you inflict Parried" is read for the Magic Barrier). Raise
#   Shield's and Refutation's Parried aren't in it (an UNDERCOUNT). No Parry: 0.
# - Physical damage: less the boss's Physical Damage Reduction, as Bloodbarrier's own 0.5 damage was. Whether it scales with anything of
#   yours is UNVERIFIED: nothing is added.
BLOOD_PARRY = re.compile(r"^Deal Physical damage equal to (\d+(?:\.\d+)?)% of target's Corrupted Blood when inflicting Parried$", re.I)
BLOOD_PARRY_ENTRY = "model-missing13-blood-parry"


# --- U240: the Keeper of the Flame's own Flame Training (an UNDERCOUNT) --------------------------------------------------------------
# Shared Teachings: "You and your Keeper of the Flame Melee Hits grant the other Flame Training" (4% of Damage as extra Chaos with
# Attacks a stack, 5 at most: models.SHARED_TEACHINGS' note has the data and the stack's 4 s, LOW). Its other half: your own Melee
# Attack hits a second (Assumptions.packleader_melee_rate, x the main's Hit Chance) put the stacks on the Keeper, one a hit. The Keeper's
# socketed skills are Quarterstaff Attacks, so the gain is on its own damage (each Keeper group's), nothing of yours.
KEEPER = "Keeper of the Flame"


def keeper_training(texts, keepers, hits: float, how: str) -> tuple[list[dict], list[dict]]:
    """(mods, notes): the note above. `keepers`: the Keeper groups that hold a skill, `hits` your own Melee Attack hits a second."""
    from builder.search import models

    if not keepers or not any(models.SHARED_TEACHINGS.search(str(t).strip()) for t in texts):
        return [], []
    held = min(float(models.FLAME_TRAINING_MAX), max(hits, 0.0) * models.FLAME_TRAINING_SECONDS)
    gain = models.FLAME_TRAINING_PER_STACK * held
    mods = [m for group in sorted(keepers) for m in models.in_group(
        [models.raw_mod("DamageGainAsChaos", "BASE", gain, KEEPER, minion=True, mod_flags=["Attack"])], group, {KEEPER})] if gain > 0 else []
    return mods, [{
        "label": "Flame Training on your Keeper of the Flame*", "value": f"{held:.2f} stacks, +{gain:.1f}%", "confidence": "LOW",
        "basis": (f"Shared Teachings: your Melee Hits grant it Flame Training ({models.FLAME_TRAINING_PER_STACK:g}% of Attack Damage as "
                  f"extra Chaos a stack, up to {models.FLAME_TRAINING_MAX}); {hits:.2f} a second ({how or 'no Melee Attack of yours hits'}), "
                  f"a stack lasting {models.FLAME_TRAINING_SECONDS:g} s (in no data: LOW)"),
        "play": (f"Hit the boss with your own Melee Attacks beside your Keeper: +{gain:.0f}% of its Damage as Chaos; without them +0%"
                 if gain > 0 else "No Melee Attack of yours hits the boss: your Keeper has no Flame Training")}]


# --- U240: Penance's Overload on the main Ammunition skill (an UNDERCOUNT) --------------------------------------------------------------
# "Inactive Ammunition Skills Overload a bolt every second" (r10_models10.OVERLOAD_LINE; KeywordPopups Overload: "can load additional
# bolts up to 1.5 times their maximum number of bolts"). While your other Ammunition skills fire (their share of the fight), the main one
# is inactive: it Reloads (models.background_reload_1_0) and gains a bolt an interval, half its clip at most. So one round is its clip
# and those bolts at its firing rate, then the longer of its Reload and the others' firing. More bolts help only where part of the
# Reload still shows; a Reload wholly hidden leaves the firing rate as the limit. READING (MEDIUM): the bolts come beside the Reload.


def overload_factor(rate: float, bolts: float, reload: float, others: float, free: float, interval: float) -> float:
    """x on the main Ammunition skill's bolts a second in the time the others leave it. `rate` shots a second, `bolts` shots a clip (the
    chance `free` % not to consume one in it), `reload` s, `others` the share of the fight the other Ammunition skills fire."""
    keep = 1 / (1 - min(max(free, 0.0), 99.0) / 100)
    paid = (bolts / rate + reload) / (bolts * (1 - others))  # (PoB's round, and the tool's share of it)

    def shots(extra: float) -> float:
        fired = bolts + keep * extra
        return fired / max(fired / rate + reload, fired / rate / (1 - others))

    extra = 0.0
    if interval > 0 and others > 0:
        for _ in range(60):  # (the bolts won make the round longer, which wins more: it settles, each step worth less)
            fired = bolts + keep * extra
            span = others * max(fired / rate + reload, fired / rate / (1 - others))
            extra, before = min(span / interval, 0.5 * bolts / keep), extra
            if abs(extra - before) < 1e-9:
                break
    return shots(extra) * paid


# --- U244: the next strongest Ignite, Bleed or Poison while a pressed side skill doesn't keep its own up (an UNDERCOUNT) ----------------
# PoB's Full DPS counts each ailment's strongest single source over the build's skills. Where that is a side skill you press seldom or
# never (often the weapon's own attack in a pasted build), models.press_model scales its row to the share of the fight its presses keep it
# up, and the rest of the fight nothing burned at all. An enemy's weaker Ignite waits under a stronger one (KeywordPopups Ignite: only the
# strongest deals damage), so the rest of the fight has the next strongest, at its own share: joined as independent, as
# models.part_use_ailment_scales does for a skill a model uses less. Read from the rows press_pass has: the main skill and the pressed side
# groups (a Full DPS group you don't press, a minion's or a trigger's, isn't in them: an UNDERCOUNT). Left alone: a row another model
# scaled after the press model (Consume, a side Volcano's sprays), and one name in two groups (PoB's row doesn't say whose it is).


def next_ailments(rates: list[dict], main, scales: dict, plain: dict) -> tuple[dict[str, float], list[dict]]:
    """({press_key: scale}, notes): the note above. `rates` the useRates rows, `main` the main's group index, `scales`
    objective.press_scales now, `plain` the same right after press_model."""
    from builder.search.models import BEST_AILMENT_FIELDS, PRESS_AILMENTS, number, press_key

    names = [str(r.get("name")) for r in rates]
    out, notes = {}, []

    def share(row: dict, entry: str, ailment: str) -> tuple[float, float]:
        """(the share of the fight its ailment is up, its scale) at the presses."""
        whole = 1.0 if row.get("index") == main or row.get("triggered") else 0.0  # (a pressed skill the press model rated nothing for)
        scale = max(number(scales.get(press_key(entry, str(row.get("name"))), whole)), 0.0)
        return min(max(number((row.get("stackPotential") or {}).get(ailment)), 0.0), 1.0) * scale, scale

    for row in rates:
        name = str(row.get("name"))
        if row.get("index") == main or names.count(name) > 1:
            continue
        for entry, ailment in PRESS_AILMENTS.items():
            key, field = press_key(entry, name), BEST_AILMENT_FIELDS[entry]
            current = number(row.get(field))
            if current <= 0 or key not in plain or abs(number(scales.get(key)) - number(plain[key])) > 1e-9:
                continue
            up, before = share(row, entry, ailment)
            rest, who = max(((number(r.get(field)) * share(r, entry, ailment)[1], str(r.get("name"))) for r in rates
                             if str(r.get("name")) != name and names.count(str(r.get("name"))) == 1), default=(0.0, ""))
            new = min(before + (1 - min(up, 1.0)) * rest / current, 1.0)
            if rest <= 0 or new <= before + 1e-9:
                continue
            out[key] = new
            notes.append({"label": f"{entry}: {who}'s, while {name} doesn't keep its own up*", "value": round(new * current, 1),
                          "confidence": "LOW-MEDIUM", "entry": "model-missing13-next-ailment",
                          "basis": (f"PoB counts only the strongest {ailment}, {name}'s {current:,.0f}; its presses keep that up "
                                    f"{min(up, 1.0):.0%} of the fight, and the rest of it {who}'s {rest:,.0f} is the strongest there")})
    return out, notes


def own_share(gives, steps: int = 60) -> float:
    """The x with gives(x) = x, for a `gives` that never rises with x (damage that shortens the fight it feeds on); 0 where it gives 0."""
    low, high = 0.0, max(gives(0.0), 0.0)
    for _ in range(steps if high > 0 else 0):
        mid = (low + high) / 2
        low, high = (mid, high) if gives(mid) > mid else (low, mid)
    return high


def blood_parry(texts, inflict: float, dps: float, life: float, shield: float, parries: float, reduction: float
                ) -> tuple[float, list[dict]]:
    """(damage a second, notes): the note above. `inflict` Corrupted Blood a second, `reduction` the boss's Physical reduction in %."""
    from builder.search import models

    share = max((float(m.group(1)) / 100 for t in texts if (m := BLOOD_PARRY.match(str(t).strip()))), default=0.0)
    if share <= 0:
        return 0.0, []
    left, rate = 1 - min(max(reduction, 0.0), 100.0) / 100, max(parries, 0.0)
    added = own_share(lambda x: share * left * rate * models.corrupted_blood_held(inflict, dps + x, life, shield)[0])
    held, how = models.corrupted_blood_held(inflict, dps + added, life, shield)
    each = share * left * held
    return added, [{"label": "Bloodbarrier: a Parry hits for the boss's Corrupted Blood*", "value": f"+{added:,.0f} DPS",
                    "confidence": "MEDIUM", "entry": BLOOD_PARRY_ENTRY,
                    "basis": (f"{share:.0%} of {how}, {reduction:.0f}% less for the boss's Physical Damage Reduction: {each:,.0f} a Parry x "
                              f"{parries:.3f} Parries a second" + ("" if parries > 0 else " (the build Parries nothing: 0)"))}]


# --- U259: what more Life is worth to a minion the boss kills, in the search's quick looks (an UNDERCOUNT there, never in a result) ------
# A Reviving minion is dead while it revives: models.minion_alive_model's share of the fight, a line PoB keeps through every what-if. The
# settle works that share out from the boss's hits against the minion's Life; a quick look didn't, so minion Life read as worth nothing.
# The settle now asks the same rule once more at LIFE_STEP x its Life, and a look scales the deaths by that slope. Named: the build's own
# kills of its minions (Sacrifice) are scaled with the boss's; the minion's Armour, Evasion and Block, and a side skill's minions, still
# read as before in a look. The settled score decides every change that stays.
LIFE_STEP = 1.1


def life_slope(rate: float, up: float) -> float:
    """How the boss's kills a second follow the minion's Life: `rate` now, `up` at LIFE_STEP x the Life; rate(x Life) = rate x x^slope.
    0 (no gain) to -8 (a Life just short of outliving his hits: LOW, the bound is mine)."""
    if rate <= 0:
        return 0.0
    return min(max(math.log(max(up, 0.0) / rate) / math.log(LIFE_STEP), -8.0), 0.0) if up > 0 else -8.0


def alive_at(alive: float, slope: float, ratio: float) -> float:
    """The share of the fight a minion alive for `alive` of it now is alive at `ratio` x its Life: dead over alive is its deaths a second
    alive x the seconds it takes to revive, so it moves as the deaths do."""
    if not 0.0 < alive < 1.0 or ratio <= 0:
        return alive
    return 1.0 / (1.0 + (1.0 / alive - 1.0) * ratio ** slope)
