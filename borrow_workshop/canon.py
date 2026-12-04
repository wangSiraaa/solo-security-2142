"""Deterministic identifiers and fictional canary values for the afternoon.

Nothing here is real personal data: names are fictional appellations and the
numbers are fictional tokens used as restricted-column canaries.
"""
from __future__ import annotations

from .models import BEAT_D, BEAT_EARLY, CURRENT_SHIFT

SHIFT = CURRENT_SHIFT
PERMIT_ID = "PERMIT-WS-PM-20261204"

CLERK_01 = "CLERK-01"
CLERK_02 = "CLERK-02"
SERVICE_DESK = "SERVICE_DESK"
TRANSFER_POST = "TRANSFER_POST"
INSTRUCTOR = "INSTRUCTOR"

# --- the three arrivals -----------------------------------------------------
SHEET_ORD = "SHEET-ORD-PM-01"
REF_ORD = "ORD-2026-PM-01"
SIGN_ORD = "MIN-SIG-ORD-PM-01"
CONS_ORD = "CONS-ORD-PM-01"
HW_ORD = "HW-ORD-PM-01"
SLOT_ORD_EARLY = "SLOT-PM-EARLY-1"

SHEET_PAIR = "SHEET-PAIR-PM-02"
REF_PAIR = "PAIR-2026-PM-02"
CONS_PAIR = "CONS-PAIR-PM-02"
HW_PAIR = "HW-PAIR-PM-02"

SHEET_CONS = "SHEET-CONS-PM-03"
REF_CONS = "CONS-2026-PM-03"
CONS_CONS = "CONS-CONS-PM-03"
HW_CONS = "HW-CONS-PM-03"

# --- Mode B canonical artifacts --------------------------------------------
CASE_ORD = "CASE-WS-ORD-01"
RCP_ORD = "RCP-WS-ORD-01"
NOTICE_ORD = "NOTICE-WS-ORD-01"

OWE_PAIR = "OWE-WS-PAIR-01"
NOTICE_PAIR = "NOTICE-WS-PAIR-01"

CASE_CONS = "CASE-WS-CONS-01"
RCP_CONS = "RCP-WS-CONS-01"
NOTICE_CONS = "NOTICE-WS-CONS-01"

# --- Mode A counterfactual artifacts (fresh store) -------------------------
CASE_ORD_A = "CASE-WS-ORD-A1"
RCP_ORD_A = "RCP-WS-ORD-A1"
NOTICE_ORD_A = "NOTICE-WS-ORD-A1"

CASE_PAIR_A = "CASE-WS-PAIR-01"
RCP_PAIR_A = "RCP-WS-PAIR-01"
NOTICE_PAIR_A = "NOTICE-WS-PAIR-01"

OWE_CONS_A = "OWE-WS-CONS-01"
NOTICE_CONS_A = "NOTICE-WS-CONS-01"

# --- synthetic separately-numbered application -----------------------------
SHEET_SYN = "SHEET-SYN-20261204-01"
REF_SYN = "SYN-APP-20261204-0001"
CONS_SYN = "CONS-SYN-01"
SIGN_SYN = "MIN-SIG-SYN-01"
HW_SYN = "HW-SYN-20261204-01"
SLOT_SYN = "SLOT-PM-NORMAL-1"
BEAT_SYN = "BEAT-PM-AFTER"
CASE_SYN = "CASE-WS-SYN-01"
RCP_SYN = "RCP-WS-SYN-01"
NOTICE_SYN = "NOTICE-WS-SYN-01"

# --- fictional restricted values (canaries) --------------------------------
# Ordinary sheet: first column is inside the pre-existing minimum sign-off;
# the second cross-check column stays on the retained handwritten original and
# is NOT part of the minimum compliant case.
CANARY_ALIAS_ORD = "FIC-ALIAS-ORD01-NANWU-7301"   # 首栏·虚构称谓（CLERK-01 获准）
CANARY_TOKEN_ORD = "48217"                         # 次栏·虚构数值（最小签认范围外）

# Paired sheet: the two original restricted columns.
CANARY_ALIAS_PAIR = "FIC-ALIAS-PAIR02-BEYAN-6390"  # 首栏 -> CLERK-01
CANARY_TOKEN_PAIR = "63904"                         # 次栏 -> CLERK-02

# Synthetic application: CLERK-01's minimum sign-off covers only the alias;
# the numeric second column is the unauthorized original the privacy audit
# must prove cannot be inferred from the handler's interface or export.
CANARY_ALIAS_SYN = "FIC-SYN-ALIAS-QINGYOU-7Q2K"    # 获准原值（正向对照，必须可见）
CANARY_TOKEN_SYN = "7842173695"                     # 未授权原值（审计负向金丝雀）

EARLY_BEAT = BEAT_EARLY
SHARED_BEAT = BEAT_D

PAIR_OWED_REASONS_B = [
    "PAIRED_SHEET_HAS_NO_SUFFICIENT_MIN_SIGNOFF",
    "PAIR_REQUIRES_BOTH_QUALIFIED_POSITIONS_AT_SAME_BEAT",
    "CLERK_02_IS_THE_UNIQUE_QUALIFIED_ACTOR_FOR_NON_DEFERRABLE_SPECIAL_CONSULT",
    "SHARED_DEADLINE_BEAT_WITH_SPECIAL_CONSULT",
    "EITHER_CLERK_ABSENT_MEANS_NO_MAKEUP_SIGNOFF_AFTER_BEAT",
    "CHOSEN_MODE_MIN_SIGNOFF_ROUTES_UNSIGNED_PAIR_TO_OWED_HANDLING",
]

CONS_OWED_REASONS_A = [
    "CLERK_02_ASSIGNED_TO_PAIRED_SHEET_SECOND_COLUMN_AT_SHARED_BEAT",
    "SPECIAL_CONSULT_HAS_NO_OTHER_QUALIFIED_OPERATOR",
    "CONSULTATION_IS_NON_DEFERRABLE_AND_SHARES_THE_PAIR_DEADLINE_BEAT",
]
