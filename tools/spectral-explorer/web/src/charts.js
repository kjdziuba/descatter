import uPlot from 'uplot';
import 'uplot/dist/uPlot.min.css';

// Insert a null sample inside every cut region so lines never bridge a gap.
export function withGaps(wn) {
  const d = []; for (let i = 1; i < wn.length; i++) d.push(wn[i] - wn[i - 1]);
  const med = [...d].sort((a, b) => a - b)[Math.floor(d.length / 2)] || 1;
  const x = [], map = [];
  for (let i = 0; i < wn.length; i++) {
    if (i && wn[i] - wn[i - 1] > 3 * med) { x.push((wn[i] + wn[i - 1]) / 2); map.push(-1); }
    x.push(wn[i]); map.push(i);
  }
  return { x, pick: arr => (arr ? map.map(i => (i < 0 ? null : arr[i])) : x.map(() => null)) };
}

const AX = { stroke: '#6b7385', grid: { stroke: '#eef0f3' }, ticks: { stroke: '#e3e6eb' }, font: '11px system-ui' };

// A small wavenumber chart. series: [{label, color, width, dash, values}], bands: [[iUpper, iLower, fill]]
export class WnChart {
  constructor(el, { height = 150, onClick, ylabel = '', log = false } = {}) {
    this.el = el; this.h = height; this.onClick = onClick; this.ylabel = ylabel; this.log = log;
    this.u = null; this.sig = ''; this.markers = [];
    new ResizeObserver(() => this.u && this.u.setSize({ width: this.el.clientWidth, height: this.h })).observe(el);
  }
  set(wn, series, bands = [], markers = []) {
    const g = withGaps(wn);
    const sig = series.map(s => s.label).join('|') + bands.length;
    this.markers = markers;
    if (!this.u || sig !== this.sig) {
      this.u?.destroy(); this.sig = sig;
      const self = this;
      this.u = new uPlot({
        width: this.el.clientWidth || 300, height: this.h, legend: { show: false },
        scales: { x: { time: false, dir: -1 }, y: this.log ? { distr: 3 } : {} },
        axes: [{ ...AX, size: 28 }, { ...AX, size: 48, label: this.ylabel, labelSize: 14 }],
        series: [{}, ...series.map(s => ({ label: s.label, stroke: s.color, width: s.width ?? 1.6, dash: s.dash, points: { show: false } }))],
        bands: bands.map(([a, b, fill]) => ({ series: [a, b], fill })),
        cursor: { points: { show: false }, drag: { x: false, y: false } },
        hooks: {
          ready: [u => u.over.addEventListener('click', () => {
            const v = u.posToVal(u.cursor.left, 'x'); if (Number.isFinite(v)) self.onClick?.(v);
          })],
          draw: [u => {
            const ctx = u.ctx; ctx.save();
            for (const m of self.markers) {
              const cx = u.valToPos(m.wn, 'x', true);
              ctx.strokeStyle = m.color || '#c0392b'; ctx.lineWidth = devicePixelRatio; ctx.setLineDash([3, 3]);
              ctx.beginPath(); ctx.moveTo(cx, u.bbox.top); ctx.lineTo(cx, u.bbox.top + u.bbox.height); ctx.stroke();
              if (m.label) { ctx.fillStyle = m.color || '#c0392b'; ctx.font = `${10 * devicePixelRatio}px system-ui`; ctx.textAlign = 'center'; ctx.fillText(m.label, cx, u.bbox.top + 10 * devicePixelRatio); }
            }
            ctx.restore();
          }],
        },
      }, [[0, 1], ...series.map(() => [null, null])], this.el);
    }
    this.u.setData([g.x, ...series.map(s => g.pick(s.values))]);
  }
}
