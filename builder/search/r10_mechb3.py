"""New 1.0 mechanics of MECH-B3's queue (R10 MECHBC1; PLAN_R10 rule 4: new 1.0 mechanics in a module of one's own).

Each function models a 1.0.0 patch-note line (scratch/manager/research/patchnotes/1.0.0.md, cited by line) from its
words and the game data; every one is on only under the 1.0 rules (builder.rules10.on()).
"""
from __future__ import annotations

from builder import rules10
from builder.search.models import Skill, number, raw_mod

# Phasing (1.0.0 line 1311; PATCH1 row 1311, an OVERCOUNT): "Projectile Acceleration II: Has been renamed to Phasing. It
# no longer grants Supported Skills have 40% more Projectile Speed, or Projectiles from Supported Skills have 40% chance
# to Pierce an Enemy. It instead now grants Supported Skills have 40% increased Projectile Speed, and Projectiles from
# Supported Skills cannot collide with enemies within 6 metres." The speed and pierce numbers are the gem's data (the
# 11 Dec export replaces them: WAITS-1.0-DATA). The no-collision rule is a new mechanic no data reader holds: a
# projectile flies through anything within 6 m of where it was fired (you), so it can hit the boss only where part of
# the boss lies beyond 6 m: the boss's centre d m from you, its hit radius r: d + r > 6 (LOW reading: "within 6 metres"
# taken from the projectile's origin, you, and a projectile still overlapping the boss past 6 m taken to collide). d is
# the fight distance the build is calculated at (PoB's enemyDistance, else the main skill's natural distance), so at the
# tool's natural 5 m ranged distance a Phasing main skill hits only bosses with r > 1 m; standing back (d > 6 - r) is the
# play, which the distance rule (conditions._boss_distance, MECH-A's) doesn't choose yet: routed, the note's row.
# Not counted: Phasing on a side / triggered skill (named), returning projectiles' second pass (their return starts far
# away: it may collide; LOW, not counted either way).
PHASING_NAMES = ("Phasing", "Projectile Acceleration II")  # (the 1.0 name; the 0.5 gem it replaces, under 1.0 rules)
PHASING_METRES = 6.0
PHASING_ENTRY = "model-r10-mechbc1-phasing-no-collision"


def phasing_model(main: Skill | None, main_types: set[str], group_gems: list[dict], metres: float, where: str,
                  radius: float) -> tuple[list[dict], list[dict]]:
    """(R10, 1.0.0 line 1311) Phasing's 'cannot collide with enemies within 6 metres' on the main skill's projectiles
    (see above): a -100% DPS more when the boss lies wholly within 6 m (d + r <= 6), else nothing; a note either way
    when the main skill is supported by it. `metres`: the boss's centre from you (`where`: how it was set); `radius`:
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
                               "(LOW: a projectile overlapping the boss past 6 m taken to collide)")}]
    mods = [raw_mod("DPS", "MORE", -100.0, main.name, tag=PHASING_ENTRY)]
    return mods, [{"label": label, "value": "x0", "confidence": "LOW", "entry": PHASING_ENTRY,
                   "basis": (f"1.0 (patch 1.0.0): Phasing's projectiles cannot collide with enemies within "
                             f"{PHASING_METRES:g} m, and the boss stands {metres:g} m away ({where}) with a {radius:g} m "
                             f"hit radius, wholly inside it: the projectiles pass through it, x0. Row: standing over "
                             f"{back:.1f} m from the boss's centre they hit (the fight distance isn't chosen for it yet)"),
                   "play": (f"Phasing: stand more than {back:.1f} m from the boss's centre, or its projectiles fly "
                            f"through the boss. At {metres:g} m: x0; beyond {back:.1f} m: x1.")}]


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
    if not rules10.on() or main is None:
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


# 1.0 base cast times over PoB 0.5 data's (1.0.0 line 524, His Foul Emergence; models.CAST_TIME_10, read in Skill.of):
# PoB's use rate is 1 / (baseTime / speed + TotalCastTime) (CalcOffence 2886 / 2980, baseTime = skillData.castTimeOverride
# or the gem's castTime), so the skill gets castTimeOverride = the 1.0 base and TotalCastTime BASE minus the 0.5 +s.
CAST_TIME_10_ENTRY = "model-r10-mechbc1-cast-time-10"


def cast_time_10_mods(skills: list[Skill]) -> tuple[list[dict], list[dict]]:
    """(R10) PoB mods and a note for each skill whose 0.5 data's cast time Skill.of replaced (cast_time_10_from)."""
    mods: list[dict] = []
    notes: list[dict] = []
    for name in sorted({s.name for s in skills if s.cast_time_10_from is not None}):
        skill = next(s for s in skills if s.name == name)
        old, added = skill.cast_time_10_from
        mods += [{"kind": "SkillData", "skill": name, "key": "castTimeOverride", "value": skill.cast_time},
                 raw_mod("TotalCastTime", "BASE", -added, name, tag=CAST_TIME_10_ENTRY)]
        notes.append({"label": f"{name}: {skill.cast_time:g} s base cast time (1.0)", "value": f"{skill.cast_time:g} s",
                      "confidence": "HIGH", "entry": CAST_TIME_10_ENTRY,
                      "basis": (f"1.0 (patch 1.0.0): {name} has a {skill.cast_time:g} s base cast time and no longer "
                                f"+{added:g} s to Total Cast Time (PoB's 0.5 data: {old:g} s + {added:g} s); its use rate "
                                f"and Energy cost read the 1.0 time")})
    return mods, notes
