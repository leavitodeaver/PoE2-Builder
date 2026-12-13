"""R10 MODEL20 (the manager 12 Dec 08:52, from GAP4): Ngamahu's Fire and Ancestral Inferno Ancestrally Boost the Fire
Spells they support (r10_models10.NGAMAHUS_FIRE's note): Inferno one cast every 6 s, Ngamahu's one a reaching Endurance
Charge; a boosted spell has 30% more Damage and 25% increased Area (KeywordPopups AncestralBoost, 1.0), and counts for
the Boosted lines. Pure (a stand-in build)."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from builder.search import conditions, r10_models10

FIRE_SPELL = ["Spell", "Fire", "Hit", "Area", "Projectile"]


def _build(supports, main="Fireball", types=FIRE_SPELL, endurance=0.0):
    gems = [{"name": main}] + [{"name": s, "support": True} for s in supports]
    build = SimpleNamespace(main_group=lambda: {"index": 1, "gems": gems},
                            ctx=SimpleNamespace(gems={main: {"skillTypes": types}}, all_gems={}),
                            charge_wanted={"Endurance": {main: 2.0}} if endurance else {},
                            charge_flow={"Endurance": (endurance, "test flow")} if endurance else {})
    return build


@pytest.fixture(autouse=True)
def _types(monkeypatch):
    from builder.search import context

    monkeypatch.setattr(context, "skill_types_of",
                        lambda ctx, name: set(((ctx.gems or {}).get(name) or {}).get("skillTypes") or ()))


def test_ancestral_inferno_boosts_one_cast_every_six_seconds():
    shares = r10_models10.boost_support_shares(_build([r10_models10.ANCESTRAL_INFERNO]), "Fireball", 2.0)
    assert [round(s, 6) for s, _ in shares] == [round(1 / 12, 6)]
    slow = r10_models10.boost_support_shares(_build([r10_models10.ANCESTRAL_INFERNO]), "Fireball", 0.1)
    assert slow[0][0] == 1.0  # (a cast every 10 s: every one boosted)


def test_ngamahus_fire_boosts_one_cast_a_reaching_endurance_charge(monkeypatch):
    monkeypatch.setattr(conditions, "charges_reaching", lambda build, kind, name: (0.5, "test"))
    shares = r10_models10.boost_support_shares(_build([r10_models10.NGAMAHUS_FIRE]), "Fireball", 2.0)
    assert shares[0][0] == pytest.approx(0.25)
    monkeypatch.setattr(conditions, "charges_reaching", lambda build, kind, name: (0.0, "no Endurance Charge source"))
    shares = r10_models10.boost_support_shares(_build([r10_models10.NGAMAHUS_FIRE]), "Fireball", 2.0)
    assert shares[0][0] == 0.0  # (no source, 0: no flat rate)
    mods, notes = r10_models10.boost_support_mods("Fireball", shares)
    assert mods == [] and "no cast Boosted" in notes[0]["basis"]


def test_the_boost_is_30_more_damage_and_25_area_at_the_share():
    mods, notes = r10_models10.boost_support_mods("Fireball", [(0.5, "half")])
    more = next(m for m in mods if m["name"] == "Damage")
    area = next(m for m in mods if m["name"] == "AreaOfEffect")
    assert more["type"] == "MORE" and more["value"] == pytest.approx(15.0)
    assert area["type"] == "INC" and area["value"] == pytest.approx(12.5)
    assert notes[0]["value"] == "x1.150 Damage"
    assert r10_models10.boost_support_mods("Fireball", [(0.5, "half")], {r10_models10.BOOST_SUPPORT_ENTRY}) == ([], [])


def test_only_fire_spells_you_cast_yourself():
    assert r10_models10.boost_support_skill(FIRE_SPELL)
    assert not r10_models10.boost_support_skill(["Spell", "Cold", "Hit"])
    assert r10_models10.boost_support_skill(["Spell", "Fire", "Damage", "Area"])  # (the gem data's Fireball, POE2T21293)
    assert not r10_models10.boost_support_skill(["Spell", "Fire", "Buff"])
    assert not r10_models10.boost_support_skill(FIRE_SPELL + ["Triggered"])
    cold = _build([r10_models10.ANCESTRAL_INFERNO], main="Frostbolt", types=["Spell", "Cold", "Hit"])
    assert r10_models10.boost_support_shares(cold, "Frostbolt", 2.0) == []


def test_the_supports_share_counts_for_the_boosted_lines():
    b, how = r10_models10.boosted_share(["Boosted Skills deal 20% increased Damage"], "Fireball", FIRE_SPELL, 2.0,
                                        supports=[(0.25, "Ngamahu's Fire: test")])
    assert b == pytest.approx(0.25) and "Ngamahu's Fire" in how
