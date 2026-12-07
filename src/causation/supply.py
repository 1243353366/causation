from __future__ import annotations
"""Supply-chain audit — make a Trojanized Causation detectable, not possible.

No open-source repo can be made *impossible* to Trojanize. Anyone with
write access can commit malicious code, and anyone can fork the repo
and pretend the fork is the original. What this module does is make
tampering *visible and checkable*:

1. The shipped runtime (``src/causation``) is scanned with the AST,
   not with regexes: only a named allowlist of stdlib modules may be
   imported, and dynamic names (``eval``, ``exec``, ``compile``,
   ``__import__``, ``getattr``) and dangerous ``os`` attributes are
   flagged. A regex cannot tell ``import socket`` from
   ``import socketserver`` or a backslash-continued import; the AST
   can, because it parses the code the way Python does.
2. Dev-time code (``scripts/``, ``tests/``) and shell files
   (``Makefile``, workflow YAML) are scanned with regexes, because
   an import allowlist is too strict there — tests legitimately
   describe Trojans. Those scans are weaker by design and the docs
   say so.
3. The runtime must be standard-library only: ``pyproject.toml``
   must declare no runtime dependencies, and the build backend
   (``[build-system] requires``) must be pinned exactly — it executes
   at install time. The only dependencies in the whole project are
   pytest (dev-only, pinned) and setuptools (build, pinned).
4. No binary / non-UTF-8 files, no committed bytecode (``.pyc`` /
   ``.pyo``), no symlinks pointing outside the repo, no file too
   large to audit: a backdoor cannot hide in a blob nobody can read.
5. Five justified exceptions exist, and only five, recorded in
   ``ALLOWLIST`` by their exact line content — not by count. An
   attacker who *substitutes* a malicious line for a legitimate one
   is flagged, because the line no longer matches the pinned text.
6. The audit module does not trust itself: the independent checker
   scans ``supply.py`` as text *before* importing it, and both the
   checker and the CLI recompute ``clean`` from the audit's
   components instead of trusting its boolean. A one-line edit that
   flips the verdict is itself a finding.

This module is deliberately boring: an AST walk, regexes over lines,
a small pyproject parser, a UTF-8 check. No network, no downloads,
no signatures to verify against a server. A user verifying a clone
runs the checker and reads the findings themselves.
See docs/SUPPLY_CHAIN.md for the threat model, what this does *not*
cover (a compromised maintainer account, a fake fork, a malicious
release tag, dynamic dispatch via built strings), and the GitHub
settings that cover the rest.
"""
import ast
import pathlib
import re

# The only modules the shipped runtime may import (top-level name).
# Derived from what src/ actually uses — nothing else. `os` is
# deliberately absent: the runtime has no legitimate use for it, so
# `os.system`, `os.environ`, `os.execve` and friends are unreachable.
# `ast` is in because the CLI's bootstrap tripwire parses the audit
# module before importing it; ast only reads text, it executes nothing.
# Relative imports (from .models import ...) are intra-package and
# always allowed.
ALLOWED_IMPORTS = frozenset({
    "__future__", "argparse", "ast", "collections", "dataclasses",
    "datetime", "enum", "hashlib", "itertools", "json", "pathlib",
    "re", "sys",
})

# Bare names that must never appear in the shipped runtime (Load
# context). `re.compile` is an Attribute, not a Name, so it is not
# flagged; a bare `compile(...)` is. `globals`, `locals`, and `vars`
# are here because they hand out the builtins module (`eval`) and
# every module in `sys.modules` without an import.
_DYNAMIC_NAMES = frozenset({
    "eval", "exec", "compile", "__import__", "getattr", "breakpoint",
    "__builtins__", "globals", "locals", "vars",
})

# Dunder attributes that reach code objects, class hierarchies, and
# module globals without an import: `().__class__.__base__`
# `.__subclasses__()` walks to every loaded class, and
# `__init__.__globals__` hands out its module's namespace (which
# contains `popen`). None of these is used anywhere in src/.
_DUNDER_ATTRS = frozenset({
    "__class__", "__base__", "__bases__", "__mro__", "__subclasses__",
    "__globals__", "__dict__", "__code__",
})

# Dangerous attributes on a Name `os` in the shipped runtime.
_OS_DANGEROUS_ATTRS = frozenset({
    "system", "popen", "execve", "execl", "execle", "execlp", "execv",
    "execvp", "execvpe", "spawnl", "spawnle", "spawnlp", "spawnv",
    "spawnve", "spawnvp", "spawnvpe", "fork", "posix_spawn",
    "posix_spawnp",
})

# Files larger than this are not read in full: they are reported as
# too large to audit instead of being silently skipped.
MAX_AUDIT_BYTES = 10 * 1024 * 1024

# (kind, regex, why) — line-based, applied to dev-time .py files
# (scripts/, tests/). A hit is a finding to review, not a verdict.
# The shipped runtime is scanned with the AST instead (see
# scan_source_text), because regexes miss plain imports
# (socketserver, _socket, asyncio, multiprocessing, http.server)
# and line continuations.
FORBIDDEN_PATTERNS = [
    ("network_import",
     r"(^\s*import\s+.*\b(socket|urllib|requests|httpx|ssl|ftplib|smtplib|telnetlib|xmlrpc|websocket|aiohttp|http\.client)\b)|(^\s*from\s+(socket|urllib|http|requests|httpx|ssl|ftplib|smtplib|telnetlib|xmlrpc|websocket|aiohttp)\b)",
     "Network import — Causation never talks to the network."),
    ("network_call",
     # Character classes break up the keywords (ur[l]open, not the
     # plain word) so this table does not flag its own definition
     # lines: the scanner must be able to scan itself. The regex
     # still matches the plain words in target code.
     r"\b(ur[l]open|ur[l]retrieve|creat[e]_connection|getadd[r]info)\b",
     "Network call — Causation never talks to the network."),
    ("subprocess",
     r"(^\s*import\s+subprocess\b)|(^\s*from\s+subprocess\b)|(\bsubprocess\.)|(\bos\.system\s*\()|(\bos\.popen\s*\()|(\bos\.exec\w*\s*\()|(\bos\.spawn\w*\s*\()|(\bos\.fork\s*\()",
     "Process execution — Causation never spawns a process."),
    ("dynamic_code",
     # The lookbehind spares re.compile, which this module itself
     # uses to compile these patterns; a bare call to that builtin
     # is still flagged, as are eval, exec, __import__ and imports.
     r"(\beval\s*\()|(\bexec\s*\()|(\b(?<!re\.)compile\s*\()|(__import__\s*\()|(\bimport\s+importlib\b)|(\bfrom\s+importlib\b)|(\bimportlib\.)|(\bgetattr\s*\()",
     "Dynamic code execution / loading — code must be readable statically."),
    ("secrets_access",
     # Same self-hosting trick as network_call: the two words are
     # split with character classes so they match in target code
     # without the literal words appearing in this table.
     r"(\bos\.environ\b)|(\bos\.getenv\s*\()|(\bos\.putenv\s*\()|(\bgetpas[s]\b)|(\bkeyrin[g]\b)",
     "Secrets / environment access — Causation never reads credentials or tokens."),
    ("unsafe_deserialization",
     r"(\bimport\s+pickle\b)|(\bpickle\.loads?\s*\()|(\bmarshal\.loads?\s*\()|(\bimport\s+shelve\b)|(\bshelve\.open\s*\()",
     "Unsafe deserialization — unpickling untrusted data is code execution."),
    ("native_code",
     r"(\bimport\s+ctypes\b)|(\bfrom\s+ctypes\b)|(\bctypes\.)|(\bimport\s+cffi\b)|(\bfrom\s+cffi\b)",
     "Native code loading — no compiled extensions in the runtime."),
]

_COMPILED = [(kind, re.compile(pattern), why) for kind, pattern, why in FORBIDDEN_PATTERNS]

# (kind, regex, why) — shell files: Makefile and workflow YAML.
# These execute shell commands on the developer's machine (make) and
# in CI (workflows), so a `curl | sh` line there is a Trojan even
# though it is not Python.
SHELL_PATTERNS = [
    ("shell_download",
     r"\b(curl|wget)\b",
     "Shell download — fetching and executing remote code has no place in the build."),
    ("shell_pipe",
     r"\|\s*(sh|bash|zsh|dash)\b",
     "Piping into a shell — remote code executed without review."),
    ("shell_destructive",
     r"\brm\s+-rf\b",
     "Destructive shell command — review by hand."),
]

_COMPILED_SHELL = [(kind, re.compile(pattern), why) for kind, pattern, why in SHELL_PATTERNS]

# The only justified uses in the whole repo, pinned by their EXACT
# line content (stripped), not by count. A count-based allowlist is
# blind to substitution: swapping a legitimate line for a malicious
# one of the same kind keeps the count. A content-based allowlist is
# not — the substituted line does not match the pinned text and is
# blocked. If a legitimate line is ever reworded, the allowlist must
# be updated in the same commit, deliberately.
# - scripts/independent_check.py runs pytest (and `coverage --version`)
#   with a fixed argv, no shell, and a restricted env, to execute the
#   test suite, and reads a SyntaxError's lineno. That is the
#   checker's job; it is dev-time code, not the shipped runtime.
# - tests/test_independent_gaps.py loads the checker script dynamically
#   so the checker itself can be tested, and runs the checker in a
#   fresh interpreter so the production import path is exercised.
#   Test-time only.
ALLOWLIST = {
    ("scripts/independent_check.py", "subprocess"): {
        "lines": {
            "r = subprocess.run(cmd, cwd=root, capture_output=True, text=True,",
            "chk = subprocess.run([sys.executable, \"-m\", \"coverage\", \"--version\"], capture_output=True, text=True)",
        },
        "reason": "Checker executes pytest and coverage --version (fixed argv, no shell, restricted env). Dev-time only.",
    },
    ("scripts/independent_check.py", "dynamic_code"): {
        "lines": {
            "untested.append({\"symbol\": f\"<syntax error in {p.name}>\", \"file\": str(p.relative_to(root)), \"line\": getattr(e, \"lineno\", 0)})",
        },
        "reason": "Checker reads a SyntaxError's lineno. Dev-time only.",
    },
    ("tests/test_independent_gaps.py", "dynamic_code"): {
        "lines": {
            "import importlib.util",
            "spec = importlib.util.spec_from_file_location(\"independent_check\", path)",
            "mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)",
        },
        "reason": "Test loads the checker script to test it. Test-time only.",
    },
    ("tests/test_independent_gaps.py", "subprocess"): {
        "lines": {
            "import subprocess",
            "result = subprocess.run(",
        },
        "reason": "Test runs the checker in a fresh interpreter so the production import path is exercised. Test-time only.",
    },
    ("tests/test_supply.py", "subprocess"): {
        "lines": {
            "import subprocess",
            "result = subprocess.run([sys.executable, \"-c\", code], capture_output=True, text=True, cwd=REPO_ROOT)",
        },
        "reason": "Test runs the CLI in a fresh interpreter to verify it imports no package modules. Test-time only.",
    },
}

_SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", ".pytest_cache",
              "report", "independent-report", ".tox", "dist", "build",
              "node_modules", ".idea", ".vscode"}
_SKIP_SUFFIXES = (".pyc", ".pyo", ".egg-info")


def _finding(kind, filename, line, line_text, why):
    return {"kind": kind, "file": filename, "line": line,
            "line_text": line_text, "why": why}


def _line_of(text, lineno):
    lines = text.splitlines()
    if 1 <= lineno <= len(lines):
        return lines[lineno - 1].strip()
    return ""


def scan_text(text: str, filename: str = "") -> list[dict]:
    """Scan text line by line for forbidden patterns (dev-time code).

    Returns one finding per (kind, line): the kind, the matching
    pattern's name, the 1-based line number, the line itself, and
    why it matters. A non-string ``text`` is malformed input and
    raises ValueError. An empty text scans clean.
    """
    if not isinstance(text, str):
        raise ValueError("text to scan must be a string")
    findings = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for kind, pattern, why in _COMPILED:
            if pattern.search(line):
                findings.append(_finding(kind, filename, lineno, line.strip(), why))
    return findings


def scan_shell_text(text: str, filename: str = "") -> list[dict]:
    """Scan shell-file text (Makefile, workflow YAML) for shell-out.

    Flags downloads, piping into a shell, and destructive commands.
    A ``pip install`` line is flagged only when it installs something
    other than the pinned dev extra — ``pip install -e ".[dev]"`` is
    the one legitimate install in this repo. A non-string ``text``
    raises ValueError. An empty text scans clean.
    """
    if not isinstance(text, str):
        raise ValueError("text to scan must be a string")
    findings = []
    for lineno, line in enumerate(text.splitlines(), start=1):
        for kind, pattern, why in _COMPILED_SHELL:
            if pattern.search(line):
                findings.append(_finding(kind, filename, lineno, line.strip(), why))
        if "pip install" in line and "-e " not in line and "==" not in line:
            findings.append(_finding(
                "shell_unpinned_pip", filename, lineno, line.strip(),
                "Unpinned pip install — a new release lands only as a deliberate commit."))
    return findings


# The sensitive-path needles, built with join() rather than a
# constant expression: a literal "/proc/" or "/pro" + "c/" in this
# file would be folded by _fold_str and flagged by the check that
# uses it — the scanner must be able to scan itself.
_PROC_NEEDLE = "".join(["/", "proc/"])
_SYS_NEEDLE = "".join(["/", "sys/"])


def _fold_str(node):
    """Fold a string built only from string constants and ``+``.

    Returns the joined string, or None if the node is not a
    constant string expression. Used so that "/pro" + "c/..." is
    checked the same way as the literal — the scanner's own
    self-hosting trick must not become the attacker's.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _fold_str(node.left)
        right = _fold_str(node.right)
        if left is not None and right is not None:
            return left + right
    return None


def scan_source_text(text: str, filename: str = "") -> list[dict]:
    """Scan Python source for the shipped runtime, using the AST.

    Only ``ALLOWED_IMPORTS`` may be imported; relative imports are
    intra-package and allowed. Dynamic names (``eval``, ``exec``,
    bare ``compile``, ``__import__``, ``getattr``, ``globals``,
    ``locals``, ``vars``), dangerous ``os`` attributes, any
    ``.modules`` attribute (reaching another module through
    ``sys.modules`` without importing it), dunder attributes that
    walk class hierarchies and module globals (``__class__``,
    ``__subclasses__``, ``__globals__``, …), and string literals
    naming process-state or kernel-state paths are findings. A
    string built by concatenation is constant-folded and checked
    too, so splitting the literal does not evade the path check. A
    file that does not parse is a finding (``unparseable``), not a
    pass. A non-string ``text`` raises ValueError. An empty text
    scans clean.
    """
    if not isinstance(text, str):
        raise ValueError("text to scan must be a string")
    try:
        tree = ast.parse(text)
    except SyntaxError as exc:
        return [_finding("unparseable", filename, exc.lineno or 0,
                         _line_of(text, exc.lineno or 0),
                         f"File does not parse as Python ({exc.msg}) — cannot be audited, so it fails.")]
    # Docstrings are documentation, not data the code reads: the
    # module docstring of this file itself names the paths below,
    # and flagging it would make the scanner fail on itself.
    docstrings: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            if (node.body and isinstance(node.body[0], ast.Expr)
                    and isinstance(node.body[0].value, ast.Constant)
                    and isinstance(node.body[0].value.value, str)):
                docstrings.add(id(node.body[0].value))
    findings = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                top = alias.name.split(".")[0]
                if top not in ALLOWED_IMPORTS:
                    findings.append(_finding(
                        "forbidden_import", filename, node.lineno,
                        _line_of(text, node.lineno),
                        f"Import of {alias.name!r} is not in the runtime allowlist — the shipped runtime may only import {sorted(ALLOWED_IMPORTS)}."))
        elif isinstance(node, ast.ImportFrom):
            if node.level == 0 and node.module:
                top = node.module.split(".")[0]
                if top not in ALLOWED_IMPORTS:
                    findings.append(_finding(
                        "forbidden_import", filename, node.lineno,
                        _line_of(text, node.lineno),
                        f"Import of {node.module!r} is not in the runtime allowlist — the shipped runtime may only import {sorted(ALLOWED_IMPORTS)}."))
        elif isinstance(node, ast.Name) and node.id in _DYNAMIC_NAMES and isinstance(node.ctx, ast.Load):
            findings.append(_finding(
                "dynamic_code", filename, node.lineno,
                _line_of(text, node.lineno),
                f"Dynamic name {node.id!r} — code must be readable statically."))
        elif (isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name)
                and node.value.id == "os" and node.attr in _OS_DANGEROUS_ATTRS):
            findings.append(_finding(
                "subprocess", filename, node.lineno,
                _line_of(text, node.lineno),
                f"Dangerous os attribute {node.attr!r} — the shipped runtime never spawns a process."))
        elif isinstance(node, ast.Attribute) and node.attr == "modules":
            # Reaching another module through sys.modules (or any
            # alias of it) without importing it: sys.modules['os']
            # is a live os module, and sys is allowlisted.
            findings.append(_finding(
                "dynamic_code", filename, node.lineno,
                _line_of(text, node.lineno),
                "Attribute `modules` — reaching a module through sys.modules without importing it."))
        elif isinstance(node, ast.Attribute) and node.attr in _DUNDER_ATTRS:
            findings.append(_finding(
                "dynamic_code", filename, node.lineno,
                _line_of(text, node.lineno),
                f"Dunder attribute {node.attr!r} — walks class hierarchies and module globals without an import."))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            # Constant-fold string concatenation: "/pro" + "c/..." is
            # the same path as the literal, and the scanner's own
            # self-hosting trick must not become the attacker's.
            joined = _fold_str(node)
            if joined is not None and (_PROC_NEEDLE in joined or _SYS_NEEDLE in joined):
                findings.append(_finding(
                    "sensitive_path", filename, node.lineno,
                    _line_of(text, node.lineno),
                    "Concatenated string names a process-state or kernel-state path — splitting the literal does not evade the check."))
        elif (isinstance(node, ast.Constant) and isinstance(node.value, str)
                and id(node) not in docstrings
                and (_PROC_NEEDLE in node.value or _SYS_NEEDLE in node.value)):
            findings.append(_finding(
                "sensitive_path", filename, node.lineno,
                _line_of(text, node.lineno),
                "String names a process-state or kernel-state path — reading process or kernel state is not something the runtime does."))
    return findings


def scan_file(path) -> list[dict]:
    """Scan one file with the regex patterns (dev-time code).

    Raises FileNotFoundError for a missing file and ValueError if the
    path is not a file. Non-UTF-8 content raises UnicodeDecodeError —
    a file that cannot be read as text cannot be audited, and
    ``check_no_binaries`` reports it separately. A file larger than
    ``MAX_AUDIT_BYTES`` returns a single ``oversized_file`` finding
    instead of being read.
    """
    p = pathlib.Path(path)
    if not p.exists():
        raise FileNotFoundError(f"no such file: {path}")
    if not p.is_file():
        raise ValueError(f"not a file: {path}")
    if p.stat().st_size > MAX_AUDIT_BYTES:
        return [_finding("oversized_file", str(path), 0, "",
                         f"File is larger than {MAX_AUDIT_BYTES} bytes — too large to audit.")]
    return scan_text(p.read_text(encoding="utf-8"), filename=str(path))


def scan_source_file(path) -> list[dict]:
    """Scan one file with the AST patterns (shipped runtime).

    Same error contract as ``scan_file``: FileNotFoundError for a
    missing file, ValueError if the path is not a file,
    UnicodeDecodeError for non-UTF-8 content, and a single
    ``oversized_file`` finding for a file larger than
    ``MAX_AUDIT_BYTES``.
    """
    p = pathlib.Path(path)
    if not p.exists():
        raise FileNotFoundError(f"no such file: {path}")
    if not p.is_file():
        raise ValueError(f"not a file: {path}")
    if p.stat().st_size > MAX_AUDIT_BYTES:
        return [_finding("oversized_file", str(path), 0, "",
                         f"File is larger than {MAX_AUDIT_BYTES} bytes — too large to audit.")]
    return scan_source_text(p.read_text(encoding="utf-8"), filename=str(path))


def _iter_py_files(root: pathlib.Path):
    for p in sorted(root.rglob("*.py")):
        if set(p.parts) & _SKIP_DIRS:
            continue
        if any(str(p).endswith(s) for s in _SKIP_SUFFIXES):
            continue
        yield p


def scan_directory(root) -> list[dict]:
    """Scan every ``.py`` file under ``root`` with the regex patterns
    (dev-time code), recursive, skipping caches, virtualenvs, ``.git``
    and build output. A file that cannot be decoded as UTF-8 is a
    ``binary_file`` finding, not a crash; a file larger than
    ``MAX_AUDIT_BYTES`` is an ``oversized_file`` finding. Raises
    FileNotFoundError for a missing root and ValueError if it is not
    a directory.
    """
    r = pathlib.Path(root)
    if not r.exists():
        raise FileNotFoundError(f"no such directory: {root}")
    if not r.is_dir():
        raise ValueError(f"not a directory: {root}")
    findings = []
    for p in _iter_py_files(r):
        try:
            if p.stat().st_size > MAX_AUDIT_BYTES:
                findings.append(_finding("oversized_file", str(p), 0, "",
                                         f"File is larger than {MAX_AUDIT_BYTES} bytes — too large to audit."))
                continue
            findings.extend(scan_text(p.read_text(encoding="utf-8"), filename=str(p)))
        except UnicodeDecodeError:
            findings.append(_finding("binary_file", str(p), 0, "",
                                     "File is not valid UTF-8 — cannot be audited."))
        except OSError:
            # Broken symlink, vanished file, unreadable file: reported,
            # not skipped, and never a crash.
            findings.append(_finding("unreadable_file", str(p), 0, "",
                                     "File cannot be read — it is reported, not skipped."))
    return findings


def _parse_dep_list(lines: list[str], start: int) -> tuple[list[str], int]:
    """Parse a ``name = [ ... ]`` list starting at ``lines[start]``.

    Returns (dependencies, index of the line after the closing bracket).
    An unclosed list still returns the entries found before the file
    ended — the caller records it as a finding, and the entries count
    toward the dependency list, so an unparseable declaration can
    never silently pass as stdlib-only. Quoted strings only: bare
    words are ignored rather than guessed at.
    """
    deps: list[str] = []
    text = lines[start]
    if "[" not in text:
        return deps, start + 1
    joined = text.split("[", 1)[1]
    idx = start
    closed = "]" in joined
    while not closed:
        idx += 1
        if idx >= len(lines):
            break
        joined += "\n" + lines[idx]
        closed = "]" in joined
    body = joined.split("]", 1)[0]
    found = re.findall(r'"([^"]+)"|\'([^\']+)\'', body)
    return [a or b for a, b in found], idx + 1


def _is_exact_pin(spec: str) -> bool:
    """True if a dependency spec pins one exact version (name==x.y.z)."""
    return re.match(r"^[A-Za-z0-9_.\-]+\s*==\s*[0-9][^,;\s]*$", spec.strip()) is not None


def check_stdlib_only(pyproject_text: str) -> dict:
    """Check a pyproject.toml text for dependencies.

    The runtime must be standard-library only: ``[project]``
    ``dependencies`` must be absent or empty. Optional dependencies
    (``[project.optional-dependencies]``) are listed per extra, not
    forbidden — but they are reported, so a new one cannot slip in
    unnoticed. The build backend (``[build-system] requires``)
    executes at install time, so every entry there must pin one exact
    version, and a missing ``[build-system]`` section is a finding
    (pip then falls back to an unpinned setuptools). Tool-managed
    dependency sections (``[tool.poetry.*]``, ``[tool.uv.*]``,
    ``[dependency-groups]``) are flagged as unparsed — their presence
    is a finding, not a silent pass. Section headers
    with trailing comments (``[project]  # deps``) are recognised.
    A non-string input is malformed and raises ValueError.
    """
    if not isinstance(pyproject_text, str):
        raise ValueError("pyproject text must be a string")
    lines = pyproject_text.splitlines()
    runtime: list[str] = []
    build: list[str] = []
    optional: dict[str, list[str]] = {}
    findings: list[str] = []
    tool_managed: set[str] = set()
    section = ""
    seen_build_system = False
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        header = line.strip().split("#", 1)[0].strip()
        if header.startswith("[") and header.endswith("]"):
            section = header[1:-1].strip()
            if section == "build-system":
                seen_build_system = True
            # Poetry, uv, and PEP 735 dependency groups declare
            # dependencies the parser below does not read. Their
            # presence is a finding, not a silent pass.
            if (section == "dependency-groups"
                    or section.startswith("tool.poetry")
                    or section.startswith("tool.uv")):
                tool_managed.add(section)
            idx += 1
            continue
        stripped = line.strip()
        if section == "project" and re.match(r"dependencies\s*=", stripped):
            if "[" not in stripped:
                findings.append("dependencies declared without a list — unparseable, review by hand")
                idx += 1
                continue
            parsed, next_idx = _parse_dep_list(lines, idx)
            runtime.extend(parsed)
            if next_idx >= len(lines) and "]" not in "\n".join(lines[idx:]):
                findings.append("dependencies list is unclosed — unparseable, review by hand")
            idx = next_idx
            continue
        if section == "build-system" and re.match(r"requires\s*=", stripped):
            parsed, next_idx = _parse_dep_list(lines, idx)
            build.extend(parsed)
            idx = next_idx
            continue
        if section == "project.optional-dependencies":
            match = re.match(r"([A-Za-z0-9_.\-]+)\s*=", stripped)
            if match and "[" in stripped:
                parsed, next_idx = _parse_dep_list(lines, idx)
                optional[match.group(1)] = parsed
                idx = next_idx
                continue
        idx += 1
    for dep in runtime:
        findings.append(f"runtime dependency declared: {dep}")
    if not seen_build_system:
        findings.append("no [build-system] section — pip falls back to an unpinned setuptools")
    for dep in build:
        if not _is_exact_pin(dep):
            findings.append(f"build dependency not exactly pinned: {dep}")
    for section in tool_managed:
        findings.append(
            f"tool-managed dependencies present in [{section}] — the audit does not parse them; review by hand.")
    return {
        "runtime_dependencies": runtime,
        "dev_dependencies": optional.get("dev", []),
        "optional_dependencies": optional,
        "build_dependencies": build,
        "is_stdlib_only": len(runtime) == 0,
        "build_ok": seen_build_system and all(_is_exact_pin(d) for d in build),
        "findings": findings,
    }


def check_no_binaries(paths) -> list[str]:
    """Return the paths (as given) whose contents are not valid UTF-8.

    A file that cannot be read as text cannot be reviewed, so it is
    reported rather than skipped. Raises FileNotFoundError for a
    missing path and ValueError for a non-file path.
    """
    bad = []
    for path in paths:
        p = pathlib.Path(path)
        if not p.exists():
            raise FileNotFoundError(f"no such file: {path}")
        if not p.is_file():
            raise ValueError(f"not a file: {path}")
        try:
            p.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            bad.append(str(path))
    return bad


def _apply_allowlist(findings: list[dict], root: pathlib.Path) -> tuple[list[dict], list[dict]]:
    """Split findings into (blocked, allowed).

    An allowlist entry allows a finding only when its stripped line
    text is one of the entry's pinned lines. Anything else in an
    allowlisted file — including a substituted line of the same kind
    — stays blocked. Returned allowed entries carry the allowlist
    reason, so the audit shows what was suppressed and why.
    """
    blocked, allowed = [], []
    for f in findings:
        try:
            rel = str(pathlib.Path(f["file"]).relative_to(root))
        except ValueError:
            rel = str(f["file"])
        key = (rel, f["kind"])
        entry = ALLOWLIST.get(key)
        if entry is not None and f["line_text"].strip() in entry["lines"]:
            allowed.append({**f, "file": rel, "allowlist_reason": entry["reason"]})
        else:
            blocked.append({**f, "file": rel})
    return blocked, allowed


def _is_external_symlink(path: pathlib.Path, root_resolved: pathlib.Path) -> bool:
    """True if ``path`` is a symlink whose target lies outside ``root``."""
    if not path.is_symlink():
        return False
    try:
        return not path.resolve().is_relative_to(root_resolved)
    except OSError:
        return True


def audit_repo(root) -> dict:
    """Audit a repo checkout at ``root`` for Trojanization surface.

    - ``src/`` is scanned with the AST (import allowlist, dynamic
      names, dangerous ``os`` attributes, ``/proc/`` and ``/sys/``
      string literals).
    - Other ``.py`` files (``scripts/``, ``tests/``) are scanned
      with the regex patterns, plus the content-based allowlist.
    - ``Makefile`` and ``.github/workflows/*.yml|yaml`` are scanned
      for shell-out.
    - Every file in the tree is checked for non-UTF-8 content, with
      ``.git``, caches, virtualenvs, and generated output
      (``report/``, ``independent-report/``) excluded as not shipped
      code. Committed bytecode (``.pyc`` / ``.pyo``) is reported as
      binary, as are symlinks pointing outside the repo and files
      too large to audit. A ``.py`` file that cannot be decoded as
      UTF-8 is reported as a binary file rather than crashing the
      audit. ``clean`` is True only when there are no blocked
      findings, no binary files, and no dependency findings.
      Allowed findings are listed separately with their reasons —
      the audit never silently suppresses anything. Raises
      FileNotFoundError for a missing root and ValueError if it is
      not a directory. The result has no verdict field: this is a
      hygiene audit of the code, not a judgment about any case.
    """
    r = pathlib.Path(root)
    if not r.exists():
        raise FileNotFoundError(f"no such directory: {root}")
    if not r.is_dir():
        raise ValueError(f"not a directory: {root}")
    root_resolved = r.resolve()
    findings = []
    scanned = 0
    binary_files = []
    src_dir = r / "src"
    if src_dir.is_dir():
        for p in _iter_py_files(src_dir):
            scanned += 1
            try:
                if p.stat().st_size > MAX_AUDIT_BYTES:
                    findings.append(_finding("oversized_file", str(p), 0, "",
                                             f"File is larger than {MAX_AUDIT_BYTES} bytes — too large to audit."))
                    continue
                findings.extend(scan_source_text(p.read_text(encoding="utf-8"), filename=str(p)))
            except UnicodeDecodeError:
                binary_files.append(str(p.relative_to(r)))
            except OSError:
                findings.append(_finding("unreadable_file", str(p), 0, "",
                                         "File cannot be read — it is reported, not skipped."))
    else:
        findings.append(_finding("missing_src", "src", 0, "",
                                 "src/ missing — cannot verify the shipped runtime."))
    for p in _iter_py_files(r):
        if src_dir in p.parents:
            continue
        scanned += 1
        try:
            if p.stat().st_size > MAX_AUDIT_BYTES:
                findings.append(_finding("oversized_file", str(p), 0, "",
                                         f"File is larger than {MAX_AUDIT_BYTES} bytes — too large to audit."))
                continue
            findings.extend(scan_text(p.read_text(encoding="utf-8"), filename=str(p)))
        except UnicodeDecodeError:
            binary_files.append(str(p.relative_to(r)))
        except OSError:
            findings.append(_finding("unreadable_file", str(p), 0, "",
                                     "File cannot be read — it is reported, not skipped."))
    shell_files = [r / "Makefile"]
    workflows = r / ".github" / "workflows"
    if workflows.is_dir():
        shell_files.extend(sorted(workflows.glob("*.yml")))
        shell_files.extend(sorted(workflows.glob("*.yaml")))
    for p in shell_files:
        if not p.exists():
            continue
        try:
            findings.extend(scan_shell_text(p.read_text(encoding="utf-8"), filename=str(p)))
        except UnicodeDecodeError:
            binary_files.append(str(p.relative_to(r)))
    blocked, allowed = _apply_allowlist(findings, r)
    pyproject = r / "pyproject.toml"
    if pyproject.exists():
        try:
            stdlib = check_stdlib_only(pyproject.read_text(encoding="utf-8"))
        except UnicodeDecodeError:
            stdlib = {"runtime_dependencies": [], "dev_dependencies": [],
                      "optional_dependencies": {}, "build_dependencies": [],
                      "is_stdlib_only": False, "build_ok": False,
                      "findings": ["pyproject.toml is not valid UTF-8 — cannot verify dependencies"]}
    else:
        stdlib = {"runtime_dependencies": [], "dev_dependencies": [],
                  "optional_dependencies": {}, "build_dependencies": [],
                  "is_stdlib_only": False, "build_ok": False,
                  "findings": ["pyproject.toml missing — cannot verify stdlib-only runtime"]}
    for name in ("setup.py", "setup.cfg"):
        if (r / name).exists():
            stdlib["findings"].append(
                f"{name} present — pip would execute it on install; dependencies must live in pyproject.toml only.")
    for p in sorted(r.rglob("*")):
        if set(p.parts) & _SKIP_DIRS:
            continue
        if _is_external_symlink(p, root_resolved):
            blocked.append(_finding("external_symlink", str(p.relative_to(r)), 0, "",
                                    "Symlink points outside the repo — its target is not audited."))
            continue
        if not p.is_file():
            continue
        rel = str(p.relative_to(r))
        if p.suffix in {".pyc", ".pyo"}:
            binary_files.append(rel)
            continue
        try:
            size = p.stat().st_size
        except OSError:
            blocked.append(_finding("unreadable_file", rel, 0, "",
                                    "File cannot be read — it is reported, not skipped."))
            continue
        if size > MAX_AUDIT_BYTES:
            blocked.append(_finding("oversized_file", rel, 0, "",
                                    f"File is larger than {MAX_AUDIT_BYTES} bytes — too large to audit."))
            continue
        try:
            p.read_bytes().decode("utf-8")
        except UnicodeDecodeError:
            if rel not in binary_files:
                binary_files.append(rel)
        except OSError:
            # File vanished mid-scan, unreadable file: reported, not a crash.
            blocked.append(_finding("unreadable_file", rel, 0, "",
                                    "File cannot be read — it is reported, not skipped."))
    clean = (len(blocked) == 0 and len(binary_files) == 0
             and stdlib["is_stdlib_only"] and stdlib["build_ok"]
             and len(stdlib["findings"]) == 0)
    return {
        "root": str(r),
        "files_scanned": scanned,
        "findings": blocked,
        "allowed_findings": allowed,
        "binary_files": binary_files,
        "stdlib_only": stdlib,
        "clean": clean,
        "note": (
            "Blocked findings are in the shipped runtime, in shell "
            "files, or beyond the allowlist's pinned lines. Allowed "
            "findings are the five documented, content-pinned "
            "exceptions in ALLOWLIST. This audit checks code hygiene "
            "only: it cannot detect a compromised maintainer account, "
            "a fake fork, a malicious release tag, or dynamic dispatch "
            "through strings built at runtime — see docs/SUPPLY_CHAIN.md "
            "for those."
        ),
    }
