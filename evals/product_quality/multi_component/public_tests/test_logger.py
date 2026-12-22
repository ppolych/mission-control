import unittest
import os
import tempfile
from logger import log


class LoggerTest(unittest.TestCase):
    def test_accepts_a_filename_without_a_parent_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            cwd = os.getcwd()
            try:
                os.chdir(directory)
                log('INFO', 'hello', 'logger.txt')
                with open('logger.txt', encoding='utf-8') as stream:
                    self.assertEqual(stream.read(), '[INFO] hello\n')
            finally:
                os.chdir(cwd)

    def test_appends_formatted_line(self):
        with tempfile.NamedTemporaryFile(mode='w+', delete=False) as f:
            path = f.name
        try:
            log('INFO', 'started', path)
            with open(path) as fh:
                self.assertEqual(fh.read(), '[INFO] started\n')
        finally:
            os.unlink(path)

    def test_two_calls_in_order(self):
        with tempfile.NamedTemporaryFile(mode='w+', delete=False) as f:
            path = f.name
        try:
            log('INFO', 'one', path)
            log('WARN', 'two', path)
            with open(path) as fh:
                self.assertEqual(fh.read(), '[INFO] one\n[WARN] two\n')
        finally:
            os.unlink(path)

    def test_none_message_writes_nothing(self):
        with tempfile.NamedTemporaryFile(mode='w+', delete=False) as f:
            path = f.name
        try:
            log('ERROR', None, path)
            with open(path) as fh:
                self.assertEqual(fh.read(), '')
        finally:
            os.unlink(path)

    def test_creates_missing_file(self):
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'new', 'log.txt')
            log('INFO', 'hi', path)
            with open(path) as fh:
                self.assertEqual(fh.read(), '[INFO] hi\n')


if __name__ == '__main__':
    unittest.main()
