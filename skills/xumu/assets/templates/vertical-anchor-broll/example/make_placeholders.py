"""生成示例用的占位素材（全部 ffmpeg lavfi：testsrc2 / color / gradients / drawbox，不下载任何东西）。
用法（在模板目录里）：python example/make_placeholders.py
产物在 example/media/，画面里都是测试图样，content.json 里每个都标了"示意"。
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


def page(out, w, h, seed):
    """仿网页截图：浅底 + 深色页头 + 一排排灰条当"文字行"。content.json 的荧光笔矩形就压在这些行上。"""
    boxes = ['drawbox=x=0:y=0:w=%d:h=90:color=0x23324a:t=fill' % w,
             'drawbox=x=60:y=26:w=180:h=38:color=0x6f8fbf:t=fill',
             'drawbox=x=60:y=150:w=%d:h=56:color=0x30343c:t=fill' % (w - 220),
             'drawbox=x=60:y=222:w=%d:h=56:color=0x30343c:t=fill' % (w - 420)]
    y = 330
    i = 0
    while y < h - 80:
        ww = w - 120 - ((i * 137 + seed * 61) % 260)
        boxes.append('drawbox=x=60:y=%d:w=%d:h=40:color=0xb9bcc4:t=fill' % (y, ww))
        y += 60
        i += 1
        if i % 6 == 0:
            y += 40
    run(['-f', 'lavfi', '-i', 'color=c=0xf6f6f3:s=%dx%d:d=1' % (w, h), '-vf', ','.join(boxes), '-frames:v', '1'], out)


def main():
    MEDIA.mkdir(exist_ok=True)
    enc = ['-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '28', '-preset', 'veryfast']
    run(['-f', 'lavfi', '-i', 'testsrc2=s=1280x720:r=30:d=8', *enc], MEDIA / 'footage_wide_a.mp4')
    run(['-f', 'lavfi', '-i', 'testsrc2=s=1280x720:r=30:d=8', '-vf', 'hue=h=140:s=0.7', *enc], MEDIA / 'footage_wide_b.mp4')
    run(['-f', 'lavfi', '-i', 'testsrc2=s=720x1280:r=30:d=6', '-vf', 'hue=h=220:s=0.8', *enc], MEDIA / 'footage_tall.mp4')
    page(MEDIA / 'page_a.png', 1080, 1400, 1)
    page(MEDIA / 'page_b.png', 1080, 1900, 2)
    # 引语背景（说话人照片位）、收尾象征画面：渐变 + 几块色块
    grad = lambda c0, c1, w, h: 'gradients=s=%dx%d:c0=%s:c1=%s:x0=0:y0=0:x1=%d:y1=%d:d=1' % (w, h, c0, c1, w, h)
    run(['-f', 'lavfi', '-i', grad('0x2a2420', '0x7d6a58', 1594, 1920),
         '-vf', 'drawbox=x=420:y=420:w=420:h=520:color=0x9c8672:t=fill,drawbox=x=260:y=1000:w=760:h=920:color=0x3b3f4f:t=fill',
         '-frames:v', '1'], MEDIA / 'portrait.png')
    run(['-f', 'lavfi', '-i', grad('0x0b1626', '0x3d6470', 1080, 1920),
         '-vf', 'drawbox=x=0:y=1380:w=1080:h=6:color=0x9fb8c0:t=fill,drawbox=x=640:y=900:w=8:h=1020:color=0x6c8790:t=fill',
         '-frames:v', '1'], MEDIA / 'end.png')
    # 测"真人主播槽"用：一条竖屏测试视频（不是人，只验证主播位 / 画中画走真视频这条路）
    run(['-f', 'lavfi', '-i', 'testsrc2=s=540x960:r=30:d=24', *enc], MEDIA / 'presenter_test.mp4')


if __name__ == '__main__':
    try:
        main()
    except subprocess.CalledProcessError as e:
        sys.exit('ffmpeg 失败：%s（ffmpeg 太老可能没有 gradients 源，升级到 5.0 以上）' % e)
