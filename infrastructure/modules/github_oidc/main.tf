terraform {
  required_version = ">= 1.5.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
  }
}

variable "name_prefix" {
  type = string

  validation {
    condition     = can(regex("^[a-z0-9-]+$", var.name_prefix))
    error_message = "name_prefix must contain only lowercase letters, numbers, and hyphens."
  }
}

variable "github_repository" {
  type        = string
  description = "GitHub repository in owner/name form trusted for OIDC (e.g. acme/reel-dub)."

  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "github_repository must be owner/name."
  }
}

variable "github_deploy_environment" {
  type        = string
  description = "GitHub Environment name required in the OIDC sub claim (manual approval gate)."
  default     = "production"

  validation {
    condition     = can(regex("^[A-Za-z0-9_-]+$", var.github_deploy_environment))
    error_message = "github_deploy_environment must be alphanumeric, underscore, or hyphen."
  }
}

variable "ecr_repository_arn" {
  type        = string
  description = "ARN of the video-processor ECR repository."
}

variable "frontend_bucket_arn" {
  type        = string
  description = "ARN of the frontend static assets bucket."
}

variable "cloudfront_distribution_arn" {
  type        = string
  description = "ARN of the frontend CloudFront distribution."
}

variable "terraform_state_bucket_arn" {
  type        = string
  description = "ARN of the remote Terraform state bucket. Empty skips state IAM grants."
  default     = ""
}

variable "terraform_state_lock_table_arn" {
  type        = string
  description = "ARN of the DynamoDB Terraform state lock table. Empty skips lock IAM grants."
  default     = ""
}

variable "tags" {
  type    = map(string)
  default = {}
}

data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

locals {
  oidc_provider_url = "token.actions.githubusercontent.com"
  oidc_audience     = "sts.amazonaws.com"
  # Restrict assume-role to the protected GitHub Environment (approval required).
  deploy_sub = "repo:${var.github_repository}:environment:${var.github_deploy_environment}"
  account_id = data.aws_caller_identity.current.account_id
  partition  = data.aws_partition.current.partition
}

resource "aws_iam_openid_connect_provider" "github" {
  url = "https://${local.oidc_provider_url}"

  client_id_list = [local.oidc_audience]

  # GitHub Actions OIDC thumbprint (documented by AWS / GitHub).
  thumbprint_list = ["6938fd4d98bab03faadb97b34396831e3780aea1"]

  tags = merge(var.tags, {
    Name = "${var.name_prefix}-github-oidc"
  })
}

data "aws_iam_policy_document" "oidc_trust" {
  statement {
    sid     = "GitHubActionsOidc"
    effect  = "Allow"
    actions = ["sts:AssumeRoleWithWebIdentity"]

    principals {
      type        = "Federated"
      identifiers = [aws_iam_openid_connect_provider.github.arn]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_provider_url}:aud"
      values   = [local.oidc_audience]
    }

    condition {
      test     = "StringEquals"
      variable = "${local.oidc_provider_url}:sub"
      values   = [local.deploy_sub]
    }
  }
}

# ---------------------------------------------------------------------------
# ECR push role — build/push worker image only
# ---------------------------------------------------------------------------

resource "aws_iam_role" "ecr_push" {
  name               = "${var.name_prefix}-gha-ecr-push"
  assume_role_policy = data.aws_iam_policy_document.oidc_trust.json

  tags = merge(var.tags, {
    Name = "${var.name_prefix}-gha-ecr-push"
    Role = "github-actions-ecr"
  })
}

resource "aws_iam_role_policy" "ecr_push" {
  name = "ecr-push"
  role = aws_iam_role.ecr_push.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid      = "EcrAuthToken"
        Effect   = "Allow"
        Action   = ["ecr:GetAuthorizationToken"]
        Resource = "*"
      },
      {
        Sid    = "EcrPushPull"
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:GetDownloadUrlForLayer",
          "ecr:BatchGetImage",
          "ecr:PutImage",
          "ecr:InitiateLayerUpload",
          "ecr:UploadLayerPart",
          "ecr:CompleteLayerUpload",
          "ecr:DescribeRepositories",
          "ecr:DescribeImages",
        ]
        Resource = var.ecr_repository_arn
      },
    ]
  })
}

# ---------------------------------------------------------------------------
# Frontend deploy role — S3 sync + optional CloudFront invalidation
# ---------------------------------------------------------------------------

resource "aws_iam_role" "frontend_deploy" {
  name               = "${var.name_prefix}-gha-frontend"
  assume_role_policy = data.aws_iam_policy_document.oidc_trust.json

  tags = merge(var.tags, {
    Name = "${var.name_prefix}-gha-frontend"
    Role = "github-actions-frontend"
  })
}

resource "aws_iam_role_policy" "frontend_deploy" {
  name = "frontend-deploy"
  role = aws_iam_role.frontend_deploy.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "FrontendBucketList"
        Effect = "Allow"
        Action = [
          "s3:ListBucket",
          "s3:GetBucketLocation",
        ]
        Resource = var.frontend_bucket_arn
      },
      {
        Sid    = "FrontendObjectReadWrite"
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:DeleteObject",
        ]
        Resource = "${var.frontend_bucket_arn}/*"
      },
      {
        Sid      = "CloudFrontInvalidate"
        Effect   = "Allow"
        Action   = ["cloudfront:CreateInvalidation", "cloudfront:GetInvalidation"]
        Resource = var.cloudfront_distribution_arn
      },
    ]
  })
}

# ---------------------------------------------------------------------------
# Terraform apply role — manage reel-dub stack + own IAM roles (name-prefixed)
# ---------------------------------------------------------------------------

resource "aws_iam_role" "terraform_apply" {
  name               = "${var.name_prefix}-gha-terraform"
  assume_role_policy = data.aws_iam_policy_document.oidc_trust.json

  tags = merge(var.tags, {
    Name = "${var.name_prefix}-gha-terraform"
    Role = "github-actions-terraform"
  })
}

resource "aws_iam_role_policy" "terraform_apply" {
  name = "terraform-apply"
  role = aws_iam_role.terraform_apply.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [
        {
          Sid    = "ManageTaggedStackServices"
          Effect = "Allow"
          Action = [
            "ec2:*",
            "s3:*",
            "dynamodb:*",
            "cognito-idp:*",
            "ecr:*",
            "batch:*",
            "lambda:*",
            "apigateway:*",
            "logs:*",
            "cloudfront:*",
            "budgets:*",
            "sns:*",
            "secretsmanager:CreateSecret",
            "secretsmanager:DescribeSecret",
            "secretsmanager:GetResourcePolicy",
            "secretsmanager:PutResourcePolicy",
            "secretsmanager:DeleteResourcePolicy",
            "secretsmanager:DeleteSecret",
            "secretsmanager:TagResource",
            "secretsmanager:UntagResource",
            "secretsmanager:UpdateSecret",
            "secretsmanager:ListSecrets",
            # Never grant secretsmanager:GetSecretValue / PutSecretValue for TTS values.
            "iam:GetRole",
            "iam:GetRolePolicy",
            "iam:GetOpenIDConnectProvider",
            "iam:ListRolePolicies",
            "iam:ListAttachedRolePolicies",
            "iam:ListInstanceProfilesForRole",
            "iam:TagOpenIDConnectProvider",
            "iam:UntagOpenIDConnectProvider",
            "iam:CreateServiceLinkedRole",
          ]
          Resource = "*"
        },
        {
          Sid    = "ManagePrefixedIamRoles"
          Effect = "Allow"
          Action = [
            "iam:CreateRole",
            "iam:DeleteRole",
            "iam:UpdateRole",
            "iam:UpdateAssumeRolePolicy",
            "iam:PutRolePolicy",
            "iam:DeleteRolePolicy",
            "iam:AttachRolePolicy",
            "iam:DetachRolePolicy",
            "iam:PassRole",
            "iam:TagRole",
            "iam:UntagRole",
          ]
          Resource = "arn:${local.partition}:iam::${local.account_id}:role/${var.name_prefix}-*"
        },
        {
          Sid    = "ManageGithubOidcProvider"
          Effect = "Allow"
          Action = [
            "iam:CreateOpenIDConnectProvider",
            "iam:DeleteOpenIDConnectProvider",
            "iam:UpdateOpenIDConnectProviderThumbprint",
            "iam:AddClientIDToOpenIDConnectProvider",
            "iam:RemoveClientIDFromOpenIDConnectProvider",
          ]
          Resource = aws_iam_openid_connect_provider.github.arn
        },
        {
          Sid    = "DenyLongLivedAccessKeys"
          Effect = "Deny"
          Action = [
            "iam:CreateAccessKey",
            "iam:UpdateAccessKey",
            "iam:CreateUser",
            "iam:CreateLoginProfile",
          ]
          Resource = "*"
        },
      ],
      var.terraform_state_bucket_arn != "" ? [
        {
          Sid    = "TerraformStateBucket"
          Effect = "Allow"
          Action = [
            "s3:ListBucket",
            "s3:GetBucketVersioning",
          ]
          Resource = var.terraform_state_bucket_arn
        },
        {
          Sid    = "TerraformStateObjects"
          Effect = "Allow"
          Action = [
            "s3:GetObject",
            "s3:PutObject",
            "s3:DeleteObject",
          ]
          Resource = "${var.terraform_state_bucket_arn}/*"
        },
      ] : [],
      var.terraform_state_lock_table_arn != "" ? [
        {
          Sid    = "TerraformStateLock"
          Effect = "Allow"
          Action = [
            "dynamodb:DescribeTable",
            "dynamodb:GetItem",
            "dynamodb:PutItem",
            "dynamodb:DeleteItem",
          ]
          Resource = var.terraform_state_lock_table_arn
        },
      ] : [],
    )
  })
}

output "oidc_provider_arn" {
  value       = aws_iam_openid_connect_provider.github.arn
  description = "GitHub Actions OIDC provider ARN."
}

output "ecr_push_role_arn" {
  value       = aws_iam_role.ecr_push.arn
  description = "Least-privilege role for pushing the worker image to ECR."
}

output "frontend_deploy_role_arn" {
  value       = aws_iam_role.frontend_deploy.arn
  description = "Least-privilege role for frontend S3 sync and CloudFront invalidation."
}

output "terraform_apply_role_arn" {
  value       = aws_iam_role.terraform_apply.arn
  description = "Least-privilege role for terraform plan/apply from GitHub Actions."
}
