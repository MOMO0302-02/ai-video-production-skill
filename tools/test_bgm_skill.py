#!/usr/bin/env python3
"""Zero-binary synthetic test suite for ai-bgm-production (supports --strict)."""

from __future__ import annotations

import argparse
import concurrent.futures
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
import random
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from typing import Any
from unittest import mock

sys.dont_write_bytecode = True

REPO_ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = REPO_ROOT / "skill" / "ai-video-production"
KIT_PATH = SKILL_DIR / "scripts" / "bgm_kit.py"
VALIDATE_PATH = REPO_ROOT / "tools" / "validate_skill.py"
BUILD_PATH = REPO_ROOT / "tools" / "build_release.py"


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Cannot load {path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


bgm_kit = _load_module("bgm_kit_under_test", KIT_PATH)
validate_skill = _load_module("validate_skill_under_test", VALIDATE_PATH)
build_release = _load_module("build_release_under_test", BUILD_PATH)


# ---------------------------------------------------------------------------
# Zero-Binary Synthetic WAV Generators
# ---------------------------------------------------------------------------


def _write_wav_16bit(path: Path, channels: list[list[float]], sr: int = 44100) -> None:
    n_ch = len(channels)
    n_frames = len(channels[0])
    pcm = bytearray()
    for i in range(n_frames):
        for ch in range(n_ch):
            v = max(-1.0, min(1.0, channels[ch][i]))
            pcm.extend(struct.pack("<h", int(round(v * 32767.0))))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(n_ch)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(bytes(pcm))


def _write_wav_f32(path: Path, channels: list[list[float]], sr: int = 44100) -> None:
    n_ch = len(channels)
    n_frames = len(channels[0])
    interleaved = bytearray()
    for i in range(n_frames):
        for ch in range(n_ch):
            interleaved.extend(struct.pack("<f", float(channels[ch][i])))
    data_size = len(interleaved)
    block_align = n_ch * 4
    byte_rate = sr * block_align
    fmt_chunk = struct.pack("<4sIHHIIHH", b"fmt ", 16, 3, n_ch, sr, byte_rate, block_align, 32)
    data_chunk = struct.pack("<4sI", b"data", data_size) + bytes(interleaved)
    riff = struct.pack("<4sI4s", b"RIFF", 4 + len(fmt_chunk) + len(data_chunk), b"WAVE")
    path.write_bytes(riff + fmt_chunk + data_chunk)


def _make_dynamic_stereo_bed(dur: float = 1.5, sr: int = 44100) -> tuple[list[float], list[float]]:
    """Rich M/S stereo chordal bed with ~10.2 dB crest factor and clean stereo/spectral metrics."""
    n = int(round(dur * sr))
    left = [0.0] * n
    right = [0.0] * n
    rng = random.Random(101)
    chords = [
        [261.63, 329.63, 392.00, 493.88, 587.33],
        [220.00, 261.63, 329.63, 392.00, 493.88],
        [174.61, 220.00, 261.63, 329.63, 392.00],
    ]
    for i in range(n):
        t = i / sr
        freqs = chords[int(t / (dur / len(chords))) % len(chords)]
        beat_phase = (t * 2.0) % 1.0
        env = 0.58 + 0.42 * math.exp(-3.0 * beat_phase)
        mid = 0.0
        side = 0.0
        for fi, f in enumerate(freqs):
            w = 1.0 / len(freqs)
            mid += w * (math.sin(2.0 * math.pi * f * t + fi * 0.4) + 0.30 * math.sin(2.0 * math.pi * 2.0 * f * t + fi * 0.2))
            side += w * math.sin(2.0 * math.pi * (f * 1.004) * t + fi * 1.1 + 0.7)
        nl = (rng.random() - 0.5) * 0.03
        nr = (rng.random() - 0.5) * 0.03
        left[i] = env * (0.85 * mid + 0.35 * side) + nl
        right[i] = env * (0.85 * mid - 0.35 * side) + nr
    return left, right


def _make_sine(path: Path, *, freq: float = 1000.0, dur: float = 2.0, sr: int = 44100, amp: float = 0.4, stereo_mode: str = "mono") -> None:
    n = int(round(dur * sr))
    sig = [amp * math.sin(2.0 * math.pi * freq * i / sr) for i in range(n)]
    if stereo_mode == "mono":
        _write_wav_16bit(path, [sig], sr)
    elif stereo_mode == "copy":
        _write_wav_16bit(path, [sig, sig], sr)
    elif stereo_mode == "neg_phase":
        _write_wav_16bit(path, [sig, [-x for x in sig]], sr)
    else:
        raise ValueError(stereo_mode)


def _make_lofi_chords(path: Path, *, dur: float = 3.0, sr: int = 44100, amp: float = 0.28, add_45ms_beep_at: float | None = None) -> None:
    """Rich multi-harmonic stereo chord progression with natural decorrelation (safe L/R correlation ~0.35-0.75)."""
    n = int(round(dur * sr))
    rng = random.Random(42)
    chords = [
        [261.63, 329.63, 392.00, 493.88, 587.33],  # Cmaj9
        [220.00, 261.63, 329.63, 392.00, 493.88],  # Am9
        [174.61, 220.00, 261.63, 329.63, 392.00],  # Fmaj9
    ]
    left = [0.0] * n
    right = [0.0] * n
    for i in range(n):
        t = i / sr
        c_idx = int(t / (dur / len(chords))) % len(chords)
        freqs = chords[c_idx]
        env = 0.8 + 0.2 * math.sin(2.0 * math.pi * 0.8 * t)
        sl = 0.0
        sr_v = 0.0
        for fi, f in enumerate(freqs):
            w = 1.0 / (len(freqs) * 0.8)
            # Slight stereo detune & phase spread for natural wide-stereo (not mono copy, not phase inverted)
            sl += w * (math.sin(2.0 * math.pi * f * t + fi * 0.3) + 0.25 * math.sin(2.0 * math.pi * 2.0 * f * t))
            sr_v += w * (math.sin(2.0 * math.pi * (f * 1.003) * t + fi * 0.7 + 0.45) + 0.25 * math.sin(2.0 * math.pi * 2.0 * f * t + 0.3))
        # Subtle vinyl/tape noise bed
        nl = (rng.random() - 0.5) * 0.03
        nr = (rng.random() - 0.5) * 0.03
        left[i] = amp * env * sl + nl
        right[i] = amp * env * sr_v + nr

    if add_45ms_beep_at is not None:
        s0 = int(round(add_45ms_beep_at * sr))
        s1 = min(n, s0 + int(round(0.045 * sr)))
        for i in range(s0, s1):
            t = (i - s0) / sr
            beep = 0.55 * math.sin(2.0 * math.pi * 2400.0 * t)
            left[i] = max(-0.98, min(0.98, left[i] * 0.15 + beep))
            right[i] = max(-0.98, min(0.98, right[i] * 0.15 + beep))

    _write_wav_16bit(path, [left, right], sr)


def _make_beep_in_silence(path: Path, *, dur: float = 2.0, beep_at: float = 0.8, beep_ms: float = 45.0, freq: float = 2000.0, sr: int = 44100) -> None:
    n = int(round(dur * sr))
    sig = [0.0] * n
    s0 = int(round(beep_at * sr))
    s1 = min(n, s0 + int(round((beep_ms / 1000.0) * sr)))
    for i in range(s0, s1):
        sig[i] = 0.5 * math.sin(2.0 * math.pi * freq * (i - s0) / sr)
    _write_wav_16bit(path, [sig], sr)


def _make_hook_track(path: Path, *, dur: float = 12.0, drop_at: float = 5.0, sr: int = 44100) -> None:
    """Quiet intro transitioning to energetic chordal drop at drop_at."""
    n = int(round(dur * sr))
    rng = random.Random(7)
    left = [0.0] * n
    right = [0.0] * n
    for i in range(n):
        t = i / sr
        amp = 0.04 if t < drop_at else 0.35
        l_s = amp * (0.5 * math.sin(2.0 * math.pi * 220.0 * t) + 0.5 * math.sin(2.0 * math.pi * 330.0 * t))
        r_s = amp * (0.5 * math.sin(2.0 * math.pi * 220.5 * t + 0.4) + 0.5 * math.sin(2.0 * math.pi * 440.0 * t + 0.2))
        left[i] = l_s + (rng.random() - 0.5) * amp * 0.1
        right[i] = r_s + (rng.random() - 0.5) * amp * 0.1
    _write_wav_16bit(path, [left, right], sr)


def _sample_catalog(now_iso: str = "2026-12-22T12:00:00Z") -> dict[str, Any]:
    return {
        "schema_version": "1.0.0",
        "freshness_window_hours": 168,
        "tracks": [
            {
                "track_id": "bgm_demo_trend_01",
                "title": "Demo Trend 01",
                "tier": 1,
                "license_class": "organic_trending",
                "license_name": "Platform-Trending-Organic",
                "collected_at": now_iso,
                "duration_sec": 30.0,
                "sha256": "a" * 64,
                "reuse_family_id": "fam_trend_01",
                "role": "hero_hook",
                "has_vocals": True,
                "is_holiday": False,
                "status": "active",
                "mood_tags": ["upbeat"],
                "mute_risk_level": "medium",
                "spark_ads_eligible": False,
                "standby_commercial_track_id": "bgm_demo_comm_01",
                "qa_metrics": {"analysis_sr": 44100, "lr_correlation": 0.45, "mono_fold_loss_db": 1.4, "pure_tone_ratio": 0.18, "short_beep_detected": False},
            },
            {
                "track_id": "bgm_demo_comm_01",
                "title": "Demo Comm 01",
                "tier": 2,
                "license_class": "commercial_cleared",
                "license_name": "AI-Commercial",
                "collected_at": now_iso,
                "duration_sec": 20.0,
                "sha256": "b" * 64,
                "reuse_family_id": "fam_comm_01",
                "role": "bgm_instrumental",
                "has_vocals": False,
                "is_holiday": False,
                "status": "active",
                "mood_tags": ["calm", "upbeat"],
                "mute_risk_level": "low",
                "spark_ads_eligible": True,
                "standby_commercial_track_id": None,
                "qa_metrics": {"analysis_sr": 44100, "lr_correlation": 0.55, "mono_fold_loss_db": 1.1, "pure_tone_ratio": 0.22, "short_beep_detected": False},
            },
            {
                "track_id": "bgm_demo_comm_02",
                "title": "Demo Comm 02",
                "tier": 3,
                "license_class": "commercial_cleared",
                "license_name": "CC0-1.0",
                "collected_at": now_iso,
                "duration_sec": 25.0,
                "sha256": "c" * 64,
                "reuse_family_id": "fam_comm_02",
                "role": "bgm_instrumental",
                "has_vocals": False,
                "is_holiday": False,
                "status": "active",
                "mood_tags": ["calm"],
                "mute_risk_level": "low",
                "spark_ads_eligible": True,
                "standby_commercial_track_id": None,
                "qa_metrics": {"analysis_sr": 44100, "lr_correlation": 0.62, "mono_fold_loss_db": 0.9, "pure_tone_ratio": 0.19, "short_beep_detected": False},
            },
            {
                "track_id": "bgm_demo_holiday_01",
                "title": "Demo Holiday 01",
                "tier": 3,
                "license_class": "commercial_cleared",
                "license_name": "Mixkit Stock Music Free License",
                "collected_at": now_iso,
                "duration_sec": 30.0,
                "sha256": "d" * 64,
                "reuse_family_id": None,
                "role": "bgm_instrumental",
                "has_vocals": False,
                "is_holiday": True,
                "status": "excluded_holiday",
                "mood_tags": ["holiday"],
                "mute_risk_level": "low",
                "spark_ads_eligible": True,
                "standby_commercial_track_id": None,
                "qa_metrics": {"analysis_sr": 44100, "lr_correlation": 0.50, "mono_fold_loss_db": 1.2, "pure_tone_ratio": 0.21, "short_beep_detected": False},
            },
            {
                "track_id": "bgm_demo_negphase_01",
                "title": "Demo NegPhase 01",
                "tier": 2,
                "license_class": "commercial_cleared",
                "license_name": "AI-Commercial",
                "collected_at": now_iso,
                "duration_sec": 30.0,
                "sha256": "e" * 64,
                "reuse_family_id": None,
                "role": "bgm_instrumental",
                "has_vocals": False,
                "is_holiday": False,
                "status": "quarantined",
                "mood_tags": ["calm"],
                "mute_risk_level": "low",
                "spark_ads_eligible": True,
                "standby_commercial_track_id": None,
                "qa_metrics": {"analysis_sr": 44100, "lr_correlation": -0.65, "mono_fold_loss_db": 4.5, "pure_tone_ratio": 0.20, "short_beep_detected": False},
            },
            {
                "track_id": "bgm_demo_unknown_01",
                "title": "Demo Unknown 01",
                "tier": 3,
                "license_class": "license_unknown",
                "license_name": "Unverified",
                "collected_at": now_iso,
                "duration_sec": 30.0,
                "sha256": "f" * 64,
                "reuse_family_id": None,
                "role": "bgm_instrumental",
                "has_vocals": False,
                "is_holiday": False,
                "status": "active",
                "mood_tags": ["calm"],
                "mute_risk_level": "high",
                "spark_ads_eligible": False,
                "standby_commercial_track_id": None,
                "qa_metrics": {"analysis_sr": 44100, "lr_correlation": 0.40, "mono_fold_loss_db": 1.6, "pure_tone_ratio": 0.15, "short_beep_detected": False},
            },
        ],
    }


# ---------------------------------------------------------------------------
# Unit & Integration Tests
# ---------------------------------------------------------------------------


class TestAudioDSP(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_1khz_pure_sine_flagged_review_required(self) -> None:
        p = self.dir / "sine_1k_mono.wav"
        _make_sine(p, freq=1000.0, dur=2.0, stereo_mode="mono")
        res = bgm_kit.analyze_audio_mix(p, role="bgm_instrumental", stage="raw")
        self.assertGreaterEqual(res["pure_tone_ratio"], 0.55)
        self.assertIn("review_required", res["flags"])
        self.assertFalse(res["short_beep_detected"], "Continuous 1kHz sine must not be mislabeled as short beep.")
        self.assertEqual(res["analysis_sr"], 44100)

    def test_45ms_beep_in_silence_and_music_detected(self) -> None:
        p1 = self.dir / "beep_silence.wav"
        _make_beep_in_silence(p1, dur=2.0, beep_at=0.8, beep_ms=45.0, freq=2200.0)
        r1 = bgm_kit.analyze_audio_mix(p1, role="sfx_bed", stage="raw")
        self.assertTrue(r1["short_beep_detected"], f"Expected 45ms beep detection in silence: {r1}")
        self.assertIn("review_required", r1["flags"])
        self.assertTrue(25.0 <= r1["short_beeps"][0]["duration_ms"] <= 250.0)

        p2 = self.dir / "beep_music.wav"
        _make_lofi_chords(p2, dur=3.0, add_45ms_beep_at=1.2)
        r2 = bgm_kit.analyze_audio_mix(p2, role="bgm_instrumental", stage="raw")
        self.assertTrue(r2["short_beep_detected"], f"Expected 45ms beep detection in chords: {r2}")

    def test_neg_phase_lr_cancellation_blocked_with_per_channel_rms(self) -> None:
        p = self.dir / "neg_phase.wav"
        _make_sine(p, freq=440.0, dur=1.5, amp=0.4, stereo_mode="neg_phase")
        res = bgm_kit.analyze_audio_mix(p, role="bgm_instrumental", stage="raw")
        self.assertEqual(res["verdict"], "block")
        self.assertFalse(res["ok"])
        self.assertLess(res["lr_correlation"], -0.99)
        self.assertGreater(res["mono_fold_loss_db"], 4.0)
        # Per-channel RMS must reflect real channel energy (~ -11 dBFS), NOT cancelled silence
        self.assertGreater(res["rms_per_channel_db"][0], -15.0)
        self.assertGreater(res["rms_per_channel_db"][1], -15.0)
        self.assertIn("PHASE_INVERTED_SPECTRAL_USES_LOUDER_CHANNEL", res["flags"])
        self.assertGreaterEqual(res["pure_tone_ratio"], 0.55)

    def test_stereo_mono_copy_blocked(self) -> None:
        p = self.dir / "mono_copy.wav"
        _make_sine(p, freq=440.0, dur=1.5, amp=0.35, stereo_mode="copy")
        res = bgm_kit.analyze_audio_mix(p, role="bgm_instrumental", stage="raw")
        self.assertTrue(res["stereo_mono_copy"])
        self.assertGreater(res["lr_correlation"], 0.9995)
        self.assertTrue(any("STEREO_MONO_COPY_FAIL" in b for b in res["blockers"]))
        self.assertEqual(res["verdict"], "block")

    def test_lofi_chords_pass_cleanly(self) -> None:
        p = self.dir / "lofi_chords.wav"
        _make_lofi_chords(p, dur=3.0)
        res = bgm_kit.analyze_audio_mix(p, role="bgm_instrumental", stage="raw")
        self.assertTrue(res["ok"], f"Expected Lo-Fi chords pass, got blockers={res['blockers']}")
        self.assertLess(res["pure_tone_ratio"], 0.55, f"Unexpected pure tone ratio: {res['pure_tone_ratio']}")
        self.assertFalse(res["short_beep_detected"])
        self.assertFalse(res["stereo_mono_copy"])
        self.assertLess(res["mono_fold_loss_db"], 3.0)

    def test_detect_hook_dynamic_vs_flat(self) -> None:
        p_dyn = self.dir / "hook_dyn.wav"
        _make_hook_track(p_dyn, dur=12.0, drop_at=5.0)
        r_dyn = bgm_kit.detect_hook_candidate(p_dyn, target_duration_sec=3.0, video_timeline_offset_sec=1.5)
        self.assertIn(r_dyn["confidence"], ("high", "medium"))
        self.assertAlmostEqual(r_dyn["hook_start_sec"], 5.0, delta=0.8)
        self.assertEqual(r_dyn["video_timeline_offset_sec"], 1.5)

        p_flat = self.dir / "hook_flat.wav"
        _make_sine(p_flat, freq=300.0, dur=6.0, stereo_mode="mono")
        r_flat = bgm_kit.detect_hook_candidate(p_flat, target_duration_sec=2.0)
        self.assertEqual(r_flat["confidence"], "low")
        self.assertTrue(r_flat["requires_manual_listen"])

    def test_offset_out_of_range_and_equal_length_edge(self) -> None:
        p = self.dir / "two_sec.wav"
        _make_lofi_chords(p, dur=2.0)
        # Equal-length edge: offset=0.0, duration=2.0 -> MUST PASS
        r_eq = bgm_kit.analyze_audio_mix(p, role="bgm_instrumental", offset_sec=0.0, target_duration_sec=2.0)
        self.assertTrue(r_eq["ok"])

        # Out-of-range offset -> MUST RAISE OFFSET_OUT_OF_RANGE (no silent 0.0s fallback!)
        with self.assertRaises(bgm_kit.BgmKitError) as ctx:
            bgm_kit.analyze_audio_mix(p, role="bgm_instrumental", offset_sec=1.5, target_duration_sec=1.0)
        self.assertEqual(ctx.exception.code, "OFFSET_OUT_OF_RANGE")

        # Negative offset -> OFFSET_OUT_OF_RANGE
        with self.assertRaises(bgm_kit.BgmKitError) as ctx2:
            bgm_kit.analyze_audio_mix(p, role="bgm_instrumental", offset_sec=-0.1, target_duration_sec=1.0)
        self.assertEqual(ctx2.exception.code, "OFFSET_OUT_OF_RANGE")

        # Explicit allow_loop=True permits overrun
        r_loop = bgm_kit.analyze_audio_mix(p, role="bgm_instrumental", offset_sec=1.5, target_duration_sec=1.0, allow_loop=True)
        self.assertTrue(r_loop["ok"])

    def test_vocal_clash_ducking_plan(self) -> None:
        p = self.dir / "vocal_bed.wav"
        _make_lofi_chords(p, dur=2.0)
        r_voc = bgm_kit.analyze_audio_mix(p, role="bgm_with_vocals", has_vocals=True)
        self.assertEqual(r_voc["ducking_plan"]["duck_db_range"], [-10.0, -8.0])
        self.assertEqual(r_voc["ducking_plan"]["vocal_pocket_eq_hz"], [300, 3000])
        r_inst = bgm_kit.analyze_audio_mix(p, role="bgm_instrumental", has_vocals=False)
        self.assertEqual(r_inst["ducking_plan"]["duck_db_range"], [-6.0, -5.5])
        self.assertIsNone(r_inst["ducking_plan"]["vocal_pocket_eq_hz"])


class TestAllocationAndLocking(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        self.now_iso = "2026-12-22T12:00:00Z"
        self.now = bgm_kit.parse_tz_timestamp(self.now_iso)
        self.cat_path = self.dir / "catalog.json"
        self.ledger_path = self.dir / "ledger.json"
        bgm_kit.write_json_atomic(self.cat_path, _sample_catalog(self.now_iso))

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_organic_direct_mix_vs_spark_ads_gate(self) -> None:
        # Tier 1 organic_trending allowed under organic_direct_mix with risk metadata
        r_org = bgm_kit.pick_track(
            self.cat_path,
            self.ledger_path,
            {"account_id": "ACC_A", "usage_context": "organic_direct_mix", "tier": 1, "reserve": True, "clean_mix_path": "clean.wav"},
            now=self.now,
        )
        resv = r_org["reservation"]
        self.assertEqual(resv["license_class"], "organic_trending")
        self.assertFalse(resv["spark_ads_eligible"])
        self.assertEqual(resv["standby_commercial_track_id"], "bgm_demo_comm_01")
        self.assertEqual(resv["mute_risk_level"], "medium")
        self.assertEqual(resv["clean_mix_path"], "clean.wav")
        self.assertIn("conversion_notice", resv)

        # Tier 1 organic_trending HARD-BLOCKED under spark_ads / paid_ads
        for usage in ("spark_ads", "paid_ads"):
            with self.assertRaises(bgm_kit.BgmKitError) as ctx:
                bgm_kit.pick_track(
                    self.cat_path,
                    self.ledger_path,
                    {"account_id": "ACC_B", "usage_context": usage, "tier": 1},
                    now=self.now,
                )
            self.assertEqual(ctx.exception.code, "NO_ELIGIBLE_TRACK")

        # license_unknown blocked under both organic_direct_mix and spark_ads when forced
        unknown_only = {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [_sample_catalog(self.now_iso)["tracks"][5]]}
        u_path = self.dir / "unknown.json"
        bgm_kit.write_json_atomic(u_path, unknown_only)
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(u_path, self.ledger_path, {"account_id": "ACC_C", "usage_context": "organic_direct_mix"}, now=self.now)

    def test_20_request_single_track_race(self) -> None:
        single_cat = {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [_sample_catalog(self.now_iso)["tracks"][1]]}
        sc_path = self.dir / "single.json"
        bgm_kit.write_json_atomic(sc_path, single_cat)

        def _worker(i: int) -> tuple[bool, str]:
            try:
                out = bgm_kit.pick_track(
                    sc_path,
                    self.ledger_path,
                    {"account_id": f"ACC_{i:02d}", "usage_context": "commercial_organic", "reserve": True, "request_id": f"race_{i}"},
                    now=self.now,
                )
                return True, out["reservation"]["track_id"]
            except bgm_kit.BgmKitError as exc:
                return False, exc.code

        with concurrent.futures.ThreadPoolExecutor(max_workers=20) as pool:
            results = list(pool.map(_worker, range(20)))

        wins = [r for r in results if r[0]]
        losses = [r for r in results if not r[0]]
        self.assertEqual(len(wins), 1, f"Expected exactly 1 winner in 20-way race, got {len(wins)}: {results}")
        self.assertEqual(len(losses), 19)
        ledger = bgm_kit.load_json_strict(self.ledger_path.read_text(encoding="utf-8"))
        self.assertEqual(len(ledger["reservations"]), 1)

    def test_idempotent_retry(self) -> None:
        r1 = bgm_kit.pick_track(
            self.cat_path,
            self.ledger_path,
            {"account_id": "ACC_IDEM", "usage_context": "commercial_organic", "reserve": True, "request_id": "req_abc_1"},
            now=self.now,
        )
        r2 = bgm_kit.pick_track(
            self.cat_path,
            self.ledger_path,
            {"account_id": "ACC_IDEM", "usage_context": "commercial_organic", "reserve": True, "request_id": "req_abc_1"},
            now=self.now,
        )
        self.assertFalse(r1["idempotent_replay"])
        self.assertTrue(r2["idempotent_replay"])
        self.assertEqual(r1["reservation"]["reservation_id"], r2["reservation"]["reservation_id"])
        ledger = bgm_kit.load_json_strict(self.ledger_path.read_text(encoding="utf-8"))
        self.assertEqual(len(ledger["reservations"]), 1)

    def test_seedable_dispersion_and_reproducibility(self) -> None:
        picks_a = [
            bgm_kit.pick_track(
                self.cat_path,
                self.dir / f"l_a_{i}.json",
                {"account_id": "ACC_S", "usage_context": "organic_direct_mix", "clean_mix_path": "clean.wav", "seed": 12345},
                now=self.now,
            )["reservation"]["track_id"]
            for i in range(5)
        ]
        self.assertEqual(len(set(picks_a)), 1, "Same seed must produce identical selection.")

        seen = {
            bgm_kit.pick_track(
                self.cat_path,
                self.dir / f"l_b_{s}.json",
                {"account_id": "ACC_S", "usage_context": "organic_direct_mix", "clean_mix_path": "clean.wav", "seed": s},
                now=self.now,
            )["reservation"]["track_id"]
            for s in range(40)
        }
        self.assertGreater(len(seen), 1, "Varying seeds must disperse picks across eligible pool.")

    def test_canonical_account_id_and_cooldown_and_168h_freshness(self) -> None:
        # Reserve under #007; retry under 7 and 007 -> must NOT reuse same track even after 400h (permanent same-account no-repeat)
        r1 = bgm_kit.pick_track(
            self.cat_path,
            self.ledger_path,
            {"account_id": "#007", "usage_context": "commercial_organic", "reserve": True, "commit": True},
            now=self.now,
        )
        r2 = bgm_kit.pick_track(
            self.cat_path,
            self.ledger_path,
            {"account_id": "7", "usage_context": "commercial_organic", "reserve": True},
            now=self.now + dt.timedelta(hours=400),
        )
        self.assertNotEqual(r1["reservation"]["track_id"], r2["reservation"]["track_id"])
        with self.assertRaises(bgm_kit.BgmKitError) as ctx:
            bgm_kit.pick_track(
                self.cat_path,
                self.ledger_path,
                {"account_id": "007", "usage_context": "commercial_organic"},
                now=self.now + dt.timedelta(hours=800),
            )
        self.assertEqual(ctx.exception.code, "NO_ELIGIBLE_TRACK")

        # External allow_short_cooldown_for_test backdoor is permanently removed
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_bd1:
            bgm_kit.pick_track(
                self.cat_path,
                self.dir / "bd1.json",
                {"account_id": "ACC_BD", "usage_context": "commercial_organic", "cross_account_cooldown_hours": 0, "allow_short_cooldown_for_test": True},
                now=self.now,
            )
        self.assertEqual(ctx_bd1.exception.code, "INVALID_COOLDOWN")
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_bd2:
            bgm_kit.pick_track(
                self.cat_path,
                self.dir / "bd2.json",
                {"account_id": "ACC_BD", "usage_context": "commercial_organic", "cross_account_cooldown_hours": 336, "allow_short_cooldown_for_test": True},
                now=self.now,
            )
        self.assertEqual(ctx_bd2.exception.code, "INVALID_REQUEST")

        # Tier 1 freshness > 168h rejected
        stale_now = self.now + dt.timedelta(hours=169)
        aud = bgm_kit.audit_catalog(_sample_catalog(self.now_iso), now=stale_now)
        self.assertTrue(any(f.get("code") == "STALE_TIER1_EXCEEDED_168H" for f in aud["findings"]))
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(self.cat_path, self.dir / "fresh.json", {"account_id": "ACC_F", "tier": 1}, now=stale_now)

    def test_atomic_batch_rollback(self) -> None:
        # Only 3 eligible non-holiday/non-quarantined/non-unknown tracks exist; requesting 4 must roll back all!
        reqs = [{"account_id": f"ACC_BAT_{i}", "usage_context": "organic_direct_mix", "clean_mix_path": "clean.wav"} for i in range(4)]
        with self.assertRaises(bgm_kit.BgmKitError) as ctx:
            bgm_kit.allocate_batch(self.cat_path, self.ledger_path, reqs, now=self.now, seed=99)
        self.assertEqual(ctx.exception.code, "NO_ELIGIBLE_TRACK")
        self.assertFalse(self.ledger_path.exists(), "Failed batch must not write partial ledger.")

    def test_r2_security_licensing_and_lifecycle_regressions(self) -> None:
        # 1. request_id idempotency rejects account/usage mismatch and released status; commit=True transitions reserved->committed
        r1 = bgm_kit.pick_track(
            self.cat_path,
            self.ledger_path,
            {"account_id": "ACC_M", "usage_context": "organic_direct_mix", "tier": 1, "clean_mix_path": "clean.wav", "reserve": True, "request_id": "rid_1"},
            now=self.now,
        )
        self.assertEqual(r1["reservation"]["status"], "reserved")
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_u:
            bgm_kit.pick_track(self.cat_path, self.ledger_path, {"account_id": "ACC_M", "usage_context": "spark_ads", "request_id": "rid_1"}, now=self.now)
        self.assertEqual(ctx_u.exception.code, "REQUEST_ID_CONFLICT")
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_a:
            bgm_kit.pick_track(self.cat_path, self.ledger_path, {"account_id": "ACC_OTHER", "usage_context": "organic_direct_mix", "request_id": "rid_1"}, now=self.now)
        self.assertEqual(ctx_a.exception.code, "REQUEST_ID_CONFLICT")
        # Invalid jump reserved -> published rejected
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_j:
            bgm_kit.transition_reservation(self.ledger_path, request_id="rid_1", target_status="published", now=self.now)
        self.assertEqual(ctx_j.exception.code, "INVALID_TRANSITION")
        # Idempotent commit upgrades reserved -> committed
        rc = bgm_kit.pick_track(
            self.cat_path,
            self.ledger_path,
            {"account_id": "ACC_M", "usage_context": "organic_direct_mix", "clean_mix_path": "clean.wav", "commit": True, "request_id": "rid_1"},
            now=self.now,
        )
        self.assertEqual(rc["reservation"]["status"], "committed")
        # Valid committed -> released; subsequent replay rejected
        rel = bgm_kit.transition_reservation(self.ledger_path, request_id="rid_1", target_status="released", now=self.now)
        self.assertEqual(rel["reservation"]["status"], "released")
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_rel:
            bgm_kit.pick_track(self.cat_path, self.ledger_path, {"account_id": "ACC_M", "usage_context": "organic_direct_mix", "request_id": "rid_1"}, now=self.now)
        self.assertEqual(ctx_rel.exception.code, "REQUEST_ID_RELEASED")

        # 2. Missing spark_ads_eligible hard-blocked for spark_ads / paid_ads
        cat_missing_elig = _sample_catalog(self.now_iso)
        t_comm = dict(cat_missing_elig["tracks"][1])
        t_comm.pop("spark_ads_eligible", None)
        p_miss = self.dir / "miss_elig.json"
        bgm_kit.write_json_atomic(p_miss, {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [t_comm]})
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(p_miss, self.dir / "l_miss.json", {"account_id": "ACC_X", "usage_context": "spark_ads"}, now=self.now)

        # 3. Missing clean_mix_path blocked for organic_trending under organic_direct_mix
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_cm:
            bgm_kit.pick_track(
                self.cat_path,
                self.dir / "l_cm.json",
                {"account_id": "ACC_CM", "usage_context": "organic_direct_mix", "tier": 1, "reserve": True},
                now=self.now,
            )
        self.assertEqual(ctx_cm.exception.code, "CLEAN_MIX_PATH_REQUIRED")

        # 4. Legacy ledger bgm_id / filename / reserved_at mapping + fail-closed missing timestamp
        leg_ledger = self.dir / "legacy_ledger.json"
        bgm_kit.write_json_atomic(
            leg_ledger,
            {
                "schema_version": "1.0.0",
                "cross_account_cooldown_hours": 336,
                "history_records": [{"account_id": "ACC_LEG", "bgm_id": "bgm_demo_comm_01", "status": "committed"}],
                "reservations": [{"account_id": "ACC_OTHER_LEG", "filename": "bgm_demo_comm_02.mp3", "status": "reserved"}],
            },
        )
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(self.cat_path, leg_ledger, {"account_id": "ACC_LEG", "usage_context": "commercial_organic"}, now=self.now)

        # 5. allocate-batch rejects reserve=false; dry_run writes nothing
        bat_ledger = self.dir / "bat_r2.json"
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_rf:
            bgm_kit.allocate_batch(self.cat_path, bat_ledger, [{"account_id": "ACC_B1", "reserve": False}], now=self.now)
        self.assertEqual(ctx_rf.exception.code, "INVALID_BATCH_ITEM")
        dry = bgm_kit.allocate_batch(
            self.cat_path,
            bat_ledger,
            [{"account_id": "ACC_B1", "usage_context": "commercial_organic"}],
            now=self.now,
            dry_run=True,
        )
        self.assertTrue(dry["dry_run"])
        self.assertEqual(dry["new_allocations"], [])
        self.assertEqual(dry["reservations"], [])
        self.assertFalse(bat_ledger.exists())

        # 6. Freshness cap: catalog cannot inflate freshness_window_hours > 168h
        inflated = _sample_catalog(self.now_iso)
        inflated["freshness_window_hours"] = 336
        inf_path = self.dir / "inflated.json"
        bgm_kit.write_json_atomic(inf_path, inflated)
        aud_inf = bgm_kit.audit_catalog(inflated, now=self.now)
        self.assertFalse(aud_inf["ok"])
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(inf_path, self.dir / "l_inf.json", {"account_id": "ACC_INF", "tier": 1}, now=self.now + dt.timedelta(hours=200))

        # 7. Mono-copy blocked in audit-catalog and pick
        mc_cat = _sample_catalog(self.now_iso)
        mc_track = dict(mc_cat["tracks"][1])
        mc_track["qa_metrics"] = {**mc_track["qa_metrics"], "lr_correlation": 1.0}
        mc_path = self.dir / "mc.json"
        bgm_kit.write_json_atomic(mc_path, {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [mc_track]})
        self.assertFalse(bgm_kit.audit_catalog(bgm_kit.load_json_strict(mc_path.read_text("utf-8")), now=self.now)["ok"])
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(mc_path, self.dir / "l_mc.json", {"account_id": "ACC_MC", "usage_context": "spark_ads"}, now=self.now)

        # 8. Stale lock recovery TOCTOU: replacement live lock during pid_checker must NEVER be deleted
        target = self.dir / "race_lock.json"
        lock_p = target.with_name(f"{target.name}.lock")
        lock_p.write_text(json.dumps({"token": "old_tok", "pid": 999991, "hostname": socket.gethostname(), "created_at": "2026-12-20T00:00:00Z"}), encoding="utf-8")

        def _mutating_pid_checker(_pid: int) -> bool:
            # Simulate another worker replacing dead lock with a fresh live lock mid-check
            lock_p.unlink()
            lock_p.write_text(json.dumps({"token": "new_live_tok", "pid": os.getpid(), "hostname": socket.gethostname(), "created_at": self.now_iso}), encoding="utf-8")
            return False

        broke = bgm_kit._try_break_dead_lock(lock_p, stale_grace_sec=0.0, pid_checker=_mutating_pid_checker)
        self.assertFalse(broke)
        self.assertTrue(lock_p.exists())
        self.assertEqual(json.loads(lock_p.read_text("utf-8"))["token"], "new_live_tok")

    def test_r2_audio_qa_regressions(self) -> None:
        # 1. offset == duration rejected even when allow_loop=True
        p_short = self.dir / "one_sec.wav"
        _make_lofi_chords(p_short, dur=1.0)
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_eq:
            bgm_kit.validate_offset_and_duration(1.0, 1.0, 0.5, allow_loop=True)
        self.assertEqual(ctx_eq.exception.code, "OFFSET_OUT_OF_RANGE")
        # detect-hook honors offset_sec and rejects target_duration_sec > remaining (no silent shorten)
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_hk:
            bgm_kit.detect_hook_candidate(p_short, offset_sec=0.4, target_duration_sec=2.0)
        self.assertEqual(ctx_hk.exception.code, "OFFSET_OUT_OF_RANGE")

        # 2. 4x oversampled true peak catches inter-sample peak > -2.0 dBTP even when sample peak < -2.0 dBFS
        p_isp = self.dir / "isp.wav"
        sr = 44100
        n = sr // 2
        amp = 0.985  # continuous true peak ~ -0.13 dBTP; Nyquist/4 sample peak = 0.985*sin(pi/4) ~ -3.14 dBFS
        sig = [amp * math.sin(math.pi * 0.5 * i + math.pi * 0.25) for i in range(n)]
        sig_r = [amp * math.sin(math.pi * 0.5 * i + math.pi * 0.25 + 0.15) for i in range(n)]
        _write_wav_16bit(p_isp, [sig, sig_r], sr)
        r_isp = bgm_kit.analyze_audio_mix(p_isp, role="bgm_instrumental", stage="post_aac")
        self.assertLess(r_isp["peak_dbfs"], -2.0)
        self.assertGreater(r_isp["true_peak_dbtp"], -2.0)
        self.assertTrue(any("TRUE_PEAK_EXCEEDS_LIMIT" in b for b in r_isp["blockers"]))

        # 3. Stereo / silence / dead-channel hard gates
        p_sil = self.dir / "silence.wav"
        _write_wav_16bit(p_sil, [[0.0] * 4410, [0.0] * 4410], 44100)
        r_sil = bgm_kit.analyze_audio_mix(p_sil, role="bgm_instrumental")
        self.assertTrue(any("SILENT_AUDIO_BLOCK" in b for b in r_sil["blockers"]))

        p_dead = self.dir / "dead_r.wav"
        s_on = [0.25 * math.sin(2.0 * math.pi * 440.0 * i / 44100) for i in range(4410)]
        _write_wav_16bit(p_dead, [s_on, [0.0] * 4410], 44100)
        r_dead = bgm_kit.analyze_audio_mix(p_dead, role="bgm_instrumental")
        self.assertTrue(any("DEAD_CHANNEL_BLOCK" in b for b in r_dead["blockers"]))

        p_mono_bgm = self.dir / "mono_bgm.wav"
        _write_wav_16bit(p_mono_bgm, [s_on], 44100)
        r_mb = bgm_kit.analyze_audio_mix(p_mono_bgm, role="bgm_instrumental")
        self.assertTrue(any("MONO_CHANNEL_BLOCK" in b for b in r_mb["blockers"]))

        # 4. 16 kHz source WAV with 45ms 1kHz & 2.2kHz beeps resampled to locked 44100 Hz -> both caught; --sr 16000 rejected
        for freq in (1000.0, 2200.0):
            pb = self.dir / f"beep16k_{int(freq)}.wav"
            _make_beep_in_silence(pb, dur=2.0, beep_at=0.8, beep_ms=45.0, freq=freq, sr=16000)
            rb = bgm_kit.analyze_audio_mix(pb, role="sfx_bed")
            self.assertEqual(rb["analysis_sr"], 44100)
            self.assertTrue(rb["short_beep_detected"], f"Missed 45ms {freq}Hz beep from 16kHz source: {rb}")
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_sr:
            bgm_kit.analyze_audio_mix(p_short, role="bgm_instrumental", analysis_sr=16000)
        self.assertEqual(ctx_sr.exception.code, "INVALID_SAMPLE_RATE")

    def test_r3_final_hardening_regressions(self) -> None:
        # 1. request_id retry (incl. commit=True) blocks revoked spark_ads_eligible and missing clean_mix_path
        rev_cat = _sample_catalog(self.now_iso)
        rev_ledger = self.dir / "rev_ledger.json"
        rev_cat_path = self.dir / "rev_cat.json"
        bgm_kit.write_json_atomic(rev_cat_path, rev_cat)
        r_paid = bgm_kit.pick_track(
            rev_cat_path,
            rev_ledger,
            {"account_id": "ACC_REV", "usage_context": "spark_ads", "tier": 2, "reserve": True, "request_id": "rid_rev"},
            now=self.now,
        )
        self.assertEqual(r_paid["reservation"]["status"], "reserved")
        # Now revoke spark_ads_eligible in catalog
        rev_cat["tracks"][1]["spark_ads_eligible"] = False
        bgm_kit.write_json_atomic(rev_cat_path, rev_cat)
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_rv:
            bgm_kit.pick_track(
                rev_cat_path,
                rev_ledger,
                {"account_id": "ACC_REV", "usage_context": "spark_ads", "commit": True, "request_id": "rid_rev"},
                now=self.now,
            )
        self.assertEqual(ctx_rv.exception.code, "RESERVATION_ELIGIBILITY_REVOKED")

        # Old organic_trending reservation with clean_mix_path=None blocked on retry/commit
        old_org_ledger = self.dir / "old_org.json"
        bgm_kit.write_json_atomic(
            old_org_ledger,
            {
                "schema_version": "1.0.0",
                "cross_account_cooldown_hours": 336,
                "history_records": [],
                "reservations": [
                    {
                        "reservation_id": "res_old_org",
                        "request_id": "rid_old_org",
                        "account_id": "ACC_ORG",
                        "track_id": "bgm_demo_trend_01",
                        "status": "reserved",
                        "usage_context": "organic_direct_mix",
                        "clean_mix_path": None,
                        "created_at": self.now_iso,
                        "updated_at": self.now_iso,
                    }
                ],
            },
        )
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_ocm:
            bgm_kit.pick_track(
                self.cat_path,
                old_org_ledger,
                {"account_id": "ACC_ORG", "usage_context": "organic_direct_mix", "commit": True, "request_id": "rid_old_org"},
                now=self.now,
            )
        self.assertEqual(ctx_ocm.exception.code, "CLEAN_MIX_PATH_REQUIRED")

        # 2. Missing or non-standard license_class blocked on organic_direct_mix
        bad_lic_cat = _sample_catalog(self.now_iso)
        t_bl = dict(bad_lic_cat["tracks"][1])
        t_bl["license_class"] = "mystery_license"
        bl_path = self.dir / "bad_lic.json"
        bgm_kit.write_json_atomic(bl_path, {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [t_bl]})
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(bl_path, self.dir / "l_bl.json", {"account_id": "ACC_BL", "usage_context": "organic_direct_mix"}, now=self.now)

        # 3. Hard cooldown floor >= 336h by default (0 and 100 rejected)
        for bad_cd in (0, 100):
            with self.assertRaises(bgm_kit.BgmKitError) as ctx_cd:
                bgm_kit.pick_track(
                    self.cat_path,
                    self.dir / f"l_cd_{bad_cd}.json",
                    {"account_id": "ACC_CD", "usage_context": "commercial_organic", "cross_account_cooldown_hours": bad_cd},
                    now=self.now,
                )
            self.assertEqual(ctx_cd.exception.code, "INVALID_COOLDOWN")

        # 4. pure_tone_ratio >= 0.55 and short_beep_detected=True excluded on pick
        qa_cat = _sample_catalog(self.now_iso)
        t_pt = dict(qa_cat["tracks"][1])
        t_pt["track_id"] = "bgm_pt_bad"
        t_pt["qa_metrics"] = {**t_pt["qa_metrics"], "pure_tone_ratio": 0.62}
        t_bp = dict(qa_cat["tracks"][2])
        t_bp["track_id"] = "bgm_bp_bad"
        t_bp["qa_metrics"] = {**t_bp["qa_metrics"], "short_beep_detected": True}
        qa_path = self.dir / "qa_bad.json"
        bgm_kit.write_json_atomic(qa_path, {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [t_pt, t_bp]})
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(qa_path, self.dir / "l_qa1.json", {"account_id": "ACC_Q1", "usage_context": "spark_ads", "include_review_required": True}, now=self.now)
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(qa_path, self.dir / "l_qa2.json", {"account_id": "ACC_Q2", "usage_context": "organic_direct_mix"}, now=self.now)
        r_opt = bgm_kit.pick_track(qa_path, self.dir / "l_qa3.json", {"account_id": "ACC_Q3", "usage_context": "organic_direct_mix", "include_review_required": True}, now=self.now)
        self.assertIn(r_opt["reservation"]["track_id"], ("bgm_pt_bad", "bgm_bp_bad"))

        # 5. Lifecycle conflict check: mismatched reservation_id / request_id / account_id rejected
        lc_ledger = self.dir / "lc_ledger.json"
        p1 = bgm_kit.pick_track(
            self.cat_path,
            lc_ledger,
            {"account_id": "ACC_L1", "usage_context": "commercial_organic", "tier": 2, "reserve": True, "request_id": "lc_r1"},
            now=self.now,
        )
        p2 = bgm_kit.pick_track(
            self.cat_path,
            lc_ledger,
            {"account_id": "ACC_L2", "usage_context": "commercial_organic", "tier": 3, "reserve": True, "request_id": "lc_r2"},
            now=self.now,
        )
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_lc1:
            bgm_kit.transition_reservation(
                lc_ledger,
                reservation_id=p1["reservation"]["reservation_id"],
                request_id="lc_r2",
                target_status="released",
                now=self.now,
            )
        self.assertEqual(ctx_lc1.exception.code, "RESERVATION_ID_CONFLICT")
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_lc2:
            bgm_kit.transition_reservation(
                lc_ledger,
                reservation_id=p2["reservation"]["reservation_id"],
                account_id="ACC_WRONG",
                target_status="released",
                now=self.now,
            )
        self.assertEqual(ctx_lc2.exception.code, "RESERVATION_ID_CONFLICT")

        # 6. Stale dead-PID .reaper does NOT deadlock stale lock recovery
        target = self.dir / "reaper_test.json"
        lock_p = target.with_name(f"{target.name}.lock")
        reaper_p = target.with_name(f"{target.name}.lock.reaper")
        lock_p.write_text(json.dumps({"token": "dead_main", "pid": 999991, "hostname": socket.gethostname(), "created_at": "2026-12-20T00:00:00Z"}), encoding="utf-8")
        reaper_p.write_text(json.dumps({"token": "dead_reaper", "pid": 999992, "hostname": socket.gethostname(), "created_at": "2026-12-20T00:00:00Z"}), encoding="utf-8")
        with bgm_kit.exclusive_file_lock(target, timeout_sec=1.0, poll_interval_sec=0.02, pid_checker=lambda _pid: False) as held:
            self.assertNotEqual(held["token"], "dead_main")
        self.assertFalse(lock_p.exists())
        self.assertFalse(reaper_p.exists())

        # 7. Native 48kHz true-peak computed BEFORE resampling to 44100 Hz
        p_48k = self.dir / "isp_48k.wav"
        sr48 = 48000
        n48 = sr48 // 2
        amp = 0.985
        sig_l = [amp * math.sin(math.pi * 0.5 * i + math.pi * 0.25) for i in range(n48)]
        sig_r = [amp * math.sin(math.pi * 0.5 * i + math.pi * 0.25 + 0.15) for i in range(n48)]
        _write_wav_16bit(p_48k, [sig_l, sig_r], sr48)
        r48 = bgm_kit.analyze_audio_mix(p_48k, role="bgm_instrumental", stage="post_aac")
        self.assertEqual(r48["native_sr"], 48000)
        self.assertEqual(r48["analysis_sr"], 44100)
        self.assertLess(r48["peak_dbfs"], -2.0)
        self.assertGreater(r48["true_peak_dbtp"], -2.0)
        self.assertTrue(any("TRUE_PEAK_EXCEEDS_LIMIT" in b for b in r48["blockers"]))

    def test_stale_lock_safety_and_fail_closed_permission_error(self) -> None:
        target = self.dir / "lock_target.json"
        lock_path = target.with_name(f"{target.name}.lock")
        stale_meta = {
            "token": "tok_other",
            "pid": 999999,
            "hostname": socket.gethostname(),
            "created_at": "2026-12-20T00:00:00Z",
        }
        lock_path.write_text(json.dumps(stale_meta), encoding="utf-8")

        # Mismatched token release MUST NOT delete lock
        self.assertFalse(bgm_kit.release_lock_if_token_matches(lock_path, "wrong_tok"))
        self.assertTrue(lock_path.exists())

        # Fail-closed: if pid_checker returns True (e.g. Windows ERROR_ACCESS_DENIED), lock MUST NOT be broken!
        with self.assertRaises(bgm_kit.BgmKitError) as ctx:
            with bgm_kit.exclusive_file_lock(target, timeout_sec=0.15, poll_interval_sec=0.02, pid_checker=lambda _pid: True):
                pass
        self.assertEqual(ctx.exception.code, "LOCK_TIMEOUT")
        self.assertTrue(lock_path.exists())

        # Provably dead PID on same host -> recovered cleanly and released on exit
        with bgm_kit.exclusive_file_lock(target, timeout_sec=1.0, poll_interval_sec=0.02, pid_checker=lambda _pid: False) as held:
            self.assertNotEqual(held["token"], "tok_other")
        self.assertFalse(lock_path.exists())

    def test_equal_length_pick_and_offset_out_of_range(self) -> None:
        # comm_01 duration=20.0 -> offset=0.0, target=20.0 passes
        r_ok = bgm_kit.pick_track(
            self.cat_path,
            self.dir / "eq_l.json",
            {"account_id": "ACC_EQ", "usage_context": "commercial_organic", "tier": 2, "offset_sec": 0.0, "target_duration_sec": 20.0},
            now=self.now,
        )
        self.assertEqual(r_ok["reservation"]["track_id"], "bgm_demo_comm_01")
        # offset=5.0, target=20.0 exceeds 20.0 -> OFFSET_OUT_OF_RANGE
        with self.assertRaises(bgm_kit.BgmKitError) as ctx:
            bgm_kit.pick_track(
                self.cat_path,
                self.dir / "oor_l.json",
                {"account_id": "ACC_OOR", "usage_context": "commercial_organic", "tier": 2, "offset_sec": 5.0, "target_duration_sec": 20.0},
                now=self.now,
            )
        self.assertEqual(ctx.exception.code, "OFFSET_OUT_OF_RANGE")

    def test_s1_numeric_validation_ledger_integrity_and_now_guard(self) -> None:
        # 1. Reject bool, nan, inf, string, negative for cooldown / offset / duration / freshness
        for bad_cd in (True, False, float("nan"), float("inf"), float("-inf"), "336", -10):
            with self.assertRaises(bgm_kit.BgmKitError) as ctx:
                bgm_kit.pick_track(
                    self.cat_path,
                    self.dir / "bad_cd.json",
                    {"account_id": "ACC_N1", "usage_context": "commercial_organic", "cross_account_cooldown_hours": bad_cd},
                    now=self.now,
                )
            self.assertEqual(ctx.exception.code, "INVALID_COOLDOWN")

        for bad_num in (True, False, float("nan"), float("inf"), "1.0", -0.5):
            with self.assertRaises(bgm_kit.BgmKitError) as ctx_o:
                bgm_kit.pick_track(
                    self.cat_path,
                    self.dir / "bad_off.json",
                    {"account_id": "ACC_N2", "usage_context": "commercial_organic", "offset_sec": bad_num},
                    now=self.now,
                )
            self.assertEqual(ctx_o.exception.code, "OFFSET_OUT_OF_RANGE")
            with self.assertRaises(bgm_kit.BgmKitError) as ctx_d:
                bgm_kit.pick_track(
                    self.cat_path,
                    self.dir / "bad_dur.json",
                    {"account_id": "ACC_N3", "usage_context": "commercial_organic", "target_duration_sec": bad_num},
                    now=self.now,
                )
            self.assertEqual(ctx_d.exception.code, "OFFSET_OUT_OF_RANGE")

        for bad_fresh in (True, False, 0, -5, "168", float("nan"), float("inf")):
            bad_cat = _sample_catalog(self.now_iso)
            bad_cat["freshness_window_hours"] = bad_fresh
            aud = bgm_kit.audit_catalog(bad_cat, now=self.now)
            self.assertFalse(aud["ok"])
            if not (isinstance(bad_fresh, float) and not math.isfinite(bad_fresh)):
                bp = self.dir / "bad_fresh.json"
                bgm_kit.write_json_atomic(bp, bad_cat)
                with self.assertRaises(bgm_kit.BgmKitError) as ctx_f:
                    bgm_kit.pick_track(bp, self.dir / "l_bf.json", {"account_id": "ACC_BF", "usage_context": "commercial_organic"}, now=self.now)
                self.assertEqual(ctx_f.exception.code, "INVALID_FRESHNESS")

        # 2. Corrupted or malformed existing ledger MUST raise INVALID_LEDGER (never reset)
        corrupt_cases = [
            "{not valid json",
            "{}",
            json.dumps({"schema_version": "1.0.0", "cross_account_cooldown_hours": 336, "history_records": "bad", "reservations": []}),
            json.dumps({"schema_version": "1.0.0", "cross_account_cooldown_hours": True, "history_records": [], "reservations": []}),
            json.dumps({"schema_version": "1.0.0", "cross_account_cooldown_hours": 336, "history_records": [], "reservations": [{"account_id": "ACC_1"}]}),
        ]
        for idx, payload in enumerate(corrupt_cases):
            lp = self.dir / f"corrupt_{idx}.json"
            lp.write_text(payload, encoding="utf-8")
            with self.assertRaises(bgm_kit.BgmKitError) as ctx_l:
                bgm_kit.pick_track(self.cat_path, lp, {"account_id": "ACC_C", "usage_context": "commercial_organic", "reserve": True}, now=self.now)
            self.assertEqual(ctx_l.exception.code, "INVALID_LEDGER")
            self.assertEqual(lp.read_text(encoding="utf-8"), payload)

        # 3. CLI --now blocked for mutating writes, allowed for audit & read-only preview & dry-run
        mut_ledger = self.dir / "cli_mut.json"
        rc_mut = bgm_kit.main(["pick", "--catalog", str(self.cat_path), "--ledger", str(mut_ledger), "--account", "ACC_CLI", "--reserve", "--now", self.now_iso])
        self.assertEqual(rc_mut, 2)
        self.assertFalse(mut_ledger.exists())
        rc_ro = bgm_kit.main(["pick", "--catalog", str(self.cat_path), "--ledger", str(mut_ledger), "--account", "ACC_CLI", "--usage", "commercial_organic", "--now", self.now_iso])
        self.assertEqual(rc_ro, 0)
        self.assertFalse(mut_ledger.exists())

    def test_s1_replay_full_binding_and_transition_anti_bypass(self) -> None:
        cat_obj = _sample_catalog(self.now_iso)
        cat_obj["tracks"][1]["filename"] = "CommTrack_01.wav"
        cp = self.dir / "cat_fn.json"
        lp = self.dir / "led_fn.json"
        bgm_kit.write_json_atomic(cp, cat_obj)

        r1 = bgm_kit.pick_track(
            cp,
            lp,
            {
                "account_id": "ACC_R1",
                "usage_context": "organic_direct_mix",
                "track_id": "bgm_demo_comm_01",
                "offset_sec": 2.0,
                "target_duration_sec": 10.0,
                "max_organic_accounts_per_week": 2,
                "reserve": True,
                "request_id": "req_bind_1",
            },
            now=self.now,
        )
        resv = r1["reservation"]
        self.assertEqual(resv["filename"], "CommTrack_01.wav")
        self.assertIn("commtrack_01", resv["identity_keys"]["track_ids"])

        # Changing offset, duration, track_id, or weekly policy on same request_id raises REQUEST_ID_CONFLICT
        for bad_override in (
            {"offset_sec": 3.0},
            {"target_duration_sec": 12.0},
            {"track_id": "bgm_demo_comm_02"},
            {"max_organic_accounts_per_week": 1},
        ):
            req_bad = {
                "account_id": "ACC_R1",
                "usage_context": "organic_direct_mix",
                "track_id": "bgm_demo_comm_01",
                "offset_sec": 2.0,
                "target_duration_sec": 10.0,
                "max_organic_accounts_per_week": 2,
                "request_id": "req_bind_1",
                **bad_override,
            }
            with self.assertRaises(bgm_kit.BgmKitError) as ctx:
                bgm_kit.pick_track(cp, lp, req_bad, now=self.now)
            self.assertEqual(ctx.exception.code, "REQUEST_ID_CONFLICT")

        # Live catalog quarantine blocks replay AND transition with catalog_path
        cat_obj["tracks"][1]["status"] = "quarantined"
        bgm_kit.write_json_atomic(cp, cat_obj)
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_q:
            bgm_kit.pick_track(
                cp,
                lp,
                {
                    "account_id": "ACC_R1",
                    "usage_context": "organic_direct_mix",
                    "offset_sec": 2.0,
                    "target_duration_sec": 10.0,
                    "max_organic_accounts_per_week": 2,
                    "request_id": "req_bind_1",
                },
                now=self.now,
            )
        self.assertEqual(ctx_q.exception.code, "RESERVATION_ELIGIBILITY_REVOKED")
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_tq:
            bgm_kit.transition_reservation(lp, request_id="req_bind_1", target_status="committed", now=self.now, catalog_path=cp)
        self.assertEqual(ctx_tq.exception.code, "RESERVATION_ELIGIBILITY_REVOKED")

    def test_s1_weekly_organic_policy_boundaries_and_pair_proof(self) -> None:
        # Single commercial_cleared track + one organic_trending track
        comm_tr = dict(_sample_catalog(self.now_iso)["tracks"][1])
        trend_tr = dict(_sample_catalog(self.now_iso)["tracks"][0])
        single_comm_cat = self.dir / "single_comm.json"
        bgm_kit.write_json_atomic(single_comm_cat, {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [comm_tr]})

        # 1. Default max_organic_accounts_per_week=1 enforces full 336h (blocked at 200h and 335.9h, allowed at 336.0h)
        lp1 = self.dir / "led_336.json"
        bgm_kit.pick_track(single_comm_cat, lp1, {"account_id": "ACC_A", "usage_context": "organic_direct_mix", "reserve": True, "commit": True}, now=self.now)
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(single_comm_cat, lp1, {"account_id": "ACC_B", "usage_context": "organic_direct_mix"}, now=self.now + dt.timedelta(hours=200))
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(single_comm_cat, lp1, {"account_id": "ACC_B", "usage_context": "organic_direct_mix"}, now=self.now + dt.timedelta(hours=335.9))
        r_336 = bgm_kit.pick_track(single_comm_cat, lp1, {"account_id": "ACC_B", "usage_context": "organic_direct_mix"}, now=self.now + dt.timedelta(hours=336.0))
        self.assertEqual(r_336["reservation"]["effective_cooldown_hours"], 336.0)
        self.assertEqual(r_336["reservation"]["decision_reason"], "DEFAULT_336H_COOLDOWN_CLEAR")

        # 2. Explicit max_organic_accounts_per_week=3 on organic_direct_mix + commercial_cleared (dedups committed reservation_id, excludes released, respects 168h)
        lp3 = self.dir / "led_w3.json"
        r_a = bgm_kit.pick_track(single_comm_cat, lp3, {"account_id": "ACC_W1", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 3, "reserve": True, "commit": True}, now=self.now)
        self.assertEqual(r_a["reservation"]["weekly_slots_used"], 1)
        r_b = bgm_kit.pick_track(single_comm_cat, lp3, {"account_id": "ACC_W2", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 3, "reserve": True, "request_id": "rw2"}, now=self.now + dt.timedelta(hours=1))
        self.assertEqual(r_b["reservation"]["weekly_slots_used"], 2)
        r_c = bgm_kit.pick_track(single_comm_cat, lp3, {"account_id": "ACC_W3", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 3, "reserve": True}, now=self.now + dt.timedelta(hours=2))
        self.assertEqual(r_c["reservation"]["weekly_slots_used"], 3)
        # 4th account blocked within 168h
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(single_comm_cat, lp3, {"account_id": "ACC_W4", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 3}, now=self.now + dt.timedelta(hours=167.9))
        # Released record excluded -> frees a slot!
        bgm_kit.transition_reservation(lp3, request_id="rw2", target_status="released", now=self.now + dt.timedelta(hours=3))
        r_d = bgm_kit.pick_track(single_comm_cat, lp3, {"account_id": "ACC_W4", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 3, "reserve": True}, now=self.now + dt.timedelta(hours=4))
        self.assertEqual(r_d["reservation"]["weekly_slots_used"], 3)
        # At exact 168.0h after ACC_W1, ACC_W1 drops out of 168h window -> ACC_W5 succeeds
        r_e = bgm_kit.pick_track(single_comm_cat, lp3, {"account_id": "ACC_W5", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 3}, now=self.now + dt.timedelta(hours=168.0))
        self.assertEqual(r_e["reservation"]["decision_reason"], "WEEKLY_ORGANIC_SLOT_ALLOCATED")

        # 3. Never relax for spark_ads, paid_ads, commercial_organic, or organic_trending, or future/bad timestamp
        for strict_usage in ("spark_ads", "paid_ads", "commercial_organic"):
            with self.assertRaises(bgm_kit.BgmKitError):
                bgm_kit.pick_track(single_comm_cat, lp1, {"account_id": "ACC_STRICT", "usage_context": strict_usage, "max_organic_accounts_per_week": 3}, now=self.now + dt.timedelta(hours=10))
        trend_cat = self.dir / "single_trend.json"
        bgm_kit.write_json_atomic(trend_cat, {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [trend_tr]})
        lp_tr = self.dir / "led_tr.json"
        bgm_kit.pick_track(trend_cat, lp_tr, {"account_id": "ACC_T1", "usage_context": "organic_direct_mix", "clean_mix_path": "c.wav", "max_organic_accounts_per_week": 3, "reserve": True}, now=self.now)
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(trend_cat, lp_tr, {"account_id": "ACC_T2", "usage_context": "organic_direct_mix", "clean_mix_path": "c.wav", "max_organic_accounts_per_week": 3}, now=self.now + dt.timedelta(hours=10))
        # Future timestamp in ledger NEVER relaxed
        lp_fut = self.dir / "led_fut.json"
        bgm_kit.pick_track(single_comm_cat, lp_fut, {"account_id": "ACC_FUT1", "usage_context": "organic_direct_mix", "reserve": True}, now=self.now + dt.timedelta(hours=5))
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(single_comm_cat, lp_fut, {"account_id": "ACC_FUT2", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 3}, now=self.now)

        # 4. Pair proof: mutual TK+IG, pending intent -> commit requires matching video_sha256, non-transitive, same-account wins
        lp_pair = self.dir / "led_pair.json"
        vsha_ok = "1" * 64
        vsha_bad = "2" * 64
        # Same canonical account rejected (#007 vs 007)
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_same:
            bgm_kit.pick_track(
                single_comm_cat,
                lp_pair,
                {
                    "account_id": "#007",
                    "usage_context": "organic_direct_mix",
                    "pair_proof": {
                        "paired_account_id": "007",
                        "account_platform": "tiktok",
                        "paired_account_platform": "instagram",
                        "account_confirmed": True,
                        "paired_account_confirmed": True,
                        "video_sha256": vsha_ok,
                    },
                },
                now=self.now,
            )
        self.assertEqual(ctx_same.exception.code, "INVALID_PAIR_PROOF")

        # TK reserves pre-render intent (video_sha256=None)
        pp_tk = {
            "paired_account_id": "ACC_IG1",
            "account_platform": "tiktok",
            "paired_account_platform": "instagram",
            "account_confirmed": True,
            "paired_account_confirmed": True,
            "video_sha256": None,
        }
        pp_ig = {
            "paired_account_id": "ACC_TK1",
            "account_platform": "instagram",
            "paired_account_platform": "tiktok",
            "account_confirmed": True,
            "paired_account_confirmed": True,
            "video_sha256": None,
        }
        r_tk = bgm_kit.pick_track(single_comm_cat, lp_pair, {"account_id": "ACC_TK1", "usage_context": "organic_direct_mix", "pair_proof": pp_tk, "reserve": True, "request_id": "req_tk1"}, now=self.now)
        self.assertEqual(r_tk["reservation"]["pair_proof_status"], "pending_video_hash")
        # IG reserves with pending intent -> allowed as pair exemption
        r_ig = bgm_kit.pick_track(single_comm_cat, lp_pair, {"account_id": "ACC_IG1", "usage_context": "organic_direct_mix", "pair_proof": pp_ig, "reserve": True, "request_id": "req_ig1"}, now=self.now + dt.timedelta(hours=1))
        self.assertTrue(r_ig["reservation"]["pair_exemption_applied"])
        self.assertEqual(r_ig["reservation"]["pair_proof_status"], "pending_video_hash")
        # Transition IG to committed WITHOUT video_sha256 -> blocked!
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_unv:
            bgm_kit.transition_reservation(
                lp_pair,
                request_id="req_ig1",
                target_status="committed",
                now=self.now + dt.timedelta(hours=2),
                catalog_path=single_comm_cat,
            )
        self.assertEqual(ctx_unv.exception.code, "PAIR_PROOF_UNVERIFIED")
        # Commit TK with vsha_ok; IG with mismatched vsha_bad fails; IG with matching vsha_ok succeeds
        bgm_kit.transition_reservation(
            lp_pair,
            request_id="req_tk1",
            target_status="committed",
            now=self.now + dt.timedelta(hours=2),
            catalog_path=single_comm_cat,
            video_sha256=vsha_ok,
        )
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_mm:
            bgm_kit.transition_reservation(
                lp_pair,
                request_id="req_ig1",
                target_status="committed",
                now=self.now + dt.timedelta(hours=2),
                catalog_path=single_comm_cat,
                video_sha256=vsha_bad,
            )
        self.assertEqual(ctx_mm.exception.code, "PAIR_PROOF_HASH_MISMATCH")
        c_ig = bgm_kit.transition_reservation(
            lp_pair,
            request_id="req_ig1",
            target_status="committed",
            now=self.now + dt.timedelta(hours=2),
            catalog_path=single_comm_cat,
            video_sha256=vsha_ok,
        )
        self.assertEqual(c_ig["reservation"]["pair_proof_status"], "verified")

        # Non-transitivity: third account ACC_TK2 cannot piggyback onto ACC_IG1
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(
                single_comm_cat,
                lp_pair,
                {
                    "account_id": "ACC_TK2",
                    "usage_context": "organic_direct_mix",
                    "pair_proof": {
                        "paired_account_id": "ACC_IG1",
                        "account_platform": "tiktok",
                        "paired_account_platform": "instagram",
                        "account_confirmed": True,
                        "paired_account_confirmed": True,
                        "video_sha256": vsha_ok,
                    },
                },
                now=self.now + dt.timedelta(hours=3),
            )

        # Old ledger without pair_proof falls back to strict cooldown
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(
                single_comm_cat,
                lp1,
                {
                    "account_id": "ACC_OLD_PAIR",
                    "usage_context": "organic_direct_mix",
                    "pair_proof": {
                        "paired_account_id": "ACC_A",
                        "account_platform": "instagram",
                        "paired_account_platform": "tiktok",
                        "account_confirmed": True,
                        "paired_account_confirmed": True,
                        "video_sha256": vsha_ok,
                    },
                },
                now=self.now + dt.timedelta(hours=5),
            )

        # dry_run simulates intra-batch reservations AND intra-batch idempotent replay cleanly
        dry_led = self.dir / "dry_replay.json"
        batch_reqs = [
            {"account_id": "ACC_D1", "usage_context": "organic_direct_mix", "request_id": "dr_1"},
            {"account_id": "ACC_D1", "usage_context": "organic_direct_mix", "request_id": "dr_1"},
        ]
        dry_res = bgm_kit.allocate_batch(single_comm_cat, dry_led, batch_reqs, now=self.now, dry_run=True)
        self.assertTrue(dry_res["dry_run"])
        self.assertEqual(dry_res["planned_count"], 2)
        self.assertEqual(dry_res["planned_replayed_count"], 1)
        self.assertEqual(dry_res["planned_reservations"][0]["reservation_id"], dry_res["planned_reservations"][1]["reservation_id"])
        self.assertFalse(dry_led.exists())

    def test_s1_staged_true_peak_thresholds_and_unrounded_comparison(self) -> None:
        # Build realistic dynamic stereo WAV (LUFS in [-16, -14]) scaled precisely by measured 4x true peak
        sr = 44100
        left, right = _make_dynamic_stereo_bed(dur=1.5, sr=sr)
        base_tp = bgm_kit._compute_true_peak_4x([left, right])

        scale_mid = (10.0 ** (-2.5 / 20.0)) / base_tp
        p_mid = self.dir / "tp_mid.wav"
        _write_wav_f32(p_mid, [[x * scale_mid for x in left], [x * scale_mid for x in right]], sr)

        r_raw = bgm_kit.analyze_audio_mix(p_mid, role="bgm_instrumental", stage="raw")
        self.assertTrue(r_raw["ok"])
        r_fm = bgm_kit.analyze_audio_mix(p_mid, role="bgm_instrumental", stage="final_mix")
        self.assertFalse(r_fm["ok"])
        self.assertEqual(r_fm["true_peak_ceiling_dbtp"], -3.5)
        self.assertTrue(any("TRUE_PEAK_EXCEEDS_LIMIT" in b for b in r_fm["blockers"]))
        self.assertFalse(any("LUFS_HARD_FAIL" in b for b in r_fm["blockers"]))
        r_aac = bgm_kit.analyze_audio_mix(p_mid, role="bgm_instrumental", stage="post_aac")
        self.assertTrue(r_aac["ok"], f"Expected -2.5 dBTP to pass post_aac <= -2.0: {r_aac}")
        self.assertEqual(r_aac["true_peak_ceiling_dbtp"], -2.0)

        # Scaled strictly <= -4.0 dBTP -> passes final_mix
        scale_low = (10.0 ** (-4.0 / 20.0)) / base_tp
        p_low = self.dir / "tp_low.wav"
        _write_wav_f32(p_low, [[x * scale_low for x in left], [x * scale_low for x in right]], sr)
        r_fm_ok = bgm_kit.analyze_audio_mix(p_low, role="bgm_instrumental", stage="final_mix")
        self.assertTrue(r_fm_ok["ok"], f"Expected -4.0 dBTP to pass final_mix <= -3.5: {r_fm_ok}")

        # Deterministic unconditional unrounded boundary: -3.496 dBTP rounds to -3.50 but MUST FAIL final_mix!
        scale_edge = (10.0 ** (-3.496 / 20.0)) / base_tp
        p_edge = self.dir / "tp_edge.wav"
        _write_wav_f32(p_edge, [[x * scale_edge for x in left], [x * scale_edge for x in right]], sr)
        r_edge = bgm_kit.analyze_audio_mix(p_edge, role="bgm_instrumental", stage="final_mix")
        self.assertEqual(r_edge["true_peak_dbtp"], -3.5)
        self.assertGreater(r_edge["true_peak_dbtp_raw"], -3.5)
        self.assertFalse(r_edge["ok"])
        self.assertTrue(any("TRUE_PEAK_EXCEEDS_LIMIT" in b for b in r_edge["blockers"]))

    def test_s03_ledger_integrity_and_scaffold_lock(self) -> None:
        # 1. Existing file containing JSON null / non-object MUST raise INVALID_LEDGER and never overwrite file
        for idx, raw_payload in enumerate(("null\n", "[]\n", "123\n", '"text"\n', "true\n")):
            lp = self.dir / f"non_obj_{idx}.json"
            lp.write_text(raw_payload, encoding="utf-8")
            with self.assertRaises(bgm_kit.BgmKitError) as ctx_p:
                bgm_kit.pick_track(
                    self.cat_path,
                    lp,
                    {"account_id": "ACC_NULL", "usage_context": "commercial_organic", "reserve": True},
                    now=self.now,
                )
            self.assertEqual(ctx_p.exception.code, "INVALID_LEDGER")
            self.assertEqual(lp.read_text(encoding="utf-8"), raw_payload)
            with self.assertRaises(bgm_kit.BgmKitError) as ctx_b:
                bgm_kit.allocate_batch(
                    self.cat_path,
                    lp,
                    [{"account_id": "ACC_NULL", "usage_context": "commercial_organic"}],
                    now=self.now,
                )
            self.assertEqual(ctx_b.exception.code, "INVALID_LEDGER")
            self.assertEqual(lp.read_text(encoding="utf-8"), raw_payload)

        # 2. Missing/empty reservation_id MUST NOT match "" == "" or None == None and clobber unrelated history
        no_rid_lp = self.dir / "no_rid_ledger.json"
        bgm_kit.write_json_atomic(
            no_rid_lp,
            {
                "schema_version": "1.0.0",
                "cross_account_cooldown_hours": 336,
                "history_records": [
                    {
                        "reservation_id": None,
                        "account_id": "ACC_HIST_NONE",
                        "track_id": "bgm_demo_comm_02",
                        "status": "published",
                        "created_at": "2026-10-01T00:00:00Z",
                    },
                    {
                        "reservation_id": "",
                        "account_id": "ACC_HIST_EMPTY",
                        "track_id": "bgm_demo_trend_01",
                        "status": "published",
                        "created_at": "2026-10-02T00:00:00Z",
                    },
                ],
                "reservations": [
                    {
                        "reservation_id": "",
                        "request_id": "req_legacy_no_rid",
                        "account_id": "ACC_RES_NO_RID",
                        "track_id": "bgm_demo_comm_01",
                        "sha256": "b" * 64,
                        "status": "reserved",
                        "usage_context": "commercial_organic",
                        "license_class": "commercial_cleared",
                        "created_at": self.now_iso,
                        "updated_at": self.now_iso,
                    }
                ],
            },
        )
        bgm_kit.transition_reservation(
            no_rid_lp,
            request_id="req_legacy_no_rid",
            target_status="committed",
            now=self.now,
            catalog_path=self.cat_path,
        )
        bgm_kit.transition_reservation(
            no_rid_lp,
            request_id="req_legacy_no_rid",
            target_status="released",
            now=self.now,
        )
        after_no_rid = bgm_kit.load_json_strict(no_rid_lp.read_text(encoding="utf-8"))
        self.assertEqual(after_no_rid["history_records"][0]["account_id"], "ACC_HIST_NONE")
        self.assertEqual(after_no_rid["history_records"][0]["status"], "published")
        self.assertEqual(after_no_rid["history_records"][1]["account_id"], "ACC_HIST_EMPTY")
        self.assertEqual(after_no_rid["history_records"][1]["status"], "published")

        # 3. Contradictory statuses for same reservation_id (published vs released) MUST reject with INVALID_LEDGER
        contra_lp = self.dir / "contra_ledger.json"
        bgm_kit.write_json_atomic(
            contra_lp,
            {
                "schema_version": "1.0.0",
                "cross_account_cooldown_hours": 336,
                "history_records": [
                    {
                        "reservation_id": "res_split_1",
                        "account_id": "ACC_SPLIT",
                        "track_id": "bgm_demo_comm_01",
                        "sha256": "b" * 64,
                        "status": "published",
                        "created_at": self.now_iso,
                    }
                ],
                "reservations": [
                    {
                        "reservation_id": "res_split_1",
                        "account_id": "ACC_SPLIT",
                        "track_id": "bgm_demo_comm_01",
                        "sha256": "b" * 64,
                        "status": "released",
                        "created_at": self.now_iso,
                    }
                ],
            },
        )
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_contra:
            bgm_kit.pick_track(
                self.cat_path,
                contra_lp,
                {"account_id": "ACC_OTHER", "usage_context": "commercial_organic"},
                now=self.now,
            )
        self.assertEqual(ctx_contra.exception.code, "INVALID_LEDGER")

        # 4. Dirty duplicate request_id in ledger MUST be rejected on replay and transition
        dup_req_lp = self.dir / "dup_req_ledger.json"
        bgm_kit.write_json_atomic(
            dup_req_lp,
            {
                "schema_version": "1.0.0",
                "cross_account_cooldown_hours": 336,
                "history_records": [],
                "reservations": [
                    {
                        "reservation_id": "res_d1",
                        "request_id": "req_dup_x",
                        "account_id": "ACC_D1",
                        "track_id": "bgm_demo_comm_01",
                        "status": "reserved",
                        "usage_context": "commercial_organic",
                        "created_at": self.now_iso,
                    },
                    {
                        "reservation_id": "res_d2",
                        "request_id": "req_dup_x",
                        "account_id": "ACC_D2",
                        "track_id": "bgm_demo_comm_02",
                        "status": "reserved",
                        "usage_context": "commercial_organic",
                        "created_at": self.now_iso,
                    },
                ],
            },
        )
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_dr1:
            bgm_kit.pick_track(
                self.cat_path,
                dup_req_lp,
                {"account_id": "ACC_D1", "usage_context": "commercial_organic", "request_id": "req_dup_x"},
                now=self.now,
            )
        self.assertEqual(ctx_dr1.exception.code, "INVALID_LEDGER")
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_dr2:
            bgm_kit.transition_reservation(dup_req_lp, request_id="req_dup_x", target_status="released", now=self.now)
        self.assertEqual(ctx_dr2.exception.code, "INVALID_LEDGER")

        # 5. scaffold_files acquires same exclusive_file_lock as real ledger writers
        sc_dir = self.dir / "sc_race"
        sc_dir.mkdir()
        sc_ledger = sc_dir / "bgm_ledger.json"
        with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
            with bgm_kit.exclusive_file_lock(sc_ledger):
                fut = pool.submit(bgm_kit.scaffold_files, sc_dir, "ledger")
                self.assertFalse(fut.done())
                # Write a real reservation while holding the lock
                bgm_kit.write_json_atomic(
                    sc_ledger,
                    {
                        "schema_version": "1.0.0",
                        "cross_account_cooldown_hours": 336,
                        "history_records": [],
                        "reservations": [
                            {
                                "reservation_id": "res_live_1",
                                "account_id": "ACC_LIVE",
                                "track_id": "bgm_demo_comm_01",
                                "status": "reserved",
                                "created_at": self.now_iso,
                            }
                        ],
                    },
                )
            sc_res = fut.result(timeout=5.0)
        self.assertEqual(sc_res["written"], [])
        final_sc = bgm_kit.load_json_strict(sc_ledger.read_text(encoding="utf-8"))
        self.assertEqual(len(final_sc["reservations"]), 1)
        self.assertEqual(final_sc["reservations"][0]["reservation_id"], "res_live_1")

    def test_s04_s05_transition_auth_window_pair_and_types(self) -> None:
        # 1. transition to committed/published requires live catalog; released works without catalog
        cat_obj = _sample_catalog(self.now_iso)
        cp = self.dir / "tr_cat.json"
        lp = self.dir / "tr_led.json"
        bgm_kit.write_json_atomic(cp, cat_obj)
        r1 = bgm_kit.pick_track(
            cp,
            lp,
            {"account_id": "ACC_TR", "usage_context": "spark_ads", "track_id": "bgm_demo_comm_01", "reserve": True, "request_id": "req_tr1"},
            now=self.now,
        )
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_nc1:
            bgm_kit.transition_reservation(lp, request_id="req_tr1", target_status="committed", now=self.now)
        self.assertEqual(ctx_nc1.exception.code, "CATALOG_REQUIRED")
        bgm_kit.transition_reservation(lp, request_id="req_tr1", target_status="committed", now=self.now, catalog_path=cp)
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_nc2:
            bgm_kit.transition_reservation(lp, request_id="req_tr1", target_status="published", now=self.now)
        self.assertEqual(ctx_nc2.exception.code, "CATALOG_REQUIRED")
        pub = bgm_kit.transition_reservation(lp, request_id="req_tr1", target_status="published", now=self.now, catalog_path=cp)
        self.assertEqual(pub["reservation"]["status"], "published")
        # Released succeeds without catalog
        r2 = bgm_kit.pick_track(
            cp,
            lp,
            {"account_id": "ACC_TR2", "usage_context": "commercial_organic", "track_id": "bgm_demo_comm_02", "reserve": True, "request_id": "req_tr2"},
            now=self.now,
        )
        rel = bgm_kit.transition_reservation(lp, reservation_id=r2["reservation"]["reservation_id"], target_status="released", now=self.now)
        self.assertEqual(rel["reservation"]["status"], "released")

        # 2. Same reuse_family_id sibling MUST NOT substitute for revoked/removed/rehashed track on auth re-check
        tr_a = dict(cat_obj["tracks"][1])
        tr_a.update({"track_id": "bgm_fam_a", "sha256": "a1" * 32, "reuse_family_id": "fam_shared_x"})
        tr_b = dict(cat_obj["tracks"][2])
        tr_b.update({"track_id": "bgm_fam_b", "sha256": "b2" * 32, "reuse_family_id": "fam_shared_x"})
        fam_cp = self.dir / "fam_cat.json"
        fam_lp = self.dir / "fam_led.json"
        bgm_kit.write_json_atomic(fam_cp, {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [tr_a, tr_b]})
        bgm_kit.pick_track(
            fam_cp,
            fam_lp,
            {"account_id": "ACC_FA", "usage_context": "spark_ads", "track_id": "bgm_fam_a", "reserve": True, "request_id": "req_fa"},
            now=self.now,
        )
        # Collision anti-repeat still blocks sibling tr_b via fam_shared_x
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_col:
            bgm_kit.pick_track(
                fam_cp,
                fam_lp,
                {"account_id": "ACC_FB", "usage_context": "spark_ads", "track_id": "bgm_fam_b"},
                now=self.now,
            )
        self.assertEqual(ctx_col.exception.code, "NO_ELIGIBLE_TRACK")
        # Put active tr_b FIRST and revoke tr_a -> MUST fail, NOT match tr_b!
        tr_a_rev = {**tr_a, "spark_ads_eligible": False}
        bgm_kit.write_json_atomic(fam_cp, {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [tr_b, tr_a_rev]})
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_fs1:
            bgm_kit.transition_reservation(fam_lp, request_id="req_fa", target_status="committed", now=self.now, catalog_path=fam_cp)
        self.assertEqual(ctx_fs1.exception.code, "RESERVATION_ELIGIBILITY_REVOKED")
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_fs2:
            bgm_kit.pick_track(
                fam_cp,
                fam_lp,
                {"account_id": "ACC_FA", "usage_context": "spark_ads", "request_id": "req_fa"},
                now=self.now,
            )
        self.assertEqual(ctx_fs2.exception.code, "RESERVATION_ELIGIBILITY_REVOKED")
        # Remove tr_a leaving only tr_b (same reuse_family_id) -> RESERVATION_TRACK_NOT_FOUND
        bgm_kit.write_json_atomic(fam_cp, {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [tr_b]})
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_fs3:
            bgm_kit.transition_reservation(fam_lp, request_id="req_fa", target_status="committed", now=self.now, catalog_path=fam_cp)
        self.assertEqual(ctx_fs3.exception.code, "RESERVATION_TRACK_NOT_FOUND")
        # Same track_id but swapped audio sha256 -> RESERVATION_ELIGIBILITY_REVOKED
        tr_a_rehash = {**tr_a, "sha256": "99" * 32}
        bgm_kit.write_json_atomic(fam_cp, {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [tr_a_rehash]})
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_fs4:
            bgm_kit.transition_reservation(fam_lp, request_id="req_fa", target_status="committed", now=self.now, catalog_path=fam_cp)
        self.assertEqual(ctx_fs4.exception.code, "RESERVATION_ELIGIBILITY_REVOKED")

        # 3. Stale reservation transition MUST re-verify current weekly window occupancy (cannot overflow max_weekly=2)
        single_cp = self.dir / "stale_cat.json"
        stale_lp = self.dir / "stale_led.json"
        bgm_kit.write_json_atomic(single_cp, {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [cat_obj["tracks"][1]]})
        bgm_kit.pick_track(
            single_cp,
            stale_lp,
            {"account_id": "ACC_ST_A", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 2, "reserve": True, "request_id": "req_st_a"},
            now=self.now,
        )
        bgm_kit.pick_track(
            single_cp,
            stale_lp,
            {"account_id": "ACC_ST_B", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 2, "reserve": True},
            now=self.now + dt.timedelta(hours=170),
        )
        bgm_kit.pick_track(
            single_cp,
            stale_lp,
            {"account_id": "ACC_ST_C", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 2, "reserve": True},
            now=self.now + dt.timedelta(hours=171),
        )
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_st:
            bgm_kit.transition_reservation(
                stale_lp,
                request_id="req_st_a",
                target_status="committed",
                now=self.now + dt.timedelta(hours=172),
                catalog_path=single_cp,
            )
        self.assertEqual(ctx_st.exception.code, "CROSS_ACCOUNT_COOLDOWN")

        # 4. Reciprocal partner usage check, unverified intent slot accounting, and strict paired_reservation_id binding
        vsha = "3" * 64
        # 4a. Partner is spark_ads -> organic_direct_mix CANNOT claim pair exemption against spark_ads partner
        sp_lp = self.dir / "spark_pair_led.json"
        bgm_kit.pick_track(
            single_cp,
            sp_lp,
            {
                "account_id": "ACC_SP_TK",
                "usage_context": "spark_ads",
                "pair_proof": {
                    "paired_account_id": "ACC_SP_IG",
                    "account_platform": "tiktok",
                    "paired_account_platform": "instagram",
                    "account_confirmed": True,
                    "paired_account_confirmed": True,
                    "video_sha256": vsha,
                },
                "reserve": True,
            },
            now=self.now,
        )
        with self.assertRaises(bgm_kit.BgmKitError):
            bgm_kit.pick_track(
                single_cp,
                sp_lp,
                {
                    "account_id": "ACC_SP_IG",
                    "usage_context": "organic_direct_mix",
                    "max_organic_accounts_per_week": 2,
                    "pair_proof": {
                        "paired_account_id": "ACC_SP_TK",
                        "account_platform": "instagram",
                        "paired_account_platform": "tiktok",
                        "account_confirmed": True,
                        "paired_account_confirmed": True,
                        "video_sha256": vsha,
                    },
                    "reserve": True,
                },
                now=self.now + dt.timedelta(hours=1),
            )

        # 4b. Unverified pair intent (video_sha256=None) MUST NOT waive weekly slot count before commit
        unv_lp = self.dir / "unv_slot_led.json"
        pp_tk = {
            "paired_account_id": "ACC_U_IG",
            "account_platform": "tiktok",
            "paired_account_platform": "instagram",
            "account_confirmed": True,
            "paired_account_confirmed": True,
            "video_sha256": None,
        }
        pp_ig = {
            "paired_account_id": "ACC_U_TK",
            "account_platform": "instagram",
            "paired_account_platform": "tiktok",
            "account_confirmed": True,
            "paired_account_confirmed": True,
            "video_sha256": None,
        }
        bgm_kit.pick_track(
            single_cp,
            unv_lp,
            {"account_id": "ACC_U_TK", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 2, "pair_proof": pp_tk, "reserve": True, "request_id": "ru_tk"},
            now=self.now,
        )
        bgm_kit.pick_track(
            single_cp,
            unv_lp,
            {"account_id": "ACC_U_IG", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 2, "pair_proof": pp_ig, "reserve": True, "request_id": "ru_ig"},
            now=self.now + dt.timedelta(hours=1),
        )
        # Third account blocked while TK+IG lack verified video_sha256 (occupies 2/2 slots)
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_u3:
            bgm_kit.pick_track(
                single_cp,
                unv_lp,
                {"account_id": "ACC_U_THIRD", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 2, "reserve": True},
                now=self.now + dt.timedelta(hours=2),
            )
        self.assertEqual(ctx_u3.exception.code, "NO_ELIGIBLE_TRACK")
        # Once TK & IG verify matching video_sha256, pair collapses to 1 slot and 3rd account succeeds!
        bgm_kit.transition_reservation(unv_lp, request_id="ru_tk", target_status="committed", now=self.now + dt.timedelta(hours=2), catalog_path=single_cp, video_sha256=vsha)
        bgm_kit.transition_reservation(unv_lp, request_id="ru_ig", target_status="committed", now=self.now + dt.timedelta(hours=2), catalog_path=single_cp, video_sha256=vsha)
        r_third = bgm_kit.pick_track(
            single_cp,
            unv_lp,
            {"account_id": "ACC_U_THIRD", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 2, "reserve": True},
            now=self.now + dt.timedelta(hours=3),
        )
        self.assertEqual(r_third["reservation"]["weekly_slots_used"], 2)

        # 4c. Commit strictly binds original paired_reservation_id (cannot rebind after partner released & re-reserved)
        rebind_lp = self.dir / "rebind_led.json"
        bgm_kit.pick_track(
            single_cp,
            rebind_lp,
            {"account_id": "ACC_U_TK", "usage_context": "organic_direct_mix", "pair_proof": pp_tk, "reserve": True, "request_id": "rb_tk1"},
            now=self.now,
        )
        bgm_kit.pick_track(
            single_cp,
            rebind_lp,
            {"account_id": "ACC_U_IG", "usage_context": "organic_direct_mix", "pair_proof": pp_ig, "reserve": True, "request_id": "rb_ig1"},
            now=self.now + dt.timedelta(hours=1),
        )
        bgm_kit.transition_reservation(rebind_lp, request_id="rb_tk1", target_status="released", now=self.now + dt.timedelta(hours=2))
        bgm_kit.pick_track(
            single_cp,
            rebind_lp,
            {
                "account_id": "ACC_U_TK",
                "usage_context": "organic_direct_mix",
                "pair_proof": {**pp_tk, "video_sha256": vsha},
                "reserve": True,
                "request_id": "rb_tk2",
            },
            now=self.now + dt.timedelta(hours=3),
        )
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_rb:
            bgm_kit.transition_reservation(
                rebind_lp,
                request_id="rb_ig1",
                target_status="committed",
                now=self.now + dt.timedelta(hours=4),
                catalog_path=single_cp,
                video_sha256=vsha,
            )
        self.assertEqual(ctx_rb.exception.code, "PAIR_PROOF_UNVERIFIED")

        # 5. Account canonicalization idempotence
        for raw_acct, exp in (("##007", "007"), ("### 7", "007"), ("##acc a", "ACC_A"), ("#007", "007")):
            c1 = bgm_kit.canonicalize_account_id(raw_acct)
            self.assertEqual(c1, exp)
            self.assertEqual(bgm_kit.canonicalize_account_id(c1), c1)
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_hash:
            bgm_kit.canonicalize_account_id("###")
        self.assertEqual(ctx_hash.exception.code, "INVALID_ACCOUNT_ID")

        # 6. Strict tier validation: string "1" or bool True MUST NOT bypass Tier 1 freshness
        str_tier_cat = _sample_catalog(self.now_iso)
        stale_t1 = {**str_tier_cat["tracks"][0], "tier": "1"}
        aud_st = bgm_kit.audit_catalog({"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [stale_t1]}, now=self.now + dt.timedelta(hours=200))
        self.assertFalse(aud_st["ok"])
        ok_f, _, err_f = bgm_kit._is_track_fresh(stale_t1, self.now + dt.timedelta(hours=200), 168.0)
        self.assertFalse(ok_f)
        self.assertEqual(err_f, "INVALID_TIER")
        st_cp = self.dir / "str_tier.json"
        bgm_kit.write_json_atomic(st_cp, {"schema_version": "1.0.0", "freshness_window_hours": 168, "tracks": [stale_t1]})
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_st_pick:
            bgm_kit.pick_track(st_cp, self.dir / "st_led.json", {"account_id": "ACC_ST", "usage_context": "organic_direct_mix", "clean_mix_path": "c.wav"}, now=self.now + dt.timedelta(hours=200))
        self.assertEqual(ctx_st_pick.exception.code, "NO_ELIGIBLE_TRACK")

        # 7. Replay ALWAYS checks cooldown changes even when max_weekly=2 or cooldown omitted
        rp_lp = self.dir / "rp_cd_led.json"
        bgm_kit.pick_track(
            single_cp,
            rp_lp,
            {"account_id": "ACC_RP1", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 2, "cross_account_cooldown_hours": 336, "reserve": True, "request_id": "req_rp_cd"},
            now=self.now,
        )
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_rp1:
            bgm_kit.pick_track(
                single_cp,
                rp_lp,
                {"account_id": "ACC_RP1", "usage_context": "organic_direct_mix", "max_organic_accounts_per_week": 2, "cross_account_cooldown_hours": 500, "request_id": "req_rp_cd"},
                now=self.now,
            )
        self.assertEqual(ctx_rp1.exception.code, "REQUEST_ID_CONFLICT")
        rp_lp2 = self.dir / "rp_cd_led2.json"
        bgm_kit.pick_track(
            single_cp,
            rp_lp2,
            {"account_id": "ACC_RP2", "usage_context": "commercial_organic", "cross_account_cooldown_hours": 500, "reserve": True, "request_id": "req_rp_cd2"},
            now=self.now,
        )
        with self.assertRaises(bgm_kit.BgmKitError) as ctx_rp2:
            bgm_kit.pick_track(
                single_cp,
                rp_lp2,
                {"account_id": "ACC_RP2", "usage_context": "commercial_organic", "request_id": "req_rp_cd2"},
                now=self.now,
            )
        self.assertEqual(ctx_rp2.exception.code, "REQUEST_ID_CONFLICT")

        # 8. Strict boolean parsing: string "false" MUST raise INVALID_REQUEST (never True!)
        for bool_field in ("reserve", "commit", "allow_loop", "include_holiday", "include_review_required", "has_vocals"):
            with self.assertRaises(bgm_kit.BgmKitError) as ctx_bf:
                bgm_kit.pick_track(
                    single_cp,
                    self.dir / f"bf_{bool_field}.json",
                    {"account_id": "ACC_BF", "usage_context": "commercial_organic", bool_field: "false"},
                    now=self.now,
                )
            self.assertEqual(ctx_bf.exception.code, "INVALID_REQUEST")

        # 9. allocate_batch reserve=False rejected identically in dry_run=True and dry_run=False
        for dry_flag in (True, False):
            with self.assertRaises(bgm_kit.BgmKitError) as ctx_drf:
                bgm_kit.allocate_batch(
                    single_cp,
                    self.dir / f"bat_dry_{dry_flag}.json",
                    [{"account_id": "ACC_B", "usage_context": "commercial_organic", "reserve": False}],
                    now=self.now,
                    dry_run=dry_flag,
                )
            self.assertEqual(ctx_drf.exception.code, "INVALID_BATCH_ITEM")
        self.assertFalse(hasattr(bgm_kit, "_build_exclusion_sets"))

    def test_s10_mix_check_nonfinite_ffmpeg_and_lufs_hard_fail(self) -> None:
        sr = 44100
        left, right = _make_dynamic_stereo_bed(dur=1.5, sr=sr)

        # 1. Non-finite float samples (NaN, +Inf, -Inf) MUST hard-fail with NON_FINITE_AUDIO_SAMPLES
        for label, bad_val in (("nan", float("nan")), ("pos_inf", float("inf")), ("neg_inf", float("-inf"))):
            l_bad = list(left[:8820])
            r_bad = list(right[:8820])
            l_bad[100] = bad_val
            p_nf = self.dir / f"nonfinite_{label}.wav"
            _write_wav_f32(p_nf, [l_bad, r_bad], sr)
            with self.assertRaises(bgm_kit.BgmKitError) as ctx_nf:
                bgm_kit.analyze_audio_mix(p_nf, role="bgm_instrumental", stage="final_mix")
            self.assertEqual(ctx_nf.exception.code, "NON_FINITE_AUDIO_SAMPLES")

        # 2. FFmpeg fallback preserves native sample rate & channels; rejects when ffprobe missing/invalid
        fake_mp3 = self.dir / "fake.mp3"
        fake_mp3.write_bytes(b"fake")
        pcm_payload = struct.pack("<8f", 0.1, -0.1, 0.2, -0.2, 0.15, -0.15, 0.05, -0.05)
        seen_cmds: list[list[str]] = []

        def _fake_run(cmd: list[str], **_kwargs: Any) -> Any:
            seen_cmds.append(list(cmd))
            if "ffprobe" in cmd[0]:
                return subprocess.CompletedProcess(cmd, 0, stdout='{"streams":[{"sample_rate":"48000","channels":2}]}', stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout=pcm_payload, stderr=b"")

        with mock.patch.object(bgm_kit.shutil, "which", side_effect=lambda name: f"/bin/{name}" if name in ("ffmpeg", "ffprobe") else None):
            with mock.patch.object(bgm_kit.subprocess, "run", side_effect=_fake_run):
                ch_out, sr_out, dec_out = bgm_kit._read_audio_ffmpeg(fake_mp3)
        self.assertEqual(sr_out, 48000)
        self.assertEqual(len(ch_out), 2)
        self.assertEqual(dec_out, "ffmpeg_pipe")
        ffmpeg_cmd = next(c for c in seen_cmds if "ffmpeg" in c[0])
        self.assertNotIn("-ar", ffmpeg_cmd)
        self.assertNotIn("-ac", ffmpeg_cmd)

        with mock.patch.object(bgm_kit.shutil, "which", side_effect=lambda name: "/bin/ffmpeg" if name == "ffmpeg" else None):
            with self.assertRaises(bgm_kit.BgmKitError) as ctx_noprobe:
                bgm_kit._read_audio_ffmpeg(fake_mp3)
        self.assertEqual(ctx_noprobe.exception.code, "DECODER_UNAVAILABLE")

        # 3. Unrounded LUFS thresholds: [-16, -14] pass, [-20, -16) warn, < -20.0 & > -12.0 hard-fail
        base_lufs, _, _ = bgm_kit._estimate_lufs_and_peak_raw([left, right], sr)

        def _write_scaled_lufs(fname: str, target_lufs: float) -> Path:
            gain = 10.0 ** ((target_lufs - base_lufs) / 20.0)
            p = self.dir / fname
            _write_wav_f32(p, [[x * gain for x in left], [x * gain for x in right]], sr)
            return p

        r_ok = bgm_kit.analyze_audio_mix(_write_scaled_lufs("lufs_15.wav", -15.0), role="bgm_instrumental", stage="final_mix")
        self.assertTrue(r_ok["ok"], f"Expected -15 LUFS pass: {r_ok}")
        self.assertEqual(r_ok["warnings"], [])

        r_warn = bgm_kit.analyze_audio_mix(_write_scaled_lufs("lufs_18.wav", -18.0), role="bgm_instrumental", stage="final_mix")
        self.assertTrue(r_warn["ok"], f"Expected -18 LUFS warn-only: {r_warn}")
        self.assertTrue(any("LUFS_OUT_OF_TARGET" in w for w in r_warn["warnings"]))

        # Unrounded -20.004 rounds to -20.00 but MUST hard-fail (< -20.0)
        r_low_fail = bgm_kit.analyze_audio_mix(_write_scaled_lufs("lufs_low_edge.wav", -20.004), role="bgm_instrumental", stage="final_mix")
        self.assertEqual(r_low_fail["lufs_estimate"], -20.0)
        self.assertLess(r_low_fail["lufs_estimate_raw"], -20.0)
        self.assertFalse(r_low_fail["ok"])
        self.assertTrue(any("LUFS_HARD_FAIL" in b for b in r_low_fail["blockers"]))

        # Unrounded -11.996 rounds to -12.00 but MUST hard-fail (> -12.0)
        r_hi_fail = bgm_kit.analyze_audio_mix(_write_scaled_lufs("lufs_hi_edge.wav", -11.996), role="bgm_instrumental", stage="post_aac")
        self.assertEqual(r_hi_fail["lufs_estimate"], -12.0)
        self.assertGreater(r_hi_fail["lufs_estimate_raw"], -12.0)
        self.assertFalse(r_hi_fail["ok"])
        self.assertTrue(any("LUFS_HARD_FAIL" in b for b in r_hi_fail["blockers"]))

        # Raw stage does NOT hard-fail on low LUFS
        r_raw_low = bgm_kit.analyze_audio_mix(_write_scaled_lufs("lufs_raw_26.wav", -26.0), role="bgm_instrumental", stage="raw")
        self.assertTrue(r_raw_low["ok"])


class TestRepoToolingAndDeterminism(unittest.TestCase):
    def test_zero_binaries_in_repo_code_dirs(self) -> None:
        forbidden_ext = {".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg", ".mp4", ".mov", ".png", ".jpg", ".jpeg", ".webp"}
        for sub in (SKILL_DIR, REPO_ROOT / "evals", REPO_ROOT / "tools"):
            if not sub.exists():
                continue
            for p in sub.rglob("*"):
                if p.is_file():
                    self.assertNotIn(p.suffix.lower(), forbidden_ext, f"Binary asset forbidden: {p}")

    def test_cli_env_and_scaffold(self) -> None:
        proc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "env"], capture_output=True, text=True, check=True)
        info = json.loads(proc.stdout)
        self.assertTrue(info["ok"])
        self.assertEqual(info["defaults"]["analysis_sample_rate"], 44100)
        self.assertEqual(info["defaults"]["freshness_window_hours"], 168.0)

        with tempfile.TemporaryDirectory() as td:
            sc = subprocess.run([sys.executable, "-B", "-X", "utf8", str(KIT_PATH), "scaffold", "--out-dir", td], capture_output=True, text=True, check=True)
            out = json.loads(sc.stdout)
            self.assertTrue(out["ok"])
            self.assertTrue((Path(td) / "bgm_catalog.json").exists())
            self.assertTrue((Path(td) / "bgm_ledger.json").exists())

    def test_validator_catches_process_leak_and_overlap(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            fake_root = Path(td)
            sd = fake_root / "skill" / "ai-video-production"
            (sd / "assets" / "templates").mkdir(parents=True)
            (sd / "scripts").mkdir(parents=True)
            shutil.copy2(KIT_PATH, sd / "scripts" / "bgm_kit.py")
            (fake_root / "evals").mkdir(parents=True)
            tok = "Ne" + "on"
            (sd / "SKILL.md").write_text(
                f"---\nname: ai-video-production\ndescription: Demo BGM tool. Do NOT use for images.\nmetadata:\n  version: 0.1.0-beta\n---\nReview note mentioning {tok}.\n",
                encoding="utf-8",
            )
            bgm_kit.write_json_atomic(sd / "assets" / "templates" / "bgm_catalog.template.json", _sample_catalog())
            bgm_kit.write_json_atomic(
                sd / "assets" / "templates" / "bgm_allocation.template.json",
                {"schema_version": "1.0.0", "cross_account_cooldown_hours": 336, "history_records": [], "reservations": []},
            )
            bgm_kit.write_json_atomic(fake_root / "evals" / "evals.json", {"evals": []})
            bgm_kit.write_json_atomic(fake_root / "evals" / "trigger_suite.json", [])
            errs, _ = validate_skill.validate_repo(fake_root)
            self.assertTrue(any("Forbidden internal review term" in e and "SKILL.md" in e for e in errs))
            self.assertFalse(any(tok in e for e in errs))
            self.assertTrue(any("evals.json" in e for e in errs))
            self.assertTrue(any("trigger_suite.json" in e for e in errs))

            brand_tok = "Cl" + "aude"
            brand_dot = "." + "cl" + "aude"
            vendor_tok = "Anthr" + "opic"
            for snippet in (
                f"Install for {brand_tok} Code.\n",
                f"使用{brand_tok}时请遵守规范。\n",
                f"Configure {brand_tok}_API key.\n",
                f"Powered by {vendor_tok}.\n",
            ):
                (sd / "SKILL.md").write_text(
                    "---\nname: ai-video-production\ndescription: Demo BGM tool. Do NOT use for images.\nmetadata:\n  version: 0.1.1-beta\n---\n"
                    + snippet
                    + ("超长配乐文档正文用于验证反文字墙单行字节限制" * 5)
                    + "\n",
                    encoding="utf-8",
                )
                errs_b, _ = validate_skill.validate_repo(fake_root)
                self.assertTrue(any("Forbidden agent brand reference" in e and "SKILL.md" in e for e in errs_b), f"Missing SKILL.md brand error for {snippet!r}: {errs_b}")
                self.assertFalse(any(brand_tok.lower() in e.lower() or vendor_tok.lower() in e.lower() for e in errs_b))
                self.assertTrue(any("260-byte wall-of-text limit" in e for e in errs_b), f"Missing >260B line error: {errs_b}")

            (sd / "SKILL.md").write_text(
                "---\nname: ai-video-production\ndescription: Demo BGM tool. Do NOT use for images.\nmetadata:\n  version: 0.1.1-beta\n---\nClean body.\n",
                encoding="utf-8",
            )
            (fake_root / "README.md").write_text(f"Copy to {brand_dot}/skills/demo\n", encoding="utf-8")
            (fake_root / "tools").mkdir(exist_ok=True)
            (fake_root / "tools" / "probe_tmp.py").write_text(f"# {brand_tok}_CLI\n", encoding="utf-8")
            errs_r, _ = validate_skill.validate_repo(fake_root)
            self.assertTrue(any("Forbidden agent brand reference" in e and "README.md" in e for e in errs_r), f"Missing README.md brand error: {errs_r}")
            self.assertTrue(any("Forbidden agent brand reference" in e and "probe_tmp.py" in e for e in errs_r), f"Missing tools/ brand error: {errs_r}")
            (fake_root / "tools" / "probe_tmp.py").unlink()

            (sd / "SKILL.md").write_text(
                "---\nname: ai-video-production\ndescription: Demo BGM tool. Do NOT use for images.\nmetadata:\n  version: 0.1.1-beta\n---\n"
                + "\n".join(f"Short line {i} checking token ceiling budget." for i in range(260))
                + "\n",
                encoding="utf-8",
            )
            (fake_root / "README.md").unlink()
            errs_t, _ = validate_skill.validate_repo(fake_root)
            self.assertTrue(any("token budget" in e for e in errs_t), f"Missing token budget error: {errs_t}")

            # Overlap check (both mid-sentence sliding window and root README.md, plus HTML/badge stripping & missing-dir errors)
            sib = fake_root / "sib"
            sib.mkdir()
            shared = "This is a deliberately repeated long sentence exceeding eighty normalized characters for overlap verification"
            (sib / "ref.md").write_text("Intro text. " + shared + " trailing text.", encoding="utf-8")
            (fake_root / "README.md").write_text("Prefix. " + shared + " suffix.", encoding="utf-8")
            hits = validate_skill.check_text_overlap(sd, [sib], min_chars=80)
            self.assertTrue(any("README.md" in h for h in hits), f"Expected sliding overlap hit in README.md, got {hits}")

            # README overlap produces warning (not error), body-to-body prose overlap blocks
            (sd / "SKILL.md").write_text(
                "---\nname: ai-video-production\ndescription: Demo BGM tool. Do NOT use for images.\nmetadata:\n  version: 0.1.1-beta\n---\nClean body.\n",
                encoding="utf-8",
            )
            errs_ov1, warns_ov1 = validate_skill.validate_repo(fake_root, check_overlap_dirs=[sib])
            self.assertFalse(any("Overlap" in e for e in errs_ov1))
            self.assertTrue(any("Overlap" in w for w in warns_ov1))

            # Empty check_overlap_dirs and non-existent target dir explicitly error
            errs_empty, _ = validate_skill.validate_repo(fake_root, check_overlap_dirs=[])
            self.assertTrue(any("--check-overlap" in e for e in errs_empty))
            errs_missing, _ = validate_skill.validate_repo(fake_root, check_overlap_dirs=[fake_root / "does_not_exist"])
            self.assertTrue(any("does not exist" in e for e in errs_missing))

            # Template cooldown < 336h rejected; JSON unicode-escaped key+value deep scan catches leaks
            bgm_kit.write_json_atomic(
                sd / "assets" / "templates" / "bgm_allocation.template.json",
                {"schema_version": "1.0.0", "cross_account_cooldown_hours": 168, "history_records": [], "reservations": []},
            )
            (sd / "assets" / "templates" / "escaped_leak.json").write_text(
                '{"\\u004e\\u0065\\u006f\\u006e_key": "SYNTH_PRIVATE_TOKEN_X"}\n',
                encoding="utf-8",
            )
            (fake_root / ".local-blocklist.txt").write_text("SYNTH_PRIVATE_TOKEN_X\n", encoding="utf-8")
            errs_deep, _ = validate_skill.validate_repo(fake_root)
            self.assertTrue(any("cross_account_cooldown_hours must be >= 336" in e for e in errs_deep))
            self.assertTrue(any("Forbidden internal review term" in e and "escaped_leak.json" in e for e in errs_deep))
            self.assertTrue(any("Blocked private term" in e and "escaped_leak.json" in e for e in errs_deep))

    def test_s14_s20_validator_hardening(self) -> None:
        self.assertFalse(hasattr(validate_skill, "ALLOWED_TRIGGER_ROUTES"))

        # 1. parse_simple_frontmatter paired-quote stripping
        fm = validate_skill.parse_simple_frontmatter(
            '---\nname: "ai-bgm-production"\ndescription: \'"quoted inner"\'\nmetadata:\n  version: "0.1.1-beta"\n  unpaired: "leading_only\n---\nBody\n'
        )
        self.assertEqual(fm["name"], "ai-bgm-production")
        self.assertEqual(fm["description"], '"quoted inner"')
        self.assertEqual(fm["metadata"]["version"], "0.1.1-beta")
        self.assertEqual(fm["metadata"]["unpaired"], '"leading_only')

        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            sd = root / "skill" / "ai-video-production"
            (sd / "assets" / "templates").mkdir(parents=True)
            (root / "evals").mkdir(parents=True)
            (sd / "SKILL.md").write_text(
                "---\nname: ai-video-production\ndescription: Demo BGM tool. Do NOT use for images.\nmetadata:\n  version: 0.1.1-beta\n---\nClean body.\n",
                encoding="utf-8",
            )
            bgm_kit.write_json_atomic(sd / "assets" / "templates" / "bgm_catalog.template.json", _sample_catalog())
            bgm_kit.write_json_atomic(
                sd / "assets" / "templates" / "bgm_allocation.template.json",
                {"schema_version": "1.0.0", "cross_account_cooldown_hours": 336, "history_records": [], "reservations": []},
            )
            bgm_kit.write_json_atomic(root / "evals" / "evals.json", json.loads((REPO_ROOT / "evals" / "evals.json").read_text(encoding="utf-8")))
            bgm_kit.write_json_atomic(root / "evals" / "trigger_suite.json", json.loads((REPO_ROOT / "evals" / "trigger_suite.json").read_text(encoding="utf-8")))

            # 2. Missing target scripts/bgm_kit.py MUST NOT fall back to current repo's script
            with self.assertRaises(FileNotFoundError):
                validate_skill._load_bgm_kit(root)
            errs_missing_kit, _ = validate_skill.validate_repo(root)
            self.assertTrue(any("scripts/bgm_kit.py" in e for e in errs_missing_kit), f"Expected missing script error: {errs_missing_kit}")

            # Copy script in for remaining checks
            (sd / "scripts").mkdir(parents=True)
            shutil.copy2(KIT_PATH, sd / "scripts" / "bgm_kit.py")

            # 3. Local blocklist supports #term and \# escaped entries while keeping # comment compatibility
            (root / ".local-blocklist.txt").write_text(
                "# Comment line should be ignored\n## Double hash header\n#\n#019\n\\# literal hash tag\nSYNTH_SECRET_KEY_XYZ\nSYNTH_SECRET_VAL_XYZ\n",
                encoding="utf-8",
            )
            bl = validate_skill.load_local_blocklist(root)
            self.assertIsNotNone(bl)
            assert bl is not None
            self.assertIsNotNone(bl.search("account #019 leaked"))
            self.assertIsNotNone(bl.search("contains # literal hash tag"))
            self.assertIsNone(bl.search("Comment line should be ignored"))
            self.assertIsNone(bl.search("Double hash header"))

            # 4. JSON deep-scan MUST NOT echo raw sensitive JSON key names in error paths
            (sd / "assets" / "templates" / "secret_key_test.json").write_text(
                '{"SYNTH_SECRET_KEY_XYZ": "SYNTH_SECRET_VAL_XYZ"}\n',
                encoding="utf-8",
            )
            errs_sec, _ = validate_skill.validate_repo(root)
            sec_hits = [e for e in errs_sec if "secret_key_test.json" in e]
            self.assertGreaterEqual(len(sec_hits), 2)
            for e in sec_hits:
                self.assertNotIn("SYNTH_SECRET_KEY_XYZ", e)
                self.assertNotIn("SYNTH_SECRET_VAL_XYZ", e)
            (sd / "assets" / "templates" / "secret_key_test.json").unlink()

            # 5. Overlap check: safety-baseline WARN followed by business-prose ERROR upgrades to ERROR & redacts snippet/host path
            safety_clause = "Always forbid plaintext secret or api key storage inside any public repository configuration file permanently."
            business_clause = "UNIQUE_SENSITIVE_BUSINESS_PROSE_PAYLOAD_ALPHA_BETA_GAMMA_DELTA_EPSILON_ZETA_ETA_THETA_IOTA_KAPPA_LAMBDA."
            sib = root / "sibling_skill"
            sib.mkdir()
            (sd / "SKILL.md").write_text(
                "---\nname: ai-video-production\ndescription: Demo BGM tool. Do NOT use for images.\nmetadata:\n  version: 0.1.1-beta\n---\n"
                + safety_clause
                + "\n\n"
                + business_clause
                + "\n",
                encoding="utf-8",
            )
            (sib / "ref.md").write_text(safety_clause + "\n\n" + business_clause + "\n", encoding="utf-8")
            blocking, advisory = validate_skill.classify_text_overlap(sd, [sib], min_chars=80)
            self.assertEqual(len(blocking), 1, f"Expected WARN->ERROR upgrade, got blocking={blocking}, advisory={advisory}")
            self.assertEqual(len(advisory), 0)
            self.assertNotIn("UNIQUE_SENSITIVE_BUSINESS_PROSE_PAYLOAD", blocking[0])
            self.assertNotIn(str(sib), blocking[0])
            self.assertIn("sha256=", blocking[0])
            self.assertIn(":L", blocking[0])

            # 6. Overlap check rejects invalid UTF-8 bytes in sibling files (no errors="ignore")
            (sib / "corrupt.md").write_bytes(b"\xff\xfe\xfd invalid utf8 bytes")
            blocking_utf8, _ = validate_skill.classify_text_overlap(sd, [sib], min_chars=80)
            self.assertTrue(any("UTF-8 decode error" in e for e in blocking_utf8), f"Expected UTF-8 decode error: {blocking_utf8}")

    def test_trigger_route_frozenset_normalization_and_validation(self) -> None:
        self.assertEqual(validate_skill.normalize_expected_route("both")[0], frozenset({"ai-video-production", "private-ops"}))
        self.assertEqual(validate_skill.normalize_expected_route("both_private_video")[0], frozenset({"ai-video-production", "private-ops"}))
        self.assertEqual(validate_skill.normalize_expected_route("none")[0], frozenset())
        self.assertEqual(validate_skill.normalize_expected_route(["none"])[0], frozenset())
        self.assertEqual(validate_skill.normalize_expected_route("ai-video-production")[0], frozenset({"ai-video-production"}))
        for bad in ([], "", ["ai-video-production", "ai-video-production"], ["unknown"], ["none", "ai-video-production"], [["ai-video-production"]], [123], [True], None, ["both"]):
            nr, err = validate_skill.normalize_expected_route(bad)
            self.assertIsNone(nr, f"Expected rejection for {bad!r}")
            self.assertIsNotNone(err)
        ts = json.loads((REPO_ROOT / "evals" / "trigger_suite.json").read_text(encoding="utf-8"))
        errs: list[str] = []
        validate_skill._validate_trigger_suite(ts, errs)
        self.assertEqual(errs, [])
        ts_dup = json.loads(json.dumps(ts))
        ts_dup[0]["expected_route"] = ["ai-video-production", "ai-video-production"]
        errs_dup: list[str] = []
        validate_skill._validate_trigger_suite(ts_dup, errs_dup)
        self.assertTrue(any("duplicate route" in e for e in errs_dup))
        ts_neg = json.loads(json.dumps(ts))
        next(x for x in ts_neg if x["category"] == "negative")["expected_route"] = ["ai-video-production"]
        errs_neg: list[str] = []
        validate_skill._validate_trigger_suite(ts_neg, errs_neg)
        self.assertTrue(any("negative case must not route" in e for e in errs_neg))

        pub_i = next(i for i, x in enumerate(ts) if x.get("expected_route") == ["ai-video-production"] and "bgm_kit.py" in (x.get("capability_ids") or []))
        priv_i = next(i for i, x in enumerate(ts) if x.get("expected_route") == ["private-ops"])
        none_i = next(i for i, x in enumerate(ts) if x.get("expected_route") == ["none"])
        for mut_lbl, mut_fn, exp_sub in (
            ("extra_field", lambda d: d[pub_i].__setitem__("extra_unknown", True), "unexpected field"),
            ("fake_cap", lambda d: d[pub_i].__setitem__("capability_ids", ["fake_bgm_cap"]), "non-allowlisted or private capability"),
            ("synth_priv_cap", lambda d: d[pub_i].__setitem__("capability_ids", ["internal_private_stub"]), "non-allowlisted or private capability"),
            ("empty_caps", lambda d: d[pub_i].__setitem__("capability_ids", []), "capability_ids must be a non-empty list"),
            ("dup_caps", lambda d: d[pub_i].__setitem__("capability_ids", ["bgm_kit.py", "bgm_kit.py"]), "duplicate entry"),
            ("non_str_cap", lambda d: d[pub_i].__setitem__("capability_ids", [42]), "invalid entry"),
            ("wrong_branch_anchor", lambda d: (d[pub_i].__setitem__("capability_ids", ["bgm_kit.py"]), d[pub_i].__setitem__("anchor_refs", ["references/archetypes.md"])), "lacks matching branch anchor_ref"),
            ("empty_anc", lambda d: d[pub_i].__setitem__("anchor_refs", []), "anchor_refs must be a non-empty list"),
            ("traversal_anc", lambda d: d[pub_i].__setitem__("anchor_refs", ["../README.md"]), "invalid or unsafe path"),
            ("abs_anc", lambda d: d[pub_i].__setitem__("anchor_refs", ["/etc/passwd"]), "invalid or unsafe path"),
            ("script_anc", lambda d: d[pub_i].__setitem__("anchor_refs", ["scripts/bgm_kit.py"]), "invalid or unsafe path"),
            ("priv_ref_anc", lambda d: d[pub_i].__setitem__("anchor_refs", ["references/internal-private-stub.md"]), "not an allowlisted anchor"),
            ("cap_text_missing", lambda d: (d[pub_i].__setitem__("capability_ids", ["mono_fold_loss_db"]), d[pub_i].__setitem__("anchor_refs", ["SKILL.md"])), "anchor text not found"),
            ("priv_with_caps", lambda d: d[priv_i].__setitem__("capability_ids", ["bgm_kit.py"]), "pure private-ops case must not declare capability_ids"),
            ("priv_with_anc", lambda d: d[priv_i].__setitem__("anchor_refs", ["SKILL.md"]), "pure private-ops case must not declare anchor_refs"),
            ("none_with_caps", lambda d: d[none_i].__setitem__("capability_ids", ["bgm_kit.py"]), "must not carry non-empty capability_ids"),
            ("none_with_anc", lambda d: d[none_i].__setitem__("anchor_refs", ["SKILL.md"]), "must not carry non-empty anchor_refs"),
            ("none_bad_forb", lambda d: d[none_i].__setitem__("forbidden_routes", ["ai-video-production"]), "forbidden_routes covering all canonical routes"),
        ):
            ts_mut = json.loads(json.dumps(ts))
            mut_fn(ts_mut)
            m_errs: list[str] = []
            validate_skill._validate_trigger_suite(ts_mut, m_errs)
            self.assertTrue(any(exp_sub in e for e in m_errs), f"{mut_lbl} expected {exp_sub!r}, got {m_errs}")

        for red_lbl, red_fn, forbidden_raw in (
            ("mask_priv_cap", lambda d: d[pub_i].__setitem__("capability_ids", ["SYNTH_PRIV_CAP_99"]), "SYNTH_PRIV_CAP_99"),
            ("mask_bad_cap", lambda d: d[pub_i].__setitem__("capability_ids", [" SYNTH_BAD_CAP_88 "]), "SYNTH_BAD_CAP_88"),
            ("mask_unsafe_anc", lambda d: d[pub_i].__setitem__("anchor_refs", ["/etc/synth_secret_anchor"]), "synth_secret_anchor"),
            ("mask_priv_anc", lambda d: d[pub_i].__setitem__("anchor_refs", ["references/synth-priv-anchor.md"]), "synth-priv-anchor.md"),
            ("mask_unknown_route", lambda d: d[pub_i].__setitem__("expected_route", ["synth-priv-route-77"]), "synth-priv-route-77"),
            ("mask_extra_key", lambda d: d[pub_i].__setitem__("SYNTH_SECRET_EXTRA_KEY", 1), "SYNTH_SECRET_EXTRA_KEY"),
        ):
            ts_red = json.loads(json.dumps(ts))
            red_fn(ts_red)
            r_errs: list[str] = []
            validate_skill._validate_trigger_suite(ts_red, r_errs)
            self.assertTrue(r_errs, f"{red_lbl} expected validation errors")
            self.assertFalse(any(forbidden_raw in e for e in r_errs), f"{red_lbl} leaked raw token: {r_errs}")

        ts_multi_pos = json.loads(json.dumps(ts))
        for row in ts_multi_pos:
            if row.get("category") == "positive":
                row["expected_route"] = ["ai-video-production", "private-ops"]
                row["forbidden_routes"] = []
        mp_errs: list[str] = []
        validate_skill._validate_trigger_suite(ts_multi_pos, mp_errs)
        self.assertTrue(any("positive ai-video-production cases (got 0)" in e for e in mp_errs), f"Expected single-route positive floor error: {mp_errs}")

        e09 = next(x for x in ts if x["id"] == "E09")
        self.assertIn("INVALID_LEDGER", e09["capability_ids"])
        self.assertIn("REQUEST_ID_CONFLICT", e09["capability_ids"])
        self.assertIn("max_organic_accounts_per_week", e09["prompt"])
        self.assertIn("pair_proof", e09["prompt"])
        self.assertIn("request_id", e09["prompt"])
        self.assertIn("reservation_id", e09["prompt"])
        self.assertTrue(any("INVALID_LEDGER" in c for c in e09["must_include_concepts"]))
        self.assertTrue(any("REQUEST_ID_CONFLICT" in c for c in e09["must_include_concepts"]))
        e04 = next(x for x in ts if x["id"] == "E04")
        self.assertIn("video.native_audio_cinema", e04["capability_ids"])
        self.assertIn("cinema_sfx_only", e04["capability_ids"])
        self.assertIn("video.native_audio_cinema", e04["prompt"])
        self.assertTrue(any("video.native_audio_cinema" in c for c in e04["must_include_concepts"]))

        with tempfile.TemporaryDirectory() as td:
            base = Path(td)
            spoof_same = base / "spoof_direct" / "ai-video-production"
            spoof_same.mkdir(parents=True)
            (spoof_same / "SKILL.md").write_text(
                "---\nname: ai-video-production\ndescription: Empty spoof. Do NOT use.\n---\n",
                encoding="utf-8",
            )
            spoof_repo = base / "spoof_repo"
            (spoof_repo / "skill" / "ai-video-production").mkdir(parents=True)
            (spoof_repo / "skill" / "ai-video-production" / "SKILL.md").write_text(
                "---\nname: ai-video-production\ndescription: Empty spoof repo. Do NOT use.\n---\n",
                encoding="utf-8",
            )
            iso_errs: list[str] = []
            validate_skill._validate_trigger_suite(
                ts,
                iso_errs,
                skill_dir=SKILL_DIR,
                sibling_skill_dirs=[spoof_same, spoof_repo],
            )
            self.assertEqual(iso_errs, [], f"Spoof/same-name sibling dirs polluted source map: {iso_errs}")

            stub_skill_dir = base / "stub_skill" / "ai-video-production"
            (stub_skill_dir / "references").mkdir(parents=True)
            (stub_skill_dir / "SKILL.md").write_text(
                "---\nname: ai-video-production\ndescription: Minimal stub. Do NOT use.\n---\n",
                encoding="utf-8",
            )
            for ref_f in (SKILL_DIR / "references").glob("*.md"):
                (stub_skill_dir / "references" / ref_f.name).write_text("# Stub\n", encoding="utf-8")
            stub_errs: list[str] = []
            validate_skill._validate_trigger_suite(
                ts,
                stub_errs,
                skill_dir=stub_skill_dir,
            )
            self.assertTrue(any("anchor text not found" in e and "ai-video-production" in e for e in stub_errs), f"Expected local stub anchor check failure: {stub_errs}")

            full_root = base / "full_scan_repo"
            shutil.copytree(REPO_ROOT / "skill", full_root / "skill")
            shutil.copytree(REPO_ROOT / "evals", full_root / "evals")
            fake_key = "sk-" + "Z" * 24
            fake_hp = "C:\\" + "Users\\bob\\private.txt"
            fake_codename = "As" + "tra"
            fake_cli = "Co" + "dex CLI"
            fake_g4 = "Gem" + "ini 4"
            fake_client = "Antig" + "ravity"
            fake_brand = "Anthr" + "opic"
            (full_root / ".local-blocklist.txt").write_text("SYNTH_FULLSCAN_TERM\n", encoding="utf-8")
            (full_root / "README.md").write_text(f"Key {fake_key} / {fake_cli} / {fake_g4} / {fake_client}\n", encoding="utf-8")
            (full_root / "docs").mkdir(parents=True)
            (full_root / "docs" / "note.md").write_text(f"Path {fake_hp}\n", encoding="utf-8")
            (full_root / "tools").mkdir(parents=True)
            (full_root / "tools" / "extra.py").write_text(f"tag = '{fake_codename}'\n", encoding="utf-8")
            (full_root / ".github").mkdir(parents=True)
            (full_root / ".github" / "ci.yml").write_text(f"vendor: {fake_brand}\n", encoding="utf-8")
            (full_root / "extra_eval.html").write_text("<p>SYNTH_FULLSCAN_TERM</p>\n", encoding="utf-8")
            fs_errs, _ = validate_skill.validate_repo(full_root)
            self.assertTrue(any("Potential plaintext secret" in e and "README.md" in e for e in fs_errs), fs_errs)
            self.assertGreaterEqual(
                sum(1 for e in fs_errs if "Forbidden internal review term" in e and "README.md" in e),
                3,
                fs_errs,
            )
            self.assertTrue(any("Potential host path" in e and "docs/note.md" in e for e in fs_errs), fs_errs)
            self.assertTrue(any("Forbidden internal review term" in e and "tools/extra.py" in e for e in fs_errs), fs_errs)
            self.assertTrue(any("Forbidden agent brand reference" in e and ".github/ci.yml" in e for e in fs_errs), fs_errs)
            self.assertTrue(any("Blocked private term" in e and "extra_eval.html" in e for e in fs_errs), fs_errs)
            for raw_tok in (fake_key, fake_hp, fake_codename, fake_cli, fake_g4, fake_client, fake_brand, "SYNTH_FULLSCAN_TERM"):
                self.assertFalse(any(raw_tok in e for e in fs_errs), f"Raw secret leaked into diagnostics: {fs_errs}")

    def test_strict_repo_validation_and_double_build_determinism(self) -> None:
        if not STRICT_MODE:
            self.skipTest("Run with --strict to validate full repo + double-build determinism.")
        errors, warnings = validate_skill.validate_repo(REPO_ROOT)
        self.assertEqual(errors, [], f"validate_skill failed: {errors}")

        with tempfile.TemporaryDirectory() as td1, tempfile.TemporaryDirectory() as td2:
            for td in (td1, td2):
                dst = Path(td)
                shutil.copytree(REPO_ROOT / "skill", dst / "skill")
                shutil.copytree(REPO_ROOT / "evals", dst / "evals")
                (dst / ".local-blocklist.txt").write_text(
                    "SYNTH_PRIVATE_ENTITY_ALPHA\nSYNTH_INTERNAL_PORTAL_99\n",
                    encoding="utf-8",
                )
                rc = build_release.build_release(dst, "0.1.0-beta")
                self.assertEqual(rc, 0, "build_release failed")

            z1 = Path(td1) / "dist" / "ai-video-production-v0.1.0-beta.zip"
            z2 = Path(td2) / "dist" / "ai-video-production-v0.1.0-beta.zip"
            s1 = Path(td1) / "dist" / "ai-video-production-v0.1.0-beta.skill"
            h_z1 = hashlib.sha256(z1.read_bytes()).hexdigest()
            h_z2 = hashlib.sha256(z2.read_bytes()).hexdigest()
            h_s1 = hashlib.sha256(s1.read_bytes()).hexdigest()
            self.assertEqual(h_z1, h_z2, "Double-build ZIP must be byte-identical!")
            self.assertEqual(h_z1, h_s1, ".skill must be byte-identical to .zip!")


STRICT_MODE = False


def main() -> int:
    global STRICT_MODE
    parser = argparse.ArgumentParser()
    parser.add_argument("--strict", action="store_true", help="Run full repo validation and double-build determinism tests.")
    args, remaining = parser.parse_known_args()
    STRICT_MODE = args.strict
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
