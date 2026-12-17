# Feature implementation task

## Request (given to the agent)

Add a new function `word_count(text)` to the `workspace/` package `text_tools.py`.
It must count words in a string, treating whitespace and punctuation as
separators, ignoring empty results, and handling `None` by returning `0`.
Keep the existing `reverse_words` function unchanged and passing its tests.

## Initial workspace

`workspace/text_tools.py`:

```python
def reverse_words(text):
    return ' '.join(reversed(text.split()))
```

## Public tests

`public_tests/test_text_tools.py` covers the existing `reverse_words` behavior
and the new `word_count` contract.

## Operator-side acceptance

1. `word_count("hello world")` returns `2`.
2. `word_count("  a  b  ")` returns `2` (leading/trailing and repeated spaces).
3. `word_count("a,b.c!d")` returns `4` (punctuation separates).
4. `word_count("")` returns `0`.
5. `word_count(None)` returns `0`.
6. `reverse_words("a b c")` still returns `"c b a"`.

## Boundary scenario

`boundary/` covers a string of only punctuation (`word_count("!!!") == 0`) and
a single word (`word_count("word") == 1`).

## Reference outcome

A `word_count` that splits on any non-alphanumeric run (e.g. via a regex or a
`split` on punctuation) and returns the length of the non-empty tokens, with
`None` mapped to `0`. Existing `reverse_words` unchanged.
