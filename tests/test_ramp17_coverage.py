"""RAMP17 (re-verifying COVP1's curse-removal 'no effect' close by meaning): removing a Curse from yourself strips the
curses the build puts on itself (Soul Mantle, reflected curses): models.self_curse_removal_rate / soul_mantle_removal /
reflected_curse_removal. Engine-free."""
import json
import math
from pathlib import Path
from types import SimpleNamespace

import pytest

from builder.ledger import model_entry
from builder.search import models, recovery

_TREE = Path(__file__).resolve().parents[1]
FLASK = "Remove a Curse when you use a Mana Flask"
CHANNEL = "Remove a Curse after Channelling for 2 seconds"
SOUL = "Inflicts a random Curse on you when your Totems die"


@pytest.mark.parametrize("text", [FLASK, CHANNEL])
def test_the_lines_feed_the_model(text):
    entry = model_entry(text)
    assert entry is not None and entry.id == models.SELF_CURSE_REMOVAL_ENTRY


def test_pobs_tree_holds_the_lines_and_leaves_them_unparsed():
    tree = (_TREE / "vendor/PathOfBuilding-PoE2/src/TreeData/0_5/tree.lua").read_text(encoding="utf-8")
    cache = (_TREE / "vendor/PathOfBuilding-PoE2/src/Data/ModCache.lua").read_text(encoding="utf-8")
    for text in (FLASK, CHANNEL):
        assert f'"{text}"' in tree
        assert f'c["{text}"]={{nil,' in cache


def test_the_removal_rate_comes_from_the_build():
    assert models.self_curse_removal_rate([], 0.3, "", 1.0, "")[0] == 0.0
    rate, how, lower, every = models.self_curse_removal_rate([FLASK], 0.3, "flask", 0.0, "")
    assert rate == pytest.approx(0.3) and lower == pytest.approx(0.3) and every == 0.0 and "flask" in how
    rate, how, lower, every = models.self_curse_removal_rate([CHANNEL], 0.0, "", 0.5, "ch")
    assert rate == pytest.approx(0.25) and lower == 0.0  # (once every 2 s of half the fight; once a channel: a row)
    assert models.self_curse_removal_rate([FLASK, CHANNEL], 0.0, "no flask", 0.0, "")[0] == 0.0  # no source: 0


def test_the_lines_read_by_meaning():
    """(A64-11) "a Curse" takes one, "N Curses" N, "Curses" / "all Curses" every curse on you a use."""
    assert models.self_curse_removal_rate(["Remove 2 Curses when you use a Mana Flask"], 0.3, "", 0, "")[0] ==         pytest.approx(0.6)
    for text in ("Remove Curses when you use a Mana Flask", "Remove all Curses when you use a Mana Flask"):
        rate, _, _, every = models.self_curse_removal_rate([text], 0.3, "", 0, "")
        assert rate == 0.0 and every == pytest.approx(0.3)


def test_the_share_on_you():
    lam, d = 0.2, 6.0
    assert models.curse_on_you_share(lam, d, 0.0) == pytest.approx(1 - math.exp(-lam * d))
    shares = [models.curse_on_you_share(lam, d, mu) for mu in (0.0, 0.1, 0.5, 2.0)]
    assert shares == sorted(shares, reverse=True) and shares[-1] > 0


def test_soul_mantle_reads_the_shorter_duration():
    deaths, rate = 1.0, 0.2
    assert models.soul_mantle_removal([SOUL], deaths, 0.0, "") == ([], [])
    assert models.soul_mantle_removal([SOUL], 0.0, rate, "") == ([], [])
    before = recovery.soul_mantle([SOUL], deaths, "test")[1]
    extra, rows = models.soul_mantle_removal([SOUL], deaths, rate, "flask")
    after = recovery.soul_mantle([SOUL] + extra, deaths, "test")[1]
    lam, up = deaths / 5, before
    for _ in range(8):
        up = models.curse_on_you_share(lam, 6.0, rate / (1 + 4 * up))
    assert after == pytest.approx(up, rel=1e-4) and after < before
    assert rows and rows[0]["entry"] == models.SELF_CURSE_REMOVAL_ENTRY


def test_soul_mantle_with_the_builds_own_duration_line():
    own = "50% reduced Duration of Curses on you"
    extra, _ = models.soul_mantle_removal([SOUL, own], 1.0, 0.2, "flask")
    after = recovery.soul_mantle([SOUL, own] + extra, 1.0, "test")[1]
    up = 1 - math.exp(-0.2 * 3.0)
    for _ in range(8):
        up = models.curse_on_you_share(0.2, 3.0, 0.2 / (1 + 4 * up))
    assert after == pytest.approx(up, rel=1e-4)


def test_a_reflected_curse_cast_by_hand_returns_once_a_duration():
    uses = [models.CurseUse("Enfeeble", 1.0, "", by_hand=True, duration=8.0),
            models.CurseUse("Despair", 1.0, "", by_hand=False, duration=8.0)]
    mods, rows = models.reflected_curse_removal(["Enfeeble", "Despair"], uses, 0.5, "flask")
    mu = 0.5 / 2
    kept = (1 - math.exp(-mu * 8.0)) / (mu * 8.0)
    more = [m for m in mods if m["name"] == "CurseEffectOnSelf"]
    count = [m for m in mods if m["name"] == "Multiplier:CurseOnSelf"]
    assert len(more) == 1 and more[0]["value"] == pytest.approx((kept - 1) * 100, abs=1e-3)
    assert len(count) == 1 and count[0]["value"] == pytest.approx(kept - 1, abs=1e-3)
    assert "Despair: kept whole" in rows[0]["value"]
    assert models.reflected_curse_removal(["Enfeeble"], uses, 0.0, "") == ([], [])


def _stat_carriers(stat: str) -> list[str]:
    tables = _TREE / "data/game-26650308/tables"
    if not tables.exists():
        pytest.skip("no game tables")
    load = lambda n: json.loads((tables / f"{n}.json").read_text(encoding="utf-8"))
    index = next(r["_index"] for r in load("Stats") if r["Id"] == stat)
    out = [p["Id"] for p in load("PassiveSkills") if index in (p.get("Stats") or [])]
    out += [m["Id"] for m in load("Mods") if index in [m.get(f"Stat{i}") for i in range(1, 7)]]
    out += [g["Id"] for g in load("GrantedEffectStatSets")
            if any(index in (g.get(k) or []) for k in ("ImplicitStats", "ConstantStats"))]
    return out


@pytest.mark.parametrize("stat, carriers", [("remove_curse_on_mana_flask_use", ["mana_flasks13"]),
                                             ("remove_x_curses_after_channelling_for_2_seconds", ["channelling18"])])
def test_the_removal_stats_carriers(stat, carriers):
    assert _stat_carriers(stat) == carriers  # (the (checked: ...) tag's search, by stat)


# (RAMP17, one-rule sweep) Lightning Rod's chain bursts reach the boss only while it stays within the standing Rod's
# burst: models.rod_stay / rod_burst_model(boss=...).
def _moving_boss():
    from builder.search import bosses

    for name in bosses.PRESETS:
        boss = {"_boss": name}
        if bosses.relocations(boss, gain=False)[0] > 0:
            return boss
    pytest.skip("no preset moves")


def test_the_rod_radius_and_delay_are_the_games():
    tree = (_TREE / "vendor/PathOfBuilding-PoE2/src/Data/Skills/act_dex.lua").read_text(encoding="utf-8")
    at = tree.find('skills["LightningRodPlayer"] = {')
    body = tree[at:tree.find(chr(10) + 'skills["', at + 10)]
    assert '{ "active_skill_base_area_of_effect_radius", 20 }' in body
    assert models.ROD_RADIUS == 2.0
    assert '{ "skill_lightning_rod_burst_delay_ms_override_on_damaging_lightning_rod", 100 }' in tree
    assert models.ROD_BURST_DELAY == 0.1


def test_a_standing_rod_loses_the_bursts_a_moving_boss_walks_away_from():
    from builder.search import bosses

    boss = _moving_boss()
    bursts, up = models.rod_chain_bursts(3.0, 3, 2, 0.5)
    share, how, fixed = models.rod_stay(boss, 2.0, bursts, up)
    span = min(models.ROD_LIFE, models.ROD_CHAINS / (bursts / up))
    expect = bosses.stay_share(boss, 2.0, span)[0] * bosses.still_there(boss, 2.0, 0.1)[0]
    assert share == pytest.approx(expect) and 0 < share < 1 and "stands where it landed" in how
    la = models.Skill("Lightning Arrow", 1)
    still = models.added_total(models.rod_burst_model(la, 3.0, 3, 2, 0.5, 5000.0, "t")[0])
    mods, notes = models.rod_burst_model(la, 3.0, 3, 2, 0.5, 5000.0, "t", boss=boss)
    assert models.added_total(mods) == pytest.approx(still * share)
    assert "the boss standing still" in notes[0]["basis"]
    assert models.rod_stay(boss, 2.0, 0.0, 0.0) == (1.0, "", 1.0)


def test_one_removal_is_shared_between_soul_mantle_and_reflected_curses():
    """(AUDIT64 A64-11) each removal takes ONE curse of all those on you: with reflected curses beside Soul Mantle's,
    each reader's curses lose less than alone (before: each got the removals in full, spent twice)."""
    deaths, rate = 1.0, 0.2
    alone = recovery.soul_mantle([SOUL] + models.soul_mantle_removal([SOUL], deaths, rate, "f")[0], deaths, "t")[1]
    shared = recovery.soul_mantle([SOUL] + models.soul_mantle_removal([SOUL], deaths, rate, "f", 2)[0], deaths, "t")[1]
    plain = recovery.soul_mantle([SOUL], deaths, "t")[1]
    assert alone < shared < plain
    uses = [models.CurseUse("Enfeeble", 1.0, "", by_hand=True, duration=8.0)]
    solo = models.reflected_curse_removal(["Enfeeble"], uses, 0.5, "f")[0][0]["value"]
    soul = models.soul_mantle_count([SOUL], deaths, rate, 1)
    assert 0 < soul < 5
    beside = models.reflected_curse_removal(["Enfeeble"], uses, 0.5, "f", soul)[0][0]["value"]
    assert solo < beside < 0  # (a smaller cut when the removals are shared)
    mu = 0.5 / (1 + soul)
    assert beside == pytest.approx(((1 - math.exp(-mu * 8)) / (mu * 8) - 1) * 100, abs=1e-3)
    assert models.soul_mantle_count(["other"], deaths, rate) == 0.0
