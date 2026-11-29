# 模板：暗场辉光一镜到底（`glow-oneshot-explainer`）

## 1. 做出什么样的画面

竖屏 1080×1920、30 fps，近黑底上只有发光的点和细线：几千个淡蓝白光点组成的地球，镜头从太空推近，地球展开成平面地图，再卷回地球；人和事件是暖金色光点，迁徙是光点沿路线走，同一时期几处同时亮起、用弧线连起来（虚线 = 传闻，落地 = 连上，红线 = 冲突）；关键词由金色粒子或绿色草线拼成，散开后变成下一个画面的点。全片一个镜头，不硬切；转折点推一下、微转、带衰减震动。顶部是年代标签，下方是一到两行带柔光的宋体字幕，适合无旁白的字幕片。

来源：风格 `glow-oneshot-explainer`，序幕成片《人类发展史》（2026-11-03，竖屏 98 秒，无旁白，用户认可）。模板的光点贴图、投影与插值、粒子字 / 草线字、推镜震动、字幕年代、分段变速都照搬那条片定稿的 `film.js`；那条片讲什么（营地、路线、孔子、郑和……）挪进了 `content.json` 的元素表。

## 2. 文件

| 文件 | 作用 |
|---|---|
| `index.html` | 页面，一块 1080×1920 画布；暴露 `window.renderAt(t)`（只由成片时间 t 决定）和 `window.loadContent(c)` |
| `main.js` | 引擎：风格常量（顶部）、光点 / 地球 / 地图、14 种元素、镜头冲击、字幕与年代 |
| `render.mjs` | puppeteer 逐帧截图 → ffmpeg；单帧 PNG、区间、整片（3 个浏览器并行）、导出音效事件 |
| `package.json` | 只依赖 `puppeteer-core` 23.11.1（成片用的版本） |
| `data/land.json` | 陆地光点 [经度, 纬度] 4392 个（Natural Earth 公有领域数据，间距 1.6°），全模板共用 |
| `tools/mix.py` | 配乐 + 按事件合成音效（whoosh / thud / slam / press / carve）的混音，需 numpy、scipy |
| `tools/globe_pts.py` | 重新生成 `data/land.json`（一般不用） |
| `example/content.json` | 最小示例：约 29.6 s，把所有元素类型走一遍，文字全标“示意” |
| `example/make_placeholders.py` | 用 ffmpeg lavfi 合成一段“示意”配乐，给 `tools/mix.py` 试混音（画面不需要任何素材） |

## 3. 开始一部新片

1. 把整个模板目录复制到镜头或工程目录，例如 `edit/film_glow/`。
2. `npm install`（Windows 用 `npm.cmd install`）；PATH 里要有 `ffmpeg`（或设 `FFMPEG`）。
3. 先跑示例确认环境：`node render.mjs example/content.json --frames 0,450,880`。
4. 复制 `example/content.json` 改内容。**所有时间都是“故事时间” τ（秒）**，成片时间 t = 按 `warp` 换算（默认整体 1.35 倍速，τ 40 s → 成片 29.6 s）。字段：
   - `name`、`fps`、`size`（保持 [1080, 1920]）、`story_duration`（τ 总长）、`warp: [[τ起, τ止, 倍速], ...]`（分段变速）。
   - `world`：地球 / 地图的轨道。`radius`（地球半径 px，[[τ, R]]，对数插值，5 万 → 470 是从太空推近）、`center`（地球正对的 [经, 纬]；第三项写 `"lin"` 就匀速转）、`morph`（0 地球 → 1 平面地图）、`view`（地图镜头 `{lon, lat, z}`，z 3.4–3.6 是推近局部）、`alpha`、`collapse`（0 → 1 收成中心一点）、`bend`（展开时的下凹量，卷回时设 0）、`tint`（一块经纬范围换色，如“另一半世界”蓝 `{lon:[-180,-30], color:"BLUE", t0, t1}`）。除 `morph`、`alpha`、`collapse`、`bend` 线性外，其余按 easeInOut³。
   - `elements`：画面元素，按数组顺序画。每个都有 τ 时间：
     | type | 画什么 | 主要字段 |
     |---|---|---|
     | `origin` | 一个金点亮起，变成一圈人 + 火光 | `at`、`until`、`appear`、`burst`、`crowd`、`n`、`fire` |
     | `route` | 光点沿路线走（`style:"comet"`）或亮线 + 头部光点（`"line"`） | `path`、`t0`、`t1`、`out`、`label` |
     | `cluster` | 几处营地同时亮起 | `points:[[经,纬,保留?]]`、`t0`、`stagger`、`dim`、`out` |
     | `place` | 地点光点 + 标签；`grass:true` 是种地的绿草线 | `at`、`label`、`t0`、`t1`、`color`、`dx`、`dy`、`beam` |
     | `region` | 一片区域的陆地点一起亮 | `boxes:[[经起,经止,纬起,纬止]]`、`labels`、`t0`、`t1` |
     | `arc` | 弧线：`dashed` 传闻、`landing` 落地、`color:"red"` + `bundle` + `impact` 冲突 | `from`、`to`、`t0`、`t1`、`lift`、`travellers`、`out` |
     | `burst` | 一处在节拍上脉冲 + 四散纸片 | `at`、`t0`、`t1`、`beats`、`label` |
     | `swarm` | 人变多：整张图变亮 + 金点闪烁 | `t0`、`t1`、`out` |
     | `particle_word` | 粒子字：从来源聚成字，再散到去向 | `text`、`size`、`step`、`x`、`y`、`in`、`out`、`fade`、`from`、`to`、`color` |
     | `grass_word` | 草线字 | `text`、`size`、`step`、`x`、`y`、`t0`、`out` |
     | `broadcast` | 天上一点连到很多城市 | `t0`、`lines`、`n`、`from` |
     | `links` | 城市之间连成网 | `t0`、`n`、`stagger`、`out` |
     | `rings` | 从中心扩散的圆环 | `t0`、`n`、`gap`、`dur`、`r` |
     | `core` | 收成中心一点 | `t0` |

     粒子字的 `from` / `to`：`{type:"point", at:[经,纬]}`、`{type:"scatter", cx, cy, w, h}`、`{type:"land", stride}`、`{type:"cities"}`；`to` 是 `land` 时按成片里“字散回地图”的写法（变小、变淡蓝）。颜色可写 `GOLD WARM PALE GREEN BLUE RED WHITE ICE` 或 [r,g,b]。
   - `captions`：`[{lines:[1–2 行], t0, t1, y, size, key}]`，`y` 常用 1440 / 1580，`key` 是换金色的那一行。
   - `years`：顶部年代标签，`[{until, text}]` 或 `{until, roll:{from, to, t0, t1, prefix, suffix}}`（数字对数滚动）。
   - `punch`：推镜冲击的 τ 时刻（约 4 s 一个）；`shake`：`[[τ, 幅度 px]]`，只给最大的 3–4 个冲击。
   - `sfx`：音效事件 `[{t, type, dur}]`，给 `tools/mix.py`。
5. 对时间：这个风格默认无旁白，字幕按“每屏一句、≥1.6 s、≤5 字/秒”排。要对配音或配乐节拍时，锚点（`cue.py` 的 cue.json，或 Edge TTS 的 WordBoundary）是成片秒 t，换成故事时间：单一倍速时 τ = t × 倍速（默认 1.35）；分段变速时按 `warp` 逐段换算。
6. 渲染：
   - 单帧 PNG：`node render.mjs content.json --frames 0,450,880` 或 `--at 1.5,12`（成片秒）→ `out/stills/`
   - 只渲染一段：`node render.mjs content.json --from 14 --to 16`（成片秒）
   - 整片：`node render.mjs content.json` → `out/<name>.mp4`（无声）；`--workers 3` 调并行数
   - 配乐：`node render.mjs content.json --events` → `out/events.json`；`python tools/mix.py out/events.json 配乐.wav out/mix.wav`；再用 ffmpeg 合流（命令在 mix.py 头注释里）
   - 浏览器预览：从模板目录起静态服务，打开 `index.html?content=example/content.json&t=12`
   - 环境变量：`CHROME_PATH`（不设就用本机 Chrome 稳定版）、`FFMPEG`。

## 4. 风格参数在代码哪里（`main.js` 顶部）

| style.json 字段 | 常量 |
|---|---|
| `spec.fonts`（思源宋体 600 / 500 / 900） | `FONT`；字重在 `CAPTION.weight`、`YEAR.weight`、粒子字取样 900 |
| `spec.palette` | `BG`、`GOLD WARM PALE GREEN BLUE RED`、`LINE` |
| `brief.scene`（竖屏、主体中心、地图中心） | `CENTER_Y`、`MAP` |
| `brief.material`（光点贴图、'lighter' 叠加、陆地点透明度 0.16–0.66、边缘辉光） | `GLOW_STOPS`、`LAND_DOT`、`RIM`、`AMBIENT` |
| `brief.type`（字幕 0.28 s 淡入 + 1.08 倍缩回、柔光、关键词金色；年代 46 px 顶部） | `CAPTION`、`YEAR`、`TAG` |
| `brief.motion` / L0047（推 8.5%、微转、0.14 s 到顶、指数回落、震动 0.7 s） | `PUNCH_FX`、`SHAKE_FX` |
| L0042 地球展开成地图 | `worldAt()`、`BEND` |
| L0046 分段变速 | content 的 `warp`；`tauOf()` / `tOf()` |
| L0044 粒子字、草线字 | `sampleText()`、`particleWord()`、`grassWord()` |

## 5. 改动边界

能按新内容改：故事时间轴、地球 / 地图轨道、元素表（地点、路线、弧线、粒子字的字）、字幕、年代、推镜时刻、倍速、时长。

别动（这是风格本身）：近黑底 + 发光点线、'lighter' 叠加；底色之外最多一冷一暖两个主色，绿只给种地、红只给冲突；全片一个镜头，换场靠上一个画面的元素变成下一个，不硬切、不整屏淡入淡出；一屏只一到两行字；人永远是光点。

踩过的坑（摘自《人类发展史》的用户反馈和交付检查）：
- 写实人物、卡通小人、扁平色块、体素、水彩都试过，用户都说“假”；这个风格只用光点表示人。
- 用户嫌节奏慢：场景按故事时间写，再用 `warp` 整体提到 1.35 倍；动作档位要“强”，约 4 s 一个推镜节点。
- 字幕必须单独能看懂（无旁白）；粒子字很密的帧，色板检查会掉到 0.52–0.58（下限 0.6），属正常提醒，别为过检查把粒子调暗。

## 6. 依赖与已知限制

- Node 18+、`puppeteer-core` 23.11.1 + 本机 Chrome；ffmpeg（libx264）。`tools/` 下的脚本要 Python 3 + numpy（mix 另需 scipy，globe_pts 另需 pillow）。
- 字体：装免费的 **Noto Serif SC（思源宋体）**（Google Fonts，可变字体最好，600 / 500 / 900 都要有）。没装会退到系统宋体，粒子字的字形也会跟着变。
- 确定性：`render.mjs` 用软件光栅（`--disable-gpu`、单光栅线程）启动 Chrome；开 GPU 光栅时草线字会有几个像素的 ±3 级差异。同一台机器、同一份字体，同一帧的 PNG 逐字节相同。
- 成片里几个只为那条片写的道具没有搬：推进窗户的村子（草地 + 小屋）、泥板刻字、蒸汽机齿轮。要类似的道具，照 `EL` 里的写法加一种元素（参数从 content 读、只由 τ 决定）。
- 速度：整片 3 并行约 25–30 帧/秒（本机实测 889 帧 32 s）。

## 渲染模式（2026-11-30 起）

默认开 GPU，快，日常预览、样片、整条成片都用它。GPU 下同一帧乱序渲染可能差 1–3 个亮度级，肉眼看不出。需要逐字节一致时切软件光栅：设环境变量 `RENDER_STRICT=1`、加 `--strict`，或跑 `check`（自动切）。分段渲染再拼接、出成片前的确定性验证用这个模式。上文提到的 `--gpu` / `RENDER_GPU` 开关仍然兼容，已不必再加。
