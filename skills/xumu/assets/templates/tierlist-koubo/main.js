// 梯队榜口播（tierlist-koubo）模板引擎。
// 来自样片 v2.1（2026-11-29）的 main.js：HTML 平面分层逐帧确定性渲染，window.renderAt(t) 只由 t 决定画面（async，要 await）。
// 内容全在 content.json（?content=相对模板目录的路径，默认 example/content.json）；风格全在下面的常量里。
"use strict";

// ====================== 风格常量（对应 style.json；做新片时不要改） ======================
// spec.palette / brief.material：梯队五色只在榜上；全片唯一强调色是一族暖金；红只给红框和否定
const PALETTE = {
  tiers: ["#E5464C", "#F08A2E", "#F2C84B", "#6FCE96", "#7989A4"], tierText: "#25100F",
  gold: "#F4C253", capGold: "#E3BE60", capStroke: "#C9B075", capPill: "#C9A24E", dots: "#F7C44F", pipRing: "#EAC260",
  capBg: "#14141A", rowBg: "#1C1D22", board: ["#0d0b0d", "#050407"], card: ["#282624", "#0B0808"],
  cardGold: "#F3C352", cardWhite: "#F8F2EC", underline: "#F0C66A",
  cream: "#F5EAE4", creamText: "#181411", labelRed: "#FF6848", redbox: "#FF704D",
  bigCream: "#F6EFE8", bigGold: "#F6C250", bigShadow: "#190D0A",
  chipBg: "#3B3023", chipBorder: "#827152", chipStat: "#E8C46A", chipHlBg: "#4a3c1f",
  subStroke: "#020103", titleWhite: "#FDF9F4", titleGold: "#E4B74A",
};
// spec.fonts：Noto Sans SC 900 / 700–800（按字体名引用，不带字体文件）
const FONT = '"Noto Sans SC", "Source Han Sans SC", "Microsoft YaHei", "PingFang SC", sans-serif';
const STAGE = { w: 1920, h: 1080 };
const TIER_NAMES = ["夯", "顶级", "人上人", "NPC", "拉完了"];
// brief.scene ③ 梯队榜：x 544–1545，第一行顶 y 287、行高 114、行间 13，左侧色块宽 169
const BOARD = { x: 544, w: 1001, row0: 287, rowH: 114, gap: 13, tierW: 169, titleTop: 160, subTop: 224, chipH: 66 };
// signature_moves[0] 落格：上一行交界处 2 帧淡入、9 帧下落 71 px、先慢后快急停、不回弹
const DROP = { leadFrames: 11, fadeFrames: 2, fallFrames: 9, fallPx: 71, pow: 2.2 };
// signature_moves[1] 唯一的夯：1.35 倍出现在右上方，6 帧缩进格子，落定整行刷暖金约 12 帧衰减
const HANG = { frames: 6, scale0: 1.35, dx: 90, dy: -60, flash: 0.5, decayFrames: 5 };
// signature_moves[2] 汇总榜：五行错 0/0/2/5/7 帧从左滑入 86 px、4 帧到位；点到哪个加金框 1.1→1 倍 5 帧
const SUMMARY = { stagger: [0, 0, 2, 5, 7], slideFrames: 4, slidePx: 86, fadeFrames: 16, titleFrames: 10, hlFrames: 5, hlScale: 1.1 };
// signature_moves[3] 黑场报幕卡：金「第 N 个」+ 白章节名 + 金下划线；进 5 帧、出场金字残影多留 6 帧
const CARD = { titleTop: 455, size: 119, underlineTop: 640, ghostFrames: 6 };
// motion：换版式叠化 6–10 帧匀速（按镜头类型的默认帧数）
const DISSOLVE = { presenter: 8, card: 5, evidence: 10, board: 8 };
// signature_moves[5] 画中画：圆心 (268,720)、直径 356、金描边 6，全片不变；底层叠化后晚 3 帧、4 帧浮出 1.15→1
const PIP = { cx: 268, cy: 720, d: 356, ring: 6, delayFrames: 3, inFrames: 4, scale0: 1.15, outToPresenter: 10, outToCard: 5 };
// signature_moves[5] 证据：截图叠化完 10 帧推到 1.1 倍；红框 2 帧淡入 1.12→1；红框下 2.4 倍放大小卡；底部压暗 380 px
const EVIDENCE = { pushFrames: 10, push: 1.10, redboxFrames: 2, redboxScale0: 1.12, redboxSettleFrames: 5, mag: 2.4, magDelayFrames: 3, magFrames: 6, shadeH: 380 };
// signature_moves[4] 章节胶囊：回来 9 帧从左长出；直接换字时缩回 6 帧
const CAPSULE = { x: 34, y: 30, h: 86, growFrames: 9, shrinkFrames: 6, fadeFrames: 5 };
// signature_moves[6] 关键词标签列：高 58、行距 78，比词早约 0.3 s，淡入 3 帧 + 右滑 34 px 6 帧
const LABEL = { x: 34, top: 132, rowH: 78, h: 58, fadeFrames: 3, slideFrames: 6, slidePx: 34 };
// captions.emphasis 大字：米白 + 暖金两色、近黑硬投影；钩子逐字砸入、片尾整组 1.5 倍缩到位
const BIG = { size: 162, shadow: "5px 5px 0", charFrames: 4, charStaggerFrames: 2, charScale0: 1.35, blur: 8, popFrames: 5, popScale0: 1.5, outFrames: 4, underlineW: 560 };
// signature_moves[7] 钩子：白场 11 帧；日期胶囊 7 帧冲过 83 px、回弹 −41、23 帧落定（全片唯一过冲）；计数 34 帧 easeInOutCubic 只走 20 帧就乱码 10 帧
const HOOK = {
  whiteFrames: 11, whiteAlpha: 0.6, capsuleKeys: [[0, -700], [7, 83], [16, -41], [23, 0]], capsuleW: 440,
  panel: { x: 420, y: 150, w: 1400, h: 560, frames: 15, overshoot: 1.012, settleFrames: 3, rowTop: 86, rowStep: 92, rowH: 82, tierW: 150 },
  candStaggerFrames: 11, thumbs: { x: 1290, y: 120, dy: 50, w: 420, h: 236, staggerFrames: 5, frames: 5, tilt: 2.2 },
  countFrames: 34, countStopFrames: 20, scrambleFrames: 10, flipFrames: 4,
};
// captions.running：白 800、字形高 47、近黑描边、底部居中单行
const CAPTION = { top: 938, size: 52, weight: 800, stroke: 7, lead: 0.05, tail: 0.5, lastTail: 0.6 };

// ====================== 工具 ======================
const Q = new URLSearchParams(location.search);
const CONTENT_URL = Q.get("content") || "example/content.json";
const BASE = CONTENT_URL.replace(/[^/]*$/, "");
let FPS = 30, F = 1 / 30;
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x));
const lin = (t, a, d) => clamp((t - a) / d);
const eOut = (p, k = 2) => 1 - Math.pow(1 - p, k);
const eIn = (p, k = 2) => Math.pow(p, k);
const eIO3 = (p) => (p < 0.5 ? 4 * p * p * p : 1 - Math.pow(-2 * p + 2, 3) / 2);
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const stage = document.getElementById("stage");
function el(tag, cls, parent, html) { const e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; (parent || stage).appendChild(e); return e; }
const css = (e, o) => { for (const k in o) e.style[k] = o[k]; };
async function setSrc(img, url) { if (img.getAttribute("src") !== url) { img.setAttribute("src", url); await img.decode().catch(() => {}); } }

let C; const PH = {}, MEDIA = {}, SHOTS = [], T = {}, L = {}; let WORDS = [];

// 时间引用：数字（秒），或 {"p":"p04"} 句首、{"p":"p04","sub":1} 第 2 条字幕、{"p":"p04","w":"人上人","n":1} 词起点（"edge":"end" 取词尾）、
// {"p":"p11","edge":"end"} 句尾、{"shot":2} 第 3 个镜头开始叠化、{"shot":2,"edge":"in"} 叠化完成；都可加 "offset"（秒）/ "frames"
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
  } else if (r.shot != null) { const s = SHOTS[r.shot]; if (!s) throw new Error("没有第 " + r.shot + " 个镜头"); t = s.a + (r.edge === "in" ? s.din : 0); }
  else throw new Error("看不懂的时间引用 " + JSON.stringify(r));
  return t + (r.offset || 0) + (r.frames || 0) * F;
}

// ====================== 载入 ======================
async function init() {
  C = await (await fetch(CONTENT_URL)).json();
  FPS = C.meta.fps || 30; F = 1 / FPS;
  for (const p of C.phrases) { PH[p.id] = p; WORDS = WORDS.concat(p.words || []); }
  await loadFonts();
  const slots = { ...(C.media || {}) };
  const P = C.presenter || {};
  if (P.video) slots.__presenter = { path: P.video, kind: "presenter" };
  if (P.cutout) slots.__cutout = { path: P.cutout, kind: "presenter_cutout" };
  for (const [id, m] of Object.entries(slots)) {
    const isVideo = /\.(mp4|mov|webm|mkv|m4v)$/i.test(m.path || "");
    const info = { ...m, id, isVideo, ok: false };
    if (isVideo) { const r = await fetch(`${BASE}.cache/frames/${id}/info.json`).catch(() => null); if (r && r.ok) { const j = await r.json(); Object.assign(info, { frames: j.frames, ext: j.ext || "jpg", ok: true }); } }
    else if (m.path) { const r = await fetch(BASE + m.path, { method: "HEAD" }).catch(() => null); info.ok = !!(r && r.ok); info.url = BASE + m.path; }
    if (!info.ok) console.log(`素材缺失，画示意占位：${id}（${m.path || "无路径"}）${isVideo ? "——先跑 node render.mjs prep" : ""}`);
    MEDIA[id] = info;
  }
  T.real = !!(MEDIA.__presenter && MEDIA.__presenter.ok);
  T.cutout = !!(MEDIA.__cutout && MEDIA.__cutout.ok);
  T.phLabel = !T.real || !!P.placeholder;

  // 镜头表：type = presenter（主播全屏）/ card（黑场报幕卡）/ evidence（真实截图、录屏全屏 + 左下圆）/ board（梯队榜）
  for (const s of C.shots) {
    const din = s.din_frames != null ? s.din_frames * F : (SHOTS.length ? DISSOLVE[s.type] * F : 0);
    SHOTS.push({ ...s, a: tm(s.at), din });
  }
  T.duration = C.meta.duration;
  SHOTS.forEach((s, i) => { s.next = SHOTS[i + 1]; });
  T.items = (C.items || []).map((it) => ({ ...it, hang: it.hang ?? it.tier === 0, land: tm(it.land), hlAt: tm(it.highlight_at) }));
  T.labels = (C.labels || []).map((l) => ({ ...l, on: tm(l.on), off: l.off == null ? 1e9 : tm(l.off) }));
  T.caps = (C.capsule || []).map((e) => ({ ...e, on: tm(e.on), off: e.off == null ? 1e9 : tm(e.off) }));
  for (const s of SHOTS) if (s.type === "evidence") {
    const m = MEDIA[s.media]; if (!m) throw new Error("镜头引用了不存在的素材槽：" + s.media);
    s.redAt = m.redbox ? tm(m.redbox_at ?? { shot: SHOTS.indexOf(s), edge: "in", frames: 6 }) : null;
    if (m.isVideo) { const pl = m.play || {}; s.playStart = tm(pl.start ?? { shot: SHOTS.indexOf(s) }); s.playFrom = pl.from || 0; s.playSpeed = pl.speed || 1; }
  }
  const H = C.hook || {};
  T.hook = !!C.hook;
  if (T.hook) {
    T.hookEnd = tm(H.end); T.hookOff = tm(H.off ?? H.end); T.panel = H.panel_at != null ? tm(H.panel_at) : null;
    T.thumbs = (H.thumbs && H.thumbs.media || []).map((_, i) => tm(H.thumbs.at) + i * HOOK.thumbs.staggerFrames * F);
    const cp = H.capsule || {};
    T.capIn = tm(cp.in ?? 0.1); T.flip = cp.flip != null ? tm(cp.flip) : null;
    if (T.flip != null) { T.countA = T.flip + 7 * F; T.countB = T.countA + HOOK.countStopFrames * F; T.scrEnd = T.countB + HOOK.scrambleFrames * F; }
    T.hookLabs = (H.labels || []).map((l) => ({ ...l, on: tm(l.on) }));
  }
  T.bigs = (C.bigs || []).map((b) => ({ ...b, parts: b.parts.map((p) => ({ ...p, at: tm(p.at) })), off: b.off == null ? 1e9 : tm(b.off), ulAt: b.underline_at != null ? tm(b.underline_at) : null }));
  // 字幕：每句 subs 逐条硬切；句首前 0.05 s 出，句尾最多留 0.5 s
  T.subs = [];
  C.phrases.forEach((p, i) => {
    const nx = C.phrases[i + 1]; const b = nx ? Math.min(nx.t0 - CAPTION.lead, p.t1 + CAPTION.tail) : p.t1 + CAPTION.lastTail;
    p.subs.forEach((u, j) => T.subs.push({ text: u.text, a: (j === 0 ? Math.min(p.t0, u.t0) : u.t0) - CAPTION.lead, b: j + 1 < p.subs.length ? p.subs[j + 1].t0 - CAPTION.lead : b }));
  });
  // 每个视频槽要切多大的帧（render.mjs prep 读它）：全屏 cover
  window.mediaBoxes = Object.fromEntries(Object.keys(slots).map((id) => [id, [STAGE.w, STAGE.h]]));
  build();
  await document.fonts.ready;
  await Promise.all([...stage.querySelectorAll("img")].filter((i) => i.getAttribute("src")).map((i) => i.decode().catch(() => {})));
  window.sceneInfo = { duration: T.duration, fps: FPS, size: [STAGE.w, STAGE.h], shots: SHOTS.map(({ type, media, a, din }) => ({ type, media, a: +a.toFixed(3), din: +din.toFixed(3) })) };
  window.ready = true;
}
async function loadFonts() {
  const f = C.fonts || {};
  if (f.sans) { const ff = new FontFace("Noto Sans SC", `url(${BASE + f.sans})`, { weight: "100 900" }); document.fonts.add(await ff.load()); }
  await Promise.all([`800 52px ${FONT}`, `900 162px ${FONT}`, `700 31px ${FONT}`, `500 23px ${FONT}`].map((x) => document.fonts.load(x, "示意第个AI0").catch(() => {})));
}

// ====================== DOM 与样式（由风格常量生成） ======================
function styleSheet() {
  return `
#stage { position: relative; width: ${STAGE.w}px; height: ${STAGE.h}px; overflow: hidden; background: #000; font-family: ${FONT}; color: #fff; }
.layer { position: absolute; left: 0; top: 0; width: ${STAGE.w}px; height: ${STAGE.h}px; overflow: hidden; }
.room { background: radial-gradient(ellipse 900px 700px at 22% 30%, rgba(214,178,140,.55), rgba(0,0,0,0) 70%), linear-gradient(180deg, #7b665a 0%, #5d4c42 55%, #3f332c 100%); }
.blinds { position:absolute; left:1330px; top:0; width:590px; height:1080px; opacity:.55; filter: blur(5px);
  background: repeating-linear-gradient(90deg, rgba(255,236,200,.55) 0 22px, rgba(60,45,35,0) 22px 46px), linear-gradient(90deg, rgba(60,40,30,.6), rgba(255,230,190,.25)); }
.frame { position:absolute; left:120px; top:150px; width:330px; height:430px; border:10px solid #3a2c22; background: linear-gradient(135deg,#6d5a48,#4f4033); opacity:.6; filter: blur(3px); }
.pres { position:absolute; left:0; top:0; width:${STAGE.w}px; height:${STAGE.h}px; object-fit: cover; }
.ph-badge { position:absolute; right:34px; top:34px; padding:8px 18px; border-radius:22px; background: rgba(20,20,26,.78); border:1px solid rgba(255,255,255,.28); font-size:24px; font-weight:600; color:#e9e4dc; letter-spacing:1px; white-space: nowrap; }
.shot { position:absolute; left:0; top:0; width:${STAGE.w}px; height:${STAGE.h}px; transform-origin: 0 0; }
.shot img.full { width:${STAGE.w}px; display:block; }
.shot img.video { width:${STAGE.w}px; height:${STAGE.h}px; object-fit: cover; display:block; }
.mag { position:absolute; overflow:hidden; border:5px solid ${PALETTE.redbox}; border-radius:10px; box-sizing:border-box; background:#fff; box-shadow: 0 10px 30px rgba(0,0,0,.45); transform-origin: 100% 0; }
.mag img { position:absolute; max-width: none; }
.redbox { position:absolute; border:5px solid ${PALETTE.redbox}; border-radius:8px; box-sizing:border-box; }
.sgrad { position:absolute; left:0; bottom:0; width:${STAGE.w}px; height:${EVIDENCE.shadeH}px; background: linear-gradient(180deg, rgba(0,0,0,0) 0%, rgba(0,0,0,.55) 45%, rgba(0,0,0,.8) 100%); }
.src { position:absolute; right:34px; top:34px; padding:8px 16px; border-radius:8px; background: rgba(16,16,22,.84); border:1px solid rgba(255,255,255,.22); font-size:23px; font-weight:500; color:#f1ede6; white-space: nowrap; }
.phpage { width:100%; height:100%; background: repeating-linear-gradient(45deg,#e4e4e8 0 26px,#ececf0 26px 52px); display:flex; flex-direction:column; align-items:center; justify-content:center; color:#6b6b74; }
.phpage b { font-size:150px; font-weight:900; letter-spacing:20px; } .phpage span { font-size:38px; font-weight:600; margin-top:10px; }
.board { background: radial-gradient(ellipse 1100px 800px at 50% 45%, ${PALETTE.board[0]} 0%, ${PALETTE.board[1]} 70%); }
.ttl { position:absolute; font-weight:800; white-space:nowrap; }
.sub2 { position:absolute; color:#8a857f; font-weight:500; white-space:nowrap; }
.row { position:absolute; height:${BOARD.rowH}px; background:${PALETTE.rowBg}; border-radius:6px; overflow:hidden; }
.tier { position:absolute; left:0; top:0; width:${BOARD.tierW}px; height:${BOARD.rowH}px; display:flex; align-items:center; justify-content:center; color:${PALETTE.tierText}; font-weight:900; font-size:41px; white-space: nowrap; }
.flash { position:absolute; left:${BOARD.tierW}px; top:0; right:0; bottom:0; background:${PALETTE.gold}; opacity:0; }
.chip { position:absolute; height:${BOARD.chipH}px; padding:0 22px; border-radius:9px; background:${PALETTE.chipBg}; border:2px solid ${PALETTE.chipBorder}; display:flex; align-items:center; gap:14px; font-size:31px; font-weight:700; color:#F3ECE0; white-space:nowrap; box-sizing:border-box; }
.chip i { font-style:normal; color:${PALETTE.chipStat}; font-weight:600; font-size:27px; }
.chip.hl { background:${PALETTE.chipHlBg}; border:3px solid ${PALETTE.gold}; box-shadow: 0 0 22px rgba(244,194,83,.55); }
.cand { position:absolute; height:52px; padding:0 18px; border-radius:8px; background:#2A2B30; border:2px solid #4a4a52; display:flex; align-items:center; font-size:27px; font-weight:700; color:#ece7df; white-space:nowrap; box-sizing:border-box; }
.pip { position:absolute; width:${PIP.d}px; height:${PIP.d}px; border-radius:50%; overflow:hidden; box-shadow: 0 0 0 ${PIP.ring}px ${PALETTE.pipRing}, 0 0 30px 6px rgba(60,55,50,.55); background:#3f332c; }
.pip .inner { position:absolute; left:0; top:0; width:${STAGE.w}px; height:${STAGE.h}px; transform-origin:0 0; }
.pip .tag { position:absolute; left:0; right:0; bottom:26px; text-align:center; font-size:22px; font-weight:700; color:rgba(255,255,255,.8); }
.card { background: radial-gradient(ellipse 900px 700px at 8% 6%, ${PALETTE.card[0]} 0%, ${PALETTE.card[1]} 60%); }
.cardt { position:absolute; left:0; width:${STAGE.w}px; top:${CARD.titleTop}px; text-align:center; font-size:${CARD.size}px; font-weight:800; white-space:nowrap; letter-spacing:2px; }
.uline { position:absolute; height:7px; background:${PALETTE.underline}; top:${CARD.underlineTop}px; }
.cap { position:absolute; left:${CAPSULE.x}px; top:${CAPSULE.y}px; height:${CAPSULE.h}px; border-radius:${CAPSULE.h / 2}px; background:${PALETTE.capBg}; border:3px solid ${PALETTE.capStroke}; box-sizing:border-box; overflow:hidden; white-space:nowrap; }
.cap .bar { position:absolute; left:26px; top:27px; width:6px; height:26px; border-radius:3px; background:${PALETTE.gold}; }
.cap .in { position:absolute; left:46px; top:0; height:80px; display:flex; align-items:center; gap:16px; font-size:38px; font-weight:800; }
.cap .g { color:${PALETTE.capGold}; border:3px solid ${PALETTE.capPill}; border-radius:26px; padding:0 16px; height:48px; line-height:46px; font-size:32px; box-sizing:border-box; }
.cap .w { color:#F8F5EE; } .cap .dots { color:${PALETTE.dots}; font-size:26px; letter-spacing:6px; font-weight:400; padding-right:28px; }
.cap .small { font-size:22px; color:#cfc8bb; font-weight:600; line-height:1.1; }
.lab { position:absolute; left:${LABEL.x}px; height:${LABEL.h}px; border-radius:${LABEL.h / 2}px; display:flex; align-items:center; gap:10px; padding:0 24px 0 22px; font-size:31px; font-weight:700; white-space:nowrap; box-sizing:border-box; box-shadow: 0 3px 10px rgba(0,0,0,.35); overflow:hidden; border:2px solid rgba(0,0,0,.08); }
.lab .lb { width:6px; height:26px; border-radius:3px; flex:none; } .lab .ic { width:30px; height:30px; flex:none; }
.lab.cream { background:${PALETTE.cream}; color:${PALETTE.creamText}; } .lab.cream .lb { background:#E0A93A; }
.lab.gold { background:${PALETTE.gold}; color:#1d1408; } .lab.gold .lb { background:#1d1408; }
.lab.red { background:${PALETTE.labelRed}; color:#fff; } .lab.red .lb { background:#fff; }
.big { position:absolute; font-size:${BIG.size}px; font-weight:900; white-space:nowrap; text-shadow: ${BIG.shadow} ${PALETTE.bigShadow}; }
.big span { display:inline-block; }
.bcream { color:${PALETTE.bigCream}; } .bgold { color:${PALETTE.bigGold}; }
.bigul { position:absolute; height:9px; background:${PALETTE.bigGold}; box-shadow: 3px 3px 0 ${PALETTE.bigShadow}; }
.thumb { position:absolute; width:${HOOK.thumbs.w}px; height:${HOOK.thumbs.h}px; border:5px solid #fff; border-radius:6px; overflow:hidden; box-shadow: 0 8px 24px rgba(0,0,0,.5); background:#fff; }
.thumb img { position:absolute; max-width:none; }
.subt { position:absolute; left:0; width:${STAGE.w}px; top:${CAPTION.top}px; text-align:center; font-size:${CAPTION.size}px; font-weight:${CAPTION.weight}; color:#fff; white-space:nowrap;
  -webkit-text-stroke: ${CAPTION.stroke}px ${PALETTE.subStroke}; paint-order: stroke fill; text-shadow: 0 3px 10px rgba(0,0,0,.55); }
#white { background:#fff; }`;
}

// 主播位（示意）：画的剪影，不是人脸
const SILT = `<svg width="1920" height="1080" viewBox="0 0 1920 1080">
<defs><linearGradient id="sg" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#8e8883"/><stop offset="1" stop-color="#4b4744"/></linearGradient>
<linearGradient id="rim" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="rgba(255,226,186,.55)"/><stop offset=".25" stop-color="rgba(255,226,186,0)"/></linearGradient></defs>
<g><path d="M548 1080 C 560 860, 640 760, 800 720 C 860 706, 890 690, 896 640 L 1024 640 C 1030 690, 1060 706, 1120 720 C 1280 760, 1360 860, 1372 1080 Z" fill="url(#sg)"/>
<rect x="890" y="540" width="140" height="130" rx="50" fill="#6a6561"/>
<ellipse cx="960" cy="330" rx="150" ry="190" fill="url(#sg)"/>
<path d="M548 1080 C 560 860, 640 760, 800 720 C 860 706, 890 690, 896 640 L 1024 640 C 1030 690, 1060 706, 1120 720 C 1280 760, 1360 860, 1372 1080 Z" fill="url(#rim)"/>
<ellipse cx="960" cy="330" rx="150" ry="190" fill="url(#rim)"/>
<text x="960" y="352" text-anchor="middle" font-size="64" font-weight="800" fill="rgba(255,255,255,.30)" font-family="${FONT.replace(/"/g, "'")}">示意</text></g></svg>`;
// 坑：多份 SVG 共用渐变 id 时，第一份在隐藏层里会让别的也画不出来——每份换独立 id
let silN = 0; const silSvg = () => { silN++; return SILT.replaceAll('"sg"', `"sg${silN}"`).replaceAll("#sg)", `#sg${silN})`).replaceAll('"rim"', `"rim${silN}"`).replaceAll("#rim)", `#rim${silN})`); };
function buildRoom(parent) { el("div", "layer room", parent); el("div", "frame", parent); el("div", "blinds", parent); }

const ICON = {
  star: `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"><path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1-4.4-4.3 6.1-.9z"/></svg>`,
  code: `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M8 7l-5 5 5 5M16 7l5 5-5 5"/></svg>`,
  cal: `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><rect x="3.5" y="5" width="17" height="15" rx="2.5"/><path d="M3.5 10h17M8 3v4M16 3v4"/></svg>`,
  fire: `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linejoin="round"><path d="M12 3c1 4 5 5 5 10a5 5 0 0 1-10 0c0-3 2-4 2-7 1.5 1 2 2 2 3 1-1 1-4 1-6z"/></svg>`,
  warn: `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"><path d="M12 3l10 18H2z"/><path d="M12 10v5M12 18h.01"/></svg>`,
  lock: `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><rect x="4.5" y="10.5" width="15" height="10" rx="2"/><path d="M8 10.5V7.5a4 4 0 0 1 8 0v3"/></svg>`,
  coin: `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><circle cx="12" cy="12" r="8.5"/><path d="M12 7.5v9M9.5 9.5h4a2 2 0 0 1 0 4h-3a2 2 0 0 0 0 4h4" stroke-linecap="round"/></svg>`,
  chart: `<svg class="ic" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round"><path d="M5 20V11M12 20V5M19 20v-7"/></svg>`,
};
const capHTML = (e) => `<span class="g">${esc(e.g)}</span><span class="w">${esc(e.w)}</span>${e.dots ? `<span class="dots">${esc(e.dots)}</span>` : ""}`;
const phPage = (title, note, extra = "") => `<div class="phpage" ${extra}><b>${esc(title)}</b><span>${esc(note)}</span></div>`;

function build() {
  el("style", null, document.head, styleSheet());
  const P = C.presenter || {};
  // ---- 底层：主播位（含钩子面板）
  L.P = el("div", "layer");
  if (T.real) { L.presImg = el("img", "pres", L.P); L.presImg.style.objectPosition = P.position || "50% 40%"; } else buildRoom(L.P);
  L.hook = el("div", "layer", L.P); if (T.hook) buildHookPanel(L.hook);
  if (T.real) { if (T.cutout) { L.cutImg = el("img", "pres", L.P); L.cutImg.style.objectPosition = P.position || "50% 40%"; } }
  else L.sil = el("div", "layer", L.P, silSvg());
  L.phBadge = el("div", "ph-badge", L.P, esc(P.label || "主播位 · 示意（本片无真人出镜素材）")); if (!T.phLabel) L.phBadge.style.display = "none";
  // ---- 证据层：每个 evidence 镜头的素材槽一层（同槽共用）
  L.S = {};
  for (const s of SHOTS) if (s.type === "evidence" && !L.S[s.media]) L.S[s.media] = buildEvidence(s.media);
  // ---- 梯队榜、黑场卡
  L.T = el("div", "layer board"); buildBoard(L.T);
  L.C = el("div", "layer card");
  L.cardT = el("div", "cardt", L.C); L.cardG = el("span", "", L.cardT); L.cardG.style.color = PALETTE.cardGold; L.cardW = el("span", "", L.cardT); L.cardW.style.color = PALETTE.cardWhite;
  L.uline = el("div", "uline", L.C);
  L.ghost = el("div", "cardt"); L.ghostG = el("span", "", L.ghost); L.ghostG.style.color = PALETTE.cardGold; L.ghostW = el("span", "", L.ghost); L.ghostW.style.visibility = "hidden";
  // ---- 画中画（全片同一位置同一大小）
  L.pip = el("div", "pip"); css(L.pip, { left: PIP.cx - PIP.d / 2 + "px", top: PIP.cy - PIP.d / 2 + "px" });
  const inner = el("div", "inner", L.pip);
  const [px, py, ps] = P.pip_crop || [604, 80, 712]; const k = PIP.d / ps;
  inner.style.transform = `translate(${-px * k}px,${-py * k}px) scale(${k})`;
  if (T.real) { L.pipImg = el("img", "pres", inner); L.pipImg.style.objectPosition = P.position || "50% 40%"; } else { buildRoom(inner); el("div", "layer", inner, silSvg()); }
  if (T.phLabel) el("div", "tag", L.pip, "主播位 · 示意");
  // ---- 钩子缩略图（真实截图裁切）
  L.thumbs = [];
  if (T.hook && C.hook.thumbs) {
    const TH = HOOK.thumbs;
    C.hook.thumbs.media.forEach((id, i) => {
      const th = el("div", "thumb"); css(th, { left: TH.x + (i % 2 ? 24 : 0) + "px", top: TH.y + i * TH.dy + "px" });
      const m = MEDIA[id]; const crop = (C.hook.thumbs.crops || [])[i] || C.hook.thumbs.crop;
      if (!m || !m.ok || m.isVideo || !crop) th.innerHTML = phPage("示意", id, `style="width:${TH.w}px;height:${TH.h}px"`).replace("<b>", '<b style="font-size:60px;letter-spacing:6px">').replace("<span>", '<span style="font-size:20px">');
      else { const im = el("img", "", th); im.src = m.url; const s = TH.w / crop[2]; css(im, { width: m.size[0] * s + "px", height: m.size[1] * s + "px", left: -crop[0] * s + "px", top: -crop[1] * s + "px" }); }
      L.thumbs.push(th);
    });
    L.thumbSrc = el("div", "src", stage, esc(C.hook.thumbs.badge || "")); css(L.thumbSrc, { right: "auto", left: TH.x + "px", top: TH.y + (L.thumbs.length - 1) * TH.dy + TH.h + 22 + "px" });
  }
  // ---- 大字
  L.bigs = T.bigs.map((b) => {
    const d = el("div", "big"); css(d, { left: b.x + "px", top: b.y + "px" });
    const spans = [];
    b.parts.forEach((p, pi) => [...p.text].forEach((ch, j) => spans.push({ s: el("span", p.gold ? "bgold" : "bcream", d, ch === " " ? "&nbsp;" : esc(ch)), t0: p.at + (b.mode === "pop" ? 0 : j * BIG.charStaggerFrames * F), part: pi })));
    const o = { ...b, d, spans };
    if (b.ulAt != null) { o.ul = el("div", "bigul"); css(o.ul, { left: b.x + 6 + "px", top: b.y + 205 + "px" }); }
    return o;
  });
  // ---- 胶囊、标签、字幕、白场
  L.hcap = el("div", "cap"); el("div", "bar", L.hcap); L.hcapIn = el("div", "in", L.hcap);
  L.cap = el("div", "cap"); el("div", "bar", L.cap); L.capIn = el("div", "in", L.cap);
  L.capW = T.caps.map((e) => { L.capIn.innerHTML = capHTML(e); return L.capIn.scrollWidth + 46 + (e.dots ? 4 : 30); });
  const lab = (l) => { const d = el("div", "lab " + (l.kind || "cream"), stage, `<div class="lb"></div>${ICON[l.icon || "star"] || ICON.star}<span>${esc(l.text)}</span>`); return { ...l, d, bar: d.firstChild }; };
  L.labs = T.labels.map(lab);
  L.hookLabs = (T.hookLabs || []).map(lab);
  L.sub = el("div", "subt");
  L.white = el("div", "layer"); L.white.id = "white";
  // 叠放顺序
  L.ghost.style.zIndex = 4; L.pip.style.zIndex = 5; L.bigs.forEach((o) => { o.d.style.zIndex = 6; if (o.ul) o.ul.style.zIndex = 6; });
  L.thumbs.forEach((t) => (t.style.zIndex = 4)); if (L.thumbSrc) L.thumbSrc.style.zIndex = 7;
  [L.hcap, L.cap, ...L.labs.map((l) => l.d), ...L.hookLabs.map((l) => l.d)].forEach((d) => (d.style.zIndex = 7));
  L.sub.style.zIndex = 8; L.white.style.zIndex = 9;
}

// 证据层：真实截图（或录屏帧）全屏，不加框、不圆角、不倾斜；红框圈关键句 + 2.4 倍放大小卡；右上出处角标
function buildEvidence(id) {
  const m = MEDIA[id]; const lay = el("div", "layer"); lay.style.background = "#fff";
  const wrap = el("div", "shot", lay);
  const o = { lay, wrap, m };
  const k = m.size ? STAGE.w / m.size[0] : 1;
  if (!m.ok) wrap.innerHTML = phPage("示意", `素材缺失：${id} ${m.path || ""}`);
  else if (m.isVideo) o.img = el("img", "video", wrap);
  else { o.img = el("img", "full", wrap); o.img.src = m.url; if (m.offset_y) o.img.style.marginTop = -m.offset_y * k + "px"; }
  const r = m.ok && m.redbox && m.size ? m.redbox : null;
  if (r) {
    const oy = (m.offset_y || 0) * k;
    o.box = el("div", "redbox", wrap); css(o.box, { left: r[0] * k - 10 + "px", top: r[1] * k - oy - 10 + "px", width: r[2] * k + 20 + "px", height: r[3] * k + 20 + "px" });
    const M = EVIDENCE.mag, sx = r[0] * k - 12, sy = r[1] * k - oy - 10, sw = r[2] * k + 24, sh = r[3] * k + 20;
    if (m.mag !== false) {
      // 放大小卡：同一张真实截图 / 当前录屏帧裁出红框那块放大 2.4 倍（不是重画界面）
      o.mag = el("div", "mag", wrap); css(o.mag, { left: sx + sw - sw * M + "px", top: sy + sh + 22 + "px", width: sw * M + "px", height: sh * M + "px" });
      o.magImg = el("img", "", o.mag); if (!m.isVideo) o.magImg.src = m.url;
      css(o.magImg, { width: STAGE.w * M + "px", height: (m.isVideo ? STAGE.h : m.size[1] * k) * M + "px", left: -sx * M + "px", top: -(sy + oy) * M + "px" });
      if (m.isVideo) o.magImg.style.objectFit = "cover";
    }
    Object.assign(o, { M, sx, sy, cx: (r[0] + r[2] / 2) * k, cy: (r[1] + r[3] / 2) * k - oy });
  } else Object.assign(o, { cx: STAGE.w / 2, cy: STAGE.h / 2 });
  el("div", "sgrad", lay);
  o.src = el("div", "src", lay, esc(m.ok ? m.badge || "" : "示意 · 素材缺失"));
  return o;
}
// 梯队榜（正式版：x 544–1545）
function buildBoard(p) {
  const bd = C.board || {}; const ti = bd.title || ["", ""];
  L.bTitle = el("div", "ttl", p, `<span style="color:${PALETTE.titleWhite}">${esc(ti[0])}</span><span style="color:${PALETTE.titleGold}">${esc(ti[1] || "")}</span>`); css(L.bTitle, { left: BOARD.x + "px", top: BOARD.titleTop + "px", fontSize: "46px" });
  L.bSub = el("div", "sub2", p, esc(bd.subtitle || "")); css(L.bSub, { left: BOARD.x + "px", top: BOARD.subTop + "px", fontSize: "31px", color: "#b3ada5", fontWeight: "600" });
  const names = bd.tiers || TIER_NAMES;
  L.rows = names.map((n, i) => { const r = el("div", "row", p); css(r, { left: BOARD.x + "px", top: BOARD.row0 + i * (BOARD.rowH + BOARD.gap) + "px", width: BOARD.w + "px" }); const t = el("div", "tier", r, esc(n)); t.style.background = PALETTE.tiers[i]; const f = el("div", "flash", r); return { r, f }; });
  L.chips = T.items.map((it) => ({ it, c: el("div", "chip", p, `${esc(it.name)}${it.stat ? `<i>${esc(it.stat)}</i>` : ""}`) }));
}
// 钩子面板（主播头后面展开，以右上角为锚）
function buildHookPanel(p) {
  const H = C.hook, HP = HOOK.panel; const pn = el("div", "", p); L.hp = pn;
  css(pn, { position: "absolute", left: HP.x + "px", top: HP.y + "px", width: HP.w + "px", height: HP.h + "px", background: "rgba(12,12,15,.9)", border: "2px solid #4a3f2c", borderRadius: "18px", transformOrigin: `${HP.w}px 0px`, boxSizing: "border-box", opacity: 0 });
  const ti = (C.board && C.board.title) || ["", ""];
  el("div", "ttl", pn, `<span style="color:${PALETTE.titleWhite}">${esc(ti[0])}</span><span style="color:${PALETTE.titleGold}">${esc(ti[1] || "")}</span>`).style.cssText += "left:40px;top:22px;font-size:40px";
  ((C.board && C.board.tiers) || TIER_NAMES).forEach((n, i) => { const r = el("div", "row", pn); css(r, { left: "40px", top: HP.rowTop + i * HP.rowStep + "px", width: "1020px", height: HP.rowH + "px" }); const t = el("div", "tier", r, esc(n)); css(t, { background: PALETTE.tiers[i], height: HP.rowH + "px", width: HP.tierW + "px", fontSize: "34px" }); });
  el("div", "sub2", pn, esc(H.candidates_title || "")).style.cssText += "left:1100px;top:34px;font-size:26px;color:#cfc6b6";
  L.cands = (H.candidates || []).map((n, i) => { const c = el("div", "cand", pn, esc(n)); css(c, { left: "1100px", top: HP.rowTop + i * HP.rowStep + 15 + "px", opacity: 0 }); return c; });
}

// ====================== 取帧 ======================
function frameUrl(id, idx) { const m = MEDIA[id]; const k = clamp(idx, 0, m.frames - 1) + 1; return `${BASE}.cache/frames/${id}/f${String(k).padStart(5, "0")}.${m.ext}`; }
function playIdx(s, t) { if (t < s.playStart) return s.playFrom; return s.playFrom + Math.floor((t - s.playStart) * FPS * s.playSpeed + 1e-6); }
async function paintEvidence(s, t) {
  const o = L.S[s.media]; const m = o.m; if (!m.ok || !m.isVideo) return;
  const u = frameUrl(s.media, playIdx(s, t)); await setSrc(o.img, u); if (o.magImg) await setSrc(o.magImg, u);
}
// 录屏里红框跟着页面滚：media.redbox_dy = [[播放秒数, 位移 px], …]（成片像素，线性插值）
function redDy(s, t) {
  const kf = s && MEDIA[s.media].redbox_dy; if (!kf || !kf.length || s.playStart == null) return 0;
  const x = (t - s.playStart) * s.playSpeed; if (x <= kf[0][0]) return kf[0][1];
  for (let i = 1; i < kf.length; i++) if (x <= kf[i][0]) { const [a, va] = kf[i - 1], [b, vb] = kf[i]; return va + (vb - va) * (x - a) / (b - a); }
  return kf[kf.length - 1][1];
}

// ====================== 渲染 ======================
async function renderAt(t) {
  // 底层叠化：当前镜头在上（匀速淡入），上一个在下
  let cur = 0; for (let i = 0; i < SHOTS.length; i++) if (SHOTS[i].a <= t) cur = i;
  const layerOf = (s) => (s.type === "presenter" ? L.P : s.type === "board" ? L.T : s.type === "card" ? L.C : L.S[s.media].lay);
  [L.P, L.T, L.C, ...Object.values(L.S).map((x) => x.lay)].forEach((l) => (l.style.display = "none"));
  const s = SHOTS[cur], prev = SHOTS[cur - 1];
  const o = s.din ? lin(t, s.a, s.din) : 1;
  if (prev && o < 1) { const lp = layerOf(prev); css(lp, { display: "block", opacity: 1, zIndex: 1 }); await renderShot(prev, t); }
  const lc = layerOf(s); css(lc, { display: "block", opacity: o, zIndex: 2 }); await renderShot(s, t);
  // 报幕卡残影：金字多留 6 帧
  const cardPrev = prev && prev.type === "card" ? prev : null;
  if (cardPrev && t < s.a + s.din + CARD.ghostFrames * F) { L.ghost.style.display = "block"; L.ghostG.textContent = cardPrev.card[0]; L.ghostW.textContent = " " + cardPrev.card[1]; L.ghost.style.opacity = 1 - lin(t, s.a, s.din + CARD.ghostFrames * F); }
  else L.ghost.style.display = "none";
  await renderPip(t);
  renderHook(t); renderCap(t); renderLabels(t); renderBigs(t); renderSub(t);
  const wf = T.hook && C.hook.white_flash !== false && t < HOOK.whiteFrames * F;
  L.white.style.display = wf ? "block" : "none"; L.white.style.opacity = wf ? HOOK.whiteAlpha * Math.pow(1 - t / (HOOK.whiteFrames * F), 1.15) : 0;
}
async function renderShot(s, t) {
  if (s.type === "presenter") {
    if (T.real) { const u = frameUrl("__presenter", Math.floor(t * FPS + 1e-6)); await setSrc(L.presImg, u); if (L.cutImg) await setSrc(L.cutImg, frameUrl("__cutout", Math.floor(t * FPS + 1e-6))); }
    else L.sil.style.transform = `translateY(${(-6 * speechEnv(t)).toFixed(2)}px)`;
    const hk = T.hook && t < T.hookEnd + 6 * F; L.hook.style.display = hk ? "block" : "none";
    if (L.cutImg) L.cutImg.style.display = hk ? "block" : "none";   // 抠像只在钩子榜单那几秒压在面板前
  } else if (s.type === "card") {
    L.cardG.textContent = s.card[0]; L.cardW.textContent = " " + s.card[1];
    const w = L.cardW.getBoundingClientRect(), st = stage.getBoundingClientRect();
    css(L.uline, { left: w.left - st.left + 22 + "px", width: w.width - 22 + "px" });
  } else if (s.type === "evidence") {
    const o = L.S[s.media]; await paintEvidence(s, t);
    const dy = redDy(s, t);
    if (o.box) {
      const rb = s.redAt; css(o.box, { opacity: lin(t, rb, EVIDENCE.redboxFrames * F), transform: `translateY(${dy}px) scale(${EVIDENCE.redboxScale0 - (EVIDENCE.redboxScale0 - 1) * eOut(lin(t, rb, EVIDENCE.redboxSettleFrames * F))})` });
      if (o.mag) { const mp = lin(t, rb + EVIDENCE.magDelayFrames * F, EVIDENCE.magFrames * F); css(o.mag, { opacity: clamp(mp * 2), transform: `translateY(${dy}px) scale(${0.5 + 0.5 * eOut(mp, 2.5)})` }); o.magImg.style.top = -(o.sy + ((o.m.offset_y || 0) * (o.m.size ? STAGE.w / o.m.size[0] : 1)) + dy) * o.M + "px"; }
    }
    // 截图入场（叠化完成后）10 帧先快后慢推到 1.1 倍，和重音无关；录屏、占位不推
    const k = o.m.isVideo || !o.m.ok ? 0 : eOut(lin(t, s.a + s.din, EVIDENCE.pushFrames * F), 2);
    const z = 1 + (EVIDENCE.push - 1) * k;
    o.wrap.style.transform = `translate(${o.cx * (1 - z)}px,${o.cy * (1 - z)}px) scale(${z})`;
  } else if (s.type === "board") renderBoard(s, t);
}
function speechEnv(t) { for (let i = 0; i < WORDS.length; i++) { const w = WORDS[i]; if (t >= w.t0 - 0.03 && t <= w.t1 + 0.05) return 0.45 + 0.4 * Math.abs(Math.sin(t * 17 + i * 1.3)); } return 0; }
function renderBoard(s, t) {
  // 汇总进场：标题与五行一起，行从左滑入 86 px，错帧 0/0/2/5/7，每行 4 帧到位
  L.rows.forEach((r, i) => {
    if (s.enter) { const p = lin(t, s.a + SUMMARY.stagger[i] * F, SUMMARY.slideFrames * F); css(r.r, { transform: `translateX(${(-SUMMARY.slidePx * (1 - eOut(p, 2))).toFixed(1)}px)`, opacity: clamp(lin(t, s.a, SUMMARY.fadeFrames * F) * 1.4) }); }
    else css(r.r, { transform: "none", opacity: 1 });
  });
  L.bTitle.style.opacity = L.bSub.style.opacity = s.enter ? clamp(lin(t, s.a, SUMMARY.titleFrames * F)) : 1;
  // 落格
  let flash = 0;
  L.chips.forEach(({ it, c }) => {
    const ty = BOARD.row0 + it.tier * (BOARD.rowH + BOARD.gap) + (BOARD.rowH - BOARD.chipH) / 2, tx = BOARD.x + BOARD.tierW + 26;
    let op = 0, x = tx, y = ty, sc = 1;
    if (it.hang) { const a = it.land - HANG.frames * F; if (t >= a) { const p = eOut(lin(t, a, HANG.frames * F), 2); op = 1; sc = HANG.scale0 - (HANG.scale0 - 1) * p; x = tx + HANG.dx * (1 - p); y = ty + HANG.dy * (1 - p); } }
    else { const a = it.land - DROP.leadFrames * F; if (t >= a) { op = lin(t, a, DROP.fadeFrames * F); const p = lin(t, it.land - DROP.fallFrames * F, DROP.fallFrames * F); y = ty - DROP.fallPx * (1 - eIn(p, DROP.pow)); } }
    if (s.summary && s.enter && t >= s.a) op = Math.min(op, 1) * clamp(lin(t, s.a, SUMMARY.titleFrames * F) * 1.3);
    const hl = !!s.summary && it.hlAt != null && t >= it.hlAt;
    if (hl) sc *= SUMMARY.hlScale - (SUMMARY.hlScale - 1) * eOut(lin(t, it.hlAt, SUMMARY.hlFrames * F));
    c.classList.toggle("hl", hl);
    css(c, { opacity: op, left: x + "px", top: y + "px", transform: `scale(${sc})`, transformOrigin: "0 50%" });
    if (it.hang && t >= it.land) flash = Math.max(flash, HANG.flash * Math.exp(-(t - it.land) / (HANG.decayFrames * F)));
  });
  L.rows[0].f.style.opacity = flash.toFixed(3);
}
async function renderPip(t) {
  // 连续的 evidence / board 一段：叠化完 3 帧后 4 帧浮出（1.15→1）；接主播先淡 10 帧，接报幕卡随卡 5 帧淡
  let op = 0, sc = 1;
  const runs = []; let r = null;
  SHOTS.forEach((s) => { const on = s.type === "evidence" || s.type === "board"; if (on && !r) r = { a: s.a + s.din + PIP.delayFrames * F }; if (!on && r) { r.end = s.a; r.endType = s.type; runs.push(r); r = null; } });
  if (r) { r.end = 1e9; runs.push(r); }
  for (const R of runs) {
    if (t < R.a || t > R.end + 12 * F) continue;
    const pin = eOut(lin(t, R.a, PIP.inFrames * F)); op = pin; sc = PIP.scale0 - (PIP.scale0 - 1) * pin;
    const toP = R.endType === "presenter"; const e0 = R.end - (toP ? F : 0);
    if (t >= e0) op *= 1 - lin(t, e0, (toP ? PIP.outToPresenter : PIP.outToCard) * F);
  }
  css(L.pip, { opacity: op, transform: `scale(${sc})`, display: op > 0 ? "block" : "none" });
  if (op > 0 && T.real) await setSrc(L.pipImg, frameUrl("__presenter", Math.floor(t * FPS + 1e-6)));
}
function renderHook(t) {
  if (!T.hook) { L.hcap.style.display = "none"; return; }
  // 缩略图：每 5 帧一张，1.12→1 + 淡入 5 帧；hook.off 起 4 帧一起淡出
  const out = 1 - lin(t, T.hookOff, 4 * F);
  L.thumbs.forEach((th, i) => { const p = lin(t, T.thumbs[i], HOOK.thumbs.frames * F); css(th, { opacity: p * out, transform: `rotate(${i % 2 ? HOOK.thumbs.tilt : -HOOK.thumbs.tilt}deg) scale(${1.12 - 0.12 * eOut(p)})`, display: p * out > 0 ? "block" : "none" }); });
  if (L.thumbSrc) { const last = T.thumbs[T.thumbs.length - 1]; L.thumbSrc.style.opacity = lin(t, last, 5 * F) * out; L.thumbSrc.style.display = t < T.hookOff + 4 * F && t >= T.thumbs[0] ? "block" : "none"; }
  // 钩子空榜：以右上角为锚 15 帧展开（先慢后快 + 急停 + 1.2% 3 帧收回），候选每 11 帧一个
  if (L.hp) {
    const pa = T.panel, HP = HOOK.panel;
    if (pa == null || t < pa) L.hp.style.opacity = 0;
    else {
      const p = lin(t, pa, HP.frames * F); let s = 0.25 + (HP.overshoot - 0.25) * eIn(p, 1.6); if (t > pa + HP.frames * F) s = HP.overshoot - (HP.overshoot - 1) * lin(t, pa + HP.frames * F, HP.settleFrames * F);
      const fo = 1 - lin(t, T.hookEnd - 4 * F, 4 * F);
      css(L.hp, { opacity: (0.55 + 0.45 * p) * fo, transform: `scale(${s})` });
      L.cands.forEach((c, i) => (c.style.opacity = lin(t, pa + (HP.frames + 3 + i * HOOK.candStaggerFrames) * F, 3 * F)));
    }
  }
  // 钩子胶囊：从左边外弹入，7 帧冲过 83 px、回弹 −41、23 帧落定；先日期格子计数，翻面后数字计数、乱码成 ?
  const cp = C.hook.capsule;
  if (cp && t < T.hookEnd + 4 * F) {
    L.hcap.style.display = "block";
    const f = (t - T.capIn) * FPS; const K = HOOK.capsuleKeys; let x;
    if (f <= 0) x = K[0][1]; else if (f >= K[K.length - 1][0]) x = 0; else { let k = 0; while (f > K[k + 1][0]) k++; const p = (f - K[k][0]) / (K[k + 1][0] - K[k][0]); const e = k === 0 ? eOut(p, 2) : 0.5 - 0.5 * Math.cos(Math.PI * p); x = K[k][1] + (K[k + 1][1] - K[k][1]) * e; }
    const fo = 1 - lin(t, T.hookEnd - 4 * F, 4 * F);
    css(L.hcap, { transform: `translateX(${x}px)`, opacity: fo, width: HOOK.capsuleW + "px" });
    let html;
    const big = (s, tab) => `<span style="font-size:40px;line-height:1.05;color:${PALETTE.capGold};font-weight:800${tab ? ";font-variant-numeric:tabular-nums" : ""}">${s}</span>`;
    if (T.flip == null || t < T.flip + 2 * F) {
      const d = cp.date || {}; const to = d.to || 1, cells = d.cells || 12;
      const m = Math.max(1, Math.min(to, 1 + Math.floor(f - 8)));
      const bar = Array.from({ length: cells }, (_, i) => `<span style="display:inline-block;width:9px;height:26px;margin-right:4px;border-radius:2px;background:${i < m ? PALETTE.gold : "#3a3a42"}"></span>`).join("");
      html = `<div style="display:flex;flex-direction:column;justify-content:center"><span class="small">${esc(d.small || "")}</span>${big(esc(m + " " + (d.unit || "")))}</div><div style="margin-left:6px">${bar}</div>`;
    } else {
      const c = cp.count || {}; const target = c.target || 0; const fmt = (v) => Math.round(v).toLocaleString("en-US");
      const final = fmt(target); let num;
      // 计数曲线是 34 帧 easeInOutCubic，只走 20 帧（约 70%）就开始乱码，画面上从不出现答案（挂到片尾）
      if (t < T.countA) num = "0"; else if (t < T.countB) num = fmt(target * eIO3(lin(t, T.countA, HOOK.countFrames * F)));
      else if (t < T.scrEnd) { const kk = Math.floor((t - T.countB) * FPS); num = final.split("").map((ch, i) => (/\d/.test(ch) ? ((i * 7 + kk * 3) % 10 < 5 + (kk > 7 ? 5 : 0) ? "?" : String((i * 3 + kk * 7) % 10)) : ch)).join(""); }
      else num = final.replace(/\d/g, "?");
      html = `<div style="display:flex;flex-direction:column;justify-content:center"><span class="small">${esc(c.small || "")}</span>${big(esc((c.prefix || "") + num), true)}</div>`;
    }
    if (L.hcapIn.innerHTML !== html) L.hcapIn.innerHTML = html;
    const inFlip = T.flip != null && t >= T.flip && t < T.flip + HOOK.flipFrames * F; const fl = inFlip ? lin(t, T.flip, HOOK.flipFrames * F) : 1;
    L.hcapIn.style.transform = `translateY(${inFlip ? (fl < 0.5 ? -40 * fl * 2 : 40 * (1 - (fl - 0.5) * 2)) : 0}px)`;
    L.hookLabs.forEach((l) => { const lp = lin(t, l.on, LABEL.slideFrames * F); css(l.d, { top: LABEL.top + (l.row || 0) * LABEL.rowH + "px", opacity: t < l.on ? 0 : clamp(lin(t, l.on, LABEL.fadeFrames * F)) * fo, transform: `translateX(${-LABEL.slidePx * (1 - eOut(lp))}px)`, display: "flex" }); l.bar.style.opacity = lin(t, l.on + 2 * F, 2 * F); });
  } else { L.hcap.style.display = "none"; L.hookLabs.forEach((l) => (l.d.style.display = "none")); }
}
function renderCap(t) {
  // 章节胶囊：从报幕卡回来 9 帧长出（先快后慢）；shrink：6 帧缩回；swap：直接换字（提前 9 帧开始长）
  let shown = false;
  T.caps.forEach((e, i) => {
    if (shown || t < e.on - (e.swap ? CAPSULE.growFrames * F : 0)) return;
    const nx = T.caps[i + 1]; if (nx && t >= nx.on - (nx.swap ? CAPSULE.growFrames * F : 0)) return;
    let wp = eOut(lin(t, e.on, CAPSULE.growFrames * F), 2.2), op = 1;
    if (e.shrink && t >= e.off) wp = 1 - eIn(lin(t, e.off, CAPSULE.shrinkFrames * F), 2);
    else if (t >= e.off) op = 1 - lin(t, e.off, CAPSULE.fadeFrames * F);
    if (t < e.on) wp = 0;
    const html = capHTML(e); if (L.capIn.innerHTML !== html) L.capIn.innerHTML = html;
    css(L.cap, { display: op > 0 ? "block" : "none", width: Math.max(9, L.capW[i] * wp) + "px", opacity: op });
    shown = true;
  });
  if (!shown) L.cap.style.display = "none";
}
function renderLabels(t) {
  L.labs.forEach((l) => {
    const row = l.row || 0;
    if (t < l.on || t > l.off + (4 + row) * F) { l.d.style.display = "none"; return; }
    const op = Math.min(lin(t, l.on, LABEL.fadeFrames * F), 1 - lin(t, l.off + row * F, 4 * F));
    css(l.d, { display: "flex", top: LABEL.top + row * LABEL.rowH + "px", opacity: op, transform: `translateX(${-LABEL.slidePx * (1 - eOut(lin(t, l.on, LABEL.slideFrames * F), 2))}px)` });
    l.bar.style.opacity = lin(t, l.on + 2 * F, 2 * F);
  });
}
function renderBigs(t) {
  for (const o of L.bigs) {
    const vis = t >= o.spans[0].t0 - 0.01 && t < o.off + BIG.outFrames * F;
    o.d.style.display = vis ? "block" : "none"; if (o.ul) o.ul.style.display = vis ? "block" : "none";
    if (!vis) continue;
    const fo = 1 - lin(t, o.off, BIG.outFrames * F); o.d.style.opacity = fo;
    if (o.mode !== "pop") {
      // 逐字砸入：每字 4 帧由糊到清，1.35→1，字间错 2 帧
      o.spans.forEach(({ s, t0 }) => { const p = lin(t, t0, BIG.charFrames * F); css(s, { opacity: t < t0 ? 0 : 0.35 + 0.65 * eOut(p), transform: `scale(${BIG.charScale0 - (BIG.charScale0 - 1) * eOut(p, 2)})`, filter: `blur(${(BIG.blur * (1 - p)).toFixed(1)}px)` }); });
    } else {
      // 整组砸入：第 1 帧就满不透明、1.5 倍，5 帧缩到位，无模糊
      o.spans.forEach(({ s, t0 }) => { const p = lin(t, t0, BIG.popFrames * F); css(s, { opacity: t < t0 ? 0 : 1, transform: `scale(${BIG.popScale0 - (BIG.popScale0 - 1) * eOut(p, 3)})`, transformOrigin: "0 70%" }); });
    }
    if (o.ul) css(o.ul, { width: (o.underline_w || BIG.underlineW) * eOut(lin(t, o.ulAt, 4 * F)) + "px", opacity: fo });
  }
}
function renderSub(t) {
  let txt = ""; for (const s of T.subs) if (t >= s.a && t < s.b) txt = s.text;
  if (L.sub.textContent !== txt) L.sub.textContent = txt;
}
window.renderAt = renderAt;
init().catch((e) => { console.log("载入失败：" + (e.stack || e)); window.loadError = String(e); });
