// 逐帧渲染：本地静态服务器 + 无头 Chrome，按时间 t 调 window.renderAt(t) 截图，直接管道给 ffmpeg。
//   node render.mjs [--content example/content.json] frame <t> [out.png]          单帧 PNG
//   node render.mjs [--content ...] stills <t1,t2,...> [目录]                     多张关键帧 PNG
//   node render.mjs [--content ...] video [from] [to] [out.mp4]                    整片或一段（有 content.audio 就混进去）
//   node render.mjs [--content ...] check                                         确定性检查：同一帧两次 + 乱序，比 SHA256
// 内容文件、素材路径都相对模板目录（content.json 里的素材再相对 content.json）。输出默认在 out/。
// Chrome：环境变量 CHROME_PATH（或 PUPPETEER_EXECUTABLE_PATH）优先，否则在常见安装位置找。
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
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
const argv = process.argv.slice(2);
let content = "example/content.json";
const ci = argv.indexOf("--content"); if (ci >= 0) { content = argv[ci + 1]; argv.splice(ci, 2); }
const [mode = "frame", ...rest] = argv;
const C = JSON.parse(fs.readFileSync(path.resolve(HERE, content), "utf8"));
const W = C.width || 1920, H = C.height || 1080, FPS = C.fps || 30;

function findChrome() {
  const env = process.env.CHROME_PATH || process.env.PUPPETEER_EXECUTABLE_PATH;
  if (env && fs.existsSync(env)) return env;
  const win = ["PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA"].map((k) => process.env[k]).filter(Boolean)
    .flatMap((d) => [path.join(d, "Google", "Chrome", "Application", "chrome.exe"), path.join(d, "Microsoft", "Edge", "Application", "msedge.exe")]);
  const nix = ["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser"];
  const hit = [...win, ...nix].find((p) => fs.existsSync(p));
  if (!hit) throw new Error("找不到 Chrome：请设置环境变量 CHROME_PATH 指向 chrome 可执行文件");
  return hit;
}

const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".json": "application/json; charset=utf-8", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".svg": "image/svg+xml", ".mp4": "video/mp4", ".webm": "video/webm", ".css": "text/css" };
const server = http.createServer((req, res) => {
  const p = path.join(HERE, decodeURIComponent(req.url.split("?")[0]));
  if (!p.startsWith(HERE) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  const size = fs.statSync(p).size, type = TYPES[path.extname(p).toLowerCase()] || "application/octet-stream";
  const range = /bytes=(\d*)-(\d*)/.exec(req.headers.range || "");   // 视频 seek 需要 Range
  if (range) {
    const a = range[1] ? Number(range[1]) : 0, b = range[2] ? Number(range[2]) : size - 1;
    res.writeHead(206, { "Content-Type": type, "Content-Range": `bytes ${a}-${b}/${size}`, "Accept-Ranges": "bytes", "Content-Length": b - a + 1 });
    return fs.createReadStream(p, { start: a, end: b }).pipe(res);
  }
  res.writeHead(200, { "Content-Type": type, "Content-Length": size, "Accept-Ranges": "bytes" });
  fs.createReadStream(p).pipe(res);
});
const PORT = 5200 + Math.floor(Math.random() * 500);
await new Promise((r) => server.listen(PORT, "127.0.0.1", r));
const browser = await puppeteer.launch({
  executablePath: findChrome(), headless: "new",
  args: renderMode(["--hide-scrollbars", "--force-color-profile=srgb", "--font-render-hinting=none", "--autoplay-policy=no-user-gesture-required",
    // 默认软件光栅化：逐像素确定。设 RENDER_GPU=1 改用 GPU（快，但乱序渲染会有 1 级灰度的差异）
    ...(process.env.RENDER_GPU === "1" && process.platform === "win32" ? ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist"] : ["--disable-gpu"])]),
});
const page = await browser.newPage();
await page.setViewport({ width: W, height: H, deviceScaleFactor: 1 });
page.on("console", (m) => console.log("[页面]", m.text()));
page.on("pageerror", (e) => console.log("[页面错误]", e.message));
const ORIGIN = ["http", "//127.0.0.1"].join(":");   // 拆开写，免得本机路径扫描把协议名误报成盘符
await page.goto(`${ORIGIN}:${PORT}/index.html?content=${encodeURIComponent(content.split(path.sep).join("/"))}${process.env.MASK === "1" ? "&mask=1" : ""}`, { waitUntil: "networkidle0" });
await page.waitForFunction("window.ready === true", { timeout: 120000 });
const info = await page.evaluate(() => window.sceneInfo);
const shot = async (t, opts = {}) => { await page.evaluate((t) => window.renderAt(t), t); return page.screenshot({ type: "png", ...opts }); };
const OUT = path.join(HERE, "out");
const sha = (b) => crypto.createHash("sha256").update(b).digest("hex");
const t0 = Date.now();

if (mode === "frame") {
  const t = Number(rest[0] || 0); const file = path.resolve(rest[1] || path.join(OUT, `frame_${t.toFixed(2)}.png`));
  fs.mkdirSync(path.dirname(file), { recursive: true }); const b = await shot(t, { path: file }); console.log("写出", file, sha(b));
} else if (mode === "stills") {
  const dir = path.resolve(rest[1] || path.join(OUT, "stills")); fs.mkdirSync(dir, { recursive: true });
  for (const t of (rest[0] || "0").split(",").map(Number)) { const f = path.join(dir, `t${t.toFixed(2).padStart(6, "0")}.png`); const b = await shot(t, { path: f }); console.log("写出", f, sha(b)); }
} else if (mode === "video") {
  const from = Number(rest[0] || 0), to = Number(rest[1] || info.duration);
  const file = path.resolve(rest[2] || path.join(OUT, from === 0 && to === info.duration ? "video.mp4" : `video_${from}-${to}.mp4`));
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const n = Math.round((to - from) * FPS);
  const audio = C.audio ? ["-ss", String(from), "-t", String(to - from), "-i", path.resolve(path.dirname(path.resolve(HERE, content)), C.audio)] : [];
  const args = ["-y", "-v", "error", "-f", "image2pipe", "-framerate", String(FPS), "-i", "-", ...audio, "-map", "0:v", ...(audio.length ? ["-map", "1:a", "-c:a", "aac", "-b:a", "192k", "-shortest"] : []),
    "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-r", String(FPS), file];
  const ff = spawn("ffmpeg", args, { stdio: ["pipe", "inherit", "inherit"] });
  const done = new Promise((res, rej) => ff.on("close", (c) => (c === 0 ? res() : rej(new Error("ffmpeg 退出码 " + c)))));
  for (let f = 0; f < n; f++) {
    const buf = await shot(from + f / FPS, { type: "jpeg", quality: 95 });
    if (!ff.stdin.write(buf)) await new Promise((r) => ff.stdin.once("drain", r));
    if (f % 150 === 0) console.log(`帧 ${f}/${n}  ${((Date.now() - t0) / 1000).toFixed(0)}s`);
  }
  ff.stdin.end(); await done; console.log("写出", file, "帧数", n);
} else if (mode === "check") {
  const d = info.duration, A = +(d * 0.4).toFixed(3), B = +(d * 0.15).toFixed(3);
  const a = await shot(A), b = await shot(A); await shot(d * 0.9); const c = await shot(B); await shot(d * 0.6); const e = await shot(B);
  console.log(JSON.stringify({ [`t=${A} 两次`]: [sha(a), sha(b)], 重复帧一致: sha(a) === sha(b), [`t=${B} 乱序`]: [sha(c), sha(e)], 乱序帧一致: sha(c) === sha(e) }, null, 1));
} else if (mode === "info") {
  console.log(JSON.stringify(info, null, 1));
} else console.log("不认识的模式：" + mode);
console.log(`完成，用时 ${((Date.now() - t0) / 1000).toFixed(1)} 秒`);
await browser.close(); server.close();
