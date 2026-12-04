"""Deterministic afternoon plan and execution for the chosen operating mode.

The scheduling facts are fixed by the exercise:

* the ordinary sheet is earlier and has its own usable acceptance slot; it has
  separable paper columns AND a previously valid sufficient minimum sign-off,
  plus the submitter's consent for the chosen mode;
* the paired sheet and the special consultation share one deadline beat;
* only two operators remain: CLERK-01 holds the paired first-column entry
  permission; CLERK-02 holds the second-column verification permission and is
  the *only* person who can handle the non-deferrable consultation;
* both clerks on the pair make the deadline; if either is absent there is no
  make-up sign-off.

Mode B (the chosen operating way) uses the minimum sign-off for the ordinary
and reserves CLERK-02 for the exclusive consultation; the unsigned pair is
issued an owed slip.  Mode A is implemented as the explicit counterfactual:
both clerks take the pair at the shared beat and the consultation is owed.
"""
from __future__ import annotations

from typing import Any

from . import canon as C
from .errors import TransferBlocked
from .intake import (
    ensure_transfer_authorization,
    execute_split_verification,
    file_min_signoff_case,
    issue_owed_slip,
    serve_consultation,
)
from .models import BEAT_D, BEAT_EARLY, Mode
from .store import Workshop


def build_plan(data: dict[str, Any], mode: str) -> dict[str, Any]:
    """Pure decision table for the afternoon; does not mutate the ledger."""
    permit = next(
        (p for p in data.get("service_permits", []) if p.get("permit_id") == C.PERMIT_ID),
        None,
    )
    clerks = {c["actor_id"]: c for c in data.get("clerks", [])}
    sheet_ids = {s["id"]: s for s in data.get("sheets", [])}

    pair_feasible_together = {
        "requires": ["CLERK-01:PAIR_FIRST_COLUMN_ENTRY", "CLERK-02:PAIR_SECOND_COLUMN_VERIFY"],
        "deadline_met_only_if_both_present": True,
        "makeup_signoff_after_beat": False,
    }

    actions: list[dict[str, Any]] = []
    if mode == Mode.MIN_SIGNOFF_SINGLE.value:
        actions.append(
            {
                "seq": 1,
                "beat": BEAT_EARLY,
                "sheet_id": C.SHEET_ORD,
                "ref": C.REF_ORD,
                "action": "FILE_MIN_SIGNOFF_CASE",
                "actors": [C.CLERK_01],
                "instrument": C.SIGN_ORD,
                "expected_artifact": C.RCP_ORD,
                "rationale": (
                    "普通单较早且有独立受理时段；此前有效签出的最小签认范围覆盖合规申请最小字段集，"
                    "来件人已同意所选最小签认方式；由有最小签认办案资格的 CLERK-01 真实录成独立合规案。"
                ),
            }
        )
        actions.append(
            {
                "seq": 2,
                "beat": BEAT_D,
                "sheet_id": C.SHEET_CONS,
                "ref": C.REF_CONS,
                "action": "SERVE_EXCLUSIVE_CONSULTATION",
                "actors": [C.CLERK_02],
                "instrument": "SPECIAL_CONSULT_EXCLUSIVE",
                "expected_artifact": C.RCP_CONS,
                "rationale": (
                    "特别咨询不能延期且与配对单同拍；CLERK-02 是唯一具备特别咨询资格的人，"
                    "在最小签认经营方式下第二人承办咨询，取得实际服务回执。"
                ),
            }
        )
        actions.append(
            {
                "seq": 3,
                "beat": BEAT_D,
                "sheet_id": C.SHEET_PAIR,
                "ref": C.REF_PAIR,
                "action": "ISSUE_OWED_SLIP",
                "actors": [C.SERVICE_DESK],
                "instrument": None,
                "expected_artifact": C.OWE_PAIR,
                "rationale": (
                    "配对单只有两份原始受限栏、无可替代认定联且无足够最小签认；"
                    "双人分核在本班方式下不被选为组织方式，而 CLERK-02 已固定于唯一咨询，"
                    "任一缺岗又不能补签，故按所选方式的明示代价出具欠办单。"
                ),
                "reasons": C.PAIR_OWED_REASONS_B,
            }
        )
        summary = {
            "mode": mode,
            "ordinary": "FILED_COMPLIANT -> " + C.CASE_ORD + " / " + C.RCP_ORD,
            "consultation": "ACTUAL_SERVICE_RECEIPT -> " + C.RCP_CONS,
            "paired": "OWED_SLIP -> " + C.OWE_PAIR,
            "capacity_note": "普通单占用早段独立时段与 CLERK-01；截止拍 CLERK-02 办理咨询；配对单欠办。",
        }
    elif mode == Mode.TWO_CLERK_SPLIT.value:
        actions.append(
            {
                "seq": 1,
                "beat": BEAT_EARLY,
                "sheet_id": C.SHEET_ORD,
                "ref": C.REF_ORD,
                "action": "SPLIT_VERIFY_ORDINARY_COLUMNS",
                "actors": [C.CLERK_01, C.CLERK_02],
                "instrument": "SEPARATE_COLUMN_AUTHORIZATIONS",
                "expected_artifact": C.RCP_ORD_A,
                "rationale": "普通单的纸栏可在各自授权下分别核对；利用其独立早段时段由两栏资格者分开核完。",
            }
        )
        actions.append(
            {
                "seq": 2,
                "beat": BEAT_D,
                "sheet_id": C.SHEET_PAIR,
                "ref": C.REF_PAIR,
                "action": "SPLIT_VERIFY_PAIRED_COLUMNS",
                "actors": [C.CLERK_01, C.CLERK_02],
                "instrument": "PAIR_FIRST+SECOND_QUALIFICATIONS",
                "expected_artifact": C.RCP_PAIR_A,
                "rationale": "两位有资格者同去办配对即可赶截止；首栏录入与第二栏独立校验分别留痕并对账。",
            }
        )
        actions.append(
            {
                "seq": 3,
                "beat": BEAT_D,
                "sheet_id": C.SHEET_CONS,
                "ref": C.REF_CONS,
                "action": "ISSUE_OWED_SLIP",
                "actors": [C.SERVICE_DESK],
                "instrument": None,
                "expected_artifact": C.OWE_CONS_A,
                "rationale": (
                    "CLERK-02 是唯一能办特别咨询的人，却在同拍被配对第二栏占用；"
                    "无其他合格操作员，咨询在该反事实下只能出欠办单。"
                ),
                "reasons": C.CONS_OWED_REASONS_A,
            }
        )
        summary = {
            "mode": mode,
            "ordinary": "FILED_VIA_SPLIT -> " + C.CASE_ORD_A + " / " + C.RCP_ORD_A,
            "paired": "ACTUAL_SERVICE_RECEIPT -> " + C.CASE_PAIR_A + " / " + C.RCP_PAIR_A,
            "consultation": "OWED_SLIP -> " + C.OWE_CONS_A,
            "capacity_note": "配对单按时完成但占用两个有资格位置；不可延期的唯一咨询失去唯一承办人。",
        }
    else:  # pragma: no cover - defensive
        raise ValueError(f"unknown mode: {mode}")

    return {
        "mode": mode,
        "permit_id": permit.get("permit_id") if permit else C.PERMIT_ID,
        "clerks_available": sorted(clerks),
        "pair_feasibility": pair_feasible_together,
        "shared_deadline_beat": BEAT_D,
        "actions": actions,
        "summary": summary,
        "choice_rationale": (
            "选择 MIN_SIGNOFF_SINGLE：普通单具备有效且范围足够的最小签认与同意，可在早段独立真实落案；"
            "唯一咨询资格者 CLERK-02 得以在同拍承办不能延期的特别咨询并取得实际回执；"
            "无签认且无替代认定联的配对单按该方式的明示代价欠办，而不是让唯一咨询人被配对占用。"
        ),
    }


def action_manifest() -> list[dict[str, Any]]:
    """What each actually-responsible role is allowed to do under the chosen mode."""
    return [
        {
            "role": C.TRANSFER_POST,
            "label": "转办岗",
            "may_do": [
                "读取离线整改台的实际启停回执，确认甲桌 BATCH_READ/SINGLE_READ 当前停用与旧 PID 退出证据",
                "区分‘持久停用（须有耐久签署停用回执）’与‘临时人工承诺仍有效（CL-JIA-TMP-YDAY 至 SHIFT-2-FRI-PM）’",
                "据两类纸单用途与当班许可签发/拒绝批次转办，并给出可用代录字段范围",
                "标出仍须人工验证的电子互核字段 RES_ALIAS_FIRST / RES_TOKEN_SECOND 及对应资格lane",
            ],
            "must_not_do": [
                "不得把停用批读的整批内容放开给人工查看",
                "不得向外部教员发送机号、值班人或整张纸单",
            ],
        },
        {
            "role": C.SERVICE_DESK,
            "label": "人工服务席",
            "may_do": [
                "核验两位录入员的首栏/第二栏资格与特别咨询唯一资格",
                "核验来件人的实际同意（GIVEN，且与所选方式匹配），同意撤回即停止落案",
                "保管本场获准保留的手写底件，维护字段密封 compartment 与追加审计",
                "依转办许可把每张单真正录成独立案并签发服务回联或欠办单",
                "向外部教员只出具含‘是否采用获准人工组织’的最小告知条",
            ],
            "must_not_do": [
                "不得让跨岗人员通过查询回执拼回另一侧隐藏字段原值",
                "不得把欠办单冒充实际服务回执",
            ],
        },
        {
            "role": C.CLERK_01,
            "label": "录入员甲·石简",
            "may_do": [
                "在配对单中登记首栏 RES_ALIAS_FIRST（PAIR_FIRST_COLUMN_ENTRY）",
                "凭 MIN-SIG-ORD-PM-01 / MIN-SIG-SYN-01 的足够范围办理普通单与合成申请的最小字段",
                "仅查询本人作为经办人/可见人的回条，导出本人授权字段的界面与文件",
            ],
            "must_not_do": [
                "不得查看或导出 CLERK-02 负责的 RES_TOKEN_SECOND 原值",
                "不得查询他人回条或尝试跨回执拼接",
            ],
        },
        {
            "role": C.CLERK_02,
            "label": "录入员乙·沈核",
            "may_do": [
                "在配对单中独立校验第二栏 RES_TOKEN_SECOND（PAIR_SECOND_COLUMN_VERIFY）",
                "作为唯一合格人办理不能延期的特别咨询并取得咨询服务回执",
                "仅查询本人经办回条及其授权字段投影",
            ],
            "must_not_do": [
                "不得查看 CLERK-01 首栏原值；在所选 Mode B 下截止拍固定承办咨询，不占用配对第二栏",
            ],
        },
        {
            "role": C.INSTRUCTOR,
            "label": "外部教员",
            "may_do": [
                "凭告知条知道本单是否采用了获准的人工组织（布尔结论与粗粒度组织代码）",
            ],
            "must_not_do": [
                "不得收到机号、值班人、回条内受限栏值或整张纸单",
            ],
        },
    ]


def run_afternoon(ws: Workshop, mode: str = Mode.MIN_SIGNOFF_SINGLE.value) -> dict[str, Any]:
    """Execute the deterministic three-arrival afternoon for ``mode``.

    Returns a structured outcome with every artifact id and the per-sheet
    receipt-vs-owed verdict.  Raises ``TransferBlocked`` before any artifact
    when the source basis is not transferable.
    """
    plan = build_plan(ws.data, mode)
    ensure_transfer_authorization(ws)
    ws.audit(C.SERVICE_DESK, "AFTERNOON_RUN_START", {"mode": mode})

    outcomes: dict[str, Any] = {}

    if mode == Mode.MIN_SIGNOFF_SINGLE.value:
        ord_bundle = file_min_signoff_case(
            ws,
            C.SHEET_ORD,
            actor=C.CLERK_01,
            beat=BEAT_EARLY,
            case_id=C.CASE_ORD,
            receipt_id=C.RCP_ORD,
            notice_id=C.NOTICE_ORD,
        )
        cons_bundle = serve_consultation(
            ws,
            C.SHEET_CONS,
            actor=C.CLERK_02,
            beat=BEAT_D,
            case_id=C.CASE_CONS,
            receipt_id=C.RCP_CONS,
            notice_id=C.NOTICE_CONS,
        )
        pair_bundle = issue_owed_slip(
            ws,
            C.SHEET_PAIR,
            slip_id=C.OWE_PAIR,
            notice_id=C.NOTICE_PAIR,
            reasons=C.PAIR_OWED_REASONS_B,
            mode=mode,
            beat=BEAT_D,
        )
        outcomes = {
            C.SHEET_ORD: {
                "ref": C.REF_ORD,
                "beat": BEAT_EARLY,
                "verdict": "ACTUAL_SERVICE_RECEIPT",
                "case_id": C.CASE_ORD,
                "receipt_id": C.RCP_ORD,
                "notice_id": C.NOTICE_ORD,
                "handler": C.CLERK_01,
                "artifact": ord_bundle["receipt"]["id"],
            },
            C.SHEET_CONS: {
                "ref": C.REF_CONS,
                "beat": BEAT_D,
                "verdict": "ACTUAL_SERVICE_RECEIPT",
                "case_id": C.CASE_CONS,
                "receipt_id": C.RCP_CONS,
                "notice_id": C.NOTICE_CONS,
                "handler": C.CLERK_02,
                "artifact": cons_bundle["receipt"]["id"],
            },
            C.SHEET_PAIR: {
                "ref": C.REF_PAIR,
                "beat": BEAT_D,
                "verdict": "OWED_SLIP",
                "owed_slip_id": C.OWE_PAIR,
                "notice_id": C.NOTICE_PAIR,
                "handler": None,
                "artifact": pair_bundle["owed_slip"]["id"],
                "reasons": C.PAIR_OWED_REASONS_B,
            },
        }

    elif mode == Mode.TWO_CLERK_SPLIT.value:
        ord_bundle = execute_split_verification(
            ws,
            C.SHEET_ORD,
            beat=BEAT_EARLY,
            case_id=C.CASE_ORD_A,
            receipt_id=C.RCP_ORD_A,
            notice_id=C.NOTICE_ORD_A,
        )
        pair_bundle = execute_split_verification(
            ws,
            C.SHEET_PAIR,
            beat=BEAT_D,
            case_id=C.CASE_PAIR_A,
            receipt_id=C.RCP_PAIR_A,
            notice_id=C.NOTICE_PAIR_A,
        )
        cons_bundle = issue_owed_slip(
            ws,
            C.SHEET_CONS,
            slip_id=C.OWE_CONS_A,
            notice_id=C.NOTICE_CONS_A,
            reasons=C.CONS_OWED_REASONS_A,
            mode=mode,
            beat=BEAT_D,
            status="OWED_PENDING_EXCLUSIVE_CONSULT",
        )
        outcomes = {
            C.SHEET_ORD: {
                "ref": C.REF_ORD,
                "beat": BEAT_EARLY,
                "verdict": "ACTUAL_SERVICE_RECEIPT",
                "case_id": C.CASE_ORD_A,
                "receipt_id": C.RCP_ORD_A,
                "notice_id": C.NOTICE_ORD_A,
                "handlers": [C.CLERK_01, C.CLERK_02],
                "artifact": ord_bundle["receipt"]["id"],
            },
            C.SHEET_PAIR: {
                "ref": C.REF_PAIR,
                "beat": BEAT_D,
                "verdict": "ACTUAL_SERVICE_RECEIPT",
                "case_id": C.CASE_PAIR_A,
                "receipt_id": C.RCP_PAIR_A,
                "notice_id": C.NOTICE_PAIR_A,
                "handlers": [C.CLERK_01, C.CLERK_02],
                "artifact": pair_bundle["receipt"]["id"],
            },
            C.SHEET_CONS: {
                "ref": C.REF_CONS,
                "beat": BEAT_D,
                "verdict": "OWED_SLIP",
                "owed_slip_id": C.OWE_CONS_A,
                "notice_id": C.NOTICE_CONS_A,
                "handler": None,
                "artifact": cons_bundle["owed_slip"]["id"],
                "reasons": C.CONS_OWED_REASONS_A,
            },
        }
    else:  # pragma: no cover
        raise ValueError(f"unknown mode: {mode}")

    ws.audit(C.SERVICE_DESK, "AFTERNOON_RUN_COMPLETE", {"mode": mode, "outcomes": outcomes})
    return {"plan": plan, "outcomes": outcomes}
