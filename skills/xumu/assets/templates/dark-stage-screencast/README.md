# 模板：暗场聚光录屏教程（dark-stage-screencast）

## 1. 做出什么样的画面

横屏 1920×1080 / 30 fps。近黑暗台（#050505）中上方一团暖褐聚光，真实网页截图和录屏做成圆角卡片斜浮在台上；讲到哪儿就把卡片**先裁成那一块面板再推近**，橙色虚线框 7 帧顺时针描出来点按钮，实心橙条 16 帧匀速刷住关键行；每个编号步骤前一张"橙条数 = 段号"的章节卡逐字出标题；钩子用白卡堆叠 + 推一张到面前；关键数字是圆润橙色大数字（发光计数 + 单位弹出带一次暖光闪）；进实操用"桌面照片里的笔记本推进屏幕"；收尾 3D 轮播 + 13 帧老电视关机。全片只有一种强调色 #F88000。字幕是底部白色粗宋，无底框。

来源：风格 `dark-stage-screencast`，样片《Windows 11 截图工具自带录屏：三步上手》v3（2026-11-30，横屏 34 秒，独立复检第 3 轮十项都 ≥ 7）。`main.js` / `index.html` / `render.mjs` 就是样片代码，只把内容抽进了 `example/content.json`。

## 2. 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 页面骨架（舞台、聚光、来源条和它的渐变暗底、字幕、暖光闪、关机层、两个 SVG 滤镜） |
| `main.js` | 引擎：顶部"风格常量"；中间 6 种镜头（`pile` `card` `number` `chapter` `desk` `row`）；`window.renderAt(t)` 是 t 的纯函数，可乱序调用；`?mask=1` 出真实素材遮罩 |
| `render.mjs` | 本地静态服务器 + 无头 Chrome 逐帧截图，管道给 ffmpeg；`MASK=1` 环境变量渲遮罩帧 |
| `package.json` | 只依赖 `puppeteer-core@23.11.1`，不带 node_modules |
| `example/content.json` | 示例内容：13 个镜头，约 34 秒，全部用占位素材 |
| `example/cue_chars.json` | 示例口播的逐字时间（Edge TTS WordBoundary 拆成字），锚点 `"@关键词"` 都在这里查 |
| `example/make_placeholders.py` | 用 ffmpeg lavfi 现场生成占位截图、桌面照、滚动录屏（不下载） |

## 3. 开始一部新片

1. 把整个文件夹复制到工程目录，例如 `edit/mg/screencast/`；`npm install`（Node 18+、ffmpeg 在 PATH、本机有 Chrome，或设 `CHROME_PATH`）。
2. 先看示例：`python example/make_placeholders.py`，再 `node render.mjs stills 1,8,12,15,20,26`。
3. **采素材**（开工那条消息里一次同意）：官方页面截图（无头浏览器截 1600×1000 起，记 URL 和截取日期）；网页录屏可以用无头浏览器打开真实页面、按缓动滚动逐帧截图再给 ffmpeg（停点用页面里的文字定位，滚动计划存一份 json，停点处的像素坐标量一次就能复用）；本机软件录屏按窗口录。一张暗调 CC0 桌面照（Commons imageinfo 查许可，照片里的商标糊掉）。
4. **配音**：逐句合成并记逐字时间，写成 `{chars:[{ch,t0,t1,line}], lines:[{text,t0,t1}]}`；每两步之间留 1.2–1.8 秒给章节卡。
5. 新建 `content.json`（素材路径相对它），字段：

| 字段 | 说明 |
|---|---|
| `width` `height` `fps` `duration` | 输出尺寸、帧率、总长；设计画布固定 1920×1080 |
| `cue_file` | 逐字时间文件；所有时间字段都可写 `"@关键词"`、`"@关键词#2"`、`"@关键词+0.2"`、`"@关键词>end-0.1"`（词尾） |
| `audio` | 可选：混好的音轨，`video` 模式一起封进去 |
| `tv_off` | 片尾关机开始时间（13 帧：波纹 5、色散 2、白 2、收线 4） |
| `materials` | `{id: {path, kind}}`，`kind` 写 `real_screenshot` / `real_footage` / `screen_recording`（遮罩只把这三种算真实素材；`placeholder: true` 的不算） |
| `scenes[]` | 按出场顺序；每个都有 `kind` `t0` `t1`，`source` 是左上来源条（HTML，`<b>来源</b>发布方 · 日期`） |

六种镜头：

| kind | 字段 |
|---|---|
| `pile` 卡片堆叠 | `cards:[{mat, at, x, y, rot, w, bars?}]`（每 8 帧一张，`w` 是占画宽）；`focus:{mat, at, w, ry, rx, handoff}` 把一张推到面前，`handoff` 之后交给下一个 `card` 镜头 |
| `card` 素材卡 | `mat`、`w`（入场占画宽，建议 0.56–0.64）、`tilt`（5–10°）、`enter: "cut"`（接 pile 时）、`push_t0`；视频用 `vmap:{t0, v0, rate, vmax}`；`zooms:[{at, dur, crop:[x0,y0,x1,y1], w}]` 裁成面板推近；`boxes:[{rect, at, until?, pad?}]` 虚线框；`bars:[{rect, at, until?}]` 橙条（坐标都是素材原图像素） |
| `number` 大数字 | `at`（开始计数）、`from` `to`、`unit`、`size` `unit_size`、`frames`（默认 10） |
| `chapter` 章节卡 | `n`（橙条道数 = 段号）、`title`（4–6 字）、`bg:{mat, vt, w, dim}`（下一镜素材糊底） |
| `desk` 桌面推进屏幕 | `photo`、`quad`（照片里屏幕四角：左上、右上、右下、左下）、`screen:{mat, v0, rate}`、`end_scale`（约 2.3，别推到屏幕满屏）、`hold`、`photo_dim`（0.6） |
| `row` 收尾轮播 | `cards:[{mat, vt?}]`、`slide`（秒） |

6. 渲染：

```bash
node render.mjs --content my/content.json stills 1,5.5,10     # 关键帧 → out/stills/
node render.mjs --content my/content.json video                # 整片 → out/video.mp4
node render.mjs --content my/content.json check                # 确定性检查（自动切软件光栅）
MASK=1 node render.mjs --content my/content.json stills <每 2 帧一个时间>   # 遮罩帧：白 = 真实素材，量占比
```

## 4. 风格参数在代码哪里

`main.js` 顶部"风格常量"，按 style.json 字段分组：

| style.json 字段 | main.js / index.html |
|---|---|
| `spec.palette` | `PAL`；`index.html` 的 `#spot`（聚光径向渐变）、`#stage` 底色、`.chap .barsn i`、`.card .bars div` |
| `spec.fonts`、`spec.captions` | `index.html` 的 `#caption`（Noto Serif SC 900，50 px，底部 y≈1007–1069）、`.chap .title`（Noto Sans SC 900，66 px）、`.num`（Baloo 2 800） |
| 卡片入出、慢推、倾斜（signature 2–3） | `CARD`（入 11 帧、出 6 帧、入场模糊 14 px、倾斜 7°、慢推 1.5%/s）；`.layer` 的 `perspective` |
| 虚线框（signature 4） | `BOX`（7 帧、线宽 4.5、虚线 15/9、圆角 12、外扩 10） |
| 实心橙条（signature 5） | `BAR`（16 帧） |
| 卡片堆叠（signature 8） | `PILE`（12 帧一张、每 8 帧、起始多转 −30°） |
| 大数字（signature 9） | `NUM`（计数 10 帧、单位 2 帧、暖光闪 6 帧、退场 6 帧）；发光在 `.numwrap` 的 drop-shadow |
| 章节卡（signature 7） | `CHAP`（背景 5 帧糊沉、橙条 3 帧、竖线晚 2 帧、标题再晚 3 帧、1.8 帧/字、出场 4 帧拖影） |
| 片尾关机 | `TV` |

## 5. 改动边界

**可以按新内容调：** 所有文字、素材、镜头数量和顺序、每个镜头的时间、裁切区域、框和条的位置、片长、来源条文字。

**风格本身，别动：** 只有一种强调色 #F88000；暗台和暖褐聚光；帧数和缓动；字幕样式；章节卡"橙条数 = 段号"。换品牌色时只换 `PAL.orange` 和 index.html 里同色的几处。

**踩过的坑（样片三轮复检）：**
1. `perspective` 必须写在卡片的**直接父层**（`.layer`）上。写在祖父层 `#world` 上时所有 rotateX/Y 都静默失效，倾斜和 3D 轮播全是平的。
2. 浅色网页推特写，**先裁后推**：裁切在前 60% 完成、放大从 35% 才开始。先整页放大再裁会出现 60–80% 的整屏白（风格禁止项）。卡片入场宽度 0.56–0.64，别用 0.86 以上。
3. 来源条底下的暗底要用径向渐变，不要硬边矩形（亮画面上会露出竖直硬边）。
4. 章节卡背景是下一镜糊掉的素材，亮度压到 0.1（白网页 × 0.1 ≈ #191919），否则是一整块灰板。
5. 逐位滚动的数字发光不能用 `text-shadow`（会被每位的 overflow 切成方框），用外层 `drop-shadow`。
6. 同一画面最多一个框或一条：后一个出现时用 `until` 收掉前一个。
7. 桌面推进别推到屏幕填满（白网页会整屏白），推到约 2.3 倍后硬切章节卡。
8. 视频素材每帧都重新 seek，确定性才成立；GPU 下乱序渲染可能差 1–3 个亮度级，验证用 `check`。

## 6. 依赖与已知限制

- Node 18+、ffmpeg、Google Chrome（或 Edge）。
- 字体按家族名引用，不打包：Noto Sans SC、Noto Serif SC（思源黑体 / 宋体，OFL）。数字用 **Baloo 2**（OFL，Google Fonts），装到系统或放进 `fonts/Baloo2-wght.ttf`；都没有时回退到无衬线，数字会变方。
- 只出画面（`audio` 可封入已混好的音轨）；配音、垫乐、音效按序幕的混音流程另做（参考：人声 −16、垫乐比人声低约 13 LU、音效 12–18 个/分只配大事件，整体 −14 LUFS）。
- 已知没做好（复检第 3 轮可选项）：框 / 条在卡片还在放大时就开始描；章节卡糊底入场前 4–5 帧偏灰；卡片入场是"先缩后放"；风格里的"数字缩成主播旁浮卡""灯光逐张扫过钉着的卡""封面流 + 标签"还没有对应镜头。
- 示例里的占位只为看版式，换真实素材时 `rect` / `crop` 要按真素材重新量。
