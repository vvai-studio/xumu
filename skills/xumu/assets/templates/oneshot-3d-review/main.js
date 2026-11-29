// 粉焰一镜评测（oneshot-3d-review）模板引擎。
// 来源：序幕样片《粉焰一镜评测 · faster-whisper》v4.3（2026-11-29 验收）的渲染代码；题目相关的文字、数字、时间、素材全部挪进 content.json。
// 结构（R3 能量曲线，是风格本身）：
//   冷开场一镜到底：时间轴地面 + 隐喻物体（墙）+ 截图卡 A → 甩镜到霓虹产品名 + 截图卡 B → 日期 → 彗星撞墙出裂缝 → 声明卡 → 样片小窗放大成全屏
//   闪切回顾（冷开场与样片交替）→ 白色产品名 → 霓虹 LET'S GO → 硬切
//   N 段真实样片全屏裸放（1–3 段），只挂分体 chip + 等宽计数
//   回到一镜到底：缩回卡片 → 目录卡推穿进第一章（排位表飞格）→ 回目录推穿进第二章（线框柱 + 大数字砸下）→ 拉远回到同一面墙，再撞一次
// Three.js 逐帧确定性：window.renderAt(t) 只由 t 决定。用法：index.html?content=<content.json 的地址>（render.mjs 会替你拼好）。
import * as THREE from "three";
import { CSS3DRenderer, CSS3DObject } from "three/addons/renderers/CSS3DRenderer.js";
import { EffectComposer } from "three/addons/postprocessing/EffectComposer.js";
import { RenderPass } from "three/addons/postprocessing/RenderPass.js";
import { UnrealBloomPass } from "three/addons/postprocessing/UnrealBloomPass.js";
import { OutputPass } from "three/addons/postprocessing/OutputPass.js";
import { Line2 } from "three/addons/lines/Line2.js";
import { LineGeometry } from "three/addons/lines/LineGeometry.js";
import { LineMaterial } from "three/addons/lines/LineMaterial.js";
import { LineSegments2 } from "three/addons/lines/LineSegments2.js";
import { LineSegmentsGeometry } from "three/addons/lines/LineSegmentsGeometry.js";
import { clamp, lerp, prog, E, rng } from "./lib.js";

// =====================================================================
// 1. 风格常量（风格本身，别为了新内容改；对应 style.json 字段见 README 第 4 节）
// =====================================================================
// spec.palette / brief.material：暖酒红近黑底、卡片底、粉色家族、线框粉、暗红填充、信息白、元数据灰、截图框
const C = { bg: "#0b0403", card: "#200a14", cardLine: "#69253a", pink: "#d92c65", pinkHi: "#f04d7f", neon: "#fd5f7b", hot: "#ff5187", wire: "#ad1c51", fill: "#461122", white: "#f4f3f5", grey: "#a6a4a5", box: "#e46166", dots: "#86405a" };
// 隐喻物体（墙）未受伤时的中性灰，受伤后被粉色“侵染”（brief.material）
const WALL_LOOK = { top: "#3f3f47", bottom: "#141418", brick: "#8d8d99", w: 1800, h: 820, d: 90, rows: 10, brickW: 180 };
// 排位表五档语义色（forbidden 里“第二强调色”的唯一例外）
const TIER_COLORS = ["#ff5187", "#b78a3b", "#8155e2", "#2e5092", "#55545a"];
const TIER_NAMES = ["夯", "顶级", "人上人", "NPC", "拉完了"];
// spec.fonts：思源黑体 900 标题；Bahnschrift 数字；Consolas 等宽标签
const FONT_STACK = '"Noto Sans SC", "Source Han Sans SC", "Source Han Sans CN", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", sans-serif';
// 数字体和等宽体只管 ASCII（unicode-range），中文一律直接走思源黑体那一串：
// 不这样做时，Bahnschrift 里没有的中文字会由系统临时挑后备字体，挑哪个取决于前面渲过哪些帧，乱序渲染就不逐像素一致
const NUM_FACES = ['local("Bahnschrift")', 'local("DIN Alternate")', 'local("DINAlternate-Bold")'];
const MONO_FACES = ['local("Consolas")', 'local("Cascadia Mono")', 'local("SF Mono")', 'local("Menlo")'];
{
  const st = document.createElement("style");
  st.textContent = `@font-face { font-family: "XNum"; src: ${NUM_FACES.join(", ")}; font-weight: 100 900; unicode-range: U+0020-007E; }
@font-face { font-family: "XMono"; src: ${MONO_FACES.join(", ")}; unicode-range: U+0020-007E; }`;
  document.head.appendChild(st);
}
const NUM_STACK = '"XNum", ' + FONT_STACK;
const MONO_STACK = '"XMono", ' + FONT_STACK;
// brief.type：字号
const TYPE = { title: 112, subtitle: 50 };
// brief.motion / brief.camera：帧数（30 fps 下量的）
const FR = {
  titleIn: 7, titleOut: 5,      // 标题 7 帧 ease-out 由糊到清上浮约 120 px、退场 5 帧
  popIn: 12, popOver: 0.08,     // 卡片 / 物体 11–14 帧 back-out 过冲 8%
  dropN: 11, dropOver: 0.12,    // 大数字砸下 11 帧、过冲 12%
  reframe: 32,                  // 重新取景 32 帧 ease-in-out（相机关键帧里用）
  whip: 20,                     // 甩镜 20 帧：2 帧冲刺 + 18 帧减速
  wallRise: 34,                 // 墙升起
  crackGrow: 21, crackGlow: 15, // 裂缝 21 帧生长 → 发光 15 帧
  cometLead: 12,                // 彗星 4–12 帧撞上
  winIn: 14, winGrow: 20,       // 样片小窗飞入、20 帧放大成全屏
  back: 20,                     // 最后一个样片 18–20 帧缩回卡片
  fly: 14,                      // 排位卡飞格 14 帧
  tocSel: 6, sheen: 4,          // 目录卡选中描边 6 帧、高光 4 帧
  push1: 14, push2: 16, cross: 12, land: 6, // 推穿：14 + 16 帧匀速推近 → 12 帧穿过白闪 → 6 帧解虚
  colGrow: 24,                  // 计数与柱高逐帧联动
  discType: 2.6,                // 声明卡逐字 2.6 帧/字
};
const BLOOM = { strength: 1.0, radius: 0.55, threshold: 0.16 };   // UnrealBloom 霓虹辉光
const CAM_FOV = 40;
const SHAKE = { amp: 10, frames: 8 };   // 落地震（forbidden 里“镜头抖动”的唯一例外）

// 把常量写进 index.html 用的 CSS 变量
{
  const r = document.documentElement.style, set = (k, v) => r.setProperty(k, v);
  set("--bg", C.bg); set("--pink", C.pink); set("--hot", C.hot); set("--white", C.white);
  set("--font", FONT_STACK); set("--num", NUM_STACK); set("--mono", MONO_STACK);
  set("--title-size", TYPE.title + "px"); set("--sub-size", TYPE.subtitle + "px");
}

// =====================================================================
// 2. 读内容
// =====================================================================
const CONTENT_URL = new URL(new URLSearchParams(location.search).get("content") || "example/content.json", location.href);
const content = await (await fetch(CONTENT_URL)).json();
const media = (p) => new URL(p, CONTENT_URL).href;
const META = { fps: 30, size: [1920, 1080], ...(content.meta || {}) };
const FPS = META.fps, F = 1 / FPS;
await document.fonts.ready;

// 时间写法：数字（秒），或口播锚点 "@词"、"@词#2"、"@词:end"、"@词-0.1"（查 content.words，逐字逐词都行）
const WORDS = (content.words || []).map((w) => ({ w: String(w.w ?? w.ch ?? w.text), t0: w.t0, t1: w.t1 }));
const TEXT = WORDS.map((w) => w.w).join("");
const CH2W = []; WORDS.forEach((w, i) => { for (let k = 0; k < w.w.length; k++) CH2W.push(i); });
function tm(v, dflt) {
  if (v == null) return dflt;
  if (typeof v === "number") return v;
  const m = /^@(.+?)(?:#(\d+))?(?::(start|end))?([+-]\d*\.?\d+)?$/.exec(String(v).trim());
  if (!m) throw new Error("时间写法不对：" + v);
  const [, word, n = "1", edge = "start", off = "0"] = m;
  let i = -1; for (let k = 0; k < Number(n); k++) { i = TEXT.indexOf(word, i + 1); if (i < 0) break; }
  if (i < 0) throw new Error("口播里找不到锚点：" + v);
  return (edge === "end" ? WORDS[CH2W[i + word.length - 1]].t1 : WORDS[CH2W[i]].t0) + Number(off);
}
const need = (o, k) => { if (o[k] == null) throw new Error("content.times 缺少 " + k); return tm(o[k]); };
const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;");

const easeWhip = (k) => 1 - Math.pow(1 - k, 5);
const lin = (k) => k;
const sm = (k) => k * k * (3 - 2 * k);
const backOut = (k, over = FR.popOver) => { if (k <= 0) return 0; if (k >= 1) return 1; const s = over * 9.5; return 1 + (s + 1) * Math.pow(k - 1, 3) + s * Math.pow(k - 1, 2); };

// =====================================================================
// 3. 渲染器
// =====================================================================
const R = new THREE.WebGLRenderer({ canvas: document.getElementById("gl"), antialias: false, preserveDrawingBuffer: true });
R.setPixelRatio(1); R.setSize(1920, 1080, false); R.outputColorSpace = THREE.SRGBColorSpace;
const scene = new THREE.Scene(); scene.background = new THREE.Color(C.bg); scene.fog = new THREE.Fog(C.bg, 3000, 11000);
const cssScene = new THREE.Scene();
const cam = new THREE.PerspectiveCamera(CAM_FOV, 16 / 9, 5, 40000);
const comp = new EffectComposer(R, new THREE.WebGLRenderTarget(1920, 1080, { samples: 4, type: THREE.HalfFloatType }));
comp.addPass(new RenderPass(scene, cam));
comp.addPass(new UnrealBloomPass(new THREE.Vector2(1920, 1080), BLOOM.strength, BLOOM.radius, BLOOM.threshold)); comp.addPass(new OutputPass());
const cssR = new CSS3DRenderer(); cssR.setSize(1920, 1080); document.getElementById("css").appendChild(cssR.domElement);
const RES = new THREE.Vector2(1920, 1080);
const lm = (color, width, opts = {}) => new LineMaterial({ color, linewidth: width, resolution: RES, transparent: true, depthWrite: false, ...opts });

const hud = document.getElementById("hud"), titleEl = document.getElementById("title"), subsEl = document.getElementById("subs");
const w3 = document.getElementById("w3"), mbg = document.getElementById("mbg"), flashEl = document.getElementById("flash"), darkEl = document.getElementById("dark");
const win = document.getElementById("win"), winInner = win.querySelector(".inner"), smImg = document.getElementById("smimg"), fx = document.getElementById("fx").getContext("2d");
const div = (cls, html, parent = hud, style = "") => { const e = document.createElement("div"); if (cls) e.className = cls; e.innerHTML = html ?? ""; if (style) e.style.cssText = style; parent.appendChild(e); return e; };
function css3(html, cls, x, y, z, ry = 0) { const e = div(cls, html, document.body); e.remove(); const o = new CSS3DObject(e); o.position.set(x, y, z); o.rotation.y = ry; cssScene.add(o); return o; }
function setO(o, op) { o.element.style.opacity = op; o.visible = op > 0.002; }

// =====================================================================
// 4. 时间表（content.times）
// =====================================================================
const TM = content.times || {};
const T = {};
for (const k of ["wallUp", "hit", "shotA", "price", "whip0", "product", "shotB", "date", "disc", "discTx", "discOut", "winIn", "winGrow", "recap", "name", "gong", "smp", "back", "tocA", "selA", "toc", "sel", "colA", "ghostB", "drop", "end", "wall2", "comet2"]) T[k] = need(TM, k);
T.tlDraw = tm(TM.tlDraw, 0); T.tocUpA = tm(TM.tocUpA, T.tocA + 0.25);
T.shotAOut = tm(TM.shotAOut, T.price + 0.1); T.shotBOut = tm(TM.shotBOut, T.date - 0.05); T.chipV = T.product + 10 * F;
T.comet = T.hit - FR.cometLead * F; T.backEnd = T.back + FR.back * F;
T.whip1 = T.whip0 + FR.whip * F; T.push = T.sel + 0.25; T.cross = T.push + (FR.push1 + FR.push2) * F; T.land = T.cross + FR.cross * F;
T.pushA = T.selA + 0.25; T.crossA = T.pushA + (FR.push1 + FR.push2) * F; T.landA = T.crossA + FR.cross * F; T.tierUp = T.landA + 0.1;
T.hitDrop = T.drop + 7 * F; T.hit2 = T.comet2 + 5 * F; T.shotA2 = T.colA + 14 * F; T.shotA2Out = tm(TM.shotA2Out, T.colA + 1.5);
const DURATION = tm(META.duration, T.end + 2);

// =====================================================================
// 5. 真实素材槽：样片（帧序列）与截图卡
// =====================================================================
const SAMPLES = (content.samples || []).slice(0, 3);
if (!SAMPLES.length) throw new Error("content.samples 至少要一段样片");
const NS = SAMPLES.length;
SAMPLES.forEach((s) => { s.count = s.count || 1; s.start = s.start_number ?? 1; });
const recSrc = (i, f) => { const s = SAMPLES[i]; const n = s.start + clamp(Math.round(f) - 1, 0, s.count - 1); return media(s.frames.replace(/%0(\d)d/, (_, w) => String(n).padStart(+w, "0"))); };
const imgCache = new Map();
async function loadImg(src) { if (!imgCache.has(src)) { const im = new Image(); im.src = src; imgCache.set(src, im.decode().then(() => im)); } return imgCache.get(src); }
for (let i = 0; i < NS; i++) for (let f = 1; f <= SAMPLES[i].count; f++) loadImg(recSrc(i, f));
await Promise.all([...imgCache.values()]);
// 截图卡：原图只裁不改字；荧光笔条按原图坐标（百分比）放。src 为 null 时画“示意”斜纹占位（第三方截图不随包）
const SHOTS = content.shots || {};
function shotHTML(sh, w) {
  if (!sh) return "";
  const ar = sh.aspect || 0.4, fs = w < 1100 ? 21 : 26;
  if (!sh.src) return `<div class="shot" style="width:${w}px"><div class="ph" style="height:${Math.round(w * ar)}px"><span class="mono">示意 · 占位</span><span>${esc(sh.placeholder || "")}</span></div><div class="src" style="font-size:${fs}px"><b>示意</b>${esc(sh.source || "")}</div></div>`;
  const hl = sh.highlight;
  return `<div class="shot" style="width:${w}px"><div style="position:relative"><img src="${media(sh.src)}">${hl ? `<div class="hl" style="left:${hl[0]}%;top:${hl[1]}%;width:${hl[2]}%;height:${hl[3]}%;transform:scaleX(0)"></div>` : ""}</div><div class="src" style="font-size:${fs}px"><b>${esc(sh.badge || "截图")}</b>${esc(sh.source || "")}</div></div>`;
}
for (const sh of Object.values(SHOTS)) if (sh && sh.src) await loadImg(media(sh.src));

// =====================================================================
// 6. 3D 世界
// =====================================================================
// ---------- 点阵地面（45 格距） ----------
{
  const pts = []; for (let x = -4200; x <= 9000; x += 45) for (let z = -4200; z <= 3200; z += 45) pts.push(x, 0, z);
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(pts, 3));
  scene.add(new THREE.Points(g, new THREE.PointsMaterial({ color: C.dots, size: 3.6, sizeAttenuation: true, transparent: true, opacity: 0.85 })));
}
const dotTex = (() => { const cv = document.createElement("canvas"); cv.width = cv.height = 64; const x = cv.getContext("2d"); const g = x.createRadialGradient(32, 32, 0, 32, 32, 32); g.addColorStop(0, "#fff"); g.addColorStop(0.3, "rgba(255,200,215,.8)"); g.addColorStop(1, "rgba(255,81,135,0)"); x.fillStyle = g; x.fillRect(0, 0, 64, 64); return new THREE.CanvasTexture(x.canvas); })();
const glowSprite = (s, color = "#ffffff") => { const sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: dotTex, color, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, fog: false })); sp.scale.set(s, s, 1); scene.add(sp); return sp; };
const infTex = (() => { const cv = document.createElement("canvas"); cv.width = cv.height = 256; const x = cv.getContext("2d"); const g = x.createRadialGradient(128, 128, 0, 128, 128, 128);
  g.addColorStop(0, "rgba(217,44,101,.62)"); g.addColorStop(0.45, "rgba(150,26,70,.5)"); g.addColorStop(0.75, "rgba(70,17,34,.42)"); g.addColorStop(1, "rgba(70,17,34,0)"); x.fillStyle = g; x.fillRect(0, 0, 256, 256); return new THREE.CanvasTexture(x.canvas); })();

// ---------- 隐喻物体：一面会受伤的墙（开场与结尾是同一面墙） ----------
const WALL = WALL_LOOK;
const brickMat = lm(WALL.brick, 1.4, { opacity: 0.55 });
const edgeMat = lm(C.grey, 1.8, { opacity: 0.7 });
const wallBodyMat = new THREE.MeshBasicMaterial({ vertexColors: true, transparent: true, opacity: 0.94 });
function buildWall() {
  const grp = new THREE.Group(); scene.add(grp);
  const g = new THREE.BoxGeometry(WALL.w, WALL.h, WALL.d); g.translate(0, WALL.h / 2, 0);
  const p = g.attributes.position, col = []; const top = new THREE.Color(WALL.top), bot = new THREE.Color(WALL.bottom), c = new THREE.Color();
  for (let i = 0; i < p.count; i++) { c.copy(bot).lerp(top, p.getY(i) / WALL.h); col.push(c.r, c.g, c.b); }
  g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3)); grp.add(new THREE.Mesh(g, wallBodyMat));
  const seg = []; const fz = WALL.d / 2 + 1, rows = WALL.rows, rh = WALL.h / rows, bw = WALL.brickW;
  for (let r = 1; r < rows; r++) seg.push(-WALL.w / 2, r * rh, fz, WALL.w / 2, r * rh, fz);
  for (let r = 0; r < rows; r++) for (let x = -WALL.w / 2 + (r % 2 ? bw / 2 : bw); x < WALL.w / 2; x += bw) seg.push(x, r * rh + 3, fz, x, (r + 1) * rh - 3, fz);
  const bg = new LineSegmentsGeometry(); bg.setPositions(seg); grp.add(new LineSegments2(bg, brickMat));
  const e = new LineSegmentsGeometry(); const hw = WALL.w / 2, hd = WALL.d / 2, H = WALL.h;
  e.setPositions([-hw, H, hd, hw, H, hd, -hw, H, -hd, hw, H, -hd, -hw, H, hd, -hw, H, -hd, hw, H, hd, hw, H, -hd, -hw, 0, hd, -hw, H, hd, hw, 0, hd, hw, H, hd]);
  grp.add(new LineSegments2(e, edgeMat));
  return grp;
}
function crackPts(seed, dir, len, sx, sy, z, jag) {
  const r = rng(seed), pts = [sx, sy, z]; let x = sx, y = sy; const n = 12;
  for (let i = 1; i <= n; i++) { y += dir * len / n; x += (r() - 0.5) * jag * 0.55 + dir * 3; pts.push(x, y, z); }
  return pts;
}
function makeCracks(grp, ix, iy, specs) {
  const z = WALL.d / 2 + 2; const out = [];
  for (const [seed, dir, len, w, ox, oy, delay] of specs) {
    const g = new LineGeometry(); g.setPositions(crackPts(seed, dir, len, ix + ox, iy + oy, z, 22 * w));
    const glow = new Line2(g, lm(C.hot, 18 * w, { opacity: 0.5 })), core = new Line2(g, lm("#ffe0ea", 7 * w));
    grp.add(glow); grp.add(core); out.push({ g, glow, core, n: 12, delay, w });
  }
  const inf = new THREE.Mesh(new THREE.PlaneGeometry(520, 520), new THREE.MeshBasicMaterial({ map: infTex, transparent: true, depthWrite: false }));
  inf.position.set(ix, iy, WALL.d / 2 + 1.5); grp.add(inf);
  return { list: out, inf };
}
function updCracks(cr, t, tHit, on, infMax = 1, infK = 1) {
  cr.list.forEach((c) => {
    const k = prog(t, tHit + c.delay, FR.crackGrow * F); const n = Math.floor(c.n * k); c.glow.visible = c.core.visible = on && n > 0;
    c.g.instanceCount = Math.max(1, n); const gk = sm(prog(t, tHit + c.delay + FR.crackGrow * F, FR.crackGlow * F));
    c.glow.material.opacity = 0.35 + 0.45 * gk; c.glow.material.linewidth = (14 + 8 * gk) * c.w; c.core.material.linewidth = (6 + 3 * gk) * c.w;
  });
  const ki = sm(prog(t, tHit + 4 * F, 1.4)); cr.inf.visible = on && ki > 0.01; cr.inf.scale.setScalar(Math.max(0.01, ki * infMax)); cr.inf.material.opacity = infK * Math.min(1, ki * 1.4);
}

// ---------- 区域 A：时间轴 + 墙 ----------
const TLC = content.timeline || {};
const TL_Z = 40, MX = (i) => -1900 + i * 390;          // i：时间轴刻度序号（0 起）
const LABELS = (TLC.labels || []).slice(0, 12);
const XMARK = MX(TLC.marker ?? Math.max(0, LABELS.length - 1)); // 今天 / 发布日在时间轴上的位置（可以是小数）
const tlPts = []; const TLN = 160; for (let i = 0; i <= TLN; i++) tlPts.push(lerp(-2050, 2700, i / TLN), 2, TL_Z);
const tlGeo = new LineGeometry(); tlGeo.setPositions(tlPts);
const tl = new Line2(tlGeo, lm(C.hot, 3.2)); scene.add(tl);
const tlGlow = new Line2(tlGeo, lm(C.pink, 9, { opacity: 0.35 })); scene.add(tlGlow);
const months = [], nodes = [];
LABELS.forEach((s, i) => {
  months.push(css3(esc(s), "month", MX(i), -60, TL_Z + 40));
  const n = glowSprite(46, C.hot); n.position.set(MX(i), 4, TL_Z); nodes.push(n);
});
const nodeMark = glowSprite(90, "#ffffff"); nodeMark.position.set(XMARK, 6, TL_Z);
const WX = -200, WZ = -250;
const wall = buildWall(); wall.position.set(WX, 0, WZ);
const IMP = { x: 620, y: 470 };
const IMPACT = new THREE.Vector3(WX + IMP.x, IMP.y, WZ + WALL.d / 2 + 2);
const cracks1 = makeCracks(wall, IMP.x, IMP.y, [[3, 1, WALL.h - IMP.y, 1, 0, 0, 0], [5, -1, IMP.y, 1, 0, 0, 0], [9, 1, 200, 0.55, 30, 150, 0.25], [12, -1, 170, 0.55, -40, -130, 0.3], [17, 1, 130, 0.5, -60, 70, 0.4]]);
const shotA = css3(shotHTML(SHOTS.a, 1300), "", -1420, 1020, 900);
const WT = content.wall || {};
const priceHTML = `<div class="num" style="font-size:250px;font-weight:700;color:${C.pinkHi};text-shadow:0 0 24px rgba(240,77,127,.7);position:relative">${esc(WT.big)}<span style="font-size:110px;color:${C.white};margin-left:22px">${esc(WT.unit)}</span><div class="strike" style="position:absolute;left:-10px;right:20px;top:52%;height:12px;background:${C.white};box-shadow:0 0 18px ${C.hot};transform-origin:0 50%;transform:scaleX(0)"></div></div>${WT.note ? `<div class="mono" style="margin-top:6px;font-size:32px;letter-spacing:.1em;color:#cfc6ca">${esc(WT.note)}</div>` : ""}`;
const price = css3(priceHTML, "label3d", WX - 120, 430, WZ + WALL.d / 2 + 4);
const DT = TLC.date || {};
const bigDate = css3(`<div class="num" style="font-size:250px;font-weight:700;color:#fff;letter-spacing:4px;text-shadow:0 0 30px rgba(255,255,255,.35)">${esc(DT.left)}<span style="color:${C.hot};text-shadow:0 0 30px ${C.hot}">${esc(DT.sep ?? "·")}</span>${esc(DT.right)}</div>${DT.sub ? `<div class="mono" style="text-align:center;font-size:34px;letter-spacing:.4em;color:#cfc6ca;margin-top:-10px">${esc(DT.sub)}</div>` : ""}`, "label3d", XMARK, 330, TL_Z - 40);
const PR = content.product || {};
const prodName = css3(`<div style="font-size:124px;font-weight:900;letter-spacing:4px;color:${C.neon};transform:scaleX(1.12);text-shadow:0 0 18px ${C.neon},0 0 50px ${C.pink},0 0 110px ${C.pink}">${esc(PR.name)}</div>`, "label3d", XMARK - 260, 660, TL_Z - 60);
const prodChip = css3(`<div style="display:inline-flex;border:2px solid ${C.pink};border-radius:10px;overflow:hidden;font-size:40px;font-weight:700"><span style="background:${C.pink};padding:4px 18px">${esc((PR.chip || [])[0])}</span><span style="background:#120508;padding:4px 18px" class="num">${esc((PR.chip || [])[1])}</span></div>`, "label3d", XMARK - 260, 860, TL_Z - 60);
const shotB = css3(shotHTML(SHOTS.b, 1420), "", XMARK - 330, 600, TL_Z + 760);
function makeComet() {
  const head = glowSprite(120, "#ffffff"), core = glowSprite(46, "#ffffff");
  const geo = new LineGeometry(); const N = 24; geo.setPositions(new Array((N + 1) * 3).fill(0)); geo.setColors(new Array((N + 1) * 3).fill(1));
  const trail = new Line2(geo, lm("#ffffff", 5, { vertexColors: true })); scene.add(trail);
  return { head, core, geo, trail, N };
}
function bez(P0, PC, P1, k) { return P0.clone().multiplyScalar((1 - k) ** 2).add(PC.clone().multiplyScalar(2 * k * (1 - k))).add(P1.clone().multiplyScalar(k * k)); }
function updComet(cm, t, t0, t1, P0, PC, P1) {
  const on = t >= t0 && t < t1; cm.head.visible = cm.core.visible = cm.trail.visible = on; if (!on) return;
  const k = prog(t, t0, t1 - t0), e = E.inCubic(k) * 0.4 + k * 0.6; const p = bez(P0, PC, P1, e); cm.head.position.copy(p); cm.core.position.copy(p);
  const ps = [], cs = []; for (let i = 0; i <= cm.N; i++) { const q = bez(P0, PC, P1, Math.max(0, e - i * 0.03)); ps.push(q.x, q.y, q.z); const a = 1 - i / cm.N; cs.push(a, 0.35 * a, 0.55 * a); }
  cm.geo.setPositions(ps); cm.geo.setColors(cs);
}
const comet1 = makeComet();
const C1P0 = new THREE.Vector3(XMARK, 10, TL_Z), C1PC = new THREE.Vector3((XMARK + IMPACT.x) / 2, 900, 150);

// ---------- 区域 B：排位表 ----------
const BX = 6000, TIER_Z = -150;
const RK = content.ranking || {};
const tierNames = RK.tiers || TIER_NAMES;
const tier = css3(tierNames.map((n, i) => `<div class="row"><div class="lab" style="background:${TIER_COLORS[i]}">${esc(n)}</div><div class="slots"></div></div>`).join(""), "tier", BX, 430, TIER_Z);
const tierTitle = css3(`<div style="font-size:84px;font-weight:900;letter-spacing:3px;white-space:nowrap">${esc(RK.title)}<span style="color:${C.pink}">${esc(RK.accent)}</span></div>${RK.sub ? `<div class="mono" style="margin-top:8px;font-size:30px;letter-spacing:.12em;color:${C.grey};text-align:center">${esc(RK.sub)}</div>` : ""}`, "label3d", BX, 940, TIER_Z);
const ROW_Y = (i) => 430 + 400 - 20 - (i + 0.5) * ((800 - 40 - 48) / 5) - i * 12;
const SCARDS = SAMPLES.map((s, i) => css3(`<img src="${recSrc(i, s.count)}"><div class="lb">0${i + 1} ${esc(s.name)}</div>${s.result ? `<div class="num" style="position:absolute;right:12px;bottom:10px;padding:0 12px;border-radius:6px;background:rgba(13,3,6,.85);font-size:64px;font-weight:700;color:#fff">${esc(s.result)}</div>` : ""}`, "scard", BX, 940, 60));
// 缩回后：最后一段在中间，其余从两侧飞来；排队区在右侧
const ROW0 = SAMPLES.map((_, i) => (i === NS - 1 ? BX : BX + (i === 0 ? -560 : 560)));
const QUEUE = SAMPLES.map((_, i) => [BX + 860, 640 - 190 * i]);
const SLOT = SAMPLES.map((s) => [clamp(s.tier ?? 0, 0, 4), BX - 350]);
const T_FLY = SAMPLES.map((s) => tm(s.fly_at));
const ROWLAB = SAMPLES.map((s, i) => { const st = s.stats || {};
  return css3(`<div class="num" style="font-size:86px;font-weight:700;color:#fff;text-shadow:0 0 18px rgba(255,81,135,.5)">${esc(st.main)}<span style="font-size:44px;color:${C.grey};margin-left:22px">${esc(st.main_label)}</span>${st.second ? `<span style="font-size:58px;color:${C.hot};margin-left:40px">${esc(st.second)}</span><span style="font-size:44px;color:${C.grey};margin-left:14px">${esc(st.second_label)}</span>` : ""}${st.note ? `<span class="mono" style="font-size:32px;color:${C.grey};margin-left:24px">${esc(st.note)}</span>` : ""}</div>`, "label3d", BX + 330, ROW_Y(SLOT[i][0]), TIER_Z + 12); });
// 飞格顺序：按 fly_at 排序后，镜头依次推到各行
const FLY_ORDER = SAMPLES.map((_, i) => i).sort((a, b) => T_FLY[a] - T_FLY[b]);

// ---------- 区域 C：目录卡（两章：第一章排位、第二章线框柱） ----------
const CZ = -2600, CX = [BX - 360, BX + 360];
const toc = (content.toc || ["第一章", "第二章"]).slice(0, 2).map((s, i) => { const o = css3(`<span>${esc(s)}</span><div class="sheen" style="left:-200px"></div>`, "toc", 0, 420, CZ); o.position.x = CX[i]; return o; });
const tocLights = CX.map((x) => { const s = glowSprite(60, C.hot); s.position.set(x, 10, CZ); return s; });

// ---------- 区域 D：线框柱 + 大数字砸下 ----------
const DX = 12000;
{
  const seg = []; for (let k = -20; k <= 15; k++) { seg.push(DX - 2400, 0, k * 120, DX + 2400, 0, k * 120); }
  for (let k = -20; k <= 20; k++) seg.push(DX + k * 120, 0, -2400, DX + k * 120, 0, 1800);
  const g = new THREE.BufferGeometry(); g.setAttribute("position", new THREE.Float32BufferAttribute(seg, 3));
  scene.add(new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: C.wire, transparent: true, opacity: 0.42 })));
}
function column(x, wdt) {
  const grp = new THREE.Group(); grp.position.set(x, 0, 0); scene.add(grp);
  const fill = new THREE.Mesh(new THREE.BoxGeometry(wdt, 1, wdt).translate(0, 0.5, 0), new THREE.MeshBasicMaterial({ color: C.fill, transparent: true, opacity: 0.55, depthWrite: false }));
  grp.add(fill); const edges = new LineSegments2(new LineSegmentsGeometry(), lm(C.hot, 2.4)); grp.add(edges);
  const top = glowSprite(70, "#ffd6e2"); return { grp, fill, edges, top, wdt, x };
}
function setColumn(c, h, op = 1, dashed = false, solidK = 1) {
  h = Math.max(h, 0.001); const w = c.wdt / 2, seg = [];
  const ring = (y) => { for (const [a, b] of [[[-w, -w], [w, -w]], [[w, -w], [w, w]], [[w, w], [-w, w]], [[-w, w], [-w, -w]]]) seg.push(a[0], y, a[1], b[0], y, b[1]); };
  ring(0); for (let y = 60; y < h; y += 60) ring(y); ring(h);
  for (const [sx, sz] of [[-w, -w], [w, -w], [w, w], [-w, w]]) { if (!dashed) seg.push(sx, 0, sz, sx, h, sz); else for (let y = 0; y < h; y += 30) seg.push(sx, y, sz, sx, Math.min(h, y + 15), sz); }
  c.edges.geometry.dispose(); c.edges.geometry = new LineSegmentsGeometry().setPositions(seg);
  c.edges.material.opacity = op; c.fill.scale.y = h; c.fill.material.opacity = 0.55 * op * (dashed ? 0.3 : lerp(0.3, 1, solidK));
  c.top.position.set(c.x, h + 4, w); c.top.material.opacity = op * 0.9; c.grp.visible = op > 0.002; c.top.visible = op > 0.002;
}
const CO = content.compare || {}, CA = CO.a || {}, CB = CO.b || {};
const XA = DX + 80, XB = DX + 640;
const colA = column(XA, 300), colB = column(XB, 300);
const H_A = CA.height || 760;
const labA = css3(`<div style="font-size:40px;color:${C.grey}">${esc(CA.label)}</div><div class="num v" style="font-size:150px;font-weight:700;color:#fff;text-shadow:0 0 24px rgba(255,255,255,.35)"></div>${CA.formula ? `<div class="mono" style="font-size:26px;letter-spacing:.1em;color:${C.grey}">${esc(CA.formula)}</div>` : ""}`, "colLab", XA, 0, 0);
const labAv = labA.element.querySelector(".v");
const fmtA = (k) => `${CA.prefix ?? ""}${(Number(CA.value || 0) * k).toFixed(CA.decimals ?? 0)}${CA.suffix ?? ""}`;
const labB = css3(`<div style="font-size:40px;color:${C.grey}">${esc(CB.label)}</div>`, "colLab", XB, 120, 0);
const dropB = css3(`<div class="num" style="font-size:400px;font-weight:700;line-height:1;color:#fff;text-shadow:0 0 26px ${C.hot},0 0 60px ${C.pink}">${esc(CB.drop)}</div>${CB.drop_sub ? `<div class="mono" style="margin-top:18px;font-size:34px;letter-spacing:.25em;color:#c9c1c4">${esc(CB.drop_sub)}</div>` : ""}`, "colLab", XB + 160, 400, 0);
const shotA2 = css3(shotHTML(SHOTS.a, 1000), "", XA - 600, 540, 120);   // 第二章再挂一次截图 A（数字的出处）
// 结尾：同一面墙在第二章后方升起，再撞一次，墙上的数字被划掉
const W2 = { x: DX + 2350, z: -2100, s: 1.6 };
const wall2 = buildWall(); wall2.position.set(W2.x, 0, W2.z); wall2.scale.set(W2.s, W2.s, W2.s);
const cracks2old = makeCracks(wall2, IMP.x, IMP.y, [[3, 1, WALL.h - IMP.y, 1, 0, 0, 0], [5, -1, IMP.y, 1, 0, 0, 0], [9, 1, 200, 0.55, 30, 150, 0], [12, -1, 170, 0.55, -40, -130, 0], [17, 1, 130, 0.5, -60, 70, 0]]);
const IMP2 = { x: 330, y: 660 };
const cracks2 = makeCracks(wall2, IMP2.x, IMP2.y, [[23, 1, WALL.h - IMP2.y, 1, 0, 0, 0], [29, -1, IMP2.y - 40, 1, 0, 0, 0], [31, 1, 120, 0.55, 40, 60, 0.2], [37, -1, 160, 0.55, 60, -90, 0.25]]);
const IMPACT2 = new THREE.Vector3(W2.x + IMP2.x * W2.s, IMP2.y * W2.s, W2.z + (WALL.d / 2 + 2) * W2.s);
const price2 = css3(priceHTML, "label3d", W2.x - 120 * W2.s, 430 * W2.s, W2.z + (WALL.d / 2 + 4) * W2.s); price2.scale.setScalar(W2.s);
const comet2 = makeComet();

// =====================================================================
// 7. HUD：声明卡、样片窗、产品名、LET'S GO、样片 chip
// =====================================================================
const DC = content.disclaimer || {};
const disc = div("abs", `<div class="mono lbl" style="position:absolute;left:110px;top:92px;font-size:32px;letter-spacing:.5em;color:#bdb3b8">${esc(DC.label || "DISCLAIMER · 声明")}</div>
  <div class="ln" style="position:absolute;left:110px;top:160px;height:3px;width:1180px;background:linear-gradient(90deg, rgba(217,44,101,.2), ${C.hot} 35%, ${C.hot} 65%, rgba(217,44,101,.15));box-shadow:0 0 10px ${C.pink};transform-origin:0 0"></div>
  <div class="tx" style="position:absolute;left:104px;top:220px;font-size:118px;font-weight:900;letter-spacing:4px;white-space:nowrap"></div>
  <div class="mono sub" style="position:absolute;left:110px;top:380px;font-size:32px;letter-spacing:.3em;color:#bdb3b8;white-space:nowrap">${esc(DC.sub)}</div>`,
  hud, "left:240px;top:250px;width:1400px;height:470px;border-radius:24px;background:rgba(32,10,22,.74);border:1.5px solid rgba(255,255,255,.13);box-shadow:0 30px 80px rgba(0,0,0,.5);opacity:0");
const discTx = disc.querySelector(".tx"), discLn = disc.querySelector(".ln"), discLbl = disc.querySelector(".lbl"), discSub = disc.querySelector(".sub");
const winCap = div("abs mono", esc(content.window_caption || ""), win, `left:22px;top:16px;font-size:30px;letter-spacing:.2em;color:rgba(255,255,255,.85);text-shadow:0 1px 4px #000;z-index:2`);
const gongName = div("abs", `<div class="mono" style="font-size:34px;letter-spacing:.45em;color:${C.hot};text-align:center">${esc(PR.kicker)}</div><div style="font-size:176px;font-weight:900;color:#fff;letter-spacing:6px;transform:scaleX(1.1);text-align:center;line-height:1.15;text-shadow:0 0 30px rgba(255,255,255,.25)">${esc(PR.name)}</div>`, hud, "left:0;right:0;top:360px;opacity:0");
const gong = div("abs", `<div style="font-size:200px;font-weight:900;letter-spacing:14px;color:${C.neon};text-align:center;transform:scaleX(1.2);text-shadow:0 0 14px ${C.neon},0 0 46px ${C.pink},0 0 120px ${C.pink}">${esc(content.gong || "LET'S GO")}</div>`, hud, "left:0;right:0;top:400px;opacity:0");
const chip = div("abs", "", hud, "left:118px;top:96px;opacity:0");
const chipHTML = (i, live) => { const s = SAMPLES[i], c = s.chip || ["", s.name];
  const rate = live || !s.speed || s.speed === 1 ? "实时" : s.speed + "× 加速";
  return `<div style="display:inline-flex;border:2px solid ${C.pink};border-radius:10px;overflow:hidden;font-size:46px;font-weight:500;line-height:68px;box-shadow:0 4px 18px rgba(0,0,0,.45)"><span style="background:${C.pink};padding:0 20px">${esc(c[0])}</span><span style="background:#0d0306;padding:0 20px" class="num">${esc(c[1])}</span></div><div class="mono" style="margin-top:12px;font-size:30px;letter-spacing:.12em;color:${C.grey};text-shadow:0 1px 5px rgba(0,0,0,.95),0 0 2px #000;white-space:nowrap">${esc(s.counter || `0${i + 1} / 0${NS}`)} · <span style="color:${live ? C.grey : "#e9dfe3"}">${rate}</span></div>`; };

// =====================================================================
// 8. 字幕、标题、闪切回顾
// =====================================================================
const SMP_T0 = SAMPLES.map((s, i) => tm(s.t0, T.smp + i * (T.back - T.smp) / NS));
// 闪切回顾：[帧数, 世界时间] 或 [帧数, {"sample": 第几段, "frame": 帧号}]，每张 2–5 帧
const RECAP = (content.recap || [[3, T.wallUp + 1], [2, { sample: 0, frame: SAMPLES[0].count }], [3, T.hit]]).map(([n, v]) => [n, typeof v === "object" ? [v.sample, v.frame] : tm(v)]);
function recapAt(t) { let f = Math.floor((t - T.recap) / F + 1e-6), acc = 0; for (const [n, v] of RECAP) { if (f < acc + n) return v; acc += n; } return RECAP[RECAP.length - 1][1]; }
const TITLES = (content.titles || []).map((x) => ({ tin: tm(x.tin), tout: tm(x.tout, 1e9), lines: x.lines.map((l) => (typeof l === "string" ? [l, []] : [l.text, l.accent || []])) }));
const SUBS = (content.captions || []).map((c) => [c.text, tm(c.t0), tm(c.t1)]);

// =====================================================================
// 9. 相机（一镜到底：关键帧之间 ease-in-out，甩镜、推穿、跳区只在规定处）
// =====================================================================
const K = [
  { t: 0.0, p: [-2350, 1380, 2200], g: [-1350, 600, -50] },
  { t: T.whip0, p: [-1050, 1480, 2650], g: [-820, 650, -150], e: lin },
  { t: T.whip1, p: [XMARK - 380, 980, TL_Z + 2250], g: [XMARK - 420, 560, TL_Z], e: easeWhip },
  { t: T.date + 0.25, p: [XMARK - 300, 940, TL_Z + 2150], g: [XMARK - 330, 520, TL_Z], e: lin },
  { t: T.hit - 0.12, p: [950, 1250, 3100], g: [950, 440, -100] },
  { t: T.hit + 0.4, p: [930, 1230, 3030], g: [940, 440, -100], e: lin },
  { t: T.disc + 0.6, p: [60, 1200, 2500], g: [-120, 600, -200] },
  { t: T.recap, p: [40, 1050, 1900], g: [-60, 570, -200], e: lin },
  // 区域 B
  { t: T.back, p: [BX, 990, 1480], g: [BX, 950, 0], jump: true },
  { t: T.tocA, p: [BX, 985, 1460], g: [BX, 945, 0], e: lin },
  { t: T.tocA + 26 * F, p: [BX, 520, -1250], g: [BX, 420, CZ], arc: 1300 },
  { t: T.selA, p: [BX - 8, 518, -1270], g: [BX - 8, 420, CZ], e: lin },
  { t: T.pushA, p: [CX[0], 450, CZ + 1300], g: [CX[0], 420, CZ] },
  { t: T.pushA + FR.push1 * F, p: [CX[0], 448, CZ + 1256], g: [CX[0], 420, CZ], e: lin },
  { t: T.crossA, p: [CX[0], 440, CZ + 1090], g: [CX[0], 420, CZ], e: lin },
  { t: T.landA, p: [CX[0], 420, CZ - 120], g: [CX[0], 420, CZ - 1500], e: (k) => Math.pow(k, 1.5) },
  { t: T.landA + 0.0001, p: [BX + 150, 640, 2300], g: [BX + 150, 540, 0], jump: true },
];
{ // 飞格：每张卡落格前 24 帧镜头推到那一行，落格后微漂
  let prevRow = null;
  FLY_ORDER.forEach((i, n) => {
    const row = SLOT[i][0], tf = T_FLY[i];
    if (n === 0) K.push({ t: tf, p: [BX + 152, 636, 2290], g: [BX + 152, 538, 0], e: lin });
    else K.push({ t: tf, p: [BX + 38, ROW_Y(prevRow) + 33, 1118], g: [BX + 38, ROW_Y(prevRow) - 12, 0], e: lin });
    K.push({ t: tf + 24 * F, p: [BX + 40, ROW_Y(row) + 34, 1130], g: [BX + 40, ROW_Y(row) - 10, 0] });
    prevRow = row;
  });
  K.push({ t: T.toc, p: [BX + 38, ROW_Y(prevRow) + 33, 1115], g: [BX + 38, ROW_Y(prevRow) - 12, 0], e: lin });
}
K.push(
  { t: T.toc + 26 * F, p: [BX, 520, -1250], g: [BX, 420, CZ], arc: 1300 },
  { t: T.sel, p: [BX - 8, 518, -1270], g: [BX - 8, 420, CZ], e: lin },
  { t: T.push, p: [CX[1], 450, CZ + 1300], g: [CX[1], 420, CZ] },
  { t: T.push + FR.push1 * F, p: [CX[1], 448, CZ + 1256], g: [CX[1], 420, CZ], e: lin },
  { t: T.cross, p: [CX[1], 440, CZ + 1090], g: [CX[1], 420, CZ], e: lin },
  { t: T.land, p: [CX[1], 420, CZ - 120], g: [CX[1], 420, CZ - 1500], e: (k) => Math.pow(k, 1.5) },
  // 区域 D
  { t: T.land + 0.0001, p: [DX - 80, 420, 1700], g: [DX - 80, 450, 0], jump: true },
  { t: T.colA, p: [DX - 78, 422, 1690], g: [DX - 78, 452, 0], e: lin },
  { t: T.colA + 24 * F, p: [DX - 60, 380, 1950], g: [DX - 60, 700, 0] },
  { t: T.ghostB, p: [DX + 170, 620, 2080], g: [DX + 170, 560, 0] },
  { t: T.hitDrop + 10 * F, p: [DX + 210, 600, 2120], g: [DX + 210, 540, 0], e: lin },
  { t: T.wall2 + 24 * F, p: [DX + 1950, 1520, 3300], g: [DX + 2400, 1010, -1500] },
  { t: Math.max(DURATION, T.wall2 + 25 * F), p: [DX + 1980, 1470, 3050], g: [DX + 2420, 1000, -1500], e: lin },
);
function camAt(t) {
  let p = K[K.length - 1].p, g = K[K.length - 1].g;
  if (t <= K[0].t) { p = K[0].p; g = K[0].g; }
  else for (let i = 0; i < K.length - 1; i++) {
    const a = K[i], b = K[i + 1];
    if (t <= b.t) { if (b.jump) { p = a.p; g = a.g; break; } const k = (b.e || E.inOutCubic)(prog(t, a.t, b.t - a.t)); p = a.p.map((v, j) => lerp(v, b.p[j], k)); g = a.g.map((v, j) => lerp(v, b.g[j], k));
      if (b.arc) { const h = Math.sin(Math.PI * k) * b.arc; p = [p[0], p[1] + h, p[2]]; g = [g[0], g[1] + h * 0.4, g[2]]; } break; }
  }
  const d = [Math.sin(t * 0.41) * 14, Math.sin(t * 0.33 + 1) * 8, Math.sin(t * 0.27 + 2) * 12];   // 空闲漂移，从不完全静止
  let sh = 0; for (const th of [T.hit, T.hitDrop, T.hit2]) { const f = (t - th) / F; if (f >= 0 && f < SHAKE.frames) sh += Math.sin(f * 2.6) * SHAKE.amp * Math.exp(-f * 0.45); }
  return { p: [p[0] + d[0] + sh, p[1] + d[1] - sh * 0.6, p[2] + d[2]], g };
}
function applyCam(t) { const { p, g } = camAt(t); cam.position.set(...p); cam.lookAt(...g); cam.updateMatrixWorld(); }
const proj = (v) => { const q = v.clone().project(cam); return [(q.x + 1) * 960, (1 - q.y) * 540, q.z]; };

// =====================================================================
// 10. 部件
// =====================================================================
function titleHTML(t) {
  for (const tt of TITLES) {
    if (t < tt.tin || t > tt.tout + FR.titleOut * F) continue;
    const x = E.inCubic(prog(t, tt.tout, FR.titleOut * F));
    return tt.lines.map(([s, acc], li) => {
      const k = E.outQuart(prog(t, tt.tin + li * F, FR.titleIn * F));
      const o = k * (1 - x), dy = (1 - k) * 120 - x * 10, b = (1 - k) * 16 + x * 12;
      return `<div style="opacity:${o};transform:translateY(${dy}px);filter:blur(${b.toFixed(2)}px)">${[...s].map((ch, i) => `<span style="color:${acc.includes(i) ? C.pink : C.white}">${ch === " " ? "&nbsp;" : esc(ch)}</span>`).join("")}</div>`;
    }).join("");
  }
  return "";
}
const popIn = (t, t0, n = 14, over = FR.popOver) => backOut(clamp((t - t0) / (n * F)), over);
function dropY(t, t0, n = FR.dropN, h = 420) {
  const f = (t - t0) / F; if (f <= 0) return h; const fall = 7;
  if (f < fall) return h * (1 - E.inCubic(f / fall) * (1 + FR.dropOver));
  if (f < n) return h * (-FR.dropOver + FR.dropOver * E.outCubic((f - fall) / (n - fall)));
  return 0;
}
function impactFX(t, t0, wp, scale = 1, seed = 1, ringOnly = false) {
  const f = (t - t0) / F; if (f < 0 || f > 20) return;
  const [sx, sy, z] = proj(wp); if (z > 1) return; const r = rng(seed);
  fx.save(); fx.globalCompositeOperation = "lighter";
  if (!ringOnly && f < 8) { for (let i = 0; i < 26; i++) { const a = r() * Math.PI * 2, v = (14 + r() * 26) * scale, d = v * f * (1 - f / 22), L = 10 + r() * 22; const o = 1 - f / 8;
    fx.strokeStyle = `rgba(255,${190 + r() * 60},${210 + r() * 40},${o})`; fx.lineWidth = 2.5 * scale; fx.shadowColor = C.hot; fx.shadowBlur = 12;
    fx.beginPath(); fx.moveTo(sx + Math.cos(a) * d, sy + Math.sin(a) * d * 0.8); fx.lineTo(sx + Math.cos(a) * (d + L), sy + Math.sin(a) * (d + L) * 0.8); fx.stroke(); } }
  const k = E.outCubic(clamp(f / 18)), rad = (30 + 230 * k) * scale; fx.strokeStyle = `rgba(255,120,160,${Math.pow(1 - k, 0.4) * 0.95})`; fx.lineWidth = 4.5 * (1 - k) + 1.5; fx.shadowColor = C.hot; fx.shadowBlur = 20;
  fx.beginPath(); fx.ellipse(sx, sy, rad, rad * 0.42, 0, 0, Math.PI * 2); fx.stroke();
  if (!ringOnly && f < 3) { fx.fillStyle = `rgba(255,240,245,${1 - f / 3})`; fx.beginPath(); fx.arc(sx, sy, 50 * scale, 0, Math.PI * 2); fx.fill(); }
  fx.restore();
}
// 截图卡进出：12 帧 back-out 放大落位 + 荧光笔 8 帧划过；退场 6 帧向后缩并糊掉
function shotCard(o, t, tin, tout, on, hlDelay = 12) {
  const k = popIn(t, tin, FR.popIn, 0.06), x = E.inCubic(prog(t, tout, 6 * F));
  setO(o, on && t >= tin ? clamp(k * 3) * (1 - x) : 0); o.scale.setScalar(Math.max(0.01, k * (1 - 0.25 * x)));
  o.element.style.filter = x > 0 ? `blur(${(x * 12).toFixed(1)}px)` : "none";
  const hl = o.element.querySelector(".hl"); if (hl) hl.style.transform = `scaleX(${E.outCubic(prog(t, tin + hlDelay * F, 8 * F))})`;
}

// =====================================================================
// 11. 每帧：世界
// =====================================================================
function world(t) {
  // ---- 区域 A ----
  const A = t < T.recap + 0.2;
  tl.visible = tlGlow.visible = A; tlGeo.instanceCount = Math.max(1, Math.floor(TLN * E.outCubic(prog(t, T.tlDraw, 0.9))));
  months.forEach((m, i) => { const yy = proj(m.position)[1]; setO(m, A ? E.outQuart(prog(t, 0.05 + i * 0.06, 7 * F)) * (yy > 925 ? 0.2 : 1) : 0); });
  nodes.forEach((n, i) => { n.visible = A; n.material.opacity = prog(t, 0.1 + i * 0.07, 6 * F) * (0.55 + 0.35 * Math.sin(t * 3 + i)); });
  nodeMark.visible = A; const nk = clamp(prog(t, T.date - 0.3, 0.3)); nodeMark.material.opacity = nk * (0.8 + 0.2 * Math.sin(t * 6)); nodeMark.scale.setScalar(90 + 40 * nk);
  wall.visible = A && t >= T.wallUp; wall.scale.y = Math.max(0.001, backOut(prog(t, T.wallUp, FR.wallRise * F), 0.06));
  const tint = Math.max(sm(prog(t, T.hit + 0.2, 1.4)) * 0.75, t >= T.wall2 ? 0.75 + 0.25 * sm(prog(t, T.hit2, 1.2)) : 0);
  brickMat.color.set(WALL.brick).lerp(new THREE.Color(C.hot), tint); edgeMat.color.set(C.grey).lerp(new THREE.Color(C.hot), tint * 0.8);
  wallBodyMat.color.setRGB(1 + tint * 0.6, 1 - tint * 0.3, 1 - tint * 0.1);
  updCracks(cracks1, t, T.hit, A);
  shotCard(shotA, t, T.shotA, T.shotAOut, A && !!SHOTS.a);
  { const k = popIn(t, T.price, 12, 0.08); setO(price, A && t >= T.price ? clamp(k * 3) : 0); price.scale.setScalar(Math.max(0.01, k)); }
  { const k = E.outQuart(prog(t, T.date, 8 * F)); setO(bigDate, A ? k : 0); bigDate.element.style.filter = `blur(${((1 - k) * 14).toFixed(1)}px)`; bigDate.position.y = 330 - (1 - k) * 80; }
  const dimB = SHOTS.b ? 1 - 0.6 * sm(prog(t, T.shotB, 8 * F)) * (1 - sm(prog(t, T.shotBOut, 8 * F))) : 1;
  { const k = E.outQuart(prog(t, T.product, 7 * F)); setO(prodName, A ? k * dimB : 0); prodName.element.style.filter = `blur(${((1 - k) * 16).toFixed(1)}px)`; prodName.position.y = 660 - (1 - k) * 120; }
  { const k = popIn(t, T.chipV, 12); setO(prodChip, A && t >= T.chipV ? dimB : 0); prodChip.scale.setScalar(Math.max(0.01, k)); }
  shotCard(shotB, t, T.shotB, T.shotBOut, A && !!SHOTS.b, 10);
  updComet(comet1, t, T.comet, T.hit, C1P0, C1PC, IMPACT);
  // ---- 区域 B ----
  const B = t >= T.back - 0.01 && t < T.land;
  { const k = E.outCubic(prog(t, T.tierUp, 14 * F)); setO(tier, B ? k : 0); tier.position.y = 430 - (1 - k) * 700; const kt = E.outQuart(prog(t, T.tierUp + 8 * F, 7 * F)); setO(tierTitle, B ? kt : 0); tierTitle.element.style.filter = `blur(${((1 - kt) * 14).toFixed(1)}px)`; }
  SCARDS.forEach((c, i) => {
    let x = ROW0[i], y = 940, z = 60, s = 1, op = 1;
    if (i < NS - 1) { const k = popIn(t, T.backEnd + i * 3 * F, 14); s = Math.max(0.01, k); op = clamp(k * 3); x += (i === 0 ? -1 : 1) * (1 - clamp(k)) * 700; }
    else op = t >= T.backEnd ? 1 : 0;
    const kq = E.inOutCubic(prog(t, T.tierUp + i * 3 * F, 14 * F)); x = lerp(x, QUEUE[i][0], kq); y = lerp(y, QUEUE[i][1], kq); s *= lerp(1, 0.44, kq);
    const kf = E.inOutCubic(prog(t, T_FLY[i], FR.fly * F)); const [row, sx] = SLOT[i];
    x = lerp(x, sx, kf); y = lerp(y, ROW_Y(row), kf) + Math.sin(Math.PI * kf) * 120; z = lerp(z, TIER_Z + 8, kf);
    c.position.set(x, y, z); c.scale.setScalar(s); setO(c, B ? op : 0);
  });
  { let fr = -1; for (const i of FLY_ORDER) if (t >= T_FLY[i] + FR.fly * F) fr = SLOT[i][0]; const rows = tier.element.querySelectorAll(".row"); rows.forEach((r, j) => { r.style.filter = fr < 0 || j === fr || t >= T.toc ? "none" : "brightness(.42)"; }); }
  ROWLAB.forEach((o, i) => { const k = E.outQuart(prog(t, T_FLY[i] + 16 * F, 8 * F)); setO(o, B ? k : 0); o.element.style.filter = `blur(${((1 - k) * 12).toFixed(1)}px)`; o.position.x = BX + 330 + (1 - k) * 60; });
  // ---- 区域 C ----
  const Cc = (t >= T.tocA && t < T.landA) || (t >= T.toc && t < T.land);
  toc.forEach((o, i) => {
    const k = E.outCubic(prog(t, T.tocUpA + i * 4 * F, 14 * F)); o.position.y = 420 - (1 - k) * 380; o.scale.setScalar(lerp(0.3, 1, k));
    const near = camAt(t).p[2] - CZ; setO(o, Cc && near > 60 ? k : 0);
    const tS = i === 0 ? T.selA : T.sel, sel = i === 0 && t >= T.landA ? 0 : prog(t, tS, FR.tocSel * F);
    o.element.style.borderColor = `color-mix(in srgb, #ffe0ea ${Math.round(sel * 100)}%, ${C.hot})`; o.element.style.boxShadow = `0 0 ${20 + sel * 60}px rgba(255,81,135,${0.45 + sel * 0.5}), inset 0 0 ${sel * 40}px rgba(255,81,135,.4)`;
    o.element.querySelector(".sheen").style.left = `${lerp(-200, 700, prog(t, tS + FR.tocSel * F, FR.sheen * F))}px`;
    const done = i === 0 ? (t >= T.landA ? 1 : 0) : 0, other = i === 1 && t < T.landA ? prog(t, T.selA, FR.tocSel * F) : 0; // 讲过的卡变暗；第一次选中时另一张也暂暗
    o.element.style.filter = `brightness(${1 - 0.55 * Math.max(done, other)})`;
  });
  tocLights.forEach((s, i) => { const k = prog(t, T.tocUpA - 0.25 + i * 4 * F, 0.5); s.visible = Cc && k > 0 && k < 1; s.material.opacity = 0.8 * Math.sin(Math.PI * k); s.scale.setScalar(50 + 90 * k); });
  // ---- 区域 D ----
  const D = t >= T.land;
  const fadeEnd = 1 - 0.75 * sm(prog(t, T.end - 0.35, 10 * F)), labFade = 1 - sm(prog(t, T.end - 0.35, 10 * F));
  { const k = E.inOutCubic(prog(t, T.colA, FR.colGrow * F)); setColumn(colA, H_A * k, D ? fadeEnd : 0); setO(labA, D ? clamp(k * 4) * labFade : 0); labA.position.y = H_A * k + 200; labAv.textContent = fmtA(k); }
  shotCard(shotA2, t, T.shotA2, T.shotA2Out, D && !!SHOTS.a, 6);
  { const g = prog(t, T.ghostB, 6 * F), solid = t >= T.ghostB + 6 * F; setColumn(colB, 14, D ? g * fadeEnd : 0, !solid, prog(t, T.ghostB + 6 * F, 6 * F)); setO(labB, D ? E.outQuart(prog(t, T.ghostB, 7 * F)) * labFade : 0); }
  { const on = D && t >= T.drop; setO(dropB, on ? clamp((t - T.drop) / (2 * F)) * lerp(1, 0.55, sm(prog(t, T.wall2, 18 * F))) : 0); dropB.position.y = 520 + dropY(t, T.drop, FR.dropN, 380); }
  { const on = D; wall2.visible = on;
    updCracks(cracks2old, t, -10, on, 1.2, 0.9); updCracks(cracks2, t, T.hit2, on && t >= T.hit2 - F, 1.7, 0.6);
    setO(price2, on ? sm(prog(t, T.wall2, 14 * F)) : 0); price2.element.querySelector(".strike").style.transform = `scaleX(${E.outCubic(prog(t, T.hit2 + 6 * F, 8 * F))})`;
    updComet(comet2, t, T.comet2, T.hit2, new THREE.Vector3(XB, 30, 0), new THREE.Vector3((XB + IMPACT2.x) / 2, 1400, -700), IMPACT2); }
}

// =====================================================================
// 12. 每帧：合成
// =====================================================================
async function showRec(i, f) { const im = await loadImg(recSrc(i, f)); if (smImg.src !== im.src) smImg.src = im.src; }
let lastSub = null;
async function frame(t) {
  fx.clearRect(0, 0, 1920, 1080);
  const inRecap = t >= T.recap && t < T.name;
  const rv = inRecap ? recapAt(t) : null; const recapSmp = Array.isArray(rv);
  const wt = inRecap ? (recapSmp ? T.recap : rv) : t;
  applyCam(wt); world(wt);
  const smpOn = t >= T.smp && t < T.back;
  const winOn = (t >= T.winIn && t < T.recap) || smpOn || (t >= T.back && t < T.backEnd) || recapSmp;
  if (!smpOn) { comp.render(); cssR.render(cssScene, cam); }
  w3.style.visibility = smpOn ? "hidden" : "visible";
  let blurX = 0, blurY = 0;
  if (!inRecap && !smpOn) {   // 镜头运动的方向性模糊
    const a = camAt(wt), b = camAt(wt - F); const dir = (c) => new THREE.Vector3(c.g[0] - c.p[0], c.g[1] - c.p[1], c.g[2] - c.p[2]).normalize();
    const da = dir(a), db = dir(b); const yaw = Math.atan2(da.x, -da.z) - Math.atan2(db.x, -db.z), pitch = Math.asin(da.y) - Math.asin(db.y);
    const dist = Math.hypot(a.g[0] - a.p[0], a.g[1] - a.p[1], a.g[2] - a.p[2]); const fac = wt >= T.landA && wt < T.toc ? 0.06 : 0.12;
    blurX = Math.min(24, Math.abs(yaw * 1484 + (a.p[0] - b.p[0]) / dist * 1484) * fac); blurY = Math.min(14, Math.abs(pitch * 1484 + (a.p[1] - b.p[1]) / dist * 1484) * fac);
  }
  const dk = E.outCubic(prog(t, T.disc - 0.1, 9 * F)) * (1 - E.inCubic(prog(t, T.discOut, 6 * F)));
  if (dk > 0.01) w3.style.filter = `blur(${(dk * 12).toFixed(2)}px) brightness(${1 - dk * 0.45})`;
  else if (blurX > 0.4 || blurY > 0.4) { mbg.setAttribute("stdDeviation", `${blurX.toFixed(2)} ${blurY.toFixed(2)}`); w3.style.filter = "url(#mb)"; }
  else w3.style.filter = "none";
  if (!smpOn && !inRecap) {   // 每次落地：一帧火花 + 10–15 帧冲击环
    impactFX(wt, T.wallUp + 9 * F, new THREE.Vector3(WX, 0, WZ + 60), 1.6, 2, true);
    impactFX(wt, T.hit, IMPACT, 1.2, 3);
    SCARDS.forEach((c, i) => impactFX(wt, T_FLY[i] + FR.fly * F, new THREE.Vector3(SLOT[i][1], ROW_Y(SLOT[i][0]), TIER_Z + 10), 0.8, 7 + i));
    impactFX(wt, T.hitDrop, new THREE.Vector3(XB, 30, 150), 1.2, 13);
    impactFX(wt, T.hit2, IMPACT2, 1.3, 15);
  }
  // 声明卡：等宽标签 → 粉色分隔线 6 帧画出 → 逐字 2.6 帧/字
  { const k = E.outCubic(prog(t, T.disc, 10 * F)), x = E.inCubic(prog(t, T.discOut, 5 * F));
    disc.style.opacity = k * (1 - x); disc.style.transform = `translateY(${(1 - k) * 40 - x * 10}px)`; disc.style.filter = `blur(${((1 - k) * 10 + x * 12).toFixed(1)}px)`;
    discLn.style.transform = `scaleX(${E.outCubic(prog(t, T.disc + 4 * F, 6 * F))})`; discLbl.style.opacity = E.outCubic(prog(t, T.disc + 2 * F, 6 * F));
    discSub.style.opacity = E.outCubic(prog(t, T.discTx + 20 * F, 6 * F));
    const s = DC.text || "", acc = DC.accent_from ?? 1e9; discTx.innerHTML = [...s].map((ch, i) => { const kk = E.outQuart(prog(t, T.discTx + i * FR.discType * F, 4 * F)); return `<span style="display:inline-block;opacity:${kk};transform:translateY(${(1 - kk) * 30}px);filter:blur(${((1 - kk) * 8).toFixed(1)}px);color:${i >= acc ? C.pink : C.white}">${esc(ch)}</span>`; }).join(""); }
  // 样片窗口：小窗飞入 → 放大成全屏 → 全屏裸放 → 缩回卡片
  win.style.display = winOn ? "block" : "none";
  if (winOn) {
    let x, y, w, h, br = 0;
    if (t < T.recap) {
      const ki = E.outQuart(prog(t, T.winIn, FR.winIn * F)), kg = E.inOutCubic(prog(t, T.winGrow, FR.winGrow * F));
      const w0 = 820, h0 = 461, x0 = lerp(2000, 1010, ki), y0 = 250; x = lerp(x0, 0, kg); y = lerp(y0, 0, kg); w = lerp(w0, 1920, kg); h = lerp(h0, 1080, kg); br = lerp(14, 0, kg);
      await showRec(0, 1 + (t - T.winIn) * FPS); winCap.style.opacity = 1 - kg;
    } else if (recapSmp) { x = 0; y = 0; w = 1920; h = 1080; winCap.style.opacity = 0; await showRec(rv[0], rv[1]); }
    else if (smpOn) { x = 0; y = 0; w = 1920; h = 1080; winCap.style.opacity = 0;
      let i = 0; for (let k = 0; k < NS; k++) if (t >= SMP_T0[k]) i = k;
      await showRec(i, 1 + (t - SMP_T0[i]) * FPS); }
    else { // 全屏 20 帧缩回中心卡片（最后一段）
      applyCam(T.backEnd); const cp = new THREE.Vector3(ROW0[NS - 1], 940, 60);
      const a = proj(cp.clone().add(new THREE.Vector3(-240, 135, 0))), b = proj(cp.clone().add(new THREE.Vector3(240, -135, 0))); applyCam(wt);
      const k = E.inOutCubic(prog(t, T.back, FR.back * F)); x = lerp(0, a[0], k); y = lerp(0, a[1], k); w = lerp(1920, b[0] - a[0], k); h = lerp(1080, b[1] - a[1], k); br = 12 * k;
      await showRec(NS - 1, SAMPLES[NS - 1].count); winCap.style.opacity = 0;
    }
    winInner.style.width = "1920px"; winInner.style.height = "1080px";
    winInner.style.transform = `scale(${w / 1920}, ${h / 1080})`;
    win.style.left = x + "px"; win.style.top = y + "px"; win.style.width = w + "px"; win.style.height = h + "px"; win.style.borderRadius = br + "px";
    win.style.border = recapSmp ? "none" : t < T.recap || t >= T.back ? `${t < T.recap ? 2 : 3}px solid rgba(255,255,255,${t < T.recap ? 0.3 : 0.85 * prog(t, T.back, FR.back * F)})` : "none"; win.style.boxSizing = "border-box";
  }
  // 样片上只挂分体 chip + 等宽计数（不加箭头、圈注、解说字）
  chip.style.opacity = smpOn ? 1 : 0;
  if (smpOn) { let i = 0; for (let k = 0; k < NS; k++) if (t >= SMP_T0[k]) i = k; const ts = SMP_T0[i]; const k = E.outQuart(prog(t, ts, 5 * F)); chip.innerHTML = chipHTML(i, (t - ts) * FPS >= (SAMPLES[i].live_from ?? 1e9)); chip.style.clipPath = `inset(0 ${(1 - k) * 100}% 0 0)`; }
  darkEl.style.opacity = t >= T.name && t < T.smp ? 1 : 0;
  { const on = t >= T.name && t < T.gong; const k = E.outQuart(prog(t, T.name, 4 * F)); gongName.style.opacity = on ? k : 0; gongName.style.transform = `scale(${lerp(1.08, 1, k)})`; }
  { const on = t >= T.gong && t < T.smp; const f = (t - T.gong) / F; const flick = f < 1 ? 0.35 : f < 2 ? 1 : f < 3 ? 0.55 : 1; gong.style.opacity = on ? flick : 0; gong.style.transform = `scale(${lerp(1.07, 1, E.outCubic(prog(t, T.gong, 30 * F)))})`; }
  // 推穿：穿过白闪 → 解虚进章节
  { const two = t < (T.landA + T.toc) / 2; const cr = two ? T.crossA : T.cross, ld = two ? T.landA : T.land; const a = prog(t, cr + 7 * F, 5 * F), b = prog(t, ld, FR.land * F); flashEl.style.opacity = t < ld ? a * a * 0.92 : 0.92 * (1 - E.outCubic(b));
    if (t >= ld && t < ld + FR.land * F) w3.style.filter = `blur(${((1 - prog(t, ld, FR.land * F)) * 10).toFixed(1)}px)`; }
  titleEl.innerHTML = smpOn || (t >= T.name && t < T.smp) || recapSmp ? "" : titleHTML(wt);
  let s = ""; for (const [tx, a, b] of SUBS) if (t >= a - 0.05 && t < b) s = tx; if (s !== lastSub) { subsEl.textContent = s; lastSub = s; }
}
window.sceneInfo = { duration: DURATION, fps: FPS, size: META.size, samples: NS, T: { ...T, T_FLY }, smpShare: +((T.back - T.smp) / DURATION).toFixed(3) };
// 每帧先把整页摘掉、等两帧让合成器真的提交一次空页，再画：丢掉 Chrome 上一帧留下的合成层和光栅缓存，
// 乱序渲染才逐像素一致（不等这一下，3D 变换里的小字边缘会随前几帧的历史差 1 级）
const nextFrame = () => new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
window.renderAt = async (t) => {
  document.body.style.display = "none"; await nextFrame();
  try { await frame(t); } finally { document.body.style.display = ""; }
};
await frame(0); window.ready = true;
