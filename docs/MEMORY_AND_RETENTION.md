# Memory and retention: why Causation preserves immediately

> This document is general information about memory and data retention,
> and about this project's design. It is not legal advice, and it is not
> a strategy for acting against any person. The ethics section at the
> end is not decoration — it states what this layer is *for* and what
> it will never be used for.

## 1. Memory is reconstructive

Established psychology treats autobiographical memory as
**reconstructive, not reproductive**. Remembering is not playing back a
recording: a recollection is rebuilt at the moment of recall, from
stored fragments, current knowledge, and the recaller's emotional and
contextual state at that later time. Under **memory reconsolidation**,
a retrieved memory can be reshaped by the state in which it is
retrieved before it is stored again. Emotion at recall is part of that
reshaping filter: how someone feels when they remember an event can
colour the sequence, emphasis, and detail of what they take themselves
to remember.

Two design consequences follow, and both are applied **symmetrically —
to every source, including one's own side**:

- A **contemporaneous record** (made at or near the time) and a
  **delayed recollection** (first recorded long afterwards) are
  different kinds of evidence. The delayed one is more exposed to
  reconstruction. That is a statement about the record's age, not about
  the person's honesty or credibility, and Causation issues no
  credibility verdict.
- Your own recollections decay and reconstruct too. That is an argument
  for writing things down early and neutrally — not for trusting your
  later memory over someone else's.

`src/causation/preservation.py` implements this as `recall_delay`:
recollections (interpretations, claims, or items whose recorded
uncertainty mentions memory/recall) first recorded more than 30 days
after the earliest item in a set are flagged `delayed_record`, with the
standing note that later records are more exposed to memory
reconstruction and that contemporaneous records are weighted *as
records, not as truth*.

## 2. Platforms delete things — retention windows

Records that live only on a platform are subject to that platform's
retention schedule, which the record-keeper does not control. Content
can be removed publicly while a backup copy persists for a time; later,
the backup ages out too. Once both are gone, what remains — for
everyone — is whatever was independently preserved, plus recollection.

The windows used in this project are **user-supplied, platform-general
estimates, and are unverified for any specific platform**:

| Window | Estimate | Status |
|---|---|---|
| Public content | ~30 days | Unverified / general |
| Platform backup | ~60 days | Unverified / general |
| Records re serious allegations | ~2–7 years | Unverified / general |

**Actual retention varies by platform, product, jurisdiction, account
status, and policy, and changes over time. Check the retention policy
of the actual source before relying on any number here.**

`preservation_priority` uses those estimates only to sort urgency:
`preserve_now` (within the estimated public window),
`backup_window_only` (past public, within backup), and
`platform_copy_at_risk_or_gone` (past backup). The flags apply to every
item regardless of stance — a contradicting item is exactly as urgent
to preserve as a supporting one.

## 3. Why hash-chaining, and why now

The legitimate response to §§1–2 is boring and immediate: **preserve
early, preserve everything, and make the preserved copy tamper-evident.**
That is the Evidence Vault: each item is SHA-256 hashed and chained to
the previous one at ingestion, so the record you hold in a year is
provably the record you took today — not a later reconstruction of it,
by you or by anyone else. Preservation is cheap at day 1 and impossible
at day 200. The clock in this doctrine is a *data-retention* clock, and
the only action it calls for is your own record-keeping.

## 4. Ethics: defensive only — provocation is rejected

An earlier framing of these ideas proposed going further: deliberately
provoking a person — inducing anger, defensiveness, or paranoia — so
that their emotional state distorts their later memory, while their
deleted posts age out of platform retention, leaving their reconstructed
recollection to collapse against your preserved record.

**Causation rejects that framing, explicitly and completely.**

- Deliberately provoking a person in order to distort their memory is
  **manipulation**. It treats a person as an object to be engineered
  rather than a rational agent — it is psychologizing in action, the
  exact conduct [ETHICS.md](ETHICS.md) forbids.
- Causation will **not** be used to induce reactance, provoke emotional
  states, engineer anyone's breakdown, or design an environment in
  which someone's choices "cook them." There is no module for that,
  there will be no module for that, and pull requests adding one will
  not be merged.
- The asymmetry this project relies on is not "their corrupted memory
  vs. our pristine log, by our design." It is the ordinary, symmetric
  asymmetry between *any* preserved record and *any* unpreserved
  recollection — which is why the same recall-delay and retention flags
  are applied to supporting and contradicting items alike, including
  one's own side's statements.

**The legitimate doctrine is passive and defensive only:** preserve
your own record early, preserve the other side's evidence with the
same fidelity, do not react, and let the record speak. Nothing in this
layer requires, encourages, or benefits from contact with, provocation
of, or harm to any person.

## 5. A note on patience and timing

Waiting is lawful in itself, and records do not need to be used the
day they are preserved. But this project **takes no position advising
anyone to delay legal action**: limitation periods, preservation
duties, and filing deadlines vary by claim and jurisdiction, and
waiting can destroy legal rights just as retention windows destroy
data. Questions of timing belong to a lawyer, not to this software.
Nothing here is legal advice.
