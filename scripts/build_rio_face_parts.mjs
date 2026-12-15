#!/usr/bin/env node
// Builds Rio V2.0 eye and mouth overlay parts (registered to poses/neutral-draft.png).
// Local only: sharp + SVG, no image-generation or network calls. Run from anywhere:
//   node scripts/build_rio_face_parts.mjs [--out <dir>] [--preview <dir>]
// Every part is a full-canvas (1024x1536) transparent PNG so it shares the pose canvas/pivots.
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import path from 'node:path';
import fs from 'node:fs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const sharp = createRequire(path.join(root, 'engine', 'package.json'))('sharp');
const arg = (n, d) => { const i = process.argv.indexOf(n); return i > 0 ? path.resolve(process.argv[i + 1]) : d; };
const lib = path.join(root, 'assets/animation-library/rio-v2.0');
const base = path.join(lib, 'poses/neutral-draft.png');
const out = arg('--out', path.join(lib, 'parts/face'));
const preview = arg('--preview', null);
const W = 1024, H = 1536;

const SKIN = '#fbb476', INK = '#1a0f0f', MOUTH_IN = '#4a1a1c', TONGUE = '#e6806e';
// Rio looks right in three-quarter view: near eye (large) and far eye (narrow) blink together.
const EYES = {near: {cx: 525, cy: 252, rx: 36, ry: 43, rot: -6, padX: 2, padY: 8}, far: {cx: 611, cy: 252, rx: 15, ry: 38, rot: -3, padX: 1, padY: 3}};
const MOUTH = {cx: 590, cy: 332};

const svg = body => Buffer.from(`<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}">
<defs><filter id="soft" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="1.6"/></filter></defs>${body}</svg>`);
const patch = ({cx, cy, rx, ry, rot}, k = 1) => `<ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry * k}" transform="rotate(${rot} ${cx} ${cy})" fill="${SKIN}" filter="url(#soft)"/>`;

function eyes(lid) { // lid: 1 closed, 0.5 half
  const parts = [];
  for (const [name, e] of Object.entries(EYES)) {
    const {cx, cy, rx, ry, rot, padX, padY} = e;
    const lidY = cy - ry + 2 * ry * (lid === 1 ? 0.52 : 0.40);
    const sag = lid === 1 ? ry * 0.16 : ry * 0.06;
    const x0 = cx - rx * 0.95, x1 = cx + rx * 0.95;
    if (lid === 1) parts.push(patch({cx, cy: cy - (padY - 3) / 2, rx: rx + padX, ry: ry + padY, rot}));
    else parts.push(`<clipPath id="c${name}"><ellipse cx="${cx}" cy="${cy}" rx="${rx + padX}" ry="${ry + padY}" transform="rotate(${rot} ${cx} ${cy})"/></clipPath>
      <rect x="${cx - rx - 4}" y="${cy - ry - 4}" width="${2 * rx + 8}" height="${lidY - (cy - ry - 4)}" fill="${SKIN}" clip-path="url(#c${name})" filter="url(#soft)"/>`);
    parts.push(`<path d="M${x0} ${lidY - 2} Q${cx} ${lidY + sag * 2} ${x1} ${lidY - 3}" fill="none" stroke="${INK}" stroke-width="${name === 'near' ? 5.2 : 3.6}" stroke-linecap="round" transform="rotate(${rot} ${cx} ${cy})"/>`);
    if (lid === 1) parts.push(`<path d="M${x1 - 3} ${lidY - 3} l5 -5" stroke="${INK}" stroke-width="2.6" stroke-linecap="round" transform="rotate(${rot} ${cx} ${cy})"/>`);
  }
  return svg(parts.join(''));
}

// mouth overlays hide the neutral closed line with a feathered skin patch, then draw the shape
const mouthPatch = `<ellipse cx="${MOUTH.cx}" cy="${MOUTH.cy}" rx="26" ry="9" fill="${SKIN}" filter="url(#soft)"/>`;
const mouth = d => svg(mouthPatch + d);
const {cx: mx, cy: my} = MOUTH;
const MOUTHS = {
  mouth_open_small: mouth(`<path d="M${mx - 13} ${my - 2} Q${mx} ${my - 5} ${mx + 13} ${my - 3} Q${mx + 11} ${my + 12} ${mx} ${my + 12} Q${mx - 10} ${my + 11} ${mx - 13} ${my - 2}Z" fill="${MOUTH_IN}" stroke="${INK}" stroke-width="3.4" stroke-linejoin="round"/><ellipse cx="${mx}" cy="${my + 8}" rx="6" ry="3" fill="${TONGUE}"/>`),
  mouth_open_wide: mouth(`<path d="M${mx - 17} ${my - 3} Q${mx} ${my - 8} ${mx + 17} ${my - 4} Q${mx + 15} ${my + 22} ${mx} ${my + 23} Q${mx - 14} ${my + 21} ${mx - 17} ${my - 3}Z" fill="${MOUTH_IN}" stroke="${INK}" stroke-width="3.8" stroke-linejoin="round"/><ellipse cx="${mx}" cy="${my + 15}" rx="9" ry="5.5" fill="${TONGUE}"/>`),
  mouth_round: mouth(`<ellipse cx="${mx}" cy="${my + 5}" rx="10" ry="14" transform="rotate(-8 ${mx} ${my + 5})" fill="${MOUTH_IN}" stroke="${INK}" stroke-width="3.6"/><ellipse cx="${mx}" cy="${my + 12}" rx="5.5" ry="4.5" fill="${TONGUE}"/>`),
  mouth_smile: mouth(`<path d="M${mx - 17} ${my - 4} Q${mx} ${my + 10} ${mx + 17} ${my - 6}" fill="none" stroke="${INK}" stroke-width="3.6" stroke-linecap="round"/>`),
};

const PARTS = {eyes_closed: eyes(1), eyes_half: eyes(0.5), ...MOUTHS};
fs.mkdirSync(out, {recursive: true});
if (preview) fs.mkdirSync(preview, {recursive: true});
const baseBuf = await sharp(base).toBuffer();
for (const [id, s] of Object.entries(PARTS)) {
  const png = await sharp(s).png().toBuffer();
  fs.writeFileSync(path.join(out, `${id}.png`), png);
  if (preview) await sharp(await sharp(baseBuf).composite([{input: png}]).png().toBuffer()).extract({left: 420, top: 130, width: 320, height: 300}).resize(640, 600).toFile(path.join(preview, `${id}.png`));
  console.log(id);
}
