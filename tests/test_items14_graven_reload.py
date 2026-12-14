"""ITEMS14 (13 Dec 2026; the manager 07:06 (2), RESEARCH112's answer): Load Graven Stakes can't Reload; Penance's Overload
refills it while another Ammunition skill is in use (r10_models10.OVERLOAD_LINE's note)."""
from types import SimpleNamespace

import pytest

from builder.search import assumptions, r10_models10
from builder.search.models import Skill

PENANCE = "Inactive Ammunition Skills Overload a bolt every second"


def test_the_overload_line():
    assert r10_models10.overload_interval([PENANCE]) == 1.0
    assert r10_models10.overload_interval(["Inactive Ammunition Skills Overload a bolt every 2 seconds", PENANCE]) == 1.0
    assert r10_models10.overload_interval(["Overload a bolt every second"]) == 0.0


def test_the_rate():
    # k = 1, a bolt a second, firing 2/s: 1 x 1 x 2 / (2 + 1) = 0.667 shots/s, in use a third of the fight
    rate, how = r10_models10.graven_stakes_rate(2.0, 0.0, 1.0, True)
    assert rate == pytest.approx(2 / 3) and "33%" in how
    # 50% chance not to consume: k = 2: 2 x 2 / (2 + 2) = 1.0
    assert r10_models10.graven_stakes_rate(2.0, 50.0, 1.0, True)[0] == pytest.approx(1.0)
    assert r10_models10.graven_stakes_rate(2.0, 100.0, 0.0, False)[0] == 2.0  # (never runs out)
    assert r10_models10.graven_stakes_rate(2.0, 0.0, 1.0, False)[0] == 0.0  # (nothing makes it inactive: no source, 0)
    assert r10_models10.graven_stakes_rate(2.0, 0.0, 0.0, True)[0] == 0.0  # (no Penance line)


class _Build:
    def __init__(self, groups, stats):
        self._groups, self._stats = groups, stats
        self.ctx = SimpleNamespace(request=SimpleNamespace(forbid_ledger_entries=[]))

    def groups(self):
        return self._groups

    def call(self, what, **kw):
        assert what == "stats"
        return dict(self._stats)


TYPES = {"Graven Stakes": ("CrossbowAmmoSkill",), "Permafrost Bolts": ("CrossbowAmmoSkill",), "Fireball": ("Spell",)}


@pytest.fixture
def ten(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "1.0")
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: TYPES.get(name, ()))


def _groups(*names):
    return [{"index": i, "enabled": True, "gems": [{"name": n}]} for i, n in enumerate(names, 1)]


STATS = {"Speed": 1.5, "FiringRate": 2.0, "ChanceToNotConsumeAmmo": 0.0, "EffectiveReloadTime": 0.8}


def test_main_graven_stakes_with_a_second_ammo_skill(ten):
    main = Skill("Graven Stakes", group=1, attack=True)
    found = [main, Skill("Permafrost Bolts", group=2, attack=True)]
    build = _Build(_groups("Graven Stakes", "Permafrost Bolts"), STATS)
    mods, notes = assumptions.graven_reload(build, found, main, [PENANCE])
    factor = (2 / 3) / 1.5
    assert mods[0]["name"] == "DPS" and mods[0]["value"] == pytest.approx(100 * (factor - 1), abs=1e-3)
    assert notes[0]["value"] == f"x{factor:.3f}" and "Permafrost Bolts" in notes[0]["play"]
    assert "PoB's reading (it Reloads normally): x1.000" in notes[0]["play"] and "passively" in notes[0]["play"]
    assert assumptions.graven_stakes_uses(build, 2.0, 0.0, [PENANCE]) == pytest.approx(2 / 3)


def test_main_graven_stakes_alone_fires_nothing_past_its_clip(ten):
    main = Skill("Graven Stakes", group=1, attack=True)
    build = _Build(_groups("Graven Stakes", "Fireball"), STATS)
    mods, notes = assumptions.graven_reload(build, [main, Skill("Fireball", group=2, spell=True)], main, [PENANCE])
    assert mods[0]["value"] == pytest.approx(-100.0) and notes[0]["value"] == "x0.000"
    assert "add a second Ammunition skill" in notes[0]["play"]


def test_not_under_0_5_or_another_main(monkeypatch, ten):
    main = Skill("Permafrost Bolts", group=2, attack=True)
    build = _Build(_groups("Graven Stakes", "Permafrost Bolts"), STATS)
    assert assumptions.graven_reload(build, [main], main, [PENANCE]) == ([], [])
    monkeypatch.setenv("POE2_RULES", "0.5")
    stakes = Skill("Graven Stakes", group=1, attack=True)
    assert assumptions.graven_reload(build, [stakes], stakes, [PENANCE]) == ([], [])
    assert assumptions.graven_stakes_uses(build, 2.0, 0.0, [PENANCE]) == 2.0


def test_background_reload_skips_graven_stakes(ten):
    stakes = Skill("Graven Stakes", group=1, attack=True)
    assert assumptions.background_reload(_Build([], STATS), [stakes], stakes) == ([], [])


def test_its_ledger_entry():
    from builder.ledger import entries

    assert assumptions.GRAVEN_RELOAD_ENTRY in {e.id for e in entries()}


def test_the_spears_final_strikes_twice_line():
    # (ITEMS14: Pronged / Forked Spear's 1.0 implicit, the same stat as Crescendo: models.FINAL_TWICE_LINE's note)
    from builder.search import models

    assert models.final_twice_line(["Final Strikes can be performed twice in succession"])
    assert not models.final_twice_line(["Final Strike of Supported Skills can be performed twice in succession", None])
    assert models.final_twice_line(["  final strikes can be performed twice in succession "])


def test_the_combo_takes_the_better_of_twice_and_once():
    from builder.search import models

    # (a Final Strike slower per damage than the rest: twice is worse; faster: better)
    weak = [{"label": "Normal Strikes", "TotalDPS": 100.0, "Speed": 2.0}, {"label": "Final Strike", "TotalDPS": 40.0, "Speed": 1.0}]
    strong = [{"label": "Normal Strikes", "TotalDPS": 100.0, "Speed": 2.0}, {"label": "Final Strike", "TotalDPS": 400.0, "Speed": 1.0}]
    for sets, better in ((weak, False), (strong, True)):
        twice = models.combo_sequence_model("Primal Strikes", "Normal Strikes", sets, frozenset(), None, "", 0.3, True)[0]
        once = models.combo_sequence_model("Primal Strikes", "Normal Strikes", sets, frozenset(), None, "", 0.3, False)[0]
        assert (twice[0]["value"] > once[0]["value"]) is better


def test_belmund_proc_on_top_of_the_builds_other_chance():
    # (AUDIT92 A67-249: PoB sums the chances; 6 bolts, 2/s, the build's other 30%, 25% for 4 s: 6 / 0.7 + 2 = 10.57 shots
    # a reload, not the old 13.3)
    q = assumptions.belmund_window_chance(6.0, 2.0, 0.25, 4.0, 0.30)
    assert 6.0 / (1 - 0.30 - q) == pytest.approx(6.0 / 0.7 + 4 * 2 * 0.25)
    assert assumptions.belmund_window_chance(6.0, 2.0, 0.25, 4.0) == pytest.approx(8.0 / (8.0 + 6.0 / 0.25))  # (c = 0)
    assert assumptions.belmund_window_chance(6.0, 2.0, 0.25, 4.0, 1.0) == 0.0
    mods, how, added, chance = assumptions.belmund_skill("Permafrost Bolts", 6.0, 2.0, 0.0, None,
                                                         assumptions.BELMUND_PROC.match(
                                                             "25% chance when you Reload an empty clip for that Crossbow "
                                                             "skill to not expend Ammunition for 4 seconds"),
                                                         30.0 + 100 * q, 100 * q)  # (PoB's reads last round's add too)
    assert chance == pytest.approx(100 * q) and "on top of the build's other 30%" in how


def test_powertread_cuts_grim_feasts_stored_life():
    # (AUDIT92 A67-252, the both-sides rule: 20% of Grim Feast's Remnants are Power Charge Remnants instead)
    from builder.search import models

    feast = Skill("Grim Feast", group=4)
    warriors = Skill("Summon Skeletal Warriors", group=3, summon={"limit": 4, "persistent": True, "duration": 0,
                                                              "reviveBase": 7.5})
    main = Skill("Spark", group=1, spell=True)
    stats = {"Speed": 1.0, models.MINION_BOSS_KILLS_STAT: {("Summon Skeletal Warriors", 3): (0.05, "melee")}}
    line = "20% chance when you spawn a Remnant for it to be a Power Charge Remnant instead"
    alive = lambda r: float(r[1][0]["value"].split("%")[0])
    plain = models.minion_alive_model([warriors, main], main, stats)
    fed = models.minion_alive_model([warriors, main, feast], main, stats)
    cut = models.minion_alive_model([warriors, main, feast], main, stats, [line])
    assert alive(plain) < alive(cut) < alive(fed)
    assert "Power Charge Remnants instead (Powertread)" in cut[1][0]["basis"]


def test_bloodwell_from_life_costs():
    # (ITEMS14: Cradle of Blood) 2 uses/s at 300 Life of 5,000 (6%) x 4 = 48 charges/s; 10 s Bloodwell: 480, capped at 200
    pct, how = r10_models10.bloodwell_gain(4.0, [("Bone Cage", 2.0, 300.0)], 5000.0, 200.0, 10.0)
    assert pct == pytest.approx(20.0) and "200 charges a drink" in how
    pct, _ = r10_models10.bloodwell_gain(4.0, [("Bone Cage", 0.5, 300.0)], 5000.0, 200.0, 10.0)  # (12/s x 10 = 120)
    assert pct == pytest.approx(12.0)
    assert r10_models10.bloodwell_gain(4.0, [("Spark", 2.0, 49.0)], 5000.0, 200.0, 10.0)[0] == 0.0  # (under 1%: none)
    assert r10_models10.bloodwell_gain(4.0, [], 5000.0, 200.0, 10.0)[0] == 0.0
    assert r10_models10.LIFE_COST_CHARGES.match(
        "Gains 4 Charges when you use a skill per 1% of maximum Life in that Skill's Upfront Cost")
    assert r10_models10.BLOODWELL_LINE.match("Consumes all charges when used to grant Bloodwell for 10 seconds")


def test_cradle_of_blood_is_a_preview_flask_with_its_base():
    from builder import preview
    from builder.search import flasks

    row = next(r for r in preview.unique_rows() if r["name"] == "Cradle of Blood")
    assert row["base"] == "Anemic Flask" and "No Mana Recovery" in row["raw"]
    base = next(b for b in preview.base_rows() if b["name"] == "Anemic Flask")
    assert base["flask"]["mana"] == 333 and base["flask"]["chargesMax"] == 50
    assert flasks.charges_per_use({"kind": "Flask", "chargesUsed": 10, "noChargeNeeded": True}, None) == 0.0
    penance = next(r for r in preview.unique_rows() if r["name"] == "Penance")
    assert not any(x.startswith("'Inactive Ammunition") for x in penance["not_modelled"])


def test_cradle_of_blood_ledger_entry():
    from builder.ledger import entries

    assert assumptions.BLOODWELL_ENTRY in {e.id for e in entries()}
