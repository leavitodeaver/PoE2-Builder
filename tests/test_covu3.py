"""COVU3 (the affix / unique coverage lane after COVU2, 5 Dec 2026): pure tests for its models and ledger entries (no PoB)."""
import pytest

from builder.ledger import model_entry
from builder.search import models


def test_hollow_mask_life_remnants_heal_minions():
    line = "Remnants you create affect Allies in your Presence as well as you when collected"
    assert models.ALLY_REMNANTS.match(line)
    assert model_entry(line).id == "model-covu3-hollow-mask-remnants-to-allies"
    # neither the Mask nor Selfless Remnants: nothing
    assert models.ally_remnant_life(500, 3.0, 2.0) == (0.0, "")
    # one Remnant per 3 s cooldown + the wait for the next hit (2 hits/s): 1 / 3.5 a second, 500 Life each
    life, how = models.ally_remnant_life(500, 3.0, 2.0, as_well=True)
    assert life == pytest.approx(500 / 3.5)
    assert "The Hollow Mask" in how
    # kills (25% chance each) and the additional-Remnant lines add
    more, _ = models.ally_remnant_life(500, 3.0, 2.0, kills=1.0, on_kill=0.25, multiplier=1.5, as_well=True)
    assert more == pytest.approx((1 / 3.5 + 0.25) * 1.5 * 500)
    # Selfless Remnants on Life Remnants gives the same heal to the minions
    assert models.ally_remnant_life(500, 3.0, 2.0, instead=True)[0] == pytest.approx(life)
    # no hits, no kills: 0 with a note
    zero, how = models.ally_remnant_life(500, 3.0, 0.0, as_well=True)
    assert zero == 0 and "(0)" in how


class _Build:
    def __init__(self, life_remnants: bool):
        self.life_remnants = life_remnants
        self.kills = (0.0, 0.0, "")

    def call(self, name, **kw):
        if name == "activeSkills":
            return {"skills": [{"name": "Life Remnants", "disabled": False, "remnantGain": {"Life": 400},
                                "levelStats": {}, "supportStats": {}}] if self.life_remnants else []}
        if name == "stats":
            return {"Speed": 4.0, "HitChance": 100}
        raise KeyError(name)


def test_ally_remnant_heal_reads_the_build():
    from builder.search import assumptions
    texts = ["Remnants you create affect Allies in your Presence as well as you when collected"]
    life, how = assumptions.ally_remnant_heal(_Build(True), texts)
    assert life == pytest.approx(400 / (3.0 + 0.25))
    assert assumptions.ally_remnant_heal(_Build(True), []) == (0.0, "")
    life, how = assumptions.ally_remnant_heal(_Build(False), texts)
    assert life == 0 and "no Life Remnants" in how


def test_melee_extra_projectiles_closed_as_a_row():
    from builder.ledger import play_row_entry
    for line in ("Melee Attacks fire an additional Projectile", "Melee Attacks fire 3 additional Projectiles"):
        assert play_row_entry(line).id == "model-read-covu3-melee-extra-projectiles"
        assert model_entry(line) is None  # (no headline number: items aren't re-scored)
        assert models.MELEE_PROJECTILES.match(line)


def test_nightscale_stonefist_line_sets_no_mana_regen():
    from builder.ledger import translate
    entry, lines = translate("You have no Mana Regeneration")
    assert entry.id == "covu3-nightscale-stonefist-no-mana-regeneration" and lines == ["mod:NoManaRegen FLAG 1"]


def test_remove_bleed_on_life_flask_shortens_self_bleed(monkeypatch):
    import math
    from builder.search import boss_hits
    line = "Remove Bleeding when you use a Life Flask"
    assert model_entry(line).id == "model-covu3-remove-bleed-on-life-flask"
    assert boss_hits.bleed_length(0.0) == boss_hits.BLEED_SECONDS
    assert boss_hits.bleed_length(0.5) == pytest.approx((1 - math.exp(-2.5)) / 0.5)
    # the self-Bleed with fixed boss numbers: the flask's uses cut the Bleeding share
    monkeypatch.setattr(boss_hits, "type_shares", lambda name: {"Physical": 1.0})
    monkeypatch.setattr(boss_hits, "mean_hits", lambda name: {"Physical": 1000.0})
    monkeypatch.setattr(boss_hits, "hit_sizes", lambda name: {"Physical": 2000.0})
    monkeypatch.setattr(boss_hits, "land_share", lambda stats: 1.0)
    stats = {"enemySkillTime": 2.0}
    texts = ["50% chance to be inflicted with Bleeding when Hit"]
    plain, _ = boss_hits.self_bleed(texts, stats)
    same, _ = boss_hits.self_bleed(texts, stats, (0.5, "x"))  # (no Remove line: the uses aren't read)
    cut, notes = boss_hits.self_bleed(texts + [line], stats, (0.5, "x"))
    assert same == pytest.approx(plain)
    rate = 0.5 * 0.5
    assert plain == pytest.approx((1 - math.exp(-rate * 5)) * 0.15 * 1000)
    assert cut == pytest.approx((1 - math.exp(-rate * boss_hits.bleed_length(0.5))) * 0.15 * 1000)
    assert cut < plain and "Remove Bleeding" in notes[0]["basis"]
    # no flask uses: the full 5 s
    assert boss_hits.self_bleed(texts + [line], stats, (0.0, "none"))[0] == pytest.approx(plain)


def test_tool_uniques_get_their_ledger_stand_ins():
    """The Master's Reach comes from tool_uniques.json (PoB has no copy), so PoB's gaps.json has no row for its lines:
    coverage.tool_unique_gaps gives its ignored ones, and the Open Weakness recoup's stand-in now applies."""
    from builder.ledger import item_lines, translate
    from builder.ledger.coverage import tool_unique_gaps
    line = "(80-100)% of damage taken from enemies with an Open Weakness Recouped as Life"
    gaps = tool_unique_gaps()
    assert line in gaps["The Master's Reach"]
    # lines PoB parses stay out; GEM59's "replaces" copies are left to PoB's own gap rows
    assert "+(75-125) to maximum Life" not in gaps["The Master's Reach"]
    assert set(gaps) == {"The Master's Reach"} or all(n != "Nightfall" for n in gaps)
    entry, lines = translate(line)
    assert entry.id == "items-recoup-life-open-weakness" and entry.on_items
    assert item_lines(lines) and "Recouped as Life" in item_lines(lines)[0]


def test_master_s_reach_option_carries_the_recoup_stand_in():
    from builder.request.schema import BuildRequest
    from builder.search.context import Context, make_payload
    ctx = Context(make_payload(BuildRequest(main_skill="Sunder")))
    reach = next(u for u in ctx.data.uniques if u["name"] == "The Master's Reach")
    lines = ctx.corrected_raw(reach["name"], reach["raw"]).split("\n")
    assert any(t.startswith("LedgerShare:OpenWeakness") and "Recouped as Life" in t for t in lines), lines
