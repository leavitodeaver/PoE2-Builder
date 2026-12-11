"""RECHECK2 (11 Dec 2026): pure tests for the 1.0 readings re-checked against the installed build 27312575."""
from __future__ import annotations

import pytest


def test_poison_on_you_lasts_4_seconds_under_1_0(monkeypatch):
    """KeywordPopups Poison "lasts 4 seconds by default" and GameConstants BasePoisonDuration 4 in 27312575 (0.5: 2 s in
    both). A Poison on you (an item's "+N% chance to be Poisoned" downside) lasts 4 s under the 1.0 rules, 2 s under 0.5's;
    the share a second (PoisonHitDamagePercentPerMinute 1200 = 20%) is unchanged."""
    from builder.search import boss_hits

    monkeypatch.setattr(boss_hits, "skill_hits", lambda name=None, adds=False: [])
    monkeypatch.setattr(boss_hits, "kind_hit", lambda stats, kind, name=None: (1.0 if kind == "Physical" else 0.0, 0.0))
    monkeypatch.setattr(boss_hits, "type_shares", lambda name: {"Physical": 1.0})
    monkeypatch.setattr(boss_hits, "mean_hits", lambda name: {"Physical": 1000.0})
    monkeypatch.setattr(boss_hits, "land_share", lambda stats: 1.0)
    monkeypatch.setattr(boss_hits, "deflect_kept", lambda stats, what: (1.0, ""))
    monkeypatch.setattr(boss_hits, "life_reach", lambda stats, kind="Physical": (1.0, 1.0, ""))
    texts, stats = ["+20% chance to be Poisoned"], {"enemySkillTime": 2.0}

    def length() -> float:
        notes = boss_hits.self_ailments(texts, stats)[3]
        return next(n[boss_hits.DOT_UPTIME_KEY][2] for n in notes if boss_hits.DOT_UPTIME_KEY in n)

    monkeypatch.setenv("POE2_RULES", "1.0")
    assert boss_hits.poison_seconds() == 4.0 and length() == pytest.approx(4.0)
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert boss_hits.poison_seconds() == 2.0 and length() == pytest.approx(2.0)


def test_movement_speed_penalty_lines_have_one_owner():
    """(RECHECK2, the manager 10:32: an overcount risk) the plain "N% increased / reduced / more / less Movement Speed
    Penalty from using Skills while moving" lines belong to POBAFIX5's model entry alone; no-effect-movement-speed keeps
    the conditional wordings and the other movement-only lines."""
    import re
    from pathlib import Path

    import yaml

    root = Path(__file__).resolve().parents[1] / "ledger" / "entries"
    entries = {e["id"]: e for f in ("models-pobafix5.yaml", "pob-gaps-no-effect.yaml")
               for e in yaml.safe_load((root / f).read_text(encoding="utf8"))}
    model = re.compile(entries["model-pobafix5-action-move-penalty-lines"]["match"])
    none = re.compile(entries["no-effect-movement-speed"]["match"])
    for line in ("5% increased Movement Speed Penalty from using Skills while moving",
                 "(10-15)% reduced Movement Speed Penalty from using Skills while moving",
                 "40% less Movement Speed Penalty from using Skills while moving"):
        assert model.search(line) and not none.search(line), line
    for line in ("5% reduced Movement Speed Penalty from using Fire Skills while moving", "10% increased Movement Speed",
                 "20% reduced Movement Speed Penalty from using Skills while moving while Actively Blocking"):
        assert none.search(line) and not model.search(line), line


def test_knight_and_master_at_arms_carry_recheck5s_level_20_rows():
    """(RECHECK2 reconciliation, the manager 10:33) recheck-5's level-20 values kept as rows under recheck-2's keys."""
    from builder.preview import knight, master_at_arms as maa

    assert knight.L20_PCT == {"explosion": 1168.0, "wave": 250.0, "Maraketh Standard": 217.0, "Karui Standard": 507.0,
                              "Kalguuran Standard": 195.0}
    assert set(knight.L20_PCT) == set(knight.L15_PCT) == set(knight.L1_PCT)
    assert knight.growth_rows(196.0, "wave") == "level 1 80, level 20 250"
    assert maa.THROWN_L20["Flare"] == 163.0 and set(maa.THROWN_L20) == set(maa.THROWN_L15)
