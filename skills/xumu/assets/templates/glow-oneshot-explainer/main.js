// 暗场辉光一镜到底（glow-oneshot-explainer）模板 · 引擎
// 来自成片《人类发展史》（2026-11-03）的 film.js：光点贴图、地球正交投影 ↔ 等距圆柱地图插值、粒子字 / 草线字、
// 推镜冲击与衰减震动、字幕与年代标签、分段变速，函数和参数原样搬过来；“那一部片讲什么”全部挪进 content.json 的元素表。
// window.renderAt(t) 只由成片时间 t 决定（确定性）：场景按故事时间 τ 编排，τ = tauOf(t)。

// ===================== 风格常量（对应 style.json） =====================
// spec.fonts：思源宋体；字幕 600、年代 500、粒子字取样 900
const FONT = '"Noto Serif SC", "Source Han Serif SC", "Source Han Serif CN", "Songti SC", "SimSun", serif';
// spec.palette：底 #050608；陆地淡蓝白；人和事件金 / 暖橙；“另一半世界”蓝；种地绿；冲突红
const BG = '#050608';
const GOLD = [255, 205, 110], WARM = [255, 150, 70], PALE = [220, 235, 255], GREEN = [130, 235, 140], BLUE = [120, 170, 255], RED = [255, 96, 60];
const COLORS = { GOLD, WARM, PALE, GREEN, BLUE, RED, WHITE: [250, 238, 215], ICE: [180, 220, 255] };
const LINE = { route: '255,200,110', gold: '255,215,150', path: '255,205,120', red: '255,120,70', grass: '130,235,140', grass_word: '150,245,150', pale: '220,235,255', tablet: '255,205,140' };
// spec.brief.scene：竖屏 1080×1920，主体中心 y≈900；地图以东经 15°、北纬 18° 为中心，每度 3.8 px
const CENTER_Y = 900 / 1920;
const MAP = { lon0: 15, lat0: 18, px_per_deg: 3.8 };
// spec.brief.material：光点 = 128 px 径向渐变贴图 + 'lighter' 叠加；陆地点透明度 0.16–0.66 随朝向变；球体边缘淡蓝辉光
const GLOW_STOPS = [[0, 1, true], [0.12, 0.95], [0.35, 0.32], [1, 0]];
const LAND_DOT = { base: 0.16, facing: 0.5, jitter: 0.25, size_mul: 2.2, blue_alpha: 0.6, fade_far_R: 4000, fade_near_R: 900 };
const RIM = { inner: 0.9, outer: 1.12, mid: 0.55, alpha: 0.18 };
const AMBIENT = { n: 160, size: [2, 3], alpha: [0.12, 0.08], speed: 1.3 };       // 背景微尘（gn:ambient-particle-drift）
// spec.brief.type：字幕 0.28 s 淡入、从 1.08 倍缩回 0.3 s，暖白 + 22 px 柔光，关键词行金色；年代标签 46 px 在顶部 160 px
const CAPTION = { weight: 600, size: 66, y: 1440, gap: 1.45, color: '#f6f1e6', key: '#ffd27a', glow: 'rgba(255,236,200,.75)', blur: 22, fade_in: 0.28, fade_out: 0.25, pop: 1.08, pop_dur: 0.3 };
const YEAR = { weight: 500, size: 46, y: 160, color: 'rgba(246,238,220,.95)', glow: 'rgba(255,230,190,.55)', blur: 14 };
const TAG = { weight: 600, size: 50, color: '#ffd27a', glow: 'rgba(255,236,200,.6)', blur: 14, margin: 190 };
// spec.brief.motion：每个转折点推 8.5%、微转 ±0.9°（0.016 rad），0.14 s 到顶、指数回落；震动 0.7 s 内收住
const PUNCH_FX = { scale: 0.085, rot: 0.016, attack: 0.14, decay: 4.2, span: 1.4 };
const SHAKE_FX = { decay: 6, span: 0.7, fx: 83, fy: 71 };
// signature_moves：地球展开成平面时中间“弯一下”（陆地点亮度按 sin 下凹 55%）
const BEND = 0.55;

// ===================== 工具（原样） =====================
const cv = document.getElementById('c'), g = cv.getContext('2d');
let W = 1080, H = 1920, CX = 540, CY = 900;
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)), lerp = (a, b, t) => a + (b - a) * t, seg = (t, a, b) => clamp((t - a) / (b - a));
const ss = t => { t = clamp(t); return t * t * (3 - 2 * t); }, eio = t => { t = clamp(t); return t < .5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; }, eo = t => 1 - Math.pow(1 - clamp(t), 3), ei = t => Math.pow(clamp(t), 3);
const rnd = s => { const x = Math.sin(s * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
const RAD = Math.PI / 180;
const col = c => Array.isArray(c) ? c : (COLORS[c] || GOLD);
let C = null, LAND = [], GLYPH = {}, CITIES = [];

// ---------- 分段变速：故事时间 τ ↔ 成片时间 t（signature：一镜到底的分段变速） ----------
let WARP = [[0, 30, 1.35]];
function tauOf(t) { let acc = 0; for (const [a, b, s] of WARP) { const d = (b - a) / s; if (t <= acc + d) return a + (t - acc) * s; acc += d; } return WARP[WARP.length - 1][1]; }
function tOf(tau) { let acc = 0; for (const [a, b, s] of WARP) { if (tau <= b) return acc + (tau - a) / s; acc += (b - a) / s; } return acc; }
const speedAt = tau => (WARP.find(([a, b]) => tau >= a && tau <= b) || WARP[WARP.length - 1])[2];

// ---------- 光 ----------
const glowCache = {};
function glow([r, gr, b]) { const k = r + ',' + gr + ',' + b; if (glowCache[k]) return glowCache[k]; const c = document.createElement('canvas'); c.width = c.height = 128; const x = c.getContext('2d'), gd = x.createRadialGradient(64, 64, 0, 64, 64, 64); GLOW_STOPS.forEach(([p, a, white]) => gd.addColorStop(p, white ? `rgba(255,255,255,${a})` : `rgba(${r},${gr},${b},${a})`)); x.fillStyle = gd; x.fillRect(0, 0, 128, 128); return glowCache[k] = c; }
const dot = (x, y, r, c, a = 1) => { if (a <= .003 || r <= .2 || x < -300 || x > W + 300 || y < -300 || y > H + 300) return; g.globalAlpha = Math.min(1, a); g.drawImage(glow(c), x - r, y - r, r * 2, r * 2); };
const mixc = (a, b, u) => a.map((v, i) => Math.round(lerp(v, b[i], u)));
function stroke(pts, c, a, w) { if (a <= 0 || pts.length < 2) return; g.globalAlpha = Math.min(1, a); g.strokeStyle = `rgb(${c})`; g.lineWidth = w; g.lineCap = 'round'; g.beginPath(); pts.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.stroke(); }

// ---------- 地球与平面地图（原样） ----------
function proj(lon, lat, L0, P0, R) {
  const l = lon * RAD, p = lat * RAD, l0 = L0 * RAD, p0 = P0 * RAD, cl = Math.cos(l - l0);
  const c = Math.sin(p0) * Math.sin(p) + Math.cos(p0) * Math.cos(p) * cl;
  return [CX + R * Math.cos(p) * Math.sin(l - l0), CY - R * (Math.cos(p0) * Math.sin(p) - Math.sin(p0) * Math.cos(p) * cl), c];
}
const wrap = l => ((l - MAP.lon0 + 540) % 360) - 180 + MAP.lon0;
const flat = (lon, lat, V) => [CX + ((wrap(lon) - MAP.lon0) * MAP.px_per_deg - V.x) * V.z, CY + (-(lat - MAP.lat0) * MAP.px_per_deg - V.y) * V.z];
const focus = (lon, lat, z) => ({ x: (wrap(lon) - MAP.lon0) * MAP.px_per_deg, y: -(lat - MAP.lat0) * MAP.px_per_deg, z });
function slerp(a, b, u) {
  const v = ([lo, la]) => [Math.cos(la * RAD) * Math.cos(lo * RAD), Math.cos(la * RAD) * Math.sin(lo * RAD), Math.sin(la * RAD)];
  const A = v(a), B = v(b), d = Math.acos(clamp(A[0] * B[0] + A[1] * B[1] + A[2] * B[2], -1, 1)) || 1e-6, s = Math.sin(d);
  const k1 = Math.sin((1 - u) * d) / s, k2 = Math.sin(u * d) / s, P = A.map((x, i) => x * k1 + B[i] * k2);
  return [Math.atan2(P[1], P[0]) / RAD, Math.asin(clamp(P[2], -1, 1)) / RAD];
}
const routeAt = (R, u) => { const n = R.length - 1, f = clamp(u) * n, i = Math.min(n - 1, Math.floor(f)); return slerp(R[i], R[i + 1], f - i); };
// 关键帧轨道：默认 easeInOut³（镜头轨道），第三项写 "lin" 的那一段按匀速
const track = K => t => { if (t <= K[0][0]) return K[0][1]; for (let i = 0; i < K.length - 1; i++) { const [a, x] = K[i], [b, y, how] = K[i + 1]; if (t <= b) return lerp(x, y, how === 'lin' ? seg(t, a, b) : eio((t - a) / (b - a))); } return K[K.length - 1][1]; };
const linear = K => t => { if (t <= K[0][0]) return K[0][1]; for (let i = 0; i < K.length - 1; i++) { const [a, x] = K[i], [b, y] = K[i + 1]; if (t <= b) return lerp(x, y, seg(t, a, b)); } return K[K.length - 1][1]; };
const trackV = K => { const x = track(K.map(([t, v, h]) => [t, v.x, h])), y = track(K.map(([t, v, h]) => [t, v.y, h])), z = track(K.map(([t, v, h]) => [t, Math.log(v.z), h])); return t => ({ x: x(t), y: y(t), z: Math.exp(z(t)) }); };

// ---------- 粒子字、草线字（原样） ----------
function sampleText(txt, size, step, weight = 900) {
  const c = document.createElement('canvas'); c.width = Math.ceil(size * txt.length * 1.15) + 40; c.height = Math.ceil(size * 1.4); const x = c.getContext('2d');
  x.font = `${weight} ${size}px ${FONT}`; x.textAlign = 'center'; x.textBaseline = 'middle'; x.fillStyle = '#fff'; x.fillText(txt, c.width / 2, c.height / 2);
  const d = x.getImageData(0, 0, c.width, c.height).data, P = [];
  for (let y = 0; y < c.height; y += step) for (let xx = 0; xx < c.width; xx += step) if (d[(y * c.width + xx) * 4 + 3] > 140) P.push([xx - c.width / 2 + (rnd(xx * 7 + y) - .5) * step * .6, y - c.height / 2 + (rnd(y * 3 + xx) - .5) * step * .6]);
  return P;
}
function particleWord(P, cx, cy, t, from, toCol, a, spread, sz = 4.6) {
  P.forEach(([px, py], i) => { const [fx, fy] = from(i), k = clamp(spread + (rnd(i) - .5) * .25), j = Math.sin(t * 2.4 + i) * 1.4; dot(lerp(cx + px, fx, ei(k)) + j, lerp(cy + py, fy, ei(k)), sz * (1 + .3 * rnd(i + 2)), toCol, a * (.55 + .45 * rnd(i + 5))); });
}
function grass(cx, cy, n, r, h, t, t0, seed, a = 1, c = LINE.grass) {
  const u = seg(t, t0, t0 + 1.6); if (u <= 0 || a <= 0) return;
  for (let i = 0; i < n; i++) { const b = (rnd(seed + i) - .5) * 2 * r, k = clamp(u * 1.4 - rnd(seed + i * 3) * .4), hh = h * (.5 + rnd(seed + i * 5) * .7) * eo(k); if (hh < 1) continue; const sw = Math.sin(t * 1.8 + i) * .14 * hh + (rnd(seed + i * 2) - .5) * hh * .5, x0 = cx + b, pts = []; for (let q = 0; q <= 8; q++) { const v = q / 8; pts.push([x0 + sw * v * v, cy - hh * v]); } stroke(pts, c, a * (.35 + .5 * rnd(seed + i * 7)), 2.2); }
}
function grassWord(P, cx, cy, t, t0, a) { if (a <= 0) return; P.forEach(([px, py], i) => { const d0 = t0 + (py + 200) / 400 * .9 + rnd(i) * .3, k = seg(t, d0, d0 + .5); if (k <= 0) return; const len = 18 * eo(k), sw = Math.sin(t * 2 + i) * 3; stroke([[cx + px, cy + py + 9], [cx + px + sw, cy + py + 9 - len]], LINE.grass_word, a * .8, 2.4); if (k > .8) dot(cx + px + sw, cy + py + 9 - len, 4, GREEN, a * .5); }); }

// ---------- 文字（不跟镜头动） ----------
function hud() { g.setTransform(1, 0, 0, 1, 0, 0); g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1; }
function line(lines, t, t0, t1, y, size = CAPTION.size, keyIdx = -1) {
  if (t < t0 || t >= t1) return; const a = Math.min(seg(t, t0, t0 + CAPTION.fade_in), 1 - seg(t, t1 - CAPTION.fade_out, t1)), pop = lerp(CAPTION.pop, 1, eo(seg(t, t0, t0 + CAPTION.pop_dur)));
  g.save(); hud(); g.globalAlpha = a; g.font = `${CAPTION.weight} ${size}px ${FONT}`; g.textAlign = 'center'; g.textBaseline = 'middle';
  lines.forEach((s, i) => { const yy = y + i * size * CAPTION.gap; g.setTransform(pop, 0, 0, pop, CX * (1 - pop), yy * (1 - pop)); g.shadowColor = CAPTION.glow; g.shadowBlur = CAPTION.blur; g.fillStyle = i === keyIdx ? CAPTION.key : CAPTION.color; g.fillText(s, CX, yy); g.shadowBlur = 0; g.fillText(s, CX, yy); });
  g.restore();
}
function tag(s, x, y, a, c = TAG.color, size = TAG.size) { if (a <= 0 || !s) return; g.save(); g.globalCompositeOperation = 'source-over'; g.globalAlpha = Math.min(1, a); g.font = `${TAG.weight} ${size}px ${FONT}`; g.textAlign = 'center'; g.shadowColor = TAG.glow; g.shadowBlur = TAG.blur; g.fillStyle = c; g.fillText(s, x, y); g.restore(); }
function yearText(t) {
  const Y = C.years || []; if (!Y.length) return;
  const roll = (r) => { const v = Math.round(Math.exp(lerp(Math.log(r.from), Math.log(r.to), eio(seg(t, r.t0, r.t1)))) / (r.round || 100)) * (r.round || 100); return `${r.prefix || ''}${v.toLocaleString('en-US')}${r.suffix || ''}`; };
  const e = Y.find(y => t < y.until) || Y[Y.length - 1], v = e.roll ? roll(e.roll) : e.text;
  if (!v) return;
  g.save(); hud(); g.font = `${YEAR.weight} ${YEAR.size}px ${FONT}`; g.textAlign = 'center'; g.fillStyle = YEAR.color; g.shadowColor = YEAR.glow; g.shadowBlur = YEAR.blur; g.fillText(v, CX, YEAR.y); g.restore();
}

// ---------- 世界层：一批陆地点在地球和平面地图之间插值（L0042） ----------
let WORLD = null;
function buildWorld(w) {
  const F0 = { lon: MAP.lon0, lat: MAP.lat0, z: 1 };
  const V = trackV((w.view || [[0, F0]]).map(([t, v, h]) => [t, focus(v.lon, v.lat, v.z), h]));
  const R = track((w.radius || [[0, 440]]).map(([t, r, h]) => [t, Math.log(r), h]));
  const L = track((w.center || [[0, [MAP.lon0, MAP.lat0]]]).map(([t, c, h]) => [t, c[0], h]));
  const P = track((w.center || [[0, [MAP.lon0, MAP.lat0]]]).map(([t, c, h]) => [t, c[1], h]));
  const morph = linear(w.morph || [[0, 0]]), alpha = linear(w.alpha || [[0, 1]]), collapse = linear(w.collapse || [[0, 0]]), bend = linear(w.bend || [[0, BEND]]);
  return { V, R, L, P, morph, alpha, collapse, bend, tint: w.tint || [] };
}
// 当前帧的世界状态 + 投影函数 P(lon, lat) -> [x, y, 朝向]
function worldAt(t, boost) {
  const R = Math.exp(WORLD.R(t)), L0 = WORLD.L(t), P0 = WORLD.P(t), V = WORLD.V(t), morph = WORLD.morph(t), alpha = WORLD.alpha(t), colv = ei(WORLD.collapse(t)), bend0 = WORLD.bend(t);
  const m = eio(morph);
  const P = (lon, lat) => { let a = proj(lon, lat, L0, P0, R); if (morph > 0) { const b = flat(lon, lat, V); a = [lerp(a[0], b[0], m), lerp(a[1], b[1], m), lerp(a[2], 1, m)]; } if (colv > 0) a = [lerp(a[0], CX, colv), lerp(a[1], CY, colv), a[2]]; return a; };
  const zz = V.z * (morph > .5 ? 1 : 0);
  const la = seg(Math.log(R), Math.log(LAND_DOT.fade_far_R), Math.log(LAND_DOT.fade_near_R)) * alpha * (1 - .62 * seg(zz, 1.2, 3.2)) * (1 - seg(zz, 4, 7));
  const tints = WORLD.tint.filter(r => t >= r.t0 && t < r.t1);
  const tint = (lo, lt) => { for (const r of tints) if ((!r.lon || (lo >= r.lon[0] && lo <= r.lon[1])) && (!r.lat || (lt >= r.lat[0] && lt <= r.lat[1]))) return col(r.color); return PALE; };
  if (la > 0) {
    if (morph < 1) { const rim = g.createRadialGradient(CX, CY, R * RIM.inner, CX, CY, R * RIM.outer); rim.addColorStop(0, 'rgba(80,120,200,0)'); rim.addColorStop(RIM.mid, `rgba(90,140,230,${RIM.alpha * la * (1 - morph) * (1 - colv)})`); rim.addColorStop(1, 'rgba(80,120,200,0)'); g.globalAlpha = 1; g.fillStyle = rim; g.beginPath(); g.arc(CX, CY, R * RIM.outer, 0, 7); g.fill(); }
    const s = lerp(Math.max(1.4, R / 210), 2.4 * Math.min(V.z, 2.2), morph), bend = 1 - bend0 * Math.sin(Math.PI * clamp(morph));
    for (let i = 0; i < LAND.length; i++) { const [lo, lt] = LAND[i], [x, y, c] = P(lo, lt); if (c <= 0) continue; const tc = tint(lo, lt); dot(x, y, s * LAND_DOT.size_mul, tc, la * (LAND_DOT.base + LAND_DOT.facing * c) * (1 - LAND_DOT.jitter + LAND_DOT.jitter * rnd(i)) * bend * boost * (tc === BLUE ? LAND_DOT.blue_alpha : 1)); }
  }
  return { P, V, R, m, morph, alpha, col: colv };
}
const arcPts = (A, B, ctx, lift, head = 1) => { const pts = []; for (let u = 0; u <= head + 1e-6; u += .02) { const [lo, la] = slerp(A, B, Math.min(u, head)), [x, y] = ctx.P(lo, la); pts.push([x, y - Math.sin(Math.PI * u) * lift * ctx.V.z * ctx.m]); } return pts; };
const outOf = (e, t) => e.out ? 1 - seg(t, e.out[0], e.out[1]) : 1;

// ---------- 元素（每种都是成片里的一段代码，参数化） ----------
// 粒子字的来源 / 去向
function sourceFn(src, ctx, t) {
  if (!src || src.type === 'scatter') { const s = src || {}, cx = s.cx ?? CX, cy = s.cy ?? CY, w = s.w ?? 900, h = s.h ?? 400; return i => [cx + (rnd(i) - .5) * w, cy + (rnd(i + 3) - .5) * h]; }
  if (src.type === 'point') return () => { const q = ctx.P(src.at[0], src.at[1]); return [q[0], q[1]]; };
  if (src.type === 'land') { const k = src.stride || 7; return i => { const L = LAND[(i * k) % LAND.length], q = ctx.P(L[0], L[1]); return [q[0], q[1]]; }; }
  if (src.type === 'cities') return i => { const L = LAND[CITIES[i % CITIES.length]], q = ctx.P(L[0], L[1]); return [q[0], q[1]]; };
  return () => [CX, CY];
}
const EL = {
  // 起点：一个金点亮起 → 炸开成粒子字 → 变成一圈人（光点）+ 火光（L0045）
  origin(e, t, ctx) {
    const [a0, a1] = e.appear || [.1, .9], [b0, b1, b2, b3] = e.burst || [.9, 1.3, 2.1, 2.5], [p0, p1] = e.crowd || [2.4, 3.6], N = e.n || 14, [f0, f1, f2, f3] = e.fire || [2.6, 3.4, 9.4, 10.2];
    if (t >= (e.until ?? 1e9)) return;
    const hp = ctx.P(e.at[0], e.at[1]), near = ctx.R / (e.near_R || 30000); if (hp[2] <= 0) return;
    const fade = outOf(e, t), burst = seg(t, b0, b1) * (1 - seg(t, b2, b3)), n = Math.round(lerp(1, N, seg(t, p0, p1))), fire = seg(t, f0, f1) * (1 - seg(t, f2, f3));
    if (fire > 0) for (let i = 0; i < 9; i++) dot(hp[0] + Math.sin(t * 7 + i) * 6 * near, hp[1] - (i * 5 + ((t * 40 + i * 13) % 30)) * near, (34 - i * 2.4) * Math.max(.18, near), WARM, fade * fire * (.6 - i * .05));
    for (let i = 0; i < n; i++) { const a = i / N * 6.283 + rnd(i) * .6 + Math.sin(t * .8 + i) * .25, rr = i === 0 && t < p0 ? 0 : (150 + rnd(i + 4) * 90 + Math.sin(t * 1.6 + i * 2) * 20) * near * seg(t, p0, p1); dot(hp[0] + Math.cos(a) * rr, hp[1] + Math.sin(a) * rr * .55, (i === 0 ? 46 : 26) * Math.max(.2, near), GOLD, fade * (i === 0 ? ss(seg(t, a0, a1)) * (1 - burst) : seg(t, p0 + i * .06, p0 + .4 + i * .06)) * (.85 + .15 * Math.sin(t * 3 + i))); }
  },
  // 迁徙 / 航线：沿经纬点走的光点彗尾（style "comet"）或一条亮线 + 头部光点（style "line"）
  route(e, t, ctx) {
    const head = seg(t, e.t0, e.t1), fade = outOf(e, t) * (e.style === 'line' ? 1 : ctx.alpha); if (head <= 0 || fade <= 0) return;
    const line = e.style === 'line', step = line ? .005 : .004, c = line ? LINE.path : LINE.route;
    const pts = []; for (let u = 0; u <= head; u += step) { const [lo, l2] = routeAt(e.path, u), q = ctx.P(lo, l2); if (q[2] > 0) pts.push(q); else if (pts.length) { stroke(pts, c, (line ? .7 : .55) * fade, line ? 3 : 2); pts.length = 0; } }
    stroke(pts, c, (line ? .7 : .55) * fade, line ? 3 : 2);
    if (line) { const h = pts[pts.length - 1]; if (h) dot(h[0], h[1], 18, GOLD, fade); }
    else for (let j = 0; j < 26; j++) { const u = head - j * .012 - ((t * 1.7 + j * .37) % .012); if (u < 0) continue; const [lo, l2] = routeAt(e.path, u), q = ctx.P(lo, l2); if (q[2] > 0) dot(q[0], q[1], 9 - j * .22, GOLD, fade * (1 - j / 30)); }
    if (e.label) { const q = ctx.P(e.label.at[0], e.label.at[1]); tag(e.label.text, q[0], q[1], seg(t, e.t0 + .4, e.t0 + .8) * outOf(e, t)); }
  },
  // 一圈营地：几处同时亮起（L0043）
  cluster(e, t, ctx) {
    e.points.forEach(([lo, la, keep], i) => {
      const on = seg(t, e.t0 + i * (e.stagger ?? .15), e.t0 + .6 + i * (e.stagger ?? .15)) * ctx.alpha; if (on <= 0) return; const [x, y, c] = ctx.P(lo, la); if (c <= 0) return;
      const off = 1 - (e.dim ? seg(t, e.dim[0], e.dim[1]) * (keep ? 0 : .75) : 0), fade = outOf(e, t);
      dot(x, y, 46, WARM, on * .3 * c * off * fade); for (let k = 0; k < 7; k++) dot(x + (rnd(i * 9 + k) - .5) * 34, y + (rnd(i * 7 + k) - .5) * 24, 16, GOLD, on * off * fade * (.55 + .45 * Math.sin(t * (2 + i * .4) + k)) * c);
    });
  },
  // 地点：金色光点 + 暖色晕 + 小标签；grass:true 时是绿草线 + 绿点（种地）；beam 是向上的一道光
  place(e, t, ctx) {
    const on = seg(t, e.t0, e.t0 + .4) * (1 - seg(t, e.t1 - .6, e.t1)); if (on <= 0) return;
    const [x, y, c] = ctx.P(e.at[0], e.at[1]); if (c <= 0) return; const V = ctx.V, k = col(e.color || 'GOLD');
    if (e.grass) { grass(x, y + 6 * V.z, 30, 22 * V.z, 46 * V.z, t, e.t0, e.seed || 40, on); dot(x, y, 44 * Math.min(V.z, 3), GREEN, .38 * on); }
    else { dot(x, y, e.r || 36, k, on); dot(x, y, (e.r || 36) * 2.33, WARM, on * .3); }
    tag(e.label, clamp(x + (e.dx || 0), TAG.margin, W - TAG.margin), y + (e.dy ?? -64), on, e.label_color || TAG.color);
    if (e.beam) { const q = seg(t, e.beam[0], e.beam[1]) * on; if (q > 0) stroke([[x, y - 20], [x, y - 20 - 180 * eo(q)]], '255,210,140', q * .5, 2); }
  },
  // 一片区域的陆地点一起变亮（同一时期的两个大国）
  region(e, t, ctx) {
    const on = seg(t, e.t0, e.t0 + 1) * (1 - seg(t, e.t1 - .8, e.t1)); if (on <= 0) return;
    const pulse = .7 + .3 * Math.sin(t * 2.4), k = col(e.color || 'GOLD');
    for (let i = 0; i < LAND.length; i++) { const [lo, la] = LAND[i]; if (!e.boxes.some(([a, b, c2, d]) => lo >= a && lo <= b && la >= c2 && la <= d)) continue; const [x, y, c] = ctx.P(lo, la); if (c <= 0) continue; dot(x, y, 8, k, on * pulse * .8); }
    (e.labels || []).forEach(L => { const q = ctx.P(L.at[0], L.at[1]); tag(L.text, q[0], q[1], on, L.color); });
  },
  // 弧线：没线 = 互不知道，虚线 = 传闻，弧线落地 = 连上，红线 = 冲突（L0043）
  arc(e, t, ctx) {
    const k = seg(t, e.t0, e.t1), fade = outOf(e, t); if (k <= 0 || fade <= 0) return;
    const head = e.ease === 'linear' ? k : eo(k), c = e.color === 'red' ? LINE.red : (e.color === 'path' ? LINE.path : LINE.gold);
    const bundle = e.bundle || 1;
    for (let j = 0; j < bundle; j++) {
      const pts = arcPts(e.from, e.to, ctx, (e.lift ?? 30) + j * 18, bundle > 1 ? clamp(k * 1.3 - j * .08) : head);
      if (e.dashed) g.setLineDash([4, 10]);
      stroke(pts, c, (e.alpha ?? .5) * fade, e.width || 2); g.setLineDash([]);
      if (j === 0) {
        for (let q = 0; q < (e.travellers || 0); q++) { const u = ((t - e.t0) * (e.speed || .4) + q / e.travellers) % 1, p = pts[Math.floor(u * (pts.length - 1))]; if (p) dot(p[0], p[1], 7, GOLD, fade * k); }
        const h = pts[pts.length - 1];
        if (e.head_dot && h) dot(h[0], h[1], 22, GOLD, fade);
        if (e.landing && h && t > e.t1) dot(h[0], h[1], 160 * eo(seg(t, e.t1, e.t1 + .8)), WARM, (1 - seg(t, e.t1, e.t1 + 1)) * .8);
      }
    }
    if (e.impact && t > e.t1) { const tq = ctx.P(e.to[0], e.to[1]), kk = seg(t, e.t1, e.t1 + 1.4); for (let i = 0; i < 40; i++) { const a = rnd(i) * 6.283; dot(tq[0] + Math.cos(a) * eo(kk) * (80 + rnd(i + 1) * 160), tq[1] + Math.sin(a) * eo(kk) * (60 + rnd(i + 2) * 100), 8, RED, (1 - kk)); } }
    if (e.label) { const q = ctx.P(e.label.at[0], e.label.at[1]); tag(e.label.text, q[0], q[1], seg(t, e.t0 + .2, e.t0 + .6) * fade); }
  },
  // 一处爆发：节拍上脉冲的大光点 + 四散的纸片（印刷、发明）
  burst(e, t, ctx) {
    if (t < e.t0 || t > e.t1) return; const [x, y] = ctx.P(e.at[0], e.at[1]), beats = e.beats || [];
    const st = beats.map(s => Math.exp(-Math.max(0, t - s) * 8) * (t > s ? 1 : 0)).reduce((a, b) => a + b, 0);
    dot(x, y, 60 + st * 50, GOLD, .7 + st * .3);
    for (let i = 0; i < (e.n || 90); i++) { const b = beats[i % Math.max(1, beats.length)] ?? e.t0, k = seg(t, b, b + 2.2); if (k <= 0) continue; const a = rnd(i) * 6.283, r = eo(k) * (260 + rnd(i + 2) * 420) * ctx.V.z / 3.4; g.globalAlpha = (1 - k) * .9; g.fillStyle = 'rgb(255,225,170)'; g.fillRect(x + Math.cos(a) * r - 5, y + Math.sin(a) * r * .6 - 7, 10, 14); }
    if (e.label) tag(e.label, x, y - 110, seg(t, e.t0, e.t0 + .4) * (1 - seg(t, e.t1 - .6, e.t1)));
  },
  // 人口变多：整张地图的陆地点一起变亮，并撒一层闪烁的金点
  swarm(e, t, ctx) {
    const pop = 1 + 1.4 * seg(t, e.t0, e.t1); if (pop <= 1) return; const fade = outOf(e, t);
    for (let i = 0; i < (e.n || 900); i++) { const L = LAND[(i * 13) % LAND.length], [x, y] = ctx.P(L[0] + (rnd(i) - .5) * 2, L[1] + (rnd(i + 1) - .5) * 2); dot(x, y, 5, GOLD, fade * (pop - 1) * .5 * (.5 + .5 * Math.sin(t * 6 + i))); }
  },
  // 粒子字（L0044）：从来源聚成字，停住，再散到去向
  particle_word(e, t, ctx) {
    const P = GLYPH[e.key]; const [i0, i1] = e.in, end = e.fade ? e.fade[1] : (e.out ? e.out[1] : 1e9);
    if (t <= i0 || t >= end) return; const a = (e.alpha ?? 1) * (e.fade ? 1 - seg(t, e.fade[0], e.fade[1]) : 1), c = col(e.color || 'GOLD'), sz = e.dot || 4.6;
    if (e.out && e.to && e.to.type === 'land' && t >= e.out[0]) {
      const out = seg(t, e.out[0], e.out[1]), to = sourceFn(e.to, ctx, t);
      P.forEach(([px, py], i) => { const [fx, fy] = to(i), k = ei(clamp(out * 1.25 - rnd(i) * .25)); dot(lerp(e.x + px, fx, k), lerp(e.y + py, fy, k), lerp(sz, 2.4, k), mixc(c, PALE, k), lerp(.9, .4, k) * a); });
      return;
    }
    const spread = 1 - eo(seg(t, i0, i1)) + (e.out ? ei(seg(t, e.out[0], e.out[1])) : 0);
    const from = sourceFn(e.out && t >= e.out[0] && e.to ? e.to : e.from, ctx, t);
    particleWord(P, e.x, e.y, t, from, c, a, spread, sz);
  },
  // 草线字：关键词由一根根长出来的绿草线拼成
  grass_word(e, t) { const P = GLYPH[e.key]; if (t < e.t0 || (e.out && t >= e.out[1])) return; grassWord(P, e.x, e.y, t, e.t0, outOf(e, t)); },
  // 广播：天上一点连到地球上的很多城市（同时看到同一件事）
  broadcast(e, t, ctx) {
    const moon = [CX + (e.from?.[0] ?? 330), CY + (e.from?.[1] ?? -560)], fade = 1 - ctx.col;
    if (t > e.t0) dot(moon[0], moon[1], 40, PALE, seg(t, e.t0, e.t0 + .6) * fade * outOf(e, t));
    const l0 = e.lines?.[0] ?? e.t0 + .4, l1 = e.lines?.[1] ?? l0 + 2.2;
    if (t > l0 && t < l1) CITIES.slice(0, e.n || 40).forEach(ci => { const L = LAND[ci], q = ctx.P(L[0], L[1]); if (q[2] <= 0) return; const k = seg(t, l0, l0 + .4); stroke([moon, [q[0], q[1]]], LINE.pale, .16 * k * (1 - seg(t, l1 - .6, l1)), 1.2); dot(q[0], q[1], 14, PALE, k * (.6 + .4 * Math.sin(t * 9))); });
  },
  // 城市之间连成网（在地球上走大圆）
  links(e, t, ctx) {
    if (t <= e.t0 || (e.out && t >= e.out[1])) return; const fade = (1 - ctx.col) * outOf(e, t);
    CITIES.slice(0, e.n || CITIES.length).forEach((ci, i) => { const j = CITIES[(i * 7 + 3) % CITIES.length], A = LAND[ci], B = LAND[j], k = seg(t, e.t0 + i * (e.stagger ?? .025), e.t0 + .6 + i * (e.stagger ?? .025)); if (k <= 0) return; const pts = []; for (let u = 0; u <= k; u += .05) { const [lo, la] = slerp(A, B, u), q = ctx.P(lo, la); if (q[2] > 0) pts.push([q[0], q[1]]); } stroke(pts, LINE.gold, .38 * fade, 1.6); const h = pts[pts.length - 1]; if (h) dot(h[0], h[1], 7, GOLD, fade * k); });
  },
  // 从中心扩散的圆环（消息传遍世界）
  rings(e, t, ctx) {
    for (let k = 0; k < (e.n || 3); k++) { const s0 = e.t0 + k * (e.gap ?? .9), u = seg(t, s0, s0 + (e.dur ?? 1.1)); if (u <= 0 || u >= 1) continue; g.globalAlpha = (1 - u) * .7 * (1 - ctx.col); g.strokeStyle = `rgb(${LINE.gold})`; g.lineWidth = 4; g.beginPath(); g.arc(CX, CY, (e.r ?? 440) * eo(u), 0, 7); g.stroke(); }
  },
  // 收成一个点（结尾）
  core(e, t) { if (t > e.t0) dot(CX, CY, (e.r ?? 60) + 10 * Math.sin(t * 3), col(e.color || 'GOLD'), seg(t, e.t0, e.t0 + .8) * outOf(e, t)); },
};

// ---------- 镜头冲击：推镜、轻转、震动（L0047） ----------
let PUNCH = [], SHAKE = [];
function camFX(t) {
  let s = 1, r = 0, dx = 0, dy = 0;
  PUNCH.forEach((p, i) => { const d = t - p; if (d < 0 || d > PUNCH_FX.span) return; const k = d < PUNCH_FX.attack ? eo(d / PUNCH_FX.attack) : Math.exp(-(d - PUNCH_FX.attack) * PUNCH_FX.decay); s += PUNCH_FX.scale * k; r += (i % 2 ? 1 : -1) * PUNCH_FX.rot * k; });
  SHAKE.forEach(([p, A]) => { const d = t - p; if (d < 0 || d > SHAKE_FX.span) return; const k = A * Math.exp(-d * SHAKE_FX.decay); dx += Math.sin(d * SHAKE_FX.fx) * k; dy += Math.cos(d * SHAKE_FX.fy) * k; });
  return { s, r, dx, dy };
}

function scene(t) {
  g.globalCompositeOperation = 'lighter';
  for (let i = 0; i < AMBIENT.n; i++) dot(rnd(i) * W * 1.2 - W * .1, rnd(i + 50) * H * 1.1 - H * .05, AMBIENT.size[0] + rnd(i + 9) * AMBIENT.size[1], PALE, AMBIENT.alpha[0] + AMBIENT.alpha[1] * Math.sin(t * AMBIENT.speed + i));
  const swarms = (C.elements || []).filter(e => e.type === 'swarm'), boost = swarms.reduce((b, e) => b * (1 + 1.4 * seg(t, e.t0, e.t1)), 1);
  const ctx = worldAt(t, boost);
  for (const e of C.elements || []) { const fn = EL[e.type]; if (fn) fn(e, t, ctx); }
}

function renderAt(T) {
  const t = tauOf(T), fx = camFX(T);
  g.setTransform(1, 0, 0, 1, 0, 0); g.globalCompositeOperation = 'source-over'; g.globalAlpha = 1; g.fillStyle = BG; g.fillRect(0, 0, W, H);
  const c = Math.cos(fx.r) * fx.s, s = Math.sin(fx.r) * fx.s;
  g.setTransform(c, s, -s, c, CX - (c * CX - s * CY) + fx.dx, CY - (s * CX + c * CY) + fx.dy);
  scene(t);
  hud(); yearText(t);
  for (const L of C.captions || []) line(L.lines, t, L.t0, L.t1, L.y ?? CAPTION.y, L.size ?? CAPTION.size, L.key ?? -1);
}

async function loadContent(content) {
  C = content; [W, H] = content.size; CX = W / 2; CY = Math.round(H * CENTER_Y);
  cv.width = W; cv.height = H;
  WARP = content.warp || [[0, content.story_duration, 1]];
  WORLD = buildWorld(content.world || {});
  PUNCH = (content.punch || []).map(tOf); SHAKE = (content.shake || []).map(([a, k]) => [tOf(a), k]);
  LAND = (await fetch('data/land.json').then(r => r.json())).filter(p => p[1] > -55 && Math.abs(p[1] + 16.4) > .05);
  CITIES = []; for (let i = 0; i < 70; i++) CITIES.push(((i * 389) % 4000) % LAND.length);
  const text = JSON.stringify(content.captions || []) + JSON.stringify(content.years || []) + JSON.stringify(content.elements || []) + '0123456789,';
  for (const w of [500, 600, 900]) await document.fonts.load(`${w} 100px ${FONT}`, text);
  GLYPH = {}; (content.elements || []).forEach((e, i) => { if (e.type === 'particle_word' || e.type === 'grass_word') { e.key = 'w' + i; GLYPH[e.key] = sampleText(e.text, e.size, e.step || 7, e.weight || 900); } });
  const DUR = tOf(content.story_duration);
  window.DUR = DUR;
  window.EVENTS = (content.sfx || []).map(e => ({ t: tOf(e.t), type: e.type, dur: (e.dur || 1) / speedAt(e.t), n: e.n }));
  renderAt(0); window.READY = true;
  return { fps: content.fps, W, H, duration: DUR, nframes: Math.round(DUR * content.fps) };
}

window.loadContent = loadContent;
window.renderAt = renderAt;
window.render = renderAt;
// 不经 render.mjs 直接打开页面预览：?content=example/content.json&t=12
(async () => {
  const q = new URLSearchParams(location.search);
  if (q.get('content')) { await loadContent(await fetch(q.get('content')).then(r => r.json())); renderAt(+(q.get('t') || 0)); }
})();
