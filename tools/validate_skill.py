#!/usr/bin/env python3
"""Zero-dependency unified validator for the ai-video-production skill repository (video + static image + BGM).

Checks:
1. SKILL.md YAML frontmatter compliance (stdlib parser) & line/char lean budget.
2. Markdown relative link integrity (stripped of fenced code blocks, symlink/escape/file:// safe).
3. Strict JSON syntax (no duplicate keys, no NaN/Infinity) & evals/evals.json integrity.
4. Strict template contracts (hero_refs, storyboard, assembly_spec via postprod_kit SSOT, provider_config):
   required blocks, strict booleans, arithmetic, internal keyframe refs/star hops,
   word-boundary banned prompt stems, and matched-template cross-file consistency.
5. Business-leakage, host-path (Windows/Unix raw & JSON strings), and masked plaintext-secret scan across skill/.
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_NAME = "ai-video-production"
KIT_PATH = REPO_ROOT / "skill" / SKILL_NAME / "scripts" / "postprod_kit.py"
IMAGE_KIT_PATH = REPO_ROOT / "skill" / SKILL_NAME / "scripts" / "image_qa_kit.py"
BGM_KIT_PATH = REPO_ROOT / "skill" / SKILL_NAME / "scripts" / "bgm_kit.py"


def _load_postprod_kit(kit_path: Path = KIT_PATH, *, module_name: str = "postprod_kit") -> Any:
    prev_flag = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(module_name, kit_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Unable to load postprod_kit from {kit_path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = prev_flag


def _load_target_postprod_kit(repo_root: Path, errors: list[str]) -> Any | None:
    if repo_root.resolve() == REPO_ROOT.resolve():
        return postprod_kit
    target_kit = repo_root / "skill" / SKILL_NAME / "scripts" / "postprod_kit.py"
    if not target_kit.is_file():
        errors.append("Missing required target script: skill/ai-video-production/scripts/postprod_kit.py.")
        return None
    mod_id = hashlib.sha256(str(target_kit.resolve()).encode("utf-8")).hexdigest()[:12]
    try:
        return _load_postprod_kit(target_kit, module_name=f"_target_postprod_kit_{mod_id}")
    except Exception as exc:
        errors.append(f"Failed to load target skill/ai-video-production/scripts/postprod_kit.py: {exc}")
        return None


postprod_kit = _load_postprod_kit()

def _load_script_module(script_path: Path, module_name: str) -> Any:
    prev_flag = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location(module_name, script_path)
        if spec is None or spec.loader is None:
            raise ImportError(f"Unable to load module from {script_path}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = prev_flag


def _load_target_image_kit(repo_root: Path, errors: list[str]) -> Any | None:
    if repo_root.resolve() == REPO_ROOT.resolve():
        return image_qa_kit
    target = repo_root / "skill" / SKILL_NAME / "scripts" / "image_qa_kit.py"
    if not target.is_file():
        errors.append(f"Missing required target script: skill/{SKILL_NAME}/scripts/image_qa_kit.py.")
        return None
    mod_id = hashlib.sha256(str(target.resolve()).encode("utf-8")).hexdigest()[:12]
    try:
        return _load_script_module(target, f"_target_image_qa_kit_{mod_id}")
    except Exception as exc:
        errors.append(f"Failed to load target skill/{SKILL_NAME}/scripts/image_qa_kit.py: {exc}")
        return None


def _load_bgm_kit(repo_root: Path = REPO_ROOT) -> Any:
    target = repo_root / "skill" / SKILL_NAME / "scripts" / "bgm_kit.py"
    if not target.is_file():
        raise FileNotFoundError(f"Missing required target script: skill/{SKILL_NAME}/scripts/bgm_kit.py.")
    mod_id = hashlib.sha256(str(target.resolve()).encode("utf-8")).hexdigest()[:16]
    return _load_script_module(target, f"_target_bgm_kit_{mod_id}")


def _load_target_bgm_kit(repo_root: Path, errors: list[str]) -> Any | None:
    if repo_root.resolve() == REPO_ROOT.resolve():
        return bgm_kit
    try:
        return _load_bgm_kit(repo_root)
    except FileNotFoundError as exc:
        errors.append(str(exc))
        return None
    except Exception as exc:
        errors.append(f"Failed to load target skill/{SKILL_NAME}/scripts/bgm_kit.py: {exc}")
        return None


image_qa_kit = _load_script_module(IMAGE_KIT_PATH, "image_qa_kit")
bgm_kit = _load_script_module(BGM_KIT_PATH, "bgm_kit")


ALLOWED_FRONTMATTER_KEYS = {
    "name",
    "description",
    "license",
    "allowed-tools",
    "metadata",
    "compatibility",
}

SECRET_PATTERN = re.compile(
    r"(?:"
    r"sk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}"
    r"|sk_[A-Za-z0-9]{20,}"
    r"|gh[pousr]_[A-Za-z0-9]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}"
    r"|AIza[0-9A-Za-z_-]{20,}"
    r"|AKIA[0-9A-Z]{16}"
    r"|-----BEGIN (?:[A-Z ]+ )?PRIVATE KEY-----"
    r")"
)
HOST_PATH_PATTERN = re.compile(
    r"(?:"
    r"[A-Za-z]:[\\/](?:Users|Workspace|Toolbox|Infra|Desktop|Documents|Windows|Program Files)[\\/]"
    r"|(?<![A-Za-z0-9_:/])/(?:Users|home)/[A-Za-z0-9._-]+/"
    r")",
    re.IGNORECASE,
)

FENCED_CODE_BLOCK_RE = re.compile(r"```.*?```", re.DOTALL)
DESC_EXCLUSION_RE = re.compile(r"(?:do\s+not\s+use|exclude|not\s+for|不适用|严禁用于)", re.IGNORECASE)
VALID_TRIGGER_CATEGORIES = {"positive", "negative", "cross_boundary", "regression"}
CANONICAL_TRIGGER_ROUTES = {
    "ai-video-production",
    "private-ops",
}
LEGACY_TRIGGER_ROUTE_ALIASES: dict[str, frozenset[str]] = {
    "both": frozenset({"ai-video-production", "private-ops"}),
    "both_private_video": frozenset({"ai-video-production", "private-ops"}),
}
ALLOWED_TRIGGER_CASE_KEYS = frozenset({
    "id",
    "category",
    "prompt",
    "expected_route",
    "capability_ids",
    "anchor_refs",
    "forbidden_routes",
    "must_include_concepts",
    "must_avoid",
})
PUBLIC_CAPABILITY_OWNERS: dict[str, str] = {
    "video.i2v_workhorse": "ai-video-production",
    "video.fl2v_physics": "ai-video-production",
    "video.r2v_multiref": "ai-video-production",
    "video.native_audio_cinema": "ai-video-production",
    "video.sandbox_probe": "ai-video-production",
    "post.local_code": "ai-video-production",
    "postprod_kit.py": "ai-video-production",
    "silent_pdp": "ai-video-production",
    "zero_vo_pure_asmr": "ai-video-production",
    "cinema_sfx_only": "ai-video-production",
    "storyboard.json": "ai-video-production",
    "static_exempt_ranges": "ai-video-production",
    "hard_cut_0f": "ai-video-production",
    "review-sheet": "ai-video-production",
    "native_outline": "ai-video-production",
    "image.realism_reflock": "ai-video-production",
    "image.dense_text": "ai-video-production",
    "image.brand_commercial": "ai-video-production",
    "image_qa_kit.py": "ai-video-production",
    "image_suite.json": "ai-video-production",
    "white_bg_main": "ai-video-production",
    "RGB(255,255,255)": "ai-video-production",
    "PNG-24": "ai-video-production",
    "zoom-crops": "ai-video-production",
    "bgm_kit.py": "ai-video-production",
    "organic_direct_mix": "ai-video-production",
    "organic_trending": "ai-video-production",
    "commercial_cleared": "ai-video-production",
    "reuse_family_id": "ai-video-production",
    "mono_fold_loss_db": "ai-video-production",
    "standby_commercial_track_id": "ai-video-production",
    "audit-catalog": "ai-video-production",
    "detect-hook": "ai-video-production",
    "allocate-batch": "ai-video-production",
    "OFFSET_OUT_OF_RANGE": "ai-video-production",
    "mix-check": "ai-video-production",
    "max_organic_accounts_per_week": "ai-video-production",
    "pair_proof": "ai-video-production",
    "INVALID_LEDGER": "ai-video-production",
    "REQUEST_ID_CONFLICT": "ai-video-production",
}
PUBLIC_CAPABILITY_DOC_ANCHORS: dict[str, tuple[str, ...]] = {
    "zero_vo_pure_asmr": ("ASMR",),
    "cinema_sfx_only": ("Foley",),
    "storyboard.json": ("storyboard",),
    "white_bg_main": ("white_bg", "RGB(255,255,255)"),
}
PUBLIC_SKILL_ANCHOR_ALLOWLIST: dict[str, frozenset[str]] = {
    "ai-video-production": frozenset({
        "SKILL.md",
        "references/archetypes.md",
        "references/capability-routing.md",
        "references/craft-realism-and-physics.md",
        "references/localization-cn-and-global.md",
        "references/model-field-guide.md",
        "references/qa-and-postprod.md",
        "references/workflow-and-gates.md",
        "references/ecom-platform-specs.md",
        "references/qa-and-delivery.md",
        "references/anti-repeat-and-cooldown.md",
        "references/chorus-cut-ducking-and-qa.md",
    }),
}
PUBLIC_CAPABILITY_BRANCHES: dict[str, str] = {
    **{k: "video" for k in (
        "video.i2v_workhorse", "video.fl2v_physics", "video.r2v_multiref", "video.native_audio_cinema",
        "video.sandbox_probe", "post.local_code", "postprod_kit.py", "silent_pdp", "zero_vo_pure_asmr",
        "cinema_sfx_only", "storyboard.json", "static_exempt_ranges", "hard_cut_0f", "review-sheet", "native_outline",
    )},
    **{k: "image" for k in (
        "image.realism_reflock", "image.dense_text", "image.brand_commercial", "image_qa_kit.py",
        "image_suite.json", "white_bg_main", "RGB(255,255,255)", "PNG-24", "zoom-crops",
    )},
    **{k: "bgm" for k in (
        "bgm_kit.py", "organic_direct_mix", "organic_trending", "commercial_cleared", "reuse_family_id",
        "mono_fold_loss_db", "standby_commercial_track_id", "audit-catalog", "detect-hook", "allocate-batch",
        "OFFSET_OUT_OF_RANGE", "mix-check", "max_organic_accounts_per_week", "pair_proof",
        "INVALID_LEDGER", "REQUEST_ID_CONFLICT",
    )},
}
BRANCH_ANCHOR_ALLOWLIST: dict[str, frozenset[str]] = {
    "video": frozenset({
        "SKILL.md",
        "references/archetypes.md",
        "references/capability-routing.md",
        "references/craft-realism-and-physics.md",
        "references/localization-cn-and-global.md",
        "references/model-field-guide.md",
        "references/qa-and-postprod.md",
        "references/workflow-and-gates.md",
    }),
    "image": frozenset({
        "SKILL.md",
        "references/capability-routing.md",
        "references/model-field-guide.md",
        "references/ecom-platform-specs.md",
        "references/qa-and-delivery.md",
    }),
    "bgm": frozenset({
        "SKILL.md",
        "references/anti-repeat-and-cooldown.md",
        "references/chorus-cut-ducking-and-qa.md",
    }),
}
ANCHOR_REF_REL_RE = re.compile(r"^(?:SKILL\.md|references/[a-z0-9][a-z0-9_-]*\.md)$")


def normalize_expected_route(raw: object) -> tuple[frozenset[str] | None, str | None]:
    if isinstance(raw, str):
        if not raw.strip():
            return None, "expected_route string must be non-empty"
        if raw == "none":
            return frozenset(), None
        if raw in LEGACY_TRIGGER_ROUTE_ALIASES:
            return LEGACY_TRIGGER_ROUTE_ALIASES[raw], None
        if raw in CANONICAL_TRIGGER_ROUTES:
            return frozenset({raw}), None
        return None, f"unknown route '{mask_secret(raw)}'"
    if isinstance(raw, list):
        if not raw:
            return None, "expected_route array must be non-empty"
        seen: set[str] = set()
        has_none = False
        for elem in raw:
            if not isinstance(elem, str):
                return None, f"expected_route array contains non-string element {elem!r}"
            if not elem.strip():
                return None, "expected_route array contains empty string"
            if elem == "none":
                if has_none:
                    return None, "expected_route array contains duplicate 'none'"
                has_none = True
                continue
            if elem in LEGACY_TRIGGER_ROUTE_ALIASES:
                return None, f"legacy alias {elem!r} is forbidden inside expected_route array"
            if elem not in CANONICAL_TRIGGER_ROUTES:
                return None, f"unknown route '{mask_secret(elem)}'"
            if elem in seen:
                return None, f"duplicate route {elem!r}"
            seen.add(elem)
        if has_none:
            if seen:
                return None, "expected_route cannot combine 'none' with other routes"
            return frozenset(), None
        return frozenset(seen), None
    return None, f"expected_route must be a string or list of strings (got {type(raw).__name__})"


def format_expected_route(routes: frozenset[str]) -> list[str]:
    return sorted(routes) if routes else ["none"]
_REVIEW_CODENAMES = (
    "ne" + "on",
    "as" + "tra",
    "co" + "dex(?:[-_\\s]?cli)?",
    "gem" + "ini[-_\\s]?4",
    "antig" + "ravity",
)
PROCESS_LEAK_RE = re.compile(
    r"(?<![A-Za-z0-9])(?:" + "|".join(_REVIEW_CODENAMES) + r"|dual[-_\s]?model\s+review)(?![A-Za-z0-9])",
    re.IGNORECASE,
)
_FORBIDDEN_BRAND_TOKENS = ("cl" + "aude", "anthr" + "opic")
FORBIDDEN_BRAND_RE = re.compile(r"\.?(?:" + "|".join(_FORBIDDEN_BRAND_TOKENS) + r")", re.IGNORECASE)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_MD_BADGE_LINK_RE = re.compile(r"\[!\[[^\]]*\]\([^)]*\)\]\([^)]*\)")
_MD_IMAGE_RE = re.compile(r"!\[[^\]]*\]\([^)]*\)")
_PURE_LINK_LINE_RE = re.compile(
    r"^\s*(?:[-*+]\s+)?(?:\[[^\]]+\]\([^)]+\)|https?://\S+)(?:\s*[·|,/]\s*(?:\[[^\]]+\]\([^)]+\)|https?://\S+))*\s*$"
)
_TABLE_SEP_LINE_RE = re.compile(r"^\s*\|?(?:\s*:?-+:?\s*\|)+\s*:?-+:?\s*\|?\s*$")
_GENERIC_SAFETY_BASELINE_RE = re.compile(
    r"(?:plaintext\s+secret|api\s+key|zero[- ]dependency|symlink|commercial\s+authorization|never\s+fabricate|no\s+hardcoded|"
    r"明文密钥|严禁虚构|零外部依赖|符号链接|商业授权)",
    re.IGNORECASE,
)
SOURCING_MODES = {"direct_brand_or_store", "cross_market_same_item", "non_product_exempt"}
MIN_BENCHMARK_VIEWS = 10000
MAX_PROSE_LINE_BYTES = 260
SKILL_MD_MAX_TOKENS = 2000
SKILL_TOTAL_MD_MAX_TOKENS = 28000


def estimate_tokens(text: str) -> int:
    ascii_chars = sum(1 for ch in text if ord(ch) < 128)
    non_ascii_chars = len(text) - ascii_chars
    return (ascii_chars + 3) // 4 + math.ceil(non_ascii_chars * 0.75)


def check_markdown_line_budget(
    md_file: Path,
    repo_root: Path,
    errors: list[str],
    *,
    max_bytes: int = MAX_PROSE_LINE_BYTES,
) -> int:
    """Enforce max_bytes per prose/bullet line (exempting frontmatter, code blocks, tables, bare URLs)."""
    text = md_file.read_text(encoding="utf-8")
    lines = text.splitlines()
    in_fence = False
    in_frontmatter = False
    max_seen = 0
    rel = md_file.relative_to(repo_root)
    for idx, line in enumerate(lines, 1):
        stripped = line.strip()
        if idx == 1 and stripped == "---":
            in_frontmatter = True
            continue
        if in_frontmatter:
            if stripped == "---":
                in_frontmatter = False
            continue
        if stripped.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if stripped.startswith("|") or stripped.startswith(("http://", "https://")):
            continue
        b_len = len(line.encode("utf-8"))
        if b_len > max_seen:
            max_seen = b_len
        if b_len > max_bytes:
            errors.append(
                f"Prose line exceeds {max_bytes}-byte wall-of-text limit ({b_len}B) in {rel}:{idx}."
            )
    return max_seen


def mask_secret(val: str) -> str:
    if len(val) <= 4:
        return "***"
    if len(val) <= 8:
        return f"{val[:2]}***"
    return f"{val[:4]}***{val[-2:]}"


def is_num(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def is_strict_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _reject_json_constant_local(const: str) -> Any:
    raise ValueError(f"Non-standard JSON constant not allowed: {const}")


def _reject_duplicate_keys_local(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"Duplicate JSON key detected: {k!r}")
        out[k] = v
    return out


def load_json_strict(text: str, *, kit_mod: Any = None) -> Any:
    kit = kit_mod if kit_mod is not None else postprod_kit
    if kit is not None and hasattr(kit, "load_json_strict"):
        return kit.load_json_strict(text)
    return json.loads(
        text,
        object_pairs_hook=_reject_duplicate_keys_local,
        parse_constant=_reject_json_constant_local,
    )


def load_local_blocklist(repo_root: Path) -> re.Pattern[str] | None:
    """Optionally load private business terms from gitignored .local-blocklist.txt."""
    bl_path = repo_root / ".local-blocklist.txt"
    if not bl_path.exists():
        return None
    terms: list[str] = []
    for raw_line in bl_path.read_text(encoding="utf-8").splitlines():
        s = raw_line.strip()
        if not s:
            continue
        if s.startswith(r"\#"):
            term = "#" + s[2:]
            if term:
                terms.append(term)
            continue
        if s == "#" or s.startswith(("# ", "#\t", "##")):
            continue
        terms.append(s)
    if not terms:
        return None
    return re.compile("(" + "|".join(re.escape(t) for t in terms) + ")", re.IGNORECASE)


def parse_simple_frontmatter(text: str) -> dict[str, Any]:
    """Parse standard SKILL.md YAML frontmatter using stdlib only."""
    match = re.match(r"^---\r?\n(.*?)\r?\n---(?:\r?\n|\Z)", text, re.DOTALL)
    if not match:
        raise ValueError("Missing or malformed YAML frontmatter delimiters (--- ... ---).")

    lines = match.group(1).splitlines()
    data: dict[str, Any] = {}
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
        if key in data:
            raise ValueError(f"Duplicate frontmatter key: {key!r}")

        if val in (">-", ">", "|-", "|"):
            fold = val.startswith(">")
            block: list[str] = []
            i += 1
            while i < len(lines) and (lines[i].startswith(("  ", "\t")) or not lines[i].strip()):
                block.append(lines[i].strip())
                i += 1
            data[key] = (" ".join(b for b in block if b) if fold else "\n".join(block)).strip()
            continue

        if val == "":
            # Support single-level nested mapping (e.g., metadata:)
            nested: dict[str, str] = {}
            i += 1
            while i < len(lines):
                nxt = lines[i]
                if not nxt.strip() or nxt.lstrip().startswith("#"):
                    i += 1
                    continue
                if not nxt.startswith(("  ", "\t")):
                    break
                nkv = re.match(r"^[ \t]+([A-Za-z0-9_.-]+):\s*(.*)$", nxt)
                if not nkv:
                    raise ValueError(f"Unrecognized nested frontmatter line under {key!r}: {nxt!r}")
                nk, nv = nkv.group(1), nkv.group(2).strip()
                if (nv.startswith('"') and nv.endswith('"')) or (nv.startswith("'") and nv.endswith("'")):
                    nv = nv[1:-1]
                nested[nk] = nv
                i += 1
            data[key] = nested if nested else ""
            continue

        if (val.startswith('"') and val.endswith('"')) or (val.startswith("'") and val.endswith("'")):
            val = val[1:-1]
        data[key] = val
        i += 1
    return data


def _validate_evals(evals_obj: object, errors: list[str]) -> None:
    if not isinstance(evals_obj, dict):
        errors.append("evals/evals.json root must be a JSON object.")
        return
    evals_list = evals_obj.get("evals")
    if not isinstance(evals_list, list) or len(evals_list) < 7:
        errors.append("evals/evals.json must contain at least 7 baseline eval scenarios.")
        return
    seen_ids: set[int] = set()
    for idx, entry in enumerate(evals_list):
        if not isinstance(entry, dict):
            errors.append(f"evals/evals.json evals[{idx}] must be an object.")
            continue
        eid = entry.get("id")
        if not is_strict_int(eid):
            errors.append(f"evals/evals.json evals[{idx}].id must be an integer.")
        elif eid in seen_ids:
            errors.append(f"evals/evals.json duplicate id: {eid}.")
        else:
            seen_ids.add(eid)
        for field in ("name", "prompt"):
            if not isinstance(entry.get(field), str) or not entry[field].strip():
                errors.append(f"evals/evals.json evals[{idx}].{field} must be a non-empty string.")
        exps = entry.get("expectations")
        if (
            not isinstance(exps, list)
            or len(exps) < 5
            or not all(isinstance(x, str) and len(x.strip()) >= 15 for x in exps)
        ):
            errors.append(
                f"evals/evals.json evals[{idx}].expectations must contain >= 5 substantive strings (>= 15 chars each)."
            )


def _is_safe_anchor_rel_path(aref: str) -> bool:
    if not isinstance(aref, str) or not aref or aref != aref.strip():
        return False
    if "\\" in aref or ".." in aref or "://" in aref or aref.startswith(("/", "~")):
        return False
    if len(aref) >= 2 and aref[1] == ":":
        return False
    return bool(ANCHOR_REF_REL_RE.fullmatch(aref))


def normalize_trigger_prompt(prompt: str) -> str:
    return re.sub(
        r"(?:(?!(?<=\d)\.(?=\d))[\s，。！？、；：（）()【】\[\]\"'‘’“”\-—.,!?;:/])+",
        "",
        prompt,
    ).casefold()


def trigger_prompt_sha256(prompt: str) -> str:
    return hashlib.sha256(normalize_trigger_prompt(prompt).encode("utf-8")).hexdigest()


def _check_anchor_file_on_disk(sdir: Path, aref: str) -> tuple[bool, str | None, str]:
    root_res = sdir.resolve()
    parts = aref.split("/")
    cur = sdir
    for part in parts:
        cur = cur / part
        if os.path.islink(cur):
            return False, f"symlink anchor forbidden: '{mask_secret(aref)}'", ""
    resolved = cur.resolve()
    if not resolved.is_relative_to(root_res):
        return False, f"anchor escapes skill root: '{mask_secret(aref)}'", ""
    if not resolved.is_file():
        return False, f"anchor file missing on disk: '{mask_secret(aref)}'", ""
    return True, None, resolved.read_text(encoding="utf-8", errors="replace")


def _validate_trigger_suite(
    obj: object,
    errors: list[str],
    *,
    skill_dir: Path | None = None,
    sibling_skill_dirs: list[Path] | None = None,
) -> None:
    if not isinstance(obj, list):
        errors.append("evals/trigger_suite.json root must be a JSON array.")
        return
    if len(obj) < 16:
        errors.append(f"evals/trigger_suite.json must contain at least 16 cases (>= 16, got {len(obj)}).")
    self_skill = SKILL_NAME
    active_skill_dir = skill_dir if skill_dir is not None else (REPO_ROOT / "skill" / self_skill)
    skill_dir_map: dict[str, Path] = {}
    if active_skill_dir.is_dir():
        skill_dir_map[self_skill] = active_skill_dir
    for sib in sibling_skill_dirs or []:
        if (
            sib.is_dir()
            and sib.name in PUBLIC_SKILL_ANCHOR_ALLOWLIST
            and sib.name != self_skill
            and sib.name not in skill_dir_map
        ):
            skill_dir_map[sib.name] = sib

    seen_ids: set[str] = set()
    seen_prompt_digests: dict[str, str] = {}
    seen_categories: set[str] = set()
    negative_count = 0
    positive_avp_count = 0
    for idx, item in enumerate(obj):
        if not isinstance(item, dict):
            errors.append(f"evals/trigger_suite.json [{idx}] must be an object.")
            continue
        extra_keys = sorted(set(item.keys()) - ALLOWED_TRIGGER_CASE_KEYS)
        if extra_keys:
            masked_extra = [mask_secret(k) for k in extra_keys]
            errors.append(f"evals/trigger_suite.json [{idx}] contains unexpected field(s): {masked_extra}.")
        cid = item.get("id")
        if not isinstance(cid, str) or not cid.strip():
            errors.append(f"evals/trigger_suite.json [{idx}].id must be a non-empty string.")
        elif cid in seen_ids:
            errors.append(f"evals/trigger_suite.json duplicate id: {cid}.")
        else:
            seen_ids.add(cid)
        cat = item.get("category")
        if cat not in VALID_TRIGGER_CATEGORIES:
            errors.append(
                f"evals/trigger_suite.json [{idx}].category invalid: {cat!r} "
                f"(expected one of {sorted(VALID_TRIGGER_CATEGORIES)})."
            )
        else:
            seen_categories.add(cat)
            if cat == "negative":
                negative_count += 1
        route = item.get("expected_route")
        norm_routes, route_err = normalize_expected_route(route)
        if route_err is not None or norm_routes is None:
            errors.append(f"evals/trigger_suite.json [{idx}].expected_route invalid: {route_err}.")
        else:
            if cat == "positive" and norm_routes == frozenset({self_skill}):
                positive_avp_count += 1
            elif cat == "negative" and self_skill in norm_routes:
                errors.append(
                    f"evals/trigger_suite.json [{idx}] negative case must not route to '{self_skill}'."
                )

            if "forbidden_routes" in item:
                fr = item.get("forbidden_routes")
                if not isinstance(fr, list) or not all(isinstance(x, str) and x in CANONICAL_TRIGGER_ROUTES for x in fr):
                    errors.append(
                        f"evals/trigger_suite.json [{idx}].forbidden_routes must be a list of canonical routes."
                    )
                else:
                    if len(set(fr)) != len(fr):
                        errors.append(f"evals/trigger_suite.json [{idx}].forbidden_routes contains duplicate route.")
                    overlap = set(fr) & norm_routes
                    if overlap:
                        errors.append(
                            f"evals/trigger_suite.json [{idx}].forbidden_routes overlaps expected_route: {sorted(overlap)}."
                        )

            public_routes = norm_routes - {"private-ops"}
            if not norm_routes:
                raw_caps = item.get("capability_ids")
                if raw_caps is not None and (not isinstance(raw_caps, list) or len(raw_caps) > 0):
                    errors.append(
                        f"evals/trigger_suite.json [{idx}] ['none'] route must not carry non-empty capability_ids."
                    )
                raw_anc = item.get("anchor_refs")
                if raw_anc is not None and (not isinstance(raw_anc, list) or len(raw_anc) > 0):
                    errors.append(
                        f"evals/trigger_suite.json [{idx}] ['none'] route must not carry non-empty anchor_refs."
                    )
                fr_val = item.get("forbidden_routes")
                if not isinstance(fr_val, list) or sorted(fr_val) != sorted(CANONICAL_TRIGGER_ROUTES):
                    errors.append(
                        f"evals/trigger_suite.json [{idx}] ['none'] route must declare forbidden_routes covering all canonical routes."
                    )
            elif not public_routes:
                if "capability_ids" in item:
                    errors.append(
                        f"evals/trigger_suite.json [{idx}] pure private-ops case must not declare capability_ids in public repo."
                    )
                if "anchor_refs" in item:
                    errors.append(
                        f"evals/trigger_suite.json [{idx}] pure private-ops case must not declare anchor_refs in public repo."
                    )
            else:
                raw_caps = item.get("capability_ids")
                valid_caps: list[str] = []
                if not isinstance(raw_caps, list) or not raw_caps:
                    errors.append(
                        f"evals/trigger_suite.json [{idx}].capability_ids must be a non-empty list of public capability IDs."
                    )
                else:
                    seen_caps: set[str] = set()
                    for cap in raw_caps:
                        if not isinstance(cap, str) or not cap.strip() or cap != cap.strip():
                            cap_lbl = f"'{mask_secret(cap)}'" if isinstance(cap, str) else type(cap).__name__
                            errors.append(
                                f"evals/trigger_suite.json [{idx}].capability_ids contains invalid entry {cap_lbl}."
                            )
                            continue
                        if cap in seen_caps:
                            errors.append(
                                f"evals/trigger_suite.json [{idx}].capability_ids contains duplicate entry '{mask_secret(cap)}'."
                            )
                            continue
                        seen_caps.add(cap)
                        owner = PUBLIC_CAPABILITY_OWNERS.get(cap)
                        if owner is None:
                            errors.append(
                                f"evals/trigger_suite.json [{idx}].capability_ids contains non-allowlisted or private capability '{mask_secret(cap)}'."
                            )
                            continue
                        if owner not in public_routes:
                            errors.append(
                                f"evals/trigger_suite.json [{idx}].capability_ids entry '{mask_secret(cap)}' owned by {owner!r} is not in expected_route."
                            )
                            continue
                        valid_caps.append(cap)

                raw_anc = item.get("anchor_refs")
                valid_anc_by_route: dict[str, list[tuple[str, str | None]]] = {r: [] for r in public_routes}
                if not isinstance(raw_anc, list) or not raw_anc:
                    errors.append(
                        f"evals/trigger_suite.json [{idx}].anchor_refs must be a non-empty list of relative SKILL.md/references/*.md paths."
                    )
                else:
                    seen_anc: set[str] = set()
                    for aref in raw_anc:
                        if not isinstance(aref, str) or not _is_safe_anchor_rel_path(aref):
                            aref_lbl = f"'{mask_secret(aref)}'" if isinstance(aref, str) else type(aref).__name__
                            errors.append(
                                f"evals/trigger_suite.json [{idx}].anchor_refs contains invalid or unsafe path {aref_lbl}."
                            )
                            continue
                        if aref in seen_anc:
                            errors.append(
                                f"evals/trigger_suite.json [{idx}].anchor_refs contains duplicate path '{mask_secret(aref)}'."
                            )
                            continue
                        seen_anc.add(aref)
                        matched_routes = [
                            r for r in sorted(public_routes)
                            if aref in PUBLIC_SKILL_ANCHOR_ALLOWLIST.get(r, frozenset())
                        ]
                        if not matched_routes:
                            errors.append(
                                f"evals/trigger_suite.json [{idx}].anchor_refs path '{mask_secret(aref)}' is not an allowlisted anchor for {sorted(public_routes)}."
                            )
                            continue
                        for r in matched_routes:
                            sdir = skill_dir_map.get(r)
                            if sdir is not None:
                                ok_disk, disk_err, content = _check_anchor_file_on_disk(sdir, aref)
                                if not ok_disk:
                                    errors.append(f"evals/trigger_suite.json [{idx}].anchor_refs {disk_err} ({r}).")
                                else:
                                    valid_anc_by_route[r].append((aref, content))
                            else:
                                valid_anc_by_route[r].append((aref, None))

                for cap in valid_caps:
                    owner = PUBLIC_CAPABILITY_OWNERS[cap]
                    owner_ancs = valid_anc_by_route.get(owner, [])
                    branch = PUBLIC_CAPABILITY_BRANCHES.get(cap)
                    branch_allow = BRANCH_ANCHOR_ALLOWLIST.get(branch, frozenset()) if branch else frozenset()
                    branch_ancs = [(af, txt) for af, txt in owner_ancs if af in branch_allow] if branch_allow else owner_ancs
                    if not owner_ancs:
                        errors.append(
                            f"evals/trigger_suite.json [{idx}] capability {cap!r} lacks any allowlisted anchor_ref for {owner!r}."
                        )
                    elif not branch_ancs:
                        errors.append(
                            f"evals/trigger_suite.json [{idx}] capability {cap!r} (branch={branch}) lacks matching branch anchor_ref."
                        )
                    elif owner in skill_dir_map:
                        doc_tokens = PUBLIC_CAPABILITY_DOC_ANCHORS.get(cap, (cap,))
                        if not any(
                            txt is not None and any(tok in txt for tok in doc_tokens)
                            for _af, txt in branch_ancs
                        ):
                            errors.append(
                                f"evals/trigger_suite.json [{idx}] capability {cap!r} anchor text not found in declared anchor_refs for {owner!r}."
                            )
        prompt = item.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            errors.append(f"evals/trigger_suite.json [{idx}].prompt must be a non-empty string.")
        else:
            p_digest = trigger_prompt_sha256(prompt)
            prev_cid = seen_prompt_digests.get(p_digest)
            cur_cid = cid if isinstance(cid, str) and cid.strip() else f"[{idx}]"
            if prev_cid is not None:
                errors.append(
                    f"evals/trigger_suite.json duplicate normalized prompt between {prev_cid} and {cur_cid}."
                )
            else:
                seen_prompt_digests[p_digest] = cur_cid
        for list_field in ("must_include_concepts", "must_avoid"):
            val = item.get(list_field)
            if not isinstance(val, list) or not val or not all(isinstance(x, str) and x.strip() for x in val):
                errors.append(f"evals/trigger_suite.json [{idx}].{list_field} must be a non-empty list of non-empty strings.")
    missing_cats = VALID_TRIGGER_CATEGORIES - seen_categories
    if missing_cats:
        errors.append(f"evals/trigger_suite.json missing required categories: {sorted(missing_cats)}.")
    if negative_count < 2:
        errors.append(f"evals/trigger_suite.json must contain at least 2 negative cases (got {negative_count}).")
    if positive_avp_count < 2:
        errors.append(
            f"evals/trigger_suite.json must contain at least 2 positive {self_skill} cases (got {positive_avp_count})."
        )


def _validate_hero(hero: object, errors: list[str], *, mode: str = "template", label: str = "hero_refs.template.json", kit_mod: Any = None) -> None:
    kit = kit_mod if kit_mod is not None else postprod_kit
    if kit is None or not hasattr(kit, "validate_hero_refs"):
        errors.append(f"{label} cannot be validated without target postprod_kit.validate_hero_refs().")
        return
    errors.extend(kit.validate_hero_refs(hero, mode=mode, label=label)["errors"])


def _validate_storyboard(
    sb: object,
    errors: list[str],
    warnings: list[str] | None = None,
    *,
    mode: str = "template",
    label: str = "storyboard.template.json",
    kit_mod: Any = None,
) -> None:
    kit = kit_mod if kit_mod is not None else postprod_kit
    if warnings is None:
        warnings = []
    if kit is None or not hasattr(kit, "validate_storyboard"):
        errors.append(f"{label} cannot be validated without target postprod_kit.validate_storyboard().")
        return
    res = kit.validate_storyboard(sb, mode=mode, label=label)
    errors.extend(res["errors"])
    warnings.extend(res["warnings"])


def _validate_assembly(
    asm: object,
    errors: list[str],
    warnings: list[str],
    label: str = "assembly_spec.template.json",
    *,
    allow_post_exec: bool = False,
    kit_mod: Any = None,
) -> dict[str, Any]:
    """Single-source assembly validator delegating structural, timeline, and overlay copy checks to postprod_kit."""
    kit = kit_mod if kit_mod is not None else postprod_kit
    if kit is None or not hasattr(kit, "analyze_assembly_spec"):
        errors.append(f"{label} cannot be validated without target postprod_kit.analyze_assembly_spec().")
        return {"valid": False, "errors": ["Missing target postprod_kit"], "warnings": []}
    plan = kit.analyze_assembly_spec(asm, allow_post_exec=allow_post_exec)
    for e in plan.get("errors", []):
        errors.append(f"{label} {e}" if not str(e).startswith(label) else str(e))
    for w in plan.get("warnings", []):
        warnings.append(f"{label} {w}" if not str(w).startswith(label) else str(w))
    if hasattr(kit, "validate_assembly_overlay_copy"):
        errors.extend(kit.validate_assembly_overlay_copy(asm, allow_post_exec=allow_post_exec, label=label))
    return plan


def _validate_provider_config(pc: object, errors: list[str], label: str = "provider_config.template.json", *, kit_mod: Any = None) -> None:
    kit = kit_mod if kit_mod is not None else postprod_kit
    if kit is None or not hasattr(kit, "validate_provider_config"):
        errors.append(f"{label} cannot be validated without target postprod_kit.validate_provider_config().")
        return
    errors.extend(kit.validate_provider_config(pc, label=label)["errors"])


def _validate_storyboard_assembly_consistency(
    sb: dict[str, Any],
    asm: dict[str, Any],
    asm_plan: dict[str, Any],
    errors: list[str],
    *,
    kit_mod: Any = None,
) -> None:
    kit = kit_mod if kit_mod is not None else postprod_kit
    if kit is None or not hasattr(kit, "validate_storyboard_assembly_consistency"):
        errors.append("Cannot validate storyboard/assembly consistency without postprod_kit.")
        return
    errors.extend(kit.validate_storyboard_assembly_consistency(sb, asm, asm_plan))


def _validate_matched_template_consistency(
    hero: dict[str, Any],
    sb: dict[str, Any],
    asm: dict[str, Any],
    asm_plan: dict[str, Any],
    pc: dict[str, Any],
    errors: list[str],
    *,
    kit_mod: Any = None,
) -> None:
    kit = kit_mod if kit_mod is not None else postprod_kit
    if kit is None or not hasattr(kit, "validate_matched_bundle_consistency"):
        errors.append("Cannot validate 4-template consistency without postprod_kit.")
        return
    errors.extend(kit.validate_matched_bundle_consistency(hero, sb, asm, asm_plan, pc))


def _strip_preserving_newlines(pattern: re.Pattern[str], text: str) -> str:
    return pattern.sub(lambda m: "\n" * m.group(0).count("\n"), text)


def _normalize_overlap_markdown(text: str) -> str:
    cleaned = FENCED_CODE_BLOCK_RE.sub("", text)
    cleaned = _HTML_COMMENT_RE.sub("", cleaned)
    kept_lines: list[str] = []
    for raw_line in cleaned.splitlines():
        line = _MD_BADGE_LINK_RE.sub("", raw_line)
        line = _MD_IMAGE_RE.sub("", line)
        line = _HTML_TAG_RE.sub(" ", line)
        if not line.strip():
            continue
        if _TABLE_SEP_LINE_RE.match(line) or _PURE_LINK_LINE_RE.match(line):
            continue
        line = re.sub(r"\[([^\]]+)\]\((?:https?://[^)]+|[^)]+\.md(?:#[^)]*)?)\)", r"\1", line)
        kept_lines.append(line)
    return re.sub(r"\s+", " ", " ".join(kept_lines)).strip()


def _normalize_overlap_markdown_with_lines(text: str) -> tuple[str, list[int]]:
    cleaned = _strip_preserving_newlines(FENCED_CODE_BLOCK_RE, text)
    cleaned = _strip_preserving_newlines(_HTML_COMMENT_RE, cleaned)
    parts: list[str] = []
    line_map: list[int] = []
    for line_no, raw_line in enumerate(cleaned.splitlines(), 1):
        line = _MD_BADGE_LINK_RE.sub("", raw_line)
        line = _MD_IMAGE_RE.sub("", line)
        line = _HTML_TAG_RE.sub(" ", line)
        if not line.strip():
            continue
        if _TABLE_SEP_LINE_RE.match(line) or _PURE_LINK_LINE_RE.match(line):
            continue
        line = re.sub(r"\[([^\]]+)\]\((?:https?://[^)]+|[^)]+\.md(?:#[^)]*)?)\)", r"\1", line)
        norm_line = re.sub(r"\s+", " ", line).strip()
        if not norm_line:
            continue
        if parts:
            parts.append(" ")
            line_map.append(line_no)
        parts.append(norm_line)
        line_map.extend([line_no] * len(norm_line))
    return "".join(parts), line_map


def _is_readme_file(path: Path) -> bool:
    return path.name.lower() in ("readme.md", "readme_cn.md")


def _display_overlap_label(path: Path, base_dir: Path, prefix: str) -> str:
    try:
        rel = path.resolve().relative_to(base_dir.resolve()).as_posix()
        return f"{prefix}/{rel}" if prefix else rel
    except ValueError:
        return f"{prefix}/{path.name}" if prefix else path.name


def classify_text_overlap(
    skill_dir: Path,
    sibling_dirs: list[Path],
    *,
    min_chars: int = 80,
) -> tuple[list[str], list[str]]:
    blocking: list[str] = []
    advisory: list[str] = []
    if not skill_dir.exists():
        return blocking, advisory

    target_files: list[Path] = sorted(skill_dir.rglob("*.md"))
    repo_root = skill_dir.parent.parent
    for root_md in ("README.md", "README_CN.md"):
        rm = repo_root / root_md
        if rm.exists():
            target_files.append(rm)

    sibling_windows: dict[str, list[tuple[Path, str, int]]] = {}
    sibling_entries: list[tuple[Path, str]] = []
    seen_sib: set[Path] = set()
    for sdir in sibling_dirs:
        if not sdir.exists() or not sdir.is_dir():
            continue
        is_skill_subdir = sdir.parent.name == "skill"
        sib_root = sdir.parent.parent if is_skill_subdir else sdir
        sib_prefix = sib_root.name if is_skill_subdir else sdir.name
        candidates = list(sorted(sdir.rglob("*.md")))
        if is_skill_subdir:
            for root_md in ("README.md", "README_CN.md"):
                rm = sib_root / root_md
                if rm.exists():
                    candidates.append(rm)
        for sf in candidates:
            rsf = sf.resolve()
            if rsf not in seen_sib:
                seen_sib.add(rsf)
                sibling_entries.append((sf, _display_overlap_label(sf, sib_root, sib_prefix)))

    for sf, sf_label in sibling_entries:
        try:
            stext, slines = _normalize_overlap_markdown_with_lines(sf.read_text(encoding="utf-8"))
        except UnicodeDecodeError as exc:
            blocking.append(f"UTF-8 decode error during overlap check in {sf_label}: {exc}")
            continue
        if len(stext) < min_chars:
            continue
        seen_wins_in_file: set[str] = set()
        for i in range(0, len(stext) - min_chars + 1):
            win = stext[i : i + min_chars]
            if win in seen_wins_in_file:
                continue
            seen_wins_in_file.add(win)
            sibling_windows.setdefault(win, []).append((sf, sf_label, slines[i]))

    pair_best: dict[tuple[str, str], tuple[str, str]] = {}
    for mf in target_files:
        rmf = mf.resolve()
        mf_label = _display_overlap_label(mf, repo_root, "")
        try:
            norm_text, mflines = _normalize_overlap_markdown_with_lines(mf.read_text(encoding="utf-8"))
        except UnicodeDecodeError as exc:
            blocking.append(f"UTF-8 decode error during overlap check in {mf_label}: {exc}")
            continue
        if len(norm_text) < min_chars:
            continue
        for i in range(0, len(norm_text) - min_chars + 1):
            win = norm_text[i : i + min_chars]
            hits = sibling_windows.get(win)
            if not hits:
                continue
            is_safety_baseline = bool(_GENERIC_SAFETY_BASELINE_RE.search(win))
            for hit_sf, sf_label, hit_line in hits:
                rsf = hit_sf.resolve()
                if rmf == rsf:
                    continue
                pair_key = (str(rmf), str(rsf)) if str(rmf) <= str(rsf) else (str(rsf), str(rmf))
                cur_best = pair_best.get(pair_key)
                if cur_best is not None and cur_best[0] == "blocking":
                    continue
                is_advisory = _is_readme_file(mf) or _is_readme_file(hit_sf) or is_safety_baseline
                sev = "advisory" if is_advisory else "blocking"
                if cur_best is not None and sev == "advisory":
                    continue
                win_sig = hashlib.sha256(win.encode("utf-8")).hexdigest()[:12]
                msg = (
                    f"Overlap (>={min_chars} chars) between {mf_label}:L{mflines[i]} "
                    f"and {sf_label}:L{hit_line} (sha256={win_sig}, len={len(win)})"
                )
                pair_best[pair_key] = (sev, msg)

    for _pk, (sev, msg) in sorted(pair_best.items(), key=lambda kv: kv[1][1]):
        if sev == "blocking":
            blocking.append(msg)
        else:
            advisory.append(msg)
    return blocking, advisory


def check_text_overlap(skill_dir: Path, sibling_dirs: list[Path], *, min_chars: int = 80) -> list[str]:
    blocking, advisory = classify_text_overlap(skill_dir, sibling_dirs, min_chars=min_chars)
    return blocking + advisory


def _scan_string_security(
    val: str,
    rel_label: str,
    local_bl: re.Pattern[str] | None,
    errors: list[str],
    *,
    check_secrets_paths_process: bool,
    check_secrets_and_paths: bool | None = None,
    suffix_label: str = "",
) -> None:
    loc = f"{rel_label}{suffix_label}"
    scan_sp = check_secrets_paths_process if check_secrets_and_paths is None else check_secrets_and_paths
    if scan_sp:
        for m in SECRET_PATTERN.finditer(val):
            errors.append(f"Potential plaintext secret '{mask_secret(m.group(0))}' in {loc}")
        for m in HOST_PATH_PATTERN.finditer(val):
            errors.append(f"Potential host path '{mask_secret(m.group(0))}' in {loc}")
    if check_secrets_paths_process:
        for m in PROCESS_LEAK_RE.finditer(val):
            errors.append(f"Forbidden internal review term '{mask_secret(m.group(0))}' in {loc}")
    for m in FORBIDDEN_BRAND_RE.finditer(val):
        errors.append(f"Forbidden agent brand reference '{mask_secret(m.group(0))}' in {loc}")
    if local_bl is not None:
        for m in local_bl.finditer(val):
            errors.append(f"Blocked private term '{mask_secret(m.group(0))}' in {loc}")


def _scan_json_strings_for_paths_and_secrets(
    obj: Any,
    rel_label: str,
    local_bl: re.Pattern[str] | None,
    errors: list[str],
    *,
    check_secrets_paths_process: bool = True,
    check_secrets_and_paths: bool | None = None,
) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            if isinstance(k, str):
                _scan_string_security(
                    k,
                    rel_label,
                    local_bl,
                    errors,
                    check_secrets_paths_process=check_secrets_paths_process,
                    check_secrets_and_paths=check_secrets_and_paths,
                    suffix_label=" (decoded JSON key)",
                )
            _scan_json_strings_for_paths_and_secrets(
                v,
                rel_label,
                local_bl,
                errors,
                check_secrets_paths_process=check_secrets_paths_process,
                check_secrets_and_paths=check_secrets_and_paths,
            )
    elif isinstance(obj, list):
        for v in obj:
            _scan_json_strings_for_paths_and_secrets(
                v,
                rel_label,
                local_bl,
                errors,
                check_secrets_paths_process=check_secrets_paths_process,
                check_secrets_and_paths=check_secrets_and_paths,
            )
    elif isinstance(obj, str):
        _scan_string_security(
            obj,
            rel_label,
            local_bl,
            errors,
            check_secrets_paths_process=check_secrets_paths_process,
            check_secrets_and_paths=check_secrets_and_paths,
            suffix_label=" (decoded JSON string)",
        )



def _validate_image_suite(
    obj: object,
    errors: list[str],
    label: str = "image_suite.template.json",
    *,
    kit_mod: Any = None,
    strict_project: bool = False,
) -> None:
    kit = kit_mod if kit_mod is not None else image_qa_kit
    res = kit.analyze_image_suite(obj, label=label, strict_project=strict_project)
    errors.extend(res["errors"])


def _validate_catalog_template(obj: object, errors: list[str], *, kit_mod: Any = None) -> None:
    kit = kit_mod if kit_mod is not None else bgm_kit
    if not isinstance(obj, dict):
        errors.append("bgm_catalog.template.json root must be an object.")
        return
    anchor_now = None
    tracks = obj.get("tracks")
    if isinstance(tracks, list):
        parsed_ts = []
        for tr in tracks:
            if isinstance(tr, dict) and isinstance(tr.get("collected_at"), str):
                try:
                    parsed_ts.append(kit.parse_tz_timestamp(tr["collected_at"], field_name="collected_at"))
                except Exception:
                    pass
        if parsed_ts:
            anchor_now = max(parsed_ts)
    res = kit.audit_catalog(obj, now=anchor_now, strict=False)
    for err in res.get("errors", []):
        errors.append(f"bgm_catalog.template.json: {err}")


def _validate_allocation_template(obj: object, errors: list[str], *, kit_mod: Any = None) -> None:
    kit = kit_mod if kit_mod is not None else bgm_kit
    if not isinstance(obj, dict):
        errors.append("bgm_allocation.template.json root must be an object.")
        return
    for key in ("schema_version", "cross_account_cooldown_hours", "history_records", "reservations"):
        if key not in obj:
            errors.append(f"bgm_allocation.template.json missing required key: {key!r}.")
    if not isinstance(obj.get("history_records"), list):
        errors.append("bgm_allocation.template.json 'history_records' must be a list.")
    if not isinstance(obj.get("reservations"), list):
        errors.append("bgm_allocation.template.json 'reservations' must be a list.")
    cd = obj.get("cross_account_cooldown_hours")
    if not isinstance(cd, (int, float)) or isinstance(cd, bool) or not math.isfinite(float(cd)) or float(cd) < kit.DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS:
        errors.append(f"bgm_allocation.template.json cross_account_cooldown_hours must be >= {kit.DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS}h (got {cd!r}).")
    if "max_organic_accounts_per_week" in obj and obj["max_organic_accounts_per_week"] is not None:
        mw = obj["max_organic_accounts_per_week"]
        if isinstance(mw, bool) or not isinstance(mw, int) or mw not in kit.ALLOWED_MAX_ORGANIC_ACCOUNTS_PER_WEEK:
            errors.append(f"bgm_allocation.template.json invalid max_organic_accounts_per_week: {mw!r}.")
    for list_key in ("history_records", "reservations"):
        rows = obj.get(list_key)
        if not isinstance(rows, list):
            continue
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                errors.append(f"bgm_allocation.template.json {list_key}[{idx}] must be an object.")
                continue
            status = row.get("status")
            if status is not None and status not in kit.RESERVATION_STATUSES:
                errors.append(f"bgm_allocation.template.json {list_key}[{idx}] invalid status: {status!r}.")
            for req_f in ("account_id", "track_id"):
                if not isinstance(row.get(req_f), str) or not row[req_f].strip():
                    errors.append(f"bgm_allocation.template.json {list_key}[{idx}] missing non-empty {req_f!r}.")


def validate_repo(repo_root: Path, *, check_overlap_dirs: list[Path] | None = None) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    skill_dir = repo_root / "skill" / SKILL_NAME
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        return [f"Missing SKILL.md at {skill_md}"], warnings

    target_kit = _load_target_postprod_kit(repo_root, errors)
    target_image_kit = _load_target_image_kit(repo_root, errors)
    target_bgm_kit = _load_target_bgm_kit(repo_root, errors)

    # 1. Frontmatter, anti-wall line-byte budget & token ceiling
    raw = skill_md.read_text(encoding="utf-8")
    lines = raw.splitlines()
    if len(lines) > 500:
        errors.append(f"SKILL.md exceeds hard 500-line limit ({len(lines)} lines).")
    skill_tokens = estimate_tokens(raw)
    if skill_tokens > SKILL_MD_MAX_TOKENS:
        errors.append(f"SKILL.md exceeds {SKILL_MD_MAX_TOKENS}-token budget (~{skill_tokens} tokens).")
    total_md_tokens = skill_tokens
    check_markdown_line_budget(skill_md, repo_root, errors)
    refs_dir = skill_dir / "references"
    if refs_dir.exists():
        for ref_md in sorted(refs_dir.glob("*.md")):
            total_md_tokens += estimate_tokens(ref_md.read_text(encoding="utf-8"))
            check_markdown_line_budget(ref_md, repo_root, errors)
    assets_dir = skill_dir / "assets"
    if assets_dir.exists():
        for asset_md in sorted(assets_dir.rglob("*.md")):
            check_markdown_line_budget(asset_md, repo_root, errors)
    if total_md_tokens > SKILL_TOTAL_MD_MAX_TOKENS:
        errors.append(
            f"Skill Markdown exceeds {SKILL_TOTAL_MD_MAX_TOKENS}-token total budget (~{total_md_tokens} tokens)."
        )

    try:
        fm = parse_simple_frontmatter(raw)
    except ValueError as exc:
        errors.append(f"SKILL.md frontmatter error: {exc}")
        fm = {}

    unexpected = set(fm.keys()) - ALLOWED_FRONTMATTER_KEYS
    if unexpected:
        errors.append(f"Unexpected frontmatter keys: {sorted(unexpected)}")

    name = str(fm.get("name", "")).strip()
    if not name:
        errors.append("Missing required frontmatter field: 'name'.")
    elif not re.match(r"^[a-z0-9]+(?:-[a-z0-9]+)*$", name) or len(name) > 64:
        errors.append(f"Invalid skill name '{name}' (must be kebab-case <= 64 chars).")
    elif name != skill_dir.name:
        errors.append(f"Skill name '{name}' does not match directory name '{skill_dir.name}'.")

    desc = str(fm.get("description", "")).strip()
    if not desc:
        errors.append("Missing required frontmatter field: 'description'.")
    else:
        if "<" in desc or ">" in desc:
            errors.append("Frontmatter 'description' must not contain '<' or '>'.")
        if len(desc) > 1024:
            errors.append(f"Frontmatter 'description' too long ({len(desc)} > 1024 chars).")
        if not DESC_EXCLUSION_RE.search(desc):
            errors.append(
                "Frontmatter 'description' must include an explicit exclusion boundary "
                "(e.g. 'do not use', 'exclude', 'not for', '不适用', or '严禁用于')."
            )

    # 2. Relative Markdown link integrity (outside fenced code blocks; forbid file:// & traversal escapes)
    link_re = re.compile(r"\[[^\]]+\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
    skill_resolved = skill_dir.resolve()
    for md_file in sorted(skill_dir.rglob("*.md")):
        content_no_code = FENCED_CODE_BLOCK_RE.sub("", md_file.read_text(encoding="utf-8"))
        for target in link_re.findall(content_no_code):
            if target.startswith("file://"):
                errors.append(f"Forbidden file:// link in {md_file.relative_to(repo_root)}: {target}")
                continue
            if target.startswith(("http://", "https://", "mailto:", "#")):
                continue
            clean_target = target.split("#", 1)[0].strip()
            if not clean_target:
                continue
            candidate = md_file.parent / clean_target
            if os.path.islink(candidate):
                errors.append(f"Relative link points to symlink in {md_file.relative_to(repo_root)}: {target}")
                continue
            resolved = candidate.resolve()
            if not resolved.is_relative_to(skill_resolved):
                errors.append(f"Relative link escapes skill root in {md_file.relative_to(repo_root)}: {target}")
                continue
            if not resolved.exists():
                errors.append(f"Broken relative link in {md_file.relative_to(repo_root)}: {target}")

    # 3. Strict JSON syntax & evals/evals.json + evals/trigger_suite.json structure
    json_files = sorted((skill_dir / "assets").rglob("*.json"))
    evals_json = repo_root / "evals" / "evals.json"
    if evals_json.exists():
        json_files.append(evals_json)
    else:
        errors.append("Missing evals/evals.json.")
    trigger_suite_json = repo_root / "evals" / "trigger_suite.json"
    if trigger_suite_json.exists():
        json_files.append(trigger_suite_json)
    else:
        errors.append("Missing evals/trigger_suite.json.")

    parsed_json_by_rel: dict[str, object] = {}
    for jf in json_files:
        rel_key = jf.relative_to(repo_root).as_posix()
        try:
            obj = load_json_strict(jf.read_text(encoding="utf-8"), kit_mod=target_kit)
            parsed_json_by_rel[rel_key] = obj
        except (ValueError, json.JSONDecodeError) as exc:
            errors.append(f"Invalid JSON in {rel_key}: {exc}")

    evals_rel = "evals/evals.json"
    trigger_rel = "evals/trigger_suite.json"
    hero_rel = "skill/ai-video-production/assets/templates/hero_refs.template.json"
    sb_rel = "skill/ai-video-production/assets/templates/storyboard.template.json"
    asm_rel = "skill/ai-video-production/assets/templates/assembly_spec.template.json"
    pc_rel = "skill/ai-video-production/assets/templates/provider_config.template.json"
    img_rel = "skill/ai-video-production/assets/templates/image_suite.template.json"
    bgm_cat_rel = "skill/ai-video-production/assets/templates/bgm_catalog.template.json"
    bgm_alloc_rel = "skill/ai-video-production/assets/templates/bgm_allocation.template.json"

    if evals_rel in parsed_json_by_rel:
        _validate_evals(parsed_json_by_rel[evals_rel], errors)
    if trigger_rel in parsed_json_by_rel:
        _validate_trigger_suite(
            parsed_json_by_rel[trigger_rel],
            errors,
            skill_dir=skill_dir,
            sibling_skill_dirs=check_overlap_dirs,
        )

    # 4. Strict template contracts
    for req_rel, req_name in (
        (hero_rel, "hero_refs.template.json"),
        (sb_rel, "storyboard.template.json"),
        (asm_rel, "assembly_spec.template.json"),
        (pc_rel, "provider_config.template.json"),
        (img_rel, "image_suite.template.json"),
        (bgm_cat_rel, "bgm_catalog.template.json"),
        (bgm_alloc_rel, "bgm_allocation.template.json"),
    ):
        if req_rel not in parsed_json_by_rel:
            errors.append(f"Missing or unparseable required template: {req_name}.")

    if hero_rel in parsed_json_by_rel and target_kit is not None:
        _validate_hero(parsed_json_by_rel[hero_rel], errors, mode="template", kit_mod=target_kit)
    if sb_rel in parsed_json_by_rel and target_kit is not None:
        _validate_storyboard(parsed_json_by_rel[sb_rel], errors, warnings, mode="template", kit_mod=target_kit)
    asm_plan: dict[str, Any] = {}
    if asm_rel in parsed_json_by_rel and target_kit is not None:
        asm_plan = _validate_assembly(parsed_json_by_rel[asm_rel], errors, warnings, kit_mod=target_kit)
    if pc_rel in parsed_json_by_rel and target_kit is not None:
        _validate_provider_config(parsed_json_by_rel[pc_rel], errors, kit_mod=target_kit)
    if img_rel in parsed_json_by_rel and target_image_kit is not None:
        _validate_image_suite(parsed_json_by_rel[img_rel], errors, kit_mod=target_image_kit)
    if bgm_cat_rel in parsed_json_by_rel and target_bgm_kit is not None:
        _validate_catalog_template(parsed_json_by_rel[bgm_cat_rel], errors, kit_mod=target_bgm_kit)
    if bgm_alloc_rel in parsed_json_by_rel and target_bgm_kit is not None:
        _validate_allocation_template(parsed_json_by_rel[bgm_alloc_rel], errors, kit_mod=target_bgm_kit)

    if target_kit is not None and all(
        isinstance(parsed_json_by_rel.get(k), dict) for k in (hero_rel, sb_rel, asm_rel, pc_rel)
    ):
        _validate_matched_template_consistency(
            parsed_json_by_rel[hero_rel],  # type: ignore[arg-type]
            parsed_json_by_rel[sb_rel],  # type: ignore[arg-type]
            parsed_json_by_rel[asm_rel],  # type: ignore[arg-type]
            asm_plan,
            parsed_json_by_rel[pc_rel],  # type: ignore[arg-type]
            errors,
            kit_mod=target_kit,
        )

    # 5. Business leakage, host path & masked secret scan across skill/ and top-level evals/*.json
    local_bl = load_local_blocklist(repo_root)
    scan_targets = sorted(skill_dir.rglob("*"))
    for top_eval in (evals_json, trigger_suite_json):
        if top_eval.exists():
            scan_targets.append(top_eval)
    for f in scan_targets:
        if not f.is_file():
            continue
        if "__pycache__" in f.parts or f.suffix in (".pyc", ".pyo", ".tmp") or f.name in (".DS_Store", "Thumbs.db"):
            continue
        rel_f = f.relative_to(repo_root)
        rel_f_key = rel_f.as_posix()
        try:
            text = f.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            if f.suffix.lower() in (".md", ".json", ".py", ".txt", ".yml", ".yaml"):
                errors.append(f"UTF-8 decode error in protected text file {rel_f_key}: {exc}")
            continue
        _scan_string_security(
            text,
            rel_f_key,
            local_bl,
            errors,
            check_secrets_paths_process=True,
        )
        if f.suffix.lower() == ".json" and rel_f_key not in parsed_json_by_rel:
            try:
                jobj = load_json_strict(text, kit_mod=target_kit)
            except (ValueError, json.JSONDecodeError) as exc:
                errors.append(f"JSON deep-scan parse error in {rel_f_key}: {exc}")
            else:
                _scan_json_strings_for_paths_and_secrets(jobj, rel_f_key, local_bl, errors, check_secrets_paths_process=True)

    # 5b. Scan all remaining publishable repo source files (preserving evals/runs/** historical partition contract)
    scanned_primary = {f.resolve() for f in scan_targets if f.is_file()}
    skip_dirs = {".git", "dist", "__pycache__", "node_modules", ".pytest_cache", ".mypy_cache", ".ruff_cache"}
    skip_names = {".local-blocklist.txt", ".DS_Store", "Thumbs.db"}
    skip_suffixes = {".pyc", ".pyo", ".tmp", ".zip", ".skill", ".png", ".jpg", ".jpeg", ".webp", ".mp4", ".wav", ".mp3"}
    eval_runs_resolved = (repo_root / "evals" / "runs").resolve()
    extra_scan_targets: list[tuple[Path, bool]] = []
    for root_s, dirs_s, files_s in os.walk(repo_root, followlinks=False):
        root_p = Path(root_s)
        dirs_s[:] = sorted(d for d in dirs_s if d not in skip_dirs and not os.path.islink(root_p / d))
        for fname in sorted(files_s):
            ef = root_p / fname
            if os.path.islink(ef) or fname in skip_names or ef.suffix.lower() in skip_suffixes:
                continue
            ef_res = ef.resolve()
            if ef_res in scanned_primary:
                continue
            in_eval_runs = ef_res.is_relative_to(eval_runs_resolved)
            if in_eval_runs:
                if ef.suffix.lower() in (".json", ".md", ".html", ".txt"):
                    extra_scan_targets.append((ef, False))
            else:
                extra_scan_targets.append((ef, True))
    for doc_f, check_sp_extra in extra_scan_targets:
        rel_d = doc_f.relative_to(repo_root).as_posix()
        try:
            doc_txt = doc_f.read_text(encoding="utf-8")
        except UnicodeDecodeError as exc:
            if doc_f.suffix.lower() in (".md", ".json", ".py", ".txt", ".yml", ".yaml"):
                errors.append(f"UTF-8 decode error in protected text file {rel_d}: {exc}")
            continue
        _scan_string_security(
            doc_txt,
            rel_d,
            local_bl,
            errors,
            check_secrets_paths_process=check_sp_extra,
            check_secrets_and_paths=check_sp_extra,
        )
        if doc_f.suffix.lower() == ".json":
            try:
                jobj_e = load_json_strict(doc_txt, kit_mod=target_kit)
            except (ValueError, json.JSONDecodeError):
                pass
            else:
                _scan_json_strings_for_paths_and_secrets(
                    jobj_e,
                    rel_d,
                    local_bl,
                    errors,
                    check_secrets_paths_process=check_sp_extra,
                    check_secrets_and_paths=check_sp_extra,
                )

    for rel_key, obj in parsed_json_by_rel.items():
        _scan_json_strings_for_paths_and_secrets(obj, rel_key, local_bl, errors, check_secrets_paths_process=True)

    # 6. Ensure no evals/ inside distributable skill/
    if (skill_dir / "evals").exists():
        errors.append("Distributable skill/ai-video-production/ must NOT contain an evals/ directory.")

    if check_overlap_dirs is not None:
        if len(check_overlap_dirs) == 0:
            errors.append("--check-overlap requires at least one existing sibling directory.")
        else:
            for mp in check_overlap_dirs:
                if not mp.exists() or not mp.is_dir():
                    errors.append(f"--check-overlap target directory does not exist: {mp.name or '<path>'}")
            valid_dirs = [p for p in check_overlap_dirs if p.exists() and p.is_dir()]
            if valid_dirs:
                blocking_hits, advisory_hits = classify_text_overlap(skill_dir, valid_dirs)
                errors.extend(blocking_hits)
                warnings.extend(advisory_hits)

    return errors, warnings


def _validate_single_file(kind: str, file_path: Path, mode: str) -> int:
    errors: list[str] = []
    warnings: list[str] = []
    if not file_path.exists():
        errors.append(f"{kind} file not found: {file_path}")
    else:
        try:
            obj = load_json_strict(file_path.read_text(encoding="utf-8"))
            if kind == "spec":
                _validate_assembly(obj, errors, warnings, label=file_path.name, allow_post_exec=(mode == "project"))
            elif kind == "storyboard":
                _validate_storyboard(obj, errors, warnings, mode=mode, label=file_path.name)
            elif kind == "hero":
                _validate_hero(obj, errors, mode=mode, label=file_path.name)
            elif kind == "provider":
                _validate_provider_config(obj, errors, label=file_path.name)
        except (ValueError, json.JSONDecodeError) as exc:
            errors.append(f"Invalid JSON in {file_path}: {exc}")

    for w in warnings:
        print(f"[WARN] {w}")
    if errors:
        print(f"{kind.upper()} VALIDATION FAILED:")
        for e in errors:
            print(f"  [FAIL] {e}")
        return 1
    print(f"{kind.upper()} VALIDATION PASSED: 0 errors ({file_path.name}).")
    return 0


def _validate_project_bundle(provided: list[tuple[str, Path]], mode: str) -> int:
    errors: list[str] = []
    warnings: list[str] = []
    loaded: dict[str, Any] = {}
    asm_plan: dict[str, Any] = {}

    for kind, file_path in provided:
        if not file_path.exists():
            errors.append(f"{kind} file not found: {file_path}")
            continue
        try:
            obj = load_json_strict(file_path.read_text(encoding="utf-8"))
            loaded[kind] = obj
            if kind == "spec":
                asm_plan = _validate_assembly(obj, errors, warnings, label=file_path.name, allow_post_exec=(mode == "project"))
            elif kind == "storyboard":
                _validate_storyboard(obj, errors, warnings, mode=mode, label=file_path.name)
            elif kind == "hero":
                _validate_hero(obj, errors, mode=mode, label=file_path.name)
            elif kind == "provider":
                _validate_provider_config(obj, errors, label=file_path.name)
        except (ValueError, json.JSONDecodeError) as exc:
            errors.append(f"Invalid JSON in {file_path}: {exc}")

    if len(provided) > 1 and isinstance(loaded.get("storyboard"), dict) and isinstance(loaded.get("spec"), dict):
        if all(isinstance(loaded.get(k), dict) for k in ("hero", "provider")):
            _validate_matched_template_consistency(
                loaded["hero"],
                loaded["storyboard"],
                loaded["spec"],
                asm_plan,
                loaded["provider"],
                errors,
            )
        else:
            _validate_storyboard_assembly_consistency(
                loaded["storyboard"],
                loaded["spec"],
                asm_plan,
                errors,
            )

    for w in warnings:
        print(f"[WARN] {w}")
    label_str = ", ".join(p.name for _, p in provided)
    if errors:
        print(f"VALIDATION FAILED ({label_str}):")
        for e in errors:
            print(f"  [FAIL] {e}")
        return 1
    print(f"VALIDATION PASSED: 0 errors ({label_str}).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate ai-video-production skill repo or individual/bundled project JSON files.")
    parser.add_argument("--spec", default=None, help="Validate a standalone assembly_spec JSON file.")
    parser.add_argument("--storyboard", default=None, help="Validate a standalone storyboard JSON file.")
    parser.add_argument("--hero", default=None, help="Validate a standalone hero_refs JSON file.")
    parser.add_argument("--provider", default=None, help="Validate a standalone provider_config JSON file.")
    parser.add_argument("--suite", default=None, help="Validate a standalone image_suite JSON file.")
    parser.add_argument("--strict-project", action="store_true", help="Apply strict live-project checks to --suite.")
    parser.add_argument("--mode", choices=("template", "project"), default="template", help="Pre-execution vs live-project validation mode.")
    parser.add_argument(
        "--check-overlap",
        nargs="*",
        default=None,
        help="Optional sibling skill directory paths to check for >=80-char exact duplicate clauses.",
    )
    args = parser.parse_args()

    single_targets = [
        ("spec", args.spec),
        ("storyboard", args.storyboard),
        ("hero", args.hero),
        ("provider", args.provider),
    ]
    if args.strict_project and not args.suite:
        parser.error("--strict-project requires --suite.")
    if args.suite:
        if args.check_overlap is not None:
            parser.error("--check-overlap cannot be combined with standalone --suite validation.")
        s_errs: list[str] = []
        sp = Path(args.suite)
        if not sp.exists():
            s_errs.append(f"suite file not found: {sp}")
        else:
            try:
                sobj = load_json_strict(sp.read_text(encoding="utf-8"))
            except (ValueError, json.JSONDecodeError) as exc:
                s_errs.append(f"Invalid JSON in {sp.name}: {exc}")
            else:
                _validate_image_suite(sobj, s_errs, label=sp.name, strict_project=bool(args.strict_project))
        if s_errs:
            for e in s_errs:
                print(f"  [FAIL] {e}")
            return 1
        print(f"VALIDATION PASSED ({sp.name}): 0 errors.")
        return 0
    provided = [(k, Path(v)) for k, v in single_targets if v]
    if len(provided) == 1:
        kind, path = provided[0]
        return _validate_single_file(kind, path, args.mode)
    if len(provided) > 1:
        return _validate_project_bundle(provided, args.mode)

    overlap_dirs = None if args.check_overlap is None else [Path(p) for p in args.check_overlap]
    errors, warnings = validate_repo(REPO_ROOT, check_overlap_dirs=overlap_dirs)
    skill_dir = REPO_ROOT / "skill" / SKILL_NAME
    skill_raw = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    file_count = sum(
        1
        for p in skill_dir.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo", ".tmp") and p.name not in (".DS_Store", "Thumbs.db")
    )
    skill_lines = len(skill_raw.splitlines())
    skill_toks = estimate_tokens(skill_raw)

    print(f"Skill root : {skill_dir}")
    print(f"SKILL.md   : {skill_lines} lines ({len(skill_raw)} chars, ~{skill_toks} tokens)")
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
