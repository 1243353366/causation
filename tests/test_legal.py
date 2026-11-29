"""Legal layer tests — written from the legal distinctions in docs/LEGAL.md,
not from the implementation: parallel behaviour is not agreement, a
checklist is not advice, and no legal conclusion is ever produced."""
from causation.models import EvidenceItem, Stance, Kind
from causation.vault import Vault
from causation.legal import (who_moved_first, agreement_indicia, coordination_tier,
                             objective_basis_checklist, legal_report)
from causation.symmetry import symmetry_summary
from causation.independence import effective_independent_sources
from causation.report import build_report


def make(id, source, ts, text, stance="supporting", provenance="archive", uncertainty=""):
    return EvidenceItem(id=id, source_id=source, timestamp=ts, text=text,
                        stance=Stance(stance), kind=Kind.CLAIM,
                        provenance=provenance, uncertainty=uncertainty)


def vault_of(items):
    v = Vault()
    for it in items:
        v.add(it)
    return v


def parallel_posts():
    # Similar views, different wording, spread over days: parallel, not synced.
    return [
        make("p1", "alice", "2026-01-01T09:00:00+00:00", "I think the mayor is corrupt and should resign now"),
        make("p2", "bob", "2026-01-03T09:00:00+00:00", "The mayor seems dishonest to me, voters deserve better leadership"),
        make("p3", "carol", "2026-01-05T09:00:00+00:00", "Personally I distrust the mayor after that budget vote last week"),
    ]


def coordinated_posts(extra_text=""):
    items = [make("c0", "core", "2026-01-01T09:00:00+00:00",
                  "The mayor stole the funds on Tuesday and lied " + extra_text)]
    for i in range(4):
        items.append(make(f"c{i+1}", f"amp{i+1}", f"2026-01-01T09:0{i+1}:00+00:00",
                          "The mayor stole the funds on Tuesday and lied " + extra_text))
    return items


# --- who_moved_first / chronology -------------------------------------------

def test_who_moved_first_returns_earliest_as_data():
    items = parallel_posts()
    result = who_moved_first(items)
    assert result["predicate_record"]["id"] == "p1"
    assert result["predicate_record"]["source_id"] == "alice"
    assert set(result["earliest_by_source"]) == {"alice", "bob", "carol"}
    assert "not a conclusion" in result["note"] or "Data, not a" in result["note"]


def test_who_moved_first_empty_vault():
    result = who_moved_first([])
    assert result["predicate_record"] is None
    assert result["earliest_by_source"] == {}


# --- tiers -------------------------------------------------------------------

def test_tier_stays_1_with_only_parallel_posts():
    info = coordination_tier(parallel_posts())
    assert info["tier"] == 1
    assert info["clusters"] == []
    assert info["indicia"] == []


def test_tier_2_coordinated_behaviour_without_indicia():
    info = coordination_tier(coordinated_posts())
    assert info["tier"] == 2
    assert len(info["clusters"]) == 1
    assert info["indicia"] == []


def test_tier_3_requires_explicit_indicium():
    # Same coordinated cluster, no indicium -> not tier 3.
    assert coordination_tier(coordinated_posts())["tier"] == 2
    # Add an explicit private-coordination indicium to one item -> tier 3.
    items = coordinated_posts()
    items[0].provenance = "leaked group chat export"
    info = coordination_tier(items)
    assert info["tier"] == 3
    assert info["indicia"]


def test_agreement_indicia_categories_and_not_proof():
    items = [
        make("k1", "s1", "2026-01-01T09:00:00+00:00", "He admitted it was false in the thread"),
        make("k2", "s2", "2026-01-02T09:00:00+00:00", "That was a fake account run by his friend"),
        make("k3", "s3", "2026-01-03T09:00:00+00:00", "An ordinary post with nothing special in it"),
    ]
    hits = agreement_indicia(items)
    cats = {h["category"] for h in hits}
    assert "knowledge_of_falsity" in cats
    assert "fake_or_impersonation_account" in cats
    assert all(h["item_id"] != "k3" for h in hits)
    assert all("not proof" in h["note"] for h in hits)


def test_agreement_indicia_empty():
    assert agreement_indicia([]) == []


def test_coordination_tier_empty_is_tier_0():
    info = coordination_tier([])
    assert info["tier"] == 0


# --- objective-basis checklist ------------------------------------------------

def test_objective_basis_checklist_flags_missing_provenance():
    items = [make("m1", "s1", "2026-01-01T09:00:00+00:00", "a claim", provenance="")]
    symmetry = symmetry_summary(items)
    result = objective_basis_checklist(items, symmetry, effective_independent_sources(items), 1)
    checks = result["checks"]
    assert checks["supporting_evidence_with_provenance"] is False
    assert checks["no_missing_provenance"] is False
    assert checks["contradicting_evidence_preserved"] is False
    assert result["all_checks_documented"] is False
    assert result["filing_recommendation"] is None
    assert result["is_legal_advice"] is False
    assert result["assesses_merit_in_law"] is False
    assert any("improper purpose" in w for w in result["warnings"])
    assert any("not legal advice" in w for w in result["warnings"])


def test_objective_basis_checklist_complete_record():
    items = coordinated_posts()
    items[0].uncertainty = "No bank record attached"
    items.append(make("x1", "officer", "2026-01-03T09:00:00+00:00",
                      "Bank letter contradicts the claim", stance="contradicting"))
    symmetry = symmetry_summary(items)
    result = objective_basis_checklist(items, symmetry, effective_independent_sources(items), 2)
    checks = result["checks"]
    assert checks["supporting_evidence_with_provenance"] is True
    assert checks["contradicting_evidence_preserved"] is True
    assert checks["uncertainty_disclosed"] is True
    assert checks["independent_sources_at_least_one_after_dedupe"] is True


# --- legal_report ---------------------------------------------------------------

def test_legal_report_no_conclusion_ever():
    report = legal_report(vault_of(coordinated_posts()))
    assert report["legal_conclusion"] is None
    assert report["not_legal_advice"] is True
    assert report["coordination_tier"]["tier"] == 2
    assert report["who_moved_first"]["predicate_record"]["source_id"] == "core"


def test_legal_report_empty_vault():
    report = legal_report(Vault())
    assert report["legal_conclusion"] is None
    assert report["coordination_tier"]["tier"] == 0
    assert report["objective_basis_checklist"]["checks"]["has_supporting_evidence"] is False


def test_build_report_includes_legal_key_and_keeps_existing_keys():
    r = build_report(vault_of(parallel_posts()))
    assert r["legal"]["legal_conclusion"] is None
    assert "coordination_tier" in r["legal"]
    # Existing keys unchanged in meaning:
    assert r["verdict"] is None
    assert r["total_items"] == 3
    assert r["raw_endorsements"] == 3
    assert "symmetry" in r and "chronology" in r and "coordination_clusters" in r
