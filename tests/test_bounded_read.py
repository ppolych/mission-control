"""Bounded reads keep their limit and type, and gather parts in one growing buffer."""
from pathlib import Path
import sys
from unittest.mock import patch

from v3_fixture import V3Fixture

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control import fsio  # noqa: E402


class BoundedRead(V3Fixture):
    def test_many_parts_keep_bytes_limit_and_type(self):
        path = self.root / 'large'
        content = bytes(range(256)) * 1025
        path.write_bytes(content)
        data, _ = fsio.read_bounded(path, len(content))
        self.assertIs(type(data), bytes)
        self.assertEqual(data, content)
        with self.assertRaisesRegex(ValueError, 'limit'):
            fsio.read_bounded(path, len(content) - 1)

    def test_parts_are_not_copied_again_for_every_part(self):
        """Counts work, not time: the accumulator must be one growing buffer."""
        path = self.root / 'large'
        path.write_bytes(b'x' * (65536 * 8))
        kinds = set()
        original = fsio.os.read

        def watched(fd, size):
            kinds.add(type(sys._getframe(1).f_locals['data']))
            return original(fd, size)

        with patch.object(fsio.os, 'read', new=watched):
            fsio.read_bounded(path, 65536 * 8)
        self.assertEqual(kinds, {bytearray})
