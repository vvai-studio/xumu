// 读 content.json、把"锚点"换成秒。画面上的每个时间点都挂在口播上，换配音只要换 cue。
//
// cue.phrases[i] = { id, sub（字幕）, tts（配音原文，可省，默认同 sub）, t0, t1,
//                    words?: [{ w, t0, t1 }]   // Edge TTS WordBoundary 或 cue.py 词级时间（可选）
//                    chars?: [{ ch, t0, t1 }]  // 逐字时间（可选，要和 tts 逐字对齐） }
// 锚点写法（content.json 里所有 "at"）：
//   1.25                          绝对秒
//   "q2.t0" / "q2.t1"             句子开头 / 结尾
//   "q2@全世界"                    句子 q2 里"全世界"开口的时刻
//   { "p": "q2", "w": "全世界", "edge": "end", "n": 2, "d": -0.05 }   第 2 次出现、取说完的时刻、再偏 −0.05 s
//   [ 锚点, 偏移 ]                 偏移可以是秒（-0.1）或帧（"-4f"）
// 没有 words / chars 时，按字数比例在句内插值（标点算 0.6 个字，句尾标点不算）。
export async function loadContent() {
  const q = new URLSearchParams(location.search);
  const url = new URL(q.get("content") || "example/content.json", location.href);
  const c = await (await fetch(url)).json();
  c._base = url.href; c._edition = q.get("ed") || "";
  return c;
}
export const mediaURL = (c, p) => new URL(p, c._base).href;

const PUNCT = /[，。：；？！、,.:;?!\s]/;
export function makeCue(cue, fps = 30) {
  const F = 1 / fps;
  const PH = Object.fromEntries(cue.phrases.map((p) => [p.id, p]));
  const text = (p) => p.tts ?? p.sub;
  function phrase(id) { const p = PH[id]; if (!p) throw new Error("cue 里没有句子 " + id); return p; }
  function wordTime(id, word, edge = "start", n = 1) {
    const p = phrase(id), s = text(p);
    let idx = -1; for (let k = 0; k < n; k++) idx = s.indexOf(word, idx + 1);
    if (idx < 0) throw new Error(`cue 找不到：句子 ${id} 里的"${word}"（第 ${n} 次）`);
    const ci = edge === "end" ? idx + word.length : idx;   // 字符边界
    if (p.chars && p.chars.length) {
      const ch = p.chars; return edge === "end" ? ch[Math.min(ch.length, ci) - 1].t1 : ch[Math.min(ch.length - 1, ci)].t0;
    }
    if (p.words && p.words.length) {
      let pos = 0; const spans = p.words.map((w) => { const i = s.indexOf(w.w, pos); const a = i < 0 ? pos : i; pos = a + w.w.length; return { a, b: pos, t0: w.t0, t1: w.t1 }; });
      const sp = spans.find((x) => ci >= x.a && ci <= x.b && (edge === "end" ? ci > x.a : ci < x.b)) || (ci <= spans[0].a ? spans[0] : spans[spans.length - 1]);
      const k = Math.min(1, Math.max(0, (ci - sp.a) / Math.max(1, sp.b - sp.a)));
      return sp.t0 + (sp.t1 - sp.t0) * k;
    }
    const cs = [...s];
    let last = cs.length; while (last > 0 && PUNCT.test(cs[last - 1])) last--;
    const w = cs.map((c, i) => (i >= last ? 0 : PUNCT.test(c) ? 0.6 : 1));
    const tot = w.reduce((a, b) => a + b, 0);
    const cum = w.slice(0, ci).reduce((a, b) => a + b, 0);
    return p.t0 + (p.t1 - p.t0) * (cum / tot);
  }
  const off = (d) => (d == null ? 0 : typeof d === "number" ? d : /f$/.test(d) ? parseFloat(d) * F : parseFloat(d));
  function at(a) {
    if (a == null) return null;
    if (typeof a === "number") return a;
    if (Array.isArray(a)) return at(a[0]) + off(a[1]);
    if (typeof a === "object") return (a.w != null ? wordTime(a.p, a.w, a.edge, a.n || 1) : phrase(a.p)[a.edge === "end" ? "t1" : "t0"]) + off(a.d);
    const m = /^([^@]+?)\.(t0|t1)$/.exec(a); if (m) return phrase(m[1])[m[2]];
    const i = a.indexOf("@"); if (i > 0) return wordTime(a.slice(0, i), a.slice(i + 1));
    return phrase(a).t0;
  }
  return { at, phrase, phrases: cue.phrases, F };
}
// 简单标记：*琥珀* !红! ——其余文字按原样转义
export function mark(s, amber, red) {
  const esc = String(s ?? "").replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
  return esc.replace(/\*([^*]+)\*/g, `<span style="color:${amber}">$1</span>`).replace(/!([^!]+)!/g, `<span style="color:${red}">$1</span>`);
}
