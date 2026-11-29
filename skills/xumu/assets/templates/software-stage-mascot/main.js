// 软件台面小剧场 · 模板引擎（来自样片《一行命令数出切点：FFmpeg 场景检测》v2.1，2026-11-29）
// Three.js 逐帧确定性渲染：window.renderAt(t)（别名 window.seek）只由 t 决定画面。题材内容全在 content.json。
// 页面参数：?content=example/content.json（相对模板目录）&pkg=1（随包版：pack:"placeholder" 的素材换"示意"占位）
import * as THREE from "three";
import { RoundedBoxGeometry } from "three/addons/geometries/RoundedBoxGeometry.js";

// =====================================================================================
// 一、风格常量（对应 library/styles/software-stage-mascot/style.json，换内容时不要动）
// =====================================================================================
// spec.palette / spec.brief.material
const COLORS = {
  voidCenter: [25, 31, 75], voidEdge: [5, 6, 20],                 // 虚空 #191F4B → #05061A
  voidAfter: [30, 38, 86], voidEdgeAfter: [8, 10, 30],            // 变色事件之后略亮的深蓝
  flash: [72, 140, 146],                                          // 变色事件青绿 #488C92
  deck: "#0E1124", panel: "#151A33", line: "#2C3463", text: "#C9CEE8", dim: "#7C84AE", bar: "#0A0C1C",
  v1: "#3E598A", a1: "#1E6B58", wave: "#7FE0BE",
  amber: "#FFB23F", red: "#E5484D", yellow: "#FAD508", green: "#6CC99A",
};
// spec.fonts：关键词大字 Noto Sans SC 900；字幕 700；英文副行 Segoe UI / Inter；命令、时间码等宽
const FONTS = {
  sans: '"Noto Sans SC", "Source Han Sans SC", "Microsoft YaHei", sans-serif',
  latin: '"Segoe UI", "Inter", "Noto Sans", sans-serif',
  mono: '"JetBrains Mono", Consolas, "Courier New", monospace',
};
const FPS_DEFAULT = 30;
// spec.brief.motion / signature_moves：帧数
const FR = {
  cardUp: 6, cardDown: 8,          // 卡绕底边立起 6 帧 ease-out（前 2 帧约七成）、落下 8 帧 ease-in，0 过冲
  flip: 10,                         // 翻页 180° 10 帧，中段最快
  pinDrop: 4,                       // 图钉 4 帧从上方加速砸下
  hop: 12,                          // 角色一跳约 12 帧（content 里 dur 0.4 s）
  land: 1,                          // 落地压扁 1 帧不回弹
  kwIn: 2,                          // 预览窗关键词 2 帧硬出
  counter: 20,                      // 预览窗计数 easeOutCubic
  flashHold: 7, flashBack: 18,      // 虚空变色：1 帧跳色、停 7 帧、18 帧回落
  teardown: 37,                     // 拆台：时间线 37 帧先慢后快滑落
  endFade: 14,                      // 落版文字 14 帧淡出，不黑场
  question: 6,                      // 问号每个错 6 帧
  blinkEvery: 2.6, blinkFrames: 3,  // 眨眼
  magnifier: 6,                     // 局部放大框 6 帧 ease-out 弹出（0 过冲）
};
// spec.brief.scene：台面布局（1 单位 = 100 UI 像素），上半素材箱 / 预览窗 / 属性，下半时间线
const DESK = {
  UI: 2, upW: 1600, upH: 500, loH: 400, slabW: 16, upZ: -2.0, loZ: 2.5,
  trackX: 120, trackSpan: 1497.6,   // 标尺 0 → ruler_s 秒占 1497.6 UI px（样片 32 s × 46.8）
  heads: [60, 150, 250],            // V1 / SC / A1 三条轨的 UI y
  mon: { w: 7.6, uy: 84 },          // 预览窗 16:9 平面
  emissive: 0.82, camFov: 34,
  whipBlurMax: 9,                   // 甩镜按角速度加 0–9 px 模糊
  drift: [0.05, 0.03],              // 镜头从不完全停：极慢正弦漂移
  lean: -0.1,                       // 立起的卡向后仰 0.1 rad
};

// =====================================================================================
// 二、工具与时间锚点
// =====================================================================================
const Q = new URLSearchParams(location.search);
const PKG = Q.get("pkg") === "1";
const CONTENT_URL = Q.get("content") || "example/content.json";
const BASE = new URL(CONTENT_URL, location.href);
const url = (p) => new URL(p, BASE).href;
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, k) => a + (b - a) * k;
const prog = (t, a, b) => clamp((t - a) / (b - a));
const eOut = (k, p = 3) => 1 - Math.pow(1 - k, p);
const eIn = (k, p = 3) => Math.pow(k, p);
const eIO = (k) => (k < 0.5 ? 4 * k * k * k : 1 - Math.pow(-2 * k + 2, 3) / 2);
const eIO5 = (k) => (k < 0.5 ? 16 * k ** 5 : 1 - Math.pow(-2 * k + 2, 5) / 2);
const hash = (n) => { let x = Math.imul(n ^ 0x9e3779b9, 0x85ebca6b); x ^= x >>> 13; x = Math.imul(x, 0xc2b2ae35); x ^= x >>> 16; return (x >>> 0) / 4294967296; };
const loadImg = (src) => new Promise((r) => { const i = new Image(); i.onload = () => r(i); i.onerror = () => { console.log("图片加载失败 " + src); r(null); }; i.src = src; });
const fmtPattern = (pat, i) => pat.replace(/%0(\d)d/, (_, k) => String(i).padStart(+k, "0"));
const fill = (s, o) => String(s).replace(/\{(\w+)\}/g, (_, k) => (o[k] ?? ""));

const C = await (await fetch(CONTENT_URL)).json();
const META = C.meta || {}; const W = META.width || 1920, H = META.height || 1080, FPS = META.fps || FPS_DEFAULT;
const P = {}; const PH = C.phrases || []; for (const p of PH) P[p.id] = p;
const lastP = PH[PH.length - 1];
const DUR = typeof META.duration === "number" ? META.duration : (lastP ? lastP.t1 : 0) + (META.tail ?? 3.0);
const MARKS = C.marks || {};
// 时间锚点：数字 | "p3"（句首）| "p3.end" | "p3@词" | "p3@词.end" | "p3@词#2" | "$mark" | "END"，可加 +0.2 / -0.1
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
  if (!hits.length) ws.forEach((w, i) => { if (!w.text || !wt.startsWith(w.text)) return; let s2 = "", j = i; while (j < ws.length && s2.length < wt.length) s2 += ws[j++].text; if (s2.startsWith(wt)) hits.push([i, j - 1]); });
  const hit = hits[nth] || hits[0]; if (!hit) throw new Error(`句子 ${pid} 里没有词「${wt}」`);
  return (edge === "end" ? ws[hit[1]].t1 : ws[hit[0]].t0) + off;
}
const TT = (x) => (Array.isArray(x) ? x.map((v) => T(v)) : T(x));
// 播放映射：把成片时间 t 换成素材时间。段落按 from 排序：{from, ct, rate} 播放 | {from, hold} 停住 | {from, ct, step, per} 一帧一帧挪 | {from, pins:true} 跳到各切点
function mkPlay(list, durMax) {
  const segs = (list || [{ from: 0, ct: 0, rate: 1 }]).map((s) => ({ ...s, from: T(s.from) })).sort((a, b) => a.from - b.from);
  return (t, pinState) => {
    let s = segs[0]; for (const q of segs) if (t >= q.from) s = q;
    let ct;
    if (s.hold != null) ct = s.hold;
    else if (s.pins) ct = pinState && pinState.k >= 0 ? pinState.cut + 0.2 : (s.ct ?? 0);
    else if (s.step) ct = s.ct + Math.floor((t - s.from) / s.step + 1) * (s.per ?? 1 / 30);
    else ct = (s.ct ?? 0) + (s.rate ?? 1) * (t - s.from);
    return clamp(ct, 0, durMax - 0.05);
  };
}

await document.fonts.ready;
for (const f of [`700 40px ${FONTS.sans}`, `900 40px ${FONTS.sans}`, `400 30px ${FONTS.mono}`, `700 30px ${FONTS.mono}`, `400 30px ${FONTS.latin}`]) { try { await document.fonts.load(f); } catch (e) {} }
document.documentElement.style.setProperty("--sans", FONTS.sans); document.documentElement.style.setProperty("--latin", FONTS.latin);
const SANS = FONTS.sans, MONO = FONTS.mono;

// =====================================================================================
// 三、渲染器、场景、灯光
// =====================================================================================
const canvas = document.getElementById("gl"); canvas.width = W; canvas.height = H;
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, preserveDrawingBuffer: true });
renderer.setPixelRatio(1); renderer.setSize(W, H, false); renderer.setClearColor(0x000000, 0);
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFSoftShadowMap; renderer.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene();
const cam = new THREE.PerspectiveCamera(DESK.camFov, W / H, 0.1, 200);
scene.add(new THREE.HemisphereLight(0xbfc8ff, 0x20243a, 1.1));
const sun = new THREE.DirectionalLight(0xffffff, 2.2); sun.position.set(-5, 14, 8); sun.castShadow = true;
sun.shadow.mapSize.set(2048, 2048); Object.assign(sun.shadow.camera, { left: -11, right: 11, top: 9, bottom: -9 }); sun.shadow.radius = 4; sun.shadow.bias = -0.0005; scene.add(sun);

// =====================================================================================
// 四、台面
// =====================================================================================
const UI = DESK.UI; const TL = C.timeline || {};
const FOOT = C.footage || null; const CLIP_DUR = FOOT ? FOOT.count / (FOOT.fps || FPS) : (TL.clip_dur || 20);
const RULER = TL.ruler_s || Math.ceil(CLIP_DUR); const PXS = DESK.trackSpan / RULER;
const tx = (ct) => (DESK.trackX + ct * PXS) / 100 - DESK.slabW / 2;   // 素材时间 → 台面 x
const zOf = (uy) => -4.5 + uy / 100;                                   // UI 像素 y → 台面 z
const CUTS = TL.cuts || [];
function mkCanvas(w, h) { const c = document.createElement("canvas"); c.width = w; c.height = h; return [c, c.getContext("2d", { willReadFrequently: true })]; } // CPU 光栅：画布贴图逐像素可复现
function rr(g, x, y, w, h, r) { g.beginPath(); g.roundRect(x, y, w, h, r); }
const footPH = !FOOT || (PKG && FOOT.pack === "placeholder");
const footCache = [];
const ff = (i) => { if (!FOOT) return Promise.resolve(null); i = clamp(Math.round(i), 1, FOOT.count); if (!footCache[i]) footCache[i] = loadImg(url(fmtPattern(FOOT.pattern, i + (FOOT.first ?? 1) - 1))); return footCache[i]; };
const ffAt = (ct) => ff(Math.floor(ct * (FOOT ? FOOT.fps || FPS : FPS)) + 1);
function placeholder(g, x, y, w, h, line1, line2, big = 64) {
  g.fillStyle = "#2B2F45"; g.fillRect(x, y, w, h); g.save(); g.beginPath(); g.rect(x, y, w, h); g.clip();
  g.strokeStyle = "#3A3F5C"; g.lineWidth = 14; for (let k = -h; k < w; k += 46) { g.beginPath(); g.moveTo(x + k, y + h); g.lineTo(x + k + h, y); g.stroke(); }
  g.restore(); g.textAlign = "center"; g.font = `900 ${big}px ${SANS}`; g.fillStyle = "#fff"; g.fillText(line1, x + w / 2, y + h / 2 - 6);
  if (line2) { g.font = `400 ${Math.round(big * 0.53)}px ${SANS}`; g.fillStyle = "#C9CEE8"; g.fillText(line2, x + w / 2, y + h / 2 + big * 0.8); } g.textAlign = "left";
}
const DK = C.desk || {};
const [upC, upG] = mkCanvas(DESK.upW * UI, DESK.upH * UI);
{
  const g = upG; g.scale(UI, UI);
  g.fillStyle = COLORS.deck; g.fillRect(0, 0, 1600, 500);
  g.fillStyle = COLORS.bar; g.fillRect(0, 0, 1600, 36);
  g.font = `700 17px ${SANS}`; g.fillStyle = COLORS.text; g.fillText(DK.title || "SCENE DESK · 示意舞台", 18, 24);
  g.font = `400 15px ${SANS}`; g.fillStyle = COLORS.dim; g.fillText(DK.menu || "文件   编辑   序列   窗口", 250, 24);
  // 素材箱：缩略图取自预览窗素材
  g.fillStyle = COLORS.panel; rr(g, 16, 48, 368, 440, 8); g.fill(); g.strokeStyle = COLORS.line; g.lineWidth = 2; g.stroke();
  g.font = `700 16px ${SANS}`; g.fillStyle = COLORS.text; g.fillText((DK.bin && DK.bin.title) || "素材", 30, 74);
  const bt = (DK.bin && DK.bin.thumbs) || [];
  for (let i = 0; i < Math.min(6, bt.length); i++) {
    const x = 30 + (i % 2) * 176, y = 92 + Math.floor(i / 2) * 128;
    if (footPH) placeholder(g, x, y, 164, 92, "示意", null, 26); else { const im = await ffAt(bt[i]); if (im) g.drawImage(im, x, y, 164, 92); }
    g.strokeStyle = COLORS.line; g.strokeRect(x, y, 164, 92);
    g.font = `400 13px ${MONO}`; g.fillStyle = COLORS.dim; g.fillText(fill((DK.bin && DK.bin.label) || "shot_{n}  {t}s", { n: i + 1, t: (+bt[i]).toFixed(1) }), x, y + 110);
  }
  // 预览窗外框
  g.fillStyle = "#05060E"; rr(g, 396, 48, 808, 440, 8); g.fill(); g.strokeStyle = COLORS.line; g.stroke();
  const MT = DK.monitor || {};
  g.font = `700 16px ${SANS}`; g.fillStyle = COLORS.text; g.fillText(MT.title || "预览", 410, 72);
  g.font = `400 14px ${SANS}`; g.fillStyle = COLORS.dim; g.textAlign = "right"; g.fillText(PKG && FOOT && FOOT.pack === "placeholder" ? "示意 · 占位（随包版）" : MT.source || "", 1190, 72); g.textAlign = "left";
  // 属性面板
  g.fillStyle = COLORS.panel; rr(g, 1216, 48, 368, 440, 8); g.fill(); g.strokeStyle = COLORS.line; g.stroke();
  g.font = `700 16px ${SANS}`; g.fillStyle = COLORS.text; g.fillText(DK.props_title || "属性", 1232, 74);
  (DK.props || []).slice(0, 9).forEach(([k, v], i) => { g.font = `400 15px ${SANS}`; g.fillStyle = COLORS.dim; g.fillText(k, 1232, 112 + i * 38); g.fillStyle = COLORS.text; g.fillText(v, 1310, 112 + i * 38); });
}
const upTex = new THREE.CanvasTexture(upC); upTex.colorSpace = THREE.SRGBColorSpace; upTex.anisotropy = 8;
const deckMat = (tex) => new THREE.MeshLambertMaterial({ map: tex, emissive: 0xffffff, emissiveMap: tex, emissiveIntensity: DESK.emissive, color: 0x4a4f6a });
const sideMat = new THREE.MeshLambertMaterial({ color: 0x1b2042 });
function slab(w, d, tex) { const m = new THREE.Mesh(new THREE.BoxGeometry(w, 0.12, d), [sideMat, sideMat, deckMat(tex), sideMat, sideMat, sideMat]); m.receiveShadow = true; return m; }
const upper = new THREE.Group(); scene.add(upper);
const upSlab = slab(DESK.slabW, DESK.upH / 100, upTex); upSlab.position.set(0, -0.06, DESK.upZ); upper.add(upSlab);
// 预览窗（真实素材平面）
const MON = { w: DESK.mon.w, h: DESK.mon.w * 9 / 16 };
const [monC, monG] = mkCanvas(1280, 720);
const monTex = new THREE.CanvasTexture(monC); monTex.colorSpace = THREE.SRGBColorSpace;
const monMesh = new THREE.Mesh(new THREE.PlaneGeometry(MON.w * 0.98, MON.h * 0.98), new THREE.MeshBasicMaterial({ map: monTex, toneMapped: false }));
monMesh.rotation.x = -Math.PI / 2; monMesh.position.set(0, 0.006, zOf(DESK.mon.uy) + MON.h * 0.98 / 2 + 0.02); upper.add(monMesh);

// 下半块：时间线
const [loC, loG] = mkCanvas(DESK.upW * UI, DESK.loH * UI);
{
  const g = loG; g.scale(UI, UI);
  g.fillStyle = COLORS.deck; g.fillRect(0, 0, 1600, 400);
  g.fillStyle = COLORS.panel; rr(g, 16, 8, 1568, 384, 8); g.fill(); g.strokeStyle = COLORS.line; g.lineWidth = 2; g.stroke();
  g.font = `400 13px ${MONO}`;
  const major = TL.ruler_major || 5;
  for (let s = 0; s <= RULER; s++) { const x = DESK.trackX + s * PXS; g.fillStyle = COLORS.line; g.fillRect(x, 26, 1.5, s % major ? 8 : 16); if (s % major === 0) { const lab = `00:${String(s).padStart(2, "0")}`; if (x + 4 + g.measureText(lab).width <= g.canvas.width) { g.fillStyle = COLORS.dim; g.fillText(lab, x + 4, 40); } } }
  const heads = TL.tracks || [["V1", "视频"], ["SC", "数据"], ["A1", "旁白"]];
  heads.slice(0, 3).forEach(([a, b], i) => { const y = DESK.heads[i]; g.fillStyle = "#1B2142"; rr(g, 24, y, 86, 80, 6); g.fill(); g.font = `700 18px ${MONO}`; g.fillStyle = COLORS.text; g.fillText(a, 34, y + 32); g.font = `400 14px ${SANS}`; g.fillStyle = COLORS.dim; g.fillText(b, 34, y + 58); });
  DESK.heads.forEach((y) => { g.fillStyle = "#0B0E20"; g.fillRect(118, y, 1462, 80); });
  // A1：本片自己的配音波形（content.timeline.peaks；没给就按词时间生成一条示意包络）
  const aw = Math.min(1460, PXS * DUR); g.fillStyle = COLORS.a1; rr(g, 120, 254, aw, 72, 6); g.fill();
  let pk = TL.peaks; if (!pk) { pk = []; for (let i = 0; i < 600; i++) { const t = (i / 600) * DUR; let on = 0; for (const p of PH) for (const w of p.words || []) if (t >= w.t0 && t <= w.t1) on = 1; pk.push(on ? 0.35 + 0.6 * hash(i * 7 + 3) : 0.03); } }
  g.fillStyle = COLORS.wave; for (let i = 0; i < pk.length; i++) { const x = 120 + (i / pk.length) * aw, h = pk[i] * 30; g.fillRect(x, 290 - h, 1.6, h * 2); }
  g.font = `400 13px ${SANS}`; g.fillStyle = "#CFF5E6"; g.fillText(TL.a1_label || "voice.wav", 128, 270);
  g.fillStyle = COLORS.bar; g.fillRect(16, 352, 1568, 40);
  g.font = `400 14px ${SANS}`; g.fillStyle = COLORS.dim; g.fillText(TL.footer || "序列 01 · 30 fps", 30, 377);
}
const loTex = new THREE.CanvasTexture(loC); loTex.colorSpace = THREE.SRGBColorSpace; loTex.anisotropy = 8;
const lower = new THREE.Group(); scene.add(lower);
const loSlab = slab(DESK.slabW, DESK.loH / 100, loTex); loSlab.position.set(0, -0.06, DESK.loZ); lower.add(loSlab);

// V1 片段：缩略图取自预览窗素材，按切点分段
const segB = [0, ...CUTS, CLIP_DUR];
const [clipC, clipG] = mkCanvas(2048, 112);
{ const per = 112 * 16 / 9; for (let x = 0; x < 2048; x += per) { const ct = (x / 2048) * CLIP_DUR; if (footPH) { clipG.fillStyle = x / per % 2 < 1 ? "#2B2F45" : "#343a56"; clipG.fillRect(x, 0, per, 112); } else { const im = await ffAt(ct); if (im) clipG.drawImage(im, x, 0, per, 112); } } }
const clipTex = new THREE.CanvasTexture(clipC); clipTex.colorSpace = THREE.SRGBColorSpace;
const segs = []; const V1Z = zOf(600), SCZ = zOf(690);
for (let i = 0; i < segB.length - 1; i++) {
  const a = segB[i], b = segB[i + 1], w = (b - a) * PXS / 100;
  const tex = clipTex.clone(); tex.needsUpdate = true; tex.repeat.set((b - a) / CLIP_DUR, 1); tex.offset.set(a / CLIP_DUR, 0);
  const top = new THREE.MeshLambertMaterial({ map: tex, emissive: 0xffffff, emissiveMap: tex, emissiveIntensity: 0.85, color: 0x555555 });
  const side = new THREE.MeshLambertMaterial({ color: 0x3E598A, emissive: 0x3E598A, emissiveIntensity: 0.5 });
  const m = new THREE.Mesh(new THREE.BoxGeometry(w - 0.02, 0.1, 0.74), [side, side, top, side, side, side]); m.castShadow = true; m.receiveShadow = true;
  m.position.set(tx(a) + w / 2, 0.05, V1Z); lower.add(m); segs.push({ m, a, b, w });
}
const hiMat = new THREE.MeshBasicMaterial({ color: 0xFAD508, transparent: true, opacity: 0 });
const hiBox = new THREE.Mesh(new THREE.BoxGeometry(0.5, 0.11, 0.8), hiMat); lower.add(hiBox);

// 数据柱墙：从 SC 轨上立起来（时间线就是论据）
const CH = C.chart || null;
let chartVals = CH ? CH.values || [] : [];
if (CH && CH.values_file) chartVals = await (await fetch(url(CH.values_file))).json();
const [scC, scG] = mkCanvas(1872, 300);
const scTex = new THREE.CanvasTexture(scC); scTex.colorSpace = THREE.SRGBColorSpace;
const SCW = CLIP_DUR * PXS / 100, SCH = SCW * 300 / 1872;
const scHinge = new THREE.Group(); scHinge.position.set(tx(0) + SCW / 2, 0.01, zOf(730)); lower.add(scHinge); scHinge.visible = false;
const scMesh = new THREE.Mesh(new THREE.PlaneGeometry(SCW, SCH), new THREE.MeshBasicMaterial({ map: scTex, toneMapped: false, side: THREE.DoubleSide })); scMesh.position.y = SCH / 2; scHinge.add(scMesh);
let scKey = "";
function drawSC(reveal, thr, lit) {
  const key = `${reveal.toFixed(3)}|${thr.toFixed(3)}|${lit.toFixed(3)}`; if (key === scKey) return; scKey = key;
  const g = scG; g.fillStyle = "#0E1128"; g.fillRect(0, 0, 1872, 300); g.strokeStyle = "#3B4479"; g.lineWidth = 3; g.strokeRect(1.5, 1.5, 1869, 297);
  g.font = `700 30px ${SANS}`; g.fillStyle = COLORS.text; g.fillText(CH.title || "", 24, 38);
  g.strokeStyle = COLORS.line; g.lineWidth = 2; for (const v of [0, 0.5, 1]) { const y = 286 - v * 236; g.beginPath(); g.moveTo(0, y); g.lineTo(1872, y); g.stroke(); }
  const N = 234, per = chartVals.length / N, bw = 1872 / N, th = CH.threshold ?? 0.5;
  for (let i = 0; i < N; i++) { const x = i * bw; if (x / 1872 > reveal) break;
    let v = 0; for (let j = Math.floor(i * per); j < Math.max(Math.floor(i * per) + 1, Math.floor((i + 1) * per)); j++) v = Math.max(v, chartVals[j] || 0);
    const h = Math.max(4, v * 236); g.fillStyle = thr > 0 && v > th && (i / N) < lit ? COLORS.amber : "#8C99D6"; g.fillRect(x + 1, 286 - h, bw - 2, h); }
  if (thr > 0) { const y = 286 - th * 236; g.globalAlpha = thr; g.strokeStyle = COLORS.yellow; g.lineWidth = 4; g.setLineDash([16, 10]);
    g.beginPath(); g.moveTo(0, y); g.lineTo(1872 * thr, y); g.stroke(); g.setLineDash([]); g.font = `700 44px ${MONO}`; g.fillStyle = COLORS.yellow; g.fillText(CH.threshold_label || `${th}`, 24, y - 12); g.globalAlpha = 1; }
  scTex.needsUpdate = true;
}
// 播放头
const ph = new THREE.Group(); lower.add(ph);
{ const line = new THREE.Mesh(new THREE.BoxGeometry(0.035, 0.03, 3.1), new THREE.MeshBasicMaterial({ color: 0xE5484D })); line.position.set(0, 0.06, zOf(530) + 1.55); ph.add(line);
  const head = new THREE.Mesh(new THREE.ConeGeometry(0.12, 0.2, 3), new THREE.MeshBasicMaterial({ color: 0xE5484D })); head.rotation.x = Math.PI / 2; head.rotation.z = Math.PI; head.position.set(0, 0.08, zOf(526)); ph.add(head); }
// 切点图钉
function textCanvas(w, h, draw) { const [c, g] = mkCanvas(w, h); draw(g, w, h); const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t; }
const PINS = C.pins || null; const pinAt = (i) => T(PINS.drop_at) + i * (PINS.step ?? 0.45);
const pins = (PINS ? CUTS : []).map((ct, i) => {
  const grp = new THREE.Group();
  const stick = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.9, 0.04), new THREE.MeshLambertMaterial({ color: 0xE5484D, emissive: 0xE5484D, emissiveIntensity: 0.6 })); stick.position.y = 0.45; stick.castShadow = true; grp.add(stick);
  const label = fill(PINS.flag || "{t}", { t: ct.toFixed(2), n: i + 1 });
  const flagTex = textCanvas(256, 96, (g) => { g.fillStyle = COLORS.red; rr(g, 0, 0, 256, 96, 14); g.fill(); let fs = 50; g.font = `700 ${fs}px ${MONO}`; while (fs > 20 && g.measureText(label).width > 232) { fs -= 2; g.font = `700 ${fs}px ${MONO}`; } /* 旗面放不下就缩字号，不裁字 */ g.fillStyle = "#fff"; g.textAlign = "center"; g.fillText(label, 128, 66); });
  const flag = new THREE.Mesh(new THREE.PlaneGeometry(0.62, 0.23), new THREE.MeshBasicMaterial({ map: flagTex, side: THREE.DoubleSide, toneMapped: false })); flag.position.set(0.33, 0.78, 0); grp.add(flag);
  grp.position.set(tx(ct), 0, V1Z); grp.visible = false; lower.add(grp); return { grp, ct, flag };
});

// =====================================================================================
// 五、从台面立起的卡：recording（录屏 + 批注栏）/ doc（多页 + 翻页）/ page（网页截图 + 框 + 聚光）
// =====================================================================================
function chipBar(g, w, text, sub, color = "#232A52") {
  g.fillStyle = color; g.fillRect(0, 0, w, 64);
  [["#FF5F57", 30], ["#FEBC2E", 58], ["#28C840", 86]].forEach(([c, x]) => { g.fillStyle = c; g.beginPath(); g.arc(x, 32, 9, 0, 7); g.fill(); });
  g.font = `700 38px ${SANS}`; g.fillStyle = "#fff"; g.fillText(text, 116, 46);
  if (sub) { const w1 = g.measureText(text).width; g.font = `400 32px ${SANS}`; g.fillStyle = "#AEB5DA"; g.fillText(sub, 116 + w1 + 22, 45); }
}
const CARDS = {};
function mkCard(spec, cw, ch) {
  const [c, g] = mkCanvas(cw, ch); const tex = new THREE.CanvasTexture(c); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 8;
  const worldW = spec.world_w, worldH = worldW * ch / cw;
  const hinge = new THREE.Group(); hinge.position.set(spec.pos[0], 0.02, spec.pos[1]); scene.add(hinge);
  const mesh = new THREE.Mesh(new THREE.PlaneGeometry(worldW, worldH), new THREE.MeshBasicMaterial({ map: tex, toneMapped: false, side: THREE.DoubleSide })); mesh.position.y = worldH / 2; hinge.add(mesh);
  const back = new THREE.Mesh(new THREE.BoxGeometry(worldW + 0.08, worldH + 0.08, 0.06), new THREE.MeshLambertMaterial({ color: 0x1b2042 })); back.position.set(0, worldH / 2, -0.04); back.castShadow = true; hinge.add(back);
  hinge.visible = false;
  const card = { ...spec, c, g, tex, hinge, mesh, worldW, worldH, cw, ch, key: "", poses: (spec.poses || []).map(TT), lean: spec.lean ?? DESK.lean, mags: [], isPh: PKG && spec.pack === "placeholder" };
  // 局部放大框：把卡上某块（卡画布像素）放大贴在卡前面，给手机读长英文原句
  for (const m of spec.magnifiers || []) {
    const [mx, my, mw, mh] = m.rect; const scale = m.scale ?? 2.2; const pad = 14, lab = m.label === "" ? 0 : 40;
    const [mc, mg] = mkCanvas(Math.round(mw * scale + pad * 2), Math.round(mh * scale + pad * 2 + lab)); const mt = new THREE.CanvasTexture(mc); mt.colorSpace = THREE.SRGBColorSpace; mt.anisotropy = 8;
    const ww = Math.min(worldW * 1.15, worldW * (mw * scale + pad * 2) / cw), wh = ww * mc.height / mc.width;
    const grp = new THREE.Group(); const lx = ((mx + mw / 2) / cw - 0.5) * worldW; const anchorY = worldH * (1 - (m.anchor === "below" ? my + mh : my) / ch);
    const cx = clamp(lx, -worldW / 2 + ww / 2 - 0.1, worldW / 2 - ww / 2 + 0.1);
    grp.position.set(cx, m.anchor === "below" ? anchorY - 0.06 - wh / 2 : anchorY + 0.06 + wh / 2, 0.14 + (m.lift ?? 0)); hinge.add(grp);
    const pm = new THREE.Mesh(new THREE.PlaneGeometry(ww, wh), new THREE.MeshBasicMaterial({ map: mt, toneMapped: false, side: THREE.DoubleSide })); grp.add(pm);
    const bk = new THREE.Mesh(new THREE.BoxGeometry(ww + 0.05, wh + 0.05, 0.03), new THREE.MeshLambertMaterial({ color: 0x0E1124 })); bk.position.z = -0.02; bk.castShadow = true; grp.add(bk);
    grp.visible = false; card.mags.push({ ...m, at: T(m.at), until: m.until != null ? T(m.until) : null, grp, mc, mg, mt, scale, pad, lab });
  }
  CARDS[spec.id] = card; return card;
}
function cardPose(card, t) { // 立起 6 帧先快后慢、落下 8 帧先慢后快，不过冲
  let k = 0; for (const [up, down] of card.poses) { if (t >= up) k = eOut(prog(t, up, up + FR.cardUp / FPS), 3); if (down != null && t >= down) k = 1 - eIn(prog(t, down, down + FR.cardDown / FPS), 2); }
  card.hinge.visible = k > 0.001; card.hinge.rotation.x = lerp(-Math.PI / 2, card.lean, k); return k;
}
function drawMags(card, t) {
  for (const m of card.mags) {
    const on = t >= m.at && (m.until == null || t < m.until) && card.hinge.visible; m.grp.visible = on; if (!on) continue;
    const k = eOut(prog(t, m.at, m.at + FR.magnifier / FPS), 3) * (m.until != null ? 1 - eIn(prog(t, m.until - FR.magnifier / FPS, m.until), 2) : 1);
    m.grp.scale.set(Math.max(0.001, k), Math.max(0.001, k), 1);
    const g = m.mg, [x, y, w, h] = m.rect, W2 = m.mc.width, H2 = m.mc.height;
    g.fillStyle = "#0E1124"; g.fillRect(0, 0, W2, H2); g.imageSmoothingQuality = "high";
    g.drawImage(card.c, x, y, w, h, m.pad, m.pad, w * m.scale, h * m.scale);
    g.strokeStyle = COLORS.amber; g.lineWidth = 6; g.strokeRect(3, 3, W2 - 6, H2 - 6);
    if (m.lab) { g.fillStyle = "#1B2142"; g.fillRect(6, H2 - m.lab - 2, W2 - 12, m.lab - 4); g.font = `700 26px ${SANS}`; g.fillStyle = COLORS.amber; g.fillText(m.label || "局部放大 · 原文未改", 18, H2 - 14); }
    m.mt.needsUpdate = true;
  }
}
const recCache = {};
async function recFrame(card, i) { const F2 = card.frames; i = clamp(Math.round(i), 1, F2.count); const k = card.id + i; if (!recCache[k]) recCache[k] = loadImg(url(fmtPattern(F2.pattern, i + (F2.first ?? 1) - 1))); return recCache[k]; }
// 录屏卡：左边录屏（只叠标注框，录屏本身不改），右边纸色"批注 · 不是输出"栏
async function drawRecording(card, t) {
  const rt = card.play(t); const fi = Math.floor(rt * (card.frames.fps || FPS)) + 1;
  const boxes = (card.boxes || []).map((b) => { const a = T(b.at); const u = clamp(prog(t, a, a + (b.frames || 12) / FPS)) * (b.until != null ? 1 - prog(t, T(b.until), T(b.until) + 0.3) : 1); return u; });
  const notes = card.notes ? card.notes.items.filter((n, i) => t >= T(card.notes.at) + i * (card.notes.every ?? 0.22)).length : 0;
  const key = `${fi}|${boxes.map((u) => u.toFixed(2)).join(",")}|${notes}`; if (key === card.key) return; card.key = key;
  const g = card.g, RW = card.rec_w, AW = card.cw - RW, RH = card.ch - 64;
  g.fillStyle = "#0C0C0C"; g.fillRect(0, 0, card.cw, card.ch);
  chipBar(g, RW, card.title || "", card.sub || "");
  if (AW > 0) { g.fillStyle = "#F3E6C8"; g.fillRect(RW, 0, AW, card.ch); g.fillStyle = "#2A2F55"; g.fillRect(RW, 0, AW, 64); g.font = `700 32px ${SANS}`; g.fillStyle = "#FFFFFF"; g.fillText(card.annot_title || "批注 · 不是输出", RW + 26, 44); }
  if (card.isPh) placeholder(g, 0, 64, RW, RH, "示意 · 随包版占位", card.ph || "原位：本机录屏");
  else { const im = await recFrame(card, fi); if (im) { const [sx, sy, sw, sh] = card.crop || [0, 0, im.naturalWidth, im.naturalHeight]; g.drawImage(im, sx, sy, sw, sh, 0, 64, RW, RH); } }
  (card.boxes || []).forEach((b, bi) => { const u = boxes[bi]; if (u <= 0) return; g.globalAlpha = Math.min(1, u * 2); g.strokeStyle = COLORS.yellow; g.lineWidth = 6;
    const n = b.rects.length; b.rects.forEach(([x, y, w, h], k) => { const uk = clamp(u * n - k); if (uk > 0) { rr(g, x, y, w * uk, h, 10); g.stroke(); } }); g.globalAlpha = 1; });
  if (card.notes) for (let i = 0; i < notes; i++) {
    const it = card.notes.items[i]; const y = 64 + it.row * (card.notes.row_h || 72) + (card.notes.row_h || 72) / 2;
    g.strokeStyle = "#E0A030"; g.lineWidth = 4; g.setLineDash([10, 8]); g.beginPath(); g.moveTo(it.x ?? 330, y); g.lineTo(RW + 46, y); g.stroke(); g.setLineDash([]);
    g.fillStyle = "#E0A030"; g.beginPath(); g.arc(it.x ?? 330, y, 9, 0, 7); g.fill();
    g.fillStyle = "#2A2F55"; rr(g, RW + 46, y - 28, AW - 80, 56, 10); g.fill(); g.font = `700 32px ${SANS}`; g.fillStyle = "#FFD36A"; g.fillText(it.text, RW + 64, y + 12);
  }
  card.tex.needsUpdate = true;
}
// 文档卡：一页一张截图（crop 后 1:1 画进卡），荧光条扫过那一句、其余压暗约 50%（叠在截图上，截图本身不改）
const shotImgs = {};
function drawDocPage(card, g, page, hl) {
  g.fillStyle = "#333"; g.fillRect(0, 0, card.cw, card.ch);
  chipBar(g, card.cw, card.title || "", page.sub || card.sub || "", "#3A3F4E");
  if (card.isPh || !shotImgs[page.src]) { placeholder(g, 0, 64, card.cw, card.ch - 64, "示意 · 随包版占位", page.ph || card.ph || "原位：文档截图"); return; }
  const [sx, sy, sw, sh] = page.crop || [0, 0, card.cw, card.ch - 64]; g.drawImage(shotImgs[page.src], sx, sy, sw, sh, 0, 64, card.cw, card.ch - 64);
  if (hl > 0 && page.hl) { const r = page.hl.rect; const y0 = 64 + r[1] - 14, y1 = 64 + r[1] + r[3] + 14;
    g.fillStyle = `rgba(0,0,0,${0.5 * Math.min(1, hl * 1.5)})`; g.fillRect(0, 64, card.cw, y0 - 64); g.fillRect(0, y1, card.cw, card.ch - y1);
    g.fillStyle = "rgba(250,213,8,0.34)"; g.fillRect(r[0] - 6, 64 + r[1] - 4, (r[2] + 12) * hl, r[3] + 8); }
}
function drawDoc(card, t) {
  const fl = card.flip_at != null ? T(card.flip_at) : 1e9; const pi = t >= fl ? 1 : 0;
  const hls = card.pages.map((p) => (p.hl ? eIO(prog(t, T(p.hl.at), T(p.hl.at) + (p.hl.frames || 12) / FPS)) : 0));
  const key = `${pi}|${hls.map((h) => h.toFixed(3)).join(",")}`; if (key === card.key) return; card.key = key;
  drawDocPage(card, card.g, card.pages[pi], hls[pi]); card.tex.needsUpdate = true;
  if (pi === 1 && card.back) { drawDocPage(card.back, card.back.g, card.pages[0], 0); card.back.tex.needsUpdate = true; }
}
// 网页卡：一张截图 + 橙框；框以外压暗 50%（聚光）
function drawPage(card, t) {
  const us = (card.boxes || []).map((b) => eIO(prog(t, T(b.at), T(b.at) + (b.frames || 14) / FPS)));
  const key = us.map((u) => u.toFixed(3)).join(","); if (key === card.key) return; card.key = key;
  const g = card.g; chipBar(g, card.cw, card.title || "", card.sub || "", "#24292F");
  const RH = card.ch - 64; const img = shotImgs[card.src];
  if (card.isPh || !img) { placeholder(g, 0, 64, card.cw, RH, "示意 · 随包版占位", card.ph || "原位：网页截图");
    for (const b of card.boxes || []) for (const [x, y, w, h] of b.rects) { // 推近落点再放一块完整标签，保证推近时"示意"整块在画内
      g.fillStyle = "rgba(14,17,40,0.92)"; rr(g, x - 20, y - 20, w + 40, h + 40, 18); g.fill(); g.strokeStyle = COLORS.amber; g.lineWidth = 6; g.stroke();
      g.textAlign = "center"; g.font = `900 ${Math.min(48, h * 0.6)}px ${SANS}`; g.fillStyle = "#fff"; g.fillText("示意 · 占位", x + w / 2, y + h / 2 + 14); g.textAlign = "left"; }
    card.tex.needsUpdate = true; return; }
  const [sx, sy, sw, sh] = card.crop || [0, 0, img.naturalWidth, img.naturalHeight]; g.drawImage(img, sx, sy, sw, sh, 0, 64, card.cw, RH);
  const dim = Math.max(0, ...us) * 0.5;
  if (dim > 0 && card.spot !== false) { g.fillStyle = `rgba(0,0,0,${dim})`; g.fillRect(0, 64, card.cw, RH); g.save(); g.beginPath(); for (const b of card.boxes) for (const [x, y, w, h] of b.rects) g.rect(x, y, w, h); g.clip(); g.drawImage(img, sx, sy, sw, sh, 0, 64, card.cw, RH); g.restore(); }
  g.lineWidth = 7; g.strokeStyle = COLORS.amber;
  (card.boxes || []).forEach((b, i) => { const u = us[i]; if (u <= 0) return; g.globalAlpha = u; b.rects.forEach(([x, y, w, h], k) => { rr(g, x, y, k === 0 ? w * u : w, h, 12); g.stroke(); }); g.globalAlpha = 1; });
  card.tex.needsUpdate = true;
}
for (const s of C.cards || []) {
  if (s.type === "recording") { const RW = s.rec_w || 1904, AW = s.annot_w ?? 440; const card = mkCard(s, RW + AW, s.height || 744); card.rec_w = RW; card.play = mkPlay(s.play, s.frames.count / (s.frames.fps || FPS)); }
  else if (s.type === "doc") {
    for (const p of s.pages) if (!(PKG && s.pack === "placeholder")) shotImgs[p.src] = await loadImg(url(p.src));
    const cw = s.width || 1300, ch = s.height || 464; const card = mkCard(s, cw, ch);
    if (s.flip_at != null && s.pages.length > 1) { // 翻起的上一页：绕左边 180°
      const b = mkCard({ ...s, id: s.id + "__back", magnifiers: [] }, cw, ch); const pv = new THREE.Group(); pv.position.set(-b.worldW / 2, 0, 0.03); b.hinge.add(pv);
      for (const o of [...b.hinge.children]) if (o !== pv) { b.hinge.remove(o); o.position.x += b.worldW / 2; pv.add(o); } b.pivot = pv; card.back = b; delete CARDS[b.id];
    }
  } else if (s.type === "page") { if (!(PKG && s.pack === "placeholder")) shotImgs[s.src] = await loadImg(url(s.src)); mkCard(s, s.width || 1880, s.height || 944); }
}

// =====================================================================================
// 六、角色（原创小角色：琥珀圆角块 + 两排孔 + 两只眼；换角色时改这里的造型，别照搬别人的吉祥物）
// =====================================================================================
const kid = new THREE.Group(); scene.add(kid); const body = new THREE.Group(); kid.add(body);
{
  const amber = new THREE.MeshStandardMaterial({ color: 0xFFB23F, roughness: 0.5, metalness: 0.0, emissive: 0x3a2200, emissiveIntensity: 0.4 });
  const dark = new THREE.MeshStandardMaterial({ color: 0x2A1A0C, roughness: 0.6 });
  const b = new THREE.Mesh(new RoundedBoxGeometry(0.66, 0.48, 0.5, 4, 0.09), amber); b.position.y = 0.34; b.castShadow = true; body.add(b);
  for (const row of [0.52, 0.16]) for (let i = 0; i < 4; i++) { const h = new THREE.Mesh(new RoundedBoxGeometry(0.075, 0.06, 0.02, 2, 0.015), dark); h.position.set(-0.21 + i * 0.14, row, 0.255); body.add(h); }
  const eyeM = new THREE.MeshStandardMaterial({ color: 0x111111, roughness: 0.3 }), wM = new THREE.MeshBasicMaterial({ color: 0xffffff });
  for (const sx of [-0.12, 0.12]) {
    const e = new THREE.Mesh(new THREE.SphereGeometry(1, 20, 14), eyeM); e.scale.set(0.055, 0.075, 0.025); e.position.set(sx, 0.34, 0.255); e.name = "eye"; body.add(e);
    const w = new THREE.Mesh(new THREE.SphereGeometry(1, 10, 8), wM); w.scale.set(0.016, 0.016, 0.01); w.position.set(sx + 0.018, 0.37, 0.278); w.name = "eyew"; body.add(w);
  }
  for (const sx of [-0.15, 0.15]) { const l = new THREE.Mesh(new THREE.BoxGeometry(0.08, 0.12, 0.1), dark); l.position.set(sx, 0.05, 0); l.castShadow = true; body.add(l); }
}
const qTex = textCanvas(128, 128, (g) => { g.font = `900 110px ${SANS}`; g.fillStyle = COLORS.amber; g.textAlign = "center"; g.fillText("?", 64, 104); });
const qs = [0, 1, 2].map(() => { const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: qTex, transparent: true, depthTest: false })); s.scale.set(0.34, 0.34, 1); s.visible = false; kid.add(s); return s; });
const dotTex = textCanvas(256, 128, (g) => { g.fillStyle = "#fff"; rr(g, 8, 8, 240, 100, 40); g.fill(); g.fillStyle = "#2A2F55"; for (let i = 0; i < 3; i++) { g.beginPath(); g.arc(78 + i * 50, 58, 13, 0, 7); g.fill(); } });
const dots = new THREE.Sprite(new THREE.SpriteMaterial({ map: dotTex, transparent: true, depthTest: false })); dots.scale.set(0.56, 0.28, 1); dots.position.set(0.34, 1.0, 0); dots.visible = false; kid.add(dots);
const CHR = C.character || {};
// 落点：{on:"clip", ct, dx} 片段上 | {on:"cut", k, dx} 第 k 个切点旁 | {card:"ID", dx} 卡顶边 | {x, y, z} 直接给台面坐标
function spot(s) {
  if (s.card) { const c = CARDS[s.card]; const lean = Math.abs(c.lean); return { x: c.pos[0] + (s.dx || 0), y: c.worldH * Math.cos(lean) - 0.01, z: c.pos[1] - c.worldH * Math.sin(lean) - 0.05 }; }
  if (s.on === "clip") return { x: tx(s.ct) + (s.dx || 0), y: 0.1, z: V1Z };
  if (s.on === "cut") return { x: tx(CUTS[s.k]) + (s.dx ?? 0.45), y: 0.1, z: V1Z };
  return { x: s.x, y: s.y ?? 0, z: s.z };
}
const KID0 = spot(CHR.start || { on: "clip", ct: 1 });
const HOPS = (CHR.hops || []).map((h) => ({ t: T(h.at), d: h.dur ?? 0.4, ...spot(h.to) })).sort((a, b) => a.t - b.t);
const SLUMP = CHR.slump ? TT(CHR.slump) : null, DOTS = CHR.dots ? TT(CHR.dots) : null, QS = CHR.questions ? TT(CHR.questions) : null;
function kidPose(t) {
  let cur = KID0, jump = null;
  for (const h of HOPS) { if (t >= h.t + h.d) cur = h; else if (t >= h.t) { jump = { from: cur, to: h, k: (t - h.t) / h.d }; break; } else break; }
  let x = cur.x, z = cur.z, y = cur.y, sy = 1, sx = 1;
  if (jump) { const k = jump.k, dist = Math.hypot(jump.to.x - jump.from.x, jump.to.z - jump.from.z);
    x = lerp(jump.from.x, jump.to.x, k); z = lerp(jump.from.z, jump.to.z, k); y = lerp(jump.from.y, jump.to.y, k) + Math.sin(Math.PI * k) * (0.35 + dist * 0.12);
    sy = k < 0.15 ? 0.9 : 1.06; sx = k < 0.15 ? 1.06 : 0.96; }
  else for (const h of HOPS) if (t >= h.t + h.d && t < h.t + h.d + FR.land / FPS) { sy = 0.82; sx = 1.1; }   // 落地压扁 1 帧，不回弹
  const slump = SLUMP ? prog(t, SLUMP[0], SLUMP[0] + 0.1) * (1 - prog(t, SLUMP[1] - 0.07, SLUMP[1] + 0.03)) : 0; sy *= 1 - 0.14 * slump; sx *= 1 + 0.05 * slump;
  sy *= 1 + 0.02 * Math.sin(t * 2 * Math.PI * 0.8);                                                          // 待机呼吸 ±2%
  return { x, y, z, sx, sy, slump, onClip: !jump && cur.z === V1Z };
}

// =====================================================================================
// 七、镜头：一个连续镜头。keyframe {t, p, g, e}：e = lin（慢推）| io | whip（甩镜 quintic + 模糊）| out（大拉远）
// shot 字段把一镜到底切成计划里的"镜头"（render.mjs shots 打印表）
// =====================================================================================
const V = (a) => new THREE.Vector3(a[0], a[1], a[2]);
const CAM = (C.camera || []).map((k) => ({ ...k, t: T(k.t), p: V(k.p), g: V(k.g) })).sort((a, b) => a.t - b.t);
const EASE = { lin: (k) => k, io: eIO, whip: eIO5, out: (k) => eOut(k, 3) };
function camAt(t) {
  let i = 0; while (i < CAM.length - 2 && t >= CAM[i + 1].t) i++;
  const a = CAM[i], b = CAM[Math.min(i + 1, CAM.length - 1)]; const k = b === a ? 0 : EASE[b.e || "io"](clamp((t - a.t) / (b.t - a.t)));
  const p = a.p.clone().lerp(b.p, k), g = a.g.clone().lerp(b.g, k);
  p.x += DESK.drift[0] * Math.sin(t * 0.7); p.y += DESK.drift[1] * Math.sin(t * 0.9 + 1);   // 从不完全停住
  return { p, g };
}
const SHOTS = []; CAM.forEach((k, i) => { if (k.shot || i === 0) { const start = i === 0 ? 0 : CAM[i - 1].t; if (SHOTS.length) SHOTS[SHOTS.length - 1].end = +start.toFixed(3); SHOTS.push({ id: k.shot || "S1", start: +start.toFixed(3), end: null, subject: k.subject || "", moves: [] }); } if (SHOTS.length && i > 0) SHOTS[SHOTS.length - 1].moves.push(`${k.e || "io"}→${k.t.toFixed(2)}`); });
if (SHOTS.length) SHOTS[SHOTS.length - 1].end = +DUR.toFixed(3);

// =====================================================================================
// 八、预览窗内容：素材播放、关键词大字、计数、跳切点黑 1 帧、落版板
// =====================================================================================
const MONP = mkPlay(C.monitor_play, CLIP_DUR);
const KW = (C.keywords || []).map((k) => ({ ...k, a: T(k.at), b: T(k.until) }));
const CNT = C.counter ? { ...C.counter, a: T(C.counter.at), b: T(C.counter.until) } : null;
const END = C.endcard ? { ...C.endcard, a: T(C.endcard.at), f: C.endcard.fade_at != null ? T(C.endcard.fade_at) : DUR - FR.endFade / FPS - 0.1 } : null;
const TEAR = C.teardown_at != null ? T(C.teardown_at) : null;
function pinState(t) { let k = -1, black = false; if (!PINS) return { k, black, cut: 0 }; const until = PINS.until != null ? T(PINS.until) : 1e9;
  CUTS.forEach((c, i) => { const land = pinAt(i) + FR.pinDrop / FPS; if (Math.round((t - land) * FPS) === 0) black = true; if (t >= land && t < until) k = i; }); return { k, black, cut: k >= 0 ? CUTS[k] : 0 }; }
let monKey = "";
async function drawMon(t) {
  const ps = pinState(t); const ct = MONP(t, ps); const fi = Math.floor(ct * (FOOT ? FOOT.fps || FPS : FPS)) + 1;
  const kw = KW.find((k) => t >= k.a && t < k.b); const kwA = kw ? prog(t, kw.a, kw.a + FR.kwIn / FPS) : 0;
  const ovB = CNT ? prog(t, CNT.a, CNT.a + 2 / FPS) * (1 - prog(t, CNT.b - 0.1, CNT.b)) : 0;
  const cnt = CNT ? Math.round(CNT.value * eOut(prog(t, CNT.a + 0.05, CNT.a + 0.05 + FR.counter / FPS), 3)) : 0;
  const end = END ? prog(t, END.a, END.a + 6 / FPS) : 0, endFade = END ? 1 - prog(t, END.f, END.f + FR.endFade / FPS) : 1;
  const key = `${fi}|${kw ? kw.text : ""}|${kwA.toFixed(2)}|${ovB.toFixed(2)}|${cnt}|${ps.black}|${ps.k}|${end.toFixed(2)}|${endFade.toFixed(2)}`; if (key === monKey) return; monKey = key;
  const g = monG;
  if (footPH) placeholder(g, 0, 0, 1280, 720, "示意 · 随包版占位", FOOT ? FOOT.ph || "原位：预览窗素材" : "（没有预览窗素材）", 90);
  else { const im = await ff(fi); if (im) g.drawImage(im, 0, 0, 1280, 720); }
  if (ps.black) { g.fillStyle = "#000"; g.fillRect(0, 0, 1280, 720); }             // 换素材 / 跳时间点：黑 1 帧
  g.textAlign = "center";
  if (kwA > 0) { g.fillStyle = `rgba(5,6,14,${0.45 * kwA})`; g.fillRect(0, 0, 1280, 720);
    g.globalAlpha = kwA; g.font = `900 ${kw.size || ([...kw.text].length > 6 ? 128 : 190)}px ${SANS}`; g.fillStyle = kw.color || "#FFFFFF"; g.fillText(kw.text, kw.x || 640, 430); g.globalAlpha = 1; }
  if (ovB > 0) { g.fillStyle = `rgba(5,6,14,${0.55 * ovB})`; g.fillRect(0, 0, 1280, 720); g.globalAlpha = ovB;
    g.font = `900 300px ${MONO}`; g.fillStyle = COLORS.amber; g.fillText(String(cnt).padStart(CNT.pad || 1, "0"), 560, 470);
    g.font = `900 120px ${SANS}`; g.fillStyle = "#fff"; if (prog(t, CNT.a + 1 / FPS, CNT.a + 2 / FPS) > 0) g.fillText(CNT.unit || "", 790, 460);  // 单位晚 1 帧
    g.font = `700 56px ${SANS}`; g.fillStyle = COLORS.text; g.fillText(CNT.sub || "", 640, 590); g.globalAlpha = 1; }
  if (ps.k >= 0 && !ps.black && PINS.monitor_label) { g.fillStyle = "rgba(229,72,77,0.92)"; rr(g, 40, 40, 420, 96, 14); g.fill(); g.font = `700 56px ${SANS}`; g.fillStyle = "#fff"; g.fillText(fill(PINS.monitor_label, { n: ps.k + 1, t: CUTS[ps.k].toFixed(2) }), 250, 108); }
  if (end > 0) { // 落版板：一行命令（录屏原帧）/ 号召 / 许可药丸 / 出处汇总
    g.fillStyle = `rgba(8,10,26,${end})`; g.fillRect(0, 0, 1280, 720); g.globalAlpha = end * endFade;
    g.font = `700 40px ${SANS}`; g.fillStyle = COLORS.text; g.fillText(END.title || "", 640, 70);
    if (END.image && CARDS[END.image.card]) { const rc = CARDS[END.image.card]; const [ix, iy, iw, ih] = END.image.box || [90, 100, 1100, 393];
      if (rc.isPh) placeholder(g, ix, iy, iw, ih, "示意 · 随包版占位", "原位：录屏最后一帧", 60);
      else { const im = await recFrame(rc, Math.floor(END.image.rec_t * (rc.frames.fps || FPS)) + 1); if (im) { const [sx, sy, sw, sh] = END.image.crop || rc.crop || [0, 0, im.naturalWidth, im.naturalHeight]; g.drawImage(im, sx, sy, sw, sh, ix, iy, iw, ih); } }
      g.strokeStyle = "#3B4479"; g.lineWidth = 3; g.strokeRect(ix, iy, iw, ih); }
    g.font = `400 22px ${SANS}`; g.fillStyle = "#8C93BD"; g.fillText(END.caption || "", 640, 520);
    g.font = `700 50px ${SANS}`; g.fillStyle = COLORS.amber; g.fillText(END.cta || "", 640, 578);
    if (END.pill) { g.font = `700 32px ${SANS}`; const pw = Math.max(320, g.measureText(END.pill).width + 80); g.fillStyle = COLORS.a1; rr(g, 640 - pw / 2, 605, pw, 58, 29); g.fill(); g.fillStyle = "#fff"; g.fillText(END.pill, 640, 645); }
    g.font = `400 22px ${SANS}`; g.fillStyle = "#8C93BD"; g.fillText(PKG && END.credits_pack ? END.credits_pack : END.credits || "", 640, 700);
    g.globalAlpha = 1; }
  g.textAlign = "left"; monTex.needsUpdate = true;
}

// =====================================================================================
// 九、虚空背景与变色事件（1 帧跳色、停 7 帧、18 帧回落到略亮的深蓝）；字幕（中英双语卡拉 OK）
// =====================================================================================
const FLASH = C.void_flash != null ? T(C.void_flash) : null;
// 虚空画进 WebGL 背景贴图（不用 CSS 渐变垫在透明画布下面：那样合成时偶尔差 1 个色阶，乱序渲染 SHA256 对不上）
const [bgC, bgG] = mkCanvas(640, 360); const bgTex = new THREE.CanvasTexture(bgC); bgTex.colorSpace = THREE.SRGBColorSpace; scene.background = bgTex; let bgKey = "";
function bgAt(t) {
  let m = 0; const after = FLASH != null && t >= FLASH ? 1 : 0;
  if (after) { const f = (t - FLASH) * FPS; m = f < 1 + FR.flashHold ? 1 : f < 1 + FR.flashHold + FR.flashBack ? 1 - (f - 1 - FR.flashHold) / FR.flashBack : 0; }
  const base = after ? COLORS.voidAfter : COLORS.voidCenter, edge = after ? COLORS.voidEdgeAfter : COLORS.voidEdge;
  const c = base.map((v, i) => Math.round(lerp(v, COLORS.flash[i], m))), e = edge.map((v, i) => Math.round(lerp(v, COLORS.flash[i] * 0.35, m)));
  const key = c.join() + "|" + e.join(); if (key === bgKey) return; bgKey = key;
  const g = bgG, w = 640, h = 360, rx = 0.75 * w, ry = 0.85 * h, cx = w / 2, cy = 0.38 * h;   // 椭圆径向渐变：中心 50% 38%，半径 75% × 85%
  g.setTransform(1, 0, 0, 1, 0, 0); g.fillStyle = `rgb(${e})`; g.fillRect(0, 0, w, h);
  g.setTransform(rx, 0, 0, ry, cx, cy); const gr = g.createRadialGradient(0, 0, 0, 0, 0, 1); gr.addColorStop(0, `rgb(${c})`); gr.addColorStop(1, `rgb(${e})`);
  g.fillStyle = gr; g.fillRect(-cx / rx, -cy / ry, w / rx, h / ry); g.setTransform(1, 0, 0, 1, 0, 0); bgTex.needsUpdate = true;
}
// 字幕：显示文字按 TTS 词切成单元（num_map 把读法换成显示写法，如 "零点四" → "0.4"），当前词变黄
const NUM = C.num_map || {}; const PUN = new Set([..."，。：？！、；,.:?!;  "]);
function align(sub, words) {
  const units = []; let i = 0; const n = sub.length;
  for (const w of words) {
    const tok = (NUM[w.text] || w.text).replace(/\s/g, "");
    while (i < n && PUN.has(sub[i])) { if (units.length) units[units.length - 1].text += sub[i]; else units.push({ text: sub[i], t0: w.t0 }); i++; }
    let j = i, k = 0; while (j < n && k < tok.length) { if (sub[j] === " ") { j++; continue; } if (sub[j].toLowerCase() !== tok[k].toLowerCase()) break; j++; k++; }
    if (k < tok.length) return null;
    units.push({ text: sub.slice(i, j), t0: w.t0 }); i = j;
  }
  if (!units.length) return null; while (i < n) units[units.length - 1].text += sub[i++]; return units;
}
const SUBS = PH.map((p) => { let units = p.units || align(p.sub || "", p.words || []);
  if (!units) { console.log(`字幕对不上词时间（${p.id}），按字数均分；把读法写进 num_map 可修`); const chars = [...(p.sub || "")]; units = chars.map((ch, i) => ({ text: ch, t0: p.t0 + (p.t1 - p.t0) * i / Math.max(1, chars.length) })); }
  return { ...p, units }; });
const zh = document.getElementById("zh"), en = document.getElementById("en"); let subKey = "";
function subsAt(t) {
  const p = SUBS.find((q) => t >= q.t0 - 0.12 && t < q.t1 + 0.28); let key = "none", html = "", eng = "";
  if (p) { let cur = -1; p.units.forEach((u, i) => { if (t >= u.t0) cur = i; }); key = p.id + "|" + cur;
    const esc = (s) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;"); html = p.units.map((u, i) => (i === cur ? `<span class="hl">${esc(u.text)}</span>` : esc(u.text))).join(""); eng = p.en || ""; }
  if (key === subKey) return; subKey = key; zh.innerHTML = html; en.textContent = eng; zh.style.top = eng ? "897px" : "950px";
}

// =====================================================================================
// 十、每帧
// =====================================================================================
const tmpV = new THREE.Vector3();
function screenArea(mesh) { // 真实素材面在屏幕上的投影面积（素材占比实测用）
  if (!mesh.visible || (mesh.parent && !mesh.parent.visible)) return 0;
  const gm = mesh.geometry; gm.computeBoundingBox(); const b = gm.boundingBox; const pts = [];
  for (const [x, y] of [[b.min.x, b.min.y], [b.max.x, b.min.y], [b.max.x, b.max.y], [b.min.x, b.max.y]]) { tmpV.set(x, y, 0).applyMatrix4(mesh.matrixWorld).project(cam); pts.push([(tmpV.x + 1) * W / 2, (1 - tmpV.y) * H / 2, tmpV.z]); }
  if (pts.some((q) => q[2] > 1)) return 0;
  let a = 0; for (let i = 0; i < 4; i++) { const [x1, y1] = pts[i], [x2, y2] = pts[(i + 1) % 4]; a += x1 * y2 - x2 * y1; } a = Math.abs(a) / 2;
  const xs = pts.map((q) => q[0]), ys = pts.map((q) => q[1]); const bw = Math.max(...xs) - Math.min(...xs), bh = Math.max(...ys) - Math.min(...ys);
  const iw = Math.max(0, Math.min(W, Math.max(...xs)) - Math.max(0, Math.min(...xs))), ih = Math.max(0, Math.min(H, Math.max(...ys)) - Math.max(0, Math.min(...ys)));
  return (a * (bw * bh > 0 ? (iw * ih) / (bw * bh) : 0)) / (W * H);
}
const CHART_UP = CH ? (CH.poses || []).map(TT) : [];
window.renderAt = async (t) => {
  t = clamp(t, 0, DUR); bgAt(t); subsAt(t);
  // 先定镜头和拆台位置、刷新矩阵：后面朝镜头转的图钉旗 / 角色只看这一帧的状态（否则会吃到上一帧的镜头，乱序渲染不一致）
  const c = camAt(t); cam.position.copy(c.p); cam.lookAt(c.g); cam.updateMatrixWorld();
  const fall = TEAR != null ? eIn(prog(t, TEAR, TEAR + FR.teardown / FPS), 2) : 0; lower.position.set(0, -6 * fall, 3.0 * fall);  // 拆台：37 帧先慢后快
  scene.updateMatrixWorld(true);
  for (const card of Object.values(CARDS)) {
    cardPose(card, t);
    if (card.type === "recording") await drawRecording(card, t); else if (card.type === "doc") drawDoc(card, t); else if (card.type === "page") drawPage(card, t);
    if (card.back) { cardPose(card.back, t); const fl = T(card.flip_at); const flip = eIO(prog(t, fl, fl + FR.flip / FPS)); card.back.hinge.visible = card.hinge.visible && t >= fl && flip < 1; card.back.pivot.rotation.y = -flip * Math.PI; }
  }
  await drawMon(t);
  if (CH) { const rv = CH.reveal ? TT(CH.reveal) : [0, 0.01]; const reveal = eIO(prog(t, rv[0], rv[1])); const thrT = CH.threshold_at != null ? T(CH.threshold_at) : 1e9;
    const thr = eOut(prog(t, thrT, thrT + 6 / FPS)); const litT = CH.lit_at != null ? T(CH.lit_at) : thrT + 0.12; const lit = prog(t, litT, litT + 10 / FPS); drawSC(reveal, thr, lit);
    let k = 0; for (const [u, d] of CHART_UP) { if (t >= u) k = eOut(prog(t, u, u + FR.cardUp / FPS), 3); if (d != null && t >= d) k = 1 - eIn(prog(t, d, d + FR.cardDown / FPS), 2); }
    scHinge.visible = k > 0.001; scHinge.rotation.x = lerp(-Math.PI / 2, -0.22, k); }
  const ps = pinState(t); ph.position.x = tx(MONP(t, ps));
  let opened = 0;
  pins.forEach((p, i) => { const k = prog(t, pinAt(i), pinAt(i) + FR.pinDrop / FPS); p.grp.visible = t >= pinAt(i); p.grp.position.y = 3.2 * (1 - eIn(k, 2)); if (k >= 1) opened = i + 1; p.grp.updateMatrixWorld(true);
    p.flag.lookAt(cam.position.x, p.flag.getWorldPosition(tmpV).y, cam.position.z); });
  segs.forEach((s, i) => { s.m.position.x = tx(s.a) + s.w / 2 + Math.min(i, opened) * 0.07; });       // 图钉落地，片段在切点处分开
  let hi = 0, hx = 0; for (const h of HOPS) if (h.z === V1Z && t >= h.t + h.d && t < h.t + h.d + 0.35) { hi = 1 - (t - h.t - h.d) / 0.35; hx = h.x; }
  hiMat.opacity = 0.55 * hi; hiBox.position.set(hx, 0.05, V1Z); hiBox.visible = hi > 0;                   // 落到的片段同帧亮描边
  const k = kidPose(t); kid.position.set(k.x, k.y, k.z); if (k.z > 0.5) { kid.position.y += lower.position.y; kid.position.z += lower.position.z; }
  body.scale.set(k.sx, k.sy, k.sx);
  kid.rotation.y = Math.atan2(cam.position.x - kid.position.x, cam.position.z - kid.position.z) * 0.85;   // 始终朝镜头 ×0.85
  const blink = ((t + 0.7) % FR.blinkEvery) < FR.blinkFrames / FPS ? 0.15 : 1 - 0.45 * k.slump;
  body.children.forEach((o) => { if (o.name === "eye") o.scale.y = 0.075 * blink; if (o.name === "eyew") o.visible = blink > 0.5; });
  qs.forEach((s, i) => { s.visible = !!QS && t >= QS[0] + i * FR.question / FPS && t < QS[1]; s.position.set(-0.25 + i * 0.28, 0.95 + i * 0.12, 0); });
  dots.visible = !!DOTS && t >= DOTS[0] && t < DOTS[1];
  for (const card of Object.values(CARDS)) drawMags(card, t);
  const c0 = camAt(Math.max(0, t - 1 / FPS));                                                              // 甩镜模糊（按镜头角速度）
  const v = c.g.clone().sub(c.p).normalize().angleTo(c0.g.clone().sub(c0.p).normalize()) * 57.3 + c.p.distanceTo(c0.p) * 4;
  const inWhip = CAM.some((q, i) => q.e === "whip" && i > 0 && t > CAM[i - 1].t && t < q.t);
  canvas.style.filter = inWhip && v > 1.2 ? `blur(${Math.min(DESK.whipBlurMax, (v - 1.2) * 1.6).toFixed(2)}px)` : "none";
  renderer.render(scene, cam);
  const monA = screenArea(monMesh); const endOn = END && t >= END.a;
  const area = { footage: footPH || endOn ? 0 : monA, rec: 0, shot: 0, ph: footPH ? monA : 0 };
  for (const card of Object.values(CARDS)) { const a = screenArea(card.mesh) * (card.type === "recording" ? card.rec_w / card.cw : 1); if (card.isPh) area.ph += a; else if (card.type === "recording") area.rec += a; else area.shot += a; }
  if (endOn && END.image && CARDS[END.image.card] && !CARDS[END.image.card].isPh) area.rec += monA * 0.47;
  area.real = area.footage + area.rec + area.shot; window.lastAreas = area;
};
window.seek = window.renderAt;
window.material = () => window.lastAreas;
// 版面检查用（scripts/layout_check.mjs）：这一帧角色、图钉旗、字幕在画面上的外框
const lb3 = new THREE.Box3(), lbP = new THREE.Box3(), lbV = new THREE.Vector3();
function screenBox(obj) {   // 只算看得见的部件：藏起来的问号、气泡不算进外框
  lb3.makeEmpty(); obj.traverseVisible((o) => { if (!o.geometry) return; if (!o.geometry.boundingBox) o.geometry.computeBoundingBox(); lbP.copy(o.geometry.boundingBox).applyMatrix4(o.matrixWorld); lb3.union(lbP); });
  if (lb3.isEmpty()) return null; let x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;
  for (let i = 0; i < 8; i++) { lbV.set(i & 1 ? lb3.max.x : lb3.min.x, i & 2 ? lb3.max.y : lb3.min.y, i & 4 ? lb3.max.z : lb3.min.z).project(cam); if (lbV.z > 1) return null;
    const x = (lbV.x + 1) * W / 2, y = (1 - lbV.y) * H / 2; x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }
  return [x0, y0, x1, y1].map((v) => +v.toFixed(1));
}
window.layout = () => {
  const out = [], t = window.__layoutT === "build" ? 0 : Number(window.__layoutT) || 0;
  const landing = HOPS.some((h) => t >= h.t && t < h.t + h.d + 0.5);
  const kb = screenBox(kid); if (kb) out.push({ id: "角色", kind: "actor", box: kb, must_show: qs.some((s) => s.visible) || dots.visible || landing });
  pins.forEach((p, i) => { if (p.grp.visible && lower.visible !== false) { const b = screenBox(p.flag); if (b) out.push({ id: `图钉旗 ${i + 1}`, kind: "label", box: b }); } });
  for (const el of [zh, en]) if (el.textContent.trim()) { const rg = document.createRange(); rg.selectNodeContents(el); const r = rg.getBoundingClientRect(); out.push({ id: "字幕", kind: "caption", box: [r.left, r.top, r.right, r.bottom] }); }
  return out;
};
window.sceneInfo = { duration: DUR, fps: FPS, width: W, height: H, pkg: PKG, shots: SHOTS,
  marks: Object.fromEntries(Object.keys(MARKS).map((k) => [k, +T("$" + k).toFixed(3)])), pins: PINS ? CUTS.map((c, i) => ({ cut: c, land: +(pinAt(i) + FR.pinDrop / FPS).toFixed(3) })) : [] };
await window.renderAt(0);
window.ready = true;
