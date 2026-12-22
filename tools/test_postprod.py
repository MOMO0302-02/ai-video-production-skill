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
import json
import math
import shutil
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

    ts_short = copy.deepcopy(ts_data[:11])
    ts_short_errs: list[str] = []
    validate_skill._validate_trigger_suite(ts_short, ts_short_errs)
    _check(p_cnt, any("at least 12 cases" in e for e in ts_short_errs), f"<12 trigger_suite cases not caught: {ts_short_errs}")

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
            "  version: 0.10.3-beta\n"
            "  stage: beta\n"
            "---\n\n"
            + "\n".join(f"Line {i}" for i in range(1, 80))
            + "\n"
        )
        vr_skill.write_text(padded_txt, encoding="utf-8")
        _, pad_warns = validate_skill.validate_repo(vr_tmp)
        _check(p_cnt, any("recommended <= 80" in w for w in pad_warns), f"SKILL.md >80 lines warning not emitted: {pad_warns}")
        vr_skill.write_text(orig_skill_txt, encoding="utf-8")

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
        proj["videos"][0]["preferred_model"] = "kling_4_0_keyframe"
        return proj

    proj_ok = _make_valid_project_sb()
    pe_ok: list[str] = []
    validate_skill._validate_storyboard(proj_ok, pe_ok, [], mode="project")
    _check(p_cnt, not pe_ok, f"Valid project storyboard failed: {pe_ok}")

    # Non-product exempt project storyboard (organic, empty ad_disclosure_tag)
    proj_exempt = _make_valid_project_sb()
    proj_exempt["benchmark_template"] = {"track": "non_product_exempt"}
    proj_exempt["market_context"]["ad_disclosure_tag"] = ""
    pe_ex: list[str] = []
    validate_skill._validate_storyboard(proj_exempt, pe_ex, [], mode="project")
    _check(p_cnt, not pe_ex, f"non_product_exempt organic project storyboard failed: {pe_ex}")

    # Project-mode negative mutations
    proj_muts: list[tuple[str, callable]] = [
        ("proj_auto_primary_model", lambda d: d.__setitem__("primary_video_model", "auto_from_provider_config")),
        ("proj_single_model_lock_false", lambda d: d.__setitem__("single_model_lock", False)),
        ("proj_model_mismatch_no_exc", lambda d: d["videos"][0].__setitem__("preferred_model", "veo_3_1_lite_fl2v")),
        ("proj_model_exc_empty_reason", lambda d: (d["videos"][0].__setitem__("preferred_model", "veo_3_1_lite_fl2v"), d["videos"][0].__setitem__("single_model_exception_approved", True), d["videos"][0].__setitem__("single_model_exception_reason", "  "))),
        ("proj_bt_not_locked", lambda d: d["benchmark_template"].__setitem__("pre_shoot_locked", False)),
        ("proj_bt_example_url", lambda d: d["benchmark_template"].__setitem__("source_url", "https://example.com/video/1")),
        ("proj_bt_zero_views", lambda d: d["benchmark_template"]["engagement_metrics"].__setitem__("views", 0)),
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

    # trigger_suite: require >=2 positive ai-video-production & disallow negative -> ai-video-production
    ts_bad_neg = copy.deepcopy(ts_data)
    next(x for x in ts_bad_neg if x.get("category") == "negative")["expected_route"] = "ai-video-production"
    e_ts_neg: list[str] = []
    validate_skill._validate_trigger_suite(ts_bad_neg, e_ts_neg)
    _check(p_cnt, any("negative case must not route" in e for e in e_ts_neg), f"negative->avp not caught: {e_ts_neg}")

    ts_one_pos = copy.deepcopy(ts_data)
    next(x for x in ts_one_pos if x.get("category") == "positive" and x.get("expected_route") == "ai-video-production")["expected_route"] = "both"
    e_ts_pos: list[str] = []
    validate_skill._validate_trigger_suite(ts_one_pos, e_ts_pos)
    _check(p_cnt, any("at least 2 positive" in e for e in e_ts_pos), f"<2 positive avp cases not caught: {e_ts_pos}")

    # evals/ leakage scan covers top-level evals.json & trigger_suite.json while skipping evals/runs/**
    with tempfile.TemporaryDirectory() as lk_tmp_s:
        lk_tmp = Path(lk_tmp_s)
        shutil.copytree(REPO_ROOT / "skill", lk_tmp / "skill")
        shutil.copytree(REPO_ROOT / "evals", lk_tmp / "evals")
        # Historical log in evals/runs/** must NOT be flagged
        runs_dir = lk_tmp / "evals" / "runs" / "legacy_run"
        runs_dir.mkdir(parents=True, exist_ok=True)
        (runs_dir / "old_log.json").write_text('{"path": "C:/Users/old/host/file.txt"}', encoding="utf-8")
        lk_clean_e, _ = validate_skill.validate_repo(lk_tmp)
        _check(p_cnt, not lk_clean_e, f"evals/runs/** must NOT trigger leakage errors: {lk_clean_e}")
        # Secret in top-level trigger_suite.json MUST be flagged
        ts_lk = json.loads((lk_tmp / "evals" / "trigger_suite.json").read_text(encoding="utf-8"))
        ts_lk[0]["prompt"] += " C:\\Users\\leakage_user\\secret.txt"
        (lk_tmp / "evals" / "trigger_suite.json").write_text(json.dumps(ts_lk, ensure_ascii=False), encoding="utf-8")
        lk_bad_e, _ = validate_skill.validate_repo(lk_tmp)
        _check(p_cnt, any("trigger_suite.json" in e for e in lk_bad_e), f"Leak in top-level trigger_suite.json not caught: {lk_bad_e}")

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
