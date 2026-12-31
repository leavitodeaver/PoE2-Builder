"""(MISSING11) Gloomform's explosions while you Sprint: only the Minion deaths that go on without your button set it off (A67-622), the
side skills you press stop too (A67-623), and each explosion Extracts an Impale (A67-624)."""

import math
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, missing6, missing11, models, packs

QP = models.QUEENS_PROCESSION
ROW = {"name": QP, "TotalDPS": 200.0, "speed": 2.0, "cooldown": 0.3}  # 100 a hit, 1 / 0.3 hits a second


@pytest.fixture(autouse=True)
def rules(monkeypatch):
    monkeypatch.setattr(missing6.rules10, "on", lambda value=None: True)
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: False)


def _bar(ticks):
    """A Stun Threshold whose bar `ticks` self-hits don't fill, the next one does (level 20)."""
    from builder.search import live_stats, recovery

    more = 1 + live_stats.value("QueensProcessionReservationPlayer", "locust_dash_self_hit_stun_multiplier_+%_final", 100) / 100
    hit = sum(models.queens_procession_row_10(20)[:2]) / 2
    return {"StunThreshold": recovery.HEAVY_STUN_SCALE_PLAYER * hit * models.QP_PLAYER_PHYSICAL_STUN * more * (ticks + 0.5)}


def _swarm(blast=(24_000.0, ()), ticks=10, main=17_000.0, texts=(), **more):
    return models.queens_procession_model(90, _bar(ticks), main, list(texts), pob_row=ROW, blast=blast, **more)[0]


SKELETONS = models.Skill("Skeletal Warrior", group=2, summon={"limit": 6, "persistent": True, "duration": 0, "undead": True})
BOSS_KILLS = {models.MINION_BOSS_KILLS_STAT: {"Skeletal Warrior": (0.05, "boss")}}


# --- A67-622: which deaths go on ---------------------------------------------------------------------------------------------

def test_a_death_that_needs_your_button_does_not_go_on_while_you_sprint():
    offering = models.Skill("Pain Offering", group=3)
    pact = models.Skill("Bone Cage", group=1, support_stats={models.MINION_PACT_STAT: 100.0})
    for skills, main, stats in (([SKELETONS, offering], None, {}), ([SKELETONS, pact], pact, {"Speed": 2.0, "Life": 5000.0})):
        stats = {**stats, "_minion_life": 100.0}
        assert models.minion_died_rate(skills, main, stats)[0] > 0 or main is not None  # (the Offering uses them up)
        assert models.minion_died_alone(skills, main, stats) == ()
    # the boss's hits go on, at their own share of the deaths
    alone = models.minion_died_alone([SKELETONS, offering], None, BOSS_KILLS)
    whole = models.minion_died_rate([SKELETONS, offering], None, BOSS_KILLS)[0]
    assert len(alone) == 1 and 0 < alone[0][0] < whole and alone[0][1] == math.inf and "boss" in alone[0][2]
    assert alone[0][0] == pytest.approx(models.minion_deaths([SKELETONS], None, BOSS_KILLS)[0])


def test_a_triggered_summon_goes_on_only_where_its_gem_feeds_itself():
    ward = models.Skill("Wardbound Minions", group=4, triggered=True, minion={"duration": 5.0})
    rates = {"Wardbound Minions": 0.4}

    def alone(gem, stats=()):
        return models.minion_died_alone([ward, models.Skill(gem, group=4, energy=True), SKELETONS], None, dict(stats), (), rates)

    assert alone("Cast on Critical") == () and alone("Reaper's Invocation") == () and alone("Cast on Dodge") == ()
    for gem in models.FEEDS_ITSELF:
        assert alone(gem) == ((pytest.approx(0.4), math.inf, "Wardbound Minions's temporary minions"),)
    assert alone("Cast on Minion Death") == ()  # (nothing kills them)
    assert [round(p[0], 4) for p in alone("Cast on Minion Death", BOSS_KILLS.items())][-1] == 0.4  # (the boss alone does)


def test_witchtoads_go_on_while_their_curse_lasts():
    toads = ((1.2, 8.0, "Despair"), (0.5, math.inf, "Enfeeble"))
    parts = models.minion_died_alone([], None, {}, toads)
    assert models.deaths_in_bout(parts, 3.0)[0] == pytest.approx(1.7)
    assert models.deaths_in_bout(parts, 16.0)[0] == pytest.approx(0.6 + 0.5)
    rate, how = models.deaths_in_bout(parts, math.inf)
    assert rate == pytest.approx(0.5) and how == "Enfeeble's Witchtoads"
    assert models.deaths_in_bout((), 3.0) == (0, "")


@pytest.mark.parametrize("deaths", [0.5, 1.0, 1.5])
def test_the_auditors_cases_with_heartbound_loop(monkeypatch, deaths):
    """An explosion of 24,000 beside a main skill of 17,000, Minions that die by your own casts `deaths` times a second: those add nothing
    (+17% to +53% with Queen's Procession and x1.4 to x2.8 of the whole build without it, before)."""
    build = SimpleNamespace(sprint_blast=(24_000.0, 3.0), self_damage=300.0, minion_died=(deaths, "Sacrifice"), minion_died_alone=())
    assert missing6.sprint_blast(build) == (24_000.0, ())
    assert _swarm(missing6.sprint_blast(build))["added"] == pytest.approx(_swarm()["added"])
    before = _swarm((24_000.0, ((deaths, math.inf, "all of them"),)))["added"] / _swarm()["added"]
    assert before == pytest.approx(1 + deaths * 24_000 / (24_000 / 0.3 + 100 * 1.09 / 0.3 - 17_000), rel=1e-6)
    # without it, for a build that can't be stunned while Sprinting, at 0.5 landed boss hits a second
    from builder.search import boss_hits
    monkeypatch.setattr(boss_hits, "landing_hits", lambda stats: 0.5)
    monkeypatch.setattr(assumptions, "roll_stats", lambda b: {})
    build.call, build.stats, build.objective = (lambda what, **kw: {}), {"CombinedDPS": 17_000.0}, None
    added, rows = missing6.sprint_alone(build, ["Cannot be Heavy Stunned while Sprinting"])
    assert added == 0.0 and rows[0]["value"] == "0.0 DPS"
    build.minion_died_alone = ((deaths, math.inf, "the boss's hits on your Minions"),)
    added, rows = missing6.sprint_alone(build, ["Cannot be Heavy Stunned while Sprinting"])
    assert added == pytest.approx((0.5 + deaths) * 24_000 - 17_000) and "deaths that need a button stop" in rows[0]["basis"]
    build.self_damage = 0.0  # (no Heartbound Loop: a death is no Hit on you)
    assert missing6.sprint_blast(build) == (24_000.0, ()) and missing6.sprint_blast(SimpleNamespace()) == (0.0, ())


# --- A67-623: the side skills you press ----------------------------------------------------------------------------------------

def test_a_side_skill_you_press_stops_while_you_sprint():
    bout, cycle = 3.0, 9.0
    assert models.sprint_loss(((10_000.0, 0.0, "Fireball"),), bout, cycle)[0] == pytest.approx(10_000 / 3)
    assert models.sprint_loss(((10_000.0, 1.0, "Fireball"),), bout, cycle)[0] == pytest.approx(20_000 / 9)
    assert models.sprint_loss(((10_000.0, 8.0, "Curse"),), bout, cycle) == (0, "")  # (its effect outlasts the bout: cast just before it)
    assert models.sprint_loss(((10_000.0, 8.0, "Comet"),), math.inf, math.inf)[0] == 10_000
    plain, less = _swarm(), _swarm(sides=((10_000.0, 0.0, "Fireball"),))
    assert less["added"] == pytest.approx(plain["added"] - 10_000 / 3) and "Fireball: -3,333" in less["basis"]
    # A67-636: with a cooldown, a press that comes ready in the bout waits for its end and makes every later one late too
    assert models.sprint_loss(((10_000.0, 8.0, "Comet", 8.0),), bout, cycle)[0] == pytest.approx(10_000 / 9)
    assert models.sprint_loss(((10_000.0, 8.0, "Comet", 8.0),), math.inf, math.inf)[0] == 10_000
    for b, cooldown, left in ((3, 8, 8 / 9), (9, 8, 8 / 15), (9, 10, 10 / 15), (15, 8, 8 / 21), (3, 9, 1.0), (3, 4, 8 / 9), (3, 0.5, 6.5 / 9)):
        assert models.late_presses(cooldown, b, b + 6) == pytest.approx(left), (b, cooldown)
        t, uses, end = 0.0, 0, 2_000 * (b + 6)  # (the same, played out press by press)
        while t < end:
            t += b + 6 - t % (b + 6) if t % (b + 6) > 6 + 1e-9 else 0.0
            t, uses = t + cooldown, uses + 1
        assert uses * cooldown / end == pytest.approx(left, abs=2e-3), (b, cooldown)
    # held below its cooldown by something else (its flask's charges), it catches up
    assert models.sprint_loss(((10_000.0, 16.0, "Flask throw", 8.0),), bout, cycle) == (0, "")
    # a side skill worth more than the Sprint gains keeps you from sprinting at all
    assert _swarm(sides=((10 * plain["added"], 0.0, "Fireball"),))["bout"][1] is False


# --- U307 (OLD1): a press ends the Sprint ------------------------------------------------------------------------------------------

def test_a_press_the_build_counts_all_fight_takes_its_time_and_a_roll_off_the_sprint():
    plain = _swarm()
    share, swarm = 3.0 / 9.0, (24_000.0 + 100 * 1.09) / 0.3  # (ten hits of 0.3 s, then 6 s for the stacks and the bar)
    assert plain["added"] == pytest.approx(share * (swarm - 17_000))
    # one press of 0.6 s in 8 s: (0.6 + 0.75) / 8 of each bout; the bout's ten hits then take 3 / (1 - that) s
    taken = (0.6 + models.DODGE_ROLL_SECONDS) / 8
    row = _swarm(stops=(taken, "Lightning Warp 0.12 times a second"))
    bout = 3.0 / (1 - taken)
    assert row["added"] == pytest.approx(bout / (bout + 6) * ((1 - taken) * swarm - 17_000)) and 0 < row["added"] < plain["added"]
    assert row["at_boss"] == pytest.approx(3.0 / (bout + 6)) and row["sprint"] == pytest.approx(bout / (bout + 6))
    assert "Lightning Warp 0.12 times a second" in row["basis"] and "dodge roll" in row["play"]
    # presses that fill the whole time leave no Sprint, and the main skill keeps all it had
    none = _swarm(stops=(1.3, "Lightning Warp 0.77 times a second"))
    assert none["added"] == 0 and none["bout"][1] is False and none["at_boss"] == 0 and "no time is left to sprint" in none["basis"]


def test_a_bout_takes_off_the_main_skill_only_the_time_it_had():
    plain, half = _swarm(), _swarm(main_left=0.5)
    assert half["added"] - plain["added"] == pytest.approx(3.0 / 9.0 * 17_000 / 2) and "50% of your time" in half["basis"]


def _pressing(monkeypatch=None, **objective):
    spent = {"stops": [("Lightning Warp", 4, 0.125, 0.075, False), ("Tornado", 5, 0.1, 0.06, True), ("Comet", 6, 0.125, 0.1, False)],
             "deducted": {"Agony": 0.05}, "charged": {}}
    keys = {"press_choices": {"Lightning Warp": 0.125, "Mana Tempest": 0.2, "_marker": 1.0}, "press_busy": 0.1,
            "upkeep_rates": {"Despair": 0.1}, "upkeep_busy": 0.07, "glory_busy": 0.0, "press_scales": {models.MAIN_SHARE: 0.55}, **objective}
    return SimpleNamespace(player_time_shares=spent, objective=SimpleNamespace(**keys))


def test_which_presses_end_a_sprint(monkeypatch):
    taken, how, names = missing6.sprint_stops(_pressing())
    # chosen (Lightning Warp; Mana Tempest outside Full DPS), for an effect alone (Tornado), kept up (Despair), a model's own (Agony)
    rolls = (0.125 + 0.1 + 0.2 + 0.1) * models.DODGE_ROLL_SECONDS
    assert taken == pytest.approx(0.075 + 0.06 + 0.1 + 0.07 + 0.05 + rolls) and "Comet" not in how
    assert names == {"Lightning Warp", "Tornado", "Mana Tempest"}  # (Comet, a cooldown with damage of its own, waits for the pause)
    assert missing6.main_left(_pressing()) == 0.55 and missing6.main_left(SimpleNamespace()) == 1.0
    assert missing6.sprint_stops(SimpleNamespace()) == (0.0, "", frozenset())
    monkeypatch.setattr(models, "SPRINT_STOPS", False)
    assert missing6.sprint_stops(_pressing()) == (0.0, "", frozenset()) and missing6.main_left(_pressing()) == 1.0


def test_the_ledger_tells_the_sprint_what_it_granted():
    rates = [{"index": 1, "name": "Twister", "speed": 2.0, "totalDPS": 1000.0},
             {"index": 2, "name": "Lightning Warp", "speed": 1.6, "totalDPS": 100.0, "castTime": 0.62}]
    asks = models.TimeAsks()
    _, notes = models.press_model(rates, 1, {2}, choices={"Lightning Warp": 0.5}, asks=asks)
    ((name, index, uses, time, effect),) = next(n["shares"]["stops"] for n in notes if n.get("shares"))
    assert (name, index, effect) == ("Lightning Warp", 2, False) and uses == pytest.approx(0.5) and time == pytest.approx(0.5 / 1.6)


def test_the_pressed_sides_are_the_press_models_entries():
    objective = SimpleNamespace(full=True, main_entry="Twister", entry_scales={"Comet": 0.5}, press_scales={
        "Twister": 0.8, "Comet": 0.4, "Best Ignite DPS from Comet": 0.9, "Best Ignite DPS from Twister": 0.7})
    build = SimpleNamespace(objective=objective, linger_presses={"Comet": 0.25}, stats={"SkillDPS": [
        {"name": "Twister", "dps": 1000.0, "count": 1}, {"name": "Comet", "dps": 500.0, "count": 2},
        {"name": "Best Ignite DPS", "source": "Comet", "dps": 100.0, "count": 1},
        {"name": "Best Ignite DPS", "source": "Twister", "dps": 100.0, "count": 1},
        {"name": "Skeletal Warrior", "dps": 900.0, "count": 6}]})  # (your Minions fight on)
    assert missing6.pressed_sides(build) == ((pytest.approx(200.0), 4.0, "Comet", 0.0), (pytest.approx(90.0), 4.0, "Best Ignite DPS", 0.0))
    _, notes = models.press_model([{"index": 1, "name": "Twister", "speed": 2.0, "totalDPS": 1000.0},
                                   {"index": 2, "name": "Comet", "speed": 1.0, "cooldown": 8.0, "totalDPS": 500.0, "castTime": 1.0}], 1, {2})
    build.press_waits = {n["label"].split(": pressed")[0]: n["waits"] for n in notes if "waits" in n}
    assert build.press_waits == {"Comet": (8.0, 8.0)} and missing6.pressed_sides(build)[0][1:] == (8.0, "Comet", 8.0)
    objective.full = False
    assert missing6.pressed_sides(build) == () and missing6.pressed_sides(SimpleNamespace()) == ()


# --- A67-624: the explosion Extracts -------------------------------------------------------------------------------------------

def test_the_explosion_extracts_one_of_the_swarms_impales(monkeypatch):
    main_row = {"TotalDPS": 100.0, "AverageHit": 200.0, "HitChance": 100.0, "LedgerImpaleExtract": 1.0, "LedgerImpaleCount": 1.0,
                "LedgerImpaleEffect": 1.0}  # half a hit a second, Extracting one Impale each
    swarm = {"name": QP, "TotalDPS": 100.0, "AverageHit": 50.0, "speed": 2.0, "HitChance": 100.0, "PhysicalHitAverage": 100.0,
             "LedgerImpaleChance": 100.0, "LedgerImpaleChanceCrit": 100.0, "LedgerImpaleCount": 2.0, "LedgerImpaleEffect": 3.0}
    shade = {"name": models.SHADOW_ILLUSION, "TotalDPS": 100.0, "AverageHit": 100.0, "speed": 1.0, "HitChance": 100.0,
             "LedgerImpaleExtract": 1.0}
    groups = [{"index": i, "enabled": True, "skills": [{"name": n}], "gems": []}
              for i, n in ((1, "Whirling Slash"), (4, QP), (5, models.SHADOW_ILLUSION))]

    def call(what, **kw):
        if what == "useRates":
            return {"rates": [dict(r, index=i) for i, r in ((4, swarm), (5, shade)) if i in kw["indices"]]}
        return dict(main_row) if what == "stats" else {"groups": groups, "disabled": []}
    monkeypatch.setattr(models, "press_choices", lambda build: None)
    for name, answer in (("minion_impale_sources", []), ("crystal_impale_sources", []), ("pob_disabled", set()),
                         ("impale_poisoned_share", (0.0, ""))):
        monkeypatch.setattr(assumptions, name, lambda *a, _answer=answer, **k: _answer)
    monkeypatch.setattr(conditions, "skill_use_rate", lambda rate, choices, *a, **k: (0.0, "rolls only"))

    def worth(**more):
        build = SimpleNamespace(call=call, groups=lambda: groups, main_group=lambda: groups[0], stats={"TotalDPS": 100.0},
                                ctx=SimpleNamespace(level=90), objective=None, queens_procession_bout=(1.0, True, True), **more)
        return assumptions.impale(build, models.Skill("Whirling Slash", 1), [])[1]
    assert worth() == pytest.approx(0.5 * 90)  # (two Impales of 90 a second, your half a hit takes a quarter of them)
    assert worth(sprint_blast=(5000.0, 3.0)) == pytest.approx(1.5 * 90)  # (and one more at each of the swarm's hits on you)
    shade["LedgerImpaleChance"] = shade["LedgerImpaleChanceCrit"] = 100.0  # (a hit that can Impale Extracts none)
    shade["LedgerImpaleCount"] = 0.0
    assert worth(sprint_blast=(5000.0, 3.0)) == pytest.approx(0.5 * 90)


# --- A67-632 to 634: what the swarm's hits do to you -----------------------------------------------------------------------------
FLAT = "ModSum:BASE:PhysicalDamageTakenWhenHit"


def test_flat_physical_damage_taken_comes_off_the_swarms_hit_after_armour():
    low, high = models.queens_procession_row_10(20)[:2]
    mean = (low + high) / 2
    assert models.self_hit_taken(low, high, {}) == mean
    armoured = {"Armour": 10 * mean}
    assert models.self_hit_taken(low, high, armoured) == pytest.approx(mean / 2)
    # each roll on its own: a flat 5 off all of them, or more than the low rolls hold
    assert models.self_hit_taken(low, high, {**armoured, FLAT: -5.0}) == pytest.approx(mean / 2 - 5, rel=0.02)
    some = models.self_hit_taken(low, high, {FLAT: -mean})
    assert some == pytest.approx((high - mean) / 4, rel=0.1)  # (half the rolls leave nothing, the others (high - mean) / 2)
    assert models.self_hit_taken(low, high, {**armoured, FLAT: -61.0, "ModSum:BASE:DamageTaken": -20.0}) == 0.0
    # half the hit gone: twice the hits in a bout; a flat line that adds damage shortens it
    ticks = {f: models.queens_procession_model(90, {**_bar(10), FLAT: f}, 0.0, pob_row=ROW)[0]["swarm"]["ticks"]
             for f in (0.0, -mean / 2, mean)}
    assert ticks == {0.0: 10, -mean / 2: pytest.approx(21, abs=1), mean: 5}


def test_the_swarms_hit_on_you_is_of_its_real_level():
    def hurt(texts=(), **row):
        return models.queens_procession_model(90, _bar(10), 0.0, list(texts), pob_row={**ROW, **row})[0]["swarm"]["hurt"]

    def at(level):
        return sum(models.queens_procession_row_10(level)[:2]) / 2
    assert hurt() == at(20) and hurt(gemLevel=23) == at(23) and hurt(gemLevel=99) == at(40)
    line = ["+3 to Level of all Skills"]
    assert hurt(line) == at(23) and hurt(line, gemLevel=23) == at(23)  # (PoB's level has the line in it)


def test_the_build_hands_its_flat_damage_taken_and_its_level_over():
    groups = [{"index": 4, "enabled": True, "fullDPS": False, "skills": [{"name": QP}], "gems": []}]
    asked = []

    def call(what, **more):
        if what == "useRates":
            return {"rates": [dict(ROW)]}
        asked.extend(more.get("fields") or ())
        return {**_bar(10), FLAT: -1000.0, "SkillDPS": []} if what == "stats" else {"lines": []}
    build = SimpleNamespace(call=call, groups=lambda: groups, stats={"CombinedDPS": 1000.0, "TotalDPS": 1000.0}, objective=None,
                            ctx=SimpleNamespace(level=90, request=SimpleNamespace(boss=None)), sprint_blast=(5000.0, 3.0))
    me = SimpleNamespace(build=build, grant_mods=[], cut_entries=lambda cuts: None)
    assumptions.Assumptions.queens_procession_built(me, [{"group": 4, "name": QP, "gemLevel": 25}], [])
    assert set(models.SELF_HIT_FLAT) <= set(asked) and build.queens_swarm["ticks"] == math.inf and build.queens_swarm["hurt"] == 0.0
    # POBAFIX4's own part of an "Attack Hits" line (a boss's mix) is no flat damage of yours
    line = "-1000 Physical Damage taken from Attack Hits"
    from builder.search import bosses, pobafix4
    delta = pobafix4.attack_flat_lines([line], bosses.of({"_boss": None}).name)[0][0]["value"]
    build.call = lambda what, **more: ({"rates": [dict(ROW)]} if what == "useRates" else {**_bar(10), FLAT: delta, "SkillDPS": []})
    assumptions.Assumptions.queens_procession_built(me, [{"group": 4, "name": QP}], [line])
    assert build.queens_swarm["ticks"] == 10


# --- U181: the search ranks the swarm's and the explosions' supports by the damage they add ------------------------------------------

class _Own:
    """A Gems with what own_rises / own_trials / light_role / role_ranked read: PoB's Full DPS counts the group only while it is ticked."""

    TEXT = {"Rage I": "Supports Attacks.", "Vitality I": "Supports Persistent Buff Skills.", "Heavy Swing": "Supports Melee Attacks.",
            "Rapid Attacks II": "Supports Attacks, causing them to Attack faster.", "Concussive Runes": "Supports Attacks.", "Cooldown Recovery II": "Supports Skills with Cooldowns, increasing the rate at which those Cooldowns Recover."}
    MORE = {"Rage I": 1.1, "Heavy Swing": 1.5, "Rapid Attacks II": 1.2}

    def __init__(self, held=()):
        from builder.search import gems

        self.held, self.ticked, self.asked, self.real = list(held), False, [], []
        self.ctx = SimpleNamespace(gems={n: {"name": n, "description": d} for n, d in self.TEXT.items()}, all_gems={
            "Queen's Procession": {"skillTypes": ["Buff", "Persistent"]}, "Shadow Illusion": {"skillTypes": ["Buff"]}})
        self.build = SimpleNamespace(call=self._call, score=1.0, queens_swarm={"hit": 1.0}, model_gem=None, groups=lambda: [self.group()],
                                     objective=SimpleNamespace(full=True), snapshot=lambda: 1.0, restore=lambda s: None,
                                     gem_deltas=lambda cases: [(1.0, {}) for _ in cases])
        for name in ("own_followed", "own_rises", "own_trials", "cooldown_recovery", "light_role", "role_ranked", "_role_gems", "weakest_slot"):
            setattr(self, name, getattr(gems.Gems, name).__get__(self))
        self.with_move = gems.Gems.with_move

    def group(self, name="Queen's Procession", full=False):
        return {"index": 7, "enabled": True, "fullDPS": full, "gems": [{"name": name, "support": False}] + [
            {"name": n, "support": True} for n in self.held]}

    def _call(self, what, **kw):
        if what == "setGroup":
            self.ticked = kw["fullDPS"]
            return {}
        assert what == "gemDeltas" and kw["fullDPS"]
        self.asked.append(len(kw["cases"]))
        out = []
        for case in kw["cases"]:
            names = list(self.held)
            if case.get("remove"):
                names.pop(case["slot"] - 2)
            else:
                names[case["slot"] - 2:case["slot"] - 1] = [case["gem"]]
            own = 1000.0 * math.prod(self.MORE.get(n, 1.0) for n in names)
            out.append({"SkillDPS": [{"name": "Twister", "dps": 500.0, "count": 1}] + ([{"name": "Queen's Procession", "dps": own, "count": 1}] + [
                {"name": n, "dps": 9e9, "count": 1} for n in names if n == "Concussive Runes"] if self.ticked else [])})
        return {"results": out}

    def _reservation_adders(self, group, options):
        return set()

    def gem_cost(self, name):
        return 0.0

    def support_late(self, kind=""):
        return False

    def commit(self, index, names, group):
        self.real.append(names[-1])
        self.build.score = 1.0 + 0.1 * self.MORE.get(names[-1], 1.0)

    def take_back(self, index, names, group, before, snap):
        self.build.score = before


def test_the_swarms_supports_are_ranked_by_the_damage_they_add():
    from builder.search import roles

    options = ["Vitality I", "Rage I", "Cooldown Recovery II", "Heavy Swing", "Concussive Runes"]
    g = _Own()
    cases = [{"group": 7, "slot": 2, "gem": n} for n in options]
    # (what a support explodes on its own is no part of the swarm's damage)
    assert g.own_rises(g.group(), cases) == pytest.approx([0.0, 0.1, 1 / 3, 0.5, 0.0]) and g.ticked is False
    assert g.own_rises(g.group(), [*cases, {"group": 7, "slot": 2, "gem": "Rapid Attacks II"}])[-1] == 0.0  # (not at your attacks' pace)
    assert g.light_role(g.group()) == roles.OWN
    assert g.role_ranked(g.group(), roles.OWN, 2, options) == [
        "Heavy Swing", "Cooldown Recovery II", "Rage I", "Vitality I", "Concussive Runes"]
    # a round's real trials: the three that add most; their real scores decide
    moves = [(2, n) for n in options]
    found = g.own_trials(7, ["Queen's Procession"], g.group(), cases, moves)
    assert g.real == ["Heavy Swing", "Cooldown Recovery II", "Rage I"] and max(found)[1] == (2, "Heavy Swing") and g.build.score == 1.0
    assert [m for _, m in g.own_trials(7, ["Queen's Procession"], g.group(), cases, moves, {(2, "Heavy Swing")})][0] == (2, "Cooldown Recovery II")
    # the slot to replace: the support it misses least, a quicker cooldown counted
    held = _Own(["Heavy Swing", "Vitality I", "Cooldown Recovery II"])
    assert held.weakest_slot(7, [2, 3, 4]) == 3 and held.weakest_slot(7, [2, 4]) == 4
    # a group PoB already counts stays counted
    ticked = _Own()
    ticked.ticked = True
    assert ticked.own_rises(ticked.group(full=True), cases)[3] == pytest.approx(0.5) and ticked.ticked is True


def test_other_groups_keep_their_ranking():
    from builder.search import roles

    g = _Own()
    assert missing6.own_damage(g.build, g.group("Shadow Illusion")) is None and g.light_role(g.group("Shadow Illusion")) == roles.BUFF
    assert g.own_rises(g.group("Shadow Illusion"), [{"group": 7, "slot": 2, "gem": "Rage I"}]) is None and g.asked == []
    g.build.sprint_blast = (24_000.0, 3.0)  # (Gloomform's explosion at each hit while you sprint: the swarm's rate, not its own cooldown)
    blast = {"skills": [{"name": "Shadow Illusion", "id": "ShadowIllusionPlayer"}, {"name": "", "id": models.ILLUSIONS["Shadow Illusion"][1]}]}
    assert missing6.own_damage(g.build, {**g.group("Shadow Illusion"), **blast}) == {"skills": {""}, "cooldown": False}
    g.build.shade_parts = ([{}], 0.7, False, 1.0)  # (the Shades you leave wait for theirs)
    assert missing6.own_damage(g.build, g.group("Shadow Illusion")) == {"skills": {"Shadow Illusion"}, "cooldown": False}
    g.build.queens_swarm = None
    assert missing6.own_damage(g.build, g.group("Shadow Illusion")) == {"skills": {"Shadow Illusion"}, "cooldown": True}
    assert missing6.own_damage(g.build, g.group()) is None


# --- U167: no skill the held weapons can't use -------------------------------------------------------------------------------

WEAPONS = {"Pounce": ["Talisman"], "Hand of Chayula": ["Staff"], "Freezing Mark": [], "Void Illusion": ["None", "Spear"]}


def _gems(misfits, usable=True):
    """A Gems on a stand-in build whose bridge says which skills no held weapon can use; counts the calls."""
    from builder.search.gems import Gems

    calls = []

    def call(method, **kwargs):
        calls.append(method)
        assert method == "weaponMisfits"
        return {"names": list(misfits)}

    gems = Gems.__new__(Gems)
    gems.build = SimpleNamespace(call=call)
    gems.usage = SimpleNamespace(usable=lambda name, stats: usable)
    gems.ctx = SimpleNamespace(gems={n: {"name": n, "support": False, "skillTypes": [], "weaponTypes": w} for n, w in WEAPONS.items()},
                               gem_price=lambda name: (0.0, None), allowed_gem=lambda name: True)
    gems.worn_bans = lambda: set()
    return gems, calls


def test_a_round_offers_no_skill_the_held_weapons_cannot_use():
    gems, calls = _gems({"Pounce", "Hand of Chayula"})
    usage = {}
    assert [n for n in WEAPONS if gems._offered(n, 10.0, usage)] == ["Freezing Mark", "Void Illusion"]
    assert calls == ["weaponMisfits"]  # (asked once a round, and never for a gem with no weapon list)
    gems, calls = _gems({"Pounce"})
    assert gems._offered("Hand of Chayula", 10.0, {}) and not gems._offered("Pounce", 10.0, {})


def test_a_companion_uses_its_skill_whatever_you_hold():
    gems, calls = _gems({"Pounce"})
    assert gems._offered("Pounce", 10.0, {}, held=False) and calls == []


def test_a_mark_in_a_switched_off_meta_is_never_applied():
    mark = models.Skill("Freezing Mark", group=2, cast_time=0.5, cooldown=0.5)
    for meta in ("Pounce", "Hand of Chayula"):
        off = models.Skill(meta, group=2)
        assert models.mark_use(mark, [mark], [off]).period == math.inf
        assert models.mark_use(mark, [mark], [models.Skill(meta, group=3)]).period < math.inf  # (another group's)
    # a Mark cast by you isn't touched by some other switched-off skill beside it
    assert models.mark_use(mark, [mark], [models.Skill("Ice Strike", group=2)]).period < math.inf


@pytest.fixture(scope="module")
def real_search():
    """An Ice Nova Stormweaver on real PoB."""
    import faulthandler

    from builder.data import GameData
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    faulthandler.disable()
    payload = make_payload(BuildRequest(main_skill="Ice Nova", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Ice Nova"])[0][0]
    search = Search(PobEngine(), None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def test_a_coin_swap_still_reaches_pob_after_a_saved_state_is_loaded(real_search):
    """U172: PoB moves the custom text into a block when it loads a build and then reads the block alone."""
    build = real_search.build
    coin = lambda *lines: [{"mod": {"id": lines[0]}, "lines": list(lines), "name": "Test"}]

    def seen():
        got = build.call("stats", fields=["Dex", "Str"])
        return got["Dex"], got["Str"]

    def load(change=lambda xml: xml):
        build.call("loadXml", xml=change(build.call("exportXml")["xml"]))
    dex, strength = seen()
    build.set_coins(coin("+300 to Strength", "+20 to Dexterity"))
    load()
    assert seen() == (dex + 20, strength + 300)
    build.set_coins(coin("+100 to Dexterity"))
    assert seen() == (dex + 100, strength)  # (the old coin before)
    build.set_coins([])
    assert seen() == (dex, strength)
    # a pasted build's own line isn't ours to take away
    build.call("setConfig", vars={"customMods": "+40 to Strength"}, fields=[])
    load(lambda xml: xml.replace("+40 to Strength", "+41 to Strength"))
    build.set_coins(coin("+100 to Dexterity"))
    build.set_coins([])
    assert seen() == (dex, strength + 41)
    load(lambda xml: xml.replace("+41 to Strength", ""))
    assert seen() == (dex, strength)


def test_a_wand_is_no_empty_hand_on_real_pob(real_search):
    """The game's Unarmed: "no equipped Martial or Caster Weapon"; poe2db Void Illusion "Requires: Any Martial Weapon, Unarmed"."""
    build = real_search.build
    for slot in ("Weapon 1", "Weapon 2", "Weapon 1 Swap", "Weapon 2 Swap", "Gloves"):
        build.call("equip", slot=slot, raw=None, fields=[])
    lines = "Adds 113 to 338 Lightning Damage to Spells while Unarmed\n13% increased Area of Effect while Unarmed"

    def look(one, swap=None):
        """(what the Unarmed lines change, do the empty-hand skills fit, is Void Illusion used from the other set)."""
        build.call("equip", slot="Weapon 1", raw=one, fields=[])
        build.call("equip", slot="Weapon 1 Swap", raw=swap, fields=[])
        got = []
        for text in ("", lines):
            build.call("setConfig", vars={"customMods": text}, fields=[])
            got.append(build.call("stats", fields=["TotalDPS", "AreaOfEffectMod"]))
        index = build.set_group(gems=[{"name": "Void Illusion", "level": 5, "quality": 0}], label="probe")["index"]
        row = next(s for s in build.call("activeSkills")["skills"] if s["name"] == "Void Illusion" and s["group"] == index)
        build.remove_group(index)
        misfits = build.call("weaponMisfits")["names"]
        return got[0] != got[1], "Void Illusion" not in misfits, (bool(row.get("swapSet")), bool(row.get("wrongWeapon"))), misfits

    counted, fits, used, misfits = look(None)
    assert counted and fits and used == (False, False) and {"Pounce", "Hand of Chayula", "Ice Strike"} <= set(misfits)
    for base in ("Withered Wand", "Ashen Staff", "Stoic Sceptre"):
        held = f"Rarity: RARE\nTest Weapon\n{base}\nImplicits: 0\n"
        assert look(held)[:3] == (False, True, (True, False)), base  # (the empty other set uses it: the game swaps to it)
    assert look(held, held)[:3] == (False, False, (False, True))
    # Hollow Palm Technique's empty hands stand for a Quarterstaff
    build.call("equip", slot="Weapon 1", raw=None, fields=[])
    build.call("setConfig", vars={"customMods": "Hollow Palm Technique"}, fields=[])
    now = set(build.call("weaponMisfits")["names"])
    assert "Ice Strike" not in now and "Hand of Chayula" not in now and "Pounce" in now


# --- U168: a Freezing / Voltaic Mark cast for the Freeze; the Marked boss Freezes once Primed --------------------------------

ICE = models.Skill("Ice Nova", group=1, spell=True, cast_time=0.8)
COLD_MARK = models.Skill("Freezing Mark", group=2, cast_time=0.5, cooldown=0.5)
VOLT_MARK = models.Skill("Voltaic Mark", group=2, cast_time=0.5, cooldown=0.5)
HITS = {"Speed": 1.0, "HitChance": 100, "CritChance": 50}


def _between(stats, ailment="Freeze"):
    return 1 / models.buildup_rate(stats, ailment)


def _marked(mark, stats, lines=(), skills=()):
    mods, notes = models.mark_model([ICE, mark, *skills], stats, ICE, [{"text": t} for t in lines])
    time = -sum(m["scale"] for m in mods if m.get("line") == "1% more Attack and Cast Speed") / 100
    debuff = 1 + sum(m["scale"] for m in mods if m.get("line") == "1% more Effect of your Curses") / 100
    return time, debuff, notes[0]


@pytest.mark.parametrize("mark, ailment", [(COLD_MARK, "Freeze"), (VOLT_MARK, "Electrocute")])
def test_a_mark_is_cast_once_a_freeze_not_each_time_it_runs_out(mark, ailment):
    stats = {**HITS, f"{ailment}BuildupAvg": 25.0}
    between = _between(stats, ailment)
    assert between > 20
    time, debuff, note = _marked(mark, stats)
    assert time == pytest.approx(0.5 / between, abs=1e-4)  # (0.5 / 8 = 6.25% before)
    assert debuff == pytest.approx(8 / between, abs=1e-3)  # (its own buildup only while the boss carries it)
    assert note["value"] == pytest.approx(10 / between, abs=0.006)  # (the buff is as long as before)
    assert note[models.MARK_PRESSES_KEY][mark.name] == pytest.approx(1 / between)
    assert f"{ailment} bar" in note["play"] and "6.2%" in note["play"] and "at each" in note["basis"]


def test_a_mark_stays_on_where_that_is_worth_more():
    stats = {**HITS, "FreezeBuildupAvg": 25.0}
    for lines in (("Enemies you Mark take 10% increased Damage",), ("45% increased Critical Hit Chance against Marked Enemies",)):
        time, debuff, note = _marked(COLD_MARK, stats, lines)
        assert time == pytest.approx(0.5 / 8) and debuff == 1 and "play" not in note
    # and where the boss is Frozen as often as the Mark runs out nothing changes
    often = {**HITS, "FreezeBuildupAvg": 4000.0}
    assert _between(often) < 8 * 2
    assert models.mark_timed(7.9, 8.0, 0.5) is False and models.mark_timed(100.0, 8.0, 0.5) is True
    assert models.mark_timed(100.0, 8.0, 0.05) is True and models.mark_timed(9.0, 8.0, 0.05) is False


def test_a_mark_stays_on_for_what_needs_the_boss_marked_and_has_no_number():
    stats = {**HITS, "FreezeBuildupAvg": 25.0}
    for text in ("Enemies near Enemies you Mark are Blinded", "Culling Strike against Enemies you Mark",
                 "Enemies you Mark have 10% reduced Accuracy Rating"):
        assert _marked(COLD_MARK, stats, (text,))[0] == pytest.approx(0.5 / 8), text
    assert _marked(COLD_MARK, stats, ("10% increased Attack Speed",))[0] < 0.5 / 20
    # a support beside the Mark that works on the Marked boss is one more such line
    group = lambda *names, **more: {"gems": [{"name": n} for n in names], **more}
    texts = lambda *groups: [x["text"] for x in models.mark_lines([], list(groups))]
    assert len(texts(group("Freezing Mark", "Mark of Siphoning II"))) == 1 and models.MARKED_ANY.search(
        texts(group("Freezing Mark", "Mark for Death I"))[0])
    assert texts(group("Freezing Mark"), group("Ice Nova", "Mark for Death I")) == []
    assert texts(group("Freezing Mark", "Mark for Death I", enabled=False)) == []


def test_the_readers_of_the_marked_share_read_the_play_that_is_counted():
    stats = {**HITS, "FreezeBuildupAvg": 25.0}
    between = _between(stats)

    def share(*texts):
        lines = models.mark_lines([{"text": t} for t in texts], [], probe=True)
        _, notes = models.mark_model([ICE, COLD_MARK], stats, ICE, lines)
        note = next((n for n in notes if n["label"].startswith("Lines while the boss is Marked")), None)
        return note["value"] if note else 1.0
    assert share() == pytest.approx(8 / between, abs=0.006)  # (cast once a Freeze)
    assert share("Enemies near Enemies you Mark are Blinded") == 1.0  # (kept up)
    assert models.mark_timed(13.0, 8.0, 0.5, [models.MARKED_PROBE]) == models.mark_timed(13.0, 8.0, 0.5, [])


def test_every_hit_can_freeze_a_primed_boss_that_carries_freezing_mark():
    stats = {"Speed": 2.0, "HitChance": 100}
    assert models.freezing_mark_hits([ICE, COLD_MARK], [], stats)[0] == pytest.approx(2.0)
    assert models.freezing_mark_hits([ICE, VOLT_MARK, COLD_MARK], [], stats) == (0.0, "")  # (the boss carries the first Mark)
    assert models.freezing_mark_hits([ICE], [], stats) == (0.0, "")
    off = models.Skill("Hand of Chayula", group=2)
    assert models.freezing_mark_hits([ICE, COLD_MARK], [off], stats) == (0.0, "")
    slow = models.Skill("Freezing Mark", group=2, cast_time=0.5, cooldown=0.5, triggered=True)
    assert models.freezing_mark_hits([ICE, slow], [], stats, {"Freezing Mark": 1 / 16})[0] == pytest.approx(1.0)  # (8 of 16 s)


def test_the_boss_freezes_sooner_with_freezing_mark_and_not_on_a_map(monkeypatch):
    raw = {"activeSkills": {"skills": [{"name": "Ice Nova", "group": 1, "castTime": 0.8},
                                       {"name": "Freezing Mark", "group": 2, "castTime": 0.5, "cooldown": 0.5}]},
           "groups": {"groups": []}}
    me = conditions.Conditions.__new__(conditions.Conditions)
    me.build, me.main_skill = SimpleNamespace(call=lambda name, **kw: raw[name]), "Ice Nova"
    me._chosen_use = lambda name: 0.0
    stats = {**HITS, "FreezeBuildupAvg": 25.0}
    got = me._primed_freeze(stats)
    assert got[0] == got[2] == pytest.approx(1.0) and "Freezing Mark" in got[1]
    slow, fast = _between(stats), _between({**stats, "_primed_freeze": got})
    assert 0.65 * slow < fast < 0.85 * slow
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: True)
    assert me._primed_freeze(stats) is None


# --- U139: Soul Collector's Killstreak milestones on a map ----------------------------------------------------------------------

def _collector(monkeypatch, have=("Soul Collector",), mapping=True, patched=True, metres=2.0, **seen):
    from builder.preview import assassin
    from builder.search import assumptions, bosses, live_stats, packs

    clear = {bosses.KILLS_STAT: 4.0, "_map_size": 10.0, "_map_targets": 4.0, "_map_fight": 2.0, "_map_travel": 1.0, **seen}
    monkeypatch.setattr(assassin, "allocated", lambda build: frozenset(have))
    monkeypatch.setattr(packs, "is_mapping_build", lambda build: mapping)
    monkeypatch.setattr(packs, "kill_stats", lambda build, *a, **k: clear)
    monkeypatch.setattr(live_stats, "since_1_0_1", lambda: patched)
    monkeypatch.setattr(packs, "area_power", lambda stats=None: 1000.0)  # (a round area; the real one: test_a_maps_monster_power)
    monkeypatch.setattr(assumptions, "fissure_distance", lambda build: metres)
    return SimpleNamespace(call=lambda name, **_: {"PresenceRadius": 40.0} if name == "stats" else {}, ctx=None, stats={}, boss_stats={})


def _by_name(mods):
    return {m.get("name") or m["line"]: m.get("value", m.get("scale")) for m in mods}


def test_each_killstreak_milestone_counts_for_what_is_killed_after_it(monkeypatch):
    build = _collector(monkeypatch)
    main = SimpleNamespace(name="Ice Strike")
    mods, (note,) = missing11.killstreak_on_maps(build, main, {"Speed": 2.0, "HitChance": 100, "CritChance": 50})
    got = _by_name(mods)
    assert got["Evasion"] == got["EnergyShield"] == pytest.approx(15 * 0.975)
    assert got["LifeRecovery"] == pytest.approx(5 * 4.0 * 0.9)
    assert got["Damage"] == pytest.approx(30 * 0.85)
    assert got["AilmentMagnitude"] == pytest.approx(10 * 0.8)
    assert got["1% increased Skill Speed"] == pytest.approx(8 * 0.75)
    assert got["MovementSpeed"] == pytest.approx(10 * 0.55)
    assert got["CritChance"] == pytest.approx(5 * sum(math.exp(-k) for k in range(1, 9)) * 0.4, abs=1e-3)  # (one crit a second)
    assert note["confidence"] == "LOW" and "1,000 Power" in note["basis"] and "8 s without a kill" in note["play"]
    # a kill Intimidates the pack members beside the slain: 6 of 10, for the 65% of the area after 350
    assert missing11.streak_intimidate(build)[0] == pytest.approx(0.65 * 0.6)
    assert missing11.streak_threshold(build) == ["10% increased Opening Blow Threshold"]  # (50% for the last fifth)


def test_a_maps_monster_power_is_its_monsters_by_rarity():
    plain = {packs.JUICE_KEY: "plain"}
    assert packs.AREA_MONSTERS == pytest.approx(555.2)  # (347 counted in Augury, the median map 40 to its 25)
    # five Normal of 1 Power, two Magic of 2 and one Rare of 5 in eight monsters: 14 / 8 each
    assert packs.area_power(plain) == pytest.approx(555.2 * 14 / 8)
    # three tablets and a tier-15 Waystone: bigger packs, and more Magic and Rare ones on the same ground
    _, (size, magic, rare, *_) = packs.juice(None)
    assert packs.area_power() == packs.area_power({}) == pytest.approx(555.2 * size * (5 * 1 + 2 * magic * 2 + 1 * rare * 5) / 8)
    assert 1600 < packs.area_power() < 1700


def test_a_build_that_never_crits_holds_all_of_the_rising_crit_chance(monkeypatch):
    mods, _ = missing11.killstreak_on_maps(_collector(monkeypatch), SimpleNamespace(name="x"), {"Speed": 2.0, "HitChance": 100})
    assert _by_name(mods)["CritChance"] == pytest.approx(40 * 0.4)


def test_the_killstreak_needs_a_map_the_node_and_your_presence(monkeypatch):
    main = SimpleNamespace(name="x")
    for more in ({"mapping": False}, {"have": ("Marked for Death",)}):
        build = _collector(monkeypatch, **more)
        assert missing11.killstreak_on_maps(build, main, {}) is None
        assert missing11.streak_intimidate(build) is None and missing11.streak_threshold(build) == []
    far = _collector(monkeypatch, metres=6.0)
    mods, (note,) = missing11.killstreak_on_maps(far, main, {})
    assert "AilmentMagnitude" not in _by_name(mods) and "no Haunted" in note["basis"] and missing11.streak_intimidate(far) is None
    shades = _collector(monkeypatch)
    shades.haunted_shades = 0.5  # (one Haunted on an enemy: the Shades hold half of it already)
    assert _by_name(missing11.killstreak_on_maps(shades, main, {})[0])["AilmentMagnitude"] == pytest.approx(10 * 0.8 * 0.5)
    idle = _collector(monkeypatch, _map_size=0.0)
    mods, (note,) = missing11.killstreak_on_maps(idle, main, {})
    assert mods == [] and note["value"] == 0


def test_a_slow_clear_loses_the_streak_between_packs():
    marks = [25.0, 60.0, 100.0, 150.0, 200.0]
    assert missing11.reached(marks, 20.0, 8.0) == {m: m for m in marks}
    assert missing11.reached(marks, 20.0, 8.1) == {}  # (a pack of 20 Power never brings 25)
    # a pack of 40: 25 in the first (15 of it are lost), 60 in the second, 100 in the third, and 150 is out of reach
    assert missing11.reached(marks, 40.0, 9.0) == {25.0: 25.0, 60.0: 75.0, 100.0: 120.0}


def test_the_milestones_before_patch_1_0_1(monkeypatch):
    mods, _ = missing11.killstreak_on_maps(_collector(monkeypatch, patched=False), SimpleNamespace(name="x"), {})
    got = _by_name(mods)
    assert "Damage" not in got and "MovementSpeed" not in got and got["AilmentMagnitude"] == pytest.approx(10 * 0.85)


def test_the_assassins_note_gives_way_to_the_map_count(monkeypatch):
    from builder.preview import assassin

    main = SimpleNamespace(name="Test Strike")
    mods, notes = assassin.assassin_model(_collector(monkeypatch), main, {})
    assert mods and [n["label"] for n in notes] == ["Soul Collector's Killstreak on a map (Assassin)*"]
    mods, notes = assassin.assassin_model(_collector(monkeypatch, mapping=False), main, {})
    assert mods == [] and notes[0]["value"] == 0 and "A mapping build counts them" in notes[0]["basis"]


# --- U173: chances to Fork on a map's packs; U174: a Melee Hit counts for eight seconds --------------------------------------------

FORK, AFTER_MELEE = "Projectiles have 15% chance to Fork", "Projectiles have 40% chance to Fork if you've dealt a Melee Hit in the past eight seconds"
ONE_MORE = "Projectiles have 50% chance for an additional Projectile when Forking"


def _flying(monkeypatch, melee=(0.0, ""), clears=True, **seen):
    monkeypatch.setattr(missing6, "clears", lambda build: clears)
    stats = {"ForkCountString": "0", "TotalDPS": 10.0, **seen}
    return SimpleNamespace(call=lambda name, **_: stats, melee_hit_share=melee)


BOLT = models.Skill("Spark", group=1, spell=True)
ARROW = models.Skill("Lightning Arrow", group=1, attack=True)


def test_a_chance_to_fork_counts_on_a_maps_packs(monkeypatch):
    fork = lambda build, *texts, main=ARROW: missing11.fork_on_packs(build, main, texts)[0]
    plain = _flying(monkeypatch)
    assert fork(plain, FORK) == pytest.approx(0.15) and fork(plain, FORK, FORK) == pytest.approx(0.30)
    assert fork(plain, ONE_MORE) == 0  # (nothing Forks)
    assert fork(plain, FORK, ONE_MORE) == pytest.approx(0.15 * 1.25)
    whole = _flying(monkeypatch, ForkCountString=1, ForkCountMax=1)
    assert fork(whole, FORK) == 0 and fork(whole, FORK, ONE_MORE) == pytest.approx(0.25)
    assert fork(plain, *[FORK] * 8) == 1.0  # (100% at most)
    # a Melee Hit for half of the time: 20% on average, and the play says so
    half = _flying(monkeypatch, melee=(0.5, "Shield Charge"))
    extra, (note,) = missing11.fork_on_packs(half, ARROW, [AFTER_MELEE])
    assert extra == pytest.approx(0.2) and "without it +0.00" in note["play"] and "50% of the time" in note["basis"]
    assert fork(plain, AFTER_MELEE) == 0


def test_forks_need_a_pack_a_projectile_and_your_own_hand(monkeypatch):
    for more in ({"ForkCountString": "Cannot fork"}, {"ForkCountString": None}, {"Minion.TotalDPS": 20.0}):
        extra, (note,) = missing11.fork_on_packs(_flying(monkeypatch, **more), ARROW, [FORK])
        assert extra == 0 and note["value"] == "0"
    assert missing11.fork_on_packs(_flying(monkeypatch), ARROW, ["Projectiles Pierce an additional Target"]) == (0.0, [])
    assert missing11.fork_on_packs(_flying(monkeypatch, clears=False), ARROW, [FORK]) == (0.0, [])  # (a lone boss: as before)


def test_loreweaves_forks_and_chains_are_for_spells(monkeypatch):
    texts = ["Projectiles from Spells Fork", "Projectiles from Spells Chain +1 times"]
    assert missing11.fork_on_packs(_flying(monkeypatch), BOLT, texts)[0] == pytest.approx(2.0)
    assert missing11.fork_on_packs(_flying(monkeypatch), ARROW, texts)[0] == 0
    assert missing11.fork_on_packs(_flying(monkeypatch, ChainMaxString="Cannot chain"), BOLT, texts)[0] == pytest.approx(1.0)


def test_boneshedder_counts_per_tribute(monkeypatch):
    line = "Projectiles have 2% chance for an additional Projectile when Forking per 10 Tribute"
    build = _flying(monkeypatch, ForkCountString=1, ForkCountMax=1, Tribute=105)
    assert missing11.fork_on_packs(build, ARROW, [line])[0] == pytest.approx(0.1)  # (20%, half a Fork each)


def test_a_melee_hit_counts_for_the_seconds_its_line_says():
    stats = {"_main_types": {"Spell", "Projectile"}, "_own_melee_side": [{"name": "Shield Charge", "hits": 0.1}]}
    past, recent = "20% increased Projectile Damage if you've dealt a Melee Hit in the past eight seconds", \
        "10% increased Armour if you've Hit an Enemy with a Melee Attack Recently"
    assert conditions.melee_hit_share([past], stats)[0] == pytest.approx(0.8)
    assert conditions.melee_hit_share([recent], stats)[0] == conditions.melee_hit_share([past, recent], stats)[0] == pytest.approx(0.4)
    assert conditions.melee_hit_share([past], {"_main_types": {"Melee", "Attack"}})[0] == 1.0
    assert conditions.melee_hit_share([past], {"_main_types": {"Spell"}})[0] == 0.0


# --- U175: what one use does to the monsters beside its target, on a map -------------------------------------------------------------

def _bursting(monkeypatch, name, seen, sets, level=(), clears=True):
    monkeypatch.setattr(missing6, "clears", lambda build: clears)
    main = models.Skill(name, group=1)

    def call(what, **asked):
        if what == "stats":
            return {f: seen.get(f) for f in asked["fields"]}
        if what == "setRates":
            assert asked["index"] == 1 and asked["without"]  # (read without the lone-boss line)
            return {"sets": sets}
        assert what == "activeSkills" and asked["levelStats"] == [name]
        return {"skills": [{"name": name, "levelStats": dict(level)}]}
    return SimpleNamespace(call=call, groups=lambda: [{"index": 1, "mainActiveSkill": 1}]), main


def _monsters(seen, chains):
    """The monsters' worth one use reaches by the clear score, before its curve towards the pack's size."""
    from builder.search import objective

    targets = objective.clear_estimate({**seen, "LedgerCondChains": chains}, 1.0)["targets"]
    return 1 - 7 * math.log1p(-(targets - 1) / 7)


ARROW_SETS = [{"label": "Projectile", "TotalDPS": 100.0, "ProjectileCount": 1.0}, {"label": "Beam", "TotalDPS": 80.0, "ProjectileCount": 1.0, "ChainMax": 2.0}]
BEAMS = {"lightning_arrow_maximum_number_of_extra_targets": 4.0}


def test_lightning_arrows_beams_reach_the_rest_of_a_pack(monkeypatch):
    # 4 beams, each Chains twice: 12 hits for the 7 others, at 80% of the arrow's damage, whichever part PoB scores
    for scored in ({"TotalDPS": 100.0, "ProjectileCount": 1.0}, {"TotalDPS": 100.0, "ProjectileCount": 1.0, "ChainMax": 2.0}):
        build, main = _bursting(monkeypatch, "Lightning Arrow", scored, ARROW_SETS, BEAMS)
        chains, (note,) = missing11.other_targets(build, main)
        assert _monsters(scored, chains) == pytest.approx(1 + 7 * 0.8)
        assert "4 beam" in note["basis"] and note["entry"] == missing11.OTHERS_ENTRY
    build, main = _bursting(monkeypatch, "Lightning Arrow", scored, ARROW_SETS, BEAMS, clears=False)
    assert missing11.other_targets(build, main) == (0.0, [])
    build, main = _bursting(monkeypatch, "Lightning Arrow", scored, ARROW_SETS, BEAMS)
    assert missing11.other_targets(build, main, forbidden={missing11.OTHERS_ENTRY}) == (0.0, [])
    assert missing11.other_targets(build, models.Skill("Ice Shot", group=1)) == (0.0, [])


def test_lightning_spears_bolts_count_once_beside_the_spear(monkeypatch):
    # 5 bolts at 68% of the spear's damage: 4.4 monsters' worth, where scoring the bolts as five whole spears counted 5
    sets = [{"label": "Spear", "TotalDPS": 100.0, "ProjectileCount": 1.0}, {"label": "Lightning Bolts", "TotalDPS": 68.0, "ProjectileCount": 5.0}]
    bolts, spear = {"TotalDPS": 100.0, "ProjectileCount": 5.0}, {"TotalDPS": 100.0, "ProjectileCount": 1.0}
    for scored in (bolts, spear):
        build, main = _bursting(monkeypatch, "Lightning Spear", scored, sets)
        chains, _ = missing11.other_targets(build, main)
        assert _monsters(scored, chains) == pytest.approx(1 + 5 * 0.68) and (chains < 0) == (scored is bolts)
    # a Frenzy Charge's three copies burst as well
    build, main = _bursting(monkeypatch, "Lightning Spear", spear, [{**sets[0], "SplitCount": 3.0}, sets[1]])
    assert _monsters(spear, missing11.other_targets(build, main)[0]) == pytest.approx(4 * (1 + 5 * 0.68))


def test_exsanguinates_three_tendrils(monkeypatch):
    seen = {"TotalDPS": 100.0, "ChainMax": 2.0}
    build, main = _bursting(monkeypatch, "Exsanguinate", seen, [], {"blood_tendrils_beam_count": 3.0})
    assert _monsters(seen, missing11.other_targets(build, main)[0]) == pytest.approx(9.0)
    build, main = _bursting(monkeypatch, "Exsanguinate", seen, [], {"blood_tendrils_beam_count": 4.0})  # (its quality's fourth)
    assert _monsters(seen, missing11.other_targets(build, main)[0]) == pytest.approx(12.0)
    # "20% more Damage with Hits for each time this Skill has Chained"
    build, main = _bursting(monkeypatch, "Exsanguinate", seen, [], {"blood_tendrils_beam_count": 3.0, missing11.OWN_CHAINED: 20.0})
    assert _monsters(seen, missing11.other_targets(build, main)[0]) == pytest.approx(3 * (1 + 1.2 + 1.4))


def test_the_parts_and_stats_are_the_datas_own():
    """The labels and the stats this reads are those of the PoB data the tool loads."""
    import re
    from pathlib import Path

    folder = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0" / "game-27643583" / "Data"
    if not (folder / "Skills" / "act_dex.lua").is_file():
        pytest.skip("no 1.0 PoB data on this PC")
    text = "".join((folder / "Skills" / f"{name}.lua").read_text(encoding="utf-8") for name in ("act_dex", "act_int"))
    bodies = {name: re.search(rf'\n\tname = "{name}",(.*?)(?=\nskills\[|\Z)', text, re.S).group(1)
              for name in (*missing11.BURSTS, *missing11.TENDRILS)}
    for name, (strikes, others, stat, metres) in missing11.BURSTS.items():
        assert re.findall(r'\n\t\t\tlabel = "([^"]+)"', bodies[name]) == [strikes, others]
        assert f'"{stat}"' in bodies[name] or not stat
        assert f'{{ "active_skill_base_area_of_effect_radius", {metres * 10:g} }}' in bodies[name]
        assert models.LONE_BOSS_SETS[name][:2] == (strikes, others)
    assert '{ "blood_tendrils_beam_count", 3 }' in bodies["Exsanguinate"]


# --- U176: an item whose line only the map models read is tried for real on a map ------------------------------------------------------

def test_the_lines_only_the_map_models_read():
    quiver = "Rarity: RARE\nTest\nBroadhead Quiver\nImplicits: 0\n{}"
    for line in (FORK, ONE_MORE, AFTER_MELEE, "Strikes deal Splash Damage", "Gain 1 Reckoning when Hit by an Enemy",
                 "15% more Damage against Enemies affected by Blood Boils"):
        assert missing11.map_line(quiver.format(line)), line
    assert not missing11.map_line(quiver.format("20% increased Projectile Speed")) and not missing11.map_line(None)


def test_a_mapping_archer_on_real_pob(real_search):
    """U173, U175 and U176 together on real PoB, on the engine the other tests here use."""
    from builder.request.schema import BuildRequest, Objective as Goal
    from builder.search import objective
    from builder.search.context import Context, make_payload
    from builder.search.inner import Search
    from builder.search.skeletons import enumerate_skeletons

    def search_for(goal):
        payload = make_payload(BuildRequest(main_skill="Lightning Arrow", objective=goal))
        search = Search(real_search.build.engine, None, payload, enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0].as_dict(), 0)
        search.setup(quests=False)
        search.resolve()
        return search

    quiver = "Rarity: RARE\nTest Quiver\nBroadhead Quiver\nImplicits: 0\n20% increased Projectile Speed\n"
    search = search_for(Goal.MAPPING)
    build = search.build
    notes = {n.get("entry"): n for n in search.assumptions.active}
    note = notes[missing11.OTHERS_ENTRY]
    assert "beam" in note["basis"] and build.cond_chains != 0  # (below 0 where PoB's own part reached more than a use does)
    got = objective.clear_estimate({**build.call("stats", fields=objective.CLEAR_FIELDS), **build.added_stats()}, 1e5)
    print("targets", got["targets"], note["value"], note["basis"])
    assert got["targets"] > 3  # (the arrow alone reaches one, its beams' Chains read alone reached 2.7)
    (plain, _), (forking, _) = build.item_deltas([{"slot": "Weapon 2", "raw": quiver}, {"slot": "Weapon 2", "raw": quiver + "Projectiles have 60% chance to Fork"}])
    print("quiver", plain, "with the Fork line", forking)
    assert forking > plain + 1e-6
    # a boss search: no beams, and the line is worth nothing
    search = search_for(Goal.BOSS)
    assert not [n for n in search.assumptions.active if n.get("entry") in (missing11.OTHERS_ENTRY, missing11.FORK_ENTRY)] and search.build.cond_chains == 0


# --- U177: a projectile's later hits in a pack ----------------------------------------------------------------------------------------

def _later(monkeypatch, name="Spark", seen=(), own=(), support=(), lines=(), metres=4.0, clears=True):
    monkeypatch.setattr(missing6, "clears", lambda build: clears)
    monkeypatch.setattr(missing6, "boss_metres", lambda build, main: metres)
    seen = {"TotalDPS": 100.0, "ForkCountString": 0, **dict(seen)}

    def call(what, **asked):
        if what == "stats":
            return {f: seen.get(f) for f in asked["fields"]}
        assert what == "activeSkills"
        return {"skills": [{"name": name, "group": 1, "levelStats": dict(own), "supportStats": dict(support)}]}
    return missing11.later_hits(SimpleNamespace(call=call, groups=lambda: []), models.Skill(name, group=1), list(lines))


def test_a_chain_support_weakens_only_the_hits_after_a_chain(monkeypatch):
    # Chain II: 50% less after Chaining: three Chains are worth 1.5 first hits, not 3
    chains, (note,) = _later(monkeypatch, seen={"ChainMax": 3.0}, support={missing11.AFTER_CHAIN: -50.0})
    assert chains == pytest.approx(-1.5) and "x0.50" in note["basis"]
    assert _later(monkeypatch, seen={"ChainMax": 3.0}) == (0.0, [])  # (nothing that changes a later hit)
    assert _later(monkeypatch, support={missing11.AFTER_CHAIN: -50.0}) == (0.0, [])  # (no Chain)
    assert _later(monkeypatch, seen={"ChainMax": 3.0}, support={missing11.AFTER_CHAIN: -50.0}, clears=False) == (0.0, [])
    # Arc's quality, 2% more for each remaining Chain: the last of two Chains has none left
    chains, _ = _later(monkeypatch, "Arc", {"ChainMax": 2.0}, {missing11.OWN_REMAINING: 2.0})
    assert chains == pytest.approx(1.02 / 1.04 + 1 / 1.04 - 2)


def test_a_fork_and_a_pierce_support_weaken_the_later_hits(monkeypatch):
    chains, _ = _later(monkeypatch, seen={"ForkCountMax": 1.0}, support={missing11.AFTER_FORK: -30.0})
    assert chains == pytest.approx(-0.3)
    chains, _ = _later(monkeypatch, seen={"PierceCount": 2.0}, support={missing11.ONCE_PIERCED: -20.0})
    assert chains == pytest.approx(0.5 * 2 * -0.2)
    # Pierce III: 20% less for each target Pierced, down to nothing after five, and a pack holds eight
    chains, _ = _later(monkeypatch, seen={"PierceCount": 100.0}, support={missing11.EACH_PIERCE: -20.0})
    assert chains == pytest.approx(0.5 * -(0.2 + 0.4 + 0.6 + 0.8 + 4 * 1.0))


def test_drillneck_and_frostbolts_quality_strengthen_them(monkeypatch):
    drill = ["Projectiles deal 50% increased Damage with Hits for each time they have Pierced",
             "Projectiles have 50% increased Critical Hit chance for each time they have Pierced"]
    sums = {"MainSkillSum:INC:Damage": 60.0, "MainSkillSum:INC:LightningDamage": 20.0, "MainSkillSum:INC:ElementalDamage": 20.0,
            "MainSkillSum:INC:PhysicalDamage": 10.0, "CritChance": 20.0, "CritMultiplier": 2.0}
    chains, _ = _later(monkeypatch, seen={"PierceCount": 2.0, **sums}, lines=drill)
    one, two = ((1 + 0.25 * k) * (1 + 0.2 * (1 + 0.5 * k)) / 1.2 for k in (1, 2))  # (50 against 100 + 60 + 20 + 20)
    assert chains == pytest.approx(0.5 * (one + two - 2))
    chains, _ = _later(monkeypatch, "Frostbolt", {"PierceCount": 1.0}, {missing11.OWN_PIERCED: 20.0})
    assert chains == pytest.approx(0.5 * 0.2)
    assert _later(monkeypatch, lines=drill) == (0.0, [])  # (nothing Pierces)


def test_the_near_pierce_needs_you_near(monkeypatch):
    line = ["25% chance for Projectiles to Pierce Enemies within 3m distance of you"]
    assert _later(monkeypatch, lines=line, metres=2.5)[0] == pytest.approx(0.5 * 0.25)
    assert _later(monkeypatch, lines=line, metres=4.0) == (0.0, [])
    assert _later(monkeypatch, seen={"ForkCountString": None}, lines=line, metres=2.5) == (0.0, [])  # (no projectile)


def test_a_chain_support_weakens_lightning_arrows_chained_beams(monkeypatch):
    seen = {"TotalDPS": 100.0, "ProjectileCount": 1.0}
    build, main = _bursting(monkeypatch, "Lightning Arrow", seen, ARROW_SETS, BEAMS)
    plain, call = missing11.other_targets(build, main)[0], build.call
    build.call = lambda what, **asked: ({"skills": [{"name": main.name, "levelStats": BEAMS, "supportStats": {missing11.AFTER_CHAIN: -30.0}}]}
                                        if what == "activeSkills" else call(what, **asked))
    # 4 beams at full damage, the other 3 monsters by a Chain at 70%
    assert plain == pytest.approx(7 * 0.8) and missing11.other_targets(build, main)[0] == pytest.approx((4 + 3 * 0.7) * 0.8)


# --- U178: what your Archon Buffs grant besides -----------------------------------------------------------------------------------------
INVIGORATING = ["Archon Buffs also grant +20% to all Elemental Resistances", "Archon Buffs also grant 10% increased Movement Speed"]


def test_invigorating_archon_counts_while_an_archon_is_up():
    def given(shares, texts=INVIGORATING, **more):
        mods, part, notes = missing11.archon_grants(texts, shares, 1.5, 1 / 3, **more)
        return {m["name"]: m["value"] for m in mods}, part, notes

    mods, part, notes = given({"Elemental Archon": 0.25})
    assert mods == {"ElementalResist": pytest.approx(20 * 1.5 * 0.25), "MovementSpeed": pytest.approx(10 * 1.5 * 0.25)}
    assert part == 0.25 and "25%" in notes[0]["value"]
    # the floors, for the worst moment, see no Resistance; the speed is no defence
    assert given({"Elemental Archon": 0.25}, full=True)[0] == {"MovementSpeed": pytest.approx(3.75)}
    # two kinds share one slot: never more than the recovery period leaves; one that never ends counts whole, in the floors too
    assert given({"Elemental Archon": 0.25, "Archon of Undeath": 0.25})[0]["ElementalResist"] == pytest.approx(10.0)
    held = given({"Elemental Archon": 1.0}, full=True)
    assert held[0] == {"ElementalResist": 30.0, "MovementSpeed": 15.0} and held[1] == 0.0
    # no source, no gain (and it is said); without the passive nothing at all; a banned entry gives nothing
    none = given({})
    assert none[0] == {} and none[1] == 0.0 and "no Archon Buff" in none[2][0]["basis"]
    assert given({"Elemental Archon": 0.25}, texts=["10% increased Movement Speed"]) == ({}, 0.0, [])
    assert given({"Elemental Archon": 0.25}, forbidden={missing11.ARCHON_ENTRY}) == ({}, 0.0, [])


def test_an_attack_ends_elemental_archon_at_its_next_use():
    losses = {"Elemental Archon": (0.03, "x"), "Archon of Undeath": (0.02, "y")}
    assert missing11.archon_shares(losses, 10.0, 2.0) == {"Elemental Archon": pytest.approx(0.015), "Archon of Undeath": pytest.approx(0.2)}
    assert missing11.archon_shares(losses, 10.0, 2.0, 0.3)["Elemental Archon"] == 0.3
    assert missing11.archon_shares({}, 10.0, 2.0) == {}


# --- U179: Contagion's quality: additional enemies when Cast ----------------------------------------------------------------------------
def test_contagions_quality_puts_it_on_the_nearest_two_as_well():
    def pack(besides, damage=0.0):
        return missing6.pack_seconds(70_000.0, 4.0, damage, 1.0, 1.0, (50e3, 5.0, 1.7, 1.0, 3.0, 1.0, 0.0, 4.0, 0.0, 4.0, 5.0, besides))

    assert pack(2.0) < pack(1.0) < pack(0.0)
    assert pack(2.0, 20e3) < pack(0.0, 20e3)  # (beside another main skill too)
    # a spread without that figure is a cast on one monster, as before
    assert missing6.pack_seconds(70_000.0, 4.0, 0.0, 1.0, 1.0, (50e3, 5.0, 1.7, 1.0, 3.0, 1.0, 0.0, 4.0, 0.0, 4.0, 5.0)) == pack(0.0)


# --- U180: Explosive Concoction's Mini Flasks on a pack ---------------------------------------------------------------------------------
def test_mini_flasks_fly_at_what_the_throws_before_lit(monkeypatch):
    from builder.search import objective

    def pack(dps, light=1.0, one=0.0, quality=0.0, **more):
        seen = {"TotalDPS": dps, "CombinedDPS": dps, "Speed": 1.0, "ProjectileCount": 1.0, "AreaOfEffectRadius": 20.0, "IgniteDPS": 1.0,
                "IgniteDuration": 4.0, "IgniteStackPotential": 4.0 * light}
        build, main = _bursting(monkeypatch, models.CONCOCTION, seen, [], {missing11.FLASK_COUNT: quality})
        build.mini_flask_seen = one
        chains, notes = missing11.mini_flasks(build, main, **more)
        return _monsters(seen, chains), notes, _monsters(seen, 0.0)

    ratio, targets = models.mini_flask_share(None), 1 + 7 * (1 - math.exp(-1.75 / 7))
    each = 1 + missing6.splash_others(1.4)
    # a monster of 70,000 Life takes four throws of 20,000: the first finds none burning, the others all it hits
    reached, (note,), bare = pack(20e3)
    assert bare == pytest.approx(2.75) and reached == pytest.approx(2.75 + ratio * targets * 0.75 * each) and "4 throws" in note["basis"]
    # one throw kills: no Mini Flask, and the one the boss's model counts for every monster is taken off
    reached, (note,), _ = pack(objective.MONSTER_LIFE * 2, one=0.5)
    assert reached == pytest.approx(2.75 / 1.5) and "dies to one throw" in note["play"]
    # never more than the count, + quality's
    monkeypatch.setattr(missing11.live_stats, "value", lambda s, stat, typed, *a: 1.0 if stat == missing11.FLASK_COUNT else typed)
    assert [pack(10.0, quality=q)[1][0]["value"] for q in (0.0, 0.5, 9.0)] == ["1.0 a throw", "1.5 a throw", f"{targets:.1f} a throw"]
    assert pack(20e3, forbidden={missing11.FLASKS_ENTRY})[1] == []
    assert missing11.lit_before(0.5, 3) == pytest.approx((0 + 0.5 + 0.75) / 3) and missing11.lit_before(1.0, 1) == 0.0


def test_the_mini_flasks_figures_are_the_games_own():
    from builder.search import live_stats

    if not live_stats._folder():
        pytest.skip("no game tables here")
    assert live_stats.value(missing11.FLASK_SETS[1], missing11.FLASK_COUNT, -1.0) == 4.0
    assert [live_stats.value(s, "active_skill_base_area_of_effect_radius", -1.0) for s in missing11.FLASK_SETS] == [20.0, 14.0]


# --- U193: a required ascendancy passive from the start of a line ----------------------------------------------------------------


class _Ascending:
    """A build whose ascendancy is `held`; a what-if is worth `worth` of the nodes it adds."""

    def __init__(self, held=(), points=8, worth=None, free=()):
        self.held, self.points, self.worth, self.asked, self.added, self.free = set(held), points, worth or {}, [], [], list(free)

    def call(self, method, **kwargs):
        return {"facts": {"ascendClassName": "Ritualist", "className": "Huntress", "passives": [{"id": i} for i in self.held]},
                "pointBudget": {"ascendancy": self.points}, "freeNodes": {"ids": self.free}}[method]

    def node_deltas(self, cases):
        self.asked.append(cases)
        return [(sum(self.worth.get(i, 0.0) for i in c["add"]), {}) for c in cases]

    def allocate(self, add=(), remove=(), attribute=1):
        assert set(remove) <= self.held and not self.held & set(add)
        self.held = self.held - set(remove) | set(add)
        if add:
            self.added.append(list(add))


def _ascending(build, wanted, forbidden=()):
    """1 -> 2 -> 3 (Devotion to the King); 1 -> 4 (choose one of 5, 6) -> 7 (Beyond the Choice); 1 -> 8 (another)."""
    from builder.search.tree import Tree

    names = {2: "Reduced Spirit", 3: "Devotion to the King", 4: "Pick One", 5: "First Pick", 6: "Second Pick",
             7: "Beyond the Choice", 8: "Other"}
    links = {1: [2, 4, 8], 2: [1, 3], 3: [2], 4: [1, 5, 6, 7], 5: [4], 6: [4], 7: [4], 8: [1]}
    nodes = {i: {"name": names.get(i), "linked": links[i], "stats": [], "ascendancy": "Ritualist", "type": "Notable",
                 "isMultipleChoice": i == 4, "isMultipleChoiceOption": i in (5, 6)} for i in links}
    nodes[1]["type"] = "AscendClassStart"
    tree = Tree.__new__(Tree)
    tree.build, tree.round, tree.enforce, tree.required_names = build, 0, None, set(wanted)
    tree.ctx = SimpleNamespace(nodes=nodes, ascendancy_graph=lambda name: (1, links), forbidden_nodes=lambda *a: set(forbidden))
    return tree


def test_a_required_ascendancy_passive_is_held_from_the_start():
    build = _Ascending()
    tree = _ascending(build, {"Devotion to the King", "Some Main Tree Passive"})
    assert tree.allocate_required_ascendancy() == [] and build.added == [[2, 3]] and tree.round == 1
    assert tree.allocate_required_ascendancy() == [] and build.added == [[2, 3]]  # (held: nothing more)
    build = _Ascending()  # (none required: the build is left alone)
    assert _ascending(build, set()).allocate_required_ascendancy() == [] and build.added == []
    # the passive that grants a required skill is one of them (Tree.require_source)
    tree = _ascending(build, set())
    tree.required_ascendancy = {"Devotion to the King"}
    assert tree.allocate_required_ascendancy() == [] and build.held == {2, 3}


def test_a_name_the_main_tree_has_too_is_left_to_it():
    build = _Ascending()
    tree = _ascending(build, {"Reduced Spirit"})
    tree.ctx.nodes[50] = {"name": "Reduced Spirit", "linked": [], "stats": [], "type": "Normal"}
    assert tree.allocate_required_ascendancy() == [] and build.added == []


def test_every_ascendancy_passive_can_be_taken_from_the_start():
    """Each Notable and each choose-one option of the game's tree, required alone: held with its path, within 8 points, no choose-one bare."""
    from builder.data import GameData
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    from builder.search.tree import REMOVED_ASCENDANCY_10, UNRAVELLING, Tree

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    ctx, taken = Context(make_payload(BuildRequest(main_skill="Ice Shot"))), 0
    nodes = ctx.nodes
    for of, ascendancy in [(c["name"], a["name"]) for c in ctx.data.tree["classes"] for a in c["ascendancies"]]:
        start, links = ctx.ascendancy_graph(ascendancy)
        for i in [i for i in links if i != start and (nodes[i].get("type") == "Notable" or nodes[i].get("isMultipleChoiceOption"))]:
            build, tree = _Ascending(), Tree.__new__(Tree)
            build.call = lambda method, held=build.held, **_: {
                "facts": {"ascendClassName": ascendancy, "passives": [{"id": h} for h in held]},
                "pointBudget": {"ascendancy": 8}, "freeNodes": {"ids": []}}[method]
            tree.build, tree.ctx, tree.round, tree.enforce, tree.class_name, tree.ascendancy = build, ctx, 0, None, of, ascendancy
            tree.required_names, tree.required_ascendancy = set(), {ctx.node_as(nodes[i], of, ascendancy).get("name")}
            left = tree.allocate_required_ascendancy()
            if left and set(left) <= REMOVED_ASCENDANCY_10 | {UNRAVELLING} and not build.held:
                continue  # (a 0.5 tree under the 1.0 rules: 1.0 removed it, or it needs Waking Dream, which the round adds)
            assert left == [] and build.held, (ascendancy, nodes[i].get("name"))
            assert sum(1 for h in build.held if not nodes[h].get("isMultipleChoiceOption")) <= 8
            for h in build.held:
                options = {j for j in nodes[h]["linked"] if nodes[j].get("isMultipleChoiceOption")}
                assert {start, *build.held} & set(nodes[h]["linked"]) and (not nodes[h].get("isMultipleChoice") or options & build.held)
            taken += 1
    assert taken > 200


def test_a_required_ascendancy_passive_waits_for_the_round_without_points():
    build = _Ascending(held={8}, points=2)
    assert _ascending(build, {"Devotion to the King"}).allocate_required_ascendancy() == ["Devotion to the King"]
    assert build.held == {8}
    build = _Ascending(held={8}, points=3)
    assert _ascending(build, {"Devotion to the King"}).allocate_required_ascendancy() == [] and build.held == {2, 3, 8}
    build = _Ascending()  # (the way there banned)
    assert _ascending(build, {"Devotion to the King"}, {2}).allocate_required_ascendancy() == ["Devotion to the King"]
    assert not build.held


def test_a_choose_one_passive_on_the_way_takes_its_best_option():
    build = _Ascending(worth={5: 0.1, 6: 0.4})
    assert _ascending(build, {"Beyond the Choice"}).allocate_required_ascendancy() == [] and build.held == {4, 6, 7}
    build = _Ascending(worth={5: 0.1, 6: 0.4})  # (one asked for by name: no what-if)
    assert _ascending(build, {"First Pick"}).allocate_required_ascendancy() == [] and build.held == {4, 5} and build.asked == []
    build = _Ascending(points=1)  # (an option costs no point of its own)
    assert _ascending(build, {"Second Pick"}).allocate_required_ascendancy() == [] and build.held == {4, 6}


def test_one_free_passive_of_a_group_is_held():
    """(AUDIT112, A67-644) The Master at Arms' seven Weapon Masteries behind Manifold Master: "Select 1 free": here 9 and 10 behind 8."""
    def ascending(held, wanted):
        build = _Ascending(held=held, points=1, free=(9, 10))
        tree = _ascending(build, wanted)
        for i, name in ((9, "Axe Mastery"), (10, "Bow Mastery")):
            tree.ctx.nodes[i] = {"name": name, "linked": [8], "stats": [], "ascendancy": "Ritualist", "type": "Notable"}
            tree.ctx.nodes[8]["linked"].append(i)
        links = {i: n["linked"] for i, n in tree.ctx.nodes.items()}
        tree.ctx.ascendancy_graph = lambda name: (1, links)
        return build, tree.allocate_required_ascendancy()

    assert ascending((), {"Axe Mastery"})[0].held == {8, 9}
    build, left = ascending((8, 10), {"Axe Mastery"})  # (another one held, not asked for: it gives way)
    assert build.held == {8, 9} and left == []
    build, left = ascending((8, 10), {"Axe Mastery", "Bow Mastery"})  # (both asked for: the held one stays, the other is said)
    assert build.held == {8, 10} and left == ["Axe Mastery"]
    build, left = ascending((), {"Axe Mastery", "Bow Mastery"})
    assert build.held == {8, 9} and left == ["Bow Mastery"]


def test_a_pasted_build_is_told_what_its_ascendancy_points_went_to():
    """(AUDIT112, A67-645)"""
    import inspect

    from builder.search import inner

    tree = _ascending(_Ascending(), set())
    tree.ctx.nodes[50] = {"name": "Main Tree", "linked": [], "stats": [], "type": "Normal"}
    tree.class_name, tree.ascendancy, tree.ctx.node_as = "Huntress", "Ritualist", lambda node, *_: node
    assert inner.ascendancy_trade(tree, {8, 50}, {2, 3}) == (
        "for the required ascendancy passives: took Devotion to the King, Reduced Spirit; gave up Other")
    assert inner.ascendancy_trade(tree, {8}, {8, 2}) == "for the required ascendancy passives: took Reduced Spirit"
    assert inner.ascendancy_trade(tree, {8, 50}, {8}) == ""
    src = inspect.getsource(inner.Search.setup_seed)
    assert src.index("ascended = ") < src.index("allocate_required_ascendancy(") < src.index("ascendancy_round(") < src.index("ascendancy_trade(")


def test_both_setups_take_it():
    import inspect

    from builder.search import inner

    for setup in (inner.Search.setup, inner.Search.setup_seed):
        src = inspect.getsource(setup)
        assert src.index("allocate_required(") < src.index("allocate_required_ascendancy(") < src.rindex("self.resolve()")


# --- U182: a what-if counts the damage our models add -------------------------------------------------------------------

def _swarm_row(**more):
    from builder.search import traced

    row = {"index": 3, "skillId": "QueensProcessionReservationPlayer", "TotalDPS": 500.0, "speed": 1.25, "cooldown": 4.0, **more}
    return traced.rows({"rates": [row]}, {})["rates"][0]


def test_u182_a_number_remembers_the_readings_it_came_from():
    from builder.search import traced

    row = _swarm_row()
    hit = models.number(row["TotalDPS"]) / models.number(row["speed"])
    dps = 1.5 * (hit * 6 / row["cooldown"] + 100)  # 1.5 x (600 of the swarm + 100 of nobody's)
    assert dps == 1050 and hit == 400
    own = traced.followed(dps)
    assert [a[:3] for a in own["at"]] == [[3, "QueensProcessionReservationPlayer", f] for f in ("Cooldown", "Speed", "TotalDPS")]
    assert own["terms"] == [[round(900 / 1050, 5), [[1, -1.0], [2, -1.0], [3, 1.0]]]]


def test_u182_what_a_model_does_to_a_reading_keeps_or_drops_its_trace():
    from builder.search import traced

    row = _swarm_row()
    x, y = row["TotalDPS"], row["speed"]
    for value in (min(x, 1e9), max(x, 1.0), sum([x, x]), -(-x), abs(-x), round(x / 3, 2), models._round(x / 3), 1 - (1 - x), x ** 2,
                  1000 / y, x + y, x * y, models.number(x)):
        assert isinstance(value, traced.Traced), value
        assert abs(sum(value.terms.values()) - value) < 1e-9 * max(1, abs(value))
    for value in (float(x), int(x), round(x), min(x, 3.0), x * 0):
        assert not isinstance(value, traced.Traced), value
    import copy
    import json
    import pickle

    assert json.dumps({"a": x}) == '{"a": 500.0}' and copy.deepcopy(x) is x and pickle.loads(pickle.dumps(x)).terms == x.terms
    assert {500.0: 1}[x] == 1 and f"{x:,.1f}" == "500.0"


def test_u182_an_added_source_sends_what_it_follows_as_plain_numbers():
    import json

    row = _swarm_row()
    mod = models.added_input("Swarm", row["TotalDPS"] / row["speed"] * 2)
    assert mod["value"] == 80000 and mod["args"]["fixed"] == 800.0 and type(mod["args"]["fixed"]) is float
    assert mod["args"]["own"]["terms"] == [[1.0, [[1, -1.0], [2, 1.0]]]]
    json.dumps(mod)
    assert "own" not in models.added_input("Plain", 800.0)["args"]
    assert "own" not in models.added_input("Field", row["TotalDPS"], field="TotalDPS")["args"]


def test_u182_a_row_asked_under_other_conditions_is_not_followed(monkeypatch):
    from builder.search import traced

    def ask(**kwargs):
        return traced.rows({"rates": [{"index": 1, "skillId": "A", "totalDPS": 5.0}]}, kwargs)["rates"][0]["totalDPS"]

    assert isinstance(ask(indices=[1]), traced.Traced)
    for other in ({"config": {"conditionIgniteConsumed": True}}, {"ailmentThreshold": 5}):
        assert type(ask(**other)) is float
    assert isinstance(ask(statSets=[2]), traced.Traced)  # (another stat set: an estimate by the counted one, as setRates')
    monkeypatch.setenv("POE2_SEARCH_OWN_WHATIF", "0")
    assert type(ask(indices=[1])) is float


def test_u182_a_long_sum_is_held_to_its_largest_products():
    from builder.search import traced

    whole = 0.0
    for i in range(60):
        whole = whole + traced.rows({"rates": [{"index": i + 1, "skillId": "A", "totalDPS": 1.0 + i}]}, {})["rates"][0]["totalDPS"]
    assert whole == 1830 and len(whole.terms) <= traced.MAX_TERMS + 1 and abs(sum(whole.terms.values()) - 1830) < 1e-6


def test_u182_the_builds_own_output_is_followed_but_scored_plain():
    from builder.search import traced

    stats = traced.output({"TotalDPS": 100.0, "Life": 2000, "LedgerAddedDPS": 7.0, "SkillDPS": [{"dps": 1}], "Flag": True, "None": 0})
    assert isinstance(stats["TotalDPS"], traced.Traced) and isinstance(stats["Life"], traced.Traced)
    assert type(stats["LedgerAddedDPS"]) is float and stats["Flag"] is True and stats["None"] == 0
    assert traced.followed(stats["Life"] * 0.05)["at"] == [[0, "", "Life", 2000.0]]
    assert {k: type(v) for k, v in traced.plain(stats).items() if k in ("TotalDPS", "Life")} == {"TotalDPS": float, "Life": float}


LUA_STAND_IN = """
local derivedInputs, derivedValues, DERIVED, ADDED_DPS = { }, { }, { }, { added = true }
local bridge, inits, performs = { }, 0, 0
local function num(v) return type(v) == "number" and v or 0 end
local function pickStats(output, fields)
    local got = { }
    for _, f in ipairs(fields) do got[f] = output[f] end
    return got
end
local swarmGroup, mainGroup = { includeInFullDPS = false }, { includeInFullDPS = true }
local build = { skillsTab = { socketGroupList = { mainGroup, swarmGroup } } }
local HIT = { swarm = 500, main = 100, life = 2000, gone = false }
local function skill(group, id) return { socketGroup = group, activeEffect = { grantedEffect = { id = id } } } end
local calcs = { }
function calcs.perform(env)
    local own = bridge.own
    if own.active then own.depth, own.fresh = own.depth + 1, nil end
    performs = performs + 1
    local id = env.player.mainSkill.activeEffect.grantedEffect.id
    env.player.output = id == "Swarm" and { TotalDPS = HIT.swarm, Speed = 1.25, Cooldown = 4 } or { TotalDPS = HIT.main, CombinedDPS = HIT.main, Life = HIT.life }
    if own.active then
        if own.depth == 1 then bridge.ownRead(env) end
        own.depth = own.depth - 1
    end
end
function calcs.initEnv(b, mode, override, spec)
    inits = inits + 1
    local list = { skill(mainGroup, "Slam") }
    if not HIT.gone then list[2] = skill(swarmGroup, "Swarm") end
    return bridge.ownInit(mode, override, spec, { mode = mode, player = { activeSkillList = list, mainSkill = list[1] } }, "P", "E", "M")
end
local function require() return calcs end
%s
local function send(mods)
    derivedInputs, derivedValues = mods, { }
    for _, m in ipairs(mods) do derivedValues[m.name] = m.value end
    bridge.ownWanted(mods)
end
local function calculate(mode)  -- one whole calculation: the main skill, the main skill again in Full DPS, what Full DPS leaves behind
    local env = calcs.initEnv(build, mode)
    calcs.perform(env)
    local full = calcs.initEnv(build, "CALCULATOR", { changed = true })
    calcs.perform(full)
    calcs.initEnv(build, "CALCULATOR", { changed = true }, { accelerate = { } })
    if mode == "MAIN" and not HIT.gone then  -- (the cost loop calculates every active skill)
        local own = calcs.initEnv(build, "MAIN")
        own.player.mainSkill = own.player.activeSkillList[2]
        calcs.perform(own)
    end
    return env.player.output
end
local function recalc() bridge.ownBegin() local out = calculate("MAIN") bridge.ownBase(out) bridge.own.active = false return out end
local function whatif()
    bridge.ownBegin() local committed = bridge.own.committed
    local out = calculate("CALCULATOR") bridge.ownMissing() bridge.own.active = false
    local got = DERIVED.added(out, derivedInputs[1].args) / 100
    bridge.own.now, bridge.own.mainOf = committed, nil
    return got
end
"""


def _bridge_says(body, share="0.05"):
    from builder import ENGINE_DIR, POB_DIR
    from builder.pob.lua import LuaState

    if not (POB_DIR / "runtime").exists():
        pytest.skip("no PoB runtime (LuaJIT) here")
    source = (ENGINE_DIR / "bridge.lua").read_text(encoding="utf-8")
    block = source[source.index("bridge.own = { wanted"):source.index("-- Impale's added damage (MECH76")]
    state = LuaState(POB_DIR / "runtime")
    try:
        out = state.run(f"BRIDGE_OWN_SHARE = {share}\n" + LUA_STAND_IN % block + body, "=u182")
    finally:
        state.close()
    return [float(x) for x in out]


SWARM_MODS = """local swarm = { name = "AddedSwarm", fn = "added", value = 105000, args = { fixed = 1050, own = {
    at = { { 2, "Swarm", "Speed", 1.25 }, { 2, "Swarm", "TotalDPS", 500 }, { 0, "", "Life", 2000 } },
    terms = { { 0.6, { { 1, -1 }, { 2, 1 } } }, { 0.2, { { 3, 1 } } } } } } }
send({ swarm }) recalc()
"""


def test_u182_the_engine_moves_an_added_source_with_the_skill_it_came_from():
    # at rest x1; the swarm's hit doubled: 0.6 of it x2, the rest as it was; Life halved: 0.2 of it x0.5; its gem taken out: 0.6 gone
    got = _bridge_says(SWARM_MODS + """
        local rest = whatif() HIT.swarm = 1000 local hit = whatif() HIT.swarm = 500 HIT.life = 1000 local life = whatif()
        HIT.life = 2000 HIT.gone = true local gone = whatif() HIT.gone = false
        return tostring(rest), tostring(hit), tostring(life), tostring(gone), tostring(whatif())""")
    assert got == pytest.approx([1050, 1050 * 1.6, 1050 * 0.9, 1050 * 0.4, 1050])


def test_u182_a_committed_build_reads_as_its_what_if_did_whatever_the_way_there():
    # the change committed: the same sum as the what-if's. Another list sent and the first one again: still the same
    got = _bridge_says(SWARM_MODS + """
        HIT.swarm = 1000 local asked = whatif() local out = recalc()
        bridge.own.now = bridge.own.committed
        local kept = DERIVED.added(out, swarm.args) / 100
        send({ { name = "Other", fn = "line", value = 1, args = { } } }) recalc() send({ swarm }) out = recalc()
        return tostring(asked), tostring(kept), tostring(DERIVED.added(out, swarm.args) / 100)""")
    assert got == pytest.approx([1680, 1680, 1680])


def test_u182_a_skill_an_item_brings_is_known_by_what_it_is_not_by_its_place():
    # (POE2T38730) another item's skill put before it in the list, and your own group after it: neither is read as gone or as the other
    got = _bridge_says(SWARM_MODS.replace("send({ swarm })", 'swarmGroup.source = "Tree:1" send({ swarm })') + """
        table.insert(build.skillsTab.socketGroupList, 2, { source = "Item:2" })
        local out = recalc() bridge.own.now = bridge.own.committed
        return tostring(whatif()), tostring(DERIVED.added(out, swarm.args) / 100)""")
    assert got == pytest.approx([1050, 1050])


def test_u182_a_skill_outside_full_dps_costs_one_calculation_only_where_it_is_worth_it():
    took = """local a, b = inits, performs whatif() return tostring(inits - a), tostring(performs - b)"""
    assert _bridge_says(SWARM_MODS + took) == [3, 3]  # (the set-up Full DPS left behind is used: none more)
    assert _bridge_says(SWARM_MODS + took, share="0.95") == [3, 2]  # (too small a share: not followed, not calculated)
    assert _bridge_says(SWARM_MODS + "HIT.swarm = 1000 return tostring(whatif())", share="0.95") == [1050]


DJINN = """local group = { includeInFullDPS = false }
build.skillsTab.socketGroupList[2] = group
data = { skills = { Walk = { }, Command = { } } }
local gem = { skillMinionSkill = 1 }
local SETS = { 40, 300 }
calcs.initEnv = function(b, mode, override, spec)
    inits = inits + 1
    local summon = { socketGroup = group, minion = { minionData = { skillList = { "Unknown", "Walk", "Command" } } },
        activeEffect = { grantedEffect = { id = "Djinn" }, srcInstance = gem } }
    local list = { skill(mainGroup, "Slam"), summon }
    return bridge.ownInit(mode, override, spec, { mode = mode, player = { activeSkillList = list, mainSkill = list[1] } }, "P", "E", "M")
end
local plain = calcs.perform
calcs.perform = function(env)
    env.minion = env.player.mainSkill.minion
    if env.minion then  -- (the skill and the stat set the gem has chosen, as CalcActiveSkill createMinionSkills reads them)
        local set = ((gem.skillMinionSkillStatSetIndexLookup or { }).Djinn or { })[gem.skillMinionSkill] or 1
        env.minion.output = { AverageDamage = gem.skillMinionSkill == 2 and SETS[set] or 7, Cooldown = 5 }
    end
    return plain(env)
end
send({ { name = "AddedDjinn", fn = "added", value = 60000, args = { fixed = 600, own = {
    at = { { 2, "Djinn@Command#1", "AverageDamage", 40 }, { 2, "Djinn@Command#2", "AverageDamage", 300 } },
    terms = { { 0.9, { { 2, 1 } } }, { 0.02, { { 1, 1 } } } } } } } })
recalc()
"""


def test_u182_a_minions_command_moves_though_its_gem_has_another_skill_chosen():
    # its second stat set's hit doubled: 0.9 of the damage x2. The first set's 2% isn't worth a calculation: it stays. One more calculation a
    # what-if, the gem's own choice put back, and the committed build reads what the what-if did
    got = _bridge_says(DJINN + """
        local rest = whatif() SETS = { 80, 600 } local b = performs local hit = whatif() local took = performs - b
        local out = recalc() bridge.own.now = bridge.own.committed
        return tostring(rest), tostring(hit), tostring(took), tostring(DERIVED.added(out, derivedInputs[1].args) / 100),
            tostring(gem.skillMinionSkill), tostring(gem.skillMinionSkillStatSetIndexLookup == nil and 1 or 0),
            tostring(#bridge.ownShare().follow)""")
    assert got == pytest.approx([600, 600 * 1.9, 3, 600 * 1.9, 1, 1, 1])


def test_u182_a_builds_state_reads_a_traced_number_as_its_number():
    # (POE2T38721: rest_skip's fingerprint wrote out how every traced number was worked out, over 1 GB in one resolve)
    from builder.search import rest_skip, traced

    row = traced.rows({"rates": [{"index": 1, "skillId": "A", "totalDPS": 5.0}]}, {})["rates"][0]
    dps = row["totalDPS"] * 3 + 1
    assert isinstance(dps, traced.Traced) and rest_skip._digest({"dps": [dps]}) == rest_skip._digest({"dps": [16.0]})


def test_u182_a_minions_reading_names_the_summon_the_skill_and_the_stat_set():
    from builder.search import models, traced

    answer = {"summon": "SummonDjinnPlayer", "statSet": 2, "AverageDamage": 300.0, "Cooldown": 5.0, "baseDPS": 10.0, "ImpaleEffectInc": 20.0, "level": 40}
    got = traced.minion(dict(answer), {"index": 4, "active": 1, "skill": "KnifeThrow", "statSet": 2})
    own = models.added_input("Djinn", got["AverageDamage"] / got["Cooldown"] - got["baseDPS"] / 10)["args"]["own"]
    assert [x[:3] for x in own["at"]] == [[4, "SummonDjinnPlayer", "Minion.TotalDPS"], [4, "SummonDjinnPlayer@KnifeThrow#2", "AverageDamage"],
                                          [4, "SummonDjinnPlayer@KnifeThrow#2", "Cooldown"]]
    assert got["ImpaleEffectInc"].__class__ is float and got["level"] == 40
    for other in ({"index": 4, "skill": "KnifeThrow", "attack": True}, {"skill": "KnifeThrow"}):
        assert traced.minion(dict(answer), other)["AverageDamage"].__class__ is float


def test_u182_the_swarm_and_the_explosion_say_whose_damage_they_are():
    # Queen's Procession beside Gloomform, as the models work it out: the swarm's own row, the explosion's, and the main skill it stands in for
    from builder.search import traced

    swarm = traced.rows({"rates": [{"index": 3, "skillId": "Swarm", "TotalDPS": 60_000.0, "speed": 1.2, "cooldown": 0.4}]}, {})["rates"][0]
    boom = traced.rows({"rates": [{"index": 5, "skillId": "Boom", "TotalDPS": 9000.0, "speed": 0.9}]}, {})["rates"][0]
    stats = traced.output({"CombinedDPS": 1500.0, "Armour": 2500, "StunThreshold": 9000.0, "PhysicalDamageReductionMax": 90})
    rows = models.queens_procession_model(93, stats, stats["CombinedDPS"], pob_row={**swarm, "gemLevel": 20},
                                          blast=(models.number(boom["TotalDPS"]) / models.number(boom["speed"]), ()))
    added = rows[0]["added"]
    own = traced.followed(added)
    assert added > 0 and {(g, s, f) for g, s, f, _ in own["at"]} == {
        (0, "", "Armour"), (0, "", "CombinedDPS"), (0, "", "StunThreshold"), (3, "Swarm", "Cooldown"), (3, "Swarm", "Speed"), (3, "Swarm", "TotalDPS"), (5, "Boom", "Speed"), (5, "Boom", "TotalDPS")}
    assert sum(share for share, _ in own["terms"]) == pytest.approx(1.0, abs=2e-3)  # (all of it follows something)


def _moved(added, **now):
    """`added` with these readings changed, by the engine's own sum (bridge.ownRatio): {field: x}."""
    from builder.search import traced

    own = traced.followed(added)
    out = 1.0
    for share, factors in own["terms"]:
        x = 1.0
        for n, power in factors:
            x *= now.get(own["at"][n - 1][2], 1.0) ** power
        out += share * (x - 1)
    return float(added) * out


def test_u182_the_swarm_follows_the_armour_that_lengthens_a_sprint():
    from builder.search import traced

    def swarm(armour, threshold=9000.0):
        stats = traced.output({"CombinedDPS": 1500.0, "Armour": armour, "StunThreshold": threshold, "PhysicalDamageReductionMax": 90})
        return models.queens_procession_model(93, stats, stats["CombinedDPS"], pob_row={"TotalDPS": 60_000.0, "speed": 1.2, "cooldown": 0.4,
                                                                                        "gemLevel": 20})[0]["added"]
    plain = models.queens_procession_model(93, {"CombinedDPS": 1500.0, "Armour": 2500, "StunThreshold": 9000.0, "PhysicalDamageReductionMax": 90},
                                           1500.0, pob_row={"TotalDPS": 60_000.0, "speed": 1.2, "cooldown": 0.4, "gemLevel": 20})[0]["added"]
    base = swarm(2500)
    assert float(base) == plain  # (the numbers themselves don't change)
    # a fifth more Armour or Stun Threshold: what a what-if reads, against the model asked again (it counts whole hits: within 2%)
    for x, more in ((_moved(base, Armour=1.2), swarm(3000)), (_moved(base, StunThreshold=1.2), swarm(2500, 10_800.0))):
        assert more > base * 1.03 and x == pytest.approx(float(more), rel=0.02), (float(base), x, float(more))


def test_u182_a_stat_sets_reading_moves_with_the_skill_it_belongs_to():
    from builder.search import models, traced

    answer = {"sets": [{"index": 1, "label": "Slam", "TotalDPS": 100.0}, {"index": 2, "label": "Aftershock", "TotalDPS": 40.0, "Speed": 2.0, "flatAverage": 20.0}],
              "chosen": "Slam", "skill": "SlamPlayer"}
    sets = traced.sets(answer, {"index": 3, "active": 1})["sets"]
    assert sets[1]["label"] == "Aftershock" and sets[1]["index"].__class__ is int and sets[1]["TotalDPS"] == 40.0
    own = models.added_input("Aftershock", sets[1]["TotalDPS"] / sets[1]["Speed"] * 3)["args"]["own"]
    assert [x[:3] for x in own["at"]] == [[3, "SlamPlayer", "Speed"], [3, "SlamPlayer", "TotalDPS"]]
    assert own["terms"] == [[1.0, [[1, -1.0], [2, 1.0]]]]
    assert models.added_input("Aftershock", sets[1]["flatAverage"] * 3)["args"]["own"]["at"][0][:3] == [3, "SlamPlayer", "AverageDamage"]
    plain = {"sets": [{"index": 1, "label": "Slam", "TotalDPS": 100.0}]}  # (an answer that doesn't say whose: as before)
    assert traced.sets(plain, {"index": 3})["sets"][0]["TotalDPS"].__class__ is float


def test_u182_supports_are_ranked_by_what_the_what_ifs_read_once_the_added_source_follows_the_group():
    from builder.search import gems, roles, traced

    mod = models.added_input("Swarm", _swarm_row()["TotalDPS"] * 3)  # (group 3's)
    assert traced.groups([mod, {"kind": "Line", "line": "x"}, models.added_input("Plain", 5.0)]) == {3}
    asked = []

    def gem_deltas(cases):
        asked.append([c["gem"] for c in cases])
        return [({"Rage I": 1.0, "Rapid Attacks I": 1.02, "Heft": 1.31}[c["gem"]], {}) for c in cases]
    build = SimpleNamespace(score=1.0, gem_deltas=gem_deltas, queens_swarm={"hit": 1.0}, call=lambda *a, **k: pytest.fail("asked twice"))
    g = SimpleNamespace(build=build, assumptions=SimpleNamespace(mods=[mod]))
    for name in ("own_followed", "own_rises"):
        setattr(g, name, getattr(gems.Gems, name).__get__(g))
    group = {"index": 3, "gems": [{"name": QP}]}
    cases = [{"group": 3, "slot": 2, "gem": x} for x in ("Rage I", "Rapid Attacks I", "Heft")]
    assert g.own_rises(group, cases) == pytest.approx([0.0, 0.02, 0.31]) and len(asked) == 1
    assert g.own_followed(group) and not g.own_followed({**group, "index": 4})
    # any other skill whose damage a model adds is ranked as a damage skill, not as a buff
    g._role_gems = lambda: {}
    other = {"index": 3, "gems": [{"name": "Herald of Thunder"}]}
    build.objective = SimpleNamespace(press_scales=None)
    assert gems.Gems.light_role(g, other) == roles.DAMAGE and gems.Gems.light_role(g, {**other, "index": 4}) != roles.DAMAGE


def _slam_group(active=1, own="Furious Slam"):
    def skill(name, **more):
        return {"name": name, "parts": [], "statSets": [], "noDamageSets": [], **more}

    return {"index": 1, "main": True, "mainActiveSkill": active, "gems": [{"name": own}, {"name": "Armour Implosion", "support": True}],
            "skills": [skill(own), skill("Implosion", fromSupport=True)]}


class _Slams:
    """A build that can't pay its Furious Slam: 14,302 DPS and Mana short with it calculated, 8,238 and nothing short with Implosion."""

    def __init__(self, group):
        self.group, self.stats, self.tried = group, {}, []
        self.objective = SimpleNamespace(full=True, choice_key=lambda stats: (True, 0.0, 4.9 if self.group["mainActiveSkill"] == 2 else -7.2),
                                         dps=lambda stats: 0.0)

    def main_group(self):
        return self.group

    def set_group(self, **change):
        self.tried.append(change["mainActiveSkill"])
        self.group["mainActiveSkill"] = change["mainActiveSkill"]


def _choice(group, types):
    from builder.search.gems import Gems

    gems = Gems.__new__(Gems)
    gems.build, gems.settle, gems.conditions, gems.assumptions = _Slams(group), None, None, None
    gems.ctx = SimpleNamespace(skill_types=lambda name: types.get(name, []), request=None)
    gems._choose_active_skill(settle=False)
    return gems.build


def test_u194_the_skill_you_press_is_the_one_calculated_not_the_one_its_support_triggers():
    types = {"Furious Slam": ["Attack", "Melee", "Slam"], "Implosion": ["Attack", "Triggered"], "Scold": ["Warcry"]}
    assert _choice(_slam_group(1), types).group["mainActiveSkill"] == 1
    assert _choice(_slam_group(2), types).group["mainActiveSkill"] == 1  # (a build that arrives with Implosion calculated goes back)
    # a gem that deals no damage of its own leaves the choice free: the support's skill is all its damage
    assert _choice(_slam_group(1, own="Scold"), types).group["mainActiveSkill"] == 2


def test_u204_a_main_the_starting_mana_pays_a_millionth_of_counts_as_unpaid():
    from builder.search import assumptions

    held = assumptions.PAYABLE_HELD
    assert max(9.7e-7, 1.14e-6) < held / 100 and f"{held * 0.99:.3f}" == "0.000" and f"{held * 1.01:.3f}" == "0.001"


def test_u205_the_bosss_drain_on_mana_follows_a_what_ifs_income():
    """Where the boss's hits take the Mana as it comes in, a support's extra Mana is taken too: only what the casts get between hits
    counts (POE2T38740: Clarity I read +6.0 on a build it moved by nothing, and stopped every support after it)."""
    from builder.search import objective, recovery

    cost, hits, income, per_hit = 40.0, 3.0, 30.0, 400.0  # (a hit takes far more than the pool ever holds between two)
    charged, bound = recovery.mom_cost_drain(hits * per_hit, income, cost, hits)
    assert bound and charged > 0.9 * income  # (nearly all of it: the casts keep under a tenth)
    key = f"{objective.COST_CAP_DRAIN}:Mana"
    flow = dict(zip(objective.DRAIN_FLOW, (income, hits * per_hit, income, cost, hits, 0.0, 0.0, 0.0)))
    rest = {"ManaPerSecondCost": 60.0, "ManaRegenRecovery": income, key: charged, **{f"{key}:{k}": v for k, v in flow.items()}}
    more = {**rest, "ManaRegenRecovery": income + 9.0}
    assert objective.sustain(rest)[0] == (income - charged) / 60.0  # (at rest: the cap's own drain, to the digit)
    share = objective.sustain(more)[0]
    assert abs(share - recovery.mom_cast_mana(income + 9.0, cost, hits, per_hit) / 60.0) < 1e-9
    frozen = objective.sustain({k: v for k, v in more.items() if not k.startswith(key + ":")})[0]
    assert frozen > objective.SUSTAIN_FLOOR > share  # (before: the 9 whole, over the floor)
    # hits that take a fixed amount whatever comes in (a small part of the income): the extra Mana is the casts', as before
    small = recovery.mom_cost_drain(3.0, 300.0, cost, hits)
    flow.update(read=300.0, income=300.0, drain=3.0)
    rest = {"ManaPerSecondCost": 600.0, "ManaRegenRecovery": 300.0, key: small[0], **{f"{key}:{k}": v for k, v in flow.items()}}
    assert abs(objective.sustain({**rest, "ManaRegenRecovery": 330.0})[0] - (330.0 - 3.0) / 600.0) < 1e-3


def test_u205_the_drains_inputs_are_published_and_carried():
    from types import SimpleNamespace

    from builder.search import inner, objective, state

    made = (30.0, 600.0, 30.0, 40.0, 1.5, 0.0, 0.0, 0.0)
    fake = SimpleNamespace(cost_cap_drain={"Mana": 29.0, "Life": 0.0}, cost_cap_drain_flow={"Mana": made}, equipped={}, recovery_sources={},
                           extra_stats={}, boss_stats={})
    out = state.Build.added_stats(fake)
    assert tuple(out[f"{objective.COST_CAP_DRAIN}:Mana:{k}"] for k in objective.DRAIN_FLOW) == made
    assert "cost_cap_drain_flow" in inner.Search.BUILD_FIELDS


# --- U208 / U209: a skill that a required passive or item grants is asked for --------------------------------------------------------


def _pair_screen(monkeypatch, ranks, own=None, require=None, **sizes):
    """The open screen over the gloom swarm's request (Devotion to the King + Gloomform), answered with `ranks` ({skill: rank})."""
    from builder.request.schema import BuildRequest
    from builder.search import run as run_module

    request = BuildRequest(name="pair", level=93, class_name="Huntress", ascendancies=["Ritualist"],
                           require=require or {"passives": ["Devotion to the King"], "uniques": ["Gloomform"]})
    made, seen = run_module.Run(request, seconds=60.0, workers=1), []

    class Pool:
        def run_tasks(self, tasks, should_cancel=None, on_progress=None, on_result=None):
            out = []
            for _, args in tasks:
                seen.extend(s["main_skill"] for s in args["skeletons"])
                out.append([{"skeleton": s, "dps": (own or ranks).get(s["main_skill"], 0.0), "rank": ranks.get(s["main_skill"], 0.0)}
                            for s in args["skeletons"]])
            return out

    monkeypatch.setattr(made, "warm_workers", lambda pool, purpose="": None)
    made.skeletons(Pool())
    return made, seen


def _rules_with_the_pair():
    from builder.data import GameData
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload

    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
    ctx = Context(make_payload(BuildRequest(name="p", level=93, class_name="Huntress", ascendancies=["Ritualist"])))
    if "Queen's Procession" not in ctx.granted_by:
        pytest.skip("a 0.5 tree: no Devotion to the King")


def test_u208_a_skill_that_a_required_passive_grants_is_tried_as_the_central_skill(monkeypatch):
    """POE2T38743: 25 of 740 setups screened, none the swarm's; the build went to Ravenous Swarm and did 23 DPS with what was asked for."""
    from builder.search import run as run_module

    _rules_with_the_pair()
    monkeypatch.setattr(run_module, "SHORTLIST_SKILLS", 1)
    made, seen = _pair_screen(monkeypatch, {"Queen's Procession": 5.0, "Arc": 900.0})
    first = next(i for i, n in enumerate(seen) if n != "Queen's Procession")
    assert first > 0 and set(seen[:first]) == {"Queen's Procession"}  # (first in the screen's order)
    assert made.payload["screen_shortlist"] == ["Arc", "Queen's Procession"]
    assert any(n.startswith("Queen's Procession (which your required Devotion to the King grants) is also searched") for n in made.notes)
    assert made.payload["screen_required"] == []  # (no skill was required by name: an import's own starts are left as they were)
    # one that deals no damage of its own (a buff: its setup reads what the rest deals) isn't added
    made, _ = _pair_screen(monkeypatch, {"Queen's Procession": 5.0, "Arc": 900.0}, own={"Arc": 900.0})
    assert made.payload["screen_shortlist"] == ["Arc"]
    # nothing required grants it: one draw among the others, as before
    made, seen = _pair_screen(monkeypatch, {"Queen's Procession": 5.0, "Arc": 900.0}, require={"uniques": ["Gloomform"]})
    assert made.payload["screen_shortlist"] == ["Arc"] and seen[0] != "Queen's Procession"


def test_u209_shadow_illusion_is_not_offered_as_the_main_skill(monkeypatch):
    """Path of Building fires its explosion on every cooldown; the models count the real ones beside any main skill (POE2T38745: 564 + 346)."""
    _rules_with_the_pair()
    made, seen = _pair_screen(monkeypatch, {"Shadow Illusion": 900.0, "Arc": 90.0})
    assert "Shadow Illusion" not in seen and "Queen's Procession" in seen


# --- AUDIT112's A67-652 to A67-654 ----------------------------------------------------------------------------------------------------


def test_a67_652_a_what_if_reads_the_base_hit_as_the_resolve_does():
    """A Pact is scaled by its AverageDamage over BaseHitAvg, a sum of setRates' own: left out of a what-if, only the upper half moved
    ("+60 to Intelligence" on a 237 DPS build: 1,320 at a look, 253 settled)."""
    got = _bridge_says("""
        local output = { AverageDamage = 300, ChaosMinBase = 80, ChaosMaxBase = 120, FireMinBase = 10, FireMaxBase = 30 }
        local pick = bridge.ownPick(output, { "AverageDamage", "BaseHitAvg" })
        local none = bridge.ownPick({ AverageDamage = 5 }, { "AverageDamage", "BaseHitAvg" })
        return tostring(pick.AverageDamage), tostring(pick.BaseHitAvg), tostring(none.BaseHitAvg == nil and 1 or 0),
            tostring(bridge.ownPick(output, { "AverageDamage" }).BaseHitAvg == nil and 1 or 0)""")
    assert got == [300, 120, 1, 1]


def test_a67_653_a_sets_damage_with_a_gain_moves_as_the_set():
    from builder.search import models, traced

    answer = {"sets": [{"index": 1, "label": "Wave", "AverageDamage": 100.0, "gainAs": {"Fire": 150.0}}], "chosen": "Wave", "skill": "ForgePlayer"}
    wave = traced.sets(answer, {"index": 2})["sets"][0]
    own = models.added_input("Wave", (wave["gainAs"]["Fire"] - wave["AverageDamage"]) * 2)["args"]["own"]
    assert {tuple(x[:3]) for x in own["at"]} == {(2, "ForgePlayer", "AverageDamage")} and sum(share for share, _ in own["terms"]) == pytest.approx(1.0)
