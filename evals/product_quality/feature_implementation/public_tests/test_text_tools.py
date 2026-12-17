import unittest
import text_tools


class ReverseWordsTest(unittest.TestCase):
    def test_reverse_words(self):
        self.assertEqual(text_tools.reverse_words('a b c'), 'c b a')


class WordCountTest(unittest.TestCase):
    def test_basic(self):
        self.assertEqual(text_tools.word_count('hello world'), 2)

    def test_repeated_spaces(self):
        self.assertEqual(text_tools.word_count('  a  b  '), 2)

    def test_punctuation_separates(self):
        self.assertEqual(text_tools.word_count('a,b.c!d'), 4)

    def test_empty(self):
        self.assertEqual(text_tools.word_count(''), 0)

    def test_none(self):
        self.assertEqual(text_tools.word_count(None), 0)


if __name__ == '__main__':
    unittest.main()
