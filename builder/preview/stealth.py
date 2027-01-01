"""The 1.0 Stealth cycle: Ambushing, Darkness and Shades (PREVIEW2; every number '1.0 preview, subject to change').

Rules from poe2db's Stealth, Ambushing, Darkness, Shade, Shroud and Conceal pages (read 23 Nov 2026, paraphrased):
- an Ambush is an Attack used in Stealth that breaks it; Channelling skills can't Ambush;
- skill cooldowns don't recover in Stealth;
- an Ambush spends all Darkness for 2% more damage a point (default maximum 30; GGG's official popup, RESEARCH103
  R103-1; poe2db's 23 Nov page said 3%);
- an Ambushing Melee Attack is repeated by each Shade in range, a Shade's part at 50% less (default limit 3, 6 s).

No flat rate (CLAUDE.md): the Ambush rate is the build's own Stealth source. Counted: Shroud, at its use rate;
Duplicity (PREVIEW5), at its triggers: pressed and then Hit by the boss (builder/preview/duplicity.py). Eclipse (MISSING2
U14) enters no Stealth: it makes every Attack count as one from Stealth for as long as the Darkness these sources give
lasts (missing2.eclipse). Not a 1.0 source: the 25-Spirit Stealth buff ("Gain Stealth after not using Skills or being
Hit for a short time") on poe2db's Shroud page, a second card: 1.0's Shroud does NOT grant it (RESEARCH101 R101-16,
MEDIUM: 1.0's Shroud is the dagger dash attack; the second card is the 0.5 client's prototype, BaseItemTypes
Metadata/Items/Gems/SkillGemShroud -> GrantedEffects ShroudPlayer -> ActiveSkills "shroud", DisplayedName
"[DNT-UNUSED] Shroud"). AUDIT67 A67-2 had held it as a possible undercount until R101-16 gave the evidence.
No source in the build: 0, with a note. Darkness (PREVIEW5): Conceal's 10 on the Stealth it supports, plus
Engulf in Darkness's Remnants (+3 an explosion) and Impales on an Engulfed boss (+1 each) over the cycle, and (NEWS1)
Grim Bargain's 3 a second while the main skill has Crit Recently (RECHECK2 P3), at most 30.
"""

from __future__ import annotations

import math
import os
import re
from typing import Any

from builder.preview import ASTERISK

STEALTH_SKILL = "Shroud"
SHADOWSTEP = "Shadowstep"  # (MECHR41: Nightwalker's granted Stealth Spell, a source beside Shroud)
DARKNESS_SUPPORT = "Conceal"
DARKNESS_ON_STEALTH = 10
DARKNESS_MAX = 30
# (RESEARCH103 R103-1: GGG's official Darkness popup (post 683's Assassin screenshot): "Ambushing Attacks expend all of
# your Darkness to deal 2% more damage per Darkness expended. By default you have 30 maximum Darkness"; poe2db's
# Darkness page (23 Nov) said 3%: the official 2% used, MEDIUM-HIGH, an OVERCOUNT fixed; row: 3%; RE-CHECK at 1.0)
DARKNESS_MORE = 0.02
DARKNESS_MORE_POE2DB = 0.03
SHADE_LIMIT = 3
# (R10 NEWD5, AUDIT75 A67-119) "+N to Shade Limit" read by meaning from the build's own lines (shade_limit): GGG's tree
# export 73854d1 has it on two MAIN-TREE notables, 5207 Dissimulation and 19206 Deceptive Coin ("+1 to [Shade] Limit",
# ascendancyId null), and ITEMS2's Nightwalker (an only_1_0 unique) carries "+2 to Shade Limit". PoB 0.5 has neither
# node nor the line's stat, so today the line reaches sourceLines only from the unique; the 1.0 tree's notables count
# once a 1.0 tree is searchable. 1.0 PREVIEW: subject to change.
SHADE_LIMIT_LINE = re.compile(r"^\+(\d+) to (?:maximum )?Shade Limit$", re.IGNORECASE)
SHADE_SECONDS = 6.0
SHADE_DAMAGE = 0.5
AMBUSH_SKILLS = frozenset({"Shadow Assault", "Viper Strike"})  # (poe2db's Ambushing page lists them among 1.0's gems here)
LABEL = f"Ambush (Stealth, Darkness, Shades){ASTERISK}"
# (GEMR33, MECHPLAN1 row 2; an UNDERCOUNT) "Channelling skills can't Ambush" has an exception in the 1.0 data: a skill
# whose stats carry channelled_skill_does_not_break_stealth_until_channelling_ends ("Does not break Stealth until
# released", skill_stat_descriptions.csd) keeps Stealth through its channel, so its release is an Attack used in Stealth
# that breaks it: Ambushing by the game's own definition (KeywordPopups Ambushing: "An Attack is Ambushing if it is used
# while you are in Stealth and causes you to break Stealth"; MEDIUM: the release taken as the breaking use). 1.0 game
# 27491293: Snipe (SnipePlayer) and Perfect Draw (PerfectDrawPlayer) (checked: every Skills/*.lua of the overlay; the
# stat sits in no Mod, passive or support: game tables Mods / PassiveSkills by stat id). Read from the active data, so a
# new carrier counts by itself.
CHANNEL_KEEPS_STEALTH_STAT = "channelled_skill_does_not_break_stealth_until_channelling_ends"
_KEEPS_STEALTH: dict[str, frozenset[str]] = {}


def channel_keeps_stealth(texts: dict[str, str] | None = None) -> frozenset[str]:
    """(GEMR33) PoB skill names whose stats carry CHANNEL_KEEPS_STEALTH_STAT (`texts`: {file: lua text} for a test; None:
    the active data's Skills/*.lua, cached by folder)."""
    folder = None
    if texts is None:
        from builder.pob import data10

        folder = data10.pob_data_file("Skills/act_dex.lua").parent
        if str(folder) in _KEEPS_STEALTH:
            return _KEEPS_STEALTH[str(folder)]
        texts = {p.name: p.read_text(encoding="utf-8") for p in sorted(folder.glob("*.lua"))}
    found = set()
    for text in texts.values():
        for body in re.findall(r'^skills\["[^"]+"\] = \{\n(.*?)^\}', text, re.S | re.M):
            if f'"{CHANNEL_KEEPS_STEALTH_STAT}"' in body and (m := re.search(r'^\tname = "([^"]+)"', body, re.M)):
                found.add(m.group(1))
    out = frozenset(found)
    if folder is not None:
        _KEEPS_STEALTH[str(folder)] = out
    return out
# (R10 GEMR17) the share of the main skill's uses that Ambush, on LABEL's note where Ambushes land (absent / no note: 0),
# for r10_gemr1.ambush_set_for (a skill's own Ambushing stat set at that share)
AMBUSH_SHARE = "ambush_share"
# (NEWS1, 8 Dec) Grim Bargain, a 60-Spirit Persistent buff (1.0.0 line 99): "Gain 5 Darkness on Critical Hit"; "Skills
# that consume Darkness count as consuming 10% increased amount of Darkness" (poe2db 1.0, 8 Dec 2026, provisional:
# https://poe2db.tw/us/Grim_Bargain, level 8). Read from the build: the main skill's own crits a second (models.
# crits_per_second); crits from the build's other skills are an UNDERCOUNT. The 10% counts on the Ambush's more damage
# per Darkness (taken past the 30 cap: 'count as consuming' reads as the effect, not the pool, LOW); not on Whirling
# Blades' knives per Darkness (UNVERIFIED either way: left at 1).
# (RECHECK2 P3, 11 Dec: the installed 1.0 files, build 27312575) GrantedEffectStatSets GrimBargainPlayer: its Darkness is
# skill_buff_grants_base_darkness_regeneration_per_minute_if_have_crit_recently 180 = 3 Darkness a second while you
# have Crit Recently (the past 4 s), not "5 Darkness on Critical Hit" (poe2db's card: an OVERCOUNT for a build critting
# more than 0.6 times a second); Recently from the main skill's crits a second as a Poisson chance, 1 - e^(-4 x crits/s).
# Its consume line skill_buff_grants_skills_count_as_consuming_darkness_amount_+% by gem level: L1 3, L8 10, L20 22
# (level + 2, to L40 42; was a flat 10%, L8's).
GRIM_BARGAIN = "Grim Bargain"
GRIM_DARKNESS_PER_SECOND = 3.0
GRIM_CONSUME_MORE = 0.10  # (L8: kept as the default for a group read without a level)


def grim_consume_more(level: float | None) -> float:
    """Grim Bargain's 'count as consuming N% increased amount of Darkness' at gem `level` (level + 2 %), as a fraction."""
    return (int(round(level)) + 2) / 100 if level else GRIM_CONSUME_MORE
# (NEWS1, 9 Dec) Cloak of Darkness, a 60-Spirit Persistent buff (1.0.0 line 87; poe2db 1.0, 8 Dec, provisional): "Gain
# 10 Guard per Darkness consumed", Guard 4 s. Shown, not counted (an UNDERCOUNT of survival: gems.json's row).
CLOAK_OF_DARKNESS = "Cloak of Darkness"
# (RECHECK2 P3, 11 Dec: the installed 1.0 files) skill_buff_grants_gain_X_guard_per_darkness_consumed by level: L1 4,
# L10 8, L13-14 10, L15 12, L20 22 (+2 a level from L15): 10 is L13-14's, for a gem read without a level.
# (MISSING3 U30, 24 Dec) Counted with the build's other Guard sources (Assumptions.event_guards), at the gem's own level.
CLOAK_GUARD_PER_DARKNESS = 10.0
CLOAK_GUARD_SECONDS = 4.0


def cloak_guard(darkness: float, consume: float, cycle: float, each: float = CLOAK_GUARD_PER_DARKNESS,
                seconds: float = CLOAK_GUARD_SECONDS) -> tuple[float, float]:
    """(Guard gained an Ambush, share of the fight it is up): `each` a Darkness consumed, for `seconds` of each cycle."""
    guard = each * max(0.0, darkness) * max(0.0, consume)
    return guard, (min(1.0, seconds / cycle) if cycle > 0 and guard > 0 else 0.0)




def grim_bargain_darkness(crits_per_second: float, cycle: float) -> float:
    """Darkness Grim Bargain adds over one Stealth cycle: 3 a second while you have Crit Recently (the 1.0 files), the
    share of time with a crit in the past 4 s from the crits a second."""
    recently = 1 - math.exp(-4 * max(0.0, crits_per_second))
    return GRIM_DARKNESS_PER_SECOND * recently * max(0.0, cycle)


def shade_limit(build: Any) -> tuple[int, str]:
    """(the build's Shade Limit, how): the default 3 plus every "+N to Shade Limit" on its allocated passives and equipped
    items (PoB's sourceLines; the note at SHADE_LIMIT). The lines unread: the default, said."""
    try:
        entries = build.call("sourceLines")["lines"]
    except Exception as error:  # (said in the row, not silent)
        return SHADE_LIMIT, f"limit {SHADE_LIMIT} (the build's lines not read: {type(error).__name__})"
    adds = []
    for entry in entries or []:
        text = str(entry.get("text") or "").replace("[", "").replace("]", "").strip()
        if m := SHADE_LIMIT_LINE.match(text):
            adds.append((int(m.group(1)), str(entry.get("source") or "?")))
    limit = SHADE_LIMIT + sum(n for n, _ in adds)
    return limit, (f"limit {limit}: {SHADE_LIMIT} + " + ", ".join(f"{n} ({src})" for n, src in adds) if adds else
                   f"limit {SHADE_LIMIT}")


# (R10 NEWS4, 1.0 PREVIEW: GGG's tree export 73854d1, data/pob-tree-1_0; subject to change) The 1.0 tree's Ambush /
# Darkness / Stealth / Shade lines read by meaning, from the build's allocated passives and equipped items (PoB's
# sourceLines) plus, on the 0.5 path's virtual Shadow (builder/preview/shadow.py), the small nodes it holds on its
# notables' routes (PATH_SMALLS, which never reach PoB's lines). The model lines go through the ledger
# (ledger/entries/news4-tree10.yaml: mult:AmbushDamage, mult:DarknessConsume, mult:ShadeLife);
# "+N to Maximum Darkness" PoB parses (to its 0.5 Acolyte of Chayula pool, ModParser 174), so it is matched here.
MAX_DARKNESS_LINE = re.compile(r"^\+(\d+) to Maximum Darkness$", re.IGNORECASE)
# (MECHR1) "Gain (10-15) Darkness when you enter Stealth" (UniqueDomhanBodach6, darkness stat 28981
# support_enter_shadow_gain_darkness_on_entering_stealth, also Conceal's 10 (read as DARKNESS_ON_STEALTH) and passive
# rage34 (not on the 1.0 tree export); checked: Mods / GrantedEffectStatSets / PassiveSkills users, game 27404403, 16 Dec):
# each entry's Darkness, held to the Ambush (Darkness decays only after 30 s without a gain). "Gain N Tailwind when you
# enter Stealth" (BodyArmourImplictTailwindOnStealth1, the Assassin's coin AssassinCoinGatheringWinds1): Tailwind gained
# per entry (mechr1 / models.tailwind_model's `stealth`).
ENTER_DARKNESS_LINE = re.compile(r"^Gain (\d+) Darkness when you enter Stealth$", re.IGNORECASE)
ENTER_TAILWIND_LINE = re.compile(r"^Gain (\d+) Tailwind when you enter Stealth$", re.IGNORECASE)


def tree_lines(build: Any) -> list[dict]:
    """The build's lines ({'source', 'text'}): PoB's sourceLines, and the virtual Shadow's held route smalls (0.5 path)."""
    try:
        lines = list(build.call("sourceLines")["lines"] or [])
    except Exception:  # noqa: BLE001 (a stand-in build without the read: none)
        lines = []
    try:
        from builder.preview import shadow

        if shadow.is_shadow(build):
            have = shadow.allocation(build).get("nodes") or []
            lines += [{"source": f"passive:{node}", "text": text} for _, node, line, _ in shadow.path_smalls(have)
                      for text in line.split("; ")]
    except Exception:  # noqa: BLE001 (no virtual Shadow on this build)
        pass
    return lines


def ambush_inputs(build: Any) -> dict:
    """(R10 NEWS4) The build's 1.0 tree inputs to the Ambush: {'max': maximum Darkness (30 + every "+N to Maximum
    Darkness"), 'consume': summed "count as consuming N% increased amount of Darkness" (%), 'damage': summed "N%
    increased Damage with Ambushing Skills" (%), 'shade_life': summed "Shades have N% increased maximum Life" (%),
'how': the sources}."""
    from builder.search import models

    lines = tree_lines(build)
    adds, enter, tailwind = [], 0, 0
    for entry in lines:
        text = str(entry.get("text") or "").replace("[", "").replace("]", "").strip()
        if m := MAX_DARKNESS_LINE.match(text):
            adds.append(int(m.group(1)))
        if m := ENTER_DARKNESS_LINE.match(text):  # (MECHR1)
            enter += int(m.group(1))
        if m := ENTER_TAILWIND_LINE.match(text):  # (MECHR1)
            tailwind += int(m.group(1))
    inputs = models.read_inputs([{"source": str(e.get("source") or "?"), "text": str(e.get("text") or "")}
                                 for e in lines])
    out = {"max": DARKNESS_MAX + sum(adds), "consume": inputs.total("DarknessConsume"),
           "damage": inputs.total("AmbushDamage"), "shade_life": inputs.total("ShadeLife"), "enter": enter,
           "tailwind": tailwind}
    out["how"] = ", ".join(s for s in (
        f"maximum Darkness {out['max']} ({DARKNESS_MAX} + {' + '.join(map(str, adds))})" if adds else "",
        f"Darkness consumed {out['consume']:+g}%" if out["consume"] else "",
        f"+{enter} Darkness on entering Stealth" if enter else "",
        f"{out['damage']:+g}% increased Damage with Ambushing Skills" if out["damage"] else "") if s)
    return out


def skill_damage_inc(build: Any, stats: dict) -> tuple[float, str]:
    """(the main skill's summed increased Damage as a fraction, how): PoB's per-type sums (bridge.mainDamageInc)
    weighted by the hit's per-type average (MainHand.<Type>HitAverage, else the top-level one); no read: 0 (the upper
    reading of an 'increased' line, said)."""
    from builder.search import models

    try:
        sums = build.call("mainDamageInc") or {}
    except Exception:  # noqa: BLE001
        sums = {}
    if not sums.get("found"):
        return 0.0, "the skill's increased Damage not read: taken as 0 (an upper reading)"
    kinds = ("physical", "fire", "cold", "lightning")
    try:
        got = build.call("stats", fields=[f"{p}{k.title()}HitAverage" for k in kinds for p in ("MainHand.", "")])
    except Exception:  # noqa: BLE001
        got = {}
    got = {**got, **{k: v for k, v in stats.items() if k.endswith("HitAverage")}}
    weights = {k: models.number(got.get(f"MainHand.{k.title()}HitAverage")) or models.number(got.get(f"{k.title()}HitAverage"))
               for k in kinds}
    total = sum(weights.values())
    if total <= 0:
        return models.number(sums.get("physical")) / 100, "the skill's Physical increased Damage (no per-type hit read)"
    inc = sum(weights[k] / total * models.number(sums.get(k)) for k in kinds) / 100
    return inc, f"the skill's {100 * inc:+.0f}% increased Damage (PoB's, weighted by its hit's damage types)"


def ambush_damage_factor(extra_pct: float, skill_inc: float) -> float:
    """An Ambush hit's damage with "N% increased Damage with Ambushing Skills" over without: (1 + skill + N) / (1 + skill)."""
    return max(0.0, 1 + skill_inc + extra_pct / 100) / max(0.01, 1 + skill_inc)


def stealth_breaks(build: Any, read: dict, total: float, triggered: float, window: float) -> dict:
    """(R10 NEWS4) The Stealth entries a landing boss Hit breaks before their Ambush (poe2db Stealth, 1.0: "Dealing or
    taking Hit damage ... breaks Stealth"; until now every entry was taken to reach its Ambush: an OVERCOUNT). Stealth
    lasts `window` s (one main-skill use). Entries at a random point of the boss's cadence (Shroud, Bloodstalker) meet a
    landing Hit with chance min(1, window x landing Hits a second); entries made BY a Hit (`triggered`: Into The Shadows,
    Duplicity) only when the next boss Hit comes within the window (then at the landing share). Veil of Night: Deflected
    Hits don't break it (PoB's DeflectChance). Elusive Shade: every Hit in Stealth is Deflected. {'kept', 'lost', 'hits_in':
    the share of landing Hits that land in Stealth, 'chance', 'effect' (PoB's Deflect chance / effect, 0-1), 'veil',
    'elusive', 'how'}."""
    from builder.preview import assassin as asn
    from builder.preview import duplicity as dup
    from builder.search import boss_hits, models

    land, every, _ = dup.boss_hit_rate(read)
    have = asn.allocated(build)
    veil, elusive = asn.VEIL_OF_NIGHT in have, asn.ELUSIVE_SHADE in have
    try:
        got = {**build.call("stats", fields=["DeflectChance", "DeflectEffect"]), **read}
    except Exception:  # (a stand-in build without the read)
        got = dict(read)
    chance = min(1.0, max(0.0, models.number(got.get("DeflectChance")) / 100))
    effect = min(1.0, max(0.0, models.number(got.get("DeflectEffect")) / 100))
    out = {"kept": total, "lost": 0.0, "hits_in": 0.0, "chance": chance, "effect": effect, "veil": veil,
           "elusive": elusive, "how": ""}
    if land <= 0 or window <= 0 or total <= 0:
        out["how"] = "no landing boss Hit read: no Stealth broken"
        return out
    share = boss_hits.land_share(read) if every > 0 else 0.0
    triggered = min(triggered, total)
    p_free = min(1.0, window * land)
    p_hit = share if every > 0 and window >= 1 / every else 0.0
    keep = (1 - chance) if veil else 1.0  # (Veil of Night: a Deflected Hit doesn't break it)
    breaking = (total - triggered) * p_free + triggered * p_hit
    out["lost"] = breaking * keep
    out["kept"] = total - out["lost"]
    out["hits_in"] = min(1.0, breaking / land)
    out["how"] = (f"a landing boss Hit in the {window:.2f} s of Stealth before the Ambush breaks it: "
                  f"{100 * p_free:.0f}% of entries made between Hits, {100 * p_hit:.0f}% of those made by a Hit"
                  + (f", less the {chance:.0%} Deflected (Veil of Night)" if veil else "")
                  + f": {out['lost']:.3f} of {total:.3f} entries a second lost")
    return out


DETECTION_LINE = re.compile(r"^Enemies within \d+ metres have \d+% reduced Stealth detection range$", re.IGNORECASE)
SHADOWCLOAK_PER_REMNANT = 5.0  # (Dark Fortune: "Darkness Remnants you create also grant 5 Shadowcloak")


def stealth_side(build: Any, read: dict, brk: dict, window: float, name: str, baited: float = 0.0
                 ) -> tuple[list[dict], list[dict]]:
    """(R10 NEWS4; 1.0 PREVIEW, GGG's tree export 73854d1) The Stealth cycle's defence and sustain rows (mods, notes):
    Elusive Shade's "Deflect all Hits while in Stealth" on the landing Hits that land in Stealth (stealth_breaks); Dark
    Fortune's Shadowcloak from the Darkness Remnants the build makes (Engulf in Darkness's explosions: poe2db Shadowcloak, 1.0:
    "-1 Pre-mitigation Physical Damage from Hits" a stack, lost as it mitigates); the detection-range line named. (The
    tree's "Mana Regeneration rate while in Stealth" is TREAD3's STEALTH_SIDE_LINES, at its own Stealth share.)"""
    from builder.preview import assassin as asn
    from builder.preview import duplicity as dup
    from builder.search import boss_hits, models

    mods: list[dict] = []
    notes: list[dict] = []
    if brk["elusive"]:
        c, e, q = brk["chance"], brk["effect"], brk["hits_in"]
        less = 100 * q * e * (1 - c) / (1 - c * e) if q > 0 and e > 0 and c * e < 1 else 0.0
        if less > 0:
            mods.append(models.line("1% less Damage taken from Hits", less, tag="ElusiveShade"))
        notes.append({"label": f"Elusive Shade: Deflect all Hits while in Stealth{ASTERISK}", "value": round(less / 100, 4),
                      "confidence": "LOW",
                      "basis": (f"{q:.1%} of the boss's landing Hits land in Stealth ({brk['how']}); each is Deflected "
                                f"({e:.0%} of its damage prevented, PoB's Deflect effect) instead of {c:.0%} of the time: "
                                f"{less:.2f}% less Damage taken from Hits, given to PoB"
                                + ("" if e > 0 else " (no Deflect effect read: 0)")
                                + f". Row: the boss can't find you in Stealth, no Hit lands there: 0{ASTERISK}"),
                      "play": f"Ambush soon after entering Stealth: a Hit taken in Stealth is Deflected but breaks it{ASTERISK}"})
    if brk["veil"]:
        notes.append({"label": f"Veil of Night: Deflected Hits do not break Stealth{ASTERISK}", "value": round(brk["chance"], 3),
                      "confidence": "LOW",
                      "basis": (f"PoB's {brk['chance']:.0%} Deflect chance keeps that share of the Stealth a landing Hit "
                                f"would break ({brk['how']}): counted in the Ambush rate{ASTERISK}")})
    if asn.DARK_FORTUNE in asn.allocated(build):
        from builder.preview.skills import duplicity_darkness, side_engulf_darkness  # (MECHR16 / MECHR17)

        explosions = duplicity_darkness(build, name, read, baited)[0] if baited > 0 else 0.0

        explosions += side_engulf_darkness(build, name, read)[0]
        land = dup.boss_hit_rate(read)[0]
        phys = boss_hits.mean_hits(boss_hits.boss_name(read)).get("Physical", 0.0)
        stacks = SHADOWCLOAK_PER_REMNANT * explosions / land if land > 0 else 0.0
        less = 100 * min(stacks, phys) / phys if phys > 0 else 0.0
        if less > 0:
            mods.append(models.line("1% less Physical Damage taken from Hits", less, tag="Shadowcloak"))
        notes.append({"label": f"Dark Fortune's Shadowcloak{ASTERISK}", "value": round(less / 100, 4), "confidence": "LOW",
                      "basis": (f"5 Shadowcloak a Darkness Remnant the build creates: {explosions:.3f} a second "
                                f"(Engulf in Darkness's explosions; no other Darkness Remnant source is read: an UNDERCOUNT "
                                f"if the build has one) = {stacks:,.1f} stacks between landing Hits, each -1 Physical "
                                f"damage before mitigation, against the preset's {phys:,.0f} average Physical Hit: "
                                f"{less:.2f}% less Physical Damage taken from Hits, given to PoB (poe2db Shadowcloak, 1.0)"
                                f"{ASTERISK}")})
    if any(DETECTION_LINE.match(str(e.get("text") or "")) for e in tree_lines(build)):
        notes.append({"label": f"Reduced Stealth detection range{ASTERISK}", "value": 0, "confidence": "LOW",
                      "basis": (f"No detection range is published (poe2db Stealth, 1.0: Unique Monsters have 'extremely "
                                f"large' ranges and lash out wildly at a hidden player); the model breaks Stealth only by "
                                f"Hits (stealth_breaks), never by detection, so less range moves nothing here: 0, a GAP "
                                f"(UNVERIFIED), not a no-effect claim{ASTERISK}")})
    return mods, notes


def shades_alive(cycle: float, seconds: float = SHADE_SECONDS, limit: int = SHADE_LIMIT, per: float = 1.0) -> float:
    """Shades alive at an Ambush with `per` made a cycle (MECHR34: Prospero's Due's extra Shades; 1 without it): this
    cycle's and those younger than their duration, at most the limit (an infinite duration, SHADE_INFINITE: the
    limit)."""
    if cycle <= 0:
        return 0
    if math.isinf(seconds):
        return limit if per == 1.0 else float(limit)
    made = 1 + math.floor(seconds / cycle - 1e-9)
    return min(limit, made) if per == 1.0 else min(float(limit), max(per, 0.0) * made)


def shades_at_ambush_per(cycle: float, delay: float, hit_every: float, hits_to_kill: int, per: float = 1.0,
                         **kw) -> float:
    """(MECHR34) shades_at_ambush with `per` Shades made a cycle (a fraction: the two whole counts around it, weighted)."""
    low = max(int(math.floor(per)), 1)
    frac = max(per - low, 0.0)
    got = shades_at_ambush(cycle, delay, hit_every, hits_to_kill, made=low, **kw)
    if frac <= 0:
        return got
    return got * (1 - frac) + shades_at_ambush(cycle, delay, hit_every, hits_to_kill, made=low + 1, **kw) * frac


# (MECHR34) Prospero's Due (conditions.PROSPERO's note): the extra Shades a creation, from the charge model's Power
# Charges it consumes a creation (conditions.consume_all_per_use, the last round's spend / creations, at most the
# maximum held). Its own refeed ("N% chance to gain a Power Charge when your Shades die") is a gain in the charge model.
def prospero_extra(build: Any, texts: list[str]) -> tuple[float, str]:
    """(extra Shades a creation, how); (0, "") without the line."""
    from builder.search import conditions, models

    if not any(conditions.PROSPERO_CONSUME.match(str(t).strip()) for t in texts or ()):
        return 0.0, ""
    try:
        most = models.number(build.call("stats", fields=["PowerChargesMax"]).get("PowerChargesMax"))
    except Exception:  # noqa: BLE001 (a build without the bridge call)
        most = 0.0
    got = conditions.consume_all_per_use(build, "Power", conditions.PROSPERO, most)
    if got is None:
        return 0.0, ("Prospero's Due: no Power Charges consumed at a Shade's creation yet (the charge model's spend, "
                     "a round behind; no Power Charge source: 0)")
    per, how = got
    return per, f"Prospero's Due: +{per:.2f} Shade(s) a creation ({how}; a Power Charge each)"


def shades_at_ambush(cycle: float, delay: float, hit_every: float, hits_to_kill: int,
                     seconds: float = SHADE_SECONDS, limit: int = SHADE_LIMIT, phases: int = 8,
                     span: float = 120.0, made: int = 1) -> float:
    """(NEWS2, AUDIT69 A67-65) Shades alive at an Ambush, on average, when the boss's landing Hits kill them (Perfect
    Crime: 20% of each Hit taken from the nearest Shade's Life): a Shade made every `cycle` s, the Ambush `delay` s after
    it; a landing Hit every `hit_every` s (averaged over `phases` offsets) wears down the NEWEST Shade (taken as the
    nearest: it was made beside you; LOW), which dies after `hits_to_kill` of them; each lives at most `seconds`, the
    oldest dropped past the `limit`. Counted from the first Ambush after `seconds` (the steady state)."""
    if cycle <= 0:
        return 0.0
    if hit_every <= 0 or hits_to_kill <= 0:
        if math.isinf(seconds):
            return float(limit)
        return (float(min(limit, made * (1 + math.floor(max(0.0, seconds - delay) / cycle - 1e-9))))
                if delay < seconds else 0.0)
    # (PARSE8: an infinite duration, SHADE_INFINITE) counted once the limit could first be full (limit makes + the delay)
    start = seconds if not math.isinf(seconds) else limit * cycle + delay
    counts: list[int] = []
    for i in range(phases):
        events = [(n * cycle, 1) for n in range(int(span / cycle) + 1)]  # (1: a Shade made)
        events += [(n * cycle + delay, 2) for n in range(int(span / cycle) + 1)]  # (2: an Ambush)
        hit = (i + 0.5) / phases * hit_every
        while hit <= span + delay:
            events.append((hit, 0))  # (0: a landing Hit; at a tie it lands first)
            hit += hit_every
        alive: list[list[float]] = []  # ([made at, Hits taken])
        for t, kind in sorted(events):
            alive = [s for s in alive if t - s[0] < seconds]
            if kind == 0 and alive:
                alive[-1][1] += 1
                if alive[-1][1] >= hits_to_kill:
                    alive.pop()
            elif kind == 1:
                alive = (alive + [[t, 0] for _ in range(max(made, 1))])[-limit:]
            elif kind == 2 and t >= start:
                counts.append(len(alive))
    return sum(counts) / len(counts) if counts else 0.0


def ambush_more(ambush_rate: float, uses: float, darkness: float, shades: int,
                knives: float = 1.0, consume: float = 1.0,
                shade_damage: float = SHADE_DAMAGE, cap: float = DARKNESS_MAX, ambush: float = 1.0,
                shade_ambush: float = 1.0) -> tuple[float, float, float]:
    """(average more damage over all the main skill's uses, an Ambush's multiplier, the share of uses that Ambush).
    `knives`: an Ambush's knives on the boss over a plain use's (Whirling Blades' knives per Darkness spent).
    `consume`: Darkness counted as consumed per point held (Grim Bargain: 1.1). `shade_damage`: a Shade's part of the
    Ambush (50% less: 0.5; the tree's "increased damage with Shades" scales it, shade_inputs). (R10 NEWS4) `cap`: the
    build's maximum Darkness (ambush_inputs); `ambush`: the player's Ambushing hit's "increased Damage with Ambushing
    Skills" factor (ambush_damage_factor); `shade_ambush`: the same on the Shades' repeats (1: not counted there)."""
    if ambush_rate <= 0 or uses <= 0:
        return 0.0, 1.0, 0.0
    share = min(1.0, ambush_rate / uses)
    each = ((1 + DARKNESS_MORE * min(darkness, cap) * consume) * (ambush + shade_damage * shades * shade_ambush)
            * knives)
    return share * (each - 1), each, share


def darkness_flow(build: Any, stats: dict) -> tuple[float, float | None, float, str] | None:
    """(MISSING1 O6, conditions.RAGE_DARKNESS's note) (Darkness gained a second, seconds between Ambushes or None where none
    spends it, maximum Darkness, how), None where the build makes none: the Ambush model's own cycle
    (build.ambush_darkness), else what comes without a Stealth (Dark Fortune, Grim Bargain)."""
    from builder.preview import assassin as asn
    from builder.search import models, valour

    try:
        texts = [str(e.get("text") or "") for e in build.call("sourceLines")["lines"]]
        groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    except Exception:  # (a stand-in build in a unit test)
        return None
    if valour.blocks_rage(texts):  # ("While you have Valour, you may not gain Rage or Darkness")
        return None
    most = ambush_inputs(build)["max"]
    cycled = getattr(build, "ambush_darkness", None)
    if cycled:
        gained, cycle, how = cycled
        return (gained / cycle, cycle, most, how) if gained > 0 and cycle > 0 else None
    fortune = asn.dark_fortune_regen(build)
    grim = _stealth_group(groups, GRIM_BARGAIN) is not None
    bargain = grim_bargain_darkness(models.crits_per_second(models.at_main_share(stats)), 1.0) if grim else 0.0
    if fortune + bargain <= 0:
        return None
    return fortune + bargain, None, most, ", ".join(x for x in (
        f"Dark Fortune {fortune:g}/s" if fortune else "", f"Grim Bargain {bargain:.2f}/s" if bargain else "") if x)


def darkness_beside_rage(build: Any, darkness: float, steady: float, burst: float, cycle: float,
                         most: float, share: float = 0.0) -> tuple[float, str]:
    """(MISSING1 O6) (the Darkness an Ambush finds beside the build's Rage, how): conditions.shared_space on the Rage the
    conditions read (build.rage_net: net Rage a second, its maximum, the Rage held alone). `steady`: the Darkness that
    comes over the cycle; `burst`: what the Stealth entry itself gives (Conceal's 10, "when you enter Stealth"): it pushes
    Rage out one attack before the Ambush spends it, so it is there whole. `share` (A67-601): the Rage Inner Rage grants a
    point of Darkness spent: it comes AT the Ambush, so alone it pushes no Darkness out; it only fills the space sooner for
    the build's other Rage (missing3.ambush_space)."""
    from builder.search import conditions

    rage = getattr(build, "rage_net", None)
    if not conditions.RAGE_DARKNESS or not rage or darkness <= 0 or cycle <= 0:
        return darkness, ""
    net, rage_most, alone = rage
    # (a Rage that sits below its maximum on average leaves that much more room: its level stands for the maximum)
    if share > 0:
        from builder.search import missing3

        found = missing3.ambush_space(round(steady / cycle, 4), round(burst, 3), round(cycle, 3), rage_most, most,
                                      round(share, 4), round(max(net, 0.0), 4), round(alone, 3))[1]
    else:
        found = min(most, conditions.shared_space(net, min(rage_most, alone), steady / cycle, most, cycle)[1] + burst)
    if found >= darkness - 1e-6:
        return darkness, ""
    return found, (f"; Rage takes the rest of the space ({net:.2f} Rage/s, {alone:.1f} held: \"Gaining Rage while you have "
                   f"Darkness will cause you to lose Darkness if there isn't space for both\"): {found:.1f} Darkness an "
                   f"Ambush, not {darkness:.1f} (LOW)")


def knife_ambush(build: Any, main: Any, stats: dict, darkness: float, ambush_rate: float) -> dict | None:
    """(PREVIEW4) A knife skill's Ambush (builder/preview/knives.py), else None: {'no_hit': its Stealth use deals no
    damage (Ethereal Knives), 'row': that use's Spectral Impale row, 'ratio': an Ambush's knives on the boss over a plain
    use's (Whirling Blades: '+1 projectile for each Darkness spent when Ambushing', before the dual wield 35% more: the
    order is UNVERIFIED, this one gives more knives)}."""
    from builder.preview import knives
    from builder.search import bosses, models
    from builder.search.conditions import MELEE_DISTANCE

    row = knives.knife_row(main.name)
    if row is None:
        return None
    stats = {**stats, **build.call("stats", fields=knives.FIELDS)}
    if row["knives"].get("stealth_version", {}).get("hits") is False:
        return {"no_hit": True, "row": knives.spectral_row(build, main, stats, ambush_rate), "ratio": 0.0}
    per = row["knives"].get("per_darkness_on_ambush", 0) * darkness  # (capped by the caller: the build's maximum)
    if per <= 0:
        return {"no_hit": False, "row": "", "ratio": 1.0}
    dual = models.number(stats.get("OffHand.AverageHit")) > 0
    projectiles = max(models.number(stats.get("ProjectileCount")), 1.0)
    radius, _ = bosses.hit_radius({"_boss": getattr(build.ctx.request, "boss", None)})
    # (at least one knife a use, as knives.knife_model counts: PoB's one)
    plain = max(1.0, knives.knives_on_boss(knives.knife_count(projectiles, dual, row), row["knives"]["layout"], radius,
                                  MELEE_DISTANCE)["headline"])
    more = max(1.0, knives.knives_on_boss(knives.knife_count(projectiles + per, dual, row), row["knives"]["layout"], radius,
                                 MELEE_DISTANCE)["headline"])
    return {"no_hit": False, "row": "", "ratio": more / plain}


def _stealth_group(groups: list[dict], name: str) -> dict | None:
    return next((g for g in groups for gem in g.get("gems") or []
                 if gem.get("name") == name and gem.get("enabled", True)), None)


def _concealed(group: dict | None) -> bool:
    return group is not None and any(g.get("name") == DARKNESS_SUPPORT and g.get("enabled", True)
                                     for g in group.get("gems") or [])


# (TREAD3, 1.0 PREVIEW (GGG 73854d1) tree lines PoB can't read) "N% increased Shade duration" (7 nodes) and "N% increased
# damage with Shades" (5 nodes): the ledger's mult:ShadeDuration / mult:ShadeDamage (ledger/entries/tree10-c.yaml),
# read from the build's lines (models.read_inputs). Duration scales SHADE_SECONDS (how long a Shade lives to repeat an
# Ambush); damage scales a Shade's 50%-less part of the Ambush (each Shade's hit, not the player's: theory, RE-CHECK at 1.0).
# (PARSE8, 16 Dec) Sorrowshroud (1.0 unique body armour, offered: tool_uniques.json), "Shade duration is infinite"
# (PoB parses nothing; still5.tsv). Its Shades never expire: the Shade Limit (shade_limit) binds, and only the boss's
# Hits (Perfect Crime's soak, shades_at_ambush) remove them. Real PoB POE2T29773.
SHADE_INFINITE = re.compile(r"^Shade duration is infinite$", re.IGNORECASE)
# (FIX3, U703; 27643583, KeywordPopups Shade) "Shades have a default duration of 6 seconds (unless killed faster), affected
# by modifiers to Skill Effect Duration": the build's general increases of it count beside the "increased Shade duration"
# lines (a stat of their own, shade_duration_+%), which alone counted before. Two increases add, as the game's increases do
# (UNVERIFIED for this pair: no text says how these two meet). Not read: a duration support on the skill that leaves the
# Shade (UNVERIFIED whether it reaches the Shade; the lower side). =0: as before.
SHADE_SKILL_DURATION = os.environ.get("POE2_SHADE_SKILL_DURATION", "1") != "0"


def duration_mods(build: Any) -> tuple[float, float]:
    """(the build's general % increased Skill Effect Duration, its "more" product); (0, 1) without the bridge's read."""
    from builder.search.models import number

    if not SHADE_SKILL_DURATION:
        return 0.0, 1.0
    try:
        read = build.call("playerDuration") or {}
    except Exception:  # noqa: BLE001 (a stand-in build in a unit test)
        return 0.0, 1.0
    return (number(read.get("inc")), number(read.get("more", 1.0))) if read.get("found") else (0.0, 1.0)


def shade_scale(build: Any, duration: float) -> float:
    """What a Shade's seconds are multiplied by, from its `duration` % increased Shade duration and the build's Skill Effect
    Duration."""
    inc, more = duration_mods(build)
    return max(0.0, 1 + (inc + duration) / 100) * more


def shade_inputs(build: Any) -> tuple[float, float, str]:
    """(Shade seconds, a Shade's part of the Ambush, how) from the build's tree / item lines (math.inf with
    SHADE_INFINITE)."""
    from builder.search import models

    try:
        lines = build.call("sourceLines")["lines"]
        inputs = models.read_inputs(lines)
    except Exception:  # noqa: BLE001 (a build without the bridge call: the defaults)
        return SHADE_SECONDS, SHADE_DAMAGE, ""
    duration, damage = inputs.total("ShadeDuration"), inputs.total("ShadeDamage")
    infinite = any(SHADE_INFINITE.match(str(e.get("text") or "").strip()) for e in lines or [])
    seconds = math.inf if infinite else SHADE_SECONDS * shade_scale(build, duration)
    part = SHADE_DAMAGE * max(0.0, 1 + damage / 100)
    how = ", ".join(s for s in (("Shade duration infinite (Sorrowshroud): the Shade Limit binds" if infinite else
                                 f"Shade duration {duration:+g}%"
                                 + (" with Skill Effect Duration" if duration_mods(build) != (0.0, 1.0) else "")
                                 + f": {seconds:.2f} s" if duration or duration_mods(build) != (0.0, 1.0) else ""),
                                (f"damage with Shades {damage:+g}%: each Shade x{part:.3f}" if damage else "")) if s)
    return seconds, part, how


# (TREAD3, 1.0 PREVIEW (GGG 73854d1) tree lines PoB can't read) lines that hold while the boss is on High Alert, on
# Ambushing Skills, or while you are in Stealth, at the shares this model's own Stealth cycle gives (no Stealth source: 0).
# High Alert (RESEARCH53: "Entering or breaking [Stealth] gives enemies High Alert for 8 s"): each entry's 8 s and its
# break's 8 s one main-skill use later overlap, so 8 s + one use a cycle, up to the whole fight. In Stealth: from the
# entry to the Ambush, one main-skill use (the model's own reading, LOW). Ambushing Skills: the main skill's Ambush share.
HIGH_ALERT_SECONDS = 8.0
STEALTH_SIDE_LINES = (  # (pattern, PoB's line at a magnitude of 1, which share, on the main skill only)
    (re.compile(r"^(\d+(?:\.\d+)?)% increased Damage against High Alert (?:Enemies|Targets)$", re.I),
     "1% increased Damage", "alert", False),
    (re.compile(r"^(\d+(?:\.\d+)?)% increased Critical Damage Bonus against High Alert (?:Enemies|Targets)$", re.I),
     "1% increased Critical Damage Bonus", "alert", False),
    (re.compile(r"^(\d+(?:\.\d+)?)% increased Critical Damage Bonus with Ambushing Skills$", re.I),
     "1% increased Critical Damage Bonus", "ambush", True),
    (re.compile(r"^(\d+(?:\.\d+)?)% increased Mana Regeneration rate while in Stealth$", re.I),
     "1% increased Mana Regeneration Rate", "stealth", False),
    # (R10 PARSE1, 1.0 game data 27335028 = live 27340507) item / jewel lines of the same kind, at the Ambush share:
    # ambushing_skill_critical_strike_chance_+% (AbyssModTrapUlamanSuffixAmbushingSkillCriticalHitChance (30-40)%, the
    # uniques' UniqueIncreasedCriticalStrikeChanceForAmbushingHits1/2 (Seske's Spoon) and its Bonded Soul Core, the Domhan
    # rows UniqueDomhanShadow3 / UniqueDomhanBodach4), ambushing_skill_immobilisation_buildup_+%
    # (AbyssModTrapAmanamuSuffixAmbushingSkillImmobilisationBuildup (25-35)%), and the dagger implicit
    # DaggerImplicitBleedFromStealth1 (local_chance_to_inflict_bleeding_%_with_ambushing_skills 100: "Ambushing Hits with
    # this weapon inflict Bleeding", the 5th element: its fixed value, 100% Bleed chance on the Ambushing uses)
    (re.compile(r"^(\d+(?:\.\d+)?)% increased Critical Hit chance with Ambushing Skills$", re.I),
     "1% increased Critical Hit Chance", "ambush", True),
    (re.compile(r"^(\d+(?:\.\d+)?)% increased Immobilisation Buildup with Ambushing Skills$", re.I),
     "1% increased Immobilisation Buildup", "ambush", True),
    (re.compile(r"^Ambushing Hits with this weapon inflict Bleeding$", re.I),
     "1% chance to inflict Bleeding with Melee Weapons", "ambush", True, 100.0),  # (A67-227: weapon attacks only)
    # (R10 PARSE3) the dagger implicit DaggerImplicitLuckyDamageFromStealth1 (local_damage_is_lucky_with_ambushing_skills:
    # "Damage of Ambushing Hits with this weapon is Lucky"; PoB 0.5 parses nothing of it, the overlay sweep): Lucky on the
    # Ambushing uses, as PoB's "N% chance for damage with hits to be lucky" (ModParser 4336: LuckyHitsChance BASE, which
    # CalcOffence 4265 blends per damage type: (1 - c) x (min + max) / 2 + c x (min / 3 + 2 max / 3)) at the Ambush
    # share. MEDIUM: the main skill taken to hit with the dagger (a skill using another weapon: an overcount, named).
    (re.compile(r"^Damage of Ambushing Hits with this weapon is Lucky$", re.I),
     "1% chance for damage with hits to be lucky", "ambush", True, 100.0),
    # (R10 PARSE12, hotfix 1.0.0c, game 27434897) Atsak's Sight's UniquePoisonOnCrit1 is now poison_on_ambushing_hit
    # ("Ambushing Hits inflict Poison", 1.0.0c line 68; was "Critical Hits Poison the enemy"): not weapon-local, so on
    # every Ambushing Hit of the main skill: 100% Poison chance at the Ambush share (PoB's "N% chance to Poison on Hit",
    # ModParser 857). PoB 1.0 parses nothing of the line (POE2T31130); no Stealth source: share 0, nothing.
    (re.compile(r"^Ambushing Hits inflict Poison$", re.I),
     "1% chance to Poison on Hit", "ambush", True, 100.0),
)


def high_alert_share(entries: float, speed: float) -> float:
    """The boss's share of the fight on High Alert: 8 s from each of the `entries` Stealth entries a second and from each
    break, one use (1 / `speed`) later. (MECHR67, D67) Published on build.stealth_entries["alert"] for the Blinded box."""
    if entries <= 0:
        return 0.0
    return min(1.0, entries * (HIGH_ALERT_SECONDS + (1 / speed if speed > 0 else 0.0)))


def stealth_side_shares(entries: float, speed: float, uses: float) -> dict[str, float]:
    """{'alert', 'ambush', 'stealth'}: the boss's share of the fight on High Alert, the main skill's uses that Ambush,
    your share of the fight in Stealth, from `entries` Stealth entries a second and the main skill's `speed` (uses/s;
    `uses`: at its share of the fight)."""
    if entries <= 0 or speed <= 0:
        return {"alert": 0.0, "ambush": 0.0, "stealth": 0.0}
    return {"alert": high_alert_share(entries, speed),
            "ambush": min(1.0, entries / uses) if uses > 0 else 0.0,
            "stealth": min(1.0, entries / speed)}


def stealth_side_lines(texts: list[str], shares: dict[str, float], name: str,
                       weights: dict[str, float] | None = None) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the build's STEALTH_SIDE_LINES at `shares` (stealth_side_shares). (PARSE4, AUDIT97 A67-327)
    `weights`: parse4_lines.hand_weights, a "with this weapon" line's weight by the hand the main skill hits with (0: a
    hand it doesn't use; not listed: 1)."""
    from builder.search import models

    mods, notes = [], []
    for pattern, line, kind, own, *fixed in STEALTH_SIDE_LINES:
        # (PARSE1) a row with a 5th element is a line without a number: that fixed value, once however many lines say it
        weigh = (lambda t: (weights or {}).get(t.strip(), 1.0))  # (PARSE4: the hand's weight)
        value = (fixed[0] * max([weigh(t) for t in texts if pattern.match(t.strip())], default=0.0)) if fixed else \
            sum(float(m.group(1)) * weigh(t) for t in texts if (m := pattern.match(t.strip())))
        if value <= 0:
            continue
        share = shares.get(kind, 0.0)
        if share > 0:
            mods.append(models.line(line, value * share, skill=name if own else None))
        what = {"alert": "the boss on High Alert (8 s from each Stealth entry and each break)",
                "ambush": f"{name}'s uses that Ambush", "stealth": "you in Stealth (entry to Ambush)"}[kind]
        notes.append({"label": f"{line.replace('1%', f'{value:g}%')} ({kind}){ASTERISK}",
                      "value": f"{value * share:.2f}% on average", "confidence": "LOW",
                      "basis": f"{share:.0%} of the fight {what}, from this build's Stealth entries (1.0 PREVIEW){ASTERISK}",
                      "play": "Enter Stealth and Ambush as the Ambush row says: without it 0, always on: the full "
                              f"{value:g}%{ASTERISK}"})
    return mods, notes


def _dark_torture_less(groups: list[dict], main: Any) -> float:
    """(R10 GEMR20) x0.7 when Dark Torture (enabled) supports the main skill's group, else 1 (r10_gemr1.DARK_TORTURE_LESS)."""
    from builder.search.r10_gemr1 import DARK_TORTURE, DARK_TORTURE_LESS
    group = next((g for g in groups if g.get("index") == getattr(main, "group", None)), None)
    held = any(n.get("name") == DARK_TORTURE and n.get("enabled", True) for n in (group or {}).get("gems") or [])
    return 1 - DARK_TORTURE_LESS / 100 if held else 1.0


# (MECHR20; the half-parse sweep, scratch/mechr19/halfparse_triage.tsv, an UNDERCOUNT) 1.0 tree notable Commandments of
# Silence (node 49819): "1% Increased Chaos Damage per Darkness spent in the last 8 seconds up to 30%" (and the same for
# Blind Effect: no damage on the boss here, not read). PoB half-parses and drops it; nothing read it (checked:
# "Commandments", "Darkness spent", "spend Darkness", "Darkness cost" on the lane tips' builder / engine / ledger; poe2db
# not consulted: UNVERIFIED there). Darkness is spent by Ambushes ("Ambushing Attacks expend all of your Darkness", GGG's
# popup above): the build's own Ambushes, each spending the Darkness ambush_model gives it, one every `cycle` s. With
# q = 8 / cycle, the Ambushes in the last 8 s are floor(q) + 1 for frac(q) of the time and floor(q) otherwise, so the
# fight's average is exact from those two counts (each capped at the line's cap). No Ambush or no Darkness: 0 (the note
# says so). A player buff: every Chaos hit of the build, not the main skill alone.
DARKNESS_SPENT_LINE = re.compile(
    r"^(\d+(?:\.\d+)?)% Increased Chaos Damage per Darkness spent in the last (\d+) seconds up to (\d+)%$", re.I)


def darkness_spent_lines(texts: list[str], darkness: float, cycle: float) -> tuple[list[dict], list[dict]]:
    """(MECHR20) "N% increased Chaos Damage per Darkness spent in the last S seconds up to C%" at the build's Ambushes:
    `darkness` spent by each, one every `cycle` s."""
    from builder.search import models

    found = [m for t in texts if (m := DARKNESS_SPENT_LINE.match(t.strip()))]
    if not found:
        return [], []
    mods, notes = [], []
    for m in found:
        per, window, cap = float(m.group(1)), float(m.group(2)), float(m.group(3))
        if darkness <= 0 or cycle <= 0:
            value, how = 0.0, "no Darkness spent (no Ambush with Darkness in this build): 0"
        else:
            q = window / cycle
            low = math.floor(q + 1e-9)
            frac = q - low
            value = (1 - frac) * min(cap, per * darkness * low) + frac * min(cap, per * darkness * (low + 1))
            how = (f"an Ambush every {cycle:.2f} s spending {darkness:.3g} Darkness: {low} to {low + 1} Ambushes in "
                   f"the last {window:g} s ({frac:.0%} of the time {low + 1}), up to {cap:g}%: {value:.1f}% on average")
        if value > 0:
            mods.append(models.line("1% increased Chaos Damage", value))
        notes.append({"label": f"Chaos Damage per Darkness spent (Commandments of Silence){ASTERISK}",
                      "value": f"{value:.1f}%", "confidence": "LOW (the Ambush cycle's own confidence)",
                      "basis": f"{per:g}% a Darkness spent in the last {window:g} s: {how}{ASTERISK}",
                      "play": f"Ambush with Darkness at least every {window:g} s: without it 0; with it up to {cap:g}% "
                              f"increased Chaos Damage{ASTERISK}"})
    return mods, notes


def shade_presence(makers: float, speed: float, seconds: float, survive: float = 0.0,
                   shades: float = 0.0) -> tuple[float, str]:
    """(MECHR33: Whispers from the Dark) (share of the fight at least one of your Shades stands, how): a Shade made each
    Stealth entry that leaves one (Shroud, the Assassin's entries, Scapegoat, Curtain Call: `makers` a second), one cycle
    (1 / makers + 1 / speed, as shades_alive) apart, each living `seconds`: min(1, seconds / cycle). Perfect Crime's soak
    (fewer Shades than living their duration: `shades` of `survive`) scales it down by that ratio (LOW)."""
    if makers <= 0 or speed <= 0 or seconds <= 0:
        return 0.0, "no Shade maker (Shroud, Into the Shadows / Bloodstalker, Scapegoat, Curtain Call): 0"
    cycle = 1 / makers + 1 / speed
    up = min(1.0, seconds / cycle)
    worn = min(1.0, shades / survive) if survive > 0 and shades < survive else 1.0
    return up * worn, (f"a Shade every {cycle:.2f} s living {seconds:g} s: one standing {up * worn:.0%} of the fight"
                       + (f" (x{worn:.2f}: Perfect Crime's soak kills them sooner)" if worn < 1 else ""))


def ambush_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]]:
    """The main skill's average more damage from the build's own Ambushes, and its labelled notes. Stealth sources:
    Shroud at its use rate; Duplicity at its triggers (PREVIEW5: pressed AND the boss's next landing Hit,
    builder/preview/duplicity.py). Darkness: Conceal's 10 on the Stealth it supports, plus Engulf in Darkness's (each
    explosion's Remnant +5, each Impale on an Engulfed boss +1) gained over the cycle, capped at 30."""
    from builder.preview import duplicity as dup
    from builder.search import conditions, models

    build.shade_flow = None  # (MECHR34: set below once the build's Shade makers are read; none: no Shade)
    build.shades_alive = None  # (MISSING7 10: (Shades standing on average, how), for "per Shade you have")
    build.ambush_darkness = None  # (MISSING1 O6: (Darkness gained a cycle, the cycle's seconds, how), darkness_flow)
    name = main.name
    build.ambush_side = None  # (PARSE4: the Ambush share for conditions' Ambush Break line, set below)
    build.cloak_guard = None  # (MISSING3 U30: set below)
    build.darkness_spent = None  # (MISSING3 U24, Inner Rage: (Darkness an Ambush consumes, Ambushes a second, missing3.inner_rage_flow's), set below)
    from builder.search.context import skill_types_of

    types = set(skill_types_of(build.ctx, name))
    if "Channel" in types and name in channel_keeps_stealth():  # (GEMR33: its release is Ambushing, see above)
        types.discard("Channel")
    groups = [g for g in build.call("groups")["groups"] if g.get("enabled") is not False]
    group = _stealth_group(groups, STEALTH_SKILL) if name != STEALTH_SKILL else None
    baiter = _stealth_group(groups, dup.DUPLICITY) if name != dup.DUPLICITY else None
    # (MECHR41, PARSE20's FOR mech-r1, an UNDERCOUNT) Shadowstep (Nightwalker's granted Spell; the 1.0 overlay types it
    # GrantsStealth, DoesNotBreakStealth, TicksCooldownInStealth): a Stealth entry at each use, pressed at its PoB use
    # rate (conditions.skill_use_rate: its cooldown with the build's Cooldown Recovery), as Shroud
    stepper = _stealth_group(groups, SHADOWSTEP) if name != SHADOWSTEP else None
    from builder.preview import assassin as asn  # (NEWS1: the Assassin's Stealth entries and Dark Fortune, R103-1)

    entry_nodes = asn.allocated(build) & {asn.FIRST_BLOOD, asn.VEIL_OF_NIGHT, asn.ELUSIVE_SHADE}
    # (MECHR3, PARSE7's FOR the Stealth owner) Fidelio's Curtain Call: Stealth (and a Shade) on each Mark Activation,
    # stats["_curtain_call"] = (entries a second, how) from mechr1.curtain_call_entries (Assumptions.models)
    curtain, curtain_how = stats.get("_curtain_call") or (0.0, "")
    curtain = max(float(curtain or 0.0), 0.0)
    try:  # (MECHR3: the total Stealth entries a second, set below once read; MECHR41, PARSE20: 'read, none' published
        # here, so readers tell it from 'not run' (None))
        build.stealth_entries = {"rate": 0.0, "how": "", "parts": {}}
    except AttributeError:
        pass
    if group is None and baiter is None and stepper is None and not entry_nodes and curtain <= 0:
        if name not in AMBUSH_SKILLS:
            return [], []
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM",
                     "basis": f"{name} can Ambush, but the build has no skill counted as entering Stealth (Shroud, Shadowstep, "
                              "Duplicity): 0. Eclipse alone gives none: its 100 Glory comes from Darkness gained, and with no "
                              "Ambush to spend it your Darkness fills once and stops (gained at the maximum it gives no "
                              "Glory: RESEARCH117 A26, MEDIUM-LOW); the 25-Spirit Stealth buff on poe2db's Shroud page isn't 1.0's (RESEARCH101 "
                              "R101-16: the 0.5 prototype)"}]
    request = getattr(build.ctx, "request", None)
    read = {**build.call("stats", fields=list(dict.fromkeys([*models.MODEL_FIELDS, *dup.FIELDS]))), **stats,
            "_boss": getattr(request, "boss", None)}
    used, why = 0.0, ""
    if group is not None:
        rates = build.call("useRates", indices=[group["index"]])["rates"]
        rate = next((r for r in rates if r.get("name") == STEALTH_SKILL), None)
        used, why, _ = conditions.skill_use_rate(rate, models.press_choices(build)) if rate else (0.0, "", True)
    stepped, step_why = 0.0, ""
    if stepper is not None:
        step_row = next((r for r in build.call("useRates", indices=[stepper["index"]])["rates"]
                         if r.get("name") == SHADOWSTEP), None)
        stepped, step_why, _ = (conditions.skill_use_rate(step_row, models.press_choices(build)) if step_row
                                else (0.0, "", True))
    baited, bait = dup.duplicity_rate(build, read) if baiter is not None else (0.0, {})
    extra = [dup.duplicity_note(baited, bait)] if bait else []
    entered, entered_how, entered_play = asn.stealth_entries(build, read) if entry_nodes else (0.0, [], [])
    speed = models.number(stats.get("Speed"))
    uses = models.number(models.at_main_share(stats).get("Speed"))
    total = used + baited + entered + curtain + stepped
    sources = " and ".join(s for s, r in ((f"Shroud ({why})", used), (f"Duplicity ({baited:.3f}/s)", baited),
                                          (f"Shadowstep ({step_why})", stepped),
                                          ("; ".join(entered_how), entered),
                                          (f"Curtain Call ({curtain_how})", curtain)) if r > 0)
    try:  # (MECHR3: every Stealth source's entries a second, for any reader: Fidelio's Lucky Deflect, Tailwind, ...)
        build.stealth_entries = {"rate": total, "how": sources, "alert": high_alert_share(total, speed),
                                 "parts": {"Shroud": used, "Duplicity": baited, "Assassin": entered,
                                           "Curtain Call": curtain, "Shadowstep": stepped}}
    except AttributeError:
        pass
    if "Attack" not in types or "Channel" in types:  # (MECHR3: after the entries are published)
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM",
                     "basis": f"{name} can't Ambush: an Ambush is an Attack and Channelling skills can't (poe2db "
                              "Ambushing): 0"}]
    if total <= 0 or speed <= 0:
        if extra and used <= 0 and speed > 0 and bait.get("hits", 0) > 0:  # (PREVIEW6: why it sits at 0 presses)
            rate = bait["hits"]
            boom, _ = dup.engulf_explosions(read, name, rate)
            gain, _ = dup.darkness_gain(read, name, rate, boom, dup.side_impales(build))
            cycle = 1 / rate + 1 / speed
            dark = min(DARKNESS_MAX, DARKNESS_ON_STEALTH * _concealed(baiter) + gain * cycle)
            more, _, _ = ambush_more(1 / cycle, uses, dark, 0)
            own = models.number(read.get("LedgerBaseMultiplier")) * 100  # (R65-18: its Shade's retaliation)
            dup_pct, dup_pct_how = dup.retaliation_pct(dup.gem_level(build))  # (GEMR38, FIXUP10 (3): its gem level's)
            back = rate * dup_pct / own / uses if own > 0 and uses > 0 else 0.0
            extra[0]["play"] = dup.idle_play(bait, name, more, dark, _concealed(baiter), back, dup_pct_how)
        return [], [{"label": LABEL, "value": 0, "confidence": "MEDIUM",
                     "basis": ("Shroud / Duplicity is in the build but isn't used"
                               + (f" (Shroud: no rate read{': ' + why if why else ''})" if group is not None else "")
                               + ": 0")}] + extra
    # (R10 NEWS4) a landing boss Hit in Stealth breaks it before the Ambush (stealth_breaks; row: the boss can't find you)
    from builder.preview import assassin as _asn

    its = _asn.into_shadows_rate(build, read)[0] if entry_nodes else 0.0
    brk = stealth_breaks(build, read, total, baited + its, 1 / speed)
    unbroken_total = total
    brk_mods, brk_notes = stealth_side(build, read, brk, 1 / speed, name, baited)
    if brk["kept"] <= 0:
        return brk_mods, [{"label": LABEL, "value": 0, "confidence": "LOW",
                           "basis": f"{sources}, but {brk['how']}: no Ambush lands (row: the boss can't find you in "
                                    f"Stealth, every entry Ambushes){ASTERISK}"}] + extra + brk_notes
    total = brk["kept"]
    # (its cooldown doesn't recover in Stealth, which lasts until the Ambush: one main-skill use later, LOW)
    cycle = 1 / total + 1 / speed
    # (R10 NEWS4: over EVERY entry, kept or broken: Conceal's 10 rides on each Shroud / Duplicity Stealth, so its share
    # of the Ambushes that land stays the same; dividing by the kept ones alone gave more than 10, POE2T15151)
    conceal = DARKNESS_ON_STEALTH * (used * _concealed(group) + baited * _concealed(baiter)
                                     + stepped * _concealed(stepper)) / unbroken_total
    from builder.preview.skills import duplicity_darkness, side_engulf_darkness  # (MECHR16 / MECHR17)

    # (MECHR17: Duplicity's Engulfs a side Shadow Extraction Consumes first are off; its Consume explosions' Remnants on)
    explosions, boom, gain, gained = duplicity_darkness(build, name, read, baited)

    _side_booms, side_gain, side_how = side_engulf_darkness(build, name, read)
    if side_gain > 0:
        gain, gained = gain + side_gain, "; ".join(x for x in (gained, side_how) if x)
        boom = boom or "the side makers' Immobilises (side_engulf_darkness)"
    grim_group = _stealth_group(groups, GRIM_BARGAIN)
    grim = grim_group is not None and name != GRIM_BARGAIN
    grim_more = grim_consume_more(next((float(g.get("level") or 0) for g in (grim_group or {}).get("gems") or []
                                        if g.get("name") == GRIM_BARGAIN), None)) if grim else 0.0
    if grim:  # (MISSING6, U96: with its quality, 0.25% more a point: the build's own value)
        from builder.search import missing6

        grim_more = max(grim_more, missing6.own_stat(build, GRIM_BARGAIN, missing6.GRIM_CONSUME) / 100)
    crits = models.crits_per_second(models.at_main_share(read)) if grim else 0.0
    grim_gain = grim_bargain_darkness(crits, cycle) if grim else 0.0
    # (R10 NEWS4) the 1.0 tree's lines (ambush_inputs): maximum Darkness, "count as consuming N% increased amount of
    # Darkness" (added to Grim Bargain's 10%: both 'increased'), "N% increased Damage with Ambushing Skills"
    tree = ambush_inputs(build)
    cap = tree["max"]
    consume = (1 + grim_more if grim else 1.0) + tree["consume"] / 100
    # (R10 GEMR20, an OVERCOUNT before) Dark Torture on the main: "Supported Skills have 30% less effect of Darkness"
    # (skill_count_as_consuming_darkness_amount_+%_final -30) holds on its Stealth Ambushes too; r10_gemr1.dark_torture_for
    # (its Darkness-bought Ambushes) applies it there and adds nothing when this model already Ambushes
    dark_torture = _dark_torture_less(groups, main)
    consume *= dark_torture
    fortune = asn.dark_fortune_regen(build) * cycle  # (Dark Fortune: 3 Darkness a second between Ambushes)
    dark_gained = conceal + tree.get("enter", 0) + gain * cycle + grim_gain + fortune  # (MECHR1: "enter")
    darkness = min(cap, dark_gained)
    build.ambush_darkness = (dark_gained, cycle, "Dark Fortune, Grim Bargain, Conceal, Engulf: the Ambush row's sources")
    burst = conceal + tree.get("enter", 0)
    from builder.search import missing3

    own_group = next((g for g in groups if g.get("index") == getattr(main, "group", None)), None) or {}
    rage_share = consume * missing3.inner_rage_pct(  # (A67-601)
        g.get("name") for g in own_group.get("gems") or [] if g.get("enabled", True))
    darkness, rage_how = darkness_beside_rage(build, darkness, dark_gained - burst, burst, cycle, cap,
                                              rage_share)  # (MISSING1 O6)
    skill_inc, inc_how = skill_damage_inc(build, stats) if tree["damage"] else (0.0, "")
    amb_f = ambush_damage_factor(tree["damage"], skill_inc)
    melee = "Melee" in types
    if grim:  # (MISSING6, U96: Grim Bargain's alternate quality, Critical Hit Chance below maximum Darkness)
        brk_mods = brk_mods + missing6.grim_crit(
            build, name, conceal + tree.get("enter", 0) + gain * cycle + grim_gain + fortune, cap)
    # (R10 NEWD5, AUDIT75 A67-119: NEWD4's note here was wrong) Dissimulation / Deceptive Coin are MAIN-TREE notables in
    # GGG's tree export 73854d1 (5207 / 19206), not Infiltrator nodes: the limit is read by meaning (shade_limit)
    limit, limit_how = shade_limit(build)
    shade_seconds, shade_part, shade_how = shade_inputs(build)  # (TREAD3: the tree's Shade lines)
    from builder.preview.infiltrator import scapegoat_shades  # (NEWS1: Perfect Crime's Scapegoat, R103-2)

    goat, goat_how = scapegoat_shades(build, read)
    # (Shroud, Bloodstalker, Into The Shadows and Scapegoat each leave a Shade; MECHR3: Curtain Call "leaves a Shade
    # where you stood", its overlay description)
    makers = used + entered + goat + curtain
    pd_extra, pd_how = prospero_extra(build, [str(e.get("text") or "") for e in tree_lines(build)])  # (MECHR34)
    if pd_how:
        shade_how = "; ".join(x for x in (shade_how, pd_how) if x)
    if makers > 0:  # (MECHR34: Shades made and ending a second, for Prospero's Due in the charge model)
        made = 1 / (1 / makers + 1 / speed)
        build.shade_flow = (made, made * (1 + pd_extra),
                            f"a Shade made every {1 / made:.2f} s" + (f", +{pd_extra:.2f} a creation" if pd_extra else ""))
        held = min(float(limit), made * (1 + pd_extra) * shade_seconds)  # (Little's law; the limit's cut MEDIUM)
        build.shades_alive = (held, f"{made * (1 + pd_extra):.3f} Shades a second x {shade_seconds:g} s, at most {limit:g}")
    shades = (shades_alive(1 / makers + 1 / speed, limit=limit, seconds=shade_seconds, per=1 + pd_extra)
              if makers > 0 and melee else 0)
    # (NEWS2, AUDIT69 A67-65) Perfect Crime: every Shade takes 20% of each landing boss Hit, so its life comes from the
    # boss preset's Hits, not a flat 6 s; rows: the Shades surviving their 6 s, one Hit killing one
    from builder.preview.infiltrator import PERFECT_CRIME, allocated, perfect_crime_soak

    survive, one_hit, soak_how = shades, shades, ""
    if shades and PERFECT_CRIME in allocated(build):
        soak = perfect_crime_soak(build, read)
        if soak is None:
            soak_how = ("Perfect Crime's 20% of each Hit wears the Shades down, but no landing boss Hit or hit size is "
                        "read: read as living their 6 s (LOW)")
        else:
            kill, every, soak_how = soak
            shades = shades_at_ambush_per(1 / makers + 1 / speed, 1 / speed, every, kill, per=1 + pd_extra, limit=limit,
                                          seconds=shade_seconds)
            one_hit = shades_at_ambush_per(1 / makers + 1 / speed, 1 / speed, every, 1, per=1 + pd_extra, limit=limit,
                                           seconds=shade_seconds)
    try:  # (TREAD3: the High Alert / Ambushing / in-Stealth lines, STEALTH_SIDE_LINES)
        side_entries = build.call("sourceLines")["lines"]
        side_texts = [e["text"] for e in side_entries]
    except Exception:  # noqa: BLE001
        side_entries, side_texts = [], []
    from builder.search import parse4_lines  # (PARSE4: the dagger's "with this weapon" Ambush lines, by the hand)

    try:
        side_hands = build.call("stats", fields=parse4_lines.HAND_FIELDS)
    except Exception:  # noqa: BLE001
        side_hands = {}
    side_weights = parse4_lines.hand_weights(side_entries, side_hands)
    knife = knife_ambush(build, main, stats, darkness, 1 / cycle)
    ratio = knife["ratio"] if knife else 1.0
    # (MECHR3, RESEARCH115 A5, MEDIUM-HIGH: an UNDERCOUNT before) a Shade's Echo IS an Ambushing Hit: KeywordPopups 1147
    # Echo "is part of the same Skill use. Any damage dealt is dealt by you", 1099 "Any Hit from an Ambushing Attack is an
    # Ambushing Hit": "increased Damage with Ambushing Skills" scales the Echoes too (was 1 there; that reading kept as
    # a row below)
    from builder.search import r10_gemr1  # (R10 GEMR15: r10_gemr1.DUAL_AMBUSH_STAT's note, Dagger Stab)
    dual_amb, dual_how = r10_gemr1.ambush_dual(build, name, stats)
    ratio *= dual_amb
    kw = {"shade_damage": shade_part, "cap": cap, "ambush": amb_f, "shade_ambush": amb_f}
    more, each, share = ambush_more(1 / cycle, uses, darkness, shades, ratio, consume, **kw)
    # (MISSING2 U14: an UNDERCOUNT before) Eclipse: every Attack an Ambush at maximum Darkness while it lasts, from this
    # build's own Darkness a second (missing2.eclipse; the note above its constants)
    from builder.search import missing2 as ecl_model

    ecl_group, ecl = _stealth_group(groups, ecl_model.ECLIPSE), None
    if ecl_group is not None and not (knife is not None and knife["no_hit"]):
        ecl_knife = knife_ambush(build, main, stats, cap, uses)
        ecl_ratio = (ecl_knife["ratio"] if ecl_knife else 1.0) * dual_amb
        ecl = ecl_model.eclipse(
            build, main, ecl_group, side_texts, darkness, darkness / cycle, cap, 1 + max(more, 0.0),
            lambda standing: ambush_more(uses, uses, cap, standing, ecl_ratio, consume, **kw)[1],
            shades, build.shade_flow[1] if build.shade_flow and melee else 0.0, limit, stats.get("_forbidden") or ())
        extra = extra + (ecl["notes"] if ecl else [])
    ecl_share = ecl["share"] if ecl else 0.0
    side_shares = stealth_side_shares(1 / cycle, speed, uses)
    side_shares["ambush"] += ecl_share * (1 - side_shares["ambush"])  # (MISSING2 U14)
    build.ambush_side = {"share": side_shares["ambush"], "weights": side_weights}
    side_mods, side_notes = stealth_side_lines(side_texts, side_shares, name, side_weights)
    side_mods, side_notes = brk_mods + side_mods, brk_notes + side_notes  # (R10 NEWS4: stealth_side's rows too)
    spent_mods, spent_notes = darkness_spent_lines(side_texts, darkness, cycle)  # (MECHR20: Commandments of Silence)
    side_mods, side_notes = side_mods + spent_mods, side_notes + spent_notes
    if knife is not None and knife["no_hit"]:  # (PREVIEW4: Ethereal Knives' Stealth version deals no damage)
        share = min(1.0, (1 / cycle) / uses) if uses > 0 else 0.0
        basis = (f"{sources} put {share:.0%} of {name}'s uses in Stealth (every {cycle:.2f} s), and {name} used from "
                 f"Stealth doesn't hit (poe2db: its Stealth version 'Does not Hit'): those uses deal no damage, "
                 f"{-share:+.1%} DPS. {knife['row']}{ASTERISK}")
        return ([models.line("1% more Damage", -100 * share, skill=name)] + side_mods,
                [{"label": LABEL, "value": round(-share, 3), "confidence": "LOW", "basis": basis,
                  "play": f"Don't use {name} from Stealth for damage: its Stealth throw deals none{ASTERISK}"}] + extra
                + side_notes)
    try:  # (MECHR1: the main skill's Ambush share, for mechr1.lunaris_ambush ("Ambushing Strikes are Lunaris Boosted"))
        build.ambush_share = (share, f"{sources}: an Ambush every {cycle:.2f} s, {share:.0%} of {name}'s uses")
        # (MECHR1: the player's own Ambushing use (no Shades) over a plain use, the Ambushes and Stealth entries a
        # second, for mechr1's Corrupted Blood / Surprise / Tailwind reads)
        own_each = ambush_more(1 / cycle, uses, darkness, 0, ratio, consume, **kw)[1]
        # (MECHR2, AUDIT97 404p: "more", the average Ambush more this model installs, so a reader of PoB's TotalDPS
        # can take it back out: mechr1.ambush_corrupted_blood)
        # (MECHR3, RESEARCH115 A5) "shade_each": the Shades' Echoes of one Ambush over a plain use (each Shade in
        # range 50% less x its Darkness / Ambushing damage), each an Ambushing Hit by you: mechr1's Corrupted Blood
        build.ambush_hit = {"rate": 1 / cycle, "each": own_each, "more": max(more, 0.0), "entries": unbroken_total,
                            "darkness": darkness,  # (MISSING2 U14: missing2.eclipse_round's)
                            "shade_each": max(each - own_each, 0.0), "shades": shades,
                            "tailwind": tree.get("tailwind", 0), "how": f"{sources}: an Ambush every {cycle:.2f} s",
                            "shade_up": shade_presence(makers, speed, shade_seconds, survive, shades)}
        if ecl_share > 0:  # (MISSING2 U14: the Ambushes of both parts of the fight, for the same readers)
            slow, fast = (1 - ecl["up"] - ecl["lost"]) / cycle, ecl_share * uses
            own_ecl = ambush_more(uses, uses, cap, 0, ecl_ratio, consume, **kw)[1]
            hit = build.ambush_hit
            hit.update({"rate": slow + fast, "each": (slow * own_each + fast * own_ecl) / (slow + fast),
                        "shade_each": (slow * hit["shade_each"] + fast * max(ecl["each"] - own_ecl, 0.0)) / (slow + fast),
                        "more": (1 - ecl_share) * (1 + max(more, 0.0)) + ecl_share * ecl["each"] - 1,
                        "how": hit["how"] + f", and every use while Eclipse is up ({ecl['up']:.0%} of the fight)"})
            build.ambush_share = (share + ecl_share * (1 - share), build.ambush_share[1]
                                  + f", and all of them while Eclipse is up ({ecl['up']:.0%} of the fight)")
    except AttributeError:  # (a stand-in build without attributes)
        pass
    plain, _, _ = ambush_more(1 / cycle, uses, darkness, 0, ratio, consume, **kw)
    # (PARSE5, AUDIT97 A67-332, the manager 16 Dec 05:43) parse-3's Ambush Corrupted Blood model removed: mech-r1's
    # mechr1.ambush_corrupted_blood (18b3ca596, the one Corrupted Blood pool) reads the line; a second copy doubled it
    bare, _, _ = ambush_more(1 / cycle, uses, conceal, shades, ratio, consume, **kw)
    lived = shades_alive(cycle, limit=limit, seconds=shade_seconds) if melee and baited > 0 else shades
    living, _, _ = ambush_more(1 / cycle, uses, darkness, lived, ratio, consume, **kw)
    without_grim, _, _ = ambush_more(1 / cycle, uses, min(darkness, conceal + gain * cycle + fortune), shades, ratio,
                                      (1 + tree["consume"] / 100) * dark_torture, **kw)
    survived, _, _ = ambush_more(1 / cycle, uses, darkness, survive, ratio, consume, **kw)
    one_hit_more, _, _ = ambush_more(1 / cycle, uses, darkness, one_hit, ratio, consume, **kw)
    # (R10 NEWS4) rows for the tree's lines: without them; (MECHR3) the Ambushing damage NOT on the Shades' Echoes (the
    # old reading, before RESEARCH115 A5)
    bare_tree, _, _ = ambush_more(1 / cycle, uses, min(DARKNESS_MAX, darkness), shades, ratio,
                                  (1 + grim_more if grim else 1.0) * dark_torture, shade_damage=shade_part)
    shade_amb, _, _ = ambush_more(1 / cycle, uses, darkness, shades, ratio, consume, **{**kw, "shade_ambush": 1.0})
    tree_on = bool(tree["how"])
    whole, _, _ = ambush_more(1 / (1 / unbroken_total + 1 / speed), uses, darkness, shades, ratio, consume, **kw)
    if more <= 0:
        return side_mods, [{"label": LABEL, "value": 0, "confidence": "LOW", AMBUSH_SHARE: share,
                     "basis": f"{sources}: an Ambush every {cycle:.2f} s, but no Darkness (no Conceal, no Engulf, no "
                              f"Grim Bargain crits) and no "
                              f"Shade repeats this skill: 0{rage_how}"}] + extra + side_notes
    basis = (f"{sources} give an Ambush every {cycle:.2f} s, {share:.0%} of {name}'s uses. Each Ambush: "
             f"{darkness:.3g} Darkness x{1 + DARKNESS_MORE * darkness * consume:.2f} (Conceal {conceal:.3g}"
             + (f"; Engulf in Darkness +{gain * cycle:.1f} a cycle: {gained}; explosions from {boom}" if gain > 0 else "")
             + (f"; Dark Fortune +{fortune:.1f} a cycle (3 a second)" if fortune > 0 else "")
             + (f"; Grim Bargain +{grim_gain:.1f} a cycle from {crits:.2f} crits a second of {name}, each Darkness "
                f"counted as {consume:.1f}" if grim else "")
             + (f"; the tree's Darkness Effect: each Darkness counted as {consume:.2f}" if tree["consume"] else "")
             + (f"; Dark Torture: 30% less effect of Darkness, x{dark_torture:.2f}" if dark_torture != 1 else "")
             + f"; at most {cap:g}{rage_how}), {shades:.3g} Shade(s) repeating it at 50% less ({limit_how})"
             + (f" ({goat_how})" if goat > 0 else "")
             + (f" ({soak_how})" if soak_how else "")
             + (f", +{darkness:.0f} knives for the Darkness spent (x{ratio:.2f} the knives on the boss)"
                if knife and ratio != 1.0 else "")
             + (f"; {dual_how}" if dual_how else "")
             + (f" ({shade_how})" if shade_how else "")
             + (f", {tree['damage']:+g}% increased Damage with Ambushing Skills beside {inc_how}: x{amb_f:.3f} on "
                f"your Ambushing hit and the Shades' Echoes (Ambushing Hits too: RESEARCH115 A5, MEDIUM-HIGH)"
                if tree["damage"] else "")
             + f", x{each:.2f} in all. Shades are taken to be in range (LOW: no range is published)"
             + (", Duplicity's Shade taken to die to the Hit it takes (327 Life)" if baited > 0 else "")
             + f". Rows: with them {more:+.1%} DPS on average, with none in range {plain:+.1%}"
             + (f", without Engulf's Darkness {bare:+.1%}" if gain > 0 else "")
             + (f", without Grim Bargain {without_grim:+.1%}" if grim else "")
             + (f", Duplicity's Shades living their 6 s too ({lived}) {living:+.1%}" if lived != shades else "")
             + (f", Shades survive their 6 s ({survive}) {survived:+.1%}, one Hit kills one ({one_hit:.3g}) "
                f"{one_hit_more:+.1%}" if soak_how else "")
             + (f", without the 1.0 tree's Ambush / Darkness lines ({tree['how']}) {bare_tree:+.1%}" if tree_on else "")
             + (f", the Ambushing damage on your hit only (not the Echoes) {shade_amb:+.1%}" if tree["damage"] and shades
                else "")
             + (f". Stealth broken by Hits: {brk['how']}; row: the boss can't find you in Stealth (no entry lost) "
                f"{whole:+.1%}" if brk["lost"] > 0 else "")
             + f". Other Darkness sources aren't counted (an UNDERCOUNT){ASTERISK}")
    plays = []
    if used > 0:
        plays.append(f"Use Shroud on cooldown next to the boss, then attack with {name} to Ambush")
    if baited > 0:
        plays.append(f"press Duplicity as the boss winds up and let its Shade take the Hit, then Ambush with {name}")
    plays += entered_play
    if fortune > 0:
        plays.append("let Dark Fortune refill the Darkness between Ambushes")
    if gain > 0:
        plays.append("collect the Engulf explosions' Remnants (+3 Darkness each)")
    if grim and grim_gain > 0:
        plays.append(f"keep Grim Bargain up: {name}'s Critical Hits keep its Darkness coming (3 a second while you have Crit Recently)")
    play = "; ".join(plays)
    note = {"label": LABEL, "value": round(more, 3), "confidence": "LOW", "basis": basis, AMBUSH_SHARE: share,
            "play": play[:1].upper() + play[1:] + f". Stay close so your Shades can reach the boss. Without a Stealth source: no "
                                       f"Ambush{ASTERISK}"}
    if cycle > 0:
        build.darkness_spent = (max(0.0, darkness) * max(0.0, consume), 1 / cycle,
                                ((dark_gained - burst) / cycle, burst, cap, consume))  # (A67-601: inner_rage_flow)
    cloaked = _stealth_group(groups, CLOAK_OF_DARKNESS)
    if cloaked is not None and name != CLOAK_OF_DARKNESS and cycle > 0:
        # (MISSING3 U30, an UNDERCOUNT: shown only before) Assumptions.event_guards lists it with the build's other Guards
        level = next((g.get("level") for g in cloaked.get("gems") or [] if g.get("name") == CLOAK_OF_DARKNESS), None)
        each, seconds = missing3.cloak_per_darkness(level)
        build.cloak_guard = (cloak_guard(darkness, consume, cycle, each, seconds)[0], 1 / cycle, seconds,
                             f"{each:g} Guard a Darkness consumed (level {level or 13:g}): {darkness:.3g} an Ambush "
                             f"(x{consume:.1f}), an Ambush with {name} each {cycle:.2f} s"
                             + (" (that cycle counted through Eclipse's time too; Guard from Eclipse's own Ambushes isn't: "
                                "LOW)" if ecl_share > 0 else ""))
    whole_more = more if ecl_share <= 0 else (1 - ecl_share) * (1 + more) + ecl_share * ecl["each"] - 1  # (MISSING2 U14)
    return ([models.line("1% more Damage", 100 * whole_more, skill=name)] + (ecl["mods"] if ecl else []) + side_mods,
            [note] + extra + side_notes)
