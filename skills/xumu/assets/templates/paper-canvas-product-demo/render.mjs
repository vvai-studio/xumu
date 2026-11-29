// 逐帧渲染：本地静态服务器 + 无头 Chrome，按时间 t 调 window.renderAt(t) 截图，直接管道给 ffmpeg。
//   node render.mjs stills 0,5.5,12 [--content example/content.json] [--out 目录]   几张单帧 PNG
//   node render.mjs frame 12.3 [...]                                                 一张单帧 PNG
//   node render.mjs video [从秒] [到秒] [--content ...] [--out 文件.mp4]             整片或一段（无声 mp4）
//   node render.mjs check [t1,t2,...]                                                确定性检查：同一帧渲两次 + 乱序渲，比 SHA256
//   node render.mjs info                                                             打印 sceneInfo（时长、段落、录屏占比）
// 默认输出到 content.json 旁边的 render/。Chrome 位置可用环境变量 CHROME_PATH 指定。ffmpeg 要在 PATH 里。
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import crypto from "node:crypto";
import url from "node:url";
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
const BASE = [1920, 1080];   // 版面按 1920×1080 设计；meta.size 不同时按比例放大缩小（同一版面）
const argv = process.argv.slice(2), flags = {}, pos = [];
for (let i = 0; i < argv.length; i++) { if (argv[i].startsWith("--")) flags[argv[i].slice(2)] = argv[++i]; else pos.push(argv[i]); }
const mode = pos[0] || "stills";
const CONTENT = path.resolve(flags.content || path.join(HERE, "example", "content.json"));
const CDIR = path.dirname(CONTENT);
const OUTDIR = flags.out && mode !== "video" ? path.resolve(flags.out) : path.join(CDIR, "render");

function findChrome() {
  const env = process.env, c = [env.CHROME_PATH];
  for (const root of [env.PROGRAMFILES, env["PROGRAMFILES(X86)"], env.LOCALAPPDATA]) if (root) {
    c.push(path.join(root, "Google", "Chrome", "Application", "chrome.exe"), path.join(root, "Microsoft", "Edge", "Application", "msedge.exe"));
  }
  c.push("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/usr/bin/google-chrome", "/usr/bin/google-chrome-stable", "/usr/bin/chromium", "/usr/bin/chromium-browser");
  const hit = c.find((p) => p && fs.existsSync(p));
  if (!hit) throw new Error("找不到 Chrome：请设置环境变量 CHROME_PATH");
  return hit;
}
const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".svg": "image/svg+xml", ".css": "text/css", ".woff2": "font/woff2", ".ttf": "font/ttf", ".otf": "font/otf" };
// 模板目录挂在 /，content.json 所在目录挂在 /c/（素材路径相对 content.json）
const server = http.createServer((req, res) => {
  const u = decodeURIComponent(req.url.split("?")[0]);
  const [root, rel] = u.startsWith("/c/") ? [CDIR, u.slice(3)] : [HERE, u.slice(1)];
  const p = path.resolve(root, rel);
  if (!p.startsWith(root) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(p).toLowerCase()] || "application/octet-stream" });
  fs.createReadStream(p).pipe(res);
});
await new Promise((r) => server.listen(0, "127.0.0.1", r));
const PORT = server.address().port;
// 最后三个开关是为了确定性：灰度文字抗锯齿、CPU 光栅、软件合成（WebGL 仍走 GPU）。去掉后乱序渲染同一帧会差 1 级像素
const browser = await puppeteer.launch({
  executablePath: findChrome(), headless: "new",
  args: renderMode(["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist", "--hide-scrollbars", "--force-color-profile=srgb", "--font-render-hinting=none", "--disable-lcd-text", "--disable-gpu-rasterization", "--disable-gpu-compositing"]),
});
const page = await browser.newPage();
const meta = JSON.parse(fs.readFileSync(CONTENT, "utf8")).meta || {};
const size = meta.size || BASE;
await page.setViewport({ width: BASE[0], height: BASE[1], deviceScaleFactor: size[0] / BASE[0] });
page.on("console", (m) => console.log("[页面]", m.text()));
const errP = new Promise((_, rej) => page.on("pageerror", (e) => { console.log("[页面错误]", e.message); rej(e); })); errP.catch(() => {});
const pageUrl = url.format({ protocol: "http", hostname: "127.0.0.1", port: PORT, pathname: "/index.html", search: "?content=/c/" + encodeURIComponent(path.basename(CONTENT)) });
await page.goto(pageUrl, { waitUntil: "networkidle0" });
try { await Promise.race([page.waitForFunction("window.ready === true", { timeout: 120000 }), errP]); }
catch (e) { console.error("页面没有就绪：", e.message); await browser.close(); server.close(); process.exit(1); }
const info = await page.evaluate(() => window.sceneInfo);
const FPS = info.fps || 30;
const shot = async (t, opts = {}) => { await page.evaluate(async (t) => { await window.renderAt(t); }, t); return page.screenshot({ type: "png", ...opts }); };
const sha = (b) => crypto.createHash("sha256").update(b).digest("hex");
const name = (t) => `t${t.toFixed(2).padStart(6, "0")}.png`;
const t0 = Date.now();
const ff = (args, input) => new Promise((res, rej) => {
  const p = spawn("ffmpeg", args, { stdio: ["pipe", "inherit", "inherit"] });
  p.on("close", (c) => (c === 0 ? res() : rej(new Error("ffmpeg " + c))));
  input(p.stdin).then(() => p.stdin.end());
});

if (mode === "stills" || mode === "frame") {
  fs.mkdirSync(OUTDIR, { recursive: true });
  const times = String(pos[1] ?? "1,5,10").split(",").map(Number);
  for (const t of times) { const b = await shot(t); const f = path.join(OUTDIR, name(t)); fs.writeFileSync(f, b); console.log(f, sha(b).slice(0, 16)); }
} else if (mode === "video") {
  const from = Number(pos[1] ?? 0), to = Number(pos[2] ?? info.duration);
  const file = flags.out ? path.resolve(flags.out) : path.join(OUTDIR, from === 0 && to === info.duration ? `video_${FPS}.mp4` : `video_${FPS}_${from}-${to}.mp4`);
  fs.mkdirSync(path.dirname(file), { recursive: true });
  const n = Math.round((to - from) * FPS);
  await ff(["-y", "-v", "error", "-f", "image2pipe", "-framerate", String(FPS), "-i", "-", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", "-r", String(FPS), file], async (stdin) => {
    for (let f = 0; f < n; f++) {
      const buf = await shot(from + f / FPS, { type: "jpeg", quality: 95 });
      if (!stdin.write(buf)) await new Promise((r) => stdin.once("drain", r));
      if (f % 150 === 0) console.log(`帧 ${f}/${n}  ${((Date.now() - t0) / 1000).toFixed(0)}s`);
    }
  });
  console.log("写出", file, "帧数", n);
} else if (mode === "check") {
  const ts = String(pos[1] ?? [0.5, info.duration / 2, info.duration - 0.5].map((x) => x.toFixed(2)).join(",")).split(",").map(Number);
  const res = {};
  for (const t of ts) { const a = sha(await shot(t)); await shot(info.duration - 0.1); await shot(0); const b = sha(await shot(t)); res[t] = { a: a.slice(0, 16), b: b.slice(0, 16), same: a === b }; }
  const rev = []; for (const t of [...ts].reverse()) rev.push(sha(await shot(t)).slice(0, 16));
  ts.reverse().forEach((t, i) => (res[t].reverse_order = rev[i] === res[t].a));
  console.log(JSON.stringify(res, null, 1));
  console.log(Object.values(res).every((r) => r.same && r.reverse_order) ? "确定性：通过" : "确定性：不一致");
} else if (mode === "info") {
  console.log(JSON.stringify(info, null, 1));
}
console.log(`完成，用时 ${((Date.now() - t0) / 1000).toFixed(1)} 秒`);
await browser.close(); server.close();
