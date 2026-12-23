"""(MECHR66; SEARCHB48's find) mote_fight_average takes its steps as powers of one matrix and keeps its answers: the same
numbers as the loop over the fight it replaces, and a changed input is never answered from the cache."""
import math

import pytest

from builder.search import assumptions as a


def loop(gain, hits, most, seconds, start=0):
    """The function as it was (MECHC89), step by step."""
    if most <= 0:
        return 0.0
    if seconds <= 0:
        return a.mote_steady_state(gain, hits, most)
    rate = max(gain, 0.0) + max(hits, 0.0)
    if rate <= 0:
        return float(min(max(start, 0), most))
    steps = max(1, int(math.ceil(seconds / min(0.05, 0.25 / rate))))
    dt = seconds / steps
    p = [0.0] * (most + 1)
    p[min(max(start, 0), most)] = 1.0
    total = 0.0
    for _ in range(steps):
        mean = sum(n * x for n, x in enumerate(p))
        q = p[:]
        for n, x in enumerate(p):
            if n < most and gain > 0:
                q[n] -= x * gain * dt
                q[n + 1] += x * gain * dt
            if n > 0 and hits > 0:
                q[n] -= x * hits * dt
                q[n - 1] += x * hits * dt
        p = q
        total += (mean + sum(n * x for n, x in enumerate(p))) / 2 * dt
    return total / seconds


@pytest.mark.parametrize("most", [0, 1, 3, 10])
def test_the_same_average_as_the_loop(most):
    for gain in (-1.0, 0.0, 0.05, 1.0, 6.0):  # (none, slow, fast)
        for hits in (0.0, 0.03, 0.9, 40.0):  # (no hits; very fast hits)
            for seconds in (0.0, 0.01, 0.7, 12.0):
                for start in (-2, 0, 1, most, most + 5):  # (from below none to above the maximum)
                    want = loop(gain, hits, most, seconds, start)
                    assert a.mote_fight_average(gain, hits, most, seconds, start) == pytest.approx(want, abs=1e-9), (
                        gain, hits, most, seconds, start)


@pytest.mark.parametrize("case", [(0.2186, 0.03, 4, 1800.0, 0), (0.2186, 0.03, 4, 1800.0, 4), (0.05, 0.9, 15, 300.0, 15),
                                  (0.2, 40.0, 5, 30.0, 5)])
def test_a_long_fight_and_very_fast_hits(case):
    assert a.mote_fight_average(*case) == pytest.approx(loop(*case), abs=1e-9)


def test_a_changed_input_is_never_answered_from_the_cache():
    base = (0.2186, 0.2, 5, 20.0, 0)
    changed = [(0.2187, 0.2, 5, 20.0, 0), (0.2186, 0.2001, 5, 20.0, 0), (0.2186, 0.2, 6, 20.0, 0),
               (0.2186, 0.2, 5, 20.01, 0), (0.2186, 0.2, 5, 20.0, 1)]
    a.mote_fight_average.cache_clear()
    seen = [a.mote_fight_average(*x) for x in [base, *changed]]
    assert a.mote_fight_average.cache_info().hits == 0
    assert seen == [a.mote_fight_average.__wrapped__(*x) for x in [base, *changed]]
    assert len(set(seen)) == len(seen)  # (each input moves the answer)
    assert a.mote_fight_average(*base) == seen[0] and a.mote_fight_average.cache_info().hits == 1
