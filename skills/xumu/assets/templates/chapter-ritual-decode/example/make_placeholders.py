"""生成示例用的占位素材（全部示意，不下载任何东西）：ffmpeg lavfi 的 color / drawbox / testsrc2。

    python example/make_placeholders.py        # 写到 example/media/

- page_*.png："网页 / 手册截图"占位：白底、灰色导航条、深色标题条、若干行灰色文字条。
  第 k 行文字条：x=60, y=180+52k, 高 26。content.json 里的 marks 就是按这个公式写的
  （高亮框 = {x:60, y:180+52k-6, w:…, h:38}）。
- term/0001.jpg…0337.jpg：1200×466 的"终端录屏"占位，30 fps 共 11.2 秒，7 行文字条按时间逐行出现。
- clip_a/、clip_b/：960×540 testsrc2，30 fps 共 3.6 秒，代替抽好帧的实拍。
"""
import pathlib
import shutil
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / "media"


def ff(*args):
    exe = shutil.which("ffmpeg")
    if not exe:
        raise SystemExit("找不到 ffmpeg，请先安装并放进 PATH")
    subprocess.run([exe, "-y", "-v", "error", *args], check=True)


def page(name, w, h):
    boxes = [
        f"drawbox=x=0:y=0:w={w}:h=40:color=0xEEEEEE:t=fill",
        f"drawbox=x=60:y=70:w={int(w * 0.55)}:h=56:color=0x2B2B2B:t=fill",
    ]
    k = 0
    while 180 + 52 * k + 26 < h - 20:
        y = 180 + 52 * k
        rw = (w - 120) - (263 * k) % int((w - 120) * 0.4)
        boxes.append(f"drawbox=x=60:y={y}:w={rw}:h=26:color=0xBDBDBD:t=fill")
        k += 1
    ff("-f", "lavfi", "-i", f"color=c=white:s={w}x{h}", "-vf", ",".join(boxes), "-frames:v", "1", str(OUT / name))


def terminal():
    (OUT / "term").mkdir(parents=True, exist_ok=True)
    appear = [0.3, 1.0, 1.9, 2.6, 4.0, 5.2, 5.8]   # 第 k 行出现的录屏秒
    widths = [520, 760, 430, 820, 610, 900, 940]
    boxes = []
    for k, (t, w) in enumerate(zip(appear, widths)):
        y = 27 + 52 * k + 12
        boxes.append(f"drawbox=x=52:y={y}:w={w}:h=24:color=0x8FA39C:t=fill:enable='gte(t,{t})'")
    ff("-f", "lavfi", "-i", "color=c=0x0B100F:s=1200x466:r=30", "-t", "11.234", "-vf", ",".join(boxes),
       "-q:v", "4", str(OUT / "term" / "%04d.jpg"))


def clip(name, extra=""):
    (OUT / name).mkdir(parents=True, exist_ok=True)
    vf = "testsrc2=s=960x540:r=30" + extra
    ff("-f", "lavfi", "-i", vf, "-t", "3.6", "-q:v", "5", str(OUT / name / "%04d.jpg"))


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    page("page_long.png", 2200, 1790)
    page("page_head.png", 1600, 300)
    page("page_news.png", 1600, 700)
    page("page_report.png", 1600, 900)
    page("page_manual.png", 1440, 976)
    terminal()
    clip("clip_a")
    clip("clip_b", ",hue=h=140")
    print("占位素材写到", OUT)


if __name__ == "__main__":
    main()
