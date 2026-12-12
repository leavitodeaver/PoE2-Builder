// Read-only FULL snapshot of the installed PoE2 client (DIFF1, 10 Dec 2026): every path in the bundle index, every
// table the dat-schema covers, and the game's text files, for tools/gamediff.py to compare two builds.
// Usage: node export_full.mjs <request.json>
//   request: {"game": "<install dir>", "schema": "<schema.min.json>", "out": "<dir>", "lib": "<pathofexile-dat dist>"?,
//             "phase": "list" | "tables" | "files",
//             "textExts": [".it", ...]  (phase files: which extensions to write out),
//             "languages": false        (phase tables: also Data/<Language>/ copies; default only English)}
// Opens game files with fs.readFile only; never writes to the game folder. Each bundle is read once per phase and
// dropped (the stock CachingBundleLoader keeps every bundle in memory).
//
// Output (under out/):
//   index/paths.tsv       every file in the bundle index: path<TAB>size<TAB>bundle (phase list), sorted by path
//   index/summary.json    counts and bytes per extension and per top folder
//   tables/<Name>.json    rows as export.mjs writes them (same column names, same values for the types it reads),
//                         PLUS the columns export.mjs skips: u8 / i8 / u16-and-wider ints as numbers, u64 / i64 as
//                         decimal strings, f64 as numbers, and "_tail" (hex of the row bytes past the schema's width)
//   files/<path>          text files (UTF-16 decoded, else raw bytes) for the extensions asked
//   export-report.json    per table: rows, rowLength, schemaWidth, columns, error / warning; per table WITHOUT a schema:
//                         rows, rowLength, sha256 of the file (a change is seen, not read); files written / failed
import * as fs from 'node:fs/promises';
import * as path from 'node:path';
import * as crypto from 'node:crypto';
import { fileURLToPath, pathToFileURL } from 'node:url';

const request = JSON.parse(await fs.readFile(process.argv[2], 'utf-8'));
const lib = request.lib ?? path.join(path.dirname(fileURLToPath(import.meta.url)), 'node_modules', 'pathofexile-dat', 'dist');
const load = (rel) => import(pathToFileURL(path.join(lib, rel)).href);
const { decompressSliceInBundle, decompressedBundleSize, readIndexBundle } = await load('bundles.js');
const { unpackPaths } = await load('bundles/index-paths.js');
const { murmur64a } = await load('utils/murmur2.js');
const { readDatFile } = await load('dat/dat-file.js');
const { readColumn } = await load('dat/reader.js');
const { getHeaderLength } = await load('dat/header.js');

const OUT = request.out;
const BUNDLES = path.join(request.game, 'Bundles2');
await fs.mkdir(OUT, { recursive: true });

// ---- the index: every path, with its bundle, offset and size ----
async function readIndex() {
  const indexBin = new Uint8Array(await fs.readFile(path.join(BUNDLES, '_.index.bin')));
  const indexBundle = new Uint8Array(decompressedBundleSize(indexBin));
  decompressSliceInBundle(indexBin, 0, indexBundle);
  const index = readIndexBundle(indexBundle);
  // bundle names
  const bundleNames = [];
  {
    const r = new DataView(index.bundlesInfo.buffer, index.bundlesInfo.byteOffset, index.bundlesInfo.byteLength);
    let o = 0;
    while (o < index.bundlesInfo.byteLength) {
      const n = r.getInt32(o, true);
      bundleNames.push(new TextDecoder('utf-8').decode(index.bundlesInfo.subarray(o + 4, o + 4 + n)));
      o += 4 + n + 4;
    }
  }
  // files: hash (u64 as hex) -> {bundle, offset, size}
  const files = new Map();
  {
    const fi = index.filesInfo;
    const r = new DataView(fi.buffer, fi.byteOffset, fi.byteLength);
    for (let o = 0; o + 20 <= fi.byteLength; o += 20) {
      const hash = Buffer.from(fi.subarray(o, o + 8)).toString('hex');
      files.set(hash, { bundle: r.getInt32(o + 8, true), offset: r.getInt32(o + 12, true), size: r.getInt32(o + 16, true) });
    }
  }
  const reps = new Uint8Array(decompressedBundleSize(index.pathRepsBundle));
  decompressSliceInBundle(index.pathRepsBundle, 0, reps);
  // every directory record's own files (direct part only, so no path is listed twice)
  const paths = new Set();
  {
    const di = index.dirsInfo;
    const r = new DataView(di.buffer, di.byteOffset, di.byteLength);
    for (let o = 0; o + 20 <= di.byteLength; o += 20) {
      const off = r.getInt32(o + 8, true), size = r.getInt32(o + 12, true);
      for (const p of unpackPaths(reps.subarray(off, off + size))) paths.add(p);
    }
  }
  const entries = [];
  let unmatched = 0;
  for (const p of paths) {
    const hash = Buffer.from(murmur64a(p.toLowerCase())).toString('hex');
    const f = files.get(hash);
    if (!f) { unmatched += 1; continue; }
    entries.push({ path: p, ...f });
  }
  entries.sort((a, b) => (a.path < b.path ? -1 : a.path > b.path ? 1 : 0));
  return { bundleNames, entries, unmatched, fileCount: files.size };
}

// read many files: grouped per bundle, each bundle read once
async function* readFiles(idx, entries) {
  const byBundle = new Map();
  for (const e of entries) {
    if (!byBundle.has(e.bundle)) byBundle.set(e.bundle, []);
    byBundle.get(e.bundle).push(e);
  }
  for (const [b, list] of byBundle) {
    const bin = new Uint8Array(await fs.readFile(path.join(BUNDLES, idx.bundleNames[b] + '.bundle.bin')));
    for (const e of list) {
      const contents = new Uint8Array(e.size);
      decompressSliceInBundle(bin, e.offset, contents);
      yield [e, contents];
    }
  }
}

const idx = await readIndex();
const report = { phase: request.phase, indexFiles: idx.fileCount, indexPaths: idx.entries.length, unmatchedPaths: idx.unmatched };

if (request.phase === 'list') {
  await fs.mkdir(path.join(OUT, 'index'), { recursive: true });
  const lines = idx.entries.map(e => `${e.path}\t${e.size}\t${idx.bundleNames[e.bundle]}`);
  await fs.writeFile(path.join(OUT, 'index', 'paths.tsv'), lines.join('\n') + '\n');
  const byExt = {}, byTop = {};
  for (const e of idx.entries) {
    const ext = path.extname(e.path).toLowerCase() || '(none)';
    const top = e.path.split('/').slice(0, 2).join('/');
    byExt[ext] ??= { files: 0, bytes: 0 }; byExt[ext].files += 1; byExt[ext].bytes += e.size;
    byTop[top] ??= { files: 0, bytes: 0 }; byTop[top].files += 1; byTop[top].bytes += e.size;
  }
  await fs.writeFile(path.join(OUT, 'index', 'summary.json'), JSON.stringify({ ...report, byExt, byTop }, null, 1));
  console.log(`listed ${idx.entries.length} paths (${idx.unmatched} unmatched) in ${idx.bundleNames.length} bundles`);
  process.exit(0);
}

// ---- tables ----
const SIZE = { bool: 1, u8: 1, i8: 1, u16: 2, i16: 2, u32: 4, i32: 4, f32: 4, enumrow: 4, u64: 8, i64: 8, f64: 8,
  string: 8, row: 8, foreignrow: 16 };
const LIB_INT = { u16: [true, 2], u32: [true, 4], i16: [false, 2], i32: [false, 4], enumrow: [false, 4], u8: [true, 1],
  i8: [false, 1] };
function scalarReader(t, dv) {
  switch (t) {
    case 'u64': return (o) => dv.getBigUint64(o, true).toString();
    case 'i64': return (o) => dv.getBigInt64(o, true).toString();
    case 'f64': return (o) => dv.getFloat64(o, true);
    default: return null;
  }
}
function exportTable(name, bytes, schema) {
  const dat = readDatFile('.datc64', bytes);
  const found = schema.tables.filter(t => t.name === name);
  const table = found.find(t => t.validFor & 2) ?? found.at(0);
  const entry = { rows: dat.rowCount, rowLength: dat.rowLength };
  if (!table) {
    entry.error = 'no schema';
    entry.sha256 = crypto.createHash('sha256').update(bytes).digest('hex');
    return { entry, rows: null };
  }
  const cols = [];
  let offset = 0;
  table.columns.forEach((column, i) => {
    const name = column.name || `_unnamed${i}`;
    const t = column.type;
    const n = column.interval ? 2 : 1;
    if (column.array) { cols.push({ name, offset, t, array: true, column }); offset += 16; return; }
    cols.push({ name, offset, t, column });
    offset += (SIZE[t] ?? NaN) * n;
  });
  entry.schemaWidth = offset;
  entry.columns = cols.map(c => c.name);
  if (Number.isNaN(offset)) { entry.error = 'schema has a column type this exporter does not know'; return { entry, rows: null }; }
  if (offset > dat.rowLength && dat.rowCount > 0) {
    entry.error = `schema is wider (${offset}) than the file's rows (${dat.rowLength}): not exported`;
    entry.sha256 = crypto.createHash('sha256').update(bytes).digest('hex');
    return { entry, rows: null };
  }
  if (offset < dat.rowLength) entry.warning = `file rows have ${dat.rowLength - offset} bytes the schema doesn't name (kept as _tail hex)`;
  const data = [];
  const dv = dat.readerFixed;
  for (const c of cols) {
    const t = c.t;
    const libType = {
      array: c.array, interval: c.column.interval,
      integer: LIB_INT[t] ? { unsigned: LIB_INT[t][0], size: LIB_INT[t][1] } : (c.array && (t === 'u64' || t === 'i64')) ? { unsigned: t === 'u64', size: 8 } : undefined,
      decimal: t === 'f32' ? { size: 4 } : (t === 'f64' ? { size: 8 } : undefined),
      string: t === 'string' ? {} : undefined,
      boolean: t === 'bool' ? {} : undefined,
      key: (t === 'row' || t === 'foreignrow') ? { foreign: t === 'foreignrow' } : undefined,
    };
    if (c.array && !SIZE[t] && !LIB_INT[t]) {
      // an array whose element type the schema doesn't know ("array"): its element count only, as "len=N"
      const vals = [];
      for (let r = 0; r < dat.rowCount; r++) vals.push(`len=${dv.getUint32(r * dat.rowLength + c.offset, true)}`);
      data.push({ name: c.name, vals });
      (entry.countOnly ??= []).push(c.name);
      continue;
    }
    const special = !c.array && scalarReader(t, dv);
    if (special) {
      const vals = [];
      for (let r = 0; r < dat.rowCount; r++) {
        const o = r * dat.rowLength + c.offset;
        vals.push(c.column.interval ? [special(o), special(o + 8)] : special(o));
      }
      data.push({ name: c.name, vals });
      continue;
    }
    try {
      data.push({ name: c.name, vals: readColumn({ name: c.name, offset: c.offset, type: libType }, dat) });
    } catch (err) {
      (entry.columnErrors ??= {})[c.name] = String(err.message ?? err);
    }
  }
  if (offset < dat.rowLength) {
    const vals = [];
    for (let r = 0; r < dat.rowCount; r++) {
      const o = r * dat.rowLength;
      vals.push(Buffer.from(dat.dataFixed.subarray(o + offset, o + dat.rowLength)).toString('hex'));
    }
    data.push({ name: '_tail', vals });
  }
  const rows = Array.from({ length: dat.rowCount }, (_, i) =>
    Object.fromEntries([['_index', i], ...data.map(c => [c.name, c.vals[i]])]));
  entry.references = Object.fromEntries(cols.filter(c => c.column.references?.table).map(c => [c.name, c.column.references.table]));
  return { entry, rows };
}

if (request.phase === 'tables') {
  const schema = JSON.parse(await fs.readFile(request.schema, 'utf-8'));
  await fs.mkdir(path.join(OUT, 'tables'), { recursive: true });
  // English tables: Data/Balance/X.datc64 wins over Data/X.datc64 (as export.mjs reads them)
  const want = new Map();
  for (const e of idx.entries) {
    const m = /^data\/(balance\/)?([^/]+)\.datc64$/i.exec(e.path);
    if (!m) continue;
    const name = path.basename(e.path, path.extname(e.path));
    const cur = want.get(name.toLowerCase());
    if (!cur || (m[1] && !cur.balance)) want.set(name.toLowerCase(), { e, balance: !!m[1] });
  }
  // the schema's own spelling of each table name
  const spelled = new Map(schema.tables.map(t => [t.name.toLowerCase(), t.name]));
  report.tables = {};
  const entries = [...want.values()].map(v => v.e);
  let n = 0;
  for await (const [e, bytes] of readFiles(idx, entries)) {
    const lower = path.basename(e.path, path.extname(e.path)).toLowerCase();
    const name = spelled.get(lower) ?? path.basename(e.path, path.extname(e.path));
    try {
      const { entry, rows } = exportTable(name, bytes, schema);
      entry.path = e.path;
      if (rows) await fs.writeFile(path.join(OUT, 'tables', `${name}.json`), JSON.stringify(rows));
      report.tables[name] = entry;
    } catch (err) {
      report.tables[name] = { path: e.path, error: `read failed: ${err.message ?? err}`,
        sha256: crypto.createHash('sha256').update(bytes).digest('hex') };
    }
    if (++n % 100 === 0) console.log(`${n} / ${entries.length} tables`);
  }
  const bad = Object.values(report.tables).filter(t => t.error).length;
  console.log(`tables: ${n} found, ${n - bad} exported, ${bad} not`);
}

if (request.phase === 'files') {
  const exts = new Set((request.textExts ?? []).map(x => x.toLowerCase()));
  const dirs = request.dirs ?? [];
  // "paths": exact paths wanted besides (any case; e.g. the .ao files MonsterVarieties.AOFiles names elsewhere)
  const exact = new Set((request.paths ?? []).map(x => x.toLowerCase()));
  const entries = idx.entries.filter(e => exact.has(e.path.toLowerCase()) || (exts.has(path.extname(e.path).toLowerCase())
    && (!dirs.length || dirs.some(d => e.path.toLowerCase().startsWith(d.toLowerCase())))));
  report.request = { textExts: [...exts], dirs, paths: exact.size };
  report.files = { written: 0, bytes: 0, failed: {} };
  for await (const [e, bytes] of readFiles(idx, entries)) {
    try {
      const utf16 = bytes[0] === 0xff && bytes[1] === 0xfe;
      const text = utf16 ? new TextDecoder('utf-16le').decode(bytes.subarray(2)) : null;
      const target = path.join(OUT, 'files', e.path);
      await fs.mkdir(path.dirname(target), { recursive: true });
      await fs.writeFile(target, text ?? bytes);
      report.files.written += 1; report.files.bytes += bytes.byteLength;
    } catch (err) {
      report.files.failed[e.path] = String(err.message ?? err);
    }
    if (report.files.written % 5000 === 0) console.log(`${report.files.written} / ${entries.length} files`);
  }
  console.log(`files: ${report.files.written} written, ${Object.keys(report.files.failed).length} failed`);
}

// "report": the report's name (default the phase), so a second files run (the animation set) keeps the first's report
await fs.writeFile(path.join(OUT, `export-report-${request.report ?? request.phase}.json`), JSON.stringify(report, null, 1));
