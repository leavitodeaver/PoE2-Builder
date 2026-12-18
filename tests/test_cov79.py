"""COV79: coverage list B from the bottom (scratch/manager/r10/coverage82_B.tsv). Pure tests (PoB's data files read as
text; no engine)."""
from builder.search import models


LINE = "Recover 1% of maximum Life per Poison affecting Enemies you Kill"


def test_poison_kill_income_is_an_owner_tagged_life_entry():
    poisons = models.poisons_per_kill(10000.0, 2500.0, 50.0, 0.0)  # 4 hits x 50% = 2 Poisons a kill
    assert poisons[0] == 2.0
    entries_, how = models.poison_kill_income([LINE], 5000.0, 0.5, poisons)
    assert len(entries_) == 1 and entries_[0]["pool"] == "Life" and entries_[0]["owner"] == models.POISON_KILL_OWNER
    assert entries_[0]["per_second"] == 0.01 * 5000 * 2 * 0.5  # 50 Life/s
    assert models.poison_kill_income([LINE], 5000.0, 0.0, poisons)[0] == []  # (a lone boss: no kills)
    assert models.poison_kill_income(["Something else"], 5000.0, 0.5, poisons)[0] == []


class _Build:
    def __init__(self, extra=None):
        self.extra_income = extra or []
        self.ctx = None

    def call(self, name, **kw):
        assert name == "stats"
        return {"Life": 5000.0, "AverageHit": 2500.0, "PoisonChance": 50.0, "PoisonStacksMax": 0.0}


def test_cov79_extra_income_keeps_other_lanes_entries(monkeypatch):
    from builder.search import assumptions, bosses

    other = {"pool": "Mana", "per_second": 3.0, "owner": "someone-else"}
    build = _Build([other, {"pool": "Life", "per_second": 9.0, "owner": models.POISON_KILL_OWNER}])
    monkeypatch.setattr(bosses, "kill_stats", lambda name: {models.ADD_KILLS_STAT: 0.5})
    monkeypatch.setattr(bosses, "add_life", lambda name: (10000.0, "", []))
    me = assumptions.Assumptions.__new__(assumptions.Assumptions)
    me.build = build
    added = me.cov79_extra_income([LINE])
    assert len(added) == 1 and added[0]["per_second"] == 50.0
    assert build.extra_income == [other] + added  # (its own old entry replaced, the other kept)
    assert me.cov79_extra_income(["no line"]) == [] and build.extra_income == [other]


def test_revives_minions_rows_are_named_by_a_ledger_entry():
    from builder.ledger import entries
    from builder.ledger.coverage import _ledger_texts

    text = _ledger_texts()
    for mod_id in ("MonsterAbyssLightlessFaction1", "MonsterRevivesMinions1", "MonsterRevivesMinions2"):
        assert mod_id in text
    entry = next(e for e in entries() if e.id == "cov79-beast-revives-minions-no-effect")
    assert entry.raw["replace"] == []


def test_quest_weapon_set_points_rule_matches_only_the_points_line():
    from builder.ledger.coverage import QUEST_POINTS
    assert QUEST_POINTS.match("+2 Weapon Set Passive Skill Points")
    assert not QUEST_POINTS.match("+2 Passive Skill Points")
    assert not QUEST_POINTS.match("5% increased maximum Mana")


def test_innate_monster_rows_are_all_ruled():
    from builder.ledger.coverage import INNATE_RULINGS, innate_monster_rows
    rows = innate_monster_rows()
    assert len(rows) > 500
    assert ("Spectres.lua", "Metadata/Monsters/ChimeraWetlandsBoss/ChimeraWetlandsBossMinion1",
            "TamedMonsterDamageAsRandomElement1", "non_skill_base_all_damage_%_to_gain_as_random_element", 25.0) in rows
    assert {stat for *_, stat, _ in rows} <= set(INNATE_RULINGS)


def test_innate_rulings_keep_damage_open_and_maim_modelled():
    from builder.ledger.coverage import INNATE_RULINGS
    assert INNATE_RULINGS["maim_on_hit_%"][:3] == ("model", "defence", "model-beast10-minion-maim")
    assert INNATE_RULINGS["monster_gets_item_stats"][0] == "pob"
    for stat in ("impale_magnitude_+%", "corrupted_blood_on_hit_duration"):  # (COV80 models both: tests/test_cov80.py)
        assert INNATE_RULINGS[stat][0] == "model" and INNATE_RULINGS[stat][1] == "damage"
    for status, kind, _, why in INNATE_RULINGS.values():
        assert (status == "flavour") == (kind == "flavour")
        assert status != "flavour" or "UNVERIFIED" in why or "checked" in why or "as " in why or "PoB" in why


def test_granted_skill_rows_find_the_skills_pob_lacks():
    from builder.ledger.coverage import GRANT_ASCENDANCIES, game_tables_dir, granted_skill_rows
    from builder.pob import data10

    import re

    from builder.ledger.coverage import POB_SRC

    rows = {r["skill"]: r for r in granted_skill_rows(game_tables_dir())}
    # (FIXUP9: STALE: the rows check the skill files PoB itself reads (data10.pob_data_file): the 1.0 overlay holds
    # LightlessStalkerPlayer and HazardousHoldoutPlayer (vendor 0.5 doesn't), so PoB doesn't lack them there)
    pob = set()
    for path in (POB_SRC / "Data" / "Skills").glob("*.lua"):
        pob |= set(re.findall(r'^skills\["([^"]+)"\]', data10.pob_data_file(f"Skills/{path.name}").read_text(
            encoding="utf-8"), re.M))
    assert not pob & set(rows)
    if "LightlessStalkerPlayer" in rows:  # (each named case where the tables in force still grant it)
        assert rows["LightlessStalkerPlayer"]["line"] == "Grants Skill: Level (1-20) Lightless Stalker"
        assert rows["LightlessStalkerPlayer"]["reach"] == 1.0 and rows["LightlessStalkerPlayer"]["dnt"]  # its gem: [DNT]
    if "HazardousHoldoutPlayer" in rows:
        assert rows["HazardousHoldoutPlayer"]["dnt"]  # Kinetic Bash: its own text opens "[DNT]"
    if "CommandDeathFromAbovePlayer" in rows:
        assert rows["CommandDeathFromAbovePlayer"]["line"] == "Grants Skill: Supporting Fire"  # PoB's own tree text
        assert rows["CommandDeathFromAbovePlayer"]["reach"] == 1 / GRANT_ASCENDANCIES
    assert rows  # (the 1.0 tables still grant skills PoB lacks)
    assert "HeraldOfAshPlayer" not in rows  # PoB has the gem itself


def test_undamageable_minions_are_never_killed_by_the_boss(monkeypatch):
    """(COV79) The Djinns (MinionsAreUndamagable; their set_cannot_die / untargetable rows PoB comments only) get no
    boss-kill rate; a damageable Persistent minion still does."""
    from builder.search import assumptions, models

    class _Build:
        ctx = None

        def groups(self):
            return [{"gems": [{"name": "Ruzhan, the Blazing Sword"}]}, {"gems": [{"name": "Raging Spirits"}]}]

    types = {"Ruzhan, the Blazing Sword": ["Minion", "Persistent", models.MINIONS_UNDAMAGEABLE]}
    monkeypatch.setattr(assumptions, "skill_types_of", lambda ctx, name: types.get(name, ["Minion", "Persistent"]))
    djinn = models.Skill(name="Ruzhan, the Blazing Sword", group=1, summon={"limit": 1, "persistent": True})
    other = models.Skill(name="Raging Spirits", group=2, summon={"limit": 3, "persistent": True})
    assert assumptions.undamageable_minions(_Build(), [djinn, other]) == {"Ruzhan, the Blazing Sword"}


def test_animation_length_rows_all_switch_it_off():
    from builder.ledger.coverage import INNATE_RULINGS, innate_monster_rows
    stat = "set_action_attack_or_cast_time_uses_animation_length"
    assert {v for *_, s, v in innate_monster_rows() if s == stat} == {0.0}
    assert INNATE_RULINGS[stat][0] == "pob"
