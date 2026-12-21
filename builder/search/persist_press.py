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
BLOOD_RESERVOIR = "Blood Reservoir"
BLOOD_RESERVOIR_CAST_S = 1.0  # castTime 1 (1.0 overlay other.lua LeechBearerActivePlayer)


def reset(build) -> None:
    """Clear the pressed halves at the start of a models pass (each model sets its own again)."""
    try:
        setattr(build, PRESSES, {})
    except AttributeError:
        pass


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
# - Each press makes Herald of Chayula Consume the target's Decay into an explosion (its description). Held Decay doesn't
#   expire and has no cap (checked: KeywordPopups Decay, game-27491293: "Decay does not inherently affect the target",
#   nothing about loss or a maximum; Stats over "decay": the only loss stat, base_decay_lost_per_minute, sits on two
#   buffs alone, BuffDefinitions soulrend (Soulrend's) and blight_degen; no maximum-Decay stat exists; second source:
#   models' Decay note, MECH147's best judgment "it doesn't, a pool", RE-CHECK at 1.0). So the explosions consume every
#   Decay inflicted however rarely the player presses: herald_of_chayula_gem_model's DPS doesn't depend on the rate.
# - So the least presses that lose nothing: ONE a fight, timed before the kill (the Decay banked since the fight began),
#   each taking its attack time (attackTime 0.6 s / the build's attack speed: PoB's useRates on the gem's Dreamer's Wrath
#   active; 0.6 s where no row is read). Its share of the fight: press seconds / the fight's seconds
#   (flasks.fight_length: the boss preset's pool / the build's no-flask Full DPS). MEDIUM-LOW: a fight with an immune
#   phase or a kill the player can't foresee asks for more presses.
# - Row: pressing each time the game's "fully Decayed" indicator shows (skill_show_decay_indicator_when_enemies_have_X_decay,
#   41 at level 1 .. 1076 at 20, ~10 of the gem's own hits' Decay): Decay a second / X presses a second. That is a
#   cadence the game draws, not one the damage needs (UNVERIFIED that the indicator marks a cap: RESEARCH).
# With no explosion DPS (no Attack hits on the boss, or the Acolyte's node counts it): no press, no button.
DREAMERS_WRATH_INDICATOR = (41, 55, 74, 96, 120, 148, 178, 212, 249, 291, 337, 388, 446, 509, 580, 659, 747, 845, 955,
                            1076)  # (HeraldOfChayulaPlayer set 1, skill_show_decay_indicator_when_enemies_have_X_decay)


def dreamers_wrath_press(dps: float, fed: float, level: int, press_s: float, fight_s: float,
                         fight_how: str = "") -> tuple[float, float, str, str]:
    """(presses a second, share of the fight they take, how, the indicator row) of Dreamer's Wrath (see above): `dps`
    the explosions' DPS (herald_of_chayula_gem_model), `fed` Decay a second they consume, `level` the Herald gem's,
    `press_s` one press's seconds, `fight_s` the fight's seconds."""
    if not PERSIST_PRESS or dps <= 0 or press_s <= 0:
        return 0.0, 0.0, "", ""
    table = DREAMERS_WRATH_INDICATOR
    mark = float(table[min(max(int(level or 20), 1), len(table)) - 1])
    often = models.number(fed) / mark if mark > 0 else 0.0
    row = (f"pressed each time the boss shows 'fully Decayed' ({mark:g} Decay at gem level {int(level or 20)}): "
           f"{often:.3g} presses a second, {min(often * press_s, 1.0):.1%} of the fight")
    if fight_s <= 0:
        return 0.0, 0.0, "no fight length read (no DPS): no press charged", row
    rate = 1.0 / fight_s
    share = min(press_s / fight_s, 1.0)
    how = (f"one {press_s:.2f} s press a fight, timed before the kill: the Decay banked since the fight began, none "
           f"lost (held Decay neither expires nor caps; MEDIUM-LOW), in a {fight_s:.0f} s fight"
           + (f" ({fight_how})" if fight_how else "") + f": {share:.2%} of the fight")
    return rate, share, how, row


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


def _register() -> None:
    from builder.preview import master_at_arms

    master_at_arms.register_buttons(buttons)


_register()


# (MECHR56 row 1) the Banners' placing effects (the gems' second effect; Assumptions.glory_uses_capped rates them)
BANNER_PLACE_IDS = frozenset({"WarBannerPlayer", "DefianceBannerPlayer", "DreadBannerPlayer"})
