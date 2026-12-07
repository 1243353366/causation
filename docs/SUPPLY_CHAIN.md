# Supply-chain security

Causation is a public repo. Anyone can fork it, open a PR, or clone
it. That is the point — and it is also the attack surface. This
document states the threat model, the invariants the code enforces,
how to verify a clone, and what this repo *cannot* protect against.

## What "Trojanized" means here

An attacker gets malicious code into the repo (or into something
that looks like the repo) so that a user who clones and runs
Causation executes it — for example, code that reads the evidence
vault and sends it somewhere, or code that silently alters what the
report says. The likely routes, in order of plausibility:

| Route | How it happens |
|---|---|
| Malicious PR | A contributor opens a PR that looks helpful and hides a backdoor in a large diff, a test file, or a dependency change. |
| Compromised maintainer account | The owner's GitHub account or token is taken over; malicious commits land directly on `main`. |
| Dependency confusion / hijack | A package Causation depends on is compromised, typosquatted, or replaced; `pip install` pulls the bad one. |
| CI abuse | A workflow runs attacker-controlled code with secrets or write access. |
| Fake fork / fake release | Someone publishes a lookalike repo or a tampered release tarball and users download the wrong one. |
| Trojaned dev tooling | The checker or a test file is modified so it *says* the code is clean when it is not. |

## Invariants the code enforces

These are checked by `causation audit` and by the independent
checker on every run. A violation fails the build.

The shipped runtime (`src/`) is scanned with the AST, not with
regexes — a regex cannot tell `import socket` from
`import socketserver`, from `_socket`, or from a backslash-continued
import; the AST parses the code the way Python does. Dev-time code
(`scripts/`, `tests/`) and shell files (`Makefile`, workflow YAML)
are scanned with regexes, because an import allowlist is too strict
there — tests legitimately describe Trojans. Those scans are weaker
by design, and the limits are stated below.

1. **The shipped runtime may only import a named allowlist.**
   Exactly: `__future__`, `argparse`, `ast`, `collections`,
   `dataclasses`, `datetime`, `enum`, `hashlib`, `itertools`,
   `json`, `pathlib`, `re`, `sys` — plus relative (intra-package)
   imports. (`ast` is in because the CLI's bootstrap tripwire
   parses the audit module before importing it; ast only reads
   text.) No `socket`, `urllib`, `requests`, `ssl`, `http.server`,
   `socketserver`, `asyncio`, `multiprocessing`, `subprocess`,
   `ctypes`, `importlib`, or `os` at all. That one rule closes the
   network, process-execution, and native-code holes at once:
   without the import, the call cannot happen.
2. **The shipped runtime never executes dynamic code.** No `eval`,
   `exec`, bare `compile`, `__import__`, `getattr`, `globals`,
   `locals`, `vars`, or `__builtins__` as names, no dangerous `os`
   attribute (`system`, `popen`, `execve`, `posix_spawn`, `fork`, …),
   no `.modules` attribute (reaching a module through `sys.modules`
   without importing it), and no dunder attribute that walks class
   hierarchies or module globals (`__class__`, `__subclasses__`,
   `__globals__`, …). `re.compile` is an attribute on the `re`
   module, not a bare name, so it is not flagged.
3. **The shipped runtime never reads process or kernel state.**
   No string literal naming process-state or kernel-state paths —
   and a string built by concatenation is constant-folded and
   checked too, so splitting the literal does not evade it. A path
   held in a variable (not a literal) is not checked: that is the
   documented dynamic-dispatch residual, below.
4. **Runtime is standard-library only, and the build backend is
   pinned.** `pyproject.toml` declares no runtime dependencies.
   The only dependencies in the whole project are pytest
   (dev-only, `pytest==9.2.0`) and setuptools (build,
   `setuptools==84.2.1`), both pinned exactly. A new release of
   either lands here only as a deliberate commit. `setup.py` and
   `setup.cfg` are flagged if present — dependencies live in
   `pyproject.toml` only — and tool-managed dependency sections
   (`[tool.poetry.*]`, `[tool.uv.*]`, `[dependency-groups]`) are
   flagged as unparsed rather than silently passed.
5. **Every file is readable text.** No binary / non-UTF-8 files in
   the tree, no committed bytecode (`.pyc` / `.pyo`), no symlinks
   pointing outside the repo, no file too large to audit, so a
   backdoor cannot hide in a blob nobody can read. (Generated
   output — `report/`, `independent-report/` — plus `.git`,
   caches, and virtualenvs are excluded: they are not shipped
   code. A `.py` file that cannot be decoded is reported as a
   binary file, not silently skipped.)
6. **Shell files are scanned too.** `Makefile` and workflow YAML
   are checked for downloads (`curl`, `wget`), piping into a shell
   (`| sh`), destructive commands (`rm -rf`), and unpinned
   `pip install` lines. The one legitimate install is
   `pip install -e ".[dev]"`.
7. **Five justified exceptions, pinned by exact line content.**
   The independent checker spawns pytest (fixed argv, no shell,
   restricted env) — two call sites — and reads a SyntaxError's
   lineno. One test loads the checker dynamically to test it —
   three uses — and runs the checker in a fresh interpreter so the
   production import path is exercised — two uses. Another test
   runs the CLI in a fresh interpreter to verify its lazy imports
   — two uses. Each is recorded in `causation.supply.ALLOWLIST`
   by its exact line text, not by count: swapping a legitimate
   line for a malicious one of the same kind is blocked, because
   the line no longer matches the pinned text. If a legitimate
   line is ever reworded, the allowlist must be updated in the
   same commit, deliberately.
8. **The audit does not trust itself, and it vets before it
   executes.** The independent checker scans `supply.py` and
   `__init__.py` by AST structure before importing anything
   (importing executes module-level code), and it runs that audit
   *before* executing the test suite — a dirty audit is reported
   before any test code runs. Both the checker and the CLI
   recompute `clean` from the audit's components instead of
   trusting its boolean. A one-line edit that flips the verdict
   is itself a finding. The CLI imports nothing from the package
   at top level (its subcommands import lazily), so
   `causation audit` executes only the CLI itself, `__init__.py`,
   and — after the bootstrap — `supply.py`; every other module is
   read as text, never imported.

The audit is deliberately boring — an AST walk, regexes over
lines, a small pyproject parser, a UTF-8 check. No network, no
downloads, no signatures verified against a server. It must be
able to scan itself: the regex pattern table uses character
classes (`ur[l]open`) so its own definition lines do not flag
themselves, and the test suite builds Trojan strings by
concatenation for the same reason. See `src/causation/supply.py`.

## How to verify a clone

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
module named pytest" until the dev extra is installed. The runtime
has no dependencies; only the test tooling does.)

The order matters: the audit runs first, and the checker itself
audits before it executes the test suite — so on an untrusted
checkout, nothing in `src/` executes before the gate reports.

- `causation audit` exits 0 only when the audit is clean. It prints
  every finding and every allowlisted exception with its reason —
  nothing is silently suppressed.
- Check the remote URL: the only canonical source is
  `github.com/1243353366/causation`. Causation is **not published on
  PyPI** and has no other distribution channel. If you got it from
  anywhere else, it is not this project.
- Check the log: `git log --oneline -10`. Every commit should be
  one you can account for; a commit you do not recognise is a reason
  to stop, not a reason to run the code.

## What the code cannot protect against

Be honest about the limits — the audit says so in its own output.

- **A compromised maintainer account.** If someone takes over the
  owner's GitHub account, they can commit directly and update the
  audit itself to lie. No in-repo check can defeat that. The
  mitigations are outside the repo: strong account security, and
  the GitHub settings below.
- **A fake fork.** Nothing in this repo can stop someone from
  publishing `causation` under another name. The defence is the
  canonical URL above and users checking it.
- **A malicious release tag.** Tags are not verified by the audit.
  Do not trust a release tarball from an untrusted source.
- **A Trojaned checker.** The checker is dev-time code that runs
  the test suite. If it is itself modified, it could lie. It is
  small, it is reviewed, and `causation audit` (the runtime CLI)
  scans it independently — but the separation is not absolute.
  The ultimate defence is a human reading the diff.
- **The dev-time scan is regex-based.** The AST allowlist covers
  the shipped runtime. Dev-time code (`scripts/`, `tests/`) and
  shell files are scanned with regexes, which catch the known
  patterns in `FORBIDDEN_PATTERNS` and `SHELL_PATTERNS` but miss
  obfuscation (e.g. building a string at runtime and calling it
  through `getattr`). The audit raises the cost and makes casual
  tampering visible; it does not make tampering impossible. No
  open-source repo can be made impossible to Trojanize — the goal
  is to make it detectable and checkable.
- **Dynamic dispatch is fundamentally out of reach.** `getattr`,
  string-built module names, `importlib.import_module` with a
  built string, `exec` of a decoded string, a sensitive path held
  in a variable rather than a literal, a path split across an
  f-string — the AST allowlist narrows this sharply (no dangerous
  module can be imported in the first place, and `globals`,
  `.modules`, and the dunder chain are flagged), but it does not
  eliminate it.

## GitHub settings (owner, web UI — not settable from the repo)

These are not in the code because they cannot be. Turn them on at
github.com/1243353366/causation/settings/branches:

- **Require a pull request before merging** for everyone except the
  owner, with at least one approving review. (Direct pushes to
  `main` by the owner are the current workflow; if this rule is
  enabled, it must allow the owner/app to bypass it, or the push
  workflow breaks.)
- **Require signed commits** on `main`, once the owner signs commits.
- **Require status checks to pass** — the `regression` and
  `code-review` jobs — before merging.
- **Block force pushes and branch deletion** on `main`.
- **Restrict who can push** to the owner and the Muse app.
- **CODEOWNERS** (`* @1243353366`) is in the repo: every PR
  touching any file requests the owner's review. It only works if
  the branch rule above requires that review.

## CI hardening

`.github/workflows/tests.yml` is pinned and least-privilege:

- `actions/checkout` and `actions/setup-python` are pinned by
  commit SHA, not by floating major tag — a moved tag cannot inject
  code into CI.
- The workflow declares `permissions: contents: read` and nothing
  else. It uses no secrets.
- It installs only the pinned dev extra (`pip install -e ".[dev]"`),
  never an unpinned `pytest`.
- It runs on `push` and `pull_request`. PR code executes in CI by
  design (that is what CI is for); with no secrets and read-only
  permissions, the blast radius is the runner.
- Workflow files can only be changed through the GitHub web UI, not
  through the API — see the push notes in the repo history. That is
  a GitHub platform restriction, and it happens to be a useful one.

## Reporting

Report a suspected supply-chain issue privately via GitHub Security
Advisories (see `SECURITY.md`). Do not open a public issue for it.
