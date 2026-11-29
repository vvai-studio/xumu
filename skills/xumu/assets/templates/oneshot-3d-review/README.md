# 粉焰一镜评测 · 模板（oneshot-3d-review）

## 1. 这个模板做出什么样的画面

横屏 1920×1080、30 fps 的评测片。整体是暖酒红近黑的 3D 世界（Three.js + UnrealBloom 霓虹辉光），脚下是粉色时间轴和点阵地面，中央立着一面会受伤的线框砖墙，当隐喻物体（例如“云端价格墙”）。

MG 段一镜到底，镜头一直在世界里飞，不硬切。全片按评测仪式走：

1. 冷开场：截图卡、甩镜到霓虹产品名、日期，彗星撞墙出裂缝、墙被粉色侵染；
2. 声明卡，样片小窗放大成全屏；
3. 闪切倒带，白色产品名，霓虹 LET'S GO，硬切；
4. 1–3 段真实样片全屏裸放，只挂粉白分体 chip 和等宽计数；
5. 样片缩回卡片，目录卡推穿进第一章：排位表飞格；
6. 回目录推穿进第二章：线框柱和计数逐帧联动，大数字砸下；
7. 拉远回到同一面墙，再撞一次。

来源：风格 `oneshot-3d-review` 的验收样片《粉焰一镜评测 · faster-whisper》v4.3（2026-11-29，随包版）。模板沿用它的渲染代码，题目相关的东西都挪进了 `content.json`。

## 2. 文件说明

| 文件 | 作用 |
|---|---|
| `index.html` | 页面骨架。importmap 指向 `node_modules/three`；色板和字体由 main.js 写进 CSS 变量 |
| `main.js` | 引擎。顶部是风格常量，下面依次是读内容、时间表、素材槽、3D 世界四个区域、HUD、相机、每帧合成。对外暴露 `window.renderAt(t)`，它是 t 的纯函数 |
| `lib.js` | 缓动、补间、确定性伪随机（样片共用底座，原样保留） |
| `render.mjs` | puppeteer 逐帧截图，管道给 ffmpeg：出单帧、一段、整片，并做确定性检查 |
| `package.json` | 依赖：`three` 0.170.0、`puppeteer-core` 23.11.1（和样片同版本） |
| `example/content.json` | 示例：45.9 秒，评测虚构的“DemoTool”。数字、素材全是示意 |
| `example/make_placeholders.py` | 用 ffmpeg lavfi 生成三段占位样片帧（testsrc2 / testsrc / rgbtestsrc）和一张占位截图 |

## 3. 怎么开始一部新片

1. 把整个模板文件夹复制到镜头或工程目录。
2. 安装依赖：`npm install`（Windows 用 `npm.cmd install`）。需要本机装有 Chrome（或 Edge），找不到时设 `CHROME_PATH`；ffmpeg 要在 PATH 里。
3. 想先看示例效果，就运行 `python example/make_placeholders.py`，然后 `node render.mjs stills 2,8.5,16,34,44.5`。
4. 改 `content.json`（放哪儿都行，用 `--content` 指过去；素材路径相对 content.json）。

### 3.1 content.json 字段

**基础**

| 字段 | 说明 |
|---|---|
| `meta` | `duration`、`fps`、`size`。版面按 1920×1080 设计，同比例放大 |
| `words` | 口播逐字或逐词时间 `[{ "w", "t0", "t1" }]`，给锚点用。可以留空，全部写秒数 |
| `captions` | 字幕 `[{ "text", "t0", "t1" }]` |
| `titles` | 左上粉白双色大标题 `[{ "tin", "tout", "lines": ["白字行", { "text", "accent": [粉色字的序号] }] }]`。7 帧上浮入场、5 帧退场 |

**`times`：仪式的节拍点，都必填**

| 键 | 含义 |
|---|---|
| `wallUp` | 墙升起 |
| `shotA` / `price` | 截图卡 A / 墙上大数字 |
| `whip0` | 甩镜起点 |
| `product` / `shotB` / `date` | 霓虹产品名 / 截图卡 B / 日期 |
| `hit` | 彗星撞墙 |
| `disc` / `discTx` / `discOut` | 声明卡出现 / 开始逐字 / 退场 |
| `winIn` / `winGrow` | 样片小窗飞入 / 放大成全屏 |
| `recap` / `name` / `gong` | 闪切开始 / 白色产品名 / LET'S GO |
| `smp` / `back` | 样片段开始 / 缩回卡片 |
| `tocA` / `selA` | 目录出现 / 选中第一章 |
| `toc` / `sel` | 回目录 / 选中第二章 |
| `colA` / `ghostB` / `drop` | 柱 A 长高 / 柱 B 虚影 / 大数字砸下 |
| `end` | 收尾标题 |
| `wall2` / `comet2` | 结尾墙升起 / 第二颗彗星 |

可选键：`tlDraw`、`tocUpA`、`shotAOut`、`shotBOut`、`shotA2Out`。推穿、白闪、落地等其余时刻由引擎按风格帧数自动算。

**3D 世界里的内容**

| 字段 | 说明 |
|---|---|
| `timeline` | 时间轴刻度 `labels`（最多 12 个）、`marker`（今天落在第几个刻度，可带小数）、`date: { left, sep, right, sub }` |
| `wall` | 墙上的数字牌 `big`、`unit`、`note`（写口径） |
| `product` | `name`（霓虹名，也用于白色产品名）、`chip: [左, 右]`、`kicker`（产品名上方的等宽小字） |
| `shots.a` / `shots.b` | 截图卡，A 在冷开场和第二章各出一次，B 在产品名旁。字段：`src`（写 `null` 就画“示意”斜纹占位）、`aspect`（高 / 宽）、`highlight: [左%, 上%, 宽%, 高%]`（荧光笔条）、`badge`、`source`（出处行：发布方 · 网址 · 截取日期） |

**样片与仪式**

| 字段 | 说明 |
|---|---|
| `disclaimer` | 声明卡 `label`、`text`、`accent_from`（从第几个字起变粉）、`sub` |
| `window_caption` | 样片小窗左上的小字 |
| `gong` | 霓虹口号，默认 `LET'S GO` |
| `samples` | 1–3 段真实样片，见下表 |
| `recap` | 闪切回顾：`[[帧数, 世界时间秒], [帧数, { "sample": i, "frame": f }], …]`，每张 2–5 帧 |

`samples` 每段的字段：

| 字段 | 说明 |
|---|---|
| `name` | 样片名 |
| `frames` | 帧序列，如 `media/s1/f%03d.jpg` |
| `count` / `start_number` | 帧数 / 起始帧号 |
| `chip: [类别, 子类]` | 左上分体 chip |
| `counter` | chip 下方的等宽计数行，如“产品 · 01 / 03 · 本机录屏” |
| `speed` | 加速倍数，计数行写“N× 加速” |
| `live_from` | 第几帧起计数行改写“实时” |
| `result` | 排位卡右下的大数字 |
| `stats` | 排位行右侧：`main`、`main_label`、`second`、`second_label`、`note` |
| `tier` | 落在第几档：0 夯 … 4 拉完了 |
| `fly_at` | 落格时刻，要对准口播里的评级词 |
| `t0` | 可选，这段样片的起点（默认把 `smp`–`back` 等分） |

**两章**

| 字段 | 说明 |
|---|---|
| `ranking` | 排位表标题 `title`、`accent`（粉色部分）、`sub`，档名可用 `tiers` 覆盖 |
| `toc` | 两张目录卡的字：第一章是排位，第二章是线框柱 |
| `compare.a` | 云端那根柱：`label`、`prefix`、`value`、`decimals`、`suffix`、`formula`（算式）、`height` |
| `compare.b` | 本机那一侧：`label`、`drop`（砸下的大数字）、`drop_sub` |

**时间写法**和纸面模板一样：秒数，或口播锚点 `"@词"`、`"@词#2"`、`"@词:end"`、`"@词-0.1"`。锚点查 `words`，来源可以是 `scripts/cue.py` 的逐字时间，也可以是 Edge TTS 的 WordBoundary。换配音后重写 `words`，再把 `times` 写成锚点，画面跟着口播走。

### 3.2 换素材

- **样片**：放评测对象的真实输出（官方公开演示，或自己实测跑出的结果）。先切成帧：`ffmpeg -i out.mp4 -vf fps=30,scale=1920:1080 -start_number 1 media/s1/f%03d.jpg`。
  - 等待段可以整数倍加速后再切；`speed` 写倍数，`live_from` 写结果吐出、回到实时的那一帧。
  - 结果至少留 2.5 s。
  - 样片上不加箭头、圈注、解说字。
- **控制台类样片**：用大字窄窗录（约 56 列 × 13 行），放大到 1920 宽时每列约 34 px，手机也能读。不录鼠标，让测试程序自己打印用时和指标。
- **截图**：只裁不改字，荧光笔条按原图百分比坐标放，`source` 写发布方、网址、截取日期。不随包分发的第三方截图写 `"src": null`，画面自动换成“示意”斜纹占位。

### 3.3 渲染命令

```bash
node render.mjs stills 2,8.5,16 --content 工程/content.json        # 几张单帧 PNG → 工程/render/
node render.mjs frame 34.5 --content 工程/content.json              # 一张单帧
node render.mjs video 28 33 --content 工程/content.json             # 只渲染 28–33 s 这一段（无声 mp4）
node render.mjs video --content 工程/content.json --out 工程/out/v1.mp4   # 整片
node render.mjs check --content 工程/content.json                  # 确定性检查（重复帧、乱序帧比 SHA256）
node render.mjs info --content 工程/content.json                   # 时长、时间表、样片占比
```

成片无声，配音、配乐、音效按序幕的混音流程另合。样片原声可以在混音时按 `times.smp` 起点叠进去。

## 4. 风格参数在代码哪里

| style.json 字段 | main.js 常量 |
|---|---|
| `spec.palette` / `brief.material`（暖酒红黑底、卡片底、粉色家族、线框粉、暗红填充、信息白、元数据灰） | `C` |
| 隐喻物体先中性灰、受伤后被粉色侵染 | `WALL_LOOK`，以及 `world()` 里的 `tint` |
| 排位表五档语义色（唯一允许的第二色） | `TIER_COLORS`、`TIER_NAMES` |
| `spec.fonts`（思源黑体 900 / Bahnschrift 数字 / Consolas 等宽） | `FONT_STACK`、`NUM_FACES`、`MONO_FACES` |
| `brief.type`（标题 112 px、字幕 50 px） | `TYPE` |
| `brief.motion` 帧数，见下面一行 | `FR` |
| `brief.camera`：一镜到底、重新取景 32 帧、甩镜 20 帧、推穿、空闲漂移 | `K` 关键帧表、`camAt()`、`easeWhip` |
| 霓虹辉光 | `BLOOM` |
| `forbidden` 里唯一允许的镜头抖动：落地震 | `SHAKE` |
| 截图卡、样片 chip、声明卡、目录卡、排位表的外形 | index.html 的 `.shot` `.toc` `.tier` `.scard`，以及 main.js 的 `chipHTML`、`disc` |

`FR` 里的帧数：

- 标题入 7 / 出 5；
- 卡片 back-out 过冲 8%；砸下 11 帧、过冲 12%；
- 墙升 34 帧；裂缝生长 21 帧、发光 15 帧；
- 小窗飞入 14 帧、放大 20 帧；缩回 20 帧；
- 飞格 14 帧；
- 推穿 14 + 16 帧匀速推近、12 帧白闪、6 帧解虚；
- 计数联动 24 帧；
- 声明卡 2.6 帧/字。

## 5. 改动边界

**可以按新内容调：**

- 全部文字、数字和口径；
- 时间轴刻度和日期；
- 截图卡（有或无）、样片段数（1–3）与每段的倍速；
- 排位落档；
- 两章的标题和柱子数值；
- 所有节拍时间，片长随之变。

**风格本身，别动：**

- 色相锁定暖酒红黑 + 粉色单一家族，排位语义色除外；
- MG 段 0 次硬切：硬切只在闪切回顾和进出样片时；
- 评测仪式的顺序：声明卡 → 小窗放大 → 闪切 → 产品名 → LET'S GO → 样片 → 缩回 → 目录先出现 → 推穿 → 回目录（讲过的卡变暗）→ 推穿；
- 推穿两段推近用匀速；
- 首尾回到同一面墙；
- 帧数和过冲量。

**踩过的坑（摘自样片三轮复检和 style.json）：**

- **目录必须在讲第一章之前出现**，推穿推近用匀速。用 ease-in 时前 1 s 几乎不动，看起来像卡住。
- **样片要留够读的时间**：
  - 每段约 4.6 s；
  - 加速过的样片必须在计数行标倍速，结果出来后改写“实时”，结果至少留 2.5 s；
  - 计数行字号不小于 30 px。
- **价格对比选同类型号**，画面写清口径（如“现行型号最低价”）。墙上写累计口径（如“$270 / 1000 小时”）比单价立得住。示意数据一律标“示意”。

## 6. 依赖与已知限制

- 依赖：Node 18 以上、`three` 0.170.0、`puppeteer-core` 23.11.1、本机 Chrome 或 Edge（WebGL 走 GPU）、ffmpeg。
- 字体：请安装免费的**思源黑体 / Noto Sans SC**。数字用 Windows 自带的 Bahnschrift，等宽用 Consolas。没有时退到思源黑体，数字字形会变。数字体和等宽体只覆盖 ASCII（`unicode-range`），中文一律走思源黑体，这是为了确定性，别改回普通的字体串。
- 结构是固定的一条仪式线：两章、一面墙、一条时间轴。想要三章或换隐喻物体（山、塔），要改 3D 区域和相机关键帧表 `K`。这不是填内容能做到的。
- 样片最多 3 段（排位表的排队位和缩回取景按 3 段排）。
- 确定性：
  - `renderAt` 每帧先摘掉整页、等两帧再画，每帧多花约 30 ms；
  - render.mjs 用 CPU 光栅 + 软件合成；
  - 这样同一帧重复渲染、乱序渲染的 PNG 逐字节一致。别删这些开关。
- 示例的时间是样片原片的节拍，口播是示意字幕，没有配音文件。

## 渲染模式（2026-11-30 起）

默认开 GPU，快，日常预览、样片、整条成片都用它。GPU 下同一帧乱序渲染可能差 1–3 个亮度级，肉眼看不出。需要逐字节一致时切软件光栅：设环境变量 `RENDER_STRICT=1`、加 `--strict`，或跑 `check`（自动切）。分段渲染再拼接、出成片前的确定性验证用这个模式。上文提到的 `--gpu` / `RENDER_GPU` 开关仍然兼容，已不必再加。
