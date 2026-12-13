"""COV81 (9 Dec 2026): coverage models of my own (scratch/manager/r10/coverage172_open.tsv), kept apart so no other lane's
section moves. Each function is pure but for its `*_mods(build ...)` reader, which Assumptions.models calls in one named
block (cov81_*)."""
from __future__ import annotations

from builder.search import models

number = models.number

# Tecrod's Revenge while undying (COV81; coverage templates support_last_gasp_attack_and_cast_speed_+%_while_undying
# 6.0 and support_last_gasp_minion_soul_eater_while_undying 3.0; MECHB109's two GAPs, which COV76-V20 took off its ledger
# entry). The game (26650308, gem_stat_descriptions.csd): "[Minion|Minions] from Supported Skills gain {0}% increased
# [Attack] and Cast Speed when their Life is reduced to 0" and "... gain [SoulEater|Soul Eater] when their Life is reduced
# to 0", with "die {0} seconds after their Life is reduced to 0" (support_last_gasp_duration_ms). The two stats sit on
# SupportTecrodsRevengePlayer alone (checked: Stats.json and every 26650308 stat-set table for last_gasp / soul_eater
# stat ids, MECHB108's statuse.py sweep: Last Gasp / Tecrod's Revenge's sets alone; PoB act_int / sup_int list them with
# no stat map; second source: patch 0.5.0 "Minions affected by Last Gasp Support or Tecrod's Revenge Lineage Support ...
# can no longer die during the effect"). KeywordPopups SoulEater: "Eat the Souls of enemies that die in your Presence.
# Each Soul grants 1% increased Skill Speed. You can have up to 50 eaten Souls, and lose a Soul every 0.5 seconds if you
# have not eaten one in the past 4 seconds."
# Read: a supported minion the boss brings to 0 Life fights N s more (models.last_gasp_rate: its deaths k / (1 + kN) a
# second), so it spends share u = min(1, rate x N) of its time undying (each cycle 1/k alive + N undying). Over the fight
# its Speed is raised by u x (X + S): X the support's % increased Attack and Cast Speed, S the Souls it holds on average
# while undying (Speed INC: "increased" adds, so the time-average is exact). The Souls are the boss preset's add kills
# (bosses.kill_stats' AddKillsPerSecond, counted as dying near the fight, in its Presence: LOW) eaten from 0 at each
# undying start: on average min(50, K x min(N / 2, 4.5)) (each Soul held until the window ends, about N / 2 s, or until it
# decays about 4.5 s after the last one eaten: LOW). A lone boss: no enemy dies in the fight, 0 Souls (said). The mod goes
# on that socket group's minions alone ({"group": index}, MinionModifier: BEAST2's / SPECTRE's form). A build whose
# minions the boss never brings to 0 (rate 0) gets nothing: the undying state never starts (said).
TECROD_SOULS_STAT = "support_last_gasp_minion_soul_eater_while_undying"
SOUL_MAX, SOUL_HOLD = 50.0, 4.5
TECROD_TAG = "COV81TecrodUndying"


def undying_souls(kills: float, seconds: float) -> float:
    """Souls held on average over one undying window of `seconds`, `kills` enemies dying in the minion's Presence a
    second (the note above; LOW)."""
    kills, seconds = max(number(kills), 0.0), max(number(seconds), 0.0)
    return min(SOUL_MAX, kills * min(seconds / 2, SOUL_HOLD)) if kills > 0 and seconds > 0 else 0.0


def undying_speed(rate: float, seconds: float, speed: float, soul_eater: bool, kills: float) -> tuple[float, float, float]:
    """(Speed INC over the fight, the undying share, the Souls while undying) for one supported minion: `rate` its boss
    deaths a second after Last Gasp (models.last_gasp_rate), `seconds` N, `speed` X, `soul_eater` the stat set,
    `kills` the preset's add kills a second."""
    share = min(1.0, max(number(rate), 0.0) * max(number(seconds), 0.0))
    souls = undying_souls(kills, seconds) if soul_eater else 0.0
    return share * (max(number(speed), 0.0) + souls), share, souls


def tecrod_undying_mods(build) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Tecrod's Revenge's speed and Soul Eater while undying (the note above), from the minions' boss
    deaths Assumptions.models has set (build.minion_boss_kills) and the groups' support stats."""
    kills_by = getattr(build, "minion_boss_kills", None) or {}
    if not kills_by:
        return [], []
    from builder.search import assumptions as a, bosses

    gasp = a.last_gasp_stats(build, list(kills_by))
    if not gasp:
        return [], []
    raw = build.call("activeSkills", supportStats=[TECROD_SOULS_STAT])["skills"]
    boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
    from builder.search import packs  # (R10 MAP1: a mapping request's map packs at its own clear)

    kills = number(packs.kill_stats(build, boss).get(bosses.KILLS_STAT))
    by_group: dict = {}
    for copy, (seconds, speed) in gasp.items():
        row = next((r for r in raw if r.get("name") == copy[0] and (copy[1] is None or r.get("group") == copy[1])), None)
        eater = number(((row or {}).get("supportStats") or {}).get(TECROD_SOULS_STAT)) > 0
        if speed <= 0 and not eater:
            continue  # (plain Last Gasp: no speed, no Soul Eater)
        rate = number((kills_by.get(copy) or (0.0,))[0])
        inc, share, souls = undying_speed(rate, seconds, speed, eater, kills)
        by_group.setdefault(copy[1], []).append((copy[0], inc, share, souls, seconds, speed, eater))
    mods, notes = [], []
    for group, got in by_group.items():
        inc = sum(g[1] for g in got) / len(got)  # (several minion skills in one group: their mean, LOW)
        if inc > 0:
            mod = models.raw_mod("Speed", "INC", inc, tag=TECROD_TAG, minion=True)
            mods.append({**mod, "group": group} if group is not None else mod)
        parts = "; ".join(
            f"{name}: undying {share:.1%} of its time ({seconds:g} s after each boss kill)"
            + (f", +{speed:g}% Attack and Cast Speed" if speed > 0 else "")
            + (f", Soul Eater {souls:.1f} Souls" if eater else "")
            for name, _, share, souls, seconds, speed, eater in got)
        notes.append({
            "label": "Tecrod's Revenge: speed while undying*",
            "value": f"+{inc:.2f}% minion Attack and Cast Speed over the fight",
            "basis": (parts + (f"; Souls from {boss}'s adds dying near the fight ({kills:.3g}/s, LOW)" if kills > 0 else
                               f"; Soul Eater: {boss} has no adds dying in the fight, so no Souls (0)")
                      + ". The undying share is the minion's boss deaths a second after Last Gasp x its seconds; nothing "
                        "if the boss never brings it to 0"),
            "confidence": "MEDIUM-LOW",
            "play": "Tecrod's Revenge: the boost comes only while a minion fights on at 0 Life; no boss kills of it: none"})
    return mods, notes


# Innervate under the 0.5 rules (COV81; coverage template support_innervate_buff_grant_%_added_lightning_attack_damage,
# 8.0: "PoB counts it only under ... conditionKilledShockedLast3Seconds ... which the optimizer never ticks"). Under 1.0
# (rules10.on()) GEM77's assumptions.innervate_10 reads it (1.0.0 line 1278: on Shocking / Electrocuting); this is the
# 0.5 side (POE2_RULES=0.5, imported 0.5 builds). The game (26650308, gem_stat_descriptions.csd): "Gain {0}% of Damage as
# Lightning Damage for {1} seconds on killing a Shocked enemy with Supported Skills" (25, 5000 ms: SupportInnervatePlayer's
# constant stats; PoB sup_dex.lua puts DamageGainAsLightning BASE behind Condition:KilledShockedLast3Seconds, which only
# its config box sets). (checked: Stats.json / every 26650308 stat-set table for innervate ids: the support's own set
# alone; second source: 1.0.0 line 1278 "instead of when killing a shocked enemy", and 1.0.0's "Updated the descriptions
# of Innervate ... to clarify that they require Killing Blows".) The boss dies once, at the end, so only the preset's adds
# feed it (bosses.kill_stats' AddKillsPerSecond, merged into the stats; counted as the build's kills, the main skill's
# killing blows: Innervate in the main skill's group; a side group's killing blows not read, said), each Shocked when it
# dies at the boss's Shocked share (build.ailment_uptimes, as COV76-V6 reads Frozen for Frozen Spite's adds: LOW); the
# buff then lasts 5 s (x the main skill's Skill Effect Duration, PoB's DurationMod): up u = 1 - e^(-K x s x T) (Poisson,
# as GEM77's 1.0 reading). PoB's box gain is taken back and gain x u added (GEM77's form). A lone boss: 0, said.
INNERVATE = "Innervate"
INNERVATE_GAIN_STAT = "support_innervate_buff_grant_%_added_lightning_attack_damage"
INNERVATE_SECONDS_STAT = "support_innervate_buff_base_duration_ms"
INNERVATE_05_TAG = "COV81Innervate05"


def innervate_05_uptime(kills: float, shocked: float, seconds: float) -> float:
    """The buff's share of the fight: 1 - e^(-K x s x T) (the note above)."""
    import math

    rate = max(number(kills), 0.0) * min(max(number(shocked), 0.0), 1.0) * max(number(seconds), 0.0)
    return 1.0 - math.exp(-rate) if rate > 0 else 0.0


def innervate_05_mods(build, skills: list[dict], main, stats: dict) -> tuple[list[dict], list[dict]]:
    """(mods, notes) for Innervate under the 0.5 rules (the note above); ([], []) under 1.0 or without it."""
    from builder import rules10
    from builder.search import bosses

    if rules10.on():
        return [], []
    holders = {g["index"] for g in build.groups() if g.get("enabled", True)
               and any(n.get("name") == INNERVATE and n.get("enabled", True) for n in g.get("gems") or [])}
    if not holders:
        return [], []
    support = [s.get("supportStats") or {} for s in skills if not s.get("disabled") and s.get("group") in holders]
    gain = max((number(x.get(INNERVATE_GAIN_STAT)) for x in support), default=0.0) or 25.0
    seconds = (max((number(x.get(INNERVATE_SECONDS_STAT)) for x in support), default=0.0) or 5000.0) / 1000
    on_main = main is not None and main.group in holders
    kills = number(stats.get(bosses.KILLS_STAT)) if on_main else 0.0
    shocked = (getattr(build, "ailment_uptimes", None) or {}).get("Shocked")
    scale = number(stats.get("DurationMod")) or 1.0
    up = innervate_05_uptime(kills, shocked or 0.0, seconds * scale)
    mods = [models.raw_mod("DamageGainAsLightning", "BASE", -gain, condition="KilledShockedLast3Seconds",
                           tag=INNERVATE_05_TAG)]  # (PoB's box gain taken back whenever the box is on)
    if up > 0:
        mods.append(models.raw_mod("DamageGainAsLightning", "BASE", gain * up, tag=INNERVATE_05_TAG))
    why = ("Innervate isn't in the main skill's group: a side group's killing blows on adds aren't read (0)"
           if not on_main else
           "no adds die in this fight (the boss dies once, at the end): 0" if kills <= 0 else
           "the boss's Shocked share isn't read: 0" if shocked is None else
           f"{kills:.3g} add kills/s x {number(shocked):.0%} Shocked (the boss's share, taken for the adds, LOW) x "
           f"{seconds * scale:.1f} s: up {up:.0%}")
    return mods, [{
        "label": "Innervate (0.5 rules): Lightning gain after killing a Shocked add*",
        "value": f"{gain * up:.1f}% of Damage as Lightning ({up:.0%} of {gain:g}%)",
        "basis": f"0.5: {gain:g}% of Damage as Lightning for {seconds:g} s on killing a Shocked enemy: {why}",
        "confidence": "LOW",
        "play": ("Innervate: kill Shocked adds with the supported skill" + (f"; up {up:.0%}" if up > 0 else "; now 0"))}]
