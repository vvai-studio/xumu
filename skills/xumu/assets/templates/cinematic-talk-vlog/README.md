# 模板：暗调对谈跳切 vlog（`cinematic-talk-vlog`）

## 1. 做出什么样的画面

横屏 1920×1080、30 fps 的对谈 / 访谈片。主体是真人对谈实拍：按取景表裁成近景，人放中左、视线方向留白，加慢正弦漂移模拟手持，整体压成暗暖调。字幕是底部居中一行白色粗宋体，整行一帧硬换，跳切落在换字幕的同一帧。开头是白 + 红阶梯两行的金句预告（句间淡黑），接一张黑底“日期 / 一场关于 / [红字主题] / 的漫长谈话”标题卡；每章用纯黑 NO.n 字卡硬切进来，黑停后画面线性渐亮，标题压在人像上一帧消失，配一个短音效。B-roll 整屏硬切：实拍和录屏满屏，网页截图放暗暖底上只取原句裁片、琥珀色标注。右上挂出处角标。没有 BGM，说完最后一句就断。

来源：风格 `cinematic-talk-vlog`，序幕样片《电离层为什么重要》v2.1（2026-11-29，32.7 s，独立复检第 2 轮通过后的定点修版）。样片的 `render.py` 是 Python 逐帧渲染；模板把字幕、预告、标题卡、章节卡、角标挪到 HTML 字幕层（`index.html` + `main.js`），画面合成和声音留在 Python（`compose.py`），逻辑、参数逐条照搬。

## 2. 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 字幕层页面，透明画布 1920×1080；暴露 `window.renderAt(t)`（只由 t 决定）、`window.loadContent(c)`、`window.overlayKey(t)` |
| `main.js` | 引擎：所有风格常量（顶部）、时间轴、字幕 / 预告 / 标题卡 / 章节卡 / 角标的画法 |
| `render.mjs` | 入口：puppeteer 截透明字幕层 PNG（同一状态只截一次），写 `out/build/plan.json`，再调 `compose.py` |
| `compose.py` | 画面合成（读素材、翻转、裁切、漂移、锐化、调色、B-roll、叠字幕层）+ ffmpeg 编码 + 声音（拼原声、底噪、门限、压缩、章节卡音效） |
| `package.json` | 只依赖 `puppeteer-core` 23.11.1（样片用的版本） |
| `example/content.json` | 最小示例：2 句预告 + 标题卡 + 两章（含实拍 B-roll 和截图 B-roll），约 20 s |
| `example/make_placeholders.py` | 用 ffmpeg lavfi 现场合成占位素材（光斑“人像”+ 占位声、mandelbrot B-roll、色块网页），全部标“示意” |

## 3. 开始一部新片

1. 把整个模板目录复制到镜头或工程目录，例如 `edit/talk_vlog/`。
2. `npm install`（Windows 用 `npm.cmd install`）。Python 要有 `numpy` 和 `pillow`；PATH 里要有 `ffmpeg`（或设环境变量 `FFMPEG`）。
3. 先跑一遍示例确认环境：`python example/make_placeholders.py`，再 `node render.mjs example/content.json --frames 0,300,600`。
4. 复制 `example/content.json` 改成新片的内容。字段：
   - `name`：输出文件名；`fps`、`size`：保持 30 / [1920, 1080]（横屏是这个风格的一部分）。
   - `source_size`：对谈素材解码尺寸，取景表 `framings` 用这个坐标系（样片 1280×720）。
   - `talk_asset`：主对谈素材在 `assets` 里的键；某段换机位可在段里写 `"asset"`。
   - `mirror`：整帧水平翻转（让视线朝画右；画面里有字时不翻，翻了要写进出处账）。`logo_mask`：素材里台标的软边椭圆压暗（源像素坐标 `cx cy rx ry feather keep`），没有就 `null`。
   - `framings`：取景档位 `{w,h,x,y}`（源像素），宽高比必须 16:9；四档之间变 5–30%。
   - `segments`：按顺序排的段。
     - `kind: "talk"`：`src` 是素材里的 [入点, 出点] 秒；`framing` 起始取景；`cuts` 是跳切 `[{at, framing}]`；`subs` 是字幕 `[{at, text}]`，预告段用 `{at, mode:"stair", l1, l2, l2_at, red:[红字词]}`；`broll` 是 `[{from, to, asset, asset_in}]`（from/to 也是素材秒）；`chapter` 是叠在本段开头的 NO.n 标签 `{no, title, frames}`；`fade_in` / `fade_out` / `black_first` 是画面淡入淡出帧数（字幕不跟着淡）；`sub_lead` 让字幕提前几帧；`audio_end` 让原声比画面早断。
     - `kind: "title"`：标题卡，`frames`（总帧）、`hold`（停）、`text_fade`（淡出）、`silence_tail_frames`（尾部数字静音）、`lines: [{t, red?, size?}]`。
     - `kind: "black"`：章节黑卡，`frames`、`sfx: "card"`、`chapter_start: {no, title, frames}`（标题从黑卡起算共 `frames` 帧，延续到下一段）。
   - `roomtone`：从素材里挑一段纯底噪 `{asset, src:[a,b]}`，垫在字卡下面和说完之后。
   - `assets`：素材槽。`kind` 是 `real_footage` / `screen_recording`（整屏）或 `real_screenshot`（暗底 + 裁片）；`file` 相对 content.json；`badge` 是右上出处角标文字（写“发布方 · 说明 · 截取日期”，翻转、节选重排要写明）；截图另有 `pieces: [{crop:[x0,y0,x1,y1], scale, at:[x,y], hl?}]`、`highlight: {on_frame}`、`pack_text`（随包版占位说明）。
   - `edition`：`"full"` 本机完整版；`"pack"` 随包版，带 `pack_text` 的截图换成标“示意”的占位块。
5. 对口播时间：所有 `at`、`from`、`to`、`cuts` 都是**素材秒**，不是成片秒。先转写拿词级时间戳（序幕的本地 whisper，或 `cue.py` 出的 `cue.json` 锚点；配音片用 Edge TTS 的 WordBoundary）。字幕按意群切成 4–17 字一条，`at` 取这条第一个词的开始；跳切 `cuts[].at` 用同一个数（跳切和换字幕同一帧）。段的出点放在词尾后的停顿里，别切在尾音上。
6. 渲染：
   - 整片（带声音）：`node render.mjs path/to/content.json` → `out/<name>.mp4`
   - 只渲染一段：`node render.mjs content.json --seg c3`
   - 帧区间：`node render.mjs content.json --from 0 --to 60`（[from, to)，带同一区间的声音）
   - 单帧 PNG：`node render.mjs content.json --frames 0,300,600` 或 `--at 1.5,8.2` → `out/stills/`
   - 只看字幕层：浏览器打开 `index.html?content=example/content.json&t=3.2`（需从模板目录起一个静态服务）
   - 环境变量：`CHROME_PATH`（不设就用本机 Chrome 稳定版）、`PYTHON`（不设就用 `python`）、`FFMPEG`。
   - 每次整片 / 区间渲染还会写 `out/build/frames_<a>-<b>.json`，逐帧记录主画面类型，可直接算素材占比。

## 4. 风格参数在代码哪里

| style.json 字段 | 代码位置 |
|---|---|
| `spec.fonts.body` / `captions.running.font, weight` | `main.js` `FONT_STACK`、`WEIGHT` |
| `spec.palette`（白、红 #F90102） | `main.js` `WHITE`、`RED` |
| `captions.running.size_px, position, stroke, shadow` | `main.js` `RUN`、`TEXT_STROKE`、`TEXT_SHADOW` |
| `captions.emphasis`（预告阶梯两行、红字放大） | `main.js` `STAIR` |
| `captions.emphasis.size_px.title_card` / 标题卡版式 | `main.js` `TITLE`；帧数在 content 的 `hold` / `text_fade` |
| `signature_moves` NO.n 章节卡版式 | `main.js` `CHAPTER`；帧数在 content 的 `frames` |
| `content.attribution` 出处角标 | `main.js` `BADGE` |
| `brief.material` 暗暖调色 | `main.js` `PICTURE.grade`、`PICTURE.vignette` |
| `brief.camera` / `presenter.gestures` 手持漂移 | `main.js` `PICTURE.drift`（约 ±3.5% 画宽） |
| `broll.relation` 截图暗底、压暗、琥珀标注 | `main.js` `PICTURE.shot_bg`、`shot_darken`、`shot_highlight`、`placeholder_*` |
| `sound`（门限、响度、章节卡音效、卡前静音） | `main.js` `SOUND`；音效波形在 `compose.py` `card_sfx()` |
| `signature_moves` 跳切 0 帧、字幕整行硬换 | 时间轴逻辑：`main.js` `stateAt()`、`compose.py` `render_frame()` |

## 5. 改动边界

能按新内容改：字幕文字和时间、预告句和红字词、标题卡四行、章节编号和小标题、段数和时长、取景档位、B-roll 和截图槽、角标文字、翻转与台标压暗、是否随包版。

别动（这是风格本身）：粗宋体单行白字 88 px 和描边柔影、字幕不高亮、红字只在预告和标题卡；跳切和 B-roll 进出都是 0 帧硬切，没有叠化、推镜、缩放；预告淡黑 8–9 帧、标题卡停 43 / 淡 11、章节卡黑 16 帧 + 渐亮 15 帧 + 标题约 70 帧；暗暖调色；没有 BGM，只有原声 + 章节卡一个短音效；说完最后一句就断，不加片尾。

踩过的坑（摘自样片复检）：
- 漂移种子别用 Python 的 `hash(str)`，每个进程不同，单帧和整片会对不上；这里用段 id 的字符和取模。
- 段的出点要落在词尾后的停顿里：样片 v1 把“region”尾音压在章节卡下、把“systems”尾音切掉 0.12 s，复检扣分；章节卡要落在停顿里，卡前 50 ms 数字静音。
- 网页截图不要白页满屏（打断暗调、手机读不清）：只取页眉、标题和要证明的那一句原句，放大到字高约 70 px，色板内琥珀标注，角标写“节选重排（原文未改）”。另外：外文原声配中文字幕时按原话直译，不跨指代链拼接原话。

## 6. 依赖与已知限制

- Node 18+、`puppeteer-core` 23.11.1 + 本机 Chrome；Python 3.10+ 带 `numpy`、`pillow`；ffmpeg（libx264、aac）。
- 字体：装免费的 **Noto Serif SC（思源宋体）**，可变字体或 Bold / Black 静态字重都行（Google Fonts 或 Adobe 的 Source Han Serif）。没装会退到宋体 / 系统衬线，字重和字宽都会变。
- 预告“句间淡黑”靠前一段的 `fade_out` + 后一段的 `fade_in` 实现，样片只演了一次；更长的预告照示例 `t2` 的写法每句末尾加 `fade_out`。
- 所有对谈段解码成同一 `source_size`；B-roll 也按这个尺寸解码再放大到成片尺寸，竖屏素材会被拉伸，先裁成 16:9。
- 素材里参考片那种 3/4 侧脸手持暖灯实景，靠后期只能近似（翻转 + 裁切 + 漂移 + 调色）；要演到位得用真的手持侧脸素材。
- 渲染速度：画面合成单进程约 5–8 帧/秒（1080p），30 s 片几分钟。

## 渲染模式（2026-11-30 起）

默认开 GPU，快，日常预览、样片、整条成片都用它。GPU 下同一帧乱序渲染可能差 1–3 个亮度级，肉眼看不出。需要逐字节一致时切软件光栅：设环境变量 `RENDER_STRICT=1`、加 `--strict`，或跑 `check`（自动切）。分段渲染再拼接、出成片前的确定性验证用这个模式。上文提到的 `--gpu` / `RENDER_GPU` 开关仍然兼容，已不必再加。
