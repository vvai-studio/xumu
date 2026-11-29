# 章节仪式解码讲解 模板（`chapter-ritual-decode`）

## 1. 做出什么样的画面

横屏 1920×1080、30 fps 的科技讲解，画面只由时间 t 决定。舞台是偏青的纯黑底，下半屏一片暗淡的透视网格地面（canvas 针孔投影），荧光绿发光线和绿底黑字标签钉在地面上。一条片子按这个顺序走：

- **0 秒标题**：第一帧就开始乱码解码大标题。
- **冷开场证据**：马上上真实证据卡，推近到高亮行，荧光笔划原句，下沿配黑底中文译条。接着两张卡用 Y 轴翻转换卡。
- **终端录屏**：自录终端演示溢出，两行高亮框。
- **甩切到红色负数**：4 帧变焦甩切，红色负数压在实拍上。
- **地面时间轴**：四个节点跟着口播点名出现。
- **编号章节仪式（约 2.6 秒）**：
  1. 光点拉成光线，白闪；
  2. 回顾闪切：用 `renderAt(过去的 t)` 重画本片前面的画面；
  3. 英文问句，第二次白闪；
  4. LET'S GO；
  5. 解码出"01 / 中文名 / ENGLISH"，然后黑场淡出。
- **章内**：实拍、手册证据卡、地面计数环。
- **问句中段**：全屏问句开段，压在虚化实拍上；右上角标"第一 / 第二"翻转，配换算、证据卡落钉。
- **结尾**：大字解码收尾。

**来源**：样片《2038 年问题》v3.2（2026-11-29，横屏 35.1 s），风格 key `chapter-ritual-decode`。引擎是样片的 `main.js`（随包版就是同一份代码加 `window.PKG`）。题材相关的字、数、时间、素材都挪进了 `content.json`，帧表和镜头语法没改。

## 2. 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 页面骨架与样式类（`.card` `.gbox` `.lab` `.glass` `.tr` `.ph`）。暴露 `window.renderAt(t)`（async，等换过的图解码完再返回）和 `window.sceneInfo` |
| `main.js` | 引擎。顶部是风格常量（`PALETTE` `FONTS` `MOTION` `LAYOUT` `CAM`），下面按段 A 标题 → A' 证据卡 → B 翻转换卡 → C 终端 → 甩切 → C2 地面时间轴 → 仪式 → F 章内 → G 问句与第一 / 第二 → 结尾 |
| `cue.js` | 读 `content.json`，把锚点（"A2@时钟"）换算成秒 |
| `lib.js` | 缓动、补间、DOM 小工具 |
| `render.mjs` | puppeteer 逐帧截图 → ffmpeg |
| `package.json` | 只依赖 `puppeteer-core` 23.11.1（样片用的版本），不带浏览器 |
| `example/content.json` | 示例内容：口播与时间沿用样片，素材全是占位 |
| `example/make_placeholders.py` | 用 ffmpeg lavfi 生成示例占位素材（color / drawbox / testsrc2），不下载 |

## 3. 开始一部新片

1. **复制模板**：把整个目录复制到镜头或工程目录。渲染服务以模板目录为根，`content.json` 和素材都要放在这个目录下面。
2. **装依赖**：
   ```
   npm install
   python example/make_placeholders.py
   ```
   第二步只给示例生成占位素材；Windows 上 `python` 可能是商店占位程序，请用真实的 Python 路径。
3. **写 `content.json`**：复制 `example/content.json` 改。每一段对应一个块，块里的 `at` 都是锚点。
   - `video`：`width` `height`（必须 16:9）、`fps`；`duration` 可省，省了用 `cue.duration`。
   - `glyphs`：乱码符号，按题材选。数学题用 `Δ ∞ ∫ π Γ`；代码、时间题用 `0 1 $ # @ { } < > /`。
   - `cue`：口播。
     - `phrases[]` 每句写 `id` `sub`（字幕）`tts`（配音原文，可省）`t0` `t1`。
     - 可选 `words`（词级时间）或 `chars`（逐字时间）。
   - `materials`：素材槽，见第 4 步。
   - `title`：开场标题。`text`（解码大标题），`sub`（副标题），`sub_accent`（副标题里变绿的词，或者字的下标数组），`label`（钉在地面线上的绿标签）。
   - `evidence`：第一张证据卡。
     - `material` `width` `view_h`：用哪张截图、显示多宽、可视区多高。
     - `at`：卡片入场，地面同时让位。
     - `hl[]`：每处写 `{mark, at}`，依次划第几句、什么时候划。
     - `scroll_at` + `scroll`：卡内滚到底部或某句。
     - `tr`：中文译条 `{text, at}`。
   - `flip`：两张卡 Y 轴翻转换卡。
     - `at`：开始；`flip_at`：翻转的时刻。
     - `a`：`card`，可选页头卡 `header`，`marks`（划哪几句），`hl_at`，`tag`（左上绿标签），`tr`。
     - `b`：写 `card` `marks` `tag` `tr`。
   - `terminal`：录屏窗。
     - `material`：录屏帧序列。
     - `remap`：`[[锚点, 录屏秒], …]`，把录屏时间对到口播上，剪掉等待。
     - `rows`：录屏里的行几何（像素），`max` / `neg` 是要框的两行。
     - `hit_at` `neg_at`：两个高亮框亮起的时刻。
     - `tag_max_html` `tag_neg` `caption` `title`：两个标签、说明文字、窗口标题。
   - `crash`：变焦甩切 + 红色负数。
     - `at`：甩切起点，只给"暴跌 / 溢出 / 慌乱"。
     - `hold`：特写停多久。
     - `footage` `footage_start`：垫底实拍和起始秒。
     - `number`：红色大数字，负号用长横 −。
     - `label` + `label_red`：下面的换算行，`label_red` 是标红的部分。
     - `tag` `note`：红标签、小字说明。
   - `timeline`：地面时间轴。`nodes[]` 每个写 `year` `tag` `at`，主角节点加 `focus: true`（变绿）；最好 4 个，2–5 个都排得下。`badge` 是来源条文字。
   - `ritual`：章节仪式。
     - `at`：仪式开始，一般是"正式开始 / 从头说起"说完 + 0.12 s。
     - `q_small` `q_big`：英文问句的小字和大字。
     - `lets_go` `no` `title` `en`：LET'S GO、章节号、中文章节名、英文副题。
     - `question_bg_at`：问句底下垫哪个时刻的画面。
     - `recap`：可选，`[{at, frames, zoom, cx, cy}]` 自己指定回顾闪切；省了就按前面各段的关键时刻自动取 13 张，约一半是局部特写。
   - `epoch`：仪式后的实拍。`footage`，`speed`（放慢倍数），`label`（绿底标签打字），`label_at`，`caption`（"示意"等说明）。
   - `manual`：章内证据卡，写 `material` `mark` `at` `hl_at` `tr` `zmax`。
   - `counter`：地面计数环。
     - `roll_at` `land_at`：开始滚、落定（落定对口播）。
     - `from` `to` `unit`：数值和单位。
     - `year_from` `year_to` `year_unit`：可选的年份滚动。
     - `ring_label` `label` `cap_html`：环下小字、标签、上限标签。
     - `badge`：来源条文字。
   - `question`：全屏问句。
     - `part1`：逐字上浮的前半句；`part2`：解码的后半句，`part2_keep` 是保持绿色的字。
     - `at` `decode_at`：前半句、后半句开始的时刻。
     - `footage` `speed`：垫底实拍。
   - `first`：右上角标"第一"一节。
     - `badge_text` `at`：角标文字和出现时刻。
     - `card`：证据卡。
     - `formula_html` `formula_at`：换算式。
     - `result: {prefix, value, unit}` + `land_at`：大数字和落定时刻。
     - `badge`：来源条文字。
   - `second`：角标翻成"第二"一节。
     - `at` `badge_text`：翻转时刻和文字。
     - 等式 `start + add = result`，配 `eq_at` `go_at` `land_at`。
     - `card`：落钉证据卡，`scroll: "mark"`。
     - `tr` `badge`：译条和来源条文字。
   - `ending`：大字收尾。`at`、`big`（解码大字）、`caption`、`sign`（右下署名，可省）、`footage`。
4. **替换素材槽**（`materials.<id>`）：
   - **`kind`**：只能是 `real_screenshot`、`real_footage`、`screen_recording` 三种。
   - **截图**：
     - `path`：相对 `content.json`。
     - `size: [宽, 高]`：原图像素。截图建议用无头 Chrome 2x 元素裁切。
     - `marks`：按原图像素写的高亮框，`[[{x, y, w, h}, …行], …句]`。截图时逐词量矩形、按行合并。
   - **实拍和录屏**：先用 ffmpeg 抽成 30 fps 的 JPG 序列。写 `frames: "media/x/%04d.jpg"`、`count`、`fps`；可选 `usable`（可用秒数，原片后面切到别的镜头时用）。页面里不 seek 视频。
   - **`badge`**：左上来源条，写"发布方 · 日期"，实拍标出处。生成或代码画的画面开头写"示意 ·"。
   - **`third_party: true`**：第三方截图。`--ed pack` 出随包版时换成"示意"占位，来源条前加"示意"。
   - **`placeholder: true`**：没有素材时先占位。
5. **对口播时间**：锚点写法和 news-timeline-explainer 模板一样。
   - **写法**：
     - `"A2@时钟"`：句子 A2 里"时钟"开口的时刻；
     - `"B1.t0"`：句子开头；
     - `{"p":"E1","w":"说起","edge":"end","d":0.12}`：取"说起"说完的时刻，再偏 0.12 s；
     - `["C2@满了", "1f"]`：偏移 1 帧。
   - **锚点从哪来**：cue.py 的逐句时间填 `t0` / `t1`；Edge TTS 的 WordBoundary 填 `words`（示例里 D2 句就是这样写的）。
   - **经验值**：重点词前 0.1–0.4 s 出画面；仪式 2.6 s 里不说话，配音要在这里留空。
6. **渲染**（在模板目录里）：
   ```
   node render.mjs frame 12.8                      单帧 → out/frame_12.800.png
   node render.mjs stills 0,8,18.8,30              多帧
   node render.mjs video                           整片 → out/video.mp4（无声）
   node render.mjs video 18.2 20.2                 只渲染一段 → out/video_18.2-20.2.mp4
   node render.mjs check                           确定性自检（同一帧两次 + 乱序，字节一致）
   node render.mjs info                            写 out/sceneinfo.json（时间表，含仪式帧位）
   ```
   - **选项**：`--content 路径` 换内容；`--out 目录` 换输出目录；`--ed pack` 出随包版；`--gpu` 用 GPU 预览，快，但不逐字节确定。
   - **Chrome**：默认用本机 Chrome 稳定版；找不到就设 `CHROME_PATH`。
   - **配音**：视频是无声的，配音和音乐用 ffmpeg 合进去。

## 4. 风格参数在代码哪里

| style.json 字段 | main.js 常量 |
|---|---|
| `spec.palette`、`brief.material`（底、荧光绿、发光线、红、白、灰、章节卡底、标签底、地面线） | `PALETTE.BG` `G` `HL` `MARK` `RED` `RED2` `WHITE` `GREY` `CH_BG` `LAB` `LINE_RGB`。换品牌只换 `G` `HL` `MARK` |
| `spec.fonts` | `FONTS.SANS`（思源黑体 900）、`FONTS.NUM`（Bahnschrift / DIN 类几何无衬线，等宽数字） |
| 乱码解码每字 7 帧、错 3 帧、2 帧冷却成白，乱码期字宽固定 | `MOTION.DECODE_SCR` `DECODE_STAGGER` `DECODE_COOL`，`decodeHTML(…, {fixed})` |
| 0 秒开场：地面线 4 帧长出、首字第 7 帧乱码、标签 4 帧擦入 | `MOTION.FLOOR_GROW` `TITLE_START` `LABEL_WIPE` `SUB_START` |
| 卡片入场 9–14 帧、退场 7 帧 | `MOTION.CARD_FADE` `CARD_DEBLUR` `CARD_MOVE` `CARD_OUT`，`cardIn()` |
| 证据卡推近 14 帧 inOutCubic、高亮行占画宽约 75%、最多 2.8 倍 | `MOTION.FOCUS` `FOCUS_W`，`focusAt()`、各块的 `zmax` |
| 荧光笔每行 10 帧、下一行晚 8 帧、其余文字压淡 | `MOTION.HL_ROW` `HL_ROW_GAP` `VEIL` |
| 编号章节仪式逐帧表（光线 11 帧 → 白闪 → 回顾 11–24 → 问句 25–28 → LET'S GO 29–32 → 章节卡 33–50 → 1 帧全黑） | `MOTION.RITUAL`、`MOTION.RITUAL_BLUR` `RITUAL_DIM`，`ritual()` `snapAt()` |
| 章节卡版式：号 168 / 名 198 渐变 / 英文 46 字距 0.5em | `LAYOUT.CH_NO` `CH_TITLE` `CH_EN` `CH_*_Y`，`chTitleSet` |
| 角标 Y 轴翻转 11 帧（退 3 进 7）、右上 x 1860 y 60 | `MOTION.FLIP_OUT` `FLIP_IN`，`LAYOUT.BADGE` `BADGE_SIZE` |
| 4 帧变焦甩切（放大糊 → 更糊 → 白闪 + 拉丝 → RGB 分离） | `MOTION.WHIP` |
| 大数字 −2.8% 下冲、撞线 18 帧圆环 | `MOTION.CRASH_UNDERSHOOT` `BEAT_RING` |
| 节点冲击环 12 帧、放射 7 帧 | `MOTION.NODE_RING` `NODE_RAYS` |
| `brief.camera`：开场缓推 / 时间轴俯视 / 章内低机位 | `CAM.open` `CAM.axis` `CAM.chapter`，`camAt()` `drawFloor()` |
| `brief.scene`：标题 y 110–340、证据卡中心 y 450、译条 y 830、字幕带 y 958 | `LAYOUT.TITLE_Y` `SUB_Y` `CARD_Y` `TR_Y`，`index.html` 的 `#subs` `#src` |
| 字幕区全宽暗渐变（白卡不吃字幕，`content.attribution`） | `index.html` 的 `#subShade` |
| 问句：前半句字高 140 上浮、后半句 171 解码 | `LAYOUT.Q1` `Q2` |

## 5. 改动边界

**可以按新内容调**：
- 所有字和数；乱码符号集。
- 素材与高亮句。
- 时间轴节点数（2–5）。
- 计数的数值、单位和年份。
- 第一 / 第二的换算内容。
- 时长和所有时间点（都挂在口播上）。
- 可省的件：页头卡、计数年份、标签、署名。

**风格本身，别动**：
- 色板分工：只有绿一种强调色；红只给下跌、负面、溢出。
- 仪式逐帧表和 2.6 s 时长。
- 乱码帧数。
- 甩切和白闪只给"暴跌"和章节。
- 透视地面和三个机位。
- 字幕：白色、无底框，仪式期间不出。

**结构上的约束**：
- 段落顺序是一条完整的"冷开场 + 一个编号大段 + 问句中段"。
- 更长的片子按段复制几份 `content.json`，每份渲染一段。一条片子最多 2–3 次仪式。
- 叙事小段不要上编号仪式，用全屏问句或角标。

**踩过的坑**（样片复检）：
- **白色证据卡推满画面时会吃字幕**。底部 280 px 的全宽暗渐变（`#subShade`）不能删。这不算字幕框。
- **证据卡要停够 1.6–1.9 s**，推近到高亮行再出译条，不然手机上读不完。同理，第二节的证据卡要等等式落定再落下，停 ≥ 1.4 s，等式压暗让位。
- **仪式起点要对齐整帧**（引擎里 `T.R0` 已经取整），否则回顾闪切会差半帧、抖动。
- **回顾闪切只放本片前面出现过的画面**，按时间顺序排。自己写 `recap` 时也别放没出现过的画面。
- **乱码符号别用 `≈ ≠ ± §`**：它们像缺字。

## 6. 依赖与已知限制

**依赖**：
- Node 18+，`puppeteer-core` 23.11.1，本机 Chrome。
- ffmpeg 在 PATH 里。
- Python 3，只用来跑示例占位脚本。
- **字体**：请装免费的思源黑体（Noto Sans SC）。数字用 Windows 自带的 Bahnschrift；其他系统装 Barlow 或 DIN 类等宽数字字体。没装时会退到微软雅黑，乱码期字宽可能跳。

**确定性**：
- 默认用软件光栅（`--disable-gpu`）。GPU 光栅会按渲染顺序复用缓存，同一个 t 会差 1–2 个色阶。
- 所以出片和确定性自检都用默认模式，`--gpu` 只用于预览。

**已知限制**：
- 只做 16:9 横屏，版式按 1920×1080 写死。
- 段落顺序固定，一个 `content.json` 只有一次仪式。
- 终端窗框（三个圆点加标题栏）是代码画的，窗里放录屏帧。窗口标题要写明"本片自录"。
- 渲染出的视频是无声的，没带配乐和音效脚本。音效节奏：解码有 click，节点有 pop / ding，甩切有 whoosh + thud，仪式里只有音乐和音效。

## 渲染模式（2026-11-30 起）

默认开 GPU，快，日常预览、样片、整条成片都用它。GPU 下同一帧乱序渲染可能差 1–3 个亮度级，肉眼看不出。需要逐字节一致时切软件光栅：设环境变量 `RENDER_STRICT=1`、加 `--strict`，或跑 `check`（自动切）。分段渲染再拼接、出成片前的确定性验证用这个模式。上文提到的 `--gpu` / `RENDER_GPU` 开关仍然兼容，已不必再加。
