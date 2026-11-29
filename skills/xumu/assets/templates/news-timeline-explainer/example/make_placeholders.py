"""生成示例用的占位素材（全部示意，不下载任何东西）：ffmpeg lavfi 的 color / drawbox / testsrc2。

    python example/make_placeholders.py        # 写到 example/media/

- page_*.png：1920×1200 的"网页截图"占位：白底、灰色导航条、深色标题条、20 行灰色文字条。
  第 k 行文字条：x=72, y=250+44k, 宽 1700-((263k) mod 700), 高 24。
  content.json 里的荧光笔矩形就是按这个公式写的（矩形 = [72, y-5, 宽, 34]）。
- photo.jpg：1920×1080 testsrc2 一帧，代替照片。
- small.png：340×110 testsrc2 一帧，代替一张很小的原图（演示琥珀框）。
- frames/f001.jpg…f090.jpg：1000×1000 testsrc2，30 fps 共 3 秒，代替抽好帧的实拍视频。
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


def page(name, tint):
    boxes = [
        "drawbox=x=0:y=0:w=1920:h=80:color=0xEEEEEE:t=fill",
        "drawbox=x=72:y=120:w=1300:h=50:color=0x333333:t=fill",
        f"drawbox=x=72:y=190:w=600:h=20:color={tint}:t=fill",
    ]
    for k in range(20):
        y = 250 + 44 * k
        w = 1700 - (263 * k) % 700
        boxes.append(f"drawbox=x=72:y={y}:w={w}:h=24:color=0xBDBDBD:t=fill")
    ff("-f", "lavfi", "-i", "color=c=white:s=1920x1200", "-vf", ",".join(boxes), "-frames:v", "1", str(OUT / name))


def main():
    (OUT / "frames").mkdir(parents=True, exist_ok=True)
    page("page_a.png", "0x9C6B2F")
    page("page_b.png", "0x2F5F9C")
    page("page_c.png", "0x2F9C5B")
    ff("-f", "lavfi", "-i", "testsrc2=s=1920x1080", "-frames:v", "1", "-q:v", "3", str(OUT / "photo.jpg"))
    ff("-f", "lavfi", "-i", "testsrc2=s=340x110", "-frames:v", "1", str(OUT / "small.png"))
    ff("-f", "lavfi", "-i", "testsrc2=s=1000x1000:r=30", "-t", "3", "-q:v", "4", str(OUT / "frames" / "f%03d.jpg"))
    print("占位素材写到", OUT)


if __name__ == "__main__":
    main()
