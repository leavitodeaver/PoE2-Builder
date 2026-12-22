"""(SEARCHB46 row 6; UI10's find) A skill the build can't use never scores in what is delivered.

A 45 s run delivered a level 30 build whose required Spark, a level 20 gem, needs 157 Intelligence (and character level 90)
where the build had 55: PoB calculates a gem whatever its requirements, so Spark carried 83% of the DPS. A gem whose
attribute requirement isn't met can't be used in game (KeywordPopups "Attributes": "meet requirements to use Equipment
and Gems"; fit_seed_limits). THE USER's rule: every gem at the highest level the build can PAY for.

`fit` runs on the finished build, before its delivered reading, and does nothing where every requirement is met:
1. the tree's travel passives take the attribute the build lacks (Tree.attributes_round, by score: a shortfall is a hard one);
2. each skill gem still past the build's attributes or character level goes to the highest level it can use, PoB's own
   requirement read each time, so a gem that "Ignore Attribute Requirements" and the like make usable keeps its level;
3. supports past the attributes come out, the one that costs the score least first (0.3.0: an unmet support is disabled).
What it did is said in the result. Items past the attributes stay, labelled by the "Attribute requirements" check."""
from __future__ import annotations

import os
from typing import Any

SWITCH = "POE2_USABLE_GEMS"  # (ON; "0" = before)
ATTRIBUTES = {"Str": "Strength", "Dex": "Dexterity", "Int": "Intelligence"}
FIELDS = [*ATTRIBUTES, *("Req" + a for a in ATTRIBUTES), "GlobalGemAttributeRequirements"]
SUPPORT_TRIES = 12  # (LOW, a search-effort setting: supports taken out at most)


def on() -> bool:
    return os.environ.get(SWITCH, "1") != "0"


def number(value: Any) -> float:
    return float(value) if isinstance(value, (int, float)) else 0.0


def buttons_off(groups: list[dict], ctx: Any, main: str, keep: set[str], cap: int | None) -> list[dict]:
    """The pasted build's pressed groups past the request's button cap (Search.setup_seed): never the main group nor one
    holding a skill in `keep` (the request's required skills: UI10's Continue lost its required Spark here), and the main
    skill takes a button only if it is pressed (Crackling Palm, Thunderfist's, isn't)."""
    from builder.request.constraints import presses

    if not cap:
        return []
    pressed = [g for g in groups if g["enabled"] and not g["fromItem"] and g["gems"] and not g["main"]
               and (gem := ctx.gems.get(g["gems"][0]["name"])) and presses(gem)]
    kept = [g for g in pressed if any(gem["name"] in keep for gem in g["gems"])]
    others = [g for g in pressed if g not in kept]
    known = (getattr(ctx, "any_gems", None) or {}).get(main) or ctx.gems.get(main)
    main_presses = presses(known) if known else True
    return others[max(0, cap - int(main_presses) - len(kept)):]


def lacking(build: Any) -> dict[str, tuple[float, float]]:
    """{attribute: (the build's, what PoB says it needs)} for each one short."""
    stats = build.call("stats", fields=FIELDS)
    return {a: (number(stats.get(a)), number(stats.get("Req" + a))) for a in ATTRIBUTES
            if number(stats.get(a)) < number(stats.get("Req" + a))}


def usable(rows: list[dict], level: int, have: dict[str, float], character: int, share: float) -> int | None:
    """The highest gem level, `level` at most, that `have` and the character's level allow; None: not even the first.
    `share`: the build's own multiplier on gem requirements (PoB's GlobalGemAttributeRequirements)."""
    fits = [r["level"] for r in rows if r["level"] <= level and r["levelRequirement"] <= character
            and all(int(r[a.lower()] * share) <= value for a, value in have.items())]
    return max(fits, default=None)


def _gems(group: dict) -> list[dict]:
    return [{k: g[k] for k in ("name", "level", "quality", "enabled", "skillId") if g.get(k) is not None}
            for g in group["gems"]]


def _lower(search: Any, short: dict[str, tuple[float, float]]) -> list[str]:
    """Step 2. A lowered gem's words go to the gem level notes (Gems.level_rows); returns those of the gems switched off or
    unusable, and "" for each other one."""
    build, ctx = search.build, search.ctx
    skills = [(g, i, gem) for g in build.groups() if g["enabled"] for i, gem in enumerate(g["gems"])
              if not gem["support"] and gem.get("enabled", True) and gem["name"] in ctx.gems and not (g["fromItem"] and i == 0)]
    if not skills:
        return []
    needs = build.call("gemRequirements", names=sorted({gem["name"] for _, _, gem in skills}), maxLevel=40)["gems"]
    share = number(build.call("stats", fields=FIELDS).get("GlobalGemAttributeRequirements")) or 1.0
    have = {a: value for a, (value, _) in short.items()}

    def need(row: dict, a: str) -> int:
        return int(number(row.get(a.lower())) * share)

    lowered = []
    for group, i, gem in skills:
        rows = needs.get(gem["name"]) or []
        level = usable(rows, gem["level"], have, ctx.level, share)
        at = next((r for r in rows if r["level"] == gem["level"]), None)
        if at is None or level == gem["level"]:
            continue
        lowered.append({"group": group["index"], "i": i, "name": gem["name"], "was": gem["level"], "level": level,
                        "main": group["main"], "young": number(at["levelRequirement"]) > ctx.level,
                        "over": {a: need(at, a) for a in have if need(at, a) > have[a]}})

    def put(row: dict, level: int | None) -> None:
        if level is None and not row["main"]:  # (not even level 1: off)
            build.set_group(index=row["group"], enabled=False)
            return
        gems = _gems(next(g for g in build.groups() if g["index"] == row["group"]))
        gems[row["i"]]["level"] = level or 1
        # (only the gem that switched its group off switches it back on)
        build.set_group(index=row["group"], gems=gems, **({"enabled": True} if row["level"] is None else {}))

    for row in lowered:
        put(row, row["level"])
    # a gem the build's own lines make usable ("Ignore Attribute Requirements", "satisfied by your highest Attribute")
    # goes back: PoB's requirement stays as it is with it. Not told where an item needs as much: then it stays lowered
    left = lacking(build) if any(r["over"] for r in lowered) else {}
    for row in [r for r in lowered if r["over"] and not r["young"]]:
        if any(a not in left or most > left[a][1] for a, most in row["over"].items()):
            put(row, row["was"])
            if lacking(build) == left:
                lowered.remove(row)
            else:
                put(row, row["level"])
    said = []
    for row in lowered:
        above = next((r for r in needs[row["name"]] if r["level"] == (row["level"] or 0) + 1), None) or {}
        why = [f"{need(above, a)} {ATTRIBUTES[a]} (the build has {have[a]:.0f})" for a in have if need(above, a) > have[a]]
        if number(above.get("levelRequirement")) > ctx.level:
            why.append(f"character level {above['levelRequirement']:.0f} (the build is {ctx.level})")
        if row["level"] is None:
            said.append(f"{row['name']} can't be used by this build: level 1 needs {' and '.join(why)}"
                        + (", and it is the main skill" if row["main"] else ", so it is switched off and counts nothing"))
            continue
        said.append("")
        search.gems.relevel_notes.append({
            "group": row["group"], "gem": row["name"], "from": row["was"], "usable": row["level"], "kept": row["level"],
            "why": "the build can't use a higher level", "where": "usable gems",
            "row": f"{row['name']} at level {row['level']}, not {row['was']}: level {row['level'] + 1} needs "
                   f"{' and '.join(why)}, and a gem the build can't use counts nothing"})
    return said


def _supports_out(search: Any) -> list[str]:
    """Step 3: each colour's supports together need 5 of its attribute a support (PoB CalcSetup, "Support Gems")."""
    build, gems, out = search.build, search.ctx.gems, []
    for _ in range(SUPPORT_TRIES):
        short = lacking(build)
        cases, names = [], []
        for a in short:
            of = [(g, i) for g in build.groups() if g["enabled"] for i, gem in enumerate(g["gems"]) if gem["support"]
                  and number((gems.get(gem["name"]) or {}).get("req" + a)) >= 100]  # (its colour; PoB counts one switched off too)
            if len(of) * 5 > short[a][0]:  # (else an item or a skill gem is what needs it)
                cases += [{"group": g["index"], "slot": i + 1, "remove": True} for g, i in of]
                names += [(g["index"], i) for g, i in of]
        if not cases:
            return out
        best = max(range(len(cases)), key=lambda k, scored=build.gem_deltas(cases): scored[k][0])
        index, i = names[best]
        group = next(g for g in build.groups() if g["index"] == index)
        out.append(f"{group['gems'][i]['name']} out of {group['gems'][0]['name']}'s group")
        build.set_group(index=index, gems=[g for k, g in enumerate(_gems(group)) if k != i])
    return out


def fit_character(search: Any) -> bool:
    """A pasted build's gems at the levels the request's character level allows (a Continue at a lower level)."""
    return on() and bool(_lower(search, {}))


def fit_seed(search: Any) -> bool:
    """(MECHR63; the manager 22 Dec 07:41: a seeded start must never go from usable to unusable) A pasted build that met its
    attributes when it was loaded (Search.seed_usable) and doesn't after its setup is fitted BEFORE the start is measured and
    kept as the floor. THE USER's build: a Sceptre put on for a required skill took the off-hand sword's +22 Dexterity out,
    and every step until the end's fit chose for a build the character can't use. True if anything changed. A build that was
    short as pasted is left to the search and the end's fit, as before."""
    if not on() or not getattr(search, "seed_usable", False):
        return False
    short = lacking(search.build)
    if not short:
        return False
    changed = fit(search)
    left = lacking(search.build)
    search.seed_notes.append(
        "your build met its attribute requirements as pasted, but what this search put on it left it short of "
        + ", ".join(f"{ATTRIBUTES[a]} ({have:.0f} of {need:.0f})" for a, (have, need) in short.items())
        + (": attribute passives were moved and, where that wasn't enough, gems lowered" if changed else "")
        + (f"; still short of {', '.join(ATTRIBUTES[a] for a in left)}" if left else ""))
    return changed


def fit(search: Any) -> bool:
    """The finished build's gems held to what it can use (see above). True if anything changed."""
    if not on():
        return False
    build = search.build
    short = lacking(build)
    one_part = getattr(getattr(search.ctx, "request", None), "focus", None) is not None  # (UI10: the other parts stay)
    turned = bool(short) and not one_part and search.tree.attributes_round()
    if turned:
        short = lacking(build)
    said = _lower(search, short)
    if out := _supports_out(search) if short else []:
        said.append(", ".join(out) + ": the build hasn't the attributes for all its supports")
    if said:
        search.resolve()
    build.usable_notes = [*(getattr(build, "usable_notes", None) or []), *filter(None, said)]
    return bool(said or turned)
