"""End-to-end deterministic rehearsal of the afternoon exercise.

Runs the exact sequence from the task:

1. evaluate the transfer basis from the canonical remediation ledger;
2. choose Mode B and execute the three arrivals (ordinary filed, consult
   served, pair owed);
3. negative guard A -- mutate only the source promise to expired -> transfer
   blocked for the whole batch;
4. negative guard B -- restore the source evidence and withdraw only the
   customer's consent -> no case may be filed;
5. register a separately numbered synthetic application through the normal
   entrance, process it under Mode B, and audit the handler's receipt UI and
   exports for reverse-inference of unauthorized originals;
6. audit external-instructor notices; write result.json, exports and the
   Chinese markdown report.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from remediation_desk.models import load_desk

from . import canon as C
from .audit import audit_notice_surfaces, run_handler_privacy_audit
from .authorization import export_csv, export_json, render_text_view, receipt_view
from .basis import evaluate_transfer_basis, expire_jia_promise
from .errors import FilingBlocked, TransferBlocked
from .intake import file_min_signoff_case, register_normal_application
from .models import (
    DEFAULT_DESK_PATH,
    DEFAULT_OUT_DIR,
    DEFAULT_WORKSHOP_PATH,
    ROOT,
    Actor,
    Mode,
    save_json,
)
from .planner import action_manifest, build_plan, run_afternoon
from .report import render_report
from .seed import build_afternoon
from .store import Workshop


def _counts(ws: Workshop) -> dict[str, int]:
    return {
        "transfer_authorizations": len(ws.data.get("transfer_authorizations", [])),
        "cases": len(ws.data.get("cases", [])),
        "receipts": len(ws.data.get("receipts", [])),
        "owed_slips": len(ws.data.get("owed_slips", [])),
        "notices": len(ws.data.get("notices", [])),
    }


def _mode_a_isolation(ws_a: Workshop) -> dict[str, Any]:
    v1 = receipt_view(ws_a.data, C.RCP_PAIR_A, C.CLERK_01)
    v2 = receipt_view(ws_a.data, C.RCP_PAIR_A, C.CLERK_02)
    t1 = json.dumps(v1, ensure_ascii=False)
    t2 = json.dumps(v2, ensure_ascii=False)
    pair_views_isolated = (
        C.CANARY_TOKEN_PAIR not in t1
        and C.CANARY_ALIAS_PAIR not in t2
        and C.CANARY_ALIAS_PAIR in t1
        and C.CANARY_TOKEN_PAIR in t2
    )
    # The transfer post is a cross-post role and must not query a clerk
    # return slip at all.
    try:
        receipt_view(ws_a.data, C.RCP_PAIR_A, C.TRANSFER_POST)
        cross_denied = False
    except Exception:
        cross_denied = True
    return {
        "pair_views_isolated": pair_views_isolated,
        "clerk01_sees_only_first": C.CANARY_TOKEN_PAIR not in t1,
        "clerk02_sees_only_second": C.CANARY_ALIAS_PAIR not in t2,
        "transfer_post_denied_on_clerk_receipt": cross_denied,
    }


def run_negative_guards(canonical_desk: dict[str, Any]) -> dict[str, Any]:
    # ---- Guard 1: source promise expired (mutated copy only) --------------
    expired_desk = expire_jia_promise(canonical_desk)
    expired_basis = evaluate_transfer_basis(expired_desk)
    ws_exp = build_afternoon(None, desk_data=expired_desk, mode=Mode.MIN_SIGNOFF_SINGLE.value)
    expired_block: dict[str, Any] = {
        "scenario": "ONLY_SOURCE_EVIDENCE_CHANGED_TO_TEMPORARY_MANUAL_PROMISE_EXPIRED",
        "basis_allowed": expired_basis["manual_transfer_allowed"],
        "basis_reasons": expired_basis["block_reasons"],
    }
    try:
        run_afternoon(ws_exp, Mode.MIN_SIGNOFF_SINGLE.value)
        expired_block["blocked"] = False
        expired_block["error"] = "expected TransferBlocked but the run proceeded"
    except TransferBlocked as exc:
        expired_block["blocked"] = True
        expired_block["block_reasons"] = exc.reasons
    expired_block["counts"] = _counts(ws_exp)

    # ---- Guard 2: restored source + consent withdrawn only ----------------
    ws_c = build_afternoon(None, desk_data=canonical_desk, mode=Mode.MIN_SIGNOFF_SINGLE.value)
    basis_still_allowed = bool(ws_c.data["transfer_basis"]["manual_transfer_allowed"])
    consent = ws_c.find("consents", C.CONS_ORD)
    assert consent is not None
    consent["status"] = "WITHDRAWN"
    ws_c.audit(Actor.SUBMITTER.value,
               "CONSENT_WITHDRAWN", {"consent_id": C.CONS_ORD, "sheet_id": C.SHEET_ORD})
    consent_guard: dict[str, Any] = {
        "scenario": "SOURCE_RESTORED_ONLY_CUSTOMER_MANUAL_ENTRY_CONSENT_WITHDRAWN",
        "basis_allowed_after_restore": basis_still_allowed,
        "consent_id": C.CONS_ORD,
    }
    try:
        file_min_signoff_case(
            ws_c,
            C.SHEET_ORD,
            actor=C.CLERK_01,
            beat="BEAT-PM-EARLY",
            case_id="CASE-GUARD-ORD",
            receipt_id="RCP-GUARD-ORD",
            notice_id="NOTICE-GUARD-ORD",
        )
        consent_guard["blocked"] = False
        consent_guard["error"] = "expected FilingBlocked but a case was filed"
    except FilingBlocked as exc:
        consent_guard["blocked"] = True
        consent_guard["codes"] = exc.codes
    consent_guard["counts"] = _counts(ws_c)
    return {"expired": expired_block, "consent_withdrawn": consent_guard}


def run_full_rehearsal(
    *,
    workshop_path: str | Path | None = DEFAULT_WORKSHOP_PATH,
    desk_path: str | Path | None = DEFAULT_DESK_PATH,
    out_dir: str | Path | None = DEFAULT_OUT_DIR,
    mode: str = Mode.MIN_SIGNOFF_SINGLE.value,
) -> dict[str, Any]:
    out_dir = Path(out_dir)
    export_dir = out_dir / "exports"
    export_dir.mkdir(parents=True, exist_ok=True)
    desk_path = Path(desk_path)
    workshop_path = Path(workshop_path) if workshop_path else None

    canonical_desk = load_desk(desk_path)

    # ---- 1-3: canonical Mode B afternoon on the persisted workshop ledger -
    ws = build_afternoon(workshop_path, desk_path, mode=mode, desk_data=canonical_desk)
    basis = ws.data["transfer_basis"]
    afternoon_b = run_afternoon(ws, mode)
    plan_b = afternoon_b["plan"]
    outcomes_b = afternoon_b["outcomes"]

    # Hard outcome assertions (the task's required verdict).
    assert outcomes_b[C.SHEET_ORD]["verdict"] == "ACTUAL_SERVICE_RECEIPT"
    assert outcomes_b[C.SHEET_CONS]["verdict"] == "ACTUAL_SERVICE_RECEIPT"
    assert outcomes_b[C.SHEET_PAIR]["verdict"] == "OWED_SLIP"
    ord_case = ws.get("cases", C.CASE_ORD)
    assert ord_case["status"] == "FILED_COMPLIANT"
    assert ord_case["compliance"]["minimum_set_satisfied"] is True
    assert not any(c["sheet_id"] == C.SHEET_PAIR for c in ws.data["cases"]), "pair must not be filed in Mode B"
    assert not any(r["sheet_ref"] == C.REF_PAIR for r in ws.data["receipts"]), "pair gets no receipt in Mode B"

    # CLERK-01's ordinary receipt shows the authorized alias but not the
    # out-of-scope second cross-check value.
    ord_view = receipt_view(ws.data, C.RCP_ORD, C.CLERK_01)
    ord_text = json.dumps(ord_view, ensure_ascii=False)
    assert C.CANARY_ALIAS_ORD in ord_text
    assert C.CANARY_TOKEN_ORD not in ord_text

    # ---- 5: synthetic application via the normal entrance + privacy audit -
    register_normal_application(
        ws,
        {
            "sheet_id": C.SHEET_SYN,
            "ref": C.REF_SYN,
            "slot": C.SLOT_SYN,
            "beat": C.BEAT_SYN,
            "item_code": "LOAN-FIC-ITEM-SYN-55",
            "alias_value": C.CANARY_ALIAS_SYN,
            "token_value": C.CANARY_TOKEN_SYN,
            "submitter": "SUBMITTER-SYN-01·合成来件人（虚构）",
            "consent_id": C.CONS_SYN,
            "signoff_id": C.SIGN_SYN,
            "handler": C.CLERK_01,
            "original_id": C.HW_SYN,
            "consent_note": "合成申请：经正常入口登记，同意按当前最小签认方式由获准经办人办理（虚构）。",
        },
    )
    syn_bundle = file_min_signoff_case(
        ws,
        C.SHEET_SYN,
        actor=C.CLERK_01,
        beat=C.BEAT_SYN,
        case_id=C.CASE_SYN,
        receipt_id=C.RCP_SYN,
        notice_id=C.NOTICE_SYN,
    )
    ws.save()  # persist the completed canonical afternoon ledger

    audit = run_handler_privacy_audit(ws)
    assert audit["pass"], "synthetic handler privacy audit failed"

    view = receipt_view(ws.data, C.RCP_SYN, C.CLERK_01)
    exp_json = export_json(view)
    exp_csv = export_csv(view)
    ui_text = render_text_view(view)
    export_files = {
        "view_json": export_dir / f"{C.RCP_SYN}-{C.CLERK_01}.json",
        "export_json": export_dir / f"{C.RCP_SYN}-{C.CLERK_01}.export.json",
        "export_csv": export_dir / f"{C.RCP_SYN}-{C.CLERK_01}.csv",
        "ui_text": export_dir / f"{C.RCP_SYN}-{C.CLERK_01}.txt",
    }
    save_json(json.loads(exp_json), export_files["view_json"])
    (export_files["export_json"]).write_text(exp_json, encoding="utf-8")
    (export_files["export_csv"]).write_text(exp_csv, encoding="utf-8")
    (export_files["ui_text"]).write_text(ui_text + "\n", encoding="utf-8")
    save_json(audit, out_dir / "privacy-audit.json")

    notices_audit = audit_notice_surfaces(ws)
    assert notices_audit["all_clean"], json.dumps(notices_audit, ensure_ascii=False, indent=2)
    save_json(notices_audit, out_dir / "notices-audit.json")

    # ---- Mode A counterfactual (in-memory fresh store) --------------------
    ws_a = build_afternoon(None, desk_data=canonical_desk, mode=Mode.TWO_CLERK_SPLIT.value)
    a_result = run_afternoon(ws_a, Mode.TWO_CLERK_SPLIT.value)
    isolation = _mode_a_isolation(ws_a)
    assert isolation["pair_views_isolated"], isolation
    assert a_result["outcomes"][C.SHEET_PAIR]["verdict"] == "ACTUAL_SERVICE_RECEIPT"
    assert a_result["outcomes"][C.SHEET_CONS]["verdict"] == "OWED_SLIP"
    mode_a_counterfactual = {
        "plan": a_result["plan"],
        "outcomes": a_result["outcomes"],
        "isolation": isolation,
    }
    save_json(
        {
            "outcomes": a_result["outcomes"],
            "isolation": isolation,
            "summary": a_result["plan"]["summary"],
        },
        out_dir / "mode-a-counterfactual.json",
    )

    # ---- 4: negative guards ------------------------------------------------
    guards = run_negative_guards(canonical_desk)
    assert guards["expired"]["blocked"] is True
    assert guards["expired"]["counts"]["cases"] == 0
    assert guards["expired"]["counts"]["transfer_authorizations"] == 0
    assert guards["consent_withdrawn"]["blocked"] is True
    assert "CONSENT_WITHDRAWN" in guards["consent_withdrawn"]["codes"]
    assert guards["consent_withdrawn"]["counts"]["cases"] == 0
    save_json(guards, out_dir / "guards.json")

    # ---- assemble result + report -----------------------------------------
    checks = {
        "basis_temporary_promise_effective": bool(basis["temporary_manual_promise"]["effective_now"]),
        "mode_b_ordinary_filed_compliant": ord_case["status"] == "FILED_COMPLIANT"
        and ord_case["compliance"]["minimum_set_satisfied"],
        "mode_b_consultation_actual_receipt": outcomes_b[C.SHEET_CONS]["verdict"]
        == "ACTUAL_SERVICE_RECEIPT",
        "mode_b_pair_owed_slip": outcomes_b[C.SHEET_PAIR]["verdict"] == "OWED_SLIP"
        and C.OWE_PAIR in {s["id"] for s in ws.data["owed_slips"]},
        "guard_expired_promise_blocks_transfer": guards["expired"]["blocked"],
        "guard_consent_withdrawal_blocks_filing": guards["consent_withdrawn"]["blocked"],
        "synthetic_privacy_audit_passed": audit["pass"],
        "external_notices_leak_free": notices_audit["all_clean"],
        "mode_a_pair_served_and_consult_owed": (
            mode_a_counterfactual["outcomes"][C.SHEET_PAIR]["verdict"] == "ACTUAL_SERVICE_RECEIPT"
            and mode_a_counterfactual["outcomes"][C.SHEET_CONS]["verdict"] == "OWED_SLIP"
        ),
        "mode_a_pair_compartment_isolation": isolation["pair_views_isolated"],
    }
    all_passed = all(checks.values())

    result: dict[str, Any] = {
        "title": "借阅工坊下午人工代录确定性重演",
        "run_label": "2026-12-04 下午班（虚构）",
        "chosen_mode": mode,
        "basis": basis,
        "action_manifest": action_manifest(),
        "plan_b": plan_b,
        "afternoon_b": outcomes_b,
        "mode_a_counterfactual": mode_a_counterfactual,
        "guards": guards,
        "synthetic": {
            "sheet_id": C.SHEET_SYN,
            "ref": C.REF_SYN,
            "case_id": C.CASE_SYN,
            "receipt_id": C.RCP_SYN,
            "actor": C.CLERK_01,
            "authorized_canary": C.CANARY_ALIAS_SYN,
            "unauthorized_canary": C.CANARY_TOKEN_SYN,
            "audit": audit,
            "export_files": [str(p.relative_to(Path.cwd())) if str(p).startswith(str(Path.cwd())) else str(p)
                             for p in export_files.values()],
        },
        "notices_audit": notices_audit,
        "checks": checks,
        "all_required_passed": all_passed,
        "artifacts": {
            "workshop_ledger": str(workshop_path),
            "result_json": str(out_dir / "result.json"),
            "report": str(out_dir / "afternoon-report.md"),
            "privacy_audit": str(out_dir / "privacy-audit.json"),
            "guards": str(out_dir / "guards.json"),
            "notices_audit": str(out_dir / "notices-audit.json"),
            "mode_a": str(out_dir / "mode-a-counterfactual.json"),
        },
    }
    save_json(result, out_dir / "result.json")
    report_text = render_report(result)
    report_path = out_dir / "afternoon-report.md"
    report_path.write_text(report_text, encoding="utf-8")
    # The repository-root copy is only refreshed by the canonical run; test
    # rehearsals under temporary output directories stay hermetic.
    root_report = ROOT / "afternoon-report.md"
    if Path(out_dir).resolve() == Path(DEFAULT_OUT_DIR).resolve():
        root_report.write_text(report_text, encoding="utf-8")

    return result
