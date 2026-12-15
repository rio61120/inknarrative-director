#!/usr/bin/env node
// Deterministic per-scene capture/encoding via builtin Chrome/CDP or installed HyperFrames.
// Each scene becomes a cached segment (keyed by the hash of everything it depends on), so a repair re-renders only
// the scenes that changed. Segments are joined with ffmpeg xfade transitions and muxed with work/audio/master.wav.
//   node render.mjs --pkg <dir> --work <dir> [--renderer auto|hyperframes|builtin] [--draft] [--force s2,s3] [--workers 4]
//   node render.mjs --pkg <dir> --work <dir> --stills [t1,t2,...]   -> work/qa/stills.jpg (one frame per scene by default)
//   node render.mjs --pkg <dir> --work <dir> --serve                -> live preview URL
import http from 'node:http';
import { videoRateArgs } from './encoding.mjs';
import { spawn, spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { readFileSync, existsSync, mkdirSync, rmSync, writeFileSync, statSync, createReadStream, readdirSync, renameSync } from 'node:fs';
import { resolve, join, extname, dirname, normalize } from 'node:path';
import { fileURLToPath } from 'node:url';
import { tmpdir } from 'node:os';

const SKILL = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const args = process.argv.slice(2);
const flag = (k) => args.includes('--' + k);
const opt = (k, d) => { const i = args.indexOf('--' + k); return i >= 0 && args[i + 1] && !args[i + 1].startsWith('--') ? args[i + 1] : d; };
const PKG = resolve(opt('pkg', '.')), WORK = resolve(opt('work', '.'));
const P = JSON.parse(readFileSync(join(PKG, 'production.json'), 'utf8'));
const TL = JSON.parse(readFileSync(join(WORK, 'timeline.json'), 'utf8'));
const DRAFT = flag('draft');
// Share discovery and project policy with intake, including standalone Node runs.
const projectRoot = existsSync(join(WORK, 'state.json')) ? JSON.parse(readFileSync(join(WORK, 'state.json'), 'utf8')).project_root : process.cwd();
const selection = spawnSync('python3', ['-c', 'import json,sys; sys.path.insert(0,sys.argv[1]); from engine.context import project_file,select_renderer,render_profile; config=project_file(sys.argv[2]) or project_file(sys.argv[4]) or project_file(sys.argv[5]); root=config.parent if config else sys.argv[2]; p=json.load(open(sys.argv[4]+"/production.json")); print(json.dumps({"renderer":select_renderer(root,sys.argv[3]),"render_profile":render_profile(root,p)}))',
  join(SKILL, 'scripts'), projectRoot || PKG, opt('renderer', 'auto'), PKG, WORK], { encoding: 'utf8', env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' } });
if (selection.error || selection.status !== 0) throw new Error(selection.error?.message || selection.stderr.trim());
const selected = JSON.parse(selection.stdout), rendererInfo = selected.renderer, renderProfile = selected.render_profile;
const final = renderProfile.final, effective = DRAFT ? renderProfile.preview : final;
const [W, H] = [final.width, final.height], scale = effective.scale ?? 1, fps = effective.fps;
const video = effective.video, audioEncoding = effective.audio;
if (TL.fps !== final.fps || TL.size[0] !== W || TL.size[1] !== H) throw new Error('Render profile changed; rebuild timeline before rendering');
if (!flag('serve') && !rendererInfo.supported) throw new Error(rendererInfo.error);
const contextPath = join(WORK, 'production-context.json');
const productionContext = existsSync(contextPath) ? JSON.parse(readFileSync(contextPath, 'utf8')) : {};
writeFileSync(contextPath, JSON.stringify({ ...productionContext, render_profile: renderProfile }, null, 2));
const clipPreparation = spawnSync('python3', ['-c', 'import json,sys; sys.path.insert(0,sys.argv[1]); from engine.clips import prepare; prepare(json.load(open(sys.argv[2]+"/production.json")),sys.argv[2],sys.argv[3],int(sys.argv[4]),json.loads(sys.argv[5]))',
  join(SKILL, 'scripts'), PKG, WORK, String(fps), JSON.stringify([Math.round(W * scale), Math.round(H * scale)])],
  { encoding: 'utf8', env: { ...process.env, PYTHONDONTWRITEBYTECODE: '1' } });
if (clipPreparation.error || clipPreparation.status !== 0) throw new Error(clipPreparation.error?.message || clipPreparation.stderr.trim());
const HYPERFRAMES = rendererInfo.selected === 'hyperframes', HF = rendererInfo.hyperframes;
const rendererReport = { renderer: rendererInfo.selected, hyperframes_version: HF?.version ?? null, render_profile: { ...renderProfile, effective: { ...effective, scale } } };

const XFADE = { fade: 'fade', dissolve: 'dissolve', dip_black: 'fadeblack', dip_white: 'fadewhite', flash: 'fadewhite', whip_left: 'smoothleft', whip_right: 'smoothright',
  slide_left: 'slideleft', slide_right: 'slideright', slide_up: 'slideup', wipe_left: 'wipeleft', wipe_right: 'wiperight', iris_open: 'circleopen', iris_close: 'circleclose',
  zoom: 'zoomin', blur: 'hblur', glitch: 'pixelize', radial: 'radial' };

// ---------- static server ----------
const roots = { runtime: join(SKILL, 'runtime'), node_modules: join(SKILL, 'node_modules'), pkg: PKG, work: WORK };
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.json': 'application/json', '.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.svg': 'image/svg+xml',
  '.ttf': 'font/ttf', '.otf': 'font/otf', '.woff2': 'font/woff2', '.wav': 'audio/wav', '.mp3': 'audio/mpeg' };
const server = http.createServer((req, res) => {
  const [, top, ...rest] = decodeURIComponent(req.url.split('?')[0]).split('/');
  const root = roots[top], file = root && normalize(join(root, ...rest));
  if (!file || !file.startsWith(root) || !existsSync(file) || statSync(file).isDirectory()) { res.writeHead(404).end(); return; }
  res.writeHead(200, { 'content-type': MIME[extname(file).toLowerCase()] || 'application/octet-stream' });
  createReadStream(file).pipe(res);
});
await new Promise((r, reject) => { server.once('error', reject); server.listen(0, '127.0.0.1', r); });
const BASE = `http://127.0.0.1:${server.address().port}/runtime/player.html`;
if (flag('serve')) { console.log(`preview: ${BASE}\n(Ctrl+C to stop)`); await new Promise(() => {}); }

// ---------- scene cache keys ----------
const fileHash = new Map();
const hashFile = (p) => { const f = join(PKG, p); if (!fileHash.has(f)) fileHash.set(f, existsSync(f) ? createHash('sha1').update(readFileSync(f)).digest('hex') : 'missing'); return fileHash.get(f); };
const runtimeHash = createHash('sha1').update(readdirSync(roots.runtime, { recursive: true }).sort().filter((f) => statSync(join(roots.runtime, f)).isFile()).map((f) => readFileSync(join(roots.runtime, f), 'utf8')).join('\n')).digest('hex');
function sceneKey(sd, ts) {
  const files = new Set([...(sd.layers || []).map((l) => l.src), sd.depth_map].filter(Boolean));
  const chars = new Set((sd.actors || []).map((a) => a.character)), props = new Set((sd.props || []).map((a) => a.prop));
  for (const c of chars) { const d = P.characters?.[c] || {}; Object.values(d.poses || {}).forEach((f) => files.add(f)); (d.rig?.parts || []).forEach((p) => [p.src, p.talk, p.blink].filter(Boolean).forEach((f) => files.add(f))); }
  for (const p of props) if (P.props?.[p]?.src) files.add(P.props[p].src);
  for (const f of Object.values(P.style?.fonts || {})) if (!f.startsWith('google:')) files.add(f);
  const deps = { sd, ts, chars: [...chars].map((c) => P.characters?.[c]), props: [...props].map((p) => P.props?.[p]), style: P.style, output: P.output, files: [...files].sort().map((f) => [f, hashFile(f)]), runtimeHash, DRAFT, fps, scale, intermediate: { codec: 'libx264', preset: DRAFT ? 'ultrafast' : 'medium', crf: DRAFT ? 24 : 14, pix_fmt: 'yuv420p' }, ...rendererReport, encoder: 'x264-bt709-tv-v1' };
  return createHash('sha1').update(JSON.stringify(deps)).digest('hex').slice(0, 16);
}

// ---------- Chrome over CDP ----------
const chromeBin = process.env.CHROME_PATH || '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome';
const port = 9300 + Math.floor(Math.random() * 500), prof = join(tmpdir(), `cvp-chrome-${port}`);
const chrome = HYPERFRAMES ? null : spawn(chromeBin, ['--headless=new', `--remote-debugging-port=${port}`, `--user-data-dir=${prof}`, '--no-first-run', '--hide-scrollbars', '--mute-audio',
  '--ignore-gpu-blocklist', '--enable-unsafe-swiftshader', '--force-color-profile=srgb', 'about:blank'], { stdio: 'ignore' });
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
async function cdp(path, method = 'GET') { for (let i = 0; i < 80; i++) { try { return await (await fetch(`http://127.0.0.1:${port}${path}`, { method })).json(); } catch { await sleep(250); } } throw new Error('chrome did not start'); }
async function openScene(id) {
  const t = await cdp('/json/new?about:blank', 'PUT');
  const ws = new WebSocket(t.webSocketDebuggerUrl); await new Promise((r) => (ws.onopen = r));
  let n = 0; const wait = new Map(), errors = [];
  ws.onmessage = (e) => {
    const m = JSON.parse(e.data);
    if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
    if (m.method === 'Runtime.consoleAPICalled' && m.params.type === 'error') errors.push(m.params.args.map((a) => a.value ?? a.description).join(' '));
    if (m.id && wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id); }
  };
  const send = (method, params = {}) => new Promise((r) => { const i = ++n; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); });
  await send('Emulation.setDeviceMetricsOverride', { width: W, height: H, deviceScaleFactor: scale, mobile: false });
  await send('Runtime.enable'); await send('Page.enable');
  await send('Page.navigate', { url: `${BASE}?render&scene=${encodeURIComponent(id)}` });
  const ev = async (x) => {
    const r = await send('Runtime.evaluate', { expression: x, returnByValue: true, awaitPromise: true });
    if (r.result?.exceptionDetails) throw new Error(r.result.exceptionDetails.exception?.description || r.result.exceptionDetails.text);
    return r.result?.result?.value;
  };
  for (let i = 0; ; i++) {
    if (await ev('window.__ready===true')) break;
    if (errors.length || i > 300) throw new Error(`scene ${id}: player failed to load\n${errors.join('\n') || 'timeout'}`);
    await sleep(200);
  }
  return {
    ev,
    async shot(t, file, quality = 93) {
      await ev(`window.__seek(${t})`);
      const r = await send('Page.captureScreenshot', { format: 'jpeg', quality, optimizeForSpeed: true });
      writeFileSync(file, Buffer.from(r.result.data, 'base64'));
      if (errors.length) throw new Error(`scene ${id} at t=${t}: ${errors.join('\n')}`);
    },
    close: () => { send('Page.close'); ws.close(); },
  };
}
const ff = (a) => { const r = spawnSync('ffmpeg', ['-y', '-loglevel', 'error', ...a], { stdio: ['ignore', 'inherit', 'inherit'] }); if (r.status) throw new Error('ffmpeg failed: ' + a.join(' ').slice(0, 300)); };

async function hyperframesScene(ts, tmp, output, start = 0, end = ts.dur + ts.tail) {
  const browser = process.env.HYPERFRAMES_BROWSER_PATH || chromeBin;
  if (!existsSync(browser)) throw new Error('HyperFrames needs an installed Chrome; set HYPERFRAMES_BROWSER_PATH (no browser download attempted)');
  const origin = new URL(BASE).origin, duration = ts.dur + ts.tail;
  const src = `${BASE}?render&hyperframes&scene=${encodeURIComponent(ts.id)}`;
  // Keep the full-size player; scale its stage exactly as builtin draft screenshots do.
  const html = `<!doctype html><html><head><meta charset="utf-8">
<style>html,body{margin:0;overflow:hidden;background:#000}#root{width:${W * scale}px;height:${H * scale}px;overflow:hidden}iframe{border:0;width:${W}px;height:${H}px;transform:scale(${scale});transform-origin:top left}</style>
<script src="${origin}/node_modules/gsap/dist/gsap.min.js"></script></head><body>
<div id="root" data-composition-id="cvp" data-start="0" data-duration="${duration}" data-width="${W * scale}" data-height="${H * scale}" data-fps="${fps}">
<iframe id="cvp-scene" class="clip" data-start="0" data-duration="${duration}" data-track-index="0" data-track-kind="graphics" data-src="${src.replaceAll('&', '&amp;')}"></iframe></div>
<script>${readFileSync(join(roots.runtime, 'hyperframes', 'bridge.js'), 'utf8')}</script></body></html>`;
  writeFileSync(join(tmp, 'index.html'), html);
  const command = [join(HF.path, 'bin', 'hyperframes.mjs'), 'render', tmp, '--output', output, '--fps', String(fps), '--workers', '1',
    '--quality', DRAFT ? 'draft' : 'delivery', '--frames-cache-dir', 'off', '--no-best-effort'];
  if (start !== 0 || end !== duration) command.push('--start', String(start), '--end', String(end));
  // Await asynchronously so the existing asset server can answer the renderer's requests.
  await new Promise((resolve, reject) => {
    const child = spawn(process.execPath, command, { cwd: tmp, env: { ...process.env, HYPERFRAMES_BROWSER_PATH: browser,
      HYPERFRAMES_NO_TELEMETRY: '1', HYPERFRAMES_NO_UPDATE_CHECK: '1' }, stdio: ['ignore', 'pipe', 'pipe'] });
    let log = '';
    for (const stream of [child.stdout, child.stderr]) stream.on('data', (data) => { log = (log + data).slice(-12000); });
    child.once('error', reject);
    child.once('close', (code) => code === 0 && existsSync(output) && statSync(output).size > 0 ? resolve() : reject(new Error(`HyperFrames ${HF.version} failed for scene ${ts.id} (exit ${code})\n${log}`)));
  });
}

async function pool(items, n, fn) { let i = 0; await Promise.all(Array.from({ length: Math.min(n, items.length) }, async () => { while (i < items.length) { const it = items[i++]; await fn(it); } })); }

try {
  const qa = join(WORK, 'qa'), segDir = join(WORK, 'cache', 'segments'); mkdirSync(qa, { recursive: true }); mkdirSync(segDir, { recursive: true });
  const scenes = TL.scenes.map((ts) => ({ ts, sd: P.scenes.find((s) => s.id === ts.id) }));

  if (flag('stills')) {
    const times = (opt('stills', '') || '').split(',').filter(Boolean).map(Number);
    const picks = times.length ? times.map((T) => { const s = scenes.find((x) => T >= x.ts.start && T < x.ts.start + x.ts.dur) || scenes.at(-1); return { s, t: T - s.ts.start }; })
      : scenes.map((s) => ({ s, t: Math.min(s.ts.dur - 0.05, Math.max(0.6, s.ts.dur * 0.45)) }));
    const tmp = join(tmpdir(), `cvp-stills-${process.pid}`); mkdirSync(tmp, { recursive: true });
    await pool(picks.map((p, i) => ({ ...p, i })), +opt('workers', 4), async ({ s, t, i }) => {
      if (HYPERFRAMES) {
        const dir = join(tmp, String(i)); mkdirSync(dir, { recursive: true });
        const video = join(dir, 'still.mp4');
        const time = Math.max(0, Math.min(Math.floor(t * fps) / fps, s.ts.dur + s.ts.tail - 1 / fps));
        await hyperframesScene(s.ts, dir, video, time, time + 1 / fps);
        ff(['-i', video, '-frames:v', '1', join(tmp, `s${i}.jpg`)]);
      } else {
        const tab = await openScene(s.ts.id); await tab.shot(t, join(tmp, `s${i}.jpg`), 88); tab.close();
      }
    });
    const w = Math.round(Math.min(360, 2160 / picks.length)), cols = Math.min(picks.length, 6);
    const inputs = picks.flatMap((_, i) => ['-i', join(tmp, `s${i}.jpg`)]);
    const sc = picks.map((_, i) => `[${i}]scale=${w}:-2[v${i}]`).join(';');
    const layout = picks.map((_, i) => `${(i % cols) ? Array.from({ length: i % cols }, (_, j) => `w${j}`).join('+') : 0}_${Math.floor(i / cols) ? Array.from({ length: Math.floor(i / cols) }, (_, j) => `h${j * cols}`).join('+') : 0}`).join('|');
    ff([...inputs, '-filter_complex', picks.length > 1 ? `${sc};${picks.map((_, i) => `[v${i}]`).join('')}xstack=inputs=${picks.length}:layout=${layout}:fill=black` : `[0]scale=${w}:-2`, '-frames:v', '1', '-q:v', '3', join(qa, 'stills.jpg')]);
    rmSync(tmp, { recursive: true, force: true });
    console.log(JSON.stringify({ status: 'PASS', ...rendererReport, stills: join(qa, 'stills.jpg'), frames: picks.map((p) => ({ scene: p.s.ts.id, t: +p.t.toFixed(2) })) }));
  } else {
    const force = new Set((opt('force', '') || '').split(',').filter(Boolean));
    const report = [];
    const jobs = scenes.map((s) => ({ ...s, key: sceneKey(s.sd, s.ts) })).map((j) => ({ ...j, file: join(segDir, `${j.ts.id}-${j.key}${DRAFT ? '-draft' : ''}.mp4`) }));
    const todo = jobs.filter((j) => force.has(j.ts.id) || !existsSync(j.file));
    const t0 = Date.now();
    await pool(todo, +opt('workers', 4), async (j) => {
      const tmp = join(tmpdir(), `cvp-${process.pid}-${j.ts.id}`); mkdirSync(tmp, { recursive: true });
      const n = Math.round((j.ts.dur + j.ts.tail) * fps), s0 = Date.now();
      const part = j.file + '.part.mp4';
      if (HYPERFRAMES) await hyperframesScene(j.ts, tmp, part);
      else {
        const tab = await openScene(j.ts.id);
        for (let i = 0; i < n; i++) await tab.shot(i / fps, join(tmp, `f${String(i).padStart(5, '0')}.jpg`));
        tab.close();
        ff(['-framerate', String(fps), '-i', join(tmp, 'f%05d.jpg'), '-vf', 'scale=out_range=tv:out_color_matrix=bt709,format=yuv420p', '-c:v', 'libx264', '-preset', DRAFT ? 'ultrafast' : 'medium', '-crf', DRAFT ? '24' : '14', '-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-r', String(fps), part]);
      }
      renameSync(part, j.file); rmSync(tmp, { recursive: true, force: true });
      report.push({ scene: j.ts.id, frames: n, seconds: +((Date.now() - s0) / 1000).toFixed(1) });
    });
    // join: xfade where a transition is set, concat otherwise
    const ins = jobs.flatMap((j) => ['-i', j.file]);
    // normalize timebase/pts: HyperFrames segments (1/15360) and concat output (1/1000000) otherwise break xfade
    let graph = jobs.map((_, i) => `[${i}:v]fps=${fps},settb=AVTB,setpts=PTS-STARTPTS[n${i}];`).join(''), last = '[n0]';
    for (let i = 1; i < jobs.length; i++) {
      const prev = jobs[i - 1].ts, tr = jobs[i].ts.in, out = `[x${i}]`;
      if (tr && prev.tail > 0) graph += `${last}[n${i}]xfade=transition=${XFADE[tr.type] || 'fade'}:duration=${prev.tail}:offset=${jobs[i].ts.start.toFixed(4)}${out};`;
      else graph += `${last}[n${i}]concat=n=2:v=1:a=0${out};`;
      last = out;
    }
    const master = join(WORK, 'audio', 'master.wav'), outName = DRAFT ? 'draft.mp4' : 'final.mp4';
    const audio = existsSync(master) ? ['-i', master] : ['-f', 'lavfi', '-i', 'anullsrc=r=48000:cl=stereo'];
    const vmap = jobs.length > 1 ? ['-filter_complex', graph + `${last}format=${video.pix_fmt}[v]`, '-map', '[v]'] : ['-vf', `format=${video.pix_fmt}`, '-map', '0:v'];
    ff([...ins, ...audio, ...vmap, '-map', `${jobs.length}:a`, '-c:v', video.codec, '-preset', video.preset, ...videoRateArgs(video), '-pix_fmt', video.pix_fmt, '-color_range', 'tv', '-colorspace', 'bt709', '-color_primaries', 'bt709', '-color_trc', 'bt709', '-fps_mode', 'cfr', '-r', String(fps),
      '-c:a', audioEncoding.codec, '-b:a', String(audioEncoding.bitrate), '-ar', String(audioEncoding.sample_rate), '-t', String(TL.duration), '-movflags', '+faststart', join(WORK, outName + '.part.mp4')]);
    renameSync(join(WORK, outName + '.part.mp4'), join(WORK, outName));
    // drop superseded segments of the same quality tier (current ones stay as the repair cache)
    const keep = new Set(jobs.map((j) => j.file.split('/').pop()));
    for (const f of readdirSync(segDir)) if (f.endsWith('-draft.mp4') === DRAFT && !keep.has(f)) rmSync(join(segDir, f), { force: true });
    console.log(JSON.stringify({ status: 'PASS', ...rendererReport, output: join(WORK, outName), duration: TL.duration, rendered: report, reused: jobs.filter((j) => !todo.includes(j)).map((j) => j.ts.id), wall_seconds: +((Date.now() - t0) / 1000).toFixed(1) }));
  }
} finally {
  server.close();
  if (chrome) {
    const exited = chrome.exitCode !== null || chrome.signalCode !== null ? Promise.resolve() : new Promise((r) => chrome.once('exit', r));
    chrome.kill(); await exited;
  }
  rmSync(prof, { recursive: true, force: true, maxRetries: 5, retryDelay: 200 });
}
