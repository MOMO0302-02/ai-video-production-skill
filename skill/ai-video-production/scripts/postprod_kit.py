#!/usr/bin/env python3
"""Zero-required-dependency post-production environment probe, timeline planner, and media QA CLI.

Subcommands: env | plan | probe | probe-pacing | review-sheet | clip-triage | keyframe-gate | review-gate | scaffold
"""

from __future__ import annotations

import argparse
import array
from collections import deque
import datetime as dt
import hashlib
import importlib.util
import ipaddress
import json
import math
import os
import platform
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import unicodedata
import uuid
from fractions import Fraction
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

VALID_FPS = {24, 25, 30, 60}
VALID_SCHEMA_VERSIONS = {"1.0", "1.1"}
VALID_AUDIO_MODES = {"vo_plus_bgm", "zero_vo_pure_asmr", "cinema_sfx_only", "bgm_plus_foley", "silent_pdp"}
VALID_FRAME_INTERP = {"off", "rife_quarantine"}
VALID_FPS_POLICIES = {"match_master_cfr", "native_24_cfr", "live_action_30_cfr"}
VALID_CAPTION_RENDERERS = {"auto_probe", "pillow_rgba", "pillow_raqm", "libass", "chromium_png", "remotion", "manual_cue_only"}
VALID_LOUDNESS_MODES = {"ebur128_2pass", "ebur128_1pass"}
VALID_BLACK_PROFILES = {"normal", "strict"}
VALID_MOTION_PROFILES = {"standard", "stop_motion_replica", "screen_rec"}
VALID_BACKENDS = {"auto", "pyav", "ffmpeg_cli"}
VALID_STATIC_CARD_SOURCE_TYPES = {"still_card", "spec_card", "end_card", "title_card"}
VALID_SEGMENT_SOURCE_TYPES = {"ai_clip", "web_recording", "live_action", "real_footage", "b_roll", "screen_recording"} | VALID_STATIC_CARD_SOURCE_TYPES
VALID_PROOF_MODES = {"causal", "display"}
VALID_CAUSAL_SUB_VERDICTS = {"PASS", "FAIL", "OCCLUDED"}
STATIC_PAN_ZOOM_MOTION_MODES = {"still_pan_zoom", "static_pan_zoom", "static_zoom", "static_pan", "photo_pan", "ken_burns"}
VALID_CAPABILITIES = {
    "image.realism_reflock", "image.dense_text", "image.brand_commercial",
    "video.i2v_workhorse", "video.fl2v_physics", "video.r2v_multiref", "video.native_audio_cinema", "video.sandbox_probe",
    "audio.tts", "audio.bgm_sfx", "post.local_code",
}
VALID_UPSCALE_MODES = {"native_720p_or_768P", "low_tier_480p_540p_then_postcut_1080P", "approved_native_hd"}
NATIVE_HD_VIDEO_RESOLUTIONS = {"1080p", "1440p", "2k", "4k"}
FLASH_NO_LAST_FRAME_MODELS = ("flash_keyframe", "flash-keyframe", "flash_reference", "flash-reference")
SOURCING_MODES = {"direct_brand_or_store", "cross_market_same_item", "non_product_exempt"}
MIN_BENCHMARK_VIEWS = 10000
PLACEHOLDER_COPY_RE = re.compile(r"\$X\.XX\b|\{\{[^}]*\}\}", re.IGNORECASE)
CJK_OR_THAI_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af\u0e00-\u0e7f]")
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
PLACEHOLDER_HOSTS = {"example.com", "example.org", "example.net", "test.com", "foo.com", "bar.com", "placeholder.com", "dummy.com", "fake.com", "sample.com", "domain.com", "yourstore.com", "mystore.com", "localhost"}
SHORTENER_HOSTS = {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly", "rb.gy", "cutt.ly", "shorturl.at", "rebrand.ly", "amzn.to", "tb.cn", "e.tb.cn", "m.tb.cn", "qr.1688.com", "dwz.cn", "suo.im", "vm.tiktok.com", "vt.tiktok.com"}
SEARCH_ENGINE_HOSTS = {"google.com", "bing.com", "baidu.com", "yahoo.com", "duckduckgo.com", "yandex.com", "sogou.com"}
NON_DETAIL_PATH_SEGMENTS = {"search", "s", "find", "query", "browse", "category", "categories", "catalog", "collection", "collections", "tag", "tags", "explore", "discover", "results", "home", "index", "cart", "checkout", "login", "account"}
MULTI_LEVEL_NON_DETAIL_SEGMENTS = {"search", "find", "query", "results", "category", "categories", "collection", "collections", "catalog", "discover", "explore", "cart", "checkout", "login", "account", "search-results", "search_results"}
LOCALE_SEGMENT_RE = re.compile(r"^[a-z]{2}(?:-[a-z]{2,4})?$")
HOST_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
SYNTHETIC_URL_TOKEN_RE = re.compile(r"(?:^|[_-])(placeholder|local[_-]?ref|fake|dummy|mock|unverified|tbd|todo)(?:$|[_-])", re.IGNORECASE)
PROJECT_VERIFICATION_ERROR_MARKERS = (
    "verified_product_source_url", "verified_at", "pre_shoot_locked", "heat_verified",
    "suitability_status='PASS'", "benchmark_template.source_url", "engagement_metrics.views",
)
PLATFORM_EXACT_HOSTS: dict[str, set[str]] = {
    "tiktok": {"tiktok.com"}, "instagram": {"instagram.com"}, "instagram_reels": {"instagram.com"},
    "facebook": {"facebook.com", "fb.watch"}, "facebook_reels": {"facebook.com", "fb.watch"},
    "youtube": {"youtube.com", "youtu.be"}, "youtube_shorts": {"youtube.com", "youtu.be"},
    "douyin": {"douyin.com", "iesdouyin.com"}, "xiaohongshu": {"xiaohongshu.com"},
    "rednote": {"xiaohongshu.com"}, "etsy": {"etsy.com"},
}
PLATFORM_HOST_PATTERNS: dict[str, re.Pattern[str]] = {
    "amazon": re.compile(r"^(?:[a-z0-9-]+\.)*amazon\.[a-z]{2,3}(?:\.[a-z]{2})?$"),
    "shopee": re.compile(r"^(?:[a-z0-9-]+\.)*shopee\.[a-z]{2,3}(?:\.[a-z]{2})?$"),
    "lazada": re.compile(r"^(?:[a-z0-9-]+\.)*lazada\.[a-z]{2,3}(?:\.[a-z]{2})?$"),
    "shein": re.compile(r"^(?:[a-z0-9-]+\.)*shein\.[a-z]{2,3}(?:\.[a-z]{2})?$"),
}
PRODUCT_REF_IMAGE_RE = re.compile(r"(?:^|[/\\_-])(?:sku[_-]?\d+|product[_-]|merch[_-]|packshot|retail[_-]?box|hero[_-]?ref)", re.IGNORECASE)
SEARCH_QUERY_KEYS = {"k", "q", "query", "keyword", "keywords", "search", "search_query", "wd"}
PLACEHOLDER_FEATURES = {"tbd", "todo", "same", "match", "ok", "n/a", "none", "placeholder", "待补充"}

TARGET_FILTERS = ("loudnorm", "ebur128", "ass", "subtitles", "drawtext", "overlay")
COMPLEX_SCRIPT_RE = re.compile(r"[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\u0E00-\u0E7F]")
FORBIDDEN_NON_CTA_OVERLAY_STYLES = {"dark_box", "black_box", "dark_pill_box", "solid_dark_box"}
MAX_REVIEW_SAMPLES = 600
MAX_REVIEW_PAIRS_PER_PAGE = 6
MAX_TAIL_RING_ITEMS = 128
REVIEW_TAIL_HOLDBACK_S = 0.35
FRAMING_PROBE_ALGORITHM_VERSION = "1.0.0"
FRAMING_PROBE_WORK_MAX_DIM = 360
DEFAULT_LIVE_MODEL_PROBE_MAX_AGE_HOURS = 24.0

TIER_A_COMPLEXITY_FLAGS = frozenset({
    "precision_latch", "magnetic_mount", "dense_text_embroidery", "multi_button",
    "complex_hand_interaction", "hinge_rotation", "rigid_geometry_lock",
})
TIER_C_COMPLEXITY_FLAGS = frozenset({
    "multi_step_disassembly", "transparent_refraction", "micro_engraving",
    "manual_clip_threading", "manual_zipper_demo", "strong_manual_physical_demo", "precision_tool_assembly",
})
STRONG_MANUAL_INTERACTION_FLAGS = frozenset({
    "manual_clip_threading", "manual_zipper_demo", "strong_manual_physical_demo", "precision_tool_assembly",
})
LOW_CAPABILITY_VIDEO_MODEL_PREFIXES = (
    "free_pool", "free-", "minimax-h3", "h3-", "grok-imagine-video", "google/gemini-omni",
    "omni-1.2", "muse/", "muse-video", "kling-4.0/flash", "bytedance/seedance-2-5-flash",
    "bytedance/seedance-2-6-flash", "bytedance/seedance-2-mini", "seedance-2.5-flash",
    "seedance-2.6-flash", "seedance-2-mini", "ltx/2-5-fast", "wan/", "wan-",
)
FLAGSHIP_VIDEO_MODEL_PREFIXES = (
    "kling-4.0/keyframe", "kling-4.0/reference", "kling-4.5", "happywan",
    "bytedance/seedance-2-6", "seedance-2.6-official", "ltx/2-5-pro", "vidu-q4", "pixverse-v7", "veo-3-1",
)
NON_AI_VIDEO_SOURCES = frozenset({
    "local", "screen_rec", "screen_recording", "web_recording", "real_shoot", "live_action",
    "real_footage", "photo_carousel", "still_card", "spec_card", "end_card", "title_card", "video/upscale", "none",
})


def _matches_model_prefix(model_norm: str, prefixes: tuple[str, ...]) -> bool:
    return any(
        model_norm.startswith(p) if p.endswith(("/", "-"))
        else (model_norm == p or model_norm.startswith((p + "-", p + "/", p + "_")))
        for p in prefixes
    )


def classify_video_model_tier(model: str, *, explicit_tier: str | None = None, free_pool: bool = False) -> str:
    if explicit_tier is not None and str(explicit_tier).strip():
        et = str(explicit_tier).strip().lower()
        if et in ("a", "tier_a", "flagship", "high"):
            return "A"
        if et in ("b", "tier_b", "workhorse", "low", "low_cost", "free", "free_pool"):
            return "B"
        if et in ("non_ai", "real_shoot", "screen_rec", "screen_recording", "photo_carousel", "c", "tier_c"):
            return "NON_AI"
    m = str(model or "").strip().lower()
    if not m or m in NON_AI_VIDEO_SOURCES:
        return "NON_AI"
    if free_pool or _matches_model_prefix(m, LOW_CAPABILITY_VIDEO_MODEL_PREFIXES) or "-flash" in m or "/flash-" in m:
        return "B"
    return "A" if _matches_model_prefix(m, FLAGSHIP_VIDEO_MODEL_PREFIXES) else "UNKNOWN"


def check_model_capability_match(
    model: str,
    *,
    complexity_flags: object = None,
    task_tier: object = None,
    model_tier: object = None,
    free_pool: bool = False,
    allow_tier_c_ai_video: bool = False,
    has_real_human_footage: bool = False,
) -> tuple[bool, list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    norm_flags: set[str] = set()
    if complexity_flags is not None:
        if isinstance(complexity_flags, (list, tuple, set)):
            norm_flags = {s for it in complexity_flags if (s := str(it or "").strip().lower())}
        elif isinstance(complexity_flags, dict):
            norm_flags = {s for k, v in complexity_flags.items() if v is True and (s := str(k or "").strip().lower())}
        else:
            return False, [f"UNDERPOWERED_MODEL_FOR_TASK: invalid complexity_flags type {type(complexity_flags).__name__}."], warnings

    eff_tier = ""
    if task_tier is not None and str(task_tier).strip():
        rt = str(task_tier).strip().upper()
        if rt in ("A", "TIER_A", "B", "TIER_B", "C", "TIER_C"):
            eff_tier = rt[-1]
        else:
            return False, [f"UNDERPOWERED_MODEL_FOR_TASK: invalid task_tier {task_tier!r} (expected A/B/C)."], warnings

    m_tier = classify_video_model_tier(model, explicit_tier=(str(model_tier) if model_tier is not None else None), free_pool=free_pool)
    matched_a = sorted(norm_flags & TIER_A_COMPLEXITY_FLAGS)
    matched_c = sorted(norm_flags & TIER_C_COMPLEXITY_FLAGS)
    matched_manual = sorted(norm_flags & STRONG_MANUAL_INTERACTION_FLAGS)

    if matched_manual and m_tier != "NON_AI" and not has_real_human_footage and not allow_tier_c_ai_video:
        return False, [f"UNDERPOWERED_MODEL_FOR_TASK: strong manual physical interaction ({matched_manual}) without real human footage is forbidden on pure AI video ({model!r}); route directly to real-shot photo carousel or real-shoot + local motion."], warnings
    if eff_tier == "C" or matched_c:
        if m_tier == "NON_AI":
            return True, errors, warnings
        if m_tier == "B":
            return False, [f"UNDERPOWERED_MODEL_FOR_TASK: Tier C complexity ({matched_c or ['task_tier=C']}) is forbidden on low-capability model {model!r}; route directly to real-shot carousel or real screen recording."], warnings
        if eff_tier == "C" and not allow_tier_c_ai_video:
            return False, [f"UNDERPOWERED_MODEL_FOR_TASK: task_tier='C' mandates real-shot carousel or real screen recording; AI video model {model!r} blocked without allow_tier_c_ai_video=true."], warnings
        if matched_c and not allow_tier_c_ai_video:
            warnings.append(f"Tier C complexity flags {matched_c} on {model!r} carry high retry risk; prefer direct real-shot carousel or screen recording.")
    if (eff_tier == "A" or matched_a) and m_tier == "B":
        return False, [f"UNDERPOWERED_MODEL_FOR_TASK: Tier A complexity ({matched_a or ['task_tier=A']}) requires a flagship engine or direct fallback to real-shot/screen-rec; low-capability model {model!r} is blocked."], warnings
    return not errors, errors, warnings


def validate_live_model_probe(
    probe_source: object,
    *,
    required_models: list[str] | set[str] | None = None,
    max_age_hours: float = DEFAULT_LIVE_MODEL_PROBE_MAX_AGE_HOURS,
    now: dt.datetime | None = None,
    require_present: bool = False,
) -> tuple[bool, list[str]]:
    if probe_source is None or (isinstance(probe_source, str) and not probe_source.strip()):
        return (False, ["STALE_OR_MISSING_LIVE_MODEL_PROBE: missing live_model_probe snapshot."]) if require_present else (True, [])
    if isinstance(probe_source, dict):
        probe_doc = probe_source
    elif isinstance(probe_source, (str, Path)):
        p = Path(probe_source)
        if not p.is_file():
            return False, [f"STALE_OR_MISSING_LIVE_MODEL_PROBE: file not found ({p})."]
        try:
            loaded = load_json_strict(p.read_text(encoding="utf-8"))
        except Exception as exc:
            return False, [f"STALE_OR_MISSING_LIVE_MODEL_PROBE: invalid JSON ({exc})."]
        if not isinstance(loaded, dict):
            return False, ["STALE_OR_MISSING_LIVE_MODEL_PROBE: probe must be a JSON object."]
        probe_doc = loaded
    else:
        return False, [f"STALE_OR_MISSING_LIVE_MODEL_PROBE: invalid probe type {type(probe_source).__name__}."]

    errors: list[str] = []
    ts_raw = next((probe_doc.get(k) for k in ("probed_at", "checked_at", "generated_at", "timestamp") if probe_doc.get(k)), None)
    probed_dt: dt.datetime | None = None
    if isinstance(ts_raw, str) and ts_raw.strip():
        ts_s = ts_raw.strip()
        ts_s = ts_s[:-1] + "+00:00" if ts_s.endswith(("Z", "z")) else ts_s
        try:
            pd = dt.datetime.fromisoformat(ts_s)
            probed_dt = (pd if pd.tzinfo is not None else pd.replace(tzinfo=dt.timezone.utc)).astimezone(dt.timezone.utc)
        except ValueError:
            probed_dt = None
    if probed_dt is None:
        errors.append("STALE_OR_MISSING_LIVE_MODEL_PROBE: missing or invalid probed_at ISO timestamp.")
    else:
        ref_now = (now.astimezone(dt.timezone.utc) if isinstance(now, dt.datetime) and now.tzinfo else (now.replace(tzinfo=dt.timezone.utc) if isinstance(now, dt.datetime) else dt.datetime.now(dt.timezone.utc)))
        age_h = (ref_now - probed_dt).total_seconds() / 3600.0
        if age_h < -1.0:
            errors.append(f"STALE_OR_MISSING_LIVE_MODEL_PROBE: probed_at is in the future ({age_h:.2f}h).")
        elif age_h > float(max_age_hours):
            errors.append(f"STALE_OR_MISSING_LIVE_MODEL_PROBE: snapshot age {age_h:.2f}h exceeds {max_age_hours}h limit.")

    bad_st = ("retired", "offline", "disabled", "deprecated", "unavailable", "error")
    raw_models = next((probe_doc[k] for k in ("models", "available_models", "catalog") if probe_doc.get(k) is not None), None)
    available: set[str] = set()
    if isinstance(raw_models, list):
        for it in raw_models:
            if isinstance(it, str) and it.strip():
                available.add(it.strip().lower())
            elif isinstance(it, dict) and it.get("available") is not False and it.get("enabled") is not False and str(it.get("status") or "").strip().lower() not in bad_st[:5]:
                if mid := str(it.get("id") or it.get("model") or it.get("slug") or it.get("name") or "").strip().lower():
                    available.add(mid)
    elif isinstance(raw_models, dict):
        for mk, mv in raw_models.items():
            tok = str(mk or "").strip().lower()
            if not tok or mv is False:
                continue
            if isinstance(mv, dict) and (mv.get("available") is False or mv.get("enabled") is False or str(mv.get("status") or "").strip().lower() in bad_st):
                continue
            if isinstance(mv, str) and mv.strip().lower() in bad_st:
                continue
            available.add(tok)
    if not available:
        errors.append("STALE_OR_MISSING_LIVE_MODEL_PROBE: models catalog is empty.")
    else:
        for req_m in required_models or []:
            nm = str(req_m or "").strip().lower()
            if nm and classify_video_model_tier(nm) != "NON_AI" and nm not in available:
                errors.append(f"STALE_OR_MISSING_LIVE_MODEL_PROBE: chosen model {nm!r} not in live catalog.")
    return not errors, errors


def _char_advance_px(ch: str, font_size_px: float) -> float:
    if ch.isspace():
        return 0.30 * font_size_px
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 1.0 * font_size_px
    if ch in "ilI1.,;:'|!()[]":
        return 0.32 * font_size_px
    return (0.65 if "A" <= ch <= "Z" else 0.55) * font_size_px


def _estimate_wrapped_lines(text: str, font_size_px: float, max_width_px: float) -> int:
    if not text:
        return 1
    if font_size_px <= 0.0 or max_width_px <= 0.0:
        return max(1, text.count("\n") + 1)
    total = 0
    for para in text.split("\n"):
        if not para:
            total += 1
            continue
        tokens: list[tuple[str, bool]] = []
        buf: list[str] = []
        buf_sp: bool | None = None
        for ch in para:
            is_sp = ch.isspace()
            is_w = not is_sp and unicodedata.east_asian_width(ch) in ("W", "F")
            if is_w:
                if buf:
                    tokens.append(("".join(buf), bool(buf_sp)))
                    buf, buf_sp = [], None
                tokens.append((ch, False))
            elif buf_sp is None or buf_sp == is_sp:
                buf.append(ch)
                buf_sp = is_sp
            else:
                tokens.append(("".join(buf), bool(buf_sp)))
                buf, buf_sp = [ch], is_sp
        if buf:
            tokens.append(("".join(buf), bool(buf_sp)))
        lines, cur_w = 1, 0.0
        for tok, is_sp in tokens:
            tw = sum(_char_advance_px(c, font_size_px) for c in tok)
            if is_sp:
                if cur_w > 0.0:
                    cur_w += tw
                continue
            if cur_w > 0.0 and cur_w + tw <= max_width_px + 1e-6:
                cur_w += tw
            else:
                if cur_w > 0.0:
                    lines += 1
                if tw <= max_width_px + 1e-6:
                    cur_w = tw
                else:
                    extra = max(1, math.ceil(tw / max_width_px))
                    lines += extra - 1
                    rem = tw - (extra - 1) * max_width_px
                    cur_w = rem if rem > 0.0 else max_width_px
        total += lines
    return max(1, total)


def _is_num(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _is_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _safe_float(val: object) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        n = float(val)  # type: ignore[arg-type]
        return n if math.isfinite(n) else None
    except (TypeError, ValueError):
        return None


def _parse_fps_candidates(*candidates: object) -> float | None:
    for cand in candidates:
        if cand is None or isinstance(cand, bool):
            continue
        s = str(cand).strip()
        if not s or s.upper() == "N/A":
            continue
        try:
            if "/" in s:
                n, d = (int(x.strip()) for x in s.split("/", 1))
                val = (n / d) if (n > 0 and d > 0) else 0.0
            else:
                val = float(s)
            if math.isfinite(val) and val > 0:
                return val
        except (ValueError, ZeroDivisionError):
            continue
    return None


def load_json_strict(text: str) -> Any:
    def _no_const(c: str) -> Any:
        raise ValueError(f"Non-standard JSON constant not allowed: {c}")

    def _no_dups(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise ValueError(f"Duplicate JSON key detected: {k!r}")
            out[k] = v
        return out

    return json.loads(text, object_pairs_hook=_no_dups, parse_constant=_no_const)


def _dump_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)


def _has_mod(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _probe_ffmpeg_filters(ffmpeg_bin: str | None) -> dict[str, bool]:
    out = {k: False for k in TARGET_FILTERS}
    if not ffmpeg_bin:
        return out
    try:
        res = subprocess.run([ffmpeg_bin, "-hide_banner", "-filters"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=10, check=False)
        blob = f"{res.stdout}\n{res.stderr}"
        for name in TARGET_FILTERS:
            if re.search(rf"^\s*[T.\w]{{2,}}\s+{re.escape(name)}\s", blob, re.MULTILINE):
                out[name] = True
    except Exception:
        pass
    return out


def _probe_pyav() -> dict[str, Any]:
    info: dict[str, Any] = {"available": False, "version": None, "filters": {k: False for k in TARGET_FILTERS}}
    if not _has_mod("av"):
        return info
    try:
        import av  # type: ignore

        info["available"], info["version"] = True, getattr(av, "__version__", "unknown")
        for name in TARGET_FILTERS:
            try:
                av.filter.Filter(name)
                info["filters"][name] = True
            except Exception:
                info["filters"][name] = False
    except Exception:
        pass
    return info


def _probe_pillow() -> dict[str, Any]:
    info: dict[str, Any] = {"available": False, "version": None, "raqm": False, "freetype": False}
    if not _has_mod("PIL"):
        return info
    try:
        import PIL  # type: ignore
        from PIL import ImageFont, features  # type: ignore

        info["available"], info["version"] = True, getattr(PIL, "__version__", "unknown")
        sup = set(features.get_supported()) if hasattr(features, "get_supported") else set()
        info["raqm"] = bool(features.check("raqm")) if ("raqm" in sup or not sup) else False
        info["freetype"] = bool(features.check("freetype2")) if "freetype2" in sup else (bool(features.check("freetype")) if "freetype" in sup else hasattr(ImageFont, "truetype"))
    except Exception:
        pass
    return info


def _probe_playwright_browser_light() -> bool:
    cands: list[Path] = []
    if (ed := os.environ.get("PLAYWRIGHT_BROWSERS_PATH")) and ed != "0":
        cands.append(Path(ed))
    home = Path.home()
    if sys.platform == "win32":
        if la := os.environ.get("LOCALAPPDATA"):
            cands.append(Path(la) / "ms-playwright")
        cands.append(home / "AppData" / "Local" / "ms-playwright")
    else:
        cands.append(home / ("Library/Caches/ms-playwright" if sys.platform == "darwin" else ".cache/ms-playwright"))
    for base in cands:
        try:
            if base.is_dir() and any(c.is_dir() and c.name.startswith(("chromium", "chromium_headless_shell")) for c in base.iterdir()):
                return True
        except OSError:
            continue
    return any(shutil.which(b) for b in ("chromium", "chromium-browser", "google-chrome", "msedge"))


def collect_env() -> dict[str, Any]:
    ffmpeg_bin, ffprobe_bin, node_bin = shutil.which("ffmpeg"), shutil.which("ffprobe"), shutil.which("node")
    ff_filters, pyav, pillow = _probe_ffmpeg_filters(ffmpeg_bin), _probe_pyav(), _probe_pillow()
    pw_ok = _has_mod("playwright")
    pw_browser = _probe_playwright_browser_light() if pw_ok else False
    has_ass = bool((ffmpeg_bin and ff_filters.get("ass") and ff_filters.get("subtitles")) or (pyav["available"] and pyav["filters"].get("ass")))

    if pillow["available"] and pillow["freetype"]:
        lc_pri, lc_fb = "pillow_rgba", ("libass" if has_ass else "manual_cue_only")
    elif has_ass:
        lc_pri, lc_fb = "libass", "manual_cue_only"
    else:
        lc_pri = lc_fb = "manual_cue_only"

    cx_chain = [n for cond, n in ((pillow["available"] and pillow["raqm"], "pillow_raqm"), (has_ass, "libass"), (pw_ok and pw_browser, "chromium_png")) if cond]
    if cx_chain:
        cx_pri, cx_st = cx_chain[0], "DETECTED_UNVERIFIED"
    elif pw_ok:
        cx_chain, cx_pri, cx_st = ["chromium_png"], "chromium_png", "REQUIRES_PLAYWRIGHT_BROWSER_OR_FAIL_CLOSED"
    else:
        cx_pri, cx_st = "manual_cue_only", "BLOCKED_NO_COMPLEX_SHAPER"

    return {
        "python_version": platform.python_version(), "platform": sys.platform,
        "probe_backend": "pyav" if pyav["available"] else ("ffmpeg_cli" if (ffmpeg_bin and ffprobe_bin) else "none"),
        "ffmpeg_bin": ffmpeg_bin, "ffprobe_bin": ffprobe_bin, "ffmpeg_filters": ff_filters, "pyav": pyav, "pillow": pillow,
        "optional_tools": {"numpy": _has_mod("numpy"), "playwright": pw_ok, "playwright_browser_detected": pw_browser, "faster_whisper": _has_mod("faster_whisper"), "scenedetect": _has_mod("scenedetect"), "node": bool(node_bin)},
        "caption_routing": {
            "apply_before_overlays": True,
            "latin_cjk_vi": {"primary": lc_pri, "fallback": lc_fb, "vietnamese_normalization": "NFC", "vietnamese_min_line_height": 1.30},
            "complex_rtl_thai": {"status": cx_st, "primary": cx_pri, "available_chain": cx_chain, "fail_closed": True, "thai_min_line_height": 1.35, "commercial_license_note": "Prefer HTML/CSS + headless Chromium + PyAV ($0, license-free); Remotion requires a commercial license for teams >3 people."},
        },
    }


def _parse_version_tuple(ver: object) -> tuple[int, ...] | None:
    return tuple(int(p) for p in ver.split(".")) if isinstance(ver, str) and ver in VALID_SCHEMA_VERSIONS else None


def _is_safe_relative_path(raw: object) -> bool:
    if not isinstance(raw, str) or not raw.strip():
        return False
    p = raw.strip()
    return not re.match(r"^[A-Za-z]:", p) and not p.startswith(("/", "\\")) and ".." not in re.split(r"[\\/]+", p)


def _merge_ranges(ranges: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not ranges:
        return []
    ordered = sorted(ranges)
    merged = [ordered[0]]
    for s, e in ordered[1:]:
        if s <= merged[-1][1] + 1e-6:
            merged[-1] = (merged[-1][0], max(merged[-1][1], e))
        else:
            merged.append((s, e))
    return merged


def analyze_assembly_spec(spec: object, *, allow_post_exec: bool = False) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    timeline: list[dict[str, Any]] = []
    if not isinstance(spec, dict):
        return {"valid": False, "errors": ["assembly_spec root must be a JSON object."], "warnings": warnings, "total_dur_s": 0.0, "total_frames": 0, "fps": None, "timeline": timeline}

    mp_val = spec.get("motion_profile")
    if mp_val is not None and (not isinstance(mp_val, str) or mp_val not in VALID_MOTION_PROFILES):
        errors.append(f"motion_profile must be one of {sorted(VALID_MOTION_PROFILES)}, got {mp_val!r}.")

    schema_ver = spec.get("schema_version")
    ver_tuple = _parse_version_tuple(schema_ver)
    if ver_tuple is None:
        errors.append(f"schema_version must be one of {sorted(VALID_SCHEMA_VERSIONS)}, got {schema_ver!r}.")
        ver_tuple = (1, 0)
    sv_str = str(schema_ver)

    if spec.get("delivery_meta") is not None and not isinstance(spec.get("delivery_meta"), dict):
        errors.append("delivery_meta must be a JSON object when provided.")

    audio_mode = spec.get("audio_mode")
    if (ver_tuple >= (1, 1) or audio_mode is not None) and (not isinstance(audio_mode, str) or audio_mode not in VALID_AUDIO_MODES):
        errors.append(f"audio_mode must be in {sorted(VALID_AUDIO_MODES)}, got {audio_mode!r}.")

    out = spec.get("output")
    width = out.get("width") if isinstance(out, dict) else None
    height = out.get("height") if isinstance(out, dict) else None
    fps = out.get("fps") if isinstance(out, dict) else None
    if not isinstance(out, dict):
        errors.append("output must be a JSON object.")
    if not _is_int(width) or width <= 0 or not _is_int(height) or height <= 0:
        errors.append("output.width and output.height must be positive integers.")
        w_val, h_val = 1080, 1920
    else:
        w_val, h_val = width, height
        if w_val * 16 == h_val * 9 and (w_val < 720 or h_val < 1280):
            errors.append(f"9:16 output resolution {w_val}x{h_val} is below minimum 720x1280.")
    if not _is_int(fps) or fps not in VALID_FPS:
        errors.append(f"output.fps must be one of {sorted(VALID_FPS)}, got {fps!r}.")
        fps_calc, fps_valid = 24, False
    else:
        fps_calc, fps_valid = fps, True

    caption_renderer: str | None = None
    if isinstance(out, dict):
        fp = out.get("fps_policy")
        if fp is not None:
            if not isinstance(fp, str) or fp not in VALID_FPS_POLICIES:
                errors.append(f"output.fps_policy must be in {sorted(VALID_FPS_POLICIES)}, got {fp!r}.")
            elif fps_valid and ((fp == "native_24_cfr" and fps_calc != 24) or (fp == "live_action_30_cfr" and fps_calc != 30)):
                errors.append(f"output.fps_policy={fp!r} conflicts with output.fps={fps_calc}.")
        cr = out.get("caption_renderer")
        if cr is not None:
            if not isinstance(cr, str) or cr not in VALID_CAPTION_RENDERERS:
                errors.append(f"output.caption_renderer must be in {sorted(VALID_CAPTION_RENDERERS)}, got {cr!r}.")
            else:
                caption_renderer = cr

    optics = spec.get("optics_profile")
    if not isinstance(optics, dict) or optics.get("apply_before_overlays") is not True or optics.get("disable_artificial_sharpen") is not True:
        errors.append("optics_profile must set apply_before_overlays=true and disable_artificial_sharpen=true.")

    segs = spec.get("segments")
    cum_t, total_frames, seen_sids, seg_recs = Fraction(0), 0, set(), []
    if not isinstance(segs, list) or not segs:
        errors.append("segments must be a non-empty array.")
    else:
        for idx, seg in enumerate(segs):
            if not isinstance(seg, dict):
                errors.append(f"segments[{idx}] must be an object.")
                continue
            raw_sid = seg.get("seg_id")
            if not isinstance(raw_sid, str) or not raw_sid.strip():
                errors.append(f"segments[{idx}].seg_id must be a non-empty string.")
                sid = f"SEG_{idx + 1:02d}"
            else:
                sid = raw_sid.strip()
                if sid in seen_sids:
                    errors.append(f"Duplicate segments seg_id '{sid}'.")
                seen_sids.add(sid)
            if not _is_safe_relative_path(seg.get("path")):
                errors.append(f"segments[{idx}] ({sid}).path must be a non-empty relative path without '..' or drive letters.")
            in_s, dur_s, speed = seg.get("in_s"), seg.get("dur_s"), seg.get("speed")
            if in_s is not None and (not _is_num(in_s) or float(in_s) < 0):
                errors.append(f"segments[{idx}] ({sid}).in_s must be >= 0, got {in_s!r}.")
            if not _is_num(dur_s) or float(dur_s) <= 0:
                errors.append(f"segments[{idx}] ({sid}) dur_s must be > 0, got {dur_s!r}.")
                continue
            if not (_is_num(speed) and 0.90 <= float(speed) <= 1.10):
                errors.append(f"segments[{idx}] ({sid}) speed must be within [0.90, 1.10], got {speed!r}.")
            spd_val = float(speed) if _is_num(speed) else 1.0
            src_dur = seg.get("source_duration_s")
            if src_dur is not None:
                if not _is_num(src_dur) or float(src_dur) <= 0:
                    errors.append(f"segments[{idx}] ({sid}).source_duration_s must be > 0.")
                elif (float(in_s) if _is_num(in_s) else 0.0) + float(dur_s) * spd_val > float(src_dur) + 1e-6:
                    errors.append(f"segments[{idx}] ({sid}) in_s + dur_s*speed exceeds source_duration_s ({float(src_dur):.3f}s).")
            stype, fi = seg.get("source_type"), seg.get("frame_interp")
            if (ver_tuple >= (1, 1) or stype is not None) and (not isinstance(stype, str) or stype not in VALID_SEGMENT_SOURCE_TYPES):
                errors.append(f"segments[{idx}] ({sid}).source_type must be in {sorted(VALID_SEGMENT_SOURCE_TYPES)}, got {stype!r}.")
            if fi is not None and (not isinstance(fi, str) or fi not in VALID_FRAME_INTERP):
                errors.append(f"segments[{idx}] ({sid}) frame_interp must be in {sorted(VALID_FRAME_INTERP)}, got {fi!r}.")
            if stype == "web_recording":
                if fi == "rife_quarantine":
                    errors.append(f"segments[{idx}] ({sid}) web_recording cannot set frame_interp='rife_quarantine'.")
                if _is_num(speed) and float(speed) < 1.0:
                    warnings.append(f"segments[{idx}] ({sid}) web_recording sets speed={spd_val} < 1.0.")
            if seg.get("transition_out") is not None and ver_tuple >= (1, 1):
                warnings.append(f"segments[{idx}] ({sid}) sets transition_out; schema 1.1 prefers single-sided transition_in.")

            next_t = cum_t + Fraction(str(float(dur_s)))
            out_t0, out_t1 = round(float(cum_t), 6), round(float(next_t), 6)
            f0, f1 = int(round(cum_t * fps_calc)), int(round(next_t * fps_calc))
            if f1 - f0 <= 0:
                errors.append(f"segments[{idx}] ({sid}) maps to non-positive frame count ({f1 - f0}) at {fps_calc}fps.")
            timeline.append({"seg_id": sid, "out_t0": out_t0, "out_t1": out_t1, "dur_s": float(dur_s), "speed": spd_val, "src_consumed_s": round(float(dur_s) * spd_val, 6), "frame_start": f0, "frame_end": f1, "frame_count": f1 - f0})
            seg_recs.append({"idx": idx, "seg_id": sid, "source_type": stype, "out_t0": out_t0, "out_t1": out_t1, "transition_in": seg.get("transition_in"), "prev_transition_out": segs[idx - 1].get("transition_out") if idx > 0 and isinstance(segs[idx - 1], dict) else None})
            cum_t, total_frames = next_t, f1
            if idx + 1 < len(segs) and isinstance(segs[idx + 1], dict):
                to, ti = seg.get("transition_out"), segs[idx + 1].get("transition_in")
                if to is not None and ti is not None and str(to) != str(ti):
                    errors.append(f"Boundary conflict between {sid}.transition_out ({to!r}) and next transition_in ({ti!r}).")

    total_dur_s = round(float(cum_t), 6)
    if any(sr["source_type"] == "web_recording" for sr in seg_recs) and h_val > w_val and w_val * 16 != h_val * 9 and (w_val < 720 or h_val < 1280):
        warnings.append(f"Portrait non-9:16 web_recording resolution {w_val}x{h_val} is below 720x1280.")

    def _is_hard_cut_entry(sr: dict[str, Any]) -> bool:
        ti, po = sr["transition_in"], sr["prev_transition_out"]
        return ti == "hard_cut_0f" or (ti is None and po == "hard_cut_0f")

    exempts = spec.get("static_exempt_ranges")
    valid_ex: list[tuple[float, float]] = []
    if exempts is not None:
        if not isinstance(exempts, list):
            errors.append("static_exempt_ranges must be a list of {t0, t1} objects.")
        else:
            for idx, ex in enumerate(exempts):
                if not isinstance(ex, dict) or not _is_num(ex.get("t0")) or not _is_num(ex.get("t1")):
                    errors.append(f"static_exempt_ranges[{idx}] must have numeric t0 and t1.")
                    continue
                et0, et1 = float(ex["t0"]), float(ex["t1"])
                if et0 < 0 or et1 <= et0 or (total_dur_s > 0 and et1 > total_dur_s + 1e-6):
                    errors.append(f"static_exempt_ranges[{idx}] ({et0}..{et1}) out of timeline bounds [0, {total_dur_s}].")
                    continue
                valid_ex.append((et0, et1))
                for sr in seg_recs:
                    if sr["idx"] > 0 and (abs(sr["out_t0"] - et0) <= 1e-3 or (et0 + 1e-3) < sr["out_t0"] < (et1 - 1e-3)):
                        if (sr["transition_in"] is not None and str(sr["transition_in"]) != "hard_cut_0f") or (sr["prev_transition_out"] is not None and str(sr["prev_transition_out"]) != "hard_cut_0f"):
                            errors.append(f"Segment '{sr['seg_id']}' entering static_exempt_ranges[{idx}] must use 'hard_cut_0f'.")
            if valid_ex and total_dur_s > 0:
                if sum(e - s for s, e in _merge_ranges(valid_ex)) >= total_dur_s - 1e-6:
                    errors.append("static_exempt_ranges covers full timeline; full-clip exemption is forbidden.")
                elif seg_recs:
                    if len(valid_ex) > 1:
                        errors.append("static_exempt_ranges allows at most one standalone terminal static card range.")
                    else:
                        et0, et1 = valid_ex[0]
                        sr_last = seg_recs[-1]
                        if (et1 - et0) > 3.0 + 1e-6:
                            errors.append(f"static_exempt_ranges[0] duration {et1 - et0:.3f}s exceeds 3.0s standalone static card limit.")
                        if sr_last["idx"] == 0 or abs(sr_last["out_t0"] - et0) > 1e-3 or abs(sr_last["out_t1"] - et1) > 1e-3:
                            errors.append(f"static_exempt_ranges[0] ({et0}..{et1}) must align strictly to terminal segment '{sr_last['seg_id']}'.")
                        elif sr_last["source_type"] not in VALID_STATIC_CARD_SOURCE_TYPES:
                            errors.append(f"static_exempt_ranges[0] cannot exempt non-static segment '{sr_last['seg_id']}'.")
                        elif not _is_hard_cut_entry(sr_last):
                            errors.append(f"Terminal static card '{sr_last['seg_id']}' must explicitly declare 'hard_cut_0f'.")

    static_segs = [sr for sr in seg_recs if sr["source_type"] in VALID_STATIC_CARD_SOURCE_TYPES]
    if static_segs:
        if len(static_segs) > 1:
            errors.append(f"At most one standalone terminal static card segment is allowed (found {len(static_segs)}).")
        last_idx = len(seg_recs) - 1
        for sr in static_segs:
            if (sr["out_t1"] - sr["out_t0"]) > 3.0 + 1e-6:
                errors.append(f"Static card segment '{sr['seg_id']}' exceeds 3.0s limit.")
            if sr["idx"] == 0 or sr["idx"] != last_idx:
                errors.append(f"Static card segment '{sr['seg_id']}' must be in terminal position.")
            elif not _is_hard_cut_entry(sr):
                errors.append(f"Terminal static card segment '{sr['seg_id']}' must explicitly declare 'hard_cut_0f'.")
            if not any(abs(sr["out_t0"] - et0) <= 1e-3 and abs(sr["out_t1"] - et1) <= 1e-3 for et0, et1 in valid_ex):
                (errors if ver_tuple >= (1, 1) else warnings).append(f"Static card '{sr['seg_id']}' ({sr['out_t0']}..{sr['out_t1']}) has no matching static_exempt_ranges entry.")

    is_9x16 = w_val * 16 == h_val * 9
    max_allowed_w = math.floor(w_val * 0.88) if (h_val <= w_val or (audio_mode == "silent_pdp" and w_val * 4 == h_val * 3)) else math.floor(w_val * 868 / 1080)
    if "overlays" in spec:
        ov_raw = spec.get("overlays")
        if not isinstance(ov_raw, list):
            errors.append("overlays must be a list.")
        else:
            anchor_spans: list[tuple[str, str, float, float]] = []
            for idx, ov in enumerate(ov_raw):
                if not isinstance(ov, dict):
                    errors.append(f"overlays[{idx}] must be an object.")
                    continue
                oid = str(ov.get("id") or f"OVERLAY_{idx + 1:02d}")
                t0, t1 = ov.get("t0"), ov.get("t1")
                t_ok = _is_num(t0) and _is_num(t1) and 0 <= float(t0) < float(t1)
                if not t_ok:
                    errors.append(f"overlay '{oid}' must have 0 <= t0 < t1, got {t0!r}..{t1!r}.")
                elif total_dur_s > 0 and float(t1) > total_dur_s + 1e-6:
                    errors.append(f"overlay '{oid}' t1 ({t1}) exceeds total timeline duration ({total_dur_s}s).")
                for bk in ("enabled", "full_line_backing", "auto_wrap"):
                    if bk in ov and ov[bk] is not None and not isinstance(ov[bk], bool):
                        errors.append(f"overlay '{oid}' {bk} must be a boolean.")
                is_en = ov.get("enabled", True) is not False
                ov_style, flb, aw, fsize = ov.get("style"), ov.get("full_line_backing"), ov.get("auto_wrap"), ov.get("font_size_px")
                if "style" in ov and ov_style is not None and (not isinstance(ov_style, str) or not ov_style.strip()):
                    errors.append(f"overlay '{oid}' style must be a non-empty string.")
                if "font_size_px" in ov and fsize is not None and (not _is_num(fsize) or float(fsize) <= 0):
                    errors.append(f"overlay '{oid}' font_size_px must be a positive finite number.")

                eff_max_w = max_allowed_w
                if (smp := ov.get("safe_margin_pct")) is not None:
                    if not _is_num(smp) or not (5.0 <= float(smp) <= 40.0):
                        errors.append(f"overlay '{oid}' safe_margin_pct ({smp!r}) must be in [5, 40].")
                    else:
                        muw = math.floor(w_val * (1.0 - 2.0 * float(smp) / 100.0))
                        if muw <= 0:
                            errors.append(f"overlay '{oid}' safe_margin_pct leaves no usable width.")
                        else:
                            eff_max_w = min(max_allowed_w, muw)
                mw = ov.get("max_width_px")
                if mw is not None and (not _is_num(mw) or not (0 < float(mw) <= eff_max_w)):
                    errors.append(f"overlay '{oid}' max_width_px ({mw!r}) must be in (0, {eff_max_w}].")

                if (yp := ov.get("y_px")) is not None:
                    if not _is_num(yp) or not (0 <= float(yp) < h_val):
                        errors.append(f"overlay '{oid}' y_px ({yp!r}) must be within [0, {h_val}).")
                    elif is_en:
                        y_min, y_max, atag = (math.ceil(h_val * 156 / 1920), math.floor(h_val * 0.80), "9:16") if is_9x16 else (
                            (math.ceil(h_val * 0.05), math.floor(h_val * 0.88), f"{w_val}x{h_val} portrait") if h_val > w_val else (math.ceil(h_val * 0.05), math.floor(h_val * 0.90), f"{w_val}x{h_val}")
                        )
                        if not (y_min <= float(yp) <= y_max):
                            errors.append(f"overlay '{oid}' {atag} y_px ({yp!r}) violates vertical safe zone [{y_min}, {y_max}].")
                        else:
                            est_fs = float(fsize) if (_is_num(fsize) and float(fsize) > 0) else (64.0 if ov_style in ("native_outline", "bold_callout_badge", "dual_layer_cta_card") else 0.0)
                            if est_fs > 0:
                                wrap_w = float(mw) if (_is_num(mw) and float(mw) > 0) else float(eff_max_w)
                                est_l = max(2, _estimate_wrapped_lines(str(ov.get("headline") or ""), est_fs, wrap_w) + _estimate_wrapped_lines(str(ov.get("button_text") or ""), est_fs, wrap_w)) if ov_style == "dual_layer_cta_card" else _estimate_wrapped_lines(str(ov.get("text") or ""), est_fs, wrap_w)
                                if float(yp) + est_fs * 1.2 * est_l > y_max + 1e-6:
                                    errors.append(f"overlay '{oid}' {atag} bottom overflows vertical safe zone ceiling {y_max}px.")

                is_cta = ov_style == "dual_layer_cta_card"
                if is_en and not is_cta:
                    if isinstance(ov_style, str) and ov_style.strip().lower() in FORBIDDEN_NON_CTA_OVERLAY_STYLES:
                        errors.append(f"overlay '{oid}' non-CTA subtitle forbids dark box style {ov_style!r}; use 'native_outline' or 'none'.")
                    if flb is True:
                        errors.append(f"overlay '{oid}' non-CTA subtitle forbids full_line_backing=true.")
                if ov_style in ("native_outline", "bold_callout_badge") or (is_cta and is_en):
                    if aw is not True or not _is_num(mw) or not (0 < float(mw) <= eff_max_w):
                        errors.append(f"overlay '{oid}' {ov_style} must set auto_wrap=true and 0 < max_width_px <= {eff_max_w}.")
                if is_cta and is_en:
                    scrim = ov.get("backdrop_scrim")
                    if scrim is None:
                        (errors if ver_tuple >= (1, 1) else warnings).append(f"overlay '{oid}' enabled dual_layer_cta_card requires backdrop_scrim.")
                    elif isinstance(scrim, str):
                        if not scrim.strip():
                            errors.append(f"overlay '{oid}' backdrop_scrim string must be non-empty.")
                    elif isinstance(scrim, dict):
                        if scrim.get("enabled") is not True:
                            errors.append(f"overlay '{oid}' backdrop_scrim.enabled must be true.")
                        if (op := scrim.get("opacity")) is not None and (not _is_num(op) or not (0.60 <= float(op) <= 1.0)):
                            errors.append(f"overlay '{oid}' backdrop_scrim.opacity ({op!r}) must be in [0.60, 1.0].")
                    else:
                        errors.append(f"overlay '{oid}' backdrop_scrim must be an object or non-empty string.")
                if caption_renderer == "pillow_rgba" and is_en and COMPLEX_SCRIPT_RE.search(" ".join(str(ov.get(k, "") or "") for k in ("text", "headline", "button_text"))):
                    errors.append(f"overlay '{oid}' contains Arabic/Thai complex script incompatible with caption_renderer='pillow_rgba'.")
                if is_en and t_ok and isinstance(ov.get("safe_zone_anchor"), str) and ov["safe_zone_anchor"].strip():
                    anc = ov["safe_zone_anchor"]
                    for pid, panc, pt0, pt1 in anchor_spans:
                        if panc == anc and max(float(t0), pt0) < min(float(t1), pt1) - 1e-6:
                            warnings.append(f"Enabled overlays '{pid}' and '{oid}' share safe_zone_anchor='{anc}' with overlapping times.")
                    anchor_spans.append((oid, anc, float(t0), float(t1)))

    am = spec.get("audio_mix")
    if not isinstance(am, dict):
        errors.append("audio_mix must be an object.")
    else:
        if am.get("whisper_phantom_speech_checked") is not None and not isinstance(am["whisper_phantom_speech_checked"], bool):
            errors.append("audio_mix.whisper_phantom_speech_checked must be a boolean.")
        if am.get("loudness_mode") is not None and (not isinstance(am["loudness_mode"], str) or am["loudness_mode"] not in VALID_LOUDNESS_MODES):
            errors.append(f"audio_mix.loudness_mode must be in {sorted(VALID_LOUDNESS_MODES)}.")
        has_lufs, has_rms = am.get("target_lufs_i") is not None, am.get("target_rms_dbfs") is not None
        if has_lufs and has_rms:
            errors.append("audio_mix cannot set both target_lufs_i and target_rms_dbfs.")
        if has_lufs and (not _is_num(am["target_lufs_i"]) or not (-18.0 <= float(am["target_lufs_i"]) <= -13.0)):
            errors.append(f"audio_mix.target_lufs_i must be within [-18.0, -13.0], got {am['target_lufs_i']!r}.")
        if ver_tuple >= (1, 1) and audio_mode != "silent_pdp" and not has_lufs:
            errors.append("schema 1.1 requires audio_mix.target_lufs_i unless audio_mode='silent_pdp'.")
        if audio_mode != "silent_pdp":
            if am.get("sample_rate") is not None and (not _is_int(am["sample_rate"]) or am["sample_rate"] != 48000):
                errors.append(f"audio_mix.sample_rate must be 48000 Hz, got {am['sample_rate']!r}.")
            if am.get("channels") is not None and (not _is_int(am["channels"]) or am["channels"] not in (1, 2)):
                errors.append(f"audio_mix.channels must be 1 or 2, got {am['channels']!r}.")
            if not _is_num(am.get("true_peak_ceiling_dbtp")) or float(am["true_peak_ceiling_dbtp"]) > -2.0:
                errors.append(f"audio_mix.true_peak_ceiling_dbtp must be <= -2.0, got {am.get('true_peak_ceiling_dbtp')!r}.")
            if (pre_tp := am.get("pre_encode_true_peak_ceiling_dbtp")) is not None and (not _is_num(pre_tp) or float(pre_tp) > -3.5):
                errors.append(f"audio_mix.pre_encode_true_peak_ceiling_dbtp must be finite and <= -3.5, got {pre_tp!r}.")
            if (rt := am.get("room_tone_dbfs")) is not None:
                if not _is_num(rt) or not (-62.0 <= float(rt) <= -40.0):
                    errors.append(f"audio_mix.room_tone_dbfs must be within [-62.0, -40.0] dBFS.")
                elif not (-56.0 <= float(rt) <= -48.0):
                    warnings.append(f"audio_mix.room_tone_dbfs ({rt} dBFS) is outside recommended [-56.0, -48.0] dBFS window.")
        for list_k, is_dict_item in (("foley_inserts", True), ("soft_tap_times_s", False)):
            if (vals := am.get(list_k)) is not None:
                if not isinstance(vals, list):
                    errors.append(f"audio_mix.{list_k} must be a list.")
                else:
                    for idx, it in enumerate(vals):
                        tv = it.get("at_s") if (is_dict_item and isinstance(it, dict)) else (None if is_dict_item else it)
                        if not _is_num(tv) or float(tv) < 0 or (total_dur_s > 0 and float(tv) > total_dur_s + 1e-6):
                            errors.append(f"audio_mix.{list_k}[{idx}] ({tv!r}) out of timeline bounds [0, {total_dur_s}].")

    if (qcs := spec.get("qa_contact_sheet")) is not None:
        if not isinstance(qcs, dict):
            errors.append("qa_contact_sheet must be an object.")
        else:
            if "tile_gap_px" in qcs:
                if not _is_int(qcs["tile_gap_px"]) or qcs["tile_gap_px"] < 0:
                    errors.append("qa_contact_sheet.tile_gap_px must be a non-negative integer.")
                elif qcs["tile_gap_px"] == 0:
                    warnings.append("qa_contact_sheet.tile_gap_px is 0 (recommended default: 6).")
            if (stamps := qcs.get("sample_action_timestamps_s")) is not None:
                if not isinstance(stamps, list):
                    errors.append("qa_contact_sheet.sample_action_timestamps_s must be a list.")
                else:
                    for idx, ts in enumerate(stamps):
                        if not _is_num(ts) or float(ts) < 0 or (total_dur_s > 0 and float(ts) > total_dur_s + 1e-6):
                            errors.append(f"qa_contact_sheet.sample_action_timestamps_s[{idx}] ({ts!r}) out of timeline bounds.")

    spec_model = str(spec.get("primary_video_model") or spec.get("model") or "").strip()
    spec_flags, spec_tier, spec_mtier = spec.get("complexity_flags"), spec.get("task_tier") or spec.get("complexity_tier"), spec.get("model_tier")
    spec_free, spec_allow_c, spec_human = spec.get("free_pool") is True, spec.get("allow_tier_c_ai_video") is True, spec.get("has_real_human_footage") is True
    used_ai: set[str] = {spec_model.lower()} if (spec_model and classify_video_model_tier(spec_model) != "NON_AI") else set()
    if (spec_flags is not None or spec_tier is not None) and spec_model:
        _, ce, cw = check_model_capability_match(spec_model, complexity_flags=spec_flags, task_tier=spec_tier, model_tier=spec_mtier, free_pool=spec_free, allow_tier_c_ai_video=spec_allow_c, has_real_human_footage=spec_human)
        errors.extend(ce)
        warnings.extend(cw)
    for s_idx, seg in enumerate(segs if isinstance(segs, list) else []):
        if not isinstance(seg, dict):
            continue
        st_s = str(seg.get("source_type") or "").strip().lower()
        sm = str(seg.get("model") or (spec_model if st_s == "ai_clip" else "")).strip()
        if st_s in NON_AI_VIDEO_SOURCES and not seg.get("model"):
            continue
        if sm and classify_video_model_tier(sm) != "NON_AI":
            used_ai.add(sm.lower())
        sf = seg.get("complexity_flags") if seg.get("complexity_flags") is not None else spec_flags
        st = seg.get("task_tier") or seg.get("complexity_tier") or spec_tier
        if sm and (sf is not None or st is not None):
            _, ce, cw = check_model_capability_match(sm, complexity_flags=sf, task_tier=st, model_tier=seg.get("model_tier") or spec_mtier, free_pool=bool(seg.get("free_pool") is True or spec_free), allow_tier_c_ai_video=bool(seg.get("allow_tier_c_ai_video") is True or spec_allow_c), has_real_human_footage=bool(seg.get("has_real_human_footage") is True or spec_human))
            errors.extend(f"segments[{s_idx}]: {e}" for e in ce if e not in errors)
            warnings.extend(f"segments[{s_idx}]: {w}" for w in cw if w not in warnings)

    probe_src = spec.get("live_model_probe") if spec.get("live_model_probe") is not None else spec.get("live_model_probe_path")
    if spec.get("require_live_model_probe") is True or probe_src is not None:
        _, lp_errs = validate_live_model_probe(probe_src, required_models=sorted(used_ai), require_present=True)
        errors.extend(lp_errs)

    return {"valid": not errors, "schema_version": sv_str, "audio_mode": audio_mode, "errors": errors, "warnings": warnings, "total_dur_s": total_dur_s, "total_frames": total_frames, "fps": fps if fps_valid else None, "timeline": timeline}


def _parse_exempt_arg(val: str) -> tuple[float, float]:
    if ":" not in val:
        raise ValueError(f"Expected t0:t1 for --exempt, got {val!r}")
    t0, t1 = (float(x) for x in val.split(":", 1))
    if not (math.isfinite(t0) and math.isfinite(t1)) or t0 < 0 or t1 <= t0:
        raise ValueError(f"Exempt range must satisfy 0 <= t0 < t1, got {val!r}")
    return (t0, t1)


def _is_exempt_time(t_mid: float, exempt_ranges: list[tuple[float, float]]) -> bool:
    return any(t0 - 1e-6 <= t_mid <= t1 + 1e-6 for t0, t1 in exempt_ranges)


def _in_strict_ranges(t_mid: float, ranges: list[tuple[float, float]]) -> bool:
    return any((r0 + 1e-6) <= t_mid <= (r1 - 1e-6) for r0, r1 in ranges)


def _mean_gray_py(buf: bytes) -> float:
    return sum(buf) / len(buf) if buf else 0.0


def _mad_gray_py(buf_a: bytes, buf_b: bytes) -> float:
    return (sum(abs(a - b) for a, b in zip(buf_a, buf_b)) / len(buf_a)) if (buf_a and len(buf_a) == len(buf_b)) else 0.0


def _struct_mad_gray_py(buf_a: bytes, buf_b: bytes) -> float:
    n = min(len(buf_a), len(buf_b))
    if n == 0:
        return 0.0
    ma, mb = sum(buf_a[:n]) / n, sum(buf_b[:n]) / n
    raw_zm = sum(abs((a - ma) - (b - mb)) for a, b in zip(buf_a[:n], buf_b[:n])) / n
    sa, sb = math.sqrt(sum((a - ma) ** 2 for a in buf_a[:n]) / n), math.sqrt(sum((b - mb) ** 2 for b in buf_b[:n]) / n)
    if sa >= 4.0 and sb >= 4.0:
        return min(raw_zm, (sum(abs(((a - ma) / sa) - ((b - mb) / sb)) for a, b in zip(buf_a[:n], buf_b[:n])) / n) * 0.5 * (sa + sb))
    return raw_zm


def _zscore_grid_8x8_py(buf: bytes, w: int, h: int) -> tuple[int, ...]:
    if not buf or w <= 0 or h <= 0:
        return (0,) * 64
    cells = []
    for gy in range(8):
        y0, y1 = (gy * h) // 8, max((gy * h) // 8 + 1, ((gy + 1) * h) // 8)
        for gx in range(8):
            x0, x1 = (gx * w) // 8, max((gx * w) // 8 + 1, ((gx + 1) * w) // 8)
            tot, cnt = 0, 0
            for y in range(y0, min(y1, h)):
                row = buf[y * w + x0 : y * w + min(x1, w)]
                tot += sum(row)
                cnt += len(row)
            cells.append(tot / cnt if cnt else 0.0)
    m = sum(cells) / 64.0
    sd = max(math.sqrt(sum((c - m) ** 2 for c in cells) / 64.0), 4.0)
    return tuple(max(-40, min(40, int(round(((c - m) / sd) * 10.0)))) for c in cells)


def _zscore_grid_8x8_np(arr: Any, np_mod: Any) -> tuple[int, ...]:
    h, w = int(arr.shape[0]), int(arr.shape[1])
    if h <= 0 or w <= 0:
        return (0,) * 64
    cells = np_mod.array([float(arr[(gy * h) // 8 : max((gy * h) // 8 + 1, ((gy + 1) * h) // 8), (gx * w) // 8 : max((gx * w) // 8 + 1, ((gx + 1) * w) // 8)].mean()) for gy in range(8) for gx in range(8)], dtype=np_mod.float32)
    sd = max(float(cells.std()), 4.0)
    return tuple(int(v) for v in np_mod.clip(np_mod.rint(((cells - float(cells.mean())) / sd) * 10.0), -40, 40).astype(np_mod.int32).tolist())


def _sig_distance(sig_a: tuple[int, ...], sig_b: tuple[int, ...]) -> float:
    return sum(abs(a - b) for a, b in zip(sig_a, sig_b)) / 64.0


def _sample_peak_from_pyav_frame(aframe: Any) -> float:
    fmt, peak = aframe.format.name, 0.0
    fmt_map = {"flt": ("f", 1.0, True), "fltp": ("f", 1.0, True), "dbl": ("d", 1.0, True), "dblp": ("d", 1.0, True), "s16": ("h", 32768.0, False), "s16p": ("h", 32768.0, False), "s32": ("i", 2147483648.0, False), "s32p": ("i", 2147483648.0, False)}
    if fmt not in fmt_map:
        return 0.0
    code, scale, chk_fin = fmt_map[fmt]
    for plane in aframe.planes:
        for v in memoryview(plane).cast(code):
            if chk_fin and not math.isfinite(v):
                return math.nan
            av_v = abs(v) / scale
            if av_v > peak:
                peak = av_v
    return peak


class _FrameDiffAccumulator:
    """Shared frame-by-frame luminance, freeze-streak, and duplicate stats engine."""

    def __init__(self, *, fps: float, exempt_ranges: list[tuple[float, float]], black_profile: str, web_recording_ranges: list[tuple[float, float]] | None = None) -> None:
        self.fps = fps if fps > 0 else 24.0
        self.nominal_dt = 1.0 / self.fps
        self.exempt_ranges = exempt_ranges
        self.web_recording_ranges = list(web_recording_ranges or [])
        self.black_hard_thresh, self.black_warn_thresh = (8.0, 12.0) if black_profile == "strict" else (5.0, 8.0)
        self.base_t: float | None = None
        self.prev_t: float | None = None
        self.prev_dt = self.nominal_dt
        self.non_monotonic_pts = False
        self.frame_times: list[float] = []
        self.black_hard: list[float] = []
        self.black_warn: list[float] = []
        self.raw_dup_count = self.active_dup_count = self.total_pairs = self.active_pairs = self.active_jump_count = 0
        self.web_rec_pairs = self.web_rec_dup_count = self.structural_evidence_frames = self.luminance_flicker_events = 0
        self.prev_luma: float | None = None
        self._in_transition = False
        self._settle_streak = 0
        self._last_transition_t: float | None = None
        self._settled_sigs: list[tuple[int, ...]] = []
        self._state_sequence: list[int] = []
        self._pending_sig: tuple[int, ...] | None = None
        self._scalar_settled_lumas: list[float] = []
        self.raw_freeze_cur = self.raw_freeze_max = self.active_freeze_cur = self.active_freeze_max = 0.0
        self.vfr_tol = max(0.004, 0.15 * self.nominal_dt)
        self.vfr_irregular_pairs = 0
        self.max_dt_dev_s = 0.0

    def _record_settled_state(self, sig: tuple[int, ...] | None, luma_mean: float) -> None:
        self._scalar_settled_lumas.append(round(luma_mean, 1))
        if sig is None:
            return
        midx = next((i for i, ex in enumerate(self._settled_sigs) if _sig_distance(sig, ex) < 3.0), None)
        if midx is None:
            midx = len(self._settled_sigs)
            self._settled_sigs.append(sig)
        if not self._state_sequence or self._state_sequence[-1] != midx:
            self._state_sequence.append(midx)

    def push_frame(self, raw_t: float, luma_mean: float, mad4: float | None, mad8: float | None, *, frame_sig: tuple[int, ...] | None = None, struct_mad8: float | None = None) -> None:
        if self.base_t is None:
            self.base_t = raw_t
        t_s = raw_t - self.base_t
        self.frame_times.append(t_s)
        if frame_sig is not None or struct_mad8 is not None:
            self.structural_evidence_frames += 1
        if luma_mean < self.black_hard_thresh:
            self.black_hard.append(round(t_s, 3))
        elif luma_mean < self.black_warn_thresh:
            self.black_warn.append(round(t_s, 3))
        if self.prev_t is None:
            self._record_settled_state(frame_sig, luma_mean)
            self.prev_luma, self.prev_t = luma_mean, t_s
            return
        if mad4 is not None and mad8 is not None:
            raw_dt = t_s - self.prev_t
            if raw_dt <= 0:
                self.non_monotonic_pts = True
            dt_v = max(1e-4, raw_dt) if raw_dt > 0 else self.nominal_dt
            if raw_dt > 0:
                dev = abs(raw_dt - self.nominal_dt)
                self.max_dt_dev_s = max(self.max_dt_dev_s, dev)
                if dev > self.vfr_tol:
                    self.vfr_irregular_pairs += 1
            t_mid = 0.5 * (t_s + self.prev_t)
            exempt = _is_exempt_time(t_mid, self.exempt_ranges)
            self.total_pairs += 1
            is_dup, is_frz = mad8 < 0.25, mad4 < 0.35
            self.raw_dup_count += int(is_dup)
            self.raw_freeze_cur = ((self.prev_dt + dt_v) if self.raw_freeze_cur == 0.0 else (self.raw_freeze_cur + dt_v)) if is_frz else 0.0
            self.raw_freeze_max = max(self.raw_freeze_max, self.raw_freeze_cur)
            if not exempt:
                self.active_pairs += 1
                self.active_dup_count += int(is_dup)
                eff_st = float(struct_mad8) if struct_mad8 is not None else max(0.0, float(mad8) - (abs(luma_mean - self.prev_luma) if self.prev_luma is not None else 0.0))
                if mad8 >= 2.0 and eff_st < 2.0:
                    self.luminance_flicker_events += 1
                if eff_st >= 2.0:
                    self._settle_streak = 0
                    if not self._in_transition and (self._last_transition_t is None or (t_s - self._last_transition_t) >= 0.20 - 1e-6):
                        self.active_jump_count += 1
                        self._in_transition = True
                        self._last_transition_t = t_s
                    if frame_sig is not None:
                        self._pending_sig = frame_sig
                elif mad8 < 0.8:
                    self._settle_streak += 1
                    if self._in_transition and self._settle_streak >= 1:
                        self._in_transition = False
                        self._record_settled_state(frame_sig if frame_sig is not None else self._pending_sig, luma_mean)
                        self._pending_sig = None
                else:
                    self._settle_streak = 0
                    if frame_sig is not None and self._in_transition:
                        self._pending_sig = frame_sig
                if self.web_recording_ranges and _in_strict_ranges(t_mid, self.web_recording_ranges):
                    self.web_rec_pairs += 1
                    self.web_rec_dup_count += int(is_dup)
                self.active_freeze_cur = ((self.prev_dt + dt_v) if self.active_freeze_cur == 0.0 else (self.active_freeze_cur + dt_v)) if is_frz else 0.0
                self.active_freeze_max = max(self.active_freeze_max, self.active_freeze_cur)
            else:
                self.active_freeze_cur = 0.0
            self.prev_dt = dt_v
        self.prev_luma, self.prev_t = luma_mean, t_s

    def summary(self) -> dict[str, Any]:
        if self._in_transition and self._pending_sig is not None:
            self._record_settled_state(self._pending_sig, self.prev_luma or 0.0)
            self._pending_sig, self._in_transition = None, False
        fc = len(self.frame_times)
        dur = round((self.frame_times[-1] + self.prev_dt) if self.frame_times else 0.0, 4)
        vfr_r = (self.vfr_irregular_pairs / self.total_pairs) if self.total_pairs else 0.0
        has_st = self.structural_evidence_frames > 0
        u_states = len(self._settled_sigs) if has_st else len({round(v, 0) for v in self._scalar_settled_lumas})
        s_trans = max(0, len(self._state_sequence) - 1) if has_st else self.active_jump_count
        rev_r = (max(0, s_trans - max(0, u_states - 1)) / s_trans) if s_trans > 0 else 0.0
        return {
            "frame_count": fc, "duration_s": dur, "black_hard": self.black_hard, "black_warn": self.black_warn,
            "total_pairs": self.total_pairs, "active_pairs": self.active_pairs,
            "raw_dup_ratio": round((self.raw_dup_count / self.total_pairs) if self.total_pairs else 0.0, 6),
            "active_dup_ratio": round((self.active_dup_count / self.active_pairs) if self.active_pairs else 0.0, 6),
            "active_jump_count": self.active_jump_count, "unique_visual_states": u_states,
            "state_revisit_ratio": round(rev_r, 4),
            "ping_pong_detected": bool((u_states <= 2 and self.active_jump_count >= 2) or (s_trans >= 3 and rev_r > 0.50)),
            "luminance_flicker_events": self.luminance_flicker_events, "structural_evidence_available": has_st,
            "web_rec_pairs": self.web_rec_pairs,
            "web_recording_dup_ratio": round((self.web_rec_dup_count / self.web_rec_pairs) if self.web_rec_pairs else 0.0, 6),
            "raw_freeze_max": round(self.raw_freeze_max, 4), "active_freeze_max": round(self.active_freeze_max, 4),
            "non_monotonic_pts": self.non_monotonic_pts,
            "vfr_detected": bool(self.total_pairs >= 4 and (vfr_r > 0.10 or self.max_dt_dev_s > max(0.015, 0.35 * self.nominal_dt))),
            "vfr_irregular_ratio": round(vfr_r, 6), "max_dt_dev_ms": round(self.max_dt_dev_s * 1000.0, 3),
        }


def _norm_color_tag(val: object) -> str:
    if val is None:
        return ""
    s = str(getattr(val, "name", val) if getattr(val, "name", None) is not None else val).strip().lower()
    if not s or s in ("none", "unknown", "unspecified", "reserved", "2"):
        return ""
    return {"1": "bt709", "bt709": "bt709", "itu709": "bt709", "9": "bt2020nc", "bt2020": "bt2020nc", "bt2020_ncl": "bt2020nc", "bt2020nc": "bt2020nc", "bt2020_cl": "bt2020nc", "bt2020c": "bt2020nc", "16": "smpte2084", "smpte2084": "smpte2084", "smpte_st_2084": "smpte2084", "18": "arib-std-b67", "arib-std-b67": "arib-std-b67", "arib_std_b67": "arib-std-b67"}.get(s, s)


def _probe_with_pyav(media_path: Path, exempt_ranges: list[tuple[float, float]], silent_pdp: bool, screen_recording: bool, black_profile: str, spec_obj: dict[str, Any] | None = None, planned_spec: dict[str, Any] | None = None, color_info: dict[str, str] | None = None, web_recording_ranges: list[tuple[float, float]] | None = None, motion_profile: str = "standard") -> dict[str, Any]:
    import av  # type: ignore

    np_mod = None
    if _has_mod("numpy"):
        import numpy as np_mod  # type: ignore

    container = av.open(str(media_path))
    try:
        vstreams, astreams = [s for s in container.streams if s.type == "video"], [s for s in container.streams if s.type == "audio"]
        if not vstreams:
            return {"status": "FAIL", "backend": "pyav", "pass": False, "hard_fails": ["No video stream found."], "warnings": [], "layer1_coverage_complete": False}
        vs = vstreams[0]
        width, height, pix_fmt = int(vs.width or 0), int(vs.height or 0), str(vs.pix_fmt or "")
        rate = vs.average_rate or vs.guessed_rate
        fps = float(rate) if (rate and float(rate) > 0) else 0.0
        tb = float(vs.time_base) if vs.time_base else (1.0 / (fps or 24.0))
        ccx = getattr(vs, "codec_context", None)
        color_info = {k: _norm_color_tag(getattr(ccx, attr, None) if ccx else None) for k, attr in (("color_space", "colorspace"), ("color_trc", "color_trc"), ("color_primaries", "color_primaries"))}
        w4, h4, w8, h8 = max(16, width // 4), max(16, height // 4), max(8, width // 8), max(8, height // 8)

        acc = _FrameDiffAccumulator(fps=fps or 24.0, exempt_ranges=exempt_ranges, black_profile=black_profile, web_recording_ranges=web_recording_ranges)
        prev_4 = prev_8 = None
        missing_pts = False
        for idx, frame in enumerate(container.decode(video=0)):
            if frame.pts is None:
                missing_pts = True
            t_s = float(frame.pts) * tb if frame.pts is not None else (idx / (fps or 24.0))
            f4 = frame.reformat(width=w4, height=h4, format="gray", interpolation="AREA")
            f8 = frame.reformat(width=w8, height=h8, format="gray", interpolation="AREA")
            if np_mod is not None:
                arr4, arr8 = f4.to_ndarray().astype(np_mod.int16), f8.to_ndarray().astype(np_mod.int16)
                luma = float(arr4.mean())
                mad4 = float(np_mod.abs(arr4 - prev_4).mean()) if prev_4 is not None else None
                mad8 = float(np_mod.abs(arr8 - prev_8).mean()) if prev_8 is not None else None
                fsig = _zscore_grid_8x8_np(arr8, np_mod)
                if prev_8 is not None:
                    af, bf = arr8.astype(np_mod.float32), prev_8.astype(np_mod.float32)
                    za, zb = af - float(af.mean()), bf - float(bf.mean())
                    rzm, sa, sb = float(np_mod.abs(za - zb).mean()), float(za.std()), float(zb.std())
                    smad8: float | None = min(rzm, float(np_mod.abs((za / sa) - (zb / sb)).mean()) * 0.5 * (sa + sb)) if (sa >= 4.0 and sb >= 4.0) else rzm
                else:
                    smad8 = None
            else:
                def _pbytes(fr: Any, pw: int, ph: int) -> bytes:
                    p = fr.planes[0]
                    return bytes(p) if p.line_size == pw else b"".join(bytes(memoryview(p)[r * p.line_size : r * p.line_size + pw]) for r in range(ph))

                arr4, arr8 = _pbytes(f4, w4, h4), _pbytes(f8, w8, h8)
                luma = _mean_gray_py(arr4)
                mad4 = _mad_gray_py(arr4, prev_4) if prev_4 is not None else None
                mad8 = _mad_gray_py(arr8, prev_8) if prev_8 is not None else None
                fsig = _zscore_grid_8x8_py(arr8, w8, h8)
                smad8 = _struct_mad_gray_py(arr8, prev_8) if prev_8 is not None else None
            acc.push_frame(t_s, luma, mad4, mad8, frame_sig=fsig, struct_mad8=smad8)
            prev_4, prev_8 = arr4, arr8

        stats = acc.summary()
        stats["pts_incomplete"] = missing_pts
        if fps <= 0 and stats["duration_s"] > 0 and stats["frame_count"] > 1:
            fps = stats["frame_count"] / stats["duration_s"]

        has_audio = bool(astreams)
        audio_info: dict[str, Any] = {"has_audio": has_audio, "skipped_by_silent_pdp": False, "measurement_status": "OK" if has_audio else "SKIPPED"}
        if has_audio:
            v_base = acc.base_t or 0.0
            container.seek(0)
            as_s = container.streams.audio[0]
            resampler = av.AudioResampler(format="flt", layout="stereo", rate=48000)
            graph = abuf = asink = None
            ferr: str | None = None
            try:
                graph = av.filter.Graph()
                abuf = graph.add_abuffer(format="flt", sample_rate=48000, layout="stereo", time_base=Fraction(1, 48000))
                ebur, asink = graph.add("ebur128", "metadata=1:peak=true"), graph.add("abuffersink")
                abuf.link_to(ebur)
                ebur.link_to(asink)
                graph.configure()
            except Exception as exc:
                graph, ferr = None, f"ebur128 filter graph init failed: {exc}"

            sample_peak, non_fin, last_i, max_tp_lin, next_pts, a_first, a_dur = 0.0, False, None, None, 0, None, 0.0

            def _pull(*, upd_i: bool = True) -> None:
                nonlocal last_i, max_tp_lin, non_fin
                while True:
                    try:
                        md = asink.pull().metadata  # type: ignore[union-attr]
                    except Exception:
                        break
                    if upd_i and "lavfi.r128.I" in md:
                        try:
                            v = float(md["lavfi.r128.I"])
                            if math.isnan(v) or v == float("inf"):
                                non_fin = True
                            elif math.isfinite(v):
                                last_i = v
                        except ValueError:
                            pass
                    if "lavfi.r128.true_peak" in md:
                        try:
                            tp_l = float(md["lavfi.r128.true_peak"])
                            if not math.isfinite(tp_l) or tp_l < 0.0:
                                non_fin = True
                            else:
                                max_tp_lin = tp_l if max_tp_lin is None else max(max_tp_lin, tp_l)
                        except ValueError:
                            non_fin = True

            def _push(rf: Any, *, upd_i: bool = True) -> None:
                nonlocal next_pts, ferr
                if not (graph and abuf and asink):
                    return
                try:
                    rf.pts, rf.time_base = next_pts, Fraction(1, 48000)
                    next_pts += rf.samples
                    abuf.push(rf)
                    _pull(upd_i=upd_i)
                except Exception as exc:
                    if ferr is None:
                        ferr = f"ebur128 runtime error: {exc}"

            def _upd_peak(af: Any, scale: float) -> None:
                nonlocal sample_peak, non_fin
                if np_mod is not None:
                    arr = af.to_ndarray()
                    if arr.size:
                        a64 = arr.astype(np_mod.float64)
                        if not bool(np_mod.all(np_mod.isfinite(a64))):
                            non_fin = True
                        else:
                            sample_peak = max(sample_peak, float(np_mod.max(np_mod.abs(a64))) / scale)
                else:
                    fpk = _sample_peak_from_pyav_frame(af)
                    if not math.isfinite(fpk):
                        non_fin = True
                    else:
                        sample_peak = max(sample_peak, fpk)

            nat_res = None
            for af in container.decode(as_s):
                srf = float(af.sample_rate or 0)
                if srf > 0:
                    a_dur += float(af.samples) / srf
                if a_first is None and af.pts is not None:
                    aftb = float(af.time_base) if af.time_base else (1.0 / srf if srf > 0 else 0.0)
                    if aftb > 0:
                        a_first = float(af.pts) * aftb
                fn = af.format.name
                if fn in ("flt", "fltp", "dbl", "dblp", "s16", "s16p", "s32", "s32p"):
                    _upd_peak(af, 32768.0 if fn.startswith("s16") else (2147483648.0 if fn.startswith("s32") else 1.0))
                else:
                    nat_res = nat_res or av.AudioResampler(format="flt", layout=af.layout.name, rate=af.sample_rate)
                    for nf in nat_res.resample(af):
                        _upd_peak(nf, 1.0)
                for rf in resampler.resample(af):
                    _push(rf, upd_i=True)
            try:
                for rf in resampler.resample(None):
                    _push(rf, upd_i=True)
            except Exception:
                pass
            if graph and abuf and asink and ferr is None:
                try:
                    pad = av.AudioFrame(format="flt", layout="stereo", samples=4800)
                    pad.sample_rate = 48000
                    for pl in pad.planes:
                        pl.update(bytes(pl.buffer_size))
                    _push(pad, upd_i=False)
                    abuf.push(None)
                    _pull(upd_i=False)
                except Exception as exc:
                    ferr = ferr or f"ebur128 flush error: {exc}"

            if non_fin:
                raw_tp, tp_out, sp_out, audio_info["measurement_status"] = None, None, None, "ERROR: NON_FINITE_AUDIO_SAMPLES"
            else:
                raw_tp = 20.0 * math.log10(max(max_tp_lin, 1e-12)) if max_tp_lin is not None else None
                if raw_tp is not None and sample_peak > 0:
                    raw_tp = max(raw_tp, 20.0 * math.log10(sample_peak))
                if raw_tp is not None and not math.isfinite(raw_tp):
                    raw_tp, audio_info["measurement_status"] = None, "ERROR: NON_FINITE_AUDIO_SAMPLES"
                tp_out, sp_out = (round(raw_tp, 3) if raw_tp is not None else None), round(sample_peak, 6)
                if ferr is not None:
                    audio_info["measurement_status"] = f"ERROR: {ferr}"
                elif audio_info["measurement_status"] == "OK" and (last_i is None or (tp_out is None and not (silent_pdp and sample_peak < 1e-6))):
                    audio_info["measurement_status"] = "INCOMPLETE_AUDIO_METRICS"
            if a_first is None and as_s.start_time is not None and as_s.time_base:
                a_first = float(as_s.start_time) * float(as_s.time_base)
            vdur = float(stats["duration_s"])
            audio_info.update({
                "sample_peak": sp_out, "integrated_lufs": round(last_i, 3) if (last_i is not None and not non_fin) else None,
                "true_peak_dbtp": tp_out, "true_peak_dbtp_raw": raw_tp,
                "audio_start_s": round(a_first - v_base, 4) if a_first is not None else None,
                "audio_duration_s": round(a_dur, 4), "audio_coverage_ratio": round(a_dur / vdur, 4) if vdur > 0 else None,
            })
    finally:
        container.close()

    fp_res = _probe_framing_padding_impl(media_path, exempt_ranges=exempt_ranges, screen_recording=screen_recording, backend="pyav")
    return _evaluate_probe_metrics(backend="pyav", width=width, height=height, fps=round(fps, 3), pix_fmt=pix_fmt, stats=stats, exempt_ranges=exempt_ranges, audio_info=audio_info, silent_pdp=silent_pdp, screen_recording=screen_recording, black_profile=black_profile, spec_obj=spec_obj, planned_spec=planned_spec, color_info=color_info, motion_profile=motion_profile, framing_padding=fp_res)


def _read_exact_stream(stdout: Any, n_bytes: int) -> bytes:
    buf = bytearray()
    while len(buf) < n_bytes:
        chunk = stdout.read(n_bytes - len(buf))
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)


def _probe_with_ffmpeg_cli(media_path: Path, ffmpeg_bin: str, ffprobe_bin: str, exempt_ranges: list[tuple[float, float]], silent_pdp: bool, screen_recording: bool, black_profile: str, spec_obj: dict[str, Any] | None = None, planned_spec: dict[str, Any] | None = None, color_info: dict[str, str] | None = None, web_recording_ranges: list[tuple[float, float]] | None = None, motion_profile: str = "standard") -> dict[str, Any]:
    meta = json.loads(subprocess.run([ffprobe_bin, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(media_path)], capture_output=True, text=True, encoding="utf-8", timeout=30, check=True).stdout)
    streams = meta.get("streams", [])
    vstreams, astreams = [s for s in streams if s.get("codec_type") == "video"], [s for s in streams if s.get("codec_type") == "audio"]
    if not vstreams:
        return {"status": "FAIL", "backend": "ffmpeg_cli", "pass": False, "hard_fails": ["No video stream found."], "warnings": [], "layer1_coverage_complete": False}
    vs = vstreams[0]
    width, height, pix_fmt = int(vs.get("width", 0) or 0), int(vs.get("height", 0) or 0), str(vs.get("pix_fmt", ""))
    color_info = {"color_space": _norm_color_tag(vs.get("color_space")), "color_trc": _norm_color_tag(vs.get("color_transfer")), "color_primaries": _norm_color_tag(vs.get("color_primaries"))}
    fps = _parse_fps_candidates(vs.get("avg_frame_rate"), vs.get("r_frame_rate")) or 0.0
    dur_meta = _safe_float(meta.get("format", {}).get("duration") or vs.get("duration")) or 0.0

    frame_pts: list[float] = []
    try:
        pr = subprocess.run([ffprobe_bin, "-v", "quiet", "-select_streams", "v:0", "-show_frames", "-show_entries", "frame=pts_time", "-print_format", "json", str(media_path)], capture_output=True, text=True, encoding="utf-8", timeout=30, check=False)
        if pr.returncode == 0 and pr.stdout.strip():
            frame_pts = [tv for f in (json.loads(pr.stdout).get("frames") or []) if (tv := _safe_float(f.get("pts_time"))) is not None]
    except Exception:
        frame_pts = []
    if fps <= 0:
        if len(frame_pts) >= 2 and frame_pts[-1] > frame_pts[0]:
            fps = (len(frame_pts) - 1) / (frame_pts[-1] - frame_pts[0])
        else:
            return {"status": "INCOMPLETE", "backend": "ffmpeg_cli", "pass": False, "hard_fails": ["Could not determine valid positive video FPS from ffprobe metadata."], "warnings": [], "layer1_coverage_complete": False}

    w4, h4, w8, h8 = max(16, width // 4), max(16, height // 4), max(8, width // 8), max(8, height // 8)
    sz4, sz8 = w4 * h4, w8 * h8
    p4 = subprocess.Popen([ffmpeg_bin, "-v", "error", "-i", str(media_path), "-fps_mode", "passthrough", "-vf", f"scale={w4}:{h4}:flags=area,format=gray", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    p8 = subprocess.Popen([ffmpeg_bin, "-v", "error", "-i", str(media_path), "-fps_mode", "passthrough", "-vf", f"scale={w8}:{h8}:flags=area,format=gray", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    e4_buf, e8_buf = [], []
    t4 = threading.Thread(target=lambda: e4_buf.append(p4.stderr.read() if p4.stderr else b""), daemon=True)
    t8 = threading.Thread(target=lambda: e8_buf.append(p8.stderr.read() if p8.stderr else b""), daemon=True)
    t4.start(); t8.start()

    acc = _FrameDiffAccumulator(fps=fps, exempt_ranges=exempt_ranges, black_profile=black_profile, web_recording_ranges=web_recording_ranges)
    prev4 = prev8 = None
    mismatch = trunc = False
    idx = 0
    try:
        while True:
            b4, b8 = _read_exact_stream(p4.stdout, sz4), _read_exact_stream(p8.stdout, sz8)
            if not b4 and not b8:
                break
            if len(b4) != sz4 or len(b8) != sz8:
                trunc = bool((b4 and len(b4) != sz4) or (b8 and len(b8) != sz8))
                mismatch = not trunc
                break
            t_s = frame_pts[idx] if idx < len(frame_pts) else (idx / fps)
            acc.push_frame(t_s, _mean_gray_py(b4), _mad_gray_py(b4, prev4) if prev4 is not None else None, _mad_gray_py(b8, prev8) if prev8 is not None else None, frame_sig=_zscore_grid_8x8_py(b8, w8, h8), struct_mad8=_struct_mad_gray_py(b8, prev8) if prev8 is not None else None)
            prev4, prev8 = b4, b8
            idx += 1
    finally:
        for proc in (p4, p8):
            if proc.stdout:
                proc.stdout.close()
        rc4, rc8 = p4.wait(timeout=60), p8.wait(timeout=60)
        t4.join(timeout=5); t8.join(timeout=5)

    stats = acc.summary()
    stats["pts_incomplete"] = stats["frame_count"] > 0 and len(frame_pts) != stats["frame_count"]
    if dur_meta > 0 and stats["duration_s"] <= 0:
        stats["duration_s"] = round(dur_meta, 4)
    extra_fails = []
    if rc4 != 0 or rc8 != 0:
        extra_fails.append(f"ffmpeg video decode failed (rc={rc4},{rc8}): {((e4_buf or [b''])[0] or (e8_buf or [b''])[0]).decode('utf-8', errors='replace').strip()}")
    if mismatch or trunc:
        extra_fails.append("ffmpeg dual-scale decode produced mismatched or truncated frame output.")

    has_audio = bool(astreams)
    audio_info: dict[str, Any] = {"has_audio": has_audio, "skipped_by_silent_pdp": False, "measurement_status": "OK" if has_audio else "SKIPPED"}
    if has_audio:
        as_meta = astreams[0]
        eb = subprocess.run([ffmpeg_bin, "-nostats", "-i", str(media_path), "-vn", "-af", "ebur128=metadata=1:peak=true,ametadata=mode=print:file=-", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)
        if eb.returncode != 0 and "ametadata" in eb.stderr.lower():
            eb = subprocess.run([ffmpeg_bin, "-nostats", "-i", str(media_path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=False)
        eb_sum = eb.stderr.split("Summary:")[-1] if "Summary:" in eb.stderr else eb.stderr
        m_i = re.search(r"Integrated loudness:\s*(?:\r?\n\s*)?I:\s*([+-]?\d+(?:\.\d+)?|[+-]?inf|nan)\s*LUFS", eb_sum, re.IGNORECASE)
        m_tp = re.search(r"True peak:\s*(?:\r?\n\s*)?Peak:\s*([+-]?\d+(?:\.\d+)?|[+-]?inf|nan)\s*dBFS", eb_sum, re.IGNORECASE)
        non_fin, max_tp_lin, last_i = False, None, None
        for mt in re.finditer(r"lavfi\.r128\.true_peak=([^\s]+)", eb.stdout or ""):
            try:
                vt = float(mt.group(1))
                if not math.isfinite(vt) or vt < 0.0:
                    non_fin = True
                else:
                    max_tp_lin = vt if max_tp_lin is None else max(max_tp_lin, vt)
            except ValueError:
                non_fin = True
        for mi in re.finditer(r"lavfi\.r128\.I=([^\s]+)", eb.stdout or ""):
            try:
                vi = float(mi.group(1))
                if math.isnan(vi) or vi == float("inf"):
                    non_fin = True
                elif math.isfinite(vi):
                    last_i = vi
            except ValueError:
                pass
        if (m_i and m_i.group(1).lower() in ("nan", "inf", "+inf")) or (m_tp and m_tp.group(1).lower() in ("nan", "inf", "+inf")):
            non_fin = True
        int_lufs = last_i if last_i is not None else (_safe_float(m_i.group(1)) if m_i else None)
        tp_neginf = bool(m_tp and m_tp.group(1).lower() == "-inf")
        tp_dbtp = (20.0 * math.log10(max(max_tp_lin, 1e-12))) if max_tp_lin is not None else (_safe_float(m_tp.group(1)) if m_tp else None)

        sample_peak, total_f32 = 0.0, 0
        pcm_p = subprocess.Popen([ffmpeg_bin, "-v", "error", "-i", str(media_path), "-vn", "-acodec", "pcm_f32le", "-f", "f32le", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        t_pe = threading.Thread(target=lambda: pcm_p.stderr.read() if pcm_p.stderr else b"", daemon=True)
        t_pe.start()
        try:
            rem = b""
            while chunk := pcm_p.stdout.read(65536):  # type: ignore[union-attr]
                data = rem + chunk
                al = (len(data) // 4) * 4
                rem = data[al:]
                if al:
                    arr = array.array("f")
                    arr.frombytes(data[:al])
                    total_f32 += len(arr)
                    for v in arr:
                        if not math.isfinite(v):
                            non_fin = True
                            break
                        if abs(v) > sample_peak:
                            sample_peak = abs(v)
        finally:
            if pcm_p.stdout:
                pcm_p.stdout.close()
            pcm_rc = pcm_p.wait(timeout=60)
            t_pe.join(timeout=5)

        if non_fin:
            audio_info["measurement_status"], raw_tp, sp_out = "ERROR: NON_FINITE_AUDIO_SAMPLES", None, None
        elif eb.returncode != 0 or pcm_rc != 0:
            audio_info["measurement_status"], raw_tp, sp_out = f"ERROR: ffmpeg audio rc=({eb.returncode},{pcm_rc})", None, None
        else:
            raw_tp = max(tp_dbtp, 20.0 * math.log10(sample_peak)) if (tp_dbtp is not None and sample_peak > 0) else tp_dbtp
            if raw_tp is not None and not math.isfinite(raw_tp):
                raw_tp, audio_info["measurement_status"] = None, "ERROR: NON_FINITE_AUDIO_SAMPLES"
            elif int_lufs is None or (raw_tp is None and not (silent_pdp and (tp_neginf or sample_peak < 1e-6))):
                audio_info["measurement_status"] = "INCOMPLETE_AUDIO_METRICS"
            sp_out = round(sample_peak, 6)

        v_st = frame_pts[0] if frame_pts else (_safe_float(vs.get("start_time")) or 0.0)
        a_st, a_ch, a_sr = _safe_float(as_meta.get("start_time")), int(as_meta.get("channels") or 0), int(as_meta.get("sample_rate") or 0)
        pcm_d = (total_f32 / float(a_ch * a_sr)) if (pcm_rc == 0 and a_ch > 0 and a_sr > 0) else 0.0
        a_dur = round(pcm_d if pcm_d > 0 else (_safe_float(as_meta.get("duration")) or 0.0), 4)
        vdur = float(stats["duration_s"])
        audio_info.update({
            "sample_peak": sp_out, "integrated_lufs": round(int_lufs, 3) if (int_lufs is not None and not non_fin) else None,
            "true_peak_dbtp": round(raw_tp, 3) if raw_tp is not None else None, "true_peak_dbtp_raw": raw_tp,
            "audio_start_s": round(a_st - v_st, 4) if a_st is not None else None,
            "audio_duration_s": a_dur, "audio_coverage_ratio": round(a_dur / vdur, 4) if vdur > 0 else None,
        })

    fp_res = _probe_framing_padding_impl(media_path, exempt_ranges=exempt_ranges, screen_recording=screen_recording, backend="ffmpeg", ffmpeg_bin=ffmpeg_bin, ffprobe_bin=ffprobe_bin) if media_path.is_file() else _fp_make_incomplete_result(backend="ffmpeg", reason_codes=["MEDIA_NOT_FOUND", "FRAMING_PROBE_INCOMPLETE"], notes=[f"Media file unavailable for ffmpeg framing probe: {media_path.name}"], screen_recording=screen_recording)
    res = _evaluate_probe_metrics(backend="ffmpeg_cli", width=width, height=height, fps=round(fps, 3), pix_fmt=pix_fmt, stats=stats, exempt_ranges=exempt_ranges, audio_info=audio_info, silent_pdp=silent_pdp, screen_recording=screen_recording, black_profile=black_profile, spec_obj=spec_obj, planned_spec=planned_spec, color_info=color_info, motion_profile=motion_profile, framing_padding=fp_res)
    if extra_fails:
        res["hard_fails"].extend(extra_fails)
        res["pass"], res["status"] = False, "FAIL"
    return res


def _evaluate_probe_metrics(*, backend: str, width: int, height: int, fps: float, pix_fmt: str, stats: dict[str, Any], exempt_ranges: list[tuple[float, float]], audio_info: dict[str, Any], silent_pdp: bool, screen_recording: bool, black_profile: str, spec_obj: dict[str, Any] | None = None, planned_spec: dict[str, Any] | None = None, color_info: dict[str, str] | None = None, motion_profile: str = "standard", framing_padding: dict[str, Any] | None = None) -> dict[str, Any]:
    hard_fails: list[str] = []
    warnings: list[str] = []
    incomplete = False

    fc, dur_s = int(stats["frame_count"]), float(stats["duration_s"])
    bh, bw = stats["black_hard"], stats["black_warn"]
    tot_p, act_p = int(stats["total_pairs"]), int(stats["active_pairs"])
    raw_dup, act_dup = float(stats["raw_dup_ratio"]), float(stats["active_dup_ratio"])
    raw_frz, act_frz = float(stats["raw_freeze_max"]), float(stats["active_freeze_max"])

    if width > 0 and height > 0:
        if width * 16 == height * 9 and (width < 720 or height < 1280):
            hard_fails.append(f"9:16 video resolution {width}x{height} is below minimum 720x1280.")
        elif screen_recording and height > width and width * 16 != height * 9 and (width < 720 or height < 1280):
            warnings.append(f"Portrait non-9:16 screen_recording resolution {width}x{height} is below 720x1280.")
    if fc < 2 or dur_s <= 0:
        hard_fails.append(f"Video has insufficient frames/duration (frame_count={fc}, duration_s={dur_s}).")
    if stats.get("pts_incomplete"):
        incomplete = True
        hard_fails.append("Video frame PTS timestamps incomplete/missing; monotonic PTS check could not complete.")
    if stats.get("non_monotonic_pts"):
        hard_fails.append("Non-monotonic video PTS detected.")
    if stats.get("vfr_detected"):
        hard_fails.append(f"Variable frame rate (VFR) jitter detected (irregular_ratio={stats.get('vfr_irregular_ratio', 0):.2%}, max_dt_dev_ms={stats.get('max_dt_dev_ms', 0):.2f}ms).")
    if tot_p > 0 and act_p == 0:
        hard_fails.append("INSUFFICIENT_ACTIVE_FRAMES: 0 unexempted frame pairs remain (full-clip exemption invalid).")
    elif spec_obj is None and exempt_ranges:
        if len(exempt_ranges) > 1:
            hard_fails.append("Bare --exempt allows at most one standalone terminal static end-card range.")
        else:
            et0, et1 = exempt_ranges[0]
            tol = max(0.15, 2.0 / (fps if fps > 0 else 24.0))
            if (et1 - et0) > 3.0 + 1e-6 or (dur_s > 0 and abs(et1 - dur_s) > tol):
                hard_fails.append(f"Bare --exempt range ({et0}..{et1}) must be a single terminal static end-card <= 3.0s ending at clip end ({dur_s:.3f}s).")
            else:
                warnings.append(f"Bare --exempt applied to terminal range ({et0}..{et1}) without --spec; visually confirm standalone static card.")

    bh_t, bw_t = (8.0, 12.0) if black_profile == "strict" else (5.0, 8.0)
    if bh:
        hard_fails.append(f"Black frames (mean < {bh_t:.1f}, profile={black_profile}) at {bh[:10]}s")
    if bw:
        warnings.append(f"Near-black frames (mean < {bw_t:.1f}, profile={black_profile}) at {bw[:10]}s")

    if act_frz >= 1.5 - 1e-6:
        if motion_profile == "stop_motion_replica" and not screen_recording:
            if act_frz >= 3.0 - 1e-6:
                hard_fails.append(f"Stop-motion beat freeze streak {act_frz:.4f}s >= 3.0s limit (raw={raw_frz:.4f}s)")
        elif motion_profile == "screen_rec":
            if act_frz >= 3.5 - 1e-6:
                hard_fails.append(f"Screen-recording static pause {act_frz:.4f}s >= 3.5s limit (raw={raw_frz:.4f}s)")
        else:
            hard_fails.append(f"Active freeze streak {act_frz:.4f}s >= 1.5s hard limit (raw={raw_frz:.4f}s)")
    elif act_frz >= 0.6 - 1e-6 and motion_profile not in ("stop_motion_replica", "screen_rec"):
        warnings.append(f"Active freeze streak {act_frz:.4f}s >= 0.6s warning")

    wr_p, wr_dup = int(stats.get("web_rec_pairs", 0)), float(stats.get("web_recording_dup_ratio", 0.0))
    if wr_p > 0 and wr_dup > 0.01:
        hard_fails.append(f"web_recording segment duplicate frame ratio {wr_dup:.2%} > 1% limit ({wr_p} pairs).")

    aj, uvs, srr = int(stats.get("active_jump_count", 0)), int(stats.get("unique_visual_states", 0)), float(stats.get("state_revisit_ratio", 0.0))
    pp_det, lfe, sea = bool(stats.get("ping_pong_detected", False)), int(stats.get("luminance_flicker_events", 0)), bool(stats.get("structural_evidence_available", False))
    if motion_profile == "stop_motion_replica" and not screen_recording:
        min_j = max(2, int(dur_s * 0.5))
        if aj < min_j:
            hard_fails.append(f"stop_motion_replica requires >= {min_j} distinct coalesced structural beat transitions (detected {aj}).")
        if act_dup > 0.96:
            hard_fails.append(f"stop_motion_replica duplicate frame ratio {act_dup:.2%} > 96% ceiling.")
        if pp_det or (sea and uvs < 3):
            hard_fails.append(f"stop_motion_replica detected ping-pong or low visual diversity (unique_visual_states={uvs}, revisit={srr:.2%}).")
        if lfe >= 2 and aj < min_j:
            hard_fails.append(f"stop_motion_replica detected global luminance flicker ({lfe} events) without structural change.")
        if not sea:
            hard_fails.append("stop_motion_replica requires structural pixel evidence (frame_sig/struct_mad8).")
        elif not hard_fails:
            warnings.append("stop_motion_replica passed automated structural beat checks; confirm authentic motion via human review.")
    elif motion_profile == "screen_rec":
        if act_dup > 0.985 or (sea and uvs < 2):
            hard_fails.append(f"screen_rec appears static without real UI transitions (dup_ratio={act_dup:.2%}, unique_visual_states={uvs}).")
    else:
        lim = 0.01 if screen_recording else 0.10
        if act_dup > lim:
            hard_fails.append(f"Active duplicate frame ratio {act_dup:.2%} > {lim:.0%} limit (raw={raw_dup:.2%})")
        elif not screen_recording and act_dup > 0.025:
            warnings.append(f"Active duplicate frame ratio {act_dup:.2%} > {'5% warning' if act_dup > 0.05 else '2.5% notice'} (raw={raw_dup:.2%})")

    if silent_pdp:
        if audio_info.get("has_audio"):
            mstat, sp, lufs = str(audio_info.get("measurement_status", "OK")), audio_info.get("sample_peak"), audio_info.get("integrated_lufs")
            if mstat != "OK" or not _is_num(sp) or not _is_num(lufs):
                incomplete = True
                hard_fails.append(f"silent_pdp audio stream metrics unavailable ({mstat}).")
            elif float(sp) >= 1e-6 or float(lufs) > -70.0:
                hard_fails.append(f"silent_pdp media contains non-silent audio stream (sample_peak={float(sp):.6f}, integrated_lufs={float(lufs):.2f} LUFS).")
            else:
                warnings.append("silent_pdp mode enabled with pure digital-silence audio stream present (prefer stripping audio track).")
    else:
        if not audio_info.get("has_audio"):
            hard_fails.append("Audio stream missing for non-silent_pdp media.")
        else:
            mstat, sp, tp, lufs = str(audio_info.get("measurement_status", "OK")), audio_info.get("sample_peak"), audio_info.get("true_peak_dbtp"), audio_info.get("integrated_lufs")
            if mstat != "OK" or not _is_num(sp) or not _is_num(tp) or not _is_num(lufs):
                incomplete = True
                hard_fails.append(f"Required audio metrics unavailable ({mstat}).")
            else:
                if float(sp) < 1e-6 or float(lufs) <= -70.0:
                    hard_fails.append(f"Audio track is pure digital silence (sample_peak={float(sp):.6f}, integrated_lufs={float(lufs):.2f} LUFS).")
                if float(sp) >= 0.995:
                    hard_fails.append(f"Audio sample clipping detected (sample_peak={float(sp):.4f} >= 0.995).")
                tp_eval = audio_info.get("true_peak_dbtp_raw") if audio_info.get("true_peak_dbtp_raw") is not None else tp
                if not _is_num(tp_eval):
                    incomplete = True
                    hard_fails.append(f"Audio true peak value is non-finite ({tp_eval!r}).")
                elif float(tp_eval) > -2.0:
                    hard_fails.append(f"Audio true peak {float(tp_eval):.4f} dBTP exceeds -2.0 dBTP hard ceiling.")
                if not (-20.0 <= float(lufs) <= -12.0):
                    warnings.append(f"Integrated loudness {float(lufs):.2f} LUFS outside [-20.0, -12.0] LUFS warning window.")
            a_st, a_dur, a_cov = audio_info.get("audio_start_s"), audio_info.get("audio_duration_s"), audio_info.get("audio_coverage_ratio")
            exp_d = float(planned_spec["total_dur_s"]) if (planned_spec and planned_spec.get("total_dur_s", 0) > 0) else dur_s
            if a_st is not None:
                if a_st > 0.25 + 1e-6:
                    hard_fails.append(f"Audio start delay {a_st:.3f}s exceeds 0.25s limit.")
                elif a_st < -0.10 - 1e-6:
                    hard_fails.append(f"Audio start offset {a_st:.3f}s leads video by more than 0.10s AAC priming allowance.")
            if a_dur is not None and exp_d > 0:
                min_d = exp_d - max(0.25, 0.05 * dur_s)
                if a_dur < min_d - 1e-6 or (a_cov is not None and a_cov < 0.85 - 1e-6):
                    hard_fails.append(f"Audio coverage too short (audio_duration_s={a_dur:.3f}s, expected>={min_d:.3f}s, coverage_ratio={a_cov or 0:.2%}).")

    checks_run = ["black_frames", "active_freeze", "active_dup_ratio", "cfr_timing"]
    checks_missing = ["rotation_sar", "ransac_pseudo_static", "cut_flash_jump", "whisper_phantom_speech", "audio_sine_hum_spectrum", "subject_framing_margin"]
    ci = color_info or {}
    c_sp, c_trc, c_pr = ci.get("color_space", ""), ci.get("color_trc", ""), ci.get("color_primaries", "")
    spec_cs = str((spec_obj.get("output") or {}).get("color_space") or "").strip().lower() if isinstance(spec_obj, dict) else ""
    if c_trc in ("smpte2084", "arib-std-b67") or c_pr.startswith("bt2020") or c_sp.startswith("bt2020"):
        checks_run.append("color_space_sdr")
        hard_fails.append(f"HDR/wide-gamut stream detected (space={c_sp or 'unset'}, trc={c_trc or 'unset'}, primaries={c_pr or 'unset'}); expected BT.709 SDR.")
    elif c_sp or c_trc or c_pr:
        checks_run.append("color_space_sdr")
        if spec_cs and c_sp and c_sp != spec_cs:
            warnings.append(f"Output color_space '{c_sp}' != spec output.color_space '{spec_cs}'.")
    else:
        checks_missing.append("color_space_sdr")
    if not silent_pdp:
        checks_run.extend(["audio_sample_peak", "audio_true_peak_dbtp", "audio_integrated_lufs", "audio_coverage_sync"])

    if framing_padding is not None:
        fp_st = str(framing_padding.get("status") or "INCOMPLETE")
        fp_r = [str(r) for r in (framing_padding.get("reason_codes") or [])]
        if fp_st in ("PASS", "WARN", "HARD_FAIL"):
            checks_run.append("framing_padding")
            if fp_st == "WARN":
                warnings.append(f"Framing padding suspect ({', '.join(fp_r) or 'BLUR_PAD_SUSPECT'}): scores={framing_padding.get('scores')}.")
            elif fp_st == "HARD_FAIL":
                hard_fails.append(f"Framing padding detected ({', '.join(fp_r) or 'FRAMING_PADDING'}): scores={framing_padding.get('scores')}.")
        else:
            checks_missing.append("framing_padding")
            if not (tot_p > 0 and act_p == 0 and "ALL_EXEMPT_FRAMES" in fp_r):
                incomplete = True
            hard_fails.append(f"Framing padding probe incomplete ({', '.join(fp_r) or 'FRAMING_PROBE_INCOMPLETE'}).")
    else:
        checks_missing.append("framing_padding")

    if spec_obj is not None and planned_spec is not None:
        checks_run.append("spec_parity")
        out = spec_obj.get("output", {}) if isinstance(spec_obj, dict) else {}
        if not planned_spec.get("valid", False):
            hard_fails.append(f"Provided --spec failed plan validation: {planned_spec.get('errors')}")
        if isinstance(out, dict):
            ew, eh, efps, epix = out.get("width"), out.get("height"), out.get("fps"), out.get("pix_fmt")
            if _is_int(ew) and _is_int(eh) and (width != ew or height != eh):
                hard_fails.append(f"Output dimensions {width}x{height} != spec output {ew}x{eh}.")
            if _is_int(efps) and fps > 0 and abs(fps - float(efps)) > 0.05:
                hard_fails.append(f"Output fps {fps} != spec output.fps {efps}.")
            if isinstance(epix, str) and epix and pix_fmt and pix_fmt != epix:
                warnings.append(f"Output pix_fmt '{pix_fmt}' != spec output.pix_fmt '{epix}'.")
        edur, efrm = planned_spec.get("total_dur_s", 0.0), planned_spec.get("total_frames")
        if edur > 0 and dur_s > 0 and abs(dur_s - edur) > max(0.15, 2.0 / (fps if fps > 0 else 24.0)):
            hard_fails.append(f"Output duration {dur_s:.3f}s != planned spec duration {edur:.3f}s.")
        if _is_int(efrm) and efrm > 0 and fc != efrm:
            hard_fails.append(f"Output frame_count {fc} != planned spec total_frames {efrm}.")

    passed = (not hard_fails) and (not incomplete)
    return {
        "status": "INCOMPLETE" if incomplete else ("PASS" if passed else "FAIL"),
        "backend": backend, "black_profile": black_profile, "motion_profile": motion_profile,
        "pass": passed, "layer1_coverage_complete": False, "checks_run": checks_run, "checks_missing": checks_missing,
        "video": {
            "width": width, "height": height, "fps": fps, "pix_fmt": pix_fmt,
            "color_space": c_sp, "color_trc": c_trc, "color_primaries": c_pr,
            "frame_count": fc, "duration_s": dur_s, "black_frames_hard_s": bh, "black_frames_warn_s": bw,
            "raw_dup_ratio": raw_dup, "active_dup_ratio": act_dup, "active_jump_count": aj,
            "unique_visual_states": uvs, "state_revisit_ratio": srr, "ping_pong_detected": pp_det,
            "luminance_flicker_events": lfe, "structural_evidence_available": sea, "web_recording_dup_ratio": wr_dup,
            "raw_max_freeze_s": raw_frz, "active_max_freeze_s": act_frz,
            "vfr_detected": bool(stats.get("vfr_detected", False)), "vfr_irregular_ratio": stats.get("vfr_irregular_ratio", 0.0),
            "max_dt_dev_ms": stats.get("max_dt_dev_ms", 0.0), "exempt_ranges_s": [list(r) for r in exempt_ranges],
        },
        "audio": audio_info, "framing_padding": framing_padding, "hard_fails": hard_fails, "warnings": warnings,
    }


def cmd_env(_args: argparse.Namespace) -> int:
    print(_dump_json(collect_env()))
    return 0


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


def _url_host_matches_platform(raw_url: str, platform_name: str) -> bool:
    plat = platform_name.strip().lower()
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
    if qkeys & SEARCH_QUERY_KEYS and any(seg in NON_DETAIL_PATH_SEGMENTS or "search" in seg or seg.endswith((".htm", ".html")) for seg in segments):
        return f"{field_label} appears to be a search query URL ({path!r})."
    if any(SYNTHETIC_URL_TOKEN_RE.search(seg) for seg in segments):
        return f"{field_label} contains a synthetic/placeholder path segment ({path!r}); never fabricate URLs."
    if _host_matches(host, {"tiktok.com"}) and "video" in segments:
        vid_idx = segments.index("video")
        if vid_idx + 1 >= len(segments) or not segments[vid_idx + 1].isdigit():
            return f"{field_label} TikTok video ID must be numeric (got {path!r}); never fabricate social URLs."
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


def _parse_schema_ver(ver: object) -> tuple[int, ...] | None:
    if not isinstance(ver, str) or ver not in VALID_SCHEMA_VERSIONS:
        return None
    return tuple(int(p) for p in ver.split("."))


def validate_hero_refs(hero: object, *, mode: str = "template", label: str = "hero_refs.json") -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(hero, dict):
        return {"valid": False, "errors": [f"{label} must be a JSON object."], "warnings": []}
    items = hero.get("items")
    if not isinstance(items, list) or not items:
        errors.append(f"{label} must contain a non-empty 'items' array.")
    else:
        for idx, item in enumerate(items):
            if not isinstance(item, dict):
                errors.append(f"{label} items[{idx}] must be an object.")
                continue
            if "watermark_free" in item and not isinstance(item.get("watermark_free"), bool):
                errors.append(f"{label} items[{idx}].watermark_free must be a boolean when provided.")
            min_edge = item.get("min_short_edge_px")
            if not _is_num(min_edge) or float(min_edge) < 600:
                errors.append(f"{label} items[{idx}].min_short_edge_px must be >= 600.")
            src_u = str(item.get("source_url") or "").strip()
            if not src_u and item.get("brand_text_2x_verified") is True:
                warnings.append(
                    f"{label} items[{idx}].brand_text_2x_verified=true while source_url is empty; "
                    "keep false unless an explicit 2x zoomed crop inspection on verified SKU photos was completed."
                )
    return {"valid": not errors, "errors": errors, "warnings": warnings}


def _validate_storyboard_sourcing(sb: dict[str, Any], errors: list[str], *, mode: str, label: str) -> str | None:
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
    featured_ids = [x.strip() for x in (raw_fi if isinstance(raw_fi, list) else []) if isinstance(x, str) and x.strip()]
    bt = sb.get("benchmark_template") if isinstance(sb.get("benchmark_template"), dict) else {}
    if sv_mode == "non_product_exempt":
        if featured_ids or items or bt.get("track") != "non_product_exempt":
            errors.append(f"{label} sourcing_verification.mode='non_product_exempt' is forbidden when featured_items/items are non-empty or benchmark_template.track != 'non_product_exempt'.")
        mc_ex = sb.get("market_context") if isinstance(sb.get("market_context"), dict) else {}
        if sb.get("is_commercial") is True or mc_ex.get("is_commercial") is True or bool(str(mc_ex.get("ad_disclosure_tag") or "").strip()):
            errors.append(f"{label} sourcing_verification.mode='non_product_exempt' is forbidden when commercial/ad_disclosure evidence is present.")
        for sales_k in ("products", "sku_ids", "product_ref_images", "hero_refs", "sales_evidence", "commerce_links", "product_urls"):
            sv_extra = sb.get(sales_k)
            if (isinstance(sv_extra, (list, dict)) and len(sv_extra) > 0) or (isinstance(sv_extra, str) and sv_extra.strip()):
                errors.append(f"{label} sourcing_verification.mode='non_product_exempt' is forbidden when '{sales_k}' is non-empty.")
        for kf in sb.get("keyframes") or []:
            if isinstance(kf, dict):
                for ref in kf.get("refs") or []:
                    if isinstance(ref, str) and not ref.startswith("@keyframe:") and PRODUCT_REF_IMAGE_RE.search(ref):
                        errors.append(f"{label} sourcing_verification.mode='non_product_exempt' forbids product/SKU reference image '{ref}' in keyframes.")
        for wc in sb.get("web_clips") or []:
            if isinstance(wc, dict) and ("three_way_parity_verified" in wc or PRODUCT_REF_IMAGE_RE.search(str(wc.get("src") or ""))):
                errors.append(f"{label} sourcing_verification.mode='non_product_exempt' forbids product PDP web_clips verification evidence.")
        return sv_mode
    if not featured_ids:
        errors.append(f"{label} project mode requires non-empty featured_items for sourcing_verification.mode={sv_mode!r}.")
    if not items:
        errors.append(f"{label} project mode requires non-empty sourcing_verification.items for mode={sv_mode!r}.")
        return sv_mode
    if missing_fi := sorted(set(featured_ids) - seen_ids):
        errors.append(f"{label} sourcing_verification.items missing featured_items SKU(s): {missing_fi}.")
    if extra_fi := (sorted(seen_ids - set(featured_ids)) if featured_ids else []):
        errors.append(f"{label} sourcing_verification.items has unknown item_id(s) not in featured_items: {extra_fi}.")
    for idx, it in enumerate(items):
        if not isinstance(it, dict):
            continue
        pfx = f"{label} sourcing_verification.items[{idx}]"
        if u_err := _validate_detail_url(it.get("verified_product_source_url"), field_label=f"{pfx}.verified_product_source_url"):
            errors.append(u_err)
        if not _is_valid_iso_date(it.get("verified_at")):
            errors.append(f"{pfx}.verified_at must be a valid ISO-8601 date or tz-aware timestamp.")
        if sv_mode == "cross_market_same_item":
            ov_err = _validate_detail_url(it.get("overseas_hot_source_url"), field_label=f"{pfx}.overseas_hot_source_url")
            if ov_err:
                errors.append(ov_err)
            u1, u2 = str(it.get("verified_product_source_url") or "").strip(), str(it.get("overseas_hot_source_url") or "").strip()
            if u1 and u2 and not u_err and not ov_err and _canonicalize_url_for_compare(u1) == _canonicalize_url_for_compare(u2):
                errors.append(f"{pfx}: verified_product_source_url and overseas_hot_source_url must not resolve to the same URL.")
            if it.get("same_item_visual_match_verified") is not True:
                errors.append(f"{pfx}.same_item_visual_match_verified must strictly be true for cross_market_same_item.")
            feats = it.get("same_item_match_features")
            valid_feats = [f.strip() for f in (feats if isinstance(feats, list) else []) if isinstance(f, str) and len(f.strip()) >= 3 and f.strip().lower() not in PLACEHOLDER_FEATURES]
            if not valid_feats:
                errors.append(f"{pfx}.same_item_match_features must contain at least one concrete physical feature (>=3 chars).")
    return sv_mode


def _validate_state_delta_causal(raw: object) -> str | None:
    if not isinstance(raw, str) or len(raw.strip()) < 8:
        return "must be a non-empty string describing '<workpiece before> -> <workpiece after>'."
    s = raw.strip()
    sep = "->" if "->" in s else ("→" if "→" in s else None)
    if sep is None:
        return "must express a '<workpiece before> -> <workpiece after>' state transition (tool-only motion without workpiece outcome is rejected)."
    lhs, rhs = s.split(sep, 1)
    lhs_s, rhs_s = lhs.strip(), rhs.strip()
    if len(lhs_s) < 3 or len(rhs_s) < 3:
        return "must have non-empty before and after workpiece states around '->' (each >= 3 chars)."
    if lhs_s.lower() == rhs_s.lower():
        return "before and after states must differ (static or unchanged workpiece is not a causal state_delta)."
    return None


def validate_storyboard(sb: object, *, mode: str = "template", label: str = "storyboard.json") -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(sb, dict):
        return {"valid": False, "errors": [f"{label} must be a JSON object."], "warnings": warnings}
    schema_ver = sb.get("schema_version", "1.0")
    ver_tuple = _parse_schema_ver(schema_ver)
    if ver_tuple is None:
        errors.append(f"{label} schema_version must be one of {sorted(VALID_SCHEMA_VERSIONS)}, got {schema_ver!r}.")
        ver_tuple = (1, 0)
    for req_s in ("video_id", "archetype_or_format", "aspect_ratio", "target_resolution"):
        if not isinstance(sb.get(req_s), str) or not sb[req_s].strip():
            errors.append(f"{label} {req_s} must be a non-empty string.")
    if not _is_int(sb.get("target_fps")) or sb["target_fps"] not in VALID_FPS:
        errors.append(f"{label} target_fps must be one of {sorted(VALID_FPS)}, got {sb.get('target_fps')!r}.")
    if not _is_num(sb.get("target_duration_s")) or float(sb["target_duration_s"]) <= 0:
        errors.append(f"{label} target_duration_s must be > 0.")
    if sb.get("audio_mode") not in VALID_AUDIO_MODES:
        errors.append(f"{label} audio_mode must be in {sorted(VALID_AUDIO_MODES)}, got {sb.get('audio_mode')!r}.")
    if "single_model_lock" in sb and not isinstance(sb.get("single_model_lock"), bool):
        errors.append(f"{label} single_model_lock must be a boolean when provided.")
    approved_hd_override = False
    if "upscale_plan" in sb:
        up = sb.get("upscale_plan")
        if not isinstance(up, dict):
            errors.append(f"{label} upscale_plan must be an object when provided.")
        else:
            if up.get("mode") not in VALID_UPSCALE_MODES:
                errors.append(f"{label} upscale_plan.mode must be one of {sorted(VALID_UPSCALE_MODES)}, got {up.get('mode')!r}.")
            up_ov = up.get("approved_native_hd_override")
            if not isinstance(up_ov, bool):
                errors.append(f"{label} upscale_plan.approved_native_hd_override must be a boolean.")
            else:
                approved_hd_override = up_ov
            for cost_k in ("est_cost", "v2a_est"):
                if cost_k in up and up.get(cost_k) is not None and (not _is_num(up[cost_k]) or float(up[cost_k]) < 0):
                    errors.append(f"{label} upscale_plan.{cost_k} must be a non-negative finite number.")
    bt = sb.get("benchmark_template")
    if bt is not None:
        if not isinstance(bt, dict):
            errors.append(f"{label} benchmark_template must be an object when provided.")
        else:
            ss = bt.get("suitability_status")
            if ss is not None and ss not in ("PENDING", "PASS", "FAIL"):
                errors.append(f"{label} benchmark_template.suitability_status must be PENDING/PASS/FAIL, got {ss!r}.")
            for bk in ("pixel_copy_free_verified", "pre_shoot_locked", "heat_verified", "cold_sku_swap_candidate"):
                if bk in bt and not isinstance(bt.get(bk), bool):
                    errors.append(f"{label} benchmark_template.{bk} must be a boolean.")
            if bt.get("cold_sku_swap_candidate") is True and (bt.get("heat_verified") is True or ss == "PASS"):
                errors.append(f"{label} benchmark_template.cold_sku_swap_candidate=true contradicts heat_verified={bt.get('heat_verified')!r}/suitability_status={ss!r}.")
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
                errors.append(f"{label} project mode forbids benchmark_template.track='non_product_exempt' when featured_items is non-empty or sourcing_verification.mode != 'non_product_exempt'.")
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
                    errors.append(f"{label} benchmark_template.source_url host does not match declared source_platform {src_plat!r}.")
            em = bt.get("engagement_metrics")
            views = em.get("views") if isinstance(em, dict) else None
            views_hidden = isinstance(em, dict) and em.get("views_hidden_by_platform") is True
            hidden_note = str(em.get("views_hidden_reason") or "").strip() if isinstance(em, dict) else ""
            likes = em.get("likes") if isinstance(em, dict) else None
            comments = em.get("comments") if isinstance(em, dict) else None
            if views is not None:
                if not _is_int(views) or views < MIN_BENCHMARK_VIEWS:
                    errors.append(f"{label} project mode requires strict integer benchmark_template.engagement_metrics.views >= {MIN_BENCHMARK_VIEWS} (got {views!r}).")
            elif views_hidden and len(hidden_note) >= 10 and ((_is_int(likes) and likes >= 500) or (_is_int(comments) and comments >= 50)):
                pass
            else:
                errors.append(f"{label} project mode requires strict integer benchmark_template.engagement_metrics.views >= {MIN_BENCHMARK_VIEWS} (or explicit views_hidden_by_platform=true with views_hidden_reason and >=500 likes or >=50 comments).")
    mc = sb.get("market_context")
    if "market_context" in sb and not isinstance(mc, dict):
        errors.append(f"{label} market_context must be an object when present.")
    elif isinstance(mc, dict) and mc:
        for req_s in ("target_country", "target_platform", "language_locale"):
            if not isinstance(mc.get(req_s), str) or not mc[req_s].strip():
                errors.append(f"{label} market_context.{req_s} must be a non-empty string.")
        if mc.get("trend_hook_strategy") is not None and mc.get("trend_hook_strategy") not in ("evergreen_core", "timely_trend_hook"):
            errors.append(f"{label} market_context.trend_hook_strategy invalid: {mc.get('trend_hook_strategy')!r}.")
        for sk in ("holiday_or_seasonal_hook", "cultural_setting_details", "bgm_cultural_fit", "ad_disclosure_tag"):
            if sk in mc and not isinstance(mc.get(sk), str):
                errors.append(f"{label} market_context.{sk} must be a string.")
        for lk in ("local_meme_or_slang", "taboo_checklist"):
            if lk in mc and (not isinstance(mc.get(lk), list) or not all(isinstance(x, str) for x in mc.get(lk))):
                errors.append(f"{label} market_context.{lk} must be a list of strings.")
    if mode == "project":
        if not isinstance(mc, dict) or not mc:
            errors.append(f"{label} project mode requires a non-empty market_context object.")
        elif ver_tuple >= (1, 1):
            for rk in ("cultural_setting_details", "bgm_cultural_fit"):
                if not isinstance(mc.get(rk), str) or not mc[rk].strip():
                    errors.append(f"{label} project mode requires non-empty market_context.{rk}.")
        if (isinstance(mc, dict) and mc.get("is_commercial") is True) or sb.get("is_commercial") is True:
            ad_tag = mc.get("ad_disclosure_tag") if isinstance(mc, dict) else None
            if not isinstance(ad_tag, str) or not ad_tag.strip():
                errors.append(f"{label} project mode requires non-empty market_context.ad_disclosure_tag for commercial content.")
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
        if not all(_is_num(x) and float(x) >= 0 for x in nums):
            errors.append(f"{label} budget_summary est/cap fields must be non-negative finite numbers.")
        else:
            expected_total = float(bs["image_est"]) + float(bs["video_est"]) + float(bs["audio_est"])
            if abs(expected_total - float(bs["total_est"])) > 1e-6:
                errors.append(f"{label} budget_summary.total_est ({bs['total_est']}) != sum ({expected_total}).")
            if float(bs["cap_limit"]) < float(bs["total_est"]) - 1e-6:
                errors.append(f"{label} budget_summary.cap_limit must be >= total_est.")
        if "v2a_est" in bs and bs.get("v2a_est") is not None and (not _is_num(bs["v2a_est"]) or float(bs["v2a_est"]) < 0):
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
            if not _is_int(cc_val) or cc_val != len(script):
                errors.append(f"{label} voiceover.char_count ({cc_val!r}) != len(script) ({len(script)}).")
            is_cjk_thai = bool(CJK_OR_THAI_RE.search(script))
            wc_val = vo.get("word_count")
            if "word_count" in vo and wc_val is not None:
                expected_wc = len(script.split())
                if not _is_int(wc_val) or wc_val <= 0 or (not is_cjk_thai and expected_wc >= 1 and wc_val != expected_wc):
                    errors.append(f"{label} voiceover.word_count ({wc_val!r}) != expected word count ({expected_wc}).")
            for pat in NARROW_TEMPLATE_COPY_PATTERNS:
                if m := pat.search(script):
                    errors.append(f"{label} voiceover.script contains banned template phrase: '{m.group(0)}'.")
            if mode == "project":
                if pm := PLACEHOLDER_COPY_RE.search(script):
                    errors.append(f"{label} voiceover.script contains unreplaced placeholder: '{pm.group(0)}'.")
                if not is_cjk_thai:
                    avail_s = vo.get("available_vo_s")
                    if not _is_num(avail_s) or float(avail_s) <= 0:
                        avail_s = sb.get("target_duration_s")
                    if _is_num(avail_s) and float(avail_s) > 0:
                        locale = str(mc.get("language_locale") or "").strip().lower() if isinstance(mc, dict) else ""
                        max_wpm = 155.0 if (locale.startswith("es-") or locale == "es") else 145.0
                        actual_wc = len(script.split())
                        wpm = actual_wc / (float(avail_s) / 60.0)
                        if wpm > max_wpm + 1e-6:
                            errors.append(f"{label} voiceover speaking rate {wpm:.1f} WPM exceeds limit {max_wpm:.0f} WPM ({actual_wc} words in {float(avail_s):.2f}s).")
    elif isinstance(vo, dict) and vo.get("enabled") is False:
        if _is_num(vo.get("est_cost")) and float(vo["est_cost"]) > 0:
            errors.append(f"{label} disabled voiceover must not carry positive est_cost ({vo.get('est_cost')}).")
    bgm_obj = sb.get("bgm")
    if isinstance(bgm_obj, dict):
        if bgm_obj.get("enabled") is True and bgm_obj.get("capability") not in VALID_CAPABILITIES:
            errors.append(f"{label} bgm.capability invalid: {bgm_obj.get('capability')!r}.")
        elif bgm_obj.get("enabled") is False and _is_num(bgm_obj.get("est_cost")) and float(bgm_obj["est_cost"]) > 0:
            errors.append(f"{label} disabled bgm must not carry positive est_cost ({bgm_obj.get('est_cost')}).")
        for sk in ("cultural_fit", "batch_allocation_id"):
            if sk in bgm_obj and not isinstance(bgm_obj.get(sk), str):
                errors.append(f"{label} bgm.{sk} must be a string.")
        if "intro_skip_s" in bgm_obj and (not _is_num(bgm_obj.get("intro_skip_s")) or float(bgm_obj["intro_skip_s"]) < 0):
            errors.append(f"{label} bgm.intro_skip_s must be a non-negative finite number.")
        if "seasonal_safe" in bgm_obj and not isinstance(bgm_obj.get("seasonal_safe"), bool):
            errors.append(f"{label} bgm.seasonal_safe must be a boolean.")
    kfs = sb.get("keyframes")
    kf_ids: set[str] = set()
    kf_parents: dict[str, list[str]] = {}
    img_item_sum, has_img_items = 0.0, False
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
            if not isinstance(kf.get("capability"), str) or kf.get("capability") not in VALID_CAPABILITIES:
                errors.append(f"{label} keyframe '{kid}'.capability invalid: {kf.get('capability')!r}.")
            if not isinstance(kf.get("prompt"), str) or not kf["prompt"].strip():
                errors.append(f"{label} keyframe '{kid}'.prompt must be a non-empty string.")
            refs = kf.get("refs")
            if "refs" in kf and not isinstance(refs, list):
                errors.append(f"{label} keyframe '{kid}'.refs must be a list when provided.")
                refs = []
            parents: list[str] = []
            for r_idx, ref in enumerate(refs or []):
                if not isinstance(ref, str):
                    errors.append(f"{label} keyframe '{kid}'.refs[{r_idx}] must be a string.")
                elif ref.startswith("@keyframe:"):
                    parents.append(ref.split(":", 1)[1])
            kf_parents[kid] = parents
            if "est_cost" in kf and kf.get("est_cost") is not None:
                if not _is_num(kf["est_cost"]) or float(kf["est_cost"]) < 0:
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
        def _hop_depth(node: str, visiting: set[str]) -> int:
            if node in visiting:
                if node not in reported_cycles:
                    reported_cycles.add(node)
                    errors.append(f"{label} circular @keyframe reference involving '{node}'.")
                return 99
            ps = [p for p in kf_parents.get(node, []) if p in kf_ids]
            if not ps:
                return 0
            visiting.add(node)
            d = 1 + max(_hop_depth(p, visiting) for p in ps)
            visiting.remove(node)
            return d
        for kid in sorted(kf_ids):
            depth = _hop_depth(kid, set())
            if 2 < depth < 99:
                errors.append(f"{label} keyframe '{kid}' exceeds max 2-hop star anchor chain (depth={depth}).")
    la = sb.get("lighting_anchor")
    if not isinstance(la, dict):
        errors.append(f"{label} must contain a 'lighting_anchor' object.")
    elif not isinstance(la.get("anchor_keyframe_id"), str) or la.get("anchor_keyframe_id") not in kf_ids:
        errors.append(f"{label} lighting_anchor.anchor_keyframe_id '{la.get('anchor_keyframe_id')}' not found in keyframes.")
    vids = sb.get("videos")
    vid_ids: set[str] = set()
    vid_item_sum, has_vid_items = 0.0, False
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
            if not isinstance(v.get("first_frame"), str) or v.get("first_frame") not in kf_ids:
                errors.append(f"{label} videos[{idx}].first_frame '{v.get('first_frame')}' not found in keyframes.")
            if not isinstance(v.get("capability"), str) or v.get("capability") not in VALID_CAPABILITIES:
                errors.append(f"{label} videos[{idx}].capability invalid: {v.get('capability')!r}.")
            if not isinstance(v.get("prompt"), str) or not v["prompt"].strip():
                errors.append(f"{label} videos[{idx}].prompt must be a non-empty string.")
            vres = v.get("resolution")
            if isinstance(vres, str) and vres.strip().lower() in NATIVE_HD_VIDEO_RESOLUTIONS and not approved_hd_override:
                errors.append(f"{label} videos[{idx}].resolution '{vres}' requires upscale_plan.approved_native_hd_override=true.")
            lf = v.get("last_frame")
            if v.get("capability") == "video.fl2v_physics":
                if not isinstance(lf, str) or not lf.strip():
                    errors.append(f"{label} videos[{idx}] uses video.fl2v_physics and must specify a non-empty last_frame.")
                for mk in ("preferred_model", "model"):
                    mv = v.get(mk)
                    if isinstance(mv, str) and any(tok in mv.strip().lower() for tok in FLASH_NO_LAST_FRAME_MODELS):
                        errors.append(f"{label} videos[{idx}].{mk} '{mv}' cannot be used with video.fl2v_physics (no last_frame lock).")
            if lf is not None and lf != "" and (not isinstance(lf, str) or lf not in kf_ids):
                errors.append(f"{label} videos[{idx}].last_frame '{lf}' not found in keyframes.")
            if "duration_s" in v and (not _is_num(v.get("duration_s")) or float(v["duration_s"]) <= 0):
                errors.append(f"{label} videos[{idx}].duration_s must be > 0.")
            if "est_cost" in v and v.get("est_cost") is not None:
                if not _is_num(v["est_cost"]) or float(v["est_cost"]) < 0:
                    errors.append(f"{label} videos[{idx}].est_cost must be >= 0.")
                else:
                    has_vid_items = True
                    vid_item_sum += float(v["est_cost"])
            elif mode == "project":
                errors.append(f"{label} project mode requires explicit non-negative numeric videos[{idx}].est_cost.")
            pm = v.get("proof_mode")
            if pm is None or (isinstance(pm, str) and not pm.strip()):
                if mode == "project":
                    errors.append(f"{label} project mode requires explicit videos[{idx}].proof_mode ('causal' or 'display'); missing proof_mode never defaults to 'display'.")
            elif not isinstance(pm, str) or pm not in VALID_PROOF_MODES:
                errors.append(f"{label} videos[{idx}].proof_mode must be in {sorted(VALID_PROOF_MODES)}, got {pm!r}.")
            elif pm == "causal":
                if sd_err := _validate_state_delta_causal(v.get("state_delta")):
                    errors.append(f"{label} videos[{idx}] (proof_mode='causal') state_delta {sd_err}")
                act_v = v.get("action")
                if not isinstance(act_v, str) or len(act_v.strip()) < 4:
                    errors.append(f"{label} videos[{idx}] (proof_mode='causal') requires non-empty 'action' describing the applied physical action.")
                inv_v = v.get("invariants")
                if not isinstance(inv_v, list) or not inv_v or any(not isinstance(x, str) or len(x.strip()) < 3 for x in inv_v):
                    errors.append(f"{label} videos[{idx}] (proof_mode='causal') requires non-empty 'invariants' list of physical/component conservation rules.")
            elif pm == "display":
                sd_raw = v.get("state_delta")
                if isinstance(sd_raw, str) and ("->" in sd_raw or "→" in sd_raw):
                    errors.append(f"{label} videos[{idx}] (proof_mode='display') cannot declare a causal state_delta transition ({sd_raw!r}); set proof_mode='causal' or clear state_delta.")
        if mode == "project" and len(vids) > 0:
            pvm = sb.get("primary_video_model")
            pvm_valid = isinstance(pvm, str) and bool(pvm.strip()) and pvm.strip() != "auto_from_provider_config"
            if not pvm_valid:
                errors.append(f"{label} project mode requires a concrete primary_video_model (forbids 'auto_from_provider_config').")
            if sb.get("single_model_lock") is not True:
                errors.append(f"{label} project mode requires single_model_lock=true when videos is non-empty.")
            if pvm_valid:
                pvm_s = pvm.strip()
                for idx, v in enumerate(vids):
                    if not isinstance(v, dict):
                        continue
                    exc_ok = v.get("single_model_exception_approved") is True and isinstance(v.get("single_model_exception_reason"), str) and bool(v["single_model_exception_reason"].strip())
                    shot_models = [(mk, v.get(mk)) for mk in ("preferred_model", "model") if mk in v and v.get(mk) is not None]
                    if not shot_models:
                        if not exc_ok:
                            errors.append(f"{label} project mode videos[{idx}] must declare preferred_model or model matching primary_video_model '{pvm_s}'.")
                    else:
                        for mk, mv in shot_models:
                            if (not isinstance(mv, str) or mv.strip() != pvm_s) and not exc_ok:
                                errors.append(f"{label} videos[{idx}].{mk} ({mv!r}) does not match primary_video_model '{pvm_s}' without approved exception.")
    if isinstance(bs, dict) and all(_is_num(bs.get(k)) for k in ("image_est", "video_est", "audio_est")):
        if has_img_items and abs(img_item_sum - float(bs["image_est"])) > 1e-6:
            errors.append(f"{label} budget_summary.image_est ({bs['image_est']}) != sum(keyframes[*].est_cost) ({img_item_sum}).")
        if has_vid_items and abs(vid_item_sum - float(bs["video_est"])) > 1e-6:
            errors.append(f"{label} budget_summary.video_est ({bs['video_est']}) != sum(videos[*].est_cost) ({vid_item_sum}).")
        audio_items = [sb.get(k) for k in ("voiceover", "bgm") if isinstance(sb.get(k), dict) and sb[k].get("enabled") is not False and "est_cost" in sb[k]]
        if audio_items and all(_is_num(x.get("est_cost")) for x in audio_items):
            aud_sum = sum(float(x["est_cost"]) for x in audio_items)
            if abs(aud_sum - float(bs["audio_est"])) > 1e-6:
                errors.append(f"{label} budget_summary.audio_est ({bs['audio_est']}) != sum(enabled voiceover/bgm est_cost) ({aud_sum}).")
        elif not audio_items and float(bs["audio_est"]) > 1e-6:
            errors.append(f"{label} budget_summary.audio_est ({bs['audio_est']}) must be 0 when voiceover and bgm are disabled.")
    prompt_blobs = [str(kf.get("prompt", "")) for kf in (kfs or []) if isinstance(kf, dict)] + [f"{v.get('prompt', '')}\n{v.get('fallback_prompt', '')}" for v in (vids or []) if isinstance(v, dict)]
    joined = "\n".join(prompt_blobs)
    for pat in BANNED_PROMPT_PATTERNS:
        if m := pat.search(joined):
            errors.append(f"{label} prompt contains banned stem: '{m.group(0)}'.")
    if not any("porcelain" in e.lower() for e in errors):
        if m_porc := PORCELAIN_MATERIAL_WARN_PATTERN.search(joined):
            warnings.append(f"{label} prompt contains bare '{m_porc.group(0)}' (allowed only when describing real ceramic product, forbidden for skin/texture).")
    return {"valid": not errors, "errors": errors, "warnings": warnings}


def validate_provider_config(pc: object, *, label: str = "provider_config.json") -> dict[str, Any]:
    errors: list[str] = []
    if not isinstance(pc, dict):
        return {"valid": False, "errors": [f"{label} must be a JSON object."], "warnings": []}
    bg = pc.get("budget_guard")
    if not isinstance(bg, dict):
        errors.append(f"{label} must contain a 'budget_guard' object.")
    else:
        if bg.get("require_user_approval_before_paid_run") is not True:
            errors.append(f"{label} budget_guard.require_user_approval_before_paid_run must strictly be boolean true.")
        max_att = bg.get("max_generation_attempts_per_shot", bg.get("max_retries_per_shot"))
        if not _is_int(max_att) or not (1 <= max_att <= 3):
            errors.append(f"{label} budget_guard max attempts/retries per shot must be int in [1, 3], got {max_att!r}.")
        stop_fail = bg.get("stop_after_consecutive_same_spot_failures")
        if not _is_int(stop_fail) or not (1 <= stop_fail <= 2):
            errors.append(f"{label} budget_guard.stop_after_consecutive_same_spot_failures must be int in [1, 2], got {stop_fail!r}.")
        cap_mult = bg.get("default_cap_multiplier")
        if not _is_num(cap_mult) or float(cap_mult) < 1.0:
            errors.append(f"{label} budget_guard.default_cap_multiplier must be >= 1.0, got {cap_mult!r}.")
    providers = pc.get("providers")
    if not isinstance(providers, dict) or not providers:
        errors.append(f"{label} must contain a non-empty 'providers' object.")
        return {"valid": False, "errors": errors, "warnings": []}
    declared = set(providers.keys())
    sandbox_only = {k for k, v in providers.items() if isinstance(v, dict) and v.get("sandbox_probe_only") is True}
    for k, v in providers.items():
        if isinstance(v, dict):
            if v.get("overflow_to_paid_when_busy") is True and v.get("require_approval_before_paid_overflow") is not True:
                errors.append(f"{label} providers['{k}'].overflow_to_paid_when_busy=true requires require_approval_before_paid_overflow=true.")
            if isinstance(v.get("error_classification_precedence"), list):
                prec = v["error_classification_precedence"]
                if "safety_policy" in prec and "invalid_input" in prec and prec.index("safety_policy") > prec.index("invalid_input"):
                    errors.append(f"{label} providers['{k}'] must rank 'safety_policy' before 'invalid_input'.")
    cb = pc.get("capability_bindings")
    if not isinstance(cb, dict) or not cb:
        errors.append(f"{label} must contain a non-empty 'capability_bindings' object.")
        return {"valid": False, "errors": errors, "warnings": []}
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
                errors.append(f"{label} sandbox_probe_only provider '{prefix}' used outside 'video.sandbox_probe' (found in '{cap}').")
    return {"valid": not errors, "errors": errors, "warnings": []}


def validate_assembly_overlay_copy(asm: object, *, allow_post_exec: bool = False, label: str = "assembly_spec.json") -> list[str]:
    errors: list[str] = []
    if isinstance(asm, dict) and isinstance(asm.get("overlays"), list):
        for ov in asm["overlays"]:
            if not isinstance(ov, dict):
                continue
            for field in ("text", "headline", "button_text"):
                val = str(ov.get(field, "") or "")
                for pat in NARROW_TEMPLATE_COPY_PATTERNS:
                    if m := pat.search(val):
                        errors.append(f"{label} overlay '{ov.get('id')}' {field} contains banned template phrase: '{m.group(0)}'.")
                if allow_post_exec and ov.get("enabled", True) is not False:
                    if pm := PLACEHOLDER_COPY_RE.search(val):
                        errors.append(f"{label} overlay '{ov.get('id')}' {field} contains unreplaced placeholder: '{pm.group(0)}'.")
    return errors


def validate_storyboard_assembly_consistency(sb: dict[str, Any], asm: dict[str, Any], asm_plan: dict[str, Any]) -> list[str]:
    errors: list[str] = []
    if sb.get("video_id") != asm.get("video_id"):
        errors.append(f"Template mismatch: storyboard.video_id ({sb.get('video_id')!r}) != assembly_spec.video_id ({asm.get('video_id')!r}).")
    out = asm.get("output", {})
    if isinstance(out, dict):
        if sb.get("target_fps") != out.get("fps"):
            errors.append(f"Template mismatch: storyboard.target_fps ({sb.get('target_fps')}) != assembly_spec.output.fps ({out.get('fps')}).")
        exp_res = f"{out.get('width')}x{out.get('height')}"
        if sb.get("target_resolution") != exp_res:
            errors.append(f"Template mismatch: storyboard.target_resolution ({sb.get('target_resolution')!r}) != {exp_res!r}.")
    if sb.get("audio_mode") != asm.get("audio_mode"):
        errors.append(f"Template mismatch: storyboard.audio_mode ({sb.get('audio_mode')!r}) != assembly_spec.audio_mode ({asm.get('audio_mode')!r}).")
    tdur, pdur = sb.get("target_duration_s"), asm_plan.get("total_dur_s")
    if _is_num(tdur) and _is_num(pdur) and abs(float(tdur) - float(pdur)) > 1e-6:
        errors.append(f"Template mismatch: storyboard.target_duration_s ({tdur}) != assembly planned duration ({pdur}).")
    slice_windows: dict[str, list[tuple[float, float]]] = {}
    for wc in sb.get("web_clips") or []:
        if isinstance(wc, dict) and isinstance(wc.get("src"), str):
            wins = slice_windows.setdefault(wc["src"], [])
            for sl in wc.get("slices") or []:
                if isinstance(sl, dict) and _is_num(sl.get("dur_s")):
                    sl_in = float(sl.get("in_s", 0.0)) if _is_num(sl.get("in_s")) else 0.0
                    wins.append((sl_in, sl_in + float(sl["dur_s"])))
    all_video_ids: set[str] = set()
    video_durs: dict[str, float] = {}
    video_proof_modes: dict[str, str] = {}
    for v in sb.get("videos") or []:
        if isinstance(v, dict) and isinstance(v.get("id"), str) and v["id"].strip():
            vid_k = v["id"].strip()
            all_video_ids.add(vid_k)
            if _is_num(v.get("duration_s")):
                video_durs[vid_k] = float(v["duration_s"])
            if isinstance(v.get("proof_mode"), str) and v["proof_mode"] in VALID_PROOF_MODES:
                video_proof_modes[vid_k] = v["proof_mode"]
    tl = asm_plan.get("timeline", [])
    for idx, seg in enumerate(asm.get("segments") or []):
        if not isinstance(seg, dict):
            continue
        stype = seg.get("source_type")
        consumed = tl[idx]["src_consumed_s"] if idx < len(tl) else float(seg.get("dur_s", 0)) * float(seg.get("speed", 1))
        seg_in = float(seg.get("in_s", 0.0)) if _is_num(seg.get("in_s")) else 0.0
        seg_end = seg_in + consumed
        vid_ref_raw = seg.get("storyboard_video_id")
        vid_lookup = str(vid_ref_raw).strip() if vid_ref_raw is not None else Path(str(seg.get("path", ""))).stem
        eff_pm = seg.get("proof_mode") if seg.get("proof_mode") in VALID_PROOF_MODES else video_proof_modes.get(vid_lookup)
        if eff_pm == "causal":
            if stype in VALID_STATIC_CARD_SOURCE_TYPES:
                errors.append(f"Template mismatch: causal proof segment '{seg.get('seg_id')}' cannot use static source_type '{stype}'.")
            mm_val = str(seg.get("motion_mode") or "").strip().lower()
            if mm_val in STATIC_PAN_ZOOM_MOTION_MODES:
                errors.append(f"Template mismatch: causal proof segment '{seg.get('seg_id')}' forbids static pan/zoom motion_mode '{mm_val}'.")
        if stype == "web_recording":
            p = str(seg.get("path", ""))
            if p not in slice_windows:
                errors.append(f"Template mismatch: assembly_spec segment '{seg.get('seg_id')}' references undeclared web_recording '{p}'.")
            elif not any(w0 - 1e-6 <= seg_in and seg_end <= w1 + 1e-6 for w0, w1 in slice_windows[p]):
                errors.append(f"Template mismatch: assembly_spec segment '{seg.get('seg_id')}' range [{seg_in:.3f}s, {seg_end:.3f}s] is not covered by any declared slice in storyboard.web_clips for '{p}' ({slice_windows[p]}).")
        elif stype == "ai_clip":
            vid_ref = seg.get("storyboard_video_id")
            if vid_ref is not None:
                vid_key = str(vid_ref).strip()
                if not vid_key or vid_key not in all_video_ids:
                    errors.append(f"Template mismatch: assembly_spec segment '{seg.get('seg_id')}' references missing storyboard_video_id '{vid_ref}'.")
                elif vid_key in video_durs and seg_end > video_durs[vid_key] + 1e-6:
                    errors.append(f"Template mismatch: assembly_spec segment '{seg.get('seg_id')}' ai_clip range [{seg_in:.3f}s, {seg_end:.3f}s] exceeds storyboard video '{vid_key}' duration_s ({video_durs[vid_key]:.3f}s).")
            else:
                stem = Path(str(seg.get("path", ""))).stem
                if stem in video_durs and seg_end > video_durs[stem] + 1e-6:
                    errors.append(f"Template mismatch: assembly_spec segment '{seg.get('seg_id')}' ai_clip range [{seg_in:.3f}s, {seg_end:.3f}s] exceeds storyboard video '{stem}' duration_s ({video_durs[stem]:.3f}s).")
    return errors


def validate_matched_bundle_consistency(hero: dict[str, Any] | None, sb: dict[str, Any] | None, asm: dict[str, Any] | None, asm_plan: dict[str, Any] | None, pc: dict[str, Any] | None, *, hero_label: str = "hero_refs.template.json", provider_label: str = "provider_config.template.json") -> list[str]:
    errors: list[str] = []
    if isinstance(sb, dict) and isinstance(asm, dict):
        errors.extend(validate_storyboard_assembly_consistency(sb, asm, asm_plan or {}))
    if isinstance(hero, dict) and isinstance(sb, dict):
        hero_ids = {str(it.get("item_id")) for it in (hero.get("items") or []) if isinstance(it, dict) and it.get("item_id")}
        sv_m = (sb.get("sourcing_verification") or {}).get("mode") if isinstance(sb.get("sourcing_verification"), dict) else None
        if sv_m == "non_product_exempt" and hero_ids:
            errors.append("Template mismatch: non_product_exempt storyboard cannot pair with non-empty hero_refs.items.")
        for fid in sb.get("featured_items") or []:
            if fid not in hero_ids:
                errors.append(f"Template mismatch: storyboard.featured_items item '{fid}' missing in {hero_label}.")
    if isinstance(pc, dict) and isinstance(sb, dict):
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
                errors.append(f"Template mismatch: storyboard capability '{cap}' not bound in {provider_label}.")
        providers = pc.get("providers") or {}
        sandbox_providers = {
            k for k, v in providers.items()
            if isinstance(v, dict) and v.get("sandbox_probe_only") is True
        }
        sandbox_models = {
            entry.split(":", 1)[1].strip().lower()
            for entry in (cb.get("video.sandbox_probe") or [])
            if isinstance(entry, str) and ":" in entry and entry.split(":", 1)[0] in sandbox_providers
        }
        prod_models = {
            entry.split(":", 1)[1].strip().lower()
            for cap, entries in cb.items()
            if cap != "video.sandbox_probe"
            for entry in (entries or [])
            if isinstance(entry, str) and ":" in entry and entry.split(":", 1)[0] not in sandbox_providers
        }
        sandbox_only_models = sandbox_models - prod_models
        if sandbox_only_models:
            for v in sb.get("videos") or []:
                if not isinstance(v, dict) or v.get("capability") == "video.sandbox_probe":
                    continue
                vid = str(v.get("id") or "<unknown>")
                cands: list[str] = []
                if isinstance(v.get("preferred_model"), str) and v["preferred_model"].strip():
                    cands.append(v["preferred_model"].strip())
                if isinstance(v.get("fallback_models"), list):
                    cands.extend(str(m).strip() for m in v["fallback_models"] if isinstance(m, str) and m.strip())
                for tok in cands:
                    if tok.lower() in sandbox_only_models:
                        errors.append(
                            f"Template mismatch: storyboard video '{vid}' references sandbox-only model '{tok}' "
                            f"bound exclusively under video.sandbox_probe in {provider_label}."
                        )
    return errors


def validate_project_bundle(*, spec: object | None = None, storyboard: object | None = None, hero: object | None = None, provider: object | None = None, mode: str = "template", labels: dict[str, str] | None = None) -> dict[str, Any]:
    lbl = labels or {}
    errors: list[str] = []
    warnings: list[str] = []
    per_file: dict[str, Any] = {}
    asm_plan: dict[str, Any] = {}
    if spec is not None:
        sl = lbl.get("spec", "assembly_spec.json")
        asm_plan = analyze_assembly_spec(spec, allow_post_exec=(mode == "project"))
        cp_errs = validate_assembly_overlay_copy(spec, allow_post_exec=(mode == "project"), label=sl)
        s_errs = [f"{sl} {e}" if not str(e).startswith(sl) else str(e) for e in asm_plan.get("errors", [])] + cp_errs
        s_warns = [f"{sl} {w}" if not str(w).startswith(sl) else str(w) for w in asm_plan.get("warnings", [])]
        errors.extend(s_errs)
        warnings.extend(s_warns)
        per_file["spec"] = {**asm_plan, "valid": not s_errs, "errors": s_errs, "warnings": s_warns}
    if storyboard is not None:
        sbl = lbl.get("storyboard", "storyboard.json")
        sbr = validate_storyboard(storyboard, mode=mode, label=sbl)
        errors.extend(sbr["errors"])
        warnings.extend(sbr["warnings"])
        per_file["storyboard"] = sbr
    if hero is not None:
        hl = lbl.get("hero", "hero_refs.json")
        hr = validate_hero_refs(hero, mode=mode, label=hl)
        errors.extend(hr["errors"])
        warnings.extend(hr.get("warnings") or [])
        per_file["hero"] = hr
    if provider is not None:
        pl = lbl.get("provider", "provider_config.json")
        pr = validate_provider_config(provider, label=pl)
        errors.extend(pr["errors"])
        per_file["provider"] = pr
    if len(per_file) > 1:
        errors.extend(validate_matched_bundle_consistency(
            hero if isinstance(hero, dict) else None,
            storyboard if isinstance(storyboard, dict) else None,
            spec if isinstance(spec, dict) else None,
            asm_plan,
            provider if isinstance(provider, dict) else None,
            hero_label=lbl.get("hero", "hero_refs.json"),
            provider_label=lbl.get("provider", "provider_config.json"),
        ))
    out: dict[str, Any] = {"valid": not errors, "mode": mode, "checked": sorted(per_file.keys()), "errors": errors, "warnings": warnings, "per_file": per_file}
    if mode == "project" and any(any(m in str(e) for m in PROJECT_VERIFICATION_ERROR_MARKERS) for e in errors):
        out["anti_fabrication_hint"] = (
            "Live sourcing URLs or viral benchmark metrics are not yet verified. "
            "For offline/draft plans, re-run with --mode template and leave unverified URLs/dates empty, metrics null, and verified flags false. "
            "NEVER fabricate URLs, view counts, or true flags to satisfy --mode project."
        )
    if asm_plan:
        for tk in ("total_frames", "total_dur_s", "timeline", "fps"):
            if tk in asm_plan:
                out[tk] = asm_plan[tk]
    return out


def cmd_plan(args: argparse.Namespace) -> int:
    spec_arg = getattr(args, "spec_opt", None) or getattr(args, "spec", None)
    if getattr(args, "spec_opt", None) and getattr(args, "spec", None):
        print(_dump_json({"valid": False, "errors": ["Specify assembly_spec either positionally or via --spec, not both."]}))
        return 1
    targets = [(k, v) for k, v in (("spec", spec_arg), ("storyboard", getattr(args, "storyboard", None)), ("hero", getattr(args, "hero", None)), ("provider", getattr(args, "provider", None))) if v]
    if not targets:
        print(_dump_json({"valid": False, "errors": ["Provide at least one JSON path: positional <spec> or --spec/--storyboard/--hero/--provider."]}))
        return 1
    mode = str(getattr(args, "mode", "template") or "template")
    loaded: dict[str, Any] = {}
    labels: dict[str, str] = {}
    load_errs: list[str] = []
    for kind, raw_p in targets:
        fp = Path(raw_p)
        labels[kind] = fp.name
        if not fp.exists():
            load_errs.append(f"File not found: {fp}")
            continue
        try:
            loaded[kind] = load_json_strict(fp.read_text(encoding="utf-8"))
        except (ValueError, json.JSONDecodeError, OSError) as exc:
            load_errs.append(f"Invalid JSON ({fp.name}): {exc}")
    if load_errs:
        print(_dump_json({"valid": False, "errors": load_errs}))
        return 1
    if len(targets) == 1 and targets[0][0] == "spec" and mode == "template":
        res = analyze_assembly_spec(loaded["spec"])
        cp_errs = validate_assembly_overlay_copy(loaded["spec"], allow_post_exec=False, label=labels["spec"])
        if cp_errs:
            res["errors"] = list(res.get("errors") or []) + cp_errs
            res["valid"] = False
        print(_dump_json(res))
        return 0 if res["valid"] else 1
    res = validate_project_bundle(spec=loaded.get("spec"), storyboard=loaded.get("storyboard"), hero=loaded.get("hero"), provider=loaded.get("provider"), mode=mode, labels=labels)
    print(_dump_json(res))
    return 0 if res["valid"] else 1


def cmd_probe(args: argparse.Namespace) -> int:
    try:
        mp = Path(args.media)
        if not mp.exists():
            print(_dump_json({"status": "FAIL", "pass": False, "hard_fails": [f"Media not found: {mp}"]}))
            return 2
        exempts, web_r, silent_pdp = [], [], bool(args.silent_pdp)
        spec_obj = planned = None
        if args.spec:
            if args.exempt:
                print(_dump_json({"status": "FAIL", "pass": False, "hard_fails": ["Cannot combine --exempt with --spec; declare static_exempt_ranges inside assembly_spec.json."]}))
                return 2
            sp = Path(args.spec)
            if not sp.exists():
                print(_dump_json({"status": "FAIL", "pass": False, "hard_fails": [f"Spec not found: {sp}"]}))
                return 2
            spec_obj = load_json_strict(sp.read_text(encoding="utf-8"))
            if not isinstance(spec_obj, dict):
                print(_dump_json({"status": "FAIL", "pass": False, "hard_fails": ["Spec root must be JSON object."]}))
                return 2
            planned = analyze_assembly_spec(spec_obj, allow_post_exec=True)
            sam = spec_obj.get("audio_mode")
            if args.silent_pdp and sam != "silent_pdp":
                print(_dump_json({"status": "FAIL", "pass": False, "hard_fails": [f"Conflicting --silent-pdp flag with --spec audio_mode={sam!r}."]}))
                return 2
            if sam == "silent_pdp":
                silent_pdp = True
            for ex in spec_obj.get("static_exempt_ranges", []) or []:
                if isinstance(ex, dict) and _is_num(ex.get("t0")) and _is_num(ex.get("t1")) and float(ex["t1"]) > float(ex["t0"]):
                    exempts.append((float(ex["t0"]), float(ex["t1"])))
            tl = (planned or {}).get("timeline") or []
            for idx, seg in enumerate(spec_obj.get("segments") or []):
                if isinstance(seg, dict) and seg.get("source_type") == "web_recording" and idx < len(tl):
                    r0, r1 = tl[idx].get("out_t0"), tl[idx].get("out_t1")
                    if _is_num(r0) and _is_num(r1) and float(r1) > float(r0):
                        web_r.append((float(r0), float(r1)))
        for raw_ex in args.exempt or []:
            exempts.append(_parse_exempt_arg(raw_ex))

        mprof = args.motion_profile
        if spec_obj and isinstance(spec_obj.get("motion_profile"), str) and spec_obj["motion_profile"].strip() in VALID_MOTION_PROFILES and mprof == "standard":
            mprof = spec_obj["motion_profile"].strip()

        ff_bin, fp_bin, has_av = shutil.which("ffmpeg"), shutil.which("ffprobe"), _has_mod("av")
        if args.backend == "pyav" or (args.backend == "auto" and has_av):
            if not has_av:
                print(_dump_json({"status": "SKIPPED_NO_MEDIA_BACKEND", "pass": None, "reason": "Requested backend 'pyav' is not installed."}))
                return 2
            res = _probe_with_pyav(mp, exempts, silent_pdp, bool(args.screen_recording), args.black_profile, spec_obj=spec_obj, planned_spec=planned, web_recording_ranges=web_r, motion_profile=mprof)
        elif args.backend in ("auto", "ffmpeg_cli") and ff_bin and fp_bin:
            res = _probe_with_ffmpeg_cli(mp, ff_bin, fp_bin, exempts, silent_pdp, bool(args.screen_recording), args.black_profile, spec_obj=spec_obj, planned_spec=planned, web_recording_ranges=web_r, motion_profile=mprof)
        else:
            print(_dump_json({"status": "SKIPPED_NO_MEDIA_BACKEND", "pass": None, "reason": "Neither PyAV nor ffmpeg+ffprobe was found."}))
            return 2
        print(_dump_json(res))
        return 2 if res.get("status") == "INCOMPLETE" else (0 if res["pass"] else 1)
    except Exception as exc:
        print(_dump_json({"status": "ERROR", "pass": False, "hard_fails": [f"Probe error: {exc}"]}))
        return 2


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _bicubic_resize_1d(arr: Any, out_len: int, axis: int, np_mod: Any) -> Any:
    in_len = int(arr.shape[axis])
    if in_len == out_len:
        return arr
    src = (np_mod.arange(out_len, dtype=np_mod.float64) + 0.5) * (in_len / float(out_len)) - 0.5
    i0 = np_mod.floor(src).astype(np_mod.int64)
    f, a = src - i0, -0.5
    tm1, t0, t1, t2 = 1.0 + f, f, 1.0 - f, 2.0 - f
    ws = [a * (tm1 ** 3) - 5.0 * a * (tm1 ** 2) + 8.0 * a * tm1 - 4.0 * a, (a + 2.0) * (t0 ** 3) - (a + 3.0) * (t0 ** 2) + 1.0, (a + 2.0) * (t1 ** 3) - (a + 3.0) * (t1 ** 2) + 1.0, a * (t2 ** 3) - 5.0 * a * (t2 ** 2) + 8.0 * a * t2 - 4.0 * a]
    wsum = sum(ws)
    wn = [(w / wsum).astype(np_mod.float32) for w in ws]
    idxs = [np_mod.clip(i0 + off, 0, in_len - 1) for off in (-1, 0, 1, 2)]
    if axis == 1:
        return sum(arr[:, ix] * w[None, :] for ix, w in zip(idxs, wn))
    return sum(arr[ix, :] * w[:, None] for ix, w in zip(idxs, wn))


def _bicubic_resize_plane(plane: Any, out_h: int, out_w: int, np_mod: Any) -> Any:
    return _bicubic_resize_1d(_bicubic_resize_1d(plane.astype(np_mod.float32), out_w, 1, np_mod), out_h, 0, np_mod)


def _rotation_from_display_matrix(raw_bytes: bytes) -> int | None:
    if len(raw_bytes) < 36:
        return None
    try:
        m = struct.unpack("9i", raw_bytes[:36])
    except struct.error:
        return None
    s0, s1 = math.hypot(float(m[0]), float(m[3])), math.hypot(float(m[1]), float(m[4]))
    if s0 <= 1e-6 or s1 <= 1e-6:
        return None
    ccw = -math.degrees(math.atan2(float(m[1]) / s1, float(m[0]) / s0))
    return (int(round((-ccw) / 90.0)) * 90) % 360 if math.isfinite(ccw) else None


def _extract_side_data_rotation(side_data: Any) -> int | None:
    if not side_data:
        return None
    items = [(str(k), side_data[k]) for k in side_data.keys()] if hasattr(side_data, "keys") else [(str(getattr(e, "type", "") or getattr(e, "name", "") or e), e) for e in side_data]
    for kname, val in items:
        if "DISPLAYMATRIX" not in kname.upper() and "ROTAT" not in kname.upper():
            continue
        if _is_num(ra := getattr(val, "rotation", None)):
            return (int(round((-float(ra)) / 90.0)) * 90) % 360
        try:
            raw = bytes(val)
        except Exception:
            raw = b""
        if len(raw) >= 36 and (p := _rotation_from_display_matrix(raw)) is not None:
            return p
    return None


def _extract_stream_rotation(stream: Any, frame: Any = None) -> int:
    if frame is not None:
        if _is_num(fr := getattr(frame, "rotation", None)) and abs(float(fr)) > 1e-3:
            return (int(round((-float(fr)) / 90.0)) * 90) % 360
        if (sr := _extract_side_data_rotation(getattr(frame, "side_data", None))):
            return sr
    if (ssr := _extract_side_data_rotation(getattr(stream, "side_data", None))):
        return ssr
    for obj in (stream, frame):
        if isinstance(md := getattr(obj, "metadata", None), dict):
            for k, v in md.items():
                if isinstance(k, str) and k.strip().lower() == "rotate":
                    if (fv := _safe_float(v)) is not None:
                        return (int(round(fv / 90.0)) * 90) % 360
    return 0


def _parse_sar_ratio(raw_sar: object) -> float:
    if raw_sar is None or isinstance(raw_sar, bool):
        return 1.0
    if isinstance(raw_sar, (int, float, Fraction)):
        try:
            v = float(raw_sar)
            return v if (math.isfinite(v) and v > 0.0) else 1.0
        except Exception:
            return 1.0
    s = str(raw_sar).strip()
    if not s or s.upper() == "N/A":
        return 1.0
    for sep in (":", "/"):
        if sep in s:
            try:
                n, d = (float(p.strip()) for p in s.split(sep, 1))
                return (n / d) if (n > 0 and d > 0 and math.isfinite(n / d)) else 1.0
            except Exception:
                return 1.0
    v = _safe_float(s)
    return v if (v is not None and v > 0.0) else 1.0


def _extract_ffprobe_rotation(stream_meta: dict[str, Any]) -> int:
    for entry in stream_meta.get("side_data_list") or []:
        if isinstance(entry, dict) and any(tok in str(entry.get("side_data_type") or "").upper() for tok in ("DISPLAY MATRIX", "ROTAT")):
            if (rv := _safe_float(entry.get("rotation"))) is not None and abs(rv) > 1e-3:
                return (int(round((-rv) / 90.0)) * 90) % 360
    if isinstance(tags := stream_meta.get("tags"), dict):
        for k, v in tags.items():
            if isinstance(k, str) and k.strip().lower() == "rotate" and (rv := _safe_float(v)) is not None:
                return (int(round(rv / 90.0)) * 90) % 360
    return 0


def _compute_display_dims(width: int, height: int, sar: float, rotation_deg: int) -> tuple[int, int]:
    if width <= 0 or height <= 0:
        return (0, 0)
    dw, dh = int(width), int(height)
    if math.isfinite(sar) and sar > 0.0 and abs(sar - 1.0) > 1e-3:
        dw, dh = (max(1, int(round(dw * sar))), dh) if sar > 1.0 else (dw, max(1, int(round(dh / sar))))
    return (dh, dw) if rotation_deg in (90, 270) else (dw, dh)


def _compute_pre_rot_work_dims(width: int, height: int, sar: float, max_dim: int = FRAMING_PROBE_WORK_MAX_DIM) -> tuple[int, int]:
    if width <= 0 or height <= 0:
        return (0, 0)
    ws, hs = _compute_display_dims(width, height, sar, 0)
    if max(ws, hs) <= max_dim:
        return (ws, hs)
    sc = max_dim / float(max(ws, hs))
    tw, th = max(16, int(round(ws * sc))), max(16, int(round(hs * sc)))
    return (tw - (tw % 2 if tw > 16 else 0), th - (th % 2 if th > 16 else 0))


def _rotate_ndarray(arr: Any, rotation_deg: int, np_mod: Any) -> Any:
    return np_mod.rot90(arr, k={90: -1, 180: 2, 270: 1}[rotation_deg]) if rotation_deg in (90, 180, 270) else arr


def _fp_make_incomplete_result(*, backend: str, reason_codes: list[str], notes: list[str], screen_recording: bool = False, display_width: int = 0, display_height: int = 0, rotation_deg: int = 0, sar: float = 1.0, duration_s: float = 0.0, sampled_timestamps_s: list[float] | None = None, valid_frame_count: int = 0, skipped_dark_frames: int = 0) -> dict[str, Any]:
    codes = list(dict.fromkeys([*reason_codes, "FRAMING_PROBE_INCOMPLETE"]))
    return {
        "algorithm_version": FRAMING_PROBE_ALGORITHM_VERSION, "status": "INCOMPLETE", "verdict": "INCOMPLETE",
        "backend": backend, "screen_recording_context": bool(screen_recording), "reason_codes": codes,
        "display_width": int(display_width), "display_height": int(display_height), "rotation_deg": int(rotation_deg),
        "sar": round(float(sar) if (math.isfinite(sar) and sar > 0.0) else 1.0, 6),
        "duration_s": round(float(duration_s) if math.isfinite(duration_s) else 0.0, 4),
        "sampled_timestamps_s": list(sampled_timestamps_s or []), "valid_frame_count": int(valid_frame_count),
        "skipped_dark_frames": int(skipped_dark_frames),
        "scores": {"letterbox_ratio": 0.0, "pillarbox_ratio": 0.0, "blur_pad_ratio": 0.0, "blur_pad_feather_ratio": 0.0, "max_border_depth_ratio": 0.0},
        "detections": [], "notes": list(notes),
    }


def _fp_gaussian_blur_2d(arr: Any, sigma: float, np_mod: Any) -> Any:
    if sigma <= 0.3:
        return arr.astype(np_mod.float32)
    a = arr.astype(np_mod.float32)
    if a.ndim != 2:
        return np_mod.stack([_fp_gaussian_blur_2d(a[:, :, c], sigma, np_mod) for c in range(int(a.shape[2]))], axis=-1)
    rad = max(1, int(round(3.0 * sigma)))
    x = np_mod.arange(-rad, rad + 1, dtype=np_mod.float32)
    ker = np_mod.exp(-0.5 * (x / max(sigma, 1e-3)) ** 2)
    ker /= float(ker.sum())
    h, w = int(a.shape[0]), int(a.shape[1])
    px = np_mod.pad(a, ((0, 0), (rad, rad)), mode="edge")
    tmp = sum(float(wv) * px[:, i : i + w] for i, wv in enumerate(ker))
    py = np_mod.pad(tmp, ((rad, rad), (0, 0)), mode="edge")
    return sum(float(wv) * py[i : i + h, :] for i, wv in enumerate(ker))


def _fp_resize_2d(arr: Any, out_h: int, out_w: int, np_mod: Any) -> Any:
    h, w = int(arr.shape[0]), int(arr.shape[1])
    a = arr.astype(np_mod.float32)
    if h == out_h and w == out_w:
        return a
    if a.ndim != 2:
        return np_mod.stack([_fp_resize_2d(a[:, :, c], out_h, out_w, np_mod) for c in range(int(a.shape[2]))], axis=-1)
    ys = np_mod.clip(np_mod.linspace(0.0, max(0, h - 1), out_h), 0.0, max(0, h - 1))
    xs = np_mod.clip(np_mod.linspace(0.0, max(0, w - 1), out_w), 0.0, max(0, w - 1))
    y0, x0 = np_mod.floor(ys).astype(np_mod.int32), np_mod.floor(xs).astype(np_mod.int32)
    y1, x1 = np_mod.minimum(y0 + 1, max(0, h - 1)), np_mod.minimum(x0 + 1, max(0, w - 1))
    wy, wx = (ys - y0).astype(np_mod.float32), (xs - x0).astype(np_mod.float32)
    top = a[y0[:, None], x0[None, :]] * (1.0 - wx[None, :]) + a[y0[:, None], x1[None, :]] * wx[None, :]
    bot = a[y1[:, None], x0[None, :]] * (1.0 - wx[None, :]) + a[y1[:, None], x1[None, :]] * wx[None, :]
    return top * (1.0 - wy[:, None]) + bot * wy[:, None]


def _fp_laplacian_abs(gray: Any, np_mod: Any) -> Any:
    g = gray.astype(np_mod.float32)
    p = np_mod.pad(g, 1, mode="edge")
    return np_mod.abs(4.0 * g - p[:-2, 1:-1] - p[2:, 1:-1] - p[1:-1, :-2] - p[1:-1, 2:])


def _fp_sobel_axis(gray: Any, axis: int, np_mod: Any) -> Any:
    p = np_mod.pad(gray.astype(np_mod.float32), 1, mode="edge")
    if axis == 0:
        return np_mod.abs((p[2:, :-2] + 2.0 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2.0 * p[:-2, 1:-1] + p[:-2, 2:]))
    return np_mod.abs((p[:-2, 2:] + 2.0 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2.0 * p[1:-1, :-2] + p[2:, :-2]))


def _fp_dilate_mask_2d(mask: Any, ry: int, rx: int, np_mod: Any) -> Any:
    out = mask.copy()
    h, w = int(out.shape[0]), int(out.shape[1])
    if rx > 0 and w > 0:
        px = np_mod.pad(out, ((0, 0), (rx, rx)), mode="constant", constant_values=False)
        tmp = out.copy()
        for dx in range(-rx, rx + 1):
            if dx:
                tmp |= px[:, rx + dx : rx + dx + w]
        out = tmp
    if ry > 0 and h > 0:
        py = np_mod.pad(out, ((ry, ry), (0, 0)), mode="constant", constant_values=False)
        tmp = out.copy()
        for dy in range(-ry, ry + 1):
            if dy:
                tmp |= py[ry + dy : ry + dy + h, :]
        out = tmp
    return out


def _fp_pearson_corr(a: Any, b: Any, np_mod: Any, min_std: float = 1.5, mask: Any = None) -> float:
    if mask is not None:
        af = (a[mask, :] if a.ndim == 3 and mask.ndim == 2 else a[mask]).ravel().astype(np_mod.float64)
        bf = (b[mask, :] if b.ndim == 3 and mask.ndim == 2 else b[mask]).ravel().astype(np_mod.float64)
    else:
        af, bf = a.ravel().astype(np_mod.float64), b.ravel().astype(np_mod.float64)
    if af.size < 16 or bf.size != af.size:
        return 0.0
    sa, sb = float(af.std()), float(bf.std())
    if not (math.isfinite(sa) and math.isfinite(sb)) or sa < min_std or sb < min_std:
        return 0.0
    val = float(np_mod.dot(af - float(af.mean()), bf - float(bf.mean())) / (af.size * sa * sb))
    return val if math.isfinite(val) else 0.0


def _fp_rgb_to_full_gray(rgb: Any, np_mod: Any) -> Any:
    f = rgb.astype(np_mod.float32)
    return 0.2126 * f[:, :, 0] + 0.7152 * f[:, :, 1] + 0.0722 * f[:, :, 2]


def _fp_is_dark_gray(gray: Any, np_mod: Any) -> bool:
    return (float(gray.mean()) <= 10.0 and float(np_mod.percentile(gray, 95)) <= 18.0) or float(np_mod.percentile(gray, 98)) <= 16.0


def _fp_extract_fast_gray(frame: Any, rot: int, np_mod: Any) -> Any | None:
    fw, fh = int(frame.width or 0), int(frame.height or 0)
    if fw < 16 or fh < 16:
        return None
    fmt = getattr(frame, "format", None)
    fn = str(getattr(fmt, "name", "") or "").lower()
    max_b = max((int(getattr(c, "bits", 8) or 8) for c in (getattr(fmt, "components", None) or ())), default=8)
    if max_b <= 8 and not any(t in fn for t in ("10", "12", "14", "16", "p010", "p016", "f32")) and len(frame.planes) > 0 and fn.startswith(("yuv", "nv12", "nv21", "gray")) and not fn.startswith(("yuyv", "uyvy")):
        p0 = frame.planes[0]
        ls = int(p0.line_size)
        raw_y = np_mod.frombuffer(p0, dtype=np_mod.uint8)
        if raw_y.size >= fh * ls and ls >= fw:
            sub_y = raw_y[: fh * ls].reshape(fh, ls)[:fh, :fw][:: max(1, fh // 96), :: max(1, fw // 96)].astype(np_mod.float32)
            if fn.startswith("yuv") and not fn.startswith("yuvj") and getattr(frame, "color_range", 0) != 2:
                sub_y = np_mod.clip((sub_y - 16.0) * (255.0 / 219.0), 0.0, 255.0)
            return _rotate_ndarray(sub_y, rot, np_mod)
    sc = min(1.0, 96.0 / float(max(fw, fh)))
    rf = frame.reformat(width=max(16, int(round(fw * sc))), height=max(16, int(round(fh * sc))), format="rgb24", interpolation="AREA")
    return _fp_rgb_to_full_gray(_rotate_ndarray(rf.to_ndarray(), rot, np_mod), np_mod)


def _fp_fast_border_anomaly(gray_small: Any, np_mod: Any) -> tuple[bool, tuple[float, float, float, float]]:
    h, w = int(gray_small.shape[0]), int(gray_small.shape[1])
    if h < 12 or w < 12:
        return (False, (0.0, 0.0, 1.0, 1.0))
    g = gray_small.astype(np_mod.float32)

    def _sdark(strip: Any) -> float:
        df = float((strip <= 18.0).mean())
        if 0.45 <= df < 0.72:
            cl = strip[strip < 80.0]
            if cl.size >= int(strip.size * 0.45):
                return max(df, float((cl <= 18.0).mean()))
        return df

    bhn, bhw, bwn, bww = max(2, int(round(h * 0.06))), max(3, int(round(h * 0.12))), max(2, int(round(w * 0.06))), max(3, int(round(w * 0.12)))
    tb_d = max(_sdark(g[:bhn, :]), _sdark(g[h - bhn :, :]), _sdark(g[:bhw, :]), _sdark(g[h - bhw :, :]))
    lr_d = max(_sdark(g[:, :bwn]), _sdark(g[:, w - bwn :]), _sdark(g[:, :bww]), _sdark(g[:, w - bww :]))

    grad = np_mod.abs(g[:-1, 1:] - g[:-1, :-1]) + np_mod.abs(g[1:, :-1] - g[:-1, :-1])
    gh, gw = int(grad.shape[0]), int(grad.shape[1])
    gc = g[:gh, :gw]
    keep = ~_fp_dilate_mask_2d((gc >= 195.0) & ((gc >= 235.0).mean(axis=1) < 0.80)[:, None], 1, 1, np_mod)
    _mm = lambda ag, km: float(ag[km].mean()) if (km.any() and float(km.mean()) >= 0.20) else float(ag.mean())
    gbh, gbw = max(2, int(round(gh * 0.10))), max(2, int(round(gw * 0.10)))
    mtb = _mm(grad[gh // 3 : max(gh // 3 + 2, (2 * gh) // 3), :], keep[gh // 3 : max(gh // 3 + 2, (2 * gh) // 3), :])
    mlr = _mm(grad[:, gw // 3 : max(gw // 3 + 2, (2 * gw) // 3)], keep[:, gw // 3 : max(gw // 3 + 2, (2 * gw) // 3)])
    tb_b = (min(_mm(grad[:gbh, :], keep[:gbh, :]), _mm(grad[gh - gbh :, :], keep[gh - gbh :, :])) / mtb) if mtb >= 2.0 else 1.0
    lr_b = (min(_mm(grad[:, :gbw], keep[:, :gbw]), _mm(grad[:, gw - gbw :], keep[:, gw - gbw :])) / mlr) if mlr >= 2.0 else 1.0
    return (tb_d >= 0.72 or lr_d >= 0.72 or tb_b <= 0.30 or lr_b <= 0.30), (tb_d, lr_d, tb_b, lr_b)


def _fp_analyze_black_axis(gray: Any, max_scan_depth_ratio: float, np_mod: Any) -> dict[str, Any] | None:
    length, span = int(gray.shape[0]), int(gray.shape[1])
    min_d, max_d = max(4, int(round(length * 0.06))), min(length // 2 - 4, int(round(length * max_scan_depth_ratio)))
    if max_d < min_d or span < 16 or length < 32:
        return None
    rdf_all = (gray <= 18.0).mean(axis=1)
    rp50_all, rp90_all = np_mod.percentile(gray, 50, axis=1), np_mod.percentile(gray, 90, axis=1)
    margin = max(2, int(round(span * 0.06)))

    def _row_txt_dark(g_arr: Any, rdf_a: Any, r_idx: int) -> tuple[bool, float]:
        rv, df = g_arr[r_idx, :], float(rdf_a[r_idx])
        if df < 0.14:
            return (False, df)
        mpx = np_mod.concatenate([rv[:margin], rv[span - margin :]])
        mpure = float(mpx.mean()) <= 8.0 and float(mpx.std()) <= 4.5 and float((mpx <= 18.0).mean()) >= 0.94
        mdark = float(rv[:margin].mean()) <= 14.0 and float(rv[span - margin :].mean()) <= 14.0
        dk_all = rv[rv <= 18.0]
        if not mpure and (dk_all.size == 0 or float(dk_all.mean()) > 9.0 or float(dk_all.std()) > 4.5):
            return (False, df)
        if mdark and df >= 0.55 and float(np_mod.percentile(rv, 50)) <= 12.0 and (mpure or (dk_all.size > 0 and float(dk_all.mean()) <= 9.0 and float(dk_all.std()) <= 4.5)):
            return (True, max(df, 0.92))
        if not (df >= 0.85 or mdark):
            return (False, df)
        mid_r = rv[margin : span - margin]
        thr = max(8.0, float(mpx.mean()) + 6.0) if (mpure and mid_r.size > 0 and float(mid_r.max()) >= 22.0) else (18.0 if mpure else (22.0 if mdark else 50.0))
        br = rv > thr
        for nr in (r_idx - 1, r_idx + 1):
            if 0 <= nr < max_d and float(rdf_a[nr]) >= 0.14:
                nv = g_arr[nr, :]
                if float(nv[:margin].mean()) <= 14.0 and float(nv[span - margin :].mean()) <= 14.0:
                    br = br | (nv > thr)
        if mdark:
            br = br.copy()
            br[:margin] = br[span - margin :] = False
        cl = rv[~_fp_dilate_mask_2d(br[None, :], 0, 1, np_mod)[0]]
        if cl.size < max(8, int(span * 0.14)):
            return (False, df)
        cdf, dk = float((cl <= 18.0).mean()), cl[cl <= 18.0]
        return (bool(dk.size and cdf >= 0.90 and float(np_mod.percentile(cl, 50)) <= 12.0 and float(dk.mean()) <= 9.5 and float(dk.std()) <= 5.0), cdf)

    def _scan_side(from_end: bool) -> dict[str, Any] | None:
        g, rdf, rp50, rp90 = (gray[::-1, :], rdf_all[::-1], rp50_all[::-1], rp90_all[::-1]) if from_end else (gray, rdf_all, rp50_all, rp90_all)
        d, rcdf = 0, []
        while d < max_d:
            df = float(rdf[d])
            if df >= 0.94 and float(rp50[d]) <= 12.0 and float(rp90[d]) <= 18.0:
                rcdf.append(df); d += 1; continue
            ok_t, cdf = _row_txt_dark(g, rdf, d)
            if ok_t:
                rcdf.append(cdf); d += 1; continue
            break
        while d > 0 and rcdf[d - 1] < 0.75:
            d -= 1
        if d < min_d:
            return None
        band = g[:d, :]
        raw_df, raw_bf = float((band <= 18.0).mean()), float((band >= 50.0).mean())
        btm = _fp_dilate_mask_2d(band >= 50.0, 1, 1, np_mod) if (raw_df >= 0.40 and 0.0 < raw_bf <= 0.55) else np_mod.zeros(band.shape, dtype=bool)
        if raw_df >= 0.40:
            for br in range(d):
                rv = band[br, :]
                mr = np_mod.concatenate([rv[:margin], rv[span - margin :]])
                if float((rv <= 18.0).mean()) >= 0.14 and float(mr.mean()) <= 14.0 and float((mr <= 18.0).mean()) >= 0.90:
                    ms = rv[margin : span - margin]
                    mp = float(mr.mean()) <= 8.0 and float(mr.std()) <= 4.5 and float((mr <= 18.0).mean()) >= 0.94
                    mthr = max(8.0, float(mr.mean()) + 6.0) if (mp and ms.size > 0 and float(ms.max()) >= 22.0) else 18.0
                    mnd = ms > mthr
                    if mnd.any():
                        btm[br, margin : span - margin] |= _fp_dilate_mask_2d(mnd[None, :], 0, 1, np_mod)[0]
                    elif float(mr.mean()) <= 8.0 and float(ms.mean()) > 8.0:
                        btm[br, margin : span - margin] = True
        if float(btm.mean()) > 0.65:
            return None
        cb = band[~btm]
        if cb.size < int(band.size * 0.35):
            return None
        bdf, dk_px = float((cb <= 18.0).mean()), cb[cb <= 18.0]
        if dk_px.size == 0:
            return None
        dmean, dstd = float(dk_px.mean()), float(dk_px.std())
        if bdf < 0.90 or float(np_mod.percentile(cb, 50)) > 12.0 or float(np_mod.percentile(cb, 90)) > 18.0 or dmean > 9.5 or dstd > 5.0:
            return None
        gap = max(2, min(8, int(round(length * 0.03))))
        os_, in_s = g[max(0, d - gap) : d, :], g[d : min(length, d + gap), :]
        otm = btm[max(0, d - gap) : d, :]
        if os_.shape[0] == 0 or in_s.shape[0] == 0:
            return None
        out_dk = step_j = aligned = 0
        slo, shi = max(0, d - gap), min(length, d + gap + 1)
        for ks in range(8):
            x0, x1 = (ks * span) // 8, max((ks * span) // 8 + 1, ((ks + 1) * span) // 8)
            ocl = os_[:, x0:x1][~otm[:, x0:x1]] if (~otm[:, x0:x1]).any() else os_[:, x0:x1].ravel()
            isl = in_s[:, x0:x1]
            if float(np_mod.median(ocl)) <= 14.0:
                out_dk += 1
                if (float(isl.mean()) - float(ocl.mean()) >= 10.0) or (float(np_mod.percentile(isl, 80)) >= 26.0) or (float((isl <= 18.0).mean()) <= 0.70):
                    step_j += 1
                win = g[slo:shi, x0:x1].copy()
                if slo < d:
                    ov_r = min(d, shi) - slo
                    win[:ov_r][btm[slo : slo + ov_r, x0:x1]] = 0.0
                hits = np_mod.where((win.mean(axis=1) > 20.0) | (np_mod.percentile(win, 80, axis=1) > 24.0))[0]
                if hits.size > 0 and abs((slo + int(hits[0])) - d) <= 2:
                    aligned += 1
        if out_dk < 7 or step_j < 5 or aligned < 4:
            return None
        has_txt = bool((float((band >= 30.0).mean()) >= 0.001 or float((band >= 90.0).mean()) >= 0.0004) and raw_df < 0.9995)
        return {"depth": d, "depth_ratio": d / float(length), "band_dark_frac": bdf, "dark_mean": dmean, "dark_std": dstd, "step_jump_slices": step_j, "aligned_slices": aligned, "has_text_overlay": has_txt}

    near, far = _scan_side(False), _scan_side(True)
    if near is None and far is None:
        return None
    interior = gray[(near["depth"] if near else 0) : length - (far["depth"] if far else 0), :]
    if interior.shape[0] < max(8, int(round(length * 0.14))) or float(np_mod.percentile(interior, 90)) < 32.0 or (float(interior.mean()) < 20.0 and float(interior.std()) < 14.0):
        return None
    if near and far:
        return {"sides": "both", "near_depth_ratio": near["depth_ratio"], "far_depth_ratio": far["depth_ratio"], "max_depth_ratio": max(near["depth_ratio"], far["depth_ratio"]), "dark_frac": 0.5 * (near["band_dark_frac"] + far["band_dark_frac"]), "has_text_overlay": bool(near["has_text_overlay"] or far["has_text_overlay"])}
    s = near or far
    assert s is not None
    if (s["has_text_overlay"] and s["depth_ratio"] < 0.16) or s["depth_ratio"] < 0.10 or s["band_dark_frac"] < 0.95 or s["dark_mean"] > 7.5 or s["dark_std"] > 3.8 or s["step_jump_slices"] < 6 or s["aligned_slices"] < 6:
        return None
    return {"sides": "near" if near else "far", "near_depth_ratio": s["depth_ratio"] if near else 0.0, "far_depth_ratio": s["depth_ratio"] if far else 0.0, "max_depth_ratio": s["depth_ratio"], "dark_frac": s["band_dark_frac"], "has_text_overlay": bool(s["has_text_overlay"])}


def _fp_analyze_blur_axis(rgb: Any, gray: Any, max_scan_depth_ratio: float, np_mod: Any) -> dict[str, Any] | None:
    length, span = int(gray.shape[0]), int(gray.shape[1])
    min_d, max_d = max(4, int(round(length * 0.06))), min(length // 2 - 4, int(round(length * max_scan_depth_ratio)))
    if max_d < min_d or span < 24 or length < 48:
        return None
    lap, rgb_f = _fp_laplacian_abs(gray, np_mod), rgb.astype(np_mod.float32)
    chroma = np_mod.max(rgb_f, axis=2) - np_mod.min(rgb_f, axis=2)
    bright_txt = (((chroma <= 55.0) & (gray >= 195.0)) | ((chroma <= 72.0) & (gray >= 130.0) & (gray >= np_mod.percentile(gray, 15, axis=1)[:, None] + 28.0) & (lap >= 8.0))) & ((gray >= 235.0).mean(axis=1) < 0.80)[:, None]
    keep_mask = ~_fp_dilate_mask_2d(bright_txt, 2, 2, np_mod)
    kcnt, min_kr = keep_mask.sum(axis=1), max(4, int(round(span * 0.15)))
    _masked_rows = lambda mat: np_mod.array([float(mat[r, keep_mask[r]].mean()) if int(kcnt[r]) >= min_kr else float(mat[r].mean()) for r in range(length)], dtype=np_mod.float32)
    row_lap = _masked_rows(lap)

    clo = min(length // 2 - 2, max(max_d, int(round(length * 0.42))))
    c_med = float(np_mod.median(row_lap[clo : max(clo + 4, length - clo)]))
    if not math.isfinite(c_med) or c_med < 2.5:
        return None
    s_lap = np_mod.convolve(np_mod.pad(row_lap, 1, mode="edge"), np_mod.array([0.25, 0.5, 0.25], dtype=np_mod.float32), mode="valid")
    low_t, high_t, hi70_t = max(1.0, 0.22 * c_med), max(2.0, 0.45 * c_med), max(2.5, 0.70 * c_med)

    def _scan_low(a1: Any) -> int:
        i = 0
        while i < max_d and (float(a1[i]) <= low_t or (i + 2 < max_d and float(a1[i + 1]) <= low_t and float(a1[i + 2]) <= low_t)):
            i += 1
        return i

    rev_s = s_lap[::-1]
    dn_lo_0, df_lo_0 = _scan_low(s_lap), _scan_low(rev_s)
    near_has, far_has = dn_lo_0 >= min_d, df_lo_0 >= min_d
    if not near_has and not far_has:
        return None
    hi_cap = min(max_d + int(round(length * 0.14)), length // 2 - 3)

    def _rise(a1: Any, st: int, thr: float) -> int:
        while st < hi_cap and float(a1[st]) < thr:
            st += 1
        return st

    dn_hi_0, dn_70_0 = (_rise(s_lap, dn_lo_0, high_t), _rise(s_lap, dn_lo_0, hi70_t)) if near_has else (0, 0)
    df_hi_0, df_70_0 = (_rise(rev_s, df_lo_0, high_t), _rise(rev_s, df_lo_0, hi70_t)) if far_has else (0, 0)
    row_sob = _masked_rows(_fp_sobel_axis(gray, axis=0, np_mod=np_mod))

    def _col_demeaned_corr(bg: Any, cg: Any, km: Any) -> float:
        bres, cres, v2d = np_mod.empty_like(bg, dtype=np_mod.float32), np_mod.empty_like(cg, dtype=np_mod.float32), km.copy()
        for cx in range(int(bg.shape[1])):
            ck = km[:, cx]
            if int(ck.sum()) >= 3:
                bres[:, cx], cres[:, cx] = bg[:, cx] - float(bg[ck, cx].mean()), cg[:, cx] - float(cg[ck, cx].mean())
            else:
                v2d[:, cx] = False
        return _fp_pearson_corr(bres, cres, np_mod, min_std=0.5, mask=v2d)

    def _vvar(bg: Any, km: Any) -> float:
        cpx = bg[km]
        if cpx.size < 16 or (tv := float(cpx.var())) < 1e-6:
            return 0.0
        sqs, cnt = 0.0, 0
        for cx in range(int(bg.shape[1])):
            ck = km[:, cx]
            if (nk := int(ck.sum())) >= 3:
                vals = bg[ck, cx]
                sqs += float(((vals - float(vals.mean())) ** 2).sum())
                cnt += nk
        return 0.0 if cnt < 16 else (sqs / float(cnt)) / tv

    def _eval_config(use_near: bool, use_far: bool) -> dict[str, Any] | None:
        is_dual = use_near and use_far
        dn_lo, df_lo = (dn_lo_0 if use_near else 0), (df_lo_0 if use_far else 0)
        dn_hi, df_hi = (dn_hi_0 if use_near else 0), (df_hi_0 if use_far else 0)
        dn_70, df_70 = (dn_70_0 if use_near else 0), (df_70_0 if use_far else 0)
        if (not is_dual and (dn_lo if use_near else df_lo) < max(min_d, int(round(length * 0.10)))) or dn_hi + df_hi >= length - 8:
            return None
        fg_cl = row_lap[dn_hi : length - df_hi]
        eff_c = float(np_mod.median(fg_cl)) if fg_cl.size >= 8 else c_med
        if not math.isfinite(eff_c) or eff_c < 2.5:
            return None

        sides_cfg = [(True, slice(0, dn_lo)), (False, slice(length - df_lo, length))]
        active_sides = [(is_n, sl) for is_n, sl in sides_cfg if (dn_lo if is_n else df_lo) > 0]
        s_stds, s_sharp, raw_parts = [], [], []
        for _, sl in active_sides:
            og, km = gray[sl, :], keep_mask[sl, :]
            raw_parts.append(og.ravel())
            if float((og <= 18.0).mean()) >= 0.85 or float((og >= 240.0).mean()) >= 0.85 or float(km.mean()) < 0.20:
                return None
            s_stds.append(float(og[km].std()))
            s_sharp.append(float(row_lap[sl].mean()) / max(eff_c, 1e-6))
        outer_raw = np_mod.concatenate(raw_parts)
        if float((outer_raw <= 18.0).mean()) >= 0.85 or float((outer_raw >= 240.0).mean()) >= 0.85 or min(s_stds) < (2.2 if is_dual else 3.0) or max(s_stds) < 3.0:
            return None
        sharp_r = sum(s_sharp) / float(len(s_sharp))
        if sharp_r > (0.22 if is_dual else 0.18) or max(s_sharp) > 0.25:
            return None

        slice_ok = valid_sl = 0
        for ks in range(6):
            x0, x1 = (ks * span) // 6, max((ks * span) // 6 + 1, ((ks + 1) * span) // 6)
            ins, inkm = lap[dn_hi : length - df_hi, x0:x1], keep_mask[dn_hi : length - df_hi, x0:x1]
            in_m = float(ins[inkm].mean()) if float(inkm.mean()) >= 0.15 else float(ins.mean())
            ov = [float(lap[sl, x0:x1][keep_mask[sl, x0:x1]].mean()) for _, sl in active_sides if float(keep_mask[sl, x0:x1].mean()) >= 0.15]
            if not ov:
                continue
            valid_sl += 1
            if in_m >= 2.2 and (sum(ov) / len(ov)) / max(in_m, 1e-6) <= 0.25:
                slice_ok += 1
        if valid_sl < 4 or slice_ok < (valid_sl if valid_sl == 4 else valid_sl - 1):
            return None

        dn_mid, df_mid = ((dn_lo + dn_hi) // 2 if use_near else 0), ((df_lo + df_hi) // 2 if use_far else 0)
        fg_sob = row_sob[dn_hi : length - df_hi]
        sob_ref = max(float(np_mod.median(fg_sob)) if fg_sob.size else float(np_mod.median(row_sob)), 1.0)
        wrad = max(2, int(round(length * 0.02)))
        sob_pks, ramps, r70s = [], [], []
        if use_near:
            sob_pks.append(float(row_sob[max(1, dn_mid - wrad) : min(length - 1, dn_mid + wrad + 1)].max()) / sob_ref)
            ramps.append(dn_hi - dn_lo); r70s.append(dn_70 - dn_lo)
        if use_far:
            sob_pks.append(float(row_sob[max(1, length - df_mid - wrad) : min(length - 1, length - df_mid + wrad + 1)].max()) / sob_ref)
            ramps.append(df_hi - df_lo); r70s.append(df_70 - df_lo)
        min_sob, ramp_px, max_ramp, max_r70 = min(sob_pks), sum(ramps) / float(len(ramps)), max(ramps), max(r70s)

        guard = max(1, min(4, int(round(0.015 * length))))
        dp_n, dp_f = (max(4, dn_lo - guard) if use_near else 0), (max(4, df_lo - guard) if use_far else 0)
        fg_g = gray[(max(min_d, min(max_d, dn_lo)) if use_near else 0) : length - (max(min_d, min(max_d, df_lo)) if use_far else 0), :]
        fg_rgb = rgb_f[(max(min_d, min(max_d, dn_lo)) if use_near else 0) : length - (max(min_d, min(max_d, df_lo)) if use_far else 0), :, :]
        if fg_g.shape[0] < 8:
            return None

        band_sides = []
        if use_near:
            band_sides.append(("near", dp_n, gray[:dp_n, :], rgb_f[:dp_n, :, :], keep_mask[:dp_n, :]))
        if use_far:
            band_sides.append(("far", dp_f, gray[length - dp_f :, :], rgb_f[length - dp_f :, :, :], keep_mask[length - dp_f :, :]))

        fg_ch_std = float((fg_rgb - fg_g[:, :, None]).std())
        out_ch_std = float(np_mod.concatenate([(br - bg[:, :, None])[km, :].ravel() for _, _, bg, br, km in band_sides]).std())
        use_rgb = fg_ch_std >= 5.0 and out_ch_std >= 3.5

        esn = min(12, int(fg_g.shape[0]))
        c_edge, v_vars, act_p, act_m = {}, [], [], []
        for sname, _, bg, _, km in band_sides:
            eb_src = fg_g[:esn, :] if sname == "near" else fg_g[-esn:, :]
            c_edge[sname] = _fp_pearson_corr(bg, np_mod.broadcast_to(_fp_gaussian_blur_2d(eb_src, 4.0, np_mod).mean(axis=0, keepdims=True), bg.shape), np_mod, mask=km)
            v_vars.append(_vvar(bg, km))
            cmed = float(np_mod.median(bg[km])) if km.any() else float(bg.mean())
            act_p.append(_fp_resize_2d(np_mod.where(km, bg, cmed), 8, 16, np_mod).ravel())
            act_m.append(_fp_resize_2d(km.astype(np_mod.float32), 8, 16, np_mod).ravel() >= 0.70)
        actual_patch, patch_mask, fg_patch = np_mod.concatenate(act_p), np_mod.concatenate(act_m), _fp_resize_2d(fg_g, 12, 16, np_mod).ravel()

        cw = max(8, int(round(span * fg_g.shape[0] / float(length))))
        cx0 = max(0, (span - cw) // 2)
        cx1 = min(span, cx0 + cw)
        st_bg, zc_bg = _fp_resize_2d(fg_g, length, span, np_mod), _fp_resize_2d(fg_g[:, cx0:cx1], length, span, np_mod)
        rf_g = {s: ((fg_g[:dp, :][::-1, :] if s == "near" else fg_g[-dp:, :][::-1, :]) if fg_g.shape[0] >= dp else _fp_resize_2d(fg_g[::-1, :], dp, span, np_mod)) for s, dp, _, _, _ in band_sides}
        st_bc = _fp_resize_2d(fg_rgb, length, span, np_mod) if use_rgb else None
        zc_bc = _fp_resize_2d(fg_rgb[:, cx0:cx1, :], length, span, np_mod) if use_rgb else None
        rf_c = ({s: ((fg_rgb[:dp, :, :][::-1, :, :] if s == "near" else fg_rgb[-dp:, :, :][::-1, :, :]) if fg_rgb.shape[0] >= dp else _fp_resize_2d(fg_rgb[::-1, :, :], dp, span, np_mod)) for s, dp, _, _, _ in band_sides} if use_rgb else {})

        best_corr = best_min = best_gain = best_c2d = -1.0
        best_mode, best_mp, best_vvar = "none", None, max(v_vars)
        for sig in (max(3.5, length * 0.022), max(7.5, length * 0.048)):
            st_g, zc_g = _fp_gaussian_blur_2d(st_bg, sig, np_mod), _fp_gaussian_blur_2d(zc_bg, sig, np_mod)
            rf_gb = {s: _fp_gaussian_blur_2d(arr, sig, np_mod) for s, arr in rf_g.items()}
            st_c = _fp_gaussian_blur_2d(st_bc, sig, np_mod) if st_bc is not None else None
            zc_c = _fp_gaussian_blur_2d(zc_bc, sig, np_mod) if zc_bc is not None else None
            rf_cb = {s: _fp_gaussian_blur_2d(arr, sig, np_mod) for s, arr in rf_c.items()}
            cand_maps = [
                ("stretch", {s: (st_g[:dp, :] if s == "near" else st_g[length - dp :, :]) for s, dp, _, _, _ in band_sides}, {s: (st_c[:dp, :, :] if s == "near" else st_c[length - dp :, :, :]) for s, dp, _, _, _ in band_sides} if st_c is not None else {}),
                ("zoom_cover", {s: (zc_g[:dp, :] if s == "near" else zc_g[length - dp :, :]) for s, dp, _, _, _ in band_sides}, {s: (zc_c[:dp, :, :] if s == "near" else zc_c[length - dp :, :, :]) for s, dp, _, _, _ in band_sides} if zc_c is not None else {}),
                ("reflect", rf_gb, rf_cb),
            ]
            for mname, mg_map, mc_map in cand_maps:
                sc, sg, sc2, mpp = [], [], [], []
                for s, _, bg, br, km in band_sides:
                    mg = mg_map[s]
                    cy = _fp_pearson_corr(bg, mg, np_mod, mask=km)
                    cval = (0.65 * cy + 0.35 * _fp_pearson_corr(br, mc_map[s], np_mod, mask=km)) if (use_rgb and s in mc_map) else cy
                    sc.append(cval); sg.append(cy - c_edge[s]); sc2.append(_col_demeaned_corr(bg, mg, km)); mpp.append(_fp_resize_2d(mg, 8, 16, np_mod).ravel())
                avg_c = sum(sc) / float(len(sc))
                if avg_c > best_corr:
                    best_corr, best_min, best_mode, best_gain, best_c2d, best_mp = avg_c, min(sc), mname, max(sg), max(sc2), np_mod.concatenate(mpp)

        max_hr = max(1.5, 0.012 * length)
        has_cliff = max_ramp <= max(9, int(round(0.032 * length))) and max_r70 <= max(16, int(round(0.058 * length)))
        has_2d = best_vvar >= 0.10 and best_gain >= 0.08 and best_c2d >= 0.35
        if is_dual:
            is_hard = has_2d and ramp_px <= max_hr and ((sharp_r <= 0.18 and min_sob >= 1.35 and best_corr >= 0.55 and best_min >= 0.35) or (sharp_r <= 0.15 and slice_ok == valid_sl and min_sob >= 1.75 and best_corr >= 0.50 and best_min >= 0.32))
            is_feath = not is_hard and has_cliff and has_2d and ((sharp_r <= 0.18 and best_corr >= 0.60 and best_min >= 0.42) or (sharp_r <= 0.12 and slice_ok == valid_sl and best_vvar >= 0.30 and best_gain >= 0.25 and best_c2d >= 0.45 and best_corr >= 0.50 and best_min >= 0.40))
            is_susp = not is_hard and not is_feath and has_cliff and has_2d and sharp_r <= 0.14 and slice_ok == valid_sl and best_corr >= 0.48 and best_min >= 0.35 and (min_sob >= 1.25 or best_corr >= 0.54)
        else:
            is_hard = has_2d and sharp_r <= 0.16 and min_sob >= 1.45 and ramp_px <= max_hr and best_corr >= 0.62
            is_feath = not is_hard and has_cliff and has_2d and sharp_r <= 0.18 and best_corr >= 0.66
            is_susp = not is_hard and not is_feath and has_cliff and has_2d and sharp_r <= 0.14 and slice_ok == valid_sl and best_corr >= 0.56 and (min_sob >= 1.35 or best_corr >= 0.62)
        if not (is_hard or is_feath or is_susp):
            return None
        nr, fr = (dn_mid / float(length) if use_near else 0.0), (df_mid / float(length) if use_far else 0.0)
        return {
            "kind": "blur_pad" if is_hard else ("blur_pad_feathered" if is_feath else "blur_pad_suspect"),
            "sides": "both" if is_dual else ("near" if use_near else "far"),
            "near_depth_ratio": nr, "far_depth_ratio": fr, "max_depth_ratio": max(nr, fr),
            "sharp_ratio": sharp_r, "slice_ok": slice_ok, "min_sob_pk": min_sob, "ramp_px": ramp_px,
            "best_corr": best_corr, "best_min_corr": best_min, "mapping": best_mode,
            "actual_patch": actual_patch, "mapped_patch": best_mp, "patch_mask": patch_mask, "fg_patch": fg_patch,
        }

    if near_has and far_has and (dh := _eval_config(True, True)) is not None:
        return dh
    shits = [h for ok, args in ((near_has, (True, False)), (far_has, (False, True))) if ok and (h := _eval_config(*args)) is not None]
    return max(shits, key=lambda r: (float(r["best_corr"]), float(r["max_depth_ratio"]))) if shits else None


def _fp_compute_time_weights(timestamps_s: list[float], duration_s: float) -> list[float]:
    n = len(timestamps_s)
    if n <= 1:
        return [] if n == 0 else [max(duration_s, 1e-3)]
    end_t = max(duration_s, timestamps_s[-1])
    return [max(1e-4, (end_t if i == n - 1 else 0.5 * (timestamps_s[i] + timestamps_s[i + 1])) - (0.0 if i == 0 else 0.5 * (timestamps_s[i - 1] + timestamps_s[i]))) for i in range(n)]


def _fp_temporal_veto_static_bg(run_records: list[dict[str, Any]], np_mod: Any) -> bool:
    if len(run_records) < 3:
        return False
    fg_d, mp_d, ac_d, d_c = [], [], [], []
    is_single = any(str(r.get("sides") or "both") != "both" for r in run_records)
    for pr, cr in zip(run_records, run_records[1:]):
        pfg, cfg, pmp, cmp_, pac, cac = pr.get("fg_patch"), cr.get("fg_patch"), pr.get("mapped_patch"), cr.get("mapped_patch"), pr.get("actual_patch"), cr.get("actual_patch")
        if any(x is None for x in (pfg, cfg, pmp, cmp_, pac, cac)) or pmp.size != cmp_.size or pac.size != cac.size:
            continue
        ppm, cpm = pr.get("patch_mask"), cr.get("patch_mask")
        vm = (ppm & cpm) if (ppm is not None and cpm is not None and ppm.size == cpm.size == pac.size) else None
        if vm is not None and int(vm.sum()) < 16:
            continue
        dmp, dac = cmp_ - pmp, cac - pac
        fg_d.append(float(np_mod.abs(cfg - pfg).mean()))
        mp_d.append(float(np_mod.abs(dmp[vm] if vm is not None else dmp).mean()))
        ac_d.append(float(np_mod.abs(dac[vm] if vm is not None else dac).mean()))
        d_c.append(_fp_pearson_corr(dac, dmp, np_mod, min_std=0.8, mask=vm))
    if not fg_d:
        return False
    mfg, mmp, mac, mdc = (float(np_mod.median(v)) for v in (fg_d, mp_d, ac_d, d_c))
    return bool(mfg >= 3.5 and mmp >= 1.8 and ((mac < 0.25 * mmp and mdc < 0.20) or (is_single and (mac < 0.25 * mmp or mdc < 0.22))))


def _fp_check_truncation(decoded_count: int, declared_frames: int, decoded_dur: float, ref_dur: float) -> str | None:
    if declared_frames > 0 and decoded_count < max(1, declared_frames - max(2, int(math.ceil(declared_frames * 0.15)))):
        return f"Truncated media stream: decoded {decoded_count} frame(s) vs declared {declared_frames} frame(s)."
    if ref_dur > 0.5 and decoded_dur < ref_dur - max(0.5, ref_dur * 0.20):
        return f"Truncated media stream: decoded duration {decoded_dur:.3f}s vs declared {ref_dur:.3f}s."
    return None


def _fp_thin_buffer(buf: list[tuple[float, Any]], target_max: int) -> list[tuple[float, Any]]:
    if len(buf) <= target_max:
        return buf
    if target_max <= 2:
        return [buf[0], buf[-1]]
    return [buf[i] for i in sorted({int(round(i * (len(buf) - 1) / float(target_max - 1))) for i in range(target_max)})]


class _FpFrameCollector:
    """Shared adaptive 4-buffer sampler for both PyAV and FFmpeg framing-padding probes."""

    def __init__(self, est_frames: int, sample_count: int) -> None:
        ut = max(sample_count, 16)
        self.stride = max(1, int(math.floor(est_frames / float(ut)))) if est_frames > ut else 1
        self.max_u, self.max_a, self.max_t, self.max_s = max(ut, 24), max(sample_count, 32), 32, 12
        self.est_frames = est_frames
        self.u_buf: list[tuple[float, Any]] = []
        self.a_buf: list[tuple[float, Any]] = []
        self.t_buf: list[tuple[float, Any]] = []
        self.s_buf: list[tuple[float, Any]] = []
        self.break_ts: list[float] = []
        self.last_sample: tuple[float, Any] | None = None
        self.prev_sig: tuple[float, float, float, float] | None = None
        self.prev_anom = False

    def classify(self, idx: int, sub_gray: Any | None, np_mod: Any) -> tuple[bool, bool, bool, bool, bool]:
        is_u = (idx == 0) or (idx % self.stride == 0)
        is_a = is_sh = is_dk = False
        if sub_gray is not None:
            if _fp_is_dark_gray(sub_gray, np_mod):
                is_dk = True
            else:
                is_a, sig = _fp_fast_border_anomaly(sub_gray, np_mod)
                if self.prev_sig is not None and max(abs(a - b) for a, b in zip(sig, self.prev_sig)) >= 0.25:
                    is_sh = True
                self.prev_sig = sig
        is_tc = self.prev_anom and not is_a and not is_dk
        self.prev_anom = is_a
        return is_u, is_a, is_tc, is_sh, is_dk

    def push_rgb(self, t_s: float, rgb_arr: Any, is_u: bool, is_a: bool, is_tc: bool, is_sh: bool, is_dk: bool) -> None:
        if is_u:
            self.u_buf.append((t_s, rgb_arr))
            if len(self.u_buf) > self.max_u * 2:
                self.u_buf = _fp_thin_buffer(self.u_buf, self.max_u)
        if is_a:
            self.a_buf.append((t_s, rgb_arr))
            if len(self.a_buf) > self.max_a * 2:
                self.a_buf = _fp_thin_buffer(self.a_buf, self.max_a)
        if is_tc:
            (self.t_buf.append((t_s, rgb_arr)) if len(self.t_buf) < self.max_t else self.break_ts.append(t_s))
        if is_sh and not is_a and len(self.s_buf) < self.max_s:
            self.s_buf.append((t_s, rgb_arr))
        if not (is_u or is_a or is_tc or is_sh) and is_dk:
            self.break_ts.append(t_s)
        self.last_sample = (t_s, rgb_arr)

    def merged_samples(self) -> list[tuple[float, Any]]:
        out = _fp_thin_buffer(self.u_buf, self.max_u) + _fp_thin_buffer(self.a_buf, self.max_a) + list(self.t_buf) + list(self.s_buf)
        if self.last_sample is not None:
            out.append(self.last_sample)
        return out


def _fp_analyze_samples(*, samples: list[tuple[float, Any]], backend: str, display_width: int, display_height: int, rotation_deg: int, sar: float, duration_s: float, exempt_ranges: list[tuple[float, float]], screen_recording: bool, max_scan_depth_ratio: float, sample_count: int, np_mod: Any, notes: list[str], break_timestamps_s: list[float] | None = None) -> dict[str, Any]:
    dedup, last_t = [], None
    for t_s, rgb_arr in sorted(samples, key=lambda x: x[0]):
        if math.isfinite(t_s) and (last_t is None or t_s > last_t + 1e-6):
            dedup.append((t_s, rgb_arr))
            last_t = t_s
    if not dedup:
        return _fp_make_incomplete_result(backend=backend, reason_codes=["NO_VALID_FRAMES"], notes=notes + ["No unique decodable video frames available for framing analysis."], screen_recording=screen_recording, display_width=display_width, display_height=display_height, rotation_deg=rotation_deg, sar=sar, duration_s=duration_s)

    non_ex, ex_breaks = [], []
    for t_s, rgb_arr in dedup:
        if exempt_ranges and _is_exempt_time(t_s, exempt_ranges):
            ex_breaks.append(t_s)
        else:
            non_ex.append((t_s, rgb_arr))
    if not non_ex:
        return _fp_make_incomplete_result(backend=backend, reason_codes=["ALL_EXEMPT_FRAMES", "NO_VALID_FRAMES"], notes=notes + [f"All {len(ex_breaks)} sampled frames fall inside exempt_ranges."], screen_recording=screen_recording, display_width=display_width, display_height=display_height, rotation_deg=rotation_deg, sar=sar, duration_s=duration_s, sampled_timestamps_s=[round(t, 4) for t, _ in dedup])

    sampled_ts = [round(t, 4) for t, _ in non_ex]
    tl_entries, valid_recs, skipped_dark = [], [], 0
    for t_s, rgb_arr in non_ex:
        gray = _fp_rgb_to_full_gray(rgb_arr, np_mod)
        if _fp_is_dark_gray(gray, np_mod):
            skipped_dark += 1
            tl_entries.append({"t_s": t_s, "is_break": True, "record": None})
            continue
        lb, pb = _fp_analyze_black_axis(gray, max_scan_depth_ratio, np_mod), _fp_analyze_black_axis(gray.T, max_scan_depth_ratio, np_mod)
        rec = {"t_s": t_s, "letterbox": lb, "pillarbox": pb, "blur_tb": _fp_analyze_blur_axis(rgb_arr, gray, max_scan_depth_ratio, np_mod) if lb is None else None, "blur_lr": _fp_analyze_blur_axis(rgb_arr.transpose(1, 0, 2), gray.T, max_scan_depth_ratio, np_mod) if pb is None else None}
        valid_recs.append(rec)
        tl_entries.append({"t_s": t_s, "is_break": False, "record": rec})

    valid_n = len(valid_recs)
    if valid_n == 0:
        return _fp_make_incomplete_result(backend=backend, reason_codes=["ALL_DARK_FRAMES", "NO_VALID_FRAMES"], notes=notes + [f"All {skipped_dark} non-exempt sampled frames were dark/black frames."], screen_recording=screen_recording, display_width=display_width, display_height=display_height, rotation_deg=rotation_deg, sar=sar, duration_s=duration_s, sampled_timestamps_s=sampled_ts, valid_frame_count=0, skipped_dark_frames=skipped_dark)
    if valid_n < 2 or (len(non_ex) >= 4 and (valid_n / float(len(non_ex))) < 0.25):
        return _fp_make_incomplete_result(backend=backend, reason_codes=["INSUFFICIENT_VALID_FRAMES"], notes=notes + [f"Insufficient non-dark valid frames ({valid_n}/{len(non_ex)}, skipped_dark={skipped_dark})."], screen_recording=screen_recording, display_width=display_width, display_height=display_height, rotation_deg=rotation_deg, sar=sar, duration_s=duration_s, sampled_timestamps_s=sampled_ts, valid_frame_count=valid_n, skipped_dark_frames=skipped_dark)

    all_ts = [float(e["t_s"]) for e in tl_entries]
    eff_dur = max(duration_s, (all_ts[-1] - all_ts[0]) if len(all_ts) >= 2 else 0.0)
    for e, wv in zip(tl_entries, _fp_compute_time_weights(all_ts, eff_dur)):
        e["weight"] = wv
    total_w = max(sum(float(e["weight"]) for e in tl_entries if not e["is_break"]), 1e-6)
    ext_breaks = sorted(t for t in (list(break_timestamps_s or []) + ex_breaks) if math.isfinite(t))

    def _has_break(ta: float, tb: float) -> bool:
        if not ext_breaks or tb <= ta + 1e-6:
            return False
        lo, hi = 0, len(ext_breaks)
        while lo < hi:
            mid = (lo + hi) // 2
            if ext_breaks[mid] <= ta + 1e-6:
                lo = mid + 1
            else:
                hi = mid
        return lo < len(ext_breaks) and ext_breaks[lo] < tb - 1e-6

    def _collect_runs(axis: str, kind: str, extract_fn: Any, *, check_veto: bool = False) -> tuple[float, list[dict[str, Any]], float]:
        matched_w = max_d = 0.0
        runs: list[list[tuple[float, float, dict[str, Any]]]] = []
        cur: list[tuple[float, float, dict[str, Any]]] = []
        for entry in tl_entries:
            hit = None if entry["is_break"] else extract_fn(entry["record"])
            if hit is None:
                if cur:
                    runs.append(cur); cur = []
                continue
            t_cur = float(entry["t_s"])
            if cur:
                tp, _, ref = cur[-1]
                if not (hit.get("sides") == ref.get("sides") and abs(float(hit["near_depth_ratio"]) - float(ref["near_depth_ratio"])) <= 0.045 and abs(float(hit["far_depth_ratio"]) - float(ref["far_depth_ratio"])) <= 0.045) or _has_break(tp, t_cur):
                    runs.append(cur); cur = []
            cur.append((t_cur, float(entry["weight"]), hit))
        if cur:
            runs.append(cur)
        kept = []
        for run in runs:
            if check_veto and _fp_temporal_veto_static_bg([x[2] for x in run], np_mod):
                continue
            rw = sum(x[1] for x in run)
            matched_w += rw
            rf, t0, t1 = len(run), run[0][0], run[-1][0]
            dm = max(float(x[2]["max_depth_ratio"]) for x in run)
            max_d = max(max_d, dm)
            kept.append({
                "axis": axis, "kind": kind, "sides": str(run[0][2].get("sides") or "both"),
                "start_depth_ratio": round(float(np_mod.median([float(x[2]["near_depth_ratio"]) for x in run])), 4),
                "end_depth_ratio": round(float(np_mod.median([float(x[2]["far_depth_ratio"]) for x in run])), 4),
                "max_depth_ratio": round(dm, 4), "matched_frames": rf, "valid_frames": valid_n,
                "frame_ratio": round(rf / float(valid_n), 4), "segment_ratio": round(min(1.0, rw / total_w), 4),
                "max_consecutive_frames": rf, "consecutive_duration_s": round(rw if rf == 1 else max(rw, t1 - t0), 4),
                "t_start_s": round(t0, 4), "t_end_s": round(t1, 4),
            })
        return min(1.0, matched_w / total_w), kept, max_d

    def _trig(runs: list[dict[str, Any]], tot_r: float) -> bool:
        if not runs:
            return False
        br = max(runs, key=lambda r: (r["consecutive_duration_s"], r["max_consecutive_frames"]))
        cf, cd, sr = int(br["max_consecutive_frames"]), float(br["consecutive_duration_s"]), float(br["segment_ratio"])
        if eff_dur <= 1.8:
            return tot_r >= 0.55 and cf >= max(2, min(4, int(math.ceil(valid_n * 0.25))))
        return (tot_r >= 0.50 and cf >= 3) or (cf >= 3 and cd >= 0.85) or (cf >= 3 and sr >= 0.20 and cd >= 0.50)

    lb_r, lb_runs, lb_d = _collect_runs("top_bottom", "letterbox", lambda r: r["letterbox"])
    pb_r, pb_runs, pb_d = _collect_runs("left_right", "pillarbox", lambda r: r["pillarbox"])
    b_res: dict[tuple[str, str], tuple[float, list[dict[str, Any]], float]] = {}
    for bkind, allowed in (("blur_pad", ("blur_pad",)), ("blur_pad_feathered", ("blur_pad_feathered",)), ("blur_pad_suspect", ("blur_pad_suspect",)), ("blur_pad_combined", ("blur_pad", "blur_pad_feathered"))):
        for axis, fld in (("top_bottom", "blur_tb"), ("left_right", "blur_lr")):
            b_res[(bkind, axis)] = _collect_runs(axis, bkind, lambda r, f=fld, al=allowed: r[f] if (r[f] and r[f]["kind"] in al) else None, check_veto=True)

    reasons, detections, hard_hit, warn_hit = [], [], False, False
    for code, r_pair in (("LETTERBOX_DETECTED", (lb_runs, lb_r)), ("PILLARBOX_DETECTED", (pb_runs, pb_r))):
        if _trig(*r_pair):
            hard_hit = True
            reasons.append(code)
            detections.extend(r_pair[0])

    _pair_hit = lambda bk: [_trig(b_res[(bk, ax)][1], b_res[(bk, ax)][0]) for ax in ("top_bottom", "left_right")]
    f_hits, h_hits, c_hits = _pair_hit("blur_pad_feathered"), _pair_hit("blur_pad"), _pair_hit("blur_pad_combined")
    if any(f_hits):
        hard_hit = True
        reasons.extend(["BLUR_PAD_FEATHERED_DETECTED", "BLUR_PAD_DETECTED"])
        for ax, hit in zip(("top_bottom", "left_right"), f_hits):
            if hit:
                detections.extend(b_res[("blur_pad_feathered", ax)][1])
    if any(h_hits):
        hard_hit = True
        if "BLUR_PAD_DETECTED" not in reasons:
            reasons.append("BLUR_PAD_DETECTED")
        for ax, hit in zip(("top_bottom", "left_right"), h_hits):
            if hit:
                detections.extend(b_res[("blur_pad", ax)][1])
    if not any(f_hits) and not any(h_hits) and any(c_hits):
        hard_hit = True
        if b_res[("blur_pad_feathered", "top_bottom")][0] > 0.0 or b_res[("blur_pad_feathered", "left_right")][0] > 0.0:
            reasons.append("BLUR_PAD_FEATHERED_DETECTED")
        reasons.append("BLUR_PAD_DETECTED")
        for ax, hit in zip(("top_bottom", "left_right"), c_hits):
            if hit:
                detections.extend(b_res[("blur_pad_combined", ax)][1])
    if not hard_hit:
        s_hits = _pair_hit("blur_pad_suspect")
        if any(s_hits):
            warn_hit = True
            reasons.append("BLUR_PAD_SUSPECT")
            for ax, hit in zip(("top_bottom", "left_right"), s_hits):
                if hit:
                    detections.extend(b_res[("blur_pad_suspect", ax)][1])

    bf_r = max(b_res[("blur_pad_feathered", "top_bottom")][0], b_res[("blur_pad_feathered", "left_right")][0])
    bt_r = max(bf_r, b_res[("blur_pad_combined", "top_bottom")][0], b_res[("blur_pad_combined", "left_right")][0], b_res[("blur_pad", "top_bottom")][0], b_res[("blur_pad", "left_right")][0])
    max_bd = max([lb_d, pb_d, 0.0] + [b_res[(bk, ax)][2] for bk in ("blur_pad", "blur_pad_feathered", "blur_pad_suspect") for ax in ("top_bottom", "left_right")])
    status = "HARD_FAIL" if hard_hit else ("WARN" if warn_hit else "PASS")
    out_notes = list(notes) + (["screen_recording_context=True (no automatic framing exemption applied)."] if screen_recording else [])
    return {
        "algorithm_version": FRAMING_PROBE_ALGORITHM_VERSION, "status": status, "verdict": status,
        "backend": backend, "screen_recording_context": bool(screen_recording), "reason_codes": reasons,
        "display_width": int(display_width), "display_height": int(display_height), "rotation_deg": int(rotation_deg),
        "sar": round(float(sar), 6), "duration_s": round(float(eff_dur), 4),
        "sampled_timestamps_s": sampled_ts, "valid_frame_count": valid_n, "skipped_dark_frames": skipped_dark,
        "scores": {"letterbox_ratio": round(lb_r, 4), "pillarbox_ratio": round(pb_r, 4), "blur_pad_ratio": round(bt_r, 4), "blur_pad_feather_ratio": round(bf_r, 4), "max_border_depth_ratio": round(max_bd, 4)},
        "detections": detections, "notes": out_notes,
    }


def _probe_framing_padding_pyav(media_path: Path, *, exempt_ranges: list[tuple[float, float]], screen_recording: bool, max_scan_depth_ratio: float, sample_count: int, np_mod: Any) -> dict[str, Any]:
    import av  # type: ignore

    try:
        container = av.open(str(media_path))
    except Exception as exc:
        return _fp_make_incomplete_result(backend="pyav", reason_codes=["DECODE_FAILED"], notes=[f"PyAV failed to open media: {exc}"], screen_recording=screen_recording)
    try:
        vstreams = [s for s in container.streams if s.type == "video"]
        if not vstreams:
            return _fp_make_incomplete_result(backend="pyav", reason_codes=["NO_VIDEO_STREAM"], notes=["No video stream found."], screen_recording=screen_recording)
        vs = vstreams[0]
        width, height = int(vs.width or 0), int(vs.height or 0)
        rate = vs.average_rate or vs.guessed_rate
        fps = float(rate) if (rate and float(rate) > 0.0) else 24.0
        tb = float(vs.time_base) if vs.time_base else (1.0 / fps)
        sar, rot = _parse_sar_ratio(getattr(vs, "sample_aspect_ratio", None)), _extract_stream_rotation(vs, None)
        decl_f = int(getattr(vs, "frames", 0) or 0)
        s_dur = float(vs.duration) * tb if (getattr(vs, "duration", None) and vs.time_base and float(vs.duration) > 0) else 0.0
        c_dur = float(container.duration) / 1_000_000.0 if (getattr(container, "duration", None) and float(container.duration) > 0) else 0.0
        ref_dur = s_dur or c_dur
        est_f = decl_f if decl_f > 0 else (int(round(ref_dur * fps)) if ref_dur > 0 else 0)
        col = _FpFrameCollector(est_f, sample_count)
        base_t, last_t, decoded, (ww, wh) = None, 0.0, 0, _compute_pre_rot_work_dims(width, height, sar)

        for idx, frame in enumerate(container.decode(video=0)):
            decoded += 1
            if idx == 0:
                if abs((fsar := _parse_sar_ratio(getattr(frame, "sample_aspect_ratio", None))) - 1.0) > 1e-3:
                    sar = fsar
                if (frot := _extract_stream_rotation(vs, frame)):
                    rot = frot
                if width <= 0 or height <= 0:
                    width, height = int(frame.width or 0), int(frame.height or 0)
                ww, wh = _compute_pre_rot_work_dims(width, height, sar)
            if frame.pts is not None:
                rp = float(frame.pts) * tb
                if base_t is None:
                    base_t = rp - (idx / fps)
                t_s = max(0.0, rp - base_t)
            else:
                t_s = (last_t + 1.0 / fps) if decoded > 1 else 0.0
            last_t = max(last_t, t_s)
            try:
                sub_y = _fp_extract_fast_gray(frame, rot, np_mod)
            except Exception:
                sub_y = None
            is_u, is_a, is_tc, is_sh, is_dk = col.classify(idx, sub_y, np_mod)
            if is_u or is_a or is_tc or is_sh or (est_f > 0 and idx >= est_f - 2):
                rgb_arr = _rotate_ndarray(frame.reformat(width=ww, height=wh, format="rgb24", interpolation="AREA").to_ndarray(), rot, np_mod)
                col.push_rgb(t_s, rgb_arr, is_u, is_a, is_tc, is_sh, is_dk)
            else:
                if is_dk:
                    col.break_ts.append(t_s)
                col.last_sample = (t_s, frame)

        if col.last_sample is not None and not hasattr(col.last_sample[1], "shape"):
            col.last_sample = (col.last_sample[0], _rotate_ndarray(col.last_sample[1].reformat(width=ww, height=wh, format="rgb24", interpolation="AREA").to_ndarray(), rot, np_mod))
        dw, dh = _compute_display_dims(width, height, sar, rot)
        if decoded == 0 or dw <= 0 or dh <= 0:
            return _fp_make_incomplete_result(backend="pyav", reason_codes=["NO_VALID_FRAMES"], notes=["Decoded 0 video frames."], screen_recording=screen_recording, display_width=dw, display_height=dh, rotation_deg=rot, sar=sar)
        dec_dur = last_t + 1.0 / fps
        if terr := _fp_check_truncation(decoded, decl_f, dec_dur, ref_dur):
            return _fp_make_incomplete_result(backend="pyav", reason_codes=["TRUNCATED_MEDIA"], notes=[terr], screen_recording=screen_recording, display_width=dw, display_height=dh, rotation_deg=rot, sar=sar, duration_s=ref_dur or dec_dur, valid_frame_count=decoded)
        merged, dur_s = col.merged_samples(), (max(s_dur, dec_dur) if s_dur > 0 else dec_dur)
    except Exception as exc:
        return _fp_make_incomplete_result(backend="pyav", reason_codes=["DECODE_FAILED"], notes=[f"PyAV decode error during framing probe: {exc}"], screen_recording=screen_recording)
    finally:
        container.close()
    return _fp_analyze_samples(samples=merged, backend="pyav", display_width=dw, display_height=dh, rotation_deg=rot, sar=sar, duration_s=dur_s, exempt_ranges=exempt_ranges, screen_recording=screen_recording, max_scan_depth_ratio=max_scan_depth_ratio, sample_count=sample_count, np_mod=np_mod, notes=[], break_timestamps_s=col.break_ts)


def _probe_framing_padding_ffmpeg(media_path: Path, *, ffmpeg_bin: str, ffprobe_bin: str, exempt_ranges: list[tuple[float, float]], screen_recording: bool, max_scan_depth_ratio: float, sample_count: int, np_mod: Any) -> dict[str, Any]:
    try:
        meta = json.loads(subprocess.run([ffprobe_bin, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(media_path)], capture_output=True, text=True, encoding="utf-8", timeout=30, check=True).stdout)
    except Exception as exc:
        return _fp_make_incomplete_result(backend="ffmpeg", reason_codes=["DECODE_FAILED"], notes=[f"ffprobe failed during framing probe: {exc}"], screen_recording=screen_recording)
    vstreams = [s for s in (meta.get("streams") or []) if isinstance(s, dict) and s.get("codec_type") == "video"]
    if not vstreams:
        return _fp_make_incomplete_result(backend="ffmpeg", reason_codes=["NO_VIDEO_STREAM"], notes=["No video stream found via ffprobe."], screen_recording=screen_recording)
    vs = vstreams[0]
    width, height, sar, rot = int(vs.get("width") or 0), int(vs.get("height") or 0), _parse_sar_ratio(vs.get("sample_aspect_ratio")), _extract_ffprobe_rotation(vs)
    dw, dh = _compute_display_dims(width, height, sar, rot)
    if width <= 0 or height <= 0 or dw <= 0 or dh <= 0:
        return _fp_make_incomplete_result(backend="ffmpeg", reason_codes=["DECODE_FAILED"], notes=[f"Invalid video dimensions from ffprobe: {width}x{height}."], screen_recording=screen_recording)

    fps = _parse_fps_candidates(vs.get("avg_frame_rate"), vs.get("r_frame_rate")) or 24.0
    s_dur = max(0.0, _safe_float(vs.get("duration")) or 0.0)
    c_dur = max(0.0, _safe_float((meta.get("format") or {}).get("duration")) or 0.0)
    ref_dur, decl_f = s_dur or c_dur, max(0, int(_safe_float(vs.get("nb_frames")) or 0))
    frame_pts: list[float | None] = []
    try:
        pr = subprocess.run([ffprobe_bin, "-v", "quiet", "-select_streams", "v:0", "-show_frames", "-show_entries", "frame=pts_time", "-print_format", "json", str(media_path)], capture_output=True, text=True, encoding="utf-8", timeout=30, check=False)
        if pr.returncode == 0 and pr.stdout.strip():
            frame_pts = [_safe_float(f.get("pts_time")) if isinstance(f, dict) else None for f in (json.loads(pr.stdout).get("frames") or [])]
    except Exception:
        frame_pts = []

    ww, wh = _compute_pre_rot_work_dims(width, height, sar)
    fbytes = ww * wh * 3
    est_f = decl_f if decl_f > 0 else (len(frame_pts) if frame_pts else (int(round(ref_dur * fps)) if ref_dur > 0 else 0))
    col = _FpFrameCollector(est_f, sample_count)
    try:
        proc = subprocess.Popen([ffmpeg_bin, "-v", "error", "-noautorotate", "-i", str(media_path), "-fps_mode", "passthrough", "-vf", f"scale={ww}:{wh}:flags=area,format=rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    except Exception as exc:
        return _fp_make_incomplete_result(backend="ffmpeg", reason_codes=["DECODE_FAILED"], notes=[f"ffmpeg spawn failed: {exc}"], screen_recording=screen_recording, display_width=dw, display_height=dh, rotation_deg=rot, sar=sar, duration_s=ref_dur)

    err_buf: list[bytes] = []
    t_err = threading.Thread(target=lambda: err_buf.append(proc.stderr.read() if proc.stderr else b""), daemon=True)
    t_err.start()
    base_t, last_t, decoded, trunc = None, 0.0, 0, False
    try:
        while raw := _read_exact_stream(proc.stdout, fbytes):
            if len(raw) != fbytes:
                trunc = True
                break
            idx = decoded
            decoded += 1
            pv = frame_pts[idx] if idx < len(frame_pts) else None
            if pv is not None:
                if base_t is None:
                    base_t = pv - (idx / fps)
                t_s = max(0.0, pv - base_t)
            else:
                t_s = (last_t + 1.0 / fps) if decoded > 1 else 0.0
            last_t = max(last_t, t_s)
            rgb_rot = _rotate_ndarray(np_mod.frombuffer(raw, dtype=np_mod.uint8).reshape(wh, ww, 3).copy(), rot, np_mod)
            rh, rw = int(rgb_rot.shape[0]), int(rgb_rot.shape[1])
            sub_g = _fp_rgb_to_full_gray(rgb_rot[:: max(1, rh // 96), :: max(1, rw // 96), :], np_mod)
            is_u, is_a, is_tc, is_sh, is_dk = col.classify(idx, sub_g, np_mod)
            col.push_rgb(t_s, rgb_rot, is_u, is_a, is_tc, is_sh, is_dk)
    finally:
        if proc.stdout:
            proc.stdout.close()
        rc = proc.wait(timeout=60)
        t_err.join(timeout=5)
    if rc != 0 or trunc or decoded == 0:
        return _fp_make_incomplete_result(backend="ffmpeg", reason_codes=["DECODE_FAILED" if (rc != 0 or trunc) else "NO_VALID_FRAMES"], notes=[f"ffmpeg framing decode failed (rc={rc}, truncated={trunc}, frames={decoded}): {((err_buf or [b''])[0]).decode('utf-8', errors='replace').strip()}"], screen_recording=screen_recording, display_width=dw, display_height=dh, rotation_deg=rot, sar=sar, duration_s=ref_dur)
    dec_dur = last_t + 1.0 / fps
    if terr := _fp_check_truncation(decoded, decl_f, dec_dur, ref_dur):
        return _fp_make_incomplete_result(backend="ffmpeg", reason_codes=["TRUNCATED_MEDIA"], notes=[terr], screen_recording=screen_recording, display_width=dw, display_height=dh, rotation_deg=rot, sar=sar, duration_s=ref_dur or dec_dur, valid_frame_count=decoded)
    return _fp_analyze_samples(samples=col.merged_samples(), backend="ffmpeg", display_width=dw, display_height=dh, rotation_deg=rot, sar=sar, duration_s=max(s_dur, dec_dur) if s_dur > 0 else dec_dur, exempt_ranges=exempt_ranges, screen_recording=screen_recording, max_scan_depth_ratio=max_scan_depth_ratio, sample_count=sample_count, np_mod=np_mod, notes=[], break_timestamps_s=col.break_ts)


def _probe_framing_padding_impl(video_path: str | Path, *, exempt_ranges: list[tuple[float, float]] | None = None, screen_recording: bool = False, max_scan_depth_ratio: float = 0.42, sample_count: int = 16, backend: str = "auto", ffmpeg_bin: str | None = None, ffprobe_bin: str | None = None) -> dict[str, Any]:
    if not _is_num(max_scan_depth_ratio) or not (0.06 <= float(max_scan_depth_ratio) <= 0.48):
        return _fp_make_incomplete_result(backend="none", reason_codes=["INVALID_PARAMS"], notes=[f"max_scan_depth_ratio must be in [0.06, 0.48], got {max_scan_depth_ratio!r}."], screen_recording=screen_recording)
    if not _is_int(sample_count) or sample_count < 1:
        return _fp_make_incomplete_result(backend="none", reason_codes=["INVALID_PARAMS"], notes=[f"sample_count must be a positive integer, got {sample_count!r}."], screen_recording=screen_recording)
    norm_ex = [(float(it[0]), float(it[1])) for it in (exempt_ranges or []) if isinstance(it, (tuple, list)) and len(it) == 2 and _is_num(it[0]) and _is_num(it[1]) and float(it[1]) > float(it[0])]
    mp = Path(video_path)
    if not mp.is_file():
        return _fp_make_incomplete_result(backend="none", reason_codes=["MEDIA_NOT_FOUND"], notes=[f"Media file not found: {mp.name}"], screen_recording=screen_recording)
    req_b = "ffmpeg" if str(backend or "auto").strip().lower() == "ffmpeg_cli" else str(backend or "auto").strip().lower()
    if not _has_mod("numpy"):
        chosen = "pyav" if (req_b == "pyav" or (req_b == "auto" and _has_mod("av"))) else ("ffmpeg" if (req_b == "ffmpeg" or ffmpeg_bin or shutil.which("ffmpeg")) else "none")
        return _fp_make_incomplete_result(backend=chosen, reason_codes=["NUMPY_UNAVAILABLE"], notes=["NumPy is required for framing padding analysis."], screen_recording=screen_recording)
    try:
        import numpy as np_mod  # type: ignore
    except Exception as exc:
        return _fp_make_incomplete_result(backend="none", reason_codes=["NUMPY_UNAVAILABLE"], notes=[f"NumPy import failed: {exc}"], screen_recording=screen_recording)
    has_av, ff_b, fp_b = _has_mod("av"), ffmpeg_bin or shutil.which("ffmpeg"), ffprobe_bin or shutil.which("ffprobe")
    if req_b == "pyav" or (req_b == "auto" and has_av):
        if not has_av:
            return _fp_make_incomplete_result(backend="none", reason_codes=["NO_MEDIA_BACKEND"], notes=["PyAV backend requested but av module is unavailable."], screen_recording=screen_recording)
        return _probe_framing_padding_pyav(mp, exempt_ranges=norm_ex, screen_recording=screen_recording, max_scan_depth_ratio=float(max_scan_depth_ratio), sample_count=int(sample_count), np_mod=np_mod)
    if req_b in ("auto", "ffmpeg") and ff_b and fp_b:
        return _probe_framing_padding_ffmpeg(mp, ffmpeg_bin=ff_b, ffprobe_bin=fp_b, exempt_ranges=norm_ex, screen_recording=screen_recording, max_scan_depth_ratio=float(max_scan_depth_ratio), sample_count=int(sample_count), np_mod=np_mod)
    return _fp_make_incomplete_result(backend="none", reason_codes=["NO_MEDIA_BACKEND"], notes=["Neither PyAV nor ffmpeg+ffprobe is available for framing padding analysis."], screen_recording=screen_recording)


def probe_framing_padding(video_path: str | Path, *, exempt_ranges: list[tuple[float, float]] | None = None, screen_recording: bool = False, max_scan_depth_ratio: float = 0.42, sample_count: int = 16) -> dict[str, Any]:
    """Probe a video file for letterbox, pillarbox, hard-seam blur-pad, and feathered blur-pad framing defects."""
    return _probe_framing_padding_impl(video_path, exempt_ranges=exempt_ranges, screen_recording=screen_recording, max_scan_depth_ratio=max_scan_depth_ratio, sample_count=sample_count, backend="auto")


def _frame_to_review_tile(frame: Any, stream: Any, np_mod: Any, image_mod: Any, color_warnings: set[str]) -> Any:
    fmt = str(getattr(frame.format, "name", "") or "").lower()
    if any(t in fmt for t in ("10", "12", "16", "p010", "p016", "f32")):
        raise ValueError(f"UNSUPPORTED_BIT_DEPTH: pixel format {fmt!r} is >8-bit and not supported.")
    ccx = getattr(stream, "codec_context", None)
    csp = _norm_color_tag(getattr(frame, "colorspace", None) or (getattr(ccx, "colorspace", None) if ccx else None))
    ctrc, cpr = _norm_color_tag(getattr(ccx, "color_trc", None) if ccx else None), _norm_color_tag(getattr(ccx, "color_primaries", None) if ccx else None)
    if ctrc in ("smpte2084", "arib-std-b67") or cpr.startswith("bt2020") or csp.startswith("bt2020"):
        raise ValueError(f"UNSUPPORTED_HDR_COLORSPACE: HDR/BT.2020 stream (space={csp}, trc={ctrc}, primaries={cpr}) rejected.")
    use_601 = csp in ("smpte170m", "bt470bg", "bt470m", "fcc", "5", "6")
    if use_601:
        color_warnings.add(f"BT601_COLOR_SPACE_DETECTED:{csp}")
    w, h = int(frame.width), int(frame.height)
    if w <= 0 or h <= 0:
        raise ValueError(f"INVALID_FRAME_DIMENSIONS: {w}x{h}")

    def _slice(pl: Any, ph: int, pw: int) -> Any:
        ls, raw = int(pl.line_size), np_mod.frombuffer(pl, dtype=np_mod.uint8)
        if raw.size < ph * ls:
            raise ValueError(f"CORRUPT_PLANE_BUFFER: expected >= {ph * ls} bytes, got {raw.size}.")
        return raw[: ph * ls].reshape(ph, ls)[:, :pw]

    if fmt in ("yuv420p", "yuvj420p", "yuv422p", "yuvj422p", "yuv444p", "yuvj444p", "nv12"):
        y_u8 = _slice(frame.planes[0], h, w).astype(np_mod.float32)
        if fmt == "nv12":
            uv = _slice(frame.planes[1], (h + 1) // 2, ((w + 1) // 2) * 2)
            u_u8, v_u8 = uv[:, 0::2], uv[:, 1::2]
        else:
            cw, ch = ((w + 1) // 2 if ("420" in fmt or "422" in fmt) else w), ((h + 1) // 2 if "420" in fmt else h)
            u_u8, v_u8 = _slice(frame.planes[1], ch, cw), _slice(frame.planes[2], ch, cw)
        u_up, v_up = _bicubic_resize_plane(u_u8, h, w, np_mod), _bicubic_resize_plane(v_u8, h, w, np_mod)
        if fmt.startswith("yuvj") or getattr(frame, "color_range", 0) == 2:
            yn, cb, cr = y_u8 / 255.0, (u_up - 128.0) / 255.0, (v_up - 128.0) / 255.0
        else:
            yn, cb, cr = (y_u8 - 16.0) / 219.0, (u_up - 128.0) / 224.0, (v_up - 128.0) / 224.0
        r, g, b = (yn + 1.402 * cr, yn - 0.344136 * cb - 0.714136 * cr, yn + 1.772 * cb) if use_601 else (yn + 1.5748 * cr, yn - 0.187324 * cb - 0.468124 * cr, yn + 1.8556 * cb)
        im = image_mod.fromarray(np_mod.clip(np_mod.rint(np_mod.stack([r, g, b], axis=-1) * 255.0), 0.0, 255.0).astype(np_mod.uint8), mode="RGB")
    elif fmt == "rgb24":
        im = image_mod.fromarray(_slice(frame.planes[0], h, w * 3).reshape(h, w, 3).copy(), mode="RGB")
    elif fmt == "bgr24":
        im = image_mod.fromarray(_slice(frame.planes[0], h, w * 3).reshape(h, w, 3)[:, :, ::-1].copy(), mode="RGB")
    elif fmt == "rgba":
        im = image_mod.fromarray(_slice(frame.planes[0], h, w * 4).reshape(h, w, 4)[:, :, :3].copy(), mode="RGB")
    elif fmt == "gray":
        gp = _slice(frame.planes[0], h, w)
        im = image_mod.fromarray(np_mod.stack([gp, gp, gp], axis=-1), mode="RGB")
    else:
        raise ValueError(f"UNSUPPORTED_PIXEL_FORMAT: {fmt!r}")

    sar = getattr(frame, "sample_aspect_ratio", None) or getattr(stream, "sample_aspect_ratio", None)
    if sar is not None:
        try:
            sf = float(sar)
            if math.isfinite(sf) and sf > 0 and abs(sf - 1.0) > 1e-3:
                nsz = (max(1, int(round(im.width * sf))), im.height) if sf > 1.0 else (im.width, max(1, int(round(im.height / sf))))
                rsz = im.resize(nsz, image_mod.Resampling.BICUBIC)
                im.close()
                im = rsz
        except Exception:
            pass

    rot = _extract_stream_rotation(stream, frame)
    if rot in (90, 180, 270):
        tmap = {90: image_mod.Transpose.ROTATE_270, 180: image_mod.Transpose.ROTATE_180, 270: image_mod.Transpose.ROTATE_90}
        rim = im.transpose(tmap[rot])
        im.close()
        im = rim

    mw, mh = (960, 540) if im.width >= im.height else (540, 960)
    if im.width > mw or im.height > mh:
        sc = min(mw / float(im.width), mh / float(im.height))
        sim = im.resize((max(1, int(round(im.width * sc))), max(1, int(round(im.height * sc)))), image_mod.Resampling.BICUBIC)
        im.close()
        im = sim
    return im


class _StreamingBenchmarkSampler:
    """Lazy forward-only benchmark video decoder; never loops or freeze-frames past benchmark EOF."""

    def __init__(self, path: Path, av_mod: Any, np_mod: Any, image_mod: Any) -> None:
        self.path, self.av_mod, self.np_mod, self.image_mod = path, av_mod, np_mod, image_mod
        self.container = av_mod.open(str(path))
        vstreams = [s for s in self.container.streams if s.type == "video"]
        if not vstreams:
            self.container.close()
            raise ValueError(f"NO_VIDEO_STREAM: benchmark has no video stream ({path.name}).")
        self.stream = vstreams[0]
        self.width, self.height = int(self.stream.width or 0), int(self.stream.height or 0)
        rate = self.stream.average_rate or self.stream.guessed_rate
        self.fps = float(rate) if (rate and float(rate) > 0) else 24.0
        self.time_base_frac = Fraction(self.stream.time_base) if self.stream.time_base else Fraction(1, int(round(self.fps)))
        self.time_base = float(self.time_base_frac)
        self._iter = iter(self.container.decode(video=0))
        self.base_pts_frac: Fraction | None = None
        self.frame_count = 0
        self.eof = self.pts_incomplete = self.non_monotonic_pts = False
        self.prev_raw_t: float | None = None
        self.last_pos_dt = 1.0 / self.fps
        self.color_warnings: set[str] = set()
        self.prev_pair: tuple[float, int, Any] | None = None
        self.cur_pair: tuple[float, int, Any] | None = None
        self.last_t_s = self.full_duration_s = 0.0
        self._advance()
        if self.cur_pair is None:
            self.close()
            raise ValueError(f"ZERO_FRAMES: benchmark video decoded 0 frames ({path.name}).")

    def _advance(self) -> bool:
        if self.eof:
            return False
        try:
            frame = next(self._iter)
        except StopIteration:
            self.eof = True
            return False
        if frame.pts is not None:
            rf = Fraction(int(frame.pts)) * self.time_base_frac
            if self.base_pts_frac is None:
                self.base_pts_frac = rf
            t_s = float(rf - self.base_pts_frac)
        else:
            self.pts_incomplete = True
            self.base_pts_frac = self.base_pts_frac or Fraction(0)
            t_s = self.frame_count / self.fps
        if self.prev_raw_t is not None:
            if (dt_s := t_s - self.prev_raw_t) <= 0.0:
                self.non_monotonic_pts = True
            else:
                self.last_pos_dt = dt_s
        self.prev_raw_t = t_s
        tile = _frame_to_review_tile(frame, self.stream, self.np_mod, self.image_mod, self.color_warnings)
        idx = self.frame_count
        self.frame_count += 1
        self.last_t_s = max(self.last_t_s, t_s)
        self.full_duration_s = self.last_t_s + self.last_pos_dt
        if self.prev_pair is not None:
            self.prev_pair[2].close()
        self.prev_pair, self.cur_pair = self.cur_pair, (t_s, idx, tile)
        return True

    def sample_at(self, target_t: float) -> tuple[Any | None, float | None, int | None, bool]:
        while not self.eof and self.cur_pair is not None and self.cur_pair[0] < target_t:
            if not self._advance():
                break
        if self.cur_pair is None or (self.eof and target_t > self.cur_pair[0] + 0.05):
            return None, None, None, True
        ch = self.prev_pair if (self.prev_pair is not None and abs(self.prev_pair[0] - target_t) <= abs(self.cur_pair[0] - target_t)) else self.cur_pair
        return ch[2].copy(), ch[0], ch[1], False

    def close(self) -> None:
        for attr in ("prev_pair", "cur_pair"):
            if (p := getattr(self, attr, None)) is not None:
                p[2].close()
                setattr(self, attr, None)
        if self.container is not None:
            try:
                self.container.close()
            except Exception:
                pass
            self.container = None


def _render_review_page(entries: list[dict[str, Any]], out_path: Path, *, has_benchmark: bool, image_mod: Any, draw_mod: Any) -> dict[str, Any]:
    cw = max([e["final_tile"].width for e in entries] + ([e["bench_tile"].width for e in entries if e["bench_tile"] is not None] if has_benchmark else []))
    ch = max([e["final_tile"].height for e in entries] + ([e["bench_tile"].height for e in entries if e["bench_tile"] is not None] if has_benchmark else []))
    hdr_h, pad, pgap = 28, 8, 6
    pw, ph = (cw * 2 + pgap) if has_benchmark else cw, hdr_h + ch
    cols = 2 if len(entries) > 1 else 1
    rows = math.ceil(len(entries) / cols)
    canvas_w, canvas_h = cols * pw + (cols + 1) * pad, rows * ph + (rows + 1) * pad
    canvas = image_mod.new("RGB", (canvas_w, canvas_h), (24, 26, 30))
    draw = draw_mod.Draw(canvas)
    try:
        for pos, e in enumerate(entries):
            r, c = divmod(pos, cols)
            ox, oy = pad + c * (pw + pad), pad + r * (ph + pad)
            flags = [t for cond, t in ((e["is_tail_anchor"], "TAIL"), (e["is_last_decodable"], "LAST")) if cond]
            tag = f" [{'/'.join(flags)}]" if flags else ""
            if has_benchmark:
                hdr = f"T={e['actual_t_s']:.2f}s | L:Bench MISSING | R:Final #{e['frame_index']}{tag}" if e["benchmark_missing"] else f"T={e['actual_t_s']:.2f}s | L:Bench #{e['benchmark_frame_index']} ({e['benchmark_t_s']:.2f}s) | R:Final #{e['frame_index']}{tag}"
            else:
                hdr = f"T={e['actual_t_s']:.2f}s | Final #{e['frame_index']}{tag}"
            draw.rectangle([ox, oy, ox + pw - 1, oy + hdr_h - 1], fill=(38, 42, 48))
            draw.text((ox + 6, oy + 7), hdr, fill=(240, 244, 248))

            def _paste_tile(tile: Any, x: int, bg: tuple[int, int, int]) -> None:
                box = image_mod.new("RGB", (cw, ch), bg)
                if tile is not None:
                    box.paste(tile, ((cw - tile.width) // 2, (ch - tile.height) // 2))
                else:
                    ld = draw_mod.Draw(box)
                    ld.line([(0, 0), (cw - 1, ch - 1)], fill=(120, 45, 45), width=2)
                    ld.line([(cw - 1, 0), (0, ch - 1)], fill=(120, 45, 45), width=2)
                    ld.rectangle([8, max(8, ch // 2 - 20), max(10, cw - 9), min(ch - 8, ch // 2 + 20)], fill=(45, 22, 22))
                    ld.text((16, max(12, ch // 2 - 6)), "BENCHMARK ENDED (NO FRAME)", fill=(255, 210, 210))
                canvas.paste(box, (x, oy + hdr_h))
                box.close()

            if has_benchmark:
                _paste_tile(e["bench_tile"], ox, (18, 18, 22))
                _paste_tile(e["final_tile"], ox + cw + pgap, (12, 14, 16))
            else:
                _paste_tile(e["final_tile"], ox, (12, 14, 16))
        canvas.save(out_path, format="PNG", compress_level=3)
        return {"filename": out_path.name, "sha256": _sha256_file(out_path), "width": canvas_w, "height": canvas_h, "sample_indices": [e["index"] for e in entries], "timestamps_s": [round(e["actual_t_s"], 4) for e in entries]}
    finally:
        canvas.close()
        for e in entries:
            for k in ("final_tile", "bench_tile"):
                if e.get(k) is not None:
                    e[k].close()
                    e[k] = None


def _is_managed_review_file(name: str) -> bool:
    return name == "review_sheet_manifest.json" or bool(re.fullmatch(r"(?:review|causal)_page_\d+\.png", name))


def _warp_similarity_interior(src: Any, scale: float, tx: float, ty: float, y0: int, y1: int, x0: int, x1: int, np_mod: Any) -> Any:
    h, w = src.shape
    yy, xx = np_mod.mgrid[y0:y1, x0:x1].astype(np_mod.float32)
    cy, cx = (h - 1) * 0.5, (w - 1) * 0.5
    sy = np_mod.clip((yy - cy) / scale + cy - ty, 0.0, float(h - 1) - 1e-4)
    sx = np_mod.clip((xx - cx) / scale + cx - tx, 0.0, float(w - 1) - 1e-4)
    iy = np_mod.floor(sy).astype(np_mod.int32)
    ix = np_mod.floor(sx).astype(np_mod.int32)
    fy, fx = sy - iy, sx - ix
    iy1, ix1 = np_mod.minimum(iy + 1, h - 1), np_mod.minimum(ix + 1, w - 1)
    return (
        src[iy, ix] * (1.0 - fy) * (1.0 - fx)
        + src[iy, ix1] * (1.0 - fy) * fx
        + src[iy1, ix] * fy * (1.0 - fx)
        + src[iy1, ix1] * fy * fx
    )


def _detect_f1_affine_static_pan_zoom(f_a: Any, f_b: Any, np_mod: Any) -> dict[str, Any]:
    from PIL import Image, ImageFilter
    def _prep(arr: Any) -> Any:
        ah, aw = arr.shape
        im = Image.fromarray(np_mod.clip(arr, 0, 255).astype(np_mod.uint8))
        sc_d = 72.0 / float(max(1, ah, aw))
        if sc_d < 1.0:
            im = im.resize((max(16, int(round(aw * sc_d))), max(16, int(round(ah * sc_d)))), Image.Resampling.BOX)
        return np_mod.asarray(im.filter(ImageFilter.GaussianBlur(radius=0.8)), dtype=np_mod.float32)
    a = _prep(f_a)
    b = _prep(f_b)
    h, w = a.shape
    if h < 12 or w < 12 or a.shape != b.shape:
        return {"suspected": False, "raw_mad": 0.0, "affine_residual_mad": 0.0, "affine_p50_residual": 0.0, "contact_p95_residual": 0.0, "motion_explained_ratio": 0.0, "estimated_scale": 1.0, "estimated_shift_px": [0.0, 0.0], "advisory_only": True}
    y0, y1 = max(1, int(round(h * 0.18))), min(h - 1, int(round(h * 0.74)))
    x0, x1 = max(1, int(round(w * 0.10))), min(w - 1, int(round(w * 0.90)))
    tgt = b[y0:y1, x0:x1]
    raw_mad = float(np_mod.mean(np_mod.abs(tgt - a[y0:y1, x0:x1])))
    best = (float("inf"), 1.0, 0.0, 0.0)
    for sc in (0.86, 0.93, 1.0, 1.07, 1.14):
        for tx in (-6.0, -3.0, 0.0, 3.0, 6.0):
            for ty in (-6.0, -3.0, 0.0, 3.0, 6.0):
                m = float(np_mod.mean(np_mod.abs(tgt - _warp_similarity_interior(a, sc, tx, ty, y0, y1, x0, x1, np_mod))))
                if m < best[0]:
                    best = (m, sc, tx, ty)
    for ds, dt in ((0.025, 1.2), (0.008, 0.4), (0.003, 0.15)):
        _, bs0, btx0, bty0 = best
        for sc in (max(0.75, bs0 - ds), bs0, min(1.30, bs0 + ds)):
            for tx in (btx0 - dt, btx0, btx0 + dt):
                for ty in (bty0 - dt, bty0, bty0 + dt):
                    m = float(np_mod.mean(np_mod.abs(tgt - _warp_similarity_interior(a, sc, tx, ty, y0, y1, x0, x1, np_mod))))
                    if m < best[0]:
                        best = (m, sc, tx, ty)
    _, bs, btx, bty = best
    res = np_mod.abs(tgt - _warp_similarity_interior(a, bs, btx, bty, y0, y1, x0, x1, np_mod))
    aff_mad = float(np_mod.mean(res))
    p50_res = float(np_mod.percentile(res, 50))
    p95_res = float(np_mod.percentile(res, 95))
    explained = max(0.0, 1.0 - aff_mad / max(raw_mad, 1e-6))
    has_aff_motion = abs(bs - 1.0) >= 0.015 or abs(btx) >= 0.8 or abs(bty) >= 0.8
    suspected = bool(
        raw_mad >= 0.8
        and (
            (has_aff_motion and aff_mad <= 2.8 and p95_res <= 9.5 and explained >= 0.50)
            or (has_aff_motion and p50_res <= 2.2 and aff_mad <= 4.8 and explained >= 0.72 and p95_res <= 18.0 and raw_mad >= 11.0)
            or (raw_mad <= 2.5 and aff_mad <= 1.8 and p95_res <= 7.0)
        )
    )
    return {
        "suspected": suspected,
        "raw_mad": round(raw_mad, 3),
        "affine_residual_mad": round(aff_mad, 3),
        "affine_p50_residual": round(p50_res, 3),
        "contact_p95_residual": round(p95_res, 3),
        "motion_explained_ratio": round(explained, 3),
        "estimated_scale": round(bs, 4),
        "estimated_shift_px": [round(btx, 2), round(bty, 2)],
        "advisory_only": True,
    }


def _active_region_crop_box(images_rgb: list[Any], np_mod: Any) -> tuple[int, int, int, int]:
    w0, h0 = images_rgb[0].size
    cw, ch = max(16, w0 // 2), max(16, h0 // 2)
    if len(images_rgb) < 2 or w0 < 32 or h0 < 32:
        return ((w0 - cw) // 2, (h0 - ch) // 2, (w0 - cw) // 2 + cw, (h0 - ch) // 2 + ch)
    tw = 72
    th = max(16, int(round(h0 * (tw / float(w0)))))
    arrs = [np_mod.asarray(im.resize((tw, th)), dtype=np_mod.float32) for im in images_rgb[:3]]
    dmap = np_mod.zeros((th, tw), dtype=np_mod.float32)
    for i in range(len(arrs) - 1):
        dmap += np_mod.mean(np_mod.abs(arrs[i + 1] - arrs[i]), axis=2)
    dmap += np_mod.mean(np_mod.abs(arrs[-1] - arrs[0]), axis=2)
    if float(np_mod.max(dmap)) < 2.0:
        return ((w0 - cw) // 2, (h0 - ch) // 2, (w0 - cw) // 2 + cw, (h0 - ch) // 2 + ch)
    my, mx = max(1, int(th * 0.12)), max(1, int(tw * 0.10))
    dmap[:my, :] = 0.0; dmap[th - my :, :] = 0.0; dmap[:, :mx] = 0.0; dmap[:, tw - mx :] = 0.0
    win_y, win_x = max(4, th // 4), max(4, tw // 4)
    best_s, best_cy, best_cx = -1.0, th // 2, tw // 2
    for y in range(my, max(my + 1, th - my - win_y + 1), max(1, win_y // 3)):
        for x in range(mx, max(mx + 1, tw - mx - win_x + 1), max(1, win_x // 3)):
            sc = float(np_mod.sum(dmap[y : y + win_y, x : x + win_x]))
            if sc > best_s:
                best_s, best_cy, best_cx = sc, y + win_y // 2, x + win_x // 2
    cx = int(round((best_cx / float(tw)) * w0))
    cy = int(round((best_cy / float(th)) * h0))
    x0 = max(0, min(w0 - cw, cx - cw // 2))
    y0 = max(0, min(h0 - ch, cy - ch // 2))
    return (x0, y0, x0 + cw, y0 + ch)


def _render_causal_proof_page(seg_blocks: list[dict[str, Any]], out_path: Path, *, image_mod: Any, draw_mod: Any, np_mod: Any) -> dict[str, Any]:
    pad, hdr_h, lbl_h, gap = 10, 44, 18, 6
    tw_hi, tw_strip, strip_cols = 192, 144, 8
    ref_im = seg_blocks[0]["frames"][0][2]
    ar = ref_im.height / float(max(1, ref_im.width))
    th_hi = max(16, int(round(tw_hi * ar)))
    th_strip = max(16, int(round(tw_strip * ar)))
    page_w = max(pad * 2 + 6 * tw_hi + 5 * gap, pad * 2 + strip_cols * tw_strip + (strip_cols - 1) * gap)
    block_heights: list[int] = []
    for blk in seg_blocks:
        srows = max(1, math.ceil(len(blk["frames"]) / float(strip_cols)))
        block_heights.append(hdr_h + gap + (th_hi + lbl_h) + gap + srows * (th_strip + lbl_h + gap) + pad)
    canvas_h = pad + sum(block_heights)
    canvas = image_mod.new("RGB", (page_w, canvas_h), (18, 20, 24))
    draw = draw_mod.Draw(canvas)
    seg_ids: list[str] = []
    try:
        cur_y = pad
        for blk, bh in zip(seg_blocks, block_heights):
            sid = blk["seg_id"]
            seg_ids.append(sid)
            frs = blk["frames"]
            draw.rectangle([pad, cur_y, page_w - pad, cur_y + hdr_h], fill=(38, 46, 58))
            hdr1 = f"{sid} [CAUSAL] T={blk['out_t0']:.2f}..{blk['out_t1']:.2f}s (src {blk['src_in_s']:.2f}..{blk['src_end_s']:.2f}s @{blk['speed']:.2f}x) | delta: {blk['state_delta']}"
            hdr2 = f"action: {blk['action']} | copy: {'; '.join(blk['overlapping_captions']) or '(none)'}"
            draw.text((pad + 6, cur_y + 4), hdr1[:150], fill=(245, 248, 252))
            draw.text((pad + 6, cur_y + 24), hdr2[:150], fill=(205, 222, 240))
            row1_y = cur_y + hdr_h + gap
            tri_idx = [0, len(frs) // 2, len(frs) - 1]
            tri_imgs = [frs[i][2] for i in tri_idx]
            cbox = _active_region_crop_box(tri_imgs, np_mod)
            hi_items = [
                (f"START T={frs[tri_idx[0]][0]:.2f}s", tri_imgs[0]),
                (f"MID T={frs[tri_idx[1]][0]:.2f}s", tri_imgs[1]),
                (f"END T={frs[tri_idx[2]][0]:.2f}s", tri_imgs[2]),
                (f"2x START T={frs[tri_idx[0]][0]:.2f}s", tri_imgs[0].crop(cbox)),
                (f"2x MID T={frs[tri_idx[1]][0]:.2f}s", tri_imgs[1].crop(cbox)),
                (f"2x END T={frs[tri_idx[2]][0]:.2f}s", tri_imgs[2].crop(cbox)),
            ]
            for hi_i, (hlbl, him) in enumerate(hi_items):
                x0 = pad + hi_i * (tw_hi + gap)
                rz = him.resize((tw_hi, th_hi), image_mod.Resampling.BILINEAR)
                canvas.paste(rz, (x0, row1_y))
                rz.close()
                if hi_i >= 3:
                    him.close()
                bcol = (70, 195, 130) if hi_i < 3 else (235, 175, 65)
                draw.rectangle([x0, row1_y, x0 + tw_hi - 1, row1_y + th_hi - 1], outline=bcol, width=2)
                draw.text((x0 + 3, row1_y + th_hi + 2), hlbl[:26], fill=bcol)
            row2_y = row1_y + th_hi + lbl_h + gap
            for fi_pos, (t_f, fidx_f, fim) in enumerate(frs):
                sr, sc = divmod(fi_pos, strip_cols)
                x0 = pad + sc * (tw_strip + gap)
                y0 = row2_y + sr * (th_strip + lbl_h + gap)
                rz = fim.resize((tw_strip, th_strip), image_mod.Resampling.BILINEAR)
                canvas.paste(rz, (x0, y0))
                rz.close()
                draw.rectangle([x0, y0, x0 + tw_strip - 1, y0 + th_strip - 1], outline=(100, 140, 190), width=1)
                draw.text((x0 + 2, y0 + th_strip + 2), f"T={t_f:.2f}s #{fidx_f}", fill=(220, 228, 236))
            cur_y += bh
        canvas.save(out_path, format="PNG", compress_level=3)
        return {"filename": out_path.name, "sha256": _sha256_file(out_path), "width": page_w, "height": canvas_h, "seg_ids": seg_ids}
    finally:
        canvas.close()


def _commit_staged_review_dir(staging_dir: Path, out_dir_resolved: Path) -> None:
    if out_dir_resolved.exists() and not out_dir_resolved.is_dir():
        raise OSError(f"OUTPUT_DIR_ERROR: target path exists and is not a directory: {out_dir_resolved}")
    if not out_dir_resolved.exists():
        os.rename(staging_dir, out_dir_resolved)
        return
    existing = list(out_dir_resolved.iterdir())
    backup = out_dir_resolved.parent / f".review_sheet_prev_{os.getpid()}_{uuid.uuid4().hex[:8]}"
    if all(p.is_file() and _is_managed_review_file(p.name) for p in existing):
        os.rename(out_dir_resolved, backup)
        try:
            os.rename(staging_dir, out_dir_resolved)
        except Exception:
            if not out_dir_resolved.exists() and backup.exists():
                try:
                    os.rename(backup, out_dir_resolved)
                except Exception:
                    pass
            raise
        shutil.rmtree(backup, ignore_errors=True)
        return
    backup.mkdir(parents=True, exist_ok=False)
    moved_old, moved_new = [], []
    try:
        for p in sorted(existing, key=lambda x: x.name):
            if p.is_file() and _is_managed_review_file(p.name):
                os.replace(p, backup / p.name)
                moved_old.append(p.name)
        for p in sorted(staging_dir.iterdir(), key=lambda x: x.name):
            os.replace(p, out_dir_resolved / p.name)
            moved_new.append(p.name)
    except Exception:
        for n in moved_new:
            if (out_dir_resolved / n).exists():
                try:
                    (out_dir_resolved / n).unlink()
                except Exception:
                    pass
        for n in reversed(moved_old):
            if (backup / n).exists():
                try:
                    os.replace(backup / n, out_dir_resolved / n)
                except Exception:
                    pass
        shutil.rmtree(backup, ignore_errors=True)
        raise
    shutil.rmtree(backup, ignore_errors=True)
    shutil.rmtree(staging_dir, ignore_errors=True)


def generate_review_sheets(final_path: Path, out_dir: Path, *, benchmark_path: Path | None = None, interval_s: float = 1.0, pairs_per_page: int = MAX_REVIEW_PAIRS_PER_PAGE, spec_path: Path | None = None, storyboard_path: Path | None = None) -> tuple[dict[str, Any], int]:
    if not _is_num(interval_s) or not (0.0 < float(interval_s) <= 1.0):
        return {"ok": False, "error_code": "INVALID_INTERVAL", "message": f"interval_s must be finite and in (0, 1.0] (got {interval_s!r})."}, 2
    if not _is_int(pairs_per_page) or not (1 <= pairs_per_page <= MAX_REVIEW_PAIRS_PER_PAGE):
        return {"ok": False, "error_code": "INVALID_PAGE_SIZE", "message": f"pairs_per_page must be int in [1, {MAX_REVIEW_PAIRS_PER_PAGE}] (got {pairs_per_page!r})."}, 2
    if not final_path.is_file():
        return {"ok": False, "error_code": "FILE_NOT_FOUND", "message": f"Final video not found: {final_path}"}, 2
    if benchmark_path is not None and not benchmark_path.is_file():
        return {"ok": False, "error_code": "FILE_NOT_FOUND", "message": f"Benchmark video not found: {benchmark_path}"}, 2
    if spec_path is not None and not spec_path.is_file():
        return {"ok": False, "error_code": "FILE_NOT_FOUND", "message": f"Assembly spec not found: {spec_path}"}, 2
    if storyboard_path is not None and not storyboard_path.is_file():
        return {"ok": False, "error_code": "FILE_NOT_FOUND", "message": f"Storyboard not found: {storyboard_path}"}, 2
    if missing := [m for m in ("av", "numpy", "PIL") if not _has_mod(m)]:
        return {"ok": False, "error_code": "MISSING_DEPENDENCY", "message": f"review-sheet requires av, numpy, PIL; missing: {missing}."}, 2

    interval_f = float(interval_s)
    staging_dir: Path | None = None
    final_container = bench_sampler = prev_item = last_item = None
    page_buf: list[dict[str, Any]] = []
    pend_reg: deque[dict[str, Any]] = deque()
    tail_ring: deque[tuple[float, int, Any]] = deque()
    causal_trackers: list[dict[str, Any]] = []
    display_seg_records: list[dict[str, Any]] = []
    spec_sha = sb_sha = None
    vo_script_txt = ""

    def _cleanup() -> None:
        nonlocal prev_item, last_item
        for e in page_buf:
            for k in ("final_tile", "bench_tile"):
                if e.get(k) is not None:
                    e[k].close()
        page_buf.clear()
        for ct in causal_trackers:
            for item in ct.get("frames") or []:
                if item[2] is not None:
                    item[2].close()
            ct["frames"] = []
            if ct.get("last_seen") is not None and ct["last_seen"][2] is not None:
                ct["last_seen"][2].close()
                ct["last_seen"] = None
        while pend_reg:
            if (t := pend_reg.popleft().get("tile")) is not None:
                t.close()
        while tail_ring:
            tail_ring.popleft()[2].close()
        for nm in ("prev_item", "last_item"):
            if (it := prev_item if nm == "prev_item" else last_item) is not None:
                it[2].close()
        prev_item = last_item = None

    try:
        try:
            import av  # type: ignore
            import numpy as np  # type: ignore
            from PIL import Image, ImageDraw  # type: ignore
        except Exception as exc:
            raise ImportError(f"MISSING_DEPENDENCY: failed importing review-sheet dependency: {exc}") from exc

        out_res = out_dir.resolve()
        if out_res.exists() and not out_res.is_dir():
            raise OSError(f"OUTPUT_DIR_ERROR: out_dir exists and is not a directory: {out_res}")
        out_res.parent.mkdir(parents=True, exist_ok=True)
        staging_dir = Path(tempfile.mkdtemp(prefix=".review_sheet_stage_", dir=str(out_res.parent)))

        final_sha, bench_sha = _sha256_file(final_path), (_sha256_file(benchmark_path) if benchmark_path else None)
        if spec_path is not None:
            spec_sha = _sha256_file(spec_path)
            asm_obj = load_json_strict(spec_path.read_text(encoding="utf-8"))
            asm_plan = analyze_assembly_spec(asm_obj, allow_post_exec=True)
            if not asm_plan.get("valid"):
                raise ValueError(f"INVALID_SPEC: assembly_spec failed plan validation: {asm_plan.get('errors')[:3]}")
            sb_vid_map: dict[str, dict[str, Any]] = {}
            if storyboard_path is not None:
                sb_sha = _sha256_file(storyboard_path)
                sb_obj = load_json_strict(storyboard_path.read_text(encoding="utf-8"))
                if isinstance(sb_obj, dict):
                    vo_b = sb_obj.get("voiceover")
                    if isinstance(vo_b, dict) and isinstance(vo_b.get("script"), str):
                        vo_script_txt = vo_b["script"].strip()
                    for vv in sb_obj.get("videos") or []:
                        if isinstance(vv, dict) and isinstance(vv.get("id"), str) and vv["id"].strip():
                            sb_vid_map[vv["id"].strip()] = vv
            ov_list = [o for o in (asm_obj.get("overlays") or []) if isinstance(o, dict) and o.get("enabled", True) is not False]
            for idx_s, seg in enumerate(asm_obj.get("segments") or []):
                if not isinstance(seg, dict) or idx_s >= len(asm_plan.get("timeline") or []):
                    continue
                tl_i = asm_plan["timeline"][idx_s]
                ot0, ot1 = float(tl_i["out_t0"]), float(tl_i["out_t1"])
                vid_ref = seg.get("storyboard_video_id")
                vid_k = str(vid_ref).strip() if vid_ref is not None else Path(str(seg.get("path", ""))).stem
                sb_v = sb_vid_map.get(vid_k) or {}
                pm_s = seg.get("proof_mode") if seg.get("proof_mode") in VALID_PROOF_MODES else sb_v.get("proof_mode")
                ov_caps = [str(o.get("text") or o.get("headline") or "").strip() for o in ov_list if _is_num(o.get("t0")) and _is_num(o.get("t1")) and float(o["t0"]) < ot1 and float(o["t1"]) > ot0]
                ov_caps = [c for c in ov_caps if c]
                if pm_s == "causal":
                    causal_trackers.append({
                        "seg_id": str(seg.get("seg_id") or f"SEG_{idx_s + 1:02d}"),
                        "storyboard_video_id": vid_k or None,
                        "out_t0": round(ot0, 4),
                        "out_t1": round(ot1, 4),
                        "src_in_s": round(float(seg.get("in_s", 0.0)), 4),
                        "src_end_s": round(float(seg.get("in_s", 0.0)) + float(tl_i["src_consumed_s"]), 4),
                        "speed": round(float(seg.get("speed", 1.0)), 4),
                        "action": str(sb_v.get("action") or seg.get("action") or ""),
                        "state_delta": str(sb_v.get("state_delta") or seg.get("state_delta") or ""),
                        "invariants": list(sb_v.get("invariants") or seg.get("invariants") or []),
                        "overlapping_captions": ov_caps,
                        "next_t": ot0,
                        "frames": [],
                        "last_seen": None,
                    })
                else:
                    display_seg_records.append({
                        "seg_id": str(seg.get("seg_id") or f"SEG_{idx_s + 1:02d}"),
                        "storyboard_video_id": vid_k or None,
                        "source_type": str(seg.get("source_type") or ""),
                        "out_t0": round(ot0, 4),
                        "out_t1": round(ot1, 4),
                        "overlapping_captions": ov_caps,
                    })
        final_container = av.open(str(final_path))
        vstreams = [s for s in final_container.streams if s.type == "video"]
        if not vstreams:
            raise ValueError("NO_VIDEO_STREAM: final video has no video stream.")
        vs = vstreams[0]
        width, height = int(vs.width or 0), int(vs.height or 0)
        rate = vs.average_rate or vs.guessed_rate
        fps = float(rate) if (rate and float(rate) > 0) else 24.0
        tbf = Fraction(vs.time_base) if vs.time_base else Fraction(1, int(round(fps)))
        est_dur = float(Fraction(int(vs.duration)) * tbf) if (vs.duration is not None and vs.time_base) else (float(final_container.duration) / 1_000_000.0 if final_container.duration else 0.0)
        if est_dur > 0 and (int(math.floor(est_dur / interval_f)) + 1) > MAX_REVIEW_SAMPLES:
            raise ValueError(f"SAMPLE_LIMIT_EXCEEDED: duration {est_dur:.2f}s at interval {interval_f:.3f}s exceeds cap {MAX_REVIEW_SAMPLES}.")
        if benchmark_path is not None:
            bench_sampler = _StreamingBenchmarkSampler(benchmark_path, av, np, Image)

        base_pts: Fraction | None = None
        pts_inc = non_mono = False
        fc, prev_t, nom_dt, last_dt, vfr_irr, max_dev = 0, None, 1.0 / fps, 1.0 / fps, 0, 0.0
        vfr_tol = max(0.004, 0.15 * nom_dt)
        cwarns: set[str] = set()
        pages_meta, samples_meta, raw_ts = [], [], []
        emitted_idx, sched_idx = set(), set()
        short_miss, last_sel_t, next_tgt = 0, None, 0.0

        def _flush() -> None:
            if not page_buf:
                return
            pidx = len(pages_meta) + 1
            pi = _render_review_page(page_buf, staging_dir / f"review_page_{pidx:03d}.png", has_benchmark=(bench_sampler is not None), image_mod=Image, draw_mod=ImageDraw)  # type: ignore[operator]
            pi["page_index"] = pidx
            pages_meta.append(pi)
            page_buf.clear()

        def _commit(t_act: float, fidx: int, tile_im: Any, *, target_t: float, is_tail: bool = False, is_last: bool = False) -> None:
            nonlocal short_miss
            if len(samples_meta) >= MAX_REVIEW_SAMPLES:
                tile_im.close()
                raise ValueError(f"SAMPLE_LIMIT_EXCEEDED: reached hard cap {MAX_REVIEW_SAMPLES} samples.")
            bt = bts = bfidx = None
            bmiss = False
            if bench_sampler is not None:
                bt, bts, bfidx, bmiss = bench_sampler.sample_at(t_act)
                short_miss += int(bmiss)
            entry = {"index": len(samples_meta), "target_t_s": round(target_t, 4), "actual_t_s": round(t_act, 4), "frame_index": fidx, "benchmark_t_s": round(bts, 4) if bts is not None else None, "benchmark_frame_index": bfidx, "benchmark_missing": bmiss, "is_tail_anchor": is_tail, "is_last_decodable": is_last, "final_tile": tile_im, "bench_tile": bt}
            samples_meta.append({k: v for k, v in entry.items() if k not in ("final_tile", "bench_tile")})
            raw_ts.append(t_act); emitted_idx.add(fidx); page_buf.append(entry)
            if len(page_buf) >= pairs_per_page:
                _flush()

        def _sched(t_act: float, fidx: int, tile_im: Any, target_t: float) -> None:
            if len(samples_meta) + len(pend_reg) >= MAX_REVIEW_SAMPLES:
                tile_im.close()
                raise ValueError(f"SAMPLE_LIMIT_EXCEEDED: reached hard cap {MAX_REVIEW_SAMPLES} samples.")
            pend_reg.append({"t_raw": t_act, "frame_index": fidx, "tile": tile_im, "target_t": target_t, "is_tail_anchor": False, "is_last_decodable": False})
            sched_idx.add(fidx)

        for frame in final_container.decode(video=0):
            if frame.pts is None:
                pts_inc = True
                base_pts = base_pts or Fraction(0)
                t_s = fc / fps
            else:
                rf = Fraction(int(frame.pts)) * tbf
                base_pts = base_pts if base_pts is not None else rf
                t_s = float(rf - base_pts)
            if prev_t is not None:
                if (dts := t_s - prev_t) <= 0.0:
                    non_mono = True
                else:
                    last_dt = dts
                    dev = abs(dts - nom_dt)
                    max_dev = max(max_dev, dev)
                    vfr_irr += int(dev > vfr_tol)
            prev_t = t_s

            tile = _frame_to_review_tile(frame, vs, np, Image, cwarns)
            fidx = fc
            fc += 1
            for ct in causal_trackers:
                if ct["out_t0"] - 1e-3 <= t_s < ct["out_t1"] - 1e-4:
                    if ct["last_seen"] is not None:
                        ct["last_seen"][2].close()
                    ct["last_seen"] = (t_s, fidx, tile.copy())
                    if (not ct["frames"] or t_s >= ct["next_t"] - 1e-6) and len(ct["frames"]) < 16:
                        ct["frames"].append((t_s, fidx, tile.copy()))
                        while ct["next_t"] <= t_s + 1e-6:
                            ct["next_t"] += 0.2
            tail_ring.append((t_s, fidx, tile.copy()))
            while (len(tail_ring) > 2 and (t_s - tail_ring[1][0]) > REVIEW_TAIL_HOLDBACK_S) or len(tail_ring) > MAX_TAIL_RING_ITEMS:
                tail_ring.popleft()[2].close()
            if fc == 1:
                _sched(t_s, fidx, tile.copy(), 0.0)
                last_sel_t, next_tgt = t_s, interval_f
            else:
                while t_s >= next_tgt - 1e-9:
                    use_prev = prev_item is not None and prev_item[1] not in sched_idx and (
                        (last_sel_t is not None and (t_s - last_sel_t) > 1.0 and (prev_item[0] - last_sel_t) <= 1.0 and prev_item[0] > last_sel_t)
                        or abs(prev_item[0] - next_tgt) <= abs(t_s - next_tgt)
                    )
                    ct, cidx, ctile = prev_item if (use_prev and prev_item is not None) else (t_s, fidx, tile)
                    if cidx not in sched_idx:
                        _sched(ct, cidx, ctile.copy(), next_tgt)
                        last_sel_t, next_tgt = ct, ct + interval_f
                    else:
                        next_tgt += interval_f
                    if (len(samples_meta) + len(pend_reg)) >= MAX_REVIEW_SAMPLES and t_s >= next_tgt - 1e-9:
                        raise ValueError(f"SAMPLE_LIMIT_EXCEEDED: exceeded hard cap {MAX_REVIEW_SAMPLES} samples.")
            while pend_reg and (t_s - pend_reg[0]["t_raw"]) > REVIEW_TAIL_HOLDBACK_S:
                p = pend_reg.popleft()
                _commit(p["t_raw"], p["frame_index"], p["tile"], target_t=p["target_t"], is_tail=p["is_tail_anchor"], is_last=p["is_last_decodable"])
            if prev_item is not None:
                prev_item[2].close()
            prev_item = (t_s, fidx, tile)
            if last_item is not None:
                last_item[2].close()
            last_item = (t_s, fidx, tile.copy())

        if fc == 0 or last_item is None:
            raise ValueError("ZERO_FRAMES: final video decoded 0 frames.")
        last_ft, full_dur = last_item[0], last_item[0] + last_dt
        tail_tgt = max(0.0, full_dur - 0.2)
        tail_cands: dict[int, dict[str, Any]] = {}
        while pend_reg:
            p = pend_reg.popleft()
            tail_cands[p["frame_index"]] = p
        if tail_ring:
            bt = min(tail_ring, key=lambda x: (abs(x[0] - tail_tgt), x[1]))
            if bt[1] in emitted_idx:
                for sm in samples_meta:
                    if sm["frame_index"] == bt[1]:
                        sm["is_tail_anchor"] = True
            elif bt[1] in tail_cands:
                tail_cands[bt[1]]["is_tail_anchor"] = True
            else:
                tail_cands[bt[1]] = {"t_raw": bt[0], "frame_index": bt[1], "tile": bt[2].copy(), "target_t": tail_tgt, "is_tail_anchor": True, "is_last_decodable": bt[1] == last_item[1]}
        if last_item[1] in emitted_idx:
            for sm in samples_meta:
                if sm["frame_index"] == last_item[1]:
                    sm["is_last_decodable"] = True
        elif last_item[1] in tail_cands:
            tail_cands[last_item[1]]["is_last_decodable"] = True
            if abs(last_item[0] - tail_tgt) <= 0.05:
                tail_cands[last_item[1]]["is_tail_anchor"] = True
        else:
            tail_cands[last_item[1]] = {"t_raw": last_item[0], "frame_index": last_item[1], "tile": last_item[2].copy(), "target_t": last_ft, "is_tail_anchor": abs(last_item[0] - tail_tgt) <= 0.05, "is_last_decodable": True}

        sorted_tails = sorted(tail_cands.values(), key=lambda x: (x["t_raw"], x["frame_index"]))
        try:
            for cand in sorted_tails:
                tim, cand["tile"] = cand["tile"], None
                _commit(cand["t_raw"], cand["frame_index"], tim, target_t=cand["target_t"], is_tail=cand["is_tail_anchor"], is_last=cand["is_last_decodable"])
        finally:
            for cand in sorted_tails:
                if cand.get("tile") is not None:
                    cand["tile"].close()
        _flush()
        causal_pages_meta: list[dict[str, Any]] = []
        required_causal_meta: list[dict[str, Any]] = []
        if causal_trackers:
            for ct in causal_trackers:
                if ct["last_seen"] is not None:
                    ls_t, ls_idx, ls_im = ct["last_seen"]
                    ct["last_seen"] = None
                    if not ct["frames"] or ct["frames"][-1][1] != ls_idx:
                        ct["frames"].append((ls_t, ls_idx, ls_im))
                    else:
                        ls_im.close()
            ready_blocks = [ct for ct in causal_trackers if ct["frames"]]
            for bpos in range(0, len(ready_blocks), 2):
                chunk = ready_blocks[bpos : bpos + 2]
                cp_idx = len(causal_pages_meta) + 1
                cpi = _render_causal_proof_page(chunk, staging_dir / f"causal_page_{cp_idx:03d}.png", image_mod=Image, draw_mod=ImageDraw, np_mod=np)
                cpi["page_index"] = cp_idx
                causal_pages_meta.append(cpi)
            for ct in causal_trackers:
                required_causal_meta.append({
                    "seg_id": ct["seg_id"],
                    "storyboard_video_id": ct["storyboard_video_id"],
                    "out_t0": ct["out_t0"],
                    "out_t1": ct["out_t1"],
                    "src_in_s": ct["src_in_s"],
                    "src_end_s": ct["src_end_s"],
                    "speed": ct["speed"],
                    "action": ct["action"],
                    "state_delta": ct["state_delta"],
                    "invariants": ct["invariants"],
                    "overlapping_captions": ct["overlapping_captions"],
                    "sampled_timestamps_s": [round(float(x[0]), 4) for x in ct["frames"]],
                })

        gaps = [raw_ts[i + 1] - raw_ts[i] for i in range(len(raw_ts) - 1)]
        neg_g = [g for g in gaps if g <= 0.0]
        max_gr = max(gaps) if gaps else 0.0
        max_gd = round(max_gr, 6) if max_gr > 1.0 else round(max_gr, 4)
        tp = max(0, fc - 1)
        vfr_det = bool(tp >= 4 and (((vfr_irr / tp) if tp else 0.0) > 0.10 or max_dev > max(0.015, 0.35 * nom_dt)))
        issues = [m for cond, m in (
            (pts_inc, "PTS_INCOMPLETE: one or more frames lacked valid PTS."),
            (non_mono, "NON_MONOTONIC_PTS: backward or duplicate frame PTS detected."),
            (bool(bench_sampler and bench_sampler.pts_incomplete), "BENCHMARK_PTS_INCOMPLETE: benchmark frames lacked valid PTS."),
            (bool(bench_sampler and bench_sampler.non_monotonic_pts), "BENCHMARK_NON_MONOTONIC_PTS: benchmark backward/duplicate PTS."),
            (bool(neg_g), f"NON_MONOTONIC_SAMPLE_TIMESTAMPS: min_sample_gap_s={min(neg_g) if neg_g else 0:.6f}s <= 0.0s."),
            (max_gr > 1.0, f"MAX_SAMPLE_GAP_EXCEEDED: max_sample_gap_s={max_gr:.6f}s > 1.0s."),
            (not any(sm.get("is_last_decodable") for sm in samples_meta), "MISSING_LAST_DECODABLE_FRAME"),
        ) if cond]
        cov_ok = not issues
        has_bm = benchmark_path is not None and bench_sampler is not None
        manifest = {
            "schema_version": "1.0", "layout": "left_benchmark_right_final" if has_bm else "single_final",
            "manual_review_required": True, "sheets_complete_not_approved": True,
            "final_video": {"filename": final_path.name, "sha256": final_sha, "width": width, "height": height, "frame_count": fc, "duration_s": round(full_dur, 4), "last_decodable_frame_t_s": round(last_ft, 4), "last_decodable_frame_index": last_item[1], "vfr_detected": vfr_det, "vfr_note": "VFR review sheets do not replace CFR probe validation." if vfr_det else "", "color_warnings": sorted(cwarns)},
            "benchmark_video": ({"filename": benchmark_path.name, "sha256": bench_sha, "width": bench_sampler.width, "height": bench_sampler.height, "frame_count": bench_sampler.frame_count, "duration_s": round(bench_sampler.full_duration_s, 4), "last_decodable_frame_t_s": round(bench_sampler.last_t_s, 4), "pts_incomplete": bench_sampler.pts_incomplete, "non_monotonic_pts": bench_sampler.non_monotonic_pts, "short_benchmark_missing_slots": short_miss, "color_warnings": sorted(bench_sampler.color_warnings)} if (has_bm and bench_sampler and benchmark_path) else None),
            "interval_s": interval_f, "max_pairs_per_page": pairs_per_page, "sample_count": len(samples_meta),
            "actual_sample_timestamps_s": [float(sm["actual_t_s"]) for sm in samples_meta], "max_sample_gap_s": max_gd,
            "max_sample_gap_s_raw": max_gr, "coverage_complete": cov_ok, "coverage_issues": issues, "pages": pages_meta, "samples": samples_meta,
        }
        if spec_path is not None:
            manifest["causal_evidence_manifest"] = {
                "schema_version": "1.0",
                "final_mp4_sha256": final_sha,
                "assembly_spec_sha256": spec_sha,
                "storyboard_sha256": sb_sha,
                "voiceover_script": vo_script_txt,
                "causal_pages": causal_pages_meta,
                "required_causal_segments": required_causal_meta,
                "display_segments": display_seg_records,
            }
        mstage = staging_dir / "review_sheet_manifest.json"
        mstage.write_text(_dump_json(manifest) + "\n", encoding="utf-8")
        msha = _sha256_file(mstage)
        _cleanup()
        if bench_sampler:
            bench_sampler.close(); bench_sampler = None
        if final_container:
            final_container.close(); final_container = None
        _commit_staged_review_dir(staging_dir, out_res)
        ret_doc = {"ok": cov_ok, "status": "OK" if cov_ok else "INCOMPLETE_COVERAGE", "layout": manifest["layout"], "manual_review_required": True, "out_dir": str(out_res), "manifest_path": str(out_res / "review_sheet_manifest.json"), "manifest_sha256": msha, "page_count": len(pages_meta), "sample_count": len(samples_meta), "max_sample_gap_s": max_gd, "coverage_complete": cov_ok, "coverage_issues": issues, "vfr_detected": vfr_det}
        if spec_path is not None:
            ret_doc["causal_page_count"] = len(causal_pages_meta)
            ret_doc["required_causal_seg_ids"] = [x["seg_id"] for x in required_causal_meta]
            ret_doc["display_seg_ids"] = [x["seg_id"] for x in display_seg_records]
        return ret_doc, (0 if cov_ok else 1)
    except Exception as exc:
        msg = str(exc)
        code = msg.split(":", 1)[0].strip() if (":" in msg and msg.split(":", 1)[0].isupper()) else ("MISSING_DEPENDENCY" if isinstance(exc, ImportError) else ("OUTPUT_DIR_ERROR" if isinstance(exc, OSError) else "REVIEW_SHEET_ERROR"))
        return {"ok": False, "error_code": code, "message": msg}, 2
    finally:
        _cleanup()
        if bench_sampler:
            bench_sampler.close()
        if final_container:
            try:
                final_container.close()
            except Exception:
                pass
        if staging_dir and staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)


def _compare_rgb_images_f0(kf_im: Any, f0_im: Any, np_mod: Any, image_mod: Any, *, max_mad: float = 12.0, min_corr: float = 0.88, max_ar_diff: float = 0.04) -> dict[str, Any]:
    kw, kh = kf_im.size
    fw, fh = f0_im.size
    kar = kw / float(max(1, kh))
    far = fw / float(max(1, fh))
    ar_diff = abs(kar - far)
    aspect_match = ar_diff <= max_ar_diff
    ka = np_mod.asarray(kf_im.resize((96, 96), image_mod.Resampling.BILINEAR), dtype=np_mod.float32)
    fa = np_mod.asarray(f0_im.resize((96, 96), image_mod.Resampling.BILINEAR), dtype=np_mod.float32)
    rgb_mad = float(np_mod.mean(np_mod.abs(ka - fa)))
    la = 0.299 * ka[:, :, 0] + 0.587 * ka[:, :, 1] + 0.114 * ka[:, :, 2]
    lb = 0.299 * fa[:, :, 0] + 0.587 * fa[:, :, 1] + 0.114 * fa[:, :, 2]
    luma_mad = float(np_mod.mean(np_mod.abs(la - lb)))
    da, db = la - float(np_mod.mean(la)), lb - float(np_mod.mean(lb))
    denom = float(np_mod.sqrt(float(np_mod.sum(da * da)) * float(np_mod.sum(db * db))))
    luma_corr = float(np_mod.sum(da * db) / denom) if denom > 1e-6 else (1.0 if luma_mad < 1.0 else 0.0)
    reasons: list[str] = []
    if not aspect_match:
        reasons.append(f"aspect_ratio_mismatch({kar:.3f} vs {far:.3f})")
    if rgb_mad > max_mad:
        reasons.append(f"rgb_mad={rgb_mad:.2f}>{max_mad:.1f}")
    if luma_corr < min_corr:
        reasons.append(f"luma_corr={luma_corr:.3f}<{min_corr:.2f}")
    return {
        "aspect_match": aspect_match, "aspect_diff": round(ar_diff, 4),
        "rgb_mad": round(rgb_mad, 3), "luma_mad": round(luma_mad, 3), "luma_corr": round(luma_corr, 4),
        "thresholds": {"max_f0_mad": round(float(max_mad), 3), "min_f0_corr": round(float(min_corr), 3), "max_ar_diff": max_ar_diff},
        "pass": not reasons, "reason": "; ".join(reasons) if reasons else None,
    }


def triage_clip(clip_path: Path, out_png: Path, *, interval_s: float = 0.2, min_golden_s: float = 2.0, keyframe_path: Path | None = None, max_f0_mad: float = 12.0, min_f0_corr: float = 0.88, proof_mode: str | None = None, storyboard_path: Path | None = None, video_id: str | None = None) -> tuple[dict[str, Any], int]:
    """Stream-inspect a raw clip at ~5-FPS, flag head/mid/tail jumps, static stalls, or F0-vs-keyframe mismatch, and render a triage sheet."""
    if not _is_num(interval_s) or not (0.0 < float(interval_s) <= 1.0):
        return {"ok": False, "error_code": "INVALID_INTERVAL", "message": f"interval_s must be in (0, 1.0], got {interval_s!r}."}, 2
    if not clip_path.is_file():
        return {"ok": False, "error_code": "FILE_NOT_FOUND", "message": f"Clip not found: {clip_path}"}, 2
    if keyframe_path is not None and not keyframe_path.is_file():
        return {"ok": False, "error_code": "FILE_NOT_FOUND", "message": f"Keyframe not found: {keyframe_path}"}, 2
    if storyboard_path is not None and not storyboard_path.is_file():
        return {"ok": False, "error_code": "FILE_NOT_FOUND", "message": f"Storyboard not found: {storyboard_path}"}, 2
    if proof_mode is not None and proof_mode not in VALID_PROOF_MODES:
        return {"ok": False, "error_code": "INVALID_PROOF_MODE", "message": f"proof_mode must be in {sorted(VALID_PROOF_MODES)}, got {proof_mode!r}."}, 2
    if missing := [m for m in ("av", "numpy", "PIL") if not _has_mod(m)]:
        return {"ok": False, "error_code": "MISSING_DEPENDENCY", "message": f"clip-triage requires {missing}."}, 2

    import av  # type: ignore
    import numpy as np  # type: ignore
    from PIL import Image, ImageDraw, ImageOps  # type: ignore

    interval_f = float(interval_s)
    cwarns: set[str] = set()
    mads, fts, tiles, s_idx = [], [], [], set()
    luma_by_idx: dict[int, Any] = {}
    prev_s = first_s = mid_s = last_s = last_fr = last_meta = None
    kf_tile: Any = None
    kf_match: dict[str, Any] | None = None
    contract_meta: dict[str, Any] | None = None
    eff_pm = proof_mode
    if storyboard_path is not None:
        sb_obj = load_json_strict(storyboard_path.read_text(encoding="utf-8"))
        if isinstance(sb_obj, dict):
            v_list = [v for v in (sb_obj.get("videos") or []) if isinstance(v, dict)]
            tgt_v = None
            if video_id:
                tgt_v = next((v for v in v_list if str(v.get("id") or "").strip() == video_id.strip()), None)
            if tgt_v is None:
                cstem = clip_path.stem.lower()
                tgt_v = next((v for v in v_list if str(v.get("id") or "").strip().lower() == cstem), None)
            if tgt_v is not None:
                if eff_pm is None and tgt_v.get("proof_mode") in VALID_PROOF_MODES:
                    eff_pm = str(tgt_v["proof_mode"])
                contract_meta = {
                    "video_id": str(tgt_v.get("id") or ""),
                    "proof_mode": eff_pm or tgt_v.get("proof_mode"),
                    "action": str(tgt_v.get("action") or ""),
                    "state_delta": str(tgt_v.get("state_delta") or ""),
                    "invariants": list(tgt_v.get("invariants") or []),
                }

    def _fast_luma_small(av_f: Any) -> Any:
        try:
            p0, hf, wf = av_f.planes[0], int(av_f.height), int(av_f.width)
            ls = int(p0.line_size)
            if hf > 0 and wf > 0 and ls >= wf and av_f.format.name.startswith(("yuv", "nv", "gray")):
                raw = np.frombuffer(p0, dtype=np.uint8)
                if raw.size >= hf * ls:
                    return raw[: hf * ls].reshape(hf, ls)[:hf, :wf][:: max(1, hf // 96), :: max(1, wf // 96)].astype(np.float32)
        except Exception:
            pass
        g = av_f.to_ndarray(format="gray")
        return g[:: max(1, g.shape[0] // 96), :: max(1, g.shape[1] // 96)].astype(np.float32)

    try:
        with av.open(str(clip_path)) as c:
            vstreams = [s for s in c.streams if s.type == "video"]
            if not vstreams:
                return {"ok": False, "error_code": "NO_VIDEO_STREAM", "message": f"No video stream in {clip_path}"}, 2
            vs = vstreams[0]
            rate = vs.average_rate or vs.guessed_rate
            fps = float(rate) if (rate and float(rate) > 0) else 24.0
            est_tot = int(vs.frames or 0)
            mid_tgt = est_tot // 2 if est_tot >= 4 else 24
            tb = Fraction(vs.time_base) if vs.time_base else Fraction(1, int(round(fps)))
            base_pts, next_t, fidx = None, 0.0, 0
            for fr in c.decode(video=0):
                if fr.pts is not None:
                    rf = Fraction(int(fr.pts)) * tb
                    base_pts = base_pts if base_pts is not None else rf
                    t_s = float(rf - base_pts)
                else:
                    t_s = fidx / fps
                sm = _fast_luma_small(fr)
                cmad = float(np.mean(np.abs(sm - prev_s))) if prev_s is not None else 0.0
                if first_s is None:
                    first_s = sm
                if fidx == mid_tgt:
                    mid_s = sm
                prev_s = last_s = sm
                mads.append(cmad); fts.append(t_s)
                if ((fidx == 0) or (t_s >= next_t - 1e-6)) and len(tiles) < 60:
                    tiles.append((fidx, t_s, cmad, _frame_to_review_tile(fr, vs, np, Image, cwarns)))
                    s_idx.add(fidx)
                    luma_by_idx[fidx] = sm
                    while next_t <= t_s + 1e-6:
                        next_t += interval_f
                last_fr, last_meta = fr, (fidx, t_s, cmad)
                fidx += 1
            if fidx >= 2 and last_meta and last_fr and last_meta[0] not in s_idx and len(tiles) < 64:
                tiles.append((last_meta[0], last_meta[1], last_meta[2], _frame_to_review_tile(last_fr, vs, np, Image, cwarns)))
                luma_by_idx[last_meta[0]] = last_s
        if fidx < 2:
            for _, _, _, im in tiles:
                im.close()
            return {"ok": False, "error_code": "TOO_FEW_FRAMES", "message": f"Clip has only {fidx} frame(s)."}, 2

        if keyframe_path is not None and tiles:
            with Image.open(keyframe_path) as raw_kf:
                kf_tile = ImageOps.exif_transpose(raw_kf).convert("RGB")
            kf_match = _compare_rgb_images_f0(kf_tile, tiles[0][3], np, Image, max_mad=float(max_f0_mad), min_corr=float(min_f0_corr))
            kf_match["keyframe"] = str(keyframe_path)

        nz = mads[1:]
        med_m = sorted(nz)[len(nz) // 2] if nz else 0.0
        mean_m = (sum(nz) / float(len(nz))) if nz else 0.0
        frz_r = (sum(1 for v in nz if v < 0.15) / float(len(nz))) if nz else 1.0
        stat_r = (sum(1 for v in nz if v < 0.25) / float(len(nz))) if nz else 1.0
        dcands = [float(np.mean(np.abs(b - a))) for a, b in ((first_s, last_s), (first_s, mid_s), (mid_s, last_s)) if a is not None and b is not None]
        cum_disp = max(dcands) if dcands else 0.0
        j_thr = max(12.0, 4.0 * max(med_m, 1.0))
        j_frames = [i for i in range(1, fidx) if mads[i] >= j_thr]
        anoms = [{"frame_index": i, "t_s": round(fts[i], 3), "kind": "jump_spike", "mad": round(mads[i], 2)} for i in j_frames]
        if kf_match is not None and not kf_match["pass"]:
            anoms.insert(0, {"frame_index": 0, "t_s": 0.0, "kind": "keyframe_f0_mismatch", "rgb_mad": kf_match["rgb_mad"], "luma_corr": kf_match["luma_corr"], "reason": kf_match["reason"]})

        hg, tg = min(fidx // 4, max(2, int(round(0.5 * fps)))), min(fidx // 3, max(2, int(round(0.8 * fps))))
        sf, ef = 0, fidx - 1
        while sf < hg and sf + 1 < fidx and mads[sf + 1] < 0.08:
            sf += 1
        for jf in j_frames:
            if jf <= hg:
                sf = max(sf, jf + 1)
        while ef > max(sf + 1, fidx - 1 - tg) and mads[ef] < 0.08:
            ef -= 1
        for jf in j_frames:
            if jf >= fidx - tg:
                ef = min(ef, jf - 1)
        if mj := [jf for jf in j_frames if sf < jf < ef]:
            cuts = [sf] + mj + [ef + 1]
            sf, ef = max(((cuts[i] + (1 if i > 0 else 0), cuts[i + 1] - 1) for i in range(len(cuts) - 1)), key=lambda ab: ab[1] - ab[0])
        if ef <= sf:
            sf, ef = 0, fidx - 1
        ts_f, te_f, gf = max(0, sf), max(0, (fidx - 1) - ef), max(1, ef - sf + 1)
        gdur, tdur = gf / fps, fidx / fps
        frozen = (frz_r > 0.65 and cum_disp < 2.5) or (mean_m < 0.12 and cum_disp < 1.5)
        mcls = "FROZEN" if frozen else ("SUBTLE_STEADY" if mean_m < 0.9 else "DYNAMIC")
        kf_fail = bool(kf_match is not None and not kf_match["pass"])
        verdict = "RETAKE_OR_DROP" if (frozen or kf_fail or gdur < float(min_golden_s)) else ("TRIM_RECOMMENDED" if (ts_f or te_f or anoms) else "CLEAN")
        f1_info: dict[str, Any] | None = None
        if eff_pm == "causal" and len(luma_by_idx) >= 2:
            g_keys = sorted(k for k in luma_by_idx if sf <= k <= ef) or sorted(luma_by_idx.keys())
            f1_info = _detect_f1_affine_static_pan_zoom(luma_by_idx[g_keys[0]], luma_by_idx[g_keys[-1]], np)
            if f1_info["suspected"]:
                anoms.append({"frame_index": sf, "t_s": round(fts[sf], 3), "kind": "static_pan_zoom_suspected", "affine_residual_mad": f1_info["affine_residual_mad"], "contact_p95_residual": f1_info["contact_p95_residual"]})

        out_png.parent.mkdir(parents=True, exist_ok=True)
        cols, tw_s = 5, min(216, tiles[0][3].size[0])
        th_s = max(1, int(round(tiles[0][3].size[1] * (tw_s / float(max(1, tiles[0][3].size[0]))))))
        pad, hh, lh = 8, (50 if eff_pm == "causal" else 28), 22
        causal_band_h = 0
        tw_c, th_c = 180, max(16, int(round(tiles[0][3].size[1] * (180.0 / float(max(1, tiles[0][3].size[0]))))))
        if eff_pm == "causal" and tiles:
            causal_band_h = th_c + lh + pad
        total_cells = len(tiles) + (1 if kf_tile is not None else 0)
        canvas_w = max(pad + cols * (tw_s + pad), (pad + 6 * (tw_c + pad)) if eff_pm == "causal" else 0)
        canvas = Image.new("RGB", (canvas_w, hh + causal_band_h + pad + max(1, math.ceil(total_cells / cols)) * (th_s + lh + pad)), (18, 20, 24))
        draw = ImageDraw.Draw(canvas)
        draw.text((pad, 6), f"CLIP-TRIAGE {clip_path.name} | {fidx}f @ {fps:.1f}fps ({tdur:.2f}s) | {verdict} | trim=[{ts_f}, {te_f}] -> {gdur:.2f}s"[:120], fill=(235, 240, 245))
        if eff_pm == "causal":
            f1_tag = " [F1 STATIC PAN/ZOOM SUSPECTED!]" if (f1_info and f1_info["suspected"]) else ""
            c_hdr = f"CAUSAL (CAPTION-FREE){f1_tag} | delta: {(contract_meta or {}).get('state_delta', '')} | action: {(contract_meta or {}).get('action', '')}"
            draw.text((pad, 26), c_hdr[:135], fill=(255, 110, 90) if f1_tag else (120, 220, 170))
            g_tiles = [t for t in tiles if sf <= t[0] <= ef] or tiles
            tri_t = [g_tiles[0], g_tiles[len(g_tiles) // 2], g_tiles[-1]]
            cbox = _active_region_crop_box([t[3] for t in tri_t], np)
            c_items = [
                (f"START {tri_t[0][1]:.2f}s", tri_t[0][3]),
                (f"MID {tri_t[1][1]:.2f}s", tri_t[1][3]),
                (f"END {tri_t[2][1]:.2f}s", tri_t[2][3]),
                (f"2x START {tri_t[0][1]:.2f}s", tri_t[0][3].crop(cbox)),
                (f"2x MID {tri_t[1][1]:.2f}s", tri_t[1][3].crop(cbox)),
                (f"2x END {tri_t[2][1]:.2f}s", tri_t[2][3].crop(cbox)),
            ]
            for ci_c, (clbl, cim) in enumerate(c_items):
                x0 = pad + ci_c * (tw_c + pad)
                y0 = hh + pad
                rz = cim.resize((tw_c, th_c), Image.Resampling.BILINEAR)
                canvas.paste(rz, (x0, y0)); rz.close()
                if ci_c >= 3:
                    cim.close()
                ccol = (70, 195, 130) if ci_c < 3 else (235, 175, 65)
                draw.rectangle([x0, y0, x0 + tw_c - 1, y0 + th_c - 1], outline=ccol, width=2)
                draw.text((x0 + 2, y0 + th_c + 3), clbl[:26], fill=ccol)
        jset = set(j_frames)
        cell_offset = 0
        grid_top = hh + causal_band_h + pad
        if kf_tile is not None and kf_match is not None:
            rz_kf = kf_tile.resize((tw_s, th_s), Image.Resampling.BILINEAR)
            canvas.paste(rz_kf, (pad, grid_top)); rz_kf.close(); kf_tile.close(); kf_tile = None
            kcol = (60, 190, 110) if kf_match["pass"] else (230, 60, 60)
            ktag = "OK" if kf_match["pass"] else "MISMATCH!"
            draw.rectangle([pad, grid_top, pad + tw_s - 1, grid_top + th_s - 1], outline=kcol, width=2)
            draw.text((pad + 2, grid_top + th_s + 3), f"KF REF mad={kf_match['rgb_mad']:.1f} {ktag}"[:32], fill=kcol)
            cell_offset = 1
        for ti, (fi, st_s, smad, im) in enumerate(tiles):
            ri, ci = divmod(ti + cell_offset, cols)
            x0, y0 = pad + ci * (tw_s + pad), grid_top + ri * (th_s + lh + pad)
            rz = im.resize((tw_s, th_s), Image.Resampling.BILINEAR)
            canvas.paste(rz, (x0, y0)); rz.close(); im.close()
            bcol, tag = ((230, 60, 60), " JUMP!") if (fi in jset or smad >= j_thr) else (((210, 145, 45), " TRIM") if not (sf <= fi <= ef) else ((60, 190, 110), ""))
            draw.rectangle([x0, y0, x0 + tw_s - 1, y0 + th_s - 1], outline=bcol, width=2)
            draw.text((x0 + 2, y0 + th_s + 3), f"F{fi:03d} {st_s:.2f}s m={smad:.1f}{tag}", fill=bcol)
        tmp = out_png.with_name(f".{out_png.name}.tmp.{os.getpid()}.{uuid.uuid4().hex[:8]}.png")
        try:
            canvas.save(str(tmp), format="PNG")
            os.replace(str(tmp), str(out_png))
        finally:
            canvas.close()
            if tmp.exists():
                try:
                    tmp.unlink()
                except OSError:
                    pass
        out_doc: dict[str, Any] = {"ok": True, "clip": str(clip_path), "fps": round(fps, 3), "total_frames": fidx, "duration_s": round(tdur, 3), "mean_mad": round(mean_m, 3), "median_mad": round(med_m, 3), "frozen_ratio": round(frz_r, 4), "static_ratio": round(stat_r, 4), "cumulative_displacement_mad": round(cum_disp, 3), "motion_class": mcls, "anomalies": anoms[:20], "suggested_trim": {"start_frame": sf, "end_frame": ef, "trim_start_frames": ts_f, "trim_end_frames": te_f, "golden_frames": gf, "golden_duration_s": round(gdur, 3)}, "verdict": verdict, "triage_sheet_path": str(out_png), "triage_sheet_sha256": _sha256_file(out_png), "color_warnings": sorted(cwarns)}
        if kf_match is not None:
            out_doc["keyframe_match"] = kf_match
        if eff_pm is not None:
            out_doc["proof_mode"] = eff_pm
            out_doc["clip_sha256"] = _sha256_file(clip_path)
            out_doc["candidate_golden_window"] = {"in_s": round(fts[sf], 3), "end_s": round(fts[ef], 3), "dur_s": round(gdur, 3)}
        if contract_meta is not None:
            out_doc["contract"] = contract_meta
        if f1_info is not None:
            out_doc["f1_static_pan_zoom"] = f1_info
            out_doc["visual_physics_review_required"] = True
        return out_doc, 0
    except Exception as exc:
        if kf_tile is not None:
            try:
                kf_tile.close()
            except Exception:
                pass
        for _, _, _, im in tiles:
            try:
                im.close()
            except Exception:
                pass
        return {"ok": False, "error_code": "TRIAGE_ERROR", "message": str(exc)}, 2


_KF_ASPECT_MAP: dict[str, float] = {"9:16": 9.0 / 16.0, "16:9": 16.0 / 9.0, "3:4": 3.0 / 4.0, "4:5": 4.0 / 5.0, "1:1": 1.0}
_KF_IMG_EXTS: frozenset[str] = frozenset({".png", ".jpg", ".jpeg", ".webp"})
_KF_SKIP_TOKENS: tuple[str, ...] = ("_strip", "_triage", "contact_sheet", "qa_grid", "review_page_", "keyframe_family")


def preflight_keyframes(target: Path, *, sku_ref: Path | None = None, expected_aspect: str = "9:16", min_short_edge: int = 540, strip_out: Path | None = None) -> tuple[dict[str, Any], int]:
    """Deterministic $0 pre-I2V cleanliness & cross-shot consistency gate for candidate keyframes."""
    if expected_aspect not in _KF_ASPECT_MAP:
        return {"ok": False, "errors": [{"code": "INVALID_ASPECT", "message": f"Unsupported aspect {expected_aspect!r}"}]}, 2
    tp = Path(target)
    paths = [tp] if tp.is_file() else ([c for c in sorted(tp.iterdir(), key=lambda p: p.name.lower()) if c.is_file() and c.suffix.lower() in _KF_IMG_EXTS and not any(t in c.stem.lower() for t in _KF_SKIP_TOKENS)] if tp.is_dir() else [])
    if not paths:
        return {"ok": False, "errors": [{"code": "KEYFRAME_NOT_FOUND", "message": f"No keyframe images found at {target}"}]}, 2
    try:
        import numpy as np
        from PIL import Image, ImageDraw, ImageOps
    except ImportError as exc:
        return {"ok": False, "errors": [{"code": "MISSING_VISION_DEPS", "message": str(exc)}]}, 2

    exp_r = _KF_ASPECT_MAP[expected_aspect]
    all_errs, all_warns, rows, thumbs, tiles, opened = [], [], [], [], [], []
    try:
        if sku_ref and Path(sku_ref).is_file():
            rim = ImageOps.exif_transpose(Image.open(sku_ref)).convert("RGB")
            opened.append(rim); tiles.append((f"SKU_REF: {Path(sku_ref).name}", rim, True))
        for idx, p in enumerate(paths):
            shot, sha = f"K{idx + 1:02d}", _sha256_file(p)
            im = ImageOps.exif_transpose(Image.open(p)).convert("RGB")
            opened.append(im)
            arr = np.asarray(im, dtype=np.float32)
            h, w = int(arr.shape[0]), int(arr.shape[1])
            errs, warns = [], []
            if min(w, h) < min_short_edge:
                errs.append({"code": "KEYFRAME_LOW_RES", "file": p.name, "message": f"{w}x{h} < {min_short_edge}px"})
            if abs((w / max(h, 1)) - exp_r) / max(exp_r, 1e-6) > 0.06:
                errs.append({"code": "KEYFRAME_ASPECT_MISMATCH", "file": p.name, "message": f"aspect={w / max(h, 1):.4f} vs {exp_r:.4f}"})
            luma = 0.2126 * arr[:, :, 0] + 0.7152 * arr[:, :, 1] + 0.0722 * arr[:, :, 2]
            bh, bw, bh9, bw9 = max(4, int(round(h * 0.07))), max(4, int(round(w * 0.07))), max(6, int(round(h * 0.09))), max(6, int(round(w * 0.09)))
            inner = luma[bh : max(bh + 1, h - bh), bw : max(bw + 1, w - bw)]
            _blk = lambda b: float(np.mean(b)) < 12.0 and float(np.std(b)) < 8.0
            if (float(np.mean(inner)) if inner.size else float(np.mean(luma))) > 25.0 and ((_blk(luma[:bh, :]) and _blk(luma[h - bh :, :])) or (_blk(luma[:, :bw]) and _blk(luma[:, w - bw :])) or any(_blk(b) for b in (luma[:bh9, :], luma[h - bh9 :, :], luma[:, :bw9], luma[:, w - bw9 :]))):
                errs.append({"code": "KEYFRAME_LETTERBOX_OR_PILLARBOX", "file": p.name, "message": "Solid black border bar detected"})
            wbh, wbw = max(4, int(round(h * 0.08))), max(4, int(round(w * 0.08)))
            pm = np.zeros((h, w), dtype=bool); pm[:wbh, :] = pm[h - wbh :, :] = pm[:, :wbw] = pm[:, w - wbw :] = True
            prgb = arr[pm]
            wbr, wbs = float(np.mean((prgb[:, 0] >= 242.0) & (prgb[:, 1] >= 242.0) & (prgb[:, 2] >= 242.0))), float(np.std(luma[pm]))
            fw = float(np.mean((arr[:, :, 0] >= 242.0) & (arr[:, :, 1] >= 242.0) & (arr[:, :, 2] >= 242.0)))
            ch, cw = max(4, int(round(h * 0.06))), max(4, int(round(w * 0.06)))
            c_wh = all(float(np.mean((c[:, :, 0] >= 245.0) & (c[:, :, 1] >= 245.0) & (c[:, :, 2] >= 245.0))) >= 0.90 and float(np.std(c)) <= 8.0 for c in (arr[:ch, :cw], arr[:ch, w - cw :], arr[h - ch :, :cw], arr[h - ch :, w - cw :]))
            if (wbr >= 0.65 and wbs <= 14.0) or (c_wh and fw >= 0.45):
                errs.append({"code": "WHITE_BG_CUTOUT_DETECTED", "file": p.name, "message": f"white_border={wbr:.2f}, std={wbs:.1f}"})

            gx, gy = np.abs(np.diff(luma, axis=1)), np.abs(np.diff(luma, axis=0))
            gh, gw = min(gx.shape[0], gy.shape[0]), min(gx.shape[1], gy.shape[1])
            gmag, bdh = gx[:gh, :gw] + gy[:gh, :gw], max(8, int(round(gh * 0.16)))
            ui_hit = False
            min_bh, max_bh = max(4, int(round(h * 0.04))), max(6, int(round(h * 0.14)))
            for srows in (luma[: min(h, max_bh + 4), :], luma[max(0, h - max_bh - 4) :, :][::-1]):
                nr = int(srows.shape[0])
                if nr >= min_bh + 2:
                    rstds, rmeans = np.std(srows, axis=1), np.mean(srows, axis=1)
                    bm = float(rmeans[0])
                    if 12.0 <= bm <= 242.0:
                        run = 0
                        while run < min(max_bh, nr - 2) and float(rstds[run]) < 9.0 and abs(float(rmeans[run]) - bm) <= 10.0:
                            run += 1
                        if run >= min_bh and run + 1 < nr and abs(float(rmeans[run - 1]) - float(np.mean(srows[run : min(nr, run + 3), :]))) >= 22.0:
                            ui_hit = True
            if not ui_hit and any(float(np.mean(bg >= 70.0)) >= 0.10 and float(np.mean(bg <= 2.0)) >= 0.55 for bg in (gmag[:bdh, :], gmag[gh - bdh :, :])):
                ui_hit = True
            if ui_hit:
                errs.append({"code": "DIRTY_SPEC_OR_UI_OVERLAY", "file": p.name, "message": "Spec-sheet or UI bar overlay detected"})
            top_e = float(np.mean(gx[: max(4, int(round(h * 0.08))), :]))
            mid_e = float(np.mean(gx[int(round(h * 0.2)) : max(int(round(h * 0.2)) + 4, int(round(h * 0.8))), :]))
            if top_e > max(mid_e * 1.45, 18.0):
                warns.append({"code": "HEADROOM_CROWDED_RISK", "file": p.name, "message": f"top_edge={top_e:.1f} vs mid={mid_e:.1f}"})
            mm = (luma >= 20.0) & (luma <= 235.0)
            mrgb = arr[mm] if int(np.sum(mm)) >= 64 else arr.reshape(-1, 3)
            gm = max(float(np.mean(mrgb[:, 1])), 1.0)
            rg, bg_r = float(np.mean(mrgb[:, 0])) / gm, float(np.mean(mrgb[:, 2])) / gm
            thumbs.append(np.asarray(im.resize((96, 96), Image.Resampling.BILINEAR), dtype=np.float32))
            all_errs.extend(errs); all_warns.extend(warns)
            ok_i = not errs
            rows.append({"shot": shot, "filename": p.name, "path": str(p), "first_frame_sha256": sha, "width": w, "height": h, "wb_rg": round(rg, 4), "wb_bg": round(bg_r, 4), "ok": ok_i, "errors": errs, "warnings": warns})
            tiles.append((f"{shot} {'PASS' if ok_i else 'FAIL'} {p.name}", im, ok_i))
        for i in range(1, len(thumbs)):
            mad = float(np.mean(np.abs(thumbs[i] - thumbs[i - 1])))
            if rows[i]["first_frame_sha256"] == rows[i - 1]["first_frame_sha256"] or mad < 4.5:
                de = {"code": "DUPLICATE_CONSECUTIVE_KEYFRAME", "files": [rows[i - 1]["filename"], rows[i]["filename"]], "message": f"mad={mad:.2f}"}
                all_errs.append(de); rows[i]["errors"].append(de); rows[i]["ok"] = False
        if len(rows) >= 2:
            arg, abg = float(rows[0]["wb_rg"]), float(rows[0]["wb_bg"])
            for r in rows[1:]:
                if abs(float(r["wb_rg"]) - arg) > 0.22 or abs(float(r["wb_bg"]) - abg) > 0.22:
                    ww = {"code": "CROSS_SHOT_WB_DRIFT", "file": r["filename"], "message": "White-balance drift from K01"}
                    all_warns.append(ww); r["warnings"].append(ww)
        strip_p: str | None = None
        if strip_out is not None and tiles:
            th_s, hh, gap = 480, 34, 6
            rs = [(lbl, im.resize((max(80, int(round(im.size[0] * th_s / max(im.size[1], 1)))), th_s), Image.Resampling.LANCZOS), ok_f) for lbl, im, ok_f in tiles]
            canvas = Image.new("RGB", (sum(im.size[0] for _, im, _ in rs) + gap * (len(rs) + 1), th_s + hh + gap * 2), (24, 24, 28))
            draw, x = ImageDraw.Draw(canvas), gap
            for lbl, im, ok_f in rs:
                col = (46, 94, 158) if lbl.startswith("SKU_REF") else ((42, 118, 62) if ok_f else (175, 42, 42))
                draw.rectangle([x, gap, x + im.size[0] - 1, gap + hh - 1], fill=col)
                draw.text((x + 6, gap + 10), lbl[:36], fill=(255, 255, 255))
                canvas.paste(im, (x, gap + hh))
                x += im.size[0] + gap
            op = Path(strip_out); op.parent.mkdir(parents=True, exist_ok=True)
            tp_s = op.with_suffix(op.suffix + ".tmp")
            canvas.save(tp_s, format="PNG")
            os.replace(tp_s, op)
            strip_p = str(op)
    finally:
        for im in opened:
            try:
                im.close()
            except Exception:
                pass
    ok_all = not all_errs
    return {"ok": ok_all, "expected_aspect": expected_aspect, "checked_count": len(rows), "passed_count": sum(1 for r in rows if r["ok"]), "failed_count": sum(1 for r in rows if not r["ok"]), "errors": all_errs, "warnings": all_warns, "keyframes": rows, "strip_path": strip_p}, (0 if ok_all else 1)


def _pacing_fit_size(src_w: int, src_h: int, max_w: int, max_h: int) -> tuple[int, int]:
    sw, sh = max(1, int(src_w)), max(1, int(src_h))
    scale = min(float(max_w) / sw, float(max_h) / sh)
    return max(2, int(round(sw * scale))), max(2, int(round(sh * scale)))


def _decode_pacing_frames_pyav(video_path: Path, np_mod: Any, *, max_w: int = 160, max_h: int = 284) -> list[tuple[float, Any]]:
    import av  # type: ignore
    frames: list[tuple[float, Any]] = []
    with av.open(str(video_path)) as c:
        vstreams = [s for s in c.streams if s.type == "video"]
        if not vstreams:
            raise ValueError(f"No video stream in {video_path}")
        vs = vstreams[0]
        rate = vs.average_rate or vs.guessed_rate
        fps = float(rate) if (rate and float(rate) > 0) else 24.0
        sar = vs.sample_aspect_ratio or Fraction(1, 1)
        rot = _extract_stream_rotation(vs)
        for idx, fr in enumerate(c.decode(video=0)):
            t = float(fr.time) if fr.time is not None else (idx / fps)
            cur_rot = getattr(fr, "rotation", 0) or rot
            q = (int(cur_rot) // 90) % 4 if int(cur_rot) % 90 == 0 else 0
            bw, bh = (max_h, max_w) if q % 2 else (max_w, max_h)
            fw, fh = _pacing_fit_size(fr.width * sar.numerator, fr.height * sar.denominator, bw, bh)
            arr = fr.reformat(width=fw, height=fh, format="rgb24").to_ndarray()
            if q:
                arr = np_mod.ascontiguousarray(np_mod.rot90(arr, q))
            frames.append((t, arr))
    return frames


def _decode_pacing_frames_ffmpeg(video_path: Path, np_mod: Any, ffmpeg_bin: str, ffprobe_bin: str, *, max_w: int = 160, max_h: int = 284) -> list[tuple[float, Any]]:
    pinfo = subprocess.run([ffprobe_bin, "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate,avg_frame_rate", "-of", "json", str(video_path)], capture_output=True, text=True, timeout=30)
    if pinfo.returncode != 0:
        raise ValueError(f"ffprobe failed on {video_path}")
    streams = (json.loads(pinfo.stdout).get("streams") or [])
    if not streams:
        raise ValueError(f"No video stream in {video_path}")
    st = streams[0]
    sw, sh = int(st.get("width") or max_w), int(st.get("height") or max_h)
    r_raw = st.get("avg_frame_rate") or st.get("r_frame_rate") or "24/1"
    try:
        fps = float(Fraction(str(r_raw)))
        if fps <= 0:
            fps = 24.0
    except Exception:
        fps = 24.0
    fw, fh = _pacing_fit_size(sw, sh, max_w, max_h)
    proc = subprocess.run([ffmpeg_bin, "-v", "error", "-i", str(video_path), "-vf", f"scale={fw}:{fh}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True, timeout=120)
    if proc.returncode != 0:
        raise ValueError(f"ffmpeg decode failed on {video_path}")
    fbytes = fw * fh * 3
    n = len(proc.stdout) // fbytes
    buf = np_mod.frombuffer(proc.stdout[: n * fbytes], dtype=np_mod.uint8).reshape(n, fh, fw, 3)
    return [(i / fps, buf[i]) for i in range(n)]


def _detect_pacing_cuts(frames: list[tuple[float, Any]], np_mod: Any, *, mad_thresh: float = 22.0, min_gap_sec: float = 0.25) -> list[int]:
    cuts = [0]
    prev_small = None
    for i, (t, arr) in enumerate(frames):
        small = arr[::6, ::6, :].astype(np_mod.float32)
        if prev_small is not None and float(np_mod.mean(np_mod.abs(small - prev_small))) > mad_thresh and (float(t) - float(frames[cuts[-1]][0])) >= min_gap_sec:
            cuts.append(i)
        prev_small = small
    return cuts


def probe_video_pacing(cand_path: Path, *, benchmark_path: Path | None = None, motion_profile: str = "standard", benchmark_single_take: bool = False, min_enforcement_dur_sec: float = 4.5) -> tuple[dict[str, Any], int]:
    """Deterministic physical cut-density, shot-drag, slow-motion, and opening-hook pacing probe."""
    if not cand_path.is_file():
        return {"ok": False, "error_code": "CANDIDATE_VIDEO_MISSING", "hard_failures": [f"CANDIDATE_VIDEO_MISSING: {cand_path}"], "alerts": []}, 2
    if benchmark_path is not None and not benchmark_path.is_file():
        return {"ok": False, "error_code": "BENCHMARK_VIDEO_MISSING", "hard_failures": [f"BENCHMARK_VIDEO_MISSING: {benchmark_path}"], "alerts": []}, 2
    if not _has_mod("numpy"):
        return {"ok": False, "error_code": "MISSING_DEPENDENCY", "hard_failures": ["MISSING_DEPENDENCY: numpy required for probe-pacing"], "alerts": []}, 2
    has_pyav = _has_mod("av")
    ff_bin, fp_bin = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not has_pyav and not (ff_bin and fp_bin):
        return {"ok": False, "error_code": "MISSING_DEPENDENCY", "hard_failures": ["MISSING_DEPENDENCY: PyAV or ffmpeg+ffprobe required for probe-pacing"], "alerts": []}, 2

    import numpy as np  # type: ignore

    def _decode(p: Path) -> list[tuple[float, Any]]:
        return _decode_pacing_frames_pyav(p, np) if has_pyav else _decode_pacing_frames_ffmpeg(p, np, ff_bin or "", fp_bin or "")

    def _shot_durs(seq: list[tuple[float, Any]], idxs: list[int], tdur: float) -> list[float]:
        if not seq:
            return []
        t0 = float(seq[0][0])
        bnds = [float(seq[i][0]) - t0 for i in idxs] + [max(tdur, 0.0)]
        durs = [round(max(0.0, bnds[i + 1] - bnds[i]), 3) for i in range(len(bnds) - 1) if bnds[i + 1] > bnds[i]]
        return durs or ([round(tdur, 3)] if tdur > 0.0 else [])

    def _med_mot(imgs: list[Any]) -> float:
        if len(imgs) < 2:
            return 0.0
        st = max(1, min(imgs[0].shape[:2]) // 48)
        return round(float(np.median([float(np.mean(np.abs(imgs[i][::st, ::st].astype(np.float32) - imgs[i - 1][::st, ::st].astype(np.float32)))) for i in range(1, len(imgs))])), 3)

    try:
        cf = _decode(cand_path)
        of = _decode(benchmark_path) if benchmark_path is not None else None
    except Exception as exc:
        return {"ok": False, "error_code": "PACING_DECODE_ERROR", "hard_failures": [f"PACING_DECODE_ERROR: {exc}"], "alerts": []}, 2
    if len(cf) < 2:
        return {"ok": False, "error_code": "TOO_FEW_FRAMES", "hard_failures": [f"TOO_FEW_FRAMES: candidate has {len(cf)} frame(s)"], "alerts": []}, 2

    cand_cuts = _detect_pacing_cuts(cf, np)
    cand_n = max(1, len(cand_cuts))
    cand_dur = round(float(cf[-1][0] - cf[0][0]), 3)
    cand_sd = _shot_durs(cf, cand_cuts, cand_dur)
    cand_cut_times = [round(float(cf[i][0] - cf[0][0]), 3) for i in cand_cuts if i > 0]
    cand_max_s = max(cand_sd) if cand_sd else cand_dur
    cand_avg_s = round(sum(cand_sd) / len(cand_sd), 3) if cand_sd else cand_dur
    cand_mot = _med_mot([a for _, a in cf])
    f3_cand = _med_mot([a for t, a in cf if (t - float(cf[0][0])) <= 3.0])

    prof = str(motion_profile or "standard").strip().lower()
    non_std = prof in ("screen_rec", "screen_recording", "stop_motion_replica")
    alerts: list[dict[str, Any]] = []
    hard_failures: list[str] = []

    if of is not None and len(of) >= 2:
        orig_cuts = _detect_pacing_cuts(of, np)
        orig_n = max(1, len(orig_cuts))
        orig_dur = round(float(of[-1][0] - of[0][0]), 3)
        orig_sd = _shot_durs(of, orig_cuts, orig_dur)
        orig_cut_times = [round(float(of[i][0] - of[0][0]), 3) for i in orig_cuts if i > 0]
        orig_max_s = max(orig_sd) if orig_sd else orig_dur
        orig_mot = _med_mot([a for _, a in of])
        f3_orig = _med_mot([a for t, a in of if (t - float(of[0][0])) <= 3.0])
        cut_cov = round(cand_n / float(orig_n), 3)
        enforce = bool((not non_std) and max(cand_dur, orig_dur) >= float(min_enforcement_dur_sec))
        orig_single = bool(benchmark_single_take or (orig_n <= 2 and orig_max_s > 3.5))

        def _emit(code: str, detail: str) -> None:
            sev = "P0_HARD_FAIL" if enforce else "P0_CANDIDATE"
            alerts.append({"alert_id": code, "code": code, "severity": sev, "message": detail})
            if enforce:
                hard_failures.append(f"{code}: {detail}")

        req_cuts = min(5, max(4, int(round(orig_n * 0.65)))) if orig_n >= 4 else 3
        if (not benchmark_single_take) and ((orig_n >= 4 and cand_n < req_cuts) or (cand_dur >= 4.5 and orig_n >= 3 and cand_n <= 2)):
            _emit("PACING_TOO_STATIC", f"Benchmark has ~{orig_n} shots but candidate has {cand_n} (coverage={cut_cov:.0%}, required>={req_cuts})")
        slow_th = min(6.0, orig_mot * 0.55)
        if orig_mot >= 2.2 and cand_mot < slow_th:
            _emit("SLOW_MOTION_PACING_ALERT", f"Candidate median motion ({cand_mot:.2f}) < 55% benchmark threshold ({slow_th:.2f}, orig={orig_mot:.2f})")
        if (not orig_single) and cand_dur >= 4.5 and ((orig_n >= 3 and (cand_max_s > 3.5 or (cand_n <= 3 and cand_avg_s > 2.8))) or (cand_n <= 2 and cand_max_s > 3.5 and cand_dur >= 5.0)):
            _emit("SHOT_TOO_LONG_DRAG", f"Candidate shot drag: {cand_n} shots over {cand_dur:.2f}s (max_shot={cand_max_s:.2f}s, avg_shot={cand_avg_s:.2f}s)")
        hook_th = min(4.5, f3_orig * 0.45)
        if cand_dur >= 4.5 and f3_orig >= 4.0 and f3_cand < hook_th:
            _emit("OPENING_HOOK_TOO_STATIC", f"First 3s motion ({f3_cand:.2f}) < 45% benchmark opening threshold ({hook_th:.2f}, orig={f3_orig:.2f})")
        res: dict[str, Any] = {
            "ok": not hard_failures, "candidate": str(cand_path), "benchmark": str(benchmark_path), "motion_profile": prof,
            "benchmark_single_take": orig_single, "orig_duration_sec": orig_dur, "cand_duration_sec": cand_dur,
            "orig_cuts_detected": orig_n, "cand_cuts_detected": cand_n, "cut_coverage_ratio": cut_cov,
            "orig_cut_times_s": orig_cut_times, "cand_cut_times_s": cand_cut_times,
            "orig_shot_durations_sec": orig_sd,
            "orig_max_shot_sec": round(orig_max_s, 3), "cand_max_shot_sec": round(cand_max_s, 3), "cand_avg_shot_sec": round(cand_avg_s, 3),
            "cand_shot_durations_sec": cand_sd, "orig_median_motion": orig_mot, "cand_median_motion": cand_mot,
            "first3s_orig_motion": f3_orig, "first3s_cand_motion": f3_cand, "enforced": enforce,
            "alerts": alerts, "hard_failures": hard_failures,
        }
        return res, (0 if res["ok"] else 1)

    enforce = bool((not non_std) and cand_dur >= float(min_enforcement_dur_sec))
    def _emit_solo(code: str, detail: str) -> None:
        sev = "P0_HARD_FAIL" if enforce else "P0_CANDIDATE"
        alerts.append({"alert_id": code, "code": code, "severity": sev, "message": detail})
        if enforce:
            hard_failures.append(f"{code}: {detail}")

    if (not benchmark_single_take) and cand_dur >= 4.5 and cand_n < 4:
        _emit_solo("PACING_TOO_STATIC", f"Standalone standard clip ({cand_dur:.2f}s) has only {cand_n} distinct shot(s) (recommend >=4 or pass --benchmark-single-take)")
    if (not benchmark_single_take) and cand_dur >= 4.5 and cand_max_s > 3.5:
        _emit_solo("SHOT_TOO_LONG_DRAG", f"Standalone shot drag: max_shot={cand_max_s:.2f}s > 3.5s (pass --benchmark-single-take if intentional single-take)")
    if cand_dur >= 4.5 and f3_cand < 1.2:
        _emit_solo("OPENING_HOOK_TOO_STATIC", f"First 3s opening motion ({f3_cand:.2f}) is nearly static (<1.2)")
    res_solo: dict[str, Any] = {
        "ok": not hard_failures, "candidate": str(cand_path), "benchmark": None, "motion_profile": prof,
        "benchmark_single_take": bool(benchmark_single_take), "cand_duration_sec": cand_dur,
        "cand_cuts_detected": cand_n, "cand_max_shot_sec": round(cand_max_s, 3), "cand_avg_shot_sec": round(cand_avg_s, 3),
        "cand_cut_times_s": cand_cut_times,
        "cand_shot_durations_sec": cand_sd, "cand_median_motion": cand_mot, "first3s_cand_motion": f3_cand,
        "enforced": enforce, "alerts": alerts, "hard_failures": hard_failures,
    }
    return res_solo, (0 if res_solo["ok"] else 1)


_FAMILY_ALIAS_RULES: tuple[tuple[re.Pattern[str], str], ...] = (
    (re.compile(r"(?:^|[/:_ -])(?:openai|gpt|o1|o3|o4)(?:$|[/:_ .-]|[0-9])", re.IGNORECASE), "openai"),
    (re.compile(r"(?:^|[/:_ -])(?:google|gemini)(?:$|[/:_ .-]|[0-9])", re.IGNORECASE), "gemini"),
    (re.compile(r"(?:^|[/:_ -])(?:deepseek)(?:$|[/:_ .-]|[0-9])", re.IGNORECASE), "deepseek"),
    (re.compile(r"(?:^|[/:_ -])(?:qwen|alibaba)(?:$|[/:_ .-]|[0-9])", re.IGNORECASE), "qwen"),
    (re.compile(r"(?:^|[/:_ -])(?:llama|meta)(?:$|[/:_ .-]|[0-9])", re.IGNORECASE), "meta"),
    (re.compile(r"(?:^|[/:_ -])(?:mistral|mixtral)(?:$|[/:_ .-]|[0-9])", re.IGNORECASE), "mistral"),
    (re.compile(r"(?:^|[/:_ -])(?:grok|xai)(?:$|[/:_ .-]|[0-9])", re.IGNORECASE), "xai"),
    (re.compile(r"(?:^|[/:_ -])(?:doubao|seed|bytedance)(?:$|[/:_ .-]|[0-9])", re.IGNORECASE), "bytedance"),
    (re.compile(r"(?:^|[/:_ -])(?:kimi|moonshot)(?:$|[/:_ .-]|[0-9])", re.IGNORECASE), "moonshot"),
    (re.compile(r"(?:^|[/:_ -])(?:minimax)(?:$|[/:_ .-]|[0-9])", re.IGNORECASE), "minimax"),
    (re.compile(r"(?:^|[/:_ -])(?:glm|zhipu)(?:$|[/:_ .-]|[0-9])", re.IGNORECASE), "zhipu"),
)


def normalize_model_family(raw: Any, aliases: dict[str, str] | None = None) -> str:
    if not isinstance(raw, str) or not raw.strip():
        return ""
    s = raw.strip().lower()
    alias_map = {str(k).strip().lower(): str(v).strip().lower() for k, v in (aliases or {}).items() if str(k).strip() and str(v).strip()}
    if alias_map:
        if s in alias_map:
            return alias_map[s]
        for tok in re.split(r"[/:_\s.-]+", s):
            if tok in alias_map:
                return alias_map[tok]
    for pat, fam in _FAMILY_ALIAS_RULES:
        if pat.search(s):
            return alias_map.get(fam, fam)
    tail = s.rsplit("/", 1)[-1]
    m = re.match(r"([a-z][a-z0-9]*)", tail)
    base = m.group(1) if m else re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return alias_map.get(base, base)


def _unwrap_review_payload(obj: Any, rid: str | None) -> tuple[dict[str, Any] | None, str | None]:
    target = str(rid).strip().lower() if isinstance(rid, str) and rid.strip() else None
    def _match(cand: str, tgt: str) -> bool:
        c, t = re.sub(r"[^a-z0-9]+", "_", cand.strip().lower()).strip("_"), re.sub(r"[^a-z0-9]+", "_", tgt).strip("_")
        return bool(c and t) and (c == t or c.startswith(t + "_") or (f"_{t}_" in f"_{c}_"))
    if isinstance(obj, list):
        items = [x for x in obj if isinstance(x, dict)]
        if not items:
            return None, "Review array contains no JSON objects."
        if target:
            for it in items:
                for kf in ("rid", "name", "id", "episode_id", "video_id"):
                    if isinstance(it.get(kf), str) and _match(it[kf], target):
                        return it, None
            return None, f"RID {rid!r} not found in review array ({len(items)} items)."
        return (items[0], None) if len(items) == 1 else (None, f"Review array has {len(items)} items; specify --rid.")
    if isinstance(obj, dict):
        if "verdict" not in obj:
            nested = [(str(k), v) for k, v in obj.items() if isinstance(v, dict) and "verdict" in v]
            if nested:
                if target:
                    for k, v in nested:
                        if _match(k, target):
                            return v, None
                    return None, f"RID {rid!r} not found in review map ({len(nested)} keys)."
                return (nested[0][1], None) if len(nested) == 1 else (None, f"Review map has {len(nested)} entries; specify --rid.")
        return obj, None
    return None, "Review payload must be a JSON object, RID-keyed map, or review array."


def _parse_single_review_entry(obj: dict[str, Any], *, min_score: float, explicit_family: str | None = None, label: str = "critic_a", family_aliases: dict[str, str] | None = None) -> tuple[dict[str, Any] | None, str | None]:
    raw_v = obj.get("verdict")
    verdict = str(raw_v).strip().upper() if isinstance(raw_v, str) else ""
    if not verdict:
        return None, f"{label} missing non-empty string 'verdict'."
    raw_score = obj.get("score_100", obj.get("total_score_100", obj.get("score")))
    score_val: float | None = None
    if _is_num(raw_score):
        score_val = float(raw_score)
    elif raw_score is not None:
        return None, f"{label} score must be finite numeric, got {raw_score!r}."
    p0_list = obj.get("p0_issues") if isinstance(obj.get("p0_issues"), list) else []
    p1_list = obj.get("p1_issues") if isinstance(obj.get("p1_issues"), list) else []
    p0_cnt = max(int(obj["p0_count"]) if _is_int(obj.get("p0_count")) else len(p0_list), len(p0_list))
    p1_cnt = max(int(obj["p1_count"]) if _is_int(obj.get("p1_count")) else len(p1_list), len(p1_list))
    minor_list = obj.get("minor_notes") if isinstance(obj.get("minor_notes"), list) else []
    fam_raw = explicit_family or obj.get("reviewer_family") or obj.get("reviewer_model") or obj.get("model")
    fam = normalize_model_family(fam_raw, aliases=family_aliases) if fam_raw else ""
    reasons: list[str] = []
    if verdict != "APPROVE":
        reasons.append(f"{label}: verdict={verdict!r} (expected 'APPROVE')")
    if score_val is None:
        reasons.append(f"{label}: missing score_100")
    elif score_val < float(min_score):
        reasons.append(f"{label}: score_100={score_val:.1f} < min_score={float(min_score):.1f}")
    if p0_cnt > 0:
        reasons.append(f"{label}: p0_count={p0_cnt} > 0")
    if p1_cnt > 0:
        reasons.append(f"{label}: p1_count={p1_cnt} > 0")
    return {"verdict": verdict, "score_100": score_val, "p0_count": p0_cnt, "p1_count": p1_cnt, "minor_notes_count": len(minor_list), "family": fam, "passed": not reasons, "reasons": reasons}, None


def _validate_causal_proofs_for_critic(obj: dict[str, Any], manifest: dict[str, Any], *, label: str, expected_final_sha: str, expected_manifest_sha: str | None = None) -> tuple[list[str], list[str]]:
    hard_reasons: list[str] = []
    human_reasons: list[str] = []
    cem = manifest.get("causal_evidence_manifest")
    if not isinstance(cem, dict):
        return [f"CAUSAL_MANIFEST_INVALID: {label} review_manifest missing causal_evidence_manifest."], []
    c_fsha = str(obj.get("final_mp4_sha256") or "").strip().lower()
    if not c_fsha or c_fsha != expected_final_sha.lower():
        hard_reasons.append(f"CAUSAL_HASH_MISMATCH: {label} final_mp4_sha256 ({c_fsha or 'missing'}) != manifest ({expected_final_sha}).")
    if expected_manifest_sha and obj.get("manifest_sha256") is not None:
        c_msha = str(obj.get("manifest_sha256") or "").strip().lower()
        if c_msha != expected_manifest_sha.lower():
            hard_reasons.append(f"CAUSAL_HASH_MISMATCH: {label} manifest_sha256 ({c_msha or 'missing'}) != manifest ({expected_manifest_sha}).")
    req_segs = cem.get("required_causal_segments") or []
    raw_proofs = obj.get("causal_proofs")
    proof_map: dict[str, dict[str, Any]] = {}
    if isinstance(raw_proofs, dict):
        for k, v in raw_proofs.items():
            if isinstance(v, dict):
                proof_map[str(k).strip()] = v
    elif isinstance(raw_proofs, list):
        for it in raw_proofs:
            if isinstance(it, dict) and isinstance(it.get("seg_id"), str) and it["seg_id"].strip():
                proof_map[it["seg_id"].strip()] = it
    for seg in req_segs:
        if not isinstance(seg, dict):
            continue
        sid = str(seg.get("seg_id") or "")
        t0, t1 = float(seg.get("out_t0", 0.0)), float(seg.get("out_t1", 0.0))
        pr = proof_map.get(sid)
        if not isinstance(pr, dict):
            hard_reasons.append(f"CAUSAL_PROOF_MISSING: {label} missing causal_proofs entry for required segment '{sid}'.")
            continue
        st_ts: dict[str, float] = {}
        st_obs: dict[str, str] = {}
        for sk in ("before", "action", "result", "end_state"):
            sv = pr.get(sk)
            if not isinstance(sv, dict):
                hard_reasons.append(f"CAUSAL_PROOF_INCOMPLETE: {label} {sid}.{sk} must be an object with {{t_s, observed}}.")
                continue
            ts_v, obs_v = sv.get("t_s"), sv.get("observed")
            if not _is_num(ts_v):
                hard_reasons.append(f"CAUSAL_PROOF_INCOMPLETE: {label} {sid}.{sk}.t_s must be finite numeric.")
            else:
                tf = float(ts_v)
                st_ts[sk] = tf
                if tf < t0 - 0.25 or tf > t1 + 0.25:
                    hard_reasons.append(f"CAUSAL_TIMESTAMP_OUT_OF_RANGE: {label} {sid}.{sk}.t_s={tf:.2f}s outside segment [{t0:.2f}s, {t1:.2f}s].")
            if not isinstance(obs_v, str) or len(obs_v.strip()) < 4:
                hard_reasons.append(f"CAUSAL_PROOF_INCOMPLETE: {label} {sid}.{sk}.observed must be non-empty concrete observation.")
            else:
                st_obs[sk] = obs_v.strip()
        if len(st_ts) == 4:
            if not (st_ts["before"] <= st_ts["action"] <= st_ts["result"] <= st_ts["end_state"]):
                hard_reasons.append(f"CAUSAL_CHRONOLOGY_ERROR: {label} {sid} timestamps not monotonic ({st_ts['before']:.2f} <= {st_ts['action']:.2f} <= {st_ts['result']:.2f} <= {st_ts['end_state']:.2f}).")
            elif st_ts["result"] <= st_ts["before"]:
                hard_reasons.append(f"CAUSAL_RESULT_NOT_PROVEN: {label} {sid} result.t_s ({st_ts['result']:.2f}s) must be strictly after before.t_s ({st_ts['before']:.2f}s).")
        if "before" in st_obs and "result" in st_obs and st_obs["before"].lower() == st_obs["result"].lower():
            hard_reasons.append(f"CAUSAL_NO_STATE_CHANGE: {label} {sid} before and result observations are identical.")
        for vk in ("effect_verified", "physics_plausible", "component_integrity", "copy_grounded"):
            vv = str(pr.get(vk) or "").strip().upper()
            if vv not in VALID_CAUSAL_SUB_VERDICTS:
                hard_reasons.append(f"CAUSAL_PROOF_INCOMPLETE: {label} {sid}.{vk} must be PASS/FAIL/OCCLUDED (got {pr.get(vk)!r}).")
            elif vv == "FAIL":
                hard_reasons.append(f"CAUSAL_PROOF_FAILED: {label} {sid}.{vk}=FAIL (overrides overall score).")
            elif vv == "OCCLUDED":
                human_reasons.append(f"CAUSAL_PROOF_OCCLUDED: {label} {sid}.{vk}=OCCLUDED (requires human visual inspection).")
    disp_segs = [str(d.get("seg_id") or "") for d in (cem.get("display_segments") or []) if isinstance(d, dict) and d.get("seg_id")]
    if disp_segs:
        da = obj.get("display_audit")
        if not isinstance(da, dict):
            hard_reasons.append(f"DISPLAY_AUDIT_INCOMPLETE: {label} missing display_audit covering display segments {disp_segs}.")
        else:
            chk = {str(x).strip() for x in (da.get("checked_seg_ids") or []) if isinstance(x, str) and x.strip()}
            missing_d = [s for s in disp_segs if s not in chk]
            if missing_d:
                hard_reasons.append(f"DISPLAY_AUDIT_INCOMPLETE: {label} display_audit.checked_seg_ids missing {missing_d}.")
            mislabeled = [str(x).strip() for x in (da.get("mislabeled_causal_seg_ids") or []) if isinstance(x, str) and x.strip()]
            if mislabeled:
                hard_reasons.append(f"MISLABELED_CAUSAL_SEGMENT: {label} flagged display segment(s) {mislabeled} making unverified causal claims.")
    return hard_reasons, human_reasons


def evaluate_review_gate(critic_a: dict[str, Any] | list[Any], *, critic_b: dict[str, Any] | list[Any] | None = None, builder_family: str | None = None, critic_a_family: str | None = None, critic_b_family: str | None = None, min_score: float = 80.0, rid: str | None = None, family_aliases: dict[str, str] | None = None, layer1_failed: bool = False, review_manifest: dict[str, Any] | None = None, final_mp4_sha256: str | None = None, manifest_sha256: str | None = None) -> tuple[dict[str, Any], int]:
    """Zero-cost L1 sequential short-circuit and 3-way cross-model-family mutual-exclusion gate."""
    l1_note = "Any Critic A/B APPROVE is invalid if Layer 1 mechanical probes (probe/probe-pacing/mix-check) failed."
    a_obj, a_err = _unwrap_review_payload(critic_a, rid)
    if a_err or a_obj is None:
        return {"ok": False, "approved": False, "run_second_reviewer": False, "action": "INVALID_REVIEW_INPUT", "reasons": [a_err or "Invalid critic_a"], "saved_second_review": False}, 2
    a_eval, a_perr = _parse_single_review_entry(a_obj, min_score=min_score, explicit_family=critic_a_family, label="critic_a", family_aliases=family_aliases)
    if a_perr or a_eval is None:
        return {"ok": False, "approved": False, "run_second_reviewer": False, "action": "INVALID_REVIEW_INPUT", "reasons": [a_perr or "Invalid critic_a"], "saved_second_review": False}, 2
    b_fam_raw = builder_family or a_obj.get("builder_family") or a_obj.get("builder_model")
    b_fam = normalize_model_family(b_fam_raw, aliases=family_aliases) if b_fam_raw else ""
    a_fam = a_eval["family"]
    expected_final_sha = ""
    a_causal_human: list[str] = []
    if review_manifest is not None:
        fv_m = review_manifest.get("final_video") if isinstance(review_manifest, dict) else None
        expected_final_sha = str((fv_m or {}).get("sha256") or "").strip().lower()
        if not expected_final_sha:
            return {"ok": False, "approved": False, "run_second_reviewer": False, "action": "INVALID_REVIEW_INPUT", "reasons": ["review_manifest missing final_video.sha256."], "saved_second_review": False}, 2
        if final_mp4_sha256 and final_mp4_sha256.strip().lower() != expected_final_sha:
            return {"ok": False, "approved": False, "run_second_reviewer": False, "action": "MANIFEST_FINAL_HASH_MISMATCH", "reasons": [f"MANIFEST_FINAL_HASH_MISMATCH: live final MP4 sha256 ({final_mp4_sha256}) != review_manifest ({expected_final_sha})."], "saved_second_review": True, "layer1_prerequisite": l1_note}, 1
        a_ch, a_causal_human = _validate_causal_proofs_for_critic(a_obj, review_manifest, label="critic_a", expected_final_sha=expected_final_sha, expected_manifest_sha=manifest_sha256)
        if a_ch:
            a_eval["passed"] = False
            a_eval["reasons"].extend(a_ch)
        a_eval["causal_proof_ok"] = (not a_ch and not a_causal_human)
    if layer1_failed:
        reasons = ["LAYER1_HARD_FAIL_INVALIDATES_APPROVAL: Layer 1 mechanical probes failed; all prior Critic A/B approvals are invalid until hard fails are fixed."]
        fams: dict[str, str | None] = {"builder": b_fam or None, "critic_a": a_fam or None}
        if b_fam and a_fam and b_fam == a_fam:
            reasons.append(f"SAME_FAMILY_VIOLATION: critic_a family {a_fam!r} matches builder family {b_fam!r}.")
        b_eval_l1 = None
        if critic_b is not None:
            b_obj_l1, b_err_l1 = _unwrap_review_payload(critic_b, rid)
            if b_err_l1 or b_obj_l1 is None:
                reasons.append(b_err_l1 or "Invalid critic_b")
            else:
                b_eval_l1, b_perr_l1 = _parse_single_review_entry(b_obj_l1, min_score=min_score, explicit_family=critic_b_family, label="critic_b", family_aliases=family_aliases)
                if b_perr_l1 or b_eval_l1 is None:
                    reasons.append(b_perr_l1 or "Invalid critic_b")
                else:
                    c2_fam_l1 = b_eval_l1["family"]
                    fams["critic_b"] = c2_fam_l1 or None
                    if not c2_fam_l1:
                        reasons.append("SAME_FAMILY_VIOLATION: critic_b family is required to verify 3-way model-family independence.")
                    if b_fam and c2_fam_l1 and c2_fam_l1 == b_fam:
                        reasons.append(f"SAME_FAMILY_VIOLATION: critic_b family {c2_fam_l1!r} matches builder family {b_fam!r}.")
                    if a_fam and c2_fam_l1 and c2_fam_l1 == a_fam:
                        reasons.append(f"SAME_FAMILY_VIOLATION: critic_b family {c2_fam_l1!r} matches critic_a family {a_fam!r}.")
        payload_l1: dict[str, Any] = {
            "ok": False, "approved": False, "run_second_reviewer": False, "action": "LAYER1_HARD_FAIL_BLOCK",
            "families": fams, "critic_a": a_eval, "reasons": reasons, "saved_second_review": True, "layer1_prerequisite": l1_note,
        }
        if b_eval_l1 is not None:
            payload_l1["critic_b"] = b_eval_l1
        return payload_l1, 1
    if b_fam and a_fam and b_fam == a_fam:
        return {
            "ok": False, "approved": False, "run_second_reviewer": False, "action": "SAME_FAMILY_VIOLATION",
            "families": {"builder": b_fam, "critic_a": a_fam},
            "reasons": [f"SAME_FAMILY_VIOLATION: critic_a family {a_fam!r} matches builder family {b_fam!r}."],
            "saved_second_review": True, "layer1_prerequisite": l1_note,
        }, 1
    if not a_eval["passed"]:
        return {
            "ok": True, "approved": False, "run_second_reviewer": False, "action": "SHORT_CIRCUIT_REJECT",
            "families": {"builder": b_fam or None, "critic_a": a_fam or None},
            "critic_a": a_eval, "reasons": a_eval["reasons"], "saved_second_review": True, "layer1_prerequisite": l1_note,
        }, 1
    if a_causal_human:
        return {
            "ok": True, "approved": False, "run_second_reviewer": False, "action": "HUMAN_REVIEW_REQUIRED",
            "families": {"builder": b_fam or None, "critic_a": a_fam or None},
            "critic_a": a_eval, "reasons": a_causal_human, "saved_second_review": True, "layer1_prerequisite": l1_note,
        }, 1
    if critic_b is None:
        return {
            "ok": True, "approved": False, "run_second_reviewer": True, "action": "PROCEED_TO_SECOND_REVIEWER",
            "families": {"builder": b_fam or None, "critic_a": a_fam or None},
            "excluded_second_families": sorted({f for f in (b_fam, a_fam) if f}),
            "critic_a": a_eval, "reasons": [], "saved_second_review": False, "layer1_prerequisite": l1_note,
        }, 0
    b_obj, b_err = _unwrap_review_payload(critic_b, rid)
    if b_err or b_obj is None:
        return {"ok": False, "approved": False, "run_second_reviewer": False, "action": "INVALID_REVIEW_INPUT", "reasons": [b_err or "Invalid critic_b"], "saved_second_review": False}, 2
    b_eval, b_perr = _parse_single_review_entry(b_obj, min_score=min_score, explicit_family=critic_b_family, label="critic_b", family_aliases=family_aliases)
    if b_perr or b_eval is None:
        return {"ok": False, "approved": False, "run_second_reviewer": False, "action": "INVALID_REVIEW_INPUT", "reasons": [b_perr or "Invalid critic_b"], "saved_second_review": False}, 2
    b_causal_human: list[str] = []
    if review_manifest is not None:
        b_ch, b_causal_human = _validate_causal_proofs_for_critic(b_obj, review_manifest, label="critic_b", expected_final_sha=expected_final_sha, expected_manifest_sha=manifest_sha256)
        if b_ch:
            b_eval["passed"] = False
            b_eval["reasons"].extend(b_ch)
        b_eval["causal_proof_ok"] = (not b_ch and not b_causal_human)
    c2_fam = b_eval["family"]
    fam_errs: list[str] = []
    if not c2_fam:
        fam_errs.append("SAME_FAMILY_VIOLATION: critic_b family is required to verify 3-way model-family independence.")
    if b_fam and c2_fam and c2_fam == b_fam:
        fam_errs.append(f"SAME_FAMILY_VIOLATION: critic_b family {c2_fam!r} matches builder family {b_fam!r}.")
    if a_fam and c2_fam and c2_fam == a_fam:
        fam_errs.append(f"SAME_FAMILY_VIOLATION: critic_b family {c2_fam!r} matches critic_a family {a_fam!r}.")
    if fam_errs:
        return {
            "ok": False, "approved": False, "run_second_reviewer": False, "action": "SAME_FAMILY_VIOLATION",
            "families": {"builder": b_fam or None, "critic_a": a_fam or None, "critic_b": c2_fam or None},
            "critic_a": a_eval, "critic_b": b_eval, "reasons": fam_errs, "saved_second_review": False, "layer1_prerequisite": l1_note,
        }, 1
    if not b_eval["passed"]:
        return {
            "ok": True, "approved": False, "run_second_reviewer": False, "action": "REJECTED_BY_CRITIC_B",
            "families": {"builder": b_fam or None, "critic_a": a_fam or None, "critic_b": c2_fam or None},
            "critic_a": a_eval, "critic_b": b_eval, "reasons": b_eval["reasons"], "saved_second_review": False, "layer1_prerequisite": l1_note,
        }, 1
    if b_causal_human:
        return {
            "ok": True, "approved": False, "run_second_reviewer": False, "action": "HUMAN_REVIEW_REQUIRED",
            "families": {"builder": b_fam or None, "critic_a": a_fam or None, "critic_b": c2_fam or None},
            "critic_a": a_eval, "critic_b": b_eval, "reasons": b_causal_human, "saved_second_review": False, "layer1_prerequisite": l1_note,
        }, 1
    return {
        "ok": True, "approved": True, "run_second_reviewer": False, "action": "FINAL_APPROVE",
        "families": {"builder": b_fam or None, "critic_a": a_fam or None, "critic_b": c2_fam or None},
        "critic_a": a_eval, "critic_b": b_eval, "reasons": [], "saved_second_review": False, "layer1_prerequisite": l1_note,
    }, 0


def cmd_probe_pacing(args: argparse.Namespace) -> int:
    res, rc = probe_video_pacing(
        Path(args.final),
        benchmark_path=Path(args.benchmark) if args.benchmark else None,
        motion_profile=args.motion_profile,
        benchmark_single_take=bool(args.benchmark_single_take),
        min_enforcement_dur_sec=float(args.min_dur),
    )
    print(_dump_json(res))
    return rc


def cmd_review_gate(args: argparse.Namespace) -> int:
    def _load(p: str, lbl: str) -> tuple[Any, str | None]:
        fp = Path(p)
        if not fp.is_file():
            return None, f"{lbl} file not found: {fp}"
        try:
            return load_json_strict(fp.read_text(encoding="utf-8")), None
        except (ValueError, json.JSONDecodeError, OSError) as exc:
            return None, f"Invalid JSON in {lbl} ({fp.name}): {exc}"
    a_obj, a_err = _load(args.critic_a_json, "critic_a")
    if a_err:
        print(_dump_json({"ok": False, "approved": False, "action": "INVALID_REVIEW_INPUT", "reasons": [a_err]}))
        return 2
    b_obj = None
    if args.critic_b:
        b_obj, b_err = _load(args.critic_b, "critic_b")
        if b_err:
            print(_dump_json({"ok": False, "approved": False, "action": "INVALID_REVIEW_INPUT", "reasons": [b_err]}))
            return 2
    rm_obj = None
    rm_sha = None
    if getattr(args, "review_manifest", None):
        rm_obj, rm_err = _load(args.review_manifest, "review_manifest")
        if rm_err:
            print(_dump_json({"ok": False, "approved": False, "action": "INVALID_REVIEW_INPUT", "reasons": [rm_err]}))
            return 2
        rm_sha = _sha256_file(Path(args.review_manifest))
    live_final_sha = None
    if getattr(args, "final", None):
        fp_fin = Path(args.final)
        if not fp_fin.is_file():
            print(_dump_json({"ok": False, "approved": False, "action": "INVALID_REVIEW_INPUT", "reasons": [f"final MP4 not found: {fp_fin}"]}))
            return 2
        live_final_sha = _sha256_file(fp_fin)
    aliases: dict[str, str] = {}
    for spec in (args.family_alias or []):
        if "=" not in spec:
            print(_dump_json({"ok": False, "approved": False, "action": "INVALID_REVIEW_INPUT", "reasons": [f"Invalid --family-alias {spec!r}; expected ALIAS=CANONICAL."]}))
            return 2
        k, v = spec.split("=", 1)
        if not k.strip() or not v.strip():
            print(_dump_json({"ok": False, "approved": False, "action": "INVALID_REVIEW_INPUT", "reasons": [f"Invalid --family-alias {spec!r}; alias and canonical must be non-empty."]}))
            return 2
        aliases[k.strip()] = v.strip()
    res, rc = evaluate_review_gate(
        a_obj,
        critic_b=b_obj,
        builder_family=args.builder_family,
        critic_a_family=args.critic_a_family,
        critic_b_family=args.critic_b_family,
        min_score=float(args.min_score),
        rid=args.rid,
        family_aliases=aliases or None,
        layer1_failed=bool(args.layer1_failed),
        review_manifest=rm_obj,
        final_mp4_sha256=live_final_sha,
        manifest_sha256=rm_sha,
    )
    print(_dump_json(res))
    return rc


def cmd_clip_triage(args: argparse.Namespace) -> int:
    res, rc = triage_clip(
        Path(args.clip),
        Path(args.out),
        interval_s=args.interval,
        min_golden_s=args.min_golden,
        keyframe_path=Path(args.keyframe) if args.keyframe else None,
        max_f0_mad=float(args.max_f0_mad),
        min_f0_corr=float(args.min_f0_corr),
        proof_mode=getattr(args, "proof_mode", None),
        storyboard_path=Path(args.storyboard) if getattr(args, "storyboard", None) else None,
        video_id=getattr(args, "video_id", None),
    )
    print(_dump_json(res))
    return rc


def cmd_keyframe_gate(args: argparse.Namespace) -> int:
    res, rc = preflight_keyframes(Path(args.target), sku_ref=Path(args.sku_ref) if args.sku_ref else None, expected_aspect=args.aspect, min_short_edge=args.min_short_edge, strip_out=Path(args.strip_out) if args.strip_out else None)
    print(_dump_json(res))
    return rc


def cmd_review_sheet(args: argparse.Namespace) -> int:
    res, rc = generate_review_sheets(
        Path(args.final),
        Path(args.out_dir),
        benchmark_path=Path(args.benchmark) if args.benchmark else None,
        interval_s=args.interval,
        pairs_per_page=args.max_pairs_per_page,
        spec_path=Path(args.spec) if getattr(args, "spec", None) else None,
        storyboard_path=Path(args.storyboard) if getattr(args, "storyboard", None) else None,
    )
    print(_dump_json(res))
    return rc


def cmd_scaffold(args: argparse.Namespace) -> int:
    tmpl_dir, out_dir, vid, created = Path(__file__).resolve().parent.parent / "assets" / "templates", Path(args.out_dir), args.video_id.strip() or "V01_demo", []
    out_dir.mkdir(parents=True, exist_ok=True)
    for fn, km in (("storyboard.template.json", "storyboard.json"), ("assembly_spec.template.json", "assembly_spec.json"), ("hero_refs.template.json", "hero_refs.json")):
        sfp = tmpl_dir / fn
        if not sfp.is_file():
            continue
        obj = load_json_strict(sfp.read_text(encoding="utf-8"))
        if isinstance(obj, dict):
            old_v = obj.get("video_id") if isinstance(obj.get("video_id"), str) else ""
            if "video_id" in obj:
                obj["video_id"] = vid
            if km == "storyboard.json" and old_v and old_v != vid and isinstance(bt := obj.get("benchmark_template"), dict) and isinstance(bt.get("normalized_video_path"), str):
                bt["normalized_video_path"] = bt["normalized_video_path"].replace(f"/{old_v}/", f"/{vid}/")
            if km == "assembly_spec.json":
                if isinstance(obj.get("output"), dict):
                    obj["output"]["final_mp4"], obj["output"]["qa_contact_sheet"] = f"deliverables/{vid}/01_final.mp4", f"deliverables/{vid}/02_qa_contact_sheet.jpg"
                if old_v and old_v != vid:
                    for seg in obj.get("segments") or []:
                        if isinstance(seg, dict) and isinstance(seg.get("path"), str):
                            seg["path"] = seg["path"].replace(f"/{old_v}/", f"/{vid}/")
                    if isinstance(am := obj.get("audio_mix"), dict):
                        for ak in ("vo_path", "bgm_path"):
                            if isinstance(am.get(ak), str):
                                am[ak] = am[ak].replace(f"/{old_v}/", f"/{vid}/")
        dfp = out_dir / km
        if dfp.exists() and not args.force:
            continue
        dfp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        created.append(str(dfp))
    print(_dump_json({"ok": True, "video_id": vid, "out_dir": str(out_dir), "created": created}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Deterministic post-production capability probe, timeline planner, scaffold, and media QA CLI.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_env = sub.add_parser("env"); p_env.add_argument("--json", action="store_true"); p_env.set_defaults(func=cmd_env)
    p_plan = sub.add_parser("plan", help="Validate assembly_spec and/or storyboard/hero/provider bundle.")
    p_plan.add_argument("spec", nargs="?", default=None); p_plan.add_argument("--spec", dest="spec_opt", default=None)
    p_plan.add_argument("--storyboard", default=None); p_plan.add_argument("--hero", default=None); p_plan.add_argument("--provider", default=None)
    p_plan.add_argument("--mode", choices=("template", "project"), default="template"); p_plan.add_argument("--json", action="store_true")
    p_plan.set_defaults(func=cmd_plan)

    p_sc = sub.add_parser("scaffold")
    p_sc.add_argument("--video-id", required=True); p_sc.add_argument("--out-dir", required=True); p_sc.add_argument("--force", action="store_true")
    p_sc.set_defaults(func=cmd_scaffold)

    p_pr = sub.add_parser("probe", help="Run Layer 1 video/audio QA probes on a media file.")
    p_pr.add_argument("media"); p_pr.add_argument("--spec", default=None); p_pr.add_argument("--exempt", action="append", default=[])
    p_pr.add_argument("--silent-pdp", action="store_true")
    p_pr.add_argument("--screen-recording", action="store_true", help="Use stricter 1%% duplicate-frame threshold for real UI recordings.")
    p_pr.add_argument("--black-profile", choices=sorted(VALID_BLACK_PROFILES), default="normal")
    p_pr.add_argument("--motion-profile", choices=sorted(VALID_MOTION_PROFILES), default="standard")
    p_pr.add_argument("--backend", choices=sorted(VALID_BACKENDS), default="auto")
    p_pr.add_argument("--json", action="store_true"); p_pr.set_defaults(func=cmd_probe)

    p_rs = sub.add_parser("review-sheet")
    p_rs.add_argument("final"); p_rs.add_argument("--benchmark", default=None); p_rs.add_argument("--out-dir", required=True)
    p_rs.add_argument("--spec", default=None, help="Optional assembly_spec.json to generate causal-first 0.2s evidence sheets and hash-bound manifest.")
    p_rs.add_argument("--storyboard", default=None, help="Optional storyboard.json joined with --spec to extract proof_mode/state_delta/invariants.")
    p_rs.add_argument("--interval", type=float, default=1.0); p_rs.add_argument("--max-pairs-per-page", type=int, default=MAX_REVIEW_PAIRS_PER_PAGE)
    p_rs.add_argument("--json", action="store_true"); p_rs.set_defaults(func=cmd_review_sheet)

    p_ct = sub.add_parser("clip-triage")
    p_ct.add_argument("clip"); p_ct.add_argument("--out", required=True)
    p_ct.add_argument("--keyframe", default=None, help="Optional reference keyframe image to verify clip frame-0 visual consistency.")
    p_ct.add_argument("--proof-mode", choices=sorted(VALID_PROOF_MODES), default=None, help="Optional causal/display mode; causal adds Start/Mid/End + 2x crop + F1 affine static highlight.")
    p_ct.add_argument("--storyboard", default=None, help="Optional storyboard.json to auto-load proof_mode/state_delta/invariants for the clip.")
    p_ct.add_argument("--video-id", default=None, help="Optional storyboard videos[].id to match when --storyboard is supplied.")
    p_ct.add_argument("--max-f0-mad", type=float, default=12.0); p_ct.add_argument("--min-f0-corr", type=float, default=0.88)
    p_ct.add_argument("--interval", type=float, default=0.2); p_ct.add_argument("--min-golden", type=float, default=2.0)
    p_ct.add_argument("--json", action="store_true"); p_ct.set_defaults(func=cmd_clip_triage)

    p_kg = sub.add_parser("keyframe-gate")
    p_kg.add_argument("target"); p_kg.add_argument("--sku-ref", default=None)
    p_kg.add_argument("--aspect", default="9:16", choices=sorted(_KF_ASPECT_MAP.keys()))
    p_kg.add_argument("--min-short-edge", type=int, default=540); p_kg.add_argument("--strip-out", default=None)
    p_kg.add_argument("--json", action="store_true"); p_kg.set_defaults(func=cmd_keyframe_gate)

    p_pp = sub.add_parser("probe-pacing", help="Run physical cut-density, shot-drag, slow-motion, and opening-hook pacing audit.")
    p_pp.add_argument("final"); p_pp.add_argument("--benchmark", default=None)
    p_pp.add_argument("--motion-profile", choices=sorted(VALID_MOTION_PROFILES), default="standard")
    p_pp.add_argument("--benchmark-single-take", action="store_true")
    p_pp.add_argument("--min-dur", type=float, default=4.5); p_pp.add_argument("--json", action="store_true")
    p_pp.set_defaults(func=cmd_probe_pacing)

    p_rg = sub.add_parser("review-gate", help="Evaluate L1 sequential short-circuit and 3-way cross-family blind QA gate.")
    p_rg.add_argument("critic_a_json"); p_rg.add_argument("--critic-b", default=None)
    p_rg.add_argument("--builder-family", default=None); p_rg.add_argument("--critic-a-family", default=None); p_rg.add_argument("--critic-b-family", default=None)
    p_rg.add_argument("--family-alias", action="append", default=[], help="Repeatable ALIAS=CANONICAL vendor/model family binding.")
    p_rg.add_argument("--review-manifest", default=None, help="Optional review_sheet_manifest.json enforcing per-segment causal_proofs, display_audit, and hash binding.")
    p_rg.add_argument("--final", default=None, help="Optional final MP4 path to verify live SHA-256 matches review_manifest.")
    p_rg.add_argument("--layer1-failed", action="store_true", help="Flag that Layer 1 mechanical probes (probe/probe-pacing/mix-check) failed, invalidating all prior approvals.")
    p_rg.add_argument("--min-score", type=float, default=80.0); p_rg.add_argument("--rid", "--key", dest="rid", default=None)
    p_rg.add_argument("--json", action="store_true"); p_rg.set_defaults(func=cmd_review_gate)
    return parser


def main() -> int:
    args = build_parser().parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
