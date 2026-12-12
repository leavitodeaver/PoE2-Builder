"""(R10 ITEMS6) Through a real PoB engine, under the 1.0 rules: Bonemeld's corrected text slows a reviving minion's
revival (the ledger's "Minions Revive N% slower" stand-in, rolled by PoB's applyRange); Screamcatcher's corrected text
grants the castable Unleash (UnleashPlayer), not the support's id; Ancestral Arbalest's corrected text cuts a Ballista's
Spirit reservation under its own Ancestral Bond (the totem Reservation Efficiency stand-in). One engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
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


def _search(engine, main: str):
    payload = make_payload(BuildRequest(main_skill=main, level=90))
    ctx = Context(payload)
    skeleton = enumerate_skeletons(ctx, [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    return ctx, search


def _unique(ctx, name):
    row = next(u for u in ctx.data.uniques if u["name"] == name)
    return row, ctx.corrected_raw(row["name"], row["raw"])


def _revive(build):
    return {s["name"]: s["summon"]["reviveSpeed"] for s in build.call("activeSkills")["skills"]
            if (s.get("summon") or {}).get("reviveSpeed") is not None}


def test_bonemeld_slows_revival(engine, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    ctx, search = _search(engine, "Skeletal Arsonist")
    row, corrected = _unique(ctx, "Bonemeld")
    assert any(l.startswith("mod:MinionRevivalSpeed INC (-30--50)") for l in corrected.split("\n"))
    build = search.build
    build.call("equip", slot="Amulet", raw=row["raw"], fields=[])
    before = _revive(build)
    build.call("equip", slot="Amulet", raw=corrected, fields=[])
    after = _revive(build)
    print("PROBE bonemeld", before, after, flush=True)
    assert before and set(before) == set(after)
    for name, speed in before.items():
        # (the slower revival; its exact roll is the item range PoB gives the line)
        assert after[name] < speed


def test_screamcatcher_grants_the_castable_unleash(engine, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    ctx, search = _search(engine, "Spark")
    row, corrected = _unique(ctx, "Screamcatcher")
    assert "{tags:LedgerSkill_UnleashPlayer}Grants Skill: Level (1-20) Unleash" in corrected.split("\n")
    build = search.build
    build.call("equip", slot="Weapon 1", raw=row["raw"], fields=[])
    raw_ids = {s.get("skillId") for s in build.call("activeSkills")["skills"]}
    build.call("equip", slot="Weapon 1", raw=corrected, fields=[])
    fixed_ids = {s.get("skillId") for s in build.call("activeSkills")["skills"]}
    print("PROBE unleash", sorted(i for i in raw_ids if i), sorted(i for i in fixed_ids if i), flush=True)
    assert "UnleashPlayer" in fixed_ids and "UnleashPlayer" not in raw_ids


def test_arbalest_halves_the_ballista_reservation(engine, monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    ctx, search = _search(engine, "Artillery Ballista")
    row, corrected = _unique(ctx, "Ancestral Arbalest")
    stand_in = "LedgerSkillType:SummonsTotem 100% increased Reservation Efficiency of Skills"
    assert stand_in in corrected.split("\n")
    build = search.build
    fields = ["Spirit", "SpiritUnreserved", "TotalDPS"]
    build.call("equip", slot="Weapon 1", raw=row["raw"], fields=[])
    before = build.call("stats", fields=fields)
    build.call("equip", slot="Weapon 1", raw=corrected, fields=[])
    after = build.call("stats", fields=fields)
    print("PROBE arbalest", before, after, flush=True)
    assert before.get("Spirit") == after.get("Spirit")
    assert after.get("SpiritUnreserved", 0) > before.get("SpiritUnreserved", 0)


def test_feral_lets_shapeshift_skills_use_a_martial_melee_weapon(engine, monkeypatch):
    """(ITEMS6) Nighthowl's "Feral" (the ledger's flag, bridge.installFeral): its granted Shred (weaponTypes Talisman) is
    usable with a One Hand Mace held; without the flag (the raw text) PoB disables it."""
    monkeypatch.setenv("POE2_RULES", "1.0")
    ctx, search = _search(engine, "Spark")  # (any skeleton: the mace is equipped below)
    row, corrected = _unique(ctx, "Nighthowl")
    assert "LedgerMod:Feral FLAG 1" in corrected.split("\n")
    build = search.build
    build.call("equip", slot="Weapon 1", raw="Rarity: Normal\nWooden Club\n", fields=[])

    def shred():
        return [(s.get("skillId"), s.get("disabled"), s.get("wrongWeapon")) for s in build.call("activeSkills")["skills"]
                if s.get("name") == "Shred"]

    build.call("equip", slot="Amulet", raw=row["raw"], fields=[])
    before = shred()
    build.call("equip", slot="Amulet", raw=corrected, fields=[])
    after = shred()
    print("PROBE feral", before, after, flush=True)
    assert before and after
    assert all(d or w for _, d, w in before)  # (the raw text: Shred unusable off a Talisman)
    assert any(not d and not w for _, d, w in after)


def test_solerai_stand_in_parses_with_the_blinded_condition(engine):
    out = engine.call("parseLines", lines=["LedgerEnemyCond:Blinded Ignites you inflict deal Damage 90% faster"])["results"][0]
    print("PROBE solerai", out, flush=True)
    assert out["supported"] and [(m["name"], m["type"], m["value"]) for m in out["parsed"]] == [("IgniteFaster", "INC", 90)]
    assert "ActorCondition:Blinded" in out["parsed"][0]["tags"]


def test_arbalest_ballista_totems_are_held_to_their_spirit(engine, monkeypatch):
    """(ITEMS6, the manager 07:33) Through PoB: the bridge's spiritReserved for the Ballista under the Arbalest's Ancestral
    Bond is its halved reservation, and models.bond_totem_spirit / totem_count_model count the totems the Spirit left
    pays for at that cost (none past PoB's first where it pays for none)."""
    from builder.search import models

    monkeypatch.setenv("POE2_RULES", "1.0")
    ctx, search = _search(engine, "Artillery Ballista")
    row, corrected = _unique(ctx, "Ancestral Arbalest")
    build = search.build
    build.call("equip", slot="Weapon 1", raw=corrected, fields=[])
    rows = build.call("activeSkills")["skills"]
    skills = [models.Skill.of(r) for r in rows]
    ballista = next(s for s in skills if s.name == "Artillery Ballista")
    stats = build.call("stats", fields=["Spirit", "SpiritUnreserved"])
    texts = [line["text"] for line in build.call("sourceLines")["lines"]]
    fits, per, how = models.bond_totem_spirit(stats, ballista, texts)
    print("PROBE bond", ballista.spirit_reserved, ballista.totem_limit, stats, fits, per, how, flush=True)
    assert 0 < ballista.spirit_reserved <= 40  # (75 / 2, rounded: the efficiency stand-in)
    assert fits == 1 + int(stats["SpiritUnreserved"] // ballista.spirit_reserved)
    _, notes = models.totem_count_model(skills, ballista, texts, stats)
    print("PROBE bond notes", notes, flush=True)
    if fits < ballista.totem_limit * 2:
        assert notes and notes[0]["value"] <= fits
