// Scene 2: watch a small model learn, and see how it handles a core from a slide it never saw.
import { Cloud } from './cloud.js';
import { Plot, C, el, seg, tip, hexRgb, fmt } from './plot.js';

export async function mount(root, base, man) {
  const d = await (await fetch(base + 'learning.json')).json();
  const F = d.frames, nf = F.length, classes = man.classes;
  const short = id => id.split(':').pop();
  const n = d.points.label.length;

  root.style.gridTemplateRows = 'auto auto 1fr auto';
  const head = el('div', { class: 'headline' }), sub = el('div', { class: 'sub' });
  sub.textContent = `A small network squeezes each spectrum into 3 numbers and rebuilds it from them, while also naming the tissue class from those 3 numbers ` +
    `(${d.architecture}). It is trained on ${d.trained_on.map(short).join(', ')} only. The core on the left, ${short(d.heldout)}, is from ${d.heldout_slide}, which it never sees. ` +
    'Press play, or drag along the curves at the bottom, to move through training.';
  const main = el('div', { style: 'display:grid;grid-template-columns:440px 1fr 420px;min-height:0;border-top:1px solid #2a2a2a' });
  const imgs = el('div', { class: 'panel', style: 'overflow:auto' }), mid = el('div', { class: 'panel' }), right = el('div', { class: 'panel', style: 'display:grid;grid-template-rows:1fr auto' });
  main.append(imgs, mid, right);
  const timeline = el('div', { class: 'timeline', style: 'height:190px;align-items:stretch' });
  root.append(head, sub, main, timeline);

  // ---- images: measured | rebuilt ; annotation | prediction or error
  imgs.append(el('div', { class: 'ptitle' }, el('b', {}, `Unseen core ${short(d.heldout)}`), ' · colour = Amide I (red), Amide II (green), 1240 cm⁻¹ (blue)'));
  const grid = el('div', { class: 'imgs' });
  const measCv = el('canvas'), recon = el('img'), truth = el('img'), pred = el('img');
  let bottomRight = 'pred';
  const capRecon = el('figcaption'), capBR = el('figcaption');
  grid.append(el('figure', {}, measCv, el('figcaption', {}, 'Measured')), el('figure', {}, recon, capRecon),
    el('figure', {}, truth, el('figcaption', {}, 'Annotation')), el('figure', {}, pred, capBR));
  imgs.append(grid, el('div', { class: 'controls', style: 'padding:4px 14px' },
    seg('Bottom right', [['pred', 'predicted class'], ['err', 'rebuild error']], bottomRight, k => { bottomRight = k; showFrame(); })));
  const legend = el('div', { class: 'legend', style: 'padding:6px 14px' });
  classes.slice(0, 3).forEach(c => legend.append(el('span', {}, el('i', { style: `background:${c.colour}` }), c.name)));
  if (classes.length > 3) legend.append(el('span', {}, el('i', { style: `background:${C.other}` }), 'other classes'));
  imgs.append(legend, el('div', { class: 'note' }, 'Circles mark the pixels whose spectra are shown on the right; click one to switch. Predicted class is drawn fainter where the model is less sure.'));
  truth.src = d.truth;
  const measImg = new Image(); measImg.src = d.measured_rgb; measImg.onload = () => drawMeas();
  let probe = 0;
  function drawMeas() {
    measCv.width = d.W * 3; measCv.height = d.H * 3;
    const g = measCv.getContext('2d'); g.imageSmoothingEnabled = false; g.fillStyle = '#0f0f0f'; g.fillRect(0, 0, measCv.width, measCv.height);
    g.drawImage(measImg, 0, 0, d.W * 3, d.H * 3);
    d.probes.forEach((p, i) => {
      const y = Math.floor(p.flat / d.W) * 3 + 1.5, x = (p.flat % d.W) * 3 + 1.5;
      g.strokeStyle = i === probe ? '#ffffff' : 'rgba(255,255,255,.55)'; g.lineWidth = i === probe ? 2.5 : 1.5;
      g.beginPath(); g.arc(x, y, 7, 0, 2 * Math.PI); g.stroke();
      g.fillStyle = '#fff'; g.font = '600 12px system-ui'; g.fillText(String(i + 1), x + 9, y - 6);
    });
  }
  measCv.style.cursor = 'pointer';
  measCv.addEventListener('click', e => {
    const r = measCv.getBoundingClientRect(), x = (e.clientX - r.left) / r.width * d.W, y = (e.clientY - r.top) / r.height * d.H;
    let best = 0, bd = Infinity;
    d.probes.forEach((p, i) => { const dy = Math.floor(p.flat / d.W) - y, dx = p.flat % d.W - x, dd = dx * dx + dy * dy; if (dd < bd) { bd = dd; best = i; } });
    probe = best; drawMeas(); showFrame();
  });

  // ---- latent cloud
  const cloud = new Cloud(mid, n, { onHover: (i, e) => {
    if (i < 0) return tip(null);
    const k = d.points.label[i];
    tip(`${k >= 0 ? classes[k].name : 'not annotated'}<div class="k">${d.points.unseen[i] ? 'unseen core ' + short(d.heldout) : 'training slides'}</div>`, e);
  } });
  cloud.setAxisNames(['main direction', 'second', 'third']);
  const midTitle = el('div', { class: 'ptitle' });
  mid.append(midTitle);
  let show = 'both';
  const showCtl = el('div', { class: 'controls', style: 'position:absolute;bottom:6px;left:0;right:0;z-index:2' },
    seg('Show', [['both', 'both'], ['train', 'training slides'], ['unseen', 'unseen core']], show, k => { show = k; restyle(); }),
    el('span', { class: 'legend' }, el('span', {}, el('i', { style: 'background:#9c9c9c;width:6px;height:6px' }), 'training slides'),
      el('span', {}, el('i', { style: 'background:#fff;width:9px;height:9px' }), 'unseen core (larger)')),
    seg('', [['spin', 'turn slowly']], null, () => { cloud.spin = !cloud.spin; }));
  mid.append(showCtl);
  function restyle() {
    const col = new Float32Array(n * 3), sz = new Float32Array(n), al = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      const k = d.points.label[i], u = d.points.unseen[i];
      col.set(k < 0 ? [0.42, 0.42, 0.42] : hexRgb(classes[k].colour), 3 * i);
      const vis = show === 'both' || (show === 'unseen') === !!u;
      sz[i] = u ? 7.5 : 5; al[i] = !vis ? 0.03 : k < 0 ? 0.3 : u ? 0.95 : 0.55;
    }
    cloud.setStyle(col, sz, al);
  }
  // per frame: centre, turn onto the cloud's own main directions, and stretch the weaker ones
  // (divide by spread^0.75) so a flat cloud still shows its shape. Signs follow the previous frame.
  function eig3(A) {
    const a = A.map(r => r.slice()), V = [[1, 0, 0], [0, 1, 0], [0, 0, 1]];
    for (let it = 0; it < 50; it++) {
      let p = 0, q = 1; for (const [i, j] of [[0, 2], [1, 2]]) if (Math.abs(a[i][j]) > Math.abs(a[p][q])) { p = i; q = j; }
      if (Math.abs(a[p][q]) < 1e-12) break;
      const th = 0.5 * Math.atan2(2 * a[p][q], a[q][q] - a[p][p]), c = Math.cos(th), sn = Math.sin(th);
      for (let k = 0; k < 3; k++) { const x = a[k][p], y = a[k][q]; a[k][p] = c * x - sn * y; a[k][q] = sn * x + c * y; }
      for (let k = 0; k < 3; k++) { const x = a[p][k], y = a[q][k]; a[p][k] = c * x - sn * y; a[q][k] = sn * x + c * y; }
      for (let k = 0; k < 3; k++) { const x = V[k][p], y = V[k][q]; V[k][p] = c * x - sn * y; V[k][q] = sn * x + c * y; }
    }
    return [0, 1, 2].map(i => ({ val: a[i][i], vec: [V[0][i], V[1][i], V[2][i]] })).sort((x, y) => y.val - x.val);
  }
  let prevZ = null;
  const Z = F.map(f => {
    const z = Float32Array.from(f.z.flat()), m = z.length / 3, mu = [0, 0, 0];
    for (let i = 0; i < m; i++) for (let k = 0; k < 3; k++) mu[k] += z[3 * i + k] / m;
    const Cv = [[0, 0, 0], [0, 0, 0], [0, 0, 0]];
    for (let i = 0; i < m; i++) for (let a = 0; a < 3; a++) for (let b = 0; b < 3; b++) Cv[a][b] += (z[3 * i + a] - mu[a]) * (z[3 * i + b] - mu[b]) / m;
    const E = eig3(Cv), out = new Float32Array(z.length);
    for (let k = 0; k < 3; k++) {
      const v = E[k].vec, sc = 0.9 / Math.pow(Math.max(E[k].val, 1e-12), 0.375);
      let dot = 0;
      for (let i = 0; i < m; i++) {
        const u = ((z[3 * i] - mu[0]) * v[0] + (z[3 * i + 1] - mu[1]) * v[1] + (z[3 * i + 2] - mu[2]) * v[2]) * sc;
        out[3 * i + k] = u; if (prevZ) dot += u * prevZ[3 * i + k];
      }
      if (dot < 0) for (let i = 0; i < m; i++) out[3 * i + k] *= -1;
    }
    let r = 0; for (let i = 0; i < out.length; i++) r += out[i] * out[i];
    r = Math.sqrt(r / m) || 1; for (let i = 0; i < out.length; i++) out[i] *= 1.2 / r;
    prevZ = out; return out;
  });

  // ---- probe spectrum
  const chartBox = el('div', { class: 'chart' }), chartTitle = el('div', { class: 'ptitle' });
  chartBox.append(chartTitle);
  const probeNote = el('div', { class: 'note', style: 'padding:6px 14px 10px' });
  right.append(chartBox, probeNote);
  const plot = new Plot(chartBox, { xlabel: 'wavenumber, cm⁻¹', xrev: true, ylabel: 'scatter-corrected absorbance', pad: [52, 14, 34, 52] });

  // ---- training curves
  const lossBox = el('div', { class: 'chart', style: 'flex:1' }), f1Box = el('div', { class: 'chart', style: 'flex:1' });
  const playBtn = el('button', { class: 'play', title: 'Play training' }, '▶');
  timeline.append(el('div', { style: 'display:flex;align-items:center' }, playBtn), lossBox, f1Box);
  const ep = F.map(f => Math.max(f.epoch, 0.005));
  const lx = ep.map(v => Math.log10(v));
  const lossP = new Plot(lossBox, { ylabel: 'share of each set\'s variation the rebuild misses', xlabel: 'passes over the training data (log scale)', pad: [26, 14, 32, 44] });
  const f1P = new Plot(f1Box, { ylabel: 'tissue class F1', xlabel: 'passes over the training data (log scale)', pad: [26, 14, 32, 44] });
  const lt = F.map(f => f.loss_train), lu = F.map(f => f.loss_unseen);
  const ft = F.map(f => f.f1_train), fu = F.map(f => f.f1_unseen ?? 0);
  const xt = [-2, -1, 0, 1, 2].filter(v => v >= lx[0] - 0.01 && v <= lx[nf - 1] + 0.01);
  const xfmt = v => (10 ** v >= 1 ? (10 ** v).toFixed(0) : (10 ** v).toString());
  let pos = 0;
  lossP.setDomain(lx[0], lx[nf - 1], 0, Math.max(1.1, ...lt, ...lu) * 1.06);
  const peak = fu.indexOf(Math.max(...fu));
  f1P.setDomain(lx[0], lx[nf - 1], 0, 1);
  const curX = () => lx[Math.floor(pos)] + (lx[Math.min(nf - 1, Math.floor(pos) + 1)] - lx[Math.floor(pos)]) * (pos - Math.floor(pos));
  lossP.draw = p => {
    p.axes({ xticks: xt, xfmt, yfmt: v => Math.round(v * 100) + '%' });
    p.line(lx, lt, '#9c9c9c', 1.5); p.line(lx, lu, C.s[0], 2);
    p.vline(lx[0], '#00000000');
    { const g = p.ctx; g.save(); g.strokeStyle = '#6e6e6e'; g.setLineDash([3, 3]); g.beginPath(); g.moveTo(p.X(lx[0]), p.Y(1)); g.lineTo(p.X(lx[nf - 1]), p.Y(1)); g.stroke(); g.restore(); }
    p.text('100% = no better than guessing the average spectrum', p.X(lx[nf - 1]) - 4, p.Y(1) - 8, '#6e6e6e', 'right');
    const yU = p.Y(lu[nf - 1]), yT = p.Y(lt[nf - 1]), top = Math.min(yU, yT) - 9;
    const hiU = lu[nf - 1] >= lt[nf - 1];
    p.text('unseen core', p.X(lx[nf - 1]) - 4, Math.max(24, hiU ? top - 14 : top), C.s[0], 'right');
    p.text('training slides', p.X(lx[nf - 1]) - 4, Math.max(24, hiU ? top : top - 14), '#9c9c9c', 'right');
    p.vline(curX(), '#efefef');
  };
  f1P.draw = p => {
    p.axes({ xticks: xt, xfmt });
    p.line(lx, ft, '#9c9c9c', 1.5); p.line(lx, fu, C.s[0], 2);
    if (peak > 0 && fu[peak] - fu[nf - 1] > 0.05) { p.dot(lx[peak], fu[peak], 3.5, C.s[0]); p.text(`peak ${fu[peak].toFixed(2)}`, p.X(lx[peak]), p.Y(fu[peak]) - 10, C.s[0], 'center'); }
    p.text('training slides', p.X(lx[nf - 1]) - 4, p.Y(ft[nf - 1]) + 10, '#9c9c9c', 'right');
    p.text('unseen core', p.X(lx[nf - 1]) - 4, p.Y(fu[nf - 1]) - 9, C.s[0], 'right');
    p.vline(curX(), '#efefef');
  };
  for (const P of [lossP, f1P]) {
    let down = false;
    const scrub = e => {
      const r = P.cv.getBoundingClientRect(), v = P.invX(e.clientX - r.left);
      let k = 0; while (k < nf - 1 && lx[k + 1] < v) k++;
      const f = k < nf - 1 ? Math.max(0, Math.min(1, (v - lx[k]) / (lx[k + 1] - lx[k]))) : 0;
      setPos(k + f);
    };
    P.cv.addEventListener('pointerdown', e => { down = true; playing = false; P.cv.setPointerCapture(e.pointerId); scrub(e); });
    P.cv.addEventListener('pointermove', e => down && scrub(e));
    P.cv.addEventListener('pointerup', () => { down = false; });
    P.cv.style.cursor = 'ew-resize';
  }

  function showFrame() {
    const i = Math.min(nf - 1, Math.round(pos)), f = F[i];
    recon.src = f.recon_rgb; pred.src = bottomRight === 'pred' ? f.pred : f.err;
    capRecon.textContent = `Rebuilt from 3 numbers per pixel (step ${f.step.toLocaleString()})`;
    capBR.textContent = bottomRight === 'pred' ? 'Predicted class' : 'Rebuild error (light = worse)';
    // probe spectrum, interpolated between frames
    const a = Math.floor(pos), b = Math.min(nf - 1, a + 1), t = pos - a, pr = d.probes[probe];
    const rec = F[a].probes[probe].map((v, j) => v * (1 - t) + F[b].probes[probe][j] * t);
    const all = pr.measured.concat(rec);
    const lo = Math.min(...all), hi = Math.max(...all), padv = (hi - lo) * 0.08;
    plot.setDomain(Math.min(...d.wn), Math.max(...d.wn), lo - padv, hi + padv);
    let err = 0; for (let j = 0; j < rec.length; j++) err += (rec[j] - pr.measured[j]) ** 2;
    plot.draw = p => {
      p.axes(); p.line(d.wn, pr.measured, '#efefef', 1.4); p.line(d.wn, rec, C.s[0], 2);
      p.text('measured', p.w - 18, 62, '#efefef', 'right'); p.text('rebuilt', p.w - 18, 78, C.s[0], 'right');
    };
    plot.render();
    chartTitle.innerHTML = `<b>Pixel ${probe + 1}</b> · ${pr.what}`;
    probeNote.textContent = 'Where the blue line misses the white one, the 3 numbers have not captured that part of the spectrum. Watch which bands it learns first.';
    const fr = F[i];
    const pk = F[peak];
    const over = i > peak && pk.f1_unseen - (fr.f1_unseen ?? 0) > 0.05;
    const never = Math.max(...fu) < 0.4 && F[nf - 1].f1_train > 0.8;
    const pc = v => Math.round(v * 100) + '%';
    const rebuild = fr.loss_unseen > 1 ? `the rebuild of the unseen core is still worse than guessing its average spectrum, with ${pc(fr.loss_unseen)} of that guess's error (${pc(fr.loss_train)} on the training slides)`
      : `the rebuild misses ${pc(fr.loss_unseen)} of the unseen core's variation (${pc(fr.loss_train)} on the training slides)`;
    head.textContent = `Step ${fr.step.toLocaleString()} of ${d.steps_total.toLocaleString()}: ${rebuild}, ` +
      `and it names the unseen core's tissue classes with F1 ${fr.f1_unseen == null ? 'n/a' : fr.f1_unseen.toFixed(2)} (training slides ${fr.f1_train.toFixed(2)}).` +
      (never ? ` It never names the classes well on the unseen slide (best ${pk.f1_unseen.toFixed(2)}) while it learns the training slides almost perfectly: what it learns about tissue class does not carry over to a new slide.`
        : over ? ` On the unseen core it peaked at ${pk.f1_unseen.toFixed(2)} at step ${pk.step.toLocaleString()} and has fallen since, while the training score kept rising.` : '');
    midTitle.innerHTML = `<b>The 3 numbers per pixel</b> · each dot is one pixel, placed by the 3 numbers the network keeps (turned to their main directions; weaker directions stretched so the shape shows)`;
    lossP.render(); f1P.render();
  }
  function setPos(p) {
    pos = Math.max(0, Math.min(nf - 1, p));
    const a = Math.floor(pos), b = Math.min(nf - 1, a + 1);
    cloud.setPositions(Z[a], Z[b]); cloud.setMix(pos - a);
    showFrame();
  }
  let playing = false;
  playBtn.onclick = () => {
    if (playing) { playing = false; playBtn.textContent = '▶'; return; }
    playing = true; playBtn.textContent = '❚❚';
    if (pos >= nf - 1) setPos(0);
    let last = performance.now();
    const tick = now => {
      if (!playing) return;
      const dt = (now - last) / 1000; last = now;
      setPos(pos + dt * nf / 14);
      if (pos >= nf - 1) { playing = false; playBtn.textContent = '▶'; return; }
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  };
  restyle(); setPos(0);
}
