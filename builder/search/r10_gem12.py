"""1.0 gem models of the GEM lane's GEM12 (R10; PLAN_R10 rule 4: new 1.0 mechanics in a module of one's own).

Each is on only under the 1.0 rules (builder.rules10.on()).
"""
from __future__ import annotations

from builder import rules10
from builder.search.models import number, raw_mod, with_per_use

# Planned Fuse (1.0 support, the overlay game-27404403 sup_str.lua SupportPlannedFusePlayer, gemFamily LongFuse; an
# OVERCOUNT before: real PoB POE2T29412, Flash Grenade x1.75 with it and NO Detonator in the build). Its text: "causing
# the grenades to be Detonatable and deal more damage when exploding, but preventing them from exploding in any other
# way and Limiting the amount of active grenades"; its stats base_grenade_limit 4, support_long_fuse_detonation_damage_+%
# _final 40 (the 0.5 Long Fuse ledger entry already counts that line on the Detonation sets) and
# grenade_only_detonate_from_detonators (PoB reads it nowhere: checked, the overlay's and vendor PoB's SkillStatMap.lua /
# Modules, our builder / engine). So a supported grenade never bursts on its fuse: only a Detonator sets it off
# (KeywordPopups Detonator: "Detonator Skills can cause flammable gas, Oil, explosives, and similar effects to explode on
# contact"), and past the Limit "the oldest effect will disappear" (KeywordPopups Limit), unexploded.
# The model, from the build's own rates (CLAUDE.md: no flat rate): d = the build's Detonations a second outside the main
# group (Assumptions.detonator_rate: each group's use rate, the press model's choice for a button with no cooldown, else
# 0), u = the main skill's throws a second (PoB's Speed at its share of the fight): each Detonation sets off the grenades
# out, at most the Limit L, so the share of throws that burst is min(1, L d / u) (even spacing: the upper reading; uneven
# presses lose more past the Limit). Which Detonators: every Detonator-typed skill of the build (the grenades are
# "Detonatable") plus the three whose own text sets grenades off (models.GRENADE_DETONATORS: Explosive / Incendiary Shot,
# Black Powder Blitz); whether a Detonator that doesn't explode (Detonate: "Trigger all of your placed Traps") sets them
# off is UNVERIFIED (MEDIUM-LOW), so a row gives the three named ones alone. No Detonator: 0, with a note. The burst then
# waits for the next Detonation, not the fuse (planned_fuse_wait, for the fuse model's boss-still-there share).
PLANNED_FUSE = "Planned Fuse"
PLANNED_FUSE_LIMIT_STAT = "base_grenade_limit"
PLANNED_FUSE_LIMIT_10 = 4.0  # (the overlay game-27404403's value; read from the build's own support stats first)
PLANNED_FUSE_ENTRY = "model-gem12-planned-fuse"


def planned_fuse_in(group: dict | None) -> bool:
    """Is Planned Fuse an enabled gem of this group (1.0 rules only)?"""
    return bool(rules10.on() and group and any(
        n.get("name") == PLANNED_FUSE and n.get("enabled", True) for n in group.get("gems") or []))


def planned_fuse_detonators(groups: list[dict], gems: dict, main_index, detonator_type: str,
                            named: tuple[str, ...]) -> tuple[set[str], set[str]]:
    """(every name that sets a Planned Fuse grenade off, the Detonator-typed ones among them) in the enabled groups
    other than the main one: the Detonator-typed skills plus the `named` ones (models.GRENADE_DETONATORS)."""
    typed = {x["name"] for g in groups if g.get("enabled", True) and g.get("index") != main_index
             for x in g.get("gems") or [] if x.get("enabled", True)
             and detonator_type in ((gems.get(x["name"]) or {}).get("skillTypes") or ())}
    return typed | set(named), typed


def planned_fuse_share(uses: float, detonations: float, limit: float) -> float:
    """The share of throws that burst: min(1, L d / u) (above); 0 with no Detonation, 1 with no throw read."""
    if detonations <= 0:
        return 0.0
    if uses <= 0:
        return 1.0
    return min(1.0, max(limit, 1.0) * detonations / uses)


def planned_fuse_wait(fuse: float, detonations: float) -> float:
    """The fuse the boss-still-there share reads under Planned Fuse: the wait for the next Detonation (at least 1 / d,
    which grenade_fuse_share reads as the uniform wait), not the fuse's end."""
    return max(number(fuse), 1.0 / detonations) if detonations > 0 else number(fuse)


def planned_fuse_10(main, uses: float, detonations: float, det_how: str, named_only: tuple[float, str],
                    limit: float, forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for a grenade main skill supported by Planned Fuse (above): its DPS x the share of throws a Detonator
    sets off. `named_only`: (Detonations a second, how) from the three grenade-naming skills alone (the row)."""
    if main is None or PLANNED_FUSE_ENTRY in forbidden:
        return [], []
    share = planned_fuse_share(uses, detonations, limit)
    low = planned_fuse_share(uses, named_only[0], limit)
    label = f"{main.name}: Planned Fuse grenades burst only when a Detonator sets them off*"
    basis = (f"Planned Fuse (1.0): its grenades explode only from Detonators and at most {limit:g} are out (the oldest "
             f"disappears past the Limit). {uses:.3f} throws/s; {det_how or 'no Detonator in the build'}: "
             f"{detonations:.3f} Detonations/s, so min(1, {limit:g} x {detonations:.3f} / {uses:.3f}) = {share:.0%} of "
             f"throws burst (even spacing: the upper reading). Row: only Explosive / Incendiary Shot and Black Powder "
             f"Blitz (whose text names grenades) set them off: {low:.0%} ({named_only[1]})")
    play = (f"Planned Fuse: set your {main.name} grenades off with a Detonator skill (Explosive / Incendiary Shot, Black "
            f"Powder Blitz or another Detonator), at least one Detonation per {limit:g} throws: without one they never "
            f"explode (x0)")
    if share >= 1.0 - 1e-9:
        return [], [{"label": label, "value": "x1", "confidence": "MEDIUM-LOW", "entry": PLANNED_FUSE_ENTRY,
                     "basis": basis, "play": play}]
    return [with_per_use(raw_mod("DPS", "MORE", 100 * (share - 1), main.name, tag=PLANNED_FUSE_ENTRY), share)], [{
        "label": label, "value": f"x{share:.3f}", "entry": PLANNED_FUSE_ENTRY,
        "confidence": "MEDIUM-LOW (the rule HIGH, the 1.0 data and text; which Detonators set them off UNVERIFIED)",
        "basis": basis, "play": play}]


def planned_fuse_for(assumptions, main, group: dict, stats: dict, named: tuple[str, ...], detonator_type: str,
                     forbidden=frozenset()) -> tuple[list[dict], list[dict], float, str]:
    """(mods, notes, Detonations a second, how) of planned_fuse_10 for the main group (Planned Fuse in it, 1.0), read
    from the build through `assumptions` (Assumptions: its detonator_rate and build); ([], [], 0, "") otherwise."""
    if main is None or not planned_fuse_in(group):
        return [], [], 0.0, ""
    from builder.search.conditions import all_gems

    build = assumptions.build
    names, typed = planned_fuse_detonators(build.groups(), all_gems(build.ctx), group["index"], detonator_type, named)
    det, how = assumptions.detonator_rate(group["index"], names, exact=typed)
    named_only = assumptions.detonator_rate(group["index"], named)
    limit = max((number((r.get("supportStats") or {}).get(PLANNED_FUSE_LIMIT_STAT))
                 for r in build.call("activeSkills", supportStats=[PLANNED_FUSE_LIMIT_STAT])["skills"]
                 if r.get("name") == main.name and r.get("group") == main.group), default=0.0) or PLANNED_FUSE_LIMIT_10
    mods, notes = planned_fuse_10(main, number(stats.get("Speed")), det, how, named_only, limit, forbidden)
    return mods, notes, det, how


# The Infusion Inhibitors (1.0 supports, gemFamily InfusionInhibitor; the overlay game-27404403: SupportInfusionInhibition-
# Player, SupportCold- / Fire- / LightningInhibitionPlayer; an UNDERCOUNT before: PoB maps none of their stats, checked:
# the overlay's and vendor PoB's SkillStatMap.lua / Modules, our builder / engine / ledger). Each "Supports Infusible
# Spells you use or Trigger yourself": Infusion Inhibitor "deal more Damage if you have an Infusion but prevents them from
# consuming Infusions" (support_infusion_inhibitor_damage_+%_final_if_you_have_infusion 15); Cold Inhibitor "more Fire
# and Lightning Damage if you have a Cold Infusion but prevents them from consuming Cold Infusions"
# (support_cold_inhibitor_fire_and_lightning_damage_+%_final_if_you_have_a_cold_infusion 15), Fire / Lightning Inhibitor
# the same for theirs. The blocking is conditions.inhibited_skills(groups, <element>) (ELEMENT_INFUSION_BLOCKERS): the
# supported skill uses no Infused set of that element and isn't a consumer of it. The more damage at the share of the fight
# an Infusion of the element is held, from the build's own supply and its other consumers (held_infusions: POBA1's
# pobaudit1.inhibitor_held reading, which is 0.5-only, without its gate): the main skill only (a side skill: 0, named).
# "An Infusion" for Infusion Inhibitor: any type held, 1 - the product of each type's not-held share (the types taken as
# independent, MEDIUM-LOW), Verisium counted as a type.
INHIBITOR_STATS_10 = {
    "Infusion Inhibitor": ("support_infusion_inhibitor_damage_+%_final_if_you_have_infusion", None, ("Damage",)),
    "Cold Inhibitor": ("support_cold_inhibitor_fire_and_lightning_damage_+%_final_if_you_have_a_cold_infusion", "Cold",
                       ("FireDamage", "LightningDamage")),
    "Fire Inhibitor": ("support_fire_inhibitor_cold_and_lightning_damage_+%_final_if_you_have_a_fire_infusion", "Fire",
                       ("ColdDamage", "LightningDamage")),
    "Lightning Inhibitor": ("support_lightning_inhibitor_fire_and_cold_damage_+%_final_if_you_have_a_lightning_infusion",
                            "Lightning", ("FireDamage", "ColdDamage")),
}
INHIBITOR_ENTRY_10 = "model-gem12-infusion-inhibitors"


def held_infusions(a, ailments, elements=None) -> dict[str, tuple[float, str]]:
    """{Infusion type: (share of the fight one is held, basis)} from the build's own supply (pobaudit1.inhibitor_held's
    reading, without its 0.5-only gate). `a`: the Assumptions; `elements` (MECHR61): the ones the build's Inhibitors
    count, None any (Infusion Inhibitor)."""
    from builder.search import assumptions as A, models, pobaudit1
    build = a.build
    raw = build.call("activeSkills", supportStats=[A.EXTRA_REMNANT_STAT], levelStats=["Snap"])["skills"]
    selfless = A.selfless_of(build)
    present = {s["name"]: s for s in raw if not s["disabled"] and s["name"] not in selfless}
    lines = [line["text"] for line in build.call("sourceLines")["lines"]]
    siphon = A.siphon_rates(build) if A.SIPHON in present else (0.0, "")
    bomb = A.living_bomb_of(build, present[A.LIVING_BOMB]) if A.LIVING_BOMB in present else (0.0, "")
    orb = A.orb_remnants(build, present[A.ORB_OF_STORMS]) if A.ORB_OF_STORMS in present else (0.0, "")
    A.remnants_read(build, A.infusion_makers(present, lines, elements))  # (MECHR61: the presses that make them)
    supply, used = A.infusion_supply(A.with_snap_press(build, present), lines, ailments, siphon, bomb, orb,
                                     far=A.still_far(build.call("getConfig")),
                                     verisium=A.verisium_infusions(build) if A.VERISIUM in present else (0.0, ""),
                                     delays=models.remnant_delays(build))
    keep = A.infusion_keep(lines, getattr(build, "archon_losses", None))[0]
    held, all_uses = {}, 0.0
    for element in pobaudit1.ELEMENTS:
        others, how = a.other_infusion_users(element)
        all_uses += others
        have = number(supply.get(element))
        seconds = A.infusion_seconds(lines, element)
        share = pobaudit1.held_share(have, others, keep, A.infusion_cap(lines, element), seconds, A.infusion_found)
        held[element] = (share, f"{have:.2f}/s from {', '.join(used) or 'nothing'}"
                         + (f", taken by {how} at {others:.2f}/s" if others > 0 else ", no other consumer")
                         + (f", lasting {seconds:g} s" if seconds != float("inf") else ", never expiring"))
    have = number(supply.get("Any"))
    seconds = A.infusion_pool_seconds(lines, "", supply)
    share = pobaudit1.held_share(have, all_uses, keep, A.infusion_cap(lines, "", False), seconds, A.infusion_found)
    held["Verisium"] = (share, f"{have:.2f}/s" + (f", any consumer at {all_uses:.2f}/s" if all_uses > 0 else ""))
    return held


def inhibitor_shares(name: str, held: dict[str, tuple[float, str]]) -> tuple[float, str]:
    """(the share of the fight `name`'s condition holds, how) from `held` (held_infusions)."""
    element = INHIBITOR_STATS_10[name][1]
    if element is not None:
        share, how = held.get(element, (0.0, "not read"))
        return share, f"a {element} Infusion held {share:.0%} of the fight ({how})"
    none = 1.0
    for share, _ in held.values():
        none *= 1.0 - min(max(share, 0.0), 1.0)
    return 1.0 - none, ("any Infusion held " + f"{1.0 - none:.0%} of the fight (each type: "
                        + "; ".join(f"{t} {s:.0%}" for t, (s, _) in held.items()) + "; taken as independent)")


def inhibitors_10(main, values: dict[str, float], held: dict[str, tuple[float, str]], side: tuple[str, ...] = (),
                  forbidden=frozenset()) -> tuple[list[dict], list[dict]]:
    """(mods, notes): `values` {Inhibitor name: its stat on the main skill}; `held` (held_infusions); `side` the
    Inhibitors found only beside other skills (0, named)."""
    from builder.search import models
    if main is None or INHIBITOR_ENTRY_10 in forbidden or not (values or side):
        return [], []
    mods, notes = [], []
    for name, pct in sorted(values.items()):
        if pct <= 0:
            continue
        share, how = inhibitor_shares(name, held)
        kinds = INHIBITOR_STATS_10[name][2]
        what = "Damage" if kinds == ("Damage",) else " and ".join(k[:-6] for k in kinds) + " Damage"
        notes.append({"label": f"{name}: more {what} while you hold the Infusion*", "value": f"+{pct * share:.3g}% more",
                      "confidence": "MEDIUM (the Infusions held: the build's supply model)", "entry": INHIBITOR_ENTRY_10,
                      "basis": (f"{name} on {main.name}: {pct:g}% more {what} if you have "
                                + (f"a {INHIBITOR_STATS_10[name][1]} Infusion" if INHIBITOR_STATS_10[name][1]
                                   else "an Infusion")
                                + f" (1.0 data; PoB maps nothing to it), at {how}; it consumes none of them, so it uses no "
                                  "Infused set of that element"),
                      "play": (f"{name}: collect Remnants to keep the Infusion on you; {main.name} won't spend it"
                               if share > 0 else f"{name}: the build makes no such Infusion, so +0")})
        if share > 0:
            mods += [models.raw_mod(k, "MORE", round(pct * share, 4), main.name) for k in kinds]
    for name in side:
        notes.append({"label": f"{name}: on a skill other than the main one*", "value": "+0", "confidence": "MEDIUM",
                      "entry": INHIBITOR_ENTRY_10, "basis": f"{name} supports no main skill: its more damage isn't counted "
                                                           "(an UNDERCOUNT where that skill deals damage)"})
    return models.main_group_only(mods, main), notes


# Broken Stance Magnitude (UI14's catalog sweep, the manager 16 Dec 04:00; an UNDERCOUNT before): "#% increased / reduced
# Broken Stance Magnitude" (broken_stance_magnitude_+%), which models.broken_stance_model didn't read. Its 1.0 sources:
# the implicit QuarterstaffImplicitBrokenStanceEffect1 "50% increased Broken Stance Magnitude" on the Smooth and Dreaming
# Quarterstaff (checked: every Mods / BaseItemTypes / PassiveSkills / GrantedEffectStatSets(PerLevel) row holding the stat
# in game-27404403; the overlay's Data: ModItemExclusive.lua and ModScalability's "#% increased / reduced" forms). Read by
# meaning from the build's own lines, so any other source carrying the words counts too. The magnitude (20% of Vaulting
# Impact's pre-mitigation Physical hit, KeywordPopups BrokenStance) x (1 + the sum / 100), as an increase to a magnitude is.
STANCE_MAGNITUDE = __import__("re").compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Broken Stance Magnitude$", 2)


def stance_magnitude_inc(lines) -> tuple[float, str]:
    """(the summed % increase of Broken Stance's magnitude from the build's lines, how)."""
    total, found = 0.0, []
    for text in lines:
        m = STANCE_MAGNITUDE.match(str(text).strip())
        if m:
            value = float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
            total += value
            found.append(f"{value:+g}%")
    return total, (f"Broken Stance Magnitude {', '.join(found)} (the build's lines)" if found else "")
