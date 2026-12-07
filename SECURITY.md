# Security

Report vulnerabilities privately via GitHub Security Advisories. Do not open public issues for chain-of-custody or hash-verification bypasses, or for suspected supply-chain tampering (a Trojanized commit, a malicious PR, a compromised dependency, a fake fork).

## Verifying a clone

The only canonical source is https://github.com/1243353366/causation.
Causation is **not published on PyPI** and has no other distribution
channel. If you got it from anywhere else, it is not this project.

Before running a fresh clone:

```bash
git clone https://github.com/1243353366/causation.git
cd causation
pip install -e ".[dev]"   # installs pytest (dev-only); the runtime itself needs nothing
python3 -m causation audit --root .
python3 -m pytest -q
python3 scripts/independent_check.py --root . --src src --tests tests
```

(The install step matters: on a fresh machine `python3 -m causation`
fails with "No module named causation" and `pytest` fails with "No
module named pytest" until the dev extra is installed.)

`causation audit` exits 0 only when the supply-chain audit is clean:
no network, process, dynamic-code, secrets-access, unsafe
deserialization, or native-code patterns in the shipped runtime; no
runtime dependencies (stdlib only); no binary files. It prints every
finding and every allowlisted exception with its reason.

See `docs/SUPPLY_CHAIN.md` for the full threat model, the invariants,
and what the audit cannot protect against (a compromised maintainer
account, a fake fork, a malicious release tag — no in-repo check can
defeat those; the defences are account security and the GitHub
settings listed there).

## Scope

In scope: hash-chain / vault tampering, evidence-symmetry bypasses
(a feature that drops contradicting evidence), authentication or
authorization issues in any future networked feature, and
supply-chain tampering as above.

Out of scope, by design: the tool never issues a verdict and never
gives legal advice — a report that *looks* like a verdict or advice
is a bug, not a feature request, and should be reported.
