"""COVP3: the coverage lane's gem-stat models and ledger entries (engine-free)."""

import math

from builder.search import models
from builder.search.models import Skill


def test_caltrops_limit_reads_the_quality_line_on_top_of_twenty():
    assert models.caltrops_allowed({}) == 20.0
    assert models.caltrops_allowed({"maximum_caltrops_allowed": 5}) == 25.0
    # 3 projectiles, a roll every 1 s: 9 a second asked, held to the Limit / 8 s
    low = models.trail_of_caltrops_model(100.0, 3, 0.0, every=1.0)[0]
    high = models.trail_of_caltrops_model(100.0, 3, 0.0, every=1.0, allowed=25.0)[0]
    life = models.caltrops_life(models.TRAIL_CALTROPS_SPREAD)  # (TRAIN171: 8 s; 1.0 adds the arming and flight, line 592)
    assert math.isclose(low, 100 * 20 / life) and math.isclose(high, 100 * 25 / life)
    # a slow roller isn't capped: the Limit changes nothing
    assert models.trail_of_caltrops_model(100.0, 1, 0.0, every=4.0, allowed=25.0)[0] == \
        models.trail_of_caltrops_model(100.0, 1, 0.0, every=4.0)[0]


def _volcano(limit):
    main = Skill("Volcano", spell=True)
    sets = [{"label": "Eruption", "AverageDamage": 100.0, "Speed": 1.25},
            {"label": "Projectiles", "AverageDamage": 20.0, "ProjectileCount": 5, "AreaOfEffectRadius": 6, "Speed": 2}]
    return models.volcano_channel_model(main, "Eruption", sets, cast_rate=1.25, lifetime=8.0, boss_radius=0.5,
                                        limit=limit)


def test_volcano_limit_lets_each_volcano_spray_longer(monkeypatch):
    # (TRAIN171) under 1.0 a level-20 Volcano's own Limit is 3 (MECHBB1 volcano_limit, line 1004) and the added Limit
    # stacks on it (the pick-113 join): Limits 3 and 4 both spray the whole 8 s, so the x2 below is 0.5's
    monkeypatch.delenv("POE2_RULES", raising=False)
    one10, two10 = _volcano(1.0), _volcano(2.0)
    assert "Limit 4" in two10[1][0]["basis"] and "Limit 3" in one10[1][0]["basis"]
    monkeypatch.setenv("POE2_RULES", "0.5")
    one, two = _volcano(1.0), _volcano(2.0)
    spray = lambda r: sum(m["value"] for m in r[0] if m["name"] == "DPS" and m["value"] > 0)
    assert spray(two) > spray(one) > 0
    assert math.isclose(spray(two), 2 * spray(one), rel_tol=1e-3)  # 4 s -> 8 s of sprays (its whole duration)
    assert "Limit 2" in two[1][0]["basis"] and "Limit 1" in one[1][0]["basis"]
    assert spray(_volcano(5.0)) == spray(two)  # held to its 8 s duration


def test_frost_bomb_detonations_held_to_limit_per_fuse():
    bomb = Skill("Frost Bomb", spell=True)
    mods, notes = models.fuse_limit_model(bomb, 0.25, 6.8, 1.0)  # Long Fuse II: one cast every 4 s, a 6.8 s fuse
    factor = (1 / 6.8) / 0.25
    assert math.isclose(mods[0]["value"], 100 * (factor - 1), abs_tol=1e-2) and math.isclose(mods[0]["hit_cut"], factor)
    assert notes[0]["entry"] == models.FROST_BOMB_LIMIT_ENTRY
    assert models.fuse_limit_model(bomb, 1 / 6, 4.0, 1.0) == ([], [])  # its 6 s cooldown vs a 4 s fuse: free
    assert models.fuse_limit_model(bomb, 0.25, 6.8, 2.0) == ([], [])  # Limit 2 lifts it
    assert models.fuse_limit_model(Skill("Spark", spell=True), 5.0, 4.0, 1.0) == ([], [])
    assert models.fuse_limit_model(bomb, 0.25, 6.8, 1.0, {models.FROST_BOMB_LIMIT_ENTRY}) == ([], [])


def test_covp3_records():
    from builder.ledger import coverage, entries

    ids = {e.id for e in entries()}
    assert {"model-covp3-caltrops-limit", "model-covp3-volcano-limit", "model-covp3-frost-bomb-limit",
            "gem-covp3-conductive-runes-limit"} <= ids
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "maximum_caltrops_allowed", "Caltrops")
    assert coverage.stat_covered(covered, "rune_hazard_base_number_of_runes_allowed", "Conductive Runes")


def test_trinity_sparse_type_decays_over_its_gap_not_to_zero():
    from builder.search import conditions

    # 1 hit a second, the type highest on 5% of hits: one gain every 20 s; +10, then -3 x 0.95 a second
    got = conditions.affinity_sparse(0.05, 1.0, 10)
    drain = 3 * 0.95
    t = 10 / drain  # empties before the 8 s wait
    assert math.isclose(got, 10 * t / 2 / 20, rel_tol=1e-9)
    # few other hits: the 10 a second decay ends it after 8 s
    slow = conditions.affinity_sparse(0.05, 0.1, 40)  # gap 200 s, drain 0.285 a second
    left = 40 - 0.285 * 8
    expect = ((40 + left) / 2 * 8 + left / 2 * (left / 10.285)) / 200
    assert math.isclose(slow, expect, rel_tol=1e-9)
    assert conditions.affinity_sparse(0.0, 1.0, 10) == 0.0
    total, _ = conditions.trinity_affinity({"Fire": 0.95, "Cold": 0.05, "Lightning": 0.0}, 1.0, 10)
    assert total > conditions.affinity_steady(0.95, 10)


def test_mortar_cannon_quality_area_reaches_the_totems_grenades():
    cannon = Skill("Mortar Cannon", group=3, level_stats={"totem_skill_area_of_effect_+%": 20})
    grenade = Skill("Explosive Grenade", group=3, attack=True, by_totem=True)
    other = Skill("Explosive Grenade", group=5, attack=True)
    mods, _ = models.gem_stat_model([cannon, grenade, other])
    got = [m for m in mods if m.get("line") == "1% increased Area of Effect"]
    assert got == [{"kind": "Line", "line": "1% increased Area of Effect", "scale": 20.0, "skill": "Explosive Grenade",
                    **({"group": 3} if "group" in got[0] else {})}]
    # no totem skill in its group: nothing
    assert not [m for m in models.gem_stat_model([cannon, other])[0] if m.get("line") == "1% increased Area of Effect"]


def test_covp3_batch2_records():
    from builder.ledger import coverage

    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "trinity_resonance_loss_per_second", "Trinity")
    assert coverage.stat_covered(covered, "skill_cannot_be_frozen", "Explosive Demise")


def test_covp3_batch3_records():
    from builder.ledger import coverage

    o = Skill("Bone Offering", group=2,
              support_stats={"recover_%_life_and_mana_per_minute_for_supported_offering_lifetime": 300})
    # (MECHD22, COV78-V4: from the first Offering death on; a 1 s cast, 4 s lived, a 50 s fight: 0.9 x 0.8 = 72%)
    mods, _ = models.gem_stat_model([o], stats={"_fight": {"seconds": 50.0}},
                                    groups={2: {"duration": 4.0, "castTime": 1.0}})
    got = {m["line"]: round(m["scale"], 6) for m in mods if "Regenerate" in m.get("line", "")}
    assert got == {"Regenerate 1% of maximum Life per second": 3.6, "Regenerate 1% of maximum Mana per second": 3.6}
    covered = coverage.stat_entries()
    assert coverage.stat_covered(covered, "minion_on_death_heal_radius", "Deathmarch")
    assert coverage.stat_covered(covered, "support_greatwood_life_regeneration_rate_per_minute_%_per_totem_in_radius",
                                 "Cirel's Cultivation")


def test_rolling_magma_lob_held_between_its_distances():
    magma = Skill("Rolling Magma", attack=True)
    # (COV77: R93-1) boss at 3 m: the first impact at 40% of the aim (1.2 m from you, 1.8 m short), 1.6 m hops, reach
    # 2.9 m: impacts at -1.8, -0.2, 1.4 m land, the 4th (3.0 m) misses
    near = models.rolling_magma_model(magma, 3, 10.0, 1.4, 1.5, distance=3.0)
    assert math.isclose(near[0][0]["value"], 100 * (1 + 1.1 + 1.2 - 1), abs_tol=1e-3)
    # boss at 8 m: the aim held at 5 m, the first impact at 2 m (6 m short): impacts k=2, 3 at -2.8, -1.2 m land
    far = models.rolling_magma_model(magma, 3, 10.0, 1.4, 1.5, distance=8.0)
    assert math.isclose(far[0][0]["value"], 100 * (1.2 + 1.3 - 1), abs_tol=1e-3)
    assert "short of" in far[1][0]["basis"] and "the aim not held at 5 m" in far[1][0]["basis"]
    assert math.isclose(models.magma_aim(0.5, {})[0], 0.8 * 0.4 - 0.5)  # held at 0.8 m, first impact 0.32 m out
    gone = models.rolling_magma_model(magma, 1, 0.0, 0.2, 0.3, distance=12.0)  # no impact reaches a boss at 12 m
    assert gone[0][0]["value"] == -100.0 and "x0.00" in gone[1][0]["value"]


def test_grim_feast_revives_a_share_of_the_deaths():
    feast = Skill("Grim Feast", group=4)
    assert models.grim_feast_revives([feast], 0.5)[0] == 0.5 * 0.35
    assert models.grim_feast_revives([Skill("Raise Zombie")], 0.5) == (0.0, "")
    warriors = Skill("Summon Skeletal Warriors", group=3, summon={"limit": 4, "persistent": True, "duration": 0,
                                                              "reviveBase": 7.5})
    main = Skill("Spark", group=1, spell=True)
    stats = {"Speed": 1.0, models.MINION_BOSS_KILLS_STAT: {("Summon Skeletal Warriors", 3): (0.05, "melee")}}
    plain = models.minion_alive_model([warriors, main], main, stats)
    fed = models.minion_alive_model([warriors, main, feast], main, stats)
    alive = lambda r: float(r[1][0]["value"].split("%")[0])
    print(plain[1][0]["value"], fed[1][0]["value"])
    assert alive(fed) > alive(plain) and "Grim Feast" in fed[1][0]["basis"]
