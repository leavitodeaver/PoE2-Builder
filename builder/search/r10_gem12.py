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
    build = assumptions.build
    names, typed = planned_fuse_detonators(build.groups(), build.ctx.gems, group["index"], detonator_type, named)
    det, how = assumptions.detonator_rate(group["index"], names, exact=typed)
    named_only = assumptions.detonator_rate(group["index"], named)
    limit = max((number((r.get("supportStats") or {}).get(PLANNED_FUSE_LIMIT_STAT))
                 for r in build.call("activeSkills", supportStats=[PLANNED_FUSE_LIMIT_STAT])["skills"]
                 if r.get("name") == main.name and r.get("group") == main.group), default=0.0) or PLANNED_FUSE_LIMIT_10
    mods, notes = planned_fuse_10(main, number(stats.get("Speed")), det, how, named_only, limit, forbidden)
    return mods, notes, det, how
