// Small canvas charts in the page's own style: thin marks, recessive axes,
// numeric ticks, gaps in wavenumber data never bridged.
export const C = {
  text: '#efefef', text2: '#9c9c9c', text3: '#6e6e6e', grid: '#262626', axis: '#3a3a3a',
  s: ['#338ced', '#e76624', '#00a888'], other: '#8a8a8a', unlab: '#3a3a3a',
};

export function niceTicks(lo, hi, n = 5) {
  const span = hi - lo || 1;
  const step0 = span / n, mag = 10 ** Math.floor(Math.log10(step0));
  const step = [1, 2, 2.5, 5, 10].map(m => m * mag).find(s => span / s <= n) || mag * 10;
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9 * span; v += step) out.push(+v.toFixed(10));
  return out;
}
export const fmt = v => (Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 10 ? v.toFixed(1)
  : Math.abs(v) >= 1 ? v.toFixed(2) : Math.abs(v) >= 0.01 ? v.toFixed(3) : v === 0 ? '0' : v.toExponential(1));

export class Plot {
  constructor(host, { pad = [28, 14, 34, 52], xlabel = '', ylabel = '', xrev = false } = {}) {
    this.host = host; this.pad = pad; this.xlabel = xlabel; this.ylabel = ylabel; this.xrev = xrev;
    this.cv = document.createElement('canvas'); host.appendChild(this.cv);
    this.ctx = this.cv.getContext('2d');
    this.draw = () => {};
    new ResizeObserver(() => this.render()).observe(host);
  }
  size() {
    const r = this.host.getBoundingClientRect(), d = devicePixelRatio || 1;
    if (this.cv.width !== Math.round(r.width * d) || this.cv.height !== Math.round(r.height * d)) {
      this.cv.width = Math.round(r.width * d); this.cv.height = Math.round(r.height * d);
    }
    this.w = r.width; this.h = r.height; this.ctx.setTransform(d, 0, 0, d, 0, 0);
  }
  setDomain(x0, x1, y0, y1) { this.x0 = x0; this.x1 = x1; this.y0 = y0; this.y1 = y1; }
  X(v) { const [t, r, b, l] = this.pad; const f = (v - this.x0) / (this.x1 - this.x0); return l + (this.xrev ? 1 - f : f) * (this.w - l - r); }
  Y(v) { const [t, r, b] = this.pad; return t + (1 - (v - this.y0) / (this.y1 - this.y0)) * (this.h - t - b); }
  invX(px) { const [t, r, b, l] = this.pad; let f = (px - l) / (this.w - l - r); if (this.xrev) f = 1 - f; return this.x0 + f * (this.x1 - this.x0); }
  render() { this.size(); this.ctx.clearRect(0, 0, this.w, this.h); if (this.x0 !== undefined) this.draw(this); }
  axes({ xticks, yticks, xfmt = fmt, yfmt = fmt, grid = true } = {}) {
    const g = this.ctx, [t, r, b, l] = this.pad;
    g.font = '11px system-ui'; g.lineWidth = 1;
    const yt = yticks || niceTicks(this.y0, this.y1, Math.max(2, Math.floor((this.h - t - b) / 40)));
    const xt = xticks || niceTicks(Math.min(this.x0, this.x1), Math.max(this.x0, this.x1), Math.max(2, Math.floor((this.w - l - r) / 70)));
    g.fillStyle = C.text3; g.textAlign = 'right'; g.textBaseline = 'middle';
    for (const v of yt) {
      const y = Math.round(this.Y(v)) + .5;
      if (grid) { g.strokeStyle = C.grid; g.beginPath(); g.moveTo(l, y); g.lineTo(this.w - r, y); g.stroke(); }
      g.fillText(yfmt(v), l - 6, y);
    }
    g.textAlign = 'center'; g.textBaseline = 'top';
    for (const v of xt) { const x = this.X(v); g.fillText(xfmt(v), x, this.h - b + 6); }
    g.strokeStyle = C.axis; g.beginPath(); g.moveTo(l, this.h - b + .5); g.lineTo(this.w - r, this.h - b + .5); g.stroke();
    g.fillStyle = C.text2;
    if (this.xlabel) { g.textAlign = 'right'; g.fillText(this.xlabel, this.w - r, this.h - 13); }
    if (this.ylabel) { g.textAlign = 'left'; g.textBaseline = 'bottom'; g.fillText(this.ylabel, 8, t - 10); }
  }
  // break the path wherever the x spacing jumps (cut regions)
  segs(xs) {
    const d = []; for (let i = 1; i < xs.length; i++) d.push(Math.abs(xs[i] - xs[i - 1]));
    const med = [...d].sort((a, b) => a - b)[d.length >> 1] || 1;
    const out = []; let s = 0;
    for (let i = 1; i <= xs.length; i++) if (i === xs.length || Math.abs(xs[i] - xs[i - 1]) > 3 * med) { out.push([s, i]); s = i; }
    return out;
  }
  line(xs, ys, color, width = 1.5, dash = null, alpha = 1) {
    const g = this.ctx; g.save(); g.strokeStyle = color; g.lineWidth = width; g.globalAlpha = alpha; g.lineJoin = 'round';
    { const [t, r, b, l] = this.pad; g.beginPath(); g.rect(l, t - 2, this.w - l - r, this.h - t - b + 4); g.clip(); }
    if (dash) g.setLineDash(dash);
    for (const [a, b] of this.segs(xs)) {
      g.beginPath();
      for (let i = a; i < b; i++) { const x = this.X(xs[i]), y = this.Y(ys[i]); i === a ? g.moveTo(x, y) : g.lineTo(x, y); }
      g.stroke();
    }
    g.restore();
  }
  band(xs, lo, hi, color, alpha = 0.18) {
    const g = this.ctx; g.save(); g.fillStyle = color; g.globalAlpha = alpha;
    for (const [a, b] of this.segs(xs)) {
      g.beginPath();
      for (let i = a; i < b; i++) { const x = this.X(xs[i]); i === a ? g.moveTo(x, this.Y(hi[i])) : g.lineTo(x, this.Y(hi[i])); }
      for (let i = b - 1; i >= a; i--) g.lineTo(this.X(xs[i]), this.Y(lo[i]));
      g.closePath(); g.fill();
    }
    g.restore();
  }
  vline(x, color = C.text2, label = '', dash = [3, 3]) {
    const g = this.ctx, [t, , b] = this.pad, px = Math.round(this.X(x)) + .5;
    g.save(); g.strokeStyle = color; g.setLineDash(dash); g.beginPath(); g.moveTo(px, t); g.lineTo(px, this.h - b); g.stroke();
    if (label) { g.setLineDash([]); g.fillStyle = color; g.font = '11px system-ui'; g.textAlign = 'left'; g.textBaseline = 'top'; g.fillText(label, px + 4, t); }
    g.restore();
  }
  shade(x0, x1, label = '') {
    const g = this.ctx, [t, , b] = this.pad, a = this.X(x0), c = this.X(x1);
    g.save(); g.fillStyle = '#ffffff'; g.globalAlpha = 0.04; g.fillRect(Math.min(a, c), t, Math.abs(c - a), this.h - t - b);
    if (label) { g.globalAlpha = 1; g.fillStyle = C.text3; g.font = '11px system-ui'; g.textAlign = 'center'; g.textBaseline = 'bottom'; g.fillText(label, (a + c) / 2, this.h - b - 4); }
    g.restore();
  }
  dot(x, y, r, fill, stroke = null) {
    const g = this.ctx; g.beginPath(); g.arc(this.X(x), this.Y(y), r, 0, 2 * Math.PI);
    if (fill) { g.fillStyle = fill; g.fill(); }
    if (stroke) { g.strokeStyle = stroke; g.lineWidth = 1.2; g.stroke(); }
  }
  text(s, x, y, color = C.text2, align = 'left', base = 'middle') {
    const g = this.ctx; g.fillStyle = color; g.font = '11px system-ui'; g.textAlign = align; g.textBaseline = base; g.fillText(s, x, y);
  }
}

// plain-language names for the bands people ask about
const BANDS = [
  [1600, 1700, 'Amide I (protein backbone)'], [1500, 1580, 'Amide II (protein)'], [1720, 1760, 'ester C=O (lipid, or wax)'],
  [1440, 1480, 'CH₂ bend (wax and lipid)'], [1360, 1385, 'CH₃ bend (wax)'], [1385, 1420, 'COO⁻ (amino acids)'],
  [1300, 1360, 'collagen side chains'], [1200, 1300, 'Amide III, phosphate (DNA)'], [1140, 1200, 'collagen, carbohydrate'],
  [1060, 1140, 'phosphate (DNA), carbohydrate'], [1000, 1060, 'glycogen, collagen'], [940, 1000, 'nucleic acid, collagen'],
];
export function bandName(wn) { const b = BANDS.find(([a, c]) => wn >= a && wn <= c); return b ? b[2] : ''; }

export function tip(html, ev) {
  const t = document.getElementById('tip');
  if (!html) { t.hidden = true; return; }
  t.innerHTML = html; t.hidden = false;
  const x = Math.min(ev.clientX + 14, innerWidth - t.offsetWidth - 8), y = Math.min(ev.clientY + 14, innerHeight - t.offsetHeight - 8);
  t.style.left = x + 'px'; t.style.top = y + 'px';
}

export function el(tag, attrs = {}, ...kids) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === 'class') e.className = v; else if (k === 'html') e.innerHTML = v; else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else if (k === 'style') e.style.cssText = v; else e.setAttribute(k, v);
  }
  for (const k of kids) if (k != null) e.append(k);
  return e;
}

export function seg(label, options, current, onPick) {
  const w = el('span', { class: 'seg' }, el('span', {}, label));
  const links = options.map(([key, name]) => {
    const a = el('a', { onclick: () => { links.forEach(l => l.classList.remove('on')); a.classList.add('on'); onPick(key); } }, name);
    if (key === current) a.classList.add('on');
    w.append(a); return a;
  });
  return w;
}

export const pct = v => (v == null ? 'n/a' : Math.round(v * 100) + '%');
export const hexRgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255);

// single-hue sequential ramp for the dark surface (dark -> light)
const SEQ = ['#0e3d7e', '#1757ac', '#2370cd', '#338ced', '#6aabf1', '#9dc8f7', '#cce3fd'];
export function seq(v) {
  const x = Math.max(0, Math.min(1, v)) * (SEQ.length - 1), i = Math.min(SEQ.length - 2, Math.floor(x)), f = x - i;
  const a = hexRgb(SEQ[i]), b = hexRgb(SEQ[i + 1]);
  return a.map((u, k) => u * (1 - f) + b[k] * f);
}
export const SEQ_CSS = `linear-gradient(90deg, ${SEQ.join(',')})`;
// diverging blue <-> grey <-> red for signed quantities
export function div(v) {
  const t = Math.max(-1, Math.min(1, v)), g = [0.22, 0.22, 0.22];
  const end = t < 0 ? hexRgb('#338ced') : hexRgb('#eb6263');
  const f = Math.abs(t);
  return g.map((u, k) => u * (1 - f) + end[k] * f);
}
