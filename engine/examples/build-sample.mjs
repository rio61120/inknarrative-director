#!/usr/bin/env node
// Rebuilds examples/sample-package/ assets (SVG + rasterised PNG + voice lines) and examples/sample-package.zip.
// Everything here is original work made for the sample (CC0). Voice lines use the macOS `say` command.
import sharp from 'sharp';
import { mkdirSync, writeFileSync, rmSync, readFileSync, existsSync, statSync } from 'node:fs';
import { execFileSync } from 'node:child_process';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const HERE = dirname(fileURLToPath(import.meta.url)), PKG = join(HERE, 'sample-package');
const w = (p, s) => { mkdirSync(dirname(join(PKG, p)), { recursive: true }); writeFileSync(join(PKG, p), s); };
const svg = (W, H, body, defs = '') => `<svg xmlns="http://www.w3.org/2000/svg" width="${W}" height="${H}" viewBox="0 0 ${W} ${H}"><defs>${defs}</defs>${body}</svg>`;
const png = async (p, W, H, body, defs, scale = 1) => { mkdirSync(dirname(join(PKG, p)), { recursive: true }); await sharp(Buffer.from(svg(W, H, body, defs)), { density: 72 * scale }).png().toFile(join(PKG, p)); };
const stars = (n, seed, h) => Array.from({ length: n }, (_, i) => { const x = (i * 7919 + seed * 31) % 1080, y = (i * 104729 + seed) % h, r = 1 + (i % 3); return `<circle cx="${x}" cy="${y}" r="${r}" fill="#fff" opacity="${0.4 + (i % 5) / 8}"/>`; }).join('');

// ---- scene 1: night bedroom (PNG plate + transparent foreground PNG) ----
await png('assets/scenes/s1/plate.png', 1080, 1920, `
  <rect width="1080" height="1920" fill="url(#wall)"/>
  <rect x="560" y="260" width="400" height="520" rx="18" fill="#0b1030" stroke="#3b3f74" stroke-width="22"/>
  <circle cx="820" cy="400" r="70" fill="#fff4c7"/><circle cx="795" cy="385" r="70" fill="#0b1030"/>
  <g clip-path="url(#win)">${stars(40, 3, 780)}</g>
  <line x1="760" y1="260" x2="760" y2="780" stroke="#3b3f74" stroke-width="14"/><line x1="560" y1="520" x2="960" y2="520" stroke="#3b3f74" stroke-width="14"/>
  <rect x="120" y="420" width="260" height="340" rx="10" fill="#e98a5d" opacity=".85"/><circle cx="250" cy="560" r="80" fill="#ffd23f" opacity=".8"/>
  <rect y="1480" width="1080" height="440" fill="url(#floor)"/>
  <rect x="30" y="1180" width="560" height="360" rx="40" fill="#5b4b8a"/><rect x="30" y="1150" width="560" height="120" rx="40" fill="#8f7cc9"/>
  <rect x="60" y="1110" width="200" height="110" rx="50" fill="#f2efe6"/>
  <rect x="760" y="1300" width="260" height="260" rx="16" fill="#6a4a3a"/><rect x="760" y="1300" width="260" height="40" fill="#7d5a47"/>`,
  `<linearGradient id="wall" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#1b2150"/><stop offset="1" stop-color="#2d2760"/></linearGradient>
   <linearGradient id="floor" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#3a2e4f"/><stop offset="1" stop-color="#211a30"/></linearGradient>
   <clipPath id="win"><rect x="570" y="270" width="380" height="500"/></clipPath>`, 1.2);
await png('assets/scenes/s1/near.png', 1080, 1920, `
  <g fill="#123b2b"><path d="M1080 1920 C 980 1600 900 1500 760 1440 C 900 1560 960 1700 980 1920Z"/><path d="M1080 1920 C 1060 1650 1080 1500 1080 1380Z"/>
  <path d="M1080 1640 C 900 1520 820 1560 700 1600 C 860 1620 960 1700 1080 1760Z" fill="#1a5240"/></g>`, '', 1.2);

// ---- scene 2: rooftop city (SVG plate + PNG depth map) ----
const skyline = (y, h, col, seed, lit) => Array.from({ length: 9 }, (_, i) => { const bw = 90 + ((i * 37 + seed) % 70), x = i * 125 - 20 + (seed % 40), bh = h + ((i * 53 + seed) % 260);
  const win = lit ? Array.from({ length: 14 }, (_, j) => `<rect x="${x + 14 + (j % 3) * 26}" y="${y - bh + 30 + Math.floor(j / 3) * 46}" width="14" height="22" fill="#ffd27a" opacity="${(j * 7 + i) % 3 ? 0.85 : 0.15}"/>`).join('') : '';
  return `<rect x="${x}" y="${y - bh}" width="${bw}" height="${bh + 400}" fill="${col}"/>${win}`; }).join('');
w('assets/scenes/s2/plate.svg', svg(1080, 1920, `<rect width="1080" height="1920" fill="url(#sky)"/>${stars(30, 9, 700)}
  ${skyline(1250, 420, '#2a1d4f', 11, false)}${skyline(1400, 300, '#1c1438', 29, true)}
  <rect y="1450" width="1080" height="470" fill="#30284a"/><rect y="1450" width="1080" height="26" fill="#4b3f6e"/>
  <rect x="140" y="1180" width="12" height="270" fill="#4b3f6e"/><circle cx="146" cy="1176" r="12" fill="#ff4fa3"/>`,
  `<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#140b33"/><stop offset=".6" stop-color="#5a1f6e"/><stop offset="1" stop-color="#c4467e"/></linearGradient>`));
await png('assets/scenes/s2/plate_depth.png', 540, 960, `<rect width="540" height="960" fill="#000"/>
  <g transform="scale(.5)">${skyline(1250, 420, '#404040', 11, false)}${skyline(1400, 300, '#7a7a7a', 29, false)}<rect y="1450" width="1080" height="470" fill="url(#g)"/><rect x="140" y="1180" width="12" height="270" fill="#9a9a9a"/></g>`,
  `<linearGradient id="g" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#a0a0a0"/><stop offset="1" stop-color="#ffffff"/></linearGradient>`);

// ---- scene 3: sunrise garden (SVG plate + SVG midground) ----
w('assets/scenes/s3/plate.svg', svg(1080, 1920, `<rect width="1080" height="1920" fill="url(#sky)"/><circle cx="540" cy="1050" r="190" fill="#fff1b8"/><circle cx="540" cy="1050" r="300" fill="#ffe08a" opacity=".25"/>
  <path d="M0 1180 C 250 1040 450 1120 640 1080 C 820 1040 950 1100 1080 1060 L1080 1920 L0 1920Z" fill="#e7a26b"/>
  <path d="M0 1330 C 300 1220 600 1320 1080 1240 L1080 1920 L0 1920Z" fill="#8bb174"/><path d="M0 1500 C 360 1420 700 1520 1080 1450 L1080 1920 L0 1920Z" fill="#5f9460"/>`,
  `<linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#ff9a8b"/><stop offset=".55" stop-color="#ffcf8a"/><stop offset="1" stop-color="#fff0c2"/></linearGradient>`));
w('assets/scenes/s3/flowers.svg', svg(1080, 1920, Array.from({ length: 16 }, (_, i) => { const x = 20 + i * 70, y = 1790 + (i % 3) * 30, c = ['#ff5d8f', '#ffd23f', '#ffffff', '#c77dff'][i % 4];
  return `<path d="M${x} 1920 Q ${x + 10} ${y + 40} ${x + 5} ${y}" stroke="#2f6b3a" stroke-width="8" fill="none"/><g transform="translate(${x + 5} ${y})">${[0, 72, 144, 216, 288].map((a) => `<ellipse rx="16" ry="28" transform="rotate(${a}) translate(0 -22)" fill="${c}"/>`).join('')}<circle r="12" fill="#ffb000"/></g>`; }).join('')
  + '<path d="M0 1920 C 120 1760 260 1800 360 1920Z M760 1920 C 860 1780 1000 1760 1080 1820 L1080 1920Z" fill="#3f7a46"/>'));

// ---- local CC0 clip loops; matching endpoints, locked camera, no audio ----
async function clip(path, frames, draw, encoder) {
  const images = [];
  for (let i = 0; i < frames; i++) {
    images.push(await sharp(Buffer.from(draw(2 * Math.PI * i / (frames - 1)))).png().toBuffer());
  }
  execFileSync('ffmpeg', ['-v', 'error', '-y', '-f', 'image2pipe', '-framerate', '30', '-i', 'pipe:0',
    '-an', ...encoder, join(PKG, path)], { input: Buffer.concat(images) });
}
const sunrise = readFileSync(join(PKG, 'assets/scenes/s3/plate.svg'), 'utf8');
await clip('assets/scenes/s3/sunrise.mp4', 120, (phase) => sunrise
  .replace(/cy="1050"/g, `cy="${1050 + 14 * Math.sin(phase)}"`)
  .replace('</svg>', `<g fill="#fff0c2" opacity=".28" transform="translate(${24 * Math.sin(phase)} 0)">
    <path d="M60 630 Q140 590 220 630 T400 630 Q300 660 60 650Z"/>
    <path d="M700 820 Q800 775 920 815 T1160 815 Q950 845 700 840Z"/></g></svg>`),
  ['-c:v', 'libx264', '-preset', 'medium', '-crf', '25', '-pix_fmt', 'yuv420p', '-movflags', '+faststart']);
await clip('assets/scenes/s2/neon.webm', 60, (phase) => svg(540, 960,
  `<g transform="translate(${5 * Math.sin(phase)} ${8 * Math.sin(phase)})" fill="none" stroke-linecap="round" stroke-linejoin="round" opacity="${0.7 + 0.25 * Math.cos(phase)}">
    <path d="M18 260 L64 310 L28 366 L74 418" stroke="#ff4fa3" stroke-width="25" opacity=".18"/>
    <path d="M18 260 L64 310 L28 366 L74 418" stroke="#ff4fa3" stroke-width="9"/>
    <path d="M18 260 L64 310 L28 366 L74 418" stroke="#ffe1ef" stroke-width="3"/>
    <circle cx="500" cy="620" r="36" stroke="#7dfff0" stroke-width="22" opacity=".15"/>
    <circle cx="500" cy="620" r="36" stroke="#7dfff0" stroke-width="7"/>
  </g>`).replace('width="540" height="960"', 'width="1080" height="1920"'),
  ['-c:v', 'libvpx-vp9', '-pix_fmt', 'yuva420p', '-auto-alt-ref', '0', '-b:v', '0', '-crf', '34']);
w('brief.md', `# Sample clip sources\n\nBoth clips are original procedural artwork generated locally by examples/build-sample.mjs with sharp and FFmpeg, dedicated to CC0. No downloads or external assets.\n\n- assets/scenes/s3/sunrise.mp4: 1080×1920 H.264, 4 seconds at 30 fps, opaque sunrise garden loop based on the existing SVG plate.\n- assets/scenes/s2/neon.webm: 1080×1920 VP9 with a real alpha plane, 2 seconds at 30 fps, neon edge shapes transparent elsewhere. Decode with libvpx-vp9 to preserve alpha.\n\nBoth use a locked camera, identical first/last artwork and no audio. The original Pip sample style is preserved.\n`);

// ---- Pip: a rigged robot (SVG parts on a shared 600x900 canvas) ----
const C = (body) => svg(600, 900, body);
w('assets/characters/pip/body.svg', C(`<rect x="250" y="760" width="40" height="120" rx="18" fill="#2b4a5a"/><rect x="310" y="760" width="40" height="120" rx="18" fill="#2b4a5a"/>
  <ellipse cx="270" cy="880" rx="42" ry="16" fill="#1d3340"/><ellipse cx="330" cy="880" rx="42" ry="16" fill="#1d3340"/>
  <rect x="170" y="440" width="260" height="340" rx="80" fill="#36c2b4"/><rect x="170" y="440" width="260" height="340" rx="80" fill="url(#sh)"/>
  <rect x="220" y="520" width="160" height="120" rx="24" fill="#103a44"/><path d="M250 590 l25 -30 l25 40 l25 -25 l25 15" stroke="#7dfff0" stroke-width="8" fill="none" stroke-linecap="round"/>
  <defs><linearGradient id="sh" x1="0" x2="1"><stop offset="0" stop-color="#fff" stop-opacity=".25"/><stop offset=".5" stop-color="#fff" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".18"/></linearGradient></defs>`));
w('assets/characters/pip/head.svg', C(`<rect x="290" y="400" width="20" height="50" fill="#2b4a5a"/><rect x="150" y="150" width="300" height="270" rx="90" fill="#e9f1f2"/>
  <rect x="150" y="150" width="300" height="270" rx="90" fill="url(#hs)"/><rect x="185" y="200" width="230" height="160" rx="60" fill="#18263a"/>
  <line x1="300" y1="150" x2="300" y2="95" stroke="#2b4a5a" stroke-width="10"/><circle cx="300" cy="88" r="18" fill="#ff5d8f"/>
  <defs><linearGradient id="hs" x1="0" x2="1"><stop offset=".6" stop-color="#000" stop-opacity="0"/><stop offset="1" stop-color="#000" stop-opacity=".16"/></linearGradient></defs>`));
w('assets/characters/pip/eyes.svg', C(`<ellipse cx="250" cy="265" rx="30" ry="38" fill="#7dfff0"/><ellipse cx="350" cy="265" rx="30" ry="38" fill="#7dfff0"/><circle cx="260" cy="252" r="9" fill="#fff"/><circle cx="360" cy="252" r="9" fill="#fff"/>`));
w('assets/characters/pip/eyes_closed.svg', C(`<path d="M222 268 q28 16 56 0 M322 268 q28 16 56 0" stroke="#7dfff0" stroke-width="10" fill="none" stroke-linecap="round"/>`));
w('assets/characters/pip/mouth.svg', C(`<rect x="275" y="318" width="50" height="10" rx="5" fill="#7dfff0"/>`));
w('assets/characters/pip/mouth_open.svg', C(`<ellipse cx="300" cy="325" rx="30" ry="22" fill="#7dfff0"/><ellipse cx="300" cy="333" rx="18" ry="10" fill="#18263a"/>`));
w('assets/characters/pip/arm_l.svg', C(`<rect x="110" y="470" width="62" height="200" rx="31" fill="#2ea89b" transform="rotate(12 141 480)"/><circle cx="118" cy="680" r="34" fill="#e9f1f2"/>`));
w('assets/characters/pip/arm_r.svg', C(`<rect x="428" y="470" width="62" height="200" rx="31" fill="#2ea89b" transform="rotate(-12 459 480)"/><circle cx="482" cy="680" r="34" fill="#e9f1f2"/>`));

// ---- Mochi: a cat with poses (rasterised PNGs with alpha) ----
const cat = (eyes, puff = 0) => `<path d="M${120 - puff} 410 C ${60 - puff} 300 ${110 - puff} ${200 - puff} 250 ${210 - puff} C ${390 + puff} ${200 - puff} ${440 + puff} 300 ${380 + puff} 410Z" fill="#fafafa"/>
  <path d="M380 380 C 470 380 480 300 450 250" stroke="#fafafa" stroke-width="${26 + puff / 2}" fill="none" stroke-linecap="round"/>
  <circle cx="250" cy="170" r="${105 + puff / 3}" fill="#fafafa"/><path d="M160 120 L175 30 L235 90Z M340 120 L325 30 L265 90Z" fill="#fafafa"/><path d="M170 100 L180 50 L215 88Z M330 100 L320 50 L285 88Z" fill="#ffb3c6"/>
  ${eyes}<path d="M242 200 L258 200 L250 210Z" fill="#ff8fab"/><path d="M250 210 q-14 16 -28 6 M250 210 q14 16 28 6" stroke="#666" stroke-width="4" fill="none"/>
  <path d="M120 400 Q 250 430 380 400" stroke="#e6e6e6" stroke-width="10" fill="none"/>`;
const eyesOpen = '<ellipse cx="205" cy="165" rx="20" ry="26" fill="#3b82c4"/><ellipse cx="295" cy="165" rx="20" ry="26" fill="#3b82c4"/><circle cx="212" cy="156" r="7" fill="#fff"/><circle cx="302" cy="156" r="7" fill="#fff"/>';
await png('assets/characters/mochi/sit.png', 500, 420, cat(eyesOpen), '', 1.6);
await png('assets/characters/mochi/sit_blink.png', 500, 420, cat('<path d="M185 168 q20 12 40 0 M275 168 q20 12 40 0" stroke="#555" stroke-width="7" fill="none" stroke-linecap="round"/>'), '', 1.6);
await png('assets/characters/mochi/shock.png', 500, 420, cat('<circle cx="205" cy="160" r="30" fill="#fff" stroke="#333" stroke-width="5"/><circle cx="295" cy="160" r="30" fill="#fff" stroke="#333" stroke-width="5"/><circle cx="205" cy="160" r="8" fill="#222"/><circle cx="295" cy="160" r="8" fill="#222"/>', 24), '', 1.6);

// ---- prop: alarm clock ----
w('assets/props/clock.svg', svg(300, 320, `<circle cx="70" cy="60" r="45" fill="#ffd23f"/><circle cx="230" cy="60" r="45" fill="#ffd23f"/><circle cx="150" cy="170" r="125" fill="#ff5d5d"/>
  <circle cx="150" cy="170" r="98" fill="#fff8ec"/><line x1="150" y1="170" x2="150" y2="100" stroke="#222" stroke-width="12" stroke-linecap="round"/><line x1="150" y1="170" x2="205" y2="170" stroke="#222" stroke-width="9" stroke-linecap="round"/>
  <path d="M70 290 L50 320 M230 290 L250 320" stroke="#c43c3c" stroke-width="16" stroke-linecap="round"/>`));

// ---- voice lines (macOS say -> wav) ----
const lines = { l1: 'Why is my alarm ringing at three A M?', l2: "Wait. It's not an alarm. It's a message from the sky!", l3: 'Happy birthday, Mochi!' };
mkdirSync(join(PKG, 'audio/voice'), { recursive: true });
for (const [id, text] of Object.entries(lines)) {
  if (existsSync(join(PKG, `audio/voice/${id}.wav`))) continue;
  const aiff = join(PKG, `audio/voice/${id}.aiff`);
  execFileSync('say', ['-v', 'Samantha', '-r', '185', '-o', aiff, text]);
  execFileSync('ffmpeg', ['-v', 'error', '-y', '-i', aiff, '-ac', '1', '-ar', '48000', join(PKG, `audio/voice/${id}.wav`)]);
  rmSync(aiff);
}

// ---- zip ----
const zip = resolve(HERE, 'sample-package.zip'); rmSync(zip, { force: true });
execFileSync('zip', ['-qr', '-X', zip, '.', '-x', '.*'], { cwd: PKG });
if (statSync(zip).size >= 8_000_000) throw new Error('sample ZIP must stay under 8 MB');
console.log('built', zip);
