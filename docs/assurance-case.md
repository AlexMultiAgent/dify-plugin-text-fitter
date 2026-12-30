# Security Assurance Case

This document argues why Text Fitter meets its security requirements. It covers
the threat model, trust boundaries, application of secure design principles,
and how common implementation weaknesses are countered and verified. The user
facing security guarantees are stated in
[`SECURITY.md`](../SECURITY.md#security-guarantees-and-non-goals) and the
architecture in [`architecture.md`](architecture.md).

## 1. Security requirements and claims

For normalized positive `max_chars` and arbitrary caller-supplied parameters and
text, the project claims:

- **C1 — Budget bound:** the returned `text` never exceeds `max_chars`, including
  when internal processing raises an exception (`error_truncation`).
- **C2 — Non-rewriting selection:** selected text is concatenated verbatim from
  original source spans (only the emergency boundary hard cut appends the
  documented `...` / `……` ellipsis marker); the plugin never paraphrases or
  injects caller text.
- **C3 — No external side effects:** the plugin makes no network connections,
  reads or writes no host files, executes no subprocesses, loads no dynamic code
  and stores no credentials.
- **C4 — No internal detail disclosure:** exceptions and tracebacks are written
  only to stderr (plugin runner log) and never returned in the `text` output, the
  five metadata variables or the single JSON message.
- **C5 — Output shape stability:** every invocation emits exactly one text
  message, the five metadata variables (`original_char_count`,
  `processed_char_count`, `compression_ratio`, `was_trimmed`, `algorithm`) and
  exactly one JSON message containing the same seven fields.

## 2. Threat model

### Assets to protect

1. The caller's LLM context budget — an oversized tool output can cause a
   context-window error, truncate other prompt parts or unexpectedly increase
   token cost.
2. The confidentiality of internal execution details and of text the caller did
   not intend to receive back (or that belongs to other workflow runs).
3. The integrity of the host Dify deployment and plugin daemon sandbox — the
   plugin processes untrusted text and must not become a code-execution,
   network-pivot or filesystem-escape vector.
4. The integrity of the distributed `.difypkg` artifact — users must be able to
   verify that an installed package was built from this repository's tagged
   source and not substituted in transit.

### Adversaries and attacker-controlled inputs

- **Malicious or accidental document authors:** craft text with adversarial
  punctuation, Unicode, extremely long or extremely numerous sentences,
  repeated tokens, CRLF or control characters to break offsets, exhaust CPU or
  memory, or produce oversized output.
- **A caller or upstream node supplying tool parameters:** passes malformed,
  wrong-type, non-finite or extreme `max_chars`, `method` or `mmr_lambda` values.
- **Supply-chain or distribution attacker:** attempts to alter dependencies, CI
  actions or the `.difypkg` asset served to users.

### Assumptions and out-of-scope adversaries

The Dify plugin daemon and Python 3.12 sandbox runtime themselves are trusted
infrastructure. An attacker who already controls the Dify host, the plugin
daemon binary, or GitHub's platform root of trust is out of scope for this
component (see `SECURITY.md`).

## 3. Trust boundaries

```mermaid
flowchart LR
    subgraph U["Untrusted domain"]
        Doc["Document text and parameters"]
        Net["Downloaded .difypkg and release metadata"]
    end

    subgraph B1["Trust boundary 1: caller → plugin tool interface"]
        Params["_do_invoke parameter normalization"]
    end

    subgraph B2["Trust boundary 2: plugin runtime → Dify daemon / host"]
        Runtime["SmartTrimTool (stdlib Python only)"]
        Sandbox["Dify plugin sandbox (memory 256 MiB, no network declared)"]
    end

    subgraph B3["Trust boundary 3: source repo → release artifact → user"]
        CI["GitHub Actions release job"]
        Sigstore["Sigstore provenance attestation and transparency log"]
    end

    Doc --> Params --> Runtime
    Runtime --> Sandbox
    Sandbox -- "bounded verbatim output (C1, C2, C4, C5)" --> Out["Workflow caller"]
    Net --> CI
    CI --> Sigstore --> Verify["User verifies with gh attestation verify"]
```

| Boundary | What crosses it | Controls applied |
| -------- | --------------- | ---------------- |
| Caller / workflow input → tool code | `text`, `max_chars`, `method`, `mmr_lambda` | Type checks, allowlist for `method`, numeric conversion and finite/range checks, `max_chars` bound enforced on every output path. |
| Plugin process → host / network / filesystem | System calls and I/O | None made by plugin code: stdlib string/math algorithms only; no `open`, `socket`, `urllib`, `requests` or `subprocess` in `tools/` or `provider/`. |
| Error handling → workflow outputs | Exception state | `_invoke` catches `Exception` once, prints traceback only to stderr, emits bounded `error_truncation` result through the single `_yield_outputs` path. |
| Source tree → packaged `.difypkg` → end user | Release artifact | Built from a clean checkout of the tag in GitHub Actions; `scripts/verify_package.py` compares packaged files byte-for-byte with git blobs; Sigstore provenance attestation signs the artifact digest; README documents online and offline verification. |

## 4. Secure design principles applied

Following Saltzer and Schroeder's principles, mapped to this codebase:

- **Economy of mechanism (keep it small and simple):** the entire runtime is one
  module (`tools/smart_trim.py`, ~730 lines) plus an 8-line no-op credential
  provider. No regex engine extensions, no third-party NLP libraries, no
  serialization of executable objects.
- **Fail-safe defaults:** invalid or missing `max_chars` defaults to 30000 and
  must be a positive integer after normalization; non-finite or out-of-range
  `mmr_lambda` falls back to `0.7` or is clamped to `[0.0, 1.0]`; unknown `method`
  defaults to `"mmr"`. Any unexpected processing exception defaults to safe
  truncation to `max_chars`, never to returning the untrimmed input.
- **Complete mediation:** all normal paths (`passthrough`, `greedy`, `mmr`,
  `mmr_prefilter`, `boundary_truncation`) and the error path (`error_truncation`)
  pass through `_yield_outputs`. Greedy and MMR selection check
  `used + len <= max_chars` before adding a span, and boundary truncation slices
  to `[:max_chars]` (with an ellipsis whose length is subtracted from the budget).
- **Open design:** source, algorithm, tests, CI workflows, fuzz harness and
  attestation are public. Security does not depend on obscurity.
- **Least privilege:** the plugin uses no network and no credentials, reads no
  environment secrets and performs no filesystem or process operations. Its
  manifest declares only tool execution permission and 256 MiB memory
  (`manifest.yaml`). GitHub Actions workflows default to `permissions: contents:
  read` and escalate `security-events: write` or `contents: write` +
  `id-token: write` only on the specific jobs that need them.
- **Separation of privilege:** package verification, unit-test/coverage gates
  and provenance attestation are separate steps; a package that differs from the
  tagged git blobs fails `verify_package.py` before any release is published.
- **Psychological acceptability and auditability:** the caller sees which
  algorithm ran (`algorithm`), exact character counts and compression ratio, so
  trimming behavior is observable rather than silent. Deterministic scoring
  (fixed-order abbreviation tuple, pure functions, no randomness) makes behavior
  reproducible.

## 5. Countering common implementation weaknesses

Mapped to CWE / OWASP-style categories and enforced continuously:

| Weakness class | Mitigation in design and code | Automated verification |
| -------------- | ----------------------------- | ---------------------- |
| Improper input validation (CWE-20) | `text` must be `str` (other types normalized to `""`); `max_chars` normalized via `int()` with `TypeError`/`ValueError`/`OverflowError` fallback; `method` allowlisted to `greedy`/`mmr`; `mmr_lambda` parsed as `float`, checked with `math.isfinite` and clamped to `[0, 1]`. Schema also restricts `method` and `mmr_lambda` via select `options`. | Unit tests in `tests/test_smart_trim.py` (`SmartTrimInputValidationTests`, non-finite and non-string cases); Atheris fuzz target mutates parameters. |
| Output contract violation / budget overflow (CWE-1285, logic failure) | Every selection loop checks remaining budget; fallback boundary cut slices within budget; exception handler truncates `raw_text` if `str` else `""`. | Fuzz target `tests/fuzz_smart_trim.py` asserts `len(output) <= max_chars` and exact message shape on every random input (runs 60 s on every CI run in the `Fuzz` job). |
| Uncontrolled resource consumption (CWE-400) | MMR candidate cap of 5000 sentences (`mmr_prefilter`) bounds pairwise work; overlap bitmask memory budget (32 MiB) falls back to set intersections for huge vocabularies; tokenization performed once per invocation; plugin sandbox memory limited to 256 MiB in `manifest.yaml`. | Regression tests and complexity benchmarks in `tests/test_smart_trim.py`; large-document pre-filter tests (`mmr_prefilter`). |
| Information exposure through error messages (CWE-209) | Traceback is written to `sys.stderr` only; removed from outputs in 0.0.2. Variables emitted are the six fixed keys only. | Fuzz target asserts `"error" not in variables` and `"error" not in payload`; regression test for `error_truncation`. |
| Code / command / SQL injection (CWE-94, CWE-78, CWE-89) | Plugin has no database, no shell, no `eval`/`exec`, no `subprocess`, no dynamic `import` or `__import__` on caller strings. | CodeQL `security-and-quality` suite on every push/PR; Ruff Bandit `S` rules enabled on `tools/`, `provider/` and `scripts/`; manual grep-friendly 1-module source. |
| Unsafe deserialization (CWE-502) | Plugin parses no serialized payloads (`pickle`, `yaml.load`, `marshal`, `json` evaluation not used in runtime). | CodeQL and Bandit `S` rules. |
| Path traversal / arbitrary file access (CWE-22, CWE-73) | Plugin performs zero file I/O. | CodeQL; source review. |
| Hard-coded credentials or leaked secrets (CWE-798, CWE-200) | Plugin requires no credentials (`_validate_credentials` is an explicit no-op). GitHub secret scanning and push protection enabled on the repository. | `no_leaked_credentials` evidence; `.env.example` excluded from packages via `.difyignore`. |
| Cryptographic weaknesses (CWE-327) | Plugin implements no cryptography and negotiates no TLS (`N/A` for runtime crypto criteria). Release integrity uses SHA-256 digests and Sigstore attestation. | Release verification documented in README (`gh attestation verify` using Sigstore Fulcio CA / Rekor public keys via TUF from `tuf-repo-cdn.sigstore.dev`). |
| Supply-chain compromise of build / actions (CWE-829) | GitHub Actions pinned by full commit SHA; `uv sync --locked` pins Python dev dependencies with hashes; Dify plugin CLI downloaded by pinned version and verified with a pinned SHA-256; `persist-credentials: false` in release checkout. | CI runs `uv audit --locked` on every PR; Dependabot weekly updates for `uv` and `github-actions`; `scripts/verify_package.py` verifies package contents against tagged git blobs. |
| Null-pointer / type errors on bad types (CWE-476, CWE-843) | Type checks on inputs; unit tests run without `-O` so `assert` statements in tests and fuzz target remain active. | 55+ unit tests with 96% statement coverage (`fail_under = 80` gate in CI), CodeQL and Ruff static checks. |

## 6. Residual risks acknowledged

- Extractive selection can retain sensitive sentences that the caller would
  have preferred to drop, and retains any prompt-injection instructions present
  in selected source sentences. The plugin is a length guard, not a content
  sanitization filter; downstream prompts must treat tool output as untrusted
  text. This is stated in `SECURITY.md` as a non-goal.
- Sentence splitting uses deterministic heuristics, so boundary placement can
  be surprising on unusual formatting (tracked as quality issues, not
  vulnerabilities). Under aggressive budgets the emergency fallback may cut
  inside a sentence or word.
- Supply-chain integrity depends on GitHub Actions and Sigstore public services
  remaining honest and reachable at release/verification time; offline
  verification with a previously obtained trusted root reduces runtime trust
  assumptions.
