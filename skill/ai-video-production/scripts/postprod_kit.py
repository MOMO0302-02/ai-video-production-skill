#!/usr/bin/env python3
"""Zero-required-dependency post-production environment probe, timeline planner, and media QA CLI.

Subcommands (std-lib only at import time; optional PyAV / FFmpeg / Pillow probed at runtime):
  env   - Detect available local media/typography capabilities and compute safe caption routing.
  plan  - Deterministically validate an assembly_spec.json (1.0 or 1.1) and compute frame boundaries.
  probe - Run Layer 1 objective video/audio QA probes with shared static-exemption math.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import platform
import re
import shutil
import subprocess
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

VALID_FPS = {24, 25, 30, 60}
VALID_AUDIO_MODES = {
    "vo_plus_bgm",
    "zero_vo_pure_asmr",
    "cinema_sfx_only",
    "bgm_plus_foley",
    "silent_pdp",
}
VALID_FRAME_INTERP = {"off", "rife_quarantine"}
VALID_FPS_POLICIES = {"match_master_cfr", "native_24_cfr", "live_action_30_cfr"}
VALID_CAPTION_RENDERERS = {"auto_probe", "pillow_rgba", "pillow_raqm", "libass", "chromium_png", "remotion", "manual_cue_only"}

TARGET_FILTERS = ("loudnorm", "ebur128", "ass", "subtitles", "drawtext", "overlay")


def _is_num(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool)


def _is_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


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


def collect_env() -> dict[str, Any]:
    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    node_bin = shutil.which("node")
    ffmpeg_filters = _probe_ffmpeg_filters(ffmpeg_bin)
    pyav = _probe_pyav()
    pillow = _probe_pillow()
    playwright_ok = _has_mod("playwright")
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
        complex_candidates.append("libass_verify_shaping")
    if playwright_ok:
        complex_candidates.append("chromium_png")

    if complex_candidates:
        complex_primary = complex_candidates[0]
        complex_status = "READY"
    elif node_bin:
        complex_candidates.append("remotion_if_configured")
        complex_primary = "remotion_if_configured"
        complex_status = "REQUIRES_REMOTION_PROJECT_OR_FAIL_CLOSED"
    else:
        complex_primary = "FAIL_CLOSED_MANUAL_CUE"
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


def _parse_version_tuple(ver: object) -> tuple[int, ...]:
    if not isinstance(ver, str):
        return (1, 0)
    parts: list[int] = []
    for p in ver.strip().split("."):
        if p.isdigit():
            parts.append(int(p))
        else:
            break
    return tuple(parts) if parts else (1, 0)


def analyze_assembly_spec(spec: object) -> dict[str, Any]:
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

    schema_ver = str(spec.get("schema_version", "1.0"))
    ver_tuple = _parse_version_tuple(schema_ver)

    audio_mode = spec.get("audio_mode")
    if ver_tuple >= (1, 1):
        if not isinstance(audio_mode, str) or audio_mode not in VALID_AUDIO_MODES:
            errors.append(
                f"schema_version {schema_ver} requires audio_mode in {sorted(VALID_AUDIO_MODES)}, got {audio_mode!r}."
            )
    elif audio_mode is not None:
        if not isinstance(audio_mode, str) or audio_mode not in VALID_AUDIO_MODES:
            errors.append(f"audio_mode must be in {sorted(VALID_AUDIO_MODES)}, got {audio_mode!r}.")

    out = spec.get("output")
    width = out.get("width") if isinstance(out, dict) else None
    height = out.get("height") if isinstance(out, dict) else None
    fps = out.get("fps") if isinstance(out, dict) else None
    if not _is_int(width) or width <= 0 or not _is_int(height) or height <= 0:
        errors.append("output.width and output.height must be positive integers.")
        width = 1080
    if not _is_int(fps) or fps not in VALID_FPS:
        errors.append(f"output.fps must be one of {sorted(VALID_FPS)}, got {fps!r}.")
        fps_calc = 24
    else:
        fps_calc = fps

    if isinstance(out, dict):
        fp = out.get("fps_policy")
        if fp is not None and fp not in VALID_FPS_POLICIES:
            errors.append(f"output.fps_policy must be in {sorted(VALID_FPS_POLICIES)}, got {fp!r}.")
        cr = out.get("caption_renderer")
        if cr is not None and cr not in VALID_CAPTION_RENDERERS:
            errors.append(f"output.caption_renderer must be in {sorted(VALID_CAPTION_RENDERERS)}, got {cr!r}.")

    optics = spec.get("optics_profile")
    if (
        not isinstance(optics, dict)
        or optics.get("apply_before_overlays") is not True
        or optics.get("disable_artificial_sharpen") is not True
    ):
        errors.append("optics_profile must set apply_before_overlays=true and disable_artificial_sharpen=true.")

    segs = spec.get("segments")
    total_dur_s = 0.0
    total_frames = 0
    if not isinstance(segs, list) or not segs:
        errors.append("segments must be a non-empty array.")
    else:
        for idx, seg in enumerate(segs):
            if not isinstance(seg, dict):
                errors.append(f"segments[{idx}] must be an object.")
                continue
            sid = str(seg.get("seg_id") or f"SEG_{idx+1:02d}")
            dur_s = seg.get("dur_s")
            speed = seg.get("speed")
            if not _is_num(dur_s) or dur_s <= 0:
                errors.append(f"segments[{idx}] ({sid}) dur_s must be > 0, got {dur_s!r}.")
                continue
            if not _is_num(speed) or not (0.90 <= float(speed) <= 1.10):
                errors.append(f"segments[{idx}] ({sid}) speed must be within [0.90, 1.10], got {speed!r}.")
            fi = seg.get("frame_interp")
            if fi is not None and fi not in VALID_FRAME_INTERP:
                errors.append(f"segments[{idx}] ({sid}) frame_interp must be in {sorted(VALID_FRAME_INTERP)}, got {fi!r}.")
            if seg.get("transition_out") is not None and ver_tuple >= (1, 1):
                warnings.append(
                    f"segments[{idx}] ({sid}) sets transition_out; schema 1.1 prefers single-sided transition_in on the following segment."
                )

            out_t0 = round(total_dur_s, 6)
            out_t1 = round(total_dur_s + float(dur_s), 6)
            f0 = round(out_t0 * fps_calc)
            f1 = round(out_t1 * fps_calc)
            f_cnt = f1 - f0
            if f_cnt <= 0:
                errors.append(f"segments[{idx}] ({sid}) maps to non-positive frame count ({f_cnt}) at {fps_calc}fps.")
            spd_val = float(speed) if _is_num(speed) else 1.0
            timeline.append(
                {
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
            )
            total_dur_s += float(dur_s)
            total_frames = f1

            if idx + 1 < len(segs) and isinstance(segs[idx + 1], dict):
                t_out = seg.get("transition_out")
                t_in = segs[idx + 1].get("transition_in")
                if t_out is not None and t_in is not None and str(t_out) != str(t_in):
                    errors.append(
                        f"Boundary conflict between {sid}.transition_out ({t_out!r}) and "
                        f"{segs[idx+1].get('seg_id', f'SEG_{idx+2:02d}')}.transition_in ({t_in!r})."
                    )

    total_dur_s = round(total_dur_s, 6)

    exempts = spec.get("static_exempt_ranges")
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

    max_allowed_w = round(width * 0.88)
    overlays = spec.get("overlays", [])
    if not isinstance(overlays, list):
        errors.append("overlays must be a list.")
    else:
        for ov in overlays:
            if not isinstance(ov, dict):
                continue
            oid = str(ov.get("id") or "unknown")
            t0, t1 = ov.get("t0"), ov.get("t1")
            if not _is_num(t0) or not _is_num(t1) or float(t0) < 0 or float(t1) <= float(t0):
                errors.append(f"overlay '{oid}' must have 0 <= t0 < t1, got {t0!r}..{t1!r}.")
            elif total_dur_s > 0 and float(t1) > total_dur_s + 1e-6:
                errors.append(f"overlay '{oid}' t1 ({t1}) exceeds total timeline duration ({total_dur_s}s).")
            if ov.get("style") == "bold_callout_badge":
                if ov.get("auto_wrap") is not True or not _is_num(ov.get("max_width_px")) or ov["max_width_px"] > max_allowed_w:
                    errors.append(
                        f"overlay '{oid}' bold_callout_badge must set auto_wrap=true and max_width_px<={max_allowed_w}."
                    )

    am = spec.get("audio_mix")
    if not isinstance(am, dict):
        errors.append("audio_mix must be an object.")
    else:
        if am.get("whisper_phantom_speech_checked") is not False:
            errors.append("audio_mix.whisper_phantom_speech_checked must strictly be boolean false pre-execution.")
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

    return {
        "valid": len(errors) == 0,
        "schema_version": schema_ver,
        "audio_mode": audio_mode,
        "errors": errors,
        "warnings": warnings,
        "total_dur_s": total_dur_s,
        "total_frames": total_frames,
        "fps": fps if _is_int(fps) else None,
        "timeline": timeline,
    }


def _parse_exempt_arg(val: str) -> tuple[float, float]:
    if ":" not in val:
        raise ValueError(f"Expected t0:t1 for --exempt, got {val!r}")
    a, b = val.split(":", 1)
    t0, t1 = float(a), float(b)
    if t1 <= t0:
        raise ValueError(f"Exempt range must satisfy t1 > t0, got {val!r}")
    return (t0, t1)


def _is_exempt_time(t_mid: float, exempt_ranges: list[tuple[float, float]]) -> bool:
    for t0, t1 in exempt_ranges:
        if t0 - 1e-6 <= t_mid <= t1 + 1e-6:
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


def _probe_with_pyav(
    media_path: Path,
    exempt_ranges: list[tuple[float, float]],
    silent_pdp: bool,
    screen_recording: bool,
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
            }

        vs = vstreams[0]
        width = int(vs.width or 0)
        height = int(vs.height or 0)
        rate = vs.average_rate or vs.guessed_rate or Fraction(24, 1)
        fps = float(rate) if rate else 24.0
        pix_fmt = str(vs.pix_fmt or "")
        time_base = float(vs.time_base) if vs.time_base else (1.0 / fps)

        w4, h4 = max(16, width // 4), max(16, height // 4)
        w8, h8 = max(8, width // 8), max(8, height // 8)

        prev_4: Any = None
        prev_8: Any = None
        prev_t: float | None = None
        frame_times: list[float] = []
        black_hard: list[float] = []
        black_warn: list[float] = []

        raw_dup_count = 0
        active_dup_count = 0
        total_pairs = 0
        active_pairs = 0

        raw_freeze_cur = 0.0
        raw_freeze_max = 0.0
        active_freeze_cur = 0.0
        active_freeze_max = 0.0

        for idx, frame in enumerate(container.decode(video=0)):
            if frame.pts is not None:
                t_s = float(frame.pts) * time_base
            else:
                t_s = idx / fps
            frame_times.append(t_s)

            f4 = frame.reformat(width=w4, height=h4, format="gray", interpolation="AREA")
            f8 = frame.reformat(width=w8, height=h8, format="gray", interpolation="AREA")

            if np_mod is not None:
                arr4 = f4.to_ndarray().astype(np_mod.int16)
                arr8 = f8.to_ndarray().astype(np_mod.int16)
                luma_mean = float(arr4.mean())
                if prev_4 is not None and prev_t is not None:
                    mad4 = float(np_mod.abs(arr4 - prev_4).mean())
                    mad8 = float(np_mod.abs(arr8 - prev_8).mean())
            else:
                p4 = f4.planes[0]
                b4 = bytes(p4) if p4.line_size == w4 else b"".join(bytes(p4)[r * p4.line_size : r * p4.line_size + w4] for r in range(h4))
                p8 = f8.planes[0]
                b8 = bytes(p8) if p8.line_size == w8 else b"".join(bytes(p8)[r * p8.line_size : r * p8.line_size + w8] for r in range(h8))
                arr4, arr8 = b4, b8
                luma_mean = _mean_gray_py(b4)
                if prev_4 is not None and prev_t is not None:
                    mad4 = _mad_gray_py(b4, prev_4)
                    mad8 = _mad_gray_py(b8, prev_8)

            if luma_mean < 5.0:
                black_hard.append(round(t_s, 3))
            elif luma_mean < 8.0:
                black_warn.append(round(t_s, 3))

            if prev_4 is not None and prev_t is not None:
                dt = max(1e-4, t_s - prev_t)
                t_mid = 0.5 * (t_s + prev_t)
                exempt = _is_exempt_time(t_mid, exempt_ranges)

                total_pairs += 1
                is_dup = mad8 < 0.25
                is_freeze = mad4 < 0.35

                if is_dup:
                    raw_dup_count += 1
                if is_freeze:
                    raw_freeze_cur += dt
                    raw_freeze_max = max(raw_freeze_max, raw_freeze_cur)
                else:
                    raw_freeze_cur = 0.0

                if not exempt:
                    active_pairs += 1
                    if is_dup:
                        active_dup_count += 1
                    if is_freeze:
                        active_freeze_cur += dt
                        active_freeze_max = max(active_freeze_max, active_freeze_cur)
                    else:
                        active_freeze_cur = 0.0
                else:
                    active_freeze_cur = 0.0

            prev_4 = arr4
            prev_8 = arr8
            prev_t = t_s

        frame_count = len(frame_times)
        duration_s = round((frame_times[-1] + (1.0 / fps)) if frame_times else 0.0, 4)
        raw_dup_ratio = round((raw_dup_count / total_pairs) if total_pairs else 0.0, 6)
        active_dup_ratio = round((active_dup_count / active_pairs) if active_pairs else 0.0, 6)
        raw_freeze_max = round(raw_freeze_max, 4)
        active_freeze_max = round(active_freeze_max, 4)

        has_audio = len(astreams) > 0
        audio_info: dict[str, Any] = {"has_audio": has_audio, "skipped_by_silent_pdp": silent_pdp}

        if has_audio and not silent_pdp:
            container.seek(0)
            as_stream = container.streams.audio[0]
            resampler = av.AudioResampler(format="flt", layout="stereo", rate=48000)

            graph = None
            abuf = None
            asink = None
            try:
                graph = av.filter.Graph()
                abuf = graph.add_abuffer(format="flt", sample_rate=48000, layout="stereo", time_base=Fraction(1, 48000))
                ebur = graph.add("ebur128", "metadata=1:peak=true")
                asink = graph.add("abuffersink")
                abuf.link_to(ebur)
                ebur.link_to(asink)
                graph.configure()
            except Exception:
                graph = None

            sample_peak = 0.0
            last_i: float | None = None
            max_tp_lin: float | None = None
            next_pts = 0

            def _pull_ebur_frames() -> None:
                nonlocal last_i, max_tp_lin
                while True:
                    try:
                        out_f = asink.pull()  # type: ignore[union-attr]
                    except Exception:
                        break
                    md = out_f.metadata
                    if "lavfi.r128.I" in md:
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

            for aframe in container.decode(as_stream):
                for rframe in resampler.resample(aframe):
                    if np_mod is not None:
                        arr = rframe.to_ndarray()
                        if arr.size:
                            sample_peak = max(sample_peak, float(np_mod.max(np_mod.abs(arr))))
                    if graph is not None and abuf is not None and asink is not None:
                        rframe.pts = next_pts
                        rframe.time_base = Fraction(1, 48000)
                        next_pts += rframe.samples
                        abuf.push(rframe)
                        _pull_ebur_frames()

            if graph is not None and abuf is not None and asink is not None:
                try:
                    abuf.push(None)
                    _pull_ebur_frames()
                except Exception:
                    pass

            true_peak_dbtp = round(20.0 * math.log10(max(max_tp_lin, 1e-12)), 3) if max_tp_lin is not None else None
            audio_info.update(
                {
                    "sample_peak": round(sample_peak, 6),
                    "integrated_lufs": round(last_i, 3) if last_i is not None else None,
                    "true_peak_dbtp": true_peak_dbtp,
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
        frame_count=frame_count,
        duration_s=duration_s,
        black_hard=black_hard,
        black_warn=black_warn,
        raw_dup_ratio=raw_dup_ratio,
        active_dup_ratio=active_dup_ratio,
        raw_freeze_max=raw_freeze_max,
        active_freeze_max=active_freeze_max,
        exempt_ranges=exempt_ranges,
        audio_info=audio_info,
        silent_pdp=silent_pdp,
        screen_recording=screen_recording,
    )


def _probe_with_ffmpeg_cli(
    media_path: Path,
    ffmpeg_bin: str,
    ffprobe_bin: str,
    exempt_ranges: list[tuple[float, float]],
    silent_pdp: bool,
    screen_recording: bool,
) -> dict[str, Any]:
    fp_res = subprocess.run(
        [ffprobe_bin, "-v", "quiet", "-print_format", "json", "-show_format", "-show_streams", str(media_path)],
        capture_output=True,
        text=True,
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
        }

    vs = vstreams[0]
    width = int(vs.get("width", 0))
    height = int(vs.get("height", 0))
    pix_fmt = str(vs.get("pix_fmt", ""))
    rate_str = str(vs.get("avg_frame_rate") or vs.get("r_frame_rate") or "24/1")
    fps = float(Fraction(rate_str)) if "/" in rate_str else float(rate_str)
    duration_s = float(meta.get("format", {}).get("duration") or vs.get("duration") or 0.0)

    w4, h4 = max(16, width // 4), max(16, height // 4)
    w8, h8 = max(8, width // 8), max(8, height // 8)

    raw4 = subprocess.run(
        [ffmpeg_bin, "-v", "error", "-i", str(media_path), "-vf", f"scale={w4}:{h4}:flags=area,format=gray", "-f", "rawvideo", "-"],
        capture_output=True,
        timeout=60,
        check=True,
    ).stdout
    raw8 = subprocess.run(
        [ffmpeg_bin, "-v", "error", "-i", str(media_path), "-vf", f"scale={w8}:{h8}:flags=area,format=gray", "-f", "rawvideo", "-"],
        capture_output=True,
        timeout=60,
        check=True,
    ).stdout

    sz4 = w4 * h4
    sz8 = w8 * h8
    n_frames = min(len(raw4) // sz4, len(raw8) // sz8)
    dt = 1.0 / fps if fps > 0 else 1.0 / 24.0

    black_hard: list[float] = []
    black_warn: list[float] = []
    raw_dup_count = 0
    active_dup_count = 0
    total_pairs = 0
    active_pairs = 0
    raw_freeze_cur = 0.0
    raw_freeze_max = 0.0
    active_freeze_cur = 0.0
    active_freeze_max = 0.0

    prev4: bytes | None = None
    prev8: bytes | None = None
    for idx in range(n_frames):
        t_s = idx * dt
        b4 = raw4[idx * sz4 : (idx + 1) * sz4]
        b8 = raw8[idx * sz8 : (idx + 1) * sz8]
        luma_mean = _mean_gray_py(b4)
        if luma_mean < 5.0:
            black_hard.append(round(t_s, 3))
        elif luma_mean < 8.0:
            black_warn.append(round(t_s, 3))

        if prev4 is not None and prev8 is not None:
            t_mid = (idx - 0.5) * dt
            exempt = _is_exempt_time(t_mid, exempt_ranges)
            mad4 = _mad_gray_py(b4, prev4)
            mad8 = _mad_gray_py(b8, prev8)
            total_pairs += 1
            is_dup = mad8 < 0.25
            is_freeze = mad4 < 0.35
            if is_dup:
                raw_dup_count += 1
            if is_freeze:
                raw_freeze_cur += dt
                raw_freeze_max = max(raw_freeze_max, raw_freeze_cur)
            else:
                raw_freeze_cur = 0.0

            if not exempt:
                active_pairs += 1
                if is_dup:
                    active_dup_count += 1
                if is_freeze:
                    active_freeze_cur += dt
                    active_freeze_max = max(active_freeze_max, active_freeze_cur)
                else:
                    active_freeze_cur = 0.0
            else:
                active_freeze_cur = 0.0
        prev4, prev8 = b4, b8

    has_audio = len(astreams) > 0
    audio_info: dict[str, Any] = {"has_audio": has_audio, "skipped_by_silent_pdp": silent_pdp}
    if has_audio and not silent_pdp:
        eb = subprocess.run(
            [ffmpeg_bin, "-nostats", "-i", str(media_path), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        m_i = re.findall(r"I:\s*(-?\d+(?:\.\d+)?)\s*LUFS", eb.stderr)
        m_tp = re.findall(r"Peak:\s*(-?\d+(?:\.\d+)?)\s*dBFS", eb.stderr)
        vd = subprocess.run(
            [ffmpeg_bin, "-nostats", "-i", str(media_path), "-vn", "-af", "volumedetect", "-f", "null", "-"],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        m_maxv = re.search(r"max_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", vd.stderr)
        sample_peak = round(10 ** (float(m_maxv.group(1)) / 20.0), 6) if m_maxv else None
        audio_info.update(
            {
                "sample_peak": sample_peak,
                "integrated_lufs": float(m_i[-1]) if m_i else None,
                "true_peak_dbtp": float(m_tp[-1]) if m_tp else None,
            }
        )

    return _evaluate_probe_metrics(
        backend="ffmpeg_cli",
        width=width,
        height=height,
        fps=round(fps, 3),
        pix_fmt=pix_fmt,
        frame_count=n_frames,
        duration_s=round(duration_s or (n_frames * dt), 4),
        black_hard=black_hard,
        black_warn=black_warn,
        raw_dup_ratio=round((raw_dup_count / total_pairs) if total_pairs else 0.0, 6),
        active_dup_ratio=round((active_dup_count / active_pairs) if active_pairs else 0.0, 6),
        raw_freeze_max=round(raw_freeze_max, 4),
        active_freeze_max=round(active_freeze_max, 4),
        exempt_ranges=exempt_ranges,
        audio_info=audio_info,
        silent_pdp=silent_pdp,
        screen_recording=screen_recording,
    )


def _evaluate_probe_metrics(
    *,
    backend: str,
    width: int,
    height: int,
    fps: float,
    pix_fmt: str,
    frame_count: int,
    duration_s: float,
    black_hard: list[float],
    black_warn: list[float],
    raw_dup_ratio: float,
    active_dup_ratio: float,
    raw_freeze_max: float,
    active_freeze_max: float,
    exempt_ranges: list[tuple[float, float]],
    audio_info: dict[str, Any],
    silent_pdp: bool,
    screen_recording: bool,
) -> dict[str, Any]:
    hard_fails: list[str] = []
    warnings: list[str] = []

    if black_hard:
        hard_fails.append(f"Black frames (mean < 5.0) at {black_hard[:10]}s")
    elif black_warn:
        warnings.append(f"Near-black frames (mean < 8.0) at {black_warn[:10]}s")

    if active_freeze_max >= 1.5:
        hard_fails.append(f"Active freeze streak {active_freeze_max:.2f}s >= 1.5s hard limit (raw={raw_freeze_max:.2f}s)")
    elif active_freeze_max >= 0.6:
        warnings.append(f"Active freeze streak {active_freeze_max:.2f}s >= 0.6s warning")

    dup_hard_limit = 0.01 if screen_recording else 0.10
    if active_dup_ratio > dup_hard_limit:
        hard_fails.append(
            f"Active duplicate frame ratio {active_dup_ratio:.2%} > {dup_hard_limit:.0%} limit (raw={raw_dup_ratio:.2%})"
        )
    elif not screen_recording and active_dup_ratio > 0.05:
        warnings.append(f"Active duplicate frame ratio {active_dup_ratio:.2%} > 5% warning (raw={raw_dup_ratio:.2%})")

    if silent_pdp:
        if audio_info.get("has_audio"):
            warnings.append("silent_pdp mode enabled, audio loudness checks skipped (audio stream still present).")
    else:
        if not audio_info.get("has_audio"):
            hard_fails.append("Audio stream missing for non-silent_pdp media.")
        else:
            sp = audio_info.get("sample_peak")
            tp = audio_info.get("true_peak_dbtp")
            lufs = audio_info.get("integrated_lufs")
            if sp is not None and sp >= 0.995:
                hard_fails.append(f"Audio sample clipping detected (sample_peak={sp:.4f} >= 0.995).")
            if tp is not None:
                if tp > -1.0:
                    hard_fails.append(f"Audio true peak {tp:.2f} dBTP exceeds -1.0 dBTP ceiling.")
                elif tp > -2.0:
                    warnings.append(f"Audio true peak {tp:.2f} dBTP exceeds -2.0 dBTP broadcast target.")
            if lufs is not None and not (-20.0 <= lufs <= -12.0):
                warnings.append(f"Integrated loudness {lufs:.2f} LUFS outside [-20.0, -12.0] LUFS window.")

    passed = len(hard_fails) == 0
    return {
        "status": "PASS" if passed else "FAIL",
        "backend": backend,
        "pass": passed,
        "video": {
            "width": width,
            "height": height,
            "fps": fps,
            "pix_fmt": pix_fmt,
            "frame_count": frame_count,
            "duration_s": duration_s,
            "black_frames_hard_s": black_hard,
            "black_frames_warn_s": black_warn,
            "raw_dup_ratio": raw_dup_ratio,
            "active_dup_ratio": active_dup_ratio,
            "raw_max_freeze_s": raw_freeze_max,
            "active_max_freeze_s": active_freeze_max,
            "exempt_ranges_s": [list(r) for r in exempt_ranges],
        },
        "audio": audio_info,
        "hard_fails": hard_fails,
        "warnings": warnings,
    }


def cmd_env(_args: argparse.Namespace) -> int:
    print(json.dumps(collect_env(), ensure_ascii=False, indent=2))
    return 0


def cmd_plan(args: argparse.Namespace) -> int:
    spec_path = Path(args.spec)
    if not spec_path.exists():
        print(json.dumps({"valid": False, "errors": [f"File not found: {spec_path}"]}, ensure_ascii=False, indent=2))
        return 1
    try:
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        print(json.dumps({"valid": False, "errors": [f"Invalid JSON: {exc}"]}, ensure_ascii=False, indent=2))
        return 1
    res = analyze_assembly_spec(spec)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0 if res["valid"] else 1


def cmd_probe(args: argparse.Namespace) -> int:
    media_path = Path(args.media)
    if not media_path.exists():
        print(json.dumps({"status": "FAIL", "pass": False, "hard_fails": [f"Media not found: {media_path}"]}, ensure_ascii=False, indent=2))
        return 1

    exempt_ranges: list[tuple[float, float]] = []
    silent_pdp = bool(args.silent_pdp)

    if args.spec:
        spec_path = Path(args.spec)
        if not spec_path.exists():
            print(json.dumps({"status": "FAIL", "pass": False, "hard_fails": [f"Spec not found: {spec_path}"]}, ensure_ascii=False, indent=2))
            return 1
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        if spec.get("audio_mode") == "silent_pdp":
            silent_pdp = True
        for ex in spec.get("static_exempt_ranges", []) or []:
            if isinstance(ex, dict) and _is_num(ex.get("t0")) and _is_num(ex.get("t1")) and float(ex["t1"]) > float(ex["t0"]):
                exempt_ranges.append((float(ex["t0"]), float(ex["t1"])))

    for raw_ex in args.exempt or []:
        exempt_ranges.append(_parse_exempt_arg(raw_ex))

    if _has_mod("av"):
        res = _probe_with_pyav(media_path, exempt_ranges, silent_pdp, bool(args.screen_recording))
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["pass"] else 1

    ffmpeg_bin = shutil.which("ffmpeg")
    ffprobe_bin = shutil.which("ffprobe")
    if ffmpeg_bin and ffprobe_bin:
        res = _probe_with_ffmpeg_cli(media_path, ffmpeg_bin, ffprobe_bin, exempt_ranges, silent_pdp, bool(args.screen_recording))
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["pass"] else 1

    print(
        json.dumps(
            {
                "status": "SKIPPED_NO_MEDIA_BACKEND",
                "pass": None,
                "reason": "Neither PyAV nor ffmpeg+ffprobe was found in the current Python/OS environment.",
            },
            ensure_ascii=False,
            indent=2,
        )
    )
    return 2


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Deterministic post-production capability probe, timeline planner, and media QA CLI.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_env = sub.add_parser("env", help="Probe local FFmpeg, PyAV, Pillow/raqm, Playwright, and caption routing capabilities.")
    p_env.add_argument("--json", action="store_true", help="Emit JSON output (always JSON).")
    p_env.set_defaults(func=cmd_env)

    p_plan = sub.add_parser("plan", help="Validate assembly_spec.json and compute deterministic frame boundaries.")
    p_plan.add_argument("spec", help="Path to assembly_spec.json.")
    p_plan.add_argument("--json", action="store_true", help="Emit JSON output (always JSON).")
    p_plan.set_defaults(func=cmd_plan)

    p_probe = sub.add_parser("probe", help="Run Layer 1 video/audio QA probes on a media file.")
    p_probe.add_argument("media", help="Path to MP4/MOV/MKV media file.")
    p_probe.add_argument("--spec", default=None, help="Optional assembly_spec.json to load audio_mode and static_exempt_ranges.")
    p_probe.add_argument("--exempt", action="append", default=[], help="Exempt static interval t0:t1 in seconds (repeatable).")
    p_probe.add_argument("--silent-pdp", action="store_true", help="Skip audio loudness checks for silent PDP clips.")
    p_probe.add_argument("--screen-recording", action="store_true", help="Use stricter 1% duplicate-frame threshold for real UI recordings.")
    p_probe.add_argument("--json", action="store_true", help="Emit JSON output (always JSON).")
    p_probe.set_defaults(func=cmd_probe)

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return int(args.func(args))


if __name__ == "__main__":
    sys.exit(main())