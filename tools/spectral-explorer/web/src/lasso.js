// Freehand lasso shared by the map and scatter views.
export function pointInPoly(x, y, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [xi, yi] = poly[i], [xj, yj] = poly[j];
    if ((yi > y) !== (yj > y) && x < (xj - xi) * (y - yi) / (yj - yi) + xi) inside = !inside;
  }
  return inside;
}

export function bbox(poly) {
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const [x, y] of poly) { x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  return [x0, y0, x1, y1];
}

// mode: 1 = add to A, 2 = add to B, 0 = remove. Mutates sel (Uint8Array).
export function applyLasso(sel, xs, ys, poly, mode) {
  const [x0, y0, x1, y1] = bbox(poly);
  let n = 0;
  for (let i = 0; i < sel.length; i++) {
    const x = xs(i), y = ys(i);
    if (x < x0 || x > x1 || y < y0 || y > y1) continue;
    if (pointInPoly(x, y, poly)) { sel[i] = mode; n++; }
  }
  return n;
}
