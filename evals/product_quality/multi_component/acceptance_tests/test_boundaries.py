import tempfile
import unittest
from pathlib import Path

from logger import log


class LoggerAcceptance(unittest.TestCase):
    def test_empty_message_and_nested_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / 'new' / 'nested' / 'log.txt'
            log('INFO', '', output)
            self.assertEqual(output.read_text(encoding='utf-8'), '[INFO] \n')
