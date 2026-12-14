// Thin client for the local backend. Everything goes to the same origin (127.0.0.1).
async function check(r) {
  if (!r.ok) {
    let msg = r.statusText;
    try { msg = (await r.json()).detail || msg; } catch {}
    throw new Error(msg);
  }
  return r;
}
const post = (url, body) => fetch(url, {
  method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body ?? {}),
}).then(check);

export const api = {
  cubes: () => fetch('/api/cubes').then(check).then(r => r.json()),
  rescan: () => post('/api/rescan').then(r => r.json()),
  load: (id, settings) => post('/api/load', { id, settings }).then(r => r.json()),
  preprocess: s => post('/api/preprocess', s).then(r => r.json()),
  refitPca: () => post('/api/refit_pca').then(r => r.json()),
  classify: () => post('/api/classify').then(r => r.json()),
  snapshot: () => post('/api/snapshot').then(r => r.json()),
  clearSnapshot: () => post('/api/clear_snapshot').then(r => r.json()),
  tissueIdx: () => fetch('/api/tissue_idx').then(check).then(r => r.arrayBuffer()).then(b => new Int32Array(b)),
  rgb: () => fetch('/api/rgb').then(check).then(r => r.arrayBuffer()).then(b => new Uint8Array(b)),
  layer: name => fetch('/api/layer/' + encodeURIComponent(name)).then(check).then(r => r.arrayBuffer()).then(b => new Float32Array(b)),
  dynamic: body => post('/api/layer_dynamic', body).then(r => r.arrayBuffer()).then(b => new Float32Array(b)),
  spectrum: flat => fetch('/api/spectrum/' + flat).then(check).then(r => r.json()),
  compare: (sel, src = 'proc') => fetch('/api/compare?src=' + src, { method: 'POST', body: sel }).then(check).then(r => r.json()),
  matchEdge: sel => fetch('/api/match_edge', { method: 'POST', body: sel }).then(check).then(r => r.arrayBuffer()).then(b => new Uint8Array(b)),
  investigate: id => post('/api/investigate/' + id).then(r => r.json()),
  note: body => post('/api/note', body).then(r => r.json()),
  report: () => fetch('/api/report').then(check).then(r => r.text()),
  log: () => fetch('/api/log').then(check).then(r => r.json()),
  stats: sel => fetch('/api/stats', { method: 'POST', body: sel }).then(check).then(r => r.json()),
};
