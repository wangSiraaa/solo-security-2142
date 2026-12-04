"""Tests for the Borrowing Workshop manual proxy-entry layer.

Covers the transfer basis bridge, both operating modes, the filing gates
(expired promise / withdrawn consent / sign-off scope), receipt-level
field isolation, external-notice minimisation and the synthetic privacy
inversion audit.  All data is fictional and deterministic.
"""
from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from remediation_desk.models import load_desk

from borrow_workshop import canon as C
from borrow_workshop.audit import audit_notice_surfaces, run_handler_privacy_audit
from borrow_workshop.authorization import (
    export_csv,
    export_json,
    list_actor_receipts,
    notice_view,
    receipt_view,
    render_text_view,
)
from borrow_workshop.basis import evaluate_transfer_basis, expire_jia_promise
from borrow_workshop.cli import main as cli_main
from borrow_workshop.errors import FilingBlocked, ReceiptAccessDenied, TransferBlocked
from borrow_workshop.intake import file_min_signoff_case, register_normal_application
from borrow_workshop.models import DEFAULT_DESK_PATH, Mode
from borrow_workshop.planner import action_manifest, run_afternoon
from borrow_workshop.rehearsal import run_full_rehearsal, run_negative_guards
from borrow_workshop.seed import build_afternoon


class BasisBridgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.desk = load_desk(DEFAULT_DESK_PATH)
        self.basis = evaluate_transfer_basis(self.desk)

    def test_canonical_temporary_promise_is_effective_and_batch_allowed(self) -> None:
        tmp = self.basis["temporary_manual_promise"]
        self.assertTrue(tmp["record_valid"])
        self.assertFalse(tmp["expired_by_shift"])
        self.assertTrue(tmp["effective_now"])
        self.assertEqual("SHIFT-2-FRI-PM", tmp["valid_through_shift"])
        self.assertTrue(self.basis["manual_transfer_allowed"])
        self.assertEqual([], self.basis["block_reasons"])

    def test_no_durable_disablement_for_jia_but_actual_stop_receipts_exist(self) -> None:
        self.assertEqual([], self.basis["durable_persistent_disables"])
        functions = {m["function"]: m for m in self.basis["electronic_methods"]}
        self.assertEqual(
            "CURRENTLY_STOPPED_UNDER_TEMPORARY_CONTROL",
            functions["BATCH_READ"]["classification"],
        )
        self.assertFalse(functions["BATCH_READ"]["currently_function_enabled"])
        self.assertEqual({4101: "EXITED"}, functions["BATCH_READ"]["old_process_states"])
        self.assertEqual({4102: "EXITED"}, functions["SINGLE_READ"]["old_process_states"])
        for evidence in functions["BATCH_READ"]["actual_start_stop_receipt_ids"]:
            self.assertIn(evidence, {"DIS-JIA-YDAY", "INV-JIA-YDAY-MANUAL",
                                     "INV-JIA-TONIGHT-CHECK", "INV-JIA-YDAY-OPEN"})

    def test_crosscheck_fields_are_flagged_for_manual_verification(self) -> None:
        ids = {c["field_id"] for c in self.basis["crosscheck_fields_still_to_verify"]}
        self.assertEqual({"RES_ALIAS_FIRST", "RES_TOKEN_SECOND"}, ids)
        for row in self.basis["crosscheck_fields_still_to_verify"]:
            self.assertTrue(row["still_requires_manual_verification"])

    def test_expired_promise_mutation_blocks_transfer_and_never_touches_canonical(self) -> None:
        mutated = expire_jia_promise(self.desk)
        mutated_basis = evaluate_transfer_basis(mutated)
        self.assertFalse(mutated_basis["manual_transfer_allowed"])
        self.assertTrue(
            any("TEMPORARY_MANUAL_PROMISE_EXPIRED" in r for r in mutated_basis["block_reasons"])
        )
        # The canonical ledger object (and file) keeps its original validity.
        canonical = evaluate_transfer_basis(load_desk(DEFAULT_DESK_PATH))
        self.assertTrue(canonical["manual_transfer_allowed"])
        closure = next(c for c in self.desk["closures"] if c["id"] == "CL-JIA-TMP-YDAY")
        self.assertEqual("SHIFT-2-FRI-PM", closure["valid_through_shift"])


class ModeBTurnoutTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.path = Path(self.tmp.name) / "workshop.json"
        self.ws = build_afternoon(self.path)
        self.result = run_afternoon(self.ws, Mode.MIN_SIGNOFF_SINGLE.value)
        self.ws.save()

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_verdicts_ordinary_receipt_consult_receipt_pair_owed(self) -> None:
        o = self.result["outcomes"]
        self.assertEqual("ACTUAL_SERVICE_RECEIPT", o[C.SHEET_ORD]["verdict"])
        self.assertEqual("ACTUAL_SERVICE_RECEIPT", o[C.SHEET_CONS]["verdict"])
        self.assertEqual("OWED_SLIP", o[C.SHEET_PAIR]["verdict"])
        self.assertEqual(C.OWE_PAIR, o[C.SHEET_PAIR]["owed_slip_id"])

    def test_ordinary_is_a_real_compliant_case_with_signoff_scope_only(self) -> None:
        case = self.ws.get("cases", C.CASE_ORD)
        self.assertEqual("FILED_COMPLIANT", case["status"])
        self.assertTrue(case["compliance"]["real_independent_case"])
        self.assertTrue(case["compliance"]["minimum_set_satisfied"])
        field_ids = {c["field_id"] for c in case["compartments"]}
        self.assertEqual(
            {"REF_SHEET", "REF_SLOT", "ITEM_CODE", "RES_ALIAS_FIRST"}, field_ids
        )
        self.assertNotIn("RES_TOKEN_SECOND", field_ids)
        receipt = self.ws.get("receipts", C.RCP_ORD)
        self.assertIn(C.CLERK_01, receipt["visible_to"])

    def test_clerk01_view_shows_authorized_alias_not_crosscheck_token(self) -> None:
        view = receipt_view(self.ws.data, C.RCP_ORD, C.CLERK_01)
        text = json.dumps(view, ensure_ascii=False)
        self.assertIn(C.CANARY_ALIAS_ORD, text)
        self.assertNotIn(C.CANARY_TOKEN_ORD, text)
        self.assertEqual([f["field_id"] for f in view["fields"] if f["classification"] == "RESTRICTED"],
                         ["RES_ALIAS_FIRST"])

    def test_clerk_receipt_listings_are_isolated(self) -> None:
        ids01 = {r["receipt_id"] for r in list_actor_receipts(self.ws.data, C.CLERK_01)}
        ids02 = {r["receipt_id"] for r in list_actor_receipts(self.ws.data, C.CLERK_02)}
        # The synthetic receipt is added by the rehearsal step, not by the
        # three-arrival run in setUp.
        self.assertEqual({C.RCP_ORD}, ids01)
        self.assertEqual({C.RCP_CONS}, ids02)
        self.assertNotIn(C.RCP_CONS, ids01)

    def test_cross_actor_receipt_query_denied(self) -> None:
        with self.assertRaises(ReceiptAccessDenied):
            receipt_view(self.ws.data, C.RCP_ORD, C.CLERK_02)
        with self.assertRaises(ReceiptAccessDenied):
            receipt_view(self.ws.data, C.RCP_CONS, C.CLERK_01)
        with self.assertRaises(ReceiptAccessDenied):
            receipt_view(self.ws.data, C.RCP_ORD, C.TRANSFER_POST)

    def test_pair_has_owed_slip_but_no_case_or_receipt(self) -> None:
        slip = self.ws.get("owed_slips", C.OWE_PAIR)
        self.assertEqual("OWED_PENDING_QUALIFIED_PAIR", slip["status"])
        self.assertFalse(slip["actual_service_receipt"])
        self.assertTrue(any("NO_SUFFICIENT_MIN_SIGNOFF" in r for r in slip["reasons"]))
        self.assertFalse(any(c["sheet_id"] == C.SHEET_PAIR for c in self.ws.data["cases"]))
        self.assertFalse(any(r["sheet_ref"] == C.REF_PAIR for r in self.ws.data["receipts"]))

    def test_consultation_served_by_exclusive_clerk(self) -> None:
        case = self.ws.get("cases", C.CASE_CONS)
        self.assertEqual("SERVED", case["status"])
        self.assertEqual([C.CLERK_02], case["handler_ids"])
        view = receipt_view(self.ws.data, C.RCP_CONS, C.CLERK_02)
        self.assertEqual("CONSULTATION_RECEIPT", view["receipt_kind"])

    def test_external_notices_are_minimal_and_leak_free(self) -> None:
        audit = audit_notice_surfaces(self.ws)
        self.assertTrue(audit["all_clean"], audit)
        notice = notice_view(self.ws.data, C.NOTICE_PAIR)
        self.assertFalse(notice["used_approved_manual_organization"])
        self.assertEqual("NOT_APPLIED_OWED", notice["organization_code"])
        serialized = json.dumps(notice_view(self.ws.data, C.NOTICE_ORD), ensure_ascii=False)
        for forbidden in ("TERM-JIA", "CLERK-01", "CL-JIA-TMP", "4101", C.CANARY_ALIAS_ORD, C.CANARY_TOKEN_ORD):
            self.assertNotIn(forbidden, serialized)

    def test_action_manifest_covers_all_roles(self) -> None:
        roles = {row["role"] for row in action_manifest()}
        self.assertEqual(
            {C.TRANSFER_POST, C.SERVICE_DESK, C.CLERK_01, C.CLERK_02, C.INSTRUCTOR},
            roles,
        )


class ModeASplitCounterfactualTests(unittest.TestCase):
    def setUp(self) -> None:
        self.ws = build_afternoon(None, mode=Mode.TWO_CLERK_SPLIT.value)
        self.result = run_afternoon(self.ws, Mode.TWO_CLERK_SPLIT.value)

    def test_pair_served_consult_owed(self) -> None:
        o = self.result["outcomes"]
        self.assertEqual("ACTUAL_SERVICE_RECEIPT", o[C.SHEET_PAIR]["verdict"])
        self.assertEqual(C.RCP_PAIR_A, o[C.SHEET_PAIR]["receipt_id"])
        self.assertEqual("OWED_SLIP", o[C.SHEET_CONS]["verdict"])
        self.assertEqual(C.OWE_CONS_A, o[C.SHEET_CONS]["owed_slip_id"])

    def test_pair_compartments_are_lane_isolated(self) -> None:
        v1 = receipt_view(self.ws.data, C.RCP_PAIR_A, C.CLERK_01)
        v2 = receipt_view(self.ws.data, C.RCP_PAIR_A, C.CLERK_02)
        t1, t2 = json.dumps(v1, ensure_ascii=False), json.dumps(v2, ensure_ascii=False)
        self.assertIn(C.CANARY_ALIAS_PAIR, t1)
        self.assertNotIn(C.CANARY_TOKEN_PAIR, t1)
        self.assertIn(C.CANARY_TOKEN_PAIR, t2)
        self.assertNotIn(C.CANARY_ALIAS_PAIR, t2)
        self.assertEqual("DUAL_ATTESTED", v1["crosscheck_state"])

    def test_ordinary_split_also_filed_in_early_slot(self) -> None:
        case = self.ws.get("cases", C.CASE_ORD_A)
        self.assertEqual("RECONCILED_FILED", case["status"])
        self.assertEqual({C.CLERK_01, C.CLERK_02}, set(case["handler_ids"]))


class GateTests(unittest.TestCase):
    def test_expired_promise_blocks_entire_batch_before_artifacts(self) -> None:
        desk = load_desk(DEFAULT_DESK_PATH)
        expired = expire_jia_promise(desk)
        ws = build_afternoon(None, desk_data=expired)
        with self.assertRaises(TransferBlocked):
            run_afternoon(ws, Mode.MIN_SIGNOFF_SINGLE.value)
        counts = {k: len(ws.data[k]) for k in ("transfer_authorizations", "cases", "receipts", "owed_slips")}
        self.assertEqual(
            {"transfer_authorizations": 0, "cases": 0, "receipts": 0, "owed_slips": 0}, counts
        )

    def test_withdrawn_consent_blocks_filing_without_case(self) -> None:
        ws = build_afternoon(None)
        ws.find("consents", C.CONS_ORD)["status"] = "WITHDRAWN"
        with self.assertRaises(FilingBlocked) as ctx:
            file_min_signoff_case(ws, C.SHEET_ORD, actor=C.CLERK_01, beat="BEAT-PM-EARLY")
        self.assertIn("CONSENT_WITHDRAWN", ctx.exception.codes)
        self.assertEqual([], ws.data["cases"])
        self.assertEqual([], ws.data["receipts"])

    def test_missing_consent_blocks(self) -> None:
        ws = build_afternoon(None)
        ws.data["consents"] = [c for c in ws.data["consents"] if c["id"] != C.CONS_ORD]
        with self.assertRaises(FilingBlocked) as ctx:
            file_min_signoff_case(ws, C.SHEET_ORD)
        self.assertIn("NO_CONSENT_RECORD", ctx.exception.codes)

    def test_wrong_handler_for_signoff_blocks(self) -> None:
        ws = build_afternoon(None)
        with self.assertRaises(FilingBlocked) as ctx:
            file_min_signoff_case(ws, C.SHEET_ORD, actor=C.CLERK_02, beat="BEAT-PM-EARLY")
        self.assertTrue(any("SIGNOFF_HANDLER_MISMATCH" in c for c in ctx.exception.codes))

    def test_insufficient_signoff_scope_blocks(self) -> None:
        ws = build_afternoon(None)
        signoff = ws.get("signoffs", C.SIGN_ORD)
        signoff["scope_sufficient"] = False
        signoff["field_scope"] = ["REF_SHEET", "ITEM_CODE"]
        with self.assertRaises(FilingBlocked) as ctx:
            file_min_signoff_case(ws, C.SHEET_ORD)
        self.assertTrue(any("SIGNOFF_SCOPE" in c for c in ctx.exception.codes))

    def test_signoff_beat_window_closed_blocks(self) -> None:
        ws = build_afternoon(None)
        with self.assertRaises(FilingBlocked) as ctx:
            file_min_signoff_case(ws, C.SHEET_ORD, beat="BEAT-PM-D")
        self.assertTrue(any("SIGNOFF_BEAT_WINDOW_CLOSED" in c for c in ctx.exception.codes))

    def test_negative_guards_helper_reports_both_blocks(self) -> None:
        guards = run_negative_guards(load_desk(DEFAULT_DESK_PATH))
        self.assertTrue(guards["expired"]["blocked"])
        self.assertEqual(0, guards["expired"]["counts"]["cases"])
        self.assertTrue(guards["consent_withdrawn"]["blocked"])
        self.assertIn("CONSENT_WITHDRAWN", guards["consent_withdrawn"]["codes"])
        self.assertEqual(0, guards["consent_withdrawn"]["counts"]["cases"])


class SyntheticPrivacyAuditTests(unittest.TestCase):
    def _build_synthetic(self) -> tuple[object, dict]:
        ws = build_afternoon(None)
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
                "submitter": "SYNTHETIC-SUBMITTER（虚构）",
                "consent_id": C.CONS_SYN,
                "signoff_id": C.SIGN_SYN,
                "handler": C.CLERK_01,
                "original_id": C.HW_SYN,
            },
        )
        file_min_signoff_case(
            ws, C.SHEET_SYN, actor=C.CLERK_01, beat=C.BEAT_SYN,
            case_id=C.CASE_SYN, receipt_id=C.RCP_SYN, notice_id=C.NOTICE_SYN,
        )
        audit = run_handler_privacy_audit(ws)
        return ws, audit

    def test_audit_passes_and_surfaces_are_clean(self) -> None:
        _, audit = self._build_synthetic()
        self.assertTrue(audit["pass"], json.dumps(audit["surfaces"], ensure_ascii=False, indent=2))
        for name, surface in audit["surfaces"].items():
            self.assertTrue(surface["clean"], (name, surface["leak_hits"], surface["digest_keys"]))
        self.assertTrue(all(p["authorized_canaries_present"] for p in audit["positive_controls"].values()))
        self.assertTrue(audit["checks_passed"]["cross_actor_queries_denied"])
        self.assertTrue(audit["checks_passed"]["receipt_listing_isolated"])

    def test_export_files_carry_authorized_only(self) -> None:
        ws, _ = self._build_synthetic()
        view = receipt_view(ws.data, C.RCP_SYN, C.CLERK_01)
        for text in (export_json(view), render_text_view(view), export_csv(view)):
            self.assertIn(C.CANARY_ALIAS_SYN, text)
            self.assertNotIn(C.CANARY_TOKEN_SYN, text)
            self.assertNotIn("7842173695", text)
            self.assertNotIn("Nzg0MjE3MzY5NQ", text)  # base64 of the numeric canary

    def test_other_actors_cannot_read_synthetic_receipt(self) -> None:
        ws, _ = self._build_synthetic()
        for actor in (C.CLERK_02, C.TRANSFER_POST, C.INSTRUCTOR):
            with self.assertRaises(ReceiptAccessDenied):
                receipt_view(ws.data, C.RCP_SYN, actor)


class RehearsalAndCliTests(unittest.TestCase):
    def test_full_rehearsal_in_temp_dir_passes_and_writes_artifacts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            result = run_full_rehearsal(
                workshop_path=tmp_path / "workshop.json",
                desk_path=DEFAULT_DESK_PATH,
                out_dir=tmp_path / "out",
            )
            self.assertTrue(result["all_required_passed"], result["checks"])
            self.assertTrue((tmp_path / "out" / "afternoon-report.md").exists())
            self.assertTrue((tmp_path / "out" / "result.json").exists())
            self.assertTrue((tmp_path / "out" / "exports" / f"{C.RCP_SYN}-{C.CLERK_01}.csv").exists())
            workshop = json.loads((tmp_path / "workshop.json").read_text(encoding="utf-8"))
            self.assertEqual("FILED_COMPLIANT", next(c for c in workshop["cases"] if c["id"] == C.CASE_ORD)["status"])

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["receipts", "--as", C.CLERK_01, "--data", str(tmp_path / "workshop.json")])
            self.assertEqual(0, rc)
            self.assertIn(C.RCP_SYN, buf.getvalue())

            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main(["receipt", C.RCP_SYN, "--as", C.CLERK_01,
                               "--data", str(tmp_path / "workshop.json"), "--format", "csv"])
            self.assertEqual(0, rc)
            self.assertIn(C.CANARY_ALIAS_SYN, buf.getvalue())
            self.assertNotIn(C.CANARY_TOKEN_SYN, buf.getvalue())

    def test_cli_denies_cross_actor_receipt(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            ws_path = Path(tmp) / "workshop.json"
            ws = build_afternoon(ws_path)
            run_afternoon(ws, Mode.MIN_SIGNOFF_SINGLE.value)
            ws.save()
            rc = cli_main(["receipt", C.RCP_ORD, "--as", C.CLERK_02, "--data", str(ws_path)])
            self.assertEqual(3, rc)


if __name__ == "__main__":
    unittest.main()
