import { attach, fitCanvas, drawLasso } from './interact.js';
import { applyLasso } from './lasso.js';

const VS = `#version 300 es
in vec2 uv; in vec4 col;
uniform vec4 xf; uniform vec2 size; uniform float ps;
out vec4 vcol;
void main() {
  vec2 p = vec2(xf.x + xf.z * uv.x, xf.y + xf.w * (1.0 - uv.y));
  gl_Position = vec4(p.x / size.x * 2.0 - 1.0, 1.0 - p.y / size.y * 2.0, 0.0, 1.0);
  gl_PointSize = ps; vcol = col;
}`;
const FS = `#version 300 es
precision mediump float; in vec4 vcol; out vec4 o;
void main() { vec2 d = gl_PointCoord - 0.5; if (dot(d, d) > 0.25) discard; o = vcol; }`;

function prog(gl) {
  const sh = (t, s) => { const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x);
    if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(x)); return x; };
  const p = gl.createProgram();
  gl.attachShader(p, sh(gl.VERTEX_SHADER, VS)); gl.attachShader(p, sh(gl.FRAGMENT_SHADER, FS)); gl.linkProgram(p);
  return p;
}

export class ScatterView {
  constructor(glCanvas, ovCanvas, app) {
    this.cv = glCanvas; this.ov = ovCanvas; this.app = app;
    this.gl = glCanvas.getContext('webgl2', { antialias: true, premultipliedAlpha: false });
    this.ctx = ovCanvas.getContext('2d');
    const gl = this.gl;
    this.p = prog(gl);
    this.vao = gl.createVertexArray();
    this.buf = { uv: gl.createBuffer(), col: gl.createBuffer(), idx: gl.createBuffer() };
    this.n = 0; this.view = { s: 1, ox: 0, oy: 0 }; this.base = [1, 1];
    this.u = null; this.v = null; this.hoverK = -1;
    attach(ovCanvas, this.view, {
      mode: () => app.lassoGroup,
      redraw: () => this.draw(), reset: () => this.reset(),
      drawPath: (p, m) => { this.path = p; this.pathMode = m; this.drawOverlay(); },
      lasso: (p, m) => this.lasso(p, m),
      click: p => { const k = this.nearest(p); if (k >= 0) app.pin(app.tissueIdx[k]); },
      hover: p => { const k = this.nearest(p); if (k !== this.hoverK) { this.hoverK = k; app.hover(k >= 0 ? app.tissueIdx[k] : -1); } },
      leave: () => { this.hoverK = -1; app.hover(-1); },
    });
    new ResizeObserver(() => { this.reset(); this.draw(); }).observe(glCanvas);
  }

  reset() {
    const { w, h } = fitCanvas(this.cv); fitCanvas(this.ov);
    this.base = [w * 0.86, h * 0.82];
    this.view.s = 1; this.view.ox = w * 0.1; this.view.oy = h * 0.06;
  }

  toScreen(k) { const { s, ox, oy } = this.view; return [ox + s * this.base[0] * this.u[k], oy + s * this.base[1] * (1 - this.v[k])]; }

  // x, y: Float32Array per tissue pixel; ranges from colormap.range
  setData(x, y, xr, yr, xname, yname) {
    const n = x.length; this.n = n; this.xname = xname; this.yname = yname; this.xr = xr; this.yr = yr;
    this.u = new Float32Array(n); this.v = new Float32Array(n);
    const uv = new Float32Array(n * 2);
    for (let i = 0; i < n; i++) {
      const u = (x[i] - xr[0]) / (xr[1] - xr[0]), v = (y[i] - yr[0]) / (yr[1] - yr[0]);
      this.u[i] = Number.isFinite(u) ? u : NaN; this.v[i] = Number.isFinite(v) ? v : NaN;
      uv[2*i] = Number.isFinite(u) ? u : -10; uv[2*i+1] = Number.isFinite(v) ? v : -10;
    }
    const gl = this.gl;
    gl.bindVertexArray(this.vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buf.uv); gl.bufferData(gl.ARRAY_BUFFER, uv, gl.STATIC_DRAW);
    const lu = gl.getAttribLocation(this.p, 'uv'); gl.enableVertexAttribArray(lu); gl.vertexAttribPointer(lu, 2, gl.FLOAT, false, 0, 0);
  }

  setColors(colors) {
    const a = this.app, n = this.n, sel = a.sel, col = new Uint8Array(n * 4);
    const dim = a.nSel > 0;
    const order = new Uint32Array(n); let o = 0;
    for (let i = 0; i < n; i++) {
      if (sel[i]) continue;
      order[o++] = i;
      col[i*4] = colors[i*4]; col[i*4+1] = colors[i*4+1]; col[i*4+2] = colors[i*4+2];
      col[i*4+3] = dim ? 45 : 150;
    }
    for (const g of [1, 2]) for (let i = 0; i < n; i++) if (sel[i] === g) {
      order[o++] = i;
      const c = g === 1 ? [232, 137, 12] : [31, 159, 209];
      col[i*4] = c[0]; col[i*4+1] = c[1]; col[i*4+2] = c[2]; col[i*4+3] = 230;
    }
    const gl = this.gl;
    gl.bindVertexArray(this.vao);
    gl.bindBuffer(gl.ARRAY_BUFFER, this.buf.col); gl.bufferData(gl.ARRAY_BUFFER, col, gl.DYNAMIC_DRAW);
    const lc = gl.getAttribLocation(this.p, 'col'); gl.enableVertexAttribArray(lc); gl.vertexAttribPointer(lc, 4, gl.UNSIGNED_BYTE, true, 0, 0);
    gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, this.buf.idx); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, order, gl.DYNAMIC_DRAW);
    this.draw();
  }

  draw() {
    const { w, h, dpr } = fitCanvas(this.cv); fitCanvas(this.ov);
    const gl = this.gl;
    gl.viewport(0, 0, this.cv.width, this.cv.height);
    gl.clearColor(1, 1, 1, 1); gl.clear(gl.COLOR_BUFFER_BIT);
    if (this.n) {
      gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
      gl.useProgram(this.p); gl.bindVertexArray(this.vao);
      const { s, ox, oy } = this.view;
      gl.uniform4f(gl.getUniformLocation(this.p, 'xf'), ox, oy, s * this.base[0], s * this.base[1]);
      gl.uniform2f(gl.getUniformLocation(this.p, 'size'), w, h);
      gl.uniform1f(gl.getUniformLocation(this.p, 'ps'), Math.max(1.5, Math.min(6, 2.2 * Math.sqrt(s) * Math.sqrt(20000 / this.n))) * dpr);
      gl.drawElements(gl.POINTS, this.n, gl.UNSIGNED_INT, 0);
    }
    this.drawOverlay();
  }

  drawOverlay() {
    const { w, h, dpr } = fitCanvas(this.ov);
    const ctx = this.ctx; ctx.setTransform(dpr, 0, 0, dpr, 0, 0); ctx.clearRect(0, 0, w, h);
    if (!this.n) return;
    const { s, ox, oy } = this.view, [bw, bh] = this.base;
    ctx.strokeStyle = '#d5d9e0'; ctx.lineWidth = 1; ctx.strokeRect(ox, oy, s * bw, s * bh);
    ctx.fillStyle = '#6b7385'; ctx.font = '11px system-ui';
    const f = x => Math.abs(x) >= 1000 || (Math.abs(x) < 0.01 && x !== 0) ? x.toExponential(2) : x.toPrecision(4);
    ctx.textAlign = 'left'; ctx.fillText(f(this.xr[0]), ox, oy + s * bh + 13);
    ctx.textAlign = 'right'; ctx.fillText(f(this.xr[1]), ox + s * bw, oy + s * bh + 13);
    ctx.textAlign = 'center'; ctx.fillText(this.xname, ox + s * bw / 2, oy + s * bh + 13);
    ctx.save(); ctx.translate(ox - 8, oy + s * bh / 2); ctx.rotate(-Math.PI / 2); ctx.fillText(this.yname, 0, 0); ctx.restore();
    ctx.textAlign = 'right'; ctx.fillText(f(this.yr[1]), ox - 3, oy + 9); ctx.fillText(f(this.yr[0]), ox - 3, oy + s * bh);
    const a = this.app;
    const ring = (k, c) => { if (k < 0 || !Number.isFinite(this.u[k])) return; const [x, y] = this.toScreen(k);
      ctx.strokeStyle = c; ctx.lineWidth = 2; ctx.beginPath(); ctx.arc(x, y, 6, 0, 7); ctx.stroke(); };
    ring(a.hoverK, '#1d2330'); ring(a.pinnedK, '#ff4fd8');
    drawLasso(ctx, this.path, this.pathMode);
  }

  nearest([x, y]) {
    let best = -1, bd = 64;
    for (let k = 0; k < this.n; k++) {
      if (!Number.isFinite(this.u[k])) continue;
      const [px, py] = this.toScreen(k), d = (px - x) ** 2 + (py - y) ** 2;
      if (d < bd) { bd = d; best = k; }
    }
    return best;
  }

  lasso(path, mode) {
    const { s, ox, oy } = this.view, [bw, bh] = this.base;
    const poly = path.map(([x, y]) => [(x - ox) / (s * bw), 1 - (y - oy) / (s * bh)]);
    applyLasso(this.app.sel, i => this.u[i], i => this.v[i], poly, mode);
    this.app.selectionChanged();
  }
}
