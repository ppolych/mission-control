#!/usr/bin/env python3
"""Break one safety invariant at a time in a scratch copy; the test suite must notice."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = 'scripts/mission_control/'
# The test file that last caught each mutant. It only decides what runs first, never the outcome.
HINTS = ROOT / 'evals/mutation_hints.json'
# name, file, original text, replacement. Each must be caught by at least one test.
MUTANTS = (
    ('judge_own_lock_as_work', 'scope_check.py', 'return stat.S_ISREG(found.st_mode) and not found.st_size', 'return False'),
    ('judge_parent_mission_as_work', 'scope_check.py', '        root = root.parent\n', '        break\n'),
    ('accept_invalid_draft', 'draft_problems.py', "    raise ValueError('\\n'.join(kept + draft_notes(contract).splitlines()))", '    return'),
    ('hide_a_filled_lock', 'scope_check.py', 'S_ISREG(found.st_mode) and not found.st_size', 'S_ISREG(found.st_mode)'),
    ('confirm_finding_forever', 'next_action.py', 'any(not decided(item) for', 'any(True for'),
    ('undeclared_file_in_directory', 'gate.py', 'and below <= declared', ''),
    ('unproven_directory_files', 'gate.py', '[*committed, *changed, *others]', 'committed'),
    ('forget_unobserved_attempt', 'scope_check.py', "        state['scope_unobserved'] = unobserved", '        pass'),
    ('forget_set_aside_path', 'gate.py', '{**set_aside, **parent', '{**parent'),
    ('forget_change_during_unproven_checks', 'scope_check.py', "and not (entry.get('revalidating') and 'discipline_outcome' in entry)", "and not entry.get('revalidating')"),
    ('blame_restored_path', 'scope_check.py', "if seen['path'] not in restored]", ']'),
    ('check_outlives_controller', 'processes.py', '        end_group(group)\n    previous', '        pass\n    previous'),
    ('cache_replaces_any_file', 'cache.py', '            if os.path.lexists(target):\n                try', '            if False:\n                try'),
    ('repeated_contract_field', 'contract.py', '        if repeated:', '        if False:'),
    ('missing_cited_file', 'coverage.py', 'if not cited_files_present(basis, refs):', 'if False:'),
    ('absent_evidence_still_valid', 'coverage.py', 'current = cited_files_present(basis, evidence) and review',
     'current = review'),
    ('approval_ignores_types', 'approvals.py', "json.dumps(request.get('step'), sort_keys=True) != json.dumps(step, sort_keys=True)",
     "request.get('step') != step"),
    ('pending_workspace_ignored', 'approvals.py', "or request['workspace'] != state.get('workspace')", ''),
    ('pending_extra_inputs', 'approvals.py', "or (not watches and 'inputs' in request)", ''),
    ('collapse_repeated_host_claims', 'provenance.py', "return [record['provenance'] for record in records if 'provenance' in record]",
     "return list({digest(record['provenance']): record['provenance'] for record in records if 'provenance' in record}.values())"),
    ('ignore_go_build_failure', 'census.py', "or action == 'build-fail'", ''),
    ('ignore_duplicate_go_fields', 'census.py', 'json.loads(line, object_pairs_hook=unique_fields)', 'json.loads(line)'),
    ('skip_receipt_on_criteria', 'coverage.py', "        if row['review'] and problems:", '        if False:'),
    ('unreadable_evidence_allows_finish', 'next_action.py',
     "return _report('inspect_validation', [], 'Inspect unavailable acceptance evidence before continuing.', root)", 'return None'),
    ('missing_process_claims_output', 'checks.py', 'and started and complete', 'and complete'),
    ('stale_approval_hint', 'guidance.py', "return 'inspect_approval'", "return 'verify'"),
    ('unreadable_validation_hint', 'guidance.py', "return 'inspect_validation'", "return 'verify'"),
    ('drop_legacy_approval_mode', 'approvals.py', "record['revalidate'] = request['revalidate']", "record['revalidate'] = False"),
    ('ignore_interpreter', 'validation_identity.py', 'if interpreter is not None:', 'if False:'),
    ('checks_only_authorizes_work', 'approvals.py', "if record.get('revalidate') and not revalidate:", 'if False:'),
    ('drop_intermediate_lineage', 'transitions.py', 'if is_strict(contract) or lineage is not None:', 'if is_strict(contract):'),
    ('ignore_destination_sync', 'publication.py', '            sync_directory(parent)', '            pass'),
    ('skip_path_fallback', 'validation_identity.py', 'for path in candidates:', 'for path in candidates[:1]:'),
    ('skip_failed_check_drift', 'validation_run.py', 'problem = changed(binding, step, state)',
     "problem = changed(binding, step, state) if not result['code'] else None"),
    ('ignore_stale_assessment_hint', 'guidance.py', "if index.isdecimal() and assessment.get('validation_digest') != binding)",
     "if False)"),
    ('hide_controller_drift', 'validation_identity.py', "return {'reason': 'changed', 'fields': ['controller']}",
     "return {'reason': 'unavailable', 'fields': []}"),
    ('approval_replay', 'approvals.py', "payload.update(request_id=request['request_id'], revalidate=request['revalidate'])",
     "payload.update(revalidate=request['revalidate'])"),
    ('ignore_revalidation_mode', 'approvals.py', "payload.update(request_id=request['request_id'], revalidate=request['revalidate'])",
     "payload.update(request_id=request['request_id'])"),
    ('unchecked_parent', 'revisions.py', 'or digest(value) != revision[key]', ''),
    ('different_workspace', 'revisions.py', "if parent.get('workspace') != str(workspace):", 'if False:'),
    ('ignore_directory_sync', 'fsio.py', '        sync_directory(path.parent)', '        pass'),
    ('lost_output_bytes', 'checks.py', 'identity.update(chunk)', 'identity.update(chunk[:1])'),
    ('hide_output_truncation', 'checks.py', 'truncated = size > TAIL_BYTES', 'truncated = False'),
    ('hide_identity_loss', 'validation_run.py', "return {'reason': 'unavailable', 'fields': []}", "return {'reason': 'changed', 'fields': []}"),
    ('hide_identity_changes', 'validation_identity.py', "if expected.get(name) != value", "if False"),
    ('accept_stale_assessment', 'validation_run.py', "if assessment.get('validation_digest') != digest(binding):", 'if False:'),
    ('ignored_invalid_review_reference', 'panel.py', "                parsed['status'] = 'inconclusive'", '                pass'),
    ('lost_criterion_provenance', 'provenance.py', "for event in state.get('journal', []):", "for event in []:"),
    ('allow_git_replacements', 'git_read.py', "environment['GIT_NO_REPLACE_OBJECTS'] = '1'", 'pass'),
    ('skip_exact_support_validation', 'coverage.py', "report['all_supported'] = False", 'pass'),
    ('go_duplicate_run', 'census.py', 'if name in running:', 'if False:'),
    ('resolution_without_content_change', 'findings.py',
     "if args.disposition == 'resolved' and last_confirmation['content_digest'] == content:", 'if False:'),
    ('drop_fast_usage_history', 'provenance.py', "records.extend(previous.get('fast_validation', {}).get('evidence', []))", 'pass'),
    ('ignore_validation_drift', 'validation_run.py', "if problem:", 'if False:'),
    ('ignore_validation_receipt', 'coverage.py', 'problem = issue(step, state, entry, observed)', 'problem = None'),
    ('accept_unverified_tree', 'gate.py', "if receipt.get('tree') != tree:", 'if False:'),
    ('census_ignores_missing', 'census.py', 'and not failed and not unmet and skipped == len(allowed)', 'and not failed and skipped == len(allowed)'),
    ('census_allows_truncation', 'census.py', 'complete and not truncated and len(results)', 'complete and len(results)'),
    ('clean_erase_findings', 'panel.py', "open_findings = [item for item in findings if item['blocking'] and item['disposition'] in ('confirmed', 'stale')]",
     'open_findings = []'),
    ('allow_stale_disposition', 'findings.py', "if args.digest != panel['evidence_digest']:", 'if False:'),
    ('reuse_stale_fast_check', 'validation_identity.py', "if prior.get('receipt') != receipt(binding, 'fast', evidence):", 'if False:'),
    ('fast_completes_step', 'lifecycle_verify.py', "            if fast_only:\n                entry['fast_validation']", "            if False:\n                entry['fast_validation']"),
    ('allow_unsafe_reuse', 'validation_policy.py', "if index in reuse and check[0] not in ('file', 'not_file'):", 'if False:'),
    ('invent_reviewer_independence', 'provenance.py', 'independent=None', 'independent=True'),
    ('accept_sensitive_provenance', 'provenance.py', 'and not SECRET.search(value)', 'and True'),
    ('drop_binding_of_usage', 'provenance.py', 'evidence_digest=evidence_digest', "evidence_digest=''"),
    ('failed_revalidation_allows_work', 'lifecycle_verify.py',
     "if failed and schema3 and step.get('retry', 'inspect') == 'inspect':",
     "if failed and schema3 and step.get('retry', 'inspect') == 'inspect' and not entry.get('revalidating'):"),
    ('revalidation_keeps_old_test_claims', 'lifecycle_verify.py',
     'outcome = refresh_outcome(step, entry, workspace)', 'outcome = entry["discipline_outcome"].copy()'),
    ('go_package_counts_as_tests', 'validation_tier.py', 'if require_test_events and (passed or failed):', 'if False:'),
    ('gate_ignores_enforced_panel', 'gate.py', 'panel = blocking_panel(contract, state)', 'panel = None'),
    ('approval_always_valid', 'approvals.py', "return record.get('digest') == approval_digest(contract, step, state.get('workspace'), request=record)", 'return True'),
    ('digest_ignores_workspace', 'approvals.py', "'step_id': step['id'], 'workspace': workspace}", "'step_id': step['id']}"),
    ('receipt_always_current', 'coverage.py', "if entry.get('status') != 'completed':", "if False:"),
    ('summary_counts_stale_as_supported', 'reports.py',
     "acceptance['stale' if criterion['stale'] else criterion['status']] += 1",
     "acceptance[criterion['review']['verdict'] if criterion['stale'] else criterion['status']] += 1"),
    ('summary_ignores_unconfirmed_red_green', 'reports.py',
     "if regression == 'unconfirmed':", "if outcome == 'unconfirmed':"),
    ('journal_ignores_state', 'journal.py', "if events[-1]['state_hash'] != state_fingerprint(state):raise ValueError('checkpoint differs from committed journal state')", 'pass'),
    ('lock_follows_symlink', 'storage.py', 'os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK', 'os.O_RDWR | os.O_CREAT | os.O_NONBLOCK'),
    ('no_process_group_kill', 'processes.py', 'try:os.killpg(process.pid,signal.SIGKILL)', 'try:pass'),
    ('attempts_not_counted', 'lifecycle_start.py', "state['attempts'] += 1", 'pass'),
    ('denial_can_be_resumed', 'lifecycle_stop.py', "if entry.get('approval_denied'):\n            continue", 'if False:\n            continue'),
    ('recovery_gate_removed', 'lifecycle_start.py', "raise ValueError(recovery_needed(contract, state, step, entry))", 'pass'),
    ('observation_follows_symlink', 'observations.py', 'fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)', 'fd = os.open(parts[-1], os.O_RDONLY | os.O_NONBLOCK, dir_fd=directory)'),
    ('tree_follows_symlinks', 'observations.py', 'info = item.stat(follow_symlinks=False)', 'info = item.stat(follow_symlinks=True)'),
    ('goal_pass_ignores_evidence', 'lifecycle_stop.py', "raise ValueError('acceptance evidence changed; cannot record a passing goal review')", 'pass'),
    ('finished_advice_ignores_stale_review', 'next_action.py', "    if unsupported:\n", "    if False:\n"),
    ('panel_ignores_unknown_finding_metadata', 'panel.py',
     "return (priority is None or confidence is None\n            or (priority <= BLOCKING_PRIORITY and confidence >= BLOCKING_CONFIDENCE))",
     "return ((priority is None or priority <= BLOCKING_PRIORITY)\n"
     "            and (confidence is None or confidence >= BLOCKING_CONFIDENCE))"),
    ('circuit_never_opens', 'services.py', "if len(record['failures'])>=3 or record['until'] or retry_after:", 'if False:'),
    ('unknown_fields_allowed', 'contract.py', "    if names:\n        nested", "    if False:\n        nested"),
    ('directory_note_rewrites_statements', 'scope_check.py', " if unanswered(records[name], name, state['workspace'])]", ']'),
    ('unmet_verdict_lost', 'coverage.py', "review['verdict'] != 'supported'\n", 'False\n'),
    ('joined_retry_ignores_network', 'recovery.py', "            or step['effects']['network'] != 'none' or step['effects']['external_actions']", "            or step['effects']['external_actions']"),
    ('joined_retry_ignores_manual_checks', 'recovery.py', "            or any(isinstance(check, dict) for check in step['verify'])\n", ''),
    ('joined_retry_ignores_budget', 'recovery.py', "    if not again and (entry.get('attempts', 0) >=", "    if False and (entry.get('attempts', 0) >="),
    ('output_passes_for_controller', 'checks.py', "shown.append('| '+line)", 'shown.append(line)'),
    ('hide_background_from_reader', 'request_text.py', "' (not in the request above)'", "''"),
    ('stale_failure_accepted', 'recovery.py', "if not entry.get('failed_verification'):", 'if False:'),
    ('corrective_retry_ignores_network', 'recovery.py', "if report['external_result'] != 'not_declared' or not step['effects']['reversible']:", "if step['effects']['external_actions'] or not step['effects']['reversible']:"),
    ('tree_limit_after_full_read', 'observations.py', "                if count > MAX_TREE_ENTRIES:\n                    raise OverflowError('directory_too_large')\n                items.append(item)", "                items.append(item)\n        if count > MAX_TREE_ENTRIES:\n            raise OverflowError('directory_too_large')"),
    ('next_action_ignores_stop', 'next_action.py', "    if stop:\n", "    if False:\n"),
    ('no_change_proof', 'discipline.py', "if step['effects']['writes'] and not changed:", 'if False:'),
    ('already_satisfied_ignores_change', 'discipline.py', "        if changed:\n            raise ValueError('--already-satisfied refused", "        if False:\n            raise ValueError('--already-satisfied refused"),
    ('manual_evidence_unlabelled', 'discipline.py', "return {'evidence_basis': MANUAL_LABEL, 'manual_only_reason': step['manual_only']['reason']}", "return {'evidence_basis': 'automated'}"),
    ('behavior_accepts_assessment', 'discipline.py', "isinstance(checks[int(index)], list)", 'True'),
    ('first_baseline_overwritten', 'lifecycle_start.py', "entry.setdefault('first_effect_baseline', entry['effect_baseline'])", "entry['first_effect_baseline'] = entry['effect_baseline']"),
    ('late_proof_of_unchecked_files', 'base_proof.py', "    if not verification_is_current(step, state):\n        raise ValueError(NOT_ACTIVE", "    if False:\n        raise ValueError(NOT_ACTIVE"),
    ('late_proof_keeps_old_label', 'base_proof.py', "entry['discipline_outcome'] = refresh_outcome(step, entry, state['workspace'])", 'pass'),
    ('late_proof_asked_for_twice', 'test_first.py', "for value in seen) and current_result(step, entry, workspace) is None", "for value in seen)"),
    ('red_accepts_a_pass', 'test_first.py', '    if status == 0:\n', '    if False:\n'),
    ('red_ignores_failure_reason', 'test_first.py', 'if pattern is not None and not re.search(pattern, output):', 'if False:'),
    ('red_after_implementation', 'test_first.py', "if started and 'red' not in entry:", 'if False:'),
    ('verify_ignores_test_change', 'test_first.py', "if observations(workspace, step['test_first']['test_paths']) != red['test_digests']:", 'if False:'),
    ('note_confirms_red', 'test_first.py', "return dict(extra, red_green='unconfirmed', test_first_notes=notes)", "return dict(extra, red_green='confirmed', test_first_notes=notes)"),
    ('not_red_proof_confirms', 'test_first.py', "    if proof == 'red_against_base':\n", "    if proof:\n"),
    ('scope_ignores_changes', 'scope_check.py', "if start['paths'].get(name) == end['paths'].get(name) and not in_commit:", 'if True:'),
    ('interrupted_step_skips_strict_evidence', 'discipline.py', "    if revalidating and 'discipline_outcome' in entry:", '    if revalidating:'),
    ('new_attempt_keeps_old_outcome', 'lifecycle_start.py', "            if 'discipline_outcome' in entry:", '            if False:'),
    ('block_drops_undeclared_changes', 'lifecycle_stop.py', '        interrupt_attempt(step, entry, state, root)', '        pass'),
    ('resume_drops_undeclared_changes', 'lifecycle_stop.py', '            interrupt_attempt(definitions[identifier], entry, state, root)', '            pass'),
    ('revision_drops_open_attempt_changes', 'gate.py', "        inherit_observations(parent_contract, parent, contract['revision']['parent_mission'], state, root)", '        pass'),
    ('completed_step_attempted_again', 'lifecycle_verify.py', "        entry.pop('attempt_interrupted', None)", '        pass'),
    ('unreadable_citation_accepted', 'panel.py', "                if finding.get('invalid_evidence'):", '                if False:'),
    ('relative_diff_hides_paths', 'git_read.py', "               '-c', 'diff.relative=false',\n", ''),
    ('any_mode_change_certified', 'gate.py', ' or ignores_file_mode(workspace)', ' or True'),
    ('bytecode_counts_as_work', 'observations.py', "DERIVED = ('__pycache__',)", 'DERIVED = ()'),
    ('suite_line_counts_as_tests', 'validation_tier.py', "r'\\s*Tests:?\\s'", "r'\\s*Tests?:?\\s'"),
    ('link_target_ignored', 'scope_check.py', "'target': os.readlink(os.path.join(workspace, path))", "'target': bool(os.readlink(os.path.join(workspace, path)))"),
    ('linked_parent_is_absent', 'fsio.py', '            return stat.S_ISREG(mode)', '            return True'),
    ('first_commit_paths_unseen', 'scope_check.py', "start['paths'].get(name) == path_digest(workspace, name)", 'True'),
    ('changed_note_still_closed', 'next_action.py', "if current_status(record, name, state.get('workspace')) == 'open')", "if record.get('status') == 'open')"),
    ('dedicated_never_refuses', 'scope_check.py', "if names and contract.get('workspace_isolation') == 'dedicated':", 'if False:'),
    ('note_outlives_content', 'scope_check.py', "return record['status'] if path_digest(workspace, name) == record['digest'] else 'open'", "return record['status']"),
    ('unknown_closes_observation', 'scope_check.py', "'unknown': 'open'}", "'unknown': 'stated_not_mine'}"),
    ('scope_path_limit_removed', 'scope_check.py', 'if len(items) > MAX_SCOPE_PATHS:', 'if False:'),
    ('fsmonitor_allowed', 'git_read.py', "'-c', 'core.fsmonitor=false',", ""),
    ('git_environment_kept', 'git_read.py', "environment = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}", 'environment = dict(os.environ)'),
    ('gate_ignores_content', 'gate.py', "return 'content_match' if same else 'content_mismatch'", "return 'content_match'"),
    ('gate_trusts_metadata', 'gate.py', "    if receipt.get('kind') in UNPROVABLE:\n", "    if False:\n"),
    ('gate_passes_without_scope', 'gate.py', "if scope['status'] != 'performed':", 'if False:'),
    ('gate_ignores_open_observation', 'gate.py', '    if unresolved:\n', '    if False:\n'),
    ('gate_ignores_outside_paths', 'gate.py', '    if outside:\n', '    if False:\n'),
    ('gate_allows_rewritten_base', 'gate.py', "if run_git(workspace, 'merge-base', '--is-ancestor', start, commit, ok=(0, 1)).returncode:", 'if False:'),
    ('gate_follows_links', 'gate.py', "if mode in ('120000', '160000') or depth == len(parts):", 'if depth == len(parts):'),
    ('gate_no_mission_passes', 'cli.py', "print(report_text(no_mission_report()))\n        return 1", "print(report_text(no_mission_report()))\n        return 0"),
    ('gate_allows_earlier_commits', 'gate.py', "    if remote_sha is not None:\n", "    if False:\n"),
    ('gate_allows_no_change_work', 'gate.py', "    if paths:\n        return [{'reason': 'no_change_step_changed_path'", "    if False:\n        return [{'reason': 'no_change_step_changed_path'"),
    ('external_check_allowed', 'discipline.py', "    if not has_outside_effect(step):\n        return\n", "    return\n"),
    ('tier_trusts_output', 'validation_tier.py', "    if tier != ASSERTIONS:\n        return {'tier': tier}", "    if False:\n        return {'tier': tier}"),
    ('zero_tests_count', 'validation_tier.py', "'tier': ASSERTIONS if passed + failed > 0 else BUILD_ONLY", "'tier': ASSERTIONS"),
    ('unknown_summary_passes', 'validation_tier.py', "    if record['tier'] == ASSERTIONS:\n        return None", "    if record['tier'] in (ASSERTIONS, UNKNOWN):\n        return None"),
    ('tests_not_required', 'validation_run.py', 'require_tests=check == counted, census=spec,', 'require_tests=False, census=spec,'),
    ('inconclusive_vote_passes', 'panel.py', "return {'verdict': 'inconclusive', 'gap': None}", "return {'verdict': 'not_refuted', 'gap': None}"),
    ('panel_votes_never_stale', 'panel_rounds.py', "if vote['work_digest'] == work}", 'if True}'),
    ('panel_votes_shopped', 'panel_rounds.py', "            return readable[:count], True", '            pass'),
    ('panel_reply_for_other_work', 'panel_rounds.py', "    if named is not None and named != current[:TICKET_LENGTH]:", '    if False:'),
    ('refusal_shows_expected_work', 'panel_rounds.py', "(' + named + '); print a new '", "(' + named + ', current ' + current[:TICKET_LENGTH] + '); print a new '"),
    ('refusal_shows_expected_draft', 'request_text.py', "(' + named[-1] + ') than", "(' + named[-1] + ', current ' + draft_name(contract) + ') than"),
    ('panel_rounds_unlimited', 'next_action.py', "    if blocked and result['refused_versions'] >= MAX_REFUSED_VERSIONS:", '    if False:'),
    ('quote_not_compared', 'request_text.py', "for owner, quote in rows if not any(found_spans(plain(quote), text) for text in texts)]", 'for owner, quote in rows if False]'),
    ('request_part_dropped', 'request_text.py', "    if parts:\n        more", '    if False:\n        more'),
    ('request_source_ignored', 'request_text.py', "    if unused:", '    if False:'),
    ('contract_review_skipped', 'request_text.py', "        if review_needed(contract):\n            raise", '        if False:\n            raise'),
    ('contract_review_of_other_draft', 'request_text.py', "    if not same and not differs:", '    if False:'),
    ('contract_review_of_other_request', 'request_text.py', "    if named[-1][:6] != draft_name(contract)[:6]:", '    if False:'),
    ('second_contract_review_allowed', 'request_text.py', "    if note:\n        raise", '    if False:\n        raise'),
    ('differing_reply_allows_new_review', 'request_text.py', "    if saved and not differing:", '    if saved:'),
    ('missing_reply_allows_new_review', 'request_text.py', "    if saved and not differing:", '    if not differing:'),
    ('saved_review_not_named', 'request_text.py', "'replies' / differing[-1]) if differing", "'replies' / differing[-1]) if False"),
    ('stale_pass_hides_way_on', 'request_text.py', "('\\n' + way_on if way_on else", "('\\n' + way_on if False else"),
    ('marks_alone_are_a_quote', 'request_parts.py', "return exact if quote.strip('` ') else []", 'return exact'),
    ('source_kind_unexplained', 'draft_problems.py', "    if not named:\n        return ''", "    if True:\n        return ''"),
    ('fragment_accounts_for_request', 'request_parts.py', 'MIN_WORDS = 2', 'MIN_WORDS = 1'),
    ('request_unchecked_in_placed_contract', 'cli.py', "            elif 'request' in contract:", '            elif False:'),
    ('panel_version_changes_with_time', 'panel.py', "{key: row[key] for key in RESULT_KEYS if key in row}", 'row'),
    ('forget_bare_snapshot_in_revision', 'scope_check.py',
     "        if 'scope_start' in entry and entry.get('status') not in ('in_progress', 'completed') and 'scope_carried' not in entry:",
     '        if False:'),
    ('contract_review_differs_accepted', 'request_text.py', "    if same and differs:", '    if False:'),
    ('scope_hides_committed_bytecode', 'scope_check.py', "        if bytecode(name) and not in_commit and name not in end['paths']:", '        if bytecode(name):'),
    ('duplicate_replies_count', 'panel_rounds.py', "list({vote['reply_digest']: vote for vote in", "list({id(vote): vote for vote in"),
    ('incorrect_review_passes', 'panel.py', "if reviews[-1].get('correct') is False and not open_findings:", 'if False:'),
    ('revise_skips_tripwire', 'cli.py', "if command not in ('init', 'controller-adopt'):", "if command not in ('init', 'revise', 'controller-adopt'):"),
    ('go_list_counts_tests', 'validation_tier.py', "return BUILD_ONLY if program_name(args) == 'go' and runs_no_go_tests(args) else ASSERTIONS", 'return ASSERTIONS'),
    ('panel_enforce_ignored', 'panel.py', "    if result['mode'] == 'enforce':\n        raise ValueError(text)", "    if False:\n        raise ValueError(text)"),
    ('controller_change_ignored', 'controller_identity.py', "    if recorded['engine_fingerprint'] == current['engine_fingerprint']:\n        return", "    if True:\n        return"),
    ('stale_revalidation_unmarked', 'lifecycle_start.py', "        entry['needs_revalidation'] = True\n    elif", '        pass\n    elif'),
    ('next_action_trusts_stored_verdicts', 'next_action.py', "unsupported = [row for row in coverage['criteria'] if row['status'] != 'supported']",
     "unsupported = [row for row in coverage['criteria'] if (row.get('review') or {}).get('verdict') != 'supported']"),
    ('gate_ignores_submodules', 'gate.py', "'--ignore-submodules=none', '--no-ext-diff', start, commit))", "'--no-ext-diff', start, commit))"),
    ('gate_allows_mission_root', 'gate.py', '    if in_mission:\n', '    if False:\n'),
    ('verdict_anywhere_counts', 'panel.py', "    match = VERDICT_LINE.fullmatch(lines[-1]) if lines else None",
     "    match = ([VERDICT_LINE.fullmatch(line) for line in lines if VERDICT_LINE.fullmatch(line)] or [None])[-1]"),
    ('brief_runs_textconv', 'brief.py', "'--no-ext-diff', '--no-textconv', base['commit']", "base['commit']"),
    ('brief_follows_links', 'brief.py', "fd = os.open(parts[-1], os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=directory)",
     "fd = os.open(parts[-1], os.O_RDONLY | os.O_NONBLOCK, dir_fd=directory)"),
    ('repeat_without_lock', 'cli_aux.py', "with persistent_lock(path.with_name(path.name + '.lock'), wait=REPEAT_LOCK_WAIT_SECONDS):", 'if True:'),
    ('environment_failure_ignored', 'lifecycle_verify.py', "    cause = environment_cause(step, result) if result else None", '    cause = None'),
    ('crash_signal_is_environment', 'lifecycle_verify.py', "if result.get('signal') in ENVIRONMENT_SIGNALS else None", "if True else None"),
    ('scope_diff_without_no_ext_diff', 'scope_check.py', "'--ignore-submodules=none', '--no-ext-diff',\n                                   before", "'--ignore-submodules=none',\n                                   before"),
    ('git_runs_clean_filters', 'git_read.py', "    result = _run(command, filter_overrides(workspace), given)", '    result = _run(command, (), given)'),
    ('proof_current_when_unavailable', 'base_proof.py', "return readable and proof.get('test_digests')", "return proof.get('test_digests')"),
    ('prove_runs_named_workspace', 'base_proof.py', "    if any(argument_names_a_place(arg, places) for arg in declared['command']):", '    if False:'),
    ('prove_ignores_workspace_env', 'base_proof.py', "    if result == 'not_red' and leaks:", '    if False:'),
    ('prove_ignores_python_paths', 'base_proof.py', "                leaks = python_reads_workspace(declared['command'], copy / prefix, places)", '                pass'),
    ('prove_reuses_the_control_copy', 'base_proof.py', "            copy = temporary / 'without'\n            budget = make_copy(top, copy, skip)\n", ''),
    ('copy_keeps_bytecode', 'base_copy.py', "DERIVED = ('__pycache__',)", 'DERIVED = ()'),
    ('put_back_ignores_submodules', 'base_copy.py', "            raise Unavailable('a declared path is inside a submodule at the mission base: ' + name)", '            pass'),
    ('put_back_ignores_conversions', 'base_copy.py', "    refuse_conversions(top, [path for _, entries in planned for _, _, path in entries])", '    pass'),
    ('note_names_every_step', 'next_action.py', "and max(entry.get('failures', {}).values(), default=0) >= no_progress_threshold(contract)]", ']'),
    ('advice_red_after_work', 'test_first.py', "    if not red and not started:", '    if not red:'),
    ('brief_links_called_oversized', 'brief.py', "(omitted if is_plain_file(workspace, name) else unsafe).append(name)", 'omitted.append(name)'),
    ('gate_raw_dot_path', 'gate.py', "return posixpath.normpath(prefix + name)", 'return prefix + name'),
    ('gate_lists_first_batch_only', 'gate.py', 'range(0, len(wanted), LISTED_PATHS)', 'range(0, min(1, len(wanted)), LISTED_PATHS)'),
    ('gate_reads_oversized_blob', 'gate.py', 'if size > MAX_OBSERVED_BYTES:', 'if False:'),
    ('observation_kept_between_calls', 'validation_identity.py', "    return Observation(state['workspace'], state.get('validation_mission'))",
     "    return _KEPT.setdefault(state['workspace'], Observation(state['workspace'], state.get('validation_mission')))\n\n\n_KEPT = {}"),
    ('stale_list_ignores_receipts', 'coverage.py', "            and not verification_is_current(step, state, observed)]", "            and False]"),
    ('tool_search_shared_between_readings', 'validation_identity.py', 'identities = {} if identities is None else identities', 'identities = globals().setdefault("_TOOLS", {})'),
    ('source_read_errors_ignored', 'loader.py', "            raise error\n", "            pass\n"),
    ('fast_mounts_use_the_loader', 'loader.py', "    if on_slow_filesystem(directory):\n", "    if True:\n"),
    ('hidden_mount_decides', 'loader.py', "len(point) >= best", "len(point) > best"),
    ('review_offered_before_all_steps', 'next_action.py', "and all(state['steps'].get(step['id'], {}).get('status') == 'completed' for step in index[item['id']])]\n    if not ready", ']\n    if not ready'),
    ('stale_step_review_offered', 'next_action.py', "if stale.isdisjoint(step['id'] for step in index[item['id']])]", ']'),
    ('recorded_verdict_offered_again', 'next_action.py', "if item['id'] not in reviewed and", 'if'),
    ('reviews_precede_recovery', 'next_action.py', "    if found and found['action'] == 'start':\n", "    if found:\n"),
    ('compact_coverage_hides_stale', 'compact_handoff.py', "if row['status'] != 'supported' or row['stale']]", "if row['status'] == 'unmet']"),
    ('compact_coverage_skips_stale_steps', 'cli.py', "include_stale=args.compact", "include_stale=False"),
    ('compact_hides_open_rows', 'compact_handoff.py', ' and not any(row.get(field) for field in OPEN_FIELDS)', ''),
    ('shared_reading_skips_byte_limit', 'workspace_identity.py', 'if self._files[name][2] > remaining:', 'if False:'),
    ('prove_ignores_control', 'base_proof.py', "if control.get('error') or control['exit_status'] != 0:", 'if False:'),
    ('prove_reverts_tests_too', 'base_proof.py', "                keep_tests_current(top, copy, test_names, budget)", '                pass'),
    ('prove_ignores_ignored_tests', 'base_proof.py', "        bring_tests(top, copy, test_names, budget)", '        pass'),
    ('prove_counts_no_tests_as_red', 'base_proof.py', "    if ran_nothing(without['grade']):", '    if False:'),
    ('red_counts_no_tests', 'test_first.py', "    if ran_nothing(grade(", "    if not ran_nothing and (grade("),
    ('red_without_a_test_file', 'test_first.py', "    if all(value['status'] == 'absent' for value in digests.values()):", '    if False:'),
    ('dead_approval_request_offered', 'next_action.py', "            if not request_is_current(contract, step, state):", '            if False:'),
    ('proof_never_stale', 'base_proof.py', "return readable and proof.get('test_digests') == tests and proof.get('implementation') == implementation",
     'return True'),
    ('put_back_writes_through_links', 'base_copy.py', "        remove(writable_target(copy, name))", '        remove(copy / name)'),
    ('copy_reads_through_links', 'base_copy.py', "        return self.known[parent]", '        return True'),
    ('node_file_counts_as_test', 'validation_tier.py', 'max((passed or 0) - files_without_tests(output), 0)', '(passed or 0)'),
    ('cancelled_test_unseen', 'validation_tier.py', " + (last('cancelled') or 0)", ''),
    ('masked_failure_passes', 'validation_tier.py', "    if record.get('runner') in NODE_MANAGERS and record.get('failed'):", '    if False:'),
    ('scope_misses_submodule_edit', 'repository_paths.py', "'--ignore-submodules=none'", "'--ignore-submodules=dirty'"),
    ('scope_names_only_the_submodule', 'repository_paths.py', "[name.rstrip('/') + '/' + item for item in inner]", '[]'),
    ('sparse_file_as_deleted', 'workspace_identity.py', '        elif name in paths and observed.sparse(name):', '        elif False:'),
    ('revise_skips_allowed_paths', 'revisions.py', '        validate_allowed_paths(proposed, workspace)\n', ''),
    ('revise_skips_mission_paths', 'revisions.py', '        require_mission_outside_outputs(proposed, workspace, Path(args.destination))\n', ''),
    ('reservation_accepts_work', 'panel.py', "re.search(r'[^\\W_]', rest) if verdict == 'NOT_REFUTED'", "False if verdict == 'NOT_REFUTED'"),
    ('review_correction_ignored', 'panel.py', '                found, rest = value, text[end:]', '                return value'),
    ('unreadable_correction_ignored', 'panel.py', "return None if '\"findings\"' in rest else found", 'return found'),
    ('emphasized_version_unseen', 'panel_rounds.py', 'WORK[\\W_]*:', 'WORK:'),
    ('values_unaccounted', 'request_parts.py', "marker or part.startswith('|') or ", ''),
    ('proof_answered_with_red', 'test_first.py', "return 'note' if proof and not fails else 'red'", "return 'red'"),
    ('failed_mission_called_finished', 'guidance.py', "goal_review_status(state) == 'pass'", 'True'),
    ('copy_includes_mission', 'base_copy.py', "if skip and (name == skip or name.startswith(skip + '/')):", 'if False:'),
)
# A second identical check guards these, so one removal changes no behavior.
EQUIVALENT = {
    'store_compare_and_swap': 'store.py rechecks the same base hash just before replacing the file',
    'cache_alias_resolve': 'cache.py also rejects aliases with samefile',
    'lock_file_type': 'fdopen already refuses a FIFO lock as not seekable before the regular-file check',
}


def tracked_files():
    names = subprocess.run(['git', 'ls-files', '--cached', '--others', '--exclude-standard'], cwd=ROOT,
                           capture_output=True, text=True, check=True).stdout.splitlines()
    return [name for name in names if (ROOT / name).is_file()]


def run_suite(copy, pattern='test*.py'):
    environment = {key: value for key, value in os.environ.items() if key != 'MISSION_RANDOM_SEEDS'}
    return subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-f', '-p', pattern], cwd=copy,
                          capture_output=True, text=True, env=environment)


def judge(copy, hint):
    """Try the hinted file first; unless a test there fails by name, the whole suite decides.

    The whole suite shares one process, so its first failure must repeat with that file alone to count."""
    for pattern in ([hint] if hint and (copy / 'tests' / hint).is_file() else []) + ['test*.py']:
        result = run_suite(copy, pattern)
        caught = [line for line in result.stderr.splitlines() if line.startswith(('FAIL:', 'ERROR:'))]
        if result.returncode and caught:
            alone = pattern == 'test*.py' and catching_file(caught[0])
            if alone and not run_suite(copy, alone).returncode:
                return 'survived', 'only failed after other tests: ' + caught[0]
            return 'caught', caught[0]
    return ('caught', 'nonzero exit') if result.returncode else ('survived', '')


def catching_file(detail):
    """'FAIL: test_a (module.Class.test_a)' names module; a module that cannot load names itself."""
    match = re.match(r'(?:FAIL|ERROR): (\w+) \((?:unittest\.loader\._FailedTest|(\w+))\.', detail)
    return (match[2] or match[1]) + '.py' if match else None


def read_hints():
    return json.loads(HINTS.read_text(encoding='utf-8')) if HINTS.is_file() else {}


def write_hints(results, known):
    hints = {name: value for name, value in read_hints().items() if name in known}
    hints.update({name: catching_file(detail) for name, outcome, detail in results if outcome == 'caught' and catching_file(detail)})
    HINTS.write_text(json.dumps(hints, indent=2, sort_keys=True) + '\n', encoding='utf-8')


def run_mutant(mutant, names, hint=None):
    name, relative, original, replacement = mutant
    with tempfile.TemporaryDirectory() as temporary:
        copy = Path(temporary) / 'repo'
        for item in names:
            target = copy / item
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(ROOT / item, target)
        path = copy / PACKAGE / relative
        text = path.read_text(encoding='utf-8')
        if text.count(original) != 1:
            return name, 'not_applied', 'expected one match, found ' + str(text.count(original))
        path.write_text(text.replace(original, replacement), encoding='utf-8')
        return (name, *judge(copy, hint))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--jobs', type=int, default=min(4, os.cpu_count() or 1))
    parser.add_argument('--only', action='append', help='run only this mutant; repeatable')
    parser.add_argument('--no-hints', action='store_true', help='run the whole suite in order for every mutant')
    parser.add_argument('--update-hints', action='store_true', help='record which test file caught each mutant')
    args = parser.parse_args()
    known = {mutant[0] for mutant in MUTANTS}
    unknown = sorted(set(args.only or ()) - known)
    if unknown:
        parser.error('unknown mutant: ' + ', '.join(unknown))
    selected = [mutant for mutant in MUTANTS if not args.only or mutant[0] in args.only]
    names = tracked_files()
    hints = {} if args.no_hints else read_hints()
    with ThreadPoolExecutor(args.jobs) as pool:
        results = list(pool.map(lambda mutant: run_mutant(mutant, names, hints.get(mutant[0])), selected))
    if args.update_hints:
        write_hints(results, known)
    for name, outcome, detail in results:
        print(f'{outcome:12} {name}  {detail[:90]}')
    for name, reason in EQUIVALENT.items():
        print(f'{"equivalent":12} {name}  {reason}')
    bad = [name for name, outcome, _ in results if outcome != 'caught']
    print(f'{len(results) - len(bad)} of {len(results)} caught')
    return int(bool(bad))


if __name__ == '__main__':
    sys.exit(main())
