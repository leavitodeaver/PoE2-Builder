"""RECHECK7: GGG's 1.0.0 Hotfix 4 / 5 (12 Dec 2026) lines, pure tests."""

import pytest

from builder.search import models, recovery, skeletons

IGNIFERIS_05_TEXT = "Every 4 seconds, Recover 1 Life for every 0.2 Life Recovery per second from Regeneration"
IGNIFERIS_10_TEXT = "Every 4 seconds, Recover 4 Life for every 0.2 Life Recovery per second from Regeneration"


def test_igniferis_reads_1_0_0cs_live_value_under_1_0(monkeypatch):
    """Hotfix 5's temporary 1 per 0.2 is gone: 1.0.0c ships GGG's corrected 4 Life per 0.5 regeneration every 4 s
    (FIXUP6; the 27434897 overlay's copies), whatever the copy's text (REGEN_BURST_LIVE_10). x1.6 the hotfix reading."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    assert recovery.REGEN_BURST_LIVE_10 == (4.0, 0.5)
    for line in (IGNIFERIS_05_TEXT, IGNIFERIS_10_TEXT,
                 "Every 4 seconds, Recover 4 Life for every 0.5 Life Recovery per second from Regeneration"):
        income = recovery.Income()
        recovery.regen_burst_income(income, [line], 50.0)
        assert income.rates["LifeOnEventRecovery"] == pytest.approx(50 / 0.5 * 4 / 4)  # 100 a second (was 62.5)


def test_igniferis_under_0_5_rules_reads_its_own_text(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    income = recovery.Income()
    recovery.regen_burst_income(income, [IGNIFERIS_10_TEXT], 50.0)
    assert income.rates["LifeOnEventRecovery"] == pytest.approx(50 / 0.2 * 4 / 4)


def test_igniferis_live_value_off_restores_the_export_reading(monkeypatch):
    """When GGG ships the corrected values: REGEN_BURST_LIVE_10 = None gives the copy's own numbers back."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    monkeypatch.setattr(recovery, "REGEN_BURST_LIVE_10", None)
    income = recovery.Income()
    recovery.regen_burst_income(income, [IGNIFERIS_10_TEXT], 50.0)
    assert income.rates["LifeOnEventRecovery"] == pytest.approx(50 / 0.2 * 4 / 4)


def test_shroud_is_held_from_the_open_screen_and_warned_when_named():
    """Hotfix 4 (TEMPORARY; the manager 04:21): Shroud can't kill with Hits nor inflict damaging ailments. The open
    screen and a free main choice don't offer it; a request that names it keeps it, with the WARNING."""
    assert "Shroud" in skeletons.SCREEN_HELD and "Shroud" not in skeletons.UNCAPPED_MAIN
    assert "Hotfix 4" in skeletons.SCREEN_HELD["Shroud"] and "can't finish a boss" in skeletons.SCREEN_HELD["Shroud"]
    assert skeletons.NAMED_MAIN_WARNINGS["Shroud"] == (
        "Shroud can't currently kill enemies with hits or inflict damaging ailments (GGG Hotfix 4, temporary): this "
        "build can't finish a boss with it")
    assert "Living Bomb" in skeletons.UNCAPPED_MAIN  # the entry there stays


def test_named_shroud_main_gets_the_warning_first_once():
    from types import SimpleNamespace

    from builder.search import run as run_mod

    calls = []
    fake = SimpleNamespace(request=SimpleNamespace(main_skill="Shroud"), ctx=object(), notes=["Priced on: x"])
    real = run_mod.enumerate_skeletons
    try:
        run_mod.enumerate_skeletons = lambda ctx, skills: (calls.append(skills) or ([], []))
        run_mod.Run.skeletons(fake, None)
        run_mod.Run.skeletons(fake, None)
    finally:
        run_mod.enumerate_skeletons = real
    assert calls == [["Shroud"], ["Shroud"]]
    assert fake.notes[0] == "WARNING: " + skeletons.NAMED_MAIN_WARNINGS["Shroud"] + "."
    assert sum(n.startswith("WARNING: Shroud") for n in fake.notes) == 1
    other = SimpleNamespace(request=SimpleNamespace(main_skill="Fireball"), ctx=object(), notes=[])
    run_mod.enumerate_skeletons, saved = (lambda ctx, skills: ([], [])), run_mod.enumerate_skeletons
    try:
        run_mod.Run.skeletons(other, None)
    finally:
        run_mod.enumerate_skeletons = saved
    assert other.notes == []


def _bridge_function(name: str) -> str:
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    start = text.index("bridge.SHROUD_SKILLS = ")
    end = text.index("\nend\n", text.index(f"function bridge.{name}()")) + len("\nend\n")
    return text[start:end]


def test_shroud_stat_sets_cannot_bleed_poison_or_ignite_in_pobs_luajit():
    """Hotfix 4: every Shroud stat set (1.0's ShroudPlayer, the preview's PreviewShroudPlayer) gets PoB's
    CannotBleed / CannotPoison / CannotIgnite (canDoAilment's flags), once; other skills untouched."""
    from builder.pob.engine import POB_DIR
    from builder.pob.lua import LuaState

    code = """
bridge = { }
modLib = { createMod = function(name, kind, value, source) return { name = name, type = kind, value = value,
  source = source } end }
data = { skills = { ShroudPlayer = { statSets = { { baseMods = { { name = "Keep" } } }, { } } },
  PreviewShroudPlayer = { statSets = { { } } }, Fireball = { statSets = { { } } } } }
""" + _bridge_function("installShroudNoAilments") + """
bridge.installShroudNoAilments()
bridge.installShroudNoAilments()
local function names(set)
  local out = { }
  for _, mod in ipairs(set.baseMods or { }) do out[#out + 1] = mod.name .. (mod.value == true and "" or "?") end
  return table.concat(out, ",")
end
return names(data.skills.ShroudPlayer.statSets[1]), names(data.skills.ShroudPlayer.statSets[2]),
  names(data.skills.PreviewShroudPlayer.statSets[1]), names(data.skills.Fireball.statSets[1])
"""
    lua = LuaState(POB_DIR / "runtime")
    try:
        got = lua.run(code, "shroud")
    finally:
        lua.close()
    assert got == [b"Keep?,CannotBleed,CannotPoison,CannotIgnite", b"CannotBleed,CannotPoison,CannotIgnite",
                   b"CannotBleed,CannotPoison,CannotIgnite", b""]


def test_the_bridge_installs_it_with_the_derived_patches():
    from pathlib import Path

    text = (Path(__file__).resolve().parents[1] / "engine" / "bridge.lua").read_text(encoding="utf-8")
    derived = text[text.index("local function installDerived()"):]
    assert "\tbridge.installShroudNoAilments()" in derived[:derived.index("\nend\n", derived.index("installCannotChill()"))]


def test_fairgraves_spectral_fire_note_says_the_explosion_cant_ignite():
    """Hotfix 4: Spectral Fire can't Ignite; the headline never counted that (the same mods), the note says so."""
    line = ["Attack Hits inflict Spectral Fire for 8 seconds"]
    stats = {"IgniteDPS": 400.0, "IgniteDuration": 4.0, "FireHitAverage": 4000.0, "IgniteEffMult": 0.6,
             "CombinedDPS": 1000.0}
    mods, notes = models.spectral_fire_mods(line, stats, True)
    assert mods == [{"kind": "Line", "line": "1% less Magnitude of Ignite", "scale": pytest.approx(40.0)}]
    basis = notes[0]["basis"]
    assert "can't Ignite again" in basis and "Hotfix 4" in basis and "not counted" in basis
