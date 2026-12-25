"""(UI2) Supports pinned to one skill (request.skill_supports; THE USER, 10 Dec 2026: "click on one of the empty slots to
force it to use the support in that skill ... the optimizer might choose to socket that support in a different skill").

Three parts, all inert while the request pins nothing (today's behaviour):
- place(): puts each pinned support into its skill's group when the search sets the build up (inner.py, next to
  Gems.add_required_supports), making room by taking out the group's last unpinned support when the sockets are full;
  a support PoB says can't support the skill, or one another group already holds to its copy limit, is a problem line.
- guard(): Build.set_group runs every group write through it: a pinned support its skill's group holds (or one place()
  has seen fit that skill) is put back if a write left it out, and an unpinned one goes when that overfills the sockets.
  So no search step drops or moves a pin, whichever round wrote the group.
- pinned_in(): the supports a group may not give away (Gems.donors leaves them where they are).
The end check is constraints.compile_request's "Supports pinned to <skill>" row.

(UI5; THE USER 10 Dec, of a ban in a skill's support slot: "That skill only") request.skill_banned_supports keeps a
support out of ONE skill's group, the same three ways: guard() takes it out of every write to a group holding that skill,
place() out of the groups the build starts with, banned_in() keeps it off the group's candidates (Gems.candidates). It
may still go in any other group. End check: "Supports banned from <skill>".
"""

from __future__ import annotations

from typing import Any

from builder.search.context import SUPPORT_SLOTS, unlisted


def pinned(ctx) -> dict[str, list[str]]:
    """{skill: [supports]} from the request (empty lists left out)."""
    request = getattr(ctx, "request", None)
    return {pin.skill: list(pin.supports) for pin in getattr(request, "skill_supports", None) or () if pin.supports}


def banned(ctx) -> dict[str, set[str]]:
    """(UI5) {skill: {supports kept out of its group}} from the request (empty lists left out)."""
    request = getattr(ctx, "request", None)
    return {ban.skill: set(ban.supports) for ban in getattr(request, "skill_banned_supports", None) or () if ban.supports}


def required_support_problems(ctx, central: str | None, missing: list[str]) -> list[str]:
    """(MAINRULE5; the manager's 21 Dec 06:46 decision) The setup's problems for the required supports
    Gems.add_required_supports couldn't put in the central skill's group (`missing`): one banned from `central` by the
    request (skill_banned_supports) says so, the schema-time check that read the retired main_skill being dead; others
    can't support it, as before."""
    bans = banned(ctx).get(central or "", set())
    return [f"required support {n} is banned from {central}, the central skill whose group takes the required supports"
            if n in bans else f"required support {n} can't support {central}" for n in missing]


def banned_in(ctx, group: dict) -> set[str]:
    """(UI5) The supports `group` (a groups() entry) may not hold: those banned from any skill in it."""
    bans = banned(ctx)
    if not bans:
        return set()
    return {s for skill in _skills_of(ctx, [g["name"] for g in group["gems"]]) for s in bans.get(skill, ())}


def _drop_banned(ctx, gems: list, bans: dict[str, set[str]]) -> list:
    """(UI5) `gems` (dicts with "name") without the supports banned from a skill among them."""
    if not bans:
        return gems
    out = {s for skill in _skills_of(ctx, [g.get("name") for g in gems]) for s in bans.get(skill, ())}
    return [g for g in gems if g.get("name") not in out] if out else gems


def _is_support(ctx, name: str) -> bool:
    gem = ctx.any_gems.get(name) if hasattr(ctx, "any_gems") else None
    return bool(gem and gem.get("support"))


def _skills_of(ctx, names: list[str]) -> list[str]:
    return [n for n in names if n and not _is_support(ctx, n)]


def pinned_in(ctx, group: dict) -> set[str]:
    """The pinned supports of the skills in `group` (a groups() entry)."""
    pins = pinned(ctx)
    if not pins:
        return set()
    return {s for skill in _skills_of(ctx, [g["name"] for g in group["gems"]]) for s in pins.get(skill, ())}


def _fits(build) -> dict[tuple[str, str], bool]:
    """(skill, support) -> whether place() found the support fits the skill (PoB's supportCandidates), per build."""
    known = getattr(build, "_pin_fits", None)
    if known is None:
        known = build._pin_fits = {}
    return known


def guard(build, kwargs: dict[str, Any]) -> dict[str, Any]:
    """Build.set_group's arguments with every pin the group must keep put back (see the module note)."""
    pins = pinned(build.ctx)
    gems = kwargs.get("gems")
    if gems is None:
        return kwargs
    bans = banned(build.ctx)  # (UI5) a support banned from a skill never goes into that skill's group
    if bans:
        kept = _drop_banned(build.ctx, list(gems), bans)
        if len(kept) != len(gems):
            gems = kept
            kwargs = {**kwargs, "gems": gems}
    if not pins:
        return kwargs
    names = [g.get("name") for g in gems]
    skills = [s for s in _skills_of(build.ctx, names) if s in pins]
    if not skills:
        return kwargs
    before: list[dict] = []
    if kwargs.get("index") is not None:
        groups = build.groups()
        index = kwargs["index"]
        before = groups[index - 1]["gems"] if 0 < index <= len(groups) else []
    held = {g["name"]: g for g in before}
    fits = _fits(build)
    keep = [s for skill in skills for s in pins[skill] if s in held or fits.get((skill, s))]
    missing = [s for s in dict.fromkeys(keep) if s not in names]
    if not missing:
        return kwargs
    gems = list(gems) + [{"name": s} for s in missing]
    must = set(keep)
    while sum(1 for g in gems if _is_support(build.ctx, g.get("name"))) > SUPPORT_SLOTS:
        drop = next((i for i in range(len(gems) - 1, -1, -1)
                     if _is_support(build.ctx, gems[i].get("name")) and gems[i].get("name") not in must), None)
        if drop is None:
            break
        del gems[drop]
    return {**kwargs, "gems": gems}


def place(gems_obj) -> list[str]:
    """Put each pinned support into its skill's group (see the module note). Returns problem lines."""
    build, ctx = gems_obj.build, gems_obj.ctx
    bans = banned(ctx)
    for group in build.groups() if bans else ():  # (UI5) a start build (a seed) holding a skill-banned support
        if group.get("fromItem"):
            continue
        kept = _drop_banned(ctx, list(group["gems"]), bans)
        if len(kept) != len(group["gems"]):
            build.set_group(index=group["index"], gems=gems_obj.gem_list([g["name"] for g in kept], group["gems"]))
    pins = pinned(ctx)
    if not pins:
        return []
    problems: list[str] = []
    fits = _fits(build)
    seen: set[str] = set()
    for group in build.groups():
        names = [g["name"] for g in group["gems"]]
        for skill in _skills_of(ctx, names):
            if skill not in pins or skill in seen:
                continue
            seen.add(skill)
            offered = set(gems_obj.candidates(group["index"], build.groups()))
            if unlisted(pins[skill]):  # (MISSING10: nobody lists it in the league, but the user pinned it)
                offered |= gems_obj.named_unlisted(group["index"], build.groups(), pins[skill])
            add = []
            for support in pins[skill]:
                if support in names:
                    fits[(skill, support)] = True
                elif support in offered:
                    fits[(skill, support)] = True
                    add.append(support)
                else:
                    problems.append(f"pinned support {support} can't go in {skill}'s group (PoB says it can't support "
                                    f"it, it is banned or unpriced, or another group holds it to its copy limit)")
            if not add:
                continue
            new = names + add
            pinned_here = set(pins[skill])
            while sum(1 for n in new if _is_support(ctx, n)) > SUPPORT_SLOTS:
                drop = next((i for i in range(len(new) - 1, -1, -1)
                             if _is_support(ctx, new[i]) and new[i] not in pinned_here), None)
                if drop is None:
                    break
                del new[drop]
            build.set_group(index=group["index"], gems=gems_obj.gem_list(new, group["gems"]))
    for skill in pins:
        if skill not in seen:
            problems.append(f"{skill} has pinned supports but no skill group of its own in the build")
    return problems
