# Review brief — <mission-id>

For a reader who has not seen the implementation discussion. Use it in proportion to risk; small low-risk work needs none. Mission Control cannot prove this review was independent.

## Give the reviewer

- Original request and exclusions:
- Acceptance criteria and the checks mapped to each:
- Changes to inspect (paths or commit range):
- Labels from `handoff`: `red_green`, exemptions, `manual_evidence_only`, open scope observations:

## Ask the reviewer

1. What would you still need to ask before building or accepting this?
2. Which failure would no declared check catch?
3. Does each test check behavior, or does it mirror the implementation?
4. Does the combined outcome satisfy the original request?

## Record

- Reviewer and how it was isolated (subagent, new session, or none available):
- Host metadata if supplied, using the bounded fields in `templates/provenance.json`:
- Stable finding keys, severity, current check references and disposition:
- Findings, each citing `path:line`; a finding without a citation does not count:
- What was not reviewed:
