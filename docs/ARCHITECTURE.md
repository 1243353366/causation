# Architecture

Modules (stdlib only, v0.1):
- `models.py` — EvidenceItem: id, source, timestamp, text, stance, kind (fact / interpretation / claim), provenance, uncertainty.
- `vault.py` — Append-only SHA-256 hash chain. `verify()` detects any later edit.
- `independence.py` — Token Jaccard near-duplicate clustering; effective independent source count.
- `coordination.py` — Source-similarity network (content + synchrony), edge pruning, dense components, explainable score: 0.7*content + 0.3*synchrony.
- `symmetry.py` — Stance/kind counts, contradicting-evidence check, missing-information and uncertainty lists.
- `report.py` / `cli.py` — Auditable JSON + Markdown report, always with `verdict: null`. `intake` CLI command builds the lawyer-ready brief.
- `intake.py` — Screenshot parse (no OCR), agentic interview (user version / own contribution / other side / witnesses / optics), best-evidence tiers 0–3, self-harm flags, built-in civil/criminal knowledge base. No verdict, no advice, `legal_conclusion` always None.
- `supply.py` — Supply-chain audit: forbidden-pattern scan (network / process / dynamic code / secrets / unsafe deserialization / native code), stdlib-only check, binary-file check, capped allowlist for the two justified dev-time exceptions. `causation audit` CLI command; also run by the independent checker. See [docs/SUPPLY_CHAIN.md](../docs/SUPPLY_CHAIN.md).

Design invariants (enforced by tests):
1. Tampering with a vault record breaks verification.
2. Effective independent sources <= raw endorsements.
3. Contradicting items are never dropped in reporting.
4. No code path emits a verdict.
