# 黑金等距城 · 模板（`blackgold-isometric-city`）

## 1. 做出什么样的画面

夜色里一片正交等距的黑色方块街区当舞台：楼是三面不同灰度的黑盒子、暗金细描边，店铺亮暖金色橱窗，背景中心暖褐、四周压暗，金色散景慢漂。每句口播在城上方压一个"白字 + 金色渐变"的大标题词（上面一行小字 kicker），重点句加白色细椭圆圈，被否定的旧说法加红色删除线；底部是白字幕带英文等宽副行，四角取景器框、右上章节角标、左下跑动时间码。全片不切镜头：镜头只平移和缩放，开场从街景拉远到全城再快推回一家店；推进橱窗穿到下一场；真实素材放进从店铺屋顶升起的金框屏幕、从侧面浮上来的金框资料卡（荧光笔扫过那一句后推近，卡下沿一条"原文大意"中文条）；数字用老虎机转轮计数器按里程表进位、落在读音末尾；规模靠彗星送货、屋顶亮灯、店长成金塔、地块从四周滑入拉远成城来讲。

来源：风格 `blackgold-isometric-city`，样片《一条视频，10 亿美元》v2.1（2026-11-29，横屏 1920×1080，30 fps，33.8 s，第 2 轮独立复检通过后的定点修版）。模板保留了样片的画法和全部动作语法，题材内容全部挪进 `content.json`；示例内容是一个虚构小店的故事，素材全是占位（示意）。

## 2. 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 页面骨架和全部 CSS（标题、字幕、HUD、资料卡、屏幕、计数器的样式）。`?content=…` 指定内容文件，`&ed=pack` 出随包版 |
| `main.js` | 引擎：顶部是风格常量（第一节），然后是时间锚点解析、等距城、DOM 层、镜头、素材槽。暴露 `window.renderAt(t)`（别名 `window.seek`），只由 t 决定画面 |
| `render.mjs` | 本地静态服务器 + 无头 Chrome 逐帧截图 → ffmpeg；单帧、多帧、整片 / 一段、确定性检查、时间表、素材占比 |
| `package.json` | 依赖 `puppeteer-core 23.11.1`（与样片一致），不含 node_modules |
| `tools/cue_bridge.py` | 口播时间的桥：Edge TTS 逐句合成取 WordBoundary 词时间写回 content.json（并可写给 cue.py 的 `cue_chars.json`）；或把 `cue.py sync` 算好的 `inner_frames` 写进 `marks` |
| `example/content.json` | 示例内容（8 句、24.7 s），所有字段都用到了 |
| `example/make_placeholders.py` | 用 ffmpeg lavfi 生成示例占位素材（testsrc2 录屏帧、白底灰条"文档页"、smptebars"照片"），不下载任何东西 |

## 3. 怎么开始一部新片

```text
复制整个模板目录到镜头 / 工程目录（例如 edit/shots/city/）
npm install                                   # 只装 puppeteer-core；浏览器用本机 Chrome（或设 CHROME_PATH）
python example/make_placeholders.py           # 只跑示例时需要
node render.mjs info                          # 打印时长、marks 换算成的秒数、标题和素材槽时间表
```

新片通常复制 `example/` 为 `film/`，改 `film/content.json`，渲染时加 `--content film/content.json`。

### 3.1 content.json 字段

| 字段 | 改什么 |
|---|---|
| `meta` | `width` / `height` / `fps`（横屏 1920×1080、30 fps，别改方向）；`duration`：`"auto"` = 最后一句结束 + `tail` 秒，或直接给秒数；`fade_out` 片尾淡出秒数；`hud_left` 左上角"频道 · 话题" |
| `phrases` | 每句一条：`id`、`sub`（屏幕字幕，`[关键词]` 变淡金）、`en`（英文副行）、`t0` / `t1`（成片秒）、`words`（词时间 `{text, t0, t1}`）。也可以写 `"cue": "cue.json"` 指向一份同格式文件 |
| `marks` | 给常用时刻起名：`{"push": "p4-0.1"}`，别处写 `"$push+0.35"` |
| `titles` | 每句一个标题：`at`（何时落定，一般 `句首+0.2–0.6`）、`k`（kicker 小字）、`main`（主标题标记：`[金词]`、`{12000}` 数字放大 1.32 倍且放在 `[]` 里、`~旧说法~` 红色删除线、`!否定词!` 否定红）、`ring`（白椭圆圈的时刻）、`strike`（删除线划过的时刻，落在那个词的读音上）、`open: true`（第一个：开场大字 10 帧糊→清，约 1 s 后上移）。结束时间自动 = 下一个标题前 6 帧 |
| `chapters` | 右上角标：`at` / `code`（"CH.02"）/ `name`。章节只在这里换字，不出整屏章节卡 |
| `camera` | `start`：初始 `{x, y, z, sx, oy}`；`moves`：依次执行的镜头动作 `{at, dur 或 to, ease, x, y, z, sx, oy, drift}`。`x/y` 是看向哪一格（主角店在原点），`z` 是像素/格（44 ≈ 全城，90–120 ≈ 中景一家店，900 ≈ 推进橱窗），`sx` 主体在屏幕上的横向偏移（素材在左时店挪到右边：`+430`），`oy` 主体中心的屏幕高度比例，`drift` 停住后每秒慢推的比例，`ease`：`io`（默认）/ `in`（推进穿入）/ `out`（拉远）/ `lin` |
| `city` | 城里的事件：`seed`（换一片街区）、`lights_at`（开场窗灯随机亮）、`hero_lit`（主角店亮起 + 地圈）、`deliver {at, count}`（彗星从店飞向各家、目标家亮灯）、`spread_at`（全城按距离亮灯）、`parcels {from, to, every}`（门口小箱子滑出）、`tower {at, beam_until}`（店逐层长成金塔 + 光柱）、`expand_at`（波纹 + 地块从四周滑入，配合镜头拉远）、`rings`（额外地圈） |
| `materials` | 素材槽，见 3.2 |
| `dims` | 可选：额外的城压暗区间 `{from, to, amount}`（素材在场时已自动压暗，最多 45%） |

### 3.2 素材槽（`materials`）

三种 `type`：

- `screen`：从主角店屋顶升起的金框屏幕（13 帧先快后慢，内容晚 10 帧亮）。`frames {pattern, count, fps}`（逐帧 JPG 序列，`%04d`）或 `src`（一张图），`crop` 可选，`glass` 玻璃尺寸（默认 860×589）。默认 `exit: "retract"`：在 `out` 前 0.3 s 缩回店里。
- `card`：金框资料卡。`src`（原页面截图，像素不改）、`view`（视窗宽高，默认 900×300；图按视窗宽缩放）、`head`（抬头：发布方 · 日期 · 截取日期）、`highlights`（`rects` 是截图像素坐标 `[x, y, w, h]`，同一句换行就给多个矩形，`at` 荧光笔开始扫，`frames` 每段帧数，`underline: true` 变成金色下划线）、`push {at, dur, zoom, target, jump}`（推近到第 `target` 句，句首放在视窗左缘 58 px；`jump: true` 是 0.5 s 溶解换位，适合从标题跳到正文）、`tr`（"原文大意"中文条，手机上读这一条）、`tr_at`、`cap`（底边小字，如照片作者 · 许可）。
- `counter`：老虎机转轮。`target`、`digits`、`commas`（在第几位前加逗号）、`label`（竖排小字）、`unit`、`run: [开始, 落定]`（落定时刻写成数字读音的末尾，如 `"p3@一万两千.end"`）。

公共字段：`id`、`kind`（`real_screenshot` / `real_footage` / `screen_recording` / `drawn`，和 assets.json 一致）、`at` / `out`、`pos [x, y]`（落点，屏幕像素）、`scale`、`from`（从哪里长出来：`hero` 主角店屋顶、`window` 推进橱窗后的画面中心、`target:last` / `target:2` 被彗星点亮的那一家；不写就从侧面浮上来，`side: "left" | "right" | "below"`）、`dim`（城压暗多少，默认 0.4）、`pack: "placeholder"`（第三方素材：随包版换成"示意"占位）、`ph`（占位上写的"原位：…"）。

替换素材：把截图 / 录屏帧放进内容目录（路径相对 content.json），改 `src` / `frames`，按新截图重量 `highlights.rects`（在截图里量那一句的像素框，截图时最好顺手把句子的矩形记下来）。录屏要连续帧（约 23 张/秒以上，从视频真正开始播放那一刻起），否则屏幕里人脸一顿一顿。

### 3.3 对口播时间

所有时刻都写成**锚点**，不要写死秒数：

| 写法 | 含义 |
|---|---|
| `"p3"` / `"p3.end"` | 第 p3 句的开始 / 结束 |
| `"p3@一万两千"` / `"p3@一万两千.end"` | 这句里某个词的开始 / 结束（TTS 把词拆开了也能拼出来） |
| `"p3@一刀#2"` | 第 2 个同名词 |
| `"$push+0.35"`、`"END-3.3"` | marks 里的名字、片尾；任何锚点后面都可加 `+0.2` / `-0.1` |

词时间从哪来：

- **Edge TTS 替身配音**：`python tools/cue_bridge.py tts --script script.json --voice <音色名> --rate +16% --content film/content.json --edit <序幕 edit 目录>`（音色用风格卡里写的替身，或 `edge-tts --list-voices` 自选）。它逐句合成、用 `boundary="WordBoundary"` 取词时间（edge-tts 7 起默认只给句子边界，不传拿不到词）、去句尾静音按 `gap` 拼成 `voice.wav`，把 `t0 / t1 / words` 写回 phrases；给了 `--edit` 还会写 `cue_chars.json` + `sections.json`，序幕的 `cue.py` 就能按 `{"cue": "一万两千", "section": "p3"}` 找时间。
- **真人录音 / 剪过的口播**：照常 `voice_edit.py cues` 出 `cue_chars.json`，在 visual-plan 的这个镜头里写 `inner_cues`（名字和 content.json 的 marks 同名），`cue.py sync` 后跑 `python tools/cue_bridge.py marks --plan ../visual-plan.json --shot <镜头 id> --content film/content.json`，marks 就变成成片秒数；content.json 里用 `$名字` 引用。剪辑改了只要重跑 sync + 这一步。

整片在 visual-plan 里记成 **1 个镜头**（`route: "mg"`、`engine: "html"`、`style: "blackgold-isometric-city"`），段落节点写进 `inner_cues`；不要为凑格式拆成几个假镜头。

### 3.4 渲染

```text
node render.mjs frame 6.8 [out.png]                  # 单帧
node render.mjs stills 0.5,6.8,12.8,23.5             # 多帧 → out/stills/
node render.mjs video                                # 整片（无声）→ out/video.mp4
node render.mjs video 8 10                           # 只渲染 8–10 s 这一段 → out/video_8-10.mp4
node render.mjs check 9.3                            # 同一帧渲两次 + 乱序再渲，比 SHA256
node render.mjs info                                 # 时间表（对音效用）
node render.mjs material [--pack]                    # 真实素材面积占比
加 --content film/content.json 换内容；加 --pack 出随包版（文件名带 _pack）
```

输出是无声 H.264（TV 范围 BT.709）。配音、BGM、音效按序幕的混音流程合：BGM 全片不停、说话时不压低，整体比人声低约 6 LU。

## 4. 风格参数在代码哪里

| style.json 字段 | main.js / index.html |
|---|---|
| `spec.palette`、`spec.brief.material` | `PALETTE`（背景、楼三面、描边、亮窗、金楼、地面、压暗）；金框 / 标题金渐变 / 字幕淡金 / 否定红在 `index.html` CSS |
| `spec.fonts` | `FONTS.sans` / `FONTS.mono`（写进 CSS 变量 `--sans` / `--mono`） |
| `spec.brief.scene` | `CITY`（街区半径 7.6 格、街道每 4 格、楼 0.8 格、高度、主角店、扩散地块、`dimMax` 0.45）、`LAYOUT`（标题 y、HUD 内缩 38 / 臂长 46、暗角、标题区和字幕区压暗、屏幕玻璃 860×589、卡宽 900） |
| `spec.brief.motion`、`signature_moves` 的帧数 | `FR`（标题 6 / 开场 10 / 糊化 5 / 椭圆圈 8、字幕淡出 4、章节 6、删除线 6、资料卡 8、屏幕升起 13 + 内容晚 10、荧光笔 12、下划线 8、原文大意条 6）、`MOTION`（计数器 easeOut 幂次 2.6、推近 1.8 倍、句首 58 px、卡片慢推 1.2%/s、彗星 0.6 s 错 0.12 s、金塔 13 层 2.15 s） |
| `spec.brief.camera` | `camAt()`（只平移 + 缩放、正交等距 30°）；具体镜头路线在 content.json `camera` |
| `spec.captions.emphasis` | `index.html` 的 `.title`（128 px 900、kicker 34 px）、`renderTitles()` |
| `spec.captions.running` | `index.html` 的 `.sub`（中文 50 px 800、英文等宽 25 px）、`renderSubs()`（晚 0.2 s、4 帧淡出） |
| `spec.broll` | `.card` / `.screen` CSS（金框 2 px #C9A45C、外光、抬头）、`renderMaterial()`、`pushIn()` |
| `spec.graphics.numbers` | `reelPos()` / `setCounter()`（里程表进位 + 按转速纵向模糊）、`.counter` CSS |

## 5. 改动边界

**能按新内容调**：所有文字（标题、字幕、kicker、章节、HUD、抬头）、句子数和时长、素材槽的数量 / 种类 / 位置 / 时刻、计数器目标、城的事件用哪几个、`city.seed`、镜头路线（`camera.moves` 的时刻和目标）。

**是风格本身，别动**：`PALETTE`（只有黑、金、白，红只给否定和删除线）、正交等距投影和"镜头只平移缩放"、`FR` 帧数、计数器的里程表进位、标题的白金两段写法、字幕无底框、全片不硬切（换场用推进穿入、物件变形、拉远、溶解）、城在素材在场时也不压到 45% 以下。

**踩过的坑**（样片复检）：

1. 计数器每个转轮按 `(值/10^k) mod 10` 连续转时，高位停在半格，读数会冲过目标（读到 17,xxx 再掉回 12,000）。模板里是真里程表进位，别换回简单取模。
2. 城压到近黑、或满屏铺小方块，城就不是舞台了：素材在场最多压暗 45%，街区是一团看得清店面的楼、四周留暗地；金塔 / 卡片并排时塔放一边、卡等塔长完再从另一边上来。
3. 资料卡原文在手机上只剩几个像素：荧光笔扫过后一定推近（1.8 倍、句首对齐左缘、两侧渐隐盖住被切的词头），卡下沿加"原文大意"中文条；红色只给真正的否定（故事里是好消息的词用金色）。

## 6. 依赖与已知限制

- Node 18+，`puppeteer-core 23.11.1`；本机 Chrome 稳定版（或 `CHROME_PATH`）；ffmpeg 在 PATH 里。示例占位要 Python 3；`tools/cue_bridge.py tts` 另需 `edge-tts`（联网）。
- 字体不随模板分发：装 **Noto Sans SC**（思源黑体，免费，含 900 字重）和 **JetBrains Mono**（免费等宽）。没装时退到微软雅黑 / Consolas，标题字重和字宽会不同，换机器渲染前先装字体。
- 城是 Canvas 程序画的干净矢量，质感比参考片"平"；示例的占位"文档页"是灰条，荧光笔对的是灰条。
- 字幕一句一行不折行，最多约 31 字；长句在 phrases 里拆成几句。标题主词 2–9 字。
- `from: "window"` 的卡只在镜头推进橱窗（`ease: "in"`、z 到 900 左右）之后用才像"从窗里出来"；`target:*` 需要先有 `city.deliver`。
- 随包版只把 `pack: "placeholder"` 的槽换成占位；公有领域 / 开放许可素材不用标这个字段。

## 渲染模式（2026-11-30 起）

默认开 GPU，快，日常预览、样片、整条成片都用它。GPU 下同一帧乱序渲染可能差 1–3 个亮度级，肉眼看不出。需要逐字节一致时切软件光栅：设环境变量 `RENDER_STRICT=1`、加 `--strict`，或跑 `check`（自动切）。分段渲染再拼接、出成片前的确定性验证用这个模式。上文提到的 `--gpu` / `RENDER_GPU` 开关仍然兼容，已不必再加。
