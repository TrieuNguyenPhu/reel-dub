# GitHub Actions CI/CD

Pull request checks and production deploys for ReelDub. Deployments authenticate to AWS with
**GitHub OIDC** (no long-lived `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`).

## Workflows

| Workflow | Trigger | Purpose |
| --- | --- | --- |
| [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) | `pull_request`, `push` to `main` | Lint, typecheck, tests, Terraform fmt/validate, worker Docker build |
| [`.github/workflows/deploy.yml`](../.github/workflows/deploy.yml) | `push` to `main`, `workflow_dispatch` | OIDC deploy: Terraform apply → ECR push → frontend upload |

### Concurrency

- **CI**: `ci-<workflow>-<ref>` with `cancel-in-progress: true` (superseded PR runs cancel).
- **Deploy**: `production-deploy` with `cancel-in-progress: false` so two production deploys never run at once and an in-flight apply is not cancelled.

### Production approval

The deploy jobs use the GitHub Environment named **`production`**. Configure **required reviewers**
on that environment so each production deploy waits for manual approval.

OIDC trust is scoped to `repo:<owner>/<name>:environment:production` (see Terraform
`github_oidc` module).

Terraform apply runs **only** when `github.ref == refs/heads/main` (protected main).

### CloudFront invalidation

Frontend assets are always built and synced to S3 on deploy. CloudFront invalidation runs
after every successful S3 sync so `workflow_dispatch` and env-only rebuilds stay consistent.

## Bootstrap (one-time)

1. Create a remote Terraform state bucket + DynamoDB lock table (out of band).
2. Copy `infrastructure/environments/dev/backend.hcl.example` → `backend.hcl` and set values.
3. Set `github_repository` (and optional state ARNs) in a local `terraform.tfvars`.
4. Apply once with **admin / break-glass** credentials to create the stack and OIDC roles:

   ```bash
   cd infrastructure/environments/dev
   terraform init -backend-config=backend.hcl
   terraform apply
   ```

5. Copy Terraform outputs into GitHub Environment **variables** (see below).
6. In GitHub → Settings → Environments → **production**:
   - add required reviewers
   - restrict **Deployment branches** to `main` only (OIDC trust alone is not a branch lock)
   - add the Environment variables listed below
7. Protect the `main` branch (required status checks from `CI`).

Do **not** store long-lived AWS access keys in GitHub Secrets.

## GitHub Environment variables

Set these on the **`production`** environment (and optionally at repository level where noted).
None of these are credentials; they are resource identifiers and public SPA config.

| Variable | Required by | Description |
| --- | --- | --- |
| `AWS_REGION` | all deploy jobs | AWS region (e.g. `us-east-1`) |
| `AWS_ROLE_ARN_TERRAFORM` | Terraform job | Output `github_actions_terraform_apply_role_arn` |
| `AWS_ROLE_ARN_ECR` | worker image job | Output `github_actions_ecr_push_role_arn` |
| `AWS_ROLE_ARN_FRONTEND` | frontend job | Output `github_actions_frontend_deploy_role_arn` |
| `TF_STATE_BUCKET` | Terraform job | S3 bucket for remote state |
| `TF_STATE_KEY` | Terraform job | Object key (e.g. `reel-dub/dev/terraform.tfstate`) |
| `TF_STATE_REGION` | Terraform job | State bucket region |
| `TF_STATE_LOCK_TABLE` | Terraform job | DynamoDB lock table name |
| `TF_GITHUB_REPOSITORY` | Terraform job | `owner/name` for OIDC trust (**required**; empty destroys OIDC roles) |
| `TF_COGNITO_CALLBACK_URLS` | Terraform job | JSON list, e.g. `["https://app.example.com/"]` (**required**) |
| `TF_COGNITO_LOGOUT_URLS` | Terraform job | JSON list of logout URLs (**required**) |
| `TF_GITHUB_DEPLOY_ENVIRONMENT` | Terraform job | Optional; defaults to `production` |
| `TF_STATE_BUCKET_ARN` | Terraform job | Optional state bucket ARN for IAM grants |
| `TF_STATE_LOCK_TABLE_ARN` | Terraform job | Optional lock table ARN for IAM grants |
| `TF_BUDGET_NOTIFICATION_EMAIL` | Terraform job | Optional budget alert email |
| `ECR_REPOSITORY_URL` | worker image job | Output `ecr_repository_url` |
| `FRONTEND_BUCKET_NAME` | frontend job | Output `frontend_bucket_name` |
| `CLOUDFRONT_DISTRIBUTION_ID` | frontend job | Output `cloudfront_distribution_id` |
| `NEXT_PUBLIC_API_BASE_URL` | frontend build | Public API base URL |
| `NEXT_PUBLIC_COGNITO_USER_POOL_ID` | frontend build | Cognito user pool ID |
| `NEXT_PUBLIC_COGNITO_CLIENT_ID` | frontend build | Cognito SPA client ID (not a secret) |
| `NEXT_PUBLIC_COGNITO_REGION` | frontend build | Cognito region |
| `NEXT_PUBLIC_CLOUDFRONT_DOMAIN` | frontend build | CloudFront domain name |

## GitHub Secrets

| Secret | Required? | Notes |
| --- | --- | --- |
| _(none for AWS auth)_ | — | Prefer OIDC roles above. Do **not** add `AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY`. |
| TTS / provider API keys | No (CI/CD) | Set in AWS Secrets Manager out of band (`vi_tts_secret_name`), never in GitHub. |

If you later need a non-AWS secret for a build step, store it as an Environment secret and
reference it with `${{ secrets.NAME }}` — never `echo` or log the value.

## Least-privilege deploy roles

Terraform module `infrastructure/modules/github_oidc` creates three roles (when
`github_repository` is set):

| Role | Purpose |
| --- | --- |
| `*-gha-ecr-push` | ECR auth + push/pull on the video-processor repository only |
| `*-gha-frontend` | S3 sync on the frontend bucket + CloudFront invalidation on that distribution |
| `*-gha-terraform` | Manage the ReelDub stack; IAM limited to `${name_prefix}-*` roles; **denies** creating IAM users / long-lived access keys; does not grant `secretsmanager:GetSecretValue` / `PutSecretValue` |

## Security notes

- Action versions are pinned to full commit SHAs.
- Deploy jobs request `id-token: write` only (for OIDC).
- Workflows avoid printing account IDs (`mask-aws-account-id: true`) and avoid verbose AWS/Terraform debug logs.
- PR CI never assumes AWS roles.
