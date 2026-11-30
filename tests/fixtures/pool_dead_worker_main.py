"""(tests/fixtures copy of QSOLVE1's scratch/qsolve1/poolfix/repro_hang.py, SEARCH49) QSOLVE1: POE2T6685's hang, reproduced. A pool worker that dies while it STARTS (here: its main module raises MemoryError when the spawned child
imports it, exactly where POE2T6685's child died) leaves EnginePool.__init__ waiting for ever in conn.recv().

    python repro_hang.py tracked     builder\\pob\\pool.py as it is: hangs (run it under a time limit: see run_repro.py)
    python repro_hang.py patched     scratch\\qsolve1\\poolfix\\pool_patched.py in its place: fails in seconds with a clear error

No PoB engine is ever booted: the child dies before it reaches the worker's code. Nothing is written anywhere."""
import importlib.util, os, sys

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))  # (tests/fixtures -> the repository)
if REPO not in sys.path:
    sys.path.insert(0, REPO)

if __name__ == "__mp_main__":   # (the spawned child importing this script as its main module: POE2T6685's child died right here, in gate4.py's imports)
    raise MemoryError("QSOLVE1 repro: the child dies while importing its main module")

if __name__ == "__main__":
    which = sys.argv[1]
    if which == "patched":
        import builder.pob   # (the package; then the patched file stands in for its pool module, in this parent process only)
        spec = importlib.util.spec_from_file_location("builder.pob.pool", os.path.join(os.path.dirname(os.path.abspath(__file__)), "pool_patched.py"))
        pool = importlib.util.module_from_spec(spec)
        sys.modules["builder.pob.pool"] = pool
        spec.loader.exec_module(pool)
    else:
        from builder.pob import pool
    print("repro: starting a pool of 1 worker (%s pool.py)" % which, flush=True)
    try:
        pool.EnginePool(workers=1)
    except pool.WorkerError as error:
        print("repro: the pool FAILED FAST: %s: %s" % (type(error).__name__, error), flush=True)
        sys.exit(3)
    print("repro: the pool started (not expected)", flush=True)
