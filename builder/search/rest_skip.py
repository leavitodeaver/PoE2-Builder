"""(PERF186 row 2; the manager 18 Dec 06:23) The rest loop's proven repeats, skipped exactly.

Search's rest loop (inner._apply_to_rest / _rest_passes) applies the models again until the DPS stops moving, and stops
at the first apply that returns False. Measured on run1's part-time weighing (scratch/perf186 POE2T32769): each effect
that moves nothing costs 4 applies, and the 2nd and 4th are exact repeats of the 1st and 3rd (a fixed point of every
value the models keep), so the loop's last apply only confirms what the one before already showed.

When is the next apply PROVEN to be a repeat that returns False? Take an apply A that
  (1) returned False,
  (2) made no PoB write (engine.write_epoch unchanged: no call outside the read lists, no Lua run), and
  (3) left the models' state as it found it: every value reachable from the build (engine, context, report left out;
      the context's attribute sizes compared) and from the Assumptions object, compared strictly (types, values, order),
      except the KEY half of the keyed caches in KEYED (their value half must be equal too).
Then an apply B right after it, with nothing between (same write epoch, the state exactly as A left it), sees the same
PoB answers (no write, PoB deterministic), the same inputs outside the caches, and in each keyed cache an entry A
filled for the key B computes (hits return what A's recomputation gave under the same PoB state; a reader that reads
the cached value directly sees the same value, the value halves being equal). So B runs as A ran, returns False and
leaves the state as it is: the loop would stop there. rest_skip.repeat_is_noop says so and the loop stops without it.

What the argument takes as given (UNVERIFIED beyond the proof runs): PoB answers the same build the same way; the models
are deterministic in their inputs (their random draws are seeded per call: assumptions / conditions / models'
random.Random(<constant>)); module-level caches are pure (a hit returns what a recomputation would). Proof: the same two
ways as PERF186's read cache on 3 builds (every phase's fingerprint, and POE2_READ_CACHE=check), scratch/perf186.

A value the fingerprint can't read (an object of a type outside the known plain / immutable ones) makes the state
"unknown": never quiet, so nothing is skipped (the skip errs only towards running the apply).
POE2_SEARCH_REST_SKIP=0: off (every apply runs, as before).
"""
from __future__ import annotations

import enum
import hashlib
import os
import pathlib
import re
import types
from typing import Any

from builder.search.traced import Traced

ENABLED = os.environ.get("POE2_SEARCH_REST_SKIP", "1") != "0"
# This process's tally (kept off the build and the Assumptions object, which the fingerprint reads): applies found quiet,
# repeats skipped
COUNTS = {"quiet": 0, "skipped": 0}

# ("assumed": SEARCHB49, AUDIT110 A67-568: Objective.assumed is this very Assumptions, read whole as its own owner below; through the
# objective it brought the build back in with the caches KEYED sets apart, so no two passes were ever alike)
SKIP_ATTRS = frozenset({"engine", "ctx", "report", "lua", "assumed"})
# (owner, attribute) -> keyed caches stored as (key, value): only the value half is compared for "quiet".
# build._model_texts: (build.commits when read, the sourceLines texts) (state.Build._build_texts); the switch's setConfig
# raises commits, so the next apply refills it under a new key. assumptions.minion_cache: (a key of the groups, lines and
# config, the useRates rows) (Assumptions' minion rows); a switched config box re-keys it.
KEYED = frozenset({("build", "_model_texts"), ("assumptions", "minion_cache")})
# (MECHR66; TRAIN191A's find) functions on the build whose ANSWER an apply reads (ROLES14: the boxes' found uptimes and the
# conditions' share stats, for the cost cap's part-time regeneration). A function's own fingerprint is its name, so what
# it answers is compared too: a share moved after the last apply (fight_ramp.ramp_boxes, floored_counts.split) shows.
ANSWERS = ("box_shares", "box_stats")
_PLAIN = (type(None), bool, int, float, complex, str)
_IMMUTABLE = (bytes, range, re.Pattern, pathlib.PurePath, enum.Enum)


class Unknown(Exception):
    """A value of a type the fingerprint doesn't read."""


def _fp(x: Any, out: list, path: set) -> None:
    t = type(x)
    if t in _PLAIN or isinstance(x, enum.Enum):
        out.append(f"{t.__name__}:{x!r}")
        return
    if t is Traced:  # (MISSING11, U182: a reading that remembers whose it is reads as its number, not as how it was worked out)
        out.append(f"float:{x!r}")
        return
    if isinstance(x, _IMMUTABLE):
        out.append(f"{t.__name__}:{x!r}")
        return
    if isinstance(x, (types.FunctionType, types.BuiltinFunctionType, type)):
        out.append("fn:" + getattr(x, "__module__", "") + "." + getattr(x, "__qualname__", repr(x)))
        return
    if isinstance(x, types.MethodType):
        out.append(f"m:{x.__func__.__qualname__}@{id(x.__self__)}")
        return
    i = id(x)
    if i in path:  # (a cycle: its target is fingerprinted where it was first met)
        out.append("cycle:" + t.__name__)
        return
    path.add(i)
    try:
        if isinstance(x, (list, tuple)):
            out.append(t.__name__ + "[")
            for v in x:
                _fp(v, out, path)
                out.append(",")
            out.append("]")
        elif isinstance(x, (dict, types.MappingProxyType)):  # (a mappingproxy: a read-only view, read as its dict)
            out.append(t.__name__ + "{")
            for k, v in x.items():  # (insertion order: iteration order can matter to a reader)
                _fp(k, out, path)
                out.append("=")
                _fp(v, out, path)
                out.append(",")
            out.append("}")
        elif isinstance(x, (set, frozenset)):
            out.append(t.__name__ + "{")
            for v in x:  # (iteration order, as a reader sees it)
                _fp(v, out, path)
                out.append(",")
            out.append("}")
        elif hasattr(x, "__dict__") or hasattr(t, "__slots__"):
            out.append(t.__module__ + "." + t.__qualname__ + "(")
            names = list(vars(x)) if hasattr(x, "__dict__") else []
            for cls in t.__mro__:
                for s in getattr(cls, "__slots__", ()) or ():
                    if s not in names and s not in ("__dict__", "__weakref__") and hasattr(x, s):
                        names.append(s)
            for k in names:
                if k in SKIP_ATTRS:
                    continue
                out.append(k + "=")
                _fp(getattr(x, k), out, path)
                out.append(",")
            out.append(")")
        else:
            raise Unknown(t.__module__ + "." + t.__qualname__)
    finally:
        path.discard(i)


def _digest(x: Any) -> str:
    out: list = []
    _fp(x, out, set())
    return hashlib.sha256("".join(out).encode("utf-8", "surrogatepass")).hexdigest()


def state(assumptions: Any) -> dict[str, str] | None:
    """Every value an apply can read on the Python side, per top-level attribute: {"build.<attr>" / "assumptions.<attr>"
    / "ctx": digest}, a keyed cache as two entries (".key" / ".value"). None if some value can't be read (Unknown)."""
    build = assumptions.build
    parts: dict[str, str] = {}
    try:
        for owner, obj in (("build", build), ("assumptions", assumptions)):
            for k, v in vars(obj).items():
                if k in SKIP_ATTRS or (owner == "assumptions" and k == "build"):
                    continue
                if (owner, k) in KEYED and isinstance(v, tuple) and len(v) == 2:
                    parts[f"{owner}.{k}.key"] = _digest(v[0])
                    parts[f"{owner}.{k}.value"] = _digest(v[1])
                else:
                    parts[f"{owner}.{k}"] = _digest(v)
        for k in ANSWERS:
            if callable(answer := getattr(build, k, None)):
                parts[f"build.{k}()"] = _digest(answer())
    except Unknown:
        return None
    ctx = getattr(build, "ctx", None)
    if ctx is not None and hasattr(ctx, "__dict__"):  # (the context's sizes: a cache in it that grows shows)
        parts["ctx"] = repr([(k, type(v).__name__, len(v) if hasattr(v, "__len__") else None)
                             for k, v in vars(ctx).items()])
    return parts


def _epoch(assumptions: Any) -> int | None:
    """The engine's write epoch, None when there is none to read. (PERF187, A67-456: a stand-in assumptions object with
    no `build`, as tests/test_play_guide's and test_press_round's, reads None: no certificate, a plain apply, as before.)"""
    engine = getattr(getattr(assumptions, "build", None), "engine", None)
    get = getattr(engine, "write_epoch", None)
    return get() if callable(get) else None


def _quiet(before: dict[str, str], after: dict[str, str]) -> bool:
    if set(before) != set(after):
        return False
    return all(before[k] == after[k] for k in before if not k.endswith(".key"))


def apply(assumptions: Any) -> bool:
    """assumptions.apply(), and when it was quiet (the module's note: (1)-(3)), the certificate that the next apply with
    nothing between is a repeat (assumptions._rest_cert = (write epoch, the exact state)). Any other apply clears it."""
    if not ENABLED:
        return assumptions.apply()
    assumptions.__dict__.pop("_rest_cert", None)  # (never fingerprinted: popped before, set after)
    epoch0 = _epoch(assumptions)
    before = state(assumptions) if epoch0 is not None else None
    changed = assumptions.apply()
    if changed or before is None:
        return changed
    epoch1 = _epoch(assumptions)
    after = state(assumptions)
    if epoch1 == epoch0 and after is not None and _quiet(before, after):
        assumptions._rest_cert = (epoch1, after)
        COUNTS["quiet"] += 1
    return changed


def repeat_is_noop(assumptions: Any) -> bool:
    """True when the next apply is proven to be a repeat that returns False (the last apply was quiet and nothing has
    run since: the same write epoch, the state exactly as it left it). Counted in COUNTS."""
    if not ENABLED:
        return False
    cert = assumptions.__dict__.pop("_rest_cert", None)
    if cert is None:
        return False
    epoch, after = cert
    if _epoch(assumptions) != epoch:
        return False
    if state(assumptions) != after:
        return False
    COUNTS["skipped"] += 1
    assumptions._rest_cert = cert  # (still true: a second ask with nothing between gets the same answer)
    return True
