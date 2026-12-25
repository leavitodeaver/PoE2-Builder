"""R10 MODEL10 through a real PoB engine: the totem reading's TotemLife and the crit-only Armour Break's CritChance are
PoB's real fields. Boots one PoB engine for the module."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons

LINE = "50% reduced Slowing Potency of Debuffs on You while you have a Totem"


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump; run `uv run python -m builder.data dump`")
    from builder.pob.engine import PobEngine

    enabled = faulthandler.is_enabled()
    faulthandler.disable()
    yield PobEngine()
    if enabled:
        faulthandler.enable()


def _build(engine, main: str):
    payload = make_payload(BuildRequest(main_skill=main, level=90))
    skeleton = enumerate_skeletons(Context(payload), [main])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    return search.build


def test_totem_slowing_potency_on_a_real_totem_main_and_not_on_a_plain_main(engine):
    from builder.search import assumptions, conditions

    totem = _build(engine, "Shockwave Totem")
    texts, how = assumptions.charm_slow_texts(totem, [LINE])
    print("PROBE MODEL10 totem", texts, how, flush=True)
    assert texts == ["50% reduced Slowing Potency of Debuffs on You"]
    plain = _build(engine, "Boneshatter")
    texts, how = assumptions.charm_slow_texts(plain, [LINE])
    print("PROBE MODEL10 plain", texts, how, flush=True)
    assert texts == [] and "none beside it was read" in how  # (MISSING7 15: a totem beside the main skill counts)
    stats = plain.call("stats", fields=["CritChance"])
    crit = float(stats.get("CritChance") or 0)
    scale, why = conditions.break_amount_scale(["Critical Hits Break 25% increased Armour"], stats)
    print("PROBE MODEL10 crit break", crit, scale, why, flush=True)
    assert crit > 0 and scale == pytest.approx(1 + 0.25 * min(crit, 100) / 100)


def test_the_bridge_publishes_impales_an_extracting_hit_takes(engine):
    from builder.search import models, r10_models10

    build = _build(engine, "Boneshatter")
    fields = ["LedgerImpaleExtract", "LedgerImpaleExtractEach"]
    before = build.call("stats", fields=fields)
    mods = r10_models10.impale_extra_mods(["15% Surpassing chance to extract an additional Impale",
                                           "25% Surpassing chance to extract an additional Impale"])
    build.call("setAssumptions", mods=mods, fields=[])
    after = build.call("stats", fields=fields)
    print("PROBE MODEL10 impale", before, after, flush=True)
    assert float(before["LedgerImpaleExtractEach"]) == pytest.approx(1.0)
    assert float(after["LedgerImpaleExtractEach"]) == pytest.approx(1.4)
    assert models.impale_parts({**after, "AverageHit": 1, "TotalDPS": 1})["extract"] == pytest.approx(
        1.4 * float(after["LedgerImpaleExtract"]))


def test_mana_flask_removals_read_the_real_builds_flask_uses(engine):
    from builder.search import assumptions, passive_models

    build = _build(engine, "Boneshatter")
    lines = ["Remove Ignite on you when you use a Mana Flask", "Remove Shock on you when you use a Mana Flask"]
    uses = passive_models.flask_uses(build)
    # (TRAIN177: merged with MECHD34, ignite_removals takes mana_uses 4th (the Ignite line) and flask_rates by name)
    got = assumptions.ignite_removals(lambda: (0.0, ""), [], lines, flask_rates=lambda: passive_models.flask_uses(build))
    print("PROBE MODEL10 flask removals", uses, got, flush=True)
    mana = uses.get("Mana", (0.0, ""))[0]
    assert "Ignite" not in (got or {}) and got["Shock"][0] == pytest.approx(mana)  # (Ignite: MECHD34's reader)
    assert got["Shock"][1].startswith("your next Mana Flask")


def test_buried_blades_in_your_presence_on_a_real_earthrend_build(engine):
    from types import SimpleNamespace

    from builder.preview import skills as preview_skills
    from builder.search import models, r10_models10

    build = _build(engine, "Earthrend")
    texts = list(r10_models10.BLADE_TEXT.values())
    parsed = build.call("parseLines", lines=texts)["results"]
    print("PROBE MODEL11 parse", [(r["line"], r["supported"], [p["name"] for p in r["parsed"]]) for r in parsed], flush=True)
    assert all(r["supported"] for r in parsed)
    assert [r["parsed"][0]["name"] for r in parsed] == ["Damage", "LightningDamage", "RageEffect", "EnemyShockMagnitude"]
    stats = build.call("stats", fields=list(dict.fromkeys([*models.MODEL_FIELDS, *preview_skills.FIELDS, "PresenceRadius"])))
    lines = ["12% increased Damage while a Buried Blade is in your Presence",
             "2% increased Magnitude of Shock you inflict per Buried Blade in your Presence"]
    mods, notes, _ = r10_models10.blade_presence_model(build, SimpleNamespace(name="Earthrend"), stats, lines)
    print("PROBE MODEL11 presence", stats.get("PresenceRadius"), stats.get("Speed"), mods,
          [n["basis"] for n in notes], flush=True)
    assert float(stats.get("PresenceRadius") or 0) > 0
    assert len(mods) == 2 and all(m["scale"] > 0 for m in mods) and "Earthrend" in notes[0]["basis"]


def test_mana_regen_flask_line_reads_pobs_mana_regen_increase(engine):
    from builder.search import r10_models10

    build = _build(engine, "Boneshatter")
    stats = build.call("stats", fields=["ManaRegenInc", "ManaRegen"])
    halves = ["Increases and Reductions to Mana Regeneration Rate also", "apply to amount of Mana Recovered by Flasks"]
    inc, how = r10_models10.mana_regen_flask_inc(build, halves)
    print("PROBE MODEL11 mana regen", stats, inc, how, flush=True)
    assert stats.get("ManaRegenInc") is not None and inc == pytest.approx(float(stats["ManaRegenInc"]))


def test_rage_while_a_buried_blade_reads_the_real_builds_blades(engine):
    from types import SimpleNamespace

    from builder.preview import skills as preview_skills
    from builder.search import models, r10_models10

    build = _build(engine, "Earthrend")
    stats = build.call("stats", fields=list(dict.fromkeys([*models.MODEL_FIELDS, *preview_skills.FIELDS, "PresenceRadius"])))
    share, how = r10_models10.blade_presence_share(build, SimpleNamespace(name="Earthrend"), stats)
    plain = _build(engine, "Boneshatter")
    stats2 = plain.call("stats", fields=list(dict.fromkeys([*models.MODEL_FIELDS, "PresenceRadius"])))
    none, none_how = r10_models10.blade_presence_share(plain, SimpleNamespace(name="Boneshatter"), stats2)
    print("PROBE MODEL11 rage blades", share, how, none, none_how, flush=True)
    assert share > 0.5 and none == 0.0


def test_mana_flask_infusions_read_the_real_builds_mana_flask(engine):
    from builder.search import assumptions, passive_models, r10_models10

    build = _build(engine, "Boneshatter")
    line = "30% chance to gain a random Elemental Infusion when you use a Mana Flask"
    mana = passive_models.flask_uses(build).get("Mana", (0.0, ""))[0]
    rate, how = r10_models10.mana_flask_infusions(build, [line])
    supply, used = assumptions.infusion_supply({}, [line], set(), flask=(rate, how))
    print("PROBE MODEL11 flask infusions", mana, rate, how, supply, flush=True)
    assert rate == pytest.approx(0.3 * mana) and supply["Fire"] == pytest.approx(rate / 3)


def test_totem_summons_and_pinned_share_read_from_a_real_settled_build(engine):
    from builder.search import r10_models10

    totem = _build(engine, "Shockwave Totem")
    rate, how = r10_models10.totem_summons(totem)
    plain = _build(engine, "Boneshatter")
    shares = getattr(plain, "enemy_shares", None)
    mods, pin_how = r10_models10.impale_pinned_mods(
        ["Impales inflicted on targets Pinned by you have 50% increased Magnitude"], plain)
    print("PROBE MODEL11 totem summons", rate, how, "| enemy_shares", shares, mods, pin_how, flush=True)
    assert rate > 0 and "Shockwave Totem" in how
    assert isinstance(shares, dict) and "Pinned" in shares


def test_bleeding_per_hit_recently_on_a_real_build(engine):
    from types import SimpleNamespace

    from builder.preview import skills as preview_skills
    from builder.search import models, r10_models10

    build = _build(engine, "Boneshatter")
    stats = build.call("stats", fields=list(dict.fromkeys([*models.MODEL_FIELDS, *preview_skills.FIELDS])))
    line = "5% increased Magnitude of Bleeding for each time you have Hit an Enemy Recently, up to 50%"
    mods, notes, _ = r10_models10.bleed_per_hit_model(build, SimpleNamespace(name="Boneshatter"), stats, [line])
    before = build.call("stats", fields=["BleedDPS", "BleedChanceOnHit"])
    build.call("setAssumptions", mods=mods + [models.raw_mod("BleedChance", "BASE", 100)], fields=[])
    after_on = build.call("stats", fields=["BleedDPS"])
    build.call("setAssumptions", mods=[models.raw_mod("BleedChance", "BASE", 100)], fields=[])
    after_off = build.call("stats", fields=["BleedDPS"])
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE MODEL11 bleed", stats.get("Speed"), mods, notes[0]["basis"], before, after_off, after_on, flush=True)
    assert mods and 0 < mods[0]["value"] <= 50
    assert float(after_on["BleedDPS"]) > float(after_off["BleedDPS"]) > 0


def test_exposure_kept_while_ailing_on_a_real_chilling_build(engine):
    from builder.search import conditions, models

    build = _build(engine, "Frostbolt")
    # (a big flat Cold hit so the boss is Chilled: PoB Chills a hit only past 1% of the boss's Ailment Threshold)
    build.call("setAssumptions", mods=[models.raw_mod("ColdMin", "BASE", 20000), models.raw_mod("ColdMax", "BASE", 24000)],
               fields=[])
    stats = build.call("stats", fields=conditions.EVIDENCE_FIELDS)
    build.call("setAssumptions", mods=[], fields=[])
    ailing, named = conditions.elemental_ailing(stats)
    line = "Exposure you inflict does not expire on Enemies affected by an Elemental Ailment"
    src = "20% chance to inflict Exposure on Hit"
    plain = conditions._exposure_uptime("Cold")([src], dict(stats))
    kept = conditions._exposure_uptime("Cold")([src, line], dict(stats))
    print("PROBE MODEL12 exposure kept", ailing, named, "|", plain, "|", kept, flush=True)
    assert ailing > 0 and "Chilled" in named
    assert "kept while the boss" in kept[1] and kept[2] > plain[2]


def test_necrotic_count_reads_the_real_builds_poisons(engine, monkeypatch):
    from builder import rules10
    from builder.search import models, r10_models10

    monkeypatch.setattr(rules10, "on", lambda: True)
    build = _build(engine, "Boneshatter")
    build.call("setAssumptions", mods=[models.raw_mod("PoisonChance", "BASE", 100)], fields=[])
    line = "15% increased Impale Magnitude per Necrotic Poison on target, up to a maximum of 45%"
    count, how = r10_models10.necrotic_count(build, ["Poison you inflict is Necrotic"])
    mods, text = r10_models10.impale_necrotic_mods([line, "Poison you inflict is Necrotic"], build)
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE MODEL12 necrotic", count, how, mods, text, flush=True)
    assert count > 0 and mods and 0 < mods[0]["value"] <= 45


def test_bleed_consumed_recently_reads_the_real_builds_consumers(engine):
    from types import SimpleNamespace

    from builder.preview import skills as preview_skills
    from builder.search import models, r10_models10

    line = "25% increased Magnitude of Bleeding you inflict if you have consumed Bleeding Recently"
    plain = _build(engine, "Boneshatter")
    stats = plain.call("stats", fields=list(dict.fromkeys([*models.MODEL_FIELDS, *preview_skills.FIELDS])))
    mods, notes, _ = r10_models10.bleed_consumed_model(plain, SimpleNamespace(name="Boneshatter"), stats, [line])
    print("PROBE MODEL12 bleed consumed plain", getattr(plain, "consume_stats", None), mods, notes[0]["basis"], flush=True)
    assert mods == []
    hunt = _build(engine, "Blood Hunt")
    stats = hunt.call("stats", fields=list(dict.fromkeys([*models.MODEL_FIELDS, *preview_skills.FIELDS])))
    rate, how = r10_models10.bleed_consumes(hunt, stats)
    mods, notes, _ = r10_models10.bleed_consumed_model(hunt, SimpleNamespace(name="Blood Hunt"), stats, [line])
    print("PROBE MODEL12 bleed consumed hunt", getattr(hunt, "consume_stats", None), rate, how, mods, flush=True)
    assert rate > 0 and mods and 0 < mods[0]["value"] <= 25


def test_life_flask_poison_removal_reads_the_real_builds_life_flask(engine):
    from builder.search import boss_hits, passive_models, r10_models10

    build = _build(engine, "Boneshatter")
    uses = passive_models.flask_uses(build)
    scale, how = r10_models10.life_flask_poison_scale(["Remove Poison on you when you use a Life Flask"],
                                                      lambda: uses, boss_hits.POISON_SECONDS)
    print("PROBE MODEL12 life flask poison", uses, scale, how, flush=True)
    assert 0 < scale <= 1.0
    assert (scale < 1.0) == (uses["Life"][0] > 0)


def test_freeze_extra_consume_lengthens_a_consumed_freeze_on_a_real_build(engine, monkeypatch):
    from builder import rules10
    from builder.search import conditions, models

    monkeypatch.setattr(rules10, "on", lambda: True)
    build = _build(engine, "Frostbolt")
    build.call("setAssumptions", mods=[models.raw_mod("ColdMin", "BASE", 20000), models.raw_mod("ColdMax", "BASE", 24000)],
               fields=[])
    stats = build.call("stats", fields=conditions.EVIDENCE_FIELDS)
    build.call("setAssumptions", mods=[], fields=[])
    line = "5% Surpassing chance per monster Power for Freeze you inflict to be Consumable +1 time before being removed"
    base = {**stats, "_consumes": {"Freeze": "Frostbolt (test)"}}
    plain = models.immobilised_share({**base, "_texts": []}, "Freeze")
    more = models.immobilised_share({**base, "_texts": [line]}, "Freeze")
    print("PROBE MODEL12 freeze consume", stats.get("FreezeBuildupAvg"), plain, "|", more, flush=True)
    assert stats.get("FreezeBuildupAvg") and "takes 3 Consumes" in plain[1] and "takes 4 Consumes" in more[1]
    assert more[0] >= plain[0]


def test_mana_low_charges_reach_a_real_builds_charge_gain(engine):
    from dataclasses import replace

    from builder.search import flasks

    build = _build(engine, "Boneshatter")
    gain = flasks.Charges.of(build)
    low = replace(gain, mana_low_charges=0.5, mana_low_below=10)
    ten = {"kind": "Flask", "chargesUsed": 10, "chargesMax": 60}  # (a use of 10: under 10 all the way up)
    twenty = {"kind": "Flask", "chargesUsed": 20, "chargesMax": 60}
    plain, more = flasks.charges_per_second(ten, gain, "Mana"), flasks.charges_per_second(ten, low, "Mana")
    stuck = flasks.charges_per_second(twenty, low, "Mana")
    print("PROBE MODEL12 mana low charges", gain.mana_flask, gain.flask, plain, more, stuck, flush=True)
    assert gain.mana_low_charges == 0.0 and more > plain
    if plain == 0:  # (no other gain against a lone boss: a 20-charge use is never reached, stuck at 10)
        assert more == pytest.approx(0.5) and stuck == 0.0
