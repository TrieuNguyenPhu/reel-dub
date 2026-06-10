Implement the currently requested task.

- Read the approved plan or infer the smallest safe plan.
- Inspect relevant files before editing.
- Change only files required for the task.
- Reuse existing patterns and dependencies.
- Add/update focused tests with the behavior change.
- Run targeted format/lint/type/test commands first.
- Fix failures caused by this change.
- Review the final diff for secrets, broad IAM, unbounded retries, duplicate job submission, and unnecessary cost.
- Do not run destructive commands or deploy/apply infrastructure.
- Finish with changed files, commands/results, and remaining risks.
