"""MECHR24: Blood Fever's pool takes Anaemia's 1.0 boost like every other Corrupted Blood pool reader (an UNDERCOUNT)."""
from builder.search import bosses, mechr1
from builder.search import conditions as conditions_mod

LINE = ("Your Blood Ground applies Blood Fever on enemies, causing them to gain 2% of their maximum Life as Corrupted "
        "Blood per second")
ANAEMIA = "Inflict Anaemia on Hit, increasing additional Life Loss from Corrupted Blood by 3%"


def test_anaemia_raises_blood_fevers_life_loss(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(conditions_mod, "boss_pool", lambda name, reading=None: 1e7)
    monkeypatch.setattr(bosses, "life_share_of_pool", lambda name=None: 1.0)
    stats = {"FullDPS": 1e5, "TotalDPS": 1.0, "CombinedDPS": 1.0, "Speed": 1.0}
    plain, _ = mechr1.blood_fever_model([LINE], stats, [("Sevira's Devotion", 1.0, "")], [])
    boosted, _ = mechr1.blood_fever_model([LINE, ANAEMIA], stats, [("Sevira's Devotion", 1.0, "")], [])
    assert abs(plain - 1e5) < 1.0
    assert abs(boosted - 1.03e5) < 2.0  # every point removed loses 1.03 Life
