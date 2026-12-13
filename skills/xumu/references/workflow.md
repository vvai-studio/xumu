# 流程细则

序幕六步的完整做法。SKILL.md 只留骨架，进入某一步时读本文件对应一节；身份约束见 `agents/` 下的身份文件，原则编号见 [总控身份](../agents/system.md#六条原则)。

## 不可跳过的产物

成片只有精做一档（见 [总控身份](../agents/system.md#画面档位)），五样都要。缺一样就不把样片或成片交给用户。

| # | 产物 | 怎么来 | 证明什么 |
|---|---|---|---|
| 1 | `director.json`，写明托管模式 | `director.py propose` | 第 0 步做了 |
| 2 | `visual-plan.json` + `shot-selection.md`，每个动态镜头有 `sentence_role`、`search`、`shotcraft` | 第 3 步 | 每镜有作用、有检索、有首选和备选 |
| 3 | `verify/refs/*.jpg`，记进 `refs_viewed` | `motion_index.py frames` | 入围样片看过 |
| 4 | 每个动态镜头 2–4 秒短测视频，记进 `short_test` | 第 4 步 | 动态看过，不只看静帧 |
| 5 | `verify/preflight.json` 与 `verify/review_log.md` | 样片跑 `plan_tools.py preflight <edit> --data <合成数据> --until <秒>`，全片去掉 `--until`，再做[自检打分](qa.md#自检打分) | 本次合成按当前计划检查过，交出去前自己挑过错 |

合成用的数据（Remotion 的 data.json、HyperFrames 的变量）只能从 `visual-plan.json` 生成，并在文件里写 `source_plan_sha256`。样片和全片都用 `--data` 把实际合成数据交给 `preflight` 核对。正式交付时，`deliver-check --edit` 还要核对全片通过记录。

**升级触发**：任务从"剪口播 / 转录 / 局部修改"变成"加画面、出样片、做包装"时（用户说"在这版基础上做个样片"也算），就进入了新阶段：先补第 0 步（已有粗剪就用已做的剪辑填第 1、2、5 格），按精做走第 3 步。没有 `director.json` 时，`preflight` 不放行任何合成渲染。

## 0 创作板块

读 [创作板块](director.md)。可以顺手起 [本地看板](board.md)（`board.py serve`，Claude 桌面版用内置浏览器打开，其他客户端打印地址）：决策书、频道档案、素材墙、风格画廊、镜头与确认点一页看完，用户在上面点风格、确认格、过确认点，改文字仍在对话框说。`director.py propose` 从频道档案继承默认值并清点素材，得到创作决策书草稿；总控以编剧身份填归属、有什么、脊梁、一句话、故事线、删留（故事线可先用 `craft.py suggest --edit <edit>` 对一下 18 类 [组合配方](craft.md)，合适就 `craft.py apply` 起草），再以导演身份填风格方向、画面与节奏、声音、预算与自由度（判断依据见 [制作定位](production-profile.md)、[内容到画面](directing.md)、[风格目录](style-catalog.md)），`update --from` 合进去。决策书顶部必须写明当前托管模式（全托 / 半托 / 专业）与会在哪几处停下来问；开工第一句再复述一次。第 7 格的画面档位 `visual_tier` 固定是精做 `full`，`propose` 直接写入，不问用户（见 [总控身份](../agents/system.md#画面档位)）。全托下填完就 `merge`，不等逐格确认（没问过的格记为"自主定"）；半托、专业用户确认后再 `merge`。`merge` 把三层合并写进 `project.md` 的"制作定位"，后续各步读这张表。只问会改变结果的事：新类型、脊梁或栏目把握不大、缺素材、付费、超时渲染。已确认的项目沿用，只补本次变化；局部修改和单纯转录跳过此步。跳过之后任务升级到加画面时（出样片、做包装），回到本步补齐（SKILL.md 的升级触发）。

## 1 剪辑与旁白策略

检查素材和已有转录，识别内容类型、必须保留的内容与真实证据。给出简短的删减、顺序、声音策略，用户确认后执行。用户已批准具体策略时直接做；"做个视频"这类笼统要求先确认删改策略。**按托管模式分支**（`director.py gates` 列出本片要过的确认点）：全托模式下决策书第 5 格的删留就是已批准的策略，直接执行并记理由；半托、专业照常确认，通过后 `director.py gate pass edit-strategy`。

## 2 锁定旁白与主时间线

**按脊梁分两条链**：脊梁是旁白时走下面的剪话链；脊梁是故事线、音乐或用户给的顺序时走 [剪素材链](footage-cut.md)：`footage.py scan` 切镜头、打可用度分、出缩略图墙 → 总控看图写每个镜头是什么 → `select` 按决策书第 4 格的故事线选段（音乐为脊梁时先 `beats` 再按拍取整）→ `render` 拼粗剪预览试看（文件名带"预览"）→ 定下后画面事件用 `{"clip": …}` / `{"beat": …}` 锚点。两种都有时旁白为脊梁，素材只扫描打分做 B-roll。

剪话链按输入模式执行。转录前用 `transcribe_cloud.py estimate` 列出各引擎的可用性、是否上传和预估费用，用户同意后再跑付费引擎（见 [后端发现](backends.md#各后端)）。原始逐字转录和原文单独保存，屏幕文案另记。合成旁白用 `audio_cloud.py`：报价 → 全片生成 → 逐字对齐，全托下不单独停下来试听，配音在 10 秒样片里一起听（新音色或半托、专业才先出试听样，见 [输入与旁白](inputs.md#文案)）。数字人只在用户要求、或决策书第 7 格写明理由建议并经用户确认时才用：配音定稿后交给 [AI 视频制作员](../agents/ai-video.md)：真照片合成进场景作开场画面 → `avatar_cloud.py` 出约 10 秒测试视频（默认 MiniMax H3，备选可灵 4.0、Wan 3.0；中间不停下来确认，用户看过测试视频、按意见调好后再全量，见 [数字人](avatar.md)），它就是有视频底片的人像层。口播剪辑用 `voice_edit.py`：锚点保留表 → 帧对齐 EDL → 核对停顿表与疑点 → 帧精确拼接 → 试听 → 逐字时间表（见 [制作路线与合成](production.md#口播剪辑链)）。卡壳不只是静音，按 [卡壳诊断](production.md#卡壳诊断) 分类处理。**声音先过关**：剪点与疑点的试听合集听过之后，再做依赖它的字幕和画面；自己不能听时，全托下把试听合集和 10 秒样片放在一起交给用户，不单独停下来等。过试听门时用 `hear.py status <edit>` 查[听审记录](capabilities.md#听接缝和记结果)，没听到就交人听，人工确认同样有效。实际旁白定下后再锁帧级时长；无旁白的片子按阅读与动作时长排帧。逐字时间表出来后跑 `cue.py --edit <edit> rhythm --audio <剪后口播>`，得到 `rhythm.json` 与 `节奏总览.md`：每句语速、响度、重音字、句后停顿，以及 10 秒样片建议取哪一段（见 [时间线契约](timeline.md#节奏总览)）。剪辑修订时重跑剪辑链，用 `cue.py sync --revision` 刷新镜头帧位并递增 revision，再用 `plan_tools.py diff` 列出要重渲的镜头，其余复用（见 [改动影响与渲染缓存](timeline.md#改动影响与渲染缓存)）。

## 3 画面方案

1. **内容 → 路线**：读 [内容到画面](directing.md)，逐段判断保留人物、真实素材、Shotcraft 镜头、定制 MG、插画、外部生成或 3D。
   需要动态呈现的段落，按 [解说语法](explainer-grammar.md) 标出句子作用（定义、对比、步骤、数据……），得到画面组织方式和现成组件候选（`motion_index.py search`）。每个动态镜头的作用、检索记录和 Shotcraft 首选/备选按 [导演身份](../agents/director.md#判断顺序) 第 5 步的六步写进 `sentence_role` / `search` / `shotcraft`，画面方案交给用户看之前就要齐。
2. **风格 → 技术**：读 [风格与技术栈](style-stack.md)，风格目录（310 种画面风格，其中 15 种附 mg15 参考成片、59 种是带完整规则与样片的开源风格包 `opuscar-`<!-- full-only -->、171 种带文字参考和示意图<!-- /full-only -->，口播本身的呈现另有一类）先用 `style_tools.py recommend` 缩小范围，只查用得上的大类，不必通读 [全表](style-catalog.md)；每种在 `library/styles/<key>/style.json` 有规范，`style_tools.py show` 查色板、字体、动作档位上限、标志动作和文字参考，决策书第 9 格的自由度决定能用哪些，见 [风格规范](style-spec.md)，把定位里的风格落成全片主风格、本片避开清单，以及每个动态段落的绘制技术与渲染引擎。插画、图标、字体、图片按 [素材来源](asset-sources.md) 选用并记录许可。有模板的风格（如 [白板一镜到底](whiteboard-world.md)）直接从 `assets/templates/` 起步。用户没指定风格时，用 `style_tools.py recommend --edit <edit> --apply` 从不同大类给 3 个方向，各配画廊里的代表帧（真帧 / 生图示意 / 参考片，见 [风格参考片库](style-library.md)），没有图的现场渲染效果草稿；用户发来参考片时 `style_tools.py learn` 进库后直接照它做。决策分工：画面风格由用户确认；绘制技术与渲染引擎由总控决定，在方案里写一句理由即可，用户点名时按用户的来（细则见 style-stack 第 3 节）。
3. **手法卡与表达检索**：动态镜头用到局部手法（转场、文字、声音、知识表达等）时必查 64 项 [表达指导](craft.md#表达导演页与镜头-brief)（`craft.py search`），把参数、禁区和检查问题写进镜头 brief。主风格一定下，写分镜之前**必须**先用 `library_tools.py style-cards <主风格 key>` 取出这个风格的全部手法卡并完整读完：先读"用这个风格做一期"的流程卡（`kind: workflow`，排在最前），再读各段落的卡（每张标了它属于哪些段落）；这个风格的 `learned.breakdown` 指向的本机拆解文件存在、style.json 又写得含糊时（比如字幕入场只写"逐字"），回拆解里查准帧数和数值再做。之后再按段落内容特征用 `search` 检索别的卡。选择表逐段写明用了这个风格的哪几张卡，没用的写一句理由（见 [学习模式](learning.md#制作时调用)）。
4. **镜头比较**：动态段落按 [Shotcraft 选镜头](shotcraft-direction.md) 比较首选与备选，再决定配方适配、配方加定制图解或纯定制 MG。定制缺口成立后读 [定制 MG 灵感与需求写法](mg-prompt-patterns.md)，从精选灵感索引按用途入围、看样片，再写本镜 brief；灵感库在比较 Shotcraft 之后才查。
5. **整片节奏**：先读 `节奏总览.md`：标"响"的句子是强动效位，标"慢"或"长停顿"的是呼吸位（实拍、人物或留白）；文字弹出挂在重音上（`{"stress": …}`），呼吸位挂在句后停顿上（`{"pause_after": …}`）。再排出信息递进、动作强弱、人物回归与阅读停留，写成完整分镜。用代表帧确认风格，用短测确认动作。

用户确认整片画面方案后，技术细节自主推进（`gate pass visual-plan`）。叙事含义、主风格、指定镜头或费用范围要变时再确认。全托模式下画面方案不单独确认：按决策书第 6、7 格和记录的理由直接做，整片只在 10 秒样片停一次。用户授权自主决策时，用记录理由代替逐段确认。

**等确认时不空转**：方案交出去等用户点头的时候，先做与决定无关的准备：提取高清课件与素材、截画廊代表帧、`compose_scaffold.py` 生成工程骨架、字体缺字检查、下载入围样片。方案改了这些也不浪费。风格确认用画廊里已有的代表帧（`style_tools.py show`），没有才渲一张；不为确认风格反复改代表帧。

## 4 分镜头制作

读 [制作路线与合成](production.md)。铺全片前先过 [样片门](qa.md#样片门)：按 `节奏总览.md` 建议的段落做约 10 秒样片（有参考样片照它，没有用开头选定的画廊风格），给用户确认，再铺全片。全托模式下这是唯一一次确认，不能省；通过后 `director.py gate pass reference-clip`，沿用已确认风格的续作可以 `gate skip reference-clip --note` 说明理由。每个镜头独立编号、独立目录，按"静帧 → 短测 → 正式渲染 → 验收"推进，通过后用 `plan_tools.py stamp` 记录渲染指纹再进主片。动态镜头的短测是 2–4 秒视频，看过动态再进主片，文件记进 `short_test`；静帧看不出快推回落、抖动和节奏，所以不能用静帧代替。样片尽量包含全片主要版式（包括重复使用的卡片外壳）；铺全片时出现样片里没有的类型，按已确认的风格直接做，交付时列出来，不再停下来单独确认。合成工程从 `compose_scaffold.py hyperframes --edit <edit>` 生成的骨架起步，只填镜头内容。用合成引擎（Remotion、HyperFrames、HTML）渲染前，先用 `plan_tools.py snapshots` 列出截帧时刻（每镜起止、衔接前后 0.1 秒、中点），逐张看过并用 `--frames-dir` 记录，再跑 `plan_tools.py preflight <edit> --data <合成数据>`。做开头 10 秒样片，两次 `snapshots` 和一次 `preflight` 都加 `--until 10`。只缩短截帧范围，决策书模式、计划、合成数据的 `source_plan_sha256` 和已定主风格的检查结果照常核对。做全片，三次都去掉 `--until`。通过后写 `verify/preflight.json`。用风格模板（`assets/templates/`）或其他带 `window.renderAt(t)` 的逐帧工程时，渲染整片前再跑 `layout_check.mjs`（几秒，见 [命令速查](commands.md)），结果写 `verify/layout.json`，报出的出画、压字幕、文字裁切修完再渲；截帧看不全的问题靠它补。短测与类型样片合成一次渲染再切开（见 [HyperFrames](production.md#hyperframes)）。所有定制 MG 遵守 [确定性渲染契约](mg-prompt-patterns.md#6-确定性渲染契约硬性)：画面只由帧号决定，并通过重复帧与乱序帧一致性检查。用到 Remotion、HyperFrames、图像或视频生成时，加载当前会话实际可用的对应 Skill 或工具并先读其规则。多个独立镜头可以并行制作，主时间线只由总控修改。精做片过了样片门之后，待做的动态镜头有 4 个及以上、宿主又支持子 agent 时，按 [分工与派活](delegation.md) 派给 [镜头制作员](../agents/shot-maker.md)，截帧多时派 [质检员](../agents/qc.md) 先核对一遍；样片本身由总控自己做，交回的截帧总控自己看过再合渲短测。

## 5 合成与交付

读 [时间线契约](timeline.md) 与 [验收与交付](qa.md)。先跑 [风格合规检查](style-spec.md)（`style_tools.py check --edit <edit> --frames <静帧目录>`：自由度、风格一致、禁用项不通过就不合成；可读性、动作档位、色板偏差逐条看过），再跑 `plan_tools.py check <计划> --ready` 和不带 `--until` 的全片 `preflight`，再对实际渲染做逐镜头与整片验收（含风格一致性和手机尺寸可读性），过 [独立终检](qa.md#独立审查)（给终检看的只渲完整版一支；终检后必修项修一轮，再出完整版、随包版和手机预览），通过后交付成片和可继续修改的工程。正式交付前必须跑 `media_tools.py deliver-check --edit <edit>`（成片对照原素材或交付规格；用合成引擎做的片子要有当前计划的全片 `verify/preflight.json`，样片记录不能用于正式交付；报告写进 `verify/`），不通过不交付；草稿、预览渲染的文件名带"草稿/预览"字样，不得当成片交付（见 [交付规格门禁](qa.md#交付规格门禁硬性)）。

