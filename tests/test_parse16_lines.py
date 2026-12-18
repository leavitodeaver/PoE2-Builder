"""PARSE16: the 1.0 item lines lane (successor of PARSE15)."""
import pytest
from builder.search import models

AEGIS = ["Recover Energy Shield equal to 2% of Armour over 4 seconds when you Block"]


# --- (1) Aegis Aurora's ES on Block arrives over 4 s: PoB's burst EHP gets the share before the next hits -------------
def test_es_block_burst_share():
    # (all of it lands before the next hit when the boss hits every 4 s or slower)
    assert models.es_block_burst_share(10, 4.0, 4.0) == 1.0
    assert models.es_block_burst_share(10, 6.0, 4.0) == 1.0
    # (every 1 s, 5 hits to die: 4 gaps deliver 1/4, 2/4, 3/4, 4/4 of the Blocks so far: 2.5 of 4)
    assert models.es_block_burst_share(5, 1.0, 4.0) == pytest.approx(2.5 / 4)
    # (a long fight converges to the instant reading; a one-hit death reads one gap's share)
    assert models.es_block_burst_share(1000, 1.0, 4.0) > 0.99
    assert models.es_block_burst_share(1, 1.0, 4.0) == pytest.approx(0.25)


def test_es_block_over_model_splits_burst_and_steady():
    mods, income, notes = models.es_block_over_model(AEGIS, 5000.0, 5.0, 1.0, 0.3)
    total = 0.02 * 5000
    assert len(mods) == 1 and mods[0]["name"] == "EnergyShieldOnBlock" and mods[0]["type"] == "BASE"
    value = mods[0]["value"]
    assert value == pytest.approx(total * 0.625)
    # (the rest arrives later in a steady fight: the steady rate stays the whole line, total x Blocks a second)
    assert income[0]["pool"] == "EnergyShield" and income[0]["owner"] == models.ES_BLOCK_OVER_OWNER
    assert income[0]["per_second"] + value * 0.3 == pytest.approx(total * 0.3)
    assert notes and notes[0]["entry"] == models.ES_BLOCK_OVER_ENTRY
    # (slow boss: all of it in the burst, no extra income)
    mods, income, _ = models.es_block_over_model(AEGIS, 5000.0, 5.0, 5.0, 0.3)
    assert income == []
    # (forbidden / no line / no Armour)
    assert models.es_block_over_model(AEGIS, 5000.0, 5.0, 1.0, 0.3, {models.ES_BLOCK_OVER_ENTRY}) == ([], [], [])
    assert models.es_block_over_model(["Recover 10 Energy Shield when you Block"], 5000.0, 5.0, 1.0, 0.3) == ([], [], [])
    assert models.es_block_over_model(AEGIS, 0.0, 5.0, 1.0, 0.3)[0] == []


def test_es_block_ledger_entry_is_a_model():
    from builder import ledger
    entry = next(e for e in ledger.entries() if e.id == models.ES_BLOCK_OVER_ENTRY)
    assert entry.raw.get("model") == "es_block_over_model" and not entry.raw.get("replace")


# --- (2) on-kill explosions on a mapping request read the packs, not the boss preset's adds (MECHR21) ------------------
class _MapBuild:
    """A mapping build whose pass's kill_stats answer is cached (packs.KILLS_CACHE)."""
    def __init__(self, rate=2.0, life=1000.0, size=5.0, targets=2.0):
        from builder.search import bosses, packs, recovery
        self.boss_stats = {recovery.MAPPING_KEY: 80}
        setattr(self, packs.KILLS_CACHE, {bosses.KILLS_STAT: rate, bosses.CULLS_STAT: rate, bosses.ADD_LIFE_STAT: life,
                                          "_map_kills_how": "test", "_map_size": size, "_map_targets": targets})


def test_map_near_and_kill_rows():
    from builder.search import packs
    near, life = packs.map_near(_MapBuild())
    # (2 kills/s, 1 - 2/5 of them beside a living pack member)
    assert near[0] == pytest.approx(2.0 * 0.6) and near[1] == 1.0 and life == 1000.0
    rows = packs.map_kill_rows(_MapBuild())
    assert len(rows) == 1 and rows[0].every == pytest.approx(1 / 1.2) and rows[0].life == 1000.0
    assert rows[0].near == [(0.0, 1.0)]
    # (one use reaches the whole pack: nobody beside the slain, no rows)
    assert packs.map_kill_rows(_MapBuild(targets=5.0)) is None

    class Boss:
        boss_stats = {}
    assert packs.map_near(Boss()) is None and packs.map_kill_rows(Boss()) is None


def test_zealous_and_penance_read_the_map_rows():
    from builder.search import packs
    rows = packs.map_kill_rows(_MapBuild())
    zealous = ["10% chance for Enemies you Kill to Explode, dealing 100% of their maximum Life as Physical Damage"]
    mods, notes = models.zealous_explode_model(zealous, "Arbiter of Ash", 0.0, 0.0, kills=rows)
    # (1.2 kills/s beside a pack member x 10% x 1,000 Life, no Armour)
    assert mods and mods[0]["value"] == pytest.approx(100 * 1.2 * 0.1 * 1000, abs=1)
    assert "map pack" in notes[0]["basis"]
    # (without the rows, the Arbiter's preset has no killable adds: 0 as before)
    assert models.zealous_explode_model(zealous, "Arbiter of Ash", 0.0, 0.0)[0] == []
    row = {"LedgerImpaleChance": 100, "LedgerImpaleChanceCrit": 100, "LedgerImpaleCount": 1, "LedgerImpaleExtract": 0,
           "AverageHit": 250.0, "TotalDPS": 250.0, "CritChance": 0}
    penance = ["Enemies killed with this Weapon explode, dealing 1% of their maximum Life as Physical Damage per Impale on "
               "them to targets within 2 metres"]
    mods, _ = models.penance_explode_model(penance, "Arbiter of Ash", 0.0, 0.0, row, 30, True, kills=rows)
    impales = models.penance_impales(1000.0, row, 30)
    assert mods and mods[0]["value"] == pytest.approx(100 * 1.2 * 0.01 * 1000 * impales, abs=1)


# --- (3) Packleader (Alpha's Howl) -------------------------------------------------------------------------------------
def test_packleader_factor_and_model():
    # (no Melee Attack: the Companions idle, 0; 0.1/s: one in 4 s 40% of the time, 6% x 0.8 = 4.8% more)
    assert models.packleader_factor(0.0) == (0.0, 0.0, 0.0)
    factor, attack, more = models.packleader_factor(0.1)
    assert attack == pytest.approx(0.4) and more == pytest.approx(4.8) and factor == pytest.approx(0.4 * 1.048)
    # (a fast melee main: always attacking, held to 30% more)
    assert models.packleader_factor(2.0) == (pytest.approx(1.3), 1.0, 30.0)
    assert models.is_pack_companion(["Werewolf Pack"]) and not models.is_pack_companion(["Companion: Bear"])
    mods, notes = models.packleader_model(["Packleader"], [(3, ["Werewolf Pack"])], ["Companion: Bear"], 2.0, "test")
    assert mods and all(m.get("group", m.get("index", 3)) is not None for m in mods)
    assert "x1.30" in notes[0]["value"] and "Companion: Bear" in notes[0]["basis"]
    # (no melee: the kept Pack's damage x0)
    mods, notes = models.packleader_model(["Packleader"], [(3, ["Werewolf Pack"])], [], 0.0, "")
    assert mods and "x0.00" in notes[0]["value"]
    assert models.packleader_model(["Presence Radius is doubled"], [(3, ["Wolf Pack"])], [], 1.0, "") == ([], [])


# --- (5) Stalwart Ode's Magic Barrier (row 800) ------------------------------------------------------------------------
STALWART = ["Gain 1 Magic Barrier when you inflict Parried",
            "Prevent +10% of Damage from Deflected Hits while you have a Magic Barrier"]


def test_magic_barrier_uptime():
    assert models.magic_barrier_uptime(0.0, 1.0) == 0.0 and models.magic_barrier_uptime(1.0, 0.0) == 1.0
    # (gains equal losses: none held 1/6 of the time; few gains: about gains / losses)
    assert models.magic_barrier_uptime(1.0, 1.0) == pytest.approx(5 / 6)
    assert models.magic_barrier_uptime(0.2, 2.0) == pytest.approx(1 - 0.9 / (1 - 0.1 ** 6))
    assert models.magic_barrier_uptime(10.0, 1.0) > 0.9999


def test_magic_barrier_model():
    # (0.2 Parries/s, 2 landed hits/s: held 10% of the time; PoB 20% Deflect at 1,000 rating, 40% effect)
    mods, notes = models.magic_barrier_model(STALWART, 0.2, 2.0, 20.0, 1000.0, 40.0)
    up = models.magic_barrier_uptime(0.2, 2.0)
    target = up * 100 + (1 - up) * 20 * 40 / 50
    rating = [m for m in mods if m["name"] == "DeflectionRating"][0]["value"]
    from builder.search import parse7_lines
    assert rating == pytest.approx(parse7_lines.rating_for(1000.0, 20.0, target) - 1000.0, abs=0.01)
    assert [m["value"] for m in mods if m["name"] == "DeflectEffect"] == [10]
    assert f"-> {target:.1f}%" in notes[0]["value"]
    # (no Parry in the plan: 0, the parry-every-telegraphed-hit row named)
    mods, notes = models.magic_barrier_model(STALWART, 0.0, 2.0, 20.0, 1000.0, 40.0, parry_row=0.2)
    assert mods == [] and "Row" in notes[0]["basis"]
    # (no Deflection of its own: PoB's formula from a probe pair, the whole rating added)
    mods, _ = models.magic_barrier_model(STALWART[:1], 2.0, 1.0, 0.0, 0.0, 40.0, ref=(30.0, 1000.0))
    assert mods and mods[0]["value"] == pytest.approx(parse7_lines.rating_for(1000.0, 30.0, 95.0 if
                                                      models.magic_barrier_uptime(2.0, 1.0) * 100 > 95 else
                                                      models.magic_barrier_uptime(2.0, 1.0) * 100), abs=0.01)
    assert models.magic_barrier_model(["+5 to Strength"], 1.0, 1.0, 20.0, 1000.0, 40.0) == ([], [])


def test_the_parry_plan_parries_for_magic_barriers_when_the_search_chose_it():
    # (PARSE16 round 2: the search's parry-for-Barriers play; the time still charged, the 50% more only on an Attack)
    parry = models.Skill("Parry", attack=True, cast_time=1.0)
    stats = {"enemySkillTime": 0.7, "Speed": 2.0, "HitChance": 100}
    assert models.parry_plan([parry], stats, True, True).parries == 0  # (the 50% more alone doesn't pay)
    on = {**stats, models.BARRIER_PARRY_KEY: True}
    plan = models.parry_plan([parry], on, True, True)
    assert plan.parries == pytest.approx(1 / models.PARRY_EVERY) and plan.lost > 0 and "Magic Barriers" in plan.how
    spell = models.parry_plan([parry], on, False)
    assert spell.parries > 0 and spell.box == 0 and spell.lost == pytest.approx(plan.lost)
    assert models.parry_plan([parry], stats, False).parries == 0  # (a Spell main, not chosen: no parry)


def test_barrier_parry_flag_and_the_play_guide_rows():
    from types import SimpleNamespace

    build = SimpleNamespace(objective=SimpleNamespace())
    assert models.barrier_parry(build) is False
    setattr(build.objective, models.BARRIER_PARRY, True)
    assert models.barrier_parry(build) is True
    trials = {False: (1.0, 100.0), True: (1.02, 90.0)}
    row = models.barrier_trial_rows(trials)
    assert "without it score 1.0000 / DPS 100.0" in row and "with it score 1.0200 / DPS 90.0" in row
    assert "kept: with" in row and models.barrier_trial_rows(None) == ""
    _, notes = models.magic_barrier_model(STALWART, 0.0, 2.0, 20.0, 1000.0, 40.0, parry_row=0.2, trials=trials)
    assert "kept: with" in notes[0]["basis"]


def test_rivers_of_blood_on_the_map_packs():
    from types import SimpleNamespace

    line = ("Enemies you kill on Blood Ground have a 10% chance to explode, dealing a tenth of their maximum Life as "
            "Physical Damage")
    share, how = models.blood_ground_share({"Blade Plunge": (0.1, "main"), "Cleave": (2.0, "side")})
    # (PARSE18 row 1: Blade Plunge's 2 m ground covers a quarter of the 4 m pack; was 0.4, the whole pack)
    assert share == pytest.approx(0.1) and "Blade Plunge" in how and "Cleave" not in how
    assert models.blood_ground_share({"Blade Plunge": (1.0, "main")})[0] == 1.0
    rows = [SimpleNamespace(what="map pack", wave=1, share=1.0, every=0.5, life=1000.0, near=[(0.0, 0.8)],
                            near_how="test")]
    mods, notes = models.rivers_explode_model([line], 0.0, 0.0, rows, (0.4, how))
    assert mods and notes[0]["value"] == f"{2 * 0.8 * 0.1 * 0.4 * 100:,.1f} DPS"
    assert models.rivers_explode_model([line], 0.0, 0.0, rows, (0.0, "none"))[0] == []
    mods, notes = models.rivers_explode_model([line], 0.0, 0.0, None, (1.0, how))
    assert mods == [] and "UNDERCOUNT" in notes[0]["basis"]
    assert models.rivers_explode_model(["+5 to Strength"], 0.0, 0.0, rows, (1.0, how)) == ([], [])
