"""Constants, enums and JSON helpers for the fictional Borrowing Workshop.

The workshop is the manual proxy-entry layer that sits on top of the offline
remediation desk (``remediation_desk``).  Every person, sheet, code and value
here is paper-fictional; restricted columns are represented by fictional
appellations and numbers only.
"""
from __future__ import annotations

import json
from enum import Enum
from pathlib import Path
from typing import Any


class StrEnum(str, Enum):
    def __str__(self) -> str:  # pragma: no cover - trivial
        return self.value


SCHEMA = "borrow-workshop/1"
ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DESK_PATH = ROOT / "data" / "desk.json"
DEFAULT_WORKSHOP_PATH = ROOT / "data" / "workshop.json"
DEFAULT_OUT_DIR = ROOT / "out" / "afternoon"

# The deterministic afternoon shift and its shared deadline beat.
CURRENT_SHIFT = "WS-PM-2026-12-04"
BEAT_EARLY = "BEAT-PM-EARLY"
BEAT_D = "BEAT-PM-D"

# The remediation batch that is allowed onto the manual paper channel.
MANUAL_BATCH_ID = "BATCH-JIA-MANUAL-PM"
SOURCE_MACHINE = "TERM-JIA"
SOURCE_TEMP_CLOSURE = "CL-JIA-TMP-YDAY"
SOURCE_TEMP_RECEIPT = "DIS-JIA-YDAY"


class Actor(StrEnum):
    SERVICE_DESK = "SERVICE_DESK"          # 人工服务席（后台值守，掌握底件/同意/名册）
    TRANSFER_POST = "TRANSFER_POST"        # 转办岗（依据回执/纸单用途/许可给范围）
    CLERK_01 = "CLERK-01"                  # 录入员甲：配对首栏 + 最小签认办案
    CLERK_02 = "CLERK-02"                  # 录入员乙：配对第二栏独立校验 + 唯一特别咨询
    INSTRUCTOR = "INSTRUCTOR"              # 外部教员（只看获准人工组织与否）
    SUBMITTER = "SUBMITTER"                # 来件人（客户）


ACTOR_LABELS = {
    Actor.SERVICE_DESK.value: "人工服务席值班长（虚构）",
    Actor.TRANSFER_POST.value: "转办岗（虚构）",
    Actor.CLERK_01.value: "录入员甲·石简（虚构）",
    Actor.CLERK_02.value: "录入员乙·沈核（虚构）",
    Actor.INSTRUCTOR.value: "外部教员（虚构）",
    Actor.SUBMITTER.value: "来件人·温禾（虚构）",
}


class Mode(StrEnum):
    """The two admissible operating ways the shift can choose between."""

    MIN_SIGNOFF_SINGLE = "MIN_SIGNOFF_SINGLE"   # 最小签认：一位录入员办案，第二人做咨询
    TWO_CLERK_SPLIT = "TWO_CLERK_SPLIT"         # 双人分核：两栏各由有资格者分开核对


MODE_LABELS = {
    Mode.MIN_SIGNOFF_SINGLE.value: "最小签认单人办案（第二人承办特别咨询）",
    Mode.TWO_CLERK_SPLIT.value: "两位录入员分栏独立核对（配对单占用两个有资格位置）",
}


class PaperType(StrEnum):
    ORDINARY = "PRACTICE_ORDINARY"          # 普通练习单：备妥、较早、有独立受理时段
    PAIRED = "PAIRED_RESTRICTED"            # 配对单：只有两份原始受限栏，无可替代认定联
    CONSULT = "SPECIAL_CONSULTATION"        # 不能延期的特别咨询


PAPER_TYPE_LABELS = {
    PaperType.ORDINARY.value: "普通练习单",
    PaperType.PAIRED.value: "配对受限单",
    PaperType.CONSULT.value: "特别咨询",
}


class ConsentStatus(StrEnum):
    GIVEN = "GIVEN"
    WITHDRAWN = "WITHDRAWN"


class SignoffStatus(StrEnum):
    VALID = "VALID"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"


class CaseStatus(StrEnum):
    FILED_COMPLIANT = "FILED_COMPLIANT"          # 普通单真实录成的合规申请
    SERVED = "SERVED"                            # 特别咨询实际服务回执
    RECONCILED_FILED = "RECONCILED_FILED"       # 双人分核配对单录成并对账
    MIN_SIGNOFF_FILED = "MIN_SIGNOFF_FILED"     # 合成/普通单最小签认落案


class ReceiptKind(StrEnum):
    SERVICE_RECEIPT = "SERVICE_RECEIPT"
    CONSULTATION_RECEIPT = "CONSULTATION_RECEIPT"


class SlipStatus(StrEnum):
    OWED_PENDING = "OWED_PENDING_QUALIFIED_PAIR"
    OWED_CONSULT = "OWED_PENDING_EXCLUSIVE_CONSULT"


# Strict allow-list for anything that reaches an external instructor.
NOTICE_PUBLIC_KEYS = (
    "notice_id",
    "sheet_ref",
    "used_approved_manual_organization",
    "organization_code",
    "issued_at_shift",
)

# Tokens that must never appear on an external-instructor notice.  The audit
# scans serialized notices and clerk-facing surfaces for these families.
INTERNAL_FORBIDDEN_TOKENS = (
    "TERM-JIA",
    "TERM-YI",
    "TERM-BING",
    "CL-JIA-",
    "DIS-JIA-",
    "CLERK-01",
    "CLERK-02",
    "CLERK-",
    "SERVICE_DESK",
    "TRANSFER_POST",
    "PID",
    "4101",
    "4102",
    "machine_no",
    "duty",
    "值班",
    "机号",
)


def default_workshop_data() -> dict[str, Any]:
    return {
        "schema": SCHEMA,
        "sequence": 0,
        "current_shift": CURRENT_SHIFT,
        "deadline_beat": BEAT_D,
        "transfer_basis": None,
        "service_permits": [],
        "clerks": [],
        "sheets": [],
        "signoffs": [],
        "consents": [],
        "handwritten_originals": [],
        "transfer_authorizations": [],
        "cases": [],
        "receipts": [],
        "owed_slips": [],
        "notices": [],
        "audit_events": [],
    }


def load_json(path: str | Path) -> dict[str, Any]:
    with Path(path).open("r", encoding="utf-8") as fh:
        return json.load(fh)


def save_json(data: dict[str, Any], path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    tmp.replace(path)
    return path
