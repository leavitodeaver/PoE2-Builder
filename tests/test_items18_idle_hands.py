"""ITEMS18 (ITEMS16's stale list, row 4): Idle Hands under 1.0 reads the live lines (items10.UNIQUE_TEXT_10 swaps).

Live (poe.ninja Conquerors, 13 Dec, 2,210 listings): +(30-50) to Evasion Rating, +(30-50) to maximum Energy Shield,
+(15-25) to Intelligence and the Full Mana lines; no "% increased Evasion Rating" and no Accuracy line (an attack DPS
OVERCOUNT while it stood). PoB's 1.0 overlay (27404403) still carries the older two. Pure: no PoB."""

from __future__ import annotations

from builder.data import GameData


def idle_hands() -> list[str]:
    return next(u["raw"] for u in GameData().uniques if u["name"] == "Idle Hands").split("\n")


def test_1_0_reads_the_live_lines(monkeypatch):
    monkeypatch.delenv("POE2_RULES", raising=False)
    raw = idle_hands()
    assert "{range:0.5}+(30-50) to Evasion Rating" in raw and "{range:0.5}+(30-50) to maximum Energy Shield" in raw
    assert not [line for line in raw if "Accuracy" in line or "increased Evasion Rating" in line]
    assert "12% increased Skill Speed while on Full Mana" in raw and "Grants Skill: Level (1-20) Idle Hands" in raw


def test_0_5_keeps_pobs_text(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    raw = idle_hands()
    assert "{range:0.5}+(60-100) to Accuracy Rating" in raw and "25% increased Attack Speed while on Full Mana" in raw
