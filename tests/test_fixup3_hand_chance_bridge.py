"""(FIXUP3, an UNDERCOUNT on every Attack) PoB writes every <X>ChanceOnHit / OnCrit of an Attack per hand only (its
combineStat list combines none of them), so bridge.lua's stats read (pickStats) and its per-group rows (useRates) fall back
to the hands for every such field, not only Chill. Real PoB POE2T30313 / 30317: Perfect Strike's plain BleedChanceOnHit 30 /
PoisonChanceOnHit 40 (empty before). Guard: no PoB."""

from __future__ import annotations

import re
from pathlib import Path

BRIDGE = Path(__file__).resolve().parents[1] / "engine" / "bridge.lua"
COMBINE = Path(__file__).resolve().parents[1] / "vendor" / "PathOfBuilding-PoE2" / "src" / "Modules" / "CalcOffence.lua"


def test_pick_stats_falls_back_to_the_hands_for_every_chance_field():
    text = BRIDGE.read_text(encoding="utf-8")
    body = text[text.index("local function pickStats("):]
    body = body[:body.index("\nend")]
    assert 'field:match("^%u%l+ChanceOnHit$") or field:match("^%u%l+ChanceOnCrit$")' in body
    for name in ("BleedChanceOnHit", "PoisonChanceOnCrit", "KnockbackChanceOnHit", "ChillChanceOnHit"):
        assert re.match(r"^[A-Z][a-z]+ChanceOn(Hit|Crit)$", name)


def test_use_rate_rows_read_the_hands_too():
    text = BRIDGE.read_text(encoding="utf-8")
    i = text.index('"AreaOfEffectMod", "AreaOfEffectRadius", "SealCooldown", "SealMax",')  # (FIXUP4 ccdc37eb6 added fields after it)
    assert 'field:match("ChanceOn%u%l+$")' in text[i:i + 600] and "pickStats(output, { field })" in text[i:i + 600]


def test_pob_combines_no_chance_on_hit_field():
    """The premise: combineStat never names an OnHit / OnCrit chance (else the plain field would be filled)."""
    if not COMBINE.exists():
        return
    calls = re.findall(r'combineStat\(([^)]*)\)', COMBINE.read_text(encoding="utf-8"))
    assert calls and not any("ChanceOn" in c for c in calls)
