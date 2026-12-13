# 宿主与模型能力

先在本次会话试，再决定谁来听、谁来看。记下宿主、执行入口（runner）、实际模型和工具版本。查不到的写 `unknown`。换入口、模型或工具后重试。只用获准送到当前通道的素材。

## 按能力选做法

| 能力 | 怎样确认 | 没有或没测时怎么做 |
|---|---|---|
| 看图 | 打开一张没给过答案的图，读出角落小字和位置，再核对 | 脚本查尺寸、布局，原图交人看。看不到就别记已看 |
| 看抽帧 | 按时刻抽几帧，逐张指出变化。数字要看到落定那帧 | 能看单图就拆开看，快动作加密抽帧。仍看不到就交人看原片 |
| 听短音频 | 每个新会话先做下方盲测。敲击数、音高顺序都对才用 | 保留转录，剪点窗口比字，试听合集交人听。用 `record` 记没听到。学风格的[首看](style-learn.md#首看)只看画面 |
| 听长音频 | 在目标时长的开头、中间、结尾和分块处放不同声音，核对有没有丢段 | 按已测长度分窗，逐段记范围。整片节奏和最终混音交能连续听的人复核 |
| 直接读视频文件 | 单独试文件入口。用无字幕短片核对短暂画面、口头纠正和声画错位，记实看范围 | 用 FFmpeg 抽帧和取声音窗口，按时间对照，成片交人连看连听 |
| 给子任务选模型 | 入口能指定，任务回执也能核实实际模型 | 用宿主默认档，先验所需能力。做不了的收回总控 |
| 跨模型委托 | 获准后用无敏感内容的小任务，确认另一模型拿到所需材料、能独立交回可复核的结果 | 总控按[分工与派活](delegation.md)自己做。缺独立终检按[独立审查](qa.md#独立审查)记录 |

## 新会话先盲听

用 [hear.py](../scripts/hear.py) 在本地合成 6 秒测试音。每次换一个新答案文件，先别读它。下文命令从项目的 `edit/` 运行，把 `hear.py` 换成脚本路径。

宿主只能把文字和图交给模型、没有接收音频的接口时，不用跑，直接按没听到处理。拿不准要试时，把输出存进文件，只看行数和每行开头，别把整行编码读进对话。

```sh
python hear.py probe --answer probe-answer.json
```

1. 收到音频后，先报敲了几下，再按出现顺序报三声长音各是高、中还是低。报完才打开答案文件比对 `knocks` 和 `pitches`。平时让脚本随机出题，复现实验才传 `--seed`。
2. 两项都对，只开这条短窗通道。只见文字、被省略、少一段或答错，都按没听到处理。学风格时照[首看](style-learn.md#首看)只看画面。剪辑时保留原转录，在[口播剪辑链](production.md#口播剪辑链)的试听命令上加 `--all-cuts --check` 做窗口比字，交合集和清单给人听，按[声音证据](qa.md#声音证据)标待试听确认。剪后音轨有了就记 `unheard`。
3. 实际素材还得逐窗听。转录、数字和专名核对、用户确认、样片门和成片回看都照旧。

### 怎样交回声音

每块三行。首尾的 `BEGIN` 和 `END` 标同一编号、来源、起止秒，剪点另标接缝时刻 `at`。中间一行是完整的 `data:audio/wav;base64,...`。标签走文字，整条音频行走宿主的音频接口。别把标签拼进音频，也别把整段编码当文字交回。

例如在有 `functions.exec` 和 `audio()` 的 Codex 会话里，可按下面的方式转发。执行命令后先查截断，再按行分开。还要核对实际收到的块数和时长。缺块时换小窗重听，不能凭 `END` 或清单签字。

```js
const r = await tools.exec_command({
  cmd: "python hear.py probe --answer probe-answer.json",
  max_output_tokens: 300000
})
if (r.exit_code !== 0 || /bytes omitted|tokens truncated/.test(r.output)) {
  throw Error("命令未完成或输出不全，请检查错误或缩短窗口")
}
for (const line of r.output.trim().split(/\r?\n/)) {
  if (line.startsWith("data:audio/wav;base64,")) audio(line)
  else text(line + "\n")
}
```

## 听接缝和记结果

先按[口播剪辑链](production.md#口播剪辑链)听原声、定保留表、生成剪后音轨。下面的秒数和编号是例子。

```sh
python hear.py window 原片.mp4 --start 8 --end 16
python hear.py cuts . --save-dir verify/round1
python hear.py cuts . --ids 2,5 --with-source --pad 2 --max-seconds 12 --save-dir verify/compare
```

- `cuts` 读 `edl_voice.json` 和 `build/voice_cut.wav`。内部剪点从 1 起，换段、缩停顿也算。默认每侧 2 秒，全批最多 12 秒。按 `NEXT` 给的命令继续，直到没有下一批。单个剪点放不下就减小 `--pad`。
- 先听 `cut`。加 `--with-source` 会再听左段出点和右段入点附近的原声（`left`、`right`），跨源也分开给，时长都计入本批。要核别的剪后音轨，给 `cuts`、`record`、`status` 传同一个 `--audio`。相对素材路径从 `edit/` 起算。
- 要记结果，取窗时加 `--save-dir`，记下每批 `BATCH` 后的清单路径。清单里有实际窗口和对应文件的 SHA-256。每轮换目录，已有清单或探针答案只有显式加 `--force` 才覆盖。

听完把**本次实际听到**的各批清单一起交给 `record`，只选符合实际的一种结论。按实际填 `--host`、`--runner`、`--model`，缺省为 `unknown`。`--channel` 写这次用的通道。没听到可以不带清单。

```sh
python hear.py record . --channel audio --verdict ok --batch verify/round1/cuts-1-3.json verify/round1/cuts-4-5.json
python hear.py record . --channel audio --verdict issues --batch verify/round1/cuts-1-3.json --finding "2:尾音断了" --finding "3:重复起音"
python hear.py record . --channel audio --verdict unheard
python hear.py status .
python hear.py status . --json
```

`record` 复核文件后向 `verify/listen_review.json` 追加一条带时间的记录。音轨变了要重听。`status` 找当前音轨上单条记录覆盖最多的那次，同样多取较新的一次，列出缺的剪点。不同次听审不拼在一起。看 `covered` 查覆盖，看 `verdict` 和 `findings` 查问题。没听到不计覆盖。听全后抽听又发现问题，也要处理。

## 一次会话的实测

以下只记这次工具回传的结果。例如宿主为 Codex，经 `functions.exec` 调本地命令，再由 `audio()` 接收 WAV。测试音为 16 bit PCM，默认 24 kHz 单声道。每个时长各试一次，不能据此推算别的会话或产品上限。

| 已验证（含条件） | 失败 | 没测 |
|---|---|---|
| **盲测** 先报再读答案，4/4 两项都对。种子 73 听到 5 下、高中低，214 为 5 下、低高中，8765 为 5 下、高低中，3 为 4 下、中低高 | 这四轮无错 | 噪声下的断字、否定词和专名辨别率 |
| **一次命令** 10 秒能听清首中尾，加测 16 秒也完整。同一命令的两个 6 秒块能分辨，`cuts` 的剪后和左右原声三块也能分辨 | 指定四档中从 30 秒起失败。30、60、120 秒都在命令输出处丢字节，120 秒只听到开头约 8 秒。加测 17 秒也被截断。单走文字只见编码 | 16 到 17 秒之间的边界、更多块和其他入口 |
| **单个完整 WAV** 分段取回编码，拼好后一次交给音频接口。30、60、120 秒都听到首段高低中、中段中高低、尾段高低中。60 和 120 秒分别收到 2 和 4 个 30 秒片段 | 完整交回后，所测档位未见失败 | 超过 120 秒、长口播逐字准确率 |
| **封装** 同一 6 秒测试音，16 和 24 kHz 单声道、正确长度均可听。只把 RIFF 总长设为未知、保留正确的 `data` 长度也能听。24 kHz 双声道同音可听。脚本按实际字节数填两处长度 | 两种采样率下，单独把 `data` 长度设为未知或两处都设未知，音频均被省略。24 kHz 下只把 RIFF 总长写成约一半也失败 | 左右声道分辨、其他位深 |
| **口播** 用 `window` 听画廊里一段口播样片（`tierlist-koubo.mp4`）的 0～10 秒，再听 0～6 秒。听成“四千出头，拉完了。最后唯一的夯，三 Blue 一 Brown 的 Manim，九万七千星。”英文按听感记 | 没有丢块 | 英文拼写和断句未查稿，未测直接读视频文件 |
