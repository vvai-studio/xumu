#!/usr/bin/env python3
"""Release helper for 序幕: one version number everywhere, both editions in step.

  python tools/release.py --bump patch|minor|major [--title "一句话"]   # or --version 0.23.0
      rewrites the version in SKILL.md, .claude-plugin/plugin.json, .claude-plugin/marketplace.json, both README
      badges and versions.json (pro + free, same number, today's date), and inserts a CHANGELOG skeleton
  python tools/release.py --tag              # after the PR is merged, on main: git tag v<version> + push (refuses if it exists)
  python tools/release.py --release          # GitHub Release for the tag, notes = this version's CHANGELOG section
  python tools/release.py --free [--free-repo <clone>]
      builds dist/free via tools/build_free.py; with --free-repo, mirrors it into that clone (its .git untouched)
      and prints the commands to commit, tag and release there with the same version

Nothing here pushes to the free repository or runs an update on a user's machine. Every step prints what it did.
"""
from __future__ import annotations

import argparse
from datetime import date
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys

for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        try:
            _stream.reconfigure(encoding="utf-8", errors="replace")
        except (ValueError, OSError):
            pass

ROOT = Path(__file__).resolve().parent.parent
SKILL_MD = ROOT / "skills" / "xumu" / "SKILL.md"
REFCHECK_MD = ROOT / "skills" / "vvai-xumu-refcheck" / "SKILL.md"   # companion skill, same version
VERSION_FILES = [SKILL_MD, REFCHECK_MD, ROOT / ".claude-plugin" / "plugin.json", ROOT / ".claude-plugin" / "marketplace.json",
                 ROOT / "README.md", ROOT / "README.en.md"]
VERSIONS_JSON = ROOT / "versions.json"
CHANGELOG = ROOT / "CHANGELOG.md"


def sh(*cmd: str, check: bool = True, capture: bool = True) -> str:
    r = subprocess.run(cmd, cwd=ROOT, capture_output=capture, text=True, encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        raise SystemExit(f"{' '.join(cmd)}\n{(r.stderr or r.stdout).strip()}")
    return (r.stdout or "").strip()


def read(p: Path) -> tuple[str, bool]:
    raw = p.read_bytes().decode("utf-8")
    return raw.replace("\r\n", "\n"), "\r\n" in raw


def write(p: Path, text: str, crlf: bool) -> None:
    p.write_bytes((text.replace("\n", "\r\n") if crlf else text).encode("utf-8"))


def current_version() -> str:
    m = re.search(r'^\s*version:\s*"([0-9]+\.[0-9]+\.[0-9]+)"', SKILL_MD.read_text(encoding="utf-8"), re.M)
    if not m:
        raise SystemExit("SKILL.md has no metadata version line")
    return m.group(1)


def bump(version: str, part: str) -> str:
    major, minor, patch = (int(x) for x in version.split("."))
    return {"major": f"{major + 1}.0.0", "minor": f"{major}.{minor + 1}.0", "patch": f"{major}.{minor}.{patch + 1}"}[part]


def set_version(old: str, new: str, title: str | None, today: str) -> None:
    for p in VERSION_FILES:
        text, crlf = read(p)
        if p.suffix == ".json":
            n = text.count(f'"version": "{old}"')
            text = text.replace(f'"version": "{old}"', f'"version": "{new}"')
        elif p.name == "SKILL.md":
            n = len(re.findall(rf'^(\s*version:\s*)"{re.escape(old)}"', text, re.M))
            text = re.sub(rf'^(\s*version:\s*)"{re.escape(old)}"', rf'\g<1>"{new}"', text, flags=re.M)
        else:
            n = text.count(f"version-{old}-")
            text = text.replace(f"version-{old}-", f"version-{new}-")
        if n != 1:
            raise SystemExit(f"{p.relative_to(ROOT)}: expected the version {old} exactly once, found {n}")
        write(p, text, crlf)
        print(f"  {p.relative_to(ROOT)}: {old} -> {new}")
    data = json.loads(VERSIONS_JSON.read_text(encoding="utf-8"))
    for name, entry in data.get("editions", {}).items():
        entry["version"], entry["date"] = new, today
    VERSIONS_JSON.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"  versions.json: all editions -> {new} ({today})")
    text, crlf = read(CHANGELOG)
    if f"## v{new} " in text:
        print("  CHANGELOG.md: entry already present")
        return
    head = f"## v{new} — {today} · {title or '（一句话标题）'}\n\nPR 待开\n\n**新增 / 修复**\n- \n\n---\n\n"
    marker = "---\n\n"
    i = text.find(marker)
    if i < 0:
        raise SystemExit("CHANGELOG.md: cannot find the first '---' separator")
    write(CHANGELOG, text[:i + len(marker)] + head + text[i + len(marker):], crlf)
    print(f"  CHANGELOG.md: skeleton for v{new} inserted (fill it in)")


def changelog_section(version: str) -> str:
    text, _ = read(CHANGELOG)
    m = re.search(rf"^## v{re.escape(version)} .*?(?=^## v|\Z)", text, re.M | re.S)
    if not m:
        raise SystemExit(f"CHANGELOG.md has no section for v{version}")
    body = m.group(0).strip()
    return re.sub(r"\n---\s*$", "", body)


def tag(version: str) -> None:
    name = f"v{version}"
    if sh("git", "tag", "-l", name):
        raise SystemExit(f"tag {name} already exists locally: bump the version instead of re-publishing it")
    if sh("git", "ls-remote", "--tags", "origin", name):
        raise SystemExit(f"tag {name} already exists on origin: bump the version instead of re-publishing it")
    if sh("git", "status", "--porcelain"):
        raise SystemExit("working tree is not clean; commit or set aside changes before tagging")
    branch = sh("git", "branch", "--show-current")
    if branch != "main":
        raise SystemExit(f"tag from main after the PR is merged (you are on {branch})")
    sh("git", "tag", "-a", name, "-m", f"序幕 {name}")
    sh("git", "push", "origin", name)
    print(f"  tagged and pushed {name}")


def release(version: str) -> None:
    name = f"v{version}"
    if not sh("git", "ls-remote", "--tags", "origin", name):
        raise SystemExit(f"tag {name} is not on origin yet: run --tag first")
    notes = changelog_section(version)
    title_line = notes.splitlines()[0].lstrip("# ").strip()
    r = subprocess.run(["gh", "release", "create", name, "--title", title_line, "--notes-file", "-"],
                       cwd=ROOT, input=notes, text=True, encoding="utf-8", capture_output=True)
    if r.returncode != 0:
        raise SystemExit(r.stderr.strip())
    print(f"  release created: {r.stdout.strip()}")


def build_free(free_repo: Path | None) -> None:
    out = ROOT / "dist" / "free"
    r = subprocess.run([sys.executable, str(ROOT / "tools" / "build_free.py"), "--out", str(out), "--json"],
                       cwd=ROOT, capture_output=True, text=True, encoding="utf-8")
    try:
        info = json.loads(r.stdout)
    except ValueError:
        raise SystemExit(r.stdout + r.stderr)
    for p in info.get("problems", []):
        print("  !!", p)
    if not info.get("ok"):
        raise SystemExit("free edition build failed")
    print(f"  free edition built: {info['kept']} files, tree {info['tree_sha256'][:12]} -> {out}")
    if not free_repo:
        return
    if not (free_repo / ".git").is_dir():
        raise SystemExit(f"{free_repo} is not a git clone")
    for child in free_repo.iterdir():
        if child.name == ".git":
            continue
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    shutil.copytree(out, free_repo, dirs_exist_ok=True)
    version = current_version()
    print(f"  mirrored into {free_repo}. Next, in that clone:\n"
          f"    git add -A && git commit -m \"v{version}\" && git push\n"
          f"    git tag -a v{version} -m \"序幕免费版 v{version}\" && git push origin v{version}\n"
          f"    gh release create v{version} --title \"v{version}\" --notes \"见 CHANGELOG\"")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--bump", choices=("major", "minor", "patch"))
    g.add_argument("--version")
    ap.add_argument("--title", help="CHANGELOG heading for the new version")
    ap.add_argument("--tag", action="store_true")
    ap.add_argument("--release", action="store_true")
    ap.add_argument("--free", action="store_true")
    ap.add_argument("--free-repo", type=Path)
    a = ap.parse_args(argv)
    cur = current_version()
    if a.bump or a.version:
        new = bump(cur, a.bump) if a.bump else a.version
        if not re.fullmatch(r"\d+\.\d+\.\d+", new):
            raise SystemExit(f"bad version {new}")
        print(f"version {cur} -> {new}")
        set_version(cur, new, a.title, date.today().isoformat())
        cur = new
    if a.tag:
        tag(cur)
    if a.release:
        release(cur)
    if a.free or a.free_repo:
        build_free(a.free_repo)
    if not any((a.bump, a.version, a.tag, a.release, a.free, a.free_repo)):
        print(f"current version {cur}; nothing to do (see --help)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
