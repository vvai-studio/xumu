import { clamp, lerp, prog, E, rng, el, css } from "./lib.js";
import { loadContent, mediaURL, makeCue, mark } from "./cue.js";

// 新闻时间轴解说（news-timeline-explainer）模板引擎。
// 来自样片《多出来的一秒》v3.2 的 main.js：画面是平的（没有 3D 相机），换层靠硬切 / 模糊沉底 / 换层；
// 所有画面是时间 t 的纯函数，window.renderAt(t) 每次从头算。内容（字、时间、素材）全在 content.json，
// 这里只留风格本身。改风格以外的东西请改 content.json。

// =====================================================================
// 风格常量（对应 library/styles/news-timeline-explainer/style.json）
// =====================================================================
// spec.palette / brief.material
const PALETTE = {
  BG: "#080B0D",        // 暗场
  AMBER: "#F0C02F",     // 唯一品牌强调色：焦点、当前项、日期事件标题、时间轴线
  LEMON: "#F6E23D",     // 只做荧光笔
  RED: "#DB293B",       // 否定、负面节点、问句后半
  SEAL: "#BE2A32",      // 印章红
  WINE: "#691B32",      // 只给数据块
  CREAM: "#EFECE5",     // 米白数据卡
  INK: "#141E35",       // 数据卡标题
  WHITE: "#F3F4F6",     // 信息白
  GREY: "#A8A9AC",      // 次要灰
  PAPER: "#ECE4D2",     // 书页米黄
  PAPER_INK: "#1D170F", // 书页墨
  SRC_SQUARE: "#F0C137",// 来源角标小方块
  PLATE: "rgba(9,10,14,.9)", // 人名条底板
};
// spec.fonts（不随包分发字体文件；按家族名引用，装了谁用谁）
const FONTS = {
  SANS: '"Noto Sans SC", "Source Han Sans SC", "Microsoft YaHei", "PingFang SC", sans-serif',
  SERIF: '"Noto Serif SC", "Source Han Serif SC", "SimSun", "Songti SC", serif',
  COND: '"Bahnschrift", "Oswald", "DIN Condensed", "Noto Sans SC", sans-serif',
};
// brief.motion：帧数（30 fps 下的帧）
const FPS_DESIGN = 30;
const F = 1 / FPS_DESIGN;
const MOTION = {
  TYPE_N: 5,            // 文字逐字由糊到清，每字 5 帧
  CARD_IN: 12,          // 卡片 9–14 帧 ease-out
  CARD_OUT: 7,          // 退场 7–8 帧 ease-in
  HL_ROW: 10,           // 原文荧光笔每行帧数（S 形）
  HL_GAP: 5,            // 行间停
  BOOK_HL: 12,          // 书页荧光笔每行 12 帧
  BOOK_HL_STEP: 14,     // 书页两行荧光笔的间隔
  STRIKE: 8, STRIKE_STEP: 5,          // 红色删除线逐行
  STAMP: 4, STAMP_S0: 2.0, STAMP_TILT: -8, SHAKE: [-9, 5, -2, 1],   // 红章：4 帧砸下、整页震 4 帧
  SLAM: 8, SLAM_RGB: 5, SLAM_S0_L: 1.19, SLAM_S0_R: 1.11, SLAM_R_DELAY: 4,   // 两侧巨字缩入
  QBAR_WIPE: 6, QBAR_QUIET: 3,        // 问句条底色擦出、每帧 1 字
  CH_BAR: 3, CH_KICK_PER_F: 3, CH_BLACK_HOLD: 1.5,   // 整屏章节卡
  TL_FIRST: 12, TL_SEG: 20, TL_POW: 2.5, NODE_POP: 6,  // 时间轴线头、节点弹出
  COUNT: 32,            // 数量 easeOutCubic 计数
  SINK_OUT: 8, SINK_DARK: 4, SINK_IN: 12, SINK_BLUR: 18, SINK_BR: 0.2,   // 模糊沉底
  TR_WIPE: 5,           // 中文译条整条擦出
  SHEEN: 7,             // 酒红块斜向反光
  HOOK_DEBLUR: 5,       // 硬切后由糊到清
  PUSH_HOOK: 0.008, PUSH_BOOK: 0.008, PUSH_LAYER: 0.005,   // 停住的画面慢推（每秒）
  END_FADE: 0.4,
};
// brief.scene：版式（1920×1080 设计稿，像素）
const LAYOUT = {
  W: 1920, H: 1080,
  BOOK_SCALE: 0.88,                 // 书页缩到 88% 高，底部留暗边给字幕
  STAMP_BOOK: [1400, 640, 128],     // 书页红章位置与字号
  HOOK_Y: 450,
  WORD_Y: 170, WORD_SIZE: 132, LABEL_Y: 300, LABEL_SIZE: 46, QBAR_Y: 790, QBAR_SIZE: 64,
  LEFT_X: 500, RIGHT_X: 1440, EARTH_D: 820,
  CH_X: 140, CH_Y: 300, CH_TITLE: 112, CH_KICK: 42,
  TLY: 560, TL0: 200, TL1: 1720, CARD_Y: 690,
  WIN: { x: 820, y: 130, w: 1060, h: 690, rotY: -10 },
  INFO: { x: 84, y: 190, w: 760 }, NAME: { x: 84, y: 700 },
  DCARD: { x: 84, y: 150, w: 660 }, STAMP_D: [560, 236, 84],
  OUTRO: { x: 980, y: 60, d: 960 },
};

// =====================================================================
// 内容
// =====================================================================
const C = await loadContent();
document.documentElement.style.setProperty("--sans", FONTS.SANS);
document.documentElement.style.setProperty("--serif", FONTS.SERIF);
document.documentElement.style.setProperty("--cond", FONTS.COND);
document.documentElement.style.setProperty("--bg", PALETTE.BG);
document.documentElement.style.setProperty("--white", PALETTE.WHITE);
document.documentElement.style.setProperty("--srcsq", PALETTE.SRC_SQUARE);
const { AMBER, LEMON, RED, SEAL, WINE, CREAM, INK, WHITE, GREY } = PALETTE;
const CUE = makeCue(C.cue, FPS_DESIGN), at = CUE.at;
const mk = (s) => mark(s, AMBER, RED);
await Promise.all([`900 100px ${FONTS.SANS}`, `500 40px ${FONTS.SANS}`, `700 100px ${FONTS.SERIF}`, `400 40px ${FONTS.SERIF}`, `700 60px ${FONTS.COND}`].map((f) => document.fonts.load(f).catch(() => {})));
const DURATION = C.video.duration ?? C.cue.duration + (C.video.tail ?? 0.4);
const PACK = C._edition === "pack";

// ---------- 小工具 ----------
const root = document.getElementById("root"), subsEl = document.getElementById("subs"), fadeEl = document.getElementById("fade");
const srcEl = document.getElementById("src"), srcTxt = srcEl.querySelector("span");
const scene = () => el("div", "scene", root);
const show = (e, on) => { e.style.display = on ? "block" : "none"; return on; };
function hp(e, { x, y, s = 1, o = 1, blur = 0, ax = 0.5, ay = 0.5, rz = 0 }) {
  e.style.left = x + "px"; e.style.top = y + "px";
  e.style.transform = `translate(${-ax * 100}%,${-ay * 100}%) scale(${s}) rotate(${rz}deg)`;
  e.style.transformOrigin = `${ax * 100}% ${ay * 100}%`;
  e.style.opacity = o; e.style.filter = blur > 0.05 ? `blur(${blur}px)` : "none"; e.style.display = o <= 0.001 ? "none" : "block";
}
function ee(t, tin, nin, tout = null, nout = MOTION.CARD_OUT, { dy = 24, dx = 0, s0 = 1, blur0 = 12 } = {}) {
  const k = E.outCubic(prog(t, tin, nin * F)); const x = tout == null ? 0 : E.inCubic(prog(t, tout, nout * F));
  return { o: k * (1 - x), blur: blur0 * (1 - k) + 10 * x, dy: dy * (1 - k), dx: dx * (1 - k) - 14 * x, s: lerp(s0, 1, k) * (1 - 0.03 * x), k, x };
}
const escH = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
function typeBlur(str, t, t0, { per = 1, n = MOTION.TYPE_N, dx = 0.25, color = null } = {}) {
  return [...str].map((ch, i) => {
    const k = E.outCubic(prog(t, t0 + i * per * F, n * F));
    return `<span style="display:inline-block;opacity:${k};filter:blur(${(1 - k) * 8}px);transform:translateX(${(1 - k) * dx}em)${color ? ";color:" + color : ""}">${ch === " " ? "&nbsp;" : escH(ch)}</span>`;
  }).join("");
}
const typeStr = (str, t, t0, perF = 1) => [...str].slice(0, Math.floor(clamp((t - t0) / F * perF + 0.001, 0, [...str].length))).join("");
const countOut = (t, t0, nF, a, b) => lerp(a, b, E.outCubic(prog(t, t0, nF * F)));
function sink(t, ts) { const o = prog(t, ts, MOTION.SINK_OUT * F), i = prog(t, ts + (MOTION.SINK_OUT + MOTION.SINK_DARK) * F, MOTION.SINK_IN * F); return { out: E.inCubic(o), inn: E.outCubic(i), inStart: ts + (MOTION.SINK_OUT + MOTION.SINK_DARK) * F }; }
const filt = (blur, br) => `${blur > 0.05 ? `blur(${blur}px) ` : ""}brightness(${br})`;
function stampK(t, ts) { const f = (t - ts) / F; if (f < 0) return null; const k = E.inCubic(clamp(f / MOTION.STAMP)); return { s: lerp(MOTION.STAMP_S0, 1.0, k), o: lerp(0.3, 1, k) }; }
function shake(t, tl) { const f = Math.floor((t - tl) / F); const seq = MOTION.SHAKE; return f >= 0 && f < seq.length ? seq[f] : 0; }
function noiseURL(w, h, seed, lo = 0.45) { const c = document.createElement("canvas"); c.width = w; c.height = h; const g = c.getContext("2d"); const im = g.createImageData(w, h); const r = rng(seed);
  for (let i = 0; i < im.data.length; i += 4) { const v = r(); im.data[i] = im.data[i + 1] = im.data[i + 2] = 0; im.data[i + 3] = v < 0.12 ? 40 : Math.round(255 * lerp(lo, 1, r())); }
  g.putImageData(im, 0, 0); return c.toDataURL(); }
const SEAL_MASK = noiseURL(420, 220, 7);
function makeStamp(parent, text, fs) {
  const s = el("div", "abs", parent);
  s.innerHTML = `<div style="padding:10px;border:7px solid ${SEAL};border-radius:10px"><div style="border:3px solid ${SEAL};border-radius:5px;padding:4px 30px 10px;font-family:var(--serif);font-weight:900;font-size:${fs}px;line-height:1.15;color:${SEAL};letter-spacing:6px;white-space:nowrap">${escH(text)}</div></div>`;
  css(s, { mixBlendMode: "multiply", WebkitMaskImage: `url(${SEAL_MASK})`, maskImage: `url(${SEAL_MASK})`, WebkitMaskSize: "100% 100%", maskSize: "100% 100%" });
  return s;
}
const cv = (parent, w = 1920, h = 1080, cls = "full") => { const c = el("canvas", cls, parent); c.width = w; c.height = h; return c; };
const S3 = (k) => k * k * (3 - 2 * k);   // 荧光笔：S 形

// =====================================================================
// 素材槽：截图 / 照片 / 帧序列。截图本身不改，荧光笔与压暗都是叠在上面的层
// materials[id] = { kind, path | frames+count+fps, size, badge, highlights, third_party, placeholder }
// =====================================================================
const MAT = C.materials || {};
const isPH = (id) => !!(MAT[id].placeholder || (PACK && MAT[id].third_party));
const badge = (id) => (PACK && MAT[id].third_party && !MAT[id].placeholder && !/^示意/.test(MAT[id].badge) ? "示意 · 原位为 " + MAT[id].badge : MAT[id].badge);
const IMG = {}, FRAMES = {};
const loadImg = async (src) => { const im = new Image(); im.src = src; await im.decode(); return im; };
await Promise.all(Object.entries(MAT).map(async ([id, m]) => {
  if (!MAT[id]) throw new Error("素材槽不存在 " + id);
  if (m.frames) {
    const pad = (i) => m.frames.replace(/%0(\d)d/, (_, n) => String(i).padStart(+n, "0"));
    FRAMES[id] = await Promise.all(Array.from({ length: m.count }, (_, i) => loadImg(mediaURL(C, pad(i + 1)))));
    IMG[id] = FRAMES[id][0];
  } else if (!isPH(id)) IMG[id] = await loadImg(mediaURL(C, m.path));
}));
const need = (id, where) => { if (!MAT[id]) throw new Error(`${where} 用到的素材槽 "${id}" 没在 materials 里`); return id; };
// 帧序列按 t 取帧（30 fps 抽好的 JPG 序列）；单张图直接返回
const frameAt = (id, lt) => { const fr = FRAMES[id]; if (!fr) return IMG[id]; const fps = MAT[id].fps || 30; return fr[Math.min(fr.length - 1, Math.max(0, Math.floor(lt * fps)))]; };

// 中文译条：白底、红色左竖条、特粗黑字，整条从左往右擦出
function makeTr(parent, fs = 46) { const d = el("div", "abs", parent); css(d, { background: "#fff", borderLeft: `12px solid ${RED}`, padding: "8px 26px 12px 22px", fontSize: fs + "px", fontWeight: 900, color: "#111", whiteSpace: "nowrap", boxShadow: "0 10px 30px rgba(0,0,0,.45)", display: "none" }); return d; }
function drawTr(d, text, t, t0, x, y, { ax = 0.5, tout = null } = {}) {
  if (!text || t < t0) { d.style.display = "none"; return; }
  d.textContent = text;
  const k = E.outCubic(prog(t, t0, MOTION.TR_WIPE * F)), x2 = tout == null ? 0 : E.inCubic(prog(t, tout, 6 * F));
  d.style.clipPath = `inset(-20px ${(1 - k) * 100}% -20px -20px)`;
  hp(d, { x, y, ax, ay: 0.5, o: 1 - x2, blur: 6 * x2 });
}
// 占位（随包版或 placeholder:true）：浅灰纸面 + 灰色文字行 + 居中"示意"说明；荧光笔仍画在原句的位置上
function placeholder(id, w, h) {
  const d = el("div", "abs"); css(d, { left: "0", top: "0", width: w + "px", height: h + "px", background: "#E7E5E0", overflow: "hidden" });
  const r = rng(id.length * 31 + 7); let html = "";
  for (let y = 30; y < h - 20; y += 34 + Math.floor(r() * 6)) html += `<div style="position:absolute;left:${40}px;top:${y}px;width:${(0.55 + 0.4 * r()) * (w - 80)}px;height:14px;border-radius:7px;background:#C9C6BF"></div>`;
  const tag = escH(badge(id).replace(/^示意\s*·\s*/, ""));
  if (h < 300) html += `<div style="position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);background:rgba(20,22,26,.86);color:#fff;padding:6px 18px;border-radius:6px;white-space:nowrap;font-size:22px"><b style="color:${AMBER}">示意</b> · ${tag}</div>`;
  else html += `<div style="position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);background:rgba(20,22,26,.86);color:#fff;padding:18px 30px;border-radius:10px;text-align:center;white-space:nowrap"><div style="font-size:${Math.max(26, w / 28)}px;font-weight:900;color:${AMBER}">示意 · 原页面截图位置</div><div style="font-size:${Math.max(18, w / 46)}px;margin-top:6px;color:#ddd">${tag}</div></div>`;
  d.innerHTML = html; return d;
}
// 一张素材卡：crop = [x,y,w,h]（素材像素），显示宽 W；hl = 要划的原句序号（materials[id].highlights 的下标）
function shot(parent, id, crop, W, { hl = [], radius = 10, shadow = true } = {}) {
  need(id, "素材卡");
  const size = MAT[id].size || [IMG[id].naturalWidth, IMG[id].naturalHeight];
  crop = crop || [0, 0, size[0], size[1]];
  const sc = W / crop[2], H = Math.round(crop[3] * sc);
  const wrap = el("div", "abs", parent); css(wrap, { width: W + "px", height: H + "px" });
  const box = el("div", "abs", wrap); css(box, { left: "0", top: "0", width: W + "px", height: H + "px", overflow: "hidden", borderRadius: radius + "px", background: "#fff", boxShadow: shadow ? "0 30px 90px rgba(0,0,0,.65)" : "none" });
  box.classList.add(isPH(id) ? "ph" : "real");
  const inner = el("div", "abs", box); css(inner, { left: "0", top: "0", width: W + "px", height: H + "px" });
  if (isPH(id)) inner.appendChild(placeholder(id, W, H));
  else { const i = el("img", "abs", inner); i.src = IMG[id].src; css(i, { left: -crop[0] * sc + "px", top: -crop[1] * sc + "px", width: size[0] * sc + "px", height: size[1] * sc + "px", maxWidth: "none" }); }
  const dim = cv(inner, W, H, "abs"); css(dim, { left: "0", top: "0" }); const gd = dim.getContext("2d");
  const rows = [];
  for (const pi of hl) for (const r of (MAT[id].highlights || [])[pi] || []) {
    const d = el("div", "abs", inner);
    css(d, { left: (r[0] - crop[0]) * sc - 4 + "px", top: (r[1] - crop[1]) * sc + "px", width: r[2] * sc + 8 + "px", height: r[3] * sc + "px", background: LEMON, mixBlendMode: "multiply", transformOrigin: "0 50%", transform: "scaleX(0)" });
    rows.push({ d, x: (r[0] - crop[0]) * sc - 4, y: (r[1] - crop[1]) * sc, w: r[2] * sc + 8, h: r[3] * sc, pi });
  }
  const tag = el("div", "abs", wrap); css(tag, { left: "0", top: "-40px", fontSize: "22px", color: "#fff", background: "rgba(12,14,18,.86)", borderLeft: `6px solid ${PALETTE.SRC_SQUARE}`, padding: "3px 12px 5px", whiteSpace: "nowrap", display: "none" }); tag.textContent = badge(id);
  // 推近以整句原文的外框为准：放大后整句都在窗内（四边各留 24 px）
  const bx0 = rows.length ? Math.min(...rows.map((r) => r.x)) : 0, bx1 = rows.length ? Math.max(...rows.map((r) => r.x + r.w)) : W;
  const by0 = rows.length ? Math.min(...rows.map((r) => r.y)) : 0, by1 = rows.length ? Math.max(...rows.map((r) => r.y + r.h)) : H;
  const fx = (bx0 + bx1) / 2, fy = (by0 + by1) / 2;
  return {
    box: wrap, card: box, inner, W, H, sc, crop, rows, tag,
    set(ks, dimK = 0, { z = 0, panY = 0 } = {}) {
      const sc2 = Math.max(1, Math.min(1 + z, (W - 48) / Math.max(1, bx1 - bx0), (H - 48) / Math.max(1, by1 - by0)));
      const x0 = fx + (bx0 - fx) * sc2, x1 = fx + (bx1 - fx) * sc2, y0 = fy + (by0 - fy) * sc2, y1 = fy + (by1 - fy) * sc2;
      const dx = x0 < 24 ? 24 - x0 : x1 > W - 24 ? W - 24 - x1 : 0, dy = y0 < 24 ? 24 - y0 : y1 > H - 24 ? H - 24 - y1 : 0;
      inner.style.transformOrigin = `${fx}px ${fy}px`; inner.style.transform = `translate(${dx}px,${dy - panY}px) scale(${sc2})`;
      rows.forEach((r, i) => { r.d.style.transform = `scaleX(${ks[i] ?? 0})`; });
      gd.clearRect(0, 0, W, H);
      if (dimK > 0) { gd.fillStyle = `rgba(8,10,14,${0.45 * dimK})`; gd.fillRect(0, 0, W, H); for (const r of rows) gd.clearRect(r.x - 4, r.y - 3, r.w + 8, r.h + 6); }
    },
  };
}
const hlRows = (t, t0, n, nF = MOTION.HL_ROW, gapF = MOTION.HL_GAP) => Array.from({ length: n }, (_, i) => S3(prog(t, t0 + i * (nF + gapF) * F, nF * F)));
// 整屏背景：同一素材放大、模糊 26 px、压暗（占位时用暗色渐变）
function bgCopy(parent, id, { blur = 26, br = 0.32 } = {}) {
  const d = el("div", "abs", parent); css(d, { left: "-60px", top: "-60px", width: "2040px", height: "1200px", overflow: "hidden" });
  if (isPH(id)) css(d, { background: "radial-gradient(ellipse at 50% 40%, #2a2c31, #0b0c0f 70%)" });
  else { d.classList.add("realbg"); const i = el("img", "abs", d); i.src = IMG[id].src; css(i, { left: "0", top: "0", width: "2040px", height: "1200px", objectFit: "cover", filter: `blur(${blur}px) brightness(${br}) saturate(.7)` }); }
  return d;
}

// =====================================================================
// 时间表：全部挂在口播上（content.json 的 at 字段），风格里的帧偏移留在这里
// =====================================================================
const CO = C.cold_open, OP = C.opposition, TL = C.timeline, BR = C.briefing;
const T = {};
T.cut0 = at(CO.cut_in);                         // 书页 → 第一张真实截图（≈1.8 s 内）
T.hl1 = at(CO.book.hl_at ?? 0.8); T.pushIn = T.cut0 - 0.5;
const HOOK = CO.shots.map((h, i) => ({ ...h, t0: i === 0 ? T.cut0 : at(h.at) }));
T.cut3 = at(CO.return_at); HOOK.forEach((h, i) => { h.t1 = i + 1 < HOOK.length ? HOOK[i + 1].t0 : T.cut3; h.hlT = h.hl_at != null ? at(h.hl_at) : h.t0 + 8 * F; });
T.strike = at(CO.strike_at ?? CO.return_at); T.stamp1 = at(CO.stamp_at); T.sinkA = at(CO.sink_at);
T.words = Math.max(T.sinkA + 0.45, at(OP.left.at)); T.lab1 = at(OP.left.label_at); T.clk = at(OP.right.at); T.lab2 = at(OP.right.label_at);
T.qbar = at(OP.question.at); T.cut4 = at(OP.end_at);
T.head = T.cut4 + MOTION.CH_BLACK_HOLD;           // 章节卡纯黑停 1.5 s，之后背景淡入、时间轴出现（标题不动）
const NODES = TL.nodes.map((n, i) => ({ ...n, tn: at(n.at), x: n.x ?? Math.round(LAYOUT.TL0 + 130 + i * (LAYOUT.TL1 - LAYOUT.TL0 - 390) / Math.max(1, TL.nodes.length - 1)) }));
T.count = TL.count ? at(TL.count.at) : null; T.sinkB = at(TL.end_at);
T.dIn = T.sinkB + MOTION.SINK_IN * F; T.info = T.dIn + 0.1; T.name = T.info + 21 * F;
const WINS = BR.windows.map((w, i) => ({ ...w, ts: i === 0 ? null : at(w.at) }));
WINS.forEach((w) => { w.hlT = w.hl_at != null ? at(w.hl_at) : null; });
const LASTW = WINS[WINS.length - 1];
T.lastSwap = WINS.length > 1 ? LASTW.ts : T.dIn;
T.data = BR.data_card ? at(BR.data_card.at) : null;
T.stamp2 = BR.stamp ? at(BR.stamp.at) : null;
T.end = DURATION - MOTION.END_FADE;
window.sceneInfo = { duration: DURATION, fps: C.video.fps || 30, T, edition: PACK ? "pack" : "full" };

// =====================================================================
// 场 A0 / A3：书页冷开场（衬线体、米黄纸）——代码画，标"示意画面"
// =====================================================================
const BK = CO.book;
const scBook = scene();
css(scBook, { background: "radial-gradient(ellipse 80% 80% at 50% 50%, #2a2118 0%, #120e09 75%)" });
const bookWrap = el("div", "abs", scBook); css(bookWrap, { left: "0", top: "0", width: "1920px", height: "1080px", transform: `scale(${LAYOUT.BOOK_SCALE})`, transformOrigin: "960px 20px" });
const book = el("div", "abs", bookWrap);
css(book, { left: "40px", top: "34px", width: "1840px", height: "1012px", transformOrigin: "1380px 300px" });
book.innerHTML = `
 <div style="position:absolute;left:0;top:0;width:920px;height:1012px;background:linear-gradient(90deg,#E4DAC4 0%,${PALETTE.PAPER} 12%,${PALETTE.PAPER} 80%,#D9CDB3 100%);border-radius:8px 0 0 8px;box-shadow:0 30px 80px rgba(0,0,0,.6)"></div>
 <div style="position:absolute;left:920px;top:0;width:920px;height:1012px;background:linear-gradient(90deg,#D6CAAF 0%,${PALETTE.PAPER} 14%,${PALETTE.PAPER} 88%,#E2D8C2 100%);border-radius:0 8px 8px 0;box-shadow:0 30px 80px rgba(0,0,0,.6)"></div>
 <div style="position:absolute;left:880px;top:0;width:80px;height:1012px;background:linear-gradient(90deg,transparent,rgba(60,40,20,.28) 50%,transparent)"></div>
 <div style="position:absolute;left:0;top:250px;width:920px;text-align:center;font-family:var(--serif);font-weight:600;font-size:40px;letter-spacing:16px;color:#6d5a40">${escH(BK.chapter ?? "")}</div>
 <div style="position:absolute;left:0;top:330px;width:920px;text-align:center;font-family:var(--serif);font-weight:800;font-size:108px;color:${PALETTE.PAPER_INK};letter-spacing:6px">${escH(BK.title ?? "")}</div>
 <div style="position:absolute;left:330px;top:500px;width:260px;height:2px;background:#8a7556"></div>
 <div style="position:absolute;left:0;top:540px;width:920px;text-align:center;font-family:var(--serif);font-weight:400;font-size:34px;color:#7d6a50;letter-spacing:4px">${escH(BK.subtitle ?? "")}</div>
 <div style="position:absolute;left:0;top:930px;width:920px;text-align:center;font-family:var(--serif);font-size:28px;color:#8a7556">· 1 ·</div>
 <div style="position:absolute;left:1760px;top:930px;font-family:var(--serif);font-size:28px;color:#8a7556">· 2 ·</div>`;
const paper = cv(book, 1840, 1012, "abs"); css(paper, { left: "0", top: "0", mixBlendMode: "multiply", opacity: ".35" });
{ const g = paper.getContext("2d"); const r = rng(11); for (let i = 0; i < 26000; i++) { g.fillStyle = `rgba(120,95,60,${r() * 0.18})`; g.fillRect(r() * 1840, r() * 1012, 1 + r() * 2, 1 + r() * 2); } }
const BOOK_HL = BK.highlight_lines ?? [0, 1], BOOK_ST = BK.strike_lines ?? [];
const lineEls = BK.lines.map((s, i) => {
  const d = el("div", "abs", book);
  css(d, { left: (i === 0 ? 1130 : 1042) + "px", top: 196 + i * 96 + "px", fontFamily: "var(--serif)", fontWeight: 500, fontSize: "46px", color: PALETTE.PAPER_INK, whiteSpace: "nowrap", letterSpacing: "2px" });
  d.innerHTML = `<span class="hl" style="position:absolute;left:-6px;right:-6px;top:10px;bottom:4px;background:${LEMON};mix-blend-mode:multiply;transform-origin:0 50%;transform:scaleX(0)"></span><span class="tx" style="position:relative">${escH(s)}</span><span class="st" style="position:absolute;left:-8px;right:-8px;top:50%;height:6px;margin-top:-1px;background:${RED};transform-origin:0 50%;transform:scaleX(0);border-radius:3px"></span>`;
  return { d, hl: d.querySelector(".hl"), st: d.querySelector(".st"), tx: d.querySelector(".tx") };
});
const stamp1 = makeStamp(book, BK.stamp ?? "真事", LAYOUT.STAMP_BOOK[2]);
const subShade = el("div", "abs", scBook); css(subShade, { left: "0", top: "880px", width: "1920px", height: "200px", background: "linear-gradient(180deg, rgba(10,8,6,0), rgba(10,8,6,.82) 55%)" });
function drawBook(t) {
  const inA0 = t < T.cut0, inA3 = t >= T.cut3 && t < T.sinkA + 12 * F;
  if (!show(scBook, inA0 || inA3)) return;
  lineEls.forEach((L, i) => { L.d.style.opacity = E.outCubic(prog(t, 0.12 + i * 2 * F, 7 * F)); });
  BOOK_HL.forEach((li, j) => { if (lineEls[li]) lineEls[li].hl.style.transform = `scaleX(${S3(prog(t, T.hl1 + j * MOTION.BOOK_HL_STEP * F, MOTION.BOOK_HL * F))})`; });
  const dimOthers = E.outCubic(prog(t, T.hl1, 10 * F));
  lineEls.forEach((L, i) => { L.tx.style.opacity = BOOK_HL.includes(i) ? 1 : lerp(1, 0.45, dimOthers); });
  BOOK_ST.forEach((li, j) => { if (lineEls[li]) lineEls[li].st.style.transform = `scaleX(${E.inOutCubic(prog(t, T.strike + j * MOTION.STRIKE_STEP * F, MOTION.STRIKE * F))})`; });
  const sk = stampK(t, T.stamp1);
  if (sk) hp(stamp1, { x: LAYOUT.STAMP_BOOK[0], y: LAYOUT.STAMP_BOOK[1], s: sk.s, o: sk.o, rz: MOTION.STAMP_TILT }); else stamp1.style.display = "none";
  const sh = shake(t, T.stamp1 + MOTION.STAMP * F);
  let s = 1 + MOTION.PUSH_BOOK * t, blur = 0, br = 1;
  subShade.style.opacity = inA0 ? E.outCubic(prog(t, T.pushIn + 0.2, 8 * F)) : 0;
  if (inA0) { const k = E.inCubic(prog(t, T.pushIn, T.cut0 - T.pushIn)); s *= lerp(1, 2.3, k); blur = 16 * k; }   // 最后 0.5 s 加速推进到字里 + 模糊
  if (inA3) { const k = E.outCubic(prog(t, T.cut3, 12 * F)); s = lerp(1.16, 1.0, k) * (1 + 0.006 * (t - T.cut3)); blur = 16 * (1 - k); }   // 回书页由糊到清拉开
  book.style.transform = `translate(${sh}px,${sh * 0.4}px) scale(${s})`;
  const sa = sink(t, T.sinkA); if (t >= T.sinkA) { blur = Math.max(blur, MOTION.SINK_BLUR * sa.out); br = lerp(1, MOTION.SINK_BR, sa.out); }
  scBook.style.filter = filt(blur, br);
}

// =====================================================================
// 场 H：钩子热身——真实报道截图快切（约 1–2.5 s 一张），坐实"小说"
// =====================================================================
const H = HOOK.map((h) => {
  need(h.material, "cold_open.shots");
  const sc = scene(); const bg = bgCopy(sc, h.material); const card = shot(sc, h.material, h.crop, h.width ?? 1500, { hl: h.hl || [] }); const trEl = h.tr ? makeTr(sc) : null;
  let box = null;
  if (h.box) { box = el("div", "abs", card.card); const s = card.sc, r = h.box.rect; css(box, { left: (r[0] - card.crop[0]) * s + "px", top: (r[1] - card.crop[1]) * s + "px", width: r[2] * s + "px", height: r[3] * s + "px", border: `6px solid ${AMBER}`, borderRadius: "8px", boxSizing: "border-box", transformOrigin: "0 50%" }); }
  return { ...h, sc, bg, card, trEl, boxEl: box, boxT: h.box ? at(h.box.at) : null };
});
function drawH(t) {
  H.forEach((h) => {
    if (!show(h.sc, t >= h.t0 && t < h.t1)) return;
    const lt = t - h.t0, y = h.y ?? LAYOUT.HOOK_Y;
    const k = E.outCubic(prog(t, h.t0, MOTION.HOOK_DEBLUR * F));
    hp(h.card.box, { x: 960, y, s: (0.985 + 0.015 * k) * (1 + MOTION.PUSH_HOOK * lt), blur: 6 * (1 - k) });
    h.bg.style.transform = `scale(${1.02 + 0.01 * lt})`;
    if ((h.hl || []).length) h.card.set(hlRows(t, h.hlT, h.card.rows.length, h.hl_frames ?? MOTION.HL_ROW, h.hl_gap ?? MOTION.HL_GAP), E.outCubic(prog(t, h.hlT, 9 * F)), { z: (h.zoom || 0) * E.inOutCubic(prog(t, h.hlT + 6 * F, 1.0)) });
    if (h.trEl) drawTr(h.trEl, h.tr, t, h.t0 + 3 * F, 960, y + h.card.H / 2 - 4);   // 每条完整停 ≥1 s
    if (h.boxEl) {   // 琥珀框框出关键处，落定那一帧 RGB 错位 5 帧
      const f = (t - h.boxT) / F, gk = E.outCubic(prog(t, h.boxT, 6 * F));
      h.boxEl.style.opacity = gk; h.boxEl.style.transform = `scaleX(${gk})`;
      h.card.card.style.filter = f >= 0 && f < 5 ? `drop-shadow(${-12 * (1 - f / 5)}px 0 0 rgba(255,40,60,.8)) drop-shadow(${12 * (1 - f / 5)}px 0 0 rgba(40,220,255,.8))` : "none";
    }
  });
}

// =====================================================================
// 场 B：左右对立（左圆形素材 / 右半屏素材）+ 两侧巨字 + 黄色问句条
// =====================================================================
const scE = scene(); css(scE, { background: "#030407" });
const stars = cv(scE); { const g = stars.getContext("2d"); const r = rng(9); for (let i = 0; i < 700; i++) { g.fillStyle = `rgba(255,255,255,${r() * r() * 0.7})`; const s = r() < 0.05 ? 2.2 : 1.1; g.fillRect(r() * 1920, r() * 1080, s, s); } }
const LM = need(OP.left.material, "opposition.left"), RM = need(OP.right.material, "opposition.right");
const ED = LAYOUT.EARTH_D, ER = ED / 2;
const earthBox = el("div", "abs " + (isPH(LM) ? "ph" : "real"), scE); css(earthBox, { width: ED + "px", height: ED + "px", borderRadius: "50%", overflow: "hidden", WebkitMaskImage: `radial-gradient(circle ${ER - 10}px at 50% 50%, #000 ${ER - 32}px, transparent ${ER - 18}px)`, background: "#1b1d22" });
const earthImg = el("img", "abs", earthBox); css(earthImg, { left: "-90px", top: "-90px", width: ED + 180 + "px", height: ED + 180 + "px", maxWidth: "none", objectFit: "cover", display: isPH(LM) ? "none" : "block" });
const clockBox = el("div", "abs " + (isPH(RM) ? "ph" : "real"), scE); css(clockBox, { left: "960px", top: "0", width: "960px", height: "1080px", overflow: "hidden", background: "#15171b" });
const clockImg = el("img", "abs", clockBox); if (!isPH(RM)) clockImg.src = IMG[RM].src; css(clockImg, { left: "-200px", top: "0", width: "1624px", height: "1080px", objectFit: "cover", maxWidth: "none", filter: "brightness(.62) saturate(.9)", display: isPH(RM) ? "none" : "block" });
const clockEdge = el("div", "abs", clockBox); css(clockEdge, { left: "0", top: "0", width: "260px", height: "1080px", background: "linear-gradient(90deg,#030407,rgba(3,4,7,0))" });
const wordL = el("div", "abs", scE), wordR = el("div", "abs", scE);
css(wordL, { fontWeight: 900, fontSize: LAYOUT.WORD_SIZE + "px", lineHeight: "1", whiteSpace: "nowrap", color: WHITE, letterSpacing: "4px" });
css(wordR, { fontWeight: 900, fontSize: LAYOUT.WORD_SIZE + "px", lineHeight: "1", whiteSpace: "nowrap", color: AMBER, letterSpacing: "4px" });
wordL.textContent = OP.left.word; wordR.textContent = OP.right.word;
const labL = el("div", "abs", scE), labR = el("div", "abs", scE);
for (const l of [labL, labR]) css(l, { fontSize: LAYOUT.LABEL_SIZE + "px", fontWeight: 800, color: WHITE, whiteSpace: "nowrap", background: "rgba(8,10,14,.78)", padding: "6px 22px 10px" });
labL.innerHTML = mk(OP.left.label); labR.innerHTML = mk(OP.right.label);
const qbar = el("div", "abs", scE);
qbar.innerHTML = `<div class="bg" style="position:absolute;inset:0;background:${AMBER};transform-origin:0 50%"></div><div class="tx" style="position:relative;padding:12px 40px 16px;font-size:${LAYOUT.QBAR_SIZE}px;font-weight:900;color:#111;white-space:nowrap"></div>`;
const qbg = qbar.querySelector(".bg"), qtx = qbar.querySelector(".tx"); const QTEXT = OP.question.text, QK = OP.question.red_from ?? [...QTEXT].length;
function slam(t, ts, s0) { const k = E.outCubic(prog(t, ts, MOTION.SLAM * F)); const f = (t - ts) / F; const rgb = f >= 0 && f < MOTION.SLAM_RGB ? (1 - f / MOTION.SLAM_RGB) : 0; return { s: lerp(s0, 1, k), o: clamp(f / 2), rgb, blur: (1 - k) * 6 }; }
function drawE(t) {
  const sa = sink(t, T.sinkA);
  if (!show(scE, t >= sa.inStart && t < T.cut4)) return;
  const lt = t - sa.inStart;
  // 左素材：先居中，右素材进场时让到左半边
  const ck = E.inOutCubic(prog(t, T.clk, 14 * F));
  if (!isPH(LM)) { const im = frameAt(LM, lt); if (earthImg.src !== im.src) earthImg.src = im.src; }
  hp(earthBox, { x: lerp(960, LAYOUT.LEFT_X, ck), y: lerp(500, 560, ck), s: lerp(1, 0.86, ck) * (1 + 0.006 * lt) });
  clockBox.style.display = ck > 0 ? "block" : "none"; clockBox.style.clipPath = `inset(0 0 0 ${(1 - ck) * 100}%)`; clockImg.style.transform = `scale(${1.04 + 0.01 * (t - T.clk)})`;
  if (!isPH(RM) && FRAMES[RM]) { const im = frameAt(RM, t - T.clk); if (clockImg.src !== im.src) clockImg.src = im.src; }
  const dimW = E.outCubic(prog(t, T.qbar, 10 * F));
  const L = slam(t, T.words, MOTION.SLAM_S0_L), R = slam(t, T.clk + MOTION.SLAM_R_DELAY * F, MOTION.SLAM_S0_R);
  for (const [e, k, ts, x] of [[wordL, L, T.words, lerp(960, LAYOUT.LEFT_X, ck)], [wordR, R, T.clk + MOTION.SLAM_R_DELAY * F, LAYOUT.RIGHT_X]]) {
    if (t < ts) { e.style.display = "none"; continue; }
    hp(e, { x, y: LAYOUT.WORD_Y, s: k.s, o: k.o * lerp(1, 0.55, dimW), blur: k.blur });
    e.style.textShadow = (k.rgb > 0 ? `${-10 * k.rgb}px 0 rgba(255,40,60,.85), ${10 * k.rgb}px 0 rgba(40,220,255,.85), ` : "") + "0 4px 24px rgba(0,0,0,.8)";
  }
  const l1 = ee(t, T.lab1, 7, null, 0, { dy: 16 }), l2 = ee(t, T.lab2, 7, null, 0, { dy: 16 });
  hp(labL, { x: lerp(960, LAYOUT.LEFT_X, ck), y: LAYOUT.LABEL_Y + l1.dy, o: l1.o * lerp(1, 0.55, dimW), blur: l1.blur }); hp(labR, { x: LAYOUT.RIGHT_X, y: LAYOUT.LABEL_Y + l2.dy, o: l2.o * lerp(1, 0.55, dimW), blur: l2.blur });
  earthBox.style.opacity = lerp(1, 0.6, dimW); clockBox.style.opacity = lerp(1, 0.6, dimW);
  if (t >= T.qbar) { qbar.style.display = "block"; qbg.style.transform = `scaleX(${E.outCubic(prog(t, T.qbar, MOTION.QBAR_WIPE * F))})`; const typed = [...typeStr(QTEXT, t, T.qbar + MOTION.QBAR_QUIET * F)]; qtx.innerHTML = `<span>${typed.map((c, i) => (i >= QK ? `<span style="color:${RED}">${escH(c)}</span>` : escH(c))).join("")}</span><span style="visibility:hidden">${escH([...QTEXT].slice(typed.length).join(""))}</span>`; hp(qbar, { x: 960, y: LAYOUT.QBAR_Y, o: 1 }); }
  else qbar.style.display = "none";
  scE.style.filter = filt(MOTION.SINK_BLUR * (1 - sa.inn), lerp(MOTION.SINK_BR, 1, sa.inn));
}

// =====================================================================
// 场 C：整屏章节卡（全片唯一）→ 时间轴逐节点展开，每个节点挂一张原文卡（标题全程不动）
// =====================================================================
const scC = scene(); css(scC, { background: PALETTE.BG });
const cBg = el("div", "abs realbg", scC); css(cBg, { left: "-40px", top: "-40px", width: "2000px", height: "1160px", overflow: "hidden" });
if (TL.bg && !isPH(need(TL.bg, "timeline.bg"))) { const i = el("img", "abs", cBg); i.src = IMG[TL.bg].src; css(i, { left: "0", top: "0", width: "2000px", height: "1160px", objectFit: "cover", filter: "blur(2.5px) brightness(.42) saturate(.85)" }); } else cBg.classList.remove("realbg");
const chap = el("div", "abs", scC);
chap.innerHTML = `<div style="position:relative;padding-left:44px"><div class="kk cond" style="font-size:${LAYOUT.CH_KICK}px;letter-spacing:8px;color:${AMBER};white-space:nowrap;height:52px;margin-bottom:12px"></div><div style="position:relative"><div class="bar" style="position:absolute;left:-44px;top:12px;width:14px;height:118px;background:${AMBER};transform-origin:50% 100%"></div><div class="tt" style="font-size:${LAYOUT.CH_TITLE}px;font-weight:900;line-height:1.1;white-space:nowrap;color:${WHITE}"></div></div></div>`;
const chBar = chap.querySelector(".bar"), chT = chap.querySelector(".tt"), chK = chap.querySelector(".kk");
const { TLY, TL0, TL1, CARD_Y } = LAYOUT;
const track = el("div", "abs", scC); css(track, { left: TL0 + "px", top: TLY - 2 + "px", width: TL1 - TL0 + "px", height: "4px", background: "repeating-linear-gradient(90deg,rgba(255,255,255,.22) 0 14px,transparent 14px 26px)" });
const lineEl = el("div", "abs", scC); css(lineEl, { left: TL0 + "px", top: TLY - 3 + "px", height: "6px", background: AMBER, borderRadius: "3px", boxShadow: `0 0 14px rgba(240,192,47,.55)` });
const headEl = el("div", "abs", scC); css(headEl, { width: "18px", height: "18px", borderRadius: "50%", background: "#fff", boxShadow: `0 0 10px 4px rgba(255,255,255,.9), 0 0 36px 14px rgba(240,192,47,.75)` });
const axBreak = el("div", "abs", scC); axBreak.innerHTML = `<div style="position:relative;width:44px;height:40px"><div style="position:absolute;left:4px;top:4px;width:14px;height:32px;background:${PALETTE.BG}"></div><div style="position:absolute;left:24px;top:4px;width:14px;height:32px;background:${PALETTE.BG}"></div><div style="position:absolute;left:10px;top:0;width:3px;height:40px;background:${GREY};transform:skewX(-24deg)"></div><div style="position:absolute;left:30px;top:0;width:3px;height:40px;background:${GREY};transform:skewX(-24deg)"></div></div>`;
const nodeEls = NODES.map((n) => {
  const dot = el("div", "abs", scC); css(dot, { width: "34px", height: "34px", borderRadius: "50%", background: n.red ? RED : AMBER, border: "5px solid #fff", boxSizing: "border-box", boxShadow: `0 0 18px ${n.red ? "rgba(219,41,59,.7)" : "rgba(240,192,47,.6)"}` });
  const yr = el("div", "abs din", scC); css(yr, { fontSize: "72px", whiteSpace: "nowrap", lineHeight: "1" }); yr.innerHTML = `${escH(n.year)}<span style="font-size:32px;margin-left:10px;color:${GREY}">${escH(n.date ?? "")}</span>`;
  const ev = el("div", "abs", scC); css(ev, { fontSize: "44px", fontWeight: 800, whiteSpace: "nowrap" }); ev.textContent = n.event;
  const link = el("div", "abs", scC); css(link, { width: "3px", background: n.red ? RED : AMBER, transformOrigin: "50% 0" });
  const card = n.card ? shot(scC, need(n.card.material, "timeline.nodes"), n.card.crop, n.card.width ?? 900, { hl: n.card.hl || [] }) : null; if (card) card.tag.style.display = "block";
  return { dot, yr, ev, link, card, tr: makeTr(scC, 36) };
});
const CNT = TL.count;
const cardCnt = CNT && CNT.card ? shot(scC, need(CNT.card.material, "timeline.count"), CNT.card.crop, CNT.card.width ?? 1200, { hl: CNT.card.hl || [] }) : null; if (cardCnt) cardCnt.tag.style.display = "block"; const trCnt = makeTr(scC, 36);
const bCnt = el("div", "abs", scC); css(bCnt, { whiteSpace: "nowrap", lineHeight: "1" });
function headX(t) {
  let x = TL0, a = TL0;
  for (const n of NODES) { const dur = (a === TL0 ? MOTION.TL_FIRST : MOTION.TL_SEG) * F, k = prog(t, n.tn - dur, dur); if (k <= 0) break; x = lerp(a, n.x, 1 - Math.pow(1 - k, MOTION.TL_POW)); a = n.x; }
  return x;
}
function drawC(t) {
  const sb = sink(t, T.sinkB);
  if (!show(scC, t >= T.cut4 && t < sb.inStart)) return;
  cBg.style.opacity = E.outCubic(prog(t, T.head - 0.1, 14 * F)); cBg.style.transform = `scale(${1.02 + 0.004 * Math.max(0, t - T.head)})`;
  // 章节卡：黄竖条 3 帧 → 标题逐字由糊到清（每字 5 帧、错 2 帧）→ 英文小标每帧 3 个字符
  const c0 = T.cut4 + F;
  chBar.style.transform = `scaleY(${E.outCubic(prog(t, c0, MOTION.CH_BAR * F))})`;
  chT.innerHTML = typeBlur(TL.title, t, c0 + 3 * F, { per: 2, n: 5, dx: 0.35 });
  chK.textContent = typeStr(TL.kicker ?? "", t, c0 + 12 * F, MOTION.CH_KICK_PER_F);
  hp(chap, { x: LAYOUT.CH_X, y: LAYOUT.CH_Y, ax: 0, ay: 0.5 });   // 标题全程不动不缩
  const layerS = 1 + MOTION.PUSH_LAYER * Math.max(0, t - T.head); scC.style.transform = `scale(${layerS})`; scC.style.transformOrigin = "960px 500px";
  const tk = E.outCubic(prog(t, T.head + 4 * F, 10 * F)); track.style.opacity = tk;
  const hx = headX(t); lineEl.style.width = Math.max(0, hx - TL0) + "px"; lineEl.style.display = hx > TL0 + 1 ? "block" : "none";
  const bi = TL.break_after;   // 断轴符号：节点间距不按比例时画在两节点中间
  if (bi != null && NODES[bi + 1]) { const bxm = (NODES[bi].x + NODES[bi + 1].x) / 2; hp(axBreak, { x: bxm, y: TLY, o: hx > bxm ? 1 : 0 }); } else axBreak.style.display = "none";
  const moving = NODES.some((n) => t > n.tn - MOTION.TL_SEG * F && t < n.tn + 2 * F);
  hp(headEl, { x: hx, y: TLY, o: tk * (moving ? 1 : 0.55) });
  const cur = NODES.reduce((a, n, i) => (t >= n.tn ? i : a), -1);
  NODES.forEach((n, i) => {
    const N = nodeEls[i], tn = n.tn, k = E.outCubic(prog(t, tn, MOTION.NODE_POP * F));
    hp(N.dot, { x: n.x, y: TLY, s: k, o: k > 0 ? 1 : 0 });
    const ly = ee(t, tn + 3 * F, 7, null, 0, { dy: 18 }), lv = ee(t, tn + 6 * F, 7, null, 0, { dy: -14 });
    const old = cur > i;
    N.yr.style.color = n.red ? RED : i === cur ? AMBER : WHITE;
    hp(N.yr, { x: n.x, y: TLY - 82 + ly.dy, o: ly.o * (old ? 0.55 : 1), blur: ly.blur });
    N.ev.style.color = n.red ? RED : WHITE;
    hp(N.ev, { x: n.x, y: TLY + 66 + lv.dy, o: lv.o * (old ? 0.55 : 1), blur: lv.blur });
    if (!N.card) { N.link.style.display = "none"; return; }
    // 节点下挂原文卡：节点亮起 4 帧后由糊到清浮上来；下一个节点前 2 帧退场
    const tOut = i < NODES.length - 1 ? NODES[i + 1].tn - 2 * F : (T.count != null ? T.count - 2 * F : T.sinkB);
    const ce = ee(t, tn + 4 * F, MOTION.CARD_IN, tOut, MOTION.CARD_OUT, { dy: 30, s0: 0.97 });
    const cy = CARD_Y + N.card.H / 2;
    hp(N.card.box, { x: 960, y: cy + ce.dy, s: ce.s, o: ce.o, blur: ce.blur });
    if (N.card.rows.length) N.card.set(hlRows(t, tn + 14 * F, N.card.rows.length), E.outCubic(prog(t, tn + 14 * F, 9 * F)));
    drawTr(N.tr, n.tr, t, tn + 5 * F, 960, cy + N.card.H / 2 + (N.card.H < 200 ? 44 : -28), { tout: tOut });   // 压在卡片下沿（矮卡放在下方），不碰字幕带
    const lk = ce.o; const top = cy - N.card.H / 2 * ce.s + ce.dy;
    const dx = 960 - n.x, dy = top - (TLY + 96), len = Math.hypot(dx, dy);
    css(N.link, { left: n.x + "px", top: TLY + 96 + "px", height: len * E.outCubic(prog(t, tn + 4 * F, 10 * F)) + "px", transform: `rotate(${-Math.atan2(dx, dy)}rad)`, opacity: lk * 0.8, display: lk > 0.01 ? "block" : "none" });
  });
  // 讲完：原文卡 + 大数字计数（easeOutCubic 32 帧，落定在口播说出这个数时）
  if (CNT) {
    if (cardCnt) {
      const ce = ee(t, T.count + 6 * F, MOTION.CARD_IN, null, 0, { dy: 30, s0: 0.97 });
      hp(cardCnt.box, { x: 860, y: CARD_Y + cardCnt.H / 2 + 20 + ce.dy, s: ce.s, o: ce.o, blur: ce.blur });
      cardCnt.set(hlRows(t, T.count + 14 * F, cardCnt.rows.length), E.outCubic(prog(t, T.count + 14 * F, 9 * F)));
      drawTr(trCnt, CNT.tr, t, T.count + 12 * F, 860, CARD_Y + cardCnt.H + 26);
    }
    const v = Math.round(countOut(t, T.count, MOTION.COUNT, CNT.from ?? 0, CNT.value)); const ck = ee(t, T.count - 2 * F, 7, null, 0, { dy: 20 });
    bCnt.innerHTML = `<span class="din" style="font-size:120px;color:${WHITE}">${v}</span><span style="font-size:58px;font-weight:900;margin-left:10px;color:${AMBER}">${escH(CNT.unit ?? "")}</span>`;
    hp(bCnt, { x: cardCnt ? 1680 : 960, y: CARD_Y + (cardCnt ? cardCnt.H / 2 : 60) + 20 + ck.dy, ax: 0.5, o: ck.o, blur: ck.blur });
  }
  if (t >= T.sinkB) { const so = sb.out; scC.style.filter = filt(MOTION.SINK_BLUR * so, lerp(1, MOTION.SINK_BR, so)); } else scC.style.filter = "none";
}

// =====================================================================
// 场 D：右侧透视浮窗（原页面依次换层）+ 左侧信息块 + 人名条 → 米白数据卡 + 酒红块 + 红章 → 收束素材
// =====================================================================
const scD = scene(); css(scD, { background: "#07080a" });
const WN = LAYOUT.WIN;
const dBg = WINS.map((w) => bgCopy(scD, need(w.material, "briefing.windows"), { br: w.bg_dim ?? 0.18 }));
const win = el("div", "abs", scD); css(win, { left: WN.x + "px", top: WN.y + "px", width: WN.w + "px", height: WN.h + "px", perspective: "1800px" });
const winIn = el("div", "abs", win); css(winIn, { left: "0", top: "0", width: WN.w + "px", height: WN.h + "px", borderRadius: "14px", overflow: "hidden", border: "2px solid rgba(255,255,255,.6)", boxShadow: "0 30px 80px rgba(0,0,0,.7)", transformOrigin: "100% 50%", transform: `rotateY(${WN.rotY}deg)`, background: "#fff" });
const WS = WINS.map((w) => shot(winIn, w.material, w.crop, WN.w, { hl: w.hl || [], radius: 0, shadow: false }));
for (const w of WS) css(w.box, { left: "0", top: (WN.h - w.H) / 2 + "px" });   // 裁不满就上下留网页白底
const trD = makeTr(scD, 42);
const OUT = BR.outro && BR.outro.material ? need(BR.outro.material, "briefing.outro") : null;
const OD = LAYOUT.OUTRO;
const dEarth = el("div", "abs " + (OUT && !isPH(OUT) ? "real" : "ph"), scD); css(dEarth, { left: OD.x + "px", top: OD.y + "px", width: OD.d + "px", height: OD.d + "px", overflow: "hidden", WebkitMaskImage: `radial-gradient(circle ${OD.d * 0.4}px at 50% 50%, #000 ${OD.d * 0.4 - 22}px, transparent ${OD.d * 0.4 - 8}px)`, display: "none" });
const dEarthImg = el("img", "abs", dEarth); css(dEarthImg, { left: "-86px", top: "-86px", width: OD.d + 172 + "px", height: OD.d + 172 + "px", maxWidth: "none", objectFit: "cover" });
scD.insertBefore(dEarth, win);   // 收束素材在浮窗下面：浮窗退场后才露出
const info = el("div", "abs", scD); css(info, { left: LAYOUT.INFO.x + "px", top: LAYOUT.INFO.y + "px", width: LAYOUT.INFO.w + "px" });
info.innerHTML = `<div class="t din" style="font-size:84px;color:${AMBER};white-space:nowrap;line-height:1.1"></div><div class="t2" style="font-size:68px;font-weight:900;color:${AMBER};white-space:nowrap;line-height:1.2"></div><div class="b1" style="margin-top:22px;font-size:44px;font-weight:600;color:#F1F1F1;white-space:nowrap"></div><div class="b2" style="margin-top:10px;font-size:44px;font-weight:700;color:#F1F1F1;white-space:nowrap"></div>`;
const iT = info.querySelector(".t"), iT2 = info.querySelector(".t2"), iB1 = info.querySelector(".b1"), iB2 = info.querySelector(".b2");
const NM = BR.name;
const nameS = el("div", "abs", scD); css(nameS, { left: LAYOUT.NAME.x + "px", top: LAYOUT.NAME.y + "px", height: "116px", width: "720px" });
nameS.innerHTML = `<div class="bar" style="position:absolute;left:0;top:0;width:10px;height:116px;background:${AMBER}"></div><div class="plate" style="position:absolute;left:10px;top:0;height:116px;width:660px;background:${PALETTE.PLATE};transform-origin:0 50%"></div><div class="nm cond" style="position:absolute;left:40px;top:6px;font-size:64px;color:#fff;letter-spacing:3px;white-space:nowrap"></div><div class="sub" style="position:absolute;left:42px;top:70px;font-size:34px;white-space:nowrap"><span style="color:#fff">${escH(NM?.sub ?? "")}</span><span style="color:${GREY};margin-left:14px">${escH(NM?.sub_grey ?? "")}</span></div>`;
const nBar = nameS.querySelector(".bar"), nPlate = nameS.querySelector(".plate"), nNm = nameS.querySelector(".nm"), nSub = nameS.querySelector(".sub");
const DC = BR.data_card;
const dcard = el("div", "abs", scD);
dcard.innerHTML = DC ? `<div class="card" style="position:relative;width:${LAYOUT.DCARD.w}px;padding:34px 40px 38px;border-radius:12px;background:${CREAM};box-shadow:0 30px 80px rgba(0,0,0,.6);box-sizing:border-box">
 <div class="ti" style="font-size:70px;font-weight:900;color:${INK};line-height:1.1">${escH(DC.title ?? "")}</div>
 <div class="st" style="font-size:34px;color:#6c6a66;margin-top:8px">${escH(DC.subtitle ?? "")}</div>
 <div class="cell" style="margin-top:28px"><div class="lb" style="font-size:36px;font-weight:700;color:${INK};margin-bottom:10px">${escH(DC.label ?? "")}</div><div class="blk" style="position:relative;height:190px;border-radius:8px;overflow:hidden"><div class="num din" style="position:absolute;left:0;right:0;top:0;bottom:0;text-align:center;line-height:190px;font-size:132px;color:#fff;white-space:nowrap"></div><div class="sheen" style="position:absolute;top:-40px;bottom:-40px;width:120px;background:linear-gradient(90deg,transparent,rgba(255,255,255,.55),transparent);transform:skewX(-20deg)"></div></div></div>
</div>` : "";
const dCard = dcard.querySelector(".card"), dTi = dcard.querySelector(".ti"), dSt = dcard.querySelector(".st");
const cell = DC ? { c: dcard.querySelector(".cell"), blk: dcard.querySelector(".blk"), num: dcard.querySelector(".num"), sheen: dcard.querySelector(".sheen") } : null;
const stamp2 = BR.stamp ? makeStamp(scD, BR.stamp.text, LAYOUT.STAMP_D[2]) : null;
const wineFill = (k) => `color-mix(in srgb, ${WINE} ${Math.round(k * 100)}%, #E9C9D0)`;
const INFO = BR.info || [];
function phaseAt(t) { let p = 0; WINS.forEach((w, i) => { if (i > 0 && t >= w.ts) p = i; }); return p; }
function drawD(t) {
  const sb = sink(t, T.sinkB);
  if (!show(scD, t >= sb.inStart)) return;
  const ph = phaseAt(t);
  dBg.forEach((b, i) => { b.style.display = i === ph ? "block" : "none"; b.style.transform = `scale(${1.03 + 0.008 * (t - sb.inStart)})`; });
  // 浮窗：原页面依次换层（模糊交叉 8 帧）
  const wk = E.outCubic(prog(t, sb.inStart, MOTION.SINK_IN * F));
  const xs = WINS.map((w, i) => (i === 0 ? 1 : E.inOutCubic(prog(t, w.ts, 8 * F))));
  WS.forEach((w, i) => { const o = xs[i] * (i + 1 < WS.length ? 1 - xs[i + 1] : 1); w.box.style.opacity = o; w.box.style.display = o > 0 ? "block" : "none"; });
  WINS.forEach((w, i) => { if (w.hlT == null) { WS[i].set([], 0); return; } WS[i].set(hlRows(t, w.hlT, WS[i].rows.length, w.hl_frames ?? MOTION.HL_ROW, w.hl_gap ?? MOTION.HL_GAP), E.outCubic(prog(t, w.hlT, 9 * F)), { z: (w.zoom ?? 0.3) * E.inOutCubic(prog(t, w.hlT + 8 * F, w.zoom_dur ?? 0.9)) }); });
  { const last = ph === WINS.length - 1 && DC, w = WINS[ph];
    const t0 = ph === 0 ? T.dIn + 0.6 : w.ts + (last ? 10 : 4) * F, tout = ph + 1 < WINS.length ? WINS[ph + 1].ts : null;
    const xy = last ? [LAYOUT.INFO.x, 690] : [860, 800];
    drawTr(trD, w.tr, t, t0, xy[0], xy[1], { ax: 0, tout }); }
  const xl = WINS.length > 1 ? xs[WINS.length - 1] : 0;
  const winX = WINS.length > 1 && t >= T.lastSwap ? -lerp(0, 40, xl) : 0;
  const wOut = T.stamp2 != null ? E.inCubic(prog(t, T.stamp2 + 6 * F, 9 * F)) : 0;
  hp(win, { x: WN.x + winX + 60 * wOut, y: WN.y, ax: 0, ay: 0, o: wk * (1 - wOut), blur: (1 - wk) * 12 + 10 * wOut });
  if (OUT && T.stamp2 != null) {   // 收束素材：浮窗退场时才出现，不从浮窗下沿露边
    const ek = E.outCubic(prog(t, T.stamp2 + 6 * F, 9 * F)), eb = E.outCubic(prog(t, T.stamp2 + 8 * F, 12 * F));
    dEarth.style.display = ek > 0 ? "block" : "none"; dEarth.style.opacity = ek;
    if (!isPH(OUT)) { const im = frameAt(OUT, t - T.lastSwap); if (dEarthImg.src !== im.src) dEarthImg.src = im.src; }
    dEarthImg.style.filter = `brightness(${lerp(0.45, 1, eb)})`; dEarth.style.transform = `scale(${1 + 0.01 * Math.max(0, t - T.lastSwap)})`;
  }
  const sh = T.stamp2 != null ? shake(t, T.stamp2 + MOTION.STAMP * F) : 0;
  // 左侧信息块：每份页面一组（标题逐字 → 正文 +7 帧 → 第 2 行 +2 帧），人名条只出一次
  const infoEnd = DC ? T.lastSwap : Infinity;
  const outInfo = E.inCubic(prog(t, infoEnd, 7 * F));
  if (INFO.length && t < infoEnd + 8 * F) {
    info.style.display = "block"; info.style.opacity = 1 - outInfo; info.style.filter = outInfo > 0 ? `blur(${10 * outInfo}px)` : "none";
    const g = Math.min(ph, INFO.length - 1), t0 = g === 0 ? T.info : WINS[g].ts + 2 * F, I = INFO[g];
    iT.innerHTML = typeBlur(I.date ?? "", t, t0, { per: 1, n: 5 }); iT2.innerHTML = typeBlur(I.title ?? "", t, t0 + 10 * F, { per: 1, n: 5 });
    const b1 = ee(t, t0 + 17 * F, 7, null, 0, { dy: 12 }), b2 = ee(t, t0 + 19 * F, 7, null, 0, { dy: 12 });
    iB1.textContent = I.line1 ?? ""; iB2.innerHTML = mk(I.line2 ?? "");
    iB1.style.opacity = b1.o; iB1.style.filter = `blur(${b1.blur}px)`; iB2.style.opacity = b2.o; iB2.style.filter = `blur(${b2.blur}px)`;
    if (NM) {
      const n0 = T.name; nameS.style.display = t >= n0 ? "block" : "none"; nameS.style.opacity = 1 - outInfo;
      nBar.style.transform = `scaleY(${E.outCubic(prog(t, n0, 3 * F))})`; nPlate.style.transform = `scaleX(${E.outCubic(prog(t, n0 + 2 * F, 4 * F))})`;
      nNm.textContent = typeStr(NM.name, t, n0 + 5 * F, 0.5); nSub.style.opacity = E.outCubic(prog(t, n0 + 10 * F, 5 * F));
    } else nameS.style.display = "none";
  } else { info.style.display = "none"; nameS.style.display = "none"; }
  // 米白数据卡：卡 → 标题 → 副标题 → 酒红块各错 2 帧；日期直接由糊到清，数量才计数
  const c0 = T.lastSwap + 4 * F;
  if (DC && t >= c0) {
    dcard.style.display = "block";
    const ck = ee(t, c0 + 2 * F, 4, null, 0, { dy: 0, s0: 1.05, blur0: 4 });
    dCard.style.opacity = ck.o; dCard.style.filter = ck.blur > 0.05 ? `blur(${ck.blur}px)` : "none"; dCard.style.transform = `scale(${ck.s})`; dCard.style.transformOrigin = "0 0";
    dTi.style.opacity = ee(t, c0 + 3 * F, 5).o; dSt.style.opacity = ee(t, c0 + 5 * F, 5).o;
    const st = c0 + 6 * F, fk = E.outCubic(prog(t, st, 6 * F)); cell.c.style.opacity = E.outCubic(prog(t, st - 2 * F, 5 * F));
    cell.blk.style.background = wineFill(fk);
    const cnt = DC.count;
    const nT = cnt ? T.data - MOTION.COUNT * F : T.data;
    if (cnt) cell.num.innerHTML = `${Math.round(countOut(t, nT, MOTION.COUNT, cnt.from ?? 0, cnt.to))}<span style="font-size:56px;margin-left:10px">${escH(cnt.unit ?? "")}</span>`;
    else cell.num.innerHTML = `${escH(DC.value ?? "")}<span style="font-size:60px">${escH(DC.value_small ?? "")}</span>`;
    const nk = E.outCubic(prog(t, cnt ? nT - 2 * F : T.data, 6 * F)); cell.num.style.opacity = nk; cell.num.style.filter = nk < 1 ? `blur(${(1 - nk) * 10}px)` : "none";
    const sp = prog(t, (cnt ? T.data : T.data + 8 * F), MOTION.SHEEN * F); cell.sheen.style.left = lerp(-160, 720, sp) + "px"; cell.sheen.style.opacity = sp > 0 && sp < 1 ? 1 : 0;
    hp(dcard, { x: LAYOUT.DCARD.x + sh, y: LAYOUT.DCARD.y, ax: 0, ay: 0 });
  } else dcard.style.display = "none";
  if (stamp2) { const sk = stampK(t, T.stamp2); if (sk) hp(stamp2, { x: LAYOUT.STAMP_D[0] + sh, y: LAYOUT.STAMP_D[1], s: sk.s, o: sk.o, rz: MOTION.STAMP_TILT }); else stamp2.style.display = "none"; }
  scD.style.filter = filt(MOTION.SINK_BLUR * (1 - sb.inn), lerp(MOTION.SINK_BR, 1, sb.inn));
  scD.style.transform = `scale(${1 + 0.004 * (t - sb.inStart)})`;
}

// ---------- 来源角标（左上）：真实素材写"发布方 · 日期 · 说明"，代码画写"示意画面" ----------
const DRAWN = C.drawn_badge ?? "示意画面";
function srcFor(t) {
  if (t < T.cut0) return t > 0.3 ? DRAWN : null;
  for (const h of HOOK) if (t >= h.t0 && t < h.t1) return badge(h.material);
  if (t < T.sinkA + 12 * F) return DRAWN;
  if (t < T.cut4) return t < T.clk ? badge(LM) : OP.badge_both ?? `${badge(LM)}（左）· ${badge(RM)}（右）`;
  if (t < T.sinkB + 12 * F) return t >= T.head && TL.bg ? "背景 · " + badge(TL.bg) : null;   // 时间轴：每张卡上方自带角标
  if (OUT && T.stamp2 != null && t >= T.stamp2 + 9 * F) return badge(OUT);
  return badge(WINS[phaseAt(t)].material);
}
// ---------- 字幕（遇硬切截断，不跨切点；问句条在屏时让位） ----------
const CUTS = [T.cut0, ...HOOK.slice(1).map((h) => h.t0), T.cut3, T.cut4];
const SUBS = CUE.phrases.flatMap((p, i) => {
  const nx = CUE.phrases[i + 1]; const gap = nx ? nx.t0 - p.t1 : 1; let t1 = gap < 0.3 ? nx.t0 - 0.05 : p.t1 + 0.2;
  const c = CUTS.find((c) => c > p.t0 + 0.05); if (c != null) t1 = Math.min(t1, c);
  const c0 = CUTS.find((c) => c > p.t0 - 0.3 && c <= p.t0 + 0.05);
  const q = { text: p.sub.replace(/[，。；：]$/, ""), t0: c0 != null ? Math.max(c0, p.t0 - 0.05) : p.t0 - 0.05, t1 };
  if (!p.sub_split) return [q];
  let s = q.t0; return p.sub_split.map((part, j) => { const e = part.until != null ? at(part.until) : q.t1; const r = { text: part.text, t0: s, t1: j === p.sub_split.length - 1 ? q.t1 : e }; s = e; return r; });
});
const grain = document.getElementById("grain").getContext("2d"), gimg = grain.createImageData(960, 540);

// 素材占比统计：可见的 .real（或 .ph）元素在画面里的面积 × 不透明度
window.material = function () {
  const vis = (e) => { let o = 1; for (let n = e; n && n !== document.body; n = n.parentElement) { const cs = getComputedStyle(n); if (cs.display === "none" || cs.visibility === "hidden") return 0; o *= +cs.opacity; } return o; };
  const area = (cls) => { let a = 0; for (const e of document.querySelectorAll("." + cls)) { const o = vis(e); if (o < 0.05) continue; const r = e.getBoundingClientRect(); const w = Math.max(0, Math.min(1920, r.right) - Math.max(0, r.left)), h = Math.max(0, Math.min(1080, r.bottom) - Math.max(0, r.top)); a += (w * h * o) / (1920 * 1080); } return Math.min(1, a); };
  return { real: area("real"), ph: area("ph"), bg: area("realbg") };
};

window.renderAt = (t) => {
  drawBook(t); drawH(t); drawE(t); drawC(t); drawD(t);
  const s = srcFor(t); if (s) { srcEl.style.display = "flex"; srcTxt.textContent = s; } else srcEl.style.display = "none";
  const q = SUBS.find((q) => t >= q.t0 && t < q.t1); subsEl.textContent = q && !(t >= T.qbar && t < T.cut4) ? q.text : "";
  fadeEl.style.opacity = E.inCubic(prog(t, T.end, MOTION.END_FADE));
  const r = rng(Math.floor(t * 30) + 1); const d = gimg.data; for (let i = 0; i < d.length; i += 4) { const g = r() * 255; d[i] = d[i + 1] = d[i + 2] = g; d[i + 3] = 255; } grain.putImageData(gimg, 0, 0);
};
window.renderAt(0);
window.ready = true;
