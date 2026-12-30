# Security Policy

## Security Guarantees and Non-Goals

Text Fitter runs inside the Dify plugin sandbox as a stateless, local Python
tool. Users can and cannot expect the following in terms of security:

**Guarantees the plugin is designed and tested to keep:**

- **Bounded output:** the returned `text` never exceeds the normalized
  `max_chars` (default `30000`, any non-positive or non-finite value falls back
  to the default) on every code path, including internal-error fallback.
- **No network or credential access:** the plugin makes no network calls,
  uses no credentials or API keys, and reads no environment secrets.
- **No filesystem or process side effects:** the runtime uses only string and
  math operations from the Python standard library — no file reads or writes,
  no subprocesses, no dynamic code evaluation.
- **Verbatim selection on normal paths:** selected sentences are returned as
  exact substrings of the caller's text in original order. The only characters
  the plugin ever adds are the documented `...` or `……` ellipsis markers on
  the emergency boundary hard cut.
- **No traceback leakage:** exceptions are logged to stderr by the runtime and
  returned only as a safe truncated result with `algorithm=error_truncation`;
  tracebacks never appear in the output text, variables or JSON message.

**What users cannot expect (non-goals):**

- **Not a content-safety or prompt-injection filter:** retained sentences are
  passed through unchanged. Any sensitive text or prompt-injection instruction
  inside a retained sentence remains in the output. Downstream LLM prompts must
  treat the tool output as untrusted text.
- **Not a token counter:** `max_chars` counts Python characters, not model
  tokens. The plugin cannot guarantee that a given character budget fits every
  model's tokenizer.
- **Not a defense against a compromised host:** the plugin relies on Dify's
  plugin daemon and sandbox for process isolation, CPU/memory limits and host
  security. A compromise of Dify itself is outside this plugin's guarantees.

The detailed threat model, trust boundaries and weakness countermeasures are
written up in the [Security Assurance Case](docs/assurance-case.md).

## Reporting a Vulnerability

Please report vulnerabilities privately through GitHub's private vulnerability
reporting:

<https://github.com/AlexMultiAgent/dify-plugin-text-fitter/security/advisories/new>

Do not open a public issue for a vulnerability. A public issue is visible to
everybody the moment it is filed and cannot be retracted, which takes the
disclosure timeline out of your hands. The maintainer can also be reached at
the contact address published in `manifest.yaml` (`zhangven@gmail.com`).

## What Counts as a Vulnerability

Text Fitter runs inside the Dify plugin sandbox: no network, no credentials,
Python standard library only. A report is in scope when it shows that crafted
input can break one of the guarantees the plugin makes.

- **Output contract violation** — the returned text exceeds `max_chars`, or the
  internal-error path returns more than the budget allows.
- **Information disclosure** — the plugin leaks a traceback, host file content,
  an environment variable, or any other data the caller never sent.
- **Sandbox escape** — crafted input reaches the host filesystem, the network,
  or another plugin's state.
- **Code execution** — untrusted input ends up in an `eval`, an `exec`, a
  `pickle`, a `yaml.load`, or an import path.
- **Content tampering** — the plugin rewrites, reorders, or injects text the
  caller did not send, breaking the verbatim guarantee.
- **A dependency vulnerability that is exploitable through the plugin runtime.**

Not vulnerabilities: lossy or imperfect trimming, surprising sentence
boundaries, an unexpected `algorithm` value, documentation gaps, and issues in
the Dify platform itself. Those belong in the issue tracker.

## What to Expect

- An acknowledgement of the report within 7 days.
- A triage result — confirmed, not reproducible, or out of scope — within
  30 days.
- A fix released as a new patch version, plus a GitHub Security Advisory when a
  coordinated disclosure is warranted.
- Credit in the advisory, unless you ask to stay anonymous.

We aim to publish a fix or an advisory within 90 days. If a fix needs longer,
the disclosure date is agreed with the reporter instead of being announced on
our own. Disclosure happens after the fix ships or after the advisory is
published, never before.

## Supported Versions

| Version | Supported          |
| ------- | ------------------ |
| 0.0.4   | :white_check_mark: |
| < 0.0.4 | :x:                |

Only the latest release of the `0.0.x` series receives fixes. Upgrade to the
latest release before reporting an issue against an older version.
