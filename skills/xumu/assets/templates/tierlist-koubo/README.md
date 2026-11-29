# 模板：梯队榜口播（tierlist-koubo）

## 1. 做出什么样的画面

横屏 1920×1080 的真人口播，用"从夯到拉"五档梯队榜（夯红、顶级橙、人上人黄、NPC 绿、拉完了灰蓝）当全片骨架。四种底层版式按镜头表匀速叠化：**主播全屏**（左上深色金边章节胶囊带进度圆点，下面一列米白关键词标签）、**黑场报幕卡**（金「第 N 个」+ 白章节名 + 金下划线）、**证据**（真实网页截图或录屏全屏，主播缩成左下金圈圆形画中画，红框圈出关键句并弹一张 2.4 倍放大小卡）、**梯队榜**（条目 9 帧落进格子、不回弹；唯一的夯缩进去整行刷金；片尾整屏汇总榜按口播逐个点亮）。钩子是结果先行：白场淡掉、日期胶囊弹入（全片唯一的过冲）、数字计数到一半乱码成 ?，主播头后展开空榜和候选。全片强调色只有一族暖金。

来源：风格 `tierlist-koubo`，样片《用代码做视频的 5 个开源工具，从夯到拉》v2.1（2026-11-29，横屏 35.0 s，独立复检十项全部 ≥7）。引擎从样片的逐帧代码改成"内容进 content.json、风格留在代码"；示例只用 ffmpeg 生成的占位素材，全部标"示意"。

## 2. 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 空壳页面，加载 `main.js`；内容用 `?content=<路径>` 指定 |
| `main.js` | 引擎。顶部是风格常量；`window.renderAt(t)` 只由 t 决定画面（async，要 await） |
| `render.mjs` | 本地服务器 + 无头 Chrome 逐帧截图 → ffmpeg；`prep` 把视频切成帧序列 |
| `package.json` | 依赖 `puppeteer-core` 23.11.1（样片用的版本），不带 node_modules |
| `example/content.json` | 26 s 演示：钩子 + 4 章（截图证据、录屏证据、直接落格、唯一的夯）+ 汇总 + 收尾大字 |
| `example/make_placeholders.py` | 用 ffmpeg lavfi 生成占位截图、占位滚动录屏、测试用主播视频 |

运行时会生成（都别提交）：`node_modules/`、`<content 目录>/media/`、`.cache/frames/`、`out/`。

## 3. 开始一部新片

1. 把整个模板文件夹复制到镜头或工程目录（例如 `工程/mg/tier/`）。content.json 和素材都要放在这个文件夹里面（服务器根就是模板目录）。
2. `npm install`（Windows 用 `npm.cmd install`）。需要本机有 Chrome / Edge（找不到就设 `CHROME_PATH`）和 ffmpeg。
3. 先跑示例确认环境：
   ```
   python example/make_placeholders.py
   node render.mjs prep
   node render.mjs still 1,9.3,22.6
   ```
4. 复制 `example/content.json` 成新片的 content（如 `film/content.json`），改这些字段：
   - `meta`：`duration`、`fps`、`width`/`height`（保持 1920×1080）。
   - `presenter`：`video` 真人口播视频（相对 content.json；`in` 是它对齐口播 0 秒的入点）；`position` 是 object-position；`pip_crop` = `[x, y, 边长]`，画面坐标里裁进左下圆的一块方区（默认 `[604,80,712]`，脸在画面中上部）；`cutout`（可选）是同一条口播的抠像版（带透明通道的 mov png / ProRes 4444 / webm vp9），只在钩子空榜展开那几秒压在面板前，没有就让面板压在主播上。`video` 为 `null` 或文件不在时，自动画"主播位 · 示意"剪影；真人素材把 `placeholder` 设 `false` 就不挂示意标签。
   - `media`：证据素材槽，键是槽名。`path`、`kind`（`real_screenshot` / `screen_recording` / `real_footage`）、`badge`（右上出处角标全文：截图写"来源：发布方 · 页面 · 截取日期"，录屏写"录屏：… · 无头浏览器 · N 倍速"）、`size`（原图 / 原视频像素宽高，红框坐标按它换算）、`redbox`（`[x,y,w,h]` 原像素，圈关键那一句）、`redbox_at`（红框出现时刻，卡在说到它的词前 0.1 s）、`mag: false` 可关掉放大小卡、`offset_y`（截图往上让多少原像素）。录屏 / 视频再加 `play`：`{start, from, speed}`（从哪个时刻、从第几帧、几倍速放）和 `redbox_dy`：`[[播放秒数, 位移px], …]`（页面滚动时红框跟着走，成片像素，线性插值）。
   - `phrases`：口播句。每句 `id`、`t0`、`t1`、`subs`（字幕条：`text` + `t0`，一句拆 1–2 条，16 字以内）、`words`（逐词时间）。
   - `board`：`title`（两段：白字 + 金字，如 `["代码做视频 ", "从夯到拉"]`）、`subtitle`（排名依据：指标 · 截取日期 · 一档一个 · 档名玩梗不评好坏）、可选 `tiers`（五档名字，默认 夯 / 顶级 / 人上人 / NPC / 拉完了）。
   - `items`：上榜条目 `{name, stat, tier(0–4), land, highlight_at}`。`land` 是落定时刻（卡在说档名的词上 +0.05 s）；`tier: 0` 的条目自动走"唯一的夯"缩进 + 刷金；`highlight_at` 是汇总时点亮它的时刻（点名那个词）。
   - `shots`：底层镜头表，按时间排。`type` 为 `presenter` / `card`（加 `card: ["第 1 个", "章节名"]`）/ `evidence`（加 `media`）/ `board`（汇总那个加 `"enter": true, "summary": true`）；`at` 是开始叠化的时刻；`din_frames` 可覆盖叠化帧数（6–10）。常用写法：报幕卡比报幕词早 0.3–0.4 s，证据在卡后 19 帧，落格镜头比档名词早约 0.45 s。
   - `capsule`：章节胶囊 `{on, off, g, w, dots, shrink, swap}`。`g` 是金色小胶囊里的字（"第1个"），`w` 是章节名，`dots` 进度点（● 讲过、◉ 当前、○ 没讲）；`on` 通常是证据镜头叠化完成 `{"shot": i, "edge": "in"}`；`shrink` 是直接换字前缩回，`swap` 是直接长出新字。
   - `labels`：左上标签列 `{text, icon, kind, row, on, off}`。`kind`：`cream`（要点）/ `gold`（数字、结论）/ `red`（否定、观点）；`icon`：star / code / cal / fire / warn / lock / coin / chart；`on` 比关键词早 0.3 s；换话题整列清空再从 `row: 0` 排。
   - `bigs`：大字（只在钩子和片尾用）`{x, y, mode, parts, underline_at, off}`。`mode: "char"` 逐字砸入（钩子），`"pop"` 整组 1.5 倍缩到位（片尾）；`parts` 每段 `{text, gold, at}`，关键词 `gold: true`。
   - `hook`：钩子。`end`（钩子面板收掉的时刻，通常第一张报幕卡前 0.15 s）、`off`（缩略卡和第一组大字淡出）、`panel_at`（空榜展开，卡在"从夯到拉"）、`candidates_title` / `candidates`（右栏候选）、`thumbs`（`media` 截图槽列表、`crop` = `[x, y, 宽]` 原像素、`at`、`badge`）、`capsule`（`in`、`flip` 翻面时刻、`date`：`{small, unit, to, cells}`、`count`：`{small, prefix, target}`——数到约 70% 就乱码，画面上不出现答案）、`labels`、`white_flash`。
   - `audio.track`（可选）：配好的混音 wav，`video` 模式会一起封装。
5. **替换素材槽**：截图建议用 1024 宽视口、2.5 倍像素比截原页（字够大），同时记下要红框的元素矩形写进 `redbox`；录屏用无头浏览器真实滚轮事件逐帧截，再合成 mp4。换完视频槽跑 `node render.mjs prep --content film/content.json`（已切过的加 `--force`）。缺文件的槽会画"示意 · 素材缺失"条纹页，不会停下。
6. **对口播时间**：`phrases` 的时间来自口播转写。
   - 用序幕剪好的口播：`cue_chars.json` 的逐字时间按句、按字幕条合成 `t0/t1/subs/words`；个别时刻也能用 `python scripts/cue.py --edit <edit目录> seconds '{"cue":"…","section":"…"}'` 算成秒数直接写。
   - 用 Edge TTS 替身：每个 WordBoundary 是一个词，`t0 = offset/1e7`、`t1 = (offset+duration)/1e7`，再加上这句在整条配音里的起点（去掉句首静音的量要减掉）。词的切法以 WordBoundary 为准（"从夯""拉排"这种粘连也照写）。
   - 所有时刻都写时间引用，改稿重配音后只换 `phrases`：`12.3` 绝对秒数；`{"p":"p04"}` 句首；`{"p":"p04","sub":1}` 第 2 条字幕；`{"p":"p04","w":"人上人","n":1}` 某词起点（`"edge":"end"` 取词尾）；`{"p":"p11","edge":"end"}` 句尾；`{"shot":2}` 第 3 个镜头开始叠化、`{"shot":2,"edge":"in"}` 叠化完成；都可加 `"offset"`（秒）或 `"frames"`。
7. **渲染**（`--content` 默认 `example/content.json`，输出在 content 目录的 `out/`）：
   ```
   node render.mjs prep  --content film/content.json              # 视频槽 → 帧序列（主播视频、抠像也在这里切）
   node render.mjs still 1,9.3,22.6 --content film/content.json   # 单帧 PNG → film/out/stills/
   node render.mjs video 6 11 --content film/content.json         # 只渲一段（秒）→ film/out/video_30_6-11.mp4
   node render.mjs video --content film/content.json              # 整片；有 audio.track 就一起封装
   node render.mjs sheet 1 --content film/content.json            # 每秒一帧的检查拼图
   node render.mjs check --content film/content.json --at 12.3    # 确定性检查（同帧两次 + 乱序，比 SHA256）
   ```

## 4. 风格参数在代码哪里（`main.js` 顶部）

| style.json 字段 | main.js 常量 |
|---|---|
| `spec.palette`、`brief.material` | `PALETTE`（梯队五色 `tiers`、暖金 `gold` / 胶囊金 / 画中画金圈、胶囊底、榜行底、黑场卡底、标签米白 / 红、红框 `redbox`、大字两色 + 硬投影） |
| `spec.fonts` | `FONT` |
| `brief.scene` ③ 梯队榜几何 | `BOARD`（x 544、宽 1001、首行 y 287、行高 114、行间 13、色块宽 169）、`TIER_NAMES` |
| `signature_moves[0]` 落格 | `DROP`（2 帧淡入、9 帧下落 71 px、幂 2.2 急停） |
| `signature_moves[1]` 唯一的夯 | `HANG`（1.35 倍、6 帧缩进、整行刷金衰减） |
| `signature_moves[2]` 汇总榜 | `SUMMARY`（错帧 0/0/2/5/7、滑入 86 px 4 帧、点亮 1.1→1 倍 5 帧） |
| `signature_moves[3]` 黑场报幕卡 | `CARD`（标题 y 455、119 px、下划线、残影 6 帧）、`DISSOLVE.card` 5 帧 |
| `brief.motion` 换版式叠化 | `DISSOLVE`（主播 8、卡 5、证据 10、榜 8 帧） |
| `signature_moves[5]`、`broll` 画中画 | `PIP`（圆心 268,720、直径 356、金边 6、晚 3 帧、4 帧浮出、接主播淡 10 / 接卡淡 5） |
| `signature_moves[5]` 证据与红框 | `EVIDENCE`（推近 1.1 倍 10 帧、红框 2 帧淡入、2.4 倍放大小卡、底部压暗 380 px） |
| `signature_moves[4]` 章节胶囊 | `CAPSULE`（9 帧长出、6 帧缩回） |
| `signature_moves[6]` 标签列 | `LABEL`（高 58、行距 78、3 帧淡入 + 34 px 6 帧右滑） |
| `captions.emphasis` 大字 | `BIG`（162 px、硬投影、逐字 4 帧错 2 帧、整组 1.5 倍 5 帧） |
| `signature_moves[7]`、`content.warmup` 钩子 | `HOOK`（白场 11 帧、胶囊弹簧关键帧、空榜 15 帧展开、候选每 11 帧、计数 34 帧走 20 帧、乱码 10 帧） |
| `captions.running` | `CAPTION`（y 938、52 px 800、7 px 近黑描边、句尾最多留 0.5 s） |

## 5. 改动边界

**可以按新内容调**：所有文字（字幕、胶囊、标签、报幕卡、榜单标题与依据、条目名与数字、大字、角标）；章数（3–6 章都行，每章"报幕卡 → 主播 + 标签 → 证据 → 落格"）；条目数和落在哪档（一档可以空着）；证据用截图还是录屏；片长；钩子里数什么数。

**风格本身，别动**：五档颜色和顺序、唯一强调色暖金、榜单和画中画的位置大小、所有帧数（落格 9 帧不回弹、叠化 6–10 帧匀速、报幕卡 5 帧）、正文零过冲（只有钩子日期胶囊弹一下）。禁用：镜头推拉 / 重音推近、3D 相机、透视浮窗、截图加圆角或倾斜、划像 / 故障 / 白闪 / 光扫转场、渐变霓虹、第二种强调色、画中画换位置、标签放右侧、字幕关键词变色、素材库空镜、AI 生成或代码画的假截图当证据。

**样片踩过的坑**：
1. 钩子不能剧透：计数只走到约 70% 就乱码，画面上从不出现最终数字；缩略卡裁简介区，别带出答案。
2. 手机上读不出星数 / 数字：截图入场只小幅推近（1.1 倍，叠化完成后、不卡重音），读数靠红框下的 2.4 倍放大小卡（同一张真实截图裁出来，不是重画）；白底截图底部压暗 380 px，字幕加 7 px 近黑描边。
3. 夯落格刷金后马上切走会看不清：夯落定后榜单至少停 0.9 s 再叠进证据；汇总前主播至少回来 0.5 s。
4. 多份示意剪影 SVG 共用渐变 id 会画不出来（代码里已每份换 id）。
5. 每张截图 / 录屏右上都要有出处角标，排名依据写在榜单副标题，主观评价用红底"观点"标签。

## 6. 依赖与已知限制

- 依赖：Node 18+、`puppeteer-core` 23.11.1、本机 Chrome 或 Edge、ffmpeg、Python 3（只跑占位脚本）。
- 字体：按名字引用。装免费的 **Noto Sans SC**（思源黑体，可变字体版即可，要有 500–900 字重）；没装会退到微软雅黑，字宽变了胶囊和标签宽度会跟着变。也可以在 content.json 写 `"fonts": {"sans": "fonts/xx.ttf"}`（相对 content.json）临时加载。
- 渲染关了 GPU（软件光栅）保证逐帧确定：同一 t 两次、乱序、跨进程 PNG 完全一致（样片原来开 GPU，乱序帧有 3/255 的抗锯齿差）。
- 视频必须先 `prep` 切成帧序列（`<video>` 在浏览器里不能逐帧确定）；主播视频按整片时长切，30 s 约 900 张 JPG，抠像版切 PNG 更占空间。
- 红框放大小卡固定在红框右下方；红框太靠右下角时小卡会出画，换截图让位（`offset_y`）或关掉 `mag`。
- 示意剪影只按 `words` 时间上下轻动，不读音频。
- 样片里录屏的"先停、几倍速滚、再 1 倍速"分段播放，模板简化成一段 `play`（起点、起始帧、倍速）；要分段就把录屏先剪好再放进来。
- 名片关注按钮、"纯干货"贴纸、圆形图标时间线这几个参考片里的低频元素样片没做，模板也没有。
- 声音（BGM 约 107 BPM 垫底、说话时压低 3 dB、落格 / 红框音效）不在模板里：用序幕的声音流程做好 wav，填 `audio.track`。

## 渲染模式（2026-11-30 起）

默认开 GPU，快，日常预览、样片、整条成片都用它。GPU 下同一帧乱序渲染可能差 1–3 个亮度级，肉眼看不出。需要逐字节一致时切软件光栅：设环境变量 `RENDER_STRICT=1`、加 `--strict`，或跑 `check`（自动切）。分段渲染再拼接、出成片前的确定性验证用这个模式。上文提到的 `--gpu` / `RENDER_GPU` 开关仍然兼容，已不必再加。
