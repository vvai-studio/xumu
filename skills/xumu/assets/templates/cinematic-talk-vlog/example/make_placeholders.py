# 生成示例用的占位素材（全部 ffmpeg lavfi 现场合成，不下载任何东西）。成片里一律标“示意”。
#   python example/make_placeholders.py
# 产出 example/media/：
#   talk.mp4   对谈实拍占位：color + geq 画的暗暖光斑（“人头”+“台灯焦外”）1280×720 30 fps 24 s，
#              带一条“说话”占位声（断续的低音 + 极轻底噪，每 2.6 s 停 0.4 s）
#   broll.mp4  B-roll 占位：mandelbrot 1280×720 30 fps 6 s，无声
#   page.png   网页截图占位：1600×1100 浅灰页面 + 深色色块当“页眉 / 标题 / 原句”
import os, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "media"); os.makedirs(OUT, exist_ok=True)
FF = os.environ.get("FFMPEG", "ffmpeg")

def run(args):
    subprocess.run([FF, "-v", "error", "-y"] + args, check=True)

voice = "0.22*sin(2*PI*170*t)*(0.55+0.45*sin(2*PI*3.1*t))*gt(mod(t\\,2.6)\\,0.4)+0.004*(random(0)-0.5)"
# 画面：暗暖底 + 一团缓慢晃动的“人头”暖色光斑（中左）+ 右上琥珀“台灯焦外” + 底部“肩膀”，再加一点时间噪声
lamp = "255*exp(-(pow(X-470\\,2)+pow(Y-95\\,2))/700)"
head = "exp(-5*(pow((X-250-8*sin(T*0.7))/72\\,2)+pow((Y-150-3*sin(T*1.3))/95\\,2)))"
body = "exp(-2*(pow((X-262)/150\\,2)+pow((Y-345)/90\\,2)))"
geq = (f"geq=r='26+18*Y/360+0.75*{lamp}+165*{head}+45*{body}'"
       f":g='22+14*Y/360+0.6*{lamp}+115*{head}+38*{body}'"
       f":b='16+9*Y/360+0.25*{lamp}+88*{head}+40*{body}'")
run(["-f", "lavfi", "-i", f"color=c=black:s=640x360:r=30:d=24,format=rgb24,{geq},scale=1280:720:flags=bicubic,noise=alls=5:allf=t",
     "-f", "lavfi", "-i", f"aevalsrc={voice}:s=48000:d=24",
     "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-c:a", "aac", "-b:a", "128k", "-shortest",
     os.path.join(OUT, "talk.mp4")])
run(["-f", "lavfi", "-i", "mandelbrot=s=1280x720:rate=30", "-t", "6",
     "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", os.path.join(OUT, "broll.mp4")])

boxes = [(70, 5, 830, 100, "0x3a4a5a"), (85, 316, 645, 46, "0x222222")]
x = 670
for w in (60, 110, 40, 150, 90, 70, 130, 55, 120, 80, 100):       # 原句：一串“词”色块，拆成两段裁
    boxes.append((x, 1019, w, 29, "0x333333")); x += w + 18
for y in range(440, 1000, 46):                                     # 正文行
    boxes.append((85, y, 1300 - (y * 7) % 400, 22, "0x9a9a9a"))
vf = ",".join(f"drawbox=x={bx}:y={by}:w={bw}:h={bh}:color={c}:t=fill" for bx, by, bw, bh, c in boxes)
run(["-f", "lavfi", "-i", "color=c=0xf2f2f2:s=1600x1100", "-vf", vf, "-frames:v", "1", os.path.join(OUT, "page.png")])
print("placeholders ok:", OUT)
