"""R10 MODEL13 through a real PoB engine: the Fragment lines' SkillName-tagged modifiers reach PoB's own Ice Fragments
row (a hidden triggered skill) and leave the main skill alone."""
from __future__ import annotations

import faulthandler

import pytest

from builder.data import GameData
from builder.request.schema import BuildRequest
from builder.search.context import Context, make_payload
from builder.search.inner import Search
from builder.search.skeletons import enumerate_skeletons


@pytest.fixture(scope="module")
def engine():
    try:
        GameData()
    except FileNotFoundError:
        pytest.skip("no game-data dump")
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


def _fragment_rows(build):
    out = {}
    for group in build.groups():
        for i, skill in enumerate(group.get("skills") or [], start=1):
            if skill.get("name") in ("Ice Fragments", "Escape Shot"):
                rows = build.call("useRates", indices=[group["index"]], actives=[i])["rates"]
                if rows:
                    out[skill["name"]] = float(rows[0].get("TotalDPS") or 0)
    return out


def test_fragment_mods_reach_pobs_ice_fragments_row_only(engine):
    from builder.search import r10_models10

    build = _build(engine, "Escape Shot")
    build.call("setAssumptions", mods=[], fields=[])  # (the bare build both ways: settle's own assumptions out)
    before = _fragment_rows(build)
    mods, notes = r10_models10.fragment_mods(["Fragment Skills deal 50% increased Damage",
                                              "Fragments have a 20% chance to Detonate a second time"],
                                             ["Ice Fragments"])
    build.call("setAssumptions", mods=mods, fields=[])
    after = _fragment_rows(build)
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE MODEL13 fragment", before, after, notes[0]["value"], flush=True)
    assert before.get("Ice Fragments", 0) > 0
    ratio = after["Ice Fragments"] / before["Ice Fragments"]
    assert 1.2 < ratio <= 1.5 * 1.2 + 1e-3  # (x1.2 more, and +50% on top of the row's own increases)
    if "Escape Shot" in before:
        assert after["Escape Shot"] == pytest.approx(before["Escape Shot"])


def test_boosted_share_on_a_real_strike_main_and_its_damage_lands_on_it(engine):
    from builder.search import models, r10_models10
    from builder.search.context import skill_types_of

    build = _build(engine, "Boneshatter")
    main = build.main_group()["skills"][0]["name"] if build.main_group().get("skills") else "Boneshatter"
    tags = {t.lower() for t in ((build.ctx.gems.get("Boneshatter") or {}).get("tags") or [])}
    build.call("setAssumptions", mods=[], fields=[])
    seen = build.call("stats", fields=["Speed", "TotalDPS", *r10_models10.ANCESTRAL_RATIOS])
    lines = ["Your Strikes are Vampirically Boosted once every 6 seconds", "Boosted Skills deal 15% increased Damage",
             "Boosted Skills deal 15% increased Damage"]
    b, how = r10_models10.boosted_share(lines, "Boneshatter", skill_types_of(build.ctx, "Boneshatter"),
                                        float(seen["Speed"]), strike="strike" in tags)
    mods, notes = r10_models10.boosted_mods(lines, "Boneshatter", b, how)
    build.call("setAssumptions", mods=mods, fields=[])
    after = build.call("stats", fields=["TotalDPS"])
    # (E0) the same two with the boss's Armour off: the gain without it is the +30% x b itself
    bare = [models.raw_mod("IgnoreEnemyArmour", "FLAG", 1)]
    build.call("setAssumptions", mods=bare, fields=[])
    seen_bare = build.call("stats", fields=["TotalDPS", "MainHand.PhysicalHitAverage", "PhysicalHitAverage"])
    build.call("setAssumptions", mods=bare + mods, fields=[])
    after_bare = build.call("stats", fields=["TotalDPS"])
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE MODEL13 boosted", main, tags, seen, b, how, after, seen_bare, after_bare, flush=True)
    assert "strike" in tags
    assert b == pytest.approx(min(1.0, 1 / (6 * float(seen["Speed"]))))
    assert float(after["TotalDPS"]) > float(seen["TotalDPS"])
    # (E0: no overcount. The INC is +30% x b, and without Armour the damage moves by exactly that. With it, PoB's Armour
    # formula lets hit² / (hit + Armour / 10) through: a small hit under a boss's Armour gains up to twice as much, so
    # 1 + 0.3 b <= gain <= (1 + 0.3 b)². Was: "a little over 1 + 0.3 b", x1.107 at b 0.203 on the live data.)
    gain = float(after["TotalDPS"]) / float(seen["TotalDPS"])
    assert float(after_bare["TotalDPS"]) / float(seen_bare["TotalDPS"]) == pytest.approx(1 + 0.30 * b, rel=2e-3)
    assert 1 + 0.30 * b - 1e-6 <= gain <= (1 + 0.30 * b) ** 2 + 1e-6


def test_the_readied_lines_pob_lines_parse_and_move_a_real_main(engine):
    from builder.search import r10_models10

    build = _build(engine, "Boneshatter")
    texts = [t for _, t in r10_models10.READIED_PLAIN.values()] + ["Gain 1% of Damage as Extra Physical Damage",
                                                                    "1% increased Damage"]
    parsed = build.call("parseLines", lines=texts)["results"]
    print("PROBE MODEL13 readied parse", parsed, flush=True)
    build.call("setAssumptions", mods=[], fields=[])
    before = build.call("stats", fields=["TotalDPS", "CritMultiplier", "AreaOfEffectMod"])
    mods, notes = r10_models10.readied_mods(
        ["Skills used while Readied have 50% increased Critical Damage Bonus",
         "Skills used while Readied Gain 5% of Damage as Extra Physical Damage",
         "Skills used while Readied have 10% increased Area of Effect"], "Boneshatter", 1.0, 1.0, "test")
    build.call("setAssumptions", mods=mods, fields=[])
    after = build.call("stats", fields=["TotalDPS", "CritMultiplier", "AreaOfEffectMod"])
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE MODEL13 readied", before, after, notes[0]["value"], flush=True)
    assert float(after["TotalDPS"]) > float(before["TotalDPS"])
    assert float(after["CritMultiplier"]) > float(before["CritMultiplier"])


def test_mind_over_matter_hits_come_off_the_mana_the_cost_cap_counts(engine):
    from builder.search import models, recovery
    from builder.search.assumptions import MANA_CAP_TAG, Assumptions

    payload = make_payload(BuildRequest(main_skill="Comet", level=90))
    skeleton = enumerate_skeletons(Context(payload), ["Comet"])[0][0]
    search = Search(engine, None, payload, skeleton.as_dict(), 0)
    search.setup(quests=False)
    search.settle()
    build, assumptions = search.build, search.assumptions
    found = [models.Skill.of(s) for s in build.call("activeSkills")["skills"] if not s["disabled"]]
    main = next(s for s in found if s.name == "Comet")

    def cut(mods):
        line = next((m for m in mods if m.get("tag") == MANA_CAP_TAG), None)
        return 1 + line["value"] / 100 if line else 1.0

    build.call("setAssumptions", mods=[], fields=[])
    plain_stats = Assumptions.cap_stats(build)
    plain, _ = assumptions.mana_cap(main, {}, found)
    build.call("setAssumptions", mods=[models.raw_mod("DamageTakenFromManaBeforeLife", "BASE", 100)], fields=[])
    stats = Assumptions.cap_stats(build)
    drain, how = recovery.mom_mana_drain(stats)
    mom, notes = assumptions.mana_cap(main, {}, found)
    build.call("setAssumptions", mods=[], fields=[])
    print("PROBE MODEL13 mom", plain_stats.get("sharedMindOverMatter"), stats.get("sharedMindOverMatter"), drain, how,
          cut(plain), cut(mom), [n.get("basis", "")[:400] for n in notes][:2], flush=True)
    assert float(plain_stats.get("sharedMindOverMatter") or 0) == 0
    assert float(stats.get("sharedMindOverMatter")) == pytest.approx(100)
    assert drain > 0
    assert cut(mom) < cut(plain) or cut(plain) == 0
