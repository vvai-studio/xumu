# 派活单与回执

总控一单只派一件事。先看 [分工与派活](delegation.md)，按 [能力核对](capabilities.md) 选人。外部 CLI 会把任务交给对应服务，先确认素材、权限和费用在授权范围内。下面从序幕目录运行 [dispatch.py](../scripts/dispatch.py)，`<edit>` 换成项目的 `edit` 目录。

## 建单

把目标、只读入口、能写哪里、交回什么、怎么验写进说明文件。需要看图或听声音的，写清要核对的帧或时间窗。独立终检只给待审实物和标准，不带制作方自评。

```text
python scripts/dispatch.py new --edit <edit> --job s01 --role shot --runner host --brief s01.md --input visual-plan.json 镜头帧位 --requires 看帧 --timeout 900
python scripts/dispatch.py run --edit <edit> --job s01
```

第一次在 `coord/jobs/s01/a1/`，返工换 `a2/`，旧文件都留着。没有计划的早期听审也能建单。

| 文件 | 谁写、什么时候用 |
|---|---|
| `job.json` | 总控建单。记编号、次数、角色、runner、要求的模型和思考强度、能力、超时秒数、可写范围和计划的 SHA-256。没有计划记 `null` |
| `brief.md`、`in/files.json` | 说明原文和输入清单。每个 `--input 相对路径 用途` 记文件大小、SHA-256 和用途，不复制素材 |
| `out/` | 工人交回本次产物、检查结果和证据 |
| `snapshot.json`、`receipt.json` | 脚本派出前记底，收回时列范围内和范围外的改动、计划是否过期、耗时和外部回执 |
| `decision.json` | 总控验收或退回。退回要记原因和次数 |

所有输入和可写路径都相对 `<edit>`。说明文件 `--brief` 从当前目录找。默认只写本次 `out/`，额外路径逐条给 `--allow`，如 `--allow "shots/s01/frames/*.png"`。目录以 `/` 收尾，`*`、`?` 只匹配一层里的字符，`**` 可跨目录。建单时就查范围重叠，报冲突先拆开目录。总控逐单建好再并行派出。

**只有总控写正式文件。** `visual-plan.json`、时间线、`director.json`、keeps / EDL、`assets.json` 和主工程不能派出去。工人只读输入，不碰别单和总控的记录。快照只能事后查改动，挡不住写入，也查不到 `<edit>` 以外。

## 派出和交回

- `host` 只拍快照。总控另开宿主子 agent，把上面三个入口文件交给它。工人做完，总控跑 `python scripts/dispatch.py collect --edit <edit> --job s01`。
- 外部委托把 `--runner host` 换成选定的 runner。脚本先找同级和宿主常用 skills 目录下的 `vv-switch-model/scripts/delegate.py`。也可给 `run --delegate <脚本路径>` 或设 `XUMU_DELEGATE`。外部 `run` 等到返回就自动比对、写回执，不再跑一次 `collect`。
- 建单可给 `--model`、`--effort`。只透传对方 `run --help` 列出的参数。回执拿不到实际型号就记 `unknown`，不能拿要求的型号当实测。
- 遇到 `NEEDS_ONBOARDING`、`NEEDS_RUNNER_CHOICE`、`NEEDS_ROLE_CHOICE`、`USE_HOST` 或 `ERROR`，停下把原始信息交给总控。按提示处理后再 `new`，脚本不自动换人。超时先查原进程，确认不再写入才退回或重派。

交回时列出改了哪些文件、证据在哪、实际跑了什么检查、哪些没做或拿不准。听审标源片和剪后的时间窗，镜头交源文件和四帧，质检交带帧号或时间点的结论。外部摘要和详细结果看回执的 `output_path`、`result_path`。

## 验收和返工

1. 先看 `receipt.json` 的 `inside` 和 `outside`。脚本比对新增、删除和修改，记大小和修改时间，小于 1 MB 再比 SHA-256。并行期间会扣除其他在途单自己的输出。总控也尽量等同批收齐再合并，快照分不出是谁动的手。
2. `violated` 表示越界，整单作废。先查列出的文件，由总控决定恢复还是重派，脚本不回滚。`stale` 表示计划已变，核对差异，按新计划重建单。两种标记可以同时出现。
3. `returned` 只表示交回。总控重跑检查、看帧或回听，按 [交回规矩](delegation.md#3-派活的规矩) 验实物。合格才跑 `python scripts/dispatch.py accept --edit <edit> --job s01`。这一步只记状态，正式文件由总控自己合并。
4. 不合格跑 `python scripts/dispatch.py reject --edit <edit> --job s01 --reason "少了末帧"`。沿用原编号和角色重新 `new`，给出要修的差异和证据。退回两次还不行，第三次拒收记 `reclaimed`，总控接手。

外部返工想接着聊，用 `python scripts/dispatch.py run --edit <edit> --job s01 --session <上次回执的session_id>`。只续同一单、同一工作区、同一 runner 的上一轮。换 runner 重新开会话。独立终检用 `--role final-qc`，开全新会话，不能续用制作会话。

## 换会话

先跑 `python scripts/dispatch.py resume --edit <edit>`，再读 `project.md`，按提示核对在途、未验、过期和超时的单。没有派活记录也要查实际确认，不能凭成片存在判通过。

`status --edit <edit>` 看每单最近一次。`usage --edit <edit>` 看 `coord/usage.jsonl`，每次 `run` 和 `collect` 各一行。宿主在途行的结束时间和耗时是 `null`，收回后看 `collect` 那行。并行耗时不能简单相加，不从秒数估钱。
