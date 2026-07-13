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

variable "log_retention_days" {
  type = number

  validation {
    condition = contains([
      1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1827, 3653
    ], var.log_retention_days)
    error_message = "log_retention_days must be a valid CloudWatch Logs retention value."
  }
}

variable "budget_limit_usd" {
  type        = number
  description = "Monthly AWS Budgets cost limit in USD for this environment."
  default     = 50

  validation {
    condition     = var.budget_limit_usd > 0 && var.budget_limit_usd <= 100000
    error_message = "budget_limit_usd must be between 0 (exclusive) and 100000."
  }
}

variable "budget_notification_email" {
  type        = string
  description = "Email for budget threshold alerts. Not a secret; leave empty to skip SNS email subscriber."
  default     = ""

  validation {
    condition     = var.budget_notification_email == "" || can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.budget_notification_email))
    error_message = "budget_notification_email must be empty or a valid email address."
  }
}

variable "tags" {
  type    = map(string)
  default = {}
}

locals {
  worker_log_group = "/aws/batch/${var.name_prefix}/video-processor"
  api_log_group    = "/aws/lambda/${var.name_prefix}-api"
}

resource "aws_cloudwatch_log_group" "batch_worker" {
  name              = local.worker_log_group
  retention_in_days = var.log_retention_days
  tags              = var.tags
}

# Secret container only — never store secret values in Terraform state.
resource "aws_secretsmanager_secret" "vi_tts" {
  name                    = "${var.name_prefix}/vi-tts"
  description             = "Vietnamese TTS API credential (value set out-of-band)"
  recovery_window_in_days = 0

  tags = var.tags
}

# ---------------------------------------------------------------------------
# AWS Budgets
#
# Notes / provider limitations:
# - aws_budgets_budget is an account-level resource (not VPC-scoped).
# - Cost and Usage Reports / Cost Anomaly Detection are separate products and
#   are not created here.
# - Email subscribers require manual confirmation in the recipient inbox the
#   first time AWS Budgets notifies them.
# - Budgets API eventual consistency can delay the first forecasted spend.
# ---------------------------------------------------------------------------

resource "aws_budgets_budget" "monthly" {
  name              = "${var.name_prefix}-monthly"
  budget_type       = "COST"
  limit_amount      = format("%.2f", var.budget_limit_usd)
  limit_unit        = "USD"
  time_unit         = "MONTHLY"
  time_period_start = "2026-01-01_00:00"

  cost_types {
    include_credit             = false
    include_discount           = true
    include_other_subscription = true
    include_recurring          = true
    include_refund             = false
    include_subscription       = true
    include_support            = true
    include_tax                = true
    include_upfront            = true
    use_amortized              = false
    use_blended                = false
  }

  dynamic "notification" {
    for_each = var.budget_notification_email != "" ? [1] : []

    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = 80
      threshold_type             = "PERCENTAGE"
      notification_type          = "ACTUAL"
      subscriber_email_addresses = [var.budget_notification_email]
    }
  }

  dynamic "notification" {
    for_each = var.budget_notification_email != "" ? [1] : []

    content {
      comparison_operator        = "GREATER_THAN"
      threshold                  = 100
      threshold_type             = "PERCENTAGE"
      notification_type          = "FORECASTED"
      subscriber_email_addresses = [var.budget_notification_email]
    }
  }
}

output "batch_worker_log_group_name" {
  value       = aws_cloudwatch_log_group.batch_worker.name
  description = "CloudWatch log group for Batch video workers."
}

output "batch_worker_log_group_arn" {
  value = aws_cloudwatch_log_group.batch_worker.arn
}

output "api_log_group_name" {
  value       = local.api_log_group
  description = "Expected Lambda API log group name (created by the API module)."
}

output "budget_name" {
  value       = aws_budgets_budget.monthly.name
  description = "AWS Budgets monthly cost budget name."
}

output "log_retention_days" {
  value = var.log_retention_days
}

output "vi_tts_secret_arn" {
  value       = aws_secretsmanager_secret.vi_tts.arn
  description = "ARN of the TTS secret container (value is not managed by Terraform)."
}

output "vi_tts_secret_name" {
  value       = aws_secretsmanager_secret.vi_tts.name
  description = "Name of the TTS secret container (value is not managed by Terraform)."
}
