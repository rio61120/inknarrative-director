#!/usr/bin/env node
// Plays Rio's rig in the independent @rig-c/play player (Chrome, loopback only) and writes transparent PNG frames.
//   node tools/rig-animation/play-rio.mjs --animation idle --fps 30 --out <dir> [--rig <rig dir>]
// This is the frame source a rig -> HyperFrames scene adapter would call; it is not that adapter.
import {createServer} from 'node:http';
import {existsSync, mkdirSync, readFileSync} from 'node:fs';
import {createRequire} from 'node:module';
import {dirname, extname, join, resolve} from 'node:path';
import {fileURLToPath} from 'node:url';

const here = dirname(fileURLToPath(import.meta.url)), project = resolve(here, '../..');
const require = createRequire(join(project, 'engine/package.json')); // puppeteer-core lives with the renderer deps
const arg = (n, d) => { const i = process.argv.indexOf(n); return i > 0 ? process.argv[i + 1] : d; };
const animation = arg('--animation', 'idle'), fps = +arg('--fps', '30'), scale = +arg('--scale', '0.5');
const rigDir = resolve(arg('--rig', join(project, 'assets/animation-library/rio-v2.0/rig')));
if (!arg('--out')) throw new Error('--out <dir> required');
const out = resolve(arg('--out'));
mkdirSync(out, {recursive: true});
const page = `<!doctype html><body style="margin:0;background:transparent"><div id="stage" style="position:absolute;left:0;top:0;width:${1024 * scale}px;height:${1536 * scale}px;overflow:hidden"><div id="root" style="position:absolute;left:${512 * scale}px;top:${1536 * scale}px;transform:scale(${scale});transform-origin:0 0"></div></div><script type="module">import{loadModel,RigPlayer}from'/player.js';try{const a=await loadModel({modelUrl:'/build/skeleton.model.json'});const p=new RigPlayer(document.querySelector('#root'),a);p.play(${JSON.stringify(animation)});window.rig={a,p};window.ready=true;}catch(e){window.failure=e.stack;}</script>`;
const server = createServer((req, res) => {
  const p = new URL(req.url, 'http://local').pathname;
  if (p === '/') { res.setHeader('Content-Type', 'text/html'); res.end(page); return; }
  const lib = p === '/player.js' || /^\/_[a-zA-Z0-9_-]+\.js$/.test(p);
  const f = lib ? join(here, 'node_modules/@rig-c/play/dist', p === '/player.js' ? 'index.js' : p.slice(1)) : resolve(rigDir, '.' + decodeURIComponent(p));
  if (!lib && !f.startsWith(rigDir + '/')) { res.writeHead(403).end(); return; }
  if (!existsSync(f)) { res.writeHead(404).end(); return; }
  res.setHeader('Content-Type', ({'.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png'})[extname(f)] || 'application/octet-stream'); res.end(readFileSync(f));
});
await new Promise(ok => server.listen(0, '127.0.0.1', ok));
const puppeteer = require('puppeteer-core');
const browser = await puppeteer.launch({executablePath: process.env.CHROME_PATH || process.env.HYPERFRAMES_BROWSER_PATH || ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/usr/bin/google-chrome', '/usr/bin/chromium'].find(existsSync), headless: true, defaultViewport: {width: Math.round(1024 * scale), height: Math.round(1536 * scale)}});
try {
  const tab = await browser.newPage(), outside = [];
  tab.on('pageerror', e => console.error('Browser:', e.message));
  tab.on('request', r => { if (!/^(http:\/\/127\.0\.0\.1|blob:|data:)/.test(r.url())) outside.push(r.url()); });
  await tab.goto('http://127.0.0.1:' + server.address().port);
  await tab.waitForFunction(() => window.ready || window.failure, {timeout: 30000});
  const duration = await tab.evaluate(() => { if (window.failure) throw new Error(window.failure); const p = window.rig.p; return p.duration ?? null; });
  const length = +arg('--duration', duration ?? 2), frames = Math.round(length * fps);
  for (let i = 0; i < frames; i++) {
    await tab.evaluate(async t => { window.rig.p.seek(t); window.rig.p.draw(); await Promise.all(Array.from(document.querySelectorAll('#root img')).map(im => im.decode())); }, i / fps);
    await tab.screenshot({path: join(out, `f${String(i).padStart(4, '0')}.png`), omitBackground: true});
  }
  await tab.evaluate(() => { window.rig.p.dispose(); window.rig.a.dispose(); });
  console.log(JSON.stringify({animation, fps, frames, out, requests_outside_loopback: outside.length}));
} finally { await browser.close(); server.close(); }
