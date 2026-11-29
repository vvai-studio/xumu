#!/usr/bin/env python3
"""生成示例用的占位素材（示意，不下载任何东西）：ffmpeg lavfi 的 testsrc2 / smptebars / color + drawbox。

  python example/make_placeholders.py        # 在模板目录里跑，写到 example/media/

  media/rec/f0001.jpg … f0090.jpg   录屏槽占位：testsrc2 3 秒 30 fps，1230×842（屏幕玻璃 860×589 的 1.43 倍）
  media/doc_a.png                   资料页占位：白底 + 灰条当"文字行"，荧光笔矩形落在其中几条上
  media/doc_b.png                   报道页占位：深色标题条 + 正文灰条
  media/photo.png                   照片槽占位：smptebars 640×480
这些画面里没有任何真实内容；片子里的抬头会写"示意"。
"""
import pathlib
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
MEDIA = HERE / "media"


def ff(*args):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *args], check=True)


def lines(rows, x0=25, h=30, color="0xC4C4C4", widths=None):
    out = []
    for k, y in enumerate(rows):
        w = (widths or [1320, 1180, 1300, 960, 1250, 1100, 1320, 880, 1200, 1010])[k % 10]
        out.append(f"drawbox=x={x0}:y={y}:w={w}:h={h}:color={color}:t=fill")
    return out


def doc_a():
    rows = [33 + 45 * k for k in range(10)]
    marks = [(74, 220, 590), (25, 265, 206), (519, 384, 293)]  # 荧光笔矩形所在的"那一句"（content.json 的 rects）
    vf = ",".join(lines(rows) + [f"drawbox=x={x}:y={y}:w={w}:h=30:color=0x8A8A8A:t=fill" for x, y, w in marks])
    ff("-f", "lavfi", "-i", "color=c=white:s=1372x497", "-vf", vf, "-frames:v", "1", str(MEDIA / "doc_a.png"))


def doc_b():
    rows = [140 + 45 * k for k in range(7)]
    vf = ",".join(["drawbox=x=40:y=40:w=760:h=54:color=0x333333:t=fill"] + lines(rows) + ["drawbox=x=60:y=306:w=520:h=30:color=0x8A8A8A:t=fill"])
    ff("-f", "lavfi", "-i", "color=c=0xF6F4EF:s=1372x480", "-vf", vf, "-frames:v", "1", str(MEDIA / "doc_b.png"))


def main():
    (MEDIA / "rec").mkdir(parents=True, exist_ok=True)
    ff("-f", "lavfi", "-i", "testsrc2=size=1230x842:rate=30", "-t", "3", "-q:v", "4", str(MEDIA / "rec" / "f%04d.jpg"))
    doc_a()
    doc_b()
    ff("-f", "lavfi", "-i", "smptebars=size=640x480", "-frames:v", "1", str(MEDIA / "photo.png"))
    print("placeholders written to", MEDIA)


if __name__ == "__main__":
    main()
