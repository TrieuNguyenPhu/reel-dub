# ReelDub

AWS-based AI video localization SaaS — localize authorized user videos into Vietnamese
(transcribe → translate → TTS → subtitles → FFmpeg render).

## Stack

| Area           | Choice                                                                      |
| -------------- | --------------------------------------------------------------------------- |
| Frontend       | `apps/web` — Next.js App Router, TypeScript, Tailwind CSS (static export)   |
| API            | `apps/api` — API Gateway HTTP API + Lambda handlers (TypeScript)            |
| Worker         | `workers/video-processor` — Python 3.12, FFmpeg/FFprobe (AWS Batch Fargate) |
| Contracts      | `packages/contracts` — shared job status + API DTO types                    |
| IaC            | `infrastructure` — Terraform modules + `environments/dev`                   |
| JS tooling     | pnpm, ESLint, Prettier, Vitest                                              |
| Python tooling | uv, Ruff, mypy, pytest                                                      |

## Current status

| Area | Maturity |
| ---- | -------- |
| Shared contracts | Job statuses and API DTOs in place |
| API (`apps/api`) | Job lifecycle services (create, upload, quota, Batch submit, download) with unit tests |
| Web (`apps/web`) | Static-export shell; contracts linked; product UI not built yet |
| Worker | Local POC pipeline + injectable AWS adapters (Transcribe, Translate, S3, DynamoDB, TTS); Batch image/entrypoint not wired yet |
| Terraform | Dev stack modules are real (VPC, S3, DynamoDB, Cognito, Batch, API GW, monitoring); Lambda still deploys a health stub |

See [docs/architecture.md](docs/architecture.md) and [docs/job-lifecycle.md](docs/job-lifecycle.md).

## Repository structure

```text
apps/
  web/                 Next.js static frontend (CloudFront in Terraform)
  api/                 Lambda HTTP API handlers
packages/
  contracts/           Shared TypeScript API & job status contracts
workers/
  video-processor/     Python Batch worker (local POC + AWS adapters)
infrastructure/
  environments/dev/    Dev Terraform root
  modules/             Networking, storage, database, auth, ECR, Batch, API, monitoring
docs/
  architecture.md
  job-lifecycle.md
```

## Prerequisites

- Node.js 20+
- [pnpm](https://pnpm.io/) 10+
- Python 3.12+
- [uv](https://astral.sh/uv)
- GNU Make (optional)
- FFmpeg / FFprobe on PATH for worker media tests and local pipeline runs

## Local setup

```bash
# Install JS workspace deps and Python worker deps
make setup

# Or manually:
pnpm install
cd workers/video-processor && uv sync --extra dev
```

Copy `.env.example` to `.env` and fill values when you wire AWS. Names only are listed; never commit secrets.

## Common commands

```bash
make format    # Prettier + Ruff format
make lint      # ESLint, Prettier check, Ruff, mypy
make test      # Vitest (all TS packages) + pytest
make typecheck # tsc + mypy
```

Without Make:

```bash
pnpm format
pnpm lint && pnpm exec prettier --check .
pnpm test
pnpm typecheck

cd workers/video-processor
uv run ruff check .
uv run ruff format .
uv run mypy src
uv run pytest
```

## Architecture

- Private S3 media under `users/{userId}/jobs/{jobId}/` (input / work / output)
- CloudFront for the static frontend
- Cognito User Pool for auth (API Gateway JWT authorizer)
- API Gateway HTTP API → Lambda
- DynamoDB On-Demand tables for users and video jobs
- AWS Batch (Fargate) for video processing; image in ECR
- CloudWatch log groups with finite retention
- No NAT Gateway; no EKS, RDS, ALB, EFS, OpenSearch, or MediaConvert

## CI/CD

GitHub Actions runs PR checks (pnpm, uv, Terraform validate, worker Docker build) and deploys
from protected `main` via AWS OIDC (no long-lived AWS keys). See
[docs/github-actions.md](docs/github-actions.md) for Environment variables, secrets policy, and
bootstrap steps.

## Non-goals (MVP)

NAT Gateway, EKS, RDS, ALB, EFS, OpenSearch, MediaConvert, GPU, lip-sync, voice cloning,
Douyin downloading, or watermark removal.
