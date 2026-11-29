from __future__ import annotations
import re
from .models import EvidenceItem

def tokens(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower()))

def jaccard(a: set, b: set) -> float:
    if not a and not b: return 1.0
    if not a or not b: return 0.0
    return len(a & b) / len(a | b)

def cluster_duplicates(items: list[EvidenceItem], threshold: float = 0.65) -> list[list[EvidenceItem]]:
    """Group near-duplicate items. Each cluster counts as ONE independent source."""
    clusters: list[list[EvidenceItem]] = []
    token_cache = {it.id: tokens(it.text) for it in items}
    for it in items:
        placed = False
        for c in clusters:
            if jaccard(token_cache[it.id], token_cache[c[0].id]) >= threshold:
                c.append(it); placed = True; break
        if not placed: clusters.append([it])
    return clusters

def effective_independent_sources(items: list[EvidenceItem]) -> int:
    return len(cluster_duplicates(items))
