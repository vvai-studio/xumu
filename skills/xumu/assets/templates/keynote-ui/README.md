# 模板：发布会式界面动效（keynote-ui）

## 1. 做出什么样的画面

横屏 1920×1080 / 30 fps，约 15 秒一组。为这句话专门虚构的软件界面当主角：浅灰底上一张白色微倾斜圆角卡，带光晕的蓝紫光标点击界面、牵动折线和计数；新卡带模糊滑入盖住旧卡，几张卡最后合成一张深色大卡；讲情绪时切到全屏素材，大字不动、底下约 0.4 秒快切一条；讲数量时切黑金：缩略图绕圈、粒子汇向中心、圈换成金色大数字滚动后炸开；结尾模糊转清晰换字，再章节式落版。三套皮肤（浅灰卡片 / 全屏素材 / 黑金）之间硬切。

来源：风格 `keynote-ui`，样片《序幕 15 秒风格样片》（2026-11-02，横屏 15.3 秒，本人看过确认“准”，即图库里的 keynote-ui 样片）。引擎从样片的 `scene.js` / `index.html` / `render.mjs` 抽出来，五段各成一种可复用的“段”。

## 2. 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 全部样式（色板、卡片、黑金、落版）+ 光标、点阵、字幕、水印骨架 |
| `main.js` | 引擎：顶部是风格常量；5 种段（`ui_chart` `footage_cut` `card_stack` `gold_orbit` `swap_words`）；光标、点击圈、字幕；`window.renderAt(t)` 是 t 的纯函数 |
| `render.mjs` | 本地静态服务器 + 无头 Chrome 逐帧截图，管道给 ffmpeg |
| `package.json` | 只依赖 `puppeteer-core@23.5.0`（样片用的版本），不带 node_modules |
| `example/content.json` | 示意内容，5 段各用一次，15.3 秒 |
| `example/make_placeholders.py` | 用 ffmpeg lavfi 现场生成 6 条占位视频、12 张占位缩略图（不下载） |

## 3. 开始一部新片

1. 把整个文件夹复制到镜头或工程目录，例如 `edit/mg/keynote/`。
2. `npm install`（要有 Node 18+、ffmpeg 在 PATH、本机装了 Google Chrome；不在默认位置时设 `CHROME_PATH`）。
3. 想先看示例：`python example/make_placeholders.py`，再 `node render.mjs frame 8.75`。
4. 新建 `content.json`（素材路径相对 content.json），改这些字段：

| 字段 | 说明 |
|---|---|
| `width` `height` `fps` `duration` | 输出尺寸、帧率、总长。设计画布 1920×1080，别的尺寸等比缩放 |
| `mark` | 右下角水印文字，空 = 不显示 |
| `cue_file` / `words` / `lines` | 口播逐字时间，三选一（见下文“对口播时间”） |
| `captions` | 可选 `[{text, t0, t1}]`；样片习惯把顿号换成空格、数字写阿拉伯数字。不写就按标点自动断句 |
| `sections[]` | 一段一种皮肤，按顺序；`start` 是这段开始（硬切）的时间，段在下一段开始时结束 |
| `cursor[]` | 光标关键帧 `{at, to, dur}`：`to` 是坐标 `[x, y]` 或 `"段号:目标"`；`dur` 是移过去用的秒数，0 = 直接出现在那里。光标只在浅灰皮肤上显示 |
| `clicks[]` | 点击时刻，光标处放一个扩散圆环 |
| `audio` | 可选：配好的音轨，`video` 模式一起混进去 |

五种段的字段：

| kind | 皮肤 | 字段 |
|---|---|---|
| `ui_chart` | 浅灰 | `card {icon, title, subtitle, pills[], pill_on}`、`unit`（计数单位）、`tag {text, at}`、`line_at`（折线开始画）、`nodes:[{label, at, f}]`（`f` 是节点在折线上的位置 0–1，计数 = 已到的节点数）。光标目标：`pill` `head`（折线线头，会跟着走）`card` |
| `footage_cut` | 全屏素材 | `word` 大字、`size`、`clips:[{path, in}]`、`cut_every`（默认 0.385 秒一刀）、`badge` 角标 |
| `card_stack` | 浅灰 | `word {text, at, out, size}` 开场大字、`cards:[{icon, tone, title, desc, viz, at}]`（最多 4 张；`tone` 只能 `accent` / `pink` / `ink`；`viz` 是 `lines` / `swatches` / `bars`）、`merge {at, kicker, title, desc, pill}` 合成大卡。光标目标：`card:0`… `merge` |
| `gold_orbit` | 黑金 | `thumbs[]` 缩略图路径（12 张左右）、`ring_label`、`caption`、`number {to, at, land}`、`pick {index, at}`（点名那张放大描金，其余褪到 26%）、`badge` |
| `swap_words` | 浅灰 | `words:[{text, at, grad, size}]`（`grad` 用强调色到粉的渐变）、`end {kicker, title, sub, at}` 落版。光标目标：`word:0`… |

**替换素材槽。** `footage_cut.clips` 放真实画面（`real_footage`）或录屏（`screen_recording`）片段，mp4/webm，`in` 是入点；每刀只用约 0.4 秒，挑动作最明显的那一段。`gold_orbit.thumbs` 放真实截图或作品缩略图（16:9 左右）。用示意画面时在 `badge` 写“示意”。

**对口播时间。** 时间字段可以写秒数或锚点：`"@关键词"`、`"@关键词-0.06"`、`"@关键词>end+0.1"`、`"@排版#2"`（第 2 次出现）。锚点来源：
- 序幕 `cue.py` 的 `cue_chars.json`：`"cue_file": "../cue_chars.json"`；
- Edge TTS 的 WordBoundary 事件数组（`[{text, offset, duration}]`，100 ns）：同样填 `cue_file`；
- 还没配音：`lines:[{text, t0, t1}]`，每句按字均分，配音后再换。
样片的卡点：卡片 / 节点比词首早约 0.06 秒，换段比句首早 0.03–0.06 秒，光标移动 0.25–0.55 秒。

5. 渲染：

```bash
node render.mjs --content my/content.json frame 8.75             # 单帧 → out/frame_8.75.png
node render.mjs --content my/content.json stills 1,5.5,10        # 多帧 → out/stills/
node render.mjs --content my/content.json video 4.5 6.5          # 只渲一段
node render.mjs --content my/content.json video                  # 整片 → out/video.mp4
node render.mjs --content my/content.json check                  # 确定性检查（SHA256）
```

默认软件光栅化（逐像素确定）；`RENDER_GPU=1` 走 GPU 更快，但乱序渲染可能有 1 级灰度差。

## 4. 风格参数在代码哪里

| style.json 字段 | 位置 |
|---|---|
| `spec.palette` | `index.html` 的 `:root` 变量 `--bg0 --bg1 --ink --accent --pink --gold --black`；`main.js` 的 `TONES` `SUB_LIGHT` `SUB_DARK` `MARK_LIGHT` `MARK_DARK` |
| `spec.fonts` | `index.html` 的 `--cn`（标题 / 正文，微软雅黑 UI 粗）、`--cnl`（落版细体）、`--num`（数字） |
| `spec.notes`：入场 0.25 秒、blur 18→0、0.96→1 | `BLUR_PX` `BLUR_IN_S` `BLUR_OUT_S` `SCALE_FROM` |
| `spec.notes`：卡片倾斜与漂移 | `CARD_RX` `CARD_RY` `CARD_RZ` `CARD_SCALE`（卡片），`card_stack` 里的 `rotateX(5deg)` 和 `drift` |
| `signature_moves[0]` 光标牵动数据 | `CLICK_S` `DOTS_R` `CURSOR_MOVE_S`，`index.html` 的 `#cursor` `#halo` `.ring` `#dots` |
| `signature_moves[1]` 新卡带模糊滑入 | `SLIDE_S` `SLIDE_DX` `CARD_LAYOUT` `MERGE_S` `MERGE_SCALE` |
| `signature_moves[2]` 模糊转清晰换字 | `swap_words` 段 + `blurIn` / `blurOut` |
| `signature_moves[3]` 大字不动底下快切 | `CUT_EVERY` `FOOTAGE_FILTER` |
| `signature_moves[4]` 彩色褪成灰表态 | `OTHERS_FADE`（黑金段里没被点名的缩略图褪暗） |
| 黑金皮肤 | `ORBIT_RX` `ORBIT_RY` `ORBIT_SPIN` `PARTICLES` `BURST`，`index.html` 的 `.ring4` `.num4` |

## 5. 改动边界

**可以按新内容调：** 所有文字、数字、节点个数、卡片张数（1–4）、段的数量和顺序（同一种段可以用多次）、素材、缩略图、光标路线和点击、时长。按语义挑皮肤：讲事实用浅灰卡片（`ui_chart` `card_stack` `swap_words`），讲钱 / 数量用黑金（`gold_orbit`），讲情绪用全屏素材（`footage_cut`）。

**风格本身，别动：** 色板（只有一个蓝紫强调色，粉只在色块和渐变字里出现，金只属于黑金皮肤）、入场参数（不弹跳、不霓虹）、卡片倾斜角、光标样式、0.4 秒一刀的快切节奏、皮肤之间硬切。

**踩过的坑：**
1. 这条样片当时是直接手写的，没先比 Video Shotcraft，被本人指出过。用这个模板前先比 `cursor-flyover` `blur-slide` `orbit-ring-title-open` `list-stack-press` `doc-park-left-pill-deal` `aurora-bloom-bg-flip`，Shotcraft 已有的手法优先用卡片，模板只补光标牵引数据、褪色表态、大字快切素材这几处空缺。
2. 界面是为这句话虚构的示意重绘，但上面的数字要来自来源文件；不要把真实产品界面画得像截图。
3. 光标目标用 `"段号:目标"` 时，位置是按当帧布局实时量的（会跟着线头、卡片走）；目标段必须就是光标所在的那一段，否则量到的是隐藏元素。
4. 快切素材每帧都重新 seek 再画到 canvas 上，乱序渲染才逐像素一致；不要改成播放。

## 6. 依赖与已知限制

- Node 18+、ffmpeg、Google Chrome（或 Edge；Chromium 不带 H.264，视频素材要转 VP9 webm）。
- 字体按家族名引用，不打包：样片用 Windows 自带的微软雅黑 UI；其他系统请安装免费的 **思源黑体 / Noto Sans SC**（落版细体会回退到 Noto Sans SC 的细字重）。数字字体 Segoe UI 不在时回退 Inter / 雅黑。
- 只出画面（`audio` 可混入已做好的音轨）；样片的点击音、whoosh、BGM 另按序幕的音效流程做。
- `ui_chart` 的折线形状是固定的上升曲线（示意），节点只改位置和标签；需要别的走势要在 `LINE_D` 换路径。
- `card_stack` 最多 4 张卡；更多时拆成两段。

## 渲染模式（2026-11-30 起）

默认开 GPU，快，日常预览、样片、整条成片都用它。GPU 下同一帧乱序渲染可能差 1–3 个亮度级，肉眼看不出。需要逐字节一致时切软件光栅：设环境变量 `RENDER_STRICT=1`、加 `--strict`，或跑 `check`（自动切）。分段渲染再拼接、出成片前的确定性验证用这个模式。上文提到的 `--gpu` / `RENDER_GPU` 开关仍然兼容，已不必再加。
