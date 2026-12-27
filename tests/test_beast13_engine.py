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


def test_silverfist_has_1_0s_crit_and_no_extra_crit_damage(build):
    """(E0, 25 Dec) PoB's data is 1.0.1's (the live overlay): Mighty Silverfist's critChance is 15 there and its modList has
    no CritMultiplier, so BEAST_CRIT_10 changes nothing and both rule readings give the data's own 15%."""
    held = build.engine.lua.run(f'''local m = data.minions["{SILVERFIST}"]; local n = 0
        for _, mod in ipairs(m.modList) do if mod.name == "CritMultiplier" then n = n + 1 end end
        return m.critChance .. " " .. n''', "silverfist")
    assert (b"".join(held) if isinstance(held, list) else held) == b"15 0"
    old, new = reading(build, SILVERFIST, "0.5"), reading(build, SILVERFIST, "1.0")
    assert new["Minion.TotalDPS"] > 0 and old["Minion.CritChance"] == new["Minion.CritChance"] == pytest.approx(15.0)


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


def _data_mod(build, monster: str, name: str, kind: str, back: bool = False) -> int:
    """Take the live data's own mod (name, kind) out of the monster's modList, or put its whole list back; how many went."""
    code = "\n".join([
        f'local m = data.minions["{monster}"]',
        'E0_KEPT = E0_KEPT or { }',
        f'if {"true" if back else "false"} then m.modList = E0_KEPT["{monster}"]; return "0" end',
        f'E0_KEPT["{monster}"] = m.modList',
        'local rest = { }',
        f'for _, mod in ipairs(m.modList) do if not (mod.name == "{name}" and mod.type == "{kind}") then table.insert(rest, mod) end end',
        'local gone = #m.modList - #rest',
        'm.modList = rest',
        'return tostring(gone)'])
    answer = build.engine.lua.run(code, "e0_data_mod")
    return int(b"".join(answer) if isinstance(answer, list) else answer)


@pytest.mark.parametrize("monster, name, kind, swap, least", [
    (ASHAR, "DamageGainAsChaos", "BASE", {"chaos": 50}, 1.0),
    # (POE2T20800: 345.1 -> 498.6, 1.44x: PoB's more Physical also reaches the damage Chetza gains from its Physical)
    (CHETZA, "PhysicalDamage", "MORE", {"physical": 30}, 1.2),
])
def test_a_tamed_mod_counts_once_from_the_data_or_from_the_bridge(build, monster, name, kind, swap, least):
    """1.0.0 lines 733-737: the tamed Ashar gains 50% of its damage as Chaos, the tamed Chetza deals 30% more Physical.
    (E0, 25 Dec: PoB's data is 1.0.1's and carries both mods.) The data's mod alone, with the bridge's own beside it, or
    the bridge's alone over data without it: the same DPS each time (RECHECK2B, AUDIT80 A80-9: never 100% Chaos / x1.69)."""
    off = {key: 0 for key in swap}
    data_only, both = reading(build, monster, "1.0", **off), reading(build, monster, "1.0", **swap)
    try:
        assert _data_mod(build, monster, name, kind) == 1  # (the live data's own)
        bare, bridge_only = reading(build, monster, "1.0", **off), reading(build, monster, "1.0", **swap)
    finally:
        _data_mod(build, monster, name, kind, back=True)
    assert data_only["Minion.TotalDPS"] > least * bare["Minion.TotalDPS"] > 0
    assert both["Minion.TotalDPS"] == pytest.approx(data_only["Minion.TotalDPS"], rel=1e-6)
    assert bridge_only["Minion.TotalDPS"] == pytest.approx(data_only["Minion.TotalDPS"], rel=1e-6)
