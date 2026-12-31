"""(MAINRULE3, THE USER 14 Dec: "every granted skill must be choosable") A skill's further parts, by name.

A gem can grant more than its own skill: PoB's Gems.lua lists them as additionalGrantedEffectId1..N (Archon of Chayula's
tornado "Chayula's Will", ArchonOfChayulaTornadoPlayer, Skills/other.lua), each with its own name in Data/Skills. The
gem dump (GameData.gems) carries only the gem's own skill, so a request naming the part ("Chayula's Will") was refused
as an unknown skill (REFBUILD1, 19 Dec). A part comes with its gem and can't be had apart from it, so a request that
names a part names its gem: builder/request/constraints.fold_skill_parts.

Read from the files PoB itself reads (builder/pob/data10.pob_data_file: the 1.0 overlay's copy where it has one).
"""
from __future__ import annotations

import re
from functools import cache
from pathlib import Path

GEM_BLOCK = re.compile(r'\["Metadata/Items/Gems/[^"]+"\] = \{(.*?)\n\t\},', re.S)
SKILL_BLOCK = re.compile(r'^skills\["([^"]+)"\] = \{\s*\n\s*name = "((?:[^"\\]|\\.)*)"', re.M)
CONTEXT = re.compile(r"\s*\(<<[^>]*>>\)\s*$")  # "Fan the Flames (<<support_context_attack>>)": one name, the context dropped
INTERNAL = re.compile(r"^\[DNT|<<|\{|^[A-Za-z]*(?:Support[A-Za-z]*|Player)$")  # PoB / GGG internal ids, never a skill name


def clean(name: str) -> str | None:
    """A part's name as the game shows it, or None for an internal id (SupportBlasphemyPlayer, [DNT] ...)."""
    name = CONTEXT.sub("", name).strip()
    return None if not name or INTERNAL.search(name) else name


def _skills_files() -> list[Path]:
    from builder.pob.data10 import POB_DIR, active, overlay_dir, pob_data_file

    names = {p.name for p in (Path(POB_DIR) / "src" / "Data" / "Skills").glob("*.lua")}
    folder = overlay_dir() if active() else None
    if folder is not None:
        names |= {p.name for p in (folder / "Data" / "Skills").glob("*.lua")}
    return [pob_data_file(f"Skills/{name}") for name in sorted(names)]


@cache
def _read(gems_file: str, skill_files: tuple[str, ...]) -> dict[str, tuple[tuple[str, bool], ...]]:
    effect_names: dict[str, str] = {}
    for path in skill_files:
        text = Path(path).read_text(encoding="utf-8")
        for m in SKILL_BLOCK.finditer(text):
            effect_names.setdefault(m.group(1), m.group(2).replace('\\"', '"'))
    parts: dict[str, list[tuple[str, bool]]] = {}
    for m in GEM_BLOCK.finditer(Path(gems_file).read_text(encoding="utf-8")):
        body = m.group(1)
        name = re.search(r'\n\t\tname = "([^"]+)"', body)
        own = re.search(r'\bgrantedEffectId = "([^"]+)"', body)
        if not name or not own:
            continue
        support = own.group(1).startswith("Support")
        for effect in re.findall(r'additionalGrantedEffectId\d+ = "([^"]+)"', body):
            part = clean(effect_names.get(effect) or "")
            if part and part != name.group(1) and (name.group(1), support) not in parts.get(part, []):
                parts.setdefault(part, []).append((name.group(1), support))
    return {part: tuple(gems) for part, gems in parts.items()}


TYPES_LINE = re.compile(r"^\tskillTypes = \{(.*)\}", re.M)
SKILL_HEAD = re.compile(r'^skills\["[^"]+"\] = \{', re.M)
OWN_NAME = re.compile(r'^\tname = "((?:[^"\\]|\\.)*)"', re.M)
KINDS = frozenset({"Attack", "Spell", "Melee"})
IS_SUPPORT = re.compile(r"^\tsupport = true", re.M)


@cache
def _types(skill_files: tuple[str, ...]) -> dict[str, frozenset[str]]:
    from builder.search.context import SKILL_TYPE_ALIASES_10  # (the 1.0 files' new names, back to PoB's)

    found: dict[str, list[frozenset[str]]] = {}
    for path in skill_files:
        text = Path(path).read_text(encoding="utf-8")
        heads = [m.start() for m in SKILL_HEAD.finditer(text)] + [len(text)]
        for start, end in zip(heads, heads[1:]):
            name, line = OWN_NAME.search(text, start, end), TYPES_LINE.search(text, start, end)
            if not name or not line or "{" in name.group(1) or IS_SUPPORT.search(text, start, end):
                continue
            types = frozenset(SKILL_TYPE_ALIASES_10.get(t, t) for t in re.findall(r"SkillType\.(\w+)", line.group(1)))
            raw = name.group(1).replace('\\"', '"')
            for key in {raw, CONTEXT.sub("", raw).strip()}:
                found.setdefault(key, []).append(types)
    return {name: frozenset.intersection(*each) for name, each in found.items() if len({t & KINDS for t in each}) == 1}


def types_by_name() -> dict[str, frozenset[str]]:
    """{skill name: its types} for every player skill of Data/Skills (act_*, other, and the skills that a support sets off),
    the parts that are no gem among them (U344: Dark Effigy's Vile Effusion, Arcane Parry's Arcane Wave, Tempest of the
    Snowy Peaks' Ice Burst: a rule asking whether one is an Attack or a Spell heard "neither"). A name that several
    skills share has the types they all have, and isn't listed where one is an Attack and another a Spell (Living Bolt, by
    its maker): the caller then asks PoB's own flag of the copy."""
    return _types(tuple(str(p) for p in _skills_files() if not p.name.startswith(("minion", "spectre"))))


SET_OFF = frozenset({"InbuiltTrigger", "TriggeredByTrap", "CrossbowAmmoSkill"})
COST = re.compile(r"\bcost = \{ *\w")


@cache
def _free_parts(skill_files: tuple[str, ...]) -> frozenset[str]:
    out = set()
    for path in skill_files:
        text = Path(path).read_text(encoding="utf-8")
        heads = [(m.start(), m.group(0)) for m in SKILL_HEAD.finditer(text)] + [(len(text), "")]
        for (start, head), (end, _) in zip(heads, heads[1:]):
            line = TYPES_LINE.search(text, start, end)
            if line and SET_OFF & set(re.findall(r"SkillType\.(\w+)", line.group(1))) and not COST.search(text, start, end):
                out.add(head.split('"')[1])
    return frozenset(out)


def free_parts() -> frozenset[str]:
    """(U349) The ids of the player skills that come with another skill's use and have no cost, not even one of 0 (PoB's
    levels carry no `cost`; the game's GrantedEffects have CostTypes [], game 27643583): a trap's burst and its Ice
    Fragments, a crossbow's "Load ..." part since each SHOT pays (1.0.0.md 913). "Inherently Triggered Skills and Supports
    which had 0 Mana Cost now have no Cost. Previously this caused sources of added costs (Mana, Life cost, Rage) to apply"
    (1.0.0.md 874), so a cost that a support adds (Runic Infusion's Ward) reaches the use alone. Those with a cost of their
    own (Concussive Runes, Falling Blade, Fist of Kalguur: 8 cost Ward in that game) aren't in it."""
    return _free_parts(tuple(str(p) for p in _skills_files() if not p.name.startswith(("minion", "spectre"))))


def parts() -> dict[str, tuple[tuple[str, bool], ...]]:
    """{part name: ((a gem that grants it, whether that gem is a support), ...)} for every additional granted skill whose
    name differs from its gem's, in Gems.lua's order ("Living Bolt": Conduit of the Stormy Seas' and Living Lightning's)."""
    from builder.pob.data10 import pob_data_file

    return _read(str(pob_data_file("Gems.lua")), tuple(str(p) for p in _skills_files()))


def _first(support: bool, gems_there: set[str], skip: set[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    for part, gems in parts().items():
        gem = next((g for g, s in gems if s is support and g in gems_there), None)
        if gem and part not in skip:
            out[part] = gem
    return out


def part_names(active_skills) -> dict[str, str]:
    """{part name: its gem} for the parts an ACTIVE skill grants that are not themselves an active skill's name (a real
    skill name always wins)."""
    have = set(active_skills)
    return _first(False, have, have)


def support_part_names(active_skills, supports) -> dict[str, str]:
    """{part name: its support gem} for the skills a support grants (Doom Blast-like), not an active skill's name and not
    already an active skill's part."""
    have = set(active_skills)
    return _first(True, set(supports), have | set(part_names(have)))
