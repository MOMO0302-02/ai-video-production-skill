#!/usr/bin/env python3
"""Zero-dependency validator for the ai-video-production skill repository.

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
import importlib.util
import json
import math
import os
import re
import sys
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
KIT_PATH = REPO_ROOT / "skill" / "ai-video-production" / "scripts" / "postprod_kit.py"


def _load_postprod_kit() -> Any:
    prev_flag = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("postprod_kit", KIT_PATH)
        if spec is None or spec.loader is None:
            raise ImportError(f"Unable to load postprod_kit from {KIT_PATH}")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    finally:
        sys.dont_write_bytecode = prev_flag


postprod_kit = _load_postprod_kit()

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

REQUIRED_COMPLIANCE_KEYS = {
    "real_product_verified_in_stock",
    "no_fake_ai_web_ui",
    "no_unbranded_white_label_wash",
    "no_unauthorized_pixel_copy",
    "no_secrets_in_files",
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
VALID_TRIGGER_ROUTES = {"private-ops", "ai-video-production", "both", "none"}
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


def load_json_strict(text: str) -> Any:
    return postprod_kit.load_json_strict(text)


def load_local_blocklist(repo_root: Path) -> re.Pattern[str] | None:
    """Optionally load private business terms from gitignored .local-blocklist.txt."""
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


def _validate_trigger_suite(obj: object, errors: list[str]) -> None:
    if not isinstance(obj, list):
        errors.append("evals/trigger_suite.json root must be a JSON array.")
        return
    if len(obj) < 12:
        errors.append(f"evals/trigger_suite.json must contain at least 12 cases (got {len(obj)}).")
    seen_ids: set[str] = set()
    seen_categories: set[str] = set()
    negative_count = 0
    positive_avp_count = 0
    for idx, item in enumerate(obj):
        if not isinstance(item, dict):
            errors.append(f"evals/trigger_suite.json [{idx}] must be an object.")
            continue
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
        if route not in VALID_TRIGGER_ROUTES:
            errors.append(
                f"evals/trigger_suite.json [{idx}].expected_route invalid: {route!r} "
                f"(expected one of {sorted(VALID_TRIGGER_ROUTES)})."
            )
        else:
            if cat == "positive" and route == "ai-video-production":
                positive_avp_count += 1
            elif cat == "negative" and route == "ai-video-production":
                errors.append(
                    f"evals/trigger_suite.json [{idx}] negative case must not route to 'ai-video-production'."
                )
        prompt = item.get("prompt")
        if not isinstance(prompt, str) or not prompt.strip():
            errors.append(f"evals/trigger_suite.json [{idx}].prompt must be a non-empty string.")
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
            f"evals/trigger_suite.json must contain at least 2 positive cases routed to 'ai-video-production' (got {positive_avp_count})."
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


def _parse_ver(ver: object) -> tuple[int, ...] | None:
    if not isinstance(ver, str) or ver not in postprod_kit.VALID_SCHEMA_VERSIONS:
        return None
    return tuple(int(p) for p in ver.split("."))


def _validate_storyboard(
    sb: object,
    errors: list[str],
    warnings: list[str] | None = None,
    *,
    mode: str = "template",
    label: str = "storyboard.template.json",
) -> None:
    if warnings is None:
        warnings = []
    if not isinstance(sb, dict):
        errors.append(f"{label} must be a JSON object.")
        return

    schema_ver = sb.get("schema_version", "1.0")
    ver_tuple = _parse_ver(schema_ver)
    if ver_tuple is None:
        errors.append(f"{label} schema_version must be one of {sorted(postprod_kit.VALID_SCHEMA_VERSIONS)}, got {schema_ver!r}.")
        ver_tuple = (1, 0)

    for req_s in ("video_id", "archetype_or_format", "aspect_ratio", "target_resolution"):
        if not isinstance(sb.get(req_s), str) or not sb[req_s].strip():
            errors.append(f"{label} {req_s} must be a non-empty string.")
    if not is_strict_int(sb.get("target_fps")) or sb["target_fps"] not in postprod_kit.VALID_FPS:
        errors.append(f"{label} target_fps must be one of {sorted(postprod_kit.VALID_FPS)}, got {sb.get('target_fps')!r}.")
    if not is_num(sb.get("target_duration_s")) or float(sb["target_duration_s"]) <= 0:
        errors.append(f"{label} target_duration_s must be > 0.")
    if sb.get("audio_mode") not in postprod_kit.VALID_AUDIO_MODES:
        errors.append(f"{label} audio_mode must be in {sorted(postprod_kit.VALID_AUDIO_MODES)}, got {sb.get('audio_mode')!r}.")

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

    if mode == "project":
        if not isinstance(bt, dict):
            errors.append(f"{label} project mode requires a benchmark_template object (or track='non_product_exempt').")
        elif bt.get("track") != "non_product_exempt":
            if bt.get("pre_shoot_locked") is not True:
                errors.append(f"{label} project mode requires benchmark_template.pre_shoot_locked=true.")
            if bt.get("heat_verified") is not True:
                errors.append(f"{label} project mode requires benchmark_template.heat_verified=true.")
            if bt.get("suitability_status") != "PASS":
                errors.append(f"{label} project mode requires benchmark_template.suitability_status='PASS'.")
            if bt.get("cold_sku_swap_candidate") is not False:
                errors.append(f"{label} project mode requires benchmark_template.cold_sku_swap_candidate=false.")
            src_url = bt.get("source_url")
            if not isinstance(src_url, str) or not src_url.strip():
                errors.append(f"{label} project mode requires non-empty benchmark_template.source_url.")
            elif "example.com" in src_url.lower():
                errors.append(
                    f"{label} project mode forbids placeholder benchmark_template.source_url containing 'example.com'."
                )
            em = bt.get("engagement_metrics")
            views = em.get("views") if isinstance(em, dict) else None
            if not is_strict_int(views) or views <= 0:
                errors.append(
                    f"{label} project mode requires positive integer benchmark_template.engagement_metrics.views."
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
) -> dict[str, Any]:
    """Single-source assembly validator delegating structural & timeline checks to postprod_kit.analyze_assembly_spec()."""
    plan = postprod_kit.analyze_assembly_spec(asm, allow_post_exec=allow_post_exec)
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


def _scan_json_strings_for_paths_and_secrets(
    obj: Any,
    rel_label: str,
    local_bl: re.Pattern[str] | None,
    errors: list[str],
) -> None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            _scan_json_strings_for_paths_and_secrets(v, rel_label, local_bl, errors)
    elif isinstance(obj, list):
        for v in obj:
            _scan_json_strings_for_paths_and_secrets(v, rel_label, local_bl, errors)
    elif isinstance(obj, str):
        for m in SECRET_PATTERN.finditer(obj):
            errors.append(f"Potential plaintext secret '{mask_secret(m.group(0))}' in decoded JSON string of {rel_label}")
        for m in HOST_PATH_PATTERN.finditer(obj):
            errors.append(f"Potential host path '{m.group(0)}' in decoded JSON string of {rel_label}")
        if local_bl is not None:
            for m in local_bl.finditer(obj):
                errors.append(f"Blocked private term '{mask_secret(m.group(0))}' in decoded JSON string of {rel_label}")


def validate_repo(repo_root: Path) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []

    skill_dir = repo_root / "skill" / "ai-video-production"
    skill_md = skill_dir / "SKILL.md"
    if not skill_md.exists():
        return [f"Missing SKILL.md at {skill_md}"], warnings

    # 1. Frontmatter & lean line/char budget
    raw = skill_md.read_text(encoding="utf-8")
    lines = raw.splitlines()
    if len(lines) > 500:
        errors.append(f"SKILL.md exceeds hard 500-line limit ({len(lines)} lines).")
    elif len(lines) > 80:
        warnings.append(f"SKILL.md is {len(lines)} lines (recommended <= 80).")
    if len(raw) > 4200:
        warnings.append(f"SKILL.md is {len(raw)} chars (recommended <= 4200 for lean context).")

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

    parsed_templates: dict[str, object] = {}
    parsed_rel: dict[str, str] = {}
    for jf in json_files:
        try:
            obj = load_json_strict(jf.read_text(encoding="utf-8"))
            parsed_templates[jf.name] = obj
            parsed_rel[jf.name] = str(jf.relative_to(repo_root))
        except (ValueError, json.JSONDecodeError) as exc:
            errors.append(f"Invalid JSON in {jf.relative_to(repo_root)}: {exc}")

    if "evals.json" in parsed_templates:
        _validate_evals(parsed_templates["evals.json"], errors)
    if "trigger_suite.json" in parsed_templates:
        _validate_trigger_suite(parsed_templates["trigger_suite.json"], errors)

    # 4. Strict template contracts
    for req_name in (
        "hero_refs.template.json",
        "storyboard.template.json",
        "assembly_spec.template.json",
        "provider_config.template.json",
    ):
        if req_name not in parsed_templates:
            errors.append(f"Missing or unparseable required template: {req_name}.")

    if "hero_refs.template.json" in parsed_templates:
        _validate_hero(parsed_templates["hero_refs.template.json"], errors, mode="template")
    if "storyboard.template.json" in parsed_templates:
        _validate_storyboard(parsed_templates["storyboard.template.json"], errors, warnings, mode="template")
    asm_plan: dict[str, Any] = {}
    if "assembly_spec.template.json" in parsed_templates:
        asm_plan = _validate_assembly(parsed_templates["assembly_spec.template.json"], errors, warnings)
    if "provider_config.template.json" in parsed_templates:
        _validate_provider_config(parsed_templates["provider_config.template.json"], errors)

    if all(
        isinstance(parsed_templates.get(k), dict)
        for k in ("hero_refs.template.json", "storyboard.template.json", "assembly_spec.template.json", "provider_config.template.json")
    ):
        _validate_matched_template_consistency(
            parsed_templates["hero_refs.template.json"],  # type: ignore[arg-type]
            parsed_templates["storyboard.template.json"],  # type: ignore[arg-type]
            parsed_templates["assembly_spec.template.json"],  # type: ignore[arg-type]
            asm_plan,
            parsed_templates["provider_config.template.json"],  # type: ignore[arg-type]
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
        text = f.read_text(encoding="utf-8", errors="ignore")
        rel_f = f.relative_to(repo_root)
        for m in SECRET_PATTERN.finditer(text):
            errors.append(f"Potential plaintext secret '{mask_secret(m.group(0))}' in {rel_f}")
        for m in HOST_PATH_PATTERN.finditer(text):
            errors.append(f"Potential host path '{m.group(0)}' in {rel_f}")
        if local_bl is not None:
            for m in local_bl.finditer(text):
                errors.append(f"Blocked private term '{mask_secret(m.group(0))}' in {rel_f}")

    for name_key, obj in parsed_templates.items():
        _scan_json_strings_for_paths_and_secrets(obj, parsed_rel[name_key], local_bl, errors)

    # 6. Ensure no evals/ inside distributable skill/
    if (skill_dir / "evals").exists():
        errors.append("Distributable skill/ai-video-production/ must NOT contain an evals/ directory.")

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
    parser.add_argument("--mode", choices=("template", "project"), default="template", help="Pre-execution vs live-project validation mode.")
    args = parser.parse_args()

    single_targets = [
        ("spec", args.spec),
        ("storyboard", args.storyboard),
        ("hero", args.hero),
        ("provider", args.provider),
    ]
    provided = [(k, Path(v)) for k, v in single_targets if v]
    if len(provided) == 1:
        kind, path = provided[0]
        return _validate_single_file(kind, path, args.mode)
    if len(provided) > 1:
        return _validate_project_bundle(provided, args.mode)

    errors, warnings = validate_repo(REPO_ROOT)
    skill_dir = REPO_ROOT / "skill" / "ai-video-production"
    skill_raw = (skill_dir / "SKILL.md").read_text(encoding="utf-8")
    file_count = sum(
        1
        for p in skill_dir.rglob("*")
        if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo", ".tmp") and p.name not in (".DS_Store", "Thumbs.db")
    )
    skill_lines = len(skill_raw.splitlines())

    print(f"Skill root : {skill_dir}")
    print(f"SKILL.md   : {skill_lines} lines ({len(skill_raw)} chars)")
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
