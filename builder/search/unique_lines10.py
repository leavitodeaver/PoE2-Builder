"""(R10 ITEMS9, the manager 12 Dec 11:51: "a workable optimizer that includes ALL the new 1.0 stuff") Lines of reworked
uniques that the 1.0.0 patch notes give in full and the 1.0 pool still lacked (scratch/items9/sweep.md: the uniques
page's poe2db cards against the pool under the 1.0 rules, every difference read against the notes).

Mostly the granted skills. The earlier lanes left them out because the skills had no data yet (WAITS-1.0-DATA). The 1.0
PoB data now has every one of them (checked: data/pob-data-1_0/game-27335028/Data/Skills, a `name = "<skill>"` row
each; PoB 0.5's Data/Skills has none). So:
- under the 0.5 PoB data the line parses to nothing, as Beetlebite's Beetle Swarm and Thunderstep's Thunderous Impact do
  (ModParser's grantedExtraSkill returns no mod without a gem id): no number moves;
- under the 1.0 overlay PoB grants the skill.
Each grant is written "Level (1-20)" (THE USER's rule, 8 Dec: item-granted skills roll up to 20; granted_rolls models
the level-20 roll under rules10). The wording of every line is the uniques page's CONFIRMED text (poe2db's 1.0 card
matched to the game's stat text), which here agrees with the notes.

Applied after items10.unique_10 (GameData.uniques), only under the 1.0 rules, in the same form as items10's
UNIQUE_TEXT_10: a swap (a line's text without its tags, matched exactly -> its 1.0 text, or None to drop it; tags
kept) and added lines at the end. A unique listed here may also have an items10 or tool_uniques.json entry; this adds
only lines neither has. If a later lane writes the same line there, this one is skipped (no line twice).

Left out on purpose (said, not dropped):
- Bloodbarrier (217-219): models.BLOODBARRIER and the Block DPS read its 0.5 Corrupted Blood line (models.py: "Not yet
  under 1.0 ... the 0.5 reading kept"). Swapping the text would zero that model: for its owner.
- Byrnabas's Cold variant (233-234: "+(30-40)% to Cold Resistance", "Cannot be Chilled" on the card): a second variant
  the pool's row lacks; only its Lightning variant is offered (UNDERCOUNT for a Cold build, named).
"""
from __future__ import annotations

import re

# name -> (1.0.0 notes lines, [(old line without tags, new line or None)], [added lines])
UNIQUE_LINES_10: dict[str, tuple[str, list[tuple[str, str | None]], list[str]]] = {
    "Apron of Emiran": ("201-203", [], ["Grants Skill: Level (1-20) Guillotine", "+(50-60) to maximum Life"]),
    "Ashrend": ("204-205", [], ["Grants Skill: Level (1-20) Oaksworn Flame"]),
    "Byrnabas": ("231-232", [], ["Grants Skill: Level (1-20) Storm Caster"]),
    "Candlemaker": ("237", [], ["Grants Skill: Level (1-20) Candlemaker's Incinerate"]),
    "Deathblow": ("238-239", [], ["Gain 1 Reaper's Touch per Power of slain Rare or Unique Enemies"]),
    # (ITEMS14, the manager 13 Dec 06:24, UNIQUES_STALE.md) Elevore was reworked in 1.0 and the notes don't say so (they
    # name only the Legacy of Elevore rune, line 1408). Its live text (poe.ninja's Conquerors of Wraeclast UniqueArmours
    # overview, 13 Dec, with statIds; poe2db's unique list agrees, per THE USER's build session): Evasion, Dexterity,
    # "+(30-50) to maximum Life per Charm" (maximum_life_+_per_charm), "Use a Random Charm when you Deflect a Hit",
    # "Charms use no Charges". PoB's text (the 1.0 overlay's helmet.lua too) still gives "+(1-2) Charm Slot" and
    # "Charms gain 1 charge per Second": both GONE (an OVERCOUNT of charm slots and charges). Every variant's copy dropped.
    "Elevore": ("poe.ninja 13 Dec", [("+1 Charm Slot", None), ("+(1-2) Charm Slot", None),
                                     ("Charms gain 0.5 charges per Second", None),
                                     ("Charms gain 1 charge per Second", None)],
                ["+(30-50) to maximum Life per Charm", "Use a Random Charm when you Deflect a Hit",
                 "Charms use no Charges"]),
    "Gloomform": ("256",[], ["Grants Skill: Level (1-20) Shadow Illusion", "Evasion Rating is doubled while Sprinting"]),
    "Icetomb": ("263", [], ["Grants Skill: Level (1-20) Arctic Tomb"]),
    "Idle Hands": ("266", [], ["Grants Skill: Level (1-20) Idle Hands"]),
    "Keelhaul": ("278", [], ["Grants Skill: Level (1-20) Geyser"]),
    "Lifesprig": ("283-284", [("Leeches 1% of maximum Life when you Cast a Spell", None)],
                  ["Regenerate (5-10) Life per second if you have cast a Spell Recently"]),
    "Ligurium Talisman": ("287", [], ["Grants Skill: Level (1-20) Self Sacrifice"]),
    "Nightscale": ("292", [], ["Grants Skill: Level (1-20) Siren's Scales"]),
    "Obern's Bastion": ("302", [], ["Grants Skill: Level (1-20) Bastion of Light"]),
    "Powertread": ("308-309", [], ["Grants Skill: Level (1-20) Power Leylines",
                                   "20% chance when you spawn a Remnant for it to be a Power Charge Remnant instead"]),
    "Rondel of Fragility": ("323", [], ["Grants Skill: Level (1-20) Empower Medallion"]),
    "Surefooted Sigil": ("329", [], ["Skills which leap into the air grant Agility when you land"]),
    "The Infinite Pursuit": ("342", [], ["Grants Skill: Level (1-20) Bonespear Field"]),
    "Tidebreaker": ("351", [], ["Grants Skill: Level (1-20) Anchor Drop",
                                "Trigger Anchor Drop Skill when you Heavy Stun Rare and Unique Enemies"]),
    "Titanrot Cataphract": ("353", [], ["Grants Skill: Level (1-20) Stone Ward", "Cannot be Light Stunned"]),
}
_TAGS = re.compile(r"^((?:\{[^}]*\})*)(.*)$")


def _key(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip()).lower()


def unique_lines_10(unique: dict) -> dict:
    """A unique with the lines above under the 1.0 rules; 0.5, or a unique not listed: as it is."""
    from builder import rules10

    row = UNIQUE_LINES_10.get(unique.get("name"))
    if row is None or not rules10.on() or not unique.get("raw"):
        return unique
    _, swaps, added = row
    table = {_key(old): new for old, new in swaps}
    lines = unique["raw"].split("\n")
    while lines and not lines[-1].strip():
        lines.pop()
    out = []
    for line in lines:
        tags, text = _TAGS.match(line).groups()
        key = _key(text)
        if key in table:
            if table[key] is not None:
                out.append(tags + table[key])
            continue
        out.append(line)
    have = {_key(_TAGS.match(line).group(2)) for line in out}
    out += [line for line in added if _key(line) not in have]
    return {**unique, "raw": "\n".join(out) + "\n"}


def ignored_lines() -> dict[str, frozenset[str]]:
    """{unique name: the lines above PoB ignores} (coverage.tool_unique_gaps takes them in), so the audit names each one
    and a ledger stand-in can apply: PoB's gaps.json rows hold these uniques' 0.5 text only. Read whatever the rules (under
    0.5 no text holds them), as tool_unique_gaps reads a replacing entry's 1.0 lines."""
    from builder.ledger.coverage import _unique_gaps_of

    rows = [{"name": name, "raw": "\n".join([name, "-"] + [new for _, new in swaps if new] + added)}
            for name, (_, swaps, added) in UNIQUE_LINES_10.items()]
    return _unique_gaps_of(rows)
