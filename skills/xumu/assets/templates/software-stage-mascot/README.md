# 软件台面小剧场 · 模板（`software-stage-mascot`）

## 1. 做出什么样的画面

一整块剪辑软件界面斜放在深蓝虚空里，是全片唯一的舞台：上半是素材箱、16:9 预览窗、属性面板，下半是多轨时间线（视频轨缩略图片段、数据轨、旁白波形、红色播放头、时间码标尺）。一个连续镜头飞到底，换主体靠甩镜（12 帧、按角速度加模糊）、强推、大拉远（16 帧缓出），镜头从不完全停。真实素材只出现在舞台里：预览窗放视频，从台面绕底边立起的卡放录屏、文档截图、网页截图，卡顶标题栏写出处；道理用轨道演（数据柱墙从轨道上立起、阈值线、切点图钉砸下把片段分开）；原创琥珀色小角色在轨道和卡顶跳步走位、落地压扁 1 帧不回弹。段落大标点是虚空整体变色（1 帧跳青绿、停 7 帧、18 帧回落）；片尾时间线 37 帧滑落出画，只留预览窗当落版板。字幕是中英双语卡拉 OK，当前词变黄。

来源：风格 `software-stage-mascot`，样片《一行命令数出切点：FFmpeg 场景检测》v2.1（2026-11-29，横屏 1920×1080，30 fps，33.0 s，第 2 轮独立复检通过后的定点修版）。模板保留样片的台面、卡、角色、镜头语法和全部帧数，题材内容挪进 `content.json`；另按两次独立重做（过拟合测试）的反馈补了三件事：一镜到底怎么对计划镜头（3.4）、怎么喂词时间（3.5）、长英文原句的局部放大框（3.6）。示例内容是一条虚构的"数切点"小片，素材全是占位（示意）。

## 2. 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 画布 + 字幕层 + 底部 240 px 暗渐变；importmap 指向 `node_modules/three`。`?content=…` 指定内容，`&pkg=1` 出随包版 |
| `main.js` | 引擎（ES module，Three.js 0.170）：顶部风格常量，然后是台面、时间线、卡、角色、镜头、预览窗、虚空、字幕。暴露 `window.renderAt(t)`（别名 `window.seek`），只由 t 决定画面 |
| `render.mjs` | 本地静态服务器 + 无头 Chrome 逐帧截图 → ffmpeg；单帧、多帧、整片 / 一段、确定性检查、时间表、镜头表、素材面积 |
| `package.json` | 依赖 `three 0.170.0`、`puppeteer-core 23.11.1`（与样片一致），不含 node_modules |
| `tools/cue_bridge.py` | 口播时间的桥：Edge TTS 逐句合成取 WordBoundary 词时间写回 content.json（并写给 cue.py 的 `cue_chars.json`）；或把 `cue.py sync` 的 `inner_frames` 写进 `marks` |
| `example/content.json` | 示例内容（7 句、26 s），所有字段都用到了 |
| `example/make_placeholders.py` | ffmpeg lavfi 生成占位：5 段测试图接成的 20 s 预览窗素材、示意分数、"终端"录屏帧、两页"文档"、一张"网页"，不下载任何东西 |

## 3. 怎么开始一部新片

```text
复制整个模板目录到镜头 / 工程目录（例如 edit/shots/stage/）
npm install                                   # three + puppeteer-core；浏览器用本机 Chrome（或设 CHROME_PATH）
python example/make_placeholders.py           # 只跑示例时需要
node render.mjs info                          # 时长、marks 秒数、图钉落地时刻
node render.mjs shots                         # 镜头表（见 3.4）
```

新片复制 `example/` 为 `film/`，改 `film/content.json`，渲染时加 `--content film/content.json`。素材路径都相对 content.json。

整片渲染前先跑版面检查（几秒，不截图）：`node <本Skill>/scripts/layout_check.mjs . --content film/content.json --out <edit>/verify/layout.json`。本模板提供 `window.layout()`，会报角色或图钉旗出画、角色冒问号 / 冒气泡 / 落位时整个在画外、压到字幕、贴图上的字被裁。随包版加 `--pack` 再跑一次。附带的示例本身就能查出几处（例如 2.2–3 s 角色冒问号时在画外），改镜头机位或角色落点即可。

### 3.1 content.json 字段

| 字段 | 改什么 |
|---|---|
| `meta` | `width` / `height` / `fps`（横屏 1920×1080、30 fps）；`duration`：`"auto"` = 最后一句结束 + `tail`，或给秒数 |
| `phrases` | 每句：`id`、`sub`（中文字幕，一屏 ≤16 字，长句拆成几句）、`en`、`t0` / `t1`、`words`（词时间）。可选 `units` 直接给卡拉 OK 单元 |
| `num_map` | 读法 → 屏幕写法（`"零点四": "0.4"`、`"四刀": "4 刀"`），卡拉 OK 对齐用；对不上时控制台提示，并按字数均分 |
| `marks` | 给时刻起名，别处写 `$名字` |
| `desk` | 台面上的字：`title`、`menu`、`bin {title, thumbs（取预览窗素材哪几秒做缩略图）, label}`、`monitor {title, source}`、`props_title`、`props`（属性面板，≤9 行） |
| `footage` | 预览窗素材：`pattern`（逐帧 JPG，`%04d`）、`count`、`fps`、`kind`、`pack`、`ph`。时间线标尺和 V1 片段都按它的时长画 |
| `timeline` | `ruler_s`（标尺秒数）、`ruler_major`、`cuts`（V1 片段的切点，图钉也钉在这里）、`tracks`（三条轨的名字）、`a1_label`、`footer`、可选 `peaks`（配音波形 0–1 数组；不给就按词时间画一条示意包络） |
| `monitor_play` | 成片时间 → 素材时间的分段：`{from, ct, rate}` 播放、`{from, hold}` 停住、`{from, ct, step, per}` 一帧一帧挪、`{from, pins: true}` 跟着图钉跳到各切点（每跳黑 1 帧） |
| `keywords` | 预览窗关键词大字：`at` / `until` / `text`（3–8 字）/ `color`（白；好结果琥珀、开源绿、否定红）/ `x` |
| `counter` | 预览窗计数：`at` / `until` / `value` / `unit`（晚 1 帧出）/ `sub` / `pad` |
| `chart` | 数据柱墙：`title`、`values` 或 `values_file`（0–1 数组，每帧一个）、`threshold`、`threshold_label`、`poses`（立起 / 落下时刻对）、`reveal`（扫描显示区间）、`threshold_at`、`lit_at` |
| `pins` | 切点图钉：`drop_at`、`step`（每根间隔）、`flag`（旗上的字，`{t}` 切点秒数、`{n}` 序号）、`monitor_label`、`until` |
| `cards` | 从台面立起的卡，见 3.2 |
| `character` | 角色走位，见 3.3 |
| `void_flash` | 虚空变色事件的时刻（全片 1–4 次、间隔 ≥20 s） |
| `teardown_at` | 拆台时刻（时间线 37 帧滑落） |
| `endcard` | 落版板：`at`、`fade_at`、`title`、`image {card, rec_t, crop, box}`（录屏卡某一时刻的原帧，命令行原像素）、`caption`、`cta`、`pill`、`credits` / `credits_pack` |
| `camera` | 镜头关键帧，见 3.4 |

### 3.2 卡（`cards`）和素材槽

三种 `type`，公共字段：`id`、`kind`（`screen_recording` / `real_screenshot` / `real_footage`）、`pos [x, z]`（铰链在台面上的位置）、`world_w`（卡宽，台面单位）、`poses`（`[[立起, 落下], …]`，可多次立起）、`title` / `sub`（标题栏：发布方 · 内容 · 截取日期）、`pack: "placeholder"`（第三方截图：随包版换"示意"占位）、`ph`、`magnifiers`（3.6）。

- `recording`：录屏 + 右侧纸色"批注 · 不是输出"栏。`frames {pattern, count, fps}`、`crop`（录屏里取哪块，画进 1904×680）、`play`（同 `monitor_play` 的写法，录屏时间）、`boxes`（黄框，卡画布像素 `[x, y, w, h]`，录屏本身不改）、`notes {at, every, row_h, items: [{row, text}]}`（批注签用虚线引线指向第 row 行输出）、`annot_w`（批注栏宽，0 = 不要）。
- `doc`：文档截图，`pages`（每页 `src`、`crop`——裁成 1300×400 时 1:1 画进卡、`hl {rect, at, frames}` 荧光条扫过那一句、其余压暗 50%）、`flip_at`（翻页 10 帧，上一页绕左边转走）。
- `page`：网页截图，`src`、`crop`、`boxes`（橙框；框以外压暗 50% 做聚光）。随包版会在框的位置再放一块完整的"示意 · 占位"标签，推近时不出画。

换素材：截图 / 录屏帧放进内容目录，改 `src` / `frames`，按新图重量 `hl.rect` / `boxes`。录屏只截终端客户区（别录到桌面和别的窗口），提示符里不留用户名。

### 3.3 角色

`start` 和每个 `hops[].to` 是落点：`{on: "clip", ct, dx}`（V1 上素材第 ct 秒处）、`{on: "cut", k, dx}`（第 k 个切点旁）、`{card: "TERM", dx}`（坐到卡顶边）、`{x, y, z}`（台面坐标，如落版板后沿）。`at` 起跳、`dur` 一跳秒数（0.4 s ≈ 12 帧），落到 V1 片段时那段同帧亮描边。`questions [起, 止]` 头顶三个问号（错 6 帧）、`slump [起, 止]` 泄气压扁、`dots` 省略号气泡。换角色时改 `main.js` 第六节的造型，保持原创，别照搬参考片的吉祥物。

### 3.4 一镜到底怎么对计划里的镜头

渲染上全片只有一个连续镜头，但导演计划、截帧、复检都要按"镜头"说话。做法：

1. **content.json 的 `camera` 是镜头路线**：每个关键帧 `{t, p: [x,y,z], g: [x,y,z], e}` 表示"在 t 时刻到这里"，从上一个关键帧开始移动；`e`：`lin` 慢推（停住段）、`io` 普通运镜、`whip` 甩镜（quintic + 模糊，12 帧左右）、`out` 大拉远（16 帧缓出）。
2. **在开始一段新内容的关键帧上写 `shot` 和 `subject`**（如 `"shot": "B4", "subject": "文档卡 + 关键词 → 推近原句"`）。一个 shot 从"镜头开始飞向它的那一刻"（上一个关键帧的 t）算起，到下一个 shot 开始为止。
3. `node render.mjs shots` 打印镜头表并写 `out/shots.json`：`B4  6.60–9.35 s  文档卡 + …  io→7.40 lin→7.90 …`。
4. 记进 visual-plan.json 时，整片是**一个合成工程 = 1 个镜头**（`route: "mg"`、`engine: "html"`、`style: "software-stage-mascot"`；route 写 `three` 会被风格检查当成从零定制），把表里每段的起点写进这个镜头的 `inner_cues`（`{"B4": <引用>}`），`purpose` 里按表列出各段主体；截帧时刻从 `inner_cues` 生成。分段比例按镜头表算，不要为凑格式拆成几个假镜头。
5. 复检 / 改稿时说"B4 第 2 秒"，回到 content.json 找 `shot: "B4"` 那几个关键帧改；时间都写锚点（`"p3+0.4"`），改口播后镜头表跟着动。

### 3.5 对口播时间（词时间怎么喂）

所有时刻写成锚点：`"p3"`（句首）、`"p3.end"`、`"p3@阈值"`（某词开始）、`"p3@阈值.end"`、`"p3@一刀#2"`（第 2 个同名词）、`"$mark"`、`"END-0.75"`，都可加 `+0.2` / `-0.1`。卡拉 OK 当前词按 `words[].t0` 变黄（与语音词起点同帧）。

- **Edge TTS 替身配音（风格默认）**：先写 `script.json`（`{"phrases": [{"id", "tts"（读法）, "sub", "en", "gap"}]}`），再
  `python tools/cue_bridge.py tts --script script.json --voice <音色名> --rate +12% --content film/content.json --edit <序幕 edit 目录>`
  （音色用风格卡 L0108 写的替身，或 `edge-tts --list-voices` 自选）。它逐句合成、按 `gap` 拼 `voice.wav`，把 `t0 / t1 / words` 写回 phrases，同时写 `cue_chars.json` + `sections.json`（每句一个 section），`cue.py resolve '{"cue": "零点四", "section": "p4"}'` 就能用。注意：
  - edge-tts 7 起默认只给 SentenceBoundary，必须传 `boundary="WordBoundary"`（脚本已处理；自己写时别漏）；`offset` / `duration` 单位是 100 纳秒；
  - 每句单独合成时词时间从 0 起算，要加这句在成片里的起点；句尾静音要裁掉再留气口，否则后面整体偏晚；
  - TTS 的分词和你想的不一样（"示例片"可能出成"示" + "例片"），锚点写 `@示例片` 也能拼上，但最好先 `node render.mjs info` 看 marks 秒数对不对；
  - 数字按读法出词（"零点四"），屏幕写法在 `num_map` 里对上。
- **真人录音 / 剪过的口播**：照常 `voice_edit.py cues` 出 `cue_chars.json`，在计划那个镜头里写 `inner_cues`（名字和 content.json 的 marks 同名），`cue.py sync` 后跑 `python tools/cue_bridge.py marks --plan ../visual-plan.json --shot <镜头 id> --content film/content.json`，marks 变成成片秒数；phrases 的 `words` 用同一份 cue_chars 按句整理。

### 3.6 长英文原句：局部放大框

英文文档一整行约 1300 px，推到画宽 75% 在手机（360 px 宽）上仍读不出。不要改原文、也不要只靠中文字幕，用放大框：

```json
"magnifiers": [{ "at": "p4+2.0", "until": "p4+3.3", "rect": [30, 243, 560, 56], "scale": 2.0, "anchor": "below", "label": "局部放大 · 原文未改" }]
```

- `rect` 是**卡画布像素**（文档卡 1300×464，顶部 64 px 是标题栏；页面按 1:1 裁的话，截图里的 y 加 64 就是卡上的 y）。框住那一句里最关键的 3–6 个词（约 500–600 px 宽），不必整行。
- 放大框是卡前面一块小板，6 帧 ease-out 弹出（0 过冲），内容实时取自卡面，所以荧光条、聚光压暗也跟着放大。`anchor: "below"` 放在那一行下面，盖住的是上下文行，**不要盖住标题栏的出处**；`above` 只在那一句靠近卡底时用。
- 机位配合：放大框出现时镜头停在**整张卡占画宽 85–90%** 的位置（示例 `p: [-4.25, 1.0, 4.75], g: [-4.25, 0.7, -0.45]`），而不是推到那一行——推太近放大框会出画。按 1080p 算，放大后字形 ≥40 px，手机上约 13 px，能读。
- 录屏卡、网页卡也能用同样的 `magnifiers`（框终端里那一行命令或输出）。

### 3.7 渲染

```text
node render.mjs frame 8.6 [out.png]                  # 单帧
node render.mjs stills 0.5,8.6,15.6,24.0             # 多帧 → out/stills/
node render.mjs video                                # 整片（无声）→ out/video.mp4
node render.mjs video 14 16                          # 只渲染 14–16 s → out/video_14-16.mp4
node render.mjs check 15.6                           # 同一帧渲两次 + 乱序再渲，比 SHA256
node render.mjs shots / info / material [--pack]
加 --content film/content.json 换内容；加 --pack 出随包版
```

输出是无声 H.264（TV 范围 BT.709）。配音、BGM、音效按序幕混音流程合：BGM 恒定不压低，比人声低约 13 LU；音效挂在 `render.mjs info` 打印的时刻上。

## 4. 风格参数在代码哪里

| style.json 字段 | main.js / index.html |
|---|---|
| `spec.palette`、`spec.brief.material` | `COLORS`（虚空、台面、面板、细线、V1、A1、黄 / 红 / 琥珀 / 绿、变色青绿） |
| `spec.fonts` | `FONTS.sans` / `latin` / `mono` |
| `spec.brief.scene` | `DESK`（台面 16×5 + 16×4、UI 2× 贴图、标尺 1497.6 px、三条轨的 y、预览窗 7.6 宽 16:9、自发光 0.82、FOV 34、卡后仰 0.1 rad）；台面画法在第四节 |
| `spec.brief.motion`、`signature_moves` 的帧数 | `FR`（卡立起 6 / 落下 8、翻页 10、图钉 4、落地压扁 1、关键词 2、计数 20、变色 1+7+18、拆台 37、落版淡出 14、问号错 6、眨眼 2.6 s × 3 帧、放大框 6） |
| `spec.brief.camera` | `camAt()`、`EASE`（whip = quintic）、`DESK.drift`（从不完全停）、`DESK.whipBlurMax`；具体路线在 content.json `camera` |
| `spec.captions.running` | `index.html` 的 `#zh` / `#en`（48 px 700 白、29 px 副行、多层柔和投影、无底框）+ `#band` 暗渐变；`subsAt()`、`align()` |
| `spec.captions.emphasis` | `drawMon()` 关键词（900 字重 128 / 190 px，素材压暗 45%，2 帧硬出） |
| `spec.broll` / 卡 | `mkCard()`、`cardPose()`、`chipBar()`（标题栏 38 / 32 px）、`drawRecording()` / `drawDoc()` / `drawPage()` |
| `spec.graphics` | `drawSC()`（柱墙、阈值线）、图钉、`drawMon()` 计数器 |
| 角色（`signature_moves` 第 4 条） | 第六节造型、`kidPose()`（跳步弧线、落地压扁、呼吸 ±2%）、朝镜头 ×0.85 |

## 5. 改动边界

**能按新内容调**：所有文字、句子数和时长、预览窗素材、卡的数量 / 种类 / 位置 / 时刻、切点和柱墙数据、关键词、计数、角色路线、镜头路线、落版内容、变色和拆台的时刻。

**是风格本身，别动**：`COLORS`、台面布局（`DESK`）、`FR` 的帧数、0 过冲（立起 ease-out、落下 ease-in，不加弹簧）、一个连续镜头不硬切（不加叠化 / 划像 / 闪白 / 黑场转场，不出整屏章节卡、不出离开舞台的平面浮窗）、字幕无底框、卡拉 OK 当前词黄。

**踩过的坑**（样片复检和两次独立重做）：

1. 文档截图正文在手机上读不出（复检"手机可读"6 分）：荧光条以外压暗 50%、推近停够 1 s；英文长句再加 3.6 的局部放大框。
2. 构图：卡挡住预览窗关键词、角色被画面上沿切掉、文档卡下半压到字幕。每段镜头路线改完都要 `stills` 抽帧看一遍；字幕区是底部约 240 px。拆台前镜头先停在全台，别和甩镜叠在一起。
3. 确定性：朝镜头转的图钉旗如果用上一帧的镜头位置、或用 CSS 渐变垫在透明 WebGL 画布下面，乱序渲染会差 1 个色阶、SHA256 对不上。模板里已改成先定镜头再转旗、虚空画进 WebGL 背景、2D 画布用 CPU 光栅；加新东西时守住"只读 t、不读上一帧"。

## 6. 依赖与已知限制

- Node 18+，`three 0.170.0`、`puppeteer-core 23.11.1`；本机 Chrome 稳定版（或 `CHROME_PATH`），渲染参数用 ANGLE/D3D11（Windows）；ffmpeg 在 PATH 里。示例占位要 Python 3；`tools/cue_bridge.py tts` 另需 `edge-tts`（联网）。
- 字体不随模板分发：装 **Noto Sans SC**（思源黑体，免费）和 **JetBrains Mono**；英文副行用 Windows 自带的 Segoe UI，其他系统装 **Inter**。没装时退到系统字体，字宽会变，换机器渲染前先装字体。
- 台面布局是固定的（素材箱 / 预览窗 / 属性 / 三条轨）；`ruler_s` 太长（> 60 s）时片段会很窄，长素材先截一段。
- 只有一个角色；"同款一群当观众"没做。
- 真实素材面积按投影面积粗算（不扣遮挡，不算素材箱缩略图）；落版板里的录屏原帧按预览窗面积的 47% 计。
- GPU 不同的机器之间像素可能有 1 个色阶的差别；同一台机器上同一帧的 SHA256 一致。

## 渲染模式（2026-11-30 起）

默认开 GPU，快，日常预览、样片、整条成片都用它。GPU 下同一帧乱序渲染可能差 1–3 个亮度级，肉眼看不出。需要逐字节一致时切软件光栅：设环境变量 `RENDER_STRICT=1`、加 `--strict`，或跑 `check`（自动切）。分段渲染再拼接、出成片前的确定性验证用这个模式。上文提到的 `--gpu` / `RENDER_GPU` 开关仍然兼容，已不必再加。
