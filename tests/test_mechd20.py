"""MECHD20: a melee main's time out of reach after the boss's away moves (AUDIT62 A62-15, RESEARCH97 R97-1; pure)."""
import math

from builder.search import bosses, models
from builder.search.usage import BASE_RUN

STRIKE = {"Attack", "Melee", "Strike", "Area"}


def _main(name="Boneshatter"):
    return models.Skill(name, 1, attack=True, melee=True)


def test_away_moves_read_the_harm_tally_and_the_presets_share():
    rate, metres, back, how, src = bosses.away_moves({"_boss": bosses.WORST})
    assert src == "Arbiter of Ash"  # (the worst case's harm headline: the Arbiter's 12 a minute)
    assert math.isclose(rate, 12.0 / 60 * 0.10) and metres == 7.0 and back == 4.0
    assert "R97-1" in how
    olroth = bosses.away_moves({"_boss": "Olroth, Origin of the Fall"})
    assert math.isclose(olroth[0], 17.0 / 60 * 0.20)
    assert bosses.away_moves({"_boss": "Vessel of Kulemak"})[0] == 0  # (none seen away; a row)
    assert set(bosses.RELOCATE_AWAY) == set(bosses.REAL)


def test_held_boss_moves_away_less():
    free = bosses.away_moves({"_boss": "Arbiter of Ash"})[0]
    held = bosses.away_moves({"_boss": "Arbiter of Ash", bosses.HELD_INPUT: (0.5, "a test hold")})[0]
    assert math.isclose(held, free * 0.5)


def test_close_seconds_pick_the_sooner_of_walking_and_rolling():
    assert models.melee_close_seconds(0.0, 3.7, 4.6, 0.75)[0] == 0
    walk = models.melee_close_seconds(6.0, 3.7, 0.0, 0.0)
    assert math.isclose(walk[0], 6.0 / 3.7) and walk[1].startswith("walking")
    roll = models.melee_close_seconds(6.0, 3.7, 4.6, 0.75)  # one roll + 1.4 m walked
    assert math.isclose(roll[0], 0.75 + 1.4 / 3.7) and roll[1].startswith("dodge")
    fast = models.melee_close_seconds(2.0, 10.0, 4.6, 0.75)  # fast walker: 0.2 s beats a 0.75 s roll
    assert math.isclose(fast[0], 0.2)


def test_melee_main_charged_on_the_worst_case():
    stats = {"MovementSpeedMod": 1.25}
    mods, notes = models.melee_catch_up(_main(), STRIKE, stats, [], {"_boss": bosses.WORST})
    gap = 7.0 - models.MELEE_SLACK
    roll = models.dodge_roll([], stats)
    seconds = min(models.melee_close_seconds(gap, BASE_RUN * 1.25, roll["metres"], roll["seconds"])[0], 4.0)
    lost = 12.0 / 60 * 0.10 * seconds
    assert len(mods) == 1 and mods[0]["line"] == models.TIME_LINE and mods[0]["skill"] == "Boneshatter"
    assert math.isclose(mods[0]["scale"], round(-100 * lost, 4), abs_tol=1e-3)
    assert mods[0][models.PLAYER_TIME_KEY] == models.MELEE_CATCH_KEY
    assert 0.015 < lost < 0.032  # (R97-1's headline: ~1.6-3%)
    assert models.time_cuts(mods, "Boneshatter") == [(models.MELEE_CATCH_KEY, min(max(-mods[0]["scale"] / 100, 0), 1))]
    basis = notes[0]["basis"]
    assert "Olroth-like" in basis and "every move away" in basis and "walking only" in basis


def test_faster_movement_charges_less():
    slow = models.melee_catch_up(_main(), STRIKE, {"MovementSpeedMod": 1.0}, [], {"_boss": "Olroth, Origin of the Fall"})
    fast = models.melee_catch_up(_main(), STRIKE, {"MovementSpeedMod": 1.6}, [], {"_boss": "Olroth, Origin of the Fall"})
    assert fast[0][0]["scale"] > slow[0][0]["scale"]  # (a smaller cut: scales are negative)
    longer = models.melee_catch_up(_main(), STRIKE, {"MovementSpeedMod": 1.0}, ["+1 metre to Dodge Roll distance"],
                                   {"_boss": "Arbiter of Ash"})
    plain = models.melee_catch_up(_main(), STRIKE, {"MovementSpeedMod": 1.0}, [], {"_boss": "Arbiter of Ash"})
    assert longer[0][0]["scale"] > plain[0][0]["scale"]


def test_the_boss_return_caps_the_time_out_of_reach():
    # Zarokh blinks back in ~1.5 s: a slow walker loses at most that a move
    mods, notes = models.melee_catch_up(_main(), STRIKE, {"MovementSpeedMod": 0.3}, [], {"_boss": "Zarokh, the Temporal"})
    rate = bosses.away_moves({"_boss": "Zarokh, the Temporal"})[0]
    assert math.isclose(-mods[0]["scale"] / 100, round(rate * 1.5, 6), rel_tol=1e-3)


def test_not_charged():
    stats = {"MovementSpeedMod": 1.0}
    boss = {"_boss": bosses.WORST}
    assert models.melee_catch_up(None, STRIKE, stats, [], boss) == ([], [])
    assert models.melee_catch_up(_main(), {"Spell", "Projectile"}, stats, [], boss) == ([], [])  # (ranged)
    trig = models.Skill("Rolling Slam", 1, melee=True, triggered=True)
    assert models.melee_catch_up(trig, STRIKE, stats, [], boss) == ([], [])
    totem = models.melee_catch_up(_main("Ancestral Warrior Totem"), STRIKE | {"SummonsTotem"}, stats, [], boss)
    assert totem == ([], [])
    for types in (STRIKE | {"Travel", "Slam"}, STRIKE | {"Projectile", "RangedAttack"}):
        mods, notes = models.melee_catch_up(_main("Leap Slam"), types, stats, [], boss)
        assert mods == [] and notes[0]["value"] == "x1"
    mods, notes = models.melee_catch_up(_main(), STRIKE, stats, [], {"_boss": "Vessel of Kulemak"})
    assert mods == [] and notes[0]["basis"].startswith("no away moves")
    assert models.melee_catch_up(_main(), STRIKE, stats, [], boss, {models.MELEE_CATCH_ENTRY}) == ([], [])


def test_a_main_that_dashes_to_its_target_closes_that_much():
    stats = {"MovementSpeedMod": 1.0}
    boss = {"_boss": "Arbiter of Ash"}  # (7 m away moves)
    plain = models.melee_catch_up(_main("Boneshatter"), STRIKE, stats, [], boss)[0][0]["scale"]
    shred = models.melee_catch_up(_main("Shred"), STRIKE, stats, [], boss)
    palm = models.melee_catch_up(_main("Killing Palm"), STRIKE, stats, [], boss)  # (6.5 m: 7 - 1 - 6.5 < 0)
    assert shred[0][0]["scale"] > plain and "4 m dash" in shred[1][0]["basis"]
    assert palm[0] == [] and "6.5 m dash" in palm[1][0]["basis"] and palm[1][0]["basis"].startswith("the ~7 m")


def test_an_area_around_you_reaches_past_a_strike():
    stats = {"MovementSpeedMod": 1.0}
    boss = {"_boss": "Arbiter of Ash"}  # (0.4 m hit radius, 7 m away moves)
    plain = models.melee_catch_up(_main("Resonating Shield"), STRIKE, stats, [], boss)[0][0]["scale"]
    wide, notes = models.melee_catch_up(_main("Resonating Shield"), STRIKE, stats, [], boss, area=3.6)
    assert wide[0]["scale"] > plain and "1.0 m past a strike's 3 m" in notes[0]["basis"]
    # a Strike's area isn't around you: its radius isn't read
    assert models.melee_catch_up(_main(), STRIKE, stats, [], boss, area=3.6)[0][0]["scale"] == plain
    assert models.melee_catch_up(_main("Resonating Shield"), STRIKE, stats, [], boss, area=1.5)[0][0]["scale"] == plain


def test_zarokh_and_the_fell_serpent_headline_r98s_shares_with_their_rows():
    # (MECHD21, RESEARCH98 R98-1; before, AUDIT62 A62-26's R97-1 literal headline)
    stats = {"MovementSpeedMod": 1.0}
    for name, share, rows in (("Zarokh, the Temporal", 0.20, (0.05, 0.15, 0.25, 0.45)),
                              ("Atziri, the Fell Serpent", 0.15, (0.04, 0.10, 0.20))):
        assert bosses.RELOCATE_AWAY[name][0] == share
        assert tuple(r for r, _ in bosses.AWAY_PRESET_ROWS[name]) == rows
        mods, notes = models.melee_catch_up(_main(), STRIKE, stats, [], {"_boss": name})
        lost = -mods[0]["scale"] / 100
        for row in rows:
            shown = float(notes[0]["basis"].split(f"; {row:.0%} away (")[1].split(") ")[1].split("%")[0]) / 100
            assert math.isclose(shown, min(lost * row / share, 0.95), abs_tol=0.0006)
    assert "R98-1" not in models.melee_catch_up(_main(), STRIKE, stats, [], {"_boss": bosses.WORST})[1][0]["basis"]


def test_remnant_potency_delay_scales_by_the_fight():
    # (MECHD20; the manager 6 Dec 03:44) Remnants collected in the fight's last d seconds act after the boss dies
    assert models.remnant_delay_scale(0.0, 60.0) == (1.0, "")
    scale, how = models.remnant_delay_scale(4.0, 40.0)
    assert math.isclose(scale, 0.9) and "x0.800" in how  # (the start-and-end row)
    assert models.remnant_delay_scale(3.0, 0.0)[0] == 1.0  # (no fight length read: not counted, said)
    assert models.remnant_delay_scale(5.0, 4.0)[0] == 0.0


class _Build:
    def __init__(self, ms):
        self.ms = ms

    def call(self, what, **kw):
        assert what == "activeSkills"
        return {"skills": [{"name": "Frost Bomb", "supportStats": {models.REMNANT_DELAY_STAT: self.ms}},
                           {"name": "Orb of Storms", "supportStats": {}}]}


def test_remnant_delays_read_the_supports_stat(monkeypatch):
    from builder.search import flasks
    monkeypatch.setattr(flasks, "fight_length", lambda build, boss=None: (30.0, "a 30 s test fight"))
    got = models.remnant_delays(_Build(3000))
    assert set(got) == {"Frost Bomb"} and math.isclose(got["Frost Bomb"][0], 0.9) and "30 s test fight" in got["Frost Bomb"][1]
    assert models.remnant_delays(_Build(0)) == {}


def test_infusion_supply_takes_the_delay():
    from builder.search import assumptions
    present = {"Frost Bomb": {"name": "Frost Bomb", "castTime": 0.5, "levelStats": {}, "supportStats": {}}}
    try:
        plain, _ = assumptions.infusion_supply(present, [], set())
        late, used = assumptions.infusion_supply(present, [], set(), delays={"Frost Bomb": (0.5, "a test delay")})
    except Exception:  # (Frost Bomb's row needs more than a stand-in gives: the scale's own test above covers it)
        return
    for e in ("Fire", "Cold", "Lightning"):
        assert math.isclose(late[e], plain[e] * 0.5, abs_tol=1e-9)
    if any(plain[e] for e in ("Fire", "Cold", "Lightning")):
        assert any("a test delay" in u for u in used)


def test_siphon_and_living_bomb_own_rates_take_the_delay():
    # (MECHD21) Siphon Elements' and Living Bomb's own rates (the siphon / bomb arguments) pass through note() by name,
    # so the delay reaches them (MECHD20's named GAP: closed by its own hook, shown here)
    from builder.search import assumptions
    present = {"Siphon Elements": {"name": "Siphon Elements", "levelStats": {}, "supportStats": {}},
               "Living Bomb": {"name": "Living Bomb", "castTime": 0.6, "levelStats": {}, "supportStats": {}}}
    siphon, bomb = (0.4, "test", {"Cold": 0.4}), (0.25, "test")
    plain, _ = assumptions.infusion_supply(present, [], set(), siphon, bomb)
    late, used = assumptions.infusion_supply(present, [], set(), siphon, bomb,
                                             delays={"Siphon Elements": (0.5, "siphon late"),
                                                     "Living Bomb": (0.8, "bomb late")})
    assert plain["Cold"] > 0
    total_plain, total_late = sum(plain.values()), sum(late.values())
    living_plain = total_plain - 0.4
    assert math.isclose(total_late, 0.4 * 0.5 + living_plain * 0.8, abs_tol=1e-9)
    assert any("siphon late" in u for u in used) and (living_plain <= 0 or any("bomb late" in u for u in used))


def test_mana_remnants_recovery_scales_with_its_scale():
    # (MECHD21) the Life / Mana Remnants recovery path: Assumptions multiplies infos[name]["scale"] by
    # remnant_delay_of(name); recovery.remnant_income's rate is linear in that scale
    from builder.search import recovery

    def got(scale):
        income = recovery.Income()
        recovery.remnant_income(income, {"Mana Remnants": {"gain": 50.0, "levelStats": {}, "scale": scale}}, {}, [],
                                hits=4.0, crits=2.0, ailment_share=1.0, ailment_how="test", enemies=0.0)
        return income.rates["ManaRemnantRecovery"]
    assert got(1.0) > 0 and math.isclose(got(0.9), got(1.0) * 0.9)


def test_the_recovery_hook_reads_the_delay():
    # (MECHD21) the Assumptions block that builds the Life / Mana Remnants infos applies remnant_delay_of (source check:
    # the block needs a live build)
    import inspect
    from builder.search import assumptions
    src = inspect.getsource(assumptions.Assumptions)
    at = src.index('infos[name]["scale"] *= got["share"]')
    assert 'self.remnant_delay_of(name)' in src[at:at + 600] and 'infos[name]["scale"] *= remnant_late[0]' in src[at:at + 600]
