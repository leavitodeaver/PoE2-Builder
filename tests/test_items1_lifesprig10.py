"""ITEMS1 (1.0.0 line 283, MECHBC1's FOR): Lifesprig's "After spending 200 Mana your next plant skill will be Overgrown",
read from the build's Mana spend over its plant skill uses."""
import pytest

from builder.search import items10, models

LINE = "After spending 200 Mana your next plant skill will be Overgrown"


def test_share_from_mana_spend():
    # 100 Mana/s over 2 uses/s: one Overgrown use each 2 s = 0.5 uses/s of 2 = 25%
    up, parts, _ = models.overgrown_share([], {}, [LINE], mana=100.0, uses=2.0)
    assert up == pytest.approx(0.25) and "200 Mana" in parts[0]
    # more spend than uses: capped at every use
    assert models.overgrown_share([], {}, [LINE], mana=1000.0, uses=1.0)[0] == pytest.approx(1.0)


def test_no_spend_is_zero_said():
    up, parts, _ = models.overgrown_share([], {}, [LINE])
    assert up == 0.0 and "no Mana spent read" in parts[0]


def test_combines_with_chance():
    up = models.overgrown_share([], {}, [LINE, "Plants have a 20% chance to immediately Overgrow"], mana=100.0,
                                uses=2.0)[0]
    assert up == pytest.approx(1 - 0.8 * 0.75)




def test_lifesprig_line_under_10_only(monkeypatch):
    """(AUDIT67 A67-32) the line is in Lifesprig's 1.0 text (UNIQUE_TEXT_10), not in 0.5's."""
    raw = "\n".join(["Rarity: UNIQUE", "Lifesprig", "Attuned Wand", "Implicits: 0", "+1 to Level of all Spell Skills"])
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert items10.unique_10({"name": "Lifesprig", "raw": raw})["raw"].split("\n")[-1] == LINE
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert LINE not in items10.unique_10({"name": "Lifesprig", "raw": raw})["raw"]


def test_the_overgrown_share_moves_on_a_plant_build():
    """Vine Arrow at 2 uses a second: no Lifesprig line, no Overgrown bonus; with it and 100 Mana a second spent, a
    quarter of its uses Overgrown (x its 50% more)."""
    from builder.search.models import Skill

    vine = Skill("Vine Arrow", 1, attack=True)
    stats = {"Speed": 2.0, "ManaPerSecondCost": 100.0}
    without, _ = models.overgrown_model([vine], vine, {}, texts=[], stats=stats)
    with_line, notes = models.overgrown_model([vine], vine, {}, texts=[LINE], stats=stats)
    assert without == [] and with_line[0]["value"] == pytest.approx(0.25 * models.OVERGROWN_MORE["Vine Arrow"])
    assert "after each 200 Mana spent" in notes[0]["basis"]
