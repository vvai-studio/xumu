# 暖白像素卡片实测

适合用一条可核验的素材讲清 AI 的能力边界。先让观众看问题，放大一处细节解释原理，再显示实测、原图和结论。横版左右展开，竖版重新排成上下两层。

[看 24 秒示意动画](../../gallery/mosaic-evidence-review.mp4) · [风格规范](../../../library/styles/mosaic-evidence-review/style.json)

![暖白纸面上的报告与原图对照](../../gallery/mosaic-evidence-review.jpg)

## 先试一次

在模板副本中运行。需要 Node.js、Python 3、FFmpeg 和本机 Chrome 或 Edge。找不到浏览器时可设置 `CHROME_PATH`。中文字体优先用微软雅黑，其次用思源黑体。

```sh
npm install
npm run placeholders
node render.mjs check
node render.mjs --content example/demo.json video
node render.mjs --content example/portrait.json video
node render.mjs --strict stills 0,8.6,13,18.8,23
```

直接查看时在本目录运行 `python -m http.server 8100 --bind 127.0.0.1`，打开 [横版](http://127.0.0.1:8100/?content=example/demo.json) 或 [竖版](http://127.0.0.1:8100/?content=example/portrait.json)，点击画面播放或暂停。示范用虚构编号、几何头像和合成器节拍。示意图不用于推断真实识别能力。

## 换成自己的实测

1. 先剪净口播，整段保调提速后锁时间线。修改 `example/content.json`，`cuts` 是五幕起点秒数，`duration` 是结束时间。章节、标题、素材标签和单行字幕都在同一个文件。每条字幕最多 18 字。
2. `report` 填报告原文，未知位用半角问号。只在允许展示时填写等长的 `truth`。模板示例按六位设计。改位数或命中位置后同步改口播、结果、标线和提示音时间。没有可展示原图时，把 `showOriginal` 设为 `false`，或留空 `truth`。模板随即禁用原图加载、命中线与核对提示音，用 `privateFallback` 替换后两幕的结论和字幕。分享配置前也要清空敏感值并检查音轨。
3. `slots.masked` 和 `slots.original` 可换成裁好的横向局部图，宽高约 4.2 比 1。`slots.presenter` 接方形肖像。路径相对于内容文件。空槽用示意图。换成真实素材后同步改 `source`、`example` 和字幕。动态人像可在合成时按 `presenterWindows` 贴入对应口播。取样颜色与文字由 `rgb` 同步生成。`hitTimes` 是各位相对第四幕开头的命中秒数，未命中填 `null`。实拍原图可用 `originalCenters` 指定每位在裁后图中的横向中心比例（0 至 1），缺少定位则不画线。`soundCues` 是其他点按声的绝对秒数。
4. 再运行 `npm run placeholders` 生成两份示范配置与节拍。发布自己的成片时另存配置，把 `audio` 换成已完成的混音。没有音频字段时导出静音画面。
5. `main.js` 顶部是色板，`badge`、`presenter`、`renderAt` 固定标题、头像与字幕安全区。五幕依次使用 `hook`、`lab`、两段 `report` 和 `summary`。保持推测与原图分层，避免揭晓时覆盖问号。竖版由 `V` 分支重排。
6. 默认启用 GPU。严格复现可用 `--strict`、`RENDER_STRICT=1` 或 `check`。用 `node render.mjs video 13 17 out/test.mp4` 先检查切点，确认对照页上下都可读、右上角已让位。

声音以解说清晰为先。定稿配乐为 120 BPM，整条音乐和音效分轨的综合响度分别比人声低 17.2 LU 和 23.0 LU。新内容先试听细小的点按与最响的换章，再微调。示范节拍没有解说，不用于测量分轨响度差。
