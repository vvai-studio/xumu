# 模板：暗场资料飞行讲解（dark-evidence-flythrough）

## 1. 做出什么样的画面

横屏 1920×1080 / 30 fps。近黑的暗场里，脚下一片淡长春花蓝网格地面，资料卡、数据面板、金句都是立在地面上的“板”。镜头在同一个 3D 空间里从一块板飞到下一块，不硬切：飞行 15–34 帧 ease-in-out，按屏幕速度加方向性运动模糊，中段带 ±10° 偏航和 150 px 抬升。纸白证据卡由糊到清浮上来，荧光笔扫过关键词，其余文字压暗；大数字 easeInOutCubic 滚动；柱状面板先以 27% 的幽灵态全部出现，口播点名时点亮；只有“砸下来”的卡回弹并带冲击环和震动。字幕是无底框的白色粗黑体，左上角是来源条。结尾拉回全景，各板依次点亮一下。

来源：风格 `dark-evidence-flythrough`，样片《我拆了 36 分钟讲解视频：高级感来自“少剪”》v3.1（2026-11-28，横屏 62 秒，三轮独立复检后验证）。引擎、缓动、相机、模糊、地面、字幕都从样片的 `main.js` / `lib.js` / `render.mjs` 抽出来；样片里专属的片带、标尺、65 点分布图没有收进来，换成了下面 6 种通用的板。

## 2. 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 页面骨架（舞台、字幕、来源条、颗粒、运动模糊滤镜） |
| `main.js` | 引擎：顶部是风格常量；中间是 6 种板（`title` `number` `evidence` `bars` `drop` `quote`）；`window.renderAt(t)` 是 t 的纯函数 |
| `lib.js` | 缓动、补间、关键帧插值、确定性随机数（样片原样） |
| `render.mjs` | 本地静态服务器 + 无头 Chrome 逐帧截图，管道给 ffmpeg |
| `package.json` | 只依赖 `puppeteer-core@23.11.1`（样片用的版本），不带 node_modules |
| `example/content.json` | 示意内容，7 块板全种类各用一次，约 28 秒 |
| `example/make_placeholders.py` | 用 ffmpeg lavfi 现场生成占位截图和占位视频（不下载） |

## 3. 开始一部新片

1. 把整个文件夹复制到镜头或工程目录，例如 `edit/mg/flythrough/`。
2. `npm install`（要有 Node 18+、ffmpeg 在 PATH、本机装了 Google Chrome；Chrome 不在默认位置时设环境变量 `CHROME_PATH`）。
3. 想先看示例：`python example/make_placeholders.py`，再 `node render.mjs frame 11.5`。
4. 新建 `content.json`（可以放在 `example/` 旁边的新文件夹，素材路径都相对 content.json），改这些字段：

| 字段 | 说明 |
|---|---|
| `width` `height` `fps` `duration` | 输出尺寸、帧率、总长（秒）。设计画布固定 1920×1080，别的尺寸等比缩放；本风格是横屏 |
| `source` | 默认来源条文字；每块板可用自己的 `source` 覆盖，空字符串 = 不显示 |
| `cue_file` / `words` / `lines` | 口播逐字时间，三选一，优先级 words > cue_file > lines。见下文“对口播时间” |
| `captions` | 可选：`[{text, t0, t1}]` 手写字幕；不写就按标点从逐字时间自动断句 |
| `decode_glyphs` | 可选：乱码解码用的字符（默认块状字符），可换成和标题笔画相近的汉字 |
| `boards[]` | 一块板一个对象，按出场顺序排。通用字段：`kind`、`at`（镜头起飞去这块板的时间）、`transition`（`fly` 默认 / `dip` 模糊沉底 / `cut` 硬切）、`fly_frames`（15–34，默认 24）、`content_at`（板上内容出现时间，默认飞行过半）、`source` |
| `ending` | 可选：`{at, frame, tag}`。`at` 时镜头拉回全景；`frame` 框住最后几块板（默认 4，`"all"` 全框）；`tag` 是全景上方的一句大字 `{text, accent, at}` |
| `audio` | 可选：配好的音轨路径，`video` 模式会一起混进去 |

六种板的专属字段：

| kind | 字段 |
|---|---|
| `title` 主角大字 | `text`、`accent`（要染强调色的子串或下标数组）、`effect`（`decode` 乱码解码 / `rise` 逐字上浮）、`text_at`、`kicker` 小标号、`sub {text, at}`、`size`（110–220）、`out` 退场时间 |
| `number` 数据面板 | `tag` `title`、`from` `to` `decimals` `unit`、`roll_at`、`roll_frames`（16–66）、`sub {text, at}` |
| `evidence` 证据卡 | `heading {kicker, text}`、`card {source, width 0.78–0.9}`；素材模式 `material {path, kind, badge, in, rects:[{x,y,w,h,at}]}`；原文模式 `lines:[{text, hl, at}]`（`hl` 是要扫荧光笔的子串）；`dim_at` 其余压暗时间；`note {text, at, target}` 批注气泡，`target` 是 rects / lines 的下标 |
| `bars` 幽灵全景柱 | `kicker` `title` `tag` `unit`、`ghost_at`、`items:[{label, value, at, tone}]`（负数自动用下跌红；`tone` 可写 `accent` / `red` / `grey`） |
| `drop` 落地卡 | `heading`、`kicker`、`text`（约 6 个字以内）、`drop_at` |
| `quote` 金句 | `lines:[{text, accent, at, accent_at}]`，下一行进来时上一行退场，最后一行留到全景 |

**替换素材槽。** `material.path` 指向真实截图（png/jpg/webp）或视频（mp4/webm）。`kind` 写 `real_screenshot` / `real_footage` / `screen_recording`；视频按帧 seek，`in` 是素材的入点秒数。`badge` 和 `card.source` 写出处（“来源 · 页码 · 日期”），示意画面必须写“示意”。`rects` 的坐标是**素材原图像素**，用看图软件量出要扫荧光笔的那一行。

**对口播时间。** 所有时间字段都可以写秒数，也可以写锚点：`"@关键词"`、`"@关键词-0.3"`（提前 0.3 秒）、`"@关键词>end+0.2"`（词尾之后）、`"@结论#2"`（第 2 次出现）。锚点在逐字时间里找：
- 用序幕的 `cue.py` 产出的 `cue_chars.json`：`"cue_file": "../cue_chars.json"`（格式 `{chars:[{ch,t0,t1}]}`）。
- 用 Edge TTS：把 WordBoundary 事件存成 JSON 数组（`[{text, offset, duration}]`，单位 100 ns），同样填 `cue_file`。
- 还没配音：先写 `lines:[{text, t0, t1}]`，每句内部按字均分，配音后换成上面两种，画面会自动跟着走。
规则：新东西比关键词早 0.1–0.4 秒出现；关键词说完才带走对应画面。

5. 渲染：

```bash
node render.mjs --content my/content.json frame 12.3            # 单帧 → out/frame_12.30.png
node render.mjs --content my/content.json stills 1,5.5,10       # 多帧 → out/stills/
node render.mjs --content my/content.json video 10 14           # 只渲 10–14 秒一段
node render.mjs --content my/content.json video                 # 整片 → out/video.mp4
node render.mjs --content my/content.json check                 # 确定性检查（重复帧 + 乱序帧的 SHA256）
```

不写 `--content` 就用 `example/content.json`。默认软件光栅化（逐像素确定，1080p 约 3 帧/秒）；设 `RENDER_GPU=1` 走 GPU 会快，但乱序渲染偶尔有 1 级灰度差。

## 4. 风格参数在代码哪里

全部在 `main.js` 顶部“风格常量”一节：

| style.json 字段 | main.js 常量 |
|---|---|
| `spec.palette` | `BG` `ACC` `ACC_HL` `RED` `WHITE` `GREY` `PAPER`；材质色 `INK` `META` `GLASS_BG` `GLASS_EDGE` `DIM_FILL`（`index.html` 里同色的背景、字幕、来源条） |
| `spec.fonts` | `FONT`（index.html `#root` 同一串） |
| `spec.brief.scene` | `DESIGN_W` `DESIGN_H` `SAFE_BOTTOM`；字幕带和来源条位置在 `index.html` 的 `#subs` `#src` |
| `spec.brief.camera`、`signature_moves[0–1]` | `PERSPECTIVE` `FLOOR_Y` `GRID` `FLOOR_SIZE` `BOARD_*` `FLY_FRAMES` `FLY_MIN` `FLY_MAX` `ARC_YAW` `ARC_LIFT` `ARC_ZOOM` `PUSH_PER_S` `PUSH_MAX` `BOARD_TILT` `MB_GAIN` `MB_MAX` `DIP_OUT` `DIP_DARK` `DIP_IN` `END_*` |
| `spec.brief.motion` | `TEXT_IN` `CARD_IN` `OUT_F` `TEXT_DY` `CARD_DY` `BLUR_IN` `STAGGER` `CHAR_STAGGER` |
| `signature_moves[2–3]`（证据卡、荧光笔、批注） | `CARD_W*` `CARD_PAD` `SRC_FONT` `HL_FRAMES` `TEXT_DIM` `BG_DIM` `BG_BLUR_F` `BG_DIM_F` `BG_BLUR` `NOTE_LINE_F` |
| `signature_moves[4]`（数字滚动、落地） | `ROLL_FRAMES` `ROLL_MIN` `ROLL_MAX`；`DROP_FALL` `SQUASH` `SQUASH_F` `REBOUND_F` `REBOUND_PX` `RING_F` `SPARK_F` `SHAKE` |
| `signature_moves[5]`（幽灵全景） | `GHOST` `LIGHT_F` |
| `forbidden`（乱码不用数学符号） | `DECODE_GLYPHS` `DECODE_FRAMES` `DECODE_STAGGER` |

## 5. 改动边界

**可以按新内容调：** 所有文字、数字、来源条、素材、板的数量和顺序、每块板的时间、片长、批注、柱子个数、结尾框几块板。每块板的 `transition` 默认飞行，`dip` 全片最多用一两次，`cut` 只用在开场钩子和蒙太奇。

**风格本身，别动：** 色板（只有一种强调色，红只表示下跌）、字体、帧数和缓动、飞行弧线、慢推速度、运动模糊、地面网格、字幕样式。换品牌时只换 `ACC` / `ACC_HL` 这一组（和 index.html 里的同色）。

**踩过的坑（来自样片三轮复检）：**
1. 偏航 / 抬升弧线要用两端速度为零的 `sin²`，用 `sin` 会一帧起糊、一帧急停、落点一帧跳清（v3 → v3.1 修的就是这个）。
2. 转场中间的空画面不超过 4 帧，镜头起飞时上一个主体还在画面里；所以板上内容默认在飞行过半时就开始入场（`content_at`）。新加一块板后看一下飞行段的逐帧。
3. 重点词说完才带走对应画面（样片里“百分之十二”没说完就飞走被复检打回）；板的 `at` 要放在上一句关键词的词尾之后。
4. 地面别加到 16000 px：模板化时试过，合成层太大，Chrome 会整层丢图（字幕、卡片都消失）。结尾板多时用 `ending.frame` 只框最后几块。
5. GPU 光栅化在乱序渲染时有 1 级灰度差，所以默认关掉 GPU；视频素材每帧都重新 seek，确定性才成立。

## 6. 依赖与已知限制

- Node 18+、ffmpeg、Google Chrome（或 Edge；Chromium 不带 H.264，视频素材要转 VP9 webm）。
- 字体按家族名引用，不打包：建议安装免费的 **思源黑体 / Noto Sans SC**（Google Fonts 或 Adobe 的开源版）。没装时 Windows 回退到微软雅黑，字重和字宽会略有不同。
- 只出画面（`audio` 字段可混入已做好的音轨）；配乐、音效、响度按序幕的混音流程另做。
- 样片里的专属图形（片带变标尺、65 点过冲分布、速度曲线卡）没有通用化；需要这类数据图时在 `KINDS` 里照现有的板加一种，常量放顶部。
- 证据卡里只能放真实素材或标“示意”的画面，不要用代码仿一张假截图冒充原文。

## 渲染模式（2026-11-30 起）

默认开 GPU，快，日常预览、样片、整条成片都用它。GPU 下同一帧乱序渲染可能差 1–3 个亮度级，肉眼看不出。需要逐字节一致时切软件光栅：设环境变量 `RENDER_STRICT=1`、加 `--strict`，或跑 `check`（自动切）。分段渲染再拼接、出成片前的确定性验证用这个模式。上文提到的 `--gpu` / `RENDER_GPU` 开关仍然兼容，已不必再加。
