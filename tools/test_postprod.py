#!/usr/bin/env python3
"""Zero-binary regression test suite for postprod_kit.py and hardened validate_skill.py.

Suite A (always runs, stdlib only):
  - Validates `postprod_kit.py env` output & complex-script fail-closed routing honesty.
  - Validates Schema 1.1 template + backwards-compatible Schema 1.0 assembly_spec.
  - Verifies both `validate_skill.py` and `postprod_kit.py plan` reject all 7 negative mutations.

Suite B (runs automatically when PyAV is installed; synthesizes temporary tiny media in memory/tempdir):
  - Native 24fps moving clip -> PASSES probe.
  - Naive 24->30fps duplicated moving clip -> FAILS active_dup_ratio > 10%.
  - 15s 30fps silent_pdp clip with 2.5s static end-card -> FAILS without exemption, PASSES with shared exemption while reporting raw_dup_ratio.
  - Clean -16 LUFS audio passes vs 0 dBFS clipped audio fails.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import math
import subprocess
import sys
sys.dont_write_bytecode = True
import tempfile
from fractions import Fraction
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
KIT_PATH = REPO_ROOT / "skill" / "ai-video-production" / "scripts" / "postprod_kit.py"
TEMPLATE_PATH = REPO_ROOT / "skill" / "ai-video-production" / "assets" / "templates" / "assembly_spec.template.json"

sys.path.insert(0, str(REPO_ROOT / "tools"))
sys.path.insert(0, str(KIT_PATH.parent))

import postprod_kit  # noqa: E402
import validate_skill  # noqa: E402


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def run_suite_a() -> None:
    print("[Suite A] Contract, frame planner, and negative-mutation tests...")

    # 1. env CLI JSON sanity
    env_proc = subprocess.run(
        [sys.executable, "-X", "utf8", str(KIT_PATH), "env", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    env_data = json.loads(env_proc.stdout)
    _assert("caption_routing" in env_data and "probe_backend" in env_data, "Missing env fields")
    _assert(env_data["caption_routing"]["apply_before_overlays"] is True, "apply_before_overlays must be True")

    # 2. Valid 1.1 template
    tmpl = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    plan_res = postprod_kit.analyze_assembly_spec(tmpl)
    _assert(plan_res["valid"] is True, f"Template failed plan: {plan_res['errors']}")
    _assert(plan_res["total_dur_s"] == 5.5, f"Expected 5.5s, got {plan_res['total_dur_s']}")
    _assert(plan_res["total_frames"] == 132, f"Expected 132 frames at 24fps, got {plan_res['total_frames']}")
    _assert(plan_res["timeline"][1]["src_consumed_s"] == 2.85, f"Expected src_consumed_s=2.85, got {plan_res['timeline'][1]}")

    errs, warns = [], []
    validate_skill._validate_assembly(tmpl, errs, warns)
    _assert(not errs, f"Template failed _validate_assembly: {errs}")

    # 3. Backwards-compatible legacy 1.0 spec
    legacy = copy.deepcopy(tmpl)
    legacy["schema_version"] = "1.0"
    legacy.pop("audio_mode", None)
    legacy.pop("static_exempt_ranges", None)
    legacy["output"]["fps"] = 30
    legacy["output"].pop("fps_policy", None)
    legacy["output"].pop("caption_renderer", None)
    for seg in legacy["segments"]:
        seg.pop("frame_interp", None)
    legacy["audio_mix"].pop("loudness_mode", None)
    legacy["audio_mix"].pop("target_lufs_i", None)
    legacy["audio_mix"]["target_rms_dbfs"] = -16.0
    leg_plan = postprod_kit.analyze_assembly_spec(legacy)
    _assert(leg_plan["valid"] is True, f"Legacy 1.0 spec failed plan: {leg_plan['errors']}")
    _assert(leg_plan["total_frames"] == 165, f"Expected 165 frames at 30fps, got {leg_plan['total_frames']}")

    # 4. Negative mutations (7 distinct bugs caught earlier)
    mutations: list[tuple[str, callable]] = [
        ("fps_zero", lambda d: d["output"].__setitem__("fps", 0)),
        ("overlay_t1_999", lambda d: d["overlays"][0].__setitem__("t1", 999.0)),
        ("true_peak_minus_1", lambda d: d["audio_mix"].__setitem__("true_peak_ceiling_dbtp", -1.0)),
        ("speed_085", lambda d: d["segments"][1].__setitem__("speed", 0.85)),
        ("boundary_conflict", lambda d: d["segments"][0].__setitem__("transition_out", "hard_cut_0f")),
        ("both_lufs_and_rms", lambda d: d["audio_mix"].__setitem__("target_rms_dbfs", -16.0)),
        ("exempt_out_of_bounds", lambda d: d.__setitem__("static_exempt_ranges", [{"t0": 4.0, "t1": 9.0}])),
    ]
    for name, mutator in mutations:
        bad = copy.deepcopy(tmpl)
        mutator(bad)
        p_bad = postprod_kit.analyze_assembly_spec(bad)
        _assert(p_bad["valid"] is False, f"postprod_kit.plan failed to catch mutation '{name}'")
        v_errs: list[str] = []
        validate_skill._validate_assembly(bad, v_errs, [], label=name)
        _assert(len(v_errs) > 0, f"validate_skill._validate_assembly failed to catch mutation '{name}'")

    # 5. silent_pdp skips true-peak requirement cleanly
    pdp = copy.deepcopy(tmpl)
    pdp["audio_mode"] = "silent_pdp"
    pdp["audio_mix"] = {"whisper_phantom_speech_checked": False}
    pdp["static_exempt_ranges"] = [{"t0": 3.0, "t1": 5.5}]
    pdp_plan = postprod_kit.analyze_assembly_spec(pdp)
    _assert(pdp_plan["valid"] is True, f"silent_pdp failed plan: {pdp_plan['errors']}")

    # 6. Storyboard market_context pre-execution check
    sb_path = REPO_ROOT / "skill" / "ai-video-production" / "assets" / "templates" / "storyboard.template.json"
    sb = json.loads(sb_path.read_text(encoding="utf-8"))
    sb_errs: list[str] = []
    validate_skill._validate_storyboard(sb, sb_errs)
    _assert(not sb_errs, f"storyboard.template.json failed _validate_storyboard: {sb_errs}")
    bad_sb = copy.deepcopy(sb)
    bad_sb["market_context"]["trend_check_status"] = "VERIFIED"
    bad_sb_errs: list[str] = []
    validate_skill._validate_storyboard(bad_sb, bad_sb_errs)
    _assert(len(bad_sb_errs) > 0, "Expected _validate_storyboard to reject non-PENDING trend_check_status")

    print(f"  PASS: Suite A ({len(mutations)} negative mutations + 1.0/1.1/silent_pdp/market_context verified).")


def _write_synth_mp4(
    out_path: Path,
    *,
    width: int,
    height: int,
    fps: int,
    total_frames: int,
    motion_mode: str,
    static_after_frame: int | None = None,
    audio_amp: float | None = None,
) -> None:
    import av  # type: ignore
    import numpy as np  # type: ignore

    container = av.open(str(out_path), mode="w")
    try:
        vs = container.add_stream("mpeg4", rate=fps)
        vs.width = width
        vs.height = height
        vs.pix_fmt = "yuv420p"

        astream = None
        if audio_amp is not None:
            astream = container.add_stream("aac", rate=48000, layout="stereo")

        for idx in range(total_frames):
            src_idx = idx
            if motion_mode == "dup_24_to_30":
                # 4 unique frames out of every 5 at 30fps (exact 20% duplicate cadence)
                src_idx = (idx // 5) * 4 + min(idx % 5, 3)
            if static_after_frame is not None and idx >= static_after_frame:
                src_idx = static_after_frame

            arr = np.full((height, width, 3), 24, dtype=np.uint8)
            x = (src_idx * 7) % max(1, width - 36)
            y = (src_idx * 5) % max(1, height - 36)
            arr[y : y + 32, x : x + 32, 0] = 230
            arr[y : y + 32, x : x + 32, 1] = 180
            arr[y : y + 32, x : x + 32, 2] = 60

            vf = av.VideoFrame.from_ndarray(arr, format="rgb24").reformat(format="yuv420p")
            vf.pts = idx
            vf.time_base = Fraction(1, fps)
            for pkt in vs.encode(vf):
                container.mux(pkt)

        for pkt in vs.encode():
            container.mux(pkt)

        if astream is not None and audio_amp is not None:
            dur_s = total_frames / fps
            total_samples = int(round(dur_s * 48000))
            chunk = 1024
            pts = 0
            for start in range(0, total_samples, chunk):
                n = min(chunk, total_samples - start)
                t = (np.arange(n, dtype=np.float32) + start) / 48000.0
                wave = (audio_amp * np.sin(2.0 * math.pi * 1000.0 * t)).astype(np.float32)
                if audio_amp >= 1.0:
                    wave = np.clip(wave * 1.35, -1.0, 1.0)
                stereo = np.stack([wave, wave], axis=0)
                af = av.AudioFrame.from_ndarray(stereo, format="fltp", layout="stereo")
                af.sample_rate = 48000
                af.pts = pts
                af.time_base = Fraction(1, 48000)
                pts += n
                for pkt in astream.encode(af):
                    container.mux(pkt)
            for pkt in astream.encode():
                container.mux(pkt)
    finally:
        container.close()


def run_suite_b() -> None:
    if importlib.util.find_spec("av") is None or importlib.util.find_spec("numpy") is None:
        print("[Suite B] SKIPPED (PyAV/NumPy not installed in this Python environment).")
        return

    print("[Suite B] Synthesizing zero-binary temporary media fixtures via PyAV...")
    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)

        # 1. Native 24fps moving clip with clean -16 LUFS-range audio -> PASS
        p_24 = td / "native_24.mp4"
        _write_synth_mp4(p_24, width=160, height=120, fps=24, total_frames=72, motion_mode="smooth", audio_amp=0.14)
        res_24 = json.loads(
            subprocess.run([sys.executable, "-X", "utf8", str(KIT_PATH), "probe", str(p_24), "--json"], capture_output=True, text=True).stdout
        )
        _assert(res_24["pass"] is True, f"Native 24fps should pass, got: {res_24}")
        _assert(res_24["video"]["active_dup_ratio"] < 0.02, f"Unexpected dup on native 24fps: {res_24['video']}")
        _assert(res_24["audio"]["integrated_lufs"] is not None, "Expected ebur128 integrated_lufs from PyAV probe")

        # 2. Naive 24->30fps duplicated cadence -> FAIL active_dup_ratio > 10%
        p_dup = td / "naive_24_to_30.mp4"
        _write_synth_mp4(p_dup, width=160, height=120, fps=30, total_frames=90, motion_mode="dup_24_to_30", audio_amp=0.14)
        proc_dup = subprocess.run([sys.executable, "-X", "utf8", str(KIT_PATH), "probe", str(p_dup), "--json"], capture_output=True, text=True)
        res_dup = json.loads(proc_dup.stdout)
        _assert(proc_dup.returncode == 1 and res_dup["pass"] is False, f"Naive 24->30 should hard-fail: {res_dup}")
        _assert(res_dup["video"]["active_dup_ratio"] >= 0.15, f"Expected dup >= 15%, got {res_dup['video']}")

        # 3. 15s 30fps silent_pdp 1:1 with 2.5s static end-card -> FAIL raw, PASS with exemption
        p_pdp = td / "silent_pdp_1x1.mp4"
        _write_synth_mp4(
            p_pdp,
            width=160,
            height=160,
            fps=30,
            total_frames=450,
            motion_mode="smooth",
            static_after_frame=375,
            audio_amp=None,
        )
        proc_raw = subprocess.run(
            [sys.executable, "-X", "utf8", str(KIT_PATH), "probe", str(p_pdp), "--silent-pdp", "--json"],
            capture_output=True,
            text=True,
        )
        res_raw = json.loads(proc_raw.stdout)
        _assert(proc_raw.returncode == 1 and res_raw["pass"] is False, f"Unexempt silent_pdp end-card should fail: {res_raw}")
        _assert(res_raw["video"]["raw_dup_ratio"] > 0.15, f"Expected raw_dup_ratio > 15%, got {res_raw['video']}")

        proc_ex = subprocess.run(
            [sys.executable, "-X", "utf8", str(KIT_PATH), "probe", str(p_pdp), "--silent-pdp", "--exempt", "12.5:15.0", "--json"],
            capture_output=True,
            text=True,
        )
        res_ex = json.loads(proc_ex.stdout)
        _assert(proc_ex.returncode == 0 and res_ex["pass"] is True, f"Exempt silent_pdp end-card should pass: {res_ex}")
        _assert(res_ex["video"]["active_dup_ratio"] == 0.0, f"Expected active_dup_ratio == 0.0, got {res_ex['video']}")
        _assert(res_ex["video"]["raw_dup_ratio"] > 0.15, f"raw_dup_ratio must still be reported: {res_ex['video']}")

        # 4. Hard-clipped 0 dBFS audio -> FAIL clipping
        p_clip = td / "clipped_audio.mp4"
        _write_synth_mp4(p_clip, width=160, height=120, fps=24, total_frames=48, motion_mode="smooth", audio_amp=1.0)
        proc_clip = subprocess.run(
            [sys.executable, "-X", "utf8", str(KIT_PATH), "probe", str(p_clip), "--json"],
            capture_output=True,
            text=True,
        )
        res_clip = json.loads(proc_clip.stdout)
        _assert(proc_clip.returncode == 1 and res_clip["pass"] is False, f"Clipped audio should hard-fail: {res_clip}")

    print("  PASS: Suite B (24fps pass, 24->30 dup fail, silent_pdp shared exemption, ebur128 & clipping fail).")


def main() -> int:
    run_suite_a()
    run_suite_b()
    print("\nALL POSTPROD REGRESSION TESTS PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())