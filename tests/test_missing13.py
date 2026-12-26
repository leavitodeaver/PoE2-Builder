"""MISSING13's small faults that need no Path of Building."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder import ledger, rules10


@pytest.mark.parametrize("line, right", [
    ("Leeches 5.9% of Physical Damage as Life", "Leeches 5.9% of Physical Attack Damage as Life"),
    ("Leeches 0.5% of Physical Damage as Life", "Leeches 0.5% of Physical Attack Damage as Life"),
    ("Leeches (0.5-1.3)% of Physical Damage as Mana", "Leeches (0.5-1.3)% of Physical Attack Damage as Mana"),
    ("Leeches 6% of Physical Damage as Mana", "Leeches 6% of Physical Attack Damage as Mana")])
def test_u243_a_corrected_leech_line_keeps_its_number(line, right):
    """(E2's U243) The correction rounded 5.9% to 6% and an essence's 0.5% to 0."""
    assert ledger.wrong(line)[1] == right


def test_u243_a_third_of_eleven_is_no_whole_number():
    line = "11% of Chaos Damage from Hits taken as Damage of a random Element"
    assert ledger.translate(line)[1] == [f"3.67% of Chaos Damage from Hits taken as {e} Damage" for e in ("Fire", "Cold", "Lightning")]
    assert ledger.translate(line.replace("11", "15"))[1][0].startswith("5% of ")


def test_u219_a_certain_deflect_after_four_seconds_without_one():
    """(E0's U219) Bait and Switch: worth the most at a low Deflect chance and few hits, nothing at 100%."""
    from builder.search import missing13 as m13

    assert m13.rested_deflect_chance(0, 0.5) == pytest.approx(100 / 3)  # (4 s, then the next hit: 1 of 3 hits at one in 2 s)
    assert m13.rested_deflect_chance(1e-7, 0.5) == pytest.approx(100 / 3, rel=1e-6)
    assert m13.rested_deflect_chance(50, 1.2) == pytest.approx(52.38, abs=0.01)  # (a 400,000-hit simulation: 52.48)
    assert m13.rested_deflect_chance(100, 1) == pytest.approx(100) and m13.rested_deflect_chance(30, 0) == 30
    for line in ("Deflect Hits you take if you haven't Deflected Recently",
                 "Deflect the next Hit you take if you haven't Deflected Recently"):
        mods, notes = m13.rested_deflect([line], 20, 1000, 0.5)
        assert mods[0]["name"] == "DeflectionRating" and mods[0]["value"] > 0 and "20% -> 43%" in notes[0]["value"]
        got = 150 - 150 / (1 + (1 + mods[0]["value"] / 1000) * (150 / 130 - 1))
        assert got == pytest.approx(m13.rested_deflect_chance(20, 0.5))
        assert m13.rested_deflect([line], 0, 0, 0.5, (20, 1000))[0][0]["value"] > 0  # (none of its own: PoB's probe)
        assert m13.rested_deflect([line], 0, 0, 0.5)[0] == [] and m13.rested_deflect([line], 100, 5000, 1)[0] == []
    assert m13.rested_deflect(["Deflect Hits"], 20, 1000, 0.5) == ([], [])


def test_u219_a_rested_deflect_grants_a_frenzy_charge():
    """The same passive's other line: it was read as a Charge source with no rate, 0."""
    from builder.search import conditions, missing13 as m13

    line = "Deflecting grants a Frenzy Charge if you haven't Deflected Recently"
    rate = lambda chance, hits, kind="Frenzy": conditions._charge_rate(line, kind, {m13.RESTED_DEFLECT_KEY: (chance, hits)})
    assert rate(0, 0.5)[0] == pytest.approx(1 / 6)  # (4 s, then the next hit 2 s later)
    assert rate(20, 0.5)[0] == pytest.approx(0.6703 * 0.5 * 0.4313, abs=1e-4)
    assert rate(100, 5)[0] == pytest.approx(0, abs=1e-6) and conditions._charge_rate(line, "Frenzy", {})[0] == 0
    assert rate(20, 0.5, "Power") is None


@pytest.mark.parametrize("line, entry", [
    ("35% of Physical damage taken as Lightning damage while Blocking", "model-cov77-shield-raised-lightning"),
    ("You take 12% of damage from Blocked Hits while Blocking", "model-read-raised-shield-block-taken")])
def test_u218_the_shield_suffixs_new_words_are_known(line, entry):
    """(E0's U218) Both lines count since 17 December (test_mechr23_wording_sweep); our own list of read lines said they don't."""
    from builder.ledger import coverage

    assert coverage.ignored_line_status(line, False)[:2] == ("model", entry)


def test_u217_a_totem_older_than_four_seconds_gives_you_onslaught():
    """(E0's U217) Ramako's Solstice: from the Totems' own lives and where you stand."""
    from builder.search import conditions, missing13 as m13

    def totem(**kw):
        return {"name": "Shockwave Totem", "up": 1.0, "life": 12.0, "duration": 12.0, "melee": False, **kw}

    assert m13.totem_onslaught(4, [totem()], 5)[0] == pytest.approx(2 / 3)
    assert m13.totem_onslaught(4, [totem(up=0.5)], 5)[0] == pytest.approx(1 / 3)
    assert m13.totem_onslaught(4, [totem(up=2.0)], 5)[0] == pytest.approx(8 / 9)
    assert m13.totem_onslaught(4, [totem(life=3.0, periodic=True)], 5)[0] == 0  # (re-placed each 3 s: none gets that old)
    assert m13.totem_onslaught(4, [totem(melee=True)], 5)[0] == 0 and m13.totem_onslaught(4, [totem(melee=True)], 1)[0] > 0
    assert m13.totem_onslaught(4, [], 1)[0] == 0 and m13.totem_onslaught(4, [totem(life=0.0)], 1)[0] == 0
    random_ends = m13.older_share(4, 6.0, 12.0)  # (k = 0.1328: (e^-4k - e^-12k) / k / 6)
    assert random_ends == pytest.approx(0.4828, abs=1e-4) and m13.older_share(4, 1e-6, 12.0) == pytest.approx(0, abs=1e-6)
    line = "Your Totems grant Onslaught to allies in their Presence if they have been Summoned for 4 seconds"
    assert m13.TOTEM_ONSLAUGHT.match(line) and conditions.onslaught_uptime([line], {}) == (0.0, "")
    got = conditions.onslaught_uptime([line], {"_m13_totem_onslaught": (0.6, "probe")})
    assert "60%" in got[1] and "Totem" in got[1]


def test_u225_an_overgrown_totems_life_after_the_first_storm():
    """(TRAIN194A's U225) Tawhoa's Overgrowth: the share of a Totem's life after something Overgrew it."""
    from builder.search import missing8, missing13 as m13

    assert m13.after_first(0, 5, 12) == 0 and m13.after_first(0.1, 5, 0) == 0
    assert m13.after_first(0.2, 5, 12) == 1  # (a storm always up)
    for uses in (0.05, 0.1, 0.3):  # (drinks: as Spring Forest's Plants)
        assert m13.after_first(uses, 0, 12) == pytest.approx(missing8.flask_overgrow_share(uses, 12))
    # a 5 s storm each 10 s on a 12 s life: half the Totems at once, the others after 2.5 s on average
    assert m13.after_first(0.1, 5, 12) == pytest.approx(0.5 + 0.5 * (12 - 2.5) / 12)


def test_u225_the_aftershock_joins_the_slams_sum():
    from builder.search import missing13 as m13, models

    main = models.Skill(name="Ancestral Slam", attack=True, melee=True, by_totem=True)

    def said(grown):
        return models.aftershock_model([], {"Speed": 1.0}, main, {"Slam", "Melee", "Attack"}, [], {"Two Hand Mace"}, True,
                                       translate=lambda t: None, overgrown=grown)[0]

    assert said((0.0, "")) == [] and said((20.0, "probe"))[0]["value"] == pytest.approx(20.0)
    # the Shockwave Totem's own Slam: what the ledger gave it for the Slams you use yourself comes off again
    own = models.Skill(name="Shockwave Slam", attack=True, melee=True, by_totem=True)
    line = "25% Surpassing chance for Slam Skills you use yourself to cause an Aftershock"
    off = models.aftershock_model([line], {"Speed": 1.0}, own, set(m13.TOTEM_OWN_SLAMS[own.name]), [], set(), True)[0]
    assert off[0]["value"] == pytest.approx(100 / 1.25 - 100)
    lines = ["Your Melee Totems can be Overgrown", "Skills used by Overgrown Totems have:",
             "\u2022Slams have 25% chance to cause an additional Aftershock"]
    assert m13.TOTEM_OVERGROWN_SLAM.search(lines[2]).group(1) == "25"
    assert m13.overgrown_totem(None, lines, [main], None, [], None) == (0.0, "")
    assert m13.overgrown_totem(None, ["Slams"], [main], main, ["Slam", "Melee"], None) == (0.0, "")


@pytest.mark.parametrize("moves, roll", [(0.3, 0.7), (0.1, 0.5), (1.0, 0.7), (0.05, 0.0)])
def test_u235_bastion_of_light_from_how_long_you_stand(moves, roll):
    """(E2's U235) Bastion of Light's two shares against a plain replay of random moves."""
    import random

    from builder.search import missing13 as m13

    dice, end, up, inside, clock, cover = random.Random(5), 200_000.0, 0.0, 0.0, 0.0, 0.0  # (cover: the Buff is up until then)
    while clock < end:
        stand = dice.expovariate(moves)
        if stand >= 2.0:
            charged, leaves = clock + 2.0, clock + stand
            up += max(min(cover, charged) - clock, 0.0) + (leaves - charged)
            inside += leaves - charged
            cover = leaves + 8.0
        else:
            leaves = clock + stand
            up += max(min(cover, leaves) - clock, 0.0)
        clock = leaves + roll
        up += max(min(cover, clock) - leaves, 0.0)
    got = m13.bastion_shares(moves, roll)
    assert got[0] == pytest.approx(up / clock, abs=0.012) and got[1] == pytest.approx(inside / clock, abs=0.012)


def test_u235_bastions_ends_and_its_light_stuns():
    from builder.search import missing13 as m13, recovery

    assert m13.bastion_shares(0, 0.7) == (1.0, 1.0) and m13.bastion_shares(50, 0.7) == (0.0, 0.0)
    assert all(0 <= x <= 1 for m in (1e-6, 0.01, 2.0, 5.0, 10.0) for x in m13.bastion_shares(m, 0.7))
    import unittest.mock as mock
    with mock.patch.object(recovery, "_light_stuns", lambda read, cadence: (0.5, "probe")):
        assert recovery._light_stuns_raised({"_bastion_share": 0.6})[0] == pytest.approx(0.2)
        assert recovery._light_stuns_raised({"_bastion_share": 0.6, "_refute_share": 0.5})[0] == pytest.approx(0.1)


def test_u238_a_parry_hits_for_the_corrupted_blood_on_the_boss():
    """(E2's U238) Bloodbarrier's second line."""
    from builder.search import missing13 as m13, models

    line = "Deal Physical damage equal to 5% of target's Corrupted Blood when inflicting Parried"
    held = models.corrupted_blood_held(20_000, 100_000, 5e6, 2e6)[0]
    assert held > 0
    added, notes = m13.blood_parry([line], 20_000, 100_000, 5e6, 2e6, 0.25, 20)
    assert added == pytest.approx(0.05 * models.corrupted_blood_held(20_000, 100_000 + added, 5e6, 2e6)[0] * 0.8 * 0.25) and notes
    assert 0.9 * 0.05 * held * 0.2 < added < 0.05 * held * 0.2
    # a weak build: its damage counts in the fight's length, so it can't feed on a fight of hours
    weak, _ = m13.blood_parry([line], 170, 10, 13.4e6, 1.1e6, 0.2, 0)
    assert 0 < weak < 0.2 * 0.05 * models.corrupted_blood_held(170, 10, 13.4e6, 1.1e6)[0] / 2
    assert all(m13.blood_parry([line], i, d, 5e6, s, r, 0)[0] >= 0 for i in (0, 1, 1e9) for d in (0, 1e-9, 1e12) for s in (0, 1e6) for r in (0, 9))
    assert m13.blood_parry([line], 20_000, 100_000, 5e6, 2e6, 0.0, 20)[0] == 0 == m13.blood_parry([line], 0, 100_000, 5e6, 2e6, 1, 0)[0]
    assert m13.blood_parry(["Deal Physical damage"], 20_000, 100_000, 5e6, 2e6, 1, 0) == (0.0, [])


def test_u240_the_keepers_own_flame_training():
    """(E2's U240) your Melee Hits' stacks on the Keeper of the Flame, on its own group alone."""
    from builder.search import missing13 as m13

    line = "You and your Keeper of the Flame Melee Hits grant the other Flame Training"
    mods, notes = m13.keeper_training([line], [4, 2], 0.5, "probe")
    assert [m["group"] for m in mods] == [2, 4] and all(m["minion"] and m["modFlags"] == ["Attack"] for m in mods)
    assert mods[0]["value"] == pytest.approx(0.5 * 4 * 4) and "2.00 stacks" in notes[0]["value"]
    assert m13.keeper_training([line], [2], 9, "")[0][0]["value"] == pytest.approx(20.0)
    assert m13.keeper_training([line], [2], 0, "")[0] == [] and m13.keeper_training([line], [2], 0, "")[1]
    assert m13.keeper_training([line], [], 9, "") == ([], []) == m13.keeper_training(["Melee"], [2], 9, "")


@pytest.mark.parametrize("others", [0.05, 0.2, 0.4, 0.8])
@pytest.mark.parametrize("free", [0.0, 50.0])
def test_u240_penances_overload_against_a_replay(others, free):
    """(E2's U240) the main Ammunition skill's shots with Penance's bolts, against a replay of its rounds."""
    from builder.search import missing13 as m13

    rate, clip, reload, interval = 4.0, 8.0, 2.0, 1.0
    keep = 1 / (1 - free / 100)
    bolts, clock, shots, extra = clip * keep, 0.0, 0.0, 0.0
    for _ in range(4000):
        fire = (bolts + extra * keep) / rate
        # the others fire in what the clip leaves: at least the Reload, at least their share of the round
        rest = max(reload, others * fire / (1 - others))
        inactive = others * (fire + rest)
        clock, shots = clock + fire + rest, shots + fire * rate
        extra = min(inactive / interval, clip / 2)
    mine = bolts * (1 - others) / (bolts / rate + reload)  # (the tool's own reading: PoB's round x the main's share)
    assert m13.overload_factor(rate, bolts, reload, others, free, interval) == pytest.approx(shots / clock / mine, rel=0.004)


def test_u240_overload_in_the_background_reload():
    """(E2's U240) no Penance: the rule before it, digit for digit; with it never less; every input ends."""
    from builder.search import missing13 as m13

    for others in (0.05, 0.3, 0.6, 0.95):
        plain = min(1 / (1 - others), 1 + 2.0 * 4.0 / 8.0)
        assert m13.overload_factor(4.0, 8.0, 2.0, others, 0, 0) == pytest.approx(plain)
        assert m13.overload_factor(4.0, 8.0, 2.0, others, 0, 1.0) >= plain - 1e-9
    assert m13.overload_factor(4.0, 8.0, 2.0, 0.2, 0, 1.0) > 1.25
    for free in (0, 99.9, 100):
        assert 0 < m13.overload_factor(4.0, 8.0, 2.0, 0.95, free, 1e-6) < 1e3


def test_u244_the_next_strongest_ailment_while_a_side_skill_isnt_pressed():
    """(AUDIT112's A67-668) an unpressed skill's Ignite counts 0: the main skill's own burns instead."""
    from builder.search import missing13 as m13

    main = {"index": 1, "name": "Gas Grenade", "IgniteDPS": 60.0, "stackPotential": {"Ignite": 2.0}}
    shot = {"index": 2, "name": "Crossbow Shot", "IgniteDPS": 100.0, "stackPotential": {"Ignite": 4.0}}
    key, own = "Best Ignite DPS from Crossbow Shot", "Best Ignite DPS from Gas Grenade"
    got = lambda scales, plain=None, rows=(main, shot): m13.next_ailments(list(rows), 1, scales, plain or dict(scales))[0]
    assert got({key: 0.0, own: 1.0}) == {key: pytest.approx(0.6)}  # (never pressed: the main's 60 of its 100)
    assert got({key: 0.0, own: 0.5}) == {key: pytest.approx(0.3)}  # (the main's at its own share)
    assert got({key: 0.25, own: 1.0}) == {key: pytest.approx(0.25 + 0.75 * 0.6)}
    assert got({key: 1.0, own: 1.0}) == {}  # (kept up all fight)
    assert got({key: 0.2, own: 1.0}, {key: 0.4, own: 1.0}) == {}  # (another model's row: left)
    assert got({key: 0.0}, None, ({**main, "IgniteDPS": 0.0}, shot)) == {}  # (nothing else burns)
    assert got({key: 0.0}, None, (main, shot, {**shot, "index": 3})) == {}  # (two groups of one name)
    third = {"index": 3, "name": "Fireball", "IgniteDPS": 90.0, "stackPotential": {"Ignite": 1.0}}
    assert got({key: 0.0, own: 1.0, "Best Ignite DPS from Fireball": 0.1}, None, (main, shot, third))[key] == pytest.approx(0.6)
    assert got({key: 0.0, own: 1.0}, None, (main, shot, third))[key] == pytest.approx(0.6)  # (an unrated press counts 0)
    assert got({key: 0.0, own: 1.0}, None, (main, shot, {**third, "triggered": True}))[key] == pytest.approx(0.9)


def test_u251_two_timeless_lines_read_the_builds_tribute():
    """(E2's U251) Unreal Potential and Dreadful Fortitude, by the whole tens of Tribute."""
    from builder.search import conditions, recovery

    line = "1% chance when you gain a Charge to gain an additional Charge per 10 Tribute"
    assert conditions._extra_charges([line], "Power", 87)[0] == pytest.approx(0.08)
    assert conditions._extra_charges([line], "Power")[0] == 0 == conditions._extra_charges([line], "Power", 9)[0]
    assert "0 Tribute" in conditions._extra_charges([line], "Power")[2][0]
    assert conditions._extra_charges([line], "Power", 1e9)[0] == 1.0  # (at most one extra a gain)
    assert conditions._extra_charges_before_resonance([line], "Power", {"Frenzy": 0.5, "Power": 0.5}, 1.0, 50)[0] == pytest.approx(0.05)
    line = "Your Heavy Stun buildup empties 1% faster per 10 Tribute"
    assert recovery.decay_faster([line], True, 87) == 8 and recovery.decay_faster([line], True) == 0


# --- U210: what the Squire Consumes ends your Shock, Ignite and Freeze ----------------------------------------------------------
class _SquireBeside:
    """A Shock main in group 1; the Squire's group 2 with Siphoning Strike (Consumes Shock) and a plain Strike."""

    def __init__(self, alive=None):
        self.ctx = SimpleNamespace(all_gems={"Siphoning Strike": {"description": "Consumes Shock on the enemy to release a shockwave"}})
        self.objective = SimpleNamespace(press_choices={})
        self.minion_alive = alive

    def call(self, what, **kw):
        if what == "groups":
            return {"mainSocketGroup": 1, "groups": [
                {"index": 1, "gems": [{"name": "Spark"}]},
                {"index": 2, "gems": [{"name": "Summon Squire"}, {"name": "Siphoning Strike"}, {"name": "Boneshatter"}]}]}
        if what == "activeSkills":
            return {"skills": [{"name": "Summon Squire", "group": 2, "minionConsumes": {"skill": "Siphoning Strike", "Shock": True}},
                               {"name": "Siphoning Strike", "group": 2, "consumes": {"Shock": True}, "disabled": True},
                               {"name": "Boneshatter", "group": 2, "disabled": True}]}
        return {"rates": [{"index": 2, "name": "Summon Squire", "minionSpeed": 2.0}]}


def test_u210_the_squires_consumes_at_his_own_pace(monkeypatch):
    from builder.search import conditions, squire

    if not rules10.on():
        pytest.skip("the Squire is 1.0's")
    monkeypatch.setattr(squire, "moves_of", lambda build, index, lines=(): [
        {"name": "Siphoning Strike", "hit": 100.0, "time": 1.0, "strike": True}, {"name": "Boneshatter", "hit": 100.0, "time": 1.0, "strike": True}])
    pace = squire.rotation(squire.moves_of(None, 2))["uses"]["Siphoning Strike"]
    assert 0 < pace < 1.5
    got = conditions.side_consumes(_SquireBeside(), "Spark", caps={})["Shock"]
    assert got[0] == pytest.approx(pace) and "Squire's own pace" in got[1]  # (before: his first skill alone, at PoB's 2 a second)
    half = conditions.side_consumes(_SquireBeside({("Summon Squire", 2): 0.5}), "Spark", caps={})["Shock"]
    assert half[0] == pytest.approx(pace / 2)
    assert conditions.side_consumes(_SquireBeside(), "Spark", caps={}, companions=False) == {}  # (his own model's reading)
    shocked = {"_side_consumes": {"Shock": got}}
    assert conditions.side_consumed(0.8, shocked, "Shock", 5.0, 0.5) == pytest.approx(0.8 / (1 + 0.8 * pace * (1 + 1 / 2.5)))


def test_u210_primal_strikes_consumes_with_its_last_attack(monkeypatch):
    from builder.search import squire

    if not rules10.on():
        pytest.skip("the Squire is 1.0's")
    stab = {"time": 1.0, "lands": [(1.0, 100.0)]}
    primal = {"name": "Primal Strikes", "hit": 100.0, "time": 1.0, "strike": True}
    build = SimpleNamespace(minion_alive={("Summon Squire", 2): 0.5})
    monkeypatch.setattr(squire, "his_lines", lambda build: [])
    for moves, share in (([{**primal, "steps": [stab] * 3}], 1 / 3), ([primal], 1 / 3),
                         ([{**primal, "steps": [stab] * 3}, {**primal, "name": "Boneshatter"}], 0.0)):  # (by turns with another Strike)
        monkeypatch.setattr(squire, "moves_of", lambda build, index, lines=(): moves)
        uses = squire.rotation(moves)["uses"]["Primal Strikes"]
        assert squire.consumes_in_fight(build, 2, "Summon Squire")["Primal Strikes"] == pytest.approx(0.5 * uses * share, rel=0.03)


def test_u267_your_own_primal_strikes_consumes_with_its_last_attack(monkeypatch):
    from builder.search import conditions, models

    share = conditions.consumed_share
    assert share(3.0, 0.0, extra=0.5) == pytest.approx((1 / 3) / (1 / 3 + 1 + 2))  # (as before: each Hit Consumes)
    assert share(3.0, 0.0, extra=0.5, every=3) == pytest.approx((2 / 3) / (1 + 1 + 2))  # (of 3 Hits, 2 find it on average)
    stats = {"Speed": 3.0, "HitChance": 100.0, "_consumes": {"Shock": "Primal Strikes"}, "_ailment_others": {"Shock": [("Arc", 1.0, 0.5, 8.0)]}}
    assert conditions.ailment_uptime(stats, "Shock") == pytest.approx(share(3.0, 0.0, extra=0.5, every=3))
    assert conditions.shock_share(stats) == pytest.approx(share(3.0, 0.0, extra=0.5, every=3))
    other = {**stats, "_consumes": {"Shock": "a support of it"}}
    assert conditions.shock_share(other) == pytest.approx(share(3.0, 0.0, extra=0.5))
    # beside another main skill, pressed: one press in three
    found = {}
    for name in ("Primal Strikes", "Snap"):
        beside = _SquireBeside()
        beside.ctx = SimpleNamespace(all_gems={name: {"description": "can Consume Shock"}})
        beside.call = lambda what, name=name, **kw: {
            "groups": {"mainSocketGroup": 1, "groups": [{"index": 1, "gems": [{"name": "Spark"}]}, {"index": 2, "gems": [{"name": name}]}]},
            "activeSkills": {"skills": [{"name": name, "group": 2, "consumes": {"Shock": True}}]}}.get(what, {"rates": [{"index": 2, "name": name}]})
        with monkeypatch.context() as m:
            m.setattr(models, "press_group_rate", lambda *a: (0.6, "chosen", "MEDIUM"))
            found[name] = conditions.side_consumes(beside, "Spark", caps={})["Shock"][0]
    assert found == pytest.approx({"Snap": 0.6, "Primal Strikes": 0.2})


def test_u259_more_life_keeps_a_minion_alive_longer():
    from builder.search import missing13 as m13

    assert m13.life_slope(0.1, 0.1 / m13.LIFE_STEP) == pytest.approx(-1.0)  # (his hits only chip it: twice the Life, half the deaths)
    assert m13.life_slope(0.1, 0.1) == 0.0  # (every hit kills it either way)
    assert m13.life_slope(0.1, 0.0) == -8.0 and m13.life_slope(0.0, 0.0) == 0.0
    # dead over alive goes as its deaths: 1 to 1 becomes 1 to 2 with twice the Life
    assert m13.alive_at(0.5, -1.0, 2.0) == pytest.approx(2 / 3) and m13.alive_at(0.5, -1.0, 0.5) == pytest.approx(1 / 3)
    assert m13.alive_at(0.5, 0.0, 2.0) == pytest.approx(0.5)
    assert m13.alive_at(1.0, -1.0, 2.0) == 1.0 and m13.alive_at(0.0, -1.0, 2.0) == 0.0 and m13.alive_at(0.5, -1.0, 0.0) == 0.5


@pytest.mark.parametrize("method", ["gemDeltas", "itemDeltas", "nodeDeltas"])
def test_u259_a_quick_look_reads_minion_life_as_the_settle_does(monkeypatch, method):
    """(A67-680: +60% minion Life read x1.00 on a Spectre build and was x1.16 once settled)"""
    import math

    from builder.search import missing13 as m13, state
    from tests.test_searchb47_capped_whatif import build

    base = {"CombinedDPS": 10.0, "Minion.CombinedDPS": 90.0, "Minion.Life": 1000.0, "Minion.EnergyShield": 0.0}
    tough, frail = {**base, "Minion.Life": 1600.0}, {**base, "Minion.Life": 500.0}
    self, asked = build(base, 1.0), []
    self.minion_life_slope, self.minion_alive = ("Raise Spectre", 1, -1.0), {("Raise Spectre", 1): 0.5}
    self.objective.fields, self.objective.full, self._gem_trial, self.evals = ["Life"], False, False, 0
    self.objective.value = lambda s: s["CombinedDPS"] + s["Minion.CombinedDPS"]
    self.objective.score = lambda s: math.log1p(self.objective.value(s))
    self.objective.prepare = lambda s: s
    self.added_stats, self.tick = dict, lambda *a, **k: None

    def call(name, **kw):
        asked.append((name, tuple(kw["fields"])))
        return dict(base) if name == "stats" else {"results": [dict(tough), dict(frail), dict(base)]}
    self.call = call
    more, less, same = (score for score, _ in self._deltas(method, [{}, {}, {}]))
    assert more == pytest.approx(math.log1p(10 + 90 * m13.alive_at(0.5, -1.0, 1.6) / 0.5))
    assert less == pytest.approx(math.log1p(10 + 90 * m13.alive_at(0.5, -1.0, 0.5) / 0.5)) and less < same
    assert same == pytest.approx(math.log1p(100)) and asked[-1] == (method, ("Life", "Minion.EnergyShield", "Minion.Life"))
    self.minion_life_slope = None  # (no minion of the main skill's dies to the boss: nothing asked, nothing scaled)
    asked.clear()
    assert next(iter(self._deltas(method, [{}, {}, {}])))[0] == pytest.approx(same) and asked == [(method, ("Life",))]
    monkeypatch.setattr(state, "MINION_LIFE_WHATIF", False)
    self.minion_life_slope = ("Raise Spectre", 1, -1.0)
    assert self._deltas(method, [{}, {}, {}])[0][0] == pytest.approx(same)
