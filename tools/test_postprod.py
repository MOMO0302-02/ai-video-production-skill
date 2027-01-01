#!/usr/bin/env python3
"""Zero-binary regression test suite for postprod_kit.py, validate_skill.py, and build_release.py.

Suite A (always runs, stdlib only):
  - Validates `postprod_kit.py env` output & valid VALID_CAPTION_RENDERERS tokens.
  - Validates Schema 1.1 template + backwards-compatible Schema 1.0 + ai_clip 0.95x speed math.
  - Verifies strict JSON, frame/exemption/overlay/script guards in both `plan` and `validate_skill`.
  - Verifies storyboard/provider_config/porcelain boundaries & matched-template cross-consistency.
  - Verifies deterministic byte-identical compressed ZIP archive generation in tempdir.

Suite B (runs automatically when PyAV + NumPy are installed; fails under --strict if missing):
  - Native 24fps moving clip with broadband audio -> PASSES probe & reports honest coverage.
  - Naive 24->30fps duplicated moving clip -> FAILS active_dup_ratio > 10%.
  - 15s 30fps silent_pdp clip with 2.5s hard-cut static end-card -> FAILS raw, PASSES with shared exemption.
  - Hard-clipped stereo AND mono audio -> FAILS clipping (proves pre-resample peak detection).
  - No-NumPy fallback sample-peak detection -> detects clipped audio identically.
  - 35-frame (1.4583s WARN) vs 36-frame (1.5000s FAIL) @24fps freeze boundary precision.
  - Pure digital-zero silent audio for non-silent_pdp -> FAILS.
  - 100% exempt timeline -> FAILS INSUFFICIENT_ACTIVE_FRAMES.
  - Non-zero initial PTS normalization + 0/1-frame crash safety + --black-profile strict.
"""

from __future__ import annotations

import argparse
import copy
import importlib.util
import io
import json
import math
import os
import shutil
import struct
import subprocess
import sys
sys.dont_write_bytecode = True
import tempfile
import zipfile
from fractions import Fraction
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parent.parent
KIT_PATH = REPO_ROOT / "skill" / "ai-video-production" / "scripts" / "postprod_kit.py"
TEMPLATE_DIR = REPO_ROOT / "skill" / "ai-video-production" / "assets" / "templates"
TEMPLATE_PATH = TEMPLATE_DIR / "assembly_spec.template.json"
STORYBOARD_PATH = TEMPLATE_DIR / "storyboard.template.json"
PROVIDER_PATH = TEMPLATE_DIR / "provider_config.template.json"
HERO_PATH = TEMPLATE_DIR / "hero_refs.template.json"

sys.path.insert(0, str(REPO_ROOT / "tools"))
sys.path.insert(0, str(KIT_PATH.parent))

import build_release  # noqa: E402
import postprod_kit  # noqa: E402
import validate_skill  # noqa: E402


def _assert(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


def _check(passed_counter: list[int], cond: bool, msg: str) -> None:
    _assert(cond, msg)
    passed_counter[0] += 1


def run_suite_a(counters: dict[str, int]) -> None:
    print("[Suite A] Contract, frame planner, negative-mutation, and deterministic build tests...")
    p_cnt = [0]

    # 1. env CLI JSON sanity & valid renderer vocabulary
    env_proc = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "env", "--json"],
        capture_output=True,
        text=True,
        check=True,
    )
    env_data = json.loads(env_proc.stdout)
    _check(p_cnt, "caption_routing" in env_data and "probe_backend" in env_data, "Missing env fields")
    _check(p_cnt, env_data["caption_routing"]["apply_before_overlays"] is True, "apply_before_overlays must be True")
    crt = env_data["caption_routing"]["complex_rtl_thai"]
    _check(
        p_cnt,
        crt["primary"] in postprod_kit.VALID_CAPTION_RENDERERS,
        f"Invalid complex_rtl_thai.primary token: {crt['primary']!r}",
    )
    _check(
        p_cnt,
        all(x in postprod_kit.VALID_CAPTION_RENDERERS for x in crt["available_chain"]),
        f"Invalid token in available_chain: {crt['available_chain']!r}",
    )

    # 1b. probe --help exits cleanly without Python 3.13 argparse %-format crash
    help_proc = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", "--help"],
        capture_output=True,
        text=True,
        check=False,
    )
    _check(
        p_cnt,
        help_proc.returncode == 0 and "1%" in help_proc.stdout,
        f"probe --help failed (rc={help_proc.returncode}): {help_proc.stderr}",
    )

    # 2. Strict JSON loader rejects duplicate keys and NaN
    for bad_json in ('{"a": 1, "a": 2}', '{"x": NaN}'):
        threw = False
        try:
            postprod_kit.load_json_strict(bad_json)
        except ValueError:
            threw = True
        _check(p_cnt, threw, f"load_json_strict failed to reject {bad_json}")

    # 3. Valid 1.1 template & ai_clip 0.95x consumption check
    tmpl = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    plan_res = postprod_kit.analyze_assembly_spec(tmpl)
    _check(p_cnt, plan_res["valid"] is True, f"Template failed plan: {plan_res['errors']}")
    _check(p_cnt, plan_res["total_dur_s"] == 5.5, f"Expected 5.5s, got {plan_res['total_dur_s']}")
    _check(p_cnt, plan_res["total_frames"] == 132, f"Expected 132 frames at 24fps, got {plan_res['total_frames']}")
    _check(
        p_cnt,
        plan_res["timeline"][1]["src_consumed_s"] == 3.0,
        f"Expected web_recording SEG_02 src_consumed_s=3.0, got {plan_res['timeline'][1]}",
    )

    ai_spd = copy.deepcopy(tmpl)
    ai_spd["segments"][1] = {
        "seg_id": "SEG_02_AI",
        "source_type": "ai_clip",
        "path": "production/V01/clips/V02.mp4",
        "in_s": 0.0,
        "dur_s": 3.0,
        "speed": 0.95,
        "keep_audio": False,
        "frame_interp": "off",
        "transition_in": "hard_cut_0f",
    }
    ai_plan = postprod_kit.analyze_assembly_spec(ai_spd)
    _check(p_cnt, ai_plan["valid"] is True and ai_plan["timeline"][1]["src_consumed_s"] == 2.85, f"AI 0.95x mismatch: {ai_plan}")

    errs: list[str] = []
    warns: list[str] = []
    validate_skill._validate_assembly(tmpl, errs, warns)
    _check(p_cnt, not errs, f"Template failed _validate_assembly: {errs}")

    # 4. Backwards-compatible legacy 1.0 spec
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
    _check(p_cnt, leg_plan["valid"] is True, f"Legacy 1.0 spec failed plan: {leg_plan['errors']}")
    _check(p_cnt, leg_plan["total_frames"] == 165, f"Expected 165 frames at 30fps, got {leg_plan['total_frames']}")

    # 5. Assembly negative mutations (18 distinct failure modes)
    mutations: list[tuple[str, callable]] = [
        ("fps_zero", lambda d: d["output"].__setitem__("fps", 0)),
        ("overlay_t1_999", lambda d: d["overlays"][0].__setitem__("t1", 999.0)),
        ("true_peak_minus_1", lambda d: d["audio_mix"].__setitem__("true_peak_ceiling_dbtp", -1.0)),
        ("speed_085", lambda d: d["segments"][1].__setitem__("speed", 0.85)),
        ("boundary_conflict", lambda d: d["segments"][0].__setitem__("transition_out", "hard_cut_0f")),
        ("both_lufs_and_rms", lambda d: d["audio_mix"].__setitem__("target_rms_dbfs", -16.0)),
        ("exempt_out_of_bounds", lambda d: d.__setitem__("static_exempt_ranges", [{"t0": 4.0, "t1": 9.0}])),
        ("fps_policy_list_unhashable", lambda d: d["output"].__setitem__("fps_policy", [])),
        ("native_24_with_fps_30", lambda d: (d["output"].__setitem__("fps_policy", "native_24_cfr"), d["output"].__setitem__("fps", 30))),
        ("overlays_null", lambda d: d.__setitem__("overlays", None)),
        ("overlays_non_dict_elem", lambda d: d.__setitem__("overlays", [7])),
        ("web_rec_rife", lambda d: d["segments"][1].__setitem__("frame_interp", "rife_quarantine")),
        ("full_clip_exempt", lambda d: (d["segments"][1].__setitem__("transition_in", "hard_cut_0f"), d.__setitem__("static_exempt_ranges", [{"t0": 0.0, "t1": 5.5}]))),
        ("blend_into_exempt_start", lambda d: (d["segments"][1].__setitem__("transition_in", "blend_4f_dark_to_light"), d.__setitem__("static_exempt_ranges", [{"t0": 2.5, "t1": 5.5}]))),
        ("arabic_on_pillow_rgba", lambda d: (d["output"].__setitem__("caption_renderer", "pillow_rgba"), d["overlays"][0].__setitem__("text", "مروحة محمولة"))),
        ("schema_garbage", lambda d: d.__setitem__("schema_version", "garbage")),
        ("dup_seg_id", lambda d: d["segments"][1].__setitem__("seg_id", "SEG_01")),
        ("neg_in_s", lambda d: d["segments"][0].__setitem__("in_s", -0.5)),
        ("min_9x16_360x640", lambda d: (d["output"].__setitem__("width", 360), d["output"].__setitem__("height", 640))),
        ("overlay_9x16_y_1900", lambda d: d["overlays"][0].__setitem__("y_px", 1900)),
        ("enabled_cta_missing_width_wrap", lambda d: (d["overlays"][1].__setitem__("enabled", True), d["overlays"][1].pop("max_width_px", None))),
        ("exempt_ai_clip_middle", lambda d: (d["segments"][1].__setitem__("transition_in", "hard_cut_0f"), d.__setitem__("static_exempt_ranges", [{"t0": 0.1, "t1": 2.4}]))),
        ("missing_segment_path", lambda d: d["segments"][0].pop("path", None)),
        ("overlay_bottom_overflow_96px", lambda d: (d["overlays"][0].__setitem__("y_px", 1536), d["overlays"][0].__setitem__("font_size_px", 96))),
        ("room_tone_too_loud", lambda d: d["audio_mix"].__setitem__("room_tone_dbfs", -5.0)),
    ]
    for name, mutator in mutations:
        bad = copy.deepcopy(tmpl)
        mutator(bad)
        p_bad = postprod_kit.analyze_assembly_spec(bad)
        _check(p_cnt, p_bad["valid"] is False, f"postprod_kit.plan failed to catch '{name}'")
        v_errs: list[str] = []
        validate_skill._validate_assembly(bad, v_errs, [], label=name)
        _check(p_cnt, len(v_errs) > 0, f"validate_skill._validate_assembly failed to catch '{name}'")

    # 6. Clean silent_pdp with independent hard_cut_0f end-card segment
    pdp = copy.deepcopy(tmpl)
    pdp["audio_mode"] = "silent_pdp"
    pdp["audio_mix"] = {"whisper_phantom_speech_checked": False}
    pdp["segments"][1] = {
        "seg_id": "SEG_02_CARD",
        "source_type": "still_card",
        "path": "assets/cards/pdp_spec.png",
        "in_s": 0.0,
        "dur_s": 3.0,
        "speed": 1.0,
        "keep_audio": False,
        "frame_interp": "off",
        "transition_in": "hard_cut_0f",
    }
    pdp["static_exempt_ranges"] = [{"t0": 2.5, "t1": 5.5}]
    pdp_plan = postprod_kit.analyze_assembly_spec(pdp)
    _check(p_cnt, pdp_plan["valid"] is True, f"silent_pdp failed plan: {pdp_plan['errors']}")

    # 6b. 3:4 silent_pdp 950px passes while 951px & XHS 3:4 900px fail; post_exec accepts whisper=True; still_card >3s fails
    pdp_3x4 = copy.deepcopy(pdp)
    pdp_3x4["output"]["width"] = 1080
    pdp_3x4["output"]["height"] = 1440
    pdp_3x4["overlays"][0]["max_width_px"] = 950
    _check(p_cnt, postprod_kit.analyze_assembly_spec(pdp_3x4)["valid"] is True, "3:4 silent_pdp 950px should pass")
    pdp_3x4_over = copy.deepcopy(pdp_3x4)
    pdp_3x4_over["overlays"][0]["max_width_px"] = 951
    _check(p_cnt, postprod_kit.analyze_assembly_spec(pdp_3x4_over)["valid"] is False, "3:4 silent_pdp 951px must fail")
    xhs_3x4 = copy.deepcopy(tmpl)
    xhs_3x4["output"]["width"] = 1080
    xhs_3x4["output"]["height"] = 1440
    xhs_3x4["overlays"][0]["max_width_px"] = 900
    _check(p_cnt, postprod_kit.analyze_assembly_spec(xhs_3x4)["valid"] is False, "Non-silent_pdp 3:4 900px must fail")

    yt_16x9 = copy.deepcopy(tmpl)
    yt_16x9["output"]["width"] = 1920
    yt_16x9["output"]["height"] = 1080
    yt_16x9["overlays"][0]["max_width_px"] = 1600
    yt_16x9["overlays"][0]["y_px"] = 860
    yt_16x9["overlays"][1]["max_width_px"] = 1600
    yt_16x9["overlays"][1]["y_px"] = 780
    _check(p_cnt, postprod_kit.analyze_assembly_spec(yt_16x9)["valid"] is True, "16:9 1920x1080 YT spec should pass")

    post_ok = copy.deepcopy(tmpl)
    post_ok["audio_mix"]["whisper_phantom_speech_checked"] = True
    _check(
        p_cnt,
        postprod_kit.analyze_assembly_spec(post_ok, allow_post_exec=True)["valid"] is True,
        "allow_post_exec=True must accept whisper_phantom_speech_checked=True",
    )
    pdp_long_card = copy.deepcopy(pdp)
    pdp_long_card["segments"][1]["dur_s"] = 3.5
    pdp_long_card["static_exempt_ranges"] = [{"t0": 2.5, "t1": 6.0}]
    _check(p_cnt, postprod_kit.analyze_assembly_spec(pdp_long_card)["valid"] is False, "still_card >3.0s must fail")

    # 6c. _FrameDiffAccumulator catches identical & tiny backward PTS
    acc_same = postprod_kit._FrameDiffAccumulator(fps=24.0, exempt_ranges=[], black_profile="normal")
    acc_same.push_frame(0.0, 20.0, None, None)
    acc_same.push_frame(0.0, 20.0, 5.0, 5.0)
    _check(p_cnt, acc_same.summary()["non_monotonic_pts"] is True, "Identical PTS (dt==0) must be flagged non-monotonic")
    acc_back = postprod_kit._FrameDiffAccumulator(fps=24.0, exempt_ranges=[], black_profile="normal")
    acc_back.push_frame(1.0, 20.0, None, None)
    acc_back.push_frame(0.99999, 20.0, 5.0, 5.0)
    _check(p_cnt, acc_back.summary()["non_monotonic_pts"] is True, "Tiny backward PTS (-1e-5) must be flagged non-monotonic")

    # 7. Storyboard, provider_config, porcelain boundaries & cross-template consistency
    sb = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
    hero = json.loads(HERO_PATH.read_text(encoding="utf-8"))
    pc = json.loads(PROVIDER_PATH.read_text(encoding="utf-8"))

    sb_errs: list[str] = []
    sb_warns: list[str] = []
    validate_skill._validate_storyboard(sb, sb_errs, sb_warns, mode="template")
    _check(p_cnt, not sb_errs, f"storyboard.template.json failed: {sb_errs}")

    # Positive bare 'porcelain' product description -> warning only, 0 errors
    sb_porc_ok = copy.deepcopy(sb)
    sb_porc_ok["keyframes"][0]["prompt"] += " Ceramic mug with glazed porcelain finish."
    e_ok, w_ok = [], []
    validate_skill._validate_storyboard(sb_porc_ok, e_ok, w_ok)
    _check(p_cnt, not e_ok and any("porcelain" in w.lower() for w in w_ok), f"Bare porcelain should warn cleanly, got e={e_ok} w={w_ok}")

    # Negative storyboard checks
    sb_muts: list[tuple[str, callable]] = [
        ("refs_null", lambda d: d["keyframes"][0].__setitem__("refs", None)),
        ("fl2v_no_last_frame", lambda d: d["videos"][0].__setitem__("last_frame", "")),
        ("fairy_lights", lambda d: d["keyframes"][0].__setitem__("prompt", d["keyframes"][0]["prompt"] + " fairy lights bokeh")),
        ("porcelain_skin", lambda d: d["keyframes"][0].__setitem__("prompt", d["keyframes"][0]["prompt"] + " porcelain skin model")),
        ("empty_video_prompt", lambda d: d["videos"][0].__setitem__("prompt", "")),
        ("invalid_capability", lambda d: d["videos"][0].__setitem__("capability", "video.magic_nonexistent")),
        ("word_count_mismatch", lambda d: d["voiceover"].__setitem__("word_count", 999)),
        ("disabled_bgm_positive_cost", lambda d: (d["bgm"].__setitem__("enabled", False), d["budget_summary"].__setitem__("audio_est", 0.03))),
        ("bt_pre_shoot_locked_str", lambda d: d["benchmark_template"].__setitem__("pre_shoot_locked", "yes")),
        ("bt_heat_verified_int", lambda d: d["benchmark_template"].__setitem__("heat_verified", 1)),
        ("bt_cold_sku_str", lambda d: d["benchmark_template"].__setitem__("cold_sku_swap_candidate", "false")),
        ("bt_comment_pain_points_int_elem", lambda d: d["benchmark_template"].__setitem__("comment_pain_points", [123])),
        ("mc_holiday_int", lambda d: d["market_context"].__setitem__("holiday_or_seasonal_hook", 123)),
        ("mc_meme_not_list", lambda d: d["market_context"].__setitem__("local_meme_or_slang", "not-a-list")),
        ("mc_cultural_setting_bool", lambda d: d["market_context"].__setitem__("cultural_setting_details", True)),
        ("mc_bgm_cultural_fit_list", lambda d: d["market_context"].__setitem__("bgm_cultural_fit", [])),
        ("mc_ad_disclosure_null", lambda d: d["market_context"].__setitem__("ad_disclosure_tag", None)),
        ("mc_taboo_int_elem", lambda d: d["market_context"].__setitem__("taboo_checklist", ["ok", 42])),
        ("bgm_cultural_fit_int", lambda d: d["bgm"].__setitem__("cultural_fit", 99)),
        ("bgm_batch_alloc_dict", lambda d: d["bgm"].__setitem__("batch_allocation_id", {})),
        ("bgm_intro_skip_neg", lambda d: d["bgm"].__setitem__("intro_skip_s", -1.0)),
        ("bgm_intro_skip_bool", lambda d: d["bgm"].__setitem__("intro_skip_s", True)),
        ("bgm_seasonal_safe_str", lambda d: d["bgm"].__setitem__("seasonal_safe", "true")),
    ]
    for name, mutator in sb_muts:
        bad_sb = copy.deepcopy(sb)
        mutator(bad_sb)
        bad_errs: list[str] = []
        validate_skill._validate_storyboard(bad_sb, bad_errs)
        _check(p_cnt, len(bad_errs) > 0, f"_validate_storyboard failed to catch '{name}'")

    # v0.10.0-beta backward-compat check: legacy storyboard without new optional fields + organic empty ad_disclosure_tag
    sb_legacy = copy.deepcopy(sb)
    for k in ("pre_shoot_locked", "heat_verified", "cold_sku_swap_candidate", "comment_pain_points"):
        sb_legacy.get("benchmark_template", {}).pop(k, None)
    for k in ("holiday_or_seasonal_hook", "local_meme_or_slang", "cultural_setting_details", "bgm_cultural_fit", "ad_disclosure_tag", "taboo_checklist"):
        sb_legacy.get("market_context", {}).pop(k, None)
    for k in ("cultural_fit", "batch_allocation_id", "intro_skip_s", "seasonal_safe"):
        sb_legacy.get("bgm", {}).pop(k, None)
    leg_sb_errs: list[str] = []
    validate_skill._validate_storyboard(sb_legacy, leg_sb_errs)
    _check(p_cnt, not leg_sb_errs, f"Legacy storyboard without v0.10.0-beta optional fields failed: {leg_sb_errs}")

    sb_org = copy.deepcopy(sb)
    sb_org.setdefault("market_context", {})["ad_disclosure_tag"] = ""
    sb_org.setdefault("bgm", {})["intro_skip_s"] = 0
    org_sb_errs: list[str] = []
    validate_skill._validate_storyboard(sb_org, org_sb_errs)
    _check(p_cnt, not org_sb_errs, f"Organic storyboard with empty ad_disclosure_tag and intro_skip_s=0 failed: {org_sb_errs}")

    # Empty or approval-disabled provider_config rejected
    pc_errs: list[str] = []
    validate_skill._validate_provider_config({"providers": {}, "capability_bindings": {}}, pc_errs)
    _check(p_cnt, len(pc_errs) > 0, "Empty provider_config must be rejected")

    pc_no_run = copy.deepcopy(pc)
    pc_no_run["budget_guard"]["require_user_approval_before_paid_run"] = False
    pc_run_errs: list[str] = []
    validate_skill._validate_provider_config(pc_no_run, pc_run_errs)
    _check(p_cnt, len(pc_run_errs) > 0, "require_user_approval_before_paid_run=False must be rejected")

    pc_no_ov = copy.deepcopy(pc)
    pc_no_ov["providers"]["mcp_pool"]["overflow_to_paid_when_busy"] = True
    pc_no_ov["providers"]["mcp_pool"]["require_approval_before_paid_overflow"] = False
    pc_ov_errs: list[str] = []
    validate_skill._validate_provider_config(pc_no_ov, pc_ov_errs)
    _check(p_cnt, len(pc_ov_errs) > 0, "overflow_to_paid_when_busy=True without approval must be rejected")

    # Cross-template consistency positive + negative
    cross_errs: list[str] = []
    validate_skill._validate_matched_template_consistency(hero, sb, tmpl, plan_res, pc, cross_errs)
    _check(p_cnt, not cross_errs, f"Matched template cross-consistency failed: {cross_errs}")
    bad_sb_fps = copy.deepcopy(sb)
    bad_sb_fps["target_fps"] = 30
    cross_bad_errs: list[str] = []
    validate_skill._validate_matched_template_consistency(hero, bad_sb_fps, tmpl, plan_res, pc, cross_bad_errs)
    _check(p_cnt, len(cross_bad_errs) > 0, "Cross-consistency failed to catch target_fps mismatch")

    bad_asm_in_s = copy.deepcopy(tmpl)
    bad_asm_in_s["segments"][1]["in_s"] = 999.0
    cross_ins_errs: list[str] = []
    validate_skill._validate_matched_template_consistency(hero, sb, bad_asm_in_s, postprod_kit.analyze_assembly_spec(bad_asm_in_s), pc, cross_ins_errs)
    _check(p_cnt, len(cross_ins_errs) > 0, "Cross-consistency failed to catch web_recording in_s out of slice window")

    bad_asm_src = copy.deepcopy(tmpl)
    bad_asm_src["segments"][1]["path"] = "assets/web_recordings/undeclared.mp4"
    cross_src_errs: list[str] = []
    validate_skill._validate_matched_template_consistency(hero, sb, bad_asm_src, postprod_kit.analyze_assembly_spec(bad_asm_src), pc, cross_src_errs)
    _check(p_cnt, len(cross_src_errs) > 0, "Cross-consistency failed to catch undeclared web_recording path")

    evals_errs: list[str] = []
    validate_skill._validate_evals({"evals": [{"id": 1, "name": "stub", "prompt": "p", "expectations": ["ok"]}]}, evals_errs)
    _check(p_cnt, len(evals_errs) > 0, "validate_evals must reject shrunk/stub evals.json")

    # 7b. Trigger suite & SKILL.md exclusion-boundary / lean-line validator tests
    trigger_suite_path = REPO_ROOT / "evals" / "trigger_suite.json"
    ts_data = json.loads(trigger_suite_path.read_text(encoding="utf-8"))
    ts_ok_errs: list[str] = []
    validate_skill._validate_trigger_suite(ts_data, ts_ok_errs)
    _check(p_cnt, not ts_ok_errs, f"evals/trigger_suite.json failed validation: {ts_ok_errs}")

    ts_dup = copy.deepcopy(ts_data)
    ts_dup[1]["id"] = ts_dup[0]["id"]
    ts_dup_errs: list[str] = []
    validate_skill._validate_trigger_suite(ts_dup, ts_dup_errs)
    _check(p_cnt, any("duplicate id" in e for e in ts_dup_errs), f"Duplicate trigger_suite id not caught: {ts_dup_errs}")

    ts_no_neg = [x for x in copy.deepcopy(ts_data) if x.get("category") != "negative"]
    ts_noneg_errs: list[str] = []
    validate_skill._validate_trigger_suite(ts_no_neg, ts_noneg_errs)
    _check(p_cnt, len(ts_noneg_errs) > 0 and any("negative" in e for e in ts_noneg_errs), f"Missing negative category not caught: {ts_noneg_errs}")

    ts_one_neg = [x for x in copy.deepcopy(ts_data) if x.get("category") != "negative"]
    ts_one_neg.append(copy.deepcopy(next(x for x in ts_data if x.get("category") == "negative")))
    ts_oneneg_errs: list[str] = []
    validate_skill._validate_trigger_suite(ts_one_neg, ts_oneneg_errs)
    _check(p_cnt, any("at least 2 negative" in e for e in ts_oneneg_errs), f"<2 negative cases not caught: {ts_oneneg_errs}")

    ts_short = copy.deepcopy(ts_data[:15])
    ts_short_errs: list[str] = []
    validate_skill._validate_trigger_suite(ts_short, ts_short_errs)
    _check(p_cnt, any("at least 16 cases" in e for e in ts_short_errs), f"<16 trigger_suite cases not caught: {ts_short_errs}")

    ts_empty_inc = copy.deepcopy(ts_data)
    ts_empty_inc[0]["must_include_concepts"] = []
    ts_empty_inc_errs: list[str] = []
    validate_skill._validate_trigger_suite(ts_empty_inc, ts_empty_inc_errs)
    _check(p_cnt, any("must_include_concepts must be a non-empty list" in e for e in ts_empty_inc_errs), f"Empty must_include_concepts not caught: {ts_empty_inc_errs}")

    ts_empty_avoid = copy.deepcopy(ts_data)
    ts_empty_avoid[0]["must_avoid"] = []
    ts_empty_avoid_errs: list[str] = []
    validate_skill._validate_trigger_suite(ts_empty_avoid, ts_empty_avoid_errs)
    _check(p_cnt, any("must_avoid must be a non-empty list" in e for e in ts_empty_avoid_errs), f"Empty must_avoid not caught: {ts_empty_avoid_errs}")

    pub_case_idx = next(i for i, x in enumerate(ts_data) if x.get("expected_route") == ["ai-video-production"])
    priv_case_idx = next(i for i, x in enumerate(ts_data) if x.get("expected_route") == ["private-ops"])
    none_case_idx = next(i for i, x in enumerate(ts_data) if x.get("expected_route") == ["none"])
    for mut_lbl, mut_fn, exp_sub in [
        ("unknown_field", lambda d: d[pub_case_idx].__setitem__("extra_bad_field", 1), "unexpected field"),
        ("fake_cap", lambda d: d[pub_case_idx].__setitem__("capability_ids", ["nonexistent.fake_cap"]), "non-allowlisted or private capability"),
        ("synth_private_cap", lambda d: d[pub_case_idx].__setitem__("capability_ids", ["internal_private_stub"]), "non-allowlisted or private capability"),
        ("empty_caps", lambda d: d[pub_case_idx].__setitem__("capability_ids", []), "capability_ids must be a non-empty list"),
        ("dup_caps", lambda d: d[pub_case_idx].__setitem__("capability_ids", ["postprod_kit.py", "postprod_kit.py"]), "duplicate entry"),
        ("non_str_cap", lambda d: d[pub_case_idx].__setitem__("capability_ids", [123]), "invalid entry"),
        ("wrong_branch_anchor", lambda d: (d[pub_case_idx].__setitem__("capability_ids", ["white_bg_main"]), d[pub_case_idx].__setitem__("anchor_refs", ["references/archetypes.md"])), "lacks matching branch anchor_ref"),
        ("empty_anchors", lambda d: d[pub_case_idx].__setitem__("anchor_refs", []), "anchor_refs must be a non-empty list"),
        ("traversal_anchor", lambda d: d[pub_case_idx].__setitem__("anchor_refs", ["../README.md"]), "invalid or unsafe path"),
        ("abs_anchor", lambda d: d[pub_case_idx].__setitem__("anchor_refs", ["/etc/passwd"]), "invalid or unsafe path"),
        ("script_anchor", lambda d: d[pub_case_idx].__setitem__("anchor_refs", ["scripts/postprod_kit.py"]), "invalid or unsafe path"),
        ("private_ref_anchor", lambda d: d[pub_case_idx].__setitem__("anchor_refs", ["references/internal-private-stub.md"]), "not an allowlisted anchor"),
        ("missing_cap_text_in_anchor", lambda d: (d[pub_case_idx].__setitem__("capability_ids", ["native_outline"]), d[pub_case_idx].__setitem__("anchor_refs", ["SKILL.md"])), "anchor text not found"),
        ("priv_case_with_caps", lambda d: d[priv_case_idx].__setitem__("capability_ids", ["postprod_kit.py"]), "pure private-ops case must not declare capability_ids"),
        ("priv_case_with_anc", lambda d: d[priv_case_idx].__setitem__("anchor_refs", ["SKILL.md"]), "pure private-ops case must not declare anchor_refs"),
        ("none_with_caps", lambda d: d[none_case_idx].__setitem__("capability_ids", ["postprod_kit.py"]), "must not carry non-empty capability_ids"),
        ("none_with_anc", lambda d: d[none_case_idx].__setitem__("anchor_refs", ["SKILL.md"]), "must not carry non-empty anchor_refs"),
        ("none_missing_forb", lambda d: d[none_case_idx].__setitem__("forbidden_routes", ["ai-video-production"]), "forbidden_routes covering all canonical routes"),
    ]:
        ts_mut = copy.deepcopy(ts_data)
        mut_fn(ts_mut)
        ts_mut_errs: list[str] = []
        validate_skill._validate_trigger_suite(ts_mut, ts_mut_errs)
        _check(p_cnt, any(exp_sub in e for e in ts_mut_errs), f"Trigger anchor mutation {mut_lbl} missed ({exp_sub!r}): {ts_mut_errs}")

    with tempfile.TemporaryDirectory() as vr_tmp_s:
        vr_tmp = Path(vr_tmp_s)
        shutil.copytree(REPO_ROOT / "skill", vr_tmp / "skill")
        shutil.copytree(REPO_ROOT / "evals", vr_tmp / "evals")
        vr_skill = vr_tmp / "skill" / "ai-video-production" / "SKILL.md"
        orig_skill_txt = vr_skill.read_text(encoding="utf-8")
        no_excl_txt = (
            "---\n"
            "name: ai-video-production\n"
            "description: End-to-end e-commerce video production skill.\n"
            "metadata:\n"
            "  version: 0.10.3-beta\n"
            "  stage: beta\n"
            "---\n\n"
            "# Test\n"
        )
        vr_skill.write_text(no_excl_txt, encoding="utf-8")
        ne_errs, _ = validate_skill.validate_repo(vr_tmp)
        _check(p_cnt, any("exclusion boundary" in e for e in ne_errs), f"Missing exclusion boundary not caught: {ne_errs}")

        padded_txt = (
            "---\n"
            "name: ai-video-production\n"
            "description: End-to-end e-commerce video skill. Do NOT use for static image suites.\n"
            "metadata:\n"
            "  version: 0.10.6-beta\n"
            "  stage: beta\n"
            "---\n\n"
            + ("这是一段故意超长用于触发反文字墙单行字节上限测试的中文正文内容" * 5)
            + "\n"
        )
        vr_skill.write_text(padded_txt, encoding="utf-8")
        wall_errs, _ = validate_skill.validate_repo(vr_tmp)
        _check(p_cnt, any("260-byte wall-of-text limit" in e for e in wall_errs), f"SKILL.md >260B line error not emitted: {wall_errs}")

        tok_heavy_txt = (
            "---\n"
            "name: ai-video-production\n"
            "description: End-to-end e-commerce video skill. Do NOT use for static image suites.\n"
            "metadata:\n"
            "  version: 0.10.6-beta\n"
            "  stage: beta\n"
            "---\n\n"
            + "\n".join(f"Short line {i} with compact words for token budget test." for i in range(1, 220))
            + "\n"
        )
        vr_skill.write_text(tok_heavy_txt, encoding="utf-8")
        tok_errs, _ = validate_skill.validate_repo(vr_tmp)
        _check(p_cnt, any("token budget" in e for e in tok_errs), f"SKILL.md token budget error not emitted: {tok_errs}")

        brand_tok = "Cl" + "aude"
        brand_dot = "." + "cl" + "aude"
        vendor_tok = "Anthr" + "opic"
        for label_b, snippet in [
            ("plain_brand", f"\nInstall for {brand_tok} Code.\n"),
            ("cjk_adjacent", f"\n使用{brand_tok}时遵守规范。\n"),
            ("underscore_adjacent", f"\nConfigure {brand_tok}_API key.\n"),
            ("vendor_name", f"\nPowered by {vendor_tok}.\n"),
        ]:
            vr_skill.write_text(orig_skill_txt + snippet, encoding="utf-8")
            br_errs, _ = validate_skill.validate_repo(vr_tmp)
            _check(p_cnt, any("Forbidden agent brand reference" in e for e in br_errs), f"Forbidden brand ({label_b}) in SKILL.md not caught: {br_errs}")
        vr_skill.write_text(orig_skill_txt, encoding="utf-8")

        (vr_tmp / "README.md").write_text(f"Copy to {brand_dot}/skills/demo\n", encoding="utf-8")
        rd_errs, _ = validate_skill.validate_repo(vr_tmp)
        _check(p_cnt, any("Forbidden agent brand reference" in e and "README.md" in e for e in rd_errs), f"Forbidden dot-brand in README.md not caught: {rd_errs}")
        (vr_tmp / "README.md").unlink()

        (vr_tmp / "tools").mkdir(exist_ok=True)
        (vr_tmp / "tools" / "probe_tmp.py").write_text(f"# helper {brand_tok}_CLI\n", encoding="utf-8")
        tl_errs, _ = validate_skill.validate_repo(vr_tmp)
        _check(p_cnt, any("Forbidden agent brand reference" in e and "probe_tmp.py" in e for e in tl_errs), f"Forbidden brand in tools/ not caught: {tl_errs}")
        (vr_tmp / "tools" / "probe_tmp.py").unlink()

        (vr_tmp / ".local-blocklist.txt").write_text("SECRET_RUN_LEAK\n", encoding="utf-8")
        run_leak_dir = vr_tmp / "evals" / "runs" / "check_leak"
        run_leak_dir.mkdir(parents=True, exist_ok=True)
        (run_leak_dir / "benchmark.json").write_text('{"note": "SECRET_RUN_LEAK"}', encoding="utf-8")
        rl_errs, _ = validate_skill.validate_repo(vr_tmp)
        _check(p_cnt, any("Blocked private term" in e and "benchmark.json" in e for e in rl_errs), f"Blocklist leak in evals/runs/ not caught: {rl_errs}")
        shutil.rmtree(run_leak_dir)
        (vr_tmp / ".local-blocklist.txt").unlink()

    # 8. Deterministic ZIP build check in tempdir
    with tempfile.TemporaryDirectory() as tmp_repo_s:
        tmp_repo = Path(tmp_repo_s)
        shutil.copytree(REPO_ROOT / "skill", tmp_repo / "skill")
        shutil.copytree(REPO_ROOT / "evals", tmp_repo / "evals")
        rc1 = build_release.build_release(tmp_repo, "0.10.3-beta")
        _check(p_cnt, rc1 == 0, "First deterministic tempdir build failed")
        z1 = tmp_repo / "dist" / "ai-video-production-v0.10.3-beta.zip"
        h1 = build_release.sha256_file(z1)
        with zipfile.ZipFile(z1, "r") as zf:
            infos = zf.infolist()
            _check(
                p_cnt,
                all(zi.compress_type == zipfile.ZIP_DEFLATED for zi in infos),
                "All zip entries must use ZIP_DEFLATED compression",
            )
        rc2 = build_release.build_release(tmp_repo, "0.10.3-beta")
        _check(p_cnt, rc2 == 0, "Second deterministic tempdir build failed")
        h2 = build_release.sha256_file(z1)
        _check(p_cnt, h1 == h2, f"Non-deterministic ZIP build hashes: {h1} != {h2}")

    # 8b. Scaffold CLI generates valid project JSON bundle
    with tempfile.TemporaryDirectory() as scaf_dir_s:
        scaf_proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "scaffold", "--video-id", "V99_scaffold_test", "--out-dir", scaf_dir_s],
            capture_output=True,
            text=True,
            check=True,
        )
        scaf_res = json.loads(scaf_proc.stdout)
        _check(p_cnt, scaf_res["ok"] is True and len(scaf_res["created"]) == 3, f"Scaffold output unexpected: {scaf_res}")
        scaf_dir = Path(scaf_dir_s)
        scaf_sb = json.loads((scaf_dir / "storyboard.json").read_text(encoding="utf-8"))
        scaf_asm = json.loads((scaf_dir / "assembly_spec.json").read_text(encoding="utf-8"))
        _check(p_cnt, scaf_sb["video_id"] == "V99_scaffold_test" and scaf_asm["video_id"] == "V99_scaffold_test", "Scaffold video_id mismatch")
        _check(p_cnt, postprod_kit.analyze_assembly_spec(scaf_asm)["valid"] is True, "Scaffolded assembly_spec must pass plan")

    # 9. CODE-07 tests: evals leakage scan, trigger_suite hardening, storyboard project/template gates, AI trim bounds
    def _make_valid_project_sb() -> dict:
        proj = copy.deepcopy(sb)
        proj["primary_video_model"] = "kling_4_0_keyframe"
        proj["single_model_lock"] = True
        proj["benchmark_template"]["pre_shoot_locked"] = True
        proj["benchmark_template"]["heat_verified"] = True
        proj["benchmark_template"]["cold_sku_swap_candidate"] = False
        proj["benchmark_template"]["suitability_status"] = "PASS"
        proj["benchmark_template"]["source_url"] = "https://www.tiktok.com/@creator/video/7400000000000000001"
        proj["benchmark_template"]["engagement_metrics"]["views"] = 250000
        proj["sourcing_verification"] = {
            "mode": "cross_market_same_item",
            "items": [{
                "item_id": "SKU_01",
                "verified_product_source_url": "https://detail.1688-demo-shop.cn/offer/77889900.html",
                "overseas_hot_source_url": "https://www.amazon.com/dp/B0DEMOSTAND1",
                "same_item_visual_match_verified": True,
                "same_item_match_features": ["matte slate aluminum folding arms", "single circular pivot rivet"],
                "verified_at": "2026-12-26",
            }],
        }
        proj["videos"][0]["preferred_model"] = "kling_4_0_keyframe"
        return proj

    proj_ok = _make_valid_project_sb()
    pe_ok: list[str] = []
    validate_skill._validate_storyboard(proj_ok, pe_ok, [], mode="project")
    _check(p_cnt, not pe_ok, f"Valid project storyboard failed: {pe_ok}")

    # True non-product exempt project storyboard (empty featured_items, persona refs only, no sales/PDP evidence)
    def _make_clean_non_product_exempt_sb() -> dict:
        ex = _make_valid_project_sb()
        ex["featured_items"] = []
        ex["benchmark_template"] = {"track": "non_product_exempt"}
        ex["sourcing_verification"] = {"mode": "non_product_exempt", "items": []}
        ex["market_context"]["ad_disclosure_tag"] = ""
        ex["keyframes"][0]["refs"] = ["assets/refs/persona_host/01_desk.jpg"]
        ex["keyframes"][1]["refs"] = ["@keyframe:K01_closed_hero"]
        ex["web_clips"] = []
        return ex

    proj_exempt = _make_clean_non_product_exempt_sb()
    pe_ex: list[str] = []
    validate_skill._validate_storyboard(proj_exempt, pe_ex, [], mode="project")
    _check(p_cnt, not pe_ex, f"True non_product_exempt organic project storyboard failed: {pe_ex}")

    # Fake non-product exempt with featured_items, product ref images, commercial tags, or sales/PDP evidence MUST FAIL
    for ex_bad_name, ex_mut in [
        ("exempt_with_featured_items", lambda d: d.__setitem__("featured_items", ["SKU_01"])),
        ("exempt_with_product_ref_image", lambda d: d["keyframes"][0].__setitem__("refs", ["assets/refs/SKU_01/03_folded_flat.jpg"])),
        ("exempt_with_ad_disclosure", lambda d: d["market_context"].__setitem__("ad_disclosure_tag", "#ad")),
        ("exempt_with_is_commercial", lambda d: d["market_context"].__setitem__("is_commercial", True)),
        ("exempt_with_sales_evidence", lambda d: d.__setitem__("sales_evidence", ["1000+ sold"])),
        ("exempt_with_pdp_web_clip", lambda d: d.__setitem__("web_clips", [{"id": "W01", "src": "assets/web/pdp.mp4", "three_way_parity_verified": True}])),
    ]:
        bad_ex = _make_clean_non_product_exempt_sb()
        ex_mut(bad_ex)
        pe_fex: list[str] = []
        validate_skill._validate_storyboard(bad_ex, pe_fex, [], mode="project")
        _check(p_cnt, len(pe_fex) > 0, f"Fake non_product_exempt ({ex_bad_name}) must fail")

    # S1-1: Benchmark 9999 vs 10000 boundary, bogus/shortener/search URLs, views_hidden_by_platform, and sourcing_verification
    proj_10k = _make_valid_project_sb()
    proj_10k["benchmark_template"]["engagement_metrics"]["views"] = 10000
    pe_10k: list[str] = []
    validate_skill._validate_storyboard(proj_10k, pe_10k, [], mode="project")
    _check(p_cnt, not pe_10k, f"Exact views=10000 should pass: {pe_10k}")

    proj_hidden = _make_valid_project_sb()
    proj_hidden["benchmark_template"]["engagement_metrics"] = {
        "views": None,
        "views_hidden_by_platform": True,
        "views_hidden_reason": "Platform hides view counter on static-feed carousel post; likes verified.",
        "likes": 1200,
    }
    pe_hid: list[str] = []
    validate_skill._validate_storyboard(proj_hidden, pe_hid, [], mode="project")
    _check(p_cnt, not pe_hid, f"Valid views_hidden_by_platform with >=500 likes should pass: {pe_hid}")

    proj_direct = _make_valid_project_sb()
    proj_direct["benchmark_template"]["source_platform"] = "amazon"
    proj_direct["benchmark_template"]["source_url"] = "https://www.amazon.co.uk/dp/B0DEMOSTAND1"
    proj_direct["sourcing_verification"] = {
        "mode": "direct_brand_or_store",
        "items": [{
            "item_id": "SKU_01",
            "verified_product_source_url": "https://shop.brand-demo.com/en-gb/products/folding-stand",
            "overseas_hot_source_url": "",
            "same_item_visual_match_verified": False,
            "same_item_match_features": [],
            "verified_at": "2026-12-26T08:00:00Z",
        }],
    }
    pe_dir: list[str] = []
    validate_skill._validate_storyboard(proj_direct, pe_dir, [], mode="project")
    _check(p_cnt, not pe_dir, f"Valid direct_brand_or_store localized URL project storyboard failed: {pe_dir}")

    # S1-3 & S18: native_outline constraints, safe_margin_pct width, wrapped-line overflow, multi-aspect vertical safe zones, strict types
    for bad_ov_name, ov_mut in [
        ("non_cta_dark_box", lambda d: d["overlays"][0].__setitem__("style", "dark_box")),
        ("non_cta_full_line_backing", lambda d: d["overlays"][0].__setitem__("full_line_backing", True)),
        ("native_outline_no_wrap", lambda d: d["overlays"][0].__setitem__("auto_wrap", False)),
        ("native_outline_bad_margin_low", lambda d: d["overlays"][0].__setitem__("safe_margin_pct", 2)),
        ("native_outline_bad_margin_high", lambda d: d["overlays"][0].__setitem__("safe_margin_pct", 45)),
        ("safe_margin_exceeds_max_width", lambda d: (d["overlays"][0].__setitem__("safe_margin_pct", 20), d["overlays"][0].__setitem__("max_width_px", 800))),
        ("wrapped_single_line_bottom_overflow_9x16", lambda d: (d["overlays"][0].__setitem__("y_px", 1380), d["overlays"][0].__setitem__("font_size_px", 64), d["overlays"][0].__setitem__("text", "This single line caption without explicit newline characters wraps across multiple visual lines and overflows the bottom safe ceiling"))),
        ("wrapped_cjk_bottom_overflow_9x16", lambda d: (d["overlays"][0].__setitem__("y_px", 1380), d["overlays"][0].__setitem__("font_size_px", 64), d["overlays"][0].__setitem__("text", "这是一条没有任何换行符但是自动折行后必然超出竖屏底部安全区上限的超长中文测试字幕文案"))),
        ("landscape_16x9_top_unsafe", lambda d: (d["output"].__setitem__("width", 1920), d["output"].__setitem__("height", 1080), d["overlays"][0].__setitem__("max_width_px", 1600), d["overlays"][0].__setitem__("y_px", 10))),
        ("landscape_16x9_bottom_overflow", lambda d: (d["output"].__setitem__("width", 1920), d["output"].__setitem__("height", 1080), d["overlays"][0].__setitem__("max_width_px", 1600), d["overlays"][0].__setitem__("y_px", 940))),
        ("landscape_16x9_wrapped_overflow", lambda d: (d["output"].__setitem__("width", 1920), d["output"].__setitem__("height", 1080), d["overlays"][0].__setitem__("max_width_px", 800), d["overlays"][0].__setitem__("y_px", 860), d["overlays"][0].__setitem__("text", "Long landscape caption text that wraps onto multiple lines and pushes past bottom safe zone"))),
        ("square_1x1_bottom_overflow", lambda d: (d["output"].__setitem__("width", 1080), d["output"].__setitem__("height", 1080), d["overlays"][0].__setitem__("max_width_px", 900), d["overlays"][0].__setitem__("y_px", 920))),
        ("portrait_3x4_bottom_overflow", lambda d: (d["output"].__setitem__("width", 1080), d["output"].__setitem__("height", 1440), d["overlays"][0].__setitem__("max_width_px", 800), d["overlays"][0].__setitem__("y_px", 1220))),
        ("overlay_style_int", lambda d: d["overlays"][0].__setitem__("style", 123)),
        ("overlay_style_empty", lambda d: d["overlays"][0].__setitem__("style", "  ")),
        ("overlay_full_line_backing_str", lambda d: d["overlays"][0].__setitem__("full_line_backing", "false")),
        ("overlay_auto_wrap_int", lambda d: d["overlays"][0].__setitem__("auto_wrap", 1)),
        ("overlay_enabled_str", lambda d: d["overlays"][0].__setitem__("enabled", "true")),
        ("overlay_font_size_neg", lambda d: d["overlays"][0].__setitem__("font_size_px", -10)),
        ("pre_encode_tp_too_high", lambda d: d["audio_mix"].__setitem__("pre_encode_true_peak_ceiling_dbtp", -3.0)),
        ("pre_encode_tp_nan", lambda d: d["audio_mix"].__setitem__("pre_encode_true_peak_ceiling_dbtp", float("nan"))),
        ("pre_encode_tp_bool", lambda d: d["audio_mix"].__setitem__("pre_encode_true_peak_ceiling_dbtp", True)),
    ]:
        bad_a = copy.deepcopy(tmpl)
        ov_mut(bad_a)
        _check(p_cnt, postprod_kit.analyze_assembly_spec(bad_a)["valid"] is False, f"analyze_assembly_spec failed to catch '{bad_ov_name}'")

    ok_margin_a = copy.deepcopy(tmpl)
    ok_margin_a["overlays"][0]["safe_margin_pct"] = 20
    ok_margin_a["overlays"][0]["max_width_px"] = 640
    _check(p_cnt, postprod_kit.analyze_assembly_spec(ok_margin_a)["valid"] is True, "safe_margin_pct=20 with max_width_px=640 should pass")

    # Project-mode negative mutations
    proj_muts: list[tuple[str, callable]] = [
        ("proj_auto_primary_model", lambda d: d.__setitem__("primary_video_model", "auto_from_provider_config")),
        ("proj_single_model_lock_false", lambda d: d.__setitem__("single_model_lock", False)),
        ("proj_model_mismatch_no_exc", lambda d: d["videos"][0].__setitem__("preferred_model", "veo_3_1_lite_fl2v")),
        ("proj_model_exc_empty_reason", lambda d: (d["videos"][0].__setitem__("preferred_model", "veo_3_1_lite_fl2v"), d["videos"][0].__setitem__("single_model_exception_approved", True), d["videos"][0].__setitem__("single_model_exception_reason", "  "))),
        ("proj_bt_not_locked", lambda d: d["benchmark_template"].__setitem__("pre_shoot_locked", False)),
        ("proj_bt_example_url", lambda d: d["benchmark_template"].__setitem__("source_url", "https://example.com/video/1")),
        ("proj_bt_bogus_url", lambda d: d["benchmark_template"].__setitem__("source_url", "bogus")),
        ("proj_bt_shortener_url", lambda d: d["benchmark_template"].__setitem__("source_url", "https://vm.tiktok.com/ZMdemo123/")),
        ("proj_bt_search_url", lambda d: d["benchmark_template"].__setitem__("source_url", "https://www.tiktok.com/search?q=desk+stand")),
        ("proj_bt_zero_views", lambda d: d["benchmark_template"]["engagement_metrics"].__setitem__("views", 0)),
        ("proj_bt_views_9999", lambda d: d["benchmark_template"]["engagement_metrics"].__setitem__("views", 9999)),
        ("proj_bt_views_str", lambda d: d["benchmark_template"]["engagement_metrics"].__setitem__("views", "10000")),
        ("proj_bt_views_bool", lambda d: d["benchmark_template"]["engagement_metrics"].__setitem__("views", True)),
        ("proj_bt_views_none", lambda d: d["benchmark_template"]["engagement_metrics"].__setitem__("views", None)),
        ("proj_sv_missing", lambda d: d.pop("sourcing_verification", None)),
        ("proj_sv_placeholder_url", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://example.com/offer/1")),
        ("proj_sv_search_url", lambda d: d["sourcing_verification"]["items"][0].__setitem__("overseas_hot_source_url", "https://www.amazon.com/s?k=stand")),
        ("proj_sv_shortener_url", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://bit.ly/stand")),
        ("proj_sv_cred_url", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://u:p@shop.brand-demo.com/p/1")),
        ("proj_sv_unverified", lambda d: d["sourcing_verification"]["items"][0].__setitem__("same_item_visual_match_verified", False)),
        ("proj_sv_empty_features", lambda d: d["sourcing_verification"]["items"][0].__setitem__("same_item_match_features", [])),
        ("proj_sv_missing_sku", lambda d: d["featured_items"].append("SKU_02")),
        ("proj_sv_bad_date", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_at", "yesterday")),
        ("proj_sv_bad_host_label_hyphen", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://-bad.brand-demo.com/p/1")),
        ("proj_sv_bad_host_empty_label", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://bad..brand-demo.com/p/1")),
        ("proj_sv_bad_port_high", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://shop.brand-demo.com:99999/p/1")),
        ("proj_sv_bad_port_zero", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://shop.brand-demo.com:0/p/1")),
        ("proj_sv_multilevel_search_locale", lambda d: d["sourcing_verification"]["items"][0].__setitem__("overseas_hot_source_url", "https://www.amazon.com/en/s?k=stand")),
        ("proj_sv_multilevel_search_seg", lambda d: d["sourcing_verification"]["items"][0].__setitem__("overseas_hot_source_url", "https://www.etsy.com/uk/search?q=mug")),
        ("proj_sv_multilevel_collections", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://shop.brand-demo.com/us/collections/all")),
        ("proj_sv_same_url_fragment_only", lambda d: d["sourcing_verification"]["items"][0].__setitem__("verified_product_source_url", "https://WWW.AMAZON.COM:443/dp/B0DEMOSTAND1/#dup")),
        ("proj_bt_platform_host_mismatch", lambda d: (d["benchmark_template"].__setitem__("source_platform", "tiktok"), d["benchmark_template"].__setitem__("source_url", "https://www.youtube.com/shorts/abc123def45"))),
        ("proj_bt_missing_platform", lambda d: d["benchmark_template"].__setitem__("source_platform", "")),
        ("proj_bt_multilevel_search", lambda d: d["benchmark_template"].__setitem__("source_url", "https://www.tiktok.com/en/search/video?q=stand")),
        ("proj_bt_missing", lambda d: d.pop("benchmark_template", None)),
        ("proj_mc_missing_cultural", lambda d: d["market_context"].pop("cultural_setting_details", None)),
        ("proj_mc_missing_bgm_fit", lambda d: d["market_context"].pop("bgm_cultural_fit", None)),
        ("proj_comm_empty_ad_tag", lambda d: (d["market_context"].__setitem__("is_commercial", True), d["market_context"].__setitem__("ad_disclosure_tag", ""))),
        ("proj_vo_placeholder_price", lambda d: (d["voiceover"].__setitem__("script", "Only $X.XX today."), d["voiceover"].__setitem__("char_count", len("Only $X.XX today.")), d["voiceover"].__setitem__("word_count", 3))),
        ("proj_vo_placeholder_brace", lambda d: (d["voiceover"].__setitem__("script", "Try {{brand}} now."), d["voiceover"].__setitem__("char_count", len("Try {{brand}} now.")), d["voiceover"].__setitem__("word_count", 3))),
        ("proj_vo_wpm_en_over_145", lambda d: (d["voiceover"].__setitem__("script", " ".join(["word"] * 13)), d["voiceover"].__setitem__("char_count", len(" ".join(["word"] * 13))), d["voiceover"].__setitem__("word_count", 13), d["voiceover"].__setitem__("available_vo_s", 4.8))),
        ("proj_vo_wpm_es_over_155", lambda d: (d["market_context"].__setitem__("language_locale", "es-MX"), d["voiceover"].__setitem__("script", " ".join(["hola"] * 13)), d["voiceover"].__setitem__("char_count", len(" ".join(["hola"] * 13))), d["voiceover"].__setitem__("word_count", 13), d["voiceover"].__setitem__("available_vo_s", 4.8))),
        ("proj_missing_kf_est_cost", lambda d: d["keyframes"][0].pop("est_cost", None)),
        ("proj_missing_vid_est_cost", lambda d: d["videos"][0].pop("est_cost", None)),
    ]
    for name, mutator in proj_muts:
        bad_p = _make_valid_project_sb()
        mutator(bad_p)
        p_errs: list[str] = []
        validate_skill._validate_storyboard(bad_p, p_errs, [], mode="project")
        _check(p_cnt, len(p_errs) > 0, f"project storyboard failed to catch '{name}'")

    # Project-mode positive edge cases: approved single-model exception & es-* 150 WPM
    proj_exc = _make_valid_project_sb()
    proj_exc["videos"][0]["preferred_model"] = "veo_3_1_lite_fl2v"
    proj_exc["videos"][0]["single_model_exception_approved"] = True
    proj_exc["videos"][0]["single_model_exception_reason"] = "Safety fallback after 2 consecutive policy blocks."
    e_exc: list[str] = []
    validate_skill._validate_storyboard(proj_exc, e_exc, [], mode="project")
    _check(p_cnt, not e_exc, f"Approved single-model exception should pass: {e_exc}")

    proj_es_ok = _make_valid_project_sb()
    proj_es_ok["market_context"]["language_locale"] = "es-MX"
    es_txt = " ".join(["hola"] * 12)  # 12 words in 4.8s = 150 WPM <= 155
    proj_es_ok["voiceover"]["script"] = es_txt
    proj_es_ok["voiceover"]["char_count"] = len(es_txt)
    proj_es_ok["voiceover"]["word_count"] = 12
    proj_es_ok["voiceover"]["available_vo_s"] = 4.8
    e_es: list[str] = []
    validate_skill._validate_storyboard(proj_es_ok, e_es, [], mode="project")
    _check(p_cnt, not e_es, f"es-MX 150 WPM should pass (<=155): {e_es}")

    # Both-mode storyboard hardening
    both_muts: list[tuple[str, callable]] = [
        ("mc_non_dict_none", lambda d: d.__setitem__("market_context", None)),
        ("mc_non_dict_list", lambda d: d.__setitem__("market_context", ["US"])),
        ("cold_contradicts_heat", lambda d: (d["benchmark_template"].__setitem__("cold_sku_swap_candidate", True), d["benchmark_template"].__setitem__("heat_verified", True))),
        ("cold_contradicts_pass", lambda d: (d["benchmark_template"].__setitem__("cold_sku_swap_candidate", True), d["benchmark_template"].__setitem__("suitability_status", "PASS"))),
        ("empty_video_id", lambda d: d["videos"][0].__setitem__("id", "  ")),
        ("dup_video_id", lambda d: d["videos"].append(copy.deepcopy(d["videos"][0]))),
        ("single_model_lock_str", lambda d: d.__setitem__("single_model_lock", "true")),
        ("upscale_plan_non_dict", lambda d: d.__setitem__("upscale_plan", "none")),
        ("upscale_plan_bad_mode", lambda d: d["upscale_plan"].__setitem__("mode", "magic_4k")),
        ("upscale_plan_bad_override", lambda d: d["upscale_plan"].__setitem__("approved_native_hd_override", "false")),
        ("upscale_plan_neg_cost", lambda d: d["upscale_plan"].__setitem__("est_cost", -0.1)),
        ("upscale_plan_neg_v2a", lambda d: d["upscale_plan"].__setitem__("v2a_est", -0.05)),
        ("native_hd_1080p_unapproved", lambda d: d["videos"][0].__setitem__("resolution", "1080p")),
        ("native_hd_4k_unapproved", lambda d: d["videos"][0].__setitem__("resolution", "4K")),
        ("fl2v_flash_keyframe", lambda d: d["videos"][0].__setitem__("preferred_model", "kling_flash_keyframe")),
        ("fl2v_flash_reference", lambda d: d["videos"][0].__setitem__("model", "seedance-flash-reference")),
        ("vo_whitespace_script", lambda d: (d["voiceover"].__setitem__("script", "   "), d["voiceover"].__setitem__("char_count", 3))),
        ("vo_1word_bypass", lambda d: (d["voiceover"].__setitem__("script", "Hi"), d["voiceover"].__setitem__("char_count", 2), d["voiceover"].__setitem__("word_count", 5))),
    ]
    for name, mutator in both_muts:
        bad_b = copy.deepcopy(sb)
        mutator(bad_b)
        b_errs: list[str] = []
        validate_skill._validate_storyboard(bad_b, b_errs, [], mode="template")
        _check(p_cnt, len(b_errs) > 0, f"template storyboard failed to catch '{name}'")

    # Approved native HD & CJK/Thai VO word_count pass cleanly
    sb_hd_ok = copy.deepcopy(sb)
    sb_hd_ok["upscale_plan"]["mode"] = "approved_native_hd"
    sb_hd_ok["upscale_plan"]["approved_native_hd_override"] = True
    sb_hd_ok["videos"][0]["resolution"] = "1080P"
    e_hd: list[str] = []
    validate_skill._validate_storyboard(sb_hd_ok, e_hd, [], mode="template")
    _check(p_cnt, not e_hd, f"Approved native 1080P override should pass: {e_hd}")

    sb_cjk = copy.deepcopy(sb)
    cjk_txt = "单手开合稳固支架"
    sb_cjk["voiceover"]["script"] = cjk_txt
    sb_cjk["voiceover"]["char_count"] = len(cjk_txt)
    sb_cjk["voiceover"]["word_count"] = 4
    e_cjk: list[str] = []
    validate_skill._validate_storyboard(sb_cjk, e_cjk, [], mode="template")
    _check(p_cnt, not e_cjk, f"CJK voiceover word_count should pass cleanly: {e_cjk}")

    # Assembly overlay placeholder check in project mode (allow_post_exec=True)
    asm_ph = copy.deepcopy(tmpl)
    asm_ph["overlays"][0]["text"] = "Now {{price}}!"
    e_ph: list[str] = []
    validate_skill._validate_assembly(asm_ph, e_ph, [], allow_post_exec=True)
    _check(p_cnt, any("placeholder" in e.lower() for e in e_ph), f"Enabled overlay placeholder not caught: {e_ph}")
    asm_ph_off = copy.deepcopy(tmpl)
    asm_ph_off["overlays"][1]["headline"] = "{{placeholder}}"
    e_ph_off: list[str] = []
    validate_skill._validate_assembly(asm_ph_off, e_ph_off, [], allow_post_exec=True)
    _check(p_cnt, not e_ph_off, f"Disabled overlay placeholder should be ignored: {e_ph_off}")

    # AI clip trim bounds + dangling storyboard_video_id + path-stem fallback + 2-file bundle cross-check
    asm_dangling = copy.deepcopy(tmpl)
    asm_dangling["segments"][0]["storyboard_video_id"] = "V99_missing"
    e_dang: list[str] = []
    validate_skill._validate_storyboard_assembly_consistency(sb, asm_dangling, postprod_kit.analyze_assembly_spec(asm_dangling), e_dang)
    _check(p_cnt, any("V99_missing" in e for e in e_dang), f"Dangling storyboard_video_id not caught: {e_dang}")

    asm_overtrim = copy.deepcopy(tmpl)
    asm_overtrim["segments"][0]["in_s"] = 2.0  # 2.0 + 2.5 = 4.5 > 4.0
    e_ot: list[str] = []
    validate_skill._validate_storyboard_assembly_consistency(sb, asm_overtrim, postprod_kit.analyze_assembly_spec(asm_overtrim), e_ot)
    _check(p_cnt, any("exceeds storyboard video" in e for e in e_ot), f"ai_clip over-trim via storyboard_video_id not caught: {e_ot}")

    asm_stem = copy.deepcopy(tmpl)
    asm_stem["segments"][0].pop("storyboard_video_id", None)
    asm_stem["segments"][0]["in_s"] = 2.0
    e_stem: list[str] = []
    validate_skill._validate_storyboard_assembly_consistency(sb, asm_stem, postprod_kit.analyze_assembly_spec(asm_stem), e_stem)
    _check(p_cnt, any("exceeds storyboard video" in e for e in e_stem), f"ai_clip over-trim via stem fallback not caught: {e_stem}")

    with tempfile.TemporaryDirectory() as bdl_tmp_s:
        bdl_tmp = Path(bdl_tmp_s)
        sb_fp = bdl_tmp / "sb.json"
        asm_fp = bdl_tmp / "asm.json"
        sb_fp.write_text(json.dumps(proj_ok), encoding="utf-8")
        asm_fp.write_text(json.dumps(asm_overtrim), encoding="utf-8")
        rc_bdl = validate_skill._validate_project_bundle([("storyboard", sb_fp), ("spec", asm_fp)], "project")
        _check(p_cnt, rc_bdl == 1, "2-file bundle (storyboard+spec) must fail on ai_clip over-trim")

    # trigger_suite: require >=2 positive ai-video-production & disallow negative -> ai-video-production (array & string compat)
    ts_bad_neg = copy.deepcopy(ts_data)
    next(x for x in ts_bad_neg if x.get("category") == "negative")["expected_route"] = ["ai-video-production"]
    e_ts_neg: list[str] = []
    validate_skill._validate_trigger_suite(ts_bad_neg, e_ts_neg)
    _check(p_cnt, any("negative case must not route" in e for e in e_ts_neg), f"negative->avp not caught: {e_ts_neg}")

    ts_one_pos = copy.deepcopy(ts_data)
    pos_avp_items = [
        x for x in ts_one_pos
        if x.get("category") == "positive"
        and validate_skill.normalize_expected_route(x.get("expected_route"))[0] == frozenset({"ai-video-production"})
    ]
    for item in pos_avp_items[:-1]:
        item["expected_route"] = "both"
    e_ts_pos: list[str] = []
    validate_skill._validate_trigger_suite(ts_one_pos, e_ts_pos)
    _check(p_cnt, any("at least 2 positive" in e for e in e_ts_pos), f"<2 positive avp cases not caught: {e_ts_pos}")

    # Unified frozenset normalization: legacy string compat + strict malformed route rejection
    _check(p_cnt, validate_skill.normalize_expected_route("both")[0] == frozenset({"ai-video-production", "private-ops"}), "both alias failed")
    _check(p_cnt, validate_skill.normalize_expected_route("both_private_video")[0] == frozenset({"ai-video-production", "private-ops"}), "both_private_video alias failed")
    _check(p_cnt, validate_skill.normalize_expected_route("none")[0] == frozenset(), "none str failed")
    _check(p_cnt, validate_skill.normalize_expected_route(["none"])[0] == frozenset(), "none array failed")
    for bad_r in ([], "", ["ai-video-production", "ai-video-production"], ["unknown-skill"], ["none", "ai-video-production"], [["ai-video-production"]], [123], [True], 42, None, ["both"]):
        nr, nerr = validate_skill.normalize_expected_route(bad_r)
        _check(p_cnt, nr is None and nerr is not None, f"Malformed route {bad_r!r} was not rejected")

    # evals/ leakage scan covers top-level evals.json & trigger_suite.json while skipping evals/runs/**
    with tempfile.TemporaryDirectory() as lk_tmp_s:
        lk_tmp = Path(lk_tmp_s)
        shutil.copytree(REPO_ROOT / "skill", lk_tmp / "skill")
        shutil.copytree(REPO_ROOT / "evals", lk_tmp / "evals")
        # Historical log in evals/runs/** must NOT be flagged
        runs_dir = lk_tmp / "evals" / "runs" / "legacy_run"
        runs_dir.mkdir(parents=True, exist_ok=True)
        (runs_dir / "old_log.json").write_text('{"path": "' + 'C:' + '/' + 'Users' + '/old/host/file.txt"}', encoding="utf-8")
        lk_clean_e, _ = validate_skill.validate_repo(lk_tmp)
        _check(p_cnt, not lk_clean_e, f"evals/runs/** must NOT trigger leakage errors: {lk_clean_e}")
        # Secret in top-level trigger_suite.json MUST be flagged
        ts_lk = json.loads((lk_tmp / "evals" / "trigger_suite.json").read_text(encoding="utf-8"))
        ts_lk[0]["prompt"] += " " + "C:" + "\\Users\\leakage_user\\secret.txt"
        (lk_tmp / "evals" / "trigger_suite.json").write_text(json.dumps(ts_lk, ensure_ascii=False), encoding="utf-8")
        lk_bad_e, _ = validate_skill.validate_repo(lk_tmp)
        _check(p_cnt, any("trigger_suite.json" in e for e in lk_bad_e), f"Leak in top-level trigger_suite.json not caught: {lk_bad_e}")
        # Restore trigger_suite.json before subsequent tests
        shutil.copyfile(REPO_ROOT / "evals" / "trigger_suite.json", lk_tmp / "evals" / "trigger_suite.json")

        # S1-5 + R2 C09/P1-10: PROCESS_LEAK_RE / FORBIDDEN_BRAND_RE masking, expanded source scan, decimal-safe prompt norm, same-name sibling guard
        (lk_tmp / "skill" / "ai-video-production" / "assets" / "templates" / "escaped_leak.json").write_text(
            '{"\\u004e\\u0065\\u006f\\u006e_key": "SYNTH_PRIVATE_VID_TERM", "brand": "Anthr' + 'opic"}\n',
            encoding="utf-8",
        )
        (lk_tmp / ".local-blocklist.txt").write_text("SYNTH_PRIVATE_VID_TERM\n", encoding="utf-8")
        lk_deep_e, _ = validate_skill.validate_repo(lk_tmp)
        proc_errs = [e for e in lk_deep_e if "Forbidden internal review term" in e and "escaped_leak.json" in e]
        brand_errs = [e for e in lk_deep_e if "Forbidden agent brand reference" in e and "escaped_leak.json" in e]
        _check(p_cnt, len(proc_errs) > 0, f"PROCESS_LEAK_RE JSON key escape missed: {lk_deep_e}")
        _check(p_cnt, all(("Ne" + "on").lower() not in e.lower() for e in proc_errs), f"PROCESS_LEAK_RE error must mask matched term: {proc_errs}")
        _check(p_cnt, len(brand_errs) > 0, f"FORBIDDEN_BRAND_RE JSON value missed: {lk_deep_e}")
        _check(p_cnt, all(("Anthr" + "opic").lower() not in e.lower() for e in brand_errs), f"FORBIDDEN_BRAND_RE error must mask matched term: {brand_errs}")
        _check(p_cnt, any("Blocked private term" in e and "escaped_leak.json" in e for e in lk_deep_e), f"Blocklist JSON value deep scan missed: {lk_deep_e}")
        (lk_tmp / "skill" / "ai-video-production" / "assets" / "templates" / "escaped_leak.json").unlink()
        (lk_tmp / ".local-blocklist.txt").unlink()

        injected_terms = [
            "As" + "tra",
            "Co" + "dex CLI",
            "Gem" + "ini 4",
            "Antig" + "ravity",
        ]
        readme_lk_fp = lk_tmp / "README.md"
        readme_lk_fp.write_text("# Demo\n" + " / ".join(injected_terms) + "\n", encoding="utf-8")
        readme_lk_e, _ = validate_skill.validate_repo(lk_tmp)
        readme_proc_e = [e for e in readme_lk_e if "Forbidden internal review term" in e and "README.md" in e]
        _check(p_cnt, len(readme_proc_e) >= 4, f"README.md model/client leak injection missed: {readme_lk_e}")
        _check(
            p_cnt,
            all(tok.lower() not in e.lower() for e in readme_proc_e for tok in injected_terms),
            f"README.md leak errors must mask raw terms: {readme_proc_e}",
        )
        readme_lk_fp.unlink()

        # Rejected illegal capability_ids & anchor_refs must mask raw input (zero raw echo)
        ts_mask_case = copy.deepcopy(ts_data)
        ts_mask_case[pub_case_idx]["capability_ids"] = ["secret_private_cap_999"]
        ts_mask_case[pub_case_idx]["anchor_refs"] = ["references/secret-internal-runbook.md"]
        mask_ts_errs: list[str] = []
        validate_skill._validate_trigger_suite(ts_mask_case, mask_ts_errs)
        _check(p_cnt, len(mask_ts_errs) >= 2, f"Illegal cap/anchor not rejected: {mask_ts_errs}")
        _check(
            p_cnt,
            all("secret_private_cap_999" not in e and "secret-internal-runbook" not in e for e in mask_ts_errs),
            f"Rejected capability_ids/anchor_refs must be masked without raw echo: {mask_ts_errs}",
        )

        # Decimal-safe prompt normalization: 168h vs 16.8h must NOT collide
        _check(
            p_cnt,
            validate_skill.normalize_trigger_prompt("检查 168h 保鲜窗。") != validate_skill.normalize_trigger_prompt("检查 16.8h 保鲜窗。"),
            "normalize_trigger_prompt must preserve decimal points (168h != 16.8h)",
        )
        _check(
            p_cnt,
            validate_skill.trigger_prompt_sha256("168h") != validate_skill.trigger_prompt_sha256("16.8h"),
            "trigger_prompt_sha256 must not collide on 168h vs 16.8h",
        )
        ts_dup_prompt = copy.deepcopy(ts_data)
        ts_dup_prompt[1]["prompt"] = ts_dup_prompt[0]["prompt"] + "  "
        dup_p_errs: list[str] = []
        validate_skill._validate_trigger_suite(ts_dup_prompt, dup_p_errs)
        _check(p_cnt, any("duplicate normalized prompt" in e for e in dup_p_errs), f"Duplicate normalized prompt not caught: {dup_p_errs}")

        # Same-name sibling dir must NOT override self skill_dir mapping
        fake_self_sib = lk_tmp / "fake_sib" / "ai-video-production"
        fake_self_sib.mkdir(parents=True, exist_ok=True)
        (fake_self_sib / "SKILL.md").write_text("# empty stub without anchors\n", encoding="utf-8")
        same_sib_errs: list[str] = []
        validate_skill._validate_trigger_suite(
            ts_data,
            same_sib_errs,
            skill_dir=lk_tmp / "skill" / "ai-video-production",
            sibling_skill_dirs=[fake_self_sib],
        )
        _check(p_cnt, not same_sib_errs, f"Same-name sibling dir overwrote self skill mapping: {same_sib_errs}")
        shutil.rmtree(lk_tmp / "fake_sib")

        # Expanded publishable source scan catches leaks in arbitrary root/subdir files while preserving evals/runs/**
        extra_pub_f = lk_tmp / "extra_public_note.md"
        extra_pub_f.write_text("Leaked token: " + "sk-" + "live_0123456789abcdef0123456789\n", encoding="utf-8")
        ext_sc_e, _ = validate_skill.validate_repo(lk_tmp)
        _check(p_cnt, any("Potential plaintext secret" in e and "extra_public_note.md" in e for e in ext_sc_e), f"Expanded scan missed root publishable file: {ext_sc_e}")
        extra_pub_f.unlink()

        # R2-BUG-P0-14: T13 explicitly covers video.sandbox_probe semantically
        t13_case = next((x for x in ts_data if x.get("id") == "E01"), None)
        _check(
            p_cnt,
            t13_case is not None
            and "video.sandbox_probe" in (t13_case.get("capability_ids") or [])
            and ("沙盒" in str(t13_case.get("prompt", "")) or "sandbox" in str(t13_case.get("prompt", "")).lower())
            and any("video.sandbox_probe" in c for c in (t13_case.get("must_include_concepts") or [])),
            f"T13 must semantically back video.sandbox_probe in prompt and must_include_concepts: {t13_case}",
        )

        sib_ov = lk_tmp / "sib_ov"
        sib_ov.mkdir()
        shared_clause = "This deliberately duplicated guidance paragraph exceeds eighty characters for video overlap verification."
        (sib_ov / "doc.md").write_text("Header. " + shared_clause + " Tail.\n", encoding="utf-8")
        (lk_tmp / "skill" / "ai-video-production" / "references" / "dup_ov.md").write_text("Start. " + shared_clause + " End.\n", encoding="utf-8")
        ov_errs, _ = validate_skill.validate_repo(lk_tmp, check_overlap_dirs=[sib_ov])
        _check(p_cnt, any("Overlap" in e and "dup_ov.md" in e for e in ov_errs), f"Body prose overlap not blocked: {ov_errs}")
        ov_empty_e, _ = validate_skill.validate_repo(lk_tmp, check_overlap_dirs=[])
        _check(p_cnt, any("--check-overlap" in e for e in ov_empty_e), f"Empty --check-overlap must error: {ov_empty_e}")
        ov_miss_e, _ = validate_skill.validate_repo(lk_tmp, check_overlap_dirs=[lk_tmp / "no_such_dir"])
        _check(p_cnt, any("does not exist" in e for e in ov_miss_e), f"Missing --check-overlap target must error: {ov_miss_e}")
        (lk_tmp / "skill" / "ai-video-production" / "references" / "dup_ov.md").unlink()

        # S14 + S20: relative-path JSON cache key prevents same-basename overwrite/skip
        sub_json_dir = lk_tmp / "skill" / "ai-video-production" / "assets" / "nested_dup"
        sub_json_dir.mkdir(parents=True, exist_ok=True)
        (sub_json_dir / "evals.json").write_text('{"note": "\\u004e\\u0065\\u006f\\u006e_hidden_dup"}\n', encoding="utf-8")
        dup_json_e, _ = validate_skill.validate_repo(lk_tmp)
        _check(p_cnt, any("nested_dup/evals.json" in e for e in dup_json_e), f"Same-basename JSON in subdir must not collide with evals/evals.json: {dup_json_e}")
        shutil.rmtree(sub_json_dir)

        # S14 + S20: overlap advisory-first must NOT suppress later blocking hit; no raw snippet echo; strict UTF-8
        sib_prio = lk_tmp / "sib_prio"
        sib_prio.mkdir()
        generic_safety_line = "Never store any plaintext secret or API key in source files; zero-dependency runtime enforced across all scripts."
        sensitive_body_copy = "UNIQUE_BODY_PROSE_SECRET_MARKER_99123 duplicated across two manuals exceeding eighty characters for strict blocking test."
        (sib_prio / "guide.md").write_text(f"{generic_safety_line}\n\n{sensitive_body_copy}\n", encoding="utf-8")
        prio_target = lk_tmp / "skill" / "ai-video-production" / "references" / "prio_ov.md"
        prio_target.write_text(f"{generic_safety_line}\n\n{sensitive_body_copy}\n", encoding="utf-8")
        pr_blk, pr_adv = validate_skill.classify_text_overlap(lk_tmp / "skill" / "ai-video-production", [sib_prio])
        _check(p_cnt, len(pr_blk) == 1 and len(pr_adv) == 0, f"Blocking overlap must override earlier advisory hit on same pair: blk={pr_blk} adv={pr_adv}")
        _check(p_cnt, "UNIQUE_BODY_PROSE_SECRET_MARKER_99123" not in pr_blk[0] and str(sib_prio.resolve()) not in pr_blk[0], f"Overlap message must not echo raw snippet or host path: {pr_blk[0]}")
        prio_target.unlink()

        (sib_prio / "bad_utf8.md").write_bytes(b"\xff\xfeinvalid utf8 bytes")
        utf_blk, _ = validate_skill.classify_text_overlap(lk_tmp / "skill" / "ai-video-production", [sib_prio])
        _check(p_cnt, any("UTF-8 decode error" in e for e in utf_blk), f"Invalid UTF-8 in sibling file must fail instead of errors='ignore': {utf_blk}")

        # S20: local blocklist preserves #hashtag entries while skipping '# ' comments
        (lk_tmp / ".local-blocklist.txt").write_text("# header comment\n## section\n#SecretTag999\n", encoding="utf-8")
        bl_pat = validate_skill.load_local_blocklist(lk_tmp)
        _check(p_cnt, bl_pat is not None and bool(bl_pat.search("found #SecretTag999 here")) and not bool(bl_pat.search("header comment")), "Blocklist must keep #tag terms and skip '# ' comments")
        (lk_tmp / ".local-blocklist.txt").unlink()

        # S20: target repo must load its own postprod_kit.py (no silent fallback when missing or broken)
        target_kit_fp = lk_tmp / "skill" / "ai-video-production" / "scripts" / "postprod_kit.py"
        orig_kit_bytes = target_kit_fp.read_bytes()
        target_kit_fp.unlink()
        miss_kit_e, _ = validate_skill.validate_repo(lk_tmp)
        _check(p_cnt, any("Missing required target script" in e for e in miss_kit_e), f"Missing target postprod_kit.py must fail validate_repo: {miss_kit_e}")
        target_kit_fp.write_text("def broken(:\n", encoding="utf-8")
        bad_kit_e, _ = validate_skill.validate_repo(lk_tmp)
        _check(p_cnt, any("Failed to load target" in e for e in bad_kit_e), f"Broken target postprod_kit.py must fail validate_repo: {bad_kit_e}")
        target_kit_fp.write_bytes(orig_kit_bytes)

        # S20: dead unused constants removed
        _check(p_cnt, not hasattr(validate_skill, "REQUIRED_COMPLIANCE_KEYS") and not hasattr(validate_skill, "VALID_TRIGGER_ROUTES"), "Dead constants REQUIRED_COMPLIANCE_KEYS / VALID_TRIGGER_ROUTES should be removed")

    # CODE-08 Suite A checks: unconditional still_card, source_type enum, CTA backdrop_scrim, 390x844 vs 780x1688
    sc_no_ex_11 = copy.deepcopy(pdp)
    sc_no_ex_11.pop("static_exempt_ranges", None)
    _check(p_cnt, postprod_kit.analyze_assembly_spec(sc_no_ex_11)["valid"] is False, "1.1 still_card without static_exempt_ranges must fail")

    sc_no_ex_10 = copy.deepcopy(legacy)
    sc_no_ex_10["segments"][1] = {
        "seg_id": "SEG_02_CARD",
        "source_type": "still_card",
        "path": "assets/cards/end.png",
        "in_s": 0.0,
        "dur_s": 3.0,
        "speed": 1.0,
        "transition_in": "hard_cut_0f",
    }
    sc10_res = postprod_kit.analyze_assembly_spec(sc_no_ex_10)
    _check(p_cnt, sc10_res["valid"] is True and any("static_exempt_ranges" in w for w in sc10_res["warnings"]), f"1.0 still_card w/o exempt should warn only: {sc10_res}")

    sc_no_ex_blend = copy.deepcopy(sc_no_ex_11)
    sc_no_ex_blend["segments"][1]["transition_in"] = "blend_4f_dark_to_light"
    _check(p_cnt, postprod_kit.analyze_assembly_spec(sc_no_ex_blend)["valid"] is False, "Unconditional still_card with blend must fail")

    sc_two = copy.deepcopy(pdp)
    sc_two["segments"].append({
        "seg_id": "SEG_03_CARD",
        "source_type": "end_card",
        "path": "assets/cards/end2.png",
        "in_s": 0.0,
        "dur_s": 1.5,
        "speed": 1.0,
        "transition_in": "hard_cut_0f",
    })
    _check(p_cnt, postprod_kit.analyze_assembly_spec(sc_two)["valid"] is False, "Multiple static cards must fail")

    sc_first = copy.deepcopy(pdp)
    sc_first["segments"][0]["source_type"] = "title_card"
    _check(p_cnt, postprod_kit.analyze_assembly_spec(sc_first)["valid"] is False, "Non-terminal static card at idx 0 must fail")

    # source_type enum (required in 1.1, optional in 1.0, excludes ken_burns)
    st_kb_11 = copy.deepcopy(tmpl)
    st_kb_11["segments"][0]["source_type"] = "ken_burns"
    _check(p_cnt, postprod_kit.analyze_assembly_spec(st_kb_11)["valid"] is False, "1.1 ken_burns source_type must fail")
    st_miss_11 = copy.deepcopy(tmpl)
    st_miss_11["segments"][0].pop("source_type", None)
    _check(p_cnt, postprod_kit.analyze_assembly_spec(st_miss_11)["valid"] is False, "1.1 missing source_type must fail")
    st_miss_10 = copy.deepcopy(legacy)
    st_miss_10["segments"][0].pop("source_type", None)
    _check(p_cnt, postprod_kit.analyze_assembly_spec(st_miss_10)["valid"] is True, "1.0 missing source_type must remain valid")
    st_kb_10 = copy.deepcopy(legacy)
    st_kb_10["segments"][0]["source_type"] = "ken_burns"
    _check(p_cnt, postprod_kit.analyze_assembly_spec(st_kb_10)["valid"] is False, "1.0 invalid source_type ken_burns must fail")

    # CTA backdrop_scrim checks
    cta_no_scrim_11 = copy.deepcopy(tmpl)
    cta_no_scrim_11["overlays"][1]["enabled"] = True
    cta_no_scrim_11["overlays"][1].pop("backdrop_scrim", None)
    _check(p_cnt, postprod_kit.analyze_assembly_spec(cta_no_scrim_11)["valid"] is False, "1.1 enabled CTA without backdrop_scrim must fail")

    cta_low_op_11 = copy.deepcopy(tmpl)
    cta_low_op_11["overlays"][1]["enabled"] = True
    cta_low_op_11["overlays"][1]["backdrop_scrim"] = {"enabled": True, "opacity": 0.4}
    _check(p_cnt, postprod_kit.analyze_assembly_spec(cta_low_op_11)["valid"] is False, "1.1 CTA backdrop_scrim opacity 0.4 must fail")

    cta_str_scrim_11 = copy.deepcopy(tmpl)
    cta_str_scrim_11["overlays"][1]["enabled"] = True
    cta_str_scrim_11["overlays"][1]["backdrop_scrim"] = "rgba(0,0,0,0.72)"
    _check(p_cnt, postprod_kit.analyze_assembly_spec(cta_str_scrim_11)["valid"] is True, "1.1 CTA string backdrop_scrim should pass")

    cta_no_scrim_10 = copy.deepcopy(legacy)
    cta_no_scrim_10["overlays"][1]["enabled"] = True
    cta_no_scrim_10["overlays"][1].pop("backdrop_scrim", None)
    cta10_res = postprod_kit.analyze_assembly_spec(cta_no_scrim_10)
    _check(p_cnt, cta10_res["valid"] is True and any("backdrop_scrim" in w for w in cta10_res["warnings"]), f"1.0 CTA without scrim should warn only: {cta10_res}")

    # 390x844 warning vs 780x1688 / 1170x2532 clean in analyze_assembly_spec
    wr_390 = copy.deepcopy(tmpl)
    wr_390["output"]["width"] = 390
    wr_390["output"]["height"] = 844
    wr_390["overlays"][0]["max_width_px"] = 300
    wr_390["overlays"][0]["y_px"] = 120
    wr_390["overlays"][1]["max_width_px"] = 300
    wr_390["overlays"][1]["y_px"] = 600
    wr_390_res = postprod_kit.analyze_assembly_spec(wr_390)
    _check(p_cnt, wr_390_res["valid"] is True and any("390x844" in w for w in wr_390_res["warnings"]), f"390x844 web_recording should warn only: {wr_390_res}")

    wr_780 = copy.deepcopy(tmpl)
    wr_780["output"]["width"] = 780
    wr_780["output"]["height"] = 1688
    wr_780["overlays"][0]["max_width_px"] = 620
    wr_780["overlays"][0]["y_px"] = 220
    wr_780["overlays"][1]["max_width_px"] = 620
    wr_780["overlays"][1]["y_px"] = 1200
    wr_780_res = postprod_kit.analyze_assembly_spec(wr_780)
    _check(p_cnt, wr_780_res["valid"] is True and not any("780x1688" in w for w in wr_780_res["warnings"]), f"780x1688 19.5:9 should pass cleanly without resolution warning: {wr_780_res}")

    wr_1170 = copy.deepcopy(tmpl)
    wr_1170["output"]["width"] = 1170
    wr_1170["output"]["height"] = 2532
    wr_1170["overlays"][0]["max_width_px"] = 900
    wr_1170["overlays"][1]["max_width_px"] = 900
    wr_1170_res = postprod_kit.analyze_assembly_spec(wr_1170)
    _check(p_cnt, wr_1170_res["valid"] is True and not any("1170x2532" in w for w in wr_1170_res["warnings"]), f"1170x2532 19.5:9 should pass cleanly without resolution warning: {wr_1170_res}")

    # Item 12 & 13: screen_rec profile, A/B/C UNDERPOWERED_MODEL_FOR_TASK, STALE_OR_MISSING_LIVE_MODEL_PROBE
    sr_spec = copy.deepcopy(tmpl)
    sr_spec["motion_profile"] = "screen_rec"
    _check(p_cnt, postprod_kit.analyze_assembly_spec(sr_spec)["valid"] is True, "motion_profile='screen_rec' must pass analyze_assembly_spec")

    under_a = copy.deepcopy(tmpl)
    under_a["primary_video_model"] = "minimax-h3/image-to-video"
    under_a["complexity_flags"] = ["precision_latch", "magnetic_mount"]
    res_under_a = postprod_kit.analyze_assembly_spec(under_a)
    _check(
        p_cnt,
        res_under_a["valid"] is False and any("UNDERPOWERED_MODEL_FOR_TASK" in e for e in res_under_a["errors"]),
        f"Tier A flags on low-capability model must fail UNDERPOWERED_MODEL_FOR_TASK: {res_under_a}",
    )

    ok_a = copy.deepcopy(under_a)
    ok_a["primary_video_model"] = "kling-4.0/keyframe-to-video"
    _check(p_cnt, postprod_kit.analyze_assembly_spec(ok_a)["valid"] is True, "Tier A flags on flagship model must pass")

    ok_nonai_c = copy.deepcopy(tmpl)
    ok_nonai_c["primary_video_model"] = "screen_rec"
    ok_nonai_c["task_tier"] = "C"
    ok_nonai_c["complexity_flags"] = ["multi_step_disassembly"]
    _check(p_cnt, postprod_kit.analyze_assembly_spec(ok_nonai_c)["valid"] is True, "Tier C on non-AI screen_rec must pass")

    bad_c_ai = copy.deepcopy(ok_nonai_c)
    bad_c_ai["primary_video_model"] = "kling-4.0/keyframe-to-video"
    res_bad_c = postprod_kit.analyze_assembly_spec(bad_c_ai)
    _check(
        p_cnt,
        res_bad_c["valid"] is False and any("UNDERPOWERED_MODEL_FOR_TASK" in e for e in res_bad_c["errors"]),
        f"task_tier='C' on AI video without allow_tier_c_ai_video must fail: {res_bad_c}",
    )

    miss_probe = copy.deepcopy(tmpl)
    miss_probe["primary_video_model"] = "kling-4.0/keyframe-to-video"
    miss_probe["require_live_model_probe"] = True
    res_mp = postprod_kit.analyze_assembly_spec(miss_probe)
    _check(
        p_cnt,
        res_mp["valid"] is False and any("STALE_OR_MISSING_LIVE_MODEL_PROBE" in e for e in res_mp["errors"]),
        f"Missing required live_model_probe must fail STALE_OR_MISSING_LIVE_MODEL_PROBE: {res_mp}",
    )

    import datetime as _dt
    stale_probe = copy.deepcopy(miss_probe)
    stale_probe["live_model_probe"] = {
        "probed_at": (_dt.datetime.now(_dt.timezone.utc) - _dt.timedelta(hours=30)).isoformat(),
        "models": [{"id": "kling-4.0/keyframe-to-video", "available": True}],
    }
    res_sp = postprod_kit.analyze_assembly_spec(stale_probe)
    _check(
        p_cnt,
        res_sp["valid"] is False and any("STALE_OR_MISSING_LIVE_MODEL_PROBE" in e for e in res_sp["errors"]),
        f"Stale (>24h) live_model_probe must fail STALE_OR_MISSING_LIVE_MODEL_PROBE: {res_sp}",
    )

    unlisted_probe = copy.deepcopy(miss_probe)
    unlisted_probe["live_model_probe"] = {
        "probed_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "models": [{"id": "happywan/video-prime", "available": True}],
    }
    res_up = postprod_kit.analyze_assembly_spec(unlisted_probe)
    _check(
        p_cnt,
        res_up["valid"] is False and any("STALE_OR_MISSING_LIVE_MODEL_PROBE" in e for e in res_up["errors"]),
        f"Chosen model absent from live catalog must fail STALE_OR_MISSING_LIVE_MODEL_PROBE: {res_up}",
    )

    fresh_probe = copy.deepcopy(miss_probe)
    fresh_probe["live_model_probe"] = {
        "probed_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
        "models": [{"id": "kling-4.0/keyframe-to-video", "available": True}],
    }
    _check(p_cnt, postprod_kit.analyze_assembly_spec(fresh_probe)["valid"] is True, "Fresh live_model_probe listing chosen model must pass")

    with tempfile.TemporaryDirectory() as td_probe:
        probe_file = Path(td_probe) / "live_model_probe.json"
        probe_file.write_text(
            json.dumps(
                {
                    "probed_at": _dt.datetime.now(_dt.timezone.utc).isoformat(),
                    "models": {
                        "kling-4.0/keyframe-to-video": "available",
                        "bytedance/seedance-2-6-flash": "unavailable",
                    },
                }
            ),
            encoding="utf-8",
        )
        file_probe_ok = copy.deepcopy(miss_probe)
        file_probe_ok["live_model_probe_path"] = str(probe_file)
        _check(
            p_cnt,
            postprod_kit.analyze_assembly_spec(file_probe_ok)["valid"] is True,
            f"live_model_probe_path file pointing to fresh probe must pass: {postprod_kit.analyze_assembly_spec(file_probe_ok)}",
        )
        file_probe_unavail = copy.deepcopy(file_probe_ok)
        file_probe_unavail["primary_video_model"] = "bytedance/seedance-2-6-flash"
        res_fpu = postprod_kit.analyze_assembly_spec(file_probe_unavail)
        _check(
            p_cnt,
            res_fpu["valid"] is False and any("STALE_OR_MISSING_LIVE_MODEL_PROBE" in e for e in res_fpu["errors"]),
            f"String status 'unavailable' in dict live_model_probe_path must fail: {res_fpu}",
        )

    manual_no_real = copy.deepcopy(tmpl)
    manual_no_real["primary_video_model"] = "kling-4.0/keyframe-to-video"
    manual_no_real["complexity_flags"] = ["manual_clip_threading"]
    res_mnr = postprod_kit.analyze_assembly_spec(manual_no_real)
    _check(
        p_cnt,
        res_mnr["valid"] is False and any("UNDERPOWERED_MODEL_FOR_TASK" in e for e in res_mnr["errors"]),
        f"Strong manual physical demo without real human footage must fail even on flagship AI video: {res_mnr}",
    )
    manual_with_real = copy.deepcopy(manual_no_real)
    manual_with_real["has_real_human_footage"] = True
    _check(p_cnt, postprod_kit.analyze_assembly_spec(manual_with_real)["valid"] is True, "Strong manual demo with real human footage must pass")

    counters["passed"] += p_cnt[0]
    print(f"  PASS: Suite A ({p_cnt[0]} assertions verified).")


def _write_synth_mp4(
    out_path: Path,
    *,
    width: int,
    height: int,
    fps: int,
    total_frames: int,
    motion_mode: str,
    static_after_frame: int | None = None,
    static_window: tuple[int, int] | None = None,
    luma_val: int = 24,
    audio_amp: float | None = None,
    audio_channels: int = 2,
    audio_silence: bool = False,
    audio_dur_s: float | None = None,
    audio_start_pts_s: float = 0.0,
    start_pts_offset: int = 0,
    video_codec: str = "mpeg4",
) -> None:
    import av  # type: ignore
    import numpy as np  # type: ignore

    layout = "mono" if audio_channels == 1 else "stereo"
    container = av.open(str(out_path), mode="w")
    try:
        vs = container.add_stream(video_codec, rate=fps)
        vs.width = width
        vs.height = height
        vs.pix_fmt = "yuv420p"

        astream = None
        if audio_amp is not None or audio_silence:
            astream = container.add_stream("aac", rate=48000, layout=layout)

        for idx in range(total_frames):
            src_idx = idx
            if motion_mode == "dup_24_to_30":
                src_idx = (idx // 5) * 4 + min(idx % 5, 3)
            if static_after_frame is not None and idx >= static_after_frame:
                src_idx = static_after_frame
            if static_window is not None and static_window[0] <= idx <= static_window[1]:
                src_idx = static_window[0]

            arr = np.full((height, width, 3), luma_val, dtype=np.uint8)
            if motion_mode != "flat_dark":
                x = (src_idx * 7) % max(1, width - 36)
                y = (src_idx * 5) % max(1, height - 36)
                arr[y : y + 32, x : x + 32, 0] = 230
                arr[y : y + 32, x : x + 32, 1] = 180
                arr[y : y + 32, x : x + 32, 2] = 60

            vf = av.VideoFrame.from_ndarray(arr, format="rgb24").reformat(format="yuv420p")
            vf.pts = start_pts_offset + idx
            vf.time_base = Fraction(1, fps)
            for pkt in vs.encode(vf):
                container.mux(pkt)

        for pkt in vs.encode():
            container.mux(pkt)

        if astream is not None:
            dur_s = float(audio_dur_s) if audio_dur_s is not None else max(total_frames / fps, 0.25)
            total_samples = int(round(dur_s * 48000))
            chunk = 1024
            pts = int(round(audio_start_pts_s * 48000))
            for start in range(0, total_samples, chunk):
                n = min(chunk, total_samples - start)
                if audio_silence:
                    wave = np.zeros(n, dtype=np.float32)
                else:
                    t = (np.arange(n, dtype=np.float32) + start) / 48000.0
                    # Broadband harmonic + speech-like modulation instead of pure 1 kHz sine.
                    wave = (
                        0.45 * np.sin(2.0 * math.pi * 220.0 * t)
                        + 0.30 * np.sin(2.0 * math.pi * 537.0 * t)
                        + 0.15 * np.sin(2.0 * math.pi * 1410.0 * t)
                        + 0.10 * np.sin(2.0 * math.pi * 2890.0 * t)
                    ).astype(np.float32)
                    amp = float(audio_amp or 0.0)
                    wave = wave * amp
                    if amp >= 1.0:
                        wave = np.clip(wave * 1.45, -1.0, 1.0)
                if audio_channels == 1:
                    samples_arr = wave.reshape(1, -1)
                else:
                    samples_arr = np.stack([wave, wave], axis=0)
                af = av.AudioFrame.from_ndarray(samples_arr, format="fltp", layout=layout)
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


def run_suite_b(counters: dict[str, int]) -> None:
    if importlib.util.find_spec("av") is None or importlib.util.find_spec("numpy") is None:
        print("[Suite B] SKIPPED (PyAV/NumPy not installed in this Python environment).")
        counters["skipped"] += 1
        return

    print("[Suite B] Synthesizing zero-binary temporary media fixtures via PyAV...")
    p_cnt = [0]
    with tempfile.TemporaryDirectory() as tmp:
        td = Path(tmp)

        # 1. Native 24fps moving clip + broadband audio -> PASS & honest coverage fields
        p_24 = td / "native_24.mp4"
        _write_synth_mp4(p_24, width=160, height=120, fps=24, total_frames=72, motion_mode="smooth", audio_amp=0.18)
        proc_24 = subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(p_24), "--json"], capture_output=True, text=True)
        res_24 = json.loads(proc_24.stdout)
        _check(p_cnt, proc_24.returncode == 0 and res_24["pass"] is True, f"Native 24fps should pass: {res_24}")
        _check(p_cnt, res_24["video"]["active_dup_ratio"] < 0.02, f"Unexpected dup on native 24fps: {res_24['video']}")
        _check(p_cnt, res_24["audio"]["integrated_lufs"] is not None, "Expected ebur128 integrated_lufs")
        _check(p_cnt, res_24.get("layer1_coverage_complete") is False, "Must report layer1_coverage_complete=False")
        _check(p_cnt, "checks_run" in res_24 and "checks_missing" in res_24, "Missing checks_run/checks_missing fields")

        # 2. Naive 24->30fps duplicated cadence -> FAIL active_dup_ratio > 10%
        p_dup = td / "naive_24_to_30.mp4"
        _write_synth_mp4(p_dup, width=160, height=120, fps=30, total_frames=90, motion_mode="dup_24_to_30", audio_amp=0.18)
        proc_dup = subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(p_dup), "--json"], capture_output=True, text=True)
        res_dup = json.loads(proc_dup.stdout)
        _check(p_cnt, proc_dup.returncode == 1 and res_dup["pass"] is False, f"Naive 24->30 should fail: {res_dup}")
        _check(p_cnt, res_dup["video"]["active_dup_ratio"] >= 0.15, f"Expected dup >= 15%, got {res_dup['video']}")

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
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(p_pdp), "--silent-pdp", "--json"],
            capture_output=True,
            text=True,
        )
        res_raw = json.loads(proc_raw.stdout)
        _check(p_cnt, proc_raw.returncode == 1 and res_raw["pass"] is False, f"Unexempt silent_pdp should fail: {res_raw}")

        proc_ex = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(p_pdp), "--silent-pdp", "--exempt", "12.5:15.0", "--json"],
            capture_output=True,
            text=True,
        )
        res_ex = json.loads(proc_ex.stdout)
        _check(p_cnt, proc_ex.returncode == 0 and res_ex["pass"] is True, f"Exempt silent_pdp should pass: {res_ex}")
        _check(p_cnt, res_ex["video"]["active_dup_ratio"] == 0.0 and res_ex["video"]["raw_dup_ratio"] > 0.15, f"Dup metrics mismatch: {res_ex['video']}")

        # 4. 100% exempt timeline -> FAIL INSUFFICIENT_ACTIVE_FRAMES
        proc_full_ex = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(p_pdp), "--silent-pdp", "--exempt", "0:15", "--json"],
            capture_output=True,
            text=True,
        )
        res_full_ex = json.loads(proc_full_ex.stdout)
        _check(
            p_cnt,
            proc_full_ex.returncode == 1 and res_full_ex["pass"] is False and any("INSUFFICIENT_ACTIVE_FRAMES" in e for e in res_full_ex["hard_fails"]),
            f"100% exemption must fail with INSUFFICIENT_ACTIVE_FRAMES: {res_full_ex}",
        )

        # 5. Hard-clipped stereo AND mono audio (plus no-NumPy fallback peak check) -> FAIL clipping
        p_clip = td / "clipped_stereo.mp4"
        _write_synth_mp4(p_clip, width=160, height=120, fps=24, total_frames=48, motion_mode="smooth", audio_amp=1.0, audio_channels=2)
        proc_clip = subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(p_clip), "--json"], capture_output=True, text=True)
        res_clip = json.loads(proc_clip.stdout)
        _check(p_cnt, proc_clip.returncode == 1 and res_clip["pass"] is False, f"Clipped stereo should fail: {res_clip}")

        p_mono_clip = td / "clipped_mono.mp4"
        _write_synth_mp4(p_mono_clip, width=160, height=120, fps=24, total_frames=48, motion_mode="smooth", audio_amp=1.0, audio_channels=1)
        proc_mclip = subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(p_mono_clip), "--json"], capture_output=True, text=True)
        res_mclip = json.loads(proc_mclip.stdout)
        _check(
            p_cnt,
            proc_mclip.returncode == 1 and res_mclip["pass"] is False and (res_mclip["audio"].get("sample_peak") or 0) >= 0.995,
            f"Clipped mono must be caught before stereo -3dB downmix: {res_mclip}",
        )

        # Simulated no-NumPy environment peak detection
        orig_has_mod = postprod_kit._has_mod
        with mock.patch.object(postprod_kit, "_has_mod", side_effect=lambda name: False if name == "numpy" else orig_has_mod(name)):
            res_nonp = postprod_kit._probe_with_pyav(p_mono_clip, [], False, False, "normal")
        _check(
            p_cnt,
            res_nonp["pass"] is False and (res_nonp["audio"].get("sample_peak") or 0) >= 0.995,
            f"No-NumPy fallback failed to catch mono clipping: {res_nonp}",
        )

        # 6. Pure digital-zero audio track on non-silent_pdp -> FAIL
        p_sil_aud = td / "digital_silence_audio.mp4"
        _write_synth_mp4(p_sil_aud, width=160, height=120, fps=24, total_frames=48, motion_mode="smooth", audio_silence=True)
        proc_sil = subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(p_sil_aud), "--json"], capture_output=True, text=True)
        res_sil = json.loads(proc_sil.stdout)
        _check(p_cnt, proc_sil.returncode == 1 and res_sil["pass"] is False, f"Pure digital silence audio must fail: {res_sil}")

        # 7. Exact 35-frame (1.4583s -> WARN) vs 36-frame (1.5000s -> FAIL) freeze boundary at 24fps (lossless ffv1)
        p_35 = td / "freeze_35f.mkv"
        _write_synth_mp4(
            p_35, width=160, height=120, fps=24, total_frames=432, motion_mode="smooth", static_window=(20, 54), video_codec="ffv1"
        )
        res_35 = postprod_kit._probe_with_pyav(p_35, [], True, False, "normal")
        _check(
            p_cnt,
            res_35["pass"] is True and 1.40 <= res_35["video"]["active_max_freeze_s"] < 1.50,
            f"35 identical @24fps frames should WARN only (<1.5s), got: {res_35}",
        )

        p_36 = td / "freeze_36f.mkv"
        _write_synth_mp4(
            p_36, width=160, height=120, fps=24, total_frames=432, motion_mode="smooth", static_window=(20, 55), video_codec="ffv1"
        )
        res_36 = postprod_kit._probe_with_pyav(p_36, [], True, False, "normal")
        _check(
            p_cnt,
            res_36["pass"] is False
            and res_36["video"]["active_max_freeze_s"] >= 1.50
            and any("Active freeze streak" in e for e in res_36["hard_fails"]),
            f"36 identical @24fps frames must FAIL active_freeze >=1.5s, got: {res_36}",
        )

        # 8. Non-zero initial PTS normalization
        p_pts = td / "nonzero_pts.mp4"
        _write_synth_mp4(
            p_pts,
            width=160,
            height=120,
            fps=24,
            total_frames=96,
            motion_mode="smooth",
            static_after_frame=72,
            start_pts_offset=240,
        )
        res_pts = postprod_kit._probe_with_pyav(p_pts, [(3.0, 4.0)], True, False, "normal")
        _check(
            p_cnt,
            res_pts["pass"] is True and abs(res_pts["video"]["duration_s"] - 4.0) < 0.05,
            f"Non-zero initial PTS should normalize cleanly to 0..4s: {res_pts}",
        )

        # 9. 1-frame video -> FAIL cleanly
        p_1f = td / "one_frame.mp4"
        _write_synth_mp4(p_1f, width=160, height=120, fps=24, total_frames=1, motion_mode="smooth")
        res_1f = postprod_kit._probe_with_pyav(p_1f, [], True, False, "normal")
        _check(p_cnt, res_1f["pass"] is False and res_1f["hard_fails"], f"1-frame video must fail cleanly: {res_1f}")

        # 10. --black-profile normal vs strict on dark-gray (luma=6) frame
        p_dark = td / "dark_luma6.mp4"
        _write_synth_mp4(p_dark, width=160, height=120, fps=24, total_frames=24, motion_mode="flat_dark", luma_val=6)
        res_norm = postprod_kit._probe_with_pyav(p_dark, [(0.0, 1.0)], True, False, "normal")
        res_strict = postprod_kit._probe_with_pyav(p_dark, [(0.0, 1.0)], True, False, "strict")
        _check(
            p_cnt,
            len(res_norm["video"]["black_frames_hard_s"]) == 0 and len(res_strict["video"]["black_frames_hard_s"]) > 0,
            f"Strict black profile should flag luma=6 while normal only warns: norm={res_norm['video']} strict={res_strict['video']}",
        )

        # 11. Bare --exempt cannot bypass middle-clip freeze and cannot combine with --spec
        p_mid = td / "mid_freeze.mkv"
        _write_synth_mp4(
            p_mid, width=160, height=120, fps=24, total_frames=132, motion_mode="smooth", static_window=(24, 71), video_codec="ffv1"
        )
        proc_mid = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(p_mid), "--silent-pdp", "--exempt", "1.0:3.0", "--json"],
            capture_output=True,
            text=True,
        )
        res_mid = json.loads(proc_mid.stdout)
        _check(p_cnt, proc_mid.returncode == 1 and res_mid["pass"] is False, f"Bare middle --exempt must fail: {res_mid}")

        proc_combo = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(p_mid), "--spec", str(TEMPLATE_PATH), "--exempt", "1.0:3.0", "--json"],
            capture_output=True,
            text=True,
        )
        _check(p_cnt, proc_combo.returncode == 2, f"Combining --spec and --exempt must fail with exit code 2, got {proc_combo.returncode}")

        # 12. --silent-pdp cannot override a non-silent --spec
        p_noaud = td / "no_audio_5_5s.mp4"
        _write_synth_mp4(p_noaud, width=1080, height=1920, fps=24, total_frames=132, motion_mode="smooth", audio_amp=None)
        proc_sil_conflict = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(p_noaud), "--spec", str(TEMPLATE_PATH), "--silent-pdp", "--json"],
            capture_output=True,
            text=True,
        )
        _check(p_cnt, proc_sil_conflict.returncode == 2, f"Conflicting --silent-pdp + voiced --spec must fail with exit code 2, got {proc_sil_conflict.returncode}")

        # 13. Negative full-scale PCM S16 (-32768) clipping must not overflow NumPy abs(int16)
        import av  # type: ignore
        import numpy as np  # type: ignore

        p_s16 = td / "neg_s16_clip.mkv"
        with av.open(str(p_s16), mode="w") as c_s16:
            vs16 = c_s16.add_stream("ffv1", rate=24)
            vs16.width, vs16.height, vs16.pix_fmt = 160, 120, "yuv420p"
            as16 = c_s16.add_stream("pcm_s16le", rate=48000, layout="mono")
            for idx in range(24):
                arr = np.full((120, 160, 3), 24, dtype=np.uint8)
                x = (idx * 7) % 120
                arr[20:52, x : x + 32, 0] = 220
                vf = av.VideoFrame.from_ndarray(arr, format="rgb24").reformat(format="yuv420p")
                vf.pts = idx
                vf.time_base = Fraction(1, 24)
                for pkt in vs16.encode(vf):
                    c_s16.mux(pkt)
            for pkt in vs16.encode():
                c_s16.mux(pkt)
            pcm_arr = np.zeros((1, 48000), dtype=np.int16)
            pcm_arr[0, 1000] = -32768
            for st in range(0, 48000, 1024):
                blk = np.ascontiguousarray(pcm_arr[:, st : st + 1024])
                af = av.AudioFrame.from_ndarray(blk, format="s16", layout="mono")
                af.sample_rate = 48000
                af.pts = st
                af.time_base = Fraction(1, 48000)
                for pkt in as16.encode(af):
                    c_s16.mux(pkt)
            for pkt in as16.encode():
                c_s16.mux(pkt)
        res_s16 = postprod_kit._probe_with_pyav(p_s16, [], False, False, "normal")
        _check(
            p_cnt,
            res_s16["pass"] is False and (res_s16["audio"].get("sample_peak") or 0) >= 0.995,
            f"Negative full-scale S16 (-32768) must be caught as sample_peak=1.0 FAIL: {res_s16}",
        )

        # 14. Variable frame rate (VFR) jitter with normal 24fps average must FAIL
        p_vfr = td / "vfr_24fps_avg.mp4"
        with av.open(str(p_vfr), mode="w") as c_vfr:
            vs_v = c_vfr.add_stream("mpeg4", rate=24)
            vs_v.width, vs_v.height, vs_v.pix_fmt = 160, 120, "yuv420p"
            vs_v.codec_context.time_base = Fraction(1, 2400)
            pts_acc = 0
            for idx in range(48):
                arr = np.full((120, 160, 3), 24, dtype=np.uint8)
                x = (idx * 7) % 120
                arr[20:52, x : x + 32, 0] = 220
                vf = av.VideoFrame.from_ndarray(arr, format="rgb24").reformat(format="yuv420p")
                vf.pts = pts_acc
                vf.time_base = Fraction(1, 2400)
                pts_acc += 150 if (idx % 2 == 0) else 50  # 62.5ms / 20.83ms alternating (avg = 24fps)
                for pkt in vs_v.encode(vf):
                    c_vfr.mux(pkt)
            for pkt in vs_v.encode():
                c_vfr.mux(pkt)
        res_vfr = postprod_kit._probe_with_pyav(p_vfr, [], True, False, "normal")
        _check(
            p_cnt,
            res_vfr["pass"] is False and res_vfr["video"].get("vfr_detected") is True,
            f"Alternating 62.5ms/20.83ms VFR averaging 24fps must FAIL: {res_vfr}",
        )

        # 15. HDR transfer characteristic (smpte2084) must FAIL color_space_sdr check
        p_hdr = td / "hdr_pq.mkv"
        with av.open(str(p_hdr), mode="w") as c_hdr:
            vs_h = c_hdr.add_stream("ffv1", rate=24)
            vs_h.width, vs_h.height, vs_h.pix_fmt = 160, 120, "yuv420p"
            vs_h.codec_context.colorspace = 9
            vs_h.codec_context.color_primaries = 9
            vs_h.codec_context.color_trc = 16
            for idx in range(24):
                arr = np.full((120, 160, 3), 24, dtype=np.uint8)
                x = (idx * 7) % 120
                arr[20:52, x : x + 32, 0] = 220
                vf = av.VideoFrame.from_ndarray(arr, format="rgb24").reformat(format="yuv420p")
                vf.pts = idx
                vf.time_base = Fraction(1, 24)
                for pkt in vs_h.encode(vf):
                    c_hdr.mux(pkt)
            for pkt in vs_h.encode():
                c_hdr.mux(pkt)
        res_hdr = postprod_kit._probe_with_pyav(p_hdr, [], True, False, "normal")
        _check(
            p_cnt,
            res_hdr["pass"] is False and "color_space_sdr" in res_hdr["checks_run"],
            f"HDR smpte2084/bt2020 must FAIL color_space_sdr: {res_hdr}",
        )

        # 16. CODE-08: silent_pdp with non-silent audio -> HARD FAIL; pure digital silence -> WARNING only
        p_silpdp_loud = td / "silent_pdp_with_audio.mp4"
        _write_synth_mp4(p_silpdp_loud, width=160, height=120, fps=24, total_frames=48, motion_mode="smooth", audio_amp=0.18)
        res_sp_loud = postprod_kit._probe_with_pyav(p_silpdp_loud, [], True, False, "normal")
        _check(
            p_cnt,
            res_sp_loud["pass"] is False and any("non-silent audio" in e for e in res_sp_loud["hard_fails"]),
            f"silent_pdp with non-silent audio must HARD FAIL: {res_sp_loud}",
        )

        p_silpdp_zero = td / "silent_pdp_digital_zero.mp4"
        _write_synth_mp4(p_silpdp_zero, width=160, height=120, fps=24, total_frames=48, motion_mode="smooth", audio_silence=True)
        res_sp_zero = postprod_kit._probe_with_pyav(p_silpdp_zero, [], True, False, "normal")
        _check(
            p_cnt,
            res_sp_zero["pass"] is True and any("digital-silence" in w for w in res_sp_zero["warnings"]),
            f"silent_pdp with pure digital silence should WARN only: {res_sp_zero}",
        )

        # 17. CODE-08: audio_coverage_sync catches short audio & delayed start; included in checks_run
        _check(p_cnt, "audio_coverage_sync" in res_24["checks_run"], f"checks_run missing audio_coverage_sync: {res_24['checks_run']}")
        p_short_aud = td / "short_audio.mp4"
        _write_synth_mp4(p_short_aud, width=160, height=120, fps=24, total_frames=72, motion_mode="smooth", audio_amp=0.18, audio_dur_s=1.0)
        res_short_a = postprod_kit._probe_with_pyav(p_short_aud, [], False, False, "normal")
        _check(
            p_cnt,
            res_short_a["pass"] is False and any("coverage too short" in e for e in res_short_a["hard_fails"]),
            f"Short audio (1.0s on 3.0s video) must fail audio_coverage_sync: {res_short_a}",
        )

        p_late_aud = td / "late_audio.mp4"
        _write_synth_mp4(p_late_aud, width=160, height=120, fps=24, total_frames=72, motion_mode="smooth", audio_amp=0.18, audio_start_pts_s=0.5)
        res_late_a = postprod_kit._probe_with_pyav(p_late_aud, [], False, False, "normal")
        _check(
            p_cnt,
            res_late_a["pass"] is False and any("start delay" in e for e in res_late_a["hard_fails"]),
            f"Delayed audio start (+0.5s) must fail audio_coverage_sync: {res_late_a}",
        )

        # 18. CODE-08: exact planned frame_count mismatch -> HARD FAIL
        spec_exact = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        spec_exact["output"]["width"] = 160
        spec_exact["output"]["height"] = 120
        spec_exact["segments"] = [
            {
                "seg_id": "SEG_01",
                "source_type": "ai_clip",
                "path": "clips/a.mp4",
                "in_s": 0.0,
                "dur_s": 3.0,
                "speed": 1.0,
            }
        ]
        spec_exact["overlays"] = []
        plan_exact = postprod_kit.analyze_assembly_spec(spec_exact)
        p_71f = td / "frames_71.mp4"
        _write_synth_mp4(p_71f, width=160, height=120, fps=24, total_frames=71, motion_mode="smooth", audio_amp=0.18)
        res_71 = postprod_kit._probe_with_pyav(p_71f, [], False, False, "normal", spec_obj=spec_exact, planned_spec=plan_exact)
        _check(
            p_cnt,
            res_71["pass"] is False and any("frame_count 71 != planned spec total_frames 72" in e for e in res_71["hard_fails"]),
            f"Off-by-one frame_count (71 vs 72) must HARD FAIL: {res_71}",
        )

        # 19. CODE-08: per-segment web_recording dup ratio > 1% fails even without global --screen-recording
        p_wr_dup = td / "seg_web_rec_dup.mp4"
        _write_synth_mp4(p_wr_dup, width=160, height=120, fps=24, total_frames=72, motion_mode="smooth", static_window=(48, 55), audio_amp=0.18)
        wr_spec = copy.deepcopy(spec_exact)
        wr_spec["segments"] = [
            {"seg_id": "SEG_01", "source_type": "ai_clip", "path": "clips/a.mp4", "in_s": 0.0, "dur_s": 1.5, "speed": 1.0},
            {"seg_id": "SEG_02", "source_type": "web_recording", "path": "clips/wr.mp4", "in_s": 0.0, "dur_s": 1.5, "speed": 1.0},
        ]
        wr_spec_fp = td / "wr_spec.json"
        wr_spec_fp.write_text(json.dumps(wr_spec), encoding="utf-8")
        proc_wr = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "probe", str(p_wr_dup), "--spec", str(wr_spec_fp), "--json"],
            capture_output=True,
            text=True,
        )
        res_wr = json.loads(proc_wr.stdout)
        _check(
            p_cnt,
            proc_wr.returncode == 1
            and res_wr["pass"] is False
            and res_wr["video"]["web_recording_dup_ratio"] > 0.01
            and any("web_recording segment duplicate frame ratio" in e for e in res_wr["hard_fails"]),
            f"Per-segment web_recording dup >1% must FAIL without global --screen-recording: {res_wr}",
        )

        # 20. CODE-08: portrait 390x844 warns under --screen-recording while 780x1688 does not
        def _write_moving_portrait(out_fp: Path, w: int, h: int, fps: int = 24, frames: int = 24) -> None:
            with av.open(str(out_fp), mode="w") as cp:
                vsp = cp.add_stream("mpeg4", rate=fps)
                vsp.width, vsp.height, vsp.pix_fmt = w, h, "yuv420p"
                for fi in range(frames):
                    arr_p = np.full((h, w, 3), 36, dtype=np.uint8)
                    bh = max(48, h // 4)
                    y0 = (fi * max(20, h // frames)) % max(1, h - bh)
                    arr_p[y0 : y0 + bh, :, :] = (230, 180, 60)
                    vfp = av.VideoFrame.from_ndarray(arr_p, format="rgb24").reformat(format="yuv420p")
                    vfp.pts = fi
                    vfp.time_base = Fraction(1, fps)
                    for pkt in vsp.encode(vfp):
                        cp.mux(pkt)
                for pkt in vsp.encode():
                    cp.mux(pkt)

        p_390 = td / "sr_390x844.mp4"
        _write_moving_portrait(p_390, 390, 844)
        res_390 = postprod_kit._probe_with_pyav(p_390, [], True, True, "normal")
        _check(
            p_cnt,
            res_390["pass"] is True and any("390x844" in w for w in res_390["warnings"]),
            f"390x844 screen_recording should WARN only: {res_390}",
        )

        p_780 = td / "sr_780x1688.mp4"
        _write_moving_portrait(p_780, 780, 1688)
        res_780 = postprod_kit._probe_with_pyav(p_780, [], True, True, "normal")
        _check(
            p_cnt,
            res_780["pass"] is True and not any("780x1688" in w for w in res_780["warnings"]),
            f"780x1688 19.5:9 screen_recording should pass without warning: {res_780}",
        )

        # 21. motion_profile: stop_motion_replica permits beat-synced pop-ins while STILL rejecting static PPTs
        p_ppt = td / "static_ppt.mkv"
        _write_synth_mp4(p_ppt, width=160, height=120, fps=24, total_frames=72, motion_mode="smooth", static_after_frame=0, video_codec="ffv1")
        res_ppt_std = postprod_kit._probe_with_pyav(p_ppt, [], True, False, "normal", motion_profile="standard")
        res_ppt_sm = postprod_kit._probe_with_pyav(p_ppt, [], True, False, "normal", motion_profile="stop_motion_replica")
        _check(p_cnt, res_ppt_std["pass"] is False and res_ppt_sm["pass"] is False, f"Static PPT must fail BOTH profiles: std={res_ppt_std} sm={res_ppt_sm}")

        p_sm = td / "stop_motion_beats.mkv"
        with av.open(str(p_sm), mode="w") as c_sm:
            vsm = c_sm.add_stream("ffv1", rate=24)
            vsm.width, vsm.height, vsm.pix_fmt = 160, 120, "yuv420p"
            beat_colors = [(200, 40, 40), (40, 190, 60), (50, 90, 220), (220, 200, 40), (190, 60, 210), (40, 200, 200)]
            for idx in range(72):
                beat = idx // 12
                c = beat_colors[beat % len(beat_colors)]
                arr_sm = np.full((120, 160, 3), 24, dtype=np.uint8)
                x0 = 10 + (beat * 20) % 90
                arr_sm[20:100, x0 : x0 + 50, :] = c
                vf_sm = av.VideoFrame.from_ndarray(arr_sm, format="rgb24").reformat(format="yuv420p")
                vf_sm.pts = idx
                vf_sm.time_base = Fraction(1, 24)
                for pkt in vsm.encode(vf_sm):
                    c_sm.mux(pkt)
            for pkt in vsm.encode():
                c_sm.mux(pkt)
        res_sm_std = postprod_kit._probe_with_pyav(p_sm, [], True, False, "normal", motion_profile="standard")
        res_sm_ok = postprod_kit._probe_with_pyav(p_sm, [], True, False, "normal", motion_profile="stop_motion_replica")
        _check(
            p_cnt,
            res_sm_std["pass"] is False and res_sm_ok["pass"] is True and res_sm_ok["video"]["active_jump_count"] >= 4,
            f"Beat-synced stop-motion should fail standard but pass stop_motion_replica: std={res_sm_std} sm={res_sm_ok}",
        )

        p_onecut = td / "one_cut_slideshow.mkv"
        with av.open(str(p_onecut), mode="w") as c_oc:
            voc = c_oc.add_stream("ffv1", rate=24)
            voc.width, voc.height, voc.pix_fmt = 160, 120, "yuv420p"
            for idx in range(72):
                arr_oc = np.full((120, 160, 3), 24 if idx < 36 else 180, dtype=np.uint8)
                vf_oc = av.VideoFrame.from_ndarray(arr_oc, format="rgb24").reformat(format="yuv420p")
                vf_oc.pts = idx
                vf_oc.time_base = Fraction(1, 24)
                for pkt in voc.encode(vf_oc):
                    c_oc.mux(pkt)
            for pkt in voc.encode():
                c_oc.mux(pkt)
        res_oc_sm = postprod_kit._probe_with_pyav(p_onecut, [], True, False, "normal", motion_profile="stop_motion_replica")
        _check(p_cnt, res_oc_sm["pass"] is False, f"1-cut 2-slide slideshow must fail stop_motion_replica: {res_oc_sm}")

        # 22. PI-B1 adversarial spoofs (real PyAV media + scalar in-memory):
        # (a) Single 10-frame crossfade between 2 static images -> MUST FAIL
        img_a = np.full((120, 160, 3), 24, dtype=np.uint8)
        img_a[15:95, 15:65, :] = (220, 60, 60)
        img_b = np.full((120, 160, 3), 24, dtype=np.uint8)
        img_b[25:105, 95:145, :] = (50, 180, 220)

        p_xfade = td / "single_crossfade_10f.mkv"
        with av.open(str(p_xfade), mode="w") as c_xf:
            vxf = c_xf.add_stream("ffv1", rate=30)
            vxf.width, vxf.height, vxf.pix_fmt = 160, 120, "yuv420p"
            for idx in range(120):
                if idx < 45:
                    arr_xf = img_a
                elif idx < 55:
                    alpha = (idx - 44) / 10.0
                    arr_xf = np.clip((1.0 - alpha) * img_a.astype(np.float32) + alpha * img_b.astype(np.float32), 0, 255).astype(np.uint8)
                else:
                    arr_xf = img_b
                vf_xf = av.VideoFrame.from_ndarray(arr_xf, format="rgb24").reformat(format="yuv420p")
                vf_xf.pts = idx
                vf_xf.time_base = Fraction(1, 30)
                for pkt in vxf.encode(vf_xf):
                    c_xf.mux(pkt)
            for pkt in vxf.encode():
                c_xf.mux(pkt)
        res_xf = postprod_kit._probe_with_pyav(p_xfade, [], True, False, "normal", motion_profile="stop_motion_replica")
        _check(
            p_cnt,
            res_xf["pass"] is False and res_xf["video"]["active_jump_count"] <= 1,
            f"Single 10-frame crossfade must coalesce to <=1 transition and FAIL stop_motion_replica: {res_xf}",
        )

        # (b) 2-image ping-pong alternating every 0.5s (with identical average luma!) -> MUST FAIL
        p_pp = td / "ping_pong_2img.mkv"
        with av.open(str(p_pp), mode="w") as c_pp:
            vpp = c_pp.add_stream("ffv1", rate=30)
            vpp.width, vpp.height, vpp.pix_fmt = 160, 120, "yuv420p"
            for idx in range(120):
                arr_pp = img_a if ((idx // 15) % 2 == 0) else img_b
                vf_pp = av.VideoFrame.from_ndarray(arr_pp, format="rgb24").reformat(format="yuv420p")
                vf_pp.pts = idx
                vf_pp.time_base = Fraction(1, 30)
                for pkt in vpp.encode(vf_pp):
                    c_pp.mux(pkt)
            for pkt in vpp.encode():
                c_pp.mux(pkt)
        res_pp = postprod_kit._probe_with_pyav(p_pp, [], True, False, "normal", motion_profile="stop_motion_replica")
        _check(
            p_cnt,
            res_pp["pass"] is False and res_pp["video"]["unique_visual_states"] <= 2 and res_pp["video"]["ping_pong_detected"] is True,
            f"2-image ping-pong loop must FAIL stop_motion_replica: {res_pp}",
        )

        # (c) Static image with periodic global brightness flicker -> MUST FAIL
        p_flk = td / "brightness_flicker.mkv"
        with av.open(str(p_flk), mode="w") as c_flk:
            vflk = c_flk.add_stream("ffv1", rate=30)
            vflk.width, vflk.height, vflk.pix_fmt = 160, 120, "yuv420p"
            for idx in range(120):
                shift = 12 if ((idx // 8) % 2 == 1) else 0
                arr_flk = np.clip(img_a.astype(np.int16) + shift, 0, 255).astype(np.uint8)
                vf_flk = av.VideoFrame.from_ndarray(arr_flk, format="rgb24").reformat(format="yuv420p")
                vf_flk.pts = idx
                vf_flk.time_base = Fraction(1, 30)
                for pkt in vflk.encode(vf_flk):
                    c_flk.mux(pkt)
            for pkt in vflk.encode():
                c_flk.mux(pkt)
        res_flk = postprod_kit._probe_with_pyav(p_flk, [], True, False, "normal", motion_profile="stop_motion_replica")
        _check(
            p_cnt,
            res_flk["pass"] is False and res_flk["video"]["active_jump_count"] == 0,
            f"Global brightness flicker must FAIL stop_motion_replica with 0 structural jumps: {res_flk}",
        )

        # (d) Direct 4-arg in-memory scalar adversarial tests (crossfade, ping-pong, flicker -> ALL FAIL)
        def _eval_scalar_acc(acc_obj: Any) -> dict[str, Any]:
            return postprod_kit._evaluate_probe_metrics(
                backend="pyav",
                width=720,
                height=1280,
                fps=30.0,
                pix_fmt="yuv420p",
                stats=acc_obj.summary(),
                exempt_ranges=[],
                audio_info={"has_audio": False, "skipped_by_silent_pdp": True, "measurement_status": "SKIPPED"},
                silent_pdp=True,
                screen_recording=False,
                black_profile="normal",
                motion_profile="stop_motion_replica",
            )

        acc_xf = postprod_kit._FrameDiffAccumulator(fps=30.0, exempt_ranges=[], black_profile="normal")
        for i in range(120):
            in_xf = 45 <= i < 55
            acc_xf.push_frame(i / 30.0, 100.0 + (i - 44) if in_xf else (100.0 if i < 45 else 110.0), 3.0 if in_xf else 0.0, 3.0 if in_xf else 0.0)
        r_s_xf = _eval_scalar_acc(acc_xf)
        _check(p_cnt, r_s_xf["pass"] is False and r_s_xf["video"]["active_jump_count"] <= 1, f"Scalar 10-frame crossfade must FAIL: {r_s_xf}")

        acc_pp = postprod_kit._FrameDiffAccumulator(fps=30.0, exempt_ranges=[], black_profile="normal")
        for i in range(120):
            is_cut = (i > 0 and i % 15 == 0)
            luma_v = 100.0 if ((i // 15) % 2 == 0) else 120.0
            acc_pp.push_frame(i / 30.0, luma_v, 25.0 if is_cut else 0.0, 25.0 if is_cut else 0.0)
        r_s_pp = _eval_scalar_acc(acc_pp)
        _check(p_cnt, r_s_pp["pass"] is False, f"Scalar 2-image ping-pong must FAIL: {r_s_pp}")

        acc_flk = postprod_kit._FrameDiffAccumulator(fps=30.0, exempt_ranges=[], black_profile="normal")
        for i in range(120):
            is_flk = (i > 0 and i % 8 == 0)
            luma_v = 104.0 if ((i // 8) % 2 == 1) else 100.0
            acc_flk.push_frame(i / 30.0, luma_v, 4.0 if is_flk else 0.0, 4.0 if is_flk else 0.0)
        r_s_flk = _eval_scalar_acc(acc_flk)
        _check(p_cnt, r_s_flk["pass"] is False and r_s_flk["video"]["active_jump_count"] == 0, f"Scalar luminance flicker must FAIL: {r_s_flk}")

        # 23. S1-3: Measured true peak ceiling tightened from -1.0 to <= -2.0 dBTP (unrounded finite comparison)
        p_tp_hot = td / "tp_minus_1_5.mp4"
        _write_synth_mp4(p_tp_hot, width=160, height=120, fps=24, total_frames=48, motion_mode="smooth", audio_amp=0.86)
        res_tp_hot = postprod_kit._probe_with_pyav(p_tp_hot, [], False, False, "normal")
        _check(
            p_cnt,
            res_tp_hot["pass"] is False
            and (res_tp_hot["audio"].get("true_peak_dbtp") or -99.0) > -2.0
            and any("-2.0 dBTP hard ceiling" in e for e in res_tp_hot["hard_fails"]),
            f"Audio > -2.0 dBTP must HARD FAIL probe: {res_tp_hot}",
        )
        # Unrounded raw -1.9994 dBTP (rounds to -1.999, or even -1.9999 rounding to -2.000) MUST still fail
        r_unrounded = postprod_kit._evaluate_probe_metrics(
            backend="pyav",
            width=720,
            height=1280,
            fps=24.0,
            pix_fmt="yuv420p",
            stats={"frame_count": 48, "duration_s": 2.0, "black_hard": [], "black_warn": [], "total_pairs": 47, "active_pairs": 47, "raw_dup_ratio": 0.0, "active_dup_ratio": 0.0, "raw_freeze_max": 0.0, "active_freeze_max": 0.0},
            exempt_ranges=[],
            audio_info={"has_audio": True, "measurement_status": "OK", "sample_peak": 0.78, "integrated_lufs": -15.5, "true_peak_dbtp": -2.0, "true_peak_dbtp_raw": -1.9996},
            silent_pdp=False,
            screen_recording=False,
            black_profile="normal",
        )
        _check(p_cnt, r_unrounded["pass"] is False and any("-2.0 dBTP hard ceiling" in e for e in r_unrounded["hard_fails"]), f"Unrounded -1.9996 dBTP must fail: {r_unrounded}")

        # 23b. S10: NaN/Inf audio samples must hard-fail across PyAV (NumPy + pure-Python), FFmpeg CLI, and _evaluate_probe_metrics
        r_nan_eval = postprod_kit._evaluate_probe_metrics(
            backend="pyav",
            width=720,
            height=1280,
            fps=24.0,
            pix_fmt="yuv420p",
            stats={"frame_count": 48, "duration_s": 2.0, "black_hard": [], "black_warn": [], "total_pairs": 47, "active_pairs": 47, "raw_dup_ratio": 0.0, "active_dup_ratio": 0.0, "raw_freeze_max": 0.0, "active_freeze_max": 0.0},
            exempt_ranges=[],
            audio_info={"has_audio": True, "measurement_status": "OK", "sample_peak": float("nan"), "integrated_lufs": -15.5, "true_peak_dbtp": -3.0, "true_peak_dbtp_raw": -3.0},
            silent_pdp=False,
            screen_recording=False,
            black_profile="normal",
        )
        _check(p_cnt, r_nan_eval["pass"] is False, f"NaN sample_peak must hard-fail _evaluate_probe_metrics: {r_nan_eval}")

        af_nan = av.AudioFrame.from_ndarray(np.array([[0.1, float("nan"), -0.1, 0.0]], dtype=np.float32), format="fltp", layout="mono")
        _check(p_cnt, not math.isfinite(postprod_kit._sample_peak_from_pyav_frame(af_nan)), "_sample_peak_from_pyav_frame must return non-finite for NaN sample")
        af_inf = av.AudioFrame.from_ndarray(np.array([[0.1, float("inf"), -0.1, 0.0]], dtype=np.float32), format="fltp", layout="mono")
        _check(p_cnt, not math.isfinite(postprod_kit._sample_peak_from_pyav_frame(af_inf)), "_sample_peak_from_pyav_frame must return non-finite for Inf sample")

        p_nan_mkv = td / "nan_audio.mkv"
        with av.open(str(p_nan_mkv), mode="w") as c_nan:
            v_n = c_nan.add_stream("ffv1", rate=24)
            v_n.width, v_n.height, v_n.pix_fmt = 160, 120, "yuv420p"
            a_n = c_nan.add_stream("pcm_f32le", rate=48000, layout="mono")
            for idx in range(24):
                arr_n = np.full((120, 160, 3), 30, dtype=np.uint8)
                x = (idx * 7) % 120
                arr_n[20:52, x : x + 32, 0] = 220
                vf_n = av.VideoFrame.from_ndarray(arr_n, format="rgb24").reformat(format="yuv420p")
                vf_n.pts = idx
                vf_n.time_base = Fraction(1, 24)
                for pkt in v_n.encode(vf_n):
                    c_nan.mux(pkt)
            for pkt in v_n.encode():
                c_nan.mux(pkt)
            f32_arr = np.zeros((1, 48000), dtype=np.float32)
            f32_arr[0, 500] = np.float32("nan")
            for st in range(0, 48000, 1024):
                blk = np.ascontiguousarray(f32_arr[:, st : st + 1024])
                af_blk = av.AudioFrame.from_ndarray(blk, format="flt", layout="mono")
                af_blk.sample_rate = 48000
                af_blk.pts = st
                af_blk.time_base = Fraction(1, 48000)
                for pkt in a_n.encode(af_blk):
                    c_nan.mux(pkt)
            for pkt in a_n.encode():
                c_nan.mux(pkt)
        res_nan_np = postprod_kit._probe_with_pyav(p_nan_mkv, [], False, False, "normal")
        _check(p_cnt, res_nan_np["pass"] is False and "NON_FINITE_AUDIO_SAMPLES" in str(res_nan_np["audio"].get("measurement_status")), f"PyAV NumPy must reject NaN audio samples: {res_nan_np}")
        with mock.patch.object(postprod_kit, "_has_mod", side_effect=lambda name: False if name == "numpy" else orig_has_mod(name)):
            res_nan_py = postprod_kit._probe_with_pyav(p_nan_mkv, [], False, False, "normal")
        _check(p_cnt, res_nan_py["pass"] is False and "NON_FINITE_AUDIO_SAMPLES" in str(res_nan_py["audio"].get("measurement_status")), f"PyAV pure-Python must reject NaN audio samples: {res_nan_py}")
        res_nan_silpdp = postprod_kit._probe_with_pyav(p_nan_mkv, [], True, False, "normal")
        _check(p_cnt, res_nan_silpdp["pass"] is False, f"silent_pdp with NaN audio stream must hard-fail: {res_nan_silpdp}")

        # Mocked FFmpeg CLI path: verify unrounded lavfi.r128.true_peak (-1.996 dBTP even when Summary rounds to -2.0) AND NaN f32 PCM rejection
        def _run_mocked_ffmpeg_cli(*, eb_stdout: str, pcm_bytes: bytes) -> dict[str, Any]:
            fp_meta = {
                "format": {"duration": "1.0"},
                "streams": [
                    {"codec_type": "video", "width": 160, "height": 120, "pix_fmt": "yuv420p", "avg_frame_rate": "24/1", "r_frame_rate": "24/1", "start_time": "0.0"},
                    {"codec_type": "audio", "channels": 1, "sample_rate": "48000", "start_time": "0.0", "duration": "1.0"},
                ],
            }
            pts_meta = {"frames": [{"pts_time": f"{i / 24.0:.6f}"} for i in range(24)]}
            frame_sz4 = max(16, 160 // 4) * max(16, 120 // 4)
            frame_sz8 = max(8, 160 // 8) * max(8, 120 // 8)
            raw4 = b"".join(bytes([30 + ((i * 9) % 180)]) * frame_sz4 for i in range(24))
            raw8 = b"".join(bytes([30 + ((i * 9) % 180)]) * frame_sz8 for i in range(24))

            class _FakePopen:
                def __init__(self, payload: bytes) -> None:
                    self.stdout = io.BytesIO(payload)
                    self.stderr = io.BytesIO(b"")

                def wait(self, timeout: int = 60) -> int:
                    return 0

            def _fake_run(cmd: list[str], **kwargs: Any) -> Any:
                if "-show_frames" in cmd:
                    return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(pts_meta), stderr="")
                if "-show_format" in cmd:
                    return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(fp_meta), stderr="")
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=eb_stdout,
                    stderr="Summary:\n  Integrated loudness:\n    I: -15.5 LUFS\n  True peak:\n    Peak: -2.0 dBFS\n",
                )

            popen_seq = iter([_FakePopen(raw4), _FakePopen(raw8), _FakePopen(pcm_bytes)])
            with mock.patch.object(postprod_kit.subprocess, "run", side_effect=_fake_run), mock.patch.object(
                postprod_kit.subprocess, "Popen", side_effect=lambda *a, **kw: next(popen_seq)
            ):
                return postprod_kit._probe_with_ffmpeg_cli(td / "fake.mp4", "ffmpeg", "ffprobe", [], False, False, "normal")

        pcm_clean = struct.pack("<48000f", *([0.2] * 48000))
        res_cli_unrounded = _run_mocked_ffmpeg_cli(eb_stdout="lavfi.r128.true_peak=0.794700\n", pcm_bytes=pcm_clean)
        _check(
            p_cnt,
            res_cli_unrounded["pass"] is False and any("-2.0 dBTP hard ceiling" in e for e in res_cli_unrounded["hard_fails"]),
            f"FFmpeg CLI unrounded true_peak (-1.9959 dBTP) must fail even if Summary prints -2.0: {res_cli_unrounded}",
        )
        pcm_with_nan = struct.pack("<4f", 0.1, float("nan"), 0.1, 0.1) + struct.pack("<47996f", *([0.1] * 47996))
        res_cli_nan = _run_mocked_ffmpeg_cli(eb_stdout="lavfi.r128.true_peak=0.500000\n", pcm_bytes=pcm_with_nan)
        _check(
            p_cnt,
            res_cli_nan["pass"] is False and "NON_FINITE_AUDIO_SAMPLES" in str(res_cli_nan["audio"].get("measurement_status")),
            f"FFmpeg CLI must reject NaN PCM samples: {res_cli_nan}",
        )

        # 24. S1-4 & S12: review-sheet streaming dual-decode, left-bench/right-final, 25fps 26f monotonic timeline, bounded tail, safe commit, rotation, exit 2
        if importlib.util.find_spec("PIL") is None:
            print("  [Suite B] SKIPPED review-sheet tests (Pillow/PIL not installed).")
            counters["skipped"] += 1
        else:
            from PIL import Image  # type: ignore

            # (a) Normal 8s final + shorter 3s benchmark -> left=bench/right=final, multi-page (<=6 pairs/page), short bench missing slots, tail+last covered
            p_rs_final = td / "rs_final_8s.mp4"
            p_rs_bench = td / "rs_bench_3s.mp4"
            _write_synth_mp4(p_rs_final, width=160, height=284, fps=24, total_frames=192, motion_mode="smooth", audio_amp=0.18)
            _write_synth_mp4(p_rs_bench, width=160, height=120, fps=24, total_frames=72, motion_mode="smooth", audio_amp=0.18)
            rs_out = td / "rs_out_main"
            rs_proc = subprocess.run(
                [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "review-sheet", str(p_rs_final), "--benchmark", str(p_rs_bench), "--out-dir", str(rs_out), "--interval", "1.0", "--json"],
                capture_output=True,
                text=True,
            )
            rs_res = json.loads(rs_proc.stdout)
            _check(p_cnt, rs_proc.returncode == 0 and rs_res["coverage_complete"] is True and rs_res["max_sample_gap_s"] <= 1.0, f"review-sheet normal failed: {rs_res}")
            rs_manifest = json.loads((rs_out / "review_sheet_manifest.json").read_text(encoding="utf-8"))
            _check(p_cnt, rs_manifest["layout"] == "left_benchmark_right_final", f"Expected left_benchmark_right_final layout: {rs_manifest.get('layout')}")
            _check(p_cnt, rs_manifest["manual_review_required"] is True and len(rs_manifest["pages"]) >= 2, f"Expected >=2 pages (<=6 pairs/page): {rs_manifest['pages']}")
            _check(p_cnt, all(len(pg["sample_indices"]) <= 6 for pg in rs_manifest["pages"]), "Every review page must hold <=6 pairs")
            _check(p_cnt, any(sm["is_last_decodable"] for sm in rs_manifest["samples"]) and any(sm["is_tail_anchor"] for sm in rs_manifest["samples"]), "Must cover both tail (dur-0.2) and actual last decodable frame")
            _check(p_cnt, rs_manifest["benchmark_video"]["short_benchmark_missing_slots"] >= 4, f"Short benchmark must mark missing slots without looping: {rs_manifest['benchmark_video']}")
            for pg in rs_manifest["pages"]:
                pg_fp = rs_out / pg["filename"]
                _check(p_cnt, pg_fp.exists() and postprod_kit._sha256_file(pg_fp) == pg["sha256"], f"Page SHA-256 mismatch: {pg}")

            # (a2) S12: 25fps / 26-frame short clip + benchmark -> strictly monotonic timeline (no 0.00->1.00->0.80 inversion) + left=bench / right=final pixel proof
            p_25_bench = td / "rs_25fps_26f_bench.mkv"
            p_25_final = td / "rs_25fps_26f_final.mkv"
            for out_fp, rgb_col in ((p_25_bench, (20, 50, 235)), (p_25_final, (30, 225, 50))):
                with av.open(str(out_fp), mode="w") as c25:
                    v25 = c25.add_stream("ffv1", rate=25)
                    v25.width, v25.height, v25.pix_fmt = 120, 120, "yuv420p"
                    for fi in range(26):
                        arr25 = np.empty((120, 120, 3), dtype=np.uint8)
                        arr25[:, :, 0] = rgb_col[0]
                        arr25[:, :, 1] = rgb_col[1]
                        arr25[:, :, 2] = rgb_col[2]
                        vf25 = av.VideoFrame.from_ndarray(arr25, format="rgb24").reformat(format="yuv420p")
                        vf25.pts = fi
                        vf25.time_base = Fraction(1, 25)
                        for pkt in v25.encode(vf25):
                            c25.mux(pkt)
                    for pkt in v25.encode():
                        c25.mux(pkt)
            rs_25_out = td / "rs_25fps_26f_out"
            rs_25, rc_25 = postprod_kit.generate_review_sheets(p_25_final, rs_25_out, benchmark_path=p_25_bench, interval_s=1.0)
            _check(p_cnt, rc_25 == 0 and rs_25["coverage_complete"] is True, f"25fps 26f review-sheet failed: {rs_25}")
            man_25 = json.loads((rs_25_out / "review_sheet_manifest.json").read_text(encoding="utf-8"))
            ts_25 = man_25["actual_sample_timestamps_s"]
            _check(p_cnt, len(ts_25) == 3 and all(ts_25[i + 1] > ts_25[i] for i in range(len(ts_25) - 1)), f"25fps 26f timestamps must be strictly increasing (got {ts_25})")
            _check(p_cnt, ts_25[0] == 0.0 and ts_25[-1] == 1.0 and 0.75 <= ts_25[1] < 1.0, f"25fps 26f expected 0.0 < tail < 1.0, got {ts_25}")
            bts_25 = [sm["benchmark_t_s"] for sm in man_25["samples"]]
            _check(p_cnt, all(b is not None for b in bts_25) and all(bts_25[i + 1] >= bts_25[i] for i in range(len(bts_25) - 1)) and bts_25[1] < 1.0, f"Benchmark timestamps must track sorted timeline monotonically: {bts_25}")
            _check(p_cnt, man_25["final_video"]["duration_s"] > man_25["final_video"]["last_decodable_frame_t_s"], f"Full duration_s must be separated from last_decodable_frame_t_s: {man_25['final_video']}")
            with Image.open(rs_25_out / man_25["pages"][0]["filename"]) as pg_im:
                # Pair 0 starts at ox=8, oy=8+28=36; Left cell (Benchmark=BLUE) is [8..128], Right cell (Final=GREEN) is [134..254]
                l_px = pg_im.getpixel((68, 96))
                r_px = pg_im.getpixel((194, 96))
            _check(p_cnt, l_px[2] > l_px[1] + 100 and r_px[1] > r_px[2] + 100, f"Left tile must be Benchmark (blue) and Right tile Final (green); got L={l_px}, R={r_px}")

            # (a3) S12: Unrounded max_gap > 1.0 (e.g. 1.0005s) must fail strictly with exit 1 (no +1e-4 grace)
            p_gap = td / "rs_gap_1_0005.mkv"
            with av.open(str(p_gap), mode="w") as c_gap:
                v_g = c_gap.add_stream("ffv1", rate=24)
                v_g.width, v_g.height, v_g.pix_fmt = 120, 120, "yuv420p"
                v_g.codec_context.time_base = Fraction(1, 10000)
                for pts_v in (0, 10005, 15000):
                    arr_g = np.full((120, 120, 3), 50, dtype=np.uint8)
                    vf_g = av.VideoFrame.from_ndarray(arr_g, format="rgb24").reformat(format="yuv420p")
                    vf_g.pts = pts_v
                    vf_g.time_base = Fraction(1, 10000)
                    for pkt in v_g.encode(vf_g):
                        c_gap.mux(pkt)
                for pkt in v_g.encode():
                    c_gap.mux(pkt)
            rs_gap, rc_gap = postprod_kit.generate_review_sheets(p_gap, td / "rs_gap_out", interval_s=1.0)
            _check(p_cnt, rc_gap == 1 and rs_gap["coverage_complete"] is False and any("MAX_SAMPLE_GAP_EXCEEDED" in i for i in rs_gap["coverage_issues"]), f"Gap 1.0005s must strictly fail with exit 1: {rs_gap}")

            # (a4) S12: Benchmark missing PTS must mark coverage_complete=False and BENCHMARK_PTS_INCOMPLETE (exit 1)
            orig_bench_adv = postprod_kit._StreamingBenchmarkSampler._advance

            def _missing_pts_bench_adv(self_s: Any) -> bool:
                ok_a = orig_bench_adv(self_s)
                if ok_a and self_s.frame_count == 1:
                    self_s.pts_incomplete = True
                return ok_a

            with mock.patch.object(postprod_kit._StreamingBenchmarkSampler, "_advance", _missing_pts_bench_adv):
                rs_bpts, rc_bpts = postprod_kit.generate_review_sheets(p_25_final, td / "rs_bpts_out", benchmark_path=p_25_bench, interval_s=1.0)
            _check(p_cnt, rc_bpts == 1 and rs_bpts["coverage_complete"] is False and any("BENCHMARK_PTS_INCOMPLETE" in i for i in rs_bpts["coverage_issues"]), f"Benchmark missing PTS must fail coverage_complete: {rs_bpts}")

            # (a5) S12: Duplicate-PTS tail cache stays bounded & flags NON_MONOTONIC_PTS
            p_dup_pts = td / "rs_dup_pts.mkv"
            with av.open(str(p_dup_pts), mode="w") as c_dp:
                v_dp = c_dp.add_stream("ffv1", rate=24)
                v_dp.width, v_dp.height, v_dp.pix_fmt = 80, 80, "yuv420p"
                for fi in range(20):
                    arr_dp = np.full((80, 80, 3), 40 + fi, dtype=np.uint8)
                    vf_dp = av.VideoFrame.from_ndarray(arr_dp, format="rgb24").reformat(format="yuv420p")
                    vf_dp.pts = fi
                    vf_dp.time_base = Fraction(1, 24)
                    for pkt in v_dp.encode(vf_dp):
                        c_dp.mux(pkt)
                for pkt in v_dp.encode():
                    c_dp.mux(pkt)
            orig_av_open = av.open

            class _DupPtsContainerProxy:
                def __init__(self, inner: Any) -> None:
                    self._inner = inner
                    self.streams = inner.streams
                    self.duration = inner.duration

                def decode(self, video: int = 0) -> Any:
                    for fr in self._inner.decode(video=video):
                        fr.pts = 0
                        yield fr

                def close(self) -> None:
                    self._inner.close()

            with mock.patch.object(av, "open", side_effect=lambda p, *a, **kw: _DupPtsContainerProxy(orig_av_open(p, *a, **kw))):
                rs_dp, rc_dp = postprod_kit.generate_review_sheets(p_dup_pts, td / "rs_dup_pts_out", interval_s=1.0)
            _check(p_cnt, rc_dp == 1 and rs_dp["coverage_complete"] is False and any("NON_MONOTONIC_PTS" in i for i in rs_dp["coverage_issues"]), f"Duplicate PTS must fail coverage_complete cleanly: {rs_dp}")

            # (a6) S12: Output commit failure preserves previous complete review sheet set untouched (pure & mixed dirs)
            rs_pres_dir = td / "rs_preserve_test"
            rs_init, rc_init = postprod_kit.generate_review_sheets(p_25_final, rs_pres_dir, benchmark_path=p_25_bench, interval_s=1.0)
            _check(p_cnt, rc_init == 0, f"Initial preserve fixture failed: {rs_init}")
            snap_before = {p.name: postprod_kit._sha256_file(p) for p in sorted(rs_pres_dir.iterdir()) if p.is_file()}
            with mock.patch.object(postprod_kit.os, "rename", side_effect=PermissionError("simulated Windows file lock")):
                rs_lk_fail, rc_lk_fail = postprod_kit.generate_review_sheets(p_rs_final, rs_pres_dir, interval_s=1.0)
            snap_after = {p.name: postprod_kit._sha256_file(p) for p in sorted(rs_pres_dir.iterdir()) if p.is_file()}
            _check(p_cnt, rc_lk_fail == 2 and rs_lk_fail.get("error_code") == "OUTPUT_DIR_ERROR" and snap_before == snap_after, f"Failed commit must preserve previous review sheets: rc={rc_lk_fail} before={snap_before} after={snap_after}")

            # Mixed dir rollback test: unrelated file + previous review sheets both preserved on replace PermissionError
            (rs_pres_dir / "keep_notes.txt").write_text("unrelated user artifact", encoding="utf-8")
            snap_mixed_before = {p.name: postprod_kit._sha256_file(p) for p in sorted(rs_pres_dir.iterdir()) if p.is_file()}
            real_os_replace = os.replace
            replace_calls = [0]

            def _flaky_replace(src: Any, dst: Any) -> None:
                replace_calls[0] += 1
                if replace_calls[0] == 2:
                    raise PermissionError("simulated mid-commit lock")
                real_os_replace(src, dst)

            with mock.patch.object(postprod_kit.os, "replace", side_effect=_flaky_replace):
                rs_mix_fail, rc_mix_fail = postprod_kit.generate_review_sheets(p_rs_final, rs_pres_dir, interval_s=1.0)
            snap_mixed_after = {p.name: postprod_kit._sha256_file(p) for p in sorted(rs_pres_dir.iterdir()) if p.is_file()}
            _check(p_cnt, rc_mix_fail == 2 and snap_mixed_before == snap_mixed_after, f"Mixed-dir mid-commit lock must roll back cleanly: before={snap_mixed_before} after={snap_mixed_after}")

            # (a7) S12: Rotation metadata (DISPLAYMATRIX set_display_rotation(90)) rotates landscape 64x32 -> portrait 32x64
            p_rot90 = td / "rs_rot90.mp4"
            with av.open(str(p_rot90), mode="w") as c_r90:
                v_r90 = c_r90.add_stream("mpeg4", rate=24)
                v_r90.width, v_r90.height, v_r90.pix_fmt = 64, 32, "yuv420p"
                v_r90.set_display_rotation(90)
                for fi in range(6):
                    arr_r = np.full((32, 64, 3), 20, dtype=np.uint8)
                    arr_r[0:10, 0:10, :] = (230, 30, 30)
                    vf_r = av.VideoFrame.from_ndarray(arr_r, format="rgb24").reformat(format="yuv420p")
                    vf_r.pts = fi
                    vf_r.time_base = Fraction(1, 24)
                    for pkt in v_r90.encode(vf_r):
                        c_r90.mux(pkt)
                for pkt in v_r90.encode():
                    c_r90.mux(pkt)
            rs_rot_out = td / "rs_rot90_out"
            rs_rot, rc_rot = postprod_kit.generate_review_sheets(p_rot90, rs_rot_out, interval_s=1.0)
            _check(p_cnt, rc_rot == 0, f"Rotated MP4 review-sheet failed: {rs_rot}")
            man_rot = json.loads((rs_rot_out / "review_sheet_manifest.json").read_text(encoding="utf-8"))
            _check(p_cnt, man_rot["pages"][0]["height"] > man_rot["pages"][0]["width"], f"Rotated 90deg 64x32 tile must be portrait: {man_rot['pages'][0]}")

            # (a8) S12: Exit code 2 boundaries (out_dir is existing file, mkdtemp OSError, 0-frame stream, runtime ImportError)
            not_a_dir = td / "existing_file.txt"
            not_a_dir.write_text("file", encoding="utf-8")
            rs_fdir, rc_fdir = postprod_kit.generate_review_sheets(p_25_final, not_a_dir, interval_s=1.0)
            _check(p_cnt, rc_fdir == 2 and rs_fdir.get("error_code") == "OUTPUT_DIR_ERROR", f"out_dir as file must exit 2: {rs_fdir}")
            with mock.patch.object(postprod_kit.tempfile, "mkdtemp", side_effect=PermissionError("no staging write")):
                rs_mkt, rc_mkt = postprod_kit.generate_review_sheets(p_25_final, td / "rs_mkdtemp_fail", interval_s=1.0)
            _check(p_cnt, rc_mkt == 2 and rs_mkt.get("error_code") == "OUTPUT_DIR_ERROR", f"mkdtemp OSError must exit 2: {rs_mkt}")

            class _ZeroFrameProxy:
                def __init__(self, inner: Any) -> None:
                    self._inner = inner
                    self.streams = inner.streams
                    self.duration = inner.duration

                def decode(self, video: int = 0) -> Any:
                    return iter(())

                def close(self) -> None:
                    self._inner.close()

            with mock.patch.object(av, "open", side_effect=lambda p, *a, **kw: _ZeroFrameProxy(orig_av_open(p, *a, **kw))):
                rs_0f, rc_0f = postprod_kit.generate_review_sheets(p_25_final, td / "rs_0f_out", interval_s=1.0)
            _check(p_cnt, rc_0f == 2 and rs_0f.get("error_code") == "ZERO_FRAMES", f"0-frame video must exit 2: {rs_0f}")

            real_import = __import__

            def _fail_pil_import(name: str, *a: Any, **kw: Any) -> Any:
                if name == "PIL":
                    raise ImportError("simulated PIL runtime import failure")
                return real_import(name, *a, **kw)

            with mock.patch("builtins.__import__", side_effect=_fail_pil_import):
                rs_imp, rc_imp = postprod_kit.generate_review_sheets(p_25_final, td / "rs_imp_fail", interval_s=1.0)
            _check(p_cnt, rc_imp == 2 and rs_imp.get("error_code") == "MISSING_DEPENDENCY", f"Runtime ImportError must exit 2: {rs_imp}")

            # (b) VFR video -> still renders review sheets cleanly with vfr_detected=True
            rs_vfr_out = td / "rs_vfr_out"
            rs_vfr, rc_vfr = postprod_kit.generate_review_sheets(p_vfr, rs_vfr_out, interval_s=0.5)
            _check(p_cnt, rc_vfr == 0 and rs_vfr["vfr_detected"] is True and rs_vfr["coverage_complete"] is True, f"VFR review-sheet failed: {rs_vfr}")

            # (c) Very short 1-frame clip -> passes cleanly with 1 sample covering last decodable frame
            rs_1f_out = td / "rs_1f_out"
            rs_1f, rc_1f = postprod_kit.generate_review_sheets(p_1f, rs_1f_out, interval_s=1.0)
            _check(p_cnt, rc_1f == 0 and rs_1f["sample_count"] == 1 and rs_1f["coverage_complete"] is True, f"1-frame review-sheet failed: {rs_1f}")

            # (d) Odd dimensions (163x123 yuv420p ffv1) + >540x960 capping + landscape/portrait swap
            p_odd = td / "rs_odd_163x123.mkv"
            with av.open(str(p_odd), mode="w") as c_odd:
                v_odd = c_odd.add_stream("ffv1", rate=24)
                v_odd.width, v_odd.height, v_odd.pix_fmt = 163, 123, "yuv420p"
                for idx in range(24):
                    arr_o = np.full((123, 163, 3), 40, dtype=np.uint8)
                    arr_o[10:60, 10:80, :] = (210, 90, 40)
                    vf_o = av.VideoFrame.from_ndarray(arr_o, format="rgb24").reformat(format="yuv420p")
                    vf_o.pts = idx
                    vf_o.time_base = Fraction(1, 24)
                    for pkt in v_odd.encode(vf_o):
                        c_odd.mux(pkt)
                for pkt in v_odd.encode():
                    c_odd.mux(pkt)
            rs_odd_out = td / "rs_odd_out"
            rs_odd, rc_odd = postprod_kit.generate_review_sheets(p_odd, rs_odd_out, interval_s=0.5)
            _check(p_cnt, rc_odd == 0 and rs_odd["coverage_complete"] is True, f"Odd-dim yuv420p bicubic chroma review-sheet failed: {rs_odd}")

            # (e) >600 sample cap MUST error exit 2 (never coarsen interval)
            rs_cap_out = td / "rs_cap_out"
            rs_cap, rc_cap = postprod_kit.generate_review_sheets(p_rs_final, rs_cap_out, interval_s=0.01)
            _check(p_cnt, rc_cap == 2 and rs_cap.get("error_code") == "SAMPLE_LIMIT_EXCEEDED", f">600 sample cap must fail with exit 2: {rs_cap}")

            # (f) Invalid interval (>1.0 or <=0), corrupt file, HDR video, and missing PIL -> exit 2
            _, rc_int_hi = postprod_kit.generate_review_sheets(p_rs_final, td / "rs_bad_int", interval_s=1.5)
            _, rc_int_lo = postprod_kit.generate_review_sheets(p_rs_final, td / "rs_bad_int2", interval_s=0.0)
            _check(p_cnt, rc_int_hi == 2 and rc_int_lo == 2, f"Invalid intervals must exit 2: {rc_int_hi}, {rc_int_lo}")

            p_corrupt = td / "corrupt.mp4"
            p_corrupt.write_bytes(b"not a valid mp4 stream")
            _, rc_corrupt = postprod_kit.generate_review_sheets(p_corrupt, td / "rs_corrupt", interval_s=1.0)
            _check(p_cnt, rc_corrupt == 2, f"Corrupt video must exit 2, got {rc_corrupt}")

            rs_hdr, rc_hdr = postprod_kit.generate_review_sheets(p_hdr, td / "rs_hdr", interval_s=1.0)
            _check(p_cnt, rc_hdr == 2 and rs_hdr.get("error_code") == "UNSUPPORTED_HDR_COLORSPACE", f"HDR review-sheet must reject with exit 2: {rs_hdr}")

            with mock.patch.object(postprod_kit, "_has_mod", side_effect=lambda name: False if name == "PIL" else orig_has_mod(name)):
                rs_nopil, rc_nopil = postprod_kit.generate_review_sheets(p_rs_final, td / "rs_nopil", interval_s=1.0)
            _check(p_cnt, rc_nopil == 2 and rs_nopil.get("error_code") == "MISSING_DEPENDENCY", f"Missing PIL must exit 2: {rs_nopil}")

        # 25. R2-P0-13 / A15: probe_framing_padding() public API, black bars, 16px/20px feather blur-pad, negatives & INCOMPLETE boundaries
        _check(
            p_cnt,
            getattr(postprod_kit, "FRAMING_PROBE_ALGORITHM_VERSION", None) == "1.0.0",
            "FRAMING_PROBE_ALGORITHM_VERSION must be '1.0.0'",
        )

        def _write_fp_mp4(
            out_fp: Path,
            frames_rgb: list[Any],
            *,
            fps: int = 24,
            rotation: int = 0,
            sar: Fraction | None = None,
            codec: str = "libx264",
            options: dict[str, str] | None = None,
        ) -> None:
            fh, fw = int(frames_rgb[0].shape[0]), int(frames_rgb[0].shape[1])
            with av.open(str(out_fp), mode="w") as cf:
                vsf = cf.add_stream(codec, rate=fps)
                vsf.width, vsf.height, vsf.pix_fmt = fw, fh, "yuv420p"
                if options:
                    vsf.options = dict(options)
                if rotation:
                    vsf.set_display_rotation(rotation)
                if sar is not None:
                    vsf.sample_aspect_ratio = sar
                    vsf.codec_context.sample_aspect_ratio = sar
                for fi, arr_f in enumerate(frames_rgb):
                    vff = av.VideoFrame.from_ndarray(arr_f, format="rgb24").reformat(format="yuv420p")
                    vff.pts = fi
                    vff.time_base = Fraction(1, fps)
                    for pkt in vsf.encode(vff):
                        cf.mux(pkt)
                for pkt in vsf.encode():
                    cf.mux(pkt)

        def _make_rich_scene(h: int, w: int, t_idx: int, seed: int = 42, gray_only: bool = False) -> Any:
            rng_s = np.random.default_rng(seed)
            yy_s, xx_s = np.mgrid[0:h, 0:w].astype(np.float32)
            dx_s, dy_s = t_idx * 4.0, t_idx * 2.5
            img_s = np.zeros((h, w, 3), dtype=np.float32)
            for ch_i, (f1, f2, ph) in enumerate([(0.06, 0.05, 0.3), (0.09, 0.07, 1.7), (0.05, 0.11, 2.9)]):
                img_s[:, :, ch_i] = (
                    115.0
                    + 48.0 * np.sin((xx_s + dx_s) * f1 + ph) * np.cos((yy_s + dy_s) * f2 + ph)
                    + 32.0 * np.sin(((xx_s - dx_s) + (yy_s + dy_s)) * 0.14 + ch_i)
                )
            for bk in range(6):
                bx = int((bk * 37 + t_idx * (5 + bk)) % max(1, w - 24))
                by = int((bk * 29 + t_idx * (3 + bk)) % max(1, h - 24))
                img_s[by : min(h, by + max(10, h // 6)), bx : min(w, bx + max(10, w // 6)), :] = [
                    ((bk * 73 + 60) % 210) + 25,
                    ((bk * 131 + 40) % 210) + 25,
                    ((bk * 197 + 80) % 210) + 25,
                ]
            noise_s = rng_s.normal(0.0, 14.0, size=(h, w, 3))
            out_s = np.clip(np.roll(noise_s, shift=(t_idx * 2, t_idx * 3), axis=(0, 1)) + img_s, 12, 244).astype(np.uint8)
            if gray_only:
                gv = (0.2126 * out_s[:, :, 0] + 0.7152 * out_s[:, :, 1] + 0.0722 * out_s[:, :, 2]).astype(np.uint8)
                out_s = np.stack([gv, gv, gv], axis=-1)
            return out_s

        def _fast_blur_rgb(arr_rgb: Any, sigma: float) -> Any:
            bh, bw = int(arr_rgb.shape[0]), int(arr_rgb.shape[1])
            if max(bh, bw) > 360:
                sh, sw = max(32, bh // 4), max(32, bw // 4)
                sm = postprod_kit._fp_resize_2d(arr_rgb, sh, sw, np)
                bl = postprod_kit._fp_gaussian_blur_2d(sm, sigma / 4.0, np)
                return postprod_kit._fp_resize_2d(bl, bh, bw, np)
            return postprod_kit._fp_gaussian_blur_2d(arr_rgb, sigma, np)

        def _make_blur_pad_frame(
            h: int,
            w: int,
            d: int,
            feather: int,
            sigma: float,
            t_idx: int,
            *,
            mode: str = "zoom_cover",
            darken: float = 1.0,
            axis: str = "tb",
            feather_style: str = "inward",
            gray_only: bool = False,
            diff_bg: bool = False,
        ) -> Any:
            if axis == "lr":
                return _make_blur_pad_frame(
                    w,
                    h,
                    d,
                    feather,
                    sigma,
                    t_idx,
                    mode=mode,
                    darken=darken,
                    axis="tb",
                    feather_style=feather_style,
                    gray_only=gray_only,
                    diff_bg=diff_bg,
                ).transpose(1, 0, 2).copy()
            fg_b = _make_rich_scene(h - 2 * d, w, t_idx, seed=101, gray_only=gray_only)
            if diff_bg:
                bg_b = _fast_blur_rgb(_make_rich_scene(h, w, 0, seed=999, gray_only=gray_only), sigma) * darken
            elif mode == "stretch":
                bg_b = _fast_blur_rgb(postprod_kit._fp_resize_2d(fg_b, h, w, np), sigma) * darken
            else:
                cw_b = max(8, int(round(w * (h - 2 * d) / float(h))))
                x0_b = (w - cw_b) // 2
                bg_b = _fast_blur_rgb(postprod_kit._fp_resize_2d(fg_b[:, x0_b : x0_b + cw_b, :], h, w, np), sigma) * darken
            al_b = np.zeros((h, 1, 1), dtype=np.float32)
            al_b[d : h - d, 0, 0] = 1.0
            full_fg_b = np.zeros((h, w, 3), dtype=np.float32)
            full_fg_b[d : h - d] = fg_b
            if d > 0:
                full_fg_b[:d] = fg_b[0:1]
                full_fg_b[h - d :] = fg_b[-1:]
            if feather > 0:
                if feather_style == "inward":
                    for fi_k in range(feather):
                        tv = (fi_k + 0.5) / float(feather)
                        if d + fi_k < h // 2:
                            al_b[d + fi_k, 0, 0] = tv
                        if (h - 1 - d - fi_k) >= h // 2:
                            al_b[h - 1 - d - fi_k, 0, 0] = tv
                else:
                    half_f = feather // 2
                    for fi_k in range(feather):
                        tv = (fi_k + 0.5) / float(feather)
                        yt_f, yb_f = d - half_f + fi_k, (h - d) + half_f - 1 - fi_k
                        if 0 <= yt_f < h // 2:
                            al_b[yt_f, 0, 0] = tv
                        if h // 2 <= yb_f < h:
                            al_b[yb_f, 0, 0] = tv
            return np.clip(al_b * full_fg_b + (1.0 - al_b) * bg_b, 0, 255).astype(np.uint8)

        def _assert_fp_schema(res_fp: dict[str, Any], label: str) -> None:
            req_keys = {
                "algorithm_version",
                "status",
                "verdict",
                "backend",
                "reason_codes",
                "display_width",
                "display_height",
                "rotation_deg",
                "sar",
                "duration_s",
                "sampled_timestamps_s",
                "valid_frame_count",
                "skipped_dark_frames",
                "scores",
                "detections",
                "notes",
            }
            _check(p_cnt, req_keys.issubset(res_fp.keys()), f"{label}: missing schema keys: {req_keys - set(res_fp.keys())}")
            _check(p_cnt, res_fp["algorithm_version"] == "1.0.0", f"{label}: wrong algorithm_version: {res_fp['algorithm_version']}")
            _check(p_cnt, res_fp["status"] == res_fp["verdict"], f"{label}: status/verdict mismatch: {res_fp}")
            _check(p_cnt, res_fp["backend"] in {"pyav", "ffmpeg", "none"}, f"{label}: invalid backend: {res_fp['backend']}")
            ts_list = res_fp["sampled_timestamps_s"]
            _check(
                p_cnt,
                all(ts_list[k + 1] > ts_list[k] for k in range(len(ts_list) - 1)),
                f"{label}: sampled_timestamps_s not strictly increasing: {ts_list}",
            )
            sc_keys = {"letterbox_ratio", "pillarbox_ratio", "blur_pad_ratio", "blur_pad_feather_ratio", "max_border_depth_ratio"}
            _check(p_cnt, sc_keys.issubset(res_fp["scores"].keys()), f"{label}: missing scores keys: {res_fp['scores']}")
            json.dumps(res_fp, allow_nan=False)

        # (25a) Positives: 720x1280 188px LB, 2.39:1 38.2% LB, 0.2% white-text LB, 1280x720 PB, rotated 90/270 PB->LB
        f_lb188 = []
        for fi in range(16):
            fr_m = _make_rich_scene(1280, 720, fi)
            fr_m[:188, :] = 0
            fr_m[-188:, :] = 0
            f_lb188.append(fr_m)
        p_fp_lb188 = td / "fp_lb188.mp4"
        _write_fp_mp4(p_fp_lb188, f_lb188)
        r_lb188 = postprod_kit.probe_framing_padding(p_fp_lb188)
        _assert_fp_schema(r_lb188, "lb188")
        _check(
            p_cnt,
            r_lb188["status"] == "HARD_FAIL"
            and "LETTERBOX_DETECTED" in r_lb188["reason_codes"]
            and r_lb188["scores"]["letterbox_ratio"] >= 0.9
            and r_lb188["detections"]
            and r_lb188["detections"][0]["axis"] == "top_bottom",
            f"720x1280 188px letterbox must HARD_FAIL: {r_lb188}",
        )

        # Probe integration check (both PyAV _probe_with_pyav and screen_recording=True non-exemption)
        pr_lb = postprod_kit._probe_with_pyav(p_fp_lb188, [], True, True, "normal")
        _check(
            p_cnt,
            pr_lb["pass"] is False
            and "framing_padding" in pr_lb["checks_run"]
            and pr_lb["framing_padding"]["status"] == "HARD_FAIL"
            and pr_lb["framing_padding"].get("screen_recording_context") is True,
            f"screen_recording=True must NOT exempt letterbox in probe: {pr_lb}",
        )

        f_lb239 = []
        for fi in range(16):
            fr_m = _make_rich_scene(1280, 720, fi)
            fr_m[:489, :] = 0
            fr_m[-489:, :] = 0
            f_lb239.append(fr_m)
        p_fp_lb239 = td / "fp_lb239.mp4"
        _write_fp_mp4(p_fp_lb239, f_lb239)
        r_lb239 = postprod_kit.probe_framing_padding(p_fp_lb239)
        _assert_fp_schema(r_lb239, "lb239")
        _check(
            p_cnt,
            r_lb239["status"] == "HARD_FAIL"
            and "LETTERBOX_DETECTED" in r_lb239["reason_codes"]
            and r_lb239["scores"]["max_border_depth_ratio"] >= 0.36,
            f"2.39:1 38.2% letterbox must HARD_FAIL: {r_lb239}",
        )

        f_lbtxt = []
        for fi in range(16):
            fr_m = _make_rich_scene(1280, 720, fi)
            fr_m[:188, :] = 0
            fr_m[-188:, :] = 0
            fr_m[80:94, 180:540:6] = 255
            fr_m[1280 - 100 : 1280 - 86, 180:540:6] = 255
            f_lbtxt.append(fr_m)
        p_fp_lbtxt = td / "fp_lbtxt.mp4"
        _write_fp_mp4(p_fp_lbtxt, f_lbtxt)
        r_lbtxt = postprod_kit.probe_framing_padding(p_fp_lbtxt)
        _assert_fp_schema(r_lbtxt, "lbtxt")
        _check(
            p_cnt,
            r_lbtxt["status"] == "HARD_FAIL" and "LETTERBOX_DETECTED" in r_lbtxt["reason_codes"],
            f"Letterbox with 0.2% white text must HARD_FAIL: {r_lbtxt}",
        )

        f_pb188 = []
        for fi in range(16):
            fr_m = _make_rich_scene(720, 1280, fi)
            fr_m[:, :188] = 0
            fr_m[:, -188:] = 0
            f_pb188.append(fr_m)
        p_fp_pb = td / "fp_pb188.mp4"
        _write_fp_mp4(p_fp_pb, f_pb188)
        r_pb = postprod_kit.probe_framing_padding(p_fp_pb)
        _assert_fp_schema(r_pb, "pb188")
        _check(
            p_cnt,
            r_pb["status"] == "HARD_FAIL"
            and "PILLARBOX_DETECTED" in r_pb["reason_codes"]
            and r_pb["detections"][0]["axis"] == "left_right",
            f"1280x720 pillarbox must HARD_FAIL: {r_pb}",
        )

        for rot_deg in (90, 270):
            p_rot_pb = td / f"fp_pb_rot{rot_deg}.mp4"
            _write_fp_mp4(p_rot_pb, f_pb188, rotation=rot_deg)
            r_rpb = postprod_kit.probe_framing_padding(p_rot_pb)
            _assert_fp_schema(r_rpb, f"pb_rot{rot_deg}")
            _check(
                p_cnt,
                r_rpb["status"] == "HARD_FAIL"
                and "LETTERBOX_DETECTED" in r_rpb["reason_codes"]
                and r_rpb["display_width"] == 720
                and r_rpb["display_height"] == 1280
                and r_rpb["rotation_deg"] in (90, 270),
                f"Rotated {rot_deg}deg pillarbox must normalize to portrait LETTERBOX: {r_rpb}",
            )

        # (25b) Positives: hard-seam blur-pad, 16px & 20px feathered blur-pad (17.5%, 34.1%, LR, HD 720x1280, grayscale), local shot
        p_bp_hard = td / "fp_bp_hard.mp4"
        _write_fp_mp4(p_bp_hard, [_make_blur_pad_frame(640, 360, 112, 0, 12.0, fi) for fi in range(16)])
        r_bph = postprod_kit.probe_framing_padding(p_bp_hard)
        _assert_fp_schema(r_bph, "bp_hard")
        _check(
            p_cnt,
            r_bph["status"] == "HARD_FAIL"
            and "BLUR_PAD_DETECTED" in r_bph["reason_codes"]
            and r_bph["scores"]["blur_pad_ratio"] >= 0.9
            and r_bph["scores"]["blur_pad_feather_ratio"] == 0.0,
            f"Hard-seam blur-pad must HARD_FAIL via Branch A: {r_bph}",
        )

        feather_specs = [
            ("f16_center_17p", 320, 180, 56, 16, 10.0, "zoom_cover", 1.0, "tb", "centered", False),
            ("f16_inward_17p", 320, 180, 56, 16, 10.0, "stretch", 1.0, "tb", "inward", False),
            ("f16_34p_16x9in9x16", 320, 180, 109, 16, 10.0, "zoom_cover", 1.0, "tb", "inward", False),
            ("f20_darkened_17p", 320, 180, 56, 20, 10.0, "zoom_cover", 0.65, "tb", "inward", False),
            ("f20_34p_16x9in9x16", 320, 180, 109, 20, 10.0, "zoom_cover", 1.0, "tb", "inward", False),
            ("f20_gray_180x320", 320, 180, 56, 20, 10.0, "zoom_cover", 1.0, "tb", "inward", True),
            ("f20_hd_720x1280", 1280, 720, 224, 20, 20.0, "zoom_cover", 1.0, "tb", "inward", False),
            ("f16_lr_320x180", 180, 320, 64, 16, 10.0, "zoom_cover", 1.0, "lr", "inward", False),
        ]
        for fname_f, fh_f, fw_f, fd_f, fth_f, fsig_f, fmode_f, fdk_f, fax_f, fsty_f, fgo_f in feather_specs:
            p_fth = td / f"fp_{fname_f}.mp4"
            _write_fp_mp4(
                p_fth,
                [
                    _make_blur_pad_frame(
                        fh_f,
                        fw_f,
                        fd_f,
                        fth_f,
                        fsig_f,
                        fi,
                        mode=fmode_f,
                        darken=fdk_f,
                        axis=fax_f,
                        feather_style=fsty_f,
                        gray_only=fgo_f,
                    )
                    for fi in range(16)
                ],
            )
            r_fth = postprod_kit.probe_framing_padding(p_fth)
            _assert_fp_schema(r_fth, fname_f)
            _check(
                p_cnt,
                r_fth["status"] == "HARD_FAIL"
                and "BLUR_PAD_FEATHERED_DETECTED" in r_fth["reason_codes"]
                and r_fth["scores"]["blur_pad_feather_ratio"] >= 0.70,
                f"Feathered blur-pad {fname_f} must HARD_FAIL with BLUR_PAD_FEATHERED_DETECTED: {r_fth}",
            )
            if fname_f == "f20_darkened_17p":
                p_fth_t4 = td / f"fp_{fname_f}_t4.mp4"
                _write_fp_mp4(
                    p_fth_t4,
                    [
                        _make_blur_pad_frame(
                            fh_f,
                            fw_f,
                            fd_f,
                            fth_f,
                            fsig_f,
                            fi,
                            mode=fmode_f,
                            darken=fdk_f,
                            axis=fax_f,
                            feather_style=fsty_f,
                            gray_only=fgo_f,
                        )
                        for fi in range(16)
                    ],
                    options={"crf": "23", "threads": "4"},
                )
                r_fth_t4 = postprod_kit.probe_framing_padding(p_fth_t4)
                _assert_fp_schema(r_fth_t4, f"{fname_f}_t4")
                _check(
                    p_cnt,
                    r_fth_t4["status"] == "HARD_FAIL"
                    and "BLUR_PAD_FEATHERED_DETECTED" in r_fth_t4["reason_codes"]
                    and r_fth_t4["scores"]["blur_pad_feather_ratio"] >= 0.70,
                    f"Feathered blur-pad {fname_f} (threads=4) must HARD_FAIL: {r_fth_t4}",
                )

        # Local 1.5s padded shot inside 5.0s clean clip (anti-dilution test)
        f_local_pad = [_make_rich_scene(320, 180, fi) for fi in range(36)]
        f_local_pad += [_make_blur_pad_frame(320, 180, 56, 16, 10.0, fi) for fi in range(36, 72)]
        f_local_pad += [_make_rich_scene(320, 180, fi) for fi in range(72, 120)]
        p_local_pad = td / "fp_local_1_5s.mp4"
        _write_fp_mp4(p_local_pad, f_local_pad)
        r_loc = postprod_kit.probe_framing_padding(p_local_pad)
        _assert_fp_schema(r_loc, "local_pad")
        _check(
            p_cnt,
            r_loc["status"] == "HARD_FAIL"
            and "BLUR_PAD_FEATHERED_DETECTED" in r_loc["reason_codes"]
            and 0.15 <= r_loc["scores"]["blur_pad_feather_ratio"] <= 0.55,
            f"Local 1.5s/5s feathered blur-pad must HARD_FAIL without clip-wide dilution: {r_loc}",
        )

        # (25c) Negatives (ALL MUST PASS with 0 false positives)
        yy_n, xx_n = np.mgrid[0:320, 0:180].astype(np.float32)
        rng_n = np.random.default_rng(77)
        f_night = []
        for fi in range(16):
            grad_n = 8.0 + 24.0 * np.exp(-((yy_n - 165.0) / 76.0) ** 2)
            img_n = np.stack([grad_n, grad_n * 0.95, grad_n * 1.1], axis=-1) + rng_n.normal(0.0, 4.5, size=(320, 180, 3))
            cx_n = 90.0 + 20.0 * math.sin(fi * 0.25)
            for px_n, py_n, rad_n in ((cx_n, 160.0, 22.0), (45.0, 150.0, 12.0), (140.0, 175.0, 14.0)):
                glow_n = np.exp(-((xx_n - px_n) ** 2 + (yy_n - py_n) ** 2) / (2.0 * rad_n ** 2))
                img_n[:, :, 0] += 180.0 * glow_n
                img_n[:, :, 1] += 145.0 * glow_n
                img_n[:, :, 2] += 85.0 * glow_n
            f_night.append(np.clip(img_n, 0, 255).astype(np.uint8))
        p_neg_night = td / "fp_neg_night.mp4"
        _write_fp_mp4(p_neg_night, f_night)
        r_neg_night = postprod_kit.probe_framing_padding(p_neg_night)
        _assert_fp_schema(r_neg_night, "neg_night")
        _check(p_cnt, r_neg_night["status"] == "PASS", f"Dark night scene must PASS: {r_neg_night}")

        f_white = []
        for fi in range(16):
            img_w = np.full((320, 180, 3), 248, dtype=np.uint8)
            img_w[90:230, 40:140] = _make_rich_scene(140, 100, fi, seed=202)
            f_white.append(img_w)
        p_neg_white = td / "fp_neg_white.mp4"
        _write_fp_mp4(p_neg_white, f_white)
        r_neg_white = postprod_kit.probe_framing_padding(p_neg_white)
        _assert_fp_schema(r_neg_white, "neg_white")
        _check(p_cnt, r_neg_white["status"] == "PASS", f"Pure white studio must PASS: {r_neg_white}")

        bg_bokeh = _fast_blur_rgb(_make_rich_scene(320, 180, 0, seed=999), 10.0)
        f_dof_p = []
        for fi in range(16):
            fg_p = _make_rich_scene(320, 180, fi, seed=303)
            cx_p = 90.0 + 10.0 * math.sin(fi * 0.3)
            dist_p = ((xx_n - cx_p) / 50.0) ** 2 + ((yy_n - 160.0) / 96.0) ** 2
            al_p = np.clip(1.0 - (dist_p - 0.85) / 0.35, 0.0, 1.0)[:, :, None]
            f_dof_p.append(np.clip(al_p * fg_p + (1.0 - al_p) * bg_bokeh, 0, 255).astype(np.uint8))
        p_neg_dof = td / "fp_neg_dof_portrait.mp4"
        _write_fp_mp4(p_neg_dof, f_dof_p)
        r_neg_dof = postprod_kit.probe_framing_padding(p_neg_dof)
        _assert_fp_schema(r_neg_dof, "neg_dof_portrait")
        _check(p_cnt, r_neg_dof["status"] == "PASS", f"Shallow DOF portrait must PASS: {r_neg_dof}")

        p_neg_dof_band = td / "fp_neg_dof_band.mp4"
        _write_fp_mp4(p_neg_dof_band, [_make_blur_pad_frame(320, 180, 56, 16, 10.0, fi, diff_bg=True) for fi in range(16)])
        r_neg_dof_band = postprod_kit.probe_framing_padding(p_neg_dof_band)
        _assert_fp_schema(r_neg_dof_band, "neg_dof_band")
        _check(p_cnt, r_neg_dof_band["status"] == "PASS", f"Independent-background shallow DOF band must PASS: {r_neg_dof_band}")

        f_table = []
        dy_tb, dx_tb = np.mgrid[0:80, 0:180].astype(np.float32)
        desk_surf = np.clip(
            np.stack([140.0 + 15.0 * np.sin(dx_tb * 0.03), 120.0 + 10.0 * np.cos(dy_tb * 0.05), 100.0 + 8.0 * np.sin(dx_tb * 0.02)], axis=-1),
            0,
            255,
        ).astype(np.uint8)
        for fi in range(16):
            img_tb = _make_rich_scene(320, 180, fi, seed=505)
            img_tb[240:] = desk_surf
            f_table.append(img_tb)
        p_neg_table = td / "fp_neg_tabletop.mp4"
        _write_fp_mp4(p_neg_table, f_table)
        r_neg_table = postprod_kit.probe_framing_padding(p_neg_table)
        _assert_fp_schema(r_neg_table, "neg_tabletop")
        _check(p_cnt, r_neg_table["status"] == "PASS", f"Single-sided tabletop horizontal line must PASS: {r_neg_table}")

        rng_cab = np.random.default_rng(606)
        cab_t = np.clip(42.0 + rng_cab.normal(0.0, 12.0, size=(56, 180, 3)), 20, 90).astype(np.uint8)
        cab_b = np.clip(42.0 + rng_cab.normal(0.0, 12.0, size=(56, 180, 3)), 20, 90).astype(np.uint8)
        f_cab = []
        for fi in range(16):
            img_c = _make_rich_scene(320, 180, fi, seed=607)
            img_c[:56] = cab_t
            img_c[-56:] = cab_b
            f_cab.append(img_c)
        p_neg_cab = td / "fp_neg_cabinet.mp4"
        _write_fp_mp4(p_neg_cab, f_cab)
        r_neg_cab = postprod_kit.probe_framing_padding(p_neg_cab)
        _assert_fp_schema(r_neg_cab, "neg_cabinet")
        _check(p_cnt, r_neg_cab["status"] == "PASS", f"Symmetric sharp dark picture frame must PASS: {r_neg_cab}")

        # Legacy 64x64@10fps 1.2s (12 frames < 16) fixtures must PASS cleanly (no false INCOMPLETE)
        for pat_64 in ("solid", "distinct", "mirror"):
            if pat_64 == "solid":
                arr64 = np.full((64, 64, 3), 60, dtype=np.uint8)
            elif pat_64 == "distinct":
                r64 = np.random.default_rng(20261220)
                arr64 = np.zeros((64, 64, 3), dtype=np.uint8)
                arr64[:, :32, :] = r64.integers(20, 90, size=(64, 32, 3), dtype=np.uint8)
                arr64[:, 32:, :] = r64.integers(160, 240, size=(64, 32, 3), dtype=np.uint8)
            else:
                r64 = np.random.default_rng(20261221)
                h64 = r64.integers(30, 220, size=(64, 32, 3), dtype=np.uint8)
                arr64 = np.concatenate([h64, h64], axis=1)
            p_64 = td / f"fp_neg_64_{pat_64}.mp4"
            _write_fp_mp4(p_64, [arr64 for _ in range(12)], fps=10, codec="mpeg4")
            r_64 = postprod_kit.probe_framing_padding(p_64)
            _assert_fp_schema(r_64, f"neg_64_{pat_64}")
            _check(
                p_cnt,
                r_64["status"] == "PASS" and r_64["valid_frame_count"] == 12,
                f"Short 64x64@10fps {pat_64} fixture must PASS with 12 valid frames: {r_64}",
            )

        # Non-1:1 SAR normalization check
        p_sar = td / "fp_neg_sar43.mp4"
        _write_fp_mp4(p_sar, [_make_rich_scene(120, 160, fi) for fi in range(12)], sar=Fraction(4, 3))
        r_sar = postprod_kit.probe_framing_padding(p_sar)
        _assert_fp_schema(r_sar, "neg_sar43")
        _check(
            p_cnt,
            r_sar["status"] == "PASS"
            and r_sar["display_width"] == 213
            and r_sar["display_height"] == 120
            and abs(r_sar["sar"] - (4.0 / 3.0)) < 0.01,
            f"SAR 4:3 clean video must normalize display_width=213 and PASS: {r_sar}",
        )

        # (25d) Incomplete & error boundaries + dual-backend FFmpeg parity + VFR retention
        with mock.patch.object(postprod_kit, "_has_mod", side_effect=lambda name: False if name == "numpy" else orig_has_mod(name)):
            r_fp_nonp = postprod_kit.probe_framing_padding(p_fp_lb188)
            _assert_fp_schema(r_fp_nonp, "no_numpy")
            _check(
                p_cnt,
                r_fp_nonp["status"] == "INCOMPLETE"
                and "NUMPY_UNAVAILABLE" in r_fp_nonp["reason_codes"]
                and "FRAMING_PROBE_INCOMPLETE" in r_fp_nonp["reason_codes"],
                f"Missing NumPy must return INCOMPLETE: {r_fp_nonp}",
            )
            pr_nonp_clean = postprod_kit._probe_with_pyav(p_24, [], False, False, "normal")
            _check(
                p_cnt,
                pr_nonp_clean["status"] == "INCOMPLETE"
                and pr_nonp_clean["pass"] is False
                and "framing_padding" in pr_nonp_clean["checks_missing"],
                f"probe without NumPy must return INCOMPLETE (never PASS): {pr_nonp_clean}",
            )

        p_allblack = td / "fp_inc_allblack.mp4"
        _write_fp_mp4(p_allblack, [np.zeros((120, 160, 3), dtype=np.uint8) for _ in range(16)], codec="mpeg4")
        r_allblack = postprod_kit.probe_framing_padding(p_allblack)
        _assert_fp_schema(r_allblack, "allblack")
        _check(
            p_cnt,
            r_allblack["status"] == "INCOMPLETE"
            and "ALL_DARK_FRAMES" in r_allblack["reason_codes"]
            and r_allblack["valid_frame_count"] == 0
            and r_allblack["skipped_dark_frames"] >= 16,
            f"All-black video must return INCOMPLETE: {r_allblack}",
        )

        p_fp_corrupt = td / "fp_inc_corrupt.mp4"
        p_fp_corrupt.write_bytes(b"corrupt_non_video_payload")
        r_fp_corrupt = postprod_kit.probe_framing_padding(p_fp_corrupt)
        _assert_fp_schema(r_fp_corrupt, "corrupt")
        _check(
            p_cnt,
            r_fp_corrupt["status"] == "INCOMPLETE" and "DECODE_FAILED" in r_fp_corrupt["reason_codes"],
            f"Corrupt media must return INCOMPLETE: {r_fp_corrupt}",
        )

        class _ZeroFpProxy:
            def __init__(self, inner: Any) -> None:
                self._inner = inner
                self.streams = inner.streams
                self.duration = inner.duration

            def decode(self, video: int = 0) -> Any:
                return iter(())

            def close(self) -> None:
                self._inner.close()

        orig_av_open_fp = av.open
        with mock.patch.object(av, "open", side_effect=lambda p, *a, **kw: _ZeroFpProxy(orig_av_open_fp(p, *a, **kw))):
            r_fp_0f = postprod_kit.probe_framing_padding(p_fp_lb188)
        _assert_fp_schema(r_fp_0f, "zero_frames")
        _check(
            p_cnt,
            r_fp_0f["status"] == "INCOMPLETE" and "NO_VALID_FRAMES" in r_fp_0f["reason_codes"],
            f"0-frame stream must return INCOMPLETE: {r_fp_0f}",
        )

        # Mocked FFmpeg CLI backend parity (rotated 90deg pillarbox -> LETTERBOX_DETECTED, feathered blur-pad -> BLUR_PAD_FEATHERED_DETECTED)
        ff_pb_frames = []
        for fi in range(16):
            fr_ff = _make_rich_scene(180, 320, fi)
            fr_ff[:, :50] = 0
            fr_ff[:, -50:] = 0
            ff_pb_frames.append(fr_ff)
        ff_pb_bytes = b"".join(fr_ff.tobytes() for fr_ff in ff_pb_frames)
        ff_meta_rot = {
            "format": {"duration": "0.6667"},
            "streams": [
                {
                    "codec_type": "video",
                    "width": 320,
                    "height": 180,
                    "avg_frame_rate": "24/1",
                    "sample_aspect_ratio": "1:1",
                    "side_data_list": [{"side_data_type": "Display Matrix", "rotation": 90}],
                }
            ],
        }
        ff_pts_meta = {"frames": [{"pts_time": f"{fi / 24.0:.6f}"} for fi in range(16)]}
        p_ff_dummy = td / "fp_ff_mock.mp4"
        p_ff_dummy.write_bytes(b"placeholder")

        class _FpFakePopen:
            def __init__(self, payload: bytes, rc: int = 0) -> None:
                self.stdout = io.BytesIO(payload)
                self.stderr = io.BytesIO(b"")
                self._rc = rc

            def wait(self, timeout: int = 60) -> int:
                return self._rc

        def _ff_fake_run(cmd: list[str], **kwargs: Any) -> Any:
            if "-show_frames" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(ff_pts_meta), stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(ff_meta_rot), stderr="")

        with mock.patch.object(postprod_kit, "_has_mod", side_effect=lambda name: False if name == "av" else orig_has_mod(name)), mock.patch.object(
            postprod_kit.shutil, "which", side_effect=lambda b: b if b in ("ffmpeg", "ffprobe") else None
        ), mock.patch.object(postprod_kit.subprocess, "run", side_effect=_ff_fake_run), mock.patch.object(
            postprod_kit.subprocess, "Popen", return_value=_FpFakePopen(ff_pb_bytes, 0)
        ):
            r_ff_rot = postprod_kit.probe_framing_padding(p_ff_dummy)
        _assert_fp_schema(r_ff_rot, "ffmpeg_rot90")
        _check(
            p_cnt,
            r_ff_rot["backend"] == "ffmpeg"
            and r_ff_rot["status"] == "HARD_FAIL"
            and "LETTERBOX_DETECTED" in r_ff_rot["reason_codes"]
            and r_ff_rot["display_width"] == 180
            and r_ff_rot["display_height"] == 320
            and r_ff_rot["rotation_deg"] == 270,
            f"FFmpeg backend rotated pillarbox must match PyAV LETTERBOX_DETECTED: {r_ff_rot}",
        )

        # VFR video still hard-fails probe while reporting framing_padding cleanly
        res_vfr_fp = postprod_kit._probe_with_pyav(p_vfr, [], True, False, "normal")
        _check(
            p_cnt,
            res_vfr_fp["pass"] is False
            and res_vfr_fp["video"]["vfr_detected"] is True
            and res_vfr_fp["framing_padding"]["status"] == "PASS",
            f"VFR clip must retain VFR hard fail while framing_padding reports PASS: {res_vfr_fp}",
        )

        # (25e) R2-BUG-P0-12 + P1-07 + P1-08 adversarial counterexamples
        def _make_asym_blur_pad_frame(
            h: int,
            w: int,
            d_top: int,
            d_bot: int,
            feather: int,
            sigma: float,
            t_idx: int,
            *,
            mode: str = "zoom_cover",
        ) -> Any:
            fg_h = h - d_top - d_bot
            fg_a = _make_rich_scene(fg_h, w, t_idx, seed=101)
            if mode == "stretch":
                bg_a = _fast_blur_rgb(postprod_kit._fp_resize_2d(fg_a, h, w, np), sigma)
            else:
                cw_a = max(8, int(round(w * fg_h / float(h))))
                x0_a = (w - cw_a) // 2
                bg_a = _fast_blur_rgb(postprod_kit._fp_resize_2d(fg_a[:, x0_a : x0_a + cw_a, :], h, w, np), sigma)
            al_a = np.zeros((h, 1, 1), dtype=np.float32)
            al_a[d_top : h - d_bot, 0, 0] = 1.0
            full_fg_a = np.zeros((h, w, 3), dtype=np.float32)
            full_fg_a[d_top : h - d_bot] = fg_a
            if d_top > 0:
                full_fg_a[:d_top] = fg_a[0:1]
            if d_bot > 0:
                full_fg_a[h - d_bot :] = fg_a[-1:]
            if feather > 0:
                for fk in range(feather):
                    tv = (fk + 0.5) / float(feather)
                    if d_top > 0 and d_top + fk < h - d_bot:
                        al_a[d_top + fk, 0, 0] = min(al_a[d_top + fk, 0, 0], tv)
                    if d_bot > 0 and h - 1 - d_bot - fk >= d_top:
                        al_a[h - 1 - d_bot - fk, 0, 0] = min(al_a[h - 1 - d_bot - fk, 0, 0], tv)
            return np.clip(al_a * full_fg_a + (1.0 - al_a) * bg_a, 0, 255).astype(np.uint8)

        # Eccentric 76/36px and single-sided 112/0px feathered blur-pad (16px & 20px)
        for asym_lbl, dt_a, db_a, fth_a, mode_a in [
            ("ecc_76_36_f16_zc", 76, 36, 16, "zoom_cover"),
            ("ecc_76_36_f20_st", 76, 36, 20, "stretch"),
            ("single_112_0_f16_zc", 112, 0, 16, "zoom_cover"),
            ("single_112_0_f20_st", 112, 0, 20, "stretch"),
        ]:
            p_asym = td / f"fp_{asym_lbl}.mp4"
            _write_fp_mp4(p_asym, [_make_asym_blur_pad_frame(320, 180, dt_a, db_a, fth_a, 10.0, fi, mode=mode_a) for fi in range(16)])
            r_asym = postprod_kit.probe_framing_padding(p_asym)
            _assert_fp_schema(r_asym, asym_lbl)
            _check(
                p_cnt,
                r_asym["status"] == "HARD_FAIL"
                and "BLUR_PAD_FEATHERED_DETECTED" in r_asym["reason_codes"]
                and r_asym["scores"]["blur_pad_feather_ratio"] >= 0.80,
                f"Asymmetric feathered blur-pad {asym_lbl} must HARD_FAIL: {r_asym}",
            )

        # Feathered blur-pad with 56px white text overlaid at bottom (HD 1280x720 bold glyphs + thin stripes, and SD 320x180)
        f_fth_txt_hd = []
        for fi in range(16):
            fr_wt = _make_blur_pad_frame(1280, 720, 224, 20, 20.0, fi)
            for gx in range(120, 600, 22):
                fr_wt[1280 - 140 : 1280 - 84, gx : gx + 8] = 255
            f_fth_txt_hd.append(fr_wt)
        p_fth_txt_hd = td / "fp_fth_txt56_hd.mp4"
        _write_fp_mp4(p_fth_txt_hd, f_fth_txt_hd)
        r_fth_txt_hd = postprod_kit.probe_framing_padding(p_fth_txt_hd)
        _assert_fp_schema(r_fth_txt_hd, "fth_txt56_hd")
        _check(
            p_cnt,
            r_fth_txt_hd["status"] == "HARD_FAIL"
            and "BLUR_PAD_FEATHERED_DETECTED" in r_fth_txt_hd["reason_codes"]
            and r_fth_txt_hd["scores"]["blur_pad_feather_ratio"] >= 0.70,
            f"Feathered blur-pad + 56px white text (HD) must HARD_FAIL: {r_fth_txt_hd}",
        )

        f_fth_txt_sd = []
        for fi in range(16):
            fr_wt2 = _make_blur_pad_frame(320, 180, 72, 16, 10.0, fi)
            for gx2 in range(24, 156, 10):
                fr_wt2[320 - 62 : 320 - 6, gx2 : gx2 + 4] = 255
            f_fth_txt_sd.append(fr_wt2)
        p_fth_txt_sd = td / "fp_fth_txt56_sd.mp4"
        _write_fp_mp4(p_fth_txt_sd, f_fth_txt_sd)
        r_fth_txt_sd = postprod_kit.probe_framing_padding(p_fth_txt_sd)
        _assert_fp_schema(r_fth_txt_sd, "fth_txt56_sd")
        _check(
            p_cnt,
            r_fth_txt_sd["status"] == "HARD_FAIL"
            and "BLUR_PAD_FEATHERED_DETECTED" in r_fth_txt_sd["reason_codes"]
            and r_fth_txt_sd["scores"]["blur_pad_feather_ratio"] >= 0.70,
            f"Feathered blur-pad + 56px white text (SD) must HARD_FAIL: {r_fth_txt_sd}",
        )

        # 188px letterbox with high-density white text in black bars -> HARD_FAIL
        f_lb_dense_txt = []
        for fi in range(16):
            fr_dt = _make_rich_scene(1280, 720, fi)
            fr_dt[:188, :] = 0
            fr_dt[-188:, :] = 0
            fr_dt[50:130:4, 90:630:3] = 255
            fr_dt[1280 - 130 : 1280 - 50 : 4, 90:630:3] = 255
            f_lb_dense_txt.append(fr_dt)
        p_lb_dense_txt = td / "fp_lb188_dense_txt.mp4"
        _write_fp_mp4(p_lb_dense_txt, f_lb_dense_txt)
        r_lb_dense_txt = postprod_kit.probe_framing_padding(p_lb_dense_txt)
        _assert_fp_schema(r_lb_dense_txt, "lb188_dense_txt")
        _check(
            p_cnt,
            r_lb_dense_txt["status"] == "HARD_FAIL" and "LETTERBOX_DETECTED" in r_lb_dense_txt["reason_codes"],
            f"188px letterbox with dense white text must HARD_FAIL: {r_lb_dense_txt}",
        )
        p_lb_dense_txt_uf = td / "fp_lb188_dense_txt_ultrafast.mp4"
        _write_fp_mp4(p_lb_dense_txt_uf, f_lb_dense_txt, options={"preset": "ultrafast"})
        r_lb_dense_txt_uf = postprod_kit.probe_framing_padding(p_lb_dense_txt_uf)
        _assert_fp_schema(r_lb_dense_txt_uf, "lb188_dense_txt_ultrafast")
        _check(
            p_cnt,
            r_lb_dense_txt_uf["status"] == "HARD_FAIL" and "LETTERBOX_DETECTED" in r_lb_dense_txt_uf["reason_codes"],
            f"188px letterbox with dense white text (ultrafast) must HARD_FAIL: {r_lb_dense_txt_uf}",
        )

        # 20s video (480 frames @ 24fps) with opening 1.5s (36 frames) single-sided black bar -> HARD_FAIL
        f_20s_single = []
        for fi in range(480):
            fr_20 = _make_rich_scene(180, 120, fi % 24, seed=404)
            if fi < 36:
                fr_20[:28, :] = 0
            f_20s_single.append(fr_20)
        p_20s_single = td / "fp_20s_open_single_lb.mp4"
        _write_fp_mp4(p_20s_single, f_20s_single, fps=24, codec="mpeg4")
        r_20s_single = postprod_kit.probe_framing_padding(p_20s_single)
        _assert_fp_schema(r_20s_single, "20s_open_single_lb")
        _check(
            p_cnt,
            r_20s_single["status"] == "HARD_FAIL" and "LETTERBOX_DETECTED" in r_20s_single["reason_codes"],
            f"20s clip opening 1.5s single-sided black bar must HARD_FAIL: {r_20s_single}",
        )

        # 20s video (480 frames @ 24fps) with opening 1.5s (36 frames) narrow top+bottom black bars (~7.8% depth) -> HARD_FAIL
        f_20s_narrow = []
        for fi in range(480):
            fr_20n = _make_rich_scene(180, 120, fi % 24, seed=405)
            if fi < 36:
                fr_20n[:14, :] = 0
                fr_20n[-14:, :] = 0
            f_20s_narrow.append(fr_20n)
        p_20s_narrow = td / "fp_20s_open_narrow_lb.mp4"
        _write_fp_mp4(p_20s_narrow, f_20s_narrow, fps=24, codec="mpeg4")
        r_20s_narrow = postprod_kit.probe_framing_padding(p_20s_narrow)
        _assert_fp_schema(r_20s_narrow, "20s_open_narrow_lb")
        _check(
            p_cnt,
            r_20s_narrow["status"] == "HARD_FAIL" and "LETTERBOX_DETECTED" in r_20s_narrow["reason_codes"],
            f"20s clip opening 1.5s narrow top+bottom black bars must HARD_FAIL: {r_20s_narrow}",
        )

        # 10-bit YUV (yuv420p10le) left-right pillarbox on 5s (120 frames, local 1.5s) exercising fast-scan -> HARD_FAIL
        p_10bit_pb = td / "fp_10bit_pb.mp4"
        with av.open(str(p_10bit_pb), mode="w") as c10:
            s10 = c10.add_stream("libx264", rate=24)
            s10.width, s10.height, s10.pix_fmt = 320, 180, "yuv420p10le"
            for fi in range(120):
                arr10 = _make_rich_scene(180, 320, fi % 24, seed=406)
                if 20 <= fi < 56:
                    arr10[:, :50] = 0
                    arr10[:, -50:] = 0
                vf10 = av.VideoFrame.from_ndarray(arr10, format="rgb24").reformat(format="yuv420p10le")
                vf10.pts = fi
                vf10.time_base = Fraction(1, 24)
                for pkt in s10.encode(vf10):
                    c10.mux(pkt)
            for pkt in s10.encode():
                c10.mux(pkt)
        r_10bit = postprod_kit.probe_framing_padding(p_10bit_pb)
        _assert_fp_schema(r_10bit, "10bit_yuv_pb")
        _check(
            p_cnt,
            r_10bit["status"] == "HARD_FAIL" and "PILLARBOX_DETECTED" in r_10bit["reason_codes"],
            f"10-bit YUV local pillarbox must HARD_FAIL identically to 8-bit: {r_10bit}",
        )

        # Truncated file declaring 720 frames / 30s but only decoding 2 frames -> INCOMPLETE in both standalone and probe
        class _TruncStreamProxy:
            def __init__(self, inner_vs: Any) -> None:
                self._vs = inner_vs
                self.type = "video"
                self.width = inner_vs.width
                self.height = inner_vs.height
                self.average_rate = Fraction(24, 1)
                self.guessed_rate = Fraction(24, 1)
                self.time_base = Fraction(1, 24)
                self.frames = 720
                self.duration = 720
                self.sample_aspect_ratio = Fraction(1, 1)
                self.metadata = {}
                self.side_data = ()
                self.codec_context = inner_vs.codec_context

        class _TruncContainerProxy:
            def __init__(self, inner: Any) -> None:
                self._inner = inner
                self._v0 = _TruncStreamProxy(inner.streams.video[0])
                self.streams = [self._v0]
                self.duration = 30_000_000

            def decode(self, video: int = 0) -> Any:
                cnt_t = 0
                for fr in self._inner.decode(video=0):
                    yield fr
                    cnt_t += 1
                    if cnt_t >= 2:
                        break

            def close(self) -> None:
                self._inner.close()

        with mock.patch.object(av, "open", side_effect=lambda p, *a, **kw: _TruncContainerProxy(orig_av_open_fp(p, *a, **kw))):
            r_trunc = postprod_kit.probe_framing_padding(p_24)
        _assert_fp_schema(r_trunc, "truncated_720_2")
        _check(
            p_cnt,
            r_trunc["status"] == "INCOMPLETE"
            and "TRUNCATED_MEDIA" in r_trunc["reason_codes"]
            and "FRAMING_PROBE_INCOMPLETE" in r_trunc["reason_codes"],
            f"Declared 720 frames / 2 decoded must return INCOMPLETE: {r_trunc}",
        )

        with mock.patch.object(postprod_kit, "_probe_framing_padding_impl", return_value=r_trunc):
            pr_trunc = postprod_kit._probe_with_pyav(p_24, [], False, False, "normal")
        _check(
            p_cnt,
            pr_trunc["status"] == "INCOMPLETE" and pr_trunc["pass"] is False,
            f"Comprehensive probe with truncated framing result must return INCOMPLETE (never PASS): {pr_trunc}",
        )

        # Alternating 1-frame black bar / 1-frame clean must NOT bridge into consecutive run -> PASS
        f_alt_lb = []
        for fi in range(36):
            fr_al = _make_rich_scene(320, 180, fi, seed=407)
            if fi % 2 == 0:
                fr_al[:56, :] = 0
                fr_al[-56:, :] = 0
            f_alt_lb.append(fr_al)
        p_alt_lb = td / "fp_alt_1f_lb.mp4"
        _write_fp_mp4(p_alt_lb, f_alt_lb, fps=12, codec="mpeg4")
        r_alt_lb = postprod_kit.probe_framing_padding(p_alt_lb)
        _assert_fp_schema(r_alt_lb, "alt_1f_lb")
        _check(
            p_cnt,
            r_alt_lb["status"] == "PASS" and not r_alt_lb["detections"],
            f"Alternating 1-frame letterbox must NOT bridge into HARD_FAIL: {r_alt_lb}",
        )

        # Black frames between isolated black-bar flashes must break consecutive runs -> PASS
        f_blk_break = []
        for fi in range(48):
            if fi in (4, 5, 16, 17, 28, 29):
                fr_bb = _make_rich_scene(320, 180, fi, seed=408)
                fr_bb[:56, :] = 0
                fr_bb[-56:, :] = 0
            elif fi in (6, 7, 18, 19, 30, 31):
                fr_bb = np.zeros((320, 180, 3), dtype=np.uint8)
            else:
                fr_bb = _make_rich_scene(320, 180, fi, seed=408)
            f_blk_break.append(fr_bb)
        p_blk_break = td / "fp_black_breaks_runs.mp4"
        _write_fp_mp4(p_blk_break, f_blk_break, fps=24, codec="mpeg4")
        r_blk_break = postprod_kit.probe_framing_padding(p_blk_break)
        _assert_fp_schema(r_blk_break, "black_breaks_runs")
        _check(
            p_cnt,
            r_blk_break["status"] == "PASS",
            f"Black frames must break isolated black-bar clips without bridging: {r_blk_break}",
        )

        # Single-sided 40px black title bar with white text (<10% on 480p and 40/320) must NOT false HARD_FAIL
        for tb_lbl, tb_h, tb_w in [("title40_480", 480, 270), ("title40_320", 320, 180)]:
            f_title40 = []
            for fi in range(16):
                fr_t4 = _make_rich_scene(tb_h, tb_w, fi, seed=409)
                fr_t4[:40, :] = 0
                fr_t4[12:28:3, tb_w // 6 : (5 * tb_w) // 6 : 4] = 255
                f_title40.append(fr_t4)
            p_title40 = td / f"fp_neg_{tb_lbl}.mp4"
            _write_fp_mp4(p_title40, f_title40)
            r_title40 = postprod_kit.probe_framing_padding(p_title40)
            _assert_fp_schema(r_title40, tb_lbl)
            _check(
                p_cnt,
                r_title40["status"] == "PASS",
                f"Single-sided 40px black title bar with white text ({tb_lbl}) must PASS: {r_title40}",
            )

        # Natural continuous texture with gradual defocus (no copy/splice) must NOT false-positive -> PASS
        f_nat_defocus = []
        yy_gd, xx_gd = np.mgrid[0:320, 0:180].astype(np.float32)
        dist_gd = np.abs(yy_gd - 160.0) / 160.0
        for fi in range(16):
            dx_gd = fi * 4.0
            base_gd = np.zeros((320, 180, 3), dtype=np.float32)
            for ch_g, (f1_g, ph_g) in enumerate([(0.08, 0.3), (0.11, 1.5), (0.06, 2.7)]):
                base_gd[:, :, ch_g] = 120.0 + 55.0 * np.sin((xx_gd + dx_gd) * f1_g + ph_g) + 15.0 * np.cos(yy_gd * 0.01)
            rng_gd = np.random.default_rng(770 + fi)
            sharp_gd = np.clip(base_gd + rng_gd.normal(0.0, 14.0, size=(320, 180, 3)), 12, 244).astype(np.uint8)
            blur_gd = _fast_blur_rgb(sharp_gd, 10.0)
            al_gd = np.clip(1.0 - (dist_gd - 0.55) / 0.15, 0.0, 1.0)[:, :, None]
            f_nat_defocus.append(np.clip(al_gd * sharp_gd + (1.0 - al_gd) * blur_gd, 0, 255).astype(np.uint8))
        p_nat_defocus = td / "fp_neg_nat_gradual_defocus.mp4"
        _write_fp_mp4(p_nat_defocus, f_nat_defocus)
        r_nat_defocus = postprod_kit.probe_framing_padding(p_nat_defocus)
        _assert_fp_schema(r_nat_defocus, "nat_gradual_defocus")
        _check(
            p_cnt,
            r_nat_defocus["status"] == "PASS",
            f"Natural continuous gradual-defocus texture must PASS without false positive: {r_nat_defocus}",
        )

        # P1-08: FFmpeg vs PyAV parity when 1 PTS is missing AND when stream duration (1.2s) < container duration (2.0s)
        ff_meta_p108 = {
            "format": {"duration": "2.0000"},
            "streams": [
                {
                    "codec_type": "video",
                    "width": 320,
                    "height": 180,
                    "avg_frame_rate": "10/1",
                    "duration": "1.2000",
                    "nb_frames": "12",
                    "sample_aspect_ratio": "1:1",
                }
            ],
        }
        ff_pts_missing1 = {
            "frames": [
                ({} if fi == 4 else {"pts_time": f"{fi / 10.0:.6f}"})
                for fi in range(12)
            ]
        }

        def _ff_p108_run(cmd: list[str], **kwargs: Any) -> Any:
            if "-show_frames" in cmd:
                return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(ff_pts_missing1), stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(ff_meta_p108), stderr="")

        for p108_hits, p108_exp in ((7, "PASS"), (8, "HARD_FAIL")):
            p12_frames = []
            for fi in range(12):
                fr12 = _make_rich_scene(180, 320, fi, seed=410)
                if fi < p108_hits:
                    fr12[:36, :] = 0
                    fr12[-36:, :] = 0
                p12_frames.append(fr12)
            p12_bytes = b"".join(fr12.tobytes() for fr12 in p12_frames)
            p12_mp4 = td / f"fp_p108_12f_{p108_hits}.mp4"
            _write_fp_mp4(p12_mp4, p12_frames, fps=10, codec="mpeg4")
            with mock.patch.object(postprod_kit, "_has_mod", side_effect=lambda name: False if name == "av" else orig_has_mod(name)), mock.patch.object(
                postprod_kit.shutil, "which", side_effect=lambda b: b if b in ("ffmpeg", "ffprobe") else None
            ), mock.patch.object(postprod_kit.subprocess, "run", side_effect=_ff_p108_run), mock.patch.object(
                postprod_kit.subprocess, "Popen", return_value=_FpFakePopen(p12_bytes, 0)
            ):
                r_ff_p108 = postprod_kit.probe_framing_padding(p_ff_dummy)
            r_av_p108 = postprod_kit.probe_framing_padding(p12_mp4)
            _assert_fp_schema(r_ff_p108, f"ff_p108_{p108_hits}")
            _assert_fp_schema(r_av_p108, f"av_p108_{p108_hits}")
            _check(
                p_cnt,
                r_ff_p108["status"] == r_av_p108["status"] == p108_exp
                and abs(r_ff_p108["duration_s"] - 1.2) < 0.05
                and abs(r_av_p108["duration_s"] - 1.2) < 0.05
                and r_ff_p108["sampled_timestamps_s"] == r_av_p108["sampled_timestamps_s"],
                f"FFmpeg missing-PTS & stream-duration parity ({p108_hits}/12 -> {p108_exp}) failed: ff={r_ff_p108} vs av={r_av_p108}",
            )

    # 8b. Scaffold CLI generates valid project JSON bundle
    with tempfile.TemporaryDirectory() as scaf_dir_s:
        scaf_proc = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "scaffold", "--video-id", "V99_scaffold_test", "--out-dir", scaf_dir_s],
            capture_output=True,
            text=True,
            check=True,
        )
        scaf_res = json.loads(scaf_proc.stdout)
        _check(p_cnt, scaf_res["ok"] is True and len(scaf_res["created"]) == 3, f"Scaffold output unexpected: {scaf_res}")
        scaf_dir = Path(scaf_dir_s)
        scaf_sb = json.loads((scaf_dir / "storyboard.json").read_text(encoding="utf-8"))
        scaf_asm = json.loads((scaf_dir / "assembly_spec.json").read_text(encoding="utf-8"))
        _check(p_cnt, scaf_sb["video_id"] == "V99_scaffold_test" and scaf_asm["video_id"] == "V99_scaffold_test", "Scaffold video_id mismatch")
        _check(p_cnt, postprod_kit.analyze_assembly_spec(scaf_asm)["valid"] is True, "Scaffolded assembly_spec must pass plan")

    # 8c. Pre-assembly clip-triage subcommand (clean vs tail jump trim vs static drop)
    with tempfile.TemporaryDirectory() as tri_dir_s:
        tri_dir = Path(tri_dir_s)
        clean_frs = [_make_rich_scene(320, 180, fi, seed=7) for fi in range(72)]
        p_tri_clean = tri_dir / "tri_clean.mp4"
        _write_fp_mp4(p_tri_clean, clean_frs, fps=24)
        clean_png = tri_dir / "tri_clean.png"
        r_tc, rc_tc = postprod_kit.triage_clip(p_tri_clean, clean_png, interval_s=0.2)
        _check(
            p_cnt,
            rc_tc == 0
            and r_tc["ok"] is True
            and r_tc["verdict"] == "CLEAN"
            and r_tc["suggested_trim"]["trim_start_frames"] == 0
            and r_tc["suggested_trim"]["trim_end_frames"] == 0
            and clean_png.is_file(),
            f"clip-triage clean clip failed: {r_tc}",
        )

        jump_frs = [_make_rich_scene(320, 180, fi, seed=11) for fi in range(72)]
        for ji in range(66, 72):
            jump_frs[ji] = np.full((320, 180, 3), 245, dtype=np.uint8)
        p_tri_jump = tri_dir / "tri_tail_jump.mp4"
        _write_fp_mp4(p_tri_jump, jump_frs, fps=24)
        jump_png = tri_dir / "tri_tail_jump.png"
        r_tj, rc_tj = postprod_kit.triage_clip(p_tri_jump, jump_png, interval_s=0.2)
        _check(
            p_cnt,
            rc_tj == 0
            and r_tj["verdict"] == "TRIM_RECOMMENDED"
            and r_tj["suggested_trim"]["trim_end_frames"] >= 5
            and len(r_tj["anomalies"]) >= 1
            and jump_png.is_file(),
            f"clip-triage tail jump must recommend tail trim: {r_tj}",
        )

        static_frs = [_make_rich_scene(320, 180, 0, seed=19) for _ in range(72)]
        p_tri_stat = tri_dir / "tri_static.mp4"
        _write_fp_mp4(p_tri_stat, static_frs, fps=24)
        r_ts, rc_ts = postprod_kit.triage_clip(p_tri_stat, tri_dir / "tri_static.png", interval_s=0.2)
        _check(
            p_cnt,
            rc_ts == 0 and r_ts["verdict"] == "RETAKE_OR_DROP" and r_ts["motion_class"] == "FROZEN",
            f"clip-triage static clip must recommend RETAKE_OR_DROP: {r_ts}",
        )

        slow_base = _make_rich_scene(320, 180, 0, seed=29).astype(np.float32)
        slow_frs = [np.clip(slow_base + fi * 0.42, 0, 255).astype(np.uint8) for fi in range(72)]
        p_tri_slow = tri_dir / "tri_slow_macro.mp4"
        _write_fp_mp4(p_tri_slow, slow_frs, fps=24)
        r_sl, rc_sl = postprod_kit.triage_clip(p_tri_slow, tri_dir / "tri_slow_macro.png", interval_s=0.2)
        _check(
            p_cnt,
            rc_sl == 0
            and r_sl["verdict"] in ("CLEAN", "TRIM_RECOMMENDED")
            and r_sl["verdict"] != "RETAKE_OR_DROP"
            and r_sl["motion_class"] == "SUBTLE_STEADY"
            and r_sl["cumulative_displacement_mad"] >= 2.5,
            f"clip-triage subtle steady tabletop macro push-in must NOT false-fail: {r_sl}",
        )

        # 12. keyframe-gate pre-I2V cleanliness & contact strip
        from PIL import Image as _PILImage

        kf_dir = tri_dir / "kf_gate_clean"
        kf_dir.mkdir()
        _PILImage.fromarray(_make_rich_scene(960, 540, 0, seed=31)).save(kf_dir / "K01.png")
        _PILImage.fromarray(_make_rich_scene(960, 540, 12, seed=47)).save(kf_dir / "K02.png")
        kf_strip = tri_dir / "kf_strip.png"
        rk_ok, rck_ok = postprod_kit.preflight_keyframes(kf_dir, expected_aspect="9:16", strip_out=kf_strip)
        _check(
            p_cnt,
            rck_ok == 0 and rk_ok["ok"] is True and rk_ok["passed_count"] == 2 and kf_strip.is_file(),
            f"keyframe-gate clean family failed: {rk_ok}",
        )
        wb_img = np.full((960, 540, 3), 255, dtype=np.uint8)
        wb_img[260:700, 120:420] = _make_rich_scene(440, 300, 5, seed=53)
        wb_file = tri_dir / "kf_white.png"
        _PILImage.fromarray(wb_img).save(wb_file)
        rk_wb, rck_wb = postprod_kit.preflight_keyframes(wb_file, expected_aspect="9:16")
        _check(
            p_cnt,
            rck_wb == 1 and rk_wb["ok"] is False and any(e["code"] == "WHITE_BG_CUTOUT_DETECTED" for e in rk_wb["errors"]),
            f"keyframe-gate failed to catch white cutout: {rk_wb}",
        )

        # 13. P3 Gate 1: postprod_kit.py plan multi-layer 4-JSON contract validation CLI
        p4_ok = subprocess.run(
            [
                sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "plan",
                "--hero", str(HERO_PATH), "--storyboard", str(STORYBOARD_PATH),
                "--spec", str(TEMPLATE_PATH), "--provider", str(PROVIDER_PATH),
                "--mode", "template", "--json",
            ],
            capture_output=True, text=True, check=False,
        )
        d4_ok = json.loads(p4_ok.stdout)
        _check(
            p_cnt,
            p4_ok.returncode == 0 and d4_ok["valid"] is True and d4_ok["total_frames"] == 132 and sorted(d4_ok["checked"]) == ["hero", "provider", "spec", "storyboard"],
            f"postprod_kit plan 4-JSON bundle failed on templates: {d4_ok}",
        )
        bad_sb_fp = tri_dir / "bad_sb_banned.json"
        bad_sb_obj = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
        bad_sb_obj["videos"][0]["prompt"] += " warm golden hour 8K morphing"
        bad_sb_fp.write_text(json.dumps(bad_sb_obj, indent=2), encoding="utf-8")
        p4_bad = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "plan", "--storyboard", str(bad_sb_fp), "--spec", str(TEMPLATE_PATH), "--json"],
            capture_output=True, text=True, check=False,
        )
        d4_bad = json.loads(p4_bad.stdout)
        _check(
            p_cnt,
            p4_bad.returncode == 1 and d4_bad["valid"] is False and any("banned stem" in e for e in d4_bad["errors"]),
            f"postprod_kit plan failed to catch banned prompt stem in storyboard: {d4_bad}",
        )

        # 14. P3 Gate 2: clip-triage --keyframe (clip_f0_vs_kf visual consistency)
        kf_match_p = tri_dir / "kf_match.png"
        kf_wrong_p = tri_dir / "kf_wrong.png"
        _PILImage.fromarray(slow_frs[0]).save(kf_match_p)
        _PILImage.fromarray(_make_rich_scene(320, 180, 99, seed=77)).save(kf_wrong_p)
        r_kfm, rc_kfm = postprod_kit.triage_clip(p_tri_slow, tri_dir / "tri_kfm.png", interval_s=0.2, keyframe_path=kf_match_p)
        _check(
            p_cnt,
            rc_kfm == 0 and r_kfm["keyframe_match"]["pass"] is True and r_kfm["verdict"] != "RETAKE_OR_DROP",
            f"clip-triage --keyframe matching pair should pass: {r_kfm}",
        )
        r_kfw, rc_kfw = postprod_kit.triage_clip(p_tri_slow, tri_dir / "tri_kfw.png", interval_s=0.2, keyframe_path=kf_wrong_p)
        _check(
            p_cnt,
            rc_kfw == 0 and r_kfw["keyframe_match"]["pass"] is False and r_kfw["verdict"] == "RETAKE_OR_DROP" and any(a["kind"] == "keyframe_f0_mismatch" for a in r_kfw["anomalies"]),
            f"clip-triage --keyframe mismatch must escalate RETAKE_OR_DROP: {r_kfw}",
        )

        # 15. P3 Gate 3: probe-pacing physical cut density, slow-motion & single-take exemption
        fast_frs = []
        for seg_idx, sd in enumerate((11, 23, 37, 53, 71)):
            for fi in range(28):
                fast_frs.append(_make_rich_scene(180, 320, fi * 7 + seg_idx * 13, seed=sd))
        p_fast = tri_dir / "pacing_fast.mp4"
        _write_fp_mp4(p_fast, fast_frs, fps=24)
        r_pf, rc_pf = postprod_kit.probe_video_pacing(p_fast)
        _check(
            p_cnt,
            rc_pf == 0 and r_pf["ok"] is True and r_pf["cand_cuts_detected"] >= 4,
            f"probe-pacing fast multi-cut video should pass: {r_pf}",
        )
        drag_base = _make_rich_scene(180, 320, 0, seed=19).astype(np.float32)
        drag_frs = [np.clip(drag_base + (fi % 6) * 0.25, 0, 255).astype(np.uint8) for fi in range(132)]
        p_drag = tri_dir / "pacing_drag.mp4"
        _write_fp_mp4(p_drag, drag_frs, fps=24)
        r_pd, rc_pd = postprod_kit.probe_video_pacing(p_drag, benchmark_path=p_fast)
        pd_codes = {a["code"] for a in r_pd["alerts"]}
        _check(
            p_cnt,
            rc_pd == 1 and r_pd["ok"] is False and {"PACING_TOO_STATIC", "SLOW_MOTION_PACING_ALERT", "SHOT_TOO_LONG_DRAG", "OPENING_HOOK_TOO_STATIC"}.issubset(pd_codes),
            f"probe-pacing slow single-shot vs fast benchmark must trigger all 4 alerts: {r_pd}",
        )
        r_st, rc_st = postprod_kit.probe_video_pacing(p_drag, benchmark_single_take=True, motion_profile="screen_rec")
        _check(
            p_cnt,
            rc_st == 0 and r_st["ok"] is True and r_st["enforced"] is False,
            f"probe-pacing screen_rec + single-take exemption should not hard-fail: {r_st}",
        )

        # 16. P3 Gate 4: review-gate L1 sequential short-circuit & 3-way cross-family exclusion
        rev_a_pass = {"verdict": "APPROVE", "score_100": 92, "p0_issues": [], "p1_issues": [], "minor_notes": ["tiny nit"], "reviewer_family": "deepseek"}
        rev_a_low = {"verdict": "REVISE", "score_100": 84, "p0_issues": ["logo drift"], "p1_issues": [], "reviewer_family": "deepseek"}
        rev_b_pass = {"verdict": "APPROVE", "score_100": 91, "p0_issues": [], "p1_issues": [], "minor_notes": ["polish"], "reviewer_family": "qwen"}
        rg_same, rc_same = postprod_kit.evaluate_review_gate(rev_a_pass, builder_family="deepseek-v4")
        _check(p_cnt, rc_same == 1 and rg_same["action"] == "SAME_FAMILY_VIOLATION", f"Same family builder/critic_a must fail: {rg_same}")
        rg_sc, rc_sc = postprod_kit.evaluate_review_gate(rev_a_low, builder_family="gpt-5")
        _check(p_cnt, rc_sc == 1 and rg_sc["action"] == "SHORT_CIRCUIT_REJECT" and rg_sc["saved_second_review"] is True, f"Short-circuit reject failed: {rg_sc}")
        rg_p2, rc_p2 = postprod_kit.evaluate_review_gate(rev_a_pass, builder_family="gpt-5")
        _check(p_cnt, rc_p2 == 0 and rg_p2["action"] == "PROCEED_TO_SECOND_REVIEWER" and rg_p2["run_second_reviewer"] is True, f"Proceed-to-B failed: {rg_p2}")
        rg_b_dup, rc_b_dup = postprod_kit.evaluate_review_gate(rev_a_pass, critic_b=rev_b_pass, builder_family="qwen-3")
        _check(p_cnt, rc_b_dup == 1 and rg_b_dup["action"] == "SAME_FAMILY_VIOLATION", f"Same family builder/critic_b must fail: {rg_b_dup}")
        rg_fin, rc_fin = postprod_kit.evaluate_review_gate({"EP01": rev_a_pass}, critic_b=[{"rid": "EP01", **rev_b_pass}], builder_family="gpt-5", rid="EP01")
        _check(p_cnt, rc_fin == 0 and rg_fin["approved"] is True and rg_fin["action"] == "FINAL_APPROVE", f"3-way distinct FINAL_APPROVE with RID unwrap failed: {rg_fin}")
        # 80-point default floor boundary checks (80.0 + minor passes; 79.9 / P0 / P1 short-circuit reject)
        rev_a_80 = {"verdict": "APPROVE", "score_100": 80.0, "p0_issues": [], "p1_issues": [], "minor_notes": ["AI macro texture micro-variance"], "reviewer_family": "deepseek"}
        rev_b_80 = {"verdict": "APPROVE", "score_100": 80.0, "p0_issues": [], "p1_issues": [], "minor_notes": ["hardware bevel tolerance"], "reviewer_family": "qwen"}
        rg_80_a, rc_80_a = postprod_kit.evaluate_review_gate(rev_a_80, builder_family="gpt-5")
        _check(p_cnt, rc_80_a == 0 and rg_80_a["action"] == "PROCEED_TO_SECOND_REVIEWER" and rg_80_a["run_second_reviewer"] is True, f"80.0 floor with minor_notes must proceed to Critic B: {rg_80_a}")
        rg_80_ab, rc_80_ab = postprod_kit.evaluate_review_gate(rev_a_80, critic_b=rev_b_80, builder_family="gpt-5")
        _check(p_cnt, rc_80_ab == 0 and rg_80_ab["approved"] is True and rg_80_ab["action"] == "FINAL_APPROVE", f"80.0 dual review with minor_notes must FINAL_APPROVE: {rg_80_ab}")
        rg_79, rc_79 = postprod_kit.evaluate_review_gate({**rev_a_80, "score_100": 79.9}, builder_family="gpt-5")
        _check(p_cnt, rc_79 == 1 and rg_79["approved"] is False and rg_79["action"] == "SHORT_CIRCUIT_REJECT" and rg_79["saved_second_review"] is True and any("min_score=80.0" in r for r in rg_79["reasons"]), f"79.9 score must short-circuit reject under 80.0 floor: {rg_79}")
        rg_p0_hi, rc_p0_hi = postprod_kit.evaluate_review_gate({**rev_a_80, "score_100": 95.0, "p0_issues": ["extra finger"]}, builder_family="gpt-5")
        _check(p_cnt, rc_p0_hi == 1 and rg_p0_hi["approved"] is False and rg_p0_hi["action"] == "SHORT_CIRCUIT_REJECT", f"P0 issue must reject even at score 95.0: {rg_p0_hi}")
        rg_p1_85, rc_p1_85 = postprod_kit.evaluate_review_gate({**rev_a_80, "score_100": 85.0, "p1_issues": ["prop disappears mid-shot"]}, builder_family="gpt-5")
        _check(p_cnt, rc_p1_85 == 1 and rg_p1_85["approved"] is False and rg_p1_85["action"] == "SHORT_CIRCUIT_REJECT", f"P1 issue must reject even at score 85.0: {rg_p1_85}")
        _check(
            p_cnt,
            postprod_kit.normalize_model_family("openrouter/vendor_x/acme-5.5") == postprod_kit.normalize_model_family("agy-tui/acme-pro-5.5") == "acme",
            "Multi-slash model ID normalization should extract consistent leaf family token",
        )
        rg_alias, rc_alias = postprod_kit.evaluate_review_gate(
            {**rev_a_pass, "reviewer_family": "acme-5.5"},
            builder_family="vendor_x",
            family_aliases={"vendor_x": "acme"},
        )
        _check(p_cnt, rc_alias == 1 and rg_alias["action"] == "SAME_FAMILY_VIOLATION", f"Custom family_aliases same-vendor collision must fail: {rg_alias}")
        rg_gem, rc_gem = postprod_kit.evaluate_review_gate(
            {**rev_a_pass, "reviewer_family": "proxy/gemini-2.5-flash"},
            builder_family="google/gemini-2.5-pro",
        )
        _check(p_cnt, rc_gem == 1 and rg_gem["action"] == "SAME_FAMILY_VIOLATION", f"Same Google/Gemini family variants must fail: {rg_gem}")
        rg_l1, rc_l1 = postprod_kit.evaluate_review_gate(
            {**rev_a_pass, "reviewer_family": "gpt-5"},
            critic_b={**rev_b_pass, "reviewer_family": "proxy/gemini-2.5-flash"},
            builder_family="google/gemini-2.5-pro",
            layer1_failed=True,
        )
        _check(
            p_cnt,
            rc_l1 == 1
            and rg_l1["action"] == "LAYER1_HARD_FAIL_BLOCK"
            and any("LAYER1_HARD_FAIL_INVALIDATES_APPROVAL" in r for r in rg_l1["reasons"])
            and any("SAME_FAMILY_VIOLATION" in r for r in rg_l1["reasons"]),
            f"layer1_failed must invalidate Critic A/B AND surface same-family collision: {rg_l1}",
        )
        _check(
            p_cnt,
            postprod_kit._validate_detail_url("https://www.tiktok.com/@creator/video/benchmark_viral_local_ref", field_label="u") is not None
            and postprod_kit._validate_detail_url("https://shop.brand-demo.com/products/placeholder_item", field_label="u") is not None
            and postprod_kit._validate_detail_url("https://www.tiktok.com/@creator/video/not_numeric", field_label="u") is not None
            and postprod_kit._validate_detail_url("https://www.tiktok.com/@creator/video/7400000000000000001", field_label="u") is None,
            "Synthetic/non-numeric TikTok URL guard failed.",
        )
        sb_tpl = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
        sb_tpl["sourcing_verification"]["items"][0]["verified_product_source_url"] = ""
        sb_tpl["sourcing_verification"]["items"][0]["verified_at"] = ""
        sb_tpl["benchmark_template"]["source_url"] = ""
        sb_tpl["benchmark_template"]["pre_shoot_locked"] = False
        sb_tpl["benchmark_template"]["heat_verified"] = False
        sb_tpl["benchmark_template"]["suitability_status"] = "PENDING"
        sb_tpl["benchmark_template"]["engagement_metrics"] = {"views": None, "likes": None, "comments": None}
        res_tpl_ok = postprod_kit.validate_project_bundle(storyboard=sb_tpl, mode="template")
        res_proj_hint = postprod_kit.validate_project_bundle(storyboard=sb_tpl, mode="project")
        _check(p_cnt, res_tpl_ok["valid"] is True and "anti_fabrication_hint" not in res_tpl_ok, f"Template mode must accept unverified blank/false fields: {res_tpl_ok}")
        _check(p_cnt, res_proj_hint["valid"] is False and "--mode template" in res_proj_hint.get("anti_fabrication_hint", ""), f"Project mode must emit anti_fabrication_hint on missing verification: {res_proj_hint}")
        hr_warn = json.loads(HERO_PATH.read_text(encoding="utf-8"))
        hr_warn["items"][0]["source_url"] = ""
        hr_warn["items"][0]["brand_text_2x_verified"] = True
        res_hr_warn = postprod_kit.validate_project_bundle(hero=hr_warn, mode="template")
        _check(p_cnt, res_hr_warn["valid"] is True and any("brand_text_2x_verified" in w for w in res_hr_warn["warnings"]), f"Empty source_url with brand_text_2x_verified=true must emit warning: {res_hr_warn}")
        pc_sbx = json.loads(PROVIDER_PATH.read_text(encoding="utf-8"))
        pc_sbx["capability_bindings"]["video.sandbox_probe"] = ["custom_rest_example:veo_3_1_lite_fl2v"]
        res_sbx_leak = postprod_kit.validate_project_bundle(storyboard=sb_tpl, provider=pc_sbx, mode="template")
        _check(p_cnt, res_sbx_leak["valid"] is False and any("sandbox-only model 'veo_3_1_lite_fl2v'" in e for e in res_sbx_leak["errors"]), f"Sandbox-only model in storyboard fallback_models must fail bundle validation: {res_sbx_leak}")
        _check(p_cnt, isinstance(r_pd.get("orig_cut_times_s"), list) and isinstance(r_pd.get("cand_cut_times_s"), list) and isinstance(r_pd.get("orig_shot_durations_sec"), list), f"probe-pacing must expose exact cut timestamps: {r_pd}")

        # 14. Causal proof contract, F1 affine static pan/zoom detection, causal review-sheet, and anti-bypass review-gate
        sb_c_base = json.loads(STORYBOARD_PATH.read_text(encoding="utf-8"))
        sb_c_base["primary_video_model"] = "kling_4_0_keyframe"
        sb_c_base["single_model_lock"] = True
        sb_c_base["videos"][0]["preferred_model"] = "kling_4_0_keyframe"
        sb_c_base["benchmark_template"].update({
            "status": "locked", "pre_shoot_locked": True, "heat_verified": True, "suitability_status": "PASS",
            "source_url": "https://www.tiktok.com/@creator/video/7400000000000000099",
            "engagement_metrics": {"views": 50000, "likes": 1200, "comments": 45, "published_at": "2026-12-10"},
            "hook_pattern": "close-up unfold", "detected_cuts_s": [2.5], "action_chain": ["unfold"], "comment_pain_points": ["bulk"],
        })
        sb_c_base["sourcing_verification"]["items"][0].update({
            "verified_product_source_url": "https://detail.1688-demo-shop.cn/offer/77889900.html",
            "overseas_hot_source_url": "https://www.amazon.com/dp/B0DEMOSTAND1",
            "same_item_visual_match_verified": True, "same_item_match_features": ["single rivet"], "verified_at": "2026-12-26",
        })
        _check(p_cnt, postprod_kit.validate_storyboard(sb_c_base, mode="project")["valid"] is True, "Valid causal project storyboard failed")
        sb_no_pm = copy.deepcopy(sb_c_base)
        sb_no_pm["videos"][0].pop("proof_mode", None)
        r_nopm = postprod_kit.validate_storyboard(sb_no_pm, mode="project")
        _check(p_cnt, r_nopm["valid"] is False and any("proof_mode" in e for e in r_nopm["errors"]), f"Missing proof_mode in project mode must fail: {r_nopm}")
        sb_tool_only = copy.deepcopy(sb_c_base)
        sb_tool_only["videos"][0]["state_delta"] = "electric drill spins clockwise"
        r_to = postprod_kit.validate_storyboard(sb_tool_only, mode="project")
        _check(p_cnt, r_to["valid"] is False and any("state_delta" in e for e in r_to["errors"]), f"Tool-only state_delta without '->' must fail: {r_to}")
        sb_same_sd = copy.deepcopy(sb_c_base)
        sb_same_sd["videos"][0]["state_delta"] = "screw sticking out -> screw sticking out"
        _check(p_cnt, postprod_kit.validate_storyboard(sb_same_sd, mode="project")["valid"] is False, "Identical before/after state_delta must fail")
        sb_no_inv = copy.deepcopy(sb_c_base)
        sb_no_inv["videos"][0]["invariants"] = []
        _check(p_cnt, postprod_kit.validate_storyboard(sb_no_inv, mode="project")["valid"] is False, "Causal shot with empty invariants must fail")
        sb_disp_sd = copy.deepcopy(sb_c_base)
        sb_disp_sd["videos"][0]["proof_mode"] = "display"
        _check(p_cnt, postprod_kit.validate_storyboard(sb_disp_sd, mode="project")["valid"] is False, "Display shot with causal '->' state_delta must fail")
        sb_disp_sd["videos"][0]["state_delta"] = ""
        _check(p_cnt, postprod_kit.validate_storyboard(sb_disp_sd, mode="project")["valid"] is True, "Clean display shot in project mode must pass")

        asm_c_bad = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        asm_c_bad["segments"][0]["source_type"] = "still_card"
        r_cb1 = postprod_kit.validate_project_bundle(spec=asm_c_bad, storyboard=sb_c_base, mode="template")
        _check(p_cnt, r_cb1["valid"] is False and any("cannot use static source_type" in e for e in r_cb1["errors"]), f"Static card in causal segment must fail: {r_cb1}")
        asm_c_bad2 = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
        asm_c_bad2["segments"][0]["motion_mode"] = "static_pan_zoom"
        r_cb2 = postprod_kit.validate_project_bundle(spec=asm_c_bad2, storyboard=sb_c_base, mode="template")
        _check(p_cnt, r_cb2["valid"] is False and any("static pan/zoom" in e for e in r_cb2["errors"]), f"static_pan_zoom in causal segment must fail: {r_cb2}")

        with tempfile.TemporaryDirectory() as c_dir_s:
            c_dir = Path(c_dir_s)
            from PIL import Image as _PILImg
            base_np = _make_rich_scene(320, 180, 0, seed=77)
            base_pil = _PILImg.fromarray(base_np)
            zoom_only_frs = []
            zoom_plus_action_frs = []
            for fi in range(60):
                sc = 1.0 + 0.09 * (fi / 59.0)
                cw_z, ch_z = int(round(180 / sc)), int(round(320 / sc))
                x0_z, y0_z = (180 - cw_z) // 2, (320 - ch_z) // 2
                z_im = base_pil.crop((x0_z, y0_z, x0_z + cw_z, y0_z + ch_z)).resize((180, 320), _PILImg.Resampling.BILINEAR)
                arr_z = np.asarray(z_im, dtype=np.uint8)
                zoom_only_frs.append(arr_z)
                arr_act = arr_z.copy()
                yy0 = 90 + int(fi * 1.6)
                arr_act[yy0 : yy0 + 44, 55:125] = np.array([235, 45, 45], dtype=np.uint8)
                zoom_plus_action_frs.append(arr_act)
            p_f1_only = c_dir / "f1_zoom_only.mp4"
            p_f1_act = c_dir / "f1_zoom_plus_action.mp4"
            _write_fp_mp4(p_f1_only, zoom_only_frs, fps=24)
            _write_fp_mp4(p_f1_act, zoom_plus_action_frs, fps=24)
            r_f1, rc_f1 = postprod_kit.triage_clip(p_f1_only, c_dir / "f1.png", proof_mode="causal")
            r_f1a, rc_f1a = postprod_kit.triage_clip(p_f1_act, c_dir / "f1a.png", proof_mode="causal")
            _check(
                p_cnt,
                rc_f1 == 0
                and r_f1.get("f1_static_pan_zoom", {}).get("suspected") is True
                and any(a.get("kind") == "static_pan_zoom_suspected" for a in r_f1.get("anomalies", []))
                and r_f1["verdict"] != "RETAKE_OR_DROP",
                f"F1 static pan/zoom on causal clip must flag advisory anomaly without blind hard-drop: {r_f1}",
            )
            _check(
                p_cnt,
                rc_f1a == 0 and r_f1a.get("f1_static_pan_zoom", {}).get("suspected") is False,
                f"Real camera push-in with independent workpiece motion must NOT trigger F1 false positive: {r_f1a}",
            )

            # Causal review-sheet + hash-bound anti-bypass review-gate
            p_cfin = c_dir / "final_causal.mp4"
            c_frs = [_make_rich_scene(320, 180, fi, seed=91) for fi in range(132)]
            _write_fp_mp4(p_cfin, c_frs, fps=24)
            sb_fp = c_dir / "storyboard.json"
            asm_fp = c_dir / "assembly_spec.json"
            sb_fp.write_text(json.dumps(sb_c_base, indent=2), encoding="utf-8")
            asm_fp.write_text(TEMPLATE_PATH.read_text(encoding="utf-8"), encoding="utf-8")
            rs_c_dir = c_dir / "rs_causal"
            r_rsc, rc_rsc = postprod_kit.generate_review_sheets(p_cfin, rs_c_dir, interval_s=1.0, spec_path=asm_fp, storyboard_path=sb_fp)
            _check(
                p_cnt,
                rc_rsc == 0
                and r_rsc.get("causal_page_count", 0) >= 1
                and r_rsc.get("required_causal_seg_ids") == ["SEG_01"]
                and r_rsc.get("display_seg_ids") == ["SEG_02"]
                and (rs_c_dir / "causal_page_001.png").is_file(),
                f"Causal review-sheet generation failed: {r_rsc}",
            )
            c_man = json.loads((rs_c_dir / "review_sheet_manifest.json").read_text(encoding="utf-8"))
            c_fsha = c_man["final_video"]["sha256"]
            c_msha = r_rsc["manifest_sha256"]
            good_proof = {
                "SEG_01": {
                    "before": {"t_s": 0.1, "observed": "Stand lies folded flat on desk"},
                    "action": {"t_s": 1.0, "observed": "Hand lifts arm around single pivot rivet"},
                    "result": {"t_s": 2.0, "observed": "Stand opens upright into locked triangle"},
                    "end_state": {"t_s": 2.4, "observed": "Stand rests flush with rivet intact"},
                    "effect_verified": "PASS",
                    "physics_plausible": "PASS",
                    "component_integrity": "PASS",
                    "copy_grounded": "PASS",
                }
            }
            base_ca = {"verdict": "APPROVE", "score_100": 95, "p0_count": 0, "p1_count": 0, "reviewer_model": "deepseek-v4", "final_mp4_sha256": c_fsha, "manifest_sha256": c_msha, "causal_proofs": good_proof, "display_audit": {"checked_seg_ids": ["SEG_02"], "mislabeled_causal_seg_ids": []}}
            base_cb = {"verdict": "APPROVE", "score_100": 94, "p0_count": 0, "p1_count": 0, "reviewer_model": "qwen-3-vl", "final_mp4_sha256": c_fsha, "manifest_sha256": c_msha, "causal_proofs": good_proof, "display_audit": {"checked_seg_ids": ["SEG_02"], "mislabeled_causal_seg_ids": []}}
            rg_ok, rc_ok = postprod_kit.evaluate_review_gate(base_ca, critic_b=base_cb, builder_family="gpt-5", review_manifest=c_man, final_mp4_sha256=c_fsha, manifest_sha256=c_msha)
            _check(p_cnt, rc_ok == 0 and rg_ok["approved"] is True and rg_ok["action"] == "FINAL_APPROVE", f"Valid dual causal review must approve: {rg_ok}")
            rg_swp, rc_swp = postprod_kit.evaluate_review_gate(base_ca, critic_b=base_cb, builder_family="gpt-5", review_manifest=c_man, final_mp4_sha256="0" * 64)
            _check(p_cnt, rc_swp == 1 and rg_swp["action"] == "MANIFEST_FINAL_HASH_MISMATCH", f"Swapped final MP4 hash must block: {rg_swp}")
            ca_bad_hash = copy.deepcopy(base_ca); ca_bad_hash["final_mp4_sha256"] = "deadbeef"
            rg_bh, rc_bh = postprod_kit.evaluate_review_gate(ca_bad_hash, builder_family="gpt-5", review_manifest=c_man)
            _check(p_cnt, rc_bh == 1 and any("CAUSAL_HASH_MISMATCH" in r for r in rg_bh["reasons"]), f"Wrong critic hash must block: {rg_bh}")
            ca_miss = copy.deepcopy(base_ca); ca_miss["causal_proofs"] = {}
            rg_ms, rc_ms = postprod_kit.evaluate_review_gate(ca_miss, builder_family="gpt-5", review_manifest=c_man)
            _check(p_cnt, rc_ms == 1 and any("CAUSAL_PROOF_MISSING" in r for r in rg_ms["reasons"]), f"Missing causal_proofs must block: {rg_ms}")
            ca_trim = copy.deepcopy(base_ca); ca_trim["causal_proofs"]["SEG_01"]["result"]["t_s"] = 0.1
            rg_tr, rc_tr = postprod_kit.evaluate_review_gate(ca_trim, builder_family="gpt-5", review_manifest=c_man)
            _check(p_cnt, rc_tr == 1 and any("CAUSAL_CHRONOLOGY_ERROR" in r or "CAUSAL_RESULT_NOT_PROVEN" in r for r in rg_tr["reasons"]), f"Trimmed/non-advancing result timestamp must block: {rg_tr}")
            ca_ovr = copy.deepcopy(base_ca); ca_ovr["score_100"] = 98; ca_ovr["causal_proofs"]["SEG_01"]["effect_verified"] = "FAIL"
            rg_ov, rc_ov = postprod_kit.evaluate_review_gate(ca_ovr, builder_family="gpt-5", review_manifest=c_man)
            _check(p_cnt, rc_ov == 1 and rg_ov["approved"] is False and any("CAUSAL_PROOF_FAILED" in r for r in rg_ov["reasons"]), f"Causal sub-verdict FAIL must override 98/100 APPROVE: {rg_ov}")
            ca_occ = copy.deepcopy(base_ca); ca_occ["causal_proofs"]["SEG_01"]["physics_plausible"] = "OCCLUDED"
            rg_oc, rc_oc = postprod_kit.evaluate_review_gate(ca_occ, builder_family="gpt-5", review_manifest=c_man)
            _check(p_cnt, rc_oc == 1 and rg_oc["action"] == "HUMAN_REVIEW_REQUIRED", f"OCCLUDED sub-verdict must escalate to HUMAN_REVIEW_REQUIRED: {rg_oc}")
            ca_mis = copy.deepcopy(base_ca); ca_mis["display_audit"]["mislabeled_causal_seg_ids"] = ["SEG_02"]
            rg_ml, rc_ml = postprod_kit.evaluate_review_gate(ca_mis, builder_family="gpt-5", review_manifest=c_man)
            _check(p_cnt, rc_ml == 1 and any("MISLABELED_CAUSAL_SEGMENT" in r for r in rg_ml["reasons"]), f"Mislabeled display segment must block: {rg_ml}")
            ca_nda = copy.deepcopy(base_ca); ca_nda.pop("display_audit")
            rg_nd, rc_nd = postprod_kit.evaluate_review_gate(ca_nda, builder_family="gpt-5", review_manifest=c_man)
            _check(p_cnt, rc_nd == 1 and any("DISPLAY_AUDIT_INCOMPLETE" in r for r in rg_nd["reasons"]), f"Missing display_audit must block: {rg_nd}")

    counters["passed"] += p_cnt[0]
    print(f"  PASS: Suite B ({p_cnt[0]} media & boundary assertions verified).")


def main() -> int:
    parser = argparse.ArgumentParser(description="Run zero-binary regression tests for ai-video-production tools.")
    parser.add_argument("--strict", action="store_true", help="Fail if any optional suite (Suite B PyAV) is skipped.")
    args = parser.parse_args()

    counters = {"passed": 0, "failed": 0, "skipped": 0}
    try:
        run_suite_a(counters)
        run_suite_b(counters)
    except Exception as exc:
        counters["failed"] += 1
        print(f"\nTEST FAILURE: {exc}")
        print(f"SUMMARY: passed={counters['passed']}, failed={counters['failed']}, skipped={counters['skipped']}")
        return 1

    print(f"\nSUMMARY: passed={counters['passed']}, failed={counters['failed']}, skipped={counters['skipped']}")
    if args.strict and counters["skipped"] > 0:
        print("STRICT MODE FAILED: skipped suites are not allowed under --strict.")
        return 1
    print("ALL POSTPROD REGRESSION TESTS PASSED.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
