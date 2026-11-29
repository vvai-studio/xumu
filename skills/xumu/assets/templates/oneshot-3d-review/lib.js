// 共用底座：缓动、补间、3D 舞台与相机、元素工厂。所有画面都是时间 t 的纯函数，renderAt(t) 每次从头算。
export const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
export const lerp = (a, b, k) => a + (b - a) * k;
export const prog = (t, t0, dur) => clamp((t - t0) / dur);

// cubic-bezier(x1,y1,x2,y2) 求值（牛顿迭代）
export function bezier(x1, y1, x2, y2) {
  const cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx;
  const cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by;
  const sx = (t) => ((ax * t + bx) * t + cx) * t, sy = (t) => ((ay * t + by) * t + cy) * t;
  const dsx = (t) => (3 * ax * t + 2 * bx) * t + cx;
  return (x) => {
    if (x <= 0) return 0; if (x >= 1) return 1;
    let t = x;
    for (let i = 0; i < 8; i++) { const d = dsx(t); if (Math.abs(d) < 1e-6) break; t -= (sx(t) - x) / d; }
    return sy(clamp(t));
  };
}
export const E = {
  linear: (k) => k,
  outCubic: (k) => 1 - Math.pow(1 - k, 3),
  outQuart: (k) => 1 - Math.pow(1 - k, 4),
  outQuint: (k) => 1 - Math.pow(1 - k, 5),
  outExpo: (k) => (k >= 1 ? 1 : 1 - Math.pow(2, -10 * k)),
  inOutCubic: (k) => (k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2),
  inOutQuart: (k) => (k < 0.5 ? 8 * k ** 4 : 1 - Math.pow(-2 * k + 2, 4) / 2),
  inCubic: (k) => k * k * k,
  // 带小过冲的回弹：s 控制过冲量（1.0 ≈ 2–3%）
  outBack: (s = 1.2) => (k) => 1 + (s + 1) * Math.pow(k - 1, 3) + s * Math.pow(k - 1, 2),
};
// 补间：t 在 [t0, t0+dur] 内从 a 到 b
export const tw = (t, t0, dur, a, b, ease = E.outCubic) => lerp(a, b, ease(prog(t, t0, dur)));
// 入场-停留-退场的可见度：返回 {k 入场进度, x 退场进度, on}
export function life(t, tin, din, tout, dout, ein = E.outCubic, eout = E.inCubic) {
  const k = ein(prog(t, tin, din));
  const x = tout == null ? 0 : eout(prog(t, tout, dout));
  return { k, x, on: t >= tin && (tout == null || t <= tout + dout) };
}
// 关键帧插值：keys = [[t, value], ...]，value 可以是数或数组
export function keys(t, ks, ease = E.inOutCubic) {
  if (t <= ks[0][0]) return ks[0][1];
  for (let i = 0; i < ks.length - 1; i++) {
    const [ta, va] = ks[i], [tb, vb] = ks[i + 1];
    if (t <= tb) {
      const e = ks[i + 1][2] || ease;
      const k = e(prog(t, ta, tb - ta));
      return Array.isArray(va) ? va.map((v, j) => lerp(v, vb[j], k)) : lerp(va, vb, k);
    }
  }
  return ks[ks.length - 1][1];
}
// 确定性伪随机
export function rng(seed) { let s = seed >>> 0; return () => ((s = (s * 1664525 + 1013904223) >>> 0) / 4294967296); }

export function el(tag, cls, parent, html) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (html != null) e.innerHTML = html;
  (parent || document.body).appendChild(e);
  return e;
}
export function css(e, o) { for (const k in o) e.style[k] = o[k]; }
export const fmt = (n, d = 0) => n.toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
