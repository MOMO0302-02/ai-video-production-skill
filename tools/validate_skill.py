#!/usr/bin/env python3
"""Zero-dependency validator for the ai-video-production skill repository.

Checks:
1. SKILL.md YAML frontmatter compliance (stdlib parser, no pyyaml needed) & line budget.
2. Markdown relative link integrity across all files in skill/ai-video-production/.
3. Strict JSON syntax validation across templates and evals/evals.json.
4. Pre-execution template hygiene (unverified booleans/statuses stay false/PENDING).
5. provider_config.template.json referential integrity (zero dangling provider prefixes).
6. Prompt hygiene inside templates (zero banned fake-light/deformation stems).
7. Business-leakage and plaintext-secret scan across skill/ai-video-production/.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ALLOWED_FRONTMATTER_KEYS = {
    "name",
    "description",
    "license",
    "allowed-tools",
    "metadata",
    "compatibility",
}

GENERIC_SECRET_AND_PATH_PATTERN = re.compile(
    r"(sk-[A-Za-z0-9]{20,}|AIza[0-9A-Za-z_-]{20,}|ghp_[A-Za-z0-9]{20,}|AKIA[0-9A-Z]{16}|[A-Za-z]:\\(?:Users|Workspace|Toolbox|Infra|Desktop|Documents)\\)",
    re.IGNORECASE,
)


def load_local_blocklist(repo_root: Path) -> re.Pattern[str] | None:
    """Optionally load private business terms from gitignored .local-blocklist.txt (one term per line)."""
    bl_path = repo_root / ".local-blocklist.txt"
    if not bl_path.exists():
        return None
    terms = [
        line.strip()
        for line in bl_path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if not terms:
        return None
    return re.compile("(" + "|".join(re.escape(t) for t in terms) + ")", re.IGNORECASE)

BANNED_PROMPT_STEMS = [
    "warm golden",
    "studio fill light",
    "fairy-light",
    "cozy warm glow",
    "porcelain skin",
    "unbranded",
    "morph",
    "fast zoom",
]


def parse_simple_frontmatter(text: str) -> dict[str, str]:
    """Parse standard SKILL.md YAML frontmatter using stdlib only."""
    match = re.match(r"^---\r?\n(.*?)\r?\n---", text, re.DOTALL)
    if not match:
        raise ValueError("Missing or malformed YAML frontmatter delimiters (--- ... ---).")

    lines = match.group(1).splitlines()
    data: dict[str, str] = {}
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip() or line.lstrip().startswith("#"):
            i += 1
            continue
        kv = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not kv:
            raise ValueError(f"Unrecognized frontmatter line: {line!r}")
        key, val = kv.group(1), kv.group(2).strip()
        if val in (">-", ">", "|-", "|"):
            fold = val.startswith(">")
            block: list[str] = []
            i += 1
            while i < len(lines) and (lines[i].startswith("  ") or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            data[key] = (" ".join(b for b in block if b) if fold else "\n".join(block)).strip()
            continue
        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        data[key] = val
        i += 1
    return data


def validate_repo(repo_root: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    skill_dir = repo_root / "skill" / "ai-video-production"
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        return [f"Missing SKILL.md at {skill_md}"], warnings

    # 1. Frontmatter & line count
    raw = skill_md.read_text(encoding="utf-8")
    lines = raw.splitlines()
    if len(lines) > 500:
        errors.append(f"SKILL.md exceeds hard 500-line limit ({len(lines)} lines).")
    elif len(lines) > 220:
        warnings.append(f"SKILL.md is {len(lines)} lines (recommended <= 200 for lean progressive disclosure).")

    try:
        fm = parse_simple_frontmatter(raw)
    except ValueError as exc:
        errors.append(f"SKILL.md frontmatter error: {exc}")
        fm = {}

    unexpected = set(fm.keys()) - ALLOWED_FRONTMATTER_KEYS
    if unexpected:
        errors.append(f"Unexpected frontmatter keys: {sorted(unexpected)}")

    name = fm.get("name", "").strip()
    if not name:
        errors.append("Missing required frontmatter field: 'name'.")
    elif not re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", name) or len(name) > 64:
        errors.append(f"Invalid skill name '{name}' (must be kebab-case <= 64 chars).")
    elif name != skill_dir.name:
        errors.append(f"Skill name '{name}' does not match directory name '{skill_dir.name}'.")

    desc = fm.get("description", "").strip()
    if not desc:
        errors.append("Missing required frontmatter field: 'description'.")
    else:
        if "<" in desc or ">" in desc:
            errors.append("Frontmatter 'description' must not contain '<' or '>'.")
        if len(desc) > 1024:
            errors.append(f"Frontmatter 'description' too long ({len(desc)} > 1024 chars).")

    # 2. Relative Markdown link integrity
    link_re = re.compile(r"\[[^\]]+\]\(([^)]+)\)")
    for md_file in sorted(skill_dir.rglob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        for target in link_re.findall(content):
            if target.startswith(("http://", "https://", "mailto:", "#", "file://")):
                continue
            clean_target = target.split("#", 1)[0].strip()
            if not clean_target:
                continue
            resolved = (md_file.parent / clean_target).resolve()
            if not resolved.exists():
                errors.append(f"Broken relative link in {md_file.relative_to(repo_root)}: {target}")

    # 3. Strict JSON syntax validation
    json_files = sorted((skill_dir / "assets").rglob("*.json"))
    evals_json = repo_root / "evals" / "evals.json"
    if evals_json.exists():
        json_files.append(evals_json)

    parsed_templates: dict[str, dict] = {}
    for jf in json_files:
        try:
            obj = json.loads(jf.read_text(encoding="utf-8"))
            parsed_templates[jf.name] = obj
        except json.JSONDecodeError as exc:
            errors.append(f"Invalid JSON in {jf.relative_to(repo_root)}: {exc}")

    # 4. Pre-execution hygiene on templates
    hero = parsed_templates.get("hero_refs.template.json")
    if isinstance(hero, dict):
        for item in hero.get("items", []):
            if str(item.get("live_status", "")).lower().startswith("verified"):
                errors.append("hero_refs.template.json must keep live_status PENDING, not verified.")
            if item.get("watermark_free") is True:
                errors.append("hero_refs.template.json must keep watermark_free=false before verification.")

    sb = parsed_templates.get("storyboard.template.json")
    if isinstance(sb, dict):
        bt = sb.get("benchmark_template", {})
        if isinstance(bt, dict) and bt:
            bt_status = str(bt.get("status", ""))
            if not bt_status.startswith("PENDING"):
                errors.append(
                    f"storyboard.template.json benchmark_template.status must start with 'PENDING', got {bt_status!r}."
                )
            if bt.get("pixel_copy_free_verified") is True:
                errors.append(
                    "storyboard.template.json benchmark_template.pixel_copy_free_verified must default to false before verification."
                )
        for k, v in sb.get("compliance_check", {}).items():
            if not k.startswith("_") and v is True:
                errors.append(f"storyboard.template.json compliance_check.{k} must default to false.")
        # Check prompt hygiene in storyboard template
        prompt_blobs = [kf.get("prompt", "") for kf in sb.get("keyframes", [])] + [
            v.get("prompt", "") + "\n" + v.get("fallback_prompt", "") for v in sb.get("videos", [])
        ]
        joined = "\n".join(prompt_blobs).lower()
        for stem in BANNED_PROMPT_STEMS:
            if stem in joined:
                errors.append(f"storyboard.template.json prompt contains banned stem: '{stem}'.")

    asm = parsed_templates.get("assembly_spec.template.json")
    if isinstance(asm, dict):
        if asm.get("audio_mix", {}).get("whisper_phantom_speech_checked") is True:
            errors.append("assembly_spec.template.json whisper_phantom_speech_checked must default to false.")
        for ov in asm.get("overlays", []):
            if ov.get("style") == "bold_callout_badge":
                if not ov.get("auto_wrap") or ov.get("max_width_px", 9999) > 868:
                    errors.append(
                        f"assembly_spec.template.json overlay '{ov.get('id')}' must set auto_wrap=true and max_width_px<=868."
                    )

    # 5. provider_config.template.json referential integrity
    pc = parsed_templates.get("provider_config.template.json")
    if isinstance(pc, dict):
        declared = set(pc.get("providers", {}).keys())
        for cap, bindings in pc.get("capability_bindings", {}).items():
            for entry in bindings:
                prefix = entry.split(":", 1)[0]
                if prefix not in declared:
                    errors.append(
                        f"provider_config.template.json capability_bindings['{cap}'] references undeclared provider '{prefix}'."
                    )

    # 6. Business leakage, local absolute path & plaintext secret scan across skill/
    local_bl = load_local_blocklist(repo_root)
    for f in sorted(skill_dir.rglob("*")):
        if not f.is_file():
            continue
        text = f.read_text(encoding="utf-8", errors="ignore")
        for m in GENERIC_SECRET_AND_PATH_PATTERN.finditer(text):
            errors.append(
                f"Potential secret or host path '{m.group(0)}' in {f.relative_to(repo_root)}"
            )
        if local_bl is not None:
            for m in local_bl.finditer(text):
                errors.append(
                    f"Blocked private term '{m.group(0)}' in {f.relative_to(repo_root)}"
                )

    # 7. Ensure no evals/ inside distributable skill/
    if (skill_dir / "evals").exists():
        errors.append("Distributable skill/ai-video-production/ must NOT contain an evals/ directory.")

    return errors, warnings


def main() -> int:
    repo_root = Path(__file__).resolve().parent.parent
    errors, warnings = validate_repo(repo_root)

    skill_dir = repo_root / "skill" / "ai-video-production"
    file_count = sum(1 for p in skill_dir.rglob("*") if p.is_file())
    skill_lines = len((skill_dir / "SKILL.md").read_text(encoding="utf-8").splitlines())

    print(f"Skill root : {skill_dir}")
    print(f"SKILL.md   : {skill_lines} lines")
    print(f"Skill files: {file_count} files")

    for w in warnings:
        print(f"[WARN] {w}")

    if errors:
        print("\nVALIDATION FAILED:")
        for e in errors:
            print(f"  [FAIL] {e}")
        return 1

    print("\nVALIDATION PASSED: 0 errors.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
