// (UI9) Runs the shared search matcher (builder/web/static/match.js) on a JSON table of cases; prints the results.
// node match_check.cjs <static dir> <cases.json> -> one JSON line: [{query, ranked: [names...], spans: [[s, e]...]}]
const path = require("path");
const fs = require("fs");
const Match = require(path.resolve(process.argv[2], "match.js"));
const cases = JSON.parse(fs.readFileSync(process.argv[3], "utf-8"));
const out = cases.map((c) => ({
  query: c.query,
  ranked: Match.rank(c.query, c.items, (it) => [it.name, it.stats || ""]).map((it) => it.name),
  scores: c.items.map((it) => Match.score(c.query, it.name, it.stats || "")),
  spans: c.highlight != null ? Match.spans(c.query, c.highlight) : null,
}));
process.stdout.write(JSON.stringify(out) + "\n");
