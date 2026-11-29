# 模板：竖屏主播 B-roll 快切（vertical-anchor-broll）

## 1. 做出什么样的画面

竖屏 1080×1920 的真人口播 + 真实素材快切。两种固定版式 0 帧硬切互换：**主播位**（人物画面只占上 83%，下面纯黑条 + 浅灰亮线 + 米色台标胶囊），**B-roll 位**（近黑底上，竖素材 / 截图放羽化圆角窗，横素材放整宽横带、上下垫同一素材的放大模糊压暗底，主播缩成右上实时圆形头像）。字幕是白色粗黑体，两种版式同一位置，按意群整屏硬切。只在数字、原话、换章时出特殊版式：压暗数据卡（金色大数字 12 帧计数）、引语逐字阶梯、竖排概念标签、收尾撤黑条叠化 + 书法大字 + 渐黑。

来源：风格 `vertical-anchor-broll`，样片《AI 到底有多费电？》v2.1（2026-11-29，竖屏 32.1 s，独立复检十项全部 ≥7）。引擎从样片的逐帧代码改成"内容进 content.json、风格留在代码"；示例只用 ffmpeg 生成的占位素材，全部标"示意"。

## 2. 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 空壳页面，加载 `main.js`；内容用 `?content=<路径>` 指定 |
| `main.js` | 引擎。顶部是风格常量；`window.renderAt(t)` 只由 t 决定画面（async，要 await） |
| `render.mjs` | 本地服务器 + 无头 Chrome 逐帧截图 → ffmpeg；`prep` 把视频切成帧序列 |
| `package.json` | 依赖 `puppeteer-core` 23.11.1（样片用的版本），不带 node_modules |
| `example/content.json` | 21 s 演示内容：9 句口播、13 个镜头，覆盖全部版式 |
| `example/make_placeholders.py` | 用 ffmpeg lavfi 生成占位素材到 `example/media/` |

运行时会生成（都别提交）：`node_modules/`、`<content 目录>/media/`、`.cache/frames/`、`out/`。

## 3. 开始一部新片

1. 把整个模板文件夹复制到镜头或工程目录（例如 `工程/mg/vab/`）。content.json 和素材都要放在这个文件夹里面（服务器根就是模板目录）。
2. `npm install`（Windows 用 `npm.cmd install`）。需要本机有 Chrome / Edge（找不到就设 `CHROME_PATH`）和 ffmpeg。
3. 先跑一遍示例确认环境：
   ```
   python example/make_placeholders.py
   node render.mjs prep
   node render.mjs still 0.5,8.5,20
   ```
4. 复制 `example/content.json` 成新片的 content（如 `film/content.json`），改这些字段：
   - `meta`：`duration`（秒，最后 7 帧会渐黑）、`fps`、`width`/`height`（保持 1080×1920）。
   - `logo`：台标胶囊上的字（4–6 个字）。
   - `presenter`：`video` 填真人口播视频（相对 content.json），`in` 是它对齐口播 0 秒的入点；`position` 是 object-position（人物居中、眼睛约在全高 37%）；`pip_crop` = `[x, y, 边长]`，是主播位坐标里裁进圆形头像的一块方区（默认脸部 `[280,460,520]`）。`video` 为 `null` 或文件不在时，自动画"主播位 · 示意"剪影；`label`/`note` 是示意标签上的字；真人素材把 `placeholder` 设 `false` 就不挂标签。
   - `media`：素材槽表，键是槽名。每槽 `path`、`kind`（`real_screenshot` / `real_footage` / `screen_recording`）、`badge`（出处行全文，如"来源 · 发布方 · 日期""画面 · 作者 / 平台 · 许可 · 已裁切"；示意素材以"示意"开头）。视频槽加 `in`、`dur`（切哪一段）。截图槽加 `size`（原图像素宽高）和 `highlights`（荧光笔：一组一组的矩形 `[x,y,w,h]`，原图像素，一行一个矩形）。
   - `phrases`：口播句。每句 `id`、`t0`、`t1`、`subs`（字幕条：`text` + `t0`，2–14 字一条、按意群碎切）、`words`（逐词时间，锚点和示意剪影的口型都用它）。
   - `shots`：镜头表，按时间排。每个镜头 `at`（起点，见下面的时间引用）和 `kind`：
     - `anchor`：主播位。`zoom` 为 `1` 或 `"tight"`（1.20 倍跳切）；`slow_push`（如 `0.01` = 1%/s，只给收尾那块）；开场块可带 `insert`：`{media, tag, in_at, tag_at}`（叠卡飞入 + 红签）。
     - `broll`：B-roll 位。`layout` 为 `"band"`（横带，横素材）或 `"window"`（圆角窗，竖素材 / 截图）；`media` 槽名；`from`（从素材第几秒放）；截图镜头加 `highlight`（用第几组荧光笔）、`offset_y`（横带里往上让多少原图像素）或 `focus_y`（窗里把第一行荧光句放在窗内 y 多少，默认 600）；`push`（慢推，`0.006` = 0.6%/s）；数字镜头加 `card`：`{title, en, from, to, decimals, unit, sub, source, badge, at}`。
     - `quote`：引语版式。`media`（说话人照片，人放画面左半），`lines`（逐字打出的行，每行 3–4 字），`type_at`（开始打字的时刻，挂在说原话那条字幕上），`en`（原文小字，`\n` 换行），`source2`（第二行出处，如"原话 · 发布方 日期"）。
     - `end`：收尾。`media`（满屏象征画面），`big`（两个书法大字，对角压画面）；通常 `"at": {"p": 最后一句, "edge": "end", "offset": 0.05}, "lead": false`。
   - `chapter_label`：竖排概念标签 `{text, en, from}`，从 `from` 起挂在没有数据卡的横带镜头左上。
   - `audio.track`（可选）：配好的混音 wav，`video` 模式会一起封装。
5. **替换素材槽**：把文件放进 content 目录（如 `film/media/`），改槽的 `path`、`badge`；视频槽改完跑 `node render.mjs prep --content film/content.json`（已切过的要加 `--force`）。缺文件的槽会画"示意 · 素材缺失"条纹块，不会报错停下。
6. **对口播时间**：`phrases` 的时间来自口播转写。
   - 用序幕剪好的口播：`cue_chars.json` 里的逐字时间按句、按字幕条合成 `t0/t1/subs/words`；个别时刻也可以直接用 `python scripts/cue.py --edit <edit目录> seconds '{"cue":"…","section":"…"}'` 算出秒数写进 `at`。
   - 用 Edge TTS 替身：`edge_tts.Communicate(..., boundary="WordBoundary")` 的每个 WordBoundary 是一个词，`t0 = offset/1e7`、`t1 = (offset+duration)/1e7`，再加上这句在整条配音里的起点（去掉句首静音的量要减掉）。
   - 镜头 `at` 写时间引用而不是死秒数，改稿重配音后只换 `phrases` 就行：
     - `12.3` 绝对秒数；`{"p":"s04"}` 句首；`{"p":"s04","sub":1}` 第 2 条字幕起点；`{"p":"s04","w":"人上人","n":1}` 某词起点（`"edge":"end"` 取词尾）；`{"p":"s10","edge":"end"}` 句尾；`{"shot":3}` 第 4 个镜头起点；都可加 `"offset"`（秒）或 `"frames"`。
     - 挂在句子 / 词上的镜头起点会自动提前 2 帧（切点比字幕早 2 帧），不要的话加 `"lead": false`。
7. **渲染**（`--content` 默认 `example/content.json`，输出在 content 目录的 `out/`）：
   ```
   node render.mjs prep  --content film/content.json              # 视频槽 → 帧序列（主播视频也在这里切）
   node render.mjs still 0.5,9.2,31 --content film/content.json   # 单帧 PNG → film/out/stills/
   node render.mjs video 3.6 15.1 --content film/content.json     # 只渲一段（秒）→ film/out/video_30_3.6-15.1.mp4
   node render.mjs video --content film/content.json              # 整片；有 audio.track 就一起封装
   node render.mjs sheet 1 --content film/content.json            # 每秒一帧的检查拼图
   node render.mjs check --content film/content.json --at 11.3    # 确定性检查（同帧两次 + 乱序，比 SHA256）
   ```

## 4. 风格参数在代码哪里（`main.js` 顶部）

| style.json 字段 | main.js 常量 |
|---|---|
| `spec.palette`、`brief.material` | `PALETTE`（暗底 `bed`、金数字 `gold`、红绿判断色、竖排标签色、台标、亮线、书法字渐变、荧光笔） |
| `spec.fonts` | `FONT_SANS`、`FONT_SERIF` |
| `signature_moves[0]` 双态版式、`presenter.punch_in` | `ANCHOR`（主播位高 1586、亮线、台标胶囊、`jumpZoom` 1.20、`slowPush`） |
| `signature_moves[0]`、`broll.size.pip_circle_d`、`broll.position.pip_center` | `PIP`（d 281、圆心 870,403、白边 4、暗晕） |
| `signature_moves[1]`、`broll.size.t0_window`、`broll.radius` | `WINDOW`（941×1313 @ 70,234、圆角 140、羽化、荧光句落点 `focusY`、白底截图下部暗渐变 `shadeTop`） |
| `signature_moves[1]`、`broll.size.t3_band` | `BAND`（y 452、高 848、垫底模糊 30 / 亮度 0.32） |
| `captions.running` | `CAPTION`（y 1336、64 px 800、右下软投影、提前 1 帧、句尾留 0.12 s） |
| `signature_moves[2]` 切点绑字幕换屏 | `CUT.leadFrames`（2 帧） |
| `content.warmup` 开场叠卡 | `INSERT`（7 帧飞入、倾角 −2°、红签色） |
| `signature_moves[4]`、`graphics.numbers` | `DATA_CARD`（压暗 6 帧到 43%、计数 12 帧幂 1.7、标题晚 3 帧、出处晚 5 帧） |
| `signature_moves[5]` 引语 | `QUOTE`（3.5 帧一字、阶梯缩进 30） |
| `signature_moves[7]` 竖排标签 | `CHAPTER`（6 帧模糊淡入） |
| `content.ending`、`signature_moves[6]` 书法字 | `ENDING`（叠化 7 帧、渐黑 7 帧、大字 560 / 470） |
| `content.attribution` | `SOURCE_LINE`（y 1456、28 px、两侧细线） |
| 截图荧光笔（`content.segments` 正文） | `HIGHLIGHT`（每行 10 帧 S 形） |

## 5. 改动边界

**可以按新内容调**：所有文字（字幕、台标、数据卡、引语、竖排标签、书法大字、出处行）；素材槽和镜头表（B 块 4–8 个镜头、主播块与 B 块交替）；句子和段落数；片长；截图的荧光句和让位量；数据卡的数字、小数位、单位。

**风格本身，别动**：色板、字体、版式几何（主播位 1586、窗 941×1313、横带 848、头像 d 281）、所有帧数（硬切 0 帧、跳切 1.20、数字 12 帧、引语 3–4 帧一字、叠化 7 帧、渐黑 7 帧）、切点提前 2 帧的规则。禁用：弹簧 / 过冲、缩放 / 滑动转场、字幕逐字高亮 / 底框 / 描边、关键词变色、B-roll 描边投影、主播抠像、头像入场动画、整屏章节卡、片尾关注号召、柱 / 线 / 环图、3D 相机。

**样片踩过的坑**：
1. 头像和竖排标签会压住证据文字：截图在窗里只按窗宽完整显示、不放大切字；用 `focus_y` 把荧光句放到窗内 y≈600（头像下方），横带截图用 `offset_y` 让出页头标志，数据卡放在头像下面（`DATA_CARD.top` 532）。
2. 白底网页截图会吃掉白字幕：窗里的截图自动在下部加暗渐变（`WINDOW.shadeTop`），这不是字幕底框，别删。
3. 结尾渐黑被截断：封装时不要 `-shortest` + 视频流复制（会在关键帧处截掉尾帧）；`render.mjs video` 已按视频帧数定长、音轨 `apad` 补静音。
4. 示意剪影和"拿 A 素材讲 B"都要标"示意"：开场红签别把素材说成它不是的东西；CC BY 素材裁切 / 调亮要在出处行写"已裁切 / 调亮"。

## 6. 依赖与已知限制

- 依赖：Node 18+、`puppeteer-core` 23.11.1、本机 Chrome 或 Edge、ffmpeg（≥5.0，占位脚本用到 `gradients` 源）、Python 3（只跑占位脚本）。
- 字体：按名字引用。装免费的 **Noto Sans SC**（思源黑体）和 **Noto Serif SC**（思源宋体），可变字体版即可；没装会退到微软雅黑 / 宋体，字重和字形会变。也可以在 content.json 写 `"fonts": {"sans": "fonts/xx.ttf", "serif": "fonts/yy.ttf"}`（相对 content.json）临时加载字体文件。书法大字和竖排标签原样片用思源宋体代替书法体，正式用时可换可商用书法字体（改 `FONT_SERIF`）。
- 渲染关了 GPU（软件光栅）保证逐帧确定：同一 t 两次、乱序、跨进程 PNG 完全一致；代价是模糊滤镜多的帧慢一些（约 10–15 帧/秒）。
- 视频必须先 `prep` 切成 JPG 帧序列（浏览器里 `<video>` 不能逐帧确定）；主播视频按整片时长切，30 s 竖屏约 900 张 JPG。
- 示意剪影的"口型"声纹条跟 `words` 时间走，不读音频。
- 判断卡（红绿）、竖排大数字、蓝底工具卡、无口播章节开场包装这几个低频版式样片没做，模板也没有；要用时照 style.json 的描述在 `main.js` 里加一个 `kind`。
- 声音（BGM、音效、混音）不在模板里：用序幕的声音流程做好 wav，填 `audio.track`。

## 渲染模式（2026-11-30 起）

默认开 GPU，快，日常预览、样片、整条成片都用它。GPU 下同一帧乱序渲染可能差 1–3 个亮度级，肉眼看不出。需要逐字节一致时切软件光栅：设环境变量 `RENDER_STRICT=1`、加 `--strict`，或跑 `check`（自动切）。分段渲染再拼接、出成片前的确定性验证用这个模式。上文提到的 `--gpu` / `RENDER_GPU` 开关仍然兼容，已不必再加。
