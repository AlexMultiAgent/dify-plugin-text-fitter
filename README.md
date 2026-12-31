# Text Fitter

[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/17040/badge)](https://www.bestpractices.dev/projects/17040)

A Dify tool plugin that ensures text fits within LLM context window limits
via intelligent extractive summarization. Supports Chinese (Simplified &
Traditional), Japanese, Korean, and English text.

> **Source**: [github.com/AlexMultiAgent/dify-plugin-text-fitter](https://github.com/AlexMultiAgent/dify-plugin-text-fitter)
>
> **Achievements**: [OpenSSF Best Practices project 17040](https://www.bestpractices.dev/projects/17040)

## Requirements

- **No API keys or credentials** — the plugin runs in-process and calls no external service.
- **No network connection** — all processing is local and in-memory.
- Dify platform (Community Edition or Cloud) 1.14.0 or later with plugin support enabled.

## Why

Locally deployed or resource-constrained LLM instances often have a smaller
effective context window than the model's official specification — due to
hardware limits (GPU VRAM), concurrency requirements, or serving parameters
like `--max-model-len`. When input text exceeds the window, the LLM fails
with a context-length error.

This plugin acts as a pre-processing guard: it measures the input, and if it
exceeds a user-configured threshold, trims it by extracting only the
highest-scoring sentences — before the text ever reaches the LLM. No API
keys, no network calls, and no external NLP dependencies.

## Installation

### From Dify Marketplace

1. In your Dify workspace, go to **Plugins** → **Marketplace**.
2. Search for **Text Fitter** and click **Install**.
3. The plugin will appear in your workflow tools as **Smart Trim**.

### Manual Installation

1. Download the `.difypkg` file from the GitHub releases page.
2. In Dify, go to **Plugins** → **Install Plugin** → **Upload Package**.
3. Upload the `.difypkg` file.

## Quick start

1. Install the plugin from Dify Marketplace (or by uploading a release
   `.difypkg`).
2. In a Dify **Workflow** (or **Chatflow**), add a **Smart Trim** node from the
   tool palette (it belongs to the **Text Fitter** plugin).
3. On the Smart Trim node, set:
   - **Input Text** (`text`): wire a long text variable from upstream, such as
     the output of a document extractor or a Start node paragraph variable.
   - **Max Chars** (`max_chars`): set `30000` (the default). Use a smaller value
     for models with smaller context windows — see
     [Choosing max_chars](#choosing-max_chars).
   - **Method** (`method`): leave `mmr` (diverse selection) for general text, or
     pick `greedy` (fastest) for very large documents.
   - **MMR Lambda (λ)** (`mmr_lambda`): leave `0.7`.
4. Connect Smart Trim's **text** output (`text` variable) to the user prompt of
   your downstream **LLM** node.
5. Run the workflow once. If the input is shorter than `max_chars`, `algorithm`
   is `passthrough` and `text` is unchanged. If it is longer, `was_trimmed` is
   `true`, `algorithm` is `mmr` (or `greedy` / `boundary_truncation` when no
   full sentence fits), and `processed_char_count` is at most `max_chars`.

To uninstall, go to **Plugins** → **Installed** in Dify, find **Text Fitter**
and remove it. No configuration data is stored outside Dify.

## Verifying a Release

Every GitHub release `.difypkg` is built from a clean checkout of its tag,
verified byte-for-byte against the tag's git blobs and cryptographically signed
via **Sigstore keyless provenance attestation** (`actions/attest-build-provenance`).
The signing key is ephemeral: it is generated per workflow run from GitHub's
OIDC token, certified by Sigstore's Fulcio CA, and discarded when the job ends,
so **no private signing key is ever stored on the release download host or on a
maintainer's computer**.

### Online verification

Using the GitHub CLI (`gh`), verify the downloaded package's signature and that
it was built from this repository:

```bash
gh attestation verify text_fitter-0.0.5.difypkg \
  --repo AlexMultiAgent/dify-plugin-text-fitter
```

### Public signing keys and offline verification

`gh attestation` verifies signatures against **Sigstore's public trust root**
(Fulcio CA certificates and Rekor transparency-log public keys), distributed
through TUF rather than stored on the release file host. You can obtain those
public keys independently of the release asset download and verify offline:

```bash
# 1. Download the attestation bundle published alongside the release asset
gh attestation download text_fitter-0.0.5.difypkg \
  --repo AlexMultiAgent/dify-plugin-text-fitter

# 2. Obtain Sigstore's public trusted root (Fulcio CA + Rekor public keys)
gh attestation trusted-root > trusted_root.jsonl
# Or obtain it directly from Sigstore's own TUF repository instead of GitHub:
# gh attestation trusted-root --tuf-url https://tuf-repo-cdn.sigstore.dev > trusted_root.jsonl

# 3. Verify the signature, digest and signer repository offline
gh attestation verify text_fitter-0.0.5.difypkg \
  --repo AlexMultiAgent/dify-plugin-text-fitter \
  --bundle sha256-*.jsonl \
  --custom-trusted-root trusted_root.jsonl
```

`sha256-*.jsonl` is the filename written by `gh attestation download` (named
after the package's SHA-256 digest). Background and key-handling details for
Sigstore's public keys are at <https://docs.sigstore.dev/> and
<https://www.sigstore.dev/>; Sigstore's TUF root metadata is published at
<https://tuf-repo-cdn.sigstore.dev/1.root.json>. You can also cross-check the
SHA-256 of the package against the `sha256:...` digest published in the release
notes (`sha256sum text_fitter-0.0.5.difypkg`).

## Usage

1. In a workflow, add the **Smart Trim** node from the tool palette.
2. Wire `text` to your upstream content source (document parser, HTTP input, etc.).
3. Set `max_chars` to a value below your LLM's effective context limit.
4. Connect the node's text output to your downstream LLM node.
5. Optionally use `was_trimmed` to branch logic (e.g., log a warning when trimming occurred).

### Choosing max_chars

`max_chars` is a character count threshold — the plugin checks `len(input)`
against it. It does not measure tokens.

As a rough guide, using the Qwen3 BBPE tokenizer (~151K vocab; Qwen3 Technical Report, 2025):

| Language | Tokens per char            | Chars fitting in 20K tokens |
| -------- | -------------------------- | --------------------------- |
| English  | ~0.25 (1 token ≈ 4 chars)  | ~80,000                     |
| Chinese  | ~0.6 (1 token ≈ 1.7 chars) | ~33,000                     |
| Japanese | ~0.8 (1 token ≈ 1.3 chars) | ~25,000                     |
| Korean   | ~0.8 (1 token ≈ 1.3 chars) | ~25,000                     |

> Token-to-character ratios vary across tokenizers (source: TokLens, ACL 2026 SRW).
> Always verify with your specific model when precise budgeting is critical.

Reserve ~80% of the context window for input text, leaving ~20% headroom for
the next LLM node's prompt templates and output generation.

## Parameters

| Parameter    | Type   | Required | Default | Description                                                                       |
| ------------ | ------ | -------- | ------- | --------------------------------------------------------------------------------- |
| `text`       | string | Yes      | —       | Input text to process                                                             |
| `max_chars`  | number | Yes      | 30000   | Character threshold; exceeding triggers trimming                                  |
| `method`     | select | No       | `mmr`   | Sentence selection: `"mmr"` (diverse) or `"greedy"` (fast)                        |
| `mmr_lambda` | select | No       | `0.7`   | MMR relevance weight. 0.0 (diversity) to 1.0 (relevance). Ignored with `"greedy"` |

## Outputs

| Output                 | Type    | Description                                                    |
| ---------------------- | ------- | -------------------------------------------------------------- |
| `text`                 | string  | The processed text (original or trimmed)                       |
| `original_char_count`  | number  | Character count of the original input text                     |
| `processed_char_count` | number  | Character count of the output text                             |
| `was_trimmed`          | boolean | Whether the text was trimmed                                   |
| `compression_ratio`    | number  | Compression ratio (original / processed). 1.0 when not trimmed |
| `algorithm`            | string  | Algorithm actually used. See [Algorithm](#algorithm)           |

## Language Support

The plugin ships translations for four locales:

| Locale    | Language            |
| --------- | ------------------- |
| `en_US`   | English             |
| `zh_Hans` | Simplified Chinese  |
| `zh_Hant` | Traditional Chinese |
| `ja_JP`   | Japanese            |

All parameter labels, descriptions, and option values are translated across
those locales.

Dify renders three of them today. The plugin manifest format carries
`en_US`, `zh_Hans`, `ja_JP` and `pt_BR` only, so the `zh_Hant` strings fall
back to English in the Dify interface, and Portuguese falls back to English
because no `pt_BR` translation is shipped. The `zh_Hant` strings stay in the
plugin files and take effect if Dify adds the locale.

Text processing handles Chinese, Japanese, Korean, and English, with
CJK- and Hangul-aware sentence splitting and abbreviation protection.
Korean processing needs no interface locale: interface translation and text
processing are independent, and the manifest locale set is unchanged.

## Effectiveness & Boundaries

This plugin is not a replacement for LLM summarization. It selects source
spans from the original text using extractive summarization, preserving their
original punctuation, whitespace, and line boundaries. It never rewrites or
paraphrases selected text.

### When It Works Well

- **Structured documents** (reports, papers, contracts) where key points are concentrated in topic sentences
- **Dialogue / transcripts** — removing filler and repeated ideas
- **Moderate compression** — enough budget for main points across different sections

### When It Doesn't

- **Narrative / creative text** — information is spread across descriptions
- **Aggressive compression** — any extractive method will lose significant content
- **When you need synthesis** — this tool selects sentences; it cannot merge or rephrase them

## Algorithm

This plugin uses **extractive summarization** — Python standard library only,
no external NLP dependencies. Sentence selection returns original source spans.
If no complete sentence fits the budget, the documented boundary-aware fallback
may cut at punctuation, whitespace, or a hard boundary.

```text
Input text → Sentence Split → Score → Select → Reorder by position → Output
```

See [Architecture](https://github.com/AlexMultiAgent/dify-plugin-text-fitter/blob/main/docs/architecture.md)
for the component map, detailed algorithm flow, failure handling, and
performance guarantees.

### Sentence Segmentation

Regex-based sentence splitting aware of CJK, Japanese, Korean, and English
punctuation conventions, quoted sentence endings, initialisms (`U.S.`),
personal initials (`John F. Kennedy`), and common abbreviations.

| Language | Sentence-ending markers                                                       |
| -------- | ----------------------------------------------------------------------------- |
| Chinese  | `。！？`                                                                      |
| Japanese | `。！？」』`                                                                  |
| Korean   | `. ! ?` followed by whitespace and Hangul                                     |
| English  | `. ! ?` followed by whitespace and an uppercase letter, digit, CJK, or Hangul |

### Sentence Scoring

```text
score = 0.3 × position + 0.5 × keyword_density + 0.2 × length
```

- **Position (0.3):** Intro (first 20%) and conclusion (last 10%) weighted higher.
- **Keyword Density (0.5):** Normalized TF-IDF. Rare tokens get higher weight.
- **Length (0.2):** Penalizes very short (< 10 chars) and very long (> 200 chars) sentences.

### Sentence Selection

Two strategies via the `method` parameter:

**Greedy** — Sort sentences by score descending, pick top ones until the
character budget is exhausted. O(n log n).

**MMR (Maximal Marginal Relevance)** — Iteratively selects sentences that
maximize:

```text
MMR = λ × relevance_score + (1 - λ) × (1 − max_token_overlap_with_selected)
```

where λ (`mmr_lambda`) controls the relevance–diversity trade-off:

- λ = 1.0 → pure relevance (same as Greedy)
- λ = 0.7 → moderately favors relevance (default)
- λ = 0.0 → pure diversity (maximum topical variation)

Diversity is measured as token overlap (Jaccard-like) between candidate and
already-selected sentences, updated incrementally per round: O(k × n) overlap
queries overall, each a C-level bitmask intersection over the shared token
vocabulary (with a set-based fallback when the masks would exceed the memory
budget).

The `algorithm` output variable records which variant was actually used:

| `algorithm` value     | Trigger                            | Behavior                                               |
| --------------------- | ---------------------------------- | ------------------------------------------------------ |
| `passthrough`         | text ≤ max_chars                   | No processing; return original text                    |
| `greedy`              | method = `"greedy"`                | Pure score-ranked selection                            |
| `mmr`                 | method = `"mmr"`, ≤ 5000 sentences | Full MMR on all sentences                              |
| `mmr_prefilter`       | method = `"mmr"`, > 5000 sentences | Pre-filter to top 5000, then MMR, then fill the budget |
| `boundary_truncation` | emergency fallback                 | No sentence fits budget; cut at sentence/word boundary |
| `error_truncation`    | internal error fallback            | Guarantee the output stays within `max_chars`          |

### Reordering & Fallback

Selected sentences are re-sorted by original document order for coherent
output. If no sentence fits within `max_chars`, a boundary-aware fallback
truncates at sentence-ending punctuation → whitespace → hard cut with
ellipsis.

### Complexity

| Metric          | Value                                                                                                                  |
| --------------- | ---------------------------------------------------------------------------------------------------------------------- |
| Worst-case time | O(k × n) overlap queries for MMR (n ≤ 5000 candidates, each query a token-bitmask intersection), O(n log n) for Greedy |
| Space           | O(n)                                                                                                                   |
| Dependencies    | None (Python stdlib only)                                                                                              |

## Privacy

This plugin processes all text locally. No data is transmitted to external
servers, APIs, or third-party services. See
[PRIVACY.md](https://github.com/AlexMultiAgent/dify-plugin-text-fitter/blob/main/PRIVACY.md)
for details. What security properties users can and cannot expect are stated
in [SECURITY.md](https://github.com/AlexMultiAgent/dify-plugin-text-fitter/blob/main/SECURITY.md#security-guarantees-and-non-goals),
and the security argument is in the
[Security Assurance Case](https://github.com/AlexMultiAgent/dify-plugin-text-fitter/blob/main/docs/assurance-case.md).

## Changelog

### 0.0.5

- **Input validation hardening:** non-finite `mmr_lambda` values (`NaN`,
  `inf`, `-inf`) now fall back to the default `0.7` instead of propagating
  `NaN` into MMR scores, and non-string `text` inputs are treated as empty text
  on the normal code path rather than raising inside `len()`.
- **Strict lint and coverage gates:** Ruff now runs with an explicit expanded
  rule set including security (`S`) and bugbear (`B`) rules configured in
  `pyproject.toml`, and CI enforces at least 80% statement coverage on
  `tools/` and `provider/` via `coverage` (currently 96%).
- **Refreshed plugin icon:** the icon now frames the text lines with a window
  boundary bracket and carries an accessible `<title>`; the previous icon is
  archived at `docs/assets/icon-0.0.4.svg`.
- **Governance, conduct, roadmap and assurance documentation:** added
  `GOVERNANCE.md`, `CODE_OF_CONDUCT.md`, `docs/roadmap.md` and
  `docs/assurance-case.md`, plus explicit security guarantees and release
  verification instructions.

### 0.0.4

- **MMR is much faster on large documents.** Overlap queries now use
  per-sentence token bitmasks with multiplicity-aware levels instead of a
  Python-level ratio for every candidate and round. The 5000-sentence
  candidate cap is unchanged, so documents of up to 5000 sentences still get
  full MMR. With the default 30000-character budget, a 2000-sentence Chinese
  document drops from roughly 13–28 s to about 1–2 s, and a 5000-sentence
  English document with a near-full budget drops from over 185 s to a few
  seconds.
- **Non-finite `max_chars` values no longer crash the tool.** `inf` and
  `-inf` now fall back to the default budget instead of raising
  `OverflowError` inside the error handler.
- **Documentation consistency:** `SECURITY.md` tracks the latest supported
  release, and the `.bestpractices.json` maintenance justification no longer
  claims releases are within two weeks.
- **CI smoke-tests the built package.** A new `Package smoke` job builds the
  `.difypkg`, verifies it against the source tree and loads it through the
  official Dify plugin CLI, invoking `smart_trim` for passthrough, greedy
  English trimming and MMR Chinese trimming. The job runs on Linux because the
  CLI's local runtime uses a POSIX virtual environment; the smoke script's
  validation logic is covered by the unit tests.

### 0.0.3

- **MMR no longer throws away most of a large document.** The pre-filter that
  bounds the MMR loop also made every sentence outside the candidate pool
  ineligible for selection, so a document of more than 5000 sentences came back
  capped at the pool — with a budget of 1,000,000 characters, MMR returned
  115,552 where greedy returned 999,998. The sentences the pre-filter leaves out
  are now added back in score order until the budget is full.
- **Whitespace between sentences is kept.** A chunk that was only whitespace was
  skipped while splitting, so the selected spans did not add up to the text the
  caller sent — `A.\n \nB.` came back as `A.\nB.`. The whitespace now travels
  with the span in front of it, and the spans concatenate back into the input.
- **The release workflow cuts from the tag it was given.** A manual run is
  dispatched from a branch, so the tag check compared the tag with the branch
  name and failed the job.
- **Packaging hygiene:** `pyproject.toml` no longer ships in the package, and
  the files that do ship are checked out with LF endings on every platform, so
  a package built on Windows matches the committed source.
- **Lint and documentation consistency:** every workflow and the README lint
  `scripts/`, the required status checks are named as they actually appear in
  the branch protection settings, and the abbreviation pattern no longer
  changes from process to process.

### 0.0.2

- **Selected text is now returned verbatim.** The previous release rewrote the
  input while splitting it — inserting newlines after sentence-ending
  punctuation and stripping whitespace. Sentences are now located by offset, so
  punctuation, spacing, and line boundaries are preserved exactly.
- **Sentence segmentation covers more cases**: closing quotes and brackets,
  initialisms (`U.S.`), personal initials (`John F. Kennedy`), decimal numbers
  (`3.14`), and CRLF line endings.
- **The internal-error fallback honours `max_chars`** instead of returning the
  untrimmed input, and no longer exposes the traceback as an `error` output
  variable.
- **`algorithm` reports one additional outcome**: `error_truncation`.
- **Localization fixes** for the Simplified Chinese, Traditional Chinese, and
  Japanese labels.
- **Packaging hygiene**: development files (`.env.example`, test caches) are no
  longer shipped inside the plugin package.

## Development

```bash
uv sync --locked --group dev
uv run python -m unittest discover -s tests -v
# CI statement-coverage gate (>= 80% on tools/ and provider/):
uv run coverage run -m unittest discover -s tests -v
uv run coverage report
uv run ruff check main.py provider tools tests scripts
uv run ruff format --check main.py provider tools tests scripts
uv audit --locked
dify plugin package . -o dist/text_fitter-0.0.5.difypkg
```

The output contract -- "the tool never returns more than `max_chars`
characters, on every path" -- is covered by the unit tests and attacked
with random input by a fuzz target:

```bash
# Linux only: Atheris bundles libFuzzer and ships no Windows/macOS wheel.
uv run --group fuzz python -m tests.fuzz_smart_trim -max_total_time=60
```

The package itself is smoke-tested through the official Dify plugin CLI:

```bash
# Linux only: the CLI's local runtime creates .venv/bin/python.
python scripts/smoke_package.py dist/text_fitter-0.0.5.difypkg
```

New functionality comes with tests. Formal test policy: **tests MUST be added
to the automated test suite (`tests/`) for every major new functionality**, and
run-time bug fixes come with regression tests. Behaviour changes are covered by
a case in `tests/test_smart_trim.py`, the output contract is covered by the fuzz
target, and the package smoke script's validation logic is covered by
`tests/test_smoke_package.py`. `CI` runs the unit tests with the coverage gate,
the linter, the dependency audit, the fuzz target and the package smoke test on
every pull request; branch protection requires the `test` and `Analyze (python)`
checks before a merge.

## Contributing

Changes reach `main` through a pull request. `main` is protected: the pull
request has to pass the `CI` and `CodeQL` workflows (their status checks are
named `test` and `Analyze (python)`), the branch has to be up to date, and one
approving review is required before the pull request can be merged.

Contributors must follow the project's coding standards and accept its
Developer Certificate of Origin (DCO) sign-off process (`git commit -s`):

- Governance, roles, coding standards, inline-exception rules and the DCO text:
  [GOVERNANCE.md](https://github.com/AlexMultiAgent/dify-plugin-text-fitter/blob/main/GOVERNANCE.md)
- Community conduct: [CODE_OF_CONDUCT.md](https://github.com/AlexMultiAgent/dify-plugin-text-fitter/blob/main/CODE_OF_CONDUCT.md)
- Project direction (what we will and will not build):
  [docs/roadmap.md](https://github.com/AlexMultiAgent/dify-plugin-text-fitter/blob/main/docs/roadmap.md)

The project is maintained by a single maintainer, so the review requirement
is not enforced against administrators -- otherwise a one-person project
could never merge anything. The maintainer still reviews every change
before merging it, and the CI and CodeQL checks are not bypassable. External
contributions are welcome; open a pull request and it will be reviewed
before it lands.

## Support

GitHub profile: <https://github.com/AlexMultiAgent>

GitHub Issues: <https://github.com/AlexMultiAgent/dify-plugin-text-fitter/issues>

## License

[MIT](https://github.com/AlexMultiAgent/dify-plugin-text-fitter/blob/main/LICENSE)
