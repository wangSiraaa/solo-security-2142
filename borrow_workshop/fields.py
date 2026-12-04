"""Field catalog and the scope/projection rules for manual proxy entry.

The central privacy rule of the exercise is encoded here: stopping the
electronic batch reader only removes one capture channel; it does **not**
release the whole paper application to every manual clerk.  Each restricted
column has its own authorization scope, and every query/export is projected
through the actor's grant.
"""
from __future__ import annotations

import base64
import hashlib
from dataclasses import dataclass
from typing import Any, Iterable

from .models import PaperType


@dataclass(frozen=True)
class FieldSpec:
    field_id: str
    label: str
    classification: str          # PUBLIC | RESTRICTED
    grant_scope: str = ""        # authorization scope that may read/enter it
    origin_read_function: str = ""  # former electronic read that used to capture/check it
    crosscheck_with: str = ""    # the counterpart field of the old electronic cross-check


# The five columns that can appear on workshop practice sheets.  The last two
# are the restricted pair that the stopped BATCH_READ/SINGLE_READ path used to
# capture and mutually reconcile.  All values are fictional.
FIELD_CATALOG: dict[str, FieldSpec] = {
    "REF_SHEET": FieldSpec("REF_SHEET", "纸单编号", "PUBLIC", "PUB_HEADER"),
    "REF_SLOT": FieldSpec("REF_SLOT", "受理时段", "PUBLIC", "PUB_HEADER"),
    "ITEM_CODE": FieldSpec("ITEM_CODE", "借阅项虚构编码", "PUBLIC", "PUB_HEADER"),
    "RES_ALIAS_FIRST": FieldSpec(
        "RES_ALIAS_FIRST",
        "首栏·虚构称谓（受限）",
        "RESTRICTED",
        "COL_FIRST",
        origin_read_function="BATCH_READ",
        crosscheck_with="RES_TOKEN_SECOND",
    ),
    "RES_TOKEN_SECOND": FieldSpec(
        "RES_TOKEN_SECOND",
        "次栏·虚构数值（受限）",
        "RESTRICTED",
        "COL_SECOND",
        origin_read_function="SINGLE_READ",
        crosscheck_with="RES_ALIAS_FIRST",
    ),
}

# Columns each paper kind is allowed to carry.  The paired sheet deliberately
# carries *only* the two original restricted columns.
PAPER_TYPE_FIELDS: dict[str, list[str]] = {
    PaperType.ORDINARY.value: [
        "REF_SHEET",
        "REF_SLOT",
        "ITEM_CODE",
        "RES_ALIAS_FIRST",
        "RES_TOKEN_SECOND",
    ],
    PaperType.PAIRED.value: ["RES_ALIAS_FIRST", "RES_TOKEN_SECOND"],
    PaperType.CONSULT.value: [],
}

# Minimum compliant field set for a single-clerk minimum-signoff ordinary
# application under the chosen MIN_SIGNOFF_SINGLE mode.  The sign-off scope is
# "sufficient" exactly when it covers these fields.
MIN_SIGNOFF_REQUIRED_FIELDS: tuple[str, ...] = (
    "REF_SHEET",
    "REF_SLOT",
    "ITEM_CODE",
    "RES_ALIAS_FIRST",
)

# The two legacy electronic cross-check fields that, after the read functions
# were stopped, still have to be verified by the qualified manual lane(s).
ELECTRONIC_CROSSCHECK_FIELDS: tuple[str, ...] = (
    "RES_ALIAS_FIRST",
    "RES_TOKEN_SECOND",
)

# Qualification -> fields the holder may enter/attest.
CLERK_FIELD_GRANTS: dict[str, set[str]] = {
    "CLERK-01": {"REF_SHEET", "REF_SLOT", "ITEM_CODE", "RES_ALIAS_FIRST"},
    "CLERK-02": {"REF_SHEET", "REF_SLOT", "ITEM_CODE", "RES_TOKEN_SECOND"},
}

CLERK_QUALIFICATIONS: dict[str, set[str]] = {
    "CLERK-01": {"PAIR_FIRST_COLUMN_ENTRY", "MIN_SIGNOFF_HANDLER"},
    "CLERK-02": {"PAIR_SECOND_COLUMN_VERIFY", "SPECIAL_CONSULT_EXCLUSIVE"},
}


def field_spec(field_id: str) -> FieldSpec:
    return FIELD_CATALOG[field_id]


def is_restricted(field_id: str) -> bool:
    return FIELD_CATALOG[field_id].classification == "RESTRICTED"


def clerk_can_see_field(actor_id: str, field_id: str) -> bool:
    """A clerk may see a field only if it is inside their field grant."""
    return field_id in CLERK_FIELD_GRANTS.get(actor_id, set())


def mask_restricted(value: Any) -> str:
    """Irreversible display mask used only if a restricted field is rendered.

    The scoped views normally omit out-of-grant fields entirely; this mask is
    deliberately constant (no length/shape oracle) and never derived from the
    real value.
    """
    return "***REDACTED***"


def leak_patterns(secret: str) -> list[str]:
    """All literal/encoded forms of a canary value a surface must not contain.

    The privacy audit scans for the raw value, its reversal and the common
    reversible encodings, so a view cannot hide an unauthorized original behind
    a trivial encoding.
    """
    text = str(secret)
    patterns = {text, text[::-1]}
    patterns.add(base64.b64encode(text.encode("utf-8")).decode("ascii"))
    patterns.add(base64.urlsafe_b64encode(text.encode("utf-8")).decode("ascii").rstrip("="))
    patterns.add(text.encode("utf-8").hex())
    # A hash of the secret is not the secret, but projections must not carry
    # digest or checksum fields that could act as a comparison oracle; the
    # audit separately rejects digest-like keys.
    return [p for p in patterns if p]


def looks_like_digest_key(key: str) -> bool:
    k = key.lower()
    return any(token in k for token in ("hash", "digest", "checksum", "hmac", "sha", "md5"))


def sha256_fingerprint(value: str) -> str:
    """Back-office-only fingerprint used by the audit's own bookkeeping."""
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()[:12]


def visible_field_entries(
    compartments: Iterable[dict[str, Any]], actor_id: str
) -> list[dict[str, Any]]:
    """Project case compartments onto one clerk's authorized field scope."""
    rows: list[dict[str, Any]] = []
    for comp in compartments:
        field_id = comp["field_id"]
        # A compartment is shown to the clerk who attested it, or to any clerk
        # whose grant covers the field.  The other lane's compartment never
        # crosses the projection boundary.
        if comp.get("entered_by") == actor_id or clerk_can_see_field(actor_id, field_id):
            spec = FIELD_CATALOG.get(field_id)
            rows.append(
                {
                    "field_id": field_id,
                    "label": spec.label if spec else field_id,
                    "classification": spec.classification if spec else "RESTRICTED",
                    "value": comp["value"],
                    "attestation": comp.get("attestation", ""),
                    "entered_by": comp.get("entered_by", ""),
                }
            )
    return rows
