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

variable "retain_image_count" {
  type        = number
  description = "Number of recent tagged images to retain."
  default     = 10

  validation {
    condition     = var.retain_image_count >= 1 && var.retain_image_count <= 100
    error_message = "retain_image_count must be between 1 and 100."
  }
}

variable "tags" {
  type    = map(string)
  default = {}
}

resource "aws_ecr_repository" "video_processor" {
  name                 = "${var.name_prefix}/video-processor"
  image_tag_mutability = "MUTABLE"
  force_delete         = true

  image_scanning_configuration {
    scan_on_push = true
  }

  encryption_configuration {
    encryption_type = "AES256"
  }

  tags = merge(var.tags, {
    Name = "${var.name_prefix}-video-processor"
  })
}

resource "aws_ecr_lifecycle_policy" "video_processor" {
  repository = aws_ecr_repository.video_processor.name

  policy = jsonencode({
    rules = [
      {
        rulePriority = 1
        description  = "Retain only the most recent tagged images"
        selection = {
          tagStatus   = "any"
          countType   = "imageCountMoreThan"
          countNumber = var.retain_image_count
        }
        action = {
          type = "expire"
        }
      }
    ]
  })
}

output "repository_url" {
  value       = aws_ecr_repository.video_processor.repository_url
  description = "ECR repository URL for the video-processor image."
}

output "repository_arn" {
  value       = aws_ecr_repository.video_processor.arn
  description = "ECR repository ARN."
}

output "repository_name" {
  value       = aws_ecr_repository.video_processor.name
  description = "ECR repository name."
}
