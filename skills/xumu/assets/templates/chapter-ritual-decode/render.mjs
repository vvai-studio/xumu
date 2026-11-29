// 逐帧渲染：本地静态服务器 + 无头 Chrome，按时间 t 调 window.renderAt(t) 截图，直接管道给 ffmpeg。
// 服务根是本模板目录，所以 content.json 和素材要放在这个目录下面（复制模板到工程里就是这样）。
//
//   node render.mjs frame <t>                    单帧 PNG → out/frame_<t>.png
//   node render.mjs stills <t1,t2,...>           多帧 PNG → out/
//   node render.mjs video [from] [to]            整片或一段（秒）→ out/video.mp4 / out/video_<from>-<to>.mp4（无声）
//   node render.mjs check                        确定性检查：同一帧两次 + 乱序，比对字节
//   node render.mjs info                         写 out/sceneinfo.json（时间表、时长）
//   node render.mjs material                     素材占比实测（每 3 帧取样）→ out/material.json
// 选项：--content <相对模板目录的路径>（默认 example/content.json）  --out <目录>（默认 out）  --ed pack（随包版）
//       --gpu（用 GPU 光栅，快但不逐字节确定，只用于预览）
// Chrome：默认找本机安装的 Chrome 稳定版；找不到就设环境变量 CHROME_PATH 指向 chrome 可执行文件。ffmpeg 要在 PATH 里。
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { spawn } from "node:child_process";
import puppeteer from "puppeteer-core";
import { fileURLToPath } from "node:url";
// 渲染模式：默认开 GPU（快，日常预览和样片用）。逐字节确定的软件光栅只在需要时开：
// RENDER_STRICT=1、--strict 或 check 模式（分段渲染再拼接、出成片前验证）。GPU 下乱序渲染可能差 1-3 个亮度级，肉眼看不出。
const STRICT = process.env.RENDER_STRICT === "1" || process.argv.some(a => a === "--strict" || /check/.test(a));
const SOFT_FLAGS = ["--disable-gpu", "--disable-gpu-compositing", "--disable-gpu-rasterization", "--disable-accelerated-2d-canvas", "--num-raster-threads"];
const GPU_FLAGS = ["--enable-gpu", "--ignore-gpu-blocklist", ...(process.platform === "win32" ? ["--use-angle=d3d11"] : [])];
const renderMode = (args) => STRICT ? args : [...args.filter(a => !SOFT_FLAGS.includes(a.split("=")[0])), ...GPU_FLAGS.filter(g => !args.includes(g))];

const HERE = path.dirname(fileURLToPath(import.meta.url));
const argv = process.argv.slice(2), opt = {}, pos = [];
const BOOL = new Set(["gpu"]);
for (let i = 0; i < argv.length; i++) { if (argv[i].startsWith("--")) { const k = argv[i].slice(2); opt[k] = BOOL.has(k) ? true : argv[++i]; } else pos.push(argv[i]); }
const mode = pos[0] || "check";
const CONTENT = (opt.content || "example/content.json").split(path.sep).join("/");
const OUT = path.resolve(HERE, opt.out || "out"); fs.mkdirSync(OUT, { recursive: true });
const ED = opt.ed || process.env.ED || "";
const content = JSON.parse(fs.readFileSync(path.join(HERE, CONTENT), "utf8"));
const W = content.video?.width || 1920, H = content.video?.height || 1080, FPS = Number(opt.fps || content.video?.fps || 30);
if (Math.abs(W / H - 16 / 9) > 0.01) throw new Error("这个模板的版式是 16:9 横屏（1920×1080 设计稿），content.video 的宽高比必须是 16:9");
const DSF = W / 1920;

const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".svg": "image/svg+xml", ".css": "text/css" };
const server = http.createServer((req, res) => {
  const p = path.join(HERE, decodeURIComponent(req.url.split("?")[0]));
  if (!p.startsWith(HERE) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(p).toLowerCase()] || "application/octet-stream" });
  fs.createReadStream(p).pipe(res);
});
const PORT = 5200 + Math.floor(Math.random() * 500);
await new Promise((r) => server.listen(PORT, "127.0.0.1", r));
// 默认软件光栅（--disable-gpu）：GPU 光栅会按前一帧的状态复用缓存，同一个 t 在不同渲染顺序下差 1–2 个色阶，
// 不是逐字节确定的。--gpu 打开 GPU（更快，只用于预览）。
const args = ["--hide-scrollbars", "--force-color-profile=srgb", "--font-render-hinting=none"];
if ("gpu" in opt) { args.push("--enable-gpu", "--ignore-gpu-blocklist"); if (process.platform === "win32") args.push("--use-angle=d3d11"); }
else args.push("--disable-gpu");
args.splice(0, args.length, ...renderMode(args));
const browser = await puppeteer.launch({ headless: "new", args, ...(process.env.CHROME_PATH ? { executablePath: process.env.CHROME_PATH } : { channel: "chrome" }) });
const page = await browser.newPage();
await page.setViewport({ width: 1920, height: 1080, deviceScaleFactor: DSF });
page.on("console", (m) => console.log("[页面]", m.text()));
page.on("pageerror", (e) => console.log("[页面错误]", e.message));
const ORIGIN = "http" + "://127.0.0.1:" + PORT;   // 协议与地址拆开拼，避免被当成盘符路径
await page.goto(`${ORIGIN}/index.html?content=${encodeURIComponent(CONTENT)}${ED ? "&ed=" + ED : ""}`, { waitUntil: "networkidle0" });
try { await page.waitForFunction("window.ready === true || window.loadError", { timeout: 120000 }); } catch (e) { console.log("页面没有就绪"); }
const loadErr = await page.evaluate(() => window.loadError || null);
if (loadErr) { console.error("页面加载失败：", loadErr); await browser.close(); server.close(); process.exit(1); }
const info = await page.evaluate(() => window.sceneInfo);
const shot = async (t, o = {}) => { await page.evaluate((t) => window.renderAt(t), t); return page.screenshot({ type: "png", ...o }); };
const tName = (t) => `frame_${Number(t).toFixed(3)}${ED ? "_" + ED : ""}.png`;
const t0 = Date.now();
const ff = (a, input) => new Promise((res, rej) => {
  const p = spawn("ffmpeg", a, { stdio: ["pipe", "inherit", "inherit"] });
  p.on("close", (c) => (c === 0 ? res() : rej(new Error("ffmpeg " + c))));
  input(p.stdin).then(() => p.stdin.end());
});

if (mode === "frame" || mode === "stills") {
  const times = String(pos[1] ?? "0").split(",").map(Number);
  for (const t of times) { const f = path.join(OUT, tName(t)); await shot(t, { path: f }); console.log("写出", f); }
} else if (mode === "video") {
  const from = Number(pos[1] ?? 0), to = Number(pos[2] ?? info.duration);
  const whole = from === 0 && to === info.duration;
  const file = path.join(OUT, `video${ED ? "_" + ED : ""}${whole ? "" : `_${from}-${to}`}.mp4`);
  const n = Math.round((to - from) * FPS);
  await ff(["-y", "-v", "error", "-f", "image2pipe", "-framerate", String(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-r", String(FPS), file], async (stdin) => {
    for (let f = 0; f < n; f++) {
      const buf = await shot(from + f / FPS, { type: "jpeg", quality: 95 });
      if (!stdin.write(buf)) await new Promise((r) => stdin.once("drain", r));
      if (f % 150 === 0) console.log(`帧 ${f}/${n}  ${((Date.now() - t0) / 1000).toFixed(0)}s`);
    }
  });
  console.log("写出", file, "帧数", n);
} else if (mode === "info") {
  fs.writeFileSync(path.join(OUT, "sceneinfo.json"), JSON.stringify(info, null, 1)); console.log("写出 sceneinfo.json，时长", info.duration);
} else if (mode === "material") {
  if (!(await page.evaluate(() => typeof window.material === "function"))) throw new Error("这个模板没有 window.material()");
  const n = Math.round(info.duration * 30), rows = [];
  for (let f = 0; f < n; f += 3) { const t = f / 30; await page.evaluate((t) => window.renderAt(t), t); rows.push({ t, ...(await page.evaluate(() => window.material())) }); }
  const frac = (fn) => +(rows.filter(fn).length / rows.length).toFixed(3);
  const res = { edition: ED || "full", samples: rows.length, 素材为主画面: frac((r) => r.real >= 0.3), 素材画面含做底: frac((r) => r.real >= 0.3 || r.bg > 0.5), 含真实素材: frac((r) => r.real > 0.02), 占位为主画面: frac((r) => r.ph >= 0.3) };
  fs.writeFileSync(path.join(OUT, `material${ED ? "_" + ED : ""}.json`), JSON.stringify({ ...res, rows }, null, 1)); console.log(JSON.stringify(res));
} else if (mode === "check") {
  const mid = +(info.duration / 2).toFixed(3);
  const a = await shot(mid), b = await shot(mid); await shot(info.duration - 0.1); const c = await shot(1.5); await shot(0); const d = await shot(1.5);
  console.log(JSON.stringify({ 重复帧一致: Buffer.compare(a, b) === 0, 乱序帧一致: Buffer.compare(c, d) === 0 }));
} else console.log("未知模式", mode);
console.log(`完成，用时 ${((Date.now() - t0) / 1000).toFixed(1)} 秒`);
await browser.close(); server.close();
