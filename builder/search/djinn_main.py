"""(SEARCHB49 row 3; THE USER's Little Minions request) A djinn's Command as a skill the request names.

Kelari's Deception, Ruzhan's Fury and the other Commands of the Disciple of Varashta's djinns (models.DJINN_COMMANDS) are
the djinn's own minion skills: a notable grants the player a "Command" for each, and PoB lists it nowhere as a skill of the
player's (vendor Data/Skills/minion.lua holds "Kelari's Deception", ModCache reads "Grants Skill: Kelari's Deception" as
nothing). So no setup could be built around one and the request ended with "no gem data for it". Its damage is already
modelled (assumptions.djinn_commands, the added source "Djinn Commands"). Here:
- `centre`: the skill a build that names a Command is set up around: its djinn's summon skill, whose supports, levels and
  minion bonuses are the Command's too. The Command stays a required skill, so its notable is allocated with it;
- `with_commands`: the Commands' own part of the added damage, one owner per Command (the model's notes give each one's
  DPS), so a required Command is credited with what it deals, and the djinn with all of its Commands;
- `held`: the Commands a finished build has, for the "Required skills" check;
- `unused`: a required Command the build never gives, which fails the request as any unused damage skill does."""
from __future__ import annotations

from typing import Any, Iterable

from builder.search import models

SOURCE = "Djinn Commands"  # (Objective.added_parts' / added_owners' name for them, assumptions.models)
NOTE = " (a djinn Command, added to the boss DPS)*"  # (models.djinn_commands_model's label for each one)
_COMMANDS = {c.name: c for c in models.DJINN_COMMANDS}


def command(name: str | None) -> models.DjinnCommand | None:
    """The modelled Command of that name (1.0's new names too), None for anything else."""
    return _COMMANDS.get(models.COMMAND_RENAMED_10.get(str(name), str(name)))


def centre(name: str) -> str:
    """The skill a setup for `name` is built around: a Command's djinn, any other skill itself."""
    found = command(name)
    return found.djinn if found else name


def centres(names: Iterable[str]) -> list[str]:
    return list(dict.fromkeys(centre(n) for n in names))


def dealt(notes: Iterable[Any]) -> dict[str, float]:
    """{Command: its DPS} from the assumptions' notes (Assumptions.active)."""
    out: dict[str, float] = {}
    for note in notes or ():
        label = str((note.get("label") if isinstance(note, dict) else None) or "")
        value = note.get("value") if label.endswith(NOTE) else None
        if isinstance(value, (int, float)) and value > 0 and (found := command(label[: -len(NOTE)])):
            out[found.name] = out.get(found.name, 0.0) + float(value)
    return out


def with_commands(owners: dict | None, notes: Iterable[Any]) -> dict:
    """Objective.added_owners with each djinn's part shared out over its Commands. A djinn whose notes don't add up to its
    part (within 1%: a pass between the two) keeps it whole."""
    owners = dict(owners or {})
    whole = owners.get(SOURCE)
    if not whole:
        return owners
    each, parts = dealt(notes), {}
    for djinn, part in whole.items():
        own = {n: v for n, v in each.items() if _COMMANDS[n].djinn == djinn}
        if own and abs(sum(own.values()) - part) <= 0.01 * max(part, 1.0):
            parts.update(own)
        else:
            parts[djinn] = part
    owners[SOURCE] = parts
    return owners


def weight(main: str, weights: dict, name: str) -> tuple[float, str] | None:
    """(weight, why) of the Command `name` for the required skill `main`: its own damage when that is what `main` names,
    its djinn's weight otherwise. None: `name` is no Command."""
    found = command(name)
    if found is None:
        return None
    if command(main) is not None:
        return (1.0, "the main skill's own damage") if command(main) is found else (0.0, "deals its damage on its own")
    if main == found.djinn:
        return 1.0, "the main skill's own damage"
    return weights.get(found.djinn, (0.0, "deals its damage on its own"))


def held(groups: Iterable[dict], passives: Iterable[str]) -> set[str]:
    """The Commands a build has: the djinn's group is on, and the Command comes with it or its notable is allocated. By the
    name the notable has, and 0.5's."""
    names = {g.get("name") for group in groups or () if group.get("enabled") is not False
             for g in group.get("gems") or () if g.get("enabled", True)}
    allocated = set(passives or ())
    out = {c.name for c in models.DJINN_COMMANDS if c.djinn in names and not c.granted}
    for name in allocated:
        if (found := command(name)) and found.djinn in names:
            out |= {name, found.name}
    return out


def unused(required: Iterable[str], own: dict) -> dict[str, str]:
    """{required Command: why} for each one the build never gives. `own`: {skill: presses a second} (required_use.evidence,
    which holds build.item_presses, where assumptions.djinn_commands writes each Command's)."""
    out = {}
    for name in required:
        found = command(name)
        if found and not float(own.get(found.name) or 0.0) > 0:
            out[name] = (f"{found.djinn.split(',')[0]} isn't told to use it (its other Commands take the djinn's whole time, "
                         "or it deals no damage here)")
    return out
