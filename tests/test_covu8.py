"""COVU8: Zealous Inquisition's kill explosion against the boss presets' adds (models.zealous_explode_model). Pure."""
from __future__ import annotations

from pathlib import Path

import pytest

from builder.search import bosses, models

ROOT = Path(__file__).resolve().parents[1]
LINES = ["10% chance for Enemies you Kill to Explode, dealing 100%", "of their maximum Life as Physical Damage",
         "Chance is doubled against Undead and Demons"]
KING, ATZIRI = "The King in the Mists", "Atziri, the Red Queen"


def run(boss, lines=LINES, armour=None, phys=0.0):
    armour = bosses.defence_vars(boss)["enemyArmour"] if armour is None else armour
    return models.zealous_explode_model(lines, boss, armour, phys)


def test_no_line_no_output():
    assert models.zealous_explode_model(["Chance is doubled against Undead and Demons"], KING, 0, 0) == ([], [])


def test_lone_boss_zero_with_note():
    mods, notes = run("Arbiter of Ash")
    assert mods == [] and notes[0]["value"] == "0 DPS" and "no killable adds" in notes[0]["basis"]


@pytest.mark.parametrize("boss", [KING, ATZIRI])
def test_presets_headline_zero_today_play_row_positive(boss):
    # the King's totems: none recorded within 2.2 m + 0.4 m; Atziri's acolytes: no placement data
    mods, notes = run(boss)
    assert mods == [] and notes[0]["value"] == "0.0 DPS"
    assert "every exploding add beside the boss" in notes[0]["basis"]
    assert "without it 0" in notes[0]["play"]


def test_king_play_row_value():
    # 2 totems / 25 s x 43% x 10% x 1,318 Life less Armour 7,829 / (7,829 + 13,180)
    rate, raw, armour = 2 * 0.43 / 25, 1318.0, bosses.defence_vars(KING)["enemyArmour"]
    want = rate * 0.10 * raw * (1 - armour / (armour + 10 * raw))
    basis = run(KING)[1][0]["basis"]
    assert f"beside the boss {want:,.1f} DPS" in basis


def test_adds_not_doubled_construct_humanoid():
    assert "Construct, not Undead or Demon: not doubled" in run(KING)[1][0]["basis"]
    assert "Humanoid, not Undead or Demon: not doubled" in run(ATZIRI)[1][0]["basis"]


def test_reach_counts_when_placement_allows(monkeypatch):
    king = bosses.PRESETS[KING]
    near = king.kills[0]._replace(near=((1.0, 0.5),))
    monkeypatch.setitem(bosses.PRESETS, KING, king._replace(kills=(near,)))
    mods, notes = run(KING, armour=0)
    want = 2 * 0.43 / 25 * 0.5 * 0.10 * 1318.0
    assert abs(models.added_total(mods) - want) < 0.01  # (the bridge keeps hundredths)


def test_doubled_on_demon_add(monkeypatch):
    monkeypatch.setitem(models.ZEALOUS_ADD_CATEGORY, "Affliction Totem", "Demon")
    with_line = run(KING, armour=0)[1][0]["basis"]
    without = run(KING, lines=LINES[:2], armour=0)[1][0]["basis"]
    assert "Demon, doubled: 20%" in with_line and "Demon: 10%" in without


def test_ledger_entry_present():
    text = (ROOT / "ledger" / "entries" / "items-covu8.yaml").read_text(encoding="utf-8")
    assert f"id: {models.ZEALOUS_ENTRY}" in text


WHISPERS = [{"source": "passive:As the Whispers Demand", "text": "Grants Skill: Ritual Sacrifice"}]


def test_whispers_needs_the_node():
    assert models.whispers_modifier_model([{"source": "passive:X", "text": "Grants Skill: Ritual Sacrifice"}],
                                          82, 5, 60) == ([], [])


def test_whispers_pool_and_mean():
    pool = models.whispers_pool()
    assert len(pool) == 68 and len(models.whispers_pool(every=True)) == 119  # (1.0 added "Always Impale" to the pool, U325)
    mean = models.whispers_average(pool, {"stat", "ally_aura"})
    # four "gain 40% as extra" mods, Increased Speed (30%) + Haste Aura (R99-2: the twin's 25%), +300% crit chance, over 68
    assert mean[("DamageGainAsFire", "BASE")] == pytest.approx(40 / 68)
    assert mean[("Speed", "INC")] == pytest.approx((30 + 25) / 68)
    assert mean[("CritChance", "INC")] == pytest.approx(300 / 68)
    assert mean[("PhysicalDamage", "INC")] == pytest.approx(40 / 68)  # the aura buffs its owner (R99-2)
    assert mean[("LifeGainAsEnergyShield", "BASE")] == pytest.approx((25 + 30) / 68)
    lower = models.whispers_average(pool, {"stat", "ally_aura"}, twin=False)
    assert lower[("Speed", "INC")] == pytest.approx((30 + 20) / 68)  # the keyword text's 20%: the lower row


@pytest.mark.parametrize("duration,fight,uptime", [(82, 60, 1.0), (82, 164, 0.5), (0, 60, 0.0)])
def test_whispers_uptime_from_the_build(duration, fight, uptime):
    mods, notes = models.whispers_modifier_model(WHISPERS, duration, 5, fight)
    speed = sum(m["value"] for m in mods if m["name"] == "Speed")
    assert speed == pytest.approx(round(55 / 68 * uptime, 5), abs=1e-4)
    assert notes[0]["entry"] == models.WHISPERS_ENTRY and "without it 0" in notes[0]["play"]


def test_every_stab_in_the_fight_renews_the_modifier():
    """(U223) Kept up once per its duration: up all fight, not run out after the first stab."""
    def speed(**kw):
        mods, notes = models.whispers_modifier_model(WHISPERS, 82, 5, 328, **kw)
        return sum(m["value"] for m in mods if m["name"] == "Speed"), notes[0]["basis"]
    once, words = speed()
    assert once == pytest.approx(55 / 68 * 0.25, abs=1e-4) and "renew it" not in words
    kept, words = speed(again=1 / 82 - 1 / 328)  # (three stabs in the fight after the one before it)
    assert kept == pytest.approx(55 / 68, abs=1e-4) and "20% of your maximum Life" in words
    assert speed(again=2.0)[0] == pytest.approx(kept)  # (more only replace it)


def test_whispers_ledger_entry():
    text = (ROOT / "ledger" / "entries" / "items-covu8.yaml").read_text(encoding="utf-8")
    assert f"id: {models.WHISPERS_ENTRY}" in text
