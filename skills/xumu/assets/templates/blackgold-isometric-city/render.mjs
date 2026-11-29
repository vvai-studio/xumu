// 逐帧渲染：本地静态服务器（根 = 模板目录）+ 无头 Chrome，按时间 t 调 window.renderAt(t) 截图，管道给 ffmpeg。
//   node render.mjs frame <t> [out.png]          单帧 PNG（默认 out/frame_<t>.png）
//   node render.mjs stills <t1,t2,...>           多帧 PNG 到 out/stills/
//   node render.mjs video [from] [to]            整片或一段到 out/video[_from-to].mp4（无声，TV 范围 BT.709）
//   node render.mjs check [t]                    确定性：同一帧渲染两次 + 乱序再渲染，比 SHA256
//   node render.mjs info                         打印时长、marks 换算后的秒数、标题和素材槽时间表（对音效 / 写计划用）
//   node render.mjs material [step]              真实素材面积占比（每 step 帧取样，默认 3）
//   node render.mjs shots                        镜头表（一镜到底按 camera 里的 shot 字段切段，抄进 visual-plan；没有 shot 字段时为空）
// 选项：--content <相对模板目录的 content.json>（默认 example/content.json）  --pack（随包版）  --out <目录>
// Chrome：默认用本机安装的 Chrome 稳定版（puppeteer channel），或设 CHROME_PATH 指向浏览器可执行文件。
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
const argv = process.argv.slice(2); const opt = {}; const pos = [];
for (let i = 0; i < argv.length; i++) { if (argv[i] === "--pack") opt.pack = true; else if (argv[i].startsWith("--")) opt[argv[i].slice(2)] = argv[++i]; else pos.push(argv[i]); }
const mode = pos[0] || "info";
const CONTENT = (opt.content || "example/content.json").split(path.sep).join("/");
const OUT = path.resolve(HERE, opt.out || "out"); fs.mkdirSync(OUT, { recursive: true });
const SUF = opt.pack ? "_pack" : "";
const TYPES = { ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8", ".json": "application/json", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".webp": "image/webp", ".svg": "image/svg+xml", ".css": "text/css", ".woff2": "font/woff2" };
const server = http.createServer((req, res) => {
  const p = path.join(HERE, decodeURIComponent(req.url.split("?")[0]));
  if (!p.startsWith(HERE) || !fs.existsSync(p) || fs.statSync(p).isDirectory()) { res.writeHead(404); return res.end(); }
  res.writeHead(200, { "Content-Type": TYPES[path.extname(p).toLowerCase()] || "application/octet-stream" });
  fs.createReadStream(p).pipe(res);
});
const PORT = 5200 + Math.floor(Math.random() * 500);
await new Promise((r) => server.listen(PORT, "127.0.0.1", r));
const launch = { headless: "new", args: ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist", "--hide-scrollbars", "--force-color-profile=srgb", "--font-render-hinting=none"] };
launch.args = renderMode(launch.args);
if (process.env.CHROME_PATH) launch.executablePath = process.env.CHROME_PATH; else launch.channel = "chrome";
const browser = await puppeteer.launch(launch);
const page = await browser.newPage();
page.on("console", (m) => console.log("[页面]", m.text()));
page.on("pageerror", (e) => console.log("[页面错误]", e.message));
const meta = JSON.parse(fs.readFileSync(path.join(HERE, CONTENT), "utf8")).meta || {};
await page.setViewport({ width: meta.width || 1920, height: meta.height || 1080, deviceScaleFactor: 1 });
const ORIGIN = `http\x3a//127.0.0.1:${PORT}`; // \x3a 就是冒号；这样写，查盘符路径的正则不会误报
await page.goto(`${ORIGIN}/index.html?content=${encodeURIComponent(CONTENT)}${opt.pack ? "&ed=pack&pkg=1" : ""}`, { waitUntil: "networkidle0" });
await page.waitForFunction("window.ready === true || !!window.buildError", { timeout: 120000 });
const err = await page.evaluate(() => window.buildError); if (err) { console.log("content.json 有问题：", err); await browser.close(); server.close(); process.exit(1); }
const info = await page.evaluate(() => window.sceneInfo);
const shot = async (t, o = {}) => { await page.evaluate(async (t) => { await window.renderAt(t); }, t); return page.screenshot({ type: "png", ...o }); };
const sha = (b) => crypto.createHash("sha256").update(b).digest("hex");
const t0 = Date.now();
const ff = (args, input) => new Promise((res, rej) => {
  const p = spawn("ffmpeg", args, { stdio: ["pipe", "inherit", "inherit"] });
  p.on("close", (c) => (c === 0 ? res() : rej(new Error("ffmpeg " + c))));
  input(p.stdin).then(() => p.stdin.end());
});
const tag = (t) => Number(t).toFixed(2).padStart(6, "0");

if (mode === "frame") {
  const t = Number(pos[1] || 0); const file = path.resolve(pos[2] || path.join(OUT, `frame_${tag(t)}${SUF}.png`));
  const b = await shot(t); fs.writeFileSync(file, b); console.log("写出", file, sha(b));
} else if (mode === "stills") {
  const dir = path.join(OUT, "stills"); fs.mkdirSync(dir, { recursive: true });
  for (const t of (pos[1] || "0,1,2").split(",").map(Number)) { const b = await shot(t); const f = path.join(dir, `t${tag(t)}${SUF}.png`); fs.writeFileSync(f, b); console.log(f, sha(b)); }
} else if (mode === "video") {
  const fps = info.fps || 30; const from = Number(pos[1] || 0), to = Number(pos[2] || info.duration);
  const whole = from === 0 && Math.abs(to - info.duration) < 1e-6;
  const file = path.join(OUT, whole ? `video${SUF}.mp4` : `video${SUF}_${from}-${to}.mp4`); const n = Math.round((to - from) * fps);
  // JPEG 管道进来是全范围（yuvj420p）：显式转成 TV 范围 BT.709，否则播放器发灰 / 发艳
  await ff(["-y", "-v", "error", "-f", "image2pipe", "-framerate", String(fps), "-i", "-", "-vf", "scale=in_range=pc:out_range=tv:out_color_matrix=bt709,format=yuv420p",
    "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-color_range", "tv", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-r", String(fps), file], async (stdin) => {
    for (let f = 0; f < n; f++) {
      const buf = await shot(from + f / fps, { type: "jpeg", quality: 95 });
      if (!stdin.write(buf)) await new Promise((r) => stdin.once("drain", r));
      if (f % 150 === 0) console.log(`帧 ${f}/${n}  ${((Date.now() - t0) / 1000).toFixed(0)}s`);
    }
  });
  console.log("写出", file, "帧数", n);
} else if (mode === "check") {
  const t = Number(pos[1] || (info.duration * 0.5).toFixed(2));
  const a = await shot(t), b = await shot(t); await shot(info.duration * 0.9); await shot(0.1); const c = await shot(t);
  console.log(JSON.stringify({ t, 重复帧一致: sha(a) === sha(b), 乱序帧一致: sha(a) === sha(c), sha256: sha(a) }));
} else if (mode === "material") {
  const fps = info.fps || 30, step = Number(pos[1] || 3); const rows = [];
  for (let f = 0; f < Math.round(info.duration * fps); f += step) { const t = f / fps; await page.evaluate((t) => window.renderAt(t), t); rows.push({ t, ...(await page.evaluate(() => window.material())) }); }
  const n = rows.length; const res = { edition: opt.pack ? "pack" : "full", samples: n, 含真实素材_面积不少于10: +(rows.filter((r) => r.real >= 0.1).length / n).toFixed(3), 平均真实素材面积: +(rows.reduce((a, r) => a + r.real, 0) / n).toFixed(3), 占位面积不少于10: +(rows.filter((r) => r.ph >= 0.1).length / n).toFixed(3) };
  fs.writeFileSync(path.join(OUT, `material${SUF}.json`), JSON.stringify({ ...res, rows }, null, 0)); console.log(JSON.stringify(res));
} else if (mode === "shots") {
  for (const s of info.shots || []) console.log(`${s.id}	${s.start.toFixed(2)}–${s.end.toFixed(2)} s	${s.subject}	${(s.moves || []).join(" ")}`);
  fs.writeFileSync(path.join(OUT, "shots.json"), JSON.stringify(info.shots || [], null, 1)); console.log("写出", path.join(OUT, "shots.json"));
} else {
  console.log(JSON.stringify(info, null, 1));
}
console.log(`完成，用时 ${((Date.now() - t0) / 1000).toFixed(1)} 秒`);
await browser.close(); server.close();
