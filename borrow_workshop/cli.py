"""Command line interface for the Borrowing Workshop manual-entry layer."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from remediation_desk.models import load_desk

from .authorization import (
    export_csv,
    export_json,
    list_actor_receipts,
    notice_view,
    receipt_view,
    render_text_view,
)
from .basis import evaluate_transfer_basis
from .errors import ReceiptAccessDenied
from .intake import register_normal_application
from .models import DEFAULT_DESK_PATH, DEFAULT_OUT_DIR, DEFAULT_WORKSHOP_PATH, Mode
from .planner import action_manifest, build_plan
from .rehearsal import run_full_rehearsal, run_negative_guards
from .seed import build_afternoon
from .store import Workshop


def _print_json(value: Any) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def _load_workshop(path: str) -> Workshop:
    return Workshop(path)


def cmd_seed(args: argparse.Namespace) -> int:
    ws = build_afternoon(args.data, args.desk, mode=args.mode)
    print(f"seeded Borrowing Workshop afternoon at {ws.path}")
    print(f"transfer basis allowed: {ws.data['transfer_basis']['manual_transfer_allowed']}")
    return 0


def cmd_basis(args: argparse.Namespace) -> int:
    desk = load_desk(args.desk)
    basis = evaluate_transfer_basis(desk)
    if args.json:
        _print_json(basis)
        return 0
    tmp = basis["temporary_manual_promise"]
    print(f"batch {basis['batch_id']} from {basis['source_machine_no']} @ {basis['evaluated_at_shift']}")
    print(f"manual_transfer_allowed: {basis['manual_transfer_allowed']}")
    print(f"durable persistent disables: {len(basis['durable_persistent_disables'])}")
    for m in basis["electronic_methods"]:
        print(f"  - {m['uid']} {m['function']}: {m['classification']} "
              f"evidence={','.join(m['actual_start_stop_receipt_ids'])}")
    print(f"temporary promise {tmp['closure_id']}: effective={tmp['effective_now']} "
          f"expired={tmp['expired_by_shift']} through={tmp['valid_through_shift']} "
          f"max={tmp['max_tonight_completions']}")
    if basis["block_reasons"]:
        for reason in basis["block_reasons"]:
            print(f"  BLOCK: {reason}")
    print("usable field scope:", ", ".join(basis["usable_proxy_entry_field_scope"]))
    print("still-to-verify cross-check fields:",
          ", ".join(c["field_id"] for c in basis["crosscheck_fields_still_to_verify"]))
    return 0 if basis["manual_transfer_allowed"] else 2


def cmd_plan(args: argparse.Namespace) -> int:
    path = Path(args.data)
    if path.exists():
        ws = _load_workshop(args.data)
        data = ws.data
    else:
        ws = build_afternoon(None, args.desk, mode=args.mode)
        data = ws.data
    plan = build_plan(data, args.mode)
    if args.json:
        _print_json(plan)
        return 0
    print(f"mode: {plan['mode']}")
    for action in plan["actions"]:
        print(f"[{action['seq']}] {action['beat']} {action['ref']} -> {action['action']} "
              f"actors={','.join(action['actors'])} artifact={action['expected_artifact']}")
    print(plan["summary"])
    return 0


def cmd_transfer(args: argparse.Namespace) -> int:
    ws = _load_workshop(args.data)
    basis = ws.data.get("transfer_basis") or evaluate_transfer_basis(load_desk(args.desk))
    permit = next((p for p in ws.data.get("service_permits", [])
                   if p.get("permit_id") == "PERMIT-WS-PM-20261204"), None)
    auth = ws.find("transfer_authorizations", "TAUTH-JIA-PM-01")
    payload = {
        "transfer_post_decision": {
            "batch_id": basis.get("batch_id"),
            "manual_transfer_allowed": basis.get("manual_transfer_allowed"),
            "block_reasons": basis.get("block_reasons", []),
            "durable_persistent_disables": basis.get("durable_persistent_disables", []),
            "temporary_manual_promise": basis.get("temporary_manual_promise"),
            "usable_proxy_entry_field_scope": basis.get("usable_proxy_entry_field_scope"),
            "crosscheck_fields_still_to_verify": basis.get("crosscheck_fields_still_to_verify"),
            "shift_permit": {
                "permit_id": permit.get("permit_id") if permit else None,
                "effective": permit.get("effective") if permit else None,
                "allowed_modes": permit.get("allowed_modes") if permit else None,
                "field_grants": permit.get("field_grants") if permit else None,
            },
            "issued_transfer_authorization": auth,
        }
    }
    if args.json:
        _print_json(payload)
        return 0 if basis.get("manual_transfer_allowed") else 2
    d = payload["transfer_post_decision"]
    print(f"batch {d['batch_id']}: transfer_allowed={d['manual_transfer_allowed']}")
    print(f"durable disables: {len(d['durable_persistent_disables'])}; "
          f"temp promise effective={d['temporary_manual_promise']['effective_now']} "
          f"through={d['temporary_manual_promise']['valid_through_shift']}")
    print("usable field scope:", ", ".join(d["usable_proxy_entry_field_scope"]))
    print("recheck fields:", ", ".join(c["field_id"] for c in d["crosscheck_fields_still_to_verify"]))
    if d["shift_permit"]["field_grants"]:
        for actor, grants in d["shift_permit"]["field_grants"].items():
            print(f"  grant {actor}: {', '.join(grants)}")
    if auth:
        print(f"issued authorization: {auth['id']} ({auth['status']})")
    else:
        print("no transfer authorization issued yet; run `rehearse` or the intake flow.")
    for reason in d["block_reasons"]:
        print(f"  BLOCK: {reason}")
    return 0 if d["manual_transfer_allowed"] else 2


def cmd_actions(args: argparse.Namespace) -> int:
    manifest = action_manifest()
    if args.json:
        _print_json(manifest)
        return 0
    for role in manifest:
        print(f"== {role['label']} ({role['role']}) ==")
        print("  可做:")
        for item in role["may_do"]:
            print(f"    + {item}")
        print("  禁止:")
        for item in role["must_not_do"]:
            print(f"    - {item}")
    return 0


def cmd_rehearse(args: argparse.Namespace) -> int:
    try:
        result = run_full_rehearsal(
            workshop_path=args.data,
            desk_path=args.desk,
            out_dir=args.out,
            mode=args.mode,
        )
    except Exception as exc:  # noqa: BLE001 - CLI boundary wants a clean failure
        print(f"rehearsal failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 2
    print("== Borrowing Workshop rehearsal ==")
    for sheet_id, outcome in result["afternoon_b"].items():
        verdict = outcome["verdict"]
        artifact = outcome.get("receipt_id") or outcome.get("owed_slip_id")
        print(f"  {outcome['ref']}: {verdict} -> {artifact}")
    syn = result["synthetic"]["audit"]
    print(f"  synthetic privacy audit pass: {syn['pass']}")
    print(f"  notices leak-free: {result['notices_audit']['all_clean']}")
    print(f"  guards expired-blocked={result['guards']['expired']['blocked']} "
          f"consent-blocked={result['guards']['consent_withdrawn']['blocked']}")
    print(f"ALL_REQUIRED_PASSED = {result['all_required_passed']}")
    print(f"report: {result['artifacts']['report']}")
    return 0 if result["all_required_passed"] else 1


def cmd_receipts(args: argparse.Namespace) -> int:
    ws = _load_workshop(args.data)
    rows = list_actor_receipts(ws.data, args.as_actor)
    if args.json:
        _print_json(rows)
        return 0
    if not rows:
        print(f"no queryable receipts for {args.as_actor}")
        return 0
    for row in rows:
        print(f"{row['receipt_id']}  {row['kind']:<22} {row['status']:<8} {row['sheet_ref']} @ {row['issued_beat']}")
    return 0


def cmd_receipt(args: argparse.Namespace) -> int:
    ws = _load_workshop(args.data)
    try:
        view = receipt_view(ws.data, args.receipt_id, args.as_actor)
    except ReceiptAccessDenied as exc:
        print(f"denied: {exc}", file=sys.stderr)
        return 3
    except KeyError as exc:
        print(f"not found: {exc}", file=sys.stderr)
        return 2
    if args.format == "json":
        text = export_json(view)
    elif args.format == "csv":
        text = export_csv(view)
    else:
        text = render_text_view(view)
    if args.export:
        Path(args.export).write_text(text, encoding="utf-8")
        print(f"exported {args.receipt_id} as {args.format} to {args.export}")
    else:
        print(text, end="" if text.endswith("\n") else "\n")
    return 0


def cmd_notice(args: argparse.Namespace) -> int:
    ws = _load_workshop(args.data)
    try:
        view = notice_view(ws.data, args.notice_id)
    except KeyError as exc:
        print(f"not found: {exc}", file=sys.stderr)
        return 2
    if args.json:
        _print_json(view)
    else:
        print(f"notice {view['notice_id']} for {view['sheet_ref']}")
        print(f"  used_approved_manual_organization: {view['used_approved_manual_organization']}")
        print(f"  organization_code: {view['organization_code']}")
        print(f"  issued_at_shift: {view['issued_at_shift']}")
    return 0


def cmd_guards(args: argparse.Namespace) -> int:
    desk = load_desk(args.desk)
    guards = run_negative_guards(desk)
    if args.json:
        _print_json(guards)
    else:
        e = guards["expired"]
        c = guards["consent_withdrawn"]
        print(f"[guard 1] expired promise -> blocked={e['blocked']} reasons={e.get('block_reasons')} counts={e['counts']}")
        print(f"[guard 2] consent withdrawn -> blocked={c['blocked']} codes={c.get('codes')} counts={c['counts']}")
    return 0 if guards["expired"]["blocked"] and guards["consent_withdrawn"]["blocked"] else 1


def cmd_intake(args: argparse.Namespace) -> int:
    payload = json.loads(Path(args.file).read_text(encoding="utf-8"))
    ws = _load_workshop(args.data)
    sheet = register_normal_application(ws, payload)
    ws.save()
    print(sheet["id"])
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="workshop", description="Fictional Borrowing Workshop manual-entry desk")
    parser.add_argument("--data", default=str(DEFAULT_WORKSHOP_PATH), help="workshop JSON ledger")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("seed", help="(re)create the deterministic afternoon ledger")
    p.add_argument("--data", default=str(DEFAULT_WORKSHOP_PATH))
    p.add_argument("--desk", default=str(DEFAULT_DESK_PATH))
    p.add_argument("--mode", choices=[m.value for m in Mode], default=Mode.MIN_SIGNOFF_SINGLE.value)
    p.set_defaults(func=cmd_seed)

    p = sub.add_parser("basis", help="transfer-post basis and field scope from the remediation desk")
    p.add_argument("--desk", default=str(DEFAULT_DESK_PATH))
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_basis)

    p = sub.add_parser("plan", help="show the deterministic plan for a mode")
    p.add_argument("--data", default=str(DEFAULT_WORKSHOP_PATH))
    p.add_argument("--desk", default=str(DEFAULT_DESK_PATH))
    p.add_argument("--mode", choices=[m.value for m in Mode], default=Mode.MIN_SIGNOFF_SINGLE.value)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_plan)

    p = sub.add_parser("transfer", help="transfer-post decision: basis, field scope and shift permit")
    p.add_argument("--data", default=str(DEFAULT_WORKSHOP_PATH))
    p.add_argument("--desk", default=str(DEFAULT_DESK_PATH))
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_transfer)

    p = sub.add_parser("actions", help="publish the actions each responsible role may perform")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_actions)

    p = sub.add_parser("rehearse", help="run the full required afternoon rehearsal and write the report")
    p.add_argument("--data", default=str(DEFAULT_WORKSHOP_PATH))
    p.add_argument("--desk", default=str(DEFAULT_DESK_PATH))
    p.add_argument("--out", default=str(DEFAULT_OUT_DIR))
    p.add_argument("--mode", choices=[m.value for m in Mode], default=Mode.MIN_SIGNOFF_SINGLE.value)
    p.set_defaults(func=cmd_rehearse)

    p = sub.add_parser("receipts", help="list receipts queryable by an actor")
    p.add_argument("--data", default=str(DEFAULT_WORKSHOP_PATH))
    p.add_argument("--as", dest="as_actor", required=True)
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_receipts)

    p = sub.add_parser("receipt", help="query/export one return slip as an authorized actor")
    p.add_argument("receipt_id")
    p.add_argument("--data", default=str(DEFAULT_WORKSHOP_PATH))
    p.add_argument("--as", dest="as_actor", required=True)
    p.add_argument("--format", choices=["text", "json", "csv"], default="text")
    p.add_argument("--export", default="")
    p.set_defaults(func=cmd_receipt)

    p = sub.add_parser("notice", help="show the strict external-instructor notice")
    p.add_argument("notice_id")
    p.add_argument("--data", default=str(DEFAULT_WORKSHOP_PATH))
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_notice)

    p = sub.add_parser("guards", help="run the two negative evidence/consent guards")
    p.add_argument("--desk", default=str(DEFAULT_DESK_PATH))
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_guards)

    p = sub.add_parser("intake", help="register a new application through the normal entrance (JSON payload)")
    p.add_argument("--data", default=str(DEFAULT_WORKSHOP_PATH))
    p.add_argument("--file", required=True)
    p.set_defaults(func=cmd_intake)

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
