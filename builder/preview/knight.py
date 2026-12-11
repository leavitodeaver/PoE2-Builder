"""The Knight (the Duelist's 1.0 ascendancy) as 1.0 preview content (R10 NEWD2; the manager, 9 Dec 23:49; RESEARCH103
R103-3, research/ascendancies-1-0-official-r103.md: GGG's OFFICIAL screenshots, post 683 Knight1/2.png, MEDIUM-HIGH;
the minor nodes from poe2db's Knight page, read 8 Dec 2026, MEDIUM-HIGH: not on the screenshots, neither confirmed nor
contradicted). Every line "subject to change": RE-CHECK at the 11 Dec data.

The class is the Master at Arms' Duelist (builder/preview/master_at_arms.py: the Mercenary's start, sent to PoB as a
Mercenary with no ascendancy, read back as a Duelist); this module holds the Knight's nodes and applies them:
- lines PoB parses (checked one by one through bridge.parseLines, POE2T15033) go to PoB as assumption lines;
- lines it can't parse join the build's sourceLines, so the tool's text models read them as a passive's: the three
  "Skills which require Glory generate N Glory every 2 seconds" lines feed models.glory_lines (GLORY_FLAT) for every
  Glory skill of the build;
- the rest are modelled here from the build's own rates (no flat rates): Lead the Crusade's x1.15 against a single
  Rare / Unique in your Presence (conditions.boss_in_presence), Liberator's Chariot (its Glory from the main's Attack
  hits on the boss and the build's Glory lines), the Honourbound cycle (Valour from the boss in your Presence and the
  Glory the Chariot consumes; Strikes spend it), Oathsworn's Shrine buff share of that cycle.
GAPS (no numbers on any source, R103-5): Wave of Justice, the Chariot's Explosion / Banner tabs, the five Standards'
damage and buffs, the Shrine pool: rows at 0, said (UNDERCOUNTs), never silent.

The layout (R103-3, MEDIUM-HIGH; the minors' places from knight.json's 'after', MEDIUM): five branches from the start;
Lead the Crusade after Glorious Entrance OR Bannerlord (through the second Glory Generation, LOW: one shared small taken,
as the 7 minor / notable pairs); Oathsworn after Honourbound. Each node 1 point, 8 points (tree.ASCENDANCY_POINTS);
the start free.
"""

from __future__ import annotations

import math
from copy import deepcopy
from typing import Any

from builder.preview import ASTERISK

CLASS, ASCENDANCY = "Duelist", "Knight"
POINTS = 8
CONFIDENCE = ("MEDIUM-HIGH for the notables' text (GGG's official screenshots, post 683); the minors' text and places "
              "MEDIUM (poe2db); a point a node (LOW-MEDIUM)")

# node: (parents (any one allocated suffices; () = next to the start), [(line, parsed by PoB (POE2T15033))])
NODES: dict[str, tuple[tuple[str, ...], list[tuple[str, bool]]]] = {
    "Banner Duration": ((), [("Banner Skills have 25% increased Duration", True)]),
    "Bannerlord": (("Banner Duration",), []),  # (its line is the chosen Standard: STANDARDS)
    "Glory Generation": ((), [("Skills which require Glory generate 1 Glory every 2 seconds", False)]),
    "Glorious Entrance": (("Glory Generation",), [("Grants Skill: Liberator's Chariot", False)]),
    # (R10 NEWD4: the links and smalls as in GGG's 1.0.0 preview tree export 73854d1, scratch/ggg1/asc/Duelist2.cards.txt;
    # 1.0 PREVIEW: subject to change. Glorious Entrance 7040 -> Glory Generation 62406 -> Lead the Crusade 52121, and
    # Bannerlord 36189 -> Banner Area 30474 -> Lead the Crusade: poe2db's layout had Bannerlord reach the second Glory
    # Generation. Honourbound 39210 -> Armour and Evasion 60122 -> Oathsworn 14460: there is NO "Empowered Attack Damage"
    # small (poe2db's; checked: every Duelist2 node and override in the file), so its 20% increased Empowered Attack
    # Damage is gone (an OVERCOUNT fixed).)
    "Glory Generation (second)": (("Glorious Entrance",),
                                  [("Skills which require Glory generate 1 Glory every 2 seconds", False)]),
    "Banner Area": (("Bannerlord",), [("Banner Skills have 15% increased Area of Effect", True)]),
    "Lead the Crusade": (("Glory Generation (second)", "Banner Area"),
                         [("Skills which require Glory generate 3 Glory every 2 seconds", False)]),  # (+ CRUSADE)
    "Armour and Evasion": ((), [("15% increased Armour and Evasion Rating", True)]),
    "Honourbound": (("Armour and Evasion",), [("Grants Skill: Honourbound Blade", False),
                                              ("Gain 4 Valour every 2 seconds while a Rare or Unique monster is in "
                                               "your Presence", False),
                                              ("Gain 4 Valour per 10 Glory consumed", False)]),
    "Armour and Evasion (second)": (("Honourbound",), [("15% increased Armour and Evasion Rating", True)]),
    "Oathsworn": (("Armour and Evasion (second)",), [("When you become Honourbound, gain a random non-damaging Shrine "
                                                      "buff for 20 seconds", False)]),
    "Companion Damage": ((), [("Companions deal 15% increased Damage", True)]),
    "Esteemed Mentor": (("Companion Damage",), [("Grants Skill: Summon Squire", False)]),
    "Block": ((), [("8% increased Block chance", True)]),
    "Righteous Bastion": (("Block",), [("Gain Guard for 4 seconds equal to 25% of Damage Blocked", False)]),
}
# (NEWD2) granted skills this module models itself: their "Grants Skill" line stays out of sourceLines, so the generic
# "granted by a passive, PoB built no skill: not counted" row doesn't contradict the model's row
MODELLED_GRANTS = frozenset({"Grants Skill: Liberator's Chariot"})
STANDARDS = ("Maraketh Standard", "Karui Standard", "Vaal Standard", "Ezomyte Standard", "Kalguuran Standard")
# Lead the Crusade's "Select One" (R103-3 (c)): option 1's more Damage and option 2's less Damage taken need a SINGLE
# Rare or Unique enemy in your Presence (PoB parses those two only partly: modelled here); the Surrounded halves PoB parses.
SINGLE_MORE = "15% more Damage while a single Rare or Unique enemy is in your Presence"
SINGLE_LESS_TAKEN = "15% less Damage taken while a single Rare or Unique enemy is in your Presence"
CRUSADE = {1: [(SINGLE_MORE, False), ("15% less Damage taken while Surrounded", True)],
           2: [("15% more Damage while Surrounded", True), (SINGLE_LESS_TAKEN, False)]}
CRUSADE_MORE = 15.0
# The Standards' rates (L15 cards, R103-3): (made when a Banner is placed, one every N s); their damage / buffs: GAP
STANDARD_RATES = {"Maraketh Standard": (3, 2.2, "Whirlwinds"), "Karui Standard": (3, 1.4, "Earthen Protrusions"),
                  "Vaal Standard": (2, 8.0, "Blood Fields"), "Ezomyte Standard": (0, 0.0, "curses"),
                  "Kalguuran Standard": (6, 0.75, "Runemarks")}
# Liberator's Chariot, level 15 (GGG's card, R103-3 (4); poe2db's L13 474% / 800% / 50% is older)
CHARIOT_PCT = 558.0
CHARIOT_GLORY = 100.0  # "Requires 100 Glory to use"
CHARIOT_POWER_SHARE = 1.0 * 0.5  # "100% of Monster Power as Glory when you Hit with an Attack", "50% less ... Unique"
CHARIOT_ADDED_TIME = 0.10  # "Added Attack Time +0.10s"
# Honourbound (R103-3 (1)): 4 Valour every 2 s with a Rare / Unique in your Presence; 4 per 10 Glory consumed
VALOUR_PER_2S, VALOUR_PER_10_GLORY, VALOUR_PER_STRIKE = 4.0, 4.0, 5.0
# (R10 NEWD4; were GAPs, R103-5) the level-1 numbers GGG's 1.0.0 preview tree export prints (73854d1; 1.0 PREVIEW:
# subject to change): Honourbound 39210's Wave of Justice "Attack Damage: 80%", cooldown 0.25 s, 5 m wave; Glorious
# Entrance 7040's Explosion tab "Attack Damage: 240%", 2.4 m, "Explodes when Charge ends near Enemies or Terrain" (its
# Charge 180% at L1 against the screenshot's 558% at L15). The tool reads the Chariot at L15, so best judgment (LOW,
# RE-CHECK at the 11 Dec gem data): the Knight's other skills grow as the Chariot does, x3.1; rows level 1 and Sand of
# the Dunes' growth (x2.35).
KNIGHT_GROWTH = CHARIOT_PCT / 180.0
KNIGHT_GROWTH_ROWS = (("level 1", 1.0), ("Sand of the Dunes' growth", 47.0 / 20.0))
WAVE_L1, WAVE_COOLDOWN, EXPLOSION_L1 = 80.0, 0.25, 240.0


def growth_rows(dps: float) -> str:
    return ", ".join(f"{name} {dps * g / KNIGHT_GROWTH:,.0f}" for name, g in KNIGHT_GROWTH_ROWS)
SHRINE_SECONDS = 20.0


def default_allocation() -> dict:
    """The allocation a fresh Knight starts from (choose() improves it): the damage branch (Glory, the Chariot, Lead
    the Crusade 1) and Honourbound to Oathsworn: 8 points."""
    return {"nodes": ["Glory Generation", "Glorious Entrance", "Glory Generation (second)", "Lead the Crusade",
                      "Armour and Evasion", "Honourbound", "Armour and Evasion (second)", "Oathsworn"],
            "standard": STANDARDS[0], "crusade": 1}


def points(alloc: dict) -> int:
    return len(alloc.get("nodes") or [])


def legal(alloc: dict) -> bool:
    """Every node reachable from the start through allocated nodes, within the points."""
    have = set(alloc.get("nodes") or [])
    if points(alloc) > POINTS or len(have) != points(alloc) or not have <= set(NODES):
        return False
    reached, grew = set(), True
    while grew:
        grew = False
        for name in have - reached:
            parents = NODES[name][0]
            if not parents or any(p in reached for p in parents):
                reached.add(name)
                grew = True
    return reached == have


def lines_of(alloc: dict) -> list[tuple[str, str, bool]]:
    """(node, line, parsed by PoB) for every allocated line."""
    have = alloc.get("nodes") or []
    out = [(name, text, parsed) for name in NODES if name in have for text, parsed in NODES[name][1]]
    if "Bannerlord" in have:
        out.append(("Bannerlord", f"Grants Skill: {alloc.get('standard') or STANDARDS[0]}", False))
    if "Lead the Crusade" in have:
        out += [("Lead the Crusade", text, parsed) for text, parsed in CRUSADE[alloc.get("crusade") or 1]]
    return out


def is_knight(build: Any) -> bool:
    return getattr(build, "virtual_ascendancy", None) == ASCENDANCY


def allocation(build: Any) -> dict:
    alloc = getattr(build, "knight_alloc", None)
    if not alloc:
        alloc = build.knight_alloc = default_allocation()
    return alloc


# The model ------------------------------------------------------------------------------------------------------

def _tags(build: Any, name: str) -> set[str]:
    gem = (getattr(getattr(build, "ctx", None), "gems", None) or {}).get(name) or {}
    tags = gem.get("tags") or []
    return {t.lower() for t in (tags if isinstance(tags, list) else tags.keys())}


def chariot_rate(hits: float, glory_flat: float, glory_inc: float, use_time: float,
                 power: float) -> tuple[float, float]:
    """(Chariot uses a second, Glory a second): 100% of the boss's Monster Power a hit, 50% less from a Unique, scaled
    by 'increased Glory generation'; plus the build's flat Glory lines (a second, for each Glory skill); 100 Glory a
    use. Its time is taken from the fight: uses = glory / (100 + glory x use_time)."""
    glory = max(0.0, hits) * CHARIOT_POWER_SHARE * power * max(0.0, 1 + glory_inc / 100) + max(0.0, glory_flat)
    if glory <= 0:
        return 0.0, 0.0
    return glory / (CHARIOT_GLORY + glory * max(0.0, use_time)), glory


def chariot_hit(build: Any) -> tuple[float, str]:
    """(AUDIT69 A67-61) (one charge's hit, how): master_at_arms.granted_weapon_hit at 558% (Weapon 1's own damage, the
    build's global modifiers, none of the main skill's supports)."""
    from builder.preview.master_at_arms import granted_weapon_hit

    hit, how = granted_weapon_hit(build, "LiberatorsChariot", "Liberator's Chariot", CHARIOT_PCT, ["Melee", "Physical"])
    return hit, (f"{hit:,.0f} a charge: {how}" if hit > 0 else how)


def build_texts(build: Any, alloc: dict) -> list[str]:
    """Every line of the build (sourceLines: its Glory and Valour lines), or the allocation's unparsed lines without a
    bridge."""
    texts = [text for _n, text, parsed in lines_of(alloc) if not parsed]
    try:
        texts = [entry["text"] for entry in build.call("sourceLines")["lines"]]
    except Exception:
        pass
    return texts


def chariot_spend(build: Any, main_name: str | None, stats: dict, texts: list[str] | None = None) -> dict:
    """(AUDIT69 A67-74: ONE reading of the Chariot's charges, called by knight_model and by glory_consumed, so the Valour
    defence reads this pass's Glory spend, not the last pass's) {uses: charges a second, per_s: Glory a second, use_time,
    hits: Attack hits a second, glory: the build's Glory lines}; all 0 without Glorious Entrance or a main skill."""
    from builder.search import models

    out = {"uses": 0.0, "per_s": 0.0, "use_time": 0.0, "hits": 0.0, "glory": None}
    if not main_name or not is_knight(build) or "Glorious Entrance" not in (allocation(build).get("nodes") or []):
        return out
    texts = build_texts(build, allocation(build)) if texts is None else texts
    glory = models.glory_lines(texts)
    chance = min(models.number(stats.get("HitChance")) or 100.0, 100.0) / 100
    uses = models.number(models.at_main_share(stats).get("Speed"))
    hits = uses * chance if "attack" in _tags(build, main_name) else 0.0
    use_time = (1 / uses if uses > 0 else 1.0) + CHARIOT_ADDED_TIME
    charges, per_s = chariot_rate(hits, glory["flat"], glory["inc"], use_time, models.UNIQUE_MONSTER_POWER)
    return {"uses": charges, "per_s": per_s, "use_time": use_time, "hits": hits, "glory": glory}


def glory_consumed(build: Any, main_name: str | None = None, stats: dict | None = None) -> float:
    """(AUDIT69 A67-68 (a), A67-74) Glory a second the build's Knight consumes (the Chariot's), read NOW from the build
    (chariot_spend; `stats` read from the bridge when not given): the one number both the Waves / Oathsworn rows and
    valour.py's defence (assumptions' Valour block) feed to valour.honourbound_cycle. Other Glory skills' spending isn't
    added (an UNDERCOUNT of Valour, said in the row)."""
    if not is_knight(build):
        return 0.0
    if main_name is None:
        try:
            main_name = (build.call("summary") or {}).get("mainSkill")
        except Exception:
            return 0.0
    if stats is None:
        try:
            stats = build.call("stats", fields=["Speed", "HitChance"]) or {}
        except Exception:
            return 0.0
    return chariot_spend(build, main_name, stats)["uses"] * CHARIOT_GLORY


def knight_model(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict], float]:
    """(mods, notes, added DPS) of the build's Knight allocation (none for any other build)."""
    from builder.search import conditions, models, valour

    if main is None or not is_knight(build):
        return [], [], 0.0
    alloc = allocation(build)
    have = set(alloc.get("nodes") or [])
    mods: list[dict] = []
    notes: list[dict] = []
    added = 0.0
    for _node, text, parsed in lines_of(alloc):
        if parsed:
            mods.append(models.line(text, 1.0, tag="Knight"))
    hit = models.number(stats.get("AverageHit") or stats.get("MainHand.AverageHit"))
    own =models.number(stats.get("LedgerBaseMultiplier")) * 100
    uses = models.number(models.at_main_share(stats).get("Speed"))
    tags = _tags(build, main.name)
    attack = "attack" in tags
    try:
        presence = conditions.boss_in_presence(build, None)
    except Exception as error:  # (said in the row, not silent)
        presence = {"_boss_in_presence": True, "_boss_presence_how": f"not read ({type(error).__name__}): taken inside"}
    inside = bool(presence.get("_boss_in_presence"))
    where = presence.get("_boss_presence_how", "")
    texts = build_texts(build, alloc)  # (every Glory line of the build)
    spend = chariot_spend(build, main.name, stats, texts)
    notes.append({"label": f"{ASCENDANCY}{ASTERISK}", "value": "allocated", "confidence": CONFIDENCE,
                  "basis": (f"{ASCENDANCY} (1.0 preview, GGG's screenshots): {', '.join(n for n in NODES if n in have)}"
                            + (f"; Bannerlord: {alloc.get('standard')}" if "Bannerlord" in have else "")
                            + (f"; Lead the Crusade: option {alloc.get('crusade') or 1}" if "Lead the Crusade" in have else "")
                            + f"; {points(alloc)} of {POINTS} points. A Duelist is scored as a Mercenary (the same start, "
                            f"1.0.0 line 827) with these nodes applied by the tool; RE-CHECK at the 11 Dec data{ASTERISK}")})
    # Lead the Crusade
    if "Lead the Crusade" in have:
        option = alloc.get("crusade") or 1
        if option == 1:
            if inside:
                mods.append(models.raw_mod("Damage", "MORE", CRUSADE_MORE, tag="Knight"))
            notes.append({"label": f"Lead the Crusade: 15% more Damage{ASTERISK}",
                          "value": "x1.15" if inside else 0, "confidence": "MEDIUM-HIGH",
                          "basis": (f"'{SINGLE_MORE}': the boss is the single Unique (the presets' adds are Normal "
                                    f"monsters, bosses.Kills: no Rare beside it); {where}. Its 3 Glory every 2 s goes to "
                                    f"the build's Glory skills (the Glory model reads it){ASTERISK}")})
        else:
            if inside:
                mods.append(models.raw_mod("DamageTaken", "MORE", -CRUSADE_MORE, tag="Knight"))
            notes.append({"label": f"Lead the Crusade: 15% more Damage while Surrounded{ASTERISK}",
                          "value": "PoB's Surrounded condition", "confidence": "MEDIUM",
                          "basis": (f"PoB applies the line under its Surrounded condition (a lone boss doesn't Surround "
                                    f"you; a line that makes you count as Surrounded turns it on); its "
                                    f"15% less Damage taken with the single Unique in your Presence: "
                                    f"{'applied' if inside else 'not'} ({where}){ASTERISK}")})
    # Liberator's Chariot
    chariot_uses = 0.0
    if "Glorious Entrance" in have:
        label = f"Liberator's Chariot{ASTERISK}"
        hits, use_time, glory = spend["hits"], spend["use_time"], spend["glory"]
        chariot_uses, per_s = spend["uses"], spend["per_s"]
        if chariot_uses > 0:
            mods.append({**models.raw_mod("DPS", "MORE", -100 * chariot_uses * use_time, main.name),
                         models.PLAYER_TIME_KEY: "Liberator's Chariot's charges"})
        charge_hit, charge_how = chariot_hit(build)
        dps = chariot_uses * charge_hit
        # (R10 NEWD4) the crash Explosion: one a charge (the charge ends at the boss), the weapon's own hit at 240% L1
        from builder.preview.master_at_arms import granted_weapon_hit

        boom_pct = EXPLOSION_L1 * KNIGHT_GROWTH
        boom, _ = granted_weapon_hit(build, "LiberatorsChariotExplosion", "Liberator's Chariot", boom_pct,
                                     ["Melee", "Area", "Physical"]) if chariot_uses > 0 else (0.0, "")
        boom_dps = chariot_uses * boom
        dps += boom_dps
        upper = chariot_uses * hit * CHARIOT_PCT / own if attack and own > 0 else 0.0
        inc_said = f" x {1 + glory['inc'] / 100:.2f} (increased Glory generation)" if glory["inc"] else ""
        added += dps
        notes.append({"label": label, "value": f"{dps:,.0f} DPS", "confidence": "LOW",
                      "basis": (f"100 Glory a charge: {per_s:.2f} Glory a second ({hits:.2f} Attack hits a second on the "
                                f"boss x 100% of its {models.UNIQUE_MONSTER_POWER:g} Power x 50% less from a Unique"
                                f"{inc_said}"
                                f" + {glory['flat']:.2f} a second from the build's Glory lines), {chariot_uses:.3f} "
                                f"charges a second, each one hit: {charge_how}; and "
                                f"{use_time:.2f} s of the fight (one attack time + 0.10 s, LOW: the charge's length "
                                f"isn't published). The crash Explosion, one a charge at {boom_pct:g}% (240% on the "
                                f"level-1 card, GGG tree 73854d1, x{KNIGHT_GROWTH:.2f} as the Charge grows: LOW): "
                                f"{boom:,.0f} a hit, {boom_dps:,.0f} DPS of the total (rows {growth_rows(boom_dps)}). "
                                f"Not counted: the Banner Aura placed when the charge ends (Stun only); its 400% more "
                                f"Stun buildup. Upper row: "
                                f"{main.name}'s hit scaled by {CHARIOT_PCT:g}% / its {own:.0f}% (its supports carried "
                                f"over, A67-61): {upper:,.0f} DPS{ASTERISK}"),
                      "play": f"Charge the boss with Liberator's Chariot each time Glory is full{ASTERISK}"})
    # Honourbound, Oathsworn (valour.honourbound_cycle: the one reading, A67-68 (a))
    consumed = chariot_uses * CHARIOT_GLORY  # (= glory_consumed(build, main.name, stats): one reading, A67-74)
    if "Honourbound" in have:
        strikes = uses if "strike" in tags else 0.0
        gain, most, fill, held = valour.honourbound_cycle(texts, strikes, consumed, inside)
        waves = strikes if math.isfinite(held) else 0.0
        cycle = fill + held
        how = ("no Valour source (the boss outside your Presence, no Glory consumed): never" if gain <= 0 else
               f"{gain:.2f} Valour a second fills {most:g} in {fill:.1f} s; " + (
                   f"then {most / VALOUR_PER_STRIKE:g} Strikes at {strikes:.2f}/s spend it in {held:.1f} s"
                   if math.isfinite(held) else "no Strike spends it: Honourbound the rest of the fight"))
        # (R10 NEWD4: the damage from GGG's tree export, 80% at L1, was a GAP) a Wave a Strike while Honourbound, at
        # most one every 0.25 s (its cooldown), the weapon's own hit (the Chariot's route)
        from builder.preview.master_at_arms import granted_weapon_hit

        share = held / cycle if math.isfinite(cycle) and cycle > 0 else 0.0
        wave_rate = min(waves, 1 / WAVE_COOLDOWN) * share
        wave_pct = WAVE_L1 * KNIGHT_GROWTH
        wave, wave_how = granted_weapon_hit(build, "WaveOfJustice", "Honourbound Blade", wave_pct,
                                            ["Melee", "Area", "Physical"]) if wave_rate > 0 else (0.0, "")
        wave_dps = wave_rate * wave
        added += wave_dps
        notes.append({"label": f"Honourbound's Waves of Justice{ASTERISK}", "value": f"{wave_dps:,.0f} DPS",
                      "confidence": "LOW",
                      "basis": (f"{how}; Glory consumed: the Chariot's only (other Glory skills' not added: an "
                                f"UNDERCOUNT of Valour) (maximum Valour {most:g}: poe2db's Valour keyword, "
                                f"provisional; the player's own maximum UNVERIFIED); Waves of Justice "
                                f"{wave_rate:.2f} a second on average (one every 0.25 s at most), each {wave:,.0f} at "
                                f"{wave_pct:g}% ({wave_how or 'none'}): 80% on the level-1 card (GGG's 1.0.0 preview tree "
                                f"73854d1, node 39210) x{KNIGHT_GROWTH:.2f} as the Chariot grows (LOW, RE-CHECK at the "
                                f"11 Dec gem data); rows {growth_rows(wave_dps)}; the 5 m wave taken to reach the boss; "
                                f"{where}{ASTERISK}"),
                      "play": f"Once Honourbound, keep Striking: each Strike spends 5 Valour on a Wave of "
                              f"Justice{ASTERISK}"})
        if "Oathsworn" in have:
            # (RESEARCH104 R104-8, MEDIUM / LOW-MEDIUM) The Hammer of Faith's words, so its pool and weights
            # (conditions.SHRINE_WEIGHTS, R26-39 / R37-10); one roll a becoming Honourbound, 20 s
            from builder.search import conditions as shrine_conditions

            if not math.isfinite(fill):
                roll, said = 0.0, "never Honourbound: 0"
            elif not math.isfinite(held):
                roll, said = 0.0, "Honourbound once, early, the rest of the fight: one buff, ~0 of a long fight"
            else:
                roll = min(1.0, SHRINE_SECONDS / cycle)
                said = f"a 20 s buff every {cycle:.1f} s cycle: {roll:.0%} of the fight holds one"
            weights = shrine_conditions.SHRINE_WEIGHTS
            pick = {k: v / sum(weights.values()) for k, v in weights.items()}
            accel, diamond = roll * pick.get("Acceleration", 0.0), roll * pick.get("Diamond", 0.0)
            if accel > 0:
                mods += [models.raw_mod(n, "INC", round(accel * shrine_conditions.SHRINE_SKILL_SPEED, 2), tag="Knight")
                         for n in ("Speed", "WarcrySpeed", "TotemPlacementSpeed")]
            crit = min(100.0, max(0.0, models.number(stats.get("CritChance")))) / 100
            multi = models.number(stats.get("CritMultiplier"))
            multi = multi / 100 if multi > 10 else multi
            factor = (multi / (1 + crit * (multi - 1)) - 1) if multi > 1 else 0.0
            if diamond > 0 and factor > 0:
                mods.append(models.raw_mod("DPS", "MORE", round(100 * diamond * factor, 3), main.name, tag="Knight"))
            notes.append({"label": f"Oathsworn's Shrine buff{ASTERISK}", "value": f"{roll:.0%} uptime",
                          "confidence": "LOW-MEDIUM",
                          "basis": (f"a random non-damaging Shrine buff when you become Honourbound: {said}. The pool and "
                                    f"weights read as The Hammer of Faith's (the same words, R104-8): Acceleration "
                                    f"{accel:.1%} of the fight ({shrine_conditions.SHRINE_SKILL_SPEED:g}% increased Skill "
                                    f"Speed), Diamond {diamond:.1%} (always Critical Hits: the main's hits x"
                                    f"{1 + factor:.2f} then, from {crit:.0%} at x{multi:.2f}); the rest are defence / loot "
                                    f"(rows only); RE-CHECK at 1.0{ASTERISK}")})
    # Bannerlord's Standard, Esteemed Mentor, Righteous Bastion: rows (GAPs)
    if "Bannerlord" in have:
        standard = alloc.get("standard") or STANDARDS[0]
        made, every, what = STANDARD_RATES[standard]
        rate = (f"{made} {what} a placed Banner and one every {every:g} s (Cooldown Recovery applies)" if made else
                "the socketed Curse through Banner Auras, 20% less Magnitudes (not modelled: a build casting its own "
                "Curse keeps it)")
        notes.append({"label": f"Bannerlord: {standard}{ASTERISK}", "value": 0, "confidence": "LOW",
                      "basis": (f"{rate}; Banners placed by the build's Banner skills"
                                f"{' and each Chariot charge' if 'Glorious Entrance' in have else ''}. Their damage and "
                                f"buffs are on no source (GAP, an UNDERCOUNT): 0 until the 11 Dec data. Vaal Standard's "
                                f"Corrupted Blood is poe2db-only (not on GGG's card): not modelled{ASTERISK}")})
    if "Esteemed Mentor" in have:
        notes.append({"label": f"Summon Squire{ASTERISK}", "value": 0, "confidence": "LOW",
                      "basis": ("a Reviving Companion with the gear and melee skills you give it (90 to all Attributes, "
                                "80% less Damage taken, 20% more Damage per different skill used in 8 s): its gear and "
                                "skills are a second build the search doesn't make, so its DPS isn't counted (an "
                                f"UNDERCOUNT){ASTERISK}")})
    if "Righteous Bastion" in have:
        notes.append({"label": f"Righteous Bastion{ASTERISK}", "value": 0, "confidence": "LOW",
                      "basis": (f"Guard for 4 s equal to 25% of Damage Blocked: a defence the boss-hit model doesn't "
                                f"read yet (an UNDERCOUNT in defence){ASTERISK}")})
    return mods, notes, added


# The choice round (Tree.ascendancy_round) ------------------------------------------------------------------------

def options(alloc: dict) -> list[dict]:
    """Every legal allocation one change away: a node added, removed, or swapped for another (one removed and one
    added: at 8 points that's the only way to move); the Standard; Lead the Crusade's option."""
    have = list(alloc.get("nodes") or [])
    out = []
    for name in NODES:
        if name in have:
            fewer = [n for n in have if n != name]
            out.append({**alloc, "nodes": fewer})
            out += [{**alloc, "nodes": fewer + [other]} for other in NODES if other not in have]
        else:
            out.append({**alloc, "nodes": have + [name]})
    if "Bannerlord" in have:
        out += [{**alloc, "standard": s} for s in STANDARDS if s != alloc.get("standard")]
    if "Lead the Crusade" in have:
        out.append({**alloc, "crusade": 2 if (alloc.get("crusade") or 1) == 1 else 1})
    seen, kept = set(), []
    for o in out:
        key = (frozenset(o["nodes"]), o.get("standard"), o.get("crusade"))
        if legal(o) and key != (frozenset(have), alloc.get("standard"), alloc.get("crusade")) and key not in seen:
            seen.add(key)
            kept.append(o)
    return kept


def choose(tree: Any, passes: int = 3) -> bool:
    """master_at_arms.choose's rule for the Knight: each option scored on the build through resolve, steepest ascent
    from the current allocation, up to `passes` times; once per main skill; ties keep the current one."""
    build = tree.build
    if not is_knight(build):
        return False
    main = (build.call("summary") or {}).get("mainSkill")
    if getattr(build, "knight_chosen_for", None) == main:
        return False
    from builder.search.tree import EPSILON

    start = deepcopy(allocation(build))

    def score(alloc: dict) -> float:
        build.knight_alloc = deepcopy(alloc)
        if tree.resolve is not None:
            tree.resolve()
        build.refresh()
        return build.score

    best, best_score = start, score(start)
    for _ in range(passes):
        scored = [(score(option), option) for option in options(best)]
        top = max(scored, key=lambda pair: pair[0], default=None)
        if top is None or top[0] <= best_score + EPSILON:
            break
        best_score, best = top
    score(best)
    build.knight_chosen_for = main
    return best != start
