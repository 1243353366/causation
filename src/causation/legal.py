from __future__ import annotations
"""Legal layer — data structures, not legal advice.

This module organises a preserved record in the shape legal analysis
cares about (chronology, agreement indicia, objective-basis documentation).
It draws NO legal conclusion, recommends NO filing, and assesses NO claim's
merit in law. ``legal_conclusion`` is always None, by design and by test.

The controlling distinction, from the Colorado cases summarised in
docs/LEGAL.md, is between parallel behaviour (shared views, similar posts)
and an agreement / meeting of the minds to defame. Only the second can
support a civil-conspiracy claim, and only a court can decide whether it
exists. This module reports which *kind* of evidence is present in the
record so a human reviewer does not mistake one for the other.
"""
from .models import EvidenceItem, Stance
from .coordination import detect_coordination
from .independence import effective_independent_sources
from .symmetry import symmetry_summary

# Explicit markers of agreement / knowledge indicia. Presence of a marker
# is an indicium for a human to review — it is keyword matching over text
# the record itself contains, and it is NOT proof of agreement, knowledge,
# intent, or anything else.
INDICIA_MARKERS = {
    "private_coordination": [
        "agreed to post", "planned together", "we planned", "group chat",
        "private channel", "backchannel", "dm thread", "direct message",
        "coordinated in private", "off-platform coordination",
    ],
    "knowledge_of_falsity": [
        "knew it was false", "known to be false", "admitted it was false",
        "despite knowing it was false", "fabricated the claim",
        "made it up", "invented the story",
    ],
    "fake_or_impersonation_account": [
        "fake account", "sockpuppet", "sock puppet", "impersonation account",
        "impersonated", "bot account", "created a fake account",
    ],
}

WARNINGS = [
    "Filing for an improper purpose (harassment/cost) is sanctionable — see docs/LEGAL.md on Rule 11.",
    "This checklist is not legal advice and does not assess merit in law.",
]


def who_moved_first(items: list[EvidenceItem]) -> dict:
    """Chronology of the preserved record, returned as data.

    The predicate record is simply the earliest timestamped item overall.
    That is a fact about the record, not a conclusion that the item caused
    anything, wronged anyone, or justified any later action.
    """
    if not items:
        return {"predicate_record": None, "earliest_by_source": {},
                "note": "Empty record: no chronology can be established from preserved items."}
    ordered = sorted(items, key=lambda x: x.timestamp)
    earliest_by_source: dict[str, dict] = {}
    for it in ordered:
        earliest_by_source.setdefault(it.source_id, {
            "id": it.id, "timestamp": it.timestamp, "stance": it.stance.value})
    first = ordered[0]
    return {
        "predicate_record": {"id": first.id, "source_id": first.source_id,
                             "timestamp": first.timestamp, "stance": first.stance.value},
        "earliest_by_source": earliest_by_source,
        "note": ("Earliest timestamped item in the preserved record. Data, not a "
                 "conclusion: it does not establish causation, fault, or justification."),
    }


def agreement_indicia(items: list[EvidenceItem]) -> list[dict]:
    """Items carrying an explicit agreement/knowledge indicium marker.

    Searches the item's own text, provenance and uncertainty fields for the
    explicit markers in INDICIA_MARKERS. A hit means 'a human should look at
    this item', nothing more: keyword presence is an indicium to review,
    not proof of agreement, knowledge of falsity, or use of a fake account.
    """
    hits = []
    for it in items:
        haystack = f"{it.text}\n{it.provenance}\n{it.uncertainty}".lower()
        for category, markers in INDICIA_MARKERS.items():
            for marker in markers:
                if marker in haystack:
                    hits.append({"item_id": it.id, "source_id": it.source_id,
                                 "category": category, "marker": marker,
                                 "note": "Keyword indicium to review — not proof."})
    return hits


def coordination_tier(items: list[EvidenceItem]) -> dict:
    """Classify what KIND of coordination evidence the record contains.

    Tier 0 — no items / no coordination evidence in the record.
    Tier 1 — parallel behaviour only: similar content or shared stance,
             with no detected coordination cluster and no agreement
             indicia. Per Rosenblum v. Budd, shared ideology / parallel
             behaviour alone does not show a meeting of the minds.
    Tier 2 — coordinated behaviour: a coordination cluster was detected
             (near-duplicate content + synchrony), but the record contains
             no explicit agreement/knowledge indicium. Behaviour, not
             agreement: per Coomer I, that gap is where conspiracy
             claims fail.
    Tier 3 — coordinated behaviour PLUS explicit agreement/knowledge
             indicia in the record (private-coordination references,
             knowledge-of-falsity references, or fake/impersonation
             account references). Tier 3 describes the evidence present;
             whether it amounts to an agreement in law is for a court.
    """
    if not items:
        return {"tier": 0, "tier_label": "no evidence in record", "clusters": [],
                "indicia": [], "rationale": "No preserved items."}
    clusters = detect_coordination(items)
    indicia = agreement_indicia(items)
    cluster_dicts = [{"source_ids": c.source_ids, "score": c.score} for c in clusters]
    if indicia:
        tier, label = 3, "coordination + agreement/knowledge indicia present"
        rationale = ("Explicit agreement/knowledge indicia found in the record "
                     "alongside behavioural evidence. Indicia are to review, not proof.")
    elif clusters:
        tier, label = 2, "coordinated behaviour only — no agreement indicia in record"
        rationale = ("Coordination cluster detected, but no explicit indicium of "
                     "agreement or knowledge. Parallel/coordinated behaviour is not, "
                     "without more, a meeting of the minds.")
    else:
        tier, label = 1, "parallel behaviour only"
        rationale = ("No coordination cluster and no agreement indicia: at most "
                     "shared views or independent similar posts.")
    return {"tier": tier, "tier_label": label, "clusters": cluster_dicts,
            "indicia": indicia, "rationale": rationale}


def objective_basis_checklist(items: list[EvidenceItem], symmetry: dict,
                              effective_sources: int, tier: int) -> dict:
    """Rule 11 objective-basis documentation checklist — data, not advice.

    Each boolean is derived mechanically from the preserved record and its
    symmetry summary. The checklist documents whether the record, as
    preserved, shows the things an objective-basis review would look for.
    It does NOT say a claim has merit, does NOT recommend filing anything,
    and does NOT assess any question of law.
    """
    supporting = [it for it in items if it.stance == Stance.SUPPORTING]
    checks = {
        "has_supporting_evidence": len(supporting) > 0,
        "supporting_evidence_with_provenance": any(it.provenance for it in supporting),
        "no_missing_provenance": bool(items) and all(it.provenance for it in items),
        "contradicting_evidence_preserved": symmetry.get("contradicting_preserved", 0) > 0,
        "uncertainty_disclosed": len(symmetry.get("uncertainty", [])) > 0,
        "missing_information_listed": len(symmetry.get("missing_information", [])) > 0,
        "independent_sources_at_least_one_after_dedupe": effective_sources >= 1,
        "coordination_tier_recorded": tier in (0, 1, 2, 3),
    }
    return {"checks": checks,
            "all_checks_documented": all(checks.values()),
            "coordination_tier": tier,
            "warnings": list(WARNINGS),
            "is_legal_advice": False,
            "assesses_merit_in_law": False,
            "filing_recommendation": None}


def legal_report(vault) -> dict:
    """Combine chronology, coordination tier and the objective-basis
    checklist for a vault. ``legal_conclusion`` is always None."""
    items = vault.items()
    tier_info = coordination_tier(items)
    symmetry = symmetry_summary(items)
    checklist = objective_basis_checklist(
        items, symmetry, effective_independent_sources(items), tier_info["tier"])
    return {
        "who_moved_first": who_moved_first(items),
        "coordination_tier": tier_info,
        "objective_basis_checklist": checklist,
        "warnings": list(WARNINGS),
        "legal_conclusion": None,
        "legal_conclusion_note": ("Causation organises evidence in legally relevant "
                                  "shapes. Legal conclusions belong to courts, and "
                                  "advice about any real case belongs to a lawyer."),
        "not_legal_advice": True,
    }
