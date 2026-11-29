# Legal layer

> ## ⚠️ NOT LEGAL ADVICE
> This document is general information about how Causation organises
> evidence. It is not legal advice, does not create an attorney–client
> relationship, and does not assess any real claim. For a real case,
> consult a qualified lawyer in the relevant jurisdiction.

## The synthesis

1. **Psychology** — unanimity and repetition make an allegation *feel*
   established (see `docs/RESEARCH.md`). Feelings are not evidence.
2. **Coordination evidence** — Causation's technical layer can show that
   apparently many voices are synchronised, near-duplicate, or clustered
   (`coordination.py`), and can collapse them to an effective independent
   source count (`independence.py`).
3. **The legal distinction that controls** — the step from "they behaved
   alike / coordinated" to "they are liable for civil conspiracy" turns
   on **agreement**: a meeting of the minds to achieve an unlawful object
   (such as defaming someone). Parallel behaviour, shared belief, and even
   coordinated publication do not, by themselves, supply that agreement.

`src/causation/legal.py` encodes exactly that distinction as evidence
tiers, so a report cannot silently upgrade behaviour into agreement:

| Tier | What the record shows |
|---|---|
| 0 | No items in the record |
| 1 | Parallel behaviour only — similar content / shared stance, no cluster, no agreement indicia |
| 2 | Coordinated behaviour — a coordination cluster, but no explicit agreement/knowledge indicium in the record |
| 3 | Coordination **plus** explicit agreement/knowledge indicia in the record (private-coordination references, knowledge-of-falsity references, fake/impersonation-account references) — indicia *to review*, never proof |

## Verified precedent (Colorado Court of Appeals)

These two summaries were verified against court/case sources before
being written here. Both arose under Colorado's anti-SLAPP statute, so
the question in each was whether the plaintiff had shown a *reasonable
probability / reasonable likelihood* of prevailing — not a final merits
judgment.

### Rosenblum v. Budd, 2023 COA 72, ¶¶ 51–57

A candidate alleged an orchestrated smear campaign and sued for
defamation, misappropriation, and civil conspiracy. The defamation and
misappropriation claims against Budd survived (the court noted actual
malice in connection with a false attribution), but the civil conspiracy
claim failed: the plaintiff did not establish a reasonable probability of
success on it, for lack of evidence of an agreement or coordinated effort
to defame. As the Colorado civil-conspiracy jury-instruction materials
summarise ¶¶ 52, 55:

> "A shared political ideology is insufficient to demonstrate the type of
> meeting of the minds necessary to support a civil conspiracy."

**For Causation:** Tier 1 (parallel behaviour / shared ideology) is not
Tier 3 (agreement indicia). The tool must keep them apart.

### Coomer v. Donald J. Trump for President, Inc., 2024 COA 35 (552 P.3d 562) ("Coomer I")

The plaintiff's defamation and intentional-infliction claims met the
reasonable-likelihood burden, including on actual malice. The civil
conspiracy claim nevertheless failed as to the appealing defendants
because, in the court's words as summarised in the opinion, the
plaintiff **"presented no evidence of an agreement to defame him."**
Defendants publishing similar (even false) claims was not, without
evidence of agreement, a conspiracy.

**For Causation:** Tier 2 (coordinated behaviour) is not Tier 3 either.
Coordination evidence answers "did they act in sync?"; a conspiracy
analysis additionally needs evidence bearing on "did they agree?" —
which is why Tier 3 requires explicit indicia *in the record*, and why
even Tier 3 is labelled an indicium to review, not proof.

## Rule 11 — general information

Under Federal Rule of Civil Procedure 11 (and state analogues), a filing
certifies, in general terms, that it is not presented for an improper
purpose (such as harassment, unnecessary delay, or needless increase in
litigation cost) and that its claims are warranted by existing law or a
non-frivolous argument, with factual contentions having (or likely to
have) evidentiary support. The assessment is generally one of **objective
reasonableness** at the time of filing. Filings made to bleed an opponent
financially, or known to be baseless, are the classic sanction risk —
regardless of who "started it." Discovery, likewise, must be relevant
and proportionate; discovery used to harass can be sanctioned separately.

This is a summary for orientation only. It is not advice about any
filing, and Causation never recommends one:
`objective_basis_checklist(...)` returns `filing_recommendation: None`,
always.

## How evidence symmetry functions as the objective-basis shield

Causation's contribution is documentary, not rhetorical:

- **Predicate chronology** — `who_moved_first(...)` returns the earliest
  timestamped item in the preserved record *as data*. Whether a later
  action was a justified response is a legal/human judgment the tool
  does not make.
- **Symmetry** — supporting *and* contradicting evidence are preserved
  with the same fidelity, and uncertainty and missing information are
  listed, not hidden. A record built that way is what an objective-basis
  review can actually inspect; a cherry-picked record is not.
- **Objective-basis checklist** — mechanically derived booleans (e.g.
  supporting evidence present and with provenance, contradicting evidence
  preserved, uncertainty disclosed, independent sources ≥ 1 after
  de-duplication, coordination tier recorded), plus standing warnings
  that filing for an improper purpose is sanctionable and that the
  checklist is not legal advice and does not assess merit in law.
- **No conclusion** — `legal_report(...)` always returns
  `legal_conclusion: None`. If the record shows no case, the honest
  output is a record showing that — not a filing.

## ⚠️ Unverified lead — NOT precedent

A passage circulating with this project's source material attributes to
a smear-campaign case the quotation that a **"synchronized operation to
assassinate character across the internet"** strongly implies knowledge
and intent supporting actual malice. **That quotation and its
attribution have NOT been verified against a court source, and must not
be cited as precedent or quoted as a court's words.** It is recorded
here only as a research lead: if it is ever to be used, find the actual
case, read the actual opinion, and verify the wording and context first.
Causation's rule for its own evidence applies to its own citations.

## Sources

- Rosenblum v. Budd, 2023 COA 72 (Colo. App.) — opinion and summaries via
  FindLaw / Studicata; conspiracy elements and the ¶¶ 52, 55 proposition
  as collected in the Colorado Judicial Branch civil-conspiracy jury
  instructions (Chapter 27).
- Coomer v. Donald J. Trump for President, Inc., 2024 COA 35, 552 P.3d 562
  (Colo. App.) — opinion via Justia / FindLaw.
- Fed. R. Civ. P. 11 — text of the rule (general summary above).
