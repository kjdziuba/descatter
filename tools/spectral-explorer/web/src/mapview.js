import { attach, fitCanvas, drawLasso } from './interact.js';
import { applyLasso } from './lasso.js';

const SEL = [null, [232, 137, 12], [31, 159, 209]];

export class MapView {
  constructor(canvas, app) {
    this.cv = canvas; this.app = app; this.ctx = canvas.getContext('2d');
    this.view = { s: 1, ox: 0, oy: 0 }; this.path = null; this.hoverFlat = -1;
    this.off = document.createElement('canvas'); this.offCtx = this.off.getContext('2d');
    attach(canvas, this.view, {
      mode: () => app.lassoGroup,
      redraw: () => this.draw(),
      reset: () => this.reset(),
      drawPath: (p, m) => { this.path = p; this.pathMode = m; this.draw(); },
      lasso: (p, m) => this.lasso(p, m),
      click: p => { const f = this.flatAt(p); if (f >= 0) app.pin(f); },
      hover: p => { const f = this.flatAt(p); if (f !== this.hoverFlat) { this.hoverFlat = f; app.hover(f); this.draw(); } },
      leave: () => { this.hoverFlat = -1; app.hover(-1); this.draw(); },
    });
    new ResizeObserver(() => { this.reset(); this.draw(); }).observe(canvas);
  }

  reset() {
    const { w, h } = fitCanvas(this.cv);
    if (!this.app.H) return;
    const s = Math.min(w / this.app.W, h / this.app.H) * 0.96;
    this.view.s = s; this.view.ox = (w - s * this.app.W) / 2; this.view.oy = (h - s * this.app.H) / 2;
  }

  flatAt([x, y]) {
    const a = this.app; if (!a.H) return -1;
    const c = Math.floor((x - this.view.ox) / this.view.s), r = Math.floor((y - this.view.oy) / this.view.s);
    if (r < 0 || c < 0 || r >= a.H || c >= a.W) return -1;
    return r * a.W + c;
  }

  // colors: RGBA per tissue pixel; rebuild the offscreen image.
  setColors(colors) {
    const a = this.app, { H, W } = a;
    this.off.width = W; this.off.height = H;
    const im = this.offCtx.createImageData(W, H);
    const d = im.data;
    if (a.rgb && a.showRgb) {
      for (let i = 0; i < H * W; i++) { d[i*4] = a.rgb[i*3] * 0.6; d[i*4+1] = a.rgb[i*3+1] * 0.6; d[i*4+2] = a.rgb[i*3+2] * 0.6; d[i*4+3] = 255; }
    } else {
      for (let i = 0; i < H * W; i++) { d[i*4] = 236; d[i*4+1] = 238; d[i*4+2] = 242; d[i*4+3] = 255; }
    }
    const idx = a.tissueIdx, sel = a.sel, alpha = a.selAlpha;
    for (let k = 0; k < idx.length; k++) {
      const p = idx[k] * 4;
      let r = colors[k*4], g = colors[k*4+1], b = colors[k*4+2];
      const s = sel[k];
      if (s) { const c = SEL[s]; r = r * (1 - alpha) + c[0] * alpha; g = g * (1 - alpha) + c[1] * alpha; b = b * (1 - alpha) + c[2] * alpha; }
      else if (a.dimUnselected && a.nSel) { r = r * 0.35 + 160; g = g * 0.35 + 160; b = b * 0.35 + 160; }
      d[p] = r; d[p+1] = g; d[p+2] = b;
    }
    this.offCtx.putImageData(im, 0, 0);
    this.draw();
  }

  draw() {
    const { w, h, dpr } = fitCanvas(this.cv);
    const ctx = this.ctx, a = this.app;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.fillStyle = '#f6f7f9'; ctx.fillRect(0, 0, w, h);
    if (!a.H) return;
    const { s, ox, oy } = this.view;
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(this.off, ox, oy, a.W * s, a.H * s);
    const mark = (flat, color) => {
      if (flat < 0) return;
      const r = Math.floor(flat / a.W), c = flat % a.W;
      ctx.strokeStyle = color; ctx.lineWidth = 1.5;
      ctx.strokeRect(ox + c * s - 2, oy + r * s - 2, s + 4, s + 4);
    };
    mark(this.hoverFlat, '#1d2330');
    mark(a.pinned, '#ff4fd8');
    drawLasso(ctx, this.path, this.pathMode);
  }

  lasso(path, mode) {
    const a = this.app, { s, ox, oy } = this.view;
    const poly = path.map(([x, y]) => [(x - ox) / s, (y - oy) / s]);
    const idx = a.tissueIdx, W = a.W;
    applyLasso(a.sel, i => (idx[i] % W) + 0.5, i => Math.floor(idx[i] / W) + 0.5, poly, mode);
    a.selectionChanged();
  }
}
