"""MECHD31 (9 Dec): AUDIT66 A66-92 and the manager's ruling 22:43: every Command press a model reads charged to the
player's time; A66-93; A66-100."""
import math

import pytest

from builder.search import models


def test_twelve_minions_extra_presses_cost_the_player_main_skill_its_time(monkeypatch):
    """Twelve Brutes on an 8 s cooldown (3 s at 1.0): 1.0 Roars a second of a 1 s Command (test_mechd28's case), all
    the player's time, charged to a player main skill (a "DPS" MORE of -100 with the ledger's time key); one Brute: one
    Roar every 8 s, 12.5% (the manager's ruling 22:43: the one a cooldown too); each Command a press on record."""
    twelve = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 12, "persistent": True})
    main = models.Skill("Fireball", group=1)
    if hasattr(models, "COMMANDS_1_0"):
        monkeypatch.setenv("POE2_RULES", "1.0")
        assert models.command_press_time([twelve, main], main, general=False)[0][0]["value"] == pytest.approx(-100.0, abs=1e-3)
    monkeypatch.setenv("POE2_RULES", "0.5")
    mods, notes, presses = models.command_press_time([twelve, main], main, general=False)
    assert len(mods) == 1
    assert mods[0][models.PLAYER_TIME_KEY] and mods[0]["value"] == pytest.approx(-100.0, abs=1e-3)
    assert presses["Command: Skeletal Brute"][0] == pytest.approx(1.0)
    assert "A66-92" in notes[0]["basis"]
    one = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 1, "persistent": True})
    mods, _, presses = models.command_press_time([one, main], main, general=False)
    # (the manager's ruling 22:43: the one a cooldown is charged too: one Roar every 8 s of a 1 s Command)
    assert mods[0]["value"] == pytest.approx(-100 / 8, abs=1e-3) and presses["Command: Skeletal Brute"][0] == pytest.approx(1 / 8)
    # (a minion main: the ledger's marker taken by no model, TIME2's minion-main rule)
    minion_main = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 12, "persistent": True})
    mods, _, _ = models.command_press_time([minion_main], minion_main, general=False)
    assert mods[0].get(models.TIME_DEDUCTED) and mods[0].get(models.TIME_TAKEN) is False
    assert mods[0][models.PLAYER_TIME_SHARE] == pytest.approx(1.0)


def test_command_readers_share_one_budget_and_self_charged_commands_are_skipped(monkeypatch):
    """(0.5's Command cooldowns.) Brutes + Storm Mages over 100% of the player's time: one fit across Shattering Roar and command_uses; the extra
    time charged is the room left after the one-a-cooldown presses. Frost Mages' extra presses only when a command_uses
    reader is on; a Sniper whose own model charges its presses is skipped."""
    twelve = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 12, "persistent": True})
    mages = models.Skill("Skeletal Storm Mage Minion", group=4, summon={"limit": 3, "persistent": True})
    main = models.Skill("Fireball", group=1)
    monkeypatch.setenv("POE2_RULES", "0.5")
    fit = models.command_fit([twelve, mages])
    base = 1 / 8 + 2.0 / models.DEATH_STORM_COOLDOWN
    assert 0 < fit < 1
    mods, _, _ = models.command_press_time([twelve, mages, main], main, general=True)
    assert -mods[0]["value"] / 100 == pytest.approx(1.0)  # (the whole budget: the presses fill your time)
    up, how = models.shattering_roar([twelve, mages], main, {})
    assert up == pytest.approx(min(1.0, 4.0 * (1 / 8 + (1.0 - 1 / 8) * fit)))
    frost = models.Skill("Skeletal Frost Mage Minion", group=5, summon={"limit": 6, "persistent": True})
    # (MECHD32) Ice Armour is read alone (MECHB112's survival reader): charged with no reader on, Ice Bomb not pressed
    alone_mods, _, alone_presses = models.command_press_time([frost, main], main, general=False)
    assert alone_mods and set(alone_presses) == {"Command: Skeletal Frost Mage"}
    assert "Ice Armour" in alone_presses["Command: Skeletal Frost Mage"][1]
    both_mods, _, both_presses = models.command_press_time([frost, main], main, general=True)
    assert -both_mods[0]["value"] > -alone_mods[0]["value"]
    assert set(both_presses) == {"Command: Skeletal Frost Mage", "Command: Skeletal Frost Mage (Ice Armour)"}
    sniper = models.Skill("Skeletal Sniper Minion", group=6, summon={"limit": 6, "persistent": True})
    assert models.command_press_time([sniper, main], main, general=True,
                                     pressed={"Command: Skeletal Sniper": (0.8, "")})[0] == []
    assert models.command_press_time([sniper, main], main, general=True)[0]


def test_the_rows_charge_nothing(monkeypatch):
    """POE2_COMMAND_TIME=0: no charge (the reading before)."""
    twelve = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 12, "persistent": True})
    main = models.Skill("Fireball", group=1)
    monkeypatch.setattr(models, "COMMAND_TIME", False)
    assert models.command_press_time([twelve, main], main, general=False)[0] == []


def test_the_rods_1_0_default_is_not_added_twice_once_pobs_data_carries_it(monkeypatch):
    """A66-93: the gem's own stat above its quality's 0.5 a point means PoB's data carries line 888's default: ROD_GAIN_10
    is not added (PoB's Buff, cut to the Rod's share, gives it); quality alone (PoB 0.5's data) keeps it."""
    assert models.rod_data_default({models.ROD_STAT: 10}, 20) == 0
    assert models.rod_data_default({}, 0) == 0
    assert models.rod_data_default({models.ROD_STAT: 30}, 20) == pytest.approx(20)
    ea = models.Skill("Electrocuting Arrow", attack=True, cast_time=0.8)
    none = {"Speed": 2.0, "HitChance": 100, "ElectrocuteBuildupAvg": 0}
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert [m["name"] for m in models.rod_model([ea], none, ea)[0]] == ["DamageGainAsLightning"]
    mods, notes = models.rod_model([ea], none, ea, data_default=20)
    assert mods == [] and "not added again" in notes[0]["basis"]


def test_the_bosss_poison_and_your_reflected_poison_combine_as_independent():
    """A66-100: two inflicters of one kind: rho summed (u = 1 - (1 - u1)(1 - u2)), the starts summed, each at its own
    length; two lines of one inflicter: the larger, as before."""
    import math

    from builder.search import boss_hits

    notes = [{"label": "boss", boss_hits.DOT_UPTIME_KEY: ("Poison", 0.3, 2.0)},
             {"label": "you", boss_hits.DOT_UPTIME_KEY: ("Poison", 0.5, 3.0), boss_hits.DOT_SOURCE_KEY: "you"}]
    got = boss_hits.pop_dot_uptimes(notes)
    r1, r2 = -math.log(0.7), -math.log(0.5)
    assert got["Poison"][0] == pytest.approx(1 - 0.7 * 0.5)
    assert got["Poison"][1] == pytest.approx((r1 + r2) / (r1 / 2.0 + r2 / 3.0))
    assert all(boss_hits.DOT_SOURCE_KEY not in n and boss_hits.DOT_UPTIME_KEY not in n for n in notes)
    same = [{"label": "a", boss_hits.DOT_UPTIME_KEY: ("Poison", 0.3, 2.0)},
            {"label": "b", boss_hits.DOT_UPTIME_KEY: ("Poison", 0.5, 2.0)}]
    assert boss_hits.pop_dot_uptimes(same) == {"Poison": (0.5, 2.0)}


def test_every_command_press_is_charged_and_own_models_one_a_cooldown_is_not_twice(monkeypatch):
    """The manager's ruling (9 Dec 22:43): every press a model reads is charged, the one a cooldown too. 0.5: a Brute
    (8 s), a Reaver (4 s) and a Storm Mage (5 s, its 2 s Command) with a Puppet Master reader: 1/8 + 1/4 + 2/5 of your
    time; 1.0 (3 s Roar, where merged): 1/3 + 1/4 + 2/5 = 98%. A Mist Raven whose Mirror Breaker model charges its one a
    cooldown (`own`): nothing more; without that model: its 1/12 charged here. POE2_COMMAND_TIME=0: nothing."""
    kinds = [models.Skill(f"{n} Minion", group=g, summon={"limit": 1, "persistent": True})
             for g, n in ((3, "Skeletal Brute"), (4, "Skeletal Reaver"), (5, "Skeletal Storm Mage"))]
    main = models.Skill("Fireball", group=1)
    monkeypatch.setenv("POE2_RULES", "0.5")
    mods, notes, _ = models.command_press_time(kinds + [main], main, general=True)
    assert mods[0]["value"] == pytest.approx(-100 * (1 / 8 + 1 / 4 + 2 / 5), abs=1e-3) and "22:43" in notes[0]["basis"]
    if hasattr(models, "COMMANDS_1_0"):
        monkeypatch.setenv("POE2_RULES", "1.0")
        mods, _, _ = models.command_press_time(kinds + [main], main, general=True)
        assert mods[0]["value"] == pytest.approx(-100 * (1 / 3 + 1 / 4 + 2 / 5), abs=1e-3)
        monkeypatch.setenv("POE2_RULES", "0.5")
    raven = models.Skill("Mist Raven", group=6, summon={"limit": 1, "persistent": True})
    assert models.command_press_time([raven, main], main, general=True, own={"Mist Raven"})[0] == []
    assert models.command_press_time([raven, main], main, general=True)[0][0]["value"] == pytest.approx(-100 / 12, abs=1e-3)
    assert models.command_press_time([raven, main], main, general=False)[0] == []  # (no reader: not pressed for it)


def test_each_pressed_command_is_a_button():
    """R102-49 (HIGH): every minion Command is its own skill-bar slot: player_buttons counts each pressed Command
    ("pressedCommands"), gem minions too, once (not twice beside an item group's same-named skill); gems.pressed_commands
    takes "Command: <minion>" and djinn Commands at a rate above 0 from build.item_presses."""
    from types import SimpleNamespace

    from builder.request.constraints import player_buttons
    from builder.search import gems

    facts = {"skillGroups": [{"enabled": True, "fromItem": False, "gems": [
        {"name": "Fireball", "enabled": True, "support": False, "skillTypes": ["Spell"]}]}],
        "pressedCommands": ["Command: Skeletal Brute", "Command: Skeletal Reaver", "Command: Skeletal Brute"]}
    assert player_buttons(facts) == ["Fireball", "Command: Skeletal Brute", "Command: Skeletal Reaver"]
    build = SimpleNamespace(**{models.ITEM_PRESSES: {"Command: Skeletal Brute": (0.125, ""), "Raise Shield": (1.0, ""),
                                                     "Command: Skeletal Reaver": (0.0, ""),
                                                     models.DJINN_COMMANDS[0].name: (0.2, "")}})
    assert gems.pressed_commands(build) == sorted(["Command: Skeletal Brute", models.DJINN_COMMANDS[0].name])


def test_a_chosen_command_rate_reaches_every_reader(monkeypatch):
    """(B) the search's chosen rate (summon pressRate, presses a second for the kind): 0 = not pressed (no Roar, no
    Death Storm, no charge, no button); a rate below the most is pressed at it; Enrage's per-Reaver period shares it."""
    monkeypatch.setenv("POE2_RULES", "0.5")
    main = models.Skill("Fireball", group=1)
    off = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 2, "persistent": True, "pressRate": 0.0})
    assert models.shattering_roar([off], main, {})[0] == 0
    mods, _, presses = models.command_press_time([off, main], main, general=False)
    assert mods == [] and presses == {}
    half = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 2, "persistent": True, "pressRate": 0.1})
    mods, _, presses = models.command_press_time([half, main], main, general=False)
    assert presses["Command: Skeletal Brute"][0] == pytest.approx(0.1) and mods[0]["value"] == pytest.approx(-10.0)
    reavers = models.Skill("Skeletal Reaver Minion", group=4, summon={"limit": 2, "persistent": True, "pressRate": 0.25})
    assert models.minion_command_every(reavers, 4.0, 1.0) == pytest.approx(8.0)  # (2 Reavers share 0.25/s: each 8 s)
    assert models.minion_command_every(models.Skill("R", summon={"limit": 2}), 4.0, 1.0) == pytest.approx(4.0)
    # (the read kinds don't move with the chosen rate: a 0 rate is still a choice, not a new build key)
    assert models.command_readable([off, main], main, False) == {models.SKELETAL_BRUTE}


def test_command_round_keeps_the_best_rate_ties_to_fewer_presses():
    """(B) Search.command_round: never / at cooldown / half, then a quarter step beside the best, each scored for real
    (here a stand-in score); the best kept, a gain under DEMISE_TIE of the value (log1p of it on the log score) a tie
    that goes to fewer presses; once per build key."""
    import math
    from types import SimpleNamespace

    from builder.search.inner import Search

    def run(value_of) -> dict:
        state = {"key": ("k",), "most": {"Skeletal Brute": 0.2}, "rates": {}, "trials": {}, "chosen_key": None, "memo": {}}
        build = SimpleNamespace(score=0.0, stats={}, objective=SimpleNamespace(dps=lambda stats: 0.0))

        def rescore():
            rate = state["rates"]["Skeletal Brute"]
            build.score = math.log1p(value_of(0.2 if rate is None else rate)) - 100.0  # (a negative score, as penalties make)
            return build.score

        fake = SimpleNamespace(assumptions=SimpleNamespace(commands=state), build=build, _rescore=rescore,
                               _guarded_rest=lambda label="", passes=None: (rescore(), 0.0))
        Search.command_round(fake, float("inf"))
        assert state["chosen_key"] == ("k",) and ("k",) in state["memo"]
        assert Search.command_round(fake, float("inf")) is False  # (chosen for this key already)
        return state

    peak = run(lambda r: 100.0 + 600 * r - 2000 * r * r)  # (best at 0.2 x 0.75 = 0.15 among the trials)
    assert peak["rates"]["Skeletal Brute"] == pytest.approx(0.15)
    assert sorted(round(x, 9) for x in peak["trials"]["Skeletal Brute"]) == [0.0, 0.05, 0.1, 0.15, 0.2]
    assert run(lambda r: 100.0 + 10 * r)["rates"]["Skeletal Brute"] == pytest.approx(0.15)  # (within 0.5% of the top)
    assert run(lambda r: 100.0 + 40 * r)["rates"]["Skeletal Brute"] is None  # (+8% at cooldown: kept, None)
    assert run(lambda r: 100.0 + 2 * r)["rates"]["Skeletal Brute"] == 0.0  # (+0.4%: a tie, fewer presses)


def test_command_round_settles_archon_builds_to_rest_before_each_try(monkeypatch):
    """(the manager 23:25) each try is read through Search._guarded_rest (settled to rest). (MECHD32) every build's tries
    are rested (the conditions follow a try a settle behind), Archon of Undeath or not, with no reference rest between
    tries (the manager 00:54); POE2_SEARCH_COMMAND_REST=0: one settle."""
    from types import SimpleNamespace

    from builder.search import inner
    from builder.search.inner import Search

    def run(notes) -> tuple[int, int]:
        state = {"key": ("k",), "most": {"Skeletal Brute": 0.2}, "rates": {}, "trials": {}, "chosen_key": None, "memo": {}}
        build = SimpleNamespace(score=0.0, stats={}, objective=SimpleNamespace(dps=lambda stats: 0.0))
        calls = {"rest": 0, "one": 0}

        def value() -> float:
            rate = state["rates"]["Skeletal Brute"]
            return 1.0 + (0.2 if rate is None else rate)

        def rescore():
            calls["one"] += 1
            build.score = value()
            return build.score

        def rest(label="", passes=None):
            calls["rest"] += 1
            assert passes == 6
            build.score = value()
            return build.score, 10 * build.score

        fake = SimpleNamespace(assumptions=SimpleNamespace(commands=state, active=notes), build=build,
                               _rescore=rescore, _guarded_rest=rest)
        Search.command_round(fake, float("inf"))
        return calls["rest"], calls["one"]

    archon, single = run([{"label": "Archon of Undeath: 25% more Minion Damage at its share of the fight*"}])
    assert archon >= 4 and single == 0
    rested, single = run([])
    assert rested == archon and single == 0  # (MECHD32: every build rested alike; no reference rest since 00:54)
    monkeypatch.setattr(inner, "COMMAND_REST", False)
    rested, single = run([])
    assert rested == 0 and single >= 4


def test_a_command_the_time_limit_cut_stays_at_cooldown_is_said_and_goes_first_next_round():
    """AUDIT68 A67-53: past the deadline a kind isn't tried: it stays at its cooldown (rates unset), is listed in
    state["untried"] (a play-guide row says so), the build key isn't marked chosen, and the next round tries it first."""
    from types import SimpleNamespace

    from builder.search import inner
    from builder.search.inner import Search

    state = {"key": ("k",), "most": {"Skeletal Brute": 0.2, "Skeletal Reaver": 0.25}, "rates": {}, "trials": {},
             "chosen_key": None, "memo": {}}
    build = SimpleNamespace(score=0.0, stats={}, objective=SimpleNamespace(dps=lambda stats: 0.0))
    order = []

    def rescore():
        for k, v in state["rates"].items():
            if not order or order[-1] != k:
                order.append(k)
        build.score = 1.0
        return 1.0

    fake = SimpleNamespace(assumptions=SimpleNamespace(commands=state, active=[]), build=build, _rescore=rescore,
                           _guarded_rest=lambda label="", passes=None: (rescore(), 0.0))
    Search.command_round(fake, -1.0)  # (the deadline already past: nothing tried)
    assert state["untried"] == ["Skeletal Brute", "Skeletal Reaver"] and state["rates"] == {}
    assert state["chosen_key"] is None
    state["untried"] = ["Skeletal Reaver"]
    Search.command_round(fake, float("inf"))
    assert order[0] == "Skeletal Reaver" and state["chosen_key"] == ("k",) and state["untried"] == []
    assert inner.COMMAND_ROUND


def test_a_set_rate_reaches_pobs_skill_list_before_any_trial_is_stored():
    """(MECHD32) the chosen / tried rate's COMMAND_PRESS override goes on the minion skill whether or not the kind holds
    trials yet: during the first round (no trials stored) PoB's own skill list, which the conditions read (Shattering
    Roar's Intimidate), stayed at the cooldown rate while the models read the try's (POE2T16893: the 'two resting
    points' put on Archon of Undeath); no row until trials exist; None (at its cooldown): no override."""
    from types import SimpleNamespace

    from builder.search.assumptions import Assumptions

    brute = models.Skill("Skeletal Brute Minion", group=3, summon={"limit": 1, "persistent": True})
    state = {"rates": {"Skeletal Brute": 0.05}, "most": {"Skeletal Brute": 0.125}, "trials": {}}
    mods, notes = Assumptions.command_choice_rows(SimpleNamespace(commands=state), [brute])
    assert [(m["name"], m["value"], m["skill"]) for m in mods] == [(models.COMMAND_PRESS, 0.05, "Skeletal Brute Minion")]
    assert notes == []
    state["rates"]["Skeletal Brute"] = None
    assert Assumptions.command_choice_rows(SimpleNamespace(commands=state), [brute]) == ([], [])
    state.update(rates={"Skeletal Brute": 0.0}, trials={"Skeletal Brute": {0.0: 23.85, 0.125: 25.06}})
    mods, notes = Assumptions.command_choice_rows(SimpleNamespace(commands=state), [brute])
    assert mods[0]["value"] == 0.0 and notes[0]["confidence"] == "MEDIUM" and "0.0% apart" in notes[0]["basis"]


def test_the_wolfs_command_is_charged_its_1_s_player_command_not_the_4_s_howl(monkeypatch):
    """(MECHD32, AUDIT66 A66-106, an UNDERCOUNT of the fit) the Azmerian Wolf's Eternal Hunt press is the player's
    CommandPackleaderPlayer, 1 s (COMMAND_CAST); without a PLAYER_COMMAND_CAST row the charge took the minion's 4 s howl."""
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.PLAYER_COMMAND_CAST[models.AZMERIAN_WOLF] == models.COMMAND_CAST == 1.0
    main = models.Skill("Fireball", group=1)
    wolf = models.Skill("Azmerian Wolf", group=2, summon={"limit": 1, "persistent": True})
    mods, _, presses = models.command_press_time([wolf, main], main, general=True)
    rate = presses["Command: Azmerian Wolf"][0]
    assert rate == pytest.approx(1 / models.ETERNAL_HUNT_COOLDOWN)
    assert mods[0]["value"] == pytest.approx(-100 * rate * 1.0, abs=1e-3)  # (was -100 x rate x 4)


def test_eternal_hunts_note_carries_its_presses_for_the_button_record():
    """(MECHD32, AUDIT66 A66-107) eternal_hunt_model's note gives its presses a second ("uses"), which Assumptions writes
    as build.item_presses' "Command: Azmerian Wolf" (one button, R102-49); a net loss (not pressed): 0."""
    hunt = {"AverageHit": 1000.0, "Cooldown": 15.0}
    _, _, notes = models.eternal_hunt_model(hunt, 0.0, 0.0)
    assert notes[0]["uses"] == pytest.approx(1 / 15)
    _, _, notes = models.eternal_hunt_model(hunt, 1e9, 0.0)  # (the main's lost time outweighs the hunt)
    assert notes[0]["uses"] == 0.0


def test_the_kept_rate_re_rests_at_its_own_trys_value_without_a_reference_rest():
    """(MECHD32, the manager 00:54) a stand-in build whose DPS follows the press rate a settle behind (the conditions'
    lag) and whose rest is unique per rate: through Search._guarded_rest each try rests at its rate's value from any
    start, and the kept rate re-rests at exactly its try's value with no reference rest between tries."""
    from types import SimpleNamespace

    from builder.search.inner import Search

    state = {"key": ("k",), "most": {"Skeletal Brute": 0.2}, "rates": {}, "trials": {}, "chosen_key": None, "memo": {}}
    value = {0.0: 23.85, 0.05: 24.76, 0.1: 24.85, 0.15: 24.91, 0.2: 25.06}
    seen: list[float] = []
    build = SimpleNamespace(score=0.0, stats={"dps": 0.0}, objective=SimpleNamespace(
        dps=lambda stats: stats["dps"], score=lambda stats: math.log1p(stats["dps"]) - 100.0))

    def settle_read():
        rate = state["rates"].get("Skeletal Brute")
        seen.append(0.2 if rate is None else round(rate, 9))
        lag = seen[-2] if len(seen) >= 2 else seen[0]  # (what PoB's conditions read: a settle behind)
        build.stats["dps"] = 0.5 * value[seen[-1]] + 0.5 * value[lag]
        build.score = build.objective.score(build.stats)
        return build.score

    fake = SimpleNamespace(assumptions=SimpleNamespace(commands=state, active=[]), build=build, _settle_read=settle_read)
    fake._guarded_rest = lambda label="", passes=None: Search._guarded_rest(fake, label, passes)
    Search.command_round(fake, float("inf"))
    kept = state["rates"]["Skeletal Brute"]
    tried = state["trials"]["Skeletal Brute"][0.2 if kept is None else kept]
    assert all(d == pytest.approx(value[round(r, 9)]) for r, d in state["trials"]["Skeletal Brute"].items())
    assert fake._guarded_rest("again", 6)[1] == pytest.approx(tried)
