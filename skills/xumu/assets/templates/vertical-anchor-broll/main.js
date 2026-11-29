// 竖屏主播 B-roll 快切（vertical-anchor-broll）模板引擎。
// 来自样片 v2.1（2026-11-29）的 scene.js：确定性逐帧，window.renderAt(t) 只由 t 决定画面（可 await）。
// 内容全在 content.json（?content=相对模板目录的路径，默认 example/content.json）；风格全在下面的常量里。
"use strict";

// ====================== 风格常量（对应 style.json；做新片时不要改） ======================
// spec.palette / brief.material
const PALETTE = {
  black: "#000000", bed: "#141316", white: "#ffffff",
  gold: ["#e3dcb1", "#d7d48b"],            // 数据卡大数字竖向渐变
  negative: "#cb4d49", positive: "#3aba79", // 判断卡红 / 绿（只在判断时用）
  label: "#c9cad0", labelEn: "#8a8f9c",     // 竖排概念标签
  logoBg: "#e6e1c8", logoFg: "#2b2333",     // 台标胶囊
  seam: "#d2d1d2",                          // 黑条交界亮线
  quoteMark: "#6d6d6d",
  chapter: ["#3f5960", "#a1bcbf", "#85a8b0"], // 书法大字上暗下亮
  highlighter: "#f6e23d",                   // 截图荧光笔（multiply）
};
// spec.fonts：按字体名引用，不带字体文件（README 说明装哪个免费字体）
const FONT_SANS = '"Noto Sans SC", "Source Han Sans SC", "Microsoft YaHei", "PingFang SC", sans-serif';
const FONT_SERIF = '"Noto Serif SC", "Source Han Serif SC", "SimSun", "Songti SC", serif';
const STAGE = { w: 1080, h: 1920 };
// signature_moves[0] 双态版式：主播位画面 y 0–1586，下 17% 黑条 + 8 px 亮线 + 台标胶囊；presenter.punch_in 1.20 倍数码跳切
const ANCHOR = { h: 1586, seamTop: 1582, seamH: 8, logo: { w: 226, h: 68, top: 1552 }, jumpZoom: 1.2, origin: [540, 760], slowPush: 0.01 };
// signature_moves[0] / broll.size.pip_circle_d：右上实时圆形头像 d 281、圆心 (870,403)、白边 4、外暗晕约 8
const PIP = { d: 281, cx: 870, cy: 403, ring: 4, glow: "0 0 10px 8px rgba(0,0,0,.45)" };
// signature_moves[1] T0 暗底羽化圆角窗 941×1313 @ (71,234)，圆角 140、羽化约 49
const WINDOW = { x: 70, y: 234, w: 941, h: 1313, r: 140, feather: "inset 0 0 46px 30px", focusY: 600, shadeTop: 873 };
// signature_moves[1] T3 横带 1080×848 @ y 452，上下垫同源放大模糊压暗底（亮度约 30%）
const BAND = { y: 452, h: 848, bedBlur: 30, bedBrightness: 0.32, bedSaturate: 0.9 };
// captions.running：白色粗黑体 64，右下软投影，无描边无底框，行中心 y≈1370，整屏硬切
const CAPTION = { top: 1336, size: 64, weight: 800, shadow: "2px 3px 3px rgba(0,0,0,.6), 0 0 2px rgba(0,0,0,.5)", leadFrames: 1, tail: 0.12 };
// signature_moves[2] 切点绑字幕换屏：镜头起点挂在字幕起点上时，提前 2 帧硬切
const CUT = { leadFrames: 2 };
// warmup：开场叠卡 7 帧先快后慢飞入回正（倾角 −2°→0），红签点题
const INSERT = { x: 90, y: 900, w: 900, h: 506, inFrames: 7, ease: 2.4, dx: -120, dy: 60, tilt: -2, scale0: 0.94, dimAfterTag: 0.62, tagBg: "#e36866", tagFg: "#ffe896" };
// signature_moves[4] 压暗数据卡：6 帧压到 43%，数字 12 帧先快后慢（幂 1.7），标题晚 3 帧、出处晚 5 帧
const DATA_CARD = { top: 532, dimFrames: 6, dimTo: 0.43, countFrames: 12, countPow: 1.7, titleDelay: 3, srcDelay: 5, subDelay: 14, numSize: 300 };
// signature_moves[5] 引语逐字阶梯：3–4 帧一字、每行左缩进成阶梯、灰色大引号
const QUOTE = { framesPerChar: 3.5, indent: 30, textLeft: 650, textTop: 790, size: 64, push: 0.008 };
// signature_moves[7] 竖排概念标签：首次 6 帧模糊淡入，之后回到 B-roll 直接出现
const CHAPTER = { blurFrames: 6, size: 92 };
// ending：撤黑条 → 7 帧叠化（先慢后快）→ 字幕在叠化完成时撤 → 静置 → 最后 7 帧渐黑
const ENDING = { dissolveFrames: 7, fadeFrames: 7, brightness: 1.25, saturate: 1.1, push: 0.006, bigSizes: [560, 470] };
// 截图荧光笔逐行扫：每行 10 帧 S 形，镜头起 0.2 s 后开始
const HIGHLIGHT = { framesPerLine: 10, delay: 0.2 };
// content.attribution：字幕下方 y≈1456 一行出处，28 px，两侧细线
const SOURCE_LINE = { top: 1456, size: 28, quoteSize: 24 };

// ====================== 工具 ======================
const Q = new URLSearchParams(location.search);
const CONTENT_URL = Q.get("content") || "example/content.json";
const BASE = CONTENT_URL.replace(/[^/]*$/, "");          // content.json 所在目录：素材路径相对它
let FPS = 30, F = 1 / 30;
const $ = (id) => document.getElementById(id);
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const easeOut = (p, k = 2) => 1 - Math.pow(1 - clamp(p), k);
const easeIn = (p, k = 2) => Math.pow(clamp(p), k);
const sCurve = (p) => { p = clamp(p); return p * p * (3 - 2 * p); };
const snap = (t) => Math.round(t * FPS) / FPS;
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
function el(tag, id, parent, cls) { const e = document.createElement(tag); if (id) e.id = id; if (cls) e.className = cls; (parent || $("stage")).appendChild(e); return e; }
const show = (id, on) => $(id).classList.toggle("hide", !on);
async function setSrc(img, url) { if (img.getAttribute("src") !== url) { img.setAttribute("src", url); await img.decode().catch(() => {}); } }

let C, PH = {}, SHOTS = [], SUBS = [], WORDS = [], MEDIA = {}, T = {};

// 时间引用：数字（秒），或 {"p":"s04"} 句首、{"p":"s04","sub":2} 第 3 条字幕起点、{"p":"s04","w":"人上人","n":1} 词起点、
// {"p":"s10","edge":"end"} 句尾、{"shot":3} 第 4 个镜头起点；都可加 "offset"（秒）/ "frames"
function tm(r) {
  if (r == null) return null;
  if (typeof r === "number") return r;
  let t;
  if (r.at != null) t = r.at;
  else if (r.p) {
    const p = PH[r.p]; if (!p) throw new Error("没有这句：" + r.p);
    if (r.w) { let k = 0; const w = (p.words || []).find((x) => x.w === r.w && ++k === (r.n || 1)); if (!w) throw new Error(`没有这个词：${r.p} ${r.w}`); t = r.edge === "end" ? w.t1 : w.t0; }
    else if (r.sub != null) t = p.subs[r.sub].t0;
    else t = r.edge === "end" ? p.t1 : p.t0;
  } else if (r.shot != null) t = SHOTS[r.shot].t0;
  else throw new Error("看不懂的时间引用 " + JSON.stringify(r));
  return t + (r.offset || 0) + (r.frames || 0) * F;
}
const isPhraseRef = (r) => r && typeof r === "object" && r.p;

// ====================== 载入 ======================
async function load() {
  C = await (await fetch(CONTENT_URL)).json();
  FPS = C.meta.fps || 30; F = 1 / FPS;
  for (const p of C.phrases) { PH[p.id] = p; for (const w of p.words || []) WORDS.push(w); }
  await loadFonts();
  // 素材槽：图片直接用；视频由 render.mjs prep 切成 .cache/frames/<id>/ 帧序列
  const slots = { ...(C.media || {}) };
  if (C.presenter && C.presenter.video) slots.__presenter = { path: C.presenter.video, kind: "presenter", in: C.presenter.in || 0 };
  for (const [id, m] of Object.entries(slots)) {
    const isVideo = /\.(mp4|mov|webm|mkv|m4v)$/i.test(m.path || "");
    const info = { ...m, id, isVideo, ok: false };
    if (isVideo) { try { const r = await fetch(`${BASE}.cache/frames/${id}/info.json`); if (r.ok) { Object.assign(info, { frames: (await r.json()).frames, ok: true }); } } catch (e) {} }
    else if (m.path) { const r = await fetch(BASE + m.path, { method: "HEAD" }).catch(() => null); info.ok = !!(r && r.ok); info.url = BASE + m.path; }
    if (!info.ok) console.log(`素材缺失，画示意占位：${id}（${m.path || "无路径"}）${isVideo ? "——先跑 node render.mjs prep" : ""}`);
    MEDIA[id] = info;
  }
  T.presenterReal = !!(MEDIA.__presenter && MEDIA.__presenter.ok);
  // 字幕：短语起点前 1 帧出，到下一条（或句尾 +0.12 s）前 1 帧撤
  for (const p of C.phrases) p.subs.forEach((u, i) => {
    const end = i + 1 < p.subs.length ? p.subs[i + 1].t0 : p.t1 + CAPTION.tail;
    SUBS.push({ t0: snap(u.t0 - CAPTION.leadFrames * F), t1: snap(end - CAPTION.leadFrames * F), text: u.text.replace(/[，。,.、；]$/, "") });
  });
  // 镜头表：起点挂在字幕 / 词上时提前 2 帧（切点绑字幕换屏）
  for (const s of C.shots) {
    const t0 = snap(tm(s.at) - (isPhraseRef(s.at) && s.lead !== false ? CUT.leadFrames * F : 0));
    SHOTS.push({ ...s, t0 });
  }
  T.dur = C.meta.duration;
  SHOTS.forEach((s, i) => (s.t1 = i + 1 < SHOTS.length ? SHOTS[i + 1].t0 : T.dur));
  const end = SHOTS.find((s) => s.kind === "end");
  if (end) { T.endCut = end.t0; T.dissolve = end.t0 + F; if (SUBS.length) SUBS[SUBS.length - 1].t1 = Math.max(SUBS[SUBS.length - 1].t1, T.dissolve + ENDING.dissolveFrames * F); }
  T.fade = (Math.round(T.dur * FPS) - 1) / FPS - ENDING.fadeFrames * F;   // 最后 7 帧渐黑，末帧全黑
  if (C.chapter_label) T.chap = snap(tm(C.chapter_label.from));
  const q = SHOTS.find((s) => s.kind === "quote"); if (q) T.qType = snap(tm(q.type_at || q.at));
  for (const s of SHOTS) if (s.insert) { s.insIn = snap(tm(s.insert.in_at ?? 3 * F)); s.tagAt = snap(tm(s.insert.tag_at ?? s.insIn)); }
  for (const s of SHOTS) if (s.card) s.cardAt = snap(tm(s.card.at ?? s.t0));
  // 每个视频槽要切多大的帧（render.mjs prep 读它）：取所有用到它的版式框的最大宽、最大高，按 cover 缩放
  const BOX = { band: [STAGE.w, BAND.h], window: [WINDOW.w, WINDOW.h], insert: [INSERT.w, INSERT.h], quote: [1594, STAGE.h], end: [STAGE.w, STAGE.h] };
  const use = { __presenter: [STAGE.w, STAGE.h] };
  const add = (id, b) => { if (!id) return; const u = use[id] || [0, 0]; use[id] = [Math.max(u[0], b[0]), Math.max(u[1], b[1])]; };
  for (const s of SHOTS) { if (s.kind === "broll") add(s.media, BOX[s.layout === "band" ? "band" : "window"]); if (s.kind === "quote") add(s.media, BOX.quote); if (s.kind === "end") add(s.media, BOX.end); if (s.insert) add(s.insert.media, BOX.insert); }
  window.mediaBoxes = use;
  buildDom();
  buildShotBoxes();
  await document.fonts.ready;
  await Promise.all([...document.images].filter((i) => i.getAttribute("src")).map((i) => i.decode().catch(() => {})));
  window.sceneInfo = { duration: T.dur, fps: FPS, size: [STAGE.w, STAGE.h], T, shots: SHOTS.map(({ el, hls, ...s }) => s), subs: SUBS };
  window.ready = true;
}
async function loadFonts() {
  // 可选：content.fonts = {"sans": "fonts/xx.ttf", "serif": "fonts/yy.ttf"}（相对 content.json），没给就用系统里装好的字体
  const f = C.fonts || {};
  for (const [k, fam] of [["sans", "Noto Sans SC"], ["serif", "Noto Serif SC"]]) if (f[k]) { const ff = new FontFace(fam, `url(${BASE + f[k]})`, { weight: "100 900" }); document.fonts.add(await ff.load()); }
  await Promise.all([`800 64px ${FONT_SANS}`, `900 300px ${FONT_SANS}`, `600 92px ${FONT_SERIF}`, `900 300px ${FONT_SERIF}`].map((x) => document.fonts.load(x, "示意AI0").catch(() => {})));
}

// ====================== DOM 与样式（由风格常量生成） ======================
function buildDom() {
  const css = `
#stage { position: relative; width: ${STAGE.w}px; height: ${STAGE.h}px; overflow: hidden; background: ${PALETTE.black}; font-family: ${FONT_SANS}; }
.abs { position: absolute; } .hide { display: none !important; }
#anchorWrap { left: 0; top: 0; width: ${STAGE.w}px; height: ${ANCHOR.h}px; overflow: hidden; }
#anchorBox { left: 0; top: 0; width: ${STAGE.w}px; height: ${ANCHOR.h}px; transform-origin: ${ANCHOR.origin[0]}px ${ANCHOR.origin[1]}px; }
#anchorImg { width: 100%; height: 100%; object-fit: cover; object-position: ${(C.presenter && C.presenter.position) || "50% 35%"}; display: block; }
#anchorCv { left: 0; top: 0; width: 100%; height: 100%; }
#band { left: 0; top: ${ANCHOR.h}px; width: ${STAGE.w}px; height: ${STAGE.h - ANCHOR.h}px; background: ${PALETTE.black}; }
#seam { left: 0; top: ${ANCHOR.seamTop}px; width: ${STAGE.w}px; height: ${ANCHOR.seamH}px; background: ${PALETTE.seam}; }
#logo { left: ${(STAGE.w - ANCHOR.logo.w) / 2}px; top: ${ANCHOR.logo.top}px; width: ${ANCHOR.logo.w}px; height: ${ANCHOR.logo.h}px; border-radius: ${ANCHOR.logo.h / 2}px; background: ${PALETTE.logoBg}; color: ${PALETTE.logoFg};
  font: 800 31px/${ANCHOR.logo.h}px ${FONT_SANS}; text-align: center; letter-spacing: 2px; box-shadow: 0 0 0 6px ${PALETTE.black}; white-space: nowrap; overflow: hidden; }
#phTag { left: 48px; top: 64px; padding: 14px 24px; border-radius: 14px; background: rgba(0,0,0,.5); color: #fff; font: 700 36px/1.25 ${FONT_SANS}; }
#phTag small { display: block; font: 500 24px/1.4 ${FONT_SANS}; color: #d9d2c7; margin-top: 4px; }
#insert { left: ${INSERT.x}px; top: ${INSERT.y}px; width: ${INSERT.w}px; height: ${INSERT.h}px; border: 3px solid #fff; box-sizing: content-box; background: #222; box-shadow: 0 18px 40px rgba(0,0,0,.45); transform-origin: 50% 50%; overflow: hidden; }
#insert img, #insert .ph { width: ${INSERT.w}px; height: ${INSERT.h}px; display: block; object-fit: cover; }
#insTag { left: ${INSERT.x + 30}px; top: ${INSERT.y - 54}px; padding: 6px 18px; background: ${INSERT.tagBg}; color: ${INSERT.tagFg}; font: 900 40px/1.2 ${FONT_SANS}; transform: rotate(-4deg); border-radius: 6px; white-space: nowrap; }
#bed { left: 0; top: 0; width: ${STAGE.w}px; height: ${STAGE.h}px; background: ${PALETTE.bed}; overflow: hidden; }
#bedImg { left: -60px; top: -60px; width: ${STAGE.w + 120}px; height: ${STAGE.h + 120}px; object-fit: cover; filter: blur(${BAND.bedBlur}px) brightness(${BAND.bedBrightness}) saturate(${BAND.bedSaturate}); }
#t3 { left: 0; top: ${BAND.y}px; width: ${STAGE.w}px; height: ${BAND.h}px; overflow: hidden; }
#t3Img { width: ${STAGE.w}px; height: ${BAND.h}px; display: block; object-fit: cover; }
#t0 { left: ${WINDOW.x}px; top: ${WINDOW.y}px; width: ${WINDOW.w}px; height: ${WINDOW.h}px; border-radius: ${WINDOW.r}px; overflow: hidden; background: ${PALETTE.bed}; }
#t0in { left: 0; top: 0; width: ${WINDOW.w}px; height: ${WINDOW.h}px; transform-origin: ${WINDOW.w / 2}px ${WINDOW.h / 2}px; }
#t0Img { width: ${WINDOW.w}px; height: ${WINDOW.h}px; display: block; object-fit: cover; }
#t0feather { left: ${WINDOW.x}px; top: ${WINDOW.y}px; width: ${WINDOW.w}px; height: ${WINDOW.h}px; border-radius: ${WINDOW.r}px; box-shadow: ${WINDOW.feather} ${PALETTE.bed}; pointer-events: none; }
#t0shade { left: 0; top: ${WINDOW.shadeTop}px; width: ${WINDOW.w}px; height: ${WINDOW.h - WINDOW.shadeTop}px; background: linear-gradient(rgba(14,13,15,0), rgba(14,13,15,.94) 22%, #0e0d0f 42%); }
.shot { position: absolute; left: 0; top: 0; transform-origin: 0 0; }
.hl { position: absolute; background: ${PALETTE.highlighter}; mix-blend-mode: multiply; border-radius: 3px; }
.ph { width: 100%; height: 100%; background: repeating-linear-gradient(135deg, #2c2c31 0 34px, #34343a 34px 68px); color: #e8e8ea; display: flex; flex-direction: column; align-items: center; justify-content: center; text-align: center; }
.ph b { font: 900 64px/1.3 ${FONT_SANS}; } .ph span { font: 500 34px/1.5 ${FONT_SANS}; color: #b9b9c0; margin-top: 18px; }
#card { left: ${WINDOW.x}px; top: ${DATA_CARD.top}px; width: ${WINDOW.w}px; height: 848px; opacity: 0; }
#card > div { left: 0; width: ${WINDOW.w}px; text-align: center; white-space: nowrap; }
#cardTitle { top: 70px; font: 800 52px/1.2 ${FONT_SANS}; color: #ece9d8; }
#cardEn { top: 140px; font: 600 22px/1.2 ${FONT_SANS}; color: #8d8c86; letter-spacing: 4px; }
#cardNum { top: 175px; font: 900 ${DATA_CARD.numSize}px/1 ${FONT_SANS}; letter-spacing: -6px; background: linear-gradient(${PALETTE.gold[0]}, ${PALETTE.gold[1]}); -webkit-background-clip: text; background-clip: text; color: transparent; }
#cardNum i { font-style: normal; font-size: 76px; letter-spacing: 0; margin-left: 10px; }
#cardSub { top: 535px; font: 700 42px/1.3 ${FONT_SANS}; color: #ece9d8; }
#cardSrc { top: 615px; font: 500 27px/1.2 ${FONT_SANS}; color: #a9a8a2; }
#cardSrc:before, #cardSrc:after { content: ""; display: inline-block; width: 70px; height: 2px; background: #6d6c68; vertical-align: middle; margin: 0 16px; }
#quote { left: 0; top: 0; width: ${STAGE.w}px; height: ${STAGE.h}px; overflow: hidden; background: #0d0d0f; }
#qImg { left: -470px; top: 0; width: 1594px; height: ${STAGE.h}px; object-fit: cover; transform-origin: 800px 700px; }
#qShade { left: 0; top: 0; width: ${STAGE.w}px; height: ${STAGE.h}px; background: linear-gradient(90deg, rgba(0,0,0,0) 38%, rgba(0,0,0,.72) 56%, rgba(0,0,0,.82) 100%); }
#qMark { left: ${QUOTE.textLeft - 10}px; top: ${QUOTE.textTop - 230}px; font: 900 240px/1 ${FONT_SERIF}; color: ${PALETTE.quoteMark}; }
#qText { left: ${QUOTE.textLeft}px; top: ${QUOTE.textTop}px; width: 420px; color: #fff; font: 800 ${QUOTE.size}px/1.34 ${FONT_SANS}; }
#qText div { white-space: nowrap; }
#qEn { left: ${QUOTE.textLeft}px; top: ${QUOTE.textTop + 360}px; width: 400px; color: #9c9ca2; font: italic 500 28px/1.35 ${FONT_SANS}; opacity: 0; }
#end { left: 0; top: 0; width: ${STAGE.w}px; height: ${STAGE.h}px; overflow: hidden; opacity: 0; background: #000; }
#endImg { left: 0; top: 0; width: ${STAGE.w}px; height: ${STAGE.h}px; object-fit: cover; object-position: 62% 50%; filter: brightness(${ENDING.brightness}) saturate(${ENDING.saturate}); transform-origin: 540px 960px; }
.big { position: absolute; font-family: ${FONT_SERIF}; font-weight: 900; line-height: 1; background: linear-gradient(${PALETTE.chapter[0]}, ${PALETTE.chapter[1]} 55%, ${PALETTE.chapter[2]}); -webkit-background-clip: text; background-clip: text; color: transparent; mix-blend-mode: screen; }
#bigA { left: 40px; top: 170px; font-size: ${ENDING.bigSizes[0]}px; } #bigB { left: 560px; top: 760px; font-size: ${ENDING.bigSizes[1]}px; }
#pip { left: ${PIP.cx - PIP.d / 2}px; top: ${PIP.cy - PIP.d / 2}px; width: ${PIP.d}px; height: ${PIP.d}px; border-radius: 50%; overflow: hidden; box-shadow: 0 0 0 ${PIP.ring}px #fff, ${PIP.glow}; background: #222; }
#pipImg { position: absolute; left: 0; top: 0; transform-origin: 0 0; }
#pipCv { width: ${PIP.d}px; height: ${PIP.d}px; }
#pipTag { left: ${PIP.cx - 58}px; top: ${PIP.cy + PIP.d / 2 - 38}px; padding: 2px 12px; border-radius: 8px; background: rgba(0,0,0,.55); color: #fff; font: 700 22px/1.3 ${FONT_SANS}; }
#chapShade { left: 0; top: 60px; width: 380px; height: 860px; background: radial-gradient(ellipse 62% 50% at 28% 50%, rgba(8,8,10,.86) 0%, rgba(8,8,10,.62) 45%, rgba(8,8,10,0) 100%); }
#chap { left: 84px; top: 139px; writing-mode: vertical-rl; font: 600 ${CHAPTER.size}px/1 ${FONT_SERIF}; color: ${PALETTE.label}; letter-spacing: 4px; text-shadow: 0 2px 8px rgba(0,0,0,.5), 0 0 18px rgba(0,0,0,.75); }
#chapEn { left: 46px; top: 142px; writing-mode: vertical-rl; font: 600 20px/1 ${FONT_SANS}; color: ${PALETTE.labelEn}; letter-spacing: 6px; }
#src, #src2 { left: ${STAGE.w / 2}px; transform: translateX(-50%); white-space: nowrap; border-radius: 22px; background: rgba(0,0,0,.34); text-align: center; color: rgba(236,236,236,.78); text-shadow: 0 1px 4px rgba(0,0,0,.9); }
#src { padding: 3px 18px; top: ${SOURCE_LINE.top}px; font: 500 ${SOURCE_LINE.size}px/1.3 ${FONT_SANS}; }
#src2 { padding: 2px 16px; top: ${SOURCE_LINE.top + 44}px; font: 500 ${SOURCE_LINE.quoteSize}px/1.3 ${FONT_SANS}; }
#src:before, #src:after { content: ""; display: inline-block; width: 46px; height: 2px; background: rgba(236,236,236,.45); vertical-align: middle; margin: 0 14px; }
#sub { left: 40px; width: ${STAGE.w - 80}px; top: ${CAPTION.top}px; text-align: center; color: #fff; font: ${CAPTION.weight} ${CAPTION.size}px/1.1 ${FONT_SANS}; text-shadow: ${CAPTION.shadow}; white-space: nowrap; }
#fade { left: 0; top: 0; width: ${STAGE.w}px; height: ${STAGE.h}px; background: #000; opacity: 0; }`;
  el("style", null, document.head).textContent = css;
  const P = C.presenter || {};
  const A = el("div", "anchorLayer", null, "abs"); Object.assign(A.style, { left: 0, top: 0, width: STAGE.w + "px", height: STAGE.h + "px" });
  const wrap = el("div", "anchorWrap", A, "abs"); const box = el("div", "anchorBox", wrap, "abs");
  if (T.presenterReal) el("img", "anchorImg", box); else { const cv = el("canvas", "anchorCv", box, "abs"); cv.width = STAGE.w; cv.height = ANCHOR.h; }
  const tag = el("div", "phTag", A, "abs");
  tag.innerHTML = `${esc(P.label || "主播位 · 示意")}${P.note ? `<small>${esc(P.note)}</small>` : ""}`;
  if (T.presenterReal && !P.placeholder) tag.classList.add("hide");   // 真人素材不挂示意标签
  T.phTag = !tag.classList.contains("hide");
  const ins = el("div", "insert", A, "abs hide"); el("img", "insImg", ins);
  el("div", "insTag", A, "abs hide");
  el("div", "band", A, "abs"); el("div", "seam", A, "abs"); el("div", "logo", A, "abs").textContent = C.logo || "";
  const B = el("div", "bLayer", null, "abs hide"); Object.assign(B.style, { left: 0, top: 0, width: STAGE.w + "px", height: STAGE.h + "px" });
  const bed = el("div", "bed", B, "abs"); el("img", "bedImg", bed, "abs hide");
  const t3 = el("div", "t3", B, "abs hide"); el("img", "t3Img", t3);
  const t0 = el("div", "t0", B, "abs hide"); const t0in = el("div", "t0in", t0, "abs"); el("img", "t0Img", t0in, "shot");
  el("div", "dim", t0, "abs"); el("div", "t0shade", t0, "abs hide");
  el("div", "t0feather", B, "abs hide");
  const card = el("div", "card", B, "abs");
  for (const id of ["cardTitle", "cardEn", "cardNum", "cardSub", "cardSrc"]) el("div", id, card, "abs");
  const q = el("div", "quote", null, "abs hide");
  el("img", "qImg", q, "abs"); el("div", "qShade", q, "abs"); el("div", "qMark", q, "abs").textContent = "”"; el("div", "qText", q, "abs"); el("div", "qEn", q, "abs");
  const e = el("div", "end", null, "abs"); el("img", "endImg", e, "abs"); el("div", "bigA", e, "big"); el("div", "bigB", e, "big");
  el("div", "chapShade", null, "abs hide");
  el("div", "chapEn", null, "abs hide"); el("div", "chap", null, "abs hide");
  if (C.chapter_label) { $("chap").textContent = C.chapter_label.text || ""; $("chapEn").textContent = C.chapter_label.en || ""; }
  const pip = el("div", "pip", null, "abs hide");
  if (T.presenterReal) el("img", "pipImg", pip); else { const cv = el("canvas", "pipCv", pip); cv.width = PIP.d; cv.height = PIP.d; }
  el("div", "pipTag", null, "abs hide").textContent = "示意";
  el("div", "src", null, "abs hide"); el("div", "src2", null, "abs hide");
  el("div", "sub", null, "abs"); el("div", "fade", null, "abs");
  if (T.presenterReal) {   // 画中画裁圆：presenter.pip_crop = [x, y, 边长]（主播位坐标里的一块方区，默认脸部）
    const [px, py, ps] = P.pip_crop || [280, 460, 520]; const k = PIP.d / ps;
    Object.assign($("pipImg").style, { width: STAGE.w * k + "px", height: ANCHOR.h * k + "px", left: -px * k + "px", top: -py * k + "px", objectFit: "cover", objectPosition: P.position || "50% 35%" });
  }
}

// 截图镜头：截图 + 荧光笔（按 media.highlights[i] 的矩形，源像素）；素材缺失就画示意占位
function phHTML(title, note) { return `<div class="ph"><b>${esc(title)}</b><span>${esc(note)}</span></div>`; }
function buildShotBoxes() {
  for (const s of SHOTS) {
    if (s.kind !== "broll") continue;
    const m = MEDIA[s.media]; if (!m) throw new Error("镜头引用了不存在的素材槽：" + s.media);
    s.isShot = m.kind === "real_screenshot" || m.kind === "screen_still";
    if (!s.isShot && m.ok) continue;
    const band = s.layout === "band";
    const box = document.createElement("div"); box.className = "shot";
    if (!m.ok) {
      Object.assign(box.style, { width: (band ? STAGE.w : WINDOW.w) + "px", height: (band ? BAND.h : WINDOW.h) + "px" });
      box.innerHTML = phHTML("示意 · 素材缺失", `素材槽 ${s.media}\n${m.path || ""}`); s.scale = 1; s.oy = 0; s.ox = 0; s.missing = true;
    } else {
      const [sw, sh] = m.size; box.innerHTML = `<img src="${esc(m.url)}" style="width:${sw}px;height:${sh}px;display:block">`;
      const groups = m.highlights || []; const g = groups[s.highlight ?? -1];
      if (band) { s.scale = STAGE.w / sw; s.ox = 0; s.oy = -(s.offset_y || 0) * s.scale; }
      else { s.scale = WINDOW.w / sw; s.ox = 0; const r0 = g ? g[0] : [0, 0]; s.oy = g ? (s.focus_y ?? WINDOW.focusY) - r0[1] * s.scale : -(s.offset_y || 0) * s.scale; }
      s.hls = (g || []).map((r) => { const d = document.createElement("div"); d.className = "hl"; Object.assign(d.style, { left: r[0] - 4 + "px", top: r[1] - 2 + "px", height: r[3] + 4 + "px", width: "0px" }); box.appendChild(d); return { d, w: r[2] + 8 }; });
    }
    box.style.display = "none"; (band ? $("t3") : $("t0in")).appendChild(box); s.el = box;
  }
}
function hlSweep(sh, t) { // 荧光笔逐行扫过：每行 10 帧，S 形
  if (!sh.hls) return; let acc = sh.t0 + HIGHLIGHT.delay;
  for (const h of sh.hls) { const p = sCurve((t - acc) / (HIGHLIGHT.framesPerLine * F)); h.d.style.width = p * h.w + "px"; acc += HIGHLIGHT.framesPerLine * F; }
}

// ====================== 主播位 ======================
// 口播包络（示意剪影用）：词内起伏、词外归零，只由词时间决定
function speechEnv(t) {
  for (let i = 0; i < WORDS.length; i++) { const w = WORDS[i]; if (t >= w.t0 - 0.03 && t <= w.t1 + 0.05) return 0.45 + 0.4 * Math.abs(Math.sin(t * 17 + i * 1.3)); }
  return 0;
}
function drawSilhouette(cv, t, crop) {
  const g = cv.getContext("2d"); const Wc = cv.width;
  g.save(); g.clearRect(0, 0, cv.width, cv.height);
  if (crop) { const s = Wc / 520; g.scale(s, s); g.translate(-280, -460); }
  const bg = g.createLinearGradient(0, 0, 0, ANCHOR.h); bg.addColorStop(0, "#40352d"); bg.addColorStop(1, "#1c1916"); g.fillStyle = bg; g.fillRect(0, 0, STAGE.w, STAGE.h);
  for (let i = 0; i < 9; i++) { g.fillStyle = `rgba(${150 + (i * 37) % 60},${110 + (i * 23) % 40},${80 + (i * 17) % 30},0.13)`; g.fillRect(30 + i * 118, 140 + (i % 3) * 30, 92, 560); }
  g.fillStyle = "rgba(255,226,180,0.08)"; g.fillRect(0, 700, STAGE.w, 18);
  const sw = Math.sin(t * 1.3) * 5; g.translate(sw, 0);
  g.fillStyle = "#5b5048"; g.strokeStyle = "rgba(255,226,190,0.35)"; g.lineWidth = 6;
  g.beginPath(); g.ellipse(540, 660, 128, 160, 0, 0, Math.PI * 2); g.fill(); g.stroke();
  g.beginPath(); g.moveTo(250, 1586); g.bezierCurveTo(250, 1000, 400, 880, 540, 880); g.bezierCurveTo(680, 880, 830, 1000, 830, 1586); g.closePath(); g.fill(); g.stroke();
  const e = speechEnv(t);
  for (let i = 0; i < 7; i++) { const h = 16 + 120 * e * (0.55 + 0.45 * Math.abs(Math.sin(i * 1.7 + t * 9))); g.fillStyle = "rgba(255,255,255,0.55)"; g.fillRect(468 + i * 22, 1130 - h / 2, 12, h); }
  g.restore();
}
// 视频槽取帧：本地时间 lt（秒）→ .cache/frames/<id>/f00001.jpg …
function frameUrl(id, lt) { const m = MEDIA[id]; const k = clamp(Math.floor(lt * FPS + 1e-6), 0, m.frames - 1) + 1; return `${BASE}.cache/frames/${id}/f${String(k).padStart(5, "0")}.jpg`; }
const presenterUrl = (t) => frameUrl("__presenter", t);
// 照片 / 视频槽 → 某个 <img>
async function paintMedia(img, id, lt) { const m = MEDIA[id]; if (!m || !m.ok) return false; await setSrc(img, m.isVideo ? frameUrl(id, lt) : m.url); return true; }

// ====================== 渲染 ======================
async function renderAt(t) {
  window.__t = t;
  const sh = SHOTS.find((s) => t >= s.t0 && t < s.t1) || SHOTS[SHOTS.length - 1];
  const kind = sh.kind;
  const endOn = kind === "end";
  show("anchorLayer", kind === "anchor" || (endOn && t < T.dissolve + ENDING.dissolveFrames * F));
  show("bLayer", kind === "broll"); show("quote", kind === "quote");
  // ---- 主播位：只靠 1.20 倍数码跳切换景别，收尾可匀速慢推
  if (kind === "anchor" || endOn) {
    let z = sh.zoom === "tight" ? ANCHOR.jumpZoom : (sh.zoom || 1);
    if (sh.slow_push) z = z * (1 + sh.slow_push * (t - sh.t0));
    if (endOn) { const prev = SHOTS[SHOTS.indexOf(sh) - 1]; z = prev && prev.kind === "anchor" ? (prev.zoom === "tight" ? ANCHOR.jumpZoom : prev.zoom || 1) * (1 + (prev.slow_push || 0) * (sh.t0 - prev.t0)) : 1; }
    if (T.presenterReal) await setSrc($("anchorImg"), presenterUrl(t)); else drawSilhouette($("anchorCv"), t, false);
    $("anchorBox").style.transform = `scale(${z})`;
    show("phTag", T.phTag && !endOn);
    // 开场叠卡：7 帧先快后慢飞入回正
    const ins = kind === "anchor" && !!sh.insert && t >= sh.insIn;
    show("insert", ins); show("insTag", ins && t >= sh.tagAt);
    if (ins) {
      const e = easeOut((t - sh.insIn) / (INSERT.inFrames * F), INSERT.ease);
      $("insert").style.transform = `translate(${(1 - e) * INSERT.dx}px, ${(1 - e) * INSERT.dy}px) rotate(${(1 - e) * INSERT.tilt}deg) scale(${INSERT.scale0 + (1 - INSERT.scale0) * e})`;
      const okm = await paintMedia($("insImg"), sh.insert.media, t - sh.insIn);
      $("insImg").style.visibility = okm ? "visible" : "hidden";
      $("insTag").textContent = sh.insert.tag || "";
      $("insert").style.filter = t >= sh.tagAt && sh.insert.tag ? `brightness(${INSERT.dimAfterTag})` : "none";
    }
    show("band", !endOn); show("seam", !endOn); show("logo", !endOn);
    const hh = (endOn ? STAGE.h : ANCHOR.h) + "px"; $("anchorWrap").style.height = hh; $("anchorBox").style.height = hh;
    if (!T.presenterReal) $("anchorCv").style.height = hh;
  }
  // ---- B-roll 位：窗（t0，竖素材 / 截图）或横带（t3，横素材，上下垫同源模糊）
  if (kind === "broll") {
    const isWin = sh.layout !== "band"; show("t0", isWin); show("t0feather", isWin); show("t3", !isWin);
    for (const s of SHOTS) if (s.el) s.el.style.display = s === sh ? "block" : "none";
    const m = MEDIA[sh.media]; const lt = t - sh.t0 + (sh.from || 0);   // shot.from：从素材第几秒起放
    const pictureNoBox = !sh.el;   // 视频 / 照片
    show("t3Img", !isWin && pictureNoBox); $("t0Img").style.display = isWin && pictureNoBox ? "block" : "none";
    show("bedImg", !isWin && !sh.missing);
    if (!isWin) {
      if (pictureNoBox) { await paintMedia($("t3Img"), sh.media, lt); await paintMedia($("bedImg"), sh.media, lt); $("t3Img").style.transform = `scale(${1 + (sh.push || 0) * lt})`; }
      else if (!sh.missing) { await setSrc($("bedImg"), m.url); const z = 1 + (sh.push || 0) * lt; sh.el.style.transform = `translate(${sh.ox}px, ${sh.oy}px) scale(${sh.scale * z})`; hlSweep(sh, t); }
    }
    show("t0shade", isWin && !!sh.isShot && !sh.missing);
    if (isWin) {
      $("t0in").style.transform = `scale(${1 + (sh.push || 0) * lt})`;
      if (pictureNoBox) await paintMedia($("t0Img"), sh.media, lt);
      else if (!sh.missing) { sh.el.style.transform = `translate(${sh.ox}px, ${sh.oy}px) scale(${sh.scale})`; hlSweep(sh, t); }
    }
    // 数据卡：压暗 6 帧 → 数字 12 帧先快后慢（幂 1.7）→ 标题晚 3 帧、出处晚 5 帧；卡随下一次硬切消失
    const cd = sh.card; const cardOn = !!cd && t >= sh.cardAt;
    const pd = cardOn ? clamp((t - sh.cardAt) / (DATA_CARD.dimFrames * F)) : 0;
    $("t3").style.filter = cd ? `brightness(${1 - (1 - DATA_CARD.dimTo) * pd})` : "none";
    $("t0in").style.filter = cd && isWin ? `brightness(${1 - (1 - DATA_CARD.dimTo) * pd})` : "none";
    $("card").style.opacity = cardOn ? "1" : "0";
    if (cardOn) {
      const k = clamp((t - sh.cardAt) / (DATA_CARD.countFrames * F)); const from = cd.from ?? 0, to = cd.to;
      const dec = cd.decimals || 0; const v = (from + (to - from) * easeOut(k, DATA_CARD.countPow)).toFixed(dec);
      $("cardNum").innerHTML = `${esc(v)}${cd.unit ? `<i>${esc(cd.unit)}</i>` : ""}`;
      $("cardTitle").textContent = cd.title || ""; $("cardEn").textContent = cd.en || ""; $("cardSub").textContent = cd.sub || ""; $("cardSrc").textContent = cd.source || "";
      const ti = String(clamp((t - sh.cardAt - DATA_CARD.titleDelay * F) / (4 * F)));
      $("cardTitle").style.opacity = ti; $("cardEn").style.opacity = ti;
      $("cardSub").style.opacity = String(clamp((t - sh.cardAt - DATA_CARD.subDelay * F) / (5 * F)));
      $("cardSrc").style.opacity = String(clamp((t - sh.cardAt - DATA_CARD.srcDelay * F) / (4 * F)));
    }
  }
  // ---- 引语版式：硬切进来引号已在；说到原话时逐字打出，3–4 帧一字，每行缩进成阶梯
  if (kind === "quote") {
    const okm = await paintMedia($("qImg"), sh.media, t - sh.t0); $("qImg").style.visibility = okm ? "visible" : "hidden";
    $("qImg").style.transform = `scale(${1.04 + QUOTE.push * (t - sh.t0)})`;
    const lines = sh.lines || []; const chars = lines.join("").replace(/ /g, "").length;
    let n = 0; const dt = t - T.qType; if (dt >= 0) { const fr = Math.floor(dt * FPS + 1e-6); n = Math.min(chars, Math.floor(fr / QUOTE.framesPerChar) + 1); }
    let left = n, html = "";
    lines.forEach((ln, i) => { let out = ""; for (const c of [...ln]) { if (c === " ") { out += " "; continue; } if (left > 0) { out += esc(c); left--; } } html += `<div style="margin-left:${i * QUOTE.indent}px">${out || "&nbsp;"}</div>`; });
    $("qText").innerHTML = html;
    $("qEn").innerHTML = esc(sh.en || "").replace(/\n/g, "<br>");
    const tDone = T.qType + (chars * QUOTE.framesPerChar) / FPS;
    $("qEn").style.opacity = String(clamp((t - tDone - 2 * F) / (5 * F)));
  }
  // ---- 收尾：撤底部黑条（第 1 帧），再 7 帧先慢后快叠化到满屏象征画面
  if (endOn) {
    const p = clamp((t - T.dissolve) / (ENDING.dissolveFrames * F));
    $("end").style.opacity = String(easeIn(p, 2));
    const okm = await paintMedia($("endImg"), sh.media, t - sh.t0); $("endImg").style.visibility = okm ? "visible" : "hidden";
    $("endImg").style.transform = `scale(${1.03 + ENDING.push * (t - T.dissolve)})`;
    const big = sh.big || []; $("bigA").textContent = big[0] || ""; $("bigB").textContent = big[1] || "";
  } else $("end").style.opacity = "0";
  // ---- 画中画头像：B-roll 和引语版式里在，1 帧硬出硬收（只跟口播，无入场动画）
  const pipOn = kind === "broll" || kind === "quote";
  show("pip", pipOn); show("pipTag", pipOn && T.phTag);
  if (pipOn) { if (T.presenterReal) await setSrc($("pipImg"), presenterUrl(t)); else drawSilhouette($("pipCv"), t, true); }
  // ---- 竖排概念标签：挂在横带 B-roll 左上；第一次 6 帧模糊淡入，之后直接出现，切回主播就藏
  const chapOn = T.chap != null && kind === "broll" && sh.layout === "band" && !sh.card && t >= T.chap && !sh.no_label;
  show("chap", chapOn); show("chapEn", chapOn); show("chapShade", chapOn);
  if (chapOn) { const p = clamp((t - T.chap) / (CHAPTER.blurFrames * F)); $("chap").style.filter = `blur(${(1 - p) * 10}px)`; $("chap").style.opacity = String(p); $("chapEn").style.opacity = String(p); }
  // ---- 出处行：每个真实素材一行；示意素材写"示意"
  let srcTxt = "";
  const badge = (id) => (MEDIA[id] ? (MEDIA[id].ok ? MEDIA[id].badge || "" : "示意 · 素材缺失") : "");
  if (kind === "broll" || kind === "quote") srcTxt = badge(sh.media);
  if (kind === "broll" && sh.card && sh.card.badge) srcTxt = sh.card.badge;
  if (endOn && t >= T.dissolve + ENDING.dissolveFrames * F) srcTxt = badge(sh.media);
  if (kind === "anchor" && sh.insert && t >= sh.insIn) srcTxt = badge(sh.insert.media);
  show("src", !!srcTxt); $("src").textContent = srcTxt;
  $("src").style.fontSize = (kind === "quote" ? SOURCE_LINE.quoteSize : SOURCE_LINE.size) + "px";
  show("src2", kind === "quote" && !!sh.source2); if (kind === "quote") $("src2").textContent = sh.source2 || "";
  // ---- 字幕：整句硬切出现，收尾叠化完成后撤
  const sub = SUBS.find((s) => t >= s.t0 && t < s.t1);
  const subOff = endOn && t >= T.dissolve + ENDING.dissolveFrames * F;
  $("sub").textContent = sub && !subOff ? sub.text : "";
  // ---- 片尾渐黑 7 帧
  $("fade").style.opacity = String(clamp((t - T.fade) / (ENDING.fadeFrames * F)));
}
window.renderAt = renderAt;
load().catch((e) => { console.log("载入失败：" + (e.stack || e)); window.loadError = String(e); });
