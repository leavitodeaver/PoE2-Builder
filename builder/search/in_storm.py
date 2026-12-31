"""(FIX3; MISSING_LIST U370, an UNDERCOUNT) You in your own Storms, and the boss in them.

Two suffixes of a ring (Mods ConquerorsMarakethRingSkillSpeedInStorm1 and ...RingEnemyStormElementalResistance1, game 27643583) counted
nothing: "(10-12)% increased Skill Speed while in Storm Skills you use yourself" and "Enemies in your Storms have -(15-25)% to all
Elemental Resistances". Path of Building's parser knows neither. (checked: every Mods, PassiveSkills, GrantedEffectStatSets, quality,
SoulCore and Timeless row that holds their two stats: these two mods alone; nothing in PoB's Modules, engine/bridge.lua or builder/search
read either.) Each is now a `share:` line of the ledger (ledger/entries/pob-gaps-fix3.yaml), counted at the share worked out here.

WHICH SKILLS. A Storm Skill is one with the game's type Storm (KeywordPopups Storm: "long-duration weather-based Skills"). Those of a
player are in STORMS; the Storms of Minions aren't yours. "You use yourself" leaves out what is Triggered or cast by a Totem.
HOW MUCH. Up: its uses a second x its Duration, 1 at most. Then where it stands:
- "aimed" (Firestorm, Icestorm, Thunderstorm, Tornado): cast on the boss, it stays there, so the boss is in it for its own stay
  (models.linger_stay, the one rule for a placed area), and you for the same time if you stand no further from the boss than its radius
  (the rule of conditions._on_own_ground, THE USER 11 Nov 2026). From further away: 0, with a row for one cast between you and him.
- "landing" (Batwing Brume): it stands where you reappear, so you are in it from any range, and the boss if its edge reaches him.
- "around" (Mana Tempest): round you while your Mana lasts (models.mana_tempest_uptime without what lingers after it).
- "chases" (Storm Caster): it goes to the boss; Triggered, so for the boss's line alone.
- under Advancing Storm or Morgana's Tempest an aimed one starts at your feet and goes to the boss: you are in it for the first
  radius / speed seconds of it, the boss from when its edge reaches him.
Several are taken as independent. MEDIUM-LOW: the boss's moves are LOW, and that you go back into the Storm after a dodge is assumed.

Not counted, named: Stormhunt's Stormshroud for "you use yourself" (Triggered; its own buff is missing3.storm_buff) counts for the boss
alone; Chayula's Will, Hailstorm and Mana Battery (Triggered, no rate here) count 0; a Fire-Infused Firestorm's wider area.
POE2_OWN_STORM=0: as before.
"""

from __future__ import annotations

import os
from typing import Any, NamedTuple

ON = os.environ.get("POE2_OWN_STORM", "1") != "0"


class Storm(NamedTuple):
    place: str  # "aimed" | "landing" | "around" | "chases"
    key: str  # (setRates' field that holds the Storm's own radius)
    radius: float  # m, the game's own (GrantedEffectStatSets, 27643583)
    seconds: float
    limit: int


STORMS = {
    "Firestorm": Storm("aimed", "AreaOfEffectRadiusSecondary", 3.0, 6.0, 1),
    "Icestorm": Storm("aimed", "AreaOfEffectRadiusSecondary", 2.6, 6.0, 3),
    "Thunderstorm": Storm("aimed", "AreaOfEffectRadius", 2.3, 12.0, 1),
    "Tornado": Storm("aimed", "AreaOfEffectRadius", 3.0, 8.0, 1),
    "Batwing Brume": Storm("landing", "AreaOfEffectRadius", 2.2, 12.0, 2),
    "Mana Tempest": Storm("around", "AreaOfEffectRadius", 2.6, 0.0, 1),
    "Storm Caster": Storm("chases", "AreaOfEffectRadius", 2.5, 6.0, 0),
}
# (support gem -> metres a second: support_storm_base_movement_speed 25, Morgana's 60 % more; storm_travel_model's note)
WALKING = {"Advancing Storm": 2.5, "Morgana's Tempest": 4.0}
YOU, BOSS = "you", "boss"
LINES = {YOU: r"in Storm Skills you use yourself$|^OwnStorm$", BOSS: r"^(?:Enemies|Targets) in your Storms have |^BossInOwnStorm$"}


def number(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else 0.0


def shares(place: str, up: float, stay: float, radius: float, metres: float, boss_radius: float, life: float = 0.0,
           walks: float = 0.0) -> tuple[float, float]:
    """(the share of the fight you are in one Storm skill's Storms, the boss's): `up` of the fight one stands, the boss `stay` of its
    `life` s in the place it was put, you `metres` from him, `walks` m a second under Advancing Storm."""
    up, stay = min(max(up, 0.0), 1.0), min(max(stay, 0.0), 1.0)
    touches = metres <= radius + boss_radius  # (areas hit edge to edge)
    if place == "around":
        return up, up if touches else 0.0
    if place == "landing":
        return up * stay, up * stay if touches else 0.0
    if place == "chases":
        return 0.0, up
    if walks > 0 and life > 0 and metres > radius:
        late = max(metres - radius - boss_radius, 0.0) / walks
        return up * min(radius / walks / life, 1.0), up * stay * max(life - late, 0.0) / life
    return up * stay if metres <= radius else 0.0, up * stay


def joined(parts: list[float]) -> float:
    """At least one of several independent ones."""
    none = 1.0
    for p in parts:
        none *= 1 - min(max(p, 0.0), 1.0)
    return 1 - none


def read(assumptions, rows: list[dict], main_name: str | None, exact: bool) -> dict[str, tuple[float, str]]:
    """{"you": (share of the fight, how), "boss": ...} of the build. `rows` the bridge's activeSkills; `exact` asks PoB for each
    Storm's radius (a calculation per part), else the game's own is taken (no such line is worn: a what-if's share)."""
    from builder.search import bosses, models
    from builder.search.assumptions import main_use_cut
    from builder.search.conditions import MELEE_DISTANCE, RANGED_DISTANCE

    build = assumptions.build
    found = [models.Skill.of(r) for r in rows if not r.get("disabled")]
    mine = [s for s in found if s.name in STORMS and s.group is not None]
    empty = {YOU: (0.0, "no Storm Skill of your own"), BOSS: (0.0, "no Storm Skill of your own")}
    if not ON or not mine:
        return empty
    main_group = build.main_group() or {}
    main = next((s for s in found if s.name == main_name and s.group == main_group.get("index")), None)
    boss = {"_boss": getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT,
            bosses.HELD_INPUT: getattr(build, "boss_held", None)}
    boss_radius = bosses.hit_radius(boss)[0]
    units = number(build.call("getConfig")["input"].get("enemyDistance"))
    metres = units / 10 if units > 0 else MELEE_DISTANCE if main is not None and main.melee else RANGED_DISTANCE
    groups = {g["index"]: g for g in build.groups()}
    presses, choices = getattr(build, "linger_presses", None) or {}, models.press_choices(build)
    you, him, parts, seen = [], [], [], set()
    for s in mine:
        spec, group = STORMS[s.name], groups.get(s.group) or {}
        if s.name in seen or not group.get("enabled", True) or (s.name == "Storm Caster" and not s.spell):
            continue
        seen.add(s.name)
        spot = next((n for n, x in enumerate(group.get("skills") or [], 1) if x["name"] == s.name), 1)
        row = next(iter(build.call("useRates", indices=[s.group], actives=[spot])["rates"]), {})
        sets = build.call("setRates", index=s.group, active=spot).get("sets") or [] if exact else []
        radius = max((number(x.get(spec.key)) for x in sets), default=0.0) / 10 or spec.radius
        life = number(row.get("duration")) or spec.seconds
        limit = max(spec.limit, number(row.get("instanceLimit")))
        own = not (s.triggered or s.by_totem or models.cast_by_totem(found, s) or spec.place == "chases")
        stay, walks, stay_how = 1.0, 0.0, ""
        if spec.place == "around":
            up, up_how, _ = models.mana_tempest_uptime(s, build.call("stats", fields=["Mana", "ManaRegenRecovery", "ManaPerSecondCost",
                                                                                   "LifePerSecondCost"]), inside=True)
        elif spec.place == "chases":
            up = min(1.0, life * max(number(s.cooldown_recovery), 1.0) / models.STORM_CASTER_INTERVAL)
            up_how = f"one every {models.STORM_CASTER_INTERVAL:g} s for {life:.1f} s"
        else:
            if main is not None and main.name == s.name and main.group == s.group:
                uses = number(row.get("speed")) * main_use_cut(build, s.name, s.group)
            elif s.name in presses:
                uses = number(presses[s.name])
            elif s.triggered or s.by_totem:
                uses = number(row.get("speed"))  # (PoB's own rate of it: LOW)
            else:
                uses = models.granted_use_rate(row, choices)[0]
            up, up_how = min(1.0, uses * life), f"{uses:.2f} uses a second x {life:.1f} s"
            stay, _, stay_how = models.linger_stay(boss, radius, life, uses, limit)
            life = min(life, limit / uses) if uses > 0 and limit else life
            walks = max((WALKING.get(g.get("name"), 0.0) for g in group.get("gems") or [] if g.get("enabled", True)), default=0.0)
        a, b = shares(spec.place, up, stay, radius, metres, boss_radius, life, walks if spec.place == "aimed" else 0.0)
        a = a if own else 0.0
        you.append(a)
        him.append(b)
        far = ""
        if own and spec.place == "aimed" and a <= 0 < up:
            between = metres <= 2 * radius + boss_radius
            far = (f"; you stand {metres:g} m from the boss, outside its {radius:.1f} m" +
                   (f" (cast between you and him it would hold you both, {up * stay:.0%}, and fewer of its bolts would hit)" if between else ""))
        parts.append((s.name, a, b, f"{s.name}: up {up:.0%} ({up_how})" + (f", the boss still in it {stay:.0%}" if stay_how else "")
                      + ("" if own else "; Triggered or a Totem's, so not one you use yourself") + far))
    how = "; ".join(p[3] for p in parts)
    return {YOU: (joined(you), how), BOSS: (joined(him), how)}


def note(kind: str, share: float, how: str) -> dict:
    label, play = {
        YOU: ("In your own Storm*", "Cast the Storm where you stand beside the boss and fight from inside it: outside it the line adds "
                                    "nothing, in it all the time it adds its full value"),
        BOSS: ("The boss in your own Storm*", "Keep the boss inside your Storm: cast it again when he walks out"),
    }[kind]
    return {"label": label, "value": f"{share:.0%} of the fight", "basis": how, "play": play,
            "confidence": "MEDIUM-LOW (the boss's moves LOW; you go back into it after a dodge: assumed)"}
