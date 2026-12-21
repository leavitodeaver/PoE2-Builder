"use strict";

// The page shell (UI1): the navigation rail, the pages (#/build, #/run, #/result/<file>, #/library, #/check,
// #/settings), the run strip that follows the user onto every page, and the Library's lists. Loaded after app.js and
// live.js; it wraps their functions the way live.js does (extend), so the form, run and result code stay as they are.

const PAGES = ["build", "run", "result", "library", "check", "settings"];
const PAGE_TITLES = { build: "New build", run: "Run", result: "Result", library: "Library", check: "Check a build", settings: "Settings" };
let shownResult = null; // the saved_as name of the result on the Result page
let lastRunStatus = null;

function parseRoute() {
  const parts = location.hash.replace(/^#\/?/, "").split("/");
  const page = PAGES.includes(parts[0]) ? parts[0] : "build";
  return { page, arg: parts.slice(1).map(decodeURIComponent).join("/") || null };
}

function go(page, arg = null) {
  const hash = `#/${page}${arg ? `/${encodeURIComponent(arg)}` : ""}`;
  if (location.hash !== hash) location.hash = hash; else route();
}

function route() {
  const { page, arg } = parseRoute();
  for (const section of document.querySelectorAll("[data-page]")) section.hidden = section.dataset.page !== page;
  for (const link of document.querySelectorAll(".rail [data-route]")) {
    if (link.dataset.route === page) link.setAttribute("aria-current", "page"); else link.removeAttribute("aria-current");
  }
  document.title = `${PAGE_TITLES[page]} · PoE2 Builder`;
  if (page === "library") refreshLibrary();
  const ask = document.getElementById("library-ask"); // (UI10; F36) a question left on the Library goes when you leave
  if (ask && page !== "library") ask.hidden = true;
  if (page === "result" && arg && arg !== shownResult) openResult(arg);
  if (page === "build") requestTree?.redraw?.(); // a canvas sized while hidden draws once shown
  if (page === "result") resultTree?.redraw?.();
}

window.addEventListener("hashchange", () => {
  route();
  // Keyboard and screen-reader users land on the new page, not on the link they used
  document.getElementById("page").focus({ preventScroll: true });
  window.scrollTo(0, 0);
});

// Results ---------------------------------------------------------------------------------------------

let openingResult = false; // openResult is drawing the result the address names

async function openResult(name) {
  shownResult = name;
  $("result-title").textContent = "Result"; // (UI8; UIBREAK1 F14: not the last result's title over this one's error)
  $("run-result").replaceChildren(el("p", { class: "hint" }, `Opening ${name}…`));
  try {
    const result = await api(`/api/results/${encodeURIComponent(name)}`);
    if (shownResult !== name) return;
    openingResult = true;
    try { renderResult(result); } finally { openingResult = false; }
  } catch (error) {
    if (shownResult === name) $("run-result").replaceChildren(el("p", { class: "error-text" }, `Couldn't open ${name}: ${error.message}`));
  }
}

extend("renderResult", (original, result) => {
  // At start-up app.js shows the newest result (or the run's): not over a result the address asks for
  const { page, arg } = parseRoute();
  if (!openingResult && page === "result" && arg && result.saved_as && result.saved_as !== arg) return;
  original(result);
  shownResult = result.saved_as || shownResult;
  const s = result.summary;
  const main = (result.groups || []).find((g) => g.main)?.gems?.[0]?.name;
  $("result-title").textContent = s ? [classLine(s), main].filter(Boolean).join(" · ") : "Result";
  const resultLink = document.querySelector('.rail [data-route="result"]');
  if (resultLink && shownResult) resultLink.href = `#/result/${encodeURIComponent(shownResult)}`;
});

// The run strip: the run's state on every page -------------------------------------------------------

function runStrip(run) {
  const strip = $("run-strip");
  const badge = $("rail-run-badge");
  if (run.status !== "running") {
    strip.hidden = true;
    badge.hidden = true;
    return;
  }
  const left = Math.max(0, run.seconds - (Date.now() / 1000 - run.started));
  const clock = `${Math.floor(left / 60)}:${String(Math.floor(left % 60)).padStart(2, "0")} left`;
  const best = run.synopsis && typeof run.synopsis.dps === "number" ? ` · best so far ${formatNumber(run.synopsis.dps)} DPS` : "";
  $("run-strip-text").textContent = `${run.stopping ? "Stopping" : "Searching"} "${run.name}" · ${run.stopping ? "finishing the best so far" : clock}${best}`; // (UI8; F25)
  strip.hidden = parseRoute().page === "run";
  badge.textContent = "●";
  badge.hidden = false;
}

// The run's steps (slice 7): read from its event log, the furthest step reached is the one going on ---------------

const STEPS = [
  ["start", "Start", /Starting \d+ PoB workers|workers ready|Starting .* searches from/],
  ["screen", "Choose skills", /screening|Shortlisted main skills/i],
  ["probe", "Try skeletons", /Probing|^skeletons$/],
  ["improve", "Improve the best", /Improving the best|Optimizing .* only/],
  ["finish", "Finalize", /Finalizing/],
];
const runSteps = { id: null, reached: -1, phase: "" };

function stepOf(event) {
  const text = event.kind === "status" || event.kind === "restart" ? event.message || "" : event.kind;
  return STEPS.findIndex(([, , pattern]) => pattern.test(text));
}

/** (UI12) A failed run's reason in one line: the error's last line (Python's 'Kind: message'), else its first. */
function runFailure(run) {
  const lines = String(run.error || "").split(/\r?\n/).map((l) => l.trim()).filter(Boolean);
  return lines.length ? `The run failed: ${lines[lines.length - 1]}` : "The run failed.";
}
globalThis.runFailure = runFailure;

function showSteps(run, events) {
  if (runSteps.id !== run.id || !events.length && run.next === 0) Object.assign(runSteps, { id: run.id, reached: -1, phase: "" });
  for (const event of events) {
    const step = stepOf(event);
    if (step > runSteps.reached) runSteps.reached = step;
    if (event.kind === "status" && event.message) runSteps.phase = event.message;
  }
  const finished = run.status !== "running";
  // (UI12; the live check 12 Dec: a run that failed in its first second showed every step ticked and no reason) only a
  // run that ended well ticks every step; a failed or stopped one ticks the steps it got through and marks the one it
  // ended in (failed: a cross); the reason shows on the Run page (runFailure), not only on the Result page
  const ended = run.status === "error" || run.status === "cancelled";
  $("run-steps").replaceChildren(...STEPS.map(([key, label], i) => {
    const at = Math.max(0, runSteps.reached);
    const state = run.status === "done" || i < runSteps.reached ? "done"
      : ended ? (i === at ? (run.status === "error" ? "failed" : "stopped") : "todo")
        : finished ? "done" : i === runSteps.reached ? "now" : "todo";
    return el("li", { class: `step step-${state}`, "aria-current": state === "now" ? "step" : false },
      el("span", { class: "step-dot", "aria-hidden": "true" }, state === "done" ? "✓" : state === "failed" ? "✗" : String(i + 1)), label);
  }));
  $("run-phase").textContent = finished
    ? { done: "Finished.", cancelled: "Stopped: the best build so far is kept.", error: runFailure(run) }[run.status] || ""
    : run.stopping ? "Stopping: finishing the best build found so far…" : runSteps.phase; // (UI8; F25: the server's state)
  const spent = Math.max(0, Date.now() / 1000 - run.started);
  const left = Math.max(0, run.seconds - spent);
  const clock = (t) => `${Math.floor(t / 60)}:${String(Math.floor(t % 60)).padStart(2, "0")}`;
  $("run-clock").textContent = finished ? `${clock(spent)} spent` : `${clock(spent)} spent · ${clock(left)} left of ${clock(run.seconds)}`;
}

extend("showRun", (original, run, events) => {
  original(run, events);
  showSteps(run, events);
  runStrip(run);
  // A search that ends while its Run page is open opens its result
  if (lastRunStatus === "running" && run.status !== "running") {
    if (run.result?.saved_as) {
      shownResult = run.result.saved_as;
      if (parseRoute().page === "run") go("result", run.result.saved_as);
    }
  }
  lastRunStatus = run.status;
});

// Opening a saved request takes you to the form
extend("openRequest", async (original, id) => {
  await original(id);
  go("build");
});

// Library -------------------------------------------------------------------------------------------

function when(seconds) {
  const date = new Date(seconds * 1000);
  return `${date.toLocaleDateString()} ${date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}`;
}

// (UI9; THE USER 10 Dec: "every search box"; UIBREAK2 F29: 80+ rows and no filter) the Library's Find box filters both
// lists through the shared matcher (match.js), the matched parts marked
function filterLibrary() {
  const box = $("library-filter");
  const rows = [...document.querySelectorAll("#saved-list > li:not(.empty), #results-list > li:not(.empty)")];
  const shown = Match.filterRows(box.value.trim(), rows);
  $("library-shown").textContent = box.value.trim() ? `${shown} of ${rows.length} shown` : "";
}
Match.adopt($("library-filter"));
$("library-filter").addEventListener("input", filterLibrary);

async function refreshLibrary() {
  refreshSaved();
  const list = $("results-list");
  let results = [];
  try {
    results = await api("/api/results?detail=1");
  } catch (error) {
    list.replaceChildren(el("li", { class: "empty" }, `Couldn't list results: ${error.message}`));
    return;
  }
  $("results-count").textContent = results.length ? `${results.length}` : "";
  list.replaceChildren();
  if (!results.length) list.append(el("li", { class: "empty" }, "No saved results yet: they appear when a search ends."));
  for (const entry of results) {
    const title = [entry.class, entry.main_skill].filter(Boolean).join(" · ") || entry.name.replace(/\.json$/, "");
    const sub = [entry.request_name, entry.label].filter(Boolean).join(" · ");
    list.append(el("li", { class: entry.name === shownResult ? "active" : "" },
      el("a", { class: "open result-entry", href: `#/result/${encodeURIComponent(entry.name)}` },
        globalThis.Art && (entry.base_class || entry.class) ? Art.portrait(entry.base_class || entry.class, entry.ascendancy, 40) : null,  // (UI2)
        entry.main_skill && globalThis.Art ? Art.icon("skill", entry.main_skill, 32) : null,
        el("span", { class: "open-name" }, el("strong", {}, title), sub ? el("span", { class: "hint result-sub" }, sub) : null),
        el("span", { class: "result-side" },
          typeof entry.dps === "number" ? el("span", { class: "result-dps" }, `${formatNumber(entry.dps)} DPS`) : null,
          entry.feasible === false ? el("span", { class: "badge bad" }, "short of the request") : null,
          el("span", { class: "hint" }, when(entry.saved_at))))));
  }
  filterLibrary();
}

// CPU workers on the rail ----------------------------------------------------------------------------

async function workersBadge() {
  try {
    const s = await api("/api/settings");
    const badge = $("rail-workers-badge");
    badge.textContent = `${s.workers}/${s.cpu_threads}`;
    badge.title = `The search uses ${s.workers} CPU workers (your PC has ${s.cpu_threads} threads). Change it here.`;
    badge.hidden = false;
  } catch { /* the Settings page says why */ }
}

$("workers").addEventListener("change", () => setTimeout(workersBadge, 300));

// The game's art (Settings) ----------------------------------------------------------------------------

async function artStatus() {
  let art;
  try {
    art = await api("/api/art");
  } catch (error) {
    $("art-status").textContent = `unavailable (${error.message})`;
    return;
  }
  const job = art.job || {};
  const running = job.state === "running";
  $("art-extract").hidden = running;
  if (running) {
    $("art-status").textContent = `extracting: ${job.message}${job.total ? ` (${job.done}/${job.total})` : ""}…`;
    setTimeout(artStatus, 1500);
  } else if (art.available) {
    const count = ["gems", "uniques", "bases"].reduce((n, g) => n + Object.keys(art[g] || {}).length, 0);
    $("art-status").textContent = `from game build ${art.build}, ${new Date(art.extracted_at * 1000).toLocaleDateString()}: `
      + `art for ${count.toLocaleString()} gems and items, ${Object.keys(art.fonts || {}).length} font files`;
    $("art-extract").textContent = "Extract again";
    if (job.state === "done" && !Art.index()?.available) location.reload(); // first extraction: show it
  } else {
    $("art-status").textContent = job.state === "error" ? `not extracted: ${job.message}` : "not extracted yet";
  }
}

$("art-extract").addEventListener("click", async () => {
  await api("/api/art/extract", { method: "POST" }).catch((error) => { $("art-status").textContent = error.message; });
  artStatus();
});

// The request form: its section index, and what Optimize will do (UI1 slice 2) ------------------------------------

for (const button of document.querySelectorAll(".form-index [data-target]")) {
  button.addEventListener("click", () => {
    const target = document.getElementById(button.dataset.target);
    target.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "start" });
    target.querySelector("input, select, textarea")?.focus({ preventScroll: true });
  });
}

function footerNote() {
  const minutes = Number($("effort_minutes").value) || 10;
  const cls = $("class_name").value || "any class";
  // (MAINRULE2: no Main skill box) the required skills' count, the Skills row's cards
  const required = document.querySelectorAll("#chips-require-skills .skill-pin-card").length;
  const skill = required ? `${required} required skill${required === 1 ? "" : "s"}` : "any skills";
  const budget = $("ssf").checked ? "solo self-found" : $("divines").value ? `${$("divines").value} divine budget` : "no budget";
  $("form-footer-note").textContent = `${cls} · ${skill} · ${budget} · searches for ${minutes} minute${minutes === 1 ? "" : "s"}`;
}

$("request-form").addEventListener("input", footerNote);
$("request-form").addEventListener("change", footerNote);
extend("writeForm", (original, request) => { original(request); footerNote(); });

// Start -----------------------------------------------------------------------------------------------

route();
workersBadge();
artStatus();
