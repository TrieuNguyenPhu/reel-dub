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

variable "input_prefix" {
  type        = string
  default     = "input/"
  description = "Legacy top-level media prefix retained for IAM compatibility. Job objects use users/{userId}/jobs/{jobId}/input/."

  validation {
    condition     = endswith(var.input_prefix, "/")
    error_message = "input_prefix must end with /."
  }
}

variable "work_prefix" {
  type        = string
  default     = "work/"
  description = "Legacy top-level intermediates prefix retained for IAM compatibility. Job work artifacts use users/{userId}/jobs/{jobId}/work/."

  validation {
    condition     = endswith(var.work_prefix, "/")
    error_message = "work_prefix must end with /."
  }
}

variable "output_prefix" {
  type        = string
  default     = "output/"
  description = "Legacy top-level output prefix retained for IAM compatibility. Job outputs use users/{userId}/jobs/{jobId}/output/."

  validation {
    condition     = endswith(var.output_prefix, "/")
    error_message = "output_prefix must end with /."
  }
}

variable "input_expiration_days" {
  type    = number
  default = 7

  validation {
    condition     = var.input_expiration_days >= 1 && var.input_expiration_days <= 3650
    error_message = "input_expiration_days must be between 1 and 3650."
  }
}

variable "work_expiration_days" {
  type    = number
  default = 7

  validation {
    condition     = var.work_expiration_days >= 1 && var.work_expiration_days <= 3650
    error_message = "work_expiration_days must be between 1 and 3650."
  }
}

variable "output_expiration_days" {
  type    = number
  default = 30

  validation {
    condition     = var.output_expiration_days >= 1 && var.output_expiration_days <= 3650
    error_message = "output_expiration_days must be between 1 and 3650."
  }
}

variable "tags" {
  type    = map(string)
  default = {}
}

data "aws_caller_identity" "current" {}

locals {
  media_bucket_name    = "${var.name_prefix}-media-${data.aws_caller_identity.current.account_id}"
  frontend_bucket_name = "${var.name_prefix}-frontend-${data.aws_caller_identity.current.account_id}"
}

# ---------------------------------------------------------------------------
# Media / video bucket (private)
# ---------------------------------------------------------------------------

resource "aws_s3_bucket" "media" {
  bucket = local.media_bucket_name

  tags = merge(var.tags, {
    Name = local.media_bucket_name
    Role = "media"
  })
}

resource "aws_s3_bucket_public_access_block" "media" {
  bucket = aws_s3_bucket.media.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "media" {
  bucket = aws_s3_bucket.media.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "media" {
  bucket = aws_s3_bucket.media.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_versioning" "media" {
  bucket = aws_s3_bucket.media.id

  versioning_configuration {
    status = "Enabled"
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "media" {
  bucket = aws_s3_bucket.media.id

  # Canonical job layout: users/{userId}/jobs/{jobId}/{input|work|output}/...
  # S3 lifecycle filters are key prefixes only, so job-scoped objects are expired
  # under users/ using the output retention window as a conservative ceiling.
  rule {
    id     = "expire-users-job-objects"
    status = "Enabled"

    filter {
      prefix = "users/"
    }

    expiration {
      days = var.output_expiration_days
    }

    noncurrent_version_expiration {
      noncurrent_days = var.work_expiration_days
    }
  }

  # Retain top-level prefix rules for any non-user-scoped keys (legacy / tooling).
  rule {
    id     = "expire-input"
    status = "Enabled"

    filter {
      prefix = var.input_prefix
    }

    expiration {
      days = var.input_expiration_days
    }

    noncurrent_version_expiration {
      noncurrent_days = var.input_expiration_days
    }
  }

  rule {
    id     = "expire-work"
    status = "Enabled"

    filter {
      prefix = var.work_prefix
    }

    expiration {
      days = var.work_expiration_days
    }

    noncurrent_version_expiration {
      noncurrent_days = var.work_expiration_days
    }
  }

  rule {
    id     = "expire-output"
    status = "Enabled"

    filter {
      prefix = var.output_prefix
    }

    expiration {
      days = var.output_expiration_days
    }

    noncurrent_version_expiration {
      noncurrent_days = var.output_expiration_days
    }
  }

  depends_on = [aws_s3_bucket_versioning.media]
}

resource "aws_s3_bucket_policy" "media" {
  bucket = aws_s3_bucket.media.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "DenyInsecureTransport"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:*"
        Resource = [
          aws_s3_bucket.media.arn,
          "${aws_s3_bucket.media.arn}/*",
        ]
        Condition = {
          Bool = {
            "aws:SecureTransport" = "false"
          }
        }
      }
    ]
  })

  depends_on = [aws_s3_bucket_public_access_block.media]
}

# ---------------------------------------------------------------------------
# Frontend static bucket + CloudFront OAC
# ---------------------------------------------------------------------------

resource "aws_s3_bucket" "frontend" {
  bucket = local.frontend_bucket_name

  tags = merge(var.tags, {
    Name = local.frontend_bucket_name
    Role = "frontend"
  })
}

resource "aws_s3_bucket_public_access_block" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_ownership_controls" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  rule {
    object_ownership = "BucketOwnerEnforced"
  }
}

resource "aws_s3_bucket_server_side_encryption_configuration" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_cloudfront_origin_access_control" "frontend" {
  name                              = "${var.name_prefix}-frontend-oac"
  description                       = "OAC for ReelDub frontend bucket"
  origin_access_control_origin_type = "s3"
  signing_behavior                  = "always"
  signing_protocol                  = "sigv4"
}

resource "aws_cloudfront_distribution" "frontend" {
  enabled             = true
  is_ipv6_enabled     = true
  comment             = "${var.name_prefix} frontend"
  default_root_object = "index.html"
  price_class         = "PriceClass_100"

  origin {
    domain_name              = aws_s3_bucket.frontend.bucket_regional_domain_name
    origin_id                = "frontend-s3"
    origin_access_control_id = aws_cloudfront_origin_access_control.frontend.id
  }

  default_cache_behavior {
    allowed_methods        = ["GET", "HEAD", "OPTIONS"]
    cached_methods         = ["GET", "HEAD"]
    target_origin_id       = "frontend-s3"
    viewer_protocol_policy = "redirect-to-https"
    compress               = true

    forwarded_values {
      query_string = false
      cookies {
        forward = "none"
      }
    }
  }

  restrictions {
    geo_restriction {
      restriction_type = "none"
    }
  }

  viewer_certificate {
    cloudfront_default_certificate = true
  }

  custom_error_response {
    error_code            = 403
    response_code         = 200
    response_page_path    = "/index.html"
    error_caching_min_ttl = 0
  }

  custom_error_response {
    error_code            = 404
    response_code         = 200
    response_page_path    = "/index.html"
    error_caching_min_ttl = 0
  }

  tags = var.tags
}

resource "aws_s3_bucket_policy" "frontend" {
  bucket = aws_s3_bucket.frontend.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Sid       = "AllowCloudFrontOACRead"
        Effect    = "Allow"
        Principal = { Service = "cloudfront.amazonaws.com" }
        Action    = "s3:GetObject"
        Resource  = "${aws_s3_bucket.frontend.arn}/*"
        Condition = {
          StringEquals = {
            "AWS:SourceArn" = aws_cloudfront_distribution.frontend.arn
          }
        }
      },
      {
        Sid       = "DenyInsecureTransport"
        Effect    = "Deny"
        Principal = "*"
        Action    = "s3:*"
        Resource = [
          aws_s3_bucket.frontend.arn,
          "${aws_s3_bucket.frontend.arn}/*",
        ]
        Condition = {
          Bool = {
            "aws:SecureTransport" = "false"
          }
        }
      }
    ]
  })

  depends_on = [aws_s3_bucket_public_access_block.frontend]
}

output "media_bucket_id" {
  value       = aws_s3_bucket.media.id
  description = "Private media/video bucket name."
}

output "media_bucket_arn" {
  value       = aws_s3_bucket.media.arn
  description = "Private media/video bucket ARN."
}

output "frontend_bucket_id" {
  value       = aws_s3_bucket.frontend.id
  description = "Frontend static assets bucket name."
}

output "frontend_bucket_arn" {
  value       = aws_s3_bucket.frontend.arn
  description = "Frontend static assets bucket ARN."
}

output "cloudfront_distribution_id" {
  value       = aws_cloudfront_distribution.frontend.id
  description = "CloudFront distribution ID for the frontend."
}

output "cloudfront_distribution_arn" {
  value       = aws_cloudfront_distribution.frontend.arn
  description = "CloudFront distribution ARN for the frontend."
}

output "cloudfront_domain_name" {
  value       = aws_cloudfront_distribution.frontend.domain_name
  description = "CloudFront domain name for the frontend."
}

output "input_prefix" {
  value = var.input_prefix
}

output "work_prefix" {
  value = var.work_prefix
}

output "output_prefix" {
  value = var.output_prefix
}
