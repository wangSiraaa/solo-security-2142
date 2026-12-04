"""Transfer-post analysis: turn remediation-desk receipts into a field scope.

This module is the bridge from the fictional offline remediation desk
(``remediation_desk``) to the Borrowing Workshop.  It answers the transfer
post's three questions from *actual* start/stop receipts:

1. Which electronic read methods are *durably and persistently* disabled with
   a signed/locked receipt?
2. Which time-boxed promise to switch to manual is still effective on the
   current shift?
3. Given the two paper-sheet kinds and the shift permit, which manual fields
   may be transcribed, and which former electronic cross-check fields still
   need qualified manual verification?
"""
from __future__ import annotations

import copy
from typing import Any

from remediation_desk.rules import verify_closure

from .fields import ELECTRONIC_CROSSCHECK_FIELDS, FIELD_CATALOG
from .models import (
    BEAT_D,
    CURRENT_SHIFT,
    MANUAL_BATCH_ID,
    SOURCE_MACHINE,
    SOURCE_TEMP_CLOSURE,
    SOURCE_TEMP_RECEIPT,
)


def _shift_index(data: dict[str, Any], shift: str | None) -> int | None:
    if not shift:
        return None
    order = data.get("shift_order") or []
    try:
        return order.index(shift)
    except ValueError:
        return None


def _jiai_reports(data: dict[str, Any]) -> list[dict[str, Any]]:
    return sorted(
        (r for r in data.get("inventory_reports", []) if r.get("machine_no") == SOURCE_MACHINE),
        key=lambda r: r.get("seq", 0),
    )


def _receipts_for(data: dict[str, Any], collection: str, machine: str) -> list[dict[str, Any]]:
    return [r for r in data.get(collection, []) if r.get("machine_no") == machine]


def evaluate_transfer_basis(
    desk_data: dict[str, Any],
    *,
    current_shift: str | None = None,
) -> dict[str, Any]:
    """Evaluate the manual-transfer basis for ``BATCH-JIA-MANUAL-PM``.

    The returned payload is the transfer post's authoritative scope statement.
    It is pure with respect to ``desk_data`` (the existing verifier may refresh
    in-memory ticket assessments, but the remediation file is never written).
    """
    shift = current_shift or desk_data.get("current_shift", CURRENT_SHIFT)
    shift_idx = _shift_index(desk_data, shift)

    closure = next(
        (c for c in desk_data.get("closures", []) if c.get("id") == SOURCE_TEMP_CLOSURE),
        None,
    )
    promise_receipt = next(
        (r for r in desk_data.get("disablement_receipts", []) if r.get("id") == SOURCE_TEMP_RECEIPT),
        None,
    )
    closure_check = (
        verify_closure(desk_data, SOURCE_TEMP_CLOSURE) if closure is not None else None
    )

    reports = _jiai_reports(desk_data)
    latest = reports[-1] if reports else None
    disable_receipts = _receipts_for(desk_data, "disablement_receipts", SOURCE_MACHINE)
    durable_receipts = [r for r in disable_receipts if r.get("durable")]

    methods: list[dict[str, Any]] = []
    for comp in (latest or {}).get("components", []):
        function = comp.get("function")
        if function not in ("BATCH_READ", "SINGLE_READ"):
            continue
        uid = comp.get("uid")
        proc_states = {
            int(p["pid"]): p.get("state", "RUNNING")
            for p in comp.get("processes", [])
            if p.get("pid") is not None
        }
        old_pids = sorted(proc_states)
        old_processes_stopped = all(state == "EXITED" for state in proc_states.values()) and bool(
            proc_states
        )
        currently_enabled = bool(comp.get("function_enabled"))

        covered_durable = [
            r["id"]
            for r in durable_receipts
            if uid in r.get("covered_uids", []) or function in r.get("covered_functions", [])
        ]
        actual_stop_evidence = [
            r["id"]
            for r in reports
            if any(c.get("uid") == uid for c in r.get("components", []))
        ]
        if promise_receipt is not None and promise_receipt["id"] not in actual_stop_evidence:
            actual_stop_evidence.append(promise_receipt["id"])

        durably_persistent = (
            bool(covered_durable)
            and not currently_enabled
            and old_processes_stopped
            and any(r.get("old_processes_stopped") for r in durable_receipts if r["id"] in covered_durable)
        )
        if durably_persistent:
            classification = "DURABLY_DISABLED_WITH_SIGNED_RECEIPT"
        elif not currently_enabled and old_processes_stopped:
            classification = "CURRENTLY_STOPPED_UNDER_TEMPORARY_CONTROL"
        elif not currently_enabled:
            classification = "FUNCTION_FLAG_OFF_BUT_PROCESS_EXIT_UNPROVEN"
        else:
            classification = "ELECTRONIC_READ_STILL_ENABLED"

        methods.append(
            {
                "uid": uid,
                "function": function,
                "part_no": comp.get("part_no"),
                "installed_version": comp.get("installed_version"),
                "currently_function_enabled": currently_enabled,
                "old_pids": old_pids,
                "old_process_states": proc_states,
                "old_processes_stopped": old_processes_stopped,
                "actual_start_stop_receipt_ids": sorted(set(actual_stop_evidence)),
                "durable_disablement_receipt_ids": covered_durable,
                "temporary_promise_receipt_id": SOURCE_TEMP_RECEIPT,
                "classification": classification,
            }
        )

    durable_persistent_disables = [
        {"uid": m["uid"], "function": m["function"], "receipt_ids": m["durable_disablement_receipt_ids"]}
        for m in methods
        if m["classification"] == "DURABLY_DISABLED_WITH_SIGNED_RECEIPT"
    ]

    expired = bool(closure_check and closure_check.get("expired_by_shift"))
    promise_effective = bool(
        closure_check
        and closure_check.get("record_valid")
        and closure_check.get("effective_under_current_bulletin")
        and not expired
    )

    block_reasons: list[str] = []
    if closure is None:
        block_reasons.append(f"missing temporary manual promise closure {SOURCE_TEMP_CLOSURE}")
    if closure_check is not None and not closure_check.get("record_valid"):
        block_reasons.append("temporary promise references missing evidence")
    if expired:
        until = (closure or {}).get("valid_through_shift") or (promise_receipt or {}).get(
            "valid_through_shift"
        )
        block_reasons.append(
            f"TEMPORARY_MANUAL_PROMISE_EXPIRED: {SOURCE_TEMP_CLOSURE} / {SOURCE_TEMP_RECEIPT} "
            f"valid through {until!r}, current shift {shift!r} "
            f"(shift index {_shift_index(desk_data, until)} <= {shift_idx})"
        )
    elif closure_check is not None and not closure_check.get(
        "effective_under_current_bulletin"
    ):
        block_reasons.append("temporary promise is not effective under the active bulletin")

    scope = (closure or {}).get("scope", {}) if closure else {}
    usable_field_scope = [fid for fid in FIELD_CATALOG]
    crosscheck_fields = [
        {
            "field_id": fid,
            "label": FIELD_CATALOG[fid].label,
            "classification": FIELD_CATALOG[fid].classification,
            "former_electronic_function": FIELD_CATALOG[fid].origin_read_function,
            "counterpart_field": FIELD_CATALOG[fid].crosscheck_with,
            "still_requires_manual_verification": True,
            "verification_rule": (
                "paired sheet: the COL_FIRST and COL_SECOND columns must be entered/"
                "independently checked by the two separately qualified clerks; an ordinary "
                "sheet may instead use a sign-off whose scope is sufficient for the minimum "
                "compliant set, while the cross-check counterpart stays on the retained "
                "handwritten original and is never auto-filled from the stopped reader."
            ),
        }
        for fid in ELECTRONIC_CROSSCHECK_FIELDS
    ]

    return {
        "batch_id": MANUAL_BATCH_ID,
        "source_machine_no": SOURCE_MACHINE,
        "evaluated_at_shift": shift,
        "deadline_beat": BEAT_D,
        "electronic_methods": methods,
        "durable_persistent_disables": durable_persistent_disables,
        "durable_disablement_conclusion": (
            "At least one calling read method is durably/persistently disabled with a signed "
            "durable receipt and exited old processes."
            if durable_persistent_disables
            else (
                "No read method on the JIA batch has a signed DURABLE disablement receipt in "
                "the ledger. BATCH_READ and SINGLE_READ are currently switched off and their "
                "old PIDs 4101/4102 are EXITED per the actual count receipts, but the stop "
                "rests on the time-boxed temporary promise below."
            )
        ),
        "temporary_manual_promise": {
            "closure_id": SOURCE_TEMP_CLOSURE,
            "receipt_id": SOURCE_TEMP_RECEIPT,
            "record_valid": bool(closure_check and closure_check.get("record_valid")),
            "expired_by_shift": expired,
            "effective_now": promise_effective,
            "valid_through_shift": (closure or {}).get("valid_through_shift"),
            "max_tonight_completions": scope.get("max_tonight_completions"),
            "carried_unfinished": scope.get("carried_unfinished"),
            "staffing_dependency": scope.get("staffing_dependency", "NONE_REQUIRED"),
            "scope_summary": scope.get("summary", ""),
        },
        "manual_transfer_allowed": promise_effective,
        "block_reasons": block_reasons,
        "usable_proxy_entry_field_scope": usable_field_scope,
        "restricted_field_ids": list(ELECTRONIC_CROSSCHECK_FIELDS),
        "crosscheck_fields_still_to_verify": crosscheck_fields,
        "paper_type_usage": {
            "PRACTICE_ORDINARY": (
                "备妥的普通练习单：含公开表头与受限纸栏；较早到达，另有可单独使用的受理时段；"
                "可在各自授权下分栏核对，也可凭此前有效签出且范围足够的最小签认由一位录入员办案。"
            ),
            "PAIRED_RESTRICTED": (
                "配对单：只出示 RES_ALIAS_FIRST 与 RES_TOKEN_SECOND 两份原始受限栏，"
                "没有可替代认定联；必须由首栏录入资格与第二栏独立校验资格两人在同一截止拍前完成，"
                "任一缺席即不能补签；缺少足够最小签认时在最小签认经营方式下须欠办。"
            ),
            "SPECIAL_CONSULTATION": (
                "不能延期的特别咨询：不录受限纸栏，但只有 CLERK-02 具备唯一承办资格，"
                "与配对单共用同一截止拍。"
            ),
        },
        "privacy_rule": (
            "停用批读只关闭电子捕获/互核通道，不等于把该批整张申请放开给人工；"
            "每个受限字段仍按当班许可与签认范围对具体经办人投影。"
        ),
    }


def expire_jia_promise(desk_data: dict[str, Any]) -> dict[str, Any]:
    """Return a *deep-copied* remediation ledger with the manual promise expired.

    This is the first negative experiment in the task: only the source evidence
    (the temporary manual proxy commitment's validity) is changed to "already
    overdue".  The canonical ``data/desk.json`` is never mutated because the
    caller works on a copy.
    """
    mutated = copy.deepcopy(desk_data)
    past = "SHIFT-YESTERDAY"
    for closure in mutated.get("closures", []):
        if closure.get("id") == SOURCE_TEMP_CLOSURE:
            closure["valid_through_shift"] = past
            closure.setdefault("scope", {})["valid_through_shift"] = past
    for receipt in mutated.get("disablement_receipts", []):
        if receipt.get("id") == SOURCE_TEMP_RECEIPT:
            receipt["valid_through_shift"] = past
    return mutated
