"""(OLD1, U610) Who asks for your Stun Bar: the live game's own stat names, read from its data."""
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.search import assumptions, models, recovery, support10

SUPPORTS = Path(__file__).resolve().parent.parent / "data/pob-data-1_0/game-27643583/Data/Skills/sup_str.lua"
OLD, LIVE = models.RETALIATE_STATS
STUN = support10.RETALIATE_II_MARK


def test_every_live_support_that_scales_with_the_stun_bar_passes_the_gate():
    if not SUPPORTS.exists():
        pytest.skip("the game data isn't here")
    named = set(re.findall(r'"([a-z_+%]*current_poise[a-z_]*)"', SUPPORTS.read_text(encoding="utf-8")))
    assert LIVE in named and STUN in named and named <= set(models.STUN_BAR_READERS)


@pytest.mark.parametrize("stat", [OLD, LIVE, STUN])
def test_the_bar_is_worked_out_for_each(monkeypatch, stat):
    monkeypatch.setattr(recovery, "stun_bar_of", lambda *a: (0.4, "Parry"))
    monkeypatch.setattr(assumptions, "stun_bar_plan", lambda *a: None)
    monkeypatch.setattr(assumptions, "retaliate_taps_of", lambda *a: None)
    skill = models.Skill("Boneshatter", group=1, attack=True, support_stats={stat: 40.0})
    assert assumptions.stun_bar_stats(SimpleNamespace(), [skill], skill)[models.STUN_BAR_STAT] == 0.4
    assert assumptions.stun_bar_stats(SimpleNamespace(), [models.Skill("Boneshatter", group=1)], None) == {}


@pytest.mark.parametrize("stats, more", [({LIVE: 35.0}, 0.35), ({LIVE: 40.0, STUN: 100.0}, 0.40), ({LIVE: 35.0, STUN: 100.0}, 0.35),
                                         ({STUN: 100.0}, None)])
def test_the_taps_are_weighed_by_the_gem_s_own_number(monkeypatch, stats, more):
    """Retaliate I beside Spar stays 35%; Spar alone asks for no taps (they are weighed by Attack Damage)."""
    seen = []
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(recovery, "_heavy_stun_reads", lambda build, skill: ({"enemySkillTime": 0.7}, {}, []))
    monkeypatch.setattr(models, "wire_raise_taps", lambda: True)
    monkeypatch.setattr(models, "retaliate_taps", lambda stats, m, *a: seen.append(m) or models.RetaliateTaps(0.3, 0.1, 0.1, 0.05, "how", "row"))
    found = [models.Skill("Raise Shield"), models.Skill("Boneshatter", group=1, attack=True, support_stats=stats)]
    got = assumptions.retaliate_taps_of(SimpleNamespace(item_presses={}), found, found[1])
    assert (seen == [pytest.approx(more)] and got is not None) if more else (seen == [] and got is None)


def test_retaliate_beside_spar_keeps_its_own_number(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    from builder import ledger
    entry = next(e for e in ledger.entries() if e.id == support10.RETALIATE_ENTRY)
    skill = models.Skill("Boneshatter", group=1, attack=True, support_stats={LIVE: 35.0, STUN: 100.0})
    assert support10.gem_stat_10(entry, skill, {LIVE: 35.0})[1] == {LIVE: 35.0}
    assert support10.gem_stat_10(entry, skill, {OLD: 40.0})[1] == {OLD: 40.0}  # (0.5's data under 1.0's rules: II by its mark)
