"""(FIX3, U708) Salvo's Seals hold for a whole channel: a held Oil Barrage is one use (27643583, KeywordPopups Seal: "that use of
the skill will gain some benefit based on how many Seals it had"); with Nova Projectiles the circle, not random directions."""
import pytest

from builder.search import models
from builder.search.models import Skill

SALVO = {models.SALVO_PROJECTILE_STAT: 1, models.SALVO_INTERVAL_STAT: 1000, models.SALVO_MAX_STAT: 6}


def factor(main, stats, distance=20):
    mods, notes = models.salvo_model([main], stats, main, {"enemyDistance": distance}, [])
    value = next(m["value"] for m in mods if m.get("name") == "DPS")
    return 1 + value / 100, next(n for n in notes if n["entry"] == models.SALVO_ENTRY)


def oil(share, charges=3, plain=100.0, held=350.0, volley=False):
    return {"share": share, "charges": charges, "plain": plain, "held": held, "volley": volley}


def test_the_channel_keeps_the_seals_it_began_with():
    main = Skill("Oil Barrage", 1, attack=True, support_stats=SALVO)
    q = models.salvo_hit_chance(2.0)
    before, _ = factor(main, {"Speed": 8.0, "ProjectileCount": 3})
    assert before == pytest.approx((3 + 1 / 8) * q / 3, abs=1e-4)
    # a 4.5 s channel every 15 s: six seconds without a plain use fill the six Seals, and that pays (350 against 100)
    got, note = factor(main, {"Speed": 8.0, "ProjectileCount": 3, models.SALVO_OIL: oil(0.3)})
    seals = 4.5 / 8  # a plain use's own
    want = ((10.5 - 6) * 100 * (3 + seals) / 3 + 4.5 * 350 * 9 / 3) / (10.5 * 100 + 4.5 * 350) * q
    assert got == pytest.approx(want, abs=1e-4) and got > 1.8 * before
    assert "6.00 Seals for all of its 4.5 s" in note["basis"] and "no plain use in the last 6.0 s" in note["basis"]


def test_waiting_only_where_it_pays_and_no_charges_as_before():
    main = Skill("Oil Barrage", 1, attack=True, support_stats=SALVO)
    q = models.salvo_hit_chance(2.0)
    seals = 4.5 / 8
    # the held part worth little: no waiting, the last plain use's Seals
    got, note = factor(main, {"Speed": 8.0, "ProjectileCount": 3, models.SALVO_OIL: oil(0.3, held=10.0)})
    assert got == pytest.approx((3 + seals) * q / 3, abs=1e-4) and "no plain use" not in note["basis"]
    # no Power Charges: every use a plain one, 4.5 attack times long
    got, _ = factor(main, {"Speed": 8.0, "ProjectileCount": 3, models.SALVO_OIL: oil(0.0)})
    assert got == pytest.approx((3 + seals) * q / 3, abs=1e-4)
    # held all the time (0.5's rules): the Seals of the channel's own time
    got, _ = factor(main, {"Speed": 8.0, "ProjectileCount": 3, models.SALVO_OIL: oil(1.0)})
    assert got == pytest.approx((3 + 4.5) * q / 3, abs=1e-4)


def test_the_volley_lines_hits_a_second_are_turned_back_into_attacks():
    main = Skill("Oil Barrage", 1, attack=True, support_stats=SALVO)
    plain, _ = factor(main, {"Speed": 8.0, "ProjectileCount": 3, models.SALVO_OIL: oil(0.0)})
    hits, _ = factor(main, {"Speed": 8.0 * 3 / 4.5, "ProjectileCount": 3, models.SALVO_OIL: oil(0.0, volley=True)})
    assert hits == pytest.approx(plain)


def test_nova_projectiles_beside_salvo_sends_a_circle(monkeypatch):
    both = {**SALVO, models.NOVA_STAT: 1}
    arrow = Skill("Lightning Arrow", 1, attack=True, support_stats=both)
    assert factor(arrow, {"Speed": 0.5, "ProjectileCount": 1})[0] == pytest.approx(1.0)  # (the aimed one hits)
    seq = Skill("Oil Barrage", 1, attack=True, support_stats=both)
    got, note = factor(seq, {"Speed": 8.0, "ProjectileCount": 3})
    assert got == pytest.approx(1 / 3, abs=1e-4) and "circle" in note["basis"]
    monkeypatch.setattr(models, "SALVO_CHANNEL", False)
    q = models.salvo_hit_chance(2.0)
    assert factor(arrow, {"Speed": 0.5, "ProjectileCount": 1})[0] == pytest.approx(1 - (1 - q) ** 3, abs=1e-4)
    assert factor(seq, {"Speed": 8.0, "ProjectileCount": 3, models.SALVO_OIL: oil(0.3)})[0] == pytest.approx(
        (3 + 1 / 8) * q / 3, abs=1e-4)
