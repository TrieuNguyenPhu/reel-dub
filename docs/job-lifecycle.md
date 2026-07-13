# Job lifecycle

## Statuses

Shared between API and worker via `packages/contracts` / `JobStatus`:

`PENDING` → `UPLOADED` → `QUEUED` → `PROCESSING` → `COMPLETED` | `FAILED` | `CANCELLED`

Terminal states do not regress.

## Happy path

1. **Create job** — Authenticated user creates a job; monthly quota increments atomically with the job write. API returns a short-lived S3 presigned PUT and job metadata (never raw object keys to clients beyond upload URL).
2. **Upload** — Browser PUTs bytes directly to S3 under `users/{userId}/jobs/{jobId}/input/...`.
3. **Complete upload** — API `HeadObject`-verifies size/content-type, then submits AWS Batch and transitions toward `QUEUED` / processing with conditional writes.
4. **Process** — Worker validates media before paid APIs, writes hash-verified checkpoints, uploads artifacts under the same job prefix, sets `outputObjectKey` to `.../output/dubbed.mp4` on success.
5. **Download** — Client requests download; API issues a short-lived presigned GET only for owned `COMPLETED` jobs.

## Invariants

- Identity comes from verified Cognito claims; never trust `userId` from bodies.
- Ownership is checked on every job mutation and read.
- Quota and Batch submission are idempotent under retries.
- Retries resume only from hash-valid checkpoints.
- Soft cancel does not currently terminate an in-flight Batch task (known MVP gap).
- Input/work/output objects expire via S3 lifecycle (see storage module).

## Failure and retry

- Failed jobs may be retried without consuming additional monthly quota.
- Conditional DynamoDB transitions prevent duplicate successful submits from racing writers where implemented.
- Worker stages skip only when checkpoint input hashes still match.
