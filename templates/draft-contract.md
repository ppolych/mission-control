# Mission Contract Draft — <mission-id>

Questions to answer yourself before `init`, after inspecting the workspace and relevant prior lessons. Do not ask the user
to fill this in. It is a drafting aid, not a command, an approval gate or part of the contract. Read-only requests stay
read-only, and existing authorization applies.

## 1. What is the goal as the user will check it?

- The request word for word (`request.text`), the documents it relies on (`sources`), what it excludes:
- Words that allow two results, and the one you chose (`readings`):
- The observable combined outcome:

## 2. Which constraints apply?

- Workspace evidence: paths, conventions, existing tests, code the change affects:
- User constraints, assumptions that matter, and prior lessons that change a criterion:
- Reason for any refactor or new abstraction (`change-necessity.md`):

## 3. Which risky boundaries exist?

- External actions or irreversible effects, and the authorization for them:
- Mode: controlled for interactive or sensitive work, autonomous for sandbox or CI:
- Per step: risk, needs_approval and exact planned commands (or []):

## 4. Which observable criteria prove each step?

- Per criterion: the words it stands for (`quotes`), a GIVEN/WHEN/THEN outcome with failure cases
  ([examples](acceptance-scenarios.md)), its steps, check indices and evidence kinds:
- Per writing step: `test_first`, or `test_first_exempt` with a reason:
- What is still unclear, and which failure would no check catch? (Use a fresh reader in proportion to risk.)

## 5. Which checks can safely rerun?

- Exact argv checks and why repeating them has no side effects; those over 60 seconds with their `verify_timeout`:
- Watched inputs, declared writes, network and external effects; what would settle an interrupted effect:
- Files cited as evidence, which must stay present through the final review:
- Optional exact validation, by default only on the last step (`validation-step.json`):

After `init`, `evidence-audit` lists the structural links between criteria, steps and checks. They are no verdict.
Keep the active step's [execution brief](execution-brief.md) small, and record consequential decisions in the mission's
decision log with their rationale, cost if wrong and revisit trigger.
