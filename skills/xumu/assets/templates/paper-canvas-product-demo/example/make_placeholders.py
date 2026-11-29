"""生成示例用的占位素材（全部是 ffmpeg lavfi 现画的，标“示意”，不下载任何东西）。

    python example/make_placeholders.py

输出到 example/media/：
  rec_a/f/00000.jpg …   150 帧 testsrc2，当“录屏”槽（1280×720，30 fps，5 秒）
  shot_report.png        纯色块拼的假界面，当“截图”槽
正式做片时把这些换成真实录屏（rec/record.mjs 录的帧序列）和真实截图。
"""
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
MEDIA = HERE / "media"


def ff(*args):
    cmd = ["ffmpeg", "-y", "-v", "error", *args]
    print(" ".join(cmd))
    subprocess.run(cmd, check=True)


def main():
    if shutil.which("ffmpeg") is None:
        sys.exit("找不到 ffmpeg：请先安装并加进 PATH")
    rec = MEDIA / "rec_a" / "f"
    if rec.parent.exists():
        shutil.rmtree(rec.parent)
    rec.mkdir(parents=True)
    # 录屏槽：testsrc2 动态测试图，逐帧 JPEG（文件名从 00000 起，和 rec/record.mjs 一致）
    ff("-f", "lavfi", "-i", "testsrc2=size=1280x720:rate=30:duration=5",
       "-q:v", "3", "-start_number", "0", str(rec / "%05d.jpg"))
    # 截图槽：纯色块拼一个“后台页面”的样子
    boxes = [
        "drawbox=x=0:y=0:w=1280:h=64:color=white:t=fill",
        "drawbox=x=40:y=22:w=160:h=20:color=0x3E56D6:t=fill",
        "drawbox=x=320:y=120:w=640:h=520:color=white:t=fill",
        "drawbox=x=360:y=170:w=360:h=36:color=0x11110E:t=fill",
        "drawbox=x=360:y=240:w=560:h=16:color=0x89867B@0.55:t=fill",
        "drawbox=x=360:y=272:w=500:h=16:color=0x89867B@0.55:t=fill",
        "drawbox=x=360:y=304:w=540:h=16:color=0x89867B@0.55:t=fill",
        "drawbox=x=360:y=360:w=240:h=150:color=0x59AA7A@0.35:t=fill",
        "drawbox=x=620:y=360:w=300:h=150:color=0xD55744@0.30:t=fill",
        "drawbox=x=360:y=560:w=180:h=50:color=0x3E56D6:t=fill",
    ]
    ff("-f", "lavfi", "-i", "color=c=0xF5F6F8:size=1280x720", "-vf", ",".join(boxes),
       "-frames:v", "1", str(MEDIA / "shot_report.png"))
    print("占位素材写在", MEDIA)


if __name__ == "__main__":
    main()
