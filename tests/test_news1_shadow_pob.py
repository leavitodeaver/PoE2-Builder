"""NEWS1 (R10, the 1.0 Shadow lane): checks that boot PoB (real PoB, short)."""

from __future__ import annotations

import pytest

from builder import preview
from builder.request.schema import BuildRequest

DAGGER = "Rarity: Normal\nCinquedea\n"


@pytest.fixture(scope="module")
def engine():
    from builder.pob.engine import PobEngine

    made = PobEngine()
    preview.install(made, BuildRequest(preview_1_0=True))
    yield made
    made.close()


def _hit(engine, skill: str) -> dict:
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw=DAGGER)
    engine.call("addSkillGroup", text=skill, main=True)
    return engine.call("stats", fields=["TotalDPS", "MainHand.AverageHit", "Speed"])


def test_pob_scores_shadow_extraction_from_its_1_0_numbers(engine):
    # poe2db 8 Dec (provisional): 122% a hit (the second hit: skills.py), 55% of base; Shadow Assault 78% at 110%
    extraction = _hit(engine, "Shadow Extraction 13/0 1")
    assault = _hit(engine, "Shadow Assault 13/0 1")
    assert extraction["TotalDPS"] > 0
    assert extraction["MainHand.AverageHit"] / assault["MainHand.AverageHit"] == pytest.approx(122 / 78, rel=0.02)
    assert extraction["Speed"] / assault["Speed"] == pytest.approx(55 / 110, rel=0.02)


def test_pob_scores_trap_skills_on_the_two_published_trap_weapons_only(engine):
    # AUDIT67 A67-9: Rune Gear / Miracle Apparatus carry poe2db's numbers (provisional); a plain trap base has none.
    from builder.preview import traps

    traps.install(engine)
    traps.install(engine)  # (a repeat is a no-op)
    uniques = {u["name"]: u for u in preview.unique_rows()}

    def trap(raw: str, skill: str) -> dict:
        engine.call("newBuild")
        engine.call("setLevel", level=90)
        engine.call("addItem", raw=raw)
        engine.call("addSkillGroup", text=skill, main=True)
        return engine.call("stats", fields=["TotalDPS", "MainHand.AverageHit", "Speed"])

    rune = trap(uniques["Rune Gear"]["raw"], "Fire Trap 13/0 1")
    assert rune["TotalDPS"] > 0
    # cooldown 6 s (2 stored uses recharge one at a time): one throw every 6 s on a long fight (PoB's cooldown cap)
    assert rune["Speed"] == pytest.approx(1 / 6, rel=0.01)
    shrapnel = trap(uniques["Rune Gear"]["raw"], "Shrapnel Trap 1/0 1")
    assert shrapnel["TotalDPS"] > 0 and shrapnel["Speed"] == pytest.approx(1 / 3, rel=0.01)
    brazier = trap(uniques["Miracle Apparatus"]["raw"], "Fire Trap 13/0 1")
    # Miracle Apparatus: its 14-19 base plus 18-35 added hits harder than Rune Gear's 19-32
    assert brazier["TotalDPS"] > 0 and brazier["MainHand.AverageHit"] > rune["MainHand.AverageHit"]
    plain = trap("Rarity: Normal\nClay Trap\n", "Fire Trap 13/0 1")
    assert (plain.get("TotalDPS") or 0) == 0  # (no published damage: PoB disables it, never a guess)
    dagger = trap("Rarity: Normal\nCinquedea\n", "Fire Trap 13/0 1")
    assert (dagger.get("TotalDPS") or 0) == 0  # (a trap skill needs a trap)


def test_whispers_of_the_damned_cries_on_its_cooldown_and_feeds_the_main_attack(engine):
    # 1.0.0 line 113: a damage-free Warcry in PoB (cost, 0.8 s, 6 s cooldown); its effect is whispers.py's.
    from types import SimpleNamespace

    from builder.preview import whispers

    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addItem", raw=DAGGER)
    engine.call("addSkillGroup", text="Viper Strike 13/0 1", main=True)
    engine.call("addSkillGroup", text="Whispers of the Damned 13/0 1", main=False)
    stats = engine.call("stats", fields=["TotalDPS", "Speed", "HitChance"])
    build = SimpleNamespace(call=engine.call)
    mods, notes = whispers.whispers_model(build, SimpleNamespace(name="Viper Strike"), stats)
    assert len(mods) == 1 and mods[0]["name"] == "DamageGainAsChaos", notes
    # one cry every 6 s, 2 Empowered Attacks a cry (a Unique's 20 Power), over Viper Strike's uses a second
    share = min(1.0, (1 / 6) * 2 / stats["Speed"])
    assert mods[0]["value"] == pytest.approx(42 * share, rel=0.02)
