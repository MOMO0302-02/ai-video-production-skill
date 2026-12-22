#!/usr/bin/env python3
"""Zero-required-dependency post-production environment probe, timeline planner, and media QA CLI.

Subcommands (std-lib only at import time; optional PyAV / FFmpeg / Pillow probed at runtime):
  env   - Detect available local media/typography capabilities and compute safe caption routing.
  plan  - Deterministically validate an assembly_spec.json (1.0 or 1.1) and compute frame boundaries.
  probe - Run Layer 1 objective video/audio QA probes with shared static-exemption math.
"""

from __future__ import annotations

import argparse
import array
import importlib.util
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
import threading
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

                # Static card / exempt start MUST NOT use a blend transition onto the static range.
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

                if "y_px" in ov and ov.get("y_px") is not None:
                    yp = ov.get("y_px")
                    if not _is_num(yp) or not (0 <= float(yp) < height_val):
                        errors.append(f"overlay '{oid}' y_px ({yp!r}) must be within [0, {height_val}).")
                    elif is_9x16 and ov.get("enabled", True) is not False:
                        y_min_916 = math.ceil(height_val * 156 / 1920)
                        y_max_916 = math.floor(height_val * 0.80)
                        if not (y_min_916 <= float(yp) <= y_max_916):
                            errors.append(
                                f"overlay '{oid}' 9:16 y_px ({yp!r}) violates vertical safe zone [{y_min_916}, {y_max_916}]."
                            )
                        else:
                            fsize = ov.get("font_size_px")
                            est_fsize = float(fsize) if _is_num(fsize) and float(fsize) > 0 else (
                                64.0 if ov.get("style") in ("bold_callout_badge", "dual_layer_cta_card") else 0.0
                            )
                            if est_fsize > 0:
                                txt_val = str(ov.get("text") or "")
                                explicit_lines = txt_val.count("\n") + 1
                                est_lines = 2 if ov.get("style") == "dual_layer_cta_card" else max(1, explicit_lines)
                                est_bottom = float(yp) + est_fsize * 1.2 * est_lines
                                if est_bottom > y_max_916 + 1e-6:
                                    errors.append(
                                        f"overlay '{oid}' 9:16 bottom ({est_bottom:.1f}px) overflows vertical safe zone ceiling {y_max_916}px."
                                    )

                mw = ov.get("max_width_px")
                if mw is not None:
                    if not _is_num(mw) or float(mw) <= 0 or float(mw) > max_allowed_w:
                        errors.append(f"overlay '{oid}' max_width_px ({mw!r}) must be in (0, {max_allowed_w}].")

                is_cta_enabled = ov.get("style") == "dual_layer_cta_card" and ov.get("enabled", True) is not False
                if ov.get("style") == "bold_callout_badge" or is_cta_enabled:
                    if ov.get("auto_wrap") is not True or not _is_num(mw) or float(mw) <= 0 or float(mw) > max_allowed_w:
                        errors.append(
                            f"overlay '{oid}' {ov.get('style')} must set auto_wrap=true and 0 < max_width_px <= {max_allowed_w}."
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


def _sample_peak_from_pyav_frame(aframe: Any) -> float:
    """Compute exact sample peak on raw/native channel layout without NumPy."""
    fmt = aframe.format.name
    peak = 0.0
    for plane in aframe.planes:
        mv = memoryview(plane)
        if fmt in ("flt", "fltp"):
            vals = mv.cast("f")
            for v in vals:
                av_v = abs(v)
                if math.isfinite(av_v) and av_v > peak:
                    peak = av_v
        elif fmt in ("dbl", "dblp"):
            vals = mv.cast("d")
            for v in vals:
                av_v = abs(v)
                if math.isfinite(av_v) and av_v > peak:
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
        self.web_rec_pairs = 0
        self.web_rec_dup_count = 0

        self.raw_freeze_cur = 0.0
        self.raw_freeze_max = 0.0
        self.active_freeze_cur = 0.0
        self.active_freeze_max = 0.0
        self.vfr_tol = max(0.004, 0.15 * self.nominal_dt)
        self.vfr_irregular_pairs = 0
        self.max_dt_dev_s = 0.0

    def push_frame(self, raw_t: float, luma_mean: float, mad4: float | None, mad8: float | None) -> None:
        if self.base_t is None:
            self.base_t = raw_t
        t_s = raw_t - self.base_t
        self.frame_times.append(t_s)

        if luma_mean < self.black_hard_thresh:
            self.black_hard.append(round(t_s, 3))
        elif luma_mean < self.black_warn_thresh:
            self.black_warn.append(round(t_s, 3))

        if self.prev_t is not None and mad4 is not None and mad8 is not None:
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
                # Include display interval of starting frozen frame so 36 identical 24fps frames = 1.5000s.
                self.raw_freeze_cur = (self.prev_dt + dt) if self.raw_freeze_cur == 0.0 else (self.raw_freeze_cur + dt)
                self.raw_freeze_max = max(self.raw_freeze_max, self.raw_freeze_cur)
            else:
                self.raw_freeze_cur = 0.0

            if not exempt:
                self.active_pairs += 1
                if is_dup:
                    self.active_dup_count += 1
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
        self.prev_t = t_s

    def summary(self) -> dict[str, Any]:
        frame_count = len(self.frame_times)
        duration_s = round((self.frame_times[-1] + self.prev_dt) if self.frame_times else 0.0, 4)
        vfr_ratio = (self.vfr_irregular_pairs / self.total_pairs) if self.total_pairs else 0.0
        vfr_detected = bool(
            self.total_pairs >= 4
            and (vfr_ratio > 0.10 or self.max_dt_dev_s > max(0.015, 0.35 * self.nominal_dt))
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

            acc.push_frame(t_s, luma_mean, mad4, mad8)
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
            last_i: float | None = None
            max_tp_lin: float | None = None
            next_pts = 0
            audio_first_pts_s: float | None = None
            audio_total_dur_s = 0.0

            def _pull_ebur_frames(*, update_i: bool = True) -> None:
                nonlocal last_i, max_tp_lin
                while True:
                    try:
                        out_f = asink.pull()  # type: ignore[union-attr]
                    except Exception:
                        break
                    md = out_f.metadata
                    if update_i and "lavfi.r128.I" in md:
                        try:
                            v = float(md["lavfi.r128.I"])
                            if math.isfinite(v):
                                last_i = v
                        except ValueError:
                            pass
                    if "lavfi.r128.true_peak" in md:
                        try:
                            tp_lin = float(md["lavfi.r128.true_peak"])
                            if math.isfinite(tp_lin) and tp_lin >= 0.0:
                                max_tp_lin = tp_lin if max_tp_lin is None else max(max_tp_lin, tp_lin)
                        except ValueError:
                            pass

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

                # Measure sample_peak on native channel layout BEFORE stereo downmix!
                if aframe.format.name in ("flt", "fltp", "dbl", "dblp", "s16", "s16p", "s32", "s32p"):
                    if np_mod is not None:
                        arr_nat = aframe.to_ndarray()
                        if arr_nat.size:
                            scale = 32768.0 if aframe.format.name.startswith("s16") else (
                                2147483648.0 if aframe.format.name.startswith("s32") else 1.0
                            )
                            sample_peak = max(
                                sample_peak,
                                float(np_mod.max(np_mod.abs(arr_nat.astype(np_mod.float64)))) / scale,
                            )
                    else:
                        sample_peak = max(sample_peak, _sample_peak_from_pyav_frame(aframe))
                else:
                    if native_peak_resampler is None:
                        native_peak_resampler = av.AudioResampler(
                            format="flt", layout=aframe.layout.name, rate=aframe.sample_rate
                        )
                    for nf in native_peak_resampler.resample(aframe):
                        if np_mod is not None:
                            arr_nat = nf.to_ndarray()
                            if arr_nat.size:
                                sample_peak = max(sample_peak, float(np_mod.max(np_mod.abs(arr_nat))))
                        else:
                            sample_peak = max(sample_peak, _sample_peak_from_pyav_frame(nf))

                for rframe in resampler.resample(aframe):
                    _push_ebur(rframe, update_i=True)

            # Flush resampler tail before locking integrated_lufs.
            try:
                for rframe in resampler.resample(None):
                    _push_ebur(rframe, update_i=True)
            except Exception:
                pass

            # Flush true-peak oversampled FIR tail with 100ms digital silence without altering integrated_lufs.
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

            true_peak_dbtp = round(20.0 * math.log10(max(max_tp_lin, 1e-12)), 3) if max_tp_lin is not None else None
            if true_peak_dbtp is not None and sample_peak > 0:
                sp_dbfs = round(20.0 * math.log10(sample_peak), 3)
                if true_peak_dbtp < sp_dbfs:
                    true_peak_dbtp = sp_dbfs

            if filter_error is not None:
                audio_info["measurement_status"] = f"ERROR: {filter_error}"
            elif last_i is None or (true_peak_dbtp is None and not (silent_pdp and sample_peak < 1e-6)):
                audio_info["measurement_status"] = "INCOMPLETE_AUDIO_METRICS"

            vid_dur = float(stats["duration_s"])
            if audio_first_pts_s is None and as_stream.start_time is not None and as_stream.time_base:
                audio_first_pts_s = float(as_stream.start_time) * float(as_stream.time_base)
            audio_start_s = round(audio_first_pts_s - v_base_t, 4) if audio_first_pts_s is not None else None
            audio_duration_s = round(audio_total_dur_s, 4)
            audio_coverage_ratio = round(audio_duration_s / vid_dur, 4) if vid_dur > 0 else None

            audio_info.update(
                {
                    "sample_peak": round(sample_peak, 6),
                    "integrated_lufs": round(last_i, 3) if last_i is not None else None,
                    "true_peak_dbtp": true_peak_dbtp,
                    "audio_start_s": audio_start_s,
                    "audio_duration_s": audio_duration_s,
                    "audio_coverage_ratio": audio_coverage_ratio,
                }
            )
    finally:
        container.close()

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

    # Extract per-frame PTS in decoded display order so non-monotonic or missing PTS are caught faithfully.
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
            acc.push_frame(t_s, luma_mean, mad4, mad8)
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
            [ffmpeg_bin, "-nostats", "-i", str(media_path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=60,
            check=False,
        )
        eb_summary = eb.stderr.split("Summary:")[-1] if "Summary:" in eb.stderr else eb.stderr
        m_i = re.search(r"Integrated loudness:\s*(?:\r?\n\s*)?I:\s*([+-]?\d+(?:\.\d+)?|-inf)\s*LUFS", eb_summary)
        m_tp = re.search(r"True peak:\s*(?:\r?\n\s*)?Peak:\s*([+-]?\d+(?:\.\d+)?|-inf)\s*dBFS", eb_summary)

        integrated_lufs = _safe_float(m_i.group(1)) if m_i else None
        true_peak_dbtp = _safe_float(m_tp.group(1)) if m_tp else None
        tp_is_neginf = bool(m_tp and m_tp.group(1) == "-inf")

        # Exact native-channel sample_peak via streamed f32le PCM (avoids coarse 0.1 dB volumedetect rounding).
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
                        av_v = abs(v)
                        if math.isfinite(av_v) and av_v > sample_peak:
                            sample_peak = av_v
        finally:
            if pcm_proc.stdout:
                pcm_proc.stdout.close()
            pcm_rc = pcm_proc.wait(timeout=60)
            t_perr.join(timeout=5)

        if eb.returncode != 0 or pcm_rc != 0:
            audio_info["measurement_status"] = f"ERROR: ffmpeg audio rc=({eb.returncode},{pcm_rc})"
        elif integrated_lufs is None or (true_peak_dbtp is None and not (silent_pdp and (tp_is_neginf or sample_peak < 1e-6))):
            audio_info["measurement_status"] = "INCOMPLETE_AUDIO_METRICS"

        if true_peak_dbtp is not None and sample_peak > 0:
            sp_dbfs = round(20.0 * math.log10(sample_peak), 3)
            if true_peak_dbtp < sp_dbfs:
                true_peak_dbtp = sp_dbfs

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
                "sample_peak": round(sample_peak, 6) if pcm_rc == 0 else None,
                "integrated_lufs": round(integrated_lufs, 3) if integrated_lufs is not None else None,
                "true_peak_dbtp": round(true_peak_dbtp, 3) if true_peak_dbtp is not None else None,
                "audio_start_s": audio_start_s,
                "audio_duration_s": audio_duration_s,
                "audio_coverage_ratio": audio_coverage_ratio,
            }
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
        hard_fails.append(f"Active freeze streak {active_freeze_max:.4f}s >= 1.5s hard limit (raw={raw_freeze_max:.4f}s)")
    elif active_freeze_max >= 0.6 - 1e-6:
        warnings.append(f"Active freeze streak {active_freeze_max:.4f}s >= 0.6s warning")

    web_rec_pairs = int(stats.get("web_rec_pairs", 0))
    web_rec_dup_ratio = float(stats.get("web_recording_dup_ratio", 0.0))
    if web_rec_pairs > 0 and web_rec_dup_ratio > 0.01:
        hard_fails.append(
            f"web_recording segment duplicate frame ratio {web_rec_dup_ratio:.2%} > 1% limit ({web_rec_pairs} pairs)."
        )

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
            if mstat != "OK" or sp is None or lufs is None:
                incomplete = True
                hard_fails.append(f"silent_pdp audio stream metrics unavailable ({mstat}).")
            elif sp >= 1e-6 or (lufs is not None and lufs > -70.0):
                hard_fails.append(
                    f"silent_pdp media contains non-silent audio stream (sample_peak={sp:.6f}, integrated_lufs={lufs:.2f} LUFS)."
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
            if mstat != "OK" or sp is None or tp is None or lufs is None:
                incomplete = True
                hard_fails.append(f"Required audio metrics unavailable ({mstat}).")
            else:
                if sp < 1e-6 or lufs <= -70.0:
                    hard_fails.append(
                        f"Audio track is pure digital silence (sample_peak={sp:.6f}, integrated_lufs={lufs:.2f} LUFS) for non-silent_pdp media."
                    )
                if sp >= 0.995:
                    hard_fails.append(f"Audio sample clipping detected (sample_peak={sp:.4f} >= 0.995).")
                if tp > -1.0:
                    hard_fails.append(f"Audio true peak {tp:.2f} dBTP exceeds -1.0 dBTP ceiling.")
                elif tp > -2.0:
                    warnings.append(f"Audio true peak {tp:.2f} dBTP exceeds -2.0 dBTP broadcast target.")
                if not (-20.0 <= lufs <= -12.0):
                    warnings.append(f"Integrated loudness {lufs:.2f} LUFS outside [-20.0, -12.0] LUFS warning window.")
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
            "web_recording_dup_ratio": web_rec_dup_ratio,
            "raw_max_freeze_s": raw_freeze_max,
            "active_max_freeze_s": active_freeze_max,
            "vfr_detected": bool(stats.get("vfr_detected", False)),
            "vfr_irregular_ratio": stats.get("vfr_irregular_ratio", 0.0),
            "max_dt_dev_ms": stats.get("max_dt_dev_ms", 0.0),
            "exempt_ranges_s": [list(r) for r in exempt_ranges],
        },
        "audio": audio_info,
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
    p_probe.add_argument("--backend", choices=sorted(VALID_BACKENDS), default="auto", help="Force media decode backend.")
    p_probe.add_argument("--json", action="store_true", help="Emit JSON output (always JSON).")
    p_probe.set_defaults(func=cmd_probe)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())
