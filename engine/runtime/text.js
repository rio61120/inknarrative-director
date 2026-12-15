// Animated typography and burned-in captions (DOM, deterministic per frame).
const clamp01 = (x) => Math.max(0, Math.min(1, x));
const backOut = (x, s = 1.7) => 1 + (s + 1) * (x - 1) ** 3 + s * (x - 1) ** 2;
const outCubic = (x) => 1 - (1 - x) ** 3;
const esc = (s) => String(s).replace(/[&<>]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;' })[c]);

export async function loadFonts(style = {}) {
  const fams = {};
  for (const [role, def] of Object.entries({ display: 'google:Be Vietnam Pro', caption: 'google:Be Vietnam Pro', ...(style.fonts || {}) })) {
    if (def.startsWith('google:')) {
      const fam = def.slice(7);
      const link = document.createElement('link');
      link.rel = 'stylesheet';
      link.href = `https://fonts.googleapis.com/css2?family=${encodeURIComponent(fam)}:ital,wght@0,400;0,700;0,800;0,900;1,700&display=block`;
      document.head.append(link);
      await new Promise((r) => { link.onload = link.onerror = r; setTimeout(r, 4000); });
      fams[role] = fam;
    } else {
      const fam = 'pkg-' + role;
      try { const f = new FontFace(fam, `url(/pkg/${def})`); await f.load(); document.fonts.add(f); fams[role] = fam; } catch { fams[role] = 'Arial Black'; }
    }
    // Hidden text is not loaded on demand fast enough for frame capture; request the glyphs now.
    await Promise.race([document.fonts.load(`900 64px "${fams[role]}"`, 'Aa ẮẰẲẴẶ đ 0123'), new Promise((r) => setTimeout(r, 4000))]);
  }
  return fams;
}

export function makeText({ root, W, H, style = {}, fonts, safe = 'social', captionsOn = true }) {
  const U = Math.min(W, H) / 1080, portrait = H > W;
  const SIZES = { s: 46, m: 66, l: 92, xl: 124 };
  const cap = { color: '#FFFFFF', stroke: '#111111', highlight: '#FFD23F', position: 'bottom', case: 'as_is', ...(style.caption || {}) };
  const yOf = (at) => Array.isArray(at) ? at[1] : { top: portrait ? 0.15 : 0.12, center: 0.45, bottom: safe === 'social' ? 0.7 : 0.8 }[at || 'center'];
  let items = [], caps = [];

  function el(cls, html, css) { const e = document.createElement('div'); e.className = cls; e.innerHTML = html; Object.assign(e.style, css); e.style.display = 'none'; root.append(e); return e; }

  function setScene(sd, ts) {
    root.replaceChildren();
    items = (sd.text || []).map((x) => {
      const size = (SIZES[x.size] || (x.style === 'label' || x.style === 'lower_third' ? SIZES.s : x.style === 'title' || x.style === 'stamp' ? SIZES.l : SIZES.m)) * U;
      const css = {
        fontFamily: `"${fonts.display}", "Arial Black", sans-serif`, fontWeight: x.style === 'quote' ? 700 : 900, fontStyle: x.style === 'quote' ? 'italic' : 'normal',
        fontSize: size + 'px', color: x.color || '#FFF8EC', webkitTextStroke: `${Math.max(4, size * 0.13)}px ${x.stroke || '#141010'}`,
        top: `calc(${yOf(x.at) * 100}% - ${size * 0.55}px)`, padding: `0 ${W * 0.07}px`, textShadow: `0 ${size * 0.08}px 0 rgba(0,0,0,.35)`,
      };
      if (Array.isArray(x.at)) { css.left = `${(x.at[0] - 0.5) * 100}%`; css.right = `${(0.5 - x.at[0]) * 100}%`; }
      const words = String(x.style === 'counter' ? '' : x.text).split(/(\s+)/);
      const html = x.style === 'label' ? `<span class="pill" style="background:${x.bg || '#111'};-webkit-text-stroke:0">${esc(x.text)}</span>`
        : x.style === 'lower_third' ? `<span class="pill" style="background:${x.bg || 'rgba(10,10,14,.82)'};-webkit-text-stroke:0;border-left:${10 * U}px solid ${cap.highlight}">${esc(x.text)}</span>`
        : words.map((w) => `<span class="w">${esc(w)}</span>`).join('');
      if (x.style === 'lower_third') { css.textAlign = 'left'; css.padding = `0 ${W * 0.06}px`; }
      const e = el('t', html, css);
      return { x, e, t0: x.t ?? 0, t1: (x.t ?? 0) + (x.dur ?? 1.6), words: [...e.querySelectorAll('.w')] };
    });
    caps = [];
    if (captionsOn) for (const line of ts.lines || []) {
      if (line.caption === false) continue;
      for (const c of line.cues) {
        const text = cap.case === 'upper' ? c.text.toUpperCase() : c.text;
        const size = (portrait ? 60 : 50) * U;
        const html = esc(text).replace(/\*([^*]+)\*/g, `<em style="color:${cap.highlight}">$1</em>`);
        const y = cap.position === 'center' ? 0.5 : cap.position === 'lower_third' ? 0.66 : (safe === 'social' && portrait ? 0.76 : 0.86);
        const e = el('cap', html, { fontFamily: `"${fonts.caption}", sans-serif`, fontWeight: 800, fontSize: size + 'px', color: cap.color,
          webkitTextStroke: `${size * 0.16}px ${cap.stroke}`, bottom: `${(1 - y) * 100}%`, textShadow: `0 ${size * 0.06}px ${size * 0.1}px rgba(0,0,0,.45)` });
        caps.push({ e, t0: line.start + c.t0, t1: line.start + c.t1 });
      }
    }
  }

  function draw(t) {
    for (const it of items) {
      const { x, e, t0, t1 } = it, on = t >= t0 && t < t1;
      e.style.display = on ? 'block' : 'none';
      if (!on) continue;
      const lt = t - t0, d = t1 - t0, out = clamp01((t1 - t) / 0.22);
      let tf = '', op = out, extra = '';
      switch (x.style) {
        case 'title': { const k = outCubic(clamp01(lt / 0.7)); tf = `translateY(${(1 - k) * 40 * U}px) scale(${0.94 + 0.06 * k})`; op *= k; e.style.letterSpacing = `${(1 - k) * 0.35}em`; extra = `blur(${(1 - k) * 8}px)`; break; }
        case 'stamp': { const k = clamp01(lt / 0.13), sh = lt > 0.13 && lt < 0.4 ? Math.sin(lt * 90) * 6 * U * (0.4 - lt) / 0.27 : 0; tf = `translateX(${sh}px) scale(${2.3 - 1.3 * outCubic(k)}) rotate(${-6 + 3 * k}deg)`; op *= clamp01(lt / 0.05); break; }
        case 'kinetic': { const n = it.words.length, step = Math.min(0.35, (d * 0.6) / Math.max(1, n)); it.words.forEach((w, i) => { const k = clamp01((lt - i * step) / 0.16); w.style.opacity = k > 0 ? 1 : 0; w.style.transform = `scale(${k > 0 ? backOut(k, 2.4) : 0})`; }); break; }
        case 'typewriter': { const all = String(x.text), n = Math.floor(all.length * clamp01(lt / Math.max(0.3, d * 0.6))); e.innerHTML = esc(all.slice(0, n)) + (Math.floor(lt * 2.5) % 2 && n < all.length + 1 ? '▍' : ''); break; }
        case 'counter': { const k = outCubic(clamp01(lt / Math.max(0.3, d * 0.7))), v = (x.from ?? 0) + ((x.to ?? 100) - (x.from ?? 0)) * k; e.textContent = (x.prefix || '') + (Number.isInteger(x.to ?? 100) ? Math.round(v).toLocaleString() : v.toFixed(1)) + (x.suffix || ''); tf = `scale(${1 + 0.06 * Math.sin(k * Math.PI)})`; break; }
        case 'lower_third': case 'label': { const k = outCubic(clamp01(lt / 0.35)); tf = `translateX(${(1 - k) * -W * 0.4}px)`; op *= k; break; }
        case 'quote': case 'subtitle': default: { const k = outCubic(clamp01(lt / 0.4)); tf = `translateY(${(1 - k) * 24 * U}px)`; op *= k; }
      }
      e.style.transform = tf; e.style.opacity = op; e.style.filter = extra || 'none';
    }
    for (const c of caps) {
      const on = t >= c.t0 && t < c.t1;
      c.e.style.display = on ? 'block' : 'none';
      if (on) { const k = clamp01((t - c.t0) / 0.09); c.e.style.transform = `scale(${0.92 + 0.08 * backOut(k)})`; c.e.style.opacity = k; }
    }
  }
  return { setScene, draw };
}
