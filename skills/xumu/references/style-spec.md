# 风格规范与合规检查

模型差异靠规范压：规范越是写成机器可读的参数和可运行的模板，模型只负责填空，出来的片子差异越小。但全锁死会出一千个一样的片子，所以**锁语法，放词汇**：时序、可读性、确定性渲染和风格标志动作锁住；色板、字体、插画、开场、人像、音乐方向放给频道档案，每个频道有自己那一份。

## 1. 规范文件

每种风格一个目录 `library/styles/<key>/`，`style.json` 随 Skill 发布；代表帧、样片和用户的参考片媒体在工作区 `library-media/`（见 [风格参考片库](style-library.md)，P5 第二步）。

`style.json` 由 `style_tools.py sync-catalog` 从 [风格目录](style-catalog.md) 生成，描述性字段（名称、大类、观感、标志动作、适合内容、实现、模板、参考片、组件）跟着目录走，再同步时自动更新；`spec`、`content`、`gallery`、`verified_in` 是人填的，同步不碰。用户新增的风格（大类 `X.`）和标了 `spec.signature_moves_custom` 的，描述性字段和标志动作也不随目录覆盖。

| 字段 | 说明 | 谁填 |
|---|---|---|
| `template` | `assets/templates/<key>` 存在时自动填；有模板 = L0 可用 | 自动 |
| `reference` | 目录里的 `mg15:` 编号；有参考片源码 = L1 可用 | 自动 |
| `needs_assets` | 目录标了"需素材"，或 `content.material_mix` 里真实素材的上限大于 0 | 自动 |
| `spec.palette` | 十六进制色板，空 = 待定，首次成片后从通过验收的帧里取 | 人 |
| `spec.palette_status` | `verified`（来自成片或模板）/ `draft`（按观感猜的，待校准） | 人 |
| `spec.fonts` | 标题 / 正文 / 手写字体名，许可按 [素材来源](asset-sources.md) | 人 |
| `spec.strength_max` | 动作档位上限：克制 / 中 / 强；默认按大类（平面流派、复古、科技、三维为强，其余为中） | 默认 + 人 |
| `spec.max_chars_per_s` | 屏幕文字阅读速度上限，默认 4 字/秒；大字排版用 3 | 默认 + 人 |
| `spec.min_dwell_s` | 带文字的镜头最短停留，默认 1.2 秒 | 默认 + 人 |
| `spec.signature_moves` | 标志动作，从目录拆出；整片自检"风格一致"按它逐条核对 | 自动 + 人 |
| `spec.forbidden` | 这种风格里不该出现的东西。看帧时逐条核对，要自动查的词用 `--forbid` 加入 | 人 |
| `spec.brief` | 文字参考，六段：`scene` 画面构成、`material` 色彩与材质（注意：不是素材，素材写在 `content`）、`type` 文字与版式、`motion` 运动语法、`camera` 镜头与节奏、`narration` 口播适配。有这一项的风格，写镜头 brief 时以它为准 | 人 |
| `spec.captions` | 字幕与大字强调，分两块 `running`（滚动字幕）和 `emphasis`（大字）：`font`（或最接近的免费字体）、`weight`、`size_px`（@1080）、`color`、`stroke`、`shadow`、`box`、`position`、`max_chars_per_line`、`line_break`、`highlight`、`entrance`（逐字 / 逐词 / 整行、几帧、曲线）、`exit` | 人（学风格时量） |
| `spec.broll` | 画中画与 B-roll 的框：`size`、`position`、`radius`、`border`、`shadow`、`enter` / `exit`（几帧、曲线、方向）、`per_min`、`dwell_s`、`triggers`（名词 / 数字 / 例子…）、`relation`（盖住人 / 并排 / 人在前） | 人 |
| `spec.presenter` | 出镜人物：`framing`（景别与头的位置）、`eyeline`、`jump_cuts_per_min`、`punch_in`（放大多少、几帧）、`background`、`keyed`、`gestures`；没人出镜写 `null` | 人 |
| `spec.sound` | 声音：`bgm`（类型、BPM）、`bgm_vs_voice_lu`（BGM 比人声低多少 LU，实测）、`ducking`、`sfx`（种类、每分钟几个、配什么动画）、`silences`、`voice`（语速、处理） | 人 |
| `spec.graphics` | 图标、贴纸与图表：`icons`（画法）、`charts`（种类）、`numbers`（数字怎么跳） | 人 |
| `spec.variation` | 重复与变化：`templates`（固定版式及次数）、`layout_change_s`（多久换一次版式）、`max_same_move_per_segment` | 人 |
| `spec.concept_prompt` | 图片参考的提示词：一段直接描述画面的文字，`gallery concept` 优先用它出示意帧；为空时按观感和标志动作拼 | 人 |
| `gallery.frame / sample / frame_kind` | 代表帧与样片路径；`frame_kind` 为 `render`（真渲染）或 `concept`（生图示意） | P5 第二步 |
| `content` | 内容与结构，学参考片时必填：`material_mix` 各类素材占比区间（`real_screenshot` 真实截图、`real_footage` 实拍或新闻画面、`screen_recording` 录屏、`drawn` 代码画的示意、`generated` AI 生成）；`segments` 段落表（作用、时长占比、用什么素材、对应手法卡）；`warmup` 开头怎么热身（第 0 帧是什么、前 3 秒怎么钩人）；`ending` 结尾号召与片尾卡；`attribution` 出处怎么标；`measured_from` 参考片**实测**的素材配比（真实素材是 0 也写 0）和样片实测、从哪量的、精度；`extends` 共性沿用的另一种风格；可选 `short_form` 30–60 秒样片的分段与配比（和长片不同时写）、`translation` 外文原句怎么配译条。编剧排第 4 格、导演定第 7 格、样片取段、验收"素材与结构"都按它。**序幕的规定**：`material_mix` 是序幕推荐的配比，不是照抄参考片——样片一律把真实素材（截图、录屏、开放许可或公有领域视频）以画中画或 B-roll 织进去，`real_screenshot + real_footage + screen_recording` 合计下限不低于 0.25，参考片没有真实素材也一样；算法统一为"真实素材面积 ≥ 20% 的帧的时长占比"，各子项区间只作参考，题目没有现实画面时 `real_footage` 可为 0（见 [学风格七步](style-learn.md#序幕的硬规定样片一定织进真实素材)） | 人 |
| `spec.revisions` | 修改记录：用户每提一条意见记 `{"date", "note", "boundary"}`，`boundary` 写它的反面边界（"太乱" → "但也不能停死"），免得下次改过头（见 [学风格七步](style-learn.md#5-入库草稿)） | 人 |
| `learned.breakdown` | 这条风格的完整拆解（`拆解.md`，帧级数字都在里面）在媒体目录里的相对路径，由 `style_tools.py archive` 收进测量包时写入。**只在本机、可选**：做片时文件在就查它，不在就只用 style.json；随包发布的风格通常没有这份文件。`learned` 里的 `refs`、`cuts_per_min`、`strength_hint` 是粗扫 `learn` 写的 | 脚本 |
| `verified_in` | 在哪些项目里实际跑通过；只验过动效没验素材层的，写明"素材层未验" | 人 |

```text
python <skill>/scripts/style_tools.py sync-catalog              # 目录改了之后补齐 / 更新描述
python <skill>/scripts/style_tools.py list | show <key>
python <skill>/scripts/style_tools.py set <key> --set 'spec.palette=["#ffffff","#2b2b2b"]' --set spec.palette_status=verified
```

某个风格第一次在项目里通过验收后，把色板、字体、动作档位写回规范（`palette_status=verified`），把项目名记进 `verified_in`，再按 [风格模板的沉淀](style-stack.md#9-风格模板的沉淀) 整理模板。

## 2. 自由度

决策书第 9 格的 `freedom`（栏目层可固定）决定模型有多大发挥空间：

| 档 | 允许 | 检查器怎么判 |
|---|---|---|
| L0 填空 | 真实素材、Shotcraft 镜头、**有模板**的风格做 MG / 插画 | `mg` / `illustration` 镜头的风格没有 `template` → 不通过；`three` / `external` → 不通过 |
| L1 调参 | L0 之外，还允许有参考片源码的风格；可改色板、字体、动作档位、开场变体 | 既无模板也无参考片的 `mg`、以及 `three` / `external` → 不通过 |
| L2 混合 | 定制镜头不超过两成 | 定制镜头数 > ⌈镜头数 × 0.2⌉ → 不通过 |
| L3 自由 | 规范只做参考 | 只查风格一致、禁用项、可读性 |

"定制"指没有模板也没有参考片源码的 `mg` / `illustration`，以及 `three`、`external`。弱模型默认 L0，中等 L1，强模型 L2，L3 要用户点名。

## 3. 合规检查

```text
python <skill>/scripts/style_tools.py check --edit <edit> [--frames <edit>/verify/frames] [--strict]
python <skill>/scripts/style_tools.py check --plan <visual-plan.json> --freedom L1 --style whiteboard-world [--assist …] [--forbid 竞品]
```

带 `--edit` 时，默认从 `director.json` 第 9、6 格读自由度和主风格，从频道档案读辅助风格、栏目避开清单和品牌禁区。`--assist` 可指定本次辅助风格。每加一个禁用词就写一次 `--forbid`。报告写入 `verify/style-check.json` 和 `.md`。

| 项 | 不通过 | 提醒 |
|---|---|---|
| 自由度 | 见第 2 节 | |
| 风格一致 | 非 overlay 镜头的 `style` 不是主风格或辅助风格 | |
| 禁用项 | 镜头的 `purpose`、`screen_text`、`quote` 或 `props` 里出现命令行 `--forbid`、栏目 `style.avoid`、品牌 `forbidden` 合并后的任一禁用词 | |
| 可读性 | | 屏幕文字字数 ÷ 秒数 > `max_chars_per_s`；带文字镜头短于 `min_dwell_s` |
| 动作档位 | | 镜头 `props.strength`（或 `motion`）高于 `strength_max` |
| 静帧色板 | | `--frames` 目录里的静帧，离色板任一色 60 以内的有色像素少于 60%（近白近黑不计）；色板为空或 `draft` 时只提醒 |

不通过就不进合成：在流程 5 的 `plan_tools.py check --ready` 之前跑；`--strict` 把提醒也当不通过（专业模式、或交付前最后一遍）。提醒要逐条看过，确认是有意为之的写进 `project.md`。

**改过这些内容就重跑检查。** 风格指纹包括帧率、每镜的编号、角色、路线、引擎、风格、屏幕文字、时长、用途、引文、`props` 和 `motion`。还包括主风格、辅助风格、自由度、合并后的禁用词，以及主风格、辅助风格和各镜头所用 `style.json` 的文件内容。只做 `stamp` 不影响指纹。

决策书第 6 格定了主风格时，`plan_tools.py preflight` 会读 `verify/style-check.json`。它用当前频道档案和上次的 `--assist`、`--forbid`、`--root` 重新核对指纹。指纹失效后要重跑 `style_tools.py check`。检查不通过但确有理由（比如这个风格还没有模板）时，加 `--waive "<理由>"` 重跑。`preflight` 会记下理由，指纹仍须一致。不要靠调高自由度绕过检查。`preflight` 不过，`deliver-check --edit` 也不放行。

## 4. 镜头里怎么写

- `style`：主风格或辅助风格 key；叠在人物画面上的花字、贴纸这类 `role=overlay` 镜头可以用别的风格（如 `variety-caption`）。
- `props.strength`：克制 / 中 / 强，定制 MG 的 brief 里按 [口播适配](mg-prompt-patterns.md#2-口播适配原提示词要翻译不能照搬) 降档后写进来。
- `screen_text`：实际出现在画面上的字，按它算阅读速度；逐句字幕由字幕层管，不写在这里。

## 5. 边界

- 规范没填色板时静帧比对跳过，不假装通过。
- 检查只看计划和静帧，判断"像不像这种风格"仍靠看帧和 `signature_moves` 逐条核对（原则 5）。
- 用户点名的风格或镜头与规范冲突时按原则 3：照用户的做，差距在 `project.md` 记一句，检查器的提醒随报告交付。
