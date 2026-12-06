# Screenshot intake

> ## ⚠️ NOT LEGAL ADVICE
> This document and the intake module are general information about
> how Causation organises a screenshot and an interview into a
> lawyer-ready brief. They are not legal advice, do not create an
> attorney–client relationship, and do not assess any real claim.
> For a real case, consult a qualified lawyer in the relevant
> jurisdiction — before deleting anything, contacting anyone, or
> posting anything.

## What it is

A user starts with a screenshot. The intake (`src/causation/intake.py`)
turns that starting point into a structured brief:

1. **Parse the screenshot record** — what was supplied, what is
   missing. The tool does **not** do OCR and does **not** verify a
   transcription. The text it works with is the text supplied with
   the record, and the original file is what must be preserved.
   A screenshot is a copy; the original is the evidence.
2. **Agentic interview, in a fixed order** — the tool asks, it does
   not just read:
   - `user_version` — what you think happened, in order.
   - `own_contribution` — what your own actions contributed,
     including anything you wish you had not done.
   - `other_side_version` — what the other side says happened,
     as best you understand it, even where you disagree.
   - `witnesses` — who saw it first-hand, separately from people
     who only heard about it afterwards.
   - `optics` — how it reads to a neutral third party with only
     this record.
   
   The second and third questions are the point. A record that only
   holds one side is advocacy, not evidence symmetry.
   `next_interview_question()` returns the next unanswered domain;
   `interview_completeness()` lists what is still missing — and a
   missing other-side version does not mean the other side has no
   version.
3. **Best-evidence check** — `best_evidence_check()` tiers the
   record (see below). A court decides admissibility; the tool only
   reports what kind of record is present.
4. **Self-harm flags** — `self_harm_flags()` scans the answers and
   the screenshot text for reported actions that may harm the user's
   own position: deleting or editing material, contacting witnesses
   about what to say, posting publicly, admissions in writing,
   threats, destroying or withholding evidence. A flag is a keyword
   hit to review with a lawyer — not proof that harm occurred.
5. **Built-in knowledge** — `KNOWLEDGE_BASE` holds civil and
   criminal general information in plain text in the module itself:
   best evidence (FRE 1002), authentication (FRE 901),
   completeness (FRE 106), hearsay (FRE 801–802), defamation
   elements, civil-conspiracy agreement, spoliation / preservation,
   obstruction and witness tampering, and harassment. `knowledge_lookup()`
   searches it by topic. Every entry carries `is_legal_advice: False`
   and records its own uncertainty. The knowledge is in the tool so
   it can be read, corrected, and tested — not fetched from a black
   box at run time.
6. **Lawyer-ready brief** — `build_intake_brief()` preserves both
   versions verbatim, lists missing information, reports the tier
   and flags, and attaches the relevant knowledge entries. It also
   converts the answers into vault items
   (`intake_items_from_answers()`), mapped symmetrically: user
   version supporting, own contribution and other-side version
   contradicting, witnesses neutral, optics an interpretation —
   every item marked self-reported and unverified.

## Best-evidence tiers

| Tier | What the record shows |
|---|---|
| 0 | No usable screenshot record (no text and no file hash) |
| 1 | Screenshot only — secondary evidence: no original, cropped, no metadata, or excerpt-only |
| 2 | Screenshot plus an available original, or full context supplied with a source |
| 3 | Original available, metadata present, not cropped, full context — best evidence satisfied *as far as this tool can assess* |

Tier 3 is not an admissibility ruling. Hearsay and completeness are
reported as separate flags to review, not findings: quoted or
reported speech may be hearsay if offered for its truth, and a
cropped excerpt may mislead without its context (FRE 106).

## What it never does

- No verdict. `verdict` is always `None`.
- No legal conclusion. `legal_conclusion` is always `None`.
- No advice. `advice` is always `None`.
- No filing recommendation. `filing_recommendation` is always `None`.
- No motive inference, no credibility score, no assessment of any
  person's conduct. A self-harm flag says "discuss this with a
  lawyer", not "you broke the law".
- No OCR claim. If the transcription is wrong, the brief is wrong
  in the same way — preserve the original file and check it.

## CLI

```bash
# intake.json: {"screenshot": {...}, "answers": {...}}
python -m causation intake --input intake.json --out report/
# also ingest the answers as vault items:
python -m causation intake --input intake.json --out report/ --vault vault.jsonl
```

Screenshot record fields (all optional except that the record must
be a dict): `filename`, `file_hash` / `sha256`,
`transcribed_text` (or `text`), `source_platform`, `source_url`,
`captured_at`, `is_cropped`, `has_metadata`,
`original_available`, `full_context`.

Example intake file: see `examples/intake_example.json`.

## Limits

- US federal rules are the default general-information frame;
  state law varies, and the knowledge base says so on every entry.
- The tool cannot authenticate a screenshot, verify a transcription,
  or know what was cropped out. It can only report the gaps.
- Witnesses named in an intake are unverified reports, not
  witnesses the tool has spoken to. Do not contact them on the
  strength of this brief — leave witness contact to a lawyer.
- If anything in the interview suggests an urgent safety issue,
  that is outside this tool: contact local emergency services or a
  lawyer immediately.
