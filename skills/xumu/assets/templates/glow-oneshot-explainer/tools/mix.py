# 配乐 + 按画面事件合成的音效（改自《人类发展史》的 mix.py，只留辉光片用到的五种声音）。
#   node render.mjs content.json --events            → out/events.json
#   python tools/mix.py out/events.json music.wav out/mix.wav
#   ffmpeg -i out/<name>.mp4 -i out/mix.wav -map 0:v -map 1:a -c:v copy -c:a aac -b:a 192k -shortest out/<name>_有声.mp4
# 音效事件写在 content.json 的 sfx（故事时间 τ），render.mjs 换算成成片时间。配乐要 48 kHz wav；
# 配乐最响的一段对齐全片高潮（L0048），结尾 1.4 s 淡出。依赖 numpy、scipy。
import json, sys
import numpy as np
from scipy import signal
from scipy.io import wavfile

SR = 48000
MUSIC_GAIN, FADE_S, PEAK = 0.62, 1.4, 0.95
ev = json.load(open(sys.argv[1], encoding='utf-8'))
dur = ev['dur']
rate, mus = wavfile.read(sys.argv[2])
assert rate == SR, 'music must be 48 kHz'
mus = mus.astype(np.float32) / 32768
if mus.ndim == 1: mus = np.stack([mus, mus], 1)
N = int(dur * SR)
mus = mus[:N]
if len(mus) < N: mus = np.pad(mus, ((0, N - len(mus)), (0, 0)))
fx = np.zeros((N, 2), np.float32)
rng = np.random.default_rng(3)

def band(x, lo, hi, order=2):
    return signal.sosfilt(signal.butter(order, [lo, hi], 'bandpass', fs=SR, output='sos'), x)
def low(x, hi):
    return signal.sosfilt(signal.butter(2, hi, 'lowpass', fs=SR, output='sos'), x)
def put(t, y, gain=1., pan=0.):
    i = int(t * SR)
    if i >= N: return
    y = y[:N - i] * gain
    fx[i:i + len(y), 0] += y * (1 - max(pan, 0))
    fx[i:i + len(y), 1] += y * (1 + min(pan, 0))

def press():     # 一下轻压（小东西一个个出现）
    n = int(.07 * SR); e = np.exp(-np.arange(n) / (SR * .012))
    return (band(rng.normal(size=n), 700, 3600) * .7 + np.sin(2 * np.pi * rng.uniform(150, 210) * np.arange(n) / SR) * .6) * e
def carve(d):    # 连续的短碎声（草线、刻痕长出来）
    n = int(d * SR); y = np.zeros(n); t = 0
    while t < d - .12:
        k = int(rng.uniform(.05, .13) * SR); s = int(t * SR); z = band(rng.normal(size=k), 900, 5200) * np.exp(-np.arange(k) / (k * .35))
        y[s:s + k] += z[:len(y[s:s + k])] * rng.uniform(.5, 1); t += rng.uniform(.05, .13)
    return y
def slam():      # 大冲击（配震动）
    n = int(1.1 * SR); tt = np.arange(n) / SR
    body = np.sin(2 * np.pi * (46 + 40 * np.exp(-tt * 18)) * tt) * np.exp(-tt * 6.5)
    crack = band(rng.normal(size=n), 400, 3200) * np.exp(-tt * 34)
    return body * 1.1 + crack * .6
def whoosh(d):   # 推镜、变形转场
    n = int(d * SR); x = low(rng.normal(size=n), 900)
    return x * np.sin(np.pi * (np.arange(n) / n) ** 2) * 2.2
def thud():      # 一处亮起
    n = int(.5 * SR); tt = np.arange(n) / SR
    return np.sin(2 * np.pi * 70 * tt) * np.exp(-tt * 12) + band(rng.normal(size=n), 300, 1500) * np.exp(-tt * 45) * .4

for e in ev['ev']:
    t, k = e['t'], e['type']
    if k == 'press':
        for i in range(e.get('n') or 1):
            put(t + i * .05, press(), .32 * rng.uniform(.75, 1), rng.uniform(-.3, .3))
    elif k == 'carve': put(t, carve(e['dur']), .16, -.15)
    elif k == 'slam': put(t, slam(), .62)
    elif k == 'whoosh': put(t, whoosh(e['dur']), .3)
    elif k == 'thud': put(t, thud(), .4)

fade = np.minimum(1, (N - np.arange(N)) / (SR * FADE_S))[:, None]
mixed = mus * MUSIC_GAIN * fade + fx
peak = float(np.abs(mixed).max())
if peak > PEAK: mixed = mixed * (PEAK / peak)
wavfile.write(sys.argv[3], SR, (mixed * 32767).astype(np.int16))
print('mix', round(dur, 2), 'peak', round(peak, 3))
