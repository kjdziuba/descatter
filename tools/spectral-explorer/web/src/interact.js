// Shared pointer handling: lasso (left), pan (right), zoom (wheel), click, hover.
export function attach(canvas, view, handlers) {
  let mode = null, path = [], last = null, moved = 0, lassoMode = 1;
  const pos = e => { const r = canvas.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; };
  canvas.addEventListener('contextmenu', e => e.preventDefault());
  canvas.addEventListener('pointerdown', e => {
    canvas.setPointerCapture(e.pointerId);
    const p = pos(e); last = p; moved = 0;
    if (e.button === 2 || e.button === 1) { mode = 'pan'; return; }
    mode = 'lasso'; path = [p];
    lassoMode = e.altKey ? 0 : e.shiftKey ? 2 : (handlers.mode ? handlers.mode() : 1);
  });
  canvas.addEventListener('pointermove', e => {
    const p = pos(e);
    if (!mode) { handlers.hover?.(p); return; }
    moved += Math.hypot(p[0] - last[0], p[1] - last[1]);
    if (mode === 'pan') { view.ox += p[0] - last[0]; view.oy += p[1] - last[1]; handlers.redraw(); }
    else { path.push(p); handlers.drawPath?.(path, lassoMode); }
    last = p;
  });
  canvas.addEventListener('pointerup', e => {
    if (mode === 'lasso') {
      if (moved < 4) handlers.click?.(pos(e));
      else if (path.length > 2) handlers.lasso(path, lassoMode);
      handlers.drawPath?.(null);
    }
    mode = null;
  });
  canvas.addEventListener('pointerleave', () => handlers.leave?.());
  canvas.addEventListener('wheel', e => {
    e.preventDefault();
    const [x, y] = pos(e), k = Math.exp(-e.deltaY * 0.0015);
    view.ox = x - (x - view.ox) * k; view.oy = y - (y - view.oy) * k; view.s *= k;
    handlers.redraw();
  }, { passive: false });
  canvas.addEventListener('dblclick', () => { handlers.reset(); handlers.redraw(); });
}

export function fitCanvas(canvas) {
  const dpr = window.devicePixelRatio || 1;
  const w = canvas.clientWidth, h = canvas.clientHeight;
  if (canvas.width !== Math.round(w * dpr) || canvas.height !== Math.round(h * dpr)) {
    canvas.width = Math.round(w * dpr); canvas.height = Math.round(h * dpr);
  }
  return { w, h, dpr };
}

export function drawLasso(ctx, path, mode) {
  if (!path) return;
  ctx.save();
  ctx.strokeStyle = mode === 2 ? '#1f9fd1' : mode === 0 ? '#d64545' : '#e8890c';
  ctx.lineWidth = 1.5; ctx.setLineDash([5, 3]);
  ctx.beginPath(); path.forEach(([x, y], i) => i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)); ctx.closePath(); ctx.stroke();
  ctx.restore();
}
