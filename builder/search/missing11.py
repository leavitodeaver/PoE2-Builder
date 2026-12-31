"""(MISSING11) Rows of scratch/manager/MISSING_LIST.md that had no reader. Each section is headed with its row.

Every section says what it reads and what it leaves out. Rates come from the build; no source gives 0 with a note.
"""

from __future__ import annotations

import math
import re
from typing import Any, Iterable

from builder.search import live_stats

# --- U139: Soul Collector's Killstreak on a map (the Assassin; an UNDERCOUNT) ---------------------------------------------------
# "Gain 1 Killstreak per Power of slain enemies" (PassiveSkills AscendancyShadow1Notable2, stat gain_X_killstreak_per_monster_
# power_on_kill 1). KeywordPopups Killstreak (27643583): "Killstreak causes you to become stronger the more monsters you kill within
# an area, unlocking bonuses at the milestones below. Milestone rewards are permanent within each area. If you go 8 seconds without
# killing an enemy, your Killstreak resets to the highest milestone you've achieved." Its milestones are in milestones() below; 60
# (Reaper's Touch) is missing8's. Only Reaper's Touch was counted, on maps, and 0 of the rest.
# READING: a milestone at M counts for the part of the area you kill after it: 1 - M / the area's Power. How much an area holds:
# packs.area_power, from our own packs and a player's count of one map's monsters (LOW; one number for both readers. Before, a guess of
# 1,000, the last milestone's own number, though a tier-15 map with three tablets reads about 1,660).
# With more than 8 s between two kills the streak falls back, so only what one pack gives past the last milestone counts: worked
# out from the build's own clear (reached).
# - 25: 15% more Evasion and Energy Shield. - 100: 5 Life an Opening Blow: a map monster's first Hit is one (it is on full Life), so
#   5 a kill (later Hits above its 65% aren't counted, an UNDERCOUNT). - 150: 30% increased Damage. - 250: 8% increased Skill Speed.
# - 200: enemies in your Presence are Haunted (10% more damage over time from Damaging Ailments), and 350: a kill Intimidates the
#   enemies in your Presence (Conditions, beside the build's other Intimidates; the pack members that live on beside the slain, as
#   missing4.beside_share): both only for a build that fights inside its Presence.
# - 450: 10% increased Movement Speed. - 600: 5% increased Critical Hit chance a second up to 40%, lost on a crit: with your crits
#   random in time at c a second, on average 5% x (e^-c + ... + e^-8c), as missing7's Forced Outcome coin.
# - 800: 50% increased Opening Blow Threshold: given to the Opening Blow reading (Conditions._enemy_full_life) for what uses it.
# - 1000: Culling Strike against Uniques: a map's packs hold none in this reading, so 0 here; the map boss after it has it all.
# Off a map nothing changes: a boss arena entered fresh holds no kills.
# SOURCES (checked: Mods, PassiveSkills and every stat set of 27643583 holding gain_X_killstreak_per_monster_power_on_kill: that
# notable alone; evasion_rating_and_energy_shield_+%_final_from_killstreak sits on no row there, and killstreak_inevitable_criticals_*
# on the coin "of Forced Outcome" alone, which needs no kill: missing7). "Haunted for 4 seconds" is read as held while they are in your
# Presence ("Milestone rewards are permanent within each area"), MEDIUM. Second source: poe2db's Killstreak page (read 25 Dec): the same
# 11 milestones word for word, and one reference, Soul Collector.
KILLSTREAK_ENTRY = "model-missing11-killstreak"
STREAK_SECONDS = 8.0
OPENING_LIFE, STREAK_DEFENCE, STREAK_DAMAGE, STREAK_SPEED, STREAK_MOVE = 5.0, 15.0, 30.0, 8.0, 10.0
STREAK_CRIT, STREAK_CRIT_STEPS, STREAK_OPENING = 5.0, 8, 50.0
HAUNTED_SHADES = "haunted_shades"  # build attribute: the share the Shades' own Haunted counts (Whispers from the Dark; one Haunted)


def milestones() -> dict[str, float]:
    """{what: the Killstreak it comes at}, patch 1.0.1's (it moved Haunted and Intimidate and added 150 and 450) or 1.0.0's."""
    first = {"defence": 25.0, "touch": 60.0, "life": 100.0}
    last = {"speed": 250.0, "crit": 600.0, "opening": 800.0, "cull": 1000.0}
    if live_stats.since_1_0_1():
        return {**first, "damage": 150.0, "haunted": 200.0, "intimidate": 350.0, "move": 450.0, **last}
    return {**first, "haunted": 150.0, "intimidate": 400.0, **last}


def reached(marks: list[float], pack: float, gap: float) -> dict[float, float]:
    """{milestone: the area's Power killed when it comes}: the milestone itself while no two kills are more than STREAK_SECONDS apart
    (`gap`: the longest wait, s); else each pack (`pack` Power) starts again from the last milestone, and one out of its reach never
    comes."""
    if gap <= STREAK_SECONDS:
        return {m: m for m in marks}
    out, last, used = {}, 0.0, 0.0
    while got := [m for m in marks if last < m <= last + pack]:
        out.update({m: used + m - last for m in got})
        last, used = max(got), used + pack
    return out


def streak_shares(build: Any) -> tuple[dict[str, float], str, dict] | None:
    """({what: the share of an area it holds for}, how, the clear's numbers) for a mapping build with Soul Collector; None else."""
    from builder.preview import assassin
    from builder.search import missing7, missing8, packs

    if not packs.is_mapping_build(build) or assassin.SOUL_COLLECTOR not in assassin.allocated(build):
        return None
    if KILLSTREAK_ENTRY in missing7.request_bans(build):
        return None
    seen = packs.kill_stats(build)
    size, targets = missing8.number(seen.get("_map_size")), missing8.number(seen.get("_map_targets"))
    if size <= 0 or missing8.number(seen.get(_kills())) <= 0:
        return {}, "the build's clear couldn't be read (no damage yet)", seen
    map_stats = {**(getattr(build, "stats", None) or {}), **(getattr(build, "boss_stats", None) or {})}
    shares, whole = packs.mix(map_stats)[0], packs.area_power(map_stats)
    pack = size * sum(share * packs.MONSTER_POWER[r] for r, share in shares.items())
    fight = missing8.number(seen.get("_map_fight"))
    gap = missing8.number(seen.get("_map_travel")) + fight / max(size / targets if targets > 0 else size, 1.0)
    at = milestones()
    when = reached(sorted(at.values()), pack, gap)
    # (AUDIT112, A67-654: the count says nothing about rarity; that is our packs' mix)
    common = min(packs.MONSTER_POWER, key=packs.MONSTER_POWER.get)
    apiece = sum(share * packs.MONSTER_POWER[r] for r, share in shares.items())
    fewer = whole * (apiece + packs.MONSTER_POWER[common]) / (2 * apiece) if apiece > 0 else whole
    how = (f"an area's {whole:,.0f} Power of monsters (LOW: from one player's count of a map's monsters, at our packs' mix of "
           + ", ".join(f"{share:.0%} {r.title()}" for r, share in shares.items() if share > 0)
           + f"; with half as many of the stronger kinds it would be {fewer:,.0f}), packs of {pack:.0f} Power, "
           + (f"at most {gap:.1f} s between kills" if gap <= STREAK_SECONDS else
              f"{gap:.1f} s between kills: past 8 s the streak falls back to its last milestone, so {len(when)} of {len(at)} come"))
    return {what: max(0.0, 1.0 - when.get(m, math.inf) / whole) for what, m in at.items()}, how, seen


def _kills() -> str:
    from builder.search import bosses

    return bosses.KILLS_STAT


def in_presence(build: Any) -> tuple[bool, str]:
    """(whether you fight inside your own Presence, how)."""
    from builder.search import assumptions, conditions, r10_models10

    reach, _ = r10_models10.presence_reach(build, {})
    metres = assumptions.fissure_distance(build) or conditions.MELEE_DISTANCE
    return metres <= reach, f"you fight {metres:g} m away, your Presence reaches {reach:g} m"


def streak_intimidate(build: Any) -> tuple[float, str] | None:
    """(share of your damage on Intimidated monsters, how) from the 350 milestone; None without it."""
    from builder.search import missing4

    got = streak_shares(build)
    if not got or got[0].get("intimidate", 0.0) <= 0:
        return None
    beside = missing4.beside_share(got[2])
    near, how = in_presence(build)
    if beside is None or beside[0] <= 0 or not near:
        return None
    return got[0]["intimidate"] * beside[0], (f"Soul Collector's Killstreak: a kill Intimidates those in your Presence, "
                                              f"{got[0]['intimidate']:.0%} of the area ({how}; {beside[1]})")


def streak_threshold(build: Any) -> list[str]:
    """The 800 milestone as an Opening Blow Threshold line at its share of the area ([] without it)."""
    got = streak_shares(build)
    share = got[0].get("opening", 0.0) if got else 0.0
    return [f"{STREAK_OPENING * share:.4g}% increased Opening Blow Threshold"] if share > 0 else []


def killstreak_on_maps(build: Any, main: Any, stats: dict) -> tuple[list[dict], list[dict]] | None:
    """(mods, notes) of Soul Collector's milestones for a mapping build (the note above); None for any other."""
    from builder.search import mechr1, missing8, models

    got = streak_shares(build)
    if got is None:
        return None
    share, how, seen = got
    note = {"label": "Soul Collector's Killstreak on a map (Assassin)*", "entry": KILLSTREAK_ENTRY, "confidence": "LOW",
            "play": "Keep killing: 8 s without a kill sets the Killstreak back to its last milestone. A new area starts again from 0, and "
                    "a map boss after a full clear meets every milestone"}
    if not share:
        return [], [{**note, "value": 0, "basis": how}]
    raw = lambda name, kind, value, **more: models.raw_mod(name, kind, value, tag=KILLSTREAK_ENTRY, **more)
    mods, said = [], []

    def add(what: str, text: str, *made: dict) -> None:
        if share.get(what, 0.0) > 0:
            mods.extend(made)
            said.append(f"{text} ({share[what]:.0%} of the area)")

    defence = STREAK_DEFENCE * share["defence"]
    add("defence", f"{STREAK_DEFENCE:g}% more Evasion and Energy Shield", raw("Evasion", "MORE", defence),
        raw("EnergyShield", "MORE", defence))
    life = OPENING_LIFE * missing8.number(seen.get(_kills())) * share["life"]
    add("life", f"{OPENING_LIFE:g} Life an Opening Blow, one a kill: {life:.0f} Life/s", raw("LifeRecovery", "BASE", life))
    if "damage" in share:
        add("damage", f"{STREAK_DAMAGE:g}% increased Damage", raw("Damage", "INC", STREAK_DAMAGE * share["damage"]))
    near, near_how = in_presence(build)
    shades = min(max(missing8.number(getattr(build, HAUNTED_SHADES, 0.0)), 0.0), 1.0)
    shades = min(shades + min(max(missing8.number(getattr(build, "haunted_blinds", 0.0)), 0.0), 1.0), 1.0)  # (U481: and your Blinds')
    if near:
        add("haunted", "monsters in your Presence Haunted, 10% more damage over time from your Damaging Ailments",
            *(raw("AilmentMagnitude", "MORE", mechr1.HAUNTED_MORE * share["haunted"] * (1 - shades), keywords=[k])
              for k in mechr1.DAMAGING_AILMENT_KEYWORDS))
    add("speed", f"{STREAK_SPEED:g}% increased Skill Speed",
        models.line("1% increased Skill Speed", STREAK_SPEED * share["speed"], tag=KILLSTREAK_ENTRY))
    if "move" in share:
        add("move", f"{STREAK_MOVE:g}% increased Movement Speed", raw("MovementSpeed", "INC", STREAK_MOVE * share["move"]))
    crits = max(models.crits_per_second(models.at_main_share(stats)), 0.0)
    crit = STREAK_CRIT * sum(math.exp(-crits * k) for k in range(1, STREAK_CRIT_STEPS + 1))
    add("crit", f"{crit:.1f}% increased Critical Hit chance on average (+{STREAK_CRIT:g}% a second, lost at each of your {crits:.2f} "
                "crits a second)", raw("CritChance", "INC", crit * share["crit"]))
    held = streak_intimidate(build)
    more = [f"Intimidate on kill for {held[0]:.0%} of your damage, in the Intimidated row"] if held else []
    if share.get("opening", 0.0) > 0:
        more.append("50% increased Opening Blow Threshold, for what uses Opening Blows")
    return mods, [{**note, "value": f"{sum(x > 0 for x in share.values())} of {len(share)} milestones", "basis": (
        f"{how}. Each milestone counts for what you kill after it: {'; '.join([*said, *more])}. {near_how}"
        + ("" if near else ": no Haunted and no Intimidate from it")
        + ". Culling Strike against Uniques (1,000): for the map boss, not its packs, so 0 here. Without it: 0 of all this")}]


# --- U173: a chance to Fork, and one more Projectile when Forking, on a map (UNDERCOUNTS) -------------------------------------------
# The clear score gives a projectile that Forks one more monster (objective.FORK_VALUE) from PoB's ForkCountMax, which is 0 or 1 for
# whole Forks only. PoB parses none of these, and our ledger called them "no effect" because a lone boss is never hit by a Fork (kept
# so): "Projectiles have N% chance to Fork" (hand wraps, a Stag Idol), "... if you've dealt a Melee Hit in the past eight seconds"
# (Adaptable Assault, hand wraps, Atziri's Contempt), "Projectiles have N% chance for an additional Projectile when Forking" (tree,
# jewels, quivers, Runeforged Shortbow, Quill Rain, Grip of Kulemak, a Stag Idol; Boneshedder per Tribute) and "Projectiles from Spells
# Fork" / "... Chain +N times" (a Loreweave roll). (checked: every Stats id of 27643583 holding "fork" and what carries it in Mods,
# PassiveSkills and the stat sets; the other Fork stats there are whole Forks, which PoB reads or missing6 counts (Freezefork,
# Gambleshot, Fork itself), a ring slot's, and lines for what a forked projectile does. Second source: the lines' own texts in the 1.0
# tree, base and unique data the tool offers.)
# COUNTED: KeywordPopups Fork: a projectile splits in two the first time it hits an enemy it doesn't Split from or Pierce, so a chance
# adds nothing where the projectile Forks anyway, and chances add up to 100%. Two forked projectiles are worth FORK_VALUE; one more is
# worth half of that. The Melee Hit: the share the "Melee hit recently" box counts (Conditions, build.melee_hit_share).
# LEFT OUT: Minions' projectiles ("Projectiles have" is yours: MEDIUM), and a projectile that Pierces first (as the clear score's own
# Fork). LOW-MEDIUM: the clear score's worth of a Fork is a guess, the same for a whole one.
FORK_ENTRY = "model-missing11-fork-chance"
MELEE_HIT_SHARE = "melee_hit_share"  # build attribute: (share of the time you have dealt a Melee Hit lately, how), from Conditions
_NUMBER, _PER_TRIBUTE = r"(?P<n>\d+(?:\.\d+)?)", r"(?: per (?P<per>\d+) Tribute)?$"
_PAST_8 = r" if you[' ]?ve dealt a Melee Hit in the past eight seconds$"
FORK_LINES = (
    ("chance", re.compile(rf"^Projectiles have {_NUMBER}% chance to Fork{_PER_TRIBUTE}", re.I)),
    ("melee", re.compile(rf"^Projectiles have {_NUMBER}% chance to Fork{_PAST_8}", re.I)),
    ("melee_all", re.compile(rf"^Projectiles Fork{_PAST_8}", re.I)),
    ("more", re.compile(rf"^Projectiles have {_NUMBER}% chance for an additional Projectile when Forking{_PER_TRIBUTE}", re.I)),
    ("spell_fork", re.compile(r"^Projectiles from Spells Fork$", re.I)),
    ("spell_chain", re.compile(rf"^Projectiles from Spells Chain \+?{_NUMBER} times?$", re.I)),
)


def fork_lines(texts: Iterable[str], tribute: float = 0.0) -> dict[str, float]:
    """{FORK_LINES' kind: its number summed over the build's lines (1 for a line without one)}."""
    out: dict[str, float] = {}
    for raw in texts or ():
        for kind, pattern in FORK_LINES:
            if m := pattern.match(str(raw).strip()):
                found = m.groupdict()
                steps = math.floor(max(tribute, 0.0) / float(found["per"])) if found.get("per") else 1
                out[kind] = out.get(kind, 0.0) + float(found.get("n") or 1) * steps
                break
    return out


def forks(whole: float, chance: float, more: float) -> float:
    """What a projectile's Forks are worth in whole ones: `whole` Forks it has anyway, else `chance` % to Fork; each Fork with `more` %
    for one more projectile, half a Fork's two."""
    return (whole if whole >= 1 else min(max(chance, 0.0) / 100, 1.0)) * (1 + max(more, 0.0) / 100 / 2)


def fork_on_packs(build: Any, main: Any, texts: Iterable[str], forbidden=frozenset()) -> tuple[float, list[dict]]:
    """(chains a projectile to add to build.cond_chains, notes) of the lines above on a map's packs."""
    from builder.search import missing6, objective
    from builder.search.models import number

    texts = list(texts or ())
    if main is None or FORK_ENTRY in forbidden or not missing6.clears(build) or not fork_lines(texts):
        return 0.0, []
    seen = build.call("stats", fields=["ForkCountMax", "ForkCountString", "ChainMaxString", "Tribute", "TotalDPS", "Minion.TotalDPS"])
    note = {"label": f"{main.name}: Forks in a pack*", "entry": FORK_ENTRY}
    if number(seen.get("Minion.TotalDPS")) > number(seen.get("TotalDPS")):
        return 0.0, [{**note, "value": "0", "confidence": "MEDIUM", "basis": "these lines are for your projectiles, not your Minions'"}]
    flight = str(seen.get("ForkCountString") if seen.get("ForkCountString") is not None else "")
    if not flight or flight.lower().startswith("cannot"):
        return 0.0, [{**note, "value": "0", "confidence": "MEDIUM", "basis": f"{main.name} " + (
            "has projectiles that can't Fork" if flight else "fires no projectile")}]
    lines = fork_lines(texts, number(seen.get("Tribute")))
    spell, own = bool(getattr(main, "spell", False)), number(seen.get("ForkCountMax"))
    share, how = getattr(build, MELEE_HIT_SHARE, None) or (0.0, "")
    whole = max(own, 1.0 if spell and lines.get("spell_fork") else 0.0)
    chance, more = lines.get("chance", 0.0), lines.get("more", 0.0)
    melee = lines.get("melee", 0.0) + 100 * lines.get("melee_all", 0.0)
    chains = lines.get("spell_chain", 0.0) if spell and not str(seen.get("ChainMaxString") or "").lower().startswith("cannot") else 0.0
    extra, without = (objective.FORK_VALUE * (forks(whole, chance + melee * part, more) - own) + chains for part in (share, 0.0))
    not_spell = "" if spell else f" ({main.name} isn't a Spell: 0)"
    words = [text for text, on in (
        (f"{chance:g}% chance to Fork", chance),
        (f"{melee:g}% while you have dealt a Melee Hit in the past 8 s, {share:.0%} of the time ({how or 'no Melee Hit of yours'})", melee),
        (f"{more:g}% chance for one more Projectile when Forking", more),
        (f"Projectiles from Spells Fork{not_spell}", lines.get("spell_fork")),
        (f"Projectiles from Spells Chain {lines.get('spell_chain', 0.0):g} more{not_spell}", lines.get("spell_chain"))) if on]
    return extra, [{
        **note, "value": f"+{extra:.2f} monsters a projectile", "confidence": "LOW-MEDIUM",
        "basis": (f"{'; '.join(words)}. A Fork reaches {objective.FORK_VALUE:g} more monster, one more Projectile half of that (the clear "
                  "score's own worth). On a lone boss 0: a forked projectile can't hit it again"),
        "play": (f"Land a Melee Hit at least every 8 s: with it +{extra:.2f} monsters a projectile, without it +{without:.2f}"
                 if extra > without else "")}]


# --- U177: a projectile's later hits in a pack, after a Pierce, a Chain or a Fork (mostly an OVERCOUNT) --------------------------------
# The clear score counts what a projectile hits after its first monster (a Chain 1, a Pierce PIERCE_VALUE, a Fork FORK_VALUE) at the FIRST
# hit's damage, PoB's number. The game changes those later hits (values: 27643583's stat sets; read live from the build):
# - LESS: Chain I / II / III 30 / 50 / 40% after Chaining; Fork 30%; Pierce I 20% once it has Pierced; Pierce III 20% for each target
#   Pierced; Arc's and Shockchain Arrow's own "more damage for each remaining Chain" (quality) runs down with each Chain.
# - MORE: Frostbolt's and High Velocity Rounds' quality after a Pierce; Exsanguinate's 20% for each Chain; Drillneck's "N% increased Damage
#   with Hits" and "N% increased Critical Hit chance for each time they have Pierced".
# None of it touches a lone boss, whose hit is the first one (models.CHAIN_AFTER_STAT_10's note; ledger uniques-drillneck-per-pierce-*, gem-
# projectile-damage-if-pierced). (checked: every Stats id of 27643583 holding pierce, chain or fork beside damage, crit or hit, and what
# carries it in the player's skills and supports; every PoB ModCache line with Pierced, Chained or Forked; the rest there are Returns, which
# models.return_model reads, whole Pierces, and Innocence's Ambition / Sin's Lament, missing6.after_on_packs'. Second source: ledger notes'
# poe2db pages for Drillneck, Frostbolt; the 1.0.0 notes' line 1206 for Chain.)
# Also here: "25% chance for Projectiles to Pierce Enemies within 3m distance of you" (tree, Projectile Pierce), which PoB doesn't parse:
# that share of a Pierce where the build fights within 3 m.
# LOW: an "increased" line is set against the increases of the one damage type the build has most of (more would make it smaller).
LATER_ENTRY = "model-missing11-later-hits"
AFTER_CHAIN, AFTER_FORK = "support_chain_hit_damage_+%_final_after_chaining", "support_fork_forked_projectile_damage_+%_final"
ONCE_PIERCED, EACH_PIERCE = "support_pierce_projectile_damage_+%_final_if_pierced_enemy", "support_pierce_damage_+%_final_per_pierced_target"
OWN_PIERCED, OWN_CHAINED = "active_skill_projectile_damage_+%_final_if_pierced_enemy", "active_skill_damage_+%_final_per_time_chained"
OWN_REMAINING = "active_skill_projectile_damage_+%_final_for_each_remaining_chain"
PIERCED_DAMAGE = re.compile(rf"^Projectiles deal {_NUMBER}% increased Damage with Hits for each time they have Pierced$", re.I)
PIERCED_CRIT = re.compile(rf"^Projectiles have {_NUMBER}% increased Critical Hit chance for each time they have Pierced$", re.I)
NEAR_PIERCE = re.compile(rf"^{_NUMBER}% chance for Projectiles to Pierce (?:Enemies|targets) within 3m distance of you$", re.I)
NEAR_METRES = 3.0
_TYPES = {"Physical": (), "Fire": ("Elemental",), "Cold": ("Elemental",), "Lightning": ("Elemental",), "Chaos": ()}
_SUMS = [f"MainSkillSum:INC:{name}" for name in ("Damage", "ElementalDamage", *(f"{t}Damage" for t in _TYPES), "CritChance")]


def _summed(texts: Iterable[str], pattern: re.Pattern) -> float:
    return sum(float(m.group("n")) for t in texts or () if (m := pattern.match(str(t).strip())))


class Later:
    """What a main skill's hit after k Chains, k Pierces or a Fork deals, against its first hit (1.0)."""

    def __init__(self, own: dict | None = None, support: dict | None = None, damage: float = 0.0, crit: float = 0.0,
                 seen: dict | None = None) -> None:
        from builder.search.models import number

        own, support, seen = own or {}, support or {}, seen or {}
        self.after = {name: number(own.get(name) or support.get(name)) / 100 for name in (
            AFTER_CHAIN, AFTER_FORK, ONCE_PIERCED, EACH_PIERCE, OWN_PIERCED, OWN_CHAINED, OWN_REMAINING)}
        sums = {name: number(seen.get(f"MainSkillSum:INC:{name}")) for name in ("Damage", "ElementalDamage", "CritChance",
                                                                                *(f"{t}Damage" for t in _TYPES))}
        increased = sums["Damage"] + max(sums[f"{t}Damage"] + sum(sums[f"{g}Damage"] for g in groups) for t, groups in _TYPES.items())
        self.damage = damage / max(100 + increased, 1.0)
        self.crit, self.chance = crit / max(100 + sums["CritChance"], 1.0), min(number(seen.get("CritChance")) / 100, 1.0)
        self.bonus = max(number(seen.get("CritMultiplier")) - 1, 0.0)

    def chain(self, k: float, most: float = 0.0) -> float:
        """After `k` Chains of `most`."""
        if k <= 0:
            return 1.0
        left = self.after[OWN_REMAINING]
        return (max(1 + self.after[AFTER_CHAIN], 0.0) * max(1 + self.after[OWN_CHAINED] * k, 0.0)
                * (1 + left * max(most - k, 0.0)) / (1 + left * max(most, 0.0)))

    def pierce(self, k: float) -> float:
        if k <= 0:
            return 1.0
        now = min(self.chance * (1 + self.crit * k), max(self.chance, 1.0))
        return (max(1 + self.after[ONCE_PIERCED], 0.0) * max(1 + self.after[EACH_PIERCE] * k, 0.0) * (1 + self.after[OWN_PIERCED])
                * (1 + self.damage * k) * (1 + now * self.bonus) / (1 + self.chance * self.bonus))

    def fork(self) -> float:
        return max(1 + self.after[AFTER_FORK], 0.0)

    def worth(self, chains: float, pierces: float, forked: float) -> float:
        """What these later hits are worth less than, or more than, as many first hits, in first hits."""
        from builder.search import objective

        whole = int(chains)
        out = sum(self.chain(k, whole) - 1 for k in range(1, whole + 1)) + (chains - whole) * (self.chain(whole + 1, whole + 1) - 1)
        pierces = min(max(pierces, 0.0), float(objective.PACK_SIZE))
        whole = int(pierces)
        out += objective.PIERCE_VALUE * (sum(self.pierce(k) - 1 for k in range(1, whole + 1)) + (pierces - whole) * (self.pierce(whole + 1) - 1))
        return out + objective.FORK_VALUE * max(forked, 0.0) * (self.fork() - 1)


def later_for(build: Any, main: Any, texts: Iterable[str]) -> Later:
    """The main skill's Later, from the build's own supports, quality and lines."""
    from builder.search.models import number

    texts = list(texts or ())
    rows = build.call("activeSkills", levelStats=[main.name], supportStats=[AFTER_CHAIN, AFTER_FORK, ONCE_PIERCED, EACH_PIERCE])["skills"]
    row = next((r for r in rows if r.get("name") == main.name and r.get("group") in (None, main.group) and not r.get("disabled")), None) or {}
    own = {k: v for k, v in (row.get("levelStats") or {}).items() if k in (OWN_PIERCED, OWN_CHAINED, OWN_REMAINING) and number(v)}
    damage, crit = _summed(texts, PIERCED_DAMAGE), _summed(texts, PIERCED_CRIT)
    seen = build.call("stats", fields=[*_SUMS, "CritChance", "CritMultiplier"]) if damage or crit else {}
    return Later(own, row.get("supportStats"), damage, crit, seen)


def later_hits(build: Any, main: Any, texts: Iterable[str], chains: float = 0.0, forbidden=frozenset()) -> tuple[float, list[dict]]:
    """(chains a projectile to add to build.cond_chains: below 0 where the later hits are weaker; notes) on a map's packs. `chains`:
    those the build's other models gave. A main skill of other_targets' has its own."""
    from builder.search import missing6, objective
    from builder.search.models import number

    if main is None or LATER_ENTRY in forbidden or main.name in {*BURSTS, *TENDRILS} or not missing6.clears(build):
        return 0.0, []
    texts = list(texts or ())
    seen = build.call("stats", fields=["ChainMax", "PierceCount", "ForkCountMax", "ForkCountString", "TotalDPS", "Minion.TotalDPS"])
    if number(seen.get("Minion.TotalDPS")) > number(seen.get("TotalDPS")):
        return 0.0, []
    near = min(_summed(texts, NEAR_PIERCE) / 100, 1.0) if seen.get("ForkCountString") is not None else 0.0
    metres = missing6.boss_metres(build, main) if near > 0 else 0.0
    near = near if metres <= NEAR_METRES else 0.0
    counts = (number(seen.get("ChainMax")) + max(chains, 0.0), number(seen.get("PierceCount")) + near, number(seen.get("ForkCountMax")))
    if not any(counts):
        return 0.0, []
    later = later_for(build, main, texts)
    gained = objective.PIERCE_VALUE * near if counts[1] <= objective.PACK_SIZE else 0.0
    extra = later.worth(*counts) + gained
    if abs(extra) < 1e-6:
        return 0.0, []
    words = [f"after a Chain x{later.chain(1, counts[0]):.2f}" if counts[0] else "", f"after a Pierce x{later.pierce(1):.2f}" if counts[1] else "",
             f"after three x{later.pierce(3):.2f}" if counts[1] >= 3 else "", f"after a Fork x{later.fork():.2f}" if counts[2] else "",
             f"{near:.0%} of them Pierce what stands within {NEAR_METRES:g} m" if near else ""]
    return extra, [{
        "label": f"{main.name}: its later hits in a pack*", "value": f"{extra:+.2f} monsters a projectile", "confidence": "LOW-MEDIUM", "entry": LATER_ENTRY,
        "basis": (f"a projectile that Chains {counts[0]:g}, Pierces {counts[1]:g} and Forks {counts[2]:g} times: against its first hit, "
                  + ", ".join(w for w in words if w) + ". The clear score took each as a first hit. A lone boss takes the first hit, as before"),
        "play": ""}]


# --- U175: what one use does to the monsters BESIDE the one it strikes, on a map (an UNDERCOUNT) --------------------------------------
# Three main skills whose data names how many others a use hits, which the clear score couldn't see: it takes ONE stat set's own
# projectiles and chains. Our ledger rightly gives them 0 on a lone boss (gem67-lone-boss-other-targets, gem-stat-mechc93-extra-targets-
# lone-boss, models.LONE_BOSS_SETS), and nothing read them on maps. Data: game 27643583; second source: poe2db (read 25 Dec).
# - Lightning Arrow: "On hitting an enemy or wall, the arrow will fire Chaining Lightning beams at nearby enemies": "at up to (2-4)
#   additional Enemies near the target" (lightning_arrow_maximum_number_of_extra_targets, 4 at gem level 20), "Beam targeting radius is
#   3.2 metres", each "Chains 2 times". The arrow itself "Cannot Chain". "Multiple Lightning Beams are no longer able to chain onto the
#   same target" (0.5.0), so each beam's hit is another monster.
# - Lightning Spear: "When it hits an enemy it bursts, firing secondary lightning bolt Projectiles at multiple other enemies": "Fires 5
#   bolts" (+ yours) "at targets within 5 metre radius", at less damage than the spear (234% against 343% at 20); "each of" the copies a
#   Frenzy Charge splits off "then bursts" (PoB's SplitCount).
# - Exsanguinate: "Fires tendrils at up to 3 Targets" (blood_tendrils_beam_count, + quality), "Chains 2 times".
# COUNTED: a monster struck = 1, and round it the beams or bolts that find a monster (the clear score's pack spread evenly, as Splash
# counts it) and their Chains, never more than the other 7, each at its own part's damage against the strike's (the bridge's setRates).
# Whichever part PoB scores, the answer is the same: it takes the place of that part's own projectiles and chains.
# Each hit after a Chain is worth what Later says (U177: Exsanguinate's "20% more Damage with Hits for each time this Skill has Chained",
# a Chain support's less). LEFT OUT (UNDERCOUNTS): your Area of Effect on the two radii, the beams' own Pierces and Forks.
OTHERS_ENTRY = "model-missing11-other-targets"
BURSTS = {  # main skill: (the part that strikes, the part that goes to the others, the stat with how many a burst, m round the struck one)
    "Lightning Arrow": ("Projectile", "Beam", "lightning_arrow_maximum_number_of_extra_targets", 3.2),
    "Lightning Spear": ("Spear", "Lightning Bolts", "", 5.0)}
TENDRILS = {"Exsanguinate": "blood_tendrils_beam_count"}


def burst_others(count: float, metres: float, chains: float, later: Later | None = None) -> tuple[float, float]:
    """(the other monsters `count` beams or bolts fired round a struck one hit: those within `metres`, then `chains` more each, never
    more than the pack holds; what those hits are worth in first hits)."""
    from builder.search import missing6, objective

    later, chains = later or Later(), max(chains, 0.0)
    direct = min(max(count, 0.0), missing6.splash_others(metres))
    left, hit, worth = objective.PACK_SIZE - 1.0, 0.0, 0.0
    for k in range(math.ceil(chains) + 1):
        now = min(direct * min(chains - k + 1, 1.0), left)
        left, hit, worth = left - now, hit + now, worth + now * later.chain(k, chains)
    return hit, worth


def one_reaches(row: dict) -> float:
    """What one projectile of a stats row hits by the clear score's own worths."""
    from builder.search import objective
    from builder.search.models import number

    return (1 + number(row.get("ChainMax")) + objective.FORK_VALUE * number(row.get("ForkCountMax"))
            + objective.PIERCE_VALUE * min(number(row.get("PierceCount")), objective.PACK_SIZE))


def other_targets(build: Any, main: Any, texts: Iterable[str] = (), chains: float = 0.0, forbidden=frozenset()) -> tuple[float, list[dict]]:
    """(chains a projectile to add to build.cond_chains, below 0 where PoB's part reached more than a use does; notes) of the main
    skill's own hits on the monsters beside its target."""
    from builder.search import missing6, models, objective
    from builder.search.models import number

    if main is None or OTHERS_ENTRY in forbidden or main.name not in {*BURSTS, *TENDRILS} or not missing6.clears(build):
        return 0.0, []
    seen = build.call("stats", fields=[*objective.CLEAR_PARTS, "TotalDPS", "Minion.TotalDPS"])
    if number(seen.get("Minion.TotalDPS")) > number(seen.get("TotalDPS")):
        return 0.0, []
    note = {"label": f"{main.name}: it hits the monsters beside its target*", "entry": OTHERS_ENTRY, "confidence": "MEDIUM"}
    if main.name in TENDRILS:
        count = missing6.own_stat(build, main.name, TENDRILS[main.name])
        if count <= 0:
            return 0.0, []
        each = number(seen.get("ChainMax")) + max(chains, 0.0)
        worth = 1 + each + later_for(build, main, texts).worth(each, 0.0, 0.0)
        return count * worth - (1 + each), [{
            **note, "value": f"{count:g} tendrils a cast",
            "basis": (f"a cast fires {count:g} tendrils, each at a target of its own, and each hits {1 + each:g} with its Chains, worth {worth:.1f} "
                      "first hits (PoB reads one tendril's first). On a lone boss one hits, as before"),
            "play": "Cast it into the middle of a pack: tendrils without a target of their own are lost"}]
    strikes, others, stat, metres = BURSTS[main.name]
    group = next((g for g in build.groups() if g.get("index") == main.group), None) or {}
    rows = {r.get("label"): r for r in build.call("setRates", index=main.group, active=group.get("mainActiveSkill") or 1,
                                                  without=models.clean_rows(models.LONE_BOSS_SETS[main.name][2])).get("sets") or ()}
    hit, beam = rows.get(strikes) or {}, rows.get(others) or {}
    if number(hit.get("TotalDPS")) <= 0 or number(beam.get("TotalDPS")) <= 0:
        return 0.0, []
    ratio = number(beam["TotalDPS"]) / number(hit["TotalDPS"])
    count = missing6.own_stat(build, main.name, stat) if stat else max(number(beam.get("ProjectileCount")), 1.0)
    reached, worth = burst_others(count, metres, number(beam.get("ChainMax")), later_for(build, main, texts))
    if worth <= 0:
        return 0.0, []
    struck = (max(number(hit.get("ProjectileCount")), 1.0) + number(hit.get("SplitCount"))) * one_reaches(hit)
    whole, scored = struck * (1 + worth * ratio), one_reaches(seen)
    room = max(number(seen.get("ProjectileCount")), 1.0) * (
        1 + (objective.PACK_SIZE - 1) * (number(seen.get("AreaOfEffectRadius")) / objective.PACK_RADIUS) ** 2)
    return whole / room - scored, [{
        **note, "value": f"+{worth * ratio:.2f} monsters' worth a hit",
        "basis": (f"each monster its {strikes.lower()} strikes sends {count:g} {others.lower()} at the others within {metres:g} m: "
                  f"{reached:.1f} of them are hit, at {ratio * worth / reached:.0%} of the strike's damage. {struck:g} struck a use: worth {whole:.1f} monsters "
                  f"(PoB's own part counted {room * scored:.1f}). On a lone boss they find no target, as before"),
        "play": "Aim at a monster in the middle of the pack: what it sends out needs others round it"}]


# --- U180: Explosive Concoction's Mini Flasks on a pack (an UNDERCOUNT on maps) --------------------------------------------------------
# "Additional smaller flasks are thrown at nearby Ignited Enemies": "Throw additional Projectiles at up to {0} Ignited Enemies"
# (explosive_concoction_number_of_secondary_projectiles: 4 on ExplosiveConcoctionSecondPlayer, 27643583, + 0.1 a point of quality), each
# with its own explosion, 1.4 m, at 80% of the flask's damage by gem level (models.mini_flask_share). COV73 counts ONE a throw, at the one
# Ignited boss, and the clear score took that one for every monster a throw reached. Now, on a map: a pack takes the throws its Life needs;
# a throw finds Ignited those the throws before it lit (the flask's own Ignite chance: the first finds none), and sends each a Mini Flask,
# up to the count, whose explosion reaches those round it as the clear score counts an area. A pack that dies to one throw gets none.
# LEFT OUT (UNDERCOUNTS): Ignites from your other skills, a pack's lower Ailment Threshold than the boss's.
FLASKS_ENTRY, FLASKS_SEEN = "model-missing11-mini-flasks", "mini_flask_seen"  # (build attribute: what COV73's one adds, a share of the hit)
FLASK_SETS = ("ExplosiveConcoctionPlayer", "ExplosiveConcoctionSecondPlayer")
FLASK_COUNT = "explosive_concoction_number_of_secondary_projectiles"


def lit_before(chance: float, throws: int) -> float:
    """The share of a pack's struck monsters that burn already when a throw lands, over the `throws` it takes."""
    throws, chance = max(int(throws), 1), min(max(chance, 0.0), 1.0)
    return sum(1 - (1 - chance) ** k for k in range(throws)) / throws


def mini_flasks(build: Any, main: Any, texts: Iterable[str] = (), chains: float = 0.0, forbidden=frozenset()) -> tuple[float, list[dict]]:
    """(chains to add to build.cond_chains, below 0 where the boss's one Mini Flask a throw was more than a pack gets; notes)."""
    from builder.search import missing6, models, objective
    from builder.search.models import number

    if main is None or main.name != models.CONCOCTION or FLASKS_ENTRY in forbidden or not missing6.clears(build):
        return 0.0, []
    seen = {**build.call("stats", fields=[*dict.fromkeys([*objective.CLEAR_PARTS, "TotalDPS", "CombinedDPS", "ShowAverage",
                                                          *missing6.BURN_FIELDS])]), "LedgerCondChains": chains}
    level = next((number(gem.get("level")) for g in build.groups() if g.get("index") == main.group for gem in g.get("gems") or []
                  if gem.get("name") == main.name and gem.get("level")), None)
    ratio, one = models.mini_flask_share(level), number(getattr(build, FLASKS_SEEN, 0.0))
    dps = objective.main_dps(seen) * (1 + one)
    if dps <= 0:
        return 0.0, []
    got = objective.clear_estimate(seen, dps)
    base, small = (live_stats.value(s, "active_skill_base_area_of_effect_radius", typed) for s, typed in zip(FLASK_SETS, (20.0, 14.0)))
    count = live_stats.value(FLASK_SETS[1], FLASK_COUNT, 4.0) + missing6.own_stat(build, main.name, FLASK_COUNT)
    throws = max(math.ceil(objective.MONSTER_LIFE * number(got["uses_per_second"]) / dps - 1e-6), 1)
    light = missing6.ignite_of(seen)[2]
    lit = got["targets"] * lit_before(light, min(throws, 400))
    flasks, wide = min(count, lit), number(seen.get("AreaOfEffectRadius"))
    metres = small / 10 * (wide / base if wide > 0 else 1.0)
    each = 1 + missing6.splash_others(metres)
    room = max(number(seen.get("ProjectileCount")), 1.0) * (1 + (objective.PACK_SIZE - 1) * (wide / objective.PACK_RADIUS) ** 2)
    reach = room * (one_reaches(seen) + chains)
    extra = (reach + ratio * flasks * each) / (1 + one) - reach
    return extra / room, [{
        "label": "Explosive Concoction: Mini Flasks at the pack's Ignited monsters*", "entry": FLASKS_ENTRY, "confidence": "MEDIUM-LOW",
        "value": f"{flasks:.1f} a throw",
        "basis": (f"a monster takes {throws} throw{'s' if throws > 1 else ''}, each Ignites {light:.0%} of what it hits, so {lit:.1f} burn when one lands "
                  f"on average: {flasks:.1f} Mini Flasks (at most {count:g}), each hitting {each:.1f} within {metres:.1f} m at {ratio:.0%} of the flask's damage"),
        "play": "" if throws > 1 else "A pack that dies to one throw never burns first, so no Mini Flask flies"}]


# --- U176: items whose line only the map models read (an UNDERCOUNT for a mapping search) ----------------------------------------------
# An item what-if is Path of Building's own number. A line only our models read moves nothing in it, so Build._rescore_model_items gives
# such an item a real trial: models.item_read_by_models knows it by its ledger entry's `model`. The lines below count on a map's packs
# only, and their entries say "no effect" (right for a lone boss), so on a mapping request a quiver with a chance to Fork, or a weapon
# whose Strikes Splash, showed no gain and was not tried. Now it is tried there, and nowhere else (a boss search's trials are as before).
def map_line(raw: Any) -> bool:
    """Does the item text carry a line that only the map models read?"""
    from builder.search import missing6

    known = (missing6.SPLASH, missing6.RECKONING, missing6.MINIONS_SPLASH, missing6.BOIL_LINE, PIERCED_DAMAGE, PIERCED_CRIT, NEAR_PIERCE,
             *(p for _, p in FORK_LINES))
    return any(p.match(line.strip()) for line in str(raw or "").splitlines() for p in known)


# --- U178: what your Archon Buffs grant besides (Invigorating Archon; an UNDERCOUNT) --------------------------------------------------
# PassiveSkills archon11 (27643583): "Archon Buffs also grant +20% to all Elemental Resistances" (archon_grants_all_elemental_resistance_+%)
# and "Archon Buffs also grant 10% increased Movement Speed" (archon_grants_movement_speed_+%). PoB's ModCache parses neither (6576 to
# 6578), and no ledger entry read them, while their siblings (Critical Hit Chance and Critical Damage Bonus, node oracle_archon_crit4) are
# in models.archon_effects. Each counts at the share of the fight an Archon Buff is up: every kind the build enters, added up (one slot:
# they never overlap; KeywordPopups Archon), at most what the recovery period leaves. Scaled by the Archon's effect, as the siblings are.
# The defence floors, which are for the worst moment, see no Resistance from an Archon that isn't up all the time.
ARCHON_ENTRY, ARCHON_FLOOR_KEY = "model-missing11-archon-grants", "_m11_archon_resistance"
ARCHON_GRANTS = ((re.compile(r"^Archon Buffs also grant \+?(\d+(?:\.\d+)?)% to all Elemental Resistances$", re.I), "ElementalResist", "BASE",
                  "to all Elemental Resistances"),
                 (re.compile(r"^Archon Buffs also grant (\d+(?:\.\d+)?)% increased Movement Speed$", re.I), "MovementSpeed", "INC",
                  "increased Movement Speed"))


def archon_shares(losses: dict, seconds: float, attacks: float = 0.0, elemental: float | None = None) -> dict[str, float]:
    """{kind: the share of the fight it is up} from `losses` ({kind: (losses a second, how)}, models.ARCHON_LOST's note): losses a second
    x the `seconds` one lasts. `elemental`: Elemental Archon's own share where the caller has it (a spell main skill); else your next
    Attack ends it, so it lasts one use of the main skill (`attacks` a second)."""
    up = {kind: max(float(rate or 0.0), 0.0) * seconds for kind, (rate, _) in losses.items()}
    if "Elemental Archon" in up:
        rate = max(float(losses["Elemental Archon"][0] or 0.0), 0.0)
        up["Elemental Archon"] = elemental if elemental is not None else rate * min(seconds, 1 / attacks if attacks > 0 else seconds)
    return {kind: min(share, 1.0) for kind, share in up.items() if share > 0}


def archon_grants(texts: Iterable[str], shares: dict[str, float], effect: float, most: float, full: bool = False,
                  forbidden: set[str] = frozenset()) -> tuple[list[dict], float, list[dict]]:
    """(mods, the part-time share for the floors' switch, notes). `shares`: archon_shares; `effect`: the Archon effect's multiplier;
    `most`: the share one kind after another can be up at most; `full`: the floors' recalculation, for the worst moment."""
    from builder.search import models

    lines = [(name, kind, word, float(m.group(1))) for t in texts or () for p, name, kind, word in ARCHON_GRANTS
             if (m := p.match(str(t).strip()))]
    if not lines or ARCHON_ENTRY in forbidden:
        return [], 0.0, []
    up = min(sum(shares.values()), max([most, *shares.values()]), 1.0) if shares else 0.0
    whole = up >= 1 - 1e-6
    mods, given = [], []
    for name, kind, word, value in lines:
        now = 0.0 if full and not whole and name == "ElementalResist" else up
        if value * effect * now > 0:
            mods.append(models.raw_mod(name, kind, value * effect * now, tag="ArchonGrants"))
        given.append(f"{value * effect:.3g}% {word}")
    how = ", ".join(f"{k} {s:.0%}" for k, s in shares.items()) or "the build gains no Archon Buff"
    part = up if not whole and up > 0 and any(name == "ElementalResist" for name, *_ in lines) else 0.0
    return mods, part, [{
        "label": "What your Archon Buffs grant besides*", "entry": ARCHON_ENTRY, "value": f"{up:.0%} of the fight",
        "basis": f"while an Archon Buff is up: {' and '.join(given)}, so {up:.0%} of that on average ({how})"
                 + ("; the defence floors leave the Resistances out, for the moment without it" if part else ""),
        "confidence": "MEDIUM",
        "play": ("Fight the dangerous moments while your Archon is up" if up > 0
                 else "Nothing in the build gives you an Archon Buff: the passive does nothing")}]
