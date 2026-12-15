#!/usr/bin/env node
// Writes Rio V2.0's rigc rig + motion specs and part images (local, deterministic).
//   node scripts/build_rio_rig.mjs --out <dir>      then build with tools/rig-animation (see docs/rigging.md)
// Pose space is 1024x1536 y-down; rig space is y-up with the origin at the feet centre (x-512, 1536-y).
import {createRequire} from 'node:module';
import {fileURLToPath} from 'node:url';
import {spawnSync} from 'node:child_process';
import path from 'node:path';
import fs from 'node:fs';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const sharp = createRequire(path.join(root, 'engine', 'package.json'))('sharp');
const outArg = process.argv.indexOf('--out');
if (outArg < 0) throw new Error('--out <dir> required');
const out = path.resolve(process.argv[outArg + 1]);
const images = path.join(out, 'images');
fs.mkdirSync(images, {recursive: true});

const cut = spawnSync(process.execPath, [path.join(root, 'scripts/build_rio_rig_parts.mjs'), '--out', images], {encoding: 'utf8'});
if (cut.status) throw new Error(cut.stderr || cut.stdout);
const manifest = JSON.parse(fs.readFileSync(path.join(images, 'parts.json'), 'utf8')).parts;
fs.rmSync(path.join(images, 'parts.json'));

// face overlays (registered to the neutral head) trimmed to their drawing
const lib = path.join(root, 'assets/animation-library');
const library = JSON.parse(fs.readFileSync(path.join(lib, 'library.json'), 'utf8')).assets;
const face = {};
for (const [slot, key] of [['eyes_closed', 'eyes-closed'], ['eyes_half', 'eyes-half'], ['mouth_open_small', 'mouth-open-small'], ['mouth_open_wide', 'mouth-open-wide'], ['mouth_round', 'mouth-round'], ['mouth_smile', 'mouth-smile']]) {
  const a = library.find(x => x.id === `rio-v2-face-${key}`);
  const t = await sharp(path.join(lib, a.path)).trim({threshold: 1}).toBuffer({resolveWithObject: true});
  const info = t.info; // trimOffsetLeft/Top are negative
  fs.writeFileSync(path.join(images, `${slot}.png`), t.data);
  face[slot] = {left: -info.trimOffsetLeft, top: -info.trimOffsetTop, width: info.width, height: info.height};
}
const box = Object.fromEntries([...manifest.map(m => [m.id, m]), ...Object.entries(face).map(([id, m]) => [id, {id, ...m}])]);

// bones: [name, parent, pivot in pose px]
const BONES = [
  ['root', null, [512, 1536]], ['hip', 'root', [512, 880]], ['torso', 'hip', [512, 860]], ['head', 'torso', [515, 420]],
  ['arm_l_upper', 'torso', [370, 505]], ['arm_l_fore', 'arm_l_upper', [300, 660]], ['arm_l_hand', 'arm_l_fore', [196, 792]],
  ['arm_r_upper', 'torso', [655, 515]], ['arm_r_fore', 'arm_r_upper', [720, 655]], ['arm_r_hand', 'arm_r_fore', [812, 800]],
];
const pivot = Object.fromEntries(BONES.map(([n, , p]) => [n, p]));
const bones = BONES.map(([name, parent, p]) => {
  if (!parent) return {name};
  const q = pivot[parent]; return {name, parent, x: p[0] - q[0], y: -(p[1] - q[1])};
});
// slots in draw order, each attached to the bone that moves it
const SLOTS = [['pants', 'hip'], ['torso', 'torso'], ['arm_l_upper', 'arm_l_upper'], ['arm_l_fore', 'arm_l_fore'], ['arm_l_hand', 'arm_l_hand'],
  ['arm_r_upper', 'arm_r_upper'], ['arm_r_fore', 'arm_r_fore'], ['arm_r_hand', 'arm_r_hand'], ['head', 'head']];
const slots = SLOTS.map(([name, bone]) => ({name, bone, attachment: name}));
slots.push({name: 'eyes', bone: 'head', attachment: null}, {name: 'mouth', bone: 'head', attachment: null});
const place = (id, bone) => { const m = box[id], p = pivot[bone]; return {image: `${id}.png`, x: m.left + m.width / 2 - p[0], y: -(m.top + m.height / 2 - p[1])}; };
const skin = {};
for (const [name, bone] of SLOTS) skin[name] = {[name]: place(name, bone)};
skin.eyes = {eyes_closed: place('eyes_closed', 'head'), eyes_half: place('eyes_half', 'head')};
skin.mouth = Object.fromEntries(['mouth_open_small', 'mouth_open_wide', 'mouth_round', 'mouth_smile'].map(id => [id, place(id, 'head')]));

const rig = {spec: 'rigc-rig/1', name: 'rio-v2', images: 'images', skeleton: {x: -512, y: 0, width: 1024, height: 1536}, bones, slots, skins: {default: skin}};

// ---- motion ----
// Arms are never keyed: bending them from the flat art exposes cut edges, so they ride the torso at their original pose.
const E = 'smooth';
const rot = (bone, ...keys) => ({bone, property: 'rotate', keys: keys.map(([t, v], i) => ({t, v: [v], ...(i < keys.length - 1 ? {ease: E} : {})}))});
const mov = (bone, ...keys) => ({bone, property: 'translate', keys: keys.map(([t, x, y], i) => ({t, v: [x, y], ...(i < keys.length - 1 ? {ease: E} : {})}))});
const att = (slot, ...keys) => ({slot, property: 'attachment', keys: keys.map(([t, v]) => ({t, v}))});
const animations = {
  idle: {duration: 3, loop: true, tracks: [
    mov('torso', [0, 0, 0], [1.5, 0, 4], [3, 0, 0]),
    rot('torso', [0, 0], [1.5, 1], [3, 0]),
    rot('head', [0, 0], [0.9, -1.2], [2.1, 1.2], [3, 0]),
    att('eyes', [0, null], [1.9, 'eyes_closed'], [2.04, null]),
  ]},
  talk: {duration: 2, loop: true, tracks: [
    mov('torso', [0, 0, 0], [0.5, 0, 3], [1, 0, 0], [1.5, 0, 3], [2, 0, 0]),
    rot('head', [0, 0], [0.4, -2], [1, 1], [1.5, -1.6], [2, 0]),
    att('mouth', [0, null], [0.12, 'mouth_open_small'], [0.3, 'mouth_open_wide'], [0.5, 'mouth_open_small'], [0.7, 'mouth_round'], [0.9, 'mouth_open_small'],
      [1.1, 'mouth_open_wide'], [1.3, 'mouth_open_small'], [1.5, 'mouth_smile'], [1.8, null]),
    att('eyes', [0, null], [1.2, 'eyes_closed'], [1.32, null]),
  ]},
};
// Lip-sync variants: the same body motion with the mouth held on one shape. A scene switches between
// `<body>__<state>` animations at the same local time, so the body never hitches while the mouth follows the voice.
const MOUTH = {closed: null, small: 'mouth_open_small', wide: 'mouth_open_wide', round: 'mouth_round', smile: 'mouth_smile'};
for (const body of ['idle', 'talk']) for (const [state, shape] of Object.entries(MOUTH)) {
  const src = animations[body];
  animations[`${body}__${state}`] = {...src, tracks: [...src.tracks.filter(t => t.slot !== 'mouth'), att('mouth', [0, shape])]};
}
const motion = {spec: 'rigc-motion/1', archetype: 'rio-v2', cut: 'rio-v2', easings: {[E]: [0.25, 0, 0.75, 1]}, animations};

fs.writeFileSync(path.join(out, 'rio.rig.json'), JSON.stringify(rig, null, 1));
fs.writeFileSync(path.join(out, 'rio.motion.json'), JSON.stringify(motion, null, 1));
console.log(JSON.stringify({out, images: fs.readdirSync(images).length, bones: bones.length, slots: slots.length, animations: Object.keys(animations)}));
