// Scene 4: every combination of processing choices, scored on slides it was not trained on,
// next to the same pipeline trained on labels slid out of register (the no-signal control).
import { Plot, C, el, fmt } from './plot.js';

export async function mount(root, base, man) {
  const d = await (await fetch(base + 'pipelines.json')).json();
  const F = d.factors, slides = d.slides;
  const P = [...d.pipelines].sort((a, b) => a.mean - b.mean || b.steps - a.steps);
  const N = P.length;
  const best = P[N - 1];
  const tol = 0.02;
  const simplest = P.filter(p => p.mean >= best.mean - tol).sort((a, b) => a.steps - b.steps || b.mean - a.mean)[0];
  const slidMax = Math.max(...P.map(p => p.slid_mean));
  const swings = [...d.swings].sort((a, b) => b.median_swing - a.median_swing);
  const describe = p => p.options.map((o, i) => `${F[i].label.toLowerCase()}: ${F[i].options[o]}`).join(' · ');

  root.style.gridTemplateRows = 'auto auto 1fr';
  const head = el('div', { class: 'headline' }), sub = el('div', { class: 'sub' });
  const top = swings[0];
  head.textContent = `The best of ${N} pipelines scores F1 ${best.mean.toFixed(2)} on slides it never saw; the simplest within ${tol} of it uses ` +
    `${simplest.steps} processing step${simplest.steps === 1 ? '' : 's'}. With the labels slid out of register, the best of the same ${N} still reaches ${slidMax.toFixed(2)}. ` +
    `${top.label} moves the score most (typically ${top.median_swing.toFixed(2)}).`;
  sub.textContent = `Each column is one pipeline, sorted from worst to best, with its choices marked in the grid below. Every pipeline is trained on all slides but one and scored on the one left out, ` +
    `for each slide in turn (${slides.join(', ')}). Hollow circles are the held-out slides, the white dot their mean. Grey dots are the same pipeline trained ` +
    'on annotations slid across the image, which keeps their shapes and class sizes but breaks their link to the spectra: they show how high a score can go by chance and by picking the best of many.';
  const main = el('div', { style: 'display:grid;grid-template-columns:1fr 420px;min-height:0;border-top:1px solid #2a2a2a' });
  const left = el('div', { class: 'panel', style: 'display:grid;grid-template-rows:1fr auto' }), side = el('div', { class: 'panel', style: 'overflow:auto' });
  main.append(left, side); root.append(head, sub, main);

  const PADL = 200;
  const curveBox = el('div', { class: 'chart' }), gridBox = el('div', { class: 'chart' });
  const key = el('div', { class: 'legend', style: 'position:absolute;top:8px;right:20px;z-index:2' },
    ...slides.map((s, k) => el('span', {}, el('i', { style: `background:none;border:1.5px solid ${k < 3 ? C.s[k] : C.other};width:8px;height:8px` }), `${s} held out`)),
    el('span', {}, el('i', { style: 'background:#efefef' }), 'mean'), el('span', {}, el('i', { style: 'background:#5a5a5a' }), 'slid labels (mean)'));
  curveBox.append(key);
  const rows = F.flatMap((f, fi) => f.options.map((o, oi) => ({ fi, oi, label: oi === 0 ? f.label : '', opt: o })));
  gridBox.style.height = (rows.length * 15 + F.length * 6 + 16) + 'px';
  left.append(curveBox, gridBox);
  const curve = new Plot(curveBox, { pad: [40, 20, 18, PADL], ylabel: '' });
  let hover = P.indexOf(best), pinned = false;

  curve.setDomain(-0.5, N - 0.5, 0, 1);
  const slideCol = k => (k < 3 ? C.s[k] : C.other);
  curve.draw = p => {
    p.axes({ xticks: [], yfmt: v => v.toFixed(1) });
    const g = p.ctx;
    // the no-signal region
    g.save(); g.fillStyle = '#ffffff'; g.globalAlpha = 0.045;
    g.fillRect(p.X(-0.5), p.Y(slidMax), p.X(N - 0.5) - p.X(-0.5), p.Y(0) - p.Y(slidMax)); g.restore();
    p.text(`reachable with slid labels (best ${slidMax.toFixed(2)})`, p.X(-0.5) + 6, p.Y(slidMax) - 8, '#6e6e6e', 'left');
    // hovered column
    g.fillStyle = 'rgba(255,255,255,0.06)'; g.fillRect(p.X(hover - 0.5), p.pad[0], p.X(hover + 0.5) - p.X(hover - 0.5), p.h - p.pad[0] - p.pad[2]);
    for (let j = 0; j < N; j++) {
      const r = P[j];
      p.dot(j, r.slid_mean, 1.8, '#5a5a5a');
      Object.entries(r.per_slide).forEach(([s, v]) => p.dot(j, v, 2.2, null, slideCol(slides.indexOf(s))));
      p.dot(j, r.mean, j === hover ? 3.6 : 2.6, '#efefef');
    }
    const mark = (r, label, dy) => {
      const j = P.indexOf(r); g.strokeStyle = '#efefef'; g.lineWidth = 1;
      g.beginPath(); g.moveTo(p.X(j), p.Y(r.mean) - 6); g.lineTo(p.X(j), p.Y(r.mean) - dy); g.stroke();
      p.text(label, p.X(j) - 4, p.Y(r.mean) - dy - 6, '#efefef', 'right');
    };
    mark(best, `best: ${best.mean.toFixed(2)}`, 26);
    if (simplest !== best) mark(simplest, `simplest within ${tol}: ${simplest.mean.toFixed(2)}`, 44);
    p.text('F1 on the held-out slide', 8, 16, '#9c9c9c', 'left');
  };
  // option grid, aligned with the curve's columns
  const gcv = el('canvas'); gridBox.append(gcv);
  function drawGrid() {
    const r = gridBox.getBoundingClientRect(), dpr = devicePixelRatio || 1;
    gcv.width = r.width * dpr; gcv.height = r.height * dpr; gcv.style.width = r.width + 'px'; gcv.style.height = r.height + 'px';
    const g = gcv.getContext('2d'); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, r.width, r.height);
    const X = j => curve.X(j);
    const cw = Math.max(1.5, (X(1) - X(0)) * 0.7);
    let y = 8;
    g.font = '11px system-ui'; g.textBaseline = 'middle';
    rows.forEach((row, ri) => {
      if (ri && row.oi === 0) y += 6;
      if (row.label) { g.fillStyle = '#9c9c9c'; g.textAlign = 'left'; g.fillText(row.label, 12, y + 7); }
      g.fillStyle = '#6e6e6e'; g.textAlign = 'right'; g.fillText(row.opt, PADL - 10, y + 7);
      for (let j = 0; j < N; j++) {
        const on = P[j].options[row.fi] === row.oi;
        g.fillStyle = on ? (j === hover ? '#ffffff' : '#8a8a8a') : '#222222';
        g.fillRect(X(j) - cw / 2, y + 2, cw, 10);
      }
      y += 15;
    });
  }
  const redraw = () => { curve.render(); drawGrid(); showSide(); };
  new ResizeObserver(drawGrid).observe(gridBox);
  const pickCol = e => {
    const r = curve.cv.getBoundingClientRect(), j = Math.round(curve.invX(e.clientX - r.left));
    return j >= 0 && j < N ? j : -1;
  };
  for (const cv of [curve.cv, gcv]) {
    cv.addEventListener('pointermove', e => { if (pinned) return; const j = pickCol(e); if (j >= 0 && j !== hover) { hover = j; redraw(); } });
    cv.addEventListener('click', e => { const j = pickCol(e); if (j >= 0) { hover = j; pinned = !pinned; redraw(); } });
  }

  // ---- side: which choice matters, and the hovered pipeline
  const matters = el('div', { class: 'box' });
  matters.append(el('h4', {}, 'Which choice matters'),
    el('p', {}, 'How much the mean F1 moves when only that choice changes (median over all the other settings). The grey tick is the same number for the slid-label runs: anything near it is noise.'));
  const maxS = Math.max(...swings.map(s => Math.max(s.median_swing, s.median_swing_slid)), 0.01);
  for (const s of swings) {
    const bestOpt = Object.entries(s.mean_by_option).sort((a, b) => b[1] - a[1])[0];
    matters.append(el('div', { style: 'display:grid;grid-template-columns:130px 1fr 44px;gap:8px;align-items:center;margin:7px 0 0' },
      el('span', {}, s.label),
      el('div', { style: 'position:relative;height:8px;background:#262626;border-radius:3px' },
        el('div', { style: `position:absolute;left:0;top:0;bottom:0;width:${s.median_swing / maxS * 100}%;background:#efefef;border-radius:3px` }),
        el('div', { style: `position:absolute;top:-3px;bottom:-3px;width:2px;left:calc(${s.median_swing_slid / maxS * 100}% - 1px);background:#6e6e6e` })),
      el('span', { class: 'num', style: 'text-align:right' }, s.median_swing.toFixed(3))),
      el('p', { style: 'margin:2px 0 0 138px;font-size:11.5px' }, `averaged over every other setting, ${bestOpt[0]} does best (${bestOpt[1].toFixed(2)})`));
  }
  const pipe = el('div', { class: 'box' });
  side.append(matters, pipe);
  const short = id => id.split(':').pop();
  function showSide() {
    const r = P[hover];
    pipe.innerHTML = '';
    pipe.append(el('h4', {}, `${pinned ? 'Pinned' : 'Hovered'} pipeline: F1 ${r.mean.toFixed(2)} (slid labels ${r.slid_mean.toFixed(2)})`),
      el('p', {}, describe(r)),
      el('p', { class: 'num' }, Object.entries(r.per_slide).map(([s, v]) => `${s} held out: ${v.toFixed(2)}`).join(' · ')),
      el('p', { style: 'color:#6e6e6e' }, pinned ? 'Click again to unpin.' : 'Click a column to pin it.'));
    const grid = el('div', { style: 'display:grid;grid-template-columns:1fr 1fr;gap:8px;margin-top:8px' });
    for (const [cid, src] of Object.entries(r.maps)) {
      grid.append(el('figure', { style: 'margin:0' }, el('img', { src, style: 'width:100%;image-rendering:pixelated;background:#0f0f0f' }),
        el('figcaption', { style: 'color:#9c9c9c;font-size:11.5px' }, `${short(cid)}: predicted (as a held-out slide)`)));
      if (d.truth?.[cid]) grid.append(el('figure', { style: 'margin:0' }, el('img', { src: d.truth[cid], style: 'width:100%;image-rendering:pixelated;background:#0f0f0f' }),
        el('figcaption', { style: 'color:#9c9c9c;font-size:11.5px' }, `${short(cid)}: annotation`)));
    }
    pipe.append(grid);
  }
  redraw();
}
