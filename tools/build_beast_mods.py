"""Build builder/data/beast_mods.json: the monster modifiers a tamed Rare Beast (Tame Beast) or bound Rare Undead (His
Grave Command) can keep, and which Beast / Undead can roll each (BEAST1; design scratch/manager/BEAST_MODS_DESIGN.md,
research R79-3 / R79-4). Generated from the game files, never hand-typed.

Sources (game build 26650308):
- data/game-26650308/tables: Mods.json (Domain 3 = MONSTER; GenerationType 1 = PREFIX, 2 = SUFFIX), Stats.json, Tags.json, ModType.json (each mod's
  label: its ModType id in words, as Mods' Name is "TBD" on most prefixes).
- MonsterVarieties.json: RESEARCH80's export of 1 Dec 2026 (scratch/research80/gf1, the fixed export: 2,794 rows; its
  Tags and MonsterType columns are identical to research64's 26 Nov copy, checked row by row). MonsterTypes.json:
  RESEARCH79's export (scratch/research79/gf1). BuffTemplates / BuffDefinitions: RESEARCH76's (scratch/research76/gf2).
  These export folders are scratch (not committed), so the output is.

A mod is KEEPABLE when its PlayerMonster<id> twin exists (R79-3 (b): the game's built-in way to carry a monster mod onto a
player-owned monster, MEDIUM-HIGH; the 4 affixes with no twin are listed as not kept, UNVERIFIED). The twin's stats,
buff and object file are what the companion carries (the values match the monster's: R79-3, all 91 pairs checked).

KIND (how the tool can count it):
- "stat": the twin's stats act on the beast itself, no buff and no object file (read by models.BEAST_STAT_LINES).
- "ally_aura": the twin's buff template has a definition whose text names Allies (the player and the player's other
  minions within its AuraRadius; R79-3 (c), MEDIUM).
- "ground" (BEAST2): the twin's daemon lays Shocked Ground whose magnitude, duration and trigger are in the game data
  (shocked_ground_base_magnitude_override on the daemon's skill): "periodic" off its 10 s skill (Electrocuting: poe2db's
  plate for the mod AND its player twin is "Periodically unleashes Lightning"; the on-death ground is the separate MINION
  mod's, ArchnemesisMinionMod -> MonsterShockedGroundOnDeathMinion1) or "move" (Trail of Lightning: "leaves a trail of
  Shocked Ground as they move", KeywordPopups).
- "enemy_aura" (BEAST2): a debuff on Enemies within its radius whose stats are on the twin (Temporal Bubble).
- "self_buff" (BEAST2): the game text (KeywordPopups) gives the buff's numbers though its object file holds no stat
  (Frenzied: "Enraged" / "Periodically Enrages").
- "object": the effect lives in an object file (MonsterMetadata), or its stats only drive one (the stat ids listed in
  OBJECT_STATS), or a hostile aura whose twin carries no buff: not read, scored 0 with a "not read (object file)" note.
- "reported": players report it does nothing on a companion (GGG forum 3868463, Oct 2025, user reports, UNVERIFIED):
  counted per its data, with a row saying so.

Eligibility: a monster's spawn tags are its MonsterVarieties Tags plus its MonsterTypes Tags and its MonsterCategories Tag (MEDIUM: the union; the game
rolls a Rare's mods against them as an item's against its base's tags), plus "rare" for a Rare (and "boss" where the
variety carries it). A mod's first spawn tag that the monster has decides (weight 0 bars it), as for items; "default"
matches every monster. All weights are 0 or 1 (R79-3 (a), HIGH), so every eligible mod is equally likely.

Run: python tools/build_beast_mods.py [MonsterVarieties dir] [MonsterTypes dir] [BuffTemplates dir]
"""
from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GAME = ROOT / "data" / "game-26650308" / "tables"
SCRATCH = Path(r"C:\PROJECTS\PoE2 Builder\scratch")
VARIETIES = SCRATCH / "research80" / "gf1" / "tables"
TYPES = SCRATCH / "research79" / "gf1" / "tables"
BUFFS = SCRATCH / "research76" / "gf2" / "tables"
OUT = ROOT / "builder" / "data" / "beast_mods.json"
# (turn 2) each species' areas (WorldAreas id, name, level) from RESEARCH80's table, built from the full WorldAreas /
# MonsterPacks export (scratch/research80/gf7; R80-4): which species live in campaign areas, where Respawn at Checkpoint
# re-rolls a Rare (R80-2, MEDIUM-HIGH; not in maps, 0.2.0e).
AREAS = SCRATCH / "manager" / "research" / "beast-tags-r80.json"
MAP_LEVEL = 65  # (waystone maps open at area level 65: an area below it is a campaign area)

# Monster categories (MonsterCategories, R79-3 (d)): 4 = Beast. Undead's index is read from the table by its Id.
# poe2db's Monster Modifiers page (BEAST2, saved 1 Dec 2026): each mod's plate text, where KeywordPopups has no entry.
POE2DB = SCRATCH / "beast2" / "poe2db_Monster_Modifiers_1dec.html"
# Mods whose buff's numbers are in their KeywordPopups text: (stat, the text's pattern).
TEXT_STATS = (("damage_+%", r"gaining (\d+)% increased Damage"),
              ("attack_and_cast_speed_+%", r"(\d+)% increased \[SkillSpeed\|Skill\]"))
TEXT_MODS = ("MonsterPeriodicEnrage1", "MonsterPeriodicEnrage2")
TEXT_SHARE = r"for (\d+) seconds every (\d+) seconds"

# (BEAST2, R81-7; THE USER's ruling of 1 Dec 2026) the hunting setup: what makes a map's Rares more and fuller. Tablet
# mods (Mods Domain 34 with a spawn weight) and atlas passives (PassiveSkills; "[DNT]" ones are not in the game's text)
# holding these stats -> the catalog's "hunting" lists.
HUNT_STATS = {
    "map_rare_monster_modifier_cap_+": "maximum", "map_rare_monster_modifier_min_+": "minimum",
    "map_rare_monster_modifiers_chance_%": "chance", "map_rare_beast_monster_modifiers_chance_%": "beast_chance",
    "map_number_of_rare_packs_+%": "packs", "map_additional_rare_in_rare_pack_chance_+%": "extra_rare",
    "map_number_of_magic_and_rare_packs_+%_and_rare_monster_modifiers_chance_%": "rarity",
    "map_forest_additional_rogue_exiles_and_extra_rare_beasts_chance_%": "extra_beasts"}

CATEGORY_NAMES = ("Beast", "Undead")
# Stats that only drive an object-file or AI behaviour (no player-side reading): their mods are "object".
OBJECT_STATS = frozenset({
    "retaliation_godmode_ghost_duration_ms", "corpse_cannot_be_destroyed", "cannot_be_dominated",  # Last Gasp
    "monster_allies_cannot_take_damage_pulse_owner",  # Immune Aura (its pulse is an object's)
    "ignore_cannot_be_damaged_by_enemies",  # Ethereal / Abyss immune (a proximity shield)
    "grant_actor_scale_+%_to_aura_owner_on_death", "grant_attack_speed_+%_to_aura_owner_on_death",
    "grant_damage_reduction_%_to_aura_owner_on_death", "soul_is_consumed_on_death",  # Soul Eater / Pit Splitting
    "damage_removed_from_pack_minions_before_life_or_es_%",  # minions take damage first (its pack)
    "cannot_recover_life_or_energy_shield_above_%", "generate_x_charges_for_any_flask_per_minute",  # hostile auras
    "cannot_be_damaged_by_things_outside_radius",
})
# Players report these do nothing on a companion (GGG forum 3868463, Oct 2025: "Powerful Minions, Reviving Minions,
# damage taken from minions first, Lightning Mirage ... dont actually work"; 3757352, Apr 2025: "no minion modifiers I
# have tried so far seemed to have any effect"). User reports: UNVERIFIED.
REPORTED = {
    "MonsterStrongerMinions1": "Powerful Minions", "MonsterRevivesMinions1": "Reviving Minions",
    "MonsterRevivesMinions2": "Reviving Minions", "MonsterMinionsTakeLifeInstead1": "minions take damage first",
    "MonsterLightningMirage1": "Lightning Mirage", "MonsterLightningMirage2": "Lightning Mirage",
}
REPORTED_SOURCE = "GGG forum 3868463 (Oct 2025) and 3757352 (Apr 2025), user reports (UNVERIFIED)"


def _v(x):
    if isinstance(x, str) and x[:1] in "[(":
        return ast.literal_eval(x)
    return x


def _int(x):
    try:
        return int(x)
    except (TypeError, ValueError):
        return None


def _load(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8"))


def _stats(row: dict, stats: list[dict]) -> dict[str, float]:
    out = {}
    for k in range(1, 9):
        sid = _int(row.get(f"Stat{k}"))
        if sid is None:
            continue
        lo, hi = _v(row.get(f"Stat{k}Value") or "[0, 0]")
        out[stats[sid]["Id"]] = hi if lo == hi else [lo, hi]
    return out


def poe2db_plates(path: Path = POE2DB) -> dict[str, str]:
    """{mod id: the plate text} from poe2db's saved page ({} without it)."""
    if not path.exists():
        return {}
    import html
    text, out = path.read_text(encoding="utf-8", errors="replace"), {}
    pattern = r'<div class="strong">((?:(?!class="strong").)*?)</div><i data-hover="[?]s=Data%5CMods%2F(\w+)"'
    for m in re.finditer(pattern, text, re.S):
        out.setdefault(m.group(2), html.unescape(re.sub(r"<[^>]+>", "", m.group(1))).strip())
    return out


def build(varieties_dir: Path = VARIETIES, types_dir: Path = TYPES, buffs_dir: Path = BUFFS) -> dict:
    mods, stats, tags = _load(GAME / "Mods.json"), _load(GAME / "Stats.json"), _load(GAME / "Tags.json")
    templates, definitions = _load(buffs_dir / "BuffTemplates.json"), _load(buffs_dir / "BuffDefinitions.json")
    tag = [t["Id"] for t in tags]
    modtypes = _load(GAME / "ModType.json")
    family_ids = [f["Id"] for f in _load(GAME / "ModFamily.json")]

    def label(row: dict) -> str:  # (Mods' Name is "TBD" on most prefixes: the ModType id in words, "Always Shock")
        t = _int(row.get("ModType"))
        words = re.sub(r"^(MonsterMod|Monster)", "", re.sub(r"^MonsterMod", "", modtypes[t]["Name"])) if t is not None else row["Id"]
        return re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Za-z])(?=[0-9])", " ", words).strip()
    by_id = {m["Id"]: m for m in mods}
    varieties = {v["Id"]: v for v in _load(varieties_dir / "MonsterVarieties.json")}
    effects, sets, levels = (_load(GAME / f"{t}.json") for t in ("GrantedEffects", "GrantedEffectStatSets",
                                                                  "GrantedEffectsPerLevel"))
    cooldowns: dict[int, int] = {}
    for r in levels:
        cooldowns[r["GrantedEffect"]] = max(cooldowns.get(r["GrantedEffect"], 0), _int(r.get("Cooldown")) or 0)
    popups = {k["Id"]: (k.get("Term") or "", k.get("Definition") or "") for k in _load(GAME / "KeywordPopups.json")}
    plates = poe2db_plates()

    def daemon(path: str) -> list[dict]:  # (the helper monster's skills: id, cooldown s, constant stats)
        out = []
        for g in _v((varieties.get(path) or {}).get("GrantedEffects") or []):
            e = effects[g]
            s = sets[e["StatSet"]] if _int(e.get("StatSet")) is not None else {}
            out.append({"skill": e["Id"], "cooldown": cooldowns.get(g, 0) / 1000,
                        "stats": {stats[x]["Id"]: v for x, v in zip(s.get("ConstantStats") or [],
                                                                    s.get("ConstantStatsValues") or [])}})
        return out

    def shocked_ground(skills: list[dict]) -> dict | None:
        lays = next((s for s in skills if "shocked_ground_base_magnitude_override" in s["stats"]), None)
        if lays is None:
            return None
        every = max((s["cooldown"] for s in skills), default=0.0)
        return {"type": "Shocked", "seconds": lays["stats"]["base_skill_effect_duration"] / 1000, "every": every,
                "magnitude": lays["stats"]["shocked_ground_base_magnitude_override"],
                "trigger": "periodic" if every > 0 else "move", "skill": lays["skill"]}

    def buff(row: dict) -> dict | None:
        t = _int(row.get("BuffTemplate"))
        if t is None:
            return None
        tpl = templates[t]
        d = _int(tpl.get("BuffDefinition"))
        definition = definitions[d] if d is not None else {}
        return {"template": tpl["Id"], "definition": definition.get("Id"), "name": definition.get("Name") or "",
                "text": definition.get("Description") or "", "radius": _int(tpl.get("AuraRadius")) or 0,
                "stats": [stats[s]["Id"] for s in _v(tpl.get("Stats") or "[]")]}

    catalog, unkept = {}, []
    for m in mods:
        if _int(m.get("Domain")) != 3 or _int(m.get("GenerationType")) not in (1, 2) or m["Id"].startswith("PlayerMonster"):
            continue
        twin = by_id.get("Player" + m["Id"])  # (Monster<x> -> PlayerMonster<x>)
        spawn = [[tag[t], w] for t, w in zip(_v(m["SpawnWeight_Tags"]), _v(m["SpawnWeight_Values"]))]
        entry = {"name": m.get("Name") or "", "label": label(m), "affix": "prefix" if _int(m["GenerationType"]) == 1 else "suffix",
                 "spawn": spawn, "level": [_int(m.get("Level")) or 1, _int(m.get("MaxLevel")) or 100],
                 "families": [family_ids[f] for f in _v(m.get("Families") or "[]")],
                 "stats": _stats(m, stats), "object": m.get("MonsterMetadata") or "",
                 "plate": popups.get(m["Id"], ("",))[0] or plates.get("Player" + m["Id"]) or plates.get(m["Id"]) or ""}
        if twin is None:
            unkept.append({"id": m["Id"], **entry,
                           "why": "no PlayerMonster twin: not kept or does nothing (R79-3 (b), UNVERIFIED)"})
            continue
        own = _stats(twin, stats)
        aura = buff(twin)
        obj = twin.get("MonsterMetadata") or ""
        skills = daemon(obj) if obj else []
        ground = shocked_ground(skills)
        text = popups.get(m["Id"], ("", ""))[1]
        extra: dict = {}
        if m["Id"] in REPORTED:
            kind, basis = "reported", f"players report {REPORTED[m['Id']]} does nothing on a companion ({REPORTED_SOURCE})"
        elif aura and "allies" in (aura["text"] + " " + aura["name"]).lower():
            kind, basis = "ally_aura", f"buff {aura['template']}: \"{aura['text'] or aura['name']}\" (radius {aura['radius']})"
        elif ground and (ground["trigger"] == "periodic" or "as they move" in text):
            kind, extra = "ground", {"ground": ground}
            basis = (f"its player twin's helper monster ({obj}) lays Shocked Ground ({ground['skill']}): "
                     f"{ground['magnitude']:g}% Shock, {ground['seconds']:g} s, "
                     + (f"every {ground['every']:g} s (its own skill's cooldown; poe2db's plate: "
                        f"\"{entry['plate']}\")" if ground["trigger"] == "periodic" else f"\"{text}\""))
        elif m["Id"] in TEXT_MODS:
            kind = "self_buff"
            values = {sid: float(g.group(1)) for sid, pat in TEXT_STATS if (g := re.search(pat, text))}
            share = re.search(TEXT_SHARE, text)
            extra = {"text_stats": values, "text_share": int(share.group(1)) / int(share.group(2)) if share else 1.0}
            basis = f"KeywordPopups: \"{text}\""
        elif aura and "debuff_time_passed_+%" in own:
            kind = "enemy_aura"
            basis = f"buff {aura['template']} on Enemies (radius {aura['radius']}); KeywordPopups: \"{text}\""
        elif obj or not own or set(own) & OBJECT_STATS or aura:
            kind = "object"
            basis = (f"object file {obj}" if obj else "its stats drive an object / AI behaviour" if own
                     else "no stats on the twin: its effect lives in an object file")
            if aura:
                basis += f"; buff {aura['template']} \"{aura['text'] or aura['name']}\" (whom it reaches: UNVERIFIED)"
        else:
            kind, basis = "stat", "the twin's stats act on the beast itself"
        catalog[m["Id"]] = {**entry, "twin": twin["Id"], "twin_stats": own, "buff": aura, "twin_object": obj,
                            "kind": kind, "basis": basis, "daemon": skills, **extra}

    category_rows = _load(types_dir / "MonsterCategories.json")
    want = {k: c["Name"] for k, c in enumerate(category_rows) if c.get("Name") in CATEGORY_NAMES}
    category_tag = {k: tag[_int(c["Tag"])] for k, c in enumerate(category_rows) if _int(c.get("Tag")) is not None}
    mtypes = _load(types_dir / "MonsterTypes.json")
    monsters = {}
    for v in varieties.values():
        cat = _int(v.get("MonsterCategory"))
        if cat not in want:
            continue
        own = [tag[t] for t in _v(v.get("Tags") or "[]")]
        t = _int(v.get("MonsterType"))
        type_tags = [tag[x] for x in _v(mtypes[t].get("Tags") or "[]")] if t is not None and t < len(mtypes) else []
        monsters[v["Id"]] = {"name": v.get("Name") or "", "category": want[cat],
                             "tags": sorted(set(own) | set(type_tags) | ({category_tag[cat]} if cat in category_tag else set())),
                             "boss_bar": str(v.get("BossHealthBar")) == "True",
                             "speed": (_int(v.get("MovementSpeed")) or 0) / 10}
    areas = {x["id"]: x.get("areas") or [] for x in json.loads(AREAS.read_text(encoding="utf-8"))["species"]}         if AREAS.exists() else {}
    for mid, m in monsters.items():
        places = areas.get(mid, [])
        m["campaign_areas"] = sorted({a[1] for a in places if (a[2] or 0) < MAP_LEVEL})  # ([id, name, level])
    hunting: dict[str, list] = {k: [] for k in HUNT_STATS.values()}
    for m in mods:
        if _int(m.get("Domain")) == 34 and any(_v(m.get("SpawnWeight_Values") or "[]")):
            for sid, value in _stats(m, stats).items():
                if sid in HUNT_STATS:
                    hunting[HUNT_STATS[sid]].append({"name": m["Name"], "value": value, "kind": "tablet", "count": 1})
    for p in _load(GAME / "PassiveSkills.json"):
        for k, sid in enumerate(_v(p.get("Stats") or "[]"), 1):
            key = HUNT_STATS.get(stats[sid]["Id"])
            if key and not (p.get("Name") or "").startswith("[DNT]"):
                value = p.get(f"Stat{k}Value")
                same = next((x for x in hunting[key] if x["kind"] == "atlas" and x["name"] == p["Name"]
                             and x["value"] == value), None)
                if same:
                    same["count"] += 1
                else:
                    hunting[key].append({"name": p["Name"], "value": value, "kind": "atlas", "count": 1})
    return {"hunting": hunting, "source": {"game": "26650308", "areas": str(AREAS), "MonsterVarieties": str(varieties_dir), "MonsterTypes": str(types_dir),
                       "BuffTemplates": str(buffs_dir)},
            "mods": catalog, "not_kept": unkept, "monsters": monsters}


def main(argv: list[str]) -> None:
    dirs = [Path(a) for a in argv[1:4]]
    data = build(*dirs)
    OUT.write_text(json.dumps(data, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    kinds: dict[str, int] = {}
    for m in data["mods"].values():
        kinds[m["kind"]] = kinds.get(m["kind"], 0) + 1
    print(f"{len(data['mods'])} keepable, {len(data['not_kept'])} not kept, kinds {kinds}, "
          f"{len(data['monsters'])} Beast / Undead varieties -> {OUT}")


if __name__ == "__main__":
    main(sys.argv)
