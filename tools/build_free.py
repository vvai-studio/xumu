#!/usr/bin/env python3
"""Generate the free edition of 序幕 from this (complete) repository, per free-edition.json.

  python tools/build_free.py                 # writes dist/free/ (cleaned first) and prints a summary
  python tools/build_free.py --out <dir>     # elsewhere, e.g. a clone of the public free repository
  python tools/build_free.py --check         # build into a temp dir only: validate the manifest, write nothing to --out
  python tools/build_free.py --json

Rules: files matching `exclude` are dropped; every `replace` old-string must occur exactly once in its file; SKILL.md
gets `edition: <edition>` under metadata; afterwards every relative Markdown link in the free skill must resolve
inside the free tree (no link may point at an excluded file). Any violation fails the build. Output is deterministic:
same input, same files, same tree digest.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "free-edition.json"
LINK_RE = re.compile(r"\]\(([^)\s]+)\)")
FENCE_RE = re.compile(r"```.*?```", re.DOTALL)


def tracked_files(root: Path) -> list[str]:
    out = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True).stdout
    return [p for p in out.decode("utf-8").split("\0") if p]


def excluded(path: str, patterns: list[str]) -> bool:
    for pat in patterns:
        if fnmatch.fnmatchcase(path, pat):
            return True
        if pat.endswith("/**") and path.startswith(pat[:-2]):    # "dir/**" also matches "dir/file"
            return True
    return False


def apply_replacements(text: str, pairs: list[list[str]], rel: str, problems: list[str]) -> str:
    for old, new in pairs:
        n = text.count(old)
        if n != 1:
            problems.append(f"{rel}: replacement must match exactly once, found {n}: {old[:60]!r}")
            continue
        text = text.replace(old, new)
    return text


def set_edition(text: str, edition: str, problems: list[str]) -> str:
    if re.search(r"^\s*edition:", text, re.M):
        problems.append("SKILL.md already declares an edition")
        return text
    m = re.search(r'^(\s*)version:\s*"[^"\n]+"\r?$', text, re.M)
    if not m:
        problems.append("SKILL.md: no metadata version line to anchor the edition on")
        return text
    eol = "\r\n" if m.group(0).endswith("\r") else "\n"
    return text[:m.end()] + f"{eol}{m.group(1)}edition: {edition}" + text[m.end():]


def check_links(out: Path, skill_rel: str, problems: list[str]) -> int:
    skill = out / skill_rel
    checked = 0
    for md in [skill / "SKILL.md", *sorted((skill / "agents").glob("*.md")), *sorted((skill / "references").glob("*.md"))]:
        if not md.is_file():
            continue
        body = FENCE_RE.sub("", md.read_text(encoding="utf-8"))
        for target in LINK_RE.findall(body):
            if re.match(r"^[a-z][a-z0-9+.-]*:", target) or target.startswith("#") or target.startswith("//"):
                continue
            file_part = target.partition("#")[0]
            if not file_part:
                continue
            checked += 1
            resolved = (md.parent / file_part).resolve()
            try:
                resolved.relative_to(out.resolve())
            except ValueError:
                problems.append(f"{md.relative_to(out)}: link leaves the free tree: {target}")
                continue
            if not resolved.exists():
                problems.append(f"{md.relative_to(out)}: link to a file that is not in the free edition: {target}")
    return checked


def build(out: Path, manifest: dict, root: Path = ROOT) -> dict:
    problems: list[str] = []
    exclude = list(manifest.get("exclude", []))
    replace = manifest.get("replace", {})
    edition = manifest.get("edition", "free")
    skill_rel = manifest.get("skill", "skills/xumu")
    files = tracked_files(root)
    kept = [f for f in files if not excluded(f, exclude)]
    dropped = [f for f in files if f not in kept]
    unknown = [rel for rel in replace if rel not in kept]
    for rel in unknown:
        problems.append(f"replace target is not a kept file: {rel}")
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    digest = hashlib.sha256()
    for rel in kept:
        data = (root / rel).read_bytes()
        if rel in replace or rel == f"{skill_rel}/SKILL.md":
            text = data.decode("utf-8")
            if rel in replace:
                text = apply_replacements(text, replace[rel], rel, problems)
            if rel == f"{skill_rel}/SKILL.md":
                text = set_edition(text, edition, problems)
            data = text.encode("utf-8")
        dest = out / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        digest.update(rel.encode("utf-8") + b"\0" + hashlib.sha256(data).digest())
    checked = check_links(out, skill_rel, problems)
    return {"ok": not problems, "out": str(out), "kept": len(kept), "dropped": dropped, "links_checked": checked,
            "tree_sha256": digest.hexdigest(), "problems": problems, "edition": edition}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", type=Path, default=ROOT / "dist" / "free")
    ap.add_argument("--manifest", type=Path, default=MANIFEST)
    ap.add_argument("--check", action="store_true", help="validate only, write nothing to --out")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    manifest = json.loads(a.manifest.read_text(encoding="utf-8"))
    if a.check:
        with tempfile.TemporaryDirectory() as tmp:
            r = build(Path(tmp) / "free", manifest)
            r["out"] = "(check only, nothing written)"
    else:
        r = build(a.out, manifest)
    if a.json:
        print(json.dumps(r, ensure_ascii=False, indent=2))
    else:
        print(f"free edition: {r['kept']} files kept, {len(r['dropped'])} dropped, {r['links_checked']} links checked, "
              f"tree {r['tree_sha256'][:12]} -> {r['out']}")
        for p in r["problems"]:
            print("  !!", p)
    return 0 if r["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
