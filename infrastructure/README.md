# ReelDub infrastructure

Terraform modules and the `environments/dev` root for the AWS MVP.

## Explicitly out of scope

NAT Gateway, interface VPC endpoints, EKS, RDS, ALB, EFS, OpenSearch, MediaConvert.

## Modules

| Module | Purpose |
| --- | --- |
| `networking` | VPC + public subnets + IGW + Batch SG (no inbound) |
| `storage` | Private media bucket, frontend bucket + CloudFront OAC, lifecycle |
| `database` | DynamoDB On-Demand `users` / `jobs` (PITR off in dev) |
| `auth` | Cognito user pool + public SPA client (no client secret) |
| `ecr` | video-processor repo + retain-N lifecycle |
| `batch` | Fargate compute env/queue/job def + service/execution/job roles |
| `api` | HTTP API + Cognito JWT + Lambda stub + Lambda execution role |
| `monitoring` | Finite log retention, AWS Budget, TTS secret *container* |
| `github_oidc` | GitHub Actions OIDC provider + least-privilege deploy roles (optional) |

## Secrets policy

Terraform **never** stores provider secrets or TTS API keys in variables or state.
A Secrets Manager secret *name/ARN* is created empty — set the value out-of-band:

```bash
aws secretsmanager put-secret-value \
  --secret-id "$(terraform -chdir=environments/dev output -raw vi_tts_secret_name)" \
  --secret-string 'YOUR_TTS_API_KEY'
```

Media objects use the job-scoped layout `users/{userId}/jobs/{jobId}/…`. Lifecycle
rules expire that prefix (plus legacy top-level `input/` / `work/` / `output/` prefixes).

## GitHub Actions deploy roles

When `github_repository` is set (for example `acme/reel-dub`), module `github_oidc` creates:

- ECR push role
- Frontend S3 + CloudFront invalidation role
- Terraform apply role (denies IAM user / access-key creation; no TTS secret value access)

Wire outputs into the GitHub `production` Environment variables. Full checklist:
[docs/github-actions.md](../docs/github-actions.md).

## AWS Budgets notes / limitations

- `aws_budgets_budget` is account-scoped (not VPC-scoped).
- First email notification requires subscriber confirmation.
- Cost Anomaly Detection / CUR are not provisioned here.
- Omit `budget_notification_email` to create a budget with no subscribers.

## Dev commands (do not deploy from CI accidentally)

Remote state is required. Copy the example backend config once:

```bash
cd infrastructure/environments/dev
cp backend.hcl.example backend.hcl   # edit bucket / key / lock table
```

From the repository root:

```bash
cd infrastructure/environments/dev

# Optional: copy example values (no secrets)
cp terraform.tfvars.example terraform.tfvars

terraform init -backend-config=backend.hcl
terraform fmt -recursive ../..
terraform validate

# Review only — this does not create resources until apply
terraform plan -out=tfplan

# Create resources when you are ready (manual / first bootstrap step)
terraform apply tfplan
```

For CI-style validate without touching remote state:

```bash
terraform -chdir=infrastructure/environments/dev init -backend=false
terraform -chdir=infrastructure/environments/dev validate
```

Equivalent one-liners:

```bash
terraform -chdir=infrastructure/environments/dev init -backend-config=backend.hcl
terraform -chdir=infrastructure/environments/dev fmt -recursive ../..
terraform -chdir=infrastructure/environments/dev validate
terraform -chdir=infrastructure/environments/dev plan -out=tfplan
terraform -chdir=infrastructure/environments/dev apply tfplan
```

## Post-apply checklist

1. Push the worker image to `ecr_repository_url`.
2. Set the TTS secret value out-of-band (command above).
3. Deploy the Next.js static export to `frontend_bucket_name` and invalidate CloudFront.
4. Update Cognito callback URLs with the CloudFront domain if needed.
