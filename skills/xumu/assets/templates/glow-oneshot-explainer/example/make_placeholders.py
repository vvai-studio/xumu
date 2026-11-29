# 生成示例用的占位素材（ffmpeg lavfi 现场合成，不下载任何东西）。
# 这个风格的画面全是代码画的，不需要图片和视频；唯一的外部素材是配乐，这里合成一段“示意”配乐给 tools/mix.py 试混音：
#   python example/make_placeholders.py
# 产出 example/media/music_placeholder.wav：48 kHz 立体声 32 s，低音正弦 + 渐强的和弦层（sine 叠加），
# 中段（约 20 s）最响，对应 L0048“配乐最响的一段对齐全片高潮”。成片里不能当真配乐用。
import os, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "media"); os.makedirs(OUT, exist_ok=True)
FF = os.environ.get("FFMPEG", "ffmpeg")
env = "(0.35+0.65*exp(-pow((t-20)/8\\,2)))"
expr = (f"{env}*(0.20*sin(2*PI*55*t)+0.10*sin(2*PI*110*t)*(0.6+0.4*sin(2*PI*0.5*t))"
        f"+0.06*sin(2*PI*164.8*t)+0.05*sin(2*PI*220*t)*gt(t\\,8)+0.04*sin(2*PI*329.6*t)*gt(t\\,16))")
subprocess.run([FF, "-v", "error", "-y", "-f", "lavfi", "-i", f"aevalsrc={expr}|{expr}:s=48000:d=32",
                "-c:a", "pcm_s16le", os.path.join(OUT, "music_placeholder.wav")], check=True)
print("placeholders ok:", OUT)
