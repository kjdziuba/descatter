import './style.css';
import { api } from './api.js';
import { colorize, range, legend, kindOf } from './colormap.js';
import { MapView } from './mapview.js';
import { ScatterView } from './scatter.js';
import { SurfaceView } from './surface3d.js';
import { WnChart } from './charts.js';
import { INVESTIGATIONS } from './invspec.js';

const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const fmt = x => (x === null || x === undefined || !Number.isFinite(+x)) ? '–'
  : Math.abs(x) >= 1e5 || (Math.abs(x) < 0.01 && x !== 0) ? (+x).toExponential(1) : Math.abs(x) >= 100 ? (+x).toFixed(1) : (+x).toPrecision(3);

// Friendly names for layers. Anything not listed falls back to its raw name.
const NAMES = {
  label: 'Annotation', model_pred: 'Prediction', model_entropy: 'Uncertainty', model_margin: 'Confidence margin',
  model_ood: 'Unfamiliar spectra', emsc_dispersive_rel: 'Scatter (KK term)', emsc_interference_strength: 'Scatter + baseline size',
  emsc_mie_strength: 'Mie term size', emsc_b: 'Thickness (EMSC b)', emsc_residual_rms: 'EMSC misfit',
  amide1_pos_raw: 'Amide I position', amide1_pos_emsc: 'Amide I after correction', amide1_shift: 'Amide I shift after correction',
  area_amide1_raw: 'Protein amount (Amide I area)', edge_distance: 'Distance to edge', tissue_density: 'Tissue density',
  sam_to_mean: 'Shape difference from mean', error_cause: 'Error cause', scatter_flip: 'Flips under correction',
  ab_class_flip: 'A/B class flips', ab_latent_shift: 'A/B latent shift',
};
const PRIMARY = ['label', 'model_pred', 'model_entropy', 'emsc_dispersive_rel', 'amide1_pos_raw', 'amide1_shift', 'tissue_density', 'PC1'];
const KEY_VALUES = ['label', 'model_pred', 'model_entropy', 'emsc_dispersive_rel', 'amide1_pos_raw', 'amide1_shift', 'edge_distance', 'tissue_density'];
const CMP_LAYERS = ['emsc_dispersive_rel', 'emsc_b', 'amide1_pos_raw', 'amide1_shift', 'edge_distance', 'tissue_density', 'model_entropy', 'model_ood'];

const app = {
  H: 0, W: 0, n: 0, tissueIdx: null, flatToK: null, sel: null, nSel: 0, rgb: null, showRgb: false,
  selAlpha: 0.6, dimUnselected: true, meta: null, cache: new Map(), cubes: [], lassoGroup: 1,
  hoverFlat: -1, hoverK: -1, pinned: -1, pinnedK: -1, view: 'map', inv: null, invResult: null, cmp: null,
};
const V = { map: 'label', x: 'PC1', y: 'PC2', color: 'label', height: 'none', hscale: 0.35 };

function hint(html, ms = 7000) {
  $('hint').innerHTML = html; clearTimeout(hint.t); if (html) hint.t = setTimeout(() => { $('hint').innerHTML = ''; }, ms);
}
function toast(msg, err = false, ms = 3500) {
  const t = $('toast'); t.textContent = msg; t.className = 'toast' + (err ? ' err' : ''); t.hidden = false;
  clearTimeout(toast.t); toast.t = setTimeout(() => { t.hidden = true; }, ms);
}
async function busy(label, fn) {
  document.body.classList.add('busy'); if (label) toast(label + '…', false, 60000);
  try { const r = await fn(); if (label) $('toast').hidden = true; return r; }
  catch (e) { toast(e.message, true, 6000); console.error(e); }
  finally { document.body.classList.remove('busy'); }
}

// ---------------------------------------------------------------- layers
const nice = n => {
  if (NAMES[n]) return NAMES[n];
  if (n.startsWith('model_p_')) { const k = +n.slice(8); return 'P(' + (app.meta?.label_names[k] ?? k) + ')'; }
  if (n.startsWith('custom:')) { const d = JSON.parse(n.slice(7)); return d.kind === 'band' ? `Band ${(+d.wn).toFixed(0)} cm⁻¹` : d.kind === 'sam' ? 'Shape difference from pinned' : d.kind; }
  return n;
};
const info = n => app.meta?.layers.find(l => l.name === n)?.info || nice(n);
const has = n => n.startsWith('custom:') || app.meta?.layers.some(l => l.name === n);
async function getLayer(name) {
  if (!name || name === 'none' || !has(name)) return null;
  if (app.cache.has(name)) return app.cache.get(name);
  const v = name.startsWith('custom:') ? await api.dynamic(JSON.parse(name.slice(7))) : await api.layer(name);
  app.cache.set(name, v); return v;
}
function legendNames(name) {
  if (name === 'error_cause') return app.invResult?.categories || [];
  return app.meta?.label_names || [];
}

// ---------------------------------------------------------------- views
const mapView = new MapView($('map'), app);
const scatter = new ScatterView($('scatter-gl'), $('scatter-ov'), app);
const surface = new SurfaceView($('surface'), app);
const pixelChart = new WnChart($('pixel-chart'), { height: 130, onClick: wn => pickWavenumber(wn) });
let cmpChart = null, domChart = null;

let colorsMap = null, colorsScatter = null;
async function renderMap() {
  if (!has(V.map)) V.map = has('label') ? 'label' : 'PC1';
  const v = await getLayer(V.map); if (!v) return;
  const rng = range(v, kindOf(V.map));
  colorsMap = colorize(v, V.map, 'viridis', rng);
  mapView.setColors(colorsMap);
  $('ltitle').innerHTML = `${esc(nice(V.map))} <span>· ${esc(info(V.map))}</span>`;
  legend($('cbar'), V.map, 'viridis', rng, legendNames(V.map));
  renderChips();
  if (app.view === 'scatter') renderScatter(false);
  if (app.view === '3d') render3d();
}
async function renderScatter(refit = true) {
  for (const k of ['x', 'y']) if (!has(V[k])) V[k] = k === 'x' ? 'PC1' : 'PC2';
  const [x, y, c] = await Promise.all([getLayer(V.x), getLayer(V.y), getLayer(V.color === 'map' ? V.map : V.color)]);
  if (!x || !y) return;
  if (refit || !scatter.n) scatter.setData(x, y, range(x, kindOf(V.x)), range(y, kindOf(V.y)), nice(V.x), nice(V.y));
  const cname = V.color === 'map' ? V.map : V.color;
  colorsScatter = c ? colorize(c, cname, 'viridis', range(c, kindOf(cname))) : new Uint8Array(app.n * 4).fill(140);
  scatter.setColors(colorsScatter);
}
async function render3d() {
  if (!colorsMap) return;
  const hl = V.height === 'none' ? V.map : V.height;
  const h = await getLayer(hl); if (!h) return;
  const [a, b] = range(h, kindOf(hl));
  const hn = h.map(v => Math.max(0, Math.min(1, (v - a) / (b - a))));
  surface.heightScale = V.hscale; surface.resize(); surface.update(hn, colorsMap);
}
function setView(v) {
  app.view = v;
  for (const b of $('tabs').children) b.classList.toggle('on', b.dataset.v === v);
  $('v-map').hidden = v !== 'map'; $('v-scatter').hidden = v !== 'scatter'; $('v-3d').hidden = v !== '3d';
  if (v === 'scatter') { scatter.reset(); renderScatter(true); }
  if (v === '3d') render3d();
  if (v === 'map') { mapView.draw(); }
}
$('tabs').onclick = e => { if (e.target.dataset.v) setView(e.target.dataset.v); };

function renderChips() {
  const names = PRIMARY.filter(has);
  if (!names.includes(V.map)) names.push(V.map);
  $('layers').innerHTML = names.map(n => `<button class="lchip ${n === V.map ? 'on' : ''}" data-n="${esc(n)}" title="${esc(info(n))}">${esc(nice(n))}</button>`).join('');
}
$('layers').onclick = e => { const n = e.target.dataset?.n; if (n) { V.map = n; renderMap(); } };
function fillSelect(sel, names, cur, extra = []) {
  sel.innerHTML = [...extra, ...names.map(n => [n, nice(n)])].map(([v, l]) => `<option value="${esc(v)}" ${v === cur ? 'selected' : ''}>${esc(l)}</option>`).join('');
}
function refreshSelects() {
  const names = [...app.meta.layers.map(l => l.name), ...[...app.cache.keys()].filter(k => k.startsWith('custom:'))];
  fillSelect($('more-layers'), names, '', [['', 'All layers…']]);
  fillSelect($('sx'), names, V.x); fillSelect($('sy'), names, V.y);
  fillSelect($('sc'), names, V.color, [['map', 'same as map']]); fillSelect($('sh'), names, V.height, [['none', 'same as map']]);
}
$('more-layers').onchange = e => { if (e.target.value) { V.map = e.target.value; e.target.value = ''; renderMap(); } };
$('sx').onchange = e => { V.x = e.target.value; renderScatter(true); };
$('sy').onchange = e => { V.y = e.target.value; renderScatter(true); };
$('sc').onchange = e => { V.color = e.target.value; renderScatter(false); };
$('sh').onchange = e => { V.height = e.target.value; render3d(); };
$('hs').oninput = e => { V.hscale = +e.target.value; render3d(); };

// ---------------------------------------------------------------- hover / pin / pixel inspector
let hoverTimer = null, hoverReq = 0, pixelData = { hover: null, pinned: null };
app.hover = flat => {
  app.hoverFlat = flat; app.hoverK = flat >= 0 ? app.flatToK[flat] : -1;
  scatter.drawOverlay(); if (mapView.hoverFlat !== flat) { mapView.hoverFlat = flat; mapView.draw(); }
  clearTimeout(hoverTimer);
  if (flat < 0 || app.hoverK < 0) { pixelData.hover = null; renderPixel(); return; }
  hoverTimer = setTimeout(async () => {
    const id = ++hoverReq, sp = await api.spectrum(flat);
    if (id === hoverReq) { pixelData.hover = { flat, ...sp }; renderPixel(); }
  }, 35);
};
app.pin = async flat => {
  app.pinned = flat; app.pinnedK = app.flatToK[flat];
  pixelData.pinned = app.pinnedK >= 0 ? { flat, ...(await api.spectrum(flat)) } : null;
  mapView.draw(); scatter.drawOverlay(); renderPixel();
};
function renderPixel() {
  const cur = pixelData.hover || pixelData.pinned;
  if (!app.meta) return;
  const wn = app.meta.proc_wn;
  pixelChart.set(wn, [
    { label: 'pinned', color: '#d6249f', width: 1.6, values: pixelData.pinned?.proc },
    { label: 'hover', color: '#1d2330', width: 1.3, values: pixelData.hover?.proc },
  ], [], app.marker ? [{ wn: app.marker, color: '#b7791f' }] : []);
  if (!cur) { $('pixel-title').textContent = 'Pixel · hover the map'; $('pixel-kv').innerHTML = '<div class="muted">Hover a pixel to see its spectrum; click to pin it (pink). Click a wavenumber on the spectrum to map that band.</div>'; return; }
  const r = Math.floor(cur.flat / app.W), c = cur.flat % app.W;
  $('pixel-title').textContent = `Pixel (${r}, ${c})${cur === pixelData.pinned ? ' · pinned' : ''}`;
  const v = cur.values || {};
  $('pixel-kv').innerHTML = KEY_VALUES.filter(k => k in v).map(k => {
    let val = v[k];
    if (k === 'label' || k === 'model_pred') val = val >= 0 ? (app.meta.label_names[val] ?? val) : '—';
    else val = fmt(val);
    return `<div class="kv"><span title="${esc(info(k))}">${esc(nice(k))}</span><span>${esc(val)}</span></div>`;
  }).join('');
}
function pickWavenumber(wn) {
  app.marker = wn;
  const name = 'custom:' + JSON.stringify({ kind: 'band', src: 'proc', wn: Math.round(wn * 10) / 10 });
  V.map = name; renderMap().then(refreshSelects); renderPixel();
  if (app.cmp) renderCompare(app.cmp);
}

// ---------------------------------------------------------------- selection & comparison
let cmpTimer = null;
app.selectionChanged = () => {
  let a = 0, b = 0; for (const s of app.sel) { if (s === 1) a++; else if (s === 2) b++; }
  app.nSel = a + b; app.nA = a; app.nB = b;
  if (colorsMap) mapView.setColors(colorsMap);
  if (colorsScatter && app.view === 'scatter') scatter.setColors(colorsScatter);
  if (app.view === '3d') render3d();
  clearTimeout(cmpTimer);
  cmpTimer = setTimeout(updateCompare, 150);
};
async function updateCompare() {
  if (app.nA < 2 || app.nB < 2) { app.cmp = null; renderCompare(null); return; }
  try { app.cmp = await api.compare(app.sel); renderCompare(app.cmp); }
  catch (e) { $('cmp').innerHTML = `<div class="muted">${esc(e.message)}</div>`; }
}
function renderCompare(c) {
  const el = $('cmp');
  const domain = app.invResult?.spectra;
  if (!c) {
    el.innerHTML = `<div class="box muted">${app.nA || app.nB ? `A ${app.nA} px · B ${app.nB} px. Lasso both groups to compare.` : 'Lasso group <b class="a">A</b> on the map, then Shift-drag group <b class="b">B</b>. You get the difference spectrum with error bars, the bands that separate them, and whether scatter or geometry differ between them.'}</div>` + (domain ? '<div class="box"><div class="muted">Fisher ratio per band: groups (red) vs classes (blue), log scale</div><div id="dom-chart"></div></div>' : '');
    cmpChart = null;
    if (domain) { domChart = new WnChart($('dom-chart'), { height: 140, log: true, onClick: wn => pickWavenumber(wn) });
      domChart.set(domain.wn, [{ label: 'group', color: '#c0392b', values: domain.group_F.map(v => Math.max(v, 1e-4)) }, { label: 'class', color: '#3056d3', values: domain.class_F.map(v => Math.max(v, 1e-4)) }]); }
    return;
  }
  const comp = g => c.composition?.[g] ? Object.entries(c.composition[g]).sort((x, y) => y[1] - x[1]).slice(0, 2).map(([k, v]) => `${esc(k)} ${v}`).join(', ') : '';
  const names = app.invResult?.groups || ['group A', 'group B'];
  const ksWarn = c.edge_ks_p < 0.05;
  el.innerHTML = `
    <div class="grp"><div class="g a"><b>A · ${esc(names[0])}</b>${c.n_px[0]} px · ${c.n_blocks[0]} blocks<br><span class="muted">${comp('A')}</span></div>
    <div class="g b"><b>B · ${esc(names[1])}</b>${c.n_px[1]} px · ${c.n_blocks[1]} blocks<br><span class="muted">${comp('B')}</span></div></div>
    <div class="box"><div class="muted">Difference A − B, processed spectra (95% CI, ${esc(c.unit)})</div><div id="cmp-chart"></div>
    <ul class="bands">${c.top.map(t => `<li><span class="wn">${t.wn.toFixed(0)}</span><span class="${t.higher_in === 'A' ? 'hi-a' : 'hi-b'}">${t.higher_in}↑</span><span>d=${t.d.toFixed(1)}</span><span class="muted">${esc(t.band || 'unassigned')}</span></li>`).join('') || (c.too_few_blocks ? '<li class="muted">Too few independent 16 px blocks (&lt;5 per group) for error bars: lasso larger regions.</li>' : '<li class="muted">No band separates them beyond the error bars.</li>')}</ul>
    <div class="muted" style="font-size:11px">Band names are approximate hints from the literature, not identifications.</div></div>
    <div class="box">${CMP_LAYERS.filter(k => c.layers[k]).map(k => `<div class="kv"><span title="${esc(info(k))}">${esc(nice(k))}</span><span><b class="a">${fmt(c.layers[k][0])}</b> · <b class="b">${fmt(c.layers[k][1])}</b></span></div>`).join('')}
    <div class="kv"><span>Distance-to-edge distributions</span><span>${ksWarn ? `<b style="color:var(--warn)">differ (KS p ${fmt(c.edge_ks_p)})</b>` : `match (KS p ${fmt(c.edge_ks_p)})`}</span></div>
    ${ksWarn ? '<button class="btn g2" id="match-edge" style="margin-top:6px">Match A and B on distance to edge</button>' : ''}</div>`;
  cmpChart = new WnChart($('cmp-chart'), { height: 150, onClick: wn => pickWavenumber(wn) });
  cmpChart.set(c.wn, [
    { label: 'hi', color: '#9aa3b2', width: 0.8, values: c.hi }, { label: 'lo', color: '#9aa3b2', width: 0.8, values: c.lo },
    { label: 'diff', color: '#1d2330', width: 2, values: c.diff }, { label: 'zero', color: '#c9ced6', width: 1, values: c.wn.map(() => 0) },
  ], [[1, 2, '#3056d31f']], c.top.slice(0, 3).map(t => ({ wn: t.wn, label: t.wn.toFixed(0) })).concat(app.marker ? [{ wn: app.marker, color: '#b7791f' }] : []));
  $('match-edge')?.addEventListener('click', async () => { app.sel.set(await api.matchEdge(app.sel)); app.selectionChanged(); toast('Groups subsampled so their distance-to-edge distributions match'); });
}

// ---------------------------------------------------------------- investigations rail
function renderStart() {
  app.inv = null;
  const card = v => `<div class="card ${v.locked ? 'locked' : ''}" data-id="${v.id}" title="${esc(v.locked ? 'Locked: ' + v.locked : 'Run this investigation')}">
    <div class="q">${esc(v.q)}</div><div class="w">${esc(v.w)}</div>
    ${v.tags.map(t => `<span class="tag ${t === 'run first' ? 'r' : ''}">${esc(t)}</span>`).join('')}${v.locked ? `<span class="tag g">🔒 ${esc(v.locked)}</span>` : ''}</div>`;
  $('rail').innerHTML = `<div class="hero"><b>What do you want to find out?</b>Pick a question. It sets up the views, computes the numbers with controls, picks two groups to compare, and drafts a verdict you can save.</div>
    <h3>Investigations</h3>${INVESTIGATIONS.filter(v => !v.locked).map(card).join('')}
    <h3>Unlocks with rat lung data</h3>${INVESTIGATIONS.filter(v => v.locked).map(card).join('')}
    <h3>Or explore freely</h3><div class="muted">Pick a layer above the map, lasso two regions, read the comparison on the right.</div>`;
  hint('Drag to lasso <b style="color:#f6b25a">A</b> · Shift-drag for <b style="color:#7fd0f0">B</b> · click a pixel to pin its spectrum');
}
$('rail').onclick = e => {
  const c = e.target.closest('.card'); if (c && !c.classList.contains('locked')) openInvestigation(c.dataset.id);
  if (e.target.closest('.back')) { app.invResult = null; renderStart(); renderCompare(app.cmp); }
};
function renderInvestigation(spec, r, running) {
  const steps = (spec.steps || []).map(([t, f], i) => {
    const res = r ? (() => { try { return f(r); } catch { return ''; } })() : '';
    return `<div class="${r ? 'done' : running ? 'run' : ''}" data-n="${i + 1}">${esc(t)}${res ? `<span class="res">${esc(res)}</span>` : ''}</div>`;
  }).join('');
  const ctl = r?.controls;
  const badge = (ok, t) => `<span class="badge ${ok ? 'ok' : 'no'}">${ok ? '✓' : '✗'} ${t}</span>`;
  $('rail').innerHTML = `<button class="back">← All investigations</button>
    <div class="inv-q">${esc(spec.q)}</div><div class="inv-why">${esc(spec.why)}</div>
    <div class="steps">${steps}</div>
    ${ctl && ctl.ok !== undefined ? `<div class="ctl">${ctl.ok === false ? `<span class="badge no">controls: ${esc(ctl.note || 'n/a')}</span>` : badge(ctl.positive, 'positive control fires') + badge(ctl.negative, 'negative control quiet')}</div>` : ''}
    ${r ? `<div class="verdict"><b>Draft verdict</b>${esc(r.verdict)}</div>
      <button class="btn" id="save-v">Save to log</button> <button class="btn g2" id="rerun">Re-run</button>
      <div class="muted" style="margin-top:8px">Computed in ${r.seconds}s · ${esc(r.numbers.split || '')}</div>`
      : running ? '<button class="btn" disabled><span class="spin"></span>Running…</button>' : ''}`;
  $('save-v')?.addEventListener('click', async () => {
    await api.note({ title: spec.q, text: r.verdict, data: { numbers: r.numbers, controls: r.controls, compare_top: app.cmp?.top } });
    toast('Saved to the session log'); refreshLog();
  });
  $('rerun')?.addEventListener('click', () => openInvestigation(spec.id));
}
async function openInvestigation(id) {
  const spec = INVESTIGATIONS.find(v => v.id === id);
  app.inv = id; renderInvestigation(spec, null, true);
  $('hint').innerHTML = '';
  const r = await busy('', () => api.investigate(id));
  if (!r) { renderInvestigation(spec, null, false); return; }
  app.invResult = r;
  applyMeta(r.meta);
  if (r.layers?.map && has(r.layers.map)) V.map = r.layers.map;
  if (r.layers?.x && has(r.layers.x)) V.x = r.layers.x;
  if (r.layers?.y && has(r.layers.y)) V.y = r.layers.y;
  V.color = 'label';
  refreshSelects();
  if (r.selection) app.sel.set(r.selection); else app.sel.fill(0);
  renderInvestigation(spec, r, false);
  await renderMap();
  app.selectionChanged();
  if (!r.selection) renderCompare(null);
  hint(r.selection ? 'Groups A and B were picked for you. Re-lasso to test your own.' : '');
  refreshLog();
}

// ---------------------------------------------------------------- data, preprocessing, classifier pills
function applyMeta(m) {
  app.meta = m; for (const k of [...app.cache.keys()]) if (!k.startsWith('custom:')) app.cache.delete(k);
  for (const k of [...app.cache.keys()]) app.cache.delete(k);
  const s = m.settings;
  $('pill-pre-v').textContent = `${s.wn_min.toFixed(0)}–${s.wn_max.toFixed(0)} · ${s.emsc ? 'EMSC' + (s.emsc_dispersive ? '+KK' : '') + (s.emsc_mie ? `+Mie${s.emsc_mie}` : '') : 'no EMSC'}${s.sg_window ? ` · SG${s.sg_window} d${s.sg_deriv}` : ''}${s.norm !== 'none' ? ' · ' + s.norm : ''}`;
  const cl = m.classifier;
  $('pill-model-v').textContent = cl ? `macro-F1 ${cl.val_macro_f1?.toFixed(2) ?? '–'}${cl.unseen_classes?.length ? ` · unseen: ${cl.unseen_classes.join(', ')}` : ''}` : 'not trained';
  $('pill-model').classList.toggle('warn', !!cl && (cl.split.startsWith('single') || cl.unseen_classes?.length > 0));
  $('pill-model').title = cl ? cl.split : 'Trained automatically by the investigations';
  $('pill-data-v').textContent = `${m.id} · ${m.n.toLocaleString()} px`;
  refreshSelects(); renderChips();
}
function renderStrip() {
  const cur = app.meta?.id, prefix = cur?.split(':')[0];
  const same = app.cubes.filter(c => c.id.split(':')[0] === prefix);
  const groups = [...new Set(same.map(c => c.id.split(':')[1].split('_')[0]))];
  const hues = ['#c9d7ee', '#eecfd3', '#d6ead9', '#efe2c6', '#e0d6f0', '#cfe6ea'];
  $('strip').innerHTML = same.map(c => { const short = c.id.split(':')[1]; const g = groups.indexOf(short.split('_')[0]);
    return `<button class="cube ${c.id === cur ? 'on' : ''}" data-id="${esc(c.id)}" style="background:${hues[g % hues.length]}" title="${esc(c.label)}">${esc(short)}</button>`; }).join('');
}
$('strip').onclick = e => { const id = e.target.dataset?.id; if (id && id !== app.meta?.id) loadCube(id); };

$('pill-data').onclick = () => {
  const p = $('pop-data'); p.hidden = !p.hidden; $('pop-pre').hidden = true;
  p.style.left = $('pill-data').getBoundingClientRect().left + 'px';
  const byPrefix = {};
  app.cubes.forEach(c => (byPrefix[c.id.split(':')[0]] ||= []).push(c));
  const label = { pcuk: 'PCUK2023 prostate TMA', synth: 'Synthetic (known edge scatter)', tok: 'Breast TMA (spectral-tokenization)', std: 'Explorer format' };
  p.innerHTML = `<h5>Datasets</h5>${Object.entries(byPrefix).map(([k, l]) => `<div style="margin-bottom:8px"><div class="muted">${esc(label[k] || k)}</div>${l.map(c => `<button class="lchip" data-id="${esc(c.id)}" style="margin:3px 3px 0 0">${esc(c.id.split(':')[1])}</button>`).join('')}</div>`).join('')}
    <label class="muted"><input type="checkbox" id="rgb-toggle" ${app.showRgb ? 'checked' : ''}> show H&E / visible image under the map</label>`;
  p.onclick = e => { const id = e.target.dataset?.id; if (id) { p.hidden = true; loadCube(id); } };
  $('rgb-toggle').onchange = e => { app.showRgb = e.target.checked; colorsMap && mapView.setColors(colorsMap); };
};

const PRE = [
  ['wn_min', 'Range from (cm⁻¹)', 'number'], ['wn_max', 'Range to (cm⁻¹)', 'number'],
  ['emsc', 'EMSC scatter/baseline model', 'check', 'Fits polynomial baseline + reference spectrum per pixel.'],
  ['emsc_dispersive', '+ dispersive (KK) term', 'check', 'Models the RMieS-type band distortion; gives the Scatter (KK term) map.'],
  ['emsc_mie', '+ Mie components', 'number', 'van de Hulst basis, 0 = off.'], ['emsc_poly', 'Baseline polynomial order', 'number'],
  ['sg_window', 'Savitzky–Golay window (0 = off)', 'number'], ['sg_deriv', 'SG derivative', 'number'],
  ['norm', 'Normalisation', ['none', 'vector', 'snv', 'amide1', 'minmax']],
];
$('pill-pre').onclick = () => {
  const p = $('pop-pre'); p.hidden = !p.hidden; $('pop-data').hidden = true;
  p.style.left = $('pill-pre').getBoundingClientRect().left + 'px';
  const s = app.meta.settings;
  p.innerHTML = `<h5>Preprocessing</h5><div class="form">${PRE.map(([k, l, t, h]) => `<label for="pre-${k}">${l}</label>${
    t === 'check' ? `<input type="checkbox" id="pre-${k}" ${s[k] ? 'checked' : ''}>` : Array.isArray(t) ? `<select id="pre-${k}">${t.map(o => `<option ${o === s[k] ? 'selected' : ''}>${o}</option>`).join('')}</select>` : `<input type="number" id="pre-${k}" value="${s[k]}">`}${h ? `<div class="help">${h}</div>` : ''}`).join('')}</div>
    <div style="margin-top:10px;display:flex;gap:6px"><button class="btn" id="pre-apply">Apply</button><button class="btn g2" id="pre-pin" title="Use the pinned pixel as the EMSC reference">Reference = pinned pixel</button></div>
    <div class="muted" style="margin-top:8px">Every applied setting is written to the session log.</div>`;
  const read = () => Object.fromEntries(PRE.map(([k, , t]) => { const e = $('pre-' + k); return [k, t === 'check' ? e.checked : t === 'number' ? +e.value : e.value]; }));
  $('pre-apply').onclick = () => applySettings(read());
  $('pre-pin').onclick = () => app.pinned >= 0 ? applySettings({ ...read(), emsc_ref: 'pixel:' + app.pinned }) : toast('Pin a pixel first (click it on the map)', true);
};
async function applySettings(patch) {
  $('pop-pre').hidden = true;
  await busy('Preprocessing', async () => {
    applyMeta(await api.preprocess({ ...app.meta.settings, ...patch }));
    await renderMap(); app.selectionChanged();
    if (app.pinned >= 0) app.pin(app.pinned);
    refreshLog();
  });
}
document.addEventListener('click', e => {
  for (const id of ['pop-pre', 'pop-data']) if (!$(id).hidden && !$(id).contains(e.target) && !e.target.closest('.pill')) $(id).hidden = true;
});

async function loadCube(id) {
  await busy('Loading ' + id, async () => {
    const m = await api.load(id, {});
    app.H = m.H; app.W = m.W; app.n = m.n;
    app.tissueIdx = await api.tissueIdx();
    app.flatToK = new Int32Array(m.H * m.W).fill(-1);
    app.tissueIdx.forEach((f, k) => { app.flatToK[f] = k; });
    app.sel = new Uint8Array(m.n); app.nSel = app.nA = app.nB = 0; app.cmp = null;
    app.pinned = app.pinnedK = -1; pixelData = { hover: null, pinned: null }; app.marker = null;
    app.rgb = m.has_rgb ? await api.rgb() : null;
    app.cache.clear();
    applyMeta(m); renderStrip();
    V.map = has('label') ? 'label' : 'emsc_dispersive_rel'; V.color = has('label') ? 'label' : 'map';
    mapView.reset(); scatter.reset();
    await renderMap(); renderPixel(); renderCompare(null);
    if (app.inv) openInvestigation(app.inv);
    refreshLog();
  });
}

// ---------------------------------------------------------------- log
async function refreshLog() {
  const rows = (await api.log()).filter(r => ['load', 'view_settings', 'investigation', 'note', 'classifier'].includes(r.event)).slice(-14).reverse();
  const t = r => r.t.slice(11, 16);
  $('log').innerHTML = rows.map(r => {
    if (r.event === 'note') return `<div><b>${t(r)} saved</b> · ${esc(r.title)}</div>`;
    if (r.event === 'investigation') return `<div>${t(r)} investigation <b>${esc(r.id)}</b> on ${esc(r.cube)}</div>`;
    if (r.event === 'load') return `<div>${t(r)} loaded ${esc(r.cube)}</div>`;
    if (r.event === 'classifier') return `<div>${t(r)} classifier: macro-F1 ${fmt(r.val_macro_f1)}</div>`;
    return `<div>${t(r)} settings ${esc(r.settings.wn_min)}–${esc(r.settings.wn_max)}, EMSC ${r.settings.emsc ? 'on' : 'off'}</div>`;
  }).join('');
}
$('export').onclick = async () => {
  const md = await api.report();
  const a = document.createElement('a'); a.href = URL.createObjectURL(new Blob([md], { type: 'text/markdown' }));
  a.download = `spectral-explorer-report-${new Date().toISOString().slice(0, 16).replace(':', '')}.md`; a.click();
};

// ---------------------------------------------------------------- tools & keys
function setGroup(g) { app.lassoGroup = g; $('tool-a').classList.toggle('on', g === 1); $('tool-b').classList.toggle('on', g === 2); }
$('tool-a').onclick = () => setGroup(1); $('tool-b').onclick = () => setGroup(2);
const clearSel = () => { app.sel?.fill(0); app.selectionChanged(); };
$('tool-clear').onclick = clearSel;
$('tool-help').onclick = () => { $('help').hidden = false; };
$('help-close').onclick = () => { $('help').hidden = true; };
window.addEventListener('keydown', e => {
  if (['INPUT', 'SELECT'].includes(e.target.tagName)) return;
  const k = e.key.toLowerCase();
  if (k === 'c') clearSel(); if (k === 'a') setGroup(1); if (k === 'b') setGroup(2);
  if (k === 'h') $('help').hidden = !$('help').hidden;
  if (k === 'm') setView('map'); if (k === 'p') setView('scatter'); if (k === '3') setView('3d');
  if (k === 'escape') { $('help').hidden = true; $('pop-pre').hidden = true; $('pop-data').hidden = true; }
});

// ---------------------------------------------------------------- start
renderStart(); renderPixel();
api.cubes().then(list => {
  app.cubes = list;
  const first = list.find(c => c.id.startsWith('pcuk:')) || list.find(c => !c.id.startsWith('synth:')) || list[0];
  if (first) loadCube(first.id);
}).catch(e => toast('Backend not reachable: ' + e.message, true, 10000));
