"""(FIXUP4 row 3; GEMR5's bridge note, an UNDERCOUNT) useRates rows carry each group's BleedChancePerHit and
PoisonChancePerHit. assumptions' Life Remnant / Bleeding-kill rows (row.get("BleedChancePerHit")) and conditions
.side_hit_rows' "bleed" read them from the rows, which never held them (0 always). PoB writes <Ailment>ChancePerHit with
the ailment's outputs (CalcOffence 5226); without them the bridge takes PoB's formula over the hands' OnHit / OnCrit
chances (pickStats, FIXUP3's per-hand path). Pure: the bridge's source and the readers' keys."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_the_rows_carry_the_per_hit_chances_with_the_hands_fallback():
    text = (ROOT / "engine" / "bridge.lua").read_text(encoding="utf-8")
    start = text.index('"AreaOfEffectMod", "AreaOfEffectRadius", "SealCooldown", "SealMax",')
    loop = text[start:start + 2500]
    assert '"BleedChancePerHit", "PoisonChancePerHit" }) do' in loop
    assert 'field:match("ChancePerHit$")' in loop
    assert 'pickStats(output, { ail .. "ChanceOnHit", ail .. "ChanceOnCrit" })' in loop
    assert "onHit * (1 - crit)" in loop


def test_the_readers_read_the_rows_key():
    a = (ROOT / "builder" / "search" / "assumptions.py").read_text(encoding="utf-8")
    c = (ROOT / "builder" / "search" / "conditions.py").read_text(encoding="utf-8")
    assert a.count('row.get("BleedChancePerHit")') >= 2 and 'row.get("BleedChancePerHit")' in c
