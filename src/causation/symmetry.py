from __future__ import annotations
from collections import Counter
from .models import EvidenceItem, Stance

def symmetry_summary(items: list[EvidenceItem]) -> dict:
    stances = Counter(it.stance.value for it in items)
    kinds = Counter(it.kind.value for it in items)
    missing, uncertain = [], []
    for it in items:
        if not it.provenance: missing.append(f"{it.id}: no provenance recorded")
        if it.uncertainty: uncertain.append(f"{it.id}: {it.uncertainty}")
    if stances.get("contradicting",0)==0:
        missing.append("No contradicting evidence in the set — is that absence real, or was it not collected? Record which.")
    return {"stances": dict(stances), "kinds": dict(kinds),
            "contradicting_preserved": stances.get("contradicting",0),
            "missing_information": missing, "uncertainty": uncertain}
