"""(R10 MECHR67) Patch 1.0.1's two new Support gems, from its export (game 27643583) and its notes ("New Support: Toxic
Residue. New Support: Scattered Fragments."). PoB holds neither gem until its data is regenerated for 1.0.1, and nothing
here runs for a build without one.

TOXIC RESIDUE (an UNDERCOUNT: 0 before). GemEffects ToxicResidueSupport: "Supports Skills that create Poisonous gas clouds,
causing them to apply a Poison coating to Projectiles fired by you or your Allies that pass through the cloud. Coated
Projectiles Poison on Hit."; SupportToxicResiduePlayer: support_poison_gas_clouds_applies_residue_to_projectile, "with 15%
more Magnitude" (support_toxic_residue_poison_effect_+%_final 15), for skills of the type CreatesGasCloud.
- The play: lay the supported cloud on the boss and fire the main skill's projectiles into it. A projectile that reaches a
  boss standing in the cloud has passed through it.
- How often comes from the build: the cloud maker's own uses a second (the main skill's at its share of the fight; another
  skill's at the uses its costs and your time pay for) x the seconds each cloud lies (its duration, or less when its Limit
  replaces the oldest first: models.gas_cloud_life), at most always, x the share of a cloud's life the boss stays inside it
  (bosses.stay_share at the cloud's own radius; its growth as it lies not read, the lower reading). Several makers: the
  chance that at least one cloud stands.
- On that share the main skill's hits Poison for certain instead of at its own chance, so its Poison chance goes from p to
  p + (100% - p) x the share, and the Poisons of coated projectiles are 15% stronger.
- LOW: that the main skill's scored hit is the projectile's own (an explosion it sets off may not count as a coated
  projectile's Hit: UNVERIFIED). Not counted (UNDERCOUNTS, named): your other skills' projectiles and your Allies'
  (minions, Totems of another skill), and a cloud laid between you and the boss on purpose while he walks.

SCATTERED FRAGMENTS (an OVERCOUNT on a lone boss: the Fragments' normal throw counted before). GemEffects
ScatteredFragmentsSupport: "Supports Skills which create Fragments, causing those Fragments to be ejected with highly
variable angle and speed to spread over a wider area."; SupportScatteredFragmentsPlayer: skill_fragment_min / max_firing_
distance_override 1 / 90 (0.1-9 m, where the Fragments' own reach ends at 1.2-4 m), skill_fragments_use_normal_distribution.
KeywordPopups Fragment: "If multiple Fragments are fired at the same time, only one of them can damage a single enemy", so
spreading them wider can't add a hit on a lone boss; it lowers the chance that one lands near it. Read as even over the
distance, as the models' own headline (the "normal distribution" says how they bunch, not where: LOW). Escape Shot's are
made where you leapt from: there a longer throw can reach a boss the normal one can't, and the geometry says so. Read by:
Escape Shot, Fragments of the Past, Ice-Tipped Arrows, Freezing Trap, Haemocrystals, Gouge, Dismember. Not read, among others (their
Fragments keep the normal throw, an OVERCOUNT with this support): Freezing Salvo's broken groups, Shred, Shard of Winter,
Splintering Ice, From the Grave, Frozen Spite.

Second source for both: poe2db's Toxic_Residue and Scattered_Fragments (24 Dec, version 1.0.1), the same words, the 15%, the
30%, the 1 and the 90; it also lists the Skeletal Sniper's gas cloud as supportable (a minion's: not read, an UNDERCOUNT)."""

from __future__ import annotations

import math
from typing import Any

from builder import rules10
from builder.search import live_stats

TOXIC_RESIDUE = "Toxic Residue"
TOXIC_RESIDUE_SET = "SupportToxicResiduePlayer"
TOXIC_RESIDUE_MORE = 15.0  # support_toxic_residue_poison_effect_+%_final
TOXIC_RESIDUE_TAG = "ToxicResidue"  # (source "Assumption:ToxicResidue": bridge.poisonChanceLeftOut leaves it out)
TOXIC_RESIDUE_ENTRY = "model-mechr67-toxic-residue"
CLOUD_TYPE = "CreatesGasCloud"  # the game's skill type the support asks for
CLOUD_SETS = ("Poison Cloud", "Gas Cloud")  # the cloud's stat set (engine/data10_patch.lua keeps 0.5's name on some)
# {skill: (seconds one cloud lies, its radius in metres)} where PoB's row gives none: base_skill_effect_duration and
# active_skill_base_area_of_effect_radius of each skill's own sets (game 27643583, the same in 27491293)
GAS_CLOUDS = {"Gas Arrow": (4.0, 1.8), "Gas Grenade": (6.0, 1.8), "Poison Trap": (8.0, 1.6), "Pestilent Volley": (8.0, 0.6),
              "Release Toxins": (4.0, 1.6), "Decompose": (4.0, 1.6), "Acidic Concoction": (6.0, 1.5)}

SCATTERED = "Scattered Fragments"
SCATTERED_SET = "SupportScatteredFragmentsPlayer"
SCATTERED_LAND = (1.0, 90.0)  # skill_fragment_min / max_firing_distance_override, tenths of a metre


def _number(value: Any) -> float:
    from builder.search import models

    return models.number(value)


def holds(group: dict | None, support: str) -> bool:
    """The enabled group holds the enabled Support gem."""
    group = group or {}
    return group.get("enabled") is not False and any(
        g.get("name") == support and g.get("enabled", True) for g in group.get("gems") or [])


# --- Toxic Residue ---------------------------------------------------------------------------------------------------
def cloud_share(uses: float, seconds: float, limit: float, each: float = 1.0) -> float:
    """The share of the fight a cloud lies, from `uses` a second of a maker leaving `each` clouds of `seconds` s, at most
    `limit` at once (0: no Limit read)."""
    from builder.search import models

    if uses <= 0 or seconds <= 0:
        return 0.0
    each = max(each, 1.0)
    life = models.gas_cloud_life(uses * each, limit, seconds) if limit > 0 else seconds
    return min(1.0, uses * life)


def residue_mods(chance: float, scale: float, share: float, more: float, skill: str) -> tuple[list[dict], float]:
    """(mods, the main skill's new Poison chance in %) for `share` of its hits coated: its own Poison `chance` (%), what PoB
    multiplies an added chance by (`scale`) and the coated Poisons' `more` Magnitude (%)."""
    from builder.search import models

    share, chance = min(max(share, 0.0), 1.0), min(max(chance, 0.0), 100.0)
    if share <= 0:
        return [], chance
    total = chance + (100.0 - chance) * share
    mods = []
    if total > chance:
        mods.append(models.raw_mod("PoisonChance", "BASE", (total - chance) / max(scale, 1e-9), skill, tag=TOXIC_RESIDUE_TAG))
    if more:  # (a coated hit always Poisons: 100 x share of the `total` Poisons are its)
        mods.append(models.raw_mod("AilmentMagnitude", "MORE", more * 100.0 * share / total, skill, tag=TOXIC_RESIDUE_TAG,
                                   keywords=["Poison"]))
    return mods, total


def _cloud_makers(build: Any) -> list[tuple[dict, int, str]]:
    """[(group, active skill number, skill)] of each gas cloud skill a Toxic Residue supports."""
    out = []
    for group in build.groups():
        if not holds(group, TOXIC_RESIDUE):
            continue
        for position, skill in enumerate(group.get("skills") or [], start=1):
            name = str(skill.get("name") or "")
            if skill.get("disabled") or (CLOUD_TYPE not in _types(build, name) and name not in GAS_CLOUDS):
                continue
            out.append((group, position, name))
            break  # (one gas skill a group: its other rows are the same gem's)
    return out


def _types(build: Any, name: str) -> set[str]:
    ctx = getattr(build, "ctx", None)
    try:
        return set(ctx.skill_types(name) or ()) if ctx is not None else set()
    except Exception:  # noqa: BLE001 (a stand-in context in a unit test, or a skill PoB doesn't list)
        return set()


def toxic_residue(build: Any, main: Any, stats: dict, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Toxic Residue on a gas cloud skill beside, or on, a projectile main skill (the note above)."""
    if not rules10.on() or main is None or TOXIC_RESIDUE_ENTRY in forbidden:
        return [], []
    makers = _cloud_makers(build)
    if not makers:
        return [], []
    from builder.search import bosses, conditions, models

    label = f"{TOXIC_RESIDUE}: {main.name}'s projectiles coated by the gas cloud*"
    note = {"label": label, "value": 0, "confidence": "LOW", "entry": TOXIC_RESIDUE_ENTRY}
    main_index = (build.main_group() or {}).get("index")
    row = next(iter(build.call("useRates", indices=[main_index])["rates"] or []), None) or {}
    if not (row.get("projectile") or getattr(main, "projectile_attack", False)):
        return [], [{**note, "basis": (f"{main.name} fires no projectile, so there is nothing to coat: 0. Your other skills' "
                                       "and your Allies' projectiles aren't counted (an UNDERCOUNT)"),
                     "play": f"{TOXIC_RESIDUE} needs a main skill that fires projectiles through the cloud"}]
    choices = models.press_choices(build)
    none, parts = 1.0, []
    for group, position, name in makers:
        own = group["index"] == main_index
        rate = next(iter(build.call("useRates", indices=[group["index"]], actives=[position])["rates"] or []), None) or {}
        uses = (_number(models.at_main_share(stats, per_use=False).get("Speed")) if own and name == main.name else
                conditions.skill_use_rate(rate, choices)[0])  # (at the share of them the time and the pools pay)
        sets = build.call("setRates", index=group["index"], active=position).get("sets") or []
        cloud = next((s for s in sets if s.get("label") in CLOUD_SETS), {})
        lies = rate
        if cloud.get("index"):
            lies = next(iter(build.call("useRates", indices=[group["index"]], actives=[position],
                                        statSets=[cloud["index"]])["rates"] or []), None) or {}
        base_seconds, base_radius = GAS_CLOUDS.get(name, (0.0, models.CLOUD_STAY_RADIUS))
        seconds = _number(lies.get("duration")) or base_seconds
        radius = _number(cloud.get("AreaOfEffectRadius")) / 10 or base_radius
        limit = _number(lies.get("instanceLimit"))
        up = cloud_share(uses, seconds, limit, models.instances_per_press({**rate, "name": name})[0])
        stay, stay_how = bosses.stay_share(stats, radius, min(seconds, 1.0 / uses) if uses > 0 else seconds)
        none *= 1.0 - up * stay
        parts.append(f"{name}'s clouds lie {up:.0%} of the fight ({uses:.2f} uses a second x {seconds:g} s"
                     + (f", at most {limit:g} at once" if limit > 0 else "") + f") and the boss is inside {stay_how}")
    share = 1.0 - none
    more = live_stats.value(TOXIC_RESIDUE_SET, "support_toxic_residue_poison_effect_+%_final", TOXIC_RESIDUE_MORE)
    left = build.call("poisonChanceLeftOut", leaveOut=f"Assumption:{TOXIC_RESIDUE_TAG}") or {}
    chance = _number(left.get("chance"))
    mods, total = residue_mods(chance, _number(left.get("scale")) or 1.0, share, more, main.name)
    makers_said = " and ".join(sorted({name for _, _, name in makers}))
    return mods, [{**note, "value": f"{share:.0%} of its hits",
                   "basis": (f"{'; '.join(parts)}: {share:.0%} of {main.name}'s projectiles reach the boss through a cloud and "
                             f"Poison for certain, with {more:g}% more Magnitude. Its Poison chance goes from {chance:.0f}% to "
                             f"{total:.0f}%. LOW: its scored hit taken as the projectile's own. Not counted (UNDERCOUNTS): "
                             "your other skills' and your Allies' projectiles, and the cloud's growth"),
                   "play": (f"Lay {makers_said} on the boss and fire {main.name} into the cloud. Without it {main.name} "
                            f"Poisons with {chance:.0f}% of its hits, with it {total:.0f}%")}]


# --- Scattered Fragments ---------------------------------------------------------------------------------------------
def scattered_land(group: dict | None) -> tuple[float, float] | None:
    """The metres a Fragment lands from where it is made with Scattered Fragments in its maker's group, None without."""
    if not rules10.on() or not holds(group, SCATTERED):
        return None
    lo, hi = (live_stats.value(SCATTERED_SET, f"skill_fragment_{end}_firing_distance_override", typed) / 10
              for end, typed in zip(("min", "max"), SCATTERED_LAND))
    return lo, hi


def land_share(radius: float, land: tuple[float, float], by_area: bool = False) -> float:
    """The share of Fragments made at the boss that land within `radius` metres of its centre: thrown `land` metres, even
    over the distance (or, `by_area`, over the area)."""
    lo, hi = land
    if radius <= lo or hi <= lo:
        return 0.0
    r = min(radius, hi)
    return (r * r - lo * lo) / (hi * hi - lo * lo) if by_area else (r - lo) / (hi - lo)


def scattered_scale(group: dict | None, fragments: float, radius: float, land: tuple[float, float],
                    by_area: bool = False) -> float:
    """What Scattered Fragments in the maker's group leaves of a Fragment model's reach: the chance that at least one of
    `fragments` thrown together lands within `radius` metres of the boss at the support's throw, over the one at the
    Fragments' own throw `land`; 1.0 without the support."""
    wide = scattered_land(group)
    if wide is None:
        return 1.0

    def group_reach(throw: tuple[float, float], area: bool) -> float:
        return 1.0 - (1.0 - land_share(radius, throw, area)) ** max(fragments, 1.0)

    normal = group_reach(land, by_area)
    return min(1.0, group_reach(wide, False) / normal) if normal > 0 else 1.0


def made_at_the_boss(build: Any, group: dict | None, row: dict | None, fragments: float, land: tuple[float, float],
                     radius: float) -> tuple[float, str]:
    """(scattered_scale, its words) for a model whose Fragments are made on the boss it hit: their explosion's radius from
    PoB's `row` (else `radius` m) + the boss's own; (1.0, "") without the support."""
    if scattered_land(group) is None:
        return 1.0, ""
    from builder.search import bosses

    boss = {"_boss": getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT}
    reach = (_number((row or {}).get("areaRadius")) / 10 or radius) + bosses.hit_radius(boss)[0]
    scale = scattered_scale(group, fragments, reach, land)
    return scale, scattered_note(group, scale)


def scattered_note(group: dict | None, scale: float) -> str:
    """The words a Fragment model adds to its basis; "" without the support."""
    land = scattered_land(group)
    if land is None or math.isclose(scale, 1.0):
        return ""
    return (f"; {SCATTERED} throws them {land[0]:g}-{land[1]:g} m instead: x{scale:.2f} of that chance (only one Fragment of a "
            "throw can hit the boss, so a wider spread adds none; LOW)")
