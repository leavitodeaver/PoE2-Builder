"""COVU2 (the affix / unique coverage lane after COVU1, 5 Dec 2026): pure tests for its models and ledger entries (no PoB)."""
import pytest

from builder.ledger import model_entry, translate
from builder.search import models


def test_vertex_equipment_line_zeroes_pobs_item_requirement_multiplier():
    entry, lines = translate("Equipment has no Attribute Requirements")
    assert entry.id == "covu2-vertex-equipment-no-attribute-requirements"
    assert lines == ["mod:GlobalItemAttributeRequirements MORE -100"]
    # the Skill Gems variant and the old 50% line are PoB's own parses, not this entry's
    assert translate("Skill Gems have no Attribute Requirements") is None or \
        translate("Skill Gems have no Attribute Requirements")[0].id != entry.id


def test_corpses_not_destroyed_serve_more_uses():
    texts = ["25% chance to not destroy Corpses when Consuming Corpses", "15% chance to not destroy Corpses when "
             "Consuming Corpses", "+10 to Intelligence"]
    assert models.corpse_keep_texts(texts) == 40.0
    assert model_entry(texts[0]).id == "model-covu2-corpse-not-destroyed"
    stats = {models.ADD_KILLS_STAT: 1.0, models.CORPSE_KEEP_STAT: {"all": 40.0, "skills": {"Detonate Dead": 25.0}}}
    assert models.corpse_keep_factor(stats, "Detonate Dead") == (pytest.approx(1 / 0.35), pytest.approx(0.65))
    assert models.corpse_keep_factor(stats, "Bitter Dead")[0] == pytest.approx(1 / 0.6)
    assert models.corpse_keep_factor({}, "Detonate Dead") == (1.0, 0.0)
    # held below 1 (a corpse never destroyed would be used for ever)
    capped = {models.CORPSE_KEEP_STAT: {"all": 150.0}}
    assert models.corpse_keep_factor(capped, "x")[0] == pytest.approx(1 / (1 - models.CORPSE_KEEP_MAX))

    detonate = models.Skill("Detonate Dead", group=2, spell=True, triggered=True, corpses=True)
    base = {models.ADD_KILLS_STAT: 1.0}
    rate = lambda mods: next(m["value"] for m in mods if m.get("key") == "triggerRate" and m["skill"] == "Detonate Dead")
    before, _ = models.corpse_model([detonate], [], base)
    after, notes = models.corpse_model([detonate], [], stats)
    assert rate(after) == pytest.approx(rate(before) / 0.35, abs=1e-3)
    assert any(n["label"] == "Detonate Dead: corpses reused*" for n in notes)
    # no supply: still nothing (0 x anything), and no reuse note
    after, notes = models.corpse_model([detonate], [], {models.CORPSE_KEEP_STAT: {"all": 40.0}})
    assert rate(after) == 0 and not any("reused" in n["label"] for n in notes)


def test_gloomform_smoke_cloud_blinds_a_boss_within_two_metres_while_standing():
    from builder.search import conditions
    line = "You have a Smoke Cloud around you while stationary"
    blinded = conditions.debuff_uptime("conditionEnemyBlinded")
    near = {"_distance_choice": (1.5, "melee"), "_rolling": 0.1}
    assert conditions.smoke_cloud_blind([line], near)[0] == pytest.approx(0.9)  # all fight but the dodge rolls
    value, basis = blinded([line], near)[:2]
    assert value and "Smoke Cloud" in basis
    far = {"_distance_choice": (6.0, "ranged")}
    assert conditions.smoke_cloud_blind([line], far)[0] == 0.0
    moving = {"_distance_choice": (1.5, "melee"), "_moving": True}
    assert conditions.smoke_cloud_blind([line], moving)[0] == 0.0
    assert conditions.smoke_cloud_blind(["+10 to Dexterity"], near) is None


def test_batch3_entries_match_their_lines():
    from builder.ledger import play_row_entry
    line = "Your speed is Unaffected by Slows while Sprinting"
    assert model_entry(line) is None  # (a play row: no item re-score)
    assert play_row_entry(line).id == "play-row-covu2-sprint-unaffected-by-slows"
    entry, lines = translate("Dodge Roll passes through Enemies")
    assert entry.id == "no-effect-covu2-ghostmarch-roll-phasing" and lines == []


def test_prayers_for_rain_recharge_runs_its_first_four_seconds_whatever_lands():
    import math
    from builder.search import flasks, objective
    line = "Energy Shield Recharge is not interrupted by Damage if Recharge began Recently"
    assert flasks.es_unbroken_window([line]) == 4.0 and flasks.es_unbroken_window(["+10 to Intelligence"]) == 0.0
    # the closed form at s0 = e^(-L T): (w L + 1) / (e^(L T) + w L)
    L, T, w = 0.5, 4.0, 4.0
    s0 = math.exp(-L * T)
    assert flasks.recharge_unbroken_share(s0, L, w) == pytest.approx((w * L + 1) / (math.exp(L * T) + w * L))
    assert flasks.recharge_unbroken_share(s0, L, 0.0) == s0 and flasks.recharge_unbroken_share(1.0, L, w) == 1.0
    stats = {"EnergyShieldRecharge": 100.0, "EnergyShieldRechargeDelay": 4.0}
    before = objective.es_recharge(stats, L)
    after = objective.es_recharge({**stats, flasks.ES_UNBROKEN_FIELD: 4.0}, L)
    # (the default boss's hits leave damage over time too: before is below e^(-L T); the window applies to it as it is)
    assert after[1] == pytest.approx(flasks.recharge_unbroken_share(before[1], L + objective.own_events(stats), w))
    assert after[0] > before[0]


def test_command_recently_regeneration_follows_the_builds_own_commands():
    line = "Regenerate 5% of maximum Life per Second if you have used a Command Skill Recently"
    assert model_entry(line).id == "model-covu2-command-recently-regen"
    reaver = models.Skill("Summon Skeletal Reaver", group=2, summon={"persistent": True, "duration": 0, "limit": 2})
    # Enrage: 4 s cooldown, used on it: a Command in every 4 s window -> all fight
    mods, notes = models.command_recent_regen_model([line], [reaver])
    assert [(m["line"], m["scale"]) for m in mods] == [("Regenerate 1% of maximum Life per second", 5.0)]
    slower = models.Skill("Summon Skeletal Reaver", group=2, cooldown_recovery=0.5,
                          summon={"persistent": True, "duration": 0, "limit": 2})  # (8 s between Enrages: half)
    mods, _ = models.command_recent_regen_model([line], [slower])
    assert mods[0]["scale"] == pytest.approx(2.5)
    # no Command pressed: 0, said
    mods, notes = models.command_recent_regen_model([line], [])
    assert mods == [] and "no Command" in notes[0]["basis"]
    assert models.command_recent_regen_model(["+10 to Strength"], [reaver]) == ([], [])


def _wait_numeric(L, T, survive, n=20000):
    """E[e^(-L W)], W = min(T, X) with P(X > w) = survive(w): 1 - L * int_0^T e^(-L w) P(W > w) dw."""
    import math
    h = T / n
    return 1 - L * sum(math.exp(-L * (i + 0.5) * h) * survive((i + 0.5) * h) for i in range(n)) * h


def test_clock_starts_cut_the_recharge_wait():
    import math
    from builder.search import flasks, objective
    L, T = 0.6, 4.0
    for P in (1.5, 4.0, 9.0):  # evenly spaced starts, phase uniform: P(X > w) = 1 - w / P
        assert flasks.start_wait(L, T, period=P) == pytest.approx(_wait_numeric(L, T, lambda w: max(0.0, 1 - w / P)),
                                                                  abs=1e-6)
    r = 0.3  # random starts
    assert flasks.start_wait(L, T, rate=r) == pytest.approx(_wait_numeric(L, T, lambda w: math.exp(-r * w)), abs=1e-6)
    assert flasks.start_wait(L, T) == pytest.approx(math.exp(-L * T))
    held = flasks.start_wait(L, T, held=0.3, rate=r)
    assert held == pytest.approx(0.5 + 0.5 * flasks.start_wait(L, T, rate=r))  # (a held start on half the gaps)
    # Jiquani's: 2000 Mana at 500 Mana/s -> every 4 s; at 2000 / s the 2 s floor; none spent: 0
    lines = ["Energy Shield Recharge starts after spending a total of", " 2000 Mana, no more than once every 2 seconds"]
    assert flasks.es_spend_start_period(lines, 500.0)[0] == pytest.approx(4.0)
    assert flasks.es_spend_start_period(lines, 2000.0)[0] == pytest.approx(2.0)
    assert flasks.es_spend_start_period(lines, 0.0)[0] == 0.0 and flasks.es_spend_start_period([], 500.0)[0] == 0.0
    stats = {"EnergyShieldRecharge": 100.0, "EnergyShieldRechargeDelay": T}
    plain = objective.es_recharge(stats, L)[1]
    assert objective.es_recharge({**stats, flasks.ES_PERIODIC_START_FIELD: 4.0}, L)[1] > plain
    assert objective.es_recharge({**stats, flasks.ES_RANDOM_START_FIELD: r}, L)[1] > plain
    for line in (*lines, "Your Energy Shield Recharge starts when your Minions are Reformed"):
        assert model_entry(line) is not None, line


def test_abyssal_timeless_unstable_line_is_a_crafting_rule():
    entry, lines = translate("Desecration makes this item unstable")
    assert entry.id == "no-effect-covu2-abyssal-timeless-unstable" and lines == []


def test_merit_of_service_ally_block_is_unreachable():
    entry, lines = translate("Allies in your Presence have Block Chance equal to yours")
    assert entry.id == "unreachable-covu2-merit-of-service-ally-block" and lines == []
