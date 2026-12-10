"""MECHBB7 (R10 MECH-B2 lane) pure tests."""
import pytest

from builder.search import bosses, models

SOLARIS = "Spear of Solaris"
SETS = [{"label": "Impact", "AreaOfEffectRadius": 20}, {"label": "Pulse", "AreaOfEffectRadius": 20}]
BOSS = {"_boss": bosses.DEFAULT}


# ---- AUDIT70 A67-85: a MAIN Spear of Solaris on its Pulse part (no PoB Duration) ----
def test_one_constant_for_the_beams_four_seconds():
    assert models.SOLARIS_PULSE_SECONDS == 4.0
    assert models.GLORY_INSTANCE[SOLARIS] == models.SOLARIS_PULSE_SECONDS
    assert models.LINGER_STAY_PARTS[SOLARIS][0][2] == models.SOLARIS_PULSE_SECONDS
    assert models.linger_seconds(SOLARIS, 0) == 4.0 and models.linger_seconds(SOLARIS, 6.5) == 6.5
    assert models.linger_seconds("Storm Lance", 0) == 0.0  # (its parts take PoB's Duration)


def test_main_pulse_part_takes_the_uptime_and_the_stay():
    main = models.Skill(SOLARIS, group=2)
    stats = {"Speed": 0.05, "HitTime": 0.2, "Duration": 0, **BOSS}
    mods, notes = models.lingering_main_model(main, stats, set(), SETS)
    stay = bosses.stay_share(BOSS, 2.0, 4.0)[0]
    assert stay < 1.0
    assert mods and mods[0]["value"] == pytest.approx(100 * (0.2 * stay - 1), abs=1e-3)
    assert notes[0]["value"] == "x0.200" and "no Duration" in notes[0]["basis"]
    assert notes[1]["value"] == f"x{stay:.3f}" and "the main skill" in notes[1]["label"]


def test_main_uptime_alone_without_sets_and_full_uptime_keeps_the_stay():
    main = models.Skill(SOLARIS, group=2)
    mods, _ = models.lingering_main_model(main, {"Speed": 0.05, "HitTime": 0.2, **BOSS})
    assert mods[0]["value"] == pytest.approx(100 * (0.2 - 1))
    mods, notes = models.lingering_main_model(main, {"Speed": 0.5, "HitTime": 0.2, **BOSS}, set(), SETS)
    stay = bosses.stay_share(BOSS, 2.0, 4.0)[0]
    assert mods[0]["value"] == pytest.approx(100 * (stay - 1), abs=1e-3) and len(notes) == 2


def test_impact_part_scored_by_its_uses_is_left_alone():
    main = models.Skill(SOLARIS, group=2)
    assert models.lingering_main_model(main, {"Speed": 0.05, "HitTime": 20.0, **BOSS}, set(), SETS) == ([], [])


def test_other_mains_are_unchanged():
    storm = models.Skill("Thunderstorm", group=3)
    mods, notes = models.lingering_main_model(storm, {"Speed": 0.1, "HitTime": 0.35, "Duration": 4.0, **BOSS},
                                              set(), SETS)
    assert mods[0]["value"] == pytest.approx(100 * (0.4 - 1)) and len(notes) == 1  # (placed_skills' stay, not here)
    lance = models.Skill("Storm Lance", group=3)
    assert models.lingering_main_model(lance, {"Speed": 0.1, "HitTime": 0.3, **BOSS}, set(), SETS) == ([], [])


def test_a_side_solaris_takes_the_beams_uptime_too():
    assert models.hit_timer_up(SOLARIS, 0.2, 1.0, 0, 0.05) == pytest.approx(0.2)
    assert models.hit_timer_up(SOLARIS, 0.2, 1.0, 0, 0.5) == pytest.approx(1.0)


# ---- the manager 10 Dec 04:44 (2): the Mana of presses no PoB cost field holds ----
def test_command_mana_by_level():
    assert models.command_mana("Supporting Fire", 20) == 83 and models.command_mana("Supporting Fire", 1) == 8
    assert models.command_mana("Supporting Fire", None) == 83  # (item-granted: level 20)
    assert models.command_mana("Supporting Fire", 99) == 505 and models.command_mana("Skeletal Reaver", 20) == 0


class _Build:
    def __init__(self, volcano=0.0, command=0.0, cost=40.0):
        self.linger_presses = {"Volcano": volcano} if volcano else {}
        self.item_presses = {"Command: Supporting Fire": (command, "x")} if command else {}
        self.cost = cost

    def main_group(self):
        return {"index": 1}

    def groups(self):
        return [{"index": 1, "skills": [{"name": "Spark"}]}, {"index": 2, "skills": [{"name": "Volcano"}]}]

    def call(self, what, **kw):
        assert what == "useRates" and kw["indices"] == [2] and kw["actives"] == [1]
        return {"rates": [{"name": "Volcano", "manaCost": self.cost}]}


def _press_mana(build, main="Spark", found=()):
    from builder.search.assumptions import Assumptions
    a = Assumptions.__new__(Assumptions)
    a.build = build
    return a.press_mana(models.Skill(main, group=1), list(found))


def test_press_mana_charges_a_side_volcano_and_the_command():
    spend, how = _press_mana(_Build(volcano=0.125, command=0.1), found=[models.Skill("Supporting Fire", level=18)])
    assert spend == pytest.approx(40 * 0.125 + 68 * 0.1)
    assert "Volcano" in how and "Death From Above" in how and "gem level 18" in how
    assert _press_mana(_Build()) == (0.0, "")
    assert _press_mana(_Build(volcano=0.125), main="Volcano")[0] == 0.0  # (a Volcano main: PoB's own cost)


# ---- the manager 10 Dec 04:44 (3), BUILDTEST3 bt23: a Plague Bearer MAIN's store from the other groups' Poisons ----
def _plague():
    buff = models.Skill("Plague Bearer", group=1, level_stats={models.PLAGUE_GAIN: 4.0, models.PLAGUE_CAP: 15257.0})
    nova = models.Skill("Plague Bearer", group=1, cast_time=1.0, level_stats={models.PLAGUE_AREA: 6})
    return buff, nova


def test_plague_bearer_main_fills_from_a_named_source_and_adds_a_fixed_dps():
    buff, nova = _plague()
    mods, notes = models.plague_bearer_model(buff, nova, 10_000.0, radius=1.8, distance=2.0, boss_radius=1.0,
                                             source="the strongest of your other skills' Poisons (Gas Arrow 10,000.0)")
    added = next(m for m in mods if m.get("kind") == "Derived")
    assert "fixed" in added["args"] and "field" not in added["args"]  # (a what-if's own PoisonDPS is Plague Bearer's: not followed)
    assert "Gas Arrow 10,000.0" in notes[0]["basis"] and "Not counted: other skills' Poisons" not in notes[0]["basis"]
    mods, notes = models.plague_bearer_model(buff, nova, 10_000.0, radius=1.8, distance=2.0, boss_radius=1.0)
    assert "field" in next(m for m in mods if m.get("kind") == "Derived")["args"]  # (the main's own Poison: as before)
    _, notes = models.plague_bearer_model(buff, nova, 0.0, radius=1.8, distance=2.0, source="no other group: 0")
    assert "nothing stored" in notes[0]["value"] and "no other group: 0: none" in notes[0]["basis"]


class _PlagueBuild:
    objective = type("O", (), {"press_scales": {"_time_uses:Gas Arrow": 9.0, "Gas Arrow": 0.25}})()

    def main_group(self):
        return {"index": 1}

    def groups(self):
        return [{"index": 1, "skills": [{"name": "Plague Bearer"}]},
                {"index": 2, "skills": [{"name": "Gas Arrow"}, {"name": "Plague Bearer"}]},
                {"index": 3, "fullDPS": True, "skills": [{"name": "Raise Zombie"}]}, {"index": 4, "enabled": False,
                                                                     "skills": [{"name": "Viper Strike"}]},
                {"index": 5, "fullDPS": True, "skills": [{"name": "Viper Strike"}]},
                {"index": 6, "skills": [{"name": "Viper Strike"}]}]  # (neither pressed nor Full DPS: left out)

    def call(self, what, **kw):
        if what == "activeSkills":
            return {"skills": [{"name": "Raise Zombie", "summon": {"limit": 3}}, {"name": "Gas Arrow"}]}
        dps = {"Gas Arrow": 400.0, "Plague Bearer": 900.0, "Raise Zombie": 5000.0, "Viper Strike": 60.0}
        if what == "setRates":
            return {"sets": [{"label": "Poison Cloud", "PoisonDPS": 400.0}] if kw["index"] == 2 and kw["active"] == 1
                    else []}
        names = {2: ["Gas Arrow", "Plague Bearer"], 3: ["Raise Zombie"], 5: ["Viper Strike"],
                 6: ["Viper Strike"]}[kw["indices"][0]]
        return {"rates": [{"name": n, "PoisonDPS": 0.0 if n == "Gas Arrow" else dps[n]} for n in names]}


def test_plague_other_poison_reads_each_group_at_its_rate():
    from builder.search.assumptions import Assumptions
    a = Assumptions.__new__(Assumptions)
    a.build = _PlagueBuild()
    best, total, how = a.plague_other_poison()
    # (Gas Arrow 400 x 0.25; Viper Strike 60; the Zombies' 5000 in the sum and a named row only, UNVERIFIED)
    assert best == pytest.approx(100.0) and total == pytest.approx(5160.0)
    assert "Gas Arrow's Poison Cloud 400.0 x0.250 its press scale" in how  # (its cloud set's, POE2T14465)
    assert "row with your minions' Poisons too (UNVERIFIED" in how and "Raise Zombie 5,000.0" in how
    assert how.count("Plague Bearer") == 0 and how.count("Viper Strike") == 1


# ---- the manager 10 Dec 04:44 (4), RESEARCH104 R104-13: the Volcano's reach is PoB's Eruption secondary radius ----
def test_volcano_reach_reads_pobs_scaled_secondary_radius():
    sets = [{"label": "Eruption", "AreaOfEffectRadiusSecondary": 39}, {"label": "Projectiles", "AreaOfEffectRadius": 6}]
    reach, base, how = models.volcano_spray_reach(sets, 1.2)
    assert base == pytest.approx(3.9) and reach == pytest.approx(3.9 * 1.2) and "R104-13" in how
    assert models.volcano_spray_reach([{"label": "Projectiles"}], 1.0)[:2] == (3.0, 3.0)  # (none read: the 3 m base)
    hits, n, _ = models.volcano_spray_hits(sets, 0.5, 1.0)
    assert hits == pytest.approx(5 * ((0.6 + 0.5) / 3.9) ** 2)


def test_side_volcano_uses_the_reach_and_names_the_speed_row():
    sets = [{"label": "Eruption", "AreaOfEffectRadiusSecondary": 39, "AverageDamage": 100.0},
            {"label": "Projectiles", "AreaOfEffectRadius": 6, "ProjectileCount": 5, "Duration": 8.0,
             "AverageDamage": 20.0}]
    scale, how, rows = models.volcano_side_model("Volcano", sets, 0.3, 1.2, 0.125, 3, (0.0, 0.0, "still"))
    assert "3.90 m" in how and "4.68 m disc" in how and "the reach without its projectile speed" in rows
    _, _, rows = models.volcano_side_model("Volcano", sets, 0.3, 1.0, 0.125, 3, (0.0, 0.0, "still"))
    assert "without its projectile speed" not in rows
