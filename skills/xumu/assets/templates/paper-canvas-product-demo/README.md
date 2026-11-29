# 纸面画布产品演示 · 模板（paper-canvas-product-demo）

## 1. 这个模板做出什么样的画面

横屏 1920×1080、30 fps 的产品讲解片，两种画面轮流出现：

- **纸面 MG 讲道理**：一张暖灰白纸面（75 px 极淡网格 + 径向暗角），上面摆白色 UI 卡、彩色圆形角色节点（一个角色一个固定色）、黄便签和 3D 表情。镜头在纸面上平移，平移时带速度模糊。
- **录屏讲操作**：浮在壁纸上的真实产品录屏窗口（占宽约 91%）。录屏用对数尺度推近到界面字能读清，纯红箭头 1 帧硬上、1 秒摆一次，斜体荧光青叠字点名。

MG 切到录屏时，MG 一侧先逐帧糊 5 帧再硬切。字幕是带 5 px 深色描边的 75 px 大白字。

来源：风格 `paper-canvas-product-demo` 的验收样片《序幕 27 秒讲解》v4.3（2026-11-29）。模板沿用它的渲染代码，题目相关的东西都挪进了 `content.json`。

## 2. 文件说明

| 文件 | 作用 |
|---|---|
| `index.html` | 页面骨架。颜色、字体、字号由 main.js 写进 CSS 变量 |
| `main.js` | 引擎。顶部是风格常量，下面依次是读内容、四种段落、字幕和每帧渲染。对外暴露 `window.renderAt(t)`，它是 t 的纯函数 |
| `lib.js` | 缓动、补间、元素工具（样片共用底座，原样保留） |
| `render.mjs` | puppeteer 逐帧截图，管道给 ffmpeg：出单帧、一段、整片，并做确定性检查 |
| `rec/record.mjs` | **录屏助手**：在无头 Chrome 里真实操作页面，逐帧录成 30 fps 序列，同时写出 `take.json`（标记点和探针矩形） |
| `rec/example_take.mjs`、`rec/demo_page.html` | 录屏脚本示例和它录的演示页 |
| `package.json` | 依赖：`puppeteer-core` 23.11.1（和样片同版本） |
| `example/content.json` | 最小示例：约 21 秒、五段，素材全是占位 |
| `example/make_placeholders.py` | 用 ffmpeg lavfi 生成占位录屏帧（testsrc2）和占位截图（色块），都标“示意” |

## 3. 怎么开始一部新片

1. 把整个模板文件夹复制到镜头或工程目录，例如 `shots/S03_paper/`。
2. 安装依赖：`npm install`（Windows 用 `npm.cmd install`）。需要本机装有 Chrome（或 Edge），找不到时设置环境变量 `CHROME_PATH`；ffmpeg 要在 PATH 里。
3. 想先看示例效果，就运行 `python example/make_placeholders.py`，然后 `node render.mjs stills 1,6,12,20`。
4. 改 `content.json`（可以放在任意位置，用 `--content` 指过去）。

### 3.1 content.json 字段

| 字段 | 说明 |
|---|---|
| `meta.duration` / `fps` / `size` | 片长（秒，可写锚点）、帧率、输出尺寸。版面按 1920×1080 设计，`size` 改成 3840×2160 等同比例尺寸时整体放大 |
| `watermark` | 右上角频道角标（录屏段自动隐藏） |
| `words` | 口播逐字或逐词时间：`[{ "w": "词", "t0": 秒, "t1": 秒 }]`。逐字（cue.py）和逐词（Edge TTS WordBoundary）都能用 |
| `captions` | 字幕：`[{ "text", "t0", "t1" }]`。一条不超过 10 字；两条间隔小于 0.6 s 时自动撑到下一条前 |
| `segments` | 段落列表，按时间排。每段写 `type` 和 `t0`；`t1` 可省，省了就到下一段开头 |

**时间写法**：凡是写时间的地方，都可以写秒数，也可以写口播锚点：

- `"@词"`：这个词开头；
- `"@词#2"`：第 2 次出现；
- `"@词:end"`：词尾；
- `"@词-0.1"`：再偏移秒数，可以和前面几种组合，如 `"@工具#2:end+0.3"`。

换配音后只要重写 `words`，画面跟着口播走。锚点来源：

- `scripts/cue.py` 的逐字时间；
- Edge TTS 的 WordBoundary（offset 和 duration 换算成秒）。

### 3.2 四种段落

**`search`：开场搜索框打字，再下摇到“几个角色压在一个人身上”**

| 字段 | 说明 |
|---|---|
| `query` | 搜索框里要打的字 |
| `type_at` | 开始打字的时间 |
| `tiles` | 0–6 个图标块：`doc` `palette` `film` `cut` `mic` `clock`，加颜色名 |
| `fly_at` | 纸面下摇的时刻 |
| `roles` | 1–4 个角色，每个写 `name`、`color`、`at`、`jobs`（活儿清单） |
| `center` | 被压的人 |
| `emoji`、`sticky` | 表情和便签，各写内容和出现时间 |

不写 `roles` 就只有搜索框这一屏。

**`ring`：切到空纸面，环线顺时针画出，角色节点挂在环上**

| 字段 | 说明 |
|---|---|
| `giant.text`、`giant.at` | 背景巨字。`at` 写口播说到这个词的时间，引擎自动提前 2.1 s 淡入 |
| `title`、`subtitle` | 环中间的标题和副标题 |
| `nodes` | 环上的节点，每个写 `name`、`color`、`deg`（0 是正上方，顺时针）、`at`、`size`、`tags` |
| `sticky` | 便签 |
| `emoji` | 表情；`node` 指定贴在第几个节点旁 |

**`rec`：录屏或截图**

`slot`：素材槽。

| 字段 | 说明 |
|---|---|
| `kind` | `screen_recording`、`real_footage` 或 `real_screenshot` |
| `frames` | 帧序列路径，相对 content.json，如 `media/rec_a/f/%05d.jpg`；截图改写 `src` |
| `count`、`fps`、`start_number` | 帧数、帧率、起始帧号 |
| `viewport` | 素材的坐标系，录屏是 CSS 像素，默认 1280×720 |
| `take` | 录屏助手写出的 take.json。写了它，`count`、`fps`、`viewport`、`marks`、`probes` 都自动读进来 |
| `rects` | 命名矩形 `[x, y, w, h]`，就是高亮 / 指向区域，和 take.json 的 probes 合并 |
| `badge` | 右上角出处角标，如“示意 · 占位录屏”“官方演示”“自录” |

段落里的其他字段：

| 字段 | 说明 |
|---|---|
| `map` | `[[成片时间, 素材时间], …]` 分段线性取帧。素材时间可写 `"mark:save+0.2"`（take.json 的标记点）。不写就从素材 0 秒起实时播 |
| `camera` | `[{ "at", "to", "frames" }]`。`to` 写 `"full"`、`{ "rect": "名字", "s": 2.2 }` 或 `{ "x", "y", "s" }`；推近按对数尺度 sine in-out，默认 43 帧 |
| `arrows` | `[{ "at", "until", "target": { "rect" } 或 { "point": [x, y] }, "dir": "right"/"left"/"up", "scale", "move": { "at", "target", "dir" } }]`。`move` 是 23 帧平移到下一个目标 |
| `labels` | 斜体荧光青叠字：`[{ "text", "at", "until", "x", "y", "size" }]`，坐标是屏幕像素 |

**`retype`：结尾打字标题**

打字 → 全选 8 帧 → 一次删掉 → 换协作者重打 → 落版。

| 字段 | 说明 |
|---|---|
| `eyebrow` | 标题上方的小字 |
| `first`、`second` | 两次打的标题，各写 `text`、`by`（协作者光标名牌）、`color`、`at` |
| `select_at` | 开始全选的时间 |
| `sticky`、`emoji` | 便签和表情 |
| `logo` | 落版：`title`、`tag`、`line`、`at` |

### 3.3 换素材、录真录屏

1. **写录屏脚本**：照 `rec/example_take.mjs` 写一个。`url` 填产品页面地址，`run()` 里按口播顺序写操作：
   - `moveTo` / `click` / `type` / `wheel` / `hold`：真实的鼠标、键盘、滚轮事件；
   - `mark("名字")`：要和口播对上的动作前打标记；
   - `probe("名字", 选择器, 文字)`：记下箭头和推近要用的元素矩形。
2. **录**：`node rec/record.mjs 你的脚本.mjs --out 工程/media/rec_a`，得到 `f/00000.jpg …` 和 `take.json`。
3. **接进成片**：
   - 在 content.json 的 `slot` 写 `"frames": "media/rec_a/f/%05d.jpg", "take": "media/rec_a/take.json"`；
   - `map` 用 `"mark:…"` 对上口播，`camera` 和 `arrows` 用 probe 名字。
4. 已有的录屏视频（OBS 等录的）先切成帧：`ffmpeg -i rec.mp4 -vf fps=30 -start_number 0 media/rec_b/f/%05d.jpg`，再在 `rects` 里手写矩形（按视频像素写 `viewport`）。

### 3.4 渲染命令

```bash
node render.mjs stills 1,6.5,12 --content 工程/content.json        # 几张单帧 PNG → 工程/render/
node render.mjs frame 7.6 --content 工程/content.json               # 一张单帧
node render.mjs video 5 9.5 --content 工程/content.json             # 只渲染 5–9.5 s 这一段（无声 mp4）
node render.mjs video --content 工程/content.json --out 工程/out/v1.mp4   # 整片
node render.mjs check --content 工程/content.json                  # 确定性检查（重复帧、乱序帧比 SHA256）
node render.mjs info --content 工程/content.json                   # 时长、段落、录屏占比
```

不写 `--content` 时用 `example/content.json`。成片无声，配音、配乐、音效按序幕的混音流程另合。

## 4. 风格参数在代码哪里

| style.json 字段 | main.js 常量 |
|---|---|
| `spec.palette`、`brief.material`（纸面、墨色、占位条、连线、警示红、箭头红、便签黄、叠字青） | `PALETTE` |
| `signature_moves[5]`：一角色一固定色（蓝 / 绿 / 红 / 赭 / 青 / 紫） | `ROLE_COLORS` |
| `spec.fonts`（思源黑体） | `FONT_STACK`、`EMOJI_STACK` |
| `brief.material` 网格与暗角；`brief.camera` 微漂 2 px/s；“换段切到空纸面” | `PAPER`（`grid`、`drift`、`stageGap`、`flyDrop`、`vignette`） |
| `brief.type` 字号（字幕 75 px + 5 px 描边、巨字 620 px、叠字 100 px …） | `TYPE` |
| `brief.motion` / `brief.camera` 帧数（出现 10 帧、节点 13 帧、平移 19 帧、糊化 5 帧、环线 26 帧、推近 43 帧、箭头平移 23 帧、打字 2.4–2.6 帧/字、全选 8 帧） | `FR` |
| `signature_moves[6]` 背景巨字比口播早约 2 秒 | `GIANT_LEAD` |
| `forbidden`：只有圆形节点 +10% 回弹 | `NODE_OVERSHOOT`、`backOnce()` |
| `signature_moves[4]` 红箭头 ±27 px、1 秒一摆、内容在 y ≤ 860 | `ARROW` |
| `signature_moves[3]` 录屏浮窗占宽约 91%、圆角投影、壁纸 | `REC_WIN`、`WALLPAPER` |
| 斜体荧光青叠字 | `LABEL_SKEW`，以及 index.html 的 `.it` |
| MG→录屏“糊化后硬切” | `FR.cutBlur` 与 `draw()` 里的切点逻辑 |

## 5. 改动边界

**可以按新内容调：**

- 全部文字、角色名和颜色名（从 `ROLE_COLORS` 里挑）、表情、便签；
- 段落数量和顺序、每段时长、片长；
- 素材槽和推近目标、箭头和叠字的时间与位置；
- 节点在环上的角度；
- 输出尺寸（同比例）。

**风格本身，别动：**

- 色板和纸面网格；字幕样式；
- 帧数和缓动：出现不过冲、节点只 +10%、推近 43 帧对数 sine；
- 镜头语法：
  - MG 内只做刚性平移；
  - MG→录屏糊 5 帧硬切，其余硬切；
  - 不加白闪、交叉淡化或其他转场；
- 一个角色全片一个颜色。

**踩过的坑（摘自样片三轮复检）：**

- **推近要在切走前到位，并且推到界面字 33–42 px**：看板推近 8.47 s 才到位、8.6 s 就切走；确认点只推到 1.36 倍（字约 26 px），都被扣分。按钮在画外时“点通过”看不到，要先平移到按钮再点。
- **箭头和鼠标别压字**：
  - 箭头比关键词晚约 2 帧出现，放在目标旁边的空白里；
  - 点完把鼠标移开，别压住“✓ 已选”这类结果；
  - 换目标用 `move` 平移，不要跳。
- **录屏里不能出现画面外的问题**：
  - 页面上的重复提示、第三方素材缩略图、别的项目文件名都不能入画；
  - 实在躲不开就点完 2 帧后切走，或者只露页面上方；
  - 口播内容要和页面上能读到的字一致。

## 6. 依赖与已知限制

- 依赖：Node 18 以上、`puppeteer-core` 23.11.1、本机 Chrome 或 Edge、ffmpeg。
- 字体：请安装免费的**思源黑体 / Noto Sans SC**。没装时退到微软雅黑 / 苹方，字形会不一样。表情用系统彩色表情字体（Windows 是 Segoe UI Emoji）。
- 版面固定 1920×1080 横屏。竖屏不在这个风格里。
- 纸面 MG 只有样片验过的三种画面：`search`、`ring`、`retype`。style.json 里提到但样片没做的手法，模板里也没有，需要时按同样的常量另写一种段落：
  - 数据计数加曲线；
  - 新卡带透视倾斜入场；
  - MG 内多次平移。
- 录屏内的滚动和横移要在录制时做（录屏助手的 `wheel`）。合成端只有推拉和平移。
- 确定性：`renderAt` 每帧先把整页摘掉再挂回。render.mjs 用 CPU 光栅 + 软件合成，同一帧重复渲染、乱序渲染的 PNG 逐字节一致。别删这些开关。
- 录屏助手只能录网页。桌面软件请用 OBS 等工具录成视频再切帧，箭头矩形手写在 `rects` 里。

## 渲染模式（2026-11-30 起）

默认开 GPU，快，日常预览、样片、整条成片都用它。GPU 下同一帧乱序渲染可能差 1–3 个亮度级，肉眼看不出。需要逐字节一致时切软件光栅：设环境变量 `RENDER_STRICT=1`、加 `--strict`，或跑 `check`（自动切）。分段渲染再拼接、出成片前的确定性验证用这个模式。上文提到的 `--gpu` / `RENDER_GPU` 开关仍然兼容，已不必再加。
