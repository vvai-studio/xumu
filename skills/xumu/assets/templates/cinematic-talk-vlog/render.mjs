// 暗调对谈跳切 vlog 模板 · 渲染入口
// 1) puppeteer 打开 index.html，按 content.json 逐帧调 window.renderAt(t)，截透明字幕层 PNG（同一状态只截一次）；
// 2) 把时间轴、风格常量、字幕层清单写进 build/plan.json；
// 3) 调 compose.py：读素材、裁切漂移调色、叠字幕层，ffmpeg 编码，并拼原声 + 章节卡音效。
//
//   node render.mjs <content.json>                        整片（带声音）
//   node render.mjs <content.json> --seg c3               只渲染一段
//   node render.mjs <content.json> --from 0 --to 60       帧区间 [from, to)
//   node render.mjs <content.json> --frames 0,240,480     单帧 PNG
//   node render.mjs <content.json> --at 1.5,8.2           单帧 PNG（按秒）
//   其他：--out <目录>（默认 content.json 旁边的 out/）  --no-audio
// 环境变量：CHROME_PATH（不设就用本机安装的 Chrome 稳定版）、PYTHON（不设就用 python）
import http from 'http'; import fs from 'fs'; import path from 'path'; import os from 'os';
import { spawnSync } from 'child_process'; import { fileURLToPath } from 'url';
import puppeteer from 'puppeteer-core';
// 渲染模式：默认开 GPU（快，日常预览和样片用）。逐字节确定的软件光栅只在需要时开：
// RENDER_STRICT=1、--strict 或 check 模式（分段渲染再拼接、出成片前验证）。GPU 下乱序渲染可能差 1-3 个亮度级，肉眼看不出。
const STRICT = process.env.RENDER_STRICT === "1" || process.argv.some(a => a === "--strict" || /check/.test(a));
const SOFT_FLAGS = ["--disable-gpu", "--disable-gpu-compositing", "--disable-gpu-rasterization", "--disable-accelerated-2d-canvas", "--num-raster-threads"];
const GPU_FLAGS = ["--enable-gpu", "--ignore-gpu-blocklist", ...(process.platform === "win32" ? ["--use-angle=d3d11"] : [])];
const renderMode = (args) => STRICT ? args : [...args.filter(a => !SOFT_FLAGS.includes(a.split("=")[0])), ...GPU_FLAGS.filter(g => !args.includes(g))];

const HERE = path.dirname(fileURLToPath(import.meta.url));
const argv = process.argv.slice(2);
if (!argv[0]) { console.error('用法: node render.mjs <content.json> [--seg id | --from F --to F | --frames a,b | --at s1,s2] [--out dir] [--no-audio]'); process.exit(2); }
const contentPath = path.resolve(argv[0]);
const opt = k => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : undefined; };
const content = JSON.parse(fs.readFileSync(contentPath, 'utf8'));
const outDir = path.resolve(opt('--out') || path.join(path.dirname(contentPath), 'out'));
const build = path.join(outDir, 'build'), ovDir = path.join(build, 'overlay');
fs.mkdirSync(ovDir, { recursive: true });

const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.json': 'application/json' };
const srv = http.createServer((q, r) => {
  const u = decodeURIComponent(q.url.split('?')[0]), p = path.join(HERE, u === '/' ? 'index.html' : u);
  if (!p.startsWith(HERE)) { r.writeHead(403); return r.end(); }
  fs.readFile(p, (e, d) => { if (e) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'Content-Type': MIME[path.extname(p)] || 'application/octet-stream' }); r.end(d); });
});
await new Promise(res => srv.listen(0, '127.0.0.1', res));

const [W, H] = content.size;
const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'ctv-'));
const launch = { headless: true, userDataDir, args: ['--no-sandbox', '--font-render-hinting=none', '--force-color-profile=srgb', '--disable-lcd-text', '--disable-gpu', '--disable-accelerated-2d-canvas', '--disable-gpu-rasterization', '--num-raster-threads=1'] };
launch.args = renderMode(launch.args);
if (process.env.CHROME_PATH) launch.executablePath = process.env.CHROME_PATH; else launch.channel = 'chrome';
const browser = await puppeteer.launch(launch);
const page = await browser.newPage();
await page.setViewport({ width: W, height: H, deviceScaleFactor: 1 });
page.on('pageerror', e => { console.error('[pageerror]', e.message); process.exit(1); });
await page.goto(`${["http", "//127.0.0.1"].join(":")}:${srv.address().port}/index.html`);   // 本机静态服务
const plan = await page.evaluate(c => window.loadContent(c), content);

// 要渲染哪些帧
let mode = 'video', frames;
if (opt('--frames') || opt('--at')) {
  mode = 'stills';
  frames = opt('--frames') ? opt('--frames').split(',').map(Number) : opt('--at').split(',').map(s => Math.round(+s * plan.fps));
} else {
  let a = 0, b = plan.nframes;
  if (opt('--seg')) { const s = plan.segments.find(x => x.id === opt('--seg')); if (!s) { console.error('没有这一段:', opt('--seg')); process.exit(2); } a = s.f0; b = s.f0 + s.n; }
  if (opt('--from')) a = +opt('--from');
  if (opt('--to')) b = Math.min(plan.nframes, +opt('--to'));
  frames = []; for (let f = a; f < b; f++) frames.push(f);
}
frames = frames.map(f => Math.max(0, Math.min(plan.nframes - 1, f)));

// 字幕层：同一状态只截一次
const keyFile = new Map(), overlay = {}; let n = 0;
for (const f of frames) {
  const key = await page.evaluate(t => window.overlayKey(t), f / plan.fps);
  if (key === '[]') { overlay[f] = null; continue; }
  if (!keyFile.has(key)) {
    const file = `o_${String(n++).padStart(4, '0')}.png`;
    await page.evaluate(t => window.renderAt(t), f / plan.fps);
    await page.screenshot({ path: path.join(ovDir, file), omitBackground: true, type: 'png' });
    keyFile.set(key, file);
  }
  overlay[f] = keyFile.get(key);
}
await browser.close(); srv.close();
try { fs.rmSync(userDataDir, { recursive: true, force: true }); } catch {}
console.log(`字幕层 ${keyFile.size} 张（${frames.length} 帧）`);

const base = path.basename(contentPath, '.json');
const job = {
  mode, frames, overlay, overlay_dir: ovDir, content, content_dir: path.dirname(contentPath), plan,
  out_dir: outDir, build_dir: build, name: content.name || base, audio: !argv.includes('--no-audio'),
};
const jobPath = path.join(build, 'plan.json');
fs.writeFileSync(jobPath, JSON.stringify(job));
const py = process.env.PYTHON || 'python';
const r = spawnSync(py, [path.join(HERE, 'compose.py'), jobPath], { stdio: 'inherit' });
process.exit(r.status ?? 1);
