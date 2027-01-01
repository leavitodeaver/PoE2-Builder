"""Flasks and charms (PLAN.md §5.2.3): what a boss fight sustains.

PoB counts a flask or charm in an active slot as up all the time. In a boss fight charges come from
charge generation (passives, gear, the item's own "gains charges per second") and from the boss
preset's killable adds (MECHC9, A23-4: kill_charges; none against a lone boss, whose death ends the
fight; your own minions aren't enemies, so killing them gives none). The search therefore counts:
- an item's effect (PoB's buffs while it is active) whole only when generated charges keep it up at least
  ACTIVE_UPTIME (conditions.FULL_UPTIME, 99.5%) of the fight, and at its share of the fight below that (the gear side,
  gear.FLASK_ON .. FLASK_WHOLE; the user's 9 Nov rule: defence floors count it only at full uptime)
- a Life or Mana flask's recovery at the rate generated charges pay for, toward the skill-cost
  sustain floor (objective.SUSTAIN_POOLS), whether or not its effect counts

Charms that trigger on killing a Rare or Unique enemy never count: the boss's own death ends the fight, and its
adds are taken as Normal (RESEARCH26 R26-55, ASSUMED MEDIUM: no rarity stat on their summon skills).
Charge numbers per item come from PoB (bridge `flaskData`, local modifiers included); charge
generation and scaling from the committed build (bridge `chargeGain`).
"""

from __future__ import annotations

from collections.abc import Sequence
import math
import os
import re
from dataclasses import dataclass

from builder.search.boss_hits import land_share, type_taken

# The share of a boss fight a flask or charm effect must be up to count whole (and toward the defence floors): the
# conditions' FULL_UPTIME, 99.5% (MECHC7, AUDIT19 A19-1, WRONG, an OVERCOUNT: before, 0.9, so an effect down 10% of the
# fight counted whole, up to x1.11 on what it adds, and met a floor; the user's 9 Nov rule counts floors only at full
# uptime). Below it the gear side counts the effect at its share (SEARCH5/6: gear.FLASK_ON .. FLASK_WHOLE).
ACTIVE_UPTIME = 0.995  # = conditions.FULL_UPTIME (not imported: conditions -> objective -> flasks; a test keeps them equal)
FLASK_SLOTS = {"Flask 1": "Life", "Flask 2": "Mana"}  # PoB: Life flasks in Flask 1, Mana in Flask 2


class _CharmSlots(Sequence):
    """(R10 ITEMS1; 1.0.0 line 558, the manager 22:05: granted) The charm slots under the rules in force, read at each use
    (items10.charm_slots(): Charm 1-6 in 1.0, Charm 1-3 in 0.5), so every CHARM_SLOTS loop, slice ([:charm_limit]),
    index and membership test follows a rule switch at run time. Each charm past the belt's limit stays unscored
    (CHARM_SLOTS[:charm_limit]); each one within it is scored by its own charges / uptime, as Charm 1-3 are."""

    def _now(self) -> list[str]:
        from builder.search.items10 import charm_slots

        return charm_slots()

    def __getitem__(self, index):
        return self._now()[index]

    def __len__(self) -> int:
        return len(self._now())

    def __iter__(self):
        return iter(self._now())

    def __repr__(self) -> str:
        return repr(self._now())


CHARM_SLOTS = _CharmSlots()
RECOVERY_FIELDS = {"Life": "FlaskLifeRecoveryRate", "Mana": "FlaskManaRecoveryRate"}  # pseudo-stats
KILL_TRIGGER = "used when you kill"  # charm triggers that need enemies to die (Golden Charm: a Rare or Unique)


# (U454; LOOP1's card N108, an UNDERCOUNT: read nowhere before) "Use a Random Charm when you Deflect a Hit": Elevore's helmet in 1.0 and the
# rune Legacy of Elevore (1.0.1 line 1408). Each Hit of the boss that you Deflect (his landed Hits at the "when hit" pace x your Deflect
# chance: boss_hits.gain_hits) uses one of the charms you wear, each as likely as the other ("Random": that it can pick one whose effect is
# up, or that has no charges, is UNVERIFIED; taken so, the lower reading), beside that charm's own trigger: one more source of its
# events (trigger_rate). So a Golden Charm, whose own trigger waits for a kill, is used on a lone boss too. Its charges are the charm's own
# (Elevore's "Charms use no Charges": none). POE2_RANDOM_CHARM=0: as before.
RANDOM_CHARM_ON = os.environ.get("POE2_RANDOM_CHARM", "1") != "0"
RANDOM_CHARM = re.compile(r"^\s*(?:\{[^}]*\})*use a random charm when you deflect a hit\s*$", re.I)


def waits_for_a_kill(raw: str | None, gain) -> bool:
    """(MISSING6, U89) A charm used on killing a Rare or Unique, in a fight where none dies: never used. On a map the packs'
    Rares die (Charges.rare_kills; before, 0 there too: an UNDERCOUNT). (U454) Nor where your Deflected Hits use it."""
    return (KILL_TRIGGER in (raw or "").lower() and float(getattr(gain, "rare_kills", 0.0) or 0.0) <= 0
            and float(getattr(gain, "random_charm", 0.0) or 0.0) <= 0)


# (R10 UNIQ10, AUDIT82 A67-158) A line that stops every charm's use: PoB's "cannot use charms" (ModParser 5664, CharmLimit
# OVERRIDE 0: the only pattern that sets it; ModCache 6879, Oasis) and the 1.0 game's wording of Pragmatism's line, "Charms
# cannot be Used" (Mods 18088; items10 writes it in PoB's wording). With it a charm gives no on-use effect and spends no
# charges (uses_per_second: 0); Pragmatism's charms still give their Wildwood Empowerment bonuses (wildwood10)
CHARMS_UNUSABLE = re.compile(r"^(?:cannot use charms|charms cannot be used)$", re.I)



def taken_per_hit(data: dict, boss: str | None = None) -> float:
    """Damage one average landed boss hit deals after mitigation (MECHC6): each type PoB takes at the type's full hit size
    (boss_hits.config_vars), weighted by its share of `boss`'s hits (the request's; MECHC13: before, always the default
    boss's mix, as the bridge data carries no boss); PoB's totalTakenHit (all types in one hit) when the bridge sends no
    split."""
    by_type = data.get("takenByType")
    if not by_type:
        return float(data.get("takenHit") or 0.0)
    stats = {f"{t}TakenHit": float(v or 0.0) for t, v in by_type.items()}
    stats.update(data.get("takenShift") or {})  # (MECHD33: "taken as" by its source type, boss_hits.taken_weights)
    if boss:
        stats["_boss"] = boss
    return type_taken(stats)

@dataclass(frozen=True)
class Charges:
    """Charge generation and scaling from the committed build (bridge `chargeGain`)."""
    flask: float = 0.0
    life_flask: float = 0.0
    mana_flask: float = 0.0
    flask_gain_inc: float = 0.0
    charm: float = 0.0
    charm_gain_inc: float = 0.0
    flask_duration_inc: float = 0.0
    charm_duration_inc: float = 0.0
    life_recovery_inc: float = 0.0
    mana_recovery_inc: float = 0.0
    charm_limit: int = 0
    life_flask_blocked: bool = False  # "Flasks do not recover Life" (Sanguine Tides, UniqueLifeFlaskNoRecovery1)
    # What charm triggers need from the fight (trigger_rate): the boss's hits that land per second, the damage types it
    # deals, the build's Perfect Timing skills and the main skill's uses per second when it is one
    boss_hits: float = 0.0
    boss_types: tuple[str, ...] = ()
    perfect_skills: int = 0
    perfect_main_rate: float = 0.0
    # (R10 MODEL12: 1.0's "Mana Flasks gain N charges per Second while they have less than M charges": N, M). (TRAIN177)
    # Declared AFTER the fields Charges.from_bridge fills by POSITION (flask ... perfect_main_rate): placed after
    # charm_limit, they took lifeFlaskBlocked / the boss's landed hits, and every later positional value moved two on
    # (boss_types got perfectMainRate, a float)
    mana_low_charges: float = 0.0
    mana_low_below: float = 0.0
    # (MECHC101: self_curse_events' note) the curses the build lays on itself a second (new curses on you), and how
    self_curses: float = 0.0
    self_curses_how: str = ""
    main_skill: str = ""  # (a Concoction main skill spends the Mana Flask's charges: THROW_CHARGES, thrown)
    communion_feed: bool = False  # (ITEMS11: the Mana Flask's charges fed to Vile Communion, not drunk: COMMUNION_FEED)
    free_every: float = 1.0  # (U452: seconds between two drinks of a flask that needs no charge: FREE_DRINK)
    # (ITEMS12: VILE_POWER's note) Vile Communion's Mana Flask charges a burst (before the room cap) and seconds between
    vile_burst: float = 0.0
    vile_every: float = 0.0
    # Reverie (MECHC3): "Cannot use Life Flasks"; "Non-Unique Life Flasks apply their Effects constantly"; "% less Life
    # Flask Recovery" (summed). PoB parses none of them (ModCache leftover text)
    life_flask_unusable: bool = False
    life_flask_constant: bool = False
    life_flask_less: float = 0.0
    life_flask_instant: bool = False  # (MECHC38) "Life Recovery from Flasks is instant" (Belly of the Beast): instant_share
    life_flask_never_instant: bool = False  # (MECHC38) Reverie's "Recovery from Life Flasks cannot be Instant"
    # (MISSING8 22: missing8.flask_nodes) Emergency Cork's % at once while on Low Life; The Cup Runneth Over's Mana Flask effect
    # kept at full; Eye for Trouble's % increased charges from the adds' kills at their High Alert share
    low_life_instant: float = 0.0
    mana_kept_low: bool = False
    alert_kill_inc: float = 0.0
    # What fills Life and Mana in the fight (MECHC4, full_pool_cap): a Life (Mana) flask's effect ends when Life (Mana) is
    # full. PoB's damage taken per hit after mitigation (totalTakenHit), Mind over Matter's share, Energy Shield and its
    # regeneration, Life and Mana regeneration, the build's Life and Mana costs per second; Enduring Elixirs' "Life Flask
    # Effects are not removed when Unreserved Life is Filled"
    taken_hit: float = 0.0
    mom: float = 0.0
    energy_shield: float = 0.0
    es_regen: float = 0.0
    life_regen: float = 0.0
    mana_regen: float = 0.0
    life_cost: float = 0.0
    mana_cost: float = 0.0
    life_effect_kept: bool = False
    life_degen: float = 0.0  # (MECHC9) the build's own damage over time on Life per second (PoB's degen; Heartbound Loop)
    # (MECHC5, AUDIT14 A14-2, COVD7) flask charges on crit (chance %, PoB's FlaskChargeOnCritChance) and the main skill's crits
    # per second; the Mana Flask charges a use costs: increased / reduced and more / less (a Concoction throw's 5);
    # Crown of Thorns' "Lose N Life when you use a Skill" and the main skill's uses per second
    flask_on_crit: float = 0.0
    crit_rate: float = 0.0
    mana_used_inc: float = 0.0
    mana_used_more: float = 1.0
    # (MECHC19, COV22) "N% increased / reduced Charm Charges used" (PoB's CharmChargesUsed, never applied by PoB)
    charm_used_inc: float = 0.0
    life_loss_per_use: float = 0.0
    main_rate: float = 0.0
    flask_not_consume: float = 0.0
    # (MECHC21) "N% chance for Charms you use to not consume Charges" (charms_%_chance_to_not_consume_charges): PoB parses
    # it with leftover text (ModCache: FlaskCharges BASE + " for Charms you use to not consume "), so never applies it;
    # Charges.of reads the build's lines (CHARM_NOT_CONSUME)
    charm_not_consume: float = 0.0
    charms_free: bool = False  # (MECHC25) "Charms use no Charges" (Elevore in 1.0): see CHARMS_FREE
    mind_pct: float = 0.0  # (MECHC61) Mind Phylacteries' % of maximum Mana a charm use without charges costs: MIND_MANA
    mana_max: float = 0.0  # (MECHC61) maximum Mana, read only with MIND_MANA's line
    # (MECHC21, AUDIT31 A31-21) "N% chance when a Charm is used to use another Charm without consuming Charges" (charms13,
    # charms15, Heart of the Well's unveiled mod; PoB parses it with leftover text and never applies it): the summed chance,
    # and each equipped charm's free uses a second from the others' uses ((item text, uses/s, how), charm_free_uses)
    charm_another: float = 0.0
    charm_gain_more: float = 1.0  # (MECHC41) "N% more Charm Charges gained" (Intricate Sigils): see CHARM_GAIN_MORE
    charm_extra: tuple = ()
    # (MECHC7, #105) Wildwood's Gifts: Ancient Blooms per second and the charges a Bloom of each kind gives (bloom_charges)
    bloom_rate: float = 0.0
    bloom_life: float = 0.0
    bloom_mana: float = 0.0
    bloom_charm: float = 0.0
    bloom_effect: float = 0.0
    # (MECHC9, A23-4) the boss preset's adds killed per second (models.kill_rate's enemies; Charges.of reads them)
    add_kills: float = 0.0
    # (MECHD22; MECHC9's open UNDERCOUNT, ledger supports-bounty-kill-charges) the Bounty supports' "N% more <Charm /
    # Life Flask / Mana Flask> charges" from enemies killed by the supported skill's hits, on the main skill (the one
    # taken to kill the adds, as the other add readers): percent, per pool (BOUNTY_STATS)
    kill_more_life: float = 0.0
    kill_more_mana: float = 0.0
    kill_more_charm: float = 0.0
    # (MECHC62: CORPSE_CHARGES' note) corpses Devour's quality turns into kill charges a second, Gorge's Life / Mana
    # Flask charges a second, and how
    corpse_kills: float = 0.0
    gorge_life: float = 0.0
    gorge_mana: float = 0.0
    corpse_how: str = ""
    # (MECHC12) the build's Perfect Timing skills other than the main one, pressed per second, and how (Charges.of:
    # models.press_use_rate over their groups, their cooldown, duration or the search's chosen rate; 0 with none)
    perfect_press_rate: float = 0.0
    perfect_press_how: str = ""
    # (MECHC14, COV17: an OVERCOUNT) Indigon's "Mana Recovery other than Regeneration cannot Recover Mana": a Mana Flask
    # recovers nothing (PoB parses the line to no mod; the bridge also zeroes PoB's Mana leech / on-hit / recoup outputs)
    mana_regen_only: bool = False
    # (MECHC16; CLAUDE.md's no-flat-rates rule: before, one Stun per BOSS_AILMENT_EVERY s) the boss's Light Stuns on you a
    # second and how (recovery.boss_stuns: its landed hits against your Stun Threshold, from the bridge's chargeGain)
    stuns: float = 0.0
    stuns_how: str = ""
    # (MECHC86: bridge.stunAvoidWithoutCharms' note) the boss's Light Stuns on you a second without the Stun immunity an
    # equipped charm grants (a Stone Charm's "Cannot be Stunned"), for the charm triggers "Used when you become Stunned";
    # None: the same as stuns
    charm_stuns: tuple | None = None
    # (MECHC17; the no-flat-rates rule: before, one per BOSS_AILMENT_EVERY s on any boss dealing the type) the boss's
    # Ignites, Shocks, Freezes, Bleeds and Poisons on you a second and how: ((ailment, rate, how), ...) from
    # boss_hits.ailment_rate at the "when hit" benefit cadence (bosses.benefit_skill_time, as bosses.self_ignite_uptime)
    ailments: tuple = ()
    # (MECHC19, AUDIT29 A29-1) charms "Used when you take <Type> damage from a Hit": ((type, per second, how), ...), the
    # boss's landed hits of that type at the "when hit" benefit pace (boss_hits_gain); before, every landed hit at the
    # defence pace (boss_hits), and on the worst case any type it pools (now the lowest real boss's: gain_floor)
    hit_gain: tuple = ()
    # (ROLES6, THE USER 17 Dec: charms read the type you TAKE) the types that reach you from the boss's hits after your
    # "taken as" lines (boss_hits.carried_by); empty: read boss_types (a stand-in Charges without it)
    taken_types: tuple[str, ...] = ()
    # (MECHC23; AUDIT33 A33-1) "Life Recovery from Flasks also applies to Energy Shield" (or "... during Effect", or
    # "applies to Energy Shield instead", which takes it off Life) and PoB's EnergyShieldRecoveryRateMod (bridge chargeGain)
    # (MECHC27; COV31's G4-1 note) The Lethal Draw's "Bow Attacks consume N% of your maximum Life Flask Charges if
    # possible": the main Bow Attack's attacks a second and N, so the charges it takes leave the Life flask's drinking
    # (drink_charges)
    lethal_pct: float = 0.0
    bow_attacks: float = 0.0
    # (MECHC103, AUDIT66 A66-28) Trarthan Ingenuity: Mana Flask charges a Grenade main skill consumes a use (0 without it)
    grenade_charges: float = 0.0
    # (U612, models.FLASK_FED_STATS) charges a second that Ambrosia / Concoct on the main skill eat of the Mana / Life flask: ((pool, rate), ...)
    fed: tuple = ()
    life_flask_to_es: bool = False
    life_flask_es_instead: bool = False
    es_recovery_mod: float = 1.0
    # (MECHC36, PATCH_CHECK H2-3) Zerphi's Genesis's transfers, charges a second granted (not scaled by charge-gain
    # increases): to the Life Flask, and to each charm (zerphi_transfer)
    granted_life: float = 0.0
    granted_charm: float = 0.0
    granted_how: str = ""
    # (MECHC103, R10; the manager's 8 Dec ruling) 1.0 Bounty's flat charges a second to each Life / Mana flask and charm,
    # raised by the general "increased Charges gained" modifiers like any generated charge (RESEARCH101 R101-38, MEDIUM;
    # the manager's 8 Dec ruling reversed): bounty_charges
    bounty: float = 0.0
    bloom_how: str = ""  # (MECHC61: BLOOM_REMNANTS' note) the Remnant multiplier and supports on the Bloom rate
    # (MECHC66, R63-5: STOCK's note) the boss fight's length in seconds the starting stock is spread over (0: no stock
    # read, the "starts empty" reading), and how it was found
    fight: float = 0.0
    fight_how: str = ""
    # (MECHC67: MECHD9's bosses.flask_refills) mid-fight refills x the share of each flask's / charm's maximum charges
    # each gives (0 on every preset today), and how
    refills: float = 0.0
    refill_how: str = ""
    # (MECHC86: SPENT_LIFE_CHARGES' note) Sanguine Tides: Life Flask charges a second from the main skill's Life spent (before
    # charge-gain increases), those its own buff needs from a full flask to stay up, and how
    spent_charges: float = 0.0
    spent_need: float = 0.0
    spent_how: str = ""
    # (MECHC88: OWN_OFF's note) ((item text, Charges read with that charm's own slot off), ...) for each switched-on charm
    # whose trigger is the boss's Stuns, ailments, Slows or hits on you; trigger_rate reads its event from that reading
    own_off: tuple = ()

    # (MECHC95, kept LAST: from_bridge fills the fields by position)
    corrupted_charm_duration_inc: float = 0.0  # (MECHC95: CORRUPTED_CHARM_DURATION's note) for a charm flaskData marks corrupted
    sanguine_alt: tuple = ()  # (MECHC103, A66-3) under 1.0: spent_life_charges' 0.5 reading, (made, need, how), for the row (after the positional fields)
    # (MECHD30, A66-56) once 1.0 Bounty's flat charges per add kill; UNUSED since RECHECK4 (AUDIT80 A80-10: they were
    # counted here AND in `bounty`; bounty_charges' `bounty` is the one path). Kept so keyword construction stays valid.
    bounty_flat: float = 0.0
    # (POBAFIX1: recovery_length's note) the build's global "increased Flask Recovery rate", "Flask Life / Mana Recovery
    # rate" (INC sums) and PoB's LifeRecoveryRateMod / ManaRecoveryRateMod (multipliers); filled by keyword
    flask_rate_inc: float = 0.0
    life_flask_rate_inc: float = 0.0
    mana_flask_rate_inc: float = 0.0
    life_rate_mod: float = 1.0
    mana_rate_mod: float = 1.0
    # (POBAFIX3; POBA2D ranks 103 / 385 / 421, POBA3E's #966: UNDERCOUNTS of a Life / Mana flask's uses, and an OVERCOUNT
    # where a line raises them) the build's "increased / reduced / less Flask Charges used" (and "from Life Flasks") on a
    # Life flask's own uses (mana_used_inc / mana_used_more above on a Mana flask's), and "increased Life / Mana Flask
    # Charges gained": PoB shows them in its item tooltip only (ItemsTab 4307-4327), its flaskData has the local lines
    life_used_inc: float = 0.0
    life_used_more: float = 1.0
    life_gain_inc: float = 0.0
    mana_gain_inc: float = 0.0
    # (R10 UNIQ10, A67-158: CHARMS_UNUSABLE's note) set by Charges.of from the build's lines; read by charms_usable().
    # Last, with a default: from_bridge fills the earlier fields by position
    charms_unusable: bool = False
    rare_kills: float = 0.0  # (MISSING6, U89: packs.rare_kills, read by waits_for_a_kill and trigger_rate)
    random_charm: float = 0.0  # (U454: RANDOM_CHARM's note) the uses a second that your Deflected Hits give each charm you wear

    @classmethod
    def of(cls, build) -> Charges:
        """from_bridge for the build, with the request's boss preset's add kills (bosses.kill_stats, MECH-D's)."""
        from builder.search import bosses

        boss = getattr(getattr(getattr(build, "ctx", None), "request", None), "boss", None) or bosses.DEFAULT
        data = banner_flask(build, build.call("chargeGain"))  # (MECHC66: BANNER_FLASK's note)
        texts = None
        if data.get("charm"):  # (MECHC21: only a build with charms reads its lines for the charm line)
            cached = getattr(build, "_build_texts", None)  # (state.Build's per-commit cache of the same lines)
            texts = cached() if callable(cached) else [line["text"] for line in build.call("sourceLines")["lines"]]
        from builder.search import packs  # (R10 MAP1: a mapping request's map packs at its own clear)

        kills, stops = packs.kill_stats(build, boss).get(bosses.KILLS_STAT) or 0.0, deflect_stops(texts or [])
        from builder.search.recovery import EMPOWERED_THRESHOLD, LIGHT_IMMUNE_RECENT  # (MECHD22)

        immune = any(LIGHT_IMMUNE_RECENT.match(str(t).strip()) for t in texts or ())
        # (MECHD30; AUDIT66 A66-64, an OVERCOUNT of the charms' "when you become Stunned"): "N% increased Stun Threshold
        # during Empowered Attacks" reaches the charm path too, at the share of the fight in Empowered attacks the
        # Assumptions' stun reader worked out (build.empowered_threshold_share: the same q, a pass behind here; 0 before
        # the first pass, said)
        emp_inc = sum(float(m.group(1)) for t in texts or () if (m := EMPOWERED_THRESHOLD.match(str(t).strip())))
        emp_share = float(getattr(build, "empowered_threshold_share", 0.0) or 0.0) if emp_inc > 0 else 0.0
        gain = cls.from_bridge(data, kills, boss, deflect_stops=stops, light_immune=immune,
                               empowered=(emp_inc, emp_share),
                               blind_kept=getattr(build, "blind_kept", None),  # (PARSE13: Solerai, a resolve behind)
                               random_charms=(sum((getattr(build, "equipped", None) or {}).get(s) is not None for s in CHARM_SLOTS) or 1)
                               if RANDOM_CHARM_ON and any(RANDOM_CHARM.match(str(t)) for t in texts or ()) else 0)  # (U454)
        if (rares := packs.rare_kills(build, kills)) > 0:  # (MISSING6, U89)
            from dataclasses import replace

            gain = replace(gain, rare_kills=rares)
        worn = getattr(build, "equipped", None) or {}
        charm_texts = texts if texts is not None else (_texts(build) if any(worn.get(s) is not None for s in CHARM_SLOTS)
                                                       else [])
        if any(CHARMS_UNUSABLE.match(str(t).strip()) for t in charm_texts):  # (R10 UNIQ10, A67-158)
            from dataclasses import replace

            gain = replace(gain, charms_unusable=True)
        if OWN_OFF:  # (MECHC88: OWN_OFF's note) each switched-on charm's own trigger, read with its effect down
            gain = own_off_readings(build, gain, data, kills, boss, stops)
        if (curses_on_you := getattr(build, "self_curses", None)) and _curse_num(curses_on_you[0]) > 0:
            from dataclasses import replace  # (MECHC101: self_curse_events' note)

            gain = replace(gain, self_curses=_curse_num(curses_on_you[0]), self_curses_how=str(curses_on_you[1]))
        if gain.bloom_rate > 0:  # (MECHC61: BLOOM_REMNANTS' note)
            gain = bloom_remnants(build, gain, texts if texts is not None else _texts(build))
        if gain.life_flask_blocked and sanguine_only_block(build):  # (MECHC103, R10: SANGUINE_10's note)
            from dataclasses import replace

            gain = replace(gain, life_flask_blocked=False)
        if gain.add_kills > 0:  # (MECHC62: CORPSE_CHARGES' note; a lone boss leaves no corpses: no bridge call)
            gain = corpse_flask_charges(build, gain)
            gain = brisk_corpse_charges(build, gain, texts if texts is not None else _texts(build))  # (MECHC103, R10)
            gain = bounty_charges(build, gain)  # (MECHC103, R10, 1.0.0 line 1191: BOUNTY_10's note)
        if gain.add_kills > 0 and gain.main_skill:  # (MECHD22: BOUNTY_STATS' note)
            gain = bounty_kill_more(build, gain)
        life_slot = pool_slot(getattr(build, "equipped", None), "Life")  # (MECHC96: by the flask's base)
        drunk = (getattr(build, "equipped", None) or {}).get(life_slot) is not None
        texts_now = (texts if texts is not None else _texts(build)) if drunk else []
        lethal = [line for line in texts_now if LETHAL_DRAW.search(line)]
        if lethal:  # (MECHC27) The Lethal Draw's charges, taken before the Life flask is drunk
            from dataclasses import replace

            from builder.search.context import skill_types_of

            types = set(skill_types_of(getattr(build, "ctx", None), gain.main_skill))
            if {"Bow", "Attack"} <= types:
                gain = replace(gain, lethal_pct=max(float(LETHAL_DRAW.search(t).group(1)) for t in lethal),
                               bow_attacks=gain.main_rate)
        if communion_fed(build):  # (ITEMS11: COMMUNION_FEED's note)
            from dataclasses import replace

            gain = replace(gain, communion_feed=True)
        if (every := free_drink_every(build)) != FREE_EVERY:  # (U452: FREE_DRINK's note)
            from dataclasses import replace

            gain = replace(gain, free_every=every)
        if getattr(build, "consume_all", None):  # (ITEMS12: VILE_POWER's note)
            burst, every = vile_power_burst(build, texts if texts is not None else None)
            if burst > 0 and every > 0:
                from dataclasses import replace

                gain = replace(gain, vile_burst=burst, vile_every=every)
        if fed := getattr(build, "flask_fed", None):  # (U612: a round behind)
            from dataclasses import replace

            gain = replace(gain, fed=tuple(sorted(fed.items())))
        if trarthan := trarthan_draw(build, gain, texts if texts is not None else _texts(build)):  # (A66-28)
            from dataclasses import replace

            gain = replace(gain, grenade_charges=trarthan)
        if data.get("charm"):
            from dataclasses import replace

            gain = replace(gain, charm_not_consume=charm_not_consume(texts),
                           charms_free=any(CHARMS_FREE.search(t) for t in texts),
                           corrupted_charm_duration_inc=corrupted_charm_duration(texts))
            if mind := max((float(m.group(1)) for t in texts if (m := MIND_MANA.search(t))), default=0.0):
                # (MECHC61: MIND_MANA's note)
                gain = replace(gain, mind_pct=mind,
                               mana_max=float(build.call("stats", fields=["Mana"]).get("Mana") or 0.0))
            another = sum(float(m.group(1)) for t in texts for m in CHARM_ANOTHER.finditer(t))
            equipped = getattr(build, "equipped", None) or {}
            raws = [o.raw for slot in CHARM_SLOTS[:gain.charm_limit] if (o := equipped.get(slot)) is not None]
            if another > 0 and len(raws) >= 2:
                infos = build.call("flaskData", raws=raws)["results"]
                gain = replace(gain, charm_another=another,
                               charm_extra=charm_free_uses(list(zip(infos, raws)), replace(gain, charm_another=another)))
        equipped_now = getattr(build, "equipped", None) or {}
        if any(equipped_now.get(slot) is not None for slot in CHARM_SLOTS):  # (MECHC41: CHARM_GAIN_MORE)
            from dataclasses import replace

            more = 1.0
            for m in (m for t in (texts if texts is not None else _texts(build)) if (m := CHARM_GAIN_MORE.match(t.strip()))):
                more *= 1 + float(m.group(1)) / 100 * (1 if m.group(2).lower() == "more" else -1)
            gain = replace(gain, charm_gain_more=max(more, 0.0))
        if drunk and any(LIFE_FLASK_INSTANT.match(t.strip()) or LIFE_NEVER_INSTANT.search(t) for t in texts_now):
            from dataclasses import replace  # (MECHC38: instant_share)

            gain = replace(gain, life_flask_instant=any(LIFE_FLASK_INSTANT.match(t.strip()) for t in texts_now),
                           life_flask_never_instant=any(LIFE_NEVER_INSTANT.search(t) for t in texts_now))
        from builder.search import missing8

        gain = missing8.flask_nodes(build, gain, texts if texts is not None else _texts(build))  # (its section 22)
        if drunk and texts_now:  # (MECHC36, H2-3: Zerphi's Genesis; both transfers need the Life Flask and a charm)
            to_life = sum(float(m.group(1)) for t in texts_now for m in ZERPHI_TO_LIFE.finditer(t))
            to_charm = sum(float(m.group(1)) for t in texts_now for m in ZERPHI_TO_CHARM.finditer(t))
            equipped = getattr(build, "equipped", None) or {}
            raws = [o.raw for slot in CHARM_SLOTS[:gain.charm_limit] if (o := equipped.get(slot)) is not None]
            if (to_life > 0 or to_charm > 0) and raws:
                life_raw = equipped[life_slot].raw
                infos = build.call("flaskData", raws=[life_raw, *raws])["results"]
                gain = zerphi_transfer(gain, list(zip(infos[1:], raws)), (infos[0] or {}, life_raw), to_life, to_charm)
        gain = perfect_timing_rates(build, gain, [int(i) for i in data.get("perfectGroups") or [] if i])
        if SPENT_LIFE and drunk and texts_now and (got := spent_life_charges(build, texts_now, data)) is not None:
            from dataclasses import replace  # (MECHC86: SPENT_LIFE_CHARGES' note)

            gain = replace(gain, spent_charges=got[0], spent_need=got[1], spent_how=got[2])
        elif SPENT_LIFE and drunk and texts_now and (alt := spent_life_charges_05(build, texts_now, data)) is not None:
            from dataclasses import replace  # (MECHC103, A66-3: under 1.0 the 0.5 reading is the row's, sanguine_10_note)

            gain = replace(gain, sanguine_alt=alt)
        worn = any((getattr(build, "equipped", None) or {}).get(slot) is not None for slot in [*FLASK_SLOTS, *CHARM_SLOTS])
        if STOCK and (worn or STOCK_EMPTY):  # (MECHC66: STOCK's note; SEARCHB26: STOCK_EMPTY's)
            from dataclasses import replace

            fight, how = fight_length(build, boss, plain=not worn)
            count, share, refill_how = bosses.flask_refills({"_boss": boss})  # (MECHC67)
            gain = replace(gain, fight=fight, fight_how=how, refills=count * share, refill_how=refill_how)
        from builder.search import r10_models10  # (R10 MODEL11: 1.0's Mana Regeneration Rate on Mana flask recovery)

        regen_inc, _how = r10_models10.mana_regen_flask_inc(build, texts if texts is not None else _texts(build))
        if regen_inc:
            from dataclasses import replace

            gain = replace(gain, mana_recovery_inc=gain.mana_recovery_inc + regen_inc)
        low, below = r10_models10.mana_low_charges(texts if texts is not None else _texts(build))  # (R10 MODEL12)
        if low > 0:
            from dataclasses import replace

            gain = replace(gain, mana_low_charges=low, mana_low_below=below)
        trial = getattr(build, "charm_charge_trial", 0.0) or 0.0  # (ROLES8: charm_feed.CHARM_CHARGE_TRIAL, a try only)
        if isinstance(trial, (int, float)) and trial > 0:
            from dataclasses import replace

            gain = replace(gain, charm=gain.charm + float(trial))
        scale = getattr(build, "charm_gain_trial", 0.0) or 0.0  # (ROLES9: charm_feed.CHARM_GAIN_TRIAL, a try only)
        if isinstance(scale, (int, float)) and scale > 0:
            from dataclasses import replace

            gain = replace(gain, charm_gain_inc=gain.charm_gain_inc + float(scale))
        if getattr(build, "charm_free_trial", False) is True:  # (ROLES8: charm_feed.CHARM_FREE_TRIAL, a try only)
            from dataclasses import replace

            gain = replace(gain, charms_free=True)
        return gain

    @classmethod
    def from_bridge(cls, data: dict, add_kills: float = 0.0, boss: str | None = None,
                    deflect_stops: tuple = (), light_immune: bool = False,
                    empowered: tuple[float, float] = (0.0, 0.0), blind_kept: float | None = None, random_charms: int = 0) -> Charges:
        every = float(data.get("enemySkillTime") or 0.0)
        # (red-flash hits land whatever the evade and block: builder/search/boss_hits.py, MECHC5). `boss`: the request's
        # (MECHC13, an over- or undercount for a named boss: before, the shares and the per-type weights in taken_per_hit
        # were the default boss's; boss_hits reads a stats dict's "_boss"); None, the default
        seen = {"EvadeChance": float(data.get("evade") or 0.0), "EffectiveBlockChance": float(data.get("block") or 0.0),
                **(data.get("takenShift") or {})}  # (MECHD33: whole-hit avoidance, boss_hits.hit_avoid_kept)
        if boss:
            seen["_boss"] = boss
        land = land_share(seen) / every if every > 0 else 0.0
        types = tuple(k for k, v in (data.get("bossDamage") or {}).items() if float(v or 0) > 0)
        from builder.search.recovery import boss_stuns  # (recovery imports nothing of this module; kept local all the same)

        hit = {**seen, **{f"{t}TakenHit": float(v or 0.0) for t, v in (data.get("takenByType") or {}).items()},
               **(data.get("takenShift") or {}),  # (MECHD33: boss_hits.taken_weights)
               "enemySkillTime": every, "StunThreshold": float(data.get("stunThreshold") or 0.0),
               "StunAvoidChance": float(data.get("stunAvoid") or 0.0), "DeflectChance": float(data.get("deflect") or 0.0),
               "DeflectEffect": float(data.get("deflectEffect") or 0.0)}
        if deflect_stops:  # (MECHC27) "Deflected Hits cannot inflict Bleeding / Maim on you": boss_hits.deflect_kept
            hit["_deflect_stops"] = tuple(deflect_stops)
        if blind_kept is not None:  # (PARSE13: Solerai's "Targets Blinded by you cannot inflict Damaging Ailments")
            from builder.search.boss_hits import BLIND_KEPT

            hit[BLIND_KEPT] = float(blind_kept)
        if light_immune:  # (MECHD22: recovery.LIGHT_IMMUNE_RECENT, the charms' "when you become Stunned")
            hit["_light_immune_recent"] = True
        if empowered[0] > 0 and empowered[1] > 0:  # (MECHD30, A66-64: recovery.EMPOWERED_THRESHOLD, (N, q))
            hit["_empowered_threshold"] = (float(empowered[0]), float(empowered[1]))
        stuns, stuns_how = boss_stuns(hit) if every > 0 else (0.0, "no boss hit lands")
        own_avoid = data.get("stunAvoidNoCharm") if CHARM_OWN_STUNS else None
        charm_stuns = (boss_stuns({**hit, "StunAvoidChance": float(own_avoid)})
                       if every > 0 and own_avoid is not None and float(own_avoid) != hit["StunAvoidChance"] else None)
        ailments = boss_ailments(hit, data) if every > 0 else ()
        hit_gain = boss_hits_gain(hit) if every > 0 else ()
        from builder.search import boss_hits as _bh

        table = _bh.shift_table(hit) if CHARM_TAKEN_AS else None
        taken_types = tuple(k for k in _bh.TYPES if _bh.carried_by(types, table, k))
        return cls(data.get("flask", 0), data.get("lifeFlask", 0), data.get("manaFlask", 0), data.get("flaskGainInc", 0),
                   data.get("charm", 0), data.get("charmGainInc", 0), data.get("flaskDurationInc", 0),
                   data.get("charmDurationInc", 0), data.get("lifeRecoveryInc", 0), data.get("manaRecoveryInc", 0),
                   int(data.get("charmLimit", 0)), bool(data.get("lifeFlaskBlocked", False)), land, types,
                   int(data.get("perfectSkills") or 0), float(data.get("perfectMainRate") or 0.0),
                   main_skill=str(data.get("mainSkill") or ""), life_flask_unusable=bool(data.get("lifeFlaskUnusable", False)),
                   life_flask_constant=bool(data.get("lifeFlaskConstant", False)),
                   life_flask_less=float(data.get("lifeFlaskLess") or 0.0),
                   taken_hit=taken_per_hit(data, boss), mom=float(data.get("mom") or 0.0),
                   energy_shield=float(data.get("energyShield") or 0.0), es_regen=float(data.get("esRegen") or 0.0),
                   life_regen=float(data.get("lifeRegen") or 0.0), mana_regen=float(data.get("manaRegen") or 0.0),
                   life_cost=float(data.get("lifeCost") or 0.0), mana_cost=float(data.get("manaCost") or 0.0),
                   life_effect_kept=bool(data.get("lifeEffectKept", False)),
                   life_degen=float(data.get("lifeDegen") or 0.0),
                   flask_on_crit=float(data.get("flaskOnCrit") or 0.0), crit_rate=float(data.get("critRate") or 0.0),
                   mana_used_inc=float(data.get("manaChargesUsedInc") or 0.0),
                   mana_used_more=float(data.get("manaChargesUsedMore") or 1.0),
                   charm_used_inc=float(data.get("charmChargesUsedInc") or 0.0),
                   life_loss_per_use=float(data.get("lifeLossPerUse") or 0.0), main_rate=float(data.get("mainRate") or 0.0),
                   flask_not_consume=float(data.get("flaskNotConsume") or 0.0),
                   mana_regen_only=bool(data.get("manaRegenOnly", False)), stuns=stuns, stuns_how=stuns_how,
                   charm_stuns=charm_stuns,
                   add_kills=max(float(add_kills or 0.0), 0.0), ailments=ailments, hit_gain=hit_gain,
                   taken_types=taken_types,
                   life_flask_to_es=bool(data.get("lifeFlaskToEs", False)),
                   life_flask_es_instead=bool(data.get("lifeFlaskEsInstead", False)),
                   es_recovery_mod=float(data.get("esRecoveryMod") or 1.0),
                   flask_rate_inc=float(data.get("flaskRateInc") or 0.0),
                   life_flask_rate_inc=float(data.get("lifeFlaskRateInc") or 0.0),
                   mana_flask_rate_inc=float(data.get("manaFlaskRateInc") or 0.0),
                   life_rate_mod=float(data.get("lifeRateMod") or 1.0),
                   mana_rate_mod=float(data.get("manaRateMod") or 1.0),
                   life_used_inc=float(data.get("lifeChargesUsedInc") or 0.0),
                   life_used_more=float(data.get("lifeChargesUsedMore") or 1.0),
                   life_gain_inc=float(data.get("lifeFlaskGainInc") or 0.0),
                   mana_gain_inc=float(data.get("manaFlaskGainInc") or 0.0),
                   random_charm=(_bh.gain_hits(hit)[0] * min(hit["DeflectChance"], 100.0) / 100 / random_charms
                                 if random_charms > 0 and every > 0 and hit["DeflectChance"] > 0 else 0.0),  # (U454)
                   **bloom_fields(data.get("blooms") or {}))


CHARM_OWN_STUNS = os.environ.get("POE2_CHARM_OWN_STUNS", "1") != "0"  # (MECHC86; =0: charm triggers read the live Stuns)

# (MECHC88; SEARCH57's 2b75d two-state flip, MECHC87's POE2T0897 / 0898; the manager's fixed-point ruling "solve it, don't
# flip") A charm is used when its event happens while its effect is DOWN (RESEARCH26 R26-5, SETTLED MEDIUM-HIGH: a charm
# can't be used again during its own effect), so its trigger is read with its OWN slot off: For Utopia (a Stone Charm,
# "Used when you become Stunned") has two effects that lower its own trigger, its base's "Cannot be Stunned" (MECHC86's
# stunAvoidNoCharm took that one off) and "Defend with 200% of Armour during effect" (smaller hits, fewer Light Stuns);
# read with its slot on, its uptime fell (10.92% off -> 1.43% on in POE2T0898), the next sync switched it off, the reading
# rose again: a flip every sync. The same holds for the other charms whose base buff is their own trigger's immunity
# (PoB Bases/flask.lua: Thawing "Immune to Freeze", Staunching "Immune to Bleeding", Antidote "Immune to Poison", Dousing
# "Immune to Ignite", Grounding "Immune to Shock", Stone "Cannot be Stunned"; the bridge's ailmentAvoid reads 100 when
# immune) and for any charm whose effect changes the boss's hits on you. bridge.chargeGainSlotOff gives chargeGain with
# that slot's "active" flag off (one recalculation, then put back); other charms stay as they are (each charm read alone;
# MECHC86's stunAvoidNoCharm still takes every charm's Stun immunity off its Stun reading: the upper reading of an
# overlapping second Stone Charm, LOW). REFRESH (UNVERIFIED, RESEARCH87 R87-2 open): whether an event during the effect
# refreshes a charm already in effect; R26-5 says it can't be USED again, so its ON-state events are not counted (if R87-2
# finds a refresh, they would lengthen each use: a higher reading). Cached per commit (build.commits), slot and item.
# =0: the live reading, as before (the flip).
OWN_OFF = os.environ.get("POE2_CHARM_OWN_OFF", "1") != "0"
# (PERF188 row 3; POE2T35432, THE USER's reference build: chargeGainSlotOff took 137 s of 5 settles' 276 s, ~0.8 s a call
# = two recalculations, 3 such charms read at each assumptions pass) the slots one reading needs go to the bridge in one
# chargeGainSlotsOff call (each read with only its own slot off, as before). POE2_CHARM_OFF_BATCH=0: one call a slot.
SLOTS_OFF_BATCH = os.environ.get("POE2_CHARM_OFF_BATCH", "1") != "0"
OWN_OFF_TRIGGER = re.compile(r"used when you (?:become (?:ignited|frozen|shocked|poisoned|stunned)|start bleeding|"
                             r"are affected by a slow|take (?:fire|cold|lightning|chaos|physical) damage from a hit)", re.I)
OWN_OFF_KEYS = ("enemySkillTime", "stunThreshold", "stunAvoid", "stunAvoidNoCharm", "takenByType", "evade", "block",
                "ailmentAvoid", "ailmentThreshold", "deflect", "active")
OWN_OFF_MARK = (" (read with its own effect down, as it is used: R26-5; a charm in effect is not used again or "
                "refreshed: R87-2, MEDIUM-HIGH)")


def own_off_readings(build, gain: Charges, data: dict, kills: float, boss: str | None, stops: tuple) -> Charges:
    """`gain` with own_off set: each switched-on charm whose trigger OWN_OFF_TRIGGER reads, with its slot's chargeGain
    read off (bridge.chargeGainSlotOff), as a Charges of its own (OWN_OFF's note)."""
    equipped = getattr(build, "equipped", None) or {}
    active = data.get("active") or {}
    commits = getattr(build, "commits", None)
    cache = getattr(build, "_own_off_cache", None)
    if not isinstance(cache, dict):
        cache = {}
    wanted = []  # (slot, raw, key, the cached reading or None)
    for slot in CHARM_SLOTS:
        option = equipped.get(slot)
        raw = getattr(option, "raw", None) or ""
        if option is None or not active.get(slot) or not OWN_OFF_TRIGGER.search(raw):
            continue
        # (the live reading's hit inputs too: a change that skipped a commit still reads afresh)
        key = (commits, raw, boss, kills, stops, repr([data.get(k) for k in OWN_OFF_KEYS]))
        off = cache.get(slot) if commits is not None else None
        wanted.append((slot, raw, key, off if off is not None and off[0] == key else None))
    missing = [slot for slot, _, _, off in wanted if off is None]
    # (PERF188 row 3: SLOTS_OFF_BATCH) two or more slots to read: one bridge call, n + 1 recalculations instead of 2n
    if len(missing) > 1 and SLOTS_OFF_BATCH:
        reads = dict(zip(missing, build.call("chargeGainSlotsOff", slots=missing)["readings"]))
    else:
        reads = {slot: build.call("chargeGainSlotOff", slot=slot) for slot in missing}
    pairs = []
    for slot, raw, key, off in wanted:
        if off is None:
            off = (key, Charges.from_bridge(banner_flask(build, reads[slot]), kills, boss, deflect_stops=stops))
            cache[slot] = off
        pairs.append((raw, off[1]))
    if commits is not None:
        try:
            build._own_off_cache = cache
        except AttributeError:
            pass
    if not pairs:
        return gain
    from dataclasses import replace

    return replace(gain, own_off=tuple(pairs))


# (MECHC27; COV31 H4-5) "Deflected Hits cannot inflict Bleeding on you" / "... Maim on you" (Staunch Deflection's lines;
# boss_hits.deflect_kept takes PoB's DeflectChance share off the boss's Bleeds and Maims on you, which only the charm
# triggers read)
DEFLECT_STOPS = re.compile(r"Deflected Hits cannot (?:directly )?inflict (Bleeding|Maim) on you", re.I)


# (POBAFIX4, POBA4 rank 452, an OVERCOUNT before) "Immune to Maim" (immune_to_maim: the Corrupted jewel mod
# CorruptionJewelMaimImmunity1 and the passive slow_mitigation8; checked: Stats ids holding maim with immune / cannot and
# their Mods / PassiveSkills users, game 26650308) is PoB's MaimImmune FLAG, read only for its display (CalcDefence
# 1980), so the boss's Maims still fed the Slow charms (boss_hits.slow_rate). It rides deflect_stops' tuple as
# "MaimImmune": boss_hits.deflect_kept gives no landed hit that can Maim you. "Immune to Maim while Shapeshifted"
# (part-time) isn't read: the Shapeshifted share's question (named).
MAIM_IMMUNE = re.compile(r"^Immune to Maim$", re.I)


def deflect_stops(texts: list[str]) -> tuple:
    """("Bleed", "Maim", "LightStun", "MaimImmune") as far as the build's lines say a Deflected Hit can't inflict them
    on you (and, MaimImmune, that no hit can Maim you)."""
    found = {m.group(1).lower() for t in texts for m in DEFLECT_STOPS.finditer(t)}
    from builder.search.recovery import DEFLECTED_NO_LIGHT_STUN  # (MECHC77: Atziri's Step, recovery.deflect_stun_split)

    stun = ("LightStun",) if any(DEFLECTED_NO_LIGHT_STUN.match(t.strip()) for t in texts) else ()
    immune = ("MaimImmune",) if any(MAIM_IMMUNE.match(t.strip()) for t in texts) else ()
    return tuple(name for name, word in (("Bleed", "bleeding"), ("Maim", "maim")) if word in found) + stun + immune


CHARM_TAKEN_AS = os.environ.get("POE2_CHARM_TAKEN_AS", "1") != "0"  # (ROLES5: boss_hits_gain's took())


def boss_hits_gain(hit: dict) -> tuple:
    """((type, per second, how), ...): the boss's landed hits that deal each type, as a "when hit" gain reads them (the
    benefit pace, bosses.benefit_skill_time; the worst case's lowest real boss: boss_hits.gain_floor). Every hit of a
    boss's that deals any of the type counts (its skills' type mix isn't split per hit: as before)."""
    from builder.search import bosses, boss_hits

    def took(kind: str):
        def one(read: dict) -> tuple[float, str]:
            name = boss_hits.boss_name(read)
            dealt = boss_hits.hit_table(name)[1]
            # (ROLES5, THE USER 17 Dec, an UNDERCOUNT: "my lightning and chaos charms go off when I get hit with physical
            # because of the chaos resist ascendancy node and my lightning coil chestpiece") the type you TAKE: the
            # boss's own types moved by your "taken as" lines (PoB's DamageShift{s}To{d}, the bridge's takenShift,
            # boss_hits.shift_table, as kind_hit reads ailments on you); a type the hit no longer carries after them
            # doesn't fire either. POE2_CHARM_TAKEN_AS=0: the boss's own types (before).
            table = boss_hits.shift_table(read) if CHARM_TAKEN_AS else None
            if table is None:
                carries, via = bool(dealt.get(kind)), ""
            else:
                moved = [s for s in boss_hits.TYPES if dealt.get(s) and table[s][kind] > 0]
                carries = bool(moved)
                via = ("" if moved == [kind] else
                       f" (taken as {kind}: " + ", ".join(f"{table[s][kind]:g}% of its {s}" for s in moved) + ")")
            if not carries:
                return 0.0, (f"{name} deals no {kind} damage" if table is None or not dealt.get(kind)
                             else f"{name}'s {kind} damage is all taken as another type")
            land = boss_hits.landing_hits({**read, "enemySkillTime": bosses.benefit_skill_time(read)})
            return land, (f"the boss's hits that land at the \"when hit\" pace, {land:.2f}/s ({kind} among the damage you "
                          f"take{via})")
        return one

    return tuple((t, *boss_hits.gain_floor(hit, took(t))) for t in boss_hits.TYPES)


# (ROLES8; THE USER 17 Dec: "offer charms that ... shore up any weaknesses (thawing charm if there is no freeze protection,
# dousing if there is no ignite protection ...)"; the MANAGER DECISION of 18 Dec (OPEN_QUESTIONS): "a PROTECTIVE charm is
# valued against the boss(es) that actually INFLICT its ailment (the worst of those presets), NOT the worst-case
# setting's lowest-boss reading ...; per-boss rows shown") The charms "Used when you become Ignited / Shocked / Frozen /
# Poisoned" / "start Bleeding" are the ailment's own protection (Dousing, Grounding, Thawing, Antidote, Staunching: each
# base's effect removes or wards off the ailment that triggers it; checked: PoB 1.0 overlay Bases/flask.lua charm bases).
# On the worst-case pinnacle the HARM of those ailments already reads the worst real preset (boss_hits.chill_and_freeze_
# on_you, ailments_on_you(worst="highest")), while the trigger read the LOWEST (gain_floor, AUDIT29 A29-1), where no boss
# Freezes you: the charm could never show what it saves (ROLES7, POE2T33388: every protective charm +0.00002). Now the
# trigger reads the real preset that inflicts the ailment most (the worst of those presets, the one the harm side's
# reading is closest to), and the note lists every real boss's own rate (the per-boss rows). A named boss: its own rate,
# unchanged. Named, LOW: an affix on such a charm that adds damage during its effect now reads that boss's pace too (a
# gain at the inflicting boss, by the ruling). POE2_CHARM_PROTECT_INFLICTER=0: gain_floor as before.
# (THE USER 18 Dec OVERRULED the per-boss reading (the manager 15:31): charms are picked to shore up the overall build,
# charm_feed.weakness_round; OFF by default, POE2_CHARM_PROTECT_INFLICTER=1 gives this reading as information)
PROTECT_AT_INFLICTER = os.environ.get("POE2_CHARM_PROTECT_INFLICTER", "0") == "1"


def protect_read(stats: dict, read) -> tuple[float, str]:
    """(rate, how) of an ailment-on-you charm trigger: read(stats) on a named boss; on the worst-case pinnacle the real
    preset that inflicts it most (PROTECT_AT_INFLICTER's note), every real boss's own rate in the note."""
    from builder.search import boss_hits

    if boss_hits._worst() is None or boss_hits.boss_name(stats) != boss_hits._worst():
        return read(stats)
    rows = [(name, *read(s)) for name, s in boss_hits.real_readings(stats)]
    high = max(rows, key=lambda r: r[1])
    each = ", ".join(f"{n} {r * 60:.1f}" for n, r, _ in sorted(rows, key=lambda r: -r[1]))
    if high[1] <= 0:
        return 0.0, f"worst case: no real boss inflicts it (per boss, a minute: {each})"
    return high[1], (f"worst case: a protective charm reads the boss that inflicts it most (the manager's 18 Dec "
                     f"decision), {high[0]}'s: {high[2]} (per boss, a minute: {each})")


def boss_ailments(hit: dict, data: dict) -> tuple:
    """((ailment, per second, how), ...) the boss inflicts on you, from the bridge's chargeGain (MECHC17)."""
    from builder.search import bosses, boss_hits

    stats = {**hit, "AilmentThreshold": float(data.get("ailmentThreshold") or 0.0), "Life": float(data.get("life") or 0.0),
             **{f"{a}AvoidChance": float(v or 0.0) for a, v in (data.get("ailmentAvoid") or {}).items()}}  # (+ Chill)

    def paced(read: dict) -> tuple[dict, float]:
        read = {**read, "enemySkillTime": bosses.benefit_skill_time(read)}
        return read, boss_hits.landing_hits(read)

    def ailment(a: str):
        def one(read: dict) -> tuple[float, str]:
            read, land = paced(read)
            return boss_hits.ailment_rate(read, a, land)
        return one

    def slowed(read: dict) -> tuple[float, str]:
        read, land = paced(read)
        slow, how = boss_hits.slow_rate(read, land)  # (MECHC18) None: the boss has no Slow the data gives
        if slow is not None:
            return slow, how
        return 0.0, f"{how}: {SLOW_NONE}"  # (MECHC68, R68-4: SLOW_NONE's note; was once per 10 s, a flat rate)

    # (MECHC19, AUDIT29 A29-1: gains) the worst-case pinnacle reads the lowest real boss's rate of each (gain_floor);
    # (ROLES8: PROTECT_AT_INFLICTER's note) a protective charm's trigger reads the boss that inflicts the ailment
    read = protect_read if PROTECT_AT_INFLICTER else boss_hits.gain_floor
    rows = tuple((a, *read(stats, ailment(a))) for a in ("Ignite", "Shock", "Freeze", "Bleed", "Poison"))
    if boss_hits.boss_name(stats) == bosses.WORST:
        return rows + (("Slow", *worst_slow(stats, slowed)),)
    return rows + (("Slow", *slowed(stats)),)  # (MECHC68, R68-4: a named boss reads its own, never a flat rate)


# Chill and Maim are Slows (MECHC68; RESEARCH68 R68-4, MEDIUM-HIGH: KeywordPopups Chill "an Ailment that Slows", Maim /
# Hinder / Temporal Chains "Slow"; 11 of the 12 pinnacle presets Chill, Maim or Slow you). The manager's ruling (26 Nov
# 18:53; the gain-side convention, a gain reads the least favourable boss): a request that NAMES a boss reads that boss's
# own Chills (its Cold hits of 30%+ of your Ailment Threshold), Maims and Slow skills (boss_hits.slow_rate: their rates
# from its skills), never a flat rate: a boss with none in the data reads 0 with a note (its ground / tar Slows, R68-4's
# Bodach and King, have no rate in the data: an UNDERCOUNT named). The default worst case reads 0 (the Arbiter of
# Divinity: no Slow found, R68-4 UNVERIFIED), with a row giving each pinnacle boss's own rate. Before: once per 10 s
# (BOSS_AILMENT_EVERY) wherever the data had no Slow, a flat rate. Maim was already in slow_rate (SLOW_SKILLS).
SLOW_NONE = ("no Cold hit Chills you and no Maim or Slow skill is in the data (its ground Slows, if any, have no rate: "
             "not counted): no source, 0 (R68-4; never a flat rate)")
SLOW_NONE_BOSS = "Arbiter of Divinity"


def worst_slow(stats: dict, slowed) -> tuple[float, str]:
    """(the worst case's Slows a second on you, how): the lowest real boss's (gain_floor), named the Arbiter of Divinity
    where it reads 0 (R68-4), with every real boss's own rate as the row (SLOW_NONE's note)."""
    from builder.search import boss_hits

    rate, how = boss_hits.gain_floor(stats, slowed)
    each = [(name, slowed(read)[0]) for name, read in boss_hits.real_readings(stats)]
    slowing = [(n, r) for n, r in each if r > 0]
    row = ("; row, the pinnacle bosses that Chill / Maim / Slow you, each at its own rate: "
           + (", ".join(f"{n} {r * 60:.1f} a minute" for n, r in slowing) or "none in the data"))
    if rate <= 0 and any(n == SLOW_NONE_BOSS and r <= 0 for n, r in each):
        how = (f"worst case: 0, the least favourable boss, the {SLOW_NONE_BOSS}: no Slow, Chill or Maim of it found "
               f"(R68-4, UNVERIFIED; the manager's ruling)")
    return rate, how + row


# Charm triggers other than a kill (MECHC2, FIX_QUEUE: each counted as firing whenever its charges allowed, whether or not
# the event can happen on a boss: an overcount). Every charm trigger in PoB's bases and ModCache (checked: "Used when"
# lines of Data/Bases/flask.lua and ModCache.lua; the uniques Beira's Anguish, Nascent Hope, Opportunity, Sanguis Heroum
# and The Black Cat use the same wordings) is one of these. Events per second on a lone boss:
# - "take <Type> damage from a Hit": the boss's hits that land, if its preset deals that type (PoB's <Type>EnemyDamage);
# - "become Cursed": none against a pinnacle boss (RESEARCH #33, boss-curses-player.md, MEDIUM-HIGH: no pinnacle boss
#   skill carries a curse stat; checked by the research there against every GrantedEffect and poe2db; RESEARCH39 R39-1,
#   HIGH: all 53 monster rows of the 13 presets, skills and mods);
# - "release a skill with Perfect Timing": the main skill's uses when it is a Perfect Timing skill, else the build's other
#   Perfect Timing skills' presses (MECHC12; before, one per models.PRESS_EVERY s, a flat guess): each on its cooldown,
#   else once per its duration, else at the rate the search chose for it (models.press_use_rate), else 0;
# - the boss's ailments, Stun and Slow on you ("become Ignited / Frozen / Shocked / Poisoned / Stunned", "start Bleeding",
#   "affected by a Slow"): only when the boss deals the damage type behind it (Fire, Cold, Lightning, Chaos, Physical; any
#   for Stun and Slow). Stun (MECHC16): the boss's hits that Light Stun you, from your Stun Threshold (Charges.stuns,
#   recovery.boss_stuns; Heavy Stuns from Stun buildup not added: a lower bound), no flat rate. Ignited, Shocked,
#   Frozen, Poisoned, Bleeding (MECHC17; before, one per BOSS_AILMENT_EVERY s): the boss's own rate of inflicting it on
#   the build after its Ailment Threshold and avoidance (Charges.ailments, boss_hits.ailment_rate), 0 with a note where no
#   boss skill inflicts it. Slow (MECHC18): the boss's new Chills on you (its Cold hits of at least 30% of your Ailment
#   Threshold) plus its Slow skills at their cooldowns (boss_hits.slow_rate, Charges.ailments' "Slow" row); only a boss
#   with neither (4 of the 12 real presets) keeps one per BOSS_AILMENT_EVERY s, at most one per landing hit (a flat rate where
#   the game decides it: LOW, named in the report for the manager).
#   (MECHC68, R68-4: no longer: such a boss reads 0 with a note, SLOW_NONE; the worst case worst_slow.)
BOSS_AILMENT_EVERY = 10.0
AILMENT_EVENT = {"ignited": "Ignite", "shocked": "Shock", "frozen": "Freeze", "poisoned": "Poison", "bleeding": "Bleed"}
TRIGGER_DAMAGE = {"ignited": "Fire", "frozen": "Cold", "shocked": "Lightning", "poisoned": "Chaos", "bleeding": "Physical",
                  "stunned": None, "slow": None}


# (MECHC15, AUDIT26: every release was counted as perfectly timed without saying so) the play-guide wording for it
PERFECT_EVERY = ("; every release counted as perfectly timed: play to release each one in the Perfect Timing window "
                 "(a play strategy, LOW: a missed window gives no charm use)")


# (MECHC48; COV50's 23:32 find, an OVERCOUNT before) A flask that "Cannot be Used manually" (Opportunity: "Used when you
# release a skill with Perfect Timing") is used by its trigger only, as a Charm is; before, the trigger cap was applied
# to Charms alone, so Opportunity ran at its charge rate in a build with no Perfect Timing skill. A flask WITHOUT that
# line can be drunk by hand too, so its trigger doesn't cap it. (checked: the game's stat local_flask_cannot_be_used_manually
# is on one Mods row, UniqueCannotDrinkFlaskManually1, game 26650308, Stats ids holding "manual" over Mods; PoB's uniques:
# Opportunity alone, Uniques/flask.lua 33)
NOT_MANUAL = re.compile(r"^\s*cannot be used manually\s*$", re.I | re.M)


def trigger_only(info: dict, raw: str) -> bool:
    """A charm, or a flask with "Cannot be Used manually": used by its "Used when" trigger alone."""
    return info.get("kind") == "Charm" or bool(NOT_MANUAL.search(raw or ""))


# (MECHC101; the manager 6 Dec 04:25 from RAMP17: an UNDERCOUNT) "Used when you become Cursed" fires from the curses the
# build lays on ITSELF, though no pinnacle boss curses you (R39-1): Soul Mantle's "Inflicts a random Curse on you when your
# Totems die" (recovery.soul_mantle: one curse a totem death, of five; a death whose curse is already on you makes you
# no NEWLY Cursed: deaths x e^(-deaths x 6 s / 5)) and your own curses reflected back to you ("Curses you inflict are
# reflected back to you", Atziri's Allure: conditions.reflected_curse_mods): each such curse becomes new on you once a
# recast, its share of the fight over its duration (models.CurseUse: share / duration; a refresh while it's still on you
# is not counted: the lower reading, MEDIUM-LOW). Immune to Curses: none. Set by Assumptions.models on build.self_curses
# (one block, before the first Charges.of), read here through Charges.of. What the Cleansing Charm's buff then does is
# UNVERIFIED (not read here).
def _curse_num(x) -> float:
    """(MECHC101) float(x), 0.0 when unreadable."""
    try:
        return float(x or 0.0)
    except (TypeError, ValueError):
        return 0.0


def self_curse_events(reflected: list, deaths: float, immune: bool,
                      seconds: float = 6.0, kinds: int = 5, item: str = "Soul Mantle") -> tuple[float, str]:
    """(new curses on you a second, how) from reflected CurseUse-like rows (name, share, duration) and Soul Mantle's
    totem deaths a second (self_curse_events' note). (ITEMS30) `item`: recovery.random_curses' name for what brings them."""
    source, events = item or "Soul Mantle", "totem deaths" if item in ("", "Soul Mantle") else "landings"
    import math

    if immune:
        return 0.0, "immune to Curses"
    rate, parts = 0.0, []
    for row in reflected or []:
        name, share, duration = (row.name, row.share, row.duration) if hasattr(row, "name") else row
        if _curse_num(share) > 0 and _curse_num(duration) > 0:
            each = _curse_num(share) / _curse_num(duration)
            rate += each
            parts.append(f"{name} reflected onto you once a recast, {each:.3f}/s")
    if deaths > 0:
        each = deaths * math.exp(-deaths * seconds / kinds)
        rate += each
        parts.append(f"{source}: a random curse at each of {deaths:.3f} {events} a second, {each:.3f}/s new "
                     f"(one of {kinds}, {seconds:g} s each: a curse already on you isn't new)")
    return rate, "; ".join(parts)


def perfect_timing_rates(build, gain: Charges, groups: list[int]) -> Charges:
    """`gain` with the Perfect Timing releases a second: the main skill's, and the other groups' presses (MECHC12). (ROLES18,
    A67-567, an OVERCOUNT) Both at what the build pays for: a release its Mana or Life doesn't cover uses no charm. PoB's
    Speed is the main skill's uses before its cost cap (models.main_paid_cut), and press_use_rate a side skill's asked
    ones (models.granted_use_rate). (AUDIT111's A67-574, an UNDERCOUNT) Both are read, trigger_rate adds them: the charm's
    text names no skill ("Used when you release a skill with Perfect Timing"), and the bridge's groups leave the main out.
    Before, a main skill with any paid release hid every side skill's."""
    from dataclasses import replace

    from builder.search import models

    if gain.perfect_main_rate > 0:
        gain = replace(gain, perfect_main_rate=gain.perfect_main_rate * models.main_paid_cut(build))
    if not groups:
        return gain
    choices, total, parts = models.press_choices(build), 0.0, []
    for rate in build.call("useRates", indices=sorted(set(groups)))["rates"]:
        uses, how, _ = models.granted_use_rate(rate, choices)
        total += uses
        parts.append(f"{rate.get('name')} {how}")
    return replace(gain, perfect_press_rate=total, perfect_press_how="; ".join(parts))


def trigger_rate(trigger: str, gain: Charges) -> tuple[float, str] | None:
    """own_trigger_rate, and (U454: RANDOM_CHARM's note) the uses your Deflected Hits give each charm."""
    got, more = own_trigger_rate(trigger, gain), float(getattr(gain, "random_charm", 0.0) or 0.0)
    if got is None or more <= 0:
        return got
    return got[0] + more, f"{got[1]}; and {more:.3f}/s as the random charm each time you Deflect a Hit"


def own_trigger_rate(trigger: str, gain: Charges) -> tuple[float, str] | None:
    """Events per second that can fire a charm's "Used when ..." trigger on a lone boss, and how; None when the text has no
    trigger this reads (its charges alone decide, as before)."""
    import re

    if KILL_TRIGGER in trigger.lower():  # (MISSING6, U89)
        rares = float(getattr(gain, "rare_kills", 0.0) or 0.0)
        return rares, f"{rares:.3f} Rare monsters killed a second"
    if gain.own_off and (off := next((g for raw, g in gain.own_off if raw == trigger), None)) is not None:
        got = own_trigger_rate(trigger, off)  # (MECHC88: OWN_OFF's note; `off` carries no own_off of its own)
        return got if got is None else (got[0], got[1] + OWN_OFF_MARK)
    text = trigger.lower()
    if m := re.search(r"used when you take (fire|cold|lightning|chaos|physical) damage from a hit", text):
        kind = m.group(1).capitalize()
        found = {t: (r, h) for t, r, h in gain.hit_gain}
        if kind in found:  # (MECHC19) the "when hit" pace; the worst case's lowest real boss
            return found[kind]
        if kind not in (gain.taken_types or gain.boss_types):  # (ROLES6: the type you take, after "taken as")
            return 0.0, f"the boss deals no {kind} damage"
        return gain.boss_hits, f"the boss's hits that land, {gain.boss_hits:.2f}/s ({kind} among the damage you take)"
    if "used when you become cursed" in text and gain.self_curses > 0:  # (MECHC101: self_curse_events' note)
        return gain.self_curses, (f"the curses you lay on yourself, {gain.self_curses:.3f} new curses a second "
                                  f"({gain.self_curses_how}); no pinnacle boss curses you (R39-1, HIGH)")
    if "used when you become cursed" in text:
        # (MECHC48, RESEARCH39 R39-1, HIGH on boss skills: none of the 13 presets' 53 monster rows' skills or mods curses
        # the player; Waystone "Players are periodically Cursed" and the Trial of Chaos mod: UNVERIFIED for pinnacle
        # arenas, left out. Your OWN reflected Curses (Shackles of the Wretched's "Curses you inflict are reflected back
        # to you") would trigger it at your curse rate: not counted, an UNDERCOUNT named)
        # (MECHC67, AUDIT40 A40-30, RESEARCH65 R65-19, MEDIUM-HIGH) The King in the Mists' two "Hex" skills
        # (EASVoodooKingHexNoMovementAllowed / NoStandingAllowed) apply "Ritual of Meditation" / "Ritual of Dance",
        # ordinary debuffs (buff category 2); every real Curse sits in category 5 (13, none his): not Curses
        return 0.0, ("no pinnacle boss curses you (R39-1: none of the 13 presets' 53 monster rows' skills or mods "
                     "curses the player, HIGH; the King in the Mists' 'Hex' is a debuff, not a Curse: R65-19, MEDIUM-HIGH); "
                     "your own reflected Curses (Shackles of the Wretched) not counted: an "
                     "UNDERCOUNT named; map / Trial curse mods left out (UNVERIFIED for pinnacle arenas)")
    if "perfect timing" in text and "used when" in text:
        own, side = max(gain.perfect_main_rate, 0.0), max(gain.perfect_press_rate, 0.0)
        if own + side > 0:  # (A67-574: the main skill's releases and the side skills', added)
            said = [f"the main skill's Perfect Timing releases, {own:.2f}/s"] if own > 0 else []
            if side > 0:
                said.append(f"the build's {'other ' if own > 0 else ''}Perfect Timing skills pressed {side:.2f}/s "
                            f"({gain.perfect_press_how})")
            return own + side, " and ".join(said) + PERFECT_EVERY
        if gain.perfect_skills > 0:
            return 0.0, ("a Perfect Timing skill with no cooldown or duration and no press rate chosen by the search: no "
                         "source, 0" + (f" ({gain.perfect_press_how})" if gain.perfect_press_how else ""))
        return 0.0, "no Perfect Timing skill in the build"
    m = re.search(r"used when you (?:become (ignited|frozen|shocked|poisoned|stunned)|start (bleeding)|are affected by a (slow))",
                  text)
    if m is None:
        return None
    event = next(g for g in m.groups() if g)
    kind = TRIGGER_DAMAGE[event]
    # (ROLES6, THE USER 17 Dec: "my lightning and chaos charms go off when I get hit with physical because of the chaos
    # resist ascendancy node and my lightning coil chestpiece"; an UNDERCOUNT) the gate reads the types you TAKE after
    # your "taken as" lines (taken_types), as the ailment rate below already does (boss_hits.kind_hit, MECHD33): before,
    # a boss with no Lightning of its own zeroed "Used when you become Shocked" though its Physical reaches you as Lightning
    if kind is not None and kind not in (gain.taken_types or gain.boss_types):
        return 0.0, f"the boss deals no {kind} damage to make you {event} (none reaches you as {kind} either)"
    if event == "stunned":  # (MECHC16: the build's own Light Stuns from the boss's hits, no flat rate; none, 0)
        # (MECHC86: bridge.stunAvoidWithoutCharms' note) read without the Stun immunity a charm grants (its own included:
        # it is used when you ARE Stunned, then makes you immune); another charm's immunity overlapping it isn't taken
        # off (each charm read alone: the upper reading of a second Stone Charm's uses, LOW)
        stuns, how = gain.charm_stuns if gain.charm_stuns is not None else (gain.stuns, gain.stuns_how)
        mark = " (without your charms' Stun immunity)" if gain.charm_stuns is not None else ""
        if stuns > 0:
            return stuns, f"the boss's hits that Light Stun you{mark}: {how}"
        return 0.0, f"the boss never Stuns you{mark} ({how or 'no Stun data'}): no source, 0"
    if event in AILMENT_EVENT:  # (MECHC17) the boss's own rate of inflicting it on the build
        found = {a: (r, h) for a, r, h in gain.ailments}
        rate, how = found.get(AILMENT_EVENT[event], (0.0, "no boss ailment data read: no source, 0"))
        return rate, f"the boss {'makes you ' + event.capitalize() if event != 'bleeding' else 'starts you Bleeding'}: {how}"
    if event == "slow":  # (MECHC18) the boss's Chills and Slow skills on the build, where the data gives them
        found = {a: (r, h) for a, r, h in gain.ailments}
        if "Slow" in found:
            rate, how = found["Slow"]
            return rate, f"the boss Slows you: {how}" + ("" if rate > 0 else ": no source, 0")
        return 0.0, "no boss Slow data read (no boss hit lands): no source, 0 (R68-4; never a flat rate)"
    rate = min(1 / BOSS_AILMENT_EVERY, gain.boss_hits)
    return rate, (f"you {'are ' if event != 'slow' else ''}{event} by the boss once per {BOSS_AILMENT_EVERY:g} s assumed "
                  "(LOW: how often a boss does it no data gives: it has no Cold hit or Slow skill found)")


# (MECHC89; MECHC88's find, RESEARCH87 R87-2 (a): a charm still in effect is NOT used again or refreshed, MEDIUM-HIGH;
# R26-5) WASTED: a charm's trigger events that land while its own effect is up do nothing, so a charm fired by events at
# random times (the boss's hits, Stuns, ailments and Slows on you) is used r / (1 + r d) times a second (r its events a
# second, d its effect; the next use waits for the first event after the effect ends: a renewal with dead time d), not
# min(r, 1 / d). Its uptime is then r d / (1 + r d): For Utopia's cycle as R87-2 describes it (a Stun lands -> the charm
# fires -> no Stuns meanwhile -> the next Stun at the build's rate without the charm). Before, min(1, r d): an OVERCOUNT
# of every such charm (r d = 1: 50%, not 100%; r d = 3: 75%, not 100%). Charges still cap the uses (min with the charge
# pace: a charm's spare charges carry over between uses, the upper reading of a charge-limited charm, MEDIUM). Events at a
# steady pace (Perfect Timing releases: the main skill's own rate) keep min(r, 1 / d) (each next one lands within a
# release of the effect's end). Life / Mana flasks are untouched (their uses queue, A5-6). POE2_CHARM_WASTED=0: as before.
WASTED = os.environ.get("POE2_CHARM_WASTED", "1") != "0"


def trigger_uses(info: dict, trigger: str, gain: Charges) -> tuple[float, str] | None:
    """(uses a second its trigger allows, how) for a flask / charm used by its trigger (trigger_rate's events), with a
    charm's events during its own effect wasted (WASTED's note); None when the trigger isn't read."""
    event = trigger_rate(trigger, gain)
    length = duration(info, gain)
    if (event is not None and info.get("kind") == "Charm" and length > 0 and event[0] > 0
            and "perfect timing" in trigger.lower()):
        # (MECHC90: AUDIT58 A58-3) the build's own steady releases: SCHEDULED events, so min(r, 1 / d) (the next lands
        # within a release of the effect's end), not the random-times rate
        return event[0], event[1] + " (scheduled events, the main skill's own release cadence: min(r, 1 / d); A58-3)"
    if (event is None or not WASTED or info.get("kind") != "Charm" or length <= 0 or event[0] <= 0
            or "perfect timing" in trigger.lower()):
        return event
    rate = event[0]
    uses = rate / (1 + rate * length)
    # (MECHC90: AUDIT58 A58-3, MEDIUM) r / (1 + r d) is exact for events at RANDOM times (a Poisson stream); every
    # trigger read here but Perfect Timing is the boss's: its landed hits, and the Stuns / ailments / Slows they bring,
    # thinned by your dodge, evasion, block and the Stun / ailment chance: random, not a beat the build sets. Were they a
    # fixed beat, each next event would land as the effect ends: min(r, 1 / d), the upper reading (a row)
    beat = min(rate, 1 / length)
    return uses, (event[1] + f"; the ones landing during its own {length:.1f} s effect wasted (a charm in effect is "
                  f"not used again or refreshed: R87-2, MEDIUM-HIGH; events at random times: the boss's landed hits "
                  f"and what they bring, thinned by your avoidance and the chance, A58-3 MEDIUM): {rate:.3f} / (1 + "
                  f"{rate:.3f} x {length:.1f}) = {uses:.3f} uses/s (row: on a fixed beat, min(r, 1 / d) = {beat:.3f})")


def erlang_loss(servers: int, load: float) -> float:
    """The share of events that find every one of `servers` busy (Erlang's B: Poisson events, any holding time)."""
    lost = 1.0
    for k in range(1, servers + 1):
        lost = load * lost / (k + load * lost)
    return lost


def same_kind_note(build, gain: Charges) -> list[dict]:
    """(MECHC89; RESEARCH87 R87-2 (b), MEDIUM) The row for two or more usable charms of the same kind (taken as the same
    "Used when ..." trigger: a base and its uniques share their base's trigger, MEDIUM; whether For Utopia counts as a
    plain Stone Charm's kind is R87-2's MEDIUM) fired by events at random times: one event fires one of them, so they
    share the events (each counted alone in the headline: the upper reading). Shared: the charms as servers of one loss
    system, events lost only when every one is in effect (Erlang's B at load r x their mean effect), the uses split evenly
    and each capped at its charges. [] with no such pair."""
    equipped = getattr(build, "equipped", None) or {}
    options = [o for slot in CHARM_SLOTS[:max(gain.charm_limit, 0)] if (o := equipped.get(slot)) is not None]
    if len(options) < 2:
        return []
    infos = build.call("flaskData", raws=[o.raw for o in options])["results"]
    kinds: dict[str, list] = {}
    said: dict[str, str] = {}
    for option, info in zip(options, infos):
        trigger = next((line.strip() for line in option.raw.splitlines() if line.strip().lower().startswith("used when")),
                       "")
        if (info or {}).get("kind") == "Charm" and trigger and "perfect timing" not in trigger.lower():
            kinds.setdefault(trigger.lower(), []).append((option, info))
            said[trigger.lower()] = trigger
    rows = []
    for trigger, group in kinds.items():
        if len(group) < 2 or (event := trigger_rate(group[0][0].raw, gain)) is None or event[0] <= 0:
            continue
        rate = event[0]
        lengths = [duration(info, gain) for _, info in group]
        load = rate * sum(lengths) / len(lengths)
        each = rate * (1 - erlang_loss(len(group), load)) / len(group)
        parts, alone_parts = [], []
        for (option, info), length in zip(group, lengths):
            used = charges_per_use(info, gain)
            paced = drink_charges(info, gain, None) / used if used > 0 and not gain.charms_free else math.inf
            alone = uptime(info, gain, None, option.raw)
            shared = min(1.0, min(each, paced) * length)
            parts.append(f"{option.name} {shared:.1%}")
            alone_parts.append(f"{option.name} {alone:.1%}")
        rows.append({
            "label": "Charms of the same kind share their trigger*",
            "value": "; ".join(parts),
            "basis": (f"{len(group)} charms used by '{said[trigger]}' "
                      f"({event[1]}): one event fires one of them (R87-2 (b), MEDIUM; no shared cooldown found), so "
                      f"together they're used {rate * (1 - erlang_loss(len(group), load)):.3f} times a second (events "
                      f"lost only while all {len(group)} are in effect: Erlang's B at {load:.2f}), {each:.3f} each; "
                      f"the headline reads each alone at the whole event rate (the upper reading): {'; '.join(alone_parts)}"),
            "confidence": "MEDIUM (R87-2 (b)); whether a unique counts as its base's kind: MEDIUM",
            "play": ""})
    return rows


# Wildwood's Gifts' Ancient Blooms (MECHC7; RESEARCH19 #105, wildwood-gifts-flask-charges.md). KeywordPopups AncientBlooms:
# "Ancient Blooms are Remnants that grant the following bonuses when collected: Vivid Blooms grant 5 Charges to all of your
# Charms; Primal Blooms grant 5 Charges to all of your Mana Flasks; Wild Blooms grant 5 Charges to all of your Life Flasks"
# (HIGH; the skill's ancient_gifts_*_charges_restored 5). One Bloom per breach_flame_spawn_rate_ms (1.4 s at level 1,
# 1.21 s at 20; PoB's level stats via bridge.chargeGain). Which kind each Bloom is: no source gives the split, a third
# each (LOW-MEDIUM, UNVERIFIED). (MECHC64: only the share collected, assumptions.bloom_collected, R61-1; before, every Bloom collected; it clashes
# with standing still, labelled there). Whether "Ancient Blooms have N% increased effect" (remnant_effect_+%, 100 at level
# 20) scales the 5: UNVERIFIED, leaning yes (RESEARCH26 R26-45 (c), MEDIUM-LOW: the game keeps
# virtual_ancient_gifts_*_charges_restored beside the base 5s, and virtual stats hold values after modifiers; the code
# already scales Into the Breach's Flames by Remnant effect): the headline counts 5 (the lower reading), bloom_note
# gives the higher. The kind split: no source (R26-45 (c), LOW).
# Charges a Bloom gives go to every flask of that kind; generation modifiers ("increased Flask Charges gained") taken to
# apply (MEDIUM: they are charges gained).
BLOOM_KIND_SHARE = 1 / 3
# (MECHC61; MECHC60's lead, the manager's LOW item: an UNDERCOUNT of flask / charm charges) "Ancient Blooms are Remnants"
# (KeywordPopups AncientBlooms), so the build's Remnant multiplier reaches them as it reaches Into the Breach's Flames
# and the Life / Mana Remnants: "N% chance to create an additional Remnant" (the passives' and Soul Core's lines,
# remnant_multiplier, with "reappear once" and the double pickups) and Harmonic Remnants II's chance on the supported
# Wildwood's Gifts (chance_%_to_create_additional_remnant, assumptions.support_remnant_scale: the same stat, adding to
# the lines' chance). Before, the bridge's rate (one Bloom per breach_flame_spawn_rate_ms) stood alone. MEDIUM (each extra
# Remnant taken as collected, as the other Remnant readers).
WILDWOOD = "Wildwood's Gifts"


def bloom_remnants(build, gain: "Charges", texts: list[str]) -> "Charges":
    """(MECHC61: BLOOM_REMNANTS' note) `gain` with its Bloom rate x the build's Remnant multiplier and Wildwood's Gifts'
    supports' additional-Remnant scale."""
    from dataclasses import replace

    from builder.search import assumptions

    if WILDWOOD in assumptions.selfless_of(build):  # (MECHR67, D71: as Life Remnants ask; an OVERCOUNT before)
        return replace(gain, bloom_rate=0.0, bloom_how="Selfless Remnants: its Blooms refill your allies' flasks, not yours")
    multiplier, how = assumptions.remnant_multiplier(texts)
    chance = assumptions.additional_remnant_chance(texts)
    skills = build.call("activeSkills", supportStats=[assumptions.EXTRA_REMNANT_STAT, "remnant_pickup_range_+%"])["skills"]
    scale, support = assumptions.support_remnant_scale(skills, WILDWOOD, chance)
    # (MECHC64, R61-1) only the Blooms the build collects: they land anywhere within 8.5 m of you (assumptions.bloom_collected)
    collected, collected_how = assumptions.bloom_collected(build, skills, texts)
    from builder.search import r10_models10  # (ITEMS13: Powertread's Power Charge Remnants instead)

    keep, keep_how = r10_models10.typed_remnant_keep(texts)
    if keep < 1.0:
        collected, collected_how = collected * keep, f"{collected_how}; {keep_how}"
    parts = ([how] if how else []) + ([f"+{support:.0%} more from Harmonic Remnants II on Wildwood's Gifts"]
                                      if support > 0 else [])
    return replace(gain, bloom_rate=gain.bloom_rate * multiplier * scale * collected,
                   bloom_how=(f"x{multiplier * scale:.2f} as Remnants ({', '.join(parts)}; MEDIUM), " if parts else "")
                   + collected_how)


def bloom_fields(blooms: dict) -> dict:
    return {"bloom_rate": float(blooms.get("rate") or 0.0), "bloom_life": float(blooms.get("life") or 0.0),
            "bloom_mana": float(blooms.get("mana") or 0.0), "bloom_charm": float(blooms.get("charm") or 0.0),
            "bloom_effect": float(blooms.get("effect") or 0.0)}


def bloom_charges(gain: Charges, kind: str | None, effect: bool = False) -> float:
    """Charges per second Ancient Blooms give one flask (kind "Life" / "Mana") or charm ("Charm"); with `effect`, scaled by
    the Blooms' increased effect (the upper reading)."""
    each = {"Life": gain.bloom_life, "Mana": gain.bloom_mana, "Charm": gain.bloom_charm}.get(kind or "", 0.0)
    scale = 1 + gain.bloom_effect / 100 if effect else 1.0
    return gain.bloom_rate * BLOOM_KIND_SHARE * each * scale


def bloom_note(gain: Charges) -> str:
    if gain.bloom_rate <= 0:
        return f"Wildwood's Gifts: {gain.bloom_how}" if gain.bloom_how.startswith("Selfless") else ""
    return (f"Wildwood's Gifts: {gain.bloom_rate:.2f} Ancient Blooms/s"
            + (f" ({gain.bloom_how})" if gain.bloom_how else "") + ", a third of them each kind (LOW-MEDIUM), "
            f"{gain.bloom_mana:g} charges each: {bloom_charges(gain, 'Mana'):.2f} charges/s to each Mana Flask, "
            f"{bloom_charges(gain, 'Life'):.2f} to each Life Flask, {bloom_charges(gain, 'Charm'):.2f} to each Charm, "
            f"{bloom_charges(gain, 'Mana', True):.2f} each if their "
            f"{gain.bloom_effect:g}% increased effect scales the charges (UNVERIFIED, leaning yes, MEDIUM-LOW: not counted)")


# Flask and charm charges from corpses (MECHC62; COV57's offence ranking rows 94 / 183 / 184, example builds 20 / 05; an
# UNDERCOUNT of flask / charm charges where the boss preset's adds leave corpses). Game wording (PoB's copies of game
# 26650308's descriptions): Devour's quality "{0}% chance to gain Flask and Charm charges as though killing the enemy on
# Corpse consumption" (wyvern_devour_flask_charm_charge_gain_chance_%, 2.5 a quality point: PoB act_str.lua 3697) and
# Gorge's "Supported Skills grant {0} Life Flask Charges / Mana Flask Charges for each Corpse Consumed"
# (SupportGorgePlayer: support_grants_X_life / mana_flask_charges_on_using_corpse, 10 each). Carriers (checked: each
# stat over every table of game 26650308: Gorge's stat set alone for the two; Devour's quality row in PoB, none in the
# game's Mods / PassiveSkills); PoB reads none (no Modules or SkillStatMap entry). The corpses: the preset's add kills'
# (bosses.kill_stats; a lone boss leaves none, and then nothing is read), split over the build's corpse users by what
# each asks (its uses a second x the corpses a use: Devour 1 + 2 nearby, models.DEVOUR_CORPSES_A_USE; other corpse
# skills one, MEDIUM-LOW), Sacrifice's undead minions not counted here (a lower reading). Devour's share x its chance
# becomes extra kills for kill_charges (every flask and charm, the adds taken as Normal with Power 1, as kill_charges);
# a Gorge-supported skill's share x 10 goes to the Life and Mana flasks, before "increased Flask Charges gained"
# (MEDIUM: they are charges gained).
DEVOUR_SKILL, GORGE = "Devour", "Gorge"
DEVOUR_FLASK_STAT = "wyvern_devour_flask_charm_charge_gain_chance_%"
GORGE_STATS = {"Life": "support_grants_X_life_flask_charges_on_using_corpse",
               "Mana": "support_grants_X_mana_flask_charges_on_using_corpse"}


def corpse_flask_charges(build, gain: "Charges") -> "Charges":
    """(MECHC62: CORPSE_CHARGES' note) `gain` with Devour's quality and Gorge's corpse charges."""
    from dataclasses import replace

    from builder.search import models

    listing = getattr(build, "groups", None)
    if not callable(listing) or getattr(build, "ctx", None) is None:  # (a stand-in build without its groups)
        return gain
    groups = [g for g in listing() if g.get("enabled", True)]
    named = {n["name"] for g in groups for n in g.get("gems") or [] if n.get("enabled", True)}
    if DEVOUR_SKILL not in named and GORGE not in named:
        return gain
    gems = getattr(build.ctx, "all_gems", None) or build.ctx.gems
    users: list[tuple[int, str, float]] = []  # (group, skill, corpses it asks a second)
    for g in groups:
        for skill in g.get("skills") or []:
            name = skill.get("name")
            types = set((gems.get(name) or {}).get("skillTypes") or [])
            if not name or not models.CORPSE_TYPES & types:  # (the game's corpse skill types: models' note)
                continue
            rate = next(iter(build.call("useRates", indices=[g["index"]], actives=[name])["rates"]), {}) or {}
            a_use = models.DEVOUR_CORPSES_A_USE if name == DEVOUR_SKILL else 1.0
            users.append((g["index"], name, models.number(rate.get("speed")) * a_use))
    asked = sum(u for _, _, u in users)
    if asked <= 0:
        return gain
    taken = min(gain.add_kills, asked)
    raw = build.call("activeSkills", levelStats=[DEVOUR_SKILL] if DEVOUR_SKILL in named else [],
                     supportStats=list(GORGE_STATS.values()))["skills"]
    kills, life, mana, parts = 0.0, 0.0, 0.0, []
    for index, name, want in users:
        share = taken * want / asked
        found = [s for s in raw if s.get("name") == name and s.get("group") == index and not s.get("disabled")]
        if name == DEVOUR_SKILL:
            chance = max((models.number((s.get("levelStats") or {}).get(DEVOUR_FLASK_STAT)) for s in found), default=0.0)
            if chance > 0:
                kills += share * min(chance, 100.0) / 100
                parts.append(f"Devour {share:.3f} corpses/s x {chance:g}% (its quality) as kills")
        each = {p: max((models.number((s.get("supportStats") or {}).get(stat)) for s in found), default=0.0)
                for p, stat in GORGE_STATS.items()}
        if each["Life"] > 0 or each["Mana"] > 0:
            life += share * each["Life"]
            mana += share * each["Mana"]
            parts.append(f"Gorge on {name}: {share:.3f} corpses/s x {each['Life']:g} Life / {each['Mana']:g} Mana Flask "
                         "charges")
    if not parts:
        return gain
    return replace(gain, corpse_kills=kills, gorge_life=life, gorge_mana=mana,
                   corpse_how=(f"{'; '.join(parts)} (the preset's {gain.add_kills:.3f} add corpses a second, "
                               f"{taken:.3f} taken, split over the corpse skills by the {asked:.2f}/s they ask; MEDIUM)"))


# Charges from kills (MECHC9, AUDIT23 A23-4; before, none: "nothing dies"). The game files' KeywordPopups (build
# 26476662): "Flask": "[Rarity|Normal] enemies grant Flask charges equal to half their [Power], [Rarity|Magic] enemies
# ... equal to their [Power], [Rarity|Rare] and [Rarity|Unique] ... twice their [Power]"; "Charm": "Charm charges can be
# regained by killing monsters, granting charges equal to half of the monster's [Power]". The boss preset's adds
# (Charges.add_kills) are taken as Normal with Power models.ADD_POWER (1: KeywordPopups Power, "An average monster has a
# Power of 1"; UNVERIFIED, LOW: their rarity and Power aren't in the presets): half a charge each, for flasks and charms,
# before "increased Flask / Charm Charges gained". Your own minions aren't enemies or monsters you kill for charges (the
# popups' "killing enemies"), so they give none.
KILL_CHARGES_NORMAL = 0.5  # charges per kill of a Normal enemy, per Power (flasks and charms alike)


def kill_charges(gain: Charges, pool: str | None = None) -> float:
    """Flask (or charm) charges per second from the boss's adds the build kills; `pool` ("Life" / "Mana" / "Charm")
    takes the Bounty supports' more on the add kills (BOUNTY_STATS; Devour's corpses aren't kills by the skill's hits)."""
    from builder.search.models import ADD_POWER

    more = {"Life": gain.kill_more_life, "Mana": gain.kill_more_mana, "Charm": gain.kill_more_charm}.get(pool, 0.0)
    # (RECHECK4, AUDIT80 A80-10: 1.0 Bounty's flat charges were added here too, through bounty_flat, AND by
    # bounty_charges into gain.bounty: 30 a kill. They come only from bounty_charges now.)
    return (gain.add_kills * (1 + more / 100) + gain.corpse_kills) * KILL_CHARGES_NORMAL * ADD_POWER


# (MECHD22; MECHC9's open UNDERCOUNT, the manager 9 Dec 01:37) Bounty I / II, Charm / Life / Mana Bounty: "Enemies killed
# by Hits from Supported Skills grant N% more Charm charges / Life Flask Charges / Mana Flask Charges" (SupportBountyPlayer
# 50/50/50, ...Two 100/100/100, the three single-pool ones 100; PoB reads none: ledger supports-bounty-kill-charges). A
# lone boss gives no kill charges to multiply; on the add presets (the King in the Mists' totems, Atziri's cultists) the
# adds are taken as killed by the main skill (as kill_rate / the Cull readers), so the more is the main skill's supports'
# (MOOT, RESEARCH102 R102-17, HIGH: all five are one support family, SupportGems.Family 'Bounty', and two of one family
# on one skill is 'an invalid Support Gem combination', 1.0.0 line 1246; PoB CalcSetup 601 supersedes the second, and the
# bridge sums the applied effectList only, so one Bounty's more is read). Supported side skills killing adds aren't traced (0, an undercount, said).
BOUNTY_STATS = {"Charm": "support_charm_charges_gained_+%_final_from_killing_blow",
                "Life": "support_life_flask_charges_gained_+%_final_from_killing_blow",
                "Mana": "support_mana_flask_charges_gained_+%_final_from_killing_blow"}


# (MECHD30; AUDIT66 A66-56, an OVER and an UNDER under 1.0) 1.0.0 line 1191: "Bounty: Has been reworked, it now grants
# Gain 5 Life Flask, Mana Flask and Charm Charges when you kill an enemy with Supported Skills, and Gain 10 Life Flask,
# Mana Flask and Charm Charges 4 seconds after you kill an enemy with Supported Skills"; line 1192: "Bounty II: Can no
# longer be obtained". PoB's data is 0.5's (Bounty I's 50% more stats), so under rules10.on() a main group holding Bounty
# (I) or Bounty II reads NO more and BOUNTY_10_FLAT charges per add kill in each of the three pools (the 10 come 4 s
# later: lost only for the last 4 s of a fight, not taken off, LOW). Bounty II takes nothing at 1.0 (UNVERIFIED whether
# a socketed old copy keeps its 0.5 stats; row: its 0.5 100% more). The flat charges go through "increased Flask / Charm
# Charges gained" as the kill charges do (UNVERIFIED, MEDIUM-LOW). Charm / Life / Mana Bounty aren't in the 1.0 notes:
# they stand (checked: 1.0.0.md 'Bounty' lines 739-740 Primal Bounty, 1191-1192 only). One Bounty-family support per
# skill (R102-17), so a group with the reworked Bounty has no other Bounty more.
# (RECHECK4, 11 Dec, the 1.0 files: MECHD22's Bounty II line, DIFFERENT) SupportBountyPlayerTwo still carries
# support_life_flask_charges_gained_+%_final_from_killing_blow / _mana_ / _charm_ 100 ("Enemies killed by Hits from
# Supported Skills grant 100% more Life Flask Charges", snapshot-27312575); only SupportBountyPlayer (Bounty / Bounty I)
# was reworked (gain_X_flask_and_charm_charges_on_kill 5, ..._after_4_seconds_after_on_kill 10: CONFIRMED). So Bounty II
# keeps its 100% more (PoB's data, the 0.5 path) and gets no flat charges.
BOUNTY_10_NAMES = {"Bounty", "Bounty I"}
BOUNTY_10_FLAT = 5.0 + 10.0


def bounty_10(build) -> tuple[str | None, float]:
    """(the 1.0-reworked Bounty gem in the main group, or None; its flat charges per kill per pool) under rules10.on()."""
    from builder import rules10

    if not rules10.on():
        return None, 0.0
    group = build.main_group() if hasattr(build, "main_group") else None
    names = [g.get("name") for g in (group or {}).get("gems") or []
             if g.get("support") and g.get("enabled", True) and g.get("name") in BOUNTY_10_NAMES]
    if not names:
        return None, 0.0
    return names[0], BOUNTY_10_FLAT


def bounty_kill_more(build, gain: Charges) -> Charges:
    """`gain` with kill_more_* from the main skill's Bounty supports (BOUNTY_STATS' note); under 1.0, the reworked
    Bounty's flat charges instead (BOUNTY_10's note)."""
    from dataclasses import replace

    from builder.search.conditions import main_entry

    reworked, _ = bounty_10(build)
    if reworked is not None:  # (RECHECK4, AUDIT80 A80-10: the flat 15 a kill is bounty_charges' alone, one path)
        return replace(gain, kill_more_life=0.0, kill_more_mana=0.0, kill_more_charm=0.0)
    rows = build.call("activeSkills", levelStats=[gain.main_skill], supportStats=list(BOUNTY_STATS.values()))["skills"]
    sup = main_entry(build, gain.main_skill, rows).get("supportStats") or {}
    more = {pool: max(float(sup.get(stat) or 0.0), 0.0) for pool, stat in BOUNTY_STATS.items()}
    if not any(more.values()):
        return gain
    return replace(gain, kill_more_life=more["Life"], kill_more_mana=more["Mana"], kill_more_charm=more["Charm"])


LETHAL_DRAW = re.compile(r"bow attacks consume (\d+(?:\.\d+)?)% of your maximum life flask charges if possible", re.I)


def _texts(build) -> list[str]:
    cached = getattr(build, "_build_texts", None)  # (state.Build's per-commit cache)
    # (MECHC103: .get, so a stand-in build without sourceLines reads no lines, as before ea7ac3664's Briskwrap call;
    # MECHCB1's routed test_models failure)
    return cached() if callable(cached) else [line["text"] for line in (build.call("sourceLines") or {}).get("lines") or []]


def drink_charges(info: dict, gain: Charges, pool: str | None) -> float:
    """Charges a second left for drinking the flask: what unfed_charges leaves, less what Ambrosia / Concoct eat (U612)."""
    return max(unfed_charges(info, gain, pool) - sum(rate for of, rate in gain.fed if of == pool), 0.0)


def unfed_charges(info: dict, gain: Charges, pool: str | None) -> float:
    """charges_per_second less what The Lethal Draw's Bow Attacks consume
    from the Life flask first (MECHC27; COV31's G4-1: its damage, assumptions.lethal_draw_share, and drinking the flask
    both counted the same charges, a double credit). It consumes "if possible" on every Bow Attack, so it takes the
    charges as they come: min(made, attacks x N% x the flask's maximum charges)."""
    made = charges_per_second(info, gain, pool)
    if pool == "Mana" and gain.grenade_charges > 0:  # (A66-28: Trarthan's grenades take theirs first, as many as come)
        return max(made - gain.grenade_charges * max(gain.main_rate, 0.0), 0.0)
    if pool != "Life" or gain.lethal_pct <= 0 or gain.bow_attacks <= 0:
        return made
    return max(made - gain.bow_attacks * gain.lethal_pct / 100 * float(info.get("chargesMax") or 0.0), 0.0)


def charges_per_second(info: dict, gain: Charges, pool: str | None) -> float:
    """Charges an item gains per second: generated, and from the boss's adds killed (kill_charges)."""
    kills = (kill_charges(gain, "Charm" if info.get("kind") == "Charm" else pool)
             if gain.add_kills > 0 or gain.corpse_kills > 0 else 0.0)
    if info.get("kind") == "Charm":
        generated, inc, granted = ((gain.charm + info.get("gainBase", 0) + bloom_charges(gain, "Charm") + kills
                                    + gain.bounty) * gain.charm_gain_more, gain.charm_gain_inc, gain.granted_charm)
    else:
        specific = (gain.life_flask + gain.gorge_life if pool == "Life" else gain.mana_flask + gain.gorge_mana
                    if pool == "Mana" else 0.0)
        # (MECHC5, A14-2: "Gain a Flask Charge when you deal a Critical Hit" gives each flask a charge, at the main skill's
        # crits per second; PoB's own reading, CalcPerform's FlaskChargeOnCritChance, counted only in its flask outputs)
        on_crit = min(gain.flask_on_crit, 100) / 100 * gain.crit_rate
        bounty = gain.bounty if pool in ("Life", "Mana") else 0.0  # (MECHC103, R101-38: raised like the rest)
        generated, inc = (gain.flask + specific + on_crit + info.get("gainBase", 0) + bloom_charges(gain, pool) + kills
                          + bounty, gain.flask_gain_inc)
        # (POBAFIX3, ranks 385 / 421: Charges.life_gain_inc's note) "increased Life / Mana Flask Charges gained", added to
        # the global and the flask's own increase as PoB's tooltip sums them (ItemsTab 4317-4323)
        inc += gain.life_gain_inc if pool == "Life" else gain.mana_gain_inc if pool == "Mana" else 0.0
        granted = gain.granted_life if pool == "Life" else 0.0
        granted += kills * gain.alert_kill_inc / 100 * info.get("gainMod", 1)  # (MISSING8 22: Eye for Trouble)
        if pool == "Life" and gain.spent_charges > 0:  # (MECHC86: SPENT_LIFE_CHARGES' note) the surplus over the buff's need
            scaled = gain.spent_charges * (1 + (inc + info.get("gainInc", 0)) / 100) * info.get("gainMod", 1)
            granted += max(0.0, scaled - gain.spent_need)
    rate = max(0.0, generated * (1 + (inc + info.get("gainInc", 0)) / 100) * info.get("gainMod", 1) + granted
               + stock_charges(info, gain))
    if pool == "Mana" and info.get("kind") != "Charm" and gain.vile_burst > 0 and gain.vile_every > 0:
        rate += vile_flask_rate(info, gain)  # (ITEMS12: VILE_POWER's note)
    if pool == "Mana" and info.get("kind") != "Charm" and gain.mana_low_charges > 0:
        from builder.search import r10_models10  # (R10 MODEL12: 1.0's Mana Flask charges while under 10)

        rate = r10_models10.low_charge_rate(rate, charges_per_use(info, gain), gain.mana_low_charges, gain.mana_low_below)
    return rate


# Sanguine Tides (MECHC86; the manager's 2 Dec 12:29 ruling 3: an UNDERCOUNT for a Blood Mage paying Life costs): "Gain 1
# Life Flask Charge per 2% Life spent" (AscendancyWitch2Notable9, stat gain_X_life_flask_charges_per_4%_life_spent; 0.5.0's
# patch notes: per 2%, previously 4%; PoB parses it only with leftover text, so never applies it). Its other lines spend the
# same charges: "On Hitting an Enemy while a Life Flask is at full Charges, 40% of its Charges are consumed", 1% of damage as
# Physical for 5 s per charge (models.sanguine_model, which takes every charge as consumed). The buff refreshes rather than
# stacks (R26-28), so it holds its full value while a full flask is reached at least once per its 5 s: it needs 40% x the
# flask's maximum charges per 5 s; charges made faster than that can be DRUNK without lowering it (the player drinks the
# surplus and keeps the refills within 5 s). Before, those charges went nowhere: the Life flask ran on its stock alone. The
# rate is the build's own: PoB's LifePerSecondCost (the MAIN skill's Life cost a second, as sanguine_model) over maximum
# Life. The same notable's "Flasks do not recover Life" (life_flask_blocked) leaves the uses their effects (Blood of the
# Warrior's Rage, "during Life Flask effect" lines), no recovery.
# (checked: Stats ids holding "life_flask_charge" + "spent": gain_X_life_flask_charges_per_4%_life_spent only, its one row
# PassiveSkills AscendancyWitch2Notable9, no Mods / GrantedEffectStatSets row, game 26650308; PoB ModCache: Sanguine Tides'
# texts only; patch notes 0.3.0 / 0.5.0.) GAPS (labelled): other skills' Life costs (PoB's figure is the main skill's); Life
# spent on non-skill costs; "Buffs on you expire slower" lengthening the 5 s (sanguine_model reads it; here the 5 s from
# the line: the lower surplus).
# (MECHC103, R10; MECHCB1's routed item, 1.0.0 line 749: Sanguine Tides is reworked into Blood Reservoir, MECHCB1's
# 745bce65d turns models.sanguine_model off under 1.0) Its flask side under 1.0: spent_life_charges returns None (its
# "Gain 1 Life Flask Charge per 2% Life spent" is on that node only: checked in the note above), and the bridge's
# "Flasks do not recover Life" block is lifted when the node is its only source (sanguine_only_block: the same line on
# the unique mod UniqueLifeFlaskNoRecovery1 keeps blocking). 0.5 rules: unchanged.
SANGUINE_NODE_SOURCE = "passive:Sanguine Tides"
NO_LIFE_RECOVERY = re.compile(r"^\s*flasks do not recover life\s*$", re.I)


def sanguine_only_block(build) -> bool:
    """Under 1.0: True when every "Flasks do not recover Life" line comes from the Sanguine Tides node (SANGUINE_10)."""
    from builder import rules10

    if not rules10.on():
        return False
    try:
        lines = (build.call("sourceLines") or {}).get("lines") or []
    except Exception:  # (a stand-in build without the call: keep PoB's reading)
        return False
    sources = {str(line.get("source")) for line in lines if NO_LIFE_RECOVERY.match(str(line.get("text") or ""))}
    return bool(sources) and sources <= {SANGUINE_NODE_SOURCE}


def sanguine_10_note(build, gain: Charges) -> list[dict]:
    """(MECHC103; AUDIT66 A66-3, MECHC103's half) The row for Sanguine Tides' flask side under 1.0: the headline (its 0.5
    lines gone: no charges from Life spent, the node's "Flasks do not recover Life" lifted) is MEDIUM and RE-CHECK at 1.0
    (UNVERIFIED: poe2db's Sanguine Tides page, 8 Dec, still shows the four 0.5 lines and no 1.0 stat block; MECHCB1's
    sanguine_model half carries the same label, d2b01a157), with the other reading's numbers: spent_life_charges' 0.5
    charges, and the Life flask's recovery with the block kept (0). [] under the 0.5 rules or without the node's lines."""
    from builder import rules10

    if not rules10.on():
        return []
    lifted = sanguine_only_block(build)
    if not lifted and not gain.sanguine_alt:
        return []
    parts, values = [], []
    if gain.sanguine_alt:
        made, need, how = gain.sanguine_alt
        values.append("no Life Flask charges from Life spent")
        parts.append(f"if 1.0 keeps the 0.5 lines: {made:.2f} Life Flask charges a second from Life spent ({how})")
    if lifted:
        equipped = getattr(build, "equipped", None) or {}
        slot = pool_slot(equipped, "Life")
        option = equipped.get(slot) if slot else None
        life = 0.0
        if option is not None:
            info = (build.call("flaskData", raws=[option.raw])["results"] or [{}])[0] or {}
            life = recovery_per_second(info, gain, "Life", option.raw, own=True)
        values.append(f"Life flasks recover ({life:,.1f} Life/s)")
        parts.append(f"if 1.0 keeps \"Flasks do not recover Life\" on the node: 0 Life/s from Life flasks (headline "
                     f"{life:,.1f})")
    return [{"label": "Sanguine Tides' flask side under 1.0*", "value": "; ".join(values),
             "basis": ("1.0.0 line 749: the node is reworked into Blood Reservoir, read as its 0.5 lines gone (MEDIUM, "
                       "UNVERIFIED: poe2db's page still shows the 0.5 lines and no 1.0 stat block; AUDIT66 A66-3). "
                       "RE-CHECK at 1.0. The other reading: " + "; ".join(parts)),
             "confidence": "MEDIUM (RE-CHECK at 1.0)", "play": ""}]


SPENT_LIFE = os.environ.get("POE2_SPENT_LIFE_CHARGES", "1") != "0"  # (=0: the charges go to the buff alone, as before)
SPENT_LIFE_GAIN = re.compile(r"^Gain (\d+(?:\.\d+)?) Life Flask Charges? per (\d+(?:\.\d+)?)% Life spent$", re.I)
SPENT_LIFE_CONSUMED = re.compile(r"while a Life Flask is at full Charges, (\d+(?:\.\d+)?)% of its Charges are consumed", re.I)
SPENT_LIFE_BUFF = re.compile(r"for (\d+(?:\.\d+)?) seconds per Charge consumed", re.I)


def spent_life_charges(build, texts: list[str], data: dict) -> tuple[float, float, str] | None:
    """(Life Flask charges a second from Life spent, the charges a second the consuming buff needs, how), or None without
    the line (SPENT_LIFE_CHARGES' note)."""
    from builder import rules10

    if rules10.on():  # (SANGUINE_10's note: the node's 0.5 lines are gone in 1.0; the 0.5 reading is a row, A66-3)
        return None
    return spent_life_charges_05(build, texts, data)


def spent_life_charges_05(build, texts: list[str], data: dict) -> tuple[float, float, str] | None:
    """spent_life_charges' reading whatever the rules (under 1.0: the other reading's row, sanguine_10_note)."""
    found = [m for t in texts if (m := SPENT_LIFE_GAIN.match(t.strip()))]
    if not found:
        return None
    life, spent = float(data.get("life") or 0.0), float(data.get("lifeCost") or 0.0)
    per_pct = sum(float(m.group(1)) / float(m.group(2)) for m in found)
    made = per_pct * spent / life * 100 if life > 0 and spent > 0 else 0.0
    share = max((float(m.group(1)) for t in texts if (m := SPENT_LIFE_CONSUMED.search(t))), default=0.0) / 100
    seconds = max((float(m.group(1)) for t in texts if (m := SPENT_LIFE_BUFF.search(t))), default=0.0)
    life_slot = pool_slot(getattr(build, "equipped", None), "Life")  # (MECHC96: by the flask's base)
    option = (getattr(build, "equipped", None) or {}).get(life_slot)
    most = float(((build.call("flaskData", raws=[option.raw])["results"] or [{}])[0] or {}).get("chargesMax") or 0.0)         if option is not None and share > 0 else 0.0
    need = share * most / seconds if seconds > 0 else 0.0
    how = (f"Sanguine Tides: {made:.2f} Life Flask charges a second from the main skill's {spent:,.0f} Life spent a second "
           f"({spent / life:.1%} of {life:,.0f}) " if life > 0 else "Sanguine Tides: no Life read ")
    how += (f"; its buff needs {need:.2f}/s ({share:.0%} of the flask's {most:g} charges each {seconds:g} s) to stay up, the "
            "rest drunk" if need > 0 else "; no consuming buff read: all drunk")
    return made, need, how


# A boss fight starts with the flasks and charms FULL (MECHC66; RESEARCH63 R63-5, research/flask-charm-charges-lone-boss-r63.md,
# MEDIUM-HIGH; an UNDERCOUNT before: the model read a charge RATE only, so a build with no kill-free charge source had its
# flasks and charms off all fight: example build 4's two flasks and three charms). The game's words (KeywordPopups Flask /
# Charm, 26650308): charges come from kills; "Checkpoints and Wells completely refill Flasks" / "completely recharge
# Charms"; poe2db's Checkpoint: they "will often appear before Boss fights" and refill "your Life, Mana, Flasks and
# Charms"; and a flask keeps its charges while in its slot (only a unique's "lose all charges on entering a new area"
# empties it). No recharge over time (HIGH, R63-5's search over KeywordPopups, Stats and the patch notes). So each flask
# and charm brings floor(maximum charges / charges a use) uses into the fight (PoB's flaskData: chargesMax, chargesUsed,
# local lines in), spread here over the fight's length T as charges a second (stock_charges), beside what the build
# generates: uptime = min(1, (stock uses + generated x T / per use) x duration / T), and a Life / Mana flask's recovery
# gains stock uses x its recovery a use / T, through every reader of charges_per_second (uses, uptime, recovery, Cast on
# Charm Use's Energy, a Concoction's throws, Zerphi's transfers). The caps after it stay: a charm once per its effect and
# its trigger, a Life / Mana flask once a dip below full. T from the build, never flat (CLAUDE.md): the boss preset's
# Life + ES (conditions.boss_pool, all its bars) / the build's Full DPS with every flask and charm OFF (bridge.noFlaskDps:
# the flasks feed the DPS, so the fight without them is the longer one and the lower reading), at most FIGHT_CAP; no DPS:
# no stock. The stock is spread evenly over the fight (it is spent at the start: an effect read "at its share" is right
# on average). "Starts empty" (a player who drank them in the map just before) is the row (stock_note); POE2_FLASK_STOCK=0
# is that reading. A charm's uses with "N% chance to not consume Charges" are counted in expectation (the stock's charges
# / the average charges a use).
STOCK = os.environ.get("POE2_FLASK_STOCK", "1") != "0"
# (SEARCHB26; GGG2 via the manager 11 Dec 03:48: no search result had any flask) The fight length was read only while a
# flask or charm was already worn, so with every flask and charm slot EMPTY the candidates' starting stock counted 0 and,
# on a build with no other charge source, every flask read up 0% of the fight: the first flask could never count (bt02,
# POE2T17074: fight 0.0, every Life / Mana flask share 0.000, plain and unique). With nothing worn the fight "with every
# flask and charm off" is the build's own Full DPS, so it's read from the stats, no PoB call (fight_length's `plain`).
# POE2_FLASK_STOCK_EMPTY=0: old (no fight read with the slots empty).
STOCK_EMPTY = os.environ.get("POE2_FLASK_STOCK_EMPTY", "1") != "0"


# Dread Banner's flask charges (MECHC66; RESEARCH63 R63-5's check, probe POE2T9617, an OVERCOUNT where the banner stands
# part of the fight): PoB maps its aura's "Flask charges" to FlaskChargesGenerated behind Condition BannerPlanted
# (act_str.lua 3988), which the conditions' bannerPlanted box sets at the placed banner's share of the fight
# (Conditions._banner_share: Glory uses x its duration; weighed part-time between 7% and 99.5%). The probe: a Spark build
# with Dread Banner, chargeGain's flask rate 0.5 with the box on, 0 with it off. So the flasks read all of it whenever
# the box was on (and none under 7%). Now the box's part comes off chargeGain's sum and goes back at the banner's share
# (the build's banner_share, set by the conditions' evidence), all of it while the box is on before the conditions ran
# (no share read yet).
def banner_flask(build, data: dict) -> dict:
    """chargeGain's answer with Dread Banner's flask charges at the placed banner's share (the note above)."""
    banner = float(data.get("flaskBanner") or 0.0)
    share = getattr(build, "banner_share", None)
    if banner <= 0 or share is None:
        return data
    own = float(data.get("flask") or 0.0) - (banner if data.get("bannerOn") else 0.0)
    return {**data, "flask": max(own, 0.0) + min(max(float(share), 0.0), 1.0) * banner}
FIGHT_CAP = 1800.0  # (seconds: assumptions' Soul Eater fight cap, the same 30 minutes)
# (R10 MODEL16; FINALIZE4's POE2T20726 flip, the manager 23:12: FULL_PACE) The Mana cost cap's fight is read at the FULL
# pace: fight_length(main_cut=...). Before, Assumptions.mana_cap divided the fight length read under its own held cut
# by that cut, as if the cut scaled ALL of Full DPS and the 30-minute cap didn't bind: on a Spark build with an
# uncapped Elemental Storm (65.7 DPS) and the cut held at x0, 1,800 s / 1e-6 read a 1.8 ms fight, the starting
# pool paid everything (x1); at x1 held the true 1,800 s fight paid nothing (x0): x0 / x1 on every settle. Now
# the answer doesn't depend on the cut held (a fixed point: two settles in a row give the same share).


def stock_charges(info: dict, gain: Charges) -> float:
    """The starting stock's charges a second over the fight (STOCK's note): floor(max / per use) uses' charges / T."""
    if gain.fight <= 0 or not info.get("kind") or info.get("constant"):
        return 0.0
    nominal = float(info.get("chargesUsed") or 0.0)
    if info.get("kind") == "Charm":
        nominal *= max(1 + gain.charm_used_inc / 100, 0.0)
    if nominal <= 0:
        return 0.0
    uses = math.floor(float(info.get("chargesMax") or 0.0) / nominal + 1e-9)
    # (MECHC67) the boss's mid-fight refills (bosses.flask_refills) add their share of the maximum each
    return (uses * nominal + gain.refills * float(info.get("chargesMax") or 0.0)) / gain.fight


def stock_uses(info: dict, gain: Charges) -> int:
    """The uses a full flask or charm brings into the fight (STOCK's note)."""
    nominal = float(info.get("chargesUsed") or 0.0)
    if info.get("kind") == "Charm":
        nominal *= max(1 + gain.charm_used_inc / 100, 0.0)
    return math.floor(float(info.get("chargesMax") or 0.0) / nominal + 1e-9) if nominal > 0 else 0


# (MECHC88; RESEARCH84 R84-2, HIGH: an UNDERCOUNT for its carriers, LABELLED) Stratified Wards is live only as Undying
# Hate's Historic override notable (the jewel mod "One Conquered Notable Passive Skill becomes Stratified Wards"; PoB has
# no data for it). The bridge's TIMELESS2 override path hands its lines to PoB's parser, which reads NEITHER with its
# Tribute condition (checked: bridge.parseLines, POE2T11619 on the probe server: "+1 Charm Slot if you have at least 100
# Tribute" leaves " Charm Slot  " unparsed, "Charms gain 1 charges per Second if you have at least 200 Tribute" parses to
# nothing; without the condition both parse: CharmLimit / CharmChargesGenerated). (COV77, 9 Dec 2026: the bridge's
# overrideNode now hands PoB those bare mods under PoB's own Tribute threshold, at the jewel's 1/N share on an expected
# outcome, so they count: the row says so.) Fortified Brews: not live (R84-2 HIGH).
STRATIFIED_WARDS = re.compile(r"One Conquered Notable Passive Skill becomes (?:[A-Za-z' ]+ / )*Stratified Wards", re.I)


def stratified_note(texts: list[str]) -> list[dict]:
    """The labelled gap row for Undying Hate's Stratified Wards (STRATIFIED_WARDS' note); [] without the line."""
    if not any(STRATIFIED_WARDS.search(t) for t in texts):
        return []
    return [{"label": "Stratified Wards (Undying Hate's Historic notable): read through the bridge*",
             "value": "PoB's CharmLimit / CharmChargesGenerated",
             "basis": ("\"+1 Charm Slot if you have at least 100 Tribute\" and \"Charms gain 1 charges per Second if you "
                       "have at least 200 Tribute\": PoB's parser reads neither with its Tribute condition (checked, "
                       "POE2T11619 / POE2T16311), so the bridge's overrideNode (COV77) gives PoB their bare mods under "
                       "PoB's own Tribute threshold: whole where the jewel's outcome is known, at the 1/N share of an "
                       "expected one (TIMELESS2; a fractional Charm Slot then, as PoB sums it)"),
             "confidence": "MEDIUM"}]


def stock_note(build, gain: Charges) -> list[dict]:
    """The assumption row for the starting stock (STOCK's note): each equipped flask's and charm's uses at the start and
    the charges it generates in the fight (starting empty, those alone pay for its uses); [] with none equipped or the
    stock off. Each one's uptime is the flask rows' (Gear.flask_report): a Life / Mana flask's moves with the build's
    state (its dips and the pool filling up), so it isn't repeated here."""
    if gain.fight <= 0:
        return []
    from dataclasses import replace

    equipped = getattr(build, "equipped", None) or {}
    slots = [(slot, o) for slot in [*FLASK_SLOTS, *CHARM_SLOTS] if (o := equipped.get(slot)) is not None]
    if not slots:
        return []
    infos = build.call("flaskData", raws=[o.raw for _, o in slots])["results"]
    empty, parts, rows = replace(gain, fight=0.0), [], []
    for (slot, option), info in zip(slots, infos):
        info = info or {}
        if not info.get("kind"):
            continue
        if info.get("constant"):  # (MECHC86) Lavianga's Spirits: never used, so its charges move nothing (MECHC80)
            parts.append(f"{option.name}: applies its effect constantly, never used (its charges move nothing)")
            continue
        made = charges_per_second(info, empty, slot_pool(slot, option.raw))
        per = charges_per_use(info, gain)
        uses = stock_uses(info, gain)
        # (MECHC86; was "(none: starting empty, never used)", read as the item never being used: 2b75d's Blood of the
        # Warrior has 7 starting uses) with no charge source, the starting uses alone, and the effect time they buy
        parts.append(f"{option.name}: {uses} uses at the start, + {made:.2f} charges a second generated"
                     + (f" (a use every {per / made:,.0f} s)" if made > 0 and per > 0 else
                        f" (none: its {uses} starting uses only, {uses * duration(info, gain):,.0f} s of effect in the "
                        f"{gain.fight:,.0f} s fight; started empty, it would never be used)"))
    if not parts:
        return []
    if gain.spent_charges > 0:  # (MECHC86: SPENT_LIFE_CHARGES' note)
        parts.append(gain.spent_how)
    rows.append({
        "label": "Flasks and charms start the boss fight full*",
        "value": f"a {gain.fight:,.1f} s fight",
        "basis": (f"{'; '.join(parts)}. The fight: {gain.fight_how}. A Checkpoint before the boss refills Life, Mana, "
                  "Flasks and Charms, and charges carry over from the map (RESEARCH63 R63-5); no charges come back over "
                  "time, so the starting uses are spread over the fight beside what the build generates; mid-fight "
                  f"refills: {gain.refill_how or 'none read'}"),
        "confidence": "MEDIUM-HIGH (full at the start is the normal state, not a game guarantee)",
        "play": ("Enter the boss with full flasks and charms (use the Checkpoint by the arena); entering with them "
                 "empty, each runs on its generated charges alone")})
    return rows


# The no-flask PoB calculation's cache (MECHC69; SPEED6, research/speed-regression-train152.md: keyed on
# state.Build.commits it missed on 118 of 123 Assumptions passes of example build 3's finished-build scoring, since every
# set_config / refresh counts a commit even when nothing changed: +16% PoB work). The calculation reads PoB's build as it
# stands (tree, items, gems, configuration; every flask and charm switched off), so it is now kept per PoB state, read
# from the stats PoB returned for that state: every DPS figure and the per-skill DPS rows, the speed, hit and crit
# figures (FIGHT_KEY_FIELDS; any change to the build that moves its damage moves one of them). The Python share below
# (the objective's own DPS) is still read every time, so no number moves. POE2_FIGHT_KEY=0 is the old per-commit key.
FIGHT_KEY = os.environ.get("POE2_FIGHT_KEY", "1") != "0"
# (inner.weigh_uptimes / follow_uptimes switch a condition off and back on, so the build's state alternates: several
# states are kept, the oldest dropped first; b3's finished-build scoring: 136 calculations per commit, 96 with one state
# kept, fewer with several)
FIGHT_CACHE_SIZE = 16
FIGHT_KEY_FIELDS = ("Speed", "HitChance", "CritChance", "CritMultiplier", "AverageDamage", "AverageHit", "ShowAverage",
                    "CullMultiplier", "ReservationDpsMultiplier", "PowerCharges", "FrenzyCharges", "EnduranceCharges")


def fight_key(build, stats: dict | None = None) -> tuple | None:
    """The PoB state's fingerprint for the no-flask calculation's cache (FIGHT_KEY's note); None: no stats to read.
    `stats`: the PoB state's own stats where Build.stats is the last COMMIT's (MECHD30: a trial's equip(fields=[]))."""
    stats = stats if stats is not None else getattr(build, "stats", None)
    if not stats:
        return None
    return tuple((k, repr(v)) for k, v in sorted(stats.items(), key=lambda kv: kv[0])
                 if k in FIGHT_KEY_FIELDS or "DPS" in k)


# (R10 MODEL17, AUDIT86 A67-178) The fight's scored-share scale (objective.dps over PoB's Full DPS) is read at the FULL
# pace too. d01bbf6d5 read the pace at the full pace but this scale from the stats under the held cut, so where the
# scored DPS isn't a fixed share of Full DPS (an added DPS source, a side skill under the main-skill objective, or x0
# held with no side skill: Full DPS 0 there, the scale skipped) the paid share still moved with the held cut over 2-3
# settles (up to 7% on one; AUDIT86's probe). Now the objective reads full-pace stats: the held stats with the main's
# DPS figures / the cut (full_pace_stats: the cap is a DPS MORE on the main, which PoB's DpsMultiplier puts on its hit,
# damage-over-time, ailment and Impale DPS alike, CalcOffence 4065 / 4576 / 5254 / 6139 / 6365; AverageDamage isn't
# multiplied), or, where the main reads 0 under the cut, PoB's own stats with the cut taken out (`uncut`'s "stats").
# (R10 MODEL17, the manager 00:13) A PER-USE main (ShowAverage: Sunder, Earthquake and the like) is never de-cut by
# division: PoB builds its CombinedDPS from AverageDamage (+ its Impale per use), which the DpsMultiplier doesn't
# multiply (CalcOffence 6265-6378: baseDPS = AverageDamage for showAverage, no damage over time), while its share of Full
# DPS is its TotalDPS and ailments, which it does (Calcs.lua mergeFullDPSPass 176-178: out.TotalDPS x count). So
# "Full DPS - CombinedDPS + CombinedDPS / cut" mixed a per-use figure into a per-second one: off by (C - T)(1 / cut - 1),
# C the per-use CombinedDPS, T the main's per-second part at the cut (checked: the two PoB files). An OVERCOUNT of the
# pace (a shorter fight, so the starting pools pay more and the paid share reads high) where one use's damage is above
# that per-second part, an UNDERCOUNT below it, since d01bbf6d5. Now both the pace and the scale read PoB's own number
# with the cut out (`uncut`, as at x0); without it, the reading under the held cut as it is (the longer fight, said).
FULL_PACE_SKIP = ("FullDPS", "LedgerAddedDPS", "AlloyDPSScale", "SkillDPS")  # (not the main's own DPS: never / the cut)


def full_pace_stats(stats: dict, cut: float, entry: str | None = None) -> dict:
    """(R10 MODEL17, A67-178) `stats` read under a cut x`cut` (0 < cut) on the main skill's DPS, at the full pace: each
    of the main's own DPS figures (a numeric field naming DPS, not a minion's, not Full DPS or the search's added /
    Alloy fields) / the cut, Full DPS = the rest as it is + the main's CombinedDPS / the cut, and the main's own Full DPS
    entry (SkillDPS named `entry`, the objective's main_entry) / the cut."""
    if cut <= 0 or cut == 1.0:
        return dict(stats)
    k = 1.0 / cut
    out = dict(stats)
    for name, value in stats.items():
        if (name in FULL_PACE_SKIP or name.startswith(("Minion.", "_")) or "DPS" not in name
                or isinstance(value, bool) or not isinstance(value, (int, float))):
            continue
        out[name] = value * k
    main_now = max(float(stats.get("CombinedDPS") or 0.0), 0.0)
    if "FullDPS" in stats:
        out["FullDPS"] = max(float(stats.get("FullDPS") or 0.0) - main_now, 0.0) + main_now * k
    if entry and isinstance(stats.get("SkillDPS"), list):
        out["SkillDPS"] = [{**e, "dps": float(e.get("dps") or 0.0) * k} if isinstance(e, dict) and e.get("name") == entry
                           else e for e in stats["SkillDPS"]]
    return out


# (FINALIZE11; found on BUILDTEST6's bt21, the manager 13 Dec 14:56 (1)) the fight is PoB's Full DPS with every flask and
# charm OFF (noFlaskDps), scaled by the build's scored share of Full DPS (objective.dps / FullDPS). That share held the
# flask and charm slots' own uptime factors too, so a part-time flask was taken off twice: its factor (Melting
# Maelstrom's x0.598 at 18% up in bt21's fresh score) made the fight longer, a longer fight spreads its starting uses
# thinner, and its uptime and factor fall again: an UNDERCOUNT that feeds itself wherever the charges are read again
# (inner.final_charges, CHARGE_SYNC). bt21's 101,444 itself came from charges never read again (inner.FINAL_CHARGES' note):
# this fix alone moved it by nothing (probe POE2T24182); with both, the fresh score reads 183,830 (POE2T24184). The
# slots' own part (objective.flask_uptime_factor: weigh_uptimes / follow_uptimes keep it, their shared flags included;
# Gear's own-share what-if keeps it in step) now comes out of that share, capped at x1 (never a shorter fight than PoB's
# no-flask one). POE2_SEARCH_FIGHT_FLASK_ONCE=0: the share as it was.
FIGHT_FLASK_ONCE = os.environ.get("POE2_SEARCH_FIGHT_FLASK_ONCE", "1") != "0"


def fight_length(build, boss: str | None = None, stats: dict | None = None, plain: bool = False,
                 main_cut: float = 1.0, uncut=None) -> tuple[float, str]:
    """(seconds, how): the boss preset's pool / the build's Full DPS with its flasks and charms off (STOCK's note); PoB's
    no-flask calculation kept per PoB state (FIGHT_KEY's note; POE2_FIGHT_KEY=0: per committed build). `stats` (MECHD30):
    the stats of the PoB state being scored, for the cache key and the scored-share scale; None: Build.stats (the last
    commit's, which a trial's equip(fields=[]) leaves a change behind). `plain` (SEARCHB26: STOCK_EMPTY's note): no flask
    or charm is worn, so the build's own Full DPS is that DPS: read from the stats, never a PoB call (no DPS there: no fight, as before).
    `main_cut` (R10 MODEL16, FINALIZE4's flip: FULL_PACE's note): the cut the Mana cost cap holds on the MAIN skill's DPS in
    this PoB state; below 1 the fight is read at the FULL pace: the rest of Full DPS as it is + the main's CombinedDPS /
    main_cut, or, where the main reads 0 under the cut, `uncut()` (PoB's no-flask {FullDPS, CombinedDPS} with the cap
    line out); without it, the rest of Full DPS alone (the longer fight, the lower reading, said). The scored-share scale
    is read at the same full pace (R10 MODEL17, A67-178: FULL_PACE_SKIP's note): `uncut()` may also give "stats", PoB's
    stats with the cut out, for a main reading 0 under it."""
    from builder.search import bosses
    from builder.search import conditions as conditions_mod

    name = boss or bosses.DEFAULT
    pool = conditions_mod.boss_pool(bosses.of({"_boss": name}).name)
    key = (fight_key(build, stats) if FIGHT_KEY else getattr(build, "commits", None), boss)
    cache = getattr(build, "_stock_fights", None)
    if not isinstance(cache, dict):
        cache = {}
        try:
            build._stock_fights = cache
        except AttributeError:
            pass
    got = cache.get(key) if key[0] is not None else None
    held = stats if stats is not None else getattr(build, "stats", None)
    if got is None and plain:  # (never a PoB call: no DPS in the stats reads no fight, as before)
        got = {"FullDPS": (held or {}).get("FullDPS"), "CombinedDPS": (held or {}).get("CombinedDPS")}
    if got is None:
        got = build.call("noFlaskDps", fields=["FullDPS", "CombinedDPS"])
        if key[0] is not None:
            if len(cache) >= FIGHT_CACHE_SIZE:  # (oldest first: dicts keep their order)
                cache.pop(next(iter(cache)))
            cache[key] = got
    dps = float(got.get("FullDPS") or 0.0) or float(got.get("CombinedDPS") or 0.0)
    pace_how = ""
    read_full: list = []

    def full_reading():  # (the same PoB state's full-pace reading: once, in the bounded cache: A67-178's NIT 2)
        if not read_full:
            full = cache.get((key, "full")) if key[0] is not None else None
            if full is None and callable(uncut):
                full = uncut()
                if full and key[0] is not None:
                    if len(cache) >= FIGHT_CACHE_SIZE:  # (oldest first, as above)
                        cache.pop(next(iter(cache)))
                    cache[(key, "full")] = full
            read_full.append(full or None)
        return read_full[0]

    per_use = float((held or {}).get("ShowAverage") or 0.0) == 1  # (R10 MODEL17: a per-use main, FULL_PACE_SKIP's note)
    if main_cut < 1.0:  # (R10 MODEL16: FULL_PACE's note) the fight at the FULL pace, from this state's own reading
        main_now = max(float(got.get("CombinedDPS") or 0.0), 0.0)
        rest = max(float(got.get("FullDPS") or 0.0) - main_now, 0.0)
        if per_use:
            if (full := full_reading()):
                dps = float(full.get("FullDPS") or 0.0) or float(full.get("CombinedDPS") or 0.0)
                pace_how = (" (at the full pace: PoB's reading with the cost cap's cut out; a per-use main, whose "
                            "CombinedDPS the cut doesn't scale)")
            else:
                pace_how = (f" (a per-use main under its x{main_cut:.3f} cut, its full pace not read: the reading under "
                            "the cut, the longer fight, the lower reading)")
        elif main_now > 0 and main_cut > 0:
            dps, pace_how = rest + main_now / main_cut, (f" (at the full pace: {rest:,.0f} DPS of the other skills + the "
                                                       f"main's {main_now:,.0f} / its x{main_cut:.3f} cut)")
        elif (full := full_reading()):
            dps = float(full.get("FullDPS") or 0.0) or float(full.get("CombinedDPS") or 0.0)
            pace_how = " (at the full pace: PoB's reading with the cost cap's cut out)"
        else:
            dps, pace_how = rest, (" (the main's DPS at the full pace not read under its x0 cut: the other skills' "
                                   f"{rest:,.0f} DPS alone, the longer fight, the lower reading)")
    # the build's own reading of its DPS where the objective sets it below PoB's Full DPS (its uptime and life factors,
    # the whole-fight scales): the same share taken off the DPS without flasks (only ever lower: the longer fight)
    scale, scale_how = 1.0, ""
    objective = getattr(build, "objective", None)
    stats = stats if stats is not None else getattr(build, "stats", None)
    if objective is not None and stats and main_cut < 1.0:  # (R10 MODEL17, A67-178: FULL_PACE_SKIP's note)
        if per_use:  # (never divided: PoB's own stats with the cut out, else as read under the cut)
            if (full := full_reading()) and isinstance(full.get("stats"), dict) and full["stats"]:
                stats = full["stats"]
            else:
                scale_how = " (the scored share read under the cut: a per-use main, no full-pace stats read)"
        elif main_cut > 0 and float(stats.get("CombinedDPS") or 0.0) > 0:
            stats = full_pace_stats(stats, main_cut, getattr(objective, "main_entry", None))
        elif (full := full_reading()) and isinstance(full.get("stats"), dict) and full["stats"]:
            stats = full["stats"]
        else:
            scale_how = " (the scored share read under the x0 cut: no full-pace stats read)"
    if objective is not None and stats and float(stats.get("FullDPS") or 0.0) > 0:
        try:
            ours = float(objective.dps(stats))
        except Exception:  # (a partial objective in a test double: PoB's figure alone)
            ours = 0.0
        if 0 < ours < float(stats["FullDPS"]):
            scale = ours / float(stats["FullDPS"])
            flask_part = float(getattr(objective, "flask_uptime_factor", 1.0) or 1.0)
            once = ""
            if FIGHT_FLASK_ONCE and 0 < flask_part < 1.0:  # (FINALIZE11: the flasks are off in PoB's reading already)
                scale = min(1.0, scale / flask_part)
                once = f", the flask and charm slots' own x{flask_part:.3f} taken out: they are off here already"
            scale_how = (f" (x{scale:.3f}: the build's scored DPS against PoB's Full DPS"
                         + (", both at the full pace" if main_cut < 1.0 else "") + once + ")")
    dps *= scale
    if dps <= 0 or pool <= 0:
        out = (0.0, "no DPS without flasks and charms read: their starting stock isn't counted")
    else:
        fight = min(pool / dps, FIGHT_CAP)
        out = (fight, f"the boss's {pool:,.0f} Life and Energy Shield / {dps:,.0f} DPS with every flask and charm off"
                      f"{pace_how}{scale_how}: {fight:,.1f} s" + (" (the 30-minute cap)" if fight >= FIGHT_CAP else ""))
    return out


# Zerphi's Genesis (MECHC36; PATCH_CHECK H2-3, an UNDERCOUNT): "50% of Charges consumed by used Charms are granted to your
# Life Flasks" (every variant) and, since 0.5.0, "50% of Charges consumed by used Life Flasks are granted to your Charms"
# (PoB-PoE2 belt.lua 296-297: {variant:3}; PoB parses neither, so no charge moved before). Each side's spend depends on
# the other's grant, so the two are solved together (a fixed point: each pass re-reads the uses, which keep their caps:
# a charm once per its effect and its trigger, the Life Flask once a dip below full Life; converges, each pass x0.25 at
# most). Granted charges are taken as not scaled by "increased Flask / Charm Charges gained" (UNVERIFIED: the lower
# reading); "granted to your Charms" is split evenly between the equipped charms (UNVERIFIED: the lower reading; each
# charm receiving it all is the upper one, in the note); charges a full flask or charm can't hold are lost as the use
# caps say. Throwing the Life Flask's charges (a Concoction) isn't "using" it (UNVERIFIED): nothing granted from it.
# (checked: the game's Mods rows with these stats, game 26650308; PoB-PoE2 Data/Uniques: Zerphi's Genesis only.)
ZERPHI_TO_LIFE = re.compile(r"(\d+(?:\.\d+)?)% of Charges consumed by used Charms are granted to your Life Flasks", re.I)
ZERPHI_TO_CHARM = re.compile(r"(\d+(?:\.\d+)?)% of Charges consumed by used Life Flasks are granted to your Charms", re.I)


def zerphi_transfer(gain: Charges, charms: list[tuple[dict, str]], life: tuple[dict, str], to_life: float,
                    to_charm: float) -> Charges:
    """`gain` with Zerphi's Genesis's granted charges (granted_life, granted_charm, granted_how): `charms` [(flaskData
    info, item text)], `life` the Life Flask's (info, text), the two lines' percentages."""
    from dataclasses import replace

    info, raw = life
    count = max(len(charms), 1)
    now, spent_c, spent_l = gain, 0.0, 0.0
    for _ in range(40):
        spent_c = charm_charges_used(charms, now)[0]
        spent_l = uses_per_second(info, now, raw, "Life")[0] * charges_per_use(info, now)
        nxt = replace(now, granted_life=to_life / 100 * spent_c, granted_charm=to_charm / 100 * spent_l / count)
        done = (abs(nxt.granted_life - now.granted_life) < 1e-6 and abs(nxt.granted_charm - now.granted_charm) < 1e-6)
        now = nxt
        if done:
            break
    how = (f"Zerphi's Genesis: charms spend {spent_c:.3f} charges/s, {to_life:g}% to the Life Flask (+{now.granted_life:.3f}"
           f"/s); the Life Flask spends {spent_l:.3f}/s, {to_charm:g}% to the charms (+{now.granted_charm:.3f}/s each, "
           f"split between {count}: UNVERIFIED, the lower reading; each getting it all: +{to_charm / 100 * spent_l:.3f}/s); "
           "granted charges not scaled by charge-gain increases (UNVERIFIED)")
    return replace(now, granted_how=how)


CHARM_NOT_CONSUME = re.compile(r"(\d+(?:\.\d+)?)% chance for Charms you use to not consume Charges", re.I)


CHARM_ANOTHER = re.compile(r"(\d+(?:\.\d+)?)% chance when a Charm is used to use another Charm without consuming Charges",
                           re.I)


def charm_free_uses(charms: list[tuple[dict, str]], gain: Charges) -> tuple:
    """((item text, free uses a second, how), ...): each charm's uses from the others' (MECHC21, A31-21). Each use of a
    charm, at its own rate (uses_per_second), has gain.charm_another% to use another charm without its charges, taken as
    one of the build's other equipped charms at random (UNVERIFIED: the game text names no choice rule); a free use
    doesn't roll again (UNVERIFIED: a lower reading). A free use landing while that charm's effect is up does nothing
    (the uptime and use readers count only the share that lands while it's down)."""
    chance = min(max(gain.charm_another, 0.0), 100) / 100
    own = [(raw, uses_per_second(info, gain, raw, None)[0]) for info, raw in charms]
    if chance <= 0 or len(own) < 2:
        return ()
    total = sum(u for _, u in own)
    out = []
    for raw, uses in own:
        others = total - uses
        free = chance * others / (len(own) - 1)
        out.append((raw, free, f"{chance:.0%} of the other {len(own) - 1} charm(s)' {others:.3f} uses/s, one of them "
                               f"at random (UNVERIFIED): {free:.3f} free uses/s"))
    return tuple(out)


def charm_extra_uses(gain: Charges, raw: str) -> tuple[float, str]:
    """This charm's free uses a second from the build's others (charm_free_uses), and how."""
    return next(((u, h) for r, u, h in gain.charm_extra if r == raw), (0.0, ""))


# "Charms use no Charges" (MECHC25; COV27 / AUDIT33 A33-2: PoB parses it, ModParser 5590 flag CharmsUseNoCharges, and
# nothing reads it; before, its charms were paced by charges they don't spend, an UNDERCOUNT of their uptime). Its
# carrier: Pragmatism (Explorer Armour), Mods UniqueCharmsNoCharges1, stat charms_use_no_charges (checked: every
# Stats.json id holding charm with no_charge / not_consume / charges_used / free, and their Mods carriers: this one
# alone holds it; PoB's Uniques: Pragmatism, body.lua 571; patch notes: no hit for "Pragmatism" or "use no Charges",
# which isn't proof of no change). Each charm is then used each time its trigger fires (trigger_rate) while its effect
# is down, at most once per its effect (as its other uses; SETTLED, RESEARCH26 R26-5: not reusable during its own effect,
# MEDIUM-HIGH); a trigger this doesn't read: once per its effect (the
# charm's own pace, UNVERIFIED). A charm that waits for a kill still never fires on a lone boss.
# "20% more Charm Charges gained" (MECHC41; COV44's routed UNDERCOUNT, the manager 00:15 19 Nov): the Huntress
# ascendancy notable Intricate Sigils (AscendancyHuntress3Notable3_, primalist_charm_charges_gained_+%_
# final 20; checked: every Stats id with charm / flask charges and "final", their PassiveSkills and Mods carriers, game
# 26650308: Intricate Sigils is this stat's one carrier). PoB parses it (ModCache 3023: CharmChargesGained MORE 20) but
# the bridge's chargeGain sums only the INC, so the charm model never read it. Read here from the build's lines, any
# "N% more / less Charm Charges gained", each a multiplier on the charges a charm gains (as PoB's MORE would be),
# granted charges not scaled (as the INC; charges_per_second).
CHARM_GAIN_MORE = re.compile(r"^(\d+(?:\.\d+)?)% (more|less) Charm Charges gained$", re.I)
CHARMS_FREE = re.compile(r"^\s*charms use no charges\s*$", re.I | re.M)


# (MECHC61; COV57's offence ranking row 40, gate build 2b75c: an UNDERCOUNT of charm uses) Mind Phylacteries, the Huntress
# Ritualist notable (PassiveSkills AscendancyHuntress3Notable4, stat drain_%_max_mana_to_activate_expended_charms: "Can
# instead consume 25% of maximum Mana to trigger Charms with insufficient charges"; checked: every Stats id holding charm
# with mana, and that stat's carriers over every table of game 26650308: this notable alone; PoB parses it to nothing,
# ModCache 6825; patch notes: no hit for it, which isn't proof of no change). Before, its charms were paced by their
# charges alone. Now a charm also fires at its trigger (trigger_rate, as "Charms use no Charges"; at most once per its
# effect) where its charges fall short, each such use paying the line's share of maximum Mana, out of the Mana
# regeneration the main skill's costs leave (PoB's ManaRegenRecovery - ManaPerSecondCost), split evenly over the charm
# slots (MEDIUM-LOW: the split; the headline leaves the main skill's Mana untouched, so it never starves the skill). No
# spare regeneration: charges alone, said. A trigger this model doesn't read: no extra uses (no rate, no guess).
MIND_MANA = re.compile(r"Can instead consume (\d+(?:\.\d+)?)% of maximum Mana to trigger Charms with insufficient charges",
                       re.I)


def mind_extra_uses(info: dict, gain: Charges, raw: str, uses: float) -> tuple[float, str]:
    """(MECHC61: MIND_MANA's note) (extra uses a second paid with Mana, how) for a charm already used `uses` times a
    second by its charges."""
    if gain.mind_pct <= 0 or info.get("kind") != "Charm" or gain.mana_max <= 0:
        return 0.0, ""
    event = trigger_uses(info, raw, gain)  # (MECHC89: WASTED's note)
    if event is None:
        return 0.0, "Mind Phylacteries: its trigger isn't read, no extra uses"
    length = duration(info, gain)
    most = min(event[0], 1 / length) if length > 0 else event[0]
    extra = most - uses
    if extra <= 0:
        return 0.0, ""
    each = gain.mind_pct / 100 * gain.mana_max
    spare = max(0.0, gain.mana_regen - gain.mana_cost) / max(1, gain.charm_limit)
    paid = min(extra, spare / each) if each > 0 else 0.0
    if paid <= 0:
        return 0.0, (f"Mind Phylacteries: no Mana regeneration to spare ({gain.mana_regen:.0f}/s regenerated, "
                     f"{gain.mana_cost:.0f}/s spent by the main skill): charges alone")
    return paid, (f"Mind Phylacteries: +{paid:.3f} uses/s at its trigger ({event[1]}), each {gain.mind_pct:g}% of "
                  f"{gain.mana_max:,.0f} maximum Mana, from {spare:.0f} Mana/s of spare regeneration a charm slot "
                  "(MEDIUM-LOW)")


def free_charm_uses(info: dict, gain: Charges, raw: str) -> tuple[float, str] | None:
    """(uses a second, how) of a charm under "Charms use no Charges"; None when the line isn't on the build."""
    if not gain.charms_free or info.get("kind") != "Charm":
        return None
    length = duration(info, gain)
    event = trigger_uses(info, raw, gain)  # (MECHC89: WASTED's note)
    cap = 1 / length if length > 0 else math.inf
    if event is None:
        return (cap if length > 0 else 0.0), "Charms use no Charges: once per its effect (its trigger not read, UNVERIFIED)"
    return min(event[0], cap), f"Charms use no Charges: at its trigger, {event[0]:.3f}/s ({event[1]})" + (
        f", at most once per its {length:.1f} s effect" if event[0] > cap else "")


def charm_not_consume(texts: list[str]) -> float:
    """The build's summed "N% chance for Charms you use to not consume Charges" (MECHC21)."""
    return sum(float(m.group(1)) for t in texts for m in CHARM_NOT_CONSUME.finditer(t))


# (U452, LOOP1 31 Dec; an UNDERCOUNT, large on a build that wears it) Cradle of Blood "Requires no charge to use / Cannot be used more than
# once per second" (ModItemExclusive UniqueFlaskUsesNoCharges1, 27643583: the one modifier of that data with the line, checked: grep of
# "no charge" over its Mod*.lua; patch notes 1.0.0c Hotfix 4: "now cannot be used more than once per second"). Its 0 charges a use read as
# "never drunk", so each "when you use a Flask" line of the build got nothing from it. It is drunk each second you are below full Mana
# (pool_dips, as any Mana flask), or, where your Life costs fill it, as each Bloodwell ends (assumptions.cradle_of_blood): each drink
# empties it, so drinking each second keeps a Bloodwell of one second's charges alone (the newest one counted, LOW). The search tries both
# (inner.choose_free_drink). "No Mana Recovery" is the bridge's (flaskData). POE2_FREE_FLASK=0: never drunk, as before.
FREE_FLASK = os.environ.get("POE2_FREE_FLASK", "1") != "0"
FREE_DRINK = "free_drink"
FREE_EVERY = 1.0


def free_flask(info: dict) -> bool:
    """(U452) Whether this flask is drunk without charges."""
    return FREE_FLASK and bool(info.get("noChargeNeeded")) and info.get("kind") == "Flask"


def free_drink_every(build) -> float:
    """(U452) Seconds between two drinks of it: one, or a Bloodwell's own where one is held (build.bloodwell_seconds, a round behind)
    and the search didn't choose drinking each second."""
    well = float(getattr(build, "bloodwell_seconds", 0.0) or 0.0)
    if well <= FREE_EVERY or getattr(getattr(build, "objective", None), FREE_DRINK, False):
        return FREE_EVERY
    return well


def charges_per_use(info: dict, gain: Charges) -> float:
    """Charges a use costs on average: a Flask's after "N% chance for Flasks you use to not consume Charges" (MECHC5;
    flasks_%_chance_to_not_consume_charges; PoB parses it, FlaskChanceNotConsumeCharges, but only shows it in its calcs
    tab). A Charm's after "N% chance for Charms you use to not consume Charges" (MECHC21, Charges.charm_not_consume:
    before, unread, an undercount of its uses).
    A Charm's after "N% increased / reduced Charm Charges used" (MECHC19, COV22: PoB parses it, CharmChargesUsed, and
    only shows it; its charmData.chargesUsed has only the charm's own local line): before, Zerphi's Genesis's increase
    was missed (an OVERCOUNT) and belt affixes', passives' and Ryslatha's Coil's reductions (an undercount). Not rounded
    (the game's rounding of the total is UNVERIFIED; PoB floors the local line)."""
    if info.get("noChargeNeeded"):  # (ITEMS14: "Requires no charge to use", Cradle of Blood; bridge flaskData)
        return 0.0
    used = info.get("chargesUsed") or 0
    if info.get("kind") == "Flask":
        # (POBAFIX3, rank 103 / #966: Charges.life_used_inc's note) the build's "increased / reduced Flask Charges used"
        # (and "... from Life / Mana Flasks") as PoB's tooltip adds them to the local line (ItemsTab 4307-4316), and "less
        # Flask Charges used" (FlaskChargesUsed MORE: PoB's tooltip leaves it out; the game's "less" multiplies, as
        # throw_cost has it). Every flask is a Life or a Mana flask (checked: PoB Data/Bases/flask.lua, 18 bases, subType
        # Life 9 / Mana 9); one of neither is left as it was. Not rounded (PoB's tooltip floors it: the game's rounding
        # UNVERIFIED, as for charms)
        pool = info.get("pool")
        inc, more = ((gain.life_used_inc, gain.life_used_more) if pool == "Life" else
                     (gain.mana_used_inc, gain.mana_used_more) if pool == "Mana" else (None, None))
        if inc is not None:
            used *= max(1 + inc / 100, 0.0) * max(more, 0.0)
        used *= 1 - min(max(gain.flask_not_consume, 0.0), 100) / 100
    elif info.get("kind") == "Charm":
        used *= max(1 + gain.charm_used_inc / 100, 0.0) * (1 - min(max(gain.charm_not_consume, 0.0), 100) / 100)
    return used


# (MECHC95; the coverage audit's open unique row 10.8 + its affix twin, Zerphi's Genesis (UniqueCorruptedCharmDuration1,
# stat corrupted_charms_have_+%_duration, (25-50)%); an UNDERCOUNT of a corrupted charm's uptime) "(25-50)% increased
# Corrupted Charms effect duration": PoB parses it only in part (ModCache 4004 / 4516: LocalEffect INC with " Corrupted
# Charms  duration " left over), so it applies none of it (Item.lua's `not modLine.extra`): its charm durations miss it. Read here as one more "increased" term in the charm's duration sum (as the build's CharmDuration INC: the game's
# wording "increased ... effect duration" is the same INC the charm's own and the global charm duration lines use;
# MEDIUM), for each charm flaskData marks corrupted (PoB's item.corrupted: its "Corrupted" line). Charms can be corrupted
# (checked: Mods' CorruptionUpgradeCharmIncreasedDuration (local_charm_duration_+%) and CorruptionUpgradeCharmChargesGained
# rows, game 26650308; the 0.5.0 patch note that added the line: "25-50% increased Corrupted Charms Effect Duration").
# The stat's carriers: that mod alone (checked: Mods rows with Stat1-8 = corrupted_charms_have_+%_duration, game
# 26650308; no PassiveSkills / other table row names it). A charm the build doesn't corrupt: none (the play guide's row).
CORRUPTED_CHARM_DURATION = re.compile(r"^(\d+(?:\.\d+)?)% (increased|reduced) Corrupted Charms effect duration$", re.I)


def corrupted_charm_duration(texts: list[str] | None) -> float:
    """(CORRUPTED_CHARM_DURATION's note) the INC sum of the build's "increased Corrupted Charms effect duration" lines."""
    return sum(float(m.group(1)) * (1 if m.group(2).lower() == "increased" else -1)
               for t in texts or [] if (m := CORRUPTED_CHARM_DURATION.match(t.strip())))


def duration(info: dict, gain: Charges) -> float:
    inc = gain.charm_duration_inc if info.get("kind") == "Charm" else gain.flask_duration_inc
    if info.get("kind") == "Charm" and info.get("corrupted"):  # (MECHC95: CORRUPTED_CHARM_DURATION's note)
        inc += gain.corrupted_charm_duration_inc
    return max(0.0, info.get("duration", 0) * (1 + inc / 100) / rate_divisor(info, gain))


# A Life / Mana flask's recovery rate from the build (POBAFIX1; POBA4's full redo, ranks 49 / 64 / 437 / 466 / 505 /
# 523: an OVERCOUNT of the "during Flask effect" uptimes and an UNDERCOUNT of the recovery cap). bridge.flaskData's
# duration holds the flask's OWN "increased Recovery rate" only (Item.lua 2611-2612: base x local duration / local rate);
# the build's global "increased Flask Recovery rate" (PoB FlaskRecoveryRate), "Flask Life / Mana Recovery rate"
# (FlaskLifeRecoveryRate / FlaskManaRecoveryRate) and Life / Mana Recovery rate (PoB's LifeRecoveryRateMod /
# ManaRecoveryRateMod, Mind over Matter's 50% less Mana Recovery Rate in it) reached none of our readers: the recovery
# came at the base pace and the effect (which lasts while the flask recovers: Item.lua shortens the duration by the
# local rate the same way) ran its full length. Now the same total over duration / (1 + flask rate) / (1 + pool flask
# rate) / the pool's Recovery rate, as PoB's own calcFlaskRecovery (CalcPerform 1618-1622) and CalcDefence 1749 (its
# LifeRecovery x LifeRecoveryRateMod) count a flask kept at full. The Flask-rate lines say "Flask" in their text (HIGH);
# whether Life / Mana Recovery rate speeds flasks in PoE2 is RESEARCH104 R104-37's best judgment yes (LOW-MEDIUM,
# UNVERIFIED: the PoE rule that recovery rate applies to every recovery; PoB applies it too): POE2_FLASK_POOL_RATE=0 is
# the row "flasks unaffected by Life / Mana Recovery rate". Charms have no recovery: untouched.
FLASK_POOL_RATE = os.environ.get("POE2_FLASK_POOL_RATE", "1") != "0"


def rate_divisor(info: dict, gain: Charges) -> float:
    """How many times faster than its own pace a Life / Mana flask recovers (the note above); 1 for charms and others."""
    pool = info.get("pool")
    if info.get("kind") != "Flask" or pool not in ("Life", "Mana"):
        return 1.0
    pool_inc = gain.life_flask_rate_inc if pool == "Life" else gain.mana_flask_rate_inc
    pool_mod = (gain.life_rate_mod if pool == "Life" else gain.mana_rate_mod) if FLASK_POOL_RATE else 1.0
    divisor = (1 + gain.flask_rate_inc / 100) * (1 + pool_inc / 100) * pool_mod
    return divisor if divisor > 0 else 1.0


def recovery_length(info: dict, gain: Charges) -> float:
    """A Life / Mana flask's recovery time at the build's rates (its own duration, Flask Effect Duration left out as
    recovery_per_second has it: RESEARCH on POBA4 ranks 154 / 471)."""
    return (info.get("duration") or 0) / rate_divisor(info, gain)


def uptime(info: dict, gain: Charges, pool: str | None = None, trigger: str = "") -> float:
    """Share of a boss fight the item's effect is up: generated charges pay for one use per
    `chargesUsed`, and each use lasts its duration."""
    if not info.get("kind") or waits_for_a_kill(trigger, gain):
        return 0.0
    if info.get("constant") or reverie_constant(info, gain, pool):  # (Lavianga's Spirits; Reverie's non-unique Life Flasks)
        return 1.0
    if thrown(gain, pool) or (pool == "Life" and gain.life_flask_unusable):
        return 0.0
    if (free := free_charm_uses(info, gain, trigger)) is not None:
        share = min(1.0, free[0] * duration(info, gain))
        if (extra := charm_extra_uses(gain, trigger)[0]) > 0:
            share = 1 - (1 - share) * math.exp(-extra * duration(info, gain))
        return share
    used = charges_per_use(info, gain)
    rate = drink_charges(info, gain, pool)
    if used <= 0:
        if free_flask(info):  # (U452: each drink's own seconds)
            return min(1.0, uses_per_second(info, gain, trigger, pool)[0] * duration(info, gain))
        return 1.0
    uses = rate / used
    if trigger_only(info, trigger) and (event := trigger_uses(info, trigger, gain)) is not None:
        uses = min(uses, event[0])  # (a charm is used by its trigger only: charges and the event both needed; MECHC89)
    if gain.mind_pct > 0:  # (MECHC61: MIND_MANA's note) uses paid with Mana where the charges fall short
        if (length := duration(info, gain)) > 0:
            uses = min(uses, 1 / length)
        uses += mind_extra_uses(info, gain, trigger, uses)[0]
    share = min(1.0, uses * duration(info, gain))
    if info.get("kind") == "Charm" and (free := charm_extra_uses(gain, trigger)[0]) > 0:
        # (MECHC21: another charm's use uses this one free, at random times: it starts an effect only while it's down)
        share = 1 - (1 - share) * math.exp(-free * duration(info, gain))
    if (cap := full_pool_cap(info, gain, pool, trigger)) is not None:
        share = min(share, cap[0])
    return share


# A Life flask's effect ends when Life is full, a Mana flask's when Mana is full (MECHC4; RESEARCH12 18ae,
# life-flask-effect-kept.md, HIGH for the rule: the game has three stats that switch it off, which would mean nothing
# without the default: local_flask_effect_not_removed_at_full_life (Blood of the Warrior and one more unique),
# life_flask_effects_are_not_removed_at_full_life (Pathfinder's Enduring Elixirs), local_flask_effect_not_removed_at_full_mana
# (one Mana unique); poe2wiki's Life flask page: the flask "ends its effect if maximum Life is reached"). Before, a flask's
# effect counted for its whole duration whenever charges allowed: an overcount of every "during Life / Mana Flask effect"
# line (Uhtred's Rite's 20% more damage, spell damage and cast speed during a Mana Flask, the Brews).
KEPT_AT_FULL = {"Life": "effect is not removed when unreserved life is filled",
                "Mana": "effect is not removed when unreserved mana is filled"}


def full_pool_cap(info: dict, gain: Charges, pool: str | None, raw: str = "") -> tuple[float, str] | None:
    """The share of a fight a Life (Mana) flask's effect can last before Life (Mana) is full, and how; None when the rule
    doesn't apply (a charm, a flask whose effect is kept at full, Enduring Elixirs for Life flasks).

    Over a long fight everything that recovers Life equals the Life lost (Life can't rise above full), so the flask can
    recover at its rate f only for the share (L - g) / f of the time, where L is the Life lost per second (the boss
    preset's hits that land, after mitigation, less Mind over Matter's share and Energy Shield regeneration while the
    build has Energy Shield, plus the build's Life cost per second and its own damage over time on Life, PoB's degen with
    Heartbound Loop's damage on Minion Death in it: MECHC9) and g the Life regeneration. Mana: L = the build's Mana
    cost per second plus Mind over Matter's share of the hits, g = Mana regeneration. No loss: 0. Leech and recoup aren't
    subtracted (they fill Life too: the share is high there, a small overcount, labelled); hits are taken as a steady
    stream, not as lumps (MEDIUM)."""
    if pool not in ("Life", "Mana") or info.get("kind") != "Flask" or KEPT_AT_FULL[pool] in raw.lower():
        return None
    if pool == "Life" and gain.life_effect_kept or pool == "Mana" and gain.mana_kept_low:  # (MISSING8 22: The Cup Runneth Over)
        return None
    total = info.get("lifeTotal" if pool == "Life" else "manaTotal") or 0
    length = duration(info, gain)
    inc = gain.life_recovery_inc if pool == "Life" else gain.mana_recovery_inc
    less = (1 - min(gain.life_flask_less, 100) / 100) if pool == "Life" else low_mana_more(raw, pool, gain)  # (MECHC34, K5-3)
    rate = total * (1 + inc / 100) * less / length if length > 0 else 0.0
    hits = gain.taken_hit * gain.boss_hits
    if pool == "Life":
        lost_hits = max(0.0, hits * (1 - min(gain.mom, 100) / 100) - (gain.es_regen if gain.energy_shield > 0 else 0.0))
        # (MECHC5, COVD7: Crown of Thorns' Life lost per skill use, the main skill's uses; other skills' uses not counted)
        spend = gain.life_cost + gain.life_loss_per_use * gain.main_rate + max(gain.life_degen, 0.0)
        lost, regen = lost_hits + spend, max(0.0, gain.life_regen)
    else:
        lost_hits = hits * min(gain.mom, 100) / 100
        lost, regen, spend = lost_hits + gain.mana_cost, max(0.0, gain.mana_regen), gain.mana_cost
    how = (f"{pool} lost {lost:,.0f}/s (the boss's hits {lost_hits:,.0f}/s, {pool} costs"
           + (" and your own damage over time" if pool == "Life" and gain.life_degen > 0 else "") + f" {spend:,.0f}/s) against "
           f"regeneration {regen:,.0f}/s and the flask's {rate:,.0f}/s")
    if rate <= 0:
        return 0.0, f"the {pool} Flask recovers nothing, so its effect ends at once ({how})"
    cap = max(0.0, min(1.0, (lost - regen) / rate))
    return cap, f"its effect ends when {pool} is full: up at most {cap:.0%} of the fight ({how})"


def charm_charges_used(charms: list[tuple[dict, str]], gain: Charges) -> tuple[float, str]:
    """Charm charges spent per second against a boss (Cast on Charm Use's Energy): each charm is used as its generated
    charges allow, never again while its effect lasts (as uptime), and not at all when it waits for a kill. `charms` is
    [(flaskData info, item text)]."""
    uses, how = charm_uses(charms, gain)
    return sum(rate * used for rate, used in uses), how


def charm_uses(charms: list[tuple[dict, str]], gain: Charges) -> tuple[list[tuple[float, float]], str]:
    """(MISSING1 O5) ([(uses a second, charges a use)] of each charm that spends any, how): charm_charges_used's reading,
    charm by charm, so Cast on Charm Use's Energy can be held to one fill a use (models.event_sources)."""
    found, how = [], []
    for info, raw in charms:
        used = charges_per_use(info, gain)  # (MECHC19, COV22: after "increased / reduced Charm Charges used")
        if info.get("kind") != "Charm" or used <= 0 or info.get("constant") or waits_for_a_kill(raw, gain):
            continue
        if gain.charms_free:  # (MECHC25) "Charms use no Charges": its uses spend none
            how.append("Charms use no Charges: none spent")
            continue
        uses = charges_per_second(info, gain, None) / used
        length = duration(info, gain)
        if length > 0:
            uses = min(uses, 1 / length)
        event = trigger_uses(info, raw, gain)  # (MECHC89: WASTED's note)
        if event is not None:
            uses = min(uses, event[0])
        found.append((uses, used))
        name = next((line for line in raw.splitlines()[1:3] if line and ":" not in line), "a charm")
        how.append(f"{name}: {uses:.3f} uses/s x {used:g} charges" + (f" (its trigger: {event[1]})" if event else ""))
    return found, "; ".join(how)


# A Life flask can't be drunk at full Life, nor a Mana flask at full Mana (MECHC31; RESEARCH26 R26-25 (a), SETTLED
# MEDIUM-HIGH: 0.5.0's fix "Life Flasks could not always be used while at full life with the Enduring Elixirs ...
# despite it allowing their effect to stay on you" makes use at full Life part of Enduring Elixirs, so without it a
# Life flask can't be used at full Life; R26-29 (b), ASSUMED MEDIUM: Mana the same, no Enduring-style source for Mana,
# checked by RESEARCH17 / RESEARCH26 over every "Full Mana / not removed / used while" line). Before, uses counted every
# time the charges allowed: an OVERCOUNT of presses, "when you use a Life / Mana Flask" lines and on-use effects for a
# build that's seldom below full. A player drinks at a dip, so uses are capped at the dips a second: the boss's landed
# hits that reach the pool (Life: all but Mind over Matter's share, none when Energy Shield regeneration covers them;
# Mana: Mind over Matter's share) and the main skill's uses when they cost that pool (Life also its per-use Life loss);
# the build's own damage over time on Life keeps it below full (no cap). Enduring Elixirs (life_effect_kept) lifts the
# cap for Life flasks. No dip: no use, with the reason.
def pool_dips(gain: Charges, pool: str) -> tuple[float, str] | None:
    """(dips a second that leave `pool` below full, how), or None when the flask can be drunk at full (Enduring
    Elixirs for Life) or the pool is below full all fight (a steady own loss on Life)."""
    if pool == "Life":
        if gain.life_effect_kept:
            return None
        if gain.life_degen > 0:
            return None
        hits = gain.boss_hits if gain.taken_hit > 0 and gain.mom < 100 and not (
            gain.energy_shield > 0 and gain.es_regen >= gain.taken_hit * gain.boss_hits) else 0.0
        own = gain.main_rate if (gain.life_cost > 0 or gain.life_loss_per_use > 0) else 0.0
    else:
        hits = gain.boss_hits if gain.taken_hit > 0 and gain.mom > 0 else 0.0
        own = gain.main_rate if gain.mana_cost > 0 else 0.0
    if own <= 0 and gain.life_cost > 0 and pool == "Life" or own <= 0 and gain.mana_cost > 0 and pool == "Mana":
        own = 1.0  # (a cost a second with no main-skill rate read: a dip a second, LOW)
    return hits + own, f"{hits:.2f} landed boss hits/s reach {pool}, {own:.2f} uses/s spend it"


def charms_usable(gain: Charges) -> bool:
    """(R10 UNIQ10, AUDIT82 A67-158) False when a line of the build stops every charm's use (CHARMS_UNUSABLE): Pragmatism's
    charms sit in their slots for Wildwood Empowerment only. Every charm-use reader goes through uses_per_second, which
    asks this first."""
    return not getattr(gain, "charms_unusable", False)


def uses_per_second(info: dict, gain: Charges, raw: str, pool: str | None) -> tuple[float, str]:
    """(uses per second, how) of one flask or charm against a boss: as often as its generated charges pay for a use,
    never again while its effect lasts (as charm_charges_used; a player feeding a "when you use a Flask" line uses it
    the moment it can be), and 0 when it waits for a kill or can't be used (MECH48: its "on use" lines were one per 4 s)."""
    if info.get("kind") == "Charm" and not charms_usable(gain):  # (R10 UNIQ10, A67-158: the one shared check)
        return 0.0, "charms can't be used (Cannot use Charms: Pragmatism, Oasis); only Wildwood bonuses, if any"
    used = charges_per_use(info, gain)
    if not info.get("kind") or info.get("constant") or waits_for_a_kill(raw, gain):
        return 0.0, "can't be used against a lone boss (waits for a kill, or can't be used)"
    if (free := free_charm_uses(info, gain, raw)) is not None:
        return free
    free_drunk = free_flask(info)
    if used <= 0 and not free_drunk:
        return 0.0, "no charges per use read"
    # (MECHC3, merged in MECHC4: Reverie's "Cannot use Life Flasks"; a Mana Flask whose charges a Concoction main skill
    # throws. Life and Mana flask effects queue (RESEARCH A5-6, MEDIUM-HIGH: "Life Flask Effects do not Queue" exists only
    # as Enduring Elixirs' exception), so their uses aren't capped by the duration; charms keep the cap: SETTLED, a charm
    # can't be used again during its own effect (RESEARCH26 R26-5, MEDIUM-HIGH: poe2wiki Charm "cannot be reused until
    # the duration expires", forum 3771536's unequip workaround; no stat allows it; flask-reuse-r26.md))
    if pool == "Life" and gain.life_flask_unusable:
        return 0.0, "Life Flasks can't be used (Cannot use Life Flasks)"
    if thrown(gain, pool):
        if pool == "Mana" and gain.communion_feed:  # (ITEMS11: COMMUNION_FEED's note)
            return 0.0, "its charges are fed to Vile Communion (the search's choice), not drunk"
        return 0.0, f"its charges are thrown by {gain.main_skill}"
    made = drink_charges(info, gain, pool)
    if (own_kill := globals().get("local_kill_charges")) is not None and (own := own_kill(raw, gain)) > 0:
        # (MECHC101, COV74's routed hook: an add-preset UNDERCOUNT) the item's OWN "N% Chance to gain a Charge when you
        # kill an enemy" (COV-A's flasks.local_kill_charges, cov72-dev 76251ddc: read through globals(), so this tree
        # without it reads as before), scaled like the item's other gains (its increased / more Charges gained)
        charm = info.get("kind") == "Charm"
        pool_inc = 0.0 if charm else gain.life_gain_inc if pool == "Life" else gain.mana_gain_inc if pool == "Mana" else 0.0
        made += own * (gain.charm_gain_more if charm else 1.0) * (1 + ((gain.charm_gain_inc if charm else gain.flask_gain_inc)
                                                                      + pool_inc + info.get("gainInc", 0)) / 100) * info.get("gainMod", 1)
    if free_drunk:
        uses, how = 1 / gain.free_every, f"it needs no charge: drunk every {gain.free_every:g} s"
    else:
        uses, how = made / used, f"{made:.2f} charges/s / {used:g} per use"
    if not free_drunk and (stock := stock_charges(info, gain)) > 0:  # (MECHC66: STOCK's note)
        how += f" (its {stock_uses(info, gain)} starting uses over the {gain.fight:,.0f} s fight in it: {stock:.3f}/s)"
    if pool in ("Life", "Mana") and info.get("kind") == "Flask" and (dips := pool_dips(gain, pool)) is not None:
        if dips[0] <= 0:
            return 0.0, f"never below full {pool}, so never drunk (can't be used at full {pool}: {dips[1]})"
        if dips[0] < uses:
            uses, how = dips[0], how + f", at most once a dip below full {pool} ({dips[1]})"
    if pool not in ("Life", "Mana") and (length := duration(info, gain)) > 0 and uses > 1 / length:
        uses, how = 1 / length, how + f", at most once per its {length:.1f} s effect"
    if gain.mind_pct > 0 and (mind := mind_extra_uses(info, gain, raw, uses))[1]:  # (MECHC61: MIND_MANA's note)
        uses, how = uses + mind[0], how + "; " + mind[1]
    if trigger_only(info, raw) and (event := trigger_uses(info, raw, gain)) is not None and event[0] < uses:
        # (MECHC25, AUDIT34 A34-8: a charm is used by its trigger only, as uptime and charm_charges_used have it; before,
        # Nascent Hope's "Energy Shield Recharge starts on use" and every other "on use" reader counted a Thawing Charm at
        # its charge rate against a boss that never Freezes you: an overcount)
        uses, how = event[0], how + f", at most its trigger's {event[0]:.3f}/s ({event[1]})"
    if info.get("kind") == "Charm" and (free := charm_extra_uses(gain, raw))[0] > 0:
        length = duration(info, gain)
        down = max(1 - uses * length, 0.0) if length > 0 else 1.0
        uses, how = uses + free[0] * down, how + f"; + {free[0] * down:.3f} free uses/s while its effect is down ({free[1]})"
    return uses, how


# "N% more Recovery if used while on Low Mana" (MECHC34; PATCH_CHECK K5-3, an UNDERCOUNT): a Mana flask affix (Mods
# FlaskIncreasedRecoveryOnLowMana1-5, 51-60% up to 91-100%; patch 0.3.0's bug fix made it work). PoB's ModCache gives it
# leftover text ("  if used  ") and a Life-flask stat (FlaskLifeRecoveryLowLife), so PoB never applies it (a partly
# parsed line: Item.lua 2785 / 2839) and manaTotal lacks it. A build carrying it drinks the Mana flask at Low Mana (35%
# of maximum or less, KeywordPopups LowMana) on purpose (CLAUDE.md's play-strategy rule): its uses are already capped
# at its charges and the dips below full (uses_per_second), and waiting for Low Mana costs no use when the build spends
# Mana faster than it regenerates (MEDIUM; a build whose Mana never falls that low gets no benefit and needs none: POBA4,
# low_mana_more then gives 1, by poba4.mana_falls_low, the reading conditionLowMana uses). The build's own "while on Low
# Mana" lines while it waits: conditionLowMana's share (poba4, with this flask's recovery in the refill).
LOW_MANA_MORE = re.compile(r"^(\d+(?:\.\d+)?)% more Recovery if used while on Low Mana$", re.I | re.M)


def low_mana_more(raw: str, pool: str | None, gain: "Charges | None" = None) -> float:
    """The Mana flask's recovery multiplier from its "more Recovery if used while on Low Mana" line (1 without one).
    (POBA4) With `gain`: only when the build's Mana falls to Low Mana while it waits (poba4.mana_falls_low: it spends at
    least what it regenerates), the reading conditionLowMana uses; a build whose Mana never gets there drinks without it."""
    if pool != "Mana" or not raw:
        return 1.0
    if gain is not None:
        from builder.search import poba4

        if not poba4.mana_falls_low(gain.mana_cost, gain.mana_regen):
            return 1.0
    return 1.0 + sum(float(m.group(1)) for m in LOW_MANA_MORE.finditer(raw)) / 100


# A Life (Mana) flask can't be drunk at full Life (Mana) (MECHC68; RESEARCH67 R67-3, MEDIUM-HIGH: patch 0.5.0 treats
# use at full Life as Enduring Elixirs' exception; the game's "Life Flask Effects are not removed when Unreserved Life is
# Filled" shows the effect ends at full by default; FULL_DRINK). uses_per_second already held its uses to one a dip below
# full (pool_dips) and full_pool_cap ends its effect at full; recovery_per_second did NOT: it counted every use the
# charges paid for (an OVERCOUNT where charges outrun the dips: above all the starting stock in a short fight, example
# build 16's 1.4 s fight, its six stock uses read as ~4 drinks a second, each with its instant 20%; that recovery fed
# its Full Life share, 83%). Now the same cap: at most one use a dip (none when nothing takes the pool below full), so
# the stock's flask isn't drunk at the fight's start (on full Life) and its first use waits for the first dip. A build
# that can drink at full (Enduring Elixirs: pool_dips None, as uses_per_second) keeps every use; a flask whose own line
# keeps its effect at full (KEPT_AT_FULL, Blood of the Warrior) is still held to the dips, as uses_per_second holds it
# (whether that local line also allows drinking at full: UNVERIFIED; R67-3 reads it as the effect only).
# POE2_FULL_DRINK=0 is the old reading (a probe).
FULL_DRINK = os.environ.get("POE2_FULL_DRINK", "1") != "0"


def recovery_per_second(info: dict, gain: Charges, pool: str, raw: str = "", own: bool = False) -> float:
    """A Life or Mana flask's recovery per second at the rate its generated charges allow (one use
    at a time: never faster than one per duration). 0 where PoB already counts it whole (pob_counts_whole), unless
    `own` asks for the flask's own figure (the Ward and Energy Shield readers, which take PoB's share apart themselves)."""
    if not own and pob_counts_whole(info, gain, pool, raw):
        return 0.0
    if pool == "Life" and gain.life_flask_blocked:
        return 0.0  # "Flasks do not recover Life" (game stats base_/life_flasks_do_not_recover_life; PoB ignores it)
    if pool == "Life" and gain.life_flask_es_instead:
        return 0.0  # "Life Recovery from Flasks applies to Energy Shield instead" (es_recovery_per_second has it)
    if pool == "Mana" and gain.mana_regen_only:
        return 0.0  # "Mana Recovery other than Regeneration cannot Recover Mana" (Indigon; PoB parses it to no mod)
    total = info.get("lifeTotal" if pool == "Life" else "manaTotal") or 0
    used = charges_per_use(info, gain)
    inc = gain.life_recovery_inc if pool == "Life" else gain.mana_recovery_inc
    less = (1 - min(gain.life_flask_less, 100) / 100) if pool == "Life" else low_mana_more(raw, pool, gain)  # (MECHC34, K5-3)
    if (info.get("constant") or reverie_constant(info, gain, pool)) and total > 0:
        # theory: its effect is its recovery, applied without a use, so the whole amount over every duration, end to end
        length = recovery_length(info, gain)  # (POBAFIX1: rate_divisor's note)
        return total * (1 + inc / 100) * less / length if length > 0 else 0.0
    if total <= 0 or used <= 0 or thrown(gain, pool) or (pool == "Life" and gain.life_flask_unusable):
        return 0.0
    uses = drink_charges(info, gain, pool) / used
    if FULL_DRINK and info.get("kind") == "Flask" and (dips := pool_dips(gain, pool)) is not None:
        uses = min(uses, max(dips[0], 0.0))  # (MECHC68, R67-3: FULL_DRINK's note: never drunk at full, one a dip)
    if trigger_only(info, raw) and (event := trigger_uses(info, raw, gain)) is not None:
        # (MECHC81; R74-8's check of Azmeri Brew's 877.7 Mana a second, an OVERCOUNT: a flask that "Cannot be Used
        # manually" (Opportunity: "Used when you release a skill with Perfect Timing") recovers only at its trigger's
        # rate, as uses_per_second already has it (MECHC48 / MECHC25); this reader ran it at its charge rate)
        uses = min(uses, event[0])
    length = recovery_length(info, gain)  # (POBAFIX1: the build's flask and pool recovery rates)
    instant = instant_share(gain, pool, raw)
    capped = min(uses, 1 / length) if length > 0 else uses
    # (MECHC38) the instant part comes all at once, so only the gradual part waits out the duration (one use at a time)
    return total * (1 + inc / 100) * less * (instant * uses + (1 - instant) * capped)


# Instant recovery (MECHC38; COV40's routed UNDERCOUNT): recovery_per_second let one use count per flask duration ("one
# use at a time"), right for recovery over time, wrong for the part a flask applies at once. Which part: 100% with "Life
# Recovery from Flasks is instant" (Belly of the Beast, current in PoB's body.lua 465-472; PoB parses it to nothing,
# ModCache 8491) for a Life flask, or the flask's own "Instant Recovery" (PoB FlaskInstantRecovery BASE 100, ModCache
# 8369) / "N% of Recovery applied Instantly" (ModCache 3116 ...: PoB's instantPerc, Item.lua 2613, which bridge.flaskData
# doesn't send: read from the flask's text here). That part counts at every use its charges allow; the rest keeps the
# cap. Reverie's "Recovery from Life Flasks cannot be Instant" wins over all of them for Life flasks (the bridge's
# lifeFlaskConstant reading isn't it: its own text is checked). "used while on Low Life / Low Mana apply Recovery
# Instantly" (conditional, a flask's own line) is not counted; the passive's one is (Emergency Cork, missing8.flask_nodes).
LIFE_FLASK_INSTANT = re.compile(r"^Life Recovery from Flasks is instant$", re.I)
FLASK_INSTANT = re.compile(r"^(?:Instant Recovery|(\d+(?:\.\d+)?)% of (?:Flask )?Recovery applied Instantly)$", re.I)
LIFE_NEVER_INSTANT = re.compile(r"Recovery from Life Flasks cannot be Instant", re.I)


def instant_share(gain: Charges, pool: str, raw: str = "") -> float:
    """The share of a flask's recovery applied at once (the note above), 0..1."""
    lines = [t.strip() for t in (raw or "").splitlines()]
    if pool == "Life" and getattr(gain, "life_flask_never_instant", False):
        return 0.0
    if pool == "Life" and gain.life_flask_instant:
        return 1.0
    total = sum(100.0 if m.group(1) is None else float(m.group(1)) for t in lines if (m := FLASK_INSTANT.match(t)))
    total += getattr(gain, "low_life_instant", 0.0) if pool == "Life" else 0.0  # (MISSING8 22: Emergency Cork)
    return min(max(total, 0.0), 100.0) / 100


def use_amount(info: dict, gain: Charges, pool: str, raw: str = "") -> float:
    """A Life or Mana flask's recovery a use: PoB's lifeTotal / manaTotal x the build's increased flask recovery and its
    "less" lines, as recovery_per_second's (MECHC37: Glowswarm's Guard, "N% of Flask's recovery amount")."""
    total = info.get("lifeTotal" if pool == "Life" else "manaTotal") or 0
    inc = gain.life_recovery_inc if pool == "Life" else gain.mana_recovery_inc
    less = (1 - min(gain.life_flask_less, 100) / 100) if pool == "Life" else low_mana_more(raw, pool, gain)
    return max(total * (1 + inc / 100) * less, 0.0)


# A flask's recovery a second delivered at `uses` a second (MECHC94; COVP1's routed possible OVERCOUNT, the manager's held
# note 5 Dec 14:25): Life / Mana flask uses queue (RESEARCH A5-6, MEDIUM-HIGH), so every use counts for its "on use" lines,
# but the queued effects run one after another: the recovery over time arrives at most one effect per duration, as
# recovery_per_second has it (`capped`); only the instant part (instant_share) comes at every use. use_amount x uses (the
# minion readers' Life flask heal, Assumptions.minion_rows' `flask`) let a build drinking faster than 1 / duration deliver
# more. Enduring Elixirs' "Life Flask Effects do not Queue" refreshes instead of queueing: no more delivered either way.
def delivered_per_second(info: dict, gain: Charges, pool: str, raw: str, uses: float) -> tuple[float, str]:
    """(recovery a second, the cap's words or "") of `uses` a second of the flask (see above)."""
    amount, uses = use_amount(info, gain, pool, raw), max(float(uses or 0.0), 0.0)
    length = duration(info, gain)
    instant = instant_share(gain, pool, raw)
    if length <= 0 or uses <= 1 / length:
        return amount * uses, ""
    return amount * (instant * uses + (1 - instant) / length), (
        f"its effects queue, so the recovery over time arrives at most once per its {length:.1f} s effect "
        f"({1 / length:.3f}/s of the {uses:.3f} uses/s" + (f"; its instant {instant:.0%} at every use" if instant else "")
        + ")")


# Life flask recovery on Energy Shield (MECHC23; AUDIT33 A33-1, an UNDERCOUNT for Energy Shield builds): "Life Recovery
# from Flasks also applies to Energy Shield" (Shavronne's Satchel, Mods UniqueFlaskLifeRecoveryEnergyShield1, stat
# life_recovery_from_flasks_also_recovers_energy_shield; poe2db: current), its "during Effect" form (PoB's ModCache 8489,
# Condition UsingFlask; the flask mod FlaskZealotsOathUnique__1's local_flask_life_recovery_from_flasks_also_recovers_
# energy_shield) and "applies to Energy Shield instead" (PoB's ModParser 2603). PoB parses them to the flag
# LifeFlaskAppliesToEnergyShield, which only the flask tooltip reads (ItemsTab 4265: the Life flask's recovery, over
# its own duration, times EnergyShieldRecoveryRateMod in place of LifeRecoveryRateMod). (checked: every Stats.json id
# holding flask with energy_shield, and their Mods / PassiveSkills / SoulCoreStats carriers: the two above; a third,
# life_flasks_recover_energy_shield, has no carrier in those tables and no description in PoB; PoB's ModParser and
# Uniques for "applies to energy shield": Shavronne's Satchel is PoB's only unique with it; patch notes: no hit for any
# of the wordings, which isn't proof of no change.) The "during Effect" form counts in full: the Life flask recovers only
# during its own effect, so its recovery always falls inside a flask's effect (MEDIUM). With "Flasks do not recover
# Life" (Sanguine Tides) the Energy Shield share still counts: that line stops the Life only (UNVERIFIED in game, LOW;
# the pair is a rare build). For SEARCH: recovery.FIELDS["EnergyShield"]'s EnergyShieldFlaskRecovery carries it.
# (MECHC24; COV27's probe, 14 Nov: an ordinary Life flask gives 0 Energy Shield in PoB, one whose effect isn't removed
# at full Life 306.7) PoB does count it for a Life flask whose effect is kept at full Life: calcFlaskRecovery
# (CalcPerform 1605-1648) runs only for item.flaskData.lifeEffectNotRemoved (the flask's own line) or the
# LifeFlaskEffectNotRemoved flag (Enduring Elixirs: Charges.life_effect_kept), and adds the flask's total over its
# duration to EnergyShieldRecovery, which CalcDefence folds into EnergyShieldRegenRecovery (read by objective's
# RECOVERY_POOLS). So such a flask gives 0 here, never twice. PoB's figure has no charge limit (the whole duration, end to
# end, while the slot is on): a possible overcount there when charges run short, named, not corrected (LOW).
# (MECHC25, AUDIT34 A34-20, an UNDERCOUNT in MECHC24's version) Only the global form counts in PoB: the Life flask's OWN
# line "Effect is not removed when Unreserved Life is Filled" (Blood of the Warrior, Opportunity) parses to no mod
# (ModCache 7237 {nil, ...}; probe POE2T1700: LifeRegenRecovery stays 0 with it), so lifeEffectNotRemoved is never set and
# PoB counts nothing for it: ours counts it (the Mana form does parse, ModParser 5571, but has no Energy Shield line).
def pob_counts_flask_recovery(gain: Charges, raw: str = "") -> bool:
    """Does PoB add this Life flask's recovery to its own regeneration totals (Enduring Elixirs' global form; `raw`, the
    flask's text, is no longer read: its own kept line parses to nothing in PoB)?"""
    return gain.life_effect_kept


# The Life and Mana side of the same (MECHC25; MECHC24's lead, an OVERCOUNT): calcFlaskRecovery also adds the flask's
# whole recovery over its duration to LifeRecovery / ManaRecovery, so to LifeRegenRecovery / ManaRegenRecovery, which
# objective.RECOVERY_POOLS sums with our FlaskLifeRecoveryRate / FlaskManaRecoveryRate (gear.recovery_stats). Probe
# POE2T1700 (an Ultimate Life Flask, 920 Life over 3 s, 1 charge a second; an Ultimate Mana Flask, 310 over 3 s):
# - "Life Flask Effects are not removed when Unreserved Life is Filled" (Enduring Elixirs; the LifeFlaskEffectNotRemoved
#   flag, Charges.life_effect_kept): LifeRegenRecovery 0 -> 306.7 with the slot on, 0 with it off; ours 92 on top;
# - the flask's own "Effect is not removed when Unreserved Mana is Filled" (Melting Maelstrom, Mods
#   UniqueFlaskEffectNotRemovedOnFullMana1; PoB ModParser 5571, local ManaFlaskEffectNotRemoved): ManaRegenRecovery
#   18.5 -> 121.8; ours 31 on top;
# - the flask's own "Effect is not removed when Unreserved Life is Filled" (Blood of the Warrior, Opportunity: Mods
#   UniqueFlaskEffectNotRemovedOnFullLife__1 / __2): LifeRegenRecovery stays 0 (PoB's ModCache 7237 parses it to no
#   mod), so ours alone counts it.
# PoB's figure has no charge limit. The search counts a slot whole only from FULL_UPTIME (99.5%) of the fight; below it
# the floors are checked with the slot off (inner.weigh_uptimes' floor_without), where PoB adds nothing and ours is the
# only count. So ours gives 0 only for a flask up the whole fight that PoB counts: never twice. (Between 7% and 99.5%
# the time-weighted rows outside the floors still see both: named, LOW, not corrected here.)
def pob_part_time_share(build, gain: Charges, field: str = "LifeRegenRecovery", pool: str = "Life") -> tuple[float, str]:
    """(PoB's own share of `field`, how) from a part-time flask it counts kept at full (a Life flask under Enduring
    Elixirs; a Mana flask with its own kept line, Melting Maelstrom), with its slot on: the stats with the slot on hold
    PoB's whole flask (no charge limit) while our Flask{pool}RecoveryRate adds its charge-limited average, so a reader
    that sums both takes this off (MECHC25, AUDIT35 A35-20). Measured: one what-if with the slot off (bridge.itemDeltas'
    `active`). 0 when the flask counts whole (ours is 0 then), isn't kept at full or isn't on."""
    slot = pool_slot(getattr(build, "equipped", None), pool)  # (MECHC96: by the flask's base)
    option = (getattr(build, "equipped", None) or {}).get(slot)
    if option is None:
        return 0.0, ""
    kept = gain.life_effect_kept if pool == "Life" else KEPT_AT_FULL["Mana"] in (option.raw or "").lower()
    if not kept:
        return 0.0, ""
    info = build.call("flaskData", raws=[option.raw])["results"][0] or {}
    if pob_counts_whole(info, gain, pool, option.raw) or not (build.call("chargeGain").get("active") or {}).get(slot):
        return 0.0, ""
    on = float(build.call("stats", fields=[field]).get(field) or 0.0)
    off = float(build.call("itemDeltas", cases=[{"slot": slot, "raw": option.raw, "active": False}],
                           fields=[field])["results"][0].get(field) or 0.0)
    share = max(on - off, 0.0)
    return share, (f"PoB's {field} holds {share:,.1f}/s of {option.name} (kept at full {pool}, its slot on, no charge "
                   "limit), taken off: ours counts its charge-limited share" if share > 0 else "")


def pob_counts_whole(info: dict, gain: Charges, pool: str, raw: str = "") -> bool:
    """Does PoB add this flask's whole recovery to its own Life / Mana regeneration (kept at full, see above), with the
    flask up the whole fight (so its slot is on in the floors' stats)?"""
    from builder.search.conditions import FULL_UPTIME

    if info.get("kind") != "Flask" or info.get("constant") or reverie_constant(info, gain, pool):
        return False
    text = (raw or "").lower()
    if pool == "Life":
        counted = gain.life_effect_kept  # (the flask's own Life line: PoB parses it to nothing, so not counted)
    elif pool == "Mana":
        counted = KEPT_AT_FULL["Mana"] in text
    else:
        return False
    return counted and uptime(info, gain, pool, raw) >= FULL_UPTIME


def es_recovery_per_second(info: dict | None, gain: Charges, raw: str = "") -> float:
    """Energy Shield a second from the Life flask (`info`, its flaskData; `raw`, its text) under the lines above: its
    recovery at the rate its charges allow (recovery_per_second's Life), times PoB's EnergyShieldRecoveryRateMod; 0
    without a line, and 0 when PoB counts it already: Enduring Elixirs' flag (pob_counts_flask_recovery) with the flask up
    the whole fight (pob_counts_whole). (MECHC25: part-time, the floors are checked with its slot off, where PoB adds
    nothing, so ours counts there; before, 0 there too, an UNDERCOUNT in the Energy Shield floor)"""
    if not info or not gain.life_flask_to_es or pob_counts_whole(info, gain, "Life", raw):
        return 0.0
    from dataclasses import replace

    life = recovery_per_second(info, replace(gain, life_flask_blocked=False, life_flask_es_instead=False), "Life", raw,
                               own=True)
    return life * max(gain.es_recovery_mod, 0.0)


# "Energy Shield Recharge starts ..." on a use (MECHC23): Bitterbloom's "Energy Shield Recharge starts when you use a
# Mana Flask" (Mods UniqueRechargeOnManaFlask1, stat start_energy_shield_recharge_when_you_use_a_mana_flask) and Nascent
# Hope's own "Energy Shield Recharge starts on use" (a Thawing Charm; UniqueCharmStartEnergyShieldRecharge1,
# charm_energy_shield_recharge_starts_when_used). PoB parses neither (ModCache 7376 / 7378: leftover text, no mod).
# (checked: Stats.json ids holding energy_shield_recharge with start / begin / instant / immediate / delay, and their
# Mods / PassiveSkills / SoulCoreStats carriers. The others, not read here and named in the note: "... starts when you
# are Stunned" (EnergyShieldRechargeStartsWhenStunnedUnique__1), "20% chance ... to start when you Block / Kill an
# Enemy" (PoB's ModItemExclusive), on linking a target, on gaining an Infusion, when minions reform, after spending
# 2000 Mana; patch notes: no hit, which isn't proof of no change.)
# The play: hold the use until a boss hit has reset the recharge, then use it (a Mana Flask is pressed; Nascent Hope is
# used when you become Frozen, which comes with a hit), so each start falls in its own gap between landed hits, up to
# one a gap: recharge_start_wait (MEDIUM-LOW: a player who uses the flask the moment it fills gets less).
# (MECHC79; the coverage audit's open passive rows 12.5 x 2, Azmeri Brew, AscendancyHuntress1Notable7, 3 of NINJA1's
# codes; an UNDERCOUNT of Mana / Life income: PoB parses neither line, ModCache 8467 / 8468 / 8550 leave the text over)
# "Life Flasks also recover Mana / Mana Flasks also recover Life" (stat life_mana_flasks_restore_mana_life, its one
# carrier in PassiveSkills; checked: Stats ids holding flask with recover / restore and life with mana, game 26650308).
# The amount isn't stated: the flask's own recovery taken as recovered to the other pool too (the same amount, its
# recovery-rate increases as the flask's own; MEDIUM-LOW, UNVERIFIED: a research question), at the flask's own use rate
# (recovery_per_second, own=True: its charges, one use per dip of its own pool). Assumptions.cross_flask_income.
CROSS_FLASK = {"Life": re.compile(r"life flasks also recover mana", re.I),
               "Mana": re.compile(r"mana flasks also recover life", re.I)}
ES_FROM_LIFE_FLASK = re.compile(r"life recovery from flasks (?:also )?applies to energy shield", re.I)
ES_START_MANA_FLASK = re.compile(r"energy shield recharge starts when you use a mana flask", re.I)
ES_START_ON_USE = re.compile(r"energy shield recharge starts on use", re.I)
ES_STARTS_FIELD = "EnergyShieldRechargeStarts"  # (per second; for SEARCH: objective.recharge_share)
ES_STARTS_UNREAD = {
    "Energy Shield Recharge starts when you are Stunned": re.compile(
        r"energy shield recharge starts when you are stunned", re.I),
    "a chance for Energy Shield Recharge to start": re.compile(
        r"chance (?:for energy shield recharge to start|to start energy shield recharge)", re.I),
    # (MECHC25, AUDIT34 A34-2) the Energy Barrier support (SupportEnergyBarrierPlayer,
    # support_no_energy_shield_recharge_delay_for_duration_ms_on_stunned; poe2db: "Energy Shield Recharge begins
    # immediately and is not interrupted by Damage for 2 seconds when Stunned while using Supported Skills"). PoB has no
    # such gem (no Data/Skills entry), so the search can't socket it yet; to be modelled at recovery's boss Stun rate
    # once GEM says the gem is offered (league-obtainable: UNVERIFIED)
    "Energy Barrier (recharge begins at once when Stunned)": re.compile(
        r"energy barrier|energy shield recharge begins immediately and is not interrupted by damage", re.I),
}


def es_recharge_starts(texts: list[str], charms: list[tuple[str, str, float]], mana_uses: float) -> tuple[float, str]:
    """(Energy Shield Recharge starts a second, how): `mana_uses` (the Mana flask's uses a second, uses_per_second) with
    Bitterbloom's line, plus each charm (name, raw text, uses a second) carrying "Energy Shield Recharge starts on use"."""
    total, parts = 0.0, []
    if any(ES_START_MANA_FLASK.search(t) for t in texts):
        total += max(mana_uses, 0.0)
        parts.append(f"Mana Flask uses {max(mana_uses, 0.0):.3f}/s (Energy Shield Recharge starts when you use a Mana "
                     "Flask)")
    for name, raw, rate in charms:
        if ES_START_ON_USE.search(raw):
            total += max(rate, 0.0)
            parts.append(f"{name}'s uses {max(rate, 0.0):.3f}/s (Energy Shield Recharge starts on use)")
    return total, "; ".join(parts)


# Prayers for Rain's "Energy Shield Recharge is not interrupted by Damage if Recharge began Recently" (COVU2, 5 Dec 2026;
# the coverage ranking's open row 13.2 unique + 0.9 affix). Stat energy_shield_recharge_is_not_interrupted_if_recharge_
# begaen_recently on the Mod UniqueRechargeNotInterruptedRecently1 only (checked: every Stats id holding recharge with
# interrupt / recently, game 26650308, and their Mods / PassiveSkills / stat-set / Soul Core users; the others are
# spending / sacrificing Energy Shield's own lines and two "if recharge started recently" conditions); PoB ignores the
# line. Recently is the past 4 s (KeywordPopups Recently). So once a recharge begins, the boss's hits and the build's own
# damage can't stop it for 4 s; after that the next one does, as before. objective.recharge_share is a renewal reading
# of Poisson resets at L a second: each recharge runs 1 / L on average and the share s0 = U / (W + U). With the window
# w the run is w + 1 / L, the wait W unchanged, so s = (w L + 1) s0 / (1 + w L s0) (recharge_unbroken_share; at s0 =
# e^(-L T) it is (w L + 1) / (e^(L T) + w L)). Read by objective.es_recharge from the build's published
# ES_UNBROKEN_FIELD (assumptions, from the line). Not modelled: a hit's damage during the window still lands (the
# recharge only keeps running: boss_recovery caps recharge at the incoming damage as before).
ES_UNBROKEN = re.compile(r"^Energy Shield Recharge is not interrupted by Damage if Recharge began Recently$", re.I)
ES_UNBROKEN_FIELD = "EnergyShieldRechargeUnbroken"  # seconds (4: Recently) or 0; for SEARCH: objective.es_recharge
RECENTLY_SECONDS = 4.0


def es_unbroken_window(texts: list[str]) -> float:
    """(COVU2) The seconds a begun Energy Shield Recharge can't be interrupted by damage (Prayers for Rain), 0 without."""
    return RECENTLY_SECONDS if any(ES_UNBROKEN.match((t or "").strip()) for t in texts) else 0.0


# Energy Shield Recharge starts that come on their own clock, not held for a reset (COVU2, 5 Dec 2026; the ranking's
# open rows 6.0 x 3): Jiquani's Thesis in gloves, "Energy Shield Recharge starts after spending a total of" / "2000
# Mana, no more than once every 2 seconds" (PoB splits the one stat energy_shield_recharge_starts_after_spending_2000_
# mana_every_2_seconds over two lines and parses neither) and Quipolatl's Thesis in gloves, "Your Energy Shield Recharge
# starts when your Minions are Reformed" (energy_shield_recharge_start_when_minions_reform; KeywordPopups Reform: a
# Persistent minion reforms at the end of its Minion Reforming timer after it dies). (checked: the Stats ids holding
# energy_shield_recharge with start / begin above (MECHC23's list) and their Soul Core / Mods users: each stat on its one
# Soul Core row.) Both are gloves Soul Cores, so a build has at most one. After each reset the recharge waits the delay
# T or until the next start, whichever comes first: W = min(T, X). The spending starts are evenly spaced (period P =
# max(2000 / Mana spent a second, 2 s), the main skill's Mana cost a second, PoB's ManaPerSecondCost: the lower reading,
# other skills' costs not added), phase uniform: E[e^(-L W)] = (1 - e^(-L min(P, T))) / (L P) + max(0, 1 - T / P)
# e^(-L T). The reforms come at the build's own Reviving minions' death rate (models.minion_deaths: each death reforms
# once, the steady rate), taken as random in time (Poisson r): E = r / (r + L) (1 - e^(-(r + L) T)) + e^(-(r + L) T).
# A held start (ES_STARTS_FIELD) still starts a share f of the gaps at once: f + (1 - f) E (start_wait).
ES_START_SPEND = re.compile(r"^(\d+(?:\.\d+)?) Mana, no more than once every (\d+(?:\.\d+)?) seconds$", re.I)
ES_START_SPEND_HEAD = re.compile(r"^Energy Shield Recharge starts after spending a total of$", re.I)
ES_START_REFORM = re.compile(r"^Your Energy Shield Recharge starts when your Minions are (?:Reformed|Revived by the timer)$", re.I)
ES_PERIODIC_START_FIELD = "EnergyShieldRechargeStartEvery"  # seconds between spending starts (0: none); objective
ES_RANDOM_START_FIELD = "EnergyShieldRechargeStartRandom"  # reform starts a second (0: none); objective


def es_spend_start_period(texts: list[str], mana_spent: float) -> tuple[float, str]:
    """(COVU2) (seconds between Jiquani's spending starts, how): 0 without the line or with no Mana spent."""
    lines = [(t or "").strip() for t in texts]
    m = next((m for t in lines if (m := ES_START_SPEND.match(t))), None)
    if m is None:
        return 0.0, ""
    if mana_spent <= 0:
        return 0.0, "Energy Shield Recharge starts after spending Mana: the main skill spends none (0)"
    total, floor = float(m.group(1)), float(m.group(2))
    period = max(total / mana_spent, floor)
    return period, (f"Energy Shield Recharge starts every {period:.2f} s ({total:g} Mana at {mana_spent:.1f} Mana/s spent "
                    f"by the main skill, at most once every {floor:g} s)")


def start_wait(total: float, delay: float, held: float = 0.0, period: float = 0.0, rate: float = 0.0) -> float:
    """(COVU2) E[e^(-L W)] after a reset with L = `total` resets a second (the note above): `period` evenly spaced starts
    every so many s, `rate` random ones a second, `held` held ones a second (recharge_start_wait's share)."""
    if total <= 0:
        return 1.0
    plain = math.exp(-total * delay)
    if period > 0:
        cut = min(period, delay)
        free = (1 - math.exp(-total * cut)) / (total * period) + max(0.0, 1 - delay / period) * plain
    elif rate > 0:
        both = rate + total
        free = rate / both * (1 - math.exp(-both * delay)) + math.exp(-both * delay)
    else:
        free = plain
    share = min(held / total, 1.0) if held > 0 else 0.0
    return share + (1 - share) * free


def recharge_unbroken_share(share: float, resets: float, window: float) -> float:
    """(COVU2) A recharge share `share` (objective.recharge_share) with resets at `resets` a second, when each begun
    recharge runs at least `window` s whatever lands (the note above)."""
    if window <= 0 or resets <= 0 or share <= 0 or share >= 1:
        return share
    run = window * resets
    return (run + 1) * share / (1 + run * share)


def recharge_start_wait(total: float, delay: float, starts: float) -> float:
    """E[e^(-L W)] for the wait W before recharge after a reset, with L = `total` resets a second and `starts` uses a
    second that start it at once (the play above: one a gap, right after the reset): a share f = min(starts / L, 1) of
    the gaps start at once (W = 0), the rest wait the `delay` (e^(-L delay)). With no starts, plain e^(-L delay), as
    objective.recharge_share has it: for SEARCH, its math.exp(-total * x) terms become recharge_start_wait(total, x, s)."""
    plain = math.exp(-total * delay)
    if starts <= 0 or total <= 0:
        return plain
    share = min(starts / total, 1.0)
    return share + (1 - share) * plain


# Skills that spend flask charges per use (MECHC2, FIX_QUEUE's usage-rate cap; the manager's ruling 12 Nov 08:30). Game files
# (build 26476662, GrantedEffectStatSets constant stats): flask_throw_base_charges_used 5 on each Concoction, described
# "Consumes {0} Charges from your Mana [Flask]" (skill_stat_descriptions). PoB's data has the stat on three of the five
# (Acidic, Bleeding, Explosive) and none reads it: PoB throws at will. (checked: every Stats.json id holding "flask" with
# throw / consume / charges; their users in GrantedEffectStatSets, PassiveSkills, Mods and ModType: the five Concoctions,
# and two gem enchantments, Explosive / Poisonous Concoction charges consumed +%, not read here: labelled)
THROW_CHARGES = {"Explosive Concoction": 5, "Fulminating Concoction": 5, "Shattering Concoction": 5,
                 "Acidic Concoction": 5, "Bleeding Concoction": 5}
THROW_POOL = "Mana"


def throw_cost(gain: Charges, per_use: float) -> tuple[float, str]:
    """A Concoction throw's Mana Flask charges after "increased / reduced Flask Charges used" (and "from Mana Flasks") and
    "less Flask Charges used" (MECHC5; RESEARCH16: 5 charges a throw, HIGH, 0.1.0e's 3 reverted in 0.2.0; that these lines
    apply to a throw: MEDIUM, a March 2025 guide), and "N% chance for Flasks you use to not consume Charges" (a throw takes
    the Mana Flask's charges without using the flask: whether it applies is UNVERIFIED; counted, as RESEARCH16 / the manager
    ruled for these lines, MEDIUM)."""
    cost = per_use * max(1 + gain.mana_used_inc / 100, 0.0) * max(gain.mana_used_more, 0.0)
    cost *= 1 - min(max(gain.flask_not_consume, 0.0), 100) / 100
    if abs(cost - per_use) < 1e-9:
        return per_use, ""
    return cost, f"{per_use:g} charges a throw changed to {cost:.2f} by the build's Flask Charges used lines (MEDIUM)"


def charge_use_rate(info: dict | None, gain: Charges, pool: str, per_use: float) -> tuple[float, str]:
    """Uses per second a skill that spends `per_use` charges of the `pool` flask can sustain on a boss, from the flask's own
    charge generation and the boss's adds killed (none against a lone boss); the stock a fight starts with isn't counted (an undercount for a short
    fight). (0, why) with no such flask or no generation. For the main skill's cap (Assumptions.flask_main) and usage.py."""
    if info is None or not info.get("kind"):
        return 0.0, f"no {pool} Flask equipped: nothing to throw"
    generated = charges_per_second(info, gain, pool)
    if generated <= 0:
        return 0.0, (f"the {pool} Flask gains no charges in a boss fight (no adds killed; no 'charges per second' line): "
                     f"none for the {per_use:g} a use takes")
    blooms = f" ({said})" if (said := bloom_note(gain)) else ""
    if gain.add_kills > 0:
        blooms += f" (with {kill_charges(gain):.3f}/s from the boss's adds killed, LOW)"
    return generated / per_use, f"the {pool} Flask gains {generated:.2f} charges/s{blooms}, {per_use:g} per use"


def reverie_constant(info: dict, gain: Charges, pool: str | None) -> bool:
    """Reverie's "Non-Unique Life Flasks apply their Effects constantly" (MECHC3), for a non-unique Life Flask."""
    return pool == "Life" and gain.life_flask_constant and info.get("kind") == "Flask" and not info.get("unique")


# The Life flask's effect on your minions (MECHC49; an OVERCOUNT for Reverie + Umbilicus Immortalis): Reverie's three
# Life flask lines are one game stat, non_unique_life_flasks_always_applied_with_no_instant_recovery_only_to_you (Mods
# UniqueLifeRegenerationFromLifeFlaskRecovery1, game 26650308; 0.5.0's note: "Recovery from Life Flasks cannot be
# applied to anything other than you"), so the constant effect reaches you alone, and its "Cannot use Life Flasks"
# leaves no other use: under Reverie no Life flask affects your minions. Elsewhere the flask's own uptime. (For MECH-B:
# assumptions.minion_deathless reads flasks.uptime, 1.0 under Reverie, so its minions never died; this is the share.)
def minion_uptime(info: dict, gain: Charges, raw: str = "") -> float:
    """Share of the fight the Life flask's effect is on your minions ("Your Life Flask also applies to your Minions",
    "Minions cannot Die while affected by a Life Flask"): 0 under Reverie (the note above), else uptime."""
    if gain.life_flask_constant or gain.life_flask_unusable:
        return 0.0
    return uptime(info, gain, "Life", raw)


def thrown(gain: Charges, pool: str | None) -> bool:
    """Whether a Concoction main skill throws away the `pool` flask's charges (MECHC3): its throw rate is set from every charge
    the flask gains (Assumptions.flask_main), so none are left for the flask's own use: no recovery, no effect uptime.
    Charges left over when a throw per cast time spends fewer than the flask gains (above 5 per cast time) aren't counted
    (an undercount only there, labelled in flask_main's note). (ITEMS11) Or the Mana flask's charges fed to Vile
    Communion (COMMUNION_FEED's note): none drunk either."""
    return (pool == THROW_POOL and gain.main_skill in THROW_CHARGES) or (pool == "Mana" and gain.communion_feed)


# (ITEMS11; ITEMS8's design, the manager's 12 Dec 11:48 ruling: a play choice in the flask code) Vile Communion: "When
# you cast a Spell, set a Mana Flask with greater than 50% of maximum Charges remaining to 50%" / "That Spell deals 2%
# more Chaos Damage over Time per Flask Charge removed this way". The amulet and drinking compete for the same charges:
# a flask held at half takes every charge it gains back off at the next Spell cast, so nothing is left to drink, and a
# flask that is drunk sits below half, so the amulet removes nothing. The search chooses (inner.choose_communion_feed,
# on the full score, defence floors included): drink (as before) or feed (COMMUNION_FEED on the objective: the Mana
# flask is never drunk, as thrown() for a Concoction main; assumptions.vile_communion reads its charges a second as the
# charges removed). Never both. Offered only with the line and a Mana flask equipped (build.communion_offered).
COMMUNION_FEED = "communion_feed"
VILE_SET = re.compile(r"^When you cast a Spell, set a Mana Flask with greater than (\d+)% of maximum Charges remaining to "
                      r"(\d+)%$", re.I)
VILE_MORE = re.compile(r"^That Spell deals (\d+(?:\.\d+)?)% more Chaos Damage over Time per Flask Charge removed this "
                       r"way$", re.I)
# (ITEMS12; ITEMS11's design, the manager's 13 Dec 04:29 OK; ITEMS8's ruling: both sides or neither) Vile Communion's
# "Consume all Power Charges every N seconds to cause Mana Flasks to gain M Flask Charges per Power Charge Consumed".
# PoB reads none of it (checked: no ModCache / ModParser text holding "Power Charges every" or "Flask Charges per Power
# Charge", PoB 0.23.1 and the vendored copy). Its charge side is the charge model's (conditions.VILE_COMMUNION: a timed
# "consume all" spender, the held count a climb-and-drop sawtooth over the N s: the Power Charges' bonuses LOST while
# they rebuild). Its flask side is here: each N s the Mana Flask gains M x the charges consumed (the build's own Power
# Charge gains: build.consume_all, the charge model's, a round behind), at most half the flask's maximum a burst (fed:
# held at half, so half is the room; drunk: the flask taken half full when the burst lands, the cautious reading,
# MEDIUM), not raised by "increased Flask Charges gained" (UNVERIFIED whether it is: the lower reading).
VILE_POWER = re.compile(r"^Consume all Power Charges every (\d+(?:\.\d+)?) seconds to cause Mana Flasks to gain "
                        r"(\d+(?:\.\d+)?) Flask Charges per Power Charge Consumed$", re.I)
VILE_COMMUNION = "Vile Communion"


def vile_flask_rate(info: dict, gain: Charges) -> float:
    """Vile Communion's Power Charge line's Mana Flask charges a second (VILE_POWER's note): each burst at most half the
    flask's maximum, over the seconds between bursts."""
    room = 0.5 * float(info.get("chargesMax") or 0.0)
    return min(gain.vile_burst, room) / gain.vile_every if gain.vile_every > 0 else 0.0


def vile_power_burst(build, texts: Sequence[str] | None = None) -> tuple[float, float]:
    """(flask charges a burst before the room cap, seconds between bursts) from Vile Communion's Power Charge line
    (VILE_POWER's note): the charges it consumes a second (build.consume_all["Power"], the charge model's last round)
    x its N s x its M; (0, 0) without the line or a spend."""
    spend = ((getattr(build, "consume_all", None) or {}).get("Power") or {}).get(VILE_COMMUNION)
    if not spend or float(spend[0] or 0.0) <= 0 or float(spend[1] or 0.0) <= 0:
        return 0.0, 0.0
    texts = texts if texts is not None else _texts(build)
    m = next((m for t in texts if (m := VILE_POWER.match(str(t).strip()))), None)
    if m is None:
        return 0.0, 0.0
    every = 1.0 / float(spend[1])
    return float(spend[0]) * every * float(m.group(2)), every


def communion_fed(build) -> bool:
    """Whether the search chose to feed the Mana flask to Vile Communion (COMMUNION_FEED) and it is still offered."""
    return (bool(getattr(getattr(build, "objective", None), COMMUNION_FEED, False))
            and bool(getattr(build, "communion_offered", False)))


# (MECHC96; the manager's ruling 2, 5 Dec) Waistgate's "Life and Mana Flasks can be equipped in either slot": with it a
# Mana flask may sit in Flask 1 (two Life or two Mana flasks), so a flask's pool is its BASE's (PoB's base subType Life /
# Mana; bridge.flaskData's `pool`), read here from the item text's header (its name / base lines), and FLASK_SLOTS' pool
# only for a slot with no flask or a text without one. Without the line PoB lets only a Life flask into Flask 1 and a Mana
# flask into Flask 2 (ItemsTab 2677-2682; bridge.lua's either-slot override keeps that), so every reader's answer is the
# same as before on such a build (tests/test_mechc96_coverage.py).
FLASK_BASE_POOL = re.compile(r"\b(Life|Mana) Flask\b")


def flask_pool(raw: str | None) -> str | None:
    """'Life' / 'Mana' from a flask's item text (the base named in its first name / base lines, before any property or mod
    line), or None (no text, a charm, a text without a flask base)."""
    if not raw:
        return None
    head = [line.strip() for line in raw.strip().splitlines() if line.strip()]
    if head and head[0].lower().startswith("rarity:"):
        head = head[1:]
    for line in head[:2]:
        if ":" in line or line.startswith("-"):
            break
        if m := FLASK_BASE_POOL.search(line):
            return m.group(1)
    return None


def slot_pool(slot: str, raw: str | None = None) -> str | None:
    """The pool of the flask in `slot`: its base's (flask_pool) when `raw` is given and names one, else the slot's."""
    if slot in FLASK_SLOTS and (pool := flask_pool(raw)):
        return pool
    return FLASK_SLOTS.get(slot)


def pool_slots(equipped: dict | None, pool: str) -> list[str]:
    """Flask slots holding a `pool` flask by its base (both with Waistgate's two of a kind); the slot FLASK_SLOTS gives the
    pool when none does (an empty slot: the same answer as before)."""
    equipped = equipped or {}
    found = [s for s in FLASK_SLOTS if (o := equipped.get(s)) is not None
             and slot_pool(s, getattr(o, "raw", None)) == pool]
    return found or [s for s, p in FLASK_SLOTS.items() if p == pool]


def pool_slot(equipped: dict | None, pool: str) -> str | None:
    """The first slot pool_slots gives (readers that take one flask of a pool), or None."""
    return next(iter(pool_slots(equipped, pool)), None)


def is_flask_slot(slot: str) -> bool:
    return slot in FLASK_SLOTS or slot in CHARM_SLOTS


# Flags one of several slots sets (MECHC10, task 1; an OVERCOUNT in Search.weigh_uptimes): PoB sets UsingFlask whenever
# any Life or Mana flask slot is active (CalcPerform mergeFlasks, 1726) and UsingCharm whenever any charm slot is
# (mergeCharms, 1845). Lines "during any Flask Effect" / "while using a Flask" / "while you have an active Charm" ride on
# them (ModParser 1874-1878), from the tree (Stimulants, Imbibed Power, Crystal Elixir, Heavy Draught, Lucky Rabbit Foot,
# Efficient Alchemy), jewel affixes (JewelCharmDamageWhileUsing, its radius version), essences and uniques (checked:
# game files build 26476662, every Stats id holding during_flask_effect / while_using_flask / during_any_flask /
# while_using_charm / using_flask / using_charm, non-local, against Mods.json and PassiveSkills.json; second source:
# PoB's ModCache, 48 lines on these flags). weigh_uptimes switches one part-time slot off at a time and multiplies the
# shares: with two part-time flasks (or charms) the other slot keeps the flag up in every off case, so the lines on the
# flag count whole, never at the share both are down. Charms never set UsingFlask nor flasks UsingCharm (KeywordPopups
# "Charm": "Similar to Flasks", a separate kind; the game's stats are separate, using_flask / using_charm).
SHARED_FLAGS = {"UsingFlask": tuple(FLASK_SLOTS), "UsingCharm": tuple(CHARM_SLOTS)}


def shared_flag_groups(part_time: dict) -> dict[str, list[str]]:
    """flag -> the part-time slots (`part_time`: slot -> anything, Gear.part_time's keys) that set it, where two or
    more do (one alone is weighed right already: its off case drops the flag)."""
    out = {}
    for flag, slots in SHARED_FLAGS.items():
        group = [slot for slot in slots if slot in part_time]
        if len(group) >= 2:
            out[flag] = group
    return out


def shared_flag_factor(ups: list[float], ratios: list[float], none_ratio: float) -> tuple[float, str]:
    """The multiplier to put on weigh_uptimes' product for one group of part-time slots sharing a flag: `ups` each
    slot's share of the fight, `ratios` DPS with that slot alone off / with all on, `none_ratio` DPS with the whole
    group off / with all on (one more recalculation). The product gives the all-off case the product of the single
    ratios; the true all-off case also drops the shared flag. Exact for two slots taken as used independently:
    product + prod(1 - u) x (none_ratio - prod(ratios)), returned as a factor on the product (with three, cases with
    one slot still up keep the flag, as they should, and are multiplied out as the other effects are).
    Labelled: the slots are taken as independent (the flag up 1 - prod(1 - u) of the fight). A player who staggers
    them (one used as the other ends) holds the flag up to min(1, sum u) of the fight: the upper bound, named in the
    note; charges and missing Life decide when a flask can be used, so the lower figure counts (accuracy first)."""
    product, ratio_product, down = 1.0, 1.0, 1.0
    for up, ratio in zip(ups, ratios):
        product *= up + (1.0 - up) * ratio
        ratio_product *= ratio
        down *= 1.0 - up
    if product <= 0:
        return 1.0, ""
    exact = max(product + down * (none_ratio - ratio_product), 0.0)
    flag_up = 1.0 - down
    note = (f"the slots' shared flag up {flag_up:.0%} of the fight taken as independent uses "
            f"(staggered uses: up to {min(1.0, sum(ups)):.0%}), not 100% (DPS with every one of them off x"
            f"{none_ratio:.3f}, the singles' product x{ratio_product:.3f})")
    return exact / product, note


# Uhtred's Chalice (MECHC26; PATCH_CHECK's mirror sweep, an OVERCOUNT before): "Lose 5% Life per second while you have
# no Runic Ward during Effect". PoB parses it (ModCache 8530: LifeDegenPercent 5 on Conditions NoRunicWard AND
# UsingFlask) but nothing sets NoRunicWard, so it never applied. Counted at the flask's own uptime (uptime: its charges
# and its effect's end), for a build with no Runic Ward pool (PoB's Ward 0: always none); a build with Runic Ward is taken
# to keep some up during the effect (0; LOW: its Ward spent to 0 isn't followed).
NO_WARD_DRAIN = re.compile(r"^lose (\d+(?:\.\d+)?)% life per second while you have no runic ward during effect$", re.I)


def flask_life_drain(build, gain: Charges, life: float, ward: float) -> tuple[float, str]:
    """(Life lost a second, how) from equipped flasks' "Lose N% Life per second while you have no Runic Ward during
    Effect", at each flask's uptime; (0, "") with none."""
    total, parts = 0.0, []
    for slot in FLASK_SLOTS:
        option = (getattr(build, "equipped", None) or {}).get(slot)
        if option is None:
            continue
        found = [float(m.group(1)) for line in (option.raw or "").splitlines() if (m := NO_WARD_DRAIN.match(line.strip()))]
        if not found:
            continue
        info = build.call("flaskData", raws=[option.raw])["results"][0] or {}
        up = uptime(info, gain, slot_pool(slot, option.raw))  # (MECHC96: the flask's base's pool)
        if ward > 0:
            parts.append(f"{option.name}: none (the build has {ward:,.0f} Runic Ward, taken as kept above 0 during the "
                         "effect, LOW)")
            continue
        lost = sum(found) / 100 * life * up
        total += lost
        parts.append(f"{option.name}: {sum(found):g}% of {life:,.0f} Life a second while its effect is up ({up:.0%} of "
                     f"the fight, no Runic Ward): {lost:,.1f}/s")
    return total, "; ".join(parts)


# A magic flask's cross-pool cost (MECHC38; COV41's routed OVERCOUNT): the prefixes FlaskExtraManaCostsLife1-5 "(N)%
# increased Mana Recovered" + "Removes 15% of Mana Recovered from Life when used" (Mana flasks) and FlaskExtraLifeCostsMana1-5
# "(N)% increased Life Recovered" + "Removes 15% of Life Recovered from Mana when used" (Life flasks) (game 26650308 Mods,
# stats local_flask_removes_%_of_mana_recovery_from_life_on_use / local_flask_removes_%_of_life_recovery_from_mana_on_use;
# the search rolls them: gear.py's magic_text). PoB parses the "Removes" line only in part (ModCache 9303-9304: FlaskRecovery
# BASE -15 with leftover text), so it never applies it (LANE_RULES: "PoB never applies a line it parses only in part"),
# while the increased recovery counts: the recovery was counted and its cost dropped. Counted: N% of the flask's recovery
# (recovery_per_second's own figure: its amount a use x its uses a second at the rate its charges allow) a second, taken
# from the other pool, a NEGATIVE recovery field (LifeFlaskDrain / ManaFlaskDrain, as Uhtred's Chalice's drain): the
# sustain and recovery floors take it off. "Removes" is a loss, not damage (no mitigation, no Recharge stop). The flask's
# whole listed recovery is taken as "Recovered" (a use at full pool recovers less, and removes less: the cautious side,
# MEDIUM).
CROSS_COST = re.compile(r"^Removes (\d+(?:\.\d+)?)% of (Life|Mana) Recovered from (Life|Mana) when used$", re.I)


# A flask that applies its effect CONSTANTLY is never USED (MECHC80; RESEARCH74's R74-6, constant-flask-when-used-r74.md,
# MEDIUM-HIGH): Lavianga's Spirits "This Flask cannot be Used but applies its Effect constantly" (local_flask_always_drinking)
# and Reverie's "Cannot use Life Flasks" + "Non-Unique Life Flasks apply their Effects constantly" (stat_descriptions;
# second source: GGG forum thread 3937331, players' reports). So its "when used" / "on use" lines never fire: the cost-like
# "Removes N% of <pool> Recovered from <other> when used" costs nothing (MECHB81's find: ea626b4bac's Sapping Life flask
# under Reverie was charged 15% of its constant 1,488 Life/s, -223 Mana/s), and every on-use GAIN gives nothing. The gains
# already read 0 there: every on-use reader takes the item's uses from uses_per_second, which is 0 for info "constant" and
# for Life flasks under "Cannot use Life Flasks" (checked: every uses_per_second / _item_uses / ON_USE / "when used" /
# "on use" reader in builder/search and builder/report: conditions._item_uses / _ignited_uses, assumptions' charm, Life /
# Mana flask, Consecrated Ground and ES-start readers, recovery.py's charm "when used" (charms are never constant)); the
# cross cost alone read recovery_per_second's constant figure. NOT changed (a separate, UNVERIFIED question, R74-6): lines
# keyed to a flask's EFFECT ("during any Life Flask Effect", "during Effect", Azmeri Brew's "Life Flasks also recover Mana").
NEVER_USED_WHY = ("a flask that applies constantly is never used: 'cannot be Used' / 'Cannot use Life Flasks' (game text; "
                  "forum 3937331; R74-6)")


def never_used(info: dict, gain: Charges, pool: str | None) -> bool:
    """A flask that applies constantly (Lavianga's Spirits; a non-unique Life Flask under Reverie), or a Life Flask under
    "Cannot use Life Flasks": never used, so its "when used" lines never fire (NEVER_USED's note)."""
    return bool(info.get("constant")) or reverie_constant(info, gain, pool) or (pool == "Life" and gain.life_flask_unusable)


def flask_cross_cost(build, gain: Charges) -> tuple[dict[str, float], str]:
    """({pool: its loss a second}, how) from equipped flasks' "Removes N% of <pool> Recovered from <other> when used"
    (the note above); ({}, "") with none."""
    out: dict[str, float] = {}
    parts = []
    for slot in FLASK_SLOTS:
        option = (getattr(build, "equipped", None) or {}).get(slot)
        if option is None:
            continue
        pool = slot_pool(slot, option.raw)  # (MECHC96: the flask's base's pool)
        found = [(float(m.group(1)), m.group(2).title(), m.group(3).title())
                 for line in (option.raw or "").splitlines() if (m := CROSS_COST.match(line.strip()))]
        found = [(pct, other) for pct, own, other in found if own == pool and other != pool]
        if not found:
            continue
        info = build.call("flaskData", raws=[option.raw])["results"][0] or {}
        recovered = recovery_per_second(info, gain, pool, option.raw, own=True)
        if never_used(info, gain, pool):  # (MECHC80: NEVER_USED's note; MECHB81's ea626b4bac, RESEARCH74 R74-6)
            would = sum(pct for pct, _ in found) / 100 * recovered
            parts.append(f"{option.name}: its \"when used\" removal costs nothing: {NEVER_USED_WHY} (if it fired on the "
                         f"constant {recovered:,.1f} {pool}/s: {would:,.1f}/s from {found[0][1]}; MEDIUM-HIGH)")
            continue
        for pct, other in found:
            lost = pct / 100 * recovered
            out[other] = out.get(other, 0.0) + lost
            parts.append(f"{option.name}: {pct:g}% of its {recovered:,.1f} {pool} recovered a second removed from "
                         f"{other}: {lost:,.1f}/s")
    return out, "; ".join(parts)


# Last Stand and its small (MECHC42; MECH89's never-on rows, 3.0 + 0.5, an UNDERCOUNT): "N% increased Attack Damage while
# you have no Life Flask uses left" (PoB: Damage INC under Condition NoLifeFlaskUsesLeft, ModParser 1887, set only by its
# configuration box, which nothing set: 0 before). The stat attack_damage_+%_when_no_remaining_life_flask_uses has two
# carriers, Last Stand and "Attack Damage while no remaining Life Flasks" (checked: every Stats id holding flask_uses /
# no_ ... flask / remaining ... flask and their Mods, PassiveSkills, skill stat sets and Soul Core users, game 26650308;
# PoB's ModCache holds the condition on these two lines only, and no Calc module sets it). The share of the fight the Life
# Flask has no use left, from the build's own flask model (uses_per_second):
# - a Life Flask whose uses are paid for by its generated charges (drunk the moment a use fills, as uses_per_second has
#   it): no use left all fight, 1 (MEDIUM; since MECHC66 its starting uses are in that rate, STOCK: a full flask holds uses while they last);
# - one held back by the pool's dips below full (it can't be drunk at full Life, so its charges fill up): uses left all
#   fight, 0 (the lower reading);
# - Life Flasks that can't be used (Reverie) or one waiting for a kill: its charges stay, 0;
# - no Life Flask equipped: 1, the literal reading (no Life Flask, so no use left; UNVERIFIED in game: if the line needs an
#   equipped flask, 0; both in the row).
# RESEARCH33 R33-3 (last-stand-no-life-flask-uses.md): a Life Flask holding fewer charges than one use is "no uses left":
# ON, MEDIUM-HIGH. No Life Flask equipped: UNSETTLED, leaning ON (MEDIUM-LOW; a 2025 forum report says the node "isn't
# working", no setup given). The manager's 11:30 ruling: keep the literal reading in the headline (CLAUDE.md: never zero
# on an unverified reading), with the play line marked "no Life Flask equipped*" and a "without it" row, MEDIUM-LOW.
NO_LIFE_USES = re.compile(r"^(\d+(?:\.\d+)?)% increased Attack Damage while you have no Life Flask uses left$", re.I)
# The play guide's "without it" row (MECHC43, the manager's ruling on R33-3: "X DPS without it, Y with it"): the guide
# sets this switch False on build.objective for one trial (the no-flask reading off), re-settles, reads the DPS, puts it
# back (play_guide.last_stand_row; the route raised_row / orb_near_row use).
FLASKLESS_READING = "last_stand_flaskless_reading"
FLASKLESS_PLAY = "No Life Flask equipped*"


def no_life_uses_share(build, gain: Charges | None = None) -> tuple[float, str]:
    """(share of the fight with no Life Flask use left, how) (the note above)."""
    option = (getattr(build, "equipped", None) or {}).get(pool_slot(getattr(build, "equipped", None), "Life"))
    if option is None:
        if getattr(getattr(build, "objective", None), FLASKLESS_READING, True) is False:
            return 0.0, "no Life Flask equipped, read as needing one (the play guide's \"without it\" trial)"
        return 1.0, ("no Life Flask equipped, so no use left (the literal reading, UNVERIFIED: if the line needs an "
                     "equipped Life Flask, 0)")
    gain = gain if gain is not None else Charges.of(build)
    info = build.call("flaskData", raws=[option.raw])["results"][0] or {}
    if gain.life_flask_unusable or not info.get("kind") or info.get("constant") or KILL_TRIGGER in (option.raw or "").lower():
        return 0.0, f"{option.name} can't be drunk against a lone boss, so its charges stay: uses left all fight"
    used = charges_per_use(info, gain)
    paid = drink_charges(info, gain, "Life") / used if used > 0 else 0.0
    dips = pool_dips(gain, "Life")
    if dips is not None and dips[0] < paid:
        return 0.0, (f"{option.name} fills {paid:.3f} uses/s but is drunk only at {dips[0]:.3f} dips/s below full Life "
                     f"({dips[1]}): it can't be drunk at full Life, so it holds uses (the lower reading)")
    return 1.0, (f"{option.name} drunk the moment a use fills ({paid:.3f} uses/s, {used:g} charges each): no use left "
                 "all fight (MEDIUM; its starting uses are in that rate, STOCK)")


def no_life_uses_model(build, texts: list[str], gain: Charges | None = None) -> tuple[list[dict], list[dict]]:
    """Last Stand's lines as plain "N% increased Attack Damage" at the share no_life_uses_share gives, and its row."""
    from builder.search import models

    value = sum(float(m.group(1)) for t in texts if (m := NO_LIFE_USES.match(t.strip())))
    if value <= 0:
        return [], []
    share, how = no_life_uses_share(build, gain)
    mods = [models.line("1% increased Attack Damage", value * share)] if share > 0 else []
    flaskless = (getattr(build, "equipped", None) or {}).get(pool_slot(getattr(build, "equipped", None), "Life")) is None
    rows = [{
        "label": f"{value:g}% increased Attack Damage while you have no Life Flask uses left*",
        "value": f"{value * share:g}% ({share:.0%} of the fight)",
        "basis": f"{how}; PoB counts none (its box is never set)",
        "play": (f"{FLASKLESS_PLAY}: {value:g}% increased Attack Damage on the literal reading (R33-3, MEDIUM-LOW)"
                 if flaskless else
                 f"Drink your Life Flask the moment a use fills: with it {value:g}% increased Attack Damage, holding a "
                 "use back 0%."),
        "confidence": ("MEDIUM-LOW (R33-3: with no Life Flask equipped UNSETTLED, leaning on)" if flaskless else
                       "MEDIUM-HIGH (R33-3: fewer charges than one use is no uses left)")}]
    if flaskless:  # (the DPS without it: the play guide's row, play_guide.last_stand_row)
        rows.append({"label": "Without it (if the line needs an equipped Life Flask)*",
                     "value": "0% increased Attack Damage (the DPS without it: the play guide's Last Stand row)",
                     "basis": "R33-3: the no-flask case is unsettled (a 2025 forum report says the node isn't working); "
                              "the headline keeps the literal reading (the manager's 11:30 ruling)",
                     "confidence": "MEDIUM-LOW", "play": "Equip any Life Flask to be sure of it: 0% if not"})
    return mods, rows


# Flasks whose use adds damage (MECHC71; THE USER, 27 Nov ~10:45: "melting maelstrom should probably count as an active
# button press since it directly contributes to damage ... if there are any [other flasks], they should count toward the
# number of buttons as well"; memory poe2-build-priorities: flasks drunk only for recovery stay free). For SEARCH's
# button count (gems.DAMAGE_FLASK_INPUTS / damage_flask_buttons). The exhaustive search (checked: game 26650308 Stats
# ids holding flask / charm with a damage, speed, penetration, crit, Rage, charge, projectile or "hit" word, every use in
# Mods (all domains: items, uniques, jewels, essences, corruptions) and PassiveSkills; PoB v0.23.1 Data/Uniques/*.lua
# every unique (flask.lua whole, the rest's flask lines), ModItem / ModJewel / ModRunes / ModCorrupted, TreeData/0_5
# tree.json every node; second source poe2db Life_Flasks / Mana_Flasks, 27 Nov: the same six unique flasks, none marked
# deprecated; patch notes --history "Melting Maelstrom" (0.4.0 100%, 0.5.0 "unable to hit enemies" fixed),
# "during any Flask Effect"):
# - A flask's OWN line that deals damage: Melting Maelstrom alone ("Every 3 seconds during Effect, deal 100% of Mana
#   spent ... as Chaos Damage", UniqueFlaskDealChaosDamageNova1; the six current unique flasks are Blood of the Warrior,
#   Olroth's Resolve, Opportunity, Lavianga's Spirits, Uhtred's Chalice, Melting Maelstrom; flask affixes, Domain 2,
#   are recovery, charges and duration only). The other "flask deals / gains" stats (Lion's Roar's
#   ..._final_during_flask_effect, local_flask_gain_power / frenzy_charges_on_use, additional projectiles, consecrated
#   ground crit, damage over time / penetration during effect: FlaskGainPowerChargeUniqueFlask2 and their kind) sit on
#   no current item (checked: no PoB unique carries them; poe2db's six) and no essence row (Essences / EssenceMods hold
#   none of the ...DuringFlaskEffectEssence1 mods): PoE1 leftovers.
# - A flask's own line that adds Rage: Blood of the Warrior ("Gain (3-5) Rage when Hit by an Enemy during effect", "No
#   Inherent loss of Rage during effect"); Rage "grants 1% more Attack damage per 1 Rage" (KeywordPopups Rage), so it
#   adds damage to attacks.
# - The build's own lines that a drink turns on (PoB's UsingFlask / UsingLifeFlask / UsingManaFlask flags; current
#   sources): "during any Flask Effect" (Stimulants, Imbibed Power x2, Crystal Elixir; ring affixes "(20-55)% increased
#   Spell Damage" / "(8-19)% increased Cast Speed during any Flask Effect", SpellDamage / CastSpeedDuringManaFlaskEffect1-6
#   on rings and genesis_tree_caster); Mana flask only: Wellspring "during Effect of any Mana Flask", Arcane Mixtures
#   "if you've used a Mana Flask Recently"; Life flask only: Blood of Rage "Gain 8 Rage when you use a Life Flask".
#   Not damage: Movement Speed, Chaos Resistance, Physical Damage Reduction during the effect; Zerphi's Genesis' Cost
#   Efficiency (more casts only where Mana runs short: not counted as a damage line, said). Last Stand's "while you have
#   no Life Flask uses left" rewards NOT drinking (no_life_uses_model). Charms: "automatically trigger ... when a
#   specific condition is met" (KeywordPopups Charm): never a press, so their damage lines (Lucky Rabbit Foot, the
#   charm-damage jewel affixes, Beira's Anguish's Ignited Ground, The Black Cat, the charge / Rage / Onslaught charms)
#   add no button. The Lethal Draw (a quiver) consumes Life flask charges on Bow Attacks: no press.
# - Flasks used without a press in 0.5: Lavianga's Spirits ("cannot be Used but applies its Effect constantly"),
#   Opportunity ("Cannot be Used manually", used on a Perfect Timing release), and Reverie's non-unique Life Flasks
#   (constant): none is a button whatever it adds (trigger_only / info "constant" / reverie_constant).
# Whether a matched line moves THIS build's DPS: the slot's measured loss where weigh_uptimes switched it off
# (inner.uptime_rows, "flaskSlot:<slot>:<name>": DPS with it on x (1 - ratio)); Melting Maelstrom's pulses
# (objective.added_parts) where the slot is up the whole fight; only lines that reach the main skill's kind (an Attack
# line on an Attack, a Spell line on a Spell: reaches_main); a match with no measurement counts (labelled: the
# button cap is a hard rule, so a possible damage flask is counted rather than hidden). A measured loss of 0 frees a
# slot whose damage is a BUILD line it turns on; never one whose OWN line deals damage or adds Rage (DAMAGE_OWN: Melting
# Maelstrom, Blood of the Warrior): THE USER, 29 Nov ~08:45 (LANE_RULES "OWN-LINE DAMAGE FLASKS ALWAYS COUNT AS BUTTONS"):
# they "count as a button whenever the build picks them, whatever the reason: you don't pick that flask for it's life
# recovery, that an ancillary effect". (MECHC86: before, Blood of the Warrior on a spell build, 2b75e's delivered 0238 on
# Ice Nova, read its weigh row's ratio 1.0, so the row was dropped and the button list was empty.) Such a row carries
# "own": True and its measured "dps" as read (0 included); the button count reads "own" (gems.damage_flask_buttons).
DAMAGE_OWN = [
    (re.compile(r"^Every \d+(?:\.\d+)? seconds during Effect, deal \d+(?:\.\d+)?% of Mana spent", re.I),
     "deals Chaos damage to enemies near you (its own line)"),
    (re.compile(r"^Gain \(?[\d.]+(?:-[\d.]+)?\)? Rage when Hit by (?:an Enemy|a Target) during effect$", re.I),
     "Rage when hit during its effect (1% more Attack damage per Rage)"),
    (re.compile(r"^No Inherent loss of Rage during effect$", re.I), "no Rage loss during its effect"),
]
DAMAGE_WORDS = re.compile(r"Damage|Attack Speed|Cast Speed|Attack and Cast Speed|Penetrat|Critical|Rage|Projectile", re.I)
NOT_DAMAGE_WORDS = re.compile(r"Movement Speed|Resistance|Damage Reduction|Damage taken|Cost Efficiency|Recoup", re.I)
DAMAGE_BUILD = {  # pool the line needs (None: either flask) -> what turns it on
    None: re.compile(r"during any Flask Effect|while using a Flask", re.I),
    "Mana": re.compile(r"during (?:the )?Effect of any Mana Flask|during any Mana Flask Effect|"
                       r"if you've used a Mana Flask Recently", re.I),
    "Life": re.compile(r"during (?:the )?Effect of any Life Flask|during any Life Flask Effect|"
                       r"if you've used a Life Flask Recently|when you use a Life Flask", re.I),
}
DAMAGE_FLASKS_FIELD = "damageFlasks"  # (the result facts' name SEARCH44 reads: constraints.player_buttons)
# Support gems whose OWN stat set turns a damage line on during a flask's effect (MECHC73; AUDIT43's A43-1: the search
# above read item mods and passives but no gem stat set, and missed Uhtred's Rite, a 0.5.0 lineage support). Their lines
# are gem stats, not build lines, so sourceLines never carries them: support_flask_texts gives each its game text for
# damage_flask_reasons. (checked: game 26650308 Stats ids holding flask / charm (644), every use in GrantedEffectStatSets
# (Implicit / Constant stats) and GrantedEffectStatSetsPerLevel (Additional / Float stats), skills and supports, player
# and monster, and GrantedEffectQualityStats (scratch/mechc73/flask_gem_stats.py): the one stat set with a damage stat gated
# on a flask's effect is SupportUhtredsRitePlayer, support_uhtreds_chalice_damage_+%_final_during_life_flask 20 (constant;
# gem_stat_descriptions: "Supported Skills deal {0}% more damage during effect of any Life [Flask]"; PoB applies it:
# Data/Skills/other.lua, Damage MORE on Condition UsingLifeFlask). The rest are charge gain, recovery, throws, or a flask's
# charges consumed on skill use (Ambrosia, Concoct: drained by the skill, not a drink: no press); its Mana-flask stat is
# Mana Cost Efficiency (NOT_DAMAGE_WORDS). Second source: patch notes 0.5.0 "New Lineage Support: Uhtred's Rite"
# (--history "Uhtred": no later change to it); PoB v0.23.1 other.lua carries the same stat set.)
# ALTERNATE gem quality is live in 0.5 through the Gemling Legionnaire notable Advanced Thaumaturgy ("Gem Quality grants
# Socketed Skills an additional effect", ascendancy_gemling_enable_thaumaturgy_quality_stats; PoB: GemlingQuality ->
# env.useAltGemQualityStats) (checked: game 26650308 Stats ids holding thaumaturgy / alternate_quality / quality_stats and
# their PassiveSkills / Mods users: the notable AscendancyMercenary3Notable4 alone carries that stat (the other ids are
# Heist, item drops and the Thaumaturgy rotation unique); patch notes 0.5.0 "now grants Gem Quality grants Socketed Skills
# an additional effect. All gems in the game now have an additional quality stat", fixes to it to 0.5.5). Among the
# AltStats (all 429 GrantedEffectQualityStats rows carry one) the flask-gated ones are Alchemist's Boon's (its Persistent
# Aura): alchemists_boon_attack_speed_granted_+%_during_life_flask / ..._cast_speed_granted_+%_during_mana_flask, 1 a
# quality point each (AltStatValuesPermille 1000; PoB act_dex.lua: Speed INC on UsingLifeFlask / UsingManaFlask).
SUPPORT_FLASK_DAMAGE = {  # support gem -> its line (the game's text, its constant value)
    "Uhtred's Rite": "Supported Skills deal 20% more damage during effect of any Life Flask",
}
ALT_QUALITY_LINE = re.compile(r"^Gem Quality grants Socketed Skills an additional effect$", re.I)
ALT_QUALITY_FLASK = {  # active gem -> its alternate-quality lines, "{q}" its quality (1 a point)
    "Alchemist's Boon": ("{q}% increased Attack Speed during effect of any Life Flask",
                         "{q}% increased Cast Speed during effect of any Mana Flask"),
}


def support_flask_texts(groups: list[dict], main_index: int | None, alt_quality: bool = False) -> list[str]:
    """The SUPPORT_FLASK_DAMAGE lines of the supports socketed, enabled, in an enabled group whose damage the headline
    counts (the main skill's group, or a Full DPS group). Labelled: a Full DPS side skill's share isn't weighed here (the
    slot's measured loss, where weigh_uptimes measured it, decides as for any line). With `alt_quality` (Advanced
    Thaumaturgy allocated: ALT_QUALITY_LINE among the build's lines) also ALT_QUALITY_FLASK's lines of an enabled gem with
    quality in any enabled group (a Persistent Aura on the player: its group's damage doesn't matter)."""
    texts = []
    for group in groups or []:
        if group.get("enabled") is False:
            continue
        counted = group.get("index") == main_index or group.get("fullDPS")
        for gem in group.get("gems") or []:
            name = gem.get("name")
            if not gem.get("enabled", True):
                continue
            if counted and gem.get("support") and name in SUPPORT_FLASK_DAMAGE:
                texts.append(f"{name}: {SUPPORT_FLASK_DAMAGE[name]}")
            quality = int(float(gem.get("quality") or 0))
            if alt_quality and not gem.get("support") and name in ALT_QUALITY_FLASK and quality > 0:
                texts += [f"{name} (Advanced Thaumaturgy): {line.format(q=quality)}" for line in ALT_QUALITY_FLASK[name]]
    return list(dict.fromkeys(texts))


ATTACK_ONLY = re.compile(r"\bAttack(?! and Cast)|\bRage\b", re.I)  # (Rage: "1% more Attack damage per 1 Rage")
SPELL_ONLY = re.compile(r"\bSpell\b|(?<!Attack and )\bCast Speed", re.I)


def reaches_main(text: str, main_types: set | None) -> bool:
    """Whether a line can add to the main skill's damage by its kind: an Attack-only line (or Rage) needs an Attack, a
    Spell / Cast Speed line a Spell (the main skill's types, context.skill_types_of; None: not known, kept). MECHC71's
    2b75e probe: Crystal Elixir's "Elemental Damage with Attack Skills" on an Ice Nova build. Labelled: the main skill
    only, as the headline (a side skill of the other kind isn't read)."""
    if not main_types:
        return True
    if ATTACK_ONLY.search(text) and "Attack" not in main_types:
        return False
    return not (SPELL_ONLY.search(text) and "Spell" not in main_types)


def damage_flask_reasons(raw: str, pool: str | None, texts: list[str], main_types: set | None = None) -> list[str]:
    """Why drinking this flask adds damage: its own lines (DAMAGE_OWN) and the build's lines its effect or use turns on
    (DAMAGE_BUILD for its pool, damage words only), each where it reaches the main skill's kind (reaches_main).
    Empty: a recovery-only flask."""
    reasons = []
    for line in (raw or "").splitlines():
        for pattern, why in DAMAGE_OWN:
            if pattern.search(line.strip()) and reaches_main(why if "Rage" in why else "", main_types):
                reasons.append(why)
    for text in texts:
        if not DAMAGE_WORDS.search(text) or NOT_DAMAGE_WORDS.search(text) or not reaches_main(text, main_types):
            continue
        if any(pattern.search(text) for key, pattern in DAMAGE_BUILD.items() if key is None or key == pool):
            reasons.append(f"turns on '{text}'")
    return list(dict.fromkeys(reasons))


def pressed(info: dict, raw: str, gain: "Charges | None", pool: str | None) -> bool:
    """A flask the player drinks by hand: not a charm, not "Cannot be Used manually", not constant (Lavianga's Spirits,
    Reverie's non-unique Life Flasks)."""
    if trigger_only(info, raw) or info.get("constant"):
        return False
    return not (gain is not None and reverie_constant(info, gain, pool))


def damage_flasks(slots: dict[str, tuple[str, str, dict]], texts: list[str], gain: "Charges | None" = None,
                  measured: dict[str, float] | None = None, added: dict[str, float] | None = None,
                  main_types: set | None = None) -> list[dict]:
    """The equipped, pressed flasks whose use adds damage (the block above): `slots` slot -> (name, raw text, flaskData
    info) for Flask 1 / Flask 2; `texts` the build's line texts; `measured` slot -> DPS lost with that slot off (weigh_uptimes'
    rows); `added` objective.added_parts. Each: {"slot", "name", "dps" (None: not measured), "why" [reasons]}."""
    measured, added = measured or {}, added or {}
    out = []
    for slot in sorted(slots):
        pool = slot_pool(slot, slots[slot][1])  # (MECHC96: the flask's base's pool)
        if pool is None:
            continue
        name, raw, info = slots[slot]
        if not pressed(info or {}, raw, gain, pool):
            continue
        why = damage_flask_reasons(raw, pool, texts, main_types)
        own = own_damage_lines(raw)
        # (MECHC86: THE USER's 29 Nov rule above) an own line counts whether or not it reaches the main skill's kind
        why = list(dict.fromkeys([*why, *(f"{w} (no damage to this build's main skill: a button all the same, THE "
                                          "USER 29 Nov)" for w in own if w not in why)]))
        if not why:
            continue
        dps = measured.get(slot)
        if dps is None and any(DAMAGE_OWN[0][0].search(line.strip()) for line in (raw or "").splitlines()):
            dps = added.get("Melting Maelstrom")  # (its pulses, a slot up the whole fight: objective.set_added's name)
        if dps is not None and dps <= 0 and not own:
            continue  # (measured: this build's DPS doesn't move with its build line)
        out.append({"slot": slot, "name": name, "dps": dps, "why": why, **({"own": True} if own else {})})
    return out


def own_damage_lines(raw: str) -> list[str]:
    """(MECHC86) What the flask's OWN lines add (DAMAGE_OWN's reasons), whatever the main skill: such a flask is always a
    button when picked (THE USER, 29 Nov)."""
    return list(dict.fromkeys(why for line in (raw or "").splitlines() for pattern, why in DAMAGE_OWN
                              if pattern.search(line.strip())))


def damage_flasks_of(search) -> list[dict]:
    """damage_flasks for a search state (inner.Search): its equipped flasks, its line texts, the DPS each part-time flask
    slot's off case lost (uptime_rows) and the added parts (Melting Maelstrom's pulses)."""
    build, gear = search.build, getattr(search, "gear", None)
    capped = getattr(build, "capped_flasks", None) or {}  # (SEARCH44: a slot the button cap keeps off)
    slots = {}
    for slot in FLASK_SLOTS:
        option = build.equipped.get(slot)
        if option is None or slot in capped:
            continue
        info = (gear.flask_info([option.raw])[0] if gear is not None else {}) or {}
        if gear is not None and not gear.counts(slot, info, option.raw):
            continue  # (switched off: up under FLASK_ON of the fight)
        slots[slot] = (option.name, option.raw, info)
    if not slots:
        return []
    on = build.objective.dps(build.stats) if getattr(build, "stats", None) else 0.0
    measured = {}
    for row in getattr(search, "uptime_rows", []) or []:
        var = row.get("var", "")
        if var.startswith("flaskSlot:"):
            slot = var.split(":")[1]
            measured[slot] = max(on * (1.0 - float(row.get("ratio", 1.0))), 0.0)
    from builder.search.context import skill_types_of

    main = getattr(getattr(search, "conditions", None), "main_skill", None)
    types = set(skill_types_of(getattr(build, "ctx", None), main)) or None
    group = build.main_group()  # (MECHC73, A43-1: the supports' own flask lines, support_flask_texts)
    lines = _texts(build)
    texts = lines + support_flask_texts(build.groups(), group.get("index") if group else None,
                                        any(ALT_QUALITY_LINE.match(text.strip()) for text in lines))
    return damage_flasks(slots, texts, getattr(gear, "charges", None), measured,
                         getattr(build.objective, "added_parts", {}) or {}, types)


# (COV74, a NEW function in COV-A's own section; the hook into uses_per_second is ROUTED to MECH-C) A flask's or charm's
# OWN "N% Chance to gain a Charge when you kill an enemy" (stat local_%_chance_to_gain_flask_charge_on_kill: Mods
# UniqueFlaskChanceRechargeOnKill1 / 2 (20-25: Beira's Anguish, Nascent Hope, PoB Data/Uniques/flask.lua) and the affixes
# FlaskChanceRechargeOnKill1-3 (21-35), Mods domain 2; game 26650308). PoB leaves it unparsed (ModCache: leftover "a
# Charge"), and charges_per_second reads only KILL_CHARGES_NORMAL per kill. 'A Charge' is the item's own charge (COV12 read
# it as a Power / Frenzy / Endurance one: corrected in ledger uniques-charge-on-kill). Kills are the boss preset's adds
# the build kills (gain.add_kills, models.kill_rate); Devour's corpses (corpse_kills) are not kills: not counted. A lone
# boss gives none (its death ends the fight).
LOCAL_KILL_CHARGE = re.compile(r"^\s*(\d+(?:\.\d+)?)% chance to gain a charge when you kill (?:an enemy|a target)\s*$", re.I | re.M)


def local_kill_charges(raw: str, gain: Charges) -> float:
    """The item's own charges a second from its "N% Chance to gain a Charge when you kill an enemy" lines (summed),
    before "increased Flask / Charm Charges gained": N% x the adds killed a second."""
    chance = sum(float(m.group(1)) for m in LOCAL_KILL_CHARGE.finditer(raw or ""))
    return min(chance, 100.0) / 100 * max(number_or_zero(gain.add_kills), 0.0) if chance > 0 else 0.0


def number_or_zero(x) -> float:
    try:
        return float(x or 0.0)
    except (TypeError, ValueError):
        return 0.0


# (MECHC103, R10, 1.0.0 line 1364, an UNDERCOUNT under 1.0) Uhtred's Rite: "Now grants Supported Skills 20% more Damage if
# you've used a Life Flask in the past 8 seconds (previously during flask effect)". PoB (0.5 data) applies the 20% on
# Condition UsingLifeFlask (other.lua SupportUhtredsRitePlayer), so it rides the Life flask's effect share. Under 1.0 the
# supported main skill gets 20% x the share of the fight within 8 s of a Life flask use: min(1, uses a second x 8) (uses
# paced by its charges: flasks.uses_per_second), as one always-on MORE, and PoB's flask-gated 20% is cancelled on that
# skill (a MORE of 1/1.2 - 1 on the same condition). Its "20% increased Mana Cost Efficiency if you've used a Mana Flask in
# the past 8 seconds" is uhtred_rite_mana_10's (REWORK1). No Life flask, or one that can't be used: 0.
UHTRED_RITE_10 = "Uhtred's Rite"
UHTRED_RITE_MORE = 20.0  # (1.0.0 line 1364)
UHTRED_RITE_PAST = 8.0  # (1.0.0 line 1364) seconds after a Life flask use


def uhtred_rite_10(build, main: str | None) -> tuple[list[dict], list[dict]]:
    """(PoB mods, rows) for 1.0's Uhtred's Rite on the main skill (the note above); ([], []) under the 0.5 rules or
    without the support in the main skill's group."""
    from builder import rules10
    from builder.search import models

    if not rules10.on() or not main:
        return [], []
    group = build.main_group() or {}
    if not any(g.get("name") == UHTRED_RITE_10 and g.get("enabled", True) for g in group.get("gems") or []):
        return [], []
    slot = pool_slot(getattr(build, "equipped", None) or {}, "Life")
    option = (getattr(build, "equipped", None) or {}).get(slot) if slot else None
    rate, how = 0.0, "no Life flask equipped"
    if option is not None and getattr(option, "raw", None):
        info = build.call("flaskData", raws=[option.raw])["results"][0] or {}
        rate, used = uses_per_second(info, Charges.of(build), option.raw, "Life")
        how = f"{option.name}, used {used}"
    share = min(1.0, max(rate, 0.0) * UHTRED_RITE_PAST)
    # (GAP6, AUDIT83 A80-35 D7: an UNDERCOUNT x1/1.2 over PoB's 1.0 data) The cancel is for PoB's 0.5 data only, whose
    # support_uhtreds_chalice_damage_+%_final_during_life_flask PoB maps to its flask-gated 20%. The overlay's gem carries
    # 1.0's ..._if_used_life_flask_in_past_8_seconds 20 instead, which no statMap or SkillStatMap row reads (checked:
    # the overlay's other.lua SupportUhtredsRitePlayer maps only the old id; vendor SkillStatMap / Modules and engine/
    # have no "uhtreds_chalice"), so PoB applies nothing there to cancel.
    cancel = models.pob_data_05()
    mods = [models.raw_mod("Damage", "MORE", 100 * (1 / (1 + UHTRED_RITE_MORE / 100) - 1), main,
                           tag="UhtredRite10", condition="UsingLifeFlask")] if cancel else []
    if share > 0:
        mods.append(models.raw_mod("Damage", "MORE", UHTRED_RITE_MORE * share, main, tag="UhtredRite10"))
    rows = [{"label": "Uhtred's Rite (1.0): a Life flask in the past 8 s*",
             "value": f"{UHTRED_RITE_MORE * share:.1f}% more damage on average ({share:.0%} of the fight)",
             "basis": (f"1.0.0 line 1364: 20% more Damage if you've used a Life Flask in the past 8 seconds; {how}: "
                       f"min(1, {rate:.3f} uses/s x 8 s) = {share:.0%}; "
                       + (f"PoB's during-effect 20% cancelled on {main}" if cancel else
                          "PoB's 1.0 data applies none of it (its 1.0 stat unmapped)")),
             "confidence": "MEDIUM (uses paced by charges) (RE-CHECK at 1.0)", "play": "Drink the Life flask at least every 8 s"}]
    return mods, rows


# (REWORK1, an OVERCOUNT over PoB's 0.5 data, an UNDERCOUNT over its 1.0 data) Uhtred's Rite's other 1.0 line: "20%
# increased Mana Cost Efficiency if you've used a Mana Flask in the past 8 seconds" (the 1.0 export 27331740:
# base_mana_cost_efficiency_+%_if_used_mana_flask_in_past_8_seconds 20; 0.5's ..._during_mana_flask 20, which PoB maps to
# ManaCostEfficiency INC on Condition UsingManaFlask). The overlay maps only the old id, so PoB's 1.0 data applies none of
# it; its 0.5 data applies it for the Mana flask's effect share. Both stats sit on SupportUhtredsRitePlayer alone among
# PoB's data (checked: a grep of vendor 0.5 and overlay 1.0 Data/, 12 Dec 2026). Under the 1.0 rules: on each skill the
# support is in a group with (activeSkills' supportStats, either id), 20% x min(1, Mana flask uses a second x 8 s) as one
# always-on ManaCostEfficiency INC (an average: PoB divides the cost by 1 + efficiency, so the average of the cost is a
# little higher than this gives, named), and over 0.5 data PoB's flask-gated 20% taken back. No Mana flask: 0.
UHTRED_MANA_STATS = ("base_mana_cost_efficiency_+%_during_mana_flask",
                     "base_mana_cost_efficiency_+%_if_used_mana_flask_in_past_8_seconds")
UHTRED_MANA_EFF = 20.0  # (both data sets' value)


def uhtred_rite_mana_10(build) -> tuple[list[dict], list[dict]]:
    """(PoB mods, rows) for 1.0's Uhtred's Rite Mana Cost Efficiency on each skill it supports (the note above); ([], [])
    under the 0.5 rules or without the support."""
    from builder import rules10
    from builder.search import models

    if not rules10.on():
        return [], []
    rows = []
    for row in build.call("activeSkills", supportStats=list(UHTRED_MANA_STATS))["skills"]:
        have = sum(number_or_zero((row.get("supportStats") or {}).get(s)) for s in UHTRED_MANA_STATS)
        if have > 0 and not row.get("disabled") and (row.get("name"), row.get("group")) not in {
                (r.get("name"), r.get("group")) for r in rows}:
            rows.append(row)
    if not rows:
        return [], []
    slot = pool_slot(getattr(build, "equipped", None) or {}, "Mana")
    option = (getattr(build, "equipped", None) or {}).get(slot) if slot else None
    rate, how = 0.0, "no Mana flask equipped"
    if option is not None and getattr(option, "raw", None):
        info = build.call("flaskData", raws=[option.raw])["results"][0] or {}
        rate, used = uses_per_second(info, Charges.of(build), option.raw, "Mana")
        how = f"{option.name}, used {used}"
    share = min(1.0, max(rate, 0.0) * UHTRED_RITE_PAST)
    cancel = models.pob_data_05()
    mods = []
    for row in rows:
        own = []
        if cancel:
            own.append(models.raw_mod("ManaCostEfficiency", "INC", -UHTRED_MANA_EFF, row["name"], tag="UhtredRiteMana10",
                                      condition="UsingManaFlask"))
        if share > 0:
            own.append(models.raw_mod("ManaCostEfficiency", "INC", round(UHTRED_MANA_EFF * share, 3), row["name"],
                                      tag="UhtredRiteMana10"))
        mods += models.in_group(own, row.get("group"), {row["name"]})
    names = ", ".join(sorted({r["name"] for r in rows}))
    return mods, [{
        "label": "Uhtred's Rite (1.0): Mana Cost Efficiency, a Mana flask in the past 8 s*",
        "value": f"{names}: {UHTRED_MANA_EFF * share:.1f}% increased Mana Cost Efficiency on average ({share:.0%} of the fight)",
        "basis": (f"1.0.0 line 1364: 20% increased Mana Cost Efficiency if you've used a Mana Flask in the past 8 seconds; "
                  f"{how}: min(1, {rate:.3f} uses/s x 8 s) = {share:.0%}; "
                  + ("PoB's during-effect 20% taken back" if cancel else "PoB's 1.0 data applies none of it (its 1.0 "
                                                                         "stat unmapped)")),
        "confidence": "MEDIUM (uses paced by charges; an average of the efficiency)",
        "play": "Drink the Mana flask at least every 8 s"}]


# (MECHC103, R10, 1.0.0 line 228, an UNDERCOUNT; new copies only: "Existing Items are not affected") Briskwrap: "Every 3
# seconds, Consume a Corpse in your Presence, Gain +1-3 Life Flask Charges when you Consume a Corpse, Gain +1-3 Mana Flask
# Charges when you Consume a Corpse, and 25% Chance to gain a Frenzy Charge when you Consume a Corpse" (the note's words;
# the item's exact text waits for the 11 Dec export, read loosely). Corpses: the boss preset's adds the build kills
# (gain.add_kills, as Gorge's; a lone boss: none, 0), the build's corpse skills served first (they ask their uses a
# second: corpse_users), the Briskwrap tick taking the leftovers, at most one each N s (the skills-first reading; a
# tick that races a corpse skill for the same corpse would cut that skill: not read, as the Devouring Diadem's race
# (models.diadem_take) does, an overcount of the skill where both are present, named). Each consume: the rolled Life /
# Mana Flask charges, before "increased Flask Charges gained" (added with Gorge's). The Frenzy Charge: FOR MECHCB1.
# "when you Consume a Corpse" lines on OTHER carriers are read at the same consumes (the line's words, any carrier).
# (RECHECK3D, 11 Dec 2026; RECHECK3C's helper, h_verdicts MECHC103 57) The REAL 1.0 line puts the period last: the 1.0
# export's Mods UniqueConsumeNearbyCorpse1, stat unique_body_armour_consume_nearest_corpse_in_presence_every_x_seconds 3,
# "Consume a Corpse in your Presence every 3 seconds" (the 1.0 PoB overlay's ModItemExclusive.lua 2941, the same). The
# note's order alone was read, so a real 1.0 Briskwrap's tick counted 0 (an UNDERCOUNT of its flask charges). Both orders
# are read now. ("Every 3 seconds, Consume a Corpse in your Presence to gain 1 Defiler" is another line: the anchors keep
# it out.)
BRISK_TICK = re.compile(r"^(?:Every (\d+(?:\.\d+)?) seconds?,? Consume a Corpse in your Presence|Consume a Corpse in your "
                        r"Presence every (\d+(?:\.\d+)?) seconds?)$", re.I)


def _brisk_every(text: str) -> float | None:
    """The N of a Briskwrap tick line (either order), or None."""
    m = BRISK_TICK.match(str(text).strip())
    return float(m.group(1) or m.group(2)) if m else None
BRISK_CHARGES = re.compile(r"^Gain \+?(\d+(?:\.\d+)?) (Life|Mana) Flask Charges? when you Consume a Corpse$", re.I)


def corpse_users(build) -> float:
    """The corpses a second the build's corpse skills ask (corpse_flask_charges' users: uses a second x corpses a use)."""
    from builder.search import models

    listing = getattr(build, "groups", None)
    if not callable(listing) or getattr(build, "ctx", None) is None:
        return 0.0
    gems = getattr(build.ctx, "all_gems", None) or build.ctx.gems
    asked = 0.0
    for g in (g for g in listing() if g.get("enabled", True)):
        for skill in g.get("skills") or []:
            name = skill.get("name")
            if not name or not models.CORPSE_TYPES & set((gems.get(name) or {}).get("skillTypes") or []):
                continue
            rate = next(iter(build.call("useRates", indices=[g["index"]], actives=[name])["rates"]), {}) or {}
            asked += models.number(rate.get("speed")) * (models.DEVOUR_CORPSES_A_USE if name == DEVOUR_SKILL else 1.0)
    return asked


def brisk_consumes(texts: list[str], corpses: float, asked: float) -> tuple[float, str]:
    """(corpses a second the tick consumes, how): min(1 / N, the corpses the skills leave)."""
    every = [e for t in texts or () if (e := _brisk_every(t)) is not None]
    if not every:
        return 0.0, ""
    tick = sum(1 / e for e in every if e > 0)
    spare = max(corpses - max(asked, 0.0), 0.0)
    took = min(tick, spare)
    return took, (f"a Corpse consumed every {min(every):g} s when one lies spare: {took:.3f}/s of the preset's "
                  f"{corpses:.3f} add corpses a second, after the corpse skills' {asked:.2f}/s (skills first, MEDIUM)")


def brisk_corpse_charges(build, gain: "Charges", texts: list[str]) -> "Charges":
    """`gain` with the Briskwrap tick's Life / Mana Flask charges (the note above); unchanged without its lines."""
    from dataclasses import replace

    if not any(BRISK_TICK.match(str(t).strip()) for t in texts or ()):
        return gain
    each = {"Life": 0.0, "Mana": 0.0}
    for t in texts:
        if m := BRISK_CHARGES.match(str(t).strip()):
            each[m.group(2).capitalize()] += float(m.group(1))
    if each["Life"] <= 0 and each["Mana"] <= 0:
        return gain
    took, how = brisk_consumes(texts, gain.add_kills, corpse_users(build))
    if took <= 0:
        return gain
    return replace(gain, gorge_life=gain.gorge_life + took * each["Life"], gorge_mana=gain.gorge_mana + took * each["Mana"],
                   corpse_how="; ".join(p for p in (gain.corpse_how, f"Briskwrap: {how}, x {each['Life']:g} Life / "
                                                    f"{each['Mana']:g} Mana Flask charges (1.0 text, RE-CHECK at 1.0)") if p))


# (MECHC103, R10, 1.0.0 line 1191) Bounty reworked: "Gain 5 Life Flask, Mana Flask and Charm Charges when you kill an
# enemy with Supported Skills, and Gain 10 Life Flask, Mana Flask and Charm Charges 4 seconds after you kill an enemy
# with Supported Skills": 15 of each per kill. PoB (0.5 data, sup_dex.lua SupportBountyPlayer / Two: 50% / 100% more
# charges from a killing blow) gives charges from no kill, and neither did this tool's 0.5 path read Bounty (an UNDERCOUNT
# under 0.5 rules too, left as it was: the kill charges' "more" isn't applied; named). Under 1.0, with Bounty (any of its
# names) on the main skill's group: the boss preset's adds killed a second (Charges.add_kills, the build's own kill rate,
# taken as killed by the main skill: MEDIUM) x 15 Life Flask, Mana Flask and charm charges, raised by the general
# "increased Flask Charges gained" (flasks) and the charm modifiers (charms) like any generated charge (RESEARCH101
# R101-38, MEDIUM: the headline; the unraised reading a row). Kill-only ("from kills") modifiers: not applied to it
# (R101-38: UNVERIFIED; the flasks' increases read here are the general ones). A lone boss leaves no adds: 0 (no flat rate). The charges of a kill in the fight's last 4 s are counted too
# (a rate over the fight: a small overcount, named).
# (RECHECK4, AUDIT80 A80-10) the ONE path for 1.0 Bounty's flat charges: bounty_kill_more only drops the reworked gem's
# 0.5 "more" (BOUNTY_10's note); the names and the 15 are BOUNTY_10_NAMES / BOUNTY_10_FLAT above, not a second copy.
BOUNTY_10_CHARGES = BOUNTY_10_FLAT  # (1.0.0 line 1191: 5 on the kill, 10 four seconds after)


def bounty_charges(build, gain: "Charges") -> "Charges":
    """`gain` with 1.0's Bounty charges (the note above); unchanged under the 0.5 rules, without it or without kills."""
    from dataclasses import replace

    from builder import rules10

    if not rules10.on() or gain.add_kills <= 0:
        return gain
    main_group = getattr(build, "main_group", None)
    group = main_group() if callable(main_group) else None
    if not any(n.get("name") in BOUNTY_10_NAMES and n.get("enabled", True) for n in (group or {}).get("gems") or []):
        return gain
    each = gain.add_kills * BOUNTY_10_CHARGES
    raised = 1 + gain.flask_gain_inc / 100
    return replace(gain, bounty=gain.bounty + each,
                   corpse_how="; ".join(p for p in (gain.corpse_how, (
                       f"Bounty (1.0): {gain.add_kills:.3f} add kills a second by the supported main skill x "
                       f"{BOUNTY_10_CHARGES:g} Life Flask, Mana Flask and Charm charges (5 on the kill, 10 four seconds "
                       f"after; MEDIUM) = {each:.3f} a second each before increases, {each * raised:.3f} a flask at "
                       f"your {gain.flask_gain_inc:g}% increased Flask Charges gained (RESEARCH101 R101-38: raised, the "
                       f"headline); unraised (the other reading, row only): {each:.3f}; RE-CHECK at 1.0")) if p))


# (MECHC103, R10, 1.0.0 line 828) the new keystone Trarthan Ingenuity: "You can use Grenade Skills with any Main Hand
# Martial Weapon and Grenade Skills require consuming 10 Mana Flask charges". The main skill, when it's a Grenade
# (PoB skill type Grenade), can be used only as often as the Mana flask makes 10 charges: its uses a second capped at the
# Mana flask's charges a second (charges_per_second: generated, kills, the flask's own gain) / 10, as a DPS MORE of
# cap / PoB's Speed - 1 when PoB's rate is above it; no Mana flask: no grenade (-100%). The charges the grenades take
# come off the Mana flask before the flask readers drink it (trarthan_draw / drink_charges; AUDIT66 A66-28: before, an
# OVERCOUNT of its Mana); the weapon permission is the skeleton's / GEM77's (the 11 Dec tree). The keystone isn't in PoB's 0.5 tree: this reads
# its line once the 1.0 tree gives it (wording matched loosely). 0.5 rules: nothing.
TRARTHAN = re.compile(r"grenade skills require consuming (\d+) mana flask charges", re.I)


def trarthan_draw(build, gain: "Charges", texts: list[str]) -> float:
    """(AUDIT66 A66-28) Mana Flask charges a use a Grenade main skill consumes under Trarthan Ingenuity (1.0 only), or 0.
    drink_charges takes them off the Mana flask before it is drunk: the grenades' uses a second (PoB's rate; capped by
    trarthan_ingenuity's DPS MORE when the flask can't feed them, so they take at most what it makes) x N."""
    from builder import rules10

    found = [int(m.group(1)) for t in texts or () if (m := TRARTHAN.search(t))]
    if not rules10.on() or not found or not gain.main_skill:
        return 0.0
    from builder.search.context import skill_types_of

    types = set(skill_types_of(getattr(build, "ctx", None), gain.main_skill))
    return float(max(found)) if "Grenade" in types else 0.0


def trarthan_ingenuity(build, texts: list[str], main: str | None, speed: float,
                       types: set[str]) -> tuple[list[dict], list[dict]]:
    """(PoB mods, rows) for Trarthan Ingenuity on a Grenade main skill (the note above); ([], []) otherwise."""
    from builder import rules10
    from builder.search import models

    found = [int(m.group(1)) for t in texts if (m := TRARTHAN.search(t))]
    if not rules10.on() or not found or not main or "Grenade" not in types or speed <= 0:
        return [], []
    need = max(found)
    slot = pool_slot(getattr(build, "equipped", None) or {}, "Mana")
    option = (getattr(build, "equipped", None) or {}).get(slot) if slot else None
    made, how = 0.0, "no Mana flask equipped"
    if option is not None and getattr(option, "raw", None):
        info = build.call("flaskData", raws=[option.raw])["results"][0] or {}
        made = charges_per_second(info, Charges.of(build), "Mana")
        how = f"{option.name} makes {made:.3f} charges a second"
    cap = made / need
    if cap >= speed:
        return [], [{"label": "Trarthan Ingenuity (1.0)*", "value": f"no cap: {cap:.2f} grenades a second allowed",
                     "basis": f"1.0.0 line 828: {need} Mana Flask charges a Grenade; {how}; PoB's rate {speed:.2f}/s",
                     "confidence": "MEDIUM (RE-CHECK at 1.0)", "play": ""}]
    return [models.raw_mod("DPS", "MORE", (cap / speed - 1) * 100, skill=main, tag="Trarthan10")], [{
        "label": "Trarthan Ingenuity (1.0)*", "value": f"{main} capped at {cap:.2f} uses a second (PoB: {speed:.2f})",
        "basis": (f"1.0.0 line 828: {need} Mana Flask charges a Grenade; {how}; the grenades' charges are taken off the "
                  "Mana flask before it is drunk (flasks.trarthan_draw, AUDIT66 A66-28)"),
        "confidence": "MEDIUM (RE-CHECK at 1.0)", "play": "Feed the Mana flask: every grenade spends 10 of its charges"}]
