// 暗场辉光一镜到底 模板 · 渲染（改自《人类发展史》的 render.mjs）
// puppeteer 打开 index.html，注入 content.json，逐帧调 window.renderAt(t) 截图，ffmpeg 合成。
//
//   node render.mjs <content.json>                              整片 → out/<name>.mp4（无声，配乐见 tools/mix.py）
//   node render.mjs <content.json> --from 3 --to 5              只渲染 [3 s, 5 s)
//   node render.mjs <content.json> --frames 0,450,880           单帧 PNG → out/stills/
//   node render.mjs <content.json> --at 1.5,12                  单帧 PNG（按秒）
//   node render.mjs <content.json> --events                     导出音效事件 → out/events.json（给 tools/mix.py）
//   其他：--out <目录>（默认 content.json 旁边的 out/）  --workers 3
// 环境变量：CHROME_PATH（不设就用本机 Chrome 稳定版）、FFMPEG（不设就用 PATH 里的 ffmpeg）
import http from 'http'; import fs from 'fs'; import path from 'path'; import os from 'os';
import { spawn, execFileSync } from 'child_process'; import { fileURLToPath } from 'url';
import puppeteer from 'puppeteer-core';
// 渲染模式：默认开 GPU（快，日常预览和样片用）。逐字节确定的软件光栅只在需要时开：
// RENDER_STRICT=1、--strict 或 check 模式（分段渲染再拼接、出成片前验证）。GPU 下乱序渲染可能差 1-3 个亮度级，肉眼看不出。
const STRICT = process.env.RENDER_STRICT === "1" || process.argv.some(a => a === "--strict" || /check/.test(a));
const SOFT_FLAGS = ["--disable-gpu", "--disable-gpu-compositing", "--disable-gpu-rasterization", "--disable-accelerated-2d-canvas", "--num-raster-threads"];
const GPU_FLAGS = ["--enable-gpu", "--ignore-gpu-blocklist", ...(process.platform === "win32" ? ["--use-angle=d3d11"] : [])];
const renderMode = (args) => STRICT ? args : [...args.filter(a => !SOFT_FLAGS.includes(a.split("=")[0])), ...GPU_FLAGS.filter(g => !args.includes(g))];

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FFMPEG = process.env.FFMPEG || 'ffmpeg';
const argv = process.argv.slice(2);
if (!argv[0]) { console.error('用法: node render.mjs <content.json> [--from s --to s | --frames a,b | --at s1,s2 | --events] [--out dir] [--workers n]'); process.exit(2); }
const contentPath = path.resolve(argv[0]);
const opt = (k, d) => { const i = argv.indexOf(k); return i >= 0 ? argv[i + 1] : d; };
const content = JSON.parse(fs.readFileSync(contentPath, 'utf8'));
const outDir = path.resolve(opt('--out', path.join(path.dirname(contentPath), 'out')));
fs.mkdirSync(outDir, { recursive: true });
const [W, H] = content.size, fps = content.fps || 30;

const MIME = { '.html': 'text/html; charset=utf-8', '.js': 'text/javascript; charset=utf-8', '.json': 'application/json' };
const srv = http.createServer((q, r) => {
  const u = decodeURIComponent(q.url.split('?')[0]), p = path.join(HERE, u === '/' ? 'index.html' : u);
  if (!p.startsWith(HERE)) { r.writeHead(403); return r.end(); }
  fs.readFile(p, (e, d) => { if (e) { r.writeHead(404); return r.end(); } r.writeHead(200, { 'Content-Type': MIME[path.extname(p)] || 'application/octet-stream' }); r.end(d); });
});
await new Promise(res => srv.listen(0, '127.0.0.1', res));
const port = srv.address().port;

async function open() {
  const userDataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'glow-'));
  const launch = { headless: true, userDataDir, args: ['--no-sandbox', '--font-render-hinting=none', '--force-color-profile=srgb', '--disable-lcd-text', '--disable-gpu', '--disable-accelerated-2d-canvas', '--disable-gpu-rasterization', '--num-raster-threads=1'] };
launch.args = renderMode(launch.args);
  if (process.env.CHROME_PATH) launch.executablePath = process.env.CHROME_PATH; else launch.channel = 'chrome';
  const browser = await puppeteer.launch(launch);
  const page = await browser.newPage();
  await page.setViewport({ width: W, height: H, deviceScaleFactor: 1 });
  page.on('pageerror', e => { console.error('[pageerror]', e.message); process.exit(1); });
  page.on('console', m => { if (m.type() === 'error') console.error('[page]', m.text().slice(0, 300)); });
  await page.goto(`${["http", "//127.0.0.1"].join(":")}:${port}/index.html`);   // 本机静态服务
  const info = await page.evaluate(c => window.loadContent(c), content);
  return { browser, page, userDataDir, info };
}
const close = async o => { await o.browser.close(); try { fs.rmSync(o.userDataDir, { recursive: true, force: true }); } catch {} };
const name = content.name || path.basename(contentPath, '.json');

if (argv.includes('--events')) {
  const o = await open();
  const ev = await o.page.evaluate(() => ({ dur: window.DUR, ev: window.EVENTS }));
  fs.writeFileSync(path.join(outDir, 'events.json'), JSON.stringify(ev));
  await close(o); console.log('events', ev.ev.length, path.join(outDir, 'events.json'));
} else if (opt('--frames') || opt('--at')) {
  const sd = path.join(outDir, 'stills'); fs.mkdirSync(sd, { recursive: true });
  const o = await open();
  const frames = opt('--frames') ? opt('--frames').split(',').map(Number) : opt('--at').split(',').map(s => Math.round(+s * fps));
  for (const f of frames) {
    await o.page.evaluate(x => window.renderAt(x), f / fps);
    const p = path.join(sd, `f${String(f).padStart(6, '0')}.png`);
    await o.page.screenshot({ path: p, type: 'png' }); console.log('still', p);
  }
  await close(o);
} else {
  const wk = +opt('--workers', 3), o0 = await open(), dur = o0.info.duration; await close(o0);
  const from = +opt('--from', 0), to = +opt('--to', dur), a0 = Math.round(from * fps), b0 = Math.min(Math.round(to * fps), Math.round(dur * fps)), per = Math.ceil((b0 - a0) / wk);
  const segDir = fs.mkdtempSync(path.join(outDir, '.segs-')), t0 = Date.now();
  await Promise.all([...Array(wk)].map(async (_, w) => {
    const a = a0 + w * per, b = Math.min(b0, a + per); if (a >= b) return;
    const o = await open();
    const ff = spawn(FFMPEG, ['-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', String(fps), '-c:v', 'mjpeg', '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '16', '-pix_fmt', 'yuv420p', `seg_${w}.mp4`], { cwd: segDir, stdio: ['pipe', 'inherit', 'inherit'] });
    const done = new Promise(r => ff.on('close', r));
    for (let f = a; f < b; f++) {
      await o.page.evaluate(x => window.renderAt(x), f / fps);
      const buf = await o.page.screenshot({ type: 'jpeg', quality: 94 });
      if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
      if ((f - a) % 150 === 0) console.log(`w${w} ${f - a}/${b - a} ${((Date.now() - t0) / 1000).toFixed(0)}s`);
    }
    ff.stdin.end(); await done; await close(o);
  }));
  const n = [...Array(wk)].map((_, w) => w).filter(w => a0 + w * per < b0);
  fs.writeFileSync(path.join(segDir, 'segs.txt'), n.map(w => `file 'seg_${w}.mp4'`).join('\n'));
  execFileSync(FFMPEG, ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', 'segs.txt', '-c', 'copy', 'merged.mp4'], { cwd: segDir, stdio: 'inherit' });
  const full = a0 === 0 && b0 === Math.round(dur * fps), out = path.join(outDir, full ? `${name}.mp4` : `${name}_${a0}-${b0}.mp4`);
  fs.renameSync(path.join(segDir, 'merged.mp4'), out); fs.rmSync(segDir, { recursive: true, force: true });
  console.log('done', out, b0 - a0, 'frames', ((Date.now() - t0) / 1000).toFixed(0) + 's');
}
srv.close(); process.exit(0);
