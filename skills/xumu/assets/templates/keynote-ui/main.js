// 发布会式界面动效（keynote-ui）模板引擎。
// 画面只由时间 t 决定：window.renderAt(t) 每次从头算，可以乱序、重复调用。
// 内容全部来自 content.json（?content=相对路径，默认 example/content.json）；风格全部在下面的常量和 index.html 的 CSS 里。

// ============================================================================
// 风格常量（对应 library/styles/keynote-ui/style.json，改内容不要动这里）
// ============================================================================
// spec.palette：强调色 / 粉 / 墨黑（身份卡图标、色块只用这三种 + 金只给黑金皮肤）
const TONES = { accent: "#5854fa", pink: "#e23fa6", ink: "#111114", gold: "#eba632" };
const SUB_LIGHT = "#6a6a70", SUB_DARK = "#fff", MARK_LIGHT = "#c9c9ce", MARK_DARK = "rgba(255,255,255,.55)";
// spec.notes：入场约 0.25 秒，blur 18→0 加 0.96→1 轻缩放，不弹跳
const BLUR_PX = 18, BLUR_IN_S = 0.25, BLUR_OUT_S = 0.2, SCALE_FROM = 0.97;
// spec.notes：卡片倾斜 rotateX 6–8°、rotateY ±7–13°、rotateZ ±3–4°，整段缓慢漂移
const CARD_RX = [8, 6], CARD_RY = [-13, 7], CARD_RZ = [4.2, -2.6], CARD_SCALE = [1.12, 1.2];
// 光标：带光晕，点击处扩散圆环 0.36 秒；点阵只在光标 150 px 内亮起
const CLICK_S = 0.36, DOTS_R = 150, CURSOR_MOVE_S = 0.32;
// signature "新卡带模糊滑入盖住旧卡"：滑入 0.4 秒 outQuint、位移 240 px、旧卡后退变糊
const SLIDE_S = 0.42, SLIDE_DX = 240, CARD_LAYOUT = {
  1: [[0, 1.34]], 2: [[-225, 1.12], [225, 1.12]], 3: [[-475, 1.02], [0, 1.02], [475, 1.02]], 4: [[-645, 0.86], [-215, 0.86], [215, 0.86], [645, 0.86]] };
const MERGE_S = 0.34, MERGE_SCALE = 0.72;
// signature "大字不动底下快切素材"：约 0.4 秒一刀，素材压暗
const CUT_EVERY = 0.385, FOOTAGE_FILTER = "brightness(.74) contrast(1.06) saturate(.92)";
// 黑金皮肤：缩略图绕圈、粒子汇聚、圈换成数字滚动后炸开
const ORBIT_RX = 660, ORBIT_RY = 345, ORBIT_SPIN = 0.1, PARTICLES = 170, BURST = 130, OTHERS_FADE = 0.26;
const F30 = 1 / 30;

// ============================================================================
// 工具
// ============================================================================
const $ = (id) => document.getElementById(id);
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x));
const prog = (t, a, b) => clamp((t - a) / (b - a));
const outCubic = (x) => 1 - Math.pow(1 - x, 3);
const outQuint = (x) => 1 - Math.pow(1 - x, 5);
const inOut = (x) => (x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2);
const lerp = (a, b, x) => a + (b - a) * x;
const rnd = (i) => { const s = Math.sin(i * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
const esc = (s) => String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const blurIn = (el, t, at, dur = BLUR_IN_S, from = SCALE_FROM) => {
  const p = outCubic(prog(t, at, at + dur));
  el.style.opacity = p; el.style.filter = p >= 1 ? "none" : `blur(${(1 - p) * BLUR_PX}px)`;
  return lerp(from, 1, p);
};
const blurOut = (el, t, at, dur = BLUR_OUT_S) => {
  const p = prog(t, at, at + dur);
  if (p > 0) { el.style.opacity = Math.min(+el.style.opacity || 1, 1 - p); el.style.filter = `blur(${p * BLUR_PX}px)`; }
};
const html = (parent, h) => { parent.insertAdjacentHTML("beforeend", h); return parent.lastElementChild; };

// ============================================================================
// 内容加载与时间锚点
// ============================================================================
const Q = new URLSearchParams(location.search);
const CONTENT_URL = new URL(Q.get("content") || "example/content.json", location.href);
const C = await (await fetch(CONTENT_URL)).json();
const url = (p) => new URL(p, CONTENT_URL).href;
const OUT_W = C.width || 1920, OUT_H = C.height || 1080, DUR = C.duration;
const SCALE = Math.min(OUT_W / 1920, OUT_H / 1080);
{ const root = $("root"); document.body.style.width = OUT_W + "px"; document.body.style.height = OUT_H + "px";
  root.style.transform = `translate(${(OUT_W - 1920 * SCALE) / 2}px,${(OUT_H - 1080 * SCALE) / 2}px) scale(${SCALE})`; }

function normCue(j) {
  if (j.chars) return j.chars.map((c) => ({ text: c.ch ?? c.c ?? c.text, t0: c.t0 ?? c.t, t1: c.t1 ?? c.e }));
  const arr = Array.isArray(j) ? j : j.words || j.boundaries || [];
  return arr.filter((w) => (w.type || "WordBoundary") === "WordBoundary").map((w) => {
    const text = w.text ?? w.Text ?? w.word; if (w.t0 != null) return { text, t0: w.t0, t1: w.t1 };
    const off = w.offset ?? w.Offset, dur = w.duration ?? w.Duration ?? 0; return { text, t0: off / 1e7, t1: (off + dur) / 1e7 };   // Edge TTS：100 ns
  });
}
let WORDS = C.words || null;
if (!WORDS && C.cue_file) WORDS = normCue(await (await fetch(url(C.cue_file))).json());
if (!WORDS && C.lines) WORDS = C.lines.map((l) => ({ text: l.text, t0: l.t0, t1: l.t1 }));
const CHARS = []; for (const w of WORDS || []) { const s = [...w.text]; s.forEach((ch, k) => CHARS.push({ ch, t0: lerp(w.t0, w.t1, k / s.length), t1: lerp(w.t0, w.t1, (k + 1) / s.length) })); }
const TEXT = CHARS.map((c) => c.ch).join("");
// 时间：数字（秒）或 "@关键词#第几次>end±偏移"
function time(v, fb = null) {
  if (v == null) return fb; if (typeof v === "number") return v;
  const m = /^@(.+?)(?:#(\d+))?(?:>(start|end))?([+-]\d+(?:\.\d+)?)?$/.exec(String(v).trim());
  if (!m) throw new Error("时间写法不对：" + v);
  const [, word, nth = "1", edge = "start", off = "0"] = m;
  let i = -1; for (let k = 0; k < Number(nth); k++) { i = TEXT.indexOf(word, i + 1); if (i < 0) break; }
  if (i < 0) throw new Error("口播里找不到锚点：" + word);
  return (edge === "start" ? CHARS[i].t0 : CHARS[i + [...word].length - 1].t1) + Number(off);
}
const loadImg = (src) => new Promise((res, rej) => { const i = new Image(); i.onload = () => res(i); i.onerror = () => rej(new Error("素材读不到：" + src)); i.src = url(src); });
const loadVideo = (src) => new Promise((res, rej) => { const v = document.createElement("video"); v.muted = true; v.preload = "auto"; v.playsInline = true; v.onloadeddata = () => res(v); v.onerror = () => rej(new Error("视频读不到（Chromium 不带 H.264 时请转 VP9 webm）：" + src)); v.src = url(src); });

// ============================================================================
// 段落：每段一种皮肤，段与段之间硬切（三套皮肤按语义切：事实=浅灰卡，钱=黑金，情绪=全屏素材）
// ============================================================================
const stage = $("stage"), before = $("dots2");
const KINDS = {};
const posOf = (el) => { const r = el.getBoundingClientRect(), o = $("root").getBoundingClientRect(); return [(r.left - o.left + r.width / 2) / SCALE, (r.top - o.top + r.height / 2) / SCALE]; };

// --- ui_chart（浅灰）：为这句话虚构的软件卡片，折线线头分段走到节点，节点计数 ---
const LINE_D = "M0 262 C60 258 100 250 150 232 C230 204 270 200 390 158 C480 128 520 128 630 92 C720 66 780 52 860 26";
KINDS.ui_chart = {
  light: true,
  build(S, s) {
    const c = s.card || {};
    S.el.innerHTML = `<div class="persp"><div class="c1">
      <div class="hd"><i>${esc(c.icon)}</i><div>${esc(c.title)}<small>${esc(c.subtitle)}</small></div><div class="pills">${(c.pills || []).map((p, i) => `<b class="${i === (c.pill_on ?? 1) ? "on" : ""}">${esc(p)}</b>`).join("")}</div></div>
      <div class="num1">0</div><div class="unit1">${esc(s.unit)}</div><div class="tag1">${esc(s.tag && s.tag.text)}</div>
      <svg class="ch1" viewBox="0 0 952 326">
        <defs><linearGradient id="fill1" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="#5854fa" stop-opacity=".16"/><stop offset="1" stop-color="#5854fa" stop-opacity="0"/></linearGradient>
        <clipPath id="clip1"><rect class="clipr" x="0" y="0" width="0" height="326"/></clipPath></defs>
        <g stroke="#f1f1f4" stroke-width="2"><line x1="0" x2="952" y1="60" y2="60"/><line x1="0" x2="952" y1="130" y2="130"/><line x1="0" x2="952" y1="200" y2="200"/><line x1="0" x2="952" y1="270" y2="270"/></g>
        <path clip-path="url(#clip1)" fill="url(#fill1)" d="${LINE_D} L860 270 L0 270Z"/>
        <path class="line1" fill="none" stroke="#5854fa" stroke-width="4.5" stroke-linecap="round" d="${LINE_D}"/>
        <circle class="head1" r="8" fill="#fff" stroke="#5854fa" stroke-width="3.5"/><g class="xl"></g></svg></div></div>`;
    const q = (sel) => S.el.querySelector(sel);
    Object.assign(S, { card: q(".c1"), line: q(".line1"), head: q(".head1"), clip: q(".clipr"), num: q(".num1"), unit: q(".unit1"), tag: q(".tag1"), pill: q(".pills b.on") || q(".c1") });
    S.L = S.line.getTotalLength();
    // 数字右边紧跟单位，再右边是标签
    S.unit.style.left = 54 + 74 * String(s.nodes.length).length + "px";
    S.nodes = s.nodes.map((n, i) => {
      const f = n.f ?? (i + 1) / s.nodes.length;   // 节点在折线上的位置（0–1）
      const p = S.line.getPointAtLength(S.L * f);
      html(q(".xl"), `<g><circle cx="${p.x}" cy="${p.y}" r="6" fill="#5854fa"/><text x="${p.x}" y="306">${esc(n.label)}</text></g>`);
      const g = q(".xl").lastElementChild; return { f, at: time(n.at), dot: g.firstElementChild, txt: g.lastElementChild };
    });
    S.lineAt = time(s.line_at, S.t0 + 1.7);
  },
  layoutAfterFonts(S) { S.tag.style.left = S.unit.offsetLeft + S.unit.offsetWidth + 88 + "px"; },
  render(t, S, s) {
    const sc = blurIn(S.card, t, S.t0 + 0.08, 0.28, 0.95);
    const swing = inOut(prog(t, S.t0 + 0.3, S.t1 - 0.4));
    S.card.style.transform = `translateZ(0) rotateX(${lerp(...CARD_RX, swing)}deg) rotateY(${lerp(...CARD_RY, swing)}deg) rotateZ(${lerp(...CARD_RZ, swing)}deg) scale(${sc * lerp(...CARD_SCALE, swing)})`;
    const pts = [[S.lineAt, 0], ...S.nodes.map((n) => [n.at, n.f])];
    let f = pts[pts.length - 1][1];
    for (let i = 0; i < pts.length - 1; i++) { const [a, fa] = pts[i], [b, fb] = pts[i + 1]; if (t < b) { f = t < a ? 0 : lerp(fa, fb, inOut(prog(t, a, b))); break; } }
    S.line.style.strokeDasharray = `${S.L * f} ${S.L}`; S.line.style.opacity = t > S.lineAt ? 1 : 0;
    const hp = S.line.getPointAtLength(S.L * f);
    S.head.setAttribute("cx", hp.x); S.head.setAttribute("cy", hp.y); S.head.style.opacity = t > S.lineAt ? 1 : 0;
    S.clip.setAttribute("width", hp.x);
    let n = 0;
    S.nodes.forEach((N, i) => {
      const p = outCubic(prog(t, N.at - 0.04, N.at + 0.16)); if (t >= N.at - 0.04) n = i + 1;
      N.dot.setAttribute("r", 6 * p + (i === n - 1 ? 3 * (1 - prog(t, N.at, N.at + 0.3)) : 0)); N.dot.style.opacity = p > 0 ? 1 : 0;
      N.txt.style.fill = p > 0.5 ? "#16161a" : "#c4c4c8"; N.txt.style.fontWeight = p > 0.5 ? 700 : 400;
    });
    S.num.textContent = n; const lastAt = n ? S.nodes[n - 1].at : -9;
    S.num.style.color = S.unit.style.color = n ? "var(--ink)" : "#c8c8cc";
    S.num.style.transform = `scale(${1 + 0.1 * (1 - outCubic(prog(t, lastAt, lastAt + 0.22)))})`;
    const ta = time(s.tag && s.tag.at, S.t1 - 0.6), tp = outCubic(prog(t, ta, ta + 0.18));
    S.tag.style.opacity = s.tag ? tp : 0; S.tag.style.transform = `translateY(${(1 - tp) * 8}px)`;
  },
  target(S, name) { return name === "pill" ? posOf(S.pill) : name === "head" ? posOf(S.head) : name === "card" ? posOf(S.card) : null; },
};

// --- footage_cut（全屏素材）：大字不动，底下约 0.4 秒换一条素材 ---
KINDS.footage_cut = {
  light: false,
  async build(S, s) {
    S.el.innerHTML = `<canvas width="1920" height="1080" style="position:absolute;inset:0"></canvas>
      <div style="position:absolute;inset:0;background:radial-gradient(ellipse 70% 70% at 50% 50%,rgba(0,0,0,.18),rgba(0,0,0,.62))"></div>
      <div class="big" style="font-size:${s.size || 176}px;color:#fff;text-shadow:0 10px 44px rgba(0,0,0,.6),0 2px 8px rgba(0,0,0,.4)">${esc(s.word)}</div>
      ${s.badge ? `<div class="badge">${esc(s.badge)}</div>` : ""}`;
    S.cv = S.el.querySelector("canvas"); S.word = S.el.querySelector(".big");
    S.clips = []; for (const c of s.clips) S.clips.push({ v: await loadVideo(c.path), in: c.in || 0 });
    S.per = s.cut_every || CUT_EVERY;
  },
  render(t, S, s) {
    const sc = blurIn(S.word, t, S.t0 + 0.02, 0.24, 0.96); S.word.style.transform = `translateY(-50%) scale(${sc})`;
  },
  async media(t, S) {
    const u = Math.max(0, t - S.t0), k = Math.floor(u / S.per) % S.clips.length, c = S.clips[k];
    const vt = clamp(c.in + (u % S.per), 0, Math.max(0, c.v.duration - 0.05));
    await new Promise((res) => { c.v.addEventListener("seeked", res, { once: true }); c.v.currentTime = vt; });   // 每帧都 seek：解码路径一致
    const ctx = S.cv.getContext("2d"), h = 1920 * c.v.videoHeight / c.v.videoWidth;
    ctx.filter = FOOTAGE_FILTER; ctx.fillStyle = "#000"; ctx.fillRect(0, 0, 1920, 1080); ctx.drawImage(c.v, 0, (1080 - h) / 2, 1920, h);
  },
};

// --- card_stack（浅灰）：大字先出，身份卡一张张带模糊滑入，旧卡后退变糊，最后合成一张深色大卡 ---
KINDS.card_stack = {
  light: true,
  build(S, s) {
    const viz = (v) => v === "swatches" ? `<div class="viz sw">${["accent", "pink", "gold", "ink"].map((k) => `<b style="background:${TONES[k]}"></b>`).join("")}</div>`
      : v === "bars" ? `<div class="viz tl">${[[44, "#5854fa"], [72, "#d9d8fe"], [58, "#ececf0"], [100, "#5854fa"], [50, "#ececf0"], [80, "#d9d8fe"], [36, "#ececf0"]].map(([h, c]) => `<b style="height:${h}%;background:${c}"></b>`).join("")}</div>`
      : `<div class="viz lines"><u></u><u></u><u></u></div>`;
    S.el.innerHTML = `<div class="big" style="font-size:${(s.word && s.word.size) || 210}px;letter-spacing:10px">${esc(s.word && s.word.text)}</div><div class="persp">
      ${s.cards.map((c) => `<div class="role"><i style="background:${TONES[c.tone] || TONES.accent}">${esc(c.icon)}</i><h3>${esc(c.title)}</h3><p>${esc(c.desc)}</p>${viz(c.viz)}</div>`).join("")}
      ${s.merge ? `<div class="mega"><small>${esc(s.merge.kicker)}</small><h2>${esc(s.merge.title)}</h2><p>${esc(s.merge.desc)}</p>${s.merge.pill ? `<span>${esc(s.merge.pill)}</span>` : ""}</div>` : ""}</div>`;
    S.word = S.el.querySelector(".big"); S.roles = [...S.el.querySelectorAll(".role")]; S.mega = S.el.querySelector(".mega");
    S.at = s.cards.map((c) => time(c.at) - 0.06); S.mergeAt = s.merge ? time(s.merge.at) : null;
    if (s.cards.length > 4) throw new Error("card_stack 最多 4 张卡");
  },
  render(t, S, s) {
    if (s.word) { const sc = blurIn(S.word, t, time(s.word.at, S.t0 + 0.03), 0.22, 0.95); S.word.style.transform = `translateY(-50%) scale(${sc})`; blurOut(S.word, t, time(s.word.out, S.at[0] - 0.3), 0.18); }
    const n = S.roles.length, collapse = S.mergeAt == null ? 0 : inOut(prog(t, S.mergeAt - 0.04, S.mergeAt + 0.3));
    const tEnd = S.mergeAt ?? S.t1;
    const drift = lerp(-5, 3, inOut(prog(t, S.at[0], tEnd)));
    const stage = (j) => outQuint(prog(t, S.at[j], S.at[j] + SLIDE_S));
    S.roles.forEach((el, i) => {
      if (t < S.at[i]) { el.style.display = "none"; return; }
      el.style.display = "block";
      let [x, sc] = CARD_LAYOUT[i + 1][i]; let dim = 0;
      for (let j = i + 1; j < n; j++) { const p = stage(j); const L = CARD_LAYOUT[j + 1][i]; x = lerp(x, L[0], p); sc = lerp(sc, L[1], p); dim += p * (j === i + 1 ? 0.3 : 0.2); }
      const inP = outQuint(prog(t, S.at[i], S.at[i] + 0.4));
      x += (1 - inP) * SLIDE_DX; x = lerp(x, 0, collapse); sc = lerp(sc, MERGE_SCALE, collapse);
      el.style.opacity = inP * (S.mergeAt == null ? 1 : 1 - prog(t, S.mergeAt, S.mergeAt + 0.16));
      el.style.filter = `blur(${(1 - inP) * 16 + dim * 2.2 + collapse * 10}px)`;
      el.style.transform = `translateX(${x}px) translateZ(${i * 60}px) rotateX(5deg) rotateY(${drift + (i - (n - 1) / 2) * 4}deg) rotateZ(${lerp(-1.6, 1.2, prog(t, S.at[0], tEnd))}deg) scale(${sc})`;
      el.style.zIndex = 10 + i;
    });
    if (S.mega) { const on = t >= S.mergeAt + 0.02; S.mega.style.display = on ? "block" : "none";
      if (on) { const sc = blurIn(S.mega, t, S.mergeAt + 0.04, 0.3, 0.86); S.mega.style.transform = `rotateX(6deg) rotateY(${lerp(-7, 5, prog(t, S.mergeAt, S.t1))}deg) rotateZ(-1.6deg) scale(${sc * lerp(1, 1.04, prog(t, S.mergeAt, S.t1))})`; S.mega.style.zIndex = 20; } }
  },
  target(S, name) { const m = /^card:(\d+)$/.exec(name); if (m) return posOf(S.roles[+m[1]]); return name === "merge" && S.mega ? posOf(S.mega) : null; },
};

// --- gold_orbit（黑金）：缩略图绕圈、粒子汇向中心，圈换成数字滚动，落定炸开；点名的那张放大描金，其余褪暗 ---
KINDS.gold_orbit = {
  light: false,
  async build(S, s) {
    S.el.innerHTML = `<div class="orbit"></div><canvas class="pc" width="1920" height="1080"></canvas><div class="ring4"></div><div class="lab4">${esc(s.ring_label)}</div><div class="cap4">${esc(s.caption)}</div><div class="num4">0</div>${s.badge ? `<div class="badge">${esc(s.badge)}</div>` : ""}`;
    const orbit = S.el.querySelector(".orbit");
    await Promise.all(s.thumbs.map((p) => loadImg(p)));
    S.th = s.thumbs.map((p) => html(orbit, `<div class="th" style="background-image:url('${url(p)}')"></div>`));
    Object.assign(S, { ring: S.el.querySelector(".ring4"), lab: S.el.querySelector(".lab4"), cap: S.el.querySelector(".cap4"), num: S.el.querySelector(".num4"), pc: S.el.querySelector(".pc").getContext("2d") });
    S.n0 = time(s.number.at); S.n1 = time(s.number.land, S.n0 + 0.64); S.pick = s.pick ? { i: s.pick.index, at: time(s.pick.at) } : null;
  },
  render(t, S, s) {
    const K = S.th.length, u = t - S.t0;
    const pos = (i, tt) => { const a = (i / K) * Math.PI * 2 - Math.PI / 2 + (tt - S.t0) * ORBIT_SPIN + rnd(i) * 0.12; return [960 + Math.cos(a) * (ORBIT_RX + rnd(i + 20) * 90), 515 + Math.sin(a) * (ORBIT_RY + rnd(i + 40) * 45)]; };
    const swap = outCubic(prog(t, S.n0 + 0.1, S.n0 + 0.32));
    S.th.forEach((el, i) => {
      const [x, y] = pos(i, t); const p = outCubic(prog(u, rnd(i + 7) * 0.12, 0.3 + rnd(i + 7) * 0.12));
      const pick = S.pick && i === S.pick.i && t > S.pick.at;
      el.style.opacity = p * (pick ? 1 : lerp(1, OTHERS_FADE, swap)); el.style.filter = p >= 1 ? "none" : `blur(${(1 - p) * 12}px)`;
      el.style.transform = `translate(${x}px,${y}px) scale(${lerp(0.8, 1, p) * (pick ? 1 + 0.16 * outCubic(prog(t, S.pick.at, S.pick.at + 0.24)) : 1)})`;
      el.style.outline = pick ? "4px solid #f0c264" : "none"; el.style.outlineOffset = "3px"; el.style.boxShadow = pick ? "0 0 34px rgba(235,166,50,.8)" : "";
    });
    S.ring.style.opacity = (1 - swap) * prog(u, 0, 0.12); S.ring.style.transform = `scale(${lerp(1, 1.5, swap)})`;
    S.lab.style.opacity = (1 - swap * 1.6) * prog(u, 0, 0.12);
    S.num.style.opacity = swap; S.cap.style.opacity = outCubic(prog(t, S.n0 + 0.2, S.n0 + 0.5));
    const rp = outCubic(prog(t, S.n0 + 0.08, S.n1)); S.num.textContent = Math.round((s.number.to) * rp);
    S.num.style.transform = `scale(${1 + 0.05 * Math.sin(prog(t, S.n1, S.n1 + 0.24) * Math.PI)})`;
    S.num.style.filter = swap < 1 ? `blur(${(1 - swap) * 10}px)` : "none";
    const c = S.pc; c.clearRect(0, 0, 1920, 1080);
    for (let i = 0; i < PARTICLES; i++) {
      const src = pos(i % K, S.t0); const ph = (u * 0.9 + rnd(i)) % 1; const e = ph * ph; const k = rnd(i + 90) * 26 - 13;
      const x = lerp(src[0] + k * 3, 960, e), y = lerp(src[1] - k * 2, 540, e);
      const a = Math.sin(ph * Math.PI) * (1 - prog(t, S.n1 - 0.1, S.n1 + 0.1)) * prog(u, 0, 0.15);
      if (a > 0.01) { c.fillStyle = `rgba(245,205,120,${a})`; c.beginPath(); c.arc(x, y, 1.2 + rnd(i + 3) * 2, 0, 7); c.fill(); }
    }
    const b = prog(t, S.n1, S.n1 + 0.95);
    if (b > 0 && b < 1) for (let i = 0; i < BURST; i++) {
      const ang = rnd(i + 200) * 6.283, sp = 170 + rnd(i + 300) * 520, d = outCubic(b) * sp;
      c.fillStyle = `rgba(250,220,150,${(1 - b) * (0.5 + rnd(i) * 0.5)})`; c.beginPath(); c.arc(960 + Math.cos(ang) * d * 1.25, 540 + Math.sin(ang) * d * 0.72, 1 + rnd(i + 8) * 2.2, 0, 7); c.fill();
    }
  },
};

// --- swap_words（浅灰）：模糊转清晰换字、留空档；最后章节式落版 ---
KINDS.swap_words = {
  light: true,
  build(S, s) {
    S.words = s.words.map((w) => ({ w, at: time(w.at), el: html(S.el, `<div class="big ${w.grad ? "grad" : ""}" style="font-size:${w.size || 192}px">${esc(w.text)}</div>`) }));
    if (s.end) { S.end = html(S.el, `<div class="endt"><small>${esc(s.end.kicker)}</small><h1>${esc(s.end.title)}</h1><em>${esc(s.end.sub)}</em></div>`); S.endAt = time(s.end.at); }
  },
  render(t, S, s) {
    S.words.forEach((W, i) => {
      const next = S.words[i + 1] ? S.words[i + 1].at : S.endAt != null ? S.endAt - 0.04 : null;
      const sc = blurIn(W.el, t, W.at, 0.24, 0.96); W.el.style.transform = `translateY(-50%) scale(${sc})`;
      if (next != null) blurOut(W.el, t, next - 0.1, 0.22);
    });
    if (S.end) { const se = blurIn(S.end, t, S.endAt + 0.04, 0.28, 0.97); S.end.style.transform = `translateY(-52%) scale(${se})`; }
  },
  target(S, name) { const m = /^word:(\d+)$/.exec(name); return m ? posOf(S.words[+m[1]].el) : null; },
};

// ============================================================================
// 建段
// ============================================================================
const SECS = [];
for (const [i, s] of C.sections.entries()) {
  const K = KINDS[s.kind]; if (!K) throw new Error("没有这种段：" + s.kind);
  const el = document.createElement("div"); el.className = "skin " + (K.light ? "light" : "dark"); stage.insertBefore(el, before);
  SECS.push({ i, s, K, el, t0: time(s.start, 0) });
}
SECS.forEach((S, i) => (S.t1 = i + 1 < SECS.length ? SECS[i + 1].t0 : DUR));
for (const S of SECS) await S.K.build(S, S.s);
await document.fonts.ready;
for (const S of SECS) if (S.K.layoutAfterFonts) { S.el.style.display = "block"; S.K.layoutAfterFonts(S); S.el.style.display = "none"; }
$("mark").textContent = C.mark || "";

// 光标：[{at, to: [x,y] 或 "段号:目标"（pill / head / card / card:N / merge / word:N）, dur}]；点击 clicks: [时间]
const CUR = (C.cursor || []).map((k) => ({ at: time(k.at), to: k.to, dur: k.dur ?? (k.move === false ? 0 : CURSOR_MOVE_S) }));
const CLICKS = (C.clicks || []).map((c) => time(c));
function resolve(to) {
  if (Array.isArray(to)) return to;
  const m = /^(\d+):(.+)$/.exec(to); if (!m) throw new Error("光标目标写法不对：" + to);
  const S = SECS[+m[1]]; const was = S.el.style.display; S.el.style.display = "block";
  const p = S.K.target && S.K.target(S, m[2]); S.el.style.display = was;
  if (!p) throw new Error("光标目标找不到：" + to); return p;
}
function curPos(t) {
  let p = null;
  for (const k of CUR) { if (t < k.at) break; const tgt = resolve(k.to); p = p && k.dur ? [lerp(p[0], tgt[0], inOut(prog(t, k.at, k.at + k.dur))), lerp(p[1], tgt[1], inOut(prog(t, k.at, k.at + k.dur)))] : tgt; }
  return p;
}
// 字幕：captions 优先；否则按逐字时间在标点处断句
const SUBS = C.captions ? C.captions.map((c) => [time(c.t0), time(c.t1), c.text]) : (() => {
  const out = []; let cur = null;
  for (const c of CHARS) { if ("，。：？、！；,.?!;".includes(c.ch)) { if (cur) { out.push(cur); cur = null; } continue; } if (!cur) cur = [c.t0, c.t1, ""]; cur[2] += c.ch; cur[1] = c.t1 + 0.1; }
  if (cur) out.push(cur); return out;
})();

// ============================================================================
// 逐帧
// ============================================================================
window.sceneInfo = { duration: DUR, fps: C.fps || 30, width: OUT_W, height: OUT_H, sections: SECS.map((S) => ({ kind: S.s.kind, start: +S.t0.toFixed(3), end: +S.t1.toFixed(3) })) };
window.renderAt = async function (t) {
  t = clamp(t, 0, DUR - 1 / 60);
  const cur = [...SECS].reverse().find((S) => t >= S.t0) || SECS[0];
  SECS.forEach((S) => (S.el.style.display = S === cur ? "block" : "none"));
  cur.K.render(t, cur, cur.s);
  const light = cur.K.light;
  ["dots", "dots2", "cursor"].forEach((id) => ($(id).style.display = light ? "block" : "none"));
  const p = light ? curPos(t) : null;
  if (p) {
    const [x, y] = p; $("cursor").style.transform = `translate(${x}px,${y}px)`;
    const m = `radial-gradient(circle ${DOTS_R}px at ${x}px ${y}px,#000 0%,rgba(0,0,0,.5) 45%,transparent 100%)`;
    $("dots").style.webkitMaskImage = m; $("dots").style.maskImage = m;
    const ck = CLICKS.filter((c) => t >= c && t < c + CLICK_S).pop();
    if (ck !== undefined) { const q = outCubic(prog(t, ck, ck + CLICK_S)); const rg = $("rg"); rg.style.display = "block"; rg.style.left = x + 6 + "px"; rg.style.top = y + 6 + "px"; rg.style.transform = `scale(${lerp(0.4, 2.1, q)})`; rg.style.opacity = 1 - q; }
    else $("rg").style.display = "none";
  } else { $("rg").style.display = "none"; $("cursor").style.display = "none"; $("dots").style.display = "none"; }
  const sub = SUBS.find(([a, b]) => t >= a && t < b), se = $("sub");
  se.textContent = sub ? sub[2] : ""; se.style.color = light ? SUB_LIGHT : SUB_DARK; se.style.textShadow = light ? "none" : "0 1px 4px rgba(0,0,0,.7)";
  se.style.opacity = sub ? Math.min(prog(t, sub[0], sub[0] + 0.1), 1 - prog(t, sub[1] - 0.08, sub[1])) : 0;
  $("mark").style.color = light ? MARK_LIGHT : MARK_DARK;
  if (cur.K.media) await cur.K.media(t, cur);
};
await window.renderAt(0);
window.ready = true;
