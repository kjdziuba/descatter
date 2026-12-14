// Scene 3: the measured cube (rows x columns x wavenumber) as a 3D block you can cut open.
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { Plot, C, el, seg, tip, fmt, bandName, seq, div } from './plot.js';

const VS = `out vec3 vPos; void main(){ vPos = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;
const FS = `
precision highp float; precision highp sampler3D;
uniform sampler3D vol; uniform sampler2D mask; uniform sampler2D cmap;
uniform vec3 camLocal; uniform vec3 cmin; uniform vec3 cmax; uniform vec3 dims;
uniform int mode; uniform int signedv; uniform float tissueOnly; uniform float gain;
in vec3 vPos;
layout(location = 0) out highp vec4 outColor;
vec2 hitBox(vec3 o, vec3 d, vec3 bmin, vec3 bmax){
  vec3 inv = 1.0 / d; vec3 t0 = (bmin - o) * inv; vec3 t1 = (bmax - o) * inv;
  vec3 a = min(t0, t1); vec3 b = max(t0, t1);
  return vec2(max(max(a.x, a.y), a.z), min(min(b.x, b.y), b.z));
}
vec3 colour(float v){ return texture(cmap, vec2(v, 0.5)).rgb; }
void main(){
  vec3 o = camLocal; vec3 d = normalize(vPos - camLocal);
  vec3 bmin = cmin - 0.5; vec3 bmax = cmax - 0.5;
  vec2 t = hitBox(o, d, bmin, bmax);
  if (t.x > t.y) discard;
  t.x = max(t.x, 0.0);
  float stepLen = 0.5 / max(dims.x, max(dims.y, dims.z));
  int n = int((t.y - t.x) / stepLen) + 2;
  vec3 p = o + d * (t.x + 1e-4);
  if (mode == 0) {
    for (int i = 0; i < 2048; i++) {
      if (i >= n) break;
      vec3 q = p + 0.5;
      if (tissueOnly < 0.5 || texture(mask, q.xy).r > 0.5) {
        float v = texture(vol, q).r;
        float shade = 0.8;
        if (i == 0) {
          vec3 dd = min(abs(p - bmin), abs(p - bmax));
          shade = (dd.z <= dd.x && dd.z <= dd.y) ? 1.0 : (dd.x < dd.y ? 0.82 : 0.68);
        }
        outColor = vec4(colour(v) * shade, 1.0);
        return;
      }
      p += d * stepLen;
    }
    discard;
  } else {
    float best = 0.0; float bestv = signedv == 1 ? 0.5 : 0.0;
    for (int i = 0; i < 2048; i++) {
      if (i >= n) break;
      vec3 q = p + 0.5;
      if (tissueOnly < 0.5 || texture(mask, q.xy).r > 0.5) {
        float v = texture(vol, q).r;
        float s = signedv == 1 ? abs(v - 0.5) * 2.0 : v;
        if (s > best) { best = s; bestv = v; }
      }
      p += d * stepLen;
    }
    if (best < 0.03) discard;
    outColor = vec4(colour(bestv), clamp(best * gain, 0.0, 1.0));
  }
}`;

function cmapTexture(fn) {
  const a = new Uint8Array(256 * 4);
  for (let i = 0; i < 256; i++) { const c = fn(i / 255); a.set([c[0] * 255, c[1] * 255, c[2] * 255, 255], 4 * i); }
  const t = new THREE.DataTexture(a, 256, 1); t.needsUpdate = true; t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearFilter; return t;
}
// dark -> blue -> white, so the block reads like a lit object
const blockRamp = v => { const c = seq(v * 1.05); const w = Math.max(0, v - 0.85) / 0.15; return c.map(u => u * (1 - w) + w); };

const MODES = {
  measured: { label: 'measured', signed: false, note: 'The absorbance as recorded. Move the top to 1462 cm⁻¹ (a wax band) to see where paraffin is left.' },
  chemistry: { label: 'after scatter correction', signed: false, note: 'What is left after subtracting the fitted baseline and the scatter-shaped distortion. Tissue only.' },
  scatter: { label: 'what the correction removed', signed: true, note: 'The scatter-shaped part the correction subtracted. Red pushes absorbance up, blue pushes it down. Real scatter should sit at tissue edges and holes. Where it lights up inside the tissue, in structures whose chemistry differs from the average (round bodies such as corpora amylacea, for example), the correction is probably removing real chemistry, because it measures everything against the average spectrum.' },
};

export async function mount(root, base) {
  const d = await (await fetch(base + 'cube.json')).json();
  const [W, H, Z] = d.dims, wn = d.wn;
  const vols = {};
  await Promise.all(d.volumes.map(async v => { vols[v] = new Uint8Array(await (await fetch(base + `cube_${v}.bin`)).arrayBuffer()); }));
  const maskImg = await new Promise(r => { const im = new Image(); im.onload = () => r(im); im.src = d.mask; });
  const mc = document.createElement('canvas'); mc.width = W; mc.height = H; const mg = mc.getContext('2d'); mg.drawImage(maskImg, 0, 0);
  const mdata = mg.getImageData(0, 0, W, H).data, mask = new Uint8Array(W * H);
  for (let i = 0; i < W * H; i++) mask[i] = mdata[4 * i];

  root.style.gridTemplateRows = 'auto auto 1fr';
  const head = el('div', { class: 'headline' }), sub = el('div', { class: 'sub' });
  const [eS, iS] = d.scatter_edge_vs_inside;
  const st = d.strongest_5pct, tc = st?.top_class_inside, fr = d.full_res, hs = fr?.hotspot;
  head.textContent = hs ? `In core ${d.id.split(':').pop()}, ${Math.round(hs.share * 100)}% of the strongest scatter-shaped values sit on ${hs.name.toLowerCase()}, ` +
      `which make up ${(hs.share_of_tissue * 100).toFixed(1)}% of the tissue. Leaving them out, the term is ${hs.edge_inside_ratio_without?.toFixed(1)} times larger at tissue edges than inside ` +
      `(${fr.edge_inside_ratio.toFixed(1)} with them; medians at full resolution, edge = within 1 pixel, inside = 4 or more pixels in): the correction is probably treating their different chemistry as scatter.`
    : fr ? `In core ${d.id.split(':').pop()}, the scatter-shaped term is ${fr.edge_inside_ratio.toFixed(1)} times larger at tissue edges than inside (medians at full resolution, edge = within 1 pixel, inside = 4 or more pixels in).`
    : eS != null && iS ? `In core ${d.id.split(':').pop()}, the scatter-shaped term is typically ${(eS / iS).toFixed(1)} times larger at the tissue edge than inside` +
    (st && st.inside_share > 0.2 ? `, but ${Math.round(st.inside_share * 100)}% of its strongest values sit 4 or more pixels inside the tissue` +
      (tc && tc.share > 1.5 * tc.share_of_tissue ? `, mostly on ${tc.name.toLowerCase()} (${Math.round(tc.share * 100)}% of those, against ${Math.round(tc.share_of_tissue * 100)}% of the annotated tissue). There the correction is likely removing chemistry, not scatter.` : '.') : '.')
    : `Core ${d.id.split(':').pop()} as a block: rows × columns × wavenumber.`;
  sub.textContent = `The block is the whole measurement: the floor and walls are images and spectra, height is wavenumber from ${Math.round(wn[0])} cm⁻¹ (bottom) up. ` +
    `Move the top down through the bands, or cut in from the side, to see inside. Click the block for the spectrum through that point. ${d.downsample > 1 ? `Shown at 1/${d.downsample} resolution.` : ''}`;
  const main = el('div', { style: 'display:grid;grid-template-columns:1fr 400px;min-height:0;border-top:1px solid #2a2a2a' });
  const view = el('div', { class: 'panel' }), side = el('div', { class: 'panel', style: 'display:grid;grid-template-rows:auto minmax(220px,1fr);overflow:auto' });
  main.append(view, side); root.append(head, sub, main);

  // ---- three.js
  let mode = 'measured', topWn = 1655;
  const renderer = new THREE.WebGLRenderer({ antialias: true }); renderer.setPixelRatio(devicePixelRatio); renderer.setClearColor(0x141414);
  renderer.domElement.className = 'gl'; view.append(renderer.domElement);
  const overlay = el('div', { class: 'overlay' }); view.append(overlay);
  const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(35, 1, 0.01, 50);
  camera.position.set(2.3, 1.9, 2.8);
  const controls = new OrbitControls(camera, renderer.domElement); controls.enableDamping = true; controls.target.set(0, -0.05, 0);
  const tex3 = {};
  for (const [k, a] of Object.entries(vols)) {
    const t = new THREE.Data3DTexture(a, W, H, Z); t.format = THREE.RedFormat; t.type = THREE.UnsignedByteType;
    t.minFilter = THREE.LinearFilter; t.magFilter = THREE.LinearFilter; t.unpackAlignment = 1; t.needsUpdate = true; tex3[k] = t;
  }
  const mtex = new THREE.DataTexture(mask, W, H, THREE.RedFormat); mtex.needsUpdate = true;
  const cmaps = { seq: cmapTexture(blockRamp), div: cmapTexture(v => div((v - 0.5) * 2)) };
  const zfrac = w => (w - wn[0]) / (wn[Z - 1] - wn[0]);
  const uni = {
    vol: { value: tex3.measured }, mask: { value: mtex }, cmap: { value: cmaps.seq },
    camLocal: { value: new THREE.Vector3() }, cmin: { value: new THREE.Vector3(0, 0, 0) }, cmax: { value: new THREE.Vector3(1, 1, zfrac(1655)) },
    dims: { value: new THREE.Vector3(W, H, Z) }, mode: { value: 0 }, signedv: { value: 0 }, tissueOnly: { value: 0 }, gain: { value: 1.6 },
  };
  const mat = new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: FS, uniforms: uni, side: THREE.BackSide, transparent: true, glslVersion: THREE.GLSL3 });
  const box = new THREE.Mesh(new THREE.BoxGeometry(1, 1, 1), mat);
  const s = 1.5 / Math.max(W, H);
  box.scale.set(W * s, H * s, 1.0);
  box.rotation.x = -Math.PI / 2;   // wavenumber (texture depth) points up
  scene.add(box);
  const outline = new THREE.LineSegments(new THREE.EdgesGeometry(new THREE.BoxGeometry(1, 1, 1)), new THREE.LineBasicMaterial({ color: 0x3a3a3a }));
  box.add(outline);
  // wavenumber ticks on one vertical edge
  const ticks = [1000, 1200, 1400, 1600, 1800].filter(v => v >= wn[0] && v <= wn[Z - 1]);
  const tickEls = ticks.map(v => { const e = el('div', { class: 'axlab' }, `${v}`); overlay.append(e); return { v, e }; });
  const topLab = el('div', { class: 'axlab', style: 'color:#efefef' }); overlay.append(topLab);
  const unitLab = el('div', { class: 'axlab' }, 'cm⁻¹'); overlay.append(unitLab);
  function place() {
    const r = view.getBoundingClientRect();
    const at = (x, y, z, e, dx = 0) => {
      const v = box.localToWorld(new THREE.Vector3(x, y, z)).project(camera);
      e.style.left = ((v.x + 1) / 2 * r.width + dx) + 'px'; e.style.top = ((1 - v.y) / 2 * r.height) + 'px';
    };
    // put the scale on the vertical edge that appears furthest left
    let cx = 0, cy = 0, bestX = Infinity;
    for (const ex of [uni.cmin.value.x - 0.5, uni.cmax.value.x - 0.5]) for (const ey of [uni.cmin.value.y - 0.5, uni.cmax.value.y - 0.5]) {
      const v = box.localToWorld(new THREE.Vector3(ex, ey, 0)).project(camera);
      if (v.x < bestX) { bestX = v.x; cx = ex; cy = ey; }
    }
    for (const { v, e } of tickEls) at(cx, cy, zfrac(v) - 0.5, e, -26);
    at(cx, cy, uni.cmax.value.z - 0.5, topLab, -30);
    at(cx, cy, 0.5, unitLab, -26);
    unitLab.style.top = (parseFloat(unitLab.style.top) - 16) + 'px';
    topLab.textContent = `← top: ${Math.round(topWn)} cm⁻¹`;
    topLab.style.transform = 'translate(-100%, -50%)';
  }
  function resize() {
    const r = view.getBoundingClientRect(); if (!r.width) return;
    renderer.setSize(r.width, r.height, false); renderer.domElement.style.width = r.width + 'px'; renderer.domElement.style.height = r.height + 'px';
    camera.aspect = r.width / r.height; camera.updateProjectionMatrix();
  }
  new ResizeObserver(resize).observe(view); resize();
  let spin = false;
  controls.addEventListener('start', () => { spin = false; });
  (function loop() {
    requestAnimationFrame(loop);
    if (spin) { const a = 0.003, p = camera.position, x = p.x, z = p.z; p.x = x * Math.cos(a) - z * Math.sin(a); p.z = x * Math.sin(a) + z * Math.cos(a); }
    controls.update(); box.updateMatrixWorld();
    uni.camLocal.value.copy(box.worldToLocal(camera.position.clone()));
    renderer.render(scene, camera); place();
  })();

  // ---- picking: march the same ray on the CPU
  let picked = null;
  function pick(e) {
    const r = renderer.domElement.getBoundingClientRect();
    const ndc = new THREE.Vector2((e.clientX - r.left) / r.width * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
    const ray = new THREE.Raycaster(); ray.setFromCamera(ndc, camera);
    const o = box.worldToLocal(ray.ray.origin.clone()), far = box.worldToLocal(ray.ray.origin.clone().add(ray.ray.direction));
    const dir = far.sub(o).normalize();
    const bmin = uni.cmin.value.clone().subScalar(0.5), bmax = uni.cmax.value.clone().subScalar(0.5);
    let t0 = -Infinity, t1 = Infinity;
    for (const a of ['x', 'y', 'z']) {
      const inv = 1 / dir[a]; let ta = (bmin[a] - o[a]) * inv, tb = (bmax[a] - o[a]) * inv;
      if (ta > tb) [ta, tb] = [tb, ta]; t0 = Math.max(t0, ta); t1 = Math.min(t1, tb);
    }
    if (t0 > t1) return null;
    const step = 0.5 / Math.max(W, H, Z);
    for (let t = Math.max(0, t0) + 1e-4; t < t1; t += step) {
      const p = o.clone().addScaledVector(dir, t).addScalar(0.5);
      const x = Math.min(W - 1, Math.floor(p.x * W)), y = Math.min(H - 1, Math.floor(p.y * H));
      if (uni.tissueOnly.value < 0.5 || mask[y * W + x] > 127) return { x, y, z: p.z };
    }
    return null;
  }
  renderer.domElement.addEventListener('click', e => { const p = pick(e); if (p) { picked = p; drawChart(); } });
  renderer.domElement.addEventListener('pointermove', e => {
    const p = pick(e);
    if (!p) return tip(null);
    const w = wn[0] + p.z * (wn[Z - 1] - wn[0]);
    tip(`row ${p.y * d.downsample}, column ${p.x * d.downsample}<div class="k">${mask[p.y * W + p.x] > 127 ? 'tissue' : 'outside tissue'} · ${Math.round(w)} cm⁻¹ ${bandName(w)}</div><div class="k">click for this spectrum</div>`, e);
  });
  renderer.domElement.addEventListener('pointerleave', () => tip(null));

  // ---- side panel
  const ctl = el('div', {});
  const noteEl = el('p');
  const mkRange = (label, min, max, val, stepv, on, fmtv) => {
    const out = el('span', { class: 'num', style: 'text-align:right;color:#efefef' });
    const inp = el('input', { type: 'range', min, max, value: val, step: stepv });
    inp.addEventListener('input', () => { on(+inp.value); out.textContent = fmtv(+inp.value); });
    out.textContent = fmtv(val);
    return { row: el('div', { class: 'range' }, el('span', {}, label), inp, out), inp, out };
  };
  const rTop = mkRange('Top of the block', wn[0] + 5, wn[Z - 1], topWn, 1, v => { topWn = v; uni.cmax.value.z = zfrac(v); bandOut.textContent = bandName(v) || ' '; drawChart(); }, v => `${Math.round(v)} cm⁻¹`);
  const bandOut = el('p', { style: 'margin:0 0 6px 128px;color:#9c9c9c' }, bandName(topWn));
  const rRow = mkRange('Cut from the front', 0, 0.95, 0, 0.01, v => { uni.cmax.value.y = 1 - v; }, v => `${Math.round(v * H * d.downsample)} rows`);
  const rCol = mkRange('Cut from the side', 0, 0.95, 0, 0.01, v => { uni.cmin.value.x = v; }, v => `${Math.round(v * W * d.downsample)} columns`);
  const legend = el('div', { class: 'legend', style: 'margin-top:8px' });
  function setMode(k) {
    mode = k; const m = MODES[k];
    uni.vol.value = tex3[k]; uni.signedv.value = m.signed ? 1 : 0; uni.cmap.value = m.signed ? cmaps.div : cmaps.seq;
    uni.tissueOnly.value = k === 'measured' ? (hideWax ? 1 : 0) : 1;
    noteEl.textContent = m.note + (k === 'measured' && d.background_empty > 0.5 ? ' Most pixels outside the tissue are stored as zeros in these files; the strips of paraffin that remain show at the sides of the block.' : '');
    const [lo, hi] = d.ranges[k];
    legend.innerHTML = '';
    legend.append(el('span', {}, m.signed ? `${fmt(lo)} (down)` : fmt(lo), el('span', { class: 'ramp', style: `background:${m.signed ? 'linear-gradient(90deg,#338ced,#383838,#eb6263)' : 'linear-gradient(90deg,#0e3d7e,#338ced,#9dc8f7,#ffffff)'}` }), m.signed ? `${fmt(hi)} (up)` : `${fmt(hi)}${k === 'measured' ? ' absorbance' : ''}`));
    drawChart();
  }
  let hideWax = false;
  ctl.append(
    el('div', { class: 'box' }, el('h4', {}, 'What the block shows'),
      el('div', { class: 'controls', style: 'padding:0' }, seg('', Object.entries(MODES).map(([k, m]) => [k, m.label]), mode, setMode)),
      noteEl, legend),
    el('div', { class: 'box' }, el('h4', {}, 'Cut it open'), rTop.row, bandOut, rRow.row, rCol.row,
      el('div', { class: 'controls', style: 'padding:4px 0 0' },
        seg('Style', [['0', 'solid block'], ['1', 'glow']], '0', k => { uni.mode.value = +k; }),
        el('p', { style: 'margin:2px 0 6px;font-size:11.5px' }, 'Glow shows the strongest value along each line of sight, so you see through the block.'),
        seg('', [['wax', 'hide the wax around the tissue']], null, () => { hideWax = !hideWax; setMode(mode); }),
        seg('', [['spin', 'turn slowly']], null, () => { spin = !spin; }))),
  );
  const chartBox = el('div', { class: 'chart' }), chartTitle = el('div', { class: 'ptitle' });
  chartBox.append(chartTitle);
  side.append(ctl, chartBox);
  const plot = new Plot(chartBox, { xlabel: 'wavenumber, cm⁻¹', xrev: true, pad: [52, 14, 34, 52] });
  const deq = (k, v) => { const [lo, hi] = d.ranges[k]; return MODES[k].signed ? (v - 128) / 127 * hi : lo + v / 255 * (hi - lo); };
  const column = (k, x, y) => {
    const out = new Float32Array(Z);
    if (k === 'scatter' && d.scatter_coef) { const c = d.scatter_coef[y][x]; for (let z = 0; z < Z; z++) out[z] = c * d.scatter_basis[z]; return out; }
    const a = vols[k]; for (let z = 0; z < Z; z++) out[z] = deq(k, a[z * H * W + y * W + x]); return out;
  };
  const medCache = {};
  function median(k) {
    if (medCache[k]) return medCache[k];
    const idx = []; for (let i = 0; i < W * H; i += 3) if (mask[i] > 127) idx.push(i);
    if (k === 'scatter' && d.scatter_coef) {
      const cs = idx.map(i => d.scatter_coef[Math.floor(i / W)][i % W]).sort((a, b) => a - b), c = cs[cs.length >> 1];
      return (medCache[k] = Float32Array.from(d.scatter_basis, v => v * c));
    }
    const out = new Float32Array(Z), tmp = new Float32Array(idx.length);
    for (let z = 0; z < Z; z++) { idx.forEach((i, j) => { tmp[j] = vols[k][z * H * W + i]; }); tmp.sort(); out[z] = deq(k, tmp[tmp.length >> 1]); }
    return (medCache[k] = out);
  }
  function drawChart() {
    const med = median(mode), cur = picked ? column(mode, picked.x, picked.y) : null;
    const all = [...med, ...(cur || [])];
    let lo = Math.min(...all), hi = Math.max(...all); if (MODES[mode].signed) { const m = Math.max(Math.abs(lo), Math.abs(hi)); lo = -m; hi = m; }
    const pad = (hi - lo) * 0.08 || 1;
    plot.ylabel = mode === 'measured' ? 'absorbance' : mode === 'chemistry' ? 'absorbance, corrected' : 'removed absorbance';
    plot.setDomain(wn[0], wn[Z - 1], lo - pad, hi + pad);
    plot.draw = p => {
      p.axes();
      for (const [a, b] of d.cut || []) p.shade(Math.max(a, wn[0]), Math.min(b, wn[Z - 1]), 'wax region');
      p.line(wn, med, '#6e6e6e', 1.5);
      if (cur) p.line(wn, cur, '#efefef', 1.8);
      p.vline(topWn, C.s[1], `top ${Math.round(topWn)}`);
      p.text('median of all tissue', p.w - 18, 62, '#9c9c9c', 'right');
      if (cur) p.text('clicked point', p.w - 18, 78, '#efefef', 'right');
    };
    chartTitle.innerHTML = picked ? `<b>Spectrum at row ${picked.y * d.downsample}, column ${picked.x * d.downsample}</b> · click here to move the top` : '<b>Click the block</b> for the spectrum there';
    plot.render();
  }
  plot.cv.addEventListener('click', e => {
    const r = plot.cv.getBoundingClientRect(), v = Math.max(wn[0] + 5, Math.min(wn[Z - 1], plot.invX(e.clientX - r.left)));
    rTop.inp.value = v; rTop.inp.dispatchEvent(new Event('input'));
  });
  plot.cv.style.cursor = 'pointer';
  setMode('measured');
}
