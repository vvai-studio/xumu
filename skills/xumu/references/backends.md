# 后端发现与能力边界

## 发现顺序

本 Skill 随分发包提供 `video-use` 与 `video-shotcraft` 源码，安装后与 `xumu` 位于同一个 `skills/` 目录。每个后端按以下顺序查找，找到即停：

1. **当前会话已加载的同名 Skill 或工具**。Claude Code 中插件 Skill 带前缀，如 `remotion:remotion-create`、`hyperframes:hyperframes`；Codex 中名称可能不同。
2. **用户明确指定的位置**。
3. **相邻目录**：从本文件向上定位 `xumu/`，再到同级的 `video-use/`、`video-shotcraft/`。
4. **个人配置** `backends.local.json`（可选，不随分发包提供；格式见 `backends.local.example.json`）：记录本机解释器、参考库、媒体目录等位置。带版本号的缓存目录用其中的 glob 匹配并取最新版本。

不猜测任何人电脑上的盘符、用户名或插件缓存路径。只检查本次路线需要的后端。路径存在只说明文件在；能否调用、账户是否登录、是否有余额与上传授权，以实际工具调用为准。`project.md` 记录实际使用的版本或文件哈希。

## 各后端

- **Video Use**：读取相邻 `video-use/SKILL.md` 与任务相关的 helper。剪辑和转录前运行 `scripts/setup_env.py`（先 `--check`，经用户同意再安装）。若安装器创建了 `video-use/.venv`，用对应平台的 Python 解释器运行 helper；否则验证当前 Python 环境。检查密钥只判断变量是否存在，不输出密钥或整份 `.env`。
- **转录引擎与费用（先确认再跑）**：转录前运行 `transcribe_cloud.py estimate <素材…>`，把表格给用户看：总时长、各引擎是否可用、是否上传音频、预估费用。用户选定引擎并同意上传与费用后才运行；用户没表态时只用本地引擎。

  | 引擎 | 怎么跑 | 特点 |
  |---|---|---|
  | 本地 faster-whisper | Video Use `transcribe.py`（没有 ElevenLabs 密钥时） | 免费、不上传；单说话人；`VV_WHISPER_MODEL=medium` 或 `large-v3` 中文更准。先用 `setup_env.py --check` 做冒烟测试 |
  | ElevenLabs Scribe | Video Use `transcribe.py`（有 `ELEVENLABS_API_KEY` 时自动使用） | 说话人区分、音频事件 |
  | Azure 快速转录 | `transcribe_cloud.py run --engine azure` | 同步返回、直接上传本地文件；`AZURE_SPEECH_KEY` 加 `AZURE_SPEECH_ENDPOINT` 或 `AZURE_SPEECH_REGION` |
  | 阿里云 Fun-ASR（国际版） | `transcribe_cloud.py run --engine funasr` | 中文便宜；`DASHSCOPE_API_KEY`，接口只收网址：用 `--audio-url`，或尝试官方临时存储（文档写明只在北京区可用） |

  `transcribe_cloud.py` 写出的转录与 Scribe 格式相同，存在 `<edit>/transcripts/<名称>.json`，Video Use 会当作缓存直接用，后续打包与 `voice_edit.py` 不变。它不带 `--confirmed` 不会上传。Azure 与 Fun-ASR 两个适配器按官方文档写成、用模拟返回测过，**还没有用真实账户跑过**；第一次实际使用时核对结果并记进 `project.md`。
- **Video Use 的 `.env`**：Video Use 先读它自己目录下的 `.env`，再读环境变量。那里有 `ELEVENLABS_API_KEY` 时，即使环境变量没设，也会直接走付费的 Scribe（`estimate` 和 `setup_env.py` 会提示）。想用本地引擎时，先告诉用户这一点，由用户决定是否临时移走该文件。
- **本地转录的已知问题**：部分 Windows 电脑上 ctranslate2 4.7 / 4.8 一加载模型就崩溃（进程直接退出，Python 捕获不到）。`setup_env.py` 会在独立子进程里试加载模型，检测到崩溃时提示改装已验证可用的 ctranslate2 4.6.0。
- **Video Shotcraft**：读取相邻 `video-shotcraft/SKILL.md`、`references/shots/`、`gallery/api/library.json` 及选定的准确 demo，按 [Shotcraft 选镜头](shotcraft-direction.md) 使用。分发包包含卡片和实现源码，不包含 Mixkit 第三方音频；需要声音时用接收方自己已获授权的素材。读卡不需要 `npm install`，依赖只装在使用它的镜头项目里。本地动态 MP4 样片可能缺席，按导演接入核对在线样片或自行短测，不能冒称已看过。上游 Skill 保持只读。
- **定制 MG 灵感索引**：自带 `references/mg-inspiration-index.json`（32 条精选，只有链接与中文摘要），用 `scripts/mg_inspiration.py` 按用途筛选读取，不整份载入。样片与原提示词在线读取；不可访问时标"未验证动态参考"，不阻塞制作。它只提供写法与手法参考，不附带可复用代码或素材。
- **动效参考库**（只读，可选）：gongnyang/awesome-ai-motion、bang-motion 与 HyperFrames registry 元数据，由 `motion_index.py fetch` 下载到参考库目录（环境变量 `XUMU_REFS`，或个人配置的 `refs`，默认与 `skills/` 同级的 `_refs/`），再 `motion_index.py build` 建索引后检索。许可见 [素材来源](asset-sources.md#7-动效与组件参考库本机只读)。没有下载时，解说语法与风格目录里的组件编号仍可作为线索，在线查阅原仓库。
- **手法库**：手法卡在本 Skill 的 `library/`；素材目录由环境变量 `XUMU_LIBRARY_MEDIA` 或个人配置的 `learning.media_root` 指定。见 [学习模式](learning.md)。个人配置里登记的其他只读参考库，同样只读检索。
- **Remotion**：有可用的官方 Remotion Skill 时按当前安装版本读取 `remotion-best-practices`，按任务再加 `remotion-create`、`remotion-render`；没有时查官方文档并在项目内安装相容的 Remotion 包。工程依赖版本由项目 `package.json` 决定，与文档 Skill 版本无关；升级前先做兼容验证。
- **HyperFrames**：加载 `hyperframes` 及相关子 Skill，按其规范编写与渲染；版本锁定在项目 `package.json`。作为主合成引擎的已验证版本与实测经验见 [制作路线与合成](production.md#hyperframes)；作为按需后端的用法见下文。
- **Python 与 FFmpeg**：Windows 上 `python`、`python3` 可能是微软商店占位符（会静默返回错误结果），用实际可用的解释器路径运行本 Skill 的脚本，数值计算也在该解释器里做。FFmpeg 9 已移除 `-filter_complex_script`，滤镜图写进文件时用 `-/filter_complex <文件>`。
- **HTML 逐帧**：需要 Node、项目内安装的 Playwright 与 FFmpeg。
- **Three.js / p5.js / Manim**：按路线需要装在项目内，先渲一帧验证。
- **声音后端（合成旁白）**：用 `audio_cloud.py`，按用户本机配置调用其服务商，见下文 [声音后端](#声音后端)。
- **外部图像、视频**：通过当前会话的工具确定可调用的具体服务。Skill 或工具名称存在，不证明账户、余额、上传授权或生成能力。

## 声音后端

合成旁白和配乐走 `scripts/audio_cloud.py`，音效用本地的 `scripts/sfx_synth.py`。服务商、音色、预算都在用户自己的 `backends.local.json` 的 `audio` 段里（格式见 `backends.local.example.json`），密钥只放在其中 `key_env` 指定的环境变量里。分发包不含任何人的音色、地址或密钥。

**接入与检查**

1. 复制示例配置的 `audio` 段，填 `providers`（`type` 按接口格式选：`gateway-media` 多模型网关，带估价与渠道；`lk-media-task` 创建任务后轮询的接口），设好环境变量。
2. `audio_cloud.py doctor`：检查配置、密钥是否存在（只判断有没有，不输出值）、能否连通，并列出账号下的音色。免费。
3. `audio_cloud.py voice list` 查到音色 ID，`voice register <名字> --provider <服务商> --yes`（用户确认后）写入本机配置，同时记下 `owner` 与 `consent`。只登记本人或已取得书面授权的声音。

**付费调用规则**（所有付费生成通用）

- 先报价：支持估价的服务商列出每个渠道的价格和 24 小时成功率，选最便宜的渠道并钉住；它的成功率低于 `budget.min_success_rate` 时在报价里说明。不支持估价的服务商按配置的单价估算；单价未知时不能自动执行。
- 预计费用不超过 `budget.confirm_over`（用户自己设的免确认额度）时，报价后直接执行，这是用户本人的长期授权；超过时把报价给用户看，同意后用 `--max-cost <金额>` 再运行。`--confirmed` 始终必需。
- 失败不自动换渠道：把失败原因、"失败的任务服务商会自动退款"和备选渠道的价格告诉用户，由用户决定。
- 每次提交先写进 `<edit>/audio_log.json` 再查询结果；中断后重跑同一命令会继续查询原任务，不会重复付费。原文、音色与参数都没变的段落直接复用缓存。

**配乐**（`audio_cloud.py music …`，配置在 `audio.music`：服务商、模型、默认参数、`license`、混音参数）

1. 先看定位要不要音乐：专业、敏感或需要安静阅读的段落让音乐退后，甚至不用。用户有自己授权的音乐时优先用它，直接从第 3 步开始。
2. 写需求：风格从已确认的画面风格推出（例如综艺花字 → 俏皮、拨弦、尤克里里），默认纯音乐并排除人声和说唱；不点名在世歌手或具体歌曲。`music generate --edit <edit> --prompt … --style … --confirmed` 按上面的付费规则报价、选渠道。一次通常返回两首，都下载为候选，并自动用本地转录检查有没有人声（`music check` 可以单独跑）；`license` 写进日志，没声明时交付前问用户能否商用。
3. `music fit <曲> --len <片长> --out …`：从乐曲真正开始的地方截取片长，头尾淡入淡出；曲子比片子短时，在一个强起拍处循环并交叉淡化。
4. `music mix --music <截好的曲> --video <带旁白的片> --out …`：音乐整体降低（默认 -11dB），旁白出现时侧链再压低，最后两遍响度归一（默认 -14 LUFS、峰值 -1.5 dBTP）。用户说"大一点 / 小一点"时用 `--duck-db` 本地重混，不重新生成。
5. 两首候选各混一版给用户试听，选定后再进成片。
6. 用户对音乐本身不满意（风格、乐器、情绪、节奏、太抢）时，回到第 2 步：先复述要改的点，按用户的意见改写 `--prompt` / `--style`（不想要的元素写进排除项），换一个新的 `--name`（如 `bgm2`、`bgm3`），免得覆盖上一轮的候选；按付费规则**重新报价**，再生成一轮，同样过人声检查、截取、各混一版试听。需求和名字都不改时命令会直接复用上一轮结果，不算重新生成。只是音量大小的意见用第 4 步的 `--duck-db` 本地重混，不重新生成、不花钱。连续几轮都不满意时，建议改用用户自己有授权的音乐，或这段不放配乐。

**音效**（`scripts/sfx_synth.py`，本地合成，不花钱，也没有授权问题）

- 预设：`pop`（花字、贴纸弹出）、`click`（界面点击、逐字出现）、`ding`（重点、标签）、`sparkle`（闪光）、`whoosh`（转场）、`thud`（落地）。`--pitch`、`--length`、`--seed` 让相邻的同类音效听起来不完全一样。
- 时间点取画面事件的 cue 时间（例如花字比语音晚 2 帧出现，音效就落在同一帧），写成 `events.json`，`sfx_synth.py track events.json --len <片长> --out sfx.wav` 合成一条音效轨；音效峰值一般比人声低 10～15 dB。
- 音效轨先和旁白合在一起，再用 `music mix` 加配乐；在 `visual-plan.json` 里按镜头登记 `sfx` 条目时，`file` 用单个音效（`sfx_synth.py make`）。

**没有配置时**：明确告诉用户缺少配音或配乐接口，给出选项：配音可以自己录音（推荐，走原声剪辑链）、按上面的步骤配置接口、或做无旁白的片子；配乐可以用用户自己有授权的音乐，或不放配乐。不悄悄改用其他免费引擎。

## 不可用时

告诉用户缺少的最小条件，同时推进不依赖它的工作：草案、镜头任务、代码可视化、手工生成交接包。安装插件、购买、切换供应商需用户同意；密钥只留在环境变量里。关键依赖缺失且没有已授权的替代时，停在受阻阶段。

第三方 Skill 的代码只在项目内适配，其全局行为保持原样。序幕吸收 Video Use 的生产正确性、Shotcraft 的选镜头与编排方法、风格技术栈的绘制手法，由一个总控统一时间线与确认流程。

## HyperFrames 按需接入

HyperFrames 是另行安装的独立插件，不随本包分发。除了被选为主合成引擎（见 [风格与技术栈](style-stack.md#3-渲染引擎)），它只在下列三个条件之一成立时使用；每次直接调用对应子 Skill，不经过 `/hyperframes:hyperframes` 入口，不跑它的需求访谈，不建立第二条主时间线。条件不成立就不读取 HyperFrames 文件；它的子 Skill 文档很大，只为实际要做的那一项加载。

| 触发条件 | 调用 | 产物如何回到本片 |
|---|---|---|
| 用户明确要"字幕放在人物后面"、特效字幕、"炸"字幕，或点名其字幕风格 | `/hyperframes:embedded-captions` | 带字幕的人物段 MP4，作为该时间段底片 |
| 用户点名的效果或质感（如 CRT、故障、胶片颗粒、地图、终端窗口）在 Shotcraft 中没有对应卡 | 先 `npx hyperframes catalog --query "<英文描述>" 2>/dev/null \| head -12` 搜一次（按相关度排序，只看前 8 条；查询必须用英文，中文返回空），或用 `motion_index.py search` 查本地元数据；有合适条目再加载 `/hyperframes:hyperframes-registry` 安装使用 | 单独渲染的镜头 MP4，或 `--format webm/mov` 透明叠加层 |
| 需要配乐或音效而用户没有授权素材，且用户同意使用 HeyGen 账户 | `/hyperframes:media-use` 的 `resolve --type bgm/sfx` | 固定到本地的音频文件 |

通用规则：

- **工程位置**：每项在 `edit/shots/<shot_id>/hyperframes/` 独立建工程，不写进用户原素材目录或本 Skill 目录。
- **时间与记录**：时长和起点以 visual-plan.json 为准。效果库镜头记 `route=mg`，并在 assets.json 记条目名和"HyperFrames Registry"；背后字幕人物段记 `route=real`，注明字幕由 embedded-captions 生成；配乐音效在 assets.json 记来源与授权条款。
- **不用的部分**：它的 faceless-explainer、talking-head-recut、product-launch-video、general-video 与本 Skill 功能重叠，本 Skill 主导的项目不调用。
- **权限**：首次运行可能安装 npm 依赖、下载抠像与转录模型，media-use 需要 HeyGen 账户登录；这些都先告知用户再做。不自动运行 `skills update`，不自动发送 `hyperframes feedback` 缺口报告（会把查询发到外部），需要时先问用户。

### 背后字幕的衔接

embedded-captions 要求单人、单镜头、原片不做改动，自己做抠像并把字幕合成进人物画面。接入时：

1. 只把剪辑后人物可见、无全屏覆盖的连续片段逐段送入；全屏 MG 段不送。
2. 转录复用本片已锁定的词级转录：换算成该片段的相对时间，写成 `{ "words": [{ "text", "start", "end", "type": "word" }], "language_code" }` 放进其工程的 `transcript.json`，它检测到后会跳过重新转录。它自己的转录与本片不一致时，以本片锁定文本为准。
3. 字幕规范只有一套：人物段由 embedded-captions 出字幕；全屏 MG 段由本 Skill 按它输出的底部字幕（rail）的字体、字号、颜色和位置补齐，并在 project.md 记录这套规范。
4. 这是"字幕最后烧录"的唯一例外：人物段在叠加覆盖层之前已带字幕，所以这些段的覆盖层不能遮挡字幕区和背后大字；叠加后逐段抽帧检查。
5. 默认用安静的底部字幕，背后大字每个段落最多一个，遵循它自身"embed 要少而精"的规则。

## 配置

分发包不含个人路径配置、凭据、cookie 或已安装的二进制。个人配置 `backends.local.json` 只存非秘密的路径线索，以及声音后端的服务商地址、音色 ID 与预算，已列入 `.gitignore`；API key、cookie、令牌不写进去。作者机上的版本核验值不作为接收方可用性证明。plan_tools 只校验与导出计划；后端调用由 Agent 按路线执行，并留下渲染与验收证据。
