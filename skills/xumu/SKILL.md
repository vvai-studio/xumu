---
name: xumu
description: 序幕（剪辑成片助手）：把素材或想法剪成成片，替代编剧、导演、剪辑师。输入是任意组合的口播视频、录音、文案、零散片段、照片或只有一个想法；先建频道档案、出创作决策书（编剧页定脊梁与故事线，导演页定风格与节奏），再剪辑，按内容从 Video Shotcraft 选镜头、从手法库调用学过的手法，按风格选绘制技术（SVG、Canvas、WebGL、Three.js、p5、Manim、人物抠像等）制作 B-roll 与 MG，最后合成验收。支持短篇与章节式长片。也用于学习用户发来的剪辑视频、风格案例或教程，归纳成手法卡入库。用于成片、B-roll/动效设计、动态包装或学习剪辑手法；只转录、润色文案或选题研究时不走完整流程。
metadata:
  version: "0.19.0"
---

# 序幕

输入是任意组合的素材与想法（口播视频、录音、文案、零散片段、照片、剧本，或只有一个想法），一条主线：**先定要讲清什么 → 再定画面与风格 → 最后选工具实现**。总控依次以三个身份工作：编剧（脊梁、故事线、删留）、导演（风格、画面、节奏、声音）、剪辑师（切、接、合、验）。不按片型分类；脊梁由编剧按"用户有什么"判断。

## 核心原则

以下原则在全 Skill 只写这一次，参考文件引用编号。

1. **内容先行**：每个段落先写清观众要理解的对象、关系或情绪，再决定保留人物、用真实素材、选镜头还是做动画。保留人物、不加动画同样是有效决策。
2. **一条时间线，时间写成引用**：`visual-plan.json` 是帧级唯一事实源，其他记录引用 shot_id。画面事件的时间写成"哪句 / 哪段 / 哪个插入段 + 偏移"，由 `cue.py` 换算成帧；剪辑或开场长度一变，重新换算即可（见 [时间线契约](references/timeline.md#时间引用)）。
3. **确认即约束**：用户点名或已确认的风格、镜头、动作按原样实现。做不到时说明差距，给出替代方案让用户选。
4. **真实可追溯**：证据用真实素材；再现、示意、生成画面如实标注；数字和事实来自原材料。
5. **以实物验收**：脚本检查只证明结构正确，质量靠实际渲染、看帧、试听。计划、样片、能编译的代码、成片按各自的实际状态汇报。
6. **授权有边界**：制作授权覆盖本地剪辑与渲染。发布、上传素材、付费生成、克隆声音、安装新依赖，先说明对象与范围并取得同意；付费生成先报价，用户在个人配置里设了免确认额度时，额度内的调用报价后直接执行。密钥只放环境变量。

## 启动

1. 判断用户要讨论方案、修改已有项目、实际制作，还是**学习案例**。讨论方案时只交付方案；用户发来剪辑视频、风格案例或教程让你学习时，进入 [学习模式](references/learning.md)。
2. 看当前工作区有没有 `channel/`（频道档案）。没有就按 [创作板块](references/director.md#1-三层档案) 问三件事建档（用户说"只做这一期"也可以不建）；有就读品牌层与栏目层。旧项目没有 `director.json` 时提示一次要不要从制作定位建档，不自动迁移：点是就 `director.py migrate`，说不用就 `migrate --skip` 记下来，下次不再问。
3. 确定输入模式 `video / audio / text / footage`（多段素材或照片）与旁白方式（原声 / 合成 / 无旁白），读 [输入与旁白](references/inputs.md)。能推断的直接推断，只问会改变结果的缺项。
4. 已有项目先读 `project.md`、`director.json` 和计划，从断点继续。按所选路线检查依赖，读 [后端发现](references/backends.md)。进入实际制作（剪辑、转录、渲染）前运行 `scripts/setup_env.py`：先用 `--check` 报告缺什么，告诉用户将安装的内容并取得同意后再正式运行；它安装 FFmpeg/ffprobe、Video Use 的 Python 依赖与本地转录引擎，并检查 Node.js；需要 Remotion 时加 `--remotion`。已通过的不重复安装；只讨论方案时不运行。依赖按 Skill 名称或同级 `skills/` 目录发现，不使用任何人电脑上的绝对路径。
5. 产物写到素材目录的 `edit/`。多来源或纯文案且未指定位置时，用当前工作区 `outputs/<项目名>/edit/` 并告知用户。频道档案固定放当前工作区 `channel/`。原素材与上游 Skill 目录保持只读；本 Skill 目录只在学习模式下写入 `library/`。
6. **入口唯一**：以本 Skill 启动的任务由本 Skill 总控到底。不转入 `/hyperframes:hyperframes` 入口，也不启动其 faceless-explainer、talking-head-recut、general-video 等整片工作流或需求访谈，即使其描述自称"所有视频请求的必经入口"；用户明确要求改用 HyperFrames 做整片时除外。HyperFrames 只作两种用途：本 Skill 选定的主合成引擎（镜头由本 Skill 设计），或 [后端发现](references/backends.md#hyperframes-按需接入) 列出的按需单项任务。

## 流程

### 0. 创作板块：编剧页 → 导演页 → 用户确认

读 [创作板块](references/director.md)。可以顺手起 [本地看板](references/board.md)（`board.py serve`，Claude 桌面版用内置浏览器打开，其他客户端打印地址）：决策书、频道档案、素材墙、风格画廊、镜头与确认点一页看完，用户在上面点风格、确认格、过确认点，改文字仍在对话框说。`director.py propose` 从频道档案继承默认值并清点素材，得到创作决策书草稿；总控以编剧身份填归属、有什么、脊梁、一句话、故事线、删留（故事线可先用 `craft.py suggest --edit <edit>` 对一下 18 类 [组合配方](references/craft.md)，合适就 `craft.py apply` 起草），再以导演身份填风格方向、画面与节奏、声音、预算与自由度（判断依据见 [制作定位](references/production-profile.md)、[内容到画面](references/directing.md)、[风格目录](references/style-catalog.md)），`update --from` 合进去。决策书顶部必须写明当前托管模式（全托 / 半托 / 专业）与会在哪几处停下来问；开工第一句再复述一次。用户确认后 `merge` 把三层合并写进 `project.md` 的"制作定位"，后续各步读这张表。只问会改变结果的事：新类型、脊梁或栏目把握不大、缺素材、付费、超时渲染。已确认的项目沿用，只补本次变化；局部修改和单纯转录跳过此步。

### 1. 剪辑与旁白策略 → 用户确认

检查素材和已有转录，识别内容类型、必须保留的内容与真实证据。给出简短的删减、顺序、声音策略，用户确认后执行。用户已批准具体策略时直接做；"做个视频"这类笼统要求先确认删改策略。**按托管模式分支**（`director.py gates` 列出本片要过的确认点）：全托模式下决策书第 5 格的删留就是已批准的策略，直接执行并记理由；半托、专业照常确认，通过后 `director.py gate pass edit-strategy`。

### 2. 锁定旁白与主时间线

**按脊梁分两条链**：脊梁是旁白时走下面的剪话链；脊梁是故事线、音乐或用户给的顺序时走 [剪素材链](references/footage-cut.md)：`footage.py scan` 切镜头、打可用度分、出缩略图墙 → 总控看图写每个镜头是什么 → `select` 按决策书第 4 格的故事线选段（音乐为脊梁时先 `beats` 再按拍取整）→ `render` 拼粗剪预览试看（文件名带"预览"）→ 定下后画面事件用 `{"clip": …}` / `{"beat": …}` 锚点。两种都有时旁白为脊梁，素材只扫描打分做 B-roll。

剪话链按输入模式执行。转录前用 `transcribe_cloud.py estimate` 列出各引擎的可用性、是否上传和预估费用，用户同意后再跑付费引擎（见 [后端发现](references/backends.md#各后端)）。原始逐字转录和原文单独保存，屏幕文案另记。合成旁白用 `audio_cloud.py`：报价 → 试听样 → 全片生成 → 逐字对齐（见 [输入与旁白](references/inputs.md#文案)）。数字人只在用户要求、或决策书第 7 格写明理由建议并经用户确认时才用：配音定稿后用 `avatar_cloud.py` 生成人物视频（默认可灵 4.0，备选 Wan 3.0；先样段再全量，见 [数字人](references/avatar.md)），它就是有视频底片的人像层。口播剪辑用 `voice_edit.py`：锚点保留表 → 帧对齐 EDL → 核对停顿表与疑点 → 帧精确拼接 → 试听 → 逐字时间表（见 [制作路线与合成](references/production.md#口播剪辑链)）。卡壳不只是静音，按 [卡壳诊断](references/production.md#卡壳诊断) 分类处理。**声音先过关**：剪点与疑点的试听合集听过（自己不能听时交用户确认）之后，再做依赖它的字幕和画面。实际旁白定下后再锁帧级时长；无旁白的片子按阅读与动作时长排帧。剪辑修订时重跑剪辑链，用 `cue.py sync --revision` 刷新镜头帧位并递增 revision，再用 `plan_tools.py diff` 列出要重渲的镜头，其余复用（见 [改动影响与渲染缓存](references/timeline.md#改动影响与渲染缓存)）。

### 3. 画面方案 → 用户确认

1. **内容 → 路线**：读 [内容到画面](references/directing.md)，逐段判断保留人物、真实素材、Shotcraft 镜头、定制 MG、插画、外部生成或 3D。
   需要动态呈现的段落，按 [解说语法](references/explainer-grammar.md) 标出句子作用（定义、对比、步骤、数据……），得到画面组织方式和现成组件候选（`motion_index.py search`）。
2. **风格 → 技术**：读 [风格与技术栈](references/style-stack.md) 和 [风格目录](references/style-catalog.md)（126 种画面风格，其中 15 种附 mg15 参考成片、59 种是带完整规则与样片的开源风格包 `opuscar-`，口播本身的呈现另有一类；每种在 `library/styles/<key>/style.json` 有规范，`style_tools.py show` 查色板、字体、动作档位上限与标志动作，决策书第 9 格的自由度决定能用哪些，见 [风格规范](references/style-spec.md)），把定位里的风格落成全片主风格、本片避开清单，以及每个动态段落的绘制技术与渲染引擎。插画、图标、字体、图片按 [素材来源](references/asset-sources.md) 选用并记录许可。有模板的风格（如 [白板一镜到底](references/whiteboard-world.md)）直接从 `assets/templates/` 起步。用户没指定风格时，用 `style_tools.py recommend --edit <edit> --apply` 从不同大类给 3 个方向，各配画廊里的代表帧（真帧 / 生图示意 / 参考片，见 [风格参考片库](references/style-library.md)），没有图的现场渲染效果草稿；用户发来参考片时 `style_tools.py learn` 进库后直接照它做。决策分工：画面风格由用户确认；绘制技术与渲染引擎由总控决定，在方案里写一句理由即可，用户点名时按用户的来（细则见 style-stack 第 3 节）。
3. **手法卡与表达检索**：局部手法（转场、文字、声音、知识表达等）可查 64 项 [表达指导](references/craft.md#表达导演页与镜头-brief)（`craft.py search`），把参数、禁区和检查问题写进镜头 brief；按段落内容特征和主风格检索已入库的手法卡（见 [学习模式](references/learning.md#制作时调用)），合适的写进选择表。
4. **镜头比较**：动态段落按 [Shotcraft 选镜头](references/shotcraft-direction.md) 比较首选与备选，再决定配方适配、配方加定制图解或纯定制 MG。定制缺口成立后读 [定制 MG 灵感与需求写法](references/mg-prompt-patterns.md)，从精选灵感索引按用途入围、看样片，再写本镜 brief；灵感库在比较 Shotcraft 之后才查。
5. **整片节奏**：排出信息递进、动作强弱、人物回归与阅读停留，写成完整分镜。用代表帧确认风格，用短测确认动作。

用户确认整片画面方案后，技术细节自主推进（`gate pass visual-plan`）。叙事含义、主风格、指定镜头或费用范围要变时再确认。全托模式下画面方案不单独确认：按决策书第 6、7 格和记录的理由直接做，整片只在参考片门停一次。用户授权自主决策时，用记录理由代替逐段确认。

### 4. 分镜头制作

读 [制作路线与合成](references/production.md)。较长的片子、或主风格第一次在本项目里用时，先过 [参考片门](references/qa.md#参考片门)：用完整风格做前 60–90 秒给用户确认，再铺全片。全托模式下这是决策书之后唯一一次整片确认，不能省；通过后 `director.py gate pass reference-clip`，沿用已确认风格的续作可以 `gate skip reference-clip --note` 说明理由。每个镜头独立编号、独立目录，按"静帧 → 短测 → 正式渲染 → 验收"推进，通过后用 `plan_tools.py stamp` 记录渲染指纹再进主片。所有定制 MG 遵守 [确定性渲染契约](references/mg-prompt-patterns.md#6-确定性渲染契约硬性)：画面只由帧号决定，并通过重复帧与乱序帧一致性检查。用到 Remotion、HyperFrames、图像或视频生成时，加载当前会话实际可用的对应 Skill 或工具并先读其规则。多个独立镜头可以并行制作，主时间线只由总控修改。

### 5. 合成 → 整片验收 → 交付

读 [时间线契约](references/timeline.md) 与 [验收与交付](references/qa.md)。先跑 [风格合规检查](references/style-spec.md)（`style_tools.py check --edit <edit> --frames <静帧目录>`：自由度、风格一致、禁用项不通过就不合成；可读性、动作档位、色板偏差逐条看过），再运行计划检查，再对实际渲染做逐镜头与整片验收（含风格一致性和手机尺寸可读性），通过后交付成片和可继续修改的工程。正式交付前必须跑 `media_tools.py deliver-check`（成片对照原素材或交付规格，报告写进 `verify/`），不通过不交付；草稿、预览渲染的文件名带"草稿/预览"字样，不得当成片交付（见 [交付规格门禁](references/qa.md#交付规格门禁硬性)）。

## 学习模式

用户发来剪辑视频、风格案例、教学或教程，要你学习时：获取 → 拆解 → 归纳成手法卡 → 与已有卡查重 → 给用户逐张确认 → 入库。手法卡存放在 `library/`，素材存放在本机媒体目录。制作时按内容匹配调用。完整规则见 [学习模式](references/learning.md)。用户说的是"学这个风格"时，另走 `style_tools.py learn`：参考片的切点密度、运动量、色板、关键帧与样片进风格参考片库（仅本机），规范补色板与代表帧（见 [风格参考片库](references/style-library.md)）。

## 分工

| 角色 | 负责 |
|---|---|
| 序幕总控 | 内容判断、授权、风格统一、唯一时间线；依次以编剧、导演、剪辑师三个身份工作 |
| 频道档案与创作决策书 | 品牌层 / 栏目层 / 本片层三层继承；编剧页定脊梁与故事线，导演页定风格与节奏；`director.py` 管结构、渲染与合并 |
| 剪素材链 | 没有旁白做脊梁时：`footage.py` 切镜头、可用度打分、节拍、按故事线选段、粗剪预览；clip / beat 锚点进 `cue.py` |
| 风格规范与合规检查 | `library/styles/<key>/style.json`（126 条，由风格目录生成，色板 / 字体 / 动作档位 / 可读性 / 禁用项）；`style_tools.py check` 按自由度 L0～L3 与主风格检查计划和静帧，不通过不进合成 |
| 本地看板 | `board.py serve`：决策书、频道档案、素材墙、风格画廊、镜头与确认点；写操作只有点风格、确认格、过确认点，全部转调 `director.py` |
| Video Use | 视频输入的转录与主剪辑 |
| Video Shotcraft | 动态段落的镜头候选、动作配方、整片编排方法 |
| 风格技术栈 | SVG / Canvas / WebGL / Three.js / p5 / Manim / 抠像等绘制手法；126 种风格目录（含 59 套 Opuscar 开源风格包） |
| 组合配方与表达指导 | 18 类配方给故事线结构（决策书第 4 格），64 项表达给镜头局部手法的参数与检查（`craft.py`，来自 chaojifeng-video-design） |
| 解说语法与动效参考库 | 句子作用 → 画面组织；gongnyang 637 张动效卡、HyperFrames 组件库、mg-styles-15 的 15 支风格参考片、Lemo-Opuscar 59 种风格的规则与源码（本机只读，`motion_index.py` 检索） |
| 手法库 | 从用户发来的案例中学到的剪辑、动效、风格手法 |
| Remotion · HyperFrames · HTML 逐帧 · Manim | 渲染引擎；HyperFrames 另可按需提供背后字幕、效果库条目、配乐音效 |
| FFmpeg | 抠像、合成、混音、编码 |

生图、合成旁白与配乐默认走造物社（用户说"配置 API"时按 [造物社 API](references/backends.md#造物社-api配置一次图片配音配乐共用) 引导：后台运行 `key_setup.py` 打开本机网页让用户自己填密钥，第一次配置和换密钥都用它，Agent 不读密钥）：生图默认 `gt-image-2.5-flare` 4K + high，配音海螺 speech-2.8（音色按声纹库 → 平台音色的顺序选），渠道均衡选、先报价。视频等其他外部服务按需获得授权后使用；音效本地合成。

## 项目记录与工具

跨片：工作区 `channel/`（`brand.json`、`series/<栏目>.json`、`changelog.md`）。按需生成：`director.json` 与 `创作决策书.md`（本片决策，唯一事实源是 JSON）、`project.md`（定位由 `director.py merge` 写入、确认、主风格与避开清单、进度、续作）、`footage/`（素材扫描、缩略图墙、选段）与 `edl_footage.json`、`beats.json`（剪素材链）、`edl.json`（使用 Video Use 时）、`visual-plan.json`（帧级时序与镜头）、`assets.json`（来源与授权）、`shot-selection.md`（选镜头与 MG 取舍，可并入 project.md）、`shots/<shot_id>/brief.md`（定制 MG 时）、`verify/`（验收证据与自检记录）。只记录实际发生的结果。

```text
python <skill>/scripts/setup_env.py --check            # 只报告环境，不安装
python <skill>/scripts/director.py init --workspace <工作区> --name <频道名> --platform <平台>   # 建频道档案（品牌层）
python <skill>/scripts/director.py series add --channel <工作区>/channel --key <栏目> --title <名> [--spine narration|storyline|script|music|order] [--style <风格key>] [--copy-from <栏目>]
python <skill>/scripts/director.py propose --edit <edit> --channel <工作区>/channel [--series <栏目>] [--inputs <素材…>] [--first-time]   # 决策书草稿
python <skill>/scripts/director.py inventory --edit <edit> --inputs <素材…> [--speech]   # 重新清点 + 脊梁建议
python <skill>/scripts/director.py classify --edit <edit> [--describe "这期一句话"] [--apply]   # 栏目打分 → 第 0 格
python <skill>/scripts/director.py reference --edit <edit> --ref <链接或文件> [--style-key <key>]   # "照着这个做"
python <skill>/scripts/director.py change --edit <edit> --scope one-off|series|new-series|brand --set 字段=值 [--reason "原话"]   # 改动范围三选一
python <skill>/scripts/director.py update --edit <edit> --from <内容.json>   # 总控填编剧页与导演页
python <skill>/scripts/director.py confirm --edit <edit> (--all | --grids 0,4,6) [--mode full-auto|semi|pro]
python <skill>/scripts/director.py check --edit <edit> --ready && python <skill>/scripts/director.py merge --edit <edit>   # 合并三层 → project.md 制作定位
python <skill>/scripts/director.py gates --edit <edit> | gate pass|skip <确认点> --edit <edit> [--note …]   # 决策书之后的确认点，按模式列出与记录
python <skill>/scripts/director.py migrate --edit <edit> --channel <工作区>/channel [--series <栏目>] | migrate --edit <edit> --skip   # 旧项目：建档 / 记下不建
python <skill>/scripts/board.py serve --workspace <工作区> [--edit <edit>] [--port 8765]   # 本地看板：决策书 / 频道 / 素材 / 画廊 / 进度，只做点风格、确认格、过确认点
python <skill>/scripts/mg_inspiration.py --use <用途> --max-energy <强度>   # 定制 MG 时筛灵感
python <skill>/scripts/style_tools.py list | show <风格key>                 # 风格规范：色板、字体、动作档位、标志动作
python <skill>/scripts/style_tools.py check --edit <edit> [--frames <静帧目录>] [--strict]   # 自由度与风格合规，报告进 verify/
python <skill>/scripts/style_tools.py set <风格key> --set 'spec.palette=[…]' --set spec.palette_status=verified   # 首次成片后回写规范
python <skill>/scripts/style_tools.py recommend --edit <edit> [--content 教程] [--tone 克制] [--apply]   # 3 个不同大类的方向配代表帧 → 第 6 格
python <skill>/scripts/style_tools.py learn --ref <参考视频> --key <风格key> [--title <新风格>] [--source <链接>]   # 参考片进库（仅本机）
python <skill>/scripts/style_tools.py gallery estimate | concept --confirmed | set <key> --frame … --kind render | html   # 代表帧与画廊
python <skill>/scripts/style_tools.py gallery sample <opuscar-key…> [--yes]   # 开源风格包的样片：先报大小，--yes 下载到媒体目录
python <skill>/scripts/craft.py recipes [词] | suggest --edit <edit> | apply <配方id> --edit <edit> | search <词> [--layer 转场] | show <id>   # 组合配方与表达指导
python <skill>/scripts/plan_tools.py check <edit>/visual-plan.json
python <skill>/scripts/plan_tools.py check <edit>/visual-plan.json --ready
python <skill>/scripts/plan_tools.py export <edit>/visual-plan.json --out <edit>/render-manifest.json
python <skill>/scripts/plan_tools.py stamp <edit>/visual-plan.json --shot <id> --force   # 镜头渲染验收后记录指纹
python <skill>/scripts/plan_tools.py diff <旧计划> <新计划>      # 修改影响：重渲 / 复用 / 只重新合成
python <skill>/scripts/plan_tools.py stale <edit>/visual-plan.json   # 哪些镜头文件已过期
```

剪辑与时间工具（用法见 [制作路线与合成](references/production.md#口播剪辑链)、[时间线契约](references/timeline.md#时间引用)）：

```text
python <skill>/scripts/voice_edit.py edl <edit>/keeps.json --out <edit>/edl_voice.json --report <edit>/剪后口播_核对.txt
python <skill>/scripts/voice_edit.py render <edit>/edl_voice.json --out <edit>/build/voice_cut.mp4 [--size 1080x1920]
python <skill>/scripts/voice_edit.py listen <edit>/edl_voice.json --video <edit>/build/voice_cut.mp4 --out-dir <edit>/verify/listen [--at 0:52] [--with-source]
python <skill>/scripts/voice_edit.py cues <edit>/edl_voice.json --transcripts <edit>/transcripts --out-dir <edit>
python <skill>/scripts/cue.py --edit <edit> resolve '{"cue": "跟地图", "section": "B09", "offset": 2.4}' '{"clip": "c0103", "edge": "end"}' '{"beat_near": 12.3}'
python <skill>/scripts/footage.py scan --edit <edit> --inputs <视频或目录…> [--scene 0.3] [--faces]   # 切镜头、打分、缩略图墙 footage/scan.html
python <skill>/scripts/footage.py beats --edit <edit> --music <曲>                               # 节拍 → beats.json
python <skill>/scripts/footage.py select --edit <edit> [--max-shot 6] [--min-score 50] [--music] | select --from <手选.json>   # 按故事线选段 → footage/picks.json
python <skill>/scripts/footage.py render --edit <edit> [--size 1080x1920] [--keep-audio] [--music <曲>] [--force]   # 粗剪预览 + edl_footage.json
python <skill>/scripts/cue.py --edit <edit> sync <edit>/visual-plan.json --out <edit>/visual-plan.r2.json --revision r2
python <skill>/scripts/transcribe_cloud.py estimate <素材…>    # 转录前：各引擎是否可用、是否上传、预估费用
python <skill>/scripts/transcribe_cloud.py run --engine azure|funasr <素材> --edit <edit> --confirmed   # 用户同意后
python <skill>/scripts/key_setup.py [--var VVAI_API_KEY]   # 后台运行：本机临时网页，用户粘贴密钥，验证通过才保存进环境变量
python <skill>/scripts/audio_cloud.py setup [--yes]           # 写入造物社默认设置（生图 / 配音 / 配乐），不写密钥
python <skill>/scripts/audio_cloud.py setup --smoke --out <目录> --confirmed   # 试跑一句配音 + 一张图
python <skill>/scripts/audio_cloud.py doctor                  # 配置、密钥是否存在、连通、余额、各项渠道价格
python <skill>/scripts/audio_cloud.py voice list | presets [--gender 女] | audition --provider <服务商> --ids <ID,ID> --out <目录> --confirmed
python <skill>/scripts/audio_cloud.py voice register <名字> --provider <服务商> (--voice-id <ID> | --preset <ID>) [--yes]
python <skill>/scripts/audio_cloud.py voice estimate <文案.md> [--voice <名字>] [--edit <edit>]   # 报价，免费
python <skill>/scripts/audio_cloud.py voice speak <文案.md> --edit <edit> [--section S1] --confirmed [--max-cost N]
python <skill>/scripts/audio_cloud.py voice align --edit <edit>   # 逐字时间套回原文 → cue_chars.json、sections.json
python <skill>/scripts/avatar_cloud.py check --image <照片> | plan --edit <edit> [--model kling-v4|wan-3-0|kling-avatar] | estimate --edit <edit>   # 数字人：查图、分段、报价
python <skill>/scripts/avatar_cloud.py generate --edit <edit> --image <照片> --motion 中 --voice-ok "用户原话" [--only N] --confirmed   # 先样段再全量
python <skill>/scripts/avatar_cloud.py finish --edit <edit>   # 拼接、质检、逐字对齐 → avatar/final_avatar.mp4 + anomalies.json
python <skill>/scripts/audio_cloud.py music generate --edit <edit> --prompt … [--style …] --confirmed   # 配乐，一次两首
python <skill>/scripts/audio_cloud.py music fit <曲> --len <秒> --out <wav> | music mix --music <wav> --video <片> --out <片>
python <skill>/scripts/image_cloud.py estimate --prompt … [--aspect 16:9]   # 生图报价，免费
python <skill>/scripts/image_cloud.py generate --edit <edit> --name <镜头名> --prompt … [--aspect 9:16] [--ref <图>] [--transparent] --confirmed
python <skill>/scripts/sfx_synth.py make pop --out pop.wav | track events.json --len <秒> --out sfx.wav   # 本地合成音效
python <skill>/scripts/media_tools.py clips | cutpoint | level | measure | normalize | fontcheck ...
python <skill>/scripts/hf_upgrade_check.py --work <空目录>     # 每月一次：HyperFrames 受控升级检查
python <skill>/scripts/motion_index.py search 对比 | show gn:split-compare | show mg15:19-paperclip | show opus:caption-news | build --force
```

手法库工具（用法见 [学习模式](references/learning.md)）：

```text
python <skill>/scripts/library_tools.py new --name "<名称>" --kind <类别>
python <skill>/scripts/library_tools.py search <关键词…>
python <skill>/scripts/library_tools.py confirm <卡片 ID>
python <skill>/scripts/library_tools.py list | check
```

`<skill>` 换成本 Skill 的绝对路径；`python` 换成可用的 Python 3 解释器（Windows 上 `python`/`python3` 可能是微软商店占位符；可在个人 `backends.local.json` 中记录实际路径，见 `backends.local.example.json`）。所有工具默认只新建文件，覆盖需显式 `--force`。`export` 只输出标准化交接清单，目标文件已存在时拒绝覆盖。协议见 [时间线契约](references/timeline.md)。

## 能力范围

这是 Agent 工作流 Skill：附带频道档案与创作决策书工具、口播剪辑链、时间引用换算、素材与响度工具、计划检查和手法库工具；每个项目的场景代码与合成按确认的方案现场实现并试渲染。纯文字方案随时可交；有实际音频才做词级同步。Workbench 全片编辑、复杂 3D 和外部视频服务的自动调用，接入并验证后才作为可用能力。
