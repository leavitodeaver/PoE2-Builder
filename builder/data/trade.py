"""The official PoE2 trade API (pathofexile.com/trade2), used politely and only on request.

Two things use it, both started by the user: a trade link for one shopping-list item (one search,
a few at most when a strict search finds nothing), and the rare price calibration job (a small,
fixed number of searches and fetches). Nothing here polls or runs on a timer.

Rate limits follow GGG's headers: every response carries X-Rate-Limit-Rules, the limits per rule
(X-Rate-Limit-Ip: "hits:period:penalty,...") and the current state (X-Rate-Limit-Ip-State). Each
request waits until it fits under every window at about HALF of the window's hits (SHARE; SEARCHC9,
28 Nov: two 429s came at ~32 requests in ~170 s that crossed none of the announced rules, so GGG
counts more than we see: the user's own trade-site tabs on the IP, arrival jitter, or a stricter
rule), requests are spaced at least a second apart, and a 429 or 403 stops EVERY policy and every
process until its Retry-After has passed. The state (hits, blocks, rules, the last answer's
rate-limit headers) is one file shared by every process on the PC (data/trade/limits.json; the
lanes' data folders are junctions to one), re-read and written under a lock file at each request.
THE USER's small-batch rule (28 Nov, R71-8) caps it: a background job's batch is at most BATCH_MAX
searches + fetches, at most one batch starts per rolling hour, every lookup counts toward HOUR_MAX
an hour, and after any 429 / 403 the session stops (TradeStopped: "prices stopped: GGG slowed us
down; try again later"); a block GGG imposed is never waited out. Since 30 Dec 2026 the site lets Cloudflare check for a
browser before it answers a plain program (a 403 with "Cf-Mitigated: challenge", on a day's very first request): no pace
helps against that, so once met it is never asked again (CHECK_MESSAGE, RateLimiter.check) and a Trade click gives the
search ready to open in the user's own browser (ready_url). The User-Agent names the tool; set POE2_BUILDER_CONTACT to add a contact.

(WIN1, 30 Dec 2026) TWO WAYS, TWO PACES. In the tool's own window the lookups are sent by the trade site's own page
(TradeClient.door, builder/window/door.py), where the user has passed the site's check; the plain way above stays closed. And
what the user asks for by a click (neither `even` nor a `share`) goes at PACE, up to SEARCHES_HOUR searches an hour; the
background jobs keep the limits above. All of it is one count: a click waits for what the jobs sent, the jobs for the clicks.
"""

from __future__ import annotations

import base64
import gzip
import hashlib
import json
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path

from builder.data import DATA_ROOT

HOST = "https://www.pathofexile.com"
API = f"{HOST}/api/trade2"
SEARCH = "trade-search-request-limit"
FETCH = "trade-fetch-request-limit"
DATA = "trade-data"
# Until the first response says otherwise (values seen 2026-10-24); penalties in seconds
DEFAULT_RULES = {
    SEARCH: [(5, 10, 60), (15, 60, 300), (30, 300, 1800), (600, 21600, 3600)],
    FETCH: [(12, 4, 10), (16, 12, 300), (50, 300, 300), (1000, 21600, 1800)],
    DATA: [(1, 5, 0)],
}
MARGIN = 1  # requests per window left for the user's own trade-site tabs
# (SEARCHC9; the manager 28 Nov, after two 429s on 28 Nov at ~32 requests in ~170 s that crossed none of the saved
# per-policy rules) the tool uses at most this share of each rule's hits, so GGG's own count (other tabs on the IP, a
# stricter or changed rule, arrival-time jitter) has room: about half of every announced rule
SHARE = 0.5
IP = "*"  # blocked_until key for a block on every policy: GGG's 429 penalty covers searches AND fetches (28 Nov 01:34)
BLOCK_403 = 3600.0  # a 403 without Retry-After: every caller stops this long (LOW; a 403 is a refusal, not a pace)
LOCK_WAIT = 10.0  # seconds a process waits for the shared state's lock file
LOCK_STALE = 30.0  # a lock file older than this was left by a process that died: taken over
# (SEARCHC9, 28 Nov 15:20) searches and fetches count TOGETHER against the search policy's rules: GGG's own headers at
# 15:20 put each policy at or under half its announced rule (search 15 of 30 per 300 s, fetch 14 of 50) when a fetch got
# 429 (Retry-After 600), and all three 28 Nov 429s came at 31-33 searches + fetches within ~300 s (MEDIUM: three cases;
# no header announces a combined budget). So a search or a fetch also waits for room under the search rules counted
# over both policies' hits.
COUPLED = ("trade-search-request-limit", "trade-fetch-request-limit")
# (SEARCHC9) THE USER's rule, 28 Nov ~15:57 (card "Small batches only", RESEARCH71 R71-8; LANE_RULES 'TRADE LOOKUPS:
# SMALL BATCHES ONLY'): every bulk job on 28 Nov was blocked at its 31st-34th search + fetch, even 21 s apart (a hidden
# limit of about 30 per 10+ minutes; GGG counts 4xx answers toward an invalid-request threshold; trade2 is unsupported),
# so: a background job's requests (even=True) form a BATCH of at most BATCH_MAX searches + fetches; at most one batch
# STARTS per rolling hour (BATCH_EVERY); every search or fetch, a click's too, counts toward at most HOUR_MAX per rolling
# hour; all of it in the shared, locked limits.json, so another process or lane can't start a second batch inside the
# hour. After ANY 429 / 403 the client stops for the rest of its session (TradeStopped, STOP_MESSAGE), no batch starts
# for BATCH_EVERY, and no caller ever waits out a penalty to retry into it.
BATCH_MAX = 25
BATCH_EVERY = 3600.0
HOUR_MAX = 25
# (PRICE1; THE USER 27 Dec 04:40: "the limit STAYS AT 25 an hour; a search takes 20, five stay for clicks") what the real
# items of a build search (builder/market) may bring the hour's count to; the rest is left for the page's buttons. A word
# from THE USER changes these two numbers here
SEARCH_MAX = 20
# (WIN1; the manager, 30 Dec 2026) what a click may bring the count of ALL lookups, searches and reads together, to: (at most,
# in so many seconds). The last one is ours: every bulk job of 28 Nov was refused at its 31st to 34th lookup within about
# eleven minutes, though it kept to 15 in five minutes, so a long row of clicks stays below that
PACE = ((3, 10), (9, 60), (15, 300), (28, 900))
SEARCHES_HOUR = 60  # searches in a rolling hour, the jobs' too
# with what the site counts of others on this connection (the user's own look at the trade site): 0.8 of its search rule, over
# both kinds of lookup, since the refusals of 28 Nov came at 31 to 33 of both in five minutes
TOGETHER = ((4, 10), (12, 60), (24, 300))
CLICK_SHARE = 0.6  # and of each single rule the site announces
STOP_LEAST = 600.0  # after a 429 or 403 nothing is sent for ten minutes at least, whatever shorter time the answer names
STOP_MESSAGE = "prices stopped: GGG slowed us down; try again later"
# (FIX1, U323) the refusal that no waiting ends: kept in limits.json ("check": when it was met) for every process. The job
# that moves the lookups into a browser window lifts it.
CHECK_MESSAGE = "the trade site now checks for a browser first (Cloudflare), so the tool can't look anything up there"
EVENTS = 20  # imposed pauses kept in limits.json
MIN_SPACING = 1.0  # seconds between any two requests of one policy
# A hit counts as aged out only this long after its window ends. The site times a request when it
# arrives, not when we send it: without a pad, network jitter at a window's edge let three quick
# searches land inside a 60 s window the limiter thought had moved on (a 10-minute lockout,
# 2026-10-24).
def age_out_pad(period: float) -> float:
    return max(1.0, 0.05 * period)
STATS_MAX_AGE = 7 * 24 * 3600
VENDORED_STATS = Path(__file__).resolve().parents[2] / "vendor" / "PathOfBuilding-PoE2" / "src" / "Data" / "TradeSiteStats.lua"


def user_agent() -> str:
    contact = os.environ.get("POE2_BUILDER_CONTACT")
    return "poe2-builder/0.1 (personal build optimizer; single-user local tool" + (f"; {contact})" if contact else ")")


class TradeError(RuntimeError):
    pass


class RateLimited(TradeError):
    """The trade site's limits need a wait longer than the caller allows."""

    def __init__(self, wait: float) -> None:
        super().__init__(f"the trade site's rate limit needs a {wait:.0f}s wait")
        self.wait = wait


class TradeStopped(RateLimited):
    """(SEARCHC9) No request is sent: GGG slowed us down (a 429 / 403, or its block still on), or THE USER's batch /
    hourly cap is used up. A RateLimited, so callers that handle one handle this; it never waits."""

    # (SEARCHC10) why: "ggg" (a 429 / 403 or GGG's block: never retried), "batch_full" (this batch's BATCH_MAX used),
    # "batch_wait" (another batch started inside the hour), "hour" (the hour's HOUR_MAX used), "check" (FIX1, U323: the
    # site wants a browser). "ggg" and "check" are stops for good (`final`); the others say when the next request may go
    # (wait / TradeClient.next_batch_at).
    def __init__(self, message: str, wait: float = 0.0, kind: str = "ggg") -> None:
        TradeError.__init__(self, message)
        self.wait = wait
        self.kind = kind
        self.final = kind in ("ggg", "check")


class Cancelled(TradeError):
    pass


class RateLimiter:
    def __init__(self, path: Path | None = None, clock: Callable[[], float] = time.time) -> None:
        self.path = path
        self.clock = clock
        self.rules: dict[str, list[tuple[int, int, int]]] = {k: list(v) for k, v in DEFAULT_RULES.items()}
        self.history: dict[str, list[float]] = {}
        self.blocked_until: dict[str, float] = {}
        # Each pause the site imposed, with the headers that came with it: the penalties seen so far
        # (600 s) match none the rule headers announce, so these are kept to find out why
        self.events: list[dict] = []
        # (SEARCHC9) the last rate-limit headers of a successful answer per policy (so the rules in force can be read)
        self.last_headers: dict[str, dict] = {}
        self.rules_at = 0.0
        self.batches: list[float] = []  # (SEARCHC9) when each batch started (and each 429 / 403: no batch after it)
        # (R10 REL6) GGG's own count per window, as its last answer gave it: policy -> {period: [when, hits]}. Kept apart
        # from `history` (OUR requests, each once): see update() and reported_hits()
        self.reported: dict[str, dict[str, list[float]]] = {}
        self.check = 0.0  # (FIX1, U323) when the site last wanted to see a browser, 0 if never: CHECK_MESSAGE
        self._lock_depth = 0
        self._lock_fd: int | None = None
        self.sync()

    # Shared state (SEARCHC9; the manager 28 Nov): every process on this PC that uses the trade site shares one file
    # (lanes' data folders are junctions to one data/trade/limits.json); each request re-reads it and writes its hit
    # back under a lock file, so no process thinks it has the whole budget, and a block one process met stops them all.

    def lock(self) -> None:
        """Take the shared state's lock file (re-entrant within this limiter)."""
        if not self.path:
            return
        self._lock_depth += 1
        if self._lock_depth > 1:
            return
        lock = self.path.with_suffix(".lock")
        lock.parent.mkdir(parents=True, exist_ok=True)
        start = time.monotonic()
        while True:
            try:
                self._lock_fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return
            except FileExistsError:
                try:
                    if time.time() - lock.stat().st_mtime > LOCK_STALE:
                        lock.unlink()
                        continue
                except OSError:
                    continue
                if time.monotonic() - start > LOCK_WAIT:
                    self._lock_depth -= 1
                    raise TradeError("the trade limiter's lock file is held by another process") from None
                time.sleep(0.05)

    def unlock(self) -> None:
        if not self.path or self._lock_depth == 0:
            return
        self._lock_depth -= 1
        if self._lock_depth:
            return
        if self._lock_fd is not None:
            os.close(self._lock_fd)
            self._lock_fd = None
        try:
            self.path.with_suffix(".lock").unlink()
        except OSError:
            pass

    def _merge(self, saved: dict) -> None:
        if float(saved.get("rules_at", 0.0)) >= self.rules_at:
            self.rules.update({k: [tuple(r) for r in v] for k, v in saved.get("rules", {}).items()})
            self.rules_at = float(saved.get("rules_at", 0.0))
        for k, v in saved.get("history", {}).items():
            self.history[k] = sorted(set(self.history.get(k, [])) | set(v))
        self.batches = sorted(set(self.batches) | set(saved.get("batches", [])))[-50:]
        self.check = max(self.check, float(saved.get("check") or 0.0))
        for k, v in saved.get("blocked_until", {}).items():
            self.blocked_until[k] = max(self.blocked_until.get(k, 0.0), float(v))
        for k, windows in (saved.get("reported") or {}).items():  # (REL6) the newest report per window wins
            mine = self.reported.setdefault(k, {})
            for period, (at, hits) in windows.items():
                if period not in mine or float(at) > mine[period][0]:
                    mine[period] = [float(at), int(hits)]
        seen = {(e.get("at"), e.get("policy")) for e in self.events}
        self.events = sorted(self.events + [e for e in saved.get("events", [])
                                            if (e.get("at"), e.get("policy")) not in seen],
                             key=lambda e: e.get("at") or 0)[-EVENTS:]
        for k, v in saved.get("last_headers", {}).items():
            if (v.get("at") or 0) > (self.last_headers.get(k, {}).get("at") or 0):
                self.last_headers[k] = v

    def sync(self) -> None:
        """Merge the shared file's state (other processes' hits, blocks, rules) into this limiter's."""
        if self.path and self.path.exists():
            try:
                self._merge(json.loads(self.path.read_text(encoding="utf-8")))
            except (ValueError, OSError):
                pass

    def _save(self) -> None:
        if self.path:
            self.lock()
            try:
                self.sync()
                self.path.parent.mkdir(parents=True, exist_ok=True)
                tmp = self.path.with_suffix(f".{os.getpid()}.tmp")
                tmp.write_text(json.dumps({"rules": self.rules, "rules_at": self.rules_at, "history": self.history,
                                           "blocked_until": self.blocked_until, "events": self.events[-EVENTS:],
                                           "last_headers": self.last_headers, "batches": self.batches, "check": self.check,
                                           "reported": self.reported}), encoding="utf-8")
                os.replace(tmp, self.path)
            finally:
                self.unlock()

    def note(self, policy: str, status: int, headers, seconds: float) -> None:
        """Keep a pause the site imposed and the rate-limit headers it came with."""
        found = {k: v for k, v in (headers or {}).items() if k.lower().startswith("x-rate-limit") or k.lower() == "retry-after"}
        self.events = (self.events + [{"at": self.clock(), "policy": policy, "status": status, "pause": seconds,
                                       "headers": found}])[-EVENTS:]

    def _recent(self, policy: str, now: float) -> list[float]:
        longest = max((period + age_out_pad(period) for _, period, _ in self.rules.get(policy, [])), default=60)
        if policy in COUPLED:
            longest = max(longest, BATCH_EVERY)  # (SEARCHC9: the hourly cap reads an hour back)
        hits = sorted(t for t in self.history.get(policy, []) if now - t < longest)
        self.history[policy] = hits
        return hits

    def delay(self, policy: str) -> float:
        """Seconds until a request under this policy fits every window."""
        now = self.clock()
        wait = max(0.0, max(self.blocked_until.get(policy, 0.0), self.blocked_until.get(IP, 0.0)) - now)
        hits = self._recent(policy, now)
        if hits:
            wait = max(wait, MIN_SPACING - (now - hits[-1]))
        for count, period, _ in self.rules.get(policy, DEFAULT_RULES[DATA]):
            allowed = allowed_hits(count)
            window = period + age_out_pad(period)
            recent = [t for t in hits if now - t < window]
            if len(recent) >= allowed:
                # The window has room again once the oldest of the last `allowed` hits ages out
                wait = max(wait, recent[len(recent) - allowed] + window - now)
            # (REL6) GGG's count for the window (another tab on the IP counts too), with our hits since: the same rule
            reported = self.reported_hits(policy, period, now)
            if len(reported) >= allowed:
                wait = max(wait, reported[len(reported) - allowed] + window - now)
        if policy in COUPLED:  # (SEARCHC9) both policies' hits under the search rules
            both = self._coupled(now)
            for count, period, _ in self.rules.get(SEARCH, []):
                allowed = allowed_hits(count)
                window = period + age_out_pad(period)
                recent = [t for t in both if now - t < window]
                if len(recent) >= allowed:
                    wait = max(wait, recent[len(recent) - allowed] + window - now)
                # (REL6) GGG's counts of both policies for this window, as the phantom hits used to carry them here
                reported = sorted(self.reported_hits(SEARCH, period, now) + self.reported_hits(FETCH, period, now))
                if len(reported) >= allowed:
                    wait = max(wait, reported[len(reported) - allowed] + window - now)
        return wait

    def click_delay(self, policy: str, more: int = 0) -> float:
        """(WIN1) Seconds until a lookup asked for by a click fits PACE, TOGETHER and CLICK_SHARE of the site's own rules, with
        `more` lookups right after it (a price check's reads: a search whose answer can't be read soon is no use)."""
        now = self.clock()
        wait = max(0.0, max(self.blocked_until.get(policy, 0.0), self.blocked_until.get(IP, 0.0)) - now)
        hits = self._recent(policy, now)
        if hits:
            wait = max(wait, MIN_SPACING - (now - hits[-1]))
        rules = [(max(1, min(int(count * CLICK_SHARE), count - MARGIN)), period) for count, period, _ in
                 self.rules.get(policy, DEFAULT_RULES[DATA])]
        for count, period in rules:
            wait = max(wait, _room_in(hits, count, period, now), _room_in(self.reported_hits(policy, period, now), count, period, now))
        if policy not in COUPLED:
            return wait
        both = self._coupled(now)
        for count, period in PACE:
            wait = max(wait, _room_in(both, count, period, now, 1 + more))
        for count, period in TOGETHER:
            wait = max(wait, _room_in(sorted(both + self.others(period, now)), count, period, now, 1 + more))
        return wait

    def others(self, period: int, now: float) -> list[float]:
        """(WIN1) Lookups of others on this connection within `period` seconds, as the site last counted them: its count less
        ours, stamped at its answer. Of a kind of lookup without a window of just this length, the next shorter one's."""
        found = []
        for policy in COUPLED:
            known = [p for p in (int(p) for p in self.reported.get(policy, {})) if p <= period]
            if not known:
                continue
            at, hits = self.reported[policy][str(max(known))]
            if now - at < period + age_out_pad(period):
                since = at - max(known) - age_out_pad(max(known))  # (at its window's edge a hit of ours is no stranger's)
                ours = sum(1 for t in self.history.get(policy, []) if since < t <= at)
                found += [at] * max(0, int(hits) - ours)
        return found

    def searches_free_at(self, now: float) -> float:
        """(WIN1) When a click may search again under SEARCHES_HOUR: now, or when the oldest search in the way is an hour old."""
        return now + _room_in(self._recent(SEARCH, now), SEARCHES_HOUR, BATCH_EVERY, now, pad=0.0)

    def reported_hits(self, policy: str, period: int, now: float) -> list[float]:
        """(R10 REL6) GGG's last count for this window as hits stamped at its report (the latest they can have come),
        plus our hits sent since (at its instant too: the stricter), sorted; [] once the report can have aged out
        (its time + the padded window) or without one."""
        report = self.reported.get(policy, {}).get(str(period))
        if not report or now - report[0] >= period + age_out_pad(period):
            return []
        at, hits = report
        return [at] * int(hits) + sorted(t for t in self.history.get(policy, []) if t >= at)

    def _hour_floor(self, policy: str, now: float) -> tuple[int, float]:
        """(REL6) The largest of GGG's current counts for this policy's windows of an hour or less (with our hits since),
        and when that count can have aged out."""
        best = (0, now)
        for _, period, _ in self.rules.get(policy, []):
            if period <= BATCH_EVERY:
                hits = self.reported_hits(policy, period, now)
                if len(hits) > best[0]:
                    best = (len(hits), hits[-1] + period + age_out_pad(period))
        return best

    def hour_used(self, now: float) -> int:
        """(SEARCHC9) Searches + fetches in the rolling hour, every process's (HOUR_MAX). (R10 REL6) Each of our
        requests once (history); per policy never below GGG's own current count of an hour or less (stricter)."""
        return sum(max(sum(1 for t in self.history.get(policy, []) if now - t < BATCH_EVERY),
                       self._hour_floor(policy, now)[0]) for policy in COUPLED)

    def hour_free_at(self, now: float, share: int = HOUR_MAX) -> float:
        hits = sorted(t for policy in COUPLED for t in self.history.get(policy, []) if now - t < BATCH_EVERY)
        free = hits[len(hits) - share] + BATCH_EVERY if len(hits) >= share else now
        if self.hour_used(now) >= share:  # (REL6) a reported count holds it too: until that count can have aged out
            free = max([free] + [self._hour_floor(policy, now)[1] for policy in COUPLED])
        return free

    def penalty(self, policy: str, now: float) -> float:
        """Seconds of a block GGG imposed (a 429 / 403, or an active -State) still to run, 0 if none."""
        return max(0.0, max(self.blocked_until.get(policy, 0.0), self.blocked_until.get(IP, 0.0)) - now)

    def _coupled(self, now: float) -> list[float]:
        return sorted(self._recent(SEARCH, now) + self._recent(FETCH, now))

    def even_delay(self, policy: str) -> float:
        """Seconds until a background job's next request is due when its requests are spread evenly
        at the pace of the slowest window up to five minutes (padded, one spare). A job's total time
        is set by that window anyway; spread out, it never sits at a short window's edge, where a
        search the site counts inside the window costs a 10-minute lockout (2026-10-24: 14 searches
        in 34 s, then two more as the first aged out)."""
        rules = [(count, period) for count, period, _ in self.rules.get(policy, []) if period <= 300]
        every = max(((period + age_out_pad(period)) / allowed_hits(count) for count, period in rules),
                    default=MIN_SPACING)
        now = self.clock()
        hits = self._recent(policy, now)
        due = max(0.0, every - (now - hits[-1])) if hits else 0.0
        if policy in COUPLED:  # (SEARCHC9) the pace of the search rules over both policies' requests
            both = self._coupled(now)
            rules = [(count, period) for count, period, _ in self.rules.get(SEARCH, []) if period <= 300]
            every = max(((period + age_out_pad(period)) / allowed_hits(count) for count, period in rules),
                        default=MIN_SPACING)
            if both:
                due = max(due, every - (now - both[-1]))
        return due

    def record(self, policy: str) -> None:
        self.history.setdefault(policy, []).append(self.clock())
        self._save()

    def update(self, policy: str, headers) -> None:
        """Adopt the limits a response announced, and any hits it counted that we didn't make
        (the user's own trade-site tabs share the same IP limits)."""
        if headers is None:
            return
        names = [n.strip() for n in (headers.get("X-Rate-Limit-Rules") or "").split(",") if n.strip()]
        if not names:
            return
        now = self.clock()
        self.last_headers[policy] = {"at": now, **{k: v for k, v in headers.items()
                                                   if k.lower().startswith("x-rate-limit") or k.lower() == "retry-after"}}
        rules: list[tuple[int, int, int]] = []
        counted: dict[str, int] = {}  # (WIN1: signed in, the site counts for the account too: the higher one)
        for name in names:
            limits = parse_buckets(headers.get(f"X-Rate-Limit-{name}"))
            rules += limits
            for hits, period, active in parse_buckets(headers.get(f"X-Rate-Limit-{name}-State")):
                if active > 0:
                    if now + active > self.blocked_until.get(policy, 0.0) + 1:
                        self.note(policy, 200, headers, active)
                    self.blocked_until[policy] = max(self.blocked_until.get(policy, 0.0), now + active)
                # (R10 REL6) GGG's count is kept AS ITS OWN for the window (reported_hits), never added to our history:
                # stamped `now` as extra hits, a 6-hour count above ours (16 Dec: 22 vs 13 searches) put a phantom hit
                # into every window and THE USER's hourly cap on each answer, counting each request about twice
                counted[str(period)] = max(counted.get(str(period), 0), hits)
        self.reported.setdefault(policy, {}).update({period: [now, hits] for period, hits in counted.items()})
        if rules:
            self.rules[policy] = rules
            self.rules_at = now
        self._save()

    def penalize(self, policy: str, seconds: float) -> None:
        """A pause the site imposed: every policy waits it (GGG's penalty is the IP's, 28 Nov 01:34), every process
        too (the shared file)."""
        until = self.clock() + seconds
        self.blocked_until[policy] = max(self.blocked_until.get(policy, 0.0), until)
        self.blocked_until[IP] = max(self.blocked_until.get(IP, 0.0), until)
        self._save()


def _room_in(hits: list[float], count: int, period: float, now: float, sends: int = 1, pad: float | None = None) -> float:
    """Seconds until `sends` more fit beside the hits (sorted) of a window that takes `count`."""
    window = period + (age_out_pad(period) if pad is None else pad)
    recent = [t for t in hits if now - t < window]
    over = len(recent) + min(sends, count) - count
    return max(recent[over - 1] + window - now, 0.01) if over > 0 else 0.0  # (never a rounding error of a wait: it would repeat)


def allowed_hits(count: int) -> int:
    """Hits of a `count`-hit rule the tool uses: SHARE of it, one spare at least, never below 1."""
    return max(min(int(count * SHARE), count - MARGIN), 1)


def parse_buckets(value: str | None) -> list[tuple[int, int, int]]:
    """'5:10:60,15:60:300' -> [(5, 10, 60), (15, 60, 300)]"""
    buckets = []
    for part in (value or "").split(","):
        numbers = part.strip().split(":")
        if len(numbers) == 3 and all(n.isdigit() for n in numbers):
            buckets.append(tuple(int(n) for n in numbers))
    return buckets


def site_url(league: str, query_id: str) -> str:
    """The trade-site page for a search."""
    return f"{HOST}/trade2/search/poe2/{urllib.parse.quote(league)}/{query_id}"


def ready_url(league: str, query: dict) -> str:
    """(FIX1, U323) The trade-site page for a search nobody has run yet: the search itself, packed into the address where a run
    one's id stands, as Path of Building's own "Search for" button does it (TradeQuery.lua 1396-1398, TradeHelpers.lua
    B64GzipEncode, dev bb52d6b: gzip, then Base64 with "-" and "_"). Asks the site nothing. MEDIUM: we haven't opened one."""
    packed = gzip.compress(json.dumps(query["query"], separators=(",", ":")).encode("utf-8"), mtime=0)
    return site_url(league, base64.urlsafe_b64encode(packed).decode("ascii"))


class TradeClient:
    def __init__(self, cache_dir: Path | None = None, limiter: RateLimiter | None = None,
                 opener: Callable | None = None, sleep: Callable[[float], None] = time.sleep) -> None:
        self.cache_dir = cache_dir or DATA_ROOT / "trade"
        self.limiter = limiter or RateLimiter(self.cache_dir / "limits.json")
        self.opener = opener or urllib.request.urlopen
        self.sleep = sleep
        self.lock = threading.Lock()  # one request in flight at a time, whoever asks
        self.requests_made = 0
        self.stopped: str | None = None  # (SEARCHC9) set by a 429 / 403: this session sends nothing more
        self.batch_used: int | None = None  # (SEARCHC9) requests of this client's batch, None before its first
        self.door = None  # (WIN1) the way through the window (window/door.py); None or not `there`: a plain program's request

    def _request(self, policy: str, url: str, body: dict | None = None, max_wait: float | None = None,
                 on_wait: Callable[[float], None] | None = None, cancel: Callable[[], bool] | None = None,
                 even: bool = False, share: int | None = None, more: int = 0, league: str = "") -> dict:
        """`even`: a background job's request, spread evenly (RateLimiter.even_delay). `share` (PRICE1): what the hour's
        count may reach with it (SEARCH_MAX for a build search's own requests). Neither: a click, at PACE, with `more`
        lookups to come right after it (WIN1)."""
        click = not even and share is None
        door = self.door if self.door is not None and self.door.there else None
        if door and policy in COUPLED:
            self._may(policy, even, share, door)  # (not even the page is opened while nothing may be sent)
            door.enter(league, show=click)
        # Wait without holding the lock, so a Trade click during a long calibration pause is told
        # how long to wait instead of hanging behind it
        while True:
            self.lock.acquire()
            self.limiter.lock()
            try:
                self.limiter.sync()  # (SEARCHC9) other processes' hits and blocks
                self._allowed(policy, even, share, door)  # (SEARCHC9) THE USER's caps; raises TradeStopped, never waits
                delay = self.limiter.click_delay(policy, more) if click else self.limiter.delay(policy)
                if even:
                    delay = max(delay, self.limiter.even_delay(policy))
                if delay <= 0:
                    self.limiter.record(policy)
                    if even and policy in COUPLED:
                        self.batch_used = (self.batch_used or 0) + 1
            except BaseException:
                self.lock.release()
                raise
            finally:
                self.limiter.unlock()
            if delay <= 0:
                break
            self.lock.release()
            if max_wait is not None and delay > max_wait:
                raise RateLimited(delay)
            if on_wait:
                on_wait(delay)
            if cancel and cancel():
                raise Cancelled("cancelled")
            self.sleep(min(delay, 1.0))
        try:
            self.requests_made += 1
            return self._send(policy, url, body, door, click)
        finally:
            self.lock.release()

    def _may(self, *asked) -> None:
        """_allowed, by the shared file as it is now."""
        self.limiter.lock()
        try:
            self.limiter.sync()
            self._allowed(*asked)
        finally:
            self.limiter.unlock()

    def _allowed(self, policy: str, even: bool, share: int | None = None, door=None) -> None:
        """(SEARCHC9; THE USER 28 Nov) Raise TradeStopped unless this request may go: no stop this session, no block GGG
        imposed still running (never waited out), the hour's HOUR_MAX searches + fetches not used, and for a batch
        request (even=True) its batch under BATCH_MAX, the batch itself the only one started in BATCH_EVERY. (WIN1) A click may
        go again once the block has run out, and has SEARCHES_HOUR instead of HOUR_MAX."""
        now = self.limiter.clock()
        left = self.limiter.penalty(policy, now)
        click = not even and share is None
        if self.limiter.check and door is None:
            raise TradeStopped(CHECK_MESSAGE, kind="check")
        if self.stopped and not (click and left <= 0):
            raise TradeStopped(self.stopped, left)
        if left > 0:
            raise TradeStopped(f"{STOP_MESSAGE} (GGG's block has {left:.0f} s to run)", left)
        if policy not in COUPLED:
            return
        if even and self.batch_used is not None and self.batch_used >= BATCH_MAX:
            raise TradeStopped(f"trade price batch full: {BATCH_MAX} requests (THE USER's small-batch rule); the rest "
                               f"waits for the next batch, an hour after this one started", kind="batch_full")
        if click:
            if policy == SEARCH and (wait := self.limiter.searches_free_at(now) - now) > 0:
                raise TradeStopped(f"this hour's {SEARCHES_HOUR} searches are used; try again in {wait / 60:.0f} min", wait, kind="hour")
            return
        share = min(share or HOUR_MAX, HOUR_MAX)
        if self.limiter.hour_used(now) >= share:
            wait = self.limiter.hour_free_at(now, share) - now
            raise TradeStopped(f"trade lookups paused: this hour's {share} requests"
                               f"{'' if share == HOUR_MAX else ' for searches'} are used (THE USER's small-batch "
                               f"rule); try again in {wait / 60:.0f} min", wait, kind="hour")
        if not even:
            return
        if self.batch_used is None:
            last = max(self.limiter.batches, default=None)
            if last is not None and now - last < BATCH_EVERY:
                wait = last + BATCH_EVERY - now
                raise TradeStopped(f"trade price batch refused: one batch an hour (THE USER's small-batch rule); the "
                                   f"next may start in {wait / 60:.0f} min", wait, kind="batch_wait")
            self.limiter.batches.append(now)
            self.limiter._save()
            self.batch_used = 0

    def next_batch_at(self) -> float:
        """(SEARCHC10) When a new batch may start: an hour after the newest batch began (any process's), and once the
        rolling hour has room under HOUR_MAX."""
        self.limiter.lock()
        try:
            self.limiter.sync()
            now = self.limiter.clock()
            last = max(self.limiter.batches, default=None)
            return max(now, last + BATCH_EVERY if last is not None else now, self.limiter.hour_free_at(now))
        finally:
            self.limiter.unlock()

    def room(self, share: int = HOUR_MAX) -> int:
        """(PRICE1) How many searches + fetches may still go out in this rolling hour before its count reaches `share`:
        0 after a refusal for speed or while a block runs. Asks nobody."""
        self.limiter.lock()
        try:
            self.limiter.sync()
            now = self.limiter.clock()
            if self.stopped or any(self.limiter.penalty(policy, now) > 0 for policy in COUPLED):
                return 0
            return max(0, min(share, HOUR_MAX) - self.limiter.hour_used(now))
        finally:
            self.limiter.unlock()

    def new_batch(self) -> None:
        """(SEARCHC10) This client's next background request starts a new batch (it is refused until next_batch_at)."""
        self.batch_used = None

    def _send(self, policy: str, url: str, body: dict | None, door=None, click: bool = True) -> dict:
        if door:
            status, answered, text = door.ask("GET" if body is None else "POST", url.removeprefix(HOST), body)
            if str(answered.get("Cf-Mitigated") or "").strip().lower() == "challenge":
                self.limiter.note(policy, status, answered, 0.0)
                self.limiter._save()
                door.check(show=click)  # (raises: the page's check, for the user to pass; nothing is asked again by itself)
            if status == 401:
                self.limiter.update(policy, answered)
                door.sign_in(show=click)  # (raises)
            if status != 200:
                return self._refused(policy, status, answered, text, "")
            self.limiter.update(policy, answered)
            try:
                return json.loads(text)
            except ValueError:
                raise TradeError("the trade site's answer can't be read") from None
        headers = {"User-Agent": user_agent(), "Accept": "application/json"}
        data = None
        if body is not None:
            headers["Content-Type"] = "application/json"
            data = json.dumps(body).encode("utf-8")
        request = urllib.request.Request(url, data=data, headers=headers)
        try:
            with self.opener(request, timeout=30) as response:
                self.limiter.update(policy, response.headers)
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as error:
            if str((error.headers or {}).get("Cf-Mitigated") or "").strip().lower() == "challenge":  # (FIX1, U323)
                self.limiter.note(policy, error.code, error.headers, 0.0)
                self.limiter.check = self.limiter.clock()
                self.limiter._save()
                raise TradeStopped(CHECK_MESSAGE, kind="check") from None
            return self._refused(policy, error.code, error.headers, lambda: error.read().decode("utf-8"), error.reason)
        except (urllib.error.URLError, TimeoutError) as error:
            raise TradeError(f"couldn't reach the trade site ({error})") from None

    def _refused(self, policy: str, code: int, headers, text, reason: str) -> dict:
        """Raise what an answer other than 200 means. `text`: its body, or what reads it."""
        self.limiter.update(policy, headers)
        if code in (429, 403):  # (SEARCHC9) a 403 stops every caller too (the manager 28 Nov)
            retry = float((headers or {}).get("Retry-After") or (60 if code == 429 else BLOCK_403))
            self.limiter.note(policy, code, headers, retry)
            self.limiter.penalize(policy, max(retry, STOP_LEAST))
            # (SEARCHC9) a full stop: the jobs send nothing more this session, no batch starts anywhere for BATCH_EVERY,
            # and a click only goes again once the block has run out (WIN1)
            self.stopped = STOP_MESSAGE
            self.limiter.batches.append(self.limiter.clock())
            self.limiter._save()
            raise TradeStopped(f"{STOP_MESSAGE} (GGG answered {code}, Retry-After {retry:.0f} s)", max(retry, STOP_LEAST)) from None
        try:
            message = json.loads(text() if callable(text) else text).get("error", {}).get("message")
        except (ValueError, AttributeError):
            message = None
        raise TradeError(f"trade site answered {code}: {message or reason or 'no reason given'}") from None

    def ready(self, more: int = 1) -> float:
        """(WIN1) Seconds until a click's search with `more` reads may start by the pace; asks nobody. TradeStopped when it may
        not for another reason (a refusal, the hour, the plain way's check)."""
        self._may(SEARCH, False, None, self.door if self.door is not None and self.door.there else None)
        return self.limiter.click_delay(SEARCH, more)

    def page_opened(self) -> None:
        """(WIN1) A search was opened in the window's trade view: the site's own page asks for it and reads its first items."""
        self.limiter.record(SEARCH)
        self.limiter.record(FETCH)

    # Cache ----------------------------------------------------------------------------------

    def _cached(self, kind: str, key: str, max_age: float) -> dict | None:
        path = self.cache_dir / kind / f"{key}.json"
        if not path.exists():
            return None
        cached = json.loads(path.read_text(encoding="utf-8"))
        return cached if time.time() - cached["fetched_at"] < max_age else None

    def _store(self, kind: str, key: str, payload: dict) -> dict:
        path = self.cache_dir / kind / f"{key}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"fetched_at": time.time(), **payload}
        path.write_text(json.dumps(payload), encoding="utf-8")
        return payload

    # API ------------------------------------------------------------------------------------

    def search(self, league: str, query: dict, max_age: float = 24 * 3600, **wait) -> dict:
        """{id, total, result (item ids, cheapest first when sorted by price), url, cached}."""
        key = hashlib.sha1(json.dumps([league, query], sort_keys=True).encode()).hexdigest()
        cached = self._cached("searches", key, max_age)
        if cached:
            return {**cached, "cached": True}
        answer = self._request(SEARCH, f"{API}/search/poe2/{urllib.parse.quote(league)}", body=query, league=league, **wait)
        if "id" not in answer:
            raise TradeError(f"unexpected search answer: {str(answer)[:200]}")
        stored = self._store("searches", key, {"league": league, "query": query, "id": answer["id"],
                                               "total": answer.get("total", 0), "result": answer.get("result", [])[:50],
                                               "url": site_url(league, answer["id"])})
        return {**stored, "cached": False}

    def fetch(self, ids: list[str], query_id: str, max_age: float = 6 * 3600, keep: bool = True, **wait) -> list[dict]:
        """Listings for up to ten item ids; ids of several searches may share one request under one search's id (checked live
        27 Dec 2026). `keep` False: the answer, which names the sellers, isn't written down (builder/market keeps its own)."""
        ids = list(ids)[:10]
        if not ids:
            return []
        key = hashlib.sha1(json.dumps([query_id, ids]).encode()).hexdigest()
        cached = self._cached("fetches", key, max_age)
        if cached:
            return cached["result"]
        answer = self._request(FETCH, f"{API}/fetch/{','.join(ids)}?query={query_id}", **wait)
        result = [r for r in answer.get("result") or [] if r]
        if keep:
            self._store("fetches", key, {"result": result})
        return result

    def stats(self, offline: bool = False) -> dict[str, dict]:
        """Trade stat ids -> {text, type}: live from the API (cached a week), else PoB's copy.
        `offline` never asks the API (an optimizer run uses whatever is cached)."""
        path = self.cache_dir / "stats.json"
        cached = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        if not offline and (not cached or time.time() - cached["fetched_at"] > STATS_MAX_AGE):
            try:
                answer = self._request(DATA, f"{API}/data/stats", max_wait=10)
                entries = {e["id"]: {"text": e["text"], "type": e.get("type")}
                           for group in answer.get("result", []) for e in group.get("entries", [])}
                if entries:
                    cached = self._store("", "stats", {"source": "api", "entries": entries})
            except TradeError:
                pass
        if cached:
            return cached["entries"]
        return vendored_stats()

    def unique_names(self, offline: bool = False) -> dict[str, str]:
        """Folded unique name -> the trade site's own spelling, live from /data/items (cached a
        week; {} when never fetched). PoB drops accents the site keeps (Mjolner, Mjölner), and the
        site refuses a name it doesn't know."""
        path = self.cache_dir / "items.json"
        cached = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
        if not offline and (not cached or time.time() - cached["fetched_at"] > STATS_MAX_AGE):
            try:
                answer = self._request(DATA, f"{API}/data/items", max_wait=10)
                names = sorted({e["name"] for group in answer.get("result", []) for e in group.get("entries", [])
                                if e.get("name") and (e.get("flags") or {}).get("unique")})
                if names:
                    cached = self._store("", "items", {"source": "api", "uniques": names})
            except TradeError:
                pass
        return {fold_name(name): name for name in (cached or {}).get("uniques", [])}

    def site_unique_name(self, name: str, offline: bool = False) -> str:
        """`name` as the trade site spells it; unchanged when the site's list doesn't hold it."""
        return self.unique_names(offline).get(fold_name(name), name)


def fold_name(name: str) -> str:
    """A unique name without accents or case, so PoB's and the site's spellings meet."""
    return "".join(c for c in unicodedata.normalize("NFKD", name) if not unicodedata.combining(c)).casefold()


def vendored_stats() -> dict[str, dict]:
    """The trade stat list PoB ships (Data/TradeSiteStats.lua, a dump of /api/trade2/data/stats)."""
    if not VENDORED_STATS.exists():
        return {}
    text = VENDORED_STATS.read_text(encoding="utf-8")
    pattern = re.compile(r'\["id"\] = "([^"]+)",\s*\["text"\] = "((?:[^"\\]|\\.)*)",\s*\["type"\] = "([^"]+)"')
    return {m.group(1): {"text": m.group(2).replace('\\"', '"').replace("\\n", "\n"), "type": m.group(3)}
            for m in pattern.finditer(text)}
