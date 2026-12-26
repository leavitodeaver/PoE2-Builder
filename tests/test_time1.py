"""TIME1: the player-time ledger (models.player_time_ledger, press_model's `asks`): the main skill's time lines, the
objective's busy and the pressed side groups share ONE fight (AUDIT52 A52-22)."""
import pytest

from builder.search import models


def _rows(side_dps: float = 45000.0, main_dps: float = 1000.0) -> list[dict]:
    # (1aa2456756's shape: a chosen side press asking ~100% of the fight beside a main skill)
    return [{"index": 1, "name": "Midnight Zenith", "speed": 1.0, "castRate": 1.0, "totalDPS": main_dps},
            {"index": 9, "name": "Lunar Assault", "speed": 1.16, "castRate": 1.0 / 0.862, "totalDPS": side_dps}]


def _ledger(notes: list[dict]) -> dict:
    return next(n for n in notes if n.get("label") == "The player's time, shared out*")["shares"]


def _total(shares: dict) -> float:
    return shares["lines"] + shares["objective"] + shares["main"] + sum(shares["presses"].values())


def test_off_keeps_press_model_as_before():
    scales, notes = models.press_model(_rows(), 1, {9}, choices={"Lunar Assault": 2.0})
    assert abs(scales["Lunar Assault"] - 1.0) < 1e-6
    assert scales["Midnight Zenith"] < 1e-3
    assert not any(n.get("label") == "The player's time, shared out*" for n in notes)


def test_warcries_and_a_side_press_never_pass_the_fight():
    # the Warcries take 90% off the main skill: the side press gets only the 10% they leave (it out-pays the main)
    asks = models.TimeAsks([("Warcries", 0.9)], 0.0)
    scales, notes = models.press_model(_rows(), 1, {9}, choices={"Lunar Assault": 2.0}, asks=asks)
    shares = _ledger(notes)
    assert _total(shares) <= 1.0 + 1e-9
    assert abs(scales["Lunar Assault"] - 0.1) < 1e-3
    assert shares["main"] < 1e-9 and abs(scales["Midnight Zenith"]) < 1e-9


def test_the_main_skill_keeps_the_time_when_it_pays_more():
    # a weak press gives way to a strong main skill (no flat order between them)
    asks = models.TimeAsks([("Warcries", 0.5)], 0.0)
    scales, notes = models.press_model(_rows(side_dps=100.0, main_dps=50000.0), 1, {9}, choices={"Lunar Assault": 2.0}, asks=asks)
    shares = _ledger(notes)
    assert abs(shares["main"] - 0.5) < 1e-9 and scales["Lunar Assault"] < 1e-9
    assert _total(shares) <= 1.0 + 1e-9
    # PoB already applies x0.5 through the line: the main's scale is 0.5 / 0.5 = 1
    assert abs(scales["Midnight Zenith"] - 1.0) < 1e-9


def test_within_the_fight_the_presses_keep_their_rate_and_the_lines_add():
    # two lines of 20% and 10% and a press of ~30%: the main gets 40% (the sum), not PoB's 0.8 x 0.9 x 0.7 = 50.4%
    rows = [{"index": 1, "name": "Main", "speed": 2.0, "castRate": 2.0, "totalDPS": 1000.0},
            {"index": 2, "name": "Side", "speed": 0.5, "castRate": 1.0 / 0.6, "cooldown": 2.0, "totalDPS": 10.0}]
    asks = models.TimeAsks([("a", 0.2), ("b", 0.1)], 0.0)
    scales, notes = models.press_model(rows, 1, {2}, asks=asks)
    shares = _ledger(notes)
    assert abs(scales["Side"] - 1.0) < 1e-9
    assert abs(shares["main"] - 0.4) < 1e-9
    assert abs(scales["Main"] * 0.8 * 0.9 - 0.4) < 1e-9
    assert abs(_total(shares) - 1.0) < 1e-9


def test_the_objective_busy_is_counted_once():
    # Objective.dps subtracts main_dps x busy itself: the scale carries + busy so the main nets exactly its share
    rows = [{"index": 1, "name": "Main", "speed": 2.0, "castRate": 2.0, "totalDPS": 1000.0},
            {"index": 2, "name": "Side", "speed": 0.5, "castRate": 1.0 / 0.6, "cooldown": 2.0, "totalDPS": 10.0}]
    asks = models.TimeAsks([("a", 0.2)], 0.25)
    scales, notes = models.press_model(rows, 1, {2}, asks=asks)
    shares = _ledger(notes)
    net = 0.8 * scales["Main"] - 0.8 * 0.25  # (PoB's main at x0.8, then Objective.dps' subtraction)
    assert abs(net - shares["main"]) < 1e-9 and abs(shares["main"] - 0.25) < 1e-9


def test_buff_casts_alone_past_the_fight_leave_no_damage_time_and_say_so():
    asks = models.TimeAsks([("Warcries", 0.9), ("Curse", 0.3)], 0.0)
    scales, notes = models.press_model(_rows(), 1, {9}, choices={"Lunar Assault": 2.0}, asks=asks)
    shares = _ledger(notes)
    assert shares["main"] == 0.0 and sum(shares["presses"].values()) == 0.0
    assert "past the fight" in next(n for n in notes if n.get("shares"))["basis"]


def test_time_cuts_reads_only_the_main_skills_time_lines():
    mods = [models.line("1% more Attack and Cast Speed", -30, skill="Main"),
            models.line("1% more Attack and Cast Speed", 20, skill="Main"),  # (a speed-up: not time)
            models.line("1% more Attack and Cast Speed", -50, skill="Other"),
            {**models.line("1% more Attack and Cast Speed", -40, skill="Main"), models.PLAYER_TIME_KEY: False},
            {**models.raw_mod("DPS", "MORE", -10, "Main"), models.PLAYER_TIME_KEY: "Explosive Demise presses"},
            models.raw_mod("DPS", "MORE", -10, "Main")]  # (a damage factor: not time)
    cuts = models.time_cuts(mods, "Main")
    assert [round(s, 6) for _, s in cuts] == [0.3, 0.1]


def test_the_bypass_cut_keeps_that_share_of_the_extra_uses():
    from builder.search import conditions
    out = {"Rage": [("Arctic Howl", 2.736, "spare Rage", 11.37, 15.0)]}
    timing = {"Arctic Howl": (0.158, 0.088)}
    kept = conditions.bypass_time_shared(out, timing, 0.25)["Rage"][0]
    assert abs(kept[1] - 2.736 * 0.25) < 1e-9 and kept[3:] == (11.37, 15.0) and "25%" in kept[2]
    assert conditions.bypass_time_shared(out, timing) == conditions.bypass_time_shared(out, timing, 1.0)


def test_a_line_set_for_pobs_product_is_read_at_its_true_share():
    # annihilation_model's line is lost / (1 - the curse's share) so PoB's product comes out additive; its time is lost
    mods = [{**models.line("1% more Attack and Cast Speed", -100 * 0.1 / (1 - 0.2), skill="Main"),
             models.PLAYER_TIME_KEY: "Hayoxi's extra curse casts", models.PLAYER_TIME_SHARE: 0.1}]
    assert models.time_cuts(mods, "Main") == [("Hayoxi's extra curse casts", 0.1)]


def test_each_time_model_labels_its_line():
    mods, notes = models.warcry_press_model([("Infernal Cry", 0.2, "its cooldown", 0.5)], "Boneshatter")
    assert models.time_cuts(mods, "Boneshatter") == [("Warcries", 0.1)]


def test_a_press_with_no_damage_of_its_own_is_paid_first():
    # 2b75e's Tornado: pressed for an effect (no totalDPS): by damage it would pay 0 and give way while its effect is kept
    rows = [{"index": 1, "name": "Ice Nova", "speed": 2.0, "castRate": 2.0, "totalDPS": 70000.0},
            {"index": 8, "name": "Tornado", "speed": 1.0, "castRate": 1.0 / 0.4, "cooldown": 2.0}]
    asks = models.TimeAsks([("Remnant presses", 0.1289)], 0.0)
    scales, notes = models.press_model(rows, 1, {8}, asks=asks)
    shares = _ledger(notes)
    assert abs(shares["presses"]["Tornado (group 8)"] - 0.2) < 1e-9 and abs(shares["main"] - (1 - 0.1289 - 0.2)) < 1e-9
    assert abs(scales[models.MAIN_TIME] - shares["main"] / (1 - 0.1289)) < 1e-9
    assert _total(shares) <= 1.0 + 1e-9


# (TIME2, the manager's ruling 3) the deductions off an added source's own DPS hand their share to the ledger


def _side_rows() -> list[dict]:
    return [{"index": 1, "name": "Main", "speed": 2.0, "castRate": 2.0, "totalDPS": 1000.0},
            {"index": 2, "name": "Side", "speed": 0.5, "castRate": 1.0 / 0.6, "cooldown": 2.0, "totalDPS": 10.0}]


def test_a_deducted_press_takes_room_and_the_main_skill_loses_it_once():
    # a 20% line, a Command whose 10% the model already took off its own added DPS, a side press of 30%: the main
    # nets 40% of the fight (PoB's x0.8, then the model's main DPS x 0.1 off the Command's own number)
    asks = models.TimeAsks([("a", 0.2)], 0.0, [("Eternal Hunt's Command", 0.1)])
    scales, notes = models.press_model(_side_rows(), 1, {2}, asks=asks)
    shares = _ledger(notes)
    assert abs(scales["Side"] - 1.0) < 1e-9 and abs(shares["main"] - 0.4) < 1e-9
    assert abs(0.8 * scales["Main"] - 0.8 * 0.1 - shares["main"]) < 1e-9
    assert abs(_total(shares) + sum(shares["deducted"].values()) - 1.0) < 1e-9
    assert "Eternal Hunt's Command 10%" in next(n for n in notes if n.get("shares"))["play"]


def test_a_deducted_press_squeezes_a_side_press_past_the_fight():
    # 50% line + 30% Command leave 20%: the side press (paying less a second than the main) gives way
    asks = models.TimeAsks([("a", 0.5)], 0.0, [("the djinn Commands", 0.3)])
    scales, notes = models.press_model(_side_rows(), 1, {2}, asks=asks)
    shares = _ledger(notes)
    assert scales["Side"] < 1e-9 and abs(shares["main"] - 0.2) < 1e-9
    assert abs(0.5 * scales["Main"] - 0.5 * 0.3 - 0.2) < 1e-9
    assert abs(scales[models.MAIN_TIME] * 0.5 - 0.5 * 0.3 - 0.2) < 1e-9  # (main-skill scoring nets the same)


def test_main_time_only_reading_with_a_deduction():
    rows = _side_rows()[:1]
    asks = models.TimeAsks([("a", 0.2)], 0.0, [("Inevitable Agony's presses", 0.1)])
    scales, notes = models.player_time_ledger(rows, rows[0], [], {}, [], asks)
    assert abs(0.8 * scales["Main"] - 0.8 * 0.1 - 0.7) < 1e-9
    assert _ledger(notes)["deducted"] == {"Inevitable Agony's presses": 0.1}


def test_markers_are_read_apart_from_time_lines():
    mods = (models.deducted_time("Mirror Breaker's Command", 0.05)
            + [{**models.line("1% less Damage", 12.5, skill="Main"), models.PLAYER_TIME_KEY: "Runic Tempering's channel"},
               models.line("1% less Damage", 30, skill="Main")])  # (an untagged less Damage line is no time charge)
    assert models.time_deducted(mods) == [("Mirror Breaker's Command", 0.05)]
    assert models.time_cuts(mods, "Main") == [("Runic Tempering's channel", 0.125)]
    assert models.deducted_time("x", 0.0) == []
    marker = models.deducted_time("x", 0.2)[0]
    assert marker["kind"] == "Raw" and marker["value"] == 0 and "skill" not in marker  # (no effect in PoB)


def test_the_command_models_hand_their_share_only_when_they_take_it():
    _, mods, _ = models.eternal_hunt_model({"AverageDamage": 100000.0, "Cooldown": 15.0}, 1000.0, 0.0)
    assert models.time_deducted(mods) == [("Eternal Hunt's Command", models.COMMAND_CAST / 15.0)]
    _, mods, _ = models.eternal_hunt_model({"AverageDamage": 100000.0, "Cooldown": 15.0}, 0.0, 0.0)
    # (a minion main skill: nothing taken off it, but the Command is still the player's press: charged, answer (1))
    assert models.time_deducted(mods) == []
    assert models.time_charged(mods) == [("Eternal Hunt's Command", models.COMMAND_CAST / 15.0)]
    dps, _, mods, _ = models.inevitable_agony_model(10000.0, 1000.0)
    assert dps > 0 and len(models.time_deducted(mods)) == 1 and models.time_charged(mods) == []
    minion = models.inevitable_agony_model(10000.0, 0.0)[2]
    assert models.time_deducted(minion) == [] and len(models.time_charged(minion)) == 1


def test_the_play_guide_shows_the_ledger_and_the_bypass_choice():
    from types import SimpleNamespace
    from builder.search import play_guide

    note = {"label": play_guide.PLAYER_TIME_LABEL, "play": "Your time: Main 40%, Side 30%", "shares": {"main": 0.4},
            "confidence": "MEDIUM"}
    search = SimpleNamespace(assumptions=SimpleNamespace(active=[note]),
                             build=SimpleNamespace(bypass_inc={"Arctic Howl": 0.0, "Ferocious Roar": 1.5}),
                             bypass_rows={"cut": 0.75, "trials": {0.0: {"score": -1, "dps": 353.3},
                                                                  0.75: {"score": 0, "dps": 13350.8},
                                                                  1.0: {"score": -0.5, "dps": 25621.9}}})
    rows = play_guide.time_rows(search, 13110.0)
    ledger, bypass = rows
    assert ledger["var"] == "time:ledger" and "Main 40%" in ledger["play"] and ledger["change"] == 0.0
    assert bypass["var"] == "time:bypass" and "Arctic Howl, Ferocious Roar" in bypass["label"]
    assert "use 25% of the extra casts" in bypass["play"] and "13,351 DPS" in bypass["play"]
    assert bypass["dps_with"] == 13350.8 and bypass["dps_without"] == 25621.9  # (MECHC86 (1): the chosen share vs none)
    assert play_guide.time_rows(SimpleNamespace(assumptions=SimpleNamespace(active=[]), build=SimpleNamespace()),
                                1.0) == []


def test_a_minion_mains_commands_take_the_players_time_from_the_presses():
    # (the manager's answer (1)) a 30% charged Command beside a press asking 80% of the fight and a main its minions
    # carry: the press gets the 70% left; nothing is added back to the main (no model took anything off it)
    rows = [{"index": 1, "name": "Main", "speed": 1.0, "castRate": 1.0, "totalDPS": 0.0},
            {"index": 2, "name": "Side", "speed": 0.8, "castRate": 1.0, "totalDPS": 500.0}]
    asks = models.TimeAsks([], 0.0, [], [("Eternal Hunt's Command", 0.3)])
    scales, notes = models.press_model(rows, 1, {2}, choices={"Side": 0.8}, asks=asks)
    shares = _ledger(notes)
    assert abs(scales["Side"] - 0.7 / 0.8) < 1e-9 and shares["charged"] == {"Eternal Hunt's Command": 0.3}
    assert abs(_total(shares) + 0.3 - 1.0) < 1e-9
    # (the manager: "the main loses nothing (the minions act on their own)": not scaled by the ledger)
    assert scales["Main"] == 1.0 and scales[models.MAIN_SHARE] == 1.0 and scales[models.MAIN_TIME] == 1.0
    assert "Eternal Hunt's Command 30%" in next(n for n in notes if n.get("shares"))["play"]


def test_agony_reads_the_main_skills_hits_at_the_ledgers_share():
    # (the manager's answer (2)) with the ledger leaving the main 50% of its PoB DPS, Agony's 25% is of those hits
    old, _, _, _ = models.inevitable_agony_model(10000.0, 1000.0, 10.0, 0.5)
    new, _, _, notes = models.inevitable_agony_model(10000.0, 1000.0, 10.0, 0.5, main_factor=0.5)
    period = max(10.0, models.AGONY_COOLDOWN, 0.5)
    assert abs(old - (0.25 * 10000.0 * (1 - 0.5 / period) - 1000.0 * 0.5 / period)) < 1e-6
    assert abs(new - (0.25 * 10000.0 * 0.5 - 1000.0 * 0.5 / period)) < 1e-6
    assert "50.0% of its time the main skill keeps" in notes[0]["basis"]
    # a minion main: the minion's hits don't wait on the player's time (factor 1, as before)
    m, _, _, _ = models.inevitable_agony_model(10000.0, 0.0, 10.0, 0.5, main_factor=0.5)
    assert abs(m - 0.25 * 10000.0) < 1e-6


def test_the_ledger_publishes_the_main_share_net_of_its_lines():
    rows = _side_rows()[:1]
    asks = models.TimeAsks([("a", 0.2)], 0.0, [("Inevitable Agony's presses", 0.1)])
    scales, _ = models.player_time_ledger(rows, rows[0], [], {}, [], asks)
    assert abs(scales[models.MAIN_SHARE] * 0.8 - 0.7) < 1e-9  # (x PoB's 0.8: the main's 70% of the fight)


def test_presses_past_the_fight_give_way_by_what_they_pay():
    # (017227ba8f's shape) a minion main and two Commands asking 60% + 60%: the one paying more a second keeps its 60%,
    # the other the 40% left; their added DPS follows (fit_added, a round behind)
    rows = [{"index": 1, "name": "Main", "speed": 1.0, "castRate": 1.0, "totalDPS": 0.0}]
    asks = models.TimeAsks([], 0.0, [], [("the djinn Commands", 0.6), ("the Sniper's Gas Arrow Command", 0.6)],
                           {"the djinn Commands": 120000.0, "the Sniper's Gas Arrow Command": 6000.0})
    rows[0]["totalDPS"] = 1e9  # (a minion main's own DPS doesn't buy the player's time)
    scales, notes = models.player_time_ledger(rows, rows[0], [], {}, [], asks)
    assert scales["Main"] == 1.0
    assert scales[models.TIME_FIT + "the djinn Commands"] == 1.0
    assert abs(scales[models.TIME_FIT + "the Sniper's Gas Arrow Command"] - 0.4 / 0.6) < 1e-9
    shares = _ledger(notes)
    assert abs(sum(shares["charged"].values()) - 1.0) < 1e-9 and shares["main"] == 0.0
    mods = [models.added_input("SniperGasArrow", 6000.0)] + models.deducted_time(
        "the Sniper's Gas Arrow Command", 0.6, False, 6000.0)
    dps, held, out = models.fit_added(6000.0, mods, [{"label": "x", "value": 6000.0, "uses": 0.48, "basis": "b"}], scales)
    assert abs(dps - 4000.0) < 1e-6 and abs(models.added_total(held) - 4000.0) < 0.01
    assert abs(out[0]["uses"] - 0.32) < 1e-9 and "held to 67%" in out[0]["basis"]
    assert held[-1][models.PLAYER_TIME_SHARE] == 0.6  # (the marker keeps asking its full share)


def test_a_command_that_pays_less_than_the_main_skill_gives_way_to_it():
    rows = [{"index": 1, "name": "Main", "speed": 1.0, "castRate": 1.0, "totalDPS": 10000.0}]
    asks = models.TimeAsks([("a", 0.5)], 0.3, [("Eternal Hunt's Command", 0.4)], [], {"Eternal Hunt's Command": 400.0})
    scales, notes = models.player_time_ledger(rows, rows[0], [], {}, [], asks)
    # room 20% after the line and the busy; the main pays 10,000 / 0.5 a second, the Command 1,000: the main takes it
    assert scales[models.TIME_FIT + "Eternal Hunt's Command"] == 0.0 and abs(_ledger(notes)["main"] - 0.2) < 1e-9
    assert abs(scales["Main"] - (0.2 / 0.5 + 0.3)) < 1e-9  # (no add-back: the Command keeps none of its time)


def test_a_main_that_needs_no_casts_keeps_its_whole_rate():
    # (the manager 08:07; MECHB92 (1)) a totem / triggered / persistent-minion main beside a side press asking 80% and
    # 30% of kept-up casts: the press gets the 70% the busy leaves, the main keeps x1 net (Objective.dps subtracts the
    # busy: the scale carries it back)
    rows = [{"index": 1, "name": "Main", "speed": 1.0, "castRate": 1.0, "totalDPS": 1e6},
            {"index": 2, "name": "Side", "speed": 0.8, "castRate": 1.0, "totalDPS": 500.0}]
    asks = models.TimeAsks([], 0.3, free="Main places totems that act on their own")
    scales, notes = models.press_model(rows, 1, {2}, choices={"Side": 0.8}, asks=asks)
    assert abs(scales["Side"] - 0.7 / 0.8) < 1e-9
    assert abs(scales["Main"] - 0.3 - 1.0) < 1e-9 and scales[models.MAIN_TIME] == 1.0
    note = next(n for n in notes if n.get("shares"))
    assert note["value"] == "Main its whole rate" and "places totems" in note["basis"]
    assert note["play"].startswith("Your time: Main keeps its whole rate")  # (TIME3: not "Main 0%")


def test_the_ledger_orders_by_the_full_damage():
    # (MECHB92 (2)) a press whose damage is mostly Ignite (TotalDPS 100, CombinedDPS 50,000) out-pays a main of 10,000
    rows = [{"index": 1, "name": "Main", "speed": 1.0, "castRate": 1.0, "totalDPS": 10000.0, "combinedDPS": 10000.0},
            {"index": 2, "name": "Side", "speed": 0.5, "castRate": 1.0, "totalDPS": 100.0, "combinedDPS": 50000.0}]
    asks = models.TimeAsks([("a", 0.8)], 0.0)
    scales, notes = models.press_model(rows, 1, {2}, choices={"Side": 0.5}, asks=asks)
    assert abs(scales["Side"] - 0.2 / 0.5) < 1e-9 and _ledger(notes)["main"] == 0.0
    assert models.full_dps({"totalDPS": 7.0}) == 7.0 and models.full_dps(None) == 0.0


def test_a_main_whose_data_needs_casts_pays_for_a_charged_command():
    # (TIME3; POE2T10462 on 80caa62b) Raging Spirits: the press models read player_dps 0 (a minion skill) and charge
    # the Sniper's Command, but its data (Assumptions.main_free: duration minions) says it needs the casts: the main
    # pays for the Command's 25% beside 12.6% of lines and 17.1% of busy, not its whole rate
    rows = [{"index": 1, "name": "Raging Spirits", "speed": 1.0, "castRate": 1.0, "totalDPS": 2e6}]
    asks = models.TimeAsks([("Marks", 0.126)], 0.171, [], [("the Sniper's Gas Arrow Command", 0.25)],
                           {"the Sniper's Gas Arrow Command": 1e9}, free="")  # (it out-pays the main: kept)
    scales, notes = models.player_time_ledger(rows, rows[0], [], {}, [], asks)
    left = 1.0 - 0.126 - 0.171 - 0.25
    assert abs(_ledger(notes)["main"] - left) < 1e-9
    assert abs(scales["Raging Spirits"] - (left / (1 - 0.126) + 0.171)) < 1e-9
    # (no data read, free None: the press models' minion reading stands, as before)
    loose = models.TimeAsks([], 0.0, [], [("the Sniper's Gas Arrow Command", 0.25)])
    scales, _ = models.player_time_ledger(rows, rows[0], [], {}, [], loose)
    assert scales.get("Raging Spirits", 1.0) == 1.0


def test_a_side_press_whose_damage_is_a_models_add_pays_for_it():
    # (TIME3, the GAP named in 80caa62b) a side press dealing 1,000 itself but making 40,000 of a support's added DPS
    # at its asked rate (Assumptions.press_add) out-pays a main of 10,000 for the 20% the line leaves; without the add
    # it gives way
    rows = [{"index": 1, "name": "Main", "speed": 1.0, "castRate": 1.0, "totalDPS": 10000.0},
            {"index": 2, "name": "Side", "speed": 0.5, "castRate": 1.0, "totalDPS": 1000.0}]
    without = models.TimeAsks([("a", 0.8)], 0.0)
    scales, notes = models.press_model(rows, 1, {2}, choices={"Side": 0.5}, asks=without)
    assert scales["Side"] == 0.0 and abs(_ledger(notes)["main"] - 0.2) < 1e-9
    assert scales[models.PRESS_FIT + "Side"] == 0.0
    adds = models.TimeAsks([("a", 0.8)], 0.0, adds={2: 40000.0})
    scales, notes = models.press_model(rows, 1, {2}, choices={"Side": 0.5}, asks=adds)
    assert abs(scales["Side"] - 0.2 / 0.5) < 1e-9 and _ledger(notes)["main"] == 0.0
    assert abs(scales[models.PRESS_FIT + "Side"] - 0.4) < 1e-9
    assert "40,000 DPS the models add for its presses" in next(n for n in notes if n.get("shares"))["basis"]
    # (an add alone makes a press a damage consumer, not an effect paid first)
    rows[1]["totalDPS"] = 0.0
    scales, notes = models.press_model(rows, 1, {2}, choices={"Side": 0.5}, asks=adds)
    assert abs(scales["Side"] - 0.2 / 0.5) < 1e-9


class _Build:
    def __init__(self, main=1):
        self.main = main

    def call(self, what, **_):
        assert what == "groups"
        return {"mainSocketGroup": self.main}


def test_press_add_records_at_the_asked_rate_and_keeps_the_last_where_granted_none():
    from builder.search import assumptions
    build = _Build()
    side = {"index": 2}
    # granted half its asked uses (scale 0.3 = ask 0.6 x fit 0.5): the add read at f = 2, its asked rate
    press = {"Side": 0.3, models.PRESS_FIT + "Side": 0.5}
    assumptions.press_add(build, side, "Side", press, "M", lambda f: 100.0 * f)
    assert build.press_adds_next == {(2, "M"): 200.0}
    build.press_adds, build.press_adds_next = build.press_adds_next, {}
    # granted nothing: the model read no uses; the last value stands (a round behind)
    assumptions.press_add(build, side, "Side", {"Side": 0.0, models.PRESS_FIT + "Side": 0.0}, "M", lambda f: 0.0)
    assert build.press_adds_next == {(2, "M"): 200.0}
    # the main group and an unpressed skill aren't recorded
    build.press_adds_next = {}
    assumptions.press_add(build, {"index": 1}, "Side", press, "M", lambda f: 1.0)
    assumptions.press_add(build, side, "Other", press, "M", lambda f: 1.0)
    assert build.press_adds_next == {}


def test_a_charged_command_that_pays_less_than_a_casting_main_gives_way_even_within_the_fight():
    # (TIME3, POE2T10472) Raging Spirits pays 2e6 / 0.874 a second; the Sniper's Command adds 25,000 for 25% of the
    # fight (100,000 a second): it gives way though the fight isn't over-asked; the main takes the 87.4% the lines leave
    rows = [{"index": 1, "name": "Raging Spirits", "speed": 1.0, "castRate": 1.0, "totalDPS": 2e6}]
    asks = models.TimeAsks([("Marks", 0.126)], 0.0, [], [("the Sniper's Gas Arrow Command", 0.25)],
                           {"the Sniper's Gas Arrow Command": 25000.0}, free="")
    scales, notes = models.player_time_ledger(rows, rows[0], [], {}, [], asks)
    assert scales[models.TIME_FIT + "the Sniper's Gas Arrow Command"] == 0.0
    assert abs(_ledger(notes)["main"] - 0.874) < 1e-9
    # a Command paying more a second than the main keeps its time; a persistent-minion main (free) never competes
    rich = models.TimeAsks([("Marks", 0.126)], 0.0, [], [("the Sniper's Gas Arrow Command", 0.25)],
                           {"the Sniper's Gas Arrow Command": 1e6}, free="")
    scales, _ = models.player_time_ledger(rows, rows[0], [], {}, [], rich)
    assert scales[models.TIME_FIT + "the Sniper's Gas Arrow Command"] == 1.0
    free = models.TimeAsks([("Marks", 0.126)], 0.0, [], [("the Sniper's Gas Arrow Command", 0.25)],
                           {"the Sniper's Gas Arrow Command": 25000.0}, free="its minions are persistent")
    scales, _ = models.player_time_ledger(rows, rows[0], [], {}, [], free)
    assert scales[models.TIME_FIT + "the Sniper's Gas Arrow Command"] == 1.0


def test_a_charged_press_with_an_unpriced_effect_keeps_its_time_within_the_fight():
    # (TIME3) the djinn Commands also put Critical Weakness on the boss, which their gross doesn't price: they don't give
    # way on pay alone within the fight
    mods = models.deducted_time("the djinn Commands", 0.25, False, 25000.0, "Critical Weakness on the boss (MECH107)")
    assert models.time_effects(mods) == frozenset({"the djinn Commands"})
    rows = [{"index": 1, "name": "Raging Spirits", "speed": 1.0, "castRate": 1.0, "totalDPS": 2e6}]
    asks = models.TimeAsks([], 0.0, [], models.time_charged(mods), models.time_gross(mods),
                           effects=models.time_effects(mods), free="")
    scales, _ = models.player_time_ledger(rows, rows[0], [], {}, [], asks)
    assert scales[models.TIME_FIT + "the djinn Commands"] == 1.0


def test_a_casting_minion_main_pays_by_its_minions_damage_and_isnt_divided_by_pobs_product():
    # (TIME3, POE2T10485) Raging Spirits: its useRates row is the player's (0 DPS); its minions deal 2e6 (MINION_DPS).
    # PoB applies none of its lines to the minions, so its scale is the ledger's share itself (no / P), and its pay
    # 2e6 a second outbids a Command paying 100,000 a second, which gives way
    rows = [{"index": 1, "name": "Raging Spirits", "speed": 1.0, "castRate": 1.0, "totalDPS": 0.0,
             "combinedDPS": 0.0, models.MINION_DPS: 2e6}]
    asks = models.TimeAsks([("Marks", 0.126)], 0.0, [], [("the Sniper's Gas Arrow Command", 0.25)],
                           {"the Sniper's Gas Arrow Command": 25000.0}, free="")
    scales, notes = models.player_time_ledger(rows, rows[0], [], {}, [], asks)
    assert scales[models.TIME_FIT + "the Sniper's Gas Arrow Command"] == 0.0
    assert abs(scales["Raging Spirits"] - 0.874) < 1e-9 and abs(scales[models.MAIN_SHARE] - 0.874) < 1e-9
    assert "PoB applies none of them to its minions' damage" in next(n for n in notes if n.get("shares"))["basis"]


class _BypassBuild:
    """(TIME4, SEARCH55's review) A build whose settled score depends on the cut AND on the state the trial starts from:
    each settle without a restore drifts the state by +1, so a cut read from the previous cut's rest reads differently."""

    def __init__(self):
        from types import SimpleNamespace
        self.objective = SimpleNamespace()
        self.bypass_inc = {"Arctic Howl": 2.7}
        self.drift = 0
        self.restores = 0

    def snapshot(self):
        return {"drift": self.drift, "choices": dict(getattr(self.objective, models.PRESS_CHOICES, None) or {})}

    def restore(self, snap):
        self.drift = snap["drift"]
        setattr(self.objective, models.PRESS_CHOICES, dict(snap["choices"]))
        self.restores += 1


def _bypass_search(build, clock_after=None):
    from builder.search.inner import Search
    search = Search.__new__(Search)
    search.build = build
    seen = []

    def rest(label, passes=None, least=0):
        cut = models.press_choices(build).get(models.BYPASS_CUT, 0.0)
        seen.append((cut, build.drift))
        score = 10.0 - (cut - 0.5) ** 2 + build.drift  # (best at the half cut, read from the same start)
        build.drift += 1
        if clock_after is not None and len(seen) >= clock_after:
            build.past_deadline = True
        return score, score * 100.0
    search._rest_rescore = rest
    return search, seen


def test_bypass_round_reads_every_cut_from_the_same_start():
    build = _BypassBuild()
    search, seen = _bypass_search(build)
    search.bypass_round()
    # every trial starts at drift 0 (restored); before, cut 1 started at drift 4 and won on drift alone
    assert [d for _, d in seen[:len(models.BYPASS_CUTS)]] == [0] * len(models.BYPASS_CUTS)
    assert search.bypass_rows["cut"] == 0.5
    assert models.press_choices(build)[models.BYPASS_CUT] == 0.5
    assert "cut_short" not in search.bypass_rows


def test_bypass_round_honours_the_deadline(monkeypatch):
    from builder import clock
    build = _BypassBuild()
    build.past_deadline = False
    search, seen = _bypass_search(build, clock_after=2)
    monkeypatch.setattr(clock, "now", lambda: 100.0 if build.past_deadline else 0.0)
    search.bypass_round(50.0)
    # the current cut (0) first, then one more; the deadline stops the rest, the best read is kept
    assert [c for c, _ in seen] == [0.0, 0.25]
    assert search.bypass_rows["cut"] == 0.25 and search.bypass_rows.get("cut_short") is True
    # past the deadline at the start: nothing tried, nothing changed
    build2 = _BypassBuild()
    search2, seen2 = _bypass_search(build2)
    monkeypatch.setattr(clock, "now", lambda: 100.0)
    search2.bypass_round(50.0)
    assert seen2 == [] and models.press_choices(build2) == {}


def test_press_sync_charges_no_busy_for_a_skill_pressed_in_full_dps_in_another_group():
    # (TIME4, POE2T10491 on f251392205) Coiling Bolts in a written group in Full DPS (pressed: press_model charges it)
    # AND in Liminal Coil's own group out of Full DPS, listed after it: press_sync must not charge its presses again
    from types import SimpleNamespace
    from builder.search.inner import Search
    bolts = "Coiling Bolts"
    groups = [{"index": 1, "main": False, "enabled": True, "fullDPS": True, "fromItem": False,
               "gems": [{"name": bolts, "support": False, "enabled": True}]},
              {"index": 2, "main": True, "enabled": True, "fullDPS": True, "fromItem": False,
               "gems": [{"name": "Elemental Weakness", "support": False, "enabled": True}]},
              {"index": 11, "main": False, "enabled": True, "fullDPS": False, "fromItem": True,
               "gems": [{"name": bolts, "support": False, "enabled": True}]}]
    gem = {"name": bolts, "support": False, "skillTypes": ["Spell", "Damage"]}
    objective = SimpleNamespace(full=True, press_busy=0.0, upkeep_busy=0.0, upkeep_rates={})
    setattr(objective, models.PRESS_CHOICES, {bolts: 1.0})
    build = SimpleNamespace(objective=objective, groups=lambda: groups,
                            ctx=SimpleNamespace(gems={bolts: gem}, all_gems={bolts: gem}))
    search = Search.__new__(Search)
    search.build = build
    search.press_rows = {bolts: {"row": {"index": 1, "name": bolts, "speed": 2.13, "castRate": 2.13}}}
    search.upkeep_sync = lambda: False
    search.press_sync()
    assert objective.press_busy == 0.0
    assert models.press_choices(build) == {bolts: 1.0}
    # out of Full DPS everywhere: charged as busy (as before)
    groups[0]["fullDPS"] = False
    search.press_sync()
    assert objective.press_busy > 0.4


def test_time_rows_bypass_row_is_the_chosen_share_and_names_the_floor():
    # (TIME4; MECHC86's review of play_guide.time_rows, asks 1-4; 1aa2456756's shape, POE2T10493: cut 1 has more DPS but
    # falls short of the Physical max hit floor)
    from types import SimpleNamespace
    from builder.search import play_guide
    note = {"label": play_guide.PLAYER_TIME_LABEL, "play": "Your time: Midnight Zenith 0%", "shares": {}}
    search = SimpleNamespace(
        assumptions=SimpleNamespace(active=[note]),
        build=SimpleNamespace(bypass_inc={"Arctic Howl": 1.0}),
        bypass_rows={"cut": 0.75, "trials": {
            0.0: {"score": -95.9, "dps": 369.3, "short": {"Survives the boss's Fire hit": 0.2}},
            0.75: {"score": -92.2, "dps": 13960.1, "short": {"Survives the boss's Fire hit": 0.015}},
            1.0: {"score": -95.6, "dps": 26912.0, "short": {"Physical max hit": 0.078,
                                                            "Survives the boss's Fire hit": 0.114}}}})
    rows = play_guide.time_rows(search, 13110.0)
    ledger = next(r for r in rows if r["var"] == "time:ledger")
    assert play_guide.PLAYER_TIME_LABEL in ledger["play"]  # (4: where the cap is)
    bypass = next(r for r in rows if r["var"] == "time:bypass")
    assert bypass["dps_with"] == 13960.1 and bypass["dps_without"] == 26912.0  # (1: the chosen share vs none)
    assert "Physical max hit short by 0.078" in bypass["play"]  # (2: the term that differs, named)
    assert "Survives the boss's Fire hit short by 0.114 (vs 0.015)" in bypass["play"]
    assert "when the search tried that share" in bypass["play"]  # (3: when the DPS was read)
    # no floor differs: the reason is UNVERIFIED, not made up
    for trial in search.bypass_rows["trials"].values():
        trial["short"] = {}
    assert "UNVERIFIED" in next(r for r in play_guide.time_rows(search, 13110.0) if r["var"] == "time:bypass")["play"]


def test_the_press_round_keeps_no_rate_past_the_fight():
    # (TIME4; AUDIT53 A53-15: 68b6d904a1's chosen presses outside Full DPS took 2.1 fights beside a main that needs no
    # casts: the score never paid for them) a free main (the press costs its DPS nothing), 60% of the fight already paid
    # first (glory_busy), a side press whose effect grows with its rate and takes 1 / 2 s a press: only rates up to 0.8
    # a second fit what is left
    import test_press_round as tp
    from builder.search import inner

    class FreeObjective(tp.FakeObjective):
        def dps(self, stats):
            return stats["CombinedDPS"]  # (a main that needs no casts: the presses take nothing from it)

    class SlowBuild(tp.FakeBuild):
        def __init__(self):
            super().__init__()
            self.objective = FreeObjective()
            self.objective.glory_busy = 0.6
            self.recalc()
            self.score = self.objective.score(self.stats)

        def recalc(self):
            self.stats = {"CombinedDPS": 100.0 * (1.0 + self.objective.press_choices.get(tp.MARK, 0.0))}

        def call(self, name, **kw):
            if name == "useRates":
                return {"rates": [{"index": 2, "name": tp.MARK, "speed": 2.0}] if 2 in kw["indices"] else []}
            return super().call(name, **kw)

    build = SlowBuild()
    search = tp.fake_search(build)
    search.press_round(float("inf"))
    chosen = build.objective.press_choices[tp.MARK]
    assert chosen == max(r for r in inner.PRESS_RATES if 0.6 + r / 2.0 <= 1.0 + 1e-9) == 0.5
    assert search.press_rows[tp.MARK]["past_fight"]  # (the rates past the fight are named)
    # the switch off: as before (the highest rate, its presses past the fight)
    build2 = SlowBuild()
    search2 = tp.fake_search(build2)
    old = inner.PRESS_FIT
    inner.PRESS_FIT = False
    try:
        search2.press_round(float("inf"))
    finally:
        inner.PRESS_FIT = old
    assert build2.objective.press_choices[tp.MARK] == max(inner.PRESS_RATES)


def test_a_rest_is_not_read_before_the_least_settles():
    # (TIME4; A53-15's dfb6d407a3: a bypass cut moves the DPS only from its 3rd-4th settle; two equal first readings
    # were the old state, read as "at rest")
    from types import SimpleNamespace
    from builder.search.inner import Search
    seq = iter([348759.5, 348717.8, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    build = SimpleNamespace(stats={}, score=0.0)
    build.objective = SimpleNamespace(dps=lambda stats: build.stats["dps"])
    search = Search.__new__(Search)
    search.build = build

    def rescore():
        build.stats = {"dps": next(seq)}
        import math
        return math.log1p(build.stats["dps"])  # (the score's own form)
    search._rescore = rescore
    assert search._rest_rescore("old", 8)[1] == 348717.8  # (as before: two equal readings read as rest)
    seq = iter([348759.5, 348717.8, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
    assert search._rest_rescore("least 4", 8, 4)[1] == 0.0


def test_kept_up_casts_after_the_rates_trim_the_presses_to_the_fight():
    # (TIME4; A53-15's 5f8320acfa: a chosen press fit on its own, then upkeep_round charged kept-up casts after the
    # rates: 124% of the fight paid first) the press round's last step steps the chosen press down until it fits
    import test_press_round as tp

    class FreeObjective(tp.FakeObjective):
        def dps(self, stats):
            return stats["CombinedDPS"]

    class SlowBuild(tp.FakeBuild):
        def __init__(self):
            super().__init__()
            self.objective = FreeObjective()
            self.recalc()
            self.score = self.objective.score(self.stats)

        def recalc(self):
            self.stats = {"CombinedDPS": 100.0 * (1.0 + self.objective.press_choices.get(tp.MARK, 0.0))}

        def call(self, name, **kw):
            if name == "useRates":
                return {"rates": [{"index": 2, "name": tp.MARK, "speed": 2.0}] if 2 in kw["indices"] else []}
            return super().call(name, **kw)

    build = SlowBuild()
    search = tp.fake_search(build)
    # (time paid first charged after the rates: 70% of the fight; glory_busy, which a settle keeps: the fake has no
    # kept-up rows for upkeep_sync to recompute upkeep_busy from)
    search.upkeep_round = lambda: setattr(build.objective, "glory_busy", 0.7)
    search.press_round(float("inf"))
    # 2/s fit alone (busy 1.0); beside 0.7 only 0.5/s fits (0.25 + 0.7 <= 1; 1/s: 0.5 + 0.7 past it)
    assert build.objective.press_choices[tp.MARK] == 0.5
    assert search.time_over() <= 1e-9
    assert search.press_rows[tp.MARK]["held_to_fight"] == 2.0


def test_a_spell_a_totem_uses_keeps_its_whole_rate_but_not_under_cannons_ready():
    # (TIME5; MECHB95 on a6a5efecd0) PoE2's Spell Totem is a meta gem: the socketed spell (Grim Pillars) has no
    # totemLimit of its own, only the bridge's byTotem (UsedByTotem): it needs no casts of the player's. Under Cannons,
    # Ready! the totems act only on the player's projectile attacks: neither totem case keeps its whole rate.
    from builder.search.assumptions import Assumptions

    rows = [{"group": 3, "name": "Spell Totem", "totemLimit": 1},
            {"group": 3, "name": "Grim Pillars", "byTotem": True},
            {"group": 4, "name": "Spark"}]

    class Build:
        def call(self, name, **kw):
            assert name == "activeSkills"
            return {"skills": rows}

    a = Assumptions.__new__(Assumptions)
    a.build, a.mods = Build(), []
    assert "used by a totem" in a.main_free(3, "Grim Pillars")
    assert "places totems" in a.main_free(3, "Spell Totem")
    assert a.main_free(4, "Spark") == ""
    a.cannons_ready(["Totems only use Skills when you fire an Attack Projectile"], [])
    assert a.main_free(3, "Grim Pillars") == "" and a.main_free(3, "Spell Totem") == ""
    a.cannons_ready(["+1 to maximum number of Summoned Totems"], [])
    assert "used by a totem" in a.main_free(3, "Grim Pillars")


def test_the_main_totems_placing_is_the_players_time(monkeypatch):
    # (TIME5; the manager 3 Dec ~03:30) a totem main keeps its whole rate, so placing its totems is charged: at
    # totem_deaths' placements a second x the summoning skill's own TotemPlacementTime, beside the kept-up casts
    from types import SimpleNamespace
    from builder.search import assumptions as a_mod
    from builder.search.inner import Search

    def deaths(build, found, main, stats, texts, out=None):
        out.update(rows={"Spell Totem": {"totemPlacementTime": 0.5}}, each={"Spell Totem": 0.25})
        return 0.25, ""
    monkeypatch.setattr(a_mod, "totem_deaths", deaths)
    monkeypatch.setattr(models, "PLAYER_TIME", True)
    main = SimpleNamespace(name="Grim Pillars", group=3, totem_limit=0)
    found = [SimpleNamespace(name="Spell Totem", group=3, totem_limit=2), main,
             SimpleNamespace(name="Shockwave Totem", group=5, totem_limit=1)]  # (a side totem: upkeep's own rule)
    group_rows = [{"name": "Grim Pillars", "totemPlacementTime": 0.2}]
    pob = SimpleNamespace(call=lambda name, **kw: {"rates": group_rows}, ctx=None)  # (ctx: PARSE9 c4ae249e1 reads its skill types; TRAIN185)
    place, how = a_mod.Assumptions.main_totem_placing(pob, found, main, {}, [])
    assert abs(place - 0.125) < 1e-12 and "Spell Totem placed 0.250 times a second" in how
    # (POE2T11037) PoB reads Spell Totem's placement time on the spells it uses, not on the summoning row
    monkeypatch.setattr(a_mod, "totem_deaths", lambda build, f, m, st, t, out=None: out.update(
        rows={"Spell Totem": {"speed": 5.0}}, each={"Spell Totem": 0.25}))
    place, how = a_mod.Assumptions.main_totem_placing(pob, found, main, {}, [])
    assert abs(place - 0.05) < 1e-12 and "the skills it uses" in how
    group_rows.clear()  # (nothing reads one: one use of the summoning skill at its speed)
    assert abs(a_mod.Assumptions.main_totem_placing(pob, found, main, {}, [])[0] - 0.05) < 1e-12
    monkeypatch.setattr(models, "PLAYER_TIME", False)  # (the ledger off: as before)
    assert a_mod.Assumptions.main_totem_placing(pob, found, main, {}, []) == (0.0, "")

    build = SimpleNamespace(objective=SimpleNamespace(upkeep_busy=0.0, upkeep_rates={}), main_totem_place=(0.125, how),
                            groups=lambda: [], ctx=None)
    search = Search.__new__(Search)
    search.build, search.upkeep_rows = build, {}
    monkeypatch.setattr("builder.search.inner.press_choices", lambda b: {})
    assert search.upkeep_sync() and build.objective.upkeep_busy == 0.125


def test_the_meteor_rate_holds_still_when_pobs_set_carries_its_own_line():
    # (TIME5; SEARCH58's POE2T10289: Meteors x0.075 <-> x97.5 on 68b6d904a1) the bridge's setRates TotalDPS carries the
    # model's installed DPS MORE line (AverageDamage doesn't): before, each pass read F / the last factor and flipped
    import pytest
    from builder.search.models import Skill

    meteors = Skill("Meteors", 1, attack=True, triggered=True, stat_set="Large Meteor")

    def sets(installed):
        return [{"label": "Small Meteor", "TotalDPS": 125.0, "AverageDamage": 100.0},
                {"label": "Large Meteor", "TotalDPS": 375.0 * installed, "AverageDamage": 300.0}]

    F = (100 / 0.15 * 14 / 15 + 300 / 0.15 / 15) * 0.5 / 375
    mods, seen = [], []
    for _ in range(5):  # (passes: each reads PoB's sets under the lines the last pass installed)
        installed = models.meteor_previous(mods, "Meteors")
        mods, _ = models.meteor_rate_model(meteors, sets(installed), 0.5, "half", previous=installed)
        seen.append(1 + mods[0]["value"] / 100)
    assert seen == [pytest.approx(F, rel=1e-4)] * 5 and mods[0]["tag"] == models.METEOR_TAG
    # (the old reading, previous ignored: it alternates F, 1, F, 1 ... around PoB's set)
    old, flips = [], []
    for _ in range(4):
        installed = models.meteor_previous(old, "Meteors")
        old, _ = models.meteor_rate_model(meteors, sets(installed), 0.5, "half")
        flips.append(round(1 + old[0]["value"] / 100, 3))
    assert flips[0] != flips[1] and flips[0] == flips[2]
    # (a -100% pass: PoB's set reads 0 under it; the buff up again: one pass with no line, then the rate)
    mods, _ = models.meteor_rate_model(meteors, sets(1.0), 0.0, "none")
    assert mods[0]["value"] == -100
    installed = models.meteor_previous(mods, "Meteors")
    assert installed == 0
    assert models.meteor_rate_model(meteors, sets(installed), 0.0, "none", previous=installed)[0][0]["value"] == -100
    mods, notes = models.meteor_rate_model(meteors, sets(installed), 0.5, "half", previous=installed)
    assert mods == [] and "the next reads the meteor rate again" in notes[0]["basis"]
    mods, _ = models.meteor_rate_model(meteors, sets(1.0), 0.5, "half", previous=1.0)
    assert 1 + mods[0]["value"] / 100 == pytest.approx(F, rel=1e-4)


def _storm_rows(main_dps: float = 1000.0) -> list[dict]:
    # (TIME6) a side Icestorm PoB scores on its 0.15 s hit timer, 8 s storms, 0.8 s casts, beside a main that needs casts
    return [{"index": 1, "name": "Ice Nova", "speed": 1.2, "castRate": 1.2, "totalDPS": main_dps},
            {"index": 6, "name": "Icestorm", "speed": 1.25, "castRate": 1.25, "time": 0.15, "duration": 8.0,
             "repeats": 1, "totalDPS": 50000.0}]


def test_a_storm_cut_by_the_ledger_stays_up_while_its_granted_presses_keep_it_up():
    # (TIME6; the TRAIN 166 builder's note) pressed 0.25/s x 8 s = 2.0: twice the presses that keep one storm up. The
    # ledger grants a quarter of its asked time: the player presses 0.0625/s, the storm is up 0.5 of the fight (was 0.25)
    asks = models.TimeAsks([("Warcries", 0.95)], 0.0)
    scales, notes = models.press_model(_storm_rows(), 1, {6}, choices={"Icestorm": 0.25}, asks=asks)
    shares = _ledger(notes)
    assert _total(shares) <= 1.0 + 1e-9
    assert scales["Icestorm"] == pytest.approx(0.5)
    assert scales[models.PRESS_FIT + "Icestorm"] == pytest.approx(0.25)  # (its per-press adds follow its presses)
    # room for the presses that keep it up and a little more: it stays up all fight, and the spare presses (paying none
    # of its damage) give way to the main skill, which takes what's left
    asks = models.TimeAsks([("Warcries", 0.88)], 0.0)
    scales, notes = models.press_model(_storm_rows(), 1, {6}, choices={"Icestorm": 0.25}, asks=asks)
    shares = _ledger(notes)
    assert scales["Icestorm"] == pytest.approx(1.0)
    assert shares["main"] == pytest.approx(0.12 - 0.25 * 0.8 / 2)
    assert _total(shares) <= 1.0 + 1e-9


def test_a_storm_within_its_need_is_scaled_as_before():
    # 0.0625/s x 8 s = 0.5: every press counts, so a cut scales it linearly, as for any press
    asks = models.TimeAsks([("Warcries", 0.99)], 0.0)
    scales, _ = models.press_model(_storm_rows(), 1, {6}, choices={"Icestorm": 0.0625}, asks=asks)
    assert scales["Icestorm"] == pytest.approx(0.5 * 0.01 / (0.0625 * 0.8))


def test_the_storm_reading_switched_off_is_as_before(monkeypatch):
    monkeypatch.setattr(models, "LEDGER_STORM", False)
    asks = models.TimeAsks([("Warcries", 0.95)], 0.0)
    scales, _ = models.press_model(_storm_rows(), 1, {6}, choices={"Icestorm": 0.25}, asks=asks)
    assert scales["Icestorm"] == pytest.approx(0.25)  # (the capped ratio 1 x fit 0.25)


def _reledger_case(installed_share: float, read_share: float):
    # (TIME6) an Assumptions whose ledger read the main's lines at `read_share` while PoB now holds `installed_share`
    from builder.search.assumptions import Assumptions

    a = object.__new__(Assumptions)
    line = lambda share: {"kind": "Line", "line": models.TIME_LINE, "skill": "Main", "scale": -100 * share,
                          models.PLAYER_TIME_KEY: "Cast on Dodge's rolls"}
    a.mods = [line(installed_share)]
    a.ledger_read = ("Main", models.time_cuts([line(read_share)], "Main"))
    old = {"label": "The player's time, shared out*", "value": "old"}
    a.press_notes_pass = [old]
    a.active = [{"label": "other"}, old]
    calls = []

    def rate_presses():
        calls.append(1)
        return [{"label": "The player's time, shared out*", "value": "new"}]
    a.rate_presses = rate_presses
    return a, calls


def test_the_ledger_is_read_again_when_the_installed_time_lines_moved():
    a, calls = _reledger_case(0.81, 0.435)
    a.reledger()
    assert calls == [1]
    assert [n["value"] for n in a.active if n.get("label") == "The player's time, shared out*"] == ["new"]
    assert {"label": "other"} in a.active
    a, calls = _reledger_case(0.435, 0.435)  # (unchanged: no extra read)
    a.reledger()
    assert calls == []


def test_the_reread_switched_off_is_as_before(monkeypatch):
    from builder.search.assumptions import Assumptions

    monkeypatch.setattr(Assumptions, "LEDGER_REREAD", False)
    a, calls = _reledger_case(0.81, 0.435)
    a.reledger()
    assert calls == []


def _free_main_dps(free_ailments: bool, monkeypatch) -> float:
    # (TIME6; RAMP10's note) a free main (triggered by data) whose CombinedDPS is 1,000 hits + 600 Ignite, at the
    # objective's busy 0.3: Objective.dps subtracts busy x CombinedDPS, the ledger's scales must give all of it back
    from builder.search.objective import Objective, ADDED_FIELD

    monkeypatch.setattr(models, "FREE_AILMENTS", free_ailments)
    rows = [{"index": 1, "name": "Comet", "speed": 1.0, "castRate": 1.0, "totalDPS": 1000.0},
            {"index": 2, "name": "Side", "speed": 0.5, "castRate": 1.0, "totalDPS": 10.0}]
    asks = models.TimeAsks([], 0.3, free="Comet is triggered (by data), not cast")
    scales, _ = models.press_model(rows, 1, {2}, choices={"Side": 0.5}, asks=asks)
    o = object.__new__(Objective)
    o.base_full, o.extra, o.entry_scales, o.press_scales, o.on_death = True, False, {}, scales, set()
    o.press_busy, o.glory_busy, o.upkeep_busy, o.cull_scale = 0.3, 0.0, 0.0, 1.0
    o.life_factor = o.uptime_factor = 1.0
    o.whole_scales, o.added_dps = {}, 0.0
    stats = {"FullDPS": 1000.0 + 600.0 + 10.0, "CombinedDPS": 1600.0, ADDED_FIELD: 0.0,
             "SkillDPS": [{"name": "Comet", "dps": 1000.0, "count": 1},
                          {"name": "Best Ignite DPS", "source": "Comet", "dps": 600.0, "count": 1},
                          {"name": "Side", "dps": 10.0, "count": 1}]}
    side = 10.0 * scales["Side"]
    return o.dps(stats) - side


def test_a_free_mains_ailments_are_given_back_the_busy_too(monkeypatch):
    assert _free_main_dps(True, monkeypatch) == pytest.approx(1600.0)  # (whole: hits and Ignite)
    assert _free_main_dps(False, monkeypatch) == pytest.approx(1600.0 - 0.3 * 600.0)  # (as before: busy x its Ignite lost)


def test_the_ledger_writes_each_pressed_skills_granted_uses_for_energy_feed(monkeypatch):
    # (TIME7; MECHB100's note, the manager's ruling 4 Dec) ONE split of the player's time: the uses a second the ledger
    # grants each pressed skill (TIME_USES), for energy_feed to read instead of its own leftover. A storm's entry is
    # its uptime, not its uses: cut to a quarter of its asked time it stays up half the fight (scale 0.5), but the
    # player presses only a quarter of the asked 0.25/s
    asks = models.TimeAsks([("Warcries", 0.95)], 0.0)
    scales, _ = models.press_model(_storm_rows(), 1, {6}, choices={"Icestorm": 0.25}, asks=asks)
    assert scales["Icestorm"] == pytest.approx(0.5)
    assert scales[models.TIME_USES + "Icestorm"] == pytest.approx(0.25 * 0.25)
    assert models.TIME_USES + "Ice Nova" not in scales  # (the main: not a pressed group, the reader keeps its own)
    # within the fight: its whole asked rate (here once per its 8 s Duration, to keep it up: 0.125/s)
    scales, _ = models.press_model(_storm_rows(), 1, {6}, choices={"Icestorm": 0.125}, asks=models.TimeAsks([], 0.0))
    assert scales[models.PRESS_FIT + "Icestorm"] == pytest.approx(1.0)
    assert scales[models.TIME_USES + "Icestorm"] == pytest.approx(1 / 8.0)
    # switched off: no key, as before
    monkeypatch.setattr(models, "LEDGER_USES", False)
    scales, _ = models.press_model(_storm_rows(), 1, {6}, choices={"Icestorm": 0.25}, asks=asks)
    assert not any(k.startswith(models.TIME_USES) for k in scales)


def _effect_hold_ledger(ask: float):
    # (TIME8; THE USER's Spirit Walker, POE2T11085 / 11086) a free main (persistent minions), a Command charged 6.7% of
    # the fight (what it pays is a round test number), and Wardbound Minions pressed for an effect (no damage of its own) asking `ask`
    rows = [{"index": 1, "name": "Morvak", "speed": 1.0, "castRate": 1.0, "totalDPS": 1000.0},
            {"index": 13, "name": "Wardbound Minions", "speed": 1.0, "castRate": 1.0, "totalDPS": 0.0}]
    spent = [{"rate": rows[1], "ratio": 1.0, "time": ask, "weight": 0.0}]
    asks = models.TimeAsks([], 0.0, [], [("Eternal Hunt's Command", 0.067)], {"Eternal Hunt's Command": 67000.0},
                           free="Morvak's minions act on their own")
    return models.player_time_ledger(rows, rows[0], spent, {}, [], asks)


def test_a_no_damage_press_taking_the_whole_fight_is_flagged(monkeypatch):
    label = "A press with no damage of its own takes the whole fight*"
    scales, notes = _effect_hold_ledger(1.0)
    assert scales[models.TIME_FIT + "Eternal Hunt's Command"] == 0.0  # (the ledger itself unchanged: paid first)
    row = next(n for n in notes if n["label"] == label)
    assert "Wardbound Minions 100.0%" in row["basis"] and "Eternal Hunt's Command" in row["basis"]
    # the paid Ward share (MECHB101's fix: ~8.8%): room for the Command, no row
    scales, notes = _effect_hold_ledger(0.088)
    assert scales[models.TIME_FIT + "Eternal Hunt's Command"] == 1.0
    assert not any(n["label"] == label for n in notes)
    # switched off: no row, the same scales
    monkeypatch.setattr(models, "EFFECT_FLAG", False)
    off, notes = _effect_hold_ledger(1.0)
    assert not any(n["label"] == label for n in notes)
    assert off == _effect_hold_ledger(1.0)[0]
