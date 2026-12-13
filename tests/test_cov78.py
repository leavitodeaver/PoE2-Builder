"""COV78 (coverage list A, bottom up): pure tests, no PoB."""
from builder.ledger import coverage
from builder.search import models
from builder.search.models import Skill


def test_ledger_names_reach_a_hidden_skill_by_its_id():
    names = coverage.ledger_names({"name": "", "id": "SkelemancerSkelenado"}, [])
    assert "SkelemancerSkelenado" in names
    found = coverage.gem_stat_pattern_entry("spark_min_time_between_target_clearing_ms", "SkelemancerSkelenado")
    assert found is not None and found.id == "gem-mech141-spectre-misc-flags"
    # a named gem's skill keeps its name first
    assert coverage.ledger_names({"name": "Spark", "id": "SparkPlayer"}, ["Spark"])[0] == "Spark"


def test_bonebreaker_crushing_blows_from_the_brutes_cooldown():
    brute = Skill(name="Skeletal Brute", summon={"limit": 2, "persistent": True, "duration": 0})
    rate, how = models.bonebreaker_crush_rate([brute], None, {})
    # no Skeleton deaths read from an empty stats dict: both Brutes up, one Crushing Blow each 4 s
    assert abs(rate - 2 / models.BONEBREAKER_COOLDOWN) < 1e-9
    assert "Bonebreaker" in how


def test_bonebreaker_zero_without_brutes():
    rate, how = models.bonebreaker_crush_rate([Skill(name="Skeletal Warrior", summon={"limit": 3})], None, {})
    assert rate == 0 and "no Skeletal Brutes" in how
    rate, _ = models.bonebreaker_crush_rate([Skill(name="Skeletal Brute", summon={"limit": 0})], None, {})
    assert rate == 0


def test_bonebreaker_feeds_the_side_crushing_rate():
    primed = models.add_primed_stun((0.5, "Boneshatter 0.500 uses/s"), 0.25, "Brutes")
    assert abs(primed[0] - 0.75) < 1e-9


def test_knockback_walk_back_cut():
    """(COV78) 2 uses/s x 100% x 0.25 m = 0.5 m/s walked at 3.7 m/s: 1 / (1 + 0.5 / 3.7) of the time attacking."""
    slam = Skill("Boneshatter", 1, attack=True, melee=True)
    mods, notes = models.knockback_model(slam, {"Attack", "Melee"}, 100.0, [], {"Speed": 2.0, "MovementSpeedMod": 1.0})
    share = 1 / (1 + 2.0 * 0.25 / 3.7)
    assert abs(mods[0]["value"] - 100 * (share - 1)) < 1e-2 and mods[0]["skill"] == "Boneshatter"
    assert notes[0]["entry"] == models.KNOCKBACK_ENTRY


def test_knockback_chance_lines_join_and_their_conditions():
    texts = ["20% chance to Knock Enemies Back with Hits at Close Range", "50% chance to Knock Back Bleeding Enemies with Hits",
             "Area Skills have 20% chance to Knock Enemies Back on Hit"]
    chance, _ = models.knockback_chance(0.0, texts, bleeding=True, area=False)
    assert abs(chance - (1 - 0.8 * 0.5)) < 1e-9
    chance, _ = models.knockback_chance(0.0, texts, bleeding=False, area=True)
    assert abs(chance - (1 - 0.8 * 0.8)) < 1e-9
    chance, _ = models.knockback_chance(0.0, ["Knocks Back Enemies if you get a Critical Hit with a Quarterstaff"], crit=0.3)
    assert abs(chance - 0.3) < 1e-9


def test_knockback_none_when_pulled_or_used_while_moving():
    slam = Skill("Boneshatter", 1, attack=True, melee=True)
    stats = {"Speed": 2.0, "MovementSpeedMod": 1.0}
    mods, notes = models.knockback_model(slam, {"Melee"}, 100.0, ["Knockback direction is reversed"], stats)
    assert mods == [] and notes[0]["value"] == "none"
    mods, notes = models.knockback_model(slam, {"Melee", "UsableWhileMoving"}, 100.0, [], stats)
    assert mods == [] and notes[0]["value"] == "none"


def test_totem_regen_percent_reads_lines_and_cirels_stat():
    texts = ["Totems Regenerate 3% of maximum Life per second",
             "You and your Totems Regenerate 0.5% of maximum Life per second for each Summoned Totem"]
    pct, how = models.totem_regen_percent(texts, 3.0, {models.GREATWOOD_REGEN_STAT: 60})
    assert abs(pct - (3 + 0.5 * 3 + 1 * 2)) < 1e-9 and "Cirel" in how
    assert models.totem_regen_percent([], 1.0, {models.GREATWOOD_REGEN_STAT: 60})[0] == 0.0  # (one totem: no other)
    assert models.totem_regen_percent([], 3.0, {}) == (0.0, "")


def test_totem_regeneration_lowers_boss_kills():
    """regen enters minion_boss_kills: a regenerating totem dies no faster than one without it."""
    place = {"melee": True, "range": models.TOTEM_MELEE_REACH}
    args = ({}, 3000.0)
    kw = dict(catch=None, split=0.5, minion=False)
    plain, _ = models.minion_boss_kills(*args, 0.0, place, "Shockwave Totem", "Arbiter of Ash", **kw)
    regen, _ = models.minion_boss_kills(*args, 3000.0 * 0.05, place, "Shockwave Totem", "Arbiter of Ash", **kw)
    assert regen <= plain


def test_the_mini_flask_counts_once_at_its_gem_level(monkeypatch):
    """(A67-43) one Mini Flask model (COV73's, wired once), its ratio by gem level."""
    monkeypatch.setenv("POE2_RULES", "0.5")  # (GAP3: the 0.5 table; 1.0's in test_gap3)
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / "builder" / "search"
    assert not hasattr(models, "mini_flask_mods")
    assumptions_text = (root / "assumptions.py").read_text(encoding="utf-8")
    assert assumptions_text.count("concoction_mini_flask(build)") == 1
    assert (root / "models.py").read_text(encoding="utf-8").count("MINI_FLASK_ENTRY = ") == 1
    assert abs(models.mini_flask_share(20) - 1.45 / 1.85) < 1e-9 and abs(models.mini_flask_share(40) - 3.30 / 3.55) < 1e-9
    added, _ = models.mini_flask_model(1000.0, 0.5, "x", 20)
    assert abs(added - 1000.0 * 1.45 / 1.85 * 0.5) < 1e-9


def test_parry_retaliation_adds_the_sweep_per_successful_parry():
    dps, notes = models.parry_retaliation(0.2, 1000.0, 100.0)
    assert abs(dps - 200.0) < 1e-9 and notes[0]["entry"] == models.PARRY_RETALIATION_ENTRY
    assert models.parry_retaliation(0.0, 1000.0) == (0.0, [])
    assert abs(models.parry_retaliation(0.2, 1000.0, 50.0)[0] - 100.0) < 1e-9


def test_molten_blast_dual_wield_is_a_row_only():
    blast = Skill(models.MOLTEN_BLAST, 1, attack=True)
    notes = models.molten_blast_dual_note(blast, True)
    assert notes[0]["entry"] == models.MOLTEN_DUAL_ENTRY and "x2" in notes[0]["basis"]
    assert models.molten_blast_dual_note(blast, False) == [] and models.molten_blast_dual_note(None, True) == []


def test_the_totem_regeneration_entry_switches_its_model(monkeypatch):
    texts = ["Totems Regenerate 3% of maximum Life per second"]
    assert models.entry_live(models.TOTEM_REGEN_ENTRY)
    pct, how = models.totem_regen_percent(texts, 1.0)
    assert pct == 3.0 and models.TOTEM_REGEN_ENTRY in how
    monkeypatch.setattr(models, "entry_live", lambda entry_id: entry_id != models.TOTEM_REGEN_ENTRY)
    assert models.totem_regen_percent(texts, 1.0) == (0.0, "")
    monkeypatch.undo()
    monkeypatch.setattr(models, "TOTEM_REGEN", False)
    assert models.totem_regen_percent(texts, 1.0) == (0.0, "")


def test_shared_leech_runs_only_while_your_life_is_below_full(monkeypatch):
    """COV78-V12: Corona of the Red Sun's and Thirsting Ally's shared leech give a minion your Life leech only while
    your Leech runs (MECHC31's leeching_shares: removed when Life is filled), not all fight."""
    from builder.search import assumptions, conditions

    class Stand:
        added_stats = None

        def call(self, what, **_):
            return {"LifeLeechRate": 300.0, "Life": 1000.0}

        def groups(self):
            return [{"gems": [{"name": "Boneshatter"}]}]

    seen = {}

    def shares(read, texts, gems):
        seen.update(read=read, gems=gems)
        return {"Life": (0.4, "below full 40%")}

    monkeypatch.setattr(conditions, "leeching_shares", shares)
    share, how = assumptions.life_leech_running(Stand(), [])
    assert share == 0.4 and "40%" in how and seen["gems"] == {"Boneshatter"} and seen["read"]["LifeLeechRate"] == 300.0
    monkeypatch.setattr(conditions, "leeching_shares", lambda *a: {})
    assert assumptions.life_leech_running(Stand(), [])[0] == 0.0  # (no Life Leech rate: none shared)

    class Broken:
        def call(self, *a, **k):
            raise RuntimeError

    assert assumptions.life_leech_running(Broken(), [])[0] == 1.0  # (a stand-in: the old reading, said)


def test_presence_lines_reach_only_the_minions_in_your_presence():
    """COV78-V7: Guiding Palm's "granted to Allies in your Presence" regeneration (and the other Presence-only heals)
    reach a minion only where it stands within your Presence: a melee minion at the boss is 1.8 m from you at 3 m (in a
    4 m Presence), 6.8 m from you at 8 m (out)."""
    from builder.search.assumptions import Assumptions, minion_heals, presence_copies
    from test_mechb111 import _GuardBuild

    class Palm(_GuardBuild):
        def __init__(self, presence=40.0):
            super().__init__(arbiter=False)
            self.presence = presence

        def call(self, method, **kw):
            if method == "sourceLines":
                return {"lines": [{"text": "50% of your Base Life Regeneration is granted to Allies in your Presence"}]}
            if method == "stats":
                return {"Life": 5000.0, "LifeRegen": 100.0, "LifeRegenInc": 0.0, "enemySkillTime": 0.0, "Ward": 0.0,
                        "PresenceRadius": self.presence}
            return super().call(method, **kw)

    name = "Skeletal Warrior Minion"
    found = [Skill(name, group=1, summon={"limit": 2, "duration": 0, "persistent": True, "melee": True})]
    build = Palm()
    rows = Assumptions(build).minion_rows(found)
    near = minion_heals(build, found, rows, [(name, 1)], None, 0.0, 3.0, 0.5)
    far = minion_heals(build, found, rows, [(name, 1)], None, 0.0, 8.0, 0.5)
    assert near[2][(name, 1)] > 0 and far[2][(name, 1)] == 0.0
    assert "outside your Presence" in far[0][(name, 1)][1] and "every minion in your Presence" in far[0][(name, 1)][1]
    assert (name, 1) not in near[0] or "outside your Presence" not in near[0][(name, 1)][1]
    inside, how = presence_copies(Palm(presence=0.0), rows, [(name, 1)], 8.0)  # (no radius read: the old reading)
    assert inside[(name, 1)] and "not read" in how
    assert models.ALLY_PRESENCE_LINE.search("Leeching Life from your Hits causes Allies in your Presence to also Leech")
