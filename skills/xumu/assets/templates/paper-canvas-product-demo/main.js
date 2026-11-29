// 纸面画布产品演示（paper-canvas-product-demo）模板引擎。
// 来源：序幕样片《序幕 27 秒讲解》v4.3（2026-11-29 验收）的渲染代码，题目相关的东西全部挪进 content.json。
// 画面只由 t 决定：window.renderAt(t) 每次按内容和时间从头算，不依赖上一帧，可以乱序、单帧、分段渲染。
// 用法：index.html?content=<content.json 的地址>（render.mjs 会替你拼好）。
import { clamp, lerp, prog, E, el, css } from "./lib.js";

// =====================================================================
// 1. 风格常量（风格本身，别为了新内容改；对应 style.json 字段见 README 第 4 节）
// =====================================================================
// spec.palette + spec.brief.material：纸面、墨色、占位条、连线、警示红、指示箭头、便签、叠字青
const PALETTE = {
  paper: "#F3F2ED", ink: "#11110E", ink2: "#65655E", bar: "#89867B", line: "#C2C0B5", link: "#535DB1",
  warn: "#D6543E", arrow: "#E20010", arrowEdge: "#8E000A", sticky: "#F1DE79", teal: "#2AFFDA", card: "#FCFFFF",
  giant: "#E0DDD4", selection: "#C9D5FF", cursor: "#3E56D6", tileIcon: "#9A988E",
};
// signature_moves[5]：每个角色一个固定色，全片不换。content.json 里只写颜色名
const ROLE_COLORS = { blue: "#3E56D6", green: "#59AA7A", red: "#D55744", ochre: "#AA7117", teal: "#26A1BB", purple: "#6641CF", warn: "#D6543E" };
// spec.fonts：思源黑体。没装时依次退到雅黑 / 苹方；emoji 用系统彩色表情字体
const FONT_STACK = '"Noto Sans SC", "Source Han Sans SC", "Source Han Sans CN", "Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", sans-serif';
const EMOJI_STACK = '"Segoe UI Emoji", "Apple Color Emoji", "Noto Color Emoji", sans-serif';
// brief.material：75 px 极淡网格 + 径向暗角；brief.camera：静止时 2 px/s 微漂；每个新论点切到一块空纸面
const PAPER = {
  grid: 75, gridLine: "rgba(90,88,70,.06)", gridW: 1.5, drift: 2, stageGap: 4200, flyDrop: 1000, slowZoom: 0.004,
  vignette: "radial-gradient(ellipse 72% 70% at 50% 47%, rgba(255,255,250,0) 0%, rgba(255,255,250,0) 45%, rgba(150,148,130,.10) 80%, rgba(120,118,100,.20) 100%)",
};
// brief.type：字号（px）
const TYPE = { subtitle: 75, subStroke: 5, subStrokeColor: "#222021", subTop: 888, query: 80, job: 30, ringTitle: 120, ringSub: 40, giant: 620, tag: 40, sticky: 40, label: 100, endTitle: 150, eyebrow: 32, logo: 60, logoTag: 34, logoLine: 26, watermark: 32 };
// brief.motion / brief.camera：帧数（30 fps 下量的）
const FR = {
  pop: 10,          // 出现类 ease-out 9–12 帧，前 2–3 帧带糊
  nodePop: 13,      // 圆形节点 +10% 单次回弹
  fly: 19,          // 纸面刚性平移 15–23 帧 in-out
  flyBlur: 22,      // 平移时的最大模糊 px（2 帧糊满，最后约 10 帧回焦）
  flyFocus: 10,
  cutBlur: [3, 7, 12, 18, 26], // MG → 录屏：MG 一侧逐帧糊 5 帧后 1 帧硬切
  ring: 26,         // 环线 26 帧 easeInOutQuad 顺时针画
  recPush: 43,      // 录屏对数尺度 sine in-out 推近 43–44 帧
  arrowMove: 23,    // 红箭头换目标 23 帧近匀速平移
  queryFpc: 2.4,    // 搜索框打字 2–2.6 帧/字
  titleFpc: 2.6,    // 结尾标题打字
  select: 8,        // 全选 8 帧
  label: 12,        // 斜体叠字入场
  lineStagger: 6,   // 曲线错 6 帧
};
const GIANT_LEAD = 2.1;      // 背景巨字比口播早约 2 秒淡入（signature_moves[6]）
const NODE_OVERSHOOT = 0.1;  // 圆形节点 +10%（forbidden：除此和数字收尾外不过冲）
const ARROW = { sway: 27, svgW: 250, svgH: 140, maxY: 850 };   // 红箭头 ±27 px、1 秒一摆；所有内容放在 y ≤ 860
const REC_WIN = { x: 86, y: 48, w: 1748, h: 912, radius: 16 }; // 录屏浮窗占宽约 91%、圆角投影；只露画面上方（字幕带下面不放东西）
const WALLPAPER = "radial-gradient(ellipse 60% 70% at 20% 30%, #9FB3B0 0%, rgba(159,179,176,0) 60%), radial-gradient(ellipse 70% 60% at 85% 75%, #7E9590 0%, rgba(126,149,144,0) 65%), linear-gradient(160deg, #C9D3CF 0%, #8EA29D 55%, #6F837F 100%)";
const LABEL_SKEW = -14;      // 斜体荧光青叠字
const TILE_POS = [[-720, -290], [-430, -370], [400, -350], [720, -230], [-760, 120], [740, 150]]; // 开场图标块的位置
const STAGE = 1920 / 2;

// 把常量写进 index.html 用的 CSS 变量
{
  const r = document.documentElement.style, set = (k, v) => r.setProperty(k, v);
  set("--paper", PALETTE.paper); set("--ink", PALETTE.ink); set("--bar", PALETTE.bar); set("--card", PALETTE.card); set("--sticky", PALETTE.sticky); set("--teal", PALETTE.teal);
  set("--font", FONT_STACK); set("--emoji", EMOJI_STACK); set("--vignette", PAPER.vignette); set("--wallpaper", WALLPAPER);
  set("--sub-size", TYPE.subtitle + "px"); set("--sub-stroke", TYPE.subStroke + "px"); set("--sub-stroke-color", TYPE.subStrokeColor); set("--sub-top", TYPE.subTop + "px");
  set("--tag-size", TYPE.tag + "px"); set("--sticky-size", TYPE.sticky + "px"); set("--wm-size", TYPE.watermark + "px");
}

// =====================================================================
// 2. 读内容
// =====================================================================
const CONTENT_URL = new URL(new URLSearchParams(location.search).get("content") || "example/content.json", location.href);
const content = await (await fetch(CONTENT_URL)).json();
const media = (p) => new URL(p, CONTENT_URL).href;      // 素材路径相对 content.json
const META = { fps: 30, size: [1920, 1080], ...(content.meta || {}) };
const FPS = META.fps, F = 1 / FPS;
const snap = (x) => Math.round(x * FPS) / FPS;
await document.fonts.ready;

// 时间写法：数字（秒），或口播锚点 "@词"、"@词#2"（第 2 次出现）、"@词:end"（词尾）、"@词-0.1"（再偏移秒数）
// 锚点查 content.words（逐字或逐词都行：cue.py 的逐字时间、Edge TTS WordBoundary 都能直接用）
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
const roleColor = (c) => ROLE_COLORS[c] || c || ROLE_COLORS.blue;

// =====================================================================
// 3. 元素工具（从样片原样搬过来）
// =====================================================================
const grid = document.getElementById("grid"), camEl = document.getElementById("cam"), paperV = document.getElementById("paperV");
const recV = document.getElementById("recV"), recCam = document.getElementById("recCam"), recImg = document.getElementById("recImg"), win = document.getElementById("win");
const fx = document.getElementById("fx"), subsEl = document.getElementById("subs"), wmEl = document.getElementById("wm"), badgeEl = document.getElementById("badge");
css(win, { left: REC_WIN.x + "px", top: REC_WIN.y + "px", width: REC_WIN.w + "px", height: REC_WIN.h + "px", borderRadius: REC_WIN.radius + "px" });
wmEl.textContent = content.watermark || "";

const inOutQuad = (k) => (k < 0.5 ? 2 * k * k : 1 - Math.pow(-2 * k + 2, 2) / 2);
const inOutSine = (k) => -(Math.cos(Math.PI * k) - 1) / 2;
function hp(e, { x, y, s = 1, sx = 1, sy = 1, o = 1, blur = 0, ax = 0.5, ay = 0.5, rz = 0, ry = 0, skew = 0 }) {
  e.style.left = x + "px"; e.style.top = y + "px";
  // 没有 Y 轴倾斜时不加 perspective：避免多出一个 3D 合成层（GPU 光栅化会让乱序渲染差 1 级像素）
  const p3 = Math.abs(ry) > 1e-4 ? `perspective(1600px) rotateY(${ry}deg) ` : "";
  e.style.transform = `translate(${-ax * 100}%,${-ay * 100}%) ${p3}rotate(${rz}deg) skewX(${skew}deg) scale(${s * sx},${s * sy})`;
  e.style.transformOrigin = `${ax * 100}% ${ay * 100}%`;
  e.style.opacity = o; e.style.filter = blur > 0.05 ? `blur(${blur}px)` : "none"; e.style.display = o <= 0.001 ? "none" : "block";
}
// 出现：ease-out、前 3 帧带糊、不过冲
function pop(t, tin, n = FR.pop, { tout = null, nout = 6, dy = 24 } = {}) {
  const k = E.outQuart(prog(t, tin, n * F)); const x = tout == null ? 0 : E.inCubic(prog(t, tout, nout * F));
  const b = clamp(1 - (t - tin) / (3 * F));
  return { o: Math.min(1, k * 1.6) * (1 - x), k, x, dy: dy * (1 - k), blur: t >= tin ? 6 * b : 0, s: lerp(0.8, 1, k) };
}
// 圆形节点：+10% 单次回弹
const backOnce = (k) => { if (k <= 0) return 0; if (k >= 1) return 1; const a = 0.55, top = 1 + NODE_OVERSHOOT; return k < a ? top * E.outCubic(k / a) : top - NODE_OVERSHOOT * inOutSine((k - a) / (1 - a)); };
const nodePop = (t, tin) => { const k = prog(t, tin, FR.nodePop * F); return { s: backOnce(k), o: k > 0 ? 1 : 0, blur: (1 - clamp(k * 4)) * 5, k }; };
const typed = (str, t, t0, fpc) => [...str].slice(0, Math.floor(clamp((t - t0) / (fpc * F), 0, [...str].length))).join("");
function drawGrid(cx, cy, s) {
  const g = PAPER.grid * s, ox = (STAGE - cx * s) % g, oy = (540 - cy * s) % g;
  grid.style.background = `repeating-linear-gradient(90deg, ${PAPER.gridLine} 0 ${PAPER.gridW}px, transparent ${PAPER.gridW}px ${g}px), repeating-linear-gradient(0deg, ${PAPER.gridLine} 0 ${PAPER.gridW}px, transparent ${PAPER.gridW}px ${g}px)`;
  grid.style.backgroundPosition = `${ox}px ${oy}px`;
}
const grp = (x, y) => { const g = el("div", "grp", camEl); css(g, { left: x + "px", top: y + "px" }); return g; };
const node = (parent, name, color, d) => el("div", "abs", parent, `<div class="node" style="width:${d}px;height:${d}px;background:${color};font-size:${[...name].length > 1 ? Math.round(d * 0.3) : Math.round(d * 0.4)}px">${name}</div>`);
const emojiEl = (parent, ch, size = 100) => { const e = el("div", "abs emoji", parent, ch); css(e, { fontSize: size + "px", lineHeight: 1 }); return e; };
const stickyEl = (parent, text, rot) => el("div", "abs", parent, `<div class="sticky" style="transform:rotate(${rot}deg)">${text}</div>`);
const ICONS = {
  doc: (c) => `<svg width="58" height="58" viewBox="0 0 58 58"><rect x="12" y="6" width="34" height="46" rx="5" fill="none" stroke="${c}" stroke-width="5"/><path d="M20 20h18M20 29h18M20 38h11" stroke="${c}" stroke-width="5" stroke-linecap="round"/></svg>`,
  film: (c) => `<svg width="58" height="58" viewBox="0 0 58 58"><rect x="7" y="12" width="44" height="34" rx="5" fill="none" stroke="${c}" stroke-width="5"/><path d="M7 21h44M7 37h44M17 12v9M29 12v9M41 12v9M17 37v9M29 37v9M41 37v9" stroke="${c}" stroke-width="4"/></svg>`,
  cut: (c) => `<svg width="58" height="58" viewBox="0 0 58 58"><circle cx="16" cy="42" r="8" fill="none" stroke="${c}" stroke-width="5"/><circle cx="42" cy="42" r="8" fill="none" stroke="${c}" stroke-width="5"/><path d="M21 36L44 8M37 36L14 8" stroke="${c}" stroke-width="5" stroke-linecap="round"/></svg>`,
  mic: (c) => `<svg width="58" height="58" viewBox="0 0 58 58"><rect x="21" y="6" width="16" height="30" rx="8" fill="none" stroke="${c}" stroke-width="5"/><path d="M13 28a16 16 0 0032 0M29 44v8" fill="none" stroke="${c}" stroke-width="5" stroke-linecap="round"/></svg>`,
  palette: (c) => `<svg width="58" height="58" viewBox="0 0 58 58"><path d="M29 7a22 22 0 100 44c4 0 5-3 3-6s0-7 5-7h6a8 8 0 008-8C51 17 41 7 29 7z" fill="none" stroke="${c}" stroke-width="5"/><circle cx="19" cy="24" r="3.5" fill="${c}"/><circle cx="29" cy="17" r="3.5" fill="${c}"/><circle cx="39" cy="22" r="3.5" fill="${c}"/></svg>`,
  clock: (c) => `<svg width="58" height="58" viewBox="0 0 58 58"><circle cx="29" cy="29" r="21" fill="none" stroke="${c}" stroke-width="5"/><path d="M29 17v13l9 6" fill="none" stroke="${c}" stroke-width="5" stroke-linecap="round"/></svg>`,
};

// =====================================================================
// 4. 段落：每段一种画面（search / ring / retype 是纸面 MG，rec 是录屏）
// =====================================================================
const SEGS = (content.segments || []).map((s) => ({ ...s, t0: snap(tm(s.t0)) }));
if (!SEGS.length) throw new Error("content.json 里没有 segments");
SEGS.forEach((s, i) => {
  const dflt = i + 1 < SEGS.length ? SEGS[i + 1].t0 : META.duration != null ? tm(META.duration) : null;
  const v = tm(s.t1, dflt); if (v == null) throw new Error("最后一段要写 t1，或者在 meta 里写 duration");
  s.t1 = snap(v); s.index = i;
});
const DURATION = META.duration != null ? snap(tm(META.duration)) : SEGS[SEGS.length - 1].t1;
const isMG = (s) => s && s.type !== "rec";
let stageNo = 0;

// ---------- search：搜索框打关键词 → 下摇到“几个角色压在一个人身上” ----------
function buildSearch(s) {
  const ox = stageNo++ * PAPER.stageGap, root = grp(ox, 0), A = el("div", "grp", root), B = el("div", "grp", root); css(B, { top: PAPER.flyDrop + "px" });
  const tiles = (s.tiles || []).slice(0, TILE_POS.length).map((d, i) => {
    const icon = typeof d === "string" ? d : d.icon, color = roleColor(typeof d === "string" ? Object.keys(ROLE_COLORS)[i % 4] : d.color);
    return { e: el("div", "abs", A, `<div class="tile">${(ICONS[icon] || ICONS.doc)(color)}</div>`), x: TILE_POS[i][0], y: TILE_POS[i][1], i };
  });
  const search = el("div", "abs", A, `<div class="card" style="width:1000px;height:150px;border-radius:18px;display:flex;align-items:center;padding:0 46px;box-sizing:border-box;gap:30px">
    <svg width="56" height="56" viewBox="0 0 56 56"><circle cx="24" cy="24" r="16" fill="none" stroke="${PALETTE.tileIcon}" stroke-width="6"/><path d="M36 36l12 12" stroke="${PALETTE.tileIcon}" stroke-width="6" stroke-linecap="round"/></svg>
    <span class="q" style="font-size:${TYPE.query}px;font-weight:800;letter-spacing:2px;white-space:nowrap"></span><span class="cur" style="display:inline-block;width:6px;height:${TYPE.query + 4}px;background:${PALETTE.cursor};margin-left:-26px"></span></div>`);
  const qEl = search.querySelector(".q");
  const fly = s.roles && s.roles.length ? tm(s.fly_at, s.t0 + 1.6) : null;
  const roles = (s.roles || []).map((r, i, arr) => {
    const n = arr.length, u = n === 1 ? 0.5 : i / (n - 1), x = n === 1 ? 0 : lerp(-560, 560, u), y = -210 - 120 * (1 - Math.abs(2 * u - 1));
    const color = roleColor(r.color), mid = Math.abs(x) < 1;
    return { x, y, color, mid, at: tm(r.at), n: node(B, r.name, color, 130),
      job: (r.jobs || []).length ? el("div", "abs", B, `<div class="card" style="padding:14px 20px;border-radius:12px;display:flex;flex-direction:column;gap:6px;font-size:${TYPE.job}px;font-weight:800;white-space:nowrap;color:${color}">${r.jobs.map((j) => `<span>${j}</span>`).join("")}</div>`) : null };
  });
  // 连线和环线用内联 SVG 而不是 canvas：canvas 会变成合成层，连带周围元素的光栅缩放随历史帧变化，乱序渲染就不再逐像素一致
  const lines = el("div", "abs", B, `<svg width="1600" height="900" viewBox="0 0 1600 900" style="display:block;overflow:visible">${roles.map((d) => `<line stroke="${d.color}" stroke-width="7" stroke-dasharray="2 16" stroke-linecap="round" style="display:none"/>`).join("")}</svg>`);
  const lineEls = lines.querySelectorAll("line");
  const center = s.center ? { at: tm(s.center.at), e: el("div", "abs", B, `<div class="node" style="width:170px;height:170px;background:${roleColor(s.center.color)};font-size:62px">${s.center.name}</div>`) } : null;
  const emo = s.emoji ? { at: tm(s.emoji.at), e: emojiEl(B, s.emoji.char, 110) } : null;
  const stk = s.sticky ? { at: tm(s.sticky.at), e: stickyEl(B, s.sticky.text, -3) } : null;
  const typeAt = tm(s.type_at, s.t0 + 0.1);
  s.cam = (t) => {
    const lt = t - s.t0;
    if (fly == null) return { x: ox + PAPER.drift * lt, y: 0, s: 1 };
    const k = inOutQuad(prog(t, fly, FR.fly * F));
    return { x: ox + lerp(PAPER.drift * lt, PAPER.drift * Math.max(0, t - fly - FR.fly * F), k), y: lerp(0, PAPER.flyDrop, k), s: 1 + PAPER.slowZoom * Math.max(0, t - fly - 0.7) };
  };
  s.flyAt = fly;
  s.render = (t) => {
    const lt = t - s.t0;
    A.style.display = fly == null || t < fly + 1 ? "block" : "none"; B.style.display = fly != null && t > fly - 0.1 ? "block" : "none";
    tiles.forEach((d) => { const a = pop(t, s.t0 + 0.35 + d.i * 2 * F, 11); const fl = Math.sin((lt * 0.9 + d.i) * 1.3) * 9; hp(d.e, { x: d.x + (d.i % 2 ? 2 : -2) * lt, y: d.y + a.dy + fl, s: a.s, o: a.o, blur: a.blur, rz: (d.i % 3 - 1) * 4 }); });
    const sp = pop(t, s.t0 - 0.25, FR.pop, { dy: 30 }); hp(search, { x: 0, y: sp.dy, o: sp.o, blur: sp.blur, ry: -4 * (1 - sp.k) });
    qEl.textContent = typed(s.query || "", t, typeAt, FR.queryFpc);
    if (fly == null) return;
    const mePos = { x: 0, y: 110 };
    hp(lines, { x: 0, y: 0 });
    roles.forEach((d, i) => {
      const k = prog(t, d.at, FR.nodePop * F);   // 下摇后先以 27% 淡色占位，按口播逐个点亮
      hp(d.n, { x: d.x, y: d.y, s: k > 0 ? backOnce(k) : 1, o: k > 0 ? 1 : t > fly + 0.35 ? 0.27 : 0, blur: k > 0 ? (1 - clamp(k * 4)) * 5 : 0 });
      if (d.job) { const j = pop(t, d.at + 4 * F, 11, { dy: 16 }); hp(d.job, { x: d.x + (d.mid ? 170 : 0), y: d.y + (d.mid ? 0 : 140) + j.dy, ax: d.mid ? 0 : 0.5, ay: d.mid ? 0.5 : 0, o: j.o, blur: j.blur, ry: d.x < -1 ? 5 : d.x > 1 ? -5 : 0 }); }
      if (center) {   // 每个角色的活压向中心：虚线 6 帧错峰描绘
        const lk = E.inOutCubic(prog(t, center.at + 3 * F + i * FR.lineStagger * F, 14 * F));
        const L = lineEls[i]; L.style.display = lk > 0 ? "inline" : "none";
        if (lk > 0) { const OX = 800, OY = 450, a = { x: d.x, y: d.y + 70 }, b = mePos;
          L.setAttribute("x1", a.x + OX); L.setAttribute("y1", a.y + OY); L.setAttribute("x2", lerp(a.x, b.x, lk) + OX); L.setAttribute("y2", lerp(a.y, b.y - 90, lk) + OY); }
      }
    });
    if (center) { const m = nodePop(t, center.at); hp(center.e, { x: mePos.x, y: mePos.y, s: m.s, o: m.o, blur: m.blur }); }
    if (emo) { const m = prog(t, emo.at, 12 * F); hp(emo.e, { x: 175, y: 205, s: backOnce(m), o: m > 0 ? 1 : 0, blur: (1 - clamp(m * 4)) * 5 }); }
    if (stk) { const st = pop(t, stk.at, FR.pop, { dy: 14 }); hp(stk.e, { x: -560, y: 250 + st.dy, o: st.o, blur: st.blur }); }
  };
  s.root = root;
}

// ---------- ring：空纸面 → 背景巨字 → 环线顺时针画 → 角色节点挂在环上 ----------
function buildRing(s) {
  const ox = stageNo++ * PAPER.stageGap, root = grp(ox, 0);
  const RC = { x: 0, y: -70 }, R = s.radius || 270;
  const giant = s.giant ? { at: tm(s.giant.at), e: el("div", "abs", root, `<div style="font-size:${TYPE.giant}px;font-weight:900;color:${PALETTE.giant};letter-spacing:-10px;line-height:1;white-space:nowrap">${s.giant.text}</div>`) } : null;
  const ring = el("div", "abs", root, `<svg width="900" height="900" viewBox="0 0 900 900" style="display:block"><circle cx="450" cy="450" r="${R}" fill="none" stroke="${PALETTE.link}" stroke-width="9" stroke-linecap="round" transform="rotate(-90 450 450)"/></svg>`);
  const arc = ring.querySelector("circle"), CIRC = 2 * Math.PI * R;
  const title = el("div", "abs", root, `<div style="text-align:center;white-space:nowrap"><div style="font-size:${TYPE.ringTitle}px;font-weight:900;line-height:1;letter-spacing:4px">${s.title || ""}</div>${s.subtitle ? `<div style="margin-top:22px;font-size:${TYPE.ringSub}px;font-weight:800;color:${PALETTE.ink2}">${s.subtitle}</div>` : ""}</div>`);
  const nodes = (s.nodes || []).map((n) => {
    const deg = n.deg ?? 0, p = { x: RC.x + R * Math.sin((deg * Math.PI) / 180), y: RC.y - R * Math.cos((deg * Math.PI) / 180) };
    const left = p.x < RC.x - 1;
    const tags = (n.tags || []).map((g, j, arr) => ({ at: tm(g.at, tm(n.at) + 0.3 + j * 0.25), x: left ? p.x - 100 : p.x + 90, y: p.y + (arr.length > 1 ? 9 : 0) + (j - (arr.length - 1) / 2) * 98, ax: left ? 1 : 0,
      e: el("div", "abs", root, `<div class="tag" style="border-color:${roleColor(g.color || n.color)}"><i style="background:${roleColor(g.color || n.color)}"></i>${g.text}</div>`) }));
    return { p, at: tm(n.at), e: node(root, n.name, roleColor(n.color), n.size || 124), tags };
  });
  const stk = s.sticky ? { at: tm(s.sticky.at), e: stickyEl(root, s.sticky.text, -2) } : null;
  const emo = s.emoji ? { at: tm(s.emoji.at), node: s.emoji.node ?? nodes.length - 1, e: emojiEl(root, s.emoji.char) } : null;
  s.cam = (t) => ({ x: ox + PAPER.drift * (t - s.t0), y: 0, s: 1 });
  s.render = (t) => {
    if (giant) { const g = E.outCubic(prog(t, Math.max(s.t0 + 3 * F, giant.at - GIANT_LEAD), 8 * F)); hp(giant.e, { x: 0, y: -40, o: g, blur: (1 - g) * 8 }); }
    const ti = prog(t, s.t0 + 4 * F, 6 * F); hp(title, { x: RC.x, y: RC.y, o: ti, blur: (1 - ti) * 10 });
    const rk = inOutQuad(prog(t, s.t0 + 5 * F, FR.ring * F));
    arc.style.display = rk > 0 ? "inline" : "none"; arc.setAttribute("stroke-dasharray", `${(rk * CIRC).toFixed(2)} ${CIRC.toFixed(2)}`);
    hp(ring, { x: RC.x, y: RC.y, o: 1 });
    nodes.forEach((n) => {
      const m = nodePop(t, n.at); hp(n.e, { x: n.p.x, y: n.p.y, s: m.s, o: m.o, blur: m.blur });
      n.tags.forEach((g) => { const a = pop(t, g.at, FR.pop, { dy: 14 }); hp(g.e, { x: g.x, y: g.y + a.dy, ax: g.ax, o: a.o, blur: a.blur }); });
    });
    if (stk) { const a = pop(t, stk.at, FR.pop, { dy: 14 }); hp(stk.e, { x: -640, y: 230 + a.dy, o: a.o, blur: a.blur }); }
    if (emo && nodes[emo.node]) { const p = nodes[emo.node].p, m = prog(t, emo.at, 12 * F); hp(emo.e, { x: p.x + 140, y: p.y - 20, s: backOnce(m), o: m > 0 ? 1 : 0, blur: (1 - clamp(m * 4)) * 5 }); }
  };
  s.root = root;
}

// ---------- retype：结尾打字标题 → 全选 8 帧 → 一次删掉 → 换协作者重打 → 落版 ----------
function buildRetype(s) {
  const ox = stageNo++ * PAPER.stageGap, root = grp(ox, 0);
  const eyebrow = el("div", "abs", root, `<div style="font-size:${TYPE.eyebrow}px;font-weight:700;color:${PALETTE.ink2};white-space:nowrap">${s.eyebrow || ""}</div>`);
  const title = el("div", "abs", root, `<div style="position:relative;font-size:${TYPE.endTitle}px;font-weight:900;line-height:1.15;white-space:nowrap"><span class="sel" style="position:absolute;top:6%;bottom:2%;right:0;background:${PALETTE.selection};border-radius:6px"></span><span class="tx" style="position:relative"></span><span class="cur" style="position:relative;display:inline-block;width:8px;height:${TYPE.endTitle}px;vertical-align:-18px;margin-left:6px"></span><span class="who" style="position:absolute;bottom:-46px;padding:4px 14px;border-radius:8px;color:#fff;font-size:28px;font-weight:800;white-space:nowrap"></span></div>`);
  const tx = title.querySelector(".tx"), sel = title.querySelector(".sel"), cur = title.querySelector(".cur"), who = title.querySelector(".who");
  const first = s.first || { text: "" }, second = s.second || null;
  const tFirst = tm(first.at, s.t0 + 0.2), tSel = second ? tm(s.select_at, tFirst + [...first.text].length * FR.titleFpc * F + 0.6) : Infinity, tSecond = second ? tm(second.at, tSel + 9 * F) : Infinity;
  const stk = s.sticky ? { at: tm(s.sticky.at, s.t0 + F), e: stickyEl(root, s.sticky.text, -3) } : null;
  const emo = s.emoji ? { at: tm(s.emoji.at, tSecond + 0.4), e: emojiEl(root, s.emoji.char) } : null;
  const logo = s.logo ? { at: tm(s.logo.at), e: el("div", "abs", root, `<div style="white-space:nowrap"><div style="font-size:${TYPE.logo}px;font-weight:900">${s.logo.title || ""} <span style="font-size:${TYPE.logoTag}px;font-weight:700;color:${PALETTE.ink2}">${s.logo.tag || ""}</span></div>${s.logo.line ? `<div style="margin-top:14px;font-size:${TYPE.logoLine}px;font-weight:700;color:${PALETTE.ink2}">${s.logo.line}</div>` : ""}</div>`) } : null;
  s.cam = (t) => ({ x: ox + PAPER.drift * (t - s.t0), y: 0, s: 1 });
  s.render = (t) => {
    const eb = pop(t, s.t0 + 3 * F, 9, { dy: 10 }); hp(eyebrow, { x: -470, y: -170 + eb.dy, ax: 0, o: eb.o, blur: eb.blur });
    const sk = clamp((t - tSel) / (FR.select * F)), cleared = t >= tSel + (FR.select + 1) * F;
    tx.textContent = cleared ? typed(second.text, t, tSecond, FR.titleFpc) : typed(first.text, t, tFirst, FR.titleFpc);
    sel.style.left = !cleared && t >= tSel ? `${(1 - sk) * 100}%` : "100%"; sel.style.opacity = !cleared && t >= tSel ? 1 : 0;
    const by = cleared ? second : first, c = roleColor(by.color || "ochre");
    cur.style.background = c; who.style.background = c; who.textContent = by.by || ""; who.style.display = by.by ? "block" : "none"; who.style.left = "calc(100% - 4px)";
    cur.style.opacity = t < tFirst ? (Math.floor(t * 2) % 2 ? 0 : 1) : 1;
    hp(title, { x: -470, y: -40, ax: 0, o: 1 });
    if (stk) { const a = pop(t, stk.at, FR.pop, { dy: 14 }); hp(stk.e, { x: 470, y: -230 + a.dy, o: a.o, blur: a.blur }); }
    if (emo) { const m = prog(t, emo.at, 12 * F); hp(emo.e, { x: 300, y: 70, s: backOnce(m), o: m > 0 ? 1 : 0, blur: (1 - clamp(m * 4)) * 5 }); }
    if (logo) { const a = pop(t, logo.at, 11, { dy: 20 }); hp(logo.e, { x: -470, y: 210 + a.dy, ax: 0, ay: 0, o: a.o, blur: a.blur }); }
  };
  s.root = root;
}

// ---------- rec：浮在壁纸上的录屏 / 截图，对数推近 + 红箭头 + 斜体荧光青叠字 ----------
const arrow = el("div", "abs", fx, `<svg width="${ARROW.svgW}" height="${ARROW.svgH}" viewBox="0 0 250 140"><path d="M8 70 L96 8 L96 44 L238 44 Q246 44 246 52 L246 88 Q246 96 238 96 L96 96 L96 132 Z" fill="${PALETTE.arrow}" stroke="${PALETTE.arrowEdge}" stroke-width="5" stroke-linejoin="round"/></svg>`);
const FULL = { x: STAGE, y: 539.5, s: 1 };
const seg = (t, a, b, t0, n) => { const k = inOutSine(prog(t, t0, n * F)); return { x: lerp(a.x, b.x, k), y: lerp(a.y, b.y, k), s: Math.exp(lerp(Math.log(a.s), Math.log(b.s), k)) }; };
const recXform = (c) => ({ k: c.s, tx: STAGE - c.x * c.s, ty: 540 - c.y * c.s });
// 红箭头：1 帧硬上，只朝远离目标一侧 1 s 一摆；dir = right（尖朝右，放在目标左边）/ left / up
function pointAt(t, tA, p, dir = "right", sc = 1) {
  const sway = (ARROW.sway + ARROW.sway * Math.sin(2 * Math.PI * (t - tA))) * sc, svg = arrow.firstChild;
  if (dir === "left") { svg.style.transform = "none"; hp(arrow, { x: p.x + 10 + sway, y: Math.min(p.y, ARROW.maxY), ax: 0, ay: 0.5, o: 1, s: sc }); }
  else if (dir === "right") { svg.style.transform = "scaleX(-1)"; hp(arrow, { x: p.x - 10 - sway, y: Math.min(p.y, ARROW.maxY), ax: 1, ay: 0.5, o: 1, s: sc }); }
  else { svg.style.transform = "rotate(90deg)"; hp(arrow, { x: p.x, y: p.y + (10 + 117) * sc + sway, ax: 0.5, ay: 0.5, o: 1, s: sc }); }
}
const ALL_LABELS = [];
async function buildRec(s) {
  const slot = s.slot || {};
  const take = slot.take ? await (await fetch(media(slot.take))).json() : { marks: [], probes: {} };
  const vp = slot.viewport || take.css_viewport || [1280, 720];
  const WK = REC_WIN.w / vp[0];                         // 页面坐标 → 窗口坐标
  const imgH = Math.round(REC_WIN.w * vp[1] / vp[0]);
  const fps = slot.fps || take.fps || FPS, count = slot.count || take.frames || 1, start = slot.start_number ?? 0;
  const rects = { ...(take.probes || {}) };
  for (const [k, v] of Object.entries(slot.rects || {})) rects[k] = Array.isArray(v) ? { x: v[0], y: v[1], w: v[2], h: v[3] } : v;
  const mark = (v) => {
    if (typeof v === "number") return v;
    const m = /^mark:([^+-]+)([+-]\d*\.?\d+)?$/.exec(v); if (!m) return tm(v);
    const mk = (take.marks || []).find((q) => q.name === m[1]); if (!mk) throw new Error("take.json 里没有标记点：" + m[1]);
    return mk.t + Number(m[2] || 0);
  };
  // 时间映射：[[成片时间, 素材时间], ...] 中间线性；不写就从素材 0 秒起实时播放
  const map = (s.map || [[s.t0, 0], [s.t1, s.t1 - s.t0]]).map(([a, b]) => [tm(a), mark(b)]);
  const mapT = (t) => { if (t <= map[0][0]) return map[0][1]; for (let i = 0; i < map.length - 1; i++) if (t <= map[i + 1][0]) return lerp(map[i][1], map[i + 1][1], (t - map[i][0]) / (map[i + 1][0] - map[i][0])); return map[map.length - 1][1]; };
  const pad = (n) => (slot.frames || "").replace(/%0(\d)d/, (_, w) => String(n).padStart(+w, "0"));
  const srcAt = (t) => slot.kind === "real_screenshot" || slot.src ? media(slot.src) : media(pad(start + clamp(Math.round(mapT(t) * fps), 0, count - 1)));
  const pg = (cx, cy) => ({ x: REC_WIN.x + cx * WK, y: REC_WIN.y + cy * WK });
  const focusOf = (f) => {
    if (f === "full" || f == null) return FULL;
    let cx = f.x, cy = f.y;
    if (f.rect) { const r = rects[f.rect]; if (!r) throw new Error("没有这个矩形：" + f.rect); cx = r.x + r.w / 2; cy = r.y + r.h / 2; }
    return { ...pg(cx + (f.dx || 0), cy + (f.dy || 0)), s: f.s || 2.2 };
  };
  const cams = (s.camera || []).map((c) => ({ at: tm(c.at), to: focusOf(c.to), n: c.frames || FR.recPush }));
  const camAt = (t) => { let cur = FULL; for (const c of cams) { if (t < c.at) break; const v = seg(t, cur, c.to, c.at, c.n); if (t < c.at + c.n * F) return v; cur = c.to; } return cur; };
  const toScreen = (c, p) => { const q = pg(p.x, p.y), r = recXform(c); return { x: q.x * r.k + r.tx, y: q.y * r.k + r.ty }; };
  const edge = (tg, dir) => {
    if (tg.point) return { x: tg.point[0], y: tg.point[1] };
    const r = rects[tg.rect]; if (!r) throw new Error("没有这个矩形：" + tg.rect);
    if (dir === "left") return { x: r.x + r.w + 2, y: r.y + r.h / 2 };
    if (dir === "up") return { x: r.x + r.w / 2, y: r.y + r.h };
    return { x: r.x - 2, y: r.y + r.h / 2 };
  };
  const arrows = (s.arrows || []).map((a) => ({ at: tm(a.at), until: tm(a.until, s.t1), dir: a.dir || "right", sc: a.scale || 1, tg: a.target,
    mv: a.move ? { at: tm(a.move.at), tg: a.move.target, dir: a.move.dir || a.dir || "right" } : null }));
  const labels = (s.labels || []).map((l) => { const e = el("div", "abs it", fx, l.text); e.style.fontSize = (l.size || TYPE.label) + "px"; ALL_LABELS.push(e);
    return { e, at: tm(l.at), until: l.until == null ? null : tm(l.until), x: l.x ?? 1350, y: l.y ?? 300 }; });
  s.render = async (t) => {
    const src = srcAt(t);
    if (recImg.dataset.src !== src) { recImg.src = src; recImg.dataset.src = src; await recImg.decode(); }
    css(recImg, { width: REC_WIN.w + "px", height: imgH + "px" });
    const c = camAt(t), x = recXform(c);
    recCam.style.transform = `translate(${x.tx}px,${x.ty}px) scale(${x.k})`;
    badgeEl.textContent = slot.badge || ""; badgeEl.style.display = slot.badge ? "block" : "none";
    for (const a of arrows) {
      if (t < a.at || t >= a.until) continue;
      const pa = toScreen(c, edge(a.tg, a.dir));
      if (!a.mv || t < a.mv.at) { pointAt(t, a.at, pa, a.dir, a.sc); continue; }
      const pb = toScreen(c, edge(a.mv.tg, a.mv.dir)), mk = clamp((t - a.mv.at) / (FR.arrowMove * F));
      pointAt(t, a.at, { x: lerp(pa.x, pb.x, mk), y: lerp(pa.y, pb.y, mk) }, mk < 0.5 ? a.dir : a.mv.dir, a.sc);
    }
    for (const l of labels) { const a = pop(t, l.at, FR.label, l.until == null ? {} : { tout: l.until, nout: 4 }); hp(l.e, { x: l.x, y: l.y + a.dy, o: t >= l.at ? a.o : 0, blur: a.blur, skew: LABEL_SKEW }); }
  };
  s.share = s.t1 - s.t0;
}

for (const s of SEGS) {
  if (s.type === "search") buildSearch(s);
  else if (s.type === "ring") buildRing(s);
  else if (s.type === "retype") buildRetype(s);
  else if (s.type === "rec") await buildRec(s);
  else throw new Error("不认识的段落类型：" + s.type);
}

// =====================================================================
// 5. 字幕：一条一句（≤ 10 字），下一句隔得近就撑到下一句前
// =====================================================================
const SUBS = (content.captions || []).map((c) => ({ text: c.text, t0: tm(c.t0), t1: tm(c.t1) }));
SUBS.forEach((s, i) => { const n = SUBS[i + 1]; s.show1 = n && n.t0 - s.t1 < 0.6 ? n.t0 - 0.03 : s.t1 + 0.25; });

const recFrames = SEGS.filter((s) => s.type === "rec").reduce((a, s) => a + (s.t1 - s.t0), 0);
window.sceneInfo = { duration: DURATION, fps: FPS, size: META.size, recShare: +(recFrames / DURATION).toFixed(3),
  segments: SEGS.map((s) => ({ type: s.type, t0: s.t0, t1: s.t1 })), subs: SUBS.map((s) => s.text) };

// =====================================================================
// 6. 每帧
// =====================================================================
window.renderAt = async (t) => {
  // 每帧先把整页摘掉再挂回：丢掉 Chrome 上一帧留下的合成层和光栅缓存（不然半透明过的元素文字边缘会差 1 级，乱序渲染不逐像素一致）
  document.body.style.display = "none"; void document.body.offsetHeight;
  try { await draw(t); } finally { document.body.style.display = ""; }
};
async function draw(t) {
  const fi = Math.round(t * FPS);
  const s = SEGS.find((q) => fi >= Math.round(q.t0 * FPS) && fi < Math.round(q.t1 * FPS)) || SEGS[SEGS.length - 1];
  const inRec = s && s.type === "rec";
  wmEl.style.display = inRec ? "none" : "block";
  paperV.style.display = inRec ? "none" : "block"; recV.style.display = inRec ? "block" : "none"; fx.style.display = inRec ? "block" : "none";
  badgeEl.style.display = "none"; arrow.style.display = "none"; ALL_LABELS.forEach((e) => (e.style.display = "none"));
  SEGS.forEach((q) => q.root && (q.root.style.display = q === s ? "block" : "none"));
  if (!s) return;
  if (!inRec) {
    const c = s.cam(t);
    // 纸面平移的速度模糊：2 帧糊满、最后约 10 帧回焦
    const fb = (t0) => { if (t0 == null) return 0; const i = (t - t0) / F, n = FR.fly; return i > 0 && i < n ? FR.flyBlur * clamp(i / 2) * Math.pow(clamp((n - i) / FR.flyFocus), 1.5) : 0; };
    let blur = fb(s.flyAt);
    // 糊化后硬切：下一段是录屏时，MG 一侧切前 5 帧逐帧加重
    const next = SEGS[s.index + 1];
    if (next && next.type === "rec") { const bk = fi - (Math.round(next.t0 * FPS) - FR.cutBlur.length); if (bk >= 0 && bk < FR.cutBlur.length) blur = Math.max(blur, FR.cutBlur[bk]); }
    camEl.style.transform = `translate(${STAGE - c.x * c.s}px,${540 - c.y * c.s}px) scale(${c.s})`;
    camEl.style.filter = blur > 0.1 ? `blur(${blur.toFixed(2)}px)` : "none";
    grid.style.filter = blur > 0.1 ? `blur(${(blur * 0.6).toFixed(2)}px)` : "none";
    drawGrid(c.x, c.y, c.s);
    s.render(t);
  } else await s.render(t);
  const sub = SUBS.find((q) => t >= q.t0 - 0.03 && t < q.show1); subsEl.textContent = sub ? sub.text : "";
};
await window.renderAt(0);
window.ready = true;
