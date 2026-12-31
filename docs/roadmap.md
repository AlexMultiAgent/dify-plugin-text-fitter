# Roadmap

This document describes what Text Fitter intends to do — and deliberately not
do — over the next twelve months (January–December 2027). It is a direction
statement, not a delivery guarantee: dates and scope may adjust to user
feedback and to changes in the Dify plugin platform.

## Intends to do

1. **Keep the core guarantees intact on `0.0.x` patch releases.** Maintain the
   contract that output length never exceeds the normalized `max_chars`, that
   selected sentences are returned as verbatim source spans, and that a single
   JSON message plus the six documented output variables are emitted. Bug fixes
   continue to ship in the `0.0.x` series with regression tests.
2. **Maintain and improve segmentation for Chinese, Japanese, Korean and English.**
   Refine handling of punctuation, quotes, abbreviations and mixed-script
   input where concrete cases are reported, without rewriting caller text.
3. **Sustain performance bounds for large inputs.** Keep MMR bounded through
   candidate caps and incremental overlap tracking, and keep the regression
   tests and package smoke test exercising those paths.
4. **Security and dependency hygiene.** Keep weekly Dependabot updates, CodeQL
   (`security-and-quality`), `uv audit --locked`, Ruff's security rule families
   and the Atheris fuzz target green; merge security fixes promptly; keep
   release artifacts attested with Sigstore provenance. Maintain OpenSSF Best
   Practices Silver-level documentation, governance and coverage gates (80%
   minimum statement coverage on `tools/` and `provider/`, currently ~96%).
5. **Track Dify platform and locale support.** Keep the plugin compatible with
   supported Dify versions (`minimum_dify_version` in `manifest.yaml`). If Dify
   adds new manifest locale keys (such as `zh_Hant` or `pt_BR`), enable the
   corresponding translations that are already prepared or contributed.

## Intends not to do

1. **No LLM-based rewriting or paraphrasing inside the plugin.** The plugin
   remains extractive: it selects original spans. Users who need abstractive
   summaries should call an LLM node in their workflow.
2. **No network calls, telemetry, credentials or external API keys.** Text is
   processed in-process and in memory. No hosted service backend will be added
   to the plugin.
3. **No bundled machine-learning models or heavy NLP dependencies.** The
   runtime stays Python standard library only (plus the Dify plugin SDK that
   the platform already provides), keeping the `.difypkg` small and auditable.
4. **No silent break of the public interface in the `0.0.x` series.** Existing
   parameter names (`text`, `max_chars`, `method`, `mmr_lambda`) and output
   variable names stay compatible. Breaking changes, if ever warranted, would
   be discussed in advance and versioned explicitly rather than slipped into a
   patch release.
5. **No token-count guarantee without model tokenizers.** `max_chars` is a
   character budget. The plugin will not download tokenizer vocabularies or
   claim exact token counts for arbitrary LLMs.
