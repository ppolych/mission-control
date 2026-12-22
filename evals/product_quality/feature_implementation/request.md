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
