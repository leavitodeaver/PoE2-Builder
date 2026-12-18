"""PARSE20 (18 Dec 2026): Hiltless's "Attacks that consume Blood-Soaked deal 3 to 6 Added Physical Damage per 10 Blood
Loss on you" (parse11_lines.blood_loss_added, assumptions.hiltless_blood_loss). Pure: no PoB."""
from __future__ import annotations

import inspect
from types import SimpleNamespace

import pytest

from builder.search import assumptions, parse11_lines as p11

ADDED = "Attacks that consume Blood-Soaked deal 3 to 6 Added Physical Damage per 10 Blood Loss on you"
SELF = "Take Physical Damage equal to 8% of your maximum Life when you use an Attack"
BLOOD = "Physical damage taken this way causes Blood Loss"


def test_added_physical_per_whole_ten_blood_loss_at_the_consuming_share():
    adds, notes = p11.blood_loss_added([ADDED, SELF, BLOOD], "Sword Slash", 0.5, 1000.0, "You are Blood-Soaked")
    # 8% of 1000 = 80 Blood Loss: 8 steps of 10 -> 24 to 48 added, at half the uses
    assert adds == [("Sword Slash", pytest.approx(12.0), pytest.approx(24.0))]
    assert "80 at each consuming use" in notes[0]["basis"] and "UNVERIFIED" in notes[0]["basis"]
    assert "without it +0" in notes[0]["play"]
    adds, _ = p11.blood_loss_added([ADDED, SELF, BLOOD], "Sword Slash", 1.0, 1234.0, "")
    assert adds[0][1] == pytest.approx(3 * 9) and adds[0][2] == pytest.approx(6 * 9)  # 98.7 -> 9 whole steps


def test_no_blood_loss_source_or_no_consuming_use_reads_zero_with_a_note():
    assert p11.blood_loss_added([SELF, BLOOD], "Sword Slash", 1.0, 1000.0, "") == ([], [])  # no line: nothing
    adds, notes = p11.blood_loss_added([ADDED, SELF], "Sword Slash", 1.0, 1000.0, "")  # self hit without Blood Loss
    assert adds == [] and notes[0]["value"] == "0" and "no Blood Loss on you" in notes[0]["basis"]
    adds, notes = p11.blood_loss_added([ADDED, SELF, BLOOD], "Sword Slash", 0.0, 1000.0, "every use in Blood Stance")
    assert adds == [] and "consumes Blood-Soaked" in notes[0]["basis"]
    assert p11.blood_loss_added([ADDED, SELF, BLOOD], None, 1.0, 1000.0, "")[0] == []


class _Build:
    def call(self, name, **_):
        assert name == "stats"
        return {"Life": 1000}


def test_only_uses_outside_blood_stance_consume_blood_soaked():
    main = SimpleNamespace(name="Sword Slash")
    raw = {"plain": 0.5, "ready": 0.2, "blood": 0.2, "sand": 0.1, "both": 0.0}
    mods, notes = assumptions.hiltless_blood_loss(_Build(), main, [ADDED, SELF, BLOOD], raw, 1.0, "always")
    # consumed = 1.0 x (0.5 + 0.2 + 0.1) = 0.8 of 24-48
    by = {m["name"]: m for m in mods}
    assert by["PhysicalMin"]["value"] == pytest.approx(24 * 0.8) and by["PhysicalMax"]["value"] == pytest.approx(48 * 0.8)
    assert all(m.get("tag") == p11.BLOOD_LOSS_ADDED_TAG for m in mods)
    assert assumptions.hiltless_blood_loss(_Build(), main, [SELF, BLOOD], raw, 1.0, "") == ([], [])


def test_the_stance_and_blade_plunge_blocks_call_it_and_the_ledger_names_it():
    from builder import ledger

    src = inspect.getsource(assumptions.Assumptions.models)
    assert src.count("hiltless_blood_loss(build, main, line_texts,") == 2
    assert ledger.model_entry(ADDED).id == "parse20-model-hiltless-blood-loss-added"


def test_every_real_preset_has_a_melee_share_from_its_hit_list():
    """(PARSE20, the manager 18 Dec 12:44) Thorns Retaliation reads each preset's melee share: the 7 presets RESEARCH #42
    didn't read now come from their hit lists' skill types (Melee-typed lower, every Attack upper), never 0 by default."""
    from builder.search import bosses, models

    real = [b for b in bosses.PRESETS if b != models.THORNS_WORST]
    assert set(real) <= set(models.THORNS_MELEE_SHARE)
    for boss in real:
        low, high = models.THORNS_MELEE_SHARE[boss]
        assert 0 <= low <= high <= 1
    assert models.THORNS_MELEE_SHARE["The Bodach"] == (8 / 42, 32 / 42)
    assert models.boss_melee_share("Olroth, Origin of the Fall")[0] == pytest.approx(6 / 25)
    assert models.boss_melee_share(models.THORNS_WORST)[0] == 0.0  # (Zarokh's 0 stays the worst case's gain)


def test_fidelio_adds_shadowstep_unless_the_ambush_model_publishes_it():
    """(PARSE20, the manager's (3)) Shadowstep's Stealth entries feed Fidelio's Lucky Deflect at its PoB use rate
    (r10_gemr1.stealth_entry_rate), added only when the published Stealth parts lack it (never twice)."""
    src = inspect.getsource(assumptions.Assumptions.models)
    at = src.index("p7_lucky.stealth_entries_read(")
    part = src[at:at + 1600]
    assert '"Shadowstep" not in lucky_pub' in part and 'stealth_entry_rate(build, lucky_grp, "Shadowstep", stats)' in part
