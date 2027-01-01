"""(U863) Detonating Arrow's explosion comes once a release at the maximum stage, however often Path of Building lets its own set go off."""
import pytest

from builder.search import models
from builder.search.models import Skill

END = 0.2344


def sets(stage=1, blast_rate=30.0, arrow=100.0, blast=200.0, per=0.5):
    hit = arrow * (1 + 1.2 * stage) / 2.2
    return [{"label": "Arrow", "AverageDamage": hit, "TotalDPS": hit / (stage * per)},
            {"label": "Explosion", "AverageDamage": blast, "TotalDPS": blast * blast_rate}]


def dps(scored, blast_rate=30.0, stage=1, per=0.5):
    """What the build ends up with: Path of Building's DPS for the scored set at the chosen stage, times the model's line."""
    rows = sets(stage, blast_rate, per=per)
    mods, _ = models.detonating_arrow_model(Skill("Detonating Arrow", 1, attack=True, stat_set=scored), scored, rows, {"Time": per}, stage)
    chosen = next((int(m["value"]) + 1 for m in mods if m["name"].startswith("Multiplier")), 1)
    pob = next(x for x in sets(chosen, blast_rate, per=per) if x["label"] == scored)["TotalDPS"]
    line = next(m for m in mods if m["name"] in ("DPS", "Damage"))
    return chosen, pob * (1 + line["value"] / 100)


@pytest.mark.parametrize("rate", [0.25, 1.0, 30.0])
def test_either_set_gives_one_explosion_a_release(rate):
    """Worked out by hand: 4 stages of 0.5 s and the end animation, the Arrow's 263.6 and the Explosion's 200."""
    right = (100 * 5.8 / 2.2 + 200) / (4 * 0.5 + END * 0.5)
    for scored in ("Arrow", "Explosion"):
        chosen, got = dps(scored, rate)
        assert chosen == 4 and got == pytest.approx(right, rel=1e-3), (scored, rate)


def test_the_next_pass_says_the_same():
    """Scored again with the stage line in: the same answer."""
    assert dps("Explosion", 30.0, stage=4)[1] == pytest.approx(dps("Explosion", 30.0, stage=1)[1], rel=1e-3)
    assert dps("Arrow", 30.0, stage=4)[1] == pytest.approx(dps("Arrow", 30.0, stage=1)[1], rel=1e-3)


def test_a_weak_explosion_isnt_worth_its_channel():
    """60 beside an Arrow of 100: 1 stage deals 162 a second, 4 stages 153; by PoB's own rates it looked worth 30 explosions a second."""
    mods, notes = models.detonating_arrow_model(Skill("Detonating Arrow", 1, attack=True, stat_set="Arrow"), "Arrow", sets(blast=60.0), {"Time": 0.5}, 1)
    assert "no explosion" in notes[0]["label"] and not any(m["name"].startswith("Multiplier") for m in mods)


def test_switched_off_the_rate_counts_as_damage_again(monkeypatch):
    now = dps("Arrow", 30.0)[1]
    monkeypatch.setattr(models, "DETONATING_RATE", False)
    assert dps("Arrow", 30.0)[1] > 3 * now
