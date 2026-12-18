"""TRAIN186 (AUDIT106 410j merge note): mech-r1's mechr1.stealth_trap_sequence re-implements gem-10 GEMR20's
r10_gemr1.chain_reaction_factor N / S (traps a sequence, share of throws in a sequence). Kept as two functions at the
train; this pins them equal so neither lane can change one alone."""
import itertools

from builder.search import mechr1, r10_gemr1


def test_stealth_trap_sequence_equals_chain_reaction_n_and_s():
    values = (0.0, 0.3, 1.0, 2.5, 7.0)
    for uses, entries, limit, stored in itertools.product(values, values, (0.0, 1.0, 3.0, 5.0), (0.0, 1.0, 2.0, 4.0)):
        _, n, share = r10_gemr1.chain_reaction_factor(uses, entries, limit, stored)
        assert mechr1.stealth_trap_sequence(uses, entries, limit, stored) == (n, share), (uses, entries, limit, stored)
