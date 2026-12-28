#!/usr/bin/env python3
"""Zero-required-dependency post-production environment probe, timeline planner, and media QA CLI.

Subcommands (std-lib only at import time; optional PyAV / FFmpeg / Pillow probed at runtime):
  env          - Detect available local media/typography capabilities and compute safe caption routing.
  plan         - Deterministically validate an assembly_spec.json (1.0 or 1.1) and compute frame boundaries.
  probe        - Run Layer 1 objective video/audio QA probes with shared static-exemption math.
  review-sheet - Stream-render <=1.0s side-by-side frame review sheets (left benchmark, right final) and manifest.
  scaffold     - Generate editable JSON scaffolds from bundled templates.
"""

from __future__ import annotations

import argparse
import array
from collections import deque
import datetime as dt
import hashlib
import importlib.util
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

VALID_FPS = {24, 25, 30, 60}
VALID_SCHEMA_VERSIONS = {"1.0", "1.1"}
VALID_AUDIO_MODES = {
    "vo_plus_bgm",
    "zero_vo_pure_asmr",
    "cinema_sfx_only",
    "bgm_plus_foley",
    "silent_pdp",
}
VALID_FRAME_INTERP = {"off", "rife_quarantine"}
VALID_FPS_POLICIES = {"match_master_cfr", "native_24_cfr", "live_action_30_cfr"}
VALID_CAPTION_RENDERERS = {
    "auto_probe",
    "pillow_rgba",
    "pillow_raqm",
    "libass",
    "chromium_png",
    "remotion",
    "manual_cue_only",
}
VALID_LOUDNESS_MODES = {"ebur128_2pass", "ebur128_1pass"}
VALID_BLACK_PROFILES = {"normal", "strict"}
VALID_MOTION_PROFILES = {"standard", "stop_motion_replica", "screen_rec"}
VALID_BACKENDS = {"auto", "pyav", "ffmpeg_cli"}
VALID_STATIC_CARD_SOURCE_TYPES = {"still_card", "spec_card", "end_card", "title_card"}
VALID_SEGMENT_SOURCE_TYPES = {
    "ai_clip",
    "web_recording",
    "live_action",
    "real_footage",
    "b_roll",
    "screen_recording",
} | VALID_STATIC_CARD_SOURCE_TYPES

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
    "precision_latch",
    "magnetic_mount",
    "dense_text_embroidery",
    "multi_button",
    "complex_hand_interaction",
    "hinge_rotation",
    "rigid_geometry_lock",
})
TIER_C_COMPLEXITY_FLAGS = frozenset({
    "multi_step_disassembly",
    "transparent_refraction",
    "micro_engraving",
    "manual_clip_threading",
    "manual_zipper_demo",
    "strong_manual_physical_demo",
    "precision_tool_assembly",
})
STRONG_MANUAL_INTERACTION_FLAGS = frozenset({
    "manual_clip_threading",
    "manual_zipper_demo",
    "strong_manual_physical_demo",
    "precision_tool_assembly",
})
LOW_CAPABILITY_VIDEO_MODEL_PREFIXES = (
    "free_pool",
    "free-",
    "minimax-h3",
    "h3-",
    "grok-imagine-video",
    "google/gemini-omni",
    "omni-1.2",
    "muse/",
    "muse-video",
    "kling-4.0/flash",
    "bytedance/seedance-2-5-flash",
    "bytedance/seedance-2-6-flash",
    "bytedance/seedance-2-mini",
    "seedance-2.5-flash",
    "seedance-2.6-flash",
    "seedance-2-mini",
    "ltx/2-5-fast",
    "wan/",
    "wan-",
)
FLAGSHIP_VIDEO_MODEL_PREFIXES = (
    "kling-4.0/keyframe",
    "kling-4.0/reference",
    "kling-4.5",
    "happywan",
    "bytedance/seedance-2-6",
    "seedance-2.6-official",
    "ltx/2-5-pro",
    "vidu-q4",
    "pixverse-v7",
    "veo-3-1",
)
NON_AI_VIDEO_SOURCES = frozenset({
    "local",
    "screen_rec",
    "screen_recording",
    "web_recording",
    "real_shoot",
    "live_action",
    "real_footage",
    "photo_carousel",
    "still_card",
    "spec_card",
    "end_card",
    "title_card",
    "video/upscale",
    "none",
})


def _matches_model_prefix(model_norm: str, prefixes: tuple[str, ...]) -> bool:
    for pref in prefixes:
        if pref.endswith("/") or pref.endswith("-"):
            if model_norm.startswith(pref):
                return True
        elif (
            model_norm == pref
            or model_norm.startswith(pref + "-")
            or model_norm.startswith(pref + "/")
            or model_norm.startswith(pref + "_")
        ):
            return True
    return False


def classify_video_model_tier(
    model: str,
    *,
    explicit_tier: str | None = None,
    free_pool: bool = False,
) -> str:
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
    if free_pool:
        return "B"
    if _matches_model_prefix(m, LOW_CAPABILITY_VIDEO_MODEL_PREFIXES) or "-flash" in m or "/flash-" in m:
        return "B"
    if _matches_model_prefix(m, FLAGSHIP_VIDEO_MODEL_PREFIXES):
        return "A"
    return "UNKNOWN"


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
            for item in complexity_flags:
                s = str(item or "").strip().lower()
                if s:
                    norm_flags.add(s)
        elif isinstance(complexity_flags, dict):
            for k, v in complexity_flags.items():
                if v is True:
                    s = str(k or "").strip().lower()
                    if s:
                        norm_flags.add(s)
        else:
            return False, [f"UNDERPOWERED_MODEL_FOR_TASK: invalid complexity_flags type {type(complexity_flags).__name__}."], warnings

    eff_tier = ""
    if task_tier is not None and str(task_tier).strip():
        rt = str(task_tier).strip().upper()
        if rt in ("A", "TIER_A"):
            eff_tier = "A"
        elif rt in ("B", "TIER_B"):
            eff_tier = "B"
        elif rt in ("C", "TIER_C"):
            eff_tier = "C"
        else:
            return False, [f"UNDERPOWERED_MODEL_FOR_TASK: invalid task_tier {task_tier!r} (expected A/B/C)."], warnings

    m_tier = classify_video_model_tier(
        model,
        explicit_tier=(str(model_tier) if model_tier is not None else None),
        free_pool=free_pool,
    )
    matched_a = sorted(norm_flags & TIER_A_COMPLEXITY_FLAGS)
    matched_c = sorted(norm_flags & TIER_C_COMPLEXITY_FLAGS)
    matched_manual = sorted(norm_flags & STRONG_MANUAL_INTERACTION_FLAGS)

    if matched_manual and m_tier != "NON_AI" and not has_real_human_footage and not allow_tier_c_ai_video:
        errors.append(
            f"UNDERPOWERED_MODEL_FOR_TASK: strong manual physical interaction ({matched_manual}) without real human footage is forbidden on pure AI video ({model!r}); route directly to real-shot photo carousel or real-shoot + local motion."
        )
        return False, errors, warnings

    if eff_tier == "C" or matched_c:
        if m_tier == "NON_AI":
            return True, errors, warnings
        if m_tier == "B":
            errors.append(
                f"UNDERPOWERED_MODEL_FOR_TASK: Tier C complexity ({matched_c or ['task_tier=C']}) is forbidden on low-capability model {model!r}; route directly to real-shot carousel or real screen recording."
            )
            return False, errors, warnings
        if eff_tier == "C" and not allow_tier_c_ai_video:
            errors.append(
                f"UNDERPOWERED_MODEL_FOR_TASK: task_tier='C' mandates real-shot carousel or real screen recording; AI video model {model!r} blocked without allow_tier_c_ai_video=true."
            )
            return False, errors, warnings
        if matched_c and not allow_tier_c_ai_video:
            warnings.append(
                f"Tier C complexity flags {matched_c} on {model!r} carry high retry risk; prefer direct real-shot carousel or screen recording."
            )

    if eff_tier == "A" or matched_a:
        if m_tier == "NON_AI":
            return True, errors, warnings
        if m_tier == "B":
            errors.append(
                f"UNDERPOWERED_MODEL_FOR_TASK: Tier A complexity ({matched_a or ['task_tier=A']}) requires a flagship engine or direct fallback to real-shot/screen-rec; low-capability model {model!r} is blocked."
            )
            return False, errors, warnings

    return (len(errors) == 0), errors, warnings


def validate_live_model_probe(
    probe_source: object,
    *,
    required_models: list[str] | set[str] | None = None,
    max_age_hours: float = DEFAULT_LIVE_MODEL_PROBE_MAX_AGE_HOURS,
    now: dt.datetime | None = None,
    require_present: bool = False,
) -> tuple[bool, list[str]]:
    if probe_source is None or (isinstance(probe_source, str) and not probe_source.strip()):
        if require_present:
            return False, ["STALE_OR_MISSING_LIVE_MODEL_PROBE: missing live_model_probe snapshot."]
        return True, []
    probe_doc: dict[str, Any] | None = None
    if isinstance(probe_source, dict):
        probe_doc = probe_source
    elif isinstance(probe_source, (str, Path)):
        p = Path(probe_source)
        if not p.is_file():
            return False, [f"STALE_OR_MISSING_LIVE_MODEL_PROBE: file not found ({p})."]
        try:
            loaded = load_json_strict(p)
        except Exception as exc:
            return False, [f"STALE_OR_MISSING_LIVE_MODEL_PROBE: invalid JSON ({exc})."]
        if not isinstance(loaded, dict):
            return False, ["STALE_OR_MISSING_LIVE_MODEL_PROBE: probe must be a JSON object."]
        probe_doc = loaded
    else:
        return False, [f"STALE_OR_MISSING_LIVE_MODEL_PROBE: invalid probe type {type(probe_source).__name__}."]

    errors: list[str] = []
    ts_raw = (
        probe_doc.get("probed_at")
        or probe_doc.get("checked_at")
        or probe_doc.get("generated_at")
        or probe_doc.get("timestamp")
    )
    probed_dt: dt.datetime | None = None
    if isinstance(ts_raw, str) and ts_raw.strip():
        ts_s = ts_raw.strip()
        if ts_s.endswith("Z") or ts_s.endswith("z"):
            ts_s = ts_s[:-1] + "+00:00"
        try:
            probed_dt = dt.datetime.fromisoformat(ts_s)
            if probed_dt.tzinfo is None:
                probed_dt = probed_dt.replace(tzinfo=dt.timezone.utc)
            probed_dt = probed_dt.astimezone(dt.timezone.utc)
        except ValueError:
            probed_dt = None
    if probed_dt is None:
        errors.append("STALE_OR_MISSING_LIVE_MODEL_PROBE: missing or invalid probed_at ISO timestamp.")
    else:
        ref_now = (
            now.astimezone(dt.timezone.utc)
            if isinstance(now, dt.datetime) and now.tzinfo is not None
            else (now.replace(tzinfo=dt.timezone.utc) if isinstance(now, dt.datetime) else dt.datetime.now(dt.timezone.utc))
        )
        age_hours = (ref_now - probed_dt).total_seconds() / 3600.0
        if age_hours < -1.0:
            errors.append(f"STALE_OR_MISSING_LIVE_MODEL_PROBE: probed_at is in the future ({age_hours:.2f}h).")
        elif age_hours > float(max_age_hours):
            errors.append(f"STALE_OR_MISSING_LIVE_MODEL_PROBE: snapshot age {age_hours:.2f}h exceeds {max_age_hours}h limit.")

    raw_models = (
        probe_doc.get("models")
        if probe_doc.get("models") is not None
        else (
            probe_doc.get("available_models")
            if probe_doc.get("available_models") is not None
            else probe_doc.get("catalog")
        )
    )
    available: set[str] = set()
    if isinstance(raw_models, list):
        for item in raw_models:
            if isinstance(item, str) and item.strip():
                available.add(item.strip().lower())
            elif isinstance(item, dict):
                if item.get("available") is False or item.get("enabled") is False:
                    continue
                st = str(item.get("status") or "").strip().lower()
                if st in ("retired", "offline", "disabled", "deprecated", "unavailable"):
                    continue
                mid = str(item.get("id") or item.get("model") or item.get("slug") or item.get("name") or "").strip().lower()
                if mid:
                    available.add(mid)
    elif isinstance(raw_models, dict):
        for mk, mv in raw_models.items():
            tok = str(mk or "").strip().lower()
            if not tok:
                continue
            if isinstance(mv, dict):
                if mv.get("available") is False or mv.get("enabled") is False:
                    continue
                st = str(mv.get("status") or "").strip().lower()
                if st in ("retired", "offline", "disabled", "deprecated", "unavailable"):
                    continue
            elif mv is False:
                continue
            available.add(tok)

    if not available:
        errors.append("STALE_OR_MISSING_LIVE_MODEL_PROBE: models catalog is empty.")
    else:
        for req_m in required_models or []:
            nm = str(req_m or "").strip().lower()
            if not nm or classify_video_model_tier(nm) == "NON_AI":
                continue
            if nm not in available:
                errors.append(f"STALE_OR_MISSING_LIVE_MODEL_PROBE: chosen model {nm!r} not in live catalog.")
    return (len(errors) == 0), errors


def _char_advance_px(ch: str, font_size_px: float) -> float:
    if ch.isspace():
        return 0.30 * font_size_px
    eaw = unicodedata.east_asian_width(ch)
    if eaw in ("W", "F"):
        return 1.0 * font_size_px
    if ch in "ilI1.,;:'|!()[]":
        return 0.32 * font_size_px
    if "A" <= ch <= "Z":
        return 0.65 * font_size_px
    return 0.55 * font_size_px


def _estimate_wrapped_lines(text: str, font_size_px: float, max_width_px: float) -> int:
    if not text:
        return 1
    if font_size_px <= 0.0 or max_width_px <= 0.0:
        return max(1, text.count("\n") + 1)
    total_lines = 0
    for para in text.split("\n"):
        if not para:
            total_lines += 1
            continue
        tokens: list[tuple[str, bool]] = []
        buf: list[str] = []
        buf_space: bool | None = None
        for ch in para:
            is_sp = ch.isspace()
            is_wide = not is_sp and unicodedata.east_asian_width(ch) in ("W", "F")
            if is_wide:
                if buf:
                    tokens.append(("".join(buf), bool(buf_space)))
                    buf = []
                    buf_space = None
                tokens.append((ch, False))
            elif buf_space is None or buf_space == is_sp:
                buf.append(ch)
                buf_space = is_sp
            else:
                tokens.append(("".join(buf), bool(buf_space)))
                buf = [ch]
                buf_space = is_sp
        if buf:
            tokens.append(("".join(buf), bool(buf_space)))

        lines_in_para = 1
        cur_w = 0.0
        for tok, is_space in tokens:
            tok_w = sum(_char_advance_px(ch, font_size_px) for ch in tok)
            if is_space:
                if cur_w > 0.0:
                    cur_w += tok_w
                continue
            if cur_w == 0.0:
                if tok_w <= max_width_px + 1e-6:
                    cur_w = tok_w
                else:
                    extra = max(1, math.ceil(tok_w / max_width_px))
                    lines_in_para += extra - 1
                    rem = tok_w - (extra - 1) * max_width_px
                    cur_w = rem if rem > 0.0 else max_width_px
            elif cur_w + tok_w <= max_width_px + 1e-6:
                cur_w += tok_w
            else:
                lines_in_para += 1
                if tok_w <= max_width_px + 1e-6:
                    cur_w = tok_w
                else:
                    extra = max(1, math.ceil(tok_w / max_width_px))
                    lines_in_para += extra - 1
                    rem = tok_w - (extra - 1) * max_width_px
                    cur_w = rem if rem > 0.0 else max_width_px
        total_lines += lines_in_para
    return max(1, total_lines)


def _is_num(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def _is_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _safe_float(val: object) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        num = float(val)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _parse_fps_candidates(*candidates: object) -> float | None:
    for cand in candidates:
        if cand is None or isinstance(cand, bool):
            continue
        s = str(cand).strip()
        if not s or s.upper() == "N/A":
            continue
        try:
            if "/" in s:
                num_s, den_s = s.split("/", 1)
                num, den = int(num_s.strip()), int(den_s.strip())
                if den <= 0 or num <= 0:
                    continue
                val = num / den
            else:
                val = float(s)
            if math.isfinite(val) and val > 0:
                return val
        except (ValueError, ZeroDivisionError):
            continue
    return None


def _reject_json_constant(const: str) -> Any:
    raise ValueError(f"Non-standard JSON constant not allowed: {const}")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise ValueError(f"Duplicate JSON key detected: {k!r}")
        out[k] = v
    return out


def load_json_strict(text: str) -> Any:
    return json.loads(
        text,
        object_pairs_hook=_reject_duplicate_keys,
        parse_constant=_reject_json_constant,
    )


def _dump_json(payload: Any) -> str:
    return json.dumps(payload, ensure_ascii=False, indent=2, allow_nan=False)


def _has_mod(name: str) -> bool:
    return importlib.util.find_spec(name) is not None


def _probe_ffmpeg_filters(ffmpeg_bin: str | None) -> dict[str, bool]:
    out = {k: False for k in TARGET_FILTERS}
    if not ffmpeg_bin:
        return out
    try:
        res = subprocess.run(
            [ffmpeg_bin, "-hide_banner", "-filters"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            check=False,
        )
        blob = f"{res.stdout}\n{res.stderr}"
        for name in TARGET_FILTERS:
            if re.search(rf"^\s*[T.\w]{{2,}}\s+{re.escape(name)}\s", blob, re.MULTILINE):
                out[name] = True
    except Exception:
        pass
    return out


def _probe_pyav() -> dict[str, Any]:
    info: dict[str, Any] = {
        "available": False,
        "version": None,
        "filters": {k: False for k in TARGET_FILTERS},
    }
    if not _has_mod("av"):
        return info
    try:
        import av  # type: ignore

        info["available"] = True
        info["version"] = getattr(av, "__version__", "unknown")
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

        info["available"] = True
        info["version"] = getattr(PIL, "__version__", "unknown")
        supported = set(features.get_supported()) if hasattr(features, "get_supported") else set()
        info["raqm"] = bool(features.check("raqm")) if ("raqm" in supported or not supported) else False
        if "freetype2" in supported:
            info["freetype"] = bool(features.check("freetype2"))
        elif "freetype" in supported:
            info["freetype"] = bool(features.check("freetype"))
        else:
            info["freetype"] = hasattr(ImageFont, "truetype")
    except Exception:
        pass
    return info


def _probe_playwright_browser_light() -> bool:
    """Lightly check whether Playwright browser binaries appear installed without cold-launching Chromium."""
    candidates: list[Path] = []
    env_dir = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
    if env_dir and env_dir != "0":
        candidates.append(Path(env_dir))
    home = Path.home()
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA")
        if local_app:
            candidates.append(Path(local_app) / "ms-playwright")
        candidates.append(home / "AppData" / "Local" / "ms-playwright")
    elif sys.platform == "darwin":
        candidates.append(home / "Library" / "Caches" / "ms-playwright")
    else:
        candidates.append(home / ".cache" / "ms-playwright")

    for base in candidates:
        try:
            if base.is_dir():
                for child in base.iterdir():
                    if child.is_dir() and child.name.startswith(("chromium", "chromium_headless_shell")):
                        return True
        except OSError:
            continue

    return any(shutil.which(b) for b in ("chromium", "chromium-browser", "google-chrome", "msedge"))


def collect_env() -> dict[str, Any]:
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    node_bin = shutil.which("node")
    ffmpeg_filters = _probe_ffmpeg_filters(ffmpeg_bin)
    pyav = _probe_pyav()
    pillow = _probe_pillow()
    playwright_ok = _has_mod("playwright")
    playwright_browser_ok = _probe_playwright_browser_light() if playwright_ok else False
    numpy_ok = _has_mod("numpy")
    faster_whisper_ok = _has_mod("faster_whisper")
    scenedetect_ok = _has_mod("scenedetect")

    has_ass_anywhere = bool(
        (ffmpeg_bin and ffmpeg_filters.get("ass") and ffmpeg_filters.get("subtitles"))
        or (pyav["available"] and pyav["filters"].get("ass"))
    )

    if pillow["available"] and pillow["freetype"]:
        latin_cjk_vi_primary = "pillow_rgba"
        latin_cjk_vi_fallback = "libass" if has_ass_anywhere else "manual_cue_only"
    elif has_ass_anywhere:
        latin_cjk_vi_primary = "libass"
        latin_cjk_vi_fallback = "manual_cue_only"
    else:
        latin_cjk_vi_primary = "manual_cue_only"
        latin_cjk_vi_fallback = "manual_cue_only"

    complex_candidates: list[str] = []
    if pillow["available"] and pillow["raqm"]:
        complex_candidates.append("pillow_raqm")
    if has_ass_anywhere:
        complex_candidates.append("libass")
    if playwright_ok and playwright_browser_ok:
        complex_candidates.append("chromium_png")

    if complex_candidates:
        complex_primary = complex_candidates[0]
        complex_status = "DETECTED_UNVERIFIED"
    elif playwright_ok:
        complex_candidates.append("chromium_png")
        complex_primary = "chromium_png"
        complex_status = "REQUIRES_PLAYWRIGHT_BROWSER_OR_FAIL_CLOSED"
    elif node_bin:
        complex_candidates.append("remotion")
        complex_primary = "remotion"
        complex_status = "REQUIRES_REMOTION_PROJECT_OR_FAIL_CLOSED"
    else:
        complex_primary = "manual_cue_only"
        complex_status = "BLOCKED_NO_COMPLEX_SHAPER"

    probe_backend = "pyav" if pyav["available"] else ("ffmpeg_cli" if (ffmpeg_bin and ffprobe_bin) else "none")

    return {
        "python_version": platform.python_version(),
        "platform": sys.platform,
        "probe_backend": probe_backend,
        "ffmpeg_bin": ffmpeg_bin,
        "ffprobe_bin": ffprobe_bin,
        "ffmpeg_filters": ffmpeg_filters,
        "pyav": pyav,
        "pillow": pillow,
        "optional_tools": {
            "numpy": numpy_ok,
            "playwright": playwright_ok,
            "playwright_browser_detected": playwright_browser_ok,
            "faster_whisper": faster_whisper_ok,
            "scenedetect": scenedetect_ok,
            "node": bool(node_bin),
        },
        "caption_routing": {
            "apply_before_overlays": True,
            "latin_cjk_vi": {
                "primary": latin_cjk_vi_primary,
                "fallback": latin_cjk_vi_fallback,
                "vietnamese_normalization": "NFC",
                "vietnamese_min_line_height": 1.30,
            },
            "complex_rtl_thai": {
                "status": complex_status,
                "primary": complex_primary,
                "available_chain": complex_candidates,
                "fail_closed": True,
                "thai_min_line_height": 1.35,
                "commercial_license_note": "Prefer HTML/CSS + headless Chromium + PyAV ($0, license-free); Remotion requires a commercial license for teams >3 people.",
            },
        },
    }


def _parse_version_tuple(ver: object) -> tuple[int, ...] | None:
    if not isinstance(ver, str) or ver not in VALID_SCHEMA_VERSIONS:
        return None
    return tuple(int(p) for p in ver.split("."))


def _is_safe_relative_path(raw: object) -> bool:
    if not isinstance(raw, str) or not raw.strip():
        return False
    p = raw.strip()
    if re.match(r"^[A-Za-z]:", p) or p.startswith(("/", "\\")):
        return False
    parts = re.split(r"[\\/]+", p)
    return ".." not in parts


def _merge_ranges(ranges: list[tuple[float, float]]) -> list[tuple[float, float]]:
    if not ranges:
        return []
    ordered = sorted(ranges)
    merged = [ordered[0]]
    for s, e in ordered[1:]:
        ps, pe = merged[-1]
        if s <= pe + 1e-6:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))
    return merged


def analyze_assembly_spec(spec: object, *, allow_post_exec: bool = False) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    timeline: list[dict[str, Any]] = []

    if not isinstance(spec, dict):
        return {
            "valid": False,
            "errors": ["assembly_spec root must be a JSON object."],
            "warnings": warnings,
            "total_dur_s": 0.0,
            "total_frames": 0,
            "fps": None,
            "timeline": timeline,
        }

    mp_val = spec.get("motion_profile")
    if mp_val is not None and (not isinstance(mp_val, str) or mp_val not in VALID_MOTION_PROFILES):
        errors.append(
            f"motion_profile must be one of {sorted(VALID_MOTION_PROFILES)}, got {mp_val!r}."
        )

    schema_ver = spec.get("schema_version")
    ver_tuple = _parse_version_tuple(schema_ver)
    if ver_tuple is None:
        errors.append(f"schema_version must be one of {sorted(VALID_SCHEMA_VERSIONS)}, got {schema_ver!r}.")
        ver_tuple = (1, 0)
        schema_ver_str = str(schema_ver)
    else:
        schema_ver_str = str(schema_ver)

    if "delivery_meta" in spec and spec.get("delivery_meta") is not None and not isinstance(spec.get("delivery_meta"), dict):
        errors.append("delivery_meta must be a JSON object when provided.")

    audio_mode = spec.get("audio_mode")
    if ver_tuple >= (1, 1):
        if not isinstance(audio_mode, str) or audio_mode not in VALID_AUDIO_MODES:
            errors.append(
                f"schema_version {schema_ver_str} requires audio_mode in {sorted(VALID_AUDIO_MODES)}, got {audio_mode!r}."
            )
    elif audio_mode is not None:
        if not isinstance(audio_mode, str) or audio_mode not in VALID_AUDIO_MODES:
            errors.append(f"audio_mode must be in {sorted(VALID_AUDIO_MODES)}, got {audio_mode!r}.")

    out = spec.get("output")
    width = out.get("width") if isinstance(out, dict) else None
    height = out.get("height") if isinstance(out, dict) else None
    fps = out.get("fps") if isinstance(out, dict) else None
    if not isinstance(out, dict):
        errors.append("output must be a JSON object.")
    if not _is_int(width) or width <= 0 or not _is_int(height) or height <= 0:
        errors.append("output.width and output.height must be positive integers.")
        width_val = 1080
        height_val = 1920
    else:
        width_val = width
        height_val = height
        if width_val * 16 == height_val * 9 and (width_val < 720 or height_val < 1280):
            errors.append(f"9:16 output resolution {width_val}x{height_val} is below minimum 720x1280.")

    if not _is_int(fps) or fps not in VALID_FPS:
        errors.append(f"output.fps must be one of {sorted(VALID_FPS)}, got {fps!r}.")
        fps_calc = 24
        fps_valid = False
    else:
        fps_calc = fps
        fps_valid = True

    caption_renderer: str | None = None
    if isinstance(out, dict):
        fp = out.get("fps_policy")
        if fp is not None:
            if not isinstance(fp, str) or fp not in VALID_FPS_POLICIES:
                errors.append(f"output.fps_policy must be in {sorted(VALID_FPS_POLICIES)}, got {fp!r}.")
            elif fps_valid:
                if fp == "native_24_cfr" and fps_calc != 24:
                    errors.append(f"output.fps_policy='native_24_cfr' requires output.fps=24, got {fps_calc}.")
                elif fp == "live_action_30_cfr" and fps_calc != 30:
                    errors.append(f"output.fps_policy='live_action_30_cfr' requires output.fps=30, got {fps_calc}.")
        cr = out.get("caption_renderer")
        if cr is not None:
            if not isinstance(cr, str) or cr not in VALID_CAPTION_RENDERERS:
                errors.append(f"output.caption_renderer must be in {sorted(VALID_CAPTION_RENDERERS)}, got {cr!r}.")
            else:
                caption_renderer = cr

    optics = spec.get("optics_profile")
    if (
        not isinstance(optics, dict)
        or optics.get("apply_before_overlays") is not True
        or optics.get("disable_artificial_sharpen") is not True
    ):
        errors.append("optics_profile must set apply_before_overlays=true and disable_artificial_sharpen=true.")

    segs = spec.get("segments")
    cum_t = Fraction(0)
    total_frames = 0
    seen_seg_ids: set[str] = set()
    seg_records: list[dict[str, Any]] = []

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
                if sid in seen_seg_ids:
                    errors.append(f"Duplicate segments seg_id '{sid}'.")
                seen_seg_ids.add(sid)

            if not _is_safe_relative_path(seg.get("path")):
                errors.append(f"segments[{idx}] ({sid}).path must be a non-empty relative path without '..' or drive letters.")

            in_s = seg.get("in_s")
            if in_s is not None and (not _is_num(in_s) or float(in_s) < 0):
                errors.append(f"segments[{idx}] ({sid}).in_s must be >= 0, got {in_s!r}.")

            dur_s = seg.get("dur_s")
            speed = seg.get("speed")
            if not _is_num(dur_s) or float(dur_s) <= 0:
                errors.append(f"segments[{idx}] ({sid}) dur_s must be > 0, got {dur_s!r}.")
                continue

            spd_valid = _is_num(speed) and (0.90 <= float(speed) <= 1.10)
            if not spd_valid:
                errors.append(f"segments[{idx}] ({sid}) speed must be within [0.90, 1.10], got {speed!r}.")
            spd_val = float(speed) if _is_num(speed) else 1.0

            src_dur = seg.get("source_duration_s")
            if src_dur is not None:
                if not _is_num(src_dur) or float(src_dur) <= 0:
                    errors.append(f"segments[{idx}] ({sid}).source_duration_s must be > 0.")
                else:
                    in_val = float(in_s) if _is_num(in_s) else 0.0
                    consumed = in_val + float(dur_s) * spd_val
                    if consumed > float(src_dur) + 1e-6:
                        errors.append(
                            f"segments[{idx}] ({sid}) in_s + dur_s*speed ({consumed:.3f}s) exceeds source_duration_s ({float(src_dur):.3f}s)."
                        )

            stype = seg.get("source_type")
            if ver_tuple >= (1, 1):
                if not isinstance(stype, str) or stype not in VALID_SEGMENT_SOURCE_TYPES:
                    errors.append(
                        f"segments[{idx}] ({sid}).source_type must be in {sorted(VALID_SEGMENT_SOURCE_TYPES)}, got {stype!r}."
                    )
            elif stype is not None:
                if not isinstance(stype, str) or stype not in VALID_SEGMENT_SOURCE_TYPES:
                    errors.append(
                        f"segments[{idx}] ({sid}).source_type must be in {sorted(VALID_SEGMENT_SOURCE_TYPES)}, got {stype!r}."
                    )
            fi = seg.get("frame_interp")
            if fi is not None and (not isinstance(fi, str) or fi not in VALID_FRAME_INTERP):
                errors.append(f"segments[{idx}] ({sid}) frame_interp must be in {sorted(VALID_FRAME_INTERP)}, got {fi!r}.")
            if stype == "web_recording":
                if fi == "rife_quarantine":
                    errors.append(f"segments[{idx}] ({sid}) web_recording cannot set frame_interp='rife_quarantine'.")
                if _is_num(speed) and float(speed) < 1.0:
                    warnings.append(
                        f"segments[{idx}] ({sid}) web_recording sets speed={spd_val} < 1.0 (avoid slowing down screen recordings)."
                    )

            if seg.get("transition_out") is not None and ver_tuple >= (1, 1):
                warnings.append(
                    f"segments[{idx}] ({sid}) sets transition_out; schema 1.1 prefers single-sided transition_in on the following segment."
                )

            d_frac = Fraction(str(float(dur_s)))
            next_t = cum_t + d_frac
            out_t0 = round(float(cum_t), 6)
            out_t1 = round(float(next_t), 6)
            f0 = int(round(cum_t * fps_calc))
            f1 = int(round(next_t * fps_calc))
            f_cnt = f1 - f0
            if f_cnt <= 0:
                errors.append(f"segments[{idx}] ({sid}) maps to non-positive frame count ({f_cnt}) at {fps_calc}fps.")

            rec = {
                "seg_id": sid,
                "out_t0": out_t0,
                "out_t1": out_t1,
                "dur_s": float(dur_s),
                "speed": spd_val,
                "src_consumed_s": round(float(dur_s) * spd_val, 6),
                "frame_start": f0,
                "frame_end": f1,
                "frame_count": f_cnt,
            }
            timeline.append(rec)
            seg_records.append(
                {
                    "idx": idx,
                    "seg_id": sid,
                    "source_type": stype,
                    "out_t0": out_t0,
                    "out_t1": out_t1,
                    "transition_in": seg.get("transition_in"),
                    "prev_transition_out": segs[idx - 1].get("transition_out") if idx > 0 and isinstance(segs[idx - 1], dict) else None,
                }
            )
            cum_t = next_t
            total_frames = f1

            if idx + 1 < len(segs) and isinstance(segs[idx + 1], dict):
                t_out = seg.get("transition_out")
                t_in = segs[idx + 1].get("transition_in")
                if t_out is not None and t_in is not None and str(t_out) != str(t_in):
                    errors.append(
                        f"Boundary conflict between {sid}.transition_out ({t_out!r}) and "
                        f"{segs[idx + 1].get('seg_id', f'SEG_{idx + 2:02d}')}.transition_in ({t_in!r})."
                    )

    total_dur_s = round(float(cum_t), 6)

    has_web_recording = any(sr.get("source_type") == "web_recording" for sr in seg_records)
    if (
        has_web_recording
        and height_val > width_val
        and width_val * 16 != height_val * 9
        and (width_val < 720 or height_val < 1280)
    ):
        warnings.append(
            f"Portrait non-9:16 web_recording resolution {width_val}x{height_val} is below 720x1280 "
            "(capture mobile web recordings at >=2x DPR such as 780x1688 or 1170x2532)."
        )

    exempts = spec.get("static_exempt_ranges")
    valid_exempt_tuples: list[tuple[float, float]] = []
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
                    errors.append(
                        f"static_exempt_ranges[{idx}] ({et0}..{et1}) out of valid timeline bounds [0, {total_dur_s}]."
                    )
                    continue
                valid_exempt_tuples.append((et0, et1))

                for sr in seg_records:
                    if sr["idx"] == 0:
                        continue
                    starts_at = abs(sr["out_t0"] - et0) <= 1e-3
                    inside_ex = (et0 + 1e-3) < sr["out_t0"] < (et1 - 1e-3)
                    if starts_at or inside_ex:
                        t_in = sr["transition_in"]
                        prev_out = sr["prev_transition_out"]
                        if (t_in is not None and str(t_in) != "hard_cut_0f") or (
                            prev_out is not None and str(prev_out) != "hard_cut_0f"
                        ):
                            errors.append(
                                f"Segment '{sr['seg_id']}' entering static_exempt_ranges[{idx}] ({et0}..{et1}) "
                                f"must use 'hard_cut_0f' (got transition_in={t_in!r}, prev.transition_out={prev_out!r})."
                            )

            if valid_exempt_tuples and total_dur_s > 0:
                merged = _merge_ranges(valid_exempt_tuples)
                exempt_total = sum(e - s for s, e in merged)
                if exempt_total >= total_dur_s - 1e-6:
                    errors.append(
                        f"static_exempt_ranges covers full timeline ({exempt_total:.3f}s >= {total_dur_s:.3f}s); full-clip exemption is forbidden."
                    )
                elif seg_records:
                    if len(valid_exempt_tuples) > 1:
                        errors.append("static_exempt_ranges allows at most one standalone terminal static card range.")
                    else:
                        et0, et1 = valid_exempt_tuples[0]
                        if (et1 - et0) > 3.0 + 1e-6:
                            errors.append(
                                f"static_exempt_ranges[0] ({et0}..{et1}) duration {et1 - et0:.3f}s exceeds 3.0s standalone static card limit."
                            )
                        sr_last = seg_records[-1]
                        if sr_last["idx"] == 0 or abs(sr_last["out_t0"] - et0) > 1e-3 or abs(sr_last["out_t1"] - et1) > 1e-3:
                            errors.append(
                                f"static_exempt_ranges[0] ({et0}..{et1}) must align strictly to standalone terminal static card segment '{sr_last['seg_id']}' ({sr_last['out_t0']}..{sr_last['out_t1']})."
                            )
                        elif sr_last.get("source_type") not in VALID_STATIC_CARD_SOURCE_TYPES:
                            errors.append(
                                f"static_exempt_ranges[0] cannot exempt non-static segment '{sr_last['seg_id']}' (source_type={sr_last.get('source_type')!r}); allowed={sorted(VALID_STATIC_CARD_SOURCE_TYPES)}."
                            )
                        else:
                            t_in = sr_last["transition_in"]
                            prev_out = sr_last["prev_transition_out"]
                            if not (t_in == "hard_cut_0f" or (t_in is None and prev_out == "hard_cut_0f")):
                                errors.append(
                                    f"Terminal static card '{sr_last['seg_id']}' in static_exempt_ranges[0] must explicitly declare 'hard_cut_0f'."
                                )

    static_segs = [sr for sr in seg_records if sr.get("source_type") in VALID_STATIC_CARD_SOURCE_TYPES]
    if static_segs:
        if len(static_segs) > 1:
            errors.append(
                f"At most one standalone terminal static card segment is allowed (found {len(static_segs)}: "
                f"{[sr['seg_id'] for sr in static_segs]})."
            )
        last_idx = len(seg_records) - 1
        for sr in static_segs:
            s_dur = sr["out_t1"] - sr["out_t0"]
            if s_dur > 3.0 + 1e-6:
                errors.append(
                    f"Static card segment '{sr['seg_id']}' duration {s_dur:.3f}s exceeds 3.0s standalone static card limit."
                )
            if sr["idx"] == 0 or sr["idx"] != last_idx:
                errors.append(
                    f"Static card segment '{sr['seg_id']}' must be in terminal position (idx={sr['idx']}, last={last_idx}, must be > 0)."
                )
            else:
                t_in = sr["transition_in"]
                prev_out = sr["prev_transition_out"]
                if not (t_in == "hard_cut_0f" or (t_in is None and prev_out == "hard_cut_0f")):
                    errors.append(
                        f"Terminal static card segment '{sr['seg_id']}' must explicitly declare 'hard_cut_0f'."
                    )
            has_matching_exempt = any(
                abs(sr["out_t0"] - et0) <= 1e-3 and abs(sr["out_t1"] - et1) <= 1e-3
                for et0, et1 in valid_exempt_tuples
            )
            if not has_matching_exempt:
                if ver_tuple >= (1, 1):
                    errors.append(
                        f"schema_version {schema_ver_str} requires a matching static_exempt_ranges entry for static card "
                        f"'{sr['seg_id']}' ({sr['out_t0']}..{sr['out_t1']})."
                    )
                else:
                    warnings.append(
                        f"Static card '{sr['seg_id']}' ({sr['out_t0']}..{sr['out_t1']}) has no matching static_exempt_ranges entry."
                    )

    is_9x16 = width_val * 16 == height_val * 9
    if height_val <= width_val or (audio_mode == "silent_pdp" and width_val * 4 == height_val * 3):
        max_allowed_w = math.floor(width_val * 0.88)
    else:
        max_allowed_w = math.floor(width_val * 868 / 1080)
    overlays_raw = spec.get("overlays")
    if "overlays" in spec:
        if not isinstance(overlays_raw, list):
            errors.append("overlays must be a list.")
        else:
            active_anchor_spans: list[tuple[str, str, float, float]] = []
            for idx, ov in enumerate(overlays_raw):
                if not isinstance(ov, dict):
                    errors.append(f"overlays[{idx}] must be an object, got {type(ov).__name__}.")
                    continue
                oid = str(ov.get("id") or f"OVERLAY_{idx + 1:02d}")
                t0, t1 = ov.get("t0"), ov.get("t1")
                t_valid = _is_num(t0) and _is_num(t1) and float(t0) >= 0 and float(t1) > float(t0)
                if not t_valid:
                    errors.append(f"overlay '{oid}' must have 0 <= t0 < t1, got {t0!r}..{t1!r}.")
                elif total_dur_s > 0 and float(t1) > total_dur_s + 1e-6:
                    errors.append(f"overlay '{oid}' t1 ({t1}) exceeds total timeline duration ({total_dur_s}s).")

                enabled_raw = ov.get("enabled", True)
                if "enabled" in ov and not isinstance(enabled_raw, bool):
                    errors.append(f"overlay '{oid}' enabled must be a boolean, got {enabled_raw!r}.")
                is_enabled = enabled_raw is not False

                ov_style = ov.get("style")
                if "style" in ov and ov_style is not None:
                    if not isinstance(ov_style, str) or not ov_style.strip():
                        errors.append(f"overlay '{oid}' style must be a non-empty string, got {ov_style!r}.")

                flb_raw = ov.get("full_line_backing")
                if "full_line_backing" in ov and flb_raw is not None and not isinstance(flb_raw, bool):
                    errors.append(f"overlay '{oid}' full_line_backing must be a boolean, got {flb_raw!r}.")

                aw_raw = ov.get("auto_wrap")
                if "auto_wrap" in ov and aw_raw is not None and not isinstance(aw_raw, bool):
                    errors.append(f"overlay '{oid}' auto_wrap must be a boolean, got {aw_raw!r}.")

                fsize = ov.get("font_size_px")
                if "font_size_px" in ov and fsize is not None and (not _is_num(fsize) or float(fsize) <= 0):
                    errors.append(f"overlay '{oid}' font_size_px ({fsize!r}) must be a positive finite number.")

                effective_max_w = max_allowed_w
                smp = ov.get("safe_margin_pct")
                if smp is not None:
                    if not _is_num(smp) or float(smp) < 5.0 or float(smp) > 40.0:
                        errors.append(
                            f"overlay '{oid}' safe_margin_pct ({smp!r}) must be in [5, 40] so left+right margins leave >=20% usable width."
                        )
                    else:
                        margin_usable_w = math.floor(width_val * (1.0 - 2.0 * float(smp) / 100.0))
                        if margin_usable_w <= 0:
                            errors.append(
                                f"overlay '{oid}' safe_margin_pct ({smp!r}) leaves no usable horizontal width on width={width_val}."
                            )
                        else:
                            effective_max_w = min(max_allowed_w, margin_usable_w)

                mw = ov.get("max_width_px")
                if mw is not None:
                    if not _is_num(mw) or float(mw) <= 0 or float(mw) > effective_max_w:
                        errors.append(f"overlay '{oid}' max_width_px ({mw!r}) must be in (0, {effective_max_w}].")

                if "y_px" in ov and ov.get("y_px") is not None:
                    yp = ov.get("y_px")
                    if not _is_num(yp) or not (0 <= float(yp) < height_val):
                        errors.append(f"overlay '{oid}' y_px ({yp!r}) must be within [0, {height_val}).")
                    elif is_enabled:
                        if is_9x16:
                            y_min_safe = math.ceil(height_val * 156 / 1920)
                            y_max_safe = math.floor(height_val * 0.80)
                            aspect_tag = "9:16"
                        elif height_val > width_val:
                            y_min_safe = math.ceil(height_val * 0.05)
                            y_max_safe = math.floor(height_val * 0.88)
                            aspect_tag = f"{width_val}x{height_val} portrait"
                        else:
                            y_min_safe = math.ceil(height_val * 0.05)
                            y_max_safe = math.floor(height_val * 0.90)
                            aspect_tag = f"{width_val}x{height_val}"
                        if not (y_min_safe <= float(yp) <= y_max_safe):
                            errors.append(
                                f"overlay '{oid}' {aspect_tag} y_px ({yp!r}) violates vertical safe zone [{y_min_safe}, {y_max_safe}]."
                            )
                        else:
                            est_fsize = float(fsize) if _is_num(fsize) and float(fsize) > 0 else (
                                64.0
                                if ov_style in ("native_outline", "bold_callout_badge", "dual_layer_cta_card")
                                else 0.0
                            )
                            if est_fsize > 0:
                                wrap_w = float(mw) if (_is_num(mw) and float(mw) > 0) else float(effective_max_w)
                                if ov_style == "dual_layer_cta_card":
                                    hl_lines = _estimate_wrapped_lines(str(ov.get("headline") or ""), est_fsize, wrap_w)
                                    btn_lines = _estimate_wrapped_lines(str(ov.get("button_text") or ""), est_fsize, wrap_w)
                                    est_lines = max(2, hl_lines + btn_lines)
                                else:
                                    est_lines = _estimate_wrapped_lines(str(ov.get("text") or ""), est_fsize, wrap_w)
                                est_bottom = float(yp) + est_fsize * 1.2 * est_lines
                                if est_bottom > y_max_safe + 1e-6:
                                    errors.append(
                                        f"overlay '{oid}' {aspect_tag} bottom ({est_bottom:.1f}px, ~{est_lines} lines) overflows vertical safe zone ceiling {y_max_safe}px."
                                    )

                is_cta_style = ov_style == "dual_layer_cta_card"
                if is_enabled and not is_cta_style:
                    if isinstance(ov_style, str) and ov_style.strip().lower() in FORBIDDEN_NON_CTA_OVERLAY_STYLES:
                        errors.append(
                            f"overlay '{oid}' non-CTA subtitle forbids dark box style {ov_style!r}; use 'native_outline' or 'none'."
                        )
                    if flb_raw is True:
                        errors.append(
                            f"overlay '{oid}' non-CTA subtitle forbids full_line_backing=true; use 'native_outline' with full_line_backing=false."
                        )

                is_cta_enabled = is_cta_style and is_enabled
                if ov_style in ("native_outline", "bold_callout_badge") or is_cta_enabled:
                    if aw_raw is not True or not _is_num(mw) or float(mw) <= 0 or float(mw) > effective_max_w:
                        errors.append(
                            f"overlay '{oid}' {ov_style} must set auto_wrap=true and 0 < max_width_px <= {effective_max_w}."
                        )
                if is_cta_enabled:
                    scrim = ov.get("backdrop_scrim")
                    if scrim is None:
                        if ver_tuple >= (1, 1):
                            errors.append(f"overlay '{oid}' enabled dual_layer_cta_card requires backdrop_scrim.")
                        else:
                            warnings.append(f"overlay '{oid}' enabled dual_layer_cta_card omits backdrop_scrim.")
                    elif isinstance(scrim, str):
                        if not scrim.strip():
                            errors.append(f"overlay '{oid}' backdrop_scrim string must be non-empty.")
                    elif isinstance(scrim, dict):
                        if scrim.get("enabled") is not True:
                            errors.append(f"overlay '{oid}' backdrop_scrim.enabled must be true.")
                        if "opacity" in scrim and scrim.get("opacity") is not None:
                            op = scrim.get("opacity")
                            if not _is_num(op) or not (0.60 <= float(op) <= 1.0):
                                errors.append(f"overlay '{oid}' backdrop_scrim.opacity ({op!r}) must be in [0.60, 1.0].")
                    else:
                        errors.append(f"overlay '{oid}' backdrop_scrim must be an object or non-empty string.")

                if caption_renderer == "pillow_rgba" and ov.get("enabled", True) is not False:
                    text_blob = " ".join(str(ov.get(k, "") or "") for k in ("text", "headline", "button_text"))
                    if COMPLEX_SCRIPT_RE.search(text_blob):
                        errors.append(
                            f"overlay '{oid}' contains Arabic/Thai complex script incompatible with explicit caption_renderer='pillow_rgba'."
                        )

                if ov.get("enabled", True) is not False and t_valid:
                    anchor = ov.get("safe_zone_anchor")
                    if isinstance(anchor, str) and anchor.strip():
                        for prev_id, prev_anc, pt0, pt1 in active_anchor_spans:
                            if prev_anc == anchor and max(float(t0), pt0) < min(float(t1), pt1) - 1e-6:
                                warnings.append(
                                    f"Enabled overlays '{prev_id}' and '{oid}' share safe_zone_anchor='{anchor}' with overlapping times."
                                )
                        active_anchor_spans.append((oid, anchor, float(t0), float(t1)))

    am = spec.get("audio_mix")
    if not isinstance(am, dict):
        errors.append("audio_mix must be an object.")
    else:
        wchk = am.get("whisper_phantom_speech_checked")
        if wchk is not None and not isinstance(wchk, bool):
            errors.append("audio_mix.whisper_phantom_speech_checked must be a boolean when provided.")

        lm = am.get("loudness_mode")
        if lm is not None and (not isinstance(lm, str) or lm not in VALID_LOUDNESS_MODES):
            errors.append(f"audio_mix.loudness_mode must be in {sorted(VALID_LOUDNESS_MODES)}, got {lm!r}.")

        if audio_mode != "silent_pdp":
            sr = am.get("sample_rate")
            if sr is not None and (not _is_int(sr) or sr != 48000):
                errors.append(f"audio_mix.sample_rate must be 48000 Hz, got {sr!r}.")
            ch = am.get("channels")
            if ch is not None and (not _is_int(ch) or ch not in (1, 2)):
                errors.append(f"audio_mix.channels must be 1 or 2, got {ch!r}.")

        has_lufs = "target_lufs_i" in am and am.get("target_lufs_i") is not None
        has_rms = "target_rms_dbfs" in am and am.get("target_rms_dbfs") is not None
        if has_lufs and has_rms:
            errors.append("audio_mix cannot set both target_lufs_i and target_rms_dbfs (choose one loudness target).")
        if has_lufs:
            lufs = am.get("target_lufs_i")
            if not _is_num(lufs) or not (-18.0 <= float(lufs) <= -13.0):
                errors.append(f"audio_mix.target_lufs_i must be within [-18.0, -13.0], got {lufs!r}.")
        if ver_tuple >= (1, 1) and audio_mode != "silent_pdp" and not has_lufs:
            errors.append("schema 1.1 requires audio_mix.target_lufs_i unless audio_mode='silent_pdp'.")
        if audio_mode != "silent_pdp":
            tp = am.get("true_peak_ceiling_dbtp")
            if not _is_num(tp) or float(tp) > -2.0:
                errors.append(f"audio_mix.true_peak_ceiling_dbtp must be <= -2.0, got {tp!r}.")
            if "pre_encode_true_peak_ceiling_dbtp" in am and am.get("pre_encode_true_peak_ceiling_dbtp") is not None:
                pre_tp = am.get("pre_encode_true_peak_ceiling_dbtp")
                if not _is_num(pre_tp) or float(pre_tp) > -3.5:
                    errors.append(
                        f"audio_mix.pre_encode_true_peak_ceiling_dbtp must be finite and <= -3.5, got {pre_tp!r}."
                    )
            if "room_tone_dbfs" in am and am.get("room_tone_dbfs") is not None:
                rt = am.get("room_tone_dbfs")
                if not _is_num(rt) or not (-62.0 <= float(rt) <= -40.0):
                    errors.append(f"audio_mix.room_tone_dbfs must be within [-62.0, -40.0] dBFS, got {rt!r}.")
                elif not (-56.0 <= float(rt) <= -48.0):
                    warnings.append(f"audio_mix.room_tone_dbfs ({rt} dBFS) is outside recommended [-56.0, -48.0] dBFS window.")

        fi_list = am.get("foley_inserts")
        if fi_list is not None:
            if not isinstance(fi_list, list):
                errors.append("audio_mix.foley_inserts must be a list.")
            else:
                for idx, item in enumerate(fi_list):
                    if not isinstance(item, dict) or not _is_num(item.get("at_s")):
                        errors.append(f"audio_mix.foley_inserts[{idx}] must be an object with numeric at_s.")
                    elif float(item["at_s"]) < 0 or (total_dur_s > 0 and float(item["at_s"]) > total_dur_s + 1e-6):
                        errors.append(
                            f"audio_mix.foley_inserts[{idx}].at_s ({item['at_s']}) out of timeline bounds [0, {total_dur_s}]."
                        )

        tap_times = am.get("soft_tap_times_s")
        if tap_times is not None:
            if not isinstance(tap_times, list):
                errors.append("audio_mix.soft_tap_times_s must be a list.")
            else:
                for idx, t in enumerate(tap_times):
                    if not _is_num(t) or float(t) < 0 or (total_dur_s > 0 and float(t) > total_dur_s + 1e-6):
                        errors.append(
                            f"audio_mix.soft_tap_times_s[{idx}] ({t!r}) out of timeline bounds [0, {total_dur_s}]."
                        )

    if "qa_contact_sheet" in spec and spec.get("qa_contact_sheet") is not None:
        qcs = spec.get("qa_contact_sheet")
        if not isinstance(qcs, dict):
            errors.append("qa_contact_sheet must be an object.")
        else:
            if "tile_gap_px" in qcs:
                gap = qcs["tile_gap_px"]
                if not _is_int(gap) or gap < 0:
                    errors.append("qa_contact_sheet.tile_gap_px must be a non-negative integer.")
                elif gap == 0:
                    warnings.append("qa_contact_sheet.tile_gap_px is 0 (recommended default: 6 to avoid cross-tile bleed).")
            if "sample_action_timestamps_s" in qcs and qcs.get("sample_action_timestamps_s") is not None:
                stamps = qcs.get("sample_action_timestamps_s")
                if not isinstance(stamps, list):
                    errors.append("qa_contact_sheet.sample_action_timestamps_s must be a list.")
                else:
                    for idx, ts in enumerate(stamps):
                        if not _is_num(ts) or float(ts) < 0 or (total_dur_s > 0 and float(ts) > total_dur_s + 1e-6):
                            errors.append(
                                f"qa_contact_sheet.sample_action_timestamps_s[{idx}] ({ts!r}) out of timeline bounds [0, {total_dur_s}]."
                            )

    spec_model = str(spec.get("primary_video_model") or spec.get("model") or "").strip()
    spec_flags = spec.get("complexity_flags")
    spec_tier = spec.get("task_tier") or spec.get("complexity_tier")
    spec_model_tier = spec.get("model_tier")
    spec_free = bool(spec.get("free_pool") is True)
    spec_allow_c = bool(spec.get("allow_tier_c_ai_video") is True)
    spec_real_human = bool(spec.get("has_real_human_footage") is True)
    used_ai_models: set[str] = set()
    if spec_model and classify_video_model_tier(spec_model) != "NON_AI":
        used_ai_models.add(spec_model.lower())
    if (spec_flags is not None or spec_tier is not None) and spec_model:
        cap_ok, cap_errs, cap_warns = check_model_capability_match(
            spec_model,
            complexity_flags=spec_flags,
            task_tier=spec_tier,
            model_tier=spec_model_tier,
            free_pool=spec_free,
            allow_tier_c_ai_video=spec_allow_c,
            has_real_human_footage=spec_real_human,
        )
        errors.extend(cap_errs)
        warnings.extend(cap_warns)

    segs_for_cap = spec.get("segments")
    if isinstance(segs_for_cap, list):
        for s_idx, seg in enumerate(segs_for_cap):
            if not isinstance(seg, dict):
                continue
            st_seg = str(seg.get("source_type") or "").strip().lower()
            seg_model = str(seg.get("model") or (spec_model if st_seg == "ai_clip" else "")).strip()
            if st_seg in NON_AI_VIDEO_SOURCES and not seg.get("model"):
                continue
            if seg_model and classify_video_model_tier(seg_model) != "NON_AI":
                used_ai_models.add(seg_model.lower())
            seg_flags = seg.get("complexity_flags") if seg.get("complexity_flags") is not None else spec_flags
            seg_tier = seg.get("task_tier") or seg.get("complexity_tier") or spec_tier
            if seg_model and (seg_flags is not None or seg_tier is not None):
                c_ok, c_errs, c_warns = check_model_capability_match(
                    seg_model,
                    complexity_flags=seg_flags,
                    task_tier=seg_tier,
                    model_tier=seg.get("model_tier") or spec_model_tier,
                    free_pool=bool(seg.get("free_pool") is True or spec_free),
                    allow_tier_c_ai_video=bool(seg.get("allow_tier_c_ai_video") is True or spec_allow_c),
                    has_real_human_footage=bool(seg.get("has_real_human_footage") is True or spec_real_human),
                )
                for ce in c_errs:
                    if ce not in errors:
                        errors.append(f"segments[{s_idx}]: {ce}")
                for cw in c_warns:
                    if cw not in warnings:
                        warnings.append(f"segments[{s_idx}]: {cw}")

    probe_src_spec = spec.get("live_model_probe")
    if probe_src_spec is None and spec.get("live_model_probe_path"):
        probe_src_spec = spec.get("live_model_probe_path")
    req_probe_spec = bool(spec.get("require_live_model_probe") is True or probe_src_spec is not None)
    if req_probe_spec:
        lp_ok, lp_errs = validate_live_model_probe(
            probe_src_spec,
            required_models=sorted(used_ai_models),
            require_present=True,
        )
        errors.extend(lp_errs)

    return {
        "valid": len(errors) == 0,
        "schema_version": schema_ver_str,
        "audio_mode": audio_mode,
        "errors": errors,
        "warnings": warnings,
        "total_dur_s": total_dur_s,
        "total_frames": total_frames,
        "fps": fps if fps_valid else None,
        "timeline": timeline,
    }


def _parse_exempt_arg(val: str) -> tuple[float, float]:
    if ":" not in val:
        raise ValueError(f"Expected t0:t1 for --exempt, got {val!r}")
    a, b = val.split(":", 1)
    t0, t1 = float(a), float(b)
    if not (math.isfinite(t0) and math.isfinite(t1)) or t0 < 0 or t1 <= t0:
        raise ValueError(f"Exempt range must satisfy 0 <= t0 < t1, got {val!r}")
    return (t0, t1)


def _is_exempt_time(t_mid: float, exempt_ranges: list[tuple[float, float]]) -> bool:
    for t0, t1 in exempt_ranges:
        if t0 - 1e-6 <= t_mid <= t1 + 1e-6:
            return True
    return False


def _in_strict_ranges(t_mid: float, ranges: list[tuple[float, float]]) -> bool:
    for r0, r1 in ranges:
        if (r0 + 1e-6) <= t_mid <= (r1 - 1e-6):
            return True
    return False


def _mean_gray_py(buf: bytes) -> float:
    return sum(buf) / len(buf) if buf else 0.0


def _mad_gray_py(buf_a: bytes, buf_b: bytes) -> float:
    n = len(buf_a)
    if n == 0 or n != len(buf_b):
        return 0.0
    total = 0
    for a, b in zip(buf_a, buf_b):
        total += abs(a - b)
    return total / n


def _struct_mad_gray_py(buf_a: bytes, buf_b: bytes) -> float:
    n = min(len(buf_a), len(buf_b))
    if n == 0:
        return 0.0
    ma = sum(buf_a[:n]) / n
    mb = sum(buf_b[:n]) / n
    raw_zm = sum(abs((a - ma) - (b - mb)) for a, b in zip(buf_a[:n], buf_b[:n])) / n
    sa = math.sqrt(sum((a - ma) ** 2 for a in buf_a[:n]) / n)
    sb = math.sqrt(sum((b - mb) ** 2 for b in buf_b[:n]) / n)
    if sa >= 4.0 and sb >= 4.0:
        z_mad = sum(abs(((a - ma) / sa) - ((b - mb) / sb)) for a, b in zip(buf_a[:n], buf_b[:n])) / n
        return min(raw_zm, z_mad * 0.5 * (sa + sb))
    return raw_zm


def _zscore_grid_8x8_py(buf: bytes, w: int, h: int) -> tuple[int, ...]:
    if not buf or w <= 0 or h <= 0:
        return (0,) * 64
    cells: list[float] = []
    for gy in range(8):
        y0 = (gy * h) // 8
        y1 = max(y0 + 1, ((gy + 1) * h) // 8)
        for gx in range(8):
            x0 = (gx * w) // 8
            x1 = max(x0 + 1, ((gx + 1) * w) // 8)
            total = 0
            cnt = 0
            for y in range(y0, min(y1, h)):
                row_off = y * w
                for x in range(x0, min(x1, w)):
                    total += buf[row_off + x]
                    cnt += 1
            cells.append(total / cnt if cnt else 0.0)
    mean_v = sum(cells) / 64.0
    std_v = max(math.sqrt(sum((c - mean_v) ** 2 for c in cells) / 64.0), 4.0)
    return tuple(max(-40, min(40, int(round(((c - mean_v) / std_v) * 10.0)))) for c in cells)


def _zscore_grid_8x8_np(arr: Any, np_mod: Any) -> tuple[int, ...]:
    h, w = int(arr.shape[0]), int(arr.shape[1])
    if h <= 0 or w <= 0:
        return (0,) * 64
    cells = np_mod.empty(64, dtype=np_mod.float32)
    idx = 0
    for gy in range(8):
        y0 = (gy * h) // 8
        y1 = max(y0 + 1, ((gy + 1) * h) // 8)
        for gx in range(8):
            x0 = (gx * w) // 8
            x1 = max(x0 + 1, ((gx + 1) * w) // 8)
            cells[idx] = float(arr[y0:y1, x0:x1].mean())
            idx += 1
    mean_v = float(cells.mean())
    std_v = max(float(cells.std()), 4.0)
    scaled = np_mod.clip(np_mod.rint(((cells - mean_v) / std_v) * 10.0), -40, 40).astype(np_mod.int32)
    return tuple(int(v) for v in scaled.tolist())


def _sig_distance(sig_a: tuple[int, ...], sig_b: tuple[int, ...]) -> float:
    return sum(abs(a - b) for a, b in zip(sig_a, sig_b)) / 64.0


def _sample_peak_from_pyav_frame(aframe: Any) -> float:
    """Compute exact sample peak on raw/native channel layout without NumPy."""
    fmt = aframe.format.name
    peak = 0.0
    for plane in aframe.planes:
        mv = memoryview(plane)
        if fmt in ("flt", "fltp"):
            vals = mv.cast("f")
            for v in vals:
                if not math.isfinite(v):
                    return math.nan
                av_v = abs(v)
                if av_v > peak:
                    peak = av_v
        elif fmt in ("dbl", "dblp"):
            vals = mv.cast("d")
            for v in vals:
                if not math.isfinite(v):
                    return math.nan
                av_v = abs(v)
                if av_v > peak:
                    peak = av_v
        elif fmt in ("s16", "s16p"):
            vals = mv.cast("h")
            for v in vals:
                av_v = abs(v) / 32768.0
                if av_v > peak:
                    peak = av_v
        elif fmt in ("s32", "s32p"):
            vals = mv.cast("i")
            for v in vals:
                av_v = abs(v) / 2147483648.0
                if av_v > peak:
                    peak = av_v
    return peak


class _FrameDiffAccumulator:
    """Shared frame-by-frame luminance, freeze-streak, and duplicate stats engine."""

    def __init__(
        self,
        *,
        fps: float,
        exempt_ranges: list[tuple[float, float]],
        black_profile: str,
        web_recording_ranges: list[tuple[float, float]] | None = None,
    ) -> None:
        self.fps = fps if fps > 0 else 24.0
        self.nominal_dt = 1.0 / self.fps
        self.exempt_ranges = exempt_ranges
        self.web_recording_ranges = list(web_recording_ranges or [])
        if black_profile == "strict":
            self.black_hard_thresh = 8.0
            self.black_warn_thresh = 12.0
        else:
            self.black_hard_thresh = 5.0
            self.black_warn_thresh = 8.0

        self.base_t: float | None = None
        self.prev_t: float | None = None
        self.prev_dt: float = self.nominal_dt
        self.non_monotonic_pts: bool = False
        self.frame_times: list[float] = []
        self.black_hard: list[float] = []
        self.black_warn: list[float] = []

        self.raw_dup_count = 0
        self.active_dup_count = 0
        self.total_pairs = 0
        self.active_pairs = 0
        self.active_jump_count = 0
        self.web_rec_pairs = 0
        self.web_rec_dup_count = 0
        self.prev_luma: float | None = None
        self.structural_evidence_frames = 0
        self.luminance_flicker_events = 0
        self._in_transition = False
        self._settle_streak = 0
        self._last_transition_t: float | None = None
        self._settled_sigs: list[tuple[int, ...]] = []
        self._state_sequence: list[int] = []
        self._pending_sig: tuple[int, ...] | None = None
        self._scalar_settled_lumas: list[float] = []

        self.raw_freeze_cur = 0.0
        self.raw_freeze_max = 0.0
        self.active_freeze_cur = 0.0
        self.active_freeze_max = 0.0
        self.vfr_tol = max(0.004, 0.15 * self.nominal_dt)
        self.vfr_irregular_pairs = 0
        self.max_dt_dev_s = 0.0

    def _record_settled_state(self, sig: tuple[int, ...] | None, luma_mean: float) -> None:
        self._scalar_settled_lumas.append(round(luma_mean, 1))
        if sig is None:
            return
        matched_idx: int | None = None
        for idx, existing in enumerate(self._settled_sigs):
            if _sig_distance(sig, existing) < 3.0:
                matched_idx = idx
                break
        if matched_idx is None:
            matched_idx = len(self._settled_sigs)
            self._settled_sigs.append(sig)
        if not self._state_sequence or self._state_sequence[-1] != matched_idx:
            self._state_sequence.append(matched_idx)

    def push_frame(
        self,
        raw_t: float,
        luma_mean: float,
        mad4: float | None,
        mad8: float | None,
        *,
        frame_sig: tuple[int, ...] | None = None,
        struct_mad8: float | None = None,
    ) -> None:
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
            self.prev_luma = luma_mean
            self.prev_t = t_s
            return

        if mad4 is not None and mad8 is not None:
            raw_dt = t_s - self.prev_t
            if raw_dt <= 0:
                self.non_monotonic_pts = True
            dt = max(1e-4, raw_dt) if raw_dt > 0 else self.nominal_dt
            if raw_dt > 0:
                dt_dev = abs(raw_dt - self.nominal_dt)
                if dt_dev > self.max_dt_dev_s:
                    self.max_dt_dev_s = dt_dev
                if dt_dev > self.vfr_tol:
                    self.vfr_irregular_pairs += 1
            t_mid = 0.5 * (t_s + self.prev_t)
            exempt = _is_exempt_time(t_mid, self.exempt_ranges)

            self.total_pairs += 1
            is_dup = mad8 < 0.25
            is_freeze = mad4 < 0.35

            if is_dup:
                self.raw_dup_count += 1
            if is_freeze:
                self.raw_freeze_cur = (self.prev_dt + dt) if self.raw_freeze_cur == 0.0 else (self.raw_freeze_cur + dt)
                self.raw_freeze_max = max(self.raw_freeze_max, self.raw_freeze_cur)
            else:
                self.raw_freeze_cur = 0.0

            if not exempt:
                self.active_pairs += 1
                if is_dup:
                    self.active_dup_count += 1
                if struct_mad8 is not None:
                    eff_struct = float(struct_mad8)
                else:
                    delta_luma = abs(luma_mean - self.prev_luma) if self.prev_luma is not None else 0.0
                    eff_struct = max(0.0, float(mad8) - delta_luma)

                if mad8 >= 2.0 and eff_struct < 2.0:
                    self.luminance_flicker_events += 1
                if eff_struct >= 2.0:
                    self._settle_streak = 0
                    if not self._in_transition and (
                        self._last_transition_t is None or (t_s - self._last_transition_t) >= 0.20 - 1e-6
                    ):
                        self.active_jump_count += 1
                        self._in_transition = True
                        self._last_transition_t = t_s
                    if frame_sig is not None:
                        self._pending_sig = frame_sig
                elif mad8 < 0.8:
                    self._settle_streak += 1
                    if self._in_transition and self._settle_streak >= 1:
                        self._in_transition = False
                        self._record_settled_state(
                            frame_sig if frame_sig is not None else self._pending_sig,
                            luma_mean,
                        )
                        self._pending_sig = None
                else:
                    self._settle_streak = 0
                    if frame_sig is not None and self._in_transition:
                        self._pending_sig = frame_sig

                if self.web_recording_ranges and _in_strict_ranges(t_mid, self.web_recording_ranges):
                    self.web_rec_pairs += 1
                    if is_dup:
                        self.web_rec_dup_count += 1
                if is_freeze:
                    self.active_freeze_cur = (
                        (self.prev_dt + dt) if self.active_freeze_cur == 0.0 else (self.active_freeze_cur + dt)
                    )
                    self.active_freeze_max = max(self.active_freeze_max, self.active_freeze_cur)
                else:
                    self.active_freeze_cur = 0.0
            else:
                self.active_freeze_cur = 0.0

            self.prev_dt = dt
        self.prev_luma = luma_mean
        self.prev_t = t_s

    def summary(self) -> dict[str, Any]:
        if self._in_transition and self._pending_sig is not None:
            self._record_settled_state(self._pending_sig, self.prev_luma or 0.0)
            self._pending_sig = None
            self._in_transition = False
        frame_count = len(self.frame_times)
        duration_s = round((self.frame_times[-1] + self.prev_dt) if self.frame_times else 0.0, 4)
        vfr_ratio = (self.vfr_irregular_pairs / self.total_pairs) if self.total_pairs else 0.0
        vfr_detected = bool(
            self.total_pairs >= 4
            and (vfr_ratio > 0.10 or self.max_dt_dev_s > max(0.015, 0.35 * self.nominal_dt))
        )
        has_structural = self.structural_evidence_frames > 0
        if has_structural:
            unique_visual_states = len(self._settled_sigs)
            state_transitions = max(0, len(self._state_sequence) - 1)
        else:
            unique_visual_states = len({round(v, 0) for v in self._scalar_settled_lumas})
            state_transitions = self.active_jump_count
        revisit_transitions = max(0, state_transitions - max(0, unique_visual_states - 1))
        revisit_ratio = (revisit_transitions / state_transitions) if state_transitions > 0 else 0.0
        ping_pong_detected = bool(
            (unique_visual_states <= 2 and self.active_jump_count >= 2)
            or (state_transitions >= 3 and revisit_ratio > 0.50)
        )
        return {
            "frame_count": frame_count,
            "duration_s": duration_s,
            "black_hard": self.black_hard,
            "black_warn": self.black_warn,
            "total_pairs": self.total_pairs,
            "active_pairs": self.active_pairs,
            "raw_dup_ratio": round((self.raw_dup_count / self.total_pairs) if self.total_pairs else 0.0, 6),
            "active_dup_ratio": round((self.active_dup_count / self.active_pairs) if self.active_pairs else 0.0, 6),
            "active_jump_count": self.active_jump_count,
            "unique_visual_states": unique_visual_states,
            "state_revisit_ratio": round(revisit_ratio, 4),
            "ping_pong_detected": ping_pong_detected,
            "luminance_flicker_events": self.luminance_flicker_events,
            "structural_evidence_available": has_structural,
            "web_rec_pairs": self.web_rec_pairs,
            "web_recording_dup_ratio": round((self.web_rec_dup_count / self.web_rec_pairs) if self.web_rec_pairs else 0.0, 6),
            "raw_freeze_max": round(self.raw_freeze_max, 4),
            "active_freeze_max": round(self.active_freeze_max, 4),
            "non_monotonic_pts": self.non_monotonic_pts,
            "vfr_detected": vfr_detected,
            "vfr_irregular_ratio": round(vfr_ratio, 6),
            "max_dt_dev_ms": round(self.max_dt_dev_s * 1000.0, 3),
        }


def _norm_color_tag(val: object) -> str:
    if val is None:
        return ""
    name = getattr(val, "name", None)
    s = str(name if name is not None else val).strip().lower()
    if not s or s in ("none", "unknown", "unspecified", "reserved", "2"):
        return ""
    if s in ("1", "bt709", "itu709"):
        return "bt709"
    if s in ("9", "bt2020", "bt2020_ncl", "bt2020nc", "bt2020_cl", "bt2020c"):
        return "bt2020nc"
    if s in ("16", "smpte2084", "smpte_st_2084"):
        return "smpte2084"
    if s in ("18", "arib-std-b67", "arib_std_b67"):
        return "arib-std-b67"
    return s


def _probe_with_pyav(
    media_path: Path,
    exempt_ranges: list[tuple[float, float]],
    silent_pdp: bool,
    screen_recording: bool,
    black_profile: str,
    spec_obj: dict[str, Any] | None = None,
    planned_spec: dict[str, Any] | None = None,
    color_info: dict[str, str] | None = None,
    web_recording_ranges: list[tuple[float, float]] | None = None,
    motion_profile: str = "standard",
) -> dict[str, Any]:
    import av  # type: ignore

    np_mod = None
    if _has_mod("numpy"):
        import numpy as np_mod  # type: ignore

    container = av.open(str(media_path))
    try:
        vstreams = [s for s in container.streams if s.type == "video"]
        astreams = [s for s in container.streams if s.type == "audio"]
        if not vstreams:
            return {
                "status": "FAIL",
                "backend": "pyav",
                "pass": False,
                "hard_fails": ["No video stream found."],
                "warnings": [],
                "layer1_coverage_complete": False,
            }

        vs = vstreams[0]
        width = int(vs.width or 0)
        height = int(vs.height or 0)
        rate = vs.average_rate or vs.guessed_rate
        fps = float(rate) if (rate and float(rate) > 0) else 0.0
        pix_fmt = str(vs.pix_fmt or "")
        time_base = float(vs.time_base) if vs.time_base else (1.0 / fps if fps > 0 else 1.0 / 24.0)
        ccx = getattr(vs, "codec_context", None)
        color_info = {
            "color_space": _norm_color_tag(getattr(ccx, "colorspace", None) if ccx else None),
            "color_trc": _norm_color_tag(getattr(ccx, "color_trc", None) if ccx else None),
            "color_primaries": _norm_color_tag(getattr(ccx, "color_primaries", None) if ccx else None),
        }

        w4, h4 = max(16, width // 4), max(16, height // 4)
        w8, h8 = max(8, width // 8), max(8, height // 8)

        acc = _FrameDiffAccumulator(
            fps=fps or 24.0,
            exempt_ranges=exempt_ranges,
            black_profile=black_profile,
            web_recording_ranges=web_recording_ranges,
        )
        prev_4: Any = None
        prev_8: Any = None
        missing_pts = False

        for idx, frame in enumerate(container.decode(video=0)):
            if frame.pts is None:
                missing_pts = True
            t_s = float(frame.pts) * time_base if frame.pts is not None else (idx / (fps or 24.0))
            f4 = frame.reformat(width=w4, height=h4, format="gray", interpolation="AREA")
            f8 = frame.reformat(width=w8, height=h8, format="gray", interpolation="AREA")

            if np_mod is not None:
                arr4 = f4.to_ndarray().astype(np_mod.int16)
                arr8 = f8.to_ndarray().astype(np_mod.int16)
                luma_mean = float(arr4.mean())
                mad4 = float(np_mod.abs(arr4 - prev_4).mean()) if prev_4 is not None else None
                mad8 = float(np_mod.abs(arr8 - prev_8).mean()) if prev_8 is not None else None
                frame_sig = _zscore_grid_8x8_np(arr8, np_mod)
                if prev_8 is not None:
                    a_f = arr8.astype(np_mod.float32)
                    b_f = prev_8.astype(np_mod.float32)
                    za = a_f - float(a_f.mean())
                    zb = b_f - float(b_f.mean())
                    raw_zm = float(np_mod.abs(za - zb).mean())
                    sa, sb = float(za.std()), float(zb.std())
                    if sa >= 4.0 and sb >= 4.0:
                        z_mad = float(np_mod.abs((za / sa) - (zb / sb)).mean())
                        struct_mad8: float | None = min(raw_zm, z_mad * 0.5 * (sa + sb))
                    else:
                        struct_mad8 = raw_zm
                else:
                    struct_mad8 = None
            else:
                p4 = f4.planes[0]
                if p4.line_size == w4:
                    b4 = bytes(p4)
                else:
                    mv4 = memoryview(p4)
                    b4 = b"".join(bytes(mv4[r * p4.line_size : r * p4.line_size + w4]) for r in range(h4))
                p8 = f8.planes[0]
                if p8.line_size == w8:
                    b8 = bytes(p8)
                else:
                    mv8 = memoryview(p8)
                    b8 = b"".join(bytes(mv8[r * p8.line_size : r * p8.line_size + w8]) for r in range(h8))
                arr4, arr8 = b4, b8
                luma_mean = _mean_gray_py(b4)
                mad4 = _mad_gray_py(b4, prev_4) if prev_4 is not None else None
                mad8 = _mad_gray_py(b8, prev_8) if prev_8 is not None else None
                frame_sig = _zscore_grid_8x8_py(b8, w8, h8)
                struct_mad8 = _struct_mad_gray_py(b8, prev_8) if prev_8 is not None else None

            acc.push_frame(t_s, luma_mean, mad4, mad8, frame_sig=frame_sig, struct_mad8=struct_mad8)
            prev_4 = arr4
            prev_8 = arr8

        stats = acc.summary()
        stats["pts_incomplete"] = missing_pts
        if fps <= 0 and stats["duration_s"] > 0 and stats["frame_count"] > 1:
            fps = stats["frame_count"] / stats["duration_s"]

        has_audio = len(astreams) > 0
        audio_info: dict[str, Any] = {
            "has_audio": has_audio,
            "skipped_by_silent_pdp": False,
            "measurement_status": "OK" if has_audio else "SKIPPED",
        }

        if has_audio:
            v_base_t = acc.base_t if acc.base_t is not None else 0.0
            container.seek(0)
            as_stream = container.streams.audio[0]
            resampler = av.AudioResampler(format="flt", layout="stereo", rate=48000)

            graph = None
            abuf = None
            asink = None
            filter_error: str | None = None
            try:
                graph = av.filter.Graph()
                abuf = graph.add_abuffer(format="flt", sample_rate=48000, layout="stereo", time_base=Fraction(1, 48000))
                ebur = graph.add("ebur128", "metadata=1:peak=true")
                asink = graph.add("abuffersink")
                abuf.link_to(ebur)
                ebur.link_to(asink)
                graph.configure()
            except Exception as exc:
                graph = None
                filter_error = f"ebur128 filter graph init failed: {exc}"

            sample_peak = 0.0
            non_finite_audio = False
            last_i: float | None = None
            max_tp_lin: float | None = None
            next_pts = 0
            audio_first_pts_s: float | None = None
            audio_total_dur_s = 0.0

            def _pull_ebur_frames(*, update_i: bool = True) -> None:
                nonlocal last_i, max_tp_lin, non_finite_audio
                while True:
                    try:
                        out_f = asink.pull()  # type: ignore[union-attr]
                    except Exception:
                        break
                    md = out_f.metadata
                    if update_i and "lavfi.r128.I" in md:
                        try:
                            v = float(md["lavfi.r128.I"])
                            if math.isnan(v) or v == float("inf"):
                                non_finite_audio = True
                            elif math.isfinite(v):
                                last_i = v
                        except ValueError:
                            pass
                    if "lavfi.r128.true_peak" in md:
                        try:
                            tp_lin = float(md["lavfi.r128.true_peak"])
                            if not math.isfinite(tp_lin) or tp_lin < 0.0:
                                non_finite_audio = True
                            else:
                                max_tp_lin = tp_lin if max_tp_lin is None else max(max_tp_lin, tp_lin)
                        except ValueError:
                            non_finite_audio = True

            def _push_ebur(rframe: Any, *, update_i: bool = True) -> None:
                nonlocal next_pts, filter_error
                if graph is None or abuf is None or asink is None:
                    return
                try:
                    rframe.pts = next_pts
                    rframe.time_base = Fraction(1, 48000)
                    next_pts += rframe.samples
                    abuf.push(rframe)
                    _pull_ebur_frames(update_i=update_i)
                except Exception as exc:
                    if filter_error is None:
                        filter_error = f"ebur128 runtime error: {exc}"

            native_peak_resampler = None
            for aframe in container.decode(as_stream):
                sr_f = float(aframe.sample_rate or 0)
                if sr_f > 0:
                    audio_total_dur_s += float(aframe.samples) / sr_f
                if audio_first_pts_s is None and aframe.pts is not None:
                    af_tb = float(aframe.time_base) if aframe.time_base else (1.0 / sr_f if sr_f > 0 else 0.0)
                    if af_tb > 0:
                        audio_first_pts_s = float(aframe.pts) * af_tb

                if aframe.format.name in ("flt", "fltp", "dbl", "dblp", "s16", "s16p", "s32", "s32p"):
                    if np_mod is not None:
                        arr_nat = aframe.to_ndarray()
                        if arr_nat.size:
                            scale = 32768.0 if aframe.format.name.startswith("s16") else (
                                2147483648.0 if aframe.format.name.startswith("s32") else 1.0
                            )
                            arr_f64 = arr_nat.astype(np_mod.float64)
                            if not bool(np_mod.all(np_mod.isfinite(arr_f64))):
                                non_finite_audio = True
                            else:
                                sample_peak = max(sample_peak, float(np_mod.max(np_mod.abs(arr_f64))) / scale)
                    else:
                        fpk = _sample_peak_from_pyav_frame(aframe)
                        if not math.isfinite(fpk):
                            non_finite_audio = True
                        else:
                            sample_peak = max(sample_peak, fpk)
                else:
                    if native_peak_resampler is None:
                        native_peak_resampler = av.AudioResampler(
                            format="flt", layout=aframe.layout.name, rate=aframe.sample_rate
                        )
                    for nf in native_peak_resampler.resample(aframe):
                        if np_mod is not None:
                            arr_nat = nf.to_ndarray()
                            if arr_nat.size:
                                if not bool(np_mod.all(np_mod.isfinite(arr_nat))):
                                    non_finite_audio = True
                                else:
                                    sample_peak = max(sample_peak, float(np_mod.max(np_mod.abs(arr_nat))))
                        else:
                            fpk = _sample_peak_from_pyav_frame(nf)
                            if not math.isfinite(fpk):
                                non_finite_audio = True
                            else:
                                sample_peak = max(sample_peak, fpk)

                for rframe in resampler.resample(aframe):
                    _push_ebur(rframe, update_i=True)

            try:
                for rframe in resampler.resample(None):
                    _push_ebur(rframe, update_i=True)
            except Exception:
                pass

            if graph is not None and abuf is not None and asink is not None and filter_error is None:
                try:
                    pad_samples = 4800
                    pad = av.AudioFrame(format="flt", layout="stereo", samples=pad_samples)
                    pad.sample_rate = 48000
                    for plane in pad.planes:
                        plane.update(bytes(plane.buffer_size))
                    _push_ebur(pad, update_i=False)
                    abuf.push(None)
                    _pull_ebur_frames(update_i=False)
                except Exception as exc:
                    if filter_error is None:
                        filter_error = f"ebur128 flush error: {exc}"

            if non_finite_audio:
                raw_tp_dbtp = None
                true_peak_dbtp = None
                sample_peak_out = None
                audio_info["measurement_status"] = "ERROR: NON_FINITE_AUDIO_SAMPLES"
            else:
                raw_tp_dbtp = 20.0 * math.log10(max(max_tp_lin, 1e-12)) if max_tp_lin is not None else None
                if raw_tp_dbtp is not None and sample_peak > 0:
                    raw_sp_dbfs = 20.0 * math.log10(sample_peak)
                    if raw_tp_dbtp < raw_sp_dbfs:
                        raw_tp_dbtp = raw_sp_dbfs
                if raw_tp_dbtp is not None and not math.isfinite(raw_tp_dbtp):
                    raw_tp_dbtp = None
                    audio_info["measurement_status"] = "ERROR: NON_FINITE_AUDIO_SAMPLES"
                true_peak_dbtp = round(raw_tp_dbtp, 3) if raw_tp_dbtp is not None else None
                sample_peak_out = round(sample_peak, 6)

                if filter_error is not None:
                    audio_info["measurement_status"] = f"ERROR: {filter_error}"
                elif audio_info["measurement_status"] == "OK" and (
                    last_i is None or (true_peak_dbtp is None and not (silent_pdp and sample_peak < 1e-6))
                ):
                    audio_info["measurement_status"] = "INCOMPLETE_AUDIO_METRICS"

            vid_dur = float(stats["duration_s"])
            if audio_first_pts_s is None and as_stream.start_time is not None and as_stream.time_base:
                audio_first_pts_s = float(as_stream.start_time) * float(as_stream.time_base)
            audio_start_s = round(audio_first_pts_s - v_base_t, 4) if audio_first_pts_s is not None else None
            audio_duration_s = round(audio_total_dur_s, 4)
            audio_coverage_ratio = round(audio_duration_s / vid_dur, 4) if vid_dur > 0 else None

            audio_info.update(
                {
                    "sample_peak": sample_peak_out,
                    "integrated_lufs": round(last_i, 3) if (last_i is not None and not non_finite_audio) else None,
                    "true_peak_dbtp": true_peak_dbtp,
                    "true_peak_dbtp_raw": raw_tp_dbtp,
                    "audio_start_s": audio_start_s,
                    "audio_duration_s": audio_duration_s,
                    "audio_coverage_ratio": audio_coverage_ratio,
                }
            )
    finally:
        container.close()

    fp_res = _probe_framing_padding_impl(
        media_path,
        exempt_ranges=exempt_ranges,
        screen_recording=screen_recording,
        backend="pyav",
    )

    return _evaluate_probe_metrics(
        backend="pyav",
        width=width,
        height=height,
        fps=round(fps, 3),
        pix_fmt=pix_fmt,
        stats=stats,
        exempt_ranges=exempt_ranges,
        audio_info=audio_info,
        silent_pdp=silent_pdp,
        screen_recording=screen_recording,
        black_profile=black_profile,
        spec_obj=spec_obj,
        planned_spec=planned_spec,
        color_info=color_info,
        motion_profile=motion_profile,
        framing_padding=fp_res,
    )


def _read_exact_stream(stdout: Any, n_bytes: int) -> bytes:
    buf = bytearray()
    while len(buf) < n_bytes:
        chunk = stdout.read(n_bytes - len(buf))
        if not chunk:
            break
        buf.extend(chunk)
    return bytes(buf)


def _probe_with_ffmpeg_cli(
    media_path: Path,
    ffmpeg_bin: str,
    ffprobe_bin: str,
    exempt_ranges: list[tuple[float, float]],
    silent_pdp: bool,
    screen_recording: bool,
    black_profile: str,
    spec_obj: dict[str, Any] | None = None,
    planned_spec: dict[str, Any] | None = None,
    color_info: dict[str, str] | None = None,
    web_recording_ranges: list[tuple[float, float]] | None = None,
    motion_profile: str = "standard",
) -> dict[str, Any]:
    fp_res = subprocess.run(
        [ffprobe_bin, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(media_path)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
        check=True,
    )
    meta = json.loads(fp_res.stdout)
    streams = meta.get("streams", [])
    vstreams = [s for s in streams if s.get("codec_type") == "video"]
    astreams = [s for s in streams if s.get("codec_type") == "audio"]
    if not vstreams:
        return {
            "status": "FAIL",
            "backend": "ffmpeg_cli",
            "pass": False,
            "hard_fails": ["No video stream found."],
            "warnings": [],
            "layer1_coverage_complete": False,
        }

    vs = vstreams[0]
    width = int(vs.get("width", 0) or 0)
    height = int(vs.get("height", 0) or 0)
    pix_fmt = str(vs.get("pix_fmt", ""))
    color_info = {
        "color_space": _norm_color_tag(vs.get("color_space")),
        "color_trc": _norm_color_tag(vs.get("color_transfer")),
        "color_primaries": _norm_color_tag(vs.get("color_primaries")),
    }
    fps = _parse_fps_candidates(vs.get("avg_frame_rate"), vs.get("r_frame_rate")) or 0.0
    duration_meta = _safe_float(meta.get("format", {}).get("duration") or vs.get("duration")) or 0.0

    frame_pts: list[float] = []
    try:
        pts_res = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "quiet",
                "-select_streams",
                "v:0",
                "-show_frames",
                "-show_entries",
                "frame=pts_time",
                "-print_format",
                "json",
                str(media_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        if pts_res.returncode == 0 and pts_res.stdout.strip():
            pts_meta = json.loads(pts_res.stdout)
            for frm in pts_meta.get("frames", []) or []:
                t_val = _safe_float(frm.get("pts_time"))
                if t_val is not None:
                    frame_pts.append(t_val)
    except Exception:
        frame_pts = []

    if fps <= 0:
        if len(frame_pts) >= 2 and frame_pts[-1] > frame_pts[0]:
            fps = (len(frame_pts) - 1) / (frame_pts[-1] - frame_pts[0])
        else:
            return {
                "status": "INCOMPLETE",
                "backend": "ffmpeg_cli",
                "pass": False,
                "hard_fails": ["Could not determine valid positive video FPS from ffprobe metadata."],
                "warnings": [],
                "layer1_coverage_complete": False,
            }

    w4, h4 = max(16, width // 4), max(16, height // 4)
    w8, h8 = max(8, width // 8), max(8, height // 8)
    sz4, sz8 = w4 * h4, w8 * h8

    p4 = subprocess.Popen(
        [
            ffmpeg_bin,
            "-v",
            "error",
            "-i",
            str(media_path),
            "-fps_mode",
            "passthrough",
            "-vf",
            f"scale={w4}:{h4}:flags=area,format=gray",
            "-f",
            "rawvideo",
            "-",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    p8 = subprocess.Popen(
        [
            ffmpeg_bin,
            "-v",
            "error",
            "-i",
            str(media_path),
            "-fps_mode",
            "passthrough",
            "-vf",
            f"scale={w8}:{h8}:flags=area,format=gray",
            "-f",
            "rawvideo",
            "-",
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )

    err4_buf: list[bytes] = []
    err8_buf: list[bytes] = []
    t_err4 = threading.Thread(target=lambda: err4_buf.append(p4.stderr.read() if p4.stderr else b""), daemon=True)
    t_err8 = threading.Thread(target=lambda: err8_buf.append(p8.stderr.read() if p8.stderr else b""), daemon=True)
    t_err4.start()
    t_err8.start()

    acc = _FrameDiffAccumulator(
        fps=fps,
        exempt_ranges=exempt_ranges,
        black_profile=black_profile,
        web_recording_ranges=web_recording_ranges,
    )
    prev4: bytes | None = None
    prev8: bytes | None = None
    stream_mismatch = False
    truncated_tail = False
    idx = 0

    try:
        while True:
            b4 = _read_exact_stream(p4.stdout, sz4)
            b8 = _read_exact_stream(p8.stdout, sz8)
            if not b4 and not b8:
                break
            if len(b4) != sz4 or len(b8) != sz8:
                if (b4 and len(b4) != sz4) or (b8 and len(b8) != sz8):
                    truncated_tail = True
                else:
                    stream_mismatch = True
                break
            t_s = frame_pts[idx] if idx < len(frame_pts) else (idx / fps)
            luma_mean = _mean_gray_py(b4)
            mad4 = _mad_gray_py(b4, prev4) if prev4 is not None else None
            mad8 = _mad_gray_py(b8, prev8) if prev8 is not None else None
            frame_sig = _zscore_grid_8x8_py(b8, w8, h8)
            struct_mad8 = _struct_mad_gray_py(b8, prev8) if prev8 is not None else None
            acc.push_frame(t_s, luma_mean, mad4, mad8, frame_sig=frame_sig, struct_mad8=struct_mad8)
            prev4, prev8 = b4, b8
            idx += 1
    finally:
        for proc in (p4, p8):
            if proc.stdout:
                proc.stdout.close()
        rc4 = p4.wait(timeout=60)
        rc8 = p8.wait(timeout=60)
        t_err4.join(timeout=5)
        t_err8.join(timeout=5)

    stats = acc.summary()
    stats["pts_incomplete"] = (stats["frame_count"] > 0 and len(frame_pts) != stats["frame_count"])
    if duration_meta > 0 and stats["duration_s"] <= 0:
        stats["duration_s"] = round(duration_meta, 4)

    extra_fails: list[str] = []
    if rc4 != 0 or rc8 != 0:
        e4 = (err4_buf[0] if err4_buf else b"").decode("utf-8", errors="replace").strip()
        e8 = (err8_buf[0] if err8_buf else b"").decode("utf-8", errors="replace").strip()
        extra_fails.append(f"ffmpeg video decode failed (rc={rc4},{rc8}): {e4 or e8}")
    if stream_mismatch or truncated_tail:
        extra_fails.append("ffmpeg dual-scale decode produced mismatched or truncated frame output.")

    has_audio = len(astreams) > 0
    audio_info: dict[str, Any] = {
        "has_audio": has_audio,
        "skipped_by_silent_pdp": False,
        "measurement_status": "OK" if has_audio else "SKIPPED",
    }
    if has_audio:
        as_meta = astreams[0]
        eb = subprocess.run(
            [
                ffmpeg_bin,
                "-nostats",
                "-i",
                str(media_path),
                "-vn",
                "-af",
                "ebur128=metadata=1:peak=true,ametadata=mode=print:file=-",
                "-f",
                "null",
                "-",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
        if eb.returncode != 0 and "ametadata" in eb.stderr.lower():
            eb = subprocess.run(
                [ffmpeg_bin, "-nostats", "-i", str(media_path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=60,
                check=False,
            )
        eb_summary = eb.stderr.split("Summary:")[-1] if "Summary:" in eb.stderr else eb.stderr
        m_i = re.search(r"Integrated loudness:\s*(?:\r?\n\s*)?I:\s*([+-]?\d+(?:\.\d+)?|[+-]?inf|nan)\s*LUFS", eb_summary, re.IGNORECASE)
        m_tp = re.search(r"True peak:\s*(?:\r?\n\s*)?Peak:\s*([+-]?\d+(?:\.\d+)?|[+-]?inf|nan)\s*dBFS", eb_summary, re.IGNORECASE)

        non_finite_audio = False
        max_tp_lin_cli: float | None = None
        last_i_cli: float | None = None
        for m_meta_tp in re.finditer(r"lavfi\.r128\.true_peak=([^\s]+)", eb.stdout or ""):
            try:
                v_tp = float(m_meta_tp.group(1))
            except ValueError:
                non_finite_audio = True
                continue
            if not math.isfinite(v_tp) or v_tp < 0.0:
                non_finite_audio = True
            else:
                max_tp_lin_cli = v_tp if max_tp_lin_cli is None else max(max_tp_lin_cli, v_tp)
        for m_meta_i in re.finditer(r"lavfi\.r128\.I=([^\s]+)", eb.stdout or ""):
            try:
                v_i = float(m_meta_i.group(1))
            except ValueError:
                continue
            if math.isnan(v_i) or v_i == float("inf"):
                non_finite_audio = True
            elif math.isfinite(v_i):
                last_i_cli = v_i

        if m_i and m_i.group(1).lower() in ("nan", "inf", "+inf"):
            non_finite_audio = True
        if m_tp and m_tp.group(1).lower() in ("nan", "inf", "+inf"):
            non_finite_audio = True

        integrated_lufs = last_i_cli if last_i_cli is not None else (_safe_float(m_i.group(1)) if m_i else None)
        summary_tp_dbtp = _safe_float(m_tp.group(1)) if m_tp else None
        tp_is_neginf = bool(m_tp and m_tp.group(1).lower() == "-inf")
        if max_tp_lin_cli is not None:
            true_peak_dbtp = 20.0 * math.log10(max(max_tp_lin_cli, 1e-12))
        else:
            true_peak_dbtp = summary_tp_dbtp

        sample_peak = 0.0
        total_f32_samples = 0
        pcm_proc = subprocess.Popen(
            [ffmpeg_bin, "-v", "error", "-i", str(media_path), "-vn", "-acodec", "pcm_f32le", "-f", "f32le", "-"],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        pcm_err: list[bytes] = []
        t_perr = threading.Thread(target=lambda: pcm_err.append(pcm_proc.stderr.read() if pcm_proc.stderr else b""), daemon=True)
        t_perr.start()
        try:
            rem = b""
            while True:
                chunk = pcm_proc.stdout.read(65536)  # type: ignore[union-attr]
                if not chunk:
                    break
                data = rem + chunk
                aligned = (len(data) // 4) * 4
                rem = data[aligned:]
                if aligned:
                    arr = array.array("f")
                    arr.frombytes(data[:aligned])
                    total_f32_samples += len(arr)
                    for v in arr:
                        if not math.isfinite(v):
                            non_finite_audio = True
                            break
                        av_v = abs(v)
                        if av_v > sample_peak:
                            sample_peak = av_v
        finally:
            if pcm_proc.stdout:
                pcm_proc.stdout.close()
            pcm_rc = pcm_proc.wait(timeout=60)
            t_perr.join(timeout=5)

        if non_finite_audio:
            audio_info["measurement_status"] = "ERROR: NON_FINITE_AUDIO_SAMPLES"
            raw_tp_dbtp = None
            sample_peak_out = None
        elif eb.returncode != 0 or pcm_rc != 0:
            audio_info["measurement_status"] = f"ERROR: ffmpeg audio rc=({eb.returncode},{pcm_rc})"
            raw_tp_dbtp = None
            sample_peak_out = None
        else:
            raw_tp_dbtp = true_peak_dbtp
            if raw_tp_dbtp is not None and sample_peak > 0:
                raw_sp_dbfs = 20.0 * math.log10(sample_peak)
                if raw_tp_dbtp < raw_sp_dbfs:
                    raw_tp_dbtp = raw_sp_dbfs
            if raw_tp_dbtp is not None and not math.isfinite(raw_tp_dbtp):
                raw_tp_dbtp = None
                audio_info["measurement_status"] = "ERROR: NON_FINITE_AUDIO_SAMPLES"
            elif integrated_lufs is None or (raw_tp_dbtp is None and not (silent_pdp and (tp_is_neginf or sample_peak < 1e-6))):
                audio_info["measurement_status"] = "INCOMPLETE_AUDIO_METRICS"
            sample_peak_out = round(sample_peak, 6)

        v_start_s = frame_pts[0] if frame_pts else (_safe_float(vs.get("start_time")) or 0.0)
        a_start_raw = _safe_float(as_meta.get("start_time"))
        a_dur_raw = _safe_float(as_meta.get("duration"))
        a_ch = int(as_meta.get("channels") or 0)
        a_sr = int(as_meta.get("sample_rate") or 0)
        pcm_dur_s = (total_f32_samples / float(a_ch * a_sr)) if (pcm_rc == 0 and a_ch > 0 and a_sr > 0) else 0.0
        vid_dur = float(stats["duration_s"])
        audio_start_s = round(a_start_raw - v_start_s, 4) if a_start_raw is not None else None
        audio_duration_s = round(pcm_dur_s if pcm_dur_s > 0 else (a_dur_raw or 0.0), 4)
        audio_coverage_ratio = round(audio_duration_s / vid_dur, 4) if vid_dur > 0 else None

        audio_info.update(
            {
                "sample_peak": sample_peak_out,
                "integrated_lufs": round(integrated_lufs, 3) if (integrated_lufs is not None and not non_finite_audio) else None,
                "true_peak_dbtp": round(raw_tp_dbtp, 3) if raw_tp_dbtp is not None else None,
                "true_peak_dbtp_raw": raw_tp_dbtp,
                "audio_start_s": audio_start_s,
                "audio_duration_s": audio_duration_s,
                "audio_coverage_ratio": audio_coverage_ratio,
            }
        )

    if media_path.is_file():
        fp_res = _probe_framing_padding_impl(
            media_path,
            exempt_ranges=exempt_ranges,
            screen_recording=screen_recording,
            backend="ffmpeg",
            ffmpeg_bin=ffmpeg_bin,
            ffprobe_bin=ffprobe_bin,
        )
    else:
        fp_res = _fp_make_incomplete_result(
            backend="ffmpeg",
            reason_codes=["MEDIA_NOT_FOUND", "FRAMING_PROBE_INCOMPLETE"],
            notes=[f"Media file unavailable for ffmpeg framing probe: {media_path.name}"],
            screen_recording=screen_recording,
        )

    res = _evaluate_probe_metrics(
        backend="ffmpeg_cli",
        width=width,
        height=height,
        fps=round(fps, 3),
        pix_fmt=pix_fmt,
        stats=stats,
        exempt_ranges=exempt_ranges,
        audio_info=audio_info,
        silent_pdp=silent_pdp,
        screen_recording=screen_recording,
        black_profile=black_profile,
        spec_obj=spec_obj,
        planned_spec=planned_spec,
        color_info=color_info,
        motion_profile=motion_profile,
        framing_padding=fp_res,
    )
    if extra_fails:
        res["hard_fails"].extend(extra_fails)
        res["pass"] = False
        res["status"] = "FAIL"
    return res


def _evaluate_probe_metrics(
    *,
    backend: str,
    width: int,
    height: int,
    fps: float,
    pix_fmt: str,
    stats: dict[str, Any],
    exempt_ranges: list[tuple[float, float]],
    audio_info: dict[str, Any],
    silent_pdp: bool,
    screen_recording: bool,
    black_profile: str,
    spec_obj: dict[str, Any] | None = None,
    planned_spec: dict[str, Any] | None = None,
    color_info: dict[str, str] | None = None,
    motion_profile: str = "standard",
    framing_padding: dict[str, Any] | None = None,
) -> dict[str, Any]:
    hard_fails: list[str] = []
    warnings: list[str] = []
    incomplete = False

    frame_count = int(stats["frame_count"])
    duration_s = float(stats["duration_s"])
    black_hard: list[float] = stats["black_hard"]
    black_warn: list[float] = stats["black_warn"]
    total_pairs = int(stats["total_pairs"])
    active_pairs = int(stats["active_pairs"])
    raw_dup_ratio = float(stats["raw_dup_ratio"])
    active_dup_ratio = float(stats["active_dup_ratio"])
    raw_freeze_max = float(stats["raw_freeze_max"])
    active_freeze_max = float(stats["active_freeze_max"])

    if width > 0 and height > 0 and width * 16 == height * 9 and (width < 720 or height < 1280):
        hard_fails.append(f"9:16 video resolution {width}x{height} is below minimum 720x1280.")
    elif (
        screen_recording
        and width > 0
        and height > 0
        and height > width
        and width * 16 != height * 9
        and (width < 720 or height < 1280)
    ):
        warnings.append(
            f"Portrait non-9:16 screen_recording resolution {width}x{height} is below 720x1280 "
            "(capture mobile web recordings at >=2x DPR such as 780x1688 or 1170x2532)."
        )
    if frame_count < 2 or duration_s <= 0:
        hard_fails.append(f"Video has insufficient frames/duration (frame_count={frame_count}, duration_s={duration_s}).")
    if stats.get("pts_incomplete"):
        incomplete = True
        hard_fails.append("Video frame PTS timestamps incomplete/missing; monotonic PTS check could not complete.")
    if stats.get("non_monotonic_pts"):
        hard_fails.append("Non-monotonic video PTS detected.")
    if stats.get("vfr_detected"):
        hard_fails.append(
            f"Variable frame rate (VFR) jitter detected (irregular_ratio={stats.get('vfr_irregular_ratio', 0):.2%}, "
            f"max_dt_dev_ms={stats.get('max_dt_dev_ms', 0):.2f}ms)."
        )
    if total_pairs > 0 and active_pairs == 0:
        hard_fails.append("INSUFFICIENT_ACTIVE_FRAMES: 0 unexempted frame pairs remain (full-clip exemption invalid).")
    elif spec_obj is None and exempt_ranges:
        if len(exempt_ranges) > 1:
            hard_fails.append("Bare --exempt allows at most one standalone terminal static end-card range.")
        else:
            et0, et1 = exempt_ranges[0]
            tol = max(0.15, 2.0 / (fps if fps > 0 else 24.0))
            if (et1 - et0) > 3.0 + 1e-6 or (duration_s > 0 and abs(et1 - duration_s) > tol):
                hard_fails.append(
                    f"Bare --exempt range ({et0}..{et1}) must be a single terminal static end-card <= 3.0s ending at clip end ({duration_s:.3f}s)."
                )
            else:
                warnings.append(
                    f"Bare --exempt applied to terminal range ({et0}..{et1}) without --spec; visually confirm it is a standalone static card."
                )

    black_hard_thresh = 8.0 if black_profile == "strict" else 5.0
    black_warn_thresh = 12.0 if black_profile == "strict" else 8.0
    if black_hard:
        hard_fails.append(f"Black frames (mean < {black_hard_thresh:.1f}, profile={black_profile}) at {black_hard[:10]}s")
    if black_warn:
        warnings.append(f"Near-black frames (mean < {black_warn_thresh:.1f}, profile={black_profile}) at {black_warn[:10]}s")

    if active_freeze_max >= 1.5 - 1e-6:
        if motion_profile == "stop_motion_replica" and not screen_recording:
            if active_freeze_max >= 3.0 - 1e-6:
                hard_fails.append(
                    f"Stop-motion beat freeze streak {active_freeze_max:.4f}s >= 3.0s limit (raw={raw_freeze_max:.4f}s)"
                )
        elif motion_profile == "screen_rec":
            if active_freeze_max >= 3.5 - 1e-6:
                hard_fails.append(
                    f"Screen-recording static pause {active_freeze_max:.4f}s >= 3.5s limit (raw={raw_freeze_max:.4f}s)"
                )
        else:
            hard_fails.append(f"Active freeze streak {active_freeze_max:.4f}s >= 1.5s hard limit (raw={raw_freeze_max:.4f}s)")
    elif active_freeze_max >= 0.6 - 1e-6 and motion_profile not in ("stop_motion_replica", "screen_rec"):
        warnings.append(f"Active freeze streak {active_freeze_max:.4f}s >= 0.6s warning")

    web_rec_pairs = int(stats.get("web_rec_pairs", 0))
    web_rec_dup_ratio = float(stats.get("web_recording_dup_ratio", 0.0))
    if web_rec_pairs > 0 and web_rec_dup_ratio > 0.01:
        hard_fails.append(
            f"web_recording segment duplicate frame ratio {web_rec_dup_ratio:.2%} > 1% limit ({web_rec_pairs} pairs)."
        )

    active_jump_count = int(stats.get("active_jump_count", 0))
    unique_visual_states = int(stats.get("unique_visual_states", 0))
    state_revisit_ratio = float(stats.get("state_revisit_ratio", 0.0))
    ping_pong_detected = bool(stats.get("ping_pong_detected", False))
    luminance_flicker_events = int(stats.get("luminance_flicker_events", 0))
    structural_evidence_available = bool(stats.get("structural_evidence_available", False))

    if motion_profile == "stop_motion_replica" and not screen_recording:
        min_jumps = max(2, int(duration_s * 0.5))
        if active_jump_count < min_jumps:
            hard_fails.append(
                f"stop_motion_replica requires >= {min_jumps} distinct coalesced structural beat transitions "
                f"(detected {active_jump_count}); static slideshow or single crossfade rejected."
            )
        if active_dup_ratio > 0.96:
            hard_fails.append(
                f"stop_motion_replica duplicate frame ratio {active_dup_ratio:.2%} > 96% ceiling (raw={raw_dup_ratio:.2%})."
            )
        if ping_pong_detected or (structural_evidence_available and unique_visual_states < 3):
            hard_fails.append(
                f"stop_motion_replica detected ping-pong or low visual diversity "
                f"(unique_visual_states={unique_visual_states}, state_revisit_ratio={state_revisit_ratio:.2%}); requires >= 3 distinct beat states."
            )
        if luminance_flicker_events >= 2 and active_jump_count < min_jumps:
            hard_fails.append(
                f"stop_motion_replica detected global luminance flicker ({luminance_flicker_events} events) without structural subject change."
            )
        if not structural_evidence_available:
            hard_fails.append(
                "stop_motion_replica requires structural pixel evidence (frame_sig/struct_mad8) to rule out ping-pong loops or brightness flicker; manual visual verification required."
            )
        elif not hard_fails:
            warnings.append(
                "stop_motion_replica passed automated structural beat checks; confirm authentic subject motion via beat-by-beat human review."
            )
    elif motion_profile == "screen_rec":
        if active_dup_ratio > 0.985 or (structural_evidence_available and unique_visual_states < 2):
            hard_fails.append(
                f"screen_rec appears static without real UI transitions (dup_ratio={active_dup_ratio:.2%}, unique_visual_states={unique_visual_states})."
            )
    else:
        dup_hard_limit = 0.01 if screen_recording else 0.10
        if active_dup_ratio > dup_hard_limit:
            hard_fails.append(
                f"Active duplicate frame ratio {active_dup_ratio:.2%} > {dup_hard_limit:.0%} limit (raw={raw_dup_ratio:.2%})"
            )
        elif not screen_recording and active_dup_ratio > 0.05:
            warnings.append(f"Active duplicate frame ratio {active_dup_ratio:.2%} > 5% warning (raw={raw_dup_ratio:.2%})")
        elif not screen_recording and active_dup_ratio > 0.025:
            warnings.append(f"Active duplicate frame ratio {active_dup_ratio:.2%} > 2.5% notice (raw={raw_dup_ratio:.2%})")

    if silent_pdp:
        if audio_info.get("has_audio"):
            mstat = str(audio_info.get("measurement_status", "OK"))
            sp = audio_info.get("sample_peak")
            lufs = audio_info.get("integrated_lufs")
            if mstat != "OK" or not _is_num(sp) or not _is_num(lufs):
                incomplete = True
                hard_fails.append(f"silent_pdp audio stream metrics unavailable ({mstat}).")
            elif float(sp) >= 1e-6 or float(lufs) > -70.0:
                hard_fails.append(
                    f"silent_pdp media contains non-silent audio stream (sample_peak={float(sp):.6f}, integrated_lufs={float(lufs):.2f} LUFS)."
                )
            else:
                warnings.append(
                    "silent_pdp mode enabled with pure digital-silence audio stream present (prefer stripping audio track)."
                )
    else:
        if not audio_info.get("has_audio"):
            hard_fails.append("Audio stream missing for non-silent_pdp media.")
        else:
            mstat = str(audio_info.get("measurement_status", "OK"))
            sp = audio_info.get("sample_peak")
            tp = audio_info.get("true_peak_dbtp")
            lufs = audio_info.get("integrated_lufs")
            if mstat != "OK" or not _is_num(sp) or not _is_num(tp) or not _is_num(lufs):
                incomplete = True
                hard_fails.append(f"Required audio metrics unavailable ({mstat}).")
            else:
                sp_f = float(sp)
                lufs_f = float(lufs)
                if sp_f < 1e-6 or lufs_f <= -70.0:
                    hard_fails.append(
                        f"Audio track is pure digital silence (sample_peak={sp_f:.6f}, integrated_lufs={lufs_f:.2f} LUFS) for non-silent_pdp media."
                    )
                if sp_f >= 0.995:
                    hard_fails.append(f"Audio sample clipping detected (sample_peak={sp_f:.4f} >= 0.995).")
                tp_eval = audio_info.get("true_peak_dbtp_raw")
                if tp_eval is None:
                    tp_eval = tp
                if not _is_num(tp_eval):
                    incomplete = True
                    hard_fails.append(f"Audio true peak value is non-finite ({tp_eval!r}).")
                elif float(tp_eval) > -2.0:
                    hard_fails.append(f"Audio true peak {float(tp_eval):.4f} dBTP exceeds -2.0 dBTP hard ceiling.")
                if not (-20.0 <= lufs_f <= -12.0):
                    warnings.append(f"Integrated loudness {lufs_f:.2f} LUFS outside [-20.0, -12.0] LUFS warning window.")
            a_start = audio_info.get("audio_start_s")
            a_dur = audio_info.get("audio_duration_s")
            a_cov = audio_info.get("audio_coverage_ratio")
            expected_dur = (
                float(planned_spec["total_dur_s"])
                if (planned_spec and planned_spec.get("total_dur_s", 0) > 0)
                else duration_s
            )
            if a_start is not None:
                if a_start > 0.25 + 1e-6:
                    hard_fails.append(f"Audio start delay {a_start:.3f}s exceeds 0.25s limit.")
                elif a_start < -0.10 - 1e-6:
                    hard_fails.append(
                        f"Audio start offset {a_start:.3f}s leads video by more than 0.10s AAC priming allowance."
                    )
            if a_dur is not None and expected_dur > 0:
                min_dur = expected_dur - max(0.25, 0.05 * duration_s)
                if a_dur < min_dur - 1e-6 or (a_cov is not None and a_cov < 0.85 - 1e-6):
                    hard_fails.append(
                        f"Audio coverage too short (audio_duration_s={a_dur:.3f}s, expected>={min_dur:.3f}s, "
                        f"coverage_ratio={a_cov if a_cov is not None else 0:.2%})."
                    )

    checks_run = [
        "black_frames",
        "active_freeze",
        "active_dup_ratio",
        "cfr_timing",
    ]
    checks_missing = [
        "rotation_sar",
        "ransac_pseudo_static",
        "cut_flash_jump",
        "whisper_phantom_speech",
        "audio_sine_hum_spectrum",
        "subject_framing_margin",
    ]
    ci = color_info or {}
    c_space = ci.get("color_space", "")
    c_trc = ci.get("color_trc", "")
    c_prim = ci.get("color_primaries", "")
    is_hdr_stream = c_trc in ("smpte2084", "arib-std-b67") or c_prim.startswith("bt2020") or c_space.startswith("bt2020")
    spec_cs = str((spec_obj.get("output") or {}).get("color_space") or "").strip().lower() if isinstance(spec_obj, dict) else ""
    if is_hdr_stream:
        checks_run.append("color_space_sdr")
        hard_fails.append(f"HDR/wide-gamut stream detected (space={c_space or 'unset'}, trc={c_trc or 'unset'}, primaries={c_prim or 'unset'}); expected BT.709 SDR.")
    elif c_space or c_trc or c_prim:
        checks_run.append("color_space_sdr")
        if spec_cs and c_space and c_space != spec_cs:
            warnings.append(f"Output color_space '{c_space}' != spec output.color_space '{spec_cs}'.")
    else:
        checks_missing.append("color_space_sdr")
    if not silent_pdp:
        checks_run.extend(["audio_sample_peak", "audio_true_peak_dbtp", "audio_integrated_lufs", "audio_coverage_sync"])

    if framing_padding is not None:
        fp_status = str(framing_padding.get("status") or "INCOMPLETE")
        fp_reasons = [str(r) for r in (framing_padding.get("reason_codes") or [])]
        if fp_status == "PASS":
            checks_run.append("framing_padding")
        elif fp_status == "WARN":
            checks_run.append("framing_padding")
            warnings.append(
                f"Framing padding suspect ({', '.join(fp_reasons) or 'BLUR_PAD_SUSPECT'}): "
                f"scores={framing_padding.get('scores')}."
            )
        elif fp_status == "HARD_FAIL":
            checks_run.append("framing_padding")
            hard_fails.append(
                f"Framing padding detected ({', '.join(fp_reasons) or 'FRAMING_PADDING'}): "
                f"scores={framing_padding.get('scores')}."
            )
        else:
            checks_missing.append("framing_padding")
            all_exempt_only = (
                total_pairs > 0
                and active_pairs == 0
                and "ALL_EXEMPT_FRAMES" in fp_reasons
            )
            if not all_exempt_only:
                incomplete = True
            hard_fails.append(
                f"Framing padding probe incomplete ({', '.join(fp_reasons) or 'FRAMING_PROBE_INCOMPLETE'})."
            )
    else:
        checks_missing.append("framing_padding")

    if spec_obj is not None and planned_spec is not None:
        checks_run.append("spec_parity")
        out = spec_obj.get("output", {}) if isinstance(spec_obj, dict) else {}
        if not planned_spec.get("valid", False):
            hard_fails.append(f"Provided --spec failed plan validation: {planned_spec.get('errors')}")
        if isinstance(out, dict):
            ew, eh, efps = out.get("width"), out.get("height"), out.get("fps")
            epix = out.get("pix_fmt")
            if _is_int(ew) and _is_int(eh) and (width != ew or height != eh):
                hard_fails.append(f"Output dimensions {width}x{height} != spec output {ew}x{eh}.")
            if _is_int(efps) and fps > 0 and abs(fps - float(efps)) > 0.05:
                hard_fails.append(f"Output fps {fps} != spec output.fps {efps}.")
            if isinstance(epix, str) and epix and pix_fmt and pix_fmt != epix:
                warnings.append(f"Output pix_fmt '{pix_fmt}' != spec output.pix_fmt '{epix}'.")
        edur = planned_spec.get("total_dur_s", 0.0)
        if edur > 0 and duration_s > 0:
            tol = max(0.15, 2.0 / (fps if fps > 0 else 24.0))
            if abs(duration_s - edur) > tol:
                hard_fails.append(f"Output duration {duration_s:.3f}s != planned spec duration {edur:.3f}s (tol={tol:.3f}s).")
        eframes = planned_spec.get("total_frames")
        if _is_int(eframes) and eframes > 0 and frame_count != eframes:
            hard_fails.append(f"Output frame_count {frame_count} != planned spec total_frames {eframes}.")

    passed = (len(hard_fails) == 0) and (not incomplete)
    status = "INCOMPLETE" if incomplete else ("PASS" if passed else "FAIL")
    return {
        "status": status,
        "backend": backend,
        "black_profile": black_profile,
        "motion_profile": motion_profile,
        "pass": passed,
        "layer1_coverage_complete": False,
        "checks_run": checks_run,
        "checks_missing": checks_missing,
        "video": {
            "width": width,
            "height": height,
            "fps": fps,
            "pix_fmt": pix_fmt,
            "color_space": c_space,
            "color_trc": c_trc,
            "color_primaries": c_prim,
            "frame_count": frame_count,
            "duration_s": duration_s,
            "black_frames_hard_s": black_hard,
            "black_frames_warn_s": black_warn,
            "raw_dup_ratio": raw_dup_ratio,
            "active_dup_ratio": active_dup_ratio,
            "active_jump_count": active_jump_count,
            "unique_visual_states": unique_visual_states,
            "state_revisit_ratio": state_revisit_ratio,
            "ping_pong_detected": ping_pong_detected,
            "luminance_flicker_events": luminance_flicker_events,
            "structural_evidence_available": structural_evidence_available,
            "web_recording_dup_ratio": web_rec_dup_ratio,
            "raw_max_freeze_s": raw_freeze_max,
            "active_max_freeze_s": active_freeze_max,
            "vfr_detected": bool(stats.get("vfr_detected", False)),
            "vfr_irregular_ratio": stats.get("vfr_irregular_ratio", 0.0),
            "max_dt_dev_ms": stats.get("max_dt_dev_ms", 0.0),
            "exempt_ranges_s": [list(r) for r in exempt_ranges],
        },
        "audio": audio_info,
        "framing_padding": framing_padding,
        "hard_fails": hard_fails,
        "warnings": warnings,
    }


def cmd_env(_args: argparse.Namespace) -> int:
    print(_dump_json(collect_env()))
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec)
    if not spec_path.exists():
        print(_dump_json({"valid": False, "errors": [f"File not found: {spec_path}"]}))
        return 1
    try:
        spec = load_json_strict(spec_path.read_text(encoding="utf-8"))
    except (ValueError, json.JSONDecodeError, OSError) as exc:
        print(_dump_json({"valid": False, "errors": [f"Invalid JSON: {exc}"]}))
        return 1
    res = analyze_assembly_spec(spec)
    print(_dump_json(res))
    return 0 if res["valid"] else 1


def cmd_probe(args: argparse.Namespace) -> int:
    try:
        media_path = Path(args.media)
        if not media_path.exists():
            print(_dump_json({"status": "FAIL", "pass": False, "hard_fails": [f"Media not found: {media_path}"]}))
            return 2

        exempt_ranges: list[tuple[float, float]] = []
        web_recording_ranges: list[tuple[float, float]] = []
        silent_pdp = bool(args.silent_pdp)
        spec_obj: dict[str, Any] | None = None
        planned_spec: dict[str, Any] | None = None

        if args.spec:
            if args.exempt:
                print(
                    _dump_json(
                        {
                            "status": "FAIL",
                            "pass": False,
                            "hard_fails": ["Cannot combine --exempt with --spec; declare static_exempt_ranges inside assembly_spec.json."],
                        }
                    )
                )
                return 2
            spec_path = Path(args.spec)
            if not spec_path.exists():
                print(_dump_json({"status": "FAIL", "pass": False, "hard_fails": [f"Spec not found: {spec_path}"]}))
                return 2
            spec_obj = load_json_strict(spec_path.read_text(encoding="utf-8"))
            if not isinstance(spec_obj, dict):
                print(_dump_json({"status": "FAIL", "pass": False, "hard_fails": ["Spec root must be JSON object."]}))
                return 2
            planned_spec = analyze_assembly_spec(spec_obj, allow_post_exec=True)
            spec_audio_mode = spec_obj.get("audio_mode")
            if args.silent_pdp and spec_audio_mode != "silent_pdp":
                print(
                    _dump_json(
                        {
                            "status": "FAIL",
                            "pass": False,
                            "hard_fails": [
                                f"Conflicting --silent-pdp flag with --spec audio_mode={spec_audio_mode!r}."
                            ],
                        }
                    )
                )
                return 2
            if spec_audio_mode == "silent_pdp":
                silent_pdp = True
            for ex in spec_obj.get("static_exempt_ranges", []) or []:
                if isinstance(ex, dict) and _is_num(ex.get("t0")) and _is_num(ex.get("t1")) and float(ex["t1"]) > float(ex["t0"]):
                    exempt_ranges.append((float(ex["t0"]), float(ex["t1"])))
            segs_list = spec_obj.get("segments") or []
            tl_list = (planned_spec or {}).get("timeline") or []
            for idx, seg in enumerate(segs_list):
                if isinstance(seg, dict) and seg.get("source_type") == "web_recording" and idx < len(tl_list):
                    rec = tl_list[idx]
                    r0, r1 = rec.get("out_t0"), rec.get("out_t1")
                    if _is_num(r0) and _is_num(r1) and float(r1) > float(r0):
                        web_recording_ranges.append((float(r0), float(r1)))

        for raw_ex in args.exempt or []:
            exempt_ranges.append(_parse_exempt_arg(raw_ex))

        backend = args.backend
        ffmpeg_bin = shutil.which("ffmpeg")
        ffprobe_bin = shutil.which("ffprobe")
        has_pyav = _has_mod("av")

        motion_profile = args.motion_profile
        if spec_obj is not None and isinstance(spec_obj.get("motion_profile"), str):
            spec_mp = spec_obj["motion_profile"].strip()
            if spec_mp in VALID_MOTION_PROFILES and motion_profile == "standard":
                motion_profile = spec_mp

        if backend == "pyav" or (backend == "auto" and has_pyav):
            if not has_pyav:
                print(_dump_json({"status": "SKIPPED_NO_MEDIA_BACKEND", "pass": None, "reason": "Requested backend 'pyav' is not installed."}))
                return 2
            res = _probe_with_pyav(
                media_path,
                exempt_ranges,
                silent_pdp,
                bool(args.screen_recording),
                args.black_profile,
                spec_obj=spec_obj,
                planned_spec=planned_spec,
                web_recording_ranges=web_recording_ranges,
                motion_profile=motion_profile,
            )
            print(_dump_json(res))
            if res.get("status") == "INCOMPLETE":
                return 2
            return 0 if res["pass"] else 1

        if backend in ("auto", "ffmpeg_cli") and ffmpeg_bin and ffprobe_bin:
            res = _probe_with_ffmpeg_cli(
                media_path,
                ffmpeg_bin,
                ffprobe_bin,
                exempt_ranges,
                silent_pdp,
                bool(args.screen_recording),
                args.black_profile,
                spec_obj=spec_obj,
                planned_spec=planned_spec,
                web_recording_ranges=web_recording_ranges,
                motion_profile=motion_profile,
            )
            print(_dump_json(res))
            if res.get("status") == "INCOMPLETE":
                return 2
            return 0 if res["pass"] else 1

        print(
            _dump_json(
                {
                    "status": "SKIPPED_NO_MEDIA_BACKEND",
                    "pass": None,
                    "reason": "Neither PyAV nor ffmpeg+ffprobe was found in the current Python/OS environment.",
                }
            )
        )
        return 2
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        print(_dump_json({"status": "ERROR", "pass": False, "hard_fails": [f"Probe input/execution error: {exc}"]}))
        return 2
    except Exception as exc:
        print(_dump_json({"status": "ERROR", "pass": False, "hard_fails": [f"Probe unexpected media error: {exc}"]}))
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
    dst = np_mod.arange(out_len, dtype=np_mod.float64)
    src = (dst + 0.5) * (in_len / float(out_len)) - 0.5
    i0 = np_mod.floor(src).astype(np_mod.int64)
    frac = src - i0
    a = -0.5

    t_m1 = 1.0 + frac
    w_m1 = a * (t_m1 ** 3) - 5.0 * a * (t_m1 ** 2) + 8.0 * a * t_m1 - 4.0 * a
    t_0 = frac
    w_0 = (a + 2.0) * (t_0 ** 3) - (a + 3.0) * (t_0 ** 2) + 1.0
    t_1 = 1.0 - frac
    w_1 = (a + 2.0) * (t_1 ** 3) - (a + 3.0) * (t_1 ** 2) + 1.0
    t_2 = 2.0 - frac
    w_2 = a * (t_2 ** 3) - 5.0 * a * (t_2 ** 2) + 8.0 * a * t_2 - 4.0 * a

    w_sum = w_m1 + w_0 + w_1 + w_2
    w_m1 = (w_m1 / w_sum).astype(np_mod.float32)
    w_0 = (w_0 / w_sum).astype(np_mod.float32)
    w_1 = (w_1 / w_sum).astype(np_mod.float32)
    w_2 = (w_2 / w_sum).astype(np_mod.float32)

    idx_m1 = np_mod.clip(i0 - 1, 0, in_len - 1)
    idx_0 = np_mod.clip(i0, 0, in_len - 1)
    idx_1 = np_mod.clip(i0 + 1, 0, in_len - 1)
    idx_2 = np_mod.clip(i0 + 2, 0, in_len - 1)

    if axis == 1:
        return (
            arr[:, idx_m1] * w_m1[None, :]
            + arr[:, idx_0] * w_0[None, :]
            + arr[:, idx_1] * w_1[None, :]
            + arr[:, idx_2] * w_2[None, :]
        )
    return (
        arr[idx_m1, :] * w_m1[:, None]
        + arr[idx_0, :] * w_0[:, None]
        + arr[idx_1, :] * w_1[:, None]
        + arr[idx_2, :] * w_2[:, None]
    )


def _bicubic_resize_plane(plane: Any, out_h: int, out_w: int, np_mod: Any) -> Any:
    tmp = _bicubic_resize_1d(plane.astype(np_mod.float32), out_w, 1, np_mod)
    return _bicubic_resize_1d(tmp, out_h, 0, np_mod)


def _rotation_from_display_matrix(raw_bytes: bytes) -> int | None:
    if len(raw_bytes) < 36:
        return None
    try:
        m = struct.unpack("9i", raw_bytes[:36])
    except struct.error:
        return None
    s0 = math.hypot(float(m[0]), float(m[3]))
    s1 = math.hypot(float(m[1]), float(m[4]))
    if s0 <= 1e-6 or s1 <= 1e-6:
        return None
    ccw_deg = -math.degrees(math.atan2(float(m[1]) / s1, float(m[0]) / s0))
    if not math.isfinite(ccw_deg):
        return None
    return (int(round((-ccw_deg) / 90.0)) * 90) % 360


def _extract_side_data_rotation(side_data: Any) -> int | None:
    if not side_data:
        return None
    items: list[tuple[str, Any]] = []
    if hasattr(side_data, "keys"):
        for k in side_data.keys():
            items.append((str(k), side_data[k]))
    else:
        for entry in side_data:
            tname = str(getattr(entry, "type", "") or getattr(entry, "name", "") or entry)
            items.append((tname, entry))
    for kname, val in items:
        if "DISPLAYMATRIX" not in kname.upper() and "ROTAT" not in kname.upper():
            continue
        rot_attr = getattr(val, "rotation", None)
        if _is_num(rot_attr):
            return (int(round((-float(rot_attr)) / 90.0)) * 90) % 360
        try:
            raw = bytes(val)
        except Exception:
            raw = b""
        if len(raw) >= 36:
            parsed = _rotation_from_display_matrix(raw)
            if parsed is not None:
                return parsed
    return None


def _extract_stream_rotation(stream: Any, frame: Any = None) -> int:
    if frame is not None:
        frot = getattr(frame, "rotation", None)
        if _is_num(frot) and abs(float(frot)) > 1e-3:
            return (int(round((-float(frot)) / 90.0)) * 90) % 360
        sd_rot = _extract_side_data_rotation(getattr(frame, "side_data", None))
        if sd_rot is not None and sd_rot != 0:
            return sd_rot
    stream_sd_rot = _extract_side_data_rotation(getattr(stream, "side_data", None))
    if stream_sd_rot is not None and stream_sd_rot != 0:
        return stream_sd_rot
    for obj in (stream, frame):
        md = getattr(obj, "metadata", None) or {}
        if isinstance(md, dict):
            for k, v in md.items():
                if isinstance(k, str) and k.strip().lower() == "rotate":
                    try:
                        return (int(round(float(v) / 90.0)) * 90) % 360
                    except (TypeError, ValueError):
                        pass
    return 0


def _parse_sar_ratio(raw_sar: object) -> float:
    if raw_sar is None or isinstance(raw_sar, bool):
        return 1.0
    if isinstance(raw_sar, (int, float, Fraction)):
        try:
            val = float(raw_sar)
            return val if (math.isfinite(val) and val > 0.0) else 1.0
        except (TypeError, ValueError, ZeroDivisionError):
            return 1.0
    s = str(raw_sar).strip()
    if not s or s.upper() == "N/A":
        return 1.0
    for sep in (":", "/"):
        if sep in s:
            parts = s.split(sep, 1)
            try:
                num = float(parts[0].strip())
                den = float(parts[1].strip())
                if num > 0.0 and den > 0.0 and math.isfinite(num / den):
                    return num / den
            except (ValueError, ZeroDivisionError):
                return 1.0
            return 1.0
    val_f = _safe_float(s)
    return val_f if (val_f is not None and val_f > 0.0) else 1.0


def _extract_ffprobe_rotation(stream_meta: dict[str, Any]) -> int:
    for entry in stream_meta.get("side_data_list") or []:
        if not isinstance(entry, dict):
            continue
        sd_type = str(entry.get("side_data_type") or "").upper()
        if "DISPLAY MATRIX" not in sd_type and "ROTAT" not in sd_type:
            continue
        rot_val = _safe_float(entry.get("rotation"))
        if rot_val is not None and abs(rot_val) > 1e-3:
            return (int(round((-rot_val) / 90.0)) * 90) % 360
    tags = stream_meta.get("tags") or {}
    if isinstance(tags, dict):
        for k, v in tags.items():
            if isinstance(k, str) and k.strip().lower() == "rotate":
                rot_val = _safe_float(v)
                if rot_val is not None:
                    return (int(round(rot_val / 90.0)) * 90) % 360
    return 0


def _compute_display_dims(width: int, height: int, sar: float, rotation_deg: int) -> tuple[int, int]:
    if width <= 0 or height <= 0:
        return (0, 0)
    dw, dh = int(width), int(height)
    if math.isfinite(sar) and sar > 0.0 and abs(sar - 1.0) > 1e-3:
        if sar > 1.0:
            dw = max(1, int(round(dw * sar)))
        else:
            dh = max(1, int(round(dh / sar)))
    if rotation_deg in (90, 270):
        return (dh, dw)
    return (dw, dh)


def _compute_pre_rot_work_dims(width: int, height: int, sar: float, max_dim: int = FRAMING_PROBE_WORK_MAX_DIM) -> tuple[int, int]:
    if width <= 0 or height <= 0:
        return (0, 0)
    w_sar, h_sar = int(width), int(height)
    if math.isfinite(sar) and sar > 0.0 and abs(sar - 1.0) > 1e-3:
        if sar > 1.0:
            w_sar = max(1, int(round(w_sar * sar)))
        else:
            h_sar = max(1, int(round(h_sar / sar)))
    longest = max(w_sar, h_sar)
    if longest <= max_dim:
        return (w_sar, h_sar)
    scale = max_dim / float(longest)
    tw = max(16, int(round(w_sar * scale)))
    th = max(16, int(round(h_sar * scale)))
    if tw % 2 != 0 and tw > 16:
        tw -= 1
    if th % 2 != 0 and th > 16:
        th -= 1
    return (tw, th)


def _rotate_ndarray(arr: Any, rotation_deg: int, np_mod: Any) -> Any:
    if rotation_deg == 90:
        return np_mod.rot90(arr, k=-1)
    if rotation_deg == 180:
        return np_mod.rot90(arr, k=2)
    if rotation_deg == 270:
        return np_mod.rot90(arr, k=1)
    return arr


def _fp_empty_scores() -> dict[str, float]:
    return {
        "letterbox_ratio": 0.0,
        "pillarbox_ratio": 0.0,
        "blur_pad_ratio": 0.0,
        "blur_pad_feather_ratio": 0.0,
        "max_border_depth_ratio": 0.0,
    }


def _fp_make_incomplete_result(
    *,
    backend: str,
    reason_codes: list[str],
    notes: list[str],
    screen_recording: bool = False,
    display_width: int = 0,
    display_height: int = 0,
    rotation_deg: int = 0,
    sar: float = 1.0,
    duration_s: float = 0.0,
    sampled_timestamps_s: list[float] | None = None,
    valid_frame_count: int = 0,
    skipped_dark_frames: int = 0,
) -> dict[str, Any]:
    dedup_codes: list[str] = []
    for c in reason_codes:
        if c not in dedup_codes:
            dedup_codes.append(c)
    if "FRAMING_PROBE_INCOMPLETE" not in dedup_codes:
        dedup_codes.append("FRAMING_PROBE_INCOMPLETE")
    return {
        "algorithm_version": FRAMING_PROBE_ALGORITHM_VERSION,
        "status": "INCOMPLETE",
        "verdict": "INCOMPLETE",
        "backend": backend,
        "screen_recording_context": bool(screen_recording),
        "reason_codes": dedup_codes,
        "display_width": int(display_width),
        "display_height": int(display_height),
        "rotation_deg": int(rotation_deg),
        "sar": round(float(sar) if (math.isfinite(sar) and sar > 0.0) else 1.0, 6),
        "duration_s": round(float(duration_s) if math.isfinite(duration_s) else 0.0, 4),
        "sampled_timestamps_s": list(sampled_timestamps_s or []),
        "valid_frame_count": int(valid_frame_count),
        "skipped_dark_frames": int(skipped_dark_frames),
        "scores": _fp_empty_scores(),
        "detections": [],
        "notes": list(notes),
    }


def _fp_gaussian_blur_2d(arr: Any, sigma: float, np_mod: Any) -> Any:
    if sigma <= 0.3:
        return arr.astype(np_mod.float32)
    radius = max(1, int(round(3.0 * sigma)))
    x = np_mod.arange(-radius, radius + 1, dtype=np_mod.float32)
    kernel = np_mod.exp(-0.5 * (x / max(sigma, 1e-3)) ** 2)
    kernel = kernel / float(kernel.sum())
    a = arr.astype(np_mod.float32)
    if a.ndim == 2:
        h, w = int(a.shape[0]), int(a.shape[1])
        pad_x = np_mod.pad(a, ((0, 0), (radius, radius)), mode="edge")
        tmp = np_mod.zeros((h, w), dtype=np_mod.float32)
        for i, wv in enumerate(kernel):
            tmp += float(wv) * pad_x[:, i : i + w]
        pad_y = np_mod.pad(tmp, ((radius, radius), (0, 0)), mode="edge")
        out = np_mod.zeros((h, w), dtype=np_mod.float32)
        for i, wv in enumerate(kernel):
            out += float(wv) * pad_y[i : i + h, :]
        return out
    return np_mod.stack([_fp_gaussian_blur_2d(a[:, :, c], sigma, np_mod) for c in range(int(a.shape[2]))], axis=-1)


def _fp_resize_2d(arr: Any, out_h: int, out_w: int, np_mod: Any) -> Any:
    h, w = int(arr.shape[0]), int(arr.shape[1])
    if h == out_h and w == out_w:
        return arr.astype(np_mod.float32)
    ys = np_mod.clip(np_mod.linspace(0.0, max(0, h - 1), out_h), 0.0, max(0, h - 1))
    xs = np_mod.clip(np_mod.linspace(0.0, max(0, w - 1), out_w), 0.0, max(0, w - 1))
    y0 = np_mod.floor(ys).astype(np_mod.int32)
    x0 = np_mod.floor(xs).astype(np_mod.int32)
    y1 = np_mod.minimum(y0 + 1, max(0, h - 1))
    x1 = np_mod.minimum(x0 + 1, max(0, w - 1))
    wy = (ys - y0).astype(np_mod.float32)
    wx = (xs - x0).astype(np_mod.float32)
    a = arr.astype(np_mod.float32)
    if a.ndim == 2:
        top = a[y0[:, None], x0[None, :]] * (1.0 - wx[None, :]) + a[y0[:, None], x1[None, :]] * wx[None, :]
        bot = a[y1[:, None], x0[None, :]] * (1.0 - wx[None, :]) + a[y1[:, None], x1[None, :]] * wx[None, :]
        return top * (1.0 - wy[:, None]) + bot * wy[:, None]
    return np_mod.stack([_fp_resize_2d(a[:, :, c], out_h, out_w, np_mod) for c in range(int(a.shape[2]))], axis=-1)


def _fp_laplacian_abs(gray: Any, np_mod: Any) -> Any:
    g = gray.astype(np_mod.float32)
    p = np_mod.pad(g, 1, mode="edge")
    return np_mod.abs(4.0 * g - p[:-2, 1:-1] - p[2:, 1:-1] - p[1:-1, :-2] - p[1:-1, 2:])


def _fp_sobel_axis(gray: Any, axis: int, np_mod: Any) -> Any:
    g = gray.astype(np_mod.float32)
    p = np_mod.pad(g, 1, mode="edge")
    if axis == 0:
        return np_mod.abs(
            (p[2:, :-2] + 2.0 * p[2:, 1:-1] + p[2:, 2:]) - (p[:-2, :-2] + 2.0 * p[:-2, 1:-1] + p[:-2, 2:])
        )
    return np_mod.abs(
        (p[:-2, 2:] + 2.0 * p[1:-1, 2:] + p[2:, 2:]) - (p[:-2, :-2] + 2.0 * p[1:-1, :-2] + p[2:, :-2])
    )


def _fp_dilate_mask_2d(mask: Any, ry: int, rx: int, np_mod: Any) -> Any:
    out = mask.copy()
    h, w = int(out.shape[0]), int(out.shape[1])
    if rx > 0 and w > 0:
        px = np_mod.pad(out, ((0, 0), (rx, rx)), mode="constant", constant_values=False)
        tmp = out.copy()
        for dx in range(-rx, rx + 1):
            if dx != 0:
                tmp |= px[:, rx + dx : rx + dx + w]
        out = tmp
    if ry > 0 and h > 0:
        py = np_mod.pad(out, ((ry, ry), (0, 0)), mode="constant", constant_values=False)
        tmp = out.copy()
        for dy in range(-ry, ry + 1):
            if dy != 0:
                tmp |= py[ry + dy : ry + dy + h, :]
        out = tmp
    return out


def _fp_pearson_corr(a: Any, b: Any, np_mod: Any, min_std: float = 1.5, mask: Any = None) -> float:
    if mask is not None:
        if a.ndim == 3 and mask.ndim == 2:
            af = a[mask, :].ravel().astype(np_mod.float64)
            bf = b[mask, :].ravel().astype(np_mod.float64)
        else:
            af = a[mask].ravel().astype(np_mod.float64)
            bf = b[mask].ravel().astype(np_mod.float64)
    else:
        af = a.ravel().astype(np_mod.float64)
        bf = b.ravel().astype(np_mod.float64)
    if af.size < 16 or bf.size != af.size:
        return 0.0
    sa = float(af.std())
    sb = float(bf.std())
    if not (math.isfinite(sa) and math.isfinite(sb)) or sa < min_std or sb < min_std:
        return 0.0
    val = float(np_mod.dot(af - float(af.mean()), bf - float(bf.mean())) / (af.size * sa * sb))
    return val if math.isfinite(val) else 0.0


def _fp_rgb_to_full_gray(rgb: Any, np_mod: Any) -> Any:
    f = rgb.astype(np_mod.float32)
    return 0.2126 * f[:, :, 0] + 0.7152 * f[:, :, 1] + 0.0722 * f[:, :, 2]


def _fp_is_dark_gray(gray: Any, np_mod: Any) -> bool:
    f_mean = float(gray.mean())
    f_p95 = float(np_mod.percentile(gray, 95))
    f_p98 = float(np_mod.percentile(gray, 98))
    return (f_mean <= 10.0 and f_p95 <= 18.0) or f_p98 <= 16.0


def _fp_extract_fast_gray(frame: Any, rot: int, np_mod: Any) -> Any | None:
    fw, fh = int(frame.width or 0), int(frame.height or 0)
    if fw < 16 or fh < 16:
        return None
    fmt = getattr(frame, "format", None)
    fmt_n = str(getattr(fmt, "name", "") or "").lower()
    comps = getattr(fmt, "components", None) or ()
    max_bits = max((int(getattr(c, "bits", 8) or 8) for c in comps), default=8)
    is_high_bit = max_bits > 8 or any(tok in fmt_n for tok in ("10", "12", "14", "16", "p010", "p016", "f32"))
    is_8bit_yuv_plane = (
        not is_high_bit
        and len(frame.planes) > 0
        and fmt_n.startswith(("yuv", "nv12", "nv21", "gray"))
        and not fmt_n.startswith(("yuyv", "uyvy"))
    )
    if is_8bit_yuv_plane:
        p0 = frame.planes[0]
        ls = int(p0.line_size)
        raw_y = np_mod.frombuffer(p0, dtype=np_mod.uint8)
        if raw_y.size >= fh * ls and ls >= fw:
            y2d = raw_y[: fh * ls].reshape(fh, ls)[:, :fw]
            sy = max(1, fh // 96)
            sx = max(1, fw // 96)
            sub_y = y2d[::sy, ::sx].astype(np_mod.float32)
            if fmt_n.startswith("yuv") and not fmt_n.startswith("yuvj") and getattr(frame, "color_range", 0) != 2:
                sub_y = np_mod.clip((sub_y - 16.0) * (255.0 / 219.0), 0.0, 255.0)
            return _rotate_ndarray(sub_y, rot, np_mod)
    scale = min(1.0, 96.0 / float(max(fw, fh)))
    tw = max(16, int(round(fw * scale)))
    th = max(16, int(round(fh * scale)))
    rf = frame.reformat(width=tw, height=th, format="rgb24", interpolation="AREA")
    return _fp_rgb_to_full_gray(_rotate_ndarray(rf.to_ndarray(), rot, np_mod), np_mod)


def _fp_fast_border_anomaly(gray_small: Any, np_mod: Any) -> tuple[bool, tuple[float, float, float, float]]:
    h, w = int(gray_small.shape[0]), int(gray_small.shape[1])
    if h < 12 or w < 12:
        return (False, (0.0, 0.0, 1.0, 1.0))
    g = gray_small.astype(np_mod.float32)

    def _strip_dark_score(strip: Any) -> float:
        raw_df = float((strip <= 18.0).mean())
        if raw_df >= 0.72:
            return raw_df
        if raw_df >= 0.45:
            clean = strip[strip < 80.0]
            if clean.size >= int(strip.size * 0.45):
                return max(raw_df, float((clean <= 18.0).mean()))
        return raw_df

    bd_hn = max(2, int(round(h * 0.06)))
    bd_hw = max(3, int(round(h * 0.12)))
    bd_wn = max(2, int(round(w * 0.06)))
    bd_ww = max(3, int(round(w * 0.12)))
    tb_dark = max(
        _strip_dark_score(g[:bd_hn, :]),
        _strip_dark_score(g[h - bd_hn :, :]),
        _strip_dark_score(g[:bd_hw, :]),
        _strip_dark_score(g[h - bd_hw :, :]),
    )
    lr_dark = max(
        _strip_dark_score(g[:, :bd_wn]),
        _strip_dark_score(g[:, w - bd_wn :]),
        _strip_dark_score(g[:, :bd_ww]),
        _strip_dark_score(g[:, w - bd_ww :]),
    )

    grad = np_mod.abs(g[:-1, 1:] - g[:-1, :-1]) + np_mod.abs(g[1:, :-1] - g[:-1, :-1])
    gh, gw = int(grad.shape[0]), int(grad.shape[1])
    g_crop = g[:gh, :gw]
    row_wf = (g_crop >= 235.0).mean(axis=1)
    bright_m = (g_crop >= 195.0) & (row_wf < 0.80)[:, None]
    txt_m = _fp_dilate_mask_2d(bright_m, 1, 1, np_mod)
    keep_m = ~txt_m

    def _masked_mean(arr_g: Any, km: Any) -> float:
        if km.any() and float(km.mean()) >= 0.20:
            return float(arr_g[km].mean())
        return float(arr_g.mean())

    gb_h = max(2, int(round(gh * 0.10)))
    gb_w = max(2, int(round(gw * 0.10)))
    mid_tb = _masked_mean(grad[gh // 3 : max(gh // 3 + 2, (2 * gh) // 3), :], keep_m[gh // 3 : max(gh // 3 + 2, (2 * gh) // 3), :])
    mid_lr = _masked_mean(grad[:, gw // 3 : max(gw // 3 + 2, (2 * gw) // 3)], keep_m[:, gw // 3 : max(gw // 3 + 2, (2 * gw) // 3)])
    top_g = _masked_mean(grad[:gb_h, :], keep_m[:gb_h, :])
    bot_g = _masked_mean(grad[gh - gb_h :, :], keep_m[gh - gb_h :, :])
    lft_g = _masked_mean(grad[:, :gb_w], keep_m[:, :gb_w])
    rgt_g = _masked_mean(grad[:, gw - gb_w :], keep_m[:, gw - gb_w :])
    tb_blur = (min(top_g, bot_g) / mid_tb) if mid_tb >= 2.0 else 1.0
    lr_blur = (min(lft_g, rgt_g) / mid_lr) if mid_lr >= 2.0 else 1.0
    sig = (tb_dark, lr_dark, tb_blur, lr_blur)
    is_anom = tb_dark >= 0.72 or lr_dark >= 0.72 or tb_blur <= 0.30 or lr_blur <= 0.30
    return (is_anom, sig)


def _fp_analyze_black_axis(gray: Any, max_scan_depth_ratio: float, np_mod: Any) -> dict[str, Any] | None:
    length, span = int(gray.shape[0]), int(gray.shape[1])
    min_d = max(4, int(round(length * 0.06)))
    max_d = min(length // 2 - 4, int(round(length * max_scan_depth_ratio)))
    if max_d < min_d or span < 16 or length < 32:
        return None

    dark_mask = gray <= 18.0
    row_dark_frac = dark_mask.mean(axis=1)
    row_p50 = np_mod.percentile(gray, 50, axis=1)
    row_p90 = np_mod.percentile(gray, 90, axis=1)
    margin = max(2, int(round(span * 0.06)))

    def _row_text_masked_dark(g_arr: Any, rdf_arr: Any, r_idx: int) -> tuple[bool, float]:
        row_vals = g_arr[r_idx, :]
        df = float(rdf_arr[r_idx])
        if df < 0.14:
            return (False, df)
        m_px = np_mod.concatenate([row_vals[:margin], row_vals[span - margin :]])
        margins_pure_black = float(m_px.mean()) <= 8.0 and float(m_px.std()) <= 4.5 and float((m_px <= 18.0).mean()) >= 0.94
        left_m = float(row_vals[:margin].mean())
        right_m = float(row_vals[span - margin :].mean())
        margins_dark = left_m <= 14.0 and right_m <= 14.0
        dk_all = row_vals[row_vals <= 18.0]
        if not margins_pure_black:
            if dk_all.size == 0 or float(dk_all.mean()) > 9.0 or float(dk_all.std()) > 4.5:
                return (False, df)
        if margins_dark and df >= 0.55 and float(np_mod.percentile(row_vals, 50)) <= 12.0:
            if margins_pure_black or (dk_all.size > 0 and float(dk_all.mean()) <= 9.0 and float(dk_all.std()) <= 4.5):
                return (True, max(df, 0.92))
        if not (df >= 0.85 or margins_dark):
            return (False, df)
        mid_row = row_vals[margin : span - margin]
        thr_txt = (
            max(8.0, float(m_px.mean()) + 6.0)
            if (margins_pure_black and mid_row.size > 0 and float(mid_row.max()) >= 22.0)
            else (18.0 if margins_pure_black else (22.0 if margins_dark else 50.0))
        )
        bright_row = row_vals > thr_txt
        if r_idx > 0 and float(rdf_arr[r_idx - 1]) >= 0.14:
            prev_vals = g_arr[r_idx - 1, :]
            if float(prev_vals[:margin].mean()) <= 14.0 and float(prev_vals[span - margin :].mean()) <= 14.0:
                bright_row = bright_row | (prev_vals > thr_txt)
        if r_idx + 1 < max_d and float(rdf_arr[r_idx + 1]) >= 0.14:
            nxt_vals = g_arr[r_idx + 1, :]
            if float(nxt_vals[:margin].mean()) <= 14.0 and float(nxt_vals[span - margin :].mean()) <= 14.0:
                bright_row = bright_row | (nxt_vals > thr_txt)
        if margins_dark:
            bright_row = bright_row.copy()
            bright_row[:margin] = False
            bright_row[span - margin :] = False
        txt_1d = _fp_dilate_mask_2d(bright_row[None, :], 0, 1, np_mod)[0]
        clean = row_vals[~txt_1d]
        if clean.size < max(8, int(span * 0.14)):
            return (False, df)
        clean_df = float((clean <= 18.0).mean())
        clean_p50 = float(np_mod.percentile(clean, 50))
        dk = clean[clean <= 18.0]
        if dk.size == 0:
            return (False, clean_df)
        ok_row = (
            clean_df >= 0.90
            and clean_p50 <= 12.0
            and float(dk.mean()) <= 9.5
            and float(dk.std()) <= 5.0
        )
        return (ok_row, clean_df)

    def _scan_side(from_end: bool) -> dict[str, Any] | None:
        g = gray[::-1, :] if from_end else gray
        rdf = row_dark_frac[::-1] if from_end else row_dark_frac
        rp50 = row_p50[::-1] if from_end else row_p50
        rp90 = row_p90[::-1] if from_end else row_p90

        d = 0
        row_clean_dfs: list[float] = []
        while d < max_d:
            df = float(rdf[d])
            p50 = float(rp50[d])
            p90 = float(rp90[d])
            if df >= 0.94 and p50 <= 12.0 and p90 <= 18.0:
                row_clean_dfs.append(df)
                d += 1
                continue
            ok_txt, cdf = _row_text_masked_dark(g, rdf, d)
            if ok_txt:
                row_clean_dfs.append(cdf)
                d += 1
                continue
            break

        while d > 0 and row_clean_dfs[d - 1] < 0.75:
            d -= 1
        if d < min_d:
            return None

        band = g[:d, :]
        raw_band_dark_frac = float((band <= 18.0).mean())
        raw_bright_frac = float((band >= 50.0).mean())
        band_txt_mask = np_mod.zeros(band.shape, dtype=bool)
        if raw_band_dark_frac >= 0.40 and 0.0 < raw_bright_frac <= 0.55:
            band_txt_mask = _fp_dilate_mask_2d(band >= 50.0, 1, 1, np_mod)
        if raw_band_dark_frac >= 0.40:
            for br in range(d):
                rv = band[br, :]
                m_row = np_mod.concatenate([rv[:margin], rv[span - margin :]])
                if (
                    float((rv <= 18.0).mean()) >= 0.14
                    and float(m_row.mean()) <= 14.0
                    and float((m_row <= 18.0).mean()) >= 0.90
                ):
                    mid_slice = rv[margin : span - margin]
                    m_pure = (
                        float(m_row.mean()) <= 8.0
                        and float(m_row.std()) <= 4.5
                        and float((m_row <= 18.0).mean()) >= 0.94
                    )
                    mid_thr = (
                        max(8.0, float(m_row.mean()) + 6.0)
                        if (m_pure and mid_slice.size > 0 and float(mid_slice.max()) >= 22.0)
                        else 18.0
                    )
                    mid_non_dark = mid_slice > mid_thr
                    if mid_non_dark.any():
                        band_txt_mask[br, margin : span - margin] |= _fp_dilate_mask_2d(mid_non_dark[None, :], 0, 1, np_mod)[0]
                    elif float(m_row.mean()) <= 8.0 and float(mid_slice.mean()) > 8.0:
                        band_txt_mask[br, margin : span - margin] = True
        if float(band_txt_mask.mean()) > 0.65:
            return None
        clean_band = band[~band_txt_mask]
        if clean_band.size < int(band.size * 0.35):
            return None

        band_dark_frac = float((clean_band <= 18.0).mean())
        band_p50 = float(np_mod.percentile(clean_band, 50))
        band_p90 = float(np_mod.percentile(clean_band, 90))
        dk_px = clean_band[clean_band <= 18.0]
        if dk_px.size == 0:
            return None
        dark_mean = float(dk_px.mean())
        dark_std = float(dk_px.std())
        if (
            band_dark_frac < 0.90
            or band_p50 > 12.0
            or band_p90 > 18.0
            or dark_mean > 9.5
            or dark_std > 5.0
        ):
            return None

        gap = max(2, min(8, int(round(length * 0.03))))
        out_start = max(0, d - gap)
        out_strip = g[out_start:d, :]
        out_txt_strip = band_txt_mask[out_start:d, :]
        in_strip = g[d : min(length, d + gap), :]
        if out_strip.shape[0] == 0 or in_strip.shape[0] == 0:
            return None

        k_slices = 8
        out_dark_slices = 0
        step_jump_slices = 0
        aligned_slices = 0
        search_lo = max(0, d - gap)
        search_hi = min(length, d + gap + 1)
        for ks in range(k_slices):
            x0 = (ks * span) // k_slices
            x1 = max(x0 + 1, ((ks + 1) * span) // k_slices)
            o_sl = out_strip[:, x0:x1]
            o_tm = out_txt_strip[:, x0:x1]
            o_clean = o_sl[~o_tm] if (~o_tm).any() else o_sl.ravel()
            i_sl = in_strip[:, x0:x1]
            o_med = float(np_mod.median(o_clean))
            if o_med <= 14.0:
                out_dark_slices += 1
                o_mean = float(o_clean.mean())
                i_mean = float(i_sl.mean())
                i_p80 = float(np_mod.percentile(i_sl, 80))
                i_df = float((i_sl <= 18.0).mean())
                if (i_mean - o_mean >= 10.0) or (i_p80 >= 26.0) or (i_df <= 0.70):
                    step_jump_slices += 1
                win = g[search_lo:search_hi, x0:x1].copy()
                if search_lo < d:
                    ov_rows = min(d, search_hi) - search_lo
                    ov_mask = band_txt_mask[search_lo : search_lo + ov_rows, x0:x1]
                    win[:ov_rows][ov_mask] = 0.0
                row_means = win.mean(axis=1)
                row_p80s = np_mod.percentile(win, 80, axis=1)
                hits = np_mod.where((row_means > 20.0) | (row_p80s > 24.0))[0]
                if hits.size > 0:
                    first_y = search_lo + int(hits[0])
                    if abs(first_y - d) <= 2:
                        aligned_slices += 1

        if out_dark_slices < 7 or step_jump_slices < 5 or aligned_slices < 4:
            return None

        has_text = bool(
            (float((band >= 30.0).mean()) >= 0.001 or float((band >= 90.0).mean()) >= 0.0004)
            and raw_band_dark_frac < 0.9995
        )
        return {
            "depth": d,
            "depth_ratio": d / float(length),
            "band_dark_frac": band_dark_frac,
            "dark_mean": dark_mean,
            "dark_std": dark_std,
            "step_jump_slices": step_jump_slices,
            "aligned_slices": aligned_slices,
            "has_text_overlay": has_text,
        }

    near = _scan_side(False)
    far = _scan_side(True)
    if near is None and far is None:
        return None

    d_near = near["depth"] if near is not None else 0
    d_far = far["depth"] if far is not None else 0
    interior = gray[d_near : length - d_far, :]
    if interior.shape[0] < max(8, int(round(length * 0.14))):
        return None
    int_mean = float(interior.mean())
    int_std = float(interior.std())
    int_p90 = float(np_mod.percentile(interior, 90))
    if int_p90 < 32.0 or (int_mean < 20.0 and int_std < 14.0):
        return None

    if near is not None and far is not None:
        return {
            "sides": "both",
            "near_depth_ratio": near["depth_ratio"],
            "far_depth_ratio": far["depth_ratio"],
            "max_depth_ratio": max(near["depth_ratio"], far["depth_ratio"]),
            "dark_frac": 0.5 * (near["band_dark_frac"] + far["band_dark_frac"]),
            "has_text_overlay": bool(near["has_text_overlay"] or far["has_text_overlay"]),
        }

    single = near if near is not None else far
    assert single is not None
    if single["has_text_overlay"] and single["depth_ratio"] < 0.16:
        return None
    if (
        single["depth_ratio"] < 0.10
        or single["band_dark_frac"] < 0.95
        or single["dark_mean"] > 7.5
        or single["dark_std"] > 3.8
        or single["step_jump_slices"] < 6
        or single["aligned_slices"] < 6
    ):
        return None
    return {
        "sides": "near" if near is not None else "far",
        "near_depth_ratio": single["depth_ratio"] if near is not None else 0.0,
        "far_depth_ratio": single["depth_ratio"] if far is not None else 0.0,
        "max_depth_ratio": single["depth_ratio"],
        "dark_frac": single["band_dark_frac"],
        "has_text_overlay": bool(single["has_text_overlay"]),
    }


def _fp_analyze_blur_axis(
    rgb: Any,
    gray: Any,
    max_scan_depth_ratio: float,
    np_mod: Any,
) -> dict[str, Any] | None:
    length, span = int(gray.shape[0]), int(gray.shape[1])
    min_d = max(4, int(round(length * 0.06)))
    max_d = min(length // 2 - 4, int(round(length * max_scan_depth_ratio)))
    if max_d < min_d or span < 24 or length < 48:
        return None

    lap = _fp_laplacian_abs(gray, np_mod)
    rgb_f = rgb.astype(np_mod.float32)
    chroma = np_mod.max(rgb_f, axis=2) - np_mod.min(rgb_f, axis=2)
    row_p15 = np_mod.percentile(gray, 15, axis=1)
    row_white_frac = (gray >= 235.0).mean(axis=1)
    bright_text = (
        ((chroma <= 55.0) & (gray >= 195.0))
        | ((chroma <= 72.0) & (gray >= 130.0) & (gray >= row_p15[:, None] + 28.0) & (lap >= 8.0))
    )
    bright_text &= (row_white_frac < 0.80)[:, None]
    text_mask = _fp_dilate_mask_2d(bright_text, 2, 2, np_mod)
    keep_mask = ~text_mask

    row_lap = np_mod.empty(length, dtype=np_mod.float32)
    keep_counts = keep_mask.sum(axis=1)
    min_keep_row = max(4, int(round(span * 0.15)))
    raw_row_lap = lap.mean(axis=1)
    for ry in range(length):
        if int(keep_counts[ry]) >= min_keep_row:
            row_lap[ry] = float(lap[ry, keep_mask[ry]].mean())
        else:
            row_lap[ry] = float(raw_row_lap[ry])

    core_lo = min(length // 2 - 2, max(max_d, int(round(length * 0.42))))
    core_hi = max(core_lo + 4, length - core_lo)
    c_med = float(np_mod.median(row_lap[core_lo:core_hi]))
    if not math.isfinite(c_med) or c_med < 2.5:
        return None

    k3 = np_mod.array([0.25, 0.5, 0.25], dtype=np_mod.float32)
    s_lap = np_mod.convolve(np_mod.pad(row_lap, 1, mode="edge"), k3, mode="valid")
    low_thr = max(1.0, 0.22 * c_med)
    high_thr = max(2.0, 0.45 * c_med)
    hi70_thr = max(2.5, 0.70 * c_med)

    def _scan_low(arr_1d: Any) -> int:
        idx = 0
        while idx < max_d:
            if float(arr_1d[idx]) <= low_thr:
                idx += 1
                continue
            if idx + 2 < max_d and float(arr_1d[idx + 1]) <= low_thr and float(arr_1d[idx + 2]) <= low_thr:
                idx += 1
                continue
            break
        return idx

    d_near_low = _scan_low(s_lap)
    rev_s_lap = s_lap[::-1]
    d_far_low = _scan_low(rev_s_lap)
    near_has = d_near_low >= min_d
    far_has = d_far_low >= min_d
    if not near_has and not far_has:
        return None

    hi_cap = min(max_d + int(round(length * 0.14)), length // 2 - 3)

    def _scan_rise(arr_1d: Any, start_idx: int, thr: float) -> int:
        idx = start_idx
        while idx < hi_cap and float(arr_1d[idx]) < thr:
            idx += 1
        return idx

    d_near_hi = _scan_rise(s_lap, d_near_low, high_thr) if near_has else 0
    d_near_70 = _scan_rise(s_lap, d_near_low, hi70_thr) if near_has else 0
    d_far_hi = _scan_rise(rev_s_lap, d_far_low, high_thr) if far_has else 0
    d_far_70 = _scan_rise(rev_s_lap, d_far_low, hi70_thr) if far_has else 0

    sob = _fp_sobel_axis(gray, axis=0, np_mod=np_mod)
    row_sob = np_mod.empty(length, dtype=np_mod.float32)
    raw_row_sob = sob.mean(axis=1)
    for ry in range(length):
        if int(keep_counts[ry]) >= min_keep_row:
            row_sob[ry] = float(sob[ry, keep_mask[ry]].mean())
        else:
            row_sob[ry] = float(raw_row_sob[ry])

    def _col_demeaned_corr(band_g: Any, cand_g: Any, km: Any) -> float:
        bh, bw = int(band_g.shape[0]), int(band_g.shape[1])
        b_res = np_mod.empty_like(band_g, dtype=np_mod.float32)
        c_res = np_mod.empty_like(cand_g, dtype=np_mod.float32)
        valid_2d = km.copy()
        for cx in range(bw):
            col_k = km[:, cx]
            if int(col_k.sum()) >= 3:
                b_res[:, cx] = band_g[:, cx] - float(band_g[col_k, cx].mean())
                c_res[:, cx] = cand_g[:, cx] - float(cand_g[col_k, cx].mean())
            else:
                valid_2d[:, cx] = False
        return _fp_pearson_corr(b_res, c_res, np_mod, min_std=0.5, mask=valid_2d)

    def _vertical_var_ratio(band_g: Any, km: Any) -> float:
        clean_px = band_g[km]
        if clean_px.size < 16:
            return 0.0
        tot_var = float(clean_px.var())
        if tot_var < 1e-6:
            return 0.0
        sq_sum = 0.0
        cnt = 0
        bw = int(band_g.shape[1])
        for cx in range(bw):
            col_k = km[:, cx]
            n_k = int(col_k.sum())
            if n_k >= 3:
                vals = band_g[col_k, cx]
                m_c = float(vals.mean())
                sq_sum += float(((vals - m_c) ** 2).sum())
                cnt += n_k
        if cnt < 16:
            return 0.0
        return (sq_sum / float(cnt)) / tot_var

    def _eval_config(use_near: bool, use_far: bool) -> dict[str, Any] | None:
        is_dual = use_near and use_far
        dn_lo = d_near_low if use_near else 0
        df_lo = d_far_low if use_far else 0
        dn_hi = d_near_hi if use_near else 0
        df_hi = d_far_hi if use_far else 0
        dn_70 = d_near_70 if use_near else 0
        df_70 = d_far_70 if use_far else 0

        if not is_dual:
            single_d = dn_lo if use_near else df_lo
            if single_d < max(min_d, int(round(length * 0.10))):
                return None

        if dn_hi + df_hi >= length - 8:
            return None

        fg_core_lap = row_lap[dn_hi : length - df_hi]
        eff_c_med = float(np_mod.median(fg_core_lap)) if fg_core_lap.size >= 8 else c_med
        if not math.isfinite(eff_c_med) or eff_c_med < 2.5:
            return None

        side_stds: list[float] = []
        side_sharp_ratios: list[float] = []
        raw_outer_parts: list[Any] = []
        if use_near:
            og_n = gray[:dn_lo, :]
            km_n = keep_mask[:dn_lo, :]
            raw_outer_parts.append(og_n.ravel())
            if float((og_n <= 18.0).mean()) >= 0.85 or float((og_n >= 240.0).mean()) >= 0.85:
                return None
            if float(km_n.mean()) < 0.20:
                return None
            side_stds.append(float(og_n[km_n].std()))
            side_sharp_ratios.append(float(row_lap[:dn_lo].mean()) / max(eff_c_med, 1e-6))
        if use_far:
            og_f = gray[length - df_lo :, :]
            km_f = keep_mask[length - df_lo :, :]
            raw_outer_parts.append(og_f.ravel())
            if float((og_f <= 18.0).mean()) >= 0.85 or float((og_f >= 240.0).mean()) >= 0.85:
                return None
            if float(km_f.mean()) < 0.20:
                return None
            side_stds.append(float(og_f[km_f].std()))
            side_sharp_ratios.append(float(row_lap[length - df_lo :].mean()) / max(eff_c_med, 1e-6))

        outer_all_raw = np_mod.concatenate(raw_outer_parts)
        if float((outer_all_raw <= 18.0).mean()) >= 0.85 or float((outer_all_raw >= 240.0).mean()) >= 0.85:
            return None
        if min(side_stds) < (2.2 if is_dual else 3.0) or max(side_stds) < 3.0:
            return None

        sharp_ratio = sum(side_sharp_ratios) / float(len(side_sharp_ratios))
        if sharp_ratio > (0.22 if is_dual else 0.18) or max(side_sharp_ratios) > 0.25:
            return None

        k_slices = 6
        slice_ok = 0
        valid_slices = 0
        for ks in range(k_slices):
            x0 = (ks * span) // k_slices
            x1 = max(x0 + 1, ((ks + 1) * span) // k_slices)
            in_sl = lap[dn_hi : length - df_hi, x0:x1]
            in_km = keep_mask[dn_hi : length - df_hi, x0:x1]
            in_s = float(in_sl[in_km].mean()) if float(in_km.mean()) >= 0.15 else float(in_sl.mean())
            out_vals: list[float] = []
            slice_valid = True
            if use_near:
                o_sl = lap[:dn_lo, x0:x1]
                o_km = keep_mask[:dn_lo, x0:x1]
                if float(o_km.mean()) >= 0.15:
                    out_vals.append(float(o_sl[o_km].mean()))
            if use_far:
                o_sl = lap[length - df_lo :, x0:x1]
                o_km = keep_mask[length - df_lo :, x0:x1]
                if float(o_km.mean()) >= 0.15:
                    out_vals.append(float(o_sl[o_km].mean()))
            if not out_vals:
                continue
            valid_slices += 1
            out_s = sum(out_vals) / float(len(out_vals))
            if in_s >= 2.2 and (out_s / max(in_s, 1e-6)) <= 0.25:
                slice_ok += 1

        if valid_slices < 4:
            return None
        min_req_slices = valid_slices if valid_slices == 4 else (valid_slices - 1)
        if slice_ok < min_req_slices:
            return None

        dn_mid = (dn_lo + dn_hi) // 2 if use_near else 0
        df_mid = (df_lo + df_hi) // 2 if use_far else 0
        fg_sob_slice = row_sob[dn_hi : length - df_hi]
        sob_ref = max(float(np_mod.median(fg_sob_slice)) if fg_sob_slice.size else float(np_mod.median(row_sob)), 1.0)
        w_rad = max(2, int(round(length * 0.02)))
        sob_pks: list[float] = []
        ramps: list[int] = []
        r70s: list[int] = []
        if use_near:
            sob_pks.append(float(row_sob[max(1, dn_mid - w_rad) : min(length - 1, dn_mid + w_rad + 1)].max()) / sob_ref)
            ramps.append(dn_hi - dn_lo)
            r70s.append(dn_70 - dn_lo)
        if use_far:
            sob_pks.append(
                float(row_sob[max(1, length - df_mid - w_rad) : min(length - 1, length - df_mid + w_rad + 1)].max())
                / sob_ref
            )
            ramps.append(df_hi - df_lo)
            r70s.append(df_70 - df_lo)
        min_sob_pk = min(sob_pks)
        ramp_px = sum(ramps) / float(len(ramps))
        max_ramp_px = max(ramps)
        max_r70_px = max(r70s)

        guard = max(1, min(4, int(round(0.015 * length))))
        dp_near = max(4, dn_lo - guard) if use_near else 0
        dp_far = max(4, df_lo - guard) if use_far else 0
        d_fg_near = max(min_d, min(max_d, dn_lo)) if use_near else 0
        d_fg_far = max(min_d, min(max_d, df_lo)) if use_far else 0
        fg_g = gray[d_fg_near : length - d_fg_far, :]
        fg_rgb = rgb_f[d_fg_near : length - d_fg_far, :, :]
        if fg_g.shape[0] < 8:
            return None

        top_g = gray[:dp_near, :] if use_near else None
        bot_g = gray[length - dp_far :, :] if use_far else None
        top_rgb = rgb_f[:dp_near, :, :] if use_near else None
        bot_rgb = rgb_f[length - dp_far :, :, :] if use_far else None
        top_km = keep_mask[:dp_near, :] if use_near else None
        bot_km = keep_mask[length - dp_far :, :] if use_far else None

        fg_chroma_std = float((fg_rgb - fg_g[:, :, None]).std())
        out_ch_parts: list[Any] = []
        if use_near and top_rgb is not None and top_g is not None and top_km is not None:
            out_ch_parts.append((top_rgb - top_g[:, :, None])[top_km, :].ravel())
        if use_far and bot_rgb is not None and bot_g is not None and bot_km is not None:
            out_ch_parts.append((bot_rgb - bot_g[:, :, None])[bot_km, :].ravel())
        out_chroma_std = float(np_mod.concatenate(out_ch_parts).std()) if out_ch_parts else 0.0
        use_rgb_corr = fg_chroma_std >= 5.0 and out_chroma_std >= 3.5

        edge_strip_n = min(12, int(fg_g.shape[0]))
        c_edge_t = 0.0
        v_var_t = 0.0
        if use_near and top_g is not None and top_km is not None:
            e_t = _fp_gaussian_blur_2d(fg_g[:edge_strip_n, :], 4.0, np_mod).mean(axis=0, keepdims=True)
            c_edge_t = _fp_pearson_corr(top_g, np_mod.broadcast_to(e_t, top_g.shape), np_mod, mask=top_km)
            v_var_t = _vertical_var_ratio(top_g, top_km)
        c_edge_b = 0.0
        v_var_b = 0.0
        if use_far and bot_g is not None and bot_km is not None:
            e_b = _fp_gaussian_blur_2d(fg_g[-edge_strip_n:, :], 4.0, np_mod).mean(axis=0, keepdims=True)
            c_edge_b = _fp_pearson_corr(bot_g, np_mod.broadcast_to(e_b, bot_g.shape), np_mod, mask=bot_km)
            v_var_b = _vertical_var_ratio(bot_g, bot_km)

        def _patch_and_mask(band_g: Any, km: Any) -> tuple[Any, Any]:
            clean_med = float(np_mod.median(band_g[km])) if km.any() else float(band_g.mean())
            filled = np_mod.where(km, band_g, clean_med)
            p_arr = _fp_resize_2d(filled, 8, 16, np_mod).ravel()
            m_arr = _fp_resize_2d(km.astype(np_mod.float32), 8, 16, np_mod).ravel() >= 0.70
            return (p_arr, m_arr)

        act_parts: list[Any] = []
        act_mask_parts: list[Any] = []
        if use_near and top_g is not None and top_km is not None:
            pa, ma = _patch_and_mask(top_g, top_km)
            act_parts.append(pa)
            act_mask_parts.append(ma)
        if use_far and bot_g is not None and bot_km is not None:
            pa, ma = _patch_and_mask(bot_g, bot_km)
            act_parts.append(pa)
            act_mask_parts.append(ma)
        actual_patch = np_mod.concatenate(act_parts)
        patch_mask = np_mod.concatenate(act_mask_parts)
        fg_patch = _fp_resize_2d(fg_g, 12, 16, np_mod).ravel()

        sigmas = (max(3.5, length * 0.022), max(7.5, length * 0.048))
        crop_w = max(8, int(round(span * fg_g.shape[0] / float(length))))
        crop_x0 = max(0, (span - crop_w) // 2)
        crop_x1 = min(span, crop_x0 + crop_w)

        st_base_g = _fp_resize_2d(fg_g, length, span, np_mod)
        zc_base_g = _fp_resize_2d(fg_g[:, crop_x0:crop_x1], length, span, np_mod)
        rf_t_src_g = (
            (fg_g[:dp_near, :][::-1, :] if fg_g.shape[0] >= dp_near else _fp_resize_2d(fg_g[::-1, :], dp_near, span, np_mod))
            if use_near
            else None
        )
        rf_b_src_g = (
            (fg_g[-dp_far:, :][::-1, :] if fg_g.shape[0] >= dp_far else _fp_resize_2d(fg_g[::-1, :], dp_far, span, np_mod))
            if use_far
            else None
        )

        if use_rgb_corr:
            st_base_rgb = _fp_resize_2d(fg_rgb, length, span, np_mod)
            zc_base_rgb = _fp_resize_2d(fg_rgb[:, crop_x0:crop_x1, :], length, span, np_mod)
            rf_t_src_rgb = (
                (
                    fg_rgb[:dp_near, :, :][::-1, :, :]
                    if fg_rgb.shape[0] >= dp_near
                    else _fp_resize_2d(fg_rgb[::-1, :, :], dp_near, span, np_mod)
                )
                if use_near
                else None
            )
            rf_b_src_rgb = (
                (
                    fg_rgb[-dp_far:, :, :][::-1, :, :]
                    if fg_rgb.shape[0] >= dp_far
                    else _fp_resize_2d(fg_rgb[::-1, :, :], dp_far, span, np_mod)
                )
                if use_far
                else None
            )
        else:
            st_base_rgb = zc_base_rgb = rf_t_src_rgb = rf_b_src_rgb = None

        best_corr = -1.0
        best_min_corr = -1.0
        best_mode = "none"
        best_mapped_patch: Any = None
        best_max_gain = -1.0
        best_max_c2d = -1.0
        best_max_vvar = max(v_var_t if use_near else 0.0, v_var_b if use_far else 0.0)

        for sig in sigmas:
            st_g = _fp_gaussian_blur_2d(st_base_g, sig, np_mod)
            zc_g = _fp_gaussian_blur_2d(zc_base_g, sig, np_mod)
            rf_tg = _fp_gaussian_blur_2d(rf_t_src_g, sig, np_mod) if rf_t_src_g is not None else None
            rf_bg = _fp_gaussian_blur_2d(rf_b_src_g, sig, np_mod) if rf_b_src_g is not None else None

            if use_rgb_corr and st_base_rgb is not None and zc_base_rgb is not None:
                st_c = _fp_gaussian_blur_2d(st_base_rgb, sig, np_mod)
                zc_c = _fp_gaussian_blur_2d(zc_base_rgb, sig, np_mod)
                rf_tc = _fp_gaussian_blur_2d(rf_t_src_rgb, sig, np_mod) if rf_t_src_rgb is not None else None
                rf_bc = _fp_gaussian_blur_2d(rf_b_src_rgb, sig, np_mod) if rf_b_src_rgb is not None else None
                candidates = [
                    ("stretch", st_g[:dp_near, :] if use_near else None, st_g[length - dp_far :, :] if use_far else None, st_c[:dp_near, :, :] if use_near else None, st_c[length - dp_far :, :, :] if use_far else None),
                    ("zoom_cover", zc_g[:dp_near, :] if use_near else None, zc_g[length - dp_far :, :] if use_far else None, zc_c[:dp_near, :, :] if use_near else None, zc_c[length - dp_far :, :, :] if use_far else None),
                    ("reflect", rf_tg, rf_bg, rf_tc, rf_bc),
                ]
            else:
                candidates = [
                    ("stretch", st_g[:dp_near, :] if use_near else None, st_g[length - dp_far :, :] if use_far else None, None, None),
                    ("zoom_cover", zc_g[:dp_near, :] if use_near else None, zc_g[length - dp_far :, :] if use_far else None, None, None),
                    ("reflect", rf_tg, rf_bg, None, None),
                ]

            for m_name, m_tg, m_bg, m_tc, m_bc in candidates:
                side_corrs: list[float] = []
                side_gains: list[float] = []
                side_c2ds: list[float] = []
                mp_parts: list[Any] = []
                if use_near and top_g is not None and top_km is not None and m_tg is not None:
                    cy_t = _fp_pearson_corr(top_g, m_tg, np_mod, mask=top_km)
                    if use_rgb_corr and top_rgb is not None and m_tc is not None:
                        cc_t = _fp_pearson_corr(top_rgb, m_tc, np_mod, mask=top_km)
                        ct = 0.65 * cy_t + 0.35 * cc_t
                    else:
                        ct = cy_t
                    side_corrs.append(ct)
                    side_gains.append(cy_t - c_edge_t)
                    side_c2ds.append(_col_demeaned_corr(top_g, m_tg, top_km))
                    mp_parts.append(_fp_resize_2d(m_tg, 8, 16, np_mod).ravel())
                if use_far and bot_g is not None and bot_km is not None and m_bg is not None:
                    cy_b = _fp_pearson_corr(bot_g, m_bg, np_mod, mask=bot_km)
                    if use_rgb_corr and bot_rgb is not None and m_bc is not None:
                        cc_b = _fp_pearson_corr(bot_rgb, m_bc, np_mod, mask=bot_km)
                        cb = 0.65 * cy_b + 0.35 * cc_b
                    else:
                        cb = cy_b
                    side_corrs.append(cb)
                    side_gains.append(cy_b - c_edge_b)
                    side_c2ds.append(_col_demeaned_corr(bot_g, m_bg, bot_km))
                    mp_parts.append(_fp_resize_2d(m_bg, 8, 16, np_mod).ravel())
                if not side_corrs:
                    continue
                avg_c = sum(side_corrs) / float(len(side_corrs))
                min_c = min(side_corrs)
                if avg_c > best_corr:
                    best_corr = avg_c
                    best_min_corr = min_c
                    best_mode = m_name
                    best_max_gain = max(side_gains)
                    best_max_c2d = max(side_c2ds)
                    best_mapped_patch = np_mod.concatenate(mp_parts)

        max_hard_ramp = max(1.5, 0.012 * length)
        has_cliff = (
            max_ramp_px <= max(9, int(round(0.032 * length)))
            and max_r70_px <= max(16, int(round(0.058 * length)))
        )
        has_2d_splice = best_max_vvar >= 0.10 and best_max_gain >= 0.08 and best_max_c2d >= 0.35

        if is_dual:
            is_hard = (
                has_2d_splice
                and sharp_ratio <= 0.18
                and min_sob_pk >= 1.35
                and ramp_px <= max_hard_ramp
                and best_corr >= 0.55
                and best_min_corr >= 0.35
            ) or (
                has_2d_splice
                and sharp_ratio <= 0.15
                and slice_ok == valid_slices
                and min_sob_pk >= 1.75
                and ramp_px <= max_hard_ramp
                and best_corr >= 0.50
                and best_min_corr >= 0.32
            )
            is_feathered = (
                not is_hard
                and has_cliff
                and has_2d_splice
                and (
                    (sharp_ratio <= 0.18 and best_corr >= 0.60 and best_min_corr >= 0.42)
                    or (
                        sharp_ratio <= 0.12
                        and slice_ok == valid_slices
                        and best_max_vvar >= 0.30
                        and best_max_gain >= 0.25
                        and best_max_c2d >= 0.45
                        and best_corr >= 0.50
                        and best_min_corr >= 0.40
                    )
                )
            )
            is_suspect = (
                not is_hard
                and not is_feathered
                and has_cliff
                and has_2d_splice
                and sharp_ratio <= 0.14
                and slice_ok == valid_slices
                and best_corr >= 0.48
                and best_min_corr >= 0.35
                and (min_sob_pk >= 1.25 or best_corr >= 0.54)
            )
        else:
            is_hard = (
                has_2d_splice
                and sharp_ratio <= 0.16
                and min_sob_pk >= 1.45
                and ramp_px <= max_hard_ramp
                and best_corr >= 0.62
            )
            is_feathered = (
                not is_hard
                and has_cliff
                and has_2d_splice
                and sharp_ratio <= 0.18
                and best_corr >= 0.66
            )
            is_suspect = (
                not is_hard
                and not is_feathered
                and has_cliff
                and has_2d_splice
                and sharp_ratio <= 0.14
                and slice_ok == valid_slices
                and best_corr >= 0.56
                and (min_sob_pk >= 1.35 or best_corr >= 0.62)
            )

        if not (is_hard or is_feathered or is_suspect):
            return None

        kind = "blur_pad" if is_hard else ("blur_pad_feathered" if is_feathered else "blur_pad_suspect")
        near_r = dn_mid / float(length) if use_near else 0.0
        far_r = df_mid / float(length) if use_far else 0.0
        sides_lbl = "both" if is_dual else ("near" if use_near else "far")
        return {
            "kind": kind,
            "sides": sides_lbl,
            "near_depth_ratio": near_r,
            "far_depth_ratio": far_r,
            "max_depth_ratio": max(near_r, far_r),
            "sharp_ratio": sharp_ratio,
            "slice_ok": slice_ok,
            "min_sob_pk": min_sob_pk,
            "ramp_px": ramp_px,
            "best_corr": best_corr,
            "best_min_corr": best_min_corr,
            "mapping": best_mode,
            "actual_patch": actual_patch,
            "mapped_patch": best_mapped_patch,
            "patch_mask": patch_mask,
            "fg_patch": fg_patch,
        }

    if near_has and far_has:
        dual_hit = _eval_config(True, True)
        if dual_hit is not None:
            return dual_hit

    single_hits: list[dict[str, Any]] = []
    if near_has:
        h_n = _eval_config(True, False)
        if h_n is not None:
            single_hits.append(h_n)
    if far_has:
        h_f = _eval_config(False, True)
        if h_f is not None:
            single_hits.append(h_f)
    if not single_hits:
        return None
    return max(single_hits, key=lambda r: (float(r["best_corr"]), float(r["max_depth_ratio"])))


def _fp_compute_time_weights(timestamps_s: list[float], duration_s: float) -> list[float]:
    n = len(timestamps_s)
    if n == 0:
        return []
    if n == 1:
        return [max(duration_s, 1e-3)]
    end_t = max(duration_s, timestamps_s[-1])
    weights: list[float] = []
    for i in range(n):
        lo = 0.0 if i == 0 else 0.5 * (timestamps_s[i - 1] + timestamps_s[i])
        hi = end_t if i == n - 1 else 0.5 * (timestamps_s[i] + timestamps_s[i + 1])
        weights.append(max(1e-4, hi - lo))
    return weights


def _fp_temporal_veto_static_bg(run_records: list[dict[str, Any]], np_mod: Any) -> bool:
    if len(run_records) < 3:
        return False
    fg_deltas: list[float] = []
    mapped_deltas: list[float] = []
    actual_deltas: list[float] = []
    delta_corrs: list[float] = []
    is_single_sided = any(str(r.get("sides") or "both") != "both" for r in run_records)
    for i in range(1, len(run_records)):
        prev_r = run_records[i - 1]
        cur_r = run_records[i]
        p_fg, c_fg = prev_r.get("fg_patch"), cur_r.get("fg_patch")
        p_mp, c_mp = prev_r.get("mapped_patch"), cur_r.get("mapped_patch")
        p_ac, c_ac = prev_r.get("actual_patch"), cur_r.get("actual_patch")
        if p_fg is None or c_fg is None or p_mp is None or c_mp is None or p_ac is None or c_ac is None:
            continue
        if p_mp.size != c_mp.size or p_ac.size != c_ac.size:
            continue
        p_pm = prev_r.get("patch_mask")
        c_pm = cur_r.get("patch_mask")
        if p_pm is not None and c_pm is not None and p_pm.size == c_pm.size == p_ac.size:
            vm = p_pm & c_pm
            if int(vm.sum()) < 16:
                continue
        else:
            vm = None
        dfg = c_fg - p_fg
        dmp = c_mp - p_mp
        dac = c_ac - p_ac
        fg_deltas.append(float(np_mod.abs(dfg).mean()))
        if vm is not None:
            mapped_deltas.append(float(np_mod.abs(dmp[vm]).mean()))
            actual_deltas.append(float(np_mod.abs(dac[vm]).mean()))
            delta_corrs.append(_fp_pearson_corr(dac, dmp, np_mod, min_std=0.8, mask=vm))
        else:
            mapped_deltas.append(float(np_mod.abs(dmp).mean()))
            actual_deltas.append(float(np_mod.abs(dac).mean()))
            delta_corrs.append(_fp_pearson_corr(dac, dmp, np_mod, min_std=0.8))
    if not fg_deltas:
        return False
    med_fg = float(np_mod.median(fg_deltas))
    med_mp = float(np_mod.median(mapped_deltas))
    med_ac = float(np_mod.median(actual_deltas))
    med_dc = float(np_mod.median(delta_corrs))
    if med_fg >= 3.5 and med_mp >= 1.8:
        if med_ac < 0.25 * med_mp and med_dc < 0.20:
            return True
        if is_single_sided and (med_ac < 0.25 * med_mp or med_dc < 0.22):
            return True
    return False


def _fp_check_truncation(
    decoded_count: int,
    declared_frames: int,
    decoded_dur: float,
    ref_dur: float,
) -> str | None:
    if declared_frames > 0:
        min_expected = max(1, declared_frames - max(2, int(math.ceil(declared_frames * 0.15))))
        if decoded_count < min_expected:
            return (
                f"Truncated media stream: decoded {decoded_count} frame(s) vs declared {declared_frames} frame(s)."
            )
    if ref_dur > 0.5:
        min_dur = ref_dur - max(0.5, ref_dur * 0.20)
        if decoded_dur < min_dur:
            return (
                f"Truncated media stream: decoded duration {decoded_dur:.3f}s vs declared {ref_dur:.3f}s."
            )
    return None


def _fp_analyze_samples(
    *,
    samples: list[tuple[float, Any]],
    backend: str,
    display_width: int,
    display_height: int,
    rotation_deg: int,
    sar: float,
    duration_s: float,
    exempt_ranges: list[tuple[float, float]],
    screen_recording: bool,
    max_scan_depth_ratio: float,
    sample_count: int,
    np_mod: Any,
    notes: list[str],
    break_timestamps_s: list[float] | None = None,
) -> dict[str, Any]:
    dedup_samples: list[tuple[float, Any]] = []
    last_t: float | None = None
    for t_s, rgb_arr in sorted(samples, key=lambda item: item[0]):
        if not math.isfinite(t_s):
            continue
        if last_t is not None and t_s <= last_t + 1e-6:
            continue
        dedup_samples.append((t_s, rgb_arr))
        last_t = t_s

    if not dedup_samples:
        return _fp_make_incomplete_result(
            backend=backend,
            reason_codes=["NO_VALID_FRAMES", "FRAMING_PROBE_INCOMPLETE"],
            notes=notes + ["No unique decodable video frames available for framing analysis."],
            screen_recording=screen_recording,
            display_width=display_width,
            display_height=display_height,
            rotation_deg=rotation_deg,
            sar=sar,
            duration_s=duration_s,
        )

    non_exempt_samples: list[tuple[float, Any]] = []
    exempt_break_ts: list[float] = []
    skipped_exempt = 0
    for t_s, rgb_arr in dedup_samples:
        if exempt_ranges and _is_exempt_time(t_s, exempt_ranges):
            skipped_exempt += 1
            exempt_break_ts.append(t_s)
            continue
        non_exempt_samples.append((t_s, rgb_arr))

    if not non_exempt_samples:
        return _fp_make_incomplete_result(
            backend=backend,
            reason_codes=["ALL_EXEMPT_FRAMES", "NO_VALID_FRAMES", "FRAMING_PROBE_INCOMPLETE"],
            notes=notes + [f"All {skipped_exempt} sampled frames fall inside exempt_ranges."],
            screen_recording=screen_recording,
            display_width=display_width,
            display_height=display_height,
            rotation_deg=rotation_deg,
            sar=sar,
            duration_s=duration_s,
            sampled_timestamps_s=[round(t, 4) for t, _ in dedup_samples],
        )

    sampled_ts_all = [round(t, 4) for t, _ in non_exempt_samples]
    timeline_entries: list[dict[str, Any]] = []
    valid_records: list[dict[str, Any]] = []
    skipped_dark = 0

    for t_s, rgb_arr in non_exempt_samples:
        gray = _fp_rgb_to_full_gray(rgb_arr, np_mod)
        if _fp_is_dark_gray(gray, np_mod):
            skipped_dark += 1
            timeline_entries.append({"t_s": t_s, "is_break": True, "record": None})
            continue

        lb = _fp_analyze_black_axis(gray, max_scan_depth_ratio, np_mod)
        pb = _fp_analyze_black_axis(gray.T, max_scan_depth_ratio, np_mod)
        blur_tb = _fp_analyze_blur_axis(rgb_arr, gray, max_scan_depth_ratio, np_mod) if lb is None else None
        blur_lr = (
            _fp_analyze_blur_axis(rgb_arr.transpose(1, 0, 2), gray.T, max_scan_depth_ratio, np_mod)
            if pb is None
            else None
        )
        rec = {
            "t_s": t_s,
            "letterbox": lb,
            "pillarbox": pb,
            "blur_tb": blur_tb,
            "blur_lr": blur_lr,
        }
        valid_records.append(rec)
        timeline_entries.append({"t_s": t_s, "is_break": False, "record": rec})

    valid_n = len(valid_records)
    if valid_n == 0:
        return _fp_make_incomplete_result(
            backend=backend,
            reason_codes=["ALL_DARK_FRAMES", "NO_VALID_FRAMES", "FRAMING_PROBE_INCOMPLETE"],
            notes=notes + [f"All {skipped_dark} non-exempt sampled frames were dark/black frames."],
            screen_recording=screen_recording,
            display_width=display_width,
            display_height=display_height,
            rotation_deg=rotation_deg,
            sar=sar,
            duration_s=duration_s,
            sampled_timestamps_s=sampled_ts_all,
            valid_frame_count=0,
            skipped_dark_frames=skipped_dark,
        )

    if valid_n < 2 or (len(non_exempt_samples) >= 4 and (valid_n / float(len(non_exempt_samples))) < 0.25):
        return _fp_make_incomplete_result(
            backend=backend,
            reason_codes=["INSUFFICIENT_VALID_FRAMES", "FRAMING_PROBE_INCOMPLETE"],
            notes=notes
            + [
                f"Insufficient non-dark valid frames ({valid_n}/{len(non_exempt_samples)}, skipped_dark={skipped_dark})."
            ],
            screen_recording=screen_recording,
            display_width=display_width,
            display_height=display_height,
            rotation_deg=rotation_deg,
            sar=sar,
            duration_s=duration_s,
            sampled_timestamps_s=sampled_ts_all,
            valid_frame_count=valid_n,
            skipped_dark_frames=skipped_dark,
        )

    all_non_exempt_ts = [float(e["t_s"]) for e in timeline_entries]
    valid_ts = [float(r["t_s"]) for r in valid_records]
    eff_dur = max(duration_s, (all_non_exempt_ts[-1] - all_non_exempt_ts[0]) if len(all_non_exempt_ts) >= 2 else 0.0)
    all_weights = _fp_compute_time_weights(all_non_exempt_ts, eff_dur)
    for idx_e, entry in enumerate(timeline_entries):
        entry["weight"] = all_weights[idx_e]
    total_w = max(sum(float(e["weight"]) for e in timeline_entries if not e["is_break"]), 1e-6)

    sorted_ext_breaks = sorted(
        t for t in (list(break_timestamps_s or []) + exempt_break_ts) if math.isfinite(t)
    )

    def _has_ext_break_between(t_a: float, t_b: float) -> bool:
        if not sorted_ext_breaks or t_b <= t_a + 1e-6:
            return False
        lo = 0
        hi = len(sorted_ext_breaks)
        while lo < hi:
            mid = (lo + hi) // 2
            if sorted_ext_breaks[mid] <= t_a + 1e-6:
                lo = mid + 1
            else:
                hi = mid
        return lo < len(sorted_ext_breaks) and sorted_ext_breaks[lo] < t_b - 1e-6

    def _collect_runs(
        axis: str,
        kind: str,
        extract_fn: Any,
        *,
        check_temporal_veto: bool = False,
    ) -> tuple[float, list[dict[str, Any]], float]:
        matched_w = 0.0
        max_depth = 0.0
        runs: list[list[tuple[float, float, dict[str, Any]]]] = []
        cur_run: list[tuple[float, float, dict[str, Any]]] = []

        for entry in timeline_entries:
            if entry["is_break"]:
                if cur_run:
                    runs.append(cur_run)
                    cur_run = []
                continue
            rec = entry["record"]
            hit = extract_fn(rec)
            if hit is None:
                if cur_run:
                    runs.append(cur_run)
                    cur_run = []
                continue
            t_cur = float(entry["t_s"])
            if cur_run:
                t_prev, _w_prev, ref = cur_run[-1]
                same_pos = (
                    hit.get("sides") == ref.get("sides")
                    and abs(float(hit["near_depth_ratio"]) - float(ref["near_depth_ratio"])) <= 0.045
                    and abs(float(hit["far_depth_ratio"]) - float(ref["far_depth_ratio"])) <= 0.045
                )
                if not same_pos or _has_ext_break_between(t_prev, t_cur):
                    runs.append(cur_run)
                    cur_run = []
            cur_run.append((t_cur, float(entry["weight"]), hit))
        if cur_run:
            runs.append(cur_run)

        kept_runs: list[dict[str, Any]] = []
        for run in runs:
            if check_temporal_veto and _fp_temporal_veto_static_bg([x[2] for x in run], np_mod):
                continue
            run_w = sum(x[1] for x in run)
            matched_w += run_w
            run_frames = len(run)
            t0 = run[0][0]
            t1 = run[-1][0]
            near_vals = [float(x[2]["near_depth_ratio"]) for x in run]
            far_vals = [float(x[2]["far_depth_ratio"]) for x in run]
            d_max = max(float(x[2]["max_depth_ratio"]) for x in run)
            max_depth = max(max_depth, d_max)
            run_span_s = run_w if run_frames == 1 else max(run_w, (t1 - t0))
            kept_runs.append(
                {
                    "axis": axis,
                    "kind": kind,
                    "sides": str(run[0][2].get("sides") or "both"),
                    "start_depth_ratio": round(float(np_mod.median(near_vals)), 4),
                    "end_depth_ratio": round(float(np_mod.median(far_vals)), 4),
                    "max_depth_ratio": round(d_max, 4),
                    "matched_frames": run_frames,
                    "valid_frames": valid_n,
                    "frame_ratio": round(run_frames / float(valid_n), 4),
                    "segment_ratio": round(min(1.0, run_w / total_w), 4),
                    "max_consecutive_frames": run_frames,
                    "consecutive_duration_s": round(run_span_s, 4),
                    "t_start_s": round(t0, 4),
                    "t_end_s": round(t1, 4),
                }
            )
        return (min(1.0, matched_w / total_w), kept_runs, max_depth)

    def _run_triggers_hard(runs: list[dict[str, Any]], total_ratio: float) -> bool:
        if not runs:
            return False
        best_r = max(runs, key=lambda r: (r["consecutive_duration_s"], r["max_consecutive_frames"]))
        c_frames = int(best_r["max_consecutive_frames"])
        c_dur = float(best_r["consecutive_duration_s"])
        seg_ratio = float(best_r["segment_ratio"])
        if eff_dur <= 1.8:
            min_short_frames = max(2, min(4, int(math.ceil(valid_n * 0.25))))
            return total_ratio >= 0.55 and c_frames >= min_short_frames
        if total_ratio >= 0.50 and c_frames >= 3:
            return True
        if c_frames >= 3 and c_dur >= 0.85:
            return True
        if c_frames >= 3 and seg_ratio >= 0.20 and c_dur >= 0.50:
            return True
        return False

    lb_ratio, lb_runs, lb_max_d = _collect_runs("top_bottom", "letterbox", lambda r: r["letterbox"])
    pb_ratio, pb_runs, pb_max_d = _collect_runs("left_right", "pillarbox", lambda r: r["pillarbox"])

    bp_tb_ratio, bp_tb_runs, bp_tb_d = _collect_runs(
        "top_bottom",
        "blur_pad",
        lambda r: r["blur_tb"] if (r["blur_tb"] and r["blur_tb"]["kind"] == "blur_pad") else None,
        check_temporal_veto=True,
    )
    bp_lr_ratio, bp_lr_runs, bp_lr_d = _collect_runs(
        "left_right",
        "blur_pad",
        lambda r: r["blur_lr"] if (r["blur_lr"] and r["blur_lr"]["kind"] == "blur_pad") else None,
        check_temporal_veto=True,
    )
    bf_tb_ratio, bf_tb_runs, bf_tb_d = _collect_runs(
        "top_bottom",
        "blur_pad_feathered",
        lambda r: r["blur_tb"] if (r["blur_tb"] and r["blur_tb"]["kind"] == "blur_pad_feathered") else None,
        check_temporal_veto=True,
    )
    bf_lr_ratio, bf_lr_runs, bf_lr_d = _collect_runs(
        "left_right",
        "blur_pad_feathered",
        lambda r: r["blur_lr"] if (r["blur_lr"] and r["blur_lr"]["kind"] == "blur_pad_feathered") else None,
        check_temporal_veto=True,
    )
    bs_tb_ratio, bs_tb_runs, bs_tb_d = _collect_runs(
        "top_bottom",
        "blur_pad_suspect",
        lambda r: r["blur_tb"] if (r["blur_tb"] and r["blur_tb"]["kind"] == "blur_pad_suspect") else None,
        check_temporal_veto=True,
    )
    bs_lr_ratio, bs_lr_runs, bs_lr_d = _collect_runs(
        "left_right",
        "blur_pad_suspect",
        lambda r: r["blur_lr"] if (r["blur_lr"] and r["blur_lr"]["kind"] == "blur_pad_suspect") else None,
        check_temporal_veto=True,
    )
    ba_tb_ratio, ba_tb_runs, _ = _collect_runs(
        "top_bottom",
        "blur_pad_combined",
        lambda r: r["blur_tb"] if (r["blur_tb"] and r["blur_tb"]["kind"] in ("blur_pad", "blur_pad_feathered")) else None,
        check_temporal_veto=True,
    )
    ba_lr_ratio, ba_lr_runs, _ = _collect_runs(
        "left_right",
        "blur_pad_combined",
        lambda r: r["blur_lr"] if (r["blur_lr"] and r["blur_lr"]["kind"] in ("blur_pad", "blur_pad_feathered")) else None,
        check_temporal_veto=True,
    )

    reason_codes: list[str] = []
    detections: list[dict[str, Any]] = []
    hard_hit = False
    warn_hit = False

    if _run_triggers_hard(lb_runs, lb_ratio):
        hard_hit = True
        reason_codes.append("LETTERBOX_DETECTED")
        detections.extend(lb_runs)
    if _run_triggers_hard(pb_runs, pb_ratio):
        hard_hit = True
        reason_codes.append("PILLARBOX_DETECTED")
        detections.extend(pb_runs)

    feathered_hit = _run_triggers_hard(bf_tb_runs, bf_tb_ratio) or _run_triggers_hard(bf_lr_runs, bf_lr_ratio)
    hard_blur_hit = _run_triggers_hard(bp_tb_runs, bp_tb_ratio) or _run_triggers_hard(bp_lr_runs, bp_lr_ratio)
    combined_blur_hit = _run_triggers_hard(ba_tb_runs, ba_tb_ratio) or _run_triggers_hard(ba_lr_runs, ba_lr_ratio)

    if feathered_hit:
        hard_hit = True
        reason_codes.append("BLUR_PAD_FEATHERED_DETECTED")
        reason_codes.append("BLUR_PAD_DETECTED")
        if _run_triggers_hard(bf_tb_runs, bf_tb_ratio):
            detections.extend(bf_tb_runs)
        if _run_triggers_hard(bf_lr_runs, bf_lr_ratio):
            detections.extend(bf_lr_runs)
    if hard_blur_hit:
        hard_hit = True
        if "BLUR_PAD_DETECTED" not in reason_codes:
            reason_codes.append("BLUR_PAD_DETECTED")
        if _run_triggers_hard(bp_tb_runs, bp_tb_ratio):
            detections.extend(bp_tb_runs)
        if _run_triggers_hard(bp_lr_runs, bp_lr_ratio):
            detections.extend(bp_lr_runs)
    if not feathered_hit and not hard_blur_hit and combined_blur_hit:
        hard_hit = True
        if bf_tb_ratio > 0.0 or bf_lr_ratio > 0.0:
            reason_codes.append("BLUR_PAD_FEATHERED_DETECTED")
        reason_codes.append("BLUR_PAD_DETECTED")
        if _run_triggers_hard(ba_tb_runs, ba_tb_ratio):
            detections.extend(ba_tb_runs)
        if _run_triggers_hard(ba_lr_runs, ba_lr_ratio):
            detections.extend(ba_lr_runs)

    if not hard_hit:
        suspect_hit = _run_triggers_hard(bs_tb_runs, bs_tb_ratio) or _run_triggers_hard(bs_lr_runs, bs_lr_ratio)
        if suspect_hit:
            warn_hit = True
            reason_codes.append("BLUR_PAD_SUSPECT")
            if _run_triggers_hard(bs_tb_runs, bs_tb_ratio):
                detections.extend(bs_tb_runs)
            if _run_triggers_hard(bs_lr_runs, bs_lr_ratio):
                detections.extend(bs_lr_runs)

    blur_feather_ratio = max(bf_tb_ratio, bf_lr_ratio)
    blur_total_ratio = max(ba_tb_ratio, ba_lr_ratio, bp_tb_ratio, bp_lr_ratio, blur_feather_ratio)
    max_border_depth = max(lb_max_d, pb_max_d, bp_tb_d, bp_lr_d, bf_tb_d, bf_lr_d, bs_tb_d, bs_lr_d, 0.0)

    status = "HARD_FAIL" if hard_hit else ("WARN" if warn_hit else "PASS")
    out_notes = list(notes)
    if screen_recording:
        out_notes.append("screen_recording_context=True (no automatic framing exemption applied).")

    return {
        "algorithm_version": FRAMING_PROBE_ALGORITHM_VERSION,
        "status": status,
        "verdict": status,
        "backend": backend,
        "screen_recording_context": bool(screen_recording),
        "reason_codes": reason_codes,
        "display_width": int(display_width),
        "display_height": int(display_height),
        "rotation_deg": int(rotation_deg),
        "sar": round(float(sar), 6),
        "duration_s": round(float(eff_dur), 4),
        "sampled_timestamps_s": sampled_ts_all,
        "valid_frame_count": valid_n,
        "skipped_dark_frames": skipped_dark,
        "scores": {
            "letterbox_ratio": round(lb_ratio, 4),
            "pillarbox_ratio": round(pb_ratio, 4),
            "blur_pad_ratio": round(blur_total_ratio, 4),
            "blur_pad_feather_ratio": round(blur_feather_ratio, 4),
            "max_border_depth_ratio": round(max_border_depth, 4),
        },
        "detections": detections,
        "notes": out_notes,
    }


def _fp_thin_buffer(buf: list[tuple[float, Any]], target_max: int) -> list[tuple[float, Any]]:
    if len(buf) <= target_max:
        return buf
    if target_max <= 2:
        return [buf[0], buf[-1]]
    idxs = sorted({int(round(i * (len(buf) - 1) / float(target_max - 1))) for i in range(target_max)})
    return [buf[i] for i in idxs]


def _probe_framing_padding_pyav(
    media_path: Path,
    *,
    exempt_ranges: list[tuple[float, float]],
    screen_recording: bool,
    max_scan_depth_ratio: float,
    sample_count: int,
    np_mod: Any,
) -> dict[str, Any]:
    import av  # type: ignore

    notes: list[str] = []
    try:
        container = av.open(str(media_path))
    except Exception as exc:
        return _fp_make_incomplete_result(
            backend="pyav",
            reason_codes=["DECODE_FAILED", "FRAMING_PROBE_INCOMPLETE"],
            notes=[f"PyAV failed to open media: {exc}"],
            screen_recording=screen_recording,
        )

    try:
        vstreams = [s for s in container.streams if s.type == "video"]
        if not vstreams:
            return _fp_make_incomplete_result(
                backend="pyav",
                reason_codes=["NO_VIDEO_STREAM", "FRAMING_PROBE_INCOMPLETE"],
                notes=["No video stream found."],
                screen_recording=screen_recording,
            )
        vs = vstreams[0]
        width = int(vs.width or 0)
        height = int(vs.height or 0)
        rate = vs.average_rate or vs.guessed_rate
        fps = float(rate) if (rate and float(rate) > 0.0) else 24.0
        time_base = float(vs.time_base) if vs.time_base else (1.0 / fps)
        sar = _parse_sar_ratio(getattr(vs, "sample_aspect_ratio", None))
        rot = _extract_stream_rotation(vs, None)

        declared_frames = int(getattr(vs, "frames", 0) or 0)
        stream_dur = (
            float(vs.duration) * float(vs.time_base)
            if (getattr(vs, "duration", None) is not None and vs.time_base and float(vs.duration) > 0)
            else 0.0
        )
        container_dur = (
            float(container.duration) / 1_000_000.0
            if (getattr(container, "duration", None) is not None and float(container.duration) > 0)
            else 0.0
        )
        ref_dur = stream_dur if stream_dur > 0.0 else container_dur
        est_frames = declared_frames
        if est_frames <= 0 and ref_dur > 0.0:
            est_frames = int(round(ref_dur * fps))

        uniform_target = max(sample_count, 16)
        stride = max(1, int(math.floor(est_frames / float(uniform_target)))) if est_frames > uniform_target else 1
        max_uniform_keep = max(uniform_target, 24)
        max_anom_keep = max(sample_count, 32)
        max_trans_keep = 32
        max_shift_keep = 12

        uniform_buf: list[tuple[float, Any]] = []
        anom_buf: list[tuple[float, Any]] = []
        trans_buf: list[tuple[float, Any]] = []
        shift_buf: list[tuple[float, Any]] = []
        break_ts: list[float] = []
        last_sample: tuple[float, Any] | None = None
        base_t: float | None = None
        last_t = 0.0
        prev_fast_sig: tuple[float, float, float, float] | None = None
        prev_was_anom = False
        decoded_count = 0
        work_w, work_h = _compute_pre_rot_work_dims(width, height, sar)

        for idx, frame in enumerate(container.decode(video=0)):
            decoded_count += 1
            if idx == 0:
                fr_sar = _parse_sar_ratio(getattr(frame, "sample_aspect_ratio", None))
                if abs(fr_sar - 1.0) > 1e-3:
                    sar = fr_sar
                fr_rot = _extract_stream_rotation(vs, frame)
                if fr_rot != 0:
                    rot = fr_rot
                if width <= 0 or height <= 0:
                    width = int(frame.width or 0)
                    height = int(frame.height or 0)
                work_w, work_h = _compute_pre_rot_work_dims(width, height, sar)

            if frame.pts is not None:
                raw_pts = float(frame.pts) * time_base
                if base_t is None:
                    base_t = raw_pts - (idx / fps)
                t_s = max(0.0, raw_pts - base_t)
            else:
                t_s = (last_t + (1.0 / fps)) if decoded_count > 1 else 0.0
            last_t = max(last_t, t_s)

            is_uniform = (idx == 0) or (idx % stride == 0)
            is_anom = False
            is_shift = False
            is_fast_dark = False
            try:
                sub_y = _fp_extract_fast_gray(frame, rot, np_mod)
                if sub_y is not None:
                    if _fp_is_dark_gray(sub_y, np_mod):
                        is_fast_dark = True
                    else:
                        is_anom, fast_sig = _fp_fast_border_anomaly(sub_y, np_mod)
                        if prev_fast_sig is not None:
                            sig_shift = max(abs(a - b) for a, b in zip(fast_sig, prev_fast_sig))
                            if sig_shift >= 0.25:
                                is_shift = True
                        prev_fast_sig = fast_sig
            except Exception:
                is_anom = False

            is_trans_clean = prev_was_anom and (not is_anom) and (not is_fast_dark)
            prev_was_anom = is_anom

            need_full = (
                is_uniform
                or is_anom
                or is_trans_clean
                or is_shift
                or (est_frames > 0 and idx >= est_frames - 2)
            )
            if need_full:
                rf = frame.reformat(width=work_w, height=work_h, format="rgb24", interpolation="AREA")
                rgb_arr = _rotate_ndarray(rf.to_ndarray(), rot, np_mod)
                if is_uniform:
                    uniform_buf.append((t_s, rgb_arr))
                    if len(uniform_buf) > max_uniform_keep * 2:
                        uniform_buf = _fp_thin_buffer(uniform_buf, max_uniform_keep)
                if is_anom:
                    anom_buf.append((t_s, rgb_arr))
                    if len(anom_buf) > max_anom_keep * 2:
                        anom_buf = _fp_thin_buffer(anom_buf, max_anom_keep)
                if is_trans_clean:
                    if len(trans_buf) < max_trans_keep:
                        trans_buf.append((t_s, rgb_arr))
                    else:
                        break_ts.append(t_s)
                if is_shift and not is_anom:
                    if len(shift_buf) < max_shift_keep:
                        shift_buf.append((t_s, rgb_arr))
                last_sample = (t_s, rgb_arr)
            else:
                if is_fast_dark:
                    break_ts.append(t_s)
                last_sample = (t_s, frame)

        if last_sample is not None and not hasattr(last_sample[1], "shape"):
            rf = last_sample[1].reformat(width=work_w, height=work_h, format="rgb24", interpolation="AREA")
            last_sample = (last_sample[0], _rotate_ndarray(rf.to_ndarray(), rot, np_mod))

        disp_w, disp_h = _compute_display_dims(width, height, sar, rot)
        if decoded_count == 0 or disp_w <= 0 or disp_h <= 0:
            return _fp_make_incomplete_result(
                backend="pyav",
                reason_codes=["NO_VALID_FRAMES", "FRAMING_PROBE_INCOMPLETE"],
                notes=["Decoded 0 video frames."],
                screen_recording=screen_recording,
                display_width=disp_w,
                display_height=disp_h,
                rotation_deg=rot,
                sar=sar,
            )

        decoded_dur = last_t + (1.0 / fps) if decoded_count > 0 else 0.0
        trunc_err = _fp_check_truncation(decoded_count, declared_frames, decoded_dur, ref_dur)
        if trunc_err is not None:
            return _fp_make_incomplete_result(
                backend="pyav",
                reason_codes=["TRUNCATED_MEDIA", "FRAMING_PROBE_INCOMPLETE"],
                notes=notes + [trunc_err],
                screen_recording=screen_recording,
                display_width=disp_w,
                display_height=disp_h,
                rotation_deg=rot,
                sar=sar,
                duration_s=ref_dur if ref_dur > 0.0 else decoded_dur,
                valid_frame_count=decoded_count,
            )

        uniform_final = _fp_thin_buffer(uniform_buf, max_uniform_keep)
        anom_final = _fp_thin_buffer(anom_buf, max_anom_keep)
        merged: list[tuple[float, Any]] = list(uniform_final) + list(anom_final) + list(trans_buf) + list(shift_buf)
        if last_sample is not None:
            merged.append(last_sample)
        duration_s = max(stream_dur, decoded_dur) if stream_dur > 0.0 else decoded_dur
    except Exception as exc:
        return _fp_make_incomplete_result(
            backend="pyav",
            reason_codes=["DECODE_FAILED", "FRAMING_PROBE_INCOMPLETE"],
            notes=[f"PyAV decode error during framing probe: {exc}"],
            screen_recording=screen_recording,
        )
    finally:
        container.close()

    return _fp_analyze_samples(
        samples=merged,
        backend="pyav",
        display_width=disp_w,
        display_height=disp_h,
        rotation_deg=rot,
        sar=sar,
        duration_s=duration_s,
        exempt_ranges=exempt_ranges,
        screen_recording=screen_recording,
        max_scan_depth_ratio=max_scan_depth_ratio,
        sample_count=sample_count,
        np_mod=np_mod,
        notes=notes,
        break_timestamps_s=break_ts,
    )


def _probe_framing_padding_ffmpeg(
    media_path: Path,
    *,
    ffmpeg_bin: str,
    ffprobe_bin: str,
    exempt_ranges: list[tuple[float, float]],
    screen_recording: bool,
    max_scan_depth_ratio: float,
    sample_count: int,
    np_mod: Any,
) -> dict[str, Any]:
    notes: list[str] = []
    try:
        fp_res = subprocess.run(
            [ffprobe_bin, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(media_path)],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=True,
        )
        meta = json.loads(fp_res.stdout)
    except Exception as exc:
        return _fp_make_incomplete_result(
            backend="ffmpeg",
            reason_codes=["DECODE_FAILED", "FRAMING_PROBE_INCOMPLETE"],
            notes=[f"ffprobe failed during framing probe: {exc}"],
            screen_recording=screen_recording,
        )

    vstreams = [s for s in (meta.get("streams") or []) if isinstance(s, dict) and s.get("codec_type") == "video"]
    if not vstreams:
        return _fp_make_incomplete_result(
            backend="ffmpeg",
            reason_codes=["NO_VIDEO_STREAM", "FRAMING_PROBE_INCOMPLETE"],
            notes=["No video stream found via ffprobe."],
            screen_recording=screen_recording,
        )
    vs = vstreams[0]
    width = int(vs.get("width") or 0)
    height = int(vs.get("height") or 0)
    sar = _parse_sar_ratio(vs.get("sample_aspect_ratio"))
    rot = _extract_ffprobe_rotation(vs)
    disp_w, disp_h = _compute_display_dims(width, height, sar, rot)
    if width <= 0 or height <= 0 or disp_w <= 0 or disp_h <= 0:
        return _fp_make_incomplete_result(
            backend="ffmpeg",
            reason_codes=["DECODE_FAILED", "FRAMING_PROBE_INCOMPLETE"],
            notes=[f"Invalid video dimensions from ffprobe: {width}x{height}."],
            screen_recording=screen_recording,
        )

    fps = _parse_fps_candidates(vs.get("avg_frame_rate"), vs.get("r_frame_rate")) or 24.0
    stream_dur = _safe_float(vs.get("duration")) or 0.0
    if stream_dur <= 0.0:
        stream_dur = 0.0
    container_dur = _safe_float((meta.get("format") or {}).get("duration")) or 0.0
    if container_dur <= 0.0:
        container_dur = 0.0
    ref_dur = stream_dur if stream_dur > 0.0 else container_dur
    declared_frames = int(_safe_float(vs.get("nb_frames")) or 0)
    if declared_frames < 0:
        declared_frames = 0

    frame_pts: list[float | None] = []
    try:
        pts_res = subprocess.run(
            [
                ffprobe_bin,
                "-v",
                "quiet",
                "-select_streams",
                "v:0",
                "-show_frames",
                "-show_entries",
                "frame=pts_time",
                "-print_format",
                "json",
                str(media_path),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=30,
            check=False,
        )
        if pts_res.returncode == 0 and pts_res.stdout.strip():
            pts_meta = json.loads(pts_res.stdout)
            for frm in pts_meta.get("frames") or []:
                tv = _safe_float(frm.get("pts_time")) if isinstance(frm, dict) else None
                frame_pts.append(tv)
    except Exception:
        frame_pts = []

    work_w, work_h = _compute_pre_rot_work_dims(width, height, sar)
    frame_bytes = work_w * work_h * 3
    est_frames = declared_frames if declared_frames > 0 else (len(frame_pts) if frame_pts else (int(round(ref_dur * fps)) if ref_dur > 0.0 else 0))
    uniform_target = max(sample_count, 16)
    stride = max(1, int(math.floor(est_frames / float(uniform_target)))) if est_frames > uniform_target else 1
    max_uniform_keep = max(uniform_target, 24)
    max_anom_keep = max(sample_count, 32)
    max_trans_keep = 32
    max_shift_keep = 12

    try:
        proc = subprocess.Popen(
            [
                ffmpeg_bin,
                "-v",
                "error",
                "-noautorotate",
                "-i",
                str(media_path),
                "-fps_mode",
                "passthrough",
                "-vf",
                f"scale={work_w}:{work_h}:flags=area,format=rgb24",
                "-f",
                "rawvideo",
                "-",
            ],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
    except Exception as exc:
        return _fp_make_incomplete_result(
            backend="ffmpeg",
            reason_codes=["DECODE_FAILED", "FRAMING_PROBE_INCOMPLETE"],
            notes=[f"ffmpeg spawn failed: {exc}"],
            screen_recording=screen_recording,
            display_width=disp_w,
            display_height=disp_h,
            rotation_deg=rot,
            sar=sar,
            duration_s=ref_dur,
        )

    err_buf: list[bytes] = []
    t_err = threading.Thread(target=lambda: err_buf.append(proc.stderr.read() if proc.stderr else b""), daemon=True)
    t_err.start()

    uniform_buf: list[tuple[float, Any]] = []
    anom_buf: list[tuple[float, Any]] = []
    trans_buf: list[tuple[float, Any]] = []
    shift_buf: list[tuple[float, Any]] = []
    break_ts: list[float] = []
    last_sample: tuple[float, Any] | None = None
    base_t: float | None = None
    last_t = 0.0
    prev_fast_sig: tuple[float, float, float, float] | None = None
    prev_was_anom = False
    decoded_count = 0
    truncated = False

    try:
        while True:
            raw = _read_exact_stream(proc.stdout, frame_bytes)
            if not raw:
                break
            if len(raw) != frame_bytes:
                truncated = True
                break
            idx = decoded_count
            decoded_count += 1
            pts_val = frame_pts[idx] if idx < len(frame_pts) else None
            if pts_val is not None:
                if base_t is None:
                    base_t = pts_val - (idx / fps)
                t_s = max(0.0, pts_val - base_t)
            else:
                t_s = (last_t + (1.0 / fps)) if decoded_count > 1 else 0.0
            last_t = max(last_t, t_s)

            arr = np_mod.frombuffer(raw, dtype=np_mod.uint8).reshape(work_h, work_w, 3).copy()
            rgb_rot = _rotate_ndarray(arr, rot, np_mod)
            is_uniform = (idx == 0) or (idx % stride == 0)
            is_anom = False
            is_shift = False
            is_fast_dark = False
            rh, rw = int(rgb_rot.shape[0]), int(rgb_rot.shape[1])
            sy = max(1, rh // 96)
            sx = max(1, rw // 96)
            sub_g = _fp_rgb_to_full_gray(rgb_rot[::sy, ::sx, :], np_mod)
            if _fp_is_dark_gray(sub_g, np_mod):
                is_fast_dark = True
            else:
                is_anom, fast_sig = _fp_fast_border_anomaly(sub_g, np_mod)
                if prev_fast_sig is not None:
                    if max(abs(a - b) for a, b in zip(fast_sig, prev_fast_sig)) >= 0.25:
                        is_shift = True
                prev_fast_sig = fast_sig

            is_trans_clean = prev_was_anom and (not is_anom) and (not is_fast_dark)
            prev_was_anom = is_anom

            if is_uniform:
                uniform_buf.append((t_s, rgb_rot))
                if len(uniform_buf) > max_uniform_keep * 2:
                    uniform_buf = _fp_thin_buffer(uniform_buf, max_uniform_keep)
            if is_anom:
                anom_buf.append((t_s, rgb_rot))
                if len(anom_buf) > max_anom_keep * 2:
                    anom_buf = _fp_thin_buffer(anom_buf, max_anom_keep)
            if is_trans_clean:
                if len(trans_buf) < max_trans_keep:
                    trans_buf.append((t_s, rgb_rot))
                else:
                    break_ts.append(t_s)
            if is_shift and not is_anom:
                if len(shift_buf) < max_shift_keep:
                    shift_buf.append((t_s, rgb_rot))
            if not (is_uniform or is_anom or is_trans_clean or is_shift) and is_fast_dark:
                break_ts.append(t_s)
            last_sample = (t_s, rgb_rot)
    finally:
        if proc.stdout:
            proc.stdout.close()
        rc = proc.wait(timeout=60)
        t_err.join(timeout=5)

    if rc != 0 or truncated or decoded_count == 0:
        err_txt = (err_buf[0] if err_buf else b"").decode("utf-8", errors="replace").strip()
        codes = ["DECODE_FAILED", "FRAMING_PROBE_INCOMPLETE"] if (rc != 0 or truncated) else ["NO_VALID_FRAMES", "FRAMING_PROBE_INCOMPLETE"]
        return _fp_make_incomplete_result(
            backend="ffmpeg",
            reason_codes=codes,
            notes=[f"ffmpeg framing decode failed (rc={rc}, truncated={truncated}, frames={decoded_count}): {err_txt}"],
            screen_recording=screen_recording,
            display_width=disp_w,
            display_height=disp_h,
            rotation_deg=rot,
            sar=sar,
            duration_s=ref_dur,
        )

    decoded_dur = last_t + (1.0 / fps) if decoded_count > 0 else 0.0
    trunc_err = _fp_check_truncation(decoded_count, declared_frames, decoded_dur, ref_dur)
    if trunc_err is not None:
        return _fp_make_incomplete_result(
            backend="ffmpeg",
            reason_codes=["TRUNCATED_MEDIA", "FRAMING_PROBE_INCOMPLETE"],
            notes=notes + [trunc_err],
            screen_recording=screen_recording,
            display_width=disp_w,
            display_height=disp_h,
            rotation_deg=rot,
            sar=sar,
            duration_s=ref_dur if ref_dur > 0.0 else decoded_dur,
            valid_frame_count=decoded_count,
        )

    merged: list[tuple[float, Any]] = (
        _fp_thin_buffer(uniform_buf, max_uniform_keep)
        + _fp_thin_buffer(anom_buf, max_anom_keep)
        + list(trans_buf)
        + list(shift_buf)
    )
    if last_sample is not None:
        merged.append(last_sample)
    duration_s = max(stream_dur, decoded_dur) if stream_dur > 0.0 else decoded_dur
    return _fp_analyze_samples(
        samples=merged,
        backend="ffmpeg",
        display_width=disp_w,
        display_height=disp_h,
        rotation_deg=rot,
        sar=sar,
        duration_s=duration_s,
        exempt_ranges=exempt_ranges,
        screen_recording=screen_recording,
        max_scan_depth_ratio=max_scan_depth_ratio,
        sample_count=sample_count,
        np_mod=np_mod,
        notes=notes,
        break_timestamps_s=break_ts,
    )


def _probe_framing_padding_impl(
    video_path: str | Path,
    *,
    exempt_ranges: list[tuple[float, float]] | None = None,
    screen_recording: bool = False,
    max_scan_depth_ratio: float = 0.42,
    sample_count: int = 16,
    backend: str = "auto",
    ffmpeg_bin: str | None = None,
    ffprobe_bin: str | None = None,
) -> dict[str, Any]:
    if not _is_num(max_scan_depth_ratio) or not (0.06 <= float(max_scan_depth_ratio) <= 0.48):
        return _fp_make_incomplete_result(
            backend="none",
            reason_codes=["INVALID_PARAMS", "FRAMING_PROBE_INCOMPLETE"],
            notes=[f"max_scan_depth_ratio must be in [0.06, 0.48], got {max_scan_depth_ratio!r}."],
            screen_recording=screen_recording,
        )
    if not _is_int(sample_count) or sample_count < 1:
        return _fp_make_incomplete_result(
            backend="none",
            reason_codes=["INVALID_PARAMS", "FRAMING_PROBE_INCOMPLETE"],
            notes=[f"sample_count must be a positive integer, got {sample_count!r}."],
            screen_recording=screen_recording,
        )

    norm_exempt: list[tuple[float, float]] = []
    for item in exempt_ranges or []:
        if not isinstance(item, (tuple, list)) or len(item) != 2:
            continue
        t0, t1 = item[0], item[1]
        if _is_num(t0) and _is_num(t1) and float(t1) > float(t0):
            norm_exempt.append((float(t0), float(t1)))

    media_path = Path(video_path)
    if not media_path.is_file():
        return _fp_make_incomplete_result(
            backend="none",
            reason_codes=["MEDIA_NOT_FOUND", "FRAMING_PROBE_INCOMPLETE"],
            notes=[f"Media file not found: {media_path.name}"],
            screen_recording=screen_recording,
        )

    if not _has_mod("numpy"):
        chosen = "pyav" if (backend == "pyav" or (backend == "auto" and _has_mod("av"))) else (
            "ffmpeg" if (backend in ("ffmpeg", "ffmpeg_cli") or (ffmpeg_bin or shutil.which("ffmpeg"))) else "none"
        )
        return _fp_make_incomplete_result(
            backend=chosen,
            reason_codes=["NUMPY_UNAVAILABLE", "FRAMING_PROBE_INCOMPLETE"],
            notes=["NumPy is required for framing padding analysis."],
            screen_recording=screen_recording,
        )
    try:
        import numpy as np_mod  # type: ignore
    except Exception as exc:
        return _fp_make_incomplete_result(
            backend="none",
            reason_codes=["NUMPY_UNAVAILABLE", "FRAMING_PROBE_INCOMPLETE"],
            notes=[f"NumPy import failed: {exc}"],
            screen_recording=screen_recording,
        )

    req_backend = str(backend or "auto").strip().lower()
    if req_backend == "ffmpeg_cli":
        req_backend = "ffmpeg"

    has_pyav = _has_mod("av")
    ff_bin = ffmpeg_bin or shutil.which("ffmpeg")
    fp_bin = ffprobe_bin or shutil.which("ffprobe")

    if req_backend == "pyav" or (req_backend == "auto" and has_pyav):
        if not has_pyav:
            return _fp_make_incomplete_result(
                backend="none",
                reason_codes=["NO_MEDIA_BACKEND", "FRAMING_PROBE_INCOMPLETE"],
                notes=["PyAV backend requested but av module is unavailable."],
                screen_recording=screen_recording,
            )
        return _probe_framing_padding_pyav(
            media_path,
            exempt_ranges=norm_exempt,
            screen_recording=screen_recording,
            max_scan_depth_ratio=float(max_scan_depth_ratio),
            sample_count=int(sample_count),
            np_mod=np_mod,
        )

    if req_backend in ("auto", "ffmpeg") and ff_bin and fp_bin:
        return _probe_framing_padding_ffmpeg(
            media_path,
            ffmpeg_bin=ff_bin,
            ffprobe_bin=fp_bin,
            exempt_ranges=norm_exempt,
            screen_recording=screen_recording,
            max_scan_depth_ratio=float(max_scan_depth_ratio),
            sample_count=int(sample_count),
            np_mod=np_mod,
        )

    return _fp_make_incomplete_result(
        backend="none",
        reason_codes=["NO_MEDIA_BACKEND", "FRAMING_PROBE_INCOMPLETE"],
        notes=["Neither PyAV nor ffmpeg+ffprobe is available for framing padding analysis."],
        screen_recording=screen_recording,
    )


def probe_framing_padding(
    video_path: str | Path,
    *,
    exempt_ranges: list[tuple[float, float]] | None = None,
    screen_recording: bool = False,
    max_scan_depth_ratio: float = 0.42,
    sample_count: int = 16,
) -> dict[str, Any]:
    """Probe a video file for letterbox, pillarbox, hard-seam blur-pad, and feathered blur-pad framing defects."""
    return _probe_framing_padding_impl(
        video_path,
        exempt_ranges=exempt_ranges,
        screen_recording=screen_recording,
        max_scan_depth_ratio=max_scan_depth_ratio,
        sample_count=sample_count,
        backend="auto",
    )


def _frame_to_review_tile(
    frame: Any,
    stream: Any,
    np_mod: Any,
    image_mod: Any,
    color_warnings: set[str],
) -> Any:
    fmt_name = str(getattr(frame.format, "name", "") or "").lower()
    if any(tok in fmt_name for tok in ("10", "12", "16", "p010", "p016", "f32")):
        raise ValueError(f"UNSUPPORTED_BIT_DEPTH: pixel format {fmt_name!r} is >8-bit and not supported.")

    ccx = getattr(stream, "codec_context", None)
    c_space = _norm_color_tag(getattr(frame, "colorspace", None) or (getattr(ccx, "colorspace", None) if ccx else None))
    c_trc = _norm_color_tag(getattr(ccx, "color_trc", None) if ccx else None)
    c_prim = _norm_color_tag(getattr(ccx, "color_primaries", None) if ccx else None)
    if c_trc in ("smpte2084", "arib-std-b67") or c_prim.startswith("bt2020") or c_space.startswith("bt2020"):
        raise ValueError(
            f"UNSUPPORTED_HDR_COLORSPACE: HDR/BT.2020 stream (space={c_space}, trc={c_trc}, primaries={c_prim}) rejected."
        )
    use_bt601 = c_space in ("smpte170m", "bt470bg", "bt470m", "fcc", "5", "6")
    if use_bt601:
        color_warnings.add(f"BT601_COLOR_SPACE_DETECTED:{c_space}")

    w, h = int(frame.width), int(frame.height)
    if w <= 0 or h <= 0:
        raise ValueError(f"INVALID_FRAME_DIMENSIONS: {w}x{h}")

    def _slice_plane(plane_obj: Any, ph: int, pw: int) -> Any:
        ls = int(plane_obj.line_size)
        raw = np_mod.frombuffer(plane_obj, dtype=np_mod.uint8)
        if raw.size < ph * ls:
            raise ValueError(f"CORRUPT_PLANE_BUFFER: expected >= {ph * ls} bytes, got {raw.size}.")
        return raw[: ph * ls].reshape(ph, ls)[:, :pw]

    if fmt_name in ("yuv420p", "yuvj420p", "yuv422p", "yuvj422p", "yuv444p", "yuvj444p", "nv12"):
        y_u8 = _slice_plane(frame.planes[0], h, w).astype(np_mod.float32)
        if fmt_name == "nv12":
            cw, ch = (w + 1) // 2, (h + 1) // 2
            uv_raw = _slice_plane(frame.planes[1], ch, cw * 2)
            u_u8 = uv_raw[:, 0::2]
            v_u8 = uv_raw[:, 1::2]
        else:
            if "420" in fmt_name:
                cw, ch = (w + 1) // 2, (h + 1) // 2
            elif "422" in fmt_name:
                cw, ch = (w + 1) // 2, h
            else:
                cw, ch = w, h
            u_u8 = _slice_plane(frame.planes[1], ch, cw)
            v_u8 = _slice_plane(frame.planes[2], ch, cw)

        u_up = _bicubic_resize_plane(u_u8, h, w, np_mod)
        v_up = _bicubic_resize_plane(v_u8, h, w, np_mod)
        is_full = fmt_name.startswith("yuvj") or getattr(frame, "color_range", 0) == 2
        if is_full:
            yn = y_u8 / 255.0
            cb = (u_up - 128.0) / 255.0
            cr = (v_up - 128.0) / 255.0
        else:
            yn = (y_u8 - 16.0) / 219.0
            cb = (u_up - 128.0) / 224.0
            cr = (v_up - 128.0) / 224.0

        if use_bt601:
            r = yn + 1.402 * cr
            g = yn - 0.344136 * cb - 0.714136 * cr
            b = yn + 1.772 * cb
        else:
            r = yn + 1.5748 * cr
            g = yn - 0.187324 * cb - 0.468124 * cr
            b = yn + 1.8556 * cb
        rgb = np_mod.stack([r, g, b], axis=-1)
        rgb_u8 = np_mod.clip(np_mod.rint(rgb * 255.0), 0.0, 255.0).astype(np_mod.uint8)
        im = image_mod.fromarray(rgb_u8, mode="RGB")
    elif fmt_name == "rgb24":
        raw_p = _slice_plane(frame.planes[0], h, w * 3).reshape(h, w, 3).copy()
        im = image_mod.fromarray(raw_p, mode="RGB")
    elif fmt_name == "bgr24":
        raw_p = _slice_plane(frame.planes[0], h, w * 3).reshape(h, w, 3)[:, :, ::-1].copy()
        im = image_mod.fromarray(raw_p, mode="RGB")
    elif fmt_name == "rgba":
        raw_p = _slice_plane(frame.planes[0], h, w * 4).reshape(h, w, 4)[:, :, :3].copy()
        im = image_mod.fromarray(raw_p, mode="RGB")
    elif fmt_name == "gray":
        g_p = _slice_plane(frame.planes[0], h, w)
        im = image_mod.fromarray(np_mod.stack([g_p, g_p, g_p], axis=-1), mode="RGB")
    else:
        raise ValueError(f"UNSUPPORTED_PIXEL_FORMAT: {fmt_name!r}")

    sar = getattr(frame, "sample_aspect_ratio", None) or getattr(stream, "sample_aspect_ratio", None)
    if sar is not None:
        try:
            sar_f = float(sar)
            if math.isfinite(sar_f) and sar_f > 0 and abs(sar_f - 1.0) > 1e-3:
                if sar_f > 1.0:
                    nw = max(1, int(round(im.width * sar_f)))
                    resized = im.resize((nw, im.height), image_mod.Resampling.BICUBIC)
                else:
                    nh = max(1, int(round(im.height / sar_f)))
                    resized = im.resize((im.width, nh), image_mod.Resampling.BICUBIC)
                im.close()
                im = resized
        except (TypeError, ValueError, ZeroDivisionError):
            pass

    rot = _extract_stream_rotation(stream, frame)
    if rot == 90:
        rot_im = im.transpose(image_mod.Transpose.ROTATE_270)
        im.close()
        im = rot_im
    elif rot == 180:
        rot_im = im.transpose(image_mod.Transpose.ROTATE_180)
        im.close()
        im = rot_im
    elif rot == 270:
        rot_im = im.transpose(image_mod.Transpose.ROTATE_90)
        im.close()
        im = rot_im

    max_w, max_h = (960, 540) if im.width >= im.height else (540, 960)
    if im.width > max_w or im.height > max_h:
        scale = min(max_w / float(im.width), max_h / float(im.height))
        tw = max(1, int(round(im.width * scale)))
        th = max(1, int(round(im.height * scale)))
        scaled = im.resize((tw, th), image_mod.Resampling.BICUBIC)
        im.close()
        im = scaled
    return im


class _StreamingBenchmarkSampler:
    """Lazy forward-only benchmark video decoder; never loops or freeze-frames past benchmark EOF."""

    def __init__(self, path: Path, av_mod: Any, np_mod: Any, image_mod: Any) -> None:
        self.path = path
        self.av_mod = av_mod
        self.np_mod = np_mod
        self.image_mod = image_mod
        self.container = av_mod.open(str(path))
        vstreams = [s for s in self.container.streams if s.type == "video"]
        if not vstreams:
            self.container.close()
            raise ValueError(f"NO_VIDEO_STREAM: benchmark has no video stream ({path.name}).")
        self.stream = vstreams[0]
        self.width = int(self.stream.width or 0)
        self.height = int(self.stream.height or 0)
        rate = self.stream.average_rate or self.stream.guessed_rate
        self.fps = float(rate) if (rate and float(rate) > 0) else 24.0
        self.time_base_frac = Fraction(self.stream.time_base) if self.stream.time_base else Fraction(1, int(round(self.fps)))
        self.time_base = float(self.time_base_frac)
        self._iter = iter(self.container.decode(video=0))
        self.base_pts_frac: Fraction | None = None
        self.frame_count = 0
        self.eof = False
        self.pts_incomplete = False
        self.non_monotonic_pts = False
        self.prev_raw_t: float | None = None
        self.last_pos_dt = 1.0 / self.fps
        self.color_warnings: set[str] = set()
        self.prev_pair: tuple[float, int, Any] | None = None
        self.cur_pair: tuple[float, int, Any] | None = None
        self.last_t_s = 0.0
        self.full_duration_s = 0.0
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
            raw_frac = Fraction(int(frame.pts)) * self.time_base_frac
            if self.base_pts_frac is None:
                self.base_pts_frac = raw_frac
            t_s = float(raw_frac - self.base_pts_frac)
        else:
            self.pts_incomplete = True
            if self.base_pts_frac is None:
                self.base_pts_frac = Fraction(0)
            t_s = self.frame_count / self.fps
        if self.prev_raw_t is not None:
            dt_s = t_s - self.prev_raw_t
            if dt_s <= 0.0:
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
        self.prev_pair = self.cur_pair
        self.cur_pair = (t_s, idx, tile)
        return True

    def sample_at(self, target_t: float) -> tuple[Any | None, float | None, int | None, bool]:
        while not self.eof and self.cur_pair is not None and self.cur_pair[0] < target_t:
            if not self._advance():
                break
        if self.cur_pair is None:
            return None, None, None, True
        if self.eof and target_t > self.cur_pair[0] + 0.05:
            return None, None, None, True
        chosen = self.cur_pair
        if self.prev_pair is not None and abs(self.prev_pair[0] - target_t) <= abs(self.cur_pair[0] - target_t):
            chosen = self.prev_pair
        return chosen[2].copy(), chosen[0], chosen[1], False

    def close(self) -> None:
        if self.prev_pair is not None:
            self.prev_pair[2].close()
            self.prev_pair = None
        if self.cur_pair is not None:
            self.cur_pair[2].close()
            self.cur_pair = None
        if self.container is not None:
            try:
                self.container.close()
            except Exception:
                pass
            self.container = None


def _render_review_page(
    entries: list[dict[str, Any]],
    out_path: Path,
    *,
    has_benchmark: bool,
    image_mod: Any,
    draw_mod: Any,
) -> dict[str, Any]:
    cell_w = max(e["final_tile"].width for e in entries)
    cell_h = max(e["final_tile"].height for e in entries)
    if has_benchmark:
        for e in entries:
            if e["bench_tile"] is not None:
                cell_w = max(cell_w, e["bench_tile"].width)
                cell_h = max(cell_h, e["bench_tile"].height)

    header_h = 28
    pad = 8
    pair_gap = 6
    pair_w = (cell_w * 2 + pair_gap) if has_benchmark else cell_w
    pair_h = header_h + cell_h
    cols = 2 if len(entries) > 1 else 1
    rows = math.ceil(len(entries) / cols)
    canvas_w = cols * pair_w + (cols + 1) * pad
    canvas_h = rows * pair_h + (rows + 1) * pad
    canvas = image_mod.new("RGB", (canvas_w, canvas_h), (24, 26, 30))
    draw = draw_mod.Draw(canvas)

    try:
        for pos, entry in enumerate(entries):
            r, c = divmod(pos, cols)
            ox = pad + c * (pair_w + pad)
            oy = pad + r * (pair_h + pad)
            ft = entry["actual_t_s"]
            fidx = entry["frame_index"]
            flags = []
            if entry["is_tail_anchor"]:
                flags.append("TAIL")
            if entry["is_last_decodable"]:
                flags.append("LAST")
            tag = f" [{'/'.join(flags)}]" if flags else ""
            if has_benchmark:
                if entry["benchmark_missing"]:
                    hdr = f"T={ft:.2f}s | L:Bench MISSING | R:Final #{fidx}{tag}"
                else:
                    hdr = f"T={ft:.2f}s | L:Bench #{entry['benchmark_frame_index']} ({entry['benchmark_t_s']:.2f}s) | R:Final #{fidx}{tag}"
            else:
                hdr = f"T={ft:.2f}s | Final #{fidx}{tag}"
            draw.rectangle([ox, oy, ox + pair_w - 1, oy + header_h - 1], fill=(38, 42, 48))
            draw.text((ox + 6, oy + 7), hdr, fill=(240, 244, 248))

            if has_benchmark:
                left_box = image_mod.new("RGB", (cell_w, cell_h), (18, 18, 22))
                btile = entry["bench_tile"]
                if btile is not None:
                    left_box.paste(btile, ((cell_w - btile.width) // 2, (cell_h - btile.height) // 2))
                else:
                    ldraw = draw_mod.Draw(left_box)
                    ldraw.line([(0, 0), (cell_w - 1, cell_h - 1)], fill=(120, 45, 45), width=2)
                    ldraw.line([(cell_w - 1, 0), (0, cell_h - 1)], fill=(120, 45, 45), width=2)
                    ldraw.rectangle([8, max(8, cell_h // 2 - 20), max(10, cell_w - 9), min(cell_h - 8, cell_h // 2 + 20)], fill=(45, 22, 22))
                    ldraw.text((16, max(12, cell_h // 2 - 6)), "BENCHMARK ENDED (NO FRAME)", fill=(255, 210, 210))
                canvas.paste(left_box, (ox, oy + header_h))
                left_box.close()

                right_x = ox + cell_w + pair_gap
                right_box = image_mod.new("RGB", (cell_w, cell_h), (12, 14, 16))
                ftile = entry["final_tile"]
                right_box.paste(ftile, ((cell_w - ftile.width) // 2, (cell_h - ftile.height) // 2))
                canvas.paste(right_box, (right_x, oy + header_h))
                right_box.close()
            else:
                single_box = image_mod.new("RGB", (cell_w, cell_h), (12, 14, 16))
                ftile = entry["final_tile"]
                single_box.paste(ftile, ((cell_w - ftile.width) // 2, (cell_h - ftile.height) // 2))
                canvas.paste(single_box, (ox, oy + header_h))
                single_box.close()

        canvas.save(out_path, format="PNG", compress_level=3)
        page_sha = _sha256_file(out_path)
        return {
            "filename": out_path.name,
            "sha256": page_sha,
            "width": canvas_w,
            "height": canvas_h,
            "sample_indices": [e["index"] for e in entries],
            "timestamps_s": [round(e["actual_t_s"], 4) for e in entries],
        }
    finally:
        canvas.close()
        for entry in entries:
            if entry.get("final_tile") is not None:
                entry["final_tile"].close()
                entry["final_tile"] = None
            if entry.get("bench_tile") is not None:
                entry["bench_tile"].close()
                entry["bench_tile"] = None


def _is_managed_review_file(name: str) -> bool:
    return name == "review_sheet_manifest.json" or bool(re.fullmatch(r"review_page_\d+\.png", name))


def _commit_staged_review_dir(staging_dir: Path, out_dir_resolved: Path) -> None:
    if out_dir_resolved.exists() and not out_dir_resolved.is_dir():
        raise OSError(f"OUTPUT_DIR_ERROR: target path exists and is not a directory: {out_dir_resolved}")

    if not out_dir_resolved.exists():
        os.rename(staging_dir, out_dir_resolved)
        return

    existing_entries = list(out_dir_resolved.iterdir())
    all_managed = all(p.is_file() and _is_managed_review_file(p.name) for p in existing_entries)
    backup_dir = out_dir_resolved.parent / f".review_sheet_prev_{os.getpid()}_{uuid.uuid4().hex[:8]}"

    if all_managed:
        os.rename(out_dir_resolved, backup_dir)
        try:
            os.rename(staging_dir, out_dir_resolved)
        except Exception:
            if not out_dir_resolved.exists() and backup_dir.exists():
                try:
                    os.rename(backup_dir, out_dir_resolved)
                except Exception:
                    pass
            raise
        shutil.rmtree(backup_dir, ignore_errors=True)
        return

    backup_dir.mkdir(parents=True, exist_ok=False)
    moved_old: list[str] = []
    moved_new: list[str] = []
    try:
        for old_p in sorted(existing_entries, key=lambda p: p.name):
            if old_p.is_file() and _is_managed_review_file(old_p.name):
                os.replace(old_p, backup_dir / old_p.name)
                moved_old.append(old_p.name)
        for staged_p in sorted(staging_dir.iterdir(), key=lambda p: p.name):
            os.replace(staged_p, out_dir_resolved / staged_p.name)
            moved_new.append(staged_p.name)
    except Exception:
        for new_name in moved_new:
            np_dst = out_dir_resolved / new_name
            if np_dst.exists():
                try:
                    np_dst.unlink()
                except Exception:
                    pass
        for old_name in reversed(moved_old):
            bp_src = backup_dir / old_name
            if bp_src.exists():
                try:
                    os.replace(bp_src, out_dir_resolved / old_name)
                except Exception:
                    pass
        shutil.rmtree(backup_dir, ignore_errors=True)
        raise
    shutil.rmtree(backup_dir, ignore_errors=True)
    shutil.rmtree(staging_dir, ignore_errors=True)


def generate_review_sheets(
    final_path: Path,
    out_dir: Path,
    *,
    benchmark_path: Path | None = None,
    interval_s: float = 1.0,
    pairs_per_page: int = MAX_REVIEW_PAIRS_PER_PAGE,
) -> tuple[dict[str, Any], int]:
    if not _is_num(interval_s) or float(interval_s) <= 0.0 or float(interval_s) > 1.0:
        return {
            "ok": False,
            "error_code": "INVALID_INTERVAL",
            "message": f"interval_s must be finite and in (0, 1.0] (got {interval_s!r}).",
        }, 2
    if not _is_int(pairs_per_page) or not (1 <= pairs_per_page <= MAX_REVIEW_PAIRS_PER_PAGE):
        return {
            "ok": False,
            "error_code": "INVALID_PAGE_SIZE",
            "message": f"pairs_per_page must be int in [1, {MAX_REVIEW_PAIRS_PER_PAGE}] (got {pairs_per_page!r}).",
        }, 2
    if not final_path.is_file():
        return {"ok": False, "error_code": "FILE_NOT_FOUND", "message": f"Final video not found: {final_path}"}, 2
    if benchmark_path is not None and not benchmark_path.is_file():
        return {"ok": False, "error_code": "FILE_NOT_FOUND", "message": f"Benchmark video not found: {benchmark_path}"}, 2

    missing_deps = [m for m in ("av", "numpy", "PIL") if not _has_mod(m)]
    if missing_deps:
        return {
            "ok": False,
            "error_code": "MISSING_DEPENDENCY",
            "message": f"review-sheet requires PyAV (av), NumPy (numpy), and Pillow (PIL); missing: {missing_deps}.",
        }, 2

    interval_f = float(interval_s)
    staging_dir: Path | None = None
    final_container = None
    bench_sampler: _StreamingBenchmarkSampler | None = None
    page_buffer: list[dict[str, Any]] = []
    pending_regular: deque[dict[str, Any]] = deque()
    tail_ring: deque[tuple[float, int, Any]] = deque()
    prev_item: tuple[float, int, Any] | None = None
    last_item: tuple[float, int, Any] | None = None

    def _cleanup_open_tiles() -> None:
        nonlocal prev_item, last_item
        for entry in page_buffer:
            if entry.get("final_tile") is not None:
                entry["final_tile"].close()
            if entry.get("bench_tile") is not None:
                entry["bench_tile"].close()
        page_buffer.clear()
        while pending_regular:
            pend = pending_regular.popleft()
            if pend.get("tile") is not None:
                pend["tile"].close()
        while tail_ring:
            _, _, tile = tail_ring.popleft()
            tile.close()
        if prev_item is not None:
            prev_item[2].close()
            prev_item = None
        if last_item is not None:
            last_item[2].close()
            last_item = None

    try:
        try:
            import av  # type: ignore
            import numpy as np  # type: ignore
            from PIL import Image, ImageDraw  # type: ignore
        except Exception as imp_exc:
            raise ImportError(f"MISSING_DEPENDENCY: failed importing review-sheet dependency: {imp_exc}") from imp_exc

        out_dir_resolved = out_dir.resolve()
        if out_dir_resolved.exists() and not out_dir_resolved.is_dir():
            raise OSError(f"OUTPUT_DIR_ERROR: out_dir exists and is not a directory: {out_dir_resolved}")
        out_dir_resolved.parent.mkdir(parents=True, exist_ok=True)
        staging_dir = Path(tempfile.mkdtemp(prefix=".review_sheet_stage_", dir=str(out_dir_resolved.parent)))

        final_sha = _sha256_file(final_path)
        bench_sha = _sha256_file(benchmark_path) if benchmark_path is not None else None

        final_container = av.open(str(final_path))
        vstreams = [s for s in final_container.streams if s.type == "video"]
        if not vstreams:
            raise ValueError("NO_VIDEO_STREAM: final video has no video stream.")
        vs = vstreams[0]
        width = int(vs.width or 0)
        height = int(vs.height or 0)
        rate = vs.average_rate or vs.guessed_rate
        fps = float(rate) if (rate and float(rate) > 0) else 24.0
        time_base_frac = Fraction(vs.time_base) if vs.time_base else Fraction(1, int(round(fps)))

        est_dur = 0.0
        if vs.duration is not None and vs.time_base:
            est_dur = float(Fraction(int(vs.duration)) * time_base_frac)
        elif final_container.duration is not None:
            est_dur = float(final_container.duration) / 1_000_000.0
        if est_dur > 0 and (int(math.floor(est_dur / interval_f)) + 1) > MAX_REVIEW_SAMPLES:
            raise ValueError(
                f"SAMPLE_LIMIT_EXCEEDED: duration {est_dur:.2f}s at interval {interval_f:.3f}s exceeds hard cap {MAX_REVIEW_SAMPLES} samples (do not coarsen interval)."
            )

        if benchmark_path is not None:
            bench_sampler = _StreamingBenchmarkSampler(benchmark_path, av, np, Image)

        base_pts_frac: Fraction | None = None
        pts_incomplete = False
        non_monotonic_pts = False
        frame_count = 0
        prev_t_raw: float | None = None
        nominal_dt = 1.0 / fps
        last_pos_dt = nominal_dt
        vfr_tol = max(0.004, 0.15 * nominal_dt)
        vfr_irregular = 0
        max_dt_dev = 0.0
        color_warnings: set[str] = set()

        pages_meta: list[dict[str, Any]] = []
        samples_meta: list[dict[str, Any]] = []
        raw_sample_ts: list[float] = []
        emitted_frame_indices: set[int] = set()
        scheduled_frame_indices: set[int] = set()
        short_bench_missing = 0
        last_selected_t: float | None = None
        next_target = 0.0

        def _flush_page() -> None:
            if not page_buffer:
                return
            pidx = len(pages_meta) + 1
            p_path = staging_dir / f"review_page_{pidx:03d}.png"  # type: ignore[operator]
            p_info = _render_review_page(
                page_buffer,
                p_path,
                has_benchmark=(bench_sampler is not None),
                image_mod=Image,
                draw_mod=ImageDraw,
            )
            p_info["page_index"] = pidx
            pages_meta.append(p_info)
            page_buffer.clear()

        def _commit_sample(
            t_actual: float,
            fidx: int,
            tile_im: Any,
            *,
            target_t: float,
            is_tail_anchor: bool = False,
            is_last_decodable: bool = False,
        ) -> None:
            nonlocal short_bench_missing
            if len(samples_meta) >= MAX_REVIEW_SAMPLES:
                tile_im.close()
                raise ValueError(
                    f"SAMPLE_LIMIT_EXCEEDED: reached hard cap {MAX_REVIEW_SAMPLES} samples (do not coarsen interval)."
                )
            btile = None
            bt_s = None
            bfidx = None
            bmiss = False
            if bench_sampler is not None:
                btile, bt_s, bfidx, bmiss = bench_sampler.sample_at(t_actual)
                if bmiss:
                    short_bench_missing += 1
            sidx = len(samples_meta)
            entry = {
                "index": sidx,
                "target_t_s": round(target_t, 4),
                "actual_t_s": round(t_actual, 4),
                "frame_index": fidx,
                "benchmark_t_s": round(bt_s, 4) if bt_s is not None else None,
                "benchmark_frame_index": bfidx,
                "benchmark_missing": bmiss,
                "is_tail_anchor": is_tail_anchor,
                "is_last_decodable": is_last_decodable,
                "final_tile": tile_im,
                "bench_tile": btile,
            }
            samples_meta.append({k: v for k, v in entry.items() if k not in ("final_tile", "bench_tile")})
            raw_sample_ts.append(t_actual)
            emitted_frame_indices.add(fidx)
            page_buffer.append(entry)
            if len(page_buffer) >= pairs_per_page:
                _flush_page()

        def _schedule_regular(t_actual: float, fidx: int, tile_im: Any, target_t: float) -> None:
            if len(samples_meta) + len(pending_regular) >= MAX_REVIEW_SAMPLES:
                tile_im.close()
                raise ValueError(
                    f"SAMPLE_LIMIT_EXCEEDED: reached hard cap {MAX_REVIEW_SAMPLES} samples (do not coarsen interval)."
                )
            pending_regular.append(
                {
                    "t_raw": t_actual,
                    "frame_index": fidx,
                    "tile": tile_im,
                    "target_t": target_t,
                    "is_tail_anchor": False,
                    "is_last_decodable": False,
                }
            )
            scheduled_frame_indices.add(fidx)

        for frame in final_container.decode(video=0):
            if frame.pts is None:
                pts_incomplete = True
                if base_pts_frac is None:
                    base_pts_frac = Fraction(0)
                t_s = frame_count / fps
            else:
                raw_frac = Fraction(int(frame.pts)) * time_base_frac
                if base_pts_frac is None:
                    base_pts_frac = raw_frac
                t_s = float(raw_frac - base_pts_frac)

            if prev_t_raw is not None:
                dt_s = t_s - prev_t_raw
                if dt_s <= 0.0:
                    non_monotonic_pts = True
                else:
                    last_pos_dt = dt_s
                    dev = abs(dt_s - nominal_dt)
                    if dev > max_dt_dev:
                        max_dt_dev = dev
                    if dev > vfr_tol:
                        vfr_irregular += 1
            prev_t_raw = t_s

            tile = _frame_to_review_tile(frame, vs, np, Image, color_warnings)
            fidx = frame_count
            frame_count += 1

            tail_ring.append((t_s, fidx, tile.copy()))
            while len(tail_ring) > 2 and (t_s - tail_ring[1][0]) > REVIEW_TAIL_HOLDBACK_S:
                _, _, old_t = tail_ring.popleft()
                old_t.close()
            while len(tail_ring) > MAX_TAIL_RING_ITEMS:
                _, _, old_t = tail_ring.popleft()
                old_t.close()

            if frame_count == 1:
                _schedule_regular(t_s, fidx, tile.copy(), 0.0)
                last_selected_t = t_s
                next_target = interval_f
            else:
                while t_s >= next_target - 1e-9:
                    use_prev = False
                    if prev_item is not None and prev_item[1] not in scheduled_frame_indices:
                        if (
                            last_selected_t is not None
                            and (t_s - last_selected_t) > 1.0
                            and (prev_item[0] - last_selected_t) <= 1.0
                            and prev_item[0] > last_selected_t
                        ):
                            use_prev = True
                        elif abs(prev_item[0] - next_target) <= abs(t_s - next_target):
                            use_prev = True
                    if use_prev and prev_item is not None:
                        ct, cidx, ctile = prev_item
                    else:
                        ct, cidx, ctile = t_s, fidx, tile
                    if cidx not in scheduled_frame_indices:
                        _schedule_regular(ct, cidx, ctile.copy(), next_target)
                        last_selected_t = ct
                        next_target = ct + interval_f
                    else:
                        next_target += interval_f
                    if (len(samples_meta) + len(pending_regular)) >= MAX_REVIEW_SAMPLES and t_s >= next_target - 1e-9:
                        raise ValueError(
                            f"SAMPLE_LIMIT_EXCEEDED: exceeded hard cap {MAX_REVIEW_SAMPLES} samples."
                        )

            while pending_regular and (t_s - pending_regular[0]["t_raw"]) > REVIEW_TAIL_HOLDBACK_S:
                pend = pending_regular.popleft()
                _commit_sample(
                    pend["t_raw"],
                    pend["frame_index"],
                    pend["tile"],
                    target_t=pend["target_t"],
                    is_tail_anchor=pend["is_tail_anchor"],
                    is_last_decodable=pend["is_last_decodable"],
                )

            if prev_item is not None:
                prev_item[2].close()
            prev_item = (t_s, fidx, tile)
            if last_item is not None:
                last_item[2].close()
            last_item = (t_s, fidx, tile.copy())

        if frame_count == 0 or last_item is None:
            raise ValueError("ZERO_FRAMES: final video decoded 0 frames.")

        last_frame_t = last_item[0]
        full_dur_s = last_frame_t + last_pos_dt
        tail_target = max(0.0, full_dur_s - 0.2)

        tail_candidates: dict[int, dict[str, Any]] = {}
        while pending_regular:
            pend = pending_regular.popleft()
            tail_candidates[pend["frame_index"]] = pend

        if tail_ring:
            best_tail = min(tail_ring, key=lambda item: (abs(item[0] - tail_target), item[1]))
            if best_tail[1] in emitted_frame_indices:
                for sm in samples_meta:
                    if sm["frame_index"] == best_tail[1]:
                        sm["is_tail_anchor"] = True
            elif best_tail[1] in tail_candidates:
                tail_candidates[best_tail[1]]["is_tail_anchor"] = True
            else:
                tail_candidates[best_tail[1]] = {
                    "t_raw": best_tail[0],
                    "frame_index": best_tail[1],
                    "tile": best_tail[2].copy(),
                    "target_t": tail_target,
                    "is_tail_anchor": True,
                    "is_last_decodable": (best_tail[1] == last_item[1]),
                }

        if last_item[1] in emitted_frame_indices:
            for sm in samples_meta:
                if sm["frame_index"] == last_item[1]:
                    sm["is_last_decodable"] = True
        elif last_item[1] in tail_candidates:
            tail_candidates[last_item[1]]["is_last_decodable"] = True
            if abs(last_item[0] - tail_target) <= 0.05:
                tail_candidates[last_item[1]]["is_tail_anchor"] = True
        else:
            tail_candidates[last_item[1]] = {
                "t_raw": last_item[0],
                "frame_index": last_item[1],
                "tile": last_item[2].copy(),
                "target_t": last_frame_t,
                "is_tail_anchor": (abs(last_item[0] - tail_target) <= 0.05),
                "is_last_decodable": True,
            }

        sorted_tail_entries = sorted(tail_candidates.values(), key=lambda it: (it["t_raw"], it["frame_index"]))
        try:
            for idx_cand, cand in enumerate(sorted_tail_entries):
                t_im = cand["tile"]
                cand["tile"] = None
                _commit_sample(
                    cand["t_raw"],
                    cand["frame_index"],
                    t_im,
                    target_t=cand["target_t"],
                    is_tail_anchor=cand["is_tail_anchor"],
                    is_last_decodable=cand["is_last_decodable"],
                )
        finally:
            for cand in sorted_tail_entries:
                if cand.get("tile") is not None:
                    cand["tile"].close()
                    cand["tile"] = None

        _flush_page()

        actual_ts = [float(sm["actual_t_s"]) for sm in samples_meta]
        raw_gaps = [raw_sample_ts[i + 1] - raw_sample_ts[i] for i in range(len(raw_sample_ts) - 1)]
        neg_or_zero_gaps = [g for g in raw_gaps if g <= 0.0]
        max_gap_raw = max(raw_gaps) if raw_gaps else 0.0
        max_gap_display = round(max_gap_raw, 6) if max_gap_raw > 1.0 else round(max_gap_raw, 4)
        total_pairs = max(0, frame_count - 1)
        vfr_ratio = (vfr_irregular / total_pairs) if total_pairs else 0.0
        vfr_detected = bool(
            total_pairs >= 4 and (vfr_ratio > 0.10 or max_dt_dev > max(0.015, 0.35 * nominal_dt))
        )

        coverage_issues: list[str] = []
        if pts_incomplete:
            coverage_issues.append("PTS_INCOMPLETE: one or more frames lacked valid PTS.")
        if non_monotonic_pts:
            coverage_issues.append("NON_MONOTONIC_PTS: backward or duplicate frame PTS detected.")
        if bench_sampler is not None and bench_sampler.pts_incomplete:
            coverage_issues.append("BENCHMARK_PTS_INCOMPLETE: one or more benchmark frames lacked valid PTS.")
        if bench_sampler is not None and bench_sampler.non_monotonic_pts:
            coverage_issues.append("BENCHMARK_NON_MONOTONIC_PTS: backward or duplicate benchmark frame PTS detected.")
        if neg_or_zero_gaps:
            coverage_issues.append(
                f"NON_MONOTONIC_SAMPLE_TIMESTAMPS: min_sample_gap_s={min(neg_or_zero_gaps):.6f}s <= 0.0s."
            )
        if max_gap_raw > 1.0:
            coverage_issues.append(f"MAX_SAMPLE_GAP_EXCEEDED: max_sample_gap_s={max_gap_raw:.6f}s > 1.0s.")
        if not any(sm.get("is_last_decodable") for sm in samples_meta):
            coverage_issues.append("MISSING_LAST_DECODABLE_FRAME")
        coverage_complete = len(coverage_issues) == 0

        has_bench_manifest = benchmark_path is not None and bench_sampler is not None
        manifest: dict[str, Any] = {
            "schema_version": "1.0",
            "layout": "left_benchmark_right_final" if has_bench_manifest else "single_final",
            "manual_review_required": True,
            "sheets_complete_not_approved": True,
            "final_video": {
                "filename": final_path.name,
                "sha256": final_sha,
                "width": width,
                "height": height,
                "frame_count": frame_count,
                "duration_s": round(full_dur_s, 4),
                "last_decodable_frame_t_s": round(last_frame_t, 4),
                "last_decodable_frame_index": last_item[1],
                "vfr_detected": vfr_detected,
                "vfr_note": "VFR review sheets do not replace CFR probe validation." if vfr_detected else "",
                "color_warnings": sorted(color_warnings),
            },
            "benchmark_video": (
                {
                    "filename": benchmark_path.name,
                    "sha256": bench_sha,
                    "width": bench_sampler.width,
                    "height": bench_sampler.height,
                    "frame_count": bench_sampler.frame_count,
                    "duration_s": round(bench_sampler.full_duration_s, 4),
                    "last_decodable_frame_t_s": round(bench_sampler.last_t_s, 4),
                    "pts_incomplete": bench_sampler.pts_incomplete,
                    "non_monotonic_pts": bench_sampler.non_monotonic_pts,
                    "short_benchmark_missing_slots": short_bench_missing,
                    "color_warnings": sorted(bench_sampler.color_warnings),
                }
                if has_bench_manifest and bench_sampler is not None and benchmark_path is not None
                else None
            ),
            "interval_s": interval_f,
            "max_pairs_per_page": pairs_per_page,
            "sample_count": len(samples_meta),
            "actual_sample_timestamps_s": actual_ts,
            "max_sample_gap_s": max_gap_display,
            "max_sample_gap_s_raw": max_gap_raw,
            "coverage_complete": coverage_complete,
            "coverage_issues": coverage_issues,
            "pages": pages_meta,
            "samples": samples_meta,
        }
        manifest_stage = staging_dir / "review_sheet_manifest.json"
        manifest_stage.write_text(_dump_json(manifest) + "\n", encoding="utf-8")
        manifest_sha = _sha256_file(manifest_stage)

        _cleanup_open_tiles()
        if bench_sampler is not None:
            bench_sampler.close()
            bench_sampler = None
        if final_container is not None:
            final_container.close()
            final_container = None

        _commit_staged_review_dir(staging_dir, out_dir_resolved)

        summary_out = {
            "ok": coverage_complete,
            "status": "OK" if coverage_complete else "INCOMPLETE_COVERAGE",
            "layout": manifest["layout"],
            "manual_review_required": True,
            "out_dir": str(out_dir_resolved),
            "manifest_path": str(out_dir_resolved / "review_sheet_manifest.json"),
            "manifest_sha256": manifest_sha,
            "page_count": len(pages_meta),
            "sample_count": len(samples_meta),
            "max_sample_gap_s": max_gap_display,
            "coverage_complete": coverage_complete,
            "coverage_issues": coverage_issues,
            "vfr_detected": vfr_detected,
        }
        return summary_out, (0 if coverage_complete else 1)
    except Exception as exc:
        msg = str(exc)
        code = msg.split(":", 1)[0].strip() if ":" in msg and msg.split(":", 1)[0].isupper() else (
            "MISSING_DEPENDENCY" if isinstance(exc, ImportError) else (
                "OUTPUT_DIR_ERROR" if isinstance(exc, OSError) else "REVIEW_SHEET_ERROR"
            )
        )
        return {"ok": False, "error_code": code, "message": msg}, 2
    finally:
        _cleanup_open_tiles()
        if bench_sampler is not None:
            bench_sampler.close()
        if final_container is not None:
            try:
                final_container.close()
            except Exception:
                pass
        if staging_dir is not None and staging_dir.exists():
            shutil.rmtree(staging_dir, ignore_errors=True)


def cmd_review_sheet(args: argparse.Namespace) -> int:
    res, rc = generate_review_sheets(
        Path(args.final),
        Path(args.out_dir),
        benchmark_path=Path(args.benchmark) if args.benchmark else None,
        interval_s=args.interval,
        pairs_per_page=args.max_pairs_per_page,
    )
    print(_dump_json(res))
    return rc


def cmd_scaffold(args: argparse.Namespace) -> int:
    """Generate clean minimal JSON scaffolds from bundled templates for a given video_id."""
    tmpl_dir = Path(__file__).resolve().parent.parent / "assets" / "templates"
    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    vid = args.video_id.strip() or "V01_demo"
    created: list[str] = []

    for fname, key_map in (
        ("storyboard.template.json", "storyboard.json"),
        ("assembly_spec.template.json", "assembly_spec.json"),
        ("hero_refs.template.json", "hero_refs.json"),
    ):
        src_fp = tmpl_dir / fname
        if not src_fp.is_file():
            continue
        obj = load_json_strict(src_fp.read_text(encoding="utf-8"))
        if isinstance(obj, dict):
            old_vid = obj.get("video_id") if isinstance(obj.get("video_id"), str) else ""
            if "video_id" in obj:
                obj["video_id"] = vid
            if key_map == "storyboard.json" and old_vid and old_vid != vid:
                bt = obj.get("benchmark_template")
                if isinstance(bt, dict) and isinstance(bt.get("normalized_video_path"), str):
                    bt["normalized_video_path"] = bt["normalized_video_path"].replace(f"/{old_vid}/", f"/{vid}/")
            if key_map == "assembly_spec.json":
                if isinstance(obj.get("output"), dict):
                    obj["output"]["final_mp4"] = f"deliverables/{vid}/01_final.mp4"
                    obj["output"]["qa_contact_sheet"] = f"deliverables/{vid}/02_qa_contact_sheet.jpg"
                if old_vid and old_vid != vid:
                    for seg in obj.get("segments") or []:
                        if isinstance(seg, dict) and isinstance(seg.get("path"), str):
                            seg["path"] = seg["path"].replace(f"/{old_vid}/", f"/{vid}/")
                    am = obj.get("audio_mix")
                    if isinstance(am, dict):
                        for ak in ("vo_path", "bgm_path"):
                            if isinstance(am.get(ak), str):
                                am[ak] = am[ak].replace(f"/{old_vid}/", f"/{vid}/")
        dst_fp = out_dir / key_map
        if dst_fp.exists() and not args.force:
            continue
        dst_fp.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        created.append(str(dst_fp))

    print(_dump_json({"ok": True, "video_id": vid, "out_dir": str(out_dir), "created": created}))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Deterministic post-production capability probe, timeline planner, scaffold, and media QA CLI.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_env = sub.add_parser("env", help="Probe local FFmpeg, PyAV, Pillow/raqm, Playwright, and caption routing capabilities.")
    p_env.add_argument("--json", action="store_true", help="Emit JSON output (always JSON).")
    p_env.set_defaults(func=cmd_env)

    p_plan = sub.add_parser("plan", help="Validate assembly_spec.json and compute deterministic frame boundaries.")
    p_plan.add_argument("spec", help="Path to assembly_spec.json.")
    p_plan.add_argument("--json", action="store_true", help="Emit JSON output (always JSON).")
    p_plan.set_defaults(func=cmd_plan)

    p_scaf = sub.add_parser("scaffold", help="Generate editable JSON scaffolds (storyboard, assembly_spec, hero_refs) for a video_id.")
    p_scaf.add_argument("--video-id", required=True, help="Target video_id (e.g. V01_product_demo).")
    p_scaf.add_argument("--out-dir", required=True, help="Output directory for generated JSON files.")
    p_scaf.add_argument("--force", action="store_true", help="Overwrite existing JSON files in out-dir.")
    p_scaf.set_defaults(func=cmd_scaffold)

    p_probe = sub.add_parser("probe", help="Run Layer 1 video/audio QA probes on a media file.")
    p_probe.add_argument("media", help="Path to MP4/MOV/MKV media file.")
    p_probe.add_argument("--spec", default=None, help="Optional assembly_spec.json to load audio_mode, static_exempt_ranges, and output parity.")
    p_probe.add_argument("--exempt", action="append", default=[], help="Exempt single trailing static end-card interval t0:t1 in seconds (<=3.0s; multiple ranges rejected).")
    p_probe.add_argument("--silent-pdp", action="store_true", help="Skip audio loudness checks for silent PDP clips.")
    p_probe.add_argument("--screen-recording", action="store_true", help="Use stricter 1%% duplicate-frame threshold for real UI recordings.")
    p_probe.add_argument("--black-profile", choices=sorted(VALID_BLACK_PROFILES), default="normal", help="Black frame luminance threshold profile.")
    p_probe.add_argument("--motion-profile", choices=sorted(VALID_MOTION_PROFILES), default="standard", help="Motion probe profile (standard vs beat-synced stop_motion_replica).")
    p_probe.add_argument("--backend", choices=sorted(VALID_BACKENDS), default="auto", help="Force media decode backend.")
    p_probe.add_argument("--json", action="store_true", help="Emit JSON output (always JSON).")
    p_probe.set_defaults(func=cmd_probe)

    p_rs = sub.add_parser("review-sheet", help="Stream-render <=1.0s side-by-side frame review sheets and manifest.")
    p_rs.add_argument("final", help="Path to final video file.")
    p_rs.add_argument("--benchmark", default=None, help="Optional benchmark video file for left/right comparison.")
    p_rs.add_argument("--out-dir", required=True, help="Output directory for review_page_*.png and review_sheet_manifest.json.")
    p_rs.add_argument("--interval", type=float, default=1.0, help="Sampling interval in seconds (0 < interval <= 1.0).")
    p_rs.add_argument("--max-pairs-per-page", type=int, default=MAX_REVIEW_PAIRS_PER_PAGE, help="Pairs per page (1..6).")
    p_rs.add_argument("--json", action="store_true", help="Emit JSON output (always JSON).")
    p_rs.set_defaults(func=cmd_review_sheet)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
