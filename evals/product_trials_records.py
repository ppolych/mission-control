"""Validate the evidence and operator grades for product-quality trials."""
import hashlib
import math
import os
from pathlib import Path
from stat import S_ISREG
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from mission_control.fsio import open_directory_chain, read_bounded

EVIDENCE_LIMIT = 1024 * 1024


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def retain_evidence(root, trial, refs):
    if not isinstance(refs, list) or not refs:
        raise ValueError('Retain evidence for each run and rating')
    prefix = ('operator', 'evidence', trial)
    evidence = {}
    for value in refs:
        if not nonblank(value):
            raise ValueError('Invalid evidence reference')
        relative = Path(value)
        if relative.parts[:3] != prefix or len(relative.parts) < 4 or '..' in relative.parts:
            raise ValueError('Evidence must stay within the trial evidence directory')
        # Check parent components as well as the final file.
        fd = open_directory_chain(root, relative.parts[:-1])
        try:
            handle = os.open(relative.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=fd)
            with os.fdopen(handle, 'rb') as stream:
                info = os.fstat(stream.fileno())
                if not S_ISREG(info.st_mode) or not 0 < info.st_size <= EVIDENCE_LIMIT:
                    raise ValueError('Evidence must be a nonempty bounded regular file')
                data = stream.read(EVIDENCE_LIMIT + 1)
            if not 0 < len(data) <= EVIDENCE_LIMIT:
                raise ValueError('Evidence is empty or over the size limit')
        finally:
            os.close(fd)
        evidence[value] = hashlib.sha256(data).hexdigest()
    return evidence


def validate_metric(value, field, kind):
    if value is None:
        return
    if kind == 'int':
        valid = type(value) is int and 0 <= value <= sys.maxsize
    elif kind == 'number':
        valid = type(value) in (float, int) and 0 <= value <= sys.maxsize and math.isfinite(value)
    else:
        valid = nonblank(value)
    if not valid:
        raise ValueError('Invalid metric ' + field)


def grade_trial(root, row, dimensions, metrics, mandatory_total):
    trial = row['id']
    session = row.get('session_id')
    ratings = row.get('dimension_ratings')
    if not isinstance(ratings, dict) or set(ratings) != set(dimensions):
        raise ValueError('Dimensions must match the product-quality rubric')
    for key, kind in metrics.items():
        validate_metric(row.get(key), key, kind)
    if session is None:
        if row.get('evidence_refs') or any(rating is not None for rating in ratings.values()) or any(
                row.get(key) is not None for key in metrics):
            raise ValueError('Unexecuted trials cannot claim evidence, grades or measurements')
        return dict(row, quality_score=None, evidence={})
    if not nonblank(session):
        raise ValueError('Actual runs need a session identity')
    evidence = retain_evidence(root, trial, row.get('evidence_refs'))
    for dimension, result in ratings.items():
        if result is None:
            continue
        if not isinstance(result, dict) or type(result.get('rating')) is not int or not 0 <= result['rating'] <= 4:
            raise ValueError('Invalid rating for ' + dimension)
        evidence.update(retain_evidence(root, trial, result.get('evidence_refs')))
    score = None
    if all(result is not None for result in ratings.values()):
        score = sum(result['rating'] * dimensions[key] for key, result in ratings.items()) * 25
    passed, failed = row.get('mandatory_passed'), row.get('mandatory_failed')
    if any(value is not None and value > mandatory_total for value in (passed, failed)):
        raise ValueError('Mandatory acceptance outcomes exceed the predefined check count')
    if passed is not None and failed is not None and passed + failed != mandatory_total:
        raise ValueError('Mandatory acceptance outcomes must account for every predefined check')
    controller_only = ('contract_revisions', 'verification_attempts', 'recovery_events', 'exit_label', 'goal_review',
                       'controller_context_tokens')
    if row['configuration'] == 'baseline' and any(row.get(key) is not None for key in controller_only):
        raise ValueError('Controller measurements require a Mission Control run')
    return dict(row, quality_score=score, evidence=evidence)


def read_review(path):
    data, _ = read_bounded(path, EVIDENCE_LIMIT)
    return data.decode('utf-8-sig')
