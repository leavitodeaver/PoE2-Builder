"""MECHR59 for TRAIN190 (AUDIT96 A67-512 .. A67-517, A67-521): each press's time is charged by exactly one reader, whether or
not the skill is REQUIRED (MAINRULE2: a required skill's group is in Full DPS), and what a press gives counts at the presses
made. builder/search/press_charge.py holds the rule. Pure, no PoB."""
from __future__ import annotations

import re
from types import SimpleNamespace

import pytest

import builder.search.inner as inner
from builder.search import assumptions, involvement, models, persist_press, press_charge
from builder.search.press_charge import OwnPress

MAIN = {"index": 1, "name": "Spark", "speed": 2.0, "castRate": 2.0, "totalDPS": 1000.0}
BARRAGE = {"index": 2, "name": "Barrage", "speed": 0.32, "cooldown": 3.13, "castRate": 0.9, "totalDPS": 0.0}
PACT = {"index": 2, "name": "Dark Pact", "speed": 1.4, "castRate": 1.4, "totalDPS": 500.0}


def _model(row: dict, own: OwnPress | None = None, choices: dict | None = None, asks: bool = True, **asked):
    row = {**row, **({press_charge.ROW: own} if own else {})}
    return models.press_model([dict(MAIN), row], 1, {2}, choices=choices, asks=models.TimeAsks(**asked) if asks else None)


# --- press_model: a skill's own model charges its presses --------------------------------------------------------------

@pytest.mark.parametrize("asks", [True, False])
def test_a_press_its_own_model_charges_takes_no_time_again(asks):
    """(A67-515) Barrage's cast is in its own factor on the main skill; required, press_model charged it 35.7% on top."""
    before, _ = _model(BARRAGE, asks=asks)
    after, notes = _model(BARRAGE, OwnPress(0.3, "its cycle"), asks=asks)
    assert before["Spark"] == pytest.approx(1 - 0.32 / 0.9, abs=1e-2)
    assert after.get("Spark", 1.0) == pytest.approx(1.0)
    assert after["Barrage"] == pytest.approx(0.3 / 0.32)
    assert "0.00 of them charged here" in notes[0]["basis"]


def test_a_press_its_own_model_refuses_is_not_made():
    scales, notes = _model(BARRAGE, OwnPress(0.0, "costs more than it gives"))
    assert scales["Spark"] == pytest.approx(1.0) and scales["Barrage"] == 0.0
    assert "decided not to press it" in notes[0]["basis"]


def test_only_chosen_presses_beyond_its_own_are_charged_and_cut():
    scales, _ = _model(PACT, OwnPress(0.2, "its model"), {"Dark Pact": 0.5})
    assert scales["Spark"] == pytest.approx(1 - 0.3 / 1.4)
    assert scales["Dark Pact"] == pytest.approx(0.5 / 1.4)
    # (its model adds its own presses' damage: PoB's entry holds the rest)
    scales, _ = _model(PACT, OwnPress(0.2, "its model", counted=True), {"Dark Pact": 0.5})
    assert scales["Dark Pact"] == pytest.approx(0.3 / 1.4)
    # (half the fight taken elsewhere, the main worth more: the extra presses give way, its own model's stay)
    scales, _ = _model(PACT, OwnPress(0.2, "its model"), {"Dark Pact": 0.5}, objective=0.9)
    assert scales["Dark Pact"] == pytest.approx((0.2 + 0.3 * min(1.0, 0.1 / (0.3 / 1.4)) * 0) / 1.4, abs=0.1)
    assert scales[models.TIME_USES + "Dark Pact"] >= 0.2 - 1e-9


def test_the_register(monkeypatch):
    build = SimpleNamespace(item_presses={"Raise Shield": (0.25, "taps"), "Ruzhan's Trap": (1.0, "a djinn's Command")})
    press_charge.reset(build)
    press_charge.note(build, "Barrage", 0.3, "cycle")
    press_charge.note(build, "Temper Weapon", 0.1, "channels", late=True)
    assert press_charge.own(build, "Barrage").uses == 0.3
    assert press_charge.own(build, "Raise Shield").uses == 0.25  # (item_presses: the same answer)
    assert press_charge.own(build, "Spark") is None
    assert press_charge.names(build) == {"Barrage", "Temper Weapon"}
    rows = [{"index": 1, "name": "Barrage"}, {"index": 2, "name": "Barrage"}, {"index": 3, "name": "Ruzhan's Trap"}]
    press_charge.mark_rows(build, rows, 1, assumptions.COMMAND_NAMES)
    assert [press_charge.ROW in r for r in rows] == [False, True, False]
    press_charge.reset(build)  # (a model that runs after press_model: its last answer is kept one pass)
    assert press_charge.names(build) == {"Temper Weapon"}
    press_charge.reset(build)
    assert press_charge.names(build) == frozenset()
    monkeypatch.setattr(press_charge, "PRESS_CHARGE", False)
    assert press_charge.own(build, "Raise Shield") is None


# --- the own models' presses a second: the cycle their factor reads ------------------------------------------------------

def test_barrage_and_unleash_uses_are_their_cycles():
    _, _, how = models.barrage_model(1.5, 2.0, 40.0, 100.0, 1.2, 0.5, 1.0, 0.25)
    period = float(re.search(r"every ([\d.]+) s \(its cooldown", how).group(1))
    assert models.barrage_uses(1.5, 2.0, 100.0, 1.2, 0.5, 1.0, 0.25) == pytest.approx(1 / period, rel=0.01)
    _, how = models.unleash_factor(1.5, 2.0, 200.0, 1.1, 2.0, 0.6)
    period = float(re.search(r"every ([\d.]+) s \(its cooldown", how).group(1))
    assert models.unleash_uses(1.5, 2.0, 200.0, 1.1, 2.0, 0.6) == pytest.approx(1 / period, rel=0.01)


def test_mantra_uses_are_its_cycles():
    time, share, _ = models.mantra_cycle(2.0, 1.0, 8.0, 1.0, 3.0, 1.0)  # (8 attacks of 0.5 s, a 1 s cast: one a 5 s)
    assert models.mantra_uses(time, share, 2.0, 3.0) == pytest.approx(1 / 5.0)


def _skill(name: str, **kw):
    return models.Skill.of({"name": name, "group": 2, **kw})


def test_the_parry_plan_says_which_skill_it_presses():
    parry = models.parry_plan([_skill("Parry", attack=True)], {"Speed": 1.0, "HitChance": 100.0}, True)
    assert parry.pressed == ("Parry", pytest.approx(1 / models.PARRY_EVERY)) and parry.lost > 0
    assert models.parry_plan([_skill("Parry", attack=True)], {"Speed": 1.0, "HitChance": 100.0}, False).pressed == ("", 0.0)


# --- Pounce beside another Mark (A67-514) --------------------------------------------------------------------------------

def _pounce(**kw):
    return {"index": 2, "enabled": True, "fullDPS": True, "gems": [{"name": "Pounce"}], **kw}


def test_a_pounce_no_mark_model_rates_is_press_models():
    build, carriers = SimpleNamespace(), models.MARK_CARRIERS
    assert press_charge.free_carriers(build, [_pounce()], 1, carriers) == {2}
    assert press_charge.free_carriers(build, [_pounce(fullDPS=False)], 1, carriers) == set()
    assert press_charge.free_carriers(build, [_pounce()], 2, carriers) == set()  # (the main skill)
    assert press_charge.free_carriers(build, [_pounce()], 1, carriers, {(2, "Pounce")}) == set()  # (PoB disables it)
    press_charge.note(build, "Pounce", 1 / 8, "the Mark model's")  # (it casts the one Mark: rated and charged there)
    assert press_charge.free_carriers(build, [_pounce()], 1, carriers) == set()


# --- what a press gives counts at the presses made (A67-517) ------------------------------------------------------------

def _assume(monkeypatch, full: bool, chosen: float | None, fit: float | None = None, own: float | None = None,
            main: bool = False, row: dict | None = None):
    name = "Archon of Chayula"
    scales = {} if fit is None else {models.PRESS_FIT + name: fit}
    group = {"index": 2, "enabled": True, "fullDPS": full, "main": main, "gems": [{"name": name}], "skills": [{"name": name}]}
    build = SimpleNamespace(
        groups=lambda: [group], ctx=SimpleNamespace(gems={}, all_gems={}),
        objective=SimpleNamespace(press_choices={} if chosen is None else {name: chosen}, press_scales=scales),
        call=lambda what, **kw: {"rates": [{"index": 2, "name": name, "speed": 1.25, **(row or {})}]})
    if own is not None:
        press_charge.note(build, name, own, "its own model")
    monkeypatch.setattr(assumptions, "pressed_group", lambda g, gems, granted=None: bool(g.get("fullDPS")))
    assume = object.__new__(assumptions.Assumptions)
    assume.build = build
    return assume.press_share(name, 0.04)


@pytest.mark.parametrize("full, chosen, fit, share", [
    (True, None, None, 0.0),  # (required, no rate chosen: never pressed, so it gives nothing)
    (True, 0.02, None, 0.5), (True, 0.02, 0.5, 0.25), (True, 1.0, None, 1.0),
    (False, None, None, 1.0),  # (outside Full DPS: glory_busy charges every use its Glory pays for)
    (False, 0.02, None, 0.5)])
def test_archon_of_chayula_gives_at_its_presses(monkeypatch, full, chosen, fit, share):
    got, how = _assume(monkeypatch, full, chosen, fit)
    assert got == pytest.approx(share)
    assert bool(how) == (share < 1)


def test_a_use_charged_as_it_stands_gives_in_full(monkeypatch):
    assert _assume(monkeypatch, True, None, main=True) == (1.0, "")
    assert _assume(monkeypatch, True, None, own=0.04) == (1.0, "")  # (its own model decides and charges)
    assert _assume(monkeypatch, True, None, row={"speed": 0}) == (1.0, "")  # (no press_model row to hold it)


# --- Snap and Living Bomb: one press rate for time, damage and Infusions (A67-512 / A67-513) ------------------------------

def test_an_unpressed_snap_makes_no_infusions():
    ups = {next(iter(assumptions.SNAP_AILMENTS)): 1.0}
    element = next(iter(assumptions.SNAP_AILMENTS.values()))
    supply = lambda snap: assumptions.infusion_supply({"Snap": snap}, [], ups)[0][element]
    assert supply({}) > 0  # (not pressed in Full DPS: remnant_presses charges that rate)
    assert supply({assumptions.SNAP_PRESS: (0.0, "")}) == 0.0
    assert supply({assumptions.SNAP_PRESS: (0.5, "")}) == pytest.approx(0.5)
    assert supply({assumptions.SNAP_PRESS: (0.5, ""), assumptions.SOURCE_FIT: 0.4}) == pytest.approx(0.2)


def test_a_seed_is_planted_as_each_explodes():
    row = {"index": 2, "name": "Living Bomb", "speed": 1.4, "castRate": 1.4, "duration": 15.0, "totalDPS": 500.0}
    assert models.press_use_rate(row)[0] == pytest.approx(1 / 15)
    seeded = {**row, models.SEED_RATE: (0.4, "one per 2.5 s")}
    assert models.press_use_rate(seeded)[0] == models.press_use_rate(seeded, 1.0)[0] == pytest.approx(0.4)
    scales, _ = _model(seeded)
    assert scales["Living Bomb"] == pytest.approx(0.4 / 1.4) and scales["Spark"] == pytest.approx(1 - 0.4 / 1.4)
    assert models.press_use_rate({**row, models.SEED_RATE: (0.0, "never explodes")}, 1.0)[0] == 0.0


# --- whole names (A67-516) and the Banner's own half (A67-521) -----------------------------------------------------------

@pytest.mark.parametrize("main, name, same", [
    ("Arc", "Arctic Armour", False), ("Arc", "Archon of Chayula", False), ("Snap", "Time Snap", False),
    ("Barrage", "Oil Barrage", False), ("Vulnerability", "Moment of Vulnerability", False), ("Arc", "Arc", True),
    ("Skeletal Warrior", "Skeletal Warrior Minion", True), ("Rapid Shot", "Load Rapid Shot", True),
    ("Summon Skeletal Warrior", "Skeletal Warrior", True), ("Living Lightning", "Living Lightning II", True),
    ("Spark", "Spark (Cold-Infused)", True), ("Spark", None, False)])
def test_a_skill_is_named_whole(main, name, same):
    assert involvement.is_main(main, name) is same


def test_an_added_source_is_named_by_whole_words():
    assert involvement.names_it("living lightning", "living lightning bolts")
    assert not involvement.names_it("arc", "arctic armour")


def test_a_required_arc_takes_only_its_own_group():
    groups = [{"index": i, "gems": [{"name": n}]} for i, n in enumerate(("Spark", "Arc", "Arctic Armour",
                                                                        "Archon of Chayula", "Detonate Minion"), 1)]
    rows = [{"name": g["gems"][0]["name"], "group": g["index"]} for g in groups]
    rows[-1]["name"] = "Explosive Demise"  # (a gem whose active skill has another name: found by its gem)
    build = SimpleNamespace(groups=lambda: groups, main_group=lambda: groups[0], ctx=SimpleNamespace(
        request=SimpleNamespace(require=SimpleNamespace(skills=["Spark", "Arc", "Detonate Minion"]))))
    assert assumptions.named_main_groups(build, rows) == [2, 5]


def test_a_banner_beside_another_selected_skill_is_that_skills_press():
    banner = [{"id": "WarBannerPlayer", "name": "War Banner"}, {"id": "WarBannerReservationPlayer", "name": "War Banner"}]
    group = {"skills": [{"name": "Boneshatter"}, *banner], "mainActiveSkill": 1}
    assert persist_press.placing_active(group) is None
    assert persist_press.placing_active({**group, "mainActiveSkill": 3}) == 2
    assert persist_press.placing_active(group, "War Banner") == 2  # (A67-526: asked for the Banner's own row)
    assert persist_press.placing_active(group, "Boneshatter") is None


# --- the other readers ask first -----------------------------------------------------------------------------------------

def test_a_kept_up_skill_its_own_model_presses_is_not_kept_up_again(monkeypatch):
    groups = [{"index": 1, "gems": [{"name": "Spark"}]}, {"index": 2, "gems": [{"name": "Unleash"}], "skills": []}]
    row = {"index": 2, "name": "Unleash", "speed": 0.3, "castRate": 1.2, "cooldown": 3.0}
    search = object.__new__(inner.Search)
    search.build = SimpleNamespace(
        call=lambda what, **kw: {"mainSocketGroup": 1, "groups": groups} if what == "groups" else {"rates": [dict(row)]},
        objective=SimpleNamespace(), ctx=SimpleNamespace(gems={}, any_gems={}, all_gems={}))
    search.gems = SimpleNamespace(buttons=lambda: ["Unleash"])
    monkeypatch.setattr(inner, "upkeep_charged_elsewhere", lambda: set())
    assert set(search.upkeep_candidates()) == {"Unleash"}
    press_charge.note(search.build, "Unleash", 0.25, "Unleash's cycle")
    assert search.upkeep_candidates() == {}


def test_a_shield_bash_comes_only_on_a_block():
    assume = object.__new__(assumptions.Assumptions)
    assume.build = SimpleNamespace(call=lambda what, **kw: {"input": {"enemyDistance": 20}} if what == "getConfig" else {"lines": []})
    assert assume.bash_cap("Raise Shield").uses == pytest.approx(1 / models.PARRY_EVERY)
    assume.build = SimpleNamespace(call=lambda what, **kw: {"input": {"enemyDistance": 60}} if what == "getConfig" else {"lines": []})
    assert assume.bash_cap("Raise Shield").uses == 0.0


# --- what a press costs, at the presses its time is charged at ------------------------------------------------------------

def _spend(monkeypatch, own=None, last=None, choices=None, granted=None, **row):
    rate = {"index": 2, "name": "Barrage", "speed": 0.32, "cooldown": 3.13, "castRate": 0.9, "manaCost": 40.0, **row}
    build = SimpleNamespace(main_group=lambda: {"index": 1, "gems": []},
                            groups=lambda: [{"index": 2, "enabled": True, "gems": [{"name": rate["name"]}]}],
                            call=lambda what, **kw: {"rates": [dict(rate)]})
    if last is not None:
        press_charge.note(build, rate["name"], last, "last pass")
        press_charge.reset(build)
    if own is not None:
        press_charge.note(build, rate["name"], own, "its cycle")
    monkeypatch.setattr(assumptions.conditions_mod, "skill_use_rate", lambda r, c: (
        (c or {}).get(r["name"]) or 0.32, "its cooldown", ""))
    return assumptions.side_mana_spend(build, choices, granted=granted)[0]


def test_a_press_costs_mana_at_the_presses_its_own_model_makes(monkeypatch):
    """(POE2T36712) Barrage beside Lightning Arrow, not required: 0.32 casts a second of Mana for the 0.085 its cycle makes."""
    assert _spend(monkeypatch) == pytest.approx(40 * 0.32)  # (no model of its own: its cooldown)
    assert _spend(monkeypatch, own=0.085) == pytest.approx(40 * 0.085)
    assert _spend(monkeypatch, own=0.0) == 0.0  # (its model decided not to press it: no Mana either)
    assert _spend(monkeypatch, last=0.085) == pytest.approx(40 * 0.085)  # (its model hasn't run yet this pass)
    assert _spend(monkeypatch, own=0.0, last=0.085) == 0.0
    assert _spend(monkeypatch, own=0.085, choices={"Barrage": 0.2}) == pytest.approx(40 * 0.2)  # (more, by choice)
    assert _spend(monkeypatch, own=0.085, granted={models.press_uses_key(2, "Barrage"): 0.1}) == pytest.approx(4.0)
    assert _spend(monkeypatch, own=0.085, name="Kelari's Brutality") == pytest.approx(40 * 0.32)  # (a djinn's Command shares it)


@pytest.mark.parametrize("ten, period", [(True, 9.1), (False, 8.0)])
def test_a_roar_comes_once_a_cast_and_cooldown_in_1_0(monkeypatch, ten, period):
    """(MECHR59) roar_model's roar at the rate press_model gives the same cry (warcry_cooldown_cycle, 1.0 line 854)."""
    monkeypatch.setattr(models.rules10, "on", lambda: ten)
    roar = _skill("Ferocious Roar", cooldown=8.0, castTime=1.1)
    row = {"cooldown": 8.0, "castRate": 1 / 1.1, "warcry": True}
    assert models.roar_period(roar) == pytest.approx(period) == pytest.approx(models.warcry_cooldown_cycle(row))


# --- Infusions for a gated main skill, made by presses outside Full DPS (A67-513's other half) ----------------------------

def _bomb_build(cast: float = 1.08):
    row = {"index": 2, "name": "Living Bomb", "speed": cast, "castRate": cast}
    return SimpleNamespace(call=lambda what, **kw: {"rates": [dict(row)]} if what == "useRates" else {})


def test_a_seed_takes_its_real_cast_time():
    """(POE2T36714) 1.28 seeds a second at the base 0.6 s cast, where the build casts it in 0.93 s: 1.08 at most."""
    skill = {"name": "Living Bomb", "group": 2, "castTime": 0.6}
    assert assumptions.press_seconds_of(_bomb_build(), skill) == pytest.approx(1 / 1.08)
    assert assumptions.press_seconds_of(_bomb_build(), {**skill, "triggered": True}) == 0.6  # (no press of yours)
    assert assumptions.press_seconds_of(_bomb_build(), {**skill, "group": None}) == 0.6


def _gate(monkeypatch, seconds: float, gated: float = 100.0):
    """Assumptions.infused_gate for Fireball (Explosion 100 DPS, Firebolts `gated`) with one seed a second at most, each
    `seconds` of the player's time; half that many already feed every cast."""
    assume = object.__new__(assumptions.Assumptions)
    assume.build, assume.mods = SimpleNamespace(call=lambda what, **kw: {"skills": []}, remnant_part={}), []
    assume.remnants_fed = False

    def presses(raw, main, names=None):
        if assume.remnant_hand is not None:
            assume.remnant_hand.add("Living Bomb")
        return [], [{"value": seconds * assumptions.source_fit(assume.build, "Living Bomb")}]

    assume.remnant_presses = presses
    gate = lambda: (min(1.0, 2 * assumptions.source_fit(assume.build, "Living Bomb")), "supply")
    monkeypatch.setattr(models, "unscale_own", lambda sets, previous, entry: {"Explosion": 100.0, "Firebolts": gated})
    main = _skill("Fireball", spell=True, statSet="Explosion")
    share, how = assume.infused_gate(main, [], gate, *gate())
    return assume, share, how


def test_infusions_for_a_gated_main_cost_the_presses_that_make_them(monkeypatch):
    assume, share, how = _gate(monkeypatch, 0.3)
    assert share == 1.0 and assume.build.remnant_part == {"Living Bomb": 0.5} and assume.remnants_fed  # (no more than needed)
    assert "15.0% of your time" in how
    assume, share, how = _gate(monkeypatch, 0.9, gated=20.0)  # (0.9 s a press for 20% more: not worth pressing)
    assert share == 0.0 and assume.build.remnant_part == {"Living Bomb": 0.0} and not assume.remnants_fed
    assert "not pressed" in how
