"""PARSE3 (16 Dec 2026): 1.0 item lines PoB 0.5's parser can't read and no ledger stand-in can carry (a ranged unique
line has no `mod:` form: ledger RAW_MOD takes one number), read by small models from the build's rolled lines
(bridge.sourceLines gives each unique line at its roll). Hooked in Assumptions.models beside PARSE2's blocks."""

from __future__ import annotations

import math
import re

from builder.search.models import raw_mod

# "N% of Evasion Rating also grants Chaos Damage reduction": 1.0 stat chaos_damage_reduction_%_from_evasion_rating
# (Stats 28080), on UniquePercentEvasionRatingAppliesToChaosDamage1 (40-50; Duskblight) (checked: every stat id holding
# "from_evasion" in game 27340507's Mods (Stat1-6), PassiveSkills, SoulCoreStats, GrantedEffectStatSets(PerLevel): this
# mod is the Chaos stat's one carrier; the 1.0 overlay's texts "also grants Chaos" the same; poe2db not checked). PoB 0.5 parses only the Elemental form, "N% of Evasion Rating also grants
# Elemental Damage reduction" (ModParser 3260: EvasionAppliesTo<Fire|Cold|Lightning>DamageTaken BASE N); CalcDefence
# 2565 reads EvasionAppliesTo<type>DamageTaken for every type of its dmgTypeList, Chaos included, adding N% of Evasion to
# the Armour that type's hits meet. So the Chaos line is EvasionAppliesToChaosDamageTaken BASE N, the same reading PoB
# gives the Elemental line (HIGH as a mapping; how the game combines it with Armour is PoB's, not re-checked here).
EVASION_CHAOS = re.compile(r"^(\d+(?:\.\d+)?)% of Evasion Rating also grants Chaos Damage reduction$", re.I)


def evasion_chaos_model(texts: list[str]) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for EVASION_CHAOS's lines (summed)."""
    total = sum(float(m.group(1)) for t in texts if (m := EVASION_CHAOS.match(t.strip())))
    if total <= 0:
        return [], []
    return [raw_mod("EvasionAppliesToChaosDamageTaken", "BASE", total, tag="EvasionChaos")], [{
        "label": f"{total:g}% of Evasion Rating also grants Chaos Damage reduction*",
        "value": f"{total:g}% of Evasion as Armour against Chaos hits",
        "confidence": "HIGH",
        "basis": ("given to PoB as EvasionAppliesToChaosDamageTaken, the reading PoB gives the Elemental form of the "
                  "line (its Chaos hits then meet Armour plus this share of Evasion); PoB doesn't read the Chaos line "
                  "(0 before)"),
        "play": f"without it Chaos hits meet no Evasion; with it {total:g}% of your Evasion counts as Armour against them"}]


# "Hits have N% chance to refresh Bleeding Duration": 1.0 stat local_refresh_bleeding_duration_on_hit_%_chance (Stats
# 27820, a weapon-LOCAL stat: hits with that weapon), the implicit of SwordImplcitRefreshBleedOnHitChance1 / 2 (10-15)
# (checked: every stat id holding "refresh_bleeding" in game 27340507's Mods Stat1-6, PassiveSkills, SoulCoreStats,
# GrantedEffectStatSets(PerLevel): these two mods only; the global / main_hand_ / off_hand_ / virtual_ forms have no
# carrier; poe2db not checked). PoB reads nothing of it (ModParser has no "refresh bleeding" form: checked by grep).
# PoB holds one Bleed at a time (maxStacks 1, CalcOffence 5228) and counts it by applications x Duration (ailmentStacks,
# 5257-5261): the uptime below one, and past it the "strongest one applies" roll average (5306-5308). A refresh resets
# the Bleeds already on the target to their full Duration D, so a Bleed lives on while refreshing hits come less than D
# apart: with refreshing hits at rate L (this weapon's hits a second x the chance, taken as random), its expected life is
# (e^(L D) - 1) / L (a renewal: the first gap over D ends it), at most the fight's length (flasks.fight_length). Counted as
# that factor on the main skill's Bleed Duration (EnemyBleedDuration MORE), which PoB's uptime and roll average then read.
# The rate is the build's own: the main Attack's hits a second (PoB's HitSpeed or Speed x HitChance), with the weapon's
# share of them (one weapon: all; two weapons alternating: half each; a skill hitting with both each use: all). MEDIUM:
# random refreshes; Bleeds from other skills not counted (the lower reading); RE-CHECK at 1.0 whether a refresh also
# re-applies the Bleed's damage (taken as the duration only, as the line says).
BLEED_REFRESH = re.compile(r"^Hits have (\d+(?:\.\d+)?)% chance to refresh Bleeding Duration$", re.I)
BLEED_REFRESH_TAG = "BleedRefresh"
BLEED_REFRESH_FIELDS = ["HitSpeed", "Speed", "HitChance", "BleedDuration", "BleedDPS", "DualWieldDoubleHits"]
WEAPON_SLOTS = ("Weapon 1", "Weapon 2")


def bleed_life_factor(rate: float, duration: float, fight: float) -> float:
    """A Bleed's expected life over its Duration with refreshing hits at `rate` a second: (e^(rate D) - 1) / (rate D),
    capped at the fight's length / D (and at least 1)."""
    if rate <= 0 or duration <= 0:
        return 1.0
    x = rate * duration
    cap = max(fight / duration, 1.0) if fight > 0 else float("inf")
    if x > 50:  # (e^50: far past any fight's length)
        return cap if cap != float("inf") else math.exp(50) / x
    return max(1.0, min((math.expm1(x)) / x, cap))


def bleed_refresh_model(lines: list[tuple[str, str]], weapons: set[str], read: dict, main_name: str | None,
                        attack: bool, fight: float, fight_how: str = "") -> tuple[list[dict], list[dict]]:
    """(mods, notes) for BLEED_REFRESH. `lines`: (source, text) of the build's lines (bridge.sourceLines' "item:<slot>");
    `weapons`: the weapon slots holding a weapon (not a shield, focus or quiver); `read`: PoB's BLEED_REFRESH_FIELDS for
    the main skill WITHOUT this model's mod; `attack`: the main is an Attack; `fight`: the fight's seconds."""
    chances = {}
    for source, text in lines:
        if (m := BLEED_REFRESH.match(text.strip())) and source.startswith("item:") and source[5:] in WEAPON_SLOTS:
            chances[source[5:]] = chances.get(source[5:], 0.0) + float(m.group(1)) / 100
    if not chances:
        return [], []
    label = f"{max(chances.values()):.0%} chance to refresh Bleeding Duration on Hit*"

    def zero(why: str) -> tuple[list[dict], list[dict]]:
        return [], [{"label": label, "value": "+0", "confidence": "MEDIUM", "basis": why,
                     "play": "the line needs an Attack with this weapon that inflicts Bleeding"}]

    if main_name is None or not attack:
        return zero("the main skill isn't an Attack, so it makes no hits with the weapon: 0")
    duration, bleed = float(read.get("BleedDuration") or 0), float(read.get("BleedDPS") or 0)
    if duration <= 0 or bleed <= 0:
        return zero(f"{main_name} inflicts no Bleeding (PoB's BleedDPS 0): nothing to refresh")
    hits = float(read.get("HitSpeed") or read.get("Speed") or 0) * float(read.get("HitChance") or 0) / 100
    both = read.get("DualWieldDoubleHits") is True
    held = [s for s in WEAPON_SLOTS if s in weapons]
    rate = sum(hits * (1.0 if (len(held) < 2 or both) else 0.5) * c for s, c in chances.items() if s in held)
    factor = bleed_life_factor(rate, duration, fight)
    if factor <= 1.0:
        return zero(f"no refreshing hit with the weapon ({rate:.3f} a second): 0")
    capped = fight > 0 and abs(factor - fight / duration) < 1e-9
    return [raw_mod("EnemyBleedDuration", "MORE", round(100 * (factor - 1), 2), main_name, tag=BLEED_REFRESH_TAG)], [{
        "label": label, "value": f"x{factor:.2f} Bleed life", "confidence": "MEDIUM",
        "basis": (f"{main_name}: {hits:.2f} hits a second" + (", the weapon's half of two alternating" if
                  len(held) == 2 and not both and len(chances) < 2 else "") + f", {rate:.3f} refreshing hits a second; a "
                  f"{duration:.1f} s Bleed lives (e^(L D) - 1) / L = {factor * duration:.1f} s on average"
                  + (f" (capped at the fight, {fight:.0f} s: {fight_how})" if capped else "")
                  + ", given to PoB as Bleed Duration, so its uptime and the strongest-Bleed average read it (refreshes "
                    "taken as random; Bleeds of other skills not counted); PoB doesn't read the line (0 before)"),
        "play": f"without it a Bleed lasts {duration:.1f} s; with it about {factor * duration:.1f} s while you keep hitting"}]
