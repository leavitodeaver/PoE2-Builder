"""COV82 (9 Dec 2026, re-reading the coverage report's flavour closes by meaning) through a real PoB engine.
Boots one PoB engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search import models
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _tawhoa_dps(build) -> float:
    full = build.call("stats", fields=["SkillDPS"])
    return sum(d["dps"] for d in full.get("SkillDPS") or [] if d["name"] == models.TAWHOA)


def test_tawhoa_vengeance_takes_totem_damage_modifiers(engine):
    """base_skill_is_totemified (the game's "used by a totem" mark; poe2db shows it on Tawhoa's Vengeance) was closed as
    flavour, but PoB gives the skill no totem flag, so "Skills used by Totems" damage skipped it (an UNDERCOUNT). The
    bridge adds KeywordFlag.Totem to such a skill's cfg: a Totem-keyword Damage INC now raises Tawhoa's Vengeance."""
    payload = make_payload(BuildRequest(main_skill="Shockwave Totem", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Shockwave Totem"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    group = build.main_group()
    gems = [{"name": g["name"], "level": g["level"], "quality": g["quality"]} for g in group["gems"]]
    build.set_group(index=group["index"], gems=gems + [{"name": "Tawhoa's Tending", "level": 1, "quality": 0}])
    search.settle()
    base = list(search.assumptions.mods or [])
    before = _tawhoa_dps(build)
    totem = models.raw_mod("Damage", "INC", 100, tag="COV82Totem", keywords=["Totem"])
    build.call("setAssumptions", mods=base + [totem], fields=[])
    after = _tawhoa_dps(build)
    print("PROBE tawhoa totem damage", before, after, flush=True)
    assert before > 0
    assert after > before * 1.2


def _annihilation_dps(build) -> float:
    full = build.call("stats", fields=["SkillDPS"])
    return sum(d["dps"] for d in full.get("SkillDPS") or [] if d["name"] == models.ANNIHILATION)


def test_annihilation_under_despair_is_chaos_damage(engine):
    """display_annihilation_tag_conversion (a flavour close, WRONG): Annihilation converts 100% of its Physical to the
    supported curse gem's damage tags. Under Despair (Chaos) the model gives SkillPhysicalDamageConvertToChaos 100, so a
    Chaos Damage INC now raises Annihilation (before: Physical, untouched by it)."""
    payload = make_payload(BuildRequest(main_skill="Spark", ascendancies=["Stormweaver"]))
    skeleton = enumerate_skeletons(Context(payload), ["Spark"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    build.call("addSkillGroup", text="Despair 20/0 1\nHayoxi's Fulmination 1/0 1")
    search.assumptions.apply()
    search.assumptions.apply()
    mods = list(search.assumptions.mods or [])
    assert any(m.get("name") == "SkillPhysicalDamageConvertToChaos" for m in mods)
    plain = [m for m in mods if not str(m.get("name", "")).startswith("SkillPhysicalDamageConvertTo")]
    chaos = models.raw_mod("ChaosDamage", "INC", 100, tag="COV82Chaos")
    rows = {}
    for label, base in (("converted", mods), ("physical", plain)):
        build.call("setAssumptions", mods=base, fields=[])
        before = _annihilation_dps(build)
        build.call("setAssumptions", mods=base + [chaos], fields=[])
        rows[label] = (before, _annihilation_dps(build))
    print("PROBE annihilation chaos", rows, flush=True)
    assert rows["converted"][0] > 0 and rows["converted"][1] > rows["converted"][0] * 1.2
    assert rows["physical"][1] == pytest.approx(rows["physical"][0], rel=1e-6)


# --- (2) POBA3's finding 6: a tag list with a gap at the start (bridge.closeTagGaps) ----------------------------------

DOOMFLETCH = "Attacks with this Weapon gain 100% of Physical damage as Extra damage of each Element"


def test_coverage_writer_keeps_tags_after_a_gap(engine):
    """PoB's rule mod(name, "BASE", n, nil, tag, tag) stores the tags at [2] and [3]; the coverage writer (modDesc) walked
    them with ipairs and wrote the mod untagged. Now every mod keeps its weapon-attack scope and Attack-skill tags."""
    result = engine.call("auditLines", lines=[DOOMFLETCH])["results"][0]
    print("PROBE doomfletch parse", result["mods"], flush=True)
    assert result["supported"] and len(result["mods"]) == 3
    for mod in result["mods"]:
        # (bridge.weaponGainScope) the hand condition becomes "an attack that uses a weapon": PoB's gain table can't
        # read a hand condition (probes POE2T17407 / 17409)
        assert any(t.startswith("!SkillType=") for t in mod["g"]) and any(t.startswith("SkillType=") for t in mod["g"])
        assert "Condition={Hand}Attack" not in mod["g"]


def _doomfletch(with_line: bool) -> str:
    import json

    from builder import ROOT

    path = ROOT / "data" / "pob-bb52d6b368" / "uniques.json"
    if not path.exists():
        pytest.skip("no PoB data dump")
    raw = next(u["raw"] for u in json.loads(path.read_text(encoding="utf-8"))["uniques"] if u["name"] == "Doomfletch")
    lines = [ln for ln in raw.splitlines() if not ln.startswith("{variant:1}")]
    if not with_line:
        lines = [ln for ln in lines if "Extra damage of each Element" not in ln]
    return "\n".join(lines)




def test_doomfletch_line_gives_its_attacks_and_not_spells(engine):
    """Before COV82 PoB's EvalMod (ipairs) saw no tags on the line, so a Physical spell gained 100% of its Physical as each
    element from the bow (an OVERCOUNT). Now: the bow's attack gains, the spell doesn't."""
    engine.call("newBuild")
    engine.call("setLevel", level=90)
    engine.call("addSkillGroup", text="Rain of Arrows 20/0 1", fullDPS=True)
    engine.call("addSkillGroup", text="Bone Cage 20/0 1", fullDPS=True)
    rows = {}
    for label, with_line in (("with", True), ("without", False)):
        engine.call("equip", slot="Weapon 1", fields=[], raw=_doomfletch(with_line))
        full = engine.call("stats", fields=["SkillDPS"])
        rows[label] = {}
        for d in full.get("SkillDPS") or []:
            rows[label][d["name"]] = rows[label].get(d["name"], 0) + d["dps"]
    print("PROBE doomfletch dps", rows, flush=True)
    assert rows["without"].get("Rain of Arrows", 0) > 0 and rows["without"].get("Bone Cage", 0) > 0
    assert rows["with"]["Rain of Arrows"] > rows["without"]["Rain of Arrows"] * 1.5
    assert rows["with"]["Bone Cage"] == pytest.approx(rows["without"]["Bone Cage"], rel=1e-6)


# --- (3) row 4: Wind Serpent's Fury's own knockback-distance "more" (models.knockback_more) ----------------------------

def test_wind_serpents_fury_level_stats_carry_its_knockback_more(engine):
    """The bridge's levelStats for a WSF main skill hold knockback_distance_+%_final_vs_unique_enemies 200 (and its
    quality's knockback "more" when it has quality), so the walk-back push scales x3 or more against a Unique."""
    from builder.search import assumptions

    payload = make_payload(BuildRequest(main_skill="Wind Serpent's Fury", level=90, objective="boss"))
    skeleton = enumerate_skeletons(Context(payload), ["Wind Serpent's Fury"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    build = search.build
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    main = next(s for s in found if s.name == "Wind Serpent's Fury")
    level = next(r.get("levelStats") or {} for r in build.call("activeSkills", levelStats=[main.name])["skills"]
                 if r.get("name") == main.name and r.get("levelStats"))
    more, said = models.knockback_more(level)
    stats = build.call("stats", fields=["KnockbackChanceOnHit", "Speed", "MovementSpeedMod", "CritChance",
                                        "BleedChancePerHit"])
    mods, notes = models.knockback_model(main, set(assumptions.skill_types_of(build.ctx, main.name)),
                                         models.number(stats.get("KnockbackChanceOnHit")), [], stats, level)
    print("PROBE wsf knockback", more, said, stats, notes[:1], flush=True)
    assert level.get(models.KNOCKBACK_VS_UNIQUE_STAT) == 200 and more >= 3.0
    assert main.melee and mods and mods[0]["value"] < 0 and "COV82" in notes[0]["basis"]
