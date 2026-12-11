#!/usr/bin/env python3
"""Validate and build clean .zip and .skill release archives for ai-video-production."""

from __future__ import annotations

import argparse
import fnmatch
import hashlib
import shutil
import sys
import zipfile
from pathlib import Path

from validate_skill import validate_repo

EXCLUDE_DIRS = {"__pycache__", "node_modules", ".git"}
EXCLUDE_GLOBS = {"*.pyc", "*.pyo", "*.tmp"}
EXCLUDE_FILES = {".DS_Store", "Thumbs.db"}
ROOT_EXCLUDE_DIRS = {"evals"}


def should_exclude(rel_path: Path) -> bool:
    parts = rel_path.parts
    if any(part in EXCLUDE_DIRS for part in parts):
        return True
    if len(parts) > 1 and parts[1] in ROOT_EXCLUDE_DIRS:
        return True
    if rel_path.name in EXCLUDE_FILES:
        return True
    return any(fnmatch.fnmatch(rel_path.name, pat) for pat in EXCLUDE_GLOBS)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def build_release(repo_root: Path, version: str | None) -> int:
    errors, warnings = validate_repo(repo_root)
    for w in warnings:
        print(f"[WARN] {w}")
    if errors:
        print("Release aborted: validation failed!")
        for e in errors:
            print(f"  [FAIL] {e}")
        return 1

    skill_dir = repo_root / "skill" / "ai-video-production"
    dist_dir = repo_root / "dist"
    dist_dir.mkdir(parents=True, exist_ok=True)

    suffix = f"-v{version.lstrip('v')}" if version else ""
    zip_path = dist_dir / f"ai-video-production{suffix}.zip"
    skill_pkg_path = dist_dir / f"ai-video-production{suffix}.skill"
    latest_zip_path = dist_dir / "ai-video-production.zip"

    files_added: list[str] = []
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for fp in sorted(skill_dir.rglob("*")):
            if not fp.is_file():
                continue
            rel = fp.relative_to(skill_dir.parent)
            if should_exclude(rel):
                print(f"  SKIP: {rel.as_posix()}")
                continue
            zf.write(fp, rel.as_posix())
            files_added.append(rel.as_posix())

    with zipfile.ZipFile(zip_path, "r") as zf:
        bad = zf.testzip()
        if bad is not None:
            print(f"Corrupt zip entry detected: {bad}")
            return 1

    shutil.copy2(zip_path, skill_pkg_path)
    if zip_path != latest_zip_path:
        shutil.copy2(zip_path, latest_zip_path)

    print(f"Packaged {len(files_added)} files:")
    for item in files_added:
        print(f"  + {item}")

    print("\nRelease artifacts verified:")
    for out in (zip_path, skill_pkg_path, latest_zip_path):
        print(f"  {out.name:38s} {out.stat().st_size:7d} B  sha256={sha256_file(out)[:16]}...")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Build distributable .zip and .skill packages.")
    parser.add_argument("--version", "-v", default=None, help="Release version tag, e.g. 1.2.0")
    args = parser.parse_args()
    repo_root = Path(__file__).resolve().parent.parent
    return build_release(repo_root, args.version)


if __name__ == "__main__":
    sys.exit(main())
