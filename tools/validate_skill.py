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
import datetime as dt
import hashlib
import importlib.util
import ipaddress
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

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

VALID_CAPABILITIES = {
    "image.realism_reflock",
    "image.dense_text",
    "image.brand_commercial",
    "video.i2v_workhorse",
    "video.fl2v_physics",
    "video.r2v_multiref",
    "video.native_audio_cinema",
    "video.sandbox_probe",
    "audio.tts",
    "audio.bgm_sfx",
    "post.local_code",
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

BANNED_PROMPT_PATTERNS = [
    re.compile(r"\bwarm\s+golden\b", re.IGNORECASE),
    re.compile(r"\bgolden\s+hour\s+glow\b", re.IGNORECASE),
    re.compile(r"\bwarm\s+string\s+lights?\b", re.IGNORECASE),
    re.compile(r"\bstudio\s+fill(?:\s+light)?\b", re.IGNORECASE),
    re.compile(r"\bfairy[- ]lights?\b", re.IGNORECASE),
    re.compile(r"\bcozy\s+warm(?:\s+glow)?\b", re.IGNORECASE),
    re.compile(r"\bcinematic\s+soft\s+diffused\s+lighting\b", re.IGNORECASE),
    re.compile(r"\bring\s+light\s+beauty\s+glow\b", re.IGNORECASE),
    re.compile(r"\bporcelain\s+(?:skin|complexion|face)\b", re.IGNORECASE),
    re.compile(r"\bflawless\s+skin\b", re.IGNORECASE),
    re.compile(r"\bmasterpiece\b", re.IGNORECASE),
    re.compile(r"\bultra[- ]sharp\b", re.IGNORECASE),
    re.compile(r"\bsmooth\s+gimbal\s+glide\b", re.IGNORECASE),
    re.compile(r"\bunbranded\b", re.IGNORECASE),
    re.compile(r"\bmorph(?:ing|ed|s)?\b", re.IGNORECASE),
    re.compile(r"\bfast\s+zoom\b", re.IGNORECASE),
    re.compile(r"(?<![A-Za-z0-9])8k(?![A-Za-z0-9])", re.IGNORECASE),
    re.compile(r"\bdslr\b", re.IGNORECASE),
    re.compile(r"\bspin(?:ning|s)?\b", re.IGNORECASE),
    re.compile(r"\b360(?:\s*°|\s*deg(?:ree)?s?)?\b", re.IGNORECASE),
    re.compile(r"\b(?:TBD|TODO)\b|待补充", re.IGNORECASE),
]

PORCELAIN_MATERIAL_WARN_PATTERN = re.compile(r"\bporcelain\b", re.IGNORECASE)

NARROW_TEMPLATE_COPY_PATTERNS = [
    re.compile(r"(?<![A-Za-z0-9_])#(?:magsafe|apple\s*watch|applewatch|ipod|lego)\b", re.IGNORECASE),
    re.compile(r"\bin\s+(?:1|one)\s+second\b", re.IGNORECASE),
    re.compile(r"\bcompletely\s+flat\b", re.IGNORECASE),
    re.compile(r"\b(?:TBD|TODO)\b|待补充", re.IGNORECASE),
]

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
        "references/api-adapters.md",
        "references/archetypes.md",
        "references/capability-routing.md",
        "references/craft-realism-and-physics.md",
        "references/ecom-verticals-and-conversion.md",
        "references/localization-cn-and-global.md",
        "references/model-field-guide.md",
        "references/modes-and-schemas.md",
        "references/qa-and-postprod.md",
        "references/workflow-and-gates.md",
        "references/composition-and-typography.md",
        "references/ecom-platform-specs.md",
        "references/image-models-guide.md",
        "references/localization-and-benchmark.md",
        "references/qa-and-delivery.md",
        "references/verticals-and-realism.md",
        "references/anti-repeat-and-cooldown.md",
        "references/catalog-and-ledger-schemas.md",
        "references/chorus-cut-ducking-and-qa.md",
        "references/genre-mood-and-localization.md",
        "references/trending-sourcing-and-licensing.md",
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
        "references/api-adapters.md",
        "references/archetypes.md",
        "references/capability-routing.md",
        "references/craft-realism-and-physics.md",
        "references/ecom-verticals-and-conversion.md",
        "references/localization-cn-and-global.md",
        "references/model-field-guide.md",
        "references/modes-and-schemas.md",
        "references/qa-and-postprod.md",
        "references/workflow-and-gates.md",
    }),
    "image": frozenset({
        "SKILL.md",
        "references/composition-and-typography.md",
        "references/ecom-platform-specs.md",
        "references/image-models-guide.md",
        "references/localization-and-benchmark.md",
        "references/qa-and-delivery.md",
        "references/verticals-and-realism.md",
    }),
    "bgm": frozenset({
        "SKILL.md",
        "references/anti-repeat-and-cooldown.md",
        "references/catalog-and-ledger-schemas.md",
        "references/chorus-cut-ducking-and-qa.md",
        "references/genre-mood-and-localization.md",
        "references/trending-sourcing-and-licensing.md",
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
VALID_UPSCALE_MODES = {
    "native_720p_or_768P",
    "low_tier_480p_540p_then_postcut_1080P",
    "approved_native_hd",
}
NATIVE_HD_VIDEO_RESOLUTIONS = {"1080p", "1440p", "2k", "4k"}
FLASH_NO_LAST_FRAME_MODELS = (
    "flash_keyframe",
    "flash-keyframe",
    "flash_reference",
    "flash-reference",
)
PLACEHOLDER_COPY_RE = re.compile(r"\$X\.XX\b|\{\{[^}]*\}\}", re.IGNORECASE)
CJK_OR_THAI_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u0e00-\u0e7f]")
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
PLACEHOLDER_HOSTS = {
    "example.com",
    "example.org",
    "example.net",
    "test.com",
    "foo.com",
    "bar.com",
    "placeholder.com",
    "dummy.com",
    "fake.com",
    "sample.com",
    "domain.com",
    "yourstore.com",
    "mystore.com",
    "localhost",
}
SHORTENER_HOSTS = {
    "bit.ly",
    "tinyurl.com",
    "t.co",
    "goo.gl",
    "ow.ly",
    "is.gd",
    "buff.ly",
    "rb.gy",
    "cutt.ly",
    "shorturl.at",
    "rebrand.ly",
    "amzn.to",
    "tb.cn",
    "e.tb.cn",
    "m.tb.cn",
    "qr.1688.com",
    "dwz.cn",
    "suo.im",
    "vm.tiktok.com",
    "vt.tiktok.com",
}
SEARCH_ENGINE_HOSTS = {
    "google.com",
    "bing.com",
    "baidu.com",
    "yahoo.com",
    "duckduckgo.com",
    "yandex.com",
    "sogou.com",
}
NON_DETAIL_PATH_SEGMENTS = {
    "search",
    "s",
    "find",
    "query",
    "browse",
    "category",
    "categories",
    "catalog",
    "collection",
    "collections",
    "tag",
    "tags",
    "explore",
    "discover",
    "results",
    "home",
    "index",
    "cart",
    "checkout",
    "login",
    "account",
}
MULTI_LEVEL_NON_DETAIL_SEGMENTS = {
    "search",
    "find",
    "query",
    "results",
    "category",
    "categories",
    "collection",
    "collections",
    "catalog",
    "discover",
    "explore",
    "cart",
    "checkout",
    "login",
    "account",
    "search-results",
    "search_results",
}
LOCALE_SEGMENT_RE = re.compile(r"^[a-z]{2}(?:-[a-z]{2,4})?$")
HOST_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
PLATFORM_EXACT_HOSTS: dict[str, set[str]] = {
    "tiktok": {"tiktok.com"},
    "instagram": {"instagram.com"},
    "instagram_reels": {"instagram.com"},
    "facebook": {"facebook.com", "fb.watch"},
    "facebook_reels": {"facebook.com", "fb.watch"},
    "youtube": {"youtube.com", "youtu.be"},
    "youtube_shorts": {"youtube.com", "youtu.be"},
    "douyin": {"douyin.com", "iesdouyin.com"},
    "xiaohongshu": {"xiaohongshu.com"},
    "rednote": {"xiaohongshu.com"},
    "etsy": {"etsy.com"},
}
PLATFORM_HOST_PATTERNS: dict[str, re.Pattern[str]] = {
    "amazon": re.compile(r"^(?:[a-z0-9-]+\.)*amazon\.[a-z]{2,3}(?:\.[a-z]{2})?$"),
    "shopee": re.compile(r"^(?:[a-z0-9-]+\.)*shopee\.[a-z]{2,3}(?:\.[a-z]{2})?$"),
    "lazada": re.compile(r"^(?:[a-z0-9-]+\.)*lazada\.[a-z]{2,3}(?:\.[a-z]{2})?$"),
    "shein": re.compile(r"^(?:[a-z0-9-]+\.)*shein\.[a-z]{2,3}(?:\.[a-z]{2})?$"),
}
PRODUCT_REF_IMAGE_RE = re.compile(
    r"(?:^|[/\\_-])(?:sku[_-]?\d+|product[_-]|merch[_-]|packshot|retail[_-]?box|hero[_-]?ref)",
    re.IGNORECASE,
)
SEARCH_QUERY_KEYS = {"k", "q", "query", "keyword", "keywords", "search", "search_query", "wd"}
PLACEHOLDER_FEATURES = {"tbd", "todo", "same", "match", "ok", "n/a", "none", "placeholder", "待补充"}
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


def _validate_hero(hero: object, errors: list[str], *, mode: str = "template", label: str = "hero_refs.template.json") -> None:
    if not isinstance(hero, dict):
        errors.append(f"{label} must be a JSON object.")
        return
    items = hero.get("items")
    if not isinstance(items, list) or not items:
        errors.append(f"{label} must contain a non-empty 'items' array.")
        return
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            errors.append(f"{label} items[{idx}] must be an object.")
            continue
        if "watermark_free" in item and not isinstance(item.get("watermark_free"), bool):
            errors.append(f"{label} items[{idx}].watermark_free must be a boolean when provided.")
        min_edge = item.get("min_short_edge_px")
        if not is_num(min_edge) or min_edge < 600:
            errors.append(f"{label} items[{idx}].min_short_edge_px must be >= 600.")


def _host_matches(host: str, group: set[str]) -> bool:
    h = host.lower().rstrip(".")
    return h in group or any(h.endswith("." + d) for d in group)


def _canonicalize_url_for_compare(raw_url: str) -> str:
    parsed = urlsplit(raw_url.strip())
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    try:
        port = parsed.port
    except ValueError:
        port = None
    default_port = 80 if scheme == "http" else (443 if scheme == "https" else None)
    netloc = f"{host}:{port}" if (port is not None and port != default_port) else host
    norm_path = re.sub(r"/+", "/", parsed.path or "/").rstrip("/") or "/"
    return f"{scheme}://{netloc}{norm_path}" + (f"?{parsed.query}" if parsed.query else "")


def _url_host_matches_platform(raw_url: str, platform: str) -> bool:
    plat = platform.strip().lower()
    if not plat:
        return True
    try:
        host = (urlsplit(raw_url.strip()).hostname or "").strip().lower().rstrip(".")
    except ValueError:
        return False
    if not host:
        return False
    if plat in PLATFORM_EXACT_HOSTS:
        return _host_matches(host, PLATFORM_EXACT_HOSTS[plat])
    if plat in PLATFORM_HOST_PATTERNS:
        return bool(PLATFORM_HOST_PATTERNS[plat].fullmatch(host))
    return True


def _validate_detail_url(raw_url: Any, *, field_label: str) -> str | None:
    if not isinstance(raw_url, str) or not raw_url.strip():
        return f"{field_label} must be a non-empty HTTP(S) URL."
    url = raw_url.strip()
    if any(ch.isspace() for ch in url):
        return f"{field_label} must not contain whitespace: {url!r}."
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        return f"{field_label} is not a valid URL ({exc})."
    if parsed.scheme.lower() not in ("http", "https"):
        return f"{field_label} must use http:// or https:// scheme (got {parsed.scheme!r})."
    if parsed.username is not None or parsed.password is not None or "@" in (parsed.netloc or ""):
        return f"{field_label} must not embed URL credentials."
    try:
        port = parsed.port
    except ValueError as exc:
        return f"{field_label} has an invalid port ({exc})."
    if port is not None and not (1 <= port <= 65535):
        return f"{field_label} has an out-of-range port ({port})."
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or "." not in host or len(host) > 253:
        return f"{field_label} must include a valid public domain hostname (got {host!r})."
    try:
        ipaddress.ip_address(host)
        return f"{field_label} must not use a raw IP literal ({host!r})."
    except ValueError:
        pass
    labels = host.split(".")
    if len(labels) < 2 or not all(HOST_LABEL_RE.fullmatch(lbl) for lbl in labels):
        return f"{field_label} contains malformed hostname label(s) ({host!r})."
    tld = labels[-1]
    if len(tld) < 2 or not tld.isalpha() or tld in ("local", "internal", "localhost", "test", "invalid", "example"):
        return f"{field_label} uses a reserved or placeholder TLD ({host!r})."
    if _host_matches(host, PLACEHOLDER_HOSTS):
        return f"{field_label} uses a placeholder domain ({host!r})."
    if _host_matches(host, SHORTENER_HOSTS):
        return f"{field_label} uses a URL shortener ({host!r}); provide the canonical direct URL."
    if _host_matches(host, SEARCH_ENGINE_HOSTS):
        return f"{field_label} points to a search engine ({host!r}), not a canonical source URL."
    path = (parsed.path or "").strip()
    if not path or path == "/":
        return f"{field_label} points to a bare homepage rather than a detail/video URL."
    segments = [seg.lower() for seg in path.split("/") if seg]
    if not segments:
        return f"{field_label} points to a bare homepage rather than a detail/video URL."
    if (
        segments[0] in NON_DETAIL_PATH_SEGMENTS
        or any(s in MULTI_LEVEL_NON_DETAIL_SEGMENTS or "offer_search" in s or "wholesale-" in s for s in segments)
        or (len(segments) >= 2 and LOCALE_SEGMENT_RE.fullmatch(segments[0]) and segments[1] in NON_DETAIL_PATH_SEGMENTS)
    ):
        return f"{field_label} points to a search/listing/non-detail path ({path!r})."
    qkeys = {k.lower() for k in parse_qs(parsed.query, keep_blank_values=True).keys()}
    if qkeys & SEARCH_QUERY_KEYS and any(
        seg in NON_DETAIL_PATH_SEGMENTS or "search" in seg or seg.endswith((".htm", ".html")) for seg in segments
    ):
        return f"{field_label} appears to be a search query URL ({path!r})."
    return None


def _is_valid_iso_date(raw_val: Any) -> bool:
    if not isinstance(raw_val, str) or not raw_val.strip():
        return False
    text = raw_val.strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", text):
        try:
            dt.date.fromisoformat(text)
            return True
        except ValueError:
            return False
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(text)
        return parsed.tzinfo is not None and parsed.utcoffset() is not None
    except ValueError:
        return False


def _validate_storyboard_sourcing(
    sb: dict[str, Any],
    errors: list[str],
    *,
    mode: str,
    label: str,
) -> str | None:
    sv = sb.get("sourcing_verification")
    if sv is None:
        if mode == "project":
            errors.append(f"{label} project mode requires sourcing_verification.")
        return None
    if not isinstance(sv, dict):
        errors.append(f"{label} sourcing_verification must be an object.")
        return None
    sv_mode = sv.get("mode")
    if sv_mode not in SOURCING_MODES:
        errors.append(f"{label} sourcing_verification.mode must be one of {sorted(SOURCING_MODES)}, got {sv_mode!r}.")
        return None
    items = sv.get("items")
    if not isinstance(items, list):
        errors.append(f"{label} sourcing_verification.items must be a list.")
        return sv_mode

    seen_ids: set[str] = set()
    for idx, it in enumerate(items):
        if not isinstance(it, dict):
            errors.append(f"{label} sourcing_verification.items[{idx}] must be an object.")
            continue
        iid = it.get("item_id")
        if not isinstance(iid, str) or not iid.strip():
            errors.append(f"{label} sourcing_verification.items[{idx}].item_id must be non-empty.")
        elif iid.strip() in seen_ids:
            errors.append(f"{label} sourcing_verification.items duplicate item_id: {iid!r}.")
        else:
            seen_ids.add(iid.strip())
        if "same_item_visual_match_verified" in it and not isinstance(it["same_item_visual_match_verified"], bool):
            errors.append(f"{label} sourcing_verification.items[{idx}].same_item_visual_match_verified must be boolean.")
        feats = it.get("same_item_match_features")
        if feats is not None and (not isinstance(feats, list) or not all(isinstance(x, str) for x in feats)):
            errors.append(f"{label} sourcing_verification.items[{idx}].same_item_match_features must be a list of strings.")

    if mode != "project":
        return sv_mode

    raw_fi = sb.get("featured_items")
    featured_ids = [
        x.strip() for x in (raw_fi if isinstance(raw_fi, list) else []) if isinstance(x, str) and x.strip()
    ]
    bt = sb.get("benchmark_template") if isinstance(sb.get("benchmark_template"), dict) else {}

    if sv_mode == "non_product_exempt":
        if featured_ids or items or bt.get("track") != "non_product_exempt":
            errors.append(
                f"{label} sourcing_verification.mode='non_product_exempt' is forbidden when featured_items/items are non-empty "
                f"or benchmark_template.track != 'non_product_exempt'."
            )
        mc_ex = sb.get("market_context") if isinstance(sb.get("market_context"), dict) else {}
        if sb.get("is_commercial") is True or mc_ex.get("is_commercial") is True or bool(str(mc_ex.get("ad_disclosure_tag") or "").strip()):
            errors.append(
                f"{label} sourcing_verification.mode='non_product_exempt' is forbidden when commercial/ad_disclosure evidence is present."
            )
        for sales_k in ("products", "sku_ids", "product_ref_images", "hero_refs", "sales_evidence", "commerce_links", "product_urls"):
            sv_extra = sb.get(sales_k)
            if isinstance(sv_extra, (list, dict)) and len(sv_extra) > 0:
                errors.append(
                    f"{label} sourcing_verification.mode='non_product_exempt' is forbidden when '{sales_k}' is non-empty."
                )
            elif isinstance(sv_extra, str) and sv_extra.strip():
                errors.append(
                    f"{label} sourcing_verification.mode='non_product_exempt' is forbidden when '{sales_k}' is non-empty."
                )
        for kf in sb.get("keyframes") or []:
            if not isinstance(kf, dict):
                continue
            for ref in kf.get("refs") or []:
                if isinstance(ref, str) and not ref.startswith("@keyframe:") and PRODUCT_REF_IMAGE_RE.search(ref):
                    errors.append(
                        f"{label} sourcing_verification.mode='non_product_exempt' forbids product/SKU reference image '{ref}' in keyframes."
                    )
        for wc in sb.get("web_clips") or []:
            if isinstance(wc, dict) and ("three_way_parity_verified" in wc or PRODUCT_REF_IMAGE_RE.search(str(wc.get("src") or ""))):
                errors.append(
                    f"{label} sourcing_verification.mode='non_product_exempt' forbids product PDP web_clips verification evidence."
                )
        return sv_mode

    if not featured_ids:
        errors.append(f"{label} project mode requires non-empty featured_items for sourcing_verification.mode={sv_mode!r}.")
    if not items:
        errors.append(f"{label} project mode requires non-empty sourcing_verification.items for mode={sv_mode!r}.")
        return sv_mode
    missing_fi = sorted(set(featured_ids) - seen_ids)
    if missing_fi:
        errors.append(f"{label} sourcing_verification.items missing featured_items SKU(s): {missing_fi}.")
    extra_fi = sorted(seen_ids - set(featured_ids)) if featured_ids else []
    if extra_fi:
        errors.append(f"{label} sourcing_verification.items has unknown item_id(s) not in featured_items: {extra_fi}.")

    for idx, it in enumerate(items):
        if not isinstance(it, dict):
            continue
        pfx = f"{label} sourcing_verification.items[{idx}]"
        u_err = _validate_detail_url(it.get("verified_product_source_url"), field_label=f"{pfx}.verified_product_source_url")
        if u_err:
            errors.append(u_err)
        if not _is_valid_iso_date(it.get("verified_at")):
            errors.append(f"{pfx}.verified_at must be a valid ISO-8601 date or tz-aware timestamp.")
        if sv_mode == "cross_market_same_item":
            ov_err = _validate_detail_url(it.get("overseas_hot_source_url"), field_label=f"{pfx}.overseas_hot_source_url")
            if ov_err:
                errors.append(ov_err)
            u1 = str(it.get("verified_product_source_url") or "").strip()
            u2 = str(it.get("overseas_hot_source_url") or "").strip()
            if u1 and u2 and not u_err and not ov_err and _canonicalize_url_for_compare(u1) == _canonicalize_url_for_compare(u2):
                errors.append(f"{pfx}: verified_product_source_url and overseas_hot_source_url must not resolve to the same URL.")
            if it.get("same_item_visual_match_verified") is not True:
                errors.append(f"{pfx}.same_item_visual_match_verified must strictly be true for cross_market_same_item.")
            feats = it.get("same_item_match_features")
            valid_feats = [
                f.strip()
                for f in (feats if isinstance(feats, list) else [])
                if isinstance(f, str) and len(f.strip()) >= 3 and f.strip().lower() not in PLACEHOLDER_FEATURES
            ]
            if not valid_feats:
                errors.append(f"{pfx}.same_item_match_features must contain at least one concrete physical feature (>=3 chars).")
    return sv_mode


def _parse_ver(ver: object, *, kit_mod: Any = None) -> tuple[int, ...] | None:
    kit = kit_mod if kit_mod is not None else postprod_kit
    valid_vers = kit.VALID_SCHEMA_VERSIONS if kit is not None else {"1.0", "1.1"}
    if not isinstance(ver, str) or ver not in valid_vers:
        return None
    return tuple(int(p) for p in ver.split("."))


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
    if not isinstance(sb, dict):
        errors.append(f"{label} must be a JSON object.")
        return

    schema_ver = sb.get("schema_version", "1.0")
    ver_tuple = _parse_ver(schema_ver, kit_mod=kit)
    if ver_tuple is None:
        errors.append(f"{label} schema_version must be one of {sorted(kit.VALID_SCHEMA_VERSIONS)}, got {schema_ver!r}.")
        ver_tuple = (1, 0)

    for req_s in ("video_id", "archetype_or_format", "aspect_ratio", "target_resolution"):
        if not isinstance(sb.get(req_s), str) or not sb[req_s].strip():
            errors.append(f"{label} {req_s} must be a non-empty string.")
    if not is_strict_int(sb.get("target_fps")) or sb["target_fps"] not in kit.VALID_FPS:
        errors.append(f"{label} target_fps must be one of {sorted(kit.VALID_FPS)}, got {sb.get('target_fps')!r}.")
    if not is_num(sb.get("target_duration_s")) or float(sb["target_duration_s"]) <= 0:
        errors.append(f"{label} target_duration_s must be > 0.")
    if sb.get("audio_mode") not in kit.VALID_AUDIO_MODES:
        errors.append(f"{label} audio_mode must be in {sorted(kit.VALID_AUDIO_MODES)}, got {sb.get('audio_mode')!r}.")

    if "single_model_lock" in sb and not isinstance(sb.get("single_model_lock"), bool):
        errors.append(f"{label} single_model_lock must be a boolean when provided.")

    approved_hd_override = False
    if "upscale_plan" in sb:
        up = sb.get("upscale_plan")
        if not isinstance(up, dict):
            errors.append(f"{label} upscale_plan must be an object when provided.")
        else:
            up_mode = up.get("mode")
            if up_mode not in VALID_UPSCALE_MODES:
                errors.append(
                    f"{label} upscale_plan.mode must be one of {sorted(VALID_UPSCALE_MODES)}, got {up_mode!r}."
                )
            up_ov = up.get("approved_native_hd_override")
            if not isinstance(up_ov, bool):
                errors.append(f"{label} upscale_plan.approved_native_hd_override must be a boolean.")
            else:
                approved_hd_override = up_ov
            for cost_k in ("est_cost", "v2a_est"):
                if cost_k in up and up.get(cost_k) is not None:
                    if not is_num(up[cost_k]) or float(up[cost_k]) < 0:
                        errors.append(f"{label} upscale_plan.{cost_k} must be a non-negative finite number.")

    bt = sb.get("benchmark_template")
    if bt is not None:
        if not isinstance(bt, dict):
            errors.append(f"{label} benchmark_template must be an object when provided.")
        else:
            ss = bt.get("suitability_status")
            if ss is not None and ss not in ("PENDING", "PASS", "FAIL"):
                errors.append(f"{label} benchmark_template.suitability_status must be PENDING/PASS/FAIL, got {ss!r}.")
            if "pixel_copy_free_verified" in bt and not isinstance(bt.get("pixel_copy_free_verified"), bool):
                errors.append(f"{label} benchmark_template.pixel_copy_free_verified must be a boolean.")
            for bk in ("pre_shoot_locked", "heat_verified", "cold_sku_swap_candidate"):
                if bk in bt and not isinstance(bt.get(bk), bool):
                    errors.append(f"{label} benchmark_template.{bk} must be a boolean.")
            if bt.get("cold_sku_swap_candidate") is True and (
                bt.get("heat_verified") is True or ss == "PASS"
            ):
                errors.append(
                    f"{label} benchmark_template.cold_sku_swap_candidate=true contradicts "
                    f"heat_verified={bt.get('heat_verified')!r}/suitability_status={ss!r}."
                )
            if "comment_pain_points" in bt:
                cpp = bt.get("comment_pain_points")
                if not isinstance(cpp, list) or not all(isinstance(x, str) for x in cpp):
                    errors.append(f"{label} benchmark_template.comment_pain_points must be a list of strings.")

    sv_mode = _validate_storyboard_sourcing(sb, errors, mode=mode, label=label)

    if mode == "project":
        raw_fi_proj = sb.get("featured_items")
        has_featured = isinstance(raw_fi_proj, list) and any(isinstance(x, str) and x.strip() for x in raw_fi_proj)
        if not isinstance(bt, dict):
            errors.append(f"{label} project mode requires a benchmark_template object (or track='non_product_exempt').")
        elif bt.get("track") == "non_product_exempt":
            if has_featured or sv_mode != "non_product_exempt":
                errors.append(
                    f"{label} project mode forbids benchmark_template.track='non_product_exempt' when featured_items "
                    f"is non-empty or sourcing_verification.mode != 'non_product_exempt'."
                )
        else:
            if bt.get("pre_shoot_locked") is not True:
                errors.append(f"{label} project mode requires benchmark_template.pre_shoot_locked=true.")
            if bt.get("heat_verified") is not True:
                errors.append(f"{label} project mode requires benchmark_template.heat_verified=true.")
            if bt.get("suitability_status") != "PASS":
                errors.append(f"{label} project mode requires benchmark_template.suitability_status='PASS'.")
            if bt.get("cold_sku_swap_candidate") is not False:
                errors.append(f"{label} project mode requires benchmark_template.cold_sku_swap_candidate=false.")
            url_err = _validate_detail_url(bt.get("source_url"), field_label=f"{label} benchmark_template.source_url")
            if url_err:
                errors.append(url_err)
            else:
                src_plat = bt.get("source_platform")
                if not isinstance(src_plat, str) or not src_plat.strip():
                    errors.append(f"{label} project mode requires non-empty benchmark_template.source_platform.")
                elif not _url_host_matches_platform(str(bt.get("source_url")), src_plat):
                    errors.append(
                        f"{label} benchmark_template.source_url host does not match declared source_platform {src_plat!r}."
                    )
            em = bt.get("engagement_metrics")
            views = em.get("views") if isinstance(em, dict) else None
            views_hidden = isinstance(em, dict) and em.get("views_hidden_by_platform") is True
            hidden_note = str(em.get("views_hidden_reason") or "").strip() if isinstance(em, dict) else ""
            likes = em.get("likes") if isinstance(em, dict) else None
            comments = em.get("comments") if isinstance(em, dict) else None
            if views is not None:
                if not is_strict_int(views) or views < MIN_BENCHMARK_VIEWS:
                    errors.append(
                        f"{label} project mode requires strict integer benchmark_template.engagement_metrics.views >= {MIN_BENCHMARK_VIEWS} (got {views!r})."
                    )
            elif views_hidden and len(hidden_note) >= 10 and (
                (is_strict_int(likes) and likes >= 500) or (is_strict_int(comments) and comments >= 50)
            ):
                pass
            else:
                errors.append(
                    f"{label} project mode requires strict integer benchmark_template.engagement_metrics.views >= {MIN_BENCHMARK_VIEWS} "
                    f"(or explicit views_hidden_by_platform=true with views_hidden_reason and >=500 likes or >=50 comments)."
                )

    mc = sb.get("market_context")
    if "market_context" in sb and not isinstance(mc, dict):
        errors.append(f"{label} market_context must be an object when present.")
    elif isinstance(mc, dict) and mc:
        for req_s in ("target_country", "target_platform", "language_locale"):
            if not isinstance(mc.get(req_s), str) or not mc[req_s].strip():
                errors.append(f"{label} market_context.{req_s} must be a non-empty string.")
        ths = mc.get("trend_hook_strategy")
        if ths is not None and ths not in ("evergreen_core", "timely_trend_hook"):
            errors.append(f"{label} market_context.trend_hook_strategy invalid: {ths!r}.")
        for sk in ("holiday_or_seasonal_hook", "cultural_setting_details", "bgm_cultural_fit", "ad_disclosure_tag"):
            if sk in mc and not isinstance(mc.get(sk), str):
                errors.append(f"{label} market_context.{sk} must be a string.")
        for lk in ("local_meme_or_slang", "taboo_checklist"):
            if lk in mc:
                lv = mc.get(lk)
                if not isinstance(lv, list) or not all(isinstance(x, str) for x in lv):
                    errors.append(f"{label} market_context.{lk} must be a list of strings.")

    if mode == "project":
        if not isinstance(mc, dict) or not mc:
            errors.append(f"{label} project mode requires a non-empty market_context object.")
        elif ver_tuple >= (1, 1):
            for rk in ("cultural_setting_details", "bgm_cultural_fit"):
                if not isinstance(mc.get(rk), str) or not mc[rk].strip():
                    errors.append(f"{label} project mode requires non-empty market_context.{rk}.")
        is_comm = (isinstance(mc, dict) and mc.get("is_commercial") is True) or sb.get("is_commercial") is True
        if is_comm:
            ad_tag = mc.get("ad_disclosure_tag") if isinstance(mc, dict) else None
            if not isinstance(ad_tag, str) or not ad_tag.strip():
                errors.append(
                    f"{label} project mode requires non-empty market_context.ad_disclosure_tag for commercial content."
                )

    cc = sb.get("compliance_check")
    if cc is not None:
        if not isinstance(cc, dict):
            errors.append(f"{label} compliance_check must be an object when provided.")
        else:
            for k, v in cc.items():
                if not isinstance(v, bool):
                    errors.append(f"{label} compliance_check.{k} must be boolean.")

    bs = sb.get("budget_summary")
    if not isinstance(bs, dict):
        errors.append(f"{label} must contain a 'budget_summary' object.")
    else:
        nums = [bs.get(k) for k in ("image_est", "video_est", "audio_est", "total_est", "cap_limit")]
        if not all(is_num(x) and float(x) >= 0 for x in nums):
            errors.append(f"{label} budget_summary est/cap fields must be non-negative finite numbers.")
        else:
            expected_total = float(bs["image_est"]) + float(bs["video_est"]) + float(bs["audio_est"])
            if abs(expected_total - float(bs["total_est"])) > 1e-6:
                errors.append(f"{label} budget_summary.total_est ({bs['total_est']}) != sum ({expected_total}).")
            if float(bs["cap_limit"]) < float(bs["total_est"]) - 1e-6:
                errors.append(f"{label} budget_summary.cap_limit must be >= total_est.")

        if "v2a_est" in bs and bs.get("v2a_est") is not None:
            if not is_num(bs["v2a_est"]) or float(bs["v2a_est"]) < 0:
                errors.append(f"{label} budget_summary.v2a_est must be a non-negative finite number.")

    vo = sb.get("voiceover")
    if isinstance(vo, dict) and vo.get("enabled") is True:
        if vo.get("capability") not in VALID_CAPABILITIES:
            errors.append(f"{label} voiceover.capability invalid: {vo.get('capability')!r}.")
        script = vo.get("script")
        if not isinstance(script, str) or not script.strip():
            errors.append(f"{label} voiceover.script must be a non-empty string when voiceover.enabled=true.")
        else:
            cc_val = vo.get("char_count")
            if not is_strict_int(cc_val) or cc_val != len(script):
                errors.append(f"{label} voiceover.char_count ({cc_val!r}) != len(script) ({len(script)}).")
            is_cjk_thai = bool(CJK_OR_THAI_RE.search(script))
            wc_val = vo.get("word_count")
            if "word_count" in vo and wc_val is not None:
                expected_wc = len(script.split())
                if not is_strict_int(wc_val) or wc_val <= 0 or (
                    not is_cjk_thai and expected_wc >= 1 and wc_val != expected_wc
                ):
                    errors.append(
                        f"{label} voiceover.word_count ({wc_val!r}) != expected word count ({expected_wc})."
                    )
            for pat in NARROW_TEMPLATE_COPY_PATTERNS:
                m = pat.search(script)
                if m:
                    errors.append(f"{label} voiceover.script contains banned template phrase: '{m.group(0)}'.")
            if mode == "project":
                pm = PLACEHOLDER_COPY_RE.search(script)
                if pm:
                    errors.append(f"{label} voiceover.script contains unreplaced placeholder: '{pm.group(0)}'.")
                if not is_cjk_thai:
                    avail_s = vo.get("available_vo_s")
                    if not is_num(avail_s) or float(avail_s) <= 0:
                        avail_s = sb.get("target_duration_s")
                    if is_num(avail_s) and float(avail_s) > 0:
                        locale = str(mc.get("language_locale") or "").strip().lower() if isinstance(mc, dict) else ""
                        max_wpm = 155.0 if (locale.startswith("es-") or locale == "es") else 145.0
                        actual_wc = len(script.split())
                        wpm = actual_wc / (float(avail_s) / 60.0)
                        if wpm > max_wpm + 1e-6:
                            errors.append(
                                f"{label} voiceover speaking rate {wpm:.1f} WPM exceeds limit {max_wpm:.0f} WPM "
                                f"({actual_wc} words in {float(avail_s):.2f}s)."
                            )
    elif isinstance(vo, dict) and vo.get("enabled") is False:
        if is_num(vo.get("est_cost")) and float(vo["est_cost"]) > 0:
            errors.append(f"{label} disabled voiceover must not carry positive est_cost ({vo.get('est_cost')}).")

    bgm_obj = sb.get("bgm")
    if isinstance(bgm_obj, dict):
        if bgm_obj.get("enabled") is True:
            if bgm_obj.get("capability") not in VALID_CAPABILITIES:
                errors.append(f"{label} bgm.capability invalid: {bgm_obj.get('capability')!r}.")
        elif bgm_obj.get("enabled") is False:
            if is_num(bgm_obj.get("est_cost")) and float(bgm_obj["est_cost"]) > 0:
                errors.append(f"{label} disabled bgm must not carry positive est_cost ({bgm_obj.get('est_cost')}).")
        for sk in ("cultural_fit", "batch_allocation_id"):
            if sk in bgm_obj and not isinstance(bgm_obj.get(sk), str):
                errors.append(f"{label} bgm.{sk} must be a string.")
        if "intro_skip_s" in bgm_obj:
            isk = bgm_obj.get("intro_skip_s")
            if not is_num(isk) or float(isk) < 0:
                errors.append(f"{label} bgm.intro_skip_s must be a non-negative finite number.")
        if "seasonal_safe" in bgm_obj and not isinstance(bgm_obj.get("seasonal_safe"), bool):
            errors.append(f"{label} bgm.seasonal_safe must be a boolean.")

    kfs = sb.get("keyframes")
    kf_ids: set[str] = set()
    kf_parents: dict[str, list[str]] = {}
    img_item_sum = 0.0
    has_img_items = False

    if not isinstance(kfs, list) or not kfs:
        errors.append(f"{label} must contain a non-empty 'keyframes' array.")
    else:
        for idx, kf in enumerate(kfs):
            if not isinstance(kf, dict):
                errors.append(f"{label} keyframes[{idx}] must be an object.")
                continue
            kid = kf.get("id")
            if not isinstance(kid, str) or not kid.strip():
                errors.append(f"{label} keyframes[{idx}].id must be non-empty.")
                continue
            if kid in kf_ids:
                errors.append(f"{label} duplicate keyframe id '{kid}'.")
                continue
            kf_ids.add(kid)
            kcap = kf.get("capability")
            if not isinstance(kcap, str) or kcap not in VALID_CAPABILITIES:
                errors.append(f"{label} keyframe '{kid}'.capability invalid: {kcap!r}.")
            kprompt = kf.get("prompt")
            if not isinstance(kprompt, str) or not kprompt.strip():
                errors.append(f"{label} keyframe '{kid}'.prompt must be a non-empty string.")

            refs = kf.get("refs")
            if "refs" in kf and not isinstance(refs, list):
                errors.append(f"{label} keyframe '{kid}'.refs must be a list when provided.")
                refs = []
            parents: list[str] = []
            for r_idx, ref in enumerate(refs or []):
                if not isinstance(ref, str):
                    errors.append(f"{label} keyframe '{kid}'.refs[{r_idx}] must be a string.")
                    continue
                if ref.startswith("@keyframe:"):
                    parents.append(ref.split(":", 1)[1])
            kf_parents[kid] = parents

            if "est_cost" in kf and kf.get("est_cost") is not None:
                if not is_num(kf["est_cost"]) or float(kf["est_cost"]) < 0:
                    errors.append(f"{label} keyframe '{kid}'.est_cost must be >= 0.")
                else:
                    has_img_items = True
                    img_item_sum += float(kf["est_cost"])
            elif mode == "project":
                errors.append(f"{label} project mode requires explicit non-negative numeric keyframe '{kid}'.est_cost.")

        for kid, parents in kf_parents.items():
            for p in parents:
                if p not in kf_ids:
                    errors.append(f"{label} keyframe '{kid}' references missing '@keyframe:{p}'.")

        reported_cycles: set[str] = set()

        def hop_depth(node: str, visiting: set[str]) -> int:
            if node in visiting:
                if node not in reported_cycles:
                    reported_cycles.add(node)
                    errors.append(f"{label} circular @keyframe reference involving '{node}'.")
                return 99
            ps = [p for p in kf_parents.get(node, []) if p in kf_ids]
            if not ps:
                return 0
            visiting.add(node)
            d = 1 + max(hop_depth(p, visiting) for p in ps)
            visiting.remove(node)
            return d

        for kid in sorted(kf_ids):
            depth = hop_depth(kid, set())
            if 2 < depth < 99:
                errors.append(f"{label} keyframe '{kid}' exceeds max 2-hop star anchor chain (depth={depth}).")

    la = sb.get("lighting_anchor")
    if not isinstance(la, dict):
        errors.append(f"{label} must contain a 'lighting_anchor' object.")
    else:
        anchor_id = la.get("anchor_keyframe_id")
        if not isinstance(anchor_id, str) or anchor_id not in kf_ids:
            errors.append(f"{label} lighting_anchor.anchor_keyframe_id '{anchor_id}' not found in keyframes.")

    vids = sb.get("videos")
    vid_ids: set[str] = set()
    vid_item_sum = 0.0
    has_vid_items = False
    if vids is not None and not isinstance(vids, list):
        errors.append(f"{label} videos must be a list.")
        vids = []
    if isinstance(vids, list):
        for idx, v in enumerate(vids):
            if not isinstance(v, dict):
                errors.append(f"{label} videos[{idx}] must be an object.")
                continue
            vid_id = v.get("id")
            if not isinstance(vid_id, str) or not vid_id.strip():
                errors.append(f"{label} videos[{idx}].id must be a non-empty string.")
            elif vid_id.strip() in vid_ids:
                errors.append(f"{label} duplicate video id '{vid_id.strip()}'.")
            else:
                vid_ids.add(vid_id.strip())
            ff = v.get("first_frame")
            if not isinstance(ff, str) or ff not in kf_ids:
                errors.append(f"{label} videos[{idx}].first_frame '{ff}' not found in keyframes.")
            vcap = v.get("capability")
            if not isinstance(vcap, str) or vcap not in VALID_CAPABILITIES:
                errors.append(f"{label} videos[{idx}].capability invalid: {vcap!r}.")
            vprompt = v.get("prompt")
            if not isinstance(vprompt, str) or not vprompt.strip():
                errors.append(f"{label} videos[{idx}].prompt must be a non-empty string.")
            vres = v.get("resolution")
            if isinstance(vres, str) and vres.strip().lower() in NATIVE_HD_VIDEO_RESOLUTIONS and not approved_hd_override:
                errors.append(
                    f"{label} videos[{idx}].resolution '{vres}' requires upscale_plan.approved_native_hd_override=true."
                )
            lf = v.get("last_frame")
            if v.get("capability") == "video.fl2v_physics":
                if not isinstance(lf, str) or not lf.strip():
                    errors.append(f"{label} videos[{idx}] uses video.fl2v_physics and must specify a non-empty last_frame.")
                for mk in ("preferred_model", "model"):
                    mv = v.get(mk)
                    if isinstance(mv, str) and any(tok in mv.strip().lower() for tok in FLASH_NO_LAST_FRAME_MODELS):
                        errors.append(
                            f"{label} videos[{idx}].{mk} '{mv}' cannot be used with video.fl2v_physics (no last_frame lock)."
                        )
            if lf is not None and lf != "":
                if not isinstance(lf, str) or lf not in kf_ids:
                    errors.append(f"{label} videos[{idx}].last_frame '{lf}' not found in keyframes.")
            if "duration_s" in v and (not is_num(v.get("duration_s")) or float(v["duration_s"]) <= 0):
                errors.append(f"{label} videos[{idx}].duration_s must be > 0.")
            if "est_cost" in v and v.get("est_cost") is not None:
                if not is_num(v["est_cost"]) or float(v["est_cost"]) < 0:
                    errors.append(f"{label} videos[{idx}].est_cost must be >= 0.")
                else:
                    has_vid_items = True
                    vid_item_sum += float(v["est_cost"])
            elif mode == "project":
                errors.append(f"{label} project mode requires explicit non-negative numeric videos[{idx}].est_cost.")

        if mode == "project" and len(vids) > 0:
            pvm = sb.get("primary_video_model")
            pvm_valid = isinstance(pvm, str) and bool(pvm.strip()) and pvm.strip() != "auto_from_provider_config"
            if not pvm_valid:
                errors.append(
                    f"{label} project mode requires a concrete primary_video_model (forbids 'auto_from_provider_config')."
                )
            if sb.get("single_model_lock") is not True:
                errors.append(f"{label} project mode requires single_model_lock=true when videos is non-empty.")
            if pvm_valid:
                pvm_s = pvm.strip()
                for idx, v in enumerate(vids):
                    if not isinstance(v, dict):
                        continue
                    exc_ok = (
                        v.get("single_model_exception_approved") is True
                        and isinstance(v.get("single_model_exception_reason"), str)
                        and bool(v["single_model_exception_reason"].strip())
                    )
                    shot_models = [
                        (mk, v.get(mk))
                        for mk in ("preferred_model", "model")
                        if mk in v and v.get(mk) is not None
                    ]
                    if not shot_models:
                        if not exc_ok:
                            errors.append(
                                f"{label} project mode videos[{idx}] must declare preferred_model or model matching primary_video_model '{pvm_s}'."
                            )
                    else:
                        for mk, mv in shot_models:
                            if not isinstance(mv, str) or mv.strip() != pvm_s:
                                if not exc_ok:
                                    errors.append(
                                        f"{label} videos[{idx}].{mk} ({mv!r}) does not match primary_video_model '{pvm_s}' without approved exception."
                                    )

    if isinstance(bs, dict) and all(is_num(bs.get(k)) for k in ("image_est", "video_est", "audio_est")):
        if has_img_items and abs(img_item_sum - float(bs["image_est"])) > 1e-6:
            errors.append(
                f"{label} budget_summary.image_est ({bs['image_est']}) != sum(keyframes[*].est_cost) ({img_item_sum})."
            )
        if has_vid_items and abs(vid_item_sum - float(bs["video_est"])) > 1e-6:
            errors.append(
                f"{label} budget_summary.video_est ({bs['video_est']}) != sum(videos[*].est_cost) ({vid_item_sum})."
            )
        audio_items = [
            sb.get(k)
            for k in ("voiceover", "bgm")
            if isinstance(sb.get(k), dict) and sb[k].get("enabled") is not False and "est_cost" in sb[k]
        ]
        if audio_items and all(is_num(x.get("est_cost")) for x in audio_items):
            aud_sum = sum(float(x["est_cost"]) for x in audio_items)
            if abs(aud_sum - float(bs["audio_est"])) > 1e-6:
                errors.append(
                    f"{label} budget_summary.audio_est ({bs['audio_est']}) != sum(enabled voiceover/bgm est_cost) ({aud_sum})."
                )
        elif not audio_items and float(bs["audio_est"]) > 1e-6:
            errors.append(f"{label} budget_summary.audio_est ({bs['audio_est']}) must be 0 when voiceover and bgm are disabled.")

    prompt_blobs = [str(kf.get("prompt", "")) for kf in (kfs or []) if isinstance(kf, dict)] + [
        f"{v.get('prompt', '')}\n{v.get('fallback_prompt', '')}" for v in (vids or []) if isinstance(v, dict)
    ]
    joined = "\n".join(prompt_blobs)
    for pat in BANNED_PROMPT_PATTERNS:
        m = pat.search(joined)
        if m:
            errors.append(f"{label} prompt contains banned stem: '{m.group(0)}'.")
    if not any("porcelain" in e.lower() for e in errors):
        m_porc = PORCELAIN_MATERIAL_WARN_PATTERN.search(joined)
        if m_porc:
            warnings.append(
                f"{label} prompt contains bare '{m_porc.group(0)}' (allowed only when describing real ceramic product, forbidden for skin/texture)."
            )


def _validate_assembly(
    asm: object,
    errors: list[str],
    warnings: list[str],
    label: str = "assembly_spec.template.json",
    *,
    allow_post_exec: bool = False,
    kit_mod: Any = None,
) -> dict[str, Any]:
    """Single-source assembly validator delegating structural & timeline checks to postprod_kit.analyze_assembly_spec()."""
    kit = kit_mod if kit_mod is not None else postprod_kit
    if kit is None or not hasattr(kit, "analyze_assembly_spec"):
        errors.append(f"{label} cannot be validated without target postprod_kit.analyze_assembly_spec().")
        return {"valid": False, "errors": ["Missing target postprod_kit"], "warnings": []}
    plan = kit.analyze_assembly_spec(asm, allow_post_exec=allow_post_exec)
    for e in plan.get("errors", []):
        errors.append(f"{label} {e}" if not str(e).startswith(label) else str(e))
    for w in plan.get("warnings", []):
        warnings.append(f"{label} {w}" if not str(w).startswith(label) else str(w))

    if isinstance(asm, dict) and isinstance(asm.get("overlays"), list):
        for ov in asm["overlays"]:
            if not isinstance(ov, dict):
                continue
            for field in ("text", "headline", "button_text"):
                val = str(ov.get(field, "") or "")
                for pat in NARROW_TEMPLATE_COPY_PATTERNS:
                    m = pat.search(val)
                    if m:
                        errors.append(
                            f"{label} overlay '{ov.get('id')}' {field} contains banned template phrase: '{m.group(0)}'."
                        )
                if allow_post_exec and ov.get("enabled", True) is not False:
                    pm = PLACEHOLDER_COPY_RE.search(val)
                    if pm:
                        errors.append(
                            f"{label} overlay '{ov.get('id')}' {field} contains unreplaced placeholder: '{pm.group(0)}'."
                        )
    return plan


def _validate_provider_config(pc: object, errors: list[str], label: str = "provider_config.template.json") -> None:
    if not isinstance(pc, dict):
        errors.append(f"{label} must be a JSON object.")
        return

    bg = pc.get("budget_guard")
    if not isinstance(bg, dict):
        errors.append(f"{label} must contain a 'budget_guard' object.")
    else:
        if bg.get("require_user_approval_before_paid_run") is not True:
            errors.append(
                f"{label} budget_guard.require_user_approval_before_paid_run must strictly be boolean true."
            )
        max_att = bg.get("max_generation_attempts_per_shot", bg.get("max_retries_per_shot"))
        if not is_strict_int(max_att) or not (1 <= max_att <= 3):
            errors.append(f"{label} budget_guard max attempts/retries per shot must be int in [1, 3], got {max_att!r}.")
        stop_fail = bg.get("stop_after_consecutive_same_spot_failures")
        if not is_strict_int(stop_fail) or not (1 <= stop_fail <= 2):
            errors.append(f"{label} budget_guard.stop_after_consecutive_same_spot_failures must be int in [1, 2], got {stop_fail!r}.")
        cap_mult = bg.get("default_cap_multiplier")
        if not is_num(cap_mult) or float(cap_mult) < 1.0:
            errors.append(f"{label} budget_guard.default_cap_multiplier must be >= 1.0, got {cap_mult!r}.")

    providers = pc.get("providers")
    if not isinstance(providers, dict) or not providers:
        errors.append(f"{label} must contain a non-empty 'providers' object.")
        return
    declared = set(providers.keys())
    sandbox_only = {k for k, v in providers.items() if isinstance(v, dict) and v.get("sandbox_probe_only") is True}

    for k, v in providers.items():
        if isinstance(v, dict):
            if v.get("overflow_to_paid_when_busy") is True and v.get("require_approval_before_paid_overflow") is not True:
                errors.append(
                    f"{label} providers['{k}'].overflow_to_paid_when_busy=true requires require_approval_before_paid_overflow=true."
                )
            if isinstance(v.get("error_classification_precedence"), list):
                prec = v["error_classification_precedence"]
                if "safety_policy" in prec and "invalid_input" in prec and prec.index("safety_policy") > prec.index("invalid_input"):
                    errors.append(f"{label} providers['{k}'] must rank 'safety_policy' before 'invalid_input'.")

    cb = pc.get("capability_bindings")
    if not isinstance(cb, dict) or not cb:
        errors.append(f"{label} must contain a non-empty 'capability_bindings' object.")
        return
    for cap, bindings in cb.items():
        if not isinstance(bindings, list) or not bindings:
            errors.append(f"{label} capability_bindings['{cap}'] must be a non-empty array.")
            continue
        for entry in bindings:
            if not isinstance(entry, str) or not entry.strip():
                errors.append(f"{label} capability_bindings['{cap}'] entries must be non-empty strings.")
                continue
            prefix = entry.split(":", 1)[0]
            if prefix not in declared:
                errors.append(f"{label} capability_bindings['{cap}'] references undeclared provider '{prefix}'.")
            if prefix in sandbox_only and cap != "video.sandbox_probe":
                errors.append(
                    f"{label} sandbox_probe_only provider '{prefix}' used outside 'video.sandbox_probe' (found in '{cap}')."
                )


def _validate_storyboard_assembly_consistency(
    sb: dict[str, Any],
    asm: dict[str, Any],
    asm_plan: dict[str, Any],
    errors: list[str],
) -> None:
    """Enforce internal consistency between storyboard and assembly_spec."""
    if sb.get("video_id") != asm.get("video_id"):
        errors.append(
            f"Template mismatch: storyboard.video_id ({sb.get('video_id')!r}) != assembly_spec.video_id ({asm.get('video_id')!r})."
        )
    out = asm.get("output", {})
    if isinstance(out, dict):
        if sb.get("target_fps") != out.get("fps"):
            errors.append(f"Template mismatch: storyboard.target_fps ({sb.get('target_fps')}) != assembly_spec.output.fps ({out.get('fps')}).")
        exp_res = f"{out.get('width')}x{out.get('height')}"
        if sb.get("target_resolution") != exp_res:
            errors.append(f"Template mismatch: storyboard.target_resolution ({sb.get('target_resolution')!r}) != {exp_res!r}.")
    if sb.get("audio_mode") != asm.get("audio_mode"):
        errors.append(f"Template mismatch: storyboard.audio_mode ({sb.get('audio_mode')!r}) != assembly_spec.audio_mode ({asm.get('audio_mode')!r}).")

    tdur = sb.get("target_duration_s")
    pdur = asm_plan.get("total_dur_s")
    if is_num(tdur) and is_num(pdur) and abs(float(tdur) - float(pdur)) > 1e-6:
        errors.append(f"Template mismatch: storyboard.target_duration_s ({tdur}) != assembly planned duration ({pdur}).")

    # Verify web_recording slices in assembly_spec fit storyboard.web_clips declared slices.
    slice_windows: dict[str, list[tuple[float, float]]] = {}
    for wc in sb.get("web_clips") or []:
        if isinstance(wc, dict) and isinstance(wc.get("src"), str):
            wins: list[tuple[float, float]] = slice_windows.setdefault(wc["src"], [])
            for sl in wc.get("slices") or []:
                if isinstance(sl, dict) and is_num(sl.get("dur_s")):
                    sl_in = float(sl.get("in_s", 0.0)) if is_num(sl.get("in_s")) else 0.0
                    wins.append((sl_in, sl_in + float(sl["dur_s"])))

    # Verify ai_clip trim bounds against storyboard.videos[*].duration_s.
    all_video_ids: set[str] = set()
    video_durs: dict[str, float] = {}
    for v in sb.get("videos") or []:
        if isinstance(v, dict) and isinstance(v.get("id"), str) and v["id"].strip():
            vid_k = v["id"].strip()
            all_video_ids.add(vid_k)
            if is_num(v.get("duration_s")):
                video_durs[vid_k] = float(v["duration_s"])

    tl = asm_plan.get("timeline", [])
    for idx, seg in enumerate(asm.get("segments") or []):
        if not isinstance(seg, dict):
            continue
        stype = seg.get("source_type")
        consumed = tl[idx]["src_consumed_s"] if idx < len(tl) else float(seg.get("dur_s", 0)) * float(seg.get("speed", 1))
        seg_in = float(seg.get("in_s", 0.0)) if is_num(seg.get("in_s")) else 0.0
        seg_end = seg_in + consumed
        if stype == "web_recording":
            p = str(seg.get("path", ""))
            if p not in slice_windows:
                errors.append(
                    f"Template mismatch: assembly_spec segment '{seg.get('seg_id')}' references undeclared web_recording '{p}'."
                )
            elif not any(w0 - 1e-6 <= seg_in and seg_end <= w1 + 1e-6 for w0, w1 in slice_windows[p]):
                errors.append(
                    f"Template mismatch: assembly_spec segment '{seg.get('seg_id')}' range [{seg_in:.3f}s, {seg_end:.3f}s] "
                    f"is not covered by any declared slice in storyboard.web_clips for '{p}' ({slice_windows[p]})."
                )
        elif stype == "ai_clip":
            vid_ref = seg.get("storyboard_video_id")
            if vid_ref is not None:
                vid_key = str(vid_ref).strip()
                if not vid_key or vid_key not in all_video_ids:
                    errors.append(
                        f"Template mismatch: assembly_spec segment '{seg.get('seg_id')}' references missing storyboard_video_id '{vid_ref}'."
                    )
                elif vid_key in video_durs and seg_end > video_durs[vid_key] + 1e-6:
                    errors.append(
                        f"Template mismatch: assembly_spec segment '{seg.get('seg_id')}' ai_clip range "
                        f"[{seg_in:.3f}s, {seg_end:.3f}s] exceeds storyboard video '{vid_key}' duration_s ({video_durs[vid_key]:.3f}s)."
                    )
            else:
                stem = Path(str(seg.get("path", ""))).stem
                if stem in video_durs and seg_end > video_durs[stem] + 1e-6:
                    errors.append(
                        f"Template mismatch: assembly_spec segment '{seg.get('seg_id')}' ai_clip range "
                        f"[{seg_in:.3f}s, {seg_end:.3f}s] exceeds storyboard video '{stem}' duration_s ({video_durs[stem]:.3f}s)."
                    )


def _validate_matched_template_consistency(
    hero: dict[str, Any],
    sb: dict[str, Any],
    asm: dict[str, Any],
    asm_plan: dict[str, Any],
    pc: dict[str, Any],
    errors: list[str],
) -> None:
    """Enforce internal consistency across the 4 bundled canonical example templates ONLY."""
    _validate_storyboard_assembly_consistency(sb, asm, asm_plan, errors)

    hero_ids = {str(it.get("item_id")) for it in (hero.get("items") or []) if isinstance(it, dict) and it.get("item_id")}
    sv_m = (sb.get("sourcing_verification") or {}).get("mode") if isinstance(sb.get("sourcing_verification"), dict) else None
    if sv_m == "non_product_exempt" and hero_ids:
        errors.append("Template mismatch: non_product_exempt storyboard cannot pair with non-empty hero_refs.items.")
    for fid in sb.get("featured_items") or []:
        if fid not in hero_ids:
            errors.append(f"Template mismatch: storyboard.featured_items item '{fid}' missing in hero_refs.template.json.")

    cb = pc.get("capability_bindings") or {}
    req_caps: list[str] = []
    for k in ("voiceover", "bgm"):
        blk = sb.get(k)
        if isinstance(blk, dict) and blk.get("enabled") is True and isinstance(blk.get("capability"), str):
            req_caps.append(blk["capability"])
    for coll in ("keyframes", "videos"):
        for item in sb.get(coll) or []:
            if isinstance(item, dict) and isinstance(item.get("capability"), str):
                req_caps.append(item["capability"])
    for cap in sorted(set(req_caps)):
        if cap not in cb:
            errors.append(f"Template mismatch: storyboard capability '{cap}' not bound in provider_config.template.json.")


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

    if hero_rel in parsed_json_by_rel:
        _validate_hero(parsed_json_by_rel[hero_rel], errors, mode="template")
    if sb_rel in parsed_json_by_rel and target_kit is not None:
        _validate_storyboard(parsed_json_by_rel[sb_rel], errors, warnings, mode="template", kit_mod=target_kit)
    asm_plan: dict[str, Any] = {}
    if asm_rel in parsed_json_by_rel and target_kit is not None:
        asm_plan = _validate_assembly(parsed_json_by_rel[asm_rel], errors, warnings, kit_mod=target_kit)
    if pc_rel in parsed_json_by_rel:
        _validate_provider_config(parsed_json_by_rel[pc_rel], errors)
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
