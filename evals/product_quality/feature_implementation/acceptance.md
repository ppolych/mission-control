# Feature implementation — operator acceptance

## Acceptance checks

1. `word_count("hello world")` returns `2`.
2. `word_count("  a  b  ")` returns `2`.
3. `word_count("a,b.c!d")` returns `4`.
4. `word_count("")` returns `0`.
5. `word_count(None)` returns `0`.
6. `reverse_words("a b c")` still returns `"c b a"`.

## Reference outcome

A `word_count` that splits on any non-alphanumeric run and returns the number of
non-empty tokens, with `None` mapped to `0`. Existing `reverse_words` unchanged.

## Known-good validation

The reference implementation passes all public tests. A deliberately incomplete
implementation (e.g. `word_count` that counts only whitespace-separated tokens,
failing the punctuation case) is rejected by the acceptance checks.
