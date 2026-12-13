# 命令速查与项目记录

全部脚本的用法一览。身份文件和流程细则只写工具名，参数以本文件和各脚本 `--help` 为准。

## 项目记录

跨片：工作区 `channel/`（`brand.json`、`series/<栏目>.json`、`changelog.md`）。按需生成：`director.json` 与 `创作决策书.md`（本片决策，唯一事实源是 JSON）、`project.md`（定位由 `director.py merge` 写入、确认、主风格与避开清单、进度、续作）、`footage/`（素材扫描、缩略图墙、选段）与 `edl_footage.json`、`beats.json`（剪素材链）、`edl.json`（使用 Video Use 时）、`visual-plan.json`（帧级时序与镜头）、`assets.json`（来源与授权）、`shot-selection.md`（选镜头与 MG 取舍，可并入 project.md）、`shots/<shot_id>/brief.md`（定制 MG 时）、`verify/`（验收证据与自检记录）。只记录实际发生的结果。

## 命令

```text
python <skill>/scripts/check_update.py [--force] [--json]   # 启动时后台跑：比对公开版本列表，只提示不更新
python <skill>/scripts/first_run.py [--check] [--no-key] [--smoke]   # 第一次用的总入口：环境自装 + 相邻 Skill + 动效索引 + 密钥网页 + 配置 + 免费体检
python <skill>/scripts/setup_env.py [--check]          # 每次进实际制作前：自检自装免费依赖（--check 只报告）
python <skill>/scripts/director.py init --workspace <工作区> --name <频道名> --platform <平台>   # 建频道档案（品牌层）
python <skill>/scripts/director.py series add --channel <工作区>/channel --key <栏目> --title <名> [--spine narration|storyline|script|music|order] [--style <风格key>] [--copy-from <栏目>]
python <skill>/scripts/director.py propose --edit <edit> --channel <工作区>/channel [--series <栏目>] [--inputs <素材…>] [--first-time]   # 决策书草稿；第 7 格画面档位直接写精做 full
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
python <skill>/scripts/style_tools.py check --edit <edit> [--assist <辅助风格>] [--forbid <禁用词>] [--frames <静帧目录>] [--strict] [--waive "<理由>"]   # 报告进 verify/。改文案、时长、风格、禁用项或所用规范后重跑，preflight 会核对
python <skill>/scripts/style_tools.py set <风格key> --set 'spec.palette=[…]' --set spec.palette_status=verified   # 首次成片后回写规范
python <skill>/scripts/style_tools.py recommend --edit <edit> [--content 教程] [--tone 克制] [--apply]   # 3 个不同大类的方向配代表帧 → 第 6 格
python <skill>/scripts/style_tools.py learn --ref <参考视频> --key <风格key> [--title <新风格>] [--source <链接>]   # 参考片进库（仅本机）
python <skill>/scripts/style_tools.py gallery estimate | concept --confirmed | set <key> --frame … --kind render | html   # 代表帧与画廊
python <skill>/scripts/style_tools.py gallery sample <opuscar-key…> [--yes]   # 开源风格包的样片：先报大小，--yes 下载到媒体目录
python <skill>/scripts/craft.py recipes [词] | suggest --edit <edit> | apply <配方id> --edit <edit> | search <词> [--layer 转场] | show <id>   # 组合配方与表达指导
python <skill>/scripts/plan_tools.py check <edit>/visual-plan.json
python <skill>/scripts/plan_tools.py check <edit>/visual-plan.json --until 10   # 核对计划和开头 10 秒的截帧记录。渲样片前还要跑 preflight --until 10
python <skill>/scripts/plan_tools.py check <edit>/visual-plan.json --ready   # 有镜头时要覆盖全片，不能与 --until 合用
python <skill>/scripts/plan_tools.py export <edit>/visual-plan.json --out <edit>/render-manifest.json
python <skill>/scripts/plan_tools.py stamp <edit>/visual-plan.json --shot <id> --force   # 镜头渲染验收后记录指纹。只加指纹、不算改计划：已有的截帧记录、preflight、deliver-check 仍然有效，不用重截重跑
python <skill>/scripts/plan_tools.py diff <旧计划> <新计划>      # 修改影响：重渲 / 复用 / 只重新合成
python <skill>/scripts/plan_tools.py stale <edit>/visual-plan.json   # 哪些镜头文件已过期
python <skill>/scripts/plan_tools.py snapshots <edit>/visual-plan.json [--until <秒>]   # 合成渲染前的截帧时刻表（每镜起止、衔接前后 0.1 秒、中点；超过 4 秒的定制镜头再加每秒一张）→ verify/snapshot_times.json，`at` 字段可直接给 hyperframes snapshot --at
python <skill>/scripts/plan_tools.py snapshots <edit>/visual-plan.json [--until <秒>] --frames-dir <截图目录（相对 visual-plan.json 所在目录或当前目录都行）>   # 截过、看过后记录范围。样片两次带相同的 --until，全片两次都不带。新图不够数退出码 1
node <skill>/scripts/layout_check.mjs <模板或工程目录> [--content film/content.json] [--pack] [--out <edit>/verify/layout.json]   # 渲染前的版面检查：不截图，逐帧算位置，报画布文字超出贴图、页面文字出屏；模板有 window.layout() 时再报主体出画、表演时不在画面里、压字幕。几秒跑完，有问题退出码 1
python <skill>/scripts/plan_tools.py preflight <edit> --data <合成数据.json> [--until <秒>]   # 做样片时和两次 snapshots 用相同的 --until，做全片时都去掉。两者都查决策书、计划、数据来源和已定主风格的检查结果，重跑失败会让旧记录失效
python <skill>/scripts/compose_scaffold.py hyperframes --edit <edit> [--out <edit>/compose/hyperframes] [--force] [--preview-end <秒>]   # 从 visual-plan.json 生成 HyperFrames 工程骨架：index.html（每镜一个计时片段）+ compositions/shot-<id>.html（待填的子合成）+ assets/ + data.json（带 source_plan_sha256）+ package.json（锁 0.8.230）；--preview-end 出参考片
```

剪点听审（见[新会话先盲听](capabilities.md#新会话先盲听)和[听接缝和记结果](capabilities.md#听接缝和记结果)）。默认核对 `<edit>/build/voice_cut.wav`。换轨时给 `cuts`、`record`、`status` 传同一个 `--audio`。

```text
python <skill>/scripts/hear.py probe --answer <新答案.json>   # 先听测试音，说出敲击次数和三个音的高低顺序，再打开答案核对
python <skill>/scripts/hear.py window <本地音视频> --start 8 --end 16   # 听第 8 秒到第 16 秒的原声
python <skill>/scripts/hear.py cuts <edit> [--audio <剪后音轨>] [--ids 2,5] [--pad 2] [--with-source] [--max-seconds 12] --save-dir <本轮目录>   # 分批听剪点，按 NEXT 继续，保留每批 BATCH 清单
python <skill>/scripts/hear.py record <edit> [--audio <剪后音轨>] --channel <通道> --verdict ok|issues|unheard [--batch <清单…>] [--finding "2:尾音断了"] [--host <宿主>] [--runner <执行方>] [--model <型号>]   # 听到时一次交齐本轮清单，issues 每个问题写一条 --finding，没听到记 unheard
python <skill>/scripts/hear.py status <edit> [--audio <剪后音轨>] [--json]   # 查当前音轨的覆盖、缺听的剪点和结论，--json 也列出问题条目
```

派活与回执（见[派活单与回执](runner-contract.md)）。`--input` 的路径和 `--allow` 从 `<edit>` 起算，`--brief` 从当前目录找。用外部执行方前先确认素材、权限和费用，再把 `host` 换成执行方名称。只有同一单在同一工作区交原执行方返工，才可用 `--session` 续上次会话。独立终检另开会话。

```text
python <skill>/scripts/dispatch.py new --edit <edit> --job s01 --role shot --runner host --brief s01.md [--input visual-plan.json 镜头帧位] [--requires 看帧] [--allow "shots/s01/frames/*.png"] [--timeout 900] [--model <型号>] [--effort <思考强度>]   # 建单并核对可写范围，返工沿用原编号和角色
python <skill>/scripts/dispatch.py run --edit <edit> --job s01 [--delegate <脚本路径>] [--session <上次会话编号>]   # host 只拍快照，由总控另行派出，外部委托返回后会自动核对改动、写回执
python <skill>/scripts/dispatch.py collect --edit <edit> --job s01   # 宿主工人完成后核对文件改动并写回执
python <skill>/scripts/dispatch.py accept --edit <edit> --job s01   # 总控复查实物后记验收通过，正式文件另行合并
python <skill>/scripts/dispatch.py reject --edit <edit> --job s01 --reason "少了末帧"   # 写明原因退回，第三次拒收由总控接手
python <skill>/scripts/dispatch.py status --edit <edit>   # 看各单最新状态、退回次数、计划是否过期和耗时
python <skill>/scripts/dispatch.py resume --edit <edit>   # 换会话先查待派、在途、超时和交回未验的任务
python <skill>/scripts/dispatch.py usage --edit <edit>   # 查每次派出和收回的记录
```

剪辑与时间工具（用法见 [制作路线与合成](production.md#口播剪辑链)、[时间线契约](timeline.md#时间引用)）：

```text
python <skill>/scripts/voice_edit.py edl <edit>/keeps.json --out <edit>/edl_voice.json --report <edit>/剪后口播_核对.txt
python <skill>/scripts/voice_edit.py render <edit>/edl_voice.json --out <edit>/build/voice_cut.wav --audio-only   # 核对轮：只出声音，几秒钟
python <skill>/scripts/voice_edit.py render <edit>/edl_voice.json --out <edit>/build/voice_cut.mp4 [--size 1080x1920]   # 剪辑定下后导一次画面
python <skill>/scripts/voice_edit.py listen <edit>/edl_voice.json --video <edit>/build/voice_cut.wav --out-dir <edit>/verify/listen [--at 0:52] [--with-source] [--check]   # --check 只转录剪点窗口。否定词、数字、单位或量级不符时，试听清单.md 和剪点核对.md 都列在最前，必须回听原声
python <skill>/scripts/voice_edit.py cues <edit>/edl_voice.json --transcripts <edit>/transcripts --out-dir <edit>
python <skill>/scripts/cue.py --edit <edit> resolve '{"cue": "跟地图", "section": "B09", "offset": 2.4}' '{"clip": "c0103", "edge": "end"}' '{"beat_near": 12.3}'
python <skill>/scripts/cue.py --edit <edit> rhythm --audio <edit>/build/voice_cut.wav [--sample 10] [--force]   # 每句语速、响度、重音字、句后停顿 + 10 秒样片取哪段 → rhythm.json、节奏总览.md
python <skill>/scripts/footage.py scan --edit <edit> --inputs <视频或目录…> [--scene 0.3] [--faces]   # 切镜头、打分、缩略图墙 footage/scan.html
python <skill>/scripts/footage.py beats --edit <edit> --music <曲>                               # 节拍 → beats.json
python <skill>/scripts/footage.py select --edit <edit> [--max-shot 6] [--min-score 50] [--music] | select --from <手选.json>   # 按故事线选段 → footage/picks.json
python <skill>/scripts/footage.py render --edit <edit> [--size 1080x1920] [--keep-audio] [--music <曲>] [--force]   # 粗剪预览 + edl_footage.json
python <skill>/scripts/cue.py --edit <edit> sync <edit>/visual-plan.json --out <edit>/visual-plan.r2.json --revision r2
python <skill>/scripts/transcribe_cloud.py estimate <素材…>    # 转录前：各引擎是否可用、是否上传、预估费用
python <skill>/scripts/transcribe_cloud.py run --engine local <素材> --edit <edit> [--whisper-model small]   # 本地 faster-whisper：免费、不上传、不用 --confirmed
python <skill>/scripts/transcribe_cloud.py run --engine azure|funasr <素材> --edit <edit> --confirmed   # 付费引擎，用户同意后
python <skill>/scripts/key_setup.py --status [--var VVAI_API_KEY]   # 查密钥是否已保存（离线，不显示密钥）；0 可用，1 未配置；“只有当前会话能读到”表示没存进这台电脑
python <skill>/scripts/key_setup.py [--var VVAI_API_KEY] [--replace]   # 后台运行：未配置时开本机临时网页，用户粘贴密钥，验证通过才保存；换密钥加 --replace；退出码 4 表示沙箱不让保存，照提示在沙箱外运行
python <skill>/scripts/audio_cloud.py setup [--yes]           # 写入造物社默认设置（生图 / 配音 / 配乐），不写密钥
python <skill>/scripts/audio_cloud.py setup --smoke --out <目录> --confirmed   # 试跑一句配音 + 一张图
python <skill>/scripts/audio_cloud.py doctor                  # 配置、密钥是否存在、连通、余额、各项渠道价格
python <skill>/scripts/audio_cloud.py voice list | presets [--gender 女] | audition --provider <服务商> --ids <ID,ID> --out <目录> --confirmed
python <skill>/scripts/audio_cloud.py voice register <名字> --provider <服务商> (--voice-id <ID> | --preset <ID>) [--yes]
python <skill>/scripts/audio_cloud.py voice estimate <文案.md> [--voice <名字>] [--edit <edit>]   # 报价，免费
python <skill>/scripts/audio_cloud.py voice speak <文案.md> --edit <edit> [--section S1] --confirmed [--max-cost N]
python <skill>/scripts/audio_cloud.py voice align --edit <edit>   # 逐字时间套回原文 → cue_chars.json、sections.json
python <skill>/scripts/avatar_cloud.py check --image <照片> | plan --edit <edit> [--model minimax-h3|seedance-2-5-promo|kling-v4|wan-3-0] | estimate --edit <edit>   # 数字人：查图、分段、报价
python <skill>/scripts/avatar_cloud.py frame --edit <edit> --photo <真照片> --scene <场景图> [--light …] --confirmed   # 数字人开场画面：真照片合成进场景，出 2 张和对比图（--mode paste 改抠像贴图）
python <skill>/scripts/avatar_cloud.py generate --edit <edit> --image <开场画面> --motion 中 --confirmed   # 先出约 10 秒测试视频；用户说可以后加 --all
python <skill>/scripts/avatar_cloud.py finish --edit <edit>   # 拼接、质检、逐字对齐 → avatar/final_avatar.mp4 + anomalies.json
python <skill>/scripts/audio_cloud.py music generate --edit <edit> --prompt … [--style …] --confirmed   # 配乐，一次两首
python <skill>/scripts/audio_cloud.py music fit <曲> --len <秒> --out <wav> | music mix --music <wav> --video <片> --out <片>
python <skill>/scripts/image_cloud.py estimate --prompt … [--aspect 16:9]   # 生图报价，免费
python <skill>/scripts/image_cloud.py generate --edit <edit> --name <镜头名> --prompt … [--aspect 9:16] [--ref <图>] [--transparent] --confirmed
python <shotcraft>/assets/scripts/sfx-source.py search "paper slide" --max-duration 1 --limit 5 | get fs:<id> --out-dir <edit>/audio/sfx | analyze <文件>   # Freesound 真实音效（<shotcraft> = 相邻 video-shotcraft 目录，默认 CC0）
python <skill>/scripts/sfx_synth.py make pop --out pop.wav | track events.json --len <秒> --out sfx.wav   # 本地合成 UI 提示音；events 里的 file 事件把下载的音效按能量峰铺进同一条轨
python <skill>/scripts/media_tools.py clips | cutpoint | level | measure | normalize | fontcheck ...
python <skill>/scripts/media_tools.py deliver-check <成片> --source <原素材> --edit <edit> --report <edit>/verify/deliver_check.json   # 正式交付前查成片规格，合成工程要过全片 preflight。剪点听审结果只作提醒
python <skill>/scripts/media_tools.py clean --edit <edit> [--yes]   # 交付后：列出 build/、voice_segs/ 里没被任何记录引用的中间文件与大小；用户同意后 --yes 删
python <skill>/scripts/hf_upgrade_check.py --work <空目录>     # 每月一次：HyperFrames 受控升级检查
python <skill>/scripts/motion_index.py search 对比 | show gn:split-compare | show mg15:19-paperclip | show opus:caption-news | build --force
python <skill>/scripts/motion_index.py frames sc:<style-key> gn:<slug> mg15:<id> opus:<slug> --out <edit>/verify/refs   # 入围样片截帧拼图，结果记进镜头 refs_viewed
python <skill>/scripts/motion_index.py samples --ids sc:whip-pan mg15:09-bauhaus [--yes]   # 只下入围的样片：先报大小，--yes 下载到 <refs>/samples；不带 --ids 是全套约 1.2 GB
```

手法库工具（用法见 [学习模式](learning.md)）：

```text
python <skill>/scripts/library_tools.py new --name "<名称>" --kind <类别>
python <skill>/scripts/library_tools.py search <关键词…>
python <skill>/scripts/library_tools.py style-cards <风格 key> [--include-inbox]   # 这个风格的全部卡，流程卡在前；定了主风格必跑
python <skill>/scripts/library_tools.py confirm <卡片 ID>
python <skill>/scripts/library_tools.py list | check
```

按蓝图剪（用法见 [按蓝图剪](blueprint.md)；`<refcheck>` 是同级的 `vvai-xumu-refcheck` 目录，拆解的命令在它自己的 SKILL.md）：

```text
python <refcheck>/scripts/refcheck.py status --workspace <工作区> [--json]            # 工作区里每条参考片做到哪一步
python <refcheck>/scripts/refcheck.py status --dir <工作区>/refcheck/<编号> --set 剪辑中   # 开剪时记进度；交付后 --set 已交付
python <skill>/scripts/blueprint_check.py check --blueprint <目录>/蓝图.json [--plan <edit>/visual-plan.json] [--footage <素材>] [--subject 0.22:0.60] --out <edit>/verify/blueprint-check.md   # 开剪前对账 + 素材体检；有要问的退出码 1
python <skill>/scripts/blueprint_check.py measure --blueprint <目录>/蓝图.json --plan <edit>/visual-plan.json [--until 30] [--video <样片或成片>] --out <edit>/verify/remeasure.md   # 样片、成片复测对比表
```

`<skill>` 换成本 Skill 的绝对路径；`python` 换成可用的 Python 3 解释器（Windows 上 `python`/`python3` 可能是微软商店占位符；可在个人 `backends.local.json` 中记录实际路径，见 `backends.local.example.json`）。所有工具默认只新建文件，覆盖需显式 `--force`。`export` 只输出标准化交接清单，目标文件已存在时拒绝覆盖。协议见 [时间线契约](timeline.md)。

