// 暗场聚光录屏教程（dark-stage-screencast）模板引擎（来自样片 v3）。
// 画面只由时间 t 决定：window.renderAt(t) 每次从头算，可以乱序、重复调用。
// 内容全部在 content.json（?content=相对路径，默认 content.json）；风格全部在下面的常量里（按 style.json 字段分组）。

// ---------------------------------------------------------------- 风格常量（spec）
const FPS = 30, F = 1 / FPS;
const PAL = { bg: "#050505", warm: "#2B190C", orange: "#F88000", orangeLight: "#FFB35C", paper: "#F2F1EE", glass: "#18181A", grey: "#8A8A8A" };
const CARD = { radius: 16, inFrames: 11, outFrames: 6, blurIn: 14, tiltDeg: 7, slowPush: 0.015 };            // 卡片入 9–13 帧、出 5–6 帧、慢推 1–3%/s
const BOX = { frames: 7, stroke: 4.5, dash: 15, gap: 9, radius: 12, pad: 10 };                                 // 虚线框 7 帧顺时针
const BAR = { frames: 16, padX: 6, padY: 3 };                                                                  // 实心橙条 16 帧匀速
const PILE = { cardFrames: 12, every: 8, rot0: -30 };                                                          // 卡片堆叠：8 帧一张，旋转递减
const NUM = { countFrames: 10, rollFrames: 26, unitFrames: 2, flashFrames: 6, outFrames: 6, size: 230 };      // 大数字
const CHAP = { bgFrames: 5, barFrames: 3, divDelay: 2, titleDelay: 3, perChar: 1.8, outFrames: 4 };           // 章节卡
const TV = { ripple: 5, rgb: 2, white: 2, collapse: 4 };                                                      // 片尾关机 13 帧

// ---------------------------------------------------------------- 小工具
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const lerp = (a, b, k) => a + (b - a) * k;
const prog = (t, a, b) => (b <= a ? (t >= a ? 1 : 0) : clamp((t - a) / (b - a)));
const E = {
  out: (x) => 1 - Math.pow(1 - x, 3),
  in: (x) => x * x * x,
  inOut: (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2),
  quadIn: (x) => x * x,
  lin: (x) => x,
};
const el = (tag, cls, parent) => { const e = document.createElement(tag); if (cls) e.className = cls; if (parent) parent.appendChild(e); return e; };
const $ = (id) => document.getElementById(id);

// ---------------------------------------------------------------- 内容
const qs = new URLSearchParams(location.search);
const CONTENT = qs.get("content") || "example/content.json";
const BASE = CONTENT.includes("/") ? CONTENT.slice(0, CONTENT.lastIndexOf("/") + 1) : "";
const C = await (await fetch(CONTENT)).json();
const OUT_W = C.width || 1920, OUT_H = C.height || 1080, DURATION = C.duration;
const vp = $("viewport"); vp.style.transform = `scale(${OUT_W / 1920})`;
const CUE = C.cue_file ? await (await fetch(BASE + C.cue_file)).json() : { chars: [], lines: [] };
const CHARS = CUE.chars || [];
const CSTR = CHARS.map((c) => c.ch).join("");

// 时间：数字，或 "@词"、"@词#2"、"@词+0.2"、"@词>end-0.1"
function time(v) {
  if (typeof v === "number") return v;
  const m = /^@(.+?)(?:#(\d+))?(>end)?([+-][\d.]+)?$/.exec(String(v).replace(/\s/g, ""));
  if (!m) throw new Error("时间写法不认识：" + v);
  let i = -1;
  for (let k = 0; k < Number(m[2] || 1); k++) i = CSTR.indexOf(m[1], i + 1);
  if (i < 0) throw new Error("口播里找不到：" + m[1]);
  const t = m[3] ? CHARS[i + m[1].length - 1].t1 : CHARS[i].t0;
  return t + Number(m[4] || 0);
}

// ---------------------------------------------------------------- 素材
const world = $("world");
const MATS = {};
async function loadMat(id, spec) {
  const src = BASE + spec.path;
  if (/\.(mp4|webm)$/i.test(spec.path)) {
    const v = document.createElement("video");
    v.src = src; v.muted = true; v.preload = "auto"; v.playsInline = true;
    await new Promise((r, j) => { v.onloadeddata = r; v.onerror = () => j(new Error("视频加载失败 " + src)); });
    MATS[id] = { ...spec, kind_src: spec.kind, kind: "video", el: v, w: v.videoWidth, h: v.videoHeight, duration: v.duration };
  } else {
    const im = new Image(); im.src = src; await im.decode();
    MATS[id] = { ...spec, kind_src: spec.kind, kind: "image", el: im, w: im.naturalWidth, h: im.naturalHeight };
  }
}
await Promise.all(Object.entries(C.materials).map(([id, s]) => loadMat(id, s)));

// 一张素材卡：图或视频 + 虚线框层 + 橙条层
const SVGNS = "http://www.w3.org/2000/svg";
const REAL_KINDS = ["real_screenshot", "real_footage", "screen_recording"];
function makeCard(parent, matId, opts = {}) {
  const m = MATS[matId];
  // root：位姿 + 模糊 / 压暗 + 投影；inner：裁切（界面特写时裁成一块面板）
  const root = el("div", "cardwrap", parent);
  root.style.cssText = `position:absolute;left:0;top:0;width:${m.w}px;height:${m.h}px;transform-origin:0 0;`;
  const inner = el("div", "card", root);
  inner.style.width = m.w + "px"; inner.style.height = m.h + "px";
  inner.dataset.real = REAL_KINDS.includes(m.kind_src) && !m.placeholder && !opts.notReal ? "1" : "0";
  let surf;
  if (m.kind === "video") { surf = el("canvas", "", inner); surf.width = m.w; surf.height = m.h; }
  else { surf = m.el.cloneNode(); inner.appendChild(surf); }
  const bars = el("div", "bars", inner); bars.style.width = m.w + "px"; bars.style.height = m.h + "px";
  const svg = document.createElementNS(SVGNS, "svg"); svg.setAttribute("class", "marks");
  svg.setAttribute("width", m.w); svg.setAttribute("height", m.h); svg.setAttribute("viewBox", `0 0 ${m.w} ${m.h}`);
  inner.appendChild(svg);
  return { root, inner, surf, bars, svg, m, boxes: [], barEls: [] };
}
let maskSeq = 0;
function addBox(card, rect, pad) {
  const [x0, y0, x1, y1] = rect, p = pad ?? BOX.pad, r = Math.min(BOX.radius, (y1 - y0) / 2 + p);
  const x = x0 - p, y = y0 - p, w = x1 - x0 + 2 * p, h = y1 - y0 + 2 * p;
  // 从左上角起顺时针的圆角矩形路径
  const d = `M${x + r},${y} H${x + w - r} Q${x + w},${y} ${x + w},${y + r} V${y + h - r} Q${x + w},${y + h} ${x + w - r},${y + h} H${x + r} Q${x},${y + h} ${x},${y + h - r} V${y + r} Q${x},${y} ${x + r},${y}`;
  const id = "bm" + maskSeq++;
  const mask = document.createElementNS(SVGNS, "mask"); mask.setAttribute("id", id); mask.setAttribute("maskUnits", "userSpaceOnUse");
  mask.setAttribute("x", x - 40); mask.setAttribute("y", y - 40); mask.setAttribute("width", w + 80); mask.setAttribute("height", h + 80);
  const mp = document.createElementNS(SVGNS, "path"); mp.setAttribute("d", d); mp.setAttribute("fill", "none"); mp.setAttribute("stroke", "#fff");
  mp.setAttribute("pathLength", "1"); mask.appendChild(mp); card.svg.appendChild(mask);
  const dash = document.createElementNS(SVGNS, "path"); dash.setAttribute("d", d); dash.setAttribute("fill", "none"); dash.setAttribute("stroke", PAL.orange);
  dash.setAttribute("stroke-linecap", "round"); dash.setAttribute("mask", `url(#${id})`); card.svg.appendChild(dash);
  const b = { mp, dash }; card.boxes.push(b); return b;
}
function addBar(card, rect) {
  const div = el("div", "", card.bars);
  const [x0, y0, x1, y1] = rect;
  div.style.left = x0 - BAR.padX + "px"; div.style.top = y0 - BAR.padY + "px"; div.style.height = y1 - y0 + 2 * BAR.padY + "px";
  const b = { div, full: x1 - x0 + 2 * BAR.padX }; card.barEls.push(b); return b;
}
async function drawVideo(card, vt) {
  const v = card.m.el;
  const tt = clamp(vt, 0, Math.max(0, card.m.duration - 0.04));
  // 每帧都重新 seek：解码路径一致，乱序渲染才逐像素相同
  await new Promise((res) => { v.addEventListener("seeked", res, { once: true }); v.currentTime = tt; });
  card.surf.getContext("2d").drawImage(v, 0, 0, card.m.w, card.m.h);
}
// 卡片位姿：屏幕上 (cx,cy) 是卡上 (fx,fy) 这一点；s 是缩放；rx/ry/rz 倾斜
function pose(card, { cx, cy, fx, fy, s, rx = 0, ry = 0, rz = 0, op = 1, blur = 0, dim = 1, crop = null, shadow = true }) {
  const st = card.root.style;
  st.transform = `translate3d(${cx}px,${cy}px,0) rotateX(${rx}deg) rotateY(${ry}deg) rotateZ(${rz}deg) scale(${s}) translate(${-fx}px,${-fy}px)`;
  st.opacity = op;
  // 投影跟着裁切后的形状走（drop-shadow 在外层，clip-path 在内层）；屏幕上约 40 px 模糊、黑 60%
  const sh = shadow ? `drop-shadow(0 ${30 / s}px ${36 / s}px rgba(0,0,0,.62))` : "";
  st.filter = [blur > 0.05 ? `blur(${blur}px)` : "", dim < 0.999 ? `brightness(${dim})` : "", sh].filter(Boolean).join(" ") || "none";
  const r = CARD.radius / s;
  card.inner.style.borderRadius = r + "px";
  card.inner.style.clipPath = crop ? `inset(${crop[1]}px ${card.m.w - crop[2]}px ${card.m.h - crop[3]}px ${crop[0]}px round ${r}px)` : `inset(0 round ${r}px)`;
  card.scale = s;
}
function marksAt(card, t, boxes, bars) {
  const s = card.scale || 1;
  boxes.forEach((bx, i) => {
    const b = card.boxes[i], k = prog(t, bx.at, bx.at + BOX.frames * F);
    const visible = t >= bx.at && (bx.until == null || t < bx.until);
    b.dash.style.display = visible ? "" : "none";
    b.mp.setAttribute("stroke-width", 60 / s);
    b.mp.setAttribute("stroke-dasharray", `${k} 1`);
    b.dash.setAttribute("stroke-width", BOX.stroke / s);
    b.dash.setAttribute("stroke-dasharray", `${BOX.dash / s} ${BOX.gap / s}`);
  });
  bars.forEach((br, i) => {
    const b = card.barEls[i], k = prog(t, br.at, br.at + (br.frames || BAR.frames) * F);
    b.div.style.width = b.full * k + "px";
    b.div.style.display = k > 0 && (br.until == null || t < br.until) ? "" : "none";
  });
}

// ---------------------------------------------------------------- 镜头（scene）
// 每个 scene：build() 一次；at(t) 每帧（只在 [t0, t1) 显示）
const SCENES = [];
const fit = (m, frac) => (1920 * frac) / m.w;      // 让素材占画宽 frac 的缩放

function scenePile(sp) {
  const L = el("div", "layer", world);
  const cards = sp.cards.map((c) => ({ c, card: makeCard(L, c.mat), at: time(c.at) }));
  cards.forEach((o) => { (o.c.bars || []).forEach((b) => addBar(o.card, b.rect)); (o.c.boxes || []).forEach((b) => addBox(o.card, b.rect)); });
  const focus = sp.focus ? { ...sp.focus, at: time(sp.focus.at) } : null;
  return {
    t0: time(sp.t0), t1: time(sp.t1), L, src: sp.source,
    async at(t) {
      const t1 = time(sp.t1);
      for (const o of cards) {
        const m = o.card.m, base = fit(m, o.c.w || 0.42);
        const k = prog(t, o.at, o.at + PILE.cardFrames * F), ke = E.out(k);
        let P = {
          cx: o.c.x * 1920, cy: o.c.y * 1080, fx: m.w / 2, fy: m.h / 2,
          s: base * lerp(0.8, 1, ke), rz: lerp(o.c.rot + PILE.rot0, o.c.rot, ke), ry: o.c.ry || 0,
          op: t < o.at ? 0 : lerp(0.25, 1, prog(t, o.at, o.at + 5 * F)), blur: lerp(CARD.blurIn, 0, prog(t, o.at, o.at + 6 * F)),
        };
        P.cy += lerp(70, 0, ke);
        if (focus) {
          const isF = o.c.mat === focus.mat, kf = E.out(prog(t, focus.at, focus.at + 12 * F));
          if (isF) {
            const fs = fit(m, focus.w), z = 1 + CARD.slowPush * Math.max(0, t - focus.at);
            P = { ...P, cx: lerp(P.cx, 960, kf), cy: lerp(P.cy, 505, kf), s: lerp(P.s, fs * z, kf), rz: lerp(P.rz, focus.rot || 0, kf), ry: lerp(0, focus.ry ?? -5, kf), rx: lerp(0, focus.rx ?? 1.75, kf) };
            o.card.root.style.zIndex = 50;
            if (focus.handoff != null && t >= time(focus.handoff)) P.op = 0;   // 交给下一个 card 镜头接着演
          } else {
            const kd = prog(t, focus.at, focus.at + 6 * F);
            P.blur = Math.max(P.blur, 9 * kd); P.dim = lerp(1, 0.28, kd);
          }
        }
        // 整组退场：虚化淡黑
        const ko = prog(t, t1 - CARD.outFrames * F, t1);
        if (ko > 0) { P.op *= 1 - E.in(ko); P.blur = Math.max(P.blur, 14 * E.in(ko)); }
        pose(o.card, P);
        marksAt(o.card, t, o.c.boxes || [], (o.c.bars || []).map((b) => ({ ...b, at: time(b.at) })));
      }
    },
  };
}

function sceneNumber(sp) {
  const L = el("div", "layer", world);
  // 发光放在外层 drop-shadow（不放 text-shadow：逐位滚轮的 overflow 会把光切成方框）
  const wrapN = el("div", "numwrap", L);
  const box = el("div", "num", wrapN); box.style.fontSize = (sp.size || NUM.size) + "px"; box.style.top = (sp.y || 330) + "px";
  const digits = String(sp.to).length, H = (sp.size || NUM.size) * 1.08;
  const cols = [];
  for (let i = 0; i < digits; i++) {
    const col = el("span", "col", box); col.style.height = H + "px"; col.style.lineHeight = H + "px";
    const a = el("span", "", col), b = el("span", "", col); cols.push({ col, a, b });
  }
  const unit = el("span", "unit", box); unit.textContent = sp.unit || ""; unit.style.fontSize = (sp.unit_size || 120) + "px"; unit.style.lineHeight = H + "px";
  const glow = el("div", "", L);
  glow.style.cssText = "position:absolute;left:560px;top:180px;width:800px;height:640px;border-radius:50%;background:radial-gradient(closest-side,rgba(248,128,0,.30),rgba(248,128,0,0));";
  const at = time(sp.at), t0 = time(sp.t0), t1 = time(sp.t1);
  const frames = sp.frames || NUM.countFrames, tEnd = at + frames * F;
  return {
    t0, t1, L, src: sp.source || "",
    async at(t) {
      const k = E.out(prog(t, at, tEnd));
      const v = lerp(sp.from || 0, sp.to, k);
      // 里程表：每一位裁切竖滚；低位转到 9→0 时带高位一起滚
      for (let i = 0; i < digits; i++) {
        const place = digits - 1 - i, p10 = Math.pow(10, place);
        const whole = Math.floor(v / p10), d = whole % 10;
        let frac = 0;
        if (place === 0) frac = v - Math.floor(v);
        else if (Math.floor(v) % p10 === p10 - 1) frac = v - Math.floor(v);
        const c = cols[i];
        c.a.textContent = d; c.b.textContent = (d + 1) % 10;
        c.a.style.transform = c.b.style.transform = `translateY(${-frac * H}px)`;
        c.col.style.visibility = whole === 0 && place > 0 && v < p10 ? "hidden" : "visible";
        if (c.col.style.visibility === "hidden") c.col.style.width = "0px"; else c.col.style.width = "";
      }
      const ku = prog(t, tEnd, tEnd + NUM.unitFrames * F);
      unit.style.opacity = ku; unit.style.transform = `scale(${lerp(1.25, 1, ku)})`;
      const kin = prog(t, t0, t0 + 4 * F), kout = E.in(prog(t, t1 - NUM.outFrames * F, t1));
      wrapN.style.opacity = kin * (1 - kout);
      wrapN.style.filter = `drop-shadow(0 0 22px rgba(248,128,0,.62)) drop-shadow(0 0 70px rgba(248,128,0,.34))${kout > 0 ? ` blur(${14 * kout}px)` : ""}`;
      glow.style.opacity = prog(t, at + 3 * F, at + 10 * F) * (1 - kout);
      // 单位弹出时一次暖光闪
      const kf = prog(t, tEnd, tEnd + NUM.flashFrames * F);
      $("flash").style.opacity = t >= tEnd && kf < 1 ? 1 - kf : 0;
    },
  };
}

function sceneChapter(sp) {
  const L = el("div", "layer", world);
  const bg = sp.bg ? makeCard(L, sp.bg.mat, { notReal: true }) : null;   // 糊掉压暗的背景认不出，不算真实素材
  const g = el("div", "chap", L);
  const barsN = el("div", "barsn", g); const barEls = [];
  for (let i = 0; i < sp.n; i++) barEls.push(el("i", "", barsN));
  const dv = el("div", "div", g);
  const title = el("div", "title", g);
  const chars = [...sp.title].map((ch) => { const s = el("span", "", title); s.textContent = ch; return s; });
  const t0 = time(sp.t0), t1 = time(sp.t1);
  return {
    t0, t1, L, src: "",
    async at(t) {
      if (bg) {
        const m = bg.m;
        if (m.kind === "video") await drawVideo(bg, sp.bg.vt || 0);
        const kb = prog(t, t0, t0 + CHAP.bgFrames * F);
        // 背景糊沉压暗到 #1A1A1A 以下（白网页 × 0.1 ≈ #191919）
        pose(bg, { cx: 960, cy: 520, fx: m.w / 2, fy: m.h / 2, s: fit(m, sp.bg.w || 0.9), ry: -6, blur: lerp(6, 24, kb), dim: lerp(0.35, sp.bg.dim ?? 0.1, kb), shadow: false });
        bg.root.style.borderRadius = CARD.radius + "px";
      }
      const tb = t0 + 2 * F;
      barEls.forEach((b) => { const k = E.out(prog(t, tb, tb + CHAP.barFrames * F)); b.style.opacity = k; b.style.transform = `translateX(${lerp(8, 0, k)}px)`; });
      const td = tb + CHAP.divDelay * F, kd = E.out(prog(t, td, td + 3 * F));
      dv.style.opacity = kd; dv.style.transform = `scaleY(${lerp(0.2, 1, kd)})`;
      const tt = td + CHAP.titleDelay * F;
      chars.forEach((s, i) => {
        const a = tt + i * CHAP.perChar * F;
        s.style.visibility = t >= a ? "visible" : "hidden";
        s.className = t >= a && t < a + F ? "gray" : "";
      });
      // 居中（按完整标题宽度）
      const w = g.offsetWidth, h = g.offsetHeight;
      const ko = E.in(prog(t, t1 - CHAP.outFrames * F, t1));
      g.style.transform = `translate(${960 - w / 2 - 260 * ko}px, ${470 - h / 2}px) scale(${1 + 0.12 * ko})`;
      $("hblurG").setAttribute("stdDeviation", `${40 * ko} 0`);
      g.style.filter = ko > 0 ? "url(#hblur)" : "none";
      g.style.opacity = 1 - 0.3 * ko;
    },
  };
}

// 平面四边形映射（素材矩形 → 照片里的屏幕四角）
function homography(w, h, q) {
  const [[x0, y0], [x1, y1], [x2, y2], [x3, y3]] = q; // 左上 右上 右下 左下
  const dx1 = x1 - x2, dx2 = x3 - x2, dx3 = x0 - x1 + x2 - x3, dy1 = y1 - y2, dy2 = y3 - y2, dy3 = y0 - y1 + y2 - y3;
  const den = dx1 * dy2 - dx2 * dy1;
  const g = (dx3 * dy2 - dx2 * dy3) / den, hh = (dx1 * dy3 - dx3 * dy1) / den;
  const a = x1 - x0 + g * x1, b = x3 - x0 + hh * x3, c = x0, d = y1 - y0 + g * y1, e = y3 - y0 + hh * y3, f = y0;
  // 单位方形 → 四边形；再左乘 缩放(1/w,1/h)
  return `matrix3d(${a / w},${d / w},0,${g / w}, ${b / h},${e / h},0,${hh / h}, 0,0,1,0, ${c},${f},0,1)`;
}

function sceneDesk(sp) {
  const L = el("div", "layer", world);
  const wrap = el("div", "", L); wrap.style.cssText = "position:absolute;left:0;top:0;width:1920px;height:1280px;transform-origin:0 0;";
  const photo = MATS[sp.photo].el.cloneNode(); photo.style.cssText = "position:absolute;left:0;top:0;width:1920px;height:1280px;"; wrap.appendChild(photo);
  if (!MATS[sp.photo].placeholder) photo.classList.add("realimg");
  const scr = makeCard(wrap, sp.screen.mat); scr.root.style.borderRadius = "0"; scr.root.style.boxShadow = "none";
  scr.root.style.transform = homography(scr.m.w, scr.m.h, sp.quad); scr.root.style.transformOrigin = "0 0";
  const glare = el("div", "", wrap);
  photo.style.filter = `brightness(${sp.photo_dim ?? 0.6})`;          // 暗调：照片压暗约 40%
  (sp.blur_rects || []).forEach(([x0, y0, x1, y1]) => {               // 糊掉照片里的商标字样
    const b = el("div", "", wrap);
    b.style.cssText = `position:absolute;left:${x0}px;top:${y0}px;width:${x1 - x0}px;height:${y1 - y0}px;backdrop-filter:blur(9px);border-radius:12px;`;
  });
  const vig = el("div", "", L); vig.style.cssText = "position:absolute;inset:0;background:radial-gradient(ellipse 70% 70% at 50% 45%,rgba(0,0,0,0) 40%,rgba(0,0,0,.55) 100%);";
  const t0 = time(sp.t0), t1 = time(sp.t1);
  const qc = sp.quad.reduce((a, p) => [a[0] + p[0] / 4, a[1] + p[1] / 4], [0, 0]);
  return {
    t0, t1, L, src: sp.source,
    async at(t) {
      await drawVideo(scr, sp.screen.v0 + (t - t0) * (sp.screen.rate ?? 1));
      scr.root.style.filter = "brightness(.92)";
      const k = E.inOut(prog(t, t0 + (sp.hold || 0.25), t1));
      // 推进：照片里屏幕中心推到画面中心，放大到屏幕填满
      const s = lerp(1, sp.end_scale, k), fx = lerp(960, qc[0], k), fy = lerp(sp.center_y || 640, qc[1], k);
      wrap.style.transform = `translate(960px,540px) scale(${s}) translate(${-fx}px,${-fy}px)`;
      const kin = prog(t, t0, t0 + 4 * F);
      L.style.opacity = kin;
    },
  };
}

function sceneCard(sp) {
  const L = el("div", "layer", world);
  const card = makeCard(L, sp.mat);
  (sp.boxes || []).forEach((b) => addBox(card, b.rect, b.pad));
  (sp.bars || []).forEach((b) => addBar(card, b.rect));
  const t0 = time(sp.t0), t1 = time(sp.t1);
  const zooms = (sp.zooms || []).map((z) => ({ ...z, at: time(z.at) }));
  const boxes = (sp.boxes || []).map((b) => ({ ...b, at: time(b.at), until: b.until != null ? time(b.until) : null }));
  const bars = (sp.bars || []).map((b) => ({ ...b, at: time(b.at), until: b.until != null ? time(b.until) : null }));
  return {
    t0, t1, L, src: sp.source,
    async at(t) {
      const m = card.m;
      if (m.kind === "video") {
        const vm = sp.vmap || { t0, v0: 0, rate: 1 };
        await drawVideo(card, Math.min(vm.vmax ?? 1e9, (vm.v0 || 0) + (t - time(vm.t0 ?? t0)) * (vm.rate ?? 1)));
      }
      const base = fit(m, sp.w || 0.86);
      // 界面特写：依次叠加每个 zoom——卡片裁成 crop 这块面板，推到占画宽 w，ease-in-out
      let fx = m.w / 2, fy = m.h / 2, z = 1, crop = [0, 0, m.w, m.h];
      // 先裁后推：裁切在前 60% 完成，放大从 35% 才开始——绝不经过"整页放大"（浅色网页会变整屏白）
      for (const zz of zooms) {
        const kl = prog(t, zz.at, zz.at + (zz.dur || 0.8));
        const kc = E.out(clamp(kl / 0.6)), ks = E.inOut(clamp((kl - 0.35) / 0.65));
        const c = zz.crop, zs = c ? (zz.w * 1920) / (c[2] - c[0]) / base : zz.scale;
        const f = c ? [(c[0] + c[2]) / 2, (c[1] + c[3]) / 2] : zz.focus;
        fx = lerp(fx, f[0], c ? kc : ks); fy = lerp(fy, f[1], c ? kc : ks); z = lerp(z, zs, ks);
        if (c) crop = crop.map((v, i) => lerp(v, c[i], kc));
      }
      z *= 1 + CARD.slowPush * Math.max(0, t - (sp.push_t0 != null ? time(sp.push_t0) : t0));
      const kin = sp.enter === "cut" ? 1 : E.out(prog(t, t0, t0 + CARD.inFrames * F));
      const kout = sp.exit === "cut" ? 0 : E.in(prog(t, t1 - CARD.outFrames * F, t1));
      const tilt = (sp.tilt ?? CARD.tiltDeg) * lerp(1, 0.7, clamp(z - 1)) * lerp(1.8, 1, kin);
      pose(card, {
        cx: 960, cy: sp.cy || 505, fx, fy, s: base * z,
        ry: -tilt, rx: tilt * 0.35, rz: lerp(-3, 0, kin) * (sp.enter === "cut" ? 0 : 1),
        op: (sp.enter === "cut" ? 1 : lerp(0.2, 1, kin)) * (1 - kout),
        blur: Math.max(sp.enter === "cut" ? 0 : lerp(CARD.blurIn, 0, kin), 14 * kout),
        crop,
      });
      marksAt(card, t, boxes, bars);
    },
  };
}

function sceneRow(sp) {
  const L = el("div", "layer", world);
  const cards = sp.cards.map((c) => ({ c, card: makeCard(L, c.mat) }));
  const t0 = time(sp.t0), t1 = time(sp.t1);
  return {
    t0, t1, L, src: sp.source,
    async at(t) {
      const k = E.inOut(prog(t, t0, t0 + (sp.slide || 3.2)));
      const kin = E.out(prog(t, t0, t0 + 12 * F));
      for (let i = 0; i < cards.length; i++) {
        const o = cards[i], m = o.card.m;
        if (m.kind === "video") await drawVideo(o.card, o.c.vt || 0);
        const x = 1300 + i * 640 - k * (cards.length - 1) * 640 * 0.72;
        pose(o.card, { cx: x, cy: 520, fx: m.w / 2, fy: m.h / 2, s: fit(m, 0.36), ry: 32, op: kin, blur: lerp(10, 0, kin), dim: 0.95 });
      }
    },
  };
}

const KINDS = { pile: scenePile, number: sceneNumber, chapter: sceneChapter, desk: sceneDesk, card: sceneCard, row: sceneRow };
for (const sp of C.scenes) SCENES.push(KINDS[sp.kind](sp));

// ---------------------------------------------------------------- 字幕：按句号逗号把每句拆成条
const CAPS = [];
(CUE.lines || []).forEach((L, li) => {
  const idx = CHARS.map((c, i) => (c.line === li ? i : -1)).filter((i) => i >= 0);
  const segs = L.text.split(/(?<=[，。,])/).map((s) => s.trim()).filter(Boolean);
  let p = 0;
  segs.forEach((s, si) => {
    const clean = s.replace(/[，。,\s]/g, "");
    const a = idx[p], b = idx[Math.min(idx.length - 1, p + clean.length - 1)];
    p += clean.length;
    if (a == null) return;
    const text = s.replace(/[，。,]$/, "");
    const next = si < segs.length - 1 ? CHARS[idx[p]]?.t0 : CHARS[b].t1 + 0.3;
    CAPS.push({ text, t0: CHARS[a].t0 - 0.05, t1: next ?? CHARS[b].t1 + 0.3 });
  });
});
if (C.captions) CAPS.splice(0, CAPS.length, ...C.captions.map((c) => ({ ...c, t0: time(c.t0), t1: time(c.t1) })));

// ---------------------------------------------------------------- 片尾关机（13 帧）
const tvc = $("tv"), tvx = tvc.getContext("2d");
function tvOff(t) {
  const at = C.tv_off != null ? time(C.tv_off) : null;
  const stage = $("stage");
  tvx.clearRect(0, 0, 1920, 1080);
  $("white").style.opacity = 0;
  stage.style.filter = "none";
  if (at == null || t < at) return;
  const f = (t - at) * FPS;
  if (f < TV.ripple) {
    $("ripD").setAttribute("scale", 70 + 20 * f);
    $("ripT").setAttribute("seed", 7 + Math.floor(f));
    world.style.filter = "url(#ripple)";
  } else if (f < TV.ripple + TV.rgb) {
    world.style.filter = "drop-shadow(14px 0 0 rgba(255,0,60,.7)) drop-shadow(-14px 0 0 rgba(0,180,255,.7))";
  } else {
    world.style.filter = "none";
    if (f < TV.ripple + TV.rgb + TV.white) { $("white").style.opacity = 1; }
    else {
      const k = clamp((f - TV.ripple - TV.rgb - TV.white) / TV.collapse);
      tvx.fillStyle = "#000"; tvx.fillRect(0, 0, 1920, 1080);
      const w = lerp(1920, 6, E.quadIn(k)), h = lerp(60, 6, k);
      const gr = tvx.createRadialGradient(960, 540, 0, 960, 540, w / 2);
      gr.addColorStop(0, "rgba(255,255,255,1)"); gr.addColorStop(1, "rgba(255,255,255,0)");
      tvx.fillStyle = gr; tvx.beginPath(); tvx.ellipse(960, 540, Math.max(3, w / 2), Math.max(3, h / 2), 0, 0, Math.PI * 2); tvx.fill();
      if (k >= 1) { tvx.fillStyle = "#000"; tvx.fillRect(0, 0, 1920, 1080); }
    }
  }
}

// ---------------------------------------------------------------- 逐帧
window.sceneInfo = { duration: DURATION, fps: C.fps || 30, width: OUT_W, height: OUT_H, scenes: SCENES.map((s, i) => ({ i, kind: C.scenes[i].kind, t0: +s.t0.toFixed(3), t1: +s.t1.toFixed(3) })) };
window.renderAt = async function (t) {
  world.style.filter = "none";
  $("flash").style.opacity = 0;
  let src = "";
  for (const s of SCENES) {
    const on = t >= s.t0 && t < s.t1;
    s.L.style.display = on ? "" : "none";
    if (on) { await s.at(t); if (s.src) src = s.src; }
  }
  $("source").innerHTML = src;
  const cap = CAPS.find((c) => t >= c.t0 && t < c.t1);
  $("caption").textContent = cap ? cap.text : "";
  tvOff(t);
};
// 测真实素材占比用：?mask=1 时真实素材画成白、其余全黑（按序幕的唯一算法：每 2 帧取样，面积 ≥20% 算真实素材帧）
if (qs.get("mask") === "1") {
  document.body.classList.add("mask");
  const st = document.createElement("style");
  st.textContent = `body.mask #spot,body.mask #caption,body.mask #source,body.mask #flash,body.mask #tv,body.mask #white,body.mask .num,body.mask .chap,body.mask .card[data-real="0"]{visibility:hidden!important}
    body.mask #stage{background:#000!important} body.mask .card[data-real="1"]>*{visibility:hidden!important} body.mask .card[data-real="1"]{background:#fff!important}
    body.mask .cardwrap{filter:none!important} body.mask .realimg{filter:brightness(0) invert(1)} body.mask .layer>div[style*="radial-gradient"]{visibility:hidden}`;
  document.head.appendChild(st);
}
await document.fonts.ready;
await window.renderAt(0);
window.ready = true;
