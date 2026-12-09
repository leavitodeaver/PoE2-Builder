"""Build builder/data/cultivated.json: which uniques the Vaal Cultivation Orb works on and each one's outcomes (CULT1).

Sources, in the project's order:
- The game files (build 26476662): Mods.json's 204 'UniqueMutatedVaal*' rows with GenerationType 3 are the outcome mods
  (their stats and ranges); Incursion2MutatedUniqueModsClient's one row ('OriginalMods', 242 mods) lists the unique mods
  an orb may replace; Incursion2Crafting's 'Mutate Unique' row is the orb ("Replaces up to 2 modifiers on a [Corrupted]
  [UniqueCulture|Vaal Unique]"). The client files carry no outcome weights (the 204 rows' SpawnWeight lists are empty)
  and do not say which unique gets which outcome (that pairing is server-side).
- poe2db's Vaal Cultivation Orb page (CurrencyIncursionMutateUnique, saved 14 Nov 2026 by AUDIT32): "Cultivated
  Uniques /48", each with its explicit lines and its outcome lines. Its outcome texts are matched to the game's mods
  by text and range; poe2db's ranges lose to the game's where they differ (written down in "conflicts").
- PoB (vendor/PathOfBuilding-PoE2): ModItemExclusive.lua's text for each outcome mod (the text our item text uses),
  and data/pob-*/coverage.json (bridge.auditCoverage, a real engine run) for whether PoB parses each line whole.

Run: python tools/build_cultivated.py <poe2db vco.html> <export dir holding Incursion2MutatedUniqueModsClient.json>
         [--game data/game-<build>] [--pob data/pob-<commit>]
(R10 REL1) --game defaults to the newest data/game-* export (the first build used 26476662), --pob to the pinned PoB's
data folder (builder.data.data_dir(); the first build used pob-bb52d6b368): after a new game or PoB build, pass nothing
or the folder you want.
"""
from __future__ import annotations

import html as H
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
POB = ROOT / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data" / "ModItemExclusive.lua"
OUT = ROOT / "builder" / "data" / "cultivated.json"


def game_tables(arg: str | None = None) -> Path:
    """(R10 REL1, 11 Dec readiness) The game export's tables folder: --game <data/game-<build> or its tables>, else the
    newest data/game-<build>/tables holding Mods.json (by build number)."""
    if arg:
        folder = Path(arg)
        return folder / "tables" if (folder / "tables").is_dir() else folder
    found = [p for p in (ROOT / "data").glob("game-*/tables") if (p / "Mods.json").exists()]
    found.sort(key=lambda p: int(p.parent.name.split("-", 1)[1]) if p.parent.name.split("-", 1)[1].isdigit() else -1)
    if not found:
        raise SystemExit("no data/game-*/tables export (python -m builder.data.gamefiles)")
    return found[-1]


def take_flag(argv: list[str], flag: str) -> str | None:
    """Removes `flag <value>` (or `flag=<value>`) from argv and returns the value (None without it)."""
    for i, a in enumerate(argv):
        if a == flag and i + 1 < len(argv):
            value = argv[i + 1]
            del argv[i:i + 2]
            return value
        if a.startswith(flag + "="):
            del argv[i]
            return a.split("=", 1)[1]
    return None


def pob_data(arg: str | None = None) -> Path:
    """(R10 REL1) The PoB data folder holding coverage.json: --pob <data/pob-<commit>>, else the pinned PoB's."""
    if arg:
        return Path(arg)
    sys.path.insert(0, str(ROOT))
    from builder.data import data_dir

    return data_dir()


GAME: Path = Path()  # set by main() (game_tables)
COVERAGE: Path = Path()  # set by main() (pob_data)

# poe2db outcome texts its page renders differently from PoB's text of the same game mod (checked by stat id).
OUTCOME_BY_HAND = {
    ("Rise of the Phoenix", "Burning Enemies you kill"): "UniqueMutatedVaalBurningEnemiesExplodeChance",
    ("Drillneck", "Arrows Pierce 1 additional"): "UniqueMutatedVaalAdditionalArrowPierce",
    ("Flesh Crucible", "Random 1 Keystone"): "UniqueMutatedVaalRandomKeystoneFromTable",
    # The Adorned's "(-30-30) to maximum Energy Shield": the one game mod with that range (base_maximum_energy_shield
    # -30..30); the other '+X to maximum Energy Shield' outcomes have other ranges.
    ("The Adorned", "(-30-30) to maximum Energy Shield"): "UniqueMutatedVaalIncreasedEnergyShieldForJewel",
}
# Unique lines whose poe2db text lost spaces or carries markers ('ofyour', 'Liferathpith surge [1]'), paired by meaning
# with the replaceable game mod (each id is checked to be in OriginalMods below).
LINE_BY_HAND = {
    ("Bloodbarrier", "Inflict Corrupted Blood"): "UniqueApplyCorruptedBloodOnBlock1",
    ("Rathpith Globe", "Non-Channelling Spells cost"): "UniqueNonChannellingSpellLifeCost1",
    ("Rathpith Globe", "Non-Channelling Spells deal"): "UniqueNonChannellingSpellDamage1",
    ("Rathpith Globe", "Non-Channelling Spells have 3% increased Critical"): "UniqueNonChannellingSpellCriticalChance1",
    ("The Adorned", "(0-150)% increased Effect of Jewel"): "CorruptedMagicJewelModEffectUnique__1",
    ("Flesh Crucible", "Random 1 Keystone"): "UniqueRandomKeystoneFromTable1",
    ("The Flesh Poppet", "Copy a random Modifier"): "UniqueGainAModifierFromEachEnemyInPresenceOnShapeshift1",
}
# poe2wiki's 5 lines the orb can't replace (AUDIT33 A33-14), checked against the game's OriginalMods in the data
WIKI_UNREPLACEABLE = {
    "Atziri's Contempt": "UniqueSpearsInflictBloodstoneLanceOnHit1",
    "Atziri's Splendour": "UniqueOnlySocketSoulCores1",
    "Mask of the Stitched Demon": "UniqueCannotGainEnergyShield1",
    "The Vertex": "UniqueLocalNoAttributeRequirements1",
    "Quecholli": "UniqueLocalNoCriticalStrikeMultiplier1",
}
# Outcomes PoB reads by their text in Classes/Item.lua rather than through its modifier parser, so coverage.json (which
# parses lines alone) calls them unsupported: Item.lua 1280 matches "^this item gains bonuses from socketed soul cores as
# though it was also a? ?(.+)$" and 1527 applies a socketed Soul Core's mod for that slot too (COV28's correction, 14 Nov;
# probed: tests/test_cultivated.py's real-engine Soul Core test)
READ_BY_ITEM = {
    f"UniqueMutatedVaalLocalSoulCoreAlsoGainBenefitsFrom{slot}": "Item.lua 1280 / 1527 (socketedSoulCoreTypes), by text"
    for slot in ("Boots", "Gloves", "Helmet")
}
# Outcomes the search must not offer as a fixed line, with why (never dropped silently: they stay in the data).
NOT_OFFERED = {
    "UniqueMutatedVaalRandomKeystoneFromTable": "grants one of 33 random keystones (stat local_additional_vivisection_"
    "random_keystone_index 1-33): which keystone is decided per item, and PoB reads the line '(1-33)' as nothing; "
    "offering it needs one variant per keystone (CULT follow-up)",
}
# Fate of the Vaal outcome changes in 0.5.0's notes, against the game files (the game files win; both written down).
CONFLICTS = [
    {"unique": "Hateforge", "mod": "UniqueMutatedVaalMaximumRagePerGlorySkillUsed",
     "game": "+(8-10) maximum Rage if you've used a Skill that Requires Glory in the past 20 seconds (Mods.json, "
             "build 26476662; poe2db agrees)",
     "patch_notes": "0.5.0: 'can now roll +16-30 maximum Rage if you've used a Skill that Requires Glory in the past "
                    "20 seconds'",
     "used": "the game files' 8-10 (the lower number: no overcount if the notes are right about a later server value)",
     "audit": "AUDIT33 A33-15 (14 Nov 2026): +8-10 is what the game rolls (game files, poe2db, poe2wiki, and a 3 Jun 2026 "
              "forum bug report showing a real item at +(8-10)); the 0.5.0 note's +16-30 was never applied. Recheck at the "
              "next patch or game-files export: if GGG applies 16-30, this becomes an UNDERCOUNT"},
]


def text(s: str) -> str:
    s = re.sub(r'<span class="ndash">.*?</span>', "-", s)
    return re.sub(r"\s+", " ", H.unescape(re.sub(r"<[^>]+>", "", s))).strip()


def poe2db_cards(page: str) -> dict:
    a = page.find('id="CultivatedUniques"')
    b = page.find('id="CultivatedMods"')
    out = {}
    for card in page[a:b].split('<div class="flex-grow-1 ms-2">')[1:]:
        name = text(re.match(r'\s*<(span|a) class="UniqueItems UniqueItem"[^>]*>(.*?)</\1>', card).group(2))
        cut = card.find("mutatedMods")
        out[name] = {
            "lines": [text(x) for x in re.findall(r'<div class="explicitMod">(.*?)</div>', card[:cut])],
            "outcomes": [text(x) for x in re.findall(r'<div class="poe2 mutatedMod"><div>(.*?)</div></div>', card[cut:])],
        }
    return out


def exact(s: str) -> str:
    s = s.replace("—", "-").replace("Skillscontaining", "Skills containing").replace("atenth", "a tenth")
    return re.sub(r"\s+", " ", s).strip().lower()


def loose(s: str) -> str:
    return re.sub(r"[+-]?\(?-?[\d.]+(?:-+[\d.]+)?\)?", "#", exact(s))


def main(vco_html: str, export_dir: str, game: str | None = None, pob_dir: str | None = None) -> None:
    global GAME, COVERAGE
    GAME, COVERAGE = game_tables(game), pob_data(pob_dir) / "coverage.json"
    print(f"game tables {GAME}; PoB coverage {COVERAGE}")
    mods = json.loads((GAME / "Mods.json").read_text(encoding="utf-8"))
    stats = json.loads((GAME / "Stats.json").read_text(encoding="utf-8"))
    by_id = {r["Id"]: r for r in mods}
    replaceable = {mods[i]["Id"] for i in json.loads(
        (Path(export_dir) / "Incursion2MutatedUniqueModsClient.json").read_text(encoding="utf-8"))[0]["Mods"]}
    outcome_rows = [r for r in mods if "Mutated" in r["Id"] and r["GenerationType"] == 3]
    pob_src = POB.read_text(encoding="utf-8")
    pob = {m.group(1): [x.replace("\\n", " ") for x in re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(2))]
           for m in re.finditer(r'\["(\w+)"\] = \{ affix = "", (.*?), statOrder', pob_src)}
    coverage = {}
    for row in json.loads(COVERAGE.read_text(encoding="utf-8"))["affixes"]:
        coverage.setdefault(row["id"], []).append((row["line"], row["supported"]))

    def stat_ranges(r: dict) -> list:
        return [[stats[r[f"Stat{i}"]]["Id"], *r[f"Stat{i}Value"]] for i in range(1, 9)
                if r.get(f"Stat{i}") is not None and r.get(f"Stat{i}Value")]

    by_text: dict[str, list] = {}
    for r in outcome_rows:
        if r["Id"] in pob:
            by_text.setdefault(loose(" ".join(pob[r["Id"]])), []).append(r)
    orig_by_text: dict[str, list] = {}
    for oid in replaceable:
        for line in pob.get(oid, []):
            orig_by_text.setdefault(loose(line), []).append(oid)

    cards = poe2db_cards(Path(vco_html).read_text(encoding="utf-8", errors="replace"))
    uniques, problems = {}, []
    for name, card in cards.items():
        outcomes = []
        for o in card["outcomes"]:
            mod_id = next((v for (u, start), v in OUTCOME_BY_HAND.items() if u == name and o.startswith(start)), None)
            if mod_id is None:
                cands = by_text.get(loose(o), [])
                pick = [c for c in cands if exact(" ".join(pob[c["Id"]])) == exact(o)] if len(cands) > 1 else cands
                if len({json.dumps(stat_ranges(c)) for c in pick}) == 1:
                    pick = pick[:1]  # same stats and ranges: the same outcome
                if len(pick) != 1:
                    problems.append((name, o, [c["Id"] for c in cands]))
                    continue
                mod_id = pick[0]["Id"]
            row = by_id[mod_id]
            lines = pob.get(mod_id, [])
            covered = coverage.get(mod_id, [])
            outcomes.append({
                "mod": mod_id,
                "lines": lines,
                "stats": stat_ranges(row),
                "pob_reads": mod_id in READ_BY_ITEM or (bool(covered) and all(ok for _, ok in covered)),
                "pob_unread_lines": [] if mod_id in READ_BY_ITEM else [line for line, ok in covered if not ok],
                **({"pob_reads_how": READ_BY_ITEM[mod_id]} if mod_id in READ_BY_ITEM else {}),
                **({"not_offered": NOT_OFFERED[mod_id]} if mod_id in NOT_OFFERED else {}),
            })
        lines = []
        for line in card["lines"]:
            ids = sorted(orig_by_text.get(loose(line), []))
            hand = next((v for (u, start), v in LINE_BY_HAND.items() if u == name and line.startswith(start)), None)
            if hand is not None:
                if hand not in replaceable:
                    raise SystemExit(f"{name}: {hand} is not in the game's OriginalMods")
                ids = [hand]
            lines.append({"text": line, "replaceable": bool(ids)})
        uniques[name] = {"lines": lines, "outcomes": outcomes}
    if problems:
        raise SystemExit(f"outcomes not matched to one game mod: {problems}")
    used = {o["mod"] for u in uniques.values() for o in u["outcomes"]}
    data = {
        "_about": {
            "what": "Vaal Cultivation Orb outcomes ('Cultivated' uniques; the game files say 'Mutated'): the orb "
                    "'Replaces up to 2 modifiers on a [Corrupted] [UniqueCulture|Vaal Unique]' (Incursion2Crafting, "
                    "Mutate Unique). Added in 0.4.0 (Fate of the Vaal), core since 0.5.0 (patch notes 0.5.0 line 173).",
            "sources": f"game files build {GAME.parent.name.split('-', 1)[-1]} (Mods.json GenerationType 3 "
                       "'UniqueMutatedVaal*'; Incursion2MutatedUniqueModsClient 'OriginalMods'); poe2db Vaal Cultivation "
                       "Orb page (48 uniques, saved 14 Nov 2026); PoB ModItemExclusive.lua text; "
                       f"data/{COVERAGE.parent.name}/coverage.json",
            "weights": "UNVERIFIED: the client files carry no outcome weights (the 204 rows' SpawnWeight lists are "
                       "empty) and poe2db shows none; how many lines are replaced (1 or 2) and which line goes is random "
                       "(poe2db's wiki text: 'The modifier that gets replaced on the unique are random'), odds unknown.",
            "replaceable": "a line's 'replaceable' is true when its text matches one of the game's 242 OriginalMods; "
                           "false means only that the text did not match (UNVERIFIED, not 'cannot be replaced')",
            "conflicts": CONFLICTS,
            "unreplaceable_per_wiki": {
                "source": "poe2wiki's Cultivated unique page (AUDIT33 A33-14): 5 lines the orb can't replace",
                "lines": {u: {"mod": m, "in_game_OriginalMods": m in replaceable} for u, m in WIKI_UNREPLACEABLE.items()},
                "note": "4 of 5 are not in the game's OriginalMods and not on poe2db's list: the search never drops them. "
                        "The Vertex's attribute-requirement lines ARE in OriginalMods, and the newest patch entry on them, "
                        "0.4.0b, 'Fixed a bug where the attribute requirement modifiers on The Vertex Unique Helmet could "
                        "not be modified by a Vaal Cultivation Orb': the game files and the patch notes win over the wiki, "
                        "so the search may drop them (AUDIT34 A34-10)"},
            "original_lines": sorted({" ".join(pob[m]) for m in replaceable if m in pob}),
            "outcome_mods_in_game_files": len(outcome_rows),
            "outcome_mods_on_listed_uniques": len(used),
            "outcome_mods_on_no_listed_unique": sorted(r["Id"] for r in outcome_rows if r["Id"] not in used),
        },
        "uniques": uniques,
    }
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(uniques)} uniques, {sum(len(u['outcomes']) for u in uniques.values())} outcomes, "
          f"{len(used)} distinct mods -> {OUT}")


if __name__ == "__main__":
    args = sys.argv[1:]
    game_arg, pob_arg = take_flag(args, "--game"), take_flag(args, "--pob")
    main(*args[:2], game=game_arg, pob_dir=pob_arg)
