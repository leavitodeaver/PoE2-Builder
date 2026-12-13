"""BEAST13 on real PoB (R10): bridge.installBeastDamage10 under the 1.0 rules.
- 1.0.0 line 875: a Tamed Companion's "Hidden Level Scaling" (ally / monster damage table ratio) moves from ALL its damage
  to its base Physical Attack Damage only; the 1.25 stays on all damage.
- 1.0.0 lines 1593-1595: Mighty Silverfist tamed: 15% base crit (was 25%), no extra Critical Hit Damage.
- 1.0.0 lines 733-737 (RECHECK2, 27312575's Mods TamedMonsterDamageAsChaos / TamedMonsterMorePhysicalDamage): tamed Ashar loses its
  Impale chance and gains 50% of damage as extra Chaos; tamed Chetza deals 30% more Physical
  (PoB shows no Minion Impale chance stat, so only the Chaos gain is read).
One engine; bridge.setBeastDamage10 holds the rule reading per call (rules "0.5" / "1.0")."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

SILVERFIST = "Metadata/Monsters/Quadrilla/QuadrillaBossMinion1"
ASHAR = "Metadata/Monsters/MarakethSanctumTrial/Boss/Shakari/ShakariMinion1_"
FIELDS = ["Minion.TotalDPS", "Minion.CritChance"]
CASTER = "Metadata/Monsters/BrineMaiden/BrineMaiden"  # (Brine Maiden, a Beast: its spell MPSBrineMaidenIceProjectile)
CASTER_SPELLS = ("MPSBrineMaidenIceProjectile", "GSStarFishSpitImpact")


@pytest.fixture(scope="module")
def build():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()  # LuaJIT's Lua errors are Windows exceptions PoB's pcall catches
    engine = PobEngine()
    payload = make_payload(BuildRequest(main_skill="Raise Zombie", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Raise Zombie"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    yield search.build
    engine.call("setBeastDamage10")
    if enabled:
        faulthandler.enable()


def reading(build, monster: str, rules: str, **swap) -> dict:
    build.call("setBeastDamage10", rules=rules, **swap)
    index = build.set_group(gems=[{"name": "Tamed Companion", "level": 20}], fullDPS=True)["index"]
    build.call("setMonster", index=index, id=monster)
    build.call("setGroup", index=index, main=True, fullDPS=True, fields=[])
    build.call("recalc")
    out = {f: models.number(v) for f, v in build.call("stats", fields=FIELDS).items()}
    build.remove_group(index)
    print("BEAST13", monster.rsplit("/", 1)[-1], rules, swap, out)
    return out


def test_silverfist_loses_crit_and_spell_scaling_under_1_0(build):
    old = reading(build, SILVERFIST, "0.5")
    new = reading(build, SILVERFIST, "1.0")
    assert old["Minion.TotalDPS"] > 0
    assert new["Minion.CritChance"] < old["Minion.CritChance"]
    assert new["Minion.TotalDPS"] < old["Minion.TotalDPS"]


def test_ashar_swaps_impale_for_chaos_under_1_0(build):
    old = reading(build, ASHAR, "0.5")
    zero = reading(build, ASHAR, "1.0", chaos=0)
    new = reading(build, ASHAR, "1.0", chaos=50)  # (RECHECK2: TamedMonsterDamageAsChaos 50 at 1.0, 27312575)
    # an attack beast keeps the ratio on its base hit: the 1.0 change alone moves it little (POE2T17200: 496.1 -> 496.4)
    assert abs(zero["Minion.TotalDPS"] - old["Minion.TotalDPS"]) < 0.1 * old["Minion.TotalDPS"]
    assert new["Minion.TotalDPS"] > zero["Minion.TotalDPS"] > 0


def caster_spell_hits(build, rules: str) -> dict:
    build.call("setBeastDamage10", rules=rules)
    index = build.set_group(gems=[{"name": "Tamed Companion", "level": 20}], fullDPS=True)["index"]
    build.call("setMonster", index=index, id=CASTER)
    build.call("setGroup", index=index, main=True, fullDPS=True, fields=[])
    out = {}
    for skill in CASTER_SPELLS:
        got = build.call("minionSkillHit", index=index, skill=skill)
        out[skill] = models.number(got.get("AverageHit"))
        print("BEAST13 caster", rules, skill, got)
    build.remove_group(index)
    return out


def test_a_casting_beast_loses_the_hidden_scaling_under_1_0(build):
    old, new = caster_spell_hits(build, "0.5"), caster_spell_hits(build, "1.0")
    hit = [s for s in CASTER_SPELLS if old[s] > 0]
    assert hit, old
    for skill in hit:  # gem 20 = minion level 40: ally / monster 2.27, so ~0.44 of the 0.5 hit
        assert 0 < new[skill] < 0.7 * old[skill], (skill, old[skill], new[skill])


CHETZA = "Metadata/Monsters/Bird2/MutantBird2Minion2"


def test_chetza_gains_its_more_physical_under_1_0(build):
    """(RECHECK2) the tamed Chetza's TamedMonsterMorePhysicalDamage (active_skill_physical_damage_+%_final 30, the
    installed 1.0's Mods) raises its DPS over the 0 row; the default value table is 50 / 30 (test_recheck2_p4)."""
    zero = reading(build, CHETZA, "1.0", physical=0)
    new = reading(build, CHETZA, "1.0", physical=30)
    assert new["Minion.TotalDPS"] > zero["Minion.TotalDPS"] > 0
    # (POE2T20800: 345.1 -> 498.6, 1.44x: PoB's more Physical also reaches the damage Chetza gains from its Physical,
    # so no 1.3x ceiling holds)
    assert new["Minion.TotalDPS"] >= 1.2 * zero["Minion.TotalDPS"]


def _overlay(build, monster: str, line: str | None) -> None:
    """Put (line) or take back (None) a 1.0-overlay mod in the monster's own modList, as PoB's 1.0 Spectres.lua carries it."""
    code = "\n".join([
        f'local m = data.minions["{monster}"]',
        'local keep = { }',
        'for _, mod in ipairs(m.modList) do if mod.source ~= "RECHECK2B overlay" then table.insert(keep, mod) end end',
        'm.modList = keep',
        f'table.insert(m.modList, modLib.createMod({line}, "RECHECK2B overlay"))' if line else '',
        'return #m.modList'])
    build.engine.lua.run(code, "recheck2b_overlay")


@pytest.mark.parametrize("monster, line, swap", [
    (ASHAR, '"DamageGainAsChaos", "BASE", 50', {"chaos": 50}),
    (CHETZA, '"PhysicalDamage", "MORE", 30', {"physical": 30}),
])
def test_a_tamed_mod_the_1_0_data_carries_is_not_added_twice(build, monster, line, swap):
    """(RECHECK2B, AUDIT80 A80-9) with the 1.0 overlay's TamedMonster mod already in the monster's data, the bridge
    adds nothing: the same DPS as the bridge's own mod alone (not 100% Chaos / x1.69 Physical)."""
    zero = {key: 0 for key in swap}
    bare = reading(build, monster, "1.0", **zero)
    alone = reading(build, monster, "1.0", **swap)
    try:
        _overlay(build, monster, line)
        data_only = reading(build, monster, "1.0", **zero)  # (control: PoB reads the injected mod itself)
        overlaid = reading(build, monster, "1.0", **swap)
    finally:
        _overlay(build, monster, None)
    assert alone["Minion.TotalDPS"] > bare["Minion.TotalDPS"] > 0
    assert data_only["Minion.TotalDPS"] == pytest.approx(alone["Minion.TotalDPS"], rel=1e-6)
    assert overlaid["Minion.TotalDPS"] == pytest.approx(alone["Minion.TotalDPS"], rel=1e-6)
