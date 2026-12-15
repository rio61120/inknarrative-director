// Scene renderer: production.json + timeline.json -> three.js 2.5D stage driven by a GSAP timeline.
// Render mode (?render&scene=<id>): window.__seek(t) draws scene-local time t exactly; scenes are independent segments.
// Preview mode (no ?render): plays every scene in real time in the browser.
import * as THREE from 'three';
import { gsap } from 'gsap';
import { makeFx, LIGHT_TINT, mulberry, hash } from './fx.js';
import { makeText, loadFonts } from './text.js';

const q = new URLSearchParams(location.search);
const RENDER = q.has('render');
const P = await (await fetch('/pkg/production.json')).json();
const TL = await (await fetch('/work/timeline.json')).json();
const clipsResponse = await fetch('/work/clips.json');
if (!clipsResponse.ok && clipsResponse.status !== 404) throw new Error('cannot load /work/clips.json');
const CLIPS = clipsResponse.status === 404 ? {} : await clipsResponse.json();
const [W, H] = TL.size, FPS = TL.fps, U = Math.min(W, H) / 1080;
const CAMZ = 10, FOV = 36;
const VH = 2 * CAMZ * Math.tan((FOV / 2) * Math.PI / 180), VW = VH * W / H;
const kz = (d) => (CAMZ - d) / CAMZ;
const clamp01 = (x) => Math.max(0, Math.min(1, x));
const url = (p) => '/pkg/' + p;

const stage = document.getElementById('stage');
Object.assign(stage.style, { width: W + 'px', height: H + 'px' });
const renderer = new THREE.WebGLRenderer({ antialias: true, preserveDrawingBuffer: true, alpha: false });
renderer.setPixelRatio(1); renderer.setSize(W, H);
renderer.domElement.id = 'gl';
stage.prepend(renderer.domElement);
const camera = new THREE.PerspectiveCamera(FOV, W / H, 0.1, 100);
camera.rotation.order = 'YXZ';
const world = new THREE.Scene();
const style = P.style || {};
const fx = makeFx({ W, H, style, palette: style.palette || [] });
const fonts = await loadFonts(style);
const captionsOn = ['burned', 'both'].includes(P.output?.captions ?? 'both');
const text = makeText({ root: document.getElementById('text'), W, H, style, fonts, safe: P.output?.safe_area ?? 'social', captionsOn });

// ---------- textures (PNG/JPG/WebP direct, SVG rasterised at the size it is shown) ----------
const texCache = new Map();
function loadImage(src) { return new Promise((ok, bad) => { const i = new Image(); i.onload = () => ok(i); i.onerror = () => bad(new Error('cannot load ' + src)); i.src = src; }); }
async function tex(path, maxPx = 2048, blurPx = 0) {
  const key = `${path}|${maxPx}|${blurPx}`;
  if (texCache.has(key)) return texCache.get(key);
  const p = (async () => {
    const img = await loadImage(url(path));
    const iw = img.naturalWidth || 1024, ih = img.naturalHeight || 1024;
    let src = img;
    if (path.endsWith('.svg') || blurPx) {
      const s = path.endsWith('.svg') ? Math.min(4, maxPx / Math.max(iw, ih)) : 0.5;
      const c = document.createElement('canvas'); c.width = Math.max(2, Math.round(iw * s)); c.height = Math.max(2, Math.round(ih * s));
      const g = c.getContext('2d'); if (blurPx) g.filter = `blur(${blurPx * s}px)`; g.drawImage(img, 0, 0, c.width, c.height); src = c;
    }
    const t = src === img ? new THREE.Texture(img) : new THREE.CanvasTexture(src);
    t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter; t.needsUpdate = true;
    t.userData = { w: iw, h: ih, aspect: iw / ih };
    return t;
  })();
  texCache.set(key, p);
  return p;
}
// Share decoded frames, but keep a separate texture for each layer's playback settings.
const clipCache = new Map();
function clipFrame(meta, i) {
  if (!clipCache.has(meta.dir)) clipCache.set(meta.dir, new Map());
  const cache = clipCache.get(meta.dir);
  let p = cache.get(i);
  if (!p) {
    p = (async () => {
      const img = new Image();
      img.src = `/work/${meta.dir}/f${String(i).padStart(5, '0')}.${meta.ext}`;
      await img.decode();
      return img;
    })();
    p.catch(() => { if (cache.get(i) === p) cache.delete(i); });
  }
  cache.delete(i); cache.set(i, p);
  while (cache.size > 8) cache.delete(cache.keys().next().value);
  return p;
}
function clipIndex(L, meta, t) {
  const i = Math.floor(((L.clip_start ?? 0) + t * (L.speed ?? 1)) * meta.fps + 1e-6);
  return L.loop === false ? Math.max(0, Math.min(meta.frames - 1, i)) : ((i % meta.frames) + meta.frames) % meta.frames;
}
const vert = `varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const frag = `uniform sampler2D map; uniform sampler2D blurMap; uniform sampler2D depthMap;
uniform float blurMix; uniform float opacity; uniform float useDepth; uniform vec2 shift; uniform vec3 tint; varying vec2 vUv;
void main(){ vec2 uv = vUv;
  if (useDepth > 0.5) { float d = texture2D(depthMap, vUv).r; uv = clamp(uv + shift * (d - 0.35), 0.0, 1.0); }
  vec4 c = mix(texture2D(map, uv), texture2D(blurMap, uv), blurMix); c.rgb *= tint; c.a *= opacity; gl_FragColor = c;
  #include <colorspace_fragment>
}`;
const blank = new THREE.DataTexture(new Uint8Array([128, 128, 128, 255]), 1, 1); blank.needsUpdate = true;

// soft contact shadow under feet
const shadowTex = (() => { const c = document.createElement('canvas'); c.width = 256; c.height = 64; const g = c.getContext('2d'), r = g.createRadialGradient(128, 32, 0, 128, 32, 128); r.addColorStop(0, 'rgba(0,0,0,.55)'); r.addColorStop(1, 'rgba(0,0,0,0)'); g.setTransform(1, 0, 0, 0.25, 0, 24); g.fillStyle = r; g.fillRect(0, 0, 256, 256); return new THREE.CanvasTexture(c); })();

function cameraPath(c = {}, D) {
  const I = c.intensity ?? 0.5, [tx, ty] = c.target || [0.5, 0.5], ox = tx - 0.5, oy = ty - 0.5;
  const P0 = { x: 0, y: 0, zoom: 1, rot: 0, yaw: 0 };
  const presets = {
    static: [{}, {}], drift: [{ x: -0.012, y: 0.006, zoom: 1.03 }, { x: 0.012, y: -0.006, zoom: 1.05 }],
    push_in: [{}, { zoom: 1 + 0.28 * I, x: ox * 0.35 * I, y: oy * 0.35 * I }], pull_out: [{ zoom: 1 + 0.28 * I, x: ox * 0.35 * I, y: oy * 0.35 * I }, {}],
    pan_left: [{ x: 0.07 * I, zoom: 1.02 }, { x: -0.07 * I, zoom: 1.02 }], pan_right: [{ x: -0.07 * I, zoom: 1.02 }, { x: 0.07 * I, zoom: 1.02 }],
    tilt_up: [{ y: 0.06 * I, zoom: 1.02 }, { y: -0.06 * I, zoom: 1.02 }], tilt_down: [{ y: -0.06 * I, zoom: 1.02 }, { y: 0.06 * I, zoom: 1.02 }],
    truck_left: [{ x: 0.12 * I, zoom: 1.05 }, { x: -0.12 * I, zoom: 1.05 }], truck_right: [{ x: -0.12 * I, zoom: 1.05 }, { x: 0.12 * I, zoom: 1.05 }],
    crane_up: [{ y: 0.08 * I, zoom: 1.02 }, { y: -0.08 * I, zoom: 1.1 }], crane_down: [{ y: -0.08 * I, zoom: 1.1 }, { y: 0.08 * I, zoom: 1.02 }],
    orbit_left: [{ x: 0.09 * I, yaw: -2.5 * I, zoom: 1.06 }, { x: -0.09 * I, yaw: 2.5 * I, zoom: 1.06 }], orbit_right: [{ x: -0.09 * I, yaw: 2.5 * I, zoom: 1.06 }, { x: 0.09 * I, yaw: -2.5 * I, zoom: 1.06 }],
    dolly_zoom: [{}, { zoom: 1 + 0.35 * I }], snap_zoom: [{}, {}],
  };
  const [f, t] = presets[c.move || 'static'] || presets.static;
  const from = { ...P0, ...f, ...c.from }, to = { ...P0, ...t, ...(c.from && !c.to ? c.from : {}), ...c.to };
  const snap = c.move === 'snap_zoom' ? { t: c.t ?? D * 0.4, zoom: 1 + 0.35 * I, x: ox * 0.4 * I, y: oy * 0.4 * I } : null;
  const maxShift = Math.max(...[from, to, snap || {}].flatMap((p) => [Math.abs(p.x || 0), Math.abs(p.y || 0)])) + (c.handheld ?? 0) * 0.012 + Math.max(0, ...(c.shake || []).map((s) => (s.amp ?? 1) * 0.012));
  const minZoom = Math.min(from.zoom, to.zoom, 1);
  return { from, to, snap, vertigo: c.move === 'dolly_zoom', maxShift, minZoom, yaw: Math.max(Math.abs(from.yaw), Math.abs(to.yaw)) };
}

// ---------- scene construction ----------
async function buildScene(sd, ts, group) {
  const D = ts.dur + ts.tail;
  const tl = gsap.timeline({ paused: true });
  const cp = cameraPath(sd.camera, D);
  const cam = { ...cp.from };
  const tint = new THREE.Color(...(LIGHT_TINT[sd.light?.preset] || [1, 1, 1]).map((v) => 1 - (1 - v) * (sd.light?.intensity ?? 0.6) / 0.6 * 0.85));
  tl.set(cam, cp.from, 0).to(cam, { ...cp.to, duration: D, ease: sd.camera?.ease || 'sine.inOut' }, 0);
  if (cp.snap) tl.to(cam, { zoom: cp.snap.zoom, x: cp.snap.x, y: cp.snap.y, duration: 0.16, ease: 'back.out(2)' }, cp.snap.t);

  const ovBase = Math.max(1.08, (1 + 2.3 * cp.maxShift) / cp.minZoom) + cp.yaw * 0.025;
  const layers = [];
  if (sd.background || !(sd.layers || []).length) {
    const [c1, c2] = String(sd.background || '#101014').replace('linear:', '').split(',');
    const c = document.createElement('canvas'); c.width = 4; c.height = 256; const g = c.getContext('2d'), gr = g.createLinearGradient(0, 0, 0, 256);
    gr.addColorStop(0, c1); gr.addColorStop(1, c2 || c1); g.fillStyle = gr; g.fillRect(0, 0, 4, 256);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
    const m = new THREE.Mesh(new THREE.PlaneGeometry(VW * ovBase * 1.3, VH * ovBase * 1.3), new THREE.MeshBasicMaterial({ map: t, toneMapped: false }));
    m.position.z = -0.05; m.renderOrder = -1; group.add(m);
  }
  for (const [li, L] of (sd.layers || []).entries()) {
    const d = L.depth ?? 0, ov = ovBase + 2.3 * cp.maxShift * d / (CAMZ - d);
    const px = Math.min(4096, Math.round(Math.max(W, H) * ov * 1.25));
    const clip = CLIPS[L.src];
    if (!clip && /\.(mp4|mov|m4v|webm)$/i.test(L.src)) throw new Error('missing clip metadata: ' + L.src);
    const t = clip ? new THREE.Texture() : await tex(L.src, px);
    if (clip) {
      t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; t.generateMipmaps = true; t.minFilter = THREE.LinearMipmapLinearFilter;
      t.userData = { w: clip.width, h: clip.height, aspect: clip.width / clip.height };
    }
    const dof = !clip && ((sd.camera?.focus || []).length > 0 || (L.blur ?? 0) > 0);
    const tb = clip ? blank : dof ? await tex(L.src, Math.min(1024, px), 14 * U + 26 * (L.blur ?? 0.5)) : t;
    let w = VW * kz(d) * ov, h = VH * kz(d) * ov;
    if (t.userData.aspect > w / h) w = h * t.userData.aspect; else h = w / t.userData.aspect;
    const useDepth = !clip && li === 0 && sd.depth_map;
    const mat = new THREE.ShaderMaterial({ vertexShader: vert, fragmentShader: frag, transparent: true, depthWrite: false,
      uniforms: { map: { value: t }, blurMap: { value: tb }, depthMap: { value: useDepth ? await tex(sd.depth_map, 1024) : blank },
        blurMix: { value: clip ? 0 : L.blur ?? 0 }, opacity: { value: L.opacity ?? 1 }, useDepth: { value: useDepth ? 1 : 0 }, shift: { value: new THREE.Vector2() },
        tint: { value: new THREE.Color(1, 1, 1) } } });
    const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), mat);
    m.position.set((L.x ?? 0) * VW * kz(d), -(L.y ?? 0) * VH * kz(d), d); m.renderOrder = d * 100 + li;
    group.add(m); layers.push({ L, d, mat, clip, texture: t, sway: L.sway ?? 0, m, x0: m.position.x });
  }

  const actors = [];
  const all = [...(sd.actors || []).map((a) => ({ a, kind: 'character' })), ...(sd.props || []).map((a) => ({ a, kind: 'prop' }))];
  for (const [ai, { a, kind }] of all.entries()) actors.push(await buildActor(a, kind, ai, sd, ts, tl, D, tint, group));

  const focus = sd.camera?.focus || [];
  const focusAt = (t) => { if (!focus.length) return null; let p = focus[0]; for (const f of focus) { if (t >= f.t) p = f; } const n = focus[focus.indexOf(p) + 1]; if (!n) return p.depth; const k = clamp01((t - p.t) / 0.6); return p.depth + (n.depth - p.depth) * (k * k * (3 - 2 * k)) * (t >= n.t - 0.6 ? 1 : 0); };
  const inT = ts.in?.type, outT = ts.out?.type;

  function apply(t, frame) {
    for (const s of scenes) s.group.visible = s.group === group;
    tl.seek(t, false);
    let x = cam.x, y = cam.y, zoom = cam.zoom, rot = cam.rot, yaw = cam.yaw, blur = 0;
    const h = sd.camera?.handheld ?? 0;
    if (h) { x += h * 0.006 * (Math.sin(t * 1.3) + 0.6 * Math.sin(t * 2.7 + 1) + 0.3 * Math.sin(t * 5.1 + 2)); y += h * 0.005 * (Math.sin(t * 1.1 + 3) + 0.5 * Math.sin(t * 3.3)); rot += h * 0.5 * Math.sin(t * 0.9 + 1); }
    for (const e of sd.camera?.shake || []) { const k = (t - e.t) / (e.dur ?? 0.4); if (k >= 0 && k < 1) { const a = (e.amp ?? 1) * (1 - k) * 0.012; x += a * (Math.sin(t * 61) + Math.sin(t * 37.3 + 1)) / 2; y += a * (Math.sin(t * 47 + 2) + Math.sin(t * 29.1)) / 2; rot += a * 45 * Math.sin(t * 43); } }
    // motion kicks that make xfade transitions feel physical
    const kin = 1 - clamp01(t / 0.3), kout = ts.tail ? clamp01((t - ts.dur) / ts.tail) : 0;
    if (inT?.startsWith('whip')) { const s = inT.endsWith('left') ? 1 : -1; x += s * 0.3 * kin ** 3; blur += 36 * kin ** 3; }
    if (outT?.startsWith('whip')) { const s = outT.endsWith('left') ? -1 : 1; x += s * 0.3 * kout ** 3; blur += 36 * kout ** 3; }
    if (inT === 'zoom') zoom *= 1 + 0.25 * kin ** 2;
    if (outT === 'zoom') zoom *= 1 + 0.3 * kout ** 2;
    camera.position.set(x * VW, -y * VH, CAMZ / zoom);
    camera.rotation.set(0, yaw * Math.PI / 180, rot * Math.PI / 180);
    camera.fov = cp.vertigo ? 2 * Math.atan(Math.tan((FOV / 2) * Math.PI / 180) * zoom) * 180 / Math.PI : FOV;
    camera.updateProjectionMatrix();
    const fd = focusAt(t);
    for (const l of layers) {
      l.mat.uniforms.shift.value.set(x * 0.55 + (zoom - 1) * 0.0, -y * 0.55);
      l.mat.uniforms.blurMix.value = l.clip ? 0 : fd == null ? (l.L.blur ?? 0) : Math.max(l.L.blur ?? 0, clamp01(Math.abs(l.d - fd) * 0.45));
      if (l.sway) l.m.position.x = l.x0 + Math.sin(t * 0.8 + l.d) * l.sway * 0.01 * VW;
    }
    for (const A of actors) A.apply(t);
    const css = fx.draw(t, { x, y }, frame);
    renderer.domElement.style.filter = `${fx.grade}${blur > 0.5 ? ` blur(${blur.toFixed(1)}px)` : ''}${css}`;
    text.draw(t);
  }
  const clipLayers = layers.filter((l) => l.clip);
  async function applyClips(t) {
    await Promise.all(clipLayers.map(async (l) => {
      const i = clipIndex(l.L, l.clip, t), img = await clipFrame(l.clip, i);
      if (l.texture.image !== img) { l.texture.image = img; l.texture.needsUpdate = true; }
      const next = l.L.loop === false ? Math.min(i + 1, l.clip.frames - 1) : (i + 1) % l.clip.frames;
      clipFrame(l.clip, next).catch(() => {}); // A failed prefetch is retried when the frame is requested.
    }));
  }
  return { id: sd.id, sd, ts, D, group, apply, applyClips, hasClips: clipLayers.length > 0, enter() { fx.setScene(sd, ts); text.setScene(sd, ts); } };
}

async function buildActor(a, kind, ai, sd, ts, tl, D, tint, group) {
  const def = kind === 'prop' ? (P.props || {})[a.prop] : (P.characters || {})[a.character];
  if (!def) throw new Error(`unknown ${kind} "${a.prop || a.character}" in scene ${sd.id}`);
  const d = a.depth ?? 1, k = kz(d);
  const hFrac = (a.height ?? def.height ?? (kind === 'prop' ? 0.15 : 0.4)) * (a.scale ?? 1);
  const worldH = hFrac * VH * k, pxH = Math.min(2048, Math.round(hFrac * H * 1.6));
  const root = new THREE.Group(); const order = d * 100 + 50 + ai;
  const shadow = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, depthWrite: false, opacity: a.shadow === false ? 0 : 0.8 }));
  shadow.renderOrder = order - 0.5;
  const st = { u: a.at?.[0] ?? 0.5, v: a.at?.[1] ?? 0.88, dx: 0, dy: 0, sx: 1, sy: 1, rot: 0, alpha: 1 };
  const drawnFacing = def.facing || 'right';
  const flips = [[0, (a.facing || drawnFacing) === drawnFacing ? 1 : -1]];
  const poses = [[0, a.pose || (kind === 'prop' ? 'src' : Object.keys(def.poses || {})[0])]];
  const acts = a.actions || [];
  let width0 = 1, meshes = {}, rig = null, sprite = null, poseTex = {};
  const mat = () => new THREE.MeshBasicMaterial({ transparent: true, depthWrite: false, toneMapped: false, color: tint });

  if (def.rig && (a.pose === 'rig' || !def.poses)) {
    const R = def.rig, [cw, ch] = R.canvas, s = worldH / ch;
    const toRoot = ([px, py]) => new THREE.Vector3((px - cw / 2) * s, (ch - py) * s, 0);
    const parts = {};
    for (const [pi, part] of R.parts.entries()) {
      const g = new THREE.Group(); const parent = part.parent ? parts[part.parent] : null;
      const piv = toRoot(part.pivot); g.position.copy(parent ? piv.clone().sub(toRoot(parent.def.pivot)) : piv);
      const tx = await tex(part.src, Math.round(Math.max(cw, ch) * pxH / ch));
      const m = new THREE.Mesh(new THREE.PlaneGeometry(cw * s, ch * s), mat()); m.material.map = tx;
      m.position.copy(toRoot([cw / 2, ch / 2]).sub(piv)); m.renderOrder = order + pi * 0.01; g.add(m);
      (parent ? parent.g : root).add(g);
      parts[part.id] = { def: part, g, m, base: tx, talk: part.talk && await tex(part.talk, Math.round(Math.max(cw, ch) * pxH / ch)), blink: part.blink && await tex(part.blink, Math.round(Math.max(cw, ch) * pxH / ch)), p: { rot: 0 } };
    }
    rig = { parts, idle: R.idle || [] }; width0 = cw * s;
  } else {
    const srcs = kind === 'prop' ? { src: def.src } : def.poses;
    const used = new Set([poses[0][1], ...acts.filter((x) => x.do === 'pose').map((x) => x.pose)]);
    for (const p of [...used]) { if (!srcs[p]) throw new Error(`"${a.character || a.prop}" has no pose "${p}" (scene ${sd.id})`); for (const v of [p, p + '_talk', p + '_blink']) if (srcs[v]) poseTex[v] = await tex(srcs[v], pxH); }
    const t0 = poseTex[poses[0][1]];
    sprite = new THREE.Mesh(new THREE.PlaneGeometry(1, 1).translate(0, 0.5, 0), mat()); sprite.material.map = t0; sprite.renderOrder = order;
    root.add(sprite); width0 = worldH * t0.userData.aspect;
  }
  shadow.scale.set(width0 * 0.75, worldH * 0.07, 1);

  // actions -> GSAP tweens on the state proxy (start state is set at t=0 so any seek is exact)
  const init = { ...st }, first = acts[0];
  if (first?.do === 'enter') { const f = first.from || 'left'; if (f === 'left') init.u = -0.35; if (f === 'right') init.u = 1.35; if (f === 'bottom') init.v = 1.6; if (f === 'top') init.v = -0.6; }
  if (first?.do === 'pop') init.sx = init.sy = 0;
  tl.set(st, init, 0);
  for (const x of acts) {
    const p = x.t ?? 0, dur = x.dur, amp = x.amp ?? 1;
    switch (x.do) {
      case 'enter': tl.to(st, { u: a.at?.[0] ?? 0.5, v: a.at?.[1] ?? 0.88, duration: dur ?? 0.55, ease: 'back.out(1.3)' }, p); break;
      case 'exit': { const to = x.to || 'right'; tl.to(st, { ...(to === 'bottom' ? { v: 1.7 } : to === 'top' ? { v: -0.7 } : { u: to === 'left' ? -0.45 : 1.45 }), duration: dur ?? 0.45, ease: 'back.in(1.3)' }, p); break; }
      case 'move': {
        const md = dur ?? 0.8, [ux, vy] = x.to || [st.u, st.v];
        tl.to(st, { u: ux, v: vy, duration: md, ease: x.ease || (x.walk || x.run ? 'none' : 'power2.inOut') }, p);
        if (x.walk || x.run) { const stepT = x.run ? 0.18 : 0.28, steps = Math.max(1, Math.round(md / stepT)); tl.to(st, { dy: x.run ? 0.03 : 0.02, duration: md / steps / 2, ease: 'sine.inOut', yoyo: true, repeat: steps * 2 - 1 }, p); if (x.run) tl.to(st, { rot: 7 * Math.sign(ux - st.u || 1), duration: 0.15, yoyo: true, repeat: 1, repeatDelay: Math.max(0, md - 0.3) }, p); }
        break;
      }
      case 'hop': case 'jump': {
        const up = (x.do === 'jump' ? 0.16 : 0.07) * amp, hd = x.do === 'jump' ? 0.3 : 0.17;
        tl.to(st, { sy: 0.86, sx: 1.08, duration: 0.07, yoyo: true, repeat: 1 }, p);
        tl.to(st, { dy: up, duration: hd, ease: 'power2.out', yoyo: true, repeat: 1 }, p + 0.1);
        tl.to(st, { sy: 0.84, sx: 1.12, duration: 0.07, yoyo: true, repeat: 1 }, p + 0.1 + hd * 2); break;
      }
      case 'squash': tl.to(st, { sy: 1 - 0.2 * amp, sx: 1 + 0.15 * amp, duration: 0.08, yoyo: true, repeat: 1, ease: 'power2.out' }, p); break;
      case 'stretch': tl.to(st, { sy: 1 + 0.18 * amp, sx: 1 - 0.1 * amp, duration: 0.1, yoyo: true, repeat: 1, ease: 'power2.out' }, p); break;
      case 'shake': { const sd2 = dur ?? 0.45; tl.fromTo(st, { dx: -0.012 * amp }, { dx: 0.012 * amp, duration: 0.045, yoyo: true, repeat: Math.round(sd2 / 0.045), ease: 'none', immediateRender: false }, p).set(st, { dx: 0 }, p + sd2 + 0.05); break; }
      case 'nod': tl.to(st, { rot: 5 * amp, duration: 0.14, yoyo: true, repeat: 3, ease: 'sine.inOut' }, p); break;
      case 'sway': tl.to(st, { rot: 3 * amp, duration: 0.6, yoyo: true, repeat: Math.max(1, Math.floor((dur ?? 2.4) / 0.6) - 1), ease: 'sine.inOut' }, p); break;
      case 'pop': tl.to(st, { sx: 1, sy: 1, duration: dur ?? 0.35, ease: 'back.out(2.2)' }, p); break;
      case 'spin': tl.to(st, { rot: `+=${x.deg ?? 360}`, duration: dur ?? 0.5, ease: 'power2.inOut' }, p); break;
      case 'tilt': tl.to(st, { rot: x.deg ?? -10, duration: dur ?? 0.25, ease: 'back.out(2)' }, p); break;
      case 'float': tl.to(st, { dy: 0.02, duration: 0.9, ease: 'sine.inOut', yoyo: true, repeat: Math.max(1, Math.floor((D - p) / 0.9) - 1) }, p); break;
      case 'fade': tl.to(st, { alpha: x.to ?? 0, duration: dur ?? 0.3 }, p); break;
      case 'pose': poses.push([p, x.pose]); break;
      case 'flip': flips.push([p, -flips.at(-1)[1]]); break;
      case 'rig': { const part = rig?.parts[x.part]; if (!part) throw new Error(`rig part "${x.part}" missing (scene ${sd.id})`); tl.to(part.p, { rot: x.rot ?? 15, duration: dur ?? 0.3, ease: x.ease || 'sine.inOut', yoyo: !!(x.yoyo ?? x.repeat), repeat: x.repeat ?? 0 }, p); break; }
      default: throw new Error(`unknown action "${x.do}" (scene ${sd.id})`);
    }
  }
  group.add(root); group.add(shadow);

  const lines = (ts.lines || []).filter((l) => l.speaker === a.character);
  const blinkR = mulberry(hash(sd.id + ':' + ai)); const blinks = []; for (let bt = 0.8 + blinkR() * 2; bt < D; bt += 2.5 + blinkR() * 2.5) blinks.push(bt);
  const stepAt = (list, t) => { let v = list[0][1]; for (const [tt, vv] of list) if (t >= tt) v = vv; return v; };
  const lastChange = (list, t) => { let c = -1; for (const [tt] of list) if (tt > 0 && t >= tt) c = tt; return c; };

  return {
    apply(t) {
      const lc = lastChange(poses, t), since = t - lc, bump = lc >= 0 && since < 0.14 ? 0.07 * (1 - since / 0.14) : 0;
      let env = 0;
      for (const l of lines) if (t >= l.start && t < l.start + l.dur) env = l.env[Math.min(l.env.length - 1, Math.floor((t - l.start) * FPS))] ?? 0;
      const talking = env > 0.28, blinking = blinks.some((b) => t >= b && t < b + 0.12);
      const breathe = 1 + 0.012 * Math.sin(2 * Math.PI * 1.1 * t + ai * 1.7) + 0.015 * env;
      if (sprite) {
        const pose = stepAt(poses, t), name = talking && poseTex[pose + '_talk'] ? pose + '_talk' : blinking && poseTex[pose + '_blink'] ? pose + '_blink' : pose;
        const tx = poseTex[name] || poseTex[pose]; if (sprite.material.map !== tx) sprite.material.map = tx;
        sprite.scale.set(worldH * tx.userData.aspect, worldH, 1);
      } else {
        for (const part of Object.values(rig.parts)) {
          const idle = rig.idle.find((i) => i.part === part.def.id);
          part.g.rotation.z = -((part.p.rot) + (idle ? idle.rot * Math.sin(2 * Math.PI * t / (idle.period || 3) + ai) : 0)) * Math.PI / 180;
          const want = talking && part.talk ? part.talk : blinking && part.blink ? part.blink : part.base;
          if (part.m.material.map !== want) part.m.material.map = want;
        }
      }
      root.scale.set(stepAt(flips, t) * st.sx * (1 - bump * 0.5), st.sy * breathe * (1 + bump), 1);
      root.position.set((st.u - 0.5 + st.dx) * VW * k, (0.5 - st.v + st.dy) * VH * k, d);
      root.rotation.z = -st.rot * Math.PI / 180;
      root.traverse((o) => { if (o.material) o.material.opacity = st.alpha; });
      shadow.position.set((st.u - 0.5 + st.dx) * VW * k, (0.5 - st.v) * VH * k, d - 0.001);
      shadow.material.opacity = (a.shadow === false ? 0 : 0.8) * st.alpha * clamp01(1 - st.dy * 5);
      shadow.scale.x = width0 * 0.75 * st.sx * (1 - Math.min(0.5, st.dy * 3));
    },
  };
}

// ---------- boot ----------
const wanted = RENDER ? [q.get('scene')] : TL.scenes.map((s) => s.id);
const scenes = [];
for (const ts of TL.scenes) {
  if (!wanted.includes(ts.id)) continue;
  const g = new THREE.Group(); g.visible = false; world.add(g);
  scenes.push(await buildScene(P.scenes.find((s) => s.id === ts.id), ts, g));
}
if (!scenes.length) throw new Error('no scene to render: ' + q.get('scene'));
let current = null;
function show(s) { if (current !== s) { current = s; s.enter(); } }
window.__duration = RENDER ? scenes[0].D : TL.duration;
window.__fps = FPS;
let seekQueue = Promise.resolve();
window.__seek = (t) => {
  const T = RENDER ? t : ((t % TL.duration) + TL.duration) % TL.duration;
  const s = RENDER ? scenes[0] : scenes.find((x) => T >= x.ts.start && T < x.ts.start + x.ts.dur) || scenes.at(-1);
  const local = RENDER ? T : T - s.ts.start;
  const draw = () => { show(s); s.apply(local, Math.round(T * FPS)); renderer.render(world, camera); };
  if (!scenes.some((x) => x.hasClips)) { draw(); return Promise.resolve(); }
  const pending = seekQueue.then(async () => { await s.applyClips(local); draw(); });
  seekQueue = pending.catch(() => {});
  return pending;
};
await window.__seek(0);
window.__ready = true;

// The HyperFrames wrapper awaits each scene-local seek, including decoded clip frames.
if (RENDER && q.has('hyperframes')) {
  // The initial draw exposes scene text, so wait for its fonts before announcing boot.
  await document.fonts.ready;
  await window.__seek(0);
  window.addEventListener('message', async (event) => {
    if (event.source !== window.parent || event.data?.type !== 'cvp:seek' || !event.ports[0]) return;
    const port = event.ports[0];
    try {
      if (!Number.isFinite(event.data.time)) throw new Error('Invalid scene time');
      await window.__seek(event.data.time);
      port.postMessage({ ok: true });
    } catch (error) {
      port.postMessage({ error: String(error) });
    } finally { port.close(); }
  });
  window.parent.postMessage({ type: 'cvp:ready' }, '*');
}

if (!RENDER) {
  const t0 = performance.now();
  let seeking = false;
  const loop = () => {
    const T = ((performance.now() - t0) / 1000) % TL.duration;
    if (!seeking) {
      seeking = true;
      window.__seek(T).catch(console.error).finally(() => { seeking = false; });
    }
    requestAnimationFrame(loop);
  };
  requestAnimationFrame(loop);
}
