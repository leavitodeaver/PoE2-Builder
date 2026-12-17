"""PARSE14: 1.0 item lines PoB 1.0 can't read (the unread_10 list)."""
from types import SimpleNamespace

from builder.search import gear

ECHO = ("Echo of Kalandra\nPrimordial Blade\nLevelReq: 90\nSockets: J\nImplicits: 1\nBejewelled\n"
        "(150-200)% increased Physical Damage\nGain 10% of Physical Damage as Extra Fire Damage per Ruby Socketed\n"
        "Can only be wielded in the Main Hand\n")
PLAIN = "Plain\nPrimordial Blade\nImplicits: 0\n(150-200)% increased Physical Damage\n"


def _gear(locked=()):
    slots = {"Weapon 1": gear.SlotSpec("Two Hand Sword"), "Weapon 2": gear.SlotSpec("Two Hand Sword"),
             "Weapon 1 Swap": gear.SlotSpec("Two Hand Sword"), "Weapon 2 Swap": gear.SlotSpec("Two Hand Sword")}
    fake = SimpleNamespace(slots=slots, bans_kept_skill=lambda option: False, restriction=lambda slot: None,
                           build=SimpleNamespace(locked_slots=set(locked)))
    fake.dual_wields = lambda: gear.Gear.dual_wields(fake)
    return fake


def test_a_main_hand_only_item_is_no_choice_for_an_off_hand():
    echo, plain = SimpleNamespace(raw=ECHO), SimpleNamespace(raw=PLAIN)
    g = _gear()
    for slot in ("Weapon 2", "Weapon 2 Swap"):
        assert gear.Gear.allowed(g, slot, echo) is False
        assert gear.Gear.allowed(g, slot, plain) is True
    for slot in ("Weapon 1", "Weapon 1 Swap"):
        assert gear.Gear.allowed(g, slot, echo) is True
    tagged = SimpleNamespace(raw="X\nPrimordial Blade\n{variant:1}Can only be wielded in the Main Hand\n")
    assert gear.Gear.allowed(g, "Weapon 2", tagged) is False


def test_a_required_main_hand_only_unique_skips_the_off_hands():
    echo = SimpleNamespace(raw=ECHO, type="Two Hand Sword", sub_type=None, unique=True, base="Primordial Blade")
    plain = SimpleNamespace(raw=PLAIN, type="Two Hand Sword", sub_type=None, unique=True, base="Primordial Blade")
    assert gear.Gear.slot_for(_gear(), echo) == "Weapon 1"
    assert gear.Gear.slot_for(_gear(locked=("Weapon 1",)), echo) == "Weapon 1 Swap"
    assert gear.Gear.slot_for(_gear(locked=("Weapon 1", "Weapon 1 Swap")), echo) is None
    assert gear.Gear.slot_for(_gear(locked=("Weapon 1",)), plain) == "Weapon 2"


# --- Siegebreaker's revival cut reaches the callers that read the uncut timer before (PARSE13's gap) -------------------
from builder.search import models  # noqa: E402
from builder.search.models import Skill  # noqa: E402


def test_offering_casts_take_siegebreakers_cut():
    offering = next(iter(models.OFFERING_SECONDS))
    skills = [Skill(offering, group=1, cast_time=0.1),
              Skill("Raise Skeletal Warriors", group=2, summon={"persistent": True, "limit": 1})]
    plain, plain_how, _ = models.offering_casts(skills, [])
    stats = {models.BUNKER_STAT: (0.5, 1.5, "probe")}  # (0.5 casts/s x 1.5 s: the wait / 1.75)
    cut, cut_how, _ = models.offering_casts(skills, [], stats)
    assert plain > 0 and abs(cut / plain - 1.75) < 1e-6, (plain, cut, plain_how, cut_how)
    assert models.offering_casts(skills, [], {models.BUNKER_STAT: None})[0] == plain


def test_revive_seconds_reads_the_cut_only_with_casts():
    skel = [Skill("Raise Skeletal Warriors", group=2, summon={"persistent": True, "limit": 2})]
    base = models.revive_seconds(skel)[0]
    assert models.revive_seconds(skel, {models.BUNKER_STAT: (0.0, 1.5, "")})[0] == base
    assert abs(models.revive_seconds(skel, {models.BUNKER_STAT: (1.0, 1.5, "")})[0] - base / 2.5) < 1e-9
