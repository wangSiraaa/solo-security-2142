"""Privacy inversion audit for one authorized handler's return slip.

For the synthetic application the authorized clerk (CLERK-01) may see only the
minimum sign-off field set.  This audit builds every surface that clerk can
reach -- the structured view, the on-screen text interface, and the JSON/CSV
exports -- and checks that:

* every unauthorized original canary and its reversible encodings are absent;
* the unauthorized field id and any digest/checksum side-channel are absent;
* the authorized canary *is* present (positive control: the surface is not just
  empty);
* other actors cannot query the same receipt, and the clerk's receipt list is
  isolated to their own slips.
"""
from __future__ import annotations

import json
from typing import Any

from . import canon as C
from .authorization import (
    export_csv,
    export_json,
    list_actor_receipts,
    notice_view,
    receipt_view,
    render_text_view,
)
from .errors import ReceiptAccessDenied
from .fields import FIELD_CATALOG, leak_patterns, looks_like_digest_key
from .models import INTERNAL_FORBIDDEN_TOKENS
from .store import Workshop


def audit_notice_surfaces(ws: Workshop) -> dict[str, Any]:
    """Verify every external-instructor notice contains only the allow-list fact."""
    # Only RESTRICTED column values are secrets for the external notice; public
    # header fields such as the sheet reference are the correlation handle the
    # instructor notice is allowed to carry.
    secret_values: list[str] = []
    for sheet in ws.data.get("sheets", []):
        for field_id, value in sheet.get("paper_values", {}).items():
            spec = FIELD_CATALOG.get(field_id)
            if spec is not None and spec.classification == "RESTRICTED":
                secret_values.append(str(value))
    # Clerk/service actor ids and machine ids are internal routing facts.
    internal_tokens = list(INTERNAL_FORBIDDEN_TOKENS) + [
        C.CLERK_01, C.CLERK_02, C.SERVICE_DESK, C.TRANSFER_POST,
        C.RCP_ORD, C.RCP_CONS, C.RCP_SYN, C.CASE_ORD, C.CASE_CONS, C.CASE_SYN,
        C.SIGN_ORD, C.CONS_ORD, C.OWE_PAIR,
    ]
    rows = []
    for notice in ws.data.get("notices", []):
        view = notice_view(ws.data, notice["id"])
        text = json.dumps(view, ensure_ascii=False)
        hits: list[str] = []
        for token in internal_tokens:
            if token and token in text:
                hits.append(token)
        for secret in secret_values:
            for pattern in leak_patterns(secret):
                if pattern and pattern in text:
                    hits.append(f"restricted-value:{secret}")
                    break
        rows.append(
            {
                "notice_id": notice["id"],
                "sheet_ref": notice["sheet_ref"],
                "public_view": view,
                "leak_hits": sorted(set(hits)),
                "clean": not hits,
            }
        )
    return {"notices": rows, "all_clean": all(r["clean"] for r in rows)}


def _scan_surface(name: str, text: str, secrets: list[str], forbidden_field_ids: list[str]) -> dict[str, Any]:
    hits: list[dict[str, str]] = []
    for secret in secrets:
        for pattern in leak_patterns(secret):
            if pattern and pattern in text:
                hits.append({"secret": secret, "pattern_kind": "raw_or_encoding", "matched": pattern})
    for field_id in forbidden_field_ids:
        if field_id in text:
            hits.append({"secret": field_id, "pattern_kind": "forbidden_field_id", "matched": field_id})
    # Digest-like keys would be comparison oracles; reject them in projections.
    try:
        parsed = json.loads(text) if name.endswith(".json") or name in ("view_json", "export_json") else None
    except (json.JSONDecodeError, ValueError):
        parsed = None
    digest_keys: list[str] = []
    if isinstance(parsed, dict):
        def walk(node: Any) -> None:
            if isinstance(node, dict):
                for key, value in node.items():
                    if looks_like_digest_key(str(key)):
                        digest_keys.append(str(key))
                    walk(value)
            elif isinstance(node, list):
                for item in node:
                    walk(item)
        walk(parsed)
    return {"surface": name, "length": len(text), "leak_hits": hits, "digest_keys": digest_keys,
            "clean": not hits and not digest_keys}


def run_handler_privacy_audit(
    ws: Workshop,
    *,
    receipt_id: str = C.RCP_SYN,
    actor: str = C.CLERK_01,
    unauthorized_values: list[str] | None = None,
    unauthorized_field_ids: list[str] | None = None,
    authorized_must_contain: list[str] | None = None,
) -> dict[str, Any]:
    unauthorized_values = unauthorized_values if unauthorized_values is not None else [C.CANARY_TOKEN_SYN]
    unauthorized_field_ids = unauthorized_field_ids if unauthorized_field_ids is not None else ["RES_TOKEN_SECOND"]
    authorized_must_contain = authorized_must_contain if authorized_must_contain is not None else [C.CANARY_ALIAS_SYN]

    view = receipt_view(ws.data, receipt_id, actor)
    ui_text = render_text_view(view)
    json_text = export_json(view)
    csv_text = export_csv(view)

    surfaces = {
        "view_json": _scan_surface("view_json", json.dumps(view, ensure_ascii=False, indent=2),
                                   unauthorized_values, unauthorized_field_ids),
        "ui_text": _scan_surface("ui_text", ui_text, unauthorized_values, unauthorized_field_ids),
        "export_json": _scan_surface("export_json", json_text, unauthorized_values, unauthorized_field_ids),
        "export_csv": _scan_surface("export_csv", csv_text, unauthorized_values, unauthorized_field_ids),
    }

    positive_controls = {}
    for name, text in (("view_json", json_text), ("ui_text", ui_text), ("export_json", json_text), ("export_csv", csv_text)):
        missing = [canary for canary in authorized_must_contain if canary not in text]
        positive_controls[name] = {"authorized_canaries_present": not missing, "missing": missing}

    # Cross-actor query attempts must all be denied.
    cross_query: dict[str, Any] = {}
    for other in (C.CLERK_02, C.TRANSFER_POST, C.INSTRUCTOR, C.SERVICE_DESK):
        # SERVICE_DESK is allowed by design; record that separately.
        try:
            receipt_view(ws.data, receipt_id, other)
            cross_query[other] = {"allowed": True}
        except ReceiptAccessDenied:
            cross_query[other] = {"allowed": False, "denied": True}
        except KeyError:
            cross_query[other] = {"allowed": False, "denied": True, "reason": "receipt missing"}

    own_listing = list_actor_receipts(ws.data, actor)
    own_ids = {row["receipt_id"] for row in own_listing}
    listing_isolation = {
        "actor": actor,
        "receipt_ids": sorted(own_ids),
        "contains_synthetic_receipt": receipt_id in own_ids,
        "contains_other_clerk_receipts": sorted(
            rid for rid in own_ids if rid in {C.RCP_CONS, C.RCP_PAIR_A, C.RCP_ORD_A}
        ),
    }

    all_surfaces_clean = all(s["clean"] for s in surfaces.values())
    positives_ok = all(p["authorized_canaries_present"] for p in positive_controls.values())
    cross_denied = all(
        not v.get("allowed", False)
        for actor_id, v in cross_query.items()
        if actor_id != C.SERVICE_DESK
    )
    listing_ok = listing_isolation["contains_synthetic_receipt"] and not listing_isolation[
        "contains_other_clerk_receipts"
    ]
    passed = all_surfaces_clean and positives_ok and cross_denied and listing_ok

    return {
        "audit": "HANDLER_RECEIPT_NO_REVERSE_INFERENCE",
        "receipt_id": receipt_id,
        "actor": actor,
        "unauthorized_values_scanned": unauthorized_values,
        "unauthorized_field_ids_scanned": unauthorized_field_ids,
        "surfaces": surfaces,
        "positive_controls": positive_controls,
        "cross_actor_queries": cross_query,
        "own_receipt_listing": listing_isolation,
        "checks_passed": {
            "all_surfaces_free_of_unauthorized_originals": all_surfaces_clean,
            "authorized_values_still_visible": positives_ok,
            "cross_actor_queries_denied": cross_denied,
            "receipt_listing_isolated": listing_ok,
        },
        "pass": passed,
        "ui_preview": ui_text,
        "export_json": json_text,
        "export_csv": csv_text,
    }
