"""GAP2 G2-01: ledger entries and their code readers keyed to a 0.5 tree line also read its 1.0 wording (GGG's 1.0.0
preview tree, the same node), so the PoB gap each closed stays closed on the 1.0 tree (pure)."""
from types import SimpleNamespace

import pytest

from builder import ledger
from builder.search import boss_hits, models, recovery

PAIRS = {  # entry id: (the 0.5 line, the 1.0 line), both from GGG's tree exports (0.5.5h / 1.0.0 preview)
    "bastion-of-light-parried": ("Raise Shield inflicts Parried for 2 seconds on Hit", "Raise Shield inflicts Parried on Hit"),
    "model-read-mech90-engineered-blaze": (
        "4% increased Area of Effect for Attacks per Enemy you've Ignited in the last 8 seconds, up to 40%",
        "4% increased Area of Effect for Attacks per Enemy you've Ignited in the past 8 seconds, up to 40%"),
    "model-prevented-recouped-as-es-per-power": (
        "5% of Physical Damage prevented Recouped as Energy Shield per enemy Power",
        "5% of Physical Damage prevented Recouped as Energy Shield per monster Power"),
    "no-effect-covp2-chill-during-dodge-roll": ("Unaffected by Chill during Dodge Roll",
                                                "You are Unaffected by Chill while Dodge Rolling"),
    "model-read-escalating-mayhem": ("10% increased Damage for each Hazard triggered Recently, up to 50%",
                                     "10% increased Damage for each Hazard triggered in the last 8 seconds, up to 50%"),
}


@pytest.mark.parametrize("entry_id", sorted(PAIRS))
def test_the_entry_matches_both_wordings(entry_id):
    entry = next(e for e in ledger.entries() if e.id == entry_id)
    for line in PAIRS[entry_id]:
        assert entry.matches(line), (entry_id, line)


def test_the_code_readers_take_both_wordings():
    for line in PAIRS["model-read-mech90-engineered-blaze"]:
        assert models.ENGINEERED_BLAZE.match(line)
    for line in PAIRS["model-prevented-recouped-as-es-per-power"]:
        assert recovery.PREVENTED_ES.match(line)
    chill = boss_hits.GROUND_CHILL_GAPS[1][0]
    for line in PAIRS["no-effect-covp2-chill-during-dodge-roll"]:
        assert chill.match(line)


def test_parried_without_a_duration_lasts_parrieds_own_two_seconds():
    plan, main = SimpleNamespace(taps=0.25), SimpleNamespace(attack=True)
    old = models.raised_parried(plan, [PAIRS["bastion-of-light-parried"][0]], main)
    new = models.raised_parried(plan, [PAIRS["bastion-of-light-parried"][1]], main)
    assert models.RAISED_PARRIED_BASE_S == 2.0
    assert old[0] == new[0] == pytest.approx(0.5)  # 2 s x 0.25 taps a second


def test_escalating_mayhem_counts_hazards_over_the_lines_own_window(monkeypatch):
    monkeypatch.setattr(models, "hazard_rate_on_boss", lambda *a, **k: (1.0, ["1 a second"]))
    old, _ = models.escalating_mayhem_model([PAIRS["model-read-escalating-mayhem"][0]], {}, None, {})
    new, notes = models.escalating_mayhem_model([PAIRS["model-read-escalating-mayhem"][1]], {}, None, {})
    assert old[0]["scale"] == pytest.approx(40)  # 1/s x 4 s (Recently) x 10%
    assert new[0]["scale"] == pytest.approx(50)  # 1/s x 8 s x 10% = 80%, capped at 50%
    assert "past 8 s" in notes[0]["basis"]
