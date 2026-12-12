"""R10 NEWS4: the Shadow's 1.0 tree lines that counted for nothing (TREAD1's CLAIMS part A rows for NEWS), engine-free.

1.0 PREVIEW: GGG's tree export 73854d1 (data/pob-tree-1_0); subject to change.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
TREE_1_0 = Path("C:/PROJECTS/PoE2 Builder/data/pob-tree-1_0/tree.json")


def _build(have=(), lines=(), stats=None, groups=(), gems=None, asc="Assassin", sums=None):
    passives = [{"name": n, "ascendancy": asc} for n in have]
    src = [{"source": "passive:x", "text": t} for t in lines]

    def call(name, **_):
        if name == "facts":
            return {"passives": passives, "items": []}
        if name == "groups":
            return {"groups": list(groups)}
        if name == "stats":
            return dict(stats or {})
        if name == "sourceLines":
            return {"lines": src}
        if name == "mainDamageInc":
            return dict(sums or {"found": False})
        if name == "activeSkills":
            return {"skills": []}
        return {"rates": []}
    return SimpleNamespace(call=call, ctx=SimpleNamespace(gems=dict(gems or {}), request=None))


def test_the_tree_lines_are_read_by_meaning():
    from builder.preview import stealth

    b = _build(lines=["15% increased Damage with Ambushing Skills", "20% increased Damage with Ambushing Skills",
                      "+2 to Maximum Darkness", "+5 to Maximum Darkness",
                      "Skills that consume Darkness count as consuming 8% increased amount of Darkness",
                      "Shades have 15% increased maximum Life", "Shades have 25% increased maximum Life"])
    got = stealth.ambush_inputs(b)
    assert got["max"] == 37 and got["consume"] == 8 and got["damage"] == 35
    assert got["shade_life"] == 40
    bare = stealth.ambush_inputs(_build())
    assert bare["max"] == stealth.DARKNESS_MAX and not (bare["consume"] or bare["damage"] or bare["shade_life"])


def test_every_matched_line_is_the_1_0_trees_own_wording():
    # the ledger entries' patterns match the node text in GGG's tree export (via PoB's 1_0 tree), node by node
    from builder.ledger import model_entry
    from builder.preview import stealth

    if not TREE_1_0.exists():
        pytest.skip("no 1_0 tree here")
    nodes = json.loads(TREE_1_0.read_text(encoding="utf-8"))["nodes"]
    want = {"news4-ambush-damage": 14, "news4-shade-life": 11, "news4-darkness-consume": 1}
    seen: dict[str, int] = {}
    darkness = 0
    for node in nodes.values():
        if not isinstance(node, dict):
            continue
        for line in node.get("stats") or []:
            entry = model_entry(line)
            if entry is not None and entry.id in want:
                seen[entry.id] = seen.get(entry.id, 0) + 1
            darkness += bool(stealth.MAX_DARKNESS_LINE.match(line))
    assert seen == want
    assert darkness >= 5  # (20445, 50587, 47569, 162, Weapon Mastery: Malice 8478)


def test_ambushing_damage_counts_on_the_ambush_hit_beside_the_skills_own_increases():
    from builder.preview import stealth

    assert stealth.ambush_damage_factor(30, 1.0) == pytest.approx(2.3 / 2.0)
    assert stealth.ambush_damage_factor(0, 1.0) == 1.0
    b = _build(stats={"MainHand.PhysicalHitAverage": 300.0, "MainHand.ColdHitAverage": 100.0},
               sums={"found": True, "physical": 100.0, "cold": 200.0, "fire": 0.0, "lightning": 0.0})
    inc, how = stealth.skill_damage_inc(b, {})
    assert inc == pytest.approx((0.75 * 100 + 0.25 * 200) / 100) and "weighted" in how
    inc, how = stealth.skill_damage_inc(_build(), {})
    assert inc == 0 and "upper" in how  # (not read: the upper reading, said)
    # the cap and the player's factor in one Ambush; the Shades' repeats untouched unless the row asks
    _, each, _ = stealth.ambush_more(1.0, 1.0, 40, 2, cap=35, ambush=1.2)
    assert each == pytest.approx((1 + 0.02 * 35) * (1.2 + 0.5 * 2))
    _, row, _ = stealth.ambush_more(1.0, 1.0, 40, 2, cap=35, ambush=1.2, shade_ambush=1.2)
    assert row == pytest.approx((1 + 0.02 * 35) * (1.2 + 0.5 * 2 * 1.2))
    _, old, _ = stealth.ambush_more(1.0, 1.0, 40, 2)
    assert old == pytest.approx((1 + 0.02 * 30) * (1 + 0.5 * 2))  # (unchanged without the tree's lines)


def test_a_hit_taken_in_stealth_breaks_it_before_the_ambush(monkeypatch):
    from builder.preview import duplicity, stealth

    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.4, 0.5, "every 2 s"))
    monkeypatch.setattr("builder.search.boss_hits.land_share", lambda stats: 0.8)
    b = _build(stats={"DeflectChance": 25.0, "DeflectEffect": 40.0})
    got = stealth.stealth_breaks(b, {}, 0.2, 0.0, 1.0)  # (Shroud-like entries, 1 s of Stealth)
    assert got["lost"] == pytest.approx(0.2 * 0.4) and got["kept"] == pytest.approx(0.2 * 0.6)
    # entries made BY a Hit: the next Hit is 2 s away, past the 1 s of Stealth: none lost
    assert stealth.stealth_breaks(b, {}, 0.2, 0.2, 1.0)["lost"] == 0
    assert stealth.stealth_breaks(b, {}, 0.2, 0.2, 2.5)["lost"] == pytest.approx(0.2 * 0.8)
    # Veil of Night: a Deflected Hit doesn't break it
    veil = _build(["Veil of Night"], stats={"DeflectChance": 25.0, "DeflectEffect": 40.0})
    assert stealth.stealth_breaks(veil, {}, 0.2, 0.0, 1.0)["lost"] == pytest.approx(0.2 * 0.4 * 0.75)
    # no boss Hit read: nothing lost (said)
    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.0, 0.0, "no boss cadence read"))
    assert stealth.stealth_breaks(b, {}, 0.2, 0.0, 1.0)["kept"] == 0.2


def test_elusive_shade_deflects_the_hits_that_land_in_stealth(monkeypatch):
    from builder.preview import duplicity, stealth

    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.4, 0.5, "every 2 s"))
    monkeypatch.setattr("builder.search.boss_hits.land_share", lambda stats: 0.8)
    b = _build(["Elusive Shade"], stats={"DeflectChance": 25.0, "DeflectEffect": 40.0})
    brk = stealth.stealth_breaks(b, {}, 0.2, 0.0, 1.0)
    mods, notes = stealth.stealth_side(b, {}, brk, 1.0, "Test Strike")
    q = brk["hits_in"]
    assert q == pytest.approx(0.2 * 0.4 / 0.4)
    less = 100 * q * 0.4 * 0.75 / (1 - 0.25 * 0.4)
    assert mods[0]["line"] == "1% less Damage taken from Hits" and mods[0]["scale"] == pytest.approx(less, abs=0.01)
    assert "Elusive Shade" in notes[0]["label"]


def test_shadowcloak_needs_darkness_remnants(monkeypatch):
    from builder.preview import duplicity, stealth

    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.5, 0.5, "every 2 s"))
    monkeypatch.setattr(duplicity, "engulf_explosions", lambda read, name, rate: (0.4, "test"))
    monkeypatch.setattr("builder.search.boss_hits.mean_hits", lambda name: {"Physical": 100.0})
    b = _build(["Dark Fortune"])
    brk = {"elusive": False, "veil": False, "kept": 0.1, "lost": 0.0, "hits_in": 0.0, "chance": 0, "effect": 0, "how": ""}
    mods, notes = stealth.stealth_side(b, {}, brk, 1.0, "Test Strike", baited=0.2)
    assert mods[0]["line"] == "1% less Physical Damage taken from Hits"
    assert mods[0]["scale"] == pytest.approx(100 * (5 * 0.4 / 0.5) / 100.0)  # (4 stacks a Hit of a 100 Physical Hit)
    # no Remnant made (no Duplicity-fed Engulf): 0, said
    mods, notes = stealth.stealth_side(b, {}, brk, 1.0, "Test Strike", baited=0.0)
    assert not mods and notes[0]["value"] == 0 and "UNDERCOUNT" in notes[0]["basis"]


def test_perfect_crime_takes_a_fifth_of_the_hits_a_shade_is_alive_for(monkeypatch):
    from builder.preview import duplicity, infiltrator

    # a Hit every 2 s, Scapegoat ready every 3 s, two Hits kill a Shade: it soaks every Hit after the first
    assert infiltrator.perfect_crime_share(2.0, 3.0, 2, 6.0, 3) == pytest.approx(120 / 121, abs=0.01)
    # one Hit kills one: the Hit after each Shade is made is soaked, then Scapegoat waits for its cooldown
    assert 0.3 < infiltrator.perfect_crime_share(2.0, 3.0, 1, 6.0, 3) < 0.7
    assert infiltrator.perfect_crime_share(0, 3.0, 1, 6.0, 3) == 0
    monkeypatch.setattr(duplicity, "boss_hit_rate", lambda stats: (0.5, 0.5, "every 2 s"))
    monkeypatch.setattr("builder.search.boss_hits.type_taken", lambda read: 3000.0)
    pc = _build(["Perfect Crime"], asc="Infiltrator")
    mods, notes = infiltrator.perfect_crime_model(pc, None, {})
    assert mods[0]["line"] == "1% less Damage taken from Hits" and 0 < mods[0]["scale"] <= 20
    assert "UNDERCOUNT" in notes[0]["basis"]


def test_cadigans_forge_gives_runic_ward_from_the_body_armour():
    from builder.preview import infiltrator

    assert infiltrator.forge_ward(500, 300, 100) == 160 + 2 * 20
    assert infiltrator.forge_ward(500, 300, 0, lower=True) == 60
    b = _build(["Cadigan's Forge"], asc="Infiltrator",
               stats={"ArmourOnBody Armour": 400.0, "EvasionOnBody Armour": 0.0, "EnergyShieldOnBody Armour": 52.0})
    mods, notes = infiltrator.cadigans_forge_model(b, None, {})
    assert mods[0]["line"] == "+1 to maximum Runic Ward" and mods[0]["scale"] == 80 + 2 * 10
    assert "GAP" in notes[0]["basis"]


def test_stolen_sight_scores_on_a_1_0_tree_too():
    from builder.preview import infiltrator

    b = _build(["Stolen Sight"], asc="Infiltrator")
    mods, notes = infiltrator.stolen_sight_model(b, None, {})
    assert not mods and notes[0]["value"] == 0  # (the boss not Blinded by the build: 0, said)
    assert not infiltrator.NOT_SCORED


def test_the_zero_press_basis_is_unchanged_without_tree_lines():
    # nothing in ambush_inputs changes a build without the 1.0 tree's lines: the old numbers hold
    from builder.preview import stealth

    _, each, share = stealth.ambush_more(0.1, 1.0, 20, 1, 1.0, 1.1)
    assert each == pytest.approx((1 + 0.02 * 20 * 1.1) * (1 + 0.5)) and share == pytest.approx(0.1)
    assert math.isclose(stealth.ambush_damage_factor(0, 0.0), 1.0)
