---
name: aws-video-job
description: Use when implementing or reviewing the lifecycle of an uploaded video localization job.
---

# Job invariants

- Identity comes from verified Cognito claims.
- Job ownership is checked on every API operation.
- Input bytes go browser -> private S3 using a short-lived presigned PUT.
- `complete-upload` verifies the object before compute submission.
- Quota reservation and job submission are idempotent.
- Worker validates real media before paid APIs.
- State transitions use conditional writes.
- Artifacts remain under `users/{userId}/jobs/{jobId}/`.
- Retries resume only from hash-valid checkpoints.
- Terminal states do not regress.
- Download uses a short-lived presigned GET.
- Input/work/output objects expire through lifecycle policies.

# Review sequence

1. Trace create, upload, completion, submission, processing, completion/failure, download, and deletion.
2. Identify every retry and repeated-request boundary.
3. Check ownership and prefix construction.
4. Check quota and state atomicity.
5. Check compute timeout, Spot interruption, and cleanup.
6. Check what is logged and returned to clients.
7. Add focused tests for broken invariants.
