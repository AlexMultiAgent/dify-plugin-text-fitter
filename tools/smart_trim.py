import math
import re
from collections import Counter
from collections.abc import Generator
from typing import Any

from dify_plugin import Tool
from dify_plugin.entities.tool import ToolInvokeMessage


def _normalise_max_chars(value: Any, default: int = 30000) -> int:
    try:
        max_chars = int(value)
    except (TypeError, ValueError, OverflowError):
        return default
    return max_chars if max_chars > 0 else default


class SmartTrimTool(Tool):
    def _yield_outputs(
        self,
        text: str,
        original_length: int,
        processed_length: int,
        was_trimmed: bool,
        algorithm: str,
    ) -> Generator[ToolInvokeMessage, None, None]:
        ratio = (
            1.0 if original_length == 0 else original_length / max(processed_length, 1)
        )
        compression_ratio = round(ratio, 4)
        yield self.create_text_message(text)
        yield self.create_variable_message("original_char_count", original_length)
        yield self.create_variable_message("processed_char_count", processed_length)
        yield self.create_variable_message("compression_ratio", compression_ratio)
        yield self.create_variable_message("was_trimmed", was_trimmed)
        yield self.create_variable_message("algorithm", algorithm)
        yield self.create_json_message(
            {
                "text": text,
                "original_char_count": original_length,
                "processed_char_count": processed_length,
                "compression_ratio": compression_ratio,
                "was_trimmed": was_trimmed,
                "algorithm": algorithm,
            }
        )

    def _invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        try:
            yield from self._do_invoke(tool_parameters)
        # The fallback must cover any processing failure to enforce max_chars.
        except Exception:  # noqa: BLE001
            import sys
            import traceback

            traceback.print_exc(file=sys.stderr)
            raw_text = tool_parameters.get("text")
            fallback_text = raw_text if isinstance(raw_text, str) else ""
            fallback_len = len(fallback_text)
            max_chars = _normalise_max_chars(tool_parameters.get("max_chars"))
            safe_text = _boundary_aware_truncate(fallback_text, max_chars)
            yield from self._yield_outputs(
                text=safe_text,
                original_length=fallback_len,
                processed_length=len(safe_text),
                was_trimmed=fallback_len > len(safe_text),
                algorithm="error_truncation",
            )

    def _do_invoke(
        self, tool_parameters: dict[str, Any]
    ) -> Generator[ToolInvokeMessage, None, None]:
        raw_text = tool_parameters.get("text")
        text = raw_text if isinstance(raw_text, str) else ""
        max_chars = _normalise_max_chars(tool_parameters.get("max_chars"))

        method = tool_parameters.get("method", "mmr")
        if method not in ("greedy", "mmr"):
            method = "mmr"
        try:
            diversity = float(tool_parameters.get("mmr_lambda", 0.7))
        except (TypeError, ValueError):
            diversity = 0.7
        if not math.isfinite(diversity):
            diversity = 0.7
        elif diversity < 0.0:
            diversity = 0.0
        elif diversity > 1.0:
            diversity = 1.0

        original_length = len(text)

        if original_length <= max_chars:
            yield from self._yield_outputs(
                text=text,
                original_length=original_length,
                processed_length=original_length,
                was_trimmed=False,
                algorithm="passthrough",
            )
            return

        processed_text, algorithm = _extract_key_sentences(
            text,
            max_chars,
            method=method,
            diversity=diversity,
        )
        processed_length = len(processed_text)

        yield from self._yield_outputs(
            text=processed_text,
            original_length=original_length,
            processed_length=processed_length,
            was_trimmed=True,
            algorithm=algorithm,
        )


# Maximum number of sentences to run MMR on directly. For larger documents,
# candidates are pre-filtered to this cap by score before MMR selection.
# MMR compares every remaining candidate with the newly selected sentence
# each round, so the candidate count bounds the work even when the budget
# selects almost every sentence.
_MMR_FULL_LIMIT = 5000

# Pre-filter target size: when the document exceeds _MMR_FULL_LIMIT
# sentences, only the top-scoring _MMR_CANDIDATE_CAP candidates are
# passed to MMR.  This bounds the MMR inner loop to a fixed budget
# regardless of input size.
#
# The pre-filter only bounds the MMR loop; it must not bound the output.
# The sentences it leaves out are added back by _fill_remaining_budget,
# so a large document still yields as much text as the caller asked for.
_MMR_CANDIDATE_CAP = 5000

# Memory budget for the per-sentence token bitmasks used by MMR's overlap
# tracking. When the vocabulary shared by the candidates is so large that
# the masks would exceed it, _mmr_select falls back to set intersections.
_MMR_MASK_MEMORY_BUDGET = 32 * 1024 * 1024

# Common English abbreviations that should NOT be treated as sentence boundaries.
# A tuple, not a set: the list is joined into a regular expression, and a set
# would give the alternation a different order in every process.
_ABBREVIATIONS = (
    "mr",
    "mrs",
    "ms",
    "dr",
    "prof",
    "sr",
    "jr",
    "st",
    "ave",
    "blvd",
    "inc",
    "corp",
    "ltd",
    "co",
    "etc",
    "vs",
    "viz",
    "ie",
    "eg",
    "apt",
    "dept",
    "div",
    "est",
    "gov",
    "mil",
    "op",
    "ord",
    "pvt",
    "rep",
    "sen",
    "sgt",
    "capt",
    "cmdr",
    "lt",
    "col",
    "gen",
    "rev",
    "hon",
    "pres",
    "vp",
    "ceo",
    "cfo",
    "coo",
    "ct",
    "fig",
    "eq",
    "approx",
    "esp",
)


def _is_cjk_char(c: str) -> bool:
    """Return True if *c* is a CJK ideograph, kana, or Hangul character."""
    cp = ord(c)
    return (
        0x4E00 <= cp <= 0x9FFF
        or 0x3400 <= cp <= 0x4DBF
        or 0xF900 <= cp <= 0xFAFF
        or 0x20000 <= cp <= 0x2EBEF
        or 0x3040 <= cp <= 0x309F
        or 0x30A0 <= cp <= 0x30FF
        or 0xFF65 <= cp <= 0xFF9F
        or 0xAC00 <= cp <= 0xD7A3
        or 0x1100 <= cp <= 0x11FF
        or 0x3130 <= cp <= 0x318F
        or 0xA960 <= cp <= 0xA97F
        or 0xD7B0 <= cp <= 0xD7FF
        or 0xFFA0 <= cp <= 0xFFDC
    )


# Characters that can start a sentence after `. ! ?` + whitespace: ASCII
# letters/digits, CJK ideographs, Japanese kana and Hangul.
_SENTENCE_START_CLASS = (
    r"A-Z0-9\u4E00-\u9FFF\u3040-\u309F\u30A0-\u30FF"
    r"\uAC00-\uD7A3\u1100-\u11FF\u3130-\u318F"
    r"\uA960-\uA97F\uD7B0-\uD7FF\uFFA0-\uFFDC"
)


# Pre-compiled abbreviation protection regexes — compiled once at import time
# rather than on every _split_sentences call.
_ABBREV_PATTERN = re.compile(
    r"\b(" + "|".join(_ABBREVIATIONS) + rf")\.\s+(?=[{_SENTENCE_START_CLASS}])",
    re.IGNORECASE,
)

_INITIALISM_PATTERN = re.compile(r"(?<![A-Za-z0-9])(?:[A-Za-z]\.){2,}")
_MIDDLE_INITIAL_PATTERN = re.compile(r"(\b[A-Z][a-z]+\s)([A-Z])\.(?=\s+[A-Z][a-z]+)")

_CLOSING_PUNCTUATION = "\"'”’」』）)]}】》〉〕］｝"
_CJK_SENTENCE_END_PATTERN = re.compile(
    rf"[。！？…]+[{re.escape(_CLOSING_PUNCTUATION)}]*\s*"
)
_ENGLISH_SENTENCE_END_PATTERN = re.compile(
    rf"[.!?]+[{re.escape(_CLOSING_PUNCTUATION)}]*(?:\s+)"
    rf"(?=[{_SENTENCE_START_CLASS}])"
)
_NEWLINE_BOUNDARY_PATTERN = re.compile(r"\r?\n+")


def _extract_key_sentences(
    text: str,
    max_chars: int,
    method: str = "greedy",
    diversity: float = 0.7,
) -> tuple[str, str]:
    """Extract the most important sentences from text to fit within max_chars.

    Supports Chinese, Japanese, Korean, and English text.

    Algorithm overview (see README for full details):
    1. Segment text into sentences (CJK + Japanese + Korean + English
       punctuation aware)
    2. Score each sentence by position, keyword density, and length
    3. Select top-scoring sentences (greedy or MMR diversity-aware)
    4. Reorder selected sentences by original position for coherence
    5. If no sentence fits the budget, fall back to boundary-aware truncation

    Returns:
        (processed_text, algorithm_name) where algorithm_name is one of
        "greedy", "mmr", "mmr_prefilter", or "boundary_truncation".
    """
    sentences = _split_sentences(text)
    if not sentences:
        return _boundary_aware_truncate(text, max_chars), "boundary_truncation"

    total_sentences = len(sentences)
    scores, sentence_tokens = _score_sentences(sentences, total_sentences)

    if method == "greedy":
        selected_indices = _greedy_select(sentences, scores, max_chars)
        algorithm = "greedy"
    else:
        if len(sentences) > _MMR_FULL_LIMIT:
            # Pre-filter to a fixed-size candidate pool before MMR.
            # The pre-filter uses the same scores, so only the
            # diversity penalty is computed on the reduced set.
            ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)
            kept = {i for i, _ in ranked[:_MMR_CANDIDATE_CAP]}
            filtered_sentences = [s for i, s in enumerate(sentences) if i in kept]
            filtered_scores = [s for i, s in enumerate(scores) if i in kept]
            filtered_tokens = [t for i, t in enumerate(sentence_tokens) if i in kept]
            selected_indices = _mmr_select(
                filtered_sentences,
                filtered_scores,
                filtered_tokens,
                max_chars,
                diversity,
            )
            if selected_indices:
                # Map back to original indices for position-based reordering
                kept_list = sorted(kept)
                selected_indices = [kept_list[i] for i in selected_indices]
            # The pre-filter limited which sentences MMR could choose from,
            # not how much text the tool may return. Complete the result with
            # the best sentences the pre-filter left out.
            selected_indices = _fill_remaining_budget(
                sentences,
                scores,
                selected_indices,
                max_chars,
            )
            algorithm = "mmr_prefilter"
        else:
            selected_indices = _mmr_select(
                sentences,
                scores,
                sentence_tokens,
                max_chars,
                diversity,
            )
            algorithm = "mmr"

    if not selected_indices:
        return _boundary_aware_truncate(text, max_chars), "boundary_truncation"

    selected_indices.sort()
    return "".join(sentences[i] for i in selected_indices), algorithm


def _greedy_select(
    sentences: list[str],
    scores: list[float],
    max_chars: int,
) -> list[int]:
    """Select sentences by simple greedy top-score order (O(n log n)).

    Fast path for when diversity is not required. Sentences are sorted by
    score descending and added until the character budget is exhausted.
    """
    ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)
    selected_indices: list[int] = []
    total_chars = 0
    for idx, _score in ranked:
        sent_len = len(sentences[idx])
        if total_chars + sent_len > max_chars:
            continue
        selected_indices.append(idx)
        total_chars += sent_len
    return selected_indices


def _build_overlap_index(
    sentence_tokens: list[list[str]],
) -> tuple[bool, list[int], list[tuple[int, ...]], list[set[str]], list[int]]:
    """Precompute the data MMR needs to measure token overlap.

    Overlap is the fraction of a candidate's tokens that appear in the newly
    selected sentence, counting repeated tokens once per occurrence. When the
    vocabulary shared by at least two candidates is small enough, each
    sentence gets a Python-int bitmask (one bit per shared token), so an
    overlap query is a handful of C-level bit operations. Otherwise the
    function falls back to set intersections.

    Returns (use_masks, masks, levels, token_sets, token_counts). The masks
    and levels are populated when use_masks is True, token_sets otherwise.
    """
    token_counts = [len(tokens) for tokens in sentence_tokens]
    document_frequency: Counter = Counter()
    for tokens in sentence_tokens:
        document_frequency.update(set(tokens))

    # A token that appears in only one candidate can never overlap with
    # another candidate, so it needs no bit in the masks.
    shared_tokens = [t for t, count in document_frequency.items() if count >= 2]
    mask_bytes = (len(shared_tokens) + 7) // 8
    if (
        shared_tokens
        and len(sentence_tokens) * mask_bytes * 2 > _MMR_MASK_MEMORY_BUDGET
    ):
        token_sets = [set(tokens) for tokens in sentence_tokens]
        return False, [], [], token_sets, token_counts

    if not shared_tokens:
        # Every token is unique to its sentence, so all overlaps are zero.
        empty_levels: list[tuple[int, ...]] = [() for _ in sentence_tokens]
        return True, [0] * len(sentence_tokens), empty_levels, [], token_counts

    bit_index = {token: index for index, token in enumerate(shared_tokens)}
    masks: list[int] = []
    levels: list[tuple[int, ...]] = []
    for tokens in sentence_tokens:
        counts = Counter(t for t in tokens if t in bit_index)
        if not counts:
            masks.append(0)
            levels.append(())
            continue
        full_mask = 0
        for token in counts:
            full_mask |= 1 << bit_index[token]
        masks.append(full_mask)
        max_count = max(counts.values())
        if max_count == 1:
            levels.append((full_mask,))
            continue
        # A token repeated k times contributes k to the overlap count.
        # Bitmask r holds tokens repeated at least r times, so the weighted
        # count is the sum of the intersections with those masks.
        level_masks: list[int] = []
        for level in range(1, max_count + 1):
            level_mask = 0
            for token, count in counts.items():
                if count >= level:
                    level_mask |= 1 << bit_index[token]
            level_masks.append(level_mask)
        levels.append(tuple(level_masks))
    return True, masks, levels, [], token_counts


def _mmr_select(
    sentences: list[str],
    scores: list[float],
    sentence_tokens: list[list[str]],
    max_chars: int,
    lambda_mmr: float = 0.7,
) -> list[int]:
    """Select sentences using Maximal Marginal Relevance (MMR).

    Balances relevance (high score) with diversity (low overlap with
    already-selected sentences). Tracks per-candidate max_overlap incrementally
    so each selection round visits every remaining candidate once. Overlap
    queries use precomputed token bitmasks (or set intersections when the
    shared vocabulary is too large for the mask budget), yielding O(n) work
    per selected sentence.
    """
    n = len(sentences)
    use_masks, masks, overlap_levels, token_sets, token_counts = _build_overlap_index(
        sentence_tokens
    )
    inv_lambda = 1.0 - lambda_mmr

    selected_indices: list[int] = []
    total_chars = 0
    remaining: dict[int, float] = {}
    max_overlap: list[float] = [0.0] * n

    for i, sent in enumerate(sentences):
        if len(sent) <= max_chars:
            remaining[i] = lambda_mmr * scores[i] + inv_lambda * 1.0

    while remaining:
        # Pick the candidate with the highest current MMR score
        best_idx = max(remaining, key=remaining.get)
        sent_len = len(sentences[best_idx])

        if total_chars + sent_len > max_chars:
            del remaining[best_idx]
            continue

        selected_indices.append(best_idx)
        total_chars += sent_len
        del remaining[best_idx]

        if use_masks:
            newly_selected_mask = masks[best_idx]
            if inv_lambda == 0.0 or not newly_selected_mask:
                continue
            # Update the diversity penalty incrementally, comparing only with
            # the newly-selected sentence. The dict size does not change while
            # values are updated, so direct iteration is safe.
            for idx in remaining:
                levels = overlap_levels[idx]
                if not levels:
                    continue
                shared = 0
                for level_mask in levels:
                    shared += (level_mask & newly_selected_mask).bit_count()
                overlap = shared / token_counts[idx]
                if overlap > max_overlap[idx]:
                    max_overlap[idx] = overlap
                    remaining[idx] = lambda_mmr * scores[idx] + inv_lambda * (
                        1.0 - overlap
                    )
        else:
            newly_selected_set = token_sets[best_idx]
            if inv_lambda == 0.0 or not newly_selected_set:
                continue
            for idx in remaining:
                overlap = _token_overlap_ratio(sentence_tokens[idx], newly_selected_set)
                if overlap > max_overlap[idx]:
                    max_overlap[idx] = overlap
                    remaining[idx] = lambda_mmr * scores[idx] + inv_lambda * (
                        1.0 - overlap
                    )

    return selected_indices


def _fill_remaining_budget(
    sentences: list[str],
    scores: list[float],
    selected_indices: list[int],
    max_chars: int,
) -> list[int]:
    """Complete the selection with the best sentences that are still unused.

    The MMR pre-filter makes only the top _MMR_CANDIDATE_CAP sentences
    eligible for selection. That bounds the MMR loop, but without this step
    it also caps the output: on a large document the tool would return the
    candidate pool and drop the rest of the document even when the budget
    had room for it.

    The remaining budget is filled with the highest-scoring unselected
    sentences, in the same way the greedy selection does.
    """
    used = sum(len(sentences[i]) for i in selected_indices)
    if used >= max_chars:
        return selected_indices

    chosen = set(selected_indices)
    ranked = sorted(
        (i for i in range(len(sentences)) if i not in chosen),
        key=lambda i: scores[i],
        reverse=True,
    )
    for idx in ranked:
        sent_len = len(sentences[idx])
        if used + sent_len > max_chars:
            continue
        selected_indices.append(idx)
        used += sent_len
        if used >= max_chars:
            break
    return selected_indices


def _token_overlap_ratio(tokens_a: list[str], tokens_b: set[str]) -> float:
    """Compute the ratio of tokens in a that also appear in b.

    Used as a similarity measure for MMR diversity penalty.
    Returns 0.0 if tokens_a is empty.
    """
    if not tokens_a:
        return 0.0
    overlap = sum(1 for t in tokens_a if t in tokens_b)
    return overlap / len(tokens_a)


def _boundary_aware_truncate(text: str, max_chars: int) -> str:
    """Truncate text at the best available boundary within max_chars.

    Tries to find the last sentence-ending punctuation (CJK or English)
    within the budget. Falls back to the last whitespace boundary.
    Last resort: hard truncation with ellipsis indicator.
    """
    if len(text) <= max_chars:
        return text

    chunk = text[:max_chars]

    # Try to truncate at the last sentence-ending punctuation
    last_punct = -1
    for punct in ["。", "！", "？", ".", "!", "?"]:
        pos = chunk.rfind(punct)
        last_punct = max(last_punct, pos)

    if last_punct > max_chars * 0.5:
        # Keep at least 50% of the budget — don't truncate too aggressively
        return text[: last_punct + 1]

    # Try whitespace boundary
    last_space = chunk.rfind(" ")
    if last_space > max_chars * 0.5:
        return text[:last_space]

    # Hard truncation with ellipsis (guard against implausibly small max_chars)
    if max_chars < 4:
        return text[:max_chars]
    is_cjk = any(_is_cjk_char(c) for c in text[:max_chars])
    ellipsis = "……" if is_cjk else "..."
    return text[: max_chars - len(ellipsis)] + ellipsis


def _split_sentences(text: str) -> list[str]:
    """Split text into sentences supporting CJK, Japanese, Korean, and English.

    Handles edge cases: decimal numbers (3.14), abbreviations (Mr.),
    ellipsis (... / ……), and CJK punctuation variants.
    """
    # Protect periods in a same-length copy so boundary offsets still map
    # directly to the original text.
    protected = _INITIALISM_PATTERN.sub(
        lambda match: match.group(0).replace(".", "\x00"), text
    )
    protected = _MIDDLE_INITIAL_PATTERN.sub(
        lambda match: match.group(1) + match.group(2) + "\x00",
        protected,
    )
    protected = _ABBREV_PATTERN.sub(
        lambda match: match.group(0).replace(".", "\x00"),
        protected,
    )

    boundary_ends = {
        match.end()
        for pattern in (
            _CJK_SENTENCE_END_PATTERN,
            _ENGLISH_SENTENCE_END_PATTERN,
            _NEWLINE_BOUNDARY_PATTERN,
        )
        for match in pattern.finditer(protected)
    }

    # The spans are built as lists of parts and joined once at the end: a
    # whitespace chunk is attached to the span in front of it, and appending
    # to a growing string would make the split quadratic.
    spans: list[list[str]] = []
    leading: list[str] = []
    start = 0
    for end in sorted(boundary_ends | {len(text)}):
        chunk = text[start:end]
        start = end
        if chunk.strip():
            spans.append([chunk])
        elif spans:
            # Whitespace between two boundaries belongs to the text it
            # separates. Dropping it would rewrite the input, so it is
            # attached to the span in front of it.
            spans[-1].append(chunk)
        else:
            # Leading whitespace has no span in front of it yet.
            leading.append(chunk)
    if leading and spans:
        spans[0] = leading + spans[0]
    return ["".join(parts) for parts in spans]


def _score_sentences(
    sentences: list[str], total_count: int
) -> tuple[list[float], list[list[str]]]:
    """Score each sentence and return scores together with cached token lists.

    Tokenization is done once here — results are reused by the selection
    phase (greedy or MMR), avoiding redundant re-tokenization.
    """
    sentence_tokens = [_tokenize(s) for s in sentences]
    df_counter = _build_df_counter(sentence_tokens)
    scores = []
    for i, (sent, tokens) in enumerate(zip(sentences, sentence_tokens, strict=True)):
        position_score = _position_score(i, total_count)
        keyword_score = _keyword_density_score(tokens, df_counter, total_count)
        length_score = _length_score(sent)
        composite = 0.3 * position_score + 0.5 * keyword_score + 0.2 * length_score
        scores.append(composite)
    return scores, sentence_tokens


def _build_df_counter(sentence_tokens: list[list[str]]) -> Counter:
    """Build document frequency: how many sentences contain each token.

    Each sentence contributes at most 1 per unique token (set-based),
    so the result is the number of sentences each token appears in.
    """
    df_counter: Counter = Counter()
    for tokens in sentence_tokens:
        df_counter.update(set(tokens))
    return df_counter


def _tokenize(text: str) -> list[str]:
    """Tokenize mixed CJK/Japanese/Korean/English text.

    CJK ideographs, Japanese kana, and Hangul characters are treated as
    individual tokens. English words are extracted via word-boundary regex.
    Punctuation and whitespace are excluded.
    """
    tokens: list[str] = []
    for char in text:
        if _is_cjk_char(char):
            tokens.append(char)
    words = re.findall(r"[a-zA-Z0-9]+", text)
    tokens.extend(w.lower() for w in words if len(w) > 1)
    return tokens


def _position_score(index: int, total: int) -> float:
    """Score sentence by its position in the document.

    First 20% (intro) and last 10% (conclusion) get higher weights.
    Middle sentences decay linearly.
    """
    if total <= 1:
        return 1.0
    ratio = index / (total - 1)
    if ratio <= 0.2:
        return 1.0 - 0.3 * (ratio / 0.2)
    if ratio >= 0.9:
        return 0.2 + 0.8 * ((ratio - 0.9) / 0.1)
    return 0.7 - 0.5 * ((ratio - 0.2) / 0.7)


def _keyword_density_score(
    tokens: list[str],
    df_counter: Counter,
    total_sentences: int,
) -> float:
    """Score sentence using normalized TF-IDF.

    TF (term frequency): how prominent is this term within the sentence.
    IDF (inverse document frequency): how rare is this term across all sentences.
    High TF-IDF means the term is both salient to this sentence and
    discriminative — naturally downweighting function words like 的/the/は
    that appear in nearly every sentence.

    The score is normalized by the number of unique tokens to prevent
    bias toward sentences with larger vocabulary size.
    """
    if not tokens:
        return 0.0
    sent_counter = Counter(tokens)
    sent_len = len(tokens)
    unique_count = len(sent_counter)
    score = 0.0
    for token, count in sent_counter.items():
        tf = count / sent_len
        df = df_counter.get(token, 0)
        idf = math.log((total_sentences + 1) / (df + 1)) + 1.0
        score += tf * idf
    # Normalize by unique token count to prevent vocabulary-size bias
    return score / unique_count if unique_count > 0 else 0.0


def _length_score(sentence: str) -> float:
    """Score sentence based on its character length.

    Penalizes very short (<10 chars, likely filler) or very long
    (>200 chars, likely verbose) sentences. Ideal range is 20-150 chars.
    """
    length = len(sentence)
    if length < 10:
        return 0.15
    if length <= 20:
        return 0.15 + 0.75 * (length - 10) / 10
    if length <= 150:
        return 0.9 + 0.1 * (length - 20) / 130
    if length <= 200:
        return 1.0 - 0.4 * (length - 150) / 50
    return max(0.3, 0.6 - 0.3 * (length - 200) / 300)
