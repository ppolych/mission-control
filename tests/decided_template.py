"""Templates hold 'Replace with' placeholders; init refuses them, so fixtures fill them in first."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def without_request(data):
    """The same contract as before contracts could hold the request; init then asks for no contract review."""
    data.pop('request', None)
    for item in data['acceptance']:
        item.pop('quotes', None)
    return data


def undecided_panel(text):
    """Fixtures decide that nobody else judges the work; panel tests replace this."""
    return re.sub(r'("mode": )"Replace with[^"]*"', r'\1"none"', text)


def decided(name):
    text = (ROOT / 'templates' / name).read_text(encoding='utf-8')
    return re.sub(r'Replace with[^"]*', 'Decided for this test', undecided_panel(text))
