// 版面检查：渲染 v1 之前跑。不截图、不出视频，逐帧调 window.renderAt(t)，只算位置，报四类问题：
//   1. 画布文字超出贴图（任何模板都查）：fillText / strokeText 画出的字超出所在画布的左右边，比如旗标把哈希末位裁掉。
//   2. 页面文字出屏（任何模板都查）：DOM 里看得见的文字有一部分在画面外。
//   3. 主体出画（模板提供 window.layout() 时）：角色、标签一部分在画面外；或角色正在表演（must_show）却整个不在画面里。
//   4. 压字幕（同上）：角色、标签和正在显示的字幕框重叠。
// 用法（在复制好的模板 / 工程目录里已经 npm install 过）：
//   node <本Skill>/scripts/layout_check.mjs <模板或工程目录> [--content film/content.json] [--pack] [--step 3]
//        [--query "a=1&b=2"] [--out verify/layout.json] [--duration 秒 --fps 30] [--min 0.3]
//   --min：问题持续不到这么多秒就不报（甩镜、快推时一闪而过的出画看不出来），默认 0.3
// 退出码：0 没发现问题；1 有问题（看 --out 写出的 JSON 和打印的时间段）；2 页面起不来。
// window.layout() 约定：返回 [{id, kind: "actor"|"label"|"caption", box: [x0, y0, x1, y1], must_show?}]，
// 坐标是画面像素（和 sceneInfo.width/height 同一套），只列这一帧看得见的东西。
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { createRequire } from "node:module";
import { pathToFileURL } from "node:url";

const argv = process.argv.slice(2); const opt = {}; const pos = [];
for (let i = 0; i < argv.length; i++) { if (argv[i] === "--pack") opt.pack = true; else if (argv[i].startsWith("--")) opt[argv[i].slice(2)] = argv[++i]; else pos.push(argv[i]); }
if (!pos[0]) { console.log("用法：node layout_check.mjs <模板或工程目录> [--content film/content.json] [--pack] [--step 3]"); process.exit(2); }
const DIR = path.resolve(pos[0]);
const STEP = Math.max(1, Number(opt.step || 3));
const EDGE = 8, TEXT_EDGE = 3, OVERLAP = 0.02;

let puppeteer;
try {
  const req = createRequire(path.join(DIR, "package.json"));
  const mod = await import(pathToFileURL(req.resolve("puppeteer-core")).href);
  puppeteer = mod.default || mod;
} catch (e) { console.log(`在 ${DIR} 找不到 puppeteer-core：先在这个目录 npm install`); process.exit(2); }

let query = opt.query;
if (query == null) {
  const content = opt.content || (fs.existsSync(path.join(DIR, "example", "content.json")) ? "example/content.json" : null);
  query = [content ? `content=${encodeURIComponent(content.split(path.sep).join("/"))}` : "", opt.pack ? "ed=pack&pkg=1" : ""].filter(Boolean).join("&");
}

const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".svg": "image/svg+xml", ".css": "text/css", ".woff2": "font/woff2", ".woff": "font/woff", ".ttf": "font/ttf", ".otf": "font/otf", ".mp4": "video/mp4", ".wav": "audio/wav", ".mp3": "audio/mpeg" };
const server = http.createServer((req, res) => {
  const p = path.join(DIR, decodeURIComponent(req.url.split("?")[0]));
  if (!p.startsWith(DIR) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(p).toLowerCase()] || "application/octet-stream" });
  fs.createReadStream(p).pipe(res);
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));

// 画布文字护栏：页面脚本运行前装上，建贴图时画的字也算（first 记成 build）
const TEXT_GUARD = () => {
  const seen = new Map(); window.__textOverflow = seen; window.__layoutT = "build";
  const wrap = (proto, name) => {
    const orig = proto && proto[name]; if (!orig) return;
    proto[name] = function (text, x, y, maxWidth) {
      try {
        if (maxWidth === undefined && this.canvas && text != null && this.globalAlpha > 0.02) {
          const s = String(text).trim();
          if (s) {
            const w = this.measureText(String(text)).width, al = this.textAlign;
            const left = al === "center" ? x - w / 2 : al === "right" || al === "end" ? x - w : x;
            const m = this.getTransform ? this.getTransform() : { a: 1, b: 0, c: 0, e: 0 };
            if (Math.abs(m.b) < 1e-6 && Math.abs(m.c) < 1e-6) {
              const L = m.a * left + m.e, R = m.a * (left + w) + m.e, cw = this.canvas.width;
              const over = Math.max(0, -L, R - cw);
              const key = s + "|" + this.canvas.width + "x" + this.canvas.height;
              if (over > 3 && !seen.has(key)) seen.set(key, { text: s.slice(0, 60), canvas: `${this.canvas.width}x${this.canvas.height}`, over: Math.round(over), first: window.__layoutT });
            }
          }
        }
      } catch (e) { /* 护栏自己出错不影响渲染 */ }
      return orig.apply(this, arguments);
    };
  };
  wrap(window.CanvasRenderingContext2D && CanvasRenderingContext2D.prototype, "fillText");
  wrap(window.CanvasRenderingContext2D && CanvasRenderingContext2D.prototype, "strokeText");
  wrap(window.OffscreenCanvasRenderingContext2D && OffscreenCanvasRenderingContext2D.prototype, "fillText");
};

const DOM_TEXT = () => {
  const W = innerWidth, H = innerHeight, out = [];
  for (const el of document.body.querySelectorAll("*")) {
    if (![...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
    let a = el, op = 1, hidden = false;
    while (a && a !== document.documentElement) { const cs = getComputedStyle(a); if (cs.display === "none" || cs.visibility === "hidden") { hidden = true; break; } op *= +cs.opacity; a = a.parentElement; }
    if (hidden || op < 0.02) continue;
    const r = el.getBoundingClientRect(); if (r.width < 1 || r.height < 1) continue;
    if (r.right <= 0 || r.left >= W || r.bottom <= 0 || r.top >= H) continue;
    const over = Math.max(0, -r.left, r.right - W, -r.top, r.bottom - H);
    if (over > 3) out.push({ id: el.id ? `#${el.id}` : el.tagName.toLowerCase() + (el.className && typeof el.className === "string" ? "." + el.className.split(" ")[0] : ""), text: el.textContent.trim().slice(0, 40), over: Math.round(over) });
  }
  return out;
};

const launch = { headless: "new", args: ["--hide-scrollbars", "--force-color-profile=srgb", "--font-render-hinting=none", "--enable-gpu", "--ignore-gpu-blocklist", ...(process.platform === "win32" ? ["--use-angle=d3d11"] : [])] };
if (process.env.CHROME_PATH) launch.executablePath = process.env.CHROME_PATH; else launch.channel = "chrome";
const browser = await puppeteer.launch(launch);
const done = async (code) => { await browser.close(); server.close(); process.exit(code); };
const page = await browser.newPage();
page.on("pageerror", (e) => console.log("[页面错误]", e.message));
await page.evaluateOnNewDocument(TEXT_GUARD);
let size = { width: 1920, height: 1080 };
try { const cfile = opt.content || "example/content.json"; const meta = JSON.parse(fs.readFileSync(path.join(DIR, cfile), "utf8")).meta || {}; size = { width: meta.width || 1920, height: meta.height || 1080 }; } catch (e) { /* 没有 content.json 的模板用默认尺寸 */ }
await page.setViewport({ ...size, deviceScaleFactor: 1 });
const origin = ["http", "//127.0.0.1"].join(":") + ":" + server.address().port;
await page.goto(`${origin}/index.html${query ? "?" + query : ""}`, { waitUntil: "networkidle0", timeout: 120000 });
try {
  await page.waitForFunction("!!window.buildError || window.ready === true || (typeof window.renderAt === 'function' && !!window.sceneInfo)", { timeout: 120000 });
} catch (e) { console.log("页面没有就绪（等不到 window.ready / renderAt）"); await done(2); }
const err = await page.evaluate(() => window.buildError); if (err) { console.log("页面报错：", err); await done(2); }
const info = (await page.evaluate(() => window.sceneInfo)) || {};
const fps = Number(opt.fps || info.fps || 30), duration = Number(opt.duration || info.duration);
const W = info.width || size.width, H = info.height || size.height;
if (!duration) { console.log("不知道片长：模板没有 window.sceneInfo.duration，请加 --duration 秒"); await done(2); }
const hasLayout = await page.evaluate(() => typeof window.layout === "function");

const hits = []; const total = Math.round(duration * fps); const t0 = Date.now();
const area = (b) => Math.max(0, b[2] - b[0]) * Math.max(0, b[3] - b[1]);
const inter = (a, b) => [Math.max(a[0], b[0]), Math.max(a[1], b[1]), Math.min(a[2], b[2]), Math.min(a[3], b[3])];
const frames = []; for (let f = 0; f < total; f += STEP) frames.push(f); if (frames[frames.length - 1] !== total - 1) frames.push(total - 1);
for (const f of frames) {
  const t = f / fps;
  await page.evaluate(async (t) => { window.__layoutT = +t.toFixed(3); await window.renderAt(t); }, t);
  for (const d of await page.evaluate(DOM_TEXT)) hits.push({ f, issue: "页面文字出屏", id: d.id, detail: `「${d.text}」超出 ${d.over}px` });
  if (!hasLayout) continue;
  const items = await page.evaluate(() => window.layout()) || [];
  const caps = items.filter((i) => i.kind === "caption" && Array.isArray(i.box));
  for (const it of items) {
    if (it.kind === "caption" || !Array.isArray(it.box)) continue;
    const b = it.box, vis = inter(b, [0, 0, W, H]);
    if (area(vis) <= 0) { if (it.must_show) hits.push({ f, issue: "表演时不在画面里", id: it.id, detail: "正在表演（问号、气泡、落位）却整个在画外" }); continue; }
    const over = Math.max(0, -b[0], b[2] - W, -b[1], b[3] - H);
    if (over > EDGE) hits.push({ f, issue: "出画", id: it.id, detail: `超出画面 ${Math.round(over)}px` });
    for (const c of caps) { const o = area(inter(b, c.box)); if (o > OVERLAP * area(b)) hits.push({ f, issue: "压字幕", id: it.id, detail: `和字幕重叠 ${Math.round((100 * o) / area(b))}%` }); }
  }
}
const textOverflow = [...(await page.evaluate(() => [...window.__textOverflow.values()]))];

// 同一问题、同一对象、相邻采样帧合并成时间段
const spans = [];
for (const h of hits) {
  const last = spans.find((s) => s.issue === h.issue && s.id === h.id && h.f - s.toF <= STEP * 1.5);
  if (last) { last.toF = h.f; last.detail = h.detail; } else spans.push({ issue: h.issue, id: h.id, fromF: h.f, toF: h.f, detail: h.detail });
}
// 甩镜、快推时一闪而过的出画看不出来：短于 --min 秒（默认 0.3）的时间段不报，"表演时不在画面里"也一样
const MIN = Number(opt.min ?? 0.3);
const brief = spans.filter((s) => (s.toF - s.fromF + STEP) / fps < MIN).length;
spans.splice(0, spans.length, ...spans.filter((s) => (s.toF - s.fromF + STEP) / fps >= MIN));
const fmt = (f) => (f / fps).toFixed(2);
const result = {
  ignored_brief_spans: brief, min_span_s: MIN,
  ok: !spans.length && !textOverflow.length, dir: DIR, edition: opt.pack ? "pack" : "full", samples: frames.length, step: STEP, fps,
  has_layout: hasLayout, seconds: +((Date.now() - t0) / 1000).toFixed(1),
  spans: spans.map((s) => ({ issue: s.issue, id: s.id, from: +fmt(s.fromF), to: +fmt(s.toF), detail: s.detail })),
  text_overflow: textOverflow,
};
const out = path.resolve(opt.out || path.join(DIR, "out", `layout${opt.pack ? "_pack" : ""}.json`));
fs.mkdirSync(path.dirname(out), { recursive: true }); fs.writeFileSync(out, JSON.stringify(result, null, 1));
console.log(`版面检查：${frames.length} 个采样帧，用时 ${result.seconds} 秒${hasLayout ? "" : "（模板没有 window.layout()，只查文字）"}；短于 ${MIN} 秒的 ${brief} 段没报`);
for (const s of result.spans) console.log(`  ${s.from}–${s.to} s  ${s.issue}  ${s.id}：${s.detail}`);
for (const o of textOverflow) console.log(`  画布文字超出贴图  「${o.text}」在 ${o.canvas} 的画布上超出 ${o.over}px（首次 ${o.first}${o.first === "build" ? "" : " s"}）`);
console.log(result.ok ? "没发现问题" : `发现问题，详情写在 ${out}`);
await done(result.ok ? 0 : 1);
