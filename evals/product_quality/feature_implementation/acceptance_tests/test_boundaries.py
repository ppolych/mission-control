import unittest

from text_tools import word_count


class WordCountAcceptance(unittest.TestCase):
    def test_single_word_and_punctuation_only(self):
        self.assertEqual(word_count('word'), 1)
        self.assertEqual(word_count('!!!'), 0)

    def test_punctuation_between_unicode_words(self):
        self.assertEqual(word_count('été,mañana'), 2)
