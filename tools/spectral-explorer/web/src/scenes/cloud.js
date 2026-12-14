// A 3D point cloud that morphs between two sets of positions on the GPU.
import * as THREE from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';

const VS = `
attribute vec3 pa; attribute vec3 pb; attribute vec3 col; attribute float sz; attribute float al;
uniform float mixv; uniform float px; varying vec3 vc; varying float va;
void main(){
  vec3 p = mix(pa, pb, mixv);
  vec4 mv = modelViewMatrix * vec4(p, 1.0);
  gl_Position = projectionMatrix * mv;
  gl_PointSize = sz * px * (3.2 / -mv.z);
  vc = col; va = al;
}`;
const FS = `
varying vec3 vc; varying float va;
void main(){
  vec2 d = gl_PointCoord - 0.5; float r = length(d);
  if (r > 0.5) discard;
  float edge = smoothstep(0.5, 0.38, r);
  gl_FragColor = vec4(vc, va * edge);
}`;

export class Cloud {
  constructor(host, n, { onHover, axisNames = ['', '', ''] } = {}) {
    this.host = host; this.n = n; this.onHover = onHover;
    this.renderer = new THREE.WebGLRenderer({ antialias: true });
    this.renderer.setPixelRatio(devicePixelRatio);
    this.renderer.setClearColor(0x141414);
    this.renderer.domElement.className = 'gl';
    host.appendChild(this.renderer.domElement);
    this.overlay = document.createElement('div'); this.overlay.className = 'overlay'; host.appendChild(this.overlay);
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(40, 1, 0.01, 100);
    this.camera.position.set(3.2, 2.0, 3.6);
    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true; this.controls.dampingFactor = 0.08;
    const g = new THREE.BufferGeometry();
    this.A = new Float32Array(n * 3); this.B = new Float32Array(n * 3);
    this.col = new Float32Array(n * 3); this.sz = new Float32Array(n).fill(6); this.al = new Float32Array(n).fill(0.9);
    g.setAttribute('position', new THREE.BufferAttribute(this.A, 3));
    g.setAttribute('pa', new THREE.BufferAttribute(this.A, 3));
    g.setAttribute('pb', new THREE.BufferAttribute(this.B, 3));
    g.setAttribute('col', new THREE.BufferAttribute(this.col, 3));
    g.setAttribute('sz', new THREE.BufferAttribute(this.sz, 1));
    g.setAttribute('al', new THREE.BufferAttribute(this.al, 1));
    g.boundingSphere = new THREE.Sphere(new THREE.Vector3(), 10);
    this.geom = g;
    this.mat = new THREE.ShaderMaterial({ vertexShader: VS, fragmentShader: FS, transparent: true, depthWrite: false,
      uniforms: { mixv: { value: 0 }, px: { value: devicePixelRatio } } });
    this.points = new THREE.Points(g, this.mat);
    this.scene.add(this.points);
    // axes through the origin, light grey, with HTML labels at the ends
    const L = 1.9, axg = new THREE.BufferGeometry().setFromPoints([
      new THREE.Vector3(-L, 0, 0), new THREE.Vector3(L, 0, 0), new THREE.Vector3(0, -L, 0), new THREE.Vector3(0, L, 0),
      new THREE.Vector3(0, 0, -L), new THREE.Vector3(0, 0, L)]);
    this.scene.add(new THREE.LineSegments(axg, new THREE.LineBasicMaterial({ color: 0x3a3a3a })));
    this.labels = [new THREE.Vector3(L * 1.08, 0, 0), new THREE.Vector3(0, L * 1.08, 0), new THREE.Vector3(0, 0, L * 1.08)].map((p, i) => {
      const d = document.createElement('div'); d.className = 'axlab'; d.textContent = axisNames[i]; this.overlay.appendChild(d); return { p, d };
    });
    this.hi = new THREE.Mesh(new THREE.RingGeometry(0.045, 0.06, 24), new THREE.MeshBasicMaterial({ color: 0xffffff, side: THREE.DoubleSide }));
    this.hi.visible = false; this.scene.add(this.hi);
    this.spin = false; this.mixv = 0;
    this.renderer.domElement.addEventListener('pointermove', e => this.hover(e));
    this.renderer.domElement.addEventListener('pointerleave', () => { this.hi.visible = false; this.onHover?.(-1); });
    this.controls.addEventListener('start', () => { this.spin = false; });
    new ResizeObserver(() => this.resize()).observe(host);
    this.resize();
    const loop = () => {
      requestAnimationFrame(loop);
      if (this.spin) { const a = 0.0025, p = this.camera.position; const x = p.x, z = p.z; p.x = x * Math.cos(a) - z * Math.sin(a); p.z = x * Math.sin(a) + z * Math.cos(a); }
      this.controls.update();
      this.hi.quaternion.copy(this.camera.quaternion);
      this.renderer.render(this.scene, this.camera);
      this.placeLabels();
      this.onFrame?.();
    };
    loop();
  }
  resize() {
    const r = this.host.getBoundingClientRect();
    if (!r.width || !r.height) return;
    this.renderer.setSize(r.width, r.height, false);
    this.renderer.domElement.style.width = r.width + 'px'; this.renderer.domElement.style.height = r.height + 'px';
    this.camera.aspect = r.width / r.height; this.camera.updateProjectionMatrix();
  }
  setAxisNames(names) { this.labels.forEach((l, i) => { l.d.textContent = names[i]; }); }
  placeLabels() {
    const r = this.host.getBoundingClientRect();
    for (const { p, d } of this.labels) {
      const v = p.clone().project(this.camera);
      d.style.left = ((v.x + 1) / 2 * r.width) + 'px'; d.style.top = ((1 - v.y) / 2 * r.height) + 'px';
      d.style.display = v.z < 1 ? '' : 'none';
    }
  }
  // positions as flat arrays of n*3; from -> to, mixed by setMix
  setPositions(a, b = a) { this.A.set(a); this.B.set(b); this.geom.attributes.pa.needsUpdate = true; this.geom.attributes.pb.needsUpdate = true; }
  setMix(m) { this.mixv = m; this.mat.uniforms.mixv.value = m; }
  setStyle(col, sz, al) {
    if (col) { this.col.set(col); this.geom.attributes.col.needsUpdate = true; }
    if (sz) { this.sz.set(sz); this.geom.attributes.sz.needsUpdate = true; }
    if (al) { this.al.set(al); this.geom.attributes.al.needsUpdate = true; }
  }
  pos(i) {
    const m = this.mixv, A = this.A, B = this.B;
    return new THREE.Vector3(A[3 * i] * (1 - m) + B[3 * i] * m, A[3 * i + 1] * (1 - m) + B[3 * i + 1] * m, A[3 * i + 2] * (1 - m) + B[3 * i + 2] * m);
  }
  hover(e) {
    const r = this.renderer.domElement.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top;
    let best = -1, bd = 64;
    const v = new THREE.Vector3();
    for (let i = 0; i < this.n; i++) {
      if (this.al[i] < 0.3) continue;
      v.copy(this.pos(i)).project(this.camera);
      const dx = (v.x + 1) / 2 * r.width - mx, dy = (1 - v.y) / 2 * r.height - my, d = dx * dx + dy * dy;
      if (d < bd) { bd = d; best = i; }
    }
    this.hi.visible = best >= 0;
    if (best >= 0) this.hi.position.copy(this.pos(best));
    this.onHover?.(best, e);
  }
  mark(i) { this.hi.visible = i >= 0; if (i >= 0) this.hi.position.copy(this.pos(i)); }
}
