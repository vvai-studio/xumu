"""生成示例用的占位素材（全部是 ffmpeg lavfi 现画的，标“示意”，不下载任何东西）。

    python example/make_placeholders.py

输出到 example/media/：
  sample_a|b|c/f001.jpg …   各 138 帧（4.6 秒 @ 30 fps，1280×720），当三段“样片”槽
  shot_a.png                 纯色块拼的假页面，当截图卡 A
截图卡 B 在 content.json 里写 "src": null，引擎直接画“示意”斜纹占位，不用文件。
正式做片时换成评测对象的真实输出录屏（逐帧 JPEG）和官方页面真实截图。
"""
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
MEDIA = HERE / "media"
SOURCES = {"sample_a": "testsrc2", "sample_b": "testsrc", "sample_c": "rgbtestsrc"}


def ff(*args):
    cmd = ["ffmpeg", "-y", "-v", "error", *args]
    print(" ".join(cmd))
    subprocess.run(cmd, check=True)


def main():
    if shutil.which("ffmpeg") is None:
        sys.exit("ffmpeg not found: install it and add it to PATH")
    for name, src in SOURCES.items():
        out = MEDIA / name
        if out.exists():
            shutil.rmtree(out)
        out.mkdir(parents=True)
        # 帧号从 1 起（content.json 的 start_number），三位数文件名
        ff("-f", "lavfi", "-i", f"{src}=size=1280x720:rate=30:duration=4.6",
           "-q:v", "3", "-start_number", "1", str(out / "f%03d.jpg"))
    boxes = [
        "drawbox=x=0:y=0:w=1280:h=60:color=0x24292F:t=fill",
        "drawbox=x=60:y=110:w=520:h=40:color=0x11110E:t=fill",
        "drawbox=x=60:y=190:w=1100:h=18:color=0xA6A4A5:t=fill",
        "drawbox=x=60:y=230:w=980:h=18:color=0xA6A4A5:t=fill",
        "drawbox=x=60:y=300:w=1160:h=120:color=0xEEEEF2:t=fill",
        "drawbox=x=60:y=450:w=1160:h=88:color=0xD92C65@0.25:t=fill",
        "drawbox=x=60:y=570:w=1160:h=88:color=0xEEEEF2:t=fill",
    ]
    ff("-f", "lavfi", "-i", "color=c=white:size=1280x720", "-vf", ",".join(boxes),
       "-frames:v", "1", str(MEDIA / "shot_a.png"))
    print("placeholders written to", MEDIA)


if __name__ == "__main__":
    main()
