#!/usr/bin/env python3
"""Run full unified validation and all strict regression suites for ai-video-production."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent


def main() -> int:
    strict_args = ["--strict"] if "--strict" in sys.argv[1:] else []
    steps = [
        ("validate_skill", [sys.executable, "-B", "-X", "utf8", "tools/validate_skill.py"]),
        ("test_postprod", [sys.executable, "-B", "-X", "utf8", "tools/test_postprod.py", *strict_args]),
        ("test_image_qa", [sys.executable, "-B", "-X", "utf8", "tools/test_image_qa.py", *strict_args]),
        ("test_bgm_skill", [sys.executable, "-B", "-X", "utf8", "tools/test_bgm_skill.py", *strict_args]),
    ]
    for name, cmd in steps:
        print(f"\n========== [{name}] ==========", flush=True)
        proc = subprocess.run(cmd, cwd=str(REPO_ROOT))
        if proc.returncode != 0:
            print(f"FAILED: {name} exited with code {proc.returncode}", file=sys.stderr)
            return proc.returncode
    print("\nALL AI-VIDEO-PRODUCTION VALIDATION & STRICT SUITES PASSED.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
