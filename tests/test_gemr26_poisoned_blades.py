"""GEMR26 (GEMR25 R2-5, an UNDERCOUNT): Blade Vortex's 1.0 "Blades Extracted from Poisoned targets Poison on Hit, with
500% more Magnitude" (blade_vortex_poisoned_blades_have_poison_effect_+%_final 500): PoisonChance BASE 100 and
AilmentMagnitude MORE 500 (Poison) on the main skill while the boss is Poisoned, only with ANOTHER Poison chance on the
skill (the seed gate: its own 100% can't Poison the boss first). Pure: stand-ins, no PoB."""
from __future__ import annotations

from types import SimpleNamespace

from builder.preview import vortex

MAIN = SimpleNamespace(name="Blade Vortex")


def _build(seed):
    asked = []

    def call(what, **kw):
        asked.append((what, kw))
        if what == "poisonChanceLeftOut":
            return {"chance": seed, "found": True}
        raise AssertionError(what)
    return SimpleNamespace(call=call), asked


def test_no_other_poison_source_no_mods():
    build, asked = _build(0.0)
    mods, how = vortex.poisoned_blade_mods(build, MAIN)
    assert mods == [] and "no other Poison source" in how
    # (the trap: the read leaves out the blades' own source, so their 100% can't seed itself)
    assert asked == [("poisonChanceLeftOut", {"leaveOut": "Assumption:PoisonedBlades"})]


def test_a_seed_adds_the_chance_and_the_magnitude_under_poisoned():
    build, _ = _build(20.0)
    mods, how = vortex.poisoned_blade_mods(build, MAIN)
    got = [(m["name"], m["type"], m["value"], m.get("skill"), m.get("enemyCondition"), m.get("keywordFlags"), m.get("tag"))
           for m in mods]
    assert got == [("PoisonChance", "BASE", 100.0, "Blade Vortex", "Poisoned", None, "PoisonedBlades"),
                   ("AilmentMagnitude", "MORE", 500.0, "Blade Vortex", "Poisoned", ["Poison"], "PoisonedBlades")]
    assert "20%" in how and "500% more Magnitude" in how


def test_a_failed_read_counts_no_seed():
    def call(what, **kw):
        raise RuntimeError("no bridge")
    mods, _ = vortex.poisoned_blade_mods(SimpleNamespace(call=call), MAIN)
    assert mods == []
