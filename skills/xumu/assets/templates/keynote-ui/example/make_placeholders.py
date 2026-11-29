"""生成示意用的占位素材（全部用 ffmpeg lavfi 现场合成，不下载任何东西）。

    python example/make_placeholders.py

输出到 example/media/：
  clip_1.mp4 … clip_6.mp4    1280×720 / 30 fps / 2 秒，testsrc2 换色相，充当 footage_cut 的快切素材槽
  thumb_01.png … thumb_12.png 460×260，testsrc2 / smptebars 换色相，充当 gold_orbit 的缩略图槽
画面上的“示意”标签由模板的角标（content.json 的 badge）给出。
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
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    MEDIA.mkdir(exist_ok=True)
    for i in range(1, 7):
        # H.264（Google Chrome 能直接解码；只有 Chromium 时改成 VP9 webm）
        ffmpeg('-f', 'lavfi', '-i', 'testsrc2=s=1280x720:r=30:d=2', '-vf', f'hue=h={i * 55}',
               '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-g', '10', '-movflags', '+faststart',
               str(MEDIA / f'clip_{i}.mp4'))
    for i in range(1, 13):
        src = 'testsrc2' if i % 2 else 'smptebars'
        ffmpeg('-f', 'lavfi', '-i', f'{src}=s=460x260:d=1', '-vf', f'hue=h={i * 30}',
               '-frames:v', '1', str(MEDIA / f'thumb_{i:02d}.png'))
    for p in sorted(MEDIA.iterdir()):
        print('写出', p.relative_to(HERE.parent), p.stat().st_size, '字节')


if __name__ == '__main__':
    main()
