"""(MECHR56 row 1) The pressable halves of Persistent gems: buttons and press time.

A Persistent gem is no button (constraints.NOT_A_BUTTON), but many grant a SECOND skill the player presses. Search by
meaning over the 1.0 data (game-27491293: every skill typed Persistent whose description says it is used / Commanded /
placed, scratch/mechr56/persist_meaning.py; every gem whose Persistent effect grants another effect,
scratch/mechr56/persist_desc.py), with each one's reader in the tool today (checked on mech-r1 4298f45f7):
- Already buttons and charged: Iron Ward, Plague Bearer, Savage Fury, Convalescence (constraints.PRESSED_PERSISTENT;
  inner.HIT_GATED_PRESSES), every minion Command (MECHD31: gems.pressed_commands, models.command_press_time) and the
  djinns' Commands (djinn_commands_model).
- Pressed, but no button and no press time before this module:
  - Herald of Chayula's Dreamer's Wrath (HeraldOfChayulaActivePlayer: "Use this skill to make Herald of Chayula Consume
    Decay to cause an explosion on a living target"; attackTime 600 ms). models.herald_of_chayula_gem_model counted its
    explosions with "their time not charged". Here: dreamers_wrath_press.
  - The Banners (War / Defiance / Dread: "When you have maximum Glory, you can place an inspiring Banner"; 0.5 s
    cast): constraints.PRESSED_PERSISTENT now holds them; Assumptions.glory_uses_capped charges their placing.
  - Blood Reservoir (LeechBearerActivePlayer: "Using this Skill violently expels the stored blood"; 1 s cast):
    r10_mechc2.blood_reservoir_model's presses.
- Pressed, still not charged (named, an OVERCOUNT of the main's time, small): Grim Feast's Grim Resurrection (models'
  grim_feast_revives says "its presses not charged"); Stone Ward (Titanrot Cataphract's granted skill: no model reads
  its Guard, so nothing presses it: neither its effect nor its press counted; checked: git grep "Stone Ward|StoneWard"
  over builder / engine/bridge.lua on mech-r1 4298f45f7: only the ledger's coverage line and unique_lines10's text).
  (Type / description checks below: scratch/mechr56/persist_desc.txt, every pair from the 1.0 overlay.)
- Not buttons (checked by their types / descriptions): Blink and Black Powder Blitz (they REPLACE the dodge roll: the
  dodge key, no new button), Lingering / Void / Shadow Illusion, Projected Mirage and Mirage Deadeye (on dodge roll or
  UsedByProxy), Spirits of Ngamahu / Solerai ("You cannot cast this Spell yourself": UsedByProxy), and every Triggered or
  InbuiltTrigger half (Wind Dancer, Arctic Tomb, Magma Barrier, Arcane Parry, Scapegoat, the Cultural Standards, Seething
  Metal, Explosive Transmutation, Frostflame, Chargedflame, Trail of Caltrops, Serpent Bearer, Lightless Stalker).
  Verisium Manifestations' Manifest Rune is fired by your Attack hits ("Hitting with an Attack will spend Runic Ward to
  summon"), not pressed. Summon Companion's Basic Bolt (UnloadAmmoPlayer, "Clear your active Bolt and Reload") is a
  reload utility, not a damage press: no button (UNVERIFIED whether a crossbow companion build presses it).

The provider (buttons) is registered on master_at_arms' ONE list of granted buttons, which Gems.buttons (the search's
cap) and the result's constraints.player_buttons (facts "grantedButtons") both read. Each model puts its pressed halves
on build.persistent_presses {button name: (presses a second, how)} each pass. POE2_PERSIST_PRESS=0: none of it.
"""

from __future__ import annotations

import os

from builder.search import models

PERSIST_PRESS = os.environ.get("POE2_PERSIST_PRESS", "1") != "0"
PRESSES = "persistent_presses"  # (the build attribute: {button: (presses a second, how)}, set by the models each pass)

DREAMERS_WRATH = "Dreamer's Wrath"
DREAMERS_WRATH_ID = "HeraldOfChayulaActivePlayer"
DREAMERS_WRATH_ATTACK_S = 0.6  # attackTime 600 ms at every level (1.0 overlay other.lua HeraldOfChayulaActivePlayer)
GRIM_RESURRECTION = "Grim Resurrection"  # (MECHR57 row 3: models.GRIM_PRESSES' note)
GRIM_RESURRECTION_ID = "GrimFeastResummonPlayer"
GRIM_RESURRECTION_CAST_S = 0.4  # castTime 0.4 (1.0 overlay act_int.lua GrimFeastResummonPlayer)
GRIM_RESURRECTION_COOLDOWN_S = 1.0  # cooldown 1 at every level (the same)
BLOOD_RESERVOIR = "Blood Reservoir"
BLOOD_RESERVOIR_CAST_S = 1.0  # castTime 1 (1.0 overlay other.lua LeechBearerActivePlayer)


PRESSES_LAST = "persistent_presses_last"  # (MECHR57 row 1: the last pass's, for readers that run before the models)


def reset(build) -> None:
    """Clear the pressed halves at the start of a models pass (each model sets its own again); the last pass's are kept
    as PRESSES_LAST for readers that run before the model that records them (a round behind, as every press input)."""
    try:
        setattr(build, PRESSES_LAST, dict(getattr(build, PRESSES, None) or {}))
        setattr(build, PRESSES, {})
    except AttributeError:
        pass


def last_rates(build) -> dict[str, float]:
    """(MECHR57 row 1) {button: presses a second} of the pressed halves recorded this pass, else the last pass's."""
    held = getattr(build, PRESSES, None) or {}
    if not held:
        held = getattr(build, PRESSES_LAST, None) or {}
    return {str(n): models.number(e[0]) for n, e in held.items() if isinstance(e, (tuple, list)) and e}


def record(build, name: str, rate: float, how: str) -> None:
    """Put a pressed half on the build for the button cap (a rate above 0 only)."""
    if not PERSIST_PRESS or not rate > 0:
        return
    held = getattr(build, PRESSES, None)
    if not isinstance(held, dict):
        held = {}
        try:
            setattr(build, PRESSES, held)
        except AttributeError:
            return
    held[name] = (float(rate), how)


def buttons(build) -> list[str]:
    """(master_at_arms.granted_buttons' provider) the pressed Persistent halves the build presses now."""
    if not PERSIST_PRESS:
        return []
    held = getattr(build, PRESSES, None) or {}
    return sorted(n for n, entry in held.items()
                  if isinstance(entry, (tuple, list)) and models.number(entry[0]) > 0)


def time_mods(main, share: float, what: str) -> list[dict]:
    """The time a press takes off the main skill, as models.command_press_time charges it: a "DPS" MORE on a player
    main (tagged with the consumer), the ledger's zero-effect marker on a minion main."""
    if not PERSIST_PRESS or not share > 0:
        return []
    share = min(float(share), 1.0)
    if main is not None and not getattr(main, "summon", None):
        return [{**models.raw_mod("DPS", "MORE", -100.0 * share, main.name), models.PLAYER_TIME_KEY: what}]
    return models.deducted_time(what, share, taken=False)


# Dreamer's Wrath's presses (MECHR56 row 1; THE USER's rotation step 5, "Dreamer's Wrath to pop the stacked Decay").
# The rate is the build's, from what the presses do:
# - Each press makes Herald of Chayula Consume the target's Decay into an explosion (its description).
# - ASSUMPTION (UNVERIFIED; AUDIT106 A67-511): held Decay neither expires on its own nor caps. What the data shows
#   (MECHR57, scratch/mechr57/decay_meaning.py / .txt over game-27491293's tables and the 1.0 overlay): KeywordPopups
#   Decay says nothing of a loss or a maximum ("several skills which inflict damage over time can remove Decay ... until
#   all the Decay is depleted"); the target's tracker buff (BuffDefinitions decay_tracker, Implementation DecayTracker,
#   stat current_decay) has no Maximum_Stat and BuffLimit 0; no maximum-Decay stat exists among the 36 Decay stats; the
#   one loss stat, base_decay_lost_per_minute, sits on two buffs alone (BuffDefinitions soulrend: Soulrend's debuff;
#   blight_degen); poe2db (Decay, Herald of Chayula, Soul Extraction, Soulrend pages, read 21 Dec 2026) states no cap and
#   no expiry either. Not seen: the DecayTracker's own code, so an unwritten cap or timer can't be ruled out: UNVERIFIED.
# - The "fully Decayed" indicator is NOT a cap: the game's own definition (KeywordPopups Decay) is "being fully Decayed
#   indicates that you can use a Decay removing skill for at least 3 seconds" (checked: KeywordPopups game-27491293;
#   poe2db Decay page, the same words, 21 Dec 2026): a readiness mark for a remover, not a limit on the Decay held.
# - The Decay REMOVERS (checked by meaning, decay_meaning.txt: every user of base_decay_to_consume_per_minute,
#   *_if_target_has_decay, skill_deal_X_chaos_damage_per_decay_consumed and base_decay_lost_per_minute in the stat
#   sets, Mods, PassiveSkills, BuffDefinitions and the 1.0 overlay's Skills / Mod*.lua; poe2db): Soul Extraction
#   (SoulExtractionPlayer) and Soulrend (SoulrendPlayer and its debuff, base_decay_lost_per_minute) eat Decay over time;
#   Herald of Chayula's explosions (HeraldOfChayulaExplosionPlayer: killing blows and Dreamer's Wrath) consume it at
#   once. The rest only inflict or spread it (Contagion, Essence Drain, Profane Ritual, Profane Decay, the Decay support,
#   the Decay passives and item mods; the passive decay1 moves a killed target's Decay to another; the "if target has
#   decay" stats on GrantedEffects rows are MONSTER skills (MAAS*/GA*/GS*/GT*), which consume the PLAYER's Decay, none
#   of it the boss's). REMOVERS below.
# - So, with NO remover in the build, the least presses that lose nothing under the assumption: ONE a fight, timed
#   before the kill (the Decay banked since the fight began), each taking its attack time (attackTime 0.6 s / the
#   build's attack speed: PoB's useRates on the gem's Dreamer's Wrath active; 0.6 s where no row is read). Its share of
#   the fight: press seconds / the fight's seconds (flasks.fight_length: the boss preset's pool / the build's no-flask
#   Full DPS). LOW (the assumption above; a fight with an immune phase or a kill the player can't foresee asks for more).
# - (MECHR57 row 2) WITH a remover in the build, banked Decay is eaten between presses, so one press a fight loses it:
#   Dreamer's Wrath is pressed each time the indicator shows (skill_show_decay_indicator_when_enemies_have_X_decay, 41
#   at level 1 .. 1076 at 20): Decay a second / X presses a second, each charged. LOW-MEDIUM (the game draws the mark; the
#   remover's own drain against the inflicted rate decides how often the pool really reaches it).
# - Row either way: the other reading (the indicator cadence without a remover; one a fight with one).
# With no explosion DPS (no Attack hits on the boss, or the Acolyte's node counts it): no press, no button.
DECAY_REMOVERS = ("Soul Extraction", "Soulrend")  # (the remover skills above; their gems / Rending Staff grant them)
DREAMERS_WRATH_INDICATOR = (41, 55, 74, 96, 120, 148, 178, 212, 249, 291, 337, 388, 446, 509, 580, 659, 747, 845, 955,
                            1076)  # (HeraldOfChayulaPlayer set 1, skill_show_decay_indicator_when_enemies_have_X_decay)


REMOVER_CADENCE = os.environ.get("POE2_DECAY_REMOVER_CADENCE", "1") != "0"  # (MECHR57 row 2; 0: one a fight always)
# (MECHR65, an OVERCOUNT) What a press leaves: "Consuming a Debuff on an enemy causes the enemy to be immune to that Debuff
# for 1 second" (KeywordPopups Consume, game-27491293), Decay is a Debuff (KeywordPopups Decay), and a press Consumes it
# (Herald of Chayula's description). So the Decay inflicted in that second is lost: at the indicator cadence a press comes
# once the mark is filled again AND the second is over, and the explosions keep the other seconds' Decay. One press a
# fight, timed before the kill, loses nothing (its immunity falls after the kill). MEDIUM (the text; the removers' own
# Consumes leave the same second once they deplete the Decay: not counted, an OVERCOUNT of what they and the press share).
# POE2_DECAY_IMMUNE=0: no loss, as before.
DECAY_IMMUNE = os.environ.get("POE2_DECAY_IMMUNE", "1") != "0"


def decay_kept(rate: float, removers: tuple[str, ...] = ()) -> tuple[float, str]:
    """(the share of the inflicted Decay the presses can still explode, how) at `rate` presses a second: the note above."""
    if not (DECAY_IMMUNE and REMOVER_CADENCE and removers) or rate <= 0:
        return 1.0, ""
    lost = min(rate * models.CONSUME_IMMUNE, 1.0)
    return 1.0 - lost, (f"each press leaves the boss immune to Decay for {models.CONSUME_IMMUNE:g} s (KeywordPopups Consume): "
                        f"{lost:.0%} of the Decay inflicted is lost at {rate:.3g} presses a second")


def dreamers_wrath_press(dps: float, fed: float, level: int, press_s: float, fight_s: float,
                         fight_how: str = "", removers: tuple[str, ...] = ()) -> tuple[float, float, str, str]:
    """(presses a second, share of the fight they take, how, the other reading's row) of Dreamer's Wrath (see above):
    `dps` the explosions' DPS (herald_of_chayula_gem_model), `fed` Decay a second they consume, `level` the Herald
    gem's, `press_s` one press's seconds, `fight_s` the fight's seconds, `removers` the build's Decay removers."""
    if not PERSIST_PRESS or dps <= 0 or press_s <= 0:
        return 0.0, 0.0, "", ""
    table = DREAMERS_WRATH_INDICATOR
    mark = float(table[min(max(int(level or 20), 1), len(table)) - 1])
    often = models.number(fed) / mark if mark > 0 else 0.0
    if DECAY_IMMUNE and often > 0:  # (the mark fills only after the last press's second of immunity: decay_kept's note)
        often = 1.0 / (1.0 / often + models.CONSUME_IMMUNE)
    cadence = (f"pressed each time the boss shows 'fully Decayed' ({mark:g} Decay at gem level {int(level or 20)}; the "
               f"game's mark that a remover has 3 s of Decay, not a cap"
               + (f"; each press leaves {models.CONSUME_IMMUNE:g} s of immunity first" if DECAY_IMMUNE else "")
               + f"): {often:.3g} presses a second, "
               f"{min(often * press_s, 1.0):.1%} of the fight")
    once = (f"one {press_s:.2f} s press a fight, timed before the kill (the Decay banked since the fight began; "
            "ASSUMED, UNVERIFIED: held Decay neither expires nor caps, A67-511)")
    if REMOVER_CADENCE and removers and often > 0:
        share = min(often * press_s, 1.0)
        how = (f"{cadence}, because {', '.join(removers)} in the build eat(s) the banked Decay between presses, so one "
               f"press a fight would lose it (LOW-MEDIUM)")
        row = (f"{once}: {press_s / fight_s:.2%} of the fight, losing the Decay the remover eats"
               if fight_s > 0 else once)
        return often, share, how, row
    row = cadence + (" (the reading with a Decay remover in the build)" if not removers else "")
    if fight_s <= 0:
        return 0.0, 0.0, "no fight length read (no DPS): no press charged", row
    rate = 1.0 / fight_s
    share = min(press_s / fight_s, 1.0)
    how = (f"{once}, no Decay remover in the build (Soul Extraction, Soulrend), in a {fight_s:.0f} s fight"
           + (f" ({fight_how})" if fight_how else "") + f": {share:.2%} of the fight (LOW)")
    return rate, share, how, row


def decay_removers(build) -> tuple[str, ...]:
    """(MECHR57 row 2) The Decay removers (DECAY_REMOVERS) any enabled group of the build holds, main included."""
    try:
        groups = build.groups()
    except Exception:  # noqa: BLE001 (no groups: none)
        return ()
    found = {s.get("name") for g in groups if g.get("enabled", True) for s in g.get("skills") or []}
    found |= {x.get("name") for g in groups if g.get("enabled", True) for x in g.get("gems") or []
              if x.get("enabled", True) and not x.get("support")}
    return tuple(n for n in DECAY_REMOVERS if n in found)


def dreamers_wrath_inputs(build, group: dict) -> tuple[float, str]:
    """(one press's seconds, how) for the Herald group's Dreamer's Wrath: PoB's useRates speed on that active (its 0.6 s
    attack time with the build's attack speed), else the game's 0.6 s."""
    position = next((i for i, s in enumerate(group.get("skills") or [], start=1)
                     if s.get("id") == DREAMERS_WRATH_ID or s.get("name") == DREAMERS_WRATH), None)
    if position is not None:
        try:
            rows = build.call("useRates", indices=[group["index"]], actives=[position]).get("rates") or []
            speed = models.number((rows[0] if rows else {}).get("speed"))
        except Exception:  # noqa: BLE001 (no row: the game's time)
            speed = 0.0
        if speed > 0:
            return 1.0 / speed, f"PoB's {speed:.3g} uses a second for Dreamer's Wrath"
    return DREAMERS_WRATH_ATTACK_S, f"its {DREAMERS_WRATH_ATTACK_S:g} s attack time (no PoB row read)"


def grim_resurrection_press(build, revives: float) -> tuple[float, float, str]:
    """(MECHR57 row 3; models.GRIM_PRESSES' note) (presses a second, share of the fight they take, how) of Grim
    Resurrection: one press a forced Grim revive (`revives` a second, minion_alive_model's), held to its 1 s cooldown,
    each its cast time (models.press_action on PoB's row for the Grim Feast group's granted active: its castRate with the
    build's cast speed; else the game's 0.4 s)."""
    revives = models.number(revives)
    if not PERSIST_PRESS or revives <= 0:
        return 0.0, 0.0, ""
    presses = min(revives, 1.0 / GRIM_RESURRECTION_COOLDOWN_S)
    press_s, src = GRIM_RESURRECTION_CAST_S, f"its {GRIM_RESURRECTION_CAST_S:g} s cast (no PoB row read)"
    try:
        group = next((g for g in build.groups() if g.get("enabled", True) and any(
            s.get("id") == GRIM_RESURRECTION_ID or s.get("name") == GRIM_RESURRECTION for s in g.get("skills") or [])),
            None)
        if group is not None:
            position = next(i for i, s in enumerate(group.get("skills") or [], start=1)
                            if s.get("id") == GRIM_RESURRECTION_ID or s.get("name") == GRIM_RESURRECTION)
            rows = build.call("useRates", indices=[group["index"]], actives=[position]).get("rates") or []
            got = models.press_action(rows[0]) if rows else 0.0
            if got > 0:
                press_s, src = got, f"{got:.2f} s a cast (PoB's row for it, the build's cast speed)"
    except Exception:  # noqa: BLE001 (no row: the game's time)
        pass
    share = min(presses * press_s, 1.0)
    how = (f"one press each time a minion's worth of Life is stored: {revives:.3f} forced revives a second"
           + (f", held to its {GRIM_RESURRECTION_COOLDOWN_S:g} s cooldown (a press then revives all stored since)"
              if presses < revives else "")
           + f": {presses:.3f} presses a second x {src}: {share:.2%} of the fight")
    return presses, share, how


def _register() -> None:
    from builder.preview import master_at_arms

    master_at_arms.register_buttons(buttons)


_register()


# (MECHR56 row 1) the Banners' placing effects (the gems' second effect; Assumptions.glory_uses_capped rates them)
BANNER_PLACE_IDS = frozenset({"WarBannerPlayer", "DefianceBannerPlayer", "DreadBannerPlayer"})


def placing_active(group: dict | None, whose: str | None = None) -> int | None:
    """(MECHR59) The position of a Banner group's placing effect where another active is selected (its Persistent
    reservation half: a pasted code may select it), else None. The press is the placing's, whoever charges it:
    Assumptions.glory_uses_capped, or press_model for a pressed Full DPS group (a REQUIRED Banner: MAINRULE2), which
    read the reservation half's row: no cooldown or duration, so 0 presses at rest, and once Search.press_round chose a
    rate for that half, its 1.49 s "cast" a press for the placing's 0.75 s (real PoB POE2T36703)."""
    if not PERSIST_PRESS or not group:
        return None
    skills = group.get("skills") or []
    if whose is not None:  # (MECHR59, A67-526) asked for the Banner `whose`, not for the selected skill: its placing
        return next((i for i, k in enumerate(skills, start=1) if k.get("id") in BANNER_PLACE_IDS and k.get("name") == whose),
                    None)
    at = next((i for i, k in enumerate(skills, start=1) if k.get("id") in BANNER_PLACE_IDS), None)
    selected = group.get("mainActiveSkill") or 1
    if at is None or at == selected or selected > len(skills):
        return None
    # (TRAIN189, A67-521) only the Banner's own other half: another skill of the group selected keeps its own row
    return at if skills[selected - 1].get("name") == skills[at - 1].get("name") else None
