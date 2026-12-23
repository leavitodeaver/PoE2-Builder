"""MECHR66 row 1 (MECHR65's named gap, an UNDERCOUNT): the Ignite Dreamer's Wrath's explosion leaves on the boss. One a press, in
place of the build's own, only from the press to the kill, averaged over the whole fight. Pure: no PoB."""
import pytest

from builder.search import assumptions, models, persist_press

ONE = {"dps": 100000.0, "duration": 5.0, "chance": 100.0, "magnitude": 1.0, "taken": 1.0, "stacks": 1.0}  # (1 a second a Decay)
SURE = lambda bank: 1.0  # noqa: E731


def total(before, fed=3000.0, per=5.0, each=1.0, own=0.0, fight=80.0, lasts=5.0):
    """The whole fight's damage by hand, stepped: the hit of the Decay held at the press, then the seconds after it, each with
    the explosion's Ignite while it lasts, else the build's own."""
    step, bank, done = 0.01, fed * (fight - before), 0.0
    for i in range(int(round(fight / step))):
        t = i * step
        after = t - (fight - before)
        done += (max(each * bank, own) if 0 <= after < lasts else own) * step
    return done + bank * per


def test_the_dps_is_the_whole_fights_damage_over_its_length():
    burn = persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, 80.0, 1 / 80, False, 60000.0)
    assert burn["before"] == pytest.approx(5.0)  # (a long fight: the whole Ignite)
    by_hand = (total(5.0, own=60000.0) - total(0.0, own=60000.0)) / 80
    assert burn["added"] == pytest.approx(by_hand, rel=2e-3)
    assert burn["bank"] == pytest.approx(3000.0 * 75) and burn["lost"] == pytest.approx(3000.0 * 5 * 5 / 80)


@pytest.mark.parametrize("fight, own", [(80.0, 0.0), (80.0, 200000.0), (12.0, 0.0), (12.0, 15000.0), (9.0, 2000.0)])
def test_the_press_comes_when_it_gives_the_most(fight, own):
    burn = persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, fight, 1 / fight, False, own)
    tried = {x / 10: total(x / 10, own=own, fight=fight) for x in range(0, 51)}
    best = max(tried, key=tried.get)
    got = burn["before"] if burn else 0.0
    assert got == pytest.approx(best, abs=0.11)
    assert (burn["added"] if burn else 0.0) == pytest.approx((tried[best] - tried[0.0]) / fight, rel=0.02, abs=5)


def test_it_replaces_the_builds_own_and_a_weaker_one_adds_nothing():
    free = persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, 80.0, 1 / 80, False, 0.0)["added"]
    beside = persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, 80.0, 1 / 80, False, 60000.0)["added"]
    assert free - beside == pytest.approx(60000.0 * 5 / 80)
    assert persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, 80.0, 1 / 80, False, 300000.0) is None  # (weaker than the build's)
    two = persist_press.explosion_ignite(3000.0, 5.0, {**ONE, "stacks": 2.0}, SURE, 80.0, 1 / 80, False, 60000.0)["added"]
    assert free - two == pytest.approx(30000.0 * 5 / 80)  # (two count: one of the build's two slots)


def test_no_ignite_no_fight_or_the_switch_off(monkeypatch):
    for row in ({}, {**ONE, "dps": 0.0}, {**ONE, "duration": 0.0}):
        assert persist_press.explosion_ignite(3000.0, 5.0, row, SURE, 80.0, 1 / 80, False, 0.0) is None
    assert persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, 0.0, 0.0, False, 0.0) is None
    assert persist_press.explosion_ignite(3000.0, 5.0, ONE, lambda b: 0.0, 80.0, 1 / 80, False, 0.0) is None
    half = persist_press.explosion_ignite(3000.0, 5.0, ONE, lambda b: 0.5, 80.0, 1 / 80, False, 0.0)
    assert half["added"] < 0.5 * persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, 80.0, 1 / 80, False, 0.0)["added"]
    monkeypatch.setattr(persist_press, "EXPLOSION_IGNITE", False)
    assert persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, 80.0, 1 / 80, False, 0.0) is None


def test_beside_a_decay_remover_each_marks_press_ignites():
    # 1,000 Decay a press, one each 2 s: an Ignite of 1,000 a second always up
    got = persist_press.explosion_ignite(500.0, 5.0, ONE, SURE, 80.0, 0.5, True, 400.0)
    assert got["bank"] == pytest.approx(1000.0) and got["added"] == pytest.approx(600.0)
    slow = persist_press.explosion_ignite(100.0, 5.0, ONE, SURE, 80.0, 0.1, True, 400.0)
    assert slow["added"] == pytest.approx(300.0) and slow["seconds"] == pytest.approx(40.0)  # (up 5 s in 10)
    assert persist_press.explosion_ignite(500.0, 5.0, ONE, SURE, 80.0, 0.5, True, 1000.0) is None


def test_the_ignite_models_added_already_count_as_the_builds_own():
    mods = [models.added_input("OilGround", 120.0), models.added_input("HeraldOfChayulaGem", 9000.0),
            models.added_input("InfernalLegion", 30.0), models.raw_mod("DPS", "MORE", 5, "x")]
    assert persist_press.added_ignites(mods) == pytest.approx(150.0)


class _Bridge:
    def __init__(self, chance):
        self.chance, self.asked = chance, []

    def call(self, what, **kw):
        self.asked.append(kw["amount"])
        return {"AverageDamage": 5 * kw["amount"], "CritChance": 14.0, "ignite": {**ONE, "chance": min(self.chance * kw["amount"], 100.0)}}


def test_the_chance_goes_with_the_hits_size():
    b, keep = _Bridge(0.0005), {}  # (50% at the base of 100,000)
    per, how = assumptions.herald_explosion_per_decay(b, {"index": 4}, 20, keep)
    assert per == pytest.approx(5.0) and "its own Ignite is a row of its own" in how
    assert keep["chance_at"](20000.0) == pytest.approx(0.1) and keep["chance_at"](300000.0) == 1.0 and len(b.asked) == 1
    b, keep = _Bridge(0.002), {}  # (over 100% at the base: a smaller hit is asked for)
    assumptions.herald_explosion_per_decay(b, {"index": 4}, 20, keep)
    assert keep["chance_at"](250000.0) == 1.0 and len(b.asked) == 1
    assert keep["chance_at"](20000.0) == pytest.approx(0.4) and b.asked[-1] == 20000.0
    none: dict = {}
    bare = _Bridge(0.0)
    bare.call = lambda what, **kw: {"AverageDamage": 5 * kw["amount"], "CritChance": 14.0}  # (no Ignite in the row)
    assumptions.herald_explosion_per_decay(bare, {"index": 4}, 20, none)
    assert none == {}


def test_the_row_says_when_to_press_and_both_readings():
    burn = persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, 80.0, 1 / 80, False, 60000.0)
    note = persist_press.explosion_ignite_note(burn, 15000.0, 12_000_000.0, 80.0)
    after = 15000.0 + burn["added"]
    assert note["entry"] == persist_press.EXPLOSION_IGNITE_ENTRY and note["value"] == f"{burn['added']:,.1f} DPS"
    assert "5.0 s before the kill" in note["play"] and f"{after:,.0f} DPS" in note["play"] and "15,000" in note["play"]
    rest = 12_000_000.0 / 80 - after
    assert f"about {1 - rest * 75 / 12_000_000.0:.0%} of the boss's Life" in note["play"]
    assert "A67-511, UNVERIFIED" in note["basis"] and "in place of the build's own 60,000" in note["basis"]
    assert "of the boss's Life" not in persist_press.explosion_ignite_note(burn, 15000.0, 0.0, 80.0)["play"]


def test_the_weapons_own_magnitude_line_is_a_second_reading(monkeypatch):
    """OPEN (persist_press' note): the sword's "(200-300)% increased Magnitude of Ignite inflicted with this weapon". The lower
    reading is the headline, the row names the other, and one switch turns them round."""
    row = {**ONE, "weapon": 3.4}
    plain = persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, 80.0, 1 / 80, False, 60000.0)
    burn = persist_press.explosion_ignite(3000.0, 5.0, row, SURE, 80.0, 1 / 80, False, 60000.0)
    assert "other" not in plain and burn["added"] == pytest.approx(plain["added"]) and burn["with_weapon"] is False
    strong = persist_press.explosion_ignite_read(3000.0, 5.0, {**ONE, "dps": 340000.0, "magnitude": 3.4}, SURE, 80.0, 1 / 80, False, 60000.0)
    assert burn["other"] == strong and strong["added"] == pytest.approx((total(5.0, each=3.4, own=60000.0) - total(0.0, own=60000.0)) / 80, rel=2e-3)
    text = persist_press.explosion_ignite_note(burn, 15000.0, 12_000_000.0, 80.0)
    assert "NOT reaching" in text["basis"] and f"{strong['added']:,.0f} DPS instead (x3.4)" in text["basis"]
    assert "weapon set" in text["play"] and "OPEN" not in persist_press.explosion_ignite_note(plain, 15000.0, 0.0, 80.0)["basis"]
    monkeypatch.setattr(persist_press, "EXPLOSION_IGNITE_WEAPON", True)
    turned = persist_press.explosion_ignite(3000.0, 5.0, row, SURE, 80.0, 1 / 80, False, 60000.0)
    assert turned["added"] == pytest.approx(strong["added"]) and turned["other"]["added"] == pytest.approx(plain["added"])
    assert "Counted here as reaching" in persist_press.explosion_ignite_note(turned, 15000.0, 0.0, 80.0)["basis"]
    monkeypatch.setattr(persist_press, "EXPLOSION_IGNITE_WEAPON", False)
    weak = persist_press.explosion_ignite(3000.0, 5.0, row, SURE, 80.0, 1 / 80, False, 300000.0)
    assert weak is None  # (the lower reading is weaker than the build's own)


def test_pressing_more_often_loses_the_immune_second_the_press_time_and_most_of_the_ignite():
    """Row 2 (A67-511): what one press a fight is worth over a press every N seconds, against a fight stepped by hand."""
    fed, per, own, fight, press, rest = 3000.0, 5.0, 60000.0, 80.0, 0.5, 100000.0
    burn = persist_press.explosion_ignite(fed, per, ONE, SURE, fight, 1 / fight, False, own)

    def stepped(n, before):  # (the whole fight: the presses, a second's immunity after each, the last Ignite in the own one's place)
        step, bank, lit, since, done, presses = 0.01, 0.0, 0.0, 99.0, 0.0, 0
        at = {round((fight - before - k * n) / step) for k in range(int((fight - before) / n) + 1)} - {0}
        for i in range(1, int(round(fight / step)) + 1):
            if i in at:
                done, lit, bank, since, presses = done + bank * per, bank, 0.0, 0.0, presses + 1
            done += (max(lit - own, 0.0) if since < 5.0 and i * step < fight else 0.0) * step
            bank += fed * step if since >= 1.0 else 0.0
            since += step
        return done / fight - rest * press * (presses - 1) / fight

    for n in (10.0, 20.0, 40.0):
        got = persist_press.press_every(n, fed, per, burn, SURE, fight, press, rest)
        assert got == pytest.approx(max(stepped(n, 0.0), stepped(n, 5.0)), rel=0.01)
    assert persist_press.press_every(40.0, fed, per, None, None, fight, 0.0, 0.0) == pytest.approx(fed * per * 79 / 80)
    assert persist_press.press_every(fight, fed, per, None, None, fight, press, rest) == pytest.approx(fed * per)  # (once)


def test_no_number_of_presses_beats_one_whose_decay_lasts():
    """An OVERCOUNT of the row: with a 10 s Ignite two presses read more than one, the last one's burning on after the kill."""
    for lasts, fight, own in ((10.0, 57.7, 120000.0), (10.0, 57.7, 0.0), (5.0, 80.0, 60000.0)):
        burn = persist_press.explosion_ignite(3000.0, 5.0, {**ONE, "duration": lasts, "dps": 200000.0}, SURE, fight, 1 / fight, False, own)
        once = 3000.0 * 5.0 + burn["added"]
        assert persist_press.press_every(fight, 3000.0, 5.0, burn, SURE, fight, 0.5, 1e5) == pytest.approx(once, rel=1e-6)
        for n in (5.0, 10.0, 20.0, fight / 2):
            assert persist_press.press_every(n, 3000.0, 5.0, burn, SURE, fight, 0.5, 1e5) < once


def test_the_row_names_what_rests_on_one_press_a_fight():
    burn = persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, 80.0, 1 / 80, False, 60000.0)
    text = persist_press.press_every_row(15000.0 + burn["added"], 3000.0, 5.0, burn, SURE, 80.0, 0.5, 12_000_000.0)
    assert "A67-511" in text and all(x in text for x in ("every 10 s", "every 20 s", "every 30 s", "twice a fight, every 40 s", "once, as counted"))
    short = persist_press.press_every_row(15000.0, 3000.0, 5.0, None, None, 18.0, 0.5, 1_000_000.0)
    assert "every 10 s" not in short and "twice a fight, every 9 s" in short
    assert persist_press.press_every_row(15000.0, 3000.0, 5.0, None, None, 80.0, 0.5, 0.0) == ""


FROST = {"times": 2.0, "boxed": 1.0, "rate": 0.25}  # (Frostfire on the Herald, the boss Frozen each 4 s)


def test_frostfire_on_the_herald_doubles_the_ignite_and_charges_the_wait_for_a_freeze():
    burn = persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, 80.0, 1 / 80, False, 60000.0, FROST)
    assert burn["frost"] is FROST and burn["before"] == pytest.approx(5.0 + 2.0) and burn["seconds"] == pytest.approx(5.0)
    by_hand = (total(7.0, each=2.0, own=60000.0) - total(0.0, own=60000.0)) / 80
    assert burn["added"] == pytest.approx(by_hand, rel=2e-3)
    note = persist_press.explosion_ignite_note(burn, 15000.0, 8e6, 80.0)
    assert "while the boss is Frozen" in note["play"] and "Frostfire on the Herald" in note["basis"] and "x2" in note["basis"]


def test_frostfire_gives_nothing_without_a_freeze_and_pobs_frozen_box_is_taken_back_out():
    plain = persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, 80.0, 1 / 80, False, 60000.0)["added"]
    for rate in (0.0, 0.5 / 80):  # (no Freeze in the fight)
        got = persist_press.explosion_ignite(3000.0, 5.0, ONE, SURE, 80.0, 1 / 80, False, 60000.0, {**FROST, "rate": rate})
        assert "frost" not in got and got["added"] == pytest.approx(plain)
    boxed = {**ONE, "dps": ONE["dps"] * 1.25, "magnitude": 1.25}  # (PoB with its Frozen box ticked holds the 25% already)
    for rate in (0.0, 0.25):
        one, other = (persist_press.explosion_ignite(3000.0, 5.0, row, SURE, 80.0, 1 / 80, False, 60000.0, {**FROST, "rate": rate, "boxed": b})
                      for row, b in ((ONE, 1.0), (boxed, 1.25)))
        assert one["added"] == pytest.approx(other["added"]) and one["magnitude"] == pytest.approx(other["magnitude"])


def test_frostfire_is_read_from_the_heralds_own_group_only():
    class Rows:
        freeze_rate = (0.25, "")

        def __init__(self, group, stats):
            self.rows = [{"name": models.HERALD_OF_CHAYULA, "group": group, "supportStats": stats}]

        def call(self, method, **_kw):
            return {"skills": self.rows} if method == "activeSkills" else {"input": {"conditionEnemyFrozen": True}}

    stats = {models.FROSTFIRE_STAT: 25.0, models.FROSTFIRE_PER_STAT_10: 25.0}
    assert assumptions.herald_frostfire(Rows(3, stats), {"index": 3}) == {"times": 2.0, "boxed": 1.25, "rate": 0.25}
    assert assumptions.herald_frostfire(Rows(3, stats), {"index": 4}) is None
    assert assumptions.herald_frostfire(Rows(3, {}), {"index": 3}) is None and assumptions.herald_frostfire(Rows(3, stats), None) is None
    assert assumptions.herald_frostfire(Rows(3, stats), {"index": 3}, {models.FROSTFIRE_ENTRY}) is None
