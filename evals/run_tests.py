#!/usr/bin/env python3
"""Run every test file in its own process, several at a time; fail if any test was lost."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path
import re
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
# Started first because it takes longest with the seed count that check_all.sh uses.
SLOWEST = 'test_lifecycle_random.py'
LIST_TESTS = """
import sys, unittest
def names(suite):
    for item in suite:
        if isinstance(item, unittest.TestSuite):
            yield from names(item)
        else:
            yield item
print('TOTAL', sum(1 for _ in names(unittest.defaultTestLoader.discover(sys.argv[1]))))
"""


def discovered(tests):
    """Count what one ordinary discovery finds, independently of the per-file runs."""
    result = subprocess.run([sys.executable, '-c', LIST_TESTS, str(tests)], cwd=ROOT, capture_output=True, text=True)
    match = re.search(r'^TOTAL (\d+)$', result.stdout, re.MULTILINE)
    if result.returncode or not match:
        raise RuntimeError('test discovery failed: ' + result.stderr[-2000:])
    return int(match[1])


def run_file(path):
    started = time.monotonic()
    result = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', str(path.parent), '-p', path.name],
                            cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    output = result.stdout.decode('utf-8', 'replace')
    counts = re.findall(r'^Ran (\d+) tests? in ', output, re.MULTILINE)
    skipped = re.findall(r'^(?:OK|FAILED) \(.*?\bskipped=(\d+)', output, re.MULTILINE)
    # A file without a summary crashed or was cut short, whatever its exit code says.
    return {'name': path.name, 'passed': result.returncode == 0 and bool(counts), 'output': output,
            'tests': int(counts[-1]) if counts else 0, 'skipped': int(skipped[-1]) if skipped else 0,
            'seconds': time.monotonic() - started}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=min(8, os.cpu_count() or 1), help='files at a time; default up to 8')
    parser.add_argument('--tests', type=Path, default=ROOT / 'tests')
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error('--jobs must be positive')
    tests = args.tests.resolve()
    started = time.monotonic()
    files = sorted(tests.glob('test*.py'), key=lambda path: (path.name != SLOWEST, path.name))
    expected = discovered(tests)
    with ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(run_file, files))
    failed = [result for result in results if not result['passed']]
    for result in failed:
        print('== ' + result['name'] + ' failed\n' + result['output'], file=sys.stderr)
    ran = sum(result['tests'] for result in results)
    skipped = sum(result['skipped'] for result in results)
    slowest = max(results, key=lambda result: result['seconds'], default=None)
    print(f'Ran {ran} tests in {time.monotonic() - started:.3f}s from {len(files)} files, {args.jobs} at a time, {skipped} skipped'
          + (f'; slowest {slowest["name"]} {slowest["seconds"]:.1f}s' if slowest else ''))
    if ran != expected or not ran:
        print(f'test count mismatch: discovery finds {expected}, the files ran {ran}', file=sys.stderr)
        return 1
    if failed:
        print('failed files: ' + ', '.join(result['name'] for result in failed), file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
