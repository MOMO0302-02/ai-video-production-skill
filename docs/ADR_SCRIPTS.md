# Script Architecture Decision Records (ADRs)

Unified non-obvious media, image QA, concurrency, and DSP invariants for `skill/ai-video-production/scripts/` (`postprod_kit.py`, `image_qa_kit.py`, `bgm_kit.py`).

## `postprod_kit.py`

### ADR-V01: Hard cut required when entering static exempt ranges
- **Location**: timeline validation (`static_exempt_ranges` loop)
- **Decision**: Any segment starting at or inside a declared `static_exempt_ranges` window must use `hard_cut_0f` for both `transition_in` and the previous segment's `transition_out`.
- **Rationale**: Blend transitions onto a static card or exempt range smear static and moving pixels at the boundary, skewing freeze/duplicate detection and visual cut quality.

### ADR-V02: Count starting frozen frame display interval
- **Location**: duplicate/freeze detector (`raw_freeze_cur` / `active_freeze_cur`)
- **Decision**: When a freeze run starts (`raw_freeze_cur == 0.0`), initialize the run duration to `self.prev_dt + dt` rather than `dt` alone.
- **Rationale**: Including the starting frozen frame's display interval ensures exact frame-count timing (e.g., 36 identical 24 fps frames = `1.5000s` instead of `1.4583s`).

### ADR-V03: Measure sample peak on native channel layout before stereo downmix
- **Location**: PyAV audio analysis path
- **Decision**: Compute `sample_peak` from each decoded frame's native channel layout before resampling/downmixing to stereo for `ebur128`.
- **Rationale**: Stereo downmixing can attenuate or phase-cancel peaks and mask clipping present on individual native channels.

### ADR-V04: Flush resampler tail before locking `integrated_lufs`
- **Location**: PyAV audio analysis path (`resampler.resample(None)`)
- **Decision**: Flush the resampler with `None` and pass the trailing frames to `ebur128` with `update_i=True`.
- **Rationale**: Buffered tail samples belong to the program audio and must be included before locking the integrated loudness measurement.

### ADR-V05: Flush true-peak oversampled FIR tail with 100 ms silence (`update_i=False`)
- **Location**: PyAV audio analysis path (`pad_samples = 4800` @ 48 kHz)
- **Decision**: Feed 100 ms of digital silence into `ebur128` and flush `abuf` with `update_i=False`.
- **Rationale**: Drains inter-sample peaks still inside the oversampled true-peak FIR filter tail without diluting the measured `integrated_lufs`.

### ADR-V06: Extract per-frame PTS in decoded display order
- **Location**: FFprobe metadata/PTS probe (`-show_frames -show_entries frame=pts_time`)
- **Decision**: Read individual decoded frame `pts_time` entries from `v:0` instead of relying solely on container summary rates.
- **Rationale**: Catches non-monotonic, duplicated, or missing frame timestamps faithfully during VFR and timeline integrity checks.

### ADR-V07: Stream native-channel `pcm_f32le` for exact `sample_peak`
- **Location**: FFmpeg fallback audio measurement path
- **Decision**: Stream raw `pcm_f32le` via FFmpeg stdout to compute `sample_peak` instead of parsing `volumedetect`.
- **Rationale**: Avoids `volumedetect`'s coarse `0.1 dB` rounding and preserves native channel layout peak accuracy.

## `image_qa_kit.py`

### ADR-I01: Three-ring purity check for `white_bg_main`
- **Location**: border purity check (`role == "white_bg_main"`)
- **Decision**: Evaluate all three border views: the composited border `ring`, the `opaque_ring` subset, and the non-zero-alpha `raw_rgb_ring[raw_alpha_ring > 0]` pixels.
- **Rationale**: Checking only composited pixels lets semi-transparent gray border pixels blend toward white and bypass `WHITE_BG_IMPURE`.

## `bgm_kit.py`

### ADR-B01: Check PID liveness before acquiring reaper lock during stale-lock recovery
- **Location**: `_try_break_dead_lock`
- **Decision**: Call `pid_checker(lock_pid)` before creating/acquiring the short-lived `.reaper` lock and before the final inode/token verification and tombstone rename.
- **Rationale**: Prevents a slow or mocked PID check from racing right before lock removal.

### ADR-B02: No-overwrite atomic restore on concurrent lock replacement
- **Location**: `_try_break_dead_lock` (tombstone mismatch branch)
- **Decision**: When the renamed tombstone's inode or token does not match the expected dead lock, restore via `os.link(tombstone, lock_path)` (ignoring `FileExistsError`) instead of `os.rename`.
- **Rationale**: Ensures a newer live lock created concurrently at `lock_path` is never overwritten.

### ADR-B03: `organic_direct_mix` license gate
- **Location**: `_usage_allows_track`
- **Decision**: `organic_direct_mix` is the only usage context that allows both `commercial_cleared` and `organic_trending` tracks (the latter carrying risk metadata and requiring `clean_mix_path` tracking). Paid/Spark contexts require `commercial_cleared` and `spark_ads_eligible is True`.
- **Rationale**: Keeps organic remix flexibility strictly isolated from paid/commercial compliance gates.

### ADR-B04: Permanent same-account no-repeat
- **Location**: `_evaluate_track_policy`
- **Decision**: Rows belonging to the same canonicalized account (`committed`, `published`, or `reserved`) never expire by age (no 72h TTL).
- **Rationale**: Guarantees strict per-account no-repeat across the ledger lifetime.

### ADR-B05: Fail-closed cross-account cooldown on missing/invalid timestamps
- **Location**: `_evaluate_track_policy`
- **Decision**: Any active cross-account row with a missing or unparseable timestamp is treated as still inside the cooldown window (`in_cooldown = True`).
- **Rationale**: Prevents accidental track collisions caused by malformed ledger timestamps.

### ADR-B06: Re-verify live catalog eligibility and `clean_mix_path` on idempotent replay/commit
- **Location**: allocation/reservation replay handler
- **Decision**: Before replaying or committing an existing `request_id`, re-check that the track still exists in the catalog, passes `_usage_allows_track`, carries a non-empty `clean_mix_path` (for `organic_trending` in `organic_direct_mix`), and passes current QA review gates.
- **Rationale**: Prevents stale reservations from bypassing newly revoked licenses or QA downgrades.

### ADR-B07: Hard-cap Tier 1 freshness window at 168 hours
- **Location**: catalog allocation freshness calculation
- **Decision**: Clamp `catalog.get("freshness_window_hours")` with `min(raw_freshness, FRESHNESS_WINDOW_HOURS)` (`168.0`).
- **Rationale**: Untrusted catalog metadata must not inflate the Tier 1 trending freshness ceiling.

### ADR-B08: Manual RIFF chunk parsing for IEEE float WAV support
- **Location**: `_read_wav_stdlib`
- **Decision**: Parse RIFF chunks directly instead of relying solely on stdlib `wave`.
- **Rationale**: Python's stdlib `wave` module only reads PCM (`audio_format == 1`), whereas manual RIFF parsing also supports IEEE 32-bit float (`audio_format == 3`).

### ADR-B09: Iterative Cooley-Tukey radix-2 FFT
- **Location**: `_fft_radix2`
- **Decision**: Implement FFT iteratively with bit-reversal rather than recursively.
- **Rationale**: Faster in pure Python and avoids recursion-depth errors on large buffers.

### ADR-B10: Chunked overlap-pad FFT oversampling for memory-bounded true peak
- **Location**: `_compute_true_peak_4x` (NumPy path)
- **Decision**: Process channels in overlapping `8192`-sample chunks with `64`-sample pads on each side, keeping only the inner upsampled region.
- **Rationale**: Keeps peak memory bounded on long audio files while eliminating chunk-boundary ringing artifacts.

### ADR-B11: Pure-Python 12-tap Hann-windowed sinc 4x interpolator
- **Location**: `_compute_true_peak_4x` (stdlib fallback path)
- **Decision**: Evaluate inter-sample peaks at phases `0.25`, `0.50`, and `0.75` using a normalized 12-tap Hann-windowed sinc kernel whenever NumPy is unavailable.
- **Rationale**: Preserves zero-required-dependency true-peak estimation without external DSP libraries.

### ADR-B12: Include trailing window overlap in short-beep burst duration
- **Location**: `detect_short_beeps`
- **Decision**: Compute `dur_ms = (j - i) * hop_ms + (frame_len / sr) * 1000.0 * 0.5`.
- **Rationale**: Accounts for the overlapping trailing analysis window so short tonal bursts are not systematically under-measured.

### ADR-B13: Measure native-rate sample peak and 4x true peak before resampling
- **Location**: `analyze_audio_mix`
- **Decision**: Compute `peak_dbfs_native` and `true_peak_dbtp_native` on `orig_channels` at `orig_sr` before resampling to `ANALYSIS_SAMPLE_RATE` (`44100` Hz).
- **Rationale**: Resampling alters inter-sample peaks and can either clip or attenuate the original master's true peak.

### ADR-B14: Avoid `(L+R)/2` fold-down on phase-inverted audio
- **Location**: `analyze_audio_mix` (`lr_corr < -0.2`) and `detect_hook_candidate`
- **Decision**: When stereo channels exhibit anti-phase correlation/cancellation, analyze the louder individual channel instead of averaging `(L+R)/2`.
- **Rationale**: Averaging anti-phase channels cancels signal energy, hiding pure-tone/beep defects during spectral QA and collapsing the RMS hook-detection curve.
