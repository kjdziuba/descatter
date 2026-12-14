import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

const MAX_SIDE = 400;   // downsample large slides for the 3D view only

export class SurfaceView {
  constructor(el, app) {
    this.el = el; this.app = app;
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setPixelRatio(devicePixelRatio);
    this.renderer.setClearColor(0xf6f7f9);
    el.appendChild(this.renderer.domElement);
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(40, 1, 0.01, 100);
    this.camera.position.set(0, -1.6, 1.3);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.addEventListener('change', () => this.render());
    this.scene.add(new THREE.AmbientLight(0xffffff, 0.75));
    const dl = new THREE.DirectionalLight(0xffffff, 0.9); dl.position.set(1, -1, 2); this.scene.add(dl);
    this.mesh = null; this.heightScale = 0.35;
    this.ray = new THREE.Raycaster();
    let down = null;
    this.renderer.domElement.addEventListener('pointerdown', e => { down = [e.clientX, e.clientY]; });
    this.renderer.domElement.addEventListener('pointerup', e => {
      if (!down || Math.hypot(e.clientX - down[0], e.clientY - down[1]) > 3 || !this.mesh) return;
      const r = this.renderer.domElement.getBoundingClientRect();
      const p = new THREE.Vector2(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1);
      this.ray.setFromCamera(p, this.camera);
      const hit = this.ray.intersectObject(this.mesh)[0];
      if (hit?.uv) {
        const c = Math.min(app.W - 1, Math.floor(hit.uv.x * app.W)), rr = Math.min(app.H - 1, Math.floor((1 - hit.uv.y) * app.H));
        if (app.flatToK[rr * app.W + c] >= 0) app.pin(rr * app.W + c);
      }
    });
    new ResizeObserver(() => this.resize()).observe(el);
  }

  resize() {
    const w = this.el.clientWidth, h = this.el.clientHeight;
    if (!w || !h) return;
    this.renderer.setSize(w, h); this.camera.aspect = w / h; this.camera.updateProjectionMatrix(); this.render();
  }

  // heights: Float32Array per tissue pixel (already ranged to [0,1]); colors: RGBA per tissue pixel
  update(heights, colors) {
    const a = this.app, { H, W } = a;
    const st = Math.max(1, Math.ceil(Math.max(H, W) / MAX_SIDE));
    const h = Math.ceil(H / st), w = Math.ceil(W / st);
    const aspect = W / H, sx = aspect >= 1 ? 1 : aspect, sy = aspect >= 1 ? 1 / aspect : 1;
    if (!this.mesh || this.dims !== `${h}x${w}x${st}`) {
      this.mesh?.geometry.dispose(); if (this.mesh) this.scene.remove(this.mesh);
      const g = new THREE.PlaneGeometry(sx, sy, w - 1, h - 1);
      g.setAttribute('color', new THREE.BufferAttribute(new Float32Array(w * h * 3), 3));
      this.mesh = new THREE.Mesh(g, new THREE.MeshLambertMaterial({ vertexColors: true, side: THREE.DoubleSide }));
      this.scene.add(this.mesh); this.dims = `${h}x${w}x${st}`;
    }
    const pos = this.mesh.geometry.attributes.position, col = this.mesh.geometry.attributes.color;
    const sel = a.sel, SEL = [null, [0.91, 0.54, 0.05], [0.12, 0.62, 0.82]];
    for (let r = 0; r < h; r++) for (let c = 0; c < w; c++) {
      const v = r * w + c, k = a.flatToK[(r * st) * W + c * st];
      if (k < 0 || !Number.isFinite(heights[k])) { pos.setZ(v, 0); col.setXYZ(v, 0.92, 0.93, 0.95); continue; }
      pos.setZ(v, heights[k] * this.heightScale);
      let R = colors[k*4] / 255, G = colors[k*4+1] / 255, B = colors[k*4+2] / 255;
      if (sel[k]) { const s = SEL[sel[k]]; R = R * 0.4 + s[0] * 0.6; G = G * 0.4 + s[1] * 0.6; B = B * 0.4 + s[2] * 0.6; }
      col.setXYZ(v, R, G, B);
    }
    pos.needsUpdate = true; col.needsUpdate = true;
    this.mesh.geometry.computeVertexNormals();
    this.render();
  }

  render() { this.renderer.render(this.scene, this.camera); }
}
