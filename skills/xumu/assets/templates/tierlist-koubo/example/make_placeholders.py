"""生成示例用的占位素材（全部 ffmpeg lavfi：color / testsrc2 / drawbox / crop，不下载任何东西）。
用法（在模板目录里）：python example/make_placeholders.py
产物在 example/media/：4 张仿网页截图（2560×1440）、1 段仿网页滚动录屏、2 条测"真人主播槽"用的测试视频。
画面里只有色块和灰条，content.json 里每个都标了"示意"。
"""
import pathlib
import shutil
import subprocess
import sys

HERE = pathlib.Path(__file__).resolve().parent
MEDIA = HERE / 'media'
FFMPEG = shutil.which('ffmpeg') or 'ffmpeg'


def run(args, out):
    subprocess.run([FFMPEG, '-y', '-v', 'error', *args, str(out)], check=True)
    print('写出', out.relative_to(HERE))


def page_boxes(w, h, head, seed, star=(2214, 470, 266, 70)):
    """仿网页：深色页头 + 标题 + 右上"计数按钮"（红框圈它）+ 一排排灰条当文字行 + 右侧简介区（钩子缩略图裁它）。"""
    b = ['drawbox=x=0:y=0:w=%d:h=110:color=%s:t=fill' % (w, head),
         'drawbox=x=80:y=34:w=240:h=42:color=0xdfe3ea:t=fill',
         'drawbox=x=120:y=190:w=%d:h=70:color=0x2b2f36:t=fill' % (900 + seed * 90),
         'drawbox=x=%d:y=%d:w=%d:h=%d:color=0xf3f4f6:t=fill' % star,
         'drawbox=x=%d:y=%d:w=%d:h=%d:color=0x8c939e:t=4' % star,
         'drawbox=x=%d:y=%d:w=110:h=36:color=0x3d4450:t=fill' % (star[0] + star[2] - 130, star[1] + 17),
         'drawbox=x=1760:y=640:w=780:h=439:color=0xeef1f5:t=fill']
    for i in range(6):
        b.append('drawbox=x=1800:y=%d:w=%d:h=30:color=0xa9afb9:t=fill' % (690 + i * 62, 680 - ((i * 97 + seed * 53) % 240)))
    y = 330
    for i in range(14):
        b.append('drawbox=x=120:y=%d:w=%d:h=34:color=0xc3c7ce:t=fill' % (y, 1500 - ((i * 131 + seed * 71) % 520)))
        y += 62
    return ','.join(b)


def main():
    MEDIA.mkdir(exist_ok=True)
    for name, head, seed in [('page_a', '0x24292f', 1), ('page_c', '0x1f3b5c', 2), ('page_d', '0x3b2a4f', 3), ('page_e', '0x2d4a3a', 4)]:
        run(['-f', 'lavfi', '-i', 'color=c=0xffffff:s=2560x1440:d=1', '-vf', page_boxes(2560, 1440, head, seed), '-frames:v', '1'], MEDIA / f'{name}.png')
    # 仿网页滚动录屏：先停 0.6 s，再 1 s 匀速往下滚 120 px（content.json 的 redbox_dy 和它对应）
    tall = page_boxes(1920, 1400, '0x24292f', 5, star=(1500, 300, 300, 60))
    enc = ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '26', '-preset', 'veryfast']
    run(['-f', 'lavfi', '-i', 'color=c=0xffffff:s=1920x1400:r=30:d=4',
         '-vf', tall + ",crop=1920:1080:0:'if(lt(t,0.6),0,if(lt(t,1.6),(t-0.6)*120,120))'", *enc], MEDIA / 'rec_b.mp4')
    # 测"真人主播槽"用（不是人）：横屏测试视频 + 一条带透明通道的"抠像"测试视频（mov / png 编码）
    run(['-f', 'lavfi', '-i', 'testsrc2=s=960x540:r=30:d=30', *enc], MEDIA / 'presenter_test.mp4')
    run(['-f', 'lavfi', '-i', 'testsrc2=s=480x270:r=30:d=8',
         '-vf', "format=rgba,geq=r='r(X,Y)':g='g(X,Y)':b='b(X,Y)':a='if(lt(hypot(X-240,Y-110),80),255,0)'",
         '-c:v', 'png', '-pix_fmt', 'rgba'], MEDIA / 'presenter_cutout_test.mov')


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit('ffmpeg 失败：%s' % e)
