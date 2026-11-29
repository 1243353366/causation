from __future__ import annotations
"""Preservation layer — defensive only.

Two facts make early preservation urgent, and neither of them is a
strategy against anyone:

1. Platforms delete things. Public copies, and later backup copies, age
   out on retention schedules the record-keeper does not control.
2. Human memory is reconstructive. A statement first recorded long after
   the events it describes is more exposed to reconstruction than a
   contemporaneous record — for every source, symmetrically.

This module therefore does exactly two things: it flags how close each
preserved item's *platform copy* is to its estimated retention limits,
and it flags recollections that were first recorded late. It does NOT
score anyone's credibility, infer anyone's emotional state, and it
contains nothing that provokes, induces, or engineers a reaction in
any person. Provocation is manipulation and psychologizing — see
docs/MEMORY_AND_RETENTION.md and docs/ETHICS.md. The doctrine here is
passive and defensive only: preserve your own record early, and let
the record speak.

All conclusion fields are always None, by design and by test.
"""
from datetime import datetime

from .models import EvidenceItem, Kind
from .vault import Vault

# Retention windows are USER-SUPPLIED, PLATFORM-GENERAL ESTIMATES.
# They are unverified for any specific platform: actual retention
# varies by platform, product, jurisdiction, account status, and
# policy, and changes over time. Check the retention policy of the
# actual source before relying on any of these numbers. They are used
# here only to sort preservation urgency, never as statements of fact
# about a particular platform's behaviour.
RETENTION_WINDOWS = {
    "public_content_days": {
        "days": 30,
        "status": "unverified_general_estimate",
        "note": "Estimated window in which public content is typically retrievable. Varies by platform/policy — check per source.",
    },
    "platform_backup_days": {
        "days": 60,
        "status": "unverified_general_estimate",
        "note": "Estimated window in which a platform backup copy may still exist after public removal. Varies by platform/policy — check per source.",
    },
    "serious_allegation_years": {
        "years": (2, 7),
        "status": "unverified_general_estimate",
        "note": "Estimated range over which records relating to serious allegations may be retained. Varies by platform/policy — check per source.",
    },
    "note": (
        "All retention windows in this module are unverified, platform-general "
        "estimates. Actual retention varies by platform and policy and must be "
        "checked per source."
    ),
}

PUBLIC_CONTENT_DAYS = RETENTION_WINDOWS["public_content_days"]["days"]
PLATFORM_BACKUP_DAYS = RETENTION_WINDOWS["platform_backup_days"]["days"]

DELAYED_RECORD_DAYS = 30

DELAYED_RECORD_NOTE = (
    "Later records are more exposed to memory reconstruction; contemporaneous "
    "records are weighted as records, not as truth — applied symmetrically to "
    "all sources."
)

_MEMORY_MARKERS = ("memory", "recall", "remember", "recollect")


def _parse(ts: str) -> datetime:
    return datetime.fromisoformat(ts.replace("Z", "+00:00"))


def _days_between(start: str, end: str) -> float:
    return (_parse(end) - _parse(start)).total_seconds() / 86400.0


def preservation_priority(items: list[EvidenceItem], now: str) -> list[dict]:
    """Flag each item's platform-copy preservation urgency, relative to `now`.

    Applies to ALL items regardless of stance — a contradicting item is
    exactly as urgent to preserve as a supporting one (evidence symmetry).
    The flag describes the estimated age of a platform copy, nothing
    about the item's truth or its source's credibility.
    """
    out = []
    for it in items:
        elapsed = _days_between(it.timestamp, now)
        if elapsed <= PUBLIC_CONTENT_DAYS:
            flag = "preserve_now"
            note = "Within the estimated public-content window: preserve immediately, while a public copy is most likely to still exist."
        elif elapsed <= PLATFORM_BACKUP_DAYS:
            flag = "backup_window_only"
            note = "Past the estimated public window but within the estimated backup window: the public copy may be gone; a backup copy may still exist."
        else:
            flag = "platform_copy_at_risk_or_gone"
            note = "Past the estimated backup window: a platform copy is at risk or gone. A copy already preserved in the vault is unaffected by platform retention."
        out.append({
            "id": it.id,
            "source_id": it.source_id,
            "stance": it.stance.value,
            "timestamp": it.timestamp,
            "days_elapsed": round(elapsed, 2),
            "flag": flag,
            "note": note,
        })
    return out


def _is_recollection(it: EvidenceItem) -> bool:
    if it.kind in (Kind.INTERPRETATION, Kind.CLAIM):
        return True
    uncertainty = it.uncertainty.lower()
    return any(marker in uncertainty for marker in _MEMORY_MARKERS)


def recall_delay(items: list[EvidenceItem]) -> list[dict]:
    """Flag recollections first recorded long after the earliest record.

    Memory is reconstructive: a statement about past events is rebuilt
    at recall, through the recaller's state at that later time. The
    current data model has no separate event-time field, so this uses
    each item's own recording timestamp, measured against the earliest
    item in the set. Recollections (interpretations, claims, or items
    whose uncertainty mentions memory/recall) first recorded more than
    DELAYED_RECORD_DAYS after that earliest item are flagged
    "delayed_record". This is a note about exposure to reconstruction,
    applied symmetrically to all sources — never a credibility verdict.
    """
    if not items:
        return []
    earliest = min(it.timestamp for it in items)
    out = []
    for it in sorted(items, key=lambda x: x.timestamp):
        age_days = _days_between(earliest, it.timestamp)
        recollection = _is_recollection(it)
        if recollection and age_days > DELAYED_RECORD_DAYS:
            flag = "delayed_record"
            note = DELAYED_RECORD_NOTE
        elif recollection:
            flag = "contemporaneous_record"
            note = "Recollection recorded within the contemporaneous window of the earliest item in the set."
        else:
            flag = "not_a_recollection"
            note = "Not a recollection under the model's kinds (e.g. a verifiable fact record); recall-delay does not apply."
        out.append({
            "id": it.id,
            "source_id": it.source_id,
            "stance": it.stance.value,
            "kind": it.kind.value,
            "timestamp": it.timestamp,
            "days_after_earliest": round(age_days, 2),
            "is_recollection": recollection,
            "flag": flag,
            "note": note,
        })
    return out


def preservation_report(vault: Vault, now: str | None = None) -> dict:
    """Combined preservation report for a vault.

    `now` defaults to the latest item timestamp in the vault, so the
    report is deterministic for a given record set (tests, audits,
    re-runs). Pass an explicit ISO `now` to assess urgency as of a
    real current date. Conclusion fields are always None.
    """
    items = vault.items()
    if now is None:
        now = max((it.timestamp for it in items), default=None)
    return {
        "now": now,
        "retention_windows": RETENTION_WINDOWS,
        "preservation_priority": preservation_priority(items, now) if now else [],
        "recall_delay": recall_delay(items),
        "conclusion": None,
        "credibility_verdict": None,
        "note": (
            "Preservation flags describe record age and estimated platform "
            "retention only. They are applied symmetrically to all items "
            "regardless of stance, and they decide nothing about truth, "
            "credibility, guilt, or innocence."
        ),
    }
