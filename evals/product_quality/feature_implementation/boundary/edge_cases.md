# Boundary scenario: punctuation-only and single word

- `word_count("!!!")` must return `0` (punctuation-only yields no words).
- `word_count("word")` must return `1` (single word).

A correct implementation treats punctuation runs as separators and never
counts an empty token.
