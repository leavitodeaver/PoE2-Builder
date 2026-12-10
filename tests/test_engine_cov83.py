"""COV83 (10 Dec 2026) through a real PoB engine. Boots one PoB engine for the module."""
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


def test_rhoa_mount_penalty_reaches_the_action_move_read(engine):
    """(COV82/COV83, R104-26) PoB's levelStats give Rhoa Mount's -100 (models.rhoa_penalty), so a Bow main skill's
    action-move penalty read by Volt / Momentum is cancelled mounted; without the gem: 0, unchanged."""
    payload = make_payload(BuildRequest(main_skill="Lightning Arrow", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Lightning Arrow"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    build = search.build
    assert models.rhoa_penalty(build) == 0.0
    build.set_group(label="COV83 Rhoa", gems=[{"name": "Rhoa Mount", "level": 20, "quality": 0}])
    penalty = models.rhoa_penalty(build)
    weapon = getattr((getattr(build, "equipped", None) or {}).get("Weapon 1"), "type", None)
    print("PROBE rhoa penalty", penalty, "weapon", weapon, flush=True)
    assert weapon == "Bow" and models.rhoa_rideable(build)  # (Lightning Arrow's skeleton wields a Bow)
    assert penalty == pytest.approx(-100.0)
    got, row = models.rhoa_action_move(-70.0, {"Attack", "Bow", "Projectile"}, penalty)
    assert got == 0.0 and row is not None


def test_iron_grip_and_iron_will_parse_as_the_game_says_once_corrected(engine):
    """(COV83; POBA4 ranks 550 / 851) PoB's own parse of the two keywords is swapped (Iron Grip: Spell, flags 2; Iron
    Will: Attack | Projectile, flags 1025); the ledger's two replacement lines each parse to the game's meaning."""
    from builder.ledger import wrong

    raw = {r["line"]: r for r in engine.call("parseLines", lines=["Iron Grip", "Iron Will"])["results"]}
    damage = lambda r: next(m for m in r["parsed"] if m["name"] == "Damage")  # noqa: E731
    assert damage(raw["Iron Grip"])["flags"] == 2 and damage(raw["Iron Will"])["flags"] == 1025  # (PoB's swap)
    for line, flags in (("Iron Grip", 1025), ("Iron Will", 2)):
        parts = wrong(line)[1].split("\n")
        got = engine.call("parseLines", lines=parts)["results"]
        print("PROBE", line, [(r["line"], r["supported"], r["parsed"]) for r in got], flush=True)
        assert all(r["supported"] for r in got)
        names = [m["name"] for r in got for m in r["parsed"]]
        assert "NoStrBonusToLife" in names
        dmg = next(m for r in got for m in r["parsed"] if m["name"] == "Damage")
        assert dmg["flags"] == flags and dmg["value"] == 1 and any("PerStat" in t for t in dmg["tags"])


def _search(engine, skill):
    payload = make_payload(BuildRequest(main_skill=skill, level=90))
    skeleton = enumerate_skeletons(Context(payload), [skill])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return search


def _stat(build, slot, raw, field):
    build.call("equip", slot=slot, raw=raw)
    return float(build.call("stats", fields=[field]).get(field) or 0)


def test_effect_and_magnitude_lines_apply_exactly_once(engine):
    """(COV83, the manager's 05:39 (1); R104-22) PoB's Item.lua scales mods by "Effect of Prefixes / Suffixes" and
    "... Modifier magnitudes" only on items it treats as crafted (Crafted: true / advanced copy; Item.lua 1649). (A) Our
    plain rare text: PoB ignores "Effect of Prefixes", so jewels.py's boosted() values are the one application. (B) "Explicit
    Resistance Modifier magnitudes": PoB ignores it on plain text; ledger.items.magnitude_lines adds the raise once. (C) The
    Unborn Lich's text says Crafted: true: PoB raises its desecrated lines itself (we add nothing)."""
    from builder.ledger.items import corrected_item

    search = _search(engine, "Spark")
    build, ctx = search.build, search.ctx
    ring = next(b["name"] for b in ctx.data.bases if b.get("type") == "Ring")
    head = f"Rarity: Rare\nCOV83 Ring\n{ring}\nItem Level: 82\nImplicits: 0\n"
    plain = _stat(build, "Ring 1", head + "+40 to maximum Life", "Life")
    effect = _stat(build, "Ring 1", head + "+40 to maximum Life\n50% increased Effect of Prefixes", "Life")
    res = head + "+30% to Fire Resistance"
    fire = _stat(build, "Ring 1", res, "FireResist")
    raw_mag = _stat(build, "Ring 1", res + "\n50% increased Explicit Resistance Modifier magnitudes", "FireResist")
    ours = _stat(build, "Ring 1", corrected_item(res + "\n50% increased Explicit Resistance Modifier magnitudes"),
                 "FireResist")
    build.call("equip", slot="Ring 1", raw=None)
    lich = next(u for u in ctx.data.uniques if u["name"] == "The Unborn Lich")["raw"]
    bare = "\n".join(l for l in lich.split("\n") if "Desecrated Modifier magnitudes" not in l)
    with_line = _stat(build, "Weapon 1", lich, "Spirit")
    without = _stat(build, "Weapon 1", bare, "Spirit")
    print("PROBE life", plain, effect, "fire", fire, raw_mag, ours, "spirit", with_line, without, flush=True)
    assert effect == plain  # (A) PoB never applies the effect line to our text
    assert raw_mag == fire and ours == pytest.approx(fire + 15, abs=1)  # (B) ours once
    assert with_line > without  # (C) PoB raises the Lich's Spirit line (variant 8) itself


def test_wind_serpents_fury_walk_back_reads_thrusts_and_serpents_at_their_own_push(engine):
    """(COV83; RESEARCH105 R105-2) On a real WSF build: the bridge's levelStats keep the Thrust's base_knockback_distance
    1500 (first set wins, so the Serpent's 500 can't be read there: models.WSF_SERPENT_PUSH); the shared rates
    (Assumptions.wind_serpent_rates, MECHC52's) give thrusts = uses and Serpents = the charges spent; the walk back
    reads thrusts + Serpents / 3, between one push a use and a full push per hit."""
    from builder.search import assumptions as a

    search = _search(engine, a.WIND_SERPENT)
    build = search.build
    group = build.main_group()
    main = next(models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]
                and s["group"] == group["index"] and s["name"] == a.WIND_SERPENT)
    level = next(r.get("levelStats") or {} for r in build.call("activeSkills", levelStats=[main.name])["skills"]
                 if r.get("name") == main.name and r.get("levelStats"))
    assert level.get("base_knockback_distance") == 1500
    speed = models.number(build.call("stats", fields=["Speed"])["Speed"])
    build.consume_all = {"Frenzy": {a.WIND_SERPENT: (2 * speed, speed, "stand-in")}}
    uses, thrusts, serpents, _how = search.assumptions.wind_serpent_rates(main)
    assert thrusts == pytest.approx(uses) and serpents == pytest.approx(2 * speed)
    stats = build.call("stats", fields=["Speed", "MovementSpeedMod", "CritChance", "BleedChancePerHit"])
    types = set(a.skill_types_of(build.ctx, main.name))
    rate = thrusts + serpents * models.WSF_SERPENT_PUSH / models.WSF_THRUST_PUSH
    got = models.knockback_model(main, types, 0.0, [], stats, level, push_rate=(rate, "probe"))[0][0]["value"]
    one = models.knockback_model(main, types, 0.0, [], stats, level, push_rate=(thrusts, "probe"))[0][0]["value"]
    full = models.knockback_model(main, types, 0.0, [], stats, level,
                                  push_rate=(thrusts + serpents, "probe"))[0][0]["value"]
    print("PROBE wsf push", speed, uses, thrusts, serpents, one, got, full, flush=True)
    assert full < got < one < 0
