"""GAP2 G2-01 (Escalating Mayhem's 8 s line: TREAD2 2248990fe): ledger entries and their code readers keyed to a 0.5 tree line also read its 1.0 wording (GGG's 1.0.0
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


def test_the_1_0_parried_base_reads_the_trees_parried_debuff_duration_lines():
    # (MODEL10, AUDIT77's GAP2 nit) 2 s x (1 + 30% + 15% - 5%) = 2.8 s; the 0.5 form's own "for 2 seconds" unchanged
    plan, main = SimpleNamespace(taps=0.25), SimpleNamespace(attack=True)
    lines = ["30% increased Parried Debuff Duration", "15% increased Parried Debuff Duration",
             "5% reduced Parried Debuff Duration"]
    assert models.raised_parried_base(lines) == (pytest.approx(2.8), pytest.approx(40.0))
    new, how = models.raised_parried(plan, [PAIRS["bastion-of-light-parried"][1]] + lines, main)
    assert new == pytest.approx(0.7) and "+40% Parried Debuff Duration" in how
    old, _ = models.raised_parried(plan, [PAIRS["bastion-of-light-parried"][0]] + lines, main)
    assert old == pytest.approx(0.5)



def test_charge_blockers_know_the_1_0_names():
    from builder.search import conditions

    groups = [{"enabled": True, "gems": [{"name": "Charge Inhibitor", "enabled": True},
                                         {"name": "Glacial Lance", "enabled": True}]}]
    assert "Glacial Lance" in conditions.inhibited_skills(groups)
    groups[0]["gems"][0]["name"] = "Projected Mirage"
    assert "Glacial Lance" in conditions.inhibited_skills(groups)
