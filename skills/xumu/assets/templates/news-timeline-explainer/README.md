# 新闻时间轴解说 模板（`news-timeline-explainer`）

## 1. 做出什么样的画面

横屏 1920×1080、30 fps 的电视新闻式平面讲解，画面只由时间 t 决定。顺序是：
- **冷开场**：米黄衬线书页慢推，柠檬黄荧光笔划两行，推进到字里糊掉。
- **钩子快切**：硬切进真实报道截图，约 1–2.5 秒一张。每张划原句、压暗其余文字、推近，下沿配中文译条。
- **回书页**：红色删除线逐行划掉，红章"真事"砸下，整页震 4 帧。
- **左右对立**：模糊沉底后，左边圆形素材、右边半屏素材，两侧巨字带 RGB 色边缩入，下面压一条琥珀问句条。
- **时间轴**：全片唯一一张整屏章节卡（黑场、黄竖条、英文窄体小标），标题不动，下面时间轴逐节点展开，每个节点挂一张原文卡。讲完是大数字计数。
- **决议段**：右侧透视浮窗依次换原页面，左侧琥珀"日期 + 事件"信息块配人名条，最后换成米白酒红数据卡，红章收尾，回到收束素材。

**来源**：样片《多出来的一秒：闰秒为什么要被停用》v3.2（2026-11-29，横屏 33.7 s），风格 key `news-timeline-explainer`。引擎就是那条样片的 `main.js`：题材相关的字、时间、素材全部挪进了 `content.json`，镜头语法和帧数没改。

## 2. 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 页面骨架。暴露 `window.renderAt(t)`（t 的纯函数）、`window.sceneInfo`（时长、时间表）、`window.material()`（素材占比） |
| `main.js` | 引擎。顶部是风格常量（`PALETTE` `FONTS` `MOTION` `LAYOUT`），下面按场景 A 书页 → H 钩子 → B 对立 → C 章节卡与时间轴 → D 决议段 |
| `cue.js` | 读 `content.json`，把锚点（"q2@全世界"）换算成秒 |
| `lib.js` | 缓动、补间、确定性伪随机、DOM 小工具 |
| `render.mjs` | puppeteer 逐帧截图 → ffmpeg |
| `package.json` | 只依赖 `puppeteer-core` 23.11.1（样片用的版本），不带浏览器 |
| `example/content.json` | 示例内容：口播与逐句时间沿用样片，素材全是占位 |
| `example/make_placeholders.py` | 用 ffmpeg lavfi 生成示例占位素材（color / drawbox / testsrc2），不下载 |

## 3. 开始一部新片

1. **复制模板**：把整个目录复制到镜头或工程目录，例如 `<工程>/shots/news/`。渲染服务以模板目录为根，所以 `content.json` 和素材都要放在这个目录下面。
2. **装依赖**：
   ```
   npm install
   python example/make_placeholders.py
   ```
   第二步只给示例生成占位素材；Windows 上 `python` 可能是商店占位程序，请用真实的 Python 路径。
3. **写 `content.json`**：复制 `example/content.json` 改。字段：
   - `video`：`width` `height`（必须 16:9；3840×2160 会按 2 倍像素渲染）、`fps`、`tail`（口播结束后多留的秒数），或者直接写 `duration`。
   - `cue`：口播。
     - `duration`：总时长。
     - `phrases[]`：每句写 `id`、`sub`（字幕）、`tts`（配音原文，省略时同 `sub`）、`t0`、`t1`。
     - 有词级时间时写 `words: [{w, t0, t1}]`（Edge TTS WordBoundary 或 cue.py 输出）；有逐字时间时写 `chars: [{ch, t0, t1}]`。
     - 想把一句字幕拆两段，写 `sub_split`。
   - `materials`：素材槽，见下面"替换素材槽"。
   - `cold_open`：冷开场三段。
     - `book`：书页。`chapter` `title` `subtitle`，右页最多 7 行 `lines`，`highlight_lines` 是划荧光笔的行号，`strike_lines` 是划删除线的行号，`stamp` 是章上的字（2 字最好）。
     - `cut_in`：硬切进第一张截图的时刻，≤ 2 s。
     - `shots[]`：钩子快切。每张写 `material` `crop` `width` `hl` `at` `hl_at` `zoom` `tr`；可选 `box`，是琥珀框加 RGB 错位。
     - `return_at` `strike_at` `stamp_at` `sink_at`：回书页、删除线、红章、模糊沉底的时刻。
   - `opposition`：左右对立。
     - `left` / `right`：`material` `word`（巨字）`label`（小标签），`at` `label_at`。
     - `question`：问句条，`text`，`red_from` 是从第几个字起变红，`at`。
     - `end_at`：硬切进章节卡的时刻。
   - `timeline`：章节卡与时间轴。
     - `title` `kicker`（英文小标）`bg`（背景素材）。
     - `nodes[]`：每个节点写 `year` `date` `event` `red` `at` `x` `card` `tr`。`x` 可省，省了就均分。
     - `break_after`：在第几个节点后面画断轴符号。
     - `count`：大数字，写 `value` `unit` `at`，可挂一张原文卡 `card`。
     - `end_at`：模糊沉底进下一段的时刻。
   - `briefing`：决议段。
     - `windows[]`：浮窗里依次换的原页面。第一份不写 `at`，从段首开始。
     - `info[]`：左侧信息块，每份页面一组，写 `date` `title` `line1` `line2`。
     - `name`：人名条（只出一次），写 `name` `sub` `sub_grey`。
     - `data_card`：米白数据卡。日期写 `value` + `value_small`；数量写 `count: {from, to, unit}`，会计数。
     - `stamp`：段尾红章。
     - `outro.material`：收束素材，红章落定后浮窗退场，它淡入。
   - `drawn_badge`：代码画画面的角标，默认"示意画面"。
   - 文字里 `*词*` 变琥珀、`!词!` 变红（只在小标签和信息块第二行生效）。
4. **替换素材槽**（`materials.<id>`）：
   - **`kind`**：只能是 `real_screenshot`、`real_footage`、`screen_recording` 三种。
   - **单张图**：写 `path`，相对 `content.json`；再写 `size: [宽, 高]`。
   - **视频**：先用 ffmpeg 抽成 30 fps 的 JPG 序列，写 `frames: "media/x/f%03d.jpg"`、`count`、`fps`。页面里不 seek 视频，这样才逐帧确定。
   - **`badge`**：左上来源角标，写"发布方 · 日期 · 说明"。生成或代码画的示意画面，开头写"示意 ·"。
   - **`highlights`**：原句矩形，按原图像素写，`[[[x, y, w, h], …行], …句]`。截图时让 puppeteer 量原句的行矩形写进来；`hl: [0]` 指第 0 句。
   - **`crop`**：截图里裁哪一块，原图像素。
   - **`third_party: true`**：第三方截图。`--ed pack` 出随包版时换成同尺寸"示意"占位，荧光笔照旧画在原位。
   - **`placeholder: true`**：没有素材时先占位。
5. **对口播时间**：所有 `at` 都是锚点，配音一换，画面自动跟着走。
   - **锚点写法**：
     - `"q2@全世界"`：句子 q2 里"全世界"开口的时刻；
     - `"q2.t0"` / `"q2.t1"`：句子开头 / 结尾；
     - `{"p":"q2","w":"全世界","edge":"end","n":2,"d":-0.05}`：第 2 次出现、取说完的时刻、再偏 −0.05 s；
     - `["q6.t0", -0.12]` 或 `["q6.t0", "-4f"]`：偏移秒数或帧数。
   - **锚点从哪来**：cue.py 的逐句时间填 `t0` / `t1`；Edge TTS 的 WordBoundary 填 `words`。没有词级时间时，按字数比例在句内插值（标点算 0.6 个字），先用着也行。
   - **几个经验值**：数字在口播说出时落定；红章落定帧对判词；书页只停到第二句开口。
6. **渲染**（在模板目录里）：
   ```
   node render.mjs frame 12.5                      单帧 → out/frame_12.500.png
   node render.mjs stills 0,8,16,30                多帧
   node render.mjs video                           整片 → out/video.mp4（无声）
   node render.mjs video 11.6 21.6                 只渲染一段 → out/video_11.6-21.6.mp4
   node render.mjs check                           确定性自检（同一帧两次 + 乱序，字节一致）
   node render.mjs info                            写 out/sceneinfo.json（时间表）
   node render.mjs material                        素材占比实测 → out/material.json
   ```
   - **选项**：`--content shots/a/content.json` 换内容；`--out 目录` 换输出目录；`--ed pack` 出随包版；`--gpu` 用 GPU 预览，快，但不逐字节确定。
   - **Chrome**：默认用本机安装的 Chrome 稳定版；找不到就设环境变量 `CHROME_PATH`。
   - **配音**：视频是无声的。配音和音效用 ffmpeg 合进去，例如 `ffmpeg -i out/video.mp4 -i voice.wav -c:v copy -c:a aac -shortest final.mp4`。

## 4. 风格参数在代码哪里

| style.json 字段 | main.js 常量 |
|---|---|
| `spec.palette`、`brief.material`（琥珀 / 柠檬 / 警示红 / 印章红 / 酒红 / 米白 / 书页） | `PALETTE.AMBER` `LEMON` `RED` `SEAL` `WINE` `CREAM` `INK` `PAPER` `PAPER_INK` `BG` |
| `spec.fonts` | `FONTS.SANS`（思源黑体）、`FONTS.SERIF`（思源宋体，书页）、`FONTS.COND`（Bahnschrift，窄体与数字） |
| `brief.motion`：逐字由糊到清 5 帧 | `MOTION.TYPE_N` |
| `brief.motion`：卡片 9–14 帧进、7–8 帧退 | `MOTION.CARD_IN` `CARD_OUT` |
| 荧光笔每行 8–12 帧 S 形 | `MOTION.HL_ROW` `HL_GAP` `BOOK_HL` `BOOK_HL_STEP`，`S3()` |
| 红章 4 帧砸下 + 整页震 4 帧、−8° | `MOTION.STAMP` `STAMP_S0` `SHAKE` `STAMP_TILT` |
| 两侧巨字 1.19 / 1.11 → 1.0 用 8 帧、RGB 色边 5 帧、右词晚 | `MOTION.SLAM` `SLAM_S0_L` `SLAM_S0_R` `SLAM_RGB` `SLAM_R_DELAY` |
| 问句条底色 6 帧擦出、每帧 1 字 | `MOTION.QBAR_WIPE` `QBAR_QUIET`，`LAYOUT.QBAR_Y` |
| 整屏章节卡：黄竖条 3 帧、小标每帧 3 字符、纯黑停 1.5 s | `MOTION.CH_BAR` `CH_KICK_PER_F` `CH_BLACK_HOLD`，`LAYOUT.CH_X` `CH_Y` |
| 时间轴每段 20 帧 ease-out（幂 2.5）、节点 6 帧弹出 | `MOTION.TL_SEG` `TL_FIRST` `TL_POW` `NODE_POP`，`LAYOUT.TLY` `TL0` `TL1` |
| 数字 easeOutCubic 32 帧、斜向反光 7 帧 | `MOTION.COUNT` `SHEEN` |
| `brief.camera`：模糊沉底（出 8 帧、暗 4 帧、进 12 帧，压到 20%） | `MOTION.SINK_OUT` `SINK_DARK` `SINK_IN` `SINK_BR` `SINK_BLUR`，`sink()` |
| 停住的画面慢推 0.5–0.9 %/s | `MOTION.PUSH_HOOK` `PUSH_BOOK` `PUSH_LAYER` |
| 中文译条整条 5 帧擦出（`content.translation`） | `MOTION.TR_WIPE`，`makeTr()` `drawTr()` |
| `brief.scene`：左安全边 84、来源角标 y 46、字幕带 y 966 | `LAYOUT.INFO` `NAME` `DCARD`，`index.html` 的 `#src` `#subs` |
| 右侧透视浮窗 rotateY −10° | `LAYOUT.WIN` |
| 书页缩到 88% 高、字幕不压浅色整屏 | `LAYOUT.BOOK_SCALE`、书页底部暗渐变 `subShade` |

## 5. 改动边界

**可以按新内容调**：
- 字：书页、巨字、问句、章节标题、节点、信息块、人名条、数据卡、印章。
- 素材与裁切。
- 钩子张数、时间轴节点数（2–5 个排得下）、浮窗页数。
- 时长和所有时间点（都挂在口播上）。
- 不需要的计数、人名条、数据卡、收束素材可以删掉。

**风格本身，别动**：
- 色板分工：琥珀黄是唯一强调色；柠檬黄只做荧光笔；酒红只装数据；印章红只下判词。
- 帧数与缓动，过冲一律为 0。
- 镜头语法：平面分层，没有 3D 相机和镜头飞行；换层靠模糊沉底，硬切只给钩子、章节卡、重点句。
- 场景顺序：书页 → 快切 → 回书页盖章 → 对立 → 唯一章节卡 + 时间轴 → 决议段。
- 字幕：白色、无底框、不跨硬切。

更长的片子，按段复制几份 `content.json`，每份渲染一段。整屏章节卡全片只能有一张，其余段落用巨字、问句条、红章报幕。

**踩过的坑**（样片复检）：
- **推近要以整句原文的外框为准**，不是以第一行为准，否则放大后句子出窗。`shot().set()` 已经这样算。
- **浮窗只裁原句所在的段落**。裁不满就上下留网页白底，不要平移经过页面里的第三方配图。
- **译条整条 5 帧擦出，不要逐字打**：逐字打在快切里读不完。每条要完整停 ≥ 1 s，所以钩子每张截图停 1.2–2.5 s。
- **原图太小会发软**：样片里 340 px 宽的图放大 4 倍，字就糊了。截图尽量用 2x。
- **收束素材要等浮窗退场再淡入**，不然会从浮窗下沿露边。引擎已经这样排。

## 6. 依赖与已知限制

**依赖**：
- Node 18+，`puppeteer-core` 23.11.1，本机 Chrome。
- ffmpeg 在 PATH 里。
- Python 3，只用来跑示例占位脚本。
- **字体**：请装免费的思源黑体（Noto Sans SC）和思源宋体（Noto Serif SC），在 Google Fonts 或 Adobe 的 GitHub 下载。窄体数字用 Windows 自带的 Bahnschrift；没有的话装 Oswald。没装时会退到微软雅黑 / 宋体，版式能用，但字重和字宽会变。

**确定性**：
- 默认用软件光栅（`--disable-gpu`）。GPU 光栅会按渲染顺序复用缓存，同一个 t 会差 1–2 个色阶；样片当时用的是 GPU。
- 所以出片和确定性自检都用默认模式，`--gpu` 只用于预览。

**已知限制**：
- 只做 16:9 横屏，版式按 1920×1080 设计稿写死。
- 场景顺序固定，不支持两张章节卡。
- 左侧对立素材固定是圆形遮罩，适合星球、人像、器物；不适合宽幅画面。
- **书页上的"示意画面"角标有一半压在纸面上**，样片里就是这样。
- 时间轴连线会斜穿节点标签：节点 `x` 和卡片宽度要自己调开。
- 渲染出的视频是无声的，没带混音脚本。音效参考：30 秒约 14 个，放在硬切、红章、章节卡、节点 tick、数字落定处。

## 渲染模式（2026-11-30 起）

默认开 GPU，快，日常预览、样片、整条成片都用它。GPU 下同一帧乱序渲染可能差 1–3 个亮度级，肉眼看不出。需要逐字节一致时切软件光栅：设环境变量 `RENDER_STRICT=1`、加 `--strict`，或跑 `check`（自动切）。分段渲染再拼接、出成片前的确定性验证用这个模式。上文提到的 `--gpu` / `RENDER_GPU` 开关仍然兼容，已不必再加。
