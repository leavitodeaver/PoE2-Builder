"""PARSE18 (17 Dec 2026): the 1.0 item lines lane's rows 2 / 3 / 5 (row 1's tests sit in test_parse17_lines.py)."""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from builder.search import models


# --- row 2: conditional chains on the map packs (Cobra Lash from Stealth, Shockchain Arrow on a Shocked target) -----
def test_ailing_share_reads_the_mains_own_hits_on_the_pack():
    # 6 members, 2 reached a use, 1 use/s: each member hit every 3 s; 4 s Shock at 50% a Hit -> afflicted 50%;
    # any of 3 living members 87.5%; 10 uses a pack, the first finds none -> x0.9
    share, how = models.ailing_share(0.5, 4.0, 1.0, 6.0, 2.0, 10.0)
    assert share == pytest.approx((1 - 0.5 ** 3) * 0.9)
    assert "every 3.00 s" in how
    # a 1 s ailment against a 3 s gap: afflicted a third of that
    assert models.ailing_share(0.5, 1.0, 1.0, 6.0, 2.0, 10.0)[0] == pytest.approx((1 - (1 - 0.5 / 3) ** 3) * 0.9)
    for args in ((0.0, 4.0, 1.0, 6.0, 2.0, 10.0), (0.5, 4.0, 0.0, 6.0, 2.0, 10.0), (0.5, 4.0, 1.0, 1.0, 1.0, 10.0)):
        assert models.ailing_share(*args)[0] == 0.0  # (no chance / no use / no pack: 0, no flat rate)


def test_cobra_lash_chains_on_its_ambushing_share_only():
    level = {models.AMBUSH_CHAINS_STAT: 6}
    extra, notes = models.conditional_chain_extra("Cobra Lash", level, 0.25, (0.0, "x"), (0.0, "x"), 6.0)
    assert extra == pytest.approx(1.5) and "+1.50 chains" in notes[0]["value"]
    assert "every use from Stealth +6" in notes[0]["basis"]
    # no Stealth source read: 0 (no flat rate)
    assert models.conditional_chain_extra("Cobra Lash", level, None, (0.0, "x"), (0.0, "x"), 6.0)[0] == 0.0
    # a boss fight: no chain target, 0 with a note
    extra, notes = models.conditional_chain_extra("Cobra Lash", level, 1.0, (0.0, "x"), (0.0, "x"), None)
    assert extra == 0.0 and "boss fight" in notes[0]["basis"]
    # held to the pack less the first target and its own chains
    assert models.conditional_chain_extra("Cobra Lash", level, 1.0, (0.0, "x"), (0.0, "x"), 6.0, chains=2.0)[0] == 3.0


def test_shockchain_and_the_poisoned_alt_quality_chains_on_their_shares():
    extra, notes = models.conditional_chain_extra(
        "Shockchain Arrow", {models.SHOCKED_CHAINS_STAT: 3}, None, (0.0, "x"), (0.4, "test"), 8.0)
    assert extra == pytest.approx(1.2) and "a Shocked target x 40%" in notes[0]["basis"]
    extra, _ = models.conditional_chain_extra(
        "Cobra Lash", {models.AMBUSH_CHAINS_STAT: 4, models.POISONED_CHAINS_STAT: 4}, 0.5, (0.5, "p"), (0.0, "x"), 8.0)
    assert extra == pytest.approx(4.0)
    # a skill with none of the stats: nothing, no note
    assert models.conditional_chain_extra("Spark", {}, 1.0, (1.0, "x"), (1.0, "x"), 8.0) == (0.0, [])
    assert models.conditional_chain_extra("Cobra Lash", {models.AMBUSH_CHAINS_STAT: 4}, 1.0, (0.0, "x"), (0.0, "x"), 8.0,
                                          forbidden={models.COND_CHAIN_ENTRY}) == (0.0, [])


def test_the_clear_estimate_reads_the_conditional_chains_for_a_player_main_only():
    from builder.search import objective

    base = {"Speed": 1.0, "ProjectileCount": 1, "ChainMax": 0}
    plain = objective.clear_estimate(base, 1000.0)["targets"]
    assert objective.clear_estimate({**base, models.COND_CHAIN_FIELD: 2.0}, 1000.0)["targets"] > plain
    minion = {"Minion.CombinedDPS": 500.0, "Minion.Speed": 2.0, "Minion.ProjectileCount": 1, models.COND_CHAIN_FIELD: 2.0}
    assert objective.clear_estimate(minion, 1000.0)["targets"] == objective.clear_estimate(
        {k: v for k, v in minion.items() if k != models.COND_CHAIN_FIELD}, 1000.0)["targets"]


def _overlay_skills() -> Path | None:
    root = Path(__file__).resolve().parents[1] / "data" / "pob-data-1_0"
    current = root / "current.txt"
    if not current.is_file():
        return None
    skills = root / current.read_text().strip() / "Data" / "Skills"
    return skills if skills.is_dir() else None


def test_cond_chain_skills_are_every_overlay_skill_carrying_the_stats():
    skills = _overlay_skills()
    if skills is None:
        pytest.skip("no 1.0 overlay data here")
    found = set()
    for path in skills.glob("*.lua"):
        text = path.read_text(encoding="utf-8")
        for block in re.split(r'\nskills\["', text)[1:]:
            if any(s in block for s in (models.AMBUSH_CHAINS_STAT, models.POISONED_CHAINS_STAT,
                                        models.SHOCKED_CHAINS_STAT)):
                found.add(re.search(r'\n\tname = "([^"]+)"', block).group(1))
    assert found == set(models.COND_CHAIN_SKILLS)


def test_ailing_share_adds_the_other_skills_ailments():
    # Shockchain Arrow never Shocks itself (its own chance 0): another skill's 1 Shock-second a second over a 6-member
    # pack afflicts each member 1/6, any of 3 living 1 - (5/6)^3
    share, how = models.ailing_share(0.0, 4.0, 1.0, 6.0, 2.0, 10.0, others=1.0, others_how="Spark")
    assert share == pytest.approx(1 - (5 / 6) ** 3) and "Spark" in how
    assert models.ailing_share(0.0, 4.0, 1.0, 6.0, 2.0, 10.0)[0] == 0.0
    both = models.ailing_share(0.5, 4.0, 1.0, 6.0, 2.0, 10.0, others=1.0)[0]
    own = models.ailing_share(0.5, 4.0, 1.0, 6.0, 2.0, 10.0)[0]
    assert both == pytest.approx(1 - (1 - own) * (5 / 6) ** 3)
