"""Preservation layer tests — written from docs/MEMORY_AND_RETENTION.md:
retention flags are urgency estimates, recall-delay is symmetric and is
not a credibility verdict, and nothing here provokes anyone."""
from causation.models import EvidenceItem, Stance, Kind
from causation.vault import Vault
from causation.preservation import (RETENTION_WINDOWS, preservation_priority,
                                    recall_delay, preservation_report)
from causation.report import build_report


def make(id, source, ts, text="a recorded statement about earlier events",
         stance="supporting", kind="claim", uncertainty=""):
    return EvidenceItem(id=id, source_id=source, timestamp=ts, text=text,
                        stance=Stance(stance), kind=Kind(kind),
                        provenance="archive", uncertainty=uncertainty)


def vault_of(items):
    v = Vault()
    for it in items:
        v.add(it)
    return v


NOW = "2026-03-01T00:00:00+00:00"


def test_retention_windows_are_labelled_unverified_estimates():
    assert RETENTION_WINDOWS["public_content_days"]["days"] == 30
    assert RETENTION_WINDOWS["platform_backup_days"]["days"] == 60
    assert RETENTION_WINDOWS["serious_allegation_years"]["years"] == (2, 7)
    for key in ("public_content_days", "platform_backup_days", "serious_allegation_years"):
        assert RETENTION_WINDOWS[key]["status"] == "unverified_general_estimate"
    assert "must be checked per source" in RETENTION_WINDOWS["note"]


def test_empty_vault_report():
    r = preservation_report(Vault(), now=NOW)
    assert r["preservation_priority"] == []
    assert r["recall_delay"] == []
    assert r["conclusion"] is None and r["credibility_verdict"] is None
    assert recall_delay([]) == []
    assert preservation_priority([], NOW) == []


def test_item_inside_public_window_is_preserve_now():
    items = [make("a", "s1", "2026-02-20T00:00:00+00:00")]  # 9 days before NOW
    [row] = preservation_priority(items, NOW)
    assert row["flag"] == "preserve_now"
    assert row["days_elapsed"] == 9.0


def test_item_in_backup_window_only():
    items = [make("a", "s1", "2026-01-15T00:00:00+00:00")]  # 45 days before NOW
    [row] = preservation_priority(items, NOW)
    assert row["flag"] == "backup_window_only"


def test_item_past_backup_window_at_risk_or_gone():
    items = [make("a", "s1", "2025-06-01T00:00:00+00:00")]  # ~273 days before NOW
    [row] = preservation_priority(items, NOW)
    assert row["flag"] == "platform_copy_at_risk_or_gone"


def test_preservation_priority_is_symmetric_for_contradicting_items():
    items = [
        make("sup", "s1", "2025-06-01T00:00:00+00:00", stance="supporting"),
        make("con", "s2", "2025-06-01T00:00:00+00:00", stance="contradicting"),
    ]
    rows = {r["id"]: r for r in preservation_priority(items, NOW)}
    assert rows["sup"]["flag"] == rows["con"]["flag"] == "platform_copy_at_risk_or_gone"
    assert rows["con"]["stance"] == "contradicting"


def test_recall_delay_flags_late_recollection_not_contemporaneous():
    items = [
        make("early", "s1", "2026-01-01T00:00:00+00:00"),
        make("late", "s2", "2026-03-01T00:00:00+00:00"),  # 59 days later
    ]
    rows = {r["id"]: r for r in recall_delay(items)}
    assert rows["early"]["flag"] == "contemporaneous_record"
    assert rows["late"]["flag"] == "delayed_record"
    assert rows["late"]["days_after_earliest"] == 59.0
    assert "memory reconstruction" in rows["late"]["note"]
    assert "symmetrically" in rows["late"]["note"]


def test_recall_delay_applies_symmetrically_to_contradicting_items():
    items = [
        make("early", "s1", "2026-01-01T00:00:00+00:00"),
        make("late_con", "s2", "2026-03-01T00:00:00+00:00", stance="contradicting"),
    ]
    rows = {r["id"]: r for r in recall_delay(items)}
    assert rows["late_con"]["flag"] == "delayed_record"


def test_fact_record_is_not_a_recollection_but_memory_uncertainty_is():
    items = [
        make("ledger", "s1", "2026-01-01T00:00:00+00:00", kind="fact"),
        make("fuzzy", "s2", "2026-03-01T00:00:00+00:00", kind="fact",
             uncertainty="Witness is unsure of their memory of the date"),
    ]
    rows = {r["id"]: r for r in recall_delay(items)}
    assert rows["ledger"]["is_recollection"] is False
    assert rows["ledger"]["flag"] == "not_a_recollection"
    assert rows["fuzzy"]["is_recollection"] is True
    assert rows["fuzzy"]["flag"] == "delayed_record"


def test_preservation_report_defaults_now_to_latest_item():
    items = [
        make("a", "s1", "2026-01-01T00:00:00+00:00"),
        make("b", "s2", "2026-01-11T00:00:00+00:00"),
    ]
    r = preservation_report(vault_of(items))
    assert r["now"] == "2026-01-11T00:00:00+00:00"
    assert r["conclusion"] is None and r["credibility_verdict"] is None
    flags = {row["id"]: row["flag"] for row in r["preservation_priority"]}
    assert flags == {"a": "preserve_now", "b": "preserve_now"}


def test_build_report_includes_preservation_key():
    r = build_report(vault_of([make("a", "s1", "2026-01-01T00:00:00+00:00")]))
    assert "preservation" in r
    assert r["preservation"]["conclusion"] is None
    assert r["verdict"] is None
