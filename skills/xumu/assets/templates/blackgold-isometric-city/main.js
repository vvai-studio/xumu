// 黑金等距城 · 模板引擎（来自样片《一条视频，10 亿美元》v2.1，2026-11-29）
// 确定性逐帧：window.renderAt(t)（别名 window.seek）只依赖 t。所有题材内容在 content.json，本文件只放风格。
// 页面参数：?content=example/content.json（相对模板目录）&ed=pack（随包版：pack:"placeholder" 的素材换"示意"占位）
"use strict";

// =====================================================================================
// 一、风格常量（对应 library/styles/blackgold-isometric-city/style.json，改内容时不要动）
// =====================================================================================
// spec.palette / spec.brief.material：只有黑、金、白三族，红只给否定
const PALETTE = {
  bgCenter: "#2a241b", bgMid: "#14110d", bgEdge: "#060503",          // 背景中心暖褐、四周压暗
  roof: "#2e2e33", faceL: "#1d1d21", faceR: "#131316",               // 楼三面（样片实测值，略暗于 style.json 草稿 #383838/#282828/#181818）
  edge: [206, 172, 112],                                             // 暗金细描边
  winGold: [207, 159, 101], winDark: [36, 33, 41], darkGold: [58, 52, 42], // 亮窗 #CF9F65
  goldBldg: [[150, 112, 58], [201, 154, 85]], goldBldgR: [[110, 80, 40], [156, 116, 56]], goldRoof: [[200, 160, 100], [236, 204, 150]],
  ground: [[20, 18, 15], [54, 44, 28]], groundEdge: "201,164,92",
  dimInk: "8,7,5", titleShade: "4,3,2",
  ring: "242,232,210", glow: ["rgba(255,214,150,0.9)", "rgba(240,180,100,0.35)", "rgba(240,170,90,0)"],
};
// spec.fonts：标题 / 字幕思源黑体，英文副行、HUD、资料卡抬头等宽（字体不随模板分发，见 README）
const FONTS = {
  sans: '"Noto Sans SC", "Source Han Sans SC", "Microsoft YaHei", "PingFang SC", sans-serif',
  mono: '"JetBrains Mono", "IBM Plex Mono", Consolas, "Courier New", monospace',
};
// spec.brief.scene：圆形街区，街道每 4 格，楼 0.8 格见方，0.75–1.35 格高，偶有 2–3.4 格高楼
const CITY = {
  radius: 7.6, streetEvery: 4, bldg: 0.8, hMin: 0.75, hRand: 0.6, tallP: 0.93, tallMin: 2.0, tallRand: 1.4,
  hero: { x: -1, y: -1, w: 2, d: 2, h: 1.5 },                          // 主角店（原点）
  plots: [[-19, 0], [19, 0], [0, -19], [0, 19], [-19, -19], [19, 19], [-19, 19], [19, -19]], plotRadius: 6.2, // 扩散成城时滑入的地块
  bokeh: 44, detailZoom: 18,                                         // 散景颗数；镜头 z < 18 时楼不画店面细节
  dimMax: 0.45,                                                      // 屏幕 / 卡片在场时城最多压暗约 45%（城一直是舞台）
  floorH: 0.42,                                                      // 金塔每层高
};
// spec.brief.motion / signature_moves：帧数（30 fps 下）
const FR = {
  titleIn: 6, titleOpen: 10, titleOut: 5, titleGap: 6, ring: 8,     // 标题：新词 6 帧、开场大字 10 帧糊→清、旧词 5 帧糊化、椭圆圈 8 帧
  subOut: 4, chapter: 6, strike: 6,                                  // 字幕 4 帧淡出；章节角标 6 帧溶解；删除线 6 帧
  cardIn: 8, cardOut: 6, screenRise: 13, screenContent: 10,          // 资料卡 8 帧由糊到清；屏幕升起 13 帧、内容晚 10 帧
  hlSweep: 12, underline: 8, trIn: 6, counterOut: 5,                 // 荧光笔每段 12 帧；下划线 8 帧；原文大意条 6 帧擦出
};
const MOTION = {
  counterPow: 2.6,          // 计数器 easeOut 幂次（style.json：约 2.5）
  pushZoom: 1.8,            // 资料卡推近到荧光笔那一句的倍数（原文字形约 36–40 px @1080）
  pushLead: 58,             // 推近后句首离视窗左缘的像素
  cardDrift: 0.012,         // 卡片在场时每秒慢推 1.2%
  cometDur: 0.6, cometStep: 0.12, cometTrail: 26,                   // 彗星 0.6 s（约 16–18 帧）、每颗错 0.12 s
  towerDur: 2.15, towerFloors: 13,                                   // 店逐层长成金塔
  lightsStagger: 0.6,                                                // 开场窗灯随机亮的时间跨度
};
// spec.captions / layout（@1080）
const LAYOUT = {
  titleY: 206, titleOpenY: 430,                                       // 主标题墨迹 y≈200–315；开场大字先在 430 再上移
  hudInset: 38, hudArm: 46, hudTextX: 100, hudTextY: 50,              // 四角取景器
  titleShadeH: 430, subShadeH: 190,                                   // 标题区背后、字幕区下沿压暗
  vignette: [420, 1150, 0.78],
  screenGlass: [860, 589], cardW: 900, cardH: 300,
};

// =====================================================================================
// 二、工具
// =====================================================================================
const Q = new URLSearchParams(location.search);
const PACK = (Q.get("ed") || "") === "pack";
const CONTENT_URL = Q.get("content") || "example/content.json";
const BASE = new URL(CONTENT_URL, location.href);              // 素材路径相对 content.json
const $ = (s, r = document) => r.querySelector(s);
const el = (tag, cls, html, parent) => { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; if (parent) parent.appendChild(e); return e; };
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const lerp = (a, b, u) => a + (b - a) * u;
const seg = (t, a, b) => clamp((t - a) / (b - a));
const eOut = (u, p = 3) => 1 - Math.pow(1 - u, p);
const eIn = (u, p = 3) => Math.pow(u, p);
const eSine = (u) => 0.5 - 0.5 * Math.cos(Math.PI * u);
const eIO = (u) => (u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2);
const EASE = { io: eIO, in: (u) => eIn(u, 3), out: (u) => eOut(u, 3), sine: eSine, lin: (u) => u };
const hash = (n) => { let x = Math.imul(n ^ 0x9e3779b9, 0x85ebca6b); x ^= x >>> 13; x = Math.imul(x, 0xc2b2ae35); x ^= x >>> 16; return (x >>> 0) / 4294967296; };
const url = (p) => new URL(p, BASE).href;
const cjk = (s) => String(s).replace(/([⺀-鿿　-〿＀-￯]+)/g, '<span class="cn">$1</span>'); // 中文段落用黑体，其余等宽
const loadImg = (src) => new Promise((res) => { const im = new Image(); im.onload = () => res(im); im.onerror = () => { console.log("图片加载失败 " + src); res(null); }; im.src = src; });

let C = null, W = 1920, H = 1080, FPS = 30, F = 1 / 30, DUR = 10;
const P = {}; let MARKS = {};
// 时间锚点：数字 | "p3"（句首）| "p3.end" | "p3@词" | "p3@词.end" | "p3@词#2"（第 2 个同名词）| "$mark" | "END"，后面可跟 +0.2 / -0.1
function T(spec, depth = 0) {
  if (spec == null) return null;
  if (typeof spec === "number") return spec;
  let s = String(spec).trim(); if (/^-?\d*\.?\d+$/.test(s)) return parseFloat(s);
  let off = 0; const mo = s.match(/([+-]\d*\.?\d+)$/); if (mo && mo.index > 0) { off = parseFloat(mo[1]); s = s.slice(0, mo.index).trim(); }
  let edge = "start"; if (s.endsWith(".end")) { edge = "end"; s = s.slice(0, -4); } else if (s.endsWith(".start")) s = s.slice(0, -6);
  if (s.startsWith("$")) { const m = MARKS[s.slice(1)]; if (m == null || depth > 8) throw new Error("没有这个 mark：" + s); return T(m, depth + 1) + off; }
  if (s === "END") return DUR + off;
  const [pid, wrest] = s.split("@"); const p = P[pid]; if (!p) throw new Error("没有这个句子 id：" + pid);
  if (wrest == null) return (edge === "end" ? p.t1 : p.t0) + off;
  const [wt, kk] = wrest.split("#"); const nth = (parseInt(kk || "1", 10) || 1) - 1; const ws = p.words || [];
  const hits = []; ws.forEach((w, i) => { if (w.text.includes(wt)) hits.push([i, i]); });
  if (!hits.length) ws.forEach((w, i) => { // 词被 TTS 拆开了（"一万两千" = "一万" + "两千"）：从这里起连着拼，拼得出就算
    if (!w.text || !wt.startsWith(w.text)) return; let s = "", j = i; while (j < ws.length && s.length < wt.length) s += ws[j++].text; if (s.startsWith(wt)) hits.push([i, j - 1]); });
  const hit = hits[nth] || hits[0]; if (!hit) throw new Error(`句子 ${pid} 里没有词「${wt}」`);
  return (edge === "end" ? ws[hit[1]].t1 : ws[hit[0]].t0) + off;
}

// =====================================================================================
// 三、城：一片街区（主角店在原点），四周是暗地
// =====================================================================================
const C30 = Math.cos(Math.PI / 6), S30 = 0.5;
const cam = { x: 0, y: 0, z: 42, oy: 0.6, sx: 0 };
const iso = (x, y, z) => [(x - y) * C30, (x + y) * S30 - z];
const scr = (x, y, z) => { const [ix, iy] = iso(x, y, z); const [cx, cy] = iso(cam.x, cam.y, 0); return [W / 2 + cam.sx + (ix - cx) * cam.z, H * cam.oy + (iy - cy) * cam.z]; };
const HERO = CITY.hero;
function makeBlock(seed, R, sparse) {
  const bs = []; const sE = CITY.streetEvery;
  for (let gx = -9; gx <= 8; gx++) for (let gy = -9; gy <= 8; gy++) {
    if (((gx + 9) % sE) === 0 || ((gy + 9) % sE) === 0) continue;
    const cx = gx + 0.5, cy = gy + 0.5; const d = Math.hypot(cx, cy);
    if (d > R + (hash(seed * 13 + gx * 7 + gy * 31) - 0.5) * 2.2) continue;
    if (!sparse && gx >= -2 && gx <= 1 && gy >= -2 && gy <= 1) continue;
    const r = hash(seed * 7919 + gx * 131 + gy * 977); if (r < (sparse ? 0.3 : 0.12)) continue;
    const r2 = hash(seed * 31 + gx * 17 + gy * 59 + 3); const tall = r2 > CITY.tallP; const pad = (1 - CITY.bldg) / 2;
    bs.push({ x: gx + pad, y: gy + pad, w: CITY.bldg, d: CITY.bldg, h: tall ? CITY.tallMin + r2 * CITY.tallRand : CITY.hMin + hash(gx * 3 + gy * 101 + seed) * CITY.hRand, r, r2, tall, dist: d, lit0: hash(gx * 11 + gy * 7 + seed * 3), arch: hash(gx * 5 + gy * 3 + seed) > 0.55 });
  }
  bs.sort((a, b) => a.x + a.y - (b.x + b.y));
  return bs;
}
let BLOCK = [], PLOTS = [], TARGETS = [];
function buildCity(seed, nTargets) {
  BLOCK = makeBlock(seed, CITY.radius, false);
  PLOTS = CITY.plots.map(([ox, oy], i) => ({ ox, oy, bs: makeBlock(i + 4 + seed, CITY.plotRadius, true), i }));
  const c = BLOCK.filter((b) => !b.tall && b.dist > 2.5 && b.dist < 5.8); TARGETS = [];
  for (let k = 0; k < nTargets; k++) { const ang = -2.2 + k * (5.25 / Math.max(1, nTargets)); let best = null, bd = 1e9;
    for (const b of c) { const a = Math.atan2(b.y + 0.4, b.x + 0.4); const da = Math.abs(Math.atan2(Math.sin(a - ang), Math.cos(a - ang))) * 4 + Math.abs(b.dist - 4.2); if (da < bd && !TARGETS.includes(b)) { bd = da; best = b; } }
    if (best) TARGETS.push(best); }
}
const glow = (() => { const c = document.createElement("canvas"); c.width = c.height = 128; const x = c.getContext("2d"); const r = x.createRadialGradient(64, 64, 0, 64, 64, 64);
  PALETTE.glow.forEach((col, i) => r.addColorStop([0, 0.25, 1][i], col)); x.fillStyle = r; x.fillRect(0, 0, 128, 128); return c; })();
let bokeh = [];
let cv, g;
const poly = (pts, fill, stroke, lw = 1) => { g.beginPath(); g.moveTo(pts[0][0], pts[0][1]); for (let i = 1; i < pts.length; i++) g.lineTo(pts[i][0], pts[i][1]); g.closePath(); if (fill) { g.fillStyle = fill; g.fill(); } if (stroke) { g.strokeStyle = stroke; g.lineWidth = lw; g.stroke(); } };
const mix = (c1, c2, u) => `rgb(${Math.round(lerp(c1[0], c2[0], u))},${Math.round(lerp(c1[1], c2[1], u))},${Math.round(lerp(c1[2], c2[2], u))})`;
const { winGold: GOLD, winDark: DARKWIN, darkGold: DARKGOLD } = PALETTE;
function faceRect(b, face, u0, u1, v0, v1) {
  if (face === "L") { const y = b.y + b.d; return [scr(b.x + u0, y, v0), scr(b.x + u1, y, v0), scr(b.x + u1, y, v1), scr(b.x + u0, y, v1)]; }
  const x = b.x + b.w; return [scr(x, b.y + u0, v0), scr(x, b.y + u1, v0), scr(x, b.y + u1, v1), scr(x, b.y + u0, v1)];
}
function archOn(b, u0, u1, v0, v1, fill) {
  const pts = []; const uc = (u0 + u1) / 2, ru = (u1 - u0) / 2; const y = b.y + b.d;
  pts.push(scr(b.x + u0, y, v0), scr(b.x + u1, y, v0));
  for (let k = 0; k <= 10; k++) { const a = (k / 10) * Math.PI; pts.push(scr(b.x + uc + Math.cos(a) * ru, y, v1 + Math.sin(a) * ru * 1.1)); }
  poly(pts, fill);
}
function drawBox(b, lit, opt = {}) {
  const ox = opt.ox || 0, oy = opt.oy || 0, h = opt.h ?? b.h; const bb = { ...b, x: b.x + ox, y: b.y + oy, h }; const { x, y } = bb;
  const A = scr(x, y, h), B = scr(x + b.w, y, h), Cc = scr(x + b.w, y + b.d, h), D = scr(x, y + b.d, h);
  const B0 = scr(x + b.w, y, 0), C0 = scr(x + b.w, y + b.d, 0), D0 = scr(x, y + b.d, 0);
  if (Math.max(A[0], B[0], Cc[0], D[0]) < -80 || Math.min(A[0], B[0], Cc[0], D[0]) > W + 80 || Math.min(A[1], B[1]) > H + 80 || Math.max(C0[1], D0[1]) < -80) return null;
  const gold = opt.gold || 0; const E = PALETTE.edge;
  const edge = opt.edge || `rgba(${E[0]},${E[1]},${E[2]},${0.25 + 0.4 * lit})`;
  poly([D, Cc, C0, D0], gold ? mix(...PALETTE.goldBldg, gold) : PALETTE.faceL);
  poly([Cc, B, B0, C0], gold ? mix(...PALETTE.goldBldgR, gold) : PALETTE.faceR);
  poly([A, B, Cc, D], gold ? mix(...PALETTE.goldRoof, gold) : PALETTE.roof, edge, 1);
  g.strokeStyle = edge; g.lineWidth = 1; g.beginPath(); g.moveTo(D[0], D[1]); g.lineTo(D0[0], D0[1]); g.lineTo(C0[0], C0[1]); g.lineTo(B0[0], B0[1]); g.lineTo(B[0], B[1]); g.moveTo(Cc[0], Cc[1]); g.lineTo(C0[0], C0[1]); g.stroke();
  if (cam.z < CITY.detailZoom && !opt.detail) { if (lit > 0.05) poly(faceRect(bb, "R", 0.2, 0.6, h * 0.35, h * 0.7), mix(DARKGOLD, GOLD, lit)); return [(A[0] + Cc[0]) / 2, A[1]]; }
  if (gold) { const fl = Math.floor(h / CITY.floorH);
    for (let k = 0; k < fl; k++) { const v0 = k * CITY.floorH + 0.12, v1 = v0 + 0.2; poly(faceRect(bb, "L", 0.15, b.w - 0.15, v0, v1), "rgba(255,236,190,0.85)"); poly(faceRect(bb, "R", 0.15, b.d - 0.15, v0, v1), "rgba(240,205,140,0.55)"); }
    return [(A[0] + Cc[0]) / 2, A[1]]; }
  // 店面：招牌带（带两点金字）、拱门或方橱窗、门；右面一块方窗；高楼加横窗带
  const sh = Math.min(h - 0.12, 0.62);
  poly(faceRect(bb, "L", 0.05, b.w - 0.05, sh, sh + 0.16), "#0c0c0e", `rgba(${E[0]},${E[1]},${E[2]},${0.3 + 0.45 * lit})`, 1);
  poly(faceRect(bb, "L", 0.2, 0.45, sh + 0.05, sh + 0.1), mix([60, 52, 40], [236, 200, 140], lit));
  if (b.arch) archOn(bb, 0.1, 0.5, 0.0, sh - 0.25, mix(DARKWIN, GOLD, lit)); else poly(faceRect(bb, "L", 0.08, 0.52, 0.08, sh - 0.06), mix(DARKWIN, GOLD, lit));
  poly(faceRect(bb, "L", 0.58, b.w - 0.08, 0.0, sh - 0.1), mix([22, 21, 24], [120, 92, 58], lit));
  poly(faceRect(bb, "R", 0.2, b.d - 0.2, h * 0.3, h * 0.3 + Math.min(0.36, h * 0.4)), mix(DARKGOLD, GOLD, lit * 0.95));
  if (b.tall) for (let k = 2; k < h / 0.45; k++) poly(faceRect(bb, "L", 0.08, b.w - 0.08, k * 0.45 + 0.08, k * 0.45 + 0.2), mix(DARKWIN, GOLD, lit * hash(k + b.r * 99)));
  return [(A[0] + Cc[0]) / 2, A[1]];
}
function drawGround(ox, oy, R, alpha, tint = 0) {
  g.globalAlpha = alpha; g.beginPath();
  for (let k = 0; k <= 48; k++) { const a = (k / 48) * Math.PI * 2; const p = scr(ox + Math.cos(a) * (R + 1.6), oy + Math.sin(a) * (R + 1.6), 0); k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); }
  g.fillStyle = mix(...PALETTE.ground, tint); g.fill(); g.strokeStyle = `rgba(${PALETTE.groundEdge},${0.12 + 0.4 * tint})`; g.lineWidth = 1.2; g.stroke(); g.globalAlpha = 1;
}
const groundRing = (cx, cy, r, a, lw = 2) => { g.beginPath(); for (let k = 0; k <= 64; k++) { const th = (k / 64) * Math.PI * 2; const p = scr(cx + Math.cos(th) * r, cy + Math.sin(th) * r, 0); k ? g.lineTo(p[0], p[1]) : g.moveTo(p[0], p[1]); } g.strokeStyle = `rgba(${PALETTE.ring},${a})`; g.lineWidth = lw; g.stroke(); };
const glowAt = (x, y, s, a) => { if (a <= 0.003) return; g.globalAlpha = Math.min(1, a); g.drawImage(glow, x - s / 2, y - s / 2, s, s); g.globalAlpha = 1; };

// =====================================================================================
// 四、DOM 层：标题、字幕、HUD、屏幕、资料卡、计数器
// =====================================================================================
const titles = [], subs = [], chapEls = [];
let tc, meter;
// 标题标记：[金词] {大号数字}（放在 [] 里）~删除线词~ !否定红词!
function titleHTML(s) {
  const esc = (x) => x.replace(/&/g, "&amp;").replace(/</g, "&lt;");
  let h = esc(s).replace(/\{([^}]+)\}/g, '<span class="big">$1</span>');
  h = h.replace(/\[([^\]]+)\]/g, '<span class="g">$1</span>').replace(/~([^~]+)~/g, '<span class="x">$1<span class="strike"></span></span>').replace(/!([^!]+)!/g, '<span class="r">$1</span>');
  return h.split(/(<span class="(?:g|x|r)">.*?<\/span>(?:<\/span>)?)/).map((p) => (p && !p.startsWith("<span") ? `<span class="w">${p}</span>` : p)).join("");
}
function mkTitle(o) {
  const d = el("div", "title", null, $("#titles")); const k = el("div", "k", o.k || "", d); const m = el("div", "m", titleHTML(o.main || ""), d);
  const ring = el("div", "ring", null, $("#titles")); ring.style.opacity = 0; const o2 = { ...o, d, kEl: k, mEl: m, ring }; titles.push(o2); return o2;
}
function mkSub(p, gapAfter) { const d = el("div", "sub", null, $("#subs")); el("div", "zh", (p.sub || "").replace(/\[([^\]]+)\]/g, "<b>$1</b>"), d); if (p.en) el("div", "en", p.en, d); subs.push({ d, t0: p.t0 + 0.2, t1: p.t1 + gapAfter + 0.1 }); }
function mkHud() {
  const hud = $("#hudl"); const I = LAYOUT.hudInset;
  [[`left:${I}px;top:${I}px`, "border-left-width:2px;border-top-width:2px"], [`right:${I}px;top:${I}px`, "border-right-width:2px;border-top-width:2px"],
   [`left:${I}px;bottom:${I}px`, "border-left-width:2px;border-bottom-width:2px"], [`right:${I}px;bottom:${I}px`, "border-right-width:2px;border-bottom-width:2px"]].forEach(([p, b]) => { const c = el("div", "corner", null, hud); c.style.cssText += `${p};${b};width:${LAYOUT.hudArm}px;height:${LAYOUT.hudArm}px`; });
  el("div", "hud", cjk(C.meta.hud_left || ""), hud).style.cssText += `left:${LAYOUT.hudTextX}px;top:${LAYOUT.hudTextY}px`;
  tc = el("div", "hud", "", hud); tc.style.cssText += `left:${LAYOUT.hudTextX}px;bottom:${LAYOUT.hudTextY}px;color:rgba(150,145,134,.7)`;
  meter = el("div", null, null, hud); meter.id = "meter"; for (let i = 0; i < 44; i++) el("i", null, null, meter);
  const CH = C.chapters || [];
  CH.forEach((c, i) => { const e = el("div", "hud", `${c.code} · ${cjk(c.name)}`, hud); e.style.cssText += `right:${LAYOUT.hudTextX}px;top:${LAYOUT.hudTextY}px`; chapEls.push({ e, t0: T(c.at), t1: i + 1 < CH.length ? T(CH[i + 1].at) : 1e9 }); });
}
const isPH = (m) => !(m.src || m.frames) || (PACK && m.pack === "placeholder");
function phHTML(m) { return `<div class="t1">示意</div><div class="t2">${m.ph || "原位：" + (m.head || m.id)}</div>`; }
function phHead(m) { return PACK && m.pack === "placeholder" ? "示意 · 占位（随包版）" : cjk(m.head || ""); }
// 资料卡：金框 + 深色抬头（发布方 · 日期）+ 原页面（推近到荧光笔那一句）+ 中文原文大意条
async function mkCard(m) {
  const c = el("div", "card", null, $("#cards")); const fr = el("div", "frame", null, c);
  el("div", "head", `<span class="dot"></span>${phHead(m)}`, fr);
  const vw = m.view ? m.view[0] : LAYOUT.cardW, vh = m.view ? m.view[1] : LAYOUT.cardH;
  const view = el("div", "view", null, fr); view.style.width = vw + "px"; view.style.height = vh + "px"; fr.style.width = vw + "px"; if ((m.highlights || []).length) { const fadeEdges = "linear-gradient(90deg, transparent 0, #000 72px, #000 calc(100% - 56px), transparent 100%)"; view.style.webkitMaskImage = fadeEdges; view.style.maskImage = fadeEdges; }
  const inner = el("div", "inner", null, view); const o = { ...m, c, view, inner, hls: [], vw, vh, iw: vw, ih: vh, s: 1 };
  if (isPH(m)) { inner.className = "inner ph"; inner.style.width = vw + "px"; inner.style.height = vh + "px"; inner.innerHTML = phHTML(m); o.isPh = true; }
  else {
    const im = await loadImg(url(m.src)); const img = el("img", "real", null, inner); img.src = url(m.src);
    o.iw = im ? im.naturalWidth : vw; o.ih = im ? im.naturalHeight : vh; o.s = vw / o.iw; img.style.width = o.iw * o.s + "px"; img.style.display = "block";
    for (const h of m.highlights || []) { const rects = h.rects.map((r) => { const d = el("div", h.underline ? "ul" : "hl", null, inner);
        if (h.underline) d.style.cssText = `left:${r[0] * o.s}px;top:${(r[1] + r[3] - 4) * o.s}px;width:${r[2] * o.s}px`;
        else d.style.cssText = `left:${r[0] * o.s - 3}px;top:${r[1] * o.s + 1}px;width:${r[2] * o.s + 6}px;height:${r[3] * o.s - 2}px`; return d; });
      o.hls.push({ ...h, at: T(h.at), rects }); }
  }
  if (m.cap) el("div", "cap", cjk(m.cap), fr);
  if (m.tr) o.trEl = el("div", "tr", `<span class="bar"></span>${m.tr}`, fr);
  c.style.opacity = 0; return o;
}
// 屏幕面板：从主角店屋顶升起；内容是逐帧图片序列（录屏 / 实拍）或一张图
async function mkScreen(m) {
  const s = el("div", "screen", null, $("#cards")); const body = el("div", "body", null, s);
  el("div", "head", phHead(m), body);
  const [gw, gh] = m.glass || LAYOUT.screenGlass;
  const glass = el("div", "glass", null, body); glass.style.width = gw + "px"; glass.style.height = gh + "px";
  const o = { ...m, s, glass, frames: [], cvs: null, gw, gh };
  if (isPH(m)) { const ph = el("div", "ph", phHTML(m), glass); ph.style.cssText = `width:${gw}px;height:${gh}px`; }
  else {
    o.cvs = el("canvas", "real", null, glass); o.cvs.width = Math.round(gw * 1.43); o.cvs.height = Math.round(gh * 1.43); o.cvs.style.cssText = `width:${gw}px;height:${gh}px;display:block`;
    if (m.frames) { const n = m.frames.count; o.frames = await Promise.all(Array.from({ length: n }, (_, i) => loadImg(url(m.frames.pattern.replace(/%0(\d)d/, (_, k) => String(i + (m.frames.first ?? 1)).padStart(+k, "0")))))); o.fps = m.frames.fps || FPS; }
    else o.frames = [await loadImg(url(m.src))];
  }
  s.style.opacity = 0; return o;
}
function mkCounter(m) {
  const c = el("div", "counter", null, $("#cards")); const box = el("div", "box", null, c); if (m.label) el("div", "lab", m.label, box); const reels = []; const n = m.digits || String(m.target).length;
  for (let i = 0; i < n; i++) { if ((m.commas || []).includes(i)) el("div", "comma", ",", box); const r = el("div", "reel", null, box); const st = el("div", "strip", null, r); for (let k = 0; k <= 10; k++) el("div", null, String(k % 10), st); reels.push(st); }
  if (m.unit) el("div", "unit", m.unit, box); c.style.opacity = 0; return { ...m, c, reels, n };
}
// 里程表式：最低位连续转；高一位只在低一位从 9 转向 0 的那一段跟着转——读数不会超过目标
function reelPos(v, p) { if (p === 0) return v % 10; const d = Math.floor(v / Math.pow(10, p)) % 10; const low = reelPos(v, p - 1); return (d + (low > 9 ? low - 9 : 0)) % 10; }
function setCounter(ct, v, vPrev) {
  for (let i = 0; i < ct.n; i++) { const p = ct.n - 1 - i; const pos = reelPos(v, p), pp = reelPos(vPrev, p); let sp = Math.abs(pos - pp); if (sp > 5) sp = 10 - sp;
    ct.reels[i].style.transform = `translateY(${-pos * 118}px)`; ct.reels[i].style.filter = sp > 0.06 ? `blur(${Math.min(9, 1.5 + sp * 5)}px)` : "none"; }
}
const place = (e, x, y, sc = 1, op = 1) => { e.style.transform = `translate(${x}px,${y}px) translate(-50%,-50%) scale(${sc})`; e.style.opacity = op; };

// =====================================================================================
// 五、build：读 content.json，解析时间，建 DOM
// =====================================================================================
let TT = [], CAMS = [], FX = {}, MATS = [], DIMS = [], CITYOPT = {};
async function build() {
  C = await (await fetch(CONTENT_URL)).json();
  const meta = C.meta || {}; W = meta.width || 1920; H = meta.height || 1080; FPS = meta.fps || 30; F = 1 / FPS;
  document.documentElement.style.setProperty("--sans", FONTS.sans); document.documentElement.style.setProperty("--mono", FONTS.mono);
  const st = $("#stage"); st.style.width = W + "px"; st.style.height = H + "px"; cv = $("#city"); cv.width = W; cv.height = H; g = cv.getContext("2d");
  document.querySelectorAll(".layer").forEach((l) => { l.style.width = W + "px"; l.style.height = H + "px"; });
  const phrases = C.phrases || (C.cue ? (await (await fetch(url(C.cue))).json()).phrases : []);
  for (const p of phrases) P[p.id] = p;
  const last = phrases[phrases.length - 1];
  DUR = typeof meta.duration === "number" ? meta.duration : (last ? last.t1 : 0) + (meta.tail ?? 2.0);
  MARKS = C.marks || {};
  phrases.forEach((p, i) => mkSub(p, i + 1 < phrases.length ? Math.max(0, phrases[i + 1].t0 - p.t1 - 0.14) : 2));
  // 标题：每个只给 at；t1 自动到下一个标题前 6 帧
  TT = (C.titles || []).map((o) => ({ ...o, t0: T(o.at), t1: o.until != null ? T(o.until) : null, ringT: o.ring != null ? T(o.ring) : null, strikeT: o.strike != null ? T(o.strike) : null }));
  TT.forEach((o, i) => { const nx = i + 1 < TT.length ? TT[i + 1].t0 - FR.titleGap * F : DUR + 1; o.t1 = o.t1 == null ? nx : Math.min(o.t1, nx); });
  TT.forEach(mkTitle);
  mkHud();
  // 镜头
  const cm = C.camera || {}; CAMS = (cm.moves || []).map((m) => ({ ...m, at: T(m.at), dur: m.to != null ? Math.max(F, T(m.to) - T(m.at)) : (m.dur ?? 0.6) })).sort((a, b) => a.at - b.at);
  CAMS.start = { x: 0, y: 0, z: 44, sx: 0, oy: 0.6, ...(cm.start || {}) };
  // 城的事件
  CITYOPT = C.city || {}; const fx = CITYOPT;
  FX = {
    lights: T(fx.lights_at ?? 1.13), heroLit: fx.hero_lit != null ? T(fx.hero_lit) : null,
    deliver: fx.deliver ? T(fx.deliver.at) : null, nTargets: fx.deliver ? fx.deliver.count || 5 : 0,
    spread: fx.spread_at != null ? T(fx.spread_at) : null,
    parcels: fx.parcels ? { a: T(fx.parcels.from), b: T(fx.parcels.to), n: fx.parcels.count || 9, every: fx.parcels.every || 0.32 } : null,
    tower: fx.tower ? { a: T(fx.tower.at), end: fx.tower.beam_until != null ? T(fx.tower.beam_until) : DUR } : null,
    expand: fx.expand_at != null ? T(fx.expand_at) : null,
    rings: (fx.rings || []).map((r) => ({ ...r, at: T(r.at) })),
  };
  buildCity(fx.seed || 1, FX.nTargets);
  bokeh = Array.from({ length: CITY.bokeh }, (_, i) => ({ x: hash(i * 13 + 1) * W, y: hash(i * 17 + 2) * H, r: 8 + hash(i * 19 + 3) * 34, a: 0.05 + hash(i * 23 + 4) * 0.12, vx: (hash(i * 29 + 5) - 0.5) * 14, vy: -4 - hash(i * 31 + 6) * 10 }));
  // 素材槽
  for (const m0 of C.materials || []) {
    const m = { ...m0, at: T(m0.at), out: T(m0.out) };
    if (m.type === "screen") Object.assign(m, await mkScreen(m));
    else if (m.type === "counter") Object.assign(m, mkCounter(m), { runA: T(m.run[0]), runB: T(m.run[1]) });
    else Object.assign(m, await mkCard(m));
    if (m.push) m.pushT = { a: T(m.push.at), b: m.push.dur ? T(m.push.at) + m.push.dur : T(m.push.at) + 0.8 };
    if (m.tr_at != null) m.trT = T(m.tr_at);
    MATS.push(m);
  }
  DIMS = (C.dims || []).map((d) => ({ a: T(d.from), b: T(d.to), v: d.amount ?? 0.4 }));
  await document.fonts.ready;
  for (const f of [`900 128px ${FONTS.sans}`, `800 50px ${FONTS.sans}`, `25px ${FONTS.mono}`]) { try { await document.fonts.load(f); } catch (e) {} }
  await Promise.all([...document.images].map((im) => (im.complete ? 0 : new Promise((r) => { im.onload = r; im.onerror = r; }))));
  const times = {}; for (const k of Object.keys(MARKS)) times[k] = +T("$" + k).toFixed(3);
  window.sceneInfo = { duration: DUR, fps: FPS, width: W, height: H, marks: times, titles: TT.map((o) => ({ t0: +o.t0.toFixed(3), main: o.main })), materials: MATS.map((m) => ({ id: m.id, type: m.type, kind: m.kind, at: +m.at.toFixed(3), out: +m.out.toFixed(3) })) };
}

// =====================================================================================
// 六、镜头：正交等距，只平移和缩放。moves 依次执行：在 at 起 dur 秒内移到目标，之后按 drift 慢推
// =====================================================================================
const CAMKEYS = ["x", "y", "z", "sx", "oy"];
function camAt(t) {
  let s = { ...CAMS.start }, tEnd = 0, drift = 0;
  const drifted = (tt) => ({ ...s, z: s.z * (1 + drift * Math.max(0, tt - tEnd)) });
  for (const m of CAMS) {
    if (t < m.at) return drifted(t);
    const st = drifted(m.at); const tgt = {}; for (const k of CAMKEYS) tgt[k] = m[k] ?? st[k];
    if (t < m.at + m.dur) { const u = (EASE[m.ease || "io"] || eIO)(seg(t, m.at, m.at + m.dur)); const o = {}; for (const k of CAMKEYS) o[k] = lerp(st[k], tgt[k], u); return o; }
    s = tgt; tEnd = m.at + m.dur; drift = m.drift || 0;
  }
  return drifted(t);
}
function towerH(t) { const tw = FX.tower; if (!tw || t < tw.a) return HERO.h; const u = seg(t, tw.a + 0.15, tw.a + 0.15 + MOTION.towerDur); const n = MOTION.towerFloors; const f = Math.floor(u * n); return HERO.h + f * CITY.floorH + (u > 0 && u < 1 ? eOut((u * n) % 1, 3) * CITY.floorH : 0); }
function litOf(b, t) {
  let l = 0;
  if (t > FX.lights) l = Math.max(l, (b.lit0 < 0.4 ? 0.4 : 0) * seg(t, FX.lights + b.lit0 * MOTION.lightsStagger, FX.lights + 0.12 + b.lit0 * MOTION.lightsStagger));
  l *= 0.85 + 0.15 * Math.sin(t * 2.3 + b.lit0 * 40);            // 亮窗轻微闪：最安静时也不静止
  const ti = TARGETS.indexOf(b); if (ti >= 0 && FX.deliver != null) l = Math.max(l, seg(t, FX.deliver + 0.62 + ti * MOTION.cometStep, FX.deliver + 0.8 + ti * MOTION.cometStep));
  if (FX.spread != null && t > FX.spread - 0.3) { const t0 = FX.spread - 0.2 + b.dist * 0.16 + b.lit0 * 0.25; l = Math.max(l, 0.85 * seg(t, t0, t0 + 0.25)); }
  return l;
}
function drawParcels(t) {
  const pc = FX.parcels; if (!pc || t < pc.a || t > pc.b + 1.6) return;
  for (let k = 0; k < pc.n; k++) { const t0 = pc.a + k * pc.every; if (t0 > pc.b) break; const u = seg(t, t0, t0 + 1.6); if (u <= 0 || u >= 1) continue;
    const s = 0.32; const bx = 1.15 + eOut(u, 1.6) * 2.6, by = -0.5 + (k % 2) * 0.45; const a = Math.min(1, u * 5) * (1 - seg(u, 0.8, 1));
    g.globalAlpha = a; drawBox({ x: bx, y: by, w: s, d: s, h: s * 0.8, r: 0, lit0: 0 }, 0, { gold: 0.75, detail: true, edge: "rgba(255,230,180,.8)" }); g.globalAlpha = 1; }
}
const A = {};
function matDim(t) { // 素材在场时城退后：每个素材槽 dim（默认 0.4），最多 CITY.dimMax
  let dim = 0;
  for (const m of MATS) { const v = Math.min(CITY.dimMax, m.dim ?? 0.4); if (v <= 0) continue; dim = Math.max(dim, v * seg(t, m.at - 0.1, m.at + 0.3) * (1 - seg(t, m.out, m.out + 0.3))); }
  for (const d of DIMS) dim = Math.max(dim, Math.min(CITY.dimMax, d.v) * seg(t, d.a - 0.2, d.a + 0.2) * (1 - seg(t, d.b, d.b + 0.3)));
  return dim;
}
function drawCity(t) {
  const bg = g.createRadialGradient(W / 2, H * 0.5, 40, W / 2, H * 0.5, 1150 * W / 1920); bg.addColorStop(0, PALETTE.bgCenter); bg.addColorStop(0.55, PALETTE.bgMid); bg.addColorStop(1, PALETTE.bgEdge);
  g.fillStyle = bg; g.fillRect(0, 0, W, H);
  Object.assign(cam, camAt(t));
  const tw = towerH(t); const EX = FX.expand;
  const plotIn = (p) => EX == null ? 0 : eOut(seg(t, EX + 0.5 + (p.i % 4) * 0.12 + (p.i >= 4 ? 0.35 : 0), EX + 1.3 + (p.i % 4) * 0.12 + (p.i >= 4 ? 0.35 : 0)), 3);
  const items = []; for (const p of PLOTS) { const u = plotIn(p); if (u <= 0) continue; const k = 1 + (1 - u) * 0.8; items.push({ plot: p, ox: p.ox * k, oy: p.oy * k, a: u }); }
  for (const it of items) drawGround(it.ox, it.oy, CITY.plotRadius, it.a, 0.35);
  drawGround(0, 0, CITY.radius, 1, EX == null ? 0 : seg(t, EX, EX + 1.5) * 0.35);
  const glows = [];
  for (const it of items) { g.globalAlpha = it.a; for (const b of it.plot.bs) { const r = drawBox(b, 0.8 * b.lit0 + 0.2, { ox: it.ox, oy: it.oy }); if (r && b.lit0 > 0.5) glows.push([r[0], r[1], 2.2, 0.28 * it.a]); } }
  g.globalAlpha = 1;
  const list = BLOCK.slice(); const ins = list.findIndex((b) => b.x + b.y > HERO.x + HERO.y + 2); list.splice(ins < 0 ? list.length : ins, 0, { hero: true });
  const HL = FX.heroLit;
  for (const b of list) {
    if (b.hero) {
      const isTower = FX.tower && t >= FX.tower.a, hl = HL == null ? 0.3 : seg(t, HL - 0.1, HL + 0.2);
      const r = drawBox(HERO, 0.4 + 0.6 * hl, { h: tw, gold: isTower ? seg(t, FX.tower.a, FX.tower.a + 0.6) : 0, detail: true, edge: `rgba(236,206,150,${0.45 + 0.5 * hl})` });
      if (!isTower && cam.z >= CITY.detailZoom) {
        const fl = 0.9 + 0.1 * Math.sin(t * 7);
        poly(faceRect(HERO, "L", 0.15, 1.3, 0.1, 0.95), mix(DARKWIN, [240, 196, 126], hl * fl)); poly(faceRect(HERO, "L", 1.45, 1.85, 0, 0.9), mix([22, 21, 24], [150, 110, 60], hl));
        poly(faceRect(HERO, "L", 0.08, 1.92, 1.08, 1.34), "#0b0b0c", `rgba(236,206,150,${0.45 + 0.5 * hl})`, 1.4);
        for (let k = 0; k < 3; k++) poly(faceRect(HERO, "L", 0.5 + k * 0.34, 0.72 + k * 0.34, 1.15, 1.27), mix([70, 60, 40], [240, 200, 130], hl));
        poly(faceRect(HERO, "R", 0.4, 1.6, 0.5, 1.05), mix(DARKGOLD, GOLD, hl));
      }
      if (r) { glows.push([r[0], r[1], isTower ? 5 : 3.2, hl * 0.8]); A.heroTop = r; }
      continue;
    }
    const l = litOf(b, t); const r = drawBox(b, l); if (r && l > 0.3) glows.push([r[0], r[1], 2.0, l * 0.4]);
  }
  drawParcels(t);
  const ringOf = (t0, dur, r0, r1, a0, cx = 0, cy = 0) => { const u = seg(t, t0, t0 + dur); if (u > 0 && u < 1) groundRing(cx, cy, lerp(r0, r1, eOut(u, 2)), a0 * (1 - u), 2); };
  if (HL != null) ringOf(HL, 0.6, 1.4, 3.4, 0.8);
  if (FX.deliver != null) for (let k = 0; k < TARGETS.length; k++) { const b = TARGETS[k]; ringOf(FX.deliver + 0.62 + k * MOTION.cometStep, 0.6, 0.4, 1.3, 0.85, b.x + 0.4, b.y + 0.4); }
  if (FX.tower) ringOf(FX.tower.a + 0.15 + MOTION.towerDur, 0.6, 1.5, 4, 0.7);
  for (const r of FX.rings) ringOf(r.at, r.dur ?? 0.8, r.r0 ?? 2, r.r1 ?? 6, r.alpha ?? 0.55);
  if (EX != null) for (let k = 0; k < 3; k++) ringOf(EX + 0.1 + k * 0.45, 1.6, 2, 26, 0.6);
  if (FX.tower && t >= FX.tower.a && A.heroTop) { const [hx, hy] = A.heroTop; const a = seg(t, FX.tower.a + 0.3, FX.tower.a + 1.0) * 0.32 * (1 - seg(t, FX.tower.end - 0.3, FX.tower.end + 0.3)); const L = 220 * Math.min(1, cam.z / 60);
    const gr = g.createLinearGradient(0, hy, 0, hy - L); gr.addColorStop(0, `rgba(255,220,150,${a})`); gr.addColorStop(1, "rgba(255,220,150,0)"); g.globalCompositeOperation = "lighter"; g.fillStyle = gr; g.fillRect(hx - 0.9 * cam.z, hy - L, 1.8 * cam.z, L); g.globalCompositeOperation = "source-over"; }
  g.globalCompositeOperation = "lighter";
  for (const [x, y, s, a] of glows) glowAt(x, y, s * cam.z, a);
  // 彗星：主角店屋顶 → 各个目标家，头大尾长，落点光爆
  const DL = FX.deliver;
  if (A.heroTop && DL != null && t > DL - 0.1 && t < DL + 1.8) for (let k = 0; k < TARGETS.length; k++) {
    const b = TARGETS[k]; const t0 = DL - 0.05 + k * MOTION.cometStep, t1 = t0 + MOTION.cometDur; if (t < t0 || t > t1 + 0.35) continue;
    const p0 = A.heroTop, p1 = scr(b.x + 0.4, b.y + 0.4, b.h); const mx = (p0[0] + p1[0]) / 2, my = Math.min(p0[1], p1[1]) - 3.2 * cam.z;
    const at = (u) => [lerp(lerp(p0[0], mx, u), lerp(mx, p1[0], u), u), lerp(lerp(p0[1], my, u), lerp(my, p1[1], u), u)];
    const u = eIO(seg(t, t0, t1)); const fade = 1 - seg(t, t1, t1 + 0.35);
    for (let j = 0; j < MOTION.cometTrail; j++) { const uu = u - j * 0.018; if (uu < 0) break; const [px, py] = at(uu); glowAt(px, py, (90 - j * 3), (1 - j / MOTION.cometTrail) * 0.75 * fade); }
    if (t > t1 - 0.05) glowAt(p1[0], p1[1], 260, 0.95 * fade);
  }
  for (const p of bokeh) { const x = (p.x + p.vx * t + W) % W, y = ((p.y + p.vy * t) % H + H) % H; glowAt(x, y, p.r * 2, p.a); }
  g.globalCompositeOperation = "source-over";
  const dim = matDim(t); if (dim > 0) { g.fillStyle = `rgba(${PALETTE.dimInk},${dim})`; g.fillRect(0, 0, W, H); }
  // 暗角 + 标题区背后压暗（金字不压在亮窗上）+ 字幕区下沿压暗
  const [v0, v1, va] = LAYOUT.vignette; const vg = g.createRadialGradient(W / 2, H * 0.55, v0, W / 2, H * 0.55, v1 * W / 1920); vg.addColorStop(0, "rgba(0,0,0,0)"); vg.addColorStop(1, `rgba(0,0,0,${va})`); g.fillStyle = vg; g.fillRect(0, 0, W, H);
  const TS = PALETTE.titleShade; const tg = g.createLinearGradient(0, 0, 0, LAYOUT.titleShadeH); tg.addColorStop(0, `rgba(${TS},0.82)`); tg.addColorStop(0.75, `rgba(${TS},0.45)`); tg.addColorStop(1, `rgba(${TS},0)`); g.fillStyle = tg; g.fillRect(0, 0, W, LAYOUT.titleShadeH);
  const bgr = g.createLinearGradient(0, H - LAYOUT.subShadeH, 0, H); bgr.addColorStop(0, `rgba(${TS},0)`); bgr.addColorStop(1, `rgba(${TS},0.7)`); g.fillStyle = bgr; g.fillRect(0, H - LAYOUT.subShadeH, W, LAYOUT.subShadeH);
}

// =====================================================================================
// 七、标题 / 字幕 / HUD
// =====================================================================================
function renderTitles(t) {
  for (const o of titles) {
    const d = o.d; const inU = seg(t, o.t0, o.t0 + (o.open ? FR.titleOpen : FR.titleIn) * F); const outU = seg(t, o.t1, o.t1 + FR.titleOut * F);
    if (t < o.t0 || t > o.t1 + (FR.titleOut + 1) * F) { d.style.opacity = 0; o.ring.style.opacity = 0; continue; }
    let y = LAYOUT.titleY, sc = 1, blur = 0, op = 1;
    if (o.open) { // 开场 10 帧：20 px 模糊 + 1.3 倍 → 清晰（近似匀速），约 1 s 后上移到标题位
      const u = Math.pow(inU, 0.85); sc = lerp(1.3, 1, u); blur = 20 * (1 - u); const up = eIO(seg(t, o.t0 + 0.97, o.t0 + 1.13)); y = lerp(LAYOUT.titleOpenY, LAYOUT.titleY, up); o.kEl.style.opacity = seg(t, o.t0 + 1.0, o.t0 + 1.2);
    } else { sc = lerp(1.06, 1, eOut(inU, 3)); blur = lerp(8, 0, eOut(seg(t, o.t0, o.t0 + 3 * F), 2)); op = t < o.t0 + F ? 0.38 : 1; o.kEl.style.opacity = 1; } // 第 1 帧灰 + 模糊，第 2 帧白
    op *= 1 - outU; blur += outU * 6;
    d.style.top = y - 75 + "px"; d.style.transform = `scale(${sc})`; d.style.transformOrigin = "50% 70%"; d.style.filter = blur > 0.05 ? `blur(${blur}px)` : "none"; d.style.opacity = op;
    if (o.strikeT != null) for (const s of d.querySelectorAll(".strike")) s.style.width = 108 * eOut(seg(t, o.strikeT, o.strikeT + FR.strike * F), 2) + "%";
    const rt = o.open && o.ringT == null ? o.t0 + FR.titleOpen * F + 0.03 : o.ringT;
    if (rt != null) { const u = seg(t, rt, rt + FR.ring * F); const rg = document.createRange(); rg.selectNodeContents(o.mEl); const mw = rg.getBoundingClientRect(); if (u > 0 && u < 1 && mw.width > 0) {
        const w = mw.width * lerp(0.95, 1.45, eOut(u, 2)), h = mw.height * lerp(0.9, 1.5, eOut(u, 2)); const cx = mw.left + mw.width / 2, cy = mw.top + mw.height / 2;
        Object.assign(o.ring.style, { left: cx - w / 2 + "px", top: cy - h / 2 + "px", width: w + "px", height: h + "px", opacity: 0.9 * (1 - u) * op }); } else o.ring.style.opacity = 0; }
  }
}
function renderSubs(t) { for (const s of subs) { const a = (t < s.t0 + F ? 0.45 * seg(t, s.t0 - 0.001, s.t0) : 1) * (1 - seg(t, s.t1, s.t1 + FR.subOut * F)); s.d.style.opacity = a; } }
function renderHud(t) {
  const fr = Math.floor(t * FPS + 1e-6); const ss = Math.floor(fr / FPS); tc.textContent = `00:${String(Math.floor(ss / 60)).padStart(2, "0")}:${String(ss % 60).padStart(2, "0")}:${String(fr % FPS).padStart(2, "0")}`;
  for (const c of chapEls) c.e.style.opacity = seg(t, c.t0, c.t0 + FR.chapter * F) * (1 - seg(t, c.t1, c.t1 + FR.chapter * F));
  let talk = 0; for (const id in P) for (const w of P[id].words || []) if (t >= w.t0 - 0.02 && t <= w.t1 + 0.05) talk = 1;
  [...meter.children].forEach((b, i) => { const v = 0.18 + talk * (0.35 + 0.6 * hash(i * 97 + fr * 13)) * (1 - Math.abs(i - 22) / 30); b.style.height = Math.round(4 + v * 22) + "px"; });
  const fo = (C.meta && C.meta.fade_out) ?? 0.35; $("#fade").style.opacity = fo > 0 ? seg(t, DUR - fo, DUR) : 0;
}

// =====================================================================================
// 八、素材槽：屏幕 / 资料卡 / 计数器
// =====================================================================================
function cardState(t, t0, t1, from) { const i = eOut(seg(t, t0, t0 + FR.cardIn * F), 3), o = seg(t, t1, t1 + FR.cardOut * F);
  return { op: i * (1 - o), dx: from[0] * (1 - i), dy: from[1] * (1 - i) + o * 30, blur: (1 - i) * 10 + o * 6, sc: lerp(0.94, 1, i) }; }
const FROM = { left: [-60, 0], right: [80, 0], below: [0, 40] };
function originOf(m) { // 物件从哪里长出来：hero = 主角店屋顶；window = 画面中心（推进橱窗后）；target:N / target:last = 第 N 个被点亮的家
  if (m.from === "hero" && A.heroTop) return [A.heroTop[0], A.heroTop[1] + (m.type === "counter" ? 120 : 0)];
  if (m.from === "window") return [W / 2, H * 0.555];
  if (m.from && m.from.startsWith("target") && TARGETS.length) { const k = m.from.endsWith("last") ? TARGETS.length - 1 : clamp(parseInt(m.from.split(":")[1] || "0", 10), 0, TARGETS.length - 1); const b = TARGETS[k]; return scr(b.x + 0.4, b.y + 0.4, b.h); }
  return null;
}
function sweepHL(card, t) { for (const h of card.hls) { if (h.underline) continue; const dur = (h.frames || FR.hlSweep) * F; h.rects.forEach((r, k) => { const u = eIO(seg(t, h.at + k * dur, h.at + (k + 1) * dur)); r.style.transform = `scaleX(${u})`; r.style.opacity = u > 0 ? 1 : 0; }); } }
function underline(card, t) { for (const h of card.hls) if (h.underline) h.rects.forEach((r, k) => { const u = eOut(seg(t, h.at + k * FR.underline * F, h.at + (k + 1) * FR.underline * F), 2); r.style.transform = `scaleX(${u})`; r.style.opacity = u > 0 ? 1 : 0; }); }
function trIn(card, t) { if (!card.trEl) return; const t0 = card.trT ?? (card.pushT ? card.pushT.a + 0.2 : card.at + 0.4); const u = eOut(seg(t, t0, t0 + FR.trIn * F), 3); card.trEl.style.clipPath = `inset(0 ${100 - u * 100}% 0 0)`; }
// 推近到荧光笔那一句：句首放在视窗左缘 pushLead px 处；jump = 先淡出整页、再淡入推近后的那一句（0.5 s 溶解，不平移经过半行）
function pushIn(card, t) {
  if (card.isPh || !card.push || !card.pushT) return; const h = card.hls.filter((x) => !x.underline)[card.push.target || 0] || card.hls[0]; if (!h) return; const r = h.rects[0];
  const rx = parseFloat(r.style.left), ry = parseFloat(r.style.top) + parseFloat(r.style.height || 6) / 2;
  const { a, b } = card.pushT; let u = eSine(seg(t, a, b));
  if (card.push.jump) { const w = seg(t, a, a + 0.5); card.inner.style.opacity = w < 0.5 ? 1 - 2 * w : 2 * w - 1; u = w < 0.5 ? 0 : 1; }
  const z = lerp(1, card.push.zoom || MOTION.pushZoom, u);
  const tx = lerp(0, MOTION.pushLead - rx * z, u), ty = lerp(0, card.vh * 0.42 - ry * z, u);
  card.inner.style.transform = `translate(${Math.min(0, Math.max(card.vw * 0.45 - card.iw * card.s * z, tx))}px,${Math.min(0, Math.max(card.vh - card.ih * card.s * z, ty))}px) scale(${z})`;
}
function renderMaterial(m, t) {
  const [px, py] = m.pos || [W / 2, H * 0.6]; const sc = m.scale ?? 1; const o = originOf(m);
  if (m.type === "screen") { // 从屋顶升起 13 帧先快后慢、内容晚 10 帧亮；exit:"retract" = 缩回店里
    if (t < m.at || t > m.out + 0.3 || !o) { m.s.style.opacity = 0; return; }
    const u = eOut(seg(t, m.at, m.at + FR.screenRise * F), 3);
    let x = lerp(o[0], px, u), y = lerp(o[1], py, u), s = lerp(0.12, sc, u);
    let op = clamp(u * 3);
    if ((m.exit || "retract") === "retract") { const back = eIn(seg(t, m.out - 0.3, m.out), 2); x = lerp(x, o[0], back); y = lerp(y, o[1], back); s = lerp(s, 0.1, back); op *= 1 - seg(back, 0.7, 1); }
    else op *= 1 - seg(t, m.out, m.out + FR.cardOut * F);
    place(m.s, x, y, s, op);
    m.glass.style.opacity = seg(t, m.at + FR.screenContent * F, m.at + (FR.screenContent + 4) * F);
    if (m.cvs && m.frames.length) { const fps = m.fps || FPS; const k = clamp(Math.floor((t - (m.at + FR.screenContent * F)) * fps + 1e-6), 0, m.frames.length - 1); const im = m.frames[k];
      if (im) { const [sx, sy, sw, sh] = m.crop || [0, 0, im.naturalWidth, im.naturalHeight]; const cx = m.cvs.getContext("2d"); cx.fillStyle = "#000"; cx.fillRect(0, 0, m.cvs.width, m.cvs.height); cx.drawImage(im, sx, sy, sw, sh, 0, 0, m.cvs.width, m.cvs.height); } }
    return;
  }
  if (m.type === "counter") { // 金框转轮：从店下面长出来（或从下方浮上），读数按里程表进位，easeOut 落在数字读音末尾
    if (t < m.at - 0.25 || t > m.out + FR.counterOut * F) { m.c.style.opacity = 0; return; }
    const u = eOut(seg(t, m.at - 0.25, m.at + 0.05), 3); const out = seg(t, m.out, m.out + FR.counterOut * F);
    let x, y, s;
    if (o) { const via = m.via || [W / 2, H * 0.555]; const side = m.via === null ? 1 : eIO(seg(t, m.at + 0.1, m.at + 0.5)); x = lerp(lerp(o[0], via[0], u), px, side); y = lerp(lerp(o[1], via[1], u), py, side); s = lerp(0.3, sc, u); }
    else { x = px; y = lerp(py + 120, py, u); s = lerp(0.8, 1, u) * sc; }
    place(m.c, x, y, s, clamp(u * 2) * (1 - out)); m.c.style.filter = out > 0 ? `blur(${out * 6}px)` : "none";
    const vAt = (tt) => { const pr = seg(tt, m.runA, m.runB); return pr >= 1 ? m.target : m.target * eOut(pr, MOTION.counterPow); };
    setCounter(m, vAt(t), vAt(t - F)); return;
  }
  // card
  const drift = (t0) => 1 + MOTION.cardDrift * Math.max(0, t - t0);
  if (o && m.from !== "side") { // 从物件里出来（店铺 / 橱窗 / 被点亮的家）
    if (t < m.at || t > m.out + 0.4) { m.c.style.opacity = 0; }
    else {
      const dur = m.from === "window" ? 0.36 : FR.screenRise * F; const u = eOut(seg(t, m.at + (m.from === "window" ? 0.04 : 0), m.at + dur), 3);
      let k = u, op;
      if ((m.exit || (m.from === "window" ? "retract" : "fade")) === "retract") { const b = eIn(seg(t, m.out - 0.05, m.out + 0.25), 2); k = u * (1 - b); op = clamp(k * 1.6); m.c.style.filter = "none"; }
      else { const out = seg(t, m.out, m.out + FR.cardOut * F); op = clamp(u * 3) * (1 - out); m.c.style.filter = out > 0 ? `blur(${out * 6}px)` : "none"; }
      place(m.c, lerp(o[0], px, k), lerp(o[1], py, k), lerp(m.from === "window" ? 0.06 : 0.1, sc, k) * drift(m.at + 0.4), op);
    }
  } else {
    const st = cardState(t, m.at, m.out, FROM[m.side || m.enter || "below"] || FROM.below);
    if (st.op <= 0) m.c.style.opacity = 0;
    else { place(m.c, px + st.dx, py + st.dy, sc * st.sc * drift(m.at + 0.3), st.op); m.c.style.filter = st.blur > 0.1 ? `blur(${st.blur}px)` : "none"; }
  }
  if (!m.isPh) { sweepHL(m, t); underline(m, t); pushIn(m, t); }
  trIn(m, t);
}

window.renderAt = (t) => { t = clamp(t, 0, DUR); drawCity(t); for (const m of MATS) renderMaterial(m, t); renderTitles(t); renderSubs(t); renderHud(t); };
window.seek = window.renderAt;
// 素材占比实测（render.mjs material）：可见真实素材（.real）与占位（.ph）的面积 / 画面
window.material = () => {
  const eff = (e) => { let o = 1; for (let n = e; n && n !== document.body; n = n.parentElement) o *= parseFloat(getComputedStyle(n).opacity); return o; };
  const area = (sel) => { let a = 0; for (const e of document.querySelectorAll(sel)) { if (eff(e) < 0.5) continue; const r = e.getBoundingClientRect(); const v = e.closest(".view, .glass"); const R = v ? v.getBoundingClientRect() : r;
      const x0 = Math.max(0, r.left, R.left), y0 = Math.max(0, r.top, R.top), x1 = Math.min(W, r.right, R.right), y1 = Math.min(H, r.bottom, R.bottom); if (x1 > x0 && y1 > y0) a += (x1 - x0) * (y1 - y0); } return a / (W * H); };
  return { real: area(".real"), ph: area(".ph") };
};
build().then(() => { window.renderAt(0); window.ready = true; }).catch((e) => { console.log("build 失败 " + (e && e.stack || e)); window.buildError = String(e && e.message || e); });
