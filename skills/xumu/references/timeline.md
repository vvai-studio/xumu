# 时间线与镜头交接契约 v1

## 范围

`visual-plan.json` 是本 Skill 的中间协议，由 Video Use 的实际 EDL 输出构建，与 EDL、Remotion props 相互独立。项目脚本负责把标准化清单转成具体的 Sequence 或合成参数。

v1 规则：整数 fps、整数帧、半开窗口 `[from, from+duration)`，背景硬切，覆盖层可以重叠。29.97 等分数帧率素材先确定交付帧率并转码。分数帧率、变速与背景交叉转场，扩展协议后再使用。

文件路径相对 `visual-plan.json` 所在目录解析，也可以用本地绝对路径。外部生成的 URL 先回收为本地文件。路径按当前系统书写；JSON 里不放凭据。

## 示例：3 秒无旁白 MG

以下是规划示例。`--ready` 前需要实际制作、验收，并更新状态与资产版本。

```json
{
  "schema_version": 1,
  "input_mode": "text",
  "timeline": {
    "revision": "edit-v1", "locked": false,
    "fps": 30, "total_frames": 90, "width": 1080, "height": 1920
  },
  "narration": {"kind": "none"},
  "shots": [
    {
      "id": "shot-001", "timeline_revision": "edit-v1",
      "role": "background", "route": "mg",
      "engine": "remotion", "style": "flat-diagram",
      "from_frame": 0, "duration_frames": 90,
      "quote": "把三个来源的资料统一分类。",
      "purpose": "解释多来源汇聚到一个分类步骤",
      "screen_text": "收集 → 分类",
      "audio_policy": "silent", "status": "planned"
    }
  ],
  "sfx": []
}
```

## 字段

- `schema_version`：整数 1。
- `input_mode`：`video | audio | text`。
- `timeline`：非空 `revision`、布尔 `locked`、整数 `fps`（1–120）、`total_frames`、正偶数 `width`/`height`。首次镜头规划与最终渲染分别记录锁定状态。
  - **一镜到底的整片**（3D 台面、长镜头世界这类风格）：整片是一个合成工程，计划里记成 **1 个镜头**（`route` 按实现写 `three` 或 `mg`，`engine` 写 `three` / `html`），段落和节点写进 `inner_cues`，不要为了凑格式拆成几个假镜头；截帧时刻照样从 `inner_cues` 生成。
  - 出处角标、落版的出处行是风格要求的标注，不算 `screen_text`，不受 `text_limits` 和阅读速度限制；写在镜头 `purpose` 或 `props.attribution` 里。
  - 可选 `text_limits`：`{"max_chars_per_line": N, "max_lines": M}`，`check` 按它查每个镜头 `screen_text` 的行数与每行字数；超了在计划里断行或缩短，不在渲染时将就。
  - 可选 `caption_area`：字幕区 `{"x", "y", "w", "h"}`（画布比例 0～1）。与任何镜头的 `reserved` 相交即报错。
- `narration.kind`：`original | tts | none`。非 none 时包含 `file`、`locked`、`timeline_revision`；就绪时文件存在、旁白已锁定、revision 与时间线一致。none 时不带旁白文件。是否保留底片音轨按下文"唯一主声音"处理。
- 可选 `base_video`：仅 video 模式可用，包含 `file`、`timeline_revision`、`verified`，代表已实际完成的整条主剪辑底片。就绪时文件存在且已验收。
- `shots`：零个或多个镜头。有完整 video 底片时可以没有增强镜头；没有底片时，background 镜头从第 0 帧无缝覆盖到 `total_frames`。背景之间不重叠；overlay 可以重叠，按数组顺序后者压在前者之上。
- 镜头必填：唯一非空 `id`、`timeline_revision`、`role=background|overlay`、`route=real|shotcraft|mg|illustration|external|three`、非负 `from_frame`、正 `duration_frames`、非空 `purpose`、`quote`（无旁白时可为空）、`screen_text`、`status=planned|awaiting_approval|waiting_external|rendered|verified`、`audio_policy`。
- 镜头可选：
  - `engine`：`remotion | hyperframes | html | manim | ffmpeg | external`，填写时校验取值。
  - `style`：非空字符串，取 [风格目录](style-catalog.md) 的 key，或 project.md 中定义的新 key。
  - `anchor`：这个镜头时间的来源，`{"start": <引用>, "end": <引用>}` 或 `{"start": <引用>, "frames": N}`，见下节。有 anchor 的镜头，`from_frame`/`duration_frames` 由 `cue.py sync` 生成。
  - `props`：镜头的可调参数（文案、颜色、数值、开关），镜头代码从这里读取。
  - `inputs`：渲染这个镜头用到的源文件或目录（代码、brief、props 文件、素材），相对计划目录。只列源文件；目录按内容递归计算，跳过点开头的文件夹及 `node_modules`、`__pycache__`、`dist`、`build`、`out`，任何镜头的 `asset.file` 都不计入。
  - `inner_cues` / `inner_frames`：镜头内部跟字的时刻（某个词出现时弹出、敲击）。`inner_cues` 写 `{"名称": <引用>}`，`cue.py sync` 换算成 `inner_frames`（相对镜头起点的帧），镜头代码从 `inner_frames` 读取。
  - `reserved`：镜头里不能被字幕盖住的区域，`[{"name": "作品墙", "x": 0, "y": 0.75, "w": 1, "h": 0.25}]`（画布比例）。
- `audio_policy`：`silent` 或 `separate`。视觉文件自身的音轨一律不自动混入；`separate` 必须有对应的 SFX 条目。
- `route=shotcraft` 时另需 `card` 与 `style_key`。计划工具只检查非空，名称真实性对照上游索引人工核对。
- `route=shotcraft|mg` 的镜头进入 `rendered`/`verified` 前（以及 `--ready` 时）必须有 `refs_viewed`：`[{"id": "sc:<style-key>", "sheet": "verify/refs/refs_sheet_1.jpg"}, …]`，`sheet` 是 `motion_index.py frames` 截出的图，文件必须存在；shotcraft 镜头选中的 `sc:<style_key>` 必须在里面。确实没有样片可看时写 `{"none": "<原因>"}`。不进渲染指纹。
- `route=shotcraft|mg` 的镜头从 `awaiting_approval` 起（以及 `rendered`/`verified`、`--ready` 时）必须有画面方案记录，均不进渲染指纹：
  - `sentence_role`：句子作用，取 [解说语法](explainer-grammar.md#2-句子作用--画面语法) 第 2 节的名称。
  - `search`：`[{"cmd": "motion_index.py search …", "hits": ["gn:…", "sc:…"]}]`，至少一条；没命中时 `hits: []` 并写 `note`。
  - `shotcraft`：`{"primary": <卡名>, "alt": <卡名>, "reason": <理由>}`（`alt` 可省）；没有合适的卡写 `{"none": "<原因>"}`。`route=shotcraft` 时 `primary` 必须是 `card`、它的末段或 `style_key`，不能写 none。
- `route=shotcraft|mg` 的镜头进入 `rendered`/`verified` 前（以及 `--ready` 时）必须有 `short_test`：`{"file": "shots/<id>/短测.mp4"}`，2–4 秒的动态短测视频，文件必须存在，扩展名是视频格式。
- 镜头 `asset`：`file`、`timeline_revision`、布尔 `alpha`，可选 `render_key`（由 `plan_tools.py stamp` 写入，见 [改动影响与渲染缓存](#改动影响与渲染缓存)）。就绪时镜头为 verified、文件存在，资产绑定当前 revision，或 `render_key` 与当前渲染输入一致。background 不透明，透明内容放在 overlay；透明与否由媒体实际编码决定。
- `sfx`：数组，每项含唯一 `id`、`shot_id`、当前 `timeline_revision`、非负 `offset_frames`、正 `duration_frames`、`gain`（有限值，0–4）、`file`。音效位于绑定镜头内部，该镜头 `audio_policy=separate`。全片音效分配到相应镜头窗口；主旁白不放进 sfx。

持续 BGM 暂不进入镜头协议：在 `project.md` 记录来源、起止、音量与淡入淡出，由制作工程单独管理。`narration.kind=none` 时也可以有 BGM。

## 时间引用

画面事件（镜头起止、动画元素出现、贴纸、人像放大、音效）的时间写成**引用**，由工具换算成秒和帧。开场长度、剪辑、插入段一变，重新换算就全部顺延，不必逐处改秒数。

**数据来源**（都在 edit 目录）：
- `cue_chars.json`、`sections.json`：`voice_edit.py cues` 生成，逐字记录剪后口播里每个字的起止秒数，以及每段的起止。
- `timing.json`：fps、插在口播之间的非口播段（开场混剪、片头）、片尾留白：

```json
{"fps": 30,
 "inserts": [{"id": "montage", "after_section": "O1", "frames": 588}],
 "tail_frames": 18}
```

插入段的位置可写 `after_section`、`before_section` 或 `at_voice`（口播时间秒数）；它之后的所有口播时刻自动后移。

**引用写法**（`offset` 为秒，可选）：

| 写法 | 含义 |
|---|---|
| `{"cue": "跟地图", "section": "B09"}` | 这段里"跟地图"第一个字开始的时刻；标点忽略 |
| `{"cue": "跟地图", "edge": "end", "occurrence": 2}` | 第 2 次出现时最后一个字结束的时刻 |
| `{"section": "B02", "edge": "start" \| "end"}` | 段落起止（段尾落在紧随其后的插入段之前） |
| `{"insert": "montage", "edge": "start" \| "end"}` | 插入段起止 |
| `{"clip": "c0103", "edge": "start" \| "end"}` | 粗剪里某段素材的起止（[剪素材链](footage-cut.md) 的 `edl_footage.json`） |
| `{"beat": 12}` / `{"beat_near": 12.3}` | 第 13 拍（从 0 数）/ 离 12.3 秒最近的一拍（`beats.json`） |
| `{"stress": "B03.2"}` / `{"stress": "B03"}` | 这句的重音字（最响处）开始的时刻 / 这段里最响那句的重音字（`rhythm.json`） |
| `{"pause_after": "B03.2"}` | 这句最后一个字说完的时刻；加 `"edge": "end"` 是下一句开口的时刻（`rhythm.json`） |
| `{"at": 0.0}` | 节目绝对时间，只用于片头、片尾这类与口播无关的时刻 |

没有旁白的片子不需要 `cue_chars.json` 与 `sections.json`，`cue.py` 只靠 `edl_footage.json` 与 `beats.json`；两者都有时可以混用。

规则：
- 能用 `cue` 就用 `cue`，跟着语义词走；`at` 只用于与口播无关的时刻。
- 只匹配到文本前缀时，工具会给出 warning，说明转录与引用文本有出入，检查后改准引用。
- 在项目的合成生成脚本里通过 `from cue import Timing` 调用同一套解析，不在脚本里另写换算或手填秒数。
- 剪辑或插入段变化后：重跑 `voice_edit.py cues` → `cue.py sync --revision <新版本>` 生成新版计划（计划、镜头、音效的 revision 一起递增）→ 更新 `total_frames` → `plan_tools.py diff` 列出影响 → 只重渲需要的镜头 → `plan_tools.py check`。sync 会把窗口或 `inner_frames` 变过的 verified 镜头降为 rendered，提醒重新检查。
- 镜头内部跟字的时刻写进 `inner_cues`，不要在镜头代码里另用 `Timing` 解析。代码里自行解析的时刻不进渲染指纹，剪辑后会被误判为可复用；实在需要时把 `cue_chars.json` 列入该镜头的 `inputs`（代价是每次剪辑都重渲）。

```text
python <skill>/scripts/cue.py --edit <edit> sections
python <skill>/scripts/cue.py --edit <edit> resolve '{"cue": "跟地图", "section": "B09", "offset": 2.4}'
python <skill>/scripts/cue.py --edit <edit> sync <edit>/visual-plan.json --out <edit>/visual-plan.r2.json --revision r2
```

### 节奏总览

`cue.py --edit <edit> rhythm --audio <剪后口播>` 读 `cue_chars.json` 和剪后的口播音频（成片或 `voice_edit.py render --audio-only` 出的 WAV，秒数要和逐字时间表一致），按句读（句号、问号、逗号、顿号等）、0.35 秒以上的气口和段落把口播切成短句，不到 3 个字的并进前一句（编号 `B03.2` 表示 B03 段第 2 句），每句量：

- 时长、字数、语速（字/秒）；平均响度（dB）；
- 重音字：句内每个字的响度（10 毫秒平滑后的峰值）最高的那个，跳过"的、了、个、就"这类虚字；连在一起的数字或英文字母算一个整体（"2000""AI"），不会只标出"2"；以及它是全句平均的几倍；
- 句后停顿：到下一句开口隔了多久。

再打三种标记：响度排在前四分之一、且比中位数高 1.5 dB 以上的句子标"响"（强动效位；口播压过动态、整片差不多响时就很少标）；1 秒以上、语速不到中位数四分之三的标"慢"；句后停 0.6 秒以上的标"长停顿"。"慢"和"长停顿"是呼吸位：实拍、人物或留白。另给 10 秒样片的建议段落：开头那一段里有"响"的句子就从开头起，否则取全片最响的一段（都按整句对齐，不超过目标长度 3 秒）；再从这段以外挑一句最响、放得下的"响"句接在后面，合计不超过 15 秒。

产物 `rhythm.json`（给工具读）和 `节奏总览.md`（给人看，时间换算成成片时间）；已有时拒绝覆盖，重跑加 `--force`。剪辑改了要重跑 `voice_edit.py cues` 和 `rhythm`，再 `cue.py sync`；`stress` / `pause_after` 引用会跟着新的句子时间走。转录没有标点时靠气口切；气口偶尔落在词中间（例如"把工 / 拆分"），引用时以实际的字为准。

## 改动影响与渲染缓存

改一处不应整片重做。每个镜头从局部第 0 帧渲染，**渲染指纹**决定它的文件能否继续用。指纹包含：画布 `fps`/`width`/`height`，镜头的 `role`、`route`、`engine`、`style`、`screen_text`、`card`、`style_key`、`props`、`inner_frames`、`duration_frames`，以及 `inputs` 里每个文件的内容。不包含 `from_frame`、`quote`、`purpose`、`status`、`anchor` 与音效：只挪位置的镜头复用原文件，由合成放到新位置。

1. **渲染并验收一个镜头后**：`stamp` 把当时的指纹写进 `asset.render_key`，同时把资产绑定到当前 revision。指纹一致的资产在 revision 递增后仍然有效，不必重新绑定。
2. **修改前后**：`diff <旧计划> <新计划>` 给出影响清单，动手前把摘要告诉用户：
   - `rerender`：需要重渲，附原因（如 `duration_frames: 90 -> 60`、`props changed`、`input changed: shots/s1`）；
   - `reuse_moved`：只换了位置，复用原文件，复查新位置的接缝；
   - `unchanged`：不动；`added` / `removed`：新增或删除；
   - `unverified`：旧资产没有 `render_key`，只比较了计划字段，源文件改动看不到，需确认或重渲后 `stamp`；
   - `composite`：旁白、底片、音效或总长变化，只需重新合成。
3. **随时**：`stale <计划>` 列出哪些镜头文件仍然有效、哪些过期。`check` 也会对有 `render_key` 但已过期的资产报错。

```text
python <skill>/scripts/plan_tools.py stamp <edit>/visual-plan.json --shot <id> [--shot <id> …] --force
python <skill>/scripts/plan_tools.py diff <edit>/visual-plan.r1.json <edit>/visual-plan.r2.json
python <skill>/scripts/plan_tools.py stale <edit>/visual-plan.json
```

`stamp` 用 `--out` 写新文件，或用 `--force` 原地更新计划（只改被盖章镜头的 asset）。指纹只认 `inputs` 里声明的文件：没列进去的源码、共享设计规范或字体改了，工具发现不了，所以共享文件也要列进依赖它的镜头。整片作为一个合成工程渲染的路线（如 HyperFrames 白板一镜到底）是一个大镜头，任何改动都整片重渲。

## 渲染前截帧

先跑 `snapshots` 列时刻，逐张截帧、看过，再加 `--frames-dir <截图目录>` 跑一次。做开头 10 秒样片，两次都带 `--until 10`，再跑 `preflight <edit> --data <合成数据> --until 10`。做全片，三次都去掉 `--until`。HyperFrames 的截图在工程的 `.hyperframes/artifacts/snapshots/<本次>/`，其他引擎用 `verify/snapshots/`。

`verify/snapshot_times.json` 记下截帧范围和时刻。`until_frame` 是从第 0 帧起覆盖的帧数。时刻包括首尾帧、每镜起止与衔接前后 0.1 秒、每镜中点和各个 `inner_frames`。`at` 可直接给 `hyperframes snapshot --at`。图片数至少要和时刻数一样多。早于计划修改时间的图不计，图片内容仍要逐张看。

有镜头时，`preflight --until <秒>` 要求从开头覆盖到样片终点。全片截帧记录也能满足这个要求。不带 `--until` 的 `preflight` 和 `check --ready` 都要覆盖全片。旧记录按截止秒数和截帧时刻能确认的较短范围算。看不出范围就重跑 `snapshots`。改计划要重截，只做 `stamp` 不影响记录。

## 运行工具

```text
python <skill>/scripts/plan_tools.py check <edit>/visual-plan.json
python <skill>/scripts/plan_tools.py check <edit>/visual-plan.json --until 10
python <skill>/scripts/plan_tools.py check <edit>/visual-plan.json --ready
python <skill>/scripts/plan_tools.py export <edit>/visual-plan.json --out <edit>/render-manifest.json
python <skill>/scripts/plan_tools.py snapshots <edit>/visual-plan.json [--until <秒>] [--frames-dir <截图目录>]
python <skill>/scripts/plan_tools.py preflight <edit> --data <合成数据.json> [--until <秒>]
```

工具离线运行，不调用生成服务、不渲染媒体；除 `stamp --force` 外不修改输入计划。`check` 检查类型、时间范围、版本、画面覆盖、声音归属、engine 取值与 anchor 结构。`--ready` 还查锁定、verified 状态、本地文件和全片截帧记录。`export` 查计划结构、锁定、状态和文件，不查截帧记录，再输出绝对文件路径、秒数与输入计划的 SHA256。目标已存在时拒绝覆盖，改用带版本的文件名。

`render-manifest.json` 保留帧时序、route、engine、style，增加 `start_seconds`、`duration_seconds`，SFX 另加全片 `from_frame`。项目级 Remotion/FFmpeg 实现从这里读取数值。

样片和全片合成前都跑 `preflight`。`--until` 只缩短截帧检查范围。`check <计划> --until <秒>` 可先查计划和截帧，不能代替合成前检查。`director.json` 要写明模式（第 7 格还写着已取消的 `plain` / `light` 时不放行，改成 `full`），`visual-plan.json` 要通过 `check`。有镜头且定了主风格，还要核对[风格检查结果](style-spec.md#3-合规检查)。每个 `--data` 文件（合成引擎读的 data.json、变量文件）都要是 JSON 对象，`source_plan_sha256` 要和当前计划文件或去掉盖章信息后的计划内容一致。生成合成数据的脚本要读 `visual-plan.json`，并把它的哈希写进输出。

通过后，`verify/preflight.json` 用 `scope` 标明样片（`preview`）或全片（`full`），`until_frame` 记本次检查从第 0 帧起覆盖的帧数。即使用了全片截图，带 `--until` 的检查也只算样片。重跑失败会让旧的成功记录失效。正式交付时，`media_tools.py deliver-check --edit` 对合成工程只接受当前计划的全片通过记录。

有 `edl_voice.json` 和 `hear.py` 时，两份报告都用 `listen_review` 显示当前剪后音轨 `build/voice_cut.wav` 的[听审记录](capabilities.md#听接缝和记结果)。缺记录或有问题只作提醒，试听门仍按实际听审结果确认。

## 与原片时间的关系

无变速、无交叉转场时：`output_time = output_segment_start + source_time - source_segment_start`。同一源片段重复使用时绑定不同的 `segment_instance_id`；跨剪切的动效拆分或重新设计。定位镜头用实例 ID，而不只是原文件名加时间戳。

## 工具检查的范围

工具不检查：媒体能否解码、帧数与画幅是否真实相符、Alpha 是否存在、声音是否准确、引用数据是否真实、镜头卡是否匹配（零字节文件也能通过存在性检查）。这些由 ffprobe、静帧与短测、试听和 [整片验收](qa.md) 完成。

## 唯一主声音

使用锁定的 narration 时，禁用底片与所有视觉片段的内嵌音轨。若主剪辑底片的音轨就是目标原声，先把它提取并记录为 narration，或在项目脚本中明确只映射它一次。
