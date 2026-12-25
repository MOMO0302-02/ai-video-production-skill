# Script Architecture Decision Records (ADRs)

Extracted from inline comments in `skill/ai-video-production/scripts/postprod_kit.py` to keep production code concise while preserving non-obvious media and DSP invariants.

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
