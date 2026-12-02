"""TIME1: the player-time ledger (models.player_time_ledger, press_model's `asks`): the main skill's time lines, the
objective's busy and the pressed side groups share ONE fight (AUDIT52 A52-22)."""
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
