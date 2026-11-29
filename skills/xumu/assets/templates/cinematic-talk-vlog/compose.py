# 暗调对谈跳切 vlog 模板 · 画面合成 + 声音（由 render.mjs 调用，不单独跑）
#   python compose.py <out>/build/plan.json
# 画面：按帧号读对谈素材（ffmpeg 流式解码）→ 可选水平翻转 / 局部压暗 → 按取景裁切 + 正弦漂移 → 放大到成片尺寸 → 锐化 → 暗暖调色；
#       B-roll 整屏硬切（实拍 / 录屏满屏，网页截图放暗底上只取裁片）；最后叠 render.mjs 截好的透明字幕层。
# 声音：按段拼原声，字卡下垫房间底噪，下行门限 → 压缩增益限幅 → 章节卡前 50 ms 静音接合成短音效 → 再限幅。
# 一帧画面只由帧号决定（固定种子，不用 hash()），所以单帧、乱序、整片渲染出的同一帧完全一样。
# 移植自样片 v2.1 的 render.py 与 tools/finish.py；风格常量在 main.js 的 PICTURE / SOUND，经 plan.json 传进来。
import json, math, os, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

JOB = json.load(open(sys.argv[1], encoding="utf-8"))
C, PLAN = JOB["content"], JOB["plan"]
PIC, SND = PLAN["picture"], PLAN["sound"]
FPS, W, H = PLAN["fps"], PLAN["W"], PLAN["H"]
SEGS = PLAN["segments"]
SW, SH = C.get("source_size", [1280, 720])
BASE = JOB["content_dir"]
FF = os.environ.get("FFMPEG", "ffmpeg")

def media(p):
    return p if os.path.isabs(p) else os.path.join(BASE, p)

def seg_index(f):
    for i, s in enumerate(SEGS):
        if s["f0"] <= f < s["f0"] + s["n"]:
            return i
    return len(SEGS) - 1

# ---------- 源帧读取（每段从段首流式解码，缓存最近一帧；往回跳就重开，所以结果和读取顺序无关） ----------
class Reader:
    def __init__(self, path, t_in):
        self.p = subprocess.Popen([FF, "-v", "error", "-ss", f"{t_in:.3f}", "-i", path, "-vf", f"fps={FPS},scale={SW}:{SH}:flags=lanczos",
                                   "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=10**8)
        self.idx = -1; self.frame = None
    def get(self, k):
        n = SW * SH * 3
        while self.idx < k:
            b = self.p.stdout.read(n)
            if len(b) < n:
                break
            self.frame = np.frombuffer(b, np.uint8).reshape(SH, SW, 3); self.idx += 1
        if self.frame is None:
            raise SystemExit("读不到素材帧，检查素材路径和入点")
        return self.frame
    def close(self):
        try: self.p.kill()
        except Exception: pass

READERS = {}
def src_frame(key, path, t_in, k):
    r = READERS.get(key)
    if r is None or r.idx > k:
        if r: r.close()
        r = Reader(media(path), t_in); READERS[key] = r
    return r.get(k)

# ---------- 画面处理 ----------
def drift(t, seed):
    D = PIC["drift"]; a = D["amp"] * W
    dx = a * sum(w * math.sin(t * fr + m * seed) for w, fr, m in D["x"])
    dy = D["y_scale"] * a * sum(w * math.sin(t * fr + m * seed) for w, fr, m in D["y"])
    return dx, dy

LM = C.get("logo_mask")          # 素材里的台标 / 水印局部压暗（软边椭圆，源像素坐标）
if LM:
    _yy, _xx = np.mgrid[0:SH, 0:SW].astype(np.float32)
    _d = ((_xx - LM["cx"]) / LM["rx"]) ** 2 + ((_yy - LM["cy"]) / LM["ry"]) ** 2
    _m = np.clip((1.0 - _d) / (2 * LM["feather"] / LM["rx"]), 0, 1); _m = _m * _m * (3 - 2 * _m)
    LOGO_GAIN = (1 - _m * (1 - LM["keep"]))[..., None]
else:
    LOGO_GAIN = None

V = PIC["vignette"]
YY, XX = np.mgrid[0:H, 0:W].astype(np.float32)
VIG = 1.0 - V["depth"] * np.clip(((XX - W * V["cx"]) / (W * V["rx"])) ** 2 + ((YY - H * V["cy"]) / (H * V["ry"])) ** 2, 0, 1) ** V["pow"]
VIG = VIG * (V["left_base"] + (1 - V["left_base"]) * np.clip(XX / (W * V["left_ramp"]), 0, 1))
VIG = VIG[..., None]
GAIN = np.array(PIC["grade"]["gain"], np.float32)

def grade(img):
    a = np.asarray(img, np.float32) / 255.0
    a = a ** PIC["grade"]["gamma"]
    a *= GAIN
    a *= VIG
    return Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8))

def framing_at(s, t_src):
    name = s["framing"]
    for c in s.get("cuts", []):
        if t_src + 1e-6 >= c["at"]: name = c["framing"]
    return name

def seed_of(sid):
    return sum(ord(ch) for ch in sid) % 7

def talk_picture(s, k, t_out):
    t_src = s["src"][0] + k / FPS
    fr = C["framings"][framing_at(s, t_src)]
    asset = C["assets"][s.get("asset", C["talk_asset"])]
    src = src_frame("talk_" + s["id"], asset["file"], s["src"][0], k)
    if C.get("mirror"): src = src[:, ::-1]
    if LOGO_GAIN is not None: src = (src.astype(np.float32) * LOGO_GAIN).astype(np.uint8)
    dx, dy = drift(t_out, seed_of(s["id"]))
    sc = fr["w"] / W
    x = min(max(fr["x"] + dx * sc, 0), SW - fr["w"]); y = min(max(fr["y"] + dy * sc, 0), SH - fr["h"])
    im = Image.fromarray(np.ascontiguousarray(src)).crop((x, y, x + fr["w"], y + fr["h"])).resize((W, H), Image.LANCZOS)
    u = PIC["unsharp"]; im = im.filter(ImageFilter.UnsharpMask(radius=u["radius"], percent=u["percent"], threshold=u["threshold"]))
    return grade(im)

CACHE = {}
def dark_bg():
    if "bg" not in CACHE:
        arr = np.zeros((H, W, 3), np.float32); arr[...] = PIC["shot_bg"]
        arr *= (0.75 + 0.25 * VIG)
        CACHE["bg"] = Image.fromarray(arr.astype(np.uint8))
    return CACHE["bg"]

def broll_picture(b, s, k):
    a = C["assets"][b["asset"]]
    t_rel = (s["src"][0] + k / FPS) - b["from"]
    if a["kind"] in ("real_footage", "screen_recording"):
        fi = round(t_rel * FPS)
        src = src_frame("b_" + b["asset"] + str(b["from"]), a["file"], b.get("asset_in", 0.0), fi)
        return Image.fromarray(src).resize((W, H), Image.LANCZOS), a["kind"]
    # real_screenshot：暗暖底 + 原图裁片（字不改），整体压暗偏暖，原句到点后琥珀乘色
    if C.get("edition") == "pack" and a.get("pack_text"):
        if ("ph", b["asset"]) not in CACHE:
            im = dark_bg().copy(); d = ImageDraw.Draw(im); l, t, rm, btm = PIC["placeholder_rect"]
            d.rectangle([l, t, W - rm, btm], fill=tuple(PIC["placeholder_fill"]))
            CACHE[("ph", b["asset"])] = im
        return CACHE[("ph", b["asset"])], "placeholder"
    hl = a.get("highlight"); on = hl is not None and round(t_rel * FPS) >= hl.get("on_frame", 0)
    key = ("shot", b["asset"], on)
    if key not in CACHE:
        im = dark_bg().copy()
        page = Image.open(media(a["file"])).convert("RGB")
        for p in a["pieces"]:
            x0, y0, x1, y1 = p["crop"]
            piece = page.crop((x0, y0, x1, y1)).resize((round((x1 - x0) * p["scale"]), round((y1 - y0) * p["scale"])), Image.LANCZOS)
            arr = np.asarray(piece, np.float32)
            if on and p.get("hl"):
                arr = arr * (np.array(hl.get("rgb", PIC["shot_highlight"]), np.float32) / 255.0)
            arr = arr * np.array(PIC["shot_darken"], np.float32)
            im.paste(Image.fromarray(np.clip(arr, 0, 255).astype(np.uint8)), tuple(p["at"]))
        CACHE[key] = im
    return CACHE[key], a["kind"]

def picture_alpha(s, k):
    a = 1.0; b0 = s.get("black_first", 0)
    if s.get("black_first") and k < s["black_first"]: a = 0.0
    elif s.get("fade_in") and k < b0 + s["fade_in"]: a = min(a, (k - b0 + 1) / (s["fade_in"] + 1))
    if s.get("fade_out") and k >= s["n"] - s["fade_out"]: a = min(a, (s["n"] - k - 1) / s["fade_out"])
    return a

OV = {}
def overlay(f):
    name = JOB["overlay"].get(str(f))
    if not name: return None
    if name not in OV: OV[name] = Image.open(os.path.join(JOB["overlay_dir"], name)).convert("RGBA")
    return OV[name]

def render_frame(f):
    s = SEGS[seg_index(f)]; k = f - s["f0"]
    kind = "card"
    if s["kind"] == "talk":
        t_src = s["src"][0] + k / FPS
        pic, kind = talk_picture(s, k, f / FPS), "real_footage"
        for b in s.get("broll", []):
            if b["from"] - 1e-6 <= t_src < b["to"] - 1e-6:
                pic, kind = broll_picture(b, s, k)
        a = picture_alpha(s, k)
        if a < 1: pic = Image.blend(Image.new("RGB", (W, H)), pic, max(a, 0))
        canvas = pic.convert("RGBA")
    else:
        canvas = Image.new("RGBA", (W, H), (0, 0, 0, 255))
    ov = overlay(f)
    if ov is not None: canvas.alpha_composite(ov)
    return canvas.convert("RGB"), kind, s["id"]

# ---------- 声音 ----------
SR = SND["sr"]
AUD = {}
def read_audio(asset):
    if asset not in AUD:
        raw = subprocess.run([FF, "-v", "error", "-i", media(C["assets"][asset]["file"]), "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout
        AUD[asset] = np.frombuffer(raw, np.float32).reshape(-1, 2)
    return AUD[asset]

def card_sfx():
    # 本地合成的章节卡音效：中高频为主、重心约 2 kHz、约 0.5 s 衰减、0.25 s 处小二次峰（固定种子 19）
    n = int(0.55 * SR); t = np.arange(n) / SR
    rng = np.random.default_rng(19)
    spec = np.fft.rfft(rng.standard_normal(n)); fr = np.fft.rfftfreq(n, 1 / SR)
    spec *= np.exp(-((np.log(fr + 1) - np.log(2000)) ** 2) / (2 * 0.55 ** 2))
    band = np.fft.irfft(spec, n)
    env = np.exp(-t / 0.10) + 0.45 * np.exp(-np.clip(t - 0.25, 0, None) / 0.07) * (t >= 0.25)
    m = int(0.004 * SR); click = np.zeros(n); click[:m] = rng.standard_normal(m) * np.hanning(m)
    y = band * env + 0.6 * click; y /= np.abs(y).max()
    return np.stack([y, y], 1).astype(np.float32) * 0.5

def gate(x):
    G = SND["gate"]; mono = x.mean(1); w = int(0.01 * SR); n = len(mono) // w
    env = 20 * np.log10(np.sqrt((mono[:n * w].reshape(n, w) ** 2).mean(1)) + 1e-9)
    tgt = np.where(env > G["thr_db"], 1.0, 10 ** (G["range_db"] / 20)); hw = int(G["hold"] / 0.01)
    for i in range(n):
        if env[i] > G["thr_db"]: tgt[i:i + hw] = np.maximum(tgt[i:i + hw], 1.0)
    g = np.empty(n); cur = tgt[0] if n else 1.0
    ka, kr = math.exp(-0.01 / G["att"]), math.exp(-0.01 / G["rel"])
    for i in range(n):
        kk = ka if tgt[i] > cur else kr
        cur = tgt[i] + (cur - tgt[i]) * kk; g[i] = cur
    gs = np.interp(np.arange(len(mono)), np.arange(n) * w + w / 2, g).astype(np.float32)
    return x * gs[:, None]

def roomtone(n):
    rt_cfg = C["roomtone"]; voice = read_audio(rt_cfg.get("asset", C["talk_asset"]))
    a, b = (int(t * SR) for t in rt_cfg["src"])
    rt = voice[a:b]; L = len(rt); xf = min(int(0.05 * SR), L // 2)
    out = np.zeros((n, 2), np.float32); p = 0
    win = np.ones(L, np.float32); win[:xf] = np.linspace(0, 1, xf); win[-xf:] = np.linspace(1, 0, xf)
    while p < n:
        m = min(L, n - p); out[p:p + m] += rt[:m] * win[:m, None]; p += L - xf
    return out

def wav_write(path, x):
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2); wf.setsampwidth(2); wf.setframerate(SR)
        wf.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())

def wav_read(path):
    w = wave.open(path); return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32).reshape(-1, 2) / 32768

def build_audio(bd):
    total = int(PLAN["nframes"] / FPS * SR)
    mix = np.zeros((total + SR, 2), np.float32); ramp = int(SND["edge_ramp_s"] * SR)
    sfx_at, silences = [], []
    for s in SEGS:
        p0 = int(s["f0"] / FPS * SR); nseg = int(s["n"] / FPS * SR)
        if s["kind"] == "talk":
            voice = read_audio(s.get("asset", C["talk_asset"]))
            a = int(s["src"][0] * SR); b = int(s.get("audio_end", s["src"][1]) * SR)
            seg = voice[a:b].copy(); n = min(len(seg), nseg); seg = seg[:n]
            w = np.ones(n, np.float32); w[:ramp] = np.linspace(0, 1, ramp); w[-ramp:] = np.linspace(1, 0, ramp)
            mix[p0:p0 + n] += seg * w[:, None]
            if n < nseg: mix[p0 + n:p0 + nseg] += roomtone(nseg - n)       # 说完到段尾垫底噪，不带出下一个词
        else:
            mix[p0:p0 + nseg] += roomtone(nseg)                              # 标题卡、章节卡下面垫房间底噪
            if s.get("silence_tail_frames"):
                silences.append([(p0 + nseg) / SR - s["silence_tail_frames"] / FPS, (p0 + nseg) / SR])
            if s.get("sfx") == "card":
                silences.append([p0 / SR, p0 / SR + SND["sfx_pre_silence_s"]]); sfx_at.append(p0 / SR + SND["sfx_pre_silence_s"])
    raw = os.path.join(bd, "mix_raw.wav"); wav_write(raw, gate(mix[:total]))
    bed = os.path.join(bd, "mix_bed.wav")
    subprocess.run([FF, "-v", "error", "-y", "-i", raw, "-af", SND["master"], "-ar", str(SR), bed], check=True)
    x = wav_read(bed).copy(); fx = card_sfx()
    mono = x.mean(1); w = SR // 20; n = len(mono) // w
    r = 20 * np.log10(np.sqrt((mono[:n * w].reshape(n, w) ** 2).mean(1)) + 1e-9)
    speech = float(np.median(r[r > -35])) if (r > -35).any() else -20.0
    fpk = 20 * np.log10(np.sqrt((fx[:w].mean(1) ** 2).mean()) + 1e-9)
    g = 10 ** ((speech + SND["sfx_over_speech_db"] - fpk) / 20)
    for t in sfx_at:
        p = int(t * SR); m = min(len(fx), len(x) - p)
        if m > 0: x[p:p + m] += fx[:m] * g
    for a, b in silences:
        x[int(a * SR):int(b * SR)] = 0
    pre = os.path.join(bd, "mix_pre.wav"); wav_write(pre, x)
    fin = os.path.join(bd, "mix_final.wav")
    subprocess.run([FF, "-v", "error", "-y", "-i", pre, "-af", SND["final_limit"], "-ar", str(SR), fin], check=True)
    print("说话中位电平 dBFS", round(speech, 1))
    return fin

# ---------- 主程序 ----------
def main():
    od, bd = JOB["out_dir"], JOB["build_dir"]; frames = JOB["frames"]; name = JOB["name"]
    if JOB["mode"] == "stills":
        sd = os.path.join(od, "stills"); os.makedirs(sd, exist_ok=True)
        for f in frames:
            im, kind, sid = render_frame(f)
            p = os.path.join(sd, f"f{f:06d}_{sid}.png"); im.save(p); print("still", p)
        return
    a, b = frames[0], frames[-1] + 1
    full = (a == 0 and b == PLAN["nframes"])
    vid = os.path.join(bd, f"video_{a}-{b}.mp4")
    enc = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                            "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p", vid], stdin=subprocess.PIPE)
    stats = []
    for f in frames:
        im, kind, sid = render_frame(f)
        enc.stdin.write(im.tobytes()); stats.append({"f": f, "kind": kind, "seg": sid})
        if (f - a) % 100 == 0: print("frame", f, "/", b, flush=True)
    enc.stdin.close(); enc.wait()
    json.dump({"frames": stats}, open(os.path.join(bd, f"frames_{a}-{b}.json"), "w", encoding="utf-8"), ensure_ascii=False)
    out = os.path.join(od, f"{name}.mp4" if full else f"{name}_{a}-{b}.mp4")
    if JOB.get("audio", True):
        fin = build_audio(bd)
        subprocess.run([FF, "-v", "error", "-y", "-i", vid, "-ss", f"{a / FPS:.6f}", "-t", f"{(b - a) / FPS:.6f}", "-i", fin,
                        "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-shortest", out], check=True)
    else:
        os.replace(vid, out)
    print("video ok", out)

if __name__ == "__main__":
    main()
