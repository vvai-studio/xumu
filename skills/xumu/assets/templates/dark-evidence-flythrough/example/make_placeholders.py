"""生成示意用的占位素材（全部用 ffmpeg lavfi 现场合成，不下载任何东西）。

    python example/make_placeholders.py

输出到 example/media/：
  screenshot_01.png  1600×800 纸白底 + 灰条“文字行” + 一块 testsrc2 当“插图”，充当真实截图槽
  footage_01.mp4     1280×720 / 30 fps / 4 秒 testsrc2，H.264，充当真实画面槽
画面上的“示意”标签由模板的来源条和卡片角标给出。
"""
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
MEDIA = HERE / 'media'


def ffmpeg(*args):
    exe = shutil.which('ffmpeg')
    if not exe:
        sys.exit('找不到 ffmpeg：请先安装并加入 PATH')
    subprocess.run([exe, '-y', '-v', 'error', *args], check=True)


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    MEDIA.mkdir(exist_ok=True)
    # 截图：7 行灰条（第 4 行是要被荧光笔扫到的那行，content.json 的 rects 指向它）
    widths = [1200, 980, 1060, 860, 1180, 700, 940]
    boxes = [f'drawbox=x=120:y={110 + i * 86}:w={w}:h=36:color=0x9A9CA3@1:t=fill' for i, w in enumerate(widths)]
    boxes[3] = 'drawbox=x=120:y=368:w=860:h=36:color=0x3A3D45@1:t=fill'
    head = 'drawbox=x=120:y=40:w=420:h=34:color=0x5A5E66@1:t=fill'
    ffmpeg('-f', 'lavfi', '-i', 'color=c=0xF4F2EC:s=1600x800:d=1',
           '-f', 'lavfi', '-i', 'testsrc2=s=300x200:d=1',
           '-filter_complex', f'[0]{head},{",".join(boxes)}[bg];[bg][1]overlay=x=1180:y=520',
           '-frames:v', '1', str(MEDIA / 'screenshot_01.png'))
    # 视频：testsrc2，H.264（Google Chrome 能直接解码；只有 Chromium 时改成 VP9 webm）
    ffmpeg('-f', 'lavfi', '-i', 'testsrc2=s=1280x720:r=30:d=4',
           '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-g', '15', '-movflags', '+faststart',
           str(MEDIA / 'footage_01.mp4'))
    for p in sorted(MEDIA.iterdir()):
        print('写出', p.relative_to(HERE.parent), p.stat().st_size, '字节')


if __name__ == '__main__':
    main()
