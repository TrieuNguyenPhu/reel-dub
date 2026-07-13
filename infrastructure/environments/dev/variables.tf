variable "aws_region" {
  type        = string
  description = "AWS region for the development environment."
  default     = "us-east-1"

  validation {
    condition     = can(regex("^[a-z]{2}-[a-z]+-[0-9]+$", var.aws_region))
    error_message = "aws_region must look like us-east-1."
  }
}

variable "project_name" {
  type        = string
  description = "Project name used for resource naming."
  default     = "reel-dub"

  validation {
    condition     = can(regex("^[a-z0-9-]+$", var.project_name))
    error_message = "project_name must contain only lowercase letters, numbers, and hyphens."
  }
}

variable "environment" {
  type        = string
  description = "Deployment environment name."
  default     = "dev"

  validation {
    condition     = var.environment == "dev"
    error_message = "This root module is only for the dev environment."
  }
}

variable "vpc_cidr" {
  type        = string
  description = "VPC CIDR for the public-only MVP network."
  default     = "10.20.0.0/16"

  validation {
    condition     = can(cidrnetmask(var.vpc_cidr))
    error_message = "vpc_cidr must be a valid IPv4 CIDR."
  }
}

variable "public_subnet_cidrs" {
  type        = list(string)
  description = "Public subnet CIDRs (no private subnets / NAT in MVP)."
  default     = ["10.20.1.0/24", "10.20.2.0/24"]

  validation {
    condition     = length(var.public_subnet_cidrs) >= 1 && length(var.public_subnet_cidrs) <= 3
    error_message = "Provide 1–3 public subnet CIDRs."
  }
}

variable "input_prefix" {
  type    = string
  default = "input/"

  validation {
    condition     = endswith(var.input_prefix, "/")
    error_message = "input_prefix must end with /."
  }
}

variable "work_prefix" {
  type    = string
  default = "work/"

  validation {
    condition     = endswith(var.work_prefix, "/")
    error_message = "work_prefix must end with /."
  }
}

variable "output_prefix" {
  type    = string
  default = "output/"

  validation {
    condition     = endswith(var.output_prefix, "/")
    error_message = "output_prefix must end with /."
  }
}

variable "input_expiration_days" {
  type    = number
  default = 7

  validation {
    condition     = var.input_expiration_days >= 1
    error_message = "input_expiration_days must be >= 1."
  }
}

variable "work_expiration_days" {
  type    = number
  default = 7

  validation {
    condition     = var.work_expiration_days >= 1
    error_message = "work_expiration_days must be >= 1."
  }
}

variable "output_expiration_days" {
  type    = number
  default = 30

  validation {
    condition     = var.output_expiration_days >= 1
    error_message = "output_expiration_days must be >= 1."
  }
}

variable "dynamodb_point_in_time_recovery" {
  type        = bool
  description = "Enable DynamoDB PITR. Disabled for the cost-sensitive dev environment."
  default     = false
}

variable "cognito_callback_urls" {
  type    = list(string)
  default = ["http://localhost:3000/", "https://localhost:3000/"]

  validation {
    condition     = length(var.cognito_callback_urls) > 0
    error_message = "cognito_callback_urls must not be empty."
  }
}

variable "cognito_logout_urls" {
  type    = list(string)
  default = ["http://localhost:3000/", "https://localhost:3000/"]

  validation {
    condition     = length(var.cognito_logout_urls) > 0
    error_message = "cognito_logout_urls must not be empty."
  }
}

variable "ecr_retain_image_count" {
  type    = number
  default = 10

  validation {
    condition     = var.ecr_retain_image_count >= 1 && var.ecr_retain_image_count <= 50
    error_message = "ecr_retain_image_count must be between 1 and 50."
  }
}

variable "log_retention_days" {
  type        = number
  description = "Finite CloudWatch Logs retention for Lambda and Batch workers."
  default     = 14

  validation {
    condition = contains([
      1, 3, 5, 7, 14, 30, 60, 90, 120, 150, 180, 365, 400, 545, 731, 1827, 3653
    ], var.log_retention_days)
    error_message = "log_retention_days must be a CloudWatch-supported retention value."
  }
}

variable "batch_image_tag" {
  type        = string
  description = "Container image tag for the Batch job definition (push image before submit)."
  default     = "latest"
}

variable "batch_vcpu" {
  type    = string
  default = "1"

  validation {
    condition     = contains(["0.25", "0.5", "1", "2", "4"], var.batch_vcpu)
    error_message = "batch_vcpu must be a valid Fargate vCPU value."
  }
}

variable "batch_memory" {
  type    = string
  default = "2048"
}

variable "batch_max_vcpus" {
  type    = number
  default = 4

  validation {
    condition     = var.batch_max_vcpus >= 1
    error_message = "batch_max_vcpus must be >= 1."
  }
}

variable "budget_limit_usd" {
  type        = number
  description = "Monthly AWS Budgets soft limit for this environment (USD)."
  default     = 50

  validation {
    condition     = var.budget_limit_usd > 0
    error_message = "budget_limit_usd must be greater than 0."
  }
}

variable "budget_notification_email" {
  type        = string
  description = "Optional email for budget alerts. Leave empty to create the budget without subscribers."
  default     = ""

  validation {
    condition     = var.budget_notification_email == "" || can(regex("^[^@\\s]+@[^@\\s]+\\.[^@\\s]+$", var.budget_notification_email))
    error_message = "budget_notification_email must be empty or a valid email."
  }
}

variable "github_repository" {
  type        = string
  description = "GitHub repository (owner/name) for Actions OIDC trust. Empty disables the github_oidc module."
  default     = ""

  validation {
    condition     = var.github_repository == "" || can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "github_repository must be empty or owner/name."
  }
}

variable "github_deploy_environment" {
  type        = string
  description = "GitHub Environment name required on OIDC assume-role (use required reviewers for production)."
  default     = "production"

  validation {
    condition     = can(regex("^[A-Za-z0-9_-]+$", var.github_deploy_environment))
    error_message = "github_deploy_environment must be alphanumeric, underscore, or hyphen."
  }
}

variable "terraform_state_bucket_arn" {
  type        = string
  description = "ARN of the remote Terraform state bucket granted to the GitHub terraform role. Empty skips those grants."
  default     = ""
}

variable "terraform_state_lock_table_arn" {
  type        = string
  description = "ARN of the DynamoDB state lock table granted to the GitHub terraform role. Empty skips those grants."
  default     = ""
}
