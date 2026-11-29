// 逐帧渲染：本地静态服务器 + 无头 Chrome，按时间 t 调 window.renderAt(t) 截图，管道给 ffmpeg。
// 服务根是模板目录；content.json 和素材都要放在模板目录里面（素材路径相对 content.json）。
//
//   node render.mjs prep   [--content example/content.json] [--force]   把视频槽（含主播视频）切成 .cache/frames/<id>/ 帧序列
//   node render.mjs still  <t1,t2,...> [--content …] [--out 目录]        单帧 PNG（默认 <content 目录>/out/stills/）
//   node render.mjs video  [from] [to] [--content …] [--out 文件.mp4]   整片或一段 → mp4；content.audio.track 有就一起封装
//   node render.mjs sheet  <step> [from] [to] [--content …]             每 step 秒一帧拼成一张检查图
//   node render.mjs check  [--content …] [--at t]                       确定性：同一帧渲两次 + 乱序再渲，比 SHA256
//
// 环境变量：CHROME_PATH（Chrome / Chromium 可执行文件；不设就按常见安装位置找）、FFMPEG（默认 ffmpeg）。
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import { spawn } from "node:child_process";
import puppeteer from "puppeteer-core";
import { fileURLToPath, format as formatUrl } from "node:url";
// 渲染模式：默认开 GPU（快，日常预览和样片用）。逐字节确定的软件光栅只在需要时开：
// RENDER_STRICT=1、--strict 或 check 模式（分段渲染再拼接、出成片前验证）。GPU 下乱序渲染可能差 1-3 个亮度级，肉眼看不出。
const STRICT = process.env.RENDER_STRICT === "1" || process.argv.some(a => a === "--strict" || /check/.test(a));
const SOFT_FLAGS = ["--disable-gpu", "--disable-gpu-compositing", "--disable-gpu-rasterization", "--disable-accelerated-2d-canvas", "--num-raster-threads"];
const GPU_FLAGS = ["--enable-gpu", "--ignore-gpu-blocklist", ...(process.platform === "win32" ? ["--use-angle=d3d11"] : [])];
const renderMode = (args) => STRICT ? args : [...args.filter(a => !SOFT_FLAGS.includes(a.split("=")[0])), ...GPU_FLAGS.filter(g => !args.includes(g))];

const HERE = path.dirname(fileURLToPath(import.meta.url));
const argv = process.argv.slice(2);
const flag = (k, d) => { const i = argv.indexOf(k); if (i < 0) return d; const v = argv[i + 1]; argv.splice(i, 2); return v; };
const bool = (k) => { const i = argv.indexOf(k); if (i < 0) return false; argv.splice(i, 1); return true; };
const CONTENT = path.resolve(flag("--content", path.join(HERE, "example", "content.json")));
const OUT = flag("--out", null);
const AT = flag("--at", null);
const FORCE = bool("--force");
const mode = argv[0] || "still";
const FFMPEG = process.env.FFMPEG || "ffmpeg";
if (!CONTENT.startsWith(HERE + path.sep)) { console.error("content.json 要放在模板目录里面：" + CONTENT); process.exit(2); }
const CDIR = path.dirname(CONTENT);
const C = JSON.parse(fs.readFileSync(CONTENT, "utf8"));

function findChrome() {
  if (process.env.CHROME_PATH) return process.env.CHROME_PATH;
  const env = process.env, c = [];
  for (const root of [env.PROGRAMFILES, env["PROGRAMFILES(X86)"], env.LOCALAPPDATA].filter(Boolean)) {
    c.push(path.join(root, "Google", "Chrome", "Application", "chrome.exe"), path.join(root, "Microsoft", "Edge", "Application", "msedge.exe"));
  }
  c.push("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser");
  const hit = c.find((p) => fs.existsSync(p));
  if (!hit) { console.error("找不到 Chrome，请设置环境变量 CHROME_PATH"); process.exit(2); }
  return hit;
}

const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".svg": "image/svg+xml", ".ttf": "font/ttf", ".otf": "font/otf", ".woff2": "font/woff2", ".css": "text/css" };
const server = http.createServer((req, res) => {
  const p = path.join(HERE, decodeURIComponent(req.url.split("?")[0]));
  if (!p.startsWith(HERE) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(p).toLowerCase()] || "application/octet-stream", "Cache-Control": "no-store" });
  if (req.method === "HEAD") return res.end();
  fs.createReadStream(p).pipe(res);
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const PORT = server.address().port;
const rel = path.relative(HERE, CONTENT).split(path.sep).join("/");

// 确定性：关 GPU（软件光栅），固定 sRGB、关字体 hinting；同一 t 必须出同一张图
const browser = await puppeteer.launch({
  executablePath: findChrome(), headless: true,
  args: renderMode(["--disable-gpu", "--disable-gpu-compositing", "--hide-scrollbars", "--force-color-profile=srgb", "--font-render-hinting=none", "--disable-lcd-text", "--mute-audio"]),
});
const page = await browser.newPage();
const W0 = (C.meta && C.meta.width) || 1080, H0 = (C.meta && C.meta.height) || 1920;
await page.setViewport({ width: W0, height: H0, deviceScaleFactor: 1 });
page.on("console", (m) => { if (!m.text().startsWith("Failed to load resource")) console.log("[页面]", m.text()); });
page.on("response", (r) => { if (r.status() === 404 && mode !== "prep" && !r.url().endsWith("favicon.ico")) console.log("[缺文件]", decodeURIComponent(r.url())); });
page.on("pageerror", (e) => console.log("[页面错误]", e.message));
await page.goto(formatUrl({ protocol: "http", hostname: "127.0.0.1", port: PORT, pathname: "/index.html", query: { content: rel } }), { waitUntil: "networkidle0" });
await page.waitForFunction("window.ready === true || !!window.loadError || (window.mediaBoxes && " + (mode === "prep") + ")", { timeout: 120000 });
const loadError = await page.evaluate(() => window.loadError);
if (loadError && mode !== "prep") { console.error("页面载入失败：" + loadError); await browser.close(); server.close(); process.exit(1); }
const info = await page.evaluate(() => window.sceneInfo || null);
const fps = (C.meta && C.meta.fps) || 30, dur = C.meta.duration;
const shot = async (t, opts = {}) => { await page.evaluate(async (t) => { await window.renderAt(t); }, t); return page.screenshot({ type: "png", ...opts }); };
const t0 = Date.now();
const ff = (args, input) => new Promise((res, rej) => {
  const p = spawn(FFMPEG, args, { stdio: [input ? "pipe" : "ignore", "inherit", "inherit"] });
  p.on("close", (c) => (c === 0 ? res() : rej(new Error("ffmpeg 退出码 " + c))));
  if (input) input(p.stdin).then(() => p.stdin.end());
});
const outDir = (sub) => { const d = OUT ? path.resolve(OUT) : path.join(CDIR, "out", sub); fs.mkdirSync(d, { recursive: true }); return d; };
const sha = (b) => crypto.createHash("sha256").update(b).digest("hex");

if (mode === "prep") {
  // 视频槽 → 帧序列（按 cover 缩放到它用到的最大版式框；主播视频切整片时长）
  const boxes = await page.evaluate(() => window.mediaBoxes || {});
  const slots = Object.entries(C.media || {}).map(([id, m]) => ({ id, ...m }));
  if (C.presenter && C.presenter.video) slots.push({ id: "__presenter", path: C.presenter.video, in: C.presenter.in || 0, dur: dur + 1 });
  // 带透明通道的抠像版主播视频（mov png / prores 4444 / webm vp9 alpha）→ PNG 帧（只有支持它的模板会用）
  if (C.presenter && C.presenter.cutout) slots.push({ id: "__cutout", path: C.presenter.cutout, in: C.presenter.in || 0, dur: dur + 1, alpha: true });
  for (const s of slots) {
    if (!/\.(mp4|mov|webm|mkv|m4v)$/i.test(s.path || "")) continue;
    const src = path.join(CDIR, s.path); const out = path.join(CDIR, ".cache", "frames", s.id);
    if (!fs.existsSync(src)) { console.log("跳过（文件不存在）", s.id, s.path); continue; }
    if (fs.existsSync(path.join(out, "info.json")) && !FORCE) { console.log("已切过", s.id, "（--force 重切）"); continue; }
    fs.rmSync(out, { recursive: true, force: true }); fs.mkdirSync(out, { recursive: true });
    const [bw, bh] = boxes[s.id] || [W0, H0];
    const ext = s.alpha ? "png" : "jpg";
    const dec = s.alpha && /\.webm$/i.test(s.path) ? ["-c:v", "libvpx-vp9"] : [];   // webm 的 alpha 要用 libvpx 解码
    const args = ["-y", "-v", "error", "-ss", String(s.in || 0), ...dec, "-i", src, "-t", String(s.dur ?? dur), "-an",
      "-vf", `fps=${fps},scale=${bw}:${bh}:force_original_aspect_ratio=increase:flags=lanczos${s.alpha ? ",format=rgba" : ""}`,
      ...(s.alpha ? [] : ["-q:v", "3"]), path.join(out, `f%05d.${ext}`)];
    await ff(args);
    const n = fs.readdirSync(out).filter((f) => f.endsWith("." + ext)).length;
    fs.writeFileSync(path.join(out, "info.json"), JSON.stringify({ frames: n, ext, box: [bw, bh], src: s.path, in: s.in || 0 }));
    console.log("切好", s.id, n, "帧", `${bw}×${bh} cover`);
  }
} else if (mode === "still") {
  const d = outDir("stills");
  const times = (argv[1] || "0,1,2").split(",").map(Number);
  for (const t of times) { const f = path.join(d, `t${t.toFixed(2).padStart(6, "0")}.png`); await shot(t, { path: f }); console.log("写出", f); }
} else if (mode === "video") {
  const from = Number(argv[1] || 0), to = Number(argv[2] || dur);
  const whole = from === 0 && to === dur;
  const file = OUT ? path.resolve(OUT) : path.join(outDir(""), whole ? `video_${fps}.mp4` : `video_${fps}_${from}-${to}.mp4`);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const n = Math.round((to - from) * fps);
  const silent = file.replace(/\.mp4$/i, "_silent.mp4");
  await ff(["-y", "-v", "error", "-f", "image2pipe", "-framerate", String(fps), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-r", String(fps), silent], async (stdin) => {
    for (let f = 0; f < n; f++) {
      const buf = await shot(from + f / fps, { type: "jpeg", quality: 95 });
      if (!stdin.write(buf)) await new Promise((r) => stdin.once("drain", r));
      if (f % 150 === 0) console.log(`帧 ${f}/${n}  ${((Date.now() - t0) / 1000).toFixed(0)}s`);
    }
  });
  const track = C.audio && C.audio.track ? path.join(CDIR, C.audio.track) : null;
  if (track && fs.existsSync(track)) {
    // 坑：别用 -shortest + 视频流复制（会在关键帧处截掉尾帧，结尾渐黑走不完）；按视频帧数定长，音轨不够就补静音
    await ff(["-y", "-v", "error", "-i", silent, "-ss", String(from), "-i", track, "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-af", "apad", "-t", (n / fps).toFixed(4), file]);
    fs.rmSync(silent);
  } else fs.renameSync(silent, file);
  console.log("写出", file, "帧数", n);
} else if (mode === "sheet") {
  const step = Number(argv[1] || 2), from = Number(argv[2] || 0), to = Number(argv[3] || dur);
  const times = []; for (let t = from; t < to; t += step) times.push(+t.toFixed(3));
  const cols = 6, rows = Math.ceil(times.length / cols), tw = Math.round((W0 > H0 ? 480 : 270)), th = Math.round(tw * H0 / W0);
  const file = path.join(outDir("check"), `sheet_${step}_${from}-${to}.jpg`);
  await ff(["-y", "-v", "error", "-f", "image2pipe", "-i", "-", "-vf", `scale=${tw}:${th},tile=${cols}x${rows}:padding=3`, "-frames:v", "1", "-q:v", "3", file], async (stdin) => {
    for (const t of times) { const b = await shot(t); if (!stdin.write(b)) await new Promise((r) => stdin.once("drain", r)); }
  });
  console.log("写出", file, "时刻", times.join(","));
} else if (mode === "check") {
  const ta = AT != null ? Number(AT) : +(dur * 0.37).toFixed(2), tb = +(dur * 0.8).toFixed(2), tc = 0.5;
  const a1 = sha(await shot(ta)), a2 = sha(await shot(ta));
  await shot(tb); await shot(tc);
  const a3 = sha(await shot(ta));
  console.log(JSON.stringify({ t: ta, 重复帧一致: a1 === a2, 乱序帧一致: a1 === a3, sha256: [a1, a2, a3] }, null, 1));
} else console.error("未知模式：" + mode);
console.log(`完成，用时 ${((Date.now() - t0) / 1000).toFixed(1)} 秒`);
await browser.close(); server.close();
