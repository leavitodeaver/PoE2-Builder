"""PARSE7: the 1.0 item lines lane (AUDIT98's A67-355 / A67-357 / A67-363 on parse-3, then the triggered-skill lines)."""
from __future__ import annotations

import inspect

import pytest

from builder.search import assumptions, boss_hits, parse5_lines

SEEN = {"enemySkillTime": 0.9, "EvadeChance": 20, "EffectiveBlockChance": 10, "EffectiveProjectileBlockChance": 10,
        "_boss": None}


def test_cost_hits_is_the_defence_cadence_not_the_benefit_pace():
    rate, how = parse5_lines.cost_hits(SEEN)
    assert rate == pytest.approx(boss_hits.landing_hits(SEEN))
    assert "defence cadence" in how
    # the benefit pace counts fewer hits (LOW, "Not for defences"): a loss or cost read at it is too rare
    assert boss_hits.gain_hits(SEEN)[0] < rate


def test_daresso_losses_at_the_cost_cadence():
    """A67-355 (AUDIT98 404v): Daresso's Dance is lost per damaging hit, a cost: read at cost_hits, not gain_hits."""
    src = inspect.getsource(assumptions.Assumptions.models)
    call = src[src.index("p5_dance.daresso_model("):]
    call = call[:call.index("hand_mods, hand_notes")]
    assert "p5_dance.cost_hits(dance_seen)" in call and "gain_hits" not in call
    gain = "Gain 1 Daresso's Dance whenever you Consume a Frenzy Charge"
    lose = "Lose 1 Daresso's Dance when you take damage from a Hit"
    cost = parse5_lines.cost_hits(SEEN)
    benefit = boss_hits.gain_hits(SEEN)
    at_cost = parse5_lines.daresso_model([gain, lose], 0.5, "f", *cost)[0][0]["scale"]
    at_benefit = parse5_lines.daresso_model([gain, lose], 0.5, "f", *benefit)[0][0]["scale"]
    assert at_cost < at_benefit  # more losses, fewer stacks: the old pace overcounted


def test_self_armour_cut_reads_its_own_cost_share():
    """A67-357 (AUDIT98 404v): own_break's taken-Break share for the Armour cut (a cost) is read at the cost cadence;
    Divine Strikes (a gain) keeps the benefit pace."""
    src = inspect.getsource(assumptions.Assumptions.models)
    assert "parse5_lines.self_armour_model(texts, p5_cost, p5_cost_how)" in src
    assert "parse5_lines.cost_hits(p5_seen)[0] * p5_kind_share" in src
    taken = ["Hits against you Break Armour equal to 50% of Physical Damage"]
    lo = parse5_lines.own_break(taken, 2000, 0, boss_hits.gain_hits(SEEN)[0], 400)[0]
    hi = parse5_lines.own_break(taken, 2000, 0, parse5_lines.cost_hits(SEEN)[0], 400)[0]
    assert hi > lo


def test_parse6_crit_blend_drops_only_the_crit_overrides():
    """A67-363 (AUDIT98 404x): PARSE6's crit blend replaces Nebuloch's / the Shrines' CritChance overrides only; The
    Hammer of Faith's Skill Speed INC mods (SHRINE_TAG) stay."""
    src = inspect.getsource(assumptions.Assumptions.models)
    assert 'm.get("tag") in (NEBULOCH_TAG, SHRINE_TAG)\n' in src
    assert 'and m.get("name") == "CritChance")]' in src
    assert 'hand_mods = [m for m in hand_mods if m.get("tag") not in (NEBULOCH_TAG, SHRINE_TAG)]' not in src
