#!/usr/bin/env python3
"""Provider-agnostic BGM sourcing, anti-repeat ledger, hook finder, and audio QA CLI.

Zero mandatory third-party dependencies (Python 3.10+ stdlib).
Optional lazy accelerators: PyAV (`av`) + NumPy (`numpy`), with FFmpeg/FFprobe CLI fallback.
"""

from __future__ import annotations

import argparse
import cmath
import contextlib
import ctypes
import datetime as dt
import hashlib
import importlib.util
import json
import math
import os
import random
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import uuid
import wave
from pathlib import Path
from typing import Any, Iterator

ANALYSIS_SAMPLE_RATE = 44100
FRESHNESS_WINDOW_HOURS = 168.0
WEEKLY_WINDOW_HOURS = 168.0
DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS = 336.0
MONO_FOLD_WARN_DB = 3.0
MONO_FOLD_BLOCK_DB = 4.0
STEREO_MONO_COPY_WARN = 0.985
STEREO_MONO_COPY_FAIL = 0.9995
PURE_TONE_REVIEW_THRESHOLD = 0.55
SHORT_BEEP_MIN_MS = 25.0
SHORT_BEEP_MAX_MS = 250.0
LUFS_TARGET_MIN = -16.0
LUFS_TARGET_MAX = -14.0
LUFS_HARD_FAIL_MIN = -20.0
LUFS_HARD_FAIL_MAX = -12.0
FINAL_MIX_TRUE_PEAK_MAX_DBTP = -3.5
POST_AAC_TRUE_PEAK_MAX_DBTP = -2.0
TRUE_PEAK_MAX_DBTP = POST_AAC_TRUE_PEAK_MAX_DBTP
DUCKING_INSTRUMENTAL_DB = [-6.0, -5.5]
DUCKING_VOCAL_CLASH_DB = [-10.0, -8.0]
DUCKING_WINDOW_MS = 20
DUCKING_ATTACK = 0.65
DUCKING_RELEASE = 0.14
VOCAL_POCKET_EQ_HZ = [300, 3000]

SCHEMA_VERSION = "1.0.0"
POLICY_VERSION = "2.0"

LICENSE_CLASSES = ("commercial_cleared", "organic_trending", "license_unknown")
USAGE_CONTEXTS = ("organic_direct_mix", "commercial_organic", "spark_ads", "paid_ads")
TRACK_ROLES = ("bgm_instrumental", "bgm_with_vocals", "ambient_bed", "sfx_bed", "hero_hook")
TRACK_STATUSES = ("active", "quarantined", "review_required", "excluded_holiday", "expired")
RESERVATION_STATUSES = ("reserved", "committed", "published", "released")
ALLOWED_MAX_ORGANIC_ACCOUNTS_PER_WEEK = (1, 2, 3)
PAIR_PLATFORM_ALIASES = {"tiktok": "tiktok", "tk": "tiktok", "instagram": "instagram", "ig": "instagram"}
SHA256_HEX_RE = re.compile(r"^[0-9a-f]{64}$")

_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
_STILL_ACTIVE = 259
_ERROR_ACCESS_DENIED = 5
_ERROR_INVALID_PARAMETER = 87
_ALLOWED_TRANSITIONS: dict[str, set[str]] = {
    "reserved": {"committed", "released"},
    "committed": {"published", "released"},
    "published": set(),
    "released": set(),
}
_HARD_PAIR_ERRORS = ("PAIR_PROOF_HASH_MISMATCH", "PAIR_PROOF_UNVERIFIED", "PAIR_PROOF_NON_TRANSITIVE", "PAIR_PROOF_USAGE_INELIGIBLE")


class BgmKitError(RuntimeError):
    """Structured error carrying a machine-readable code."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message
        self.details = details or {}

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {"ok": False, "error_code": self.code, "message": self.message}
        if self.details:
            out["details"] = self.details
        return out


def load_json_strict(text: str) -> Any:
    def _reject_const(tok: str) -> None:
        raise ValueError(f"Non-standard JSON constant not allowed: {tok!r}")

    def _no_dups(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        obj: dict[str, Any] = {}
        for k, v in pairs:
            if k in obj:
                raise ValueError(f"Duplicate JSON key: {k!r}")
            obj[k] = v
        return obj

    return json.loads(text, parse_constant=_reject_const, object_pairs_hook=_no_dups)


def write_json_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=str(path.parent))
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            f.write(payload)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_path, path)
    finally:
        if tmp_path.exists():
            with contextlib.suppress(OSError):
                tmp_path.unlink()


def parse_tz_timestamp(raw: str | None, *, field_name: str = "timestamp") -> dt.datetime:
    if not raw or not isinstance(raw, str):
        raise BgmKitError("INVALID_TIMESTAMP", f"Missing or invalid {field_name}: {raw!r}")
    text = raw.strip()
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        parsed = dt.datetime.fromisoformat(text)
    except ValueError as exc:
        raise BgmKitError("INVALID_TIMESTAMP", f"Cannot parse ISO-8601 {field_name}: {raw!r}") from exc
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        raise BgmKitError("NAIVE_TIMESTAMP", f"{field_name} must be timezone-aware ISO-8601 (got {raw!r}).")
    return parsed.astimezone(dt.timezone.utc)


def utc_now(now_override: str | None = None) -> dt.datetime:
    return parse_tz_timestamp(now_override, field_name="now") if now_override else dt.datetime.now(dt.timezone.utc)


def format_utc(ts: dt.datetime) -> str:
    return ts.astimezone(dt.timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def canonicalize_account_id(raw: str) -> str:
    if not isinstance(raw, str) or not raw.strip():
        raise BgmKitError("INVALID_ACCOUNT_ID", f"Account ID must be non-empty string, got {raw!r}")
    cleaned = raw.strip()
    while cleaned.startswith("#"):
        cleaned = cleaned[1:].strip()
    if not cleaned:
        raise BgmKitError("INVALID_ACCOUNT_ID", f"Account ID must contain non-'#' characters, got {raw!r}")
    return f"{int(cleaned):03d}" if cleaned.isdigit() else re.sub(r"\s+", "_", cleaned).upper()


def compute_sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def check_pid_alive(pid: int) -> bool:
    if not isinstance(pid, int) or pid <= 0:
        return True
    if os.name == "nt":
        try:
            k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            handle = k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                return ctypes.get_last_error() != _ERROR_INVALID_PARAMETER
            try:
                code = ctypes.c_ulong(0)
                return True if not k32.GetExitCodeProcess(handle, ctypes.byref(code)) else int(code.value) == _STILL_ACTIVE
            finally:
                k32.CloseHandle(handle)
        except Exception:
            return True
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return True


def _read_lock_metadata(lock_path: Path) -> dict[str, Any] | None:
    try:
        data = load_json_strict(lock_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except (OSError, ValueError, json.JSONDecodeError):
        return None


def _reclaim_verified_lock_file(path: Path, expected_ino: int, expected_token: str) -> bool:
    tb = path.with_name(f"{path.name}.stale.{uuid.uuid4().hex}")
    try:
        os.rename(path, tb)
    except OSError:
        return False
    try:
        tb_st, tb_meta = tb.stat(), _read_lock_metadata(tb)
    except OSError:
        return False
    if tb_st.st_ino != expected_ino or not tb_meta or tb_meta.get("token") != expected_token:
        with contextlib.suppress(FileExistsError, OSError):
            os.link(tb, path)
            tb.unlink()
        return False
    with contextlib.suppress(OSError):
        tb.unlink()
    return True


def _try_reclaim_stale_reaper(reaper_path: Path, *, pid_checker: Any, reaper_stale_sec: float = 30.0) -> bool:
    meta = _read_lock_metadata(reaper_path)
    if not meta:
        try:
            if time.time() - reaper_path.stat().st_mtime < reaper_stale_sec:
                return False
        except OSError:
            return False
        tb = reaper_path.with_name(f"{reaper_path.name}.stale.{uuid.uuid4().hex}")
        try:
            os.rename(reaper_path, tb)
            tb.unlink()
            return True
        except OSError:
            return False
    r_pid, r_tok = meta.get("pid"), str(meta.get("token", ""))
    if str(meta.get("hostname", "")) != socket.gethostname() or not isinstance(r_pid, int) or isinstance(r_pid, bool) or not r_tok or pid_checker(r_pid):
        return False
    try:
        st_before = reaper_path.stat()
    except OSError:
        return False
    mc = _read_lock_metadata(reaper_path)
    if not mc or mc.get("token") != r_tok or mc.get("pid") != r_pid:
        return False
    return _reclaim_verified_lock_file(reaper_path, st_before.st_ino, r_tok)


def _try_break_dead_lock(lock_path: Path, *, stale_grace_sec: float, pid_checker: Any, reaper_stale_sec: float = 30.0) -> bool:
    try:
        st_before = lock_path.stat()
    except OSError:
        return False
    meta = _read_lock_metadata(lock_path)
    if not meta:
        return False
    lock_host, lock_token, lock_pid = str(meta.get("hostname", "")), str(meta.get("token", "")), meta.get("pid")
    if not lock_token or lock_host != socket.gethostname() or not isinstance(lock_pid, int) or isinstance(lock_pid, bool) or pid_checker(lock_pid):
        return False
    if stale_grace_sec > 0 and isinstance(meta.get("created_at"), str):
        try:
            if (dt.datetime.now(dt.timezone.utc) - parse_tz_timestamp(meta["created_at"])).total_seconds() < stale_grace_sec:
                return False
        except BgmKitError:
            return False

    reaper_path = lock_path.with_name(f"{lock_path.name}.reaper")
    reaper_token = uuid.uuid4().hex
    r_payload = json.dumps({"token": reaper_token, "pid": os.getpid(), "hostname": socket.gethostname(), "created_at": format_utc(dt.datetime.now(dt.timezone.utc))}).encode("utf-8")
    r_acq, r_ino = False, None
    for _ in range(2):
        fd, tmp_name = tempfile.mkstemp(prefix=f".{reaper_path.name}.", suffix=".tmp", dir=str(lock_path.parent))
        rtmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(r_payload)
                f.flush()
                os.fsync(f.fileno())
            r_ino = rtmp.stat().st_ino
            try:
                os.link(rtmp, reaper_path)
                r_acq = True
                break
            except FileExistsError:
                pass
        except OSError:
            return False
        finally:
            with contextlib.suppress(OSError):
                rtmp.unlink()
        if not _try_reclaim_stale_reaper(reaper_path, pid_checker=pid_checker, reaper_stale_sec=reaper_stale_sec):
            return False
    if not r_acq:
        return False
    try:
        try:
            st_chk = lock_path.stat()
        except OSError:
            return False
        mc = _read_lock_metadata(lock_path)
        if st_chk.st_ino != st_before.st_ino or not mc or mc.get("token") != lock_token or mc.get("pid") != lock_pid or mc.get("hostname") != lock_host:
            return False
        return _reclaim_verified_lock_file(lock_path, st_before.st_ino, lock_token)
    finally:
        release_lock_if_token_matches(reaper_path, reaper_token, expected_ino=r_ino)


@contextlib.contextmanager
def exclusive_file_lock(target_path: Path, *, timeout_sec: float = 10.0, poll_interval_sec: float = 0.03, stale_grace_sec: float = 0.0, pid_checker: Any = check_pid_alive) -> Iterator[dict[str, Any]]:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = target_path.with_name(f"{target_path.name}.lock")
    token = uuid.uuid4().hex
    payload = {"token": token, "pid": os.getpid(), "hostname": socket.gethostname(), "created_at": format_utc(dt.datetime.now(dt.timezone.utc))}
    encoded = (json.dumps(payload, ensure_ascii=False) + "\n").encode("utf-8")
    deadline = time.monotonic() + timeout_sec
    acquired, owned_ino = False, None
    try:
        while not acquired:
            fd, tmp_name = tempfile.mkstemp(prefix=f".{lock_path.name}.", suffix=".tmp", dir=str(lock_path.parent))
            tmp_path = Path(tmp_name)
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(encoded)
                    f.flush()
                    os.fsync(f.fileno())
                cand_ino = tmp_path.stat().st_ino
                try:
                    os.link(tmp_path, lock_path)
                    acquired, owned_ino = True, cand_ino
                except FileExistsError:
                    pass
            finally:
                with contextlib.suppress(OSError):
                    tmp_path.unlink()
            if acquired:
                break
            if _try_break_dead_lock(lock_path, stale_grace_sec=stale_grace_sec, pid_checker=pid_checker):
                continue
            if time.monotonic() >= deadline:
                raise BgmKitError("LOCK_TIMEOUT", f"Timed out acquiring lock {lock_path.name} after {timeout_sec:.2f}s.", {"lock_path": str(lock_path)})
            time.sleep(poll_interval_sec)
        yield payload
    finally:
        if acquired:
            release_lock_if_token_matches(lock_path, token, expected_ino=owned_ino)


def release_lock_if_token_matches(lock_path: Path, expected_token: str, *, expected_ino: int | None = None) -> bool:
    try:
        if expected_ino is not None and lock_path.stat().st_ino != expected_ino:
            return False
    except OSError:
        return False
    meta = _read_lock_metadata(lock_path)
    if not meta or meta.get("token") != expected_token:
        return False
    try:
        if expected_ino is not None and lock_path.stat().st_ino != expected_ino:
            return False
        lock_path.unlink()
        return True
    except OSError:
        return False


def _is_finite_num(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


def _require_finite_number(val: Any, *, field_name: str, error_code: str, allow_zero: bool = True, allow_none: bool = False) -> float | None:
    if val is None:
        if allow_none:
            return None
        raise BgmKitError(error_code, f"Missing required numeric field: {field_name}.")
    if not _is_finite_num(val):
        raise BgmKitError(error_code, f"{field_name} must be a finite number (got {val!r}).")
    fval = float(val)
    if (allow_zero and fval < 0.0) or (not allow_zero and fval <= 0.0):
        raise BgmKitError(error_code, f"{field_name} must be {'>=' if allow_zero else '>'} 0 (got {val!r}).")
    return fval


def _norm_nonempty_id(val: Any) -> str | None:
    return val.strip() if isinstance(val, str) and val.strip() else None


def _require_bool(val: Any, *, field_name: str, default: bool = False, allow_none: bool = False, error_code: str = "INVALID_REQUEST") -> bool | None:
    if val is None:
        return None if allow_none else default
    if not isinstance(val, bool):
        raise BgmKitError(error_code, f"{field_name} must be a boolean (got {val!r}).")
    return val


def _parse_strict_tier(val: Any) -> int | None:
    return val if isinstance(val, int) and not isinstance(val, bool) and val in (1, 2, 3) else None


def _require_max_weekly(val: Any, *, error_code: str = "INVALID_POLICY") -> int:
    if isinstance(val, bool) or not isinstance(val, int) or val not in ALLOWED_MAX_ORGANIC_ACCOUNTS_PER_WEEK:
        raise BgmKitError(error_code, f"max_organic_accounts_per_week must be 1, 2, or 3 (got {val!r}).")
    return val


def _normalize_pair_proof(raw: Any, account_id: str, *, error_code: str = "INVALID_PAIR_PROOF") -> dict[str, Any] | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise BgmKitError(error_code, "pair_proof must be a JSON object.")
    paired_raw = raw.get("paired_account_id")
    if not isinstance(paired_raw, str) or not paired_raw.strip():
        raise BgmKitError(error_code, "pair_proof.paired_account_id must be a non-empty string.")
    paired_acct = canonicalize_account_id(paired_raw)
    if paired_acct == account_id:
        raise BgmKitError(error_code, "pair_proof must reference two distinct canonical accounts.")
    if raw.get("account_confirmed") is not True or raw.get("paired_account_confirmed") is not True:
        raise BgmKitError(error_code, "pair_proof requires explicit mutual confirmation (account_confirmed=true and paired_account_confirmed=true).")
    p_self = PAIR_PLATFORM_ALIASES.get(str(raw.get("account_platform") or "").strip().lower())
    p_pair = PAIR_PLATFORM_ALIASES.get(str(raw.get("paired_account_platform") or "").strip().lower())
    if not p_self or not p_pair or {p_self, p_pair} != {"tiktok", "instagram"}:
        raise BgmKitError(error_code, "pair_proof must pair exactly one TikTok account and one Instagram account.")
    vsha_raw = raw.get("video_sha256")
    vsha: str | None = None
    if vsha_raw is not None:
        if not isinstance(vsha_raw, str) or not SHA256_HEX_RE.match(vsha_raw.strip().lower()):
            raise BgmKitError(error_code, f"pair_proof.video_sha256 must be a valid 64-char hex SHA-256 (got {vsha_raw!r}).")
        vsha = vsha_raw.strip().lower()
    return {"paired_account_id": paired_acct, "account_platform": p_self, "paired_account_platform": p_pair, "account_confirmed": True, "paired_account_confirmed": True, "video_sha256": vsha}


def _extract_identity_keys(obj: dict[str, Any]) -> tuple[set[str], str, str]:
    id_tokens: set[str] = set()
    for f in ("track_id", "bgm_id", "filename"):
        if val := str(obj.get(f) or "").strip():
            id_tokens.add(val.lower())
            if stem := Path(val).stem.strip():
                id_tokens.add(stem.lower())
    ik = obj.get("identity_keys") if isinstance(obj.get("identity_keys"), dict) else {}
    for tok in ik.get("track_ids") or []:
        if isinstance(tok, str) and tok.strip():
            id_tokens.add(tok.strip().lower())
    sha = str(obj.get("sha256") or "").strip().lower() or str(ik.get("sha256") or "").strip().lower()
    fam = str(obj.get("reuse_family_id") or "").strip().lower() or str(ik.get("reuse_family_id") or "").strip().lower()
    return id_tokens, sha, fam


def _identities_match(a: tuple[set[str], str, str], b: tuple[set[str], str, str]) -> bool:
    return bool((a[0] and b[0] and (a[0] & b[0])) or (a[1] and b[1] and a[1] == b[1]) or (a[2] and b[2] and a[2] == b[2]))


def _extract_exact_audio_identity(obj: dict[str, Any]) -> tuple[str, str, str]:
    ik = obj.get("identity_keys") if isinstance(obj.get("identity_keys"), dict) else {}
    return (
        str(obj.get("track_id") or obj.get("bgm_id") or "").strip(),
        str(obj.get("sha256") or "").strip().lower() or str(ik.get("sha256") or "").strip().lower(),
        str(obj.get("filename") or "").strip().lower(),
    )


def _records_same_exact_audio(a: dict[str, Any], b: dict[str, Any]) -> bool:
    a_tid, a_sha, a_fn = _extract_exact_audio_identity(a)
    b_tid, b_sha, b_fn = _extract_exact_audio_identity(b)
    if (a_sha and b_sha and a_sha != b_sha) or (a_tid and b_tid and a_tid != b_tid) or (a_fn and b_fn and a_fn != b_fn):
        return False
    return bool((a_sha and b_sha) or (a_tid and b_tid) or (a_fn and b_fn))


def _locate_exact_catalog_track(catalog: dict[str, Any], record: dict[str, Any]) -> dict[str, Any]:
    tracks = catalog.get("tracks")
    if not isinstance(tracks, list):
        raise BgmKitError("INVALID_CATALOG", "Catalog 'tracks' must be a list.")
    rtid, rsha, rfn = _extract_exact_audio_identity(record)
    if not (rtid or rsha or rfn):
        raise BgmKitError("RESERVATION_TRACK_NOT_FOUND", "Reservation record lacks exact audio identity fields.")
    exact, tid_only = [], []
    for t in tracks:
        if not isinstance(t, dict):
            continue
        ttid, tsha, tfn = _extract_exact_audio_identity(t)
        if rtid:
            if ttid != rtid:
                continue
            tid_only.append(t)
            if (rsha and tsha != rsha) or (rfn and tfn != rfn):
                continue
            exact.append(t)
        elif rsha:
            if tsha == rsha and (not rfn or tfn == rfn):
                exact.append(t)
        elif tfn == rfn:
            exact.append(t)
    if len(exact) == 1:
        return exact[0]
    if len(exact) > 1:
        raise BgmKitError("RESERVATION_ELIGIBILITY_REVOKED", f"Ambiguous catalog entries matching track identity {rtid or rsha or rfn!r}.")
    if tid_only:
        raise BgmKitError("RESERVATION_ELIGIBILITY_REVOKED", f"Track {rtid!r} audio identity (sha256/filename) in catalog no longer matches reservation.")
    raise BgmKitError("RESERVATION_TRACK_NOT_FOUND", f"Exact track {rtid or rsha or rfn!r} is missing from live catalog.")


def _norm_row_status(row: dict[str, Any], *, default_status: str) -> str:
    return default_status if row.get("status") is None else str(row["status"]).strip().lower()


def _validate_same_res_id_rows(prev: dict[str, Any], prev_st: str, row: dict[str, Any], row_st: str, rid: str) -> None:
    if prev_st != row_st:
        raise BgmKitError("INVALID_LEDGER", f"Conflicting statuses for reservation_id={rid!r}: {prev_st!r} vs {row_st!r}.")
    pa = canonicalize_account_id(str(prev["account_id"])) if prev.get("account_id") else ""
    ra = canonicalize_account_id(str(row["account_id"])) if row.get("account_id") else ""
    if pa and ra and pa != ra:
        raise BgmKitError("INVALID_LEDGER", f"Conflicting account_id for reservation_id={rid!r}: {pa!r} vs {ra!r}.")
    if not _records_same_exact_audio(prev, row):
        raise BgmKitError("INVALID_LEDGER", f"Conflicting track identity for reservation_id={rid!r}.")
    pq, rq = _norm_nonempty_id(prev.get("request_id")), _norm_nonempty_id(row.get("request_id"))
    if pq and rq and pq != rq:
        raise BgmKitError("INVALID_LEDGER", f"Conflicting request_id for reservation_id={rid!r}: {pq!r} vs {rq!r}.")


def _is_same_ledger_record(a: dict[str, Any], b: dict[str, Any]) -> bool:
    if a is b:
        return True
    for k in ("reservation_id", "request_id"):
        va, vb = _norm_nonempty_id(a.get(k)), _norm_nonempty_id(b.get(k))
        if va is not None or vb is not None:
            return va is not None and va == vb
    return False


def _collect_deduped_active_records(ledger: dict[str, Any], pending_records: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    by_rid: dict[str, tuple[dict[str, Any], str]] = {}
    anon: list[dict[str, Any]] = []
    for src_name, src, def_st in (("history_records", ledger.get("history_records", []), "committed"), ("reservations", ledger.get("reservations", []), "reserved"), ("pending_records", pending_records or [], "reserved")):
        seen_src: set[str] = set()
        for row in src:
            if not isinstance(row, dict):
                continue
            rid, rst = _norm_nonempty_id(row.get("reservation_id")), _norm_row_status(row, default_status=def_st)
            if rid is not None:
                if rid in seen_src:
                    raise BgmKitError("INVALID_LEDGER", f"Duplicate reservation_id={rid!r} inside {src_name}.")
                seen_src.add(rid)
                if rid in by_rid:
                    prev, pst = by_rid[rid]
                    _validate_same_res_id_rows(prev, pst, row, rst, rid)
                    by_rid[rid] = ({**prev, **row, "status": rst}, rst)
                else:
                    by_rid[rid] = ({**row, "status": row.get("status", rst)}, rst)
            else:
                anon.append({**row, "status": row.get("status", def_st)})
    return [r for r in ([p[0] for p in by_rid.values()] + anon) if str(r.get("status", "committed")).lower() != "released"]


def probe_env() -> dict[str, Any]:
    return {
        "ok": True, "python_version": sys.version.split()[0], "platform": sys.platform,
        "optional_deps": {
            "av": importlib.util.find_spec("av") is not None,
            "numpy": importlib.util.find_spec("numpy") is not None,
            "ffmpeg": shutil.which("ffmpeg") is not None,
            "ffprobe": shutil.which("ffprobe") is not None,
        },
        "defaults": {
            "analysis_sample_rate": ANALYSIS_SAMPLE_RATE, "freshness_window_hours": FRESHNESS_WINDOW_HOURS,
            "weekly_window_hours": WEEKLY_WINDOW_HOURS, "cross_account_cooldown_hours": DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS,
            "max_organic_accounts_per_week": 1, "mono_fold_warn_db": MONO_FOLD_WARN_DB, "mono_fold_block_db": MONO_FOLD_BLOCK_DB,
            "stereo_mono_copy_warn": STEREO_MONO_COPY_WARN, "stereo_mono_copy_fail": STEREO_MONO_COPY_FAIL,
            "pure_tone_review_threshold": PURE_TONE_REVIEW_THRESHOLD, "short_beep_window_ms": [SHORT_BEEP_MIN_MS, SHORT_BEEP_MAX_MS],
            "lufs_target": [LUFS_TARGET_MIN, LUFS_TARGET_MAX], "lufs_hard_fail_bounds": [LUFS_HARD_FAIL_MIN, LUFS_HARD_FAIL_MAX],
            "final_mix_true_peak_max_dbtp": FINAL_MIX_TRUE_PEAK_MAX_DBTP, "post_aac_true_peak_max_dbtp": POST_AAC_TRUE_PEAK_MAX_DBTP,
            "true_peak_max_dbtp": TRUE_PEAK_MAX_DBTP, "ducking_instrumental_db": DUCKING_INSTRUMENTAL_DB,
            "ducking_vocal_clash_db": DUCKING_VOCAL_CLASH_DB, "vocal_pocket_eq_hz": VOCAL_POCKET_EQ_HZ,
        },
        "supported_decoders": ["wav_stdlib", "pyav_optional", "ffmpeg_pipe_optional"],
    }


def validate_offset_and_duration(track_duration_sec: float | None, offset_sec: float, target_duration_sec: float | None, *, allow_loop: bool = False) -> None:
    off = _require_finite_number(offset_sec, field_name="offset_sec", error_code="OFFSET_OUT_OF_RANGE", allow_zero=True)
    assert off is not None
    tgt = _require_finite_number(target_duration_sec, field_name="target_duration_sec", error_code="OFFSET_OUT_OF_RANGE", allow_zero=False, allow_none=True)
    if track_duration_sec is None:
        return
    dur = _require_finite_number(track_duration_sec, field_name="track_duration_sec", error_code="OFFSET_OUT_OF_RANGE", allow_zero=False)
    assert dur is not None
    if off >= dur - 1e-9:
        raise BgmKitError("OFFSET_OUT_OF_RANGE", f"offset_sec ({off:.3f}s) must be strictly less than track duration ({dur:.3f}s).", {"offset_sec": off, "track_duration_sec": dur})
    if tgt is not None and not allow_loop and off + tgt > dur + 1e-6:
        raise BgmKitError("OFFSET_OUT_OF_RANGE", f"Requested segment [{off:.3f}s, {off + tgt:.3f}s] exceeds track duration ({dur:.3f}s); pass allow_loop=True to loop explicitly.", {"offset_sec": off, "target_duration_sec": tgt, "track_duration_sec": dur})


def _is_track_fresh(track: dict[str, Any], now: dt.datetime, freshness_hours: float) -> tuple[bool, float | None, str | None]:
    tier = _parse_strict_tier(track.get("tier"))
    if tier is None:
        return False, None, "INVALID_TIER"
    raw = track.get("collected_at")
    if not raw:
        return False, None, "MISSING_COLLECTED_AT"
    try:
        collected_dt = parse_tz_timestamp(str(raw), field_name="collected_at")
    except BgmKitError as exc:
        return False, None, exc.code
    age_h = (now - collected_dt).total_seconds() / 3600.0
    if age_h < -0.5:
        return False, round(age_h, 2), "FUTURE_TIMESTAMP"
    if tier == 1 and age_h > freshness_hours:
        return False, round(age_h, 2), "STALE_TIER1_EXCEEDED_168H"
    return True, round(age_h, 2), None


def audit_catalog(catalog: dict[str, Any], *, now: dt.datetime | None = None, strict: bool = False) -> dict[str, Any]:
    ref_now = now or utc_now()
    errors: list[str] = []
    warnings: list[str] = []
    findings: list[dict[str, Any]] = []
    if not isinstance(catalog, dict):
        return {"ok": False, "errors": ["Catalog root must be a JSON object."], "warnings": [], "summary": {}}

    fh = catalog.get("freshness_window_hours", FRESHNESS_WINDOW_HOURS)
    if not _is_finite_num(fh) or float(fh) <= 0:
        errors.append(f"Invalid freshness_window_hours: {fh!r}")
        fh = FRESHNESS_WINDOW_HOURS
    elif float(fh) > FRESHNESS_WINDOW_HOURS + 1e-6:
        errors.append(f"freshness_window_hours={fh}h exceeds hard cap {FRESHNESS_WINDOW_HOURS}h (7d).")
        fh = FRESHNESS_WINDOW_HOURS
    elif float(fh) < FRESHNESS_WINDOW_HOURS - 1e-6:
        warnings.append(f"freshness_window_hours is {fh}h (stricter than standard {FRESHNESS_WINDOW_HOURS}h / 7d).")

    tracks = catalog.get("tracks")
    if not isinstance(tracks, list):
        errors.append("Catalog 'tracks' must be a list.")
        return {"ok": False, "errors": errors, "warnings": warnings, "summary": {}}

    seen_ids: set[str] = set()
    sha_map: dict[str, list[str]] = {}
    family_map: dict[str, list[str]] = {}
    counts: dict[str, Any] = {"total": len(tracks), "eligible_active": 0, "quarantined": 0, "review_required": 0, "excluded_holiday": 0, "expired": 0, "by_tier": {}, "by_license_class": {}}

    for idx, tr in enumerate(tracks):
        if not isinstance(tr, dict):
            errors.append(f"tracks[{idx}] must be an object.")
            continue
        tid = str(tr.get("track_id", "")).strip()
        if not tid:
            errors.append(f"tracks[{idx}] missing track_id.")
            continue
        if tid in seen_ids:
            errors.append(f"Duplicate track_id: {tid!r}")
        seen_ids.add(tid)

        tier = _parse_strict_tier(tr.get("tier"))
        if tier is None:
            errors.append(f"{tid}: invalid tier {tr.get('tier')!r} (expected integer 1, 2, or 3).")
        else:
            counts["by_tier"][str(tier)] = counts["by_tier"].get(str(tier), 0) + 1

        lic = tr.get("license_class")
        if lic not in LICENSE_CLASSES:
            errors.append(f"{tid}: invalid license_class {lic!r}.")
        else:
            counts["by_license_class"][lic] = counts["by_license_class"].get(lic, 0) + 1
        if lic == "license_unknown":
            warnings.append(f"{tid}: license_unknown — blocked from commercial_cleared/paid_ads.")
        if lic in ("license_unknown", "organic_trending") and tr.get("spark_ads_eligible") is True:
            errors.append(f"{tid}: {lic} cannot have spark_ads_eligible=true.")
        if tr.get("role") not in TRACK_ROLES:
            errors.append(f"{tid}: invalid role {tr.get('role')!r} (must be explicit, never inferred from filename digits).")
        status = tr.get("status", "active")
        if status not in TRACK_STATUSES:
            errors.append(f"{tid}: invalid status {status!r}.")
        if not _is_finite_num(tr.get("duration_sec")) or float(tr["duration_sec"]) <= 0:
            errors.append(f"{tid}: invalid duration_sec {tr.get('duration_sec')!r}.")

        if sha := str(tr.get("sha256", "")).strip().lower():
            sha_map.setdefault(sha, []).append(tid)
        if fam := str(tr.get("reuse_family_id") or "").strip():
            family_map.setdefault(fam, []).append(tid)

        fresh, age_h, ferr = _is_track_fresh(tr, ref_now, float(fh))
        if not fresh:
            if ferr == "STALE_TIER1_EXCEEDED_168H":
                warnings.append(f"{tid}: Tier 1 track is stale ({age_h}h > {fh}h).")
                findings.append({"track_id": tid, "code": ferr, "age_hours": age_h})
            elif ferr in ("MISSING_COLLECTED_AT", "NAIVE_TIMESTAMP", "INVALID_TIMESTAMP", "FUTURE_TIMESTAMP"):
                errors.append(f"{tid}: timestamp issue ({ferr}).")

        qa = tr.get("qa_metrics") if isinstance(tr.get("qa_metrics"), dict) else {}
        for qk, blk_lim, warn_lim, blk_msg, warn_msg in (
            ("lr_correlation", STEREO_MONO_COPY_FAIL, STEREO_MONO_COPY_WARN, "mono copy", "near mono copy"),
            ("mono_fold_loss_db", MONO_FOLD_BLOCK_DB, MONO_FOLD_WARN_DB, f"> {MONO_FOLD_BLOCK_DB} dB", f"> {MONO_FOLD_WARN_DB} dB (review)"),
        ):
            qv = qa.get(qk)
            if qv is not None:
                if not _is_finite_num(qv):
                    errors.append(f"{tid}: non-finite {qk} {qv!r}.")
                elif float(qv) > blk_lim and status == "active":
                    errors.append(f"{tid}: {qk}={qv:.4f} ({blk_msg}) must be quarantined.")
                elif float(qv) > warn_lim:
                    warnings.append(f"{tid}: {qk}={qv:.4f} ({warn_msg}).")
        pt = qa.get("pure_tone_ratio")
        if pt is not None:
            if not _is_finite_num(pt):
                errors.append(f"{tid}: non-finite pure_tone_ratio {pt!r}.")
            elif float(pt) >= PURE_TONE_REVIEW_THRESHOLD and status == "active":
                warnings.append(f"{tid}: pure_tone_ratio={pt:.3f} >= {PURE_TONE_REVIEW_THRESHOLD} — flag review_required.")
                findings.append({"track_id": tid, "code": "PURE_TONE_REVIEW_REQUIRED", "pure_tone_ratio": pt})
        if qa.get("short_beep_detected") is True and status == "active":
            warnings.append(f"{tid}: short_beep_detected=true — flag review_required.")

        bucket = "excluded_holiday" if (tr.get("is_holiday") is True or status == "excluded_holiday") else (
            status if status in ("quarantined", "review_required") else ("expired" if (status == "expired" or (tier == 1 and not fresh)) else "eligible_active")
        )
        counts[bucket] += 1

    dupe_shas = {k: v for k, v in sha_map.items() if len(v) > 1}
    for sha, tids in sorted(dupe_shas.items()):
        warnings.append(f"Duplicate audio sha256 {sha[:12]}... shared by {tids}")
        findings.append({"code": "DUPLICATE_SHA256", "sha256": sha, "track_ids": tids})
    shared_families = {k: v for k, v in family_map.items() if len(v) > 1}
    if shared_families:
        findings.append({"code": "ADVISORY_REUSE_FAMILIES", "families": shared_families})
    return {
        "ok": not errors and (not strict or not warnings), "errors": errors, "warnings": warnings, "summary": counts,
        "duplicate_sha256_groups": dupe_shas, "advisory_reuse_families": shared_families, "findings": findings,
        "freshness_window_hours": fh, "checked_at": format_utc(ref_now),
    }


def _new_empty_ledger() -> dict[str, Any]:
    return {"schema_version": SCHEMA_VERSION, "cross_account_cooldown_hours": DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS, "max_organic_accounts_per_week": 1, "history_records": [], "reservations": []}


def _ensure_ledger_shape(ledger: Any) -> dict[str, Any]:
    if not isinstance(ledger, dict):
        raise BgmKitError("INVALID_LEDGER", "Ledger root must be a JSON object.")
    if missing := [k for k in ("schema_version", "cross_account_cooldown_hours", "history_records", "reservations") if k not in ledger]:
        raise BgmKitError("INVALID_LEDGER", f"Ledger missing required key(s): {missing}.")
    if not isinstance(ledger.get("schema_version"), str) or not ledger["schema_version"].strip():
        raise BgmKitError("INVALID_LEDGER", f"Ledger schema_version must be a non-empty string (got {ledger.get('schema_version')!r}).")
    _require_finite_number(ledger.get("cross_account_cooldown_hours"), field_name="cross_account_cooldown_hours", error_code="INVALID_LEDGER", allow_zero=True)
    if ledger.get("max_organic_accounts_per_week") is not None:
        _require_max_weekly(ledger["max_organic_accounts_per_week"], error_code="INVALID_LEDGER")

    req_by_list: dict[str, dict[str, tuple[dict[str, Any], str]]] = {}
    for lk, def_st in (("history_records", "committed"), ("reservations", "reserved")):
        rows = ledger.get(lk)
        if not isinstance(rows, list):
            raise BgmKitError("INVALID_LEDGER", f"Ledger {lk!r} must be a list.")
        seen_res: set[str] = set()
        seen_req: dict[str, tuple[dict[str, Any], str]] = {}
        for idx, row in enumerate(rows):
            if not isinstance(row, dict):
                raise BgmKitError("INVALID_LEDGER", f"Ledger {lk}[{idx}] must be an object.")
            st = row.get("status")
            if st is not None and (not isinstance(st, str) or st.lower() not in RESERVATION_STATUSES):
                raise BgmKitError("INVALID_LEDGER", f"Ledger {lk}[{idx}] invalid status: {st!r}.")
            acct = row.get("account_id")
            if not isinstance(acct, str) or not acct.strip():
                raise BgmKitError("INVALID_LEDGER", f"Ledger {lk}[{idx}] missing non-empty account_id.")
            canonicalize_account_id(acct)
            for idk in ("reservation_id", "request_id"):
                if row.get(idk) is not None and not isinstance(row[idk], str):
                    raise BgmKitError("INVALID_LEDGER", f"Ledger {lk}[{idx}].{idk} must be a string or null.")
            if not any(_extract_identity_keys(row)):
                raise BgmKitError("INVALID_LEDGER", f"Ledger {lk}[{idx}] missing track identity fields.")
            if rid := _norm_nonempty_id(row.get("reservation_id")):
                if rid in seen_res:
                    raise BgmKitError("INVALID_LEDGER", f"Ledger {lk} contains duplicate reservation_id={rid!r}.")
                seen_res.add(rid)
            if qid := _norm_nonempty_id(row.get("request_id")):
                if qid in seen_req:
                    raise BgmKitError("INVALID_LEDGER", f"Ledger {lk} contains duplicate request_id={qid!r}.")
                seen_req[qid] = (row, _norm_row_status(row, default_status=def_st))
        req_by_list[lk] = seen_req
    _collect_deduped_active_records(ledger)
    for qid in set(req_by_list["history_records"]) & set(req_by_list["reservations"]):
        hr, hst = req_by_list["history_records"][qid]
        rr, rst = req_by_list["reservations"][qid]
        hrid, rrid = _norm_nonempty_id(hr.get("reservation_id")), _norm_nonempty_id(rr.get("reservation_id"))
        if hrid and rrid and hrid != rrid:
            raise BgmKitError("INVALID_LEDGER", f"Conflicting reservation_id for request_id={qid!r}: {hrid!r} vs {rrid!r}.")
        _validate_same_res_id_rows(hr, hst, rr, rst, hrid or rrid or qid)
    return ledger


def _load_existing_ledger(ledger_path: Path) -> dict[str, Any]:
    try:
        raw = load_json_strict(ledger_path.read_text(encoding="utf-8"))
    except (ValueError, json.JSONDecodeError) as exc:
        raise BgmKitError("INVALID_LEDGER", f"Corrupted ledger JSON in {ledger_path.name}: {exc}") from exc
    return _ensure_ledger_shape(raw)


def _find_existing_reservation(ledger: dict[str, Any], request_id: str | None) -> dict[str, Any] | None:
    req_id = _norm_nonempty_id(request_id)
    if req_id is None:
        return None
    for lk in ("reservations", "history_records"):
        matches = [r for r in ledger.get(lk, []) if isinstance(r, dict) and _norm_nonempty_id(r.get("request_id")) == req_id]
        if len(matches) > 1:
            raise BgmKitError("INVALID_LEDGER", f"Duplicate request_id={req_id!r} in ledger {lk}.")
        if matches:
            return matches[0]
    return None


def _usage_allows_track(usage_context: str, track: dict[str, Any]) -> tuple[bool, str | None]:
    if usage_context not in USAGE_CONTEXTS:
        raise BgmKitError("INVALID_USAGE_CONTEXT", f"Unknown usage_context: {usage_context!r}")
    lic = track.get("license_class")
    if lic not in ("commercial_cleared", "organic_trending"):
        return False, f"BLOCKED_BY_LICENSE:{lic!r}_NOT_ALLOWED"
    if usage_context in ("spark_ads", "paid_ads"):
        if lic != "commercial_cleared":
            return False, f"BLOCKED_BY_LICENSE:{lic}_NOT_ALLOWED_FOR_{usage_context.upper()}"
        return (True, None) if track.get("spark_ads_eligible") is True else (False, "BLOCKED_NOT_SPARK_ADS_ELIGIBLE")
    if usage_context == "commercial_organic" and lic != "commercial_cleared":
        return False, f"BLOCKED_BY_LICENSE:{lic}_NOT_ALLOWED_FOR_COMMERCIAL_ORGANIC"
    return True, None


def _check_track_live_eligibility(track: dict[str, Any], *, usage_context: str, now: dt.datetime, freshness_hours: float, include_holiday: bool = False, include_review_required: bool = False) -> tuple[bool, str | None]:
    tier = _parse_strict_tier(track.get("tier"))
    if tier is None:
        return False, "INVALID_TIER"
    status = str(track.get("status", "active"))
    if status in ("quarantined", "review_required", "expired"):
        return False, f"STATUS_{status.upper()}"
    if (track.get("is_holiday") is True or status == "excluded_holiday") and not include_holiday:
        return False, "EXCLUDED_HOLIDAY"
    fresh, _, ferr = _is_track_fresh(track, now, freshness_hours)
    if not fresh and tier == 1:
        return False, ferr or "STALE_TIER1"
    qa = track.get("qa_metrics") if isinstance(track.get("qa_metrics"), dict) else {}
    for qk, lim, err_code in (("mono_fold_loss_db", MONO_FOLD_BLOCK_DB, "QUARANTINED_MONO_FOLD_LOSS"), ("lr_correlation", STEREO_MONO_COPY_FAIL, "QUARANTINED_MONO_COPY")):
        if (qv := qa.get(qk)) is not None:
            if not _is_finite_num(qv):
                return False, "QUARANTINED_INVALID_QA_METRIC"
            if float(qv) > lim:
                return False, err_code
    pt = qa.get("pure_tone_ratio")
    if pt is not None and not _is_finite_num(pt):
        return False, "QUARANTINED_INVALID_QA_METRIC"
    needs_rev = (_is_finite_num(pt) and float(pt) >= PURE_TONE_REVIEW_THRESHOLD) or (qa.get("short_beep_detected") is True)
    if needs_rev and (usage_context in ("spark_ads", "paid_ads") or not include_review_required):
        return False, "QUARANTINED_AUDIO_QA_REVIEW_REQUIRED"
    ok_u, lic_r = _usage_allows_track(usage_context, track)
    return (True, None) if ok_u else (False, lic_r or "LICENSE_BLOCKED")


def _record_eligible_for_organic_pair(rec: dict[str, Any]) -> bool:
    return str(rec.get("usage_context") or "").strip() == "organic_direct_mix" and str(rec.get("license_class") or "").strip() == "commercial_cleared"


def _mutual_pair_proofs(rec_a: dict[str, Any], rec_b: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    if not (_record_eligible_for_organic_pair(rec_a) and _record_eligible_for_organic_pair(rec_b) and _records_same_exact_audio(rec_a, rec_b)):
        return None
    acct_a, acct_b = canonicalize_account_id(str(rec_a.get("account_id", ""))), canonicalize_account_id(str(rec_b.get("account_id", "")))
    if acct_a == acct_b:
        return None
    try:
        pp_a, pp_b = _normalize_pair_proof(rec_a.get("pair_proof"), acct_a), _normalize_pair_proof(rec_b.get("pair_proof"), acct_b)
    except BgmKitError:
        return None
    if not pp_a or not pp_b or pp_a["paired_account_id"] != acct_b or pp_b["paired_account_id"] != acct_a:
        return None
    if pp_a["account_platform"] != pp_b["paired_account_platform"] or pp_a["paired_account_platform"] != pp_b["account_platform"]:
        return None
    return pp_a, pp_b


def _records_are_direct_pair(rec_a: dict[str, Any], rec_b: dict[str, Any]) -> bool:
    pair = _mutual_pair_proofs(rec_a, rec_b)
    return bool(pair and pair[0].get("video_sha256") and pair[0].get("video_sha256") == pair[1].get("video_sha256"))


def _records_share_pair_link(rec_a: dict[str, Any], rec_b: dict[str, Any]) -> bool:
    pair = _mutual_pair_proofs(rec_a, rec_b)
    if not pair:
        return False
    if pair[0].get("video_sha256") and pair[0].get("video_sha256") == pair[1].get("video_sha256"):
        return True
    ra, rb = _norm_nonempty_id(rec_a.get("reservation_id")), _norm_nonempty_id(rec_b.get("reservation_id"))
    pa, pb = _norm_nonempty_id(rec_a.get("paired_reservation_id")), _norm_nonempty_id(rec_b.get("paired_reservation_id"))
    return bool((ra is not None and pb == ra) or (rb is not None and pa == rb))


def _count_weekly_slots(records: list[dict[str, Any]]) -> int:
    by_acct: dict[str, list[dict[str, Any]]] = {}
    for rec in records:
        acct = canonicalize_account_id(str(rec["account_id"])) if rec.get("account_id") else f"__ANON_{id(rec)}"
        by_acct.setdefault(acct, []).append(rec)
    accts, paired, pairs = sorted(by_acct), set(), 0
    for i, a in enumerate(accts):
        if a in paired:
            continue
        for b in accts[i + 1 :]:
            if b not in paired and any(_records_are_direct_pair(ra, rb) for ra in by_acct[a] for rb in by_acct[b]):
                paired.update((a, b))
                pairs += 1
                break
    return len(accts) - pairs


def _match_partner_pair_record(partner_records: list[dict[str, Any]], all_matching: list[dict[str, Any]], account_id: str, pair_proof: dict[str, Any], *, target_audio: dict[str, Any], require_hash: bool) -> tuple[bool, str, str | None]:
    partner_acct = pair_proof["paired_account_id"]
    for rec in all_matching:
        if rec.get("account_id") and canonicalize_account_id(str(rec["account_id"])) not in (account_id, partner_acct):
            if any(_records_share_pair_link(prec, rec) for prec in partner_records):
                return False, "PAIR_PROOF_NON_TRANSITIVE", None
    last_reason = "PARTNER_MISSING_PAIR_PROOF"
    for prec in partner_records:
        if not _records_same_exact_audio(target_audio, prec):
            last_reason = "PAIR_PROOF_TRACK_MISMATCH"
            continue
        if not _record_eligible_for_organic_pair(prec):
            last_reason = "PAIR_PROOF_USAGE_INELIGIBLE"
            continue
        if prec.get("pair_proof") is None:
            last_reason = "PARTNER_MISSING_PAIR_PROOF"
            continue
        try:
            norm_pp = _normalize_pair_proof(prec["pair_proof"], partner_acct)
        except BgmKitError:
            last_reason = "INVALID_PAIR_PROOF"
            continue
        if not norm_pp or norm_pp["paired_account_id"] != account_id or norm_pp["account_platform"] != pair_proof["paired_account_platform"] or norm_pp["paired_account_platform"] != pair_proof["account_platform"]:
            last_reason = "PAIR_PROOF_MISMATCH"
            continue
        req_sha, rec_sha = pair_proof.get("video_sha256"), norm_pp.get("video_sha256")
        if req_sha and rec_sha and req_sha != rec_sha:
            last_reason = "PAIR_PROOF_HASH_MISMATCH"
            continue
        prec_rid = _norm_nonempty_id(prec.get("reservation_id"))
        if require_hash:
            if not (req_sha and rec_sha):
                last_reason = "PAIR_PROOF_UNVERIFIED"
                continue
            return True, "verified", prec_rid
        if prec_rid is None:
            last_reason = "PAIR_PROOF_UNVERIFIED"
            continue
        return True, ("verified" if (req_sha and rec_sha and req_sha == rec_sha) else "pending_video_hash"), prec_rid
    return False, last_reason, None


def _evaluate_track_policy(track: dict[str, Any], active_records: list[dict[str, Any]], *, account_id: str, usage_context: str, now: dt.datetime, cooldown_hours: float, max_weekly: int, pair_proof: dict[str, Any] | None, commit: bool) -> tuple[bool, str | None, dict[str, Any]]:
    tr_keys = _extract_identity_keys(track)
    matching = [rec for rec in active_records if _identities_match(tr_keys, _extract_identity_keys(rec))]
    cross: list[dict[str, Any]] = []
    for rec in matching:
        if (canonicalize_account_id(str(rec["account_id"])) if rec.get("account_id") else "") == account_id:
            return False, "SAME_ACCOUNT_USED", {}
        cross.append(rec)

    weekly, cooldown = [], []
    for rec in cross:
        ts_raw = rec.get("updated_at") or rec.get("created_at") or rec.get("used_at") or rec.get("reserved_at")
        if not ts_raw:
            return False, "CROSS_ACCOUNT_COOLDOWN", {}
        try:
            age_h = (now - parse_tz_timestamp(str(ts_raw), field_name="ledger_timestamp")).total_seconds() / 3600.0
        except BgmKitError:
            return False, "CROSS_ACCOUNT_COOLDOWN", {}
        if not math.isfinite(age_h) or age_h < 0.0:
            return False, "CROSS_ACCOUNT_COOLDOWN", {}
        if age_h < WEEKLY_WINDOW_HOURS:
            weekly.append(rec)
        if age_h < cooldown_hours:
            cooldown.append(rec)

    has_paid_cd = any(str(r.get("usage_context") or "").strip() in ("spark_ads", "paid_ads") for r in cooldown)
    can_relax = usage_context == "organic_direct_mix" and track.get("license_class") == "commercial_cleared" and not has_paid_cd
    slots_before = _count_weekly_slots(weekly)
    if pair_proof is not None and commit and not pair_proof.get("video_sha256"):
        return False, "PAIR_PROOF_UNVERIFIED", {}

    def _ok_meta(eff_cd: float, slots: int, p_applied: bool, pp_st: str, p_rid: str | None, reason: str) -> tuple[bool, None, dict[str, Any]]:
        return True, None, {"effective_cooldown_hours": eff_cd, "weekly_slots_used": slots, "pair_exemption_applied": p_applied, "pair_proof_status": pp_st, "paired_reservation_id": p_rid, "decision_reason": reason}

    pp_default = "not_applicable" if pair_proof is None else ("verified" if pair_proof.get("video_sha256") else "pending_video_hash")
    if can_relax and max_weekly in (2, 3):
        if pair_proof is not None:
            pw = [r for r in weekly if r.get("account_id") and canonicalize_account_id(str(r["account_id"])) == pair_proof["paired_account_id"]]
            if pw:
                ok_p, st_err, p_rid = _match_partner_pair_record(pw, weekly, account_id, pair_proof, target_audio=track, require_hash=commit)
                if not ok_p and st_err in _HARD_PAIR_ERRORS:
                    return False, st_err, {}
                if ok_p and slots_before <= max_weekly:
                    return _ok_meta(WEEKLY_WINDOW_HOURS, slots_before, True, st_err, p_rid, "PAIR_EXEMPTION_VERIFIED" if st_err == "verified" else "PAIR_EXEMPTION_INTENT_PENDING_HASH")
        if slots_before < max_weekly:
            return _ok_meta(WEEKLY_WINDOW_HOURS, slots_before + 1, False, pp_default, None, "WEEKLY_ORGANIC_SLOT_ALLOCATED")
        return False, "CROSS_ACCOUNT_COOLDOWN", {}

    if not cooldown:
        return _ok_meta(cooldown_hours, slots_before + 1, False, pp_default, None, "DEFAULT_336H_COOLDOWN_CLEAR")
    if can_relax and pair_proof is not None:
        other_accts = {canonicalize_account_id(str(r["account_id"])) for r in cooldown if r.get("account_id")}
        if other_accts == {pair_proof["paired_account_id"]}:
            ok_p, st_err, p_rid = _match_partner_pair_record(cooldown, matching, account_id, pair_proof, target_audio=track, require_hash=commit)
            if ok_p:
                return _ok_meta(cooldown_hours, max(1, slots_before), True, st_err, p_rid, "PAIR_EXEMPTION_VERIFIED" if st_err == "verified" else "PAIR_EXEMPTION_INTENT_PENDING_HASH")
            if st_err in _HARD_PAIR_ERRORS:
                return False, st_err, {}
    return False, "CROSS_ACCOUNT_COOLDOWN", {}


def _verify_transition_invariants_locked(ledger: dict[str, Any], target_row: dict[str, Any], *, target_status: str, now: dt.datetime, catalog: dict[str, Any] | None = None, video_sha256: str | None = None) -> None:
    if target_status not in ("committed", "published"):
        return
    if catalog is None:
        raise BgmKitError("CATALOG_REQUIRED", f"Live --catalog is required to transition a reservation to {target_status!r}.")
    if not isinstance(catalog, dict) or not isinstance(catalog.get("tracks"), list):
        raise BgmKitError("INVALID_CATALOG", "Catalog must be a JSON object containing a 'tracks' list.")

    acct = canonicalize_account_id(str(target_row.get("account_id", "")))
    usage = str(target_row.get("usage_context") or "organic_direct_mix").strip()
    if usage not in USAGE_CONTEXTS:
        raise BgmKitError("INVALID_USAGE_CONTEXT", f"Unknown usage_context: {usage!r}")
    fh = min(float(_require_finite_number(catalog.get("freshness_window_hours", FRESHNESS_WINDOW_HOURS), field_name="freshness_window_hours", error_code="INVALID_FRESHNESS", allow_zero=False)), FRESHNESS_WINDOW_HOURS)
    matched_tr = _locate_exact_catalog_track(catalog, target_row)
    ok_live, live_reason = _check_track_live_eligibility(matched_tr, usage_context=usage, now=now, freshness_hours=fh)
    if not ok_live:
        raise BgmKitError("RESERVATION_ELIGIBILITY_REVOKED", f"Live catalog eligibility failed: {live_reason}")

    live_lic = str(matched_tr.get("license_class") or "").strip()
    if usage in ("spark_ads", "paid_ads") and (live_lic != "commercial_cleared" or matched_tr.get("spark_ads_eligible") is not True):
        raise BgmKitError("RESERVATION_ELIGIBILITY_REVOKED", f"Cannot transition {usage} reservation without commercial_cleared and spark_ads_eligible=true.")
    if usage == "commercial_organic" and live_lic != "commercial_cleared":
        raise BgmKitError("RESERVATION_ELIGIBILITY_REVOKED", f"Cannot transition commercial_organic reservation with license_class={live_lic!r}.")
    if usage == "organic_direct_mix" and live_lic == "organic_trending" and not (isinstance(target_row.get("clean_mix_path"), str) and target_row["clean_mix_path"].strip()):
        raise BgmKitError("CLEAN_MIX_PATH_REQUIRED", "Cannot transition organic_trending reservation without clean_mix_path.")

    working_pp = _normalize_pair_proof(target_row.get("pair_proof"), acct, error_code="INVALID_PAIR_PROOF") if target_row.get("pair_proof") is not None else None
    if video_sha256 is not None:
        if not isinstance(video_sha256, str) or not SHA256_HEX_RE.match(video_sha256.strip().lower()):
            raise BgmKitError("INVALID_PAIR_PROOF", f"video_sha256 must be a 64-char hex string (got {video_sha256!r}).")
        cleaned_vsha = video_sha256.strip().lower()
        if working_pp is None:
            raise BgmKitError("INVALID_PAIR_PROOF", "video_sha256 supplied for reservation without pair_proof.")
        if working_pp.get("video_sha256") and str(working_pp["video_sha256"]).strip().lower() != cleaned_vsha:
            raise BgmKitError("PAIR_PROOF_HASH_MISMATCH", "Supplied video_sha256 conflicts with existing reservation pair_proof.")
        working_pp = {**working_pp, "video_sha256": cleaned_vsha}

    other_active = [r for r in _collect_deduped_active_records(ledger) if not _is_same_ledger_record(r, target_row)]
    target_res_id = _norm_nonempty_id(target_row.get("reservation_id"))

    if target_row.get("pair_exemption_applied") is True or target_row.get("pair_proof_status") == "pending_video_hash":
        if working_pp is None or not working_pp.get("video_sha256"):
            raise BgmKitError("PAIR_PROOF_UNVERIFIED", "Pair-exempted reservation requires a verified 64-char video_sha256 before commit/publish.")
        if target_row.get("pair_exemption_applied") is True:
            if usage != "organic_direct_mix" or live_lic != "commercial_cleared":
                raise BgmKitError("PAIR_PROOF_USAGE_INELIGIBLE", "Pair-exempted commit requires organic_direct_mix with a commercial_cleared track.")
            p_acct = working_pp["paired_account_id"]
            exp_prid = _norm_nonempty_id(target_row.get("paired_reservation_id"))
            if exp_prid is None:
                raise BgmKitError("PAIR_PROOF_UNVERIFIED", "Pair-exempted reservation is missing bound paired_reservation_id.")
            bound = [r for r in other_active if _norm_nonempty_id(r.get("reservation_id")) == exp_prid]
            if not bound:
                raise BgmKitError("PAIR_PROOF_UNVERIFIED", f"Bound partner reservation {exp_prid!r} for {p_acct} not found or released.")
            if canonicalize_account_id(str(bound[0].get("account_id", ""))) != p_acct:
                raise BgmKitError("PAIR_PROOF_MISMATCH", f"Bound partner reservation {exp_prid!r} does not belong to {p_acct}.")
            ok_p, st_err, _ = _match_partner_pair_record([bound[0]], other_active, acct, working_pp, target_audio=matched_tr, require_hash=True)
            if not ok_p:
                raise BgmKitError(st_err, f"Paired commit verification failed: {st_err}")

    max_weekly = _require_max_weekly(target_row.get("max_organic_accounts_per_week") if target_row.get("max_organic_accounts_per_week") is not None else ledger.get("max_organic_accounts_per_week", 1), error_code="INVALID_LEDGER")
    raw_cd = target_row.get("requested_cooldown_hours")
    if raw_cd is None:
        ecd = target_row.get("effective_cooldown_hours")
        raw_cd = float(ecd) if (_is_finite_num(ecd) and float(ecd) >= DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS) else ledger.get("cross_account_cooldown_hours", DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS)
    cd_h = _require_finite_number(raw_cd, field_name="cross_account_cooldown_hours", error_code="INVALID_COOLDOWN", allow_zero=True)
    assert cd_h is not None
    if cd_h < DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS:
        raise BgmKitError("INVALID_COOLDOWN", f"cross_account_cooldown_hours must be >= {DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS}h (got {cd_h}h).")

    filtered_other: list[dict[str, Any]] = []
    for r in other_active:
        is_follower = (
            target_row.get("pair_exemption_applied") is not True and working_pp is not None and target_res_id is not None
            and r.get("pair_exemption_applied") is True and _norm_nonempty_id(r.get("paired_reservation_id")) == target_res_id
            and str(r.get("status", "")).lower() == "reserved" and r.get("account_id")
            and canonicalize_account_id(str(r["account_id"])) == working_pp["paired_account_id"]
            and _record_eligible_for_organic_pair(r) and _records_same_exact_audio(matched_tr, r)
        )
        if is_follower:
            try:
                fpp = _normalize_pair_proof(r.get("pair_proof"), working_pp["paired_account_id"])
            except BgmKitError:
                fpp = None
            if fpp and fpp["paired_account_id"] == acct and fpp["account_platform"] == working_pp["paired_account_platform"] and fpp["paired_account_platform"] == working_pp["account_platform"]:
                if fpp.get("video_sha256") and working_pp.get("video_sha256") and fpp["video_sha256"] != working_pp["video_sha256"]:
                    raise BgmKitError("PAIR_PROOF_HASH_MISMATCH", "Primary commit video_sha256 conflicts with bound follower reservation.")
                continue
        filtered_other.append(r)

    ok_pol, pol_r, _ = _evaluate_track_policy(matched_tr, filtered_other, account_id=acct, usage_context=usage, now=now, cooldown_hours=cd_h, max_weekly=max_weekly, pair_proof=working_pp, commit=True)
    if not ok_pol:
        raise BgmKitError(pol_r or "CROSS_ACCOUNT_COOLDOWN", f"Transition to {target_status!r} failed current window/policy re-check: {pol_r}.")
    if working_pp is not None:
        target_row["pair_proof"] = working_pp
        if working_pp.get("video_sha256"):
            target_row["pair_proof_status"] = "verified"


def _apply_transition_locked(ledger: dict[str, Any], *, reservation_id: str | None = None, request_id: str | None = None, account_id: str | None = None, target_status: str, now: dt.datetime, catalog: dict[str, Any] | None = None, video_sha256: str | None = None) -> dict[str, Any]:
    if target_status not in ("committed", "published", "released"):
        raise BgmKitError("INVALID_STATUS", f"Invalid target_status: {target_status!r}")
    n_res, n_req = _norm_nonempty_id(reservation_id), _norm_nonempty_id(request_id)
    if n_res is None and n_req is None:
        raise BgmKitError("INVALID_REQUEST", "Provide non-empty reservation_id or request_id for transition.")
    res_m = [r for r in ledger.get("reservations", []) if isinstance(r, dict) and n_res is not None and _norm_nonempty_id(r.get("reservation_id")) == n_res]
    req_m = [r for r in ledger.get("reservations", []) if isinstance(r, dict) and n_req is not None and _norm_nonempty_id(r.get("request_id")) == n_req]
    if len(res_m) > 1:
        raise BgmKitError("INVALID_LEDGER", f"Duplicate reservation_id={n_res!r} in ledger reservations.")
    if len(req_m) > 1:
        raise BgmKitError("INVALID_LEDGER", f"Duplicate request_id={n_req!r} in ledger reservations.")
    by_res, by_req = (res_m[0] if res_m else None), (req_m[0] if req_m else None)
    if n_res is not None and n_req is not None:
        if by_res is None or by_req is None or by_res is not by_req:
            raise BgmKitError("RESERVATION_ID_CONFLICT", f"reservation_id={n_res!r} and request_id={n_req!r} do not match the same record.")
        target_row = by_res
    else:
        target_row = by_res if n_res is not None else by_req
    if target_row is None:
        raise BgmKitError("RESERVATION_NOT_FOUND", f"Reservation not found (reservation_id={reservation_id!r}, request_id={request_id!r}).")
    if account_id is not None and canonicalize_account_id(account_id) != canonicalize_account_id(str(target_row.get("account_id", ""))):
        raise BgmKitError("RESERVATION_ID_CONFLICT", f"account_id={canonicalize_account_id(account_id)!r} does not match reservation account.")

    cur_st = str(target_row.get("status", "reserved")).lower()
    if cur_st != target_status and target_status not in _ALLOWED_TRANSITIONS.get(cur_st, set()):
        raise BgmKitError("INVALID_TRANSITION", f"Cannot transition reservation {target_row.get('reservation_id')} from {cur_st!r} to {target_status!r}.")
    _verify_transition_invariants_locked(ledger, target_row, target_status=target_status, now=now, catalog=catalog, video_sha256=video_sha256)
    if cur_st == target_status:
        return dict(target_row)

    target_row["status"], target_row["updated_at"] = target_status, format_utc(now)
    rid, qid = _norm_nonempty_id(target_row.get("reservation_id")), _norm_nonempty_id(target_row.get("request_id"))
    if rid is not None:
        hm = [h for h in ledger["history_records"] if isinstance(h, dict) and _norm_nonempty_id(h.get("reservation_id")) == rid]
    elif qid is not None:
        hm = [h for h in ledger["history_records"] if isinstance(h, dict) and _norm_nonempty_id(h.get("reservation_id")) is None and _norm_nonempty_id(h.get("request_id")) == qid]
    else:
        hm = []
    if len(hm) > 1:
        raise BgmKitError("INVALID_LEDGER", f"Duplicate history_records entries for {rid or qid!r}.")
    if hm:
        hm[0].update(target_row)
    elif target_status in ("committed", "published"):
        ledger["history_records"].append(dict(target_row))
    return dict(target_row)


def _select_candidate_locked(catalog: dict[str, Any], ledger: dict[str, Any], req: dict[str, Any], *, now: dt.datetime, pending_records: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    if not req.get("account_id"):
        raise BgmKitError("INVALID_REQUEST", "Missing required field: account_id")
    account_id = canonicalize_account_id(str(req["account_id"]))
    usage_context = str(req.get("usage_context") or "organic_direct_mix").strip()
    if usage_context not in USAGE_CONTEXTS:
        raise BgmKitError("INVALID_USAGE_CONTEXT", f"Unknown usage_context: {usage_context!r}")
    raw_cd = req["cross_account_cooldown_hours"] if req.get("cross_account_cooldown_hours") is not None else ledger.get("cross_account_cooldown_hours", DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS)
    cooldown_hours = _require_finite_number(raw_cd, field_name="cross_account_cooldown_hours", error_code="INVALID_COOLDOWN", allow_zero=True)
    assert cooldown_hours is not None
    if cooldown_hours < DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS:
        raise BgmKitError("INVALID_COOLDOWN", f"cross_account_cooldown_hours must be >= {DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS}h (got {cooldown_hours}h).")
    if "allow_short_cooldown_for_test" in req:
        raise BgmKitError("INVALID_REQUEST", "allow_short_cooldown_for_test backdoor is removed; inject test clock instead.")

    if req.get("max_organic_accounts_per_week") is not None:
        max_weekly = _require_max_weekly(req["max_organic_accounts_per_week"])
    elif ledger.get("max_organic_accounts_per_week") is not None:
        max_weekly = _require_max_weekly(ledger["max_organic_accounts_per_week"], error_code="INVALID_LEDGER")
    else:
        max_weekly = 1

    raw_fh = _require_finite_number(catalog["freshness_window_hours"], field_name="freshness_window_hours", error_code="INVALID_FRESHNESS", allow_zero=False) if catalog.get("freshness_window_hours") is not None else FRESHNESS_WINDOW_HOURS
    assert raw_fh is not None
    freshness_hours = min(raw_fh, FRESHNESS_WINDOW_HOURS)

    offset_sec = _require_finite_number(req.get("offset_sec", 0.0), field_name="offset_sec", error_code="OFFSET_OUT_OF_RANGE", allow_zero=True) if req.get("offset_sec") is not None else 0.0
    assert offset_sec is not None
    target_dur = _require_finite_number(req.get("target_duration_sec"), field_name="target_duration_sec", error_code="OFFSET_OUT_OF_RANGE", allow_zero=False, allow_none=True)
    allow_loop = bool(_require_bool(req.get("allow_loop"), field_name="allow_loop", default=False))
    include_holiday = bool(_require_bool(req.get("include_holiday"), field_name="include_holiday", default=False))
    include_review = bool(_require_bool(req.get("include_review_required"), field_name="include_review_required", default=False))
    tier_filter = None
    if req.get("tier") is not None:
        tier_filter = _parse_strict_tier(req["tier"])
        if tier_filter is None:
            raise BgmKitError("INVALID_REQUEST", f"tier filter must be integer 1, 2, or 3 (got {req['tier']!r}).")
    role_filter = req.get("role")
    track_id_filter = str(req.get("track_id") or "").strip() or None
    mood_filter = str(req.get("mood") or "").strip().lower() or None
    has_vocals_filter = _require_bool(req.get("has_vocals"), field_name="has_vocals", allow_none=True)
    seed = req.get("seed")
    reserve = bool(_require_bool(req.get("reserve"), field_name="reserve", default=False))
    commit = bool(_require_bool(req.get("commit"), field_name="commit", default=False))
    clean_mix_path = req.get("clean_mix_path")
    pair_proof = _normalize_pair_proof(req.get("pair_proof"), account_id)

    request_id = _norm_nonempty_id(req.get("request_id"))
    if request_id and (existing := _find_existing_reservation(ledger, request_id)) is not None:
        ex_st = str(existing.get("status", "reserved")).lower()
        if ex_st == "released":
            raise BgmKitError("REQUEST_ID_RELEASED", f"request_id {request_id!r} was already released and cannot be replayed.")
        ex_acct = canonicalize_account_id(str(existing.get("account_id", "")))
        ex_req_cd = float(existing["requested_cooldown_hours"]) if existing.get("requested_cooldown_hours") is not None else (
            float(existing["effective_cooldown_hours"]) if (existing.get("effective_cooldown_hours") is not None and float(existing["effective_cooldown_hours"]) >= DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS) else float(ledger.get("cross_account_cooldown_hours", DEFAULT_CROSS_ACCOUNT_COOLDOWN_HOURS))
        )
        ex_dur = existing.get("target_duration_sec")
        ex_cm = existing.get("clean_mix_path")
        conflicts = (
            (ex_acct != account_id or str(existing.get("usage_context", "")) != usage_context, "account/usage"),
            (bool(track_id_filter and track_id_filter != str(existing.get("track_id") or "").strip()), "track_id"),
            (abs(float(existing.get("offset_sec", 0.0) or 0.0) - offset_sec) > 1e-6, "offset_sec"),
            ((ex_dur is None) != (target_dur is None) or (ex_dur is not None and target_dur is not None and abs(float(ex_dur) - target_dur) > 1e-6), "target_duration_sec"),
            (max_weekly != existing.get("max_organic_accounts_per_week", 1), "max_organic_accounts_per_week"),
            (abs(ex_req_cd - cooldown_hours) > 1e-6, "cooldown"),
            (isinstance(ex_cm, str) and bool(ex_cm.strip()) and isinstance(clean_mix_path, str) and bool(clean_mix_path.strip()) and ex_cm.strip() != clean_mix_path.strip(), "clean_mix_path"),
        )
        for bad, lbl in conflicts:
            if bad:
                raise BgmKitError("REQUEST_ID_CONFLICT", f"request_id {request_id!r} {lbl} conflict.")
        ex_pp = _normalize_pair_proof(existing.get("pair_proof"), ex_acct) if existing.get("pair_proof") is not None else None
        if (ex_pp is None) != (pair_proof is None):
            raise BgmKitError("REQUEST_ID_CONFLICT", f"request_id {request_id!r} pair_proof presence conflict.")
        supplied_vsha: str | None = None
        if ex_pp is not None and pair_proof is not None:
            for pk in ("paired_account_id", "account_platform", "paired_account_platform"):
                if ex_pp[pk] != pair_proof[pk]:
                    raise BgmKitError("REQUEST_ID_CONFLICT", f"request_id {request_id!r} pair_proof.{pk} conflict.")
            if ex_pp.get("video_sha256") and pair_proof.get("video_sha256") and ex_pp["video_sha256"] != pair_proof["video_sha256"]:
                raise BgmKitError("REQUEST_ID_CONFLICT", f"request_id {request_id!r} pair_proof.video_sha256 conflict.")
            if ex_pp.get("video_sha256") and not pair_proof.get("video_sha256"):
                raise BgmKitError("REQUEST_ID_CONFLICT", f"request_id {request_id!r} cannot clear verified pair_proof.video_sha256.")
            if not ex_pp.get("video_sha256") and pair_proof.get("video_sha256"):
                supplied_vsha = pair_proof["video_sha256"]

        mtr = _locate_exact_catalog_track(catalog, existing)
        exp_eff_cd = WEEKLY_WINDOW_HOURS if (usage_context == "organic_direct_mix" and mtr.get("license_class") == "commercial_cleared" and max_weekly in (2, 3)) else cooldown_hours
        if existing.get("effective_cooldown_hours") is not None and abs(float(existing["effective_cooldown_hours"]) - exp_eff_cd) > 1e-6:
            raise BgmKitError("REQUEST_ID_CONFLICT", f"request_id {request_id!r} effective cooldown policy conflict.")
        if (tier_filter is not None and _parse_strict_tier(mtr.get("tier")) != tier_filter) or (role_filter is not None and mtr.get("role") != role_filter) or (has_vocals_filter is not None and bool(mtr.get("has_vocals", False)) != bool(has_vocals_filter)):
            raise BgmKitError("REQUEST_ID_CONFLICT", f"request_id {request_id!r} filter conflict.")
        ok_live, live_r = _check_track_live_eligibility(mtr, usage_context=usage_context, now=now, freshness_hours=freshness_hours, include_holiday=include_holiday, include_review_required=include_review)
        if not ok_live:
            raise BgmKitError("RESERVATION_ELIGIBILITY_REVOKED", f"Reservation {request_id!r} failed live catalog eligibility: {live_r}")
        if _is_finite_num(mtr.get("duration_sec")) and float(mtr["duration_sec"]) > 0:
            validate_offset_and_duration(float(mtr["duration_sec"]), offset_sec, target_dur, allow_loop=allow_loop)
        if mtr.get("license_class") == "organic_trending" and usage_context == "organic_direct_mix" and not (isinstance(ex_cm, str) and ex_cm.strip()):
            raise BgmKitError("CLEAN_MIX_PATH_REQUIRED", f"Existing organic_trending reservation {request_id!r} is missing required clean_mix_path.")
        if commit and ex_st == "reserved":
            rid_e = _norm_nonempty_id(existing.get("reservation_id"))
            updated = _apply_transition_locked(ledger, reservation_id=rid_e, request_id=None if rid_e else request_id, target_status="committed", now=now, catalog=catalog, video_sha256=supplied_vsha)
            return {"idempotent_replay": True, "transitioned_to": "committed", "reservation": updated}
        return {"idempotent_replay": True, "reservation": existing}

    tracks = catalog.get("tracks")
    if not isinstance(tracks, list) or not tracks:
        raise BgmKitError("EMPTY_CATALOG", "Catalog contains no tracks (hardcoded defaults are forbidden).")

    active_records = _collect_deduped_active_records(ledger, pending_records)
    candidates: list[tuple[dict[str, Any], float, dict[str, Any]]] = []
    rejections: dict[str, int] = {}

    def _rej(r: str) -> None:
        rejections[r] = rejections.get(r, 0) + 1

    for tr in tracks:
        if not isinstance(tr, dict):
            continue
        tid = str(tr.get("track_id", "")).strip()
        if not tid:
            _rej("MISSING_TRACK_ID")
            continue
        if track_id_filter is not None and tid != track_id_filter:
            _rej("TRACK_ID_MISMATCH")
            continue
        if tier_filter is not None and _parse_strict_tier(tr.get("tier")) != tier_filter:
            _rej("TIER_MISMATCH")
            continue
        if role_filter is not None and tr.get("role") != role_filter:
            _rej("ROLE_MISMATCH")
            continue
        if has_vocals_filter is not None and bool(tr.get("has_vocals", False)) != bool(has_vocals_filter):
            _rej("VOCAL_FILTER_MISMATCH")
            continue
        if mood_filter and mood_filter not in [str(t).strip().lower() for t in (tr.get("mood_tags") or [])]:
            _rej("MOOD_MISMATCH")
            continue
        ok_live, lr = _check_track_live_eligibility(tr, usage_context=usage_context, now=now, freshness_hours=freshness_hours, include_holiday=include_holiday, include_review_required=include_review)
        if not ok_live:
            _rej(lr or "ELIGIBILITY_BLOCKED")
            continue
        ok_pol, pr, pmeta = _evaluate_track_policy(tr, active_records, account_id=account_id, usage_context=usage_context, now=now, cooldown_hours=cooldown_hours, max_weekly=max_weekly, pair_proof=pair_proof, commit=commit)
        if not ok_pol:
            _rej(pr or "CROSS_ACCOUNT_COOLDOWN")
            continue
        if (dur := tr.get("duration_sec")) is not None:
            if not _is_finite_num(dur) or float(dur) <= 0:
                _rej("INVALID_TRACK_DURATION")
                continue
            try:
                validate_offset_and_duration(float(dur), offset_sec, target_dur, allow_loop=allow_loop)
            except BgmKitError:
                _rej("OFFSET_OUT_OF_RANGE")
                continue
        tv = _parse_strict_tier(tr.get("tier"))
        if tv is None:
            _rej("INVALID_TIER")
            continue
        candidates.append((tr, {1: 1.5, 2: 1.2, 3: 1.0}[tv], pmeta))

    if not candidates:
        pool_f = {"TRACK_ID_MISMATCH", "TIER_MISMATCH", "ROLE_MISMATCH", "MOOD_MISMATCH", "VOCAL_FILTER_MISMATCH", "EXCLUDED_HOLIDAY", "STATUS_QUARANTINED", "STATUS_REVIEW_REQUIRED", "STATUS_EXPIRED", "QUARANTINED_MONO_FOLD_LOSS", "QUARANTINED_MONO_COPY", "QUARANTINED_INVALID_QA_METRIC", "QUARANTINED_AUDIO_QA_REVIEW_REQUIRED"}
        non_f = set(rejections) - pool_f
        if non_f == {"OFFSET_OUT_OF_RANGE"}:
            raise BgmKitError("OFFSET_OUT_OF_RANGE", "All otherwise eligible tracks failed offset/duration bounds check.", {"account_id": account_id, "offset_sec": offset_sec, "target_duration_sec": target_dur})
        for pe in _HARD_PAIR_ERRORS:
            if non_f == {pe}:
                raise BgmKitError(pe, f"Track selection rejected by pair proof rule: {pe}.", {"account_id": account_id, "rejections": rejections})
        raise BgmKitError("NO_ELIGIBLE_TRACK", f"No eligible track found for account {account_id} under usage={usage_context}.", {"account_id": account_id, "usage_context": usage_context, "rejections": rejections})

    candidates.sort(key=lambda x: str(x[0].get("track_id", "")))
    draw = random.Random(seed).random() * sum(w for _, w, _ in candidates)
    chosen, _, cmeta = candidates[-1]
    acc = 0.0
    for tr, w, pm in candidates:
        acc += w
        if draw <= acc:
            chosen, cmeta = tr, pm
            break

    lic = str(chosen.get("license_class"))
    is_ot = lic == "organic_trending"
    if is_ot and usage_context == "organic_direct_mix" and not (isinstance(clean_mix_path, str) and clean_mix_path.strip()):
        raise BgmKitError("CLEAN_MIX_PATH_REQUIRED", "Picking an organic_trending track for organic_direct_mix requires a non-empty clean_mix_path.", {"track_id": str(chosen["track_id"])})

    now_str = format_utc(now)
    id_toks, sha_n, fam_n = _extract_identity_keys(chosen)
    reservation = {
        "reservation_id": f"res_{uuid.uuid4().hex[:12]}", "request_id": request_id, "account_id": account_id,
        "track_id": str(chosen["track_id"]), "filename": str(chosen.get("filename") or "").strip() or None,
        "sha256": sha_n, "reuse_family_id": chosen.get("reuse_family_id"),
        "identity_keys": {"track_ids": sorted(id_toks), "sha256": sha_n or None, "reuse_family_id": fam_n or None},
        "status": "committed" if commit else "reserved", "usage_context": usage_context, "license_class": lic,
        "license_name": chosen.get("license_name"), "mute_risk_level": str(chosen.get("mute_risk_level") or ("medium" if is_ot else "low")),
        "spark_ads_eligible": bool(lic == "commercial_cleared" and chosen.get("spark_ads_eligible") is True),
        "clean_mix_path": clean_mix_path, "standby_commercial_track_id": chosen.get("standby_commercial_track_id") if is_ot else None,
        "offset_sec": offset_sec, "target_duration_sec": target_dur, "has_vocals": bool(chosen.get("has_vocals", False)),
        "ducking_recommendation_db": DUCKING_VOCAL_CLASH_DB if chosen.get("has_vocals") else DUCKING_INSTRUMENTAL_DB,
        "policy_version": POLICY_VERSION, "max_organic_accounts_per_week": max_weekly, "requested_cooldown_hours": cooldown_hours,
        "effective_cooldown_hours": cmeta["effective_cooldown_hours"], "weekly_slots_used": cmeta["weekly_slots_used"],
        "pair_exemption_applied": cmeta["pair_exemption_applied"], "pair_proof": pair_proof,
        "pair_proof_status": cmeta["pair_proof_status"], "paired_reservation_id": cmeta["paired_reservation_id"],
        "decision_reason": cmeta["decision_reason"], "created_at": now_str, "updated_at": now_str, "seed": seed,
    }
    if is_ot and usage_context == "organic_direct_mix":
        reservation["conversion_notice"] = "Organic direct-mix only; before Spark Ads / paid ads, reserve a commercial_cleared track, re-mix from clean_mix_path, re-run QA, and verify authorization."
    if reserve or commit:
        ledger["reservations"].append(reservation)
        if commit:
            ledger["history_records"].append(dict(reservation))
    return {"idempotent_replay": False, "track": chosen, "reservation": reservation, "candidate_pool_size": len(candidates)}


def transition_reservation(ledger_path: Path, *, reservation_id: str | None = None, request_id: str | None = None, account_id: str | None = None, target_status: str, now: dt.datetime | None = None, catalog_path: Path | None = None, video_sha256: str | None = None) -> dict[str, Any]:
    ref_now = now or utc_now()
    catalog = None
    if catalog_path is not None:
        if not catalog_path.exists():
            raise BgmKitError("FILE_NOT_FOUND", f"Catalog file not found: {catalog_path}")
        catalog = load_json_strict(catalog_path.read_text(encoding="utf-8"))
    with exclusive_file_lock(ledger_path):
        if not ledger_path.exists():
            raise BgmKitError("RESERVATION_NOT_FOUND", f"Ledger file does not exist: {ledger_path}")
        ledger = _load_existing_ledger(ledger_path)
        updated = _apply_transition_locked(ledger, reservation_id=reservation_id, request_id=request_id, account_id=account_id, target_status=target_status, now=ref_now, catalog=catalog, video_sha256=video_sha256)
        write_json_atomic(ledger_path, ledger)
    return {"ok": True, "reservation": updated}


def pick_track(catalog_path: Path, ledger_path: Path, req: dict[str, Any], *, now: dt.datetime | None = None) -> dict[str, Any]:
    ref_now = now or utc_now()
    catalog = load_json_strict(catalog_path.read_text(encoding="utf-8"))
    write_needed = bool(_require_bool(req.get("reserve"), field_name="reserve", default=False)) or bool(_require_bool(req.get("commit"), field_name="commit", default=False))
    with exclusive_file_lock(ledger_path):
        ledger = _load_existing_ledger(ledger_path) if ledger_path.exists() else _new_empty_ledger()
        res = _select_candidate_locked(catalog, ledger, req, now=ref_now)
        if (write_needed and not res["idempotent_replay"]) or res.get("transitioned_to"):
            write_json_atomic(ledger_path, ledger)
    return {"ok": True, **res}


def allocate_batch(catalog_path: Path, ledger_path: Path, requests: list[dict[str, Any]], *, now: dt.datetime | None = None, seed: int | str | None = None, commit: bool = False, dry_run: bool = False, max_organic_accounts_per_week: int | None = None) -> dict[str, Any]:
    if not isinstance(requests, list) or not requests:
        raise BgmKitError("INVALID_BATCH", "Batch requests must be a non-empty JSON list.")
    if max_organic_accounts_per_week is not None:
        _require_max_weekly(max_organic_accounts_per_week)
    ref_now = now or utc_now()
    catalog = load_json_strict(catalog_path.read_text(encoding="utf-8"))
    with exclusive_file_lock(ledger_path):
        ledger = _load_existing_ledger(ledger_path) if ledger_path.exists() else _new_empty_ledger()
        working = json.loads(json.dumps(ledger))
        results, pending = [], []
        base_rng = random.Random(seed)
        for idx, item in enumerate(requests):
            if not isinstance(item, dict):
                raise BgmKitError("INVALID_BATCH_ITEM", f"requests[{idx}] must be an object.")
            if _require_bool(item.get("reserve"), field_name=f"requests[{idx}].reserve", allow_none=True, error_code="INVALID_BATCH_ITEM") is False:
                raise BgmKitError("INVALID_BATCH_ITEM", f"requests[{idx}] cannot set reserve=false during batch allocation; omit 'reserve' or use dry_run=True.")
            ic = _require_bool(item.get("commit"), field_name=f"requests[{idx}].commit", allow_none=True, error_code="INVALID_BATCH_ITEM")
            req = {**item, "reserve": True}
            if commit:
                req["commit"] = True
            elif ic is not None:
                req["commit"] = ic
            elif dry_run:
                req["commit"] = False
            if max_organic_accounts_per_week is not None and "max_organic_accounts_per_week" not in req:
                req["max_organic_accounts_per_week"] = max_organic_accounts_per_week
            if req.get("seed") is None and seed is not None:
                req["seed"] = base_rng.randint(0, 2**31 - 1)
            out = _select_candidate_locked(catalog, working, req, now=ref_now, pending_records=pending)
            if not out["idempotent_replay"]:
                pending.append(out["reservation"])
            results.append(out["reservation"])
        if dry_run:
            return {"ok": True, "dry_run": True, "allocated_count": 0, "new_allocations": [], "planned_count": len(results), "planned_new_count": len(pending), "planned_replayed_count": len(results) - len(pending), "planned_reservations": results, "reservations": []}
        write_json_atomic(ledger_path, working)
    return {"ok": True, "dry_run": False, "allocated_count": len(results), "new_allocations": len(pending), "replayed_count": len(results) - len(pending), "reservations": results}


def _resample_channel(samples: list[float], src_sr: int, dst_sr: int) -> list[float]:
    if src_sr == dst_sr or not samples:
        return samples
    ratio, last = src_sr / dst_sr, len(samples) - 1
    out_len = max(1, int(round(len(samples) / ratio)))
    return [samples[last] if int(i * ratio) >= last else samples[int(i * ratio)] * (1.0 - (i * ratio - int(i * ratio))) + samples[int(i * ratio) + 1] * (i * ratio - int(i * ratio)) for i in range(out_len)]


def _read_wav_stdlib(path: Path) -> tuple[list[list[float]], int, str]:
    raw = path.read_bytes()
    if len(raw) < 12 or raw[:4] != b"RIFF" or raw[8:12] != b"WAVE":
        raise BgmKitError("UNSUPPORTED_AUDIO", f"Not a valid RIFF/WAVE file: {path.name}")
    pos, afmt, ch, sr, bps, data = 12, None, 0, 0, 0, b""
    while pos + 8 <= len(raw):
        cid, csz = raw[pos : pos + 4], struct.unpack_from("<I", raw, pos + 4)[0]
        cs, ce = pos + 8, pos + 8 + csz
        if cid == b"fmt " and csz >= 16:
            afmt, ch, sr, _, _, bps = struct.unpack_from("<HHIIHH", raw, cs)
        elif cid == b"data":
            data = raw[cs : min(ce, len(raw))]
        pos = ce + (csz & 1)
    if afmt is None or ch <= 0 or sr <= 0:
        with wave.open(str(path), "rb") as wf:
            ch, sr, bps, data, afmt = wf.getnchannels(), wf.getframerate(), wf.getsampwidth() * 8, wf.readframes(wf.getnframes()), 1
    if afmt == 1:
        if bps == 8:
            inter = [(b - 128) / 128.0 for b in data]
        elif bps == 16:
            inter = [v / 32768.0 for v in struct.unpack_from(f"<{len(data) // 2}h", data, 0)]
        elif bps == 24:
            inter = [((v - 0x1000000) if (v := (data[i] | (data[i + 1] << 8) | (data[i + 2] << 16))) & 0x800000 else v) / 8388608.0 for i in range(0, len(data) - 2, 3)]
        elif bps == 32:
            inter = [v / 2147483648.0 for v in struct.unpack_from(f"<{len(data) // 4}i", data, 0)]
        else:
            raise BgmKitError("UNSUPPORTED_AUDIO", f"Unsupported PCM bit depth: {bps}")
    elif afmt == 3 and bps == 32:
        inter = list(struct.unpack_from(f"<{len(data) // 4}f", data, 0))
    else:
        raise BgmKitError("UNSUPPORTED_AUDIO", f"Unsupported WAV format={afmt}, bits={bps}")
    usable = inter[: (len(inter) // ch) * ch]
    return [usable[c::ch] for c in range(ch)], int(sr), "wav_stdlib"


def _read_audio_pyav(path: Path) -> tuple[list[list[float]], int, str]:
    import av  # type: ignore
    import numpy as np  # type: ignore

    c = av.open(str(path))
    try:
        st = next((s for s in c.streams if s.type == "audio"), None)
        if st is None:
            raise BgmKitError("NO_AUDIO_STREAM", f"No audio stream found in {path.name}")
        sr, chunks = int(st.rate or ANALYSIS_SAMPLE_RATE), []
        for fr in c.decode(audio=0):
            arr = fr.to_ndarray()
            if arr.ndim == 1:
                arr = arr[np.newaxis, :]
            if fr.format.is_packed and arr.shape[0] == 1 and fr.layout.nb_channels > 1:
                arr = arr.reshape(-1, fr.layout.nb_channels).T
            arr = (arr.astype(np.float64) / max(abs(np.iinfo(arr.dtype).min), np.iinfo(arr.dtype).max)) if np.issubdtype(arr.dtype, np.integer) else arr.astype(np.float64)
            chunks.append(arr)
        if not chunks:
            raise BgmKitError("EMPTY_AUDIO", f"Decoded 0 samples from {path.name}")
        full = np.concatenate(chunks, axis=1)
        return [full[i].tolist() for i in range(full.shape[0])], sr, "pyav"
    finally:
        c.close()


def _validate_decoded_samples(channels: list[list[float]], path: Path) -> None:
    if importlib.util.find_spec("numpy") is not None:
        import numpy as np  # type: ignore

        for idx, ch in enumerate(channels):
            if ch and not bool(np.isfinite(np.asarray(ch, dtype=np.float64)).all()):
                raise BgmKitError("NON_FINITE_AUDIO_SAMPLES", f"Decoded audio contains NaN or Inf sample(s) in {path.name} channel {idx}.")
        return
    for idx, ch in enumerate(channels):
        if not all(math.isfinite(s) for s in ch):
            raise BgmKitError("NON_FINITE_AUDIO_SAMPLES", f"Decoded audio contains NaN or Inf sample(s) in {path.name} channel {idx}.")


def _read_audio_ffmpeg(path: Path, target_sr: int | None = None) -> tuple[list[list[float]], int, str]:
    ffmpeg_bin, ffprobe_bin = shutil.which("ffmpeg"), shutil.which("ffprobe")
    if not ffmpeg_bin:
        raise BgmKitError("DECODER_UNAVAILABLE", "Neither PyAV nor ffmpeg is available to decode non-WAV audio.")
    if not ffprobe_bin:
        raise BgmKitError("DECODER_UNAVAILABLE", "ffmpeg fallback requires ffprobe to preserve native sample rate and channel count.")
    pr = subprocess.run([ffprobe_bin, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate,channels", "-of", "json", str(path)], capture_output=True, text=True, check=False)
    if pr.returncode != 0 or not pr.stdout.strip():
        raise BgmKitError("DECODE_FAILED", f"ffprobe failed to inspect native audio format for {path.name}.")
    try:
        st0 = (load_json_strict(pr.stdout).get("streams") or [None])[0]
        sr_raw, ch_raw = st0.get("sample_rate"), st0.get("channels")
        if isinstance(sr_raw, bool) or isinstance(ch_raw, bool):
            raise ValueError("boolean stream metadata")
        native_sr, ch = int(str(sr_raw).strip()), int(str(ch_raw).strip())
        if native_sr <= 0 or ch <= 0:
            raise ValueError("non-positive stream metadata")
    except Exception as exc:
        raise BgmKitError("DECODE_FAILED", f"ffprobe did not return valid native sample_rate/channels for {path.name}: {exc}") from exc

    proc = subprocess.run([ffmpeg_bin, "-v", "error", "-i", str(path), "-map", "0:a:0", "-f", "f32le", "-acodec", "pcm_f32le", "pipe:1"], capture_output=True, check=False)
    if proc.returncode != 0 or not proc.stdout:
        raise BgmKitError("DECODE_FAILED", f"ffmpeg failed on {path.name}: {proc.stderr.decode('utf-8', 'ignore')[:200]}")
    if len(proc.stdout) % (4 * ch) != 0:
        raise BgmKitError("DECODE_FAILED", f"ffmpeg output byte length ({len(proc.stdout)}) is misaligned for {ch} f32le channel(s) in {path.name}.")
    vals = struct.unpack_from(f"<{len(proc.stdout) // 4}f", proc.stdout, 0)
    return [list(vals[c::ch]) for c in range(ch)], native_sr, "ffmpeg_pipe"


def _decode_audio_raw(path: Path, *, fallback_sr: int = ANALYSIS_SAMPLE_RATE) -> tuple[list[list[float]], int, str]:
    if not path.exists():
        raise BgmKitError("FILE_NOT_FOUND", f"Audio file not found: {path}")
    if path.suffix.lower() == ".wav":
        ch, sr, dec = _read_wav_stdlib(path)
    elif importlib.util.find_spec("av") is not None and importlib.util.find_spec("numpy") is not None:
        ch, sr, dec = _read_audio_pyav(path)
    else:
        ch, sr, dec = _read_audio_ffmpeg(path)
    _validate_decoded_samples(ch, path)
    return ch, sr, dec


def decode_audio(path: Path, *, analysis_sr: int = ANALYSIS_SAMPLE_RATE) -> tuple[list[list[float]], int, str]:
    ch, src_sr, dec = _decode_audio_raw(path, fallback_sr=analysis_sr)
    if src_sr != analysis_sr:
        ch = [_resample_channel(c, src_sr, analysis_sr) for c in ch]
    return ch, analysis_sr, dec


def _db(val: float, floor: float = 1e-12) -> float:
    return 20.0 * math.log10(max(val, floor))


def _rms(samples: list[float]) -> float:
    return math.sqrt(sum(x * x for x in samples) / len(samples)) if samples else 0.0


def _fft_radix2(buf: list[complex]) -> list[complex]:
    n = len(buf)
    if n <= 1:
        return buf
    a, j = list(buf), 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j |= bit
        if i < j:
            a[i], a[j] = a[j], a[i]
    length = 2
    while length <= n:
        half, wlen = length >> 1, cmath.rect(1.0, -2.0 * math.pi / length)
        for i in range(0, n, length):
            w = 1.0 + 0.0j
            for k in range(half):
                u, v = a[i + k], a[i + k + half] * w
                a[i + k], a[i + k + half] = u + v, u - v
                w *= wlen
        length <<= 1
    return a


def _power_spectrum(frame: list[float], n_fft: int) -> list[float]:
    n = len(frame)
    if importlib.util.find_spec("numpy") is not None:
        import numpy as np  # type: ignore

        arr = np.asarray(frame, dtype=np.float64)
        spec = np.fft.rfft(arr * (np.hanning(n) if n > 1 else np.ones(n)), n=n_fft)
        return (spec.real ** 2 + spec.imag ** 2).tolist()
    win = [0.5 - 0.5 * math.cos(2.0 * math.pi * i / (n - 1)) for i in range(n)] if n > 1 else [1.0] * n
    spec = _fft_radix2([complex(frame[i] * win[i], 0.0) for i in range(n)] + [0.0j] * (n_fft - n))
    return [spec[k].real ** 2 + spec[k].imag ** 2 for k in range(n_fft // 2 + 1)]


def _next_pow2(n: int) -> int:
    p = 1
    while p < n:
        p <<= 1
    return p


def _band_concentration(power: list[float], sr: int, n_fft: int, *, f_min: float = 40.0, f_max: float = 16000.0, half_bw_bins: int = 2) -> tuple[float, float]:
    bin_hz = sr / n_fft
    lo, hi = max(1, int(math.floor(f_min / bin_hz))), min(len(power) - 1, int(math.ceil(f_max / bin_hz)))
    if hi <= lo:
        return 0.0, 0.0
    total = sum(power[lo : hi + 1])
    if total <= 1e-18:
        return 0.0, 0.0
    pk = max(range(lo, hi + 1), key=lambda k: power[k])
    return min(1.0, sum(power[max(lo, pk - half_bw_bins) : min(hi, pk + half_bw_bins) + 1]) / total), pk * bin_hz


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    s = sorted(values)
    idx = (len(s) - 1) * (pct / 100.0)
    lo = int(math.floor(idx))
    return s[lo] * (1.0 - (idx - lo)) + s[min(len(s) - 1, lo + 1)] * (idx - lo)


def _compute_true_peak_4x(channels: list[list[float]]) -> float:
    if not channels or not channels[0]:
        return 0.0
    if importlib.util.find_spec("numpy") is not None:
        import numpy as np  # type: ignore

        max_tp = 0.0
        for idx, ch in enumerate(channels):
            if not ch:
                continue
            arr = np.asarray(ch, dtype=np.float64)
            if not bool(np.isfinite(arr).all()):
                raise BgmKitError("NON_FINITE_AUDIO_SAMPLES", f"Non-finite sample detected in channel {idx}.")
            max_tp = max(max_tp, float(np.max(np.abs(arr))))
            n = len(arr)
            for start in range(0, n, 8192):
                lo, hi = max(0, start - 64), min(n, start + 8192 + 64)
                seg = arr[lo:hi]
                if seg.size < 2 or float(np.max(np.abs(seg))) < max_tp * 0.45:
                    continue
                spec = np.fft.rfft(seg)
                up_spec = np.zeros((seg.size * 4) // 2 + 1, dtype=np.complex128)
                up_spec[: spec.size] = spec
                up = np.fft.irfft(up_spec, n=seg.size * 4) * 4.0
                klo = (start - lo) * 4
                max_tp = max(max_tp, float(np.max(np.abs(up[klo : klo + min(8192, n - start) * 4]))))
        return max_tp

    half_taps, kernels = 6, []
    for phase in (0.25, 0.50, 0.75):
        coeffs = [(1.0 if abs(x) < 1e-12 else math.sin(math.pi * x) / (math.pi * x)) * (0.5 * (1.0 + math.cos(math.pi * x / half_taps)) if abs(x) < half_taps else 0.0) for k in range(-half_taps + 1, half_taps + 1) for x in (k - phase,)]
        s = sum(coeffs)
        kernels.append([c / s for c in coeffs] if s else coeffs)
    max_tp = 0.0
    for idx, ch in enumerate(channels):
        n = len(ch)
        if not n:
            continue
        if not all(math.isfinite(v) for v in ch):
            raise BgmKitError("NON_FINITE_AUDIO_SAMPLES", f"Non-finite sample detected in channel {idx}.")
        smax = max(abs(v) for v in ch)
        max_tp = max(max_tp, smax)
        thresh = smax * 0.35
        for i in range(n):
            if abs(ch[i]) < thresh:
                continue
            for ker in kernels:
                acc = sum(ch[j_idx] * c for j, c in enumerate(ker) if 0 <= (j_idx := i + j - (half_taps - 1)) < n)
                if abs(acc) > max_tp:
                    max_tp = abs(acc)
    return max_tp


def _estimate_lufs_and_peak_raw(channels: list[list[float]], sr: int) -> tuple[float, float, float]:
    peak = 0.0
    for idx, ch in enumerate(channels):
        for s in ch:
            if not math.isfinite(s):
                raise BgmKitError("NON_FINITE_AUDIO_SAMPLES", f"Non-finite sample detected in channel {idx}.")
            if abs(s) > peak:
                peak = abs(s)
    peak_dbfs, tp_dbtp = _db(peak), _db(_compute_true_peak_4x(channels))
    if sr == 48000:
        b1, a1 = (1.53512485958697, -2.69169618940638, 1.19839281085285), (1.0, -1.69065929318241, 0.73248077421585)
        b2, a2 = (1.0, -2.0, 1.0), (1.0, -1.99004745483398, 0.99007225036621)
    else:
        k, vh, q_s = math.tan(math.pi * 1681.97445 / sr), 10.0 ** (3.99984385 / 20.0), 0.7071752369554196
        vb, a0 = vh ** 0.4996667741545416, 1.0 + k / q_s + k * k
        b1 = ((vh + vb * k / q_s + k * k) / a0, 2.0 * (k * k - vh) / a0, (vh - vb * k / q_s + k * k) / a0)
        a1 = (1.0, 2.0 * (k * k - 1.0) / a0, (1.0 - k / q_s + k * k) / a0)
        kh, q_h = math.tan(math.pi * 38.13547087602444 / sr), 0.5003270373238773
        ah0 = 1.0 + kh / q_h + kh * kh
        b2, a2 = (1.0 / ah0, -2.0 / ah0, 1.0 / ah0), (1.0, 2.0 * (kh * kh - 1.0) / ah0, (1.0 - kh / q_h + kh * kh) / ah0)

    def _biquad(xs: list[float], b: tuple[float, float, float], a: tuple[float, float, float]) -> list[float]:
        b0, b1_, b2_, a1_, a2_ = b[0], b[1], b[2], a[1], a[2]
        x1 = x2 = y1 = y2 = 0.0
        out = [0.0] * len(xs)
        for i, x0 in enumerate(xs):
            y0 = b0 * x0 + b1_ * x1 + b2_ * x2 - a1_ * y1 - a2_ * y2
            out[i], x2, x1, y2, y1 = y0, x1, x0, y1, y0
        return out

    weighted = [_biquad(_biquad(ch, b1, a1), b2, a2) for ch in channels]
    n_s, blen, hop = len(weighted[0]), max(1, int(round(0.4 * sr))), max(1, int(round(0.1 * sr)))
    energies = [sum(sum(x * x for x in ch) / max(1, len(ch)) for ch in weighted)] if n_s < blen else [
        sum(sum(x * x for x in ch[st : st + blen]) / blen for ch in weighted) for st in range(0, n_s - blen + 1, hop)
    ]
    g1 = [e for e in energies if e > 10.0 ** ((-70.0 + 0.691) / 10.0)]
    if not g1:
        return -70.0, peak_dbfs, tp_dbtp
    rel_e = 10.0 ** (((-0.691 + 10.0 * math.log10(sum(g1) / len(g1)) - 10.0) + 0.691) / 10.0)
    g2 = [e for e in g1 if e > rel_e]
    fe = sum(g2) / len(g2) if g2 else sum(g1) / len(g1)
    return -0.691 + 10.0 * math.log10(max(fe, 1e-12)), peak_dbfs, tp_dbtp


def _estimate_lufs_and_peak(channels: list[list[float]], sr: int) -> tuple[float, float, float]:
    l, p, tp = _estimate_lufs_and_peak_raw(channels, sr)
    return round(l, 2), round(p, 2), round(tp, 2)


def detect_short_beeps(mono: list[float], sr: int) -> list[dict[str, Any]]:
    flen, hop = max(256, int(round(0.020 * sr))), max(128, int(round(0.010 * sr)))
    if len(mono) < flen:
        return []
    n_fft = _next_pow2(flen) * 2
    fstats = []
    for st in range(0, len(mono) - flen + 1, hop):
        seg = mono[st : st + flen]
        rdb = _db(_rms(seg))
        if rdb < -45.0:
            fstats.append((st / sr, rdb, 0.0, 0.0))
        else:
            conc, phz = _band_concentration(_power_spectrum(seg, n_fft), sr, n_fft, f_min=200.0, f_max=min(12000.0, sr / 2.0), half_bw_bins=2)
            fstats.append((st / sr, rdb, conc, phz))
    hop_ms = (hop / sr) * 1000.0
    spikes = [rdb >= -42.0 and conc >= 0.88 and phz >= 250.0 for _, rdb, conc, phz in fstats]
    events, i, n, ctx_n = [], 0, len(spikes), max(10, int(round(200.0 / hop_ms)))
    while i < n:
        if not spikes[i]:
            i += 1
            continue
        j = i
        while j < n and spikes[j]:
            j += 1
        dur_ms = (j - i) * hop_ms + (flen / sr) * 500.0
        if SHORT_BEEP_MIN_MS <= dur_ms <= SHORT_BEEP_MAX_MS and (j - i) < n * 0.5:
            ss = fstats[i:j]
            max_c, max_db = max(s[2] for s in ss), max(s[1] for s in ss)
            ctx_act = [s for s in (fstats[max(0, i - ctx_n) : i] + fstats[j : min(n, j + ctx_n)]) if s[1] >= -45.0]
            if not ctx_act or (max_db - _percentile([s[1] for s in ctx_act], 50.0) >= 6.0) or (max_c - _percentile([s[2] for s in ctx_act], 50.0) >= 0.30):
                events.append({"start_sec": round(ss[0][0], 3), "duration_ms": round(dur_ms, 1), "peak_freq_hz": round(sum(s[3] for s in ss) / len(ss), 1), "max_concentration": round(max_c, 3), "peak_rms_db": round(max_db, 2)})
        i = j
    return events


def analyze_audio_mix(path: Path, *, role: str, stage: str = "raw", analysis_sr: int = ANALYSIS_SAMPLE_RATE, has_vocals: bool | None = None, offset_sec: float = 0.0, target_duration_sec: float | None = None, allow_loop: bool = False) -> dict[str, Any]:
    if role not in TRACK_ROLES:
        raise BgmKitError("INVALID_ROLE", f"Explicit valid --role required ({', '.join(TRACK_ROLES)}), got {role!r}.")
    if stage not in ("raw", "final_mix", "post_aac"):
        raise BgmKitError("INVALID_STAGE", f"Invalid stage {stage!r} (expected raw|final_mix|post_aac).")
    if analysis_sr != ANALYSIS_SAMPLE_RATE:
        raise BgmKitError("INVALID_SAMPLE_RATE", f"analysis_sr is locked to {ANALYSIS_SAMPLE_RATE} Hz (got {analysis_sr} Hz) to preserve spectral calibration.")

    orig_ch, orig_sr, decoder = _decode_audio_raw(path, fallback_sr=ANALYSIS_SAMPLE_RATE)
    orig_peak = max((abs(s) for ch in orig_ch for s in ch), default=0.0)
    raw_peak_nat, raw_tp_nat = _db(orig_peak), _db(_compute_true_peak_4x(orig_ch))
    channels = [_resample_channel(ch, orig_sr, ANALYSIS_SAMPLE_RATE) for ch in orig_ch] if orig_sr != ANALYSIS_SAMPLE_RATE else orig_ch
    sr, n_ch, n_s = ANALYSIS_SAMPLE_RATE, len(channels), len(channels[0]) if channels else 0
    duration_sec = n_s / sr if sr > 0 else 0.0

    off_v = _require_finite_number(offset_sec, field_name="offset_sec", error_code="OFFSET_OUT_OF_RANGE", allow_zero=True)
    assert off_v is not None
    tdur_v = _require_finite_number(target_duration_sec, field_name="target_duration_sec", error_code="OFFSET_OUT_OF_RANGE", allow_zero=False, allow_none=True)
    if off_v != 0.0 or tdur_v is not None:
        validate_offset_and_duration(duration_sec, off_v, tdur_v, allow_loop=allow_loop)

    rms_ch = [_rms(ch) for ch in channels]
    rms_db = [round(_db(r), 2) for r in rms_ch]
    warnings, blockers, flags = [], [], []
    if n_s == 0 or (rms_db and max(rms_db) < -70.0):
        blockers.append("SILENT_AUDIO_BLOCK: signal RMS < -70 dBFS across all channels.")
    if role != "sfx_bed" and n_ch < 2:
        blockers.append(f"MONO_CHANNEL_BLOCK: expected stereo for role={role}, got {n_ch} channel(s).")
    if n_ch >= 2 and min(rms_db[:2]) < -70.0 and max(rms_db[:2]) >= -50.0:
        blockers.append(f"DEAD_CHANNEL_BLOCK: single-side silence detected (rms_per_channel_db={rms_db[:2]}).")

    lr_corr, mono_fold_db, mono_copy = None, 0.0, False
    if n_ch >= 2:
        L, R = channels[0], channels[1]
        ml, mr = sum(L) / max(1, n_s), sum(R) / max(1, n_s)
        num = dl2 = dr2 = msq = 0.0
        for ls, rs in zip(L, R):
            dl, dr, m = ls - ml, rs - mr, 0.5 * (ls + rs)
            num += dl * dr
            dl2 += dl * dl
            dr2 += dr * dr
            msq += m * m
        den = math.sqrt(dl2 * dr2)
        raw_corr = max(-1.0, min(1.0, num / den)) if den > 1e-18 else 0.0
        lr_corr = round(raw_corr, 4)
        rms_st = math.sqrt(0.5 * (rms_ch[0] ** 2 + rms_ch[1] ** 2))
        raw_fold = max(0.0, min(120.0, _db(rms_st) - _db(math.sqrt(msq / max(1, n_s))))) if rms_st > 1e-12 else 0.0
        mono_fold_db = round(raw_fold, 2)
        if not math.isfinite(raw_fold) or raw_fold > MONO_FOLD_BLOCK_DB:
            blockers.append(f"MONO_FOLD_LOSS_BLOCK: {mono_fold_db:.2f} dB > {MONO_FOLD_BLOCK_DB:.1f} dB")
        elif raw_fold > MONO_FOLD_WARN_DB:
            warnings.append(f"MONO_FOLD_LOSS_WARN: {mono_fold_db:.2f} dB > {MONO_FOLD_WARN_DB:.1f} dB")
        if not math.isfinite(raw_corr) or raw_corr > STEREO_MONO_COPY_FAIL:
            mono_copy = True
            blockers.append(f"STEREO_MONO_COPY_FAIL: lr_correlation={lr_corr:.4f} > {STEREO_MONO_COPY_FAIL}")
        elif raw_corr > STEREO_MONO_COPY_WARN:
            mono_copy = True
            warnings.append(f"STEREO_MONO_COPY_WARN: lr_correlation={lr_corr:.4f} > {STEREO_MONO_COPY_WARN}")
        if raw_corr < -0.2:
            mono_tone = L if rms_ch[0] >= rms_ch[1] else R
            flags.append("PHASE_INVERTED_SPECTRAL_USES_LOUDER_CHANNEL")
        else:
            mono_tone = [0.5 * (ls + rs) for ls, rs in zip(L, R)]
    else:
        mono_tone = channels[0]

    pt_len, pt_hop = max(512, int(round(0.500 * sr))), max(256, int(round(0.250 * sr)))
    pt_nfft, pt_ratios = _next_pow2(pt_len), []
    if len(mono_tone) >= pt_len:
        for st in range(0, len(mono_tone) - pt_len + 1, pt_hop):
            seg = mono_tone[st : st + pt_len]
            if _db(_rms(seg)) >= -50.0:
                pt_ratios.append(_band_concentration(_power_spectrum(seg, pt_nfft), sr, pt_nfft, f_min=40.0, f_max=min(16000.0, sr / 2.0), half_bw_bins=3)[0])
    elif mono_tone and _db(_rms(mono_tone)) >= -50.0:
        nf = _next_pow2(len(mono_tone))
        pt_ratios.append(_band_concentration(_power_spectrum(mono_tone, nf), sr, nf, f_min=40.0, f_max=min(16000.0, sr / 2.0), half_bw_bins=3)[0])
    raw_pt = _percentile(pt_ratios, 90.0) if pt_ratios else 0.0
    pt_ratio = round(raw_pt, 4)
    if not math.isfinite(raw_pt) or raw_pt >= PURE_TONE_REVIEW_THRESHOLD:
        flags.append("review_required")
        warnings.append(f"PURE_TONE_REVIEW_REQUIRED: p90={pt_ratio:.3f} >= {PURE_TONE_REVIEW_THRESHOLD}")

    short_beeps = detect_short_beeps(mono_tone, sr)
    if short_beeps:
        flags.append("review_required")
        warnings.append(f"SHORT_BEEP_DETECTED: {len(short_beeps)} event(s) (e.g. {short_beeps[0]['duration_ms']}ms @ {short_beeps[0]['peak_freq_hz']}Hz)")

    raw_lufs, _, _ = _estimate_lufs_and_peak_raw(channels, sr)
    tp_ceiling: float | None = None
    if stage in ("final_mix", "post_aac"):
        tp_ceiling = FINAL_MIX_TRUE_PEAK_MAX_DBTP if stage == "final_mix" else POST_AAC_TRUE_PEAK_MAX_DBTP
        if not math.isfinite(raw_lufs) or raw_lufs < LUFS_HARD_FAIL_MIN or raw_lufs > LUFS_HARD_FAIL_MAX:
            blockers.append(f"LUFS_HARD_FAIL: {raw_lufs:.4f} LUFS outside hard bounds [{LUFS_HARD_FAIL_MIN}, {LUFS_HARD_FAIL_MAX}] LUFS (stage={stage})")
        elif not (LUFS_TARGET_MIN <= raw_lufs <= LUFS_TARGET_MAX):
            warnings.append(f"LUFS_OUT_OF_TARGET: {raw_lufs:.2f} LUFS (target [{LUFS_TARGET_MIN}, {LUFS_TARGET_MAX}])")
        if not math.isfinite(raw_tp_nat) or raw_tp_nat > tp_ceiling:
            blockers.append(f"TRUE_PEAK_EXCEEDS_LIMIT: {raw_tp_nat:.4f} dBTP > {tp_ceiling:.1f} dBTP (stage={stage}, sample_peak={round(raw_peak_nat, 2):.2f} dBFS, native_sr={orig_sr}Hz)")

    vflag = bool(has_vocals) if has_vocals is not None else (role == "bgm_with_vocals")
    verdict = "block" if blockers else ("review_required" if "review_required" in flags else ("warn" if warnings else "pass"))
    return {
        "ok": not blockers, "verdict": verdict, "file": path.name, "role": role, "stage": stage, "decoder": decoder,
        "native_sr": orig_sr, "analysis_sr": sr, "channels": n_ch, "duration_sec": round(duration_sec, 3),
        "rms_per_channel_db": rms_db, "lr_correlation": lr_corr, "mono_fold_loss_db": mono_fold_db,
        "stereo_mono_copy": mono_copy, "pure_tone_ratio": pt_ratio, "short_beep_detected": bool(short_beeps),
        "short_beeps": short_beeps, "lufs_estimate": round(raw_lufs, 2), "lufs_estimate_raw": raw_lufs,
        "peak_dbfs": round(raw_peak_nat, 2), "true_peak_dbtp": round(raw_tp_nat, 2), "true_peak_dbtp_raw": raw_tp_nat,
        "true_peak_ceiling_dbtp": tp_ceiling,
        "ducking_plan": {"has_vocals": vflag, "duck_db_range": DUCKING_VOCAL_CLASH_DB if vflag else DUCKING_INSTRUMENTAL_DB, "rms_window_ms": DUCKING_WINDOW_MS, "attack": DUCKING_ATTACK, "release": DUCKING_RELEASE, "vocal_pocket_eq_hz": VOCAL_POCKET_EQ_HZ if vflag else None},
        "flags": flags, "warnings": warnings, "blockers": blockers,
    }


def detect_hook_candidate(path: Path, *, analysis_sr: int = ANALYSIS_SAMPLE_RATE, target_duration_sec: float | None = 8.0, video_timeline_offset_sec: float = 0.0, licensed_start_sec: float | None = None, licensed_end_sec: float | None = None, offset_sec: float | None = None) -> dict[str, Any]:
    if analysis_sr != ANALYSIS_SAMPLE_RATE:
        raise BgmKitError("INVALID_SAMPLE_RATE", f"analysis_sr is locked to {ANALYSIS_SAMPLE_RATE} Hz (got {analysis_sr} Hz).")
    channels, sr, decoder = decode_audio(path, analysis_sr=ANALYSIS_SAMPLE_RATE)
    dur = (len(channels[0]) / sr) if (channels and sr > 0) else 0.0
    if len(channels) >= 2:
        r0, r1 = _rms(channels[0]), _rms(channels[1])
        m_naive = [0.5 * (a + b) for a, b in zip(channels[0], channels[1])]
        mono = (channels[0] if r0 >= r1 else channels[1]) if (_rms(m_naive) < 0.5 * max(r0, r1) and max(r0, r1) > 1e-6) else m_naive
    else:
        mono = channels[0]

    tdur = _require_finite_number(target_duration_sec, field_name="target_duration_sec", error_code="OFFSET_OUT_OF_RANGE", allow_zero=False, allow_none=True)
    _require_finite_number(video_timeline_offset_sec, field_name="video_timeline_offset_sec", error_code="OFFSET_OUT_OF_RANGE", allow_zero=True)
    lstart = _require_finite_number(licensed_start_sec, field_name="licensed_start_sec", error_code="OFFSET_OUT_OF_RANGE", allow_zero=True, allow_none=True)
    lend = _require_finite_number(licensed_end_sec, field_name="licensed_end_sec", error_code="OFFSET_OUT_OF_RANGE", allow_zero=False, allow_none=True)
    roff = _require_finite_number(offset_sec, field_name="offset_sec", error_code="OFFSET_OUT_OF_RANGE", allow_zero=True, allow_none=True)
    if roff is not None:
        validate_offset_and_duration(dur, roff, tdur)

    s_start, s_end = max(roff or 0.0, lstart or 0.0), (min(dur, lend) if lend is not None else dur)
    if s_start >= s_end - 1e-6:
        raise BgmKitError("OFFSET_OUT_OF_RANGE", f"Search bounds [{s_start:.3f}s, {s_end:.3f}s] invalid for duration {dur:.3f}s.")
    rem = s_end - s_start
    if tdur is not None and (tdur <= 0 or tdur > rem + 1e-6):
        raise BgmKitError("OFFSET_OUT_OF_RANGE", f"target_duration_sec ({tdur:.3f}s) exceeds remaining bounds ({rem:.3f}s).", {"search_start_sec": s_start, "search_end_sec": s_end, "target_duration_sec": tdur})
    eff_t = tdur if tdur is not None else min(8.0, rem)

    wlen, hop = max(1, int(round(0.200 * sr))), max(1, int(round(0.100 * sr)))
    si, ei = int(round(s_start * sr)), int(round(s_end * sr))
    times, rcurve = [], []
    for pos in range(si, max(si + 1, ei - wlen + 1), hop):
        times.append(pos / sr)
        rcurve.append(_db(_rms(mono[pos : min(ei, pos + wlen)])))
    if not rcurve:
        return {"ok": True, "hook_start_sec": round(s_start, 3), "hook_end_sec": round(s_end, 3), "confidence": "low", "requires_manual_listen": True, "decoder": decoder, "analysis_sr": sr, "source_timeline": {"duration_sec": round(dur, 3), "start_sec": round(s_start, 3), "end_sec": round(s_end, 3)}, "video_timeline_offset_sec": round(video_timeline_offset_sec, 3), "licensed_bounds": {"start_sec": round(s_start, 3), "end_sec": round(s_end, 3)}}

    emin, emax = min(rcurve), max(rcurve)
    dyn = emax - emin
    norm_e = [(v - emin) / max(dyn, 1e-6) for v in rcurve]
    onsets = [0.0] + [max(0.0, rcurve[i] - rcurve[i - 1]) / max(dyn, 1e-6) for i in range(1, len(rcurve))]
    span = max(1, int(round(eff_t / 0.100)))
    scores = [0.70 * (sum(norm_e[i : i + span]) / span) + 0.30 * max(onsets[i : min(len(onsets), i + 3)]) for i in range(max(1, len(norm_e) - span + 1))]
    bi = max(range(len(scores)), key=lambda i: scores[i])
    contrast = scores[bi] - _percentile(scores, 50.0)
    hstart, hend = times[bi], min(s_end, times[bi] + eff_t)
    conf = "high" if (dyn >= 8.0 and contrast >= 0.25) else ("medium" if (dyn >= 4.0 and contrast >= 0.12) else "low")
    return {
        "ok": True, "hook_start_sec": round(hstart, 3), "hook_end_sec": round(hend, 3), "confidence": conf,
        "requires_manual_listen": conf == "low", "energy_dynamic_range_db": round(dyn, 2), "contrast_score": round(contrast, 3),
        "decoder": decoder, "analysis_sr": sr,
        "source_timeline": {"duration_sec": round(dur, 3), "start_sec": round(hstart, 3), "end_sec": round(hend, 3)},
        "video_timeline_offset_sec": round(video_timeline_offset_sec, 3),
        "licensed_bounds": {"start_sec": round(s_start, 3), "end_sec": round(s_end, 3)},
    }


def scaffold_files(out_dir: Path, kind: str = "all") -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    targets = []
    if kind in ("all", "catalog"):
        targets.append((out_dir / "bgm_catalog.json", {"schema_version": SCHEMA_VERSION, "freshness_window_hours": FRESHNESS_WINDOW_HOURS, "tracks": []}))
    if kind in ("all", "allocation", "ledger"):
        targets.append((out_dir / "bgm_ledger.json", _new_empty_ledger()))
    for p, doc in targets:
        with exclusive_file_lock(p):
            if not p.exists():
                write_json_atomic(p, doc)
                written.append(str(p))
    return {"ok": True, "written": written, "out_dir": str(out_dir)}


def _emit(data: dict[str, Any], exit_code: int = 0) -> int:
    print(json.dumps(data, ensure_ascii=False, indent=2))
    return exit_code


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Provider-agnostic BGM sourcing, anti-repeat, hook & QA CLI.")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("env", help="Report runtime environment, optional deps, and locked defaults.")

    p_aud = sub.add_parser("audit-catalog")
    p_aud.add_argument("--catalog", required=True, type=Path)
    p_aud.add_argument("--now", default=None)
    p_aud.add_argument("--strict", action="store_true")

    p_pick = sub.add_parser("pick")
    p_pick.add_argument("--catalog", required=True, type=Path)
    p_pick.add_argument("--ledger", required=True, type=Path)
    p_pick.add_argument("--account", required=True)
    p_pick.add_argument("--usage", default="organic_direct_mix", choices=USAGE_CONTEXTS)
    p_pick.add_argument("--tier", type=int, choices=(1, 2, 3), default=None)
    p_pick.add_argument("--role", choices=TRACK_ROLES, default=None)
    p_pick.add_argument("--mood", default=None)
    p_pick.add_argument("--has-vocals", default=None, choices=("true", "false"))
    p_pick.add_argument("--offset-sec", type=float, default=0.0)
    p_pick.add_argument("--duration-sec", type=float, default=None)
    p_pick.add_argument("--allow-loop", action="store_true")
    p_pick.add_argument("--include-holiday", action="store_true")
    p_pick.add_argument("--request-id", default=None)
    p_pick.add_argument("--clean-mix-path", default=None)
    p_pick.add_argument("--seed", default=None)
    p_pick.add_argument("--track-id", default=None)
    p_pick.add_argument("--cooldown-hours", type=float, default=None)
    p_pick.add_argument("--max-organic-accounts-per-week", type=int, default=None)
    p_pick.add_argument("--pair-proof", default=None)
    p_pick.add_argument("--reserve", action="store_true")
    p_pick.add_argument("--commit", action="store_true")
    p_pick.add_argument("--now", default=None)

    p_bat = sub.add_parser("allocate-batch")
    p_bat.add_argument("--catalog", required=True, type=Path)
    p_bat.add_argument("--ledger", required=True, type=Path)
    p_bat.add_argument("--requests", required=True, type=Path)
    p_bat.add_argument("--seed", default=None)
    p_bat.add_argument("--max-organic-accounts-per-week", type=int, default=None)
    p_bat.add_argument("--commit", action="store_true")
    p_bat.add_argument("--dry-run", action="store_true")
    p_bat.add_argument("--now", default=None)

    p_tr = sub.add_parser("transition")
    p_tr.add_argument("--ledger", required=True, type=Path)
    p_tr.add_argument("--catalog", default=None, type=Path)
    p_tr.add_argument("--reservation-id", default=None)
    p_tr.add_argument("--request-id", default=None)
    p_tr.add_argument("--account", default=None)
    p_tr.add_argument("--video-sha256", default=None)
    p_tr.add_argument("--to", required=True, choices=("committed", "published", "released"))
    p_tr.add_argument("--now", default=None)

    p_hk = sub.add_parser("detect-hook")
    p_hk.add_argument("--audio", required=True, type=Path)
    p_hk.add_argument("--sr", type=int, default=ANALYSIS_SAMPLE_RATE)
    p_hk.add_argument("--target-duration-sec", type=float, default=8.0)
    p_hk.add_argument("--video-offset-sec", type=float, default=0.0)
    p_hk.add_argument("--licensed-start", type=float, default=None)
    p_hk.add_argument("--licensed-end", type=float, default=None)
    p_hk.add_argument("--offset-sec", type=float, default=None)

    p_mix = sub.add_parser("mix-check")
    p_mix.add_argument("--audio", required=True, type=Path)
    p_mix.add_argument("--role", required=True, choices=TRACK_ROLES)
    p_mix.add_argument("--stage", default="raw", choices=("raw", "final_mix", "post_aac"))
    p_mix.add_argument("--sr", type=int, default=ANALYSIS_SAMPLE_RATE)
    p_mix.add_argument("--has-vocals", default=None, choices=("true", "false"))
    p_mix.add_argument("--offset-sec", type=float, default=0.0)
    p_mix.add_argument("--duration-sec", type=float, default=None)
    p_mix.add_argument("--allow-loop", action="store_true")

    p_sc = sub.add_parser("scaffold")
    p_sc.add_argument("--out-dir", required=True, type=Path)
    p_sc.add_argument("--kind", default="all", choices=("all", "catalog", "allocation", "ledger"))
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.command == "env":
            return _emit(probe_env(), 0)
        if args.command == "audit-catalog":
            res = audit_catalog(load_json_strict(args.catalog.read_text(encoding="utf-8")), now=utc_now(args.now), strict=args.strict)
            return _emit(res, 0 if res["ok"] else 1)
        if args.command == "pick":
            if args.now is not None and (args.reserve or args.commit):
                raise BgmKitError("NOW_OVERRIDE_FORBIDDEN", "--now is restricted to audit and read-only/dry-run operations; real ledger writes use trusted UTC clock.")
            req: dict[str, Any] = {
                "account_id": args.account, "usage_context": args.usage, "tier": args.tier, "role": args.role,
                "track_id": args.track_id, "mood": args.mood, "offset_sec": args.offset_sec,
                "target_duration_sec": args.duration_sec, "allow_loop": args.allow_loop,
                "include_holiday": args.include_holiday, "request_id": args.request_id,
                "clean_mix_path": args.clean_mix_path, "seed": args.seed, "reserve": args.reserve, "commit": args.commit,
            }
            if args.has_vocals is not None:
                req["has_vocals"] = args.has_vocals == "true"
            if args.cooldown_hours is not None:
                req["cross_account_cooldown_hours"] = args.cooldown_hours
            if args.max_organic_accounts_per_week is not None:
                req["max_organic_accounts_per_week"] = args.max_organic_accounts_per_week
            if args.pair_proof is not None:
                pp_p = Path(args.pair_proof)
                req["pair_proof"] = load_json_strict(pp_p.read_text(encoding="utf-8") if pp_p.is_file() else args.pair_proof)
            return _emit(pick_track(args.catalog, args.ledger, req, now=utc_now(args.now)), 0)
        if args.command == "allocate-batch":
            if args.now is not None and not args.dry_run:
                raise BgmKitError("NOW_OVERRIDE_FORBIDDEN", "--now is restricted to audit and --dry-run operations; real ledger writes use trusted UTC clock.")
            return _emit(allocate_batch(args.catalog, args.ledger, load_json_strict(args.requests.read_text(encoding="utf-8")), now=utc_now(args.now), seed=args.seed, commit=args.commit, dry_run=args.dry_run, max_organic_accounts_per_week=args.max_organic_accounts_per_week), 0)
        if args.command == "transition":
            if args.now is not None:
                raise BgmKitError("NOW_OVERRIDE_FORBIDDEN", "--now is not permitted on mutating transition CLI commands; real ledger writes use trusted UTC clock.")
            return _emit(transition_reservation(args.ledger, reservation_id=args.reservation_id, request_id=args.request_id, account_id=args.account, target_status=args.to, now=utc_now(), catalog_path=args.catalog, video_sha256=args.video_sha256), 0)
        if args.command == "detect-hook":
            return _emit(detect_hook_candidate(args.audio, analysis_sr=args.sr, target_duration_sec=args.target_duration_sec, video_timeline_offset_sec=args.video_offset_sec, licensed_start_sec=args.licensed_start, licensed_end_sec=args.licensed_end, offset_sec=args.offset_sec), 0)
        if args.command == "mix-check":
            return _emit(res := analyze_audio_mix(args.audio, role=args.role, stage=args.stage, analysis_sr=args.sr, has_vocals=None if args.has_vocals is None else (args.has_vocals == "true"), offset_sec=args.offset_sec, target_duration_sec=args.duration_sec, allow_loop=args.allow_loop), 0 if res["ok"] else 1)
        if args.command == "scaffold":
            return _emit(scaffold_files(args.out_dir, kind=args.kind), 0)
    except BgmKitError as exc:
        return _emit(exc.to_dict(), 2)
    except (ValueError, json.JSONDecodeError, OSError) as exc:
        return _emit({"ok": False, "error_code": "IO_OR_PARSE_ERROR", "message": str(exc)}, 2)
    return 1


if __name__ == "__main__":
    sys.exit(main())
