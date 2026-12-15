// Screen-space finishing: colour grade, light presets, particles, grain, glitch.
// Everything is a pure function of (scene, local time t, camera), so any frame can be rendered in any order.

export const mulberry = (seed) => () => {
  seed |= 0; seed = (seed + 0x6d2b79f5) | 0;
  let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
  t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
  return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
};
export const hash = (s) => { let h = 2166136261; for (const c of String(s)) h = Math.imul(h ^ c.charCodeAt(0), 16777619); return h >>> 0; };
const wave = (t, seed) => (Math.sin(t * 1.7 + seed) + 0.6 * Math.sin(t * 3.1 + seed * 2.3) + 0.3 * Math.sin(t * 7.3 + seed * 0.7)) / 1.9;
const clamp01 = (x) => Math.max(0, Math.min(1, x));
const rgba = (hex, a) => {
  const n = parseInt(hex.replace('#', '').padEnd(6, '0').slice(0, 6), 16);
  return `rgba(${n >> 16 & 255},${n >> 8 & 255},${n & 255},${a})`;
};

const GRADES = {
  neutral: 'contrast(1.03)',
  warm: 'sepia(0.14) saturate(1.12) contrast(1.05) brightness(1.02)',
  cool: 'saturate(0.95) hue-rotate(6deg) contrast(1.05) brightness(0.99)',
  teal_orange: 'contrast(1.1) saturate(1.2)',
  noir: 'grayscale(1) contrast(1.35) brightness(0.95)',
  vintage: 'sepia(0.35) saturate(0.85) contrast(0.95) brightness(1.04)',
  vivid: 'saturate(1.35) contrast(1.08)',
  dreamy: 'saturate(1.1) brightness(1.06) contrast(0.95)',
};

// Sprite tint per light preset, so characters sit in the plate's light.
export const LIGHT_TINT = {
  golden: [1, 0.94, 0.84], sunrays: [1, 0.97, 0.9], night: [0.7, 0.78, 1], neon: [1, 0.9, 1], flicker: [1, 0.93, 0.82],
  lightning: [0.85, 0.88, 1], spotlight: [1, 1, 1], firelight: [1, 0.86, 0.72], underwater: [0.72, 0.93, 1],
};

export function makeFx({ W, H, style = {}, palette = [] }) {
  const get = (id) => { const c = document.getElementById(id); c.width = W; c.height = H; return c.getContext('2d'); };
  const S = get('shade'), L = get('light'), F = get('fx'), G = get('grain');
  const grainTile = document.createElement('canvas'); grainTile.width = grainTile.height = 256;
  { const g = grainTile.getContext('2d'), img = g.createImageData(256, 256), r = mulberry(7);
    for (let i = 0; i < img.data.length; i += 4) { const v = 128 + (r() - 0.5) * 255; img.data[i] = img.data[i + 1] = img.data[i + 2] = v; img.data[i + 3] = 255; }
    g.putImageData(img, 0, 0); }
  const colors = palette.length ? palette : ['#ffd23f', '#ff5d8f', '#4cc9f0', '#80ed99', '#ffffff'];
  const U = Math.min(W, H) / 1080;
  let scene = null, particles = [];

  function setScene(sd, ts) {
    scene = { sd, ts, D: ts.dur + ts.tail, light: sd.light || {}, vfx: sd.vfx || [] };
    particles = scene.vfx.map((v, i) => ({ v, r: mulberry(hash(sd.id + v.type + i)) }));
  }

  function drawLight(t, cam) {
    const l = scene.light, p = l.preset || 'none', I = l.intensity ?? 0.6;
    const [fx, fy] = l.from || [0.85, 0.08], X = fx * W - cam.x * W * 0.3, Y = fy * H + cam.y * H * 0.3;
    const glow = (x, y, r, color, a) => { const g = L.createRadialGradient(x, y, 0, x, y, r); g.addColorStop(0, rgba(color, a)); g.addColorStop(1, rgba(color, 0)); L.fillStyle = g; L.fillRect(0, 0, W, H); };
    const tintAll = (color, a) => { S.fillStyle = rgba(color, a); S.fillRect(0, 0, W, H); };
    const shafts = (color, a, n) => {
      L.save(); L.translate(X, Y); L.rotate(Math.atan2(H * 0.9 - Y, W * 0.4 - X));
      for (let i = 0; i < n; i++) {
        const w = (0.05 + 0.04 * Math.sin(i * 2.1)) * W, off = (i - n / 2) * W * 0.11 + Math.sin(t * 0.35 + i) * W * 0.02;
        const g = L.createLinearGradient(0, 0, H * 1.6, 0); g.addColorStop(0, rgba(color, a * (0.5 + 0.5 * Math.sin(i * 1.3 + t * 0.6)))); g.addColorStop(1, rgba(color, 0));
        L.fillStyle = g; L.beginPath(); L.moveTo(0, off - w * 0.1); L.lineTo(H * 1.6, off - w); L.lineTo(H * 1.6, off + w); L.lineTo(0, off + w * 0.1); L.fill();
      }
      L.restore();
    };
    const c = l.color;
    switch (p) {
      case 'golden': glow(X, Y, H * 0.9, c || '#ffb35c', 0.45 * I); shafts(c || '#ffd9a0', 0.16 * I, 6); tintAll('#ffcf99', 0.12 * I); break;
      case 'sunrays': glow(X, Y, H * 0.7, c || '#fff2c8', 0.4 * I); shafts(c || '#fff6dc', 0.22 * I, 8); break;
      case 'night': tintAll('#2c3d73', 0.45 * I); glow(X, Y, H * 0.6, c || '#9fc3ff', 0.3 * I); break;
      case 'neon': glow(W * 0.15, H * 0.35, H * 0.55, c || '#ff2bd6', (0.3 + 0.08 * wave(t * 2, 1)) * I); glow(W * 0.9, H * 0.65, H * 0.55, '#22e4ff', (0.3 + 0.08 * wave(t * 2, 5)) * I); tintAll('#3a1d5c', 0.25 * I); break;
      case 'flicker': { const f = clamp01(0.75 + 0.5 * wave(t * 6, 3) + (Math.sin(t * 37) > 0.93 ? -0.6 : 0)); tintAll('#1a1208', (0.55 - 0.4 * f) * I); glow(X, Y, H * 0.7, c || '#ffd08a', 0.35 * f * I); break; }
      case 'lightning': { tintAll('#202a44', 0.35 * I); for (const s of l.t || [1]) { const d = t - s; if (d >= 0 && d < 0.45) { const a = (d < 0.08 ? 1 : d < 0.16 ? 0.2 : d < 0.24 ? 0.8 : 1 - (d - 0.24) / 0.21) * I; L.fillStyle = rgba(c || '#e8f0ff', clamp01(a) * 0.85); L.fillRect(0, 0, W, H); } } break; }
      case 'spotlight': { const g = S.createRadialGradient(X, Y, H * 0.05, X, Y, H * 0.55); g.addColorStop(0, 'rgba(0,0,0,0)'); g.addColorStop(1, `rgba(0,0,0,${0.7 * I})`); S.fillStyle = g; S.fillRect(0, 0, W, H); glow(X, Y, H * 0.35, c || '#fff4dd', 0.25 * I); break; }
      case 'firelight': { const f = 0.8 + 0.25 * wave(t * 5, 9); glow(fx * W, (l.from ? Y : H * 1.05), H * 0.8, c || '#ff8a2a', 0.42 * f * I); tintAll('#3b1a08', 0.25 * I); break; }
      case 'underwater': { tintAll('#0d5a6b', 0.35 * I); for (let i = 0; i < 7; i++) { const x = (i / 7 + 0.05 * Math.sin(t * 0.7 + i)) * W; glow(x, -H * 0.1, H * 0.9, c || '#bff6ff', 0.08 * I * (1 + Math.sin(t * 1.3 + i * 2))); } break; }
    }
    if (style.grade === 'teal_orange') { tintAll('#007a8a', 0.12); glow(W * 0.8, H * 0.1, H * 0.9, '#ff9a4a', 0.12); }
  }

  function drawParticles(t, cam) {
    const px = -cam.x * W * 1.3, py = cam.y * H * 1.3;
    let css = '';
    for (const { v, r: seed } of particles) {
      const t0 = v.t ?? 0, dur = v.dur ?? scene.D, lt = t - t0;
      if (lt < 0 || lt > dur) continue;
      const I = v.intensity ?? 0.5, col = v.color || '#ffffff', r = mulberry(hash(scene.sd.id + v.type));
      const fadeIO = clamp01(lt / 0.4) * clamp01((dur - lt) / 0.4);
      F.save(); F.translate(px, py);
      const each = (n, fn) => { for (let i = 0; i < n; i++) fn(r, i); };
      switch (v.type) {
        case 'dust': each(Math.round(70 * I), (r, i) => { const x = (r() * 1.2 - 0.1) * W + Math.sin(t * 0.3 + i) * 30 * U, y = ((r() * H - t * (6 + r() * 14) * U) % H + H) % H, s = (1 + r() * 2.5) * U; F.fillStyle = rgba(col, (0.25 + 0.35 * Math.sin(t * 1.5 + i)) * fadeIO); F.beginPath(); F.arc(x, y, s, 0, 7); F.fill(); }); break;
        case 'rain': F.strokeStyle = rgba(col, 0.35 * fadeIO); F.lineWidth = 2 * U; F.beginPath(); each(Math.round(320 * I), (r) => { const sp = (1500 + r() * 700) * U, x = (r() * 1.3 - 0.15) * W, y = ((r() * H * 1.2 + t * sp) % (H * 1.2)) - H * 0.1, len = 40 * U + r() * 30 * U; F.moveTo(x - (y / H) * 60 * U, y); F.lineTo(x - (y / H) * 60 * U - 10 * U, y + len); }); F.stroke(); break;
        case 'snow': each(Math.round(160 * I), (r, i) => { const sp = (60 + r() * 90) * U, x = r() * W + Math.sin(t * (0.6 + r()) + i) * 40 * U, y = ((r() * H * 1.1 + t * sp) % (H * 1.1)) - H * 0.05, s = (2 + r() * 5) * U; F.fillStyle = rgba(col, 0.8 * fadeIO); F.beginPath(); F.arc(x, y, s, 0, 7); F.fill(); }); break;
        case 'embers': each(Math.round(60 * I), (r, i) => { const sp = (80 + r() * 160) * U, x = r() * W + Math.sin(t * 2 + i) * 25 * U, y = H - ((r() * H + t * sp) % (H * 1.1)), s = (1.5 + r() * 3) * U, a = 0.5 + 0.5 * Math.sin(t * 9 + i * 3); F.fillStyle = rgba(v.color || '#ff9a3c', a * fadeIO); F.beginPath(); F.arc(x, y, s, 0, 7); F.fill(); }); break;
        case 'sparkles': each(Math.round(40 * I), (r, i) => { const per = 0.8 + r() * 1.6, ph = r() * per, k = ((lt + ph) % per) / per, a = Math.sin(k * Math.PI), x = r() * W, y = r() * H * 0.9, s = (6 + r() * 14) * U * a; F.fillStyle = rgba(col, 0.9 * a * fadeIO); F.beginPath(); F.moveTo(x, y - s); F.lineTo(x + s * 0.25, y - s * 0.25); F.lineTo(x + s, y); F.lineTo(x + s * 0.25, y + s * 0.25); F.lineTo(x, y + s); F.lineTo(x - s * 0.25, y + s * 0.25); F.lineTo(x - s, y); F.lineTo(x - s * 0.25, y - s * 0.25); F.fill(); }); break;
        case 'bokeh': each(Math.round(18 * I), (r, i) => { const x = r() * W + Math.sin(t * 0.2 + i) * 60 * U, y = r() * H + Math.cos(t * 0.25 + i) * 40 * U, s = (30 + r() * 70) * U, c = v.color || colors[i % colors.length]; const g = F.createRadialGradient(x, y, 0, x, y, s); g.addColorStop(0, rgba(c, 0.22 * fadeIO)); g.addColorStop(0.7, rgba(c, 0.12 * fadeIO)); g.addColorStop(1, rgba(c, 0)); F.fillStyle = g; F.fillRect(x - s, y - s, s * 2, s * 2); }); break;
        case 'fog': case 'smoke': each(v.type === 'fog' ? 7 : 9, (r, i) => { const rise = v.type === 'smoke' ? t * (40 + r() * 40) * U : 0, x = ((r() * W * 1.4 + t * (18 + r() * 22) * U) % (W * 1.6)) - W * 0.3, y = (v.type === 'fog' ? H * (0.6 + r() * 0.4) : H * (0.5 + r() * 0.6)) - rise % H, s = (H * (0.25 + r() * 0.25)); const g = F.createRadialGradient(x, y, 0, x, y, s); g.addColorStop(0, rgba(v.color || '#d8dde6', 0.22 * I * fadeIO)); g.addColorStop(1, rgba(v.color || '#d8dde6', 0)); F.fillStyle = g; F.fillRect(x - s, y - s, s * 2, s * 2); }); break;
        case 'confetti': case 'petals': each(Math.round(90 * I), (r, i) => { const sp = (140 + r() * 160) * U, x = r() * W + Math.sin(t * (1 + r() * 2) + i) * 50 * U, y = ((r() * H * 1.2 + lt * sp) % (H * 1.2)) - H * 0.1, rot = t * (2 + r() * 4) + i; F.save(); F.translate(x, y); F.rotate(rot); F.scale(1, Math.abs(Math.sin(rot * 1.3)) + 0.2); F.fillStyle = rgba(v.type === 'petals' ? (v.color || '#ffc2d6') : (v.color || colors[i % colors.length]), 0.95 * fadeIO); if (v.type === 'petals') { F.beginPath(); F.ellipse(0, 0, 10 * U, 6 * U, 0, 0, 7); F.fill(); } else F.fillRect(-7 * U, -4 * U, 14 * U, 8 * U); F.restore(); }); break;
        case 'speedlines': { F.restore(); F.save(); const cx = W / 2, cy = H / 2; F.strokeStyle = rgba(col, 0.55 * fadeIO); each(Math.round(70 * I), (r) => { const a = r() * Math.PI * 2, flick = Math.sin(t * 40 + a * 13) > 0 ? 1 : 0; if (!flick) return; const r0 = (0.35 + r() * 0.2) * Math.max(W, H), r1 = Math.max(W, H); F.lineWidth = (2 + r() * 6) * U; F.beginPath(); F.moveTo(cx + Math.cos(a) * r0, cy + Math.sin(a) * r0); F.lineTo(cx + Math.cos(a) * r1, cy + Math.sin(a) * r1); F.stroke(); }); break; }
        case 'flash': { F.restore(); F.save(); F.fillStyle = rgba(col, clamp01(1 - lt / 0.22)); F.fillRect(0, 0, W, H); break; }
        case 'light_leak': { F.restore(); F.save(); const k = lt / dur, x = (-0.3 + 1.6 * k) * W, g = F.createRadialGradient(x, H * 0.3, 0, x, H * 0.3, H * 0.7); g.addColorStop(0, rgba(v.color || '#ff9a5a', 0.45 * I * Math.sin(k * Math.PI))); g.addColorStop(1, rgba('#ff9a5a', 0)); F.globalCompositeOperation = 'screen'; F.fillStyle = g; F.fillRect(0, 0, W, H); break; }
        case 'glitch': { const on = Math.sin(t * 53) > -0.2; if (on) { F.restore(); F.save(); each(6, (r) => { const y = r() * H, h = (8 + r() * 40) * U; F.fillStyle = rgba(['#ff2bd6', '#22e4ff', '#ffffff'][Math.floor(r() * 3)], 0.35 * I); F.fillRect((r() - 0.5) * 80 * U, y + Math.sin(t * 90) * 20 * U, W, h); }); css += ` drop-shadow(${6 * I}px 0 0 rgba(255,0,80,.6)) drop-shadow(${-6 * I}px 0 0 rgba(0,220,255,.6))`; } break; }
        case 'chromatic': { const a = clamp01(1 - lt / Math.max(0.15, dur)) * 8 * I; css += ` drop-shadow(${a}px 0 0 rgba(255,0,60,.55)) drop-shadow(${-a}px 0 0 rgba(0,200,255,.55))`; break; }
      }
      F.restore();
    }
    return css;
  }

  function drawFinish(frame) {
    const v = style.vignette ?? 0.3;
    if (v > 0) { const g = S.createRadialGradient(W / 2, H * 0.48, Math.min(W, H) * 0.35, W / 2, H * 0.48, Math.max(W, H) * 0.75); g.addColorStop(0, 'rgba(0,0,0,0)'); g.addColorStop(1, `rgba(0,0,0,${0.75 * v})`); S.fillStyle = g; S.fillRect(0, 0, W, H); }
    G.clearRect(0, 0, W, H);
    const gr = style.grain ?? 0.12;
    if (gr > 0) { const r = mulberry(frame + 1); G.save(); G.globalAlpha = Math.min(0.6, gr * 0.55); G.translate(-r() * 256, -r() * 256); G.fillStyle = G.createPattern(grainTile, 'repeat'); G.fillRect(0, 0, W + 256, H + 256); G.restore(); }
  }

  return {
    setScene,
    grade: GRADES[style.grade] || GRADES.neutral,
    draw(t, cam, frame) {
      S.clearRect(0, 0, W, H); L.clearRect(0, 0, W, H); F.clearRect(0, 0, W, H);
      drawLight(t, cam);
      const css = drawParticles(t, cam);
      drawFinish(frame);
      return css;
    },
  };
}
