"""(PARSE4 row 2) 1.0 item lines PoB can't read: the dagger's Ambushing lines.

Game data 27404403 (checked: every Stats id holding "ambush" with its Mods rows, scratch/parse4/statgrep.py; the stat
descriptions in stat_descriptions.csd; second source: poe2db UNVERIFIED, not read this turn):
- local_ambushing_strikes_inflict_corrupted_blood_%_damage_dealt (DaggerImplicitCorruptedBloodFromStealth1, 21-37):
  "Ambushing Hits with this Weapon inflict Corrupted Blood on Hit equal to N% of Damage dealt" (100: "... are
  Corrupting"); ambushing_strikes_inflict_corrupted_blood_%_damage_dealt (ConquerorsDaggerAmbushingCorruptedBlood1
  30-50, AssassinCoinWeaponMasteryMalice2 15-25): "Ambushing Hits inflict Corrupted Blood equal to N% of Damage"
  (100: "Ambushing Hits are Corrupting"; KeywordPopups Corrupting: "inflict Corrupted Blood equal to 100% of the Damage
  dealt").
- local_break_X_armour_with_ambushing_skills (DaggerImplicitBreakArmour1 400-500, 2 1500-2000): "Ambushing Hits with
  this weapon Break N Armour".
- local_chance_to_inflict_bleeding_%_with_ambushing_skills / local_damage_lucky_with_ambushing_skills: stealth's
  STEALTH_SIDE_LINES rows (PARSE1 / PARSE3); here only their hand (AUDIT97 A67-327).

Corrupted Blood (KeywordPopups CorruptedBlood, 1.0): a Debuff of an amount, at most half the target's maximum Life;
Life lost to damage removes an equal amount of it and is doubled; Hits that inflict it can't remove it. So N% of an
Ambushing hit's dealt damage comes back as extra Life loss once the build's other damage takes it off: a DPS MORE on the
main skill of N% x the Ambush share x an Ambush's own multiplier / the average one (the Shades' repeats not counted as
Hits with your weapon: the lower reading, UNVERIFIED), at most the damage of the hits that don't inflict it. MEDIUM:
the boss's Energy Shield (Life loss only) and its Life recovery (only excess recovery removes it) not counted; the DPS
MORE also raises PoB's hit rate for stacking ailments (a small OVERCOUNT on a stacking-Poison main, named).
"""
from __future__ import annotations

import re

from builder.search.models import added_input

WEAPON_SLOTS = ("Weapon 1", "Weapon 2")
HAND_OF = {"Weapon 1": "MainHandHitChance", "Weapon 2": "OffHandHitChance"}
HAND_FIELDS = ["MainHandHitChance", "OffHandHitChance", "DualWieldDoubleHits"]
WEAPON_LOCAL = re.compile(r"\bwith this weapon\b", re.I)
AMBUSH_CB = re.compile(r"^Ambushing Hits(?P<local> with this Weapon)? (?:inflict Corrupted Blood(?: on\s+Hit)? equal to "
                       r"(?P<n>\d+(?:\.\d+)?)% of Damage(?: dealt)?|are Corrupting)$", re.I)
AMBUSH_BREAK = re.compile(r"^Ambushing Hits with this weapon Break ([\d,]+) Armour$", re.I)
CB_TAG = "AmbushCorruptedBlood"
# (PARSE5) the dagger base implicit is written over TWO item lines (1.0 PoB data Bases/dagger.lua 86 / 193 and
# stat_descriptions: "... inflict Corrupted Blood on\nHit equal to (21-37)% of Damage dealt"), so a real dagger's
# lines reach us split: joined back before matching (POE2T29717-29718's probes used the one-line form only)
SPLIT_HEAD = re.compile(r"Corrupted Blood on$", re.I)
SPLIT_TAIL = re.compile(r"^Hit equal to ", re.I)


def joined_entries(entries: list[dict]) -> list[dict]:
    """sourceLines entries with a split "... Corrupted Blood on" / "Hit equal to ..." pair (same source) joined."""
    out: list[dict] = []
    for e in entries or []:
        text = str(e.get("text") or "").strip()
        if (out and SPLIT_TAIL.match(text) and SPLIT_HEAD.search(str(out[-1].get("text") or "").strip())
                and out[-1].get("source") == e.get("source")):
            out[-1] = {**out[-1], "text": f"{str(out[-1]['text']).strip()} {text}"}
            continue
        out.append(e)
    return out


def joined_texts(texts: list[str]) -> list[str]:
    """`texts` with a split "... Corrupted Blood on" / "Hit equal to ..." pair joined."""
    return [e["text"] for e in joined_entries([{"text": t, "source": None} for t in texts or []])]


def has_cb(texts: list[str]) -> bool:
    return any(AMBUSH_CB.match(t.strip()) for t in joined_texts(texts))


def hand_weights(entries: list[dict], read: dict) -> dict[str, float]:
    """{text: its weight} for "with this weapon" lines on a weapon: 1 where the main skill hits only with that hand or
    with both at once (DualWieldDoubleHits), 0.5 where two hands alternate, 0 where the main skill doesn't hit with it
    (PoB's MainHand / OffHand HitChance: none read for that hand). Lines not on a weapon slot aren't listed. A split
    Corrupted Blood line is listed joined (joined_entries)."""
    used = [s for s in WEAPON_SLOTS if read.get(HAND_OF[s]) is not None]
    both = read.get("DualWieldDoubleHits") is True
    out: dict[str, float] = {}
    for e in joined_entries(entries):
        text, source = str(e.get("text") or "").strip(), str(e.get("source") or "")
        if not WEAPON_LOCAL.search(text) or not source.startswith("item:"):
            continue
        slot = source[5:]
        if slot not in WEAPON_SLOTS:
            continue
        w = 0.0 if slot not in used else (1.0 if len(used) < 2 or both else 0.5)
        out[text] = max(out.get(text, 0.0), w)
    return out


def ambush_cb_model(texts: list[str], weights: dict[str, float], share: float, each: float, more: float,
                    name: str, hit_dps: float = 0.0, main_share: float = 1.0) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for the Corrupted Blood lines: `share` the main skill's uses that Ambush, `each` an Ambush's own
    multiplier without Shades (stealth.ambush_more), `more` the average more PoB holds for the Ambushes (so PoB's hit
    DPS = base x (1 + more)); `hit_dps` PoB's TotalDPS of the main skill, `main_share` its share of the fight. Given as
    an added damage source (models.added_input: the bridge's LedgerAddedDPS, TotalDPS x the factor in every what-if),
    not a PoB DPS MORE, which would also raise the stacking ailments' hit rate (POE2T29715: Viper Strike's Poison)."""
    total, parts = 0.0, []
    for t in joined_texts(texts):
        m = AMBUSH_CB.match(t.strip())
        if not m:
            continue
        c = (float(m.group("n")) if m.group("n") else 100.0) / 100
        w = weights.get(t.strip(), 0.0) if m.group("local") else 1.0
        total += c * w
        parts.append(f"{c:.0%}" + (f" (this weapon, x{w:g} its hand)" if m.group("local") else ""))
    if not parts:
        return [], []
    label = "Ambushing Hits inflict Corrupted Blood*"
    if total <= 0 or share <= 0 or each <= 0:
        why = ("no Ambush from this build's Stealth sources" if share <= 0 else
               f"{name} doesn't hit with that weapon (PoB reads no hit chance for its hand)")
        return [], [{"label": label, "value": "+0", "confidence": "MEDIUM", "basis": f"{', '.join(parts)}: {why}: 0",
                     "play": "Ambush with an Attack that hits with this weapon"}]
    ambush_part = share * each / (1 + more) if more > -1 else 0.0  # (the Ambushing hits' part of PoB's hit DPS)
    extra = min(total * ambush_part, max(0.0, 1 - ambush_part))  # (taken off by the hits that don't inflict it)
    factor = extra * max(0.0, min(1.0, main_share))
    return [added_input(CB_TAG, hit_dps * factor, field="TotalDPS", factor=factor)], [{
        "label": label, "value": f"+{hit_dps * factor:,.1f} DPS (+{extra:.1%} of {name}'s hit DPS)", "confidence": "MEDIUM",
        "basis": (f"{' + '.join(parts)} of each Ambushing Hit's damage dealt as Corrupted Blood: {share:.0%} of {name}'s "
                  f"uses Ambush at x{each:.2f} (its Shades not counted), {ambush_part:.0%} of its hit damage; the build's "
                  "other damage removes it, doubling that Life loss (KeywordPopups CorruptedBlood, 1.0): "
                  f"+{extra:.1%}" + (f", at {name}'s {main_share:.0%} of the fight" if main_share < 1 else "")
                  + ". Not counted: the boss's Energy Shield; PoB doesn't read the line (0 before)"),
        "play": f"Ambush with {name}: without the line +0, with it +{extra:.1%} while your other hits follow"}]


def ambush_break_share(text: str, side: dict | None) -> tuple[float, str] | None:
    """(the share of the main skill's hits that Break with this line, how) for "Ambushing Hits with this weapon Break N
    Armour", from the stealth model's published side (build.ambush_side: {'share', 'weights'}); None for other lines."""
    if not AMBUSH_BREAK.match(text.strip()):
        return None
    if not side or float(side.get("share") or 0) <= 0:
        return 0.0, "no Ambush from this build's Stealth sources (stealth.ambush_model), 0"
    w = float((side.get("weights") or {}).get(text.strip(), 0.0))
    share = float(side["share"]) * w
    return share, (f"{float(side['share']):.0%} of the main skill's uses Ambush" +
                   (f", x{w:g} for the dagger's hand" if w != 1 else "") if w > 0 else
                   "the main skill doesn't hit with this weapon, 0")


# "Treat Cold Damage as though it was Physical for determining Impale Magnitude" (base_cold_damage_can_impale,
# UniqueColdDamageCanImpale1; stat_descriptions.csd: "Treat [Cold] [Hit|Damage] as though it was [Physical] for
# determining [Impale] [BuffMagnitude|Magnitude]"; checked: Stats ids holding "impale" with "cold" in 27404403: this one
# on Mods; cold_damage_can_impale and ice_crystal_explosion_cold_damage_can_impale carry no Mods row; second source
# UNVERIFIED). PoB has no form for it (ModParser: no "as though it was physical"). An Impale stores 30% of the Impaling
# hit's Physical damage (KeywordPopups Impale; models.IMPALE_STORED): with the line its Cold damage counts too, so the
# main skill's own Impales store (Physical + Cold) hit / crit averages (PoB's after the boss's mitigation, as the
# Physical part is read), and so do the other groups' (their useRates rows carry the Cold averages; 1.0: a hit that
# can Impale can't Extract, so most builds Impale with one skill and Extract with the main). Ice Crystal explosions
# keep their own Cold rule (crystal_impale_sources, appended after).
IMPALE_COLD = re.compile(r"^Treat Cold Damage as though it was Physical for determining Impale Magnitude$", re.I)
IMPALE_COLD_FIELDS = ["ColdHitAverage", "ColdCritAverage", "MainHand.ColdHitAverage", "MainHand.ColdCritAverage"]


def impale_cold_row(row: dict, cold: dict) -> dict:
    """models.impale_model's row with the Cold hit / crit averages added to the Physical ones (main hand too)."""
    out = dict(row)
    for phys, col in (("PhysicalHitAverage", "ColdHitAverage"), ("PhysicalCritAverage", "ColdCritAverage"),
                      ("MainHand.PhysicalHitAverage", "MainHand.ColdHitAverage"),
                      ("MainHand.PhysicalCritAverage", "MainHand.ColdCritAverage")):
        if cold.get(col) is not None:
            out[phys] = float(out.get(phys) or 0.0) + float(cold.get(col) or 0.0)
    return out
