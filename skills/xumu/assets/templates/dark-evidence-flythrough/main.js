// 暗场资料飞行讲解（dark-evidence-flythrough）模板引擎。
// 画面只由时间 t 决定：window.renderAt(t) 每次从头算，可以乱序、重复调用。
// 内容全部来自 content.json（?content=相对路径，默认 example/content.json）；风格全部在下面的常量里。
import { clamp, lerp, prog, E, keys, rng, el, css } from "./lib.js";

// ============================================================================
// 风格常量（对应 library/styles/dark-evidence-flythrough/style.json，改内容不要动这里）
// ============================================================================
// spec.palette：底、唯一强调色、荧光笔、下跌红、信息白、元数据灰、纸白
const BG = "#0A0C10", ACC = "#8FA2FF", ACC_HL = "#C7D0FF", RED = "#EC3C54", WHITE = "#F1F4F5", GREY = "#A2A6A7", PAPER = "#F4F2EC";
// spec.brief.material：纸卡字色、纸卡元数据、玻璃数据面板、未点亮的点/柱
const INK = "#1A1C22", META = "#6B6E75", GLASS_BG = "rgba(24,29,40,.92)", GLASS_EDGE = "rgba(143,162,255,.4)", DIM_FILL = "#5A606B";
// spec.fonts：思源黑体优先，按家族名回退（不打包字体文件）
const FONT = `"Noto Sans SC","Source Han Sans SC","Microsoft YaHei UI","Microsoft YaHei","PingFang SC",sans-serif`;
// spec.brief.scene：横屏设计画布、字幕带、来源条
const DESIGN_W = 1920, DESIGN_H = 1080, SAFE_BOTTOM = 930;
// spec.brief.camera + signature_moves[0–1]：一个 preserve-3d 世界，镜头飞而不切
const F = 1 / 30;                                   // 动画帧单位（30 fps 帧），与输出 fps 无关
const PERSPECTIVE = 1600;
const FLOOR_Y = 260, GRID = 120, FLOOR_SIZE = 8000;  // 地面网格：120 px 格距、3 px 线、强调色 34%；别加大到 16000，合成层太大 Chrome 会丢图层
const BOARD_Y = FLOOR_Y - 300, BOARD_PITCH = -18, BOARD_GAP_X = 2500, BOARD_Z = [-6000, -6300];
const FLY_FRAMES = 24, FLY_MIN = 15, FLY_MAX = 34;  // 换主体飞行 15–34 帧 ease-in-out
const ARC_YAW = 10, ARC_LIFT = 150, ARC_ZOOM = 0.12; // 板间飞行 sin² 弧线：中段偏航 ±10°、抬升 150 px、zoom −12%
const PUSH_PER_S = 0.007, PUSH_MAX = 0.04;          // 停住时慢推 0.5–0.9%/s
const BOARD_TILT = 8, BOARD_TILT_RANGE = 2400;      // 板在镜头经过时带 ±8° 透视、到位回正
const START_ZOOM = 0.97;
const MB_GAIN = 4, MB_MAX = 18;                     // 按屏幕速度分 x/y 的方向性运动模糊
const DIP_OUT = 8, DIP_DARK = 4, DIP_IN = 7;        // 模糊沉底：出 8 帧、暗 4 帧、进 7 帧（全片最多一两次）
const END_PULL = 34, END_FILL = 0.8, END_PITCH = -16, END_FRAME_BOARDS = 4; // 结尾拉回全景（幽灵全景依次点亮）
const FADE_OUT_F = 9;
// spec.brief.motion：入场 ease-out 由糊到清 + 上移、过冲 0；退场 ease-in 加模糊
const TEXT_IN = 7, CARD_IN = 12, OUT_F = 6, TEXT_DY = 30, CARD_DY = 60, BLUR_IN = 14, STAGGER = 3, CHAR_STAGGER = 2;
// signature_moves[2–3]：证据卡占宽 78–90%、背景 5 帧糊 + 9 帧压暗、荧光笔 10–12 帧、其余压到 30–40%
const CARD_W = 0.82, CARD_W_MIN = 0.78, CARD_W_MAX = 0.9, CARD_PAD = 56, SRC_FONT = 28;
const HL_FRAMES = 11, TEXT_DIM = 0.35, BG_DIM = 0.3, BG_BLUR_F = 5, BG_DIM_F = 9, BG_BLUR = 4;
const NOTE_LINE_F = 8;
// signature_moves[4]：数字 easeInOutCubic 16–66 帧；落地物压扁 6% 再回弹、过冲 ≤ 12%、冲击环、接触帧震动
const ROLL_FRAMES = 30, ROLL_MIN = 16, ROLL_MAX = 66;
const DROP_FALL = 11, SQUASH = 0.06, SQUASH_F = 3, REBOUND_F = 5, REBOUND_PX = 20, RING_F = 18, SPARK_F = 6, SHAKE = [7, -4, 2, -1];
// signature_moves[5]：幽灵全景先 27%，点名时 8–11 帧点亮
const GHOST = 0.27, LIGHT_F = 9;
// forbidden "乱码解码用数学符号"：只用块状字符；可在 content.decode_glyphs 换成笔画相近的字
const DECODE_GLYPHS = "▚▞▙▟▛▜▖▗▘▝", DECODE_FRAMES = 7, DECODE_STAGGER = 3;

// ============================================================================
// 内容加载
// ============================================================================
const Q = new URLSearchParams(location.search);
const CONTENT_URL = new URL(Q.get("content") || "example/content.json", location.href);
const C = await (await fetch(CONTENT_URL)).json();
const url = (p) => new URL(p, CONTENT_URL).href;
const OUT_W = C.width || DESIGN_W, OUT_H = C.height || DESIGN_H;
const DURATION = C.duration;
const GLYPHS = C.decode_glyphs || DECODE_GLYPHS;
{ const k = Math.min(OUT_W / DESIGN_W, OUT_H / DESIGN_H); const root = document.getElementById("root");
  document.body.style.width = OUT_W + "px"; document.body.style.height = OUT_H + "px";
  root.style.transform = `translate(${(OUT_W - DESIGN_W * k) / 2}px,${(OUT_H - DESIGN_H * k) / 2}px) scale(${k})`; }

// 逐字时间：words（cue / WordBoundary）> cue_file > lines（每行在 t0–t1 里均分）
function charsFromWords(ws) {
  const out = [];
  for (const w of ws) { const s = [...w.text]; s.forEach((ch, k) => out.push({ ch, t0: lerp(w.t0, w.t1, k / s.length), t1: lerp(w.t0, w.t1, (k + 1) / s.length) })); }
  return out;
}
function normCue(j) {
  if (j.chars) return j.chars.map((c) => ({ text: c.ch ?? c.c ?? c.text, t0: c.t0 ?? c.t, t1: c.t1 ?? c.e }));
  const arr = Array.isArray(j) ? j : j.words || j.boundaries || [];
  return arr.filter((w) => (w.type || "WordBoundary") === "WordBoundary").map((w) => {
    const text = w.text ?? w.Text ?? w.word;
    if (w.t0 != null) return { text, t0: w.t0, t1: w.t1 };
    const off = w.offset ?? w.Offset, dur = w.duration ?? w.Duration ?? 0;   // Edge TTS：100 ns 为单位
    return { text, t0: off / 1e7, t1: (off + dur) / 1e7 };
  });
}
let WORDS = C.words || null;
if (!WORDS && C.cue_file) WORDS = normCue(await (await fetch(url(C.cue_file))).json());
if (!WORDS && C.lines) WORDS = C.lines.map((l) => ({ text: l.text, t0: l.t0, t1: l.t1 }));
const CHARS = charsFromWords(WORDS || []);
const TEXT = CHARS.map((c) => c.ch).join("");

// 时间：数字（秒）或锚点字符串 "@关键词#第几次>end±偏移"，例如 "@四十家-0.3"、"@结论#2>end+0.2"
function time(v, fallback = null) {
  if (v == null) return fallback;
  if (typeof v === "number") return v;
  const m = /^@(.+?)(?:#(\d+))?(?:>(start|end))?([+-]\d+(?:\.\d+)?)?$/.exec(String(v).trim());
  if (!m) throw new Error("时间写法不对：" + v);
  const [, word, nth = "1", edge = "start", off = "0"] = m;
  let i = -1; for (let k = 0; k < Number(nth); k++) { i = TEXT.indexOf(word, i + 1); if (i < 0) break; }
  if (i < 0) throw new Error("口播里找不到锚点：" + word + "（第 " + nth + " 次）");
  return (edge === "start" ? CHARS[i].t0 : CHARS[i + [...word].length - 1].t1) + Number(off);
}

// ============================================================================
// 部件
// ============================================================================
const world = document.getElementById("world"), hud = document.getElementById("hud");
const viewport = document.getElementById("viewport"), subsEl = document.getElementById("subs"), fadeEl = document.getElementById("fade");
const srcEl = document.getElementById("src"), srcText = srcEl.querySelector("span"), mbg = document.getElementById("mbg");
const obj = (cls, html, parent = world) => el("div", "o " + (cls || ""), parent, html);
function place(e, { x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0, s = 1, sx = 1, sy = 1, o = 1, blur = 0 }) {
  e.style.transform = `translate3d(${x}px,${y}px,${z}px) rotateX(${rx}deg) rotateY(${ry}deg) rotateZ(${rz}deg) scale(${s * sx},${s * sy}) translate(-50%,-50%)`;
  e.style.opacity = o; e.style.filter = blur > 0.05 ? `blur(${blur}px)` : "none"; e.style.display = o <= 0.001 ? "none" : "block";
}
function hp(e, { x, y, s = 1, sx = 1, sy = 1, o = 1, blur = 0, ax = 0.5, ay = 0.5, rz = 0 }) {
  e.style.left = x + "px"; e.style.top = y + "px";
  e.style.transform = `translate(${-ax * 100}%,${-ay * 100}%) scale(${s * sx},${s * sy}) rotate(${rz}deg)`;
  e.style.transformOrigin = `${ax * 100}% ${ay * 100}%`;
  e.style.opacity = o; e.style.filter = blur > 0.05 ? `blur(${blur}px)` : "none"; e.style.display = o <= 0.001 ? "none" : "block";
}
// 入场 nin 帧 / 退场 nout 帧：返回透明度、模糊、位移
function ee(t, tin, nin, tout, nout, { dy = TEXT_DY, s0 = 1, blur0 = BLUR_IN, ein = E.outQuart } = {}) {
  const k = ein(prog(t, tin, nin * F)); const x = tout == null ? 0 : E.inCubic(prog(t, tout, nout * F));
  return { o: k * (1 - x), blur: blur0 * (1 - k) + 10 * x, dy: dy * (1 - k) - 20 * x, s: lerp(s0, 1, k), k, x };
}
const esc = (s) => String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
function accentIdx(text, acc) {
  if (acc == null) return [];
  if (Array.isArray(acc)) return acc;
  const i = [...text].join("").indexOf(acc); if (i < 0) return [];
  const pre = [...text.slice(0, i)].length; return [...acc].map((_, k) => pre + k);
}
function decodeHTML(str, t, t0, accent = []) {
  return [...str].map((ch, i) => {
    const s = t0 + i * DECODE_STAGGER * F, f = (t - s) / F;
    if (f < 0) return `<span style="opacity:0">${esc(ch)}</span>`;
    if (f < DECODE_FRAMES) { const g = [...GLYPHS][Math.floor(rng(Math.floor(t * 30) * 31 + i * 7)() * [...GLYPHS].length)]; return `<span style="color:${ACC};text-shadow:0 0 18px ${ACC};display:inline-block;width:1em;text-align:center">${g}</span>`; }
    const cool = clamp((f - DECODE_FRAMES) / 2); const col = accent.includes(i) ? ACC : `color-mix(in srgb, ${ACC} ${Math.round((1 - cool) * 100)}%, ${WHITE})`;
    return `<span style="color:${col};text-shadow:0 0 ${Math.round(18 * (1 - cool))}px ${ACC}">${esc(ch)}</span>`;
  }).join("");
}
// 逐字糊→清上浮；starts(i) 给每个字的起点，让重点词卡在口播上
function riseHTML(str, t, starts, accent = []) {
  return [...str].map((ch, i) => {
    const k = E.outQuart(prog(t, starts(i), TEXT_IN * F));
    return `<span style="display:inline-block;opacity:${k};transform:translateY(${(1 - k) * 0.35}em);filter:blur(${(1 - k) * 10}px);color:${accent.includes(i) ? ACC : "inherit"}">${ch === " " ? "&nbsp;" : esc(ch)}</span>`;
  }).join("");
}
const typeText = (str, t, t0, perF = 1) => [...str].slice(0, Math.floor(clamp((t - t0) / F * perF, 0, [...str].length))).join("");
const roll = (t, t0, nF, a, b) => lerp(a, b, E.inOutCubic(prog(t, t0, nF * F)));
const fmtNum = (v, d = 0) => (Math.round(v * 10 ** d) / 10 ** d).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d });
const kickerHTML = (k, txt) => `${k ? `<span style="font-size:44px;font-weight:800;color:${ACC};letter-spacing:4px;margin-right:22px">${esc(k)}</span>` : ""}<span style="font-size:76px;font-weight:900">${txt}</span>`;
const glassBox = (w, h, inner) => `<div style="position:relative;width:${w}px;height:${h}px;border-radius:20px;background:${GLASS_BG};border:2px solid ${GLASS_EDGE};box-shadow:0 0 40px rgba(143,162,255,.12),0 30px 80px rgba(0,0,0,.6)">${inner}</div>`;

// 素材槽：图片直接用 <img>；视频画到 canvas 上（逐帧 seek，确定性）
const VIDEOS = [];
function loadMaterial(m) {
  return new Promise((res, rej) => {
    const isVideo = m.kind === "real_footage" || m.kind === "screen_recording" || /\.(mp4|webm|mov|m4v)$/i.test(m.path);
    if (!isVideo) { const i = new Image(); i.onload = () => res({ node: i, w: i.naturalWidth, h: i.naturalHeight, video: false }); i.onerror = () => rej(new Error("素材读不到：" + m.path)); i.src = url(m.path); return; }
    const v = document.createElement("video"); v.muted = true; v.preload = "auto"; v.playsInline = true;
    v.onloadeddata = () => { const cv = document.createElement("canvas"); cv.width = v.videoWidth; cv.height = v.videoHeight; res({ node: cv, w: v.videoWidth, h: v.videoHeight, video: v }); };
    v.onerror = () => rej(new Error("视频读不到（Chromium 不带 H.264 时请转 VP9 webm）：" + m.path)); v.src = url(m.path);
  });
}

// ============================================================================
// 地面网格（跟着镜头按格距吸附，网格线不滑动）
// ============================================================================
const floor = obj("", "");
css(floor, { width: FLOOR_SIZE + "px", height: FLOOR_SIZE + "px", background:
  `repeating-linear-gradient(0deg, rgba(143,162,255,.34) 0 3px, transparent 3px ${GRID}px), repeating-linear-gradient(90deg, rgba(143,162,255,.34) 0 3px, transparent 3px ${GRID}px)`,
  maskImage: "radial-gradient(circle at 50% 50%, #000 0%, rgba(0,0,0,.75) 35%, transparent 70%)", WebkitMaskImage: "radial-gradient(circle at 50% 50%, #000 0%, rgba(0,0,0,.75) 35%, transparent 70%)" });

// ============================================================================
// 板：每块是一张 1920×1080 的面板，立在地面上；镜头在板之间飞
// ============================================================================
const inB = (b, html = "", cls = "abs") => el("div", cls, b.e, html);
const KINDS = {};

// --- title：主角大字（乱码解码 / 逐字上浮），可带小标号和副行 ---
KINDS.title = {
  build(b, s) {
    b.main = inB(b); css(b.main, { fontWeight: 900, fontSize: clamp(s.size || 180, 110, 220) + "px", whiteSpace: "nowrap", lineHeight: "1", letterSpacing: "8px" });
    b.acc = accentIdx(s.text, s.accent);
    if (s.kicker) { b.kick = inB(b, `<div style="font-size:44px;font-weight:800;color:${ACC};letter-spacing:6px">${esc(s.kicker)}</div>`); }
    if (s.sub) { b.sub = inB(b); css(b.sub, { fontSize: "56px", fontWeight: 800, color: GREY, whiteSpace: "nowrap" }); b.sub.textContent = s.sub.text; }
  },
  render(t, b, s) {
    const t0 = time(s.text_at, b.tIn), out = time(s.out);
    const x = out == null ? 0 : E.inCubic(prog(t, out, OUT_F * F));
    b.main.innerHTML = s.effect === "rise" ? riseHTML(s.text, t, (i) => t0 + i * CHAR_STAGGER * F, b.acc) : decodeHTML(s.text, t, t0, b.acc);
    const y = s.sub ? 440 : 480;
    hp(b.main, { x: 960, y: y - 40 * x, o: t >= t0 - F ? 1 - x : 0, blur: 12 * x });
    if (b.kick) { const a = ee(t, t0 - STAGGER * F, TEXT_IN, out, OUT_F); hp(b.kick, { x: 960, y: 270 + a.dy, o: a.o, blur: a.blur }); }
    if (b.sub) { const a = ee(t, time(s.sub.at, t0 + 0.4), TEXT_IN, out, OUT_F); hp(b.sub, { x: 960, y: 640 + a.dy, o: a.o, blur: a.blur }); }
  },
};

// --- number：玻璃数据面板 + 大数字 easeInOutCubic 滚动 ---
KINDS.number = {
  build(b, s) {
    b.panel = inB(b, glassBox(1300, 600, `
      <div style="position:absolute;left:64px;top:52px;font-size:34px;color:${GREY};font-weight:500">${esc(s.tag || "")}</div>
      <div style="position:absolute;left:64px;top:106px;font-size:72px;font-weight:800">${esc(s.title || "")}</div>
      <div class="num" style="position:absolute;left:64px;top:226px;font-size:170px;font-weight:900;color:${ACC};line-height:1;white-space:nowrap"></div>
      <div class="sub" style="position:absolute;left:64px;bottom:56px;font-size:40px;color:${GREY};white-space:nowrap"></div>`));
    b.num = b.panel.querySelector(".num"); b.sub = b.panel.querySelector(".sub");
  },
  render(t, b, s) {
    const a = ee(t, b.tIn, CARD_IN, null, 0, { dy: CARD_DY * 0.7 }); hp(b.panel, { x: 960, y: 480 + a.dy, o: a.o, blur: a.blur });
    const nF = clamp(s.roll_frames || ROLL_FRAMES, ROLL_MIN, ROLL_MAX), t0 = time(s.roll_at, b.tIn + 0.2);
    const v = roll(t, t0, nF, s.from || 0, s.to);
    b.num.innerHTML = `${fmtNum(v, s.decimals || 0)}<span style="font-size:85px;color:${GREY};margin-left:16px">${esc(s.unit || "")}</span>`;
    if (s.sub) { const k = ee(t, time(s.sub.at, t0 + nF * F), TEXT_IN, null, 0, { dy: 0 }); b.sub.textContent = typeText(s.sub.text, t, time(s.sub.at, t0 + nF * F), 1); b.sub.style.opacity = k.o; }
  },
};

// --- evidence：纸白证据卡（真实截图 / 视频 / 原文行）+ 来源条 + 荧光笔 + 批注 ---
KINDS.evidence = {
  async build(b, s) {
    const card = s.card || {};
    const wr = clamp(card.width || CARD_W, CARD_W_MIN, CARD_W_MAX), W = Math.round(DESIGN_W * wr);
    if (s.heading) { b.head = inB(b); css(b.head, { whiteSpace: "nowrap" }); }
    const top0 = s.heading || s.note ? 250 : 160;
    b.card = inB(b, ""); css(b.card, { width: W + "px", borderRadius: "14px", background: PAPER, color: INK, boxShadow: "0 40px 100px rgba(0,0,0,.6)", overflow: "hidden" });
    const strip = el("div", "", b.card, `<span style="width:10px;height:10px;background:${ACC};display:inline-block;margin-right:12px;vertical-align:middle"></span>${esc(card.source || (s.material && s.material.badge) || "")}`);
    css(strip, { padding: `30px ${CARD_PAD}px 22px`, fontSize: SRC_FONT + "px", color: META, fontWeight: 500, whiteSpace: "nowrap" });
    b.W = W; b.rects = []; b.lines = [];
    let bodyH = 0;
    if (s.material) {
      const m = await loadMaterial(s.material); b.mat = m;
      let mw = W - 2 * CARD_PAD, mh = mw * m.h / m.w;
      const maxH = SAFE_BOTTOM - top0 - 82 - CARD_PAD; if (mh > maxH) { mh = maxH; mw = mh * m.w / m.h; }
      const box = el("div", "", b.card); css(box, { position: "relative", width: mw + "px", height: mh + "px", margin: `0 auto ${CARD_PAD}px`, borderRadius: "6px", overflow: "hidden", background: "#000" });
      css(m.node, { position: "absolute", left: 0, top: 0, width: mw + "px", height: mh + "px", display: "block" }); box.appendChild(m.node);
      const k = mw / m.w, isDark = !!m.video;
      b.spot = el("div", "", box); css(b.spot, { position: "absolute", left: 0, top: 0, width: 0, height: 0, boxShadow: `0 0 0 4000px ${isDark ? "rgba(10,12,16,1)" : "rgba(244,242,236,1)"}`, opacity: 0 });
      (s.material.rects || []).forEach((r) => {
        const d = el("div", "", box); css(d, { position: "absolute", left: r.x * k - 6 + "px", top: r.y * k - 4 + "px", width: r.w * k + 12 + "px", height: r.h * k + 8 + "px", background: ACC_HL, mixBlendMode: "multiply", transformOrigin: "left center", transform: "scaleX(0)", borderRadius: "3px" });
        b.rects.push({ d, r, k, cx: (W - mw) / 2 + (r.x + r.w / 2) * k, lx: (W - mw) / 2 + r.x * k, rx: (W - mw) / 2 + (r.x + r.w) * k, top: 82 + r.y * k });
      });
      if (m.video) VIDEOS.push({ v: m.video, cv: m.node, b, inPt: s.material.in || 0 });
      bodyH = mh + CARD_PAD;
    } else {
      const body = el("div", "", b.card); css(body, { padding: `8px ${CARD_PAD + 24}px 64px` });
      (s.lines || []).forEach((ln, li) => {
        const text = ln.text, hlTxt = ln.hl; let html;
        if (hlTxt && text.includes(hlTxt)) {
          const i = text.indexOf(hlTxt);
          html = `<span class="dim">${esc(text.slice(0, i))}</span><span style="position:relative;display:inline-block"><span class="hl" style="position:absolute;left:-6px;right:-6px;top:12%;bottom:6%;background:${ACC_HL};transform-origin:left center;transform:scaleX(0)"></span><span style="position:relative">${esc(hlTxt)}</span></span><span class="dim">${esc(text.slice(i + hlTxt.length))}</span>`;
        } else html = `<span class="dim">${esc(text)}</span>`;
        const d = el("div", "", body, html); css(d, { fontSize: "64px", fontWeight: 800, lineHeight: "1.5", whiteSpace: "nowrap" });
        b.lines.push({ d, ln, hl: d.querySelector(".hl"), dims: [...d.querySelectorAll(".dim")], cx: CARD_PAD + 24 + 200, lx: CARD_PAD + 24, rx: W - CARD_PAD - 24, top: 82 + 8 + li * 96 });
      });
      bodyH = 8 + (s.lines || []).length * 96 + 64;
    }
    b.cardH = 82 + bodyH;
    b.cardTop = clamp(s.heading || s.note ? 250 : (DESIGN_H - 120 - b.cardH) / 2, 150, SAFE_BOTTOM - b.cardH);
    if (s.note) { b.note = inB(b); css(b.note, { whiteSpace: "nowrap" }); b.noteLine = inB(b); css(b.noteLine, { width: "4px", background: ACC, transformOrigin: "50% 0" }); }
  },
  render(t, b, s) {
    const tCard = time(s.card_at, b.tIn);
    if (b.head) { const a = ee(t, b.tIn - 4 * F, TEXT_IN, null, 0, { dy: 0 }); b.head.innerHTML = kickerHTML(s.heading.kicker, esc(typeText(s.heading.text, t, b.tIn - 4 * F, 0.5)));
      const dk = E.outCubic(prog(t, tCard, BG_DIM_F * F)), bk = E.outCubic(prog(t, tCard, BG_BLUR_F * F));
      hp(b.head, { x: 150, y: 150, ax: 0, ay: 0.5, o: a.o * (1 - (1 - BG_DIM) * dk), blur: a.blur + BG_BLUR * bk }); }
    b.bgDim = E.outCubic(prog(t, tCard, BG_DIM_F * F)) * (1 - E.outCubic(prog(t, b.tLeave, 8 * F)));
    const pa = ee(t, tCard, CARD_IN, null, 0, { dy: CARD_DY, s0: 1.03 });
    hp(b.card, { x: 960, y: b.cardTop + pa.dy, ax: 0.5, ay: 0, s: pa.s, o: pa.o, blur: pa.blur });
    // 荧光笔：素材模式按 rects[i].at，原文行模式按 lines[i].at（该行要有 hl）
    const marks = s.material ? b.rects.map((R) => ({ at: time(R.r.at), d: R.d })) : b.lines.map((L) => ({ at: L.hl ? time(L.ln.at) : null, d: L.hl }));
    let lastLit = -1;
    marks.forEach((m, i) => { if (m.at == null) return; const k = E.outQuart(prog(t, m.at, HL_FRAMES * F)); if (k > 0) lastLit = i; m.d.style.transform = `scaleX(${k})`; });
    // 其余文字压暗到 35%：dim_at 默认 = 第一处荧光笔扫完
    const firstAt = marks.map((m) => m.at).filter((v) => v != null).sort((a, c) => a - c)[0];
    const dimAt = time(s.dim_at, firstAt != null ? firstAt + HL_FRAMES * F : null);
    const dk = dimAt == null ? 0 : E.outCubic(prog(t, dimAt, BG_DIM_F * F));
    if (s.material) {
      const R = lastLit >= 0 ? b.rects[lastLit] : null;
      if (R) css(b.spot, { left: R.r.x * R.k - 6 + "px", top: R.r.y * R.k - 4 + "px", width: R.r.w * R.k + 12 + "px", height: R.r.h * R.k + 8 + "px" });
      b.spot.style.opacity = R ? (1 - TEXT_DIM) * dk : 0;
    } else b.lines.forEach((L) => L.dims.forEach((d) => (d.style.opacity = 1 - (1 - TEXT_DIM) * dk)));
    if (b.note) {
      const nAt = time(s.note.at), tg = s.material ? b.rects[s.note.target || 0] : b.lines[s.note.target || 0];
      const nk = ee(t, nAt, TEXT_IN, null, 0, { dy: 0 }), lk = E.outCubic(prog(t, nAt - 4 * F, NOTE_LINE_F * F));
      b.note.innerHTML = `<div style="background:#0E1016;border:2px solid ${ACC};border-radius:10px;box-shadow:0 16px 40px rgba(0,0,0,.6);padding:14px 30px;font-size:54px;font-weight:800">${esc(typeText(s.note.text, t, nAt, 1)) || "&nbsp;"}</div>`;
      const cardLeft = 960 - b.W / 2, tx = cardLeft + (tg ? tg.cx : 300), ty = b.cardTop + (tg ? tg.top : 100);
      // 气泡放在卡片上沿之上；有小标题时让到小标题右边，引线落在目标范围内、不穿字
      const headRight = s.heading ? 150 + 100 + 80 * [...s.heading.text].length : 0;
      const nx = clamp(Math.max(tx - 120, headRight + 60), 110, 1500), ny = b.cardTop - 90;
      const lx = tg ? clamp(nx + 60, cardLeft + tg.lx + 20, cardLeft + tg.rx - 20) : nx + 60;
      hp(b.note, { x: nx, y: ny, ax: 0, ay: 0.5, o: nk.o, blur: nk.blur });
      hp(b.noteLine, { x: lx, y: ny + 40, ax: 0, ay: 0, sy: lk, o: lk > 0 ? 1 : 0 }); b.noteLine.style.height = Math.max(0, ty - ny - 44) + "px";
    }
  },
};

// --- bars：幽灵全景柱状面板：先 27% 全部出现，点名时点亮并滚数字；红只表示下跌 ---
KINDS.bars = {
  build(b, s) {
    b.head = inB(b); css(b.head, { whiteSpace: "nowrap" });
    const n = s.items.length, bw = Math.min(170, Math.floor(1100 / n) - 60), gap = Math.min(250, Math.floor(1300 / n));
    b.panel = inB(b, glassBox(1560, 620, `<div style="position:absolute;left:56px;top:40px;font-size:36px;color:${GREY}">${esc(s.tag || "")}</div>`));
    const max = s.max || Math.max(...s.items.map((it) => Math.abs(it.value)));
    b.bars = s.items.map((it, i) => {
      const tone = it.tone || (it.value < 0 ? "red" : "accent"), col = tone === "red" ? RED : tone === "grey" ? DIM_FILL : ACC;
      const x0 = 780 - ((n - 1) * gap) / 2 + i * gap;
      const h = 300 * Math.abs(it.value) / max;
      const wrap = el("div", "abs", b.panel.firstElementChild, `
        <div class="val" style="position:absolute;left:50%;bottom:${h + 18}px;transform:translateX(-50%);font-size:52px;font-weight:900;white-space:nowrap;color:${tone === "red" ? RED : WHITE}"></div>
        <div class="bar" style="position:absolute;left:50%;bottom:0;width:${bw}px;height:${h}px;margin-left:${-bw / 2}px;border-radius:12px;background:${col};transform-origin:50% 100%"></div>
        <div style="position:absolute;left:50%;top:22px;transform:translateX(-50%);font-size:40px;font-weight:700;color:${GREY};white-space:nowrap">${esc(it.label)}</div>`);
      css(wrap, { left: x0 + "px", top: "520px", width: 0, height: 0 });
      return { it, wrap, bar: wrap.querySelector(".bar"), val: wrap.querySelector(".val") };
    });
    const base = el("div", "abs", b.panel.firstElementChild); css(base, { left: "40px", right: "40px", top: "520px", height: "2px", background: "rgba(255,255,255,.22)" });
  },
  render(t, b, s) {
    const a = ee(t, b.tIn - 4 * F, TEXT_IN, null, 0, { dy: 0 });
    b.head.innerHTML = kickerHTML(s.kicker, esc(typeText(s.title || "", t, b.tIn - 4 * F, 0.5))); hp(b.head, { x: 180, y: 130, ax: 0, ay: 0.5, o: a.o, blur: a.blur });
    const pa = ee(t, b.tIn, CARD_IN, null, 0, { dy: 40 }); hp(b.panel, { x: 960, y: 590 + pa.dy, o: pa.o, blur: pa.blur });
    const g0 = time(s.ghost_at, b.tIn);
    b.bars.forEach((B, i) => {
      const g = E.outCubic(prog(t, g0 + i * 2 * F, LIGHT_F * F)), at = time(B.it.at), k = at == null ? 0 : E.outQuart(prog(t, at, LIGHT_F * F));
      B.bar.style.opacity = g * (GHOST + (1 - GHOST) * k); B.bar.style.filter = g < 1 ? `blur(${(1 - g) * 10}px)` : "none";
      const v = at == null ? 0 : roll(t, at, ROLL_MIN, 0, B.it.value);
      B.val.textContent = k > 0 ? (B.it.value < 0 ? "−" : "") + fmtNum(Math.abs(v), B.it.decimals || 0) + (s.unit || "") : "";
      B.val.style.opacity = k;
    });
  },
};

// --- drop：只有砸下来的东西才回弹：下落 11 帧 → 压扁 6% 3 帧 → 回弹 5 帧；冲击环 + 火花 + 接触帧震动 ---
KINDS.drop = {
  build(b, s) {
    if (s.heading) { b.head = inB(b); css(b.head, { whiteSpace: "nowrap" }); }
    b.card = inB(b, `<div style="width:880px;height:420px;border-radius:20px;background:${PAPER};color:${INK};display:flex;flex-direction:column;justify-content:center;padding-left:80px;box-sizing:border-box;box-shadow:0 30px 70px rgba(0,0,0,.6)"><div style="font-size:44px;color:${META};font-weight:600">${esc(s.kicker || "")}</div><div style="font-size:120px;font-weight:900;line-height:1.15;white-space:nowrap">${esc(s.text)}</div></div>`);
    b.ring = inB(b, `<div style="width:1100px;height:170px;border-radius:50%;border:5px solid ${ACC}"></div>`);
    b.sparks = inB(b, `<svg width="1200" height="400" viewBox="-600 -200 1200 400">${[...Array(8)].map((_, i) => { const a = (i / 8) * Math.PI * 2 + 0.3; return `<line x1="${Math.cos(a) * 470}" y1="${Math.sin(a) * 110}" x2="${Math.cos(a) * 560}" y2="${Math.sin(a) * 150}" stroke="${ACC_HL}" stroke-width="6" stroke-linecap="round"/>`; }).join("")}</svg>`);
  },
  render(t, b, s) {
    if (b.head) { const a = ee(t, b.tIn - 4 * F, TEXT_IN, null, 0, { dy: 0 }); b.head.innerHTML = kickerHTML(s.heading.kicker, esc(typeText(s.heading.text, t, b.tIn - 4 * F, 0.5))); hp(b.head, { x: 180, y: 150, ax: 0, ay: 0.5, o: a.o, blur: a.blur }); }
    const GY = 840, tDrop = time(s.drop_at, b.tIn); b.contact = tDrop + DROP_FALL * F;
    const fall = E.inCubic(prog(t, tDrop, DROP_FALL * F)), sq = (t - b.contact) / F;
    let syq = 1, sxq = 1, lift = 0;
    if (sq >= 0 && sq < SQUASH_F) { syq = 1 - SQUASH; sxq = 1 + SQUASH / 2; } else if (sq >= SQUASH_F) { const k = clamp((sq - SQUASH_F) / REBOUND_F); lift = -REBOUND_PX * Math.sin(Math.PI * k) * (1 - k * 0.3); }
    const y = t < b.contact ? lerp(460, GY, fall) : GY + lift;
    hp(b.card, { x: 960, y, ax: 0.5, ay: 1, sx: sxq, sy: syq, o: t >= tDrop ? clamp((t - tDrop) / (3 * F)) : 0, blur: t < b.contact ? 6 * (1 - fall) : 0 });
    const r = prog(t, b.contact, RING_F * F); hp(b.ring, { x: 960, y: GY, s: lerp(0.4, 1.3, E.outCubic(r)), o: r > 0 && r < 1 ? 1 - r : 0 });
    const k = prog(t, b.contact, SPARK_F * F); hp(b.sparks, { x: 960, y: GY - 10, s: lerp(0.9, 1.15, k), o: k > 0 && k < 1 ? 1 - k : 0 });
  },
};

// --- quote：金句大字逐字上浮；下一行进来时上一行糊着上飘退场；最后一行不退（结尾全景里留着论点） ---
KINDS.quote = {
  build(b, s) { b.ls = s.lines.map((ln, i) => { const d = inB(b); css(d, { fontWeight: 900, fontSize: (i ? 140 : 150) + "px", whiteSpace: "nowrap", lineHeight: "1" }); return { d, ln, acc: accentIdx(ln.text, ln.accent) }; }); },
  render(t, b, s) {
    b.ls.forEach((L, i) => {
      const t0 = time(L.ln.at, b.tIn), next = b.ls[i + 1] ? time(b.ls[i + 1].ln.at) : time(s.out);
      const x = next == null ? 0 : E.inCubic(prog(t, next - 0.05, OUT_F * F));
      const split = L.ln.accent_at ? time(L.ln.accent_at) : null, ai = L.acc[0] ?? 1e9;
      L.d.innerHTML = riseHTML(L.ln.text, t, (k) => (split != null && k >= ai ? split + (k - ai) * CHAR_STAGGER * F : t0 + k * CHAR_STAGGER * F), L.acc);
      hp(L.d, { x: 960, y: 460 - 50 * x, o: t >= t0 - F && (next == null || t < next + 0.3) ? 1 - x : 0, blur: 14 * x });
    });
  },
};

// ============================================================================
// 时间线：板的起飞 / 到位 / 离开
// ============================================================================
const BOARDS = [];
for (const [i, spec] of C.boards.entries()) {
  if (!KINDS[spec.kind]) throw new Error("没有这种板：" + spec.kind);
  const e = obj("", ""); css(e, { width: DESIGN_W + "px", height: DESIGN_H + "px" });
  const b = { i, spec, e, x: i * BOARD_GAP_X, y: BOARD_Y, z: BOARD_Z[i % 2], trans: i === 0 ? "start" : spec.transition || "fly" };
  b.tFly = time(spec.at, 0); b.nFly = clamp(spec.fly_frames || FLY_FRAMES, FLY_MIN, FLY_MAX);
  if (b.trans === "fly") { b.tArr = b.tFly + b.nFly * F; b.tIn = b.tFly + Math.round(b.nFly / 2) * F; }
  else if (b.trans === "dip") { b.tCut = b.tFly + (DIP_OUT + DIP_DARK) * F; b.tArr = b.tCut + DIP_IN * F; b.tIn = b.tCut; }
  else if (b.trans === "cut") { b.tCut = b.tFly; b.tArr = b.tFly; b.tIn = b.tFly; }
  else { b.tArr = b.tFly; b.tIn = time(spec.content_at, b.tFly + 0.1); }
  if (spec.content_at != null) b.tIn = time(spec.content_at);
  BOARDS.push(b);
}
const ENDING = C.ending ? { at: time(C.ending.at), tag: C.ending.tag } : null;
BOARDS.forEach((b, i) => { b.tLeave = i + 1 < BOARDS.length ? BOARDS[i + 1].tFly : ENDING ? ENDING.at : DURATION; });
for (const b of BOARDS) await KINDS[b.spec.kind].build(b, b.spec);
let endTag = null, endAcc = [];
if (ENDING && ENDING.tag) { endTag = el("div", "abs", hud); css(endTag, { fontWeight: 900, fontSize: "110px", whiteSpace: "nowrap", lineHeight: "1" }); endAcc = accentIdx(ENDING.tag.text, ENDING.tag.accent); }

// 相机关键帧 [x, y, z, 俯仰, 偏航, zoom]
const bc = (b, zoom = 1) => [b.x, b.y, b.z, BOARD_PITCH, 0, zoom];
const pushed = (b, t) => bc(b, Math.min(1 + PUSH_MAX, 1 + PUSH_PER_S * Math.max(0, t - b.tArr)));
const CAM = [[0, bc(BOARDS[0], START_ZOOM)]];
const FLIGHTS = [];
BOARDS.forEach((b, i) => {
  if (i === 0) return;
  const p = BOARDS[i - 1];
  if (b.trans === "fly") { CAM.push([b.tFly, pushed(p, b.tFly), E.linear], [b.tArr, bc(b, 1)]); FLIGHTS.push([b.tFly, b.nFly, FLIGHTS.length % 2 ? -1 : 1]); }
  else { CAM.push([b.tCut, pushed(p, b.tCut), E.linear], [b.tCut + 0.001, bc(b, 0.985), E.linear]); }
});
const LAST = BOARDS[BOARDS.length - 1];
let PANO = null;
if (ENDING) {
  // 结尾全景默认框住最后 4 块板（板多时全框进去每块不到画宽 5%，看不清）；ending.frame 可改成 "all" 或块数
  const nf = C.ending.frame === "all" ? BOARDS.length : clamp(C.ending.frame || END_FRAME_BOARDS, 1, BOARDS.length);
  const FIRST = BOARDS[BOARDS.length - nf], span = LAST.x - FIRST.x;
  PANO = [(LAST.x + FIRST.x) / 2, BOARD_Y + 200, (BOARD_Z[0] + BOARD_Z[1]) / 2, END_PITCH, 0, END_FILL * DESIGN_W / (span + DESIGN_W)];
  CAM.push([ENDING.at, pushed(LAST, ENDING.at), E.linear], [ENDING.at + END_PULL * F, PANO], [Math.max(DURATION, ENDING.at + END_PULL * F + F), [...PANO.slice(0, 5), PANO[5] * 0.97], E.linear]);
} else CAM.push([DURATION, pushed(LAST, DURATION), E.linear]);
function camAt(t) {
  const c = keys(t, CAM, E.inOutCubic);
  for (const [t0, n, sgn] of FLIGHTS) { const p = prog(t, t0, n * F); if (p > 0 && p < 1) { const k = Math.sin(Math.PI * p) ** 2; c[4] += ARC_YAW * sgn * k; c[1] -= ARC_LIFT * k; c[5] *= 1 - ARC_ZOOM * k; } }
  return c;
}
const camT = ([x, y, z, pitch, yaw, zoom]) => `translateZ(${PERSPECTIVE * (1 - 1 / zoom)}px) rotateX(${pitch}deg) rotateY(${yaw}deg) translate3d(${-x}px,${-y}px,${-z}px)`;

// 字幕：按标点断句；没给 captions 就从逐字时间自动断
const SUBS = C.captions ? C.captions.map((c) => ({ text: c.text, t0: time(c.t0), show1: time(c.t1) })) : (() => {
  const out = []; let cur = null;
  for (const c of CHARS) { if ("，。：？、！；,.?!;".includes(c.ch)) { if (cur) { out.push(cur); cur = null; } continue; } if (!cur) cur = { text: "", t0: c.t0 }; cur.text += c.ch; cur.t1 = c.t1; }
  if (cur) out.push(cur);
  out.forEach((s, i) => (s.show1 = i + 1 < out.length ? Math.min(out[i + 1].t0, s.t1 + 0.6) : s.t1 + 0.8));
  return out;
})();
const grain = document.getElementById("grain").getContext("2d"); const gimg = grain.createImageData(960, 540);
const DIPS = BOARDS.filter((b) => b.trans === "dip");

// ============================================================================
// 逐帧
// ============================================================================
window.sceneInfo = { duration: DURATION, fps: C.fps || 30, width: OUT_W, height: OUT_H, boards: BOARDS.map((b) => ({ kind: b.spec.kind, fly: +b.tFly.toFixed(3), arrive: +b.tArr.toFixed(3), leave: +b.tLeave.toFixed(3) })), ending: ENDING && ENDING.at };
window.renderAt = async function (t) {
  const c = camAt(t), c0 = camAt(t - F);
  world.style.transform = camT(c);
  // 方向性运动模糊：横 / 纵分开，按屏幕速度
  const zf = Math.abs(c[5] - c0[5]) * 900;
  const vx = Math.abs(c[0] - c0[0]) * c[5] + Math.abs(c[4] - c0[4]) * 14 + Math.abs(c[2] - c0[2]) * 0.15 + zf;
  const vy = Math.abs(c[1] - c0[1]) * c[5] + Math.abs(c[3] - c0[3]) * 14 + Math.abs(c[2] - c0[2]) * 0.15 + zf;
  let bx = clamp((vx - 2) / MB_GAIN, 0, MB_MAX), by = clamp((vy - 2) / MB_GAIN, 0, MB_MAX);
  let dip = 0; for (const d of DIPS) dip = Math.max(dip, t < d.tCut ? E.inCubic(prog(t, d.tFly, DIP_OUT * F)) : 1 - E.outQuart(prog(t, d.tCut, DIP_IN * F)));
  bx += dip * 18; by += dip * 18;
  mbg.setAttribute("stdDeviation", `${bx.toFixed(2)} ${by.toFixed(2)}`);
  let shake = 0; for (const b of BOARDS) if (b.contact != null) { const sh = (t - b.contact) / F; if (sh >= 0 && sh < SHAKE.length) shake = SHAKE[Math.floor(sh)]; }
  viewport.style.filter = `${bx + by > 0.1 ? "url(#mb) " : ""}brightness(${(1 - dip * 0.85).toFixed(3)})`;
  viewport.style.transform = `translateY(${shake}px)`;

  // 板
  const pano = ENDING && t > ENDING.at + 4 * F;
  let bgDim = 0;
  const inWindow = (b, i, tt) => tt >= (i === 0 ? -1 : b.tFly - 0.2) && tt <= (BOARDS[i + 1] ? BOARDS[i + 1].tArr + 1 : DURATION + 1);
  BOARDS.forEach((b, i) => {
    const vis = pano || inWindow(b, i, t);
    b.e.style.display = vis ? "block" : "none"; if (!vis) return;
    let o = 1;
    if (pano && b !== LAST) {   // 幽灵全景：其余板以 60% 出现，再依次点亮一下
      const fi = E.outCubic(prog(t, ENDING.at + 4 * F, 14 * F)), lit = Math.sin(Math.PI * prog(t, ENDING.at + (END_PULL + 2) * F + i * 3 * F, 10 * F));
      o = Math.min(1, (inWindow(b, i, ENDING.at) ? lerp(1, 0.6, fi) : 0.6 * fi) + 0.4 * lit);
    }
    place(b.e, { x: b.x, y: b.y, z: b.z, rx: -BOARD_PITCH, ry: clamp((c[0] - b.x) / BOARD_TILT_RANGE, -1, 1) * BOARD_TILT, o });
    KINDS[b.spec.kind].render(t, b, b.spec);
    if (b.bgDim) bgDim = Math.max(bgDim, b.bgDim);
  });
  // 地面：跟随镜头焦点按格距吸附；证据卡在场时压暗
  place(floor, { x: Math.round(c[0] / GRID) * GRID, y: FLOOR_Y + 2, z: Math.round(c[2] / GRID) * GRID - 2000, rx: 90, o: 1 - (1 - BG_DIM) * bgDim });

  // 来源条：跟当前板走
  const cur = [...BOARDS].reverse().find((b) => t >= b.tIn - 0.1) || BOARDS[0];
  const srcTxt = cur.spec.source ?? C.source ?? "";
  srcText.textContent = srcTxt; srcEl.style.opacity = srcTxt ? (1 - dip) * E.outCubic(prog(t, cur.tIn - 0.1, OUT_F * F)) : 0;
  if (endTag) { const a = ee(t, time(ENDING.tag.at, ENDING.at + 26 * F), 10, null, 0, { dy: 30 }); endTag.innerHTML = riseHTML(ENDING.tag.text, t, () => time(ENDING.tag.at, ENDING.at + 26 * F), endAcc); hp(endTag, { x: 960, y: 250 + a.dy, o: a.o, blur: a.blur }); }
  fadeEl.style.opacity = C.fade_out === false ? 0 : E.inCubic(prog(t, DURATION - 0.3, FADE_OUT_F * F));

  const s = SUBS.find((q) => t >= q.t0 - 0.05 && t < q.show1); subsEl.textContent = s ? s.text : "";
  const r = rng(Math.floor(t * 30) + 1); const d = gimg.data; for (let i = 0; i < d.length; i += 4) { const g = r() * 255; d[i] = d[i + 1] = d[i + 2] = g; d[i + 3] = 255; } grain.putImageData(gimg, 0, 0);

  // 视频素材：seek 到该帧再画到 canvas（等 seek 完才返回，截图才确定）
  await Promise.all(VIDEOS.map(async (m) => {
    if (m.b.e.style.display === "none") return;
    const vt = clamp(t - time(m.b.spec.card_at, m.b.tIn) + m.inPt, 0, Math.max(0, m.v.duration - 0.05));
    // 每帧都重新 seek（即使时间没变）：解码路径一致，乱序渲染才逐像素相同
    await new Promise((res) => { m.v.addEventListener("seeked", res, { once: true }); m.v.currentTime = vt; });
    m.cv.getContext("2d").drawImage(m.v, 0, 0, m.cv.width, m.cv.height);
  }));
};
await document.fonts.ready;
await window.renderAt(0);
window.ready = true;
