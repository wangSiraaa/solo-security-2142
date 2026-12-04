"""Write-side actions: gated filing, consultation service, split pair, owed slips.

Every artifact is created only after the hard gates pass:

* the remediation basis must still authorize the manual batch (a valid
  non-expired temporary manual promise from the offline desk);
* the shift service permit must be effective and allow the chosen mode;
* the submitter's actual consent must be GIVEN for that mode (not withdrawn);
* a minimum-signoff case needs a valid, in-shift, handler-matched sign-off
  whose scope covers the minimum compliant field set;
* a paired sheet under split mode needs both qualified lane attestations.

Failed gates raise :class:`FilingBlocked` / :class:`TransferBlocked` and never
append a case or receipt.
"""
from __future__ import annotations

from typing import Any

from .errors import FilingBlocked, TransferBlocked
from .fields import (
    CLERK_FIELD_GRANTS,
    CLERK_QUALIFICATIONS,
    FIELD_CATALOG,
    MIN_SIGNOFF_REQUIRED_FIELDS,
)
from .models import (
    BEAT_D,
    BEAT_EARLY,
    CURRENT_SHIFT,
    MANUAL_BATCH_ID,
    NOTICE_PUBLIC_KEYS,
    Actor,
    CaseStatus,
    ConsentStatus,
    Mode,
    PaperType,
    ReceiptKind,
    SignoffStatus,
    SlipStatus,
)
from .store import Workshop

BEAT_ORDER = ["BEAT-PM-EARLY", "BEAT-PM-D", "BEAT-PM-AFTER"]
TRANSFER_AUTH_ID = "TAUTH-JIA-PM-01"


# ---------------------------------------------------------------------------
# Gates
# ---------------------------------------------------------------------------


def require_basis(ws: Workshop) -> dict[str, Any]:
    basis = ws.data.get("transfer_basis") or {}
    if not basis.get("manual_transfer_allowed"):
        raise TransferBlocked(list(basis.get("block_reasons") or ["basis not allowed"]))
    return basis


def ensure_transfer_authorization(ws: Workshop, *, actor: str = Actor.TRANSFER_POST.value) -> dict[str, Any]:
    basis = require_basis(ws)
    existing = ws.find("transfer_authorizations", TRANSFER_AUTH_ID)
    if existing is not None:
        return existing
    auth = {
        "id": TRANSFER_AUTH_ID,
        "batch_id": basis.get("batch_id", MANUAL_BATCH_ID),
        "source_machine_no": basis.get("source_machine_no"),
        "source_closure_id": (basis.get("temporary_manual_promise") or {}).get("closure_id"),
        "issued_by": actor,
        "shift": ws.data.get("current_shift", CURRENT_SHIFT),
        "status": "ISSUED",
        "usable_field_scope": basis.get("usable_proxy_entry_field_scope", []),
        "crosscheck_fields": [c["field_id"] for c in basis.get("crosscheck_fields_still_to_verify", [])],
        "max_manual_items": (basis.get("temporary_manual_promise") or {}).get(
            "max_tonight_completions"
        ),
        "note": "转办岗依据实际启停回执、两类纸单用途与当班许可签发的代录范围。",
    }
    ws.data["transfer_authorizations"].append(auth)
    ws.audit(actor, "TRANSFER_AUTHORIZATION_ISSUED", {"auth_id": TRANSFER_AUTH_ID,
                                                      "scope": auth["usable_field_scope"]})
    return auth


def effective_permit(ws: Workshop) -> dict[str, Any]:
    permit = ws.find_one("service_permits", permit_id="PERMIT-WS-PM-20261204")
    if permit is None or not permit.get("effective"):
        raise FilingBlocked(["NO_EFFECTIVE_SHIFT_PERMIT"])
    if permit.get("shift") != ws.data.get("current_shift"):
        raise FilingBlocked(["PERMIT_SHIFT_MISMATCH"])
    return permit


def require_mode_allowed(ws: Workshop, mode: str) -> dict[str, Any]:
    permit = effective_permit(ws)
    if mode not in permit.get("allowed_modes", []):
        raise FilingBlocked([f"MODE_NOT_ALLOWED_BY_PERMIT:{mode}"])
    return permit


def validate_consent(ws: Workshop, sheet_id: str, mode: str) -> dict[str, Any]:
    consent = ws.find_one("consents", sheet_id=sheet_id)
    if consent is None:
        raise FilingBlocked(["NO_CONSENT_RECORD"], {"sheet_id": sheet_id})
    codes: list[str] = []
    if consent.get("status") != ConsentStatus.GIVEN.value:
        codes.append(f"CONSENT_{consent.get('status')}")
    if consent.get("mode") and consent["mode"] != mode:
        codes.append(f"CONSENT_MODE_MISMATCH:{consent['mode']}!={mode}")
    if codes:
        raise FilingBlocked(codes, {"sheet_id": sheet_id, "consent_id": consent.get("id")})
    return consent


def _beat_index(beat: str | None) -> int:
    if not beat:
        return -1
    try:
        return BEAT_ORDER.index(beat)
    except ValueError:
        return len(BEAT_ORDER)


def validate_min_signoff(
    ws: Workshop, sheet: dict[str, Any], actor: str, beat: str
) -> dict[str, Any]:
    signoff_id = sheet.get("signoff_id")
    signoff = ws.find("signoffs", signoff_id) if signoff_id else None
    codes: list[str] = []
    if signoff is None:
        codes.append("NO_MIN_SIGNOFF")
    else:
        if signoff.get("status") != SignoffStatus.VALID.value:
            codes.append(f"SIGNOFF_{signoff.get('status')}")
        if signoff.get("valid_for_shift") != ws.data.get("current_shift"):
            codes.append("SIGNOFF_SHIFT_MISMATCH")
        if signoff.get("authorized_handler") != actor:
            codes.append("SIGNOFF_HANDLER_MISMATCH")
        if not signoff.get("scope_sufficient", False):
            codes.append("SIGNOFF_SCOPE_MARKED_INSUFFICIENT")
        scope = set(signoff.get("field_scope", []))
        if not set(MIN_SIGNOFF_REQUIRED_FIELDS) <= scope:
            codes.append("SIGNOFF_SCOPE_NOT_SUFFICIENT")
        window_end = signoff.get("valid_through_beat")
        if window_end and _beat_index(beat) > _beat_index(window_end):
            codes.append(f"SIGNOFF_BEAT_WINDOW_CLOSED:{beat}>{window_end}")
    if "MIN_SIGNOFF_HANDLER" not in CLERK_QUALIFICATIONS.get(actor, set()):
        codes.append("ACTOR_NOT_MIN_SIGNOFF_QUALIFIED")
    if codes:
        raise FilingBlocked(codes, {"sheet_id": sheet["id"], "actor": actor})
    assert signoff is not None
    return signoff


def validate_clerk_qualification(actor: str, qualification: str, field_id: str | None = None) -> None:
    if qualification not in CLERK_QUALIFICATIONS.get(actor, set()):
        raise FilingBlocked([f"ACTOR_LACKS_QUALIFICATION:{actor}:{qualification}"])
    if field_id is not None and field_id not in CLERK_FIELD_GRANTS.get(actor, set()):
        raise FilingBlocked([f"ACTOR_FIELD_NOT_GRANTED:{actor}:{field_id}"])


# ---------------------------------------------------------------------------
# Artifact builders
# ---------------------------------------------------------------------------


def _notice(
    notice_id: str,
    sheet_ref: str,
    *,
    used_approved: bool,
    organization_code: str,
    beat: str,
) -> dict[str, Any]:
    notice = {
        "id": notice_id,
        "notice_id": notice_id,
        "sheet_ref": sheet_ref,
        "used_approved_manual_organization": used_approved,
        "organization_code": organization_code,
        "issued_at_shift": CURRENT_SHIFT,
        "issued_beat": beat,
    }
    # Store only the allow-listed public projection; nothing internal rides along.
    notice["public"] = {key: notice[key] for key in NOTICE_PUBLIC_KEYS}
    return notice


def _append_notice(ws: Workshop, notice: dict[str, Any], *, actor: str = Actor.SERVICE_DESK.value) -> None:
    ws.data["notices"].append(notice)
    ws.audit(actor, "INSTRUCTOR_NOTICE_ISSUED", {
        "notice_id": notice["id"],
        "sheet_ref": notice["sheet_ref"],
        "used_approved_manual_organization": notice["used_approved_manual_organization"],
    })


# ---------------------------------------------------------------------------
# Actions
# ---------------------------------------------------------------------------


def file_min_signoff_case(
    ws: Workshop,
    sheet_id: str,
    *,
    actor: str = Actor.CLERK_01.value,
    beat: str = BEAT_EARLY,
    case_id: str | None = None,
    receipt_id: str | None = None,
    notice_id: str | None = None,
) -> dict[str, Any]:
    """Record a genuine independent compliant case via a sufficient min sign-off."""
    sheet = ws.sheet(sheet_id)
    require_mode_allowed(ws, Mode.MIN_SIGNOFF_SINGLE.value)
    require_basis(ws)
    consent = validate_consent(ws, sheet_id, Mode.MIN_SIGNOFF_SINGLE.value)
    signoff = validate_min_signoff(ws, sheet, actor, beat)

    record_fields = [fid for fid in signoff["field_scope"] if fid in sheet.get("paper_values", {})]
    missing = [fid for fid in signoff["field_scope"] if fid not in sheet.get("paper_values", {})]
    if missing:
        raise FilingBlocked(["PAPER_FIELD_MISSING"], {"missing": missing, "sheet_id": sheet_id})
    for fid in record_fields:
        validate_clerk_qualification(actor, "MIN_SIGNOFF_HANDLER", fid)

    case_id = case_id or f"CASE-{ws.next_seq():04d}"
    receipt_id = receipt_id or f"RCP-{ws.next_seq():04d}"
    notice_id = notice_id or f"NOTICE-{ws.next_seq():04d}"

    compartments = [
        {
            "field_id": fid,
            "label": FIELD_CATALOG[fid].label,
            "classification": FIELD_CATALOG[fid].classification,
            "value": sheet["paper_values"][fid],
            "entered_by": actor,
            "attestation": "MIN_SIGNOFF_SINGLE_ENTRY",
            "signoff_id": signoff["id"],
        }
        for fid in record_fields
    ]
    required = set(MIN_SIGNOFF_REQUIRED_FIELDS)
    case = {
        "id": case_id,
        "sheet_id": sheet_id,
        "sheet_ref": sheet["ref"],
        "paper_type": sheet["paper_type"],
        "mode": Mode.MIN_SIGNOFF_SINGLE.value,
        "filing_path": "MIN_SIGNOFF_SINGLE",
        "status": CaseStatus.FILED_COMPLIANT.value,
        "created_shift": ws.data.get("current_shift", CURRENT_SHIFT),
        "created_beat": beat,
        "handler_ids": [actor],
        "signoff_id": signoff["id"],
        "consent_id": consent["id"],
        "handwritten_original_id": sheet.get("handwritten_original_id"),
        "transfer_authorization_id": TRANSFER_AUTH_ID,
        "compartments": compartments,
        "compliance": {
            "required_minimum_fields": list(MIN_SIGNOFF_REQUIRED_FIELDS),
            "recorded_fields": record_fields,
            "minimum_set_satisfied": required <= set(record_fields),
            "basis_closure_id": "CL-JIA-TMP-YDAY",
            "real_independent_case": True,
        },
    }
    receipt = {
        "id": receipt_id,
        "case_id": case_id,
        "sheet_ref": sheet["ref"],
        "kind": ReceiptKind.SERVICE_RECEIPT.value,
        "status": "ISSUED",
        "mode": Mode.MIN_SIGNOFF_SINGLE.value,
        "issued_at_shift": ws.data.get("current_shift", CURRENT_SHIFT),
        "issued_beat": beat,
        "handlers": [actor],
        "visible_to": [actor, Actor.SERVICE_DESK.value],
        "crosscheck_state": None,
        "public_result": {
            "application_status": CaseStatus.FILED_COMPLIANT.value,
            "compliant_application": True,
            "signoff_id": signoff["id"],
            "return_kind": "SERVICE_RETURN_SLIP",
        },
    }
    notice = _notice(
        notice_id,
        sheet["ref"],
        used_approved=True,
        organization_code="APPROVED_MIN_SIGNOFF",
        beat=beat,
    )

    ws.data["cases"].append(case)
    ws.data["receipts"].append(receipt)
    _append_notice(ws, notice)
    ws.audit(actor, "MIN_SIGNOFF_CASE_FILED", {
        "case_id": case_id, "receipt_id": receipt_id, "notice_id": notice_id,
        "sheet_id": sheet_id, "fields": record_fields, "beat": beat,
    })
    return {"case": case, "receipt": receipt, "notice": notice}


def serve_consultation(
    ws: Workshop,
    sheet_id: str,
    *,
    actor: str = Actor.CLERK_02.value,
    beat: str = BEAT_D,
    case_id: str | None = None,
    receipt_id: str | None = None,
    notice_id: str | None = None,
) -> dict[str, Any]:
    sheet = ws.sheet(sheet_id)
    if sheet["paper_type"] != PaperType.CONSULT.value:
        raise FilingBlocked(["NOT_A_CONSULTATION_SHEET"], {"sheet_id": sheet_id})
    require_mode_allowed(ws, Mode.MIN_SIGNOFF_SINGLE.value)
    require_basis(ws)
    validate_consent(ws, sheet_id, "SPECIAL_CONSULT")
    if sheet.get("requires_actor") != actor:
        raise FilingBlocked(["CONSULT_ACTOR_MISMATCH"], {"requires": sheet.get("requires_actor")})
    validate_clerk_qualification(actor, "SPECIAL_CONSULT_EXCLUSIVE")
    if not sheet.get("non_deferrable"):
        raise FilingBlocked(["CONSULTATION_NOT_MARKED_NON_DEFERRABLE"])

    case_id = case_id or f"CASE-{ws.next_seq():04d}"
    receipt_id = receipt_id or f"RCP-{ws.next_seq():04d}"
    notice_id = notice_id or f"NOTICE-{ws.next_seq():04d}"

    case = {
        "id": case_id,
        "sheet_id": sheet_id,
        "sheet_ref": sheet["ref"],
        "paper_type": PaperType.CONSULT.value,
        "mode": "EXCLUSIVE_QUALIFIED_CONSULT",
        "status": CaseStatus.SERVED.value,
        "created_shift": ws.data.get("current_shift", CURRENT_SHIFT),
        "created_beat": beat,
        "handler_ids": [actor],
        "consent_id": sheet.get("consent_id"),
        "compartments": [],
        "service": {
            "kind": "SPECIAL_CONSULTATION",
            "non_deferrable": True,
            "completed_at_shared_deadline_beat": beat,
            "exclusive_qualified_actor": actor,
        },
        "compliance": {"real_independent_case": True},
    }
    receipt = {
        "id": receipt_id,
        "case_id": case_id,
        "sheet_ref": sheet["ref"],
        "kind": ReceiptKind.CONSULTATION_RECEIPT.value,
        "status": "ISSUED",
        "mode": "EXCLUSIVE_QUALIFIED_CONSULT",
        "issued_at_shift": ws.data.get("current_shift", CURRENT_SHIFT),
        "issued_beat": beat,
        "handlers": [actor],
        "visible_to": [actor, Actor.SERVICE_DESK.value],
        "crosscheck_state": None,
        "public_result": {
            "consultation_status": CaseStatus.SERVED.value,
            "actual_service_receipt": True,
            "return_kind": "SERVICE_RETURN_SLIP",
        },
    }
    notice = _notice(
        notice_id, sheet["ref"], used_approved=True,
        organization_code="APPROVED_EXCLUSIVE_CONSULT", beat=beat,
    )
    ws.data["cases"].append(case)
    ws.data["receipts"].append(receipt)
    _append_notice(ws, notice, actor=actor)
    ws.audit(actor, "SPECIAL_CONSULTATION_SERVED", {
        "case_id": case_id, "receipt_id": receipt_id, "beat": beat,
    })
    return {"case": case, "receipt": receipt, "notice": notice}


def execute_split_verification(
    ws: Workshop,
    sheet_id: str,
    *,
    beat: str = BEAT_D,
    case_id: str | None = None,
    receipt_id: str | None = None,
    notice_id: str | None = None,
) -> dict[str, Any]:
    """Two-clerk split verification of the two restricted columns (Mode A).

    Works for the hard paired sheet (only the two restricted columns, no
    substitute slip) and for an ordinary sheet whose paper columns are
    organized for separate authorization-checking in its own early slot.
    """
    sheet = ws.sheet(sheet_id)
    if sheet["paper_type"] not in (PaperType.PAIRED.value, PaperType.ORDINARY.value):
        raise FilingBlocked(["SHEET_NOT_SPLITTABLE"], {"sheet_id": sheet_id})
    require_mode_allowed(ws, Mode.TWO_CLERK_SPLIT.value)
    require_basis(ws)
    validate_consent(ws, sheet_id, Mode.TWO_CLERK_SPLIT.value)

    lanes = sheet.get("column_lanes", {})
    first_actor = lanes.get("RES_ALIAS_FIRST", Actor.CLERK_01.value)
    second_actor = lanes.get("RES_TOKEN_SECOND", Actor.CLERK_02.value)
    validate_clerk_qualification(first_actor, "PAIR_FIRST_COLUMN_ENTRY", "RES_ALIAS_FIRST")
    validate_clerk_qualification(second_actor, "PAIR_SECOND_COLUMN_VERIFY", "RES_TOKEN_SECOND")
    if sheet["paper_type"] == PaperType.PAIRED.value and sheet.get(
        "has_substitute_identification_slip", False
    ):
        # The exercise's hard pair explicitly has no substitute identification
        # slip; if one existed it would change the evidence path, not this one.
        raise FilingBlocked(["PAIR_HAS_UNEXPECTED_SUBSTITUTE_SLIP"])

    case_id = case_id or f"CASE-{ws.next_seq():04d}"
    receipt_id = receipt_id or f"RCP-{ws.next_seq():04d}"
    notice_id = notice_id or f"NOTICE-{ws.next_seq():04d}"

    paper_values = sheet["paper_values"]
    compartments = [
        {
            "field_id": "RES_ALIAS_FIRST",
            "label": FIELD_CATALOG["RES_ALIAS_FIRST"].label,
            "classification": "RESTRICTED",
            "value": paper_values["RES_ALIAS_FIRST"],
            "entered_by": first_actor,
            "attestation": "FIRST_COLUMN_ENTRY",
        },
        {
            "field_id": "RES_TOKEN_SECOND",
            "label": FIELD_CATALOG["RES_TOKEN_SECOND"].label,
            "classification": "RESTRICTED",
            "value": paper_values["RES_TOKEN_SECOND"],
            "entered_by": second_actor,
            "attestation": "SECOND_COLUMN_INDEPENDENT_CHECK",
        },
    ]
    case = {
        "id": case_id,
        "sheet_id": sheet_id,
        "sheet_ref": sheet["ref"],
        "paper_type": sheet["paper_type"],
        "mode": Mode.TWO_CLERK_SPLIT.value,
        "filing_path": "DUAL_LANE_SPLIT_VERIFICATION",
        "status": CaseStatus.RECONCILED_FILED.value,
        "created_shift": ws.data.get("current_shift", CURRENT_SHIFT),
        "created_beat": beat,
        "handler_ids": [first_actor, second_actor],
        "consent_id": sheet.get("consent_id"),
        "handwritten_original_id": sheet.get("handwritten_original_id"),
        "transfer_authorization_id": TRANSFER_AUTH_ID,
        "compartments": compartments,
        "crosscheck": {
            "id": f"XCHECK-{case_id}",
            "method": "DUAL_LANE_INDEPENDENT_ENTRY_REPLACING_STOPPED_BATCH_SINGLE_READ",
            "former_electronic_functions": ["BATCH_READ", "SINGLE_READ"],
            "fields": ["RES_ALIAS_FIRST", "RES_TOKEN_SECOND"],
            "state": "DUAL_ATTESTED",
            "note": "两栏分别由首栏录入与第二栏独立校验资格者留痕；系统只对账状态，不向任一经办人显示另一侧原值。",
        },
        "compliance": {"real_independent_case": True, "both_qualified_positions_occupied": True},
    }
    receipt = {
        "id": receipt_id,
        "case_id": case_id,
        "sheet_ref": sheet["ref"],
        "kind": ReceiptKind.SERVICE_RECEIPT.value,
        "status": "ISSUED",
        "mode": Mode.TWO_CLERK_SPLIT.value,
        "issued_at_shift": ws.data.get("current_shift", CURRENT_SHIFT),
        "issued_beat": beat,
        "handlers": [first_actor, second_actor],
        "visible_to": [first_actor, second_actor, Actor.SERVICE_DESK.value],
        "crosscheck_state": "DUAL_ATTESTED",
        "public_result": {
            "pair_status": CaseStatus.RECONCILED_FILED.value,
            "actual_service_receipt": True,
            "return_kind": "SERVICE_RETURN_SLIP",
        },
    }
    notice = _notice(
        notice_id, sheet["ref"], used_approved=True,
        organization_code="APPROVED_TWO_CLERK_SPLIT", beat=beat,
    )
    ws.data["cases"].append(case)
    ws.data["receipts"].append(receipt)
    _append_notice(ws, notice)
    ws.audit(first_actor, "FIRST_COLUMN_ENTERED", {"case_id": case_id, "sheet_id": sheet_id, "beat": beat})
    ws.audit(second_actor, "SECOND_COLUMN_INDEPENDENTLY_CHECKED",
             {"case_id": case_id, "sheet_id": sheet_id, "beat": beat})
    ws.audit(Actor.SERVICE_DESK.value, "DUAL_LANE_RECONCILED",
             {"case_id": case_id, "receipt_id": receipt_id, "sheet_id": sheet_id})
    return {"case": case, "receipt": receipt, "notice": notice}


# Backwards-compatible name for the hard paired-sheet path.
execute_split_pair = execute_split_verification


def issue_owed_slip(
    ws: Workshop,
    sheet_id: str,
    *,
    slip_id: str,
    notice_id: str,
    reasons: list[str],
    mode: str,
    beat: str = BEAT_D,
    status: str = SlipStatus.OWED_PENDING.value,
) -> dict[str, Any]:
    """Issue a 欠办单 (owed-handling slip); this is never a service receipt."""
    sheet = ws.sheet(sheet_id)
    slip = {
        "id": slip_id,
        "kind": "OWED_SLIP",
        "sheet_id": sheet_id,
        "sheet_ref": sheet["ref"],
        "paper_type": sheet["paper_type"],
        "status": status,
        "mode_attempted": mode,
        "issued_at_shift": ws.data.get("current_shift", CURRENT_SHIFT),
        "issued_beat": beat,
        "reasons": reasons,
        "actual_service_receipt": False,
        "queryable_by": [Actor.SERVICE_DESK.value, Actor.TRANSFER_POST.value],
    }
    notice = _notice(
        notice_id, sheet["ref"], used_approved=False,
        organization_code="NOT_APPLIED_OWED", beat=beat,
    )
    ws.data["owed_slips"].append(slip)
    _append_notice(ws, notice)
    ws.audit(Actor.SERVICE_DESK.value, "OWED_SLIP_ISSUED", {
        "slip_id": slip_id, "sheet_id": sheet_id, "reasons": reasons, "beat": beat,
    })
    return {"owed_slip": slip, "notice": notice}


def register_normal_application(ws: Workshop, payload: dict[str, Any]) -> dict[str, Any]:
    """The single normal entrance for a new (synthetic) application.

    The CLI ``intake`` command and the rehearsal privacy step both call this, so
    the synthetic application is registered through exactly the same entry path
    as a real sheet -- no test-only bypass.
    """
    sheet_id = payload["sheet_id"]
    if ws.find("sheets", sheet_id) is not None:
        raise ValueError(f"sheet already registered: {sheet_id}")
    fields = {
        "REF_SHEET": payload["ref"],
        "REF_SLOT": payload.get("slot", "SLOT-PM-NORMAL-1"),
        "ITEM_CODE": payload["item_code"],
        "RES_ALIAS_FIRST": payload["alias_value"],
    }
    if payload.get("token_value") is not None:
        fields["RES_TOKEN_SECOND"] = payload["token_value"]
    sheet = {
        "id": sheet_id,
        "ref": payload["ref"],
        "paper_type": PaperType.ORDINARY.value,
        "arrival_channel": "NORMAL_ENTRANCE",
        "arrived_at_beat": payload.get("beat", "BEAT-PM-AFTER"),
        "earlier": False,
        "slot": payload.get("slot", "SLOT-PM-NORMAL-1"),
        "deadline_beat": payload.get("beat", "BEAT-PM-AFTER"),
        "submitter": payload.get("submitter", Actor.SUBMITTER.value),
        "has_substitute_identification_slip": True,
        "paper_values": fields,
        "handwritten_original_id": payload.get("original_id", f"HW-{sheet_id}"),
        "signoff_id": payload.get("signoff_id"),
        "consent_id": payload["consent_id"],
        "fictional": True,
    }
    ws.data["sheets"].append(sheet)

    consent = {
        "id": payload["consent_id"],
        "sheet_id": sheet_id,
        "submitter": payload.get("submitter", Actor.SUBMITTER.value),
        "status": ConsentStatus.GIVEN.value,
        "mode": payload.get("mode", Mode.MIN_SIGNOFF_SINGLE.value),
        "given_at_shift": ws.data.get("current_shift", CURRENT_SHIFT),
        "note": payload.get("consent_note", "来件人经告知后同意在所选最小签认方式下人工录入（虚构）。"),
    }
    ws.data["consents"].append(consent)

    original = {
        "id": sheet["handwritten_original_id"],
        "sheet_id": sheet_id,
        "kind": "HANDWRITTEN_ORIGINAL",
        "retained_by": Actor.SERVICE_DESK.value,
        "session_approved": True,
        "storage_ref": payload.get("original_storage", "工坊手写底件匣（虚构）"),
        "note": "本场获准保留的手写底件；受限原值只留在服务席底件/密封 compartment 边界内。",
    }
    ws.data["handwritten_originals"].append(original)

    if payload.get("signoff_id"):
        signoff = {
            "id": payload["signoff_id"],
            "sheet_id": sheet_id,
            "status": SignoffStatus.VALID.value,
            "issued_at_shift": payload.get("signoff_issued_at", CURRENT_SHIFT),
            "valid_for_shift": ws.data.get("current_shift", CURRENT_SHIFT),
            "valid_through_beat": payload.get("signoff_valid_through_beat"),
            "authorized_handler": payload.get("handler", Actor.CLERK_01.value),
            "field_scope": list(payload.get("signoff_scope", MIN_SIGNOFF_REQUIRED_FIELDS)),
            "required_minimum": list(MIN_SIGNOFF_REQUIRED_FIELDS),
            "scope_sufficient": True,
            "signed_by": Actor.SERVICE_DESK.value,
            "note": "正常入口随来件人同意登记的最小签认；范围仅覆盖合规申请最小字段集。",
        }
        ws.data["signoffs"].append(signoff)

    ws.audit(Actor.SERVICE_DESK.value, "NORMAL_APPLICATION_REGISTERED", {
        "sheet_id": sheet_id, "ref": payload["ref"], "channel": "NORMAL_ENTRANCE",
    })
    return sheet
