# Cursor configuration

This directory is intentionally split by scope to reduce context usage.

## How context is kept small

- `00-core.mdc` is the only always-on rule.
- Language/service rules activate by file glob.
- `05-project-context.mdc` is opt-in; attach it only for cross-cutting architecture work.
- Commands contain workflows, not duplicated architecture.
- Agents are narrow reviewers; invoke only when their specialty is needed.
- The skill contains job-lifecycle invariants and should be used only for that workflow.

## Suggested workflow

1. Use Plan mode or `/plan-task`.
2. Implement one bounded task with `/implement-task`.
3. Run `/fix-checks`.
4. Use `/review-diff`.
5. For infrastructure, also use `/terraform-review`.
6. Start a fresh chat after a milestone and use `/compact-handoff`.

## Prompt pattern

Use:

`Goal + scope + acceptance criteria + constraints + validation`

Reference exact paths/symbols with `@` rather than pasting files. Do not attach the whole repository.

Example:

> Implement ownership checks for `GET /jobs/{jobId}` in `@apps/api/src/...`.
> Acceptance: another Cognito subject receives 404; owner receives the job.
> Keep the existing repository pattern. Add focused Vitest tests.
> Run the API lint, typecheck, and affected tests only.

## Maintenance

Delete stale rules. Keep rules under roughly 500 lines and preferably much shorter. Move detailed, changing architecture into `docs/` rather than always-on instructions.
