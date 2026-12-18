"""COVU4 (the affix / unique coverage lane after COVU3, 5 Dec 2026): pure tests for its models and ledger entries (no PoB)."""
from builder.ledger import entries
from builder.search import models

SINE_AEQUO = ["30% Surpassing chance per enemy Power to gain", "Mountain's Teachings on Immobilising an enemy if",
              "you have the [AscendancyMonk1Notable6|Way of the Mountain] Ascendancy Passive Skill"]
JOINED = ("30% Surpassing chance per enemy Power to gain Mountain's Teachings on Immobilising an enemy if you have the Way "
          "of the Mountain Ascendancy Passive Skill")


def test_sine_aequo_fragments_joined():
    texts = ["+10 to Strength", *SINE_AEQUO, "Lose a Mountain's Teaching when you are Hit"]
    out = models.join_split_lines(texts)
    assert out[:len(texts)] == texts and out[len(texts):] == [JOINED]  # fragments kept, the joined line added
    plain = [s.replace("[AscendancyMonk1Notable6|Way of the Mountain]", "Way of the Mountain") for s in SINE_AEQUO]
    assert models.join_split_lines(plain)[-1] == JOINED
    # out of order or apart: not joined
    assert models.join_split_lines([SINE_AEQUO[1], SINE_AEQUO[0], SINE_AEQUO[2]]) == [SINE_AEQUO[1], SINE_AEQUO[0], SINE_AEQUO[2]]
    assert models.join_split_lines([SINE_AEQUO[0], "x", *SINE_AEQUO[1:]])[-1] == "you have the [AscendancyMonk1Notable6|Way of the Mountain] Ascendancy Passive Skill"
    assert models.join_split_lines([]) == []
    if hasattr(models, "MOUNTAIN_GAIN"):  # (TRAIN 168's reader) the joined line is the one it reads
        assert models.MOUNTAIN_GAIN.match(JOINED)


def test_sine_aequo_entry_is_active_once_its_hook_is_wired():
    import re
    from pathlib import Path

    import yaml
    assert any(e.id == "model-covu4-sine-aequo-split-mountain-line" for e in entries())  # (COV76 wired the hook)
    raw = yaml.safe_load(Path(__file__).parents[1].joinpath("ledger/entries/items-covu4.yaml").read_text(encoding="utf-8"))
    entry = {e["id"]: e for e in raw}["model-covu4-sine-aequo-split-mountain-line"]
    assert entry["status"] == "proposed"
    pat = re.compile(entry["match"], re.I)
    assert pat.match("(25-35)% Surpassing chance per enemy Power to gain") and pat.match(SINE_AEQUO[0])
    assert pat.match(SINE_AEQUO[1]) and not pat.match(JOINED)


def test_alternate_quality_keep_chances(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")  # (the 0.5 values; A66-46 scales three under 1.0, below)
    rows = [{"name": "Ice Nova", "levelStats": {"chance_to_not_consume_infusion_%": 40}},
            {"name": "Firestorm", "levelStats": {}},
            {"name": "Hammer of the Gods", "levelStats": {"chance_to_not_consume_glory_%": 50}},
            {"name": "Walking Calamity", "disabled": True, "levelStats": {"chance_to_not_consume_glory_%": 50}},
            {"name": "Odd", "levelStats": {"chance_to_not_consume_glory_%": 250}}]
    assert models.skill_keep_chances(rows, models.ALT_KEEP_INFUSION) == {"Ice Nova": 0.4}
    assert models.skill_keep_chances(rows, models.ALT_KEEP_GLORY) == {"Hammer of the Gods": 0.5, "Odd": 1.0}
    stats = {models.GLORY_KEEP: {"Hammer of the Gods": 0.5}}
    assert models.glory_cost_kept("Hammer of the Gods", 20, stats) == 10  # (uses Glory pays for: x2)
    assert models.glory_cost_kept("Walking Calamity", 50, stats) == 50  # (no alternate quality: unchanged)
    assert models.glory_cost_kept("Hammer of the Gods", 20, {}) == 20
    assert models.glory_cost_kept("X", 20, {models.GLORY_KEEP: {"X": 1.0}}) == 0.0


class _Build:
    def __init__(self, rows):
        self.rows, self.asked = rows, []

    def call(self, what, **kw):
        self.asked.append((what, kw))
        return {"skills": self.rows}


def test_alternate_quality_build_readers(monkeypatch):
    monkeypatch.setenv("POE2_RULES", "0.5")
    b = _Build([{"name": "Ice Nova", "levelStats": {"chance_to_not_consume_infusion_%": 40}}])
    assert models.own_infusion_keep(b, "Ice Nova") == 0.4 and b.asked[-1][1] == {"levelStats": ["Ice Nova"]}
    assert models.own_infusion_keep(b, None) == 0.0 and models.own_infusion_keep(b, "Spark") == 0.0
    g = _Build([{"name": "Hammer of the Gods", "levelStats": {"chance_to_not_consume_glory_%": 50}}])
    assert models.glory_keeps(g, ["Hammer of the Gods", "Spark"]) == {"Hammer of the Gods": 0.5}
    assert g.asked[-1][1] == {"levelStats": ["Hammer of the Gods"]}
    assert models.glory_keeps(g, ["Spark"]) == {}


def test_tempest_flurry_alt_quality_marked():
    from builder.ledger import coverage
    found = coverage.gem_stat_pattern_entry("final_strike_number_of_spirit_strikes", "Tempest Flurry")
    assert found is not None and found.id == "gem-covu4-tempest-flurry-alt-quality-extra-targets" and not found.replace


def test_cov76_alternate_quality_glory_keep_is_read_by_the_glory_plan():
    """(COV76: COVU4's ALT_KEEP_GLORY hook in models.glory_plan) a Glory skill's own alternate-quality chance not to consume
    Glory (Hammer of the Gods / Walking Calamity carry it; the reader is by stat, shown on Spear of Solaris' Ignite feed as
    test_mechc65 does): 50% halves the Glory a use needs, so more uses are paid."""
    stats = {"Speed": 2.0, "HitChance": 100, "IgniteChanceOnHit": 50, "ShockChanceOnHit": 50}
    main = models.Skill(name="Fireball")
    bare = models.glory_uses(["Spear of Solaris"], dict(stats), main, [models.Skill(name="Spear of Solaris")], [])
    kept = models.glory_uses(["Spear of Solaris"], dict(stats), main,
                             [models.Skill(name="Spear of Solaris", level_stats={models.ALT_KEEP_GLORY: 50})], [])
    assert "alternate quality's 50% chance not to consume Glory" in kept[1] and "10 Glory needed a use" in kept[1]
    assert kept[0] > bare[0] and "alternate quality" not in bare[1]


def test_a66_46_alternate_quality_1_0_values(monkeypatch):
    """(AUDIT66 A66-46, OVER under 1.0) 1.0.0's notes cut three alternate qualities: Hammer of the Gods and Walking
    Calamity 50% -> 20% not to consume Glory, Ice Nova 40% -> 20% not to consume Infusion; PoB's 0.5 data still holds the
    old values, so 1.0 scales them; others (Firestorm, Spear of Solaris) unchanged."""
    monkeypatch.delenv("POE2_RULES", raising=False)
    # (FIXUP9: STALE: the rows' 40 / 50 are PoB 0.5 data's (vendor 2 / 2.5 a quality point); the 1.0.0c overlay
    # data/pob-data-1_0/game-27464856 Skills/act_int.lua 12855 / act_str.lua 7187 carry 1 a point (20 at 20), read as
    # they are (alt_keep_10's GAP4 stand-down): pinned to the 0.5 data here, the 1.0 data's read below)
    monkeypatch.setattr(models, "POB_DATA_05", True)
    rows = [{"name": "Ice Nova", "levelStats": {"chance_to_not_consume_infusion_%": 40}},
            {"name": "Hammer of the Gods", "levelStats": {"chance_to_not_consume_glory_%": 50}},
            {"name": "Spear of Solaris", "levelStats": {"chance_to_not_consume_glory_%": 50}}]
    assert models.skill_keep_chances(rows, models.ALT_KEEP_INFUSION) == {"Ice Nova": 0.2}
    assert models.skill_keep_chances(rows, models.ALT_KEEP_GLORY) == {"Hammer of the Gods": 0.2, "Spear of Solaris": 0.5}
    assert models.alt_keep_10("Walking Calamity", 50) == 20 and models.alt_keep_10("Firestorm", 20) == 20
    assert models.alt_keep_10(None, 30) == 30
    monkeypatch.setattr(models, "POB_DATA_05", False)
    assert models.skill_keep_chances([{"name": "Ice Nova", "levelStats": {"chance_to_not_consume_infusion_%": 20}}],
                                     models.ALT_KEEP_INFUSION) == {"Ice Nova": 0.2}
    monkeypatch.setenv("POE2_RULES", "0.5")
    assert models.alt_keep_10("Hammer of the Gods", 50) == 50



def test_cov76_the_mountain_readers_see_sine_aequos_joined_line():
    """COV76 wires COVU4's hook (Assumptions: mountain_texts = join_split_lines(texts)): with Way of the Mountain's own
    line, the item's three fragments add their 30% to the chance; the fragments alone match nothing."""
    notable = ("100% Surpassing chance per enemy Power to gain Mountain's Teachings on Immobilising an enemy, up to a "
               "maximum of 30")
    texts = [notable, *SINE_AEQUO]
    assert models.mountain_chance(texts) == (100.0, 30)
    assert models.mountain_chance(models.join_split_lines(texts)) == (130.0, 30)
    assert not any(models.MOUNTAIN_GAIN.match(t) for t in SINE_AEQUO)
