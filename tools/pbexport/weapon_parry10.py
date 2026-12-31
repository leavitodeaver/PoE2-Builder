"""(PBEXPORT9; ITEMS26's routed UNDERCOUNT) The game's WEAPON Parry skills, written as a Lua table for
engine/data10_patch.lua to add to PoB's 1.0 data when it loads (no PoB file and no overlay file is changed).

    python -X utf8 tools/pbexport/weapon_parry10.py --game data/game-27464856 [--out engine/data10_parry.lua]

Why: 1.0's Flourished / Balanced Longsword carry SwordImplicitGrantsTwoHandParry1 (local_grants_skill_parry_two_handed_
sword) and the Parrying Dagger DaggerImplicitGrantsOffHandParry1 (local_grants_skill_parry_dagger_if_offhand) (checked:
every Stats id with "parry" and every Mods row carrying one, game 27464856: these two mods are the only rows with a
grant stat; poe2db's cards show "Grants Skill: Parry", ITEMS26). The game's GrantedEffects give each its own Parry:
ParrySwordTwoHandPlayer (set 606) and ParryDaggerPlayer (605); PoB's 1.0 export has only the buckler's ParryPlayer
(602), whose set is a shieldAttack (CalcActiveSkill 500: "This skill requires a Shield"), so a weapon's granted Parry
was DISABLED (ITEMS26's POE2T31666). The weapon sets differ from the buckler's (checked: the three GrantedEffects /
ActiveSkills / GrantedEffectStatSets rows, scratch/pbexport9/parry_game.py):
- their own BaseMultiplier per level (level 20: two-hand sword 1.45, dagger 0.87, buckler 1.71) and NO AttackCritChance
  (the buckler's 5%: a weapon Parry uses the weapon's own crit);
- no off_hand_{minimum,maximum}_added_physical_damage_per_5_shield_armour_and_evasion_rating (the buckler's per-level
  added damage);
- not ShieldSkill and not ReadiedSkill (no dash); the dagger's is DualWieldOnly + OnlyGrantedFromOffhand;
- their own constant stats (movement while parrying, stun threshold -20 vs -40, no dash range).

What is written per skill: the bases whose implicit carries its grant (BaseItemTypes Implicit_Mods; the bridge gives
an item on one of them this skill where PoB's "Grants Skill: Parry" gave the buckler's), the buckler skill it is built on (PoB's own ParryPlayer: its statMap, baseMods, flags and
implicit stats, which the game's sets share), the game's constant stats (replacing the buckler's), the stats to drop,
the skill types to drop, whether it stays a weapon-2 attack (the off-hand dagger: engine/bridge.lua lets it past the
shield check), and per gem level its BaseMultiplier (BaseMultiplier / 10000 + 1, as PoB's exporter writes a first set)
and crit (AttackCritChance / 100, nil when 0).
"""
from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

BUCKLER = "ParryPlayer"
BUCKLER_ONLY_STATS = ("off_hand_minimum_added_physical_damage_per_5_shield_armour_and_evasion_rating",
                      "off_hand_maximum_added_physical_damage_per_5_shield_armour_and_evasion_rating")
# skill id -> (the grant stat that gives it, whether it attacks with Weapon 2 only). None: no item grants it; the game
# grants it as a weapon pair's default skill (CharacterMeleeSkills), so its GEM is written too (PBEXPORT11, below).
WEAPON_PARRY = {
    "ParrySwordTwoHandPlayer": ("local_grants_skill_parry_two_handed_sword", False),
    "ParryDaggerPlayer": ("local_grants_skill_parry_dagger_if_offhand", True),
    "ParrySwordPlayer": (None, True),
}
# (PBEXPORT11, REFBUILD1's row: THE USER's dual-sword Parry group was dropped at load) ParrySwordPlayer, the one-hand
# sword's off-hand Parry ("Ready your Sword ...", ActiveSkills parry_sword: DualWieldOnly, OnlyGrantedFromOffhand), is
# granted by CharacterMeleeSkills (One Hand Sword + One Hand Sword, Two Hand Sword + One Hand Sword: SkillGemParrySword
# beside the default slash; KeywordPopups Sword: "Wielding a One-Handed Sword in your Off Hand grants Parry"). PoB's 1.0
# overlay lists that gem there but its Gems.lua has no such gem and its skills no such skill, so PoB resolved the pair's
# Parry to nothing and dropped a saved group holding it (gemId Metadata/Items/Gem/SkillGemParrySword). The gem written
# here (id, name, variant, from the game's SkillGems / GemEffects / BaseItemTypes) lets engine/data10_patch.lua add it.


def table(game: Path, name: str):
    d = json.loads((game / "tables" / f"{name}.json").read_text(encoding="utf-8"))
    return d if isinstance(d, list) else d["rows"]


def lua_str(s: str) -> str:
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'


def carriers_of(grant: str, stats: list, mods: list, bases: list, skill: str) -> tuple[list[str], list[str]]:
    """The Mods rows carrying the grant stat and the bases whose implicits hold one."""
    grant_index = next(i for i, r in enumerate(stats) if r["Id"] == grant)
    carriers = [m["Id"] for m in mods if grant_index in [m.get(f"Stat{k}") for k in range(1, 7)]]
    if not carriers:
        raise SystemExit(f"{skill}: no Mods row carries {grant}")
    carrier_index = {i for i, m in enumerate(mods) if m["Id"] in carriers}
    granting = sorted(b["Name"] for b in bases if carrier_index & set(b.get("Implicit_Mods") or []))
    if not granting:
        raise SystemExit(f"{skill}: no base carries {carriers}")
    return carriers, granting


def gem_of(game: Path, skill: str, effects: dict, actives: list) -> str:
    """(PBEXPORT11) The Lua `gem = { ... }` line of the skill's gem (the SkillGems row whose GemEffects grant it). `weaponPairs`: of how
    many weapon pairs it is a default skill (CharacterMeleeSkills); 0 (U393): an item alone grants it."""
    index = effects[skill]["_index"]
    gem_effects = table(game, "GemEffects")
    bases = table(game, "BaseItemTypes")
    rows = [r for r in table(game, "SkillGems") if any(gem_effects[e]["GrantedEffect"] == index for e in r["GemEffects"])]
    if len(rows) != 1:
        raise SystemExit(f"{skill}: {len(rows)} SkillGems rows grant it")
    row = rows[0]
    pairs = [r for r in table(game, "CharacterMeleeSkills") if row["_index"] in r["SkillGems"]]
    if not pairs and WEAPON_PARRY[skill][0] is None:
        raise SystemExit(f"{skill}: no CharacterMeleeSkills row grants its gem")
    base = bases[row["BaseItemType"]]
    variant = gem_effects[row["GemEffects"][0]]["Id"]
    game_id = base["Id"]
    pob_id = game_id.replace("Metadata/Items/Gem/", "Metadata/Items/Gems/")  # (PoB's Gems.lua keys: "Gems/")
    return (f"			gem = {{ id = {lua_str(pob_id)}, gameId = {lua_str(game_id)}, variantId = {lua_str(variant)}, "
            f"name = {lua_str(base['Name'])}, weaponPairs = {len(pairs)} }},")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "engine" / "data10_parry.lua")
    a = ap.parse_args()
    sets = table(a.game, "GrantedEffectStatSets")
    per = table(a.game, "GrantedEffectStatSetsPerLevel")
    stats = table(a.game, "Stats")
    types = table(a.game, "ActiveSkillType")
    actives = table(a.game, "ActiveSkills")
    mods = table(a.game, "Mods")
    bases = table(a.game, "BaseItemTypes")
    effects = {r["Id"]: r for r in table(a.game, "GrantedEffects")}
    stat_ids = {r["Id"] for r in stats}
    buckler = effects[BUCKLER]
    buckler_types = {types[t]["Id"] for t in actives[buckler["ActiveSkill"]]["ActiveSkillTypes"]}
    build = re.sub(r"\D", "", a.game.name) or "?"
    out = [f"-- (PBEXPORT9) WRITTEN by tools/pbexport/weapon_parry10.py from {a.game.name} (game build {build}): the",
           "-- game's weapon Parry skills, built on PoB's own ParryPlayer by engine/data10_patch.lua (its note).",
           "return {", f"\tbuild = {lua_str(build)},", f"\tfrom = {lua_str(BUCKLER)},", "\tskills = {"]
    for skill, (grant, off_hand) in WEAPON_PARRY.items():
        if grant is not None and grant not in stat_ids:
            raise SystemExit(f"{skill}: the game has no stat {grant}")
        gem_line = gem_of(a.game, skill, effects, actives)
        if grant is None:
            carriers, granting = [], []
        else:
            carriers, granting = carriers_of(grant, stats, mods, bases, skill)
        ge = effects[skill]
        if ge.get("AdditionalStatSets"):
            raise SystemExit(f"{skill}: more than one stat set (not written by this tool)")
        s = sets[ge["StatSet"]]
        own_types = {types[t]["Id"] for t in actives[ge["ActiveSkill"]]["ActiveSkillTypes"]}
        drop_types = sorted(buckler_types - own_types)
        add_types = sorted(own_types - buckler_types)
        rows = sorted((p for p in per if p["StatSet"] == s["_index"]), key=lambda p: p["GemLevel"])
        if any(p["AdditionalStats"] or p["FloatStats"] for p in rows):
            raise SystemExit(f"{skill}: per-level stats: not written by this tool")
        mult = ", ".join(f"[{p['GemLevel']}] = {round(p['BaseMultiplier'] / 10000 + 1, 4):g}" for p in rows)
        crit = ", ".join(f"[{p['GemLevel']}] = {p['AttackCritChance'] / 100:g}" for p in rows if p["AttackCritChance"])
        const = ", ".join(f"{{ {lua_str(stats[i]['Id'])}, {v} }}"
                          for i, v in zip(s["ConstantStats"], s["ConstantStatsValues"]))
        out += [f"\t\t[{lua_str(skill)}] = {{ file = \"other\", grant = {lua_str(grant) if grant else 'nil'}, "
                f"carriers = {{ {', '.join(lua_str(c) for c in carriers)} }},",
                gem_line,
                f"\t\t\tbases = {{ {', '.join(lua_str(b) for b in granting)} }},",
                f"\t\t\toffHand = {'true' if off_hand else 'false'},",
                f"\t\t\tconstantStats = {{ {const} }},",
                f"\t\t\tdropStats = {{ {', '.join(lua_str(x) for x in BUCKLER_ONLY_STATS)} }},",
                f"\t\t\tdropTypes = {{ {', '.join(lua_str(x) for x in drop_types)} }},",
                f"\t\t\taddTypes = {{ {', '.join(lua_str(x) for x in add_types)} }},",
                f"\t\t\tcritChance = {{ {crit} }},",
                f"\t\t\tbaseMultiplier = {{ {mult} }} }},"]
    out += ["\t},", "}", ""]
    a.out.write_text("\n".join(out), encoding="utf-8", newline="\n")
    print(f"wrote {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
