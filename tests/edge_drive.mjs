// (UI11) headless Edge driven with REAL input over the DevTools protocol (no window): a copy of UI2 / UI10's screenshot driver. Usage:
//   node shot.mjs <steps.json>   steps: {url, width, height, steps: [{eval}, {wait}, {shot: file}, {clip: selector}]}
import { spawn } from 'node:child_process';
import * as fs from 'node:fs';
import * as os from 'node:os';
import * as path from 'node:path';

const plan = JSON.parse(fs.readFileSync(process.argv[2], 'utf-8'));
const EDGE = 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe';
const port = 9333 + Math.floor(Math.random() * 500);
const profile = fs.mkdtempSync(path.join(os.tmpdir(), 'ui2-edge-'));
const edge = spawn(EDGE, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, '--no-first-run',
  '--disable-gpu', '--hide-scrollbars', `--window-size=${plan.width || 1400},${plan.height || 1000}`, 'about:blank'],
{ windowsHide: true, stdio: 'ignore' });
// (OLD1, U263) the browser and its profile (24 MB each; 598 lay in the Windows Temp folder) go with this process, however it ends
process.on('exit', () => {
  edge.kill();
  try { fs.rmSync(profile, { recursive: true, force: true, maxRetries: 10, retryDelay: 100 }); } catch { /* a helper process still holds a file */ }
});
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
let targets;
for (let i = 0; i < 60; i++) {
  try { targets = await (await fetch(`http://127.0.0.1:${port}/json/list`)).json(); if (targets.some((t) => t.type === 'page')) break; } catch { /* starting */ }
  await sleep(250);
}
const page = targets.find((t) => t.type === 'page');
const ws = new WebSocket(page.webSocketDebuggerUrl);
await new Promise((r) => ws.addEventListener('open', r));
let id = 0;
const waiting = new Map();
ws.addEventListener('message', (m) => { const msg = JSON.parse(m.data); if (waiting.has(msg.id)) { waiting.get(msg.id)(msg); waiting.delete(msg.id); } });
// (WIN1) a browser that stops answering would hold the test, and its Edge, forever: each question has a limit, and the step is named
const LIMIT = 45000;
const send = (method, params = {}) => new Promise((r, fail) => {
  const n = ++id;
  const late = setTimeout(() => fail(new Error(`no answer in ${LIMIT / 1000} s to ${method} ${JSON.stringify(params).slice(0, 300)}`)), LIMIT);
  waiting.set(n, (msg) => { clearTimeout(late); r(msg); });
  ws.send(JSON.stringify({ id: n, method, params }));
});
const out = [];
try {
  await send('Emulation.setDeviceMetricsOverride', { width: plan.width || 1400, height: plan.height || 1000, deviceScaleFactor: 1, mobile: false });
  await send('Page.enable');
  await send('Page.navigate', { url: plan.url });
  await sleep(plan.settle || 4000);
  for (const step of plan.steps) {
    if (step.wait) await sleep(step.wait);
    // (real input, as a person's mouse and keyboard: trusted events) click: a selector's centre; type: text; key: a key
    if (step.click) {
      const r = await send('Runtime.evaluate', { expression: `(() => { const e = [...document.querySelectorAll(${JSON.stringify(step.click)})].filter((e) => e.getClientRects().length && e.textContent.includes(${JSON.stringify(step.text || '')}))[0]; if (!e) return null; e.scrollIntoView({block:'center'}); const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; })()`, returnByValue: true });
      const at = r.result?.result?.value;
      if (!at) { out.push(`no ${step.click}`); continue; }
      await sleep(150);
      const again = await send('Runtime.evaluate', { expression: `(() => { const b = [...document.querySelectorAll(${JSON.stringify(step.click)})].filter((e) => e.getClientRects().length && e.textContent.includes(${JSON.stringify(step.text || '')}))[0].getBoundingClientRect(); return [b.left + Math.min(b.width / 2, 60), b.top + b.height / 2]; })()`, returnByValue: true });
      const [x, y] = again.result.result.value;
      for (const type of ['mouseMoved', 'mousePressed', 'mouseReleased']) {
        await send('Input.dispatchMouseEvent', { type, x, y, button: 'left', clickCount: 1 });
      }
      out.push(`clicked ${step.click}${step.text ? ` [${step.text}]` : ''}`);
    }
    if (step.type) { await send('Input.insertText', { text: step.type }); out.push(`typed ${step.type}`); }
    if (step.key) {
      const codes = { Tab: 9, Enter: 13, Escape: 27 };
      for (const type of ['rawKeyDown', 'keyUp']) {
        await send('Input.dispatchKeyEvent', { type, key: step.key, code: step.key, windowsVirtualKeyCode: codes[step.key] });
      }
      if (step.key === 'Enter') await send('Input.dispatchKeyEvent', { type: 'char', text: '\r' });
      out.push(`key ${step.key}`);
    }
    if (step.eval) {
      const r = await send('Runtime.evaluate', { expression: step.eval, awaitPromise: true, returnByValue: true });
      out.push(r.result?.result?.value ?? r.result?.exceptionDetails?.exception?.description ?? null);
    }
    if (step.shot) {
      let clip;
      if (step.clip) {
        const r = await send('Runtime.evaluate', { expression: `(() => { const b = document.querySelector(${JSON.stringify(step.clip)}).getBoundingClientRect(); return [b.left + scrollX, b.top + scrollY, b.width, b.height]; })()`, returnByValue: true });
        const [x, y, w, h] = r.result.result.value;
        clip = { x: Math.max(0, x - 8), y: Math.max(0, y - 8), width: w + 16, height: h + 16, scale: 1 };
      }
      const shot = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: !!clip, ...(clip ? { clip } : {}) });
      fs.writeFileSync(step.shot, Buffer.from(shot.result.data, 'base64'));
      out.push(`shot ${step.shot}`);
    }
  }
} catch (error) {
  out.push(error.message);  // (the tests refuse an answer that begins with "no ")
} finally {
  ws.close();
  edge.kill();
}
console.log(JSON.stringify(out, null, 1));
