// Perceptually ordered colormaps. Stops sampled from matplotlib's viridis and a
// blue-white-red diverging map; categorical = Okabe-Ito (colour-blind safe).
const VIRIDIS = [[68,1,84],[72,40,120],[62,74,137],[49,104,142],[38,130,142],[31,158,137],[53,183,121],[110,206,88],[181,222,43],[253,231,37]];
const DIVERGING = [[33,102,172],[67,147,195],[146,197,222],[209,229,240],[247,247,247],[253,219,199],[244,165,130],[214,96,77],[178,24,43]];
const MAGMA = [[0,0,4],[28,16,68],[79,18,123],[129,37,129],[181,54,122],[229,80,100],[251,135,97],[254,194,135],[252,253,191]];
export const CATEGORICAL = [[0,114,178],[230,159,0],[0,158,115],[204,121,167],[86,180,233],[213,94,0],[240,228,66],[120,94,240],[100,100,100],[160,82,45],[0,0,0],[255,105,180]];
const ERR = [[214,218,224],[120,94,240],[230,159,0],[213,62,79],[240,200,40],[86,180,233],[29,35,48]];
const FLIP = [[214,218,224],[213,62,79]];

function lut(stops) {
  const out = new Uint8Array(256 * 3);
  for (let i = 0; i < 256; i++) {
    const t = i / 255 * (stops.length - 1), k = Math.min(Math.floor(t), stops.length - 2), f = t - k;
    for (let c = 0; c < 3; c++) out[i * 3 + c] = Math.round(stops[k][c] * (1 - f) + stops[k + 1][c] * f);
  }
  return out;
}
export const LUTS = { viridis: lut(VIRIDIS), magma: lut(MAGMA), diverging: lut(DIVERGING) };

const CATEGORICAL_LAYERS = /^(label|model_pred|ab_class_flip|scatter_flip|error_cause)$/;
const DIVERGING_LAYERS = /^(ab_delta_|amide1_shift|emsc_dispersive|emsc_mie\d|emsc_poly|emsc_baseline$)/;

export function kindOf(name) {
  if (CATEGORICAL_LAYERS.test(name)) return 'categorical';
  if (DIVERGING_LAYERS.test(name)) return 'diverging';
  return 'sequential';
}

// Robust range: 1st-99th percentile of finite values (symmetric for diverging).
export function range(v, kind, lo = 1, hi = 99) {
  const f = [];
  const step = Math.max(1, Math.floor(v.length / 20000));
  for (let i = 0; i < v.length; i += step) if (Number.isFinite(v[i])) f.push(v[i]);
  if (!f.length) return [0, 1];
  f.sort((a, b) => a - b);
  const q = p => f[Math.min(f.length - 1, Math.max(0, Math.round(p / 100 * (f.length - 1))))];
  let a = q(lo), b = q(hi);
  if (kind === 'diverging') { const m = Math.max(Math.abs(a), Math.abs(b)) || 1; a = -m; b = m; }
  if (a === b) b = a + 1;
  return [a, b];
}

// Returns Uint8Array RGBA per value.
export function colorize(v, name, cmap, rng) {
  const kind = kindOf(name);
  const out = new Uint8Array(v.length * 4);
  if (kind === 'categorical') {
    for (let i = 0; i < v.length; i++) {
      const x = v[i];
      if (!Number.isFinite(x) || x < 0) { out.set([205, 209, 216, 255], i * 4); continue; }
      const pal = name === 'error_cause' ? ERR : (name === 'scatter_flip' || name === 'ab_class_flip') ? FLIP : CATEGORICAL;
      const c = pal[Math.round(x) % pal.length];
      out[i*4] = c[0]; out[i*4+1] = c[1]; out[i*4+2] = c[2]; out[i*4+3] = 255;
    }
    return out;
  }
  const L = LUTS[kind === 'diverging' ? 'diverging' : cmap] || LUTS.viridis;
  const [a, b] = rng;
  const s = 255 / (b - a);
  for (let i = 0; i < v.length; i++) {
    const x = v[i];
    if (!Number.isFinite(x)) { out.set([205, 209, 216, 255], i * 4); continue; }
    const k = Math.max(0, Math.min(255, Math.round((x - a) * s))) * 3;
    out[i*4] = L[k]; out[i*4+1] = L[k+1]; out[i*4+2] = L[k+2]; out[i*4+3] = 255;
  }
  return out;
}

export function legend(el, name, cmap, rng, labelNames = []) {
  el.innerHTML = '';
  const kind = kindOf(name);
  if (kind === 'categorical') {
    const names = (name === 'ab_class_flip' || name === 'scatter_flip') ? ['same', 'flipped'] : labelNames;
    const pal = name === 'error_cause' ? ERR : (name === 'scatter_flip' || name === 'ab_class_flip') ? FLIP : CATEGORICAL;
    names.forEach((n, i) => {
      const s = document.createElement('span');
      const c = pal[i % pal.length];
      s.innerHTML = `<span class="chip" style="background:rgb(${c})"></span>${n}`;
      el.appendChild(s);
    });
    return;
  }
  const L = LUTS[kind === 'diverging' ? 'diverging' : cmap] || LUTS.viridis;
  const cv = document.createElement('canvas'); cv.width = 256; cv.height = 1;
  const ctx = cv.getContext('2d'); const im = ctx.createImageData(256, 1);
  for (let i = 0; i < 256; i++) { im.data.set([L[i*3], L[i*3+1], L[i*3+2], 255], i * 4); }
  ctx.putImageData(im, 0, 0);
  const fmt = x => Math.abs(x) >= 1000 || (Math.abs(x) < 0.01 && x !== 0) ? x.toExponential(1) : x.toPrecision(3);
  const a = document.createElement('span'); a.textContent = fmt(rng[0]);
  const b = document.createElement('span'); b.textContent = fmt(rng[1]);
  el.append(a, cv, b);
}
