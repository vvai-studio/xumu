#!/usr/bin/env python3
"""口播时间 → 模板 content.json 的桥（只用标准库 + ffmpeg；tts 子命令另需 edge-tts）。

  python tools/cue_bridge.py tts   --script script.json --voice <Edge 音色名> [--rate +12%] --content example/content.json
                                   [--edit <序幕 edit 目录>] [--out-wav voice.wav] [--head 0.3]
      逐句用 Edge TTS 合成并取 WordBoundary 词时间，按 gap 留气口拼成 voice.wav；
      把每句的 t0 / t1 / words 写回 content.json 的 phrases（sub / en 照 script.json）；
      给了 --edit 就同时写 cue_chars.json + sections.json（每句一个 section，id = 句子 id），cue.py 就能按词找时间。
  python tools/cue_bridge.py marks --plan visual-plan.json --shot <镜头 id> --content example/content.json
      cue.py sync 之后，把这个镜头的 inner_frames（相对镜头起点的帧）换成成片秒数，写进 content.json 的 marks。
      content.json 里写 "$名字" 的地方就跟着计划走，剪辑改了只要重跑 sync + 这一步。

script.json：{"phrases": [{"id": "p1", "tts": "读法", "sub": "屏幕字幕", "en": "English line", "gap": 0.3}, ...]}
坑：edge-tts 7 起默认只给 SentenceBoundary，必须传 boundary="WordBoundary"；offset / duration 单位是 100 纳秒；
每句单独合成时词时间从 0 起算，要加上这句在成片里的起点；数字按读法出词（"零点四"），屏幕写法靠 content.json 的 num_map 对上。
"""
import argparse
import asyncio
import json
import pathlib
import subprocess
import tempfile
import wave

SR = 48000


def read_json(p):
    return json.loads(pathlib.Path(p).read_text(encoding="utf-8"))


def write_json(p, data):
    pathlib.Path(p).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")


async def synth(text, voice, rate, mp3):
    import edge_tts  # noqa: 只有 tts 子命令需要
    try:
        comm = edge_tts.Communicate(text, voice, rate=rate, boundary="WordBoundary")
    except TypeError:  # 6.x 没有 boundary 参数，默认就给 WordBoundary
        comm = edge_tts.Communicate(text, voice, rate=rate)
    audio, words = bytearray(), []
    async for ch in comm.stream():
        if ch["type"] == "audio":
            audio += ch["data"]
        elif ch["type"] == "WordBoundary":
            words.append({"text": ch["text"], "s": ch["offset"] / 1e7, "e": (ch["offset"] + ch["duration"]) / 1e7})
    pathlib.Path(mp3).write_bytes(bytes(audio))
    if not words:
        raise SystemExit(f"没拿到词时间：{text!r}（检查 edge-tts 版本和 boundary 参数）")
    return words


def pcm(mp3):
    wav = str(mp3) + ".wav"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(mp3), "-ar", str(SR), "-ac", "1", wav], check=True)
    with wave.open(wav) as w:
        return w.readframes(w.getnframes())


def cmd_tts(a):
    script = read_json(a.script)["phrases"]
    content = read_json(a.content)
    old = {p["id"]: p for p in content.get("phrases", [])}
    tmp = pathlib.Path(tempfile.mkdtemp(prefix="cue_bridge_"))
    t, out, phrases, chars, sections = a.head, bytearray(), [], [], []
    for p in script:
        words = asyncio.run(synth(p["tts"], a.voice, a.rate, tmp / f"{p['id']}.mp3"))
        raw = pcm(tmp / f"{p['id']}.mp3")
        keep = raw[: int((words[-1]["e"] + 0.10) * SR) * 2]            # 去掉句尾静音，留 0.1 s
        start = int(round(t * SR)) * 2
        if len(out) < start:
            out += b"\x00" * (start - len(out))
        out[start:start + len(keep)] = keep
        ws = [{"text": w["text"], "t0": round(t + w["s"], 3), "t1": round(t + w["e"], 3)} for w in words]
        q = {**old.get(p["id"], {}), "id": p["id"], "sub": p.get("sub", p["tts"]), "en": p.get("en", ""), "t0": ws[0]["t0"], "t1": ws[-1]["t1"], "words": ws}
        q.pop("units", None)
        phrases.append(q)
        for w in ws:
            for c in w["text"].replace(" ", ""):
                chars.append({"sec": p["id"], "c": c, "t": w["t0"], "e": w["t1"]})
        sections.append({"id": p["id"], "start": round(t, 4), "end": round(t + len(keep) / 2 / SR, 4)})
        t += len(keep) / 2 / SR + p.get("gap", 0.3)
        print(f"{p['id']} {q['t0']:6.2f}-{q['t1']:6.2f}  " + " ".join(f"{w['text']}@{w['t0']:.2f}" for w in ws))
    with wave.open(str(a.out_wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(bytes(out))
    content["phrases"] = phrases
    write_json(a.content, content)
    if a.edit:
        edit = pathlib.Path(a.edit)
        edit.mkdir(parents=True, exist_ok=True)
        (edit / "cue_chars.json").write_text(json.dumps(chars, ensure_ascii=False), encoding="utf-8")
        write_json(edit / "sections.json", sections)
    print("写出", a.out_wav, "；phrases 已写回", a.content, "；口播结束于", round(t, 2), "s")


def cmd_marks(a):
    plan = read_json(a.plan)
    fps = plan.get("timeline", {}).get("fps", 30)
    shot = next((s for s in plan.get("shots", []) if s.get("id") == a.shot), None)
    if not shot or "inner_frames" not in shot:
        raise SystemExit(f"计划里没有镜头 {a.shot}，或它还没有 inner_frames（先跑 cue.py sync）")
    content = read_json(a.content)
    marks = content.setdefault("marks", {})
    for name, f in shot["inner_frames"].items():
        marks[name] = round((shot.get("from_frame", 0) + f) / fps, 3)
    write_json(a.content, content)
    print("marks 已更新：", json.dumps(marks, ensure_ascii=False))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    t = sub.add_parser("tts")
    t.add_argument("--script", required=True)
    t.add_argument("--voice", required=True, help="Edge TTS 音色名（edge-tts --list-voices）")
    t.add_argument("--rate", default="+0%")
    t.add_argument("--content", required=True)
    t.add_argument("--edit", help="序幕 edit 目录：写 cue_chars.json + sections.json")
    t.add_argument("--out-wav", default="voice.wav")
    t.add_argument("--head", type=float, default=0.3, help="第一句前留的秒数")
    m = sub.add_parser("marks")
    m.add_argument("--plan", required=True)
    m.add_argument("--shot", required=True)
    m.add_argument("--content", required=True)
    a = ap.parse_args()
    cmd_tts(a) if a.cmd == "tts" else cmd_marks(a)


if __name__ == "__main__":
    main()
