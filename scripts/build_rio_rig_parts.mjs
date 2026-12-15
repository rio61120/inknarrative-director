#!/usr/bin/env node
// Cuts Rio V2.0 rig parts from the approved production art. Local only (sharp + pixel math).
//   node scripts/build_rio_rig_parts.mjs --out <dir> [--preview <dir>]
// Sources: poses/neutral-draft.png (full figure with arms) and parts/body.png (same figure, arms removed).
// Arms are the solid regions where the two differ; head/torso/legs are cut from body.png by line.
// Writes trimmed PNGs plus parts.json {id,file,left,top,width,height} in 1024x1536 pose space, and checks that
// stacking the parts at rest reproduces neutral-draft.png.
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import fs from 'node:fs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const sharp = createRequire(path.join(root, 'engine', 'package.json'))('sharp');
const arg = (n, d) => { const i = process.argv.indexOf(n); return i > 0 ? path.resolve(process.argv[i + 1]) : d; };
const lib = path.join(root, 'assets/animation-library/rio-v2.0');
const out = arg('--out', null), preview = arg('--preview', null);
if (!out) throw new Error('--out <dir> required');
const W = 1024, H = 1536, N = W * H;
const ALPHA_MIN = 16;  // the figure carries a faint glow halo below this alpha; it is not part of any rig part

const load = async f => (await sharp(f).ensureAlpha().raw().toBuffer());
const pose = await load(path.join(lib, 'poses/neutral-draft.png'));
const body = await load(path.join(lib, 'parts/body.png'));

// ---- geometry (pose pixel space) ----
const HEAD_CUT_Y = 396;                    // chin/hood line; a neck tab continues below it
const HEAD_OVERLAP = 16;                   // torso reaches this far up under the head so a head turn never opens a gap
const NECK_TAB = {x0: 470, x1: 560, y1: 428};
const WAIST = {pantsTop: 845, torsoBottom: 872};
const ARMS = {  // elbow/wrist from the grid reads; axis points shoulder -> hand; ov = overlap in px
  l: {side: -1, elbow: [300, 660], wrist: [196, 792], ov: 12},
  r: {side: +1, elbow: [720, 655], wrist: [812, 800], ov: 12},
};

// ---- morphology on a binary mask ----
function dilate(m, r) { return pass(m, r, 1); }
function erode(m, r) { return pass(m, r, 0); }
function pass(m, r, want) {
  const t = new Uint8Array(N), o = new Uint8Array(N);
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    let v = !want; for (let k = -r; k <= r && (want ? !v : v); k++) { const xx = x + k; const s = xx < 0 || xx >= W ? 0 : m[y * W + xx]; if (want ? s : !s) v = want ? 1 : 0; }
    t[y * W + x] = v;
  }
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    let v = !want; for (let k = -r; k <= r && (want ? !v : v); k++) { const yy = y + k; const s = yy < 0 || yy >= H ? 0 : t[yy * W + x]; if (want ? s : !s) v = want ? 1 : 0; }
    o[y * W + x] = v;
  }
  return o;
}

// keep only the biggest 4-connected blob left and right of the centre line (drops stray outline specks)
function largestPerSide(m) {
  const lab = new Int32Array(N), sizes = [0]; let n = 0; const stack = new Int32Array(N);
  for (let s0 = 0; s0 < N; s0++) {
    if (!m[s0] || lab[s0]) continue; n++; let sp = 0, size = 0; stack[sp++] = s0; lab[s0] = n;
    while (sp) { const i = stack[--sp]; size++; const x = i % W;
      for (const j of [x > 0 ? i - 1 : -1, x < W - 1 ? i + 1 : -1, i - W, i + W]) if (j >= 0 && j < N && m[j] && !lab[j]) { lab[j] = n; stack[sp++] = j; } }
    sizes.push(size);
  }
  const best = {l: 0, r: 0};
  for (let i = 0; i < N; i++) if (lab[i]) { const k = i % W < 512 ? 'l' : 'r'; if (!best[k] || sizes[lab[i]] > sizes[best[k]]) best[k] = lab[i]; }
  const o = new Uint8Array(N); for (let i = 0; i < N; i++) if (lab[i] && (lab[i] === best.l || lab[i] === best.r)) o[i] = 1; return o;
}

// arms = solid regions where the figure with arms differs from the figure without
let diff = new Uint8Array(N);
for (let i = 0; i < N; i++) {
  const o = i * 4, da = Math.abs(pose[o + 3] - body[o + 3]);
  const dc = Math.max(Math.abs(pose[o] - body[o]), Math.abs(pose[o + 1] - body[o + 1]), Math.abs(pose[o + 2] - body[o + 2]));
  diff[i] = (da > 24 || (pose[o + 3] > 10 && body[o + 3] > 10 && dc > 24)) ? 1 : 0;
}
let armMask = dilate(erode(diff, 4), 4);          // open: drop thin outline noise
armMask = erode(dilate(armMask, 7), 7);           // close: fill small holes
armMask = dilate(armMask, 2);                     // keep the outer ink line
for (let i = 0; i < N; i++) if (pose[i * 4 + 3] < ALPHA_MIN) armMask[i] = 0;
armMask = largestPerSide(armMask);

const along = (p, a, b) => { const dx = b[0] - a[0], dy = b[1] - a[1], l = Math.hypot(dx, dy); return ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l; };
const parts = [];
function add(id, src, test) {
  const buf = Buffer.alloc(N * 4); let x0 = W, y0 = H, x1 = -1, y1 = -1;
  for (let y = 0; y < H; y++) for (let x = 0; x < W; x++) {
    const i = y * W + x; if (!test(x, y, i) || src[i * 4 + 3] < ALPHA_MIN) continue;
    buf[i * 4] = src[i * 4]; buf[i * 4 + 1] = src[i * 4 + 1]; buf[i * 4 + 2] = src[i * 4 + 2]; buf[i * 4 + 3] = src[i * 4 + 3];
    if (x < x0) x0 = x; if (x > x1) x1 = x; if (y < y0) y0 = y; if (y > y1) y1 = y;
  }
  parts.push({id, buf, left: x0, top: y0, width: x1 - x0 + 1, height: y1 - y0 + 1});
}
const inHead = (x, y) => y < HEAD_CUT_Y || (x >= NECK_TAB.x0 && x <= NECK_TAB.x1 && y < NECK_TAB.y1);

add('pants', body, (x, y) => y >= WAIST.pantsTop);
add('torso', body, (x, y) => y >= HEAD_CUT_Y - HEAD_OVERLAP && y < WAIST.torsoBottom);
for (const [k, a] of Object.entries(ARMS)) {
  const side = x => (a.side < 0 ? x < 512 : x >= 512);
  const sh = [a.side < 0 ? 370 : 660, 500];
  add(`arm_${k}_upper`, pose, (x, y, i) => armMask[i] && side(x) && along([x, y], sh, a.elbow) * 0 + along([x, y], a.elbow, a.wrist) <= a.ov);
  add(`arm_${k}_fore`, pose, (x, y, i) => armMask[i] && side(x) && along([x, y], a.elbow, a.wrist) >= -a.ov && along([x, y], a.elbow, a.wrist) <= Math.hypot(a.wrist[0] - a.elbow[0], a.wrist[1] - a.elbow[1]) + a.ov);
  add(`arm_${k}_hand`, pose, (x, y, i) => armMask[i] && side(x) && along([x, y], a.elbow, a.wrist) >= Math.hypot(a.wrist[0] - a.elbow[0], a.wrist[1] - a.elbow[1]) - a.ov);
}
add('head', pose, (x, y) => inHead(x, y));

fs.mkdirSync(out, {recursive: true});
const manifest = [];
for (const p of parts) {
  const file = `${p.id}.png`;
  await sharp(p.buf, {raw: {width: W, height: H, channels: 4}}).extract({left: p.left, top: p.top, width: p.width, height: p.height}).png().toFile(path.join(out, file));
  manifest.push({id: p.id, file, left: p.left, top: p.top, width: p.width, height: p.height});
}
fs.writeFileSync(path.join(out, 'parts.json'), JSON.stringify({canvas: [W, H], source: 'poses/neutral-draft.png + parts/body.png', parts: manifest}, null, 1));

// rest-pose check: stack in draw order and compare with the source figure
const order = ['pants', 'torso', 'arm_l_upper', 'arm_l_fore', 'arm_l_hand', 'arm_r_upper', 'arm_r_fore', 'arm_r_hand', 'head'];
const stack = await sharp({create: {width: W, height: H, channels: 4, background: {r: 0, g: 0, b: 0, alpha: 0}}})
  .composite(order.map(id => { const m = manifest.find(q => q.id === id); return {input: path.join(out, m.file), left: m.left, top: m.top}; })).raw().toBuffer();
let bad = 0, total = 0;
for (let i = 0; i < N; i++) { const o = i * 4; if (pose[o + 3] < ALPHA_MIN && stack[o + 3] < ALPHA_MIN) continue; total++;
  const d = Math.max(Math.abs(pose[o] - stack[o]), Math.abs(pose[o + 1] - stack[o + 1]), Math.abs(pose[o + 2] - stack[o + 2]), Math.abs(pose[o + 3] - stack[o + 3])); if (d > 40) bad++; }
console.log(JSON.stringify({parts: manifest.map(m => `${m.id} ${m.width}x${m.height}@${m.left},${m.top}`), rest_pose_pixels: total, differing: bad, differing_pct: +(100 * bad / total).toFixed(3)}, null, 1));
if (preview) {
  fs.mkdirSync(preview, {recursive: true});
  await sharp(stack, {raw: {width: W, height: H, channels: 4}}).flatten({background: '#7a3a8a'}).resize(512, 768).png().toFile(path.join(preview, 'stack.png'));
  await sharp(armMask.map(v => v * 255), {raw: {width: W, height: H, channels: 1}}).resize(512, 768).png().toFile(path.join(preview, 'armmask.png'));
}
