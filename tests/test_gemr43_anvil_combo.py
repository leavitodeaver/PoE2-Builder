"""GEMR43 row 4 (GEMR42's open UNDERCOUNT): on a Tempest Bell main with Molten Forge, the Combo builder's Strikes
(Tempest Flurry) hit the anvil at build.combo_feed's rate. Real PoB POE2T36341: Tempest Flurry read 0 uses (no press
rate) while combo_feed gave 0.92 Strikes/s; POE2T36342 the size after the fix."""
from builder.search import r10_gemr1 as g


def test_molten_forge_for_reads_the_combo_feed_for_its_builder():
    src = open(g.__file__, encoding="utf-8").read()
    body = src[src.index("def molten_forge_for("):src.index("def attack_crits(")]
    assert 'getattr(build, "combo_feed", None)' in body
    # the builder's feed replaces its own press reading, and a barred builder is still left out first
    assert body.index("if name in barred_set") < body.index("feed[0] == name")


def test_the_builders_strikes_break_the_anvil():
    # (molten_forge_model's own inputs: 0.131 anvils/s, 7.6 s up, broken after 8 Hits, as POE2T36341 read them)
    nothing, _, _ = g.molten_forge_model(0.131, 7.6, 8.0, [], 39.9, True, 0.0, False)
    flurry, _, notes = g.molten_forge_model(0.131, 7.6, 8.0, [g.AnvilHitter("Tempest Flurry", 0.92, True)], 39.9, True, 0.0, False)
    assert nothing == 0.0 and flurry > 0
