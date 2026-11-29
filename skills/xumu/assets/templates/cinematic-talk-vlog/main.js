// 暗调对谈跳切 vlog（cinematic-talk-vlog）模板 · 引擎
// 来自样片《电离层为什么重要》v2.1 的 render.py：时间轴、字幕层、预告、标题卡、章节卡、角标原样搬过来，
// 内容全部从 content.json 读。画面层（读素材、裁切、漂移、调色、B-roll）在 compose.py，它用的风格常量也定义在这里的 PICTURE，
// 由 render.mjs 连同时间轴一起写进 plan.json 交给 compose.py，所以风格只有这一处。
// window.renderAt(t) 只由 t 决定：同一个 t 永远画出同一张透明字幕层。

// ===================== 风格常量（对应 style.json） =====================
// spec.captions.running.font / spec.fonts.body：粗宋体，Noto Serif SC 800
const FONT_STACK = '"Noto Serif SC", "Source Han Serif SC", "Source Han Serif CN", "Songti SC", "SimSun", serif';
const WEIGHT = 800;
// spec.palette：字只用白和红，红 #F90102 只给预告和标题卡（spec.captions.emphasis.color）
const WHITE = [255, 255, 255];
const RED = [249, 1, 2];
// spec.captions.running：底部居中单行，88 px，白、细黑边 + 柔影、无底框
const RUN = { size: 88, x: 0.5, baseline: 1030 };
const TEXT_STROKE = { width: 2, color: 'rgb(10,8,6)' };          // stroke：细黑边约 2 px
const TEXT_SHADOW = { blur: 5, dy: 4, opacity: 0.8 };            // shadow：柔和黑影，模糊约 5 px，略向下
// spec.captions.emphasis.position：预告左对齐阶梯两行，白 104 / 红 140（样片实测值，style.json 写的是参考片 110 / 150）
const STAIR = { x: 186, base1: 820, base2: 968, white: 104, red: 140, step2: 0.62, right_margin: 120 };
// spec.captions.emphasis：标题卡黑底居中，行距 150，块心 y 520，默认字号 112；文字 11 帧线性淡出（帧数在 content 里给）
const TITLE = { cy: 520, step: 150, size: 112 };
// signature_moves NO.n 章节卡：左上两行，NO.n 150 px、小标题 110 px，无描边无影
const CHAPTER = { x: 210, no_base: 330, no_size: 150, title_base: 470, title_size: 110 };
// content.attribution：右上出处角标，36 px、半透明黑底圆角
const BADGE = { right: 56, top: 62, size: 36, weight: 600, pad_x: 14, pad_y: 10, radius: 6, bg: 'rgba(0,0,0,0.51)', fg: 'rgba(255,255,255,0.88)', hide_after_chapter: 10 };
// 随包版占位块上的说明字
const PLACEHOLDER_TEXT = { size: 50, weight: 700, x: 0.5, y: 385, color: 'rgb(200,196,188)' };

// 画面层风格常量（compose.py 用），对应 spec.brief.material / camera 与 presenter.notes
const PICTURE = {
  grade: { gamma: 1.12, gain: [1.07, 0.99, 0.82] },                 // 暗暖调：压蓝、略提红，中间调压暗
  vignette: { cx: 0.60, cy: 0.42, rx: 0.58, ry: 0.80, depth: 0.42, pow: 1.1, left_base: 0.55, left_ramp: 0.30 }, // 四角压暗 + 左侧再压暗
  drift: { amp: 0.035, x: [[0.55, 2.6, 1], [0.3, 1.15, 2], [0.15, 5.3, 4]], y_scale: 0.45, y: [[0.6, 2.1, 3], [0.4, 0.9, 1]] }, // 手持漂移约 ±3.5% 画宽
  unsharp: { radius: 2, percent: 55, threshold: 2 },
  shot_bg: [24, 20, 15],                                            // 网页截图垫的暗暖底（spec.broll.relation）
  shot_darken: [0.80, 0.76, 0.66],                                  // 截图裁片整体压暗偏暖，字不改
  shot_highlight: [254, 238, 158],                                  // 原句标注：色板内台灯琥珀 #FEEE9E 乘色
  placeholder_rect: [118, 170, 118, 600],                           // 随包版占位块 [左, 上, 右边距, 下]，不碰字幕区
  placeholder_fill: [52, 48, 42],
};

// 声音风格常量（compose.py 用），对应 spec.sound
const SOUND = {
  sr: 48000,
  gate: { thr_db: -40, range_db: -17, att: 0.005, rel: 0.12, hold: 0.06 },   // 停顿底噪压回约 −45 dBFS
  master: 'acompressor=threshold=-24dB:ratio=3:attack=5:release=80:makeup=1,volume=15dB,alimiter=limit=0.84:level=false:attack=3:release=60',
  final_limit: 'alimiter=limit=0.78:level=false:attack=1:release=50',
  sfx_over_speech_db: 3,      // 章节卡音效第一个 50 ms 比说话中位响约 3 dB
  sfx_pre_silence_s: 0.05,    // 卡前 50 ms 数字静音
  edge_ramp_s: 0.006,         // 每段原声首尾 6 ms 斜坡，防咔嗒
};

// ===================== 时间轴 =====================
let C = null, PLAN = null;
const rnd = x => Math.floor(x + 0.5);

function buildPlan(content) {
  const fps = content.fps, [W, H] = content.size;
  const segs = []; let cursor = 0;
  for (const s0 of content.segments) {
    const s = JSON.parse(JSON.stringify(s0));
    s.n = s.kind === 'talk' ? rnd((s.src[1] - s.src[0]) * fps) : s.frames;
    s.f0 = cursor; cursor += s.n; segs.push(s);
  }
  return { fps, W, H, nframes: cursor, duration: cursor / fps, segments: segs, picture: PICTURE, sound: SOUND };
}

function segIndexAt(f) {
  const S = PLAN.segments;
  for (let i = 0; i < S.length; i++) if (S[i].f0 <= f && f < S[i].f0 + S[i].n) return i;
  return S.length - 1;
}

// 某一帧的画面主类型和淡入淡出（和 compose.py 的同名逻辑一致；字幕层不跟着淡）
function pictureAlpha(s, k) {
  let a = 1;
  const b0 = s.black_first || 0;
  if (s.black_first && k < s.black_first) a = 0;
  else if (s.fade_in && k < b0 + s.fade_in) a = Math.min(a, (k - b0 + 1) / (s.fade_in + 1));
  if (s.fade_out && k >= s.n - s.fade_out) a = Math.min(a, (s.n - k - 1) / s.fade_out);
  return a;
}

function activeBroll(s, tSrc) {
  let hit = null;
  for (const b of s.broll || []) if (b.from - 1e-6 <= tSrc && tSrc < b.to - 1e-6) hit = b;
  return hit;
}

function subAt(s, tSrc) {
  let cur = null; const lead = (s.sub_lead || 0) / PLAN.fps;
  for (const sb of s.subs || []) if (tSrc + 1e-6 >= sb.at - lead) cur = sb;
  return cur;
}

// 一帧字幕层的“状态”：纯数据，renderAt 按它画，render.mjs 按它去重
function stateAt(t) {
  const fps = PLAN.fps, f = Math.min(PLAN.nframes - 1, Math.max(0, rnd(t * fps)));
  const i = segIndexAt(f), s = PLAN.segments[i], k = f - s.f0, prev = i > 0 ? PLAN.segments[i - 1] : null;
  const st = { f, seg: s.id, kind: s.kind, layers: [] };
  if (s.kind === 'talk') {
    const tSrc = s.src[0] + k / fps, alpha = pictureAlpha(s, k);
    const b = activeBroll(s, tSrc);
    const talkAsset = C.assets[s.asset || C.talk_asset] || {};
    let badge = talkAsset.badge || '';
    if (b) {
      const a = C.assets[b.asset] || {};
      const pack = C.edition === 'pack' && a.pack_text && a.kind === 'real_screenshot';
      badge = pack ? '示意' : (a.badge || '');
      if (pack) st.layers.push(['placeholder', a.pack_text]);
    }
    const ch = s.chapter, cs = prev && prev.chapter_start;
    if (ch && k < ch.frames) st.layers.push(['chapter', ch.no, ch.title]);
    if (cs && prev.n + k < cs.frames) st.layers.push(['chapter', cs.no, cs.title]);
    const busy = (ch && k < ch.frames + BADGE.hide_after_chapter) || (cs && prev.n + k < cs.frames + BADGE.hide_after_chapter);
    if (badge && !busy && alpha >= 1) st.layers.push(['badge', badge]);
    const sb = subAt(s, tSrc);
    if (sb) {
      if (sb.mode === 'stair') st.layers.push(['stair', sb.l1, sb.l2, sb.red || [], tSrc + 1e-6 >= sb.l2_at]);
      else if (sb.text) st.layers.push(['run', sb.text]);
    }
  } else if (s.kind === 'title') {
    let a;
    if (k < s.hold) a = 1; else if (k < s.hold + s.text_fade) a = 1 - (k - s.hold + 1) / s.text_fade; else a = 0;
    if (a > 0) st.layers.push(['title', s.lines, Math.round(a * 1000) / 1000]);
  } else if (s.kind === 'black') {
    const cs = s.chapter_start;
    if (cs) st.layers.push(['chapter', cs.no, cs.title]);
  }
  return st;
}

// ===================== 画字 =====================
const cv = document.getElementById('c'), g = cv.getContext('2d');
const fontOf = (size, w = WEIGHT) => `${w} ${size}px ${FONT_STACK}`;
const rgb = c => `rgb(${c[0]},${c[1]},${c[2]})`;
let tmp = null, sil = null;

// spans: [[text, color, size]]，同一基线从 (x, y) 往右排；描边 + 填充，再在下面垫柔影
function measure(spans) { return spans.map(([tx, , sz]) => { g.font = fontOf(sz); return g.measureText(tx).width; }); }
function drawSpans(spans, x, y, anchor = 'left') {
  const widths = measure(spans), total = widths.reduce((a, b) => a + b, 0);
  if (anchor === 'center') x -= total / 2;
  const L = tmp.getContext('2d'); L.clearRect(0, 0, PLAN.W, PLAN.H);
  L.textBaseline = 'alphabetic'; L.textAlign = 'left'; L.lineJoin = 'round';
  let xx = x;
  spans.forEach(([tx, col, sz], i) => {
    L.font = fontOf(sz);
    L.lineWidth = TEXT_STROKE.width * 2; L.strokeStyle = TEXT_STROKE.color; L.strokeText(tx, xx, y);
    L.fillStyle = rgb(col); L.fillText(tx, xx, y);
    xx += widths[i];
  });
  const S = sil.getContext('2d'); S.clearRect(0, 0, PLAN.W, PLAN.H);
  S.globalCompositeOperation = 'source-over'; S.drawImage(tmp, 0, 0);
  S.globalCompositeOperation = 'source-in'; S.fillStyle = '#000'; S.fillRect(0, 0, PLAN.W, PLAN.H);
  S.globalCompositeOperation = 'source-over';
  g.save(); g.globalAlpha = TEXT_SHADOW.opacity; g.filter = `blur(${TEXT_SHADOW.blur}px)`; g.drawImage(sil, 0, TEXT_SHADOW.dy); g.restore();
  g.drawImage(tmp, 0, 0);
  return total;
}

function splitRed(text, reds, base, size, redSize) {
  const out = []; let i = 0;
  const hitAt = j => reds.find(r => r && text.startsWith(r, j));
  while (i < text.length) {
    const h = hitAt(i);
    if (h) { out.push([h, RED, redSize]); i += h.length; }
    else { let j = i; while (j < text.length && !hitAt(j)) j++; out.push([text.slice(i, j), base, size]); i = j; }
  }
  return out;
}

const DRAW = {
  run(text) { drawSpans([[text, WHITE, RUN.size]], PLAN.W * RUN.x, RUN.baseline, 'center'); },
  stair(l1, l2, reds, show2) {
    const w1 = drawSpans(splitRed(l1, reds, WHITE, STAIR.white, STAIR.red), STAIR.x, STAIR.base1);
    if (show2) {
      const spans = splitRed(l2, reds, WHITE, STAIR.white, STAIR.red), tw = measure(spans).reduce((a, b) => a + b, 0);
      const x2 = Math.min(STAIR.x + w1 * STAIR.step2, PLAN.W - STAIR.right_margin - tw);
      drawSpans(spans, x2, STAIR.base2);
    }
  },
  chapter(no, title) {
    g.save(); g.fillStyle = rgb(WHITE); g.textBaseline = 'alphabetic'; g.textAlign = 'left';
    g.font = fontOf(CHAPTER.no_size); g.fillText(no, CHAPTER.x, CHAPTER.no_base);
    g.font = fontOf(CHAPTER.title_size); g.fillText(title, CHAPTER.x, CHAPTER.title_base);
    g.restore();
  },
  badge(text) {
    g.save(); g.font = fontOf(BADGE.size, BADGE.weight); g.textAlign = 'right'; g.textBaseline = 'top';
    const m = g.measureText(text), x2 = PLAN.W - BADGE.right, x1 = x2 - m.width, y1 = BADGE.top, y2 = BADGE.top + BADGE.size;
    g.fillStyle = BADGE.bg; g.beginPath();
    g.roundRect(x1 - BADGE.pad_x, y1 - BADGE.pad_y, (x2 - x1) + 2 * BADGE.pad_x, (y2 - y1) + 2 * BADGE.pad_y, BADGE.radius); g.fill();
    g.fillStyle = BADGE.fg; g.fillText(text, x2, y1);
    g.restore();
  },
  title(lines, a) {
    g.save(); g.globalAlpha = a; g.textAlign = 'center'; g.textBaseline = 'middle';
    const y0 = TITLE.cy - TITLE.step * (lines.length - 1) / 2;
    lines.forEach((L, i) => { g.font = fontOf(L.size || TITLE.size); g.fillStyle = rgb(L.red ? RED : WHITE); g.fillText(L.t, PLAN.W / 2, y0 + i * TITLE.step); });
    g.restore();
  },
  placeholder(text) {
    g.save(); g.font = fontOf(PLACEHOLDER_TEXT.size, PLACEHOLDER_TEXT.weight); g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillStyle = PLACEHOLDER_TEXT.color; g.fillText(text, PLAN.W * PLACEHOLDER_TEXT.x, PLACEHOLDER_TEXT.y); g.restore();
  },
};
// 叠放顺序和样片一致：占位说明 → 章节标签 → 角标 → 字幕
const ORDER = ['placeholder', 'chapter', 'badge', 'stair', 'run', 'title'];

function renderAt(t) {
  const st = stateAt(t);
  g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, PLAN.W, PLAN.H);
  for (const kind of ORDER) for (const L of st.layers) if (L[0] === kind) DRAW[kind](...L.slice(1));
  return st;
}

async function loadContent(content) {
  C = content; PLAN = buildPlan(content);
  cv.width = PLAN.W; cv.height = PLAN.H;
  tmp = document.createElement('canvas'); tmp.width = PLAN.W; tmp.height = PLAN.H;
  sil = document.createElement('canvas'); sil.width = PLAN.W; sil.height = PLAN.H;
  // 把全片用到的字先加载好，再宣布就绪（粗宋体 800 / 角标 600 / 占位 700）
  const all = JSON.stringify(content.segments) + JSON.stringify(Object.values(content.assets || {}).map(a => [a.badge, a.pack_text])) + 'NO0123456789.示意';
  for (const w of [WEIGHT, BADGE.weight, PLACEHOLDER_TEXT.weight]) await document.fonts.load(`${w} 100px ${FONT_STACK}`, all);
  window.PLAN = PLAN; window.READY = true;
  return PLAN;
}

window.loadContent = loadContent;
window.renderAt = renderAt;
window.overlayKey = t => JSON.stringify(stateAt(t).layers);
// 不经 render.mjs 直接打开页面预览：?content=example/content.json&t=3.2
(async () => {
  const q = new URLSearchParams(location.search);
  if (q.get('content')) { await loadContent(await fetch(q.get('content')).then(r => r.json())); renderAt(+(q.get('t') || 0)); }
})();
