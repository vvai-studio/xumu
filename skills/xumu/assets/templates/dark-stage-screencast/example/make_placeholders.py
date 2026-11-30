"""用 ffmpeg 现场生成示例要的占位素材（不下载、不带真实截图）：5 张网页截图位、1 张桌面照片位、2 段网页录屏位。
用法：在模板目录下 `python example/make_placeholders.py`；之后 `node render.mjs stills 2,14,20`。
占位是浅灰"网页骨架"（顶栏 + 标题条 + 正文条），尺寸和样片里用的真实素材一致，所以 content.json 里的
框 / 条坐标（rect、crop）落在差不多的位置上；换成真素材时按真素材重新量坐标。
"""
import pathlib
import subprocess

HERE = pathlib.Path(__file__).resolve().parent
OUT = HERE / 'assets'
OUT.mkdir(exist_ok=True)


def page(name, w, h, seconds=None):
    """浅灰网页骨架；seconds 有值时输出向上滚动的视频（模拟网页录屏）。"""
    boxes = ['drawbox=x=0:y=0:w=iw:h=56:color=0xD6D6D2:t=fill',
             'drawbox=x=iw*0.2:y=110:w=iw*0.42:h=40:color=0xC4C4C0:t=fill']
    for i, y in enumerate(range(200, h * 3 if seconds else h - 60, 40)):
        boxes.append(f'drawbox=x=iw*0.2:y={y}:w=iw*{0.35 + 0.2 * (i % 3) / 2:.3f}:h=14:color=0xCECECA:t=fill')
        if i % 9 == 4:   # 每隔一段放一块"配图"
            boxes.append(f'drawbox=x=iw*0.2:y={y + 24}:w=iw*0.32:h=120:color=0x9FB4D9:t=fill')
    if seconds:
        tall = h * 3
        vf = ','.join(boxes) + f",crop={w}:{h}:0:'min({tall - h},t*{(tall - h) / seconds:.1f})'"
        src = f'color=c=0xE8E8E5:s={w}x{tall}:d={seconds}:r=30'
        out = OUT / f'{name}.mp4'
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', src, '-vf', vf, '-c:v', 'libx264', '-pix_fmt', 'yuv420p', str(out)]
    else:
        src = f'color=c=0xE8E8E5:s={w}x{h}:d=1'
        out = OUT / f'{name}.png'
        cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', src, '-vf', ','.join(boxes), '-frames:v', '1', str(out)]
    subprocess.run(cmd, check=True)
    return out


def desk(name='desk', w=1920, h=1280):
    """暗调暖色"桌面照片"占位：深褐底 + 浅色笔记本机身；屏幕位置和 content.json 的 quad 大致对上。"""
    vf = ','.join([
        'drawbox=x=0:y=700:w=iw:h=ih-700:color=0x5A3A22:t=fill',          # 桌面
        'drawbox=x=760:y=40:w=860:h=680:color=0xBDBDBA:t=fill',            # 屏幕外框
        'drawbox=x=790:y=70:w=800:h=620:color=0x111111:t=fill',            # 黑屏
        'drawbox=x=640:y=720:w=1000:h=300:color=0xA9A9A6:t=fill',          # 键盘区
    ])
    out = OUT / f'{name}.jpg'
    subprocess.run(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'lavfi', '-i', f'color=c=0x1A120C:s={w}x{h}:d=1', '-vf', vf,
                    '-frames:v', '1', '-q:v', '3', str(out)], check=True)
    return out


if __name__ == '__main__':
    made = [page('page_a', 1600, 1000), page('page_b', 1600, 1000), page('page_c', 1600, 1600),
            page('page_d', 1600, 1400), page('page_e', 1600, 1000), desk(),
            page('rec_a', 1600, 1000, seconds=5.4), page('rec_b', 1600, 1000, seconds=7.4)]
    for p in made:
        print('写出', p.relative_to(HERE.parent))
