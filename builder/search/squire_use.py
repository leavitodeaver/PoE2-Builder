"""MISSING12 (25 Dec 2026; MISSING_LIST U191, U192, U197 to U199): what each skill in a companion's gem needs before he can use it,
and what it does after its first hit. builder/search/squire.py's rotation plays it out; the texts are the game's own (27643583).

1. WHAT HE CAN'T PAY FOR (U197, U192, an OVERCOUNT). The rotation read one need, Combo. A skill that needs anything else was used
   in every other turn: Hammer of the Gods ("Build Glory by Heavy Stunning enemies"), Sandblast (Glory by Attack Hits), Ancestral Cry
   (Glory by Ignites), Eviscerate and Wind Serpent's Fury ("Consume all Frenzy Charges").
   - Glory: whether a companion gains it is in no source we read (checked: KeywordPopups Glory, "actions taken against enemies will
     generate Glory equal to the monster's Power", has no word on minions; two web searches found no guide or patch note that says).
     The lower reading counts: he gains none, so those skills aren't used; Sandblast's other reading is a row (AS_YOURS).
   - Charges: he can hold them (ActiveSkills infernal_cry_squire: "by expending one of your Squire's Endurance Charges"). They come
     from his own gem: Sniper's Mark ("The next Critical Hit the target receives Activates the Mark ... and grant you a Frenzy Charge"),
     read as his where he cast the Mark (MEDIUM); one Charge a Mark, the least it gives. No source in his gem: 0 uses, said in the
     note. Not read: Charge supports in his gem (Combat Frenzy), your lines that give Allies Charges (UNVERIFIED that any reach him).
   - A gem that holds only such skills deals nothing (PoB counts it at will; before, "left as PoB reads it").
2. WHAT NEEDS SOMETHING ON THE BOSS OR THE GROUND (U198, an OVERCOUNT). Elemental Sundering: "The pulse itself deals no damage, but each
   Ailment Consumed causes an explosion of the corresponding elemental damage type"; PoB's first set with damage, Cold, was counted
   at will. Now each explosion comes when its Ailment is there: the build's own share and applications a second, back again after each
   time he Consumes it (assumptions.snap_found's reading for Snap). Shield Wall: "your Slams, Warcries, and Shield Charge will instantly
   shatter them all. The segments explode when shattered": only then (the boss's own hits on it: not counted, the low side). Frozen Locus:
   "If the Crystal is destroyed it causes an icy explosion": by his Glacial Cascade ("Ice Crystals hit by the final spike explode"); his
   other Hits on its Life aren't counted (the low side).
3. "20% more Damage for each different Skill they have used in the past 8 seconds" (U199, an OVERCOUNT): PoB has it for every skill in the
   gem. Now each hit has it for the skills he really used in the 8 seconds before.
4. WHAT COMES AFTER THE FIRST HIT (U191, an UNDERCOUNT), each as your own skill's reader has it (models.py): Shield Charge's Collision;
   Stampede's Slam, footsteps and patches; Earthquake's Aftershock 4 s later, if the boss still stands there; one Aftershock of
   Supercharged Slam (a release at one stage, 2 s with its end; before, the Impact alone in PoB's shorter time); Glacial Cascade's bursts
   (5 of the 5 to 7 that reach); Siphoning Strike's shockwave and Primal Strikes' spirits on a Shocked boss; Rapid Assault's spearhead with
   a Detonator Skill in his gem, Earthshatter's pillar and Forge Hammer's fissures (one) with a Warcry in it; Crescendo's second Final
   Strike, where it lowers his damage (whether he does it isn't known: the lower of the two counts).
   HOW LONG THAT USE TAKES (AUDIT112). Shield Charge 1.3 s at least (A67-647: base_minimum_channel_time_ms 1300, PoB's HitTime; before,
   PoB's Speed, and the whole gem was brought to the wrong number too: PoB scores such a skill at its HitSpeed). Stampede as yours
   (A67-648: models.stampede_use_time at HIS movement speed): the Slam alone from beside the boss, or a run-up with its footsteps and
   patches and the walk back out, whichever deals more a second; before, every footstep and patch at PoB's attack speed, no run.
   Not counted, said in the note: what needs a Parried boss (Engage, Disengage, Fangs of Frost, Bloodied Blade, Gladiator's Prowess), its
   Heavy Stun (Boneshatter), its Bleeding or Blood Loss (Haemorrhage, Blood Hunt), a Ready Stance (Charged Slash), Sunder's 2nd to 4th area.
5. DUPLICITY (A67-650, an OVERCOUNT): "The next time a nearby enemy would Hit you ... leaving a Shade ... retaliate": once for each Hit
   of the boss that lands on him (models.boss_hits_landed, the reader of a minion's deaths), not at will. Whether he times it or holds it
   until a Hit comes is in no source we read: he holds it (the lower reading), the other is a row. Yours is preview/duplicity.py's.
6. A PART THAT DEALS NO DAMAGE (A67-651, an OVERCOUNT): base_deal_no_damage, which PoB doesn't know, is read from the game's data on
   both sides (the bridge's `noDamage` of a set, `noDamageFirst` of a gem). Of the melee Attacks for his gem: Elemental Sundering's Pulse,
   Frozen Locus' Crystal, Rolling Slam's start, Spearfield's and Bonespear Field's spears before they explode; not Molten Forge, whose own
   use is its Forge Slam (checked: MoltenForgeFallPlayer; the stat sits on its Anvil, a second, triggered skill he isn't given).
   His Spearfield then explodes as yours does: the spears under the boss (models.hazards_on_boss), 80% less as he sets them off at once.
"""
from __future__ import annotations

import math
from types import SimpleNamespace

from builder.search.models import number

WINDOW = 8.0  # s ("used in the past 8 seconds"; a Mark's 8 s)
CHARGES_HELD = 3.0  # (the maximum of a Charge type without more)
AS_YOURS = {"Sandblast": (100.0, 10.0)}  # (models.GLORY_SKILLS: Glory a use; an Attack Hit's on a boss, one each GLORY_GAP s)
DISK_HITS = 10.0 / 0.15  # (Sandblast's disk: base_skill_effect_duration 10000, sand_disk_hit_frequency_ms 150)
GLORY_GAP = 0.5  # s (KeywordPopups Glory: "each Skill can only generate Glory once every 0.5 seconds per monster")
MARK_CHARGES = {"Sniper's Mark": ("Frenzy", 1.0)}  # (the Charge one Activation gives, at least)
CONSUMES = {"Elemental Sundering": (("Freeze", "Cold"), ("Ignite", "Fire"), ("Shock", "Lightning")),
            "Siphoning Strike": (("Shock", "Shockwave"),)}  # name -> (the Ailment it Consumes, the set that lands then)
AILMENT_LASTS = {"Shock": 8.0, "Ignite": 4.0}  # s (their base durations; his own Hits' applications)
SPIKES_LAST, HAMMER_LASTS, SPEARS_LAST = 8.0, 12.0, 30.0  # s (1.0.1: base_skill_effect_duration of the three)
BAIT = "Duplicity"
EARLY_STAT = "hazard_damage_+%_final_for_first_500_ms_when_not_killed_by_self"
BREAKERS = {"Slam", "Warcry", "Detonator"}  # (the skill types that set off what he left)
FUSE = 4.0  # s (Earthquake base_skill_detonation_time 4000)
SLAM_STAGE = 0.85  # s (Supercharged Slam's own attack time, its first stage; models.SLAM_MIN is its shortest channel)
WAVE_BURSTS = (0.55, 0.65, 0.75, 0.85, 0.95)  # (Glacial Cascade: when in a use five of its eight bursts land; LOW, only a Bell reads it)
NOT_COUNTED = {"Engage": "its explosion on a Parried boss", "Disengage": "its shockwave on a Parried boss",
               "Fangs of Frost": "its explosion on a Parried boss", "Bloodied Blade": "its explosion on a Parried boss",
               "Gladiator's Prowess": "its explosion on a Parried boss", "Boneshatter": "its shockwave at a Heavy Stun",
               "Haemorrhage": "its explosion on a Bleeding boss", "Blood Hunt": "its explosion after Blood Loss",
               "Charged Slash": "its spin from Ready Stance", "Sunder": "its 2nd to 4th area on the boss",
               "Shield Wall": "the boss's own hits on the wall", "Frozen Locus": "his other Hits on the crystal"}


def label_sets(sets: list[dict]) -> dict[str, dict]:
    """{label: its set}, the first of a name."""
    return {str(s.get("label")): s for s in reversed(sets)}


def hit_of(sets: dict[str, dict], label: str) -> float:
    return number((sets.get(label) or {}).get("AverageDamage"))


def pob_counts(name: str, first: dict) -> float:
    """The DPS PoB gives the companion's first skill: its hit x its speed; Supercharged Slam's x (1 + one stage) over at least its
    shortest channel (act_str.lua's DPS MORE 100 a stage; CalcOffence 3146: 172.0 at a hit of 86.0, 1.18 a second, POE2T39104).
    (A67-647) Its speed is PoB's HitSpeed where it has one (CalcOffence 4576): Shield Charge's 21.3 a second, not 46.2."""
    from builder.search import models

    hit, speed = number(first.get("AverageDamage")), number(first.get("Speed"))
    if name == models.SLAM and speed > 0:
        return 2 * hit * (number(first.get("HitSpeed")) or 1 / max(1 / speed, models.SLAM_MIN))
    return hit * (number(first.get("HitSpeed")) or speed)


def needs(name: str, asked: list) -> dict:
    """{"needs": {Charge: how many}} or {"blocked": why he can't use it} of a skill, from usage.requirements' list; the Combo
    need is the rotation's own."""
    out: dict = {}
    for q in asked:
        if q.kind in ("combo", "placed banner", "fury"):
            continue
        if q.kind == "charges" and len(q.vars) == 1:
            pool = q.vars[0].removeprefix("use").removesuffix("Charges")
            out.setdefault("needs", {})[pool] = q.amount
            continue
        out["blocked"] = f"needs {q.amount:g} Glory" if "glory" in q.label.lower() and q.amount else q.label
    if name in AS_YOURS and "blocked" in out:
        out["as_yours"] = AS_YOURS[name]
    return out


def stampede(sets: list[dict], move: float = 1.0) -> dict:
    """One use of his Stampede as yours (models.stampede_runup): the Slam alone from beside the boss, or a run-up with its
    footsteps, patches and the walk back out, whichever deals more a second; `move`: his movement speed multiplier."""
    from builder.search import models

    by, move = label_sets(sets), move if move > 0 else 1.0
    counts, _ = models.stampede_counts(sets)
    run = max(models.stampede_radii(sets)[:2])
    alone, ran = models.stampede_use_time(0.0, move, 0.0), models.stampede_use_time(0.0, move, run)
    back = run / (models.STAMPEDE_WALK_SPEED * move)
    slam, whole = hit_of(by, "Slam"), sum(n * hit_of(by, label) for label, n in counts.items())
    if slam <= 0:
        return {}
    if slam / alone >= whole / (ran + back):
        out = {"hit": slam, "time": alone, "how": f"the Slam alone from beside the boss, {alone:.2f} s a use"}
    else:
        out = {"hit": whole, "time": ran + back,
               "how": f"a {run:.1f} m run-up with its footsteps and patches, {ran + back:.2f} s a use with the walk back out"}
    if whole / ran > out["hit"] / out["time"]:
        out["other"] = [("with a run-up and no walk back", {"hit": whole, "time": ran})]
    return out


def hits_on_him(build, index: int, active: int | None, boss: str) -> tuple[float, str]:
    """(the boss's Hits that land on the companion of group `index` a second, how), as Assumptions.minion_boss_kill_rates
    places a Reviving minion: its own Life, defences and range, the boss's unslowed cadence x your Slows on it."""
    from builder.search import bosses, models

    row = next(iter(build.call("useRates", indices=[index], actives=[active or 1])["rates"]), None) or {}
    every = number(build.call("stats", fields=["enemySkillTime"]).get("enemySkillTime"))
    slow = max(1.0, every / bosses.defence_hit_every(boss)) if every > 0 else 1.0
    config = build.call("getConfig") or {}
    player = number((config.get("input") or config).get("enemyDistance")) / 10 or None
    place = {"melee": row.get("minionMelee"), "range": row.get("minionRange")} if row.get("minionRange") else None
    return models.boss_hits_landed(row.get("minionDefence") or {}, number(row.get("minionLife")), place, "him", boss, slow,
                                   player=player, split=0.5)


def baited(move: dict, on_him: tuple[float, str]) -> dict:
    """His Duplicity: it answers one Hit on him, for which he holds it (counted), or which he times (a row)."""
    rate, how = on_him
    if rate <= 0:
        return {**move, "blocked": "answers a Hit on him, and none lands"}
    return {**move, "time": max(move["time"], 1 / rate), "how": f"held until the boss's next Hit on him ({how})",
            "other": [("used just before each of those Hits", {"time": move["time"], "every": 1 / rate})]}


def later(name: str, sets: list[dict], level: dict, stay: float, stats: dict | None = None, move: float = 1.0,
          gems: set[str] = frozenset()) -> dict:
    """What `rotation` needs of a skill's later parts (sections 2 and 4): "hit", "time", "hits", "wants", "steps_want", "leaves",
    "sets_off". `level`: the gem's numbers; `stay`: the chance, each second, that the boss still stands where he stood; `move`:
    his movement speed multiplier; `gems`: the names in his gem's group. "how" and "other" (a reading's words, what it changes) are for the note."""
    from builder.search import bosses, models

    by = label_sets(sets)
    if name in CONSUMES:
        wants = [{"on": on, "hit": hit_of(by, label), "takes": True} for on, label in CONSUMES[name] if hit_of(by, label) > 0]
        return {"hit": 0.0 if name == "Elemental Sundering" else hit_of(by, "Dash"), "wants": wants}
    if name == "Shield Charge":
        both = [hit_of(by, label) for label in models.BOTH_PARTS_SETS[name][0]]
        return {"hit": sum(both)} if all(both) else {}
    if name == models.STAMPEDE:
        return stampede(sets, move)
    if name in models.HAZARD_REACH_ROWS and hit_of(by, "Explosion") > 0:
        n, _ = models.hazards_on_boss(SimpleNamespace(name=name), {**(stats or {}), **sets[0]})
        early = number(level.get(EARLY_STAT)) or -80.0
        if models.CONTROLLED_HAZARD in gems:  # (A67-658: past the first 0.5 s, so no loss, if the boss is still there by then)
            there = stay ** models.CONTROLLED_HAZARD_ARMING
            return {"hit": n * hit_of(by, "Explosion") * there,
                    "how": f"{n:.1f} spears under the boss, {models.CONTROLLED_HAZARD_ARMING:g} s later (Controlled Hazard), "
                           f"when it still stands there {there:.0%} of the time"}
        # Delayed Reaction's go off "immediately after creation" under the boss, so early too (models.delayed_reaction_plan)
        return {"hit": n * hit_of(by, "Explosion") * (1 + early / 100),
                "how": f"{n:.1f} spears under the boss, {-early:g}% less damage as it sets them off at once"
                       + ("; Delayed Reaction's later ones aren't counted" if models.DELAYED_REACTION in gems else "")}
    if name == models.SLAM:
        impact, after = (hit_of(by, label) for label in models.SLAM_SETS)
        return {"hit": impact + after, "time": max(models.SLAM_MIN, SLAM_STAGE) + models.SLAM_END} if impact > 0 else {}
    if name == "Glacial Cascade":
        return {"hits": WAVE_BURSTS}
    if name == "Primal Strikes" and hit_of(by, models.PRIMAL_SPIRITS_SET) > 0:
        spirit = hit_of(by, models.PRIMAL_SPIRITS_SET)
        reach = min(models.PRIMAL_STAMPEDE, (2 * bosses.hit_radius(stats)[0] + models.PRIMAL_WIDTH) / models.PRIMAL_SPACING)
        one = {"on": "Shock", "hit": spirit * models.PRIMAL_SPIRITS_EACH, "takes": False}
        return {"steps_want": [[one], [one],
                               [{"on": "Shock", "hit": spirit * reach * (1 + models.PRIMAL_STAMPEDE_MORE / 100), "takes": True}]]}
    if name == models.EARTHQUAKE and hit_of(by, models.EARTHQUAKE_SET) > 0:
        return {"leaves": {"hit": hit_of(by, models.EARTHQUAKE_SET), "after": FUSE, "stay": stay,
                           "limit": number(level.get("base_number_of_earthquakes_allowed")) or 6}}
    if name == "Rapid Assault" and hit_of(by, "Explosion") > 0:  # (stuck in the boss: it goes where he goes)
        return {"leaves": {"hit": hit_of(by, "Explosion"), "by": ("Detonator",), "limit": 5, "lasts": SPEARS_LAST, "stay": 1.0}}
    if name == "Earthshatter" and hit_of(by, "Explosion") > 0:
        return {"leaves": {"hit": hit_of(by, "Explosion"), "by": ("Warcry",), "lasts": SPIKES_LAST, "stay": stay,
                           "limit": number(level.get("spike_slam_max_spikes")) or 6}}
    if name == "Forge Hammer" and hit_of(by, "Fissures") > 0:
        return {"leaves": {"hit": hit_of(by, "Fissures"), "by": ("Warcry",), "limit": 1, "lasts": HAMMER_LASTS, "stay": stay}}
    if name == models.SHIELD_WALL and hit_of(by, models.SHIELD_WALL) > 0:
        more = number(level.get(models.SHIELD_WALL_STAT)) or 100.0
        return {"hit": 0.0, "leaves": {
            "hit": hit_of(by, models.SHIELD_WALL) * (1 + more / 100), "stay": stay, "lasts": models.SHIELD_WALL_SECONDS,
            "by": (*models.SHIELD_WALL_BREAK_TYPES, models.SHIELD_WALL_CHARGE),
            "limit": number(level.get("base_number_of_shield_walls_allowed")) or models.SHIELD_WALL_LIMIT}}
    if name == models.FROZEN_LOCUS and hit_of(by, "Explosion") > 0:
        return {"hit": 0.0, "leaves": {"hit": hit_of(by, "Explosion"), "by": ("crystal",), "limit": 1, "stay": stay,
                                       "lasts": models.FROZEN_LOCUS_SECONDS}}
    return {}


def charged(name: str, sets: list[dict], rate: float) -> dict:
    """The use of a skill that spends his Charges, at the one Charge he has then: Eviscerate's three Strikes a Charge at 480% more
    Attack Speed, each 5% more than the last; Wind Serpent's Fury's thrust and one Serpent."""
    from builder.search import r10_gemr1

    by = label_sets(sets)
    if name == r10_gemr1.EVISCERATE and rate > 0:
        strikes, faster, ramp = r10_gemr1.EVISCERATE_DEFAULTS
        hit, n = hit_of(by, name), int(strikes)
        return {"time": n / (rate * (1 + faster / 100)), "lands": [((k + 1) / n, hit * (1 + ramp / 100 * k)) for k in range(n)]}
    if name == "Wind Serpent's Fury" and hit_of(by, "Thrust") > 0:
        return {"lands": [(1.0, hit_of(by, "Thrust")), (1.0, hit_of(by, "Serpent"))]}
    return {}


def hits_a_use(move: dict) -> int:
    """How many Hits of `move` land on the boss in one use (a series: the mean's floor is one)."""
    return len(move.get("lands") or move.get("hits") or (1,)) if move["hit"] > 0 else 0


def crit_soon(moves: list[dict], uses: dict[str, float]) -> float:
    """The chance that one of his Critical Hits Activates his Mark while it lasts."""
    miss = 1.0
    for m in moves:
        miss *= (1 - min(max(number(m.get("crit")), 0.0), 1.0)) ** (uses.get(m["name"], 0.0) * hits_a_use(m) * WINDOW)
    return 1 - miss


def boss_state(build) -> dict:
    """{Ailment: (the share of the fight your build keeps it on the boss, its applications a second)}, and "whole": how many
    Consumes end a Freeze (assumptions.snap_found's readers, for your main skill and your other groups)."""
    from builder.search import assumptions as a, models

    stats = a.snap_stats(build)
    rates = a.snap_reapply_rates(stats)
    ups = {"Ignite": a.ailment_uptime(stats, "Ignite"), "Shock": a.shock_share(stats),
           "Freeze": models.immobilised_share(stats, "Freeze")[0]}
    names = {"Ignite": "Ignited", "Shock": "Shocked", "Freeze": "Frozen"}
    return {**{k: (min(max(number(up), 0.0), 1.0), rates.get(names[k], 0.0)) for k, up in ups.items()},
            "whole": max(models.consumes_to_remove("Freeze", stats), 1.0)}


def wants_boss(moves: list[dict]) -> bool:
    """Whether a skill of his asks what is on the boss."""
    return any(m.get("wants") or m.get("steps_want") for m in moves)


def with_boss(moves: list[dict], uses: dict[str, float], boss: dict) -> list[dict]:
    """`moves` with each "wants" told its Ailment's share and applications a second: your build's (boss_state) and his own Hits'."""
    if not wants_boss(moves):
        return moves
    own = {}
    for ailment, lasts in AILMENT_LASTS.items():
        rate = sum(uses.get(m["name"], 0.0) * hits_a_use(m) * number((m.get("puts") or {}).get(ailment)) for m in moves)
        own[ailment] = (1 - math.exp(-rate * lasts), rate)

    def told(want: dict) -> dict:
        (up, rate), (his_up, his_rate) = boss.get(want["on"], (0.0, 0.0)), own.get(want["on"], (0.0, 0.0))
        size = 1.0 if want["on"] != "Freeze" else 1 / boss.get("whole", 1.0)
        return {**want, "up": 1 - (1 - up) * (1 - his_up), "rate": rate + his_rate, "takes": size if want["takes"] else 0.0}

    return [{**m, **({"wants": [told(w) for w in m["wants"]]} if m.get("wants") else {}),
             **({"steps_want": [[told(w) for w in step] for step in m["steps_want"]]} if m.get("steps_want") else {})} for m in moves]


class Ground:
    """What his skills leave behind and what is on the boss, as his fight goes on: `rotation` asks it for a use's later damage."""

    def __init__(self, immune: float = 1.0) -> None:
        self.left: list[dict] = []
        self.gone: dict[str, list[tuple[float, float]]] = {}  # Ailment -> [(a part Consumed, from when it can come back)]
        self.immune = immune

    def found(self, want: dict, at: float) -> float:
        """The chance that the Ailment is there at `at`; Consumes its part."""
        rate = number(want.get("rate"))
        away = [(part * math.exp(-rate * max(at - back, 0.0)), max(back, at)) for part, back in self.gone.get(want["on"], ())]
        still = sum(part for part, _ in away)
        chance = number(want.get("up")) * (1 - still)
        if want.get("takes"):  # (what is still away stays away; what came back is Consumed again)
            waits = {back: sum(p for p, b in away if b == back) for _, back in away}
            waits[at + self.immune] = waits.get(at + self.immune, 0.0) + (1 - still) * want["takes"]
            self.gone[want["on"]] = [(part, back) for back, part in waits.items() if part > 1e-9]
        return chance

    def after(self, move: dict, step: int, now: float, took: float) -> tuple[float, int]:
        """(the damage beside its own hits, how many hits) of a use of `move` from `now` that takes `took` s."""
        end, dealt, hits = now + took, 0.0, 0
        steps = move.get("steps_want")
        for want in (steps[step % len(steps)] if steps else move.get("wants") or ()):
            dealt += want["hit"] * self.found(want, end)
        if off := move.get("sets_off"):
            going = [x for x in self.left if set(x.get("by") or ()) & set(off) and x["ends"] >= end]
            self.left = [x for x in self.left if not any(x is g for g in going)]
            dealt += sum(x["hit"] * x["stay"] ** (end - x["placed"]) for x in going)
            hits += len(going)
        if leaves := move.get("leaves"):
            mine = [x for x in self.left if x["name"] == move["name"] and x["ends"] > end]
            others = [x for x in self.left if x["name"] != move["name"]]
            limit, fuse = max(int(leaves["limit"]), 1), leaves.get("after")
            fresh = {**leaves, "name": move["name"], "placed": end, "ends": end + (fuse or leaves.get("lasts") or 0.0)}
            if fuse is None:
                mine = [*mine, fresh][-limit:]
            elif len(mine) < limit:  # ("Cannot create Jagged Ground if you already have the maximum number of active patches")
                dealt, hits = dealt + leaves["hit"] * leaves["stay"] ** fuse, hits + 1
                mine.append(fresh)
            self.left = [*others, *mine]
        return dealt, hits


def sets_off(name: str, types: set[str]) -> set[str]:
    """What a use of skill `name` sets off (the "by" of what `later` leaves)."""
    from builder.search import models

    return (types & BREAKERS) | ({models.SHIELD_WALL_CHARGE} & {name}) | ({"crystal"} if name == "Glacial Cascade" else set())


def settled(moves: list[dict], rotation, boss: dict) -> list[dict]:
    """`moves` with what hangs on his own uses filled in: the Charges his Mark gives, and what is on the boss."""
    if not any(m.get("needs") for m in moves) and not wants_boss(moves):
        return moves
    uses = rotation(moves)["uses"]
    soon = crit_soon(moves, uses)
    moves = [{**m, "gives": {pool: n * soon}} if (pool := MARK_CHARGES.get(m["name"], ("", 0))[0]) and (n := MARK_CHARGES[m["name"]][1])
             else m for m in moves]
    return with_boss(moves, uses, boss)


def ways(moves: list[dict]) -> list[list[dict]]:
    """`moves` as they are, and with each series' last step done twice where a Crescendo support or his weapon lets him."""
    if not any(m.get("twice") for m in moves):
        return [moves]
    return [moves, [{**m, "steps": [*m["steps"], m["steps"][-1]],
                     **({"steps_want": [*m["steps_want"], m["steps_want"][-1]]} if m.get("steps_want") else {})}
                    if m.get("twice") else m for m in moves]]


def as_yours(moves: list[dict]) -> list[dict]:
    """`moves` if he gains Glory from his Attack Hits as you do: the other reading's row."""
    out = []
    for m in moves:
        gives = {f"{x['name']} Glory": x["as_yours"][1] * min(hits_a_use(m), max(1.0, m["time"] / GLORY_GAP))
                 for x in moves if x.get("as_yours") and x is not m and not m.get("blocked")}
        if m.get("as_yours"):
            m = {**m, "blocked": None, "needs": {f"{m['name']} Glory": m["as_yours"][0]},
                 "lands": [(1.0, m["hit"] * DISK_HITS)] if m["name"] == "Sandblast" else m.get("lands")}
        out.append({**m, "gives": {**(m.get("gives") or {}), **gives}} if any(gives.values()) else m)
    return out


def said(moves: list[dict], got: dict, rotation, counted: float) -> str:
    """The note's words: what he can't use, how many of his skills count for "different Skill", and what isn't counted."""
    out = ""
    if glory := [f"{m['name']} ({m['blocked']})" for m in moves if m.get("blocked")]:
        out += (f" Not used: {', '.join(glory)}. No source says that a companion gains Glory, or meets such a need, as you do: the "
                "lower reading counts.")
        if any(m.get("as_yours") for m in moves):
            out += f" If his Hits gave him Glory as yours do: x{rotation(as_yours(moves))['dps'] / counted:.3f}."
    if poor := [f"{m['name']} ({', '.join(f'{n:g} {k} Charge' for k, n in m['needs'].items())} a use)" for m in moves
                if m.get("needs") and got["uses"][m["name"]] <= 0]:
        out += f" Not used: {', '.join(poor)}: nothing in his own gem gives him that Charge."
    if len(moves) > 1 and any(m.get("each") for m in moves):
        out += (f" {moves[0]['each']:g}% more Damage for each different skill used in the past 8 seconds: {got['kinds']:.1f} of his "
                f"{len(moves)} on average.")
    if any(m.get("twice") for m in moves):
        out += " Final Strikes once or twice in succession: the lower of the two counts."
    for m in moves:
        if m.get("how") and not m.get("blocked"):
            out += f" {m['name']}: {m['how']}."
        for words, change in (m.get("other") or ()) if not m.get("blocked") else ():
            other = rotation([{**x, **change} if x is m else x for x in moves])["dps"] / counted
            out += f" {m['name']} {words}: x{other:.3f}."
    if parts := [f"{m['name']}: {NOT_COUNTED[m['name']]}" for m in moves if m["name"] in NOT_COUNTED]:
        out += f" Not counted: {'; '.join(parts)}."
    return out


# 5. THE AILMENTS ON HIS BELL (U188, an UNDERCOUNT). The shockwave "Gains 30% of Physical Damage as Extra Damage of each Type matching an
#    Elemental Ailment on the Bell": counted for your own Bell (models.bell_ailment_bonus, RESEARCH63 R63-3), not for his. The extra is
#    PoB's: the shockwave once more with all three (the bridge's "gained"), a third of it each. His Hits put Ignite, Chill and Shock on
#    the Bell at PoB's own chances against the boss, x the boss's Ailment Threshold / the Bell's (a chance grows evenly with the Hit's
#    share of the threshold: CalcOffence 5622). The next Hit on that Bell has it; taken to last as long as the Bell (6 s; Ignite's 4 s is
#    renewed by his next Hits). Not counted: Freeze and Electrocute on the Bell where he puts no Chill or Shock on it, the Ailments of
#    your own Hits (the low side).
def bell_extra(shockwave: dict, wave: float) -> dict[str, float]:
    """{Element: what it adds to one shockwave of his Bell}."""
    more = number(shockwave.get("gained")) - wave
    return {kind: more / 3 for kind in ("Fire", "Cold", "Lightning")} if more > 0 else {}


def bell_puts(hit: dict, threshold: float) -> dict[str, float]:
    """{Element: the chance that one Hit of the skill's set `hit` puts its Ailment on his Bell} at the Bell's own `threshold`."""
    boss = number(hit.get("EnemyAilmentThreshold"))
    if threshold <= 0 or boss <= 0:
        return {}
    chances = {kind: min(number(hit.get(f"{ailment}ChancePerHit")) / 100 * boss / threshold, 1.0)
               for kind, ailment in (("Fire", "Ignite"), ("Cold", "Chill"), ("Lightning", "Shock"))}
    return {kind: c for kind, c in chances.items() if c > 0}
