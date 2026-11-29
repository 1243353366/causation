from __future__ import annotations
from dataclasses import dataclass
from datetime import datetime
from itertools import combinations
from .models import EvidenceItem
from .independence import tokens, jaccard

@dataclass
class Cluster:
    source_ids: list[str]
    score: float
    signals: dict

def _minutes(a: str, b: str) -> float:
    try:
        fa = datetime.fromisoformat(a.replace("Z","+00:00")); fb = datetime.fromisoformat(b.replace("Z","+00:00"))
        return abs((fa-fb).total_seconds())/60
    except Exception: return 1e9

def detect_coordination(items: list[EvidenceItem], content_threshold: float = 0.65,
                        sync_window_minutes: float = 60, min_cluster: int = 3) -> list[Cluster]:
    """Similarity network + graph pruning.
    Edge = high content similarity AND posting within the sync window.
    Dense connected components >= min_cluster are reported with explainable signals."""
    by_source: dict[str, list[EvidenceItem]] = {}
    for it in items: by_source.setdefault(it.source_id, []).append(it)
    sources = sorted(by_source)
    edges: dict[str, set[str]] = {s:set() for s in sources}
    pair_signals = {}
    for a, b in combinations(sources, 2):
        best_sim, best_sync = 0.0, 1e9
        for ia in by_source[a]:
            for ib in by_source[b]:
                best_sim = max(best_sim, jaccard(tokens(ia.text), tokens(ib.text)))
                best_sync = min(best_sync, _minutes(ia.timestamp, ib.timestamp))
        if best_sim >= content_threshold and best_sync <= sync_window_minutes:
            edges[a].add(b); edges[b].add(a); pair_signals[(a,b)] = (best_sim, best_sync)
    # connected components over pruned edges
    seen, clusters = set(), []
    for s in sources:
        if s in seen or not edges[s]: continue
        stack, comp = [s], []
        while stack:
            n = stack.pop()
            if n in seen: continue
            seen.add(n); comp.append(n); stack.extend(edges[n]-seen)
        if len(comp) >= min_cluster:
            sims = [v[0] for k,v in pair_signals.items() if k[0] in comp and k[1] in comp]
            syncs = [v[1] for k,v in pair_signals.items() if k[0] in comp and k[1] in comp]
            avg_sim = sum(sims)/len(sims) if sims else 0.0
            avg_sync = sum(syncs)/len(syncs) if syncs else sync_window_minutes
            score = round(0.7*avg_sim + 0.3*(1 - min(avg_sync/sync_window_minutes,1.0)), 3)
            clusters.append(Cluster(sorted(comp), score, {
                "avg_content_similarity": round(avg_sim,3),
                "avg_post_gap_minutes": round(avg_sync,1),
                "signal": "near-duplicate content + synchronized posting",
                "note": "A pattern in data, not proof of intent or motive."}))
    return clusters
