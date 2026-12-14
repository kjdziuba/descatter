// Scene 1: the same pixels after each processing step, in 3D.
import { Cloud } from './cloud.js';
import { Plot, C, el, seg, tip, pct, hexRgb, seq, SEQ_CSS, fmt, bandName } from './plot.js';

const YLAB = ['absorbance', 'absorbance', 'relative to the average spectrum', 'second derivative, unit length'];

export async function mount(root, base, man) {
  const d = await (await fetch(base + 'steps.json')).json();
  const bin = await (await fetch(base + 'steps.bin')).arrayBuffer();
  const S = d.steps, P = d.points, n = P.label.length, cubes = d.cubes;
  const spectra = S.map(s => ({ q: new Int16Array(bin, s.spectra.offset, s.spectra.n * s.spectra.b), ...s.spectra }));
  const classes = man.classes, slides = man.slides;

  root.style.gridTemplateRows = 'auto auto auto 1fr auto';
  const head = el('div', { class: 'headline' }), sub = el('div', { class: 'sub' });
  sub.textContent = `Each dot is one pixel: ${n.toLocaleString()} sampled from ${cubes.length} cores on ${slides.length} slides. ` +
    'The three axes are the three strongest patterns of variation at this step, turned to line up with the step before, ' +
    'so any motion you see is what the step did. Drag to rotate. Hover a dot for its spectrum. Drag a box on the image to find those pixels in the cloud.';
  const controls = el('div', { class: 'controls' });
  const legend = el('div', { class: 'legend' });
  const main = el('div', { style: 'display:grid;grid-template-columns:1fr 420px;min-height:0;border-top:1px solid #2a2a2a' });
  const left = el('div', { class: 'panel' }), right = el('div', { class: 'panel side', style: 'grid-template-rows:auto minmax(0,1fr);overflow:hidden' });
  main.append(left, right);
  const timeline = el('div', { class: 'timeline' });
  root.append(head, sub, controls, main, timeline);

  // ---- 3D cloud
  const cloud = new Cloud(left, n, { onHover: (i, e) => hoverPoint(i, e) });
  left.append(el('div', { class: 'ptitle' }, 'Pixels in the space of the three main patterns'));

  // ---- map
  let mapCube = 0;
  const mapBox = el('div', { class: 'mapwrap', style: 'padding:30px 14px 4px' });
  const mapTitle = el('div', { class: 'ptitle' });
  const mapCv = el('canvas'); mapBox.append(mapTitle, mapCv);
  const cubePick = el('div', { class: 'note' });
  const chartBox = el('div', { class: 'chart', style: 'min-height:200px' });
  const chartTitle = el('div', { class: 'ptitle' });
  chartBox.append(chartTitle);
  right.append(el('div', {}, mapBox, cubePick), chartBox);
  const plot = new Plot(chartBox, { xlabel: 'wavenumber, cm⁻¹', xrev: true, pad: [56, 14, 34, 52] });

  // ---- state
  let step = 0, colourBy = 'class', sel = null, hovered = -1, anim = null;
  const scatAbs = P.scatter.map(Math.abs), scat95 = [...scatAbs].sort((a, b) => a - b)[Math.floor(n * 0.95)] || 1;

  function pointColour(i) {
    if (colourBy === 'class') { const k = P.label[i]; return k < 0 ? hexRgb(C.unlab) : hexRgb(classes[k].colour); }
    if (colourBy === 'slide') return P.slide[i] < 3 ? hexRgb(C.s[P.slide[i]]) : hexRgb(C.other);
    if (colourBy === 'edge') return seq(1 - Math.min(P.edge[i], 8) / 8);
    return seq(scatAbs[i] / scat95);
  }
  function restyle() {
    const col = new Float32Array(n * 3), sz = new Float32Array(n), al = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      const c = pointColour(i); col.set(c, 3 * i);
      const unl = colourBy === 'class' && P.label[i] < 0;
      const inSel = !sel || sel.has(i);
      sz[i] = inSel && sel ? 9 : unl ? 4.5 : 6.5;
      al[i] = !inSel ? 0.06 : unl ? 0.45 : 0.9;
    }
    cloud.setStyle(col, sz, al);
    drawLegend(); drawMap();
  }
  function drawLegend() {
    legend.innerHTML = '';
    if (colourBy === 'class') {
      classes.slice(0, 3).forEach(c => legend.append(el('span', {}, el('i', { style: `background:${c.colour}` }), c.name)));
      if (classes.length > 3) legend.append(el('span', {}, el('i', { style: `background:${C.other}` }), `${classes.length - 3} other classes`));
      legend.append(el('span', {}, el('i', { style: `background:${C.unlab}` }), 'not annotated'));
    } else if (colourBy === 'slide') {
      slides.forEach((s, k) => legend.append(el('span', {}, el('i', { style: `background:${k < 3 ? C.s[k] : C.other}` }), s)));
    } else if (colourBy === 'edge') {
      legend.append(el('span', {}, 'at the edge', el('span', { class: 'ramp', style: `background:${SEQ_CSS};transform:scaleX(-1)` }), '8+ pixels inside'));
    } else {
      legend.append(el('span', {}, 'none', el('span', { class: 'ramp', style: `background:${SEQ_CSS}` }), `strong (size of the scatter-shaped term, ${fmt(scat95)} = top 5%)`));
    }
  }
  controls.append(seg('Colour by', [['class', 'tissue class'], ['slide', 'slide'], ['edge', 'distance to edge'], ['scatter', 'scatter strength']],
    colourBy, k => { colourBy = k; restyle(); }), legend,
    seg('', [['spin', 'turn slowly']], null, () => { cloud.spin = !cloud.spin; }));

  // ---- map drawing and brushing
  const imgCache = {};
  function cubeImg(c) {
    if (!imgCache[c.id]) { const im = new Image(); im.src = c.amide; im.onload = () => drawMap(); imgCache[c.id] = im; }
    return imgCache[c.id];
  }
  let drag = null;
  function drawMap() {
    const c = cubes[mapCube];
    const scale = Math.max(0.5, Math.min((right.clientWidth - 28) / c.W, (right.clientHeight * 0.5 - 40) / c.H));
    mapCv.width = c.W; mapCv.height = c.H;
    mapCv.style.width = Math.round(c.W * scale) + 'px'; mapCv.style.height = Math.round(c.H * scale) + 'px';
    const g = mapCv.getContext('2d');
    g.fillStyle = '#0f0f0f'; g.fillRect(0, 0, c.W, c.H);
    const im = cubeImg(c); if (im.complete) g.drawImage(im, 0, 0);
    const id = g.getImageData(0, 0, c.W, c.H);
    const sc95 = scat95;
    for (let j = 0; j < c.flat.length; j++) {
      const f = c.flat[j], k = c.label[j];
      let rgb = null, a = 0.85;
      if (colourBy === 'class') { if (k >= 0) rgb = hexRgb(classes[k].colour); }
      else if (colourBy === 'slide') { const s = slides.indexOf(c.slide); rgb = hexRgb(s < 3 ? C.s[s] : C.other); a = 0.35; }
      else if (colourBy === 'edge') rgb = seq(1 - Math.min(c.edge[j], 8) / 8);
      else rgb = seq(Math.abs(c.scatter[j]) / sc95);
      if (!rgb) continue;
      const o = 4 * f;
      for (let q = 0; q < 3; q++) id.data[o + q] = id.data[o + q] * (1 - a) + rgb[q] * 255 * a;
    }
    g.putImageData(id, 0, 0);
    if (drag) { g.strokeStyle = '#ffffff'; g.lineWidth = 1 / scale * 1.5; g.strokeRect(drag.x0, drag.y0, drag.x1 - drag.x0, drag.y1 - drag.y0); }
    if (hovered >= 0 && P.cube[hovered] === mapCube) {
      const f = P.flat[hovered], y = Math.floor(f / c.W), x = f % c.W;
      g.strokeStyle = '#ffffff'; g.lineWidth = 1 / scale * 1.5;
      g.beginPath(); g.moveTo(x + .5, 0); g.lineTo(x + .5, y - 2); g.moveTo(x + .5, y + 3); g.lineTo(x + .5, c.H);
      g.moveTo(0, y + .5); g.lineTo(x - 2, y + .5); g.moveTo(x + 3, y + .5); g.lineTo(c.W, y + .5); g.stroke();
    }
    mapTitle.innerHTML = `<b>${c.id.split(':').pop()}</b> · ${c.slide} · grey = Amide I height${sel ? ` · ${sel.size} pixels selected` : ''}`;
  }
  const toPix = e => { const r = mapCv.getBoundingClientRect(), c = cubes[mapCube]; return [(e.clientX - r.left) / r.width * c.W, (e.clientY - r.top) / r.height * c.H]; };
  mapCv.addEventListener('pointerdown', e => { const [x, y] = toPix(e); drag = { x0: x, y0: y, x1: x, y1: y }; mapCv.setPointerCapture(e.pointerId); });
  mapCv.addEventListener('pointermove', e => {
    if (!drag) return; const [x, y] = toPix(e); drag.x1 = x; drag.y1 = y; drawMap();
  });
  mapCv.addEventListener('pointerup', () => {
    if (!drag) return;
    const c = cubes[mapCube], x0 = Math.min(drag.x0, drag.x1), x1 = Math.max(drag.x0, drag.x1), y0 = Math.min(drag.y0, drag.y1), y1 = Math.max(drag.y0, drag.y1);
    if (x1 - x0 < 1.5 && y1 - y0 < 1.5) sel = null;
    else {
      sel = new Set();
      for (let i = 0; i < n; i++) if (P.cube[i] === mapCube) {
        const f = P.flat[i], y = Math.floor(f / c.W), x = f % c.W;
        if (x >= x0 && x <= x1 && y >= y0 && y <= y1) sel.add(i);
      }
      if (!sel.size) sel = null;
    }
    drag = null; restyle(); drawChart();
  });
  function drawCubePick() {
    cubePick.innerHTML = '';
    cubePick.append(seg('Core', cubes.map((c, i) => [i, c.id.split(':').pop()]), mapCube, i => { mapCube = i; sel = null; restyle(); drawChart(); }));
  }

  // ---- spectra chart
  function spectrumOf(si, i) {
    const s = spectra[si], out = new Float32Array(s.b);
    for (let j = 0; j < s.b; j++) out[j] = s.q[i * s.b + j] * s.scale;
    return out;
  }
  function drawChart() {
    const si = Math.round(step), s = S[si];
    plot.ylabel = YLAB[si] || '';
    let lo = Infinity, hi = -Infinity;
    for (const b of s.bands) { for (const v of b.p10) lo = Math.min(lo, v); for (const v of b.p90) hi = Math.max(hi, v); }
    const pad = (hi - lo) * 0.08;
    plot.setDomain(Math.min(...s.wn), Math.max(...s.wn), lo - pad, hi + pad);
    plot.draw = p => {
      p.axes();
      if (si >= 1) for (const [a, b] of [[1340, 1490]]) p.shade(a, b, 'wax region removed');
      for (const b of s.bands) { p.band(s.wn, b.p10, b.p90, b.colour, 0.16); p.line(s.wn, b.p50, b.colour, 1.6); }
      if (sel) {
        const sw = spectra[si].wn, ids = [...sel], med = new Float32Array(sw.length);
        const tmp = new Float32Array(ids.length);
        for (let j = 0; j < sw.length; j++) { ids.forEach((i, k) => { tmp[k] = spectra[si].q[i * spectra[si].b + j] * spectra[si].scale; }); const so = [...tmp].sort((a, b) => a - b); med[j] = so[so.length >> 1]; }
        p.line(sw, med, '#ffffff', 2);
      }
      if (hovered >= 0) p.line(spectra[si].wn, spectrumOf(si, hovered), '#ffffff', 1.1, null, 0.9);
    };
    chartTitle.innerHTML = `<b>Spectra</b> · median and middle 80% per class` +
      (sel ? ' · white: your selection' : hovered >= 0 ? ' · white: hovered pixel' : '');
    plot.render();
  }

  function hoverPoint(i, e) {
    hovered = i;
    if (i < 0) { tip(null); drawChart(); drawMap(); return; }
    const k = P.label[i];
    tip(`<div>${k >= 0 ? classes[k].name : 'not annotated'}</div><div class="k">${cubes[P.cube[i]].id.split(':').pop()} · ${slides[P.slide[i]]}</div>` +
      `<div class="k">${P.edge[i] <= 1.5 ? 'at the tissue edge' : `${Math.round(P.edge[i])} pixels from the edge`} · scatter term ${fmt(P.scatter[i])}</div>`, e);
    if (P.cube[i] !== mapCube) { mapCube = P.cube[i]; drawCubePick(); }
    drawMap(); drawChart();
  }

  // ---- timeline
  const stops = el('div', { class: 'stops', style: `grid-template-columns:repeat(${S.length},1fr)` });
  const playBtn = el('button', { class: 'play', title: 'Play through the steps' }, '▶');
  timeline.append(playBtn, stops);
  const stopEls = S.map((s, i) => {
    const bars = el('div', { class: 'bars' });
    for (const [key, name] of [['class', 'tissue class'], ['slide', 'slide'], ['edge', 'edge']]) {
      const v = s.drivers[key];
      bars.append(el('span', {}, name), el('div', { class: 'tr' }, el('div', { class: 'fill', style: `width:${v == null ? 0 : Math.round(v * 100)}%` })),
        el('span', { class: 'num' }, pct(v)));
    }
    const f1 = s.class_f1_unseen_slide.length ? (s.class_f1_unseen_slide.reduce((a, b) => a + b) / s.class_f1_unseen_slide.length) : null;
    const stats = el('div', { class: 'stats num' },
      `Classes on an unseen slide: F1 ${f1 == null ? 'n/a' : f1.toFixed(2)}` +
      (s.slide_identity == null ? '' : ` · Slide guessed from spectrum: ${pct(s.slide_identity)} (chance ${pct(1 / slides.length)})`) +
      (i === 0 && s.wax_variance_share != null ? ` · The wax region holds ${pct(s.wax_variance_share)} of the variation here` : ''));
    const st = el('div', { class: 'stop', onclick: () => go(i) }, el('div', { class: 'nm' }, `${i + 1}. ${s.name}`), el('div', { class: 'how' }, s.how),
      el('div', { class: 'stats', style: 'margin-top:6px' }, 'Share of the main variation that follows'), bars, stats);
    stops.append(st); return st;
  });

  function headline() {
    const si = Math.round(step), s = S[si], s0 = S[0];
    const ent = Object.entries(s.drivers).filter(([, v]) => v != null).sort((a, b) => b[1] - a[1]);
    const nm = { class: 'tissue class', slide: 'which slide the pixel came from', edge: 'distance to the tissue edge' };
    const [top, tv] = ent[0];
    if (si === 0) {
      const cls = s.drivers.class;
      head.textContent = `In the measured spectra, ${nm[top]} accounts for ${pct(tv)} of the main variation` +
        (top !== 'class' && cls != null ? `; tissue class for ${pct(cls)}.` : '.');
    } else {
      const before = s0.drivers[top];
      head.textContent = `After step ${si + 1} (${s.name.toLowerCase()}), ${nm[top]} accounts for ${pct(tv)} of the main variation` +
        (before != null ? ` (${pct(before)} in the measured spectra)` : '') +
        (top !== 'edge' ? `; distance to the edge for ${pct(s.drivers.edge)}.` : '.');
    }
  }

  const pos = S.map(s => Float32Array.from(s.pos.flat()));
  function go(target, ms = 1300) {
    if (anim) cancelAnimationFrame(anim.raf);
    const from = Math.round(step);
    if (target === from) { cloud.setPositions(pos[from]); cloud.setMix(0); step = from; refresh(); return; }
    cloud.setPositions(pos[from], pos[target]);
    const t0 = performance.now();
    stopEls.forEach((s, k) => s.classList.toggle('on', k === target));
    const tick = () => {
      const t = Math.min(1, (performance.now() - t0) / ms), e = t < .5 ? 2 * t * t : 1 - (-2 * t + 2) ** 2 / 2;
      cloud.setMix(e);
      if (hovered >= 0) cloud.mark(hovered);
      if (t < 1) anim = { raf: requestAnimationFrame(tick) };
      else { step = target; cloud.setPositions(pos[target]); cloud.setMix(0); refresh(); anim?.done?.(); }
    };
    anim = { raf: requestAnimationFrame(tick) };
    return new Promise(r => { anim.done = r; });
  }
  function refresh() { stopEls.forEach((s, k) => s.classList.toggle('on', k === step)); headline(); drawChart(); }
  let playing = false;
  playBtn.onclick = async () => {
    if (playing) { playing = false; playBtn.textContent = '▶'; return; }
    playing = true; playBtn.textContent = '❚❚';
    if (step === S.length - 1) await go(0, 700);
    for (let i = step + 1; i < S.length && playing; i++) { await new Promise(r => setTimeout(r, 900)); if (!playing) break; await go(i); }
    playing = false; playBtn.textContent = '▶';
  };

  cloud.setAxisNames(['pattern 1', 'pattern 2', 'pattern 3']);
  cloud.setPositions(pos[0]);
  drawCubePick(); restyle(); refresh();
  new ResizeObserver(() => drawMap()).observe(right);
}
