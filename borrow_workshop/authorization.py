"""Role-scoped reads: receipt views, return-slip exports and notices.

Every cross-post read goes through ``receipt_view`` / ``notice_view``.  A clerk
only ever receives the compartments their grant covers; the other lane's
restricted value is not merely masked -- it is absent from the projection.
The same projection is what gets rendered to the on-screen interface and
serialized to JSON/CSV exports, so the privacy audit can scan one surface
model.
"""
from __future__ import annotations

import csv
import io
import json
from typing import Any

from .errors import ReceiptAccessDenied
from .fields import FIELD_CATALOG, visible_field_entries
from .models import NOTICE_PUBLIC_KEYS, Actor


def _receipt(data: dict[str, Any], receipt_id: str) -> dict[str, Any]:
    receipt = next((r for r in data.get("receipts", []) if r["id"] == receipt_id), None)
    if receipt is None:
        raise KeyError(f"receipt not found: {receipt_id}")
    return receipt


def _case(data: dict[str, Any], case_id: str | None) -> dict[str, Any] | None:
    if not case_id:
        return None
    return next((c for c in data.get("cases", []) if c["id"] == case_id), None)


def receipt_view(data: dict[str, Any], receipt_id: str, actor_id: str) -> dict[str, Any]:
    """Return the actor-authorized projection of a service return slip."""
    receipt = _receipt(data, receipt_id)

    # The service desk is the back-office custodian: it may read the full case
    # compartments (this is the ledger used to create the independent case).
    if actor_id == Actor.SERVICE_DESK.value:
        case = _case(data, receipt.get("case_id"))
        return {
            "view_kind": "SERVICE_DESK_BACKOFFICE",
            "actor": actor_id,
            "receipt": receipt,
            "case": case,
        }

    if actor_id not in receipt.get("visible_to", []):
        # Deliberately a denial rather than a generic empty result: callers in
        # the exercise must learn that cross-post receipt querying is forbidden.
        raise ReceiptAccessDenied(receipt_id, actor_id)

    case = _case(data, receipt.get("case_id"))
    compartments = (case or {}).get("compartments", [])
    fields = visible_field_entries(compartments, actor_id)

    view: dict[str, Any] = {
        "view_kind": "ACTOR_PROJECTION",
        "actor": actor_id,
        "receipt_id": receipt["id"],
        "receipt_kind": receipt["kind"],
        "status": receipt["status"],
        "sheet_ref": receipt.get("sheet_ref"),
        "case_id": receipt.get("case_id"),
        "mode": receipt.get("mode"),
        "issued_at_shift": receipt.get("issued_at_shift"),
        "issued_beat": receipt.get("issued_beat"),
        "result": receipt.get("public_result", {}),
        "fields": fields,
    }
    # A paired case may expose the reconciliation *state* (never the other
    # half's value) to a participating clerk.
    if receipt.get("crosscheck_state"):
        view["crosscheck_state"] = receipt["crosscheck_state"]
    view["next_step"] = _next_step(actor_id, receipt)
    return view


def _next_step(actor_id: str, receipt: dict[str, Any]) -> str:
    if receipt.get("status") != "ISSUED":
        return "该回条未签发；按欠办单流程处理。"
    if receipt.get("crosscheck_state") == "DUAL_ATTESTED":
        return "本栏已登记/校验；配对两栏均已独立留痕，由服务席对账，无需查看另一侧原值。"
    if actor_id == Actor.CLERK_02.value and receipt["kind"] == "CONSULTATION_RECEIPT":
        return "特别咨询已在截止拍前实际办结并留服务回执。"
    return "本笔已按当班许可与签认范围录成独立案；仅可查询本人有权知道的回条结果。"


def list_actor_receipts(data: dict[str, Any], actor_id: str) -> list[dict[str, Any]]:
    """List only the return slips this actor is allowed to query."""
    rows = []
    for receipt in data.get("receipts", []):
        if actor_id in receipt.get("visible_to", []):
            rows.append(
                {
                    "receipt_id": receipt["id"],
                    "kind": receipt["kind"],
                    "status": receipt["status"],
                    "sheet_ref": receipt.get("sheet_ref"),
                    "case_id": receipt.get("case_id"),
                    "issued_beat": receipt.get("issued_beat"),
                }
            )
    return rows


def owed_slip_view(data: dict[str, Any], slip_id: str, actor_id: str) -> dict[str, Any]:
    slip = next((s for s in data.get("owed_slips", []) if s["id"] == slip_id), None)
    if slip is None:
        raise KeyError(f"owed slip not found: {slip_id}")
    if actor_id not in (Actor.SERVICE_DESK.value, Actor.TRANSFER_POST.value):
        raise ReceiptAccessDenied(slip_id, actor_id)
    return {"view_kind": "OPERATIONAL_OWED_SLIP", "actor": actor_id, "owed_slip": slip}


def notice_view(data: dict[str, Any], notice_id: str) -> dict[str, Any]:
    notice = next((n for n in data.get("notices", []) if n["id"] == notice_id), None)
    if notice is None:
        raise KeyError(f"notice not found: {notice_id}")
    return {key: notice[key] for key in NOTICE_PUBLIC_KEYS if key in notice}


# ---------------------------------------------------------------------------
# Rendering / export surfaces
# ---------------------------------------------------------------------------


def render_text_view(view: dict[str, Any]) -> str:
    """Render the actor projection as the on-screen return-slip interface."""
    if view.get("view_kind") == "SERVICE_DESK_BACKOFFICE":
        r = view["receipt"]
        lines = [
            f"[服务席后台] 回条 {r['id']} ({r['kind']}/{r['status']})",
            f"  纸单: {r.get('sheet_ref')}  案件: {r.get('case_id')}  方式: {r.get('mode')}",
        ]
        case = view.get("case") or {}
        for comp in case.get("compartments", []):
            spec = FIELD_CATALOG.get(comp["field_id"])
            label = spec.label if spec else comp["field_id"]
            lines.append(f"  {label} [{comp['field_id']}] = {comp['value']} "
                         f"（{comp.get('entered_by')} / {comp.get('attestation')}）")
        return "\n".join(lines)

    lines = [
        f"回条 {view['receipt_id']}（查询人 {view['actor']}）",
        f"  类型: {view['receipt_kind']}  状态: {view['status']}  纸单: {view.get('sheet_ref')}",
        f"  班次/拍: {view.get('issued_at_shift')} / {view.get('issued_beat')}  方式: {view.get('mode')}",
    ]
    result = view.get("result") or {}
    for key, value in result.items():
        lines.append(f"  结果 {key}: {value}")
    if view.get("crosscheck_state"):
        lines.append(f"  配对核对状态: {view['crosscheck_state']}（不显示另一侧原值）")
    if view.get("fields"):
        lines.append("  本人获准字段:")
        for field in view["fields"]:
            lines.append(
                f"    - {field['label']} [{field['field_id']}] = {field['value']}"
            )
    else:
        lines.append("  本人获准字段: （本回条无受限栏值）")
    lines.append(f"  提示: {view.get('next_step', '')}")
    return "\n".join(lines)


def export_json(view: dict[str, Any]) -> str:
    return json.dumps(view, ensure_ascii=False, indent=2) + "\n"


def export_csv(view: dict[str, Any]) -> str:
    """Flatten the *projected* fields into a CSV export.

    Only fields present in the actor projection are ever written; there is no
    side channel carrying the hidden compartment ids or values.
    """
    buffer = io.StringIO()
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(["receipt_id", "actor", "field_id", "label", "classification", "value", "attestation"])
    if view.get("view_kind") == "SERVICE_DESK_BACKOFFICE":
        receipt = view["receipt"]
        case = view.get("case") or {}
        for comp in case.get("compartments", []):
            spec = FIELD_CATALOG.get(comp["field_id"])
            writer.writerow([
                receipt["id"],
                Actor.SERVICE_DESK.value,
                comp["field_id"],
                spec.label if spec else comp["field_id"],
                spec.classification if spec else "RESTRICTED",
                comp["value"],
                comp.get("attestation", ""),
            ])
        return buffer.getvalue()
    for field in view.get("fields", []):
        writer.writerow([
            view["receipt_id"],
            view["actor"],
            field["field_id"],
            field["label"],
            field["classification"],
            field["value"],
            field.get("attestation", ""),
        ])
    return buffer.getvalue()
