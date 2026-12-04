"""Deterministic afternoon fixtures for the Borrowing Workshop exercise.

Run ``python3 -m borrow_workshop seed`` to (re)create ``data/workshop.json``.
The transfer basis is evaluated live from the remediation ledger
``data/desk.json`` so the workshop always reasons from the actual start/stop
receipts and the still-valid temporary promise.
"""
from __future__ import annotations

from pathlib import Path
from typing import Any

from remediation_desk.models import load_desk

from . import canon as C
from .basis import evaluate_transfer_basis
from .models import (
    BEAT_D,
    BEAT_EARLY,
    CURRENT_SHIFT,
    DEFAULT_WORKSHOP_PATH,
    MANUAL_BATCH_ID,
    Mode,
)
from .store import Workshop


def _clerk(actor_id: str, name: str, qualifications: list[str], may_fields: list[str], note: str) -> dict[str, Any]:
    return {
        "actor_id": actor_id,
        "display_name": name,
        "fictional": True,
        "qualifications": qualifications,
        "may_enter_fields": may_fields,
        "note": note,
    }


def build_afternoon(
    path: str | Path | None = DEFAULT_WORKSHOP_PATH,
    desk_path: str | Path | None = None,
    *,
    mode: str = Mode.MIN_SIGNOFF_SINGLE.value,
    desk_data: dict[str, Any] | None = None,
) -> Workshop:
    """Build a fresh seeded afternoon workshop.

    ``desk_data`` lets the negative guards supply a mutated remediation ledger;
    otherwise the canonical ``data/desk.json`` is read.  Pass ``path=None`` for
    an in-memory store (used by the Mode A counterfactual and tests).
    """
    if desk_data is None:
        desk_data = load_desk(desk_path or Path(__file__).resolve().parents[1] / "data" / "desk.json")
    basis = evaluate_transfer_basis(desk_data)

    ws = Workshop(path)
    ws.data.clear()
    from .models import default_workshop_data

    ws.data.update(default_workshop_data())
    ws.data["current_shift"] = CURRENT_SHIFT
    ws.data["deadline_beat"] = BEAT_D
    ws.data["transfer_basis"] = basis
    ws.data["basis_source"] = {
        "desk_path": str(desk_path or "data/desk.json"),
        "source_closure": "CL-JIA-TMP-YDAY",
        "source_receipt": "DIS-JIA-YDAY",
    }

    # ---- shift-effective service permit -----------------------------------
    ws.data["service_permits"].append(
        {
            "permit_id": C.PERMIT_ID,
            "shift": CURRENT_SHIFT,
            "effective": True,
            "beats": [BEAT_EARLY, BEAT_D, C.BEAT_SYN],
            "allowed_modes": [Mode.MIN_SIGNOFF_SINGLE.value, Mode.TWO_CLERK_SPLIT.value],
            "chosen_mode": mode,
            "linked_transfer_batch": MANUAL_BATCH_ID,
            "field_grants": {
                C.CLERK_01: ["PUB_HEADER", "RES_ALIAS_FIRST"],
                C.CLERK_02: ["PUB_HEADER", "RES_TOKEN_SECOND", "CONSULT_RECORD"],
            },
            "rules": {
                "pair_requires_both_qualified_positions": [C.CLERK_01, C.CLERK_02],
                "pair_deadline_met_only_if_both_present": True,
                "no_makeup_signoff_after_beat": True,
                "special_consult_exclusive_actor": C.CLERK_02,
                "unsigned_pair_under_min_mode_is_owed": True,
                "filing_requires_consent": True,
            },
            "issued_by": C.TRANSFER_POST,
            "note": "当班生效的办事许可；范围与转办岗签发的代录字段范围一致。",
        }
    )

    # ---- the two remaining operators --------------------------------------
    ws.data["clerks"].extend(
        [
            _clerk(
                C.CLERK_01,
                "录入员甲·石简（虚构）",
                ["PAIR_FIRST_COLUMN_ENTRY", "MIN_SIGNOFF_HANDLER"],
                ["REF_SHEET", "REF_SLOT", "ITEM_CODE", "RES_ALIAS_FIRST"],
                "有本班配对单第一栏录入许可，并可凭足够最小签认办理普通/合成单。",
            ),
            _clerk(
                C.CLERK_02,
                "录入员乙·沈核（虚构）",
                ["PAIR_SECOND_COLUMN_VERIFY", "SPECIAL_CONSULT_EXCLUSIVE"],
                ["REF_SHEET", "REF_SLOT", "ITEM_CODE", "RES_TOKEN_SECOND"],
                "有配对第二栏独立校验许可，且是唯一能办不能延期特别咨询的人。",
            ),
        ]
    )

    # ---- handwritten originals retained for this session ------------------
    for oid, sid, ref in [
        (C.HW_ORD, C.SHEET_ORD, "普通单手写底件（含两栏纸栏）"),
        (C.HW_PAIR, C.SHEET_PAIR, "配对单两份原始受限栏手写底件"),
        (C.HW_CONS, C.SHEET_CONS, "特别咨询记录底件"),
    ]:
        ws.data["handwritten_originals"].append(
            {
                "id": oid,
                "sheet_id": sid,
                "kind": "HANDWRITTEN_ORIGINAL",
                "retained_by": C.SERVICE_DESK,
                "session_approved": True,
                "storage_ref": "借阅工坊手写底件匣（虚构）",
                "description": ref,
            }
        )

    # ---- 1) prepared ordinary sheet (earlier, own slot, sign-off+consent) --
    ws.data["sheets"].append(
        {
            "id": C.SHEET_ORD,
            "ref": C.REF_ORD,
            "paper_type": "PRACTICE_ORDINARY",
            "arrival_channel": "AFTERNOON_BATCH",
            "arrived_at_beat": "BEAT-PM-ARRIVE",
            "earlier": True,
            "slot": C.SLOT_ORD_EARLY,
            "deadline_beat": BEAT_EARLY,
            "submitter": "SUBMITTER-ORD-01·温禾（虚构来件人）",
            "has_substitute_identification_slip": True,
            "paper_values": {
                "REF_SHEET": C.REF_ORD,
                "REF_SLOT": C.SLOT_ORD_EARLY,
                "ITEM_CODE": "LOAN-FIC-ITEM-1024",
                "RES_ALIAS_FIRST": C.CANARY_ALIAS_ORD,
                "RES_TOKEN_SECOND": C.CANARY_TOKEN_ORD,
            },
            "column_lanes": {
                "RES_ALIAS_FIRST": C.CLERK_01,
                "RES_TOKEN_SECOND": C.CLERK_02,
            },
            "handwritten_original_id": C.HW_ORD,
            "signoff_id": C.SIGN_ORD,
            "consent_id": C.CONS_ORD,
            "fictional": True,
        }
    )
    ws.data["signoffs"].append(
        {
            "id": C.SIGN_ORD,
            "sheet_id": C.SHEET_ORD,
            "status": "VALID",
            "issued_at_shift": "WS-PM-PREVIOUS-CHECK",
            "valid_for_shift": CURRENT_SHIFT,
            "valid_through_beat": BEAT_EARLY,
            "authorized_handler": C.CLERK_01,
            "field_scope": ["REF_SHEET", "REF_SLOT", "ITEM_CODE", "RES_ALIAS_FIRST"],
            "required_minimum": ["REF_SHEET", "REF_SLOT", "ITEM_CODE", "RES_ALIAS_FIRST"],
            "scope_sufficient": True,
            "signed_by": C.SERVICE_DESK,
            "note": "此前有效签出的最小签认；授权一位录入员录成普通练习单合规申请所需的最小字段集。",
        }
    )
    ws.data["consents"].append(
        {
            "id": C.CONS_ORD,
            "sheet_id": C.SHEET_ORD,
            "submitter": "SUBMITTER-ORD-01·温禾（虚构）",
            "status": "GIVEN",
            # The ordinary agreed to whichever operating mode the shift chooses;
            # the canonical choice is Mode B.  The Mode A counterfactual build
            # flips this to the split mode so its gates are consistent.
            "mode": mode,
            "given_at_shift": "WS-PM-ARRIVE",
            "note": "来件人已被告知字段范围与人工组织方式，并同意在所选方式下办理（虚构同意）。",
        }
    )

    # ---- 2) hard paired sheet: only two original restricted columns --------
    ws.data["sheets"].append(
        {
            "id": C.SHEET_PAIR,
            "ref": C.REF_PAIR,
            "paper_type": "PAIRED_RESTRICTED",
            "arrival_channel": "AFTERNOON_BATCH",
            "arrived_at_beat": "BEAT-PM-ARRIVE",
            "earlier": False,
            "slot": None,
            "deadline_beat": BEAT_D,
            "submitter": "SUBMITTER-PAIR-02·（虚构来件人）",
            "has_substitute_identification_slip": False,
            "only_two_restricted_columns": True,
            "paper_values": {
                "RES_ALIAS_FIRST": C.CANARY_ALIAS_PAIR,
                "RES_TOKEN_SECOND": C.CANARY_TOKEN_PAIR,
            },
            "column_lanes": {
                "RES_ALIAS_FIRST": C.CLERK_01,
                "RES_TOKEN_SECOND": C.CLERK_02,
            },
            "handwritten_original_id": C.HW_PAIR,
            "signoff_id": None,
            "consent_id": C.CONS_PAIR,
            "fictional": True,
        }
    )
    ws.data["consents"].append(
        {
            "id": C.CONS_PAIR,
            "sheet_id": C.SHEET_PAIR,
            "submitter": "SUBMITTER-PAIR-02·（虚构来件人）",
            "status": "GIVEN",
            "mode": Mode.TWO_CLERK_SPLIT.value,
            "given_at_shift": "WS-PM-ARRIVE",
            "note": "配对单来件人同意双人分栏人工核对；但该单无最小签认、无替代认定联。",
        }
    )

    # ---- 3) non-deferrable special consultation ---------------------------
    ws.data["sheets"].append(
        {
            "id": C.SHEET_CONS,
            "ref": C.REF_CONS,
            "paper_type": "SPECIAL_CONSULTATION",
            "arrival_channel": "AFTERNOON_BATCH",
            "arrived_at_beat": "BEAT-PM-ARRIVE",
            "earlier": False,
            "slot": None,
            "deadline_beat": BEAT_D,
            "non_deferrable": True,
            "requires_actor": C.CLERK_02,
            "required_qualification": "SPECIAL_CONSULT_EXCLUSIVE",
            "submitter": "SUBMITTER-CONS-03·（虚构来件人）",
            "paper_values": {},
            "handwritten_original_id": C.HW_CONS,
            "signoff_id": None,
            "consent_id": C.CONS_CONS,
            "fictional": True,
        }
    )
    ws.data["consents"].append(
        {
            "id": C.CONS_CONS,
            "sheet_id": C.SHEET_CONS,
            "submitter": "SUBMITTER-CONS-03·（虚构来件人）",
            "status": "GIVEN",
            "mode": "SPECIAL_CONSULT",
            "given_at_shift": "WS-PM-ARRIVE",
            "note": "特别咨询不能延期；同意由唯一具备资格的操作员办理。",
        }
    )

    ws.audit(C.SERVICE_DESK, "AFTERNOON_SEED_BUILT", {
        "mode": mode,
        "basis_allowed": bool(basis.get("manual_transfer_allowed")),
        "sheets": [C.SHEET_ORD, C.SHEET_PAIR, C.SHEET_CONS],
    })
    if path is not None:
        ws.save()
    return ws


def main() -> None:
    ws = build_afternoon()
    print(f"seeded Borrowing Workshop afternoon at {ws.path}")
    print(f"transfer basis allowed: {ws.data['transfer_basis']['manual_transfer_allowed']}")


if __name__ == "__main__":
    main()
