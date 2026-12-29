#!/usr/bin/env python3
"""Zero-required-dependency static e-commerce image QA, planning & scaffold toolkit.

Subcommands: env | plan | probe | scaffold
"""

from __future__ import annotations

import argparse
from collections import deque
import datetime as dt
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import hashlib
import importlib.util
import ipaddress
import json
import math
import os
import re
import shutil
import struct
import sys
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, parse_qsl, urlencode, urlsplit

sys.dont_write_bytecode = True

VALID_SCHEMA_VERSIONS = {"1.0", "1.1"}
IMAGE_CAPABILITIES = {"image.realism_reflock", "image.dense_text", "image.brand_commercial"}
ALLOWED_COLOR_SPACES = {"sRGB"}
ALLOWED_FORMATS = {"png", "jpg", "jpeg", "webp"}
ALLOWED_ROLES = {"white_bg_main", "scene_hero", "pdp_callout", "carousel_slide", "poster_banner"}
ALLOWED_UNIT_SYSTEMS = {"imperial", "metric"}
SOURCING_MODES = {"direct_brand_or_store", "cross_market_same_item", "non_product_exempt"}

PLACEHOLDER_HOSTS = {
    "example.com", "example.org", "example.net", "test.com", "foo.com", "bar.com",
    "placeholder.com", "dummy.com", "fake.com", "sample.com", "domain.com",
    "yourstore.com", "mystore.com", "localhost",
}
SHORTENER_HOSTS = {
    "bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly", "rb.gy",
    "cutt.ly", "shorturl.at", "rebrand.ly", "amzn.to", "tb.cn", "e.tb.cn", "m.tb.cn",
    "qr.1688.com", "dwz.cn", "suo.im", "vm.tiktok.com", "vt.tiktok.com",
}
SEARCH_ENGINE_HOSTS = {"google.com", "bing.com", "baidu.com", "yahoo.com", "duckduckgo.com", "yandex.com", "sogou.com"}
NON_DETAIL_PATH_SEGMENTS = {
    "search", "s", "find", "query", "browse", "category", "categories", "catalog",
    "collection", "collections", "tag", "tags", "explore", "discover", "results",
    "home", "index", "cart", "checkout", "login", "account",
}
SEARCH_QUERY_KEYS = {"k", "q", "query", "keyword", "keywords", "search", "search_query", "wd"}
SEARCH_PATH_SEGMENTS = {"search", "pdsearch", "offer_search", "find", "query", "results"}
SEARCH_SUBDOMAIN_HOSTS = {"s.taobao.com", "s.1688.com", "s.click.taobao.com", "list.tmall.com", "list.jd.com"}
DETAIL_PATH_MARKERS = {"product", "products", "dp", "item", "items", "listing", "offer", "goods", "p", "pd", "sku", "detail"}
TRACKING_QUERY_KEYS = {"ref", "spm", "fbclid", "gclid", "igshid", "share_id", "tt_from", "si", "mc_cid", "mc_eid"}
LOCALE_PREFIX_CODES = {
    "en", "us", "uk", "gb", "de", "fr", "es", "it", "jp", "ja", "kr", "ko", "cn", "zh",
    "au", "ca", "nl", "pl", "pt", "br", "mx", "sg", "my", "th", "vn", "ph", "ae", "sa",
    "ru", "se", "no", "dk", "fi", "ch", "at", "be", "nz", "ie", "hk", "tw", "eu", "intl", "global",
}
HYPHEN_LOCALE_RE = re.compile(r"^[a-z]{2}-[a-z]{2,4}$")
DNS_LABEL_RE = re.compile(r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$")
SHA256_HEX_RE = re.compile(r"^[0-9a-fA-F]{64}$")
MIN_SOCIAL_BENCHMARK_VIEWS = 10000
PLACEHOLDER_EVIDENCE_RE = re.compile(r"^(?:tbd|todo|n/?a|none|ok|good|yes|true|placeholder|待补充|暂无|无)$", re.IGNORECASE)
PLACEHOLDER_FEATURES = {"tbd", "todo", "same", "match", "ok", "n/a", "none", "placeholder", "待补充"}
REQUIRED_QA_KEYS = {"white_bg_pure_255", "logo_2x_verified", "srgb_verified", "no_baked_text_in_base", "multi_sku_consistent"}
ALL_STANDARD_QA_KEYS = REQUIRED_QA_KEYS | {
    "third_party_logo_clear", "non_occluded_labels", "price_arithmetic_verified",
    "safe_bottom_verified", "mobile_375_verified",
}
FACTUAL_CLAIM_RE = re.compile(
    r"(?:(?<![A-Za-z0-9])\d+(?:\.\d+)?\s*(?:h|hr|hrs|hours?|%|oz|ml|g|kg|cm|mm|in|inch|w|mah|°[cf])(?![A-Za-z0-9])"
    r"|bpa[- ]free|leak[- ]?(?:proof|locked)|vacuum|waterproof|antibacterial|medical)",
    re.IGNORECASE,
)


def _preset(ar: str, w: int, h: int, edge: int, occ: float, fmt: str, ctry: str, loc: str, cur: str, unit: str, sq: bool = False) -> dict[str, Any]:
    return {
        "aspect_ratio": ar, "width": w, "height": h, "min_main_short_edge_px": edge,
        "min_occupancy": occ, "require_square_main": sq, "deliverable_format": fmt,
        "country": ctry, "locale": loc, "currency": cur, "unit_system": unit,
    }


PLATFORM_PRESETS: dict[str, dict[str, Any]] = {
    "amazon_us": _preset("1:1", 2000, 2000, 1000, 0.85, "jpg", "US", "en-US", "USD", "imperial", sq=True),
    "taobao_pdp": _preset("1:1", 1600, 1600, 800, 0.78, "jpg", "CN", "zh-CN", "CNY", "metric"),
    "xiaohongshu": _preset("3:4", 1242, 1660, 720, 0.75, "png", "CN", "zh-CN", "CNY", "metric"),
    "ig_carousel": _preset("4:5", 1080, 1350, 720, 0.75, "jpg", "US", "en-US", "USD", "imperial"),
    "fb_carousel": _preset("4:5", 1080, 1350, 720, 0.75, "jpg", "US", "en-US", "USD", "imperial"),
    "tiktok_carousel": _preset("9:16", 1080, 1920, 720, 0.75, "jpg", "US", "en-US", "USD", "imperial"),
    "shopify_dtc": _preset("1:1", 2000, 2000, 1000, 0.78, "webp", "US", "en-US", "USD", "imperial"),
}

BANNED_PROMPT_PATTERNS = [
    re.compile(p, re.IGNORECASE)
    for p in (
        r"\bwarm\s+golden\b", r"\bgolden\s+hour\s+glow\b", r"\bwarm\s+string\s+lights?\b",
        r"\bstudio\s+fill(?:\s+light)?\b", r"\bfairy[- ]lights?\b", r"\bcozy\s+warm(?:\s+glow)?\b",
        r"\bcinematic\s+soft\s+diffused\s+lighting\b", r"\bring\s+light\s+beauty\s+glow\b",
        r"\bporcelain\s+(?:skin|complexion|face)\b", r"\bflawless\s+skin\b", r"\bmasterpiece\b",
        r"\bultra[- ]sharp\b", r"\bunbranded\b", r"\bplain\s+blank\b", r"无\s*logo",
        r"\b85mm\s+f/1\.4\b", r"\bsmooth\s+gimbal\s+glide\b", r"\bauthentic\s+smartphone\s+optics\b",
        r"(?<![A-Za-z0-9])8k(?![A-Za-z0-9])", r"\bdslr\b", r"\b(?:TBD|TODO)\b|待补充",
    )
]
SUPPLIER_JARGON_RE = re.compile(
    r"(?:real\s+supplier\s+photo|supplier\s+studio\s+photo|foto\s+fornecedor|"
    r"styled\s+view\s+based\s+on\s+supplier\s+specs|supplier\s+specs|1\s*pc\s*min\.?)",
    re.IGNORECASE,
)

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp"}
ZERO_DECIMAL_CURRENCIES = {"JPY", "KRW", "VND", "IDR"}
CAROUSEL_PLATFORMS = {"xiaohongshu", "ig_carousel", "fb_carousel", "tiktok_carousel"}
SOCIAL_ASPECT_RATIOS: dict[str, tuple[tuple[int, int], ...]] = {
    "tiktok_carousel": ((9, 16),),
    "xiaohongshu": ((3, 4),),
    "ig_carousel": ((4, 5), (1, 1)),
    "fb_carousel": ((4, 5), (1, 1)),
}
LAYERED_DELIVERY_SUBDIRS = ("01_white_bg", "02_hero_scenes", "03_pdp_gallery")
RESERVED_PREVIEW_NAMES = {"qa_grid.jpg", "mobile_375_preview.jpg"}
NON_SRGB_ICC_RE = re.compile(
    r"(?:display[\s_-]*p3|dci[\s_-]*p3|adobe[\s_-]*rgb|prophoto|romm[\s_-]*rgb|rec\.?\s*2020|bt\.?\s*2020|wide[\s_-]*gamut|swop|coated\s+fogra|japan\s+color)",
    re.IGNORECASE,
)
SRGB_ICC_RE = re.compile(r"(?:srgb|iec\s*61966-2\.1)", re.IGNORECASE)


def is_num(val: object) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(val)


def is_strict_int(val: object) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _to_decimal(val: object) -> Decimal | None:
    if isinstance(val, bool):
        return None
    if isinstance(val, (int, float)):
        return Decimal(str(val)) if math.isfinite(val) else None
    if isinstance(val, str) and val.strip():
        try:
            d = Decimal(val.strip())
            return d if d.is_finite() else None
        except InvalidOperation:
            return None
    return None


def _quantize_money(val: Decimal, currency: str) -> Decimal:
    quant = Decimal("1") if currency.upper() in ZERO_DECIMAL_CURRENCIES else Decimal("1.00")
    return val.quantize(quant, rounding=ROUND_HALF_UP)


def _validate_price_entry(entry: object, ctx_label: str, default_currency: str, errors: list[str], warnings: list[str]) -> None:
    if not isinstance(entry, dict):
        errors.append(f"{ctx_label} must be an object.")
        return
    currency = str(entry.get("currency") or default_currency or "USD").strip().upper()
    qty = entry.get("quantity", 1)
    if not is_strict_int(qty) or int(qty) < 1:
        errors.append(f"{ctx_label}.quantity must be an integer >= 1 (got {qty!r}).")
        return
    qty_i = int(qty)
    unit_d = _to_decimal(entry.get("unit_price"))
    if unit_d is None or unit_d < 0:
        errors.append(f"{ctx_label}.unit_price must be a non-negative number.")
        return
    ship_min_d = _to_decimal(entry["shipping_min"]) if "shipping_min" in entry else (_to_decimal(entry["shipping"]) if "shipping" in entry else Decimal("0"))
    ship_max_d = _to_decimal(entry["shipping_max"]) if "shipping_max" in entry else ship_min_d
    if ship_min_d is None or ship_min_d < 0:
        errors.append(f"{ctx_label}.shipping_min must be a non-negative number.")
        return
    if ship_max_d is None or ship_max_d < ship_min_d:
        errors.append(f"{ctx_label}.shipping_max must be >= shipping_min >= 0.")
        return

    exp_min = _quantize_money(unit_d * qty_i + ship_min_d, currency)
    exp_max = _quantize_money(unit_d * qty_i + ship_max_d, currency)
    dmin_raw = entry.get("displayed_min") if "displayed_min" in entry else entry.get("displayed_total")
    dmax_raw = entry.get("displayed_max")
    dmin_d = _to_decimal(dmin_raw) if dmin_raw is not None else None
    dmax_d = _to_decimal(dmax_raw) if dmax_raw is not None else None
    if dmin_raw is not None and (dmin_d is None or dmin_d != exp_min):
        errors.append(f"{ctx_label}: BUNDLE_PRICE_MISMATCH displayed_min/total ({dmin_raw!r}) != expected {exp_min} {currency} ({unit_d} * {qty_i} + {ship_min_d}).")
    if dmax_raw is not None and (dmax_d is None or dmax_d != exp_max):
        errors.append(f"{ctx_label}: BUNDLE_PRICE_MISMATCH displayed_max ({dmax_raw!r}) != expected {exp_max} {currency} ({unit_d} * {qty_i} + {ship_max_d}).")
    if (ship_max_d > ship_min_d) or (dmin_d is not None and dmax_d is not None and dmax_d > dmin_d):
        if not ((isinstance(entry.get("tax_note"), str) and entry["tax_note"].strip()) or isinstance(entry.get("tax_included"), bool)):
            warnings.append(f"{ctx_label}: price range lacks 'tax_note' or 'tax_included' declaration.")


def load_json_strict(text: str) -> Any:
    def _reject_dups(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for k, v in pairs:
            if k in out:
                raise ValueError(f"Duplicate JSON key: {k!r}")
            out[k] = v
        return out

    def _reject_const(tok: str) -> Any:
        raise ValueError(f"Illegal JSON constant: {tok}")

    return json.loads(text, object_pairs_hook=_reject_dups, parse_constant=_reject_const)


def _host_matches(host: str, group: set[str]) -> bool:
    h = host.lower().rstrip(".")
    return h in group or any(h.endswith("." + d) for d in group)


def _validate_detail_url(raw_url: Any, *, field_label: str) -> str | None:
    if not isinstance(raw_url, str) or not raw_url.strip():
        return f"{field_label} must be a non-empty HTTP(S) URL."
    url = raw_url.strip()
    if any(ch.isspace() for ch in url):
        return f"{field_label} must not contain whitespace: {url!r}."
    try:
        parsed = urlsplit(url)
    except ValueError as exc:
        return f"{field_label} is not a valid URL ({exc})."
    if parsed.scheme.lower() not in ("http", "https"):
        return f"{field_label} must use http:// or https:// scheme (got {parsed.scheme!r})."
    if parsed.username is not None or parsed.password is not None:
        return f"{field_label} must not embed URL credentials."
    try:
        port = parsed.port
    except ValueError as exc:
        return f"{field_label} has an invalid port ({exc})."
    if port is not None and not (1 <= port <= 65535):
        return f"{field_label} port {port} is out of range 1..65535."
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host or len(host) > 253 or host.startswith(".") or ".." in host:
        return f"{field_label} must include a valid public domain hostname (got {host!r})."
    try:
        ipaddress.ip_address(host)
        return f"{field_label} must not use a raw IP literal ({host!r})."
    except ValueError:
        pass
    labels = host.split(".")
    if len(labels) < 2 or any(not DNS_LABEL_RE.match(lbl) for lbl in labels):
        return f"{field_label} contains malformed hostname label(s) ({host!r})."
    tld = labels[-1]
    if len(tld) < 2 or not tld.isalpha() or tld in ("local", "internal", "localhost", "test", "invalid", "example"):
        return f"{field_label} uses a reserved or placeholder TLD ({host!r})."
    for grp, msg in (
        (PLACEHOLDER_HOSTS, f"uses a placeholder domain ({host!r})."),
        (SHORTENER_HOSTS, f"uses a URL shortener ({host!r}); provide the direct canonical detail URL."),
        (SEARCH_ENGINE_HOSTS, f"points to a search engine ({host!r}), not a product detail page."),
        (SEARCH_SUBDOMAIN_HOSTS, f"points to a search/listing subdomain ({host!r}), not a product detail page."),
    ):
        if _host_matches(host, grp):
            return f"{field_label} {msg}"
    if labels[0] == "search":
        return f"{field_label} points to a search/listing subdomain ({host!r}), not a product detail page."
    path = (parsed.path or "").strip()
    segments = [seg.lower() for seg in path.split("/") if seg]
    if not segments:
        return f"{field_label} points to a bare homepage rather than a product detail page."
    if any(
        seg in SEARCH_PATH_SEGMENTS or "offer_search" in seg or "wholesale-" in seg
        or "search_result" in seg or seg.startswith("search.") or seg.endswith(("_search.htm", "_search.html"))
        for seg in segments
    ):
        return f"{field_label} points to a search/listing/non-detail path ({path!r})."
    eff = list(segments)
    while eff and (eff[0] in LOCALE_PREFIX_CODES or HYPHEN_LOCALE_RE.match(eff[0])):
        eff.pop(0)
    if not eff:
        return f"{field_label} points to a bare localized homepage rather than a product detail page ({path!r})."
    has_detail = any(seg in DETAIL_PATH_MARKERS and idx + 1 < len(eff) for idx, seg in enumerate(eff))
    if (eff[0] in NON_DETAIL_PATH_SEGMENTS and not (eff[0] in ("collection", "collections", "category", "categories", "browse") and has_detail)) or eff[:2] in (
        ["gp", "search"], ["gp", "s"], ["gp", "bestsellers"], ["gp", "browse"],
    ):
        return f"{field_label} points to a search/listing/non-detail path ({path!r})."
    if {k.lower() for k in parse_qs(parsed.query, keep_blank_values=True)} & SEARCH_QUERY_KEYS and not has_detail:
        return f"{field_label} appears to be a search query URL ({path!r})."
    return None


def _canonicalize_url_for_compare(raw_url: str) -> str:
    parsed = urlsplit(raw_url.strip())
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    try:
        port = parsed.port
    except ValueError:
        port = None
    if (scheme == "http" and port == 80) or (scheme == "https" and port == 443):
        port = None
    netloc = f"{host}:{port}" if port is not None else host
    path = re.sub(r"/{2,}", "/", parsed.path or "/")
    path = path.rstrip("/") if len(path) > 1 else path
    q_items = sorted(
        (k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if not k.lower().startswith("utm_") and k.lower() not in TRACKING_QUERY_KEYS
    )
    query = urlencode(q_items, doseq=True)
    return f"{scheme}://{netloc}{path}" + (f"?{query}" if query else "")


def _is_valid_iso_date(raw_val: Any) -> bool:
    if not isinstance(raw_val, str) or not raw_val.strip():
        return False
    text = raw_val.strip()
    if re.match(r"^\d{4}-\d{2}-\d{2}$", text):
        try:
            dt.date.fromisoformat(text)
            return True
        except ValueError:
            return False
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        p = dt.datetime.fromisoformat(text)
        return p.tzinfo is not None and p.utcoffset() is not None
    except ValueError:
        return False


def _validate_sourcing_verification(obj: dict[str, Any], errors: list[str], *, label: str, strict_project: bool) -> tuple[str | None, set[str]]:
    sv = obj.get("sourcing_verification")
    if sv is None:
        if strict_project:
            errors.append(f"{label}.sourcing_verification is required in strict project mode.")
        return None, set()
    if not isinstance(sv, dict):
        errors.append(f"{label}.sourcing_verification must be an object.")
        return None, set()
    mode = sv.get("mode")
    if mode not in SOURCING_MODES:
        errors.append(f"{label}.sourcing_verification.mode must be one of {sorted(SOURCING_MODES)}, got {mode!r}.")
        return None, set()
    items = sv.get("items")
    if not isinstance(items, list):
        errors.append(f"{label}.sourcing_verification.items must be a list.")
        return mode, set()

    seen_ids: set[str] = set()
    for idx, it in enumerate(items):
        pfx = f"{label}.sourcing_verification.items[{idx}]"
        if not isinstance(it, dict):
            errors.append(f"{pfx} must be an object.")
            continue
        iid = it.get("item_id")
        if not isinstance(iid, str) or not iid.strip():
            errors.append(f"{pfx}.item_id must be a non-empty string.")
        elif iid.strip() in seen_ids:
            errors.append(f"{label}.sourcing_verification.items duplicate item_id: {iid!r}.")
        else:
            seen_ids.add(iid.strip())
        if "same_item_visual_match_verified" in it and not isinstance(it["same_item_visual_match_verified"], bool):
            errors.append(f"{pfx}.same_item_visual_match_verified must be boolean.")
        feats = it.get("same_item_match_features")
        if feats is not None and (not isinstance(feats, list) or not all(isinstance(x, str) for x in feats)):
            errors.append(f"{pfx}.same_item_match_features must be a list of strings.")

    if not strict_project:
        return mode, seen_ids

    refs = obj.get("product_refs") if isinstance(obj.get("product_refs"), list) else []
    shots = obj.get("shots") if isinstance(obj.get("shots"), list) else []
    has_product_evidence = bool(refs or items) or (
        isinstance(obj.get("per_sku_anchors"), dict) and bool(obj["per_sku_anchors"])
    ) or bool(obj.get("pricing") or obj.get("price_bundles")) or any(
        isinstance(s, dict) and (
            s.get("role") in ("white_bg_main", "pdp_callout")
            or bool(str(s.get("item_id") or s.get("sku_id") or "").strip())
            or (isinstance(s.get("text_overlays"), list) and any(isinstance(ov, dict) and ov.get("price_calc") is not None for ov in s["text_overlays"]))
        )
        for s in shots
    )
    if mode == "non_product_exempt":
        if has_product_evidence:
            errors.append(f"{label}.sourcing_verification: non_product_exempt is forbidden when product_refs, SKU shots, per_sku_anchors, white_bg_main/pdp_callout roles, sourcing items, or pricing evidence exist.")
        return mode, seen_ids

    ref_ids: set[str] = set()
    for idx, r in enumerate(refs):
        if not isinstance(r, dict):
            continue
        rid = r.get("item_id")
        if not isinstance(rid, str) or not rid.strip():
            errors.append(f"{label}.product_refs[{idx}].item_id is required in strict project mode.")
        elif rid.strip() in ref_ids:
            errors.append(f"{label}.product_refs duplicate item_id: {rid.strip()!r}.")
        else:
            ref_ids.add(rid.strip())
    if not items:
        errors.append(f"{label}.sourcing_verification.items must be non-empty for mode={mode!r}.")
        return mode, seen_ids
    if ref_ids - seen_ids:
        errors.append(f"{label}.sourcing_verification.items missing product_refs item_id(s): {sorted(ref_ids - seen_ids)}.")
    if ref_ids and (seen_ids - ref_ids):
        errors.append(f"{label}.sourcing_verification.items contains unknown item_id(s) not in product_refs: {sorted(seen_ids - ref_ids)}.")

    for idx, it in enumerate(items):
        if not isinstance(it, dict):
            continue
        pfx = f"{label}.sourcing_verification.items[{idx}]"
        u_err = _validate_detail_url(it.get("verified_product_source_url"), field_label=f"{pfx}.verified_product_source_url")
        if u_err:
            errors.append(u_err)
        if not _is_valid_iso_date(it.get("verified_at")):
            errors.append(f"{pfx}.verified_at must be a valid ISO-8601 date or tz-aware timestamp.")
        if mode == "cross_market_same_item":
            ov_err = _validate_detail_url(it.get("overseas_hot_source_url"), field_label=f"{pfx}.overseas_hot_source_url")
            if ov_err:
                errors.append(ov_err)
            u1, u2 = str(it.get("verified_product_source_url") or "").strip(), str(it.get("overseas_hot_source_url") or "").strip()
            if u1 and u2 and not u_err and not ov_err and _canonicalize_url_for_compare(u1) == _canonicalize_url_for_compare(u2):
                errors.append(f"{pfx}: verified_product_source_url and overseas_hot_source_url must not resolve to the same canonical URL.")
            if it.get("same_item_visual_match_verified") is not True:
                errors.append(f"{pfx}.same_item_visual_match_verified must strictly be true for cross_market_same_item.")
            feats = it.get("same_item_match_features")
            if not [f.strip() for f in (feats if isinstance(feats, list) else []) if isinstance(f, str) and len(f.strip()) >= 3 and f.strip().lower() not in PLACEHOLDER_FEATURES]:
                errors.append(f"{pfx}.same_item_match_features must contain at least one concrete physical feature (>=3 chars).")
    return mode, seen_ids


def _validate_benchmark_notes(obj: dict[str, Any], errors: list[str], *, label: str, strict_project: bool, sourcing_mode: str | None) -> None:
    bn = obj.get("benchmark_notes")
    if bn is None:
        if strict_project and sourcing_mode != "non_product_exempt":
            errors.append(f"{label}.benchmark_notes is required for product suites in strict project mode.")
        return
    if not isinstance(bn, dict):
        errors.append(f"{label}.benchmark_notes must be an object.")
        return
    for bk in ("pre_gen_checked", "cold_sku_swap_candidate", "views_hidden"):
        if bk in bn and not isinstance(bn[bk], bool):
            errors.append(f"{label}.benchmark_notes.{bk} must be boolean.")
    if "source_urls" in bn and (not isinstance(bn["source_urls"], list) or not all(isinstance(u, str) for u in bn["source_urls"])):
        errors.append(f"{label}.benchmark_notes.source_urls must be a list of strings.")
    if "ecom_sales_evidence" in bn and bn["ecom_sales_evidence"] is not None and not isinstance(bn["ecom_sales_evidence"], dict):
        errors.append(f"{label}.benchmark_notes.ecom_sales_evidence must be an object when provided.")
    if not strict_project or sourcing_mode == "non_product_exempt":
        return

    if bn.get("pre_gen_checked") is not True:
        errors.append(f"{label}.benchmark_notes.pre_gen_checked must strictly be true in strict project mode.")
    if bn.get("cold_sku_swap_candidate") is True:
        errors.append(f"{label}.benchmark_notes.cold_sku_swap_candidate=true requires swapping SKU before strict production.")
    src_urls = bn.get("source_urls")
    if not isinstance(src_urls, list) or not src_urls:
        errors.append(f"{label}.benchmark_notes.source_urls must contain at least one verified benchmark URL in strict project mode.")
    else:
        for uidx, raw_u in enumerate(src_urls):
            if u_err := _validate_detail_url(raw_u, field_label=f"{label}.benchmark_notes.source_urls[{uidx}]"):
                errors.append(u_err)

    has_social, has_views = False, False
    vp, va = bn.get("views"), bn.get("social_views")
    if vp is not None and va is not None and vp != va:
        errors.append(f"{label}.benchmark_notes.views and social_views conflict.")
    raw_v = vp if vp is not None else va
    if raw_v is not None:
        has_views = True
        if not is_strict_int(raw_v):
            errors.append(f"{label}.benchmark_notes.views must be an integer (got {raw_v!r}).")
        elif int(raw_v) < MIN_SOCIAL_BENCHMARK_VIEWS:
            errors.append(f"{label}.benchmark_notes.views ({raw_v}) is below >= {MIN_SOCIAL_BENCHMARK_VIEWS} heat floor.")
        else:
            has_social = True

    if bn.get("views_hidden") is True:
        eng_box = bn.get("engagement") if isinstance(bn.get("engagement"), dict) else {}
        if "engagement" in bn and not isinstance(bn["engagement"], dict):
            errors.append(f"{label}.benchmark_notes.engagement must be an object when provided.")
        eng_ok = False
        for ek, floor in (("likes", 50), ("saves", 50), ("engagement_count", 50), ("comments", 20), ("shares", 20)):
            ev = bn.get(ek) if ek in bn else eng_box.get(ek)
            if ev is None:
                continue
            if not is_strict_int(ev) or int(ev) < 0:
                errors.append(f"{label}.benchmark_notes.{ek} must be a non-negative integer (got {ev!r}).")
            elif int(ev) >= floor:
                eng_ok = True
        if not has_views:
            if eng_ok:
                has_social = True
            else:
                errors.append(f"{label}.benchmark_notes.views_hidden=true requires verified engagement evidence (likes/saves/engagement_count >= 50 or comments/shares >= 20).")

    has_ecom = False
    ecom_box = bn.get("ecom_sales_evidence") if isinstance(bn.get("ecom_sales_evidence"), dict) else {}
    for pfx, box in (("ecom_sales_evidence.", ecom_box), ("", bn)):
        for ek in ("monthly_sales", "sold_count", "units_sold", "review_count", "bsr_rank"):
            if ek in box and box[ek] is not None:
                if not is_strict_int(box[ek]) or int(box[ek]) <= 0:
                    errors.append(f"{label}.benchmark_notes.{pfx}{ek} must be a positive integer (got {box[ek]!r}).")
                else:
                    has_ecom = True
        for sk in ("sales_evidence", "demand_evidence"):
            if sk not in box or box[sk] is None:
                continue
            if not isinstance(box[sk], str):
                errors.append(f"{label}.benchmark_notes.{pfx}{sk} must be a string.")
            elif box[sk].strip():
                st = box[sk].strip()
                if len(st) < 8 or PLACEHOLDER_EVIDENCE_RE.match(st) or not re.search(r"\d", st):
                    errors.append(f"{label}.benchmark_notes.{pfx}{sk} must cite a concrete numeric sales/rank/review metric (>=8 chars).")
                else:
                    has_ecom = True
    if not has_social and not has_ecom:
        errors.append(f"{label}.benchmark_notes requires either social heat evidence (views >= {MIN_SOCIAL_BENCHMARK_VIEWS} or views_hidden=true with engagement) or e-commerce sales evidence in strict project mode.")


def _compute_shot_roots_and_downstream(shot_refs_map: dict[str, list[str]], seen_ids: set[str]) -> tuple[set[str], dict[str, set[str]]]:
    used_roots: set[str] = set()
    downstream_of: dict[str, set[str]] = {}

    def _roots(node: str, visited: set[str]) -> set[str]:
        if node in visited:
            return set()
        ps = [p for p in shot_refs_map.get(node, []) if p in seen_ids]
        if not ps:
            return {node}
        out: set[str] = set()
        for p in ps:
            out.update(_roots(p, visited | {node}))
        return out

    for sid, parents in shot_refs_map.items():
        if not any(p in seen_ids for p in parents):
            continue
        for r in _roots(sid, set()):
            used_roots.add(r)
            downstream_of.setdefault(r, set()).add(sid)
    return used_roots, downstream_of


def _validate_anchor_record_schema(rec: Any, ctx_label: str, seen_ids: set[str], shot_depths: dict[str, int], errors: list[str], *, require_shot_id_field: bool = False) -> tuple[str | None, str | None]:
    if not isinstance(rec, dict):
        errors.append(f"{ctx_label} must be an object.")
        return None, None
    aid: str | None = None
    if "anchor_shot_id" in rec and rec["anchor_shot_id"] is not None:
        raw_aid = rec["anchor_shot_id"]
        if not isinstance(raw_aid, str) or not raw_aid.strip() or raw_aid not in seen_ids:
            errors.append(f"{ctx_label}.anchor_shot_id {raw_aid!r} does not exist in shots.")
        elif shot_depths.get(raw_aid, 0) != 0:
            errors.append(f"{ctx_label}.anchor_shot_id '{raw_aid}' must be a depth-0 root anchor (got depth={shot_depths[raw_aid]}).")
        else:
            aid = raw_aid
    elif require_shot_id_field:
        errors.append(f"{ctx_label}.anchor_shot_id must be set.")
    for bk in ("approved", "invalidate_downstream_on_change", "downstream_invalidated", "downstream_reverified"):
        if bk in rec and not isinstance(rec[bk], bool):
            errors.append(f"{ctx_label}.{bk} must be boolean.")
    resolved: str | None = None
    for sk in ("asset_sha256", "approved_sha256"):
        sv = rec.get(sk)
        if sv is None:
            continue
        if not isinstance(sv, str) or not SHA256_HEX_RE.match(sv.strip()):
            errors.append(f"{ctx_label}.{sk} must be a 64-character hex SHA-256 string (got {sv!r}).")
        else:
            c = sv.strip().lower()
            if resolved is not None and resolved != c:
                errors.append(f"{ctx_label}.asset_sha256 and approved_sha256 conflict.")
            resolved = c
    return aid, resolved


def _normalize_output_file_spec(raw_output: str) -> tuple[str | None, str | None]:
    norm = raw_output.strip().replace("\\", "/")
    while norm.startswith("./"):
        norm = norm[2:]
    if not norm or norm.startswith("/") or re.match(r"^[A-Za-z]:", norm):
        return None, f"must be a clean relative path inside delivery_dir (got {raw_output!r})"
    parts = [p for p in norm.split("/") if p]
    if not parts or any(p in (".", "..") for p in parts):
        return None, f"must not contain '.' or '..' traversal segments (got {raw_output!r})"
    return "/".join(parts), None


def _required_strict_delivery_qa_keys(suite_obj: dict[str, Any], sourcing_mode: str | None) -> set[str]:
    req = set(REQUIRED_QA_KEYS)
    refs = suite_obj.get("product_refs") if isinstance(suite_obj.get("product_refs"), list) else []
    shots = [s for s in (suite_obj.get("shots") or []) if isinstance(s, dict)] if isinstance(suite_obj.get("shots"), list) else []
    platform = str(suite_obj.get("platform") or "").strip().lower()
    is_prod = sourcing_mode != "non_product_exempt" or bool(refs)
    overlays = [ov for s in shots if isinstance(s.get("text_overlays"), list) for ov in s["text_overlays"]]
    has_car = any(s.get("role") == "carousel_slide" for s in shots)
    if is_prod:
        req.add("third_party_logo_clear")
    if overlays or has_car or platform in CAROUSEL_PLATFORMS:
        req.add("mobile_375_verified")
    if (overlays and is_prod) or has_car:
        req.add("non_occluded_labels")
    if bool(suite_obj.get("pricing") or suite_obj.get("price_bundles")) or any(isinstance(ov, dict) and ov.get("price_calc") is not None for ov in overlays):
        req.add("price_arithmetic_verified")
    if platform == "tiktok_carousel" or any(isinstance(ov, dict) and ov.get("safe_bottom_px") is not None for ov in overlays):
        req.add("safe_bottom_verified")
    return req


def _aspect_ratio_matches(w: int, h: int, allowed: tuple[tuple[int, int], ...]) -> bool:
    return h > 0 and any(abs((w / h) - (rw / rh)) / (rw / rh) <= 0.02 for rw, rh in allowed)


def analyze_image_suite(obj: object, *, label: str = "image_suite.json", strict_project: bool = False) -> dict[str, Any]:
    """Single-source-of-truth validator & planner for image_suite.json (schema 1.0 & 1.1)."""
    errors: list[str] = []
    warnings: list[str] = []
    if not isinstance(obj, dict):
        return {"valid": False, "errors": [f"{label} must be a JSON object."], "warnings": warnings, "summary": {}}

    if obj.get("schema_version") not in VALID_SCHEMA_VERSIONS:
        errors.append(f"{label}.schema_version must be one of {sorted(VALID_SCHEMA_VERSIONS)}, got {obj.get('schema_version')!r}.")
    for k in ("suite_id", "platform"):
        if not isinstance(obj.get(k), str) or not obj[k].strip():
            errors.append(f"{label}.{k} must be a non-empty string.")
    if obj.get("color_space") not in ALLOWED_COLOR_SPACES:
        errors.append(f"{label}.color_space must be in {sorted(ALLOWED_COLOR_SPACES)}, got {obj.get('color_space')!r}.")
    if obj.get("deliverable_format") not in ALLOWED_FORMATS:
        errors.append(f"{label}.deliverable_format invalid: {obj.get('deliverable_format')!r}.")

    mc = obj.get("market_context")
    if mc is not None:
        if not isinstance(mc, dict):
            errors.append(f"{label}.market_context must be an object when provided.")
        else:
            usys, tc = mc.get("unit_system"), str(mc.get("target_country", "")).strip().upper()
            if usys is not None and usys not in ALLOWED_UNIT_SYSTEMS:
                errors.append(f"{label}.market_context.unit_system invalid: {usys!r}.")
            if usys == "imperial" and tc and tc != "US":
                errors.append(f"{label}.market_context: imperial unit_system forbidden for non-US country '{tc}'.")

    sourcing_mode, verified_item_ids = _validate_sourcing_verification(obj, errors, label=label, strict_project=strict_project)
    _validate_benchmark_notes(obj, errors, label=label, strict_project=strict_project, sourcing_mode=sourcing_mode)

    refs = obj.get("product_refs")
    source_file_to_skus: dict[str, set[str]] = {}
    if not isinstance(refs, list):
        errors.append(f"{label}.product_refs must be a list.")
    elif not refs and sourcing_mode != "non_product_exempt":
        errors.append(f"{label}.product_refs must be a non-empty array.")
    else:
        for i, r in enumerate(refs):
            if not isinstance(r, dict):
                errors.append(f"{label}.product_refs[{i}] must be an object.")
                continue
            if not is_num(r.get("min_short_edge_px")) or float(r["min_short_edge_px"]) < 600:
                errors.append(f"{label}.product_refs[{i}].min_short_edge_px must be >= 600.")
            if r.get("watermark_free") is not True:
                errors.append(f"{label}.product_refs[{i}].watermark_free must strictly be true.")
            sf, rid = r.get("source_file"), r.get("item_id")
            if isinstance(sf, str) and sf.strip() and isinstance(rid, str) and rid.strip():
                source_file_to_skus.setdefault(sf.strip().replace("\\", "/"), set()).add(rid.strip())

    cb = obj.get("capability_bindings")
    declared_caps: set[str] = set()
    if not isinstance(cb, dict) or not cb:
        errors.append(f"{label}.capability_bindings must be a non-empty object.")
    else:
        for cap, bindings in cb.items():
            if cap not in IMAGE_CAPABILITIES:
                errors.append(f"{label}.capability_bindings allows ONLY image.* capabilities, got {cap!r}.")
            if not isinstance(bindings, list) or not bindings:
                errors.append(f"{label}.capability_bindings[{cap!r}] must be a non-empty array.")
            else:
                declared_caps.add(cap)

    shots = obj.get("shots")
    shot_sum = 0.0
    seen_ids: set[str] = set()
    shot_refs_map: dict[str, list[str]] = {}
    shot_file_refs_map: dict[str, list[str]] = {}
    shot_sku_map: dict[str, str] = {}
    declared_output_files: dict[str, str] = {}
    shot_summaries: list[dict[str, Any]] = []
    default_currency = str(mc.get("currency") or "USD").strip().upper() if isinstance(mc, dict) else "USD"
    plat_key = str(obj.get("platform") or "").strip().lower()
    social_ratios = SOCIAL_ASPECT_RATIOS.get(plat_key)

    if not isinstance(shots, list) or not shots:
        errors.append(f"{label}.shots must be a non-empty array.")
    else:
        for i, s in enumerate(shots):
            if not isinstance(s, dict):
                errors.append(f"{label}.shots[{i}] must be an object.")
                continue
            sid, role, cap = s.get("id"), s.get("role"), s.get("capability")
            if not isinstance(sid, str) or not sid.strip() or sid in seen_ids:
                errors.append(f"{label}.shots[{i}].id invalid or duplicate: {sid!r}.")
            else:
                seen_ids.add(sid)
            if role not in ALLOWED_ROLES:
                errors.append(f"{label}.shots[{i}].role invalid: {role!r}.")
            if cap not in IMAGE_CAPABILITIES:
                errors.append(f"{label}.shots[{i}].capability must be an image.* capability, got {cap!r}.")
            elif cap not in declared_caps:
                errors.append(f"{label}.shots[{i}].capability {cap!r} is missing from capability_bindings.")
            w, h = s.get("width"), s.get("height")
            for dim, dv in (("width", w), ("height", h)):
                if not is_strict_int(dv) or int(dv) <= 0:
                    errors.append(f"{label}.shots[{i}].{dim} must be a positive int.")
            if social_ratios and is_strict_int(w) and is_strict_int(h) and int(w) > 0 and int(h) > 0:
                if not _aspect_ratio_matches(int(w), int(h), social_ratios):
                    opts = " or ".join(f"{rw}:{rh}" for rw, rh in social_ratios)
                    errors.append(f"{label}.shots[{i}]: ASPECT_RATIO_MISMATCH {plat_key} requires {opts} (±2%), got {w}x{h}.")
            overlays = s.get("text_overlays")
            if role == "white_bg_main" and overlays:
                errors.append(f"{label}.shots[{i}] white_bg_main must have empty text_overlays.")
            elif overlays is not None and not isinstance(overlays, list):
                errors.append(f"{label}.shots[{i}].text_overlays must be a list when provided.")
            elif isinstance(overlays, list) and is_strict_int(w) and int(w) > 0:
                max_allowed = math.floor(int(w) * 0.90)
                for oi, ov in enumerate(overlays):
                    if not isinstance(ov, dict):
                        errors.append(f"{label}.shots[{i}].text_overlays[{oi}] must be an object.")
                        continue
                    smp, mw = ov.get("safe_margin_pct"), ov.get("max_width_px")
                    if smp is not None and (not is_num(smp) or float(smp) < 5):
                        errors.append(f"{label}.shots[{i}].text_overlays[{oi}].safe_margin_pct must be >= 5.")
                    if mw is not None and (not is_num(mw) or float(mw) <= 0 or float(mw) > max_allowed):
                        errors.append(f"{label}.shots[{i}].text_overlays[{oi}].max_width_px ({mw}) exceeds 90% width limit ({max_allowed}).")
                    ov_text = str(ov.get("text", "") or "")
                    if m_sup := SUPPLIER_JARGON_RE.search(ov_text):
                        errors.append(f"{label}.shots[{i}].text_overlays[{oi}]: BANNED_SUPPLIER_JARGON forbidden dropshipper/supplier disclaimer '{m_sup.group(0)}'.")
                    if FACTUAL_CLAIM_RE.search(ov_text) and not (isinstance(ov.get("claim_evidence"), str) and ov["claim_evidence"].strip()):
                        errors.append(f"{label}.shots[{i}].text_overlays[{oi}] contains factual claim {ov_text!r} without non-empty 'claim_evidence'.")
                    if ov.get("price_calc") is not None:
                        _validate_price_entry(ov["price_calc"], f"{label}.shots[{i}].text_overlays[{oi}].price_calc", default_currency, errors, warnings)

            refs_list = s.get("refs")
            parents: list[str] = []
            file_refs: list[str] = []
            if "refs" in s and not isinstance(refs_list, list):
                errors.append(f"{label}.shots[{i}].refs must be a list when provided.")
            elif isinstance(refs_list, list):
                for rf in refs_list:
                    if isinstance(rf, str) and rf.startswith("@shot:"):
                        parents.append(rf.split(":", 1)[1])
                    elif isinstance(rf, str) and rf.strip():
                        file_refs.append(rf.strip().replace("\\", "/"))
            if "output_file" in s and s["output_file"] is not None:
                if not isinstance(s["output_file"], str) or not s["output_file"].strip():
                    errors.append(f"{label}.shots[{i}].output_file must be a non-empty string when provided.")
                else:
                    norm_out, out_err = _normalize_output_file_spec(s["output_file"])
                    if out_err or norm_out is None:
                        errors.append(f"{label}.shots[{i}].output_file {out_err}.")
                    elif norm_out in declared_output_files:
                        errors.append(f"{label}.shots[{i}].output_file {norm_out!r} duplicates output_file already declared by shot '{declared_output_files[norm_out]}'.")
                    elif isinstance(sid, str) and sid.strip():
                        declared_output_files[norm_out] = sid

            item_raw, sku_raw = s.get("item_id"), s.get("sku_id")
            for fk, fv in (("item_id", item_raw), ("sku_id", sku_raw)):
                if fk in s and fv is not None and (not isinstance(fv, str) or not fv.strip()):
                    errors.append(f"{label}.shots[{i}].{fk} must be a non-empty string when provided.")
            if isinstance(item_raw, str) and item_raw.strip() and isinstance(sku_raw, str) and sku_raw.strip() and item_raw.strip() != sku_raw.strip():
                errors.append(f"{label}.shots[{i}] item_id ({item_raw!r}) and sku_id ({sku_raw!r}) conflict.")
            if isinstance(sid, str) and sid.strip():
                shot_refs_map[sid], shot_file_refs_map[sid] = parents, file_refs
                raw_sku = item_raw if isinstance(item_raw, str) and item_raw.strip() else sku_raw
                if isinstance(raw_sku, str) and raw_sku.strip():
                    shot_sku_map[sid] = raw_sku.strip()
            for sha_key in ("anchor_sha256", "parent_anchor_sha256"):
                sv = s.get(sha_key)
                if sv is not None and (not isinstance(sv, str) or not SHA256_HEX_RE.match(sv.strip())):
                    errors.append(f"{label}.shots[{i}].{sha_key} must be a 64-character hex SHA-256 string.")
            prompt = s.get("prompt")
            if not isinstance(prompt, str) or not prompt.strip():
                errors.append(f"{label}.shots[{i}].prompt must be non-empty.")
            else:
                for pat in BANNED_PROMPT_PATTERNS:
                    if m := pat.search(prompt):
                        errors.append(f"{label}.shots[{i}].prompt contains banned stem: '{m.group(0)}'.")
                if m_sup := SUPPLIER_JARGON_RE.search(prompt):
                    errors.append(f"{label}.shots[{i}].prompt: BANNED_SUPPLIER_JARGON forbidden supplier disclaimer '{m_sup.group(0)}'.")
            ec = s.get("est_cost")
            if not is_num(ec) or float(ec) < 0:
                errors.append(f"{label}.shots[{i}].est_cost must be a non-negative number.")
            else:
                shot_sum += float(ec)
            shot_summaries.append({"id": sid, "role": role, "capability": cap, "size": f"{w}x{h}", "est_cost": ec})

        for sid, parents in shot_refs_map.items():
            for p in parents:
                if p not in seen_ids:
                    errors.append(f"{label}.shots '{sid}' references missing '@shot:{p}'.")

        reported_cycles: set[str] = set()

        def _depth(node: str, visiting: set[str]) -> int:
            if node in visiting:
                if node not in reported_cycles:
                    reported_cycles.add(node)
                    errors.append(f"{label}.shots circular @shot reference involving '{node}'.")
                return 99
            ps = [p for p in shot_refs_map.get(node, []) if p in seen_ids]
            if not ps:
                return 0
            visiting.add(node)
            d = 1 + max(_depth(p, visiting) for p in ps)
            visiting.remove(node)
            return d

        shot_depths: dict[str, int] = {}
        for sid in sorted(shot_refs_map):
            d = _depth(sid, set())
            shot_depths[sid] = d
            if 2 < d < 99:
                errors.append(f"{label}.shots '{sid}' exceeds max 2-hop star anchor chain (depth={d}).")

        for sid in sorted(shot_refs_map):
            sku_b = shot_sku_map.get(sid)
            if not sku_b:
                continue
            if strict_project and sourcing_mode != "non_product_exempt":
                if sku_b not in verified_item_ids:
                    errors.append(f"{label}.shots '{sid}' references unverified item_id {sku_b!r} not in sourcing_verification.items.")
                for rf in shot_file_refs_map.get(sid, []):
                    owners = source_file_to_skus.get(rf)
                    if owners and len(owners) == 1 and sku_b not in owners:
                        errors.append(f"{label}.shots '{sid}' (item_id {sku_b!r}) references source_file {rf!r} owned by {sorted(owners)}.")
            for p in shot_refs_map[sid]:
                if p in seen_ids and (sku_a := shot_sku_map.get(p)) and sku_a != sku_b and shot_refs_map.get(p):
                    errors.append(f"{label}.shots '{sid}' (SKU '{sku_b}') references '@shot:{p}' (SKU '{sku_a}') which itself references another @shot: sequential multi-SKU chaining is forbidden.")

        used_root_anchors, _ = _compute_shot_roots_and_downstream(shot_refs_map, seen_ids)
        aa = obj.get("anchor_approval")
        covered_anchors: set[str] = set()
        if aa is not None:
            aid, _ = _validate_anchor_record_schema(aa, f"{label}.anchor_approval", seen_ids, shot_depths, errors)
            if aid:
                covered_anchors.add(aid)
            if isinstance(aa, dict):
                for map_key in ("per_sku_approvals", "anchors"):
                    sub_map = aa.get(map_key)
                    if sub_map is None:
                        continue
                    if not isinstance(sub_map, dict):
                        errors.append(f"{label}.anchor_approval.{map_key} must be an object mapping root shot id to approval record.")
                        continue
                    for sub_sid, sub_rec in sorted(sub_map.items()):
                        if not isinstance(sub_sid, str) or sub_sid not in seen_ids:
                            errors.append(f"{label}.anchor_approval.{map_key}[{sub_sid!r}] does not exist in shots.")
                        elif shot_depths.get(sub_sid, 0) != 0:
                            errors.append(f"{label}.anchor_approval.{map_key}[{sub_sid!r}] must be a depth-0 root anchor (got depth={shot_depths[sub_sid]}).")
                        else:
                            _validate_anchor_record_schema(sub_rec, f"{label}.anchor_approval.{map_key}[{sub_sid!r}]", seen_ids, shot_depths, errors)
                            covered_anchors.add(sub_sid)
                if strict_project and used_root_anchors and (used_root_anchors - covered_anchors):
                    errors.append(f"{label}.anchor_approval does not cover root anchor shot(s) referenced by @shot:*: {sorted(used_root_anchors - covered_anchors)}.")

        psa = obj.get("per_sku_anchors")
        if psa is not None:
            if not isinstance(psa, dict):
                errors.append(f"{label}.per_sku_anchors must be an object mapping SKU to shot id.")
            else:
                for sku_key, anchor_id in sorted(psa.items()):
                    if not isinstance(sku_key, str) or not sku_key.strip():
                        errors.append(f"{label}.per_sku_anchors key must be a non-empty SKU string.")
                    elif strict_project and sourcing_mode != "non_product_exempt" and sku_key.strip() not in verified_item_ids:
                        errors.append(f"{label}.per_sku_anchors[{sku_key!r}] references unverified item_id not in sourcing_verification.items.")
                    if not isinstance(anchor_id, str) or not anchor_id.strip() or anchor_id not in seen_ids:
                        errors.append(f"{label}.per_sku_anchors[{sku_key!r}] shot id {anchor_id!r} does not exist in shots.")
                    elif shot_depths.get(anchor_id, 0) != 0:
                        errors.append(f"{label}.per_sku_anchors[{sku_key!r}] shot '{anchor_id}' must be a depth-0 anchor (got depth={shot_depths[anchor_id]}).")
                    elif anchor_id in shot_sku_map and isinstance(sku_key, str) and shot_sku_map[anchor_id] != sku_key.strip():
                        errors.append(f"{label}.per_sku_anchors[{sku_key!r}] points to shot '{anchor_id}' owned by item_id {shot_sku_map[anchor_id]!r}.")

    if (pricing_obj := obj.get("pricing")) is not None:
        if isinstance(pricing_obj, list):
            for pi, pe in enumerate(pricing_obj):
                _validate_price_entry(pe, f"{label}.pricing[{pi}]", default_currency, errors, warnings)
        else:
            _validate_price_entry(pricing_obj, f"{label}.pricing", default_currency, errors, warnings)
    if (bundles_obj := obj.get("price_bundles")) is not None:
        if not isinstance(bundles_obj, list):
            errors.append(f"{label}.price_bundles must be an array when provided.")
        else:
            for bi, be in enumerate(bundles_obj):
                _validate_price_entry(be, f"{label}.price_bundles[{bi}]", default_currency, errors, warnings)

    bs = obj.get("budget_summary")
    if not isinstance(bs, dict):
        errors.append(f"{label}.budget_summary must be an object.")
    else:
        if bs.get("require_user_approval_before_paid_run") is not True:
            errors.append(f"{label}.budget_summary.require_user_approval_before_paid_run must strictly be true.")
        for k in ("image_est", "total_est", "cap_limit"):
            if not is_num(bs.get(k)) or float(bs[k]) < 0:
                errors.append(f"{label}.budget_summary.{k} must be a non-negative number.")
        if all(is_num(bs.get(k)) for k in ("image_est", "total_est", "cap_limit")):
            if abs(shot_sum - float(bs["image_est"])) > 1e-6:
                errors.append(f"{label}.budget_summary.image_est ({bs['image_est']}) != sum(shots.est_cost) ({shot_sum}).")
            if abs(float(bs["image_est"]) - float(bs["total_est"])) > 1e-6:
                errors.append(f"{label}.budget_summary.total_est must equal image_est.")
            if float(bs["cap_limit"]) < float(bs["total_est"]) - 1e-6:
                errors.append(f"{label}.budget_summary.cap_limit must be >= total_est.")

    qa = obj.get("qa_checklist")
    if not isinstance(qa, dict) or not qa or not all(isinstance(v, bool) for v in qa.values()):
        errors.append(f"{label}.qa_checklist must be a non-empty object of booleans.")
    elif REQUIRED_QA_KEYS - set(qa.keys()):
        errors.append(f"{label}.qa_checklist missing required keys: {sorted(REQUIRED_QA_KEYS - set(qa.keys()))}.")

    return {
        "valid": not errors,
        "errors": errors,
        "warnings": warnings,
        "summary": {
            "suite_id": obj.get("suite_id"),
            "platform": obj.get("platform"),
            "shot_count": len(shot_summaries),
            "shots": shot_summaries,
            "total_est": round(shot_sum, 6),
            "cap_limit": bs.get("cap_limit") if isinstance(bs, dict) else None,
        },
    }


def _find_playwright_chromium() -> Path | None:
    env_path = os.environ.get("PLAYWRIGHT_BROWSERS_PATH", "").strip()
    roots: list[Path] = []
    if env_path and env_path != "0":
        roots.append(Path(env_path))
    else:
        if local_app := os.environ.get("LOCALAPPDATA", "").strip():
            roots.append(Path(local_app) / "ms-playwright")
        home = Path.home()
        roots.extend([home / ".cache" / "ms-playwright", home / "Library" / "Caches" / "ms-playwright"])

    rel_candidates = (
        "chrome-win/chrome.exe", "chrome-win64/chrome.exe", "chrome-win/headless_shell.exe",
        "chrome-headless-shell-win64/chrome-headless-shell.exe", "chrome-linux/chrome",
        "chrome-linux64/chrome", "chrome-linux/headless_shell", "chrome-headless-shell-linux64/chrome-headless-shell",
        "chrome-mac/Chromium.app/Contents/MacOS/Chromium",
        "chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
        "chrome-mac-x64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing",
        "chrome-headless-shell-mac-arm64/chrome-headless-shell", "chrome-headless-shell-mac-x64/chrome-headless-shell",
        "chrome.exe", "chrome", "headless_shell.exe", "headless_shell", "chrome-headless-shell.exe", "chrome-headless-shell",
    )
    for root in roots:
        if not root.is_dir():
            continue
        try:
            subdirs = sorted(root.iterdir())
        except OSError:
            continue
        for sub in subdirs:
            lname = sub.name.lower()
            if not sub.is_dir() or not (lname.startswith("chromium") or "headless_shell" in lname or "headless-shell" in lname):
                continue
            for rel in rel_candidates:
                cand = sub / rel
                if cand.is_file() and (cand.suffix.lower() == ".exe" or os.access(cand, os.X_OK)):
                    return cand
    return None


def _detect_env() -> dict[str, Any]:
    pil_ok = raqm_ok = webp_ok = np_ok = False
    pil_ver = np_ver = None
    try:
        import PIL
        from PIL import features

        pil_ok, pil_ver = True, getattr(PIL, "__version__", "unknown")
        raqm_ok, webp_ok = bool(features.check("raqm")), bool(features.check("webp"))
    except Exception:
        pass
    try:
        import numpy as np

        np_ok, np_ver = True, getattr(np, "__version__", "unknown")
    except Exception:
        pass
    try:
        playwright_ok = importlib.util.find_spec("playwright") is not None
    except Exception:
        playwright_ok = False
    chromium_bin = next((shutil.which(b) for b in ("chromium", "google-chrome", "chrome", "msedge") if shutil.which(b)), None)
    pw_chromium_bin = _find_playwright_chromium()
    browser_ok = bool(chromium_bin) or bool(pw_chromium_bin)
    latin_cjk = "pillow_rgba" if pil_ok else ("chromium_html_png" if browser_ok else "unavailable")
    complex_rtl = "pillow_raqm" if raqm_ok else ("chromium_html_png" if browser_ok else "fail_closed_refuse")
    return {
        "python": sys.version.split()[0],
        "pillow": {"installed": pil_ok, "version": pil_ver, "raqm": raqm_ok, "webp": webp_ok},
        "numpy": {"installed": np_ok, "version": np_ver},
        "browser_rendering": {
            "playwright_module": playwright_ok,
            "browser_binary": browser_ok,
            "playwright_chromium_binary": bool(pw_chromium_bin),
            "system_browser_binary": bool(chromium_bin),
        },
        "pixel_probe_ready": bool(pil_ok and np_ok),
        "typography_routing": {
            "latin_cjk": latin_cjk,
            "complex_rtl_thai": complex_rtl,
            "notes": (
                "Fail-Closed: refuse naive Pillow rendering for Arabic RTL / Thai without raqm or Chromium shaping."
                if complex_rtl == "fail_closed_refuse"
                else "Complex script shaping backend available."
            ),
        },
    }


def _read_png_header(data: bytes) -> tuple[int, int] | None:
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR":
        return struct.unpack(">II", data[16:24])
    return None


def _read_jpeg_exif_orientation(data: bytes) -> int:
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return 1
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xD8, 0xD9):
            i += 2
            continue
        if marker == 0xDA:
            break
        seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
        if seg_len < 2 or i + 2 + seg_len > len(data):
            break
        if marker == 0xE1:
            payload = data[i + 4 : i + 2 + seg_len]
            if payload.startswith(b"Exif\x00\x00") and len(payload) >= 14:
                tiff = payload[6:]
                end = "<" if tiff[:2] == b"II" else (">" if tiff[:2] == b"MM" else "")
                if end and struct.unpack(end + "H", tiff[2:4])[0] == 42:
                    ifd = struct.unpack(end + "I", tiff[4:8])[0]
                    if ifd + 2 <= len(tiff):
                        for idx in range(struct.unpack(end + "H", tiff[ifd : ifd + 2])[0]):
                            eo = ifd + 2 + idx * 12
                            if eo + 12 > len(tiff):
                                break
                            tag, dtype, cnt = struct.unpack(end + "HHI", tiff[eo : eo + 8])
                            if tag == 0x0112 and dtype == 3 and cnt >= 1:
                                ori = struct.unpack(end + "H", tiff[eo + 8 : eo + 10])[0]
                                return ori if 1 <= ori <= 8 else 1
        i += 2 + seg_len
    return 1


def _read_jpeg_header(data: bytes) -> tuple[int, int] | None:
    if len(data) < 4 or data[:2] != b"\xff\xd8":
        return None
    i = 2
    while i < len(data) - 9:
        if data[i] != 0xFF:
            i += 1
            continue
        marker = data[i + 1]
        if marker in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", data[i + 5 : i + 9])
            return (w, h)
        if marker in (0xD8, 0xD9):
            i += 2
            continue
        if i + 4 > len(data):
            break
        seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
        if seg_len < 2:
            break
        i += 2 + seg_len
    return None


def _read_webp_header(data: bytes) -> tuple[int, int] | None:
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    chunk = data[12:16]
    if chunk == b"VP8X":
        return (1 + int.from_bytes(data[24:27], "little"), 1 + int.from_bytes(data[27:30], "little"))
    if chunk == b"VP8L" and data[20] == 0x2F:
        b0, b1, b2, b3 = data[21:25]
        return (1 + (((b1 & 0x3F) << 8) | b0), 1 + (((b3 & 0x0F) << 10) | (b2 << 2) | ((b1 & 0xC0) >> 6)))
    if chunk == b"VP8 " and data[23:26] == b"\x9d\x01\x2a":
        return (struct.unpack("<H", data[26:28])[0] & 0x3FFF, struct.unpack("<H", data[28:30])[0] & 0x3FFF)
    return None


def _parse_icc_profile(icc_bytes: bytes | None, *, png_has_srgb: bool = False, exif_colorspace: int | None = None) -> dict[str, Any]:
    def _res(status: str, is_srgb: bool | None, src: str, cs: str, desc: str) -> dict[str, Any]:
        return {"status": status, "is_srgb": is_srgb, "source": src, "color_space": cs, "description": desc}

    if icc_bytes:
        if len(icc_bytes) < 132:
            return _res("corrupt", False, "icc_profile", "unknown", f"Truncated ICC profile ({len(icc_bytes)}B < 132B minimum).")
        decl_sz = struct.unpack(">I", icc_bytes[0:4])[0]
        cs_sig = icc_bytes[16:20].decode("ascii", errors="ignore").strip().upper()
        tag_cnt = struct.unpack(">I", icc_bytes[128:132])[0]
        tbl_end = 132 + tag_cnt * 12
        if icc_bytes[36:40] != b"acsp" or decl_sz < 132 or decl_sz > len(icc_bytes) or not cs_sig or not (1 <= tag_cnt <= 4096) or tbl_end > decl_sz:
            return _res("corrupt", False, "icc_profile", cs_sig or "unknown", "Malformed ICC header, signature, or tag directory bounds.")
        desc = ""
        for idx in range(tag_cnt):
            oe = 132 + idx * 12
            sig = icc_bytes[oe : oe + 4]
            t_off, t_sz = struct.unpack(">II", icc_bytes[oe + 4 : oe + 12])
            if t_off < tbl_end or t_sz < 4 or t_off + t_sz > decl_sz:
                return _res("corrupt", False, "icc_profile", cs_sig, f"ICC tag {sig!r} out of profile bounds (offset={t_off}, size={t_sz}, declared={decl_sz}).")
            if sig != b"desc" or desc:
                continue
            td = icc_bytes[t_off : t_off + t_sz]
            if td[:4] == b"desc" and len(td) >= 12:
                alen = struct.unpack(">I", td[8:12])[0]
                if alen == 0 or 12 + alen > len(td):
                    return _res("corrupt", False, "icc_profile", cs_sig, "ICC desc tag ASCII payload exceeds tag bounds.")
                desc = td[12 : 12 + alen].split(b"\x00", 1)[0].decode("ascii", errors="ignore").strip()
            elif td[:4] == b"mluc" and len(td) >= 16:
                rcnt, rsz = struct.unpack(">II", td[8:16])
                mend = 16 + rcnt * rsz
                if rsz < 12 or mend > len(td):
                    return _res("corrupt", False, "icc_profile", cs_sig, "ICC mluc tag records exceed tag bounds.")
                for ridx in range(min(rcnt, 8)):
                    ro = 16 + ridx * rsz
                    slen, soff = struct.unpack(">II", td[ro + 4 : ro + 12])
                    if soff < mend or soff + slen > len(td):
                        return _res("corrupt", False, "icc_profile", cs_sig, "ICC mluc string exceeds tag bounds.")
                    txt = td[soff : soff + slen].decode("utf-16-be", errors="ignore").strip("\x00 ").strip()
                    if txt and not desc:
                        desc = txt
        if cs_sig == "CMYK" or (desc and NON_SRGB_ICC_RE.search(desc)):
            return _res("non_srgb", False, "icc_profile", cs_sig, desc or "CMYK ICC profile")
        if cs_sig == "RGB" and desc and SRGB_ICC_RE.search(desc):
            return _res("srgb_confirmed", True, "icc_profile", cs_sig, desc)
        return _res("unrecognized", False, "icc_profile", cs_sig, desc)
    if png_has_srgb:
        return _res("srgb_confirmed", True, "png_srgb_chunk", "RGB", "sRGB (PNG sRGB chunk)")
    if exif_colorspace == 1:
        return _res("srgb_confirmed", True, "exif_colorspace", "RGB", "sRGB (EXIF ColorSpace=1)")
    return _res("missing", None, "none", "unknown", "")


def _is_lossless_image(path: Path, pil_format: str | None) -> bool:
    fmt = (pil_format or "").upper()
    if fmt == "PNG":
        return True
    if fmt == "JPEG":
        return False
    if fmt == "WEBP":
        try:
            data = path.read_bytes()[:4096]
        except OSError:
            return False
        if len(data) >= 20 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            off = 12
            while off + 8 <= len(data):
                fcc, sz = data[off : off + 4], struct.unpack("<I", data[off + 4 : off + 8])[0]
                if fcc == b"VP8L":
                    return True
                if fcc == b"VP8 ":
                    return False
                off += 8 + sz + (sz & 1)
        return False
    return path.suffix.lower() == ".png"


def _check_dimensions_and_aspect(w: int, h: int, role: str, platform: str, min_edge: int, preset: dict[str, Any], findings: list[dict[str, str]]) -> None:
    if platform == "taobao_pdp" and role == "pdp_callout" and w in (750, 790):
        if h > 1500:
            findings.append({"code": "TAOBAO_SLICE_HEIGHT_EXCEEDED", "detail": f"taobao_pdp pdp_callout slice height {h}px exceeds 1500px limit ({w}x{h})."})
        elif h < 200:
            findings.append({"code": "RESOLUTION_TOO_LOW", "detail": f"taobao_pdp pdp_callout slice height {h}px < 200px minimum ({w}x{h})."})
    elif min(w, h) < min_edge:
        findings.append({"code": "RESOLUTION_TOO_LOW", "detail": f"{w}x{h} short edge < {min_edge}px for {platform}/{role}."})

    if role == "white_bg_main" and preset.get("require_square_main") and w != h:
        findings.append({"code": "ASPECT_RATIO_MISMATCH", "detail": f"{platform} white_bg_main must be exact 1:1 square (got {w}x{h})."})
        return
    if (allowed := SOCIAL_ASPECT_RATIOS.get(platform)) and h > 0 and not _aspect_ratio_matches(w, h, allowed):
        opts = " or ".join(f"{rw}:{rh}" for rw, rh in allowed)
        findings.append({"code": "ASPECT_RATIO_MISMATCH", "detail": f"{platform} expects aspect ratio {opts} (±2%), got {w}x{h} ({w / h:.4f})."})


def _compute_fg_components(fg_mask: Any, w: int, h: int) -> tuple[tuple[int, int, int, int] | None, bool, int, int]:
    import numpy as np

    cell_h, cell_w = max(1, math.ceil(h / 256)), max(1, math.ceil(w / 256))
    gh, gw = math.ceil(h / cell_h), math.ceil(w / cell_w)
    ph, pw = gh * cell_h - h, gw * cell_w - w
    padded = np.pad(fg_mask, ((0, ph), (0, pw)), mode="constant", constant_values=False) if (ph or pw) else fg_mask
    counts = padded.reshape(gh, cell_h, gw, cell_w).sum(axis=(1, 3))
    nz = np.argwhere(counts > 0)
    if nz.size == 0:
        return None, False, 0, 0

    clist = counts.tolist()
    vis = [[False] * gw for _ in range(gh)]
    comps: list[tuple[int, list[tuple[int, int]]]] = []
    nbrs = ((-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1))
    for sr_np, sc_np in nz:
        sr, sc = int(sr_np), int(sc_np)
        if vis[sr][sc]:
            continue
        vis[sr][sc] = True
        q: deque[tuple[int, int]] = deque([(sr, sc)])
        cells: list[tuple[int, int]] = []
        area = 0
        while q:
            r, c = q.popleft()
            cells.append((r, c))
            area += clist[r][c]
            for dr, dc in nbrs:
                nr, nc = r + dr, c + dc
                if 0 <= nr < gh and 0 <= nc < gw and not vis[nr][nc] and clist[nr][nc] > 0:
                    vis[nr][nc] = True
                    q.append((nr, nc))
        comps.append((area, cells))

    def _bbox_for(cell_groups: list[tuple[int, int]]) -> tuple[int, int, int, int] | None:
        cm = np.zeros((gh, gw), dtype=bool)
        for r, c in cell_groups:
            cm[r, c] = True
        full = np.repeat(np.repeat(cm, cell_h, axis=0), cell_w, axis=1)[:h, :w]
        ys, xs = np.where(fg_mask & full)
        return None if ys.size == 0 else (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max()))

    largest = max(a for a, _ in comps)
    substantive = [(a, cs) for a, cs in comps if a >= max(16.0, 0.02 * largest) and a >= max(16.0, 0.0005 * w * h)]
    img_area = w * h
    frag = False
    if not substantive:
        tot = sum(a for a, _ in comps)
        if len(comps) >= 2 and tot / img_area < 0.005:
            if bb := _bbox_for([c for _, cs in comps for c in cs]):
                ba = (bb[2] - bb[0] + 1) * (bb[3] - bb[1] + 1)
                frag = ba > 0 and tot / ba < 0.02
        chosen = [max(comps, key=lambda x: x[0])]
    else:
        chosen = substantive

    tot_sub = sum(a for a, _ in chosen)
    bbox = _bbox_for([c for _, cs in chosen for c in cs])
    if bbox is None:
        return None, frag, 0, 0
    ba = (bbox[2] - bbox[0] + 1) * (bbox[3] - bbox[1] + 1)
    if substantive and tot_sub / img_area < 0.005 and ba > 0 and tot_sub / ba < 0.02:
        frag = True
        la, lcs = max(substantive, key=lambda x: x[0])
        if lbb := _bbox_for(lcs):
            bbox = lbb
        tot_sub = la
    return bbox, frag, tot_sub, len(substantive)


def probe_single_image(path: Path, *, role: str = "scene_hero", platform: str = "amazon_us", force_stdlib: bool = False) -> dict[str, Any]:
    preset = PLATFORM_PRESETS.get(platform, PLATFORM_PRESETS["amazon_us"])
    min_edge = int(preset["min_main_short_edge_px"]) if role == "white_bg_main" else 600
    findings: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    def _corrupt(detail: str) -> dict[str, Any]:
        return {
            "file": path.name, "width": 0, "height": 0, "mode": "unknown", "pixel_checks_run": False,
            "pass": False, "errors": [{"code": "CORRUPT_OR_UNSUPPORTED_IMAGE", "detail": detail}], "warnings": warnings,
        }

    have_pixel = False
    if not force_stdlib:
        try:
            from PIL import Image, ImageOps
            import numpy as np

            have_pixel = True
        except Exception:
            pass

    if not have_pixel:
        try:
            raw = path.read_bytes()
        except OSError as exc:
            return _corrupt(str(exc))
        png_d = _read_png_header(raw)
        jpg_d = None if png_d else _read_jpeg_header(raw)
        dims = png_d or jpg_d or _read_webp_header(raw)
        if not dims or dims[0] <= 0 or dims[1] <= 0:
            return _corrupt(f"Unable to parse valid image dimensions from {path.name} (stdlib header mode).")
        rw, rh = dims
        ori = _read_jpeg_exif_orientation(raw) if jpg_d else 1
        w, h = (rh, rw) if ori in (5, 6, 7, 8) else (rw, rh)
        _check_dimensions_and_aspect(w, h, role, platform, min_edge, preset, findings)
        findings.append({"code": "PIXEL_CHECKS_UNAVAILABLE", "detail": "Pillow/NumPy unavailable; fail-closed because pixel-level QA did not run."})
        warnings.append({"code": "PIXEL_CHECKS_SKIPPED", "detail": "Pillow/NumPy unavailable; header-only check performed."})
        return {
            "file": path.name, "width": w, "height": h, "raw_width": rw, "raw_height": rh,
            "exif_orientation": ori, "exif_transposed": ori in (2, 3, 4, 5, 6, 7, 8),
            "mode": "unknown", "pixel_checks_run": False, "pass": False, "errors": findings, "warnings": warnings,
        }

    try:
        img_ctx = Image.open(path)
    except Exception as exc:
        return _corrupt(f"Failed to decode {path.name}: {exc}")

    with img_ctx as img:
        try:
            rw, rh = img.size
            mode, pil_fmt = img.mode, img.format
            if rw <= 0 or rh <= 0:
                raise ValueError(f"Invalid image size {rw}x{rh}")
            img.load()
        except Exception as exc:
            return _corrupt(f"Corrupt image data in {path.name}: {exc}")

        exif_cs: int | None = None
        ori = 1
        try:
            if ex := img.getexif():
                ro = ex.get(274, 1)
                if isinstance(ro, int) and 1 <= ro <= 8:
                    ori = ro
                val = ex.get(0xA001)
                if val is None and hasattr(ex, "get_ifd"):
                    val = ex.get_ifd(0x8769).get(0xA001)
                if isinstance(val, int):
                    exif_cs = val
        except Exception:
            exif_cs, ori = None, 1
        transposed = ori in (2, 3, 4, 5, 6, 7, 8)
        icc_raw = img.info.get("icc_profile")
        icc_info = _parse_icc_profile(bytes(icc_raw) if isinstance(icc_raw, (bytes, bytearray)) else None, png_has_srgb="srgb" in img.info, exif_colorspace=exif_cs)
        active = ImageOps.exif_transpose(img) if transposed else img
        w, h = active.size

        if mode == "CMYK":
            findings.append({"code": "CMYK_FORBIDDEN", "detail": "Image mode is CMYK; export sRGB RGB/RGBA instead."})
        _check_dimensions_and_aspect(w, h, role, platform, min_edge, preset, findings)
        icc_map = {
            "non_srgb": (findings, "NON_SRGB_ICC_PROFILE", f"Non-sRGB ICC profile detected ({icc_info['color_space']} / {icc_info['description']}); convert to sRGB."),
            "corrupt": (warnings, "CORRUPT_ICC_PROFILE", f"Corrupt or malformed ICC profile detected ({icc_info['description']}); re-export with valid sRGB ICC."),
            "missing": (warnings, "MISSING_ICC_PROFILE", "No embedded ICC profile or PNG sRGB chunk found; embed sRGB profile for consistent rendering."),
            "unrecognized": (warnings, "UNRECOGNIZED_ICC_PROFILE", f"Embedded ICC profile could not be confirmed as sRGB ({icc_info['description'] or icc_info['color_space']})."),
        }
        if icc_info["status"] in icc_map:
            dst, code, det = icc_map[icc_info["status"]]
            dst.append({"code": code, "detail": det})

        lossless = _is_lossless_image(path, pil_fmt)
        bw = max(1, int(round(min(w, h) * 0.04)))
        alpha_mask_ring = raw_alpha_ring = raw_rgb_ring = None
        if mode in ("RGBA", "LA") and role == "white_bg_main":
            rgba_im = active.convert("RGBA")
            rgba = np.asarray(rgba_im)
            a = rgba[:, :, 3]
            raw_alpha_ring = np.concatenate([a[:bw, :].ravel(), a[-bw:, :].ravel(), a[:, :bw].ravel(), a[:, -bw:].ravel()])
            raw_rgb_ring = np.vstack([rgba[:bw, :, :3].reshape(-1, 3), rgba[-bw:, :, :3].reshape(-1, 3), rgba[:, :bw, :3].reshape(-1, 3), rgba[:, -bw:, :3].reshape(-1, 3)])
            alpha_mask_ring = raw_alpha_ring >= 250
            if float(np.mean(raw_alpha_ring < 250)) > 0.02:
                warnings.append({"code": "TRANSPARENT_BG_ON_WHITE_MAIN", "detail": "white_bg_main has transparent border; flatten onto solid RGB(255,255,255) for final upload."})
            bg = Image.new("RGB", (w, h), (255, 255, 255))
            bg.paste(rgba_im, mask=rgba_im.split()[3])
            rgb_arr = np.asarray(bg)
        else:
            rgb_arr = np.asarray(active.convert("RGB"))

        mean_luma = float(np.mean(0.299 * rgb_arr[:, :, 0] + 0.587 * rgb_arr[:, :, 1] + 0.114 * rgb_arr[:, :, 2]))
        occupancy = None
        border_median = None
        if role == "white_bg_main":
            ring = np.vstack([rgb_arr[:bw, :, :].reshape(-1, 3), rgb_arr[-bw:, :, :].reshape(-1, 3), rgb_arr[:, :bw, :].reshape(-1, 3), rgb_arr[:, -bw:, :].reshape(-1, 3)])
            opaque = ring[alpha_mask_ring] if (alpha_mask_ring is not None and np.any(alpha_mask_ring)) else ring
            border_median, comp_med = [int(v) for v in np.median(opaque, axis=0)], [int(v) for v in np.median(ring, axis=0)]
            med_fl, px_fl, r_lim = (255, 255, 0.005) if lossless else (253, 252, 0.02)
            imp, cimp = float(np.mean(np.any(opaque < px_fl, axis=1))), float(np.mean(np.any(ring < px_fl, axis=1)))
            raw_tint = False
            if raw_alpha_ring is not None and raw_rgb_ring is not None:
                vis_raw = raw_rgb_ring[raw_alpha_ring > 0]
                if vis_raw.size > 0 and (int(np.min(np.median(vis_raw, axis=0))) < px_fl or float(np.mean(np.any(vis_raw < px_fl, axis=1))) > r_lim):
                    raw_tint = True
            if raw_tint or min(border_median) < med_fl or imp > r_lim or min(comp_med) < med_fl or cimp > r_lim:
                findings.append({"code": "WHITE_BG_IMPURE", "detail": f"Border median RGB={border_median} (composited={comp_med}), non-white ratio={max(imp, cimp):.3f} (mode={'lossless' if lossless else 'lossy'}, limit={r_lim}), raw_tint_impure={raw_tint}."})
            elif not lossless and (min(border_median) < 255 or min(comp_med) < 255):
                warnings.append({"code": "WHITE_BG_NEAR_WHITE_LOSSY", "detail": f"Lossy border median RGB={border_median} is slightly below 255 (within JPEG tolerance)."})

            fg_mask = np.any(rgb_arr < 245, axis=2)
            near_white = False
            act_mask: Any = fg_mask
            if not np.any(fg_mask):
                soft = np.any(rgb_arr < 254, axis=2)
                if np.any(soft):
                    act_mask, near_white = soft, True
                    warnings.append({"code": "WHITE_ON_WHITE_LOW_CONTRAST", "detail": "Near-white subject on white background detected; verify silhouette & contact shadow manually."})
                else:
                    act_mask = None
                    findings.append({"code": "LOW_CONTRAST_SUBJECT", "detail": "No non-white foreground pixels detected on white_bg_main."})
            if act_mask is not None:
                bbox, frag, _, _ = _compute_fg_components(act_mask, w, h)
                if frag:
                    findings.append({"code": "FRAGMENTED_SUBJECT_BYPASS", "detail": "Sparse fragmented foreground dots detected across canvas; cannot substitute for a cohesive product subject."})
                if bbox is not None:
                    x0, y0, x1, y1 = bbox
                    ex_p, ey_p = max(1, int(round(w * 0.01))), max(1, int(round(h * 0.01)))
                    if x0 < ex_p or x1 >= w - ex_p or y0 < ey_p or y1 >= h - ey_p:
                        findings.append({"code": "SUBJECT_CLIPPED", "detail": f"Foreground bbox ({x0},{y0})-({x1},{y1}) touches outer 1% edge of {w}x{h}."})
                    occupancy = round(max((x1 - x0 + 1) / w, (y1 - y0 + 1) / h), 4)
                    min_occ = float(preset["min_occupancy"])
                    if occupancy < 0.65 or occupancy > 0.96:
                        findings.append({"code": "SUBJECT_OCCUPANCY_OUT_OF_RANGE", "detail": f"Subject occupancy={occupancy:.3f} outside hard bounds [0.65, 0.96]{' (near-white subject)' if near_white else ''}."})
                    elif platform == "amazon_us" and occupancy < min_occ:
                        findings.append({"code": "BELOW_AMAZON_85_FLOOR", "detail": f"Subject occupancy={occupancy:.3f} < {min_occ:.2f} Amazon main image hard floor."})
                    elif occupancy < min_occ:
                        warnings.append({"code": "OCCUPANCY_BELOW_TARGET", "detail": f"Subject occupancy={occupancy:.3f} < {min_occ:.2f} recommended target."})

    return {
        "file": path.name, "width": w, "height": h, "raw_width": rw, "raw_height": rh,
        "exif_orientation": ori, "exif_transposed": transposed, "mode": mode,
        "icc_profile": icc_info, "mean_luma": round(mean_luma, 2), "border_median_rgb": border_median,
        "subject_occupancy": occupancy, "pixel_checks_run": True, "pass": not findings,
        "errors": findings, "warnings": warnings,
    }


def _build_contact_grid(paths: list[Path], out_path: Path, gap_px: int = 6, tile_size: int = 360) -> dict[str, Any]:
    from PIL import Image, ImageOps

    cols = min(4, max(1, len(paths)))
    rows = math.ceil(len(paths) / cols)
    cw, ch = cols * tile_size + (cols + 1) * gap_px, rows * tile_size + (rows + 1) * gap_px
    canvas = Image.new("RGB", (cw, ch), (235, 237, 240))
    for idx, p in enumerate(paths):
        r, c = divmod(idx, cols)
        with Image.open(p) as im:
            fitted = ImageOps.contain(ImageOps.exif_transpose(im).convert("RGB"), (tile_size, tile_size))
            tile = Image.new("RGB", (tile_size, tile_size), (255, 255, 255))
            tile.paste(fitted, ((tile_size - fitted.width) // 2, (tile_size - fitted.height) // 2))
            canvas.paste(tile, (gap_px + c * (tile_size + gap_px), gap_px + r * (tile_size + gap_px)))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, quality=92)
    return {"path": str(out_path), "width": cw, "height": ch, "gap_px": gap_px, "tiles": len(paths)}


def _build_mobile_preview(paths: list[Path], out_path: Path, target_width: int = 375, gap_px: int = 6) -> dict[str, Any]:
    from PIL import Image, ImageOps

    strips = []
    for p in paths:
        with Image.open(p) as im:
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            strips.append(rgb.resize((target_width, max(1, int(round(rgb.height * (target_width / rgb.width))))), Image.Resampling.LANCZOS))
    total_h = sum(s.height for s in strips) + gap_px * max(0, len(strips) - 1)
    canvas = Image.new("RGB", (target_width, max(1, total_h)), (240, 240, 240))
    y = 0
    for s in strips:
        canvas.paste(s, (0, y))
        y += s.height + gap_px
    out_path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(out_path, quality=90)
    return {"path": str(out_path), "width": target_width, "height": total_h, "images": len(strips)}


def _rect_iou(a: tuple[int, int, int, int], b: tuple[int, int, int, int]) -> float:
    ix0, iy0, ix1, iy1 = max(a[0], b[0]), max(a[1], b[1]), min(a[2], b[2]), min(a[3], b[3])
    if ix1 <= ix0 or iy1 <= iy0:
        return 0.0
    inter = (ix1 - ix0) * (iy1 - iy0)
    return inter / float(max(1, (a[2] - a[0]) * (a[3] - a[1])) + max(1, (b[2] - b[0]) * (b[3] - b[1])) - inter)


def _clamp_crop_rect(cx: int, cy: int, cw: int, ch: int, w: int, h: int) -> tuple[int, int, int, int]:
    cw, ch = min(cw, w), min(ch, h)
    x0, y0 = max(0, min(w - cw, cx - cw // 2)), max(0, min(h - ch, cy - ch // 2))
    return (x0, y0, x0 + cw, y0 + ch)


def _collect_forbidden_zoom_roots(target: Path) -> list[Path]:
    base_dir = target if target.is_dir() else target.parent
    roots, dnames, cur = [base_dir], set(LAYERED_DELIVERY_SUBDIRS) | {"04_overlays_source"}, base_dir
    for _ in range(5):
        if cur.name in dnames:
            for cand in (cur, cur.parent):
                if cand not in roots:
                    roots.append(cand)
        if cur.parent == cur:
            break
        cur = cur.parent
    return roots


def _generate_zoom_crops(paths: list[Path], zoom_dir: Path, *, forbidden_roots: list[Path]) -> dict[str, Any]:
    from PIL import Image, ImageOps
    import numpy as np

    if zoom_dir.exists() and not zoom_dir.is_dir():
        raise ValueError(f"ZOOM_CROPS_INVALID_DIR: --zoom-crops ({zoom_dir}) exists and is not a directory.")
    z_res = zoom_dir.resolve()
    for froot in forbidden_roots:
        fr = froot.resolve()
        if z_res == fr or z_res.is_relative_to(fr):
            raise ValueError(f"ZOOM_CROPS_INSIDE_DELIVERY_DIR: --zoom-crops ({zoom_dir}) must reside outside delivery/target directory ({froot}).")
    if any(part in LAYERED_DELIVERY_SUBDIRS for part in z_res.parts) or (zoom_dir.is_dir() and any((zoom_dir / sub).is_dir() for sub in LAYERED_DELIVERY_SUBDIRS)):
        raise ValueError(f"ZOOM_CROPS_INSIDE_DELIVERY_DIR: --zoom-crops ({zoom_dir}) cannot target a delivery layer folder.")
    if zoom_dir.is_dir() and ((zoom_dir / "zoom_crops_manifest.json").exists() or any(f.is_file() and f.name.lower().endswith("_2x.png") for f in zoom_dir.iterdir())):
        raise ValueError(f"ZOOM_CROPS_OUTPUT_EXISTS: --zoom-crops directory ({zoom_dir}) already contains prior zoom crops or zoom_crops_manifest.json; use a fresh isolated directory.")

    for p in paths:
        pm = p.parent / "zoom_crops_manifest.json"
        if pm.is_file():
            try:
                m_obj = load_json_strict(pm.read_text(encoding="utf-8"))
                if p.name in {str(it.get("output_file", "")) for it in (m_obj.get("items") or []) if isinstance(it, dict)}:
                    raise ValueError(f"RECURSIVE_ZOOM_CROP_FORBIDDEN: input {p.name} is already a generated zoom crop.")
            except (OSError, ValueError, json.JSONDecodeError) as exc:
                if "RECURSIVE_ZOOM_CROP_FORBIDDEN" in str(exc):
                    raise
        if re.search(r"_[0-9a-f]{8}_c\d{2}_(?:center|high_contrast)_2x\.png$", p.name, re.IGNORECASE):
            raise ValueError(f"RECURSIVE_ZOOM_CROP_FORBIDDEN: input {p.name} matches generated 2x zoom crop naming.")

    staged: list[tuple[Path, Any, dict[str, Any]]] = []
    used_names: set[str] = set()
    for p in paths:
        src_sha = hashlib.sha256(p.read_bytes()).hexdigest()
        with Image.open(p) as im:
            raw_size = im.size
            try:
                ex = im.getexif()
                ori = int(ex.get(274, 1) or 1) if ex else 1
            except Exception:
                ori = 1
            rgb = ImageOps.exif_transpose(im).convert("RGB")
            w, h = rgb.size
            arr = np.asarray(rgb, dtype=np.float32)

        luma = 0.299 * arr[:, :, 0] + 0.587 * arr[:, :, 1] + 0.114 * arr[:, :, 2]
        grad = np.abs(np.diff(luma, axis=1, prepend=luma[:, :1])) + np.abs(np.diff(luma, axis=0, prepend=luma[:1, :]))
        cw, ch = max(64, min(w, min(400, int(round(w * 0.25))))), max(64, min(h, min(400, int(round(h * 0.25)))))
        crect = _clamp_crop_rect(w // 2, h // 2, cw, ch, w, h)
        selected: list[tuple[tuple[int, int, int, int], str, float]] = [(crect, "center", float(np.mean(grad[crect[1]:crect[3], crect[0]:crect[2]])))]

        cands: list[tuple[float, tuple[int, int, int, int]]] = []
        for gy_i in range(4):
            ya, yb = int(round(gy_i * h / 4)), int(round((gy_i + 1) * h / 4))
            for gx_i in range(4):
                xa, xb = int(round(gx_i * w / 4)), int(round((gx_i + 1) * w / 4))
                patch = grad[ya:yb, xa:xb]
                if patch.size and (sc := float(np.mean(patch))) >= 3.0:
                    cands.append((sc, _clamp_crop_rect((xa + xb) // 2, (ya + yb) // 2, cw, ch, w, h)))
        for sc, rect in sorted(cands, key=lambda x: x[0], reverse=True):
            if len(selected) >= 4:
                break
            if not any(_rect_iou(rect, er) >= 0.35 for er, _, _ in selected):
                selected.append((rect, "high_contrast", sc))

        ptag = hashlib.sha256(f"{p.resolve().as_posix()}:{src_sha}".encode("utf-8")).hexdigest()[:8]
        stem = re.sub(r"[^A-Za-z0-9._-]+", "_", p.stem).strip("_") or "image"
        for cidx, (rect, basis, sc) in enumerate(selected, 1):
            x0, y0, x1, y1 = rect
            crop_im = rgb.crop(rect)
            zoomed = crop_im.resize((crop_im.width * 2, crop_im.height * 2), Image.Resampling.NEAREST)
            out_name = f"{stem}_{ptag}_c{cidx:02d}_{basis}_2x.png"
            while out_name in used_names:
                out_name = f"{stem}_{ptag}_{len(used_names)}_c{cidx:02d}_{basis}_2x.png"
            used_names.add(out_name)
            out_path = zoom_dir / out_name
            if out_path.exists():
                raise ValueError(f"ZOOM_CROPS_OUTPUT_EXISTS: target crop file already exists ({out_name}); refusing silent overwrite.")
            staged.append((out_path, zoomed, {
                "source_file": p.name, "source_sha256": src_sha, "raw_size": [raw_size[0], raw_size[1]],
                "source_size": [w, h], "exif_transposed": ori != 1, "crop_rect": [x0, y0, x1, y1],
                "zoom_scale": 2, "resampling": "nearest", "selection_basis": basis, "contrast_score": round(sc, 3),
                "output_file": out_name, "output_size": [zoomed.width, zoomed.height],
            }))

    zoom_dir.mkdir(parents=True, exist_ok=True)
    items: list[dict[str, Any]] = []
    for out_path, zoomed, meta in staged:
        with out_path.open("xb") as fh:
            zoomed.save(fh, format="PNG", compress_level=6)
        items.append(meta)
    manifest = {"schema_version": "1.0", "scale_factor": 2, "resampling": "nearest", "auto_sets_logo_2x_verified": False, "crop_count": len(items), "items": items}
    mpath = zoom_dir / "zoom_crops_manifest.json"
    with mpath.open("xb") as mfh:
        mfh.write((json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8"))
    return {"qa_dir": str(zoom_dir), "manifest_path": str(mpath), "crop_count": len(items), "auto_sets_logo_2x_verified": False, "items": items}


def _check_duplicate_carousel_slides(paths: list[Path], out_errors: list[dict[str, str]], rel_base: Path | None = None) -> None:
    seen: dict[str, str] = {}
    for p in paths:
        try:
            digest = hashlib.sha256(p.read_bytes()).hexdigest()
        except OSError:
            continue
        disp = p.relative_to(rel_base).as_posix() if rel_base else p.name
        if digest in seen:
            out_errors.append({"code": "DUPLICATE_SLIDE_IMAGE", "detail": f"Carousel slide '{disp}' duplicates identical image bytes of '{seen[digest]}' (SHA-256={digest[:12]}...)."})
        else:
            seen[digest] = disp


def probe_target(
    target: Path,
    *,
    role: str = "scene_hero",
    platform: str = "amazon_us",
    grid_out: Path | None = None,
    mobile_out: Path | None = None,
    zoom_crops_dir: Path | None = None,
    force_stdlib: bool = False,
) -> dict[str, Any]:
    excl = {p.resolve() for p in (grid_out, mobile_out) if p is not None and p.name.lower() in RESERVED_PREVIEW_NAMES}
    if target.is_file():
        paths = [target]
    elif target.is_dir():
        paths = sorted(p for p in target.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXTS and p.resolve() not in excl)
    else:
        return {"pass": False, "error": f"Path not found: {target}", "results": []}
    if not paths:
        return {"pass": False, "error": f"No image files ({sorted(IMAGE_EXTS)}) found in {target}", "results": []}

    in_res = {p.resolve() for p in paths}
    for out_opt in (grid_out, mobile_out):
        if out_opt is not None and out_opt.resolve() in in_res:
            return {"pass": False, "error": f"OUTPUT_OVERWRITES_INPUT: preview output {out_opt} matches an input image.", "results": []}

    results = [probe_single_image(p, role=role, platform=platform, force_stdlib=force_stdlib) for p in paths]
    batch_errors: list[dict[str, str]] = []
    batch_warnings: list[dict[str, str]] = []
    vdims = {(r["width"], r["height"]) for r in results if r["width"] > 0 and r["height"] > 0}
    vwidths = {w for w, _ in vdims}
    if len(results) > 1 and len(vdims) > 1:
        if platform == "taobao_pdp" and role == "pdp_callout" and vwidths.issubset({750, 790}):
            if len(vwidths) > 1:
                batch_errors.append({"code": "SIBLING_DIMENSION_MISMATCH", "detail": f"Inconsistent Taobao slice widths across batch (do not mix 750px and 790px): {sorted(vwidths)}."})
        else:
            batch_errors.append({"code": "SIBLING_DIMENSION_MISMATCH", "detail": f"Inconsistent sibling dimensions across batch: {sorted(vdims)}."})
    if len(paths) > 1 and (role == "carousel_slide" or platform in CAROUSEL_PLATFORMS):
        _check_duplicate_carousel_slides(paths, batch_errors)
    lumas = [r["mean_luma"] for r in results if "mean_luma" in r]
    if len(lumas) > 1 and (max(lumas) - min(lumas) > 45.0):
        batch_warnings.append({"code": "SIBLING_LUMA_DRIFT", "detail": f"High luminance drift across batch ({min(lumas):.1f}..{max(lumas):.1f})."})

    extras: dict[str, Any] = {}
    decodable = [p for p, r in zip(paths, results) if r.get("pixel_checks_run")]
    if grid_out and decodable:
        extras["contact_grid"] = _build_contact_grid(decodable, grid_out, gap_px=6)
    if mobile_out and decodable:
        extras["mobile_preview"] = _build_mobile_preview(decodable, mobile_out, target_width=375)
    if zoom_crops_dir is not None:
        if not decodable:
            batch_errors.append({"code": "ZOOM_CROPS_UNAVAILABLE", "detail": "Cannot generate 2x zoom crops because no decodable images were probed with Pillow/NumPy."})
        else:
            try:
                extras["zoom_crops"] = _generate_zoom_crops(decodable, zoom_crops_dir, forbidden_roots=_collect_forbidden_zoom_roots(target))
            except (ValueError, FileExistsError) as exc:
                code = str(exc).split(":", 1)[0].strip() if ":" in str(exc) else "ZOOM_CROPS_ERROR"
                batch_errors.append({"code": code, "detail": str(exc)})

    return {
        "pass": all(r["pass"] for r in results) and not batch_errors,
        "count": len(results), "platform": platform, "role": role,
        "results": results, "batch_errors": batch_errors, "batch_warnings": batch_warnings, **extras,
    }


def _norm_fmt(ext_or_fmt: str) -> str:
    s = ext_or_fmt.lower().lstrip(".")
    return "jpg" if s == "jpeg" else s


def verify_delivery(
    suite_path: Path,
    delivery_dir: Path,
    *,
    force_stdlib: bool = False,
    strict_project: bool = False,
    strict_delivery: bool = False,
    zoom_crops_dir: Path | None = None,
) -> dict[str, Any]:
    if not suite_path.exists():
        return {"pass": False, "error": f"Suite file not found: {suite_path}", "errors": [{"code": "SUITE_NOT_FOUND", "detail": f"Suite file not found: {suite_path}"}], "warnings": [], "shots": []}
    try:
        suite_obj = load_json_strict(suite_path.read_text(encoding="utf-8"))
    except (ValueError, json.JSONDecodeError) as exc:
        return {"pass": False, "error": f"Invalid JSON in {suite_path}: {exc}", "errors": [{"code": "INVALID_SUITE_JSON", "detail": str(exc)}], "warnings": [], "shots": []}

    enforce_strict = bool(strict_project or strict_delivery)
    plan_res = analyze_image_suite(suite_obj, label=suite_path.name, strict_project=enforce_strict)
    errors = [{"code": "INVALID_SUITE", "detail": e} for e in plan_res["errors"]]
    warnings = [{"code": "SUITE_WARNING", "detail": w} for w in plan_res["warnings"]]
    if not isinstance(suite_obj, dict):
        return {"pass": False, "errors": errors, "warnings": warnings, "shots": []}
    if not delivery_dir.is_dir():
        errors.append({"code": "DELIVERY_DIR_NOT_FOUND", "detail": f"Delivery directory not found: {delivery_dir}"})
        return {"pass": False, "suite_id": suite_obj.get("suite_id"), "platform": suite_obj.get("platform"), "delivery_dir": str(delivery_dir), "layered": False, "expected_shots": len(suite_obj.get("shots", [])) if isinstance(suite_obj.get("shots"), list) else 0, "matched_shots": 0, "errors": errors, "warnings": warnings, "shots": []}

    sv_obj = suite_obj.get("sourcing_verification")
    smode = sv_obj.get("mode") if isinstance(sv_obj, dict) and sv_obj.get("mode") in SOURCING_MODES else None
    qa = suite_obj.get("qa_checklist")
    reported_qa: set[str] = set()
    if isinstance(qa, dict):
        if strict_delivery:
            for k in sorted(_required_strict_delivery_qa_keys(suite_obj, smode)):
                if qa.get(k) is not True:
                    reported_qa.add(k)
                    errors.append({"code": "QA_CHECKLIST_INCOMPLETE", "detail": f"{'Applicable' if k not in qa else 'Required'} qa_checklist.{k} {'is missing and ' if k not in qa else ''}must be true for strict delivery."})
        for k, v in sorted(qa.items()):
            if v is False and k not in reported_qa:
                warnings.append({"code": "QA_CHECKLIST_INCOMPLETE", "detail": f"qa_checklist.{k} is false."})

    shots = suite_obj.get("shots") if isinstance(suite_obj.get("shots"), list) else []
    present_layers = [delivery_dir / n for n in LAYERED_DELIVERY_SUBDIRS if (delivery_dir / n).is_dir()]
    scan_dirs = present_layers or [delivery_dir]
    collected = [p for d in scan_dirs for p in sorted(d.iterdir()) if p.is_file() and p.suffix.lower() in IMAGE_EXTS and p.name.lower() not in RESERVED_PREVIEW_NAMES]

    suite_plat = str(suite_obj.get("platform") or "amazon_us")
    suite_fmt = _norm_fmt(str(suite_obj.get("deliverable_format") or ""))
    matched_files: set[Path] = set()
    file_to_shot: dict[Path, str] = {}
    shot_to_file: dict[str, Path] = {}
    decodable_matched: list[Path] = []
    shot_results: list[dict[str, Any]] = []
    matched_count = 0

    for shot in shots:
        if not isinstance(shot, dict):
            continue
        sid, role = str(shot.get("id") or ""), str(shot.get("role") or "scene_hero")
        exp_w, exp_h = shot.get("width"), shot.get("height")
        exp_fmt = _norm_fmt(str(shot.get("deliverable_format") or suite_fmt))
        out_f = shot.get("output_file")
        if isinstance(out_f, str) and out_f.strip():
            norm_out, out_err = _normalize_output_file_spec(out_f)
            if out_err or norm_out is None:
                errors.append({"code": "INVALID_OUTPUT_FILE_PATH", "detail": f"Shot '{sid}' output_file {out_err}."})
                shot_results.append({"id": sid, "role": role, "status": "invalid_path", "files": []})
                continue
            matches = [p for p in collected if (p.relative_to(delivery_dir).as_posix() == norm_out if "/" in norm_out else p.name == norm_out)]
        else:
            tok_re = re.compile(rf"(?<![A-Za-z0-9]){re.escape(sid)}(?![A-Za-z0-9])")
            matches = [p for p in collected if tok_re.search(p.stem)]

        if not matches:
            errors.append({"code": "MISSING_DELIVERABLE_FOR_SHOT", "detail": f"No deliverable image found for shot '{sid}'."})
            shot_results.append({"id": sid, "role": role, "status": "missing", "files": []})
            continue
        if len(matches) > 1:
            rnames = [p.relative_to(delivery_dir).as_posix() for p in matches]
            matched_files.update(matches)
            errors.append({"code": "DUPLICATE_DELIVERABLE_FOR_SHOT", "detail": f"Multiple deliverable images matched shot '{sid}': {rnames}."})
            shot_results.append({"id": sid, "role": role, "status": "duplicate", "files": rnames})
            continue

        fp = matches[0]
        rel_fp = fp.relative_to(delivery_dir).as_posix()
        if fp in file_to_shot:
            dup_err = {"code": "SHARED_DELIVERABLE_FILE", "detail": f"Deliverable file '{rel_fp}' is already mapped to shot '{file_to_shot[fp]}' and cannot also satisfy shot '{sid}'."}
            errors.append(dup_err)
            shot_results.append({"id": sid, "role": role, "file": rel_fp, "status": "duplicate_file_reuse", "errors": [dup_err], "warnings": []})
            continue

        file_to_shot[fp], shot_to_file[sid] = sid, fp
        matched_files.add(fp)
        matched_count += 1
        pres = probe_single_image(fp, role=role, platform=suite_plat, force_stdlib=force_stdlib)
        if pres.get("pixel_checks_run"):
            decodable_matched.append(fp)
        serrs = list(pres.get("errors", []))
        swarns: list[dict[str, str]] = []
        for w in pres.get("warnings", []):
            (serrs if (strict_delivery and w.get("code") in ("CORRUPT_ICC_PROFILE", "UNRECOGNIZED_ICC_PROFILE")) else swarns).append(w)
        pw, ph = pres.get("width", 0), pres.get("height", 0)
        if pw > 0 and ph > 0 and is_strict_int(exp_w) and is_strict_int(exp_h) and (pw != int(exp_w) or ph != int(exp_h)):
            serrs.append({"code": "MANIFEST_DIMENSION_MISMATCH", "detail": f"Shot '{sid}' ({rel_fp}) expected {exp_w}x{exp_h}, got {pw}x{ph}."})
        if exp_fmt and _norm_fmt(fp.suffix) != exp_fmt:
            serrs.append({"code": "MANIFEST_FORMAT_MISMATCH", "detail": f"Shot '{sid}' ({rel_fp}) expected format '{exp_fmt}', got '{_norm_fmt(fp.suffix)}'."})
        errors.extend(serrs)
        warnings.extend(swarns)
        shot_results.append({"id": sid, "role": role, "file": rel_fp, "status": "ok" if not serrs else "failed", "probe": pres, "errors": serrs, "warnings": swarns})

    if len(shot_to_file) > 1 and (suite_plat in CAROUSEL_PLATFORMS or any(isinstance(s, dict) and s.get("role") == "carousel_slide" for s in shots)):
        _check_duplicate_carousel_slides(list(shot_to_file.values()), errors, rel_base=delivery_dir)

    shot_refs_d: dict[str, list[str]] = {}
    seen_d: set[str] = set()
    shot_by_id: dict[str, dict[str, Any]] = {}
    for s in shots:
        if isinstance(s, dict) and isinstance(s.get("id"), str) and s["id"].strip():
            sid = s["id"]
            seen_d.add(sid)
            shot_by_id[sid] = s
            shot_refs_d[sid] = [rf.split(":", 1)[1] for rf in (s.get("refs") if isinstance(s.get("refs"), list) else []) if isinstance(rf, str) and rf.startswith("@shot:")]
    used_roots_d, downstream_of_d = _compute_shot_roots_and_downstream(shot_refs_d, seen_d)
    tracked_roots = set(used_roots_d)
    if isinstance(suite_obj.get("per_sku_anchors"), dict):
        tracked_roots.update(v for v in suite_obj["per_sku_anchors"].values() if isinstance(v, str) and v in seen_d)

    def _emit_sd(item: dict[str, str]) -> None:
        (errors if strict_delivery else warnings).append(item)

    def _verify_anchor(root_id: str, rec: dict[str, Any], require_sha: bool) -> None:
        decl_sha = rec.get("asset_sha256") or rec.get("approved_sha256")
        inv_on_chg = rec.get("invalidate_downstream_on_change")
        if inv_on_chg is False and strict_delivery and downstream_of_d.get(root_id):
            errors.append({"code": "ANCHOR_INVALIDATION_DISABLED", "detail": f"anchor_approval for '{root_id}' must not disable invalidate_downstream_on_change in strict delivery."})
        if rec.get("downstream_invalidated") is True:
            _emit_sd({"code": "ANCHOR_DOWNSTREAM_INVALIDATED", "detail": f"Root anchor '{root_id}' marks downstream shots invalidated; re-verify downstream derivatives."})
        if not decl_sha:
            if require_sha and strict_delivery:
                errors.append({"code": "ANCHOR_SHA256_MISSING", "detail": f"anchor_approval for root anchor '{root_id}' must record asset_sha256/approved_sha256 for strict delivery."})
            return
        if not isinstance(decl_sha, str) or not SHA256_HEX_RE.match(decl_sha.strip()) or root_id not in shot_to_file:
            return
        afp = shot_to_file[root_id]
        actual_sha = hashlib.sha256(afp.read_bytes()).hexdigest()
        if actual_sha.lower() != decl_sha.strip().lower():
            errors.append({"code": "ANCHOR_SHA256_MISMATCH", "detail": f"Delivered root anchor '{root_id}' ({afp.name}) SHA-256 {actual_sha[:12]}... != approved {decl_sha.strip().lower()[:12]}...."})
            if inv_on_chg is not False and downstream_of_d.get(root_id):
                errors.append({"code": "ANCHOR_DOWNSTREAM_INVALIDATED", "detail": f"Root anchor '{root_id}' changed; downstream shots {sorted(downstream_of_d[root_id])} are invalidated."})
        for d_sid in sorted(downstream_of_d.get(root_id, set())):
            d_sha = (shot_by_id.get(d_sid) or {}).get("anchor_sha256") or (shot_by_id.get(d_sid) or {}).get("parent_anchor_sha256")
            if isinstance(d_sha, str) and SHA256_HEX_RE.match(d_sha.strip()) and d_sha.strip().lower() != actual_sha.lower():
                errors.append({"code": "ANCHOR_DOWNSTREAM_INVALIDATED", "detail": f"Downstream shot '{d_sid}' references stale anchor SHA-256 {d_sha.strip().lower()[:12]}... != delivered '{root_id}' {actual_sha[:12]}...."})

    aa = suite_obj.get("anchor_approval")
    if tracked_roots:
        if not isinstance(aa, dict):
            _emit_sd({"code": "ANCHOR_APPROVAL_PENDING", "detail": "anchor_approval is required when shots reference @shot:* or per_sku_anchors in strict delivery."})
        else:
            for root_id in sorted(tracked_roots):
                rec = next((aa[mk][root_id] for mk in ("per_sku_approvals", "anchors") if isinstance(aa.get(mk), dict) and isinstance(aa[mk].get(root_id), dict)), aa if aa.get("anchor_shot_id") == root_id else None)
                if rec is None:
                    _emit_sd({"code": "ANCHOR_APPROVAL_MISMATCH", "detail": f"Root anchor shot '{root_id}' used by downstream shots is not covered by anchor_approval."})
                    continue
                if rec.get("approved") is not True:
                    _emit_sd({"code": "ANCHOR_APPROVAL_PENDING", "detail": f"anchor_approval for root anchor '{root_id}' must be approved=true for strict delivery."})
                _verify_anchor(root_id, rec, require_sha=True)
    elif isinstance(aa, dict):
        if aa.get("approved") is not True:
            _emit_sd({"code": "ANCHOR_APPROVAL_PENDING", "detail": "anchor_approval.approved must be true for strict delivery." if strict_delivery else "anchor_approval.approved is false."})
        if isinstance(aa.get("anchor_shot_id"), str) and aa["anchor_shot_id"] in seen_d:
            _verify_anchor(aa["anchor_shot_id"], aa, require_sha=False)

    for p in collected:
        if p not in matched_files:
            errors.append({"code": "ORPHAN_DELIVERABLE_FILE", "detail": f"Deliverable file '{p.relative_to(delivery_dir).as_posix()}' does not match any shot in {suite_path.name}."})

    extras: dict[str, Any] = {}
    if zoom_crops_dir is not None:
        if not decodable_matched:
            errors.append({"code": "ZOOM_CROPS_UNAVAILABLE", "detail": "Cannot generate 2x zoom crops without decodable matched deliverable images."})
        else:
            try:
                extras["zoom_crops"] = _generate_zoom_crops(decodable_matched, zoom_crops_dir, forbidden_roots=[delivery_dir])
            except (ValueError, FileExistsError) as exc:
                code = str(exc).split(":", 1)[0].strip() if ":" in str(exc) else "ZOOM_CROPS_ERROR"
                errors.append({"code": code, "detail": str(exc)})

    return {
        "pass": not errors, "suite_id": suite_obj.get("suite_id"), "platform": suite_plat,
        "delivery_dir": str(delivery_dir), "layered": bool(present_layers),
        "strict_project": enforce_strict, "strict_delivery": strict_delivery,
        "expected_shots": len(shots), "matched_shots": matched_count,
        "errors": errors, "warnings": warnings, "shots": shot_results, **extras,
    }


def scaffold_suite(platform: str, out_dir: Path, suite_id: str | None = None, *, force: bool = False) -> Path:
    out_path = out_dir / "image_suite.json"
    if out_path.exists() and not force:
        raise FileExistsError(f"Refusing to overwrite existing {out_path} without force=True (--force).")
    preset = PLATFORM_PRESETS[platform]
    w, h = int(preset["width"]), int(preset["height"])
    ov_base = lambda oid, role, text: {
        "id": oid, "layer": "code_overlay", "role": role, "text": text, "claim_evidence": "spec_sheet",
        "safe_margin_pct": 8, "max_width_px": math.floor(w * 0.80), "auto_wrap": True,
        **({"safe_bottom_px": 180} if platform == "tiktok_carousel" else {}),
    }
    if platform in CAROUSEL_PLATFORMS:
        shots = [
            {"id": "IMG01", "role": "carousel_slide", "capability": "image.brand_commercial", "aspect_ratio": preset["aspect_ratio"], "width": w, "height": h, "refs": ["refs/SKU-001_front.png"], "prompt": "Everyday candid cover photo of the matte slate grey SKU centered in clean natural 5500K window light on a matte countertop, grounded contact shadow, clear upper negative space reserved for vector headline overlay, zero baked-in text.", "text_overlays": [ov_base("OV01", "headline", "Replace With Verified Hook")], "est_cost": 0.05},
            {"id": "IMG02", "role": "carousel_slide", "capability": "image.realism_reflock", "aspect_ratio": preset["aspect_ratio"], "width": w, "height": h, "refs": ["@shot:IMG01", "refs/SKU-001_front.png"], "prompt": "Everyday candid detail photo of the matte slate grey SKU on a light oak surface matching the cover lighting, neutral 5500K window light, strong dark contact shadow, clean uncluttered side negative space reserved for vector overlay text.", "text_overlays": [ov_base("OV02", "callout", "Replace With Verified Feature")], "est_cost": 0.05},
        ]
    else:
        shots = [
            {"id": "IMG01", "role": "white_bg_main", "capability": "image.brand_commercial", "aspect_ratio": preset["aspect_ratio"], "width": w, "height": h, "refs": ["refs/SKU-001_front.png"], "prompt": "Commercial product photo of the matte slate grey SKU centered upright on pure white RGB(255,255,255), occupying 86 percent of frame height, neutral 5400K key light, soft natural grounded contact shadow, zero overlaid badges or props.", "text_overlays": [], "est_cost": 0.05},
            {"id": "IMG02", "role": "scene_hero", "capability": "image.realism_reflock", "aspect_ratio": preset["aspect_ratio"], "width": w, "height": h, "refs": ["@shot:IMG01", "refs/SKU-001_front.png"], "prompt": "Everyday candid desktop photo of the matte slate grey SKU on a light oak surface, neutral 5500K window light, strong dark contact shadow, clean uncluttered negative space on the left side reserved for vector overlay text.", "text_overlays": [ov_base("OV01", "headline", "Replace With Verified Feature")], "est_cost": 0.05},
        ]
    doc = {
        "schema_version": "1.1", "suite_id": suite_id or f"{platform.upper()}_DEMO_SUITE", "platform": platform,
        "deliverable_format": preset["deliverable_format"], "color_space": "sRGB",
        "market_context": {"target_country": preset["country"], "language_locale": preset["locale"], "currency": preset["currency"], "unit_system": preset["unit_system"], "holiday_window": "evergreen", "ad_disclosure_tag": ""},
        "benchmark_notes": {"pre_gen_checked": False, "source_urls": [], "ecom_sales_evidence": {}, "review_objections_addressed": [], "cold_sku_swap_candidate": False},
        "product_refs": [{"item_id": "SKU-001", "color_name": "matte slate grey", "hex_color": "#4A4F55", "min_short_edge_px": 1000, "watermark_free": True, "visual_lock_anchors": ["Replace with exact physical product geometry and printed logo description."]}],
        "sourcing_verification": {"mode": "direct_brand_or_store", "items": [{"item_id": "SKU-001", "verified_product_source_url": "", "overseas_hot_source_url": "", "same_item_visual_match_verified": False, "same_item_match_features": [], "verified_at": ""}]},
        "capability_bindings": {"image.brand_commercial": ["primary_provider:image_commercial_default"], "image.realism_reflock": ["primary_provider:image_reflock_default"]},
        "shots": shots,
        "anchor_approval": {"anchor_shot_id": "IMG01", "approved": False, "asset_sha256": None, "invalidate_downstream_on_change": True},
        "budget_summary": {"image_est": 0.10, "total_est": 0.10, "cap_limit": 0.12, "require_user_approval_before_paid_run": True},
        "qa_checklist": {k: False for k in sorted(ALL_STANDARD_QA_KEYS)},
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description="Static e-commerce image QA, planning & scaffold toolkit.")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("env", help="Probe local image & shaping environment.").add_argument("--json", action="store_true")

    p_plan = sub.add_parser("plan", help="Validate and summarize an image_suite.json file.")
    p_plan.add_argument("suite")
    p_plan.add_argument("--strict-project", action="store_true")
    p_plan.add_argument("--verify-delivery", default=None)
    p_plan.add_argument("--strict-delivery", action="store_true")
    p_plan.add_argument("--zoom-crops", default=None)
    p_plan.add_argument("--json", action="store_true")

    p_probe = sub.add_parser("probe", help="Inspect static image file or batch directory.")
    p_probe.add_argument("target")
    p_probe.add_argument("--role", choices=sorted(ALLOWED_ROLES), default="scene_hero")
    p_probe.add_argument("--platform", choices=sorted(PLATFORM_PRESETS.keys()), default="amazon_us")
    p_probe.add_argument("--grid", default=None)
    p_probe.add_argument("--mobile-preview", default=None)
    p_probe.add_argument("--zoom-crops", default=None)
    p_probe.add_argument("--suite", default=None)
    p_probe.add_argument("--verify-delivery", action="store_true")
    p_probe.add_argument("--strict-project", action="store_true")
    p_probe.add_argument("--strict-delivery", action="store_true")
    p_probe.add_argument("--json", action="store_true")

    p_scaf = sub.add_parser("scaffold", help="Generate starter image_suite.json.")
    p_scaf.add_argument("--platform", choices=sorted(PLATFORM_PRESETS.keys()), default="amazon_us")
    p_scaf.add_argument("--out", required=True)
    p_scaf.add_argument("--suite-id", default=None)
    p_scaf.add_argument("--force", action="store_true")

    args = parser.parse_args()
    if args.cmd == "env":
        print(json.dumps(_detect_env(), ensure_ascii=False, indent=2))
        return 0
    if args.cmd == "plan":
        if args.strict_delivery and not args.verify_delivery:
            parser.error("--strict-delivery requires --verify-delivery for 'plan'.")
        if args.zoom_crops and not args.verify_delivery:
            parser.error("--zoom-crops requires --verify-delivery for 'plan'.")
        fp = Path(args.suite)
        if not fp.exists():
            print(f"ERROR: file not found: {fp}", file=sys.stderr)
            return 1
        if args.verify_delivery:
            res = verify_delivery(fp, Path(args.verify_delivery), strict_project=args.strict_project, strict_delivery=args.strict_delivery, zoom_crops_dir=Path(args.zoom_crops) if args.zoom_crops else None)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0 if res.get("pass") else 1
        try:
            obj = load_json_strict(fp.read_text(encoding="utf-8"))
        except (ValueError, json.JSONDecodeError) as exc:
            print(f"ERROR: invalid JSON in {fp}: {exc}", file=sys.stderr)
            return 1
        res = analyze_image_suite(obj, label=fp.name, strict_project=args.strict_project)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res["valid"] else 1
    if args.cmd == "probe":
        if args.verify_delivery:
            if not args.suite:
                parser.error("--verify-delivery requires --suite.")
            if args.grid or args.mobile_preview:
                parser.error("--grid and --mobile-preview cannot be combined with --verify-delivery.")
            res = verify_delivery(Path(args.suite), Path(args.target), strict_project=args.strict_project, strict_delivery=args.strict_delivery, zoom_crops_dir=Path(args.zoom_crops) if args.zoom_crops else None)
            print(json.dumps(res, ensure_ascii=False, indent=2))
            return 0 if res.get("pass") else 1
        if args.suite or args.strict_project or args.strict_delivery:
            parser.error("--suite/--strict-project/--strict-delivery require --verify-delivery for 'probe'.")
        res = probe_target(Path(args.target), role=args.role, platform=args.platform, grid_out=Path(args.grid) if args.grid else None, mobile_out=Path(args.mobile_preview) if args.mobile_preview else None, zoom_crops_dir=Path(args.zoom_crops) if args.zoom_crops else None)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0 if res.get("pass") else 1
    if args.cmd == "scaffold":
        try:
            print(str(scaffold_suite(args.platform, Path(args.out), args.suite_id, force=args.force)))
            return 0
        except FileExistsError as exc:
            print(f"ERROR: {exc}", file=sys.stderr)
            return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
