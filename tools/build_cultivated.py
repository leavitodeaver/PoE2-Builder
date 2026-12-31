"""Build which uniques the Vaal Cultivation Orb works on and each one's outcomes: builder/data/cultivated_10.json for the current
game (main_10), and builder/data/cultivated.json, 0.5's, as it was built in November (main; CULT1).

THE CURRENT GAME (FIX2, U347), after every new game build or data dump:
    python tools/build_cultivated.py current [--fetch | --page <saved page>] [--game data/game-<build>] [--data <dump folder>]
The outcomes, their numbers and the lines the orb may take come from the game export (the newest one), their words and what PoB
reads of them from the data dump the tool uses (builder.data.data_dir()), and which unique has which outcome from poe2db's page of
the orb, since the game's files don't say it (checked: Mods, Incursion2Crafting and Incursion2MutatedUniqueModsClient of 27643583).
--fetch asks poe2db once and keeps the page in scratch/poe2db_refetch/<date>/; without it the newest page kept there is read. What
the patch notes say against the page stands in NOTES_SAY. It writes nothing when an outcome of the page is no mod of the game's, or
a note in NOTES_SAY no longer fits: look, mend, run again. Then look at the diff, and at the outcomes that belong to no unique.

0.5's file. Sources, in the project's order:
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


# The current game (FIX2, U347) -------------------------------------------------------------------------------------------

OUT_10 = ROOT / "builder" / "data" / "cultivated_10.json"
PAGES = ROOT / "scratch" / "poe2db_refetch"
PAGE, URL = "vaal_cultivation_orb.html", "https://poe2db.tw/us/Vaal_Cultivation_Orb"
# Where 1.0.0's patch notes say more than poe2db's page, which keeps entries that are gone (checked: its page of 31 Dec 2026 still
# shows all four "gone").
NOTES_SAY = {
    # {unique: [outcome mods the orb can no longer give]}
    "gone": {"Atziri's Acuity": ["UniqueMutatedVaalChanceToBleed"],  # "Can no longer have the Chance to Bleed on Hit Mutated Modifier"
             "Doryani's Prototype": ["UniqueMutatedVaalLightningResistance"],  # "Can no longer gain ... lightning resistance"
             # "removed from the Vaal Cultivation Orb Pool": both "per 100 maximum Mana" outcomes
             "Rathpith Globe": ["UniqueMutatedVaalSpellCriticalChancePerMana", "UniqueMutatedVaalSpellDamagePerMana"]},
    # {unique: [outcome mods that poe2db's page doesn't show on it]}
    "new": {"Atziri's Acuity": ["UniqueMutatedVaalBleedMagnitude"]},  # "replaced with ... 30-50% increased Magnitude of Bleeding"
    # {unique: [lines the orb can't take, though the game's list has their mod]}
    "kept": {"Redflare Conduit": ["Lose all Power Charges on reaching maximum Power Charges"]},  # "can no longer remove the modifier"
    # {unique: [lines that are one modifier]}: "now count as one modifier", and one mod in the game's list
    # (UniqueNonChannellingSpellLifeCostCritAndDamagePerLife1), whose words the unique's own text in PoB doesn't have yet
    "together": {"Rathpith Globe": ["Non-Channelling Spells cost an additional 6% of your maximum Life",
                                    "Non-Channelling Spells have 1% increased Critical Hit Chance per 100 maximum Life",
                                    "Non-Channelling Spells deal 7% increased Damage per 100 maximum Life"]},
    # (the Ligurium Talisman is "now a Vaal Unique item"; its outcomes are neither on the page nor in a table we hold: UNVERIFIED)
}
# The random keystone is offered as one outcome a keystone (cultivated._keystones), never as its "(1-38)" line
NOT_OFFERED_10 = {"UniqueMutatedVaalRandomKeystoneFromTable": "names a keystone by its number: offered as one outcome a keystone "
                  "(builder/search/cultivated.py KEYSTONE_TABLE_10)"}


def plain(s: str) -> str:
    """poe2db's words and the game's compared: numbers as they are, but a range's ends in either order ("(40--40)% reduced" for
    "(-40-40)% reduced"); no spaces (its page drops some, and those between a mod's lines), no sign before a range, no markers."""
    s = re.sub(r"\[\d+,\d+\]", "", s.replace("—", "-"))
    s = re.sub(r"[+-]?\((-?[\d.]+)-(-?[\d.]+)\)", lambda m: "(%g:%g)" % tuple(sorted(map(float, m.groups()))), s)
    return re.sub(r"\s+", "", s).lower()


def saved_page(fetch: bool, page: str | None) -> Path:
    if page:
        return Path(page)
    if fetch:
        import datetime

        sys.path.insert(0, str(ROOT / "tools"))
        import refetch_poe2db_tables as refetch

        folder = PAGES / datetime.date.today().isoformat()
        refetch.fetch(folder, pages={PAGE: URL}, expect="Cultivated Uniques")
        return folder / PAGE
    kept = sorted(PAGES.glob(f"*/{PAGE}"))
    if not kept:
        raise SystemExit("no saved page of the orb: run again with --fetch, or --page <file>")
    return kept[-1]


def tables_10(tables: Path) -> tuple[dict[str, list], set[str]]:
    """({outcome mod: [[stat, low, high], ...]}, the mods of the lines the orb may take), by the game's own tables."""
    mods, stats, client = (json.loads((tables / f"{n}.json").read_text(encoding="utf-8"))
                           for n in ("Mods", "Stats", "Incursion2MutatedUniqueModsClient"))
    outcomes = {r["Id"]: [[stats[r[f"Stat{i}"]]["Id"], *r[f"Stat{i}Value"]] for i in range(1, 9)
                          if r.get(f"Stat{i}") is not None and r.get(f"Stat{i}Value")]
                for r in mods if "Mutated" in r["Id"] and r["GenerationType"] == 3}
    return outcomes, {mods[i]["Id"] for row in client if row["Id"] == "OriginalMods" for i in row["Mods"]}


def matched(name: str, said: str, words: dict[str, str], stats: dict[str, list]) -> tuple[str | None, list[str]]:
    """(the outcome mod of poe2db's text `said`, every mod with those words). Several with the same stats: the game's first."""
    found = [m for m, w in words.items() if w == plain(said)]
    hand = next((v for (u, start), v in OUTCOME_BY_HAND.items() if u == name and said.startswith(start)), None)
    if hand is not None:
        return hand, found
    return (found[0] if found and len({json.dumps(stats[m]) for m in found}) == 1 else None), found


def made_10(cards: dict, stats: dict[str, list], takes: set[str], lines: dict[str, list[str]], read: dict[str, list],
            uniques: dict[str, str]) -> tuple[dict, list]:
    """({unique: {"lines", "outcomes"}}, problems). `lines`: {mod: its text}; `read`: {mod: [(line, whether PoB reads it)]};
    `uniques`: {name: its item text}."""
    from builder.search import cultivated

    words = {m: plain("".join(lines[m])) for m in stats if m in lines}
    taken = {cultivated._key("".join(lines[m])) for m in takes if m in lines}
    out, problems = {}, []
    for name, card in cards.items():
        gone, found = NOTES_SAY["gone"].get(name, []), []
        for said in card["outcomes"]:
            mod, others = matched(name, said, words, stats)
            if mod is None or mod not in stats or mod not in lines:
                problems.append((name, said, mod or others))
            elif mod not in found:
                found.append(mod)
        for mod in gone:  # (a note that takes nothing away has done its work, or hides a slip: look)
            if mod not in found:
                problems.append((name, "NOTES_SAY gone, but not on the page", mod))
        found = [m for m in found if m not in gone]
        for mod in NOTES_SAY["new"].get(name, []):
            if mod in found or mod not in stats or mod not in lines:
                problems.append((name, "NOTES_SAY new, but on the page already or no mod of the game's", mod))
            else:
                found.append(mod)
        if name not in uniques:
            problems.append((name, "not among the tool's uniques", None))
            continue
        own = list(dict.fromkeys(t for _, t in cultivated._explicit(uniques[name])))
        kept, together = NOTES_SAY["kept"].get(name, []), NOTES_SAY["together"].get(name, [])
        if missing := [t for t in kept + together if t not in own]:
            problems.append((name, "NOTES_SAY kept / together, but no line of its", missing))
        if any(cultivated._key(t) in taken for t in together):
            problems.append((name, "NOTES_SAY together, but one goes alone in the game's list", together))
        rows = []
        for mod in found:
            covered, by_item = read.get(mod, []), READ_BY_ITEM.get(mod)
            rows.append({"mod": mod, "lines": lines[mod], "stats": stats[mod],
                         "pob_reads": by_item is not None or (bool(covered) and all(ok for _, ok in covered)),
                         "pob_unread_lines": [] if by_item else [line for line, ok in covered if not ok],
                         **({"pob_reads_how": by_item} if by_item else {}),
                         **({"not_offered": NOT_OFFERED_10[mod]} if mod in NOT_OFFERED_10 else {})})
        keystone = [{"text": "Random 1 Keystone Passive Skill", "replaceable": True}] if name == "Flesh Crucible" else []
        out[name] = {"lines": keystone + [{"text": t, "replaceable": cultivated._key(t) in taken and t not in kept} for t in own],
                     **({"kept": kept} if kept else {}), **({"together": [together]} if together else {}), "outcomes": rows}
    for kind, rows in NOTES_SAY.items():
        problems += [(name, f"NOTES_SAY {kind}: not on the page", None) for name in rows if name not in cards]
    return out, problems


def main_10(fetch: bool = False, page: str | None = None, game: str | None = None, data: str | None = None,
            out: str | None = None) -> dict:
    sys.path.insert(0, str(ROOT))
    from builder.data import GameData, data_dir
    from builder.search.rares import mod_lines

    folder, tables, saved = Path(data) if data else data_dir(), game_tables(game), saved_page(fetch, page)
    known = GameData(folder)
    lines = {m["id"]: mod_lines(m) for mods in known.mods.values() for m in mods}
    read: dict[str, list] = {}
    for row in json.loads((folder / "coverage.json").read_text(encoding="utf-8"))["affixes"]:
        if (pair := (row["line"], row["supported"])) not in read.setdefault(row["id"], []):
            read[row["id"]].append(pair)
    stats, takes = tables_10(tables)
    cards = poe2db_cards(saved.read_text(encoding="utf-8", errors="replace"))
    uniques, problems = made_10(cards, stats, takes, lines, read, {u["name"]: u["raw"] for u in known.uniques})
    if problems or not uniques:
        raise SystemExit("nothing written. Look at these:\n  " + "\n  ".join(map(str, problems or ["no unique on the page"])))
    used = {o["mod"] for u in uniques.values() for o in u["outcomes"]}
    doc = {
        "_about": {
            "what": "What the Vaal Cultivation Orb can put on each unique, in the current game. Made by tools/build_cultivated.py "
                    "(`current`): run that again after a new game build or data dump; never edit this file by hand.",
            "game": tables.parent.name, "data": folder.name, "page": URL,
            "sources": "outcomes, numbers and the lines the orb may take: the game's Mods and Incursion2MutatedUniqueModsClient; words, "
                       "and what PoB reads: the data dump; which unique has which outcome: poe2db; NOTES_SAY: 1.0.0's patch notes",
            "weights": "UNVERIFIED: the odds are in no table of the game's that we hold, nor on poe2db's page",
            "original_lines": sorted({" ".join(lines[m]) for m in takes if m in lines}),
            "outcome_mods_on_no_listed_unique": sorted(set(stats) - used),
        },
        "uniques": uniques,
    }
    Path(out or OUT_10).write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(uniques)} uniques, {sum(len(u['outcomes']) for u in uniques.values())} outcomes ({len(used)} mods) of "
          f"{tables.parent.name} -> {out or OUT_10}")
    said = {json.dumps(stats[m]) for m in used}
    alone = sorted(m for m in set(stats) - used if json.dumps(stats[m]) not in said)
    print(f"on no unique of the page: {len(set(stats) - used)}, {len(alone)} of them unlike any that is:")
    for mod in alone:
        print("  ", mod, stats[mod])
    return doc


if __name__ == "__main__":
    args = sys.argv[1:]
    game_arg, pob_arg = take_flag(args, "--game"), take_flag(args, "--pob")
    if args[:1] == ["current"]:
        main_10("--fetch" in args, take_flag(args, "--page"), game_arg, take_flag(args, "--data"), take_flag(args, "--out"))
        raise SystemExit(0)
    main(*args[:2], game=game_arg, pob_dir=pob_arg)
