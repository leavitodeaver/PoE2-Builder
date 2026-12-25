"""(MISSING11) Gloomform's explosions while you Sprint: only the Minion deaths that go on without your button set it off (A67-622), the
side skills you press stop too (A67-623), and each explosion Extracts an Impale (A67-624)."""

import math
from types import SimpleNamespace

import pytest

from builder.search import assumptions, conditions, missing6, models, packs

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
        for name in ("own_rises", "own_trials", "cooldown_recovery", "light_role", "role_ranked", "_role_gems", "weakest_slot"):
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


# --- U193: a required ascendancy passive from the start of a line ----------------------------------------------------------------


class _Ascending:
    """A build whose ascendancy is `held`; a what-if is worth `worth` of the nodes it adds."""

    def __init__(self, held=(), points=8, worth=None):
        self.held, self.points, self.worth, self.asked, self.added = set(held), points, worth or {}, [], []

    def call(self, method, **kwargs):
        return {"facts": {"ascendClassName": "Ritualist", "className": "Huntress", "passives": [{"id": i} for i in self.held]},
                "pointBudget": {"ascendancy": self.points}, "freeNodes": {"ids": []}}[method]

    def node_deltas(self, cases):
        self.asked.append(cases)
        return [(sum(self.worth.get(i, 0.0) for i in c["add"]), {}) for c in cases]

    def allocate(self, add=(), remove=(), attribute=1):
        assert not remove and not self.held & set(add)
        self.held |= set(add)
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


def test_both_setups_take_it():
    import inspect

    from builder.search import inner

    for setup in (inner.Search.setup, inner.Search.setup_seed):
        src = inspect.getsource(setup)
        assert src.index("allocate_required(") < src.index("allocate_required_ascendancy(") < src.rindex("self.resolve()")
