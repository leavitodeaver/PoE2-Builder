"""(ROLES1; THE USER via the manager, 15 Dec ~23:15-23:30, memory skill-roles-not-utility) Every skill group gets a ROLE from
the build, is scored by that role, and gets a full set of supports. THE USER: "sandblast absolutely adds to DPS, and cast
on charm use can as well, it entirely depends on what skill you socket into it ... pretty much every skill in the game can
be used to either do damage itself, support another skill, or serve a defensive purpose"; "if you're considering treating
an ability as pure utility, give it to me in a question card".

The roles, read from the group's own active gems (their game skill types and description: Context.gems / all_gems), never
from a hand list of names:
- DAMAGE: the skill deals damage itself, or through its minions / totems (types Damage, DamageOverTime, CreatesMinion /
  Minion / Companion, SummonsTotem). Scored by its damage at the build's own use rate (Full DPS with the press model).
- TRIGGER: it triggers or empowers another skill (types Triggers, GeneratesEnergy, Meta, EmpowersOtherSkill,
  InbuiltTrigger's carriers: Cast on X, Hand of Chayula's socketed Marks, Blasphemy's curses). Scored through what it
  triggers: the group in Full DPS while it holds a damaging spell; the search may socket the spell (granted_meta_round).
- BUFF: it buffs you or debuffs the enemy (types Buff, Aura, Herald, Banner, Offering, Warcry, Mark, AppliesCurse,
  GeneratesCharges, GeneratesInfusion, GeneratesRemnants, AffectsPresence, CommandsMinions). Scored through the build's
  whole score after a resolve (its effect on the main's damage or the build's defence).
- DEFENCE: it defends (types ActiveBlock, Aegis, Guard, DodgeReplacement, GrantsStealth; or its description names a
  defence: Block, Armour, Evasion, Energy Shield, Deflect, damage taken, Ward, Barrier). Scored through the defence
  fields (FREE_DEFENCE_FIELDS) and the build's score.
A group may hold several roles (Raise Shield: DAMAGE (its Shield Bash) and DEFENCE (Block); Hand of Chayula: DAMAGE and
TRIGGER). A group none of these reads is NEVER marked pure utility here: it is a CANDIDATE for THE USER's question card
(candidates()), scored meanwhile by the whole build like a BUFF, with a full set of supports.
POE2_SEARCH_ROLES=0 turns the role scoring off (the light fill as FINALIZE12 left it).
"""
from __future__ import annotations

import os
import re
from typing import Iterable

ROLES_ON = os.environ.get("POE2_SEARCH_ROLES", "1") != "0"

DAMAGE, TRIGGER, BUFF, DEFENCE = "damage", "trigger", "buff", "defence"
OWN = "own damage"  # (MISSING11, U181) its damage counts through a model, outside Full DPS (missing6.own_damage): ranked by Gems.own_rises
ORDER = (DAMAGE, TRIGGER, BUFF, DEFENCE)

DAMAGE_TYPES = frozenset({"Damage", "DamageOverTime", "CreatesMinion", "Minion", "Companion", "CreatesCompanion",
                          "SummonsTotem", "Hazard", "Detonator"})
TRIGGER_TYPES = frozenset({"Triggers", "GeneratesEnergy", "EmpowersOtherSkill", "IsBlasphemy", "Invocation"})
BUFF_TYPES = frozenset({"Buff", "Aura", "Herald", "Banner", "Offering", "Warcry", "Mark", "AppliesCurse",
                        "GeneratesCharges", "GeneratesInfusion", "GeneratesRemnants", "AffectsPresence",
                        "CommandsMinions", "AppliesDecay"})
DEFENCE_TYPES = frozenset({"ActiveBlock", "Aegis", "Guard", "DodgeReplacement", "GrantsStealth"})
DEFENCE_WORDS = re.compile(r"\b(block\w*|armour|evasion|energy shield|deflect\w*|damage taken|ward|barrier|guard|"
                           r"less damage|recover\w*|life regeneration|cannot be (?:light )?stunned)\b", re.I)
# (a Meta skill that socketes Marks / Curses: Hand of Chayula "triggering socketed Marks ... applying socketed Curses")
SOCKETED_WORDS = re.compile(r"\b(socketed|triggers?|triggering)\b", re.I)


def gem_roles(gem: dict) -> dict[str, str]:
    """{role: why} for one active gem's data (skillTypes, description)."""
    types = set(gem.get("skillTypes") or ())
    text = gem.get("description") or ""
    out: dict[str, str] = {}
    hit = sorted(types & DAMAGE_TYPES)
    if hit:
        out[DAMAGE] = "skill types " + ", ".join(hit)
    hit = sorted(types & TRIGGER_TYPES)
    if hit or ("Meta" in types and SOCKETED_WORDS.search(text)):
        out[TRIGGER] = "skill types " + ", ".join(hit or ["Meta"]) + ("" if hit else " (its text: socketed / triggers)")
    hit = sorted(types & BUFF_TYPES)
    if hit:
        out[BUFF] = "skill types " + ", ".join(hit)
    hit = sorted(types & DEFENCE_TYPES)
    words = sorted({m.group(1).lower() for m in DEFENCE_WORDS.finditer(text)})
    if hit or words:
        out[DEFENCE] = ("skill types " + ", ".join(hit) if hit else "") + ("; " if hit and words else "") + (
            "its text: " + ", ".join(words) if words else "")
    return out


def group_roles(group: dict, gems: dict[str, dict]) -> dict[str, str]:
    """{role: why} for a group: the union over its enabled active gems (gem name: why)."""
    out: dict[str, str] = {}
    for g in group.get("gems") or ():
        if g.get("support") or g.get("enabled") is False:
            continue
        data = gems.get(g.get("name"))
        if not data:
            continue
        for role, why in gem_roles(data).items():
            out.setdefault(role, f"{g['name']}: {why}")
    return out


def primary(roles: dict[str, str]) -> str | None:
    """The role a group's supports are ranked by first (ORDER: damage, trigger, buff, defence); None: no role read."""
    return next((r for r in ORDER if r in roles), None)


def candidates(groups: Iterable[dict], gems: dict[str, dict]) -> list[dict]:
    """The groups no role reads: THE USER's question-card candidates (never marked pure utility here), each with what
    was checked."""
    out = []
    for g in groups:
        if not g.get("enabled") or not g.get("gems") or g.get("main"):
            continue
        if group_roles(g, gems):
            continue
        actives = [x["name"] for x in g["gems"] if not x.get("support")]
        if not any(n in gems for n in actives):
            continue  # (no gem data to read: a group PoB makes from an item mod, settable_group's note; not the player's)
        out.append({"group": g.get("index"), "skills": actives,
                    "checked": [f"{n}: types {sorted((gems.get(n) or {}).get('skillTypes') or [])}" for n in actives]})
    return out


KEYWORDS = {
    "Curse": ("curse", "hex"), "AppliesCurse": ("curse", "hex"), "Mark": ("mark",), "Aura": ("aura", "presence"),
    "AffectsPresence": ("presence", "aura"), "Herald": ("herald",), "Banner": ("banner", "glory"),
    "Buff": ("buff",), "Persistent": ("persistent", "spirit", "reserv"), "Minion": ("minion",),
    "Companion": ("companion", "minion"), "CreatesMinion": ("minion",), "GeneratesRemnants": ("remnant",),
    "Warcry": ("warcry",), "Offering": ("offering",), "GeneratesCharges": ("charge",), "ActiveBlock": ("block",),
    "Meta": ("energy", "trigger"), "GeneratesEnergy": ("energy",), "Triggers": ("trigger", "energy"),
    "Duration": ("duration",), "Cooldown": ("cooldown",),
}


def relevance(group: dict, gems: dict[str, dict], support: str) -> int:
    """How many of the group's skill keywords (KEYWORDS by its active gems' types) the support's own text names: a BUFF /
    TRIGGER / DEFENCE group's light ranking tries those first (a Curse group: supports naming curses), since its
    what-ifs read 0 (its effect shows only after a resolve). 0: none named."""
    text = ((gems.get(support) or {}).get("description") or "").lower()
    if not text:
        return 0
    words: set[str] = set()
    for g in group.get("gems") or ():
        if g.get("support"):
            continue
        for t in (gems.get(g.get("name")) or {}).get("skillTypes") or ():
            words.update(KEYWORDS.get(t, ()))
    return sum(1 for w in words if w in text)
