#!/usr/bin/env python3
"""生成发布包：带 manifest.json 的完整安装包，和只含 skill 的小包。

    python3 tools/build_release.py            # 写到 dist/
    python3 tools/build_release.py --out /别的目录

完整包给安装器用（install.py 会逐个文件核对 manifest）。skill 小包给只用聊天的平台上传。
只打包 git 已跟踪的文件，所以私人数据、虚拟环境和官方原页图片不会进包。有未提交的改动时拒绝打包。
"""
import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SKIP_TOP = {"tests", "tools", ".gitignore", ".github"}
SKILL_TOP = {"SKILL.md", "references", "templates", "scripts", "assets", "LICENSE.txt"}


def version():
    return re.search(r"^VERSION = '([^']+)'", (ROOT / "install.py").read_text(encoding="utf-8"), re.M).group(1)


def tracked():
    out = subprocess.run(["git", "-C", str(ROOT), "ls-files", "-z"], check=True, capture_output=True).stdout
    return sorted(p for p in out.decode("utf-8").split("\0") if p)


def write_zip(target, folder):
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                info = zipfile.ZipInfo(str(Path(folder.name) / path.relative_to(folder)).replace("\\", "/"),
                                       date_time=(2026, 1, 1, 0, 0, 0))
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = (0o755 if path.suffix in (".command", ".py") else 0o644) << 16
                z.writestr(info, path.read_bytes())


def build(out):
    if subprocess.run(["git", "-C", str(ROOT), "status", "--porcelain"], check=True, capture_output=True).stdout.strip():
        raise SystemExit("有未提交的改动，先提交再打包。")
    ver, files = version(), tracked()
    full, skill = out / f"eju-study-coach-{ver}", out / "eju-study-coach"
    for folder in (full, skill):
        if folder.exists():
            shutil.rmtree(folder)
    rows = {}
    for name in files:
        top = name.split("/")[0]
        source = ROOT / name
        if top not in SKIP_TOP:
            dest = full / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
            data = source.read_bytes()
            rows[name] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        if top in SKILL_TOP:
            dest = skill / name
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, dest)
    (full / "manifest.json").write_text(json.dumps(
        {"format": "eju-release-manifest", "version": ver, "files": rows}, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8")
    archives = [out / f"eju-study-coach-{ver}.zip", out / f"eju-study-coach-skill-{ver}.zip"]
    write_zip(archives[0], full)
    write_zip(archives[1], skill)
    sums = {a.name: hashlib.sha256(a.read_bytes()).hexdigest() for a in archives}
    (out / "SHA256SUMS.txt").write_text("".join(f"{h}  {n}\n" for n, h in sums.items()), encoding="utf-8")
    return {"version": ver, "full_dir": str(full), "files": len(rows), "archives": sums}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="生成发布包")
    ap.add_argument("--out", type=Path, default=ROOT / "dist")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    print(json.dumps(build(a.out.resolve()), ensure_ascii=False, indent=1))
