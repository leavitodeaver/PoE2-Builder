"""(MECHD35; AUDIT78 A67-139) 1.0's Corrupted Blood on you (LOW: each hit inflicts the half-Life cap) is visible in the
Recovery row: the reading, the preset it comes from, and the share without it beside the headline. The default
worst-case pinnacle carries it (the Fell Serpent's share), so it moves every default-boss build."""
import pytest

from builder.search import boss_hits, bosses, objective, run

STATS = {"Life": 4000, "LifeRegenRecovery": 300.0, "EnergyShield": 0, "enemySkillTime": 1.0}


def test_the_default_boss_carries_it_and_names_its_source(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    assert bosses.DEFAULT == bosses.WORST and boss_hits.corrupted_blood(bosses.WORST) is not None
    assert "Atziri, the Fell Serpent" in boss_hits.corrupted_blood_from(bosses.WORST)
    assert boss_hits.corrupted_blood_from("Atziri, the Red Queen") == "Atziri, the Red Queen"


@pytest.mark.parametrize("boss", [bosses.WORST, "Atziri, the Red Queen"])
def test_the_row_shows_it_and_the_share_without_it(monkeypatch, boss):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(objective, "boss_taken", lambda stats: ({"Physical": 400.0, "Fire": 200.0, "Cold": 0.0, "Lightning": 0.0, "Chaos": 0.0}, 1.0, 1.0))
    got = objective.boss_recovery({**STATS, "_boss": boss})
    print("PROBE", boss, got["incoming"], got["corrupted_blood"], got["share"], got.get("no_blood_share"))
    assert got["corrupted_blood"] > 0
    assert got["no_blood_share"] > got["share"]
    bare = objective.boss_recovery({**STATS, "_boss": boss, objective.NO_BLOOD: True}, rows=False)
    assert bare["corrupted_blood"] == 0 and bare["incoming"] == pytest.approx(got["incoming"] - got["corrupted_blood"])
    assert bare["share"] == pytest.approx(got["no_blood_share"])
    text = run.recovery_text(got)
    assert "ASSUMPTION (LOW)" in text and "Corrupted Blood (1.0): from " in text and "UNVERIFIED" in text
    assert f"without that Life loss (the 0.5 rules count none; also the reading if a hit inflicts little): " \
           f"{min(got['no_blood_share'], 9.99):.0%}" in text


def test_no_row_under_05_or_without_it(monkeypatch):
    monkeypatch.setattr(objective, "boss_taken", lambda stats: ({"Physical": 400.0, "Fire": 200.0, "Cold": 0.0, "Lightning": 0.0, "Chaos": 0.0}, 1.0, 1.0))
    monkeypatch.setenv("POE2_RULES", "0.5")
    got = objective.boss_recovery({**STATS, "_boss": bosses.WORST})
    assert got["corrupted_blood"] == 0 and "no_blood_share" not in got and "ASSUMPTION" not in run.recovery_text(got)
    monkeypatch.setenv("POE2_RULES", "1.0")
    got = objective.boss_recovery({**STATS, "_boss": "Arbiter of Ash"})
    assert got["corrupted_blood"] == 0 and "no_blood_share" not in got
