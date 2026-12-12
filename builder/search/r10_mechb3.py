"""New 1.0 mechanics of MECH-B3's queue (R10 MECHBC1; PLAN_R10 rule 4: new 1.0 mechanics in a module of one's own).

Each function models a 1.0.0 patch-note line (scratch/manager/research/patchnotes/1.0.0.md, cited by line) from its
words and the game data; every one is on only under the 1.0 rules (builder.rules10.on()).
"""
from __future__ import annotations

import re

from builder import rules10
from builder.search.models import Skill, number, pob_data_05, raw_mod

# Phasing (1.0.0 line 1311; PATCH1 row 1311, an OVERCOUNT): "Projectile Acceleration II: Has been renamed to Phasing. It
# no longer grants Supported Skills have 40% more Projectile Speed, or Projectiles from Supported Skills have 40% chance
# to Pierce an Enemy. It instead now grants Supported Skills have 40% increased Projectile Speed, and Projectiles from
# Supported Skills cannot collide with enemies within 6 metres." The speed and pierce numbers are the gem's data (the
# 11 Dec export replaces them: WAITS-1.0-DATA). The no-collision rule is a new mechanic no data reader holds: a
# projectile flies through anything within 6 m of where it was fired (you), so it can hit the boss only where part of
# the boss lies beyond 6 m: the boss's centre d m from you, its hit radius r: d + r > 6 (LOW reading: "within 6 metres"
# taken from the projectile's origin, you, and a projectile still overlapping the boss past 6 m taken to collide). d is
# the fight distance the build is calculated at (PoB's enemyDistance, else the main skill's natural distance), so at the
# tool's natural 5 m ranged distance a Phasing main skill would hit only bosses with r > 1 m. The manager's RULING A65-25
# (8 Dec): the build stands back past 6 - r (the play it chooses): the HEADLINE is x1 there; "at d: x0" and the distance
# cost (not counted) are rows (the distance rule, conditions._boss_distance, MECH-A's, doesn't choose it yet: FOR MECH146).
# Not counted: Phasing on a side / triggered skill (named), returning projectiles' second pass (their return starts far
# away: it may collide; LOW, not counted either way).
PHASING_NAMES = ("Phasing", "Projectile Acceleration II")  # (the 1.0 name; the 0.5 gem it replaces, under 1.0 rules)
PHASING_METRES = 6.0
PHASING_ENTRY = "model-r10-mechbc1-phasing-no-collision"
PHASING_DATA = ("; its 1.0 40% increased Projectile Speed and lost 40% Pierce are the gem's data: until the 11 Dec "
                "export PoB keeps 0.5's 40% more speed and 40% Pierce (WAITS-1.0-DATA)")
PHASING_MARGIN = 0.5  # (m past 6 - r where the headline stands: a reading of "past", only in the note's words)


def phasing_model(main: Skill | None, main_types: set[str], group_gems: list[dict], metres: float, where: str,
                  radius: float) -> tuple[list[dict], list[dict]]:
    """(R10, 1.0.0 line 1311) Phasing's 'cannot collide with enemies within 6 metres' on the main skill's projectiles
    (see above): no mod (the headline stands back past 6 - r, RULING A65-25), a note with the x0-at-d row when the boss
    lies wholly within 6 m at d, an x1 note otherwise. `metres`: the boss's centre from you (`where`: how it was set); `radius`:
    the boss's hit radius (m)."""
    if not rules10.on() or main is None or "Projectile" not in main_types:
        return [], []
    names = {g.get("name") for g in group_gems if g.get("enabled", True)}
    if not names & set(PHASING_NAMES):
        return [], []
    label = f"Phasing: {main.name}'s projectiles can't collide within {PHASING_METRES:g} m*"
    back = max(PHASING_METRES - radius, 0.0)
    if metres + radius > PHASING_METRES:
        return [], [{"label": label, "value": "x1", "confidence": "LOW", "entry": PHASING_ENTRY,
                     "basis": (f"1.0 (patch 1.0.0): Phasing's projectiles cannot collide with enemies within "
                               f"{PHASING_METRES:g} m; the boss stands {metres:g} m away ({where}) with a {radius:g} m "
                               f"hit radius, so part of it lies beyond {PHASING_METRES:g} m and the projectiles still hit "
                               "(LOW: a projectile overlapping the boss past 6 m taken to collide)" + PHASING_DATA)}]
    # (the manager's RULING A65-25, 8 Dec: never zero a main skill on a LOW reading and an unchosen play; a build
    # socketing Phasing stands back past 6 m - the boss's radius: that is the HEADLINE, x1; "within 6 m: x0" and the
    # distance cost are ROWS, said in the play guide. The cost of standing back isn't counted: the main skill's
    # readings at its natural distance are kept, a row.)
    stand = back + PHASING_MARGIN
    return [], [{"label": label, "value": "x1 (standing back)", "confidence": "LOW", "entry": PHASING_ENTRY,
                 "basis": (f"1.0 (patch 1.0.0): Phasing's projectiles cannot collide with enemies within "
                           f"{PHASING_METRES:g} m. Headline: the build stands about {stand:.1f} m from the boss's centre "
                           f"(past {PHASING_METRES:g} m less its {radius:g} m hit radius), the play a Phasing build "
                           f"chooses: x1. Rows: at {metres:g} m ({where}) the boss lies wholly within {PHASING_METRES:g} m "
                           "and the projectiles pass through it: x0; what standing back costs isn't counted (the main "
                           "skill's readings at its natural distance kept; LOW)" + PHASING_DATA),
                 "play": (f"Phasing: stand more than {back:.1f} m from the boss's centre (about {stand:.1f} m), or its "
                          f"projectiles fly through the boss: with it x1; at {metres:g} m x0.")}]


# Shock-or-Electrocute supports (1.0.0 line 1160; PATCH1 row 1160, an UNDERCOUNT): "A number of Support Gems that required
# you to Shock an enemy now also function when Electrocuting an enemy. This includes Coursing Current, Electromagnetism,
# Thrill of the Kill and Static Shocks." Under rules10.on() the Static Shocks attach rate (assumptions.static_shocks,
# MECH112's model) and Coursing Current's row (assumptions.coursing_current_origin, MECHB108) read each supported
# skill's Electrocutes of the boss a second beside its Shocks: an extra source (its Electrocutes a second, chance 1).
# The Electrocutes come from models.buildup_rate (PoB's Electrocute buildup a hit x hits a second, the boss's threshold
# x6 window and the pause while Electrocuted: MECH-A's reader) on the MAIN skill's stats only: a side skill's own
# Electrocute buildup isn't in its useRates row (a GAP: those count Shocks only, an undercount). Shocks and Electrocutes
# are taken as separate trigger events (one hit that does both: counted twice, a small overcount, LOW). Electromagnetism
# (conditions, MECH-A's) and Thrill of the Kill (models.cull_buff_share, GEM's) are routed (FOR MECH146 / GEM77).
def electrocute_source(name: str, main: Skill | None, main_stats: dict) -> tuple[str, float, float] | None:
    """(R10, 1.0.0 line 1160) (label, Electrocutes of the boss a second, 1.0) for the supported skill `name` when it is
    the main skill (main_stats: its stats with the boss's threshold fields), else None; None under 0.5 rules."""
    from builder.search.models import buildup_rate

    if not rules10.on() or main is None or name != main.name:
        return None
    rate = buildup_rate(main_stats, "Electrocute")
    return (f"{name} Electrocutes (1.0: they trigger it too)", rate, 1.0) if rate > 0 else None


# Burst Nova (1.0.0 line 1291; PATCH1 row 1291, an UNDERCOUNT): "Nova Projectiles II: Has been renamed Burst Nova, and now
# adds a 4 second cooldown (previously 8)." The cooldown is the gem's data (sup_dex.lua SupportNovaProjectilesTwoPlayer:
# cooldown = 8, storedUses = 1), which PoB 0.5 data still holds, so a Nova II main skill's uses are capped at one per 8 s
# in place of 4 s. The gem "Cannot Support Skills which already have a cooldown" (its description; excludeSkillTypes
# SkillType.Cooldown), so the support's 8 s is the supported skill's whole cooldown, and a 100% MORE CooldownRecovery
# (CalcOffence: cooldownBase / calcLib.mod(..., "CooldownRecovery"), mod = (1 + inc) x more) halves it exactly to 4 s
# with the build's own recovery kept. Keyed on the 0.5 name only: once PoB's 1.0 data names it Burst Nova with its 4 s,
# the fix switches itself off (no double count). The circle (GEM29's nova_projectiles_model) keys on the stat, not the
# name: unchanged. Not counted: a side skill supported by it (its own use rate is the side model's; named in the note).
BURST_NOVA_OLD = "Nova Projectiles II"  # (PoB 0.5 data's name, with the 8 s cooldown)
BURST_NOVA_COOLDOWN_05, BURST_NOVA_COOLDOWN_10 = 8.0, 4.0
BURST_NOVA_ENTRY = "model-r10-mechbc1-burst-nova-cooldown"


def burst_nova_model(main: Skill | None, group_gems: list[dict]) -> tuple[list[dict], list[dict]]:
    """(R10, 1.0.0 line 1291) Burst Nova's 4 s cooldown on a main skill PoB 0.5 data gives Nova Projectiles II's 8 s:
    CooldownRecovery MORE 100 on it (see above); nothing under 0.5 rules or once the data is 1.0's."""
    # (GAP4, 11 Dec) the 1.0 PoB data overlay's Burst Nova carries cooldown 4 (checked: data/pob-data-1_0/game-27312575
    # sup_dex.lua "Burst Nova" levels [1] cooldown = 4): off there by pob_data_05() as well as by the 0.5 name
    if not rules10.on() or main is None or not pob_data_05():
        return [], []
    if not any(g.get("name") == BURST_NOVA_OLD and g.get("enabled", True) for g in group_gems):
        return [], []
    more = 100.0 * (BURST_NOVA_COOLDOWN_05 / BURST_NOVA_COOLDOWN_10 - 1)
    return [raw_mod("CooldownRecovery", "MORE", more, main.name, tag=BURST_NOVA_ENTRY)], [{
        "label": f"Burst Nova: {main.name}'s cooldown {BURST_NOVA_COOLDOWN_10:g} s (was {BURST_NOVA_COOLDOWN_05:g})",
        "value": f"x{BURST_NOVA_COOLDOWN_05 / BURST_NOVA_COOLDOWN_10:g} cooldown recovery", "confidence": "HIGH",
        "entry": BURST_NOVA_ENTRY,
        "basis": ("1.0 (patch 1.0.0 line 1291): Nova Projectiles II is renamed Burst Nova and its cooldown is 4 s "
                  "(previously 8); PoB's 0.5 data still has 8 s, so the supported skill's cooldown recovery is doubled "
                  "(the gem can't support a skill with its own cooldown, so this is its whole cooldown). A side skill "
                  "supported by it keeps 8 s (not counted)")}]


# 1.0 base cast times over PoB 0.5 data's (1.0.0 lines 524, 933, 935, 940, 944, 1042, 1047; models.CAST_TIME_10, read
# in Skill.of):
# PoB's use rate is 1 / (baseTime / speed + TotalCastTime) (CalcOffence 2886 / 2980, baseTime = skillData.castTimeOverride
# or the gem's castTime), so the skill gets castTimeOverride = the 1.0 base and TotalCastTime BASE minus the 0.5 +s
# (where it had one).
CAST_TIME_10_ENTRY = "model-r10-mechbc1-cast-time-10"
# The same lines' other 1.0 numbers (AUDIT66 A66-20: lines 940 and 944 WHOLE, under the same data tell: the skill's
# 0.5 cast time in PoB's data, Skill.cast_time_10_from): Lightning Conduit "deals 49-146 Lightning Damage at Gem level 13
# (previously 69-208), scaling up to 133-398 Lightning damage at Gem level 20 (previously 189-568)": a Damage MORE of the
# level-20 ratio 531 / 757 (level 13's 195 / 277 is within 0.5%); Snap "No longer has 50% More damage with Hits for
# Explosions originating from a Unique Enemy" (PoB act_int.lua Snap's Cold set: snap_damage_+%_final_if_created_from_unique
# 50, a Damage MORE while the enemy is Unique, which every boss preset is: PoB's Guardian / Pinnacle boss sets
# Condition:Unique, ConfigOptions 2017-2098): a Damage MORE of 1 / 1.5 on Snap while its Cold set is the one scored.
CAST_DAMAGE_10 = {"Lightning Conduit": ((133 + 398) / (189 + 568), None,
                                        "133-398 Lightning at gem level 20, was 189-568 (1.0.0 line 940)"),
                  "Snap": (1 / 1.5, "Cold", "no 50% more damage against a Unique enemy, which every boss is "
                                            "(1.0.0 line 944)")}


def cast_time_10_mods(skills: list[Skill]) -> tuple[list[dict], list[dict]]:
    """(R10) PoB mods and a note for each skill whose 0.5 data's cast time Skill.of replaced (cast_time_10_from)."""
    mods: list[dict] = []
    notes: list[dict] = []
    for name in sorted({s.name for s in skills if s.cast_time_10_from is not None}):
        skill = next(s for s in skills if s.name == name)
        old, added = skill.cast_time_10_from
        mods += [{"kind": "SkillData", "skill": name, "key": "castTimeOverride", "value": skill.cast_time}]
        if added > 0:
            mods.append(raw_mod("TotalCastTime", "BASE", -added, name, tag=CAST_TIME_10_ENTRY))
        damage = CAST_DAMAGE_10.get(name)  # (A66-20: the line's damage too, same tell)
        if damage is not None and (damage[1] is None or skill.stat_set in (None, damage[1])):
            mods.append(raw_mod("Damage", "MORE", 100 * (damage[0] - 1), name, tag=CAST_TIME_10_ENTRY))
            notes.append({"label": f"{name}: 1.0's damage x{damage[0]:.3f}", "value": f"x{damage[0]:.3f}",
                          "confidence": "HIGH", "entry": CAST_TIME_10_ENTRY,
                          "basis": f"1.0 (patch 1.0.0): {damage[2]}; PoB's gem data is still 0.5's"})
        notes.append({"label": f"{name}: {skill.cast_time:g} s base cast time (1.0)", "value": f"{skill.cast_time:g} s",
                      "confidence": "HIGH", "entry": CAST_TIME_10_ENTRY,
                      "basis": (f"1.0 (patch 1.0.0): {name} has a {skill.cast_time:g} s base cast time"
                                + (f" and no longer +{added:g} s to Total Cast Time (PoB's 0.5 data: {old:g} s + "
                                   f"{added:g} s)" if added > 0 else f" (PoB's 0.5 data: {old:g} s)")
                                + "; its use rate and Energy cost read the 1.0 time")})
    return mods, notes


# 1.0 numbers of skills granted by uniques (COV75's routed lines, the manager 8 Dec; 1.0.0 lines 447, 451, 465-466, 493),
# over PoB 0.5's skill data (vendor Data/Skills), each applied under rules10.on() to the named skill wherever the build
# uses it; PROVISIONAL until the 11 Dec game files (poe2db 8 Dec has no 1.0 skill data: the notes' words only). The
# real-PoB test pins PoB's 0.5 values (it fails when PoB ships 1.0's: the signal to drop a row).
#   - Coiling Bolts (Liminal Coil, line 451): base Critical Hit Chance 9% (PoB act_int.lua critChance 7): +2 BASE.
#   - Starfall (The Stars Answer, Runeseeker's Call, line 493; PoB other.lua TheStarsAnswerCometPlayer's sets "Small
#     Star" / "Large Star"): Small crit 11% (PoB 8), Physical and Cold 245-368 each at 20 (PoB 240-361), radius 1 m (PoB
#     0.8); Large crit 14% (PoB 12), 394-592 each (PoB 240-361 + 361-541 = 601-902), radius 1.7 m (PoB 1.4). Damage as
#     a MORE of the level-20 ratio ("less Skill growth per level": other levels' ratios unknown, the level-20 one used),
#     area as an AreaOfEffect MORE of the radius ratio squared; each on its own set (the bridge's BridgeStatSet tag).
#   - Embrace The Fall (Nightfall's Soaring Midnight, line 466): 1.5 s Base Attack Time: NOT here, MECHBB2's
#     BASE_ATTACK_TIME_1_0 (r10-mechb2 c75a0c8ed, the added / base attack-time mechanism of line 852) does it (checked:
#     git show r10-mechb2 models.py BASE_ATTACK_TIME_1_0, 8 Dec); one rule, no double count.
#   - Compose Requiem (The Last Lament, line 447, "Requiem no longer has a mana cost"; PoB act_str.lua
#     CrossbowRequiemAmmoPlayer costs 22-? Mana a level, the fired Requiem 0 already): ManaCost MORE -100.
#   - Soaring Midnight's "base cost of 0" (line 465): PoB 0.5's data already costs 0 Mana at every level (checked:
#     other.lua 16528's levels, cost Mana 0), so nothing to change; its "scales with base costs from other sources" is
#     PoB's ordinary cost sum.
#   - Lines 377 (Shattering Spite), 419 (Molten Crash), 515 (Righteous Descent), 529 (Starborn Onslaught) are Added
#     Attack Time: MECHBB2's one mechanism for line 852 (ROUTED).
GRANTED_ENTRY = "model-r10-mechbc1-granted-skills-10"
GRANTED_10 = {
    "Coiling Bolts": (("CritChance", "BASE", 2.0, None, "base Critical Hit Chance 9%, PoB's 0.5 data 7% (1.0.0 line 451)"),),
    "Starfall": (
        ("CritChance", "BASE", 3.0, "Small Star", "Small Stars' base Critical Hit Chance 11%, PoB 8%"),
        ("Damage", "MORE", 100 * ((245 + 368) / (240 + 361) - 1), "Small Star",
         "Small Stars 245-368 Physical and Cold at gem level 20, PoB 240-361"),
        ("AreaOfEffect", "MORE", 100 * ((1.0 / 0.8) ** 2 - 1), "Small Star", "Small Stars' radius 1 m, PoB 0.8 m"),
        ("CritChance", "BASE", 2.0, "Large Star", "Large Stars' base Critical Hit Chance 14%, PoB 12%"),
        ("Damage", "MORE", 100 * ((394 + 592) / (601 + 902) - 1), "Large Star",
         "Large Stars 394-592 Physical and Cold at gem level 20, PoB 601-902"),
        ("AreaOfEffect", "MORE", 100 * ((1.7 / 1.4) ** 2 - 1), "Large Star", "Large Stars' radius 1.7 m, PoB 1.4 m")),
    "Compose Requiem": (("ManaCost", "MORE", -100.0, None, "no mana cost (1.0.0 line 447)"),),
}


def granted_skills_10(skills: list[Skill]) -> tuple[list[dict], list[dict]]:
    """(R10) PoB mods and a note for each unique-granted skill of GRANTED_10 the build uses (see above); none under
    POE2_RULES=0.5, or over the 1.0 PoB data overlay (GAP4, 11 Dec: it already holds them, e.g. Starfall's Small Star
    critChance 11, vendor PoB 8: data/pob-data-1_0/game-27312575 other.lua TheStarsAnswerCometPlayer; adding +3 again
    would be an OVERCOUNT)."""
    if not rules10.on() or not pob_data_05():
        return [], []
    mods: list[dict] = []
    notes: list[dict] = []
    for name in sorted({s.name for s in skills} & set(GRANTED_10)):
        for key, kind, value, label, why in GRANTED_10[name]:
            mod = raw_mod(key, kind, value, name, tag=GRANTED_ENTRY)
            if label:
                mod["statSets"] = [label]
            mods.append(mod)
        notes.append({"label": f"{name}: 1.0's numbers (PROVISIONAL)", "value": "1.0", "confidence": "MEDIUM",
                      "entry": GRANTED_ENTRY,
                      "basis": "1.0 (patch 1.0.0): " + "; ".join(w for *_, w in GRANTED_10[name])
                               + "; PoB's data is still 0.5's; the 11 Dec game files settle them"})
    return mods, notes


# Inevitable Attack Critical Hits (1.0.0 line 257; Hinekora's Sight's new line, new drops only; an UNDERCOUNT): PoB 0.5's
# ModParser reads "Inevitable Critical Hits" (flag InevitableCriticalHits, CalcOffence 3909: CritChance 100% with the
# re-roll penalty on crit damage) but not the Attack-only wording, so the line is given to PoB as that flag on Attacks
# (KeywordFlag Attack). The keyword's meaning is taken as the Oracle's (Forced Outcome's "Inevitable Critical Hits",
# KeywordPopups InevitableCriticalHits) narrowed to Attacks (the 1.0 popup: UNVERIFIED until the 11 Dec export). Read
# under both rules (the 0.5 data has no such line).
INEVITABLE_ATTACK_CRITS = re.compile(r"^Inevitable Attack Critical (?:Hits|Strikes)$", re.I)
INEVITABLE_ATTACK_ENTRY = "model-r10-mechbc1-inevitable-attack-crits"


def inevitable_attack_crits(texts: list[str]) -> tuple[list[dict], list[dict]]:
    """(R10, 1.0.0 line 257) The InevitableCriticalHits flag on Attacks for each "Inevitable Attack Critical Hits"
    line PoB doesn't parse (see above)."""
    if not any(INEVITABLE_ATTACK_CRITS.match(t.strip()) for t in texts):
        return [], []
    return [raw_mod("InevitableCriticalHits", "FLAG", 1, tag=INEVITABLE_ATTACK_ENTRY, keywords=["Attack"])], [{
        "label": "Inevitable Attack Critical Hits", "value": "on Attacks", "confidence": "MEDIUM",
        "entry": INEVITABLE_ATTACK_ENTRY,
        "basis": ("1.0 (patch 1.0.0 line 257, Hinekora's Sight): PoB reads only 'Inevitable Critical Hits'; given to it as "
                  "that flag on Attacks (CritChance 100% with the crit-damage re-roll penalty, as Forced Outcome's; the "
                  "1.0 keyword text UNVERIFIED)")}]


# Rain Skills fire an additional Projectile (1.0.0 line 1460; the Dyad / Twin / Gemini Crossbow implicit, new drops only,
# replacing "Loads an additional Bolt"; an UNDERCOUNT): PoB 0.5's ModParser has "skills fire an additional projectile"
# and the Grenade / Wand / Attack forms, no Rain form (checked: ModParser.lua grep "fire an additional projectile"; what it
# makes of the line: tests/test_r10_mechbc1_pob.py). Given to PoB as ProjectileCount BASE +N on the main skill when it is a
# Rain skill (SkillType Rain); a Rain side skill isn't read (named). The bases' implicit itself is ITEMS1's (the bases).
RAIN_PROJECTILES = re.compile(r"^Rain Skills fire (an|\d+) additional Projectiles?$", re.I)
RAIN_PROJECTILES_ENTRY = "model-r10-mechbc1-rain-projectiles"


def rain_projectiles(texts: list[str], main: Skill | None, main_types: set[str]) -> tuple[list[dict], list[dict]]:
    """(R10, 1.0.0 line 1460) ProjectileCount +N on a Rain main skill for each "Rain Skills fire N additional
    Projectiles" line (see above)."""
    count = sum(1 if m.group(1).lower() == "an" else int(m.group(1))
                for t in texts if (m := RAIN_PROJECTILES.match(t.strip())))
    if count <= 0 or main is None:
        return [], []
    if "Rain" not in main_types:
        return [], [{"label": f"Rain Skills fire {count} additional Projectile(s): not the main skill's", "value": 0,
                     "confidence": "HIGH", "entry": RAIN_PROJECTILES_ENTRY,
                     "basis": f"{main.name} isn't a Rain skill (a Rain side skill isn't read)"}]
    return [raw_mod("ProjectileCount", "BASE", count, main.name, tag=RAIN_PROJECTILES_ENTRY)], [{
        "label": f"{main.name}: +{count} Projectile(s) (Rain Skills line)", "value": f"+{count}", "confidence": "HIGH",
        "entry": RAIN_PROJECTILES_ENTRY,
        "basis": ("1.0 (patch 1.0.0 line 1460): the Dyad / Twin / Gemini Crossbow implicit 'Rain Skills fire an "
                  "additional Projectile', which PoB 0.5 doesn't parse")}]


# Blood Price (1.0.0 line 220; new copies only; an UNDERCOUNT): "Attacks gain added Physical Damage equal to 25-33% of
# their Life Cost, and Blood Magic". PoB 0.5 parses "Attacks have Blood Magic" (CostLifeInsteadOfMana on Attacks) but has
# no added-damage-from-Life-Cost form, so the main Attack gets PhysicalMin / PhysicalMax BASE = N% of PoB's LifeCost for
# it (the added damage doesn't change the cost, so one read is exact). A Blood Magic line PoB can't parse is the text's,
# not modelled here. (RECHECK1, 11 Dec: the 1.0 export's row UniqueAttacksGainAddedPhysicalFromPercentLifeCosts1 reads
# "Attacks gain added Physical damage equal to (15-20)% of their Life Cost" (not the notes' 25-33; the regex reads the
# rolled number, so nothing here changes), and Blood Magic is the keystone line "Blood Magic" (UniqueBloodMagic1 / 2).)
LIFE_COST_PHYSICAL = re.compile(r"^Attacks gain (?:added Physical Damage|Physical Damage added) equal to "
                                r"(\d+(?:\.\d+)?)% of their Life Cost$", re.I)
LIFE_COST_PHYSICAL_ENTRY = "model-r10-mechbc1-life-cost-physical"


def life_cost_percent(texts: list[str]) -> float:
    """(R10, 1.0.0 line 220) The build's "Attacks gain added Physical Damage equal to N% of their Life Cost", summed."""
    return sum(float(m.group(1)) for t in texts if (m := LIFE_COST_PHYSICAL.match(t.strip())))


def life_cost_physical(percent: float, main: Skill | None, life_cost: float) -> tuple[list[dict], list[dict]]:
    """(R10, 1.0.0 line 220) Added Physical on the main Attack equal to `percent`% of its Life Cost (PoB's LifeCost)."""
    if percent <= 0 or main is None or not main.attack:
        return [], []
    added = percent / 100 * max(life_cost, 0.0)
    label = f"{main.name}: added Physical equal to {percent:g}% of its Life Cost"
    if added <= 0:
        return [], [{"label": label, "value": 0, "confidence": "HIGH", "entry": LIFE_COST_PHYSICAL_ENTRY,
                     "basis": f"{main.name} costs no Life (PoB's LifeCost 0): nothing added"}]
    return [raw_mod("PhysicalMin", "BASE", added, main.name, tag=LIFE_COST_PHYSICAL_ENTRY, keywords=["Attack"]),
            raw_mod("PhysicalMax", "BASE", added, main.name, tag=LIFE_COST_PHYSICAL_ENTRY, keywords=["Attack"])], [{
        "label": label, "value": f"+{added:.0f}", "confidence": "MEDIUM", "entry": LIFE_COST_PHYSICAL_ENTRY,
        "basis": (f"1.0 (patch 1.0.0 line 220, Blood Price): {percent:g}% of {main.name}'s {life_cost:.0f} Life cost "
                  f"(PoB's) = {added:.0f} added Physical damage; PoB 0.5 has no such line (its exact 1.0 wording "
                  "UNVERIFIED)")}]
