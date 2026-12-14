# Causation

**An evidence-symmetry forensic platform that distinguishes independent corroboration from manufactured consensus.**

> You don't need to defeat somebody's narrative. You build a system that doesn't need to believe anybody's narrative in the first place.

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Tests](https://github.com/1243353366/causation/actions/workflows/tests.yml/badge.svg)](.github/workflows/tests.yml)

## In plain terms

Imagine someone gets accused of something, and suddenly ten accounts online are all saying the same thing. It *looks* true — everyone seems to agree.

But what if nine of those ten are just copies of the first one? Then it's not ten witnesses. It's one voice, echoed ten times.

**Causation is a sealed notebook for exactly that situation.**

- It writes down *everything* — the evidence for the accusation **and** the evidence against it. Nothing gets quietly deleted.
- Every page is sealed with a digital fingerprint. If anyone edits a page later, the seal breaks and everyone can see it was tampered with.
- It counts how many voices are *actually independent*, instead of just counting heads.
- It spots groups posting the same words at the same time, in lockstep — the tell-tale sign of a coordinated campaign rather than a genuine crowd.
- It saves things *now*, before platforms delete old posts and backups, while memories are still fresh — because months later, people remember conflicts very differently from how they happened.
- It writes down what we **don't** know, too.

And it never — ever — says who is guilty or innocent. That's not its job.

Its job is to keep the receipts straight, so that when a human has to judge — you, a lawyer, a journalist, a court — they're judging from a clean, complete record, not from whoever shouted loudest or whoever's memory sounds most confident.

> Ten people repeating one claim is still one claim. Causation is how you prove the difference.

---

## The problem

An allegation gains *social* credibility through repetition, apparent consensus, and the number of people endorsing it. That does not make it *evidentially* stronger.

Social psychology has known this for decades:

- **Asch conformity (1951):** Faced with a unanimous but wrong group, participants conformed 36.8% of the time. Add **one** dissenter — even a wrong one — and conformity falls ~75%. Unanimity, not numbers, does the work.
- **Consensus / false-consensus bias:** Minorities overestimate the support they have; majorities underestimate their dominance. A loud cluster can *feel* like a majority.
- **Repetition:** The same claim copied by 9 accounts is still 1 claim.

Meanwhile, a coordinated cluster is a *vulnerability*, not a strength — if you can prove the coordination. Computer science calls this **Coordinated Inauthentic Behavior (CIB)** detection: synchronized posting, near-duplicate content, and dense similarity networks distinguish manufactured consensus from genuine shared interest.

Causation combines both for the first time as a single forensic system:

| Layer | Question it answers |
|---|---|
| **Psychology** | Is apparent unanimity doing the persuading, instead of evidence? |
| **Technical** | Are these sources independent, or a coordinated network? |
| **Legal / forensic** | Is there a preserved, auditable record — for *and* against — with provenance, chronology, and uncertainty intact? |

## The foundational principle: Evidence Symmetry

Causation is **not** an advocacy tool and it **never decides guilt or innocence**. It must:

1. Preserve evidence **supporting** an allegation.
2. Preserve evidence **contradicting** it.
3. Identify **independent vs. duplicated** sources.
4. Distinguish **facts from interpretations**.
5. Record **uncertainty and missing information**.
6. Produce an **auditable** record anyone can re-verify.

That symmetry is also the answer to the ethics worry about "psychologizing": Causation does not infer motives. It does not say *"you just want power."* It shows, with hashes and timestamps, whether 10 voices are 10 independent witnesses — or 1 source repeated 10 times. Exposure by evidence, not by mind-reading. See [docs/ETHICS.md](docs/ETHICS.md).

## What it does

- **Hash-chained Evidence Vault** — Every item is SHA-256 hashed and chained to the previous item (like a ledger). Tamper with one record and the chain breaks on verification.
- **Source Independence Scoring** — Near-duplicate text (Jaccard / token overlap), shared provenance, and temporal synchrony collapse duplicated sources into clusters. Report shows *effective independent sources*, not raw headcount.
- **Coordination Detection** — Builds a user-similarity network (content similarity + posting synchrony), prunes weak edges, and finds dense coordinated clusters. Reports a coordination score per cluster, with the signals that produced it — no black box.
- **Unanimity Breaker** — Explicitly surfaces dissent, contradicting items, and minority reports. In Asch terms: the system is engineered to *be* the one dissenter that restores independent judgment.
- **Symmetry Report** — A single auditable JSON + Markdown report: supporting / contradicting / neutral counts, independent-source count, coordination clusters, chronology, missing-information list, and uncertainty notes.

## Legal layer

Coordination is not conspiracy. `src/causation/legal.py` organises the record in legally relevant shapes — who-moved-first chronology (as data, not a conclusion), evidence tiers separating **parallel behaviour** (Tier 1) and **coordinated behaviour** (Tier 2) from **coordination plus explicit agreement/knowledge indicia** (Tier 3), and a Rule 11 objective-basis documentation checklist derived from the symmetry report. That distinction is where the verified Colorado cases land: *Rosenblum v. Budd*, 2023 COA 72 ("a shared political ideology is insufficient to demonstrate… a meeting of the minds") and *Coomer v. Donald J. Trump for President, Inc.*, 2024 COA 35 (conspiracy claim failed for "no evidence of an agreement to defame"). It is **not legal advice**, recommends **no filing**, and `legal_conclusion` is always `None`. Full write-up, including an unverified quotation flagged as a research lead rather than precedent: [docs/LEGAL.md](docs/LEGAL.md).

## Screenshot intake

Start with a screenshot, not a conclusion. `src/causation/intake.py` parses the screenshot record (no OCR, no authenticity claim — the text is the transcription supplied, the original file is what must be preserved), then runs an agentic interview in a fixed order: your version, **your own contribution**, the other side's version, witnesses (first-hand vs heard-about-it), and optics (how it reads to a neutral stranger). It checks the record against best-evidence principles (tiers 0–3, Fed. R. Evid. 1002 / 901 / 106, hearsay and completeness flags to review), flags reported actions that may harm your own position (deleting or editing, contacting witnesses, posting publicly, admissions in writing, threats), and attaches the built-in civil + criminal general-knowledge base — in the module, in plain text, so it can be read and tested. Output is a lawyer-ready brief. It is **not legal advice**, issues **no verdict**, and does not replace a lawyer. Full write-up: [docs/INTAKE.md](docs/INTAKE.md).

## Preservation

Platforms delete things, and memory is reconstructive — so Causation preserves immediately. `src/causation/preservation.py` flags each item's preservation urgency against **unverified, platform-general** retention estimates (~30 days public, ~60 days backup, ~2–7 years for serious allegations; actual retention varies by platform/policy and must be checked per source), and flags recollections first recorded >30 days after the earliest item as `delayed_record` — a note about exposure to memory reconstruction, applied symmetrically to all sources, never a credibility verdict. This layer is **defensive only**: it contains nothing that provokes or engineers anyone's reaction, and deliberately provoking a person to distort their memory is manipulation this project explicitly rejects. See [docs/MEMORY_AND_RETENTION.md](docs/MEMORY_AND_RETENTION.md).

## Grievance-stalking research

Background research on the resentful/grievance stalking pattern (Mullen et al.'s typology), rumination and memory, self-worth and reward, cyberbullying, and self-regulation — with source quality labelled, unverified hypotheses marked as unverified, competing ordinary explanations first, the author's borrowed-strength/"dragonborn" recognition framework recorded as analogy, not diagnosis, and a sourced strategy-literature section (Maoist insurgency, attrition, coalition splitting/wedge strategies, social engineering, Sherman's March, Sun Tzu, Machiavelli, Greene's *48 Laws*/*Art of Seduction* treated as popular claims not findings) covering attacker mechanism analytically, observable signatures, lawful defence, and letter-vs-purpose "seams" (creative compliance/regulatory arbitrage). Its only use here is recognition and separation: no provocation, inducement, or engineering of consequences, no motive inference as fact, no verdict on any person. Full write-up: [docs/GRIEVANCE_STALKING.md](docs/GRIEVANCE_STALKING.md).

## Quick start

Runtime: no dependencies — Python 3.10+ standard library only. Tests need
pytest, which is **not** stdlib: install the dev extra first, or `make check`
and the independent checker will report the suite as *not executed* rather
than failing.

```bash
git clone https://github.com/1243353366/causation.git
cd causation
pip install -e ".[dev]"

# Run the demo: 1 core accuser + 9 near-identical coordinated posts
# vs. 3 genuinely independent witnesses + 1 contradicting record
python -m causation demo --input examples/demo_case.json --out report/

cat report/report.md
python -m pytest -q
```

Expected demo headline (numbers will match the bundled fixture):

```
Raw endorsements:        13
Effective independent:    5   <- after de-duplication / clustering
Coordinated clusters:     1   (10 accounts: 1 core + 9 amplifiers, score 0.978)
Contradicting evidence:   PRESERVED (1 item) — never suppressed
Verdict issued:           NONE — Causation preserves, it does not convict
```

## CLI

```bash
causation ingest   --input case.json --vault vault.jsonl
causation verify   --vault vault.jsonl
causation analyze  --vault vault.jsonl --out report/
causation demo     --input examples/demo_case.json --out report/
causation intake   --input examples/intake_example.json --out report/
causation audit    --root .
```

Input format: see [examples/demo_case.json](examples/demo_case.json) and [docs/DATA_MODEL.md](docs/DATA_MODEL.md).

## Supply-chain security

A public repo can be Trojanized — a malicious PR, a compromised
dependency, a fake fork. This repo makes tampering detectable, not
impossible. The audit checks that the shipped runtime imports only
a named allowlist of stdlib modules, declares no runtime
dependencies, and pins its two dependencies (pytest, setuptools)
exactly; it also scans dev-time code and shell files, and checks
that every file is readable text. `causation audit --root .` runs
the audit and exits non-zero when it is not clean. These checks
catch literal and plain-import Trojans; they cannot catch every
obfuscated one, and they cannot defeat a compromised maintainer
account or a fake fork — see the limits in
[docs/SUPPLY_CHAIN.md](docs/SUPPLY_CHAIN.md). The only canonical
source is https://github.com/1243353366/causation — it is not
published on PyPI or anywhere else.

## Architecture

```
                ┌─────────────────────┐
  raw records → │  Evidence Vault     │  hash-chained, append-only
                │  (vault.py)         │  provenance + chronology
                └──────────┬──────────┘
                           │
          ┌────────────────┼────────────────┐
          ▼                ▼                ▼
  ┌───────────────┐ ┌─────────────┐ ┌────────────────┐
  │ Independence  │ │ Coordination│ │ Symmetry       │
  │ (independence)│ │ (coordination)│ │ (symmetry.py) │
  │ dedupe, cluster│ │ similarity  │ │ for / against / │
  │ effective N   │ │ graph, sync │ │ uncertain / missing│
  └───────────────┘ └─────────────┘ └────────────────┘
                           │
                           ▼
                ┌─────────────────────┐
                │  Auditable Report   │  JSON + Markdown
                │  (report.py)        │  NO verdict
                └─────────────────────┘
```

Full design: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) · Research background: [docs/RESEARCH.md](docs/RESEARCH.md)
Scope discipline and test-quality criteria: [docs/SCOPE_AND_TEST_QUALITY.md](docs/SCOPE_AND_TEST_QUALITY.md).

## Roadmap

- [x] v0.1 — Vault, independence, coordination, symmetry report, CLI, demo
- [x] v0.1 — Screenshot intake: parse, agentic interview, best-evidence tiers, self-harm flags, built-in civil/criminal knowledge, lawyer-ready brief (no advice, no verdict)
- [x] v0.1 — Supply-chain audit: stdlib-only runtime, no network/process/dynamic-code/secrets in `src/`, no binary files, pinned CI actions, `causation audit` CLI (see [docs/SUPPLY_CHAIN.md](docs/SUPPLY_CHAIN.md))
- [ ] v0.2 — Ingestors: X / Reddit / RSS / email (mbox) / web-archive snapshots
- [ ] v0.2 — Causal coordination model (ACCD-style): separate shared interest from directed coordination using temporal precedence
- [ ] v0.3 — Signed timestamps (RFC 3161), WORM export, court-export bundle (PDF + hash manifest)
- [ ] v0.3 — Graph visualisation of clusters
- [ ] v0.4 — Multi-case comparison, legal-hold workflow, chain-of-custody roles
- [ ] Never — Automated guilt/innocence verdicts. By design.

## Ethics — read this before using it on people

Causation is built to *avoid* psychologizing. It must not be used to label people coordinated without showing the signals, to suppress contradicting evidence, or to present a coordination score as proof of intent or conspiracy. A cluster is a pattern in data, not a motive in a mind. Legal conclusions (defamation, civil conspiracy) belong to courts, not this software. See [docs/ETHICS.md](docs/ETHICS.md).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md). The non-negotiable rule for PRs: **any feature that breaks evidence symmetry will not be merged.**

## License

MIT — see [LICENSE](LICENSE).

---

Part of a connected body of work on evidence, amplification, and extraction:
[Cage the Amplification](https://github.com/1243353366/cage-the-amplification) ·
[Causation](https://github.com/1243353366/causation) ·
[cognitive-stylometry-lab](https://github.com/1243353366/cognitive-stylometry-lab) ·
[Lacuna](https://github.com/1243353366/lacuna-forensics) ·
[one-pixel-tollbooth](https://github.com/1243353366/one-pixel-tollbooth) ·
[aadi-forge](https://github.com/1243353366/aadi-forge)
