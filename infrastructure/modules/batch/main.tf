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

variable "vpc_id" {
  type = string
}

variable "subnet_ids" {
  type = list(string)

  validation {
    condition     = length(var.subnet_ids) >= 1
    error_message = "At least one subnet is required for Batch."
  }
}

variable "security_group_ids" {
  type = list(string)

  validation {
    condition     = length(var.security_group_ids) >= 1
    error_message = "At least one security group is required for Batch tasks."
  }
}

variable "ecr_repository_arn" {
  type = string
}

variable "ecr_repository_url" {
  type = string
}

variable "media_bucket_arn" {
  type = string
}

variable "media_bucket_id" {
  type = string
}

variable "jobs_table_arn" {
  type = string
}

variable "jobs_table_name" {
  type        = string
  description = "DynamoDB jobs table name exposed to the worker container."
}

variable "input_prefix" {
  type = string
}

variable "work_prefix" {
  type = string
}

variable "output_prefix" {
  type = string
}

variable "log_group_name" {
  type = string
}

variable "image_tag" {
  type    = string
  default = "latest"
}

variable "vcpu" {
  type    = string
  default = "1"

  validation {
    condition     = contains(["0.25", "0.5", "1", "2", "4"], var.vcpu)
    error_message = "vcpu must be a supported Fargate value."
  }
}

variable "memory" {
  type    = string
  default = "2048"

  validation {
    condition     = can(regex("^[0-9]+$", var.memory))
    error_message = "memory must be a numeric string in MiB."
  }
}

variable "max_vcpus" {
  type    = number
  default = 4

  validation {
    condition     = var.max_vcpus >= 1 && var.max_vcpus <= 256
    error_message = "max_vcpus must be between 1 and 256."
  }
}

variable "tts_secret_arn" {
  type        = string
  description = "Secrets Manager secret ARN for TTS API credentials. Empty to skip IAM grant."
  default     = ""
}

variable "tts_secret_name" {
  type        = string
  description = "Secrets Manager secret name (not the secret value) injected as VI_TTS_SECRET_NAME."
  default     = ""
}

variable "tags" {
  type    = map(string)
  default = {}
}

data "aws_region" "current" {}
data "aws_caller_identity" "current" {}
data "aws_partition" "current" {}

locals {
  # Worker may read/write only job-scoped prefixes (and the users/ layout used by adapters).
  media_object_arns = [
    "${var.media_bucket_arn}/${var.input_prefix}*",
    "${var.media_bucket_arn}/${var.work_prefix}*",
    "${var.media_bucket_arn}/${var.output_prefix}*",
    "${var.media_bucket_arn}/users/*",
  ]
}

# ---------------------------------------------------------------------------
# Batch service role
# ---------------------------------------------------------------------------

resource "aws_iam_role" "batch_service" {
  name = "${var.name_prefix}-batch-service"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "batch.amazonaws.com"
      }
      Action = "sts:AssumeRole"
    }]
  })

  tags = var.tags
}

resource "aws_iam_role_policy_attachment" "batch_service" {
  role       = aws_iam_role.batch_service.name
  policy_arn = "arn:${data.aws_partition.current.partition}:iam::aws:policy/service-role/AWSBatchServiceRole"
}

# ---------------------------------------------------------------------------
# Batch task execution role (ECR pull + CloudWatch logs)
# ---------------------------------------------------------------------------

resource "aws_iam_role" "batch_task_execution" {
  name = "${var.name_prefix}-batch-task-execution"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "ecs-tasks.amazonaws.com"
      }
      Action = "sts:AssumeRole"
    }]
  })

  tags = var.tags
}

resource "aws_iam_role_policy" "batch_task_execution" {
  name = "${var.name_prefix}-batch-task-execution"
  role = aws_iam_role.batch_task_execution.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid    = "EcrAuth"
        Effect = "Allow"
        Action = [
          "ecr:GetAuthorizationToken",
        ]
        Resource = "*"
      },
      {
        Sid    = "EcrPull"
        Effect = "Allow"
        Action = [
          "ecr:BatchCheckLayerAvailability",
          "ecr:GetDownloadUrlForLayer",
          "ecr:BatchGetImage",
        ]
        Resource = var.ecr_repository_arn
      },
      {
        Sid    = "Logs"
        Effect = "Allow"
        Action = [
          "logs:CreateLogStream",
          "logs:PutLogEvents",
        ]
        Resource = "arn:${data.aws_partition.current.partition}:logs:${data.aws_region.current.name}:${data.aws_caller_identity.current.account_id}:log-group:${var.log_group_name}:*"
      }
    ]
  })
}

# ---------------------------------------------------------------------------
# Video worker job role (application permissions)
# ---------------------------------------------------------------------------

resource "aws_iam_role" "video_worker" {
  name = "${var.name_prefix}-video-worker"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect = "Allow"
      Principal = {
        Service = "ecs-tasks.amazonaws.com"
      }
      Action = "sts:AssumeRole"
    }]
  })

  tags = var.tags
}

resource "aws_iam_role_policy" "video_worker" {
  name = "${var.name_prefix}-video-worker"
  role = aws_iam_role.video_worker.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = concat(
      [
        {
          Sid      = "S3ListBucketScoped"
          Effect   = "Allow"
          Action   = ["s3:ListBucket"]
          Resource = var.media_bucket_arn
          Condition = {
            StringLike = {
              "s3:prefix" = [
                var.input_prefix,
                "${trimsuffix(var.input_prefix, "/")}/*",
                var.work_prefix,
                "${trimsuffix(var.work_prefix, "/")}/*",
                var.output_prefix,
                "${trimsuffix(var.output_prefix, "/")}/*",
                "users/",
                "users/*",
              ]
            }
          }
        },
        {
          Sid    = "S3ObjectAccessScoped"
          Effect = "Allow"
          Action = [
            "s3:GetObject",
            "s3:PutObject",
            "s3:DeleteObject",
            "s3:AbortMultipartUpload",
          ]
          Resource = local.media_object_arns
        },
        {
          Sid    = "JobsTableAccess"
          Effect = "Allow"
          Action = [
            "dynamodb:GetItem",
            "dynamodb:UpdateItem",
            "dynamodb:PutItem",
            "dynamodb:Query",
          ]
          Resource = [
            var.jobs_table_arn,
            "${var.jobs_table_arn}/index/*",
          ]
        },
        {
          Sid    = "Transcribe"
          Effect = "Allow"
          Action = [
            "transcribe:StartTranscriptionJob",
            "transcribe:GetTranscriptionJob",
          ]
          Resource = "*"
        },
        {
          Sid    = "Translate"
          Effect = "Allow"
          Action = [
            "translate:TranslateText",
          ]
          Resource = "*"
        },
      ],
      var.tts_secret_arn != "" ? [
        {
          Sid      = "ReadTtsSecret"
          Effect   = "Allow"
          Action   = ["secretsmanager:GetSecretValue"]
          Resource = var.tts_secret_arn
        }
      ] : []
    )
  })
}

# ---------------------------------------------------------------------------
# Compute environment / queue / job definition
# ---------------------------------------------------------------------------

resource "aws_batch_compute_environment" "fargate" {
  compute_environment_name = "${var.name_prefix}-fargate"
  type                     = "MANAGED"
  state                    = "ENABLED"
  service_role             = aws_iam_role.batch_service.arn

  compute_resources {
    type               = "FARGATE"
    max_vcpus          = var.max_vcpus
    subnets            = var.subnet_ids
    security_group_ids = var.security_group_ids
  }

  depends_on = [aws_iam_role_policy_attachment.batch_service]

  tags = var.tags
}

resource "aws_batch_job_queue" "video" {
  name     = "${var.name_prefix}-video"
  state    = "ENABLED"
  priority = 1

  compute_environment_order {
    order               = 1
    compute_environment = aws_batch_compute_environment.fargate.arn
  }

  tags = var.tags
}

resource "aws_batch_job_definition" "video_processor" {
  name = "${var.name_prefix}-video-processor"
  type = "container"

  platform_capabilities = ["FARGATE"]

  container_properties = jsonencode({
    image = "${var.ecr_repository_url}:${var.image_tag}"

    resourceRequirements = [
      { type = "VCPU", value = var.vcpu },
      { type = "MEMORY", value = var.memory },
    ]

    executionRoleArn = aws_iam_role.batch_task_execution.arn
    jobRoleArn       = aws_iam_role.video_worker.arn

    networkConfiguration = {
      assignPublicIp = "ENABLED"
    }

    fargatePlatformConfiguration = {
      platformVersion = "LATEST"
    }

    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = var.log_group_name
        "awslogs-region"        = data.aws_region.current.name
        "awslogs-stream-prefix" = "worker"
      }
    }

    environment = [
      { name = "MEDIA_BUCKET_NAME", value = var.media_bucket_id },
      { name = "JOBS_TABLE_NAME", value = var.jobs_table_name },
      { name = "INPUT_PREFIX", value = var.input_prefix },
      { name = "INTERMEDIATE_PREFIX", value = var.work_prefix },
      { name = "OUTPUT_PREFIX", value = var.output_prefix },
      { name = "AWS_REGION", value = data.aws_region.current.name },
      { name = "VI_TTS_SECRET_NAME", value = var.tts_secret_name },
    ]
  })

  tags = var.tags
}

output "compute_environment_arn" {
  value = aws_batch_compute_environment.fargate.arn
}

output "job_queue_arn" {
  value = aws_batch_job_queue.video.arn
}

output "job_queue_name" {
  value = aws_batch_job_queue.video.name
}

output "job_definition_arn" {
  value = aws_batch_job_definition.video_processor.arn
}

output "job_definition_name" {
  value = aws_batch_job_definition.video_processor.name
}

output "batch_service_role_arn" {
  value = aws_iam_role.batch_service.arn
}

output "batch_task_execution_role_arn" {
  value = aws_iam_role.batch_task_execution.arn
}

output "video_worker_job_role_arn" {
  value = aws_iam_role.video_worker.arn
}
