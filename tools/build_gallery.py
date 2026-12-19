"""Build the GitHub view of the style gallery: docs/GALLERY.md and docs/gallery-preview.jpg.

The skill's own gallery (`style_tools.py gallery html`) is a local page that also shows reference clips kept on
this machine. GitHub cannot render that page, so this script turns the frames that ship with the skill
(`skills/xumu/assets/gallery/<key>.jpg`) into a Markdown page grouped by family, plus one preview strip for the
README. Run it whenever styles or frames change; `--check` fails if the committed files are stale.

    uv run --no-project --with pillow python tools/build_gallery.py [--check]
"""
from __future__ import annotations

import argparse
import html
import io
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "xumu"
STYLES = SKILL / "library" / "styles"
DOCS = ROOT / "docs"
OUT_MD = DOCS / "GALLERY.md"
OUT_PREVIEW = DOCS / "gallery-preview.jpg"
COLS = 4
PREVIEW_COLS, PREVIEW_ROWS, TILE_W, TILE_H, GAP = 8, 3, 240, 135, 4
KIND = {"render": "真帧", "concept": "示意", "reference": "参考片截帧"}


def load_styles() -> list[dict]:
    styles = []
    for f in sorted(STYLES.glob("*/style.json")):
        s = json.loads(f.read_text(encoding="utf-8"))
        if s.get("kind") == "combo":
            continue
        styles.append(s)
    return styles


def frame_rel(s: dict) -> str:
    """Repo-relative path of the frame that ships with the skill, or '' if none is packed."""
    frame = (s.get("gallery") or {}).get("frame") or ""
    candidates = [frame] if frame.startswith("assets/") else []
    candidates.append(f"assets/gallery/{s['key']}.jpg")
    for c in candidates:
        if (SKILL / c).is_file():
            return f"skills/xumu/{c}"
    return ""


def sample_link(s: dict) -> str:
    g = s.get("gallery") or {}
    pack = g.get("sample_pack") or ""
    if pack.startswith("assets/") and (SKILL / pack).is_file():
        return f"../skills/xumu/{pack}"
    url = g.get("sample_url") or ""
    return url if url.startswith("https://") else ""


def anchor(family: str) -> str:
    # GitHub heading slugs: lowercase, drop punctuation except - and _, spaces -> '-'
    out = []
    for ch in family.lower():
        if ch.isalnum() or ch in "-_":
            out.append(ch)
        elif ch == " ":
            out.append("-")
    return "".join(out)


def build_markdown(styles: list[dict]) -> str:
    families: dict[str, list[dict]] = {}
    for s in styles:
        families.setdefault(s.get("family") or "未分类", []).append(s)
    with_frame = sum(1 for s in styles if frame_rel(s))
    lines = [
        "# 序幕风格画廊",
        "",
        f"{len(styles)} 种画面风格，{with_frame} 种附代表帧，按大类排列。代表帧有三种来源：**示意**＝生图示意板，"
        "**参考片截帧**＝从参考视频截的帧，**真帧**＝实际成片。做片时序幕会从不同大类各推荐一个，你点中哪个就用哪个；"
        "贴一支喜欢的片子说「学这个风格」，它会进你本机的参考片库。",
        "",
        "> 这一页由 `tools/build_gallery.py` 从各风格的 `style.json` 生成，不要手改。"
        "本机完整画廊（含参考片）：`python skills/xumu/scripts/style_tools.py gallery html`。",
        "",
        "**大类：** " + " · ".join(f"[{html.escape(f)}（{len(v)}）](#{anchor(f)})" for f, v in sorted(families.items())),
        "",
    ]
    for fam in sorted(families):
        lines += [f"## {fam}", "", "<table>"]
        group = families[fam]
        for i in range(0, len(group), COLS):
            lines.append("<tr>")
            for s in group[i:i + COLS]:
                rel = frame_rel(s)
                img = (f'<img src="../{rel}" width="200" alt="{html.escape(s["key"])}">' if rel
                       else "<sub>暂无代表帧</sub>")
                kind = KIND.get((s.get("gallery") or {}).get("frame_kind", ""), "")
                meta = " · ".join(x for x in (html.escape(s.get("name", "")), kind) if x)
                link = sample_link(s)
                if link:
                    meta += f' · <a href="{html.escape(link)}">样片</a>'
                fits = html.escape(s.get("fits", ""))
                lines.append(f'<td width="25%" valign="top">{img}<br><b><code>{html.escape(s["key"])}</code></b><br>'
                             f"{meta}<br><sub>{fits}</sub></td>")
            lines.append("</tr>")
        lines += ["</table>", ""]
    return "\n".join(lines)


def pick_preview(styles: list[dict]) -> list[dict]:
    """Round-robin across families so the strip shows range, not 24 frames of one family.

    Only our own frames go on the README strip: generated concept boards, frames from our own films, and the
    open-source Opuscar pack. Frames cut from other people's reference videos stay on the gallery page only.
    """
    families: dict[str, list[dict]] = {}
    for s in styles:
        kind = (s.get("gallery") or {}).get("frame_kind", "")
        own = kind in ("concept", "render") or s["key"].startswith("opuscar-")
        if frame_rel(s) and own:
            families.setdefault(s.get("family") or "", []).append(s)
    queues = [families[f] for f in sorted(families)]
    picked, n = [], PREVIEW_COLS * PREVIEW_ROWS
    i = 0
    while len(picked) < n and any(queues):
        q = queues[i % len(queues)]
        if q:
            # spread picks through each family instead of always taking its first entries
            picked.append(q.pop(len(q) // 2))
        i += 1
    return picked


def build_preview(styles: list[dict]) -> bytes:
    from PIL import Image, ImageOps

    w = PREVIEW_COLS * TILE_W + (PREVIEW_COLS + 1) * GAP
    h = PREVIEW_ROWS * TILE_H + (PREVIEW_ROWS + 1) * GAP
    sheet = Image.new("RGB", (w, h), (17, 17, 17))
    for idx, s in enumerate(pick_preview(styles)):
        r, c = divmod(idx, PREVIEW_COLS)
        with Image.open(ROOT / frame_rel(s)) as im:
            tile = ImageOps.fit(im.convert("RGB"), (TILE_W, TILE_H), Image.LANCZOS)
        sheet.paste(tile, (GAP + c * (TILE_W + GAP), GAP + r * (TILE_H + GAP)))
    buf = io.BytesIO()
    sheet.save(buf, "JPEG", quality=82, optimize=True)
    return buf.getvalue()


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--check", action="store_true", help="fail if docs/GALLERY.md is out of date (preview not compared)")
    args = p.parse_args(argv)
    styles = load_styles()
    md = build_markdown(styles)
    if args.check:
        current = OUT_MD.read_text(encoding="utf-8") if OUT_MD.exists() else ""
        if current != md:
            print("docs/GALLERY.md is stale: run tools/build_gallery.py")
            return 1
        print(f"gallery up to date: {len(styles)} styles")
        return 0
    DOCS.mkdir(exist_ok=True)
    OUT_MD.write_text(md, encoding="utf-8", newline="\n")
    OUT_PREVIEW.write_bytes(build_preview(styles))
    print(f"wrote {OUT_MD.relative_to(ROOT)} ({len(styles)} styles) and {OUT_PREVIEW.relative_to(ROOT)}"
          f" ({OUT_PREVIEW.stat().st_size // 1024} KB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
