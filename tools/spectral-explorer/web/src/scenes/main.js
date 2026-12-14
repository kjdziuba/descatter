import './style.css';

const BASE = '/scenes-data/';
const stage = document.getElementById('stage');
const tabs = [...document.querySelectorAll('#tabs a')];
const loaders = {
  steps: () => import('./steps.js'),
  learning: () => import('./learning.js'),
  cube: () => import('./cube.js'),
  pipelines: () => import('./pipelines.js'),
};
const mounted = {};
let manifest = null;

async function show(name) {
  if (!loaders[name]) name = 'steps';
  tabs.forEach(t => t.classList.toggle('on', t.dataset.scene === name));
  for (const [k, v] of Object.entries(mounted)) v.style.display = k === name ? '' : 'none';
  if (!mounted[name]) {
    const root = document.createElement('div'); root.className = 'scene';
    root.innerHTML = '<div class="loading">Loading…</div>';
    stage.appendChild(root); mounted[name] = root;
    try {
      const mod = await loaders[name]();
      root.innerHTML = '';
      await mod.mount(root, BASE, manifest);
    } catch (e) {
      root.innerHTML = `<div class="loading">This scene has not been computed for this dataset (${e.message}).</div>`;
      console.error(e);
    }
  }
  window.dispatchEvent(new Event('resize'));
}

tabs.forEach(t => t.addEventListener('click', () => { location.hash = t.dataset.scene; }));
addEventListener('hashchange', () => show(location.hash.slice(1)));

(async () => {
  manifest = await (await fetch(BASE + 'manifest.json')).json();
  document.getElementById('dataset').textContent = manifest.title;
  show(location.hash.slice(1) || 'steps');
})();
