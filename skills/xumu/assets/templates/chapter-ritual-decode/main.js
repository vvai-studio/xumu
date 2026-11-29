import { clamp, lerp, prog, E, el, css, fmt } from "./lib.js";
import { loadContent, mediaURL, makeCue } from "./cue.js";

// 章节仪式解码讲解（chapter-ritual-decode）模板引擎。
// 来自样片《2038 年问题》v3.2 的 main.js：偏青黑舞台 + 透视网格地面（canvas 针孔投影），大字 / 标签 / 计数是 DOM；
// 所有画面是时间 t 的纯函数。renderAt(t) 是 async：换过的图都 decode() 完再截图。
// 流程：0 秒解码标题 → 证据卡（推近、荧光笔、译条）→ 两张卡 Y 轴翻转 → 终端录屏 → 4 帧变焦甩切 → 红色负数压实拍
// → 地面四节点时间轴 → 编号章节仪式（回顾闪切重画本片画面）→ 实拍 + 手册卡 → 地面计数环 → 全屏问句 → 第一 / 第二 → 大字收尾。
// 内容（字、时间、素材）全在 content.json，这里只留风格本身。

// =====================================================================
// 风格常量（对应 library/styles/chapter-ritual-decode/style.json）
// =====================================================================
// spec.palette / brief.material：换品牌时只换 G / HL / MARK 三项
const PALETTE = {
  BG: "#060A0B",        // 偏青纯黑舞台
  G: "#4EF5A6",         // 荧光绿：主角 / 正面 / 关键
  HL: "#4CFCAC",        // 发光线核心、绿底标签
  MARK: "#7DF7BF",      // 证据卡荧光笔
  RED: "#EC3C54", RED2: "#E7566C",   // 只给下跌 / 负面 / 溢出
  WHITE: "#F1F4F5", GREY: "#A2A6A7",
  CH_BG: "#030708",     // 章节卡近黑底
  LAB: "#121615",       // 标签底
  LINE_RGB: "86,128,118",   // 地面线（暗青灰）
};
// spec.fonts（不随包分发字体文件；按家族名引用）
const FONTS = {
  SANS: '"Noto Sans SC", "Source Han Sans SC", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", sans-serif',
  NUM: '"Bahnschrift", "DIN Alternate", "Barlow", "Noto Sans SC", sans-serif',
};
const F = 1 / 30;
// brief.motion：帧数（30 fps）
const MOTION = {
  DECODE_STAGGER: 3, DECODE_SCR: 7, DECODE_COOL: 2,   // 乱码解码：每字 7 帧、错 3 帧、2 帧冷却成白
  TITLE_START: 7, FLOOR_GROW: 4, LABEL_WIPE: 4, SUB_START: 32,   // 0 秒开场
  CARD_FADE: 5, CARD_DEBLUR: 7, CARD_MOVE: 12, CARD_OUT: 7,       // 卡片入场 / 退场
  HL_ROW: 10, HL_ROW_GAP: 8, VEIL: 0.5,                          // 荧光笔每行 10 帧、下一行晚 8 帧；其余文字压淡
  FOCUS: 14,            // 推近到高亮行 14 帧 inOutCubic
  FOCUS_W: 1440,        // 高亮框推到约 75% 画宽
  FLIP_OUT: 3, FLIP_IN: 7,                                       // Y 轴翻转换卡 / 换角标
  WHIP: [[1.06, 5], [1.18, 12], [1.3, 16]],                      // 4 帧变焦甩切：放大 + 糊，第 3 帧白闪 + 放射拉丝，第 4 帧 RGB 分离
  CRASH_UNDERSHOOT: 0.028, BEAT_RING: 18,                        // 大数字 −2.8% 下冲、撞线圆环
  NODE_RING: 12, NODE_RAYS: 7,
  ROLL_LAND_FLASH: 2,   // 数字落定后 2 帧白→绿
  RITUAL: { LINE: 11, FLASH1: [11, 13], RECAP: [11, 25], Q: [25, 29], FLASH2: 28, GO: [29, 33], CARD: [33, 51], FADE_OUT: 46, END_BLACK: 50, LEN: 51 },
  RITUAL_BLUR: 22, RITUAL_DIM: 0.7,
};
// brief.scene：版式（1920×1080 设计稿）
const LAYOUT = {
  TITLE_Y: 110, SUB_Y: 342, TITLE_SIZE: 200, SUB_SIZE: 118,
  CARD_Y: 450, TR_Y: 830, TAG_XY: [84, 104],
  BADGE: [1860, 60], BADGE_SIZE: 60,
  CH_NO_Y: 370, CH_TITLE_Y: 548, CH_EN_Y: 700, CH_NO: 168, CH_TITLE: 198, CH_EN: 46,
  Q1: [300, 250, 156], Q2: [470, 450, 200],
  RING: [520, 540], COUNT_X: 900,
  AX: [300, 1620, 640],
};
// 透视地面相机：开场缓推 / 时间轴俯视 / 章内低机位
const CAM = { open: { h: 400, f: 900, hy: 400, z0: 0, zPerS: 52 }, axis: { h: 560, f: 1900, hy: 300, z0: -1200, zPerS: 80 }, chapter: { h: 330, f: 950, hy: 470, z0: 1500, zPerS: 45 } };
const DEFAULT_GLYPHS = ["0", "1", "$", "#", "@", "{", "}", "&lt;", "&gt;", "/", "▚", "▞", "%", "&amp;", "◆"];

// =====================================================================
// 内容与时间表
// =====================================================================
const C = await loadContent();
const rootStyle = document.documentElement.style;
rootStyle.setProperty("--sans", FONTS.SANS); rootStyle.setProperty("--num", FONTS.NUM);
for (const [k, v] of Object.entries({ "--bg": PALETTE.BG, "--g": PALETTE.G, "--hl": PALETTE.HL, "--red": PALETTE.RED, "--white": PALETTE.WHITE, "--grey": PALETTE.GREY, "--lab": PALETTE.LAB, "--mark": PALETTE.MARK })) rootStyle.setProperty(k, v);
const { G, HL, RED, RED2, WHITE, GREY, CH_BG } = PALETTE;
const PKG = C._edition === "pack";
const CUE = makeCue(C.cue, 30), at = CUE.at;
await Promise.all([`900 100px ${FONTS.SANS}`, `500 40px ${FONTS.SANS}`, `700 100px ${FONTS.NUM}`].map((f) => document.fonts.load(f).catch(() => {})));
const DUR = C.video.duration ?? C.cue.duration;
const GLYPHS = (C.glyphs || DEFAULT_GLYPHS).map((g) => g.replace(/&(?!amp;|lt;|gt;)/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"));
const escH = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const MAT = C.materials || {};
const need = (id, where) => { if (!MAT[id]) throw new Error(`${where} 用到的素材槽 "${id}" 没在 materials 里`); return id; };
const isPH = (id) => !!(MAT[id].placeholder || (PKG && MAT[id].third_party));
const badge = (id) => (PKG && MAT[id].third_party && !MAT[id].placeholder && !/^示意/.test(MAT[id].badge) ? "示意 · " : "") + MAT[id].badge;

const TI = C.title, EV = C.evidence, FL = C.flip, TM = C.terminal, CR = C.crash, TLN = C.timeline, RT = C.ritual,
  EP = C.epoch, MN = C.manual, CT = C.counter, QU = C.question, S1 = C.first, S2 = C.second, END = C.ending;
for (const [id, w] of [[CR.footage, "crash.footage"], [EP.footage, "epoch.footage"], [QU.footage, "question.footage"], [END.footage, "ending.footage"]]) if (id) need(id, w);
const T = {};
T.clock = at(EV.at); T.wHL = EV.hl.map((h) => at(h.at)); T.wScroll = EV.scroll_at != null ? at(EV.scroll_at) : null; T.wTr = at(EV.tr.at);
T.b = at(FL.at); T.gTag = T.b + 8 * F; T.gHL = at(FL.a.hl_at); T.gTr = T.gHL + 4 * F;
T.flip = at(FL.flip_at); T.rTag = T.flip + 12 * F; T.rHL = T.flip + 18 * F; T.rTr = T.rHL + 12 * F;
T.c0 = at(TM.at);
const RECMAP = TM.remap.map(([a, r]) => [at(a), r]);   // 录屏时间重映射：[片内秒, 录屏秒]（剪掉等待、行间加速；录屏本身不改）
T.hit = at(TM.hit_at); T.neg = at(TM.neg_at);
T.whip = at(CR.at); T.cu = T.whip + 3 * F; T.cuOut = T.cu + (CR.hold ?? 1.55);
T.n = TLN.nodes.map((n) => at(n.at));
T.R = at(RT.at); T.R0 = Math.round((T.R + MOTION.RITUAL.LINE * F) * 30) / 30;   // 仪式起点对齐整帧
T.e = T.R0 + MOTION.RITUAL.LEN * F;              // 仪式结束、黑场淡出：章内实拍
T.eLab = at(EP.label_at);
T.man = at(MN.at); T.manHL = at(MN.hl_at);
T.eRoll = at(CT.roll_at); T.eIn = T.eRoll - 6 * F; T.eLand = at(CT.land_at); const ROLLF = (T.eLand - T.eRoll) / F;
T.q = at(QU.at); T.q2 = at(QU.decode_at);
T.b1 = at(S1.at); T.b1r = at(S1.formula_at); T.b1land = at(S1.land_at);
T.b2 = at(S2.at); T.b2a = at(S2.eq_at); T.b2go = at(S2.go_at); T.land = at(S2.land_at);
T.m2 = T.land + 10 * F; T.endBig = at(END.at); T.endFoot = T.endBig - 0.2; T.qBg = T.eLand + 6 * F; T.sign = T.endBig + 0.55;
const rf = (t) => (t - T.R0) / F + 1e-6;

// ---------- DOM ----------
const scene = document.getElementById("scene"), world = document.getElementById("world"), fore = document.getElementById("fore"), rit = document.getElementById("rit"), grpE = document.getElementById("grpE");
const footEl = document.getElementById("foot"), footImg = document.getElementById("footImg");
const floorCv = document.getElementById("floor"), fc = floorCv.getContext("2d");
const fxCv = document.getElementById("fx"), fx = fxCv.getContext("2d");
const subsEl = document.getElementById("subs"), srcEl = document.getElementById("src"), srcTxt = srcEl.querySelector("span");
const flashEl = document.getElementById("flash"), blackEl = document.getElementById("black");
const layerA = el("div", "abs", world); css(layerA, { inset: 0 });
const layerC = el("div", "abs", world); css(layerC, { inset: 0 });
const ev = el("div", "abs", fore); css(ev, { inset: 0 });          // 证据层（卡片、终端），甩切时随 #scene 一起糊
function hp(e, { x, y, s = 1, sx = 1, o = 1, blur = 0, ax = 0.5, ay = 0.5, rz = 0, ry = 0 }) {
  e.style.left = x + "px"; e.style.top = y + "px";
  e.style.transform = `translate(${-ax * 100}%,${-ay * 100}%) perspective(1400px) rotateY(${ry}deg) scale(${s * sx},${s}) rotate(${rz}deg)`;
  e.style.transformOrigin = `${ax * 100}% ${ay * 100}%`;
  e.style.opacity = o; e.style.filter = blur > 0.05 ? `blur(${blur}px)` : "none"; e.style.display = o <= 0.001 ? "none" : (e.dataset.d || "block");
}
function ee(t, tin, nin, tout, nout, { dy = 30, blur0 = 12, ein = E.outQuart } = {}) {
  const k = ein(prog(t, tin, nin * F)); const x = tout == null ? 0 : E.inCubic(prog(t, tout, nout * F));
  return { o: k * (1 - x), blur: blur0 * (1 - k) + 12 * x, dy: dy * (1 - k), k, x };
}
function hash(n) { n = Math.imul(n ^ (n >>> 16), 0x45d9f3b); n = Math.imul(n ^ (n >>> 16), 0x45d9f3b); return ((n ^ (n >>> 16)) >>> 0) / 4294967296; }
function glyph(t, i, salt = 0) { return GLYPHS[Math.floor(hash(Math.floor(t * 30 + 0.001) * 131 + i * 977 + Math.round(salt * 7919)) * GLYPHS.length)]; }
const isAscii = (ch) => /[\x00-\x7f]/.test(ch);
// 乱码解码：按 (t − 字起点) / 帧号确定性取符号；乱码期每字固定 1em（西文 0.6em）宽
function decodeHTML(str, t, t0, { stagger = MOTION.DECODE_STAGGER, scr = MOTION.DECODE_SCR, keep = [], color = WHITE, acc = G, salt = 0, fixed = false } = {}) {
  const fw = (ch) => (fixed ? `display:inline-block;width:${isAscii(ch) ? "0.6em" : "1em"};text-align:center;` : "");
  return [...str].map((ch, i) => {
    const s = t0 + i * stagger * F, f = (t - s) / F, c = escH(ch);
    if (f < 0) return `<span style="${fw(ch)}opacity:0">${c}</span>`;
    if (f < scr) return `<span style="color:${acc};text-shadow:0 0 22px ${acc};display:inline-block;width:${isAscii(ch) ? "0.6em" : "1em"};text-align:center;overflow:hidden;vertical-align:bottom">${glyph(t, i, salt)}</span>`;
    const cool = clamp((f - scr) / MOTION.DECODE_COOL); const col = keep.includes(i) ? acc : `color-mix(in srgb, ${acc} ${Math.round((1 - cool) * 100)}%, ${color})`;
    return `<span style="${fw(ch)}color:${col};text-shadow:0 0 ${Math.round(22 * (1 - cool))}px ${acc}">${c}</span>`;
  }).join("");
}
function riseHTML(str, t, t0, { stagger = 2, n = 3, accent = [], dy = 0.3, blur = 10 } = {}) {
  return [...str].map((ch, i) => {
    const k = E.outQuart(prog(t, t0 + i * stagger * F, n * F));
    return `<span style="display:inline-block;opacity:${k};transform:translateY(${(1 - k) * dy}em);filter:blur(${(1 - k) * blur}px);color:${accent.includes(i) ? G : "inherit"}">${ch === " " ? "&nbsp;" : escH(ch)}</span>`;
  }).join("");
}
const typed = (str, t, t0, perF = 1) => [...String(str ?? "")].slice(0, Math.floor(clamp((t - t0) / F * perF, 0, [...String(str ?? "")].length))).join("");
const io = (t, t0, nF, a, b) => lerp(a, b, E.inOutCubic(prog(t, t0, nF * F)));

// ---------- 图片解码：renderAt 等所有换过的图解码完再截图 ----------
let PENDING = [];
function setSrc(img, url) { if (img.dataset.u !== url) { img.dataset.u = url; img.src = url; } PENDING.push(img.decode().catch(() => {})); }
const frameURL = (id, i) => { const m = MAT[id]; const n = clamp(i, 0, m.count - 1) + 1; return mediaURL(C, m.frames.replace(/%0(\d)d/, (_, d) => String(n).padStart(+d, "0"))); };

// ---------- 实拍层（帧序列，30 fps，按 t 取帧；不在页面里 seek 视频） ----------
const clipLen = (id) => (MAT[id].usable ?? MAT[id].count / (MAT[id].fps || 30)) - 0.05;
function footAt(t) {
  if (t >= T.cu && t < T.cuOut + 3 * F) { const k = 1 - E.inCubic(prog(t, T.cuOut, 3 * F)); return { clip: CR.footage, ft: (CR.footage_start ?? 0.35) + (t - T.cu), o: k, br: 0.5, blur: 0, s: 1.03 + 0.014 * (t - T.cu) }; }
  if (t >= T.e - 0.1 && t < T.eIn + 8 * F) {
    const yieldK = E.outCubic(prog(t, T.man, 5 * F)), dim = E.outCubic(prog(t, T.man + F, 9 * F));
    const out = E.inCubic(prog(t, T.eIn, 8 * F));
    return { clip: EP.footage, ft: Math.max(0, t - T.e) * (EP.speed ?? 0.72), o: 1 - out, br: lerp(0.86, 0.3, dim), blur: 14 * yieldK, s: 1.02 + 0.012 * (t - T.e) };
  }
  if (t >= T.endFoot) { const k = E.outCubic(prog(t, T.endFoot, 10 * F)); return { clip: END.footage, ft: t - T.endFoot, o: k, br: 0.5, blur: 0, s: 1.02 + 0.012 * (t - T.endFoot) }; }
  if (t >= T.qBg && QU.footage) { const k = E.outCubic(prog(t, T.qBg, 6 * F)), x = E.outCubic(prog(t, T.b1 - 0.1, 6 * F)); return { clip: QU.footage, ft: (t - T.q) * (QU.speed ?? 0.5) + 0.2, o: k, br: lerp(0.36, 0.22, x), blur: lerp(4, 12, x), s: 1.02 + 0.01 * (t - T.q) }; }
  return null;
}
function drawFoot(t) {
  const f = footAt(t);
  if (!f || !f.clip) { footEl.style.display = "none"; return null; }
  footEl.style.display = "block";
  if (isPH(f.clip)) { footImg.style.display = "none"; footEl.style.background = "radial-gradient(ellipse at 50% 40%, #26302d, #070a0a 70%)"; }
  else { footImg.style.display = "block"; footEl.style.background = "none"; const m = MAT[f.clip]; setSrc(footImg, m.frames ? frameURL(f.clip, Math.round(clamp(f.ft, 0, clipLen(f.clip)) * (m.fps || 30))) : mediaURL(C, m.path)); }
  footEl.style.opacity = f.o; footImg.style.transform = `scale(${f.s})`; footImg.style.transformOrigin = "50% 50%";
  footEl.style.filter = `${f.blur > 0.05 ? `blur(${f.blur.toFixed(1)}px) ` : ""}brightness(${f.br.toFixed(3)})`;
  return f;
}

// ---------- 证据卡（真实网页截图，原样；荧光笔 = 卡内色块 + 正片叠底的同图拷贝；其余文字用白纱压淡） ----------
// materials[id] = { kind:"real_screenshot", path, size:[W,H], marks:[[{x,y,w,h},…行],…句], badge, third_party, placeholder }
function makeCard(key, w, viewH, parent = ev) {
  need(key, "证据卡");
  const m = MAT[key], [W, H] = m.size, s = w / W, h = viewH ?? H * s;
  const root = el("div", "card", parent); css(root, { width: w + "px", height: h + "px" });
  const inner = el("div", "abs", root); css(inner, { left: 0, top: 0, width: w + "px", height: H * s + "px" });
  const marks = [];
  if (isPH(key)) {
    const p = el("div", "ph", inner, `<div style="font-size:${Math.min(64, h * 0.22)}px;letter-spacing:6px">示意</div><div style="font-size:${Math.min(34, h * 0.14)}px;font-weight:600">${escH(String(m.badge).replace(/^示意\s*·\s*/, ""))}</div>`);
    css(p, { width: w + "px", height: h + "px" });
  } else {
    const src = mediaURL(C, m.path);
    const img = el("img", "base", inner); img.src = src; css(img, { width: W * s + "px", height: H * s + "px" });
    const veil = el("div", "veil", inner); root._veil = veil;
    for (const rects of m.marks || []) {
      marks.push((rects || []).map((r) => {
        const pad = 3 * s * 2; const x = r.x * s - pad, y = r.y * s - pad * 0.6, ww = r.w * s + 2 * pad, hh = r.h * s + 1.2 * pad;
        const mk = el("div", "mk", inner); css(mk, { left: x + "px", top: y + "px", width: ww + "px", height: hh + "px" });
        el("div", "bar", mk); const cp = el("img", "", mk); cp.src = src; css(cp, { left: -x + "px", top: -y + "px", width: W * s + "px", height: H * s + "px" });
        return { mk, bar: mk.firstChild, x0: r.x * s, y0: r.y * s, x1: (r.x + r.w) * s, y1: (r.y + r.h) * s };
      }));
    }
  }
  root._inner = inner; root._marks = marks; root._s = s; root._h = h; root._H = H * s; root._key = key;
  return root;
}
// 卡内滚动："top" | "bottom" | "mark"（某句第一行停在卡顶下 70 px）
function cardScroll(card, how, mi) {
  if (how === "bottom") return Math.max(0, card._H - card._h);
  if (how === "mark" && card._marks[mi] && card._marks[mi][0]) return clamp(card._marks[mi][0].y0 - 70, 0, Math.max(0, card._H - card._h));
  return 0;
}
// 推近：states = [[t, 高亮编号(或编号数组)|null], ...]，每次切换 14 帧 inOutCubic；高亮框宽度推到约 75% 画宽（上限 zmax）
function focusOf(card, mi, scroll, zmax) {
  if (mi == null || !card._marks.length) return { ax: 0.5, ay: 0.5, z: 1 };
  const ls = [].concat(mi).flatMap((i) => card._marks[i] || []); if (!ls.length) return { ax: 0.5, ay: 0.5, z: 1 };
  const x0 = Math.min(...ls.map((l) => l.x0)), x1 = Math.max(...ls.map((l) => l.x1)), y0 = Math.min(...ls.map((l) => l.y0)), y1 = Math.max(...ls.map((l) => l.y1));
  const cw = parseFloat(card.style.width);
  return { ax: (x0 + x1) / 2 / cw, ay: ((y0 + y1) / 2 - scroll) / card._h, z: Math.min(zmax, MOTION.FOCUS_W / (x1 - x0)) };
}
function focusAt(card, t, states, scroll = 0, zmax = 2.8) {
  let prev = { ax: 0.5, ay: 0.5, z: 1 }, cur = prev, t0 = -1;
  for (const [ts, mi] of states) { if (t < ts) break; prev = cur; cur = focusOf(card, mi, scroll, zmax); t0 = ts; }
  if (t0 < 0) return { ...cur, k: 0 };
  const k = E.inOutCubic(prog(t, t0, MOTION.FOCUS * F));
  return { ax: lerp(prev.ax, cur.ax, k), ay: lerp(prev.ay, cur.ay, k), z: lerp(prev.z, cur.z, k), k };
}
// 荧光笔：每行 10 帧 ease-out，多行时下一行晚 8 帧起
function cardHL(card, t, list, veilT) {
  card._marks.forEach((lines, mi) => {
    const t0 = list[mi];
    lines.forEach((ln, li) => { const k = t0 == null ? 0 : E.outQuart(prog(t, t0 + li * MOTION.HL_ROW_GAP * F, MOTION.HL_ROW * F)); ln.bar.style.transform = `scaleX(${k})`; ln.mk.style.display = k > 0 ? "block" : "none"; });
  });
  if (card._veil) card._veil.style.opacity = veilT == null ? 0 : MOTION.VEIL * E.outCubic(prog(t, veilT, 9 * F));
}
const hlList = (n, pairs) => { const l = Array(n).fill(null); for (const [mi, ts] of pairs) if (mi != null && mi < n) l[mi] = ts; return l; };
function cardIn(t, tin, tout, nout = MOTION.CARD_OUT) {    // 9–14 帧入场：透明度 5 帧、去模糊 7 帧、位移 ease-out；退场 7 帧 ease-in 糊 + 淡 + 微漂
  const o = E.outCubic(prog(t, tin, MOTION.CARD_FADE * F)), b = 1 - E.outCubic(prog(t, tin, MOTION.CARD_DEBLUR * F)), d = 1 - E.outQuart(prog(t, tin, MOTION.CARD_MOVE * F));
  const x = tout == null ? 0 : E.inCubic(prog(t, tout, nout * F));
  return { o: o * (1 - x), blur: 16 * b + 10 * x, dy: 40 * d - 24 * x, s: lerp(0.965, 1, 1 - d) + 0.007 * Math.max(0, t - tin) };
}
const wiki = makeCard(EV.material, EV.width ?? 1680, EV.view_h ?? 760);
const wikiTr = el("div", "tr abs", ev);
const glibcH = FL.a.header ? makeCard(FL.a.header.material, FL.a.header.width ?? 1240) : null;
const glibcN = makeCard(FL.a.card.material, FL.a.card.width ?? 1560, FL.a.card.view_h);
const reg = makeCard(FL.b.card.material, FL.b.card.width ?? 1560, FL.b.card.view_h);
const tagG = el("div", "gbox abs", ev); css(tagG, { fontSize: "46px" });
const tagR = el("div", "gbox abs", ev); css(tagR, { fontSize: "46px" });
const gTr = el("div", "tr abs", ev), rTr = el("div", "tr abs", ev);
const man = makeCard(MN.material, MN.width ?? 1560, MN.view_h ?? 660);
const wiki2 = makeCard(S1.card.material, S1.card.width ?? 1680, S1.card.view_h ?? 760, fore);
const man2 = makeCard(S2.card.material, S2.card.width ?? 1300, S2.card.view_h ?? 210, fore);
const man2Tr = el("div", "tr abs", fore);
const endBig = el("div", "num abs", fore); css(endBig, { fontSize: "118px", fontWeight: 700, lineHeight: "1", whiteSpace: "nowrap", textShadow: "0 4px 30px rgba(0,0,0,.8)" });
const endCap = el("div", "abs", fore, escH(END.caption)); css(endCap, { fontSize: "52px", fontWeight: 800, whiteSpace: "nowrap", textShadow: "0 2px 16px rgba(0,0,0,.8)" });

// ---------- 终端录屏窗（录屏原样；窗框和高亮框是叠加的标注） ----------
need(TM.material, "terminal");
const [RW, RH] = TM.src_size || MAT[TM.material].size, TSC = TM.scale ?? 1.3, RG = TM.rows;
const TW = RW * TSC, TH = RH * TSC;
const term = el("div", "abs", ev); css(term, { width: TW + "px", height: TH + 56 + "px", background: PALETTE.BG, borderRadius: "10px", overflow: "hidden", boxShadow: "0 0 0 1.5px rgba(78,245,166,.55), 0 0 40px rgba(78,245,166,.18), 0 20px 60px rgba(0,0,0,.7)" });
const dotsHTML = [10, 10, 24].map((m) => `<span style="display:inline-block;width:14px;height:14px;border-radius:7px;background:#3A4441;margin-right:${m}px"></span>`).join("");
const termBar = el("div", "abs", term, dotsHTML + escH(TM.title ?? "终端窗口录屏 · 本片自录"));
css(termBar, { left: 0, top: 0, right: 0, height: "56px", lineHeight: "56px", paddingLeft: "22px", fontSize: "26px", color: "#8E9996", background: "#0D1413", fontWeight: 600 });
const termImg = el("img", "abs", term); css(termImg, { left: 0, top: "56px", width: TW + "px", height: TH + "px" });
const rowBox = (col) => { const b = el("div", "abs", term); css(b, { left: RG.x0 * TSC + "px", width: (RG.x1 - RG.x0) * TSC + "px", height: RG.h * TSC + "px", border: `3px solid ${col}`, borderRadius: "6px", boxShadow: `0 0 18px ${col}` }); return b; };
const boxMax = rowBox(HL), boxNeg = rowBox(RED);
const tagMax = el("div", "gbox abs", ev, TM.tag_max_html ?? ""); css(tagMax, { fontSize: "48px" });
const termCap = el("div", "abs", ev, escH(TM.caption ?? "")); css(termCap, { fontSize: "30px", color: GREY, fontWeight: 600, whiteSpace: "nowrap" });
const tagNeg = el("div", "abs", ev, escH(TM.tag_neg ?? "")); css(tagNeg, { background: RED, color: "#fff", fontWeight: 800, fontSize: "48px", padding: "18px 22px", borderRadius: "4px", whiteSpace: "nowrap", lineHeight: "1" });
const recEnd = MAT[TM.material].count / (MAT[TM.material].fps || 30) - 0.05;
function recTime(t) {
  if (t <= RECMAP[0][0]) return RECMAP[0][1];
  for (let i = 0; i < RECMAP.length - 1; i++) { const [a, ra] = RECMAP[i], [b, rb] = RECMAP[i + 1]; if (t <= b) return lerp(ra, rb, (t - a) / (b - a)); }
  return Math.min(recEnd, RECMAP.at(-1)[1] + (t - RECMAP.at(-1)[0]));
}

// ---------- 透视地面（canvas，针孔投影） ----------
function proj(c, X, Z) { const d = Z - c.z; return [960 + (X - c.x) * c.f / d, c.hy + c.h * c.f / d, c.f / d]; }
function camAt(t) {
  if (t < T.cu) return { x: 0, h: CAM.open.h, z: CAM.open.z0 + CAM.open.zPerS * t, f: CAM.open.f, hy: CAM.open.hy };
  if (t < T.R + 0.34) return { x: 0, h: CAM.axis.h, z: CAM.axis.z0 + CAM.axis.zPerS * Math.max(0, t - T.cuOut), f: CAM.axis.f, hy: CAM.axis.hy };
  return { x: 0, h: CAM.chapter.h, z: CAM.chapter.z0 + CAM.chapter.zPerS * Math.max(0, t - T.eIn), f: CAM.chapter.f, hy: CAM.chapter.hy };
}
function drawFloor(c, a) {
  if (a <= 0.003) return;
  const near = 260, far = 9000, step = 150, LR = PALETTE.LINE_RGB;
  fc.lineWidth = 1.5;
  for (let Z = Math.ceil((c.z + near) / step) * step; Z < c.z + far; Z += step) {
    const d = Z - c.z, y = c.hy + c.h * c.f / d, fade = Math.pow(clamp(1 - (d - near) / (far - near)), 1.6);
    fc.strokeStyle = `rgba(${LR},${0.55 * a * fade})`; fc.beginPath(); fc.moveTo(0, y); fc.lineTo(1920, y); fc.stroke();
  }
  for (let X = -9000; X <= 9000; X += step) {
    const [x0, y0] = proj(c, X, c.z + near), [x1, y1] = proj(c, X, c.z + far);
    if (Math.max(x0, x1) < -200 || Math.min(x0, x1) > 2120) continue;
    const g = fc.createLinearGradient(x0, y0, x1, y1); g.addColorStop(0, `rgba(${LR},${0.6 * a})`); g.addColorStop(0.6, `rgba(${LR},${0.2 * a})`); g.addColorStop(1, `rgba(${LR},0)`);
    fc.strokeStyle = g; fc.beginPath(); fc.moveTo(x0, y0); fc.lineTo(x1, y1); fc.stroke();
  }
  const hz = fc.createLinearGradient(0, c.hy - 50, 0, c.hy + 70); hz.addColorStop(0, "rgba(78,245,166,0)"); hz.addColorStop(0.5, `rgba(78,245,166,${0.06 * a})`); hz.addColorStop(1, "rgba(78,245,166,0)");
  fc.fillStyle = hz; fc.fillRect(0, c.hy - 50, 1920, 120);
}
function glowLine(ctx, pts, { w = 4, a = 1, col = HL, blur = 18 } = {}) {
  ctx.save(); ctx.globalAlpha = a; ctx.strokeStyle = col; ctx.shadowColor = col; ctx.shadowBlur = blur; ctx.lineCap = "round";
  for (let i = 0; i < pts.length - 1; i++) { ctx.lineWidth = Math.max(1, w * (pts[i][2] ?? 1)); ctx.beginPath(); ctx.moveTo(pts[i][0], pts[i][1]); ctx.lineTo(pts[i + 1][0], pts[i + 1][1]); ctx.stroke(); }
  ctx.restore();
}
function glowDot(ctx, x, y, r, a = 1, col = HL) {
  ctx.save(); ctx.globalAlpha = a; const g = ctx.createRadialGradient(x, y, 0, x, y, r * 4); g.addColorStop(0, "#EFFFF7"); g.addColorStop(0.18, col); g.addColorStop(0.45, "rgba(78,245,166,.35)"); g.addColorStop(1, "rgba(78,245,166,0)");
  ctx.fillStyle = g; ctx.beginPath(); ctx.arc(x, y, r * 4, 0, Math.PI * 2); ctx.fill(); ctx.restore();
}
function ring(ctx, x, y, t, t0, nF, { r0 = 10, r1 = 120, sy = 1, col = HL, w = 3 } = {}) {
  const p = (t - t0) / (nF * F); if (p < 0 || p > 1) return;
  const k = E.outCubic(p); ctx.save(); ctx.globalAlpha = 1 - p; ctx.strokeStyle = col; ctx.lineWidth = w * (1 - p * 0.6); ctx.shadowColor = col; ctx.shadowBlur = 12;
  ctx.beginPath(); ctx.ellipse(x, y, lerp(r0, r1, k), lerp(r0, r1, k) * sy, 0, 0, Math.PI * 2); ctx.stroke(); ctx.restore();
}
function rays(ctx, x, y, t, t0, nF, { n = 12, r0 = 30, r1 = 150, sy = 1, col = HL } = {}) {
  const p = (t - t0) / (nF * F); if (p < 0 || p > 1) return;
  ctx.save(); ctx.globalAlpha = 1 - p; ctx.strokeStyle = col; ctx.lineWidth = 2; ctx.shadowColor = col; ctx.shadowBlur = 8;
  for (let i = 0; i < n; i++) { const a = (i / n) * Math.PI * 2, ra = lerp(r0, r1 * 0.7, E.outCubic(p)), rb = lerp(r0 * 1.5, r1, E.outCubic(p)); ctx.beginPath(); ctx.moveTo(x + Math.cos(a) * ra, y + Math.sin(a) * ra * sy); ctx.lineTo(x + Math.cos(a) * rb, y + Math.sin(a) * rb * sy); ctx.stroke(); }
  ctx.restore();
}

// ---------- 段 A：0 秒解码标题 ----------
const titleA = el("div", "abs", layerA); css(titleA, { fontWeight: 900, fontSize: LAYOUT.TITLE_SIZE + "px", lineHeight: "1", whiteSpace: "nowrap", letterSpacing: "4px" });
const subA = el("div", "abs", layerA); css(subA, { fontWeight: 900, fontSize: LAYOUT.SUB_SIZE + "px", lineHeight: "1", whiteSpace: "nowrap" });
const labA = el("div", "gbox num abs", layerA, escH(TI.label ?? "")); css(labA, { fontSize: "52px", fontWeight: 700 });

// ---------- 红色负数特写（压在实拍上） ----------
const cuNum = el("div", "num abs", fore, escH(CR.number)); css(cuNum, { fontSize: "220px", fontWeight: 700, color: RED, lineHeight: "1", whiteSpace: "nowrap", textShadow: "0 0 40px rgba(236,60,84,.45), 0 4px 24px rgba(0,0,0,.6)" });
const cuLab = el("div", "lab num abs", fore, `${escH(CR.label ?? "")}<span style="color:${RED2}">${escH(CR.label_red ?? "")}</span>`); css(cuLab, { fontSize: "64px", fontWeight: 600 });
const cuTag = el("div", "abs", fore, escH(CR.tag ?? ""));
const cuNote = el("div", "abs", fore, escH(CR.note ?? "")); css(cuNote, { fontSize: "30px", color: "#D2D4D3", fontWeight: 600, whiteSpace: "nowrap", textShadow: "0 2px 8px rgba(0,0,0,.9)" }); css(cuTag, { background: RED, color: "#fff", fontWeight: 800, fontSize: "58px", padding: "18px 22px", borderRadius: "4px", whiteSpace: "nowrap", lineHeight: "1" });

// ---------- 段 C：斜躺在透视地面上的节点时间轴 ----------
const NN = TLN.nodes.length;
const NZ = TLN.nodes.map((_, i) => 1500 + (NN > 1 ? (i * 1350) / (NN - 1) : 0)), NX = NZ.map((z) => -700 + (z - 1500) * 1.45);
const AX0 = [-1164, 1180], AX1 = [1736, 3180];
const nodeEls = TLN.nodes.map((n) => {
  const yr = el("div", "num abs", layerC, escH(n.year)); css(yr, { fontSize: "104px", fontWeight: 700, lineHeight: "1", color: n.focus ? G : WHITE, textShadow: n.focus ? "0 0 26px rgba(78,245,166,.5)" : "none" });
  const tg = el("div", (n.focus ? "gbox" : "lab") + " abs", layerC, escH(n.tag)); css(tg, { fontSize: "46px", padding: "14px 18px" });
  return { yr, tg };
});

// ---------- 仪式层 ----------
const qSmall = el("div", "num abs", rit, escH(RT.q_small)); css(qSmall, { fontSize: "54px", fontWeight: 600, letterSpacing: "0.42em", color: HL, whiteSpace: "nowrap" });
const qBig = el("div", "num abs", rit, escH(RT.q_big)); css(qBig, { fontSize: "300px", fontWeight: 700, lineHeight: "1", color: WHITE, whiteSpace: "nowrap", textShadow: "0 0 34px rgba(255,255,255,.4)" });
const letsGo = el("div", "num abs", rit, escH(RT.lets_go ?? "LET'S GO")); css(letsGo, { fontSize: "430px", fontWeight: 700, lineHeight: "1", color: G, whiteSpace: "nowrap", letterSpacing: "-4px", textShadow: "0 0 36px rgba(78,245,166,.85), 0 0 110px rgba(78,245,166,.45)" });
const chBg = el("div", "abs", rit); css(chBg, { inset: 0, background: CH_BG });
const chNo = el("div", "num abs", rit); css(chNo, { fontSize: LAYOUT.CH_NO + "px", fontWeight: 600, lineHeight: "1", color: WHITE, whiteSpace: "nowrap" });
const chTitle = el("div", "abs", rit); css(chTitle, { fontSize: LAYOUT.CH_TITLE + "px", fontWeight: 900, lineHeight: "1.1", whiteSpace: "nowrap", letterSpacing: "6px" });
const chEn = el("div", "num abs", rit); css(chEn, { fontSize: LAYOUT.CH_EN + "px", fontWeight: 600, letterSpacing: "0.5em", color: "#C9D2CF", whiteSpace: "nowrap" });
const chLine = el("div", "abs", rit); css(chLine, { left: 0, top: "547px", height: "2px", background: HL, boxShadow: `0 0 10px ${G}` });
const CH_NO = RT.no ?? "01", CH_TITLE = RT.title, CH_EN = RT.en ?? "";
const chTitleSet = `<span style="background:linear-gradient(180deg,#FFFFFF 15%,#B2F8D7 60%,${G} 100%);-webkit-background-clip:text;background-clip:text;color:transparent">${escH(CH_TITLE)}</span>`;

// ---------- 段 F：章内实拍标签 + 手册卡 + 地面计数 ----------
const lab1970 = el("div", "gbox num abs", fore); css(lab1970, { fontSize: "60px", fontWeight: 700 });
const cap1970 = el("div", "abs", fore, escH(EP.caption ?? "")); css(cap1970, { fontSize: "40px", fontWeight: 700, color: WHITE, whiteSpace: "nowrap", textShadow: "0 2px 10px rgba(0,0,0,.8)" });
const manTr = el("div", "tr abs", ev);
const EY = 90;
const ringSvg = el("div", "abs", grpE);
ringSvg.innerHTML = `<svg width="500" height="500" viewBox="-250 -250 500 500">
  <circle r="196" fill="none" stroke="rgba(162,166,167,.22)" stroke-width="15"/>
  ${[...Array(60)].map((_, i) => { const a = (i / 60) * Math.PI * 2; const r0 = i % 5 ? 222 : 215; return `<line x1="${Math.sin(a) * r0}" y1="${-Math.cos(a) * r0}" x2="${Math.sin(a) * 230}" y2="${-Math.cos(a) * 230}" stroke="rgba(162,166,167,.45)" stroke-width="2"/>`; }).join("")}
  <circle class="arc" r="196" fill="none" stroke="#4CD494" stroke-width="15" stroke-linecap="round" transform="rotate(-90)" stroke-dasharray="0 2000" style="filter:drop-shadow(0 0 8px rgba(78,245,166,.7))"/>
  <circle class="head" r="12" fill="#EFFFF7" style="filter:drop-shadow(0 0 10px ${G})"/>
</svg><div class="pct num" style="position:absolute;left:0;right:0;top:196px;text-align:center;font-size:104px;font-weight:700;line-height:1"></div>
<div style="position:absolute;left:0;right:0;top:316px;text-align:center;font-size:36px;color:${GREY};font-weight:600">${escH(CT.ring_label ?? "")}</div>`;
css(ringSvg, { width: "500px", height: "500px" });
const arc = ringSvg.querySelector(".arc"), head = ringSvg.querySelector(".head"), pct = ringSvg.querySelector(".pct");
const yrE = el("div", "abs", grpE); css(yrE, { whiteSpace: "nowrap", lineHeight: "1" });
const cntE = el("div", "num abs", grpE); css(cntE, { fontSize: "156px", fontWeight: 700, lineHeight: "1", whiteSpace: "nowrap" });
const labE = el("div", "lab abs", grpE); css(labE, { fontSize: "44px", padding: "18px 22px" });
const capE = el("div", "gbox abs", grpE, CT.cap_html ?? ""); css(capE, { fontSize: "52px" });

// ---------- 段 G：全屏问句 + 右上角标（第一 / 第二）+ 换算 + 收尾 ----------
const q1 = el("div", "abs", fore); css(q1, { fontSize: LAYOUT.Q1[2] + "px", fontWeight: 900, lineHeight: "1", whiteSpace: "nowrap", textShadow: "0 4px 30px rgba(0,0,0,.75)" });
const q2 = el("div", "abs", fore); css(q2, { fontSize: LAYOUT.Q2[2] + "px", fontWeight: 900, lineHeight: "1", whiteSpace: "nowrap", textShadow: "0 4px 30px rgba(0,0,0,.75)" });
const qArrow = el("div", "abs", fore, `<svg width="130" height="130" viewBox="0 0 120 120"><path d="M30 14 L82 60 L30 106" fill="none" stroke="${HL}" stroke-width="16" stroke-linecap="square" style="filter:drop-shadow(0 0 10px ${G})"/></svg>`);
const badgeEl = el("div", "gbox abs", fore); css(badgeEl, { fontSize: LAYOUT.BADGE_SIZE + "px", padding: "15px 30px", fontWeight: 900 });
const f1f = el("div", "num abs", fore, S1.formula_html ?? ""); css(f1f, { fontSize: "58px", fontWeight: 600, color: GREY, whiteSpace: "nowrap" });
const f1c = el("div", "abs", fore); css(f1c, { whiteSpace: "nowrap", lineHeight: "1" });
const ax2 = el("div", "abs", fore); css(ax2, { height: "6px", borderRadius: "3px", background: HL, boxShadow: `0 0 16px ${G}` });
const add68 = el("div", "abs", fore); css(add68, { whiteSpace: "nowrap", lineHeight: "1" });
const eq2 = el("div", "num abs", fore); css(eq2, { fontSize: "130px", fontWeight: 700, lineHeight: "1", whiteSpace: "nowrap" });
const sign = el("div", "abs", fore); css(sign, { fontSize: "40px", fontWeight: 700, color: GREY, whiteSpace: "nowrap", letterSpacing: "2px" });

// ---------- 字幕（白字、无底框；仪式期间不出） ----------
const CL = CUE.phrases.map((p, i) => ({ s: p.t0, e: p.t1, txt: String(p.sub).replace(/[，。；：、,.;:]+$/, "") }));
CL.forEach((c, i) => { const nx = CL[i + 1]; c.end = nx && nx.s - c.e < 0.5 ? nx.s - 0.02 : c.e + 0.35; });

// ---------- 世界层（地面）：证据段让位、实拍段隐藏 ----------
function worldFX(t) {
  if (t < T.clock) return { blur: 0, br: 1, o: 1 };
  if (t < T.cu) return { blur: 14 * E.outCubic(prog(t, T.clock, 5 * F)), br: 1 - 0.68 * E.outCubic(prog(t, T.clock + F, 9 * F)), o: 1 };
  if (t < T.cuOut) return { blur: 0, br: 1, o: 0 };
  if (t < T.R + 1) { const k = E.outCubic(prog(t, T.cuOut, 6 * F)); return { blur: 14 * (1 - k), br: 0.35 + 0.65 * k, o: 1 }; }
  if (t < T.eIn) return { blur: 0, br: 1, o: 0 };
  if (t < T.qBg) return { blur: 0, br: 1, o: E.outCubic(prog(t, T.eIn, 6 * F)) };
  if (t < T.b1) return { blur: 0, br: 1, o: 0 };
  const k = E.outCubic(prog(t, T.b1, 6 * F)), x = E.inCubic(prog(t, T.endFoot, 10 * F)); return { blur: 6, br: 0.55, o: 0.6 * k * (1 - x) };
}
function floorAlpha(t) {
  if (t < T.cu) return 0.35 + 0.65 * E.outCubic(prog(t, 0, 3 * F));
  if (t < T.cuOut) return 0;
  if (t < T.R + 0.34) return 1 - E.inCubic(prog(t, T.R, 0.3));
  return 1;
}
const P_A = (c, s) => proj(c, lerp(700, -350, s), lerp(700, 6200, s));
const axisPt = (c, s) => proj(c, lerp(AX0[0], AX1[0], s), lerp(AX0[1], AX1[1], s));
const accentIdx = (s, a) => { if (Array.isArray(a)) return a; if (!a) return []; const i = [...s].join("").indexOf(a); const pre = [...s.slice(0, i)].length; return i < 0 ? [] : [...a].map((_, j) => pre + j); };

// ---------- 主绘制：一切都是 t 的函数 ----------
let FLASH = 0;
function draw(t) {
  FLASH = 0;
  const w = worldFX(t);
  world.style.opacity = w.o; world.style.display = w.o <= 0.001 ? "none" : "block";
  world.style.filter = w.blur > 0.05 || w.br < 0.999 ? `blur(${w.blur.toFixed(2)}px) brightness(${w.br.toFixed(3)})` : "none";
  fc.clearRect(0, 0, 1920, 1080); fx.clearRect(0, 0, 1920, 1080);
  const c = camAt(t);
  drawFloor(c, floorAlpha(t));
  drawFoot(t);

  // ===== A：0 秒解码标题（证据进来时一起退成背景） =====
  const showA = t < T.cu; layerA.style.display = showA ? "block" : "none";
  if (showA) {
    const grow = E.outCubic(prog(t, 1 * F, MOTION.FLOOR_GROW * F));
    const pts = []; for (let i = 0; i <= 24; i++) { const p = P_A(c, (i / 24) * grow); pts.push([p[0], p[1], p[2] * 1.4]); }
    if (grow > 0) glowLine(fc, pts, { w: 5, a: 0.95 });
    const [dx, dy, dsc] = P_A(c, 0.18 + 0.03 * t);
    if (grow > 0.5) {
      glowDot(fc, dx, dy, 9 * dsc * 1.4, grow);
      fc.save(); [[-12, 170], [0, 240], [12, 140]].forEach(([ox, hh]) => { const g = fc.createLinearGradient(0, dy, 0, dy - hh); g.addColorStop(0, "rgba(76,252,172,.85)"); g.addColorStop(1, "rgba(76,252,172,0)"); fc.strokeStyle = g; fc.lineWidth = 2; fc.beginPath(); fc.moveTo(dx + ox, dy); fc.lineTo(dx + ox, dy - hh); fc.stroke(); }); fc.restore();
    }
    titleA.innerHTML = decodeHTML(TI.text, t, MOTION.TITLE_START * F);
    hp(titleA, { x: 960, y: LAYOUT.TITLE_Y, ax: 0.5, ay: 0 });
    subA.innerHTML = riseHTML(TI.sub ?? "", t, MOTION.SUB_START * F, { stagger: 2, n: 3, accent: accentIdx(TI.sub ?? "", TI.sub_accent) });
    hp(subA, { x: 960, y: LAYOUT.SUB_Y, ax: 0.5, ay: 0 });
    const [lx, ly] = P_A(c, 0.33); const wipe = E.outCubic(prog(t, 19 * F, MOTION.LABEL_WIPE * F));
    labA.style.clipPath = `inset(0 ${(1 - wipe) * 100}% 0 0)`; hp(labA, { x: lx + 28, y: ly - 6, ax: 0, ay: 0, o: TI.label && wipe > 0 ? 1 : 0 });
  }

  // ===== A'：第一张证据卡（顶部 → 推到第二处高亮） =====
  {
    const a = cardIn(t, T.clock + 6 * F, T.b);
    const sc = T.wScroll != null ? E.inOutCubic(prog(t, T.wScroll, 16 * F)) * cardScroll(wiki, EV.scroll ?? "bottom", EV.hl.at(-1).mark) : 0;
    wiki._inner.style.transform = `translateY(${-sc}px)`;
    cardHL(wiki, t, hlList(wiki._marks.length, EV.hl.map((h, i) => [h.mark, T.wHL[i]])), T.wHL[0]);
    const fo = focusAt(wiki, t, EV.hl.map((h, i) => [i === 0 ? T.wHL[0] - 6 * F : i === EV.hl.length - 1 && T.wScroll != null ? T.wScroll : T.wHL[i] - 6 * F, h.mark]), sc, EV.zmax ?? 2.6);
    hp(wiki, { x: 960, y: LAYOUT.CARD_Y + a.dy, ax: fo.ax, ay: fo.ay, s: a.s * fo.z, o: t < T.b + 8 * F ? a.o : 0, blur: a.blur });
    wikiTr.textContent = typed(EV.tr.text, t, T.wTr, 1);
    const tr = ee(t, T.wTr, 1, T.b, 5, { dy: 0 }); hp(wikiTr, { x: 960, y: LAYOUT.TR_Y, ax: 0.5, ay: 0.5, o: t >= T.wTr && t < T.b + 6 * F ? tr.o : 0, blur: tr.blur });
  }
  // ===== B：卡 A（可带页头）→ Y 轴翻转换卡 → 卡 B；高亮时推近到高亮行，下沿中文译条 =====
  {
    const ff = (t - T.flip) / F; let ry = 0, sp = 1;
    if (ff >= 0 && ff < 1) sp = 1.01; else if (ff >= 1 && ff < 1 + MOTION.FLIP_OUT) ry = lerp(0, 90, E.inCubic((ff - 1) / MOTION.FLIP_OUT)); else if (ff >= 4 && ff < 4 + MOTION.FLIP_IN) ry = lerp(-90, 0, E.outCubic((ff - 4) / MOTION.FLIP_IN));
    const first = ff < 4;
    const a = cardIn(t, T.b + 2 * F, first ? null : T.c0 - 3 * F, 5);
    const vis = t >= T.b && t < T.c0 + 4 * F;
    const aMarks = FL.a.marks ?? [0];
    const fg = focusAt(glibcN, t, [[T.gHL - 4 * F, aMarks]], 0, FL.a.zmax ?? 2.6);
    const gk = glibcH ? fg.k : 0;
    if (glibcH) { hp(glibcH, { x: 960, y: 250 + a.dy, s: a.s * sp, ry: first ? ry : 0, o: vis && first ? a.o * (1 - gk) : 0, blur: a.blur + 8 * gk }); cardHL(glibcH, t, [], null); }
    hp(glibcN, { x: 960, y: lerp(glibcH ? 520 : 450, 450, gk) + a.dy, ax: fg.ax, ay: fg.ay, s: a.s * sp * fg.z, ry: first ? ry : 0, o: vis && first ? a.o : 0, blur: a.blur });
    cardHL(glibcN, t, hlList(glibcN._marks.length, aMarks.map((m, j) => [m, T.gHL + 6 * j * F])), T.gHL);
    tagG.textContent = typed(FL.a.tag, t, T.gTag, 1);
    hp(tagG, { x: LAYOUT.TAG_XY[0], y: LAYOUT.TAG_XY[1], ax: 0, ay: 0, o: vis && first && t >= T.gTag && FL.a.tag ? a.o : 0 });
    gTr.textContent = typed(FL.a.tr, t, T.gTr, 2);
    hp(gTr, { x: 960, y: LAYOUT.TR_Y, ax: 0.5, ay: 0.5, o: vis && first && t >= T.gTr && FL.a.tr ? 1 : 0 });
    const bMarks = FL.b.marks ?? [0];
    const fr = focusAt(reg, t, [[T.rHL - 6 * F, bMarks]], 0, FL.b.zmax ?? 3.0);
    hp(reg, { x: 960, y: 460 + a.dy, ax: fr.ax, ay: fr.ay, s: a.s * fr.z, ry: first ? 0 : ry, o: vis && !first ? a.o : 0, blur: a.blur });
    cardHL(reg, t, hlList(reg._marks.length, bMarks.map((m, j) => [m, T.rHL + 6 * j * F])), T.rHL);
    tagR.textContent = typed(FL.b.tag, t, T.rTag, 1);
    hp(tagR, { x: LAYOUT.TAG_XY[0], y: LAYOUT.TAG_XY[1], ax: 0, ay: 0, o: vis && !first && t >= T.rTag && FL.b.tag ? a.o : 0 });
    rTr.textContent = typed(FL.b.tr, t, T.rTr, 2);
    hp(rTr, { x: 960, y: LAYOUT.TR_Y, ax: 0.5, ay: 0.5, o: vis && !first && t >= T.rTr && FL.b.tr ? a.o : 0, blur: a.blur });
  }
  // ===== C：终端录屏实测（高亮框框出两行：撞上限 / 变负数） =====
  {
    const a = cardIn(t, T.c0, null);
    const vis = t >= T.c0 && t < T.cu;
    const m = MAT[TM.material];
    if (vis && !isPH(TM.material)) setSrc(termImg, frameURL(TM.material, Math.floor(recTime(t) * (m.fps || 30) + 1e-6)));
    termImg.style.display = isPH(TM.material) ? "none" : "block";
    hp(term, { x: 960, y: 455 + a.dy, s: a.s, o: vis ? a.o : 0, blur: a.blur });
    const lineY = (k) => 56 + (RG.top + RG.pitch * k - 25) * TSC;   // 录屏第 k 行（0 起）
    const dimG = t >= T.neg ? 0.35 : 1;
    const bm = E.outCubic(prog(t, T.hit, 5 * F)); css(boxMax, { top: lineY(RG.max) + "px", opacity: t >= T.hit ? bm * dimG : 0, transform: `scale(${lerp(1.04, 1, bm)})` });
    const bn = E.outCubic(prog(t, T.neg, 5 * F)); css(boxNeg, { top: lineY(RG.neg) + "px", opacity: t >= T.neg ? bn : 0, transform: `scale(${lerp(1.04, 1, bn)})` });
    const TX = 960 - TW / 2 * a.s, TY = 455 + a.dy - (TH + 56) / 2 * a.s;
    const m1 = ee(t, T.hit + 5 * F, 6, null, 0, { dy: 16 }); hp(tagMax, { x: TX + TW * a.s - 16, y: TY - 26 + m1.dy, ax: 1, ay: 1, o: vis && t >= T.hit + 5 * F && TM.tag_max_html ? m1.o * dimG : 0, blur: m1.blur });
    hp(termCap, { x: TX + 8, y: TY + (TH + 56) * a.s + 30, ax: 0, ay: 0, o: vis && TM.caption ? a.o * 0.95 : 0 });
    const m2 = ee(t, T.neg + 3 * F, 5, null, 0, { dy: 16 }); hp(tagNeg, { x: TX + TW * a.s - 16, y: TY + (TH + 56) * a.s + 26 + m2.dy, ax: 1, ay: 0, o: vis && t >= T.neg + 3 * F && TM.tag_neg ? m2.o : 0, blur: m2.blur });
    if (vis && t >= T.hit) { const ex = TX + RG.x1 * TSC * a.s, ey = TY + (lineY(RG.max) + 31) * a.s; const hf = (t - T.hit) / F; const h = hf < 2 ? 1.18 * (hf / 2) : hf < 12 ? lerp(1.18, 1.0, (hf - 2) / 10) : 1; glowDot(fx, ex, ey, 12 * h, clamp(1 - (hf - 12) / 20)); ring(fx, ex, ey, t, T.hit, MOTION.BEAT_RING, { r0: 18, r1: 150 }); rays(fx, ex, ey, t, T.hit, 8, { r0: 26, r1: 120 }); }
    if (vis && t >= T.neg) { const ex = TX + RG.x1 * TSC * a.s, ey = TY + (lineY(RG.neg) + 31) * a.s; ring(fx, ex, ey, t, T.neg, 14, { r0: 16, r1: 130, col: RED }); }
  }
  // ===== 变焦甩切（只给"暴跌 / 溢出 / 慌乱"）：放大糊 → 更糊 → 白闪 + 放射拉丝 → RGB 分离 → 清晰 =====
  const wf = (t - T.whip) / F;
  let sceneT = "none", sceneF = "none"; fore.style.filter = "none";
  if (wf >= 0 && wf < 3) {
    const [s, b] = MOTION.WHIP[Math.floor(wf)];
    sceneT = `scale(${s})`; sceneF = `blur(${b}px)`;
    if (wf >= 2) { FLASH = 0.9; fx.save(); fx.strokeStyle = "rgba(255,255,255,.9)"; fx.lineWidth = 4; let r = 77; const rr = () => hash(r++); for (let i = 0; i < 80; i++) { const a = rr() * Math.PI * 2, r0 = 90 + rr() * 200, r1 = r0 + 300 + rr() * 800; fx.beginPath(); fx.moveTo(960 + Math.cos(a) * r0, 540 + Math.sin(a) * r0); fx.lineTo(960 + Math.cos(a) * r1, 540 + Math.sin(a) * r1); fx.stroke(); } fx.restore(); }
  } else if (wf >= 3 && wf < 4) { sceneT = "scale(1.03)"; fore.style.filter = "drop-shadow(9px 0 0 rgba(255,30,70,.85)) drop-shadow(-9px 0 0 rgba(30,200,255,.8))"; }
  scene.style.transform = sceneT; scene.style.filter = sceneF;
  { const inCU = t >= T.cu && t < T.cuOut + 4 * F;
    const x = ee(t, T.cu, 0.01, T.cuOut, 3, {}); const push = 1 + 0.012 * Math.max(0, t - T.cu);
    const cf = (t - T.cu) / F; const und = cf >= 0 && cf < 6 ? 1 - MOTION.CRASH_UNDERSHOOT * Math.sin(Math.PI * cf / 6) : 1;
    hp(cuNum, { x: 960, y: 360, s: push * und, o: inCU ? x.o : 0, blur: x.blur });
    const a = ee(t, T.cu + 0.25, 6, T.cuOut, 3, { dy: 18 }); hp(cuLab, { x: 960, y: 520, ax: 0.5, ay: 0, o: inCU && (CR.label || CR.label_red) ? a.o : 0, blur: a.blur });
    const b = ee(t, T.cu + 0.55, 5, T.cuOut, 3, { dy: 18 }); hp(cuTag, { x: 960, y: 680, ax: 0.5, ay: 0, o: inCU && CR.tag ? b.o : 0, blur: b.blur, s: 1 + 0.1 * (1 - b.k) });
    hp(cuNote, { x: 960, y: 790, ax: 0.5, ay: 0, o: inCU && CR.note ? b.o * 0.9 : 0 });
  }

  // ===== C2：透视地面上的节点时间轴（节点跟口播点名出现，每个带光柱 + 冲击环） =====
  const inC = t >= T.cuOut && t < T.R + 0.2;
  layerC.style.display = inC ? "block" : "none";
  if (t >= T.cuOut && t < T.R + 0.34) {
    const axP = E.outCubic(prog(t, T.cuOut, 22 * F));
    if (t < T.R) {
      const pts = []; for (let i = 0; i <= 30; i++) { const p = axisPt(c, (i / 30) * axP); pts.push([p[0], p[1], p[2] * 1.6]); }
      glowLine(fc, pts, { w: 4, a: 0.95 }); if (axP < 1) { const hd = axisPt(c, axP); glowDot(fc, hd[0], hd[1], 8); }
    }
    TLN.nodes.forEach((n, i) => {
      const [nx, ny, sc] = proj(c, NX[i], NZ[i]);
      const sI = (NZ[i] - AX0[1]) / (AX1[1] - AX0[1]);
      if (t < T.R && axP >= sI && t < T.n[i] + 3 * F) { const e0 = E.outCubic(clamp((axP - sI) * 8)); glowDot(fc, nx, ny, 4 * e0, 0.8); fc.save(); fc.strokeStyle = `rgba(76,252,172,${0.6 * e0})`; fc.lineWidth = 2; fc.beginPath(); fc.moveTo(nx, ny); fc.lineTo(nx, ny - 26 * e0); fc.stroke(); fc.restore(); }
      const k0 = sc / 0.7, k = 0.5 + 0.5 * k0;
      const a = ee(t, T.n[i], 6, T.R, 3, { dy: 22 });
      if (t < T.R + 0.1) { glowDot(fc, nx, ny, (n.focus ? 11 : 8) * k0 * clamp((t - T.n[i]) / (3 * F))); ring(fc, nx, ny, t, T.n[i], MOTION.NODE_RING, { r0: 8, r1: 120 * k0, sy: 0.3 }); rays(fc, nx, ny, t, T.n[i], MOTION.NODE_RAYS, { r0: 14, r1: 90 * k0, sy: 0.3 }); }
      if (t >= T.n[i] && t < T.R) { const hh = 200 * k0 * E.outCubic(prog(t, T.n[i], 8 * F)); const g = fc.createLinearGradient(0, ny, 0, ny - hh); g.addColorStop(0, "rgba(76,252,172,.75)"); g.addColorStop(1, "rgba(76,252,172,0)"); fc.fillStyle = g; fc.fillRect(nx - 2, ny - hh, 4, hh); }
      hp(nodeEls[i].yr, { x: nx, y: ny - 200 * k + a.dy, ax: 0.5, ay: 0, s: k, o: a.o, blur: a.blur });
      const b = ee(t, T.n[i] + 4 * F, 6, T.R, 3, { dy: 14 }); const up = i === NN - 1 && NN >= 4; hp(nodeEls[i].tg, { x: nx, y: up ? ny - 200 * k - 18 : ny + 34 * k + b.dy, ax: 0.5, ay: up ? 1 : 0, s: k, o: b.o, blur: b.blur });
    });
  }

  // ===== F1：章内实拍 + 标签 =====
  {
    const vis = t >= T.e && t < T.man + 4 * F;
    const la = ee(t, T.eLab, 6, T.man - 3 * F, 4, { dy: 20 });
    lab1970.textContent = typed(EP.label, t, T.eLab, 1.6);
    lab1970.style.clipPath = `inset(0 ${(1 - E.outCubic(prog(t, T.eLab, 4 * F))) * 100}% 0 0)`;
    hp(lab1970, { x: 160, y: 760 + la.dy, ax: 0, ay: 0, o: vis && t >= T.eLab ? la.o : 0, blur: la.blur });
    const ca = ee(t, T.eLab + 5 * F, 6, T.man - 3 * F, 4, { dy: 16 }); hp(cap1970, { x: 164, y: 744, ax: 0, ay: 1, o: vis && EP.caption ? ca.o : 0, blur: ca.blur });
  }
  // ===== F2：手册 / 文档证据卡 =====
  {
    const a = cardIn(t, T.man, T.eIn, 6);
    const vis = t >= T.man && t < T.eIn + 7 * F;
    const mi = MN.mark ?? 0;
    cardHL(man, t, hlList(man._marks.length, [[mi, T.manHL]]), T.manHL);
    const fm = focusAt(man, t, [[T.manHL - 4 * F, mi]], 0, MN.zmax ?? 1.6);
    hp(man, { x: 960, y: LAYOUT.CARD_Y + a.dy, ax: fm.ax, ay: fm.ay, s: a.s * fm.z, o: vis ? a.o : 0, blur: a.blur });
    manTr.textContent = typed(MN.tr, t, T.manHL + 6 * F, 1);
    const tr = ee(t, T.manHL + 6 * F, 1, T.eIn, 4, { dy: 0 }); hp(manTr, { x: 960, y: LAYOUT.TR_Y, ax: 0.5, ay: 0.5, o: vis && MN.tr && t >= T.manHL + 6 * F ? tr.o : 0, blur: tr.blur });
  }
  // ===== F3：章内计数（环 + 年份 + 大数字；问句时整体退场） =====
  const inE = t >= T.eIn && t < T.q + 8 * F;
  {
    const k = E.inOutCubic(prog(t, T.eRoll, ROLLF * F));
    const val = Math.round(lerp(CT.from ?? 0, CT.to, k));
    const landF = (t - T.eLand) / F;
    const out = E.inCubic(prog(t, T.qBg, 6 * F));
    grpE.style.filter = out > 0 ? `blur(${(16 * out).toFixed(2)}px)` : "none";
    grpE.style.opacity = 1 - out; grpE.style.display = inE ? "block" : "none";
    const a = ee(t, T.eIn, 8, null, 0, { dy: 24 });
    hp(ringSvg, { x: LAYOUT.RING[0], y: LAYOUT.RING[1], o: a.o, blur: a.blur });
    const L = 2 * Math.PI * 196; arc.setAttribute("stroke-dasharray", `${(k * L).toFixed(1)} 2000`);
    head.setAttribute("cx", (Math.sin(k * Math.PI * 2) * 196).toFixed(1)); head.setAttribute("cy", (-Math.cos(k * Math.PI * 2) * 196).toFixed(1)); head.style.opacity = k > 0.002 ? 1 : 0;
    pct.innerHTML = `${Math.floor(k * 100)}<span style="font-size:.5em">%</span>`; pct.style.color = landF >= 0 ? G : WHITE;
    if (CT.year_from != null) {
      const yr = Math.floor(lerp(CT.year_from, CT.year_to, k) + 1e-6);
      yrE.innerHTML = `<span class="num" style="font-size:128px;font-weight:700;color:${landF >= 0 ? G : WHITE}">${yr}</span><span style="font-size:56px;font-weight:700;color:${GREY};margin-left:18px">${escH(CT.year_unit ?? "")}</span>`;
    } else yrE.innerHTML = "";
    const ya = ee(t, T.eIn + 2 * F, 7, null, 0, { dy: 24 });
    hp(yrE, { x: LAYOUT.COUNT_X, y: 240 + EY + ya.dy, ax: 0, ay: 0, o: ya.o, blur: ya.blur });
    cntE.innerHTML = `${fmt(val)}<span style="font-family:var(--sans);font-size:.42em;color:${GREY};margin-left:16px">${escH(CT.unit ?? "")}</span>`;
    cntE.style.color = landF >= 0 ? `color-mix(in srgb, ${G} ${Math.round(clamp(landF / MOTION.ROLL_LAND_FLASH) * 100)}%, ${WHITE})` : WHITE;
    const ns = landF >= 0 && landF < 6 ? 1 - MOTION.CRASH_UNDERSHOOT * Math.sin(Math.PI * landF / 6) : 1;
    const cb = ee(t, T.eIn + 4 * F, 7, null, 0, { dy: 24 });
    hp(cntE, { x: LAYOUT.COUNT_X, y: 410 + EY + cb.dy, ax: 0, ay: 0, s: ns, o: cb.o, blur: cb.blur });
    labE.innerHTML = escH(typed(CT.label, t, T.eIn + 6 * F, 1));
    hp(labE, { x: LAYOUT.COUNT_X, y: 630 + EY, ax: 0, ay: 0, o: CT.label && t >= T.eIn + 6 * F ? 1 : 0 });
    const ce = ee(t, T.eLand + 4 * F, 6, null, 0, { dy: 16 }); hp(capE, { x: 1330, y: 305 + EY, ax: 0, ay: 0.5, o: CT.cap_html ? ce.o : 0, blur: ce.blur });
    if (inE && landF >= 0 && t < T.q) { ring(fx, LAYOUT.RING[0], 254 + EY, t, T.eLand, MOTION.BEAT_RING, { r0: 10, r1: 130 }); glowDot(fx, LAYOUT.RING[0], 254 + EY, 12 * clamp(1 - landF / 18), 1); }
  }

  // ===== G：全屏问句（压在虚化实拍上）+ 右上常驻角标 =====
  {
    const inQ = t >= T.q && t < T.b1 + 4 * F;
    const ex = E.inCubic(prog(t, T.b1 - 0.12, 3 * F));
    q1.innerHTML = riseHTML(QU.part1, t, T.q, { stagger: 3, n: 5, dy: 0.25 });
    hp(q1, { x: LAYOUT.Q1[0], y: LAYOUT.Q1[1], ax: 0, ay: 0, o: inQ ? 1 - ex : 0, blur: 12 * ex });
    q2.innerHTML = decodeHTML(QU.part2, t, T.q2, { keep: QU.part2_keep ?? [], fixed: true });
    hp(q2, { x: LAYOUT.Q2[0], y: LAYOUT.Q2[1], ax: 0, ay: 0, o: inQ ? 1 - ex : 0, blur: 12 * ex });
    const ar = E.outCubic(prog(t, T.q2 - 10 * F, 10 * F));
    hp(qArrow, { x: lerp(240, 390, ar), y: 552, ax: 0.5, ay: 0.5, o: inQ ? clamp(ar * 3) * (1 - ex) : 0 });
    const bw = E.outCubic(prog(t, T.b1, 6 * F)), ff = (t - T.b2) / F;
    let ry = 0, bs = 1, txt = S1.badge_text ?? "第一";
    if (ff >= 0 && ff < 1) bs = 1.01; else if (ff >= 1 && ff < 4) ry = lerp(0, 88, E.inCubic((ff - 1) / 3)); else if (ff >= 4 && ff < 11) { ry = lerp(-88, 0, E.outCubic((ff - 4) / 7)); txt = S2.badge_text ?? "第二"; } else if (ff >= 11) txt = S2.badge_text ?? "第二";
    badgeEl.textContent = txt; badgeEl.style.clipPath = `inset(0 0 0 ${(1 - bw) * 100}%)`;
    hp(badgeEl, { x: LAYOUT.BADGE[0], y: LAYOUT.BADGE[1], ax: 1, ay: 0, s: bs, o: t >= T.b1 ? 1 : 0 });
    if (ry !== 0) { badgeEl.style.transformOrigin = "50% 50%"; badgeEl.style.transform = `translate(-100%,0) perspective(800px) rotateY(${ry}deg)`; }
    const in1 = t >= T.b1 && t < T.b2 + 4 * F;
    const x1 = E.inCubic(prog(t, T.b2 - 0.05, 3 * F));
    { const a1 = cardIn(t, T.b1 + F, T.b1r - 5 * F, 5); const mi = S1.card.mark ?? 0; const sc2 = cardScroll(wiki2, S1.card.scroll ?? "bottom", mi); wiki2._inner.style.transform = `translateY(${-sc2}px)`;
      cardHL(wiki2, t, hlList(wiki2._marks.length, [[mi, T.b1 + 6 * F]]), T.b1 + 6 * F); const f2 = focusAt(wiki2, t, [[T.b1 + F, mi]], sc2, S1.card.zmax ?? 2.6);
      hp(wiki2, { x: 960, y: 470 + a1.dy, ax: f2.ax, ay: f2.ay, s: a1.s * f2.z, o: in1 && t < T.b1r ? a1.o : 0, blur: a1.blur }); }
    const a2 = ee(t, T.b1r - 2 * F, 6, null, 0, { dy: 20 }); hp(f1f, { x: 960, y: 290 + a2.dy, ax: 0.5, ay: 0, o: in1 && S1.formula_html ? a2.o * (1 - x1) : 0, blur: a2.blur + 12 * x1 });
    const R1 = S1.result; const rv = Math.round(io(t, Math.max(T.b1r, T.b1land - 22 * F), Math.min(22, (T.b1land - T.b1r) / F), 0, R1.value)); const l68 = (t - T.b1land) / F;
    f1c.innerHTML = `<span style="font-size:80px;font-weight:800;color:${GREY};margin-right:24px">${escH(R1.prefix ?? "")}</span><span class="num" style="font-size:260px;font-weight:700;color:${l68 >= 0 ? `color-mix(in srgb, ${G} ${Math.round(clamp(l68 / 2) * 100)}%, ${WHITE})` : WHITE};text-shadow:${l68 >= 0 ? "0 0 36px rgba(78,245,166,.45)" : "none"}">${rv}</span><span style="font-size:104px;font-weight:900;margin-left:24px">${escH(R1.unit ?? "")}</span>`;
    const a3 = ee(t, T.b1r, 6, null, 0, { dy: 22 }); hp(f1c, { x: 960, y: 420 + a3.dy, ax: 0.5, ay: 0, o: in1 ? a3.o * (1 - x1) : 0, blur: a3.blur + 12 * x1 });
    if (in1 && l68 >= 0) { ring(fx, 960, 560, t, T.b1land, MOTION.BEAT_RING, { r0: 40, r1: 300, sy: 0.5 }); }
    const in2 = t >= T.b2;
    const [AXL, AXR, AXY] = LAYOUT.AX; const EX = E.inCubic(prog(t, T.endBig, 6 * F));
    const axk = E.outCubic(prog(t, T.b2 + 2 * F, 14 * F)); css(ax2, { width: (AXR - AXL) * axk + "px" }); hp(ax2, { x: AXL, y: AXY, ax: 0, ay: 0.5, o: in2 && t < T.land ? 1 : 0 });
    if (in2 && t >= T.b2 + 3 * F && t < T.land) { glowDot(fx, AXL + 60, AXY, 10); ring(fx, AXL + 60, AXY, t, T.b2 + 3 * F, 10, { r0: 8, r1: 70, sy: 0.4 }); }
    const mv = E.inOutCubic(prog(t, T.b2go, 24 * F)); const dotX = lerp(AXL + 60, AXR - 200, mv);
    if (in2 && t >= T.b2go && t < T.land) {
      const g = fx.createLinearGradient(AXL + 60, 0, dotX, 0); g.addColorStop(0, "rgba(76,252,172,0)"); g.addColorStop(1, "rgba(76,252,172,.9)");
      fx.save(); fx.fillStyle = g; fx.fillRect(AXL + 60, AXY - 5, Math.max(0, dotX - AXL - 60), 10); fx.restore(); glowDot(fx, dotX, AXY, 12);
    }
    add68.innerHTML = `<span class="num" style="font-size:110px;font-weight:700;color:${G}">+${Math.round(lerp(0, S2.add, mv))}</span><span style="font-size:56px;font-weight:800;margin-left:14px">${escH(S2.add_unit ?? "")}</span>`;
    const am = ee(t, T.b2go, 5, null, 0, { dy: 18 }); hp(add68, { x: (AXL + 60 + dotX) / 2, y: AXY + 50 + am.dy, ax: 0.5, ay: 0, o: in2 && t < T.land ? am.o : 0, blur: am.blur });
    { const p1 = ee(t, T.b2a, 6, null, 0, { dy: 20 }), p2 = ee(t, T.b2go, 6, null, 0, { dy: 20 }), p3 = ee(t, T.land + 4 * F, 6, null, 0, { dy: 20 });
      const sp = (q, h) => `<span style="display:inline-block;opacity:${q.o};filter:blur(${q.blur}px);transform:translateY(${q.dy}px)">${h}</span>`;
      eq2.innerHTML = sp(p1, escH(S2.start)) + sp(p2, `&nbsp;<span style="color:${G}">+&nbsp;${escH(S2.add)}</span>`) + sp(p3, `&nbsp;=&nbsp;<span style="color:${G};text-shadow:0 0 30px rgba(78,245,166,.5)">${escH(S2.result)}</span>`);
      hp(eq2, { x: 960, y: 225, ax: 0.5, ay: 0.5, o: in2 ? (1 - EX) * lerp(1, 0.45, E.outCubic(prog(t, T.m2, 8 * F))) : 0, blur: 10 * EX }); }
    // 证据卡落钉：4 帧落下、约 6 px 回弹、7 帧放射冲击
    const lf = (t - T.m2) / F;
    let cy = -400; if (lf >= 0) cy = lf < 4 ? lerp(-600, 0, E.inCubic(lf / 4)) : lf < 6 ? lerp(0, -7, (lf - 4) / 2) : lf < 9 ? lerp(-7, 0, E.outCubic((lf - 6) / 3)) : 0;
    { const mi = S2.card.mark ?? 0; const sY = cardScroll(man2, S2.card.scroll ?? "mark", mi); man2._inner.style.transform = `translateY(${-sY}px)`;
      cardHL(man2, t, hlList(man2._marks.length, [[mi, T.m2 + 6 * F]]), T.m2 + 6 * F);
      const fm2 = focusAt(man2, t, [[T.m2 + 4 * F, mi]], sY, S2.card.zmax ?? 2.2);
      hp(man2, { x: 960, y: 520 + cy, ax: fm2.ax, ay: fm2.ay, s: fm2.z * (1 + 0.006 * Math.max(0, t - T.land - 0.3)), o: in2 && lf >= 0 ? 1 - EX : 0, blur: 10 * EX });
      man2Tr.textContent = typed(S2.tr, t, T.m2 + 8 * F, 2);
      hp(man2Tr, { x: 960, y: 760, ax: 0.5, ay: 0.5, o: in2 && S2.tr && t >= T.m2 + 8 * F ? 1 - EX : 0 }); }
    if (in2 && lf >= 4 && t < T.endBig) { rays(fx, 960, 642, t, T.m2 + 4 * F, 7, { n: 14, r0: 30, r1: 260, sy: 0.3 }); ring(fx, 960, 642, t, T.m2 + 4 * F, 14, { r0: 30, r1: 520, sy: 0.3 }); }
    if (t >= T.endBig) badgeEl.style.opacity = 1 - EX;
    endBig.innerHTML = t >= T.endBig ? decodeHTML(END.big, t, T.endBig, { stagger: 1, scr: 6, salt: 4, fixed: true }) : "";
    hp(endBig, { x: 960, y: 470, o: t >= T.endBig ? 1 : 0 });
    const ec = ee(t, T.endBig + 10 * F, 6, null, 0, { dy: 16 }); hp(endCap, { x: 960, y: 590 + ec.dy, ax: 0.5, ay: 0, o: t >= T.endBig && END.caption ? ec.o : 0, blur: ec.blur });
    sign.innerHTML = t >= T.sign && END.sign ? decodeHTML(END.sign, t, T.sign, { stagger: 1, scr: 6, color: GREY, salt: 9 }) : "";
    hp(sign, { x: 1836, y: 880, ax: 1, ay: 0, o: t >= T.sign && END.sign ? 1 : 0 });
  }

  // ===== 来源条（发布方 · 日期；实拍标出处；随包版占位标"示意"；代码画写"本片整理 / 换算"） =====
  let src = "", so = 0;
  const S = (txt, t0) => { src = txt ?? ""; so = txt ? E.outCubic(prog(t, t0, 6 * F)) : 0; };
  if (t >= T.clock + 6 * F && t < T.b) S(badge(EV.material), T.clock + 6 * F);
  else if (t >= T.b && t < T.flip + 4 * F) S(badge(FL.a.card.material), T.b + 2 * F);
  else if (t >= T.flip + 4 * F && t < T.c0) S(badge(FL.b.card.material), T.flip + 4 * F);
  else if (t >= T.c0 && t < T.cu) S(badge(TM.material), T.c0);
  else if (t >= T.cu && t < T.cuOut) { src = CR.footage ? badge(CR.footage) : ""; so = src ? 1 : 0; }
  else if (t >= T.cuOut && t < T.R) S(TLN.badge, T.cuOut);
  else if (t >= T.e && t < T.man) S(EP.footage ? badge(EP.footage) : null, T.e + 0.2);
  else if (t >= T.man && t < T.eIn) S(badge(MN.material), T.man);
  else if (t >= T.eIn && t < T.qBg) S(CT.badge, T.eIn);
  else if (t >= T.qBg && t < T.b1) S(QU.footage ? badge(QU.footage) : null, T.qBg);
  else if (t >= T.b1 && t < T.b1r) S(badge(S1.card.material), T.b1);
  else if (t >= T.b1r && t < T.b2 + 4 * F) S(S1.badge, T.b1r);
  else if (t >= T.b2 + 4 * F && t < T.m2) S(S2.badge, T.b2 + 4 * F);
  else if (t >= T.m2 && t < T.endFoot) S(badge(S2.card.material), T.m2);
  else if (t >= T.endFoot) S(END.footage ? badge(END.footage) : null, T.endFoot);
  srcTxt.textContent = src; srcEl.style.opacity = so; srcEl.style.display = src ? "flex" : "none";
}

// ---------- 仪式：回顾闪切 = 本片前面的画面按时间顺序重画（1–2 帧一张，一半是局部特写） ----------
const lastN = T.n.length - 1;
const AUTO_SNAPS = [
  { t: 0.55, f: 1 }, { t: 1.6, f: 1, z: 1.6, cx: 960, cy: 400 },
  { t: T.wHL[0] + 0.4, f: 1 }, { t: T.wTr + 0.6, f: 1, z: 1.7, cx: 960, cy: 600 },
  { t: T.gHL + 0.4, f: 1, z: 1.5, cx: 900, cy: 520 }, { t: T.rTag + 0.3, f: 1 },
  { t: T.c0 + 0.8, f: 1 }, { t: T.hit + 0.25, f: 1, z: 1.7, cx: 1100, cy: 560 }, { t: T.neg + 0.3, f: 1, z: 1.8, cx: 1000, cy: 620 },
  { t: T.cu + 0.6, f: 1 }, { t: T.n[0] + 0.35, f: 1, z: 1.7, cx: 480, cy: 640 }, { t: T.n[Math.min(2, lastN)] + 0.35, f: 1, z: 1.6, cx: 1280, cy: 560 },
  { t: T.n[lastN] + 0.5, f: 2 },
];
const SNAPS = RT.recap ? RT.recap.map((s) => ({ t: at(s.at), f: s.frames ?? 1, z: s.zoom, cx: s.cx ?? 960, cy: s.cy ?? 540 })) : AUTO_SNAPS;
const QSNAP = { t: RT.question_bg_at != null ? at(RT.question_bg_at) : T.R - 0.7 };
const RI = MOTION.RITUAL;
const SNAP_AT = []; { let f = RI.RECAP[0]; SNAPS.forEach((s) => { for (let k = 0; k < s.f && f < RI.RECAP[1]; k++) SNAP_AT[f++] = s; }); while (f < RI.RECAP[1]) SNAP_AT[f++] = SNAPS.at(-1); }
function snapAt(f) { const i = Math.floor(f); if (i < RI.RECAP[0] || i >= RI.GO[1]) return null; if (i < RI.RECAP[1]) return SNAP_AT[i]; return QSNAP; }
function ritual(t) {
  const f = rf(t);
  const on = t >= T.R && f < 64;
  [qSmall, qBig, letsGo, chNo, chTitle, chEn, chLine].forEach((e) => (e.style.display = "none")); chBg.style.opacity = 0;
  let black = 0, flash = FLASH;
  if (!on) { blackEl.style.opacity = 0; flashEl.style.opacity = flash; return; }
  if (f < RI.LINE) {   // 光点拉成全宽水平光线，停住
    const c0 = camAt(T.R - 0.01); const mid = axisPt(c0, 0.5);
    const s1 = E.inCubic(prog(t, T.R, 5 * F)), s2 = E.outCubic(prog(t, T.R + 5 * F, 8 * F));
    const y = lerp(mid[1], 540, s1), xc = lerp(mid[0], 960, s1);
    const half = s2 > 0 ? lerp(4, 1100, s2) : lerp(500, 4, s1);
    glowLine(fx, [[xc - half, y, 1], [xc + half, y, 1]], { w: 4, a: 1, blur: 22 }); if (s2 < 0.6) glowDot(fx, xc, y, 11 * (1 - s2), 1);
  }
  if (f >= RI.FLASH1[0] && f < RI.FLASH1[1]) flash = Math.max(flash, f < RI.FLASH1[0] + 1 ? 0.8 : 0.45);
  if (f >= RI.RECAP[1] - 1 && f < RI.GO[1]) { const k = clamp((f - (RI.RECAP[1] - 1)) / 2); scene.style.filter = `blur(${(MOTION.RITUAL_BLUR * k).toFixed(1)}px) brightness(${(1 - MOTION.RITUAL_DIM * k - (f >= RI.GO[0] ? 0.12 : 0)).toFixed(3)})`; }
  if (f >= RI.Q[0] && f < RI.Q[1]) { qSmall.style.display = qBig.style.display = "block"; const k = clamp((f - RI.Q[0]) / 1.5); hp(qSmall, { x: 960, y: 375, o: k }); hp(qBig, { x: 960, y: 560, o: k, s: 1.04 - 0.04 * k }); }
  if (f >= RI.FLASH2 && f < RI.FLASH2 + 1) flash = Math.max(flash, 0.75);
  if (f >= RI.GO[0] && f < RI.GO[1]) { letsGo.style.display = "block"; hp(letsGo, { x: 960, y: 545, o: f < RI.GO[0] + 2 ? 1 : f < RI.GO[0] + 3 ? 0.6 : 0.3, s: 1 + 0.01 * (f - RI.GO[0]) }); }
  if (f >= RI.CARD[0] && f < RI.CARD[1]) {
    chBg.style.opacity = 1;
    const fo = 1 - clamp((f - RI.FADE_OUT) / 4);
    [chNo, chTitle, chEn].forEach((e) => (e.style.display = "block"));
    const dec = (str, el2, base) => { const n = [...str].length; el2.innerHTML = [...str].map((ch, i) => { const ap = RI.CARD[0] + (2 * i) / n + base, st = ap + 1.6; return f < ap ? `<span style="opacity:0">${escH(ch)}</span>` : f < st ? `<span style="color:${G};text-shadow:0 0 18px ${G};display:inline-block;width:${isAscii(ch) ? "0.62em" : "1em"};text-align:center;overflow:hidden;vertical-align:bottom">${glyph(t, i, base * 10 + 3)}</span>` : `<span>${escH(ch)}</span>`; }).join(""); };
    if (f < RI.CARD[0] + 3) { dec(CH_NO, chNo, 0); dec(CH_TITLE, chTitle, 0.3); dec(CH_EN, chEn, 0.6); }
    else { chNo.textContent = CH_NO; chTitle.innerHTML = chTitleSet; chEn.textContent = CH_EN; }
    hp(chNo, { x: 960, y: LAYOUT.CH_NO_Y, o: fo }); hp(chTitle, { x: 960, y: LAYOUT.CH_TITLE_Y, o: fo }); hp(chEn, { x: 960 + 11, y: LAYOUT.CH_EN_Y, o: fo });
  }
  if (f >= RI.CARD[0] && f < RI.CARD[0] + 4) { chLine.style.display = "block"; css(chLine, { width: lerp(560, 80, (f - RI.CARD[0]) / 4) + "px", opacity: 1 - (f - RI.CARD[0]) / 4 }); } else chLine.style.display = "none";
  if (f >= RI.END_BLACK) black = f < RI.END_BLACK + 1 ? 1 : 1 - clamp((f - RI.END_BLACK) / 12);
  blackEl.style.opacity = black; flashEl.style.opacity = flash;
}

function subs(t) {
  const f = rf(t);
  if (f >= RI.FLASH1[0] && f < RI.CARD[1]) { subsEl.textContent = ""; return; }
  const c = CL.find((c) => t >= c.s - 0.02 && t < c.end);
  subsEl.textContent = c ? c.txt : "";
}

window.sceneInfo = { duration: DUR, fps: C.video.fps || 30, T, snaps: SNAPS.length, edition: PKG ? "pack" : "full" };
window.renderAt = async function (t) {
  PENDING = [];
  const f = rf(t); const snap = snapAt(f);
  draw(snap ? snap.t : t);
  if (snap) {
    FLASH = 0; srcEl.style.opacity = 0;
    if (snap.z) { scene.style.transformOrigin = `${snap.cx}px ${snap.cy}px`; scene.style.transform = `scale(${snap.z})`; } else { scene.style.transform = "none"; }
    scene.style.filter = "none";
  } else scene.style.transformOrigin = "960px 540px";
  ritual(t);
  subs(t);
  await Promise.all(PENDING);
};
await Promise.all([...document.images].map((i) => i.decode().catch(() => {})));
await window.renderAt(0);
window.ready = true;
