"""Domain errors for the Borrowing Workshop."""
from __future__ import annotations


class WorkshopError(Exception):
    """Base class for workshop rule violations."""


class TransferBlocked(WorkshopError):
    """The remediation basis does not authorize transferring the batch."""

    def __init__(self, reasons: list[str]):
        self.reasons = reasons
        super().__init__("transfer blocked: " + "; ".join(reasons))


class FilingBlocked(WorkshopError):
    """A sheet cannot be recorded as a case under the current instruments."""

    def __init__(self, codes: list[str], details: dict | None = None):
        self.codes = codes
        self.details = details or {}
        super().__init__("filing blocked: " + ", ".join(codes))


class ReceiptAccessDenied(WorkshopError):
    """An actor tried to read a return slip outside their authorized scope."""

    def __init__(self, receipt_id: str, actor_id: str):
        self.receipt_id = receipt_id
        self.actor_id = actor_id
        super().__init__(f"actor {actor_id} may not query receipt {receipt_id}")
