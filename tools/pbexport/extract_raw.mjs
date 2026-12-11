// Raw extractor standing in for PoB's bun_extract_file.exe (PBEXPORT1).
// Usage: node extract_raw.mjs <game dir> <out dir> <list.json>
//   list.json: {"files": ["Data/Balance/Stats.datc64", ...], "regex": ["^Data/StatDescriptions/\w+.csd$", ...]}
// Opens the game's bundles read-only (pathofexile-dat's SteamBundleLoader, fs.readFile); writes raw bytes under <out>.
import * as fs from 'node:fs/promises';
import * as path from 'node:path';
import { pathToFileURL } from 'node:url';

// pathofexile-dat: PBEXPORT_DAT_LIB, else the main checkout's tools/datamine/node_modules (worktrees have none)
const lib = process.env.PBEXPORT_DAT_LIB || 'C:/PROJECTS/PoE2 Builder/tools/datamine/node_modules/pathofexile-dat/dist';
const load = (rel) => import(pathToFileURL(path.join(lib, rel)).href);
const { SteamBundleLoader, CachingBundleLoader } = await load('cli/bundle-loaders.js');
const { FileLoader, decompressSliceInBundle, decompressedBundleSize, readIndexBundle, getDirContent } = await load('bundles.js');

const [game, out, listPath] = process.argv.slice(2);
const req = JSON.parse(await fs.readFile(listPath, 'utf-8'));
const bundles = new CachingBundleLoader(new SteamBundleLoader(game));
const loader = await FileLoader.create(bundles);

const wanted = new Set(req.files ?? []);
if (req.regex?.length) {
  const indexBin = await bundles.fetchFile('_.index.bin');
  const indexBundle = new Uint8Array(decompressedBundleSize(indexBin));
  decompressSliceInBundle(indexBin, 0, indexBundle);
  const index = readIndexBundle(indexBundle);
  const reps = new Uint8Array(decompressedBundleSize(index.pathRepsBundle));
  decompressSliceInBundle(index.pathRepsBundle, 0, reps);
  const res = req.regex.map(r => new RegExp(r.replace(/\(\?:/g, '(?:'), 'i'));
  const roots = new Set(req.roots ?? ['data/statdescriptions', 'metadata/monsters', 'metadata/characters']);
  const walk = (d) => {
    const c = getDirContent(d, reps, index.dirsInfo);
    return [...c.files, ...c.dirs.flatMap(walk)];
  };
  for (const root of roots) {
    let all = [];
    try { all = walk(root); } catch (e) { console.log(`cannot list ${root}: ${e}`); }
    for (const f of all) if (res.some(r => r.test(f))) wanted.add(f);
  }
}
let ok = 0, missing = [];
for (const f of wanted) {
  if (req.skipExisting) { try { await fs.access(path.join(out, f)); ok++; continue; } catch {} }
  const bytes = await loader.tryGetFileContents(f);
  if (!bytes) { missing.push(f); continue; }
  const target = path.join(out, f);
  await fs.mkdir(path.dirname(target), { recursive: true });
  await fs.writeFile(target, bytes);
  ok++;
}
await fs.writeFile(path.join(out, 'extract-report.json'), JSON.stringify({ ok, missing }, null, 1));
console.log(`extracted ${ok}, missing ${missing.length}`);
