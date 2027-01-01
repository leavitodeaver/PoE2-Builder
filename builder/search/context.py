"""What a search knows besides its engine: the request compiled against game data, prices, and
the catalogs derived from both (which gems may be socketed, which items fit each slot at what
price, the passive graph).

The parent process sends plain data (`payload`); each process builds a `Context` from it once and
caches it.
"""

from __future__ import annotations

import dataclasses
import hashlib
import json
import math
import os
import re
import time
import zlib
from collections import Counter, deque
from dataclasses import dataclass
from functools import cached_property
from xml.etree import ElementTree

from builder import timeless_draw
from builder.data import GameData, liveness, new_1_0_uniques, rare_prices, unique_versions
from builder.data.rules import rules as game_rules
from builder.data.rules import set_preview
from builder.data.unique_levels import unique_level
from builder.ledger import gap_list, item_lines, translate, wrong
from builder.request.constraints import (PRESSED_PERSISTENT, CompiledRequest, ascendancy_groups, compile_request,
                                         passive_rules)
from builder.request.schema import BuildRequest, DefenceStyle, GearTier
from builder.search import alloys, anoints, base_variants, cultivated, desecrated, essences, granted_rolls, influence
from builder.search import unique_line_variants  # (ITEMS17: one-of-N optional unique lines)
from builder.search import pool_uniques  # (ITEMS19: uniques rolling a few lines from a pool)
from builder.search import afford  # (ITEMS30: a unique the budget can't pay for)
from builder.search import granted_sources  # (U270: where a skill that is no gem comes from)
from builder.search import missing9  # (O10: a required item dearer than the whole budget)

SUPPORT_SLOTS = 5  # support sockets on a fully socketed skill gem
MAX_GEM_GROUPS = 9  # non-item gem groups the game allows before any "additional Skill Slot" source
GEM_LEVEL = 20


def gem_group_limit(build) -> int:
    """(SEARCH38) The build's real skill slots: PoB's SkillSlots (9 + an Unset Ring, Bursting Decay, Augmented Flesh),
    MAX_GEM_GROUPS when the stats don't carry it."""
    return int((getattr(build, "stats", None) or {}).get("LedgerSkillSlots") or MAX_GEM_GROUPS)


GEM_QUALITY = 20
# PoB-legacy gems the current game still offers, each with its evidence (none since COV24; Context.gems offers them; bridge.supportCandidates
# returns legacy gems too and the search keeps those Context.allowed_gem allows). live.json's support weight can't tell a
# live support from a removed one ("live (inferred)" for every one of them, also Overextend, Font of Rage and Ricochet III,
# which the patch notes removed), but other game-file fields can (AUDIT30 A30-2, 14 Nov: a gem with no Gemcutting row,
# CraftingTypes [] and Tier 0, and no item, passive or quest source, can't be obtained; the gone gems below all match it). The
# second source is poe2db's current page (a "From" card only on an obtainable gem, AUDIT31), the wiki's item data
# (drop_enabled / removal_version, AUDIT31) and the patch notes. Why PoB marks a gem legacy: its own flag (Export/Skills/sup_*.txt "legacy = true"), set by hand for gems
# "no longer obtainable" (PoB PR #1935, from poe2wiki's Historical content and the 0.5.0 notes' "Can no longer be obtained")
# or "drop-disabled" (PR #2281, issue #2253; COV24). The gems PoB marks legacy (COV23 and COV24, checked: poe2db's current
# page of each; the 0.5.0 patch notes (kami-labs' full copy), the official 0.3.0 notes (pathofexile.com forum 3826682) and
# 0.4.0's disabled list (maxroll / game8 copies, via search); PoB's PRs #1935 / #2281 and issue #2253 (GitHub); poe2wiki's
# page of each, read through search-engine excerpts because poe2wiki turns bots away; pathofexile.com forum threads):
# - Infernal Legion III, Overextend, Shock Conduction II: gone. 0.5.0: "Can no longer be obtained" (poe2db's version
#   history and the 0.5.0 notes agree). PoB is right to leave them out.
# - Murderous Intent, Bloodlust, Commandment, Lasting Ground: drop-disabled, can't be engraved since 0.3.0 (a change the
#   0.3.0 notes don't list): poe2wiki's page of each says "drop disabled ... Can be only acquired in Early access standard
#   league from other players" with an undocumented 0.3.0 "can no longer be engraved" row; PoB's issue #2253 names Murderous
#   Intent and PR #2281 adds the other three; players on the forum (threads 3876247, Nov 2025: Murderous Intent "can no
#   longer cut any new gems"; 3978747, Jun 2026: Bloodlust missing from the Gemcutting menu). poe2db's pages show no mark,
#   but poe2db keeps deprecated entries unmarked (the user's note). So none is obtainable in a new league: an OVERCOUNT
#   while the search offered Murderous Intent (MECH60 / COV22 read it live from the game files, which can't tell, and
#   poe2db). Its Cull model (MECH63) stays for a PoB code that holds one.
# - Undermine: PoB's issue #2253 names it drop-disabled; no second source found (poe2wiki's page didn't come up; poe2db
#   shows no mark): UNVERIFIED either way. It stays out as before, and also because PoB scores it 0 (it maps neither
#   consume_maim_on_hit_to_break_%_armour nor cannot_inflict_maim, so the skill's own Maim stays on: an OVERCOUNT).
LIVE_LEGACY: dict[str, str] = {}
# Gems PoB offers as ordinary gems that the game removed or stopped giving, each with two sources that agree (the rule for
# removing anything): Context.gems leaves them out, so the search never picks them; any_gems still reads them in a PoB code
# that holds one. The game files still carry them (live.json "live (inferred)" by the support weight, as for those above).
GONE_GEMS = {
    # COV23 (checked: the official 0.3.0 notes, pathofexile.com forum 3826682: "Blood in the Eyes, Discombobulate, Unsteady
    # Tempo, Unbating, Unbending, Untouchable, and Unyielding can no longer be engraved in the Gemcutting menu, and existing
    # Gems will be deleted upon logging in"; poe2db's current page https://poe2db.tw/us/Untouchable quotes the same in its
    # version history, and no later version brings it back). PoB carries only Untouchable of the seven, not marked legacy.
    "Untouchable": "removed in 0.3.0 (the official 0.3.0 notes and poe2db's version history agree)",
    # (R10 MODEL14) the other three of that 0.3.0 line PoB's 1.0 export now carries (data/pob-data-1_0/game-27312575
    # Gems.lua: Unabating, Unyielding, Unbending; 1.0 SkillGems CraftingTypes [] / CraftingLevel 0). Checked: the 0.3.0
    # notes' line above (scratch/manager/research/patchnotes/0.3.0.md:58); poe2db's current pages Unyielding and Unbending
    # quote it in their 0.3.0 version history (read 11 Dec 2026); nothing in 0.4-1.0.0's notes brings any back. The notes
    # spell Unabating "Unbating" and poe2db's Unabating page shows no history: the 1.0 SkillGems hold no other gem near that
    # name (checked), so the line is read as Unabating (MEDIUM-HIGH). Without this the 1.0 search could offer them.
    "Unabating": "removed in 0.3.0 (the official 0.3.0 notes, spelt 'Unbating'; MEDIUM-HIGH)",
    "Unyielding": "removed in 0.3.0 (the official 0.3.0 notes and poe2db's version history agree)",
    "Unbending": "removed in 0.3.0 (the official 0.3.0 notes and poe2db's version history agree)",
    # (GEMR33; RESEARCH128 F2a, HIGH; the manager 18 Dec 13:50) the last two of that 0.3.0 line, which PoB's 1.0 export
    # carries and the 1.0 search offered (checked: Context(...).gems under game-27491293's overlay held both, 18 Dec):
    # Blood in the Eyes is 1.0's "Hobble" (Gems.lua gameId Metadata/Items/Gem/SupportGemBloodintheEyes), and Unsteady
    # Tempo keeps its name (SupportGemUnsteadyTempo). Checked: the 0.3.0 notes' line (patchnotes/0.3.0.md:58) deletes
    # both; their 1.0 stat sets are empty (GrantedEffectStatSets SupportHobblePlayer / SupportUnsteadyTempoPlayer: no
    # constant, implicit or per-level stat) and no 1.0 .csd line names either (RESEARCH128); poe2db's current
    # Unsteady_Tempo page quotes the 0.3.0 removal in its history, its Hobble page confirms the Blood in the Eyes id (no
    # numbers); no notes 0.3.0b-1.0.0c name either again (grep "hobble|unsteady tempo|blood in the eyes": only 0.2.0e's
    # bug fix and the 0.3.0 lines). The Hobble MECHANIC stays live through its other sources (KeywordPopups Hobbled).
    "Hobble": "removed in 0.3.0 as Blood in the Eyes (the 0.3.0 notes; its 1.0 stat set is empty; poe2db's id agrees)",
    "Unsteady Tempo": "removed in 0.3.0 (the 0.3.0 notes and poe2db's version history agree; its 1.0 stat set is empty)",
    # COV24 (checked: poe2db's current page https://poe2db.tw/us/Shock_Siphon, version history "0.2.0: Shock Siphon can no
    # longer be engraved in the Gemcutting menu. Existing copies of this support will still function"; the same line quoted
    # from the 0.2.0 notes on pathofexile.com forum thread 3755262, Apr 2025, where players report they can't cut it; poe2wiki's
    # page, through search excerpts, gives the same 0.2.0 row; no later version brings it back). Existing copies still work,
    # so a PoB code holding one still reads it; a new character can't get one.
    "Shock Siphon": "can't be engraved since 0.2.0 (poe2db's version history and the 0.2.0 notes agree)",
    # COV25 (checked: the official 0.3.0 notes, pathofexile.com forum 3826682: "Living Bomb and Solar Orb have swapped
    # places." / "Living Bomb is now a tier 3 Elemental Skill Gem, while Solar Orb is an inherent skill to Pyrophyte
    # Staves"; poe2db's current page https://poe2db.tw/us/Solar_Orb: "From: Pyrophyte Staff", the same 0.3.0 row, later rows
    # bug fixes only). PoB still exports it as an ordinary gem (and Living Bomb as item-granted: the swap the other way, an
    # UNDERCOUNT COV26 fixes through ITEM_SKILL_GEMS). The skill stays reachable from its sources: the Pyrophyte Staff base and The Searing Touch
    # (Context.granted_by); only the free gem copy goes.
    "Solar Orb": "a Pyrophyte Staff's own skill since 0.3.0, not a gem (the 0.3.0 notes and poe2db agree)",
    # COV26, from AUDIT30 (A30-28) and AUDIT31 (A31-1, A31-20), RULE_AUDIT.md (checked by them: each has no Gemcutting row
    # (CraftingTypes [], Tier 0), is no lineage gem, and nothing in the game files grants it; the wiki's item data marks
    # each removed or drop-disabled, agreeing with the game files on all 23 offered gems it marks; plus the sources named).
    # Supports removed in 0.3.0 (the wiki's removal_version; Daze is PoB's name for Discombobulate, which the official
    # 0.3.0 notes delete; Ruthless: poe2wiki "removed in 0.3.0"; Reverberate: poe2wiki "Not in game"):
    **{name: "removed in 0.3.0 (the game files have no Gemcutting row or source; the wiki's item data agrees)" for name in (
        "Daze", "Ruthless", "Reverberate", "Charm Bounty", "Ancestral Aid", "Arms Length", "Unerring Power", "Wind Wave")},
    # Supports drop-disabled (the wiki's item data; poe2wiki "drop disabled ... Can only be acquired in Early Access standard
    # league from other players" for Lockdown, Ferocity, Freezefork, Flamepierce, Magnetic Remnants; forum thread 3830188,
    # Aug 2025: Freezefork, Flamepierce and Stormchain can't be engraved). Bounty I / II replaced the old Bounty gems in
    # 0.3.0 and drop: they stay.
    **{name: "drop-disabled (the game files have no Gemcutting row or source; the wiki's item data agrees)" for name in (
        "Lockdown", "Ferocity", "Freezefork", "Flamepierce", "Magnetic Remnants", "Stormchain", "Life Bounty",
        "Mana Bounty", "Auto Reload", "Dauntless", "Malady", "Rusted Spikes", "Spar")},
    # AUDIT31 A31-20: likely never released (no Gemcutting row or source in the game files; poe2db's page has no "From"
    # card, as on all 21 removed or drop-disabled gems above and on none of 15 sampled live supports; no wiki item; no
    # patch note 0.1.0-0.5.5f names either).
    **{name: "never obtainable (no Gemcutting row or source in the game files; poe2db shows no acquisition)" for name in (
        "Flame Pillar", "Relentless Rage")},
    # Skills whose FREE gem copy goes (as Solar Orb's); each stays reachable from what grants it (Context.granted_by):
    # Coiling Bolts (the wiki: "Granted as an inherent weapon skill from Liminal Coil"; game ItemInherentSkills on
    # FourWandUnique1), Cackling Companions (the wiki and poe2db: "From: Hysseg's Claw"), Detonate Minion (the Skeletal
    # Arsonist's own command, PoB's "Explosive Demise", DestructiveLinkSkeletonBombadierMinion in Skills/minion.lua; the
    # wiki has no gem for it): a free copy beside the minion double-counts it.
    "Coiling Bolts": "Liminal Coil's own skill, not a gem (the wiki and the game's ItemInherentSkills agree)",
    "Cackling Companions": "Hysseg's Claw's skill, not a gem (the wiki and poe2db agree)",
    "Detonate Minion": "the Skeletal Arsonist's own command, not a gem (PoB's minion skills and the wiki agree)",
}

# R10 GEM77: the gems PoE2 1.0 (11 Dec 2026) stops giving, out of the search's offers under the 1.0 rules (rules10.on();
# gone_gems() below). Source: the 1.0.0 notes, each "<name>: Can no longer be obtained." (scratch/manager/research/
# patchnotes/1.0.0.md, the line beside each name); the names are PoB's / the game's BaseItemTypes names (checked against
# data/pob-bb52d6b368/gems.json and data/game-26650308/tables/BaseItemTypes.json, 8 Dec: all found but
# Frantic Rapid Attacks, a 1.0 name). Existing copies
# keep working in an imported build (any_gems still reads them), except Catharsis and Volatility, which 1.0 DELETES at
# login (lines 1205, 1371; and line 555: "The Volatility buff is no longer obtainable. All sources of it have been
# removed"). The second source for each is the 1.0 game files, due 11 Dec (WAITS-1.0-DATA: re-check every name against
# the 1.0 export's Gemcutting / drop rows then); poe2db 1.0 entries where read are named in GEM77's report.
# - The notes' "Fire Penetration" is PoB's "Fire Penetration I" (the notes list "Fire Penetration II" on its own line,
#   1251); "Lighting Penetration" (line 1281, the notes' typo) is "Lightning Penetration". Fire / Cold / Lightning
#   Penetration copies are converted to the new Elemental Penetration support (lines 1209, 1250, 1281; GEMB1's numbers).
# - The notes' "Branching Fissures" (line 1194) is read as "Branching Fissures I", by the notes' own pattern (the unsuffixed
#   name is tier I, as "Fire Penetration" above). (RECHECK1: the 1.0 files settle it: Branching Fissures II has no
#   crafting type in 1.0 either, so it is gone too; see the list below.)
# - Rapid Attacks III / Frantic Rapid Attacks (lines 1320, 1321: "Can no longer be obtained" and "Has been renamed to
#   Frantic Rapid Attacks", two lines for one gem): not offered under 1.0, both names (RESEARCH101 R101-7, MEDIUM: existing
#   copies renamed, new ones unobtainable; poe2db 8 Dec: Frantic_Rapid_Attacks 404, no "Frantic" on its 1.0 gem pages).
#   Imported copies keep working (REL1's alias table maps the names). RE-CHECK 11 Dec: if the 1.0 files put Frantic Rapid
#   Attacks in an uncut-gem tier pool, it goes back on offer.
# - Break Posture (line 1196) and Break Endurance (line 1195) can be obtained again in 1.0; neither is in PoB 0.5's gem list,
#   so nothing here keeps them out: they come with the 1.0 data (GEMB1 / REL1).
_GONE_10 = "can no longer be obtained in 1.0 (the 1.0.0 notes, line {}; the 1.0 game files to confirm, 11 Dec)"
_GONE_10_DELETED = "deleted at login in 1.0 (the 1.0.0 notes, lines {} and 555); an imported copy is gone too"
GONE_GEMS_10: dict[str, str] = {
    **{name: _GONE_10.format(line) for name, line in (
        # (RECHECK1, 11 Dec: the 1.0 export, SkillGems.CraftingTypes = what an uncut gem can be cut into; 46 gems go
        # from a crafting type in 0.5 to none in 1.0, matching the notes' "can no longer be obtained" names, and Break
        # Posture / Break Endurance / Shroud gain one, as the notes return them) Alignment I and II keep their crafting
        # type in 1.0 (SupportGemAlignment / AlignmentTwo: [2], levels 3 / 4) where line 1169 says "Alignment I, II, and
        # III: Can no longer be obtained": the two sources disagree; the files' reading is used (never excluded on a
        # disputed claim; the manager's 10:24 ruling: ON OFFER, labelled UNVERIFIED, a re-check line kept in
        # r10/recheck/GEM77.md), Alignment III (no crafting type in 1.0) stays gone. Branching Fissures II loses its crafting
        # type (line 1194's unsuffixed name covers both tiers): gone.
        ("Admixture", 1165), ("Alignment III", 1169), ("Branching Fissures II", 1194),
        ("Armour Break I", 1174), ("Armour Break II", 1174), ("Armour Break III", 1174), ("Barbs III", 1181),
        ("Bleed I", 1187), ("Bleed II", 1187), ("Bleed III", 1187), ("Bleed IV", 1187), ("Blindside", 1190),
        ("Bounty II", 1192), ("Branching Fissures I", 1194), ("Brutus' Brain", 1201), ("Catha's Brilliance", 1204),
        ("Cold Penetration", 1209), ("Commiserate", 1212), ("Crackling Barrier", 1218), ("Excise", 1244),
        ("Execrate", 1245), ("Fire Penetration I", 1250), ("Fire Penetration II", 1251), ("Incision", 1274),
        ("Inexorable Critical I", 1275), ("Inexorable Critical II", 1276), ("Lightning Penetration", 1281),
        ("Overreach", 1294), ("Persistent Ground III", 1298), ("Pin II", 1300), ("Pin III", 1301),
        ("Pinpoint Critical", 1302), ("Poison I", 1303), ("Poison II", 1303), ("Poison III", 1303),
        ("Practical Magic II", 1307), ("Projectile Acceleration III", 1312), ("Rapid Attacks III", 1320),
        ("Frantic Rapid Attacks", 1321), ("Reinforced Totems I", 1326),
        ("Reinforced Totems II", 1326), ("Remnant Potency III", 1329), ("Rending Apex", 1330), ("Syzygy", 1357),
        ("Upwelling I", 1366), ("Upwelling II", 1366), ("Urgent Totems III", 1367),
        # a Kalguuran (runeforged) gem: LEAGUE_GEMS offers it under 0.5 only
        ("Refutation", 1044))},
    "Catharsis": _GONE_10_DELETED.format(1205),
    "Volatility": _GONE_10_DELETED.format(1371),
    # (MISSING13, U270) offered by name with nothing in the game giving them: a skill the game's own files mark unused, and two
    # supports of our 0.5-era preview whose final names differ (checked: BaseItemTypes of 27643583 holds "Galvanising Blades I"
    # and "II" and "Impaling Blade I" to "III", neither of these two names; SkillGemChargedBladeBolts has no source in live.json)
    "[DNT-UNUSED] ChargedBladeBolts": "marked unused in the game's own files, and nothing gives it",
    "Galvanising Blades": "the preview's name; the 1.0 game has Galvanising Blades I and II",
    "Rending Blade": "the preview's name; the 1.0 game has Impaling Blade I to III",
    # (THE USER 14 Dec, the search recommended it: "inexorable crit ... which I don't think exists anymore") The 1.0.0
    # notes, lines 1277 / 1278: "Inexorable Critical I / II: Can no longer be obtained". The 1.0 files keep the same gems
    # (SupportGemInevitableCritical / ...Two) under new names (renames_1_0.yaml, GAP3), and PoB's 1.0 data overlay offers
    # them by those names, so the old names above missed them.
    # (MAINFIX1, AUDIT96 A67-311, 15 Dec) The same holds for every gone gem the 1.0 files renamed, so these are listed
    # too. The 14 Dec note here said Ballistics "stays" because poe2db lists it as a current support. That was wrong:
    # poe2db keeps a page for a deprecated gem, and its CURRENT Support Gems list (642 gems, read 15 Dec) has neither
    # Ballistics nor either Inexorable. Sweep (scratch/mainfix1/leak.py): every GONE_GEMS_10 name -> its 0.5 id
    # (game-26650308 BaseItemTypes) -> its 1.0 name (game-27404403). Four ids have a 1.0 name missing from this list:
    # - Ballistics = SupportGemAccelerationThree = Projectile Acceleration III (renames_1_0.yaml; 1.0.0 line 1316 in the
    #   15 Dec archive, 1312 before REL5's re-read: "Projectile Acceleration III: Can no longer be obtained").
    # - "Armour Break" = SupportGemSplinter = Armour Break I (line 1178: "Armour Break I, II, III: Can no longer be
    #   obtained").
    # - The other two ids (Cold / Fire / Lightning Penetration -> Elemental Penetration) are converted gems. A new
    #   Elemental Penetration (SupportGemElementalPenetration) cuts from uncut tier 2, so it stays on offer.
    # (checked: game-27404403 SkillGems: Ballistics, Inexorable Critical, Avowed Inexorable Critical and Armour Break
    # all have CraftingTypes [] / CraftingLevel 0, so no uncut gem cuts into them, where Projectile Acceleration and
    # Phasing have [2] / 1 and 4. live.json calls all four "live (inferred)" from SupportGems' weight alone, which
    # isn't decisive: lineage supports have the same flags and drop as items. No other exported table holds a vendor,
    # recipe or reward row for any of the four. poe2db 15 Dec: Inexorable_Critical's 1.0.0 row "Inexorable Critical
    # I / II: Can no longer be obtained"; Armour_Break (SupportGemSplinter)'s 1.0.0 row "Armour Break I, II, III: Can no
    # longer be obtained"; the Ballistics page has no acquisition line or version row (Phasing's shows "From Uncut
    # Support Gem (Level 4)"). Nothing in 1.0.0b.md or the hotfixes to 15 Dec names any of them.)
    "Inexorable Critical": _GONE_10.format(1279) + " (the 1.0 files' name for Inexorable Critical I)",
    "Avowed Inexorable Critical": _GONE_10.format(1280) + " (the 1.0 files' name for Inexorable Critical II)",
    "Ballistics": _GONE_10.format(1316) + " (the 1.0 files' name for Projectile Acceleration III)",
    "Armour Break": _GONE_10.format(1178) + " (the 1.0 files' name for Armour Break I)",
}
# Deleted outright in 1.0 (no imported copy survives): lines 1205, 1371 (A65-101 checked: every "deleted ... logging in"
# line in 1.0.0.md is 555, 1205 or 1371). AUDIT66 A66-40 (the manager's ruling, 8 Dec): GONE_GEMS_10 is THE removed-gems
# list; anything else needing it (renames10, ITEMS) reads this one.
DELETED_GEMS_10 = frozenset(name for name, why in GONE_GEMS_10.items() if why.startswith("deleted"))

# (MISSING10, MISSING_LIST U163 / U130; the manager's decision, 25 Dec 2026; an OVERCOUNT: the search built on gems nobody can get)
# Supports the 1.0 files hold that no uncut gem cuts into (27643583: SkillGems.CraftingTypes [], not lineage, no recipe in
# live.json's sources; "live (inferred)" there from their weight alone, as Ballistics above) AND that nobody lists in the league.
# Not "gone": an unknown source may exist (UNVERIFIED), so one that THE USER's request requires, pins or imports still goes in, and
# the result says nobody offers it (afford.unlisted_notes, the shopping list). One that is only ticked as owned isn't tried by the
# search (AUDIT112, 25 Dec; the form can't send that alone). Those with listings stay on offer. RECHECK when listings appear.
# The counts: the manager's trade batches, Conquerors of Wraeclast, any status, by name (scratch/manager/research/
# supports_listed_25dec.json and supports_ctrl_25dec.json). The second batch (08:05) had no ordinary support in it, so the third
# (09:17, the same search) asked three beside them: Rapid Attacks I 8,603, Magnified Area II 7,041, Concentrated Area 4,764, and
# again Bloodlust, Unbreakable, Ricochet III, Rally, First Blood: 0 each. It also asked Tumult: 0. The trade site's item list (3,566
# types, 25 Dec 09:17) holds all 29 of those, and lacks eight that the 1.0.1 game files spell exactly so (checked: BaseItemTypes and
# SkillGems of 27643583, CraftingTypes [] and no other source in live.json for each): _NOT_SOLD_AT_ALL below. Seven of the 28 were
# never offered: Path of Building marks them legacy (Bloodlust, Infernal Legion III, Shock Conduction II, Murderous Intent, Lasting
# Ground, Commandment, Overextend), and of the later nine Undermine; listed for the words a build that holds one gets.
NOBODY_OFFERS = "nobody offers it in the league"
_UNLISTED = NOBODY_OFFERS + (" (0 listings in Conquerors of Wraeclast on {}, any status; {} found Rapid Attacks I 8,523 and Magnified "
                             "Area II 6,938), and no uncut gem cuts into it (the 1.0.1 game files)")
_NOT_ON_THE_SITE = NOBODY_OFFERS + (" (not in the trade site's item list, 25 Dec 2026 09:17), and no uncut gem cuts into it (the 1.0.1 "
                                    "game files)")
_NOT_SOLD_AT_ALL = ("Prolonged Duration III", "Frozen Vortex", "Overabundance III", "Soulbreaker", "Aftershock III", "Adhesive Grenades III",
                    "Hoarfrost", "Undermine")
UNLISTED_10: dict[str, str] = {
    **{name: _UNLISTED.format("25 Dec 2026 07:00", "the same batch") for name in ("Dazzle", "Desperation", "Excoriate")},
    **{name: _UNLISTED.format("25 Dec 2026 08:05 to 08:15", "the same search at 07:00") for name in (
        "Bloodlust", "Infernal Legion III", "Unbreakable", "Shock Conduction II", "Devastate", "Energy Barrier", "Premeditation",
        "Murderous Intent", "Hinder", "Dazing Cry", "Font of Rage", "Lasting Ground", "Ricochet III", "Leverage", "Potential", "Commandment",
        "Flow", "Tremors", "Rally", "Overextend", "Rime", "First Blood", "Volatile Power", "See Red", "Outmaneuver")},
    "Tumult": (NOBODY_OFFERS + " (0 listings in Conquerors of Wraeclast on 25 Dec 2026 09:17, any status; the same batch found Rapid "
               "Attacks I 8,603 and Magnified Area II 7,041), and no uncut gem cuts into it (the 1.0.1 game files)"),
    **{name: _NOT_ON_THE_SITE for name in _NOT_SOLD_AT_ALL},
}


def unlisted(names=None) -> dict[str, str]:
    """{support: why} of UNLISTED_10 under the 1.0 rules, those in `names` where given."""
    return {n: why for n, why in UNLISTED_10.items() if names is None or n in names} if _rules10_on() else {}


# (R10 GEM77; AUDIT65 A65-96) 1.0.0 line 1243: "Eternal Flame III: Has been renamed to Inferno, and no longer shares the
# same Support gem category as Eternal Flame" (poe2db's Eternal Flame I page, 1.0.0 row: the same). Under rules10.on()
# its gem's families are its own, so the search's one-a-family check (gems.Gems.families) lets it sit beside Eternal
# Flame I / II on one skill; PoB's calc gets the same (engine/bridge.lua: SupportIgniteDurationPlayerThree's gemFamily).
OWN_FAMILY_10 = {"Eternal Flame III": ["Inferno"], "Inferno": ["Inferno"]}


def _rules10_on() -> bool:
    from builder import rules10

    return rules10.on()


def gone_gems() -> dict[str, str]:
    """The gems the search never offers: GONE_GEMS, plus GONE_GEMS_10 under the 1.0 rules (rules10.on(), the default;
    POE2_RULES=0.5 keeps 0.5's list), plus (PBEXPORT1) the gems a 1.0 PoB data overlay's stubs add that our game data
    doesn't mark live (builder/pob/data10.stub_gems_not_live), plus (MISSING10) the supports nobody lists (UNLISTED_10)."""
    from builder import rules10

    if not rules10.on():
        return GONE_GEMS
    # (PBEXPORT1) gems the 1.0 PoB data overlay's stubs add that our game data doesn't mark live (data10)
    from builder.pob import data10

    gone = {k: v for k, v in GONE_GEMS.items() if k not in BACK_IN_1_0}
    return {**gone, **GONE_GEMS_10, **UNLISTED_10, **data10.stub_gems_not_live()}


# (GAP6, RECHECK6; an UNDERCOUNT under the 1.0 rules with PoB's 0.5 data) Two of 0.5's drop-disabled supports return in
# 1.0 as Lineage Supports under new names (the same gem, by gameId, in the 1.0 PoB data's Gems.lua, tagged lineage):
# Freezefork -> Sin's Lament (SupportGemFreezefork; 1.0.0 line 1934, "New Lineage Support: Sin's Lament"), Flamepierce ->
# Innocence's Ambition (SupportGemFlamepierce; line 1081). Over PoB's 1.0 data they carry the new names (not on the list:
# offered); over PoB's 0.5 data the old names stayed excluded. So under the 1.0 rules they are offered under either name.
# (checked: every GONE_GEMS name against the 1.0 PoB data's Gems.lua by gameId, scratch/gap3/tools/gap6_gone.py: only
# these two changed name or became lineage; the rest are the same names, Tier 0, not lineage.) Over PoB's 0.5 data they
# keep 0.5's stats: 1.0 adds "N to M added Cold / Fire Damage" to the forked / pierced projectile
# (freezefork_minimum_added_cold_damage_if_forked_from_frozen_enemy 40-60, flamepierce_..._fire_... 20-30): not read
# there (an UNDERCOUNT of each, small on a lone boss: they need a Frozen / Ignited target to fork / pierce from).
BACK_IN_1_0 = {"Freezefork": "Sin's Lament", "Flamepierce": "Innocence's Ambition"}

# Gems an expansion mechanic gives, not Gemcutting (AUDIT30 A30-31, AUDIT31 A31-19: the 0.5 Runes of Aldur "runeforged"
# gems; the game's BaseItemTypes tag "runeforged", none cuttable; the 0.5.0 notes' Kalguuran Supports "crafted from
# remnants"; all drop-enabled in the wiki's item data). Offered: the mechanic is core since 0.5.5 (AUDIT32 A32-2; the
# 0.5.5 notes, "Runes of Aldur Moving to Core": "Farrow, Dannig, and Expedition content is now available in the Atlas as a
# core mechanic, including in Standard League", and "The Verisium Anvil is now unlocked by completing The Runeseeker
# quest in Act 4 outside of the Runes of Aldur League"; the current league is Forbidden Rites), so a new character in
# any league can get them.
LEAGUE_GEMS = {name: "runeforged (Runes of Aldur, core since 0.5.5)" for name in (
    "Animus Exchange", "Animus Splinters", "Bitter Dead", "Concussive Runes", "Conductive Runes", "Detonate Living",
    "Eternal March", "Explosive Transmutation", "Fist Of Kalguur", "Fragments Of The Past", "Frostflame Nova",
    "Grim Pillars", "Healing Runes", "Hollow Shell", "Leylines", "Powered by Verisium", "Rain of Blades", "Refutation",
    "Remnants of Kalguur", "Repulsion", "Runeforged Blades", "Runic Extraction", "Runic Infusion", "Runic Reprieve",
    "Scouring Flame", "Skyfall", "Triskelion Cascade", "Verisium Manifestations", "Voltaic Barrier", "Wardbound Minions")}

# Skills PoB marks item-granted (fromItem) that the game now gives as ordinary skill gems, each with two sources that agree:
# Context.gems offers them. (checked, COV26: of PoB's 89 fromItem active skills only Living Bomb carries a gem tier above 0
# (PoB Data/Gems.lua Tier = 3), and it has a game SkillGems row on BaseItemType Metadata/Items/Gem/SkillGemLivingBombPlayer;
# Context.granted_by finds no base, unique or passive granting it, so before this nothing offered it: an UNDERCOUNT. The
# official 0.3.0 notes, pathofexile.com forum 3826682: "Living Bomb and Solar Orb have swapped places." / "Living Bomb is
# now a tier 3 Elemental Skill Gem"; poe2db's current page https://poe2db.tw/us/Living_Bomb; COV25's research.md.)
# (MISSING13, U270) A Talisman's basic attacks (granted_sources.TALISMAN_BASICS) are offered here too, under the 1.0 rules.
ITEM_SKILL_GEMS = {
    "Living Bomb": "a tier 3 skill gem since 0.3.0 (the 0.3.0 notes, PoB's Tier = 3 and the game's SkillGems row agree)",
}

# Uniques PoB carries that a new character in the current league can't obtain (the user, 13 Nov 2026: "No, league-obtainable
# only"), each with two sources that agree: item_options and skill_source leave them out, so the search never offers one;
# a PoB code or a request that names one still prices it (unique_option). COV25, from PoB's "Source: No longer obtainable"
# tags (vendor PoB Data/Uniques) and the research in its report.
# Bases you can't pick up: made by a recipe whose inputs cost something (SEARCH24; the manager, 15 Nov 23:30, from
# RESEARCH27, INDEX R27-2). Grasping Mail (a rare-able body armour, level 65, "Can roll Ring Modifiers") is made from 60
# Breach Rings (any of the eight Breach ring types) at the Genesis Tree's Grasping Orchid (poe2db Equip Recipe; IGGM);
# its Runeforged / Runemastered / Runefather's rows start from one (builder/data/runeforging.json). The search offered
# them as free plain bases (and built rares on them), a base no one gets for nothing: an OVERCOUNT of value per divine.
# Our price feed has no Breach Ring and no Grasping Mail line (checked: data/prices/<league>/exchange/*.json and
# uniques/*.json, 15 Nov), so under the user's "no price, no offer" they are offered only in SSF (where no item is
# priced) until a price for the rings or the base exists.
CRAFTED_BASES: dict[str, str] = {"Grasping Mail": "60 Breach Rings at the Genesis Tree (Grasping Orchid)"}


# 1.0 (ITEMS1): uniques the 1.0 notes bring back, by a word only their 1.0 text holds. 1.0.0 lines 343-346: "Reworked
# Unique item: Thunderstep. Can once again be obtained ... Now grants the Thunderous Impact Skill": obtainable again once
# the data's Thunderstep is the 1.0 one (the 0.5 text is a different item no league character can get: not offered).
# Lines 269-270: "Infernoclasp ... Has been renamed to Molten Tenet, and can once again be obtained": the old name stays
# gone; the 1.0 data's "Molten Tenet" is a new name GONE_UNIQUES never holds (builder/preview/uniques.json has it now).
# (MECHR61, a MISSING OPTION: the unique was never offered and a request requiring its Enduring Legacy was refused) Lines
# 1911-1912: "(NEW) Reworked Unique Item: The Fallen Formation. Has been completely reworked and re-enabled."; poe.ninja
# lists it in the 1.0 league (data/prices/Conquerors of Wraeclast). The other names stay gone (checked: every archived 1.0
# note and the league's price files, 22 Dec: none names Forbidden Gaze, The Wailing Wall, The Deepest Tower, Wylund's
# Stake, The Road Warrior, Merit of Service or Blessed Bonds).
BACK_IN_10 = {"Thunderstep": "Thunderous Impact", "The Fallen Formation": "Enduring Legacy"}
# (TRAIN171: ITEMS1's GONE_GEMS_10 / rules10_on copy dropped here: gems' GONE_GEMS_10 above is the one removed-gems list and
# already holds Refutation, AUDIT66 A66-40 / TRAIN_BINDINGS 23:23)


# (FIX5, U830; an OVERCOUNT: a sword nobody has, on nine of the 1,912 recorded builds) 1.0 uniques the game doesn't drop YET.
# Echo of Kalandra: its notes line (1.0.0, 10 Dec) makes it a new unique, but the players met its secret condition only on
# 23 Dec and GGG then kept its drop off because of a bug that crashes the game; "as soon as" it is mended they will say so.
# Checked on 31 Dec 2026, search summaries of three pages that agree: poe2wiki's page (drop-disabled before its release),
# allthings.how (of 29 Dec: 1.0.1 Hotfix 9 doesn't turn it on), games.gg (swords and daggers of 1.0); and no listing of it,
# trade site 16 Dec, poe.ninja 31 Dec. RE-CHECK with each patch: once it drops, take its row out (POE2_WAITING_UNIQUES=0:
# offered, as before).
WAITING_UNIQUES_10: dict[str, str] = {
    "Echo of Kalandra": "can't drop yet: GGG keeps it off until a crash is mended (31 Dec 2026)",
} if os.environ.get("POE2_WAITING_UNIQUES", "1") != "0" else {}


def waiting_unique(name: str) -> str | None:
    """(U830) Why nobody can have this 1.0 unique yet (WAITING_UNIQUES_10), else None."""
    from builder import rules10

    return WAITING_UNIQUES_10.get(name) if rules10.on() else None


def gone_unique(name: str, raw: str | None) -> bool:
    """A unique no league character can get (GONE_UNIQUES, or not yet: WAITING_UNIQUES_10), unless 1.0 brought it back and
    `raw` is its 1.0 text."""
    from builder import rules10

    if waiting_unique(name):
        return True
    if name not in GONE_UNIQUES:
        return False
    return not (rules10.on() and name in BACK_IN_10 and raw is not None and BACK_IN_10[name] in raw)


def crafted_base_unpriced(name: str, ssf: bool) -> bool:
    """True for a recipe-made base (CRAFTED_BASES, by its plain name: "Runeforged Grasping Mail" is a Grasping Mail)
    that has no price, outside SSF."""
    return not ssf and any(name == base or name.endswith(" " + base) for base in CRAFTED_BASES)


GONE_UNIQUES: dict[str, str] = {
    # The official 0.3.0 notes (pathofexile.com forum 3826682): "The following Uniques can no longer drop, and will be
    # reintroduced at a later date: Infernoclasp, Forbidden Gaze, Thunderstep, The Wailing Wall, The Fallen Formation,
    # Wylund's Stake, The Deepest Tower, and The Remembered Tales." poe2db's pages carry the same 0.3.0 row and "Limit: Drop
    # disabled" (Infernoclasp, Thunderstep, Wylund's Stake opened; none has a 0.4 or 0.5 row); PoB tags each "Source: No
    # longer obtainable". Not brought back (checked: the official 0.4.0 and 0.5.0 notes, forum 3883495 / 3932540, and
    # Fextralife's copy of 0.5.0-0.5.5, read for the eight names). A third source (AUDIT30 A30-1): the game's
    # UniqueStashLayout hides each in league stashes (ShowIfEmptyChallengeLeague and ...Standard False on 10 of 449 rows:
    # these seven, Merit of Service and two old Guiding Palm rows; the current Guiding Palm is obtainable, the user 14 Nov,
    # and its old rows are variants the variant rules leave out).
    **{name: "can no longer drop since 0.3.0 (the 0.3.0 notes and poe2db agree; not reintroduced through 0.5.5)" for name in (
        "Infernoclasp", "Forbidden Gaze", "Thunderstep", "The Wailing Wall", "The Fallen Formation", "Wylund's Stake",
        "The Deepest Tower")},
    # The official 0.5.0 notes (forum 3932540): "The Road Warrior Unique Body Armour can no longer be obtained."; poe2db marks
    # it drop disabled (search excerpt); PoB tags it "No longer obtainable". The game's UniqueStashLayout still shows it in
    # league stashes (row 3, ShowIfEmptyChallengeLeague True: the one source that disagrees; AUDIT30 A30-4).
    "The Road Warrior": "can no longer be obtained since 0.5.0 (the 0.5.0 notes and poe2db agree)",
    # COV26, AUDIT30 A30-1 / AUDIT31 A31-2: four sources agree: UniqueStashLayout hides it in league stashes; poe2db "Limit:
    # Drop disabled"; PoB "Source: No longer obtainable"; the wiki's item data drop_enabled false, removal_version 0.3.0 (a
    # poe2wiki excerpt saying it "can drop anywhere" is older text).
    "Merit of Service": "drop-disabled since 0.3.0 (the game's stash layout, poe2db, PoB and the wiki's item data agree)",
    # COV26, the user settled it (14 Nov, a poe2db screenshot, "Limit: [Drop disabled]": "poe2db is almost always
    # trustworthy and says drop disabled ... I'd bet on these being disabled"): poe2db Drop disabled, the wiki's item data,
    # PoB's "No longer obtainable" and the user. The game's UniqueStashLayout still shows it in league stashes (True / True:
    # the one source that disagrees).
    "Blessed Bonds": "drop-disabled (poe2db, the wiki's item data and PoB agree; the user, 14 Nov)",
}


ARMOUR_SLOTS = ["Helmet", "Body Armour", "Gloves", "Boots"]
JEWELLERY_SLOTS = ["Amulet", "Ring 1", "Ring 2", "Belt"]
SLOT_TYPE = {"Helmet": "Helmet", "Body Armour": "Body Armour", "Gloves": "Gloves", "Boots": "Boots",
             "Amulet": "Amulet", "Ring 1": "Ring", "Ring 2": "Ring", "Belt": "Belt"}
TWO_HANDED = {"Bow", "Crossbow", "Staff", "Two Hand Axe", "Two Hand Mace", "Two Hand Sword", "Talisman"}
DEFENCE_LAYERS = {
    DefenceStyle.ARMOUR: {"Armour"}, DefenceStyle.EVASION: {"Evasion"},
    DefenceStyle.ENERGY_SHIELD: {"EnergyShield"}, DefenceStyle.ARMOUR_EVASION: {"Armour", "Evasion"},
    DefenceStyle.ARMOUR_ENERGY_SHIELD: {"Armour", "EnergyShield"},
    DefenceStyle.EVASION_ENERGY_SHIELD: {"Evasion", "EnergyShield"},
    DefenceStyle.HYBRID: {"Armour", "Evasion", "EnergyShield"},
}


@dataclass(frozen=True)
class ItemOption:
    name: str  # the unique's name, or the base name for a normal item
    base: str
    type: str
    sub_type: str | None
    raw: str
    unique: bool
    price: float | None  # divine; None in SSF, where prices don't apply
    confidence: str  # price confidence: high / medium / low, "found" for normal bases, "ssf"
    level: int
    rare: bool = False
    affixes: tuple[str, ...] = ()  # a rare's modifier lines
    runes: tuple[str, ...] = ()  # what's in its sockets
    # (SEARCHC1; THE USER 23 Nov: never an empty rune socket) the augments put in sockets no rune scored for, each with
    # why (Gear.fill_sockets): (name, "movement speed" / "defence" / "resistance" / "quality of life ..."), in `runes` too
    filler_runes: tuple[tuple[str, str], ...] = ()
    # (SEARCHC1) an extra-socket route's socket count (Gear.extra_socket_trial: the natural extra socket, or corrupted
    # for one more); 0 = the base's own count (rares.socket_count)
    sockets: int = 0
    anoints: tuple[str, ...] = ()  # notables it allocates by instilling (builder/search/anoints.py)
    variants: tuple[str, ...] = ()  # a unique's chosen variants, when the search chose them (radius.py)
    granted_assumed: int | None = None  # a rolled granted level assumed, not priced (granted_rolls.TOP_LEVEL)
    # (SEARCH25) a Runeforged / Runemastered copy of a unique (base_variants.offered_copies): its version ("Runemastered",
    # with its base row where the rows differ) and how its price was found (base_variants.copy_price). `name` stays the
    # unique's plain name, so everything keyed by it (bans, required uniques, rules) treats the copy as that unique
    version: str = ""
    price_note: str = ""
    # (SEARCH29) an Alloy on a rare (builder/search/alloys.py): its name, the mean outcome's DPS over the equipped (worst)
    # outcome's (Objective.dps reads it through alloys.ALLOY_FIELD) and what the result shows (typical outcome, worst case)
    alloy: str = ""
    alloy_scale: float = 1.0
    alloy_report: tuple[str, ...] = ()
    # (SEARCHB1) which augment `alloy` names: "alloy" (alloys.py) or "essence" (a Perfect Essence, essences.py); both are
    # a random modifier lost and a guaranteed one added, scored alike (gear.Gear.augment_trial)
    augment: str = "alloy"
    # (SEARCH30) runes socket-bound to the item (an influence rune whose affixes it carries: builder/search/influence.py):
    # they stay first in `runes` and are never replaced; `craft_route`: how its price was found (the craft route's steps)
    bound: tuple[str, ...] = ()
    craft_route: tuple[str, ...] = ()
    # (SEARCHB5; THE USER 23 Nov: "having empty mods on an item is stupid and wasteful") a rare's lines put in the affix
    # slots no scoring affix wanted (Gear.fill_utility): movement speed, defences, resistances, quality of life
    utility: tuple[str, ...] = ()
    beyond: float | None = None  # (MISSING9 O10) a pasted item dearer than the whole budget counts as owned: its price
    market: float | None = None  # (A67-610) an owned item's price before it was owned: what one more copy costs (missing9.copy_price)

    @property
    def granted_basis(self) -> str:
        """Where its rolled granted level comes from (models.granted_level_notes): "priced", "endgame" or "middle"."""
        return "priced" if granted_rolls.parse_label(self.variants) else "endgame" if self.granted_assumed else "middle"

    def describe(self) -> dict:
        described = {"name": self.name, "base": self.base, "type": self.type, "unique": self.unique, "rare": self.rare,
                     "price": self.price, "confidence": self.confidence, "affixes": list(self.affixes),
                     "runes": list(self.runes)}
        if self.anoints:
            described["anoints"] = list(self.anoints)
        if self.filler_runes:
            described["filler_runes"] = [{"name": name, "why": why} for name, why in self.filler_runes]
        if self.sockets:
            described["sockets"] = self.sockets
        if self.variants:
            described["variants"] = list(self.variants)
        if self.name in timeless_draw.VERSIONS and (seed := timeless_draw.seed_in(self.raw)):
            described["seed"] = seed  # (SEEDS1: which one; the shopping list searches for it)
        if self.granted_assumed:
            described["granted_level"] = self.granted_assumed  # an endgame copy, assumed until priced (granted_versions)
        if self.version:
            described["version"] = self.version
            described["price_note"] = self.price_note
        if self.bound:
            described["bound_runes"] = list(self.bound)
        if self.utility:
            described["utility_affixes"] = list(self.utility)
        if self.craft_route:
            described["craft_route"] = list(self.craft_route)
        if self.alloy:
            described[self.augment] = {"name": self.alloy, "dps_scale": round(self.alloy_scale, 4), "rows": list(self.alloy_report)}
        from builder.search import rares as described_rares  # (rares imports this module)

        if described_rares.masterwork_enabled() and any(described_rares.lower_tier(r) for r in self.runes):
            described["masterwork_prices"] = True  # (SEARCHB23: runes were priced with Masterwork upgrades: the report says how)
        if self.beyond is not None:
            described["beyond"] = self.beyond  # (MISSING9 O10)
        return described


VARIANT_LINE = re.compile(r"^\{variant:([\d,]+)\}(.*)$")


def unique_gaps_of(gaps: dict) -> dict[str, set[str]]:
    """Unique name -> its lines PoB ignores: PoB's gap rows (`gaps`: GameData.gaps / ledger.gap_list), the tool's own
    uniques' and the 1.0 preview uniques' (Context.unique_gaps; SEEDFIX1: shared with the pasted-code path, which has no
    Context on the page's inspect)."""
    found: dict[str, set[str]] = {}
    for gap in gaps.get("uniques", []):
        found.setdefault(gap["unique"], set()).add(gap["line"])
    # (COVU3) the uniques the tool adds (tool_uniques.json) have no rows in PoB's gaps: their ignored lines from PoB's
    # ModCache (coverage.tool_unique_gaps), so their ledger stand-ins apply (The Master's Reach's Open Weakness recoup)
    from builder.ledger.coverage import tool_unique_gaps
    for name, lines in tool_unique_gaps().items():
        found.setdefault(name, set()).update(lines)
    # (COV81) and the 1.0 preview uniques' 1.0 text (coverage.preview_unique_gaps: Blueflame Bracers' Cold to Ignite)
    from builder.ledger.coverage import preview_unique_gaps
    for name, lines in preview_unique_gaps().items():
        found.setdefault(name, set()).update(lines)
    return found


_TAGS = re.compile(r"^(?:\{[^}]*\})*")


def unique_ledger_lines(name: str, raw: str, ignored: set[str], rolled: bool = False) -> tuple[list[str], list[str]]:
    """Context.corrected_raw's ledger pass on a unique's text: (its lines with `pob_wrong` lines replaced in place, the
    stand-ins for the lines PoB ignores, to go at the end). `ignored`: the unique's gap lines, as the data's unique text
    words them, with ranges ("(200-300)% increased Magnitude of Ignite inflicted with this weapon").
    (SEEDFIX1) `rolled`: the text is a PASTED item (PoB's export, its rolls fixed: "240% increased ..."), so a line
    matches a gap line by its template (numbers as #), and a stand-in whose template the text already carries isn't added
    again (a tool result pasted back holds its earlier stand-ins, perhaps rolled differently from the range: no line
    twice)."""
    from builder.ledger.items import template

    lines, added = [], []
    # (ITEMS14, AUDIT93 HOLD A67-290) a stand-in the text already carries isn't added again: items10's 1.0 implicit
    # rebuild writes PoB's wording after a line PoB can't read (IMPLICIT_LEDGER_10), and Spinehail's Pierce line, a gap
    # row too, read 2 Pierces for 1
    have = {_TAGS.sub("", x).strip() for x in raw.split("\n")}
    if rolled:
        ignored_templates = {template(x) for x in ignored}
        have_templates = {template(x) for x in have}
    for line in raw.split("\n"):
        prefix, text = re.match(r"^((?:\{[^}]*\})*)(.*)$", line).groups()
        gap = text in ignored or (rolled and text.strip() and template(text) in ignored_templates)
        if gap and (translated := translate(text)) and translated[0].on_items:
            # (`share:` lines as their item stand-ins since COV17: ledger.item_lines)
            for extra in item_lines(translated[1]):
                bare = _TAGS.sub("", extra).strip()
                if bare in have or (rolled and template(bare) in have_templates):
                    continue
                added.append(prefix + extra)  # (two gap lines with one stand-in each count, as for the data's text)
        elif rolled and "{disabled}" in prefix:
            pass  # (a pasted result's line the ledger switched off already)
        elif fixed := wrong(text, name):
            # (COV83: an `all_lines` entry's several lines each keep the variant tags)
            line = ("\n".join(prefix + part for part in fixed[1].split("\n")) if fixed[1] is not None
                    else prefix + "{disabled}" + text)
        lines.append(line)
    return lines, added


def implicit_variants(implicit: str | None) -> list[tuple[int, str]]:
    """A base's implicit variants (Absent Amulet: one of 7 granted skills, Cast on Critical, Archmage, ...), each with its
    line untagged."""
    return [(int(k), m.group(2)) for line in (implicit or "").splitlines() if (m := VARIANT_LINE.match(line))
            for k in m.group(1).split(",")]


def implicit_variant(implicit: str | None, variant: int | None = None) -> str:
    """The implicit with only `variant`'s line, untagged (none without one). PoB applies none of a variant base's
    granted skills while the text carries every {variant:n} line (probe, 8 Nov), and one variant is all an item has."""
    lines = []
    for line in (implicit or "").splitlines():
        m = VARIANT_LINE.match(line)
        if m is None:
            lines.append(line)
        elif variant is not None and str(variant) in m.group(1).split(","):
            lines.append(m.group(2))
    return "\n".join(lines)


def normal_item(base: dict) -> str:
    """A normal (white) base, with its implicit: PoB doesn't add implicits by itself."""
    from builder.search.rares import quality_lines  # (20% quality where currency raises it: rares.QUALITY_TYPES)

    implicit = implicit_variant(base.get("implicit"))
    if not implicit:
        return "\n".join(["Rarity: Normal", base["name"], *quality_lines(base)])
    lines = [re.sub(r"\((-?\d+(?:\.\d+)?)-(-?\d+(?:\.\d+)?)\)",
                    lambda m: str(int(round((float(m.group(1)) + float(m.group(2))) / 2))) if "." not in m.group(0)
                    else f"{(float(m.group(1)) + float(m.group(2))) / 2:.1f}", line) for line in implicit.splitlines()]
    from builder.ledger.items import corrected_item  # ledger translations on the implicit (COV2)

    return corrected_item("\n".join(["Rarity: Normal", base["name"], *quality_lines(base), f"Implicits: {len(lines)}",
                                      *lines]))



def preview_data(request: BuildRequest) -> GameData:
    """(PREVIEW1, a hook on loan from SEARCH) The game data a request sees: with the 1.0 preview switch on
    (request.preview_1_0, off by default), the preview gems join its gem list and the 1.0 weapon classes count as
    released (builder/preview; builder/data/rules.py set_preview). Every Context sets the switch, so a request without
    it puts the 0.5.5 rules back in this process."""
    from builder import preview

    data = GameData()
    set_preview(preview.on(request))
    return preview.add_class(preview.add_uniques(preview.add_gems(data))) if preview.on(request) else data  # (R10 NEWD1: Duelist)


def gem_of(ctx, name: str | None, skill_id: str | None = None) -> dict:
    """Context.gem_for for any context-like object (a test's stand-in may carry all_gems only): by the granted effect
    id first (gems_by_skill_id), else by name (all_gems); {} when neither finds one (COV31)."""
    by_id = getattr(ctx, "gems_by_skill_id", None) or {}
    by_name = getattr(ctx, "all_gems", None) or {}
    return (skill_id and by_id.get(skill_id)) or (name and by_name.get(name)) or {}


def gem_named(ctx, name: str | None) -> dict:
    """(U344) The gem row of a skill IN THE BUILD, whoever gives it: the socketable gems (ctx.gems) first, then every gem PoB
    knows (ctx.any_gems: a weapon's, an ascendancy's, a passive's own skill), then the one whose skill goes by this name
    (ctx.all_gems, PoB's baseTypeName: the skill "Fragments of the Past" is gem "Fragments Of The Past"); {} for none.
    What may be socketed or offered is another question: that is ctx.gems alone."""
    if not name:
        return {}
    for table in ("gems", "any_gems", "all_gems"):
        if gem := (getattr(ctx, table, None) or {}).get(name):
            return gem
    return {}


def skill_types_of(ctx, name: str | None) -> list[str]:
    """(SEARCH40, the manager's 24 Nov 17:01 fix 3) A skill's types by name: its gem's (gem_named), else, for a part that
    is no gem (Dark Effigy's Vile Effusion), the skill's own in PoB's data (ctx.part_types, U344). Types aren't a socketing
    question: before, readers of ctx.gems' skillTypes got [] for Maul and Molten Crash (PoB marks them fromItem, so
    Context.gems leaves them out; GEM39), and anything keyed on a Bear skill's types missed them. For any context-like
    object (a test's stand-in may carry gems only)."""
    if not name:
        return []
    gem = gem_named(ctx, name)
    return list(gem.get("skillTypes") or []) if gem else sorted((getattr(ctx, "part_types", None) or {}).get(name) or ())


# (FIXUP2 row 1, PARSE5's find, an UNDERCOUNT) The game's own Strike skill type (game 27404403 ActiveSkillType row 17
# "Strike"; KeywordPopups 75: "A Strike is a [Melee] attack that directly hits with weapons or body parts. [Slam]
# attacks do not count as Strikes") is PoB's MeleeSingleTarget: the 1.0 overlay's Global.lua gives both names one value
# (Strike = 21, SkillTypeAlias Strike -> MeleeSingleTarget) and the bridge names a value by PoB's name (skillTypeList),
# so a skill's types say "MeleeSingleTarget" and NEVER "Strike" (checked: every skillTypes of the tool's gems.json,
# 1.0 data f8cdfed8; Ice Strike POE2T29733). Readers that tested "Strike" never fired for any Strike. Both names count.
# (checked: the 1.0 overlay's 70 player skills with SkillType.Strike are all MeleeSingleTarget-named in gems.json, no
# Slam among them; every active gem's "strike" GemTag matches the type both in 1.0 and in PoB 0.5's own data except
# gems whose Strike is a granted skill (Nightmare -> Shade Whip); supports carry the tag as "supports Strikes")
STRIKE_TYPES = frozenset({"Strike", "MeleeSingleTarget"})

# (FIXUP2, the manager 16 Dec 07:10: every skill type the 1.0 game renamed) The 1.0 overlay's Global.lua SkillTypeAlias:
# the game's new name -> PoB's name at the same value. The bridge names every value by PoB's name, so a reader testing
# the NEW name never matches (Potential's "Hit" skills, a Trap's "ThrowsTrap"). has_type reads both. (checked: the
# overlay's whole SkillType table, game-27404403 Global.lua 626-630: these five are the renames PBEXPORT2's diff of the
# game's ActiveSkillType ids against PoB's enum found, the other 1.0 additions are new values with no PoB twin; no second
# source lists renames (UNVERIFIED beyond that diff); test_fixup2_types keeps this dict equal to the file's SkillTypeAlias)
SKILL_TYPE_ALIASES_10 = {"Hit": "Damage", "ShieldSkill": "RequiresShield", "Strike": "MeleeSingleTarget",
                         "ThrowsTrap": "Trapped", "TriggersOtherSkill": "Triggers"}
_POB_TO_10 = {pob: new for new, pob in SKILL_TYPE_ALIASES_10.items()}


def has_type(types, name: str) -> bool:
    """Whether a skill-type list holds the type `name` under its 1.0 name or PoB's (SKILL_TYPE_ALIASES_10)."""
    have = set(types or ())
    return name in have or SKILL_TYPE_ALIASES_10.get(name, _POB_TO_10.get(name, name)) in have


def has_strike_type(types) -> bool:
    """Whether a skill-type list holds the game's Strike type under either name (STRIKE_TYPES)."""
    return has_type(types, "Strike")


def is_strike(ctx, name: str | None) -> bool:
    """(FIXUP2) Whether skill `name` is a Strike: its types hold the Strike type (STRIKE_TYPES) or its gem carries the
    game's "strike" GemTag (GemTags row 32). Read from ctx.gems, then ctx.any_gems, as skill_types_of: a Strike a form,
    an item or a weapon grants (Maul, Rend, Shred, Stormhunt, Tasalio's Charge, Infernal Step, Crushing Fear) is not in
    ctx.gems, so a reader of ctx.gems' tags alone missed it."""
    if not name:
        return False
    if has_strike_type(skill_types_of(ctx, name)):
        return True
    gem = (getattr(ctx, "gems", None) or {}).get(name) or (getattr(ctx, "any_gems", None) or {}).get(name) or {}
    tags = gem.get("tags") or []
    return "strike" in {str(t).lower() for t in (tags if isinstance(tags, (list, tuple, set)) else list(tags))}


# (MECHR63) Context.skill_source: a source the build already has before the list's first
SOURCE_THE_BUILD_HAS = os.environ.get("POE2_SOURCE_THE_BUILD_HAS", "1") != "0"
SOURCE_LOOKS = 2000  # (MECHR64) the most arrangements Context._sources_together tries when some sources have no slot


def worn_uniques(xml: str) -> frozenset[str]:
    """(MECHR63) The names of the uniques a PoB build's active item set wears."""
    items = ElementTree.fromstring(xml).find("Items")
    if items is None:
        return frozenset()
    sets = items.findall("ItemSet")
    worn = next((s for s in sets if s.get("id") == items.get("activeItemSet")), sets[0] if sets else items)
    held = {slot.get("itemId") for slot in worn.iter("Slot")}
    names = set()
    for item in items.findall("Item"):
        lines = [line.strip() for line in (item.text or "").strip().splitlines()]
        rarity = next((i for i, line in enumerate(lines) if line.upper() in ("RARITY: UNIQUE", "RARITY: RELIC")), None)
        if item.get("id") in held and rarity is not None and rarity + 1 < len(lines):
            names.add(lines[rarity + 1])
    return frozenset(names)


class Context:
    def __init__(self, payload: dict) -> None:
        self.payload = payload
        self.request = BuildRequest.model_validate(payload["request"])
        self.data = preview_data(self.request)
        # (MAINRULE3) a named skill part ("Chayula's Will") is its gem (Archon of Chayula) everywhere the search reads the
        # request (constraints.fold_skill_parts; compile_request folds the same way and says so)
        from builder.request.constraints import fold_skill_parts

        if self.data is not None:  # (MAINRULE5: a test's stand-in preview_data gives None; real calls always GameData)
            self.request = fold_skill_parts(self.request, self.data)[0]
        self.unique_prices: dict[str, list] = payload.get("unique_prices") or {}
        # (SEARCH25) Runeforged / Runemastered copies' prices, {copy_key: [divine, listings, confidence, how]} (copy_prices)
        self.copy_prices: dict[str, list] = payload.get("copy_prices") or {}
        self.gem_prices: dict[str, float] = payload.get("gem_prices") or {}
        self.augment_prices: dict[str, float] = dict(payload.get("augment_prices") or {})
        # (UI5) the market prices, owned ones too: State.spent charges the copies beyond the owned entries, the
        # shopping list shows them (run.report_prices)
        self.augment_market: dict[str, float] = dict(self.augment_prices)
        # Trade prices of specific versions of a unique (builder/data/unique_versions.py)
        self.unique_versions: dict[str, dict] = payload.get("unique_versions") or {}
        missing9.settle(self)  # (MISSING9 O10; THE USER 24 Dec: a required item dearer than the whole budget is owned)
        # (UI3; THE USER 10 Dec) augments the user owns (request.owned_augments): price 0 where the search weighs a
        # rune (its first copies are the user's); (UI5) each entry frees ONE copy: State.spent adds the copies beyond
        for name in getattr(self.request, "owned_augments", None) or []:
            self.augment_prices[name] = 0.0
        self.emotion_prices: dict[str, float] = payload.get("emotion_prices") or {}  # Liquid Emotions, for anoints
        self.alloy_prices: dict[str, float] = payload.get("alloy_prices") or {}  # (SEARCH29) Alloys, builder/search/alloys.py
        self.essence_prices: dict[str, float] = payload.get("essence_prices") or {}  # (SEARCHB1) Perfect Essences, essences.py
        # (SEARCH30) bones and Omens for Desecrated affixes, builder/search/desecrated.py
        self.desecration_prices: dict[str, float] = payload.get("desecration_prices") or {}
        # (SEARCH30) Chaos / Exalted / Annulment Orbs and the side Omens for influence affixes, builder/search/influence.py
        self.influence_prices: dict[str, float] = payload.get("influence_prices") or {}
        self.rare_model = rare_prices.RarePriceModel.from_payload(payload.get("rare_model"))
        self.rare_model.materials = dict(payload.get("craft_prices") or {})
        rare_prices.use(self.rare_model)

    @cached_property
    def compiled(self) -> CompiledRequest:
        return compile_request(self.request, self.data)

    @property
    def ssf(self) -> bool:
        return self.request.budget.ssf

    @property
    def level(self) -> int:
        return self.request.level

    @cached_property
    def price_cap(self) -> float:
        """Most any single purchase may cost: the whole budget (one item may take all of it), or no cap without a number.
        THE USER (22 Nov ~23:50): "don't put any caps on budget, if I want to spend 1600div on a build, the tool should
        build for that. if I don't put a number in for the budget, it should make me the best possible build without
        looking at costs". No per-item or tier cap (the old one held each item to 1 / 20 / 300 div by gear tier, so a
        lineage support such as Her Declaration, 339 div, was never offered at the default tier)."""
        return self.budget

    @property
    def budget(self) -> float:
        divines = self.request.budget.divines
        return math.inf if divines is None or self.ssf else divines

    # Gems -------------------------------------------------------------------------------------

    @cached_property
    def gems(self) -> dict[str, dict]:
        """Gems a player can socket at the requested level, by name. PoB's legacy gems are left out, except those
        LIVE_LEGACY names (checked live against the game files and a second source); GONE_GEMS are left out too (and,
        under the 1.0 rules, GONE_GEMS_10: gone_gems()). PoB's item-granted skills are left out, except the
        ITEM_SKILL_GEMS the game now gives as gems (Living Bomb)."""
        gems = {}
        gone, given = gone_gems(), {**ITEM_SKILL_GEMS, **(granted_sources.TALISMAN_BASICS if _rules10_on() else {})}
        for gem in self.data.gems:
            if (gem.get("fromItem") and gem["name"] not in given) or gem.get("fromTree") \
                    or (gem.get("legacy") and gem["name"] not in LIVE_LEGACY) or gem["name"] in gone:
                continue
            if (gem.get("levelRequirement") or 0) > self.level:
                continue
            if gem["name"] in OWN_FAMILY_10 and _rules10_on():  # (R10 GEM77: Inferno's own category, line 1243)
                gem = {**gem, "families": list(OWN_FAMILY_10[gem["name"]])}
            gems.setdefault(gem["name"], gem)
        return gems

    @cached_property
    def any_gems(self) -> dict[str, dict]:
        """Every gem by name, also those a passive or item grants (Hollow Form): for reading a group's skill types."""
        gems = dict(self.gems)
        for gem in self.data.gems:
            if not gem.get("legacy") or gem["name"] in LIVE_LEGACY:
                gems.setdefault(gem["name"], gem)
        return gems

    @cached_property
    def owned_counts(self) -> dict[str, Counter]:
        """(UI5; THE USER 10 Dec: "if 'owned' is checked, it means that copy is free. if I own two of something and want
        them both used in a build, then I'll add another") how many copies of each name the user owns: one per entry in
        request.owned_gems / owned_augments / owned_uniques."""
        request = self.request
        return {kind: Counter(getattr(request, f"owned_{kind}", None) or ()) for kind in ("gems", "augments", "uniques")}

    def gem_price(self, name: str, owned: bool = True) -> tuple[float | None, str] | None:
        """Price of a gem that costs real currency (lineage supports); None if it can't be bought
        within the caps. Ordinary gems are cheap and priced at 0 ("found"). `owned` False: the market price of a gem
        the user owns (UI5: State.spent charges the copies beyond the owned entries), whatever the budget (A67-610: above it
        a further copy had no price, and no price counts as 0)."""
        gem = self.gems.get(name)
        if gem is None:
            return None
        if owned and name in (getattr(self.request, "owned_gems", None) or ()):  # (UI3; THE USER 10 Dec) price 0
            return 0.0, "owned"
        if not gem.get("lineage"):
            return 0.0, "found"
        if self.ssf:
            return None if self.request.budget.gear_tier == GearTier.LEAGUE_START else (None, "ssf")
        price = self.gem_prices.get(name)
        if price is None or (owned and price > self.price_cap):
            return None  # unpriced items are never treated as free
        return price, "exchange"

    @cached_property
    def all_gems(self) -> dict[str, dict]:
        """Every gem by name, including skills only passives or items grant, and also by PoB's baseTypeName where it
        differs: an item's "Grants Skill" line names the skill as the game does, which PoB's gem data keeps as
        baseTypeName (the Sceptres' "Skeletal Warrior Minion" is gem "Skeletal Warrior", The Last Lament's "Compose
        Requiem" gem "Requiem"; PoB's ModParser grants them by that name, gemIdLookup). A real gem name always wins,
        and templated names ("Companion: {0}") are skipped."""
        gems: dict[str, dict] = {}
        for gem in self.data.gems:
            gems.setdefault(gem["name"], gem)
        for gem in self.data.gems:
            alias = gem.get("baseTypeName")
            if alias and "{" not in alias:
                gems.setdefault(alias, gem)
        return gems

    @cached_property
    def part_types(self) -> dict[str, frozenset[str]]:
        """(U344) {skill name: its types} from PoB's skill data, for the parts that are no gem (skill_parts.types_by_name)."""
        from builder.data import skill_parts

        return skill_parts.types_by_name()

    @cached_property
    def gems_by_skill_id(self) -> dict[str, dict]:
        """Every gem by its granted effect id (gems.json's grantedEffectId, one gem each): four names are shared by two
        gems (Lightning Bolt, Mace Strike, Spear Stab, Unleash: COV30), so a by-name read can find the wrong one."""
        return {gem["grantedEffectId"]: gem for gem in self.data.gems if gem.get("grantedEffectId")}

    def gem_for(self, name: str | None, skill_id: str | None = None) -> dict:
        """The gem of a skill: by its granted effect id when the caller has it (a group's gem, an active skill: the
        bridge's skillId), else by name (all_gems); {} when neither finds one."""
        return gem_of(self, name, skill_id)

    def skill_types(self, name: str | None) -> list[str]:
        """A skill's types: ctx.gems, then ctx.any_gems (skill_types_of; SEARCH40)."""
        return skill_types_of(self, name)

    @cached_property
    def granted_by(self) -> dict[str, list[tuple[str, str, str | None]]]:
        """Skill name -> [(kind, source name, ascendancy)] for skills a passive ("passive"), a
        unique ("unique") or every base of an item type ("base", the type: every Spear's implicit grants
        Spear Throw, which PoB gives any Spear main hand, CalcSetup's default attacks) grants. A skill
        only some bases of a type grant (a Withered Wand's Chaos Bolt; granting_bases names them) is listed as
        "bases" with the type: the gear search keeps that slot to those bases (inner.Search, SlotSpec.bases). (U270) A skill
        that only a rare's suffix gives is listed as "mod" with the suffix's row id (granted_sources)."""
        grants: dict[str, list[tuple[str, str, str | None]]] = {}
        pattern = re.compile(r"Grants Skill: (?:Level \S+ )?(.+?)\s*$")
        for (kind_of, skill), names in sorted(self._base_grants.items()):
            whole = len(names) == sum(1 for b in self.data.bases if b["type"] == kind_of and not b.get("hidden"))
            grants.setdefault(skill, []).append(("base" if whole else "bases", kind_of, None))
        for node in self.data.tree["nodes"]:
            for line in node.get("stats") or []:
                if m := pattern.search(line):
                    grants.setdefault(m.group(1), []).append(("passive", node["name"], node.get("ascendancy")))
            # (MECHR61) what an alternate ascendancy gets in the node's place (Abyssal Lich's Steward of Kulemak on the
            # Lich's Price of Power: "Grants Skill: Abyssal Apparition"), which was refused as granted by nothing
            for owner, other in (node.get("variants") or {}).items():
                for line in (other.get("stats") or []) if owner in self.class_of else []:
                    if m := pattern.search(line):
                        grants.setdefault(m.group(1), []).append(("passive", other["name"], owner))
        for unique in self.data.uniques:
            for line in unique["raw"].splitlines():
                if m := pattern.search(re.sub(r"\{[^}]*\}", "", line)):
                    grants.setdefault(m.group(1), []).append(("unique", unique["name"], None))
        # (MAINRULE3) the 1.0 virtual ascendancy nodes (preview/new_nodes.py: Herald of the Dreamer grants Herald of
        # Chayula), which the 0.5 tree doesn't hold
        from builder.preview import new_nodes

        for node, skill, ascendancy in new_nodes.grants():
            if ("passive", node, ascendancy) not in grants.get(skill, []):
                grants.setdefault(skill, []).append(("passive", node, ascendancy))
        # (SEARCH36; the manager's 09:55 22 Nov, MECHB54's sweep) a line naming the skill by PoB's baseTypeName also
        # grants the gem of that name: The Last Lament's "Compose Requiem" is gem "Requiem" (all_gems), which was refused
        # as "no passive or unique grants it". Only for a gem no player can socket (not in self.gems): the Sceptres'
        # "Skeletal Warrior Minion" names gem "Skeletal Warrior", which stays an ordinary gem with no grant entries
        for name, entries in list(grants.items()):
            gem = self.all_gems.get(name)
            if gem and gem["name"] != name and gem["name"] not in self.gems:
                own = grants.setdefault(gem["name"], [])
                own += [e for e in entries if e not in own]
        if _rules10_on():
            granted_sources.add_sources(self, grants)  # (U270: default attacks, an item a passive gives, a rare's suffix)
        return grants

    @cached_property
    def _base_grants(self) -> dict[tuple[str, str], tuple[str, ...]]:
        """(item type, skill) -> the non-hidden bases of that type whose implicit grants the skill (Vendor PoB
        Data/Bases: "Grants Skill: Level (1-20) Chaos Bolt" on Withered / Critical / Frigid / Torture Wand)."""
        pattern = re.compile(r"Grants Skill: (?:Level \S+ )?(.+?)\s*$")
        found: dict[tuple[str, str], list[str]] = {}
        for base in self.data.bases:
            if base.get("hidden"):
                continue
            for line in (base.get("implicit") or "").splitlines():
                if not line.startswith("{") and (m := pattern.match(line)):
                    found.setdefault((base["type"], m.group(1)), []).append(base["name"])
        return {key: tuple(names) for key, names in found.items()}

    def granting_bases(self, skill: str, item_type: str) -> tuple[str, ...]:
        """The bases of `item_type` whose implicit grants `skill` (all of them for Spear Throw on a Spear)."""
        return self._base_grants.get((item_type, skill), ())

    def passive_homes(self, source: str, ascendancy: str | None) -> set[str] | None:
        """(MECHR61) The ascendancies that can take the granting passive `source` of `ascendancy` (granted_by's row): that
        one, and those sharing its start node unless they get another passive in its place (Abyssal Lich on the Lich's
        nodes). None: a main-tree passive."""
        if ascendancy is None:
            return None
        members = ascendancy_groups(self.data).get(ascendancy, {ascendancy})
        nodes = [n for n in self.data.tree["nodes"] if n.get("ascendancy") in members]
        homes = {a for a in members
                 if any(self.node_as(n, self.class_of.get(a), a).get("name") == source for n in nodes)}
        return homes or {ascendancy}  # (a 1.0 virtual node, new_nodes.grants: not in the 0.5 tree)

    @cached_property
    def needs_ascendancy(self) -> dict[str, tuple[str, frozenset[str]]]:
        """(MECHR61) {what the request requires: (the passive it comes from, the ascendancies that can have it)}: each
        required ascendancy passive, and each required skill no socketable gem, main-tree passive, unique or weapon base
        gives (every item and passive the request bans left out)."""
        found: dict[str, tuple[str, frozenset[str]]] = {}
        rules = passive_rules(self.data)
        for name in self.compiled.request.require.passives:
            homes = (rules.get(name) or {}).get("ascendancies")
            if homes is not None:
                found[name] = (name, frozenset(homes))
        filters = self.compiled.filters
        for skill in self.compiled.request.require.skills:
            if skill in self.gems:
                continue
            homes, sources = set(), []
            for kind, source, ascendancy in self.granted_by.get(skill, []):
                if kind == "passive" and source in filters.forbidden_passives:
                    continue
                if kind == "unique" and (source in filters.forbidden_uniques or gone_unique(
                        source, next((u["raw"] for u in self.data.uniques if u["name"] == source), None))):
                    continue
                if kind in ("base", "bases") and source in filters.forbidden_item_classes:
                    continue
                own = self.passive_homes(source, ascendancy) if kind == "passive" else None
                if own is None:  # (any ascendancy can have it)
                    break
                homes |= own
                sources.append(source)
            else:
                if homes:
                    found[skill] = (" or ".join(dict.fromkeys(sources)), frozenset(homes))
        return found

    @cached_property
    def ascendancies(self) -> list[str]:
        """(MECHR61; THE USER 14 Dec, "every granted skill must be choosable") The allowed ascendancies that can have every
        ascendancy passive the request requires and every required skill only such a passive grants. Before, a required
        Blood Reservoir (Blood Mage) was accepted, but the open screen tried every skill on the FIRST allowed ascendancy
        (Abyssal Lich) and setups on every other one followed, none of which can ever hold it (POE2T36852: 10 of 10
        such skills missing). Empty when no one ascendancy has them all: ascendancy_conflict says why."""
        allowed = list(self.compiled.filters.ascendancies)
        for _, homes in self.needs_ascendancy.values():
            allowed = [a for a in allowed if a in homes]
        return allowed

    @property
    def ascendancy_conflict(self) -> str | None:
        """Why no allowed ascendancy can have all the request requires, in plain words; None when one can."""
        if self.ascendancies or not self.needs_ascendancy or not self.compiled.filters.ascendancies:
            return None
        parts = [f"{name} needs {' or '.join(sorted(homes))}" + (f" (the passive {source})" if source != name else "")
                 for name, (source, homes) in self.needs_ascendancy.items()]
        return ("no one ascendancy this request allows can have everything you require: " + "; ".join(parts)
                + ". Allow that ascendancy, or drop one of them")

    def skill_source(self, skill: str, ascendancy: str | None = None) -> tuple[str, str, str | None] | None:
        """For a skill no gem gives, the first allowed passive or unique that grants it. (MECHR61) With `ascendancy` (the
        setup's), the first one a build of it can have: Life Remnants comes from Sanguimancy on a Blood Mage, from The
        Covenant on anyone else.

        (MECHR63) A source the build already has comes before the list's order: a unique the request requires or picks,
        then an allowed passive, then a unique the pasted build wears, then the list's first unique. THE USER's request
        requires Impurity and Duskblight (Boots, "Grants Skill: Impurity"); the list's first unique for Impurity is Palm of
        the Dreamer, a Sceptre, so the setup had to hold one, their off-hand sword (+22 Dexterity) went out for a Normal
        Sceptre, and the build they wear became unusable (Dexterity 72 of 82; four gems lowered a level at the end).
        POE2_SOURCE_THE_BUILD_HAS=0: the list's order alone (before).

        (MECHR64, A67-546: a build lost) And a source must have a free slot beside everything else the request puts on the
        build (_sources_together): required Impurity and Wanderlust (Boots) with a pasted Duskblight (Boots) took
        Duskblight, which had no slot, so the build had no Impurity; Palm of the Dreamer, a Sceptre, fits."""
        found = self.skill_sources(skill, ascendancy)
        if len(found) > 1 and SOURCE_THE_BUILD_HAS:
            return self._sources_together(skill, ascendancy).get(skill, found[0])
        return found[0] if found else None

    def _sources_together(self, skill: str, ascendancy: str | None) -> dict[str, tuple[str, str, str | None]]:
        """(MECHR64, A67-546) The sources of the required granted skills (and of `skill`), chosen together: each skill's
        best (skill_sources' order) such that all have a slot (required_items.sources_fit); a skill left out has none that
        fits beside the rest, and skill_source keeps its first, whose missing slot the run then names."""
        from builder.search import required_items

        filters = self.compiled.filters
        wanted = [s for s in dict.fromkeys([*self.request.require.skills, skill]) if s not in self.gems]
        key = (tuple(wanted), ascendancy, frozenset(filters.forbidden_uniques), frozenset(filters.forbidden_passives))
        cache = self.__dict__.setdefault("_sources_chosen", {})
        if key in cache:
            return cache[key]
        lists = [(s, found) for s in wanted if (found := self.skill_sources(s, ascendancy))]
        lists.sort(key=lambda row: len(row[1]))  # (the skills with the fewest sources first; then the request's order)
        persistent = {s: "Persistent" in ((self.all_gems.get(s) or {}).get("skillTypes") or []) for s, _ in lists}
        best: dict[str, tuple[str, str, str | None]] = {}
        looks = 0

        def place(at: int, chosen: dict) -> bool:
            nonlocal best, looks
            if len(chosen) > len(best):
                best = dict(chosen)
            if at == len(lists):
                return len(chosen) == len(lists)
            name, found = lists[at]
            for source in found:
                looks += 1
                trial = {**chosen, name: source}
                if looks <= SOURCE_LOOKS and required_items.sources_fit(
                        self, [(s[1], persistent[n]) for n, s in trial.items() if s[0] == "unique"]) and place(at + 1, trial):
                    return True
            return len(chosen) + len(lists) - at - 1 > len(best) and place(at + 1, chosen)  # (this one has no slot)

        place(0, {})
        cache[key] = best
        return best

    def skill_sources(self, skill: str, ascendancy: str | None = None) -> list[tuple[str, str, str | None]]:
        """The allowed passives and uniques that grant a skill, the best source first (skill_source)."""
        found = []
        for kind, source, home in self.granted_by.get(skill, []):
            if kind == "passive" and source not in self.compiled.filters.forbidden_passives:
                if ascendancy is not None and (homes := self.passive_homes(source, home)) and ascendancy not in homes:
                    continue
                found.append((kind, source, home))
            if kind == "unique" and source not in self.compiled.filters.forbidden_uniques and not gone_unique(
                    source, next((u["raw"] for u in self.data.uniques if u["name"] == source), None)):
                found.append((kind, source, home))
        if len(found) > 1 and SOURCE_THE_BUILD_HAS:
            named, worn = self.named_uniques, self.pasted_uniques
            found.sort(key=lambda s: 0 if s[0] == "unique" and s[1] in named else 1 if s[0] == "passive"
                       else 4 if afford.too_dear(self, s[1])  # (ITEMS30, D45: one the budget can pay for comes first)
                       else 2 if s[1] in worn else 3)  # (a stable sort: the list's order within each)
        return found

    @cached_property
    def named_uniques(self) -> frozenset[str]:
        """(MECHR63) The uniques the request puts on the build: required ones, the weapon unique and slot picks."""
        request = self.compiled.request
        picks = (getattr(pick, "unique", None) for pick in getattr(request, "slot_picks", None) or [])
        return frozenset(n for n in (*request.require.uniques, getattr(request, "weapon_unique", None), *picks) if n)

    @cached_property
    def pasted_uniques(self) -> frozenset[str]:
        """(MECHR63) The uniques the request's PoB code wears (its active item set); none without a code."""
        if not self.request.seed_code:
            return frozenset()
        from builder.pob import codes

        try:
            return worn_uniques(codes.decode(self.request.seed_code))
        except (ValueError, zlib.error, ElementTree.ParseError):  # (setup_seed reports an unreadable code)
            return frozenset()

    def allowed_gem(self, name: str) -> bool:
        return name in self.gems and name not in self.compiled.filters.forbidden_gems

    @cached_property
    def persistent_candidates(self) -> list[str]:
        """Persistent skills (auras, heralds, buffs) that need no trigger setup: candidates for
        spare Spirit. Meta gems need a socketed skill to do anything and aren't proposed yet; buffs
        you press to release what they stored (Iron Ward) are buttons, not spare-Spirit fillers."""
        names = []
        for name, gem in self.gems.items():
            types = set(gem["skillTypes"])
            if gem["support"] or "Persistent" not in types or "Meta" in types or name in PRESSED_PERSISTENT:
                continue
            if self.allowed_gem(name) and self.gem_price(name) is not None:
                names.append(name)
        return sorted(names)

    # Items ------------------------------------------------------------------------------------

    @cached_property
    def bases_by_name(self) -> dict[str, dict]:
        return {b["name"]: b for b in self.data.bases}

    def _base_ok(self, base: dict, unique: bool = False, level: int | None = None) -> bool:
        """PoB hides a base only a unique uses (Forgotten Warden's Primal Markings, Loreweave's Ornate Ringmail): never a
        normal item, but its unique is (it's offered only with a market price, so only while it's in the game). `level`: the
        unique's own (U706, unique_levels)."""
        req = base.get("req") or {}
        return ((unique or not base.get("hidden")) and ((req.get("level") or 0) if level is None else level) <= self.level
                and base["type"] not in self.compiled.filters.forbidden_item_classes)

    def _style_ok(self, base: dict | None) -> bool:
        """Armour pieces must only carry the defence layers the requested style allows."""
        style = DefenceStyle(self.request.defence)
        if style == DefenceStyle.ANY or base is None or base["type"] not in SLOT_TYPE.values():
            return True
        layers = {k for k, v in (base.get("armour") or {}).items() if k in ("Armour", "Evasion", "EnergyShield") and v}
        return layers <= DEFENCE_LAYERS[style]

    @cached_property
    def gaps(self) -> dict:
        """PoB's own list of passive and unique lines it doesn't calculate. (GGG1 3c) GameData.gaps: on tree 1_0 its
        passive lines are the loaded 1_0 tree's."""
        return self.data.gaps if hasattr(self.data, "gaps") else gap_list(self.data.dir)

    @cached_property
    def passive_corrections(self) -> list[dict]:
        """Ledger translations for ignored passive lines, and replacements for tree lines PoB parses wrongly (`drop`:
        the line whose parsed modifiers the bridge removes): [{id, entry, lines[, drop]}] for the bridge."""
        found = []
        for gap in self.gaps.get("passives", []):
            if translated := translate(gap["line"], tree=True):  # (TREAD4: items_only entries skipped)
                found.append({"id": gap["id"], "entry": translated[0].id, "lines": translated[1]})
        from builder.search.passive_models import wrong_tree_lines  # (COV-B: tree lines PoB parses wrongly)
        return found + wrong_tree_lines(self.data.tree["nodes"])

    @cached_property
    def unique_gaps(self) -> dict[str, set[str]]:
        """Unique name -> its lines PoB ignores."""
        return unique_gaps_of(self.gaps)

    def corrected_raw(self, name: str, raw: str) -> str:
        """A unique's text with ledger corrections: lines standing in for the ones PoB ignores are
        added at the end, and lines PoB gets wrong are replaced in place. Each correction keeps its
        line's variant tags, so only the selected version of the unique counts.

        (SEARCHB49; POE2T37322) Worked out once per text: the whole ledger is read for every line, 20-30 ms an item, and the
        setup list asks for the same few required uniques at every setup of every skill (unique_option). THE USER's own
        request spent 207 of its 600 s there."""
        from builder.search import loreweave  # (the plain Loreweave the generic price buys: SEARCH24, RESEARCH27)

        done = self.__dict__.setdefault("_corrected_raws", {})
        if (name, raw) not in done:
            lines, added = unique_ledger_lines(name, loreweave.offered(name, raw), self.unique_gaps.get(name, set()))
            done[name, raw] = "\n".join(self._with_quality(name, lines) + added)
        return done[name, raw]

    @cached_property
    def _unique_types(self) -> dict[str, tuple[str, str]]:
        return {u["name"]: (u.get("type") or "", u.get("base") or "") for u in self.data.uniques}

    def _with_quality(self, name: str, lines: list[str]) -> list[str]:
        """The manager's ruling (12 Nov ~12:55, on COV6's finding; COV7): an uncorrupted unique weapon, armour piece,
        shield, focus or flask (rares.QUALITY_TYPES) with no "Quality:" line gets Quality 20, as a generated item does:
        a player can raise it with currency, and PoB gives an item with no Quality line 0% (57 such uniques in the dump,
        12 Nov; the other 265 of those types already say Quality: 20). A corrupted unique keeps the quality its text
        gives (0 if none): currency can't change it. Placed after the base name line, before the implicits."""
        from builder.search.rares import QUALITY, QUALITY_TYPES

        kind, base = self._unique_types.get(name, ("", ""))
        bare = [re.sub(r"^(?:\{[^}]*\})*", "", l).strip() for l in lines]
        # (SEARCHC8; RESEARCH70 R70-10, the manager 28 Nov 01:50; MEDIUM, AUDIT43 A43-9) a "Maximum Quality is N%" line
        # (game stat local_maximum_quality_is_%, an OVERRIDE: Serle's Grit 40) is read as replacing the 20% cap that
        # quality currency fills to: the uncorrupted unique is offered at Quality N, filled by Whetstones (~500 gold each,
        # so no divine price is added; per-Whetstone amount UNVERIFIED, not needed). The evidence is an analogy: the Breach
        # Rings listed at 40-75% carry the ADDITIVE stat (local_maximum_quality_+, "+20% / +25% to Maximum Quality"; Essence
        # of the Breach the same), not this override, which sits on no current base (checked by AUDIT43 A43-9: BaseItemTypes' ring implicits, PoB
        # Bases/ring.lua; the override was the Breach Ring's before 0.2.0); and 0.3.0 reads the other way
        # ("Quality currency still cannot apply more than 20% Quality to an item"). So MEDIUM, an OVERCOUNT of x1.03-1.17
        # (R70-10) if the override doesn't let Whetstones past 20, until a listing with it above 20% is seen. PoB scores
        # weapon quality above 20 (COV64)
        cap = max((int(m.group(1)) for b in bare if (m := MAXIMUM_QUALITY_IS.match(b))), default=0)
        if kind in QUALITY_TYPES and cap > QUALITY and "Corrupted" not in bare:
            kept = [l for l, b in zip(lines, bare) if not b.startswith("Quality:")]
            at = max((i for i, b in enumerate([x for x, l in zip(bare, lines) if not x.startswith("Quality:")][:20])
                      if base and b.endswith(base)), default=None)
            if at is not None:
                return kept[:at + 1] + [f"Quality: {cap}"] + kept[at + 1:]
        if kind not in QUALITY_TYPES or any(b.startswith("Quality:") or b == "Corrupted" for b in bare):
            return lines
        at = max((i for i, b in enumerate(bare[:20]) if base and b.endswith(base)), default=None)
        if at is None:
            return lines
        return lines[:at + 1] + [f"Quality: {QUALITY}"] + lines[at + 1:]

    def unique_price(self, name: str) -> tuple[float | None, str] | None:
        """market_price within the budget; None when it costs more (not offered)."""
        priced = self.market_price(name)
        return None if priced is not None and priced[0] is not None and priced[0] > self.price_cap else priced

    def market_price(self, name: str) -> tuple[float | None, str] | None:
        """A unique's (price, confidence) whatever the budget; None when no price is known."""
        if self.ssf:
            return None, "ssf"
        entry = self.unique_prices.get(name)
        if not entry:  # (PREVIEW1; R10 NEWD1: under the 1.0 rules too) a new 1.0 unique: no market yet (builder/preview)
            from builder import preview

            if preview.on(self.request) and (name in preview.unique_names() or name in new_1_0_uniques()):
                return preview.unique_price(self.request)  # (ITEMS2: tool_uniques.json's "only_1_0" ones too, as their
                # _about says: before, no price entry meant never offered, even with no divine cap)
        if not entry:
            return None
        divine, listings = entry
        confidence = "unknown" if listings is None else "high" if listings >= 20 else "medium" if listings >= 5 else "low"
        return divine, confidence

    @cached_property
    def item_options(self) -> dict[str, list[ItemOption]]:
        """Every item the gear block may propose, by item type ("Bow", "Helmet", "Ring", ...):
        normal bases (always available) and affordable, allowed uniques."""
        options: dict[str, list[ItemOption]] = {}
        rules = game_rules()
        for base in self.data.bases:
            # Bases only uniques use (Golden Visage, ...) and weapon classes not in the game yet
            # are never normal, magic or rare items (builder/data/game_rules.yaml)
            if crafted_base_unpriced(base["name"], self.ssf):
                continue  # (Grasping Mail: 60 Breach Rings, unpriced: no price, no offer; CRAFTED_BASES)
            if self._base_ok(base) and self._style_ok(base) and rules.normal_base_ok(base):
                options.setdefault(base["type"], []).append(ItemOption(
                    base["name"], base["name"], base["type"], base.get("subType"), normal_item(base), False,
                    0.0, "found", (base.get("req") or {}).get("level") or 0))
        forbidden = self.compiled.filters.forbidden_uniques
        floors = self.requested_floors
        for unique in self.data.uniques:
            if unique["name"] in forbidden or gone_unique(unique["name"], unique.get("raw")):
                continue
            # (ITEMS19) a pool unique (Grip of Kulemak, Morior Invictus) is offered with no pool line, its base-variant
            # copies too: its lines are pool_uniques.trial's choice
            unique = {**unique, "raw": pool_uniques.plain_raw(unique["name"], unique["raw"])}
            for option in self.copy_options(unique, floors):  # (SEARCH25: Runeforged / Runemastered copies)
                options.setdefault(option.type, []).append(option)
            base = self.bases_by_name.get(unique["base"])
            needs = unique_level(unique["name"], unique["raw"], ((base or {}).get("req") or {}).get("level") or 0)  # (FIX5, U706)
            if base is None or not self._base_ok(base, unique=True, level=needs) or not self._style_ok(base):
                continue
            if rules.blocked_floors(unique["raw"]) & floors:
                continue  # e.g. Veil of the Night under a resistance floor (game_rules.yaml floor_blockers)
            priced = self.unique_price(unique["name"])
            if priced is None:
                continue
            price, confidence = priced
            options.setdefault(base["type"], []).extend(self.granted_versions(self.seed_asked(ItemOption(
                unique["name"], base["name"], base["type"], base.get("subType"),
                self.corrected_raw(unique["name"], unique["raw"]), True,
                price, confidence, needs))))
            # (ITEMS17) a unique rolling ONE of several optional lines (Serpent's Egg): one copy per line, priced as it
            for copy in unique_line_variants.line_variant_copies(unique["name"], unique["raw"]):
                options[base["type"]].extend(self.granted_versions(ItemOption(
                    unique["name"], base["name"], base["type"], base.get("subType"),
                    self.corrected_raw(unique["name"], copy["raw"]), True, price, confidence,
                    needs, version=copy["version"],
                    price_note=unique_line_variants.PRICE_NOTE)))
            for copy in pool_uniques.one_of_copies(unique["name"], unique["raw"]):  # (ITEMS19: its other variants)
                held = pool_uniques.one_of_price(self, ItemOption(  # (AUDIT99 A67-375: priced per variant)
                    unique["name"], base["name"], base["type"], base.get("subType"),
                    self.corrected_raw(unique["name"], copy["raw"]), True, price, confidence,
                    needs, version=copy["version"],
                    variants=copy["variants"]), copy["unseen"])
                if held is not None:
                    options[base["type"]].extend(self.granted_versions(held))
        return options

    def copy_options(self, unique: dict, floors: set[str]) -> list[ItemOption]:
        """(SEARCH25, COV32 section 9 / COV33's hook design; the manager, 15 Nov) A unique's Runeforged / Runemastered
        copies (base_variants.offered_copies: PoB's own base versions, split per base row where the anvil makes rows that
        differ), each its own option on its own base (its level: Runemastered bases need 55+). Price: copy_prices (the
        cheaper of the copy's own poe.ninja line and the plain unique + the Verisium Anvil recipe's materials); no price,
        no offer (the user's rule). SSF: a copy the anvil makes is offered at no price (Verisium and Crests drop); one no
        recipe makes isn't. A copy granting a skill at a rolled level gets the endgame level assumed, as an unpriced
        plain unique does (granted_versions' trade prices are for the plain unique)."""
        rules = game_rules()
        out = []
        for copy in base_variants.offered_copies(unique, set(self.bases_by_name)):
            base = self.bases_by_name.get(copy["base"])
            own = ((base or {}).get("req") or {}).get("level") or 0
            needs = max(own, unique_level(unique["name"], copy["raw"], own))  # (FIX5, U706)
            if base is None or not self._base_ok(base, unique=True, level=needs) or not self._style_ok(base):
                continue
            if rules.blocked_floors(copy["raw"]) & floors:
                continue
            version = copy["version"] + (f", {copy['row']}" if copy.get("row") else "")
            if self.ssf:
                if not copy.get("anvil", True):
                    continue
                price, confidence, how = None, "ssf", "; ".join(  # (ITEMS24: a weapon row's note)
                    x for x in ("forge it at the Verisium Anvil", copy.get("price_note")) if x)
            else:
                entry = self.copy_prices.get(copy_key(unique["name"], copy["base"], copy.get("row")))
                if not entry or entry[0] is None or entry[0] > self.price_cap:
                    continue
                price, confidence, how = entry[0], entry[2] or "unknown", entry[3]
            raw = self.corrected_raw(unique["name"], copy["raw"])
            option = ItemOption(unique["name"], base["name"], base["type"], base.get("subType"), raw, True, price,
                                confidence, needs, version=version, price_note=how)
            if granted_rolls.rolled(raw):  # (COV75, the manager 09 Dec 00:16: the level-20 roll, SSF too)
                level = granted_rolls.assumed_level(unique["name"])
                option = dataclasses.replace(option, raw=granted_rolls.with_level(raw, level), granted_assumed=level)
            out.append(option)
        return out

    @cached_property
    def requested_floors(self) -> set[str]:
        """The request's floors above zero, named as game_rules.yaml's floor_blockers name them."""
        floors = self.request.floors
        named = {name for name in ("life", "energy_shield", "mana", "ward", "block", "evade", "spare_spirit")
                 if getattr(floors, name, None)}
        named |= {f"resists.{kind}" for kind, value in floors.resists.items() if value and value > 0}
        named |= {f"max_hit.{kind}" for kind, value in floors.max_hit.items() if value and value > 0}
        return named

    def unique_option(self, name: str, *grants: str) -> ItemOption | None:
        """A specific unique (required by the request), affordable or not; of its versions, the one granting a skill the request
        requires (or one of `grants`: a setup's main skill from an item), required_items.granting_version."""
        from builder.search.required_items import granting_version

        for unique in self.data.uniques:
            if unique["name"] == name:
                base = self.bases_by_name.get(unique["base"])
                if base is None:
                    return None
                # (ITEMS30, FRESH1 D45) its real price, over the budget or not: no price counts as 0 (Build.spent), so a dear
                # one was free. afford.too_dear keeps the search from setting a build up around such a one by itself
                priced = self.market_price(name) or (None, afford.NO_PRICE)
                option = ItemOption(name, base["name"], base["type"], base.get("subType"),
                                    self.corrected_raw(name, granting_version(
                                        unique["raw"], (*grants, *self.compiled.request.require.skills))), True,
                                    priced[0], priced[1],
                                    unique_level(name, unique["raw"], (base.get("req") or {}).get("level") or 0))  # (U706)
                # Required: the cheapest level the trade site sells (granted_versions), else an endgame copy
                return min(self.granted_versions(self.seed_asked(option), capped=False), key=lambda o: (o.price or 0.0))
        return None

    def seed_asked(self, option: ItemOption) -> ItemOption:
        """(SEEDS1 part D) A Timeless jewel with the seed and conqueror the request gives for it (timeless_seeds.as_asked)."""
        if not self.request.timeless_seeds:
            return option
        from builder.search.timeless_seeds import as_asked

        return as_asked(self.request, option)

    def unique_cost(self, name: str) -> tuple[float | None] | None:
        """(ITEMS30) (what unique_option's copy costs,), with None in it where no price is known; None for no such unique.
        The price alone: the item's corrected text is 12 ms, and the open screen asks this of 130 uniques."""
        for unique in self.data.uniques:
            if unique["name"] == name:
                if (base := self.bases_by_name.get(unique["base"])) is None:
                    return None
                option = ItemOption(name, base["name"], base["type"], base.get("subType"), unique["raw"], True,
                                    (self.market_price(name) or (None,))[0], "", 0)
                return (min(self.granted_versions(option, capped=False), key=lambda o: (o.price or 0.0)).price,)
        return None

    def granted_versions(self, option: ItemOption, capped: bool = True) -> list[ItemOption]:
        """A unique granting a skill at a rolled level (granted_rolls.py): one option per level the Price unique versions
        job priced from trade listings (builder/report/version_prices.py), at that level and its price; levels nobody
        lists aren't offered. Until any level is priced, the level-20 roll (granted_rolls.TOP_LEVEL, at the feed's
        price for any level); in SSF the level-20 roll too (nothing priced). The guide and the shopping list
        label which (models.granted_level_notes)."""
        skills = granted_rolls.rolled(option.raw)
        if not skills:
            return [option]
        if self.ssf:  # (COV75, the manager 09 Dec 00:16: the level-20 roll, not PoB's middle one; nothing priced in SSF)
            level = granted_rolls.assumed_level(option.name)
            return [dataclasses.replace(option, raw=granted_rolls.with_level(option.raw, level), granted_assumed=level)]
        skill = skills[0][0]
        found = []
        for entry in self.unique_versions.values():
            parsed = granted_rolls.parse_label(entry.get("variants")) if entry.get("name") == option.name else None
            if parsed is None or parsed[1] != skill or not entry.get("listed") or entry.get("price") is None:
                continue
            if capped and entry["price"] > self.price_cap:
                continue
            day = time.strftime("%Y-%m-%d", time.localtime(entry["priced_at"]))
            found.append(dataclasses.replace(
                option, raw=granted_rolls.with_level(option.raw, parsed[0]), price=entry["price"],
                variants=(granted_rolls.label(*parsed),),
                confidence=f"trade, {skill} level {parsed[0]}+ ({entry['listed']} listed, {day})"))
        return sorted(found, key=lambda o: o.price) or [
            dataclasses.replace(option, raw=granted_rolls.with_level(option.raw, granted_rolls.assumed_level(option.name)),
                                granted_assumed=granted_rolls.assumed_level(option.name))]

    # Passive tree -----------------------------------------------------------------------------

    @cached_property
    def nodes(self) -> dict[int, dict]:
        return {n["id"]: n for n in self.data.tree["nodes"]}

    @cached_property
    def class_of(self) -> dict[str, str]:
        """Ascendancy name -> class name."""
        return {a: c for c, ascendancies in self.data.classes.items() for a in ascendancies}

    @staticmethod
    def node_as(node: dict, class_name: str | None, ascendancy: str | None = None) -> dict:
        """A node as PoB shows it to this class: 59 start-area nodes become another passive for some
        classes or ascendancies (PassiveSpec takes options[class], else options[ascendancy]), e.g.
        node 30695 is Eagle Eye for a Huntress and Vile Wounds otherwise."""
        variants = node.get("variants") or {}
        return variants.get(class_name) or variants.get(ascendancy) or node

    def forbidden_nodes(self, class_name: str | None, ascendancy: str | None = None) -> set[int]:
        """Banned passives' nodes, by the names this class sees."""
        key = (class_name, ascendancy)
        cache = self.__dict__.setdefault("_forbidden_nodes", {})
        if key not in cache:
            names = self.compiled.filters.forbidden_passives
            cache[key] = {n["id"] for n in self.data.tree["nodes"]
                          if self.node_as(n, class_name, ascendancy).get("name") in names}
        return cache[key]

    def ascendancy_graph(self, ascendancy: str) -> tuple[int | None, dict[int, list[int]]]:
        """(start node, adjacency) of an ascendancy's own nodes. An alternate ascendancy with no
        nodes of its own (Abyssal Lich) uses the nodes of the one it shares a start node with:
        PoB switches those nodes to the alternate's stats when it's selected."""
        members = {i for i, n in self.nodes.items() if n.get("ascendancy") == ascendancy}
        if not members:
            start_node = next((a["startNode"] for c in self.data.tree["classes"] for a in c["ascendancies"]
                               if a["name"] == ascendancy), None)
            host = (self.nodes.get(start_node) or {}).get("ascendancy")
            if host and host != ascendancy:
                members = {i for i, n in self.nodes.items() if n.get("ascendancy") == host}
        start = next((i for i in members if self.nodes[i]["type"] == "AscendClassStart"), None)
        return start, {i: [j for j in self.nodes[i]["linked"] if j in members] for i in members}

    def main_tree_distances(self, class_name: str) -> dict[int, int]:
        """Hop distance of every main-tree node from the class start (for picking among
        same-named nodes)."""
        start = next(c["startNode"] for c in self.data.tree["classes"] if c["name"] == class_name)
        distances = {start: 0}
        queue = deque([start])
        while queue:
            node = queue.popleft()
            for other in self.nodes[node]["linked"]:
                if other not in distances and other in self.nodes and not self.nodes[other].get("ascendancy"):
                    distances[other] = distances[node] + 1
                    queue.append(other)
        return distances


_cache: dict[str, Context] = {}


def payload_key(payload: dict) -> str:
    return hashlib.sha1(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()


def context_for(payload: dict) -> Context:
    """The process-wide Context for a payload (game data loads once per worker)."""
    key = payload_key(payload)
    if key not in _cache:
        _cache.clear()
        _cache[key] = Context(payload)
    return _cache[key]


def catalyst_names() -> tuple[str, ...]:
    """(SEARCHC2) the catalysts the search prices (rares.CATALYSTS; imported here, rares imports this module)."""
    from builder.search.rares import CATALYSTS
    return tuple(CATALYSTS)


def market_prices(prices=None) -> dict:
    """{unique_prices, gem_prices, augment_prices, unique_versions}: what the market asks, whatever the request (`prices` as in
    make_payload). Quick: the form's check reads it at each change (MISSING9 O10; the whole payload takes seconds)."""
    unique_prices: dict[str, list] = {}
    gem_prices: dict[str, float] = {}
    augment_prices: dict[str, float] = {}
    if prices is not None:
        for name in prices.uniques:
            price = prices.unique(name)
            if price is not None:
                unique_prices[name] = [price.divine, price.listings]
                # PoB names some uniques without the accent the trade feed has (Mjolner, Mjölner)
                unique_prices.setdefault(liveness.plain(name), [price.divine, price.listings])
        for name, price in prices.exchange.items():
            if price.category == "LineageSupportGems":
                gem_prices[name] = price.divine
                gem_prices.setdefault(liveness.plain(name), price.divine)  # (FIX1, U331: PoB's "Morrigan's Insight", "Oisin's Oath")
            elif price.category in ("Runes", "SoulCores", "Idols"):
                augment_prices[name] = price.divine
                augment_prices.setdefault(liveness.plain(name), price.divine)
    return {"unique_prices": unique_prices, "gem_prices": gem_prices, "augment_prices": augment_prices,
            "unique_versions": version_prices(getattr(prices, "league", None),
                                              (getattr(prices, "beside", None) or {}).get("unique_versions"))}


def make_payload(request: BuildRequest, prices=None) -> dict:
    """Plain data for workers: the request and the prices it may spend on (`prices` is a
    builder.data.prices.PriceTable, or None when there's no price data)."""
    league = getattr(prices, "league", None)
    beside = getattr(prices, "beside", None) or {}  # (PRICE1: one set of prices: the table's own, not the shared folder's)
    return {
        "request": request.model_dump(mode="json"),
        **market_prices(prices),
        "emotion_prices": anoints.emotion_prices(prices),
        "alloy_prices": alloys.payload_prices(prices),  # (SEARCH29)
        "essence_prices": essences.payload_prices(prices),  # (SEARCHB1)
        "desecration_prices": desecrated.payload_prices(prices),  # (SEARCH30)
        "influence_prices": influence.payload_prices(prices),  # (SEARCH30)
        # (SEARCHC1) the four Fluxes' exchange prices (Gear.flux_trial); {} without price data
        "flux_prices": {} if prices is None else {name: prices.exchange[name].divine for name in
                                                  ("Void Flux", "Blazing Flux", "Chilling Flux", "Crackling Flux")
                                                  if name in prices.exchange},
        # (SEARCHC2) the plain catalysts' exchange prices (Gear.catalyst_trial); {} without price data
        "catalyst_prices": {} if prices is None else {name: prices.exchange[name].divine for name in
                                                      catalyst_names() if name in prices.exchange},
        # (JEWEL3) the Ancient (Time-Lost jewel) emotions' exchange prices (Jewels.radius_route); {} without price data
        "ancient_emotion_prices": {} if prices is None else {name: prices.exchange[name].divine for name in
                                                             ("Ancient Potent Liquid Melancholy", "Ancient Potent Liquid Contempt",
                                                              "Ancient Potent Liquid Ferocity") if name in prices.exchange},
        # (JEWEL3) the Refined (jewel) catalysts' exchange prices (Jewels.catalysed_jewel); {} without price data
        "jewel_catalyst_prices": {} if prices is None else {"Refined " + name: prices.exchange["Refined " + name].divine
                                                            for name in catalyst_names()
                                                            if "Refined " + name in prices.exchange},
        # (SEARCHC3) the augment-effect route's two materials (Gear.augment_effect_trial); {} without price data
        "augment_effect_prices": {} if prices is None else {name: prices.exchange[name].divine for name in
                                                            ("Essence of Horror", "Omen of Dextral Crystallisation")
                                                            if name in prices.exchange},
        # (SEARCHC3) the Breach Ring quality route's materials (Gear.catalyst_trial); {} without price data
        "breach_quality_prices": {} if prices is None else {name: prices.exchange[name].divine for name in
                                                            ("Essence of the Breach", "Vaal Catalysing Infuser")
                                                            if name in prices.exchange},
        # (SEARCHC4) Perfect Flux's exchange price (Gear.perfect_flux_trial); None without price data
        "perfect_flux_price": prices.exchange["Perfect Flux"].divine
        if prices is not None and "Perfect Flux" in prices.exchange else None,
        # (SEARCHC3) the orbs that can fill Serle's Triumph's slot (Gear.serle_trial); {} without price data
        "serle_prices": {} if prices is None else {name: prices.exchange[name].divine for name in
                                                   ("Exalted Orb", "Greater Exalted Orb", "Perfect Exalted Orb")
                                                   if name in prices.exchange},
        "league": league,
        "rare_model": beside.get("rare_model") or rare_prices.RarePriceModel.load(league).payload(),
        "craft_prices": craft_prices(prices),
        "cultivation_prices": cultivated.payload_prices(prices),  # CULT: Vaal Cultivation Orb crafts (cultivated.py)
        "copy_prices": copy_prices(prices),  # (SEARCH25) Runeforged / Runemastered copies
        # (SEARCHC8) corruption-enchant premiums from the trade job (builder/report/enchant_prices.py); {} until it ran
        "corrupt_enchant_prices": beside["corrupt_enchants"] if "corrupt_enchants" in beside else corrupt_enchant_prices(league),
    }


MAXIMUM_QUALITY_IS = re.compile(r"^Maximum Quality is (\d+)%$")  # (SEARCHC8, R70-10)


def corrupt_enchant_prices(league: str | None) -> dict:
    """(SEARCHC8) {"<trade category>|<mod id>": row} from the last corruption-enchant price job, {} when none ran."""
    from builder.report import enchant_prices

    return enchant_prices.load(league) if league else {}


def copy_key(unique: str, base: str, row: str | None = None) -> str:
    return f"{unique}|{base}|{row or ''}"


def copy_prices(prices) -> dict[str, list]:
    """(SEARCH25) Each Runeforged / Runemastered copy's price (base_variants.copy_price, COV33), for Context.copy_options:
    {copy_key: [divine, listings, confidence, how]}; a copy with no price is left out (not offered)."""
    if prices is None:
        return {}
    data = GameData()
    if _rules10_on():  # (FIX2, an UNDERCOUNT: the 1.0 uniques PoB lacks and their bases, whose upgraded copies had no price)
        from builder import preview

        data = preview.add_uniques(data)
    names = {b["name"] for b in data.bases}
    out: dict[str, list] = {}
    for unique in data.uniques:
        for copy in base_variants.offered_copies(unique, names):
            found = base_variants.copy_price(prices, unique["name"], copy["base"], anvil=copy.get("anvil", True),
                                             row=copy.get("row"), versions=copy.get("versions", 1), step=copy.get("step", 1))
            if found is not None and found.get("divine") is not None:
                out[copy_key(unique["name"], copy["base"], copy.get("row"))] = [
                    found["divine"], found.get("listings"), found.get("confidence"),
                    "; ".join(x for x in (found.get("how"), copy.get("price_note")) if x)]  # (ITEMS24: weapon rows)
    return out


def version_prices(league: str | None, versions: dict | None = None) -> dict[str, dict]:
    """The trade prices of unique versions the search may budget with: current ones only, and only
    what it reads (whether listed, the price, when). `versions`: the price table's own (PRICE1), else the shared file's."""
    versions = unique_versions.load(league) if versions is None else versions
    return {key: {"name": v["name"], "variants": v["variants"], "listed": v.get("listed", 0), "price": v.get("price"),
                  "priced_at": v["priced_at"]}
            for key, v in versions.items() if unique_versions.lookup(versions, v["name"], v["variants"]) is not None}


def craft_prices(prices) -> dict[str, float]:
    """Jewel crafting materials from poe.ninja (empty without price data: jewels then use the
    market model alone)."""
    if prices is None:
        return {}
    found = {name: prices.exchange[name].divine for name in rare_prices.CRAFT_MATERIALS if name in prices.exchange}
    return found if len(found) == len(rare_prices.CRAFT_MATERIALS) else {}
