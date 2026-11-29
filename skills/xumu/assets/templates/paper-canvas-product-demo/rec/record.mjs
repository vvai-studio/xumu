// 真实录屏助手：在无头 Chrome 里打开真实页面，按脚本真的移动鼠标、滚动、点击、打字，逐帧截图成 30 fps 序列。
//   node rec/record.mjs <take 脚本.mjs> [--out 输出目录]
// 输出：<输出目录>/f/00000.jpg …（默认 3840×2160：1280×720 CSS 像素 × 3 倍密度，推近 2.4 倍界面字仍清楚）
//       <输出目录>/take.json（帧数、标记点 marks、探针矩形 probes —— content.json 的录屏槽直接引用）
// 默认输出目录：take 脚本旁边、和脚本同名的文件夹。
//
// take 脚本的写法见 rec/example_take.mjs：
//   export const url = "demo_page.html";     // http(s) 地址，或相对脚本的本地 html
//   export const viewport = [1280, 720];      // CSS 像素（可省）
//   export const scale = 3;                   // 像素密度（可省）
//   export async function setup() {}          // 可省：录之前起本机服务、恢复演示数据
//   export async function teardown() {}       // 可省
//   export async function run(r) { await r.hold(1); await r.moveTo("#go"); await r.click(); ... }
//
// 只录真实页面：用户自己的产品或官方公开演示。别录带第三方素材的页面区域（录之前先看一遍会滚到哪儿）。
// 无头浏览器不画系统光标，脚本会往页面里注入一个跟随鼠标事件的箭头光标。
import fs from "node:fs";
import path from "node:path";
import puppeteer from "puppeteer-core";
import { pathToFileURL } from "node:url";

const argv = process.argv.slice(2), flags = {}, pos = [];
for (let i = 0; i < argv.length; i++) { if (argv[i].startsWith("--")) flags[argv[i].slice(2)] = argv[++i]; else pos.push(argv[i]); }
if (!pos[0]) { console.error("用法：node rec/record.mjs <take 脚本.mjs> [--out 目录]"); process.exit(1); }
const TAKE_FILE = path.resolve(pos[0]);
const T = await import(pathToFileURL(TAKE_FILE).href);
const OUT = path.resolve(flags.out || path.join(path.dirname(TAKE_FILE), path.basename(TAKE_FILE, path.extname(TAKE_FILE))));
const FPS = T.fps || 30, VP = T.viewport || [1280, 720], SCALE = T.scale || 3;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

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

if (T.setup) await T.setup();
const browser = await puppeteer.launch({
  executablePath: findChrome(), headless: "new",
  args: ["--use-angle=d3d11", "--enable-gpu", "--ignore-gpu-blocklist", "--hide-scrollbars", "--force-color-profile=srgb", "--font-render-hinting=none"],
});
const page = await browser.newPage();
await page.emulateMediaFeatures([{ name: "prefers-color-scheme", value: T.colorScheme || "light" }]);
await page.setViewport({ width: VP[0], height: VP[1], deviceScaleFactor: SCALE });

// 注入光标：白边黑箭头，按下时缩小
const injectCursor = () => page.evaluate(() => {
  if (document.getElementById("__cur")) return;
  const c = document.createElement("div");
  c.id = "__cur";
  c.innerHTML = '<svg width="22" height="30" viewBox="0 0 22 30"><path d="M2 2 L2 24 L7.5 18.8 L11.4 27.6 L15 26 L11.2 17.4 L18.6 17.4 Z" fill="#111" stroke="#fff" stroke-width="2" stroke-linejoin="round"/></svg>';
  Object.assign(c.style, { position: "fixed", left: "0", top: "0", zIndex: 2147483647, pointerEvents: "none", transformOrigin: "2px 2px", willChange: "transform", filter: "drop-shadow(0 2px 3px rgba(0,0,0,.35))" });
  document.documentElement.appendChild(c);
  let x = -50, y = -50, s = 1;
  const put = () => (c.style.transform = `translate(${x - 2}px,${y - 2}px) scale(${s})`);
  put();
  addEventListener("mousemove", (e) => { x = e.clientX; y = e.clientY; put(); }, true);
  addEventListener("mousedown", () => { s = 0.82; put(); }, true);
  addEventListener("mouseup", () => { s = 1; put(); }, true);
});

// 逐帧录：每一帧先把鼠标 / 滚轮推进到该时刻，再截一张图。事件都是真实的，页面自己的反应照常发生
fs.rmSync(OUT, { recursive: true, force: true });
fs.mkdirSync(path.join(OUT, "f"), { recursive: true });
let frame = 0, mx = T.mouse?.[0] ?? VP[0] * 0.7, my = T.mouse?.[1] ?? VP[1] * 0.72;
const marks = [], probes = {};
const ease = (k) => 0.5 - 0.5 * Math.cos(Math.PI * k);
async function shot() {
  await sleep(T.settleMs ?? 40);
  await page.screenshot({ path: path.join(OUT, "f", String(frame).padStart(5, "0") + ".jpg"), type: "jpeg", quality: 92 });
  frame++;
}
const center = async (sel, text, fx = 0.5, fy = 0.5) => page.evaluate(([sel, text, fx, fy]) => {
  const e = [...document.querySelectorAll(sel)].find((e) => (!text || e.textContent.includes(text)) && e.getBoundingClientRect().width);
  if (!e) return null; const r = e.getBoundingClientRect(); return { x: r.left + r.width * fx, y: r.top + r.height * fy };
}, [sel, text, fx, fy]);
const r = {
  page, get frame() { return frame; }, fps: FPS,
  mark(name) { marks.push({ name, t: +(frame / FPS).toFixed(3), frame }); },
  async hold(sec) { for (let i = 0, n = Math.round(sec * FPS); i < n; i++) await shot(); },
  async move(p, sec = 0.6) {
    const x0 = mx, y0 = my, n = Math.max(1, Math.round(sec * FPS));
    for (let i = 1; i <= n; i++) { const e = ease(i / n); mx = x0 + (p.x - x0) * e; my = y0 + (p.y - y0) * e; await page.mouse.move(mx, my); await shot(); }
  },
  async moveTo(sel, sec = 0.6, { text = "", fx = 0.5, fy = 0.5 } = {}) { const p = await center(sel, text, fx, fy); if (!p) throw new Error("页面上找不到 " + sel + " " + text); await r.move(p, sec); },
  async click() { await page.mouse.down(); await shot(); await shot(); await shot(); await page.mouse.up(); await shot(); },
  async wheel(dy, sec = 1) {
    let done = 0; const n = Math.max(1, Math.round(sec * FPS));
    for (let i = 1; i <= n; i++) { const want = Math.round(dy * ease(i / n)); await page.mouse.wheel({ deltaY: want - done }); done = want; await shot(); }
  },
  async type(text, framesPerChar = 1) { for (const ch of text) { await page.keyboard.sendCharacter(ch); for (let k = 0; k < framesPerChar; k++) await shot(); } },
  async paste(text) { await page.keyboard.sendCharacter(text); await shot(); },
  // 探针：记下元素此刻的矩形（CSS 像素），合成时箭头和推近按它定位
  async probe(name, sel, text = "") {
    probes[name] = await page.evaluate(([sel, text]) => {
      const els = [...document.querySelectorAll(sel)].filter((e) => (!text || e.textContent.includes(text)) && e.getBoundingClientRect().width);
      els.sort((a, b) => a.textContent.length - b.textContent.length);
      const e = els[0]; if (!e) return null; const q = e.getBoundingClientRect();
      return { x: +q.left.toFixed(1), y: +q.top.toFixed(1), w: +q.width.toFixed(1), h: +q.height.toFixed(1) };
    }, [sel, text]);
    if (probes[name]) probes[name].frame = frame; else console.warn("探针没找到：", name, sel, text);
  },
  async open(url) {
    await page.goto(url, { waitUntil: "networkidle0" });
    await sleep(T.loadWaitMs ?? 1200);
    await injectCursor();
    await page.mouse.move(mx, my);
    await sleep(300);
  },
};

const url = /^(?:https?|file):/.test(T.url || "") ? T.url : pathToFileURL(path.resolve(path.dirname(TAKE_FILE), T.url || "")).href;
try {
  if (T.url) await r.open(url);
  await T.run(r);
} finally {
  await browser.close();
  if (T.teardown) await T.teardown();
}
fs.writeFileSync(path.join(OUT, "take.json"), JSON.stringify({ take: path.basename(OUT), frames: frame, fps: FPS, size: [VP[0] * SCALE, VP[1] * SCALE], css_viewport: VP, marks, probes, recorded_at: new Date().toISOString(), method: "逐帧：真实鼠标/滚轮/键盘事件 + 每帧截图" }, null, 1));
console.log(path.basename(OUT), "帧", frame, marks.map((m) => m.name + "@" + m.t).join(" "));
