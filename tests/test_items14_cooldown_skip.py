"""ITEMS14 (13 Dec 2026; AUDIT92 A67-250): Hinekora's Will's "Skills have 33% chance to not expend their Cooldowns when
used", per skill from its own use time (models.COOLDOWN_SKIP_LINE's note), not the flat 49% more for every skill."""
import pytest

from builder.search import models
from builder.search.models import Skill


def uses(k: float, a: float, more: float) -> float:
    return 1.0 / (a + k / (1 + more / 100))


@pytest.mark.parametrize("cooldown, use", [(1.0, 0.6), (6.0, 0.5)])
def test_the_auditors_cases_under_0_5_timing(cooldown, use):
    # (0.5 timing: a use comes every max(cooldown, use time); the free use still takes its use time)
    p = 0.33
    more = models.cooldown_skip_more(p, cooldown, 0.0, use)
    truth = 1.0 / (p * use + (1 - p) * cooldown)
    assert uses(cooldown, 0.0, more) == pytest.approx(truth)
    stand_in = uses(cooldown, 0.0, 100 * p / (1 - p))
    assert stand_in / truth == pytest.approx({1.0: 1.29, 6.0: 1.04}[cooldown], abs=0.01)  # (the old reading's excess)


def test_a_buff_reused_as_it_ends():
    # (10 s cooldown, 4 s duration: ~50% up, the stand-in read ~60%)
    more = models.cooldown_skip_more(0.33, 10.0, 0.0, 4.0)
    assert 4.0 * uses(10.0, 0.0, more) == pytest.approx(4.0 / (0.33 * 4 + 0.67 * 10))
    assert 4.0 * uses(10.0, 0.0, more) == pytest.approx(0.50, abs=0.01)


def test_1_0_at_effect_timing_reads_the_stand_in_for_a_plain_skill():
    # (1.0: the cycle is use time + cooldown, the use time not divided: a free use takes the use time, so p / (1 - p))
    assert models.cooldown_skip_more(0.33, 1.0, 0.6, 0.6) == pytest.approx(100 * 0.33 / 0.67)
    assert models.cooldown_skip_more(0.33, 6.0, 0.5, 0.5) == pytest.approx(100 * 0.33 / 0.67)


def test_no_gain_when_the_use_is_slower_than_the_cooldown_and_nothing_without_a_chance():
    assert models.cooldown_skip_more(0.33, 1.0, 0.0, 1.5) == 0.0
    assert models.cooldown_skip_more(0.0, 6.0, 0.0, 0.5) == 0.0
    assert models.cooldown_skip_more(0.33, 0.0, 0.0, 0.5) == 0.0


def fake_call(rows):
    def call(name, **kw):
        if name == "groups":
            return {"groups": [{"index": r["index"], "skills": [{"name": r["name"]}]} for r in rows]}
        assert name == "useRates"
        return {"rates": [dict(r, active=1) for r in rows if r["index"] in kw["indices"]]}
    return call


def test_each_skill_gets_its_own_more_from_its_row():
    rows = [{"index": 1, "name": "Frost Bomb", "cooldown": 6.0, "castRate": 2.0},
            {"index": 2, "name": "Some Buff", "cooldown": 10.0, "castRate": 2.0, "duration": 4.0},
            {"index": 3, "name": "Triggered One", "cooldown": 2.0, "castRate": 2.0, "cooldownTriggered": True}]
    skills = [Skill("Frost Bomb", group=1, cooldown=6.0), Skill("Some Buff", group=2, cooldown=10.0),
              Skill("Triggered One", group=3, cooldown=2.0), Skill("No Cooldown", group=4)]
    mods, notes, given = models.cooldown_skip_mods(fake_call(rows), skills, 0.33, {}, {"Some Buff"})
    assert given["Frost Bomb"] == pytest.approx(models.cooldown_skip_more(0.33, 6.0, 0.0, 0.5))
    assert given["Some Buff"] == pytest.approx(models.cooldown_skip_more(0.33, 10.0, 0.0, 4.0))
    assert "Triggered One" not in given and "not counted" in notes[0]["basis"]
    by = {m["skill"]: m for m in mods}
    assert set(by) == {"Frost Bomb", "Some Buff"}
    assert by["Frost Bomb"]["name"] == "CooldownRecovery" and by["Frost Bomb"]["type"] == "MORE"
    assert by["Frost Bomb"]["group"] == 1


def test_the_round_before_is_taken_back_out_and_1_0_added_seconds_stay_undivided():
    # (PoB's cooldown read with last round's 20% more: 5 s -> 6 s own; CooldownAtEffect10's 0.5 s (x its recovery 1.2) kept
    # out of k and in a)
    rows = [{"index": 1, "name": "Frost Bomb", "cooldown": 5.5, "castRate": 2.0, "cooldownRecoveryMod": 1.2,
             "cooldownAdded10": 0.6}]
    _, _, given = models.cooldown_skip_mods(fake_call(rows), [Skill("Frost Bomb", group=1, cooldown=5.5)], 0.33,
                                            {"Frost Bomb": 20.0}, set())
    assert given["Frost Bomb"] == pytest.approx(models.cooldown_skip_more(0.33, 6.0, 0.5, 0.5))
    assert given["Frost Bomb"] == pytest.approx(100 * 0.33 / 0.67)


def test_a_buff_whose_cooldown_waits_for_it_comes_back_each_duration_plus_the_unspent_cooldown(monkeypatch):
    # (MECHR54 row 3, MECHR53's B2) Convalescence-like: C 30 s, D 4.45 s, cooldown waits for the buff. Truth: a use each
    # D + (1 - p) C; the cycle readers read PoB's cooldown + D (buff_wait), so this MORE must give that.
    monkeypatch.setattr(models, "BUFF_WAIT", True)
    p, c, d = 0.33, 30.0, 4.45
    rows = [{"index": 1, "name": "Convalescence", "cooldown": c, "castRate": 2.0, "duration": d, "cooldownWaitsBuff": True}]
    _, _, given = models.cooldown_skip_mods(fake_call(rows), [Skill("Convalescence", group=1, cooldown=c)], p, {},
                                            {"Convalescence"})
    cycle = c / (1 + given["Convalescence"] / 100) + models.buff_wait(rows[0])
    assert cycle == pytest.approx(d + (1 - p) * c)
    monkeypatch.setattr(models, "SKIP_BUFF_WAIT", False)  # (before: p x D too long)
    _, _, old = models.cooldown_skip_mods(fake_call(rows), [Skill("Convalescence", group=1, cooldown=c)], p, {},
                                          {"Convalescence"})
    assert c / (1 + old["Convalescence"] / 100) + d == pytest.approx(d + (1 - p) * c + p * d)
