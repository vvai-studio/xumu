#!/usr/bin/env python3
"""生成示例用的占位素材（示意，不下载任何东西）：ffmpeg lavfi 的 testsrc2 / smptebars / testsrc / rgbtestsrc / color + drawbox。

  python example/make_placeholders.py        # 在模板目录里跑，写到 example/media/

  media/footage/0001.jpg …   预览窗素材：5 段不同测试图接成 20 s（切点 3.0 / 7.5 / 12.0 / 16.5 s），640×360，30 fps
  media/scores.json          数据柱墙用的"每帧分数"（示意：切点处高、其余低，确定性生成）
  media/rec/0001.jpg …       录屏卡占位：黑底，灰条按时间一行行出现（像终端在打字），952×340，9 s
  media/doc_p1.png / p2.png  文档卡两页：浅底 + 灰条当"文字行"，荧光条那一句是深一点的灰条，1300×400
  media/page.png             网页卡占位：深底 + 色块，1880×880
这些画面里没有任何真实内容；片子里的卡标题栏、落版都写"示意"。
"""
import json
import pathlib
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
MEDIA = HERE / "media"
CUTS = [3.0, 7.5, 12.0, 16.5]
FPS = 30


def ff(*args):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)


def footage():
    out = MEDIA / "footage"
    out.mkdir(parents=True, exist_ok=True)
    srcs = ["testsrc2", "smptebars", "testsrc", "rgbtestsrc", "testsrc2"]
    bounds = [0.0, *CUTS, 20.0]
    args = []
    for i, s in enumerate(srcs):
        args += ["-f", "lavfi", "-t", f"{bounds[i + 1] - bounds[i]:.3f}", "-i", f"{s}=size=640x360:rate={FPS}"]
    chain = "".join(f"[{i}:v]" for i in range(len(srcs))) + f"concat=n={len(srcs)}:v=1:a=0[v]"
    ff(*args, "-filter_complex", chain, "-map", "[v]", "-q:v", "5", str(out / "%04d.jpg"))


def scores():
    n = int(20 * FPS)
    vals = []
    for f in range(n):
        x = ((f * 2654435761) % 1000) / 1000.0
        vals.append(round(0.03 + 0.12 * x, 3))
    for c in CUTS:
        vals[int(round(c * FPS))] = 0.82
    (MEDIA / "scores.json").write_text(json.dumps(vals), encoding="utf-8")


def rec():
    out = MEDIA / "rec"
    out.mkdir(parents=True, exist_ok=True)
    boxes = []
    widths = [880, 520, 610, 450, 700, 380, 560, 640, 300]
    for k, w in enumerate(widths):
        boxes.append(f"drawbox=x=10:y={8 + 36 * k}:w={w}:h=22:color=0x9AA0A6:t=fill:enable='gte(t,{0.9 * k:.1f})'")
    boxes.append("drawbox=x=731:y=8:w=221:h=22:color=0xC8C8C8:t=fill:enable='gte(t,0.3)'")
    ff("-f", "lavfi", "-i", f"color=c=0x0C0C0C:s=952x340:rate={FPS}", "-t", "9", "-vf", ",".join(boxes), "-q:v", "4", str(out / "%04d.jpg"))


def doc(name, hl):
    rows = [30 + 40 * k for k in range(9)]
    widths = [1200, 1100, 1240, 980, 1180, 1060, 1220, 900, 1150]
    vf = [f"drawbox=x=40:y={y}:w={widths[k]}:h=22:color=0xC4C4C4:t=fill" for k, y in enumerate(rows)]
    x, y, w, h = hl
    vf.append(f"drawbox=x={x}:y={y + 5}:w={w}:h={h - 10}:color=0x7A7A7A:t=fill")
    ff("-f", "lavfi", "-i", "color=c=0xF7F7F7:s=1300x400", "-vf", ",".join(vf), "-frames:v", "1", str(MEDIA / name))


def page():
    vf = ["drawbox=x=40:y=40:w=900:h=60:color=0x30363D:t=fill", "drawbox=x=40:y=140:w=1300:h=600:color=0x161B22:t=fill",
          "drawbox=x=1430:y=182:w=400:h=82:color=0x2F81F7:t=fill", "drawbox=x=1430:y=300:w=380:h=24:color=0x484F58:t=fill",
          "drawbox=x=1430:y=350:w=300:h=24:color=0x484F58:t=fill"]
    ff("-f", "lavfi", "-i", "color=c=0x0D1117:s=1880x880", "-vf", ",".join(vf), "-frames:v", "1", str(MEDIA / "page.png"))


def main():
    MEDIA.mkdir(parents=True, exist_ok=True)
    footage()
    scores()
    rec()
    doc("doc_p1.png", (40, 151, 486, 32))
    doc("doc_p2.png", (40, 191, 1000, 32))
    page()
    print("placeholders written to", MEDIA)


if __name__ == "__main__":
    main()
